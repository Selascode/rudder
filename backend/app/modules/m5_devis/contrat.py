"""Contrat public de m5_devis pour m6_documents (PDF et envoi, US-29 et US-32), m2_ia
(brouillon issu de l'IA, US-08 à US-10), m8_jobs (état des devis pour la purge, US-45) et
m7_backoffice (comptages sans contenu, US-48).

m2, m6 et m8 ne lisent ni n'écrivent jamais les tables de m5 : ils passent par ces fonctions.
Les objets rendus sont des dataclasses immuables. Écritures, toutes encadrées par les
triggers du MPD : la clé du PDF d'un devis VALIDE, le passage VALIDE -> ENVOYE, et le
brouillon A_VALIDER créé par le worker IA (jamais validé ni envoyé par lui, RG_01).
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m5_devis import repository as repo
from app.modules.m5_devis import service
from app.modules.m5_devis.schemas import LigneCreate

STATUTS_FIGES = ("VALIDE", "ENVOYE", "ACCEPTE", "REFUSE")


@dataclass(frozen=True, slots=True)
class LigneFigee:
    designation: str
    type_ligne: str  # MAIN_OEUVRE, FOURNITURE, FORFAIT…
    unite: str
    quantite: Decimal
    prix_unitaire_ht: Decimal
    taux_tva: Decimal
    remise_type: str | None  # POURCENTAGE ou MONTANT
    remise_valeur: Decimal | None
    total_ligne_ht: Decimal


@dataclass(frozen=True, slots=True)
class TvaFigee:
    taux_tva: Decimal
    base_ht: Decimal
    montant_tva: Decimal


@dataclass(frozen=True, slots=True)
class DevisFige:
    """Devis validé tel qu'il doit figurer sur le PDF : rien n'est recalculé par m6 (RG_03)."""

    id: UUID
    numero: str
    statut: str
    archive: bool  # archivé (US-20) : consultable, plus jamais envoyé
    objet: str | None
    date_emission: date
    date_validite: date
    duree_validite_jours: int
    delai_intervention: str | None
    conditions_paiement: str | None
    penalites_retard: str | None
    mention_dechets: str | None
    sous_total_ht: Decimal
    remise_globale_type: str | None
    remise_globale_valeur: Decimal | None
    remise_globale_ht: Decimal
    total_ht: Decimal
    total_tva: Decimal
    total_ttc: Decimal
    lignes: tuple[LigneFigee, ...]
    totaux_tva: tuple[TvaFigee, ...]
    snapshot: Mapping[str, Any]  # snapshot_legal figé par valider_devis() (RG_05)
    pdf_url: str | None
    type_devis: str = "STANDARD"
    numero_devis_principal: str | None = None


async def devis_fige(s: AsyncSession, devis_id: UUID) -> DevisFige | None:
    """Devis validé (ou envoyé, accepté, refusé) du tenant, verrouillé (FOR UPDATE) pour
    sérialiser la génération de son PDF. None s'il n'existe pas ou n'est pas encore validé."""
    ligne = await repo.lire(s, devis_id, verrouiller=True)
    if ligne is None or ligne["statut"] not in STATUTS_FIGES:
        return None
    d = await service.lire(s, devis_id)
    if d.numero is None or d.date_emission is None or d.date_validite is None:
        raise ValueError(f"Devis {devis_id} validé sans numéro ni dates : base incohérente")
    # Snapshot relu en texte : ses nombres (capital social) restent des Decimal, jamais
    # des float (RG_03), ce que le décodage JSONB par défaut ne garantit pas.
    brut = (
        await s.execute(
            text("SELECT pdf_url, snapshot_legal::text AS snapshot FROM devis WHERE id = :id"),
            {"id": devis_id},
        )
    ).one()
    snapshot = json.loads(brut.snapshot, parse_float=Decimal)
    return DevisFige(
        id=d.id,
        numero=d.numero,
        statut=d.statut,
        archive=d.archive_le is not None,
        objet=d.objet,
        date_emission=d.date_emission,
        date_validite=d.date_validite,
        duree_validite_jours=d.duree_validite_jours,
        delai_intervention=d.delai_intervention,
        conditions_paiement=d.conditions_paiement,
        penalites_retard=d.penalites_retard,
        mention_dechets=d.mention_dechets,
        sous_total_ht=d.sous_total_ht,
        remise_globale_type=d.remise_globale.type if d.remise_globale else None,
        remise_globale_valeur=d.remise_globale.valeur if d.remise_globale else None,
        remise_globale_ht=d.remise_globale_ht,
        total_ht=d.total_ht,
        total_tva=d.total_tva,
        total_ttc=d.total_ttc,
        lignes=tuple(
            LigneFigee(
                designation=lg.designation,
                type_ligne=lg.type_ligne,
                unite=lg.unite,
                quantite=lg.quantite,
                # Validé = aucun prix « À renseigner » (RG_02, trg_devis_garde).
                prix_unitaire_ht=_prix(lg.prix_unitaire_ht, devis_id),
                taux_tva=lg.taux_tva,
                remise_type=lg.remise.type if lg.remise else None,
                remise_valeur=lg.remise.valeur if lg.remise else None,
                total_ligne_ht=lg.total_ligne_ht,
            )
            for lg in d.lignes
        ),
        totaux_tva=tuple(
            TvaFigee(taux_tva=t.taux_tva, base_ht=t.base_ht, montant_tva=t.montant_tva)
            for t in d.totaux_tva
        ),
        snapshot=snapshot,
        pdf_url=brut.pdf_url,
        type_devis=d.type_devis,
        numero_devis_principal=d.numero_devis_principal,
    )


