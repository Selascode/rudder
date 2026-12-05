"""Capture et pipeline IA (m2_ia) : US-08 à US-10, US-42, RG_01, RG_02, RG_06.

Le worker est appelé directement (`traiter_une_demande`), file restreinte à l'entreprise du
test : la base locale est partagée avec la pile de développement.
"""

import asyncio
from collections.abc import Sequence
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.database import file_transaction, tenant_transaction
from app.modules.m2_ia import audio, worker
from app.modules.m2_ia import repository as repo
from app.modules.m2_ia.fournisseurs import (
    PHRASE_PANNE_SIMULEE,
    PROMPT_EXTRACTION,
    TRANSCRIPTION_SIMULEE,
    FournisseurIndisponible,
    Fournisseurs,
    SimulateurExtraction,
    SimulateurTranscription,
)
from app.modules.m2_ia.schemas import Extraction
from app.modules.m3_catalogue.contrat import EntreeCatalogue
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.outils_migrations import alembic, dsn_asyncpg
from tests.test_m1_auth import Compte
from tests.test_m1_consentement import DICTEE, RETRAIT
from tests.test_m5_devis import _client, _compte_pret, _liste, _ok, _prestation

SIMULATEUR = Fournisseurs(SimulateurTranscription(), SimulateurExtraction())
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 64  # signature EBML : reconnu comme WebM
TEXTE = "3 prises électriques, 2 heures de main-d'œuvre et 12,5 m2 de peinture"


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------


