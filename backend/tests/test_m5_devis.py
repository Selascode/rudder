"""m5_devis : création, lignes, totaux, cycle de vie, numérotation et isolation (RG_01 à RG_06).

API : création manuelle (US-16), lignes et prix « À renseigner » (US-13, US-17), remises et
totaux recalculés par le serveur (RG_03), validation explicite et numéro sans trou (RG_01,
RG_04), immuabilité et nouvelle version (RG_05), retour client, archivage, suppression,
duplication (US-18 à US-20), recherche (US-33). Base : isolation A/B (RG_06).
"""

import asyncio
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import asyncpg
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.database import tenant_transaction
from app.core.erreurs_sql import sqlstate
from tests.conftest import OutboxEmailSender, RegistreComptes
from tests.outils_migrations import alembic, dsn_asyncpg
from tests.test_m1_auth import Compte, _compte_verifie, _profil_complet

MEDIATEUR = "CM2C, 14 rue Saint-Jean, 75017 Paris"
ADRESSE = "12 rue des Lilas, 69003 Lyon"
LIBRE = {"designation": "Dépose ancienne baignoire", "type_ligne": "FORFAIT", "unite": "FORFAIT"}


def _annee() -> int:
    return datetime.now(ZoneInfo("Europe/Paris")).year


async def _ok(reponse: Any, code: int = 200) -> dict[str, Any]:
    assert reponse.status_code == code, reponse.text
    donnees: dict[str, Any] = reponse.json()
    return donnees


async def _liste(reponse: Any) -> list[dict[str, Any]]:
    assert reponse.status_code == 200, reponse.text
    donnees: list[dict[str, Any]] = reponse.json()
    return donnees


async def _compte_pret(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    registre: RegistreComptes,
    **profil: object,
) -> Compte:
    """Compte vérifié, profil légal complet (assujetti, 20 %) et médiateur renseigné."""
    compte = await _compte_verifie(client, outbox, registre)
    corps = {**_profil_complet(), "mediateur_consommation": MEDIATEUR, **profil}
    await _ok(await client.patch("/entreprise", json=corps, headers=compte.auth))
    return compte


async def _client(client: AsyncClient, compte: Compte, **champs: object) -> dict[str, Any]:
    corps = {
        "nom_ou_raison_sociale": "DUPONT Jean",
        "type_client": "PARTICULIER",
        "adresse_facturation": ADRESSE,
        "chantier": {"libelle": "Salle de bain", "adresse_chantier": ADRESSE},
        **champs,
    }
    return await _ok(await client.post("/clients", json=corps, headers=compte.auth), 201)


async def _prestation(client: AsyncClient, compte: Compte, **champs: object) -> dict[str, Any]:
    corps = {
        "designation": "Pose de carrelage",
        "type_ligne": "MAIN_OEUVRE",
        "unite": "M2",
        **champs,
    }
    return await _ok(await client.post("/prestations", json=corps, headers=compte.auth), 201)


async def _devis(client: AsyncClient, compte: Compte, **corps: object) -> dict[str, Any]:
    return await _ok(await client.post("/devis", json=corps, headers=compte.auth), 201)


async def _devis_valide(client: AsyncClient, compte: Compte, client_id: str) -> dict[str, Any]:
    d = await _devis(
        client, compte, client_id=client_id, lignes=[{**LIBRE, "prix_unitaire_ht": "100.00"}]
    )
    return await _ok(await client.post(f"/devis/{d['id']}/valider", headers=compte.auth))


async def _marquer_envoye(compte: Compte, devis_id: str) -> None:
    """Le passage en ENVOYE appartient à m6 (PDF obligatoire) : simulé ici en base."""
    async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
        await s.execute(
            text("UPDATE devis SET statut = 'ENVOYE', pdf_url = 'devis/test.pdf' WHERE id = :id"),
            {"id": devis_id},
        )


async def _audit(compte: Compte, devis_id: str) -> list[tuple[str, str, UUID | None]]:
    async with tenant_transaction(compte.entreprise_id) as s:
        lignes = await s.execute(
            text(
                "SELECT action, nouveau_statut, utilisateur_id FROM journal_audit "
                "WHERE devis_id = :d ORDER BY horodatage, id"
            ),
            {"d": devis_id},
        )
        return [(r.action, r.nouveau_statut, r.utilisateur_id) for r in lignes]


# ---------------------------------------------------------------------------
# Migration 0005 : creer_nouvelle_version utilisable par app_user (DEC-032)
# ---------------------------------------------------------------------------

_ETAT_0005 = """
SELECT
  pg_get_functiondef('creer_nouvelle_version(uuid)'::regprocedure) AS fonction,
  (SELECT proacl::text FROM pg_proc
    WHERE oid = 'creer_nouvelle_version(uuid)'::regprocedure) AS droits,
  (SELECT prosecdef FROM pg_proc
    WHERE oid = 'creer_nouvelle_version(uuid)'::regprocedure) AS security_definer,
  has_table_privilege('app_user', 'dossier_devis', 'UPDATE') AS app_user_update_dossier
"""


