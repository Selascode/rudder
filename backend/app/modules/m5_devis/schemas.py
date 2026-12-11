"""Schémas Pydantic du module m5_devis (US-13 à US-20, US-30, US-31, US-33).

Requêtes en `extra="forbid"` : totaux, statut, numéro ou `entreprise_id` envoyés par le
client sont refusés (422). Montants, quantités et taux arrivent en texte (« 45.50 »),
jamais en nombre JSON (RG_03). Listes d'unités et de types : celles du MPD (`ck_ligne_*`).
"""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    WithJsonSchema,
    field_validator,
    model_validator,
)

from app.core.types_api import PrixHT, TexteNonVide
from app.modules.m3_catalogue.schemas import Designation, TypeLigne, Unite
from app.modules.m5_devis.calcul import TypeRemise

Statut = Literal["BROUILLON", "A_VALIDER", "VALIDE", "ENVOYE", "ACCEPTE", "REFUSE"]
Texte255 = Annotated[TexteNonVide, StringConstraints(max_length=255)]
# Conditions propres à un devis (DEC-045) : imprimées telles quelles dans le PDF.
CONDITION_MAX_CARACTERES = 1000
TexteCondition = Annotated[TexteNonVide, StringConstraints(max_length=CONDITION_MAX_CARACTERES)]

_MOTIF_DECIMAL = re.compile(r"[0-9]{1,8}(\.[0-9]{1,2})?")


def _decimal_en_texte(valeur: object) -> object:
    """Comme les prix (types_api) : texte « 1.5 », 2 décimales au plus, jamais un flottant."""
    if isinstance(valeur, Decimal):
        return valeur
    if isinstance(valeur, str) and _MOTIF_DECIMAL.fullmatch(valeur):
        return valeur
    raise ValueError("Nombre attendu en texte, ex. « 1.5 » (2 décimales au plus, positif)")


# numeric(10,2), strictement positive (ck_ligne_qte).
Quantite = Annotated[
    Decimal,
    BeforeValidator(_decimal_en_texte),
    Field(gt=0, max_digits=10, decimal_places=2, examples=["1.5"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,8}(\.[0-9]{1,2})?$", "example": "1.5"},
        mode="validation",
    ),
]
# numeric(5,2) entre 0 et 100 (ck_ligne_tva) : « 20 », « 5.5 ».
TauxTva = Annotated[
    Decimal,
    BeforeValidator(_decimal_en_texte),
    Field(ge=0, le=100, max_digits=5, decimal_places=2, examples=["20"]),
    WithJsonSchema(
        {"type": "string", "pattern": r"^[0-9]{1,3}(\.[0-9]{1,2})?$", "example": "20"},
        mode="validation",
    ),
]


def _non_nul(v: object) -> object:
    # Colonnes NOT NULL : omettre le champ pour ne pas le modifier.
    if v is None:
        raise ValueError("ce champ ne peut pas être null")
    return v


# ---------------------------------------------------------------------------
# Remise (ligne ou globale)
# ---------------------------------------------------------------------------


class RemiseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: TypeRemise
    valeur: PrixHT  # pourcentage ou montant HT, ≥ 0, 2 décimales au plus

    @model_validator(mode="after")
    def _pourcentage_borne(self) -> Self:
        if self.type == "POURCENTAGE" and self.valeur > 100:
            raise ValueError("Une remise en pourcentage ne dépasse pas 100")
        return self


class RemiseOut(BaseModel):
    type: TypeRemise
    valeur: Decimal


# ---------------------------------------------------------------------------
# Lignes
# ---------------------------------------------------------------------------


class LigneCreate(BaseModel):
    """Ligne depuis le catalogue (`prestation_id` seul : désignation, type, unité et prix
    recopiés, US-24) ou saisie libre (désignation, type et unité obligatoires).

    Prix absent => « À renseigner » (RG_02) : il n'est jamais inventé. Taux absent => taux
    par défaut de l'entreprise (0 en franchise en base).
    """

    model_config = ConfigDict(extra="forbid")

    prestation_id: UUID | None = None
    designation: Designation | None = None
    type_ligne: TypeLigne | None = None
    unite: Unite | None = None
    prix_unitaire_ht: PrixHT | None = None
    quantite: Quantite = Decimal(1)
    taux_tva: TauxTva | None = None
    remise: RemiseIn | None = None

    @model_validator(mode="after")
    def _catalogue_ou_libre(self) -> Self:
        recopies = {"designation", "type_ligne", "unite", "prix_unitaire_ht"}
        if self.prestation_id is not None:
            if recopies & self.model_fields_set:
                raise ValueError(
                    "Ligne du catalogue : désignation, type, unité et prix viennent de la "
                    "prestation (modifiez la ligne ensuite si besoin)"
                )
        elif self.designation is None or self.type_ligne is None or self.unite is None:
            raise ValueError("Ligne libre : désignation, type et unité sont obligatoires")
        return self


