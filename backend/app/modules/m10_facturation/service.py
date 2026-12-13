"""Logique métier de m10_facturation : cycle facture/avoir, Factur-X, règlements et PDP."""

import asyncio
import json
import logging
from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from html import escape
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import RowMapping
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import MissingSettingError, get_settings
from app.core.database import TenantContext
from app.core.erreurs_sql import CHECK_VIOLATION, message_pg, sqlstate
from app.core.mail import EmailSender, OutgoingEmail, PieceJointe
from app.core.storage import StorageError, deposer_objet, lire_objet
from app.modules.m1_auth import contrat as m1
from app.modules.m4_clients import contrat as m4
from app.modules.m5_devis import contrat as m5
from app.modules.m5_devis.schemas import RemiseIn, RemiseOut, TotalTvaOut
from app.modules.m6_documents.rendu import LogoIntegre
from app.modules.m10_facturation import repository as repo
from app.modules.m10_facturation.calcul import (
    CalculImpossible,
    Deduction,
    LigneACalculer,
    Remise,
    calculer_facture,
    reste_a_payer,
    total_ligne,
)
from app.modules.m10_facturation.facturx import FactureDoc, LigneFactureDoc, TvaFactureDoc
from app.modules.m10_facturation.pdp import PdpClient
from app.modules.m10_facturation.rendu import rendre_facturx_complet
from app.modules.m10_facturation.schemas import (
    CompteursFactures,
    FactureCreate,
    FactureDepuisDevisCreate,
    FactureDetail,
    FactureEnvoyerIn,
    FactureResume,
    FactureUpdate,
    LigneFactureCreate,
    LigneFactureOut,
    LigneFactureUpdate,
    ReglementCreate,
    ReglementOut,
)

logger = logging.getLogger(__name__)
FUSEAU_LEGAL = ZoneInfo("Europe/Paris")
_CENTIME = Decimal("0.01")
_PDP_INDISPONIBLE = (
    "Transmission électronique pas encore disponible : envoyez le PDF de la facture au client."
)
_TYPES_SOLDE = ("SOLDE", "FINALE")  # reprennent tout le devis, moins ce qui est déjà facturé
_LIBELLES_DEDUCTION = {
    "ACOMPTE": "Acompte {} déduit",
    "INTERMEDIAIRE": "Situation {} déduite",
    "SOLDE": "Facture {} déduite",
    "FINALE": "Facture {} déduite",
}


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


def _remise(type_: str | None, valeur: Decimal | None) -> Remise | None:
    if type_ == "POURCENTAGE":
        return Remise("POURCENTAGE", valeur or Decimal(0))
    if type_ == "MONTANT":
        return Remise("MONTANT", valeur or Decimal(0))
    return None


def _remise_out(r: Remise | None) -> RemiseOut | None:
    return None if r is None else RemiseOut(type=r.type, valeur=r.valeur)


def _ligne_out(lg: RowMapping) -> LigneFactureOut:
    return LigneFactureOut.model_validate(
        {
            **lg,
            "remise": _remise_out(_remise(lg["remise_ligne_type"], lg["remise_ligne_valeur"])),
        }
    )


def _resume(row: RowMapping) -> FactureResume:
    return FactureResume.model_validate({**row, "reste_a_payer_ttc": _reste(row)})


def _reste(row: RowMapping) -> Decimal:
    return reste_a_payer(row["total_ttc"], row["montant_regle_ttc"], row["montant_avoirs_ttc"])


async def _lire(s: AsyncSession, facture_id: UUID, *, verrouiller: bool = False) -> RowMapping:
    row = await repo.lire(s, facture_id, verrouiller=verrouiller)
    if row is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Facture introuvable.")
    return row


async def _brouillon(s: AsyncSession, facture_id: UUID) -> RowMapping:
    row = await _lire(s, facture_id, verrouiller=True)
    if row["statut"] != "BROUILLON":
        raise _http(
            status.HTTP_409_CONFLICT,
            "Cette facture est émise et immuable : créez un avoir pour la rectifier.",
        )
    return row


