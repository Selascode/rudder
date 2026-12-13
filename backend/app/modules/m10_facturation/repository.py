"""Accès SQL de m10_facturation (app_user + FORCE RLS)."""

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.recherche import LIMITE_LISTE, motif_contient
from app.modules.m10_facturation.calcul import Totaux

# Avoirs émis sur la facture `f`.
JOINTURE_AVOIRS = """
  CROSS JOIN LATERAL (
    SELECT COALESCE(sum(a.total_ttc), 0) AS ttc FROM facture a
     WHERE a.facture_origine_id = f.id AND a.type_facture = 'AVOIR' AND a.statut <> 'BROUILLON'
  ) av
"""
# Statut affiché, filtré et compté : « en retard » dépend du jour et « annulée » des avoirs, ils
# ne sont donc jamais écrits en base (DEC-070).
STATUT = """
  CASE
    WHEN f.statut IN ('BROUILLON', 'ANNULEE') OR f.type_facture = 'AVOIR' THEN f.statut
    WHEN av.ttc > 0 AND av.ttc >= f.total_ttc THEN 'ANNULEE'
    WHEN f.montant_regle_ttc + av.ttc > 0
     AND f.montant_regle_ttc + av.ttc >= f.total_ttc THEN 'PAYEE'
    WHEN f.date_echeance < (now() AT TIME ZONE 'Europe/Paris')::date THEN 'EN_RETARD'
    ELSE f.statut
  END
"""
_COLONNES_RESUME = f"""
  f.id, f.devis_id, f.facture_origine_id, f.type_facture, f.numero, {STATUT} AS statut,
  f.objet, f.client_id, c.nom_ou_raison_sociale AS client_nom,
  f.date_emission, f.date_echeance, f.total_ht, f.total_tva, f.total_ttc,
  f.montant_regle_ttc, av.ttc AS montant_avoirs_ttc, f.pdp_statut, f.pdp_reference, f.created_at
"""
_COLONNES_DETAIL = """,
  f.chantier_id, ch.libelle AS chantier_libelle, f.conditions_paiement,
  f.penalites_retard, f.mention_escompte, f.pourcentage_acompte,
  f.remise_globale_type, f.remise_globale_valeur, f.remise_globale_ht,
  f.pdf_url, f.facturx_xml_url, f.pdp_transmise_le, f.pdp_erreur,
  f.emise_le, f.envoyee_le, f.payee_le, f.snapshot_legal
"""
_JOINTURES = f"""
  FROM facture f
  LEFT JOIN client c ON c.id = f.client_id
  {JOINTURE_AVOIRS}
"""
_MODIFIABLES = frozenset(
    {
        "client_id",
        "chantier_id",
        "objet",
        "date_echeance",
        "conditions_paiement",
        "penalites_retard",
        "mention_escompte",
    }
)
_LIGNE_MODIFIABLES = frozenset(
    {
        "designation",
        "type_ligne",
        "unite",
        "quantite",
        "prix_unitaire_ht",
        "taux_tva",
        "remise_ligne_type",
        "remise_ligne_valeur",
    }
)


def _affectations(champs: Mapping[str, Any], autorises: frozenset[str]) -> str:
    inconnus = set(champs) - autorises
    if inconnus or not champs:
        raise ValueError(f"Colonnes non modifiables ou absentes : {sorted(inconnus)}")
    return ", ".join(f"{c} = :{c}" for c in champs)


async def lister(
    s: AsyncSession,
    *,
    q: str | None,
    statut: str | None,
    type_facture: str | None,
    client_id: UUID | None,
    decalage: int,
) -> list[RowMapping]:
    conditions = ["f.entreprise_id = app_entreprise_id()"]
    params: dict[str, Any] = {"limite": LIMITE_LISTE, "decalage": decalage}
    if statut is not None:
        conditions.append(f"{STATUT} = :statut")
        params["statut"] = statut
    if type_facture is not None:
        conditions.append("f.type_facture = :tf")
        params["tf"] = type_facture
    if client_id is not None:
        conditions.append("f.client_id = :cid")
        params["cid"] = client_id
    if q is not None and q.strip():
        params["motif"] = motif_contient(q)
        conditions.append(
            "(normaliser_recherche(coalesce(f.numero, '')) LIKE :motif "
            "OR normaliser_recherche(coalesce(f.objet, '')) LIKE :motif "
            "OR normaliser_recherche(coalesce(c.nom_ou_raison_sociale, '')) LIKE :motif)"
        )
    sql = (
        f"SELECT {_COLONNES_RESUME} {_JOINTURES} "
        f"WHERE {' AND '.join(conditions)} "
        "ORDER BY f.created_at DESC, f.id DESC LIMIT :limite OFFSET :decalage"
    )
    return list((await s.execute(text(sql), params)).mappings().all())


