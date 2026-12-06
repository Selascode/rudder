"""Types Pydantic partagés par les modules (validation d'entrée de l'API, RG_03).

Tous les montants et taux arrivent en texte JSON (jamais en float/number), et l'annoncent
explicitement en `type: string` dans le schéma OpenAPI (`WithJsonSchema`) pour que le client
TypeScript généré l'impose à la compilation.
"""

import re
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, Field, StringConstraints, WithJsonSchema

# Texte obligatoire : espaces de bord retirés, au moins un caractère.
TexteNonVide = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

_MOTIF_PRIX = re.compile(r"[0-9]{1,8}(\.[0-9]{1,2})?")
_MOTIF_CAPITAL = re.compile(r"[0-9]{1,12}(\.[0-9]{1,2})?")
_MOTIF_TAUX = re.compile(r"[0-9]{1,3}(\.[0-9]{1,2})?")


def _decimal_texte(motif: re.Pattern[str], message: str) -> BeforeValidator:
    def valider(valeur: object) -> object:
        if isinstance(valeur, Decimal):
            return valeur
        if isinstance(valeur, str) and motif.fullmatch(valeur):
            return valeur
        raise ValueError(message)

    return BeforeValidator(valider)


# numeric(10,2) du MPD : 8 chiffres avant la virgule, 2 après.
PrixHT = Annotated[
    Decimal,
    _decimal_texte(
        _MOTIF_PRIX,
        "Montant attendu en texte, ex. « 45.50 » (2 décimales au plus, positif)",
    ),
    Field(ge=0, max_digits=10, decimal_places=2, examples=["45.50"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,8}(\.[0-9]{1,2})?$", "examples": ["45.50"]},
        mode="validation",
    ),
]

# numeric(14,2) du MPD : capital social de l'entreprise.
CapitalSocial = Annotated[
    Decimal,
    _decimal_texte(
        _MOTIF_CAPITAL,
        "Capital attendu en texte, ex. « 10000.00 » (2 décimales au plus, positif)",
    ),
    Field(ge=0, max_digits=14, decimal_places=2, examples=["10000.00"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,12}(\.[0-9]{1,2})?$", "examples": ["10000.00"]},
        mode="validation",
    ),
]

# numeric(5,2) du MPD : taux de TVA entre 0 et 100 %.
TauxTVATexte = Annotated[
    Decimal,
    _decimal_texte(
        _MOTIF_TAUX,
        "Taux de TVA attendu en texte, ex. « 20.00 » ou « 5.5 » (entre 0 et 100)",
    ),
    Field(ge=0, le=100, max_digits=5, decimal_places=2, examples=["20.00"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,3}(\.[0-9]{1,2})?$", "examples": ["20.00"]},
        mode="validation",
    ),
]