async def _compte_ia(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    """Compte au profil complet, consentement à la dictée donné (en plus des CGU)."""
    compte = await _compte_pret(client, outbox, registre)
    await _ok(await client.post("/consentements", json=DICTEE, headers=compte.auth), 201)
    return compte


@pytest.fixture
async def compte(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> Compte:
    return await _compte_ia(client, outbox, registre)


async def _ecrit(
    client: AsyncClient, compte: Compte, texte: str = TEXTE, cle: UUID | None = None
) -> Any:
    donnees = {"idempotency_key": str(cle or uuid4()), "type_source": "ECRIT", "texte": texte}
    return await client.post("/demandes", data=donnees, headers=compte.auth)


async def _vocal(
    client: AsyncClient,
    compte: Compte,
    contenu: bytes = WEBM,
    *,
    duree: int | None = 12,
    cle: UUID | None = None,
) -> Any:
    donnees: dict[str, str] = {"idempotency_key": str(cle or uuid4()), "type_source": "VOCAL"}
    if duree is not None:
        donnees["duree_secondes"] = str(duree)
    fichiers = {"fichier": ("message.webm", contenu, "audio/webm")}
    return await client.post("/demandes", data=donnees, files=fichiers, headers=compte.auth)


async def _traiter(compte: Compte, f: Fournisseurs = SIMULATEUR) -> repo.DemandeReclamee | None:
    return await worker.traiter_une_demande(f, entreprise_id=compte.entreprise_id)


async def _demande(client: AsyncClient, compte: Compte, demande_id: str) -> dict[str, Any]:
    return await _ok(await client.get(f"/demandes/{demande_id}", headers=compte.auth))


async def _alias(compte: Compte, prestation_id: str, terme: str) -> None:
    """Alias vocal (US-27) : pas encore d'écran, posé en base sous le contexte du tenant."""
    async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
        await s.execute(
            text(
                "INSERT INTO alias_prestation (entreprise_id, prestation_id, terme_alias) "
                "VALUES (app_entreprise_id(), :pid, :terme)"
            ),
            {"pid": prestation_id, "terme": terme},
        )


class ExtracteurFixe:
    """Fournisseur qui renvoie une réponse imposée (ce qu'un vrai LLM pourrait faire)."""

    def __init__(self, reponse: object) -> None:
        self.reponse = reponse
        self.catalogue: Sequence[EntreeCatalogue] = ()

    async def extraire(self, texte: str, catalogue: Sequence[EntreeCatalogue]) -> object:
        self.catalogue = catalogue
        return self.reponse


# ---------------------------------------------------------------------------
# Parcours complets
# ---------------------------------------------------------------------------


async def test_saisie_ecrite_jusqu_au_brouillon_a_valider(
    client: AsyncClient, compte: Compte
) -> None:
    prise = await _prestation(
        client,
        compte,
        designation="Prise électrique",
        type_ligne="FOURNITURE",
        unite="UNITE",
        prix_unitaire_ht="45.50",
    )
    await _alias(compte, prise["id"], "Prises électriques")
    await _prestation(client, compte, designation="Peinture", prix_unitaire_ht="12.00")

    resp = await _ecrit(client, compte)
    assert resp.status_code == 202, resp.text
    demande = resp.json()
    assert demande["statut"] == "ENVOYE" and demande["devis_id"] is None

    reclamee = await _traiter(compte)
    assert reclamee is not None and str(reclamee.demande_id) == demande["id"]
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "PRET", suivi
    assert suivi["texte"] == TEXTE and suivi["audio_disponible"] is False

    devis = await _ok(await client.get(f"/devis/{suivi['devis_id']}", headers=compte.auth))
    assert devis["statut"] == "A_VALIDER"  # jamais VALIDE : l'artisan valide lui-même (RG_01)
    assert devis["mode_creation"] == "ECRIT" and devis["numero"] is None
    lignes = {lg["designation"]: lg for lg in devis["lignes"]}
    assert set(lignes) == {"Prise électrique", "Main-d'œuvre", "Peinture"}

    assert lignes["Prise électrique"]["prestation_catalogue_id"] == prise["id"]  # par l'alias
    assert Decimal(lignes["Prise électrique"]["prix_unitaire_ht"]) == Decimal("45.50")
    assert Decimal(lignes["Prise électrique"]["quantite"]) == 3
    assert Decimal(lignes["Peinture"]["quantite"]) == Decimal("12.5")
    assert lignes["Peinture"]["unite"] == "M2"

    hors_catalogue = lignes["Main-d'œuvre"]
    assert hors_catalogue["prix_unitaire_ht"] is None and hors_catalogue["prix_a_renseigner"]
    assert (hors_catalogue["unite"], hors_catalogue["type_ligne"]) == ("HEURE", "MAIN_OEUVRE")

    # RG_03 : totaux calculés par m5 (3 x 45,50 + 12,5 x 12,00), ligne à renseigner exclue.
    assert Decimal(devis["total_ht"]) == Decimal("286.50")
    assert any("renseigner" in b.lower() for b in devis["blocages_validation"])

    liste = await _liste(await client.get("/demandes", headers=compte.auth))
    assert [d["id"] for d in liste] == [demande["id"]]
    assert liste[0]["devis_id"] == devis["id"]
    assert await _traiter(compte) is None  # file vide


async def test_vocal_transcrit_conserve_au_plus_7_jours(
    client: AsyncClient, compte: Compte
) -> None:
    resp = await _vocal(client, compte)
    assert resp.status_code == 202, resp.text
    demande = resp.json()

    async with tenant_transaction(compte.entreprise_id) as s:
        ligne = (
            await s.execute(
                text(
                    "SELECT fichier_audio_url, duree_secondes, "
                    "date_suppression_prevue - now() AS reste FROM enregistrement_vocal "
                    "WHERE id = :id"
                ),
                {"id": demande["id"]},
            )
        ).one()
    cle = f"audios/{compte.entreprise_id}/{demande['idempotency_key']}.webm"
    assert ligne.fichier_audio_url == cle and ligne.duree_secondes == 12
    assert timedelta(days=6, hours=23) < ligne.reste <= timedelta(days=7)  # US-45
    assert await storage.lire_objet(cle) == WEBM

    await _traiter(compte)
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "PRET" and suivi["texte"] == TRANSCRIPTION_SIMULEE
    assert suivi["audio_disponible"] is True and suivi["duree_secondes"] == 12
    devis = await _ok(await client.get(f"/devis/{suivi['devis_id']}", headers=compte.auth))
    assert devis["mode_creation"] == "VOCAL" and devis["statut"] == "A_VALIDER"
    # Catalogue vide : rien n'est rapproché, aucun prix n'apparaît (RG_02).
    assert all(lg["prix_unitaire_ht"] is None for lg in devis["lignes"])
    assert Decimal(devis["total_ht"]) == 0


async def test_envoi_idempotent_sans_doublon(client: AsyncClient, compte: Compte) -> None:
    cle = uuid4()
    premier = await _vocal(client, compte, cle=cle)
    assert premier.status_code == 202, premier.text
    rejoue = await _vocal(client, compte, cle=cle)
    assert rejoue.status_code == 200, rejoue.text
    assert rejoue.json()["id"] == premier.json()["id"]

    # Deux envois simultanés de la même saisie : une seule demande.
    cle_ecrit = uuid4()
    reponses = await asyncio.gather(*(_ecrit(client, compte, cle=cle_ecrit) for _ in range(3)))
    assert sorted(r.status_code for r in reponses) == [200, 200, 202]
    assert len({r.json()["id"] for r in reponses}) == 1

    liste = await _liste(await client.get("/demandes", headers=compte.auth))
    assert len(liste) == 2

    # Rejoué après traitement : l'état courant est rendu, rien n'est refait.
    await _traiter(compte)
    await _traiter(compte)
    rejoue = await _vocal(client, compte, cle=cle)
    assert rejoue.status_code == 200 and rejoue.json()["statut"] == "PRET"
    assert rejoue.json()["devis_id"] is not None
    s3 = storage.get_s3_client()
    objets = s3.list_objects_v2(
        Bucket=storage.nom_bucket(), Prefix=f"audios/{compte.entreprise_id}/"
    )
    assert objets["KeyCount"] == 1


async def test_contenus_refuses(client: AsyncClient, compte: Compte) -> None:
    assert (await _vocal(client, compte, b"pas un audio" * 10)).status_code == 415
    trop_gros = WEBM + b"\x00" * audio.TAILLE_MAX_OCTETS
    assert (await _vocal(client, compte, trop_gros)).status_code == 413
    assert (await _vocal(client, compte, duree=None)).status_code == 422
    assert (await _vocal(client, compte, duree=0)).status_code == 422
    assert (await _vocal(client, compte, duree=audio.DUREE_MAX_SECONDES + 1)).status_code == 422
    assert (await _ecrit(client, compte, "   ")).status_code == 422
    assert (await _ecrit(client, compte, "x" * 2001)).status_code == 422
    melange = await client.post(
        "/demandes",
        data={"idempotency_key": str(uuid4()), "type_source": "ECRIT", "texte": "3 prises"},
        files={"fichier": ("a.webm", WEBM, "audio/webm")},
        headers=compte.auth,
    )
    assert melange.status_code == 422
    assert await _liste(await client.get("/demandes", headers=compte.auth)) == []
    s3 = storage.get_s3_client()
    objets = s3.list_objects_v2(
        Bucket=storage.nom_bucket(), Prefix=f"audios/{compte.entreprise_id}/"
    )
    assert objets["KeyCount"] == 0
    assert (await client.post("/demandes", data={})).status_code == 401
    assert (await _ecrit(client, compte, "x" * 2000)).status_code == 202  # limite incluse


# ---------------------------------------------------------------------------
# Consentement (US-42, DEC-039)
# ---------------------------------------------------------------------------


async def test_consentement_exige_pour_vocal_et_ecrit(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    sans = await _compte_pret(client, outbox, registre)  # CGU et politique seulement
    for resp in (await _ecrit(client, sans), await _vocal(client, sans)):
        assert resp.status_code == 403, resp.text
        assert "à la main" in resp.json()["detail"]
    assert await _liste(await client.get("/demandes", headers=sans.auth)) == []


async def test_retrait_du_consentement_avant_traitement(
    client: AsyncClient, compte: Compte
) -> None:
    demande = (await _ecrit(client, compte)).json()
    await _ok(await client.post(RETRAIT, headers=compte.auth))

    await _traiter(compte)  # aucune donnée ne part à l'IA
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "ERREUR" and "consentement" in suivi["erreur_message"]
    assert suivi["devis_id"] is None
    resp = await client.post(f"/demandes/{demande['id']}/reessayer", headers=compte.auth)
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# RG_02 : aucun prix inventé
# ---------------------------------------------------------------------------


async def test_aucun_prix_venu_de_l_ia(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_ia(client, outbox, registre)
    b = await _compte_ia(client, outbox, registre)
    await _prestation(client, a, designation="Tableau électrique")  # sans prix au catalogue
    await _prestation(client, a, designation="Pose de carrelage", prix_unitaire_ht="40.00")
    await _prestation(client, b, designation="Ragréage", prix_unitaire_ht="25.00")
    # Deux prestations que la normalisation confond : référence ambiguë, aucun prix choisi.
    await _prestation(client, a, designation="Enduit façade", prix_unitaire_ht="30.00")
    await _prestation(client, a, designation="Enduit facade", prix_unitaire_ht="35.00")

    extracteur = ExtracteurFixe(
        {
            "objet": "Rénovation cuisine",
            "prix_total": "5000.00",
            "lignes": [
                # Prix cités par le modèle : ignorés, jamais recopiés.
                {"designation": "Carrelage", "reference_catalogue": "POSE DE CARRELAGE",
                 "quantite": "10", "unite": "M2", "prix_unitaire_ht": "99.99"},
                {"designation": "Tableau", "reference_catalogue": "tableau electrique",
                 "quantite": 1, "prix": "450"},
                # Prestation d'une AUTRE entreprise : jamais rapprochée (RLS).
                {"designation": "Ragréage", "reference_catalogue": "Ragréage",
                 "quantite": "4", "unite": "M2", "type_ligne": "FOURNITURE",
                 "prix_unitaire_ht": "25.00"},
                {"designation": "Enduit", "reference_catalogue": "ENDUIT FAÇADE",
                 "quantite": "2", "unite": "M2", "type_ligne": "FOURNITURE"},
                {"designation": "Évacuation gravats", "reference_catalogue": None,
                 "quantite": "1", "unite": "FORFAIT", "type_ligne": "FORFAIT",
                 "faible_confiance": True},
            ],
        }
    )  # fmt: skip
    demande = (await _ecrit(client, a, "dicté")).json()
    await _traiter(a, Fournisseurs(SimulateurTranscription(), extracteur))

    # Le modèle n'a vu que des désignations, jamais un prix (RG_02).
    assert {e.designation for e in extracteur.catalogue} == {
        "Tableau électrique",
        "Pose de carrelage",
        "Enduit façade",
        "Enduit facade",
    }
    assert "prix" not in repr(extracteur.catalogue).lower()

    suivi = await _demande(client, a, demande["id"])
    devis = await _ok(await client.get(f"/devis/{suivi['devis_id']}", headers=a.auth))
    assert devis["objet"] == "Rénovation cuisine"
    lignes = {lg["designation"]: lg for lg in devis["lignes"]}
    assert Decimal(lignes["Pose de carrelage"]["prix_unitaire_ht"]) == Decimal("40.00")
    assert lignes["Enduit"]["prestation_catalogue_id"] is None  # ambiguë : non rapprochée
    for nom in ("Tableau électrique", "Ragréage", "Enduit", "Évacuation gravats"):
        assert lignes[nom]["prix_unitaire_ht"] is None and lignes[nom]["prix_a_renseigner"], nom
    assert lignes["Ragréage"]["prestation_catalogue_id"] is None
    assert lignes["Ragréage"]["faible_confiance_ia"] is False
    assert lignes["Évacuation gravats"]["faible_confiance_ia"] is True
    prix = sorted(str(lg["prix_unitaire_ht"]) for lg in devis["lignes"])
    assert prix == ["40.00", "None", "None", "None", "None"]  # seul le catalogue fixe un prix
    assert Decimal(devis["total_ht"]) == Decimal("400.00")


async def test_travail_oublie_par_le_modele_devient_une_ligne_a_verifier(
    client: AsyncClient, compte: Compte
) -> None:
    """DEC-052 : le modèle liste les travaux dits, puis une ligne par travail. Un travail sans
    ligne est ajouté « à vérifier », à sa place, sans prix inventé ; une quantité dite
    « environ » rend sa ligne « à vérifier »."""
    await _prestation(client, compte, designation="Peinture murale", prix_unitaire_ht="24.00")
    await _prestation(
        client,
        compte,
        designation="Évacuation des gravats",
        type_ligne="FORFAIT",
        unite="FORFAIT",
        prix_unitaire_ht="180.00",
    )
    extracteur = ExtracteurFixe(
        {
            "objet": "Cuisine",
            "travaux": ["peinture murale sur environ trente mètres carrés",
                        "et le raccordement de la hotte", "l'évacuation des gravats",
                        "trois prises"],
            "lignes": [
                {"travail": 1, "designation": "Peinture murale",
                 "reference_catalogue": "Peinture murale", "quantite": "30", "unite": "M2",
                 "type_ligne": "MAIN_OEUVRE"},
                {"travail": 4, "designation": "Prise électrique", "quantite": "3", "unite": "UNITE",
                 "type_ligne": "MAIN_OEUVRE"},
            ],
        }
    )  # fmt: skip
    demande = (await _ecrit(client, compte, "dicté")).json()
    await _traiter(compte, Fournisseurs(SimulateurTranscription(), extracteur))
    devis_id = (await _demande(client, compte, demande["id"]))["devis_id"]
    devis = await _ok(await client.get(f"/devis/{devis_id}", headers=compte.auth))

    vues = [
        (lg["designation"], lg["quantite"], lg["prix_unitaire_ht"], lg["faible_confiance_ia"])
        for lg in devis["lignes"]
    ]
    assert vues == [
        ("Peinture murale", "30.00", "24.00", True),  # « environ »
        ("Raccordement de la hotte", "1.00", None, True),  # oublié : ajouté, sans prix
        ("Évacuation des gravats", "1.00", "180.00", True),  # oublié, au nom exact du catalogue
        ("Prise électrique", "3.00", None, False),
    ]


def test_travaux_sans_rattachement_fiable_ne_rajoutent_rien() -> None:
    """Sans numéro de travail sur chaque ligne (ou travaux mal formés), on ne devine pas
    quelle ligne correspond à quoi : les lignes du modèle restent telles quelles."""
    lignes = [{"designation": "Peinture", "quantite": "30"}, {"travail": 2, "designation": "Prise"}]
    sans_numero = Extraction.model_validate(
        {"travaux": ["peinture", "prises", "hotte"], "lignes": lignes}
    )
    assert [lg.designation for lg in sans_numero.lignes] == ["Peinture", "Prise"]
    hors_liste = Extraction.model_validate(
        {"travaux": ["peinture"], "lignes": [{"travail": 3, "designation": "Peinture"}]}
    )
    assert [lg.designation for lg in hors_liste.lignes] == ["Peinture"]
    for invalide in ("peinture", [1, 2], [""], ["x" * 256], ["t"] * 201, None):
        ex = Extraction.model_validate(
            {"travaux": invalide, "lignes": [{"travail": 1, "designation": "Peinture"}]}
        )
        assert ex.travaux == [] and len(ex.lignes) == 1, invalide
    # « dans les combles » n'est pas une quantité approximative.
    combles = Extraction.model_validate(
        {
            "travaux": ["isolation dans les combles"],
            "lignes": [{"travail": 1, "designation": "Isolation"}],
        }
    )
    assert combles.lignes[0].faible_confiance is False


async def test_ligne_verifiee_retire_le_signalement_de_l_ia(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Révision guidée (E10 bis, DEC-051) : `verifiee: true` retire le signalement de l'IA,
    seulement par l'artisan de l'entreprise ; une autre modification ne le retire pas."""
    a = await _compte_ia(client, outbox, registre)
    b = await _compte_ia(client, outbox, registre)
    extracteur = ExtracteurFixe(
        {"objet": "Cour", "lignes": [
            {"designation": "Évacuation gravats", "reference_catalogue": None, "quantite": "1",
             "unite": "FORFAIT", "type_ligne": "FORFAIT", "faible_confiance": True}]}
    )  # fmt: skip
    demande = (await _ecrit(client, a, "dicté")).json()
    await _traiter(a, Fournisseurs(SimulateurTranscription(), extracteur))
    devis_id = (await _demande(client, a, demande["id"]))["devis_id"]
    url = f"/devis/{devis_id}"
    ligne = (await _ok(await client.get(url, headers=a.auth)))["lignes"][0]
    adresse = f"{url}/lignes/{ligne['id']}"
    assert ligne["faible_confiance_ia"] is True

    # Corriger la quantité ne vaut pas vérification.
    apres = await _ok(await client.patch(adresse, json={"quantite": "2"}, headers=a.auth))
    assert apres["lignes"][0]["faible_confiance_ia"] is True
    # Le signalement ne se remet jamais, ni par null.
    for invalide in (False, None, "oui"):
        r = await client.patch(adresse, json={"verifiee": invalide}, headers=a.auth)
        assert r.status_code == 422, invalide
    # Autre entreprise : ligne introuvable (RLS), signalement intact.
    r = await client.patch(adresse, json={"verifiee": True}, headers=b.auth)
    assert r.status_code == 404
    assert (await _ok(await client.get(url, headers=a.auth)))["lignes"][0]["faible_confiance_ia"]

    apres = await _ok(
        await client.patch(adresse, json={"verifiee": True, "quantite": "3"}, headers=a.auth)
    )
    assert apres["lignes"][0]["faible_confiance_ia"] is False
    assert Decimal(apres["lignes"][0]["quantite"]) == Decimal("3")


async def test_designation_identique_au_catalogue_sans_reference(
    client: AsyncClient, compte: Compte
) -> None:
    """Modèle local qui recopie la désignation du catalogue sans remplir la référence : le
    code la rapproche (identité exacte, casse et accents ignorés), jamais un terme voisin."""
    gravats = await _prestation(
        client,
        compte,
        designation="Évacuation des gravats",
        type_ligne="FORFAIT",
        unite="FORFAIT",
        prix_unitaire_ht="180.00",
    )
    await _prestation(client, compte, designation="Peinture", prix_unitaire_ht="12.00")
    extracteur = ExtracteurFixe(
        {
            "objet": None,
            "lignes": [
                {"designation": "EVACUATION DES GRAVATS", "reference_catalogue": None,
                 "quantite": "1", "unite": "FORFAIT", "type_ligne": "FORFAIT"},
                # Désignation voisine : jamais rapprochée.
                {"designation": "Peinture murale", "reference_catalogue": None,
                 "quantite": "20", "unite": "M2", "type_ligne": "MAIN_OEUVRE"},
                # Référence inconnue : la désignation exacte prend le relais.
                {"designation": "Peinture", "reference_catalogue": "Peinture glycéro",
                 "quantite": "5", "unite": "M2", "type_ligne": "MAIN_OEUVRE"},
            ],
        }
    )  # fmt: skip
    demande = (await _ecrit(client, compte, "dicté")).json()
    await _traiter(compte, Fournisseurs(SimulateurTranscription(), extracteur))

    suivi = await _demande(client, compte, demande["id"])
    devis = await _ok(await client.get(f"/devis/{suivi['devis_id']}", headers=compte.auth))
    lignes = devis["lignes"]
    assert lignes[0]["prestation_catalogue_id"] == gravats["id"]
    assert Decimal(lignes[0]["prix_unitaire_ht"]) == Decimal("180.00")
    assert lignes[1]["prestation_catalogue_id"] is None and lignes[1]["prix_unitaire_ht"] is None
    assert Decimal(lignes[2]["prix_unitaire_ht"]) == Decimal("12.00")


def test_consigne_du_modele_interdit_les_prix() -> None:
    assert "N'invente JAMAIS de prix" in PROMPT_EXTRACTION


# ---------------------------------------------------------------------------
# Client, type et adresse cités dans la dictée (DEC-049)
# ---------------------------------------------------------------------------


def _reponse_citant(client_cite: object, **plus: object) -> dict[str, Any]:
    ligne = {"designation": "Nettoyage", "quantite": "1", "unite": "FORFAIT",
             "type_ligne": "FORFAIT"}  # fmt: skip
    return {"objet": "Salle de bain", "client": client_cite, "lignes": [ligne], **plus}


async def _dictee_traitee(
    client: AsyncClient, compte: Compte, reponse: object
) -> tuple[dict[str, Any], dict[str, Any]]:
    demande = (await _ecrit(client, compte, "dicté")).json()
    await _traiter(compte, Fournisseurs(SimulateurTranscription(), ExtracteurFixe(reponse)))
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "PRET", suivi["erreur_message"]
    devis = await _ok(await client.get(f"/devis/{suivi['devis_id']}", headers=compte.auth))
    assert devis["demande_source_id"] == demande["id"]
    return suivi, devis


async def test_client_cite_rattache_seulement_s_il_porte_exactement_ce_nom(
    client: AsyncClient, compte: Compte
) -> None:
    garnier = await _client(client, compte, nom_ou_raison_sociale="GARNIER")
    brehat = await _client(client, compte, nom_ou_raison_sociale="Hélène Bréhat")
    await _client(client, compte, nom_ou_raison_sociale="DUPONT Jean")
    await _client(client, compte, nom_ou_raison_sociale="Martin")
    await _client(client, compte, nom_ou_raison_sociale="MARTIN")
    attendus = {
        "M. Garnier": garnier["id"],  # civilité et casse ignorées
        "Mme brehat helene": brehat["id"],  # ordre des mots et accents ignorés
        "M. Dupont": None,  # nom partiel : jamais un client voisin
        "M. Garniers": None,
        "Monsieur Martin": None,  # deux clients de ce nom : l'artisan choisit
        "Madame": None,  # civilité seule
    }
    for cite, attendu in attendus.items():
        suivi, devis = await _dictee_traitee(client, compte, _reponse_citant(cite))
        assert devis["client_id"] == attendu, cite
        assert devis["chantier_id"] is None  # le chantier reste au choix de l'artisan
        assert suivi["client_cite"] == cite
    assert len(await _liste(await client.get("/clients", headers=compte.auth))) == 5


async def test_elements_cites_gardes_sur_la_demande_sans_creer_de_client(
    client: AsyncClient, compte: Compte
) -> None:
    suivi, devis = await _dictee_traitee(
        client,
        compte,
        _reponse_citant(
            "  SCI   Les Tilleuls ", type_client="PRO", adresse_chantier="12 rue des Lilas, Nantes"
        ),
    )
    assert (suivi["client_cite"], suivi["type_client_cite"], suivi["adresse_citee"]) == (
        "SCI Les Tilleuls",
        "PRO",
        "12 rue des Lilas, Nantes",
    )
    assert devis["client_id"] is None  # l'IA ne crée jamais de client (US-15, RG_01)
    assert await _liste(await client.get("/clients", headers=compte.auth)) == []

    # Éléments mal formés : ignorés, la dictée aboutit quand même.
    for reponse in (
        _reponse_citant("x" * 300, type_client="ENTREPRISE", adresse_chantier="   "),
        _reponse_citant(42, type_client=["PRO"], adresse_chantier={"rue": "Haute"}),
        {"objet": None, "lignes": [{"designation": "Nettoyage"}]},  # champs absents
    ):
        suivi, devis = await _dictee_traitee(client, compte, reponse)
        assert (suivi["client_cite"], suivi["type_client_cite"], suivi["adresse_citee"]) == (
            None,
            None,
            None,
        )
        assert devis["client_id"] is None


async def test_remarques_dictees_en_note_interne_du_devis(
    client: AsyncClient, compte: Compte
) -> None:
    """DEC-050 : accès, contraintes, délais… deviennent une note interne du devis, jamais
    imprimée ; rien n'est créé sans remarque."""
    _, devis = await _dictee_traitee(
        client,
        compte,
        _reponse_citant(None, remarques="  Accès par la cour,\n prévoir une bâche.  "),
    )
    [note] = devis["notes"]
    assert note["texte"] == "Accès par la cour, prévoir une bâche."
    _, devis = await _dictee_traitee(client, compte, _reponse_citant(None, remarques="  "))
    assert devis["notes"] == []
    _, devis = await _dictee_traitee(client, compte, _reponse_citant(None, remarques="x" * 1001))
    assert devis["notes"] == []  # trop long : ignoré, la dictée aboutit quand même


async def test_client_d_une_autre_entreprise_jamais_rattache(
    client: AsyncClient, compte: Compte, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    autre = await _compte_ia(client, outbox, registre)
    await _client(client, autre, nom_ou_raison_sociale="Garnier")
    suivi, devis = await _dictee_traitee(client, compte, _reponse_citant("M. Garnier"))
    assert devis["client_id"] is None  # RLS : les clients de B sont invisibles pour A
    resp = await client.get(f"/demandes/{suivi['id']}", headers=autre.auth)
    assert resp.status_code == 404  # et la demande de A, avec son client cité, pour B


async def test_vocabulaire_du_catalogue_transmis_au_transcripteur(
    client: AsyncClient, compte: Compte
) -> None:
    await _prestation(client, compte, designation="Pose de carrelage sol", prix_unitaire_ht="45")
    await _client(client, compte, nom_ou_raison_sociale="Garnier")

    class TranscripteurEspion:
        vocabulaire: str | None = None

        async def transcrire(self, audio_: bytes, type_mime: str, vocabulaire: str = "") -> str:
            self.vocabulaire = vocabulaire
            return "Pose de carrelage sol chez M. Garnier"

    espion = TranscripteurEspion()
    await _vocal(client, compte)
    await _traiter(compte, Fournisseurs(espion, SimulateurExtraction()))
    assert espion.vocabulaire is not None and "Pose de carrelage sol" in espion.vocabulaire
    assert "Garnier" not in espion.vocabulaire  # jamais le fichier clients


# ---------------------------------------------------------------------------
# Erreurs, « Réessayer » et reprise (US-09)
# ---------------------------------------------------------------------------


async def test_erreur_puis_reessayer(client: AsyncClient, compte: Compte) -> None:
    demande = (await _ecrit(client, compte, f"3 prises, {PHRASE_PANNE_SIMULEE}")).json()
    pas_en_erreur = await client.post(f"/demandes/{demande['id']}/reessayer", headers=compte.auth)
    assert pas_en_erreur.status_code == 409

    await _traiter(compte)
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "ERREUR" and suivi["nb_tentatives"] == 1
    assert suivi["erreur_message"] == "Panne simulée du fournisseur d'IA."

    relance = await client.post(f"/demandes/{demande['id']}/reessayer", headers=compte.auth)
    assert relance.status_code == 200, relance.text
    assert relance.json()["statut"] == "ENVOYE" and relance.json()["erreur_message"] is None

    # Réponse inexploitable, puis aucune ligne comprise : erreurs claires, pas de devis.
    for reponse, message in (({"lignes": "n'importe quoi"}, "inexploitable"),
                             ({"lignes": []}, "Aucune prestation")):  # fmt: skip
        await _traiter(compte, Fournisseurs(SimulateurTranscription(), ExtracteurFixe(reponse)))
        suivi = await _demande(client, compte, demande["id"])
        assert suivi["statut"] == "ERREUR" and message in suivi["erreur_message"]
        assert suivi["devis_id"] is None
        await _ok(await client.post(f"/demandes/{demande['id']}/reessayer", headers=compte.auth))

    extracteur = ExtracteurFixe({"lignes": [{"designation": "Prise", "quantite": "3"}]})
    await _traiter(compte, Fournisseurs(SimulateurTranscription(), extracteur))
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "PRET" and suivi["nb_tentatives"] == 3
    devis = await _ok(await client.get(f"/devis/{suivi['devis_id']}", headers=compte.auth))
    [ligne] = devis["lignes"]  # unité et type devinés : faible confiance (US-13)
    assert (ligne["unite"], ligne["type_ligne"], ligne["faible_confiance_ia"]) == (
        "UNITE",
        "FOURNITURE",
        True,
    )
    deja_pret = await client.post(f"/demandes/{demande['id']}/reessayer", headers=compte.auth)
    assert deja_pret.status_code == 409


async def test_echec_de_transcription_et_brouillon_refuse(
    client: AsyncClient, compte: Compte
) -> None:
    class TranscripteurEnPanne:
        async def transcrire(self, audio_: bytes, type_mime: str, vocabulaire: str = "") -> str:
            raise FournisseurIndisponible("Service de transcription indisponible.")

    vocal = (await _vocal(client, compte)).json()
    await _traiter(compte, Fournisseurs(TranscripteurEnPanne(), SimulateurExtraction()))
    suivi = await _demande(client, compte, vocal["id"])
    assert suivi["statut"] == "ERREUR" and suivi["texte"] is None
    assert suivi["erreur_message"] == "Service de transcription indisponible."

    # Profil sans taux de TVA par défaut : m5 refuse le brouillon, l'artisan est prévenu.
    await _ok(
        await client.patch("/entreprise", json={"taux_tva_defaut": None}, headers=compte.auth)
    )
    await _ok(await client.post(f"/demandes/{vocal['id']}/reessayer", headers=compte.auth))
    await _traiter(compte)
    suivi = await _demande(client, compte, vocal["id"])
    assert suivi["statut"] == "ERREUR" and "taux de TVA" in suivi["erreur_message"]
    assert suivi["texte"] == TRANSCRIPTION_SIMULEE  # transcription gardée pour la reprise
    assert suivi["devis_id"] is None
    assert await _liste(await client.get("/devis", headers=compte.auth)) == []


async def test_reprise_apres_arret_du_worker(client: AsyncClient, compte: Compte) -> None:
    demande = (await _ecrit(client, compte)).json()

    async def reclamer(bail: timedelta) -> repo.DemandeReclamee | None:
        async with file_transaction() as s:
            return await repo.reclamer(
                s, bail=bail, max_tentatives=3, entreprise_id=compte.entreprise_id
            )

    # Réclamée puis abandonnée (worker arrêté) : invisible tant que le bail court…
    premiere = await reclamer(timedelta(minutes=10))
    assert premiere is not None and premiere.statut == "EXTRACTION"
    assert await reclamer(timedelta(minutes=10)) is None
    # …reprise à son étape une fois le bail écoulé, la tentative comptée.
    for tentatives in (1, 2):
        reprise = await reclamer(timedelta(0))
        assert reprise is not None and reprise.statut == "EXTRACTION"
        assert (await _demande(client, compte, demande["id"]))["nb_tentatives"] == tentatives
    # Trop d'interruptions : ERREUR au lieu de boucler, « Réessayer » possible.
    abandon = await reclamer(timedelta(0))
    assert abandon is not None and abandon.statut == "ERREUR"
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "ERREUR" and "interrompu" in suivi["erreur_message"]
    assert await reclamer(timedelta(0)) is None

    # Le premier worker se réveille : il ne réécrit pas la demande abandonnée entre-temps.
    assert await worker.traiter(SIMULATEUR, premiere) is None
    suivi = await _demande(client, compte, demande["id"])
    assert suivi["statut"] == "ERREUR" and suivi["devis_id"] is None

    await _ok(await client.post(f"/demandes/{demande['id']}/reessayer", headers=compte.auth))
    await _traiter(compte)
    assert (await _demande(client, compte, demande["id"]))["statut"] == "PRET"


async def test_deux_workers_ne_prennent_jamais_la_meme_demande(
    client: AsyncClient, compte: Compte
) -> None:
    ids = {(await _ecrit(client, compte)).json()["id"] for _ in range(2)}

    async def reclamer(s: AsyncSession) -> repo.DemandeReclamee | None:
        bail = timedelta(minutes=10)
        return await repo.reclamer(
            s, bail=bail, max_tentatives=3, entreprise_id=compte.entreprise_id
        )

    async with file_transaction() as s1:
        d1 = await reclamer(s1)
        async with file_transaction() as s2:  # verrou de s1 encore tenu
            d2 = await reclamer(s2)
            async with file_transaction() as s3:
                d3 = await reclamer(s3)
    assert d1 is not None and d2 is not None and d3 is None
    assert {str(d1.demande_id), str(d2.demande_id)} == ids


async def test_file_sans_contexte_ne_voit_aucune_ligne(compte: Compte) -> None:
    """La transaction de file (app_user sans tenant) ne lit rien en direct : fail-closed."""
    async with file_transaction() as s:
        assert (await s.execute(text("SELECT count(*) FROM demande_source"))).scalar_one() == 0


# ---------------------------------------------------------------------------
# Isolation entre deux entreprises (RG_06)
# ---------------------------------------------------------------------------


async def test_isolation_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_ia(client, outbox, registre)
    b = await _compte_ia(client, outbox, registre)
    cle = uuid4()
    demande_a = (await _ecrit(client, a, cle=cle)).json()
    # Même clé dans une autre entreprise : demande distincte (clé propre à chaque entreprise).
    meme_cle_b = await _ecrit(client, b, cle=cle)
    assert meme_cle_b.status_code == 202 and meme_cle_b.json()["id"] != demande_a["id"]

    for route in (f"/demandes/{demande_a['id']}",):
        assert (await client.get(route, headers=b.auth)).status_code == 404
    relance = await client.post(f"/demandes/{demande_a['id']}/reessayer", headers=b.auth)
    assert relance.status_code == 404
    liste_b = await _liste(await client.get("/demandes", headers=b.auth))
    assert [d["id"] for d in liste_b] == [meme_cle_b.json()["id"]]

    # Le worker crée le brouillon chez A, invisible pour B.
    await _traiter(a)
    devis_id = (await _demande(client, a, demande_a["id"]))["devis_id"]
    assert devis_id is not None
    assert (await client.get(f"/devis/{devis_id}", headers=b.auth)).status_code == 404
    assert (await _demande(client, b, meme_cle_b.json()["id"]))["statut"] == "ENVOYE"

    # En base, sous le contexte de B : la demande de A est hors d'atteinte.
    async with tenant_transaction(b.entreprise_id, b.utilisateur_id) as s:
        for sql in (
            "SELECT id FROM demande_source WHERE id = :id",
            "UPDATE demande_source SET statut = 'ENVOYE' WHERE id = :id RETURNING id",
            "SELECT id FROM saisie_ecrite WHERE id = :id",
            "DELETE FROM demande_source WHERE id = :id RETURNING id",
        ):
            assert (await s.execute(text(sql), {"id": demande_a["id"]})).all() == [], sql
    assert (await _demande(client, a, demande_a["id"]))["statut"] == "PRET"


# ---------------------------------------------------------------------------
# Unitaires : formats audio et simulateur
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("debut", "attendu"),
    [
        (b"\x1a\x45\xdf\xa3", "audio/webm"),
        (b"OggS\x00", "audio/ogg"),
        (b"\x00\x00\x00\x20ftypM4A ", "audio/mp4"),
        (b"ID3\x04", "audio/mpeg"),
        (b"\xff\xfb\x90", "audio/mpeg"),
        (b"RIFF\x00\x00\x00\x00WAVEfmt ", "audio/wav"),
        (b"%PDF-1.7", None),
        (b"<svg", None),
        (b"", None),
    ],
)
def test_format_audio_lu_dans_le_contenu(debut: bytes, attendu: str | None) -> None:
    format_audio = audio.reconnaitre(debut + b"\x00" * 16)
    assert (format_audio.type_mime if format_audio else None) == attendu


async def test_simulateur_deterministe() -> None:
    catalogue = [EntreeCatalogue("Prise électrique", "FOURNITURE", "UNITE", ("prise",))]
    brut = await SimulateurExtraction().extraire(
        "Pose de 2 h; 3 PRISES électriques puis 1,25 ml de plinthe. Nettoyage", catalogue
    )
    assert brut == await SimulateurExtraction().extraire(
        "Pose de 2 h; 3 PRISES électriques puis 1,25 ml de plinthe. Nettoyage", catalogue
    )
    assert isinstance(brut, dict)
    lignes = brut["lignes"]
    assert [(lg["quantite"], lg["unite"], lg["reference_catalogue"]) for lg in lignes] == [
        ("1", "UNITE", None),
        ("3", "UNITE", "prise"),  # alias contenu dans « 3 PRISES électriques »
        ("1.25", "ML", None),
        ("1", "UNITE", None),
    ]
    assert [lg["faible_confiance"] for lg in lignes] == [True, False, False, True]
    assert all("prix" not in cle for lg in lignes for cle in lg)
    with pytest.raises(FournisseurIndisponible):
        await SimulateurTranscription().transcrire(b"", "audio/webm")


# ---------------------------------------------------------------------------
# Migration 0008
# ---------------------------------------------------------------------------

_ETAT_0008 = """
SELECT p.prosecdef AS definer,
       has_function_privilege('app_user', p.oid, 'EXECUTE') AS app,
       has_function_privilege('auth_user', p.oid, 'EXECUTE') AS auth,
       has_function_privilege('backoffice_user', p.oid, 'EXECUTE') AS backoffice
  FROM pg_proc p WHERE p.proname = 'reclamer_demande'
"""


async def _etat_0008(url_owner: str) -> asyncpg.Record | None:
    conn = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        return await conn.fetchrow(_ETAT_0008)
    finally:
        await conn.close()


async def test_migration_0008_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0007")
    assert await _etat_0008(base_jetable) is None

    await alembic(base_jetable, "upgrade", "0008")
    etat = await _etat_0008(base_jetable)
    assert etat is not None
    assert dict(etat) == {"definer": True, "app": True, "auth": False, "backoffice": False}

    await alembic(base_jetable, "downgrade", "0007")
    assert await _etat_0008(base_jetable) is None