def _prix(prix: Decimal | None, devis_id: UUID) -> Decimal:
    if prix is None:
        raise ValueError(f"Devis {devis_id} validé avec un prix « À renseigner » (RG_02)")
    return prix


async def enregistrer_pdf(s: AsyncSession, devis_id: UUID, cle: str) -> bool:
    """Pose la clé S3 du PDF d'un devis VALIDE qui n'en a pas encore. Après l'envoi, le PDF
    est figé par trg_devis_garde. False si rien n'a été écrit (déjà posé, autre statut)."""
    resultat = await s.execute(
        text(
            "UPDATE devis SET pdf_url = :cle "
            "WHERE id = :id AND statut = 'VALIDE' AND pdf_url IS NULL RETURNING id"
        ),
        {"cle": cle, "id": devis_id},
    )
    return resultat.first() is not None


async def marquer_envoye(s: AsyncSession, devis_id: UUID) -> bool:
    """VALIDE -> ENVOYE (envoye_le posé et PDF figé par trg_devis_garde, journal d'audit par
    trg_devis_audit). Sans effet pour un devis déjà envoyé, accepté ou refusé (renvoi)."""
    ligne = await repo.lire(s, devis_id, verrouiller=True)
    if ligne is None or ligne["statut"] != "VALIDE":
        return False
    await repo.changer_statut(s, devis_id, "ENVOYE")
    return True


# ---------------------------------------------------------------------------
# Brouillon issu de l'IA (m2_ia)
# ---------------------------------------------------------------------------


class BrouillonImpossible(Exception):
    """Le brouillon ne peut pas être créé (profil sans taux de TVA, ligne invalide…).
    Le message s'adresse à l'artisan."""


@dataclass(frozen=True, slots=True)
class LigneBrouillon:
    """Ligne extraite par l'IA. Aucun prix : il vient du catalogue si `prestation_id` est
    rapprochée, sinon la ligne est « À renseigner » (RG_02)."""

    quantite: Decimal
    faible_confiance: bool
    prestation_id: UUID | None = None  # désignation, type, unité et prix du catalogue
    designation: str | None = None  # ligne libre : désignation, type et unité obligatoires
    type_ligne: str | None = None
    unite: str | None = None


def _ligne_create(ligne: LigneBrouillon) -> LigneCreate:
    if ligne.prestation_id is not None:
        return LigneCreate.model_validate(
            {"prestation_id": ligne.prestation_id, "quantite": ligne.quantite}
        )
    return LigneCreate.model_validate(
        {
            "designation": ligne.designation,
            "type_ligne": ligne.type_ligne,
            "unite": ligne.unite,
            "quantite": ligne.quantite,
        }
    )


async def creer_brouillon_ia(
    s: AsyncSession,
    *,
    demande_source_id: UUID,
    mode_creation: Literal["VOCAL", "ECRIT"],
    objet: str | None,
    lignes: Sequence[LigneBrouillon],
    client_id: UUID | None = None,
) -> UUID:
    """Devis A_VALIDER rattaché à sa demande (`uq_devis_demande` : un seul par demande) et,
    s'il est donné, à un client existant. `BrouillonImpossible` si une règle de m5 le
    refuse."""
    try:
        a_creer = [(_ligne_create(ligne), ligne.faible_confiance) for ligne in lignes]
        return await service.creer_depuis_demande(
            s,
            demande_source_id=demande_source_id,
            mode_creation=mode_creation,
            objet=objet,
            lignes=a_creer,
            client_id=client_id,
        )
    except ValidationError:
        raise BrouillonImpossible("Une ligne extraite est invalide.") from None
    except HTTPException as exc:
        raise BrouillonImpossible(str(exc.detail)) from None


