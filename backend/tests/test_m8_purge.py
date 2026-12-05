"""Purge RGPD des dictées (m8_jobs) : US-45, DEC-041, RG_06.

Passes restreintes à l'entreprise du test (`entreprise_id`) : la base et le bucket locaux
sont partagés avec la pile de développement. Arrêter le conteneur `purge` avant `pytest`.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import pytest
import yaml
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core import storage
from app.core.config import MissingSettingError, Settings, get_settings
from app.core.database import tenant_transaction
from app.modules.m2_ia import contrat as m2
from app.modules.m2_ia import repository as repo
from app.modules.m2_ia.contrat import ContenuConserve
from app.modules.m2_ia.fournisseurs import (
    PHRASE_PANNE_SIMULEE,
    FournisseurIndisponible,
    Fournisseurs,
    SimulateurExtraction,
    SimulateurTranscription,
)
from app.modules.m8_jobs import purge
from tests.conftest import OutboxEmailSender, RegistreComptes, owner_transaction
from tests.outils_migrations import alembic, dsn_asyncpg
from tests.test_m1_auth import Compte
from tests.test_m2_ia import WEBM, ExtracteurFixe, _compte_ia, _demande, _ecrit, _traiter, _vocal
from tests.test_m5_devis import _client, _ok, _prestation
from tests.test_socle_roles import COMPOSE_FILE

MAINTENANT = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


@pytest.fixture
async def compte(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_ia(client, outbox, registre)


async def _passe(compte: Compte, maintenant: datetime | None = None) -> purge.Bilan:
    return await purge.passe(maintenant=maintenant, entreprise_id=compte.entreprise_id)


async def _reculer_echeance(demande_id: str) -> None:
    """La dictée a 7 jours : son échéance de conservation est passée."""
    async with owner_transaction() as s:
        for table in ("enregistrement_vocal", "saisie_ecrite"):
            await s.execute(
                text(
                    f"UPDATE {table} SET date_suppression_prevue = now() - interval '1 minute' "
                    "WHERE id = :id"
                ),
                {"id": demande_id},
            )


async def _vocal_en_base(demande_id: str) -> Any:
    async with owner_transaction() as s:
        return (
            await s.execute(
                text(
                    "SELECT fichier_audio_url, transcription_texte, audio_supprime_le, "
                    "transcription_supprimee_le FROM enregistrement_vocal WHERE id = :id"
                ),
                {"id": demande_id},
            )
        ).one()


async def _ecrit_en_base(demande_id: str) -> Any:
    async with owner_transaction() as s:
        return (
            await s.execute(
                text("SELECT texte_saisi, texte_supprime_le FROM saisie_ecrite WHERE id = :id"),
                {"id": demande_id},
            )
        ).one()


async def _existe(cle: str) -> bool:
    try:
        await storage.lire_objet(cle)
    except storage.StorageError:
        return False
    return True


def _cle_audio(compte: Compte, demande: dict[str, Any]) -> str:
    return f"audios/{compte.entreprise_id}/{demande['idempotency_key']}.webm"


# ---------------------------------------------------------------------------
# Règle
# ---------------------------------------------------------------------------


def _contenu(statut: str, echeance: datetime) -> ContenuConserve:
    return ContenuConserve(uuid4(), uuid4(), "VOCAL", statut, echeance, "audios/x", True)


@pytest.mark.parametrize(
    ("statut", "jours_restants", "devis_clos", "attendu"),
    [
        ("PRET", 3, False, False),  # brouillon à relire : on garde
        ("PRET", 3, True, True),  # devis validé, envoyé, accepté, refusé ou archivé
        ("PRET", 3, None, True),  # brouillon supprimé
        ("ERREUR", 3, None, False),  # « Réessayer » possible jusqu'à l'échéance
        ("ENVOYE", 3, None, False),  # en file
        ("TRANSCRIPTION", 3, None, False),
        ("ERREUR", 0, None, True),  # échéance atteinte : tout part
        ("PRET", -1, False, True),
        ("ENVOYE", -1, None, True),
    ],
)
def test_regle_de_conservation(
    statut: str, jours_restants: int, devis_clos: bool | None, attendu: bool
) -> None:
    contenu = _contenu(statut, MAINTENANT + timedelta(days=jours_restants))
    assert purge.a_effacer(contenu, devis_clos, MAINTENANT) is attendu


# ---------------------------------------------------------------------------
# Vocal : brouillon gardé, devis validé purgé
# ---------------------------------------------------------------------------


async def test_audio_garde_pendant_la_relecture_puis_efface_a_la_validation(
    client: AsyncClient, compte: Compte
) -> None:
    await _prestation(
        client, compte, designation="Prise électrique", type_ligne="FOURNITURE",
        unite="UNITE", prix_unitaire_ht="45.50",
    )  # fmt: skip
    demande = (await _vocal(client, compte)).json()
    cle = _cle_audio(compte, demande)
    extracteur = ExtracteurFixe(
        {
            "client": "M. Garnier",
            "type_client": "PARTICULIER",
            "adresse_chantier": "12 rue des Lilas, Nantes",
            "lignes": [{"designation": "Prise", "reference_catalogue": "Prise électrique"}],
        }
    )
    await _traiter(compte, Fournisseurs(SimulateurTranscription(), extracteur))
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "PRET"
    assert suivi["client_cite"] == "M. Garnier" and suivi["adresse_citee"] is not None

    # Brouillon à relire : rien n'est effacé, l'artisan peut encore relire la transcription.
    bilan = await _passe(compte)
    assert (bilan.total("audios"), bilan.total("transcriptions"), bilan.echecs) == (0, 0, 0)
    assert await _existe(cle)

    fiche = await _client(client, compte)
    url = f"/devis/{suivi['devis_id']}"
    await _ok(await client.patch(url, json={"client_id": fiche["id"]}, headers=compte.auth))
    await _ok(await client.post(f"{url}/valider", headers=compte.auth))

    bilan = await _passe(compte)
    assert (bilan.total("audios"), bilan.total("transcriptions")) == (1, 1)
    assert not await _existe(cle)
    ligne = await _vocal_en_base(demande["id"])
    assert ligne.fichier_audio_url is None and ligne.transcription_texte is None
    assert ligne.audio_supprime_le is not None and ligne.transcription_supprimee_le is not None

    suivi = await _demande(client, compte, demande["id"])
    assert suivi["texte"] is None and suivi["audio_disponible"] is False
    # Client, type et adresse cités : effacés avec la transcription (DEC-049).
    assert (suivi["client_cite"], suivi["type_client_cite"], suivi["adresse_citee"]) == (
        None,
        None,
        None,
    )
    devis = await _ok(await client.get(url, headers=compte.auth))
    assert devis["statut"] == "VALIDE" and len(devis["lignes"]) == 1  # le devis, lui, reste

    # Journal d'administration : des compteurs, jamais de contenu.
    async with owner_transaction() as s:
        journal = (
            await s.execute(
                text(
                    "SELECT acteur_type, action, details FROM journal_administration "
                    "WHERE entreprise_id = :e"
                ),
                {"e": compte.entreprise_id},
            )
        ).all()
    assert [(j.acteur_type, j.action, j.details) for j in journal] == [
        ("SYSTEME", "PURGE_RGPD", {"audios": 1, "transcriptions": 1})
    ]

    # Passe suivante : plus rien à faire, rien de journalisé.
    bilan = await _passe(compte)
    assert not bilan.par_entreprise and bilan.echecs == 0


# ---------------------------------------------------------------------------
# Écrit : archivé, brouillon supprimé, échéance
# ---------------------------------------------------------------------------


async def test_saisies_ecrites_effacees_comme_les_transcriptions(
    client: AsyncClient, compte: Compte, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "PURGE_LOT", 1)  # une page par contenu
    archivee = (await _ecrit(client, compte)).json()
    supprimee = (await _ecrit(client, compte)).json()
    a_relire = (await _ecrit(client, compte)).json()
    for _ in range(3):
        await _traiter(compte)
    devis = {d["id"]: (await _demande(client, compte, d["id"]))["devis_id"]
             for d in (archivee, supprimee, a_relire)}  # fmt: skip
    await _ok(await client.post(f"/devis/{devis[archivee['id']]}/archiver", headers=compte.auth))
    resp = await client.delete(f"/devis/{devis[supprimee['id']]}", headers=compte.auth)
    assert resp.status_code == 204

    bilan = await _passe(compte)
    assert bilan.total("saisies_ecrites") == 2
    for d in (archivee, supprimee):
        ligne = await _ecrit_en_base(d["id"])
        assert ligne.texte_saisi is None and ligne.texte_supprime_le is not None
        assert (await _demande(client, compte, d["id"]))["texte"] is None
    assert (await _ecrit_en_base(a_relire["id"])).texte_saisi is not None

    # Un texte ne disparaît jamais sans la date de son effacement (cohérence en base).
    with pytest.raises(IntegrityError, match="ck_ecrite_texte_present"):
        async with owner_transaction() as s:
            await s.execute(
                text("UPDATE saisie_ecrite SET texte_saisi = NULL WHERE id = :id"),
                {"id": a_relire["id"]},
            )

    await _reculer_echeance(a_relire["id"])  # 7 jours sans validation : effacé quand même
    assert (await _passe(compte)).total("saisies_ecrites") == 1
    assert (await _ecrit_en_base(a_relire["id"])).texte_saisi is None


async def test_elements_cites_d_un_ecrit_effaces_avec_le_texte(
    client: AsyncClient, compte: Compte
) -> None:
    extracteur = ExtracteurFixe(
        {"client": "SCI Les Tilleuls", "type_client": "PRO", "adresse_chantier": "5 rue Haute",
         "lignes": [{"designation": "Nettoyage"}]}
    )  # fmt: skip
    demande = (await _ecrit(client, compte)).json()
    await _traiter(compte, Fournisseurs(SimulateurTranscription(), extracteur))
    assert (await _demande(client, compte, demande["id"]))["type_client_cite"] == "PRO"
    await _reculer_echeance(demande["id"])
    assert (await _passe(compte)).total("saisies_ecrites") == 1
    suivi = await _demande(client, compte, demande["id"])
    assert (suivi["texte"], suivi["client_cite"], suivi["type_client_cite"]) == (None, None, None)
    assert suivi["adresse_citee"] is None

    # Texte déjà effacé : un worker en retard n'y écrit plus d'élément cité.
    async with tenant_transaction(compte.entreprise_id) as s:
        await repo.enregistrer_elements_cites(
            s, UUID(demande["id"]), client="M. Retard", type_client=None, adresse=None
        )
    assert (await _demande(client, compte, demande["id"]))["client_cite"] is None


async def test_ecrit_efface_avant_son_traitement(client: AsyncClient, compte: Compte) -> None:
    demande = (await _ecrit(client, compte)).json()
    await _reculer_echeance(demande["id"])
    assert (await _passe(compte)).total("saisies_ecrites") == 1

    await _traiter(compte)
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "ERREUR" and suivi["devis_id"] is None
    assert suivi["erreur_message"] == (
        "Le texte a été effacé (conservation limitée) : saisissez-le à nouveau."
    )


# ---------------------------------------------------------------------------
# Erreurs : gardées 7 jours pour « Réessayer »
# ---------------------------------------------------------------------------


async def test_dictee_en_erreur_gardee_jusqu_a_l_echeance(
    client: AsyncClient, compte: Compte
) -> None:
    class TranscripteurEnPanne:
        async def transcrire(self, audio_: bytes, type_mime: str, vocabulaire: str = "") -> str:
            raise FournisseurIndisponible("Service de transcription indisponible.")

    vocal = (await _vocal(client, compte)).json()
    await _traiter(compte, Fournisseurs(TranscripteurEnPanne(), SimulateurExtraction()))
    ecrit = (await _ecrit(client, compte, f"3 prises, {PHRASE_PANNE_SIMULEE}")).json()
    await _traiter(compte)
    for d in (vocal, ecrit):
        assert (await _demande(client, compte, d["id"]))["statut"] == "ERREUR"

    assert not (await _passe(compte)).par_entreprise  # « Réessayer » reste possible
    assert await _existe(_cle_audio(compte, vocal))

    for d in (vocal, ecrit):
        await _reculer_echeance(d["id"])
    bilan = await _passe(compte)
    assert (bilan.total("audios"), bilan.total("saisies_ecrites")) == (1, 1)
    assert bilan.total("transcriptions") == 0  # jamais transcrit : rien d'autre à effacer
    assert not await _existe(_cle_audio(compte, vocal))

    for d in (vocal, ecrit):
        relance = await client.post(f"/demandes/{d['id']}/reessayer", headers=compte.auth)
        assert relance.status_code == 409
        assert "effacé" in relance.json()["detail"]


# ---------------------------------------------------------------------------
# Échecs du stockage et objets orphelins
# ---------------------------------------------------------------------------


async def test_echec_du_stockage_rien_n_est_marque_efface(
    client: AsyncClient, compte: Compte, monkeypatch: pytest.MonkeyPatch
) -> None:
    demande = (await _vocal(client, compte)).json()
    await _reculer_echeance(demande["id"])

    async def en_panne(cle: str) -> None:
        raise storage.StorageError(f"Suppression S3 impossible : {cle}")

    with monkeypatch.context() as m:
        m.setattr(purge, "supprimer_objet", en_panne)
        bilan = await _passe(compte)
    assert bilan.echecs == 1 and not bilan.par_entreprise
    assert (await _vocal_en_base(demande["id"])).fichier_audio_url is not None

    assert (await _passe(compte)).total("audios") == 1  # repris au passage suivant
    assert not await _existe(_cle_audio(compte, demande))


async def test_audios_orphelins_effaces_apres_le_delai_de_garde(
    client: AsyncClient, compte: Compte
) -> None:
    citee = (await _vocal(client, compte)).json()
    orpheline = f"audios/{compte.entreprise_id}/{uuid4()}.webm"  # transaction échouée
    await storage.deposer_objet(orpheline, WEBM, "audio/webm")

    maintenant = datetime.now(UTC)
    assert not (await _passe(compte, maintenant)).par_entreprise  # dépôt peut-être en cours
    assert await _existe(orpheline)

    bilan = await _passe(compte, maintenant + timedelta(hours=2))
    assert bilan.par_entreprise[compte.entreprise_id] == {"audios_orphelins": 1}
    assert not await _existe(orpheline)
    assert await _existe(_cle_audio(compte, citee))  # citée par sa dictée : conservée


async def test_purge_concurrente_rien_compte_deux_fois(
    client: AsyncClient, compte: Compte, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deux passes simultanées : celle qui arrive après l'effacement ne compte rien et
    n'écrit rien au journal."""
    demande = (await _ecrit(client, compte)).json()
    await _reculer_echeance(demande["id"])

    async def deja_efface(s: object, contenu: ContenuConserve) -> m2.Efface:
        return m2.Efface()

    with monkeypatch.context() as m:
        m.setattr(m2, "effacer_contenu", deja_efface)  # module lu par la purge
        bilan = await _passe(compte)
    assert not bilan.par_entreprise and bilan.echecs == 0
    async with owner_transaction() as s:
        nb = await s.scalar(
            text("SELECT count(*) FROM journal_administration WHERE entreprise_id = :e"),
            {"e": compte.entreprise_id},
        )
    assert nb == 0


