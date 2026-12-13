"""Facturation d'un devis jusqu'au solde (DEC-070) : acomptes déduits, remise globale reprise,
avoirs pris en compte, factures en retard. Le total facturé retombe sur le devis au centime."""

import io
import xml.etree.ElementTree as ET
from decimal import Decimal
from typing import Any

import asyncpg
import pytest
from httpx import AsyncClient
from pypdf import PdfReader
from sqlalchemy import text

from tests.conftest import OutboxEmailSender, RegistreComptes, owner_transaction
from tests.outils_migrations import alembic, dsn_asyncpg
from tests.test_m1_auth import Compte
from tests.test_m5_devis import LIBRE, _client, _compte_pret, _devis, _liste, _ok

RAM = "{urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100}"


async def _devis_accepte(
    client: AsyncClient, compte: Compte, *, accepter: bool = True
) -> dict[str, Any]:
    """Deux taux de TVA, des centimes et une remise globale de 7,5 %."""
    cl = await _client(client, compte, email="solde@rudder-tests.example.com")
    devis = await _devis(
        client,
        compte,
        client_id=cl["id"],
        objet="Rénovation",
        lignes=[
            {**LIBRE, "designation": "Plomberie", "prix_unitaire_ht": "1033.33", "taux_tva": "10"},
            {**LIBRE, "designation": "Meuble", "prix_unitaire_ht": "457.77", "taux_tva": "20"},
        ],
    )
    url = f"/devis/{devis['id']}"
    await _ok(
        await client.patch(
            url,
            json={"remise_globale": {"type": "POURCENTAGE", "valeur": "7.50"}},
            headers=compte.auth,
        )
    )
    valide = await _ok(await client.post(f"{url}/valider", headers=compte.auth))
    if not accepter:
        return valide
    await _ok(
        await client.post(f"{url}/envoyer", json={"canal": "LIEN_PARTAGE"}, headers=compte.auth)
    )
    return await _ok(await client.post(f"{url}/accepter", headers=compte.auth))


async def _facturer(
    client: AsyncClient, compte: Compte, devis_id: str, code: int = 201, **corps: object
) -> dict[str, Any]:
    return await _ok(
        await client.post(f"/factures/depuis-devis/{devis_id}", json=corps, headers=compte.auth),
        code,
    )


async def _emettre(
    client: AsyncClient, compte: Compte, facture_id: str, code: int = 200
) -> dict[str, Any]:
    return await _ok(
        await client.post(f"/factures/{facture_id}/emettre", headers=compte.auth), code
    )


async def _avoir_emis(client: AsyncClient, compte: Compte, facture_id: str) -> dict[str, Any]:
    avoir = await _ok(await client.post(f"/factures/{facture_id}/avoir", headers=compte.auth), 201)
    return await _emettre(client, compte, avoir["id"])


async def _compteurs(client: AsyncClient, compte: Compte) -> dict[str, Any]:
    return await _ok(await client.get("/factures/compteurs", headers=compte.auth))


# ---------------------------------------------------------------------------
# Remise globale et déduction des acomptes
# ---------------------------------------------------------------------------