async def _blocages_emission(
    s: AsyncSession, facture: RowMapping, lignes: list[RowMapping]
) -> list[str]:
    if facture["statut"] != "BROUILLON":
        return []
    ent = await m1.entreprise_facture(s)
    blocages: list[str] = []
    if not ent.abonnement_actif:
        blocages.append("Abonnement suspendu : réactivez-le avant d'émettre une facture.")
    if not ent.profil_complet:
        blocages.append("Complétez le profil de l'entreprise (mentions légales obligatoires).")
    if facture["client_id"] is None:
        blocages.append("Choisissez un client.")
    else:
        cli = await m4.trouver_client_actif(s, facture["client_id"])
        if cli is None:
            blocages.append("Le client de cette facture est désactivé.")
        elif not (cli.adresse_facturation or "").strip():
            blocages.append("Ajoutez l'adresse de facturation du client.")
    if not lignes:
        blocages.append("Ajoutez au moins une ligne.")
    if ent.regime_tva == "FRANCHISE_BASE" and any(lg["taux_tva"] != 0 for lg in lignes):
        blocages.append("TVA interdite en franchise en base (art. 293 B CGI).")
    if facture["type_facture"] == "AVOIR":
        blocages += await _blocages_avoir(s, facture)
    elif facture["devis_id"] is not None:
        blocages += await _blocages_devis(s, facture, lignes)
    return blocages


async def _blocages_avoir(s: AsyncSession, avoir: RowMapping) -> list[str]:
    origine = await repo.lire(s, avoir["facture_origine_id"])
    if origine is None or (
        origine["montant_avoirs_ttc"] + avoir["total_ttc"] <= origine["total_ttc"]
    ):
        return []
    return ["Le total des avoirs dépasse le montant de la facture d'origine."]


async def _blocages_devis(
    s: AsyncSession, facture: RowMapping, lignes: list[RowMapping]
) -> list[str]:
    """Le client ne paie jamais plus que son devis (DEC-070)."""
    dossier = await m5.dossier_a_facturer(s, facture["devis_id"])
    if dossier is None:
        return []
    deja = await repo.deja_facture(s, dossier.versions)
    if facture["type_facture"] in _TYPES_SOLDE:
        attendues = {(d["facture_id"], d["taux_tva"]): d["base_ht"] for d in deja}
        presentes = {
            (lg["facture_deduite_id"], lg["taux_tva"]): -lg["total_ligne_ht"]
            for lg in lignes
            if lg["facture_deduite_id"] is not None
        }
        if attendues != presentes:
            return [
                "Une facture ou un avoir a été émis sur ce devis depuis la préparation de ce "
                "solde : supprimez ce brouillon et recréez-le depuis le devis."
            ]
    if _total_ttc(deja) + facture["total_ttc"] > dossier.total_ttc:
        return [
            "Le total facturé dépasse le montant du devis : facturez le solde, ou créez un "
            "avenant pour les travaux supplémentaires."
        ]
    return []


def _total_ttc(deja: list[RowMapping]) -> Decimal:
    return sum((d["base_ht"] + d["montant_tva"] for d in deja), Decimal("0.00"))


async def _inserer_deductions(s: AsyncSession, facture_id: UUID, deja: list[RowMapping]) -> None:
    """Une ligne négative par facture déjà émise et par taux de TVA. Le signe est porté par la
    quantité : EN 16931 (BR-27) interdit un prix unitaire négatif."""
    for d in deja:
        await repo.inserer_ligne(
            s,
            facture_id,
            {
                "designation": _LIBELLES_DEDUCTION[d["type_facture"]].format(d["numero"]),
                "type_ligne": "FORFAIT",
                "unite": "FORFAIT",
                "quantite": Decimal(-1 if d["base_ht"] > 0 else 1),
                "prix_unitaire_ht": abs(d["base_ht"]),
                "taux_tva": d["taux_tva"],
                "remise_ligne_type": None,
                "remise_ligne_valeur": None,
                "facture_deduite_id": d["facture_id"],
                "tva_deduite": d["montant_tva"],
            },
        )


async def _detail(s: AsyncSession, row: RowMapping) -> FactureDetail:
    lignes = await repo.lignes(s, row["id"])
    tva = await repo.totaux_tva(s, row["id"])
    regs = await repo.reglements(s, row["id"])
    blocages = await _blocages_emission(s, row, lignes)
    return FactureDetail.model_validate(
        {
            **row,
            "reste_a_payer_ttc": _reste(row),
            "remise_globale": _remise_out(_remise_globale(row)),
            "lignes": [_ligne_out(lg) for lg in lignes],
            "totaux_tva": [TotalTvaOut.model_validate(t) for t in tva],
            "reglements": [ReglementOut.model_validate(r) for r in regs],
            "blocages_emission": blocages,
        }
    )


def _remise_globale(row: RowMapping) -> Remise | None:
    return _remise(row["remise_globale_type"], row["remise_globale_valeur"])