async def _etat_0005(url_owner: str) -> asyncpg.Record:
    conn = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        etat = await conn.fetchrow(_ETAT_0005)
    finally:
        await conn.close()
    assert etat is not None
    return etat


async def test_migration_0005_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0004")
    avant = await _etat_0005(base_jetable)
    assert "FROM dossier_devis WHERE id = src.dossier_id FOR UPDATE" in avant["fonction"]

    await alembic(base_jetable, "upgrade", "0005")
    apres = await _etat_0005(base_jetable)
    assert "FROM dossier_devis WHERE id = src.dossier_id FOR UPDATE" not in apres["fonction"]
    assert "PERFORM 1 FROM devis WHERE dossier_id = src.dossier_id FOR UPDATE" in apres["fonction"]
    # Moindre privilège : toujours SECURITY INVOKER (RLS appliqué), aucun droit ajouté.
    assert apres["security_definer"] is False
    assert apres["app_user_update_dossier"] is False
    assert apres["droits"] == avant["droits"]
    # Seule la ligne du verrou change.
    assert apres["fonction"].count("\n") == avant["fonction"].count("\n") + 1

    await alembic(base_jetable, "downgrade", "0004")
    retour = await _etat_0005(base_jetable)
    assert retour["fonction"] == avant["fonction"], "doit revenir à la version du MPD"


# ---------------------------------------------------------------------------
# Création, lignes et totaux (US-16, US-13, US-17, RG_02, RG_03)
# ---------------------------------------------------------------------------