async def test_facture_finale_reprend_la_remise_globale(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    fac = await _facturer(client, compte, devis["id"], type_facture="FINALE")

    for champ in ("total_ht", "total_tva", "total_ttc", "remise_globale_ht"):
        assert Decimal(fac[champ]) == Decimal(devis[champ]), champ
    assert fac["remise_globale"]["type"] == "POURCENTAGE"
    assert Decimal(fac["remise_globale"]["valeur"]) == Decimal("7.50")


@pytest.mark.parametrize("type_final", ["SOLDE", "FINALE"])
async def test_acomptes_puis_solde_egalent_le_devis_au_centime(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes, type_final: str
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    emises = []
    for pct in ("30", "17.33"):
        acompte = await _facturer(
            client, compte, devis["id"], type_facture="ACOMPTE", pourcentage_acompte=pct
        )
        emises.append(await _emettre(client, compte, acompte["id"]))

    solde = await _facturer(client, compte, devis["id"], type_facture=type_final)
    deductions = [lg for lg in solde["lignes"] if lg["facture_deduite_id"]]
    assert len(deductions) == 4  # deux acomptes, deux taux
    assert {lg["facture_deduite_id"] for lg in deductions} == {f["id"] for f in emises}
    assert all(Decimal(lg["total_ligne_ht"]) < 0 for lg in deductions)
    assert all(Decimal(lg["prix_unitaire_ht"]) > 0 for lg in deductions)  # EN 16931, BR-27
    assert any(emises[0]["numero"] in lg["designation"] for lg in deductions)

    emises.append(await _emettre(client, compte, solde["id"]))
    for champ in ("total_ht", "total_tva", "total_ttc"):
        assert sum(Decimal(f[champ]) for f in emises) == Decimal(devis[champ]), champ

    # Tout est facturé : plus aucune facture possible sur ce devis.
    refus = await _facturer(client, compte, devis["id"], 409, type_facture="FINALE")
    assert "entièrement facturé" in refus["detail"]


async def test_acompte_brouillon_non_deduit(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    await _facturer(client, compte, devis["id"], type_facture="ACOMPTE", pourcentage_acompte="30")
    solde = await _facturer(client, compte, devis["id"], type_facture="SOLDE")
    assert Decimal(solde["total_ttc"]) == Decimal(devis["total_ttc"])


async def test_acompte_annule_par_avoir_non_deduit(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    acompte = await _facturer(
        client, compte, devis["id"], type_facture="ACOMPTE", pourcentage_acompte="30"
    )
    await _emettre(client, compte, acompte["id"])
    await _avoir_emis(client, compte, acompte["id"])

    solde = await _facturer(client, compte, devis["id"], type_facture="SOLDE")
    assert not [lg for lg in solde["lignes"] if lg["facture_deduite_id"]]
    assert Decimal(solde["total_ttc"]) == Decimal(devis["total_ttc"])


async def test_acompte_deduit_apres_une_nouvelle_version(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    """L'acompte émis sur la version 1 reste déduit de la version 2 du même dossier."""
    compte = await _compte_pret(client, outbox, registre)
    v1 = await _devis_accepte(client, compte, accepter=False)
    acompte = await _facturer(
        client, compte, v1["id"], type_facture="ACOMPTE", pourcentage_acompte="30"
    )
    acompte = await _emettre(client, compte, acompte["id"])
    v2 = await _ok(
        await client.post(f"/devis/{v1['id']}/nouvelle-version", headers=compte.auth), 201
    )
    v2 = await _ok(await client.post(f"/devis/{v2['id']}/valider", headers=compte.auth))

    solde = await _facturer(client, compte, v2["id"], type_facture="SOLDE")
    assert Decimal(solde["total_ttc"]) == Decimal(v2["total_ttc"]) - Decimal(acompte["total_ttc"])


# ---------------------------------------------------------------------------
# Garde à l'émission
# ---------------------------------------------------------------------------


async def test_solde_prepare_avant_l_acompte_bloque_a_l_emission(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    solde = await _facturer(client, compte, devis["id"], type_facture="SOLDE")
    acompte = await _facturer(
        client, compte, devis["id"], type_facture="ACOMPTE", pourcentage_acompte="30"
    )
    await _emettre(client, compte, acompte["id"])

    refus = await _emettre(client, compte, solde["id"], 409)
    assert "supprimez ce brouillon" in refus["detail"]
    relu = await _ok(await client.get(f"/factures/{solde['id']}", headers=compte.auth))
    assert relu["blocages_emission"] and relu["numero"] is None


async def test_acomptes_au_dela_du_devis_bloques(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    corps: dict[str, Any] = {"type_facture": "ACOMPTE", "pourcentage_acompte": "60"}
    premier = await _facturer(client, compte, devis["id"], **corps)
    second = await _facturer(client, compte, devis["id"], **corps)
    await _emettre(client, compte, premier["id"])
    refus = await _emettre(client, compte, second["id"], 409)
    assert "dépasse" in refus["detail"]


async def test_ligne_de_deduction_non_modifiable(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    acompte = await _facturer(
        client, compte, devis["id"], type_facture="ACOMPTE", pourcentage_acompte="30"
    )
    await _emettre(client, compte, acompte["id"])
    solde = await _facturer(client, compte, devis["id"], type_facture="SOLDE")
    ligne = next(lg for lg in solde["lignes"] if lg["facture_deduite_id"])
    url = f"/factures/{solde['id']}/lignes/{ligne['id']}"
    modif = await client.patch(url, json={"quantite": "1"}, headers=compte.auth)
    assert modif.status_code == 409
    assert (await client.delete(url, headers=compte.auth)).status_code == 409


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------


async def test_pdf_et_xml_du_solde_avec_remise_et_deduction(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    acompte = await _facturer(
        client, compte, devis["id"], type_facture="ACOMPTE", pourcentage_acompte="30"
    )
    acompte = await _emettre(client, compte, acompte["id"])
    solde = await _facturer(client, compte, devis["id"], type_facture="SOLDE")
    solde = await _emettre(client, compte, solde["id"])

    pdf = await client.get(f"/factures/{solde['id']}/pdf", headers=compte.auth)
    texte = " ".join(
        " ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages).split()
    )
    assert f"Acompte {acompte['numero']} déduit" in texte
    assert "Remise globale" in texte

    xml = await client.get(f"/factures/{solde['id']}/xml", headers=compte.auth)
    racine = ET.fromstring(xml.content)
    assert all(Decimal(str(e.text)) >= 0 for e in racine.iter(f"{RAM}ChargeAmount"))
    total = next(racine.iter(f"{RAM}SpecifiedTradeSettlementHeaderMonetarySummation"))

    def montant(nom: str) -> Decimal:
        return Decimal(str(total.findtext(f"{RAM}{nom}")))

    lignes = [
        Decimal(str(e.findtext(f"{RAM}LineTotalAmount")))
        for e in racine.iter(f"{RAM}SpecifiedTradeSettlementLineMonetarySummation")
    ]
    # BR-CO-10, BR-CO-11 et BR-CO-13 : lignes, remises et base taxable se recoupent.
    assert montant("LineTotalAmount") == sum(lignes)
    remises = [
        Decimal(str(e.findtext(f"{RAM}ActualAmount")))
        for e in racine.iter(f"{RAM}SpecifiedTradeAllowanceCharge")
    ]
    assert len(remises) == 2  # une par taux de TVA
    assert montant("AllowanceTotalAmount") == sum(remises) == Decimal(solde["remise_globale_ht"])
    assert montant("TaxBasisTotalAmount") == montant("LineTotalAmount") - sum(remises)
    assert montant("TaxBasisTotalAmount") == Decimal(solde["total_ht"])


# ---------------------------------------------------------------------------
# Avoirs et retards
# ---------------------------------------------------------------------------


async def test_avoir_total_solde_la_facture_d_origine(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    fac = await _facturer(client, compte, devis["id"], type_facture="FINALE")
    fac = await _emettre(client, compte, fac["id"])
    ttc = Decimal(devis["total_ttc"])
    assert Decimal((await _compteurs(client, compte))["reste_a_encaisser_ttc"]) == ttc

    avoir = await _avoir_emis(client, compte, fac["id"])
    assert Decimal(avoir["total_ttc"]) == ttc  # la remise globale est reprise par l'avoir

    fac = await _ok(await client.get(f"/factures/{fac['id']}", headers=compte.auth))
    assert fac["statut"] == "ANNULEE"
    assert Decimal(fac["montant_avoirs_ttc"]) == ttc
    assert Decimal(fac["reste_a_payer_ttc"]) == 0
    compteurs = await _compteurs(client, compte)
    assert Decimal(compteurs["reste_a_encaisser_ttc"]) == 0
    assert Decimal(compteurs["ca_facture_ttc"]) == 0

    # Un second avoir dépasserait la facture.
    autre = await client.post(f"/factures/{fac['id']}/avoir", headers=compte.auth)
    assert autre.status_code == 409


async def test_avoir_partiel_sur_un_solde(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    acompte = await _facturer(
        client, compte, devis["id"], type_facture="ACOMPTE", pourcentage_acompte="30"
    )
    acompte = await _emettre(client, compte, acompte["id"])
    solde = await _facturer(client, compte, devis["id"], type_facture="SOLDE")
    solde = await _emettre(client, compte, solde["id"])

    # L'avoir ne garde que la ligne « Meuble » : les déductions reprises s'enlèvent aussi.
    avoir = await _ok(await client.post(f"/factures/{solde['id']}/avoir", headers=compte.auth), 201)
    assert avoir["total_ttc"] == solde["total_ttc"]
    for ligne in avoir["lignes"]:
        if ligne["designation"] != "Meuble":
            url = f"/factures/{avoir['id']}/lignes/{ligne['id']}"
            assert (await client.delete(url, headers=compte.auth)).status_code == 200
    avoir = await _emettre(client, compte, avoir["id"])
    credite = Decimal(avoir["total_ttc"])
    assert 0 < credite < Decimal(solde["total_ttc"])

    # Le client règle le reste : la facture est soldée, pas annulée.
    reste = Decimal(solde["total_ttc"]) - credite
    lu = await _ok(await client.get(f"/factures/{solde['id']}", headers=compte.auth))
    assert Decimal(lu["reste_a_payer_ttc"]) == reste
    regle = await _ok(
        await client.post(
            f"/factures/{solde['id']}/reglements",
            json={"montant_ttc": str(reste), "mode_reglement": "VIREMENT"},
            headers=compte.auth,
        )
    )
    assert regle["statut"] == "PAYEE"

    # Seul le montant crédité redevient facturable.
    reprise = await _facturer(client, compte, devis["id"], type_facture="SOLDE")
    assert Decimal(reprise["total_ttc"]) == credite


async def test_en_retard_meme_regle_dans_la_liste_et_le_compteur(
    client: AsyncClient, outbox: OutboxEmailSender, registre: RegistreComptes
) -> None:
    compte = await _compte_pret(client, outbox, registre)
    autre = await _compte_pret(client, outbox, registre)
    devis = await _devis_accepte(client, compte)
    fac = await _facturer(client, compte, devis["id"], type_facture="FINALE")
    await _emettre(client, compte, fac["id"])
    assert await _liste(await client.get("/factures?statut=EN_RETARD", headers=compte.auth)) == []

    async def echoir(facture_id: str) -> None:
        async with owner_transaction() as s:
            await s.execute(text("SET LOCAL session_replication_role = replica"))
            await s.execute(
                text("UPDATE facture SET date_echeance = current_date - 10 WHERE id = :f"),
                {"f": facture_id},
            )

    await echoir(fac["id"])
    retard = await _liste(await client.get("/factures?statut=EN_RETARD", headers=compte.auth))
    assert [f["id"] for f in retard] == [fac["id"]]
    assert retard[0]["statut"] == "EN_RETARD"
    assert (await _compteurs(client, compte))["nb_en_retard"] == 1
    assert await _liste(await client.get("/factures?statut=EMISE", headers=compte.auth)) == []
    assert await _liste(await client.get("/factures?statut=EN_RETARD", headers=autre.auth)) == []

    # L'avoir, échu le jour même de sa création, n'est jamais « en retard ».
    avoir = await _avoir_emis(client, compte, fac["id"])
    await echoir(avoir["id"])
    assert await _liste(await client.get("/factures?statut=EN_RETARD", headers=compte.auth)) == []
    assert (await _compteurs(client, compte))["nb_en_retard"] == 0


# ---------------------------------------------------------------------------
# Migration 0021
# ---------------------------------------------------------------------------


async def _etat_0021(url_owner: str) -> tuple[list[str], dict[str, tuple[str, str]]]:
    conn = await asyncpg.connect(dsn_asyncpg(url_owner))
    try:
        colonnes = await conn.fetch(
            "SELECT table_name || '.' || column_name AS c FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name IN ('facture', 'ligne_facture') "
            "ORDER BY 1"
        )
        fonctions = await conn.fetch(
            "SELECT proname, pg_get_functiondef(oid) AS f, proacl::text AS d FROM pg_proc "
            "WHERE proname = 'trg_facture_immuable'"
        )
    finally:
        await conn.close()
    return [c["c"] for c in colonnes], {f["proname"]: (f["f"], f["d"]) for f in fonctions}


async def test_migration_0021_aller_retour(base_jetable: str) -> None:
    await alembic(base_jetable, "upgrade", "0020")
    avant = await _etat_0021(base_jetable)
    await alembic(base_jetable, "upgrade", "0021")
    colonnes, fonctions = await _etat_0021(base_jetable)
    assert {"facture.remise_globale_type", "ligne_facture.facture_deduite_id"} <= set(colonnes)
    assert {nom: f[1] for nom, f in fonctions.items()} == {
        nom: f[1] for nom, f in avant[1].items()
    }  # droits conservés
    assert fonctions["trg_facture_immuable"][0].count("remise_globale_ht") == 2  # NEW et OLD
    await alembic(base_jetable, "downgrade", "0020")
    assert await _etat_0021(base_jetable) == avant