def _a_calculer(lg: RowMapping) -> LigneACalculer:
    return LigneACalculer(
        quantite=lg["quantite"],
        prix_unitaire_ht=lg["prix_unitaire_ht"],
        taux_tva=lg["taux_tva"],
        remise=_remise(lg["remise_ligne_type"], lg["remise_ligne_valeur"]),
    )


async def _recalculer(s: AsyncSession, facture_id: UUID) -> None:
    facture = await _lire(s, facture_id)
    lignes = await repo.lignes(s, facture_id)
    travaux = [lg for lg in lignes if lg["facture_deduite_id"] is None]
    deductions = [lg for lg in lignes if lg["facture_deduite_id"] is not None]
    try:
        totaux = calculer_facture(
            [_a_calculer(lg) for lg in travaux],
            _remise_globale(facture),
            [
                Deduction(lg["taux_tva"], total_ligne(_a_calculer(lg)), -lg["tva_deduite"])
                for lg in deductions
            ],
        )
    except CalculImpossible as exc:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    await repo.ecrire_totaux(s, facture_id, [lg["id"] for lg in travaux + deductions], totaux)


async def _refuser_deduction(s: AsyncSession, facture_id: UUID, ligne_id: UUID) -> None:
    if any(
        lg["id"] == ligne_id and lg["facture_deduite_id"] is not None
        for lg in await repo.lignes(s, facture_id)
    ):
        raise _http(
            status.HTTP_409_CONFLICT,
            "Cette ligne déduit une facture déjà émise : elle ne se modifie pas.",
        )


async def _taux(s: AsyncSession, demande: Decimal | None) -> Decimal:
    ent = await m1.entreprise_facture(s)
    if ent.regime_tva == "FRANCHISE_BASE":
        if demande is not None and demande != 0:
            raise _http(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "TVA interdite en franchise en base (art. 293 B CGI).",
            )
        return Decimal(0)
    if demande is not None:
        return demande
    if ent.taux_tva_defaut is None:
        raise _http(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Précisez le taux de TVA ou renseignez le taux par défaut dans votre profil.",
        )
    return ent.taux_tva_defaut


async def _verifier_rattachement(
    s: AsyncSession, client_id: UUID | None, chantier_id: UUID | None
) -> None:
    if client_id is not None and await m4.trouver_client_actif(s, client_id) is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Client introuvable.")
    if chantier_id is not None:
        ch = await m4.trouver_chantier_actif(s, chantier_id)
        if ch is None or ch.client_id != client_id:
            raise _http(status.HTTP_404_NOT_FOUND, "Chantier introuvable pour ce client.")


def _champs_remise(r: RemiseIn | None) -> dict[str, Any]:
    return {
        "remise_ligne_type": r.type if r else None,
        "remise_ligne_valeur": r.valeur if r else None,
    }


# ---------------------------------------------------------------------------
# Lecture & CRUD brouillon
# ---------------------------------------------------------------------------


async def lister(
    s: AsyncSession,
    *,
    q: str | None,
    statut: str | None,
    type_facture: str | None,
    client_id: UUID | None,
    decalage: int,
) -> list[FactureResume]:
    rows = await repo.lister(
        s, q=q, statut=statut, type_facture=type_facture, client_id=client_id, decalage=decalage
    )
    return [_resume(r) for r in rows]


async def compteurs(s: AsyncSession) -> CompteursFactures:
    return CompteursFactures.model_validate(dict(await repo.compteurs(s)))


async def lire(s: AsyncSession, facture_id: UUID) -> FactureDetail:
    return await _detail(s, await _lire(s, facture_id))


async def creer(s: AsyncSession, data: FactureCreate) -> FactureDetail:
    await _verifier_rattachement(s, data.client_id, data.chantier_id)
    ent = await m1.entreprise_facture(s)
    echeance = data.date_echeance or (datetime.now(FUSEAU_LEGAL).date() + timedelta(days=30))
    fid = await repo.creer(
        s,
        {
            "client_id": data.client_id,
            "chantier_id": data.chantier_id,
            "type_facture": data.type_facture,
            "objet": data.objet,
            "date_echeance": echeance,
            "conditions_paiement": data.conditions_paiement or ent.conditions_paiement_defaut,
            "penalites_retard": data.penalites_retard or ent.penalites_retard_defaut,
            "mention_escompte": data.mention_escompte,
        },
    )
    for lg in data.lignes:
        await repo.inserer_ligne(
            s,
            fid,
            {
                "designation": lg.designation,
                "type_ligne": lg.type_ligne,
                "unite": lg.unite,
                "quantite": lg.quantite,
                "prix_unitaire_ht": lg.prix_unitaire_ht,
                "taux_tva": await _taux(s, lg.taux_tva),
                **_champs_remise(lg.remise),
            },
        )
    if data.lignes:
        await _recalculer(s, fid)
    return await lire(s, fid)