async def test_creation_manuelle_depuis_le_catalogue_et_en_saisie_libre(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    carrelage = await _prestation(client, compte, prix_unitaire_ht="45.50")
    sans_prix = await _prestation(client, compte, designation="Joint silicone", unite="ML")

    d = await _devis(
        client,
        compte,
        client_id=cli["id"],
        chantier_id=cli["chantiers"][0]["id"],
        objet="Rénovation salle de bain",
        lignes=[
            {"prestation_id": carrelage["id"], "quantite": "12.5"},
            {"prestation_id": sans_prix["id"], "quantite": "4", "taux_tva": "10"},
            {**LIBRE, "prix_unitaire_ht": "150.00", "taux_tva": "10"},
        ],
    )
    assert (d["statut"], d["mode_creation"], d["numero"], d["numero_dossier"]) == (
        "BROUILLON",
        "MANUEL",
        None,
        None,
    )
    assert (d["client_nom"], d["chantier_libelle"]) == ("DUPONT Jean", "Salle de bain")
    l1, l2, l3 = d["lignes"]
    # US-24 : la ligne recopie la prestation ; taux par défaut de l'entreprise (20 %).
    assert (l1["prestation_catalogue_id"], l1["designation"], l1["unite"]) == (
        carrelage["id"],
        "Pose de carrelage",
        "M2",
    )
    assert (l1["prix_unitaire_ht"], l1["taux_tva"], l1["total_ligne_ht"]) == (
        "45.50",
        "20.00",
        "568.75",
    )
    # RG_02 : prestation sans prix => « À renseigner », jamais de prix inventé.
    assert (l2["prix_unitaire_ht"], l2["prix_a_renseigner"], l2["total_ligne_ht"]) == (
        None,
        True,
        "0.00",
    )
    assert [lg["ordre"] for lg in d["lignes"]] == [1, 2, 3]
    assert d["totaux_tva"] == [
        {"taux_tva": "10.00", "base_ht": "150.00", "montant_tva": "15.00"},
        {"taux_tva": "20.00", "base_ht": "568.75", "montant_tva": "113.75"},
    ]
    assert (d["total_ht"], d["total_tva"], d["total_ttc"]) == ("718.75", "128.75", "847.50")
    assert d["blocages_validation"] == ["1 prix « À renseigner » à compléter (RG_02)."]

    # US-17 : saisie du prix manquant ; totaux recalculés par le serveur.
    d = await _ok(
        await client.patch(
            f"/devis/{d['id']}/lignes/{l2['id']}",
            json={"prix_unitaire_ht": "8.90"},
            headers=compte.auth,
        )
    )
    assert (d["lignes"][1]["prix_a_renseigner"], d["lignes"][1]["total_ligne_ht"]) == (
        False,
        "35.60",
    )
    assert (d["total_ht"], d["total_tva"], d["total_ttc"]) == ("754.35", "132.31", "886.66")
    assert d["blocages_validation"] == []

    # Le prix peut être retiré : la ligne redevient « À renseigner ».
    d = await _ok(
        await client.patch(
            f"/devis/{d['id']}/lignes/{l2['id']}",
            json={"prix_unitaire_ht": None},
            headers=compte.auth,
        )
    )
    assert d["lignes"][1]["prix_a_renseigner"] is True
    assert d["total_ht"] == "718.75"
    assert await _ok(await client.get(f"/devis/{d['id']}", headers=compte.auth)) == d


async def test_remises_de_ligne_et_globale_recalculees(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    d = await _devis(
        client,
        compte,
        lignes=[
            {**LIBRE, "prix_unitaire_ht": "400.00"},
            {**LIBRE, "designation": "Fourniture", "prix_unitaire_ht": "200.00", "taux_tva": "10"},
        ],
    )
    url = f"/devis/{d['id']}"
    l1 = d["lignes"][0]["id"]

    d = await _ok(
        await client.patch(
            f"{url}/lignes/{l1}",
            json={"remise": {"type": "POURCENTAGE", "valeur": "10"}},
            headers=compte.auth,
        )
    )
    assert d["lignes"][0]["remise"] == {"type": "POURCENTAGE", "valeur": "10.00"}
    assert d["lignes"][0]["total_ligne_ht"] == "360.00"

    d = await _ok(
        await client.patch(
            url, json={"remise_globale": {"type": "MONTANT", "valeur": "56"}}, headers=compte.auth
        )
    )
    # DEC-030 : 56 € répartis au prorata (360 / 200) : 36,00 et 20,00.
    assert (d["sous_total_ht"], d["remise_globale_ht"]) == ("560.00", "56.00")
    assert d["totaux_tva"] == [
        {"taux_tva": "10.00", "base_ht": "180.00", "montant_tva": "18.00"},
        {"taux_tva": "20.00", "base_ht": "324.00", "montant_tva": "64.80"},
    ]
    assert (d["total_ht"], d["total_tva"], d["total_ttc"]) == ("504.00", "82.80", "586.80")

    # Supprimer une ligne recalcule tout ; une remise globale trop forte est refusée.
    resp = await client.delete(f"{url}/lignes/{l1}", headers=compte.auth)
    d = await _ok(resp)
    assert (d["total_ht"], d["total_tva"], d["total_ttc"]) == ("144.00", "14.40", "158.40")
    resp = await client.patch(
        url, json={"remise_globale": {"type": "MONTANT", "valeur": "200.01"}}, headers=compte.auth
    )
    assert resp.status_code == 422
    assert "remise globale" in resp.json()["detail"]

    d = await _ok(await client.patch(url, json={"remise_globale": None}, headers=compte.auth))
    assert (d["remise_globale"], d["total_ht"]) == (None, "200.00")


@pytest.mark.parametrize(
    "corps",
    [
        {**LIBRE, "prix_unitaire_ht": 45.5},  # nombre JSON : refusé (RG_03)
        {**LIBRE, "prix_unitaire_ht": "-1"},
        {**LIBRE, "quantite": "0"},
        {**LIBRE, "quantite": "1.234"},
        {**LIBRE, "taux_tva": "101"},
        {**LIBRE, "remise": {"type": "POURCENTAGE", "valeur": "100.01"}},
        {**LIBRE, "remise": {"type": "AUTRE", "valeur": "1"}},
        {"designation": "Sans type"},
        {"prestation_id": str(uuid4()), "designation": "Surcharge"},
        {**LIBRE, "total_ligne_ht": "10"},
    ],
)
async def test_lignes_invalides_refusees(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes, corps: Any
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    d = await _devis(client, compte)
    resp = await client.post(f"/devis/{d['id']}/lignes", json=corps, headers=compte.auth)
    assert resp.status_code == 422, resp.text


async def test_remise_de_ligne_superieure_au_montant_refusee(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    d = await _devis(client, compte)
    corps = {**LIBRE, "prix_unitaire_ht": "10", "remise": {"type": "MONTANT", "valeur": "11"}}
    resp = await client.post(f"/devis/{d['id']}/lignes", json=corps, headers=compte.auth)
    assert resp.status_code == 422
    assert "remise de la ligne" in resp.json()["detail"]
    lu = await _ok(await client.get(f"/devis/{d['id']}", headers=compte.auth))
    assert lu["lignes"] == []  # rien n'est gardé de la requête refusée


async def test_franchise_en_base_tva_a_zero(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(
        client,
        outbox,
        registre,
        regime_tva="FRANCHISE_BASE",
        taux_tva_defaut=None,
        numero_tva_intracom=None,
    )
    d = await _devis(client, compte, lignes=[{**LIBRE, "prix_unitaire_ht": "100"}])
    assert (d["lignes"][0]["taux_tva"], d["total_tva"], d["total_ttc"]) == (
        "0.00",
        "0.00",
        "100.00",
    )
    corps = {**LIBRE, "prix_unitaire_ht": "100", "taux_tva": "20"}
    resp = await client.post(f"/devis/{d['id']}/lignes", json=corps, headers=compte.auth)
    assert resp.status_code == 422
    assert "293 B" in resp.json()["detail"]


async def test_taux_exige_sans_taux_par_defaut(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_verifie(client, outbox, registre)  # profil vide : aucun taux
    resp = await client.post("/devis", json={"lignes": [LIBRE]}, headers=compte.auth)
    assert resp.status_code == 422
    assert "taux de TVA" in resp.json()["detail"]
    d = await _devis(client, compte, lignes=[{**LIBRE, "taux_tva": "5.5"}])
    assert d["lignes"][0]["taux_tva"] == "5.50"
    assert (
        "Complétez le profil de l'entreprise (mentions légales obligatoires)."
        in d["blocages_validation"]
    )


async def test_ajouter_une_ligne_au_catalogue(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    d = await _devis(client, compte, lignes=[{**LIBRE, "prix_unitaire_ht": "120"}])
    ligne = d["lignes"][0]["id"]
    url = f"/devis/{d['id']}/lignes/{ligne}/catalogue"

    d = await _ok(await client.post(url, headers=compte.auth))
    prestations = await _liste(await client.get("/prestations", headers=compte.auth))
    assert [(p["designation"], p["prix_unitaire_ht"]) for p in prestations] == [
        ("Dépose ancienne baignoire", "120.00")
    ]
    assert d["lignes"][0]["prestation_catalogue_id"] == prestations[0]["id"]
    assert (await client.post(url, headers=compte.auth)).status_code == 409

    # Même désignation déjà au catalogue : 409, rien n'est rattaché.
    autre = await _devis(client, compte, lignes=[LIBRE])
    url = f"/devis/{autre['id']}/lignes/{autre['lignes'][0]['id']}/catalogue"
    assert (await client.post(url, headers=compte.auth)).status_code == 409


# ---------------------------------------------------------------------------
# Client et chantier (US-15)
# ---------------------------------------------------------------------------


async def test_client_et_chantier_rattaches_et_controles(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    c1 = await _client(client, compte)
    c2 = await _client(client, compte, nom_ou_raison_sociale="MARTIN SARL", type_client="PRO")
    d = await _devis(client, compte, client_id=c1["id"], chantier_id=c1["chantiers"][0]["id"])
    url = f"/devis/{d['id']}"

    # Chantier d'un autre client : refusé.
    resp = await client.patch(
        url, json={"chantier_id": c2["chantiers"][0]["id"]}, headers=compte.auth
    )
    assert resp.status_code == 404
    # Changer de client retire le chantier du client précédent.
    d = await _ok(await client.patch(url, json={"client_id": c2["id"]}, headers=compte.auth))
    assert (d["client_nom"], d["chantier_id"]) == ("MARTIN SARL", None)
    resp = await client.patch(url, json={"client_id": str(uuid4())}, headers=compte.auth)
    assert resp.status_code == 404
    resp = await client.post(
        "/devis", json={"chantier_id": c1["chantiers"][0]["id"]}, headers=compte.auth
    )
    assert resp.status_code == 422


async def test_blocages_annonces_avant_validation(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre, mediateur_consommation=None)
    d = await _devis(client, compte)
    assert d["blocages_validation"] == ["Choisissez un client.", "Ajoutez au moins une ligne."]
    resp = await client.post(f"/devis/{d['id']}/valider", headers=compte.auth)
    assert resp.status_code == 409
    assert resp.json()["detail"].startswith("Validation impossible : Choisissez un client.")

    particulier = await _client(client, compte, adresse_facturation=None)
    pro = await _client(client, compte, nom_ou_raison_sociale="MARTIN SARL", type_client="PRO")
    url = f"/devis/{d['id']}"
    d = await _ok(
        await client.patch(url, json={"client_id": particulier["id"]}, headers=compte.auth)
    )
    assert d["blocages_validation"] == [
        "Ajoutez l'adresse de facturation du client.",
        "Client particulier : ajoutez le médiateur de la consommation au profil de l'entreprise.",
        "Ajoutez au moins une ligne.",
    ]
    d = await _ok(await client.patch(url, json={"client_id": pro["id"]}, headers=compte.auth))
    assert d["blocages_validation"][0].startswith("Client professionnel : indiquez les pénalités")
    d = await _ok(
        await client.patch(
            url,
            json={"penalites_retard": "Taux BCE + 10 points ; indemnité 40 €"},
            headers=compte.auth,
        )
    )
    assert d["blocages_validation"] == ["Ajoutez au moins une ligne."]
    assert (await _liste(await client.get("/devis", headers=compte.auth)))[0][
        "statut"
    ] == "BROUILLON"


# ---------------------------------------------------------------------------
# Validation, numérotation, immuabilité (RG_01, RG_04, RG_05, US-14, US-30)
# ---------------------------------------------------------------------------


async def test_validation_numero_snapshot_audit_et_devis_fige(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    d = await _devis(
        client, compte, client_id=cli["id"], lignes=[{**LIBRE, "prix_unitaire_ht": "100"}]
    )
    url = f"/devis/{d['id']}"

    d = await _ok(await client.post(f"{url}/soumettre", headers=compte.auth))
    assert d["statut"] == "A_VALIDER"
    d = await _ok(await client.post(f"{url}/brouillon", headers=compte.auth))
    assert d["statut"] == "BROUILLON"
    assert await _audit(compte, d["id"]) == []  # transitions d'édition non journalisées

    d = await _ok(await client.post(f"{url}/valider", headers=compte.auth))
    numero = f"D-{_annee()}-001"
    assert (d["statut"], d["numero"], d["numero_dossier"]) == ("VALIDE", numero, numero)
    assert d["valide_le"] and d["date_emission"] and d["date_validite"]
    assert d["snapshot_legal"]["client"]["adresse_facturation"] == ADRESSE
    assert d["snapshot_legal"]["entreprise"]["mediateur_consommation"] == MEDIATEUR
    assert d["conditions_paiement"] == _profil_complet()["conditions_paiement_defaut"]
    assert d["blocages_validation"] == []
    # US-14 : validation journalisée, attribuée à l'artisan connecté.
    assert await _audit(compte, d["id"]) == [("VALIDATION", "VALIDE", compte.utilisateur_id)]

    # RG_05 : plus rien ne change.
    ligne = d["lignes"][0]["id"]
    for resp in (
        await client.patch(url, json={"objet": "Autre"}, headers=compte.auth),
        await client.post(f"{url}/lignes", json=LIBRE, headers=compte.auth),
        await client.patch(f"{url}/lignes/{ligne}", json={"quantite": "2"}, headers=compte.auth),
        await client.delete(f"{url}/lignes/{ligne}", headers=compte.auth),
        await client.post(f"{url}/valider", headers=compte.auth),
        await client.delete(url, headers=compte.auth),
    ):
        assert resp.status_code == 409, resp.text
    assert await _ok(await client.get(url, headers=compte.auth)) == d


async def test_numerotation_continue_sans_trou_en_parallele(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """RG_04 : 6 validations simultanées donnent 001 à 006 ; une validation refusée par la
    base ne consomme aucun numéro (transaction annulée)."""
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    ids = []
    for _ in range(6):
        d = await _devis(
            client, compte, client_id=cli["id"], lignes=[{**LIBRE, "prix_unitaire_ht": "1"}]
        )
        ids.append(d["id"])

    # Refus au niveau de la base (devis sans ligne) : valider_devis() a incrémenté le
    # compteur, puis trg_devis_garde refuse ; tout est annulé.
    vide = await _devis(client, compte, client_id=cli["id"])
    with pytest.raises(DBAPIError) as exc:
        async with tenant_transaction(compte.entreprise_id, compte.utilisateur_id) as s:
            await s.execute(
                text("UPDATE devis SET statut = 'A_VALIDER' WHERE id = :id"), {"id": vide["id"]}
            )
            await s.execute(text("SELECT valider_devis(:id)"), {"id": vide["id"]})
    assert sqlstate(exc.value) == "23514"

    reponses = await asyncio.gather(
        *(client.post(f"/devis/{i}/valider", headers=compte.auth) for i in ids)
    )
    numeros = sorted([(await _ok(r))["numero"] for r in reponses])
    assert numeros == [f"D-{_annee()}-{n:03d}" for n in range(1, 7)]


async def test_nouvelle_version_et_liste_par_dossier(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    v1 = await _devis_valide(client, compte, cli["id"])
    brouillon = await _devis(client, compte)
    resp = await client.post(f"/devis/{brouillon['id']}/nouvelle-version", headers=compte.auth)
    assert resp.status_code == 409  # un brouillon se modifie directement

    v2 = await _ok(
        await client.post(f"/devis/{v1['id']}/nouvelle-version", headers=compte.auth), 201
    )
    assert (v2["dossier_id"], v2["numero_version"], v2["statut"]) == (
        v1["dossier_id"],
        2,
        "BROUILLON",
    )
    assert (v2["numero"], v2["numero_dossier"]) == (None, v1["numero"])
    assert [(x["designation"], x["total_ligne_ht"]) for x in v2["lignes"]] == [
        (LIBRE["designation"], "100.00")
    ]
    assert v2["totaux_tva"] == v1["totaux_tva"]
    assert [v["numero_version"] for v in v2["versions"]] == [1, 2]
    # Une seule version en cours par dossier.
    resp = await client.post(f"/devis/{v1['id']}/nouvelle-version", headers=compte.auth)
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Une version de ce devis est déjà en cours de modification."

    # La V1 reste intacte ; la liste ne montre que la dernière version de chaque dossier.
    assert (await _ok(await client.get(f"/devis/{v1['id']}", headers=compte.auth)))[
        "statut"
    ] == "VALIDE"
    liste = await _liste(await client.get("/devis", headers=compte.auth))
    assert sorted(x["id"] for x in liste) == sorted([v2["id"], brouillon["id"]])

    url = f"/devis/{v2['id']}"
    await _ok(
        await client.patch(
            f"{url}/lignes/{v2['lignes'][0]['id']}", json={"quantite": "2"}, headers=compte.auth
        )
    )
    v2 = await _ok(await client.post(f"{url}/valider", headers=compte.auth))
    # Même numéro de dossier, suffixe de version ; aucun nouveau numéro consommé.
    assert (v2["numero"], v2["total_ht"]) == (f"{v1['numero']}-V2", "200.00")
    autre = await _devis_valide(client, compte, cli["id"])
    assert autre["numero"] == f"D-{_annee()}-002"


async def test_nouvelles_versions_simultanees_une_seule_creee(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """DEC-032 : sans verrou sur le dossier, les versions du dossier sont verrouillées et les
    contraintes d'unicité servent de filet : une seule V2, l'autre demande reçoit 409."""
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    v1 = await _devis_valide(client, compte, cli["id"])
    reponses = await asyncio.gather(
        *(client.post(f"/devis/{v1['id']}/nouvelle-version", headers=compte.auth) for _ in range(4))
    )
    assert sorted(r.status_code for r in reponses) == [201, 409, 409, 409]
    lu = await _ok(await client.get(f"/devis/{v1['id']}", headers=compte.auth))
    assert [(v["numero_version"], v["statut"]) for v in lu["versions"]] == [
        (1, "VALIDE"),
        (2, "BROUILLON"),
    ]


async def test_retour_client_accepte_refuse(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    d = await _devis_valide(client, compte, cli["id"])
    url = f"/devis/{d['id']}"
    resp = await client.post(f"{url}/accepter", headers=compte.auth)
    assert resp.status_code == 409  # VALIDE : pas encore envoyé

    await _marquer_envoye(compte, d["id"])
    d = await _ok(await client.post(f"{url}/accepter", headers=compte.auth))
    assert (d["statut"], d["reponse_client_le"] is not None) == ("ACCEPTE", True)
    assert (await client.post(f"{url}/refuser", headers=compte.auth)).status_code == 409
    assert [a for a, _, _ in await _audit(compte, d["id"])] == [
        "VALIDATION",
        "ENVOI",
        "CHANGEMENT_STATUT",
    ]

    refuse = await _devis_valide(client, compte, cli["id"])
    await _marquer_envoye(compte, refuse["id"])
    refuse = await _ok(await client.post(f"/devis/{refuse['id']}/refuser", headers=compte.auth))
    assert refuse["statut"] == "REFUSE"
    # Un devis refusé peut être retravaillé dans une nouvelle version (US-19).
    v2 = await _ok(
        await client.post(f"/devis/{refuse['id']}/nouvelle-version", headers=compte.auth), 201
    )
    assert v2["numero_version"] == 2


async def test_archivage_et_suppression(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    cli = await _client(client, compte)
    valide = await _devis_valide(client, compte, cli["id"])
    brouillon = await _devis(client, compte, lignes=[LIBRE])

    # US-20 : un brouillon se supprime (dossier vide nettoyé), un devis validé s'archive.
    resp = await client.delete(f"/devis/{brouillon['id']}", headers=compte.auth)
    assert resp.status_code == 204
    assert (await client.get(f"/devis/{brouillon['id']}", headers=compte.auth)).status_code == 404
    async with tenant_transaction(compte.entreprise_id) as s:
        restant = await s.execute(
            text("SELECT count(*) FROM dossier_devis WHERE id = :d"), {"d": brouillon["dossier_id"]}
        )
        assert restant.scalar_one() == 0

    url = f"/devis/{valide['id']}"
    archive = await _ok(await client.post(f"{url}/archiver", headers=compte.auth))
    assert archive["archive_le"] is not None
    assert (await client.post(f"{url}/archiver", headers=compte.auth)).status_code == 409
    assert (await client.delete(url, headers=compte.auth)).status_code == 409
    assert await _liste(await client.get("/devis", headers=compte.auth)) == []
    archives = await _liste(await client.get("/devis?archives=true", headers=compte.auth))
    assert [x["id"] for x in archives] == [valide["id"]]
    assert [a for a, _, _ in await _audit(compte, valide["id"])] == ["VALIDATION", "ARCHIVAGE"]


async def test_dupliquer_pour_un_autre_client(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    c1 = await _client(client, compte)
    c2 = await _client(client, compte, nom_ou_raison_sociale="DURAND Léa")
    source = await _devis_valide(client, compte, c1["id"])

    copie = await _ok(
        await client.post(
            f"/devis/{source['id']}/dupliquer", json={"client_id": c2["id"]}, headers=compte.auth
        ),
        201,
    )
    assert copie["dossier_id"] != source["dossier_id"]
    assert (copie["statut"], copie["mode_creation"], copie["numero_version"]) == (
        "BROUILLON",
        "DUPLICATION",
        1,
    )
    assert (copie["client_nom"], copie["total_ttc"]) == ("DURAND Léa", source["total_ttc"])
    assert [x["designation"] for x in copie["lignes"]] == [
        x["designation"] for x in source["lignes"]
    ]
    sans_client = await _ok(
        await client.post(f"/devis/{source['id']}/dupliquer", headers=compte.auth), 201
    )
    assert sans_client["client_id"] is None
    copie = await _ok(await client.post(f"/devis/{copie['id']}/valider", headers=compte.auth))
    assert copie["numero"] == f"D-{_annee()}-002"  # nouveau dossier, numérotation propre


async def test_liste_recherche_et_filtres(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    c1 = await _client(client, compte)
    c2 = await _client(client, compte, nom_ou_raison_sociale="MARTIN 100%_SARL", type_client="PRO")
    valide = await _devis_valide(client, compte, c1["id"])
    cuisine = await _devis(client, compte, client_id=c2["id"], objet="Cuisine")

    async def ids(requete: str) -> list[str]:
        return [
            x["id"] for x in await _liste(await client.get(f"/devis{requete}", headers=compte.auth))
        ]

    assert await ids("") == [cuisine["id"], valide["id"]]  # le plus récent d'abord
    assert await ids("?statut=VALIDE") == [valide["id"]]
    assert await ids(f"?client_id={c2['id']}") == [cuisine["id"]]
    assert await ids("?q=dupont") == [valide["id"]]
    assert await ids(f"?q={valide['numero'][-5:]}") == [valide["id"]]
    assert await ids("?q=CUIS") == [cuisine["id"]]
    assert await ids("?q=100%25_") == [cuisine["id"]]  # % et _ cherchés tels quels
    assert await ids("?q=1%25S") == []  # sans échappement, « 1…S » trouverait MARTIN
    assert await ids("?decalage=1") == [valide["id"]]
    assert (await client.get("/devis?statut=PERDU", headers=compte.auth)).status_code == 422


# ---------------------------------------------------------------------------
# Isolation entre entreprises (RG_06)
# ---------------------------------------------------------------------------


async def test_isolation_api_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    a = await _compte_pret(client, outbox, registre)
    b = await _compte_pret(client, outbox, registre)
    cli_a = await _client(client, a)
    presta_a = await _prestation(client, a, prix_unitaire_ht="10")
    d = await _devis(client, a, client_id=cli_a["id"], lignes=[{**LIBRE, "prix_unitaire_ht": "50"}])
    url, ligne = f"/devis/{d['id']}", d["lignes"][0]["id"]

    assert await _liste(await client.get("/devis", headers=b.auth)) == []
    for resp in (
        await client.get(url, headers=b.auth),
        await client.patch(url, json={"objet": "Piraté"}, headers=b.auth),
        await client.post(f"{url}/lignes", json=LIBRE, headers=b.auth),
        await client.patch(f"{url}/lignes/{ligne}", json={"prix_unitaire_ht": "0"}, headers=b.auth),
        await client.delete(f"{url}/lignes/{ligne}", headers=b.auth),
        await client.post(f"{url}/valider", headers=b.auth),
        await client.post(f"{url}/dupliquer", headers=b.auth),
        await client.post(f"{url}/archiver", headers=b.auth),
        await client.delete(url, headers=b.auth),
    ):
        assert resp.status_code == 404, resp.text
    # B ne peut pas utiliser le client ni la prestation de A, même en connaissant leur UUID.
    resp = await client.post("/devis", json={"client_id": cli_a["id"]}, headers=b.auth)
    assert resp.status_code == 404
    resp = await client.post(
        "/devis", json={"lignes": [{"prestation_id": presta_a["id"]}]}, headers=b.auth
    )
    assert resp.status_code == 404
    mien = await _devis(client, b)
    resp = await client.patch(
        f"/devis/{mien['id']}", json={"client_id": cli_a["id"]}, headers=b.auth
    )
    assert resp.status_code == 404

    assert await _ok(await client.get(url, headers=a.auth)) == d
    # Numérotation propre à chaque entreprise.
    b_cli = await _client(client, b)
    assert (await _devis_valide(client, b, b_cli["id"]))["numero"] == f"D-{_annee()}-001"
    assert (await _devis_valide(client, a, cli_a["id"]))["numero"] == f"D-{_annee()}-001"


async def test_isolation_base_entre_deux_entreprises(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Sous app_user dans le contexte de B, aucune ligne de A n'est visible ni modifiable,
    et B ne peut ni versionner ni valider un devis de A par les fonctions du MPD."""
    a = await _compte_pret(client, outbox, registre)
    b = await _compte_pret(client, outbox, registre)
    cli_a = await _client(client, a)
    d = await _devis_valide(client, a, cli_a["id"])
    brouillon = await _devis(client, a, lignes=[{**LIBRE, "prix_unitaire_ht": "5"}])

    async with tenant_transaction(b.entreprise_id, b.utilisateur_id) as s:
        for table in (
            "devis",
            "ligne_devis",
            "devis_total_tva",
            "dossier_devis",
            "journal_audit",
            "compteur_numerotation",
        ):
            vus = await s.execute(
                text(f"SELECT count(*) FROM {table} WHERE entreprise_id = :a"),
                {"a": a.entreprise_id},
            )
            assert vus.scalar_one() == 0, table
        maj = await s.execute(
            text("UPDATE devis SET objet = 'x' WHERE id = :id RETURNING id"),
            {"id": brouillon["id"]},
        )
        assert maj.first() is None
        sup = await s.execute(
            text("DELETE FROM ligne_devis WHERE devis_id = :id RETURNING id"),
            {"id": brouillon["id"]},
        )
        assert sup.first() is None
    for fonction, devis_id in (
        ("creer_nouvelle_version", d["id"]),
        ("valider_devis", brouillon["id"]),
    ):
        with pytest.raises(DBAPIError, match="Devis introuvable"):
            async with tenant_transaction(b.entreprise_id, b.utilisateur_id) as s:
                await s.execute(text(f"SELECT {fonction}(:id)"), {"id": devis_id})

    assert (await _ok(await client.get(f"/devis/{brouillon['id']}", headers=a.auth)))["lignes"]


async def test_compteurs_de_l_accueil(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """Accueil E07 et E21 : devis à valider, prix à renseigner, chiffre du mois TTC,
    dossiers en cours (BROUILLON, A_VALIDER, VALIDE, ENVOYE) et taux d'acceptation."""
    a = await _compte_pret(client, outbox, registre)
    b = await _compte_pret(client, outbox, registre)
    vide = {
        "a_valider": 0,
        "prix_a_renseigner": 0,
        "devis_prix_a_renseigner": 0,
        "dernier_sans_prix": None,
        "chiffre_du_mois_ttc": "0.00",
        "devis_du_mois": 0,
        "dossiers_en_cours": 0,
        "devis_acceptes": 0,
        "devis_refuses": 0,
        "taux_acceptation": None,
    }
    assert await _ok(await client.get("/devis/compteurs", headers=a.auth)) == vide

    cli = await _client(client, a)
    # 1. Brouillon : deux prix à renseigner, compte dans dossiers_en_cours.
    await _devis(client, a, lignes=[LIBRE, LIBRE])
    # 2. À valider, tout chiffré, compte dans dossiers_en_cours.
    chiffre = await _devis(client, a, lignes=[{**LIBRE, "prix_unitaire_ht": "80.00"}])
    await _ok(await client.post(f"/devis/{chiffre['id']}/soumettre", headers=a.auth))
    # 3. À valider, un prix à renseigner : le plus récent des devis sans prix.
    dernier = await _devis(
        client,
        a,
        client_id=cli["id"],
        objet="Salle de bain",
        lignes=[LIBRE, {**LIBRE, "prix_unitaire_ht": "5.00"}],
    )
    await _ok(await client.post(f"/devis/{dernier['id']}/soumettre", headers=a.auth))
    # 4. Validé puis nouvelle version en cours : seule la version en cours (BROUILLON) compte.
    valide_nv = await _devis_valide(client, a, cli["id"])
    await _ok(await client.post(f"/devis/{valide_nv['id']}/nouvelle-version", headers=a.auth), 201)
    # 5. Validé (émis ce mois-ci, 120.00 TTC) : compte dans le mois et en cours.
    valide_mois = await _devis_valide(client, a, cli["id"])
    # 6. Envoyé puis accepté (120.00 TTC) : compte dans le mois et acceptés, pas en cours.
    accepte = await _devis_valide(client, a, cli["id"])
    await _ok(
        await client.post(
            f"/devis/{accepte['id']}/envoyer",
            headers=a.auth,
            json={"canal": "LIEN_PARTAGE"},
        )
    )
    await _ok(await client.post(f"/devis/{accepte['id']}/accepter", headers=a.auth))
    # 7. Envoyé puis refusé : hors mois et hors en cours, compte dans refusés.
    refuse = await _devis_valide(client, a, cli["id"])
    await _ok(
        await client.post(
            f"/devis/{refuse['id']}/envoyer",
            headers=a.auth,
            json={"canal": "LIEN_PARTAGE"},
        )
    )
    await _ok(await client.post(f"/devis/{refuse['id']}/refuser", headers=a.auth))
    # 8. Archivé, même à valider avec un prix manquant : ne compte plus.
    archive = await _devis(client, a, lignes=[LIBRE])
    await _ok(await client.post(f"/devis/{archive['id']}/soumettre", headers=a.auth))
    await _ok(await client.post(f"/devis/{archive['id']}/archiver", headers=a.auth))

    # Montant TTC attendu : valide_mois + accepte (chacun 100 HT + 20 % TVA = 120.00 TTC).
    attendu_ttc = str(Decimal(valide_mois["total_ttc"]) + Decimal(accepte["total_ttc"]))
    assert await _ok(await client.get("/devis/compteurs", headers=a.auth)) == {
        "a_valider": 2,
        "prix_a_renseigner": 3,
        "devis_prix_a_renseigner": 2,
        "dernier_sans_prix": {
            "id": dernier["id"],
            "client_nom": "DUPONT Jean",
            "objet": "Salle de bain",
            "sans_prix": 1,
        },
        "chiffre_du_mois_ttc": attendu_ttc,
        "devis_du_mois": 2,
        # 1 brouillon + 2 à valider + 1 nouvelle version brouillon + 1 validé
        "dossiers_en_cours": 5,
        "devis_acceptes": 1,
        "devis_refuses": 1,
        "taux_acceptation": "50.0",
    }
    # RLS : B ne voit rien des devis de A.
    assert await _ok(await client.get("/devis/compteurs", headers=b.auth)) == vide
    assert (await client.get("/devis/compteurs")).status_code == 401


async def test_routes_exigent_une_session(client: AsyncClient) -> None:
    assert (await client.get("/devis")).status_code == 401
    assert (await client.post("/devis", json={})).status_code == 401
    assert (await client.post(f"/devis/{uuid4()}/valider")).status_code == 401
