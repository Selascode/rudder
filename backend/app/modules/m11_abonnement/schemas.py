"""Schémas Pydantic de m11_abonnement (US-49 V2 Stripe Billing)."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

StatutAbonnement = Literal["ESSAI", "ACTIF", "IMPAYE", "SUSPENDU", "ANNULE"]
MoyenPaiement = Literal["CARD", "SEPA_DEBIT"]
ActionSimulation = Literal[
    "DEMARRER_ESSAI", "ACTIVER_CB", "ACTIVER_SEPA", "SIMULER_IMPAYE", "ANNULER"
]


class FactureAbonnementOut(BaseModel):
    id: UUID
    numero: str | None = None
    montant_ht: Decimal
    montant_ttc: Decimal
    statut: str
    pdf_url: str | None = None
    emise_le: datetime


class AbonnementDetailOut(BaseModel):
    statut: StatutAbonnement
    mode: Literal["simulateur", "stripe"]
    plan_code: str
    prix_ht_mensuel: Decimal
    prix_ttc_mensuel: Decimal
    moyen_paiement: MoyenPaiement | None = None
    essai_fin_le: datetime | None = None
    jours_essai_restants: int | None = None
    periode_courante_fin_le: datetime | None = None
    annulation_fin_periode: bool = False
    stripe_configure: bool
    factures: list[FactureAbonnementOut] = []


class CheckoutUrlOut(BaseModel):
    url: str
    session_id: str
    mode: str


class PortailUrlOut(BaseModel):
    url: str
    mode: str


class SimulerAbonnementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: ActionSimulation