class LigneUpdate(BaseModel):
    """Mise à jour partielle. `prix_unitaire_ht: null` repasse la ligne « À renseigner » ;
    `remise: null` retire la remise. `verifiee: true` : l'artisan a vérifié la ligne dans la
    révision guidée (E10 bis, DEC-051), le signalement de l'IA est retiré ; jamais remis."""

    model_config = ConfigDict(extra="forbid")

    designation: Designation | None = None
    type_ligne: TypeLigne | None = None
    unite: Unite | None = None
    quantite: Quantite | None = None
    prix_unitaire_ht: PrixHT | None = None
    taux_tva: TauxTva | None = None
    remise: RemiseIn | None = None
    verifiee: Literal[True] | None = None

    _champs_non_nuls = field_validator(
        "designation", "type_ligne", "unite", "quantite", "taux_tva", "verifiee"
    )(_non_nul)


class LigneOut(BaseModel):
    id: UUID
    ordre: int
    prestation_catalogue_id: UUID | None
    designation: str
    type_ligne: str
    unite: str
    quantite: Decimal
    prix_unitaire_ht: Decimal | None
    prix_a_renseigner: bool  # RG_02 : bloque la validation
    taux_tva: Decimal
    remise: RemiseOut | None
    faible_confiance_ia: bool
    total_ligne_ht: Decimal  # calculé par le serveur (RG_03)


class TotalTvaOut(BaseModel):
    taux_tva: Decimal
    base_ht: Decimal
    montant_tva: Decimal


# ---------------------------------------------------------------------------
# Devis
# ---------------------------------------------------------------------------


class DevisCreate(BaseModel):
    """Création manuelle (US-16) : brouillon, client et lignes facultatifs."""

    model_config = ConfigDict(extra="forbid")

    client_id: UUID | None = None
    chantier_id: UUID | None = None
    objet: Texte255 | None = None
    lignes: Annotated[list[LigneCreate], Field(max_length=200)] = []

    @model_validator(mode="after")
    def _chantier_avec_client(self) -> Self:
        if self.chantier_id is not None and self.client_id is None:
            raise ValueError("Un chantier ne se choisit qu'avec son client")
        return self


class DevisUpdate(BaseModel):
    """Mise à jour partielle d'un devis modifiable (BROUILLON ou A_VALIDER). `null` efface ;
    changer de client sans préciser de chantier retire le chantier."""

    model_config = ConfigDict(extra="forbid")

    client_id: UUID | None = None
    chantier_id: UUID | None = None
    objet: Texte255 | None = None
    duree_validite_jours: Annotated[int, Field(gt=0, le=365)] | None = None
    # Conditions propres au devis (DEC-045) : `null` reprend la valeur du profil à la validation.
    delai_intervention: TexteCondition | None = None
    conditions_paiement: TexteCondition | None = None
    penalites_retard: TexteCondition | None = None
    mention_dechets: TexteCondition | None = None
    acompte_pourcentage: TauxTva | None = None
    remise_globale: RemiseIn | None = None

    _champs_non_nuls = field_validator("duree_validite_jours")(_non_nul)


class DupliquerIn(BaseModel):
    """Duplication dans un nouveau dossier (US-19), pour un autre client si besoin."""

    model_config = ConfigDict(extra="forbid")

    client_id: UUID | None = None
    chantier_id: UUID | None = None

    @model_validator(mode="after")
    def _chantier_avec_client(self) -> Self:
        if self.chantier_id is not None and self.client_id is None:
            raise ValueError("Un chantier ne se choisit qu'avec son client")
        return self


class RefusIn(BaseModel):
    """Motif facultatif indiqué lors du refus d'un devis (US-32, E15 bis)."""

    model_config = ConfigDict(extra="forbid")

    motif: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class AvenantCreate(BaseModel):
    """Création d'un avenant lié à un devis principal (US-22)."""

    model_config = ConfigDict(extra="forbid")

    objet: Texte255 | None = None


class DevisRelancesUpdate(BaseModel):
    """Configuration des relances propres à un devis (US-37, E14 bis)."""

    model_config = ConfigDict(extra="forbid")

    relances_actives: bool | None = None
    relances_delais_jours: (
        Annotated[list[Annotated[int, Field(ge=1, le=180)]], Field(min_length=1, max_length=10)]
        | None
    ) = None

    @field_validator("relances_actives")
    @classmethod
    def _actives_non_nul(cls, v: bool | None) -> bool:
        if v is None:
            raise ValueError("relances_actives ne peut pas être null")
        return v


