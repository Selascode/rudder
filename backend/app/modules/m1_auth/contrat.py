"""Contrat public de m1_auth : SEULE interface que les autres modules (m5) utilisent.

Lecture uniquement : aucun autre module n'écrit dans `entreprise`. Les objets rendus sont
des dataclasses immuables, jamais des lignes SQL ni des modèles de l'API.
"""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True, slots=True)
class EntrepriseDevis:
    """Ce dont m5 a besoin pour calculer un devis et annoncer ce qui bloque sa validation."""

    regime_tva: str | None  # ASSUJETTI, FRANCHISE_BASE (TVA à 0, art. 293 B CGI) ou None
    taux_tva_defaut: Decimal | None
    profil_complet: bool
    abonnement_actif: bool
    penalites_retard_defaut: str | None  # B2B (RG_07)
    mediateur_consommation: str | None  # B2C (RG_07)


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
        abonnement_actif=ligne["statut_abonnement"] == "ACTIF",
        penalites_retard_defaut=ligne["penalites_retard_defaut"],
        mediateur_consommation=ligne["mediateur_consommation"],
    )
