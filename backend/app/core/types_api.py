"""Types Pydantic partagés par les modules (validation d'entrée de l'API)."""

import re
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, Field, StringConstraints

# Texte obligatoire : espaces de bord retirés, au moins un caractère.
TexteNonVide = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

_MOTIF_PRIX = re.compile(r"[0-9]{1,8}(\.[0-9]{1,2})?")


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


# numeric(10,2) du MPD : 8 chiffres avant la virgule, 2 après.
PrixHT = Annotated[
    Decimal,
    BeforeValidator(_prix_en_texte),
    Field(ge=0, max_digits=10, decimal_places=2, examples=["45.50"]),
]
