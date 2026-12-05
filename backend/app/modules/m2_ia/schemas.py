"""Schémas Pydantic du module m2_ia (US-08 à US-10).

Deux familles :
* l'API (`DemandeOut`, `DemandeDetail`) : suivi des demandes par la PWA (US-09) ;
* la réponse du fournisseur d'IA (`Extraction`), validée avant tout usage. Elle n'a AUCUN
  champ prix : un prix renvoyé par le modèle est ignoré, jamais recopié (RG_02).
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from app.core.types_api import TexteNonVide
from app.modules.m3_catalogue.schemas import Designation, TypeLigne, Unite

TypeSource = Literal["VOCAL", "ECRIT"]
StatutDemande = Literal["ATTENTE_ENVOI", "ENVOYE", "TRANSCRIPTION", "EXTRACTION", "PRET", "ERREUR"]

# Saisie écrite (US-08.1) : de quoi dicter un devis, pas un roman.
TEXTE_MAX_CARACTERES = 2000  # compteur « / 2 000 » de E09
TexteSaisi = Annotated[TexteNonVide, StringConstraints(max_length=TEXTE_MAX_CARACTERES)]


class DemandeOut(BaseModel):
    """Suivi d'une demande (US-09). `devis_id` : brouillon créé, une fois PRET."""

    id: UUID
    idempotency_key: UUID
    type_source: TypeSource
    statut: StatutDemande
    nb_tentatives: int
    erreur_message: str | None
    created_at: datetime
    updated_at: datetime
    devis_id: UUID | None


class DemandeDetail(DemandeOut):
    """Avec le texte source : transcription (vocal, effacée par la purge US-45) ou saisie,
    et ce que l'IA y a relevé (client, type, adresse du chantier : DEC-049), effacé avec."""

    texte: str | None
    duree_secondes: int | None
    audio_disponible: bool
    client_cite: str | None
    type_client_cite: Literal["PARTICULIER", "PRO"] | None
    adresse_citee: str | None


# ---------------------------------------------------------------------------
# Réponse du fournisseur d'IA (extraction structurée)
# ---------------------------------------------------------------------------

_MOTIF_QUANTITE = re.compile(r"[0-9]{1,8}(\.[0-9]{1,2})?")


def _quantite_en_texte(valeur: object) -> object:
    """Quantité en texte (« 2.5 ») ou entier JSON ; jamais un flottant (RG_03)."""
    if isinstance(valeur, bool):
        raise ValueError("Quantité invalide")
    if isinstance(valeur, int):
        return Decimal(valeur)
    if isinstance(valeur, str) and _MOTIF_QUANTITE.fullmatch(valeur.strip()):
        return valeur.strip()
    raise ValueError("Quantité attendue en texte, ex. « 2.5 » (2 décimales au plus)")


QuantiteExtraite = Annotated[
    Decimal,
    BeforeValidator(_quantite_en_texte),
    Field(gt=0, max_digits=10, decimal_places=2),
]


class LigneExtraite(BaseModel):
    """Une ligne comprise par l'IA. `reference_catalogue` : désignation ou alias du
    catalogue que l'IA croit reconnaître ; le rapprochement est refait par le code (m3).

    `extra="ignore"` : tout champ en trop (dont un prix) est écarté sans être lu (RG_02).
    """

    model_config = ConfigDict(extra="ignore")

    designation: Designation
    reference_catalogue: Annotated[str, StringConstraints(max_length=255)] | None = None
    quantite: QuantiteExtraite = Decimal(1)
    unite: Unite | None = None
    type_ligne: TypeLigne | None = None
    faible_confiance: bool = False


def _cite_ou_rien(longueur_max: int) -> BeforeValidator:
    """Élément cité par l'artisan (client, adresse) : vide, trop long ou d'un autre type =>
    ignoré (None). Un détail mal compris ne fait jamais échouer toute la dictée."""

    def valider(valeur: object) -> str | None:
        if not isinstance(valeur, str):
            return None
        texte = " ".join(valeur.split())
        return texte if 0 < len(texte) <= longueur_max else None

    return BeforeValidator(valider)


def _type_client_ou_rien(valeur: object) -> str | None:
    return valeur if valeur in ("PARTICULIER", "PRO") else None


TypeClientCite = Literal["PARTICULIER", "PRO"]
ClientCite = Annotated[str | None, _cite_ou_rien(255)]
AdresseCitee = Annotated[str | None, _cite_ou_rien(500)]
Remarques = Annotated[str | None, _cite_ou_rien(1000)]


class Extraction(BaseModel):
    """`client`, `type_client`, `adresse_chantier` : tels que cités dans la dictée (DEC-049).
    Jamais créés ni rattachés par l'IA : le code rattache un client existant seulement si
    son nom est exactement celui-là (m4), sinon l'artisan choisit (US-15)."""

    model_config = ConfigDict(extra="ignore")

    objet: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    client: ClientCite = None
    type_client: Annotated[TypeClientCite | None, BeforeValidator(_type_client_ou_rien)] = None
    adresse_chantier: AdresseCitee = None
    # Accès, contraintes, délais… : note interne du devis, jamais imprimée (DEC-050).
    remarques: Remarques = None
    lignes: Annotated[list[LigneExtraite], Field(max_length=200)]
