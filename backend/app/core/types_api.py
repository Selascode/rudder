"""Types Pydantic partagés par les modules (validation d'entrée de l'API)."""

import re
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, Field, StringConstraints, WithJsonSchema

# Texte obligatoire : espaces de bord retirés, au moins un caractère.
TexteNonVide = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

_MOTIF_PRIX = re.compile(r"[0-9]{1,8}(\.[0-9]{1,2})?")
_MOTIF_MONTANT_LARGE = re.compile(r"[0-9]{1,12}(\.[0-9]{1,2})?")
_MOTIF_POURCENTAGE = re.compile(r"[0-9]{1,3}(\.[0-9]{1,2})?")


def _prix_en_texte(valeur: object) -> object:
    """RG_03 : un montant arrive en chaîne (« 45.50 »), jamais en nombre JSON.

    Un nombre à virgule flottante perd de la précision avant même d'atteindre le serveur :
    il est refusé (422). Seuls les chiffres et le point décimal sont admis (pas de signe,
    pas d'exposant, au plus 2 décimales) : un prix négatif est donc refusé ici.
    """
    if isinstance(valeur, Decimal):
        return valeur
    if isinstance(valeur, str) and _MOTIF_PRIX.fullmatch(valeur):
        return valeur
    raise ValueError("Montant attendu en texte, ex. « 45.50 » (2 décimales au plus, positif)")


def _decimal_texte(motif: re.Pattern[str], exemple: str) -> BeforeValidator:
    def _valider(valeur: object) -> object:
        if isinstance(valeur, Decimal):
            return valeur
        if isinstance(valeur, str) and motif.fullmatch(valeur):
            return valeur
        raise ValueError(
            f"Montant ou taux attendu en texte, ex. « {exemple} » (2 décimales au plus)"
        )

    return BeforeValidator(_valider)


# numeric(10,2) du MPD : 8 chiffres avant la virgule, 2 après.
PrixHT = Annotated[
    Decimal,
    BeforeValidator(_prix_en_texte),
    Field(ge=0, max_digits=10, decimal_places=2, examples=["45.50"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,8}(\.[0-9]{1,2})?$", "example": "45.50"},
        mode="validation",
    ),
]

# numeric(14,2) (ex. capital social) : 12 chiffres avant la virgule, 2 après.
MontantTexte = Annotated[
    Decimal,
    _decimal_texte(_MOTIF_MONTANT_LARGE, "10000.00"),
    Field(ge=0, max_digits=14, decimal_places=2, examples=["10000.00"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,12}(\.[0-9]{1,2})?$", "example": "10000.00"},
        mode="validation",
    ),
]

# numeric(5,2) entre 0 et 100 (TVA ou pourcentage d'acompte).
PourcentageTexte = Annotated[
    Decimal,
    _decimal_texte(_MOTIF_POURCENTAGE, "20.00"),
    Field(ge=0, le=100, max_digits=5, decimal_places=2, examples=["20.00"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,3}(\.[0-9]{1,2})?$", "example": "20.00"},
        mode="validation",
    ),
]

# numeric(5,2) strictement positif entre > 0 et 100 (acompte de facture).
PourcentageStrictPositifTexte = Annotated[
    Decimal,
    _decimal_texte(_MOTIF_POURCENTAGE, "30.00"),
    Field(gt=0, le=100, max_digits=5, decimal_places=2, examples=["30.00"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,3}(\.[0-9]{1,2})?$", "example": "30.00"},
        mode="validation",
    ),
]