async def creer_depuis_devis(
    s: AsyncSession, devis_id: UUID, data: FactureDepuisDevisCreate
) -> FactureDetail:
    devis = await m5.devis_fige(s, devis_id)
    if devis is None or devis.statut not in ("VALIDE", "ENVOYE", "ACCEPTE"):
        raise _http(
            status.HTTP_409_CONFLICT,
            "Le devis doit être validé ou accepté pour générer une facture.",
        )
    dossier = await m5.dossier_a_facturer(s, devis_id, verrouiller=True)
    deja = await repo.deja_facture(s, dossier.versions) if dossier else []
    if deja and _total_ttc(deja) >= devis.total_ttc:
        raise _http(status.HTTP_409_CONFLICT, "Ce devis est déjà entièrement facturé.")
    cli_id_raw = await m5.client_du_devis(s, devis_id)
    if cli_id_raw is None:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ce devis n'a pas de client rattaché.")
    chantier_id = await m5.chantier_du_devis(s, devis_id)

    pct = data.pourcentage_acompte
    if data.type_facture == "ACOMPTE" and pct is None:
        snap_pct = devis.snapshot.get("acompte_pourcentage")
        pct = Decimal(str(snap_pct)) if snap_pct else Decimal("30.00")

    echeance = data.date_echeance or (datetime.now(FUSEAU_LEGAL).date() + timedelta(days=30))
    objet = data.objet or (
        f"Acompte {pct}% — {devis.objet or devis.numero}"
        if data.type_facture == "ACOMPTE" and pct is not None
        else (devis.objet or f"Facture — Devis {devis.numero}")
    )
    fid = await repo.creer(
        s,
        {
            "devis_id": devis_id,
            "client_id": cli_id_raw,
            "chantier_id": chantier_id,
            "type_facture": data.type_facture,
            "objet": objet[:255],
            "date_echeance": echeance,
            "conditions_paiement": devis.conditions_paiement,
            "penalites_retard": devis.penalites_retard,
            "pourcentage_acompte": pct if data.type_facture == "ACOMPTE" else None,
            # L'acompte est calculé sur les totaux du devis, remise déjà comprise.
            "remise_globale_type": (
                None if data.type_facture == "ACOMPTE" else devis.remise_globale_type
            ),
            "remise_globale_valeur": (
                None if data.type_facture == "ACOMPTE" else devis.remise_globale_valeur
            ),
        },
    )

    if data.type_facture == "ACOMPTE" and pct is not None:
        # Ventilation proportionnelle par taux de TVA pour respecter RG_03 et l'exactitude fiscale.
        taux_list = devis.totaux_tva or ((),)
        if devis.totaux_tva:
            for tva in devis.totaux_tva:
                montant_ht = ((tva.base_ht * pct) / Decimal(100)).quantize(
                    _CENTIME, rounding=ROUND_HALF_UP
                )
                await repo.inserer_ligne(
                    s,
                    fid,
                    {
                        "designation": (
                            f"Acompte {pct}% sur devis {devis.numero} (TVA {tva.taux_tva}%)"
                        )[:255],
                        "type_ligne": "FORFAIT",
                        "unite": "FORFAIT",
                        "quantite": Decimal(1),
                        "prix_unitaire_ht": montant_ht,
                        "taux_tva": tva.taux_tva,
                        "remise_ligne_type": None,
                        "remise_ligne_valeur": None,
                    },
                )
        else:
            _ = taux_list
            montant_ht = ((devis.total_ht * pct) / Decimal(100)).quantize(
                _CENTIME, rounding=ROUND_HALF_UP
            )
            await repo.inserer_ligne(
                s,
                fid,
                {
                    "designation": f"Acompte {pct}% sur devis {devis.numero}"[:255],
                    "type_ligne": "FORFAIT",
                    "unite": "FORFAIT",
                    "quantite": Decimal(1),
                    "prix_unitaire_ht": montant_ht,
                    "taux_tva": Decimal(0),
                    "remise_ligne_type": None,
                    "remise_ligne_valeur": None,
                },
            )
    else:
        for lg in devis.lignes:
            await repo.inserer_ligne(
                s,
                fid,
                {
                    "designation": lg.designation,
                    "type_ligne": lg.type_ligne,
                    "unite": lg.unite,
                    "quantite": lg.quantite,
                    "prix_unitaire_ht": lg.prix_unitaire_ht,
                    "taux_tva": lg.taux_tva,
                    "remise_ligne_type": lg.remise_type,
                    "remise_ligne_valeur": lg.remise_valeur,
                },
            )
        if data.type_facture in _TYPES_SOLDE:
            await _inserer_deductions(s, fid, deja)
    await _recalculer(s, fid)
    return await lire(s, fid)


