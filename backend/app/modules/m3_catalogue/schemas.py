"""Schémas Pydantic du module m3_catalogue (US-24, US-25, US-26, US-27).

Requêtes en `extra="forbid"` : `prix_a_confirmer`, `entreprise_id` ou `id` envoyés par le
client sont refusés (422). Les listes d'unités, de types et de métiers sont celles du MPD
(`ck_cat_unite`, `ck_cat_type`, `ck_cat_metier`).
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.types_api import PrixHT, TexteNonVide
from app.modules.m3_catalogue.metiers import Metier, MetierCatalogue

TypeLigne = Literal["MAIN_OEUVRE", "FOURNITURE", "FORFAIT"]
Unite = Literal["HEURE", "JOUR", "UNITE", "FORFAIT", "LOT", "M", "ML", "M2", "M3", "KG"]
Designation = Annotated[TexteNonVide, StringConstraints(max_length=255)]
AliasTerme = Annotated[TexteNonVide, StringConstraints(max_length=100)]

MAX_ALIAS_PAR_PRESTATION = 20


def _dedoublonner_alias(termes: list[str] | None) -> list[str] | None:
    """Supprime les doublons insensibles à la casse dans une même liste d'alias."""
    if termes is None:
        return None
    if len(termes) > MAX_ALIAS_PAR_PRESTATION:
        raise ValueError(f"Au plus {MAX_ALIAS_PAR_PRESTATION} alias par prestation")
    vus: set[str] = set()
    propres: list[str] = []
    for t in termes:
        cle = t.casefold()
        if cle not in vus:
            vus.add(cle)
            propres.append(t)
    return propres


class PrestationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    designation: Designation
    type_ligne: TypeLigne
    unite: Unite
    # RG_02 : absent ou null => « à renseigner » (prix_a_confirmer calculé par le serveur).
    prix_unitaire_ht: PrixHT | None = None
    metier: Metier | None = None
    alias: list[AliasTerme] = Field(default_factory=list)

    @field_validator("alias")
    @classmethod
    def _valider_alias(cls, v: list[str]) -> list[str]:
        resultat = _dedoublonner_alias(v)
        return resultat if resultat is not None else []


class PrestationUpdate(BaseModel):
    """Mise à jour partielle : seuls les champs fournis changent. `actif: false` désactive
    (US-24 : pas de suppression, le MPD retire DELETE à app_user)."""

    model_config = ConfigDict(extra="forbid")

    designation: Designation | None = None
    type_ligne: TypeLigne | None = None
    unite: Unite | None = None
    prix_unitaire_ht: PrixHT | None = None
    metier: Metier | None = None
    alias: list[AliasTerme] | None = None
    actif: bool | None = None

    @field_validator("designation", "type_ligne", "unite", "actif", "alias")
    @classmethod
    def _non_nul(cls, v: object) -> object:
        # Colonnes NOT NULL ou liste remplacée explicitement par [] : omettre pour ne pas modifier.
        if v is None:
            raise ValueError("ce champ ne peut pas être null")
        return v

    @field_validator("alias")
    @classmethod
    def _valider_alias(cls, v: list[str] | None) -> list[str] | None:
        return _dedoublonner_alias(v)


class PrestationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    designation: str
    type_ligne: str
    unite: str
    prix_unitaire_ht: Decimal | None
    # Lecture seule : vrai si et seulement si le prix est vide (RG_02, DEC-019).
    prix_a_confirmer: bool
    metier: Metier | None
    alias: list[str]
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


class CatalogueMetierResume(BaseModel):
    """Catalogue de départ disponible par métier (US-26)."""

    code: MetierCatalogue
    libelle: str
    description: str
    nb_prestations: int
    exemples: list[str]


class ResultatCatalogueMetier(BaseModel):
    """Résultat du chargement d'un catalogue de départ par métier (US-26)."""

    metier: MetierCatalogue
    libelle: str
    nb_ajoutees: int
    nb_deja_presentes: int


class CompteursCatalogue(BaseModel):
    """Comptages exacts du catalogue actif sans plafond à 200 (E16)."""

    total_actives: int
    par_metier: dict[str, int]


ConfianceImportPdf = Literal["HAUTE", "A_VERIFIER"]


class PrestationPdfProposee(BaseModel):
    """Ligne détectée dans un PDF de tarifs, à valider explicitement par l'artisan (US-28)."""

    designation: str
    type_ligne: TypeLigne
    unite: Unite
    prix_unitaire_ht: Decimal | None
    metier: Metier | None = None
    confiance: ConfianceImportPdf
    ligne_source: str | None = None


class ApercuImportPdf(BaseModel):
    """Réponse de POST /catalogue/import-pdf/analyser (aucune écriture en base, RG_01)."""

    nb_pages: int
    lignes: list[PrestationPdfProposee]
    avertissements: list[str]


class ValidationImportPdf(BaseModel):
    """Liste des prestations vérifiées et confirmées par l'artisan (US-28, RG_01)."""

    model_config = ConfigDict(extra="forbid")

    prestations: list[PrestationCreate] = Field(min_length=1, max_length=500)