async def compteurs(s: AsyncSession) -> RowMapping:
    sql = text(
        "SELECT "
        "COALESCE(sum(total_ttc - avoirs) FILTER (WHERE due), 0) AS ca_facture_ttc, "
        "COALESCE(sum(montant_regle_ttc) FILTER (WHERE due), 0) AS ca_encaisse_ttc, "
        "COALESCE(sum(GREATEST(total_ttc - avoirs - montant_regle_ttc, 0)) FILTER (WHERE due), 0) "
        "AS reste_a_encaisser_ttc, "
        "count(*) FILTER (WHERE statut_brut IN ('EMISE', 'ENVOYEE', 'PAYEE_PARTIELLEMENT'))::int "
        "AS nb_emises, "
        "count(*) FILTER (WHERE statut = 'EN_RETARD')::int AS nb_en_retard "
        "FROM (SELECT f.total_ttc, f.montant_regle_ttc, av.ttc AS avoirs, "
        f"f.statut AS statut_brut, {STATUT} AS statut, "
        "f.statut <> 'BROUILLON' AND f.type_facture <> 'AVOIR' AS due "
        f"FROM facture f {JOINTURE_AVOIRS} "
        "WHERE f.entreprise_id = app_entreprise_id()) x"
    )
    return (await s.execute(sql)).mappings().one()


async def lire(
    s: AsyncSession, facture_id: UUID, *, verrouiller: bool = False
) -> RowMapping | None:
    verrou = " FOR UPDATE OF f" if verrouiller else ""
    sql = text(
        f"SELECT {_COLONNES_RESUME} {_COLONNES_DETAIL} {_JOINTURES} "
        f"LEFT JOIN chantier ch ON ch.id = f.chantier_id WHERE f.id = :id{verrou}"
    )
    return (await s.execute(sql, {"id": facture_id})).mappings().first()


async def lignes(s: AsyncSession, facture_id: UUID) -> list[RowMapping]:
    sql = text(
        "SELECT id, ordre, designation, type_ligne, unite, quantite, prix_unitaire_ht, "
        "taux_tva, remise_ligne_type, remise_ligne_valeur, total_ligne_ht, facture_deduite_id, "
        "tva_deduite "
        "FROM ligne_facture WHERE facture_id = :f ORDER BY ordre, id"
    )
    return list((await s.execute(sql, {"f": facture_id})).mappings().all())


async def totaux_tva(s: AsyncSession, facture_id: UUID) -> list[RowMapping]:
    sql = text(
        "SELECT taux_tva, base_ht, montant_tva FROM facture_total_tva "
        "WHERE facture_id = :f ORDER BY taux_tva"
    )
    return list((await s.execute(sql, {"f": facture_id})).mappings().all())


async def deja_facture(
    s: AsyncSession, devis_ids: Sequence[UUID], *, sauf: UUID | None = None
) -> list[RowMapping]:
    """Factures émises sur ces devis, par taux de TVA et nettes de leurs avoirs (DEC-070)."""
    sql = text(
        "SELECT o.id AS facture_id, o.numero, o.type_facture, t.taux_tva, "
        "sum(CASE WHEN f.type_facture = 'AVOIR' THEN -t.base_ht ELSE t.base_ht END) AS base_ht, "
        "sum(CASE WHEN f.type_facture = 'AVOIR' THEN -t.montant_tva ELSE t.montant_tva END) "
        "AS montant_tva "
        "FROM facture f "
        "JOIN facture o ON o.id = COALESCE(f.facture_origine_id, f.id) "
        "JOIN facture_total_tva t ON t.facture_id = f.id "
        "WHERE f.devis_id = ANY(CAST(:ids AS uuid[])) AND f.statut <> 'BROUILLON' "
        "AND f.id IS DISTINCT FROM CAST(:sauf AS uuid) "
        "GROUP BY o.id, o.numero, o.type_facture, o.emise_le, t.taux_tva "
        "HAVING sum(CASE WHEN f.type_facture = 'AVOIR' THEN -t.base_ht ELSE t.base_ht END) <> 0 "
        "ORDER BY o.emise_le, o.numero, t.taux_tva"
    )
    return list((await s.execute(sql, {"ids": list(devis_ids), "sauf": sauf})).mappings().all())