async def modifier(s: AsyncSession, facture_id: UUID, data: FactureUpdate) -> FactureDetail:
    courante = await _brouillon(s, facture_id)
    champs = data.model_dump(exclude_unset=True)
    if "client_id" in champs and "chantier_id" not in champs:
        champs["chantier_id"] = None
    client_cible = champs.get("client_id", courante["client_id"])
    chantier_cible = champs.get("chantier_id", courante["chantier_id"])
    await _verifier_rattachement(s, client_cible, chantier_cible)
    if champs:
        await repo.modifier(s, facture_id, champs)
    return await lire(s, facture_id)


async def supprimer(s: AsyncSession, facture_id: UUID) -> None:
    await _brouillon(s, facture_id)
    await repo.supprimer(s, facture_id)


async def ajouter_ligne(
    s: AsyncSession, facture_id: UUID, data: LigneFactureCreate
) -> FactureDetail:
    await _brouillon(s, facture_id)
    await repo.inserer_ligne(
        s,
        facture_id,
        {
            "designation": data.designation,
            "type_ligne": data.type_ligne,
            "unite": data.unite,
            "quantite": data.quantite,
            "prix_unitaire_ht": data.prix_unitaire_ht,
            "taux_tva": await _taux(s, data.taux_tva),
            **_champs_remise(data.remise),
        },
    )
    await _recalculer(s, facture_id)
    return await lire(s, facture_id)


async def modifier_ligne(
    s: AsyncSession, facture_id: UUID, ligne_id: UUID, data: LigneFactureUpdate
) -> FactureDetail:
    await _brouillon(s, facture_id)
    await _refuser_deduction(s, facture_id, ligne_id)
    champs = data.model_dump(exclude_unset=True, exclude={"remise", "taux_tva"})
    if "remise" in data.model_fields_set:
        champs |= _champs_remise(data.remise)
    if "taux_tva" in data.model_fields_set:
        champs["taux_tva"] = await _taux(s, data.taux_tva)
    if champs:
        if not await repo.modifier_ligne(s, facture_id, ligne_id, champs):
            raise _http(status.HTTP_404_NOT_FOUND, "Ligne introuvable.")
        await _recalculer(s, facture_id)
    return await lire(s, facture_id)


async def supprimer_ligne(s: AsyncSession, facture_id: UUID, ligne_id: UUID) -> FactureDetail:
    facture = await _brouillon(s, facture_id)
    if facture["type_facture"] != "AVOIR":  # un avoir partiel peut laisser les déductions
        await _refuser_deduction(s, facture_id, ligne_id)
    if not await repo.supprimer_ligne(s, facture_id, ligne_id):
        raise _http(status.HTTP_404_NOT_FOUND, "Ligne introuvable.")
    await _recalculer(s, facture_id)
    return await lire(s, facture_id)


# ---------------------------------------------------------------------------
# Émission, Factur-X (PDF + XML), Envoi, Règlements, Avoir, PDP
# ---------------------------------------------------------------------------


