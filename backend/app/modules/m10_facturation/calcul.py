"""Calculs déterministes des factures en Decimal (RG_03)."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.modules.m5_devis.calcul import (
    CalculImpossible,
    LigneACalculer,
    Remise,
    TotalTva,
    Totaux,
    calculer,
    total_ligne,
)

__all__ = [
    "CalculImpossible",
    "Deduction",
    "LigneACalculer",
    "Remise",
    "Totaux",
    "calculer",
    "calculer_facture",
    "reste_a_payer",
    "total_ligne",
]

_CENTIME = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Deduction:
    """Facture déjà émise retranchée d'un solde, pour un taux de TVA. Montants négatifs."""

    taux_tva: Decimal
    montant_ht: Decimal
    montant_tva: Decimal


def calculer_facture(
    travaux: Sequence[LigneACalculer],
    remise_globale: Remise | None = None,
    deductions: Sequence[Deduction] = (),
) -> Totaux:
    """Totaux d'une facture (DEC-070). La remise globale ne porte que sur les travaux ; les
    déductions sont ajoutées ensuite avec la TVA exacte de la facture déduite, jamais
    recalculée : acomptes + solde = devis, au centime.

    ``totaux_lignes`` : les travaux, puis les déductions."""
    base = calculer(travaux, remise_globale)
    ht = {t.taux_tva: t.base_ht for t in base.tva}
    tva = {t.taux_tva: t.montant_tva for t in base.tva}
    for d in deductions:
        ht[d.taux_tva] = ht.get(d.taux_tva, Decimal("0.00")) + d.montant_ht
        tva[d.taux_tva] = tva.get(d.taux_tva, Decimal("0.00")) + d.montant_tva
    total_ht = sum(ht.values(), Decimal("0.00"))
    total_tva = sum(tva.values(), Decimal("0.00"))
    return Totaux(
        totaux_lignes=base.totaux_lignes + tuple(d.montant_ht for d in deductions),
        sous_total_ht=base.sous_total_ht,
        remise_globale_ht=base.remise_globale_ht,
        tva=tuple(TotalTva(taux, ht[taux], tva[taux]) for taux in sorted(ht)),
        total_ht=total_ht,
        total_tva=total_tva,
        total_ttc=total_ht + total_tva,
    )


def reste_a_payer(
    total_ttc: Decimal, montant_regle_ttc: Decimal, montant_avoirs_ttc: Decimal = Decimal(0)
) -> Decimal:
    """Reste à encaisser, avoirs émis déduits, borné à 0,00 € minimum."""
    reste = (total_ttc - montant_avoirs_ttc - montant_regle_ttc).quantize(
        _CENTIME, rounding=ROUND_HALF_UP
    )
    return max(Decimal("0.00"), reste)