async def reglements(s: AsyncSession, facture_id: UUID) -> list[RowMapping]:
    sql = text(
        "SELECT id, montant_ttc, date_reglement, mode_reglement, reference, created_at "
        "FROM reglement_facture WHERE facture_id = :f ORDER BY date_reglement DESC, created_at DESC"
    )
    return list((await s.execute(sql, {"f": facture_id})).mappings().all())


async def creer(s: AsyncSession, champs: Mapping[str, Any]) -> UUID:
    sql = text(
        "INSERT INTO facture (entreprise_id, devis_id, facture_origine_id, client_id, chantier_id, "
        "type_facture, objet, date_echeance, conditions_paiement, penalites_retard, "
        "mention_escompte, pourcentage_acompte, remise_globale_type, remise_globale_valeur) "
        "VALUES (app_entreprise_id(), :devis_id, :facture_origine_id, :client_id, :chantier_id, "
        ":type_facture, :objet, :date_echeance, :conditions_paiement, :penalites_retard, "
        ":mention_escompte, :pourcentage_acompte, :remise_globale_type, :remise_globale_valeur) "
        "RETURNING id"
    )
    valeurs = {
        "devis_id": None,
        "facture_origine_id": None,
        "client_id": None,
        "chantier_id": None,
        "type_facture": "FINALE",
        "objet": None,
        "date_echeance": None,
        "conditions_paiement": None,
        "penalites_retard": None,
        "mention_escompte": None,
        "pourcentage_acompte": None,
        "remise_globale_type": None,
        "remise_globale_valeur": None,
        **champs,
    }
    res: UUID = (await s.execute(sql, valeurs)).scalar_one()
    return res


async def modifier(s: AsyncSession, facture_id: UUID, champs: Mapping[str, Any]) -> None:
    sql = text(f"UPDATE facture SET {_affectations(champs, _MODIFIABLES)} WHERE id = :_id")
    await s.execute(sql, {**champs, "_id": facture_id})


async def supprimer(s: AsyncSession, facture_id: UUID) -> None:
    await s.execute(text("DELETE FROM facture WHERE id = :id"), {"id": facture_id})


async def inserer_ligne(s: AsyncSession, facture_id: UUID, champs: Mapping[str, Any]) -> UUID:
    sql = text(
        "INSERT INTO ligne_facture (entreprise_id, facture_id, ordre, designation, type_ligne, "
        "unite, quantite, prix_unitaire_ht, taux_tva, remise_ligne_type, remise_ligne_valeur, "
        "facture_deduite_id, tva_deduite) "
        "SELECT app_entreprise_id(), :facture_id, COALESCE(max(ordre), 0) + 1, "
        ":designation, :type_ligne, :unite, :quantite, :prix_unitaire_ht, :taux_tva, "
        ":remise_ligne_type, :remise_ligne_valeur, :facture_deduite_id, "
        ":tva_deduite "
        "FROM ligne_facture WHERE facture_id = :facture_id RETURNING id"
    )
    valeurs = {"facture_deduite_id": None, "tva_deduite": None, **champs, "facture_id": facture_id}
    res: UUID = (await s.execute(sql, valeurs)).scalar_one()
    return res


async def modifier_ligne(
    s: AsyncSession, facture_id: UUID, ligne_id: UUID, champs: Mapping[str, Any]
) -> bool:
    sql = text(
        f"UPDATE ligne_facture SET {_affectations(champs, _LIGNE_MODIFIABLES)} "
        "WHERE id = :_id AND facture_id = :_f RETURNING id"
    )
    return (await s.execute(sql, {**champs, "_id": ligne_id, "_f": facture_id})).first() is not None


async def supprimer_ligne(s: AsyncSession, facture_id: UUID, ligne_id: UUID) -> bool:
    sql = text("DELETE FROM ligne_facture WHERE id = :id AND facture_id = :f RETURNING id")
    return (await s.execute(sql, {"id": ligne_id, "f": facture_id})).first() is not None