def _facture_doc(row: RowMapping, lignes: list[RowMapping], tva: list[RowMapping]) -> FactureDoc:
    snap_brut = row["snapshot_legal"]
    snapshot: Mapping[str, Any] = (
        json.loads(json.dumps(snap_brut), parse_float=Decimal)
        if isinstance(snap_brut, dict)
        else {}
    )
    return FactureDoc(
        id=UUID(str(row["id"])),
        numero=str(row["numero"]),
        type_facture=str(row["type_facture"]),
        numero_devis=snapshot.get("numero_devis"),
        numero_facture_origine=snapshot.get("numero_facture_origine"),
        objet=row["objet"],
        date_emission=row["date_emission"],
        date_echeance=row["date_echeance"],
        conditions_paiement=row["conditions_paiement"],
        penalites_retard=row["penalites_retard"],
        mention_escompte=row["mention_escompte"],
        pourcentage_acompte=row["pourcentage_acompte"],
        remise_globale_ht=row["remise_globale_ht"],
        total_ht=row["total_ht"],
        total_tva=row["total_tva"],
        total_ttc=row["total_ttc"],
        montant_regle_ttc=row["montant_regle_ttc"],
        lignes=tuple(
            LigneFactureDoc(
                ordre=int(lg["ordre"]),
                designation=str(lg["designation"]),
                unite=str(lg["unite"]),
                quantite=lg["quantite"],
                prix_unitaire_ht=lg["prix_unitaire_ht"],
                taux_tva=lg["taux_tva"],
                total_ligne_ht=lg["total_ligne_ht"],
            )
            for lg in lignes
        ),
        totaux_tva=tuple(
            TvaFactureDoc(
                taux_tva=t["taux_tva"],
                base_ht=t["base_ht"],
                montant_tva=t["montant_tva"],
            )
            for t in tva
        ),
        snapshot=snapshot,
    )


async def _generer_et_stocker_facturx(
    s: AsyncSession, ctx: TenantContext, row: RowMapping
) -> tuple[bytes, bytes]:
    lignes = await repo.lignes(s, row["id"])
    tva = await repo.totaux_tva(s, row["id"])
    doc = _facture_doc(row, lignes, tva)
    ent = doc.snapshot.get("entreprise")
    cle_logo = ent.get("logo_url") if isinstance(ent, dict) else None
    logo: LogoIntegre | None = None
    if isinstance(cle_logo, str) and cle_logo:
        logo_obj = await m1.logo_entreprise(s, cle_logo)
        logo = LogoIntegre(logo_obj.contenu, logo_obj.type_mime)
    pdf_bytes, xml_bytes = await asyncio.to_thread(rendre_facturx_complet, doc, logo)
    prefixe = f"{get_settings().S3_PREFIX_PDFS}{ctx.entreprise_id}/factures"
    cle_pdf = f"{prefixe}/{doc.id}.pdf"
    cle_xml = f"{prefixe}/{doc.id}.xml"
    await deposer_objet(cle_pdf, pdf_bytes, "application/pdf")
    await deposer_objet(cle_xml, xml_bytes, "text/xml")
    await repo.enregistrer_documents(s, doc.id, pdf_url=cle_pdf, xml_url=cle_xml)
    return pdf_bytes, xml_bytes


async def emettre(s: AsyncSession, ctx: TenantContext, facture_id: UUID) -> FactureDetail:
    """Émet la facture : numéro fiscal sans trou (F-AAAA-NNN / AV-AAAA-NNN) et Factur-X."""
    row = await _brouillon(s, facture_id)
    # Deux émissions simultanées sur un même devis ou une même facture d'origine se suivent.
    if row["devis_id"] is not None:
        await m5.dossier_a_facturer(s, row["devis_id"], verrouiller=True)
    if row["facture_origine_id"] is not None:
        await _lire(s, row["facture_origine_id"], verrouiller=True)
    lignes = await repo.lignes(s, facture_id)
    blocages = await _blocages_emission(s, row, lignes)
    if blocages:
        raise _http(status.HTTP_409_CONFLICT, " ".join(blocages))
    try:
        await repo.emettre(s, facture_id)
    except DBAPIError as exc:
        if sqlstate(exc) == CHECK_VIOLATION:
            raise _http(status.HTTP_409_CONFLICT, message_pg(exc)) from None
        raise
    emise = await _lire(s, facture_id)
    try:
        await _generer_et_stocker_facturx(s, ctx, emise)
    except (StorageError, MissingSettingError):
        logger.warning("Stockage S3 indisponible à l'émission de %s (rattrapable)", facture_id)
    return await lire(s, facture_id)


async def _assurer_documents(
    s: AsyncSession, ctx: TenantContext, row: RowMapping
) -> tuple[bytes, bytes]:
    if row["statut"] == "BROUILLON":
        raise _http(status.HTTP_409_CONFLICT, "Émettez la facture avant de télécharger le PDF.")
    if row["pdf_url"] and row["facturx_xml_url"]:
        try:
            return await lire_objet(str(row["pdf_url"])), await lire_objet(
                str(row["facturx_xml_url"])
            )
        except (StorageError, MissingSettingError):
            raise _http(
                status.HTTP_503_SERVICE_UNAVAILABLE, "Stockage des factures indisponible."
            ) from None
    try:
        return await _generer_et_stocker_facturx(s, ctx, row)
    except (StorageError, MissingSettingError):
        raise _http(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Stockage des factures indisponible."
        ) from None


