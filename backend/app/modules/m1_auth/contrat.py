"""Contrat public de m1_auth : SEULE interface que les autres modules (m2, m5, m6) utilisent.

Lecture uniquement : aucun autre module n'écrit dans `entreprise`. Les objets rendus sont
des dataclasses immuables, jamais des lignes SQL ni des modèles de l'API.
"""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.m1_auth.service import Logo, lire_logo

__all__ = [
    "CONSENTEMENTS_IA",
    "DestinataireNotification",
    "EntrepriseDevis",
    "EntrepriseFacture",
    "Logo",
    "consentement_ia_actif",
    "destinataire_notification",
    "entreprise_courante",
    "entreprise_facture",
    "logo_entreprise",
]

# Tout envoi au fournisseur d'IA, vocal comme écrit (DEC-039) : CGU, politique de
# confidentialité ET consentement à la dictée, chacun accepté et non retiré (US-42).
CONSENTEMENTS_IA = ("CGU", "POLITIQUE_CONFIDENTIALITE", "TRAITEMENT_VOCAL_IA")


@dataclass(frozen=True, slots=True)
class EntrepriseDevis:
    """Ce dont m5 a besoin pour calculer un devis et annoncer ce qui bloque sa validation."""

    regime_tva: str | None  # ASSUJETTI, FRANCHISE_BASE (TVA à 0, art. 293 B CGI) ou None
    taux_tva_defaut: Decimal | None
    profil_complet: bool
    abonnement_actif: bool
    penalites_retard_defaut: str | None  # B2B (RG_07)
    mediateur_consommation: str | None  # B2C (RG_07)


@dataclass(frozen=True, slots=True)
class EntrepriseFacture:
    """Informations entreprise en lecture seule pour m10_facturation."""

    regime_tva: str | None
    taux_tva_defaut: Decimal | None
    profil_complet: bool
    abonnement_actif: bool
    pdp_active: bool
    pdp_identifiant_tiers: str | None
    conditions_paiement_defaut: str | None
    penalites_retard_defaut: str | None


async def entreprise_courante(s: AsyncSession) -> EntrepriseDevis:
    """Entreprise du contexte tenant de `s` (RLS : `id = app_entreprise_id()`)."""
    ligne = (
        (
            await s.execute(
                text(
                    "SELECT regime_tva, taux_tva_defaut, profil_complet, statut_abonnement, "
                    "penalites_retard_defaut, mediateur_consommation "
                    "FROM entreprise WHERE id = app_entreprise_id()"
                )
            )
        )
        .mappings()
        .one()
    )
    return EntrepriseDevis(
        regime_tva=ligne["regime_tva"],
        taux_tva_defaut=ligne["taux_tva_defaut"],
        profil_complet=ligne["profil_complet"],
        abonnement_actif=ligne["statut_abonnement"] in ("ACTIF", "ESSAI"),
        penalites_retard_defaut=ligne["penalites_retard_defaut"],
        mediateur_consommation=ligne["mediateur_consommation"],
    )


async def entreprise_facture(s: AsyncSession) -> EntrepriseFacture:
    """Informations entreprise pour m10_facturation sous RLS."""
    ligne = (
        (
            await s.execute(
                text(
                    "SELECT regime_tva, taux_tva_defaut, profil_complet, statut_abonnement, "
                    "pdp_active, pdp_identifiant_tiers, conditions_paiement_defaut, "
                    "penalites_retard_defaut "
                    "FROM entreprise WHERE id = app_entreprise_id()"
                )
            )
        )
        .mappings()
        .one()
    )
    return EntrepriseFacture(
        regime_tva=ligne["regime_tva"],
        taux_tva_defaut=ligne["taux_tva_defaut"],
        profil_complet=ligne["profil_complet"],
        abonnement_actif=ligne["statut_abonnement"] in ("ACTIF", "ESSAI"),
        pdp_active=bool(ligne["pdp_active"]),
        pdp_identifiant_tiers=ligne["pdp_identifiant_tiers"],
        conditions_paiement_defaut=ligne["conditions_paiement_defaut"],
        penalites_retard_defaut=ligne["penalites_retard_defaut"],
    )


async def logo_entreprise(s: AsyncSession, cle: str) -> Logo:
    """Octets du logo ``cle`` (celle figée dans l'instantané d'un devis, RG_05), pour le PDF
    (m6). La clé doit appartenir à l'entreprise du contexte tenant de `s` : `ValueError`
    sinon ; `StorageError` si l'objet est illisible."""
    entreprise_id = (await s.execute(text("SELECT app_entreprise_id()"))).scalar_one()
    return await lire_logo(entreprise_id, cle)


@dataclass(frozen=True, slots=True)
class DestinataireNotification:
    """Coordonnées minimales d'un utilisateur pour l'envoi d'une notification e-mail (US-11)."""

    email: str
    prenom: str | None
    notifications_email_actives: bool


async def destinataire_notification(
    s: AsyncSession, utilisateur_id: UUID
) -> DestinataireNotification | None:
    """Lit sous RLS l'adresse et la préférence de notification de l'auteur d'une dictée."""
    ligne = (
        (
            await s.execute(
                text(
                    "SELECT email, prenom, notifications_email_actives FROM utilisateur "
                    "WHERE id = :uid AND supprime_le IS NULL AND email_verifie = true"
                ),
                {"uid": utilisateur_id},
            )
        )
        .mappings()
        .first()
    )
    if ligne is None:
        return None
    return DestinataireNotification(
        email=ligne["email"],
        prenom=ligne["prenom"],
        notifications_email_actives=bool(ligne["notifications_email_actives"]),
    )


async def consentement_ia_actif(s: AsyncSession, utilisateur_id: UUID) -> bool:
    """Vrai si l'utilisateur a accepté, sans les retirer, les trois consentements exigés
    avant tout traitement par l'IA (`CONSENTEMENTS_IA`). Lu sous RLS (contexte tenant)."""
    actifs = (
        await s.execute(
            text(
                "SELECT count(DISTINCT type_consentement) FROM consentement_utilisateur "
                "WHERE utilisateur_id = :uid AND revoque_le IS NULL "
                "AND type_consentement = ANY(CAST(:types AS text[]))"
            ),
            {"uid": utilisateur_id, "types": list(CONSENTEMENTS_IA)},
        )
    ).scalar_one()
    return bool(actifs == len(CONSENTEMENTS_IA))
