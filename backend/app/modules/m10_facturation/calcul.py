"""Calculs déterministes des factures en Decimal (RG_03)."""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from app.modules.m5_devis.calcul import (
    CalculImpossible,
    LigneACalculer,
    Remise,
    Totaux,
    calculer,
)

__all__ = [
    "CalculImpossible",
    "LigneACalculer",
    "Remise",
    "Totaux",
    "calculer",
    "calculer_facture",
    "reste_a_payer",
]

_CENTIME = Decimal("0.01")


def calculer_facture(lignes: Sequence[LigneACalculer]) -> Totaux:
    """Calcule les totaux HT, TVA ventilée et TTC uniquement via Decimal ROUND_HALF_UP."""
    return calculer(lignes, remise_globale=None)


def reste_a_payer(total_ttc: Decimal, montant_regle_ttc: Decimal) -> Decimal:
    """Reste à encaisser borné à 0,00 € minimum."""
    reste = (total_ttc - montant_regle_ttc).quantize(_CENTIME, rounding=ROUND_HALF_UP)
    return max(Decimal("0.00"), reste)