async def devis_des_demandes(s: AsyncSession, demande_ids: Sequence[UUID]) -> dict[UUID, UUID]:
    """Demande source -> devis créé à partir d'elle (entreprise du contexte tenant)."""
    if not demande_ids:
        return {}
    lignes = await s.execute(
        text(
            "SELECT demande_source_id, id FROM devis "
            "WHERE demande_source_id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"ids": list(demande_ids)},
    )
    return {ligne.demande_source_id: ligne.id for ligne in lignes}


async def devis_clos_des_demandes(s: AsyncSession, demande_ids: Sequence[UUID]) -> dict[UUID, bool]:
    """Purge RGPD (m8, US-45) : pour chaque demande ayant donné un devis, True si ce dossier
    est clos (une version validée, envoyée, acceptée ou refusée, ou archivée), False s'il
    n'est encore qu'un brouillon à relire. Demande absente : aucun devis (supprimé ou jamais
    créé). Sans contexte tenant : appelé sous ``backoffice_user``."""
    if not demande_ids:
        return {}
    lignes = await s.execute(
        text(
            "SELECT demande_source_id, "
            "bool_or(statut NOT IN ('BROUILLON', 'A_VALIDER') OR archive_le IS NOT NULL) AS clos "
            "FROM devis WHERE demande_source_id = ANY(CAST(:ids AS uuid[])) "
            "GROUP BY demande_source_id"
        ),
        {"ids": list(demande_ids)},
    )
    return {ligne.demande_source_id: ligne.clos for ligne in lignes}


# ---------------------------------------------------------------------------
# Back-office M7 (US-48, DEC-046) : nombres et dates seulement, jamais de contenu
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StatistiquesDevis:
    """Activité d'une entreprise depuis une date. Corrections (RG_05) : un devis envoyé se
    corrige par une nouvelle version du même dossier ; `versions_correctives` compte les
    versions envoyées au-delà de la première, `dossiers_envoyes` les dossiers envoyés."""

    crees: int
    valides: int
    envoyes: int
    acceptes: int
    refuses: int
    dossiers_envoyes: int
    versions_correctives: int
    dernier_devis_le: datetime | None


@dataclass(frozen=True, slots=True)
class EnvoiDicte:
    """Devis envoyé issu d'une dictée : date d'envoi, pour le délai dictée -> envoi."""

    entreprise_id: UUID
    demande_id: UUID
    envoye_le: datetime


async def statistiques_devis(s: AsyncSession, depuis: datetime) -> dict[UUID, StatistiquesDevis]:
    lignes = await s.execute(
        text(
            "SELECT entreprise_id, "
            "count(*) FILTER (WHERE created_at >= :d) AS crees, "
            "count(*) FILTER (WHERE valide_le >= :d) AS valides, "
            "count(*) FILTER (WHERE envoye_le >= :d) AS envoyes, "
            "count(*) FILTER (WHERE statut = 'ACCEPTE' AND reponse_client_le >= :d) AS acceptes, "
            "count(*) FILTER (WHERE statut = 'REFUSE' AND reponse_client_le >= :d) AS refuses, "
            "count(DISTINCT dossier_id) FILTER (WHERE envoye_le >= :d) AS dossiers, "
            "count(*) FILTER (WHERE envoye_le >= :d AND numero_version > 1) AS correctives, "
            "max(created_at) AS dernier "
            "FROM devis GROUP BY entreprise_id"
        ),
        {"d": depuis},
    )
    return {
        lg.entreprise_id: StatistiquesDevis(
            crees=lg.crees,
            valides=lg.valides,
            envoyes=lg.envoyes,
            acceptes=lg.acceptes,
            refuses=lg.refuses,
            dossiers_envoyes=lg.dossiers,
            versions_correctives=lg.correctives,
            dernier_devis_le=lg.dernier,
        )
        for lg in lignes
    }


async def envois_dictes(s: AsyncSession, depuis: datetime) -> list[EnvoiDicte]:
    """Devis issus d'une dictée et envoyés depuis `depuis` (premier envoi de la dictée)."""
    lignes = await s.execute(
        text(
            "SELECT entreprise_id, demande_source_id, min(envoye_le) AS envoye_le FROM devis "
            "WHERE demande_source_id IS NOT NULL AND envoye_le >= :d "
            "GROUP BY entreprise_id, demande_source_id"
        ),
        {"d": depuis},
    )
    return [EnvoiDicte(lg.entreprise_id, lg.demande_source_id, lg.envoye_le) for lg in lignes]


async def exporter_devis(s: AsyncSession) -> list[dict[str, object]]:
    """Export complet des devis et lignes de l'entreprise courante sous RLS (US-46).
    Tous les montants restent en texte (Decimal, jamais de float : RG_03)."""
    devis_rows = (
        (
            await s.execute(
                text(
                    "SELECT id, dossier_id, snapshot_legal ->> 'numero_devis' AS numero, "
                    "numero_version, statut, mode_creation, client_id, chantier_id, objet, "
                    "date_emission, date_validite, duree_validite_jours, delai_intervention, "
                    "conditions_paiement, penalites_retard, mention_dechets, "
                    "remise_globale_type, remise_globale_valeur, total_ht, total_tva, total_ttc, "
                    "valide_le, envoye_le, reponse_client_le, archive_le, created_at "
                    "FROM devis ORDER BY created_at DESC, id DESC"
                )
            )
        )
        .mappings()
        .all()
    )
    lignes_rows = (
        (
            await s.execute(
                text(
                    "SELECT id, devis_id, ordre, designation, type_ligne, unite, quantite, "
                    "prix_unitaire_ht, taux_tva, remise_ligne_type, remise_ligne_valeur, "
                    "total_ligne_ht, prix_a_renseigner "
                    "FROM ligne_devis ORDER BY devis_id, ordre, id"
                )
            )
        )
        .mappings()
        .all()
    )
    par_devis: dict[UUID, list[dict[str, object]]] = {}
    for lg in lignes_rows:
        par_devis.setdefault(lg["devis_id"], []).append(
            {
                "id": str(lg["id"]),
                "ordre": int(lg["ordre"]),
                "designation": lg["designation"],
                "type_ligne": lg["type_ligne"],
                "unite": lg["unite"],
                "quantite": str(lg["quantite"]),
                "prix_unitaire_ht": str(lg["prix_unitaire_ht"])
                if lg["prix_unitaire_ht"] is not None
                else None,
                "taux_tva": str(lg["taux_tva"]),
                "remise_type": lg["remise_ligne_type"],
                "remise_valeur": str(lg["remise_ligne_valeur"])
                if lg["remise_ligne_valeur"] is not None
                else None,
                "total_ligne_ht": str(lg["total_ligne_ht"])
                if lg["total_ligne_ht"] is not None
                else None,
                "prix_a_renseigner": bool(lg["prix_a_renseigner"]),
            }
        )

    def _iso(val: object) -> str | None:
        return val.isoformat() if isinstance(val, (date, datetime)) else None

    def _dec(val: object) -> str | None:
        return str(val) if val is not None else None

    return [
        {
            "id": str(d["id"]),
            "dossier_id": str(d["dossier_id"]),
            "numero": d["numero"],
            "numero_version": int(d["numero_version"]),
            "statut": d["statut"],
            "mode_creation": d["mode_creation"],
            "client_id": str(d["client_id"]) if d["client_id"] else None,
            "chantier_id": str(d["chantier_id"]) if d["chantier_id"] else None,
            "objet": d["objet"],
            "date_emission": _iso(d["date_emission"]),
            "date_validite": _iso(d["date_validite"]),
            "duree_validite_jours": int(d["duree_validite_jours"]),
            "delai_intervention": d["delai_intervention"],
            "conditions_paiement": d["conditions_paiement"],
            "penalites_retard": d["penalites_retard"],
            "mention_dechets": d["mention_dechets"],
            "remise_globale_type": d["remise_globale_type"],
            "remise_globale_valeur": _dec(d["remise_globale_valeur"]),
            "total_ht": _dec(d["total_ht"]),
            "total_tva": _dec(d["total_tva"]),
            "total_ttc": _dec(d["total_ttc"]),
            "valide_le": _iso(d["valide_le"]),
            "envoye_le": _iso(d["envoye_le"]),
            "reponse_client_le": _iso(d["reponse_client_le"]),
            "archive_le": _iso(d["archive_le"]),
            "created_at": _iso(d["created_at"]),
            "lignes": par_devis.get(d["id"], []),
        }
        for d in devis_rows
    ]


# ---------------------------------------------------------------------------
# Dossier client simplifié pour m4_clients (US-34)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ResumeDevisClient:
    """Résumé d'un devis d'un client pour sa fiche E19 (US-34, lecture seule sous RLS)."""

    id: UUID
    numero: str | None
    numero_version: int
    statut: str
    objet: str | None
    total_ttc: Decimal | None
    date_emission: date | None
    created_at: datetime


_STATUTS_EN_COURS = ("BROUILLON", "A_VALIDER", "VALIDE", "ENVOYE")


async def devis_en_cours_par_client(s: AsyncSession) -> dict[UUID, int]:
    """Nombre de devis actifs en cours par client_id (E18 filtre « Devis en cours », US-34)."""
    lignes = (
        (
            await s.execute(
                text(
                    "SELECT client_id, count(*)::int AS total "
                    "FROM devis "
                    "WHERE entreprise_id = app_entreprise_id() "
                    "AND client_id IS NOT NULL "
                    "AND archive_le IS NULL "
                    "AND statut = ANY(:statuts) "
                    "GROUP BY client_id"
                ),
                {"statuts": list(_STATUTS_EN_COURS)},
            )
        )
        .mappings()
        .all()
    )
    return {lg["client_id"]: int(lg["total"]) for lg in lignes}


async def client_du_devis(s: AsyncSession, devis_id: UUID) -> UUID | None:
    """Identifiant du client d'un devis (lecture seule pour m10_facturation)."""
    val = (
        await s.execute(text("SELECT client_id FROM devis WHERE id = :id"), {"id": devis_id})
    ).scalar_one_or_none()
    return UUID(str(val)) if val is not None else None


@dataclass(frozen=True, slots=True)
class DossierAFacturer:
    """Total du devis et toutes les versions de son dossier : une facture émise sur une version
    antérieure compte dans ce qui est déjà facturé (m10)."""

    total_ttc: Decimal
    versions: tuple[UUID, ...]


async def dossier_a_facturer(
    s: AsyncSession, devis_id: UUID, *, verrouiller: bool = False
) -> DossierAFacturer | None:
    """``verrouiller`` : sérialise les émissions de factures d'un même dossier."""
    verrou = " FOR UPDATE" if verrouiller else ""
    versions = (
        await s.execute(
            text(
                "SELECT id, total_ttc FROM devis "
                "WHERE dossier_id = (SELECT dossier_id FROM devis WHERE id = :id) "
                f"ORDER BY id{verrou}"
            ),
            {"id": devis_id},
        )
    ).all()
    total = next((v.total_ttc for v in versions if v.id == devis_id), None)
    if total is None:
        return None
    return DossierAFacturer(total_ttc=total, versions=tuple(v.id for v in versions))


async def chantier_du_devis(s: AsyncSession, devis_id: UUID) -> UUID | None:
    """Identifiant du chantier d'un devis (lecture seule pour m10_facturation)."""
    val = (
        await s.execute(text("SELECT chantier_id FROM devis WHERE id = :id"), {"id": devis_id})
    ).scalar_one_or_none()
    return UUID(str(val)) if val is not None else None


async def devis_du_client(s: AsyncSession, client_id: UUID) -> tuple[ResumeDevisClient, ...]:
    """Dernière version non archivée de chaque dossier devis du client (E19, US-34)."""
    lignes = (
        (
            await s.execute(
                text(
                    "SELECT id, numero, numero_version, statut, objet, total_ttc, "
                    "date_emission, created_at "
                    "FROM ("
                    "  SELECT DISTINCT ON (dossier_id) "
                    "    id, snapshot_legal ->> 'numero_devis' AS numero, numero_version, "
                    "    statut, objet, total_ttc, date_emission, created_at "
                    "  FROM devis "
                    "  WHERE entreprise_id = app_entreprise_id() "
                    "    AND client_id = :client_id "
                    "    AND archive_le IS NULL "
                    "  ORDER BY dossier_id, numero_version DESC"
                    ") derniers "
                    "ORDER BY created_at DESC, id DESC LIMIT 100"
                ),
                {"client_id": client_id},
            )
        )
        .mappings()
        .all()
    )
    return tuple(
        ResumeDevisClient(
            id=lg["id"],
            numero=lg["numero"],
            numero_version=int(lg["numero_version"]),
            statut=lg["statut"],
            objet=lg["objet"],
            total_ttc=lg["total_ttc"],
            date_emission=lg["date_emission"],
            created_at=lg["created_at"],
        )
        for lg in lignes
    )