async def pdf_facture(s: AsyncSession, ctx: TenantContext, facture_id: UUID) -> tuple[str, bytes]:
    row = await _lire(s, facture_id)
    pdf_bytes, _ = await _assurer_documents(s, ctx, row)
    return f"Facture-{row['numero']}.pdf", pdf_bytes


async def xml_facture(s: AsyncSession, ctx: TenantContext, facture_id: UUID) -> tuple[str, bytes]:
    row = await _lire(s, facture_id)
    _, xml_bytes = await _assurer_documents(s, ctx, row)
    return f"Factur-X-{row['numero']}.xml", xml_bytes


async def envoyer(
    s: AsyncSession,
    ctx: TenantContext,
    facture_id: UUID,
    data: FactureEnvoyerIn,
    sender: EmailSender,
) -> FactureDetail:
    row = await _lire(s, facture_id, verrouiller=True)
    if row["statut"] == "BROUILLON":
        raise _http(status.HTTP_409_CONFLICT, "Émettez d'abord la facture avant de l'envoyer.")
    pdf_bytes, _ = await _assurer_documents(s, ctx, row)
    snap = row["snapshot_legal"] if isinstance(row["snapshot_legal"], dict) else {}
    cli_raw = snap.get("client")
    cli: dict[str, Any] = cli_raw if isinstance(cli_raw, dict) else {}
    ent_raw = snap.get("entreprise")
    ent: dict[str, Any] = ent_raw if isinstance(ent_raw, dict) else {}
    dest = str(data.destinataire) if data.destinataire else cli.get("email")
    if not isinstance(dest, str) or not dest.strip():
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Adresse email du client requise.")
    nom_ent = str(ent.get("nom_commercial") or "Votre artisan")
    numero = str(row["numero"])
    sujet = " ".join((data.objet or f"Votre facture {numero} — {nom_ent}").split())
    msg = data.message or (
        f"Bonjour,\n\nVeuillez trouver ci-joint la facture {numero} au format PDF Factur-X.\n\n"
        f"Cordialement,\n{nom_ent}"
    )
    courriel = OutgoingEmail(
        to=dest,
        subject=sujet,
        text=msg,
        html=f'<div style="font-family:Arial,sans-serif;color:#17243A"><p>{escape(msg)}</p></div>',
        pieces_jointes=(PieceJointe(f"Facture-{numero}.pdf", pdf_bytes, "application/pdf"),),
        reply_to=ent.get("email_contact") if isinstance(ent.get("email_contact"), str) else None,
        from_name=f"{nom_ent} via Rudder",
    )
    try:
        await sender.send(courriel)
    except Exception:
        raise _http(status.HTTP_502_BAD_GATEWAY, "L'email de facture n'est pas parti.") from None
    await repo.marquer_envoyee(s, facture_id)
    return await lire(s, facture_id)


async def enregistrer_reglement(
    s: AsyncSession, facture_id: UUID, data: ReglementCreate
) -> FactureDetail:
    row = await _lire(s, facture_id, verrouiller=True)
    if row["statut"] in ("BROUILLON", "ANNULEE"):
        raise _http(
            status.HTTP_409_CONFLICT,
            "Un règlement ne peut être enregistré que sur une facture émise.",
        )
    if data.montant_ttc <= 0:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Le montant doit être positif.")
    date_reg = data.date_reglement or datetime.now(FUSEAU_LEGAL).date()
    await repo.inserer_reglement(
        s,
        facture_id=facture_id,
        montant_ttc=data.montant_ttc,
        date_reglement=date_reg,
        mode_reglement=data.mode_reglement,
        reference=data.reference,
    )
    nouveau_regle = (row["montant_regle_ttc"] + data.montant_ttc).quantize(
        _CENTIME, rounding=ROUND_HALF_UP
    )
    du = row["total_ttc"] - row["montant_avoirs_ttc"]
    nouveau_statut = "PAYEE" if nouveau_regle >= du else "PAYEE_PARTIELLEMENT"
    await repo.maj_paiement_facture(
        s, facture_id, montant_regle_ttc=nouveau_regle, statut=nouveau_statut
    )
    return await lire(s, facture_id)