async def ecrire_totaux(
    s: AsyncSession, facture_id: UUID, ids_lignes: Sequence[UUID], totaux: Totaux
) -> None:
    for ligne_id, montant in zip(ids_lignes, totaux.totaux_lignes, strict=True):
        await s.execute(
            text(
                "UPDATE ligne_facture SET total_ligne_ht = :m "
                "WHERE id = :id AND total_ligne_ht IS DISTINCT FROM :m"
            ),
            {"id": ligne_id, "m": montant},
        )
    await s.execute(text("DELETE FROM facture_total_tva WHERE facture_id = :f"), {"f": facture_id})
    for t in totaux.tva:
        await s.execute(
            text(
                "INSERT INTO facture_total_tva (facture_id, entreprise_id, taux_tva, base_ht, "
                "montant_tva) VALUES (:f, app_entreprise_id(), :taux, :base, :tva)"
            ),
            {"f": facture_id, "taux": t.taux_tva, "base": t.base_ht, "tva": t.montant_tva},
        )
    await s.execute(
        text(
            "UPDATE facture SET total_ht = :ht, total_tva = :tva, total_ttc = :ttc, "
            "remise_globale_ht = :remise WHERE id = :id"
        ),
        {
            "id": facture_id,
            "ht": totaux.total_ht,
            "tva": totaux.total_tva,
            "ttc": totaux.total_ttc,
            "remise": totaux.remise_globale_ht,
        },
    )


async def emettre(s: AsyncSession, facture_id: UUID) -> None:
    await s.execute(text("SELECT emettre_facture(:id)"), {"id": facture_id})


async def enregistrer_documents(
    s: AsyncSession, facture_id: UUID, *, pdf_url: str, xml_url: str
) -> None:
    await s.execute(
        text("UPDATE facture SET pdf_url = :pdf, facturx_xml_url = :xml WHERE id = :id"),
        {"pdf": pdf_url, "xml": xml_url, "id": facture_id},
    )


async def marquer_envoyee(s: AsyncSession, facture_id: UUID) -> None:
    await s.execute(
        text(
            "UPDATE facture SET statut = "
            "CASE WHEN statut = 'EMISE' THEN 'ENVOYEE' ELSE statut END, "
            "envoyee_le = COALESCE(envoyee_le, now()) WHERE id = :id"
        ),
        {"id": facture_id},
    )


async def inserer_reglement(
    s: AsyncSession,
    *,
    facture_id: UUID,
    montant_ttc: Decimal,
    date_reglement: date,
    mode_reglement: str,
    reference: str | None,
) -> UUID:
    res: UUID = (
        await s.execute(
            text(
                "INSERT INTO reglement_facture "
                "(entreprise_id, facture_id, montant_ttc, date_reglement, "
                "mode_reglement, reference) "
                "VALUES (app_entreprise_id(), :f, :m, :d, :mode, :ref) RETURNING id"
            ),
            {
                "f": facture_id,
                "m": montant_ttc,
                "d": date_reglement,
                "mode": mode_reglement,
                "ref": reference,
            },
        )
    ).scalar_one()
    return res


async def maj_paiement_facture(
    s: AsyncSession, facture_id: UUID, *, montant_regle_ttc: Decimal, statut: str
) -> None:
    await s.execute(
        text(
            "UPDATE facture SET montant_regle_ttc = :m, statut = :st, "
            "payee_le = CASE WHEN :est_payee "
            "THEN COALESCE(payee_le, now()) ELSE payee_le END "
            "WHERE id = :id"
        ),
        {
            "m": montant_regle_ttc,
            "st": statut,
            "est_payee": statut == "PAYEE",
            "id": facture_id,
        },
    )


async def maj_pdp(
    s: AsyncSession,
    facture_id: UUID,
    *,
    pdp_statut: str,
    pdp_reference: str | None,
    pdp_erreur: str | None,
    marquer_transmise: bool = False,
) -> None:
    await s.execute(
        text(
            "UPDATE facture SET pdp_statut = :st, pdp_reference = :ref, pdp_erreur = :err, "
            "pdp_transmise_le = CASE WHEN :tr THEN COALESCE(pdp_transmise_le, now()) "
            "ELSE pdp_transmise_le END WHERE id = :id"
        ),
        {
            "st": pdp_statut,
            "ref": pdp_reference,
            "err": pdp_erreur,
            "tr": marquer_transmise,
            "id": facture_id,
        },
    )