class DevisResume(BaseModel):
    """Ligne de la liste des devis (D06)."""

    id: UUID
    dossier_id: UUID
    # Numéro du document validé (« D-2026-007-V2 ») ; None tant que la version n'est pas validée.
    numero: str | None
    # Numéro du dossier, attribué à la première validation (RG_04) ; None avant.
    numero_dossier: str | None
    numero_version: int
    type_devis: Literal["STANDARD", "AVENANT"] = "STANDARD"
    devis_principal_id: UUID | None = None
    statut: Statut
    mode_creation: str
    objet: str | None
    client_id: UUID | None
    client_nom: str | None
    total_ht: Decimal
    total_ttc: Decimal
    created_at: datetime
    valide_le: datetime | None
    envoye_le: datetime | None
    reponse_client_le: datetime | None
    archive_le: datetime | None


class DevisSansPrix(BaseModel):
    """Devis désigné par le bandeau « prix à renseigner » de l'accueil (E07)."""

    id: UUID
    client_nom: str | None
    objet: str | None
    sans_prix: int


class CompteursDevis(BaseModel):
    """Chiffres de l'accueil (E07) et statistiques E21, comptés sans plafond.

    Dernière version non archivée de chaque dossier :
    - `a_valider`, `prix_a_renseigner`, `devis_prix_a_renseigner` : devis en préparation
      (BROUILLON ou A_VALIDER).
    - `chiffre_du_mois_ttc` et `devis_du_mois` : montant TTC (RG_03, Decimal) et nombre des
      devis émis dans le mois calendaire courant (Europe/Paris), statuts VALIDE, ENVOYE, ACCEPTE.
    - `dossiers_en_cours` : dossiers actifs en BROUILLON, A_VALIDER, VALIDE ou ENVOYE.
    - `devis_acceptes`, `devis_refuses`, `taux_acceptation` : statistiques d'activité (E21).
    """

    a_valider: int
    prix_a_renseigner: int
    devis_prix_a_renseigner: int
    dernier_sans_prix: DevisSansPrix | None
    chiffre_du_mois_ttc: Decimal
    devis_du_mois: int
    dossiers_en_cours: int
    devis_acceptes: int
    devis_refuses: int
    taux_acceptation: Decimal | None


class VersionOut(BaseModel):
    id: UUID
    numero_version: int
    statut: Statut
    archive_le: datetime | None


class NoteOut(BaseModel):
    """Note interne (remarques de la dictée, DEC-050) : jamais imprimée sur le devis."""

    id: UUID
    texte: str
    created_at: datetime


class SuggestionOubliOut(BaseModel):
    """Suggestion de ligne souvent oubliée (US-21, RG_02 : prix du catalogue ou null)."""

    designation: str
    type_ligne: TypeLigne
    unite: Unite
    raison: str
    prestation_id: UUID | None = None
    prix_unitaire_ht: Decimal | None = None


class DevisDetail(DevisResume):
    # Dictée d'origine (m2, GET /demandes/{id}) : client et adresse cités (DEC-049). None :
    # devis manuel, ou version suivante d'un devis dicté.
    demande_source_id: UUID | None
    chantier_id: UUID | None
    chantier_libelle: str | None
    date_emission: date | None
    duree_validite_jours: int
    date_validite: date | None
    delai_intervention: str | None
    conditions_paiement: str | None
    penalites_retard: str | None
    mention_dechets: str | None
    motif_refus: str | None = None
    acompte_pourcentage: Decimal | None = None
    montant_acompte_ttc: Decimal | None = None
    remise_globale: RemiseOut | None
    sous_total_ht: Decimal  # somme des lignes, avant remise globale
    remise_globale_ht: Decimal  # montant HT de la remise globale
    total_tva: Decimal
    lignes: list[LigneOut]
    totaux_tva: list[TotalTvaOut]
    versions: list[
        VersionOut
    ]  # toutes les versions du dossier, de la plus ancienne à la plus récente
    # Raisons qui empêchent la validation (vide : validable). Toujours vide après validation.
    blocages_validation: list[str]
    notes: list[NoteOut]
    numero_devis_principal: str | None = None
    avenants: list[DevisResume] = []
    relances_actives: bool = True
    relances_delais_jours: list[int] | None = None
    snapshot_legal: dict[str, Any] | None  # figé à la validation (mentions RG_07)