async def creer_avoir(s: AsyncSession, facture_id: UUID) -> FactureDetail:
    src = await _lire(s, facture_id)
    if src["statut"] == "BROUILLON":
        raise _http(status.HTTP_409_CONFLICT, "Une facture brouillon se supprime sans avoir.")
    if src["type_facture"] == "AVOIR":
        raise _http(status.HTTP_409_CONFLICT, "Impossible de créer un avoir sur un avoir.")
    if src["statut"] == "ANNULEE":
        raise _http(status.HTTP_409_CONFLICT, "Cette facture est déjà annulée par un avoir.")
    echeance = datetime.now(FUSEAU_LEGAL).date()
    fid = await repo.creer(
        s,
        {
            "devis_id": src["devis_id"],
            "facture_origine_id": facture_id,
            "client_id": src["client_id"],
            "chantier_id": src["chantier_id"],
            "type_facture": "AVOIR",
            "objet": f"Avoir sur facture {src['numero']}"[:255],
            "date_echeance": echeance,
            "conditions_paiement": src["conditions_paiement"],
            "penalites_retard": src["penalites_retard"],
            "mention_escompte": src["mention_escompte"],
            "remise_globale_type": src["remise_globale_type"],
            "remise_globale_valeur": src["remise_globale_valeur"],
        },
    )
    for lg in await repo.lignes(s, facture_id):
        await repo.inserer_ligne(
            s,
            fid,
            {
                "designation": lg["designation"],
                "type_ligne": lg["type_ligne"],
                "unite": lg["unite"],
                "quantite": lg["quantite"],
                "prix_unitaire_ht": lg["prix_unitaire_ht"],
                "taux_tva": lg["taux_tva"],
                "remise_ligne_type": lg["remise_ligne_type"],
                "remise_ligne_valeur": lg["remise_ligne_valeur"],
                "facture_deduite_id": lg["facture_deduite_id"],
                "tva_deduite": lg["tva_deduite"],
            },
        )
    await _recalculer(s, fid)
    return await lire(s, fid)


async def transmettre_pdp(
    s: AsyncSession, ctx: TenantContext, facture_id: UUID, pdp: PdpClient
) -> FactureDetail:
    row = await _lire(s, facture_id, verrouiller=True)
    if row["statut"] == "BROUILLON":
        raise _http(status.HTTP_409_CONFLICT, "Émettez la facture avant transmission à la PDP.")
    pdf_bytes, xml_bytes = await _assurer_documents(s, ctx, row)
    snap = row["snapshot_legal"] if isinstance(row["snapshot_legal"], dict) else {}
    ent_raw = snap.get("entreprise")
    ent_snap: dict[str, Any] = ent_raw if isinstance(ent_raw, dict) else {}
    cli_raw = snap.get("client")
    cli_snap: dict[str, Any] = cli_raw if isinstance(cli_raw, dict) else {}
    ent_cfg = await m1.entreprise_facture(s)
    siret_em = ent_snap.get("siret") if isinstance(ent_snap.get("siret"), str) else None
    siret_dest = cli_snap.get("siret") if isinstance(cli_snap.get("siret"), str) else None
    try:
        res = await pdp.deposer(
            numero=str(row["numero"]),
            pdf_facturx=pdf_bytes,
            xml_facturx=xml_bytes,
            siret_emetteur=siret_em,
            siret_destinataire=siret_dest,
            identifiant_tiers=ent_cfg.pdp_identifiant_tiers,
        )
    except MissingSettingError:
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _PDP_INDISPONIBLE) from None
    await repo.maj_pdp(
        s,
        facture_id,
        pdp_statut=res.statut,
        pdp_reference=res.reference,
        pdp_erreur=res.erreur,
        marquer_transmise=True,
    )
    return await lire(s, facture_id)


async def synchroniser_pdp(s: AsyncSession, facture_id: UUID, pdp: PdpClient) -> FactureDetail:
    row = await _lire(s, facture_id, verrouiller=True)
    ref = row["pdp_reference"]
    if not isinstance(ref, str) or not ref:
        raise _http(
            status.HTTP_409_CONFLICT,
            "Transmettez d'abord la facture à la PDP avant de synchroniser son statut.",
        )
    try:
        res = await pdp.consulter_statut(ref)
    except MissingSettingError:
        raise _http(status.HTTP_503_SERVICE_UNAVAILABLE, _PDP_INDISPONIBLE) from None
    await repo.maj_pdp(
        s,
        facture_id,
        pdp_statut=res.statut,
        pdp_reference=res.reference or ref,
        pdp_erreur=res.erreur,
    )
    return await lire(s, facture_id)
