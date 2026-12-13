"""Schémas Pydantic de m10_facturation (US-39, US-41)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.core.types_api import PourcentageStrictPositifTexte, PrixHT, TexteNonVide
from app.modules.m3_catalogue.schemas import TypeLigne, Unite
from app.modules.m5_devis.schemas import Quantite, RemiseIn, RemiseOut, TauxTva, TotalTvaOut

TypeFacture = Literal["ACOMPTE", "INTERMEDIAIRE", "SOLDE", "FINALE", "AVOIR"]
StatutFacture = Literal[
    "BROUILLON",
    "EMISE",
    "ENVOYEE",
    "PAYEE_PARTIELLEMENT",
    "PAYEE",
    "EN_RETARD",
    "ANNULEE",
]
PdpStatut = Literal["NON_TRANSMISE", "DEPOSEE", "ACCEPTEE_PDP", "REJETEE_PDP", "ENCAISSEE"]
ModeReglement = Literal["VIREMENT", "CHEQUE", "CB", "ESPECES", "PRELEVEMENT"]

Designation = Annotated[TexteNonVide, StringConstraints(max_length=255)]
Texte255 = Annotated[TexteNonVide, StringConstraints(max_length=255)]
TexteCondition = Annotated[TexteNonVide, StringConstraints(max_length=1000)]


class LigneFactureCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    designation: Designation
    type_ligne: TypeLigne = "FORFAIT"
    unite: Unite = "UNITE"
    quantite: Quantite = Decimal(1)
    prix_unitaire_ht: PrixHT
    taux_tva: TauxTva | None = None
    remise: RemiseIn | None = None


class LigneFactureUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    designation: Designation | None = None
    type_ligne: TypeLigne | None = None
    unite: Unite | None = None
    quantite: Quantite | None = None
    prix_unitaire_ht: PrixHT | None = None
    taux_tva: TauxTva | None = None
    remise: RemiseIn | None = None


class LigneFactureOut(BaseModel):
    id: UUID
    ordre: int
    designation: str
    type_ligne: str
    unite: str
    quantite: Decimal
    prix_unitaire_ht: Decimal
    taux_tva: Decimal
    remise: RemiseOut | None = None
    total_ligne_ht: Decimal
    facture_deduite_id: UUID | None = None  # déduction d'une facture déjà émise (DEC-070)


class FactureCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: UUID | None = None
    chantier_id: UUID | None = None
    type_facture: Literal["ACOMPTE", "INTERMEDIAIRE", "SOLDE", "FINALE"] = "FINALE"
    objet: Texte255 | None = None
    date_echeance: date | None = None
    conditions_paiement: TexteCondition | None = None
    penalites_retard: TexteCondition | None = None
    mention_escompte: TexteCondition | None = None
    lignes: Annotated[list[LigneFactureCreate], Field(max_length=200)] = []


class FactureDepuisDevisCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type_facture: Literal["ACOMPTE", "INTERMEDIAIRE", "SOLDE", "FINALE"] = "FINALE"
    pourcentage_acompte: PourcentageStrictPositifTexte | None = None
    objet: Texte255 | None = None
    date_echeance: date | None = None


class FactureUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: UUID | None = None
    chantier_id: UUID | None = None
    objet: Texte255 | None = None
    date_echeance: date | None = None
    conditions_paiement: TexteCondition | None = None
    penalites_retard: TexteCondition | None = None
    mention_escompte: TexteCondition | None = None


class ReglementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    montant_ttc: PrixHT
    date_reglement: date | None = None
    mode_reglement: ModeReglement = "VIREMENT"
    reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = (
        None
    )


class ReglementOut(BaseModel):
    id: UUID
    montant_ttc: Decimal
    date_reglement: date
    mode_reglement: ModeReglement
    reference: str | None = None
    created_at: datetime


class FactureEnvoyerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destinataire: Annotated[EmailStr, StringConstraints(max_length=255)] | None = None
    objet: Annotated[TexteNonVide, StringConstraints(max_length=200)] | None = None
    message: Annotated[TexteNonVide, StringConstraints(max_length=5000)] | None = None


class FactureResume(BaseModel):
    id: UUID
    devis_id: UUID | None = None
    facture_origine_id: UUID | None = None
    type_facture: TypeFacture
    numero: str | None = None
    statut: StatutFacture
    objet: str | None = None
    client_id: UUID | None = None
    client_nom: str | None = None
    date_emission: date | None = None
    date_echeance: date | None = None
    total_ht: Decimal
    total_tva: Decimal
    total_ttc: Decimal
    montant_regle_ttc: Decimal
    montant_avoirs_ttc: Decimal  # avoirs émis sur cette facture
    reste_a_payer_ttc: Decimal
    pdp_statut: PdpStatut
    pdp_reference: str | None = None
    created_at: datetime


class FactureDetail(FactureResume):
    chantier_id: UUID | None = None
    chantier_libelle: str | None = None
    conditions_paiement: str | None = None
    penalites_retard: str | None = None
    mention_escompte: str | None = None
    pourcentage_acompte: Decimal | None = None
    remise_globale: RemiseOut | None = None  # reprise du devis
    remise_globale_ht: Decimal
    pdp_transmise_le: datetime | None = None
    pdp_erreur: str | None = None
    emise_le: datetime | None = None
    envoyee_le: datetime | None = None
    payee_le: datetime | None = None
    lignes: list[LigneFactureOut]
    totaux_tva: list[TotalTvaOut]
    reglements: list[ReglementOut]
    blocages_emission: list[str]
    snapshot_legal: dict[str, Any] | None = None


class CompteursFactures(BaseModel):
    ca_facture_ttc: Decimal
    ca_encaisse_ttc: Decimal
    reste_a_encaisser_ttc: Decimal
    nb_emises: int
    nb_en_retard: int