# ---------------------------------------------------------------------------
# Rôle et conteneur (RG_06)
# ---------------------------------------------------------------------------


def test_compose_purge_ne_recoit_que_backoffice_user() -> None:
    compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
    service: dict[str, Any] = compose["services"]["purge"]
    assert "env_file" not in service and "ports" not in service
    assert service["profiles"] == ["jobs"]
    environnement: dict[str, Any] = service["environment"]
    urls = {cle for cle in environnement if cle.startswith("DATABASE_URL")}
    assert urls == {"DATABASE_URL_BACKOFFICE"}
    contenu = " ".join(f"{cle}={valeur}" for cle, valeur in environnement.items())
    for interdit in ("app_user", "auth_user", "rudder_owner", "JWT", "PEPPER", "AI_"):
        assert interdit not in contenu


def test_config_purge_sans_app_user(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("DATABASE_URL_OWNER", "DATABASE_URL_APP", "DATABASE_URL_AUTH"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv(
        "DATABASE_URL_BACKOFFICE", "postgresql+asyncpg://backoffice_user:x@db:5432/rudder"
    )
    settings_purge = Settings(_env_file=None)
    assert settings_purge.database_url("DATABASE_URL_BACKOFFICE").startswith("postgresql")
    with pytest.raises(MissingSettingError, match="DATABASE_URL_APP"):
        settings_purge.database_url("DATABASE_URL_APP")


# ---------------------------------------------------------------------------
# Migration 0009
# ---------------------------------------------------------------------------

_COLONNES_0009 = """
SELECT column_name, is_nullable FROM information_schema.columns
 WHERE table_name = 'saisie_ecrite'
   AND column_name IN ('texte_saisi', 'date_suppression_prevue', 'texte_supprime_le')
 ORDER BY column_name
"""


async def _colonnes(url_owner: str) -> list[tuple[str, str]]:
    conn = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        return [(r["column_name"], r["is_nullable"]) for r in await conn.fetch(_COLONNES_0009)]
    finally:
        await conn.close()


async def test_migration_0009_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0008")
    assert await _colonnes(base_jetable) == [("texte_saisi", "NO")]

    await alembic(base_jetable, "upgrade", "0009")
    assert await _colonnes(base_jetable) == [
        ("date_suppression_prevue", "NO"),
        ("texte_saisi", "YES"),
        ("texte_supprime_le", "YES"),
    ]

    # Un texte déjà effacé ne peut pas être restitué : descente refusée.
    conn = await asyncpg.connect(dsn_asyncpg(base_jetable))
    try:
        async with conn.transaction():
            await conn.execute("SET LOCAL session_replication_role = replica")  # sans FK
            await conn.execute(
                "INSERT INTO saisie_ecrite (id, entreprise_id, texte_saisi, texte_supprime_le) "
                "VALUES ($1, $2, NULL, now())",
                uuid4(),
                uuid4(),
            )
        with pytest.raises(AssertionError, match="Descente impossible"):
            await alembic(base_jetable, "downgrade", "0008")
        await conn.execute("DELETE FROM saisie_ecrite")
    finally:
        await conn.close()

    await alembic(base_jetable, "downgrade", "0008")
    assert await _colonnes(base_jetable) == [("texte_saisi", "NO")]
