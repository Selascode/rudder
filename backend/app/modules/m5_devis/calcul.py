"""Moteur de calcul des devis : totaux HT, TVA et TTC (RG_03, US-31, DEC-030).

Fonctions pures, en `decimal.Decimal` uniquement, arrondi `ROUND_HALF_UP` au centime.
Aucun flottant, aucun calcul confié au LLM ni au frontend.

Règles :
* ligne : brut = arrondi(quantité × prix) ; remise de ligne arrondie ; total = brut − remise.
  Une ligne « À renseigner » (prix absent, RG_02) vaut 0 et sa remise est ignorée ;
* remise globale : calculée sur la somme des lignes, puis répartie entre les taux de TVA
  au prorata de leur base HT ; le reste d'arrondi va au taux dont la base est la plus
  élevée (puis au suivant si cette base ne suffit pas), pour tomber juste au centime ;
* TVA : calculée une fois par taux, sur la base HT nette de ce taux (pas ligne par ligne) ;
* TTC = HT + TVA (contrainte `ck_devis_totaux` du MPD).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

CENTIME = Decimal("0.01")
_CENT = Decimal(100)
_ZERO = Decimal("0.00")
# numeric(12,2) du MPD (total_ligne_ht, total_ht, total_ttc, base_ht) : 10 chiffres avant « , ».
MONTANT_MAX = Decimal("9999999999.99")

TypeRemise = Literal["POURCENTAGE", "MONTANT"]


class CalculImpossible(ValueError):
    """Données qui ne donnent pas un devis calculable (remise trop forte, montant hors limite)."""


def arrondir(montant: Decimal) -> Decimal:
    return montant.quantize(CENTIME, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class Remise:
    type: TypeRemise
    valeur: Decimal  # pourcentage (0 à 100) ou montant HT en euros


@dataclass(frozen=True, slots=True)
class LigneACalculer:
    quantite: Decimal
    prix_unitaire_ht: Decimal | None  # None : « À renseigner » (RG_02)
    taux_tva: Decimal
    remise: Remise | None = None


@dataclass(frozen=True, slots=True)
class TotalTva:
    taux_tva: Decimal
    base_ht: Decimal  # base nette, après la part de remise globale
    montant_tva: Decimal


@dataclass(frozen=True, slots=True)
class Totaux:
    totaux_lignes: tuple[Decimal, ...]  # dans l'ordre des lignes reçues
    sous_total_ht: Decimal  # somme des lignes, avant remise globale
    remise_globale_ht: Decimal
    tva: tuple[TotalTva, ...]  # par taux croissant
    total_ht: Decimal
    total_tva: Decimal
    total_ttc: Decimal


def montant_remise(base: Decimal, remise: Remise | None, quoi: str) -> Decimal:
    """Montant HT de la remise appliquée à `base` ; jamais supérieur à `base`."""
    if remise is None:
        return _ZERO
    if remise.type == "POURCENTAGE":
        montant = arrondir(base * remise.valeur / _CENT)
    else:
        montant = arrondir(remise.valeur)
    if montant > base:
        raise CalculImpossible(
            f"La remise {quoi} ({_euros(montant)}) dépasse le montant HT ({_euros(base)})"
        )
    return montant


def total_ligne(ligne: LigneACalculer) -> Decimal:
    if ligne.prix_unitaire_ht is None:
        return _ZERO
    brut = _borne(arrondir(ligne.quantite * ligne.prix_unitaire_ht))
    return brut - montant_remise(brut, ligne.remise, "de la ligne")


def _repartir(remise: Decimal, bases: dict[Decimal, Decimal]) -> dict[Decimal, Decimal]:
    """Part de la remise globale par taux : prorata arrondi, reste sur la plus grosse base."""
    total = sum(bases.values(), _ZERO)
    if remise == 0 or total == 0:
        return dict.fromkeys(bases, _ZERO)
    parts = {taux: arrondir(remise * base / total) for taux, base in bases.items()}
    reste = remise - sum(parts.values(), _ZERO)
    # Plus grosse base d'abord (à égalité : taux le plus élevé). Un reste négatif rend des
    # centimes ; un reste positif n'est jamais pris au-delà de la base nette disponible.
    for taux in sorted(bases, key=lambda t: (bases[t], t), reverse=True):
        if reste == 0:
            break
        ajout = reste if reste < 0 else min(reste, bases[taux] - parts[taux])
        ajout = max(ajout, -parts[taux])
        parts[taux] += ajout
        reste -= ajout
    return parts


def calculer(lignes: Sequence[LigneACalculer], remise_globale: Remise | None) -> Totaux:
    totaux_lignes = tuple(total_ligne(ligne) for ligne in lignes)

    bases: dict[Decimal, Decimal] = {}
    for ligne, montant in zip(lignes, totaux_lignes, strict=True):
        taux = ligne.taux_tva.quantize(CENTIME)
        bases[taux] = bases.get(taux, _ZERO) + montant
    sous_total = _borne(sum(totaux_lignes, _ZERO))

    remise = montant_remise(sous_total, remise_globale, "globale")
    parts = _repartir(remise, bases)

    tva: list[TotalTva] = []
    for taux in sorted(bases):
        base = bases[taux] - parts[taux]
        tva.append(TotalTva(taux, base, arrondir(base * taux / _CENT)))

    total_ht = sum((t.base_ht for t in tva), _ZERO)
    total_tva = sum((t.montant_tva for t in tva), _ZERO)
    return Totaux(
        totaux_lignes=totaux_lignes,
        sous_total_ht=sous_total,
        remise_globale_ht=remise,
        tva=tuple(tva),
        total_ht=total_ht,
        total_tva=total_tva,
        total_ttc=_borne(total_ht + total_tva),
    )


def _borne(montant: Decimal) -> Decimal:
    if montant > MONTANT_MAX:
        raise CalculImpossible(f"Montant trop élevé (au plus {_euros(MONTANT_MAX)} HT)")
    return montant


def _euros(montant: Decimal) -> str:
    return f"{montant:.2f} €".replace(".", ",")
