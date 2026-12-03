"""Schémas Pydantic du module m3_catalogue (US-24, US-25).

Requêtes en `extra="forbid"` : `prix_a_confirmer`, `entreprise_id` ou `id` envoyés par le
client sont refusés (422). Les listes d'unités et de types sont celles du MPD
(`ck_cat_unite`, `ck_cat_type`).
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from app.core.types_api import PrixHT, TexteNonVide

TypeLigne = Literal["MAIN_OEUVRE", "FOURNITURE", "FORFAIT"]
Unite = Literal["HEURE", "JOUR", "UNITE", "FORFAIT", "LOT", "M", "ML", "M2", "M3", "KG"]
Designation = Annotated[TexteNonVide, StringConstraints(max_length=255)]


class PrestationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    designation: Designation
    type_ligne: TypeLigne
    unite: Unite
    # RG_02 : absent ou null => « à renseigner » (prix_a_confirmer calculé par le serveur).
    prix_unitaire_ht: PrixHT | None = None


class PrestationUpdate(BaseModel):
    """Mise à jour partielle : seuls les champs fournis changent. `actif: false` désactive
    (US-24 : pas de suppression, le MPD retire DELETE à app_user)."""

    model_config = ConfigDict(extra="forbid")

    designation: Designation | None = None
    type_ligne: TypeLigne | None = None
    unite: Unite | None = None
    prix_unitaire_ht: PrixHT | None = None
    actif: bool | None = None

    @field_validator("designation", "type_ligne", "unite", "actif")
    @classmethod
    def _non_nul(cls, v: object) -> object:
        # Colonnes NOT NULL : omettre le champ pour ne pas le modifier.
        if v is None:
            raise ValueError("ce champ ne peut pas être null")
        return v


class PrestationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    designation: str
    type_ligne: str
    unite: str
    prix_unitaire_ht: Decimal | None
    # Lecture seule : vrai si et seulement si le prix est vide (RG_02, DEC-019).
    prix_a_confirmer: bool
    actif: bool
    created_at: datetime


class ErreurImport(BaseModel):
    numero_ligne: int  # ligne du tableur, en-tête = ligne 1
    motif_rejet: str


class ResultatImport(BaseModel):
    """Réponse de POST /catalogue/import-csv (doc 04, flux 7)."""

    nb_importees: int
    nb_mises_a_jour: int
    erreurs: list[ErreurImport]
