"""Schémas Pydantic du module m9_planning (E07, E22)."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.core.types_api import TexteNonVide

StatutIntervention = Literal["PLANIFIEE", "EN_COURS", "TERMINEE", "ANNULEE"]
TitreIntervention = Annotated[TexteNonVide, StringConstraints(max_length=200)]
NotesIntervention = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class InterventionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titre: TitreIntervention
    date_debut: datetime
    date_fin: datetime
    client_id: UUID | None = None
    chantier_id: UUID | None = None
    devis_id: UUID | None = None
    statut: StatutIntervention = "PLANIFIEE"
    notes: NotesIntervention | None = None

    @model_validator(mode="after")
    def _dates_coherentes(self) -> Self:
        if self.date_fin <= self.date_debut:
            raise ValueError("La date de fin doit être postérieure à la date de début.")
        return self


class InterventionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titre: TitreIntervention | None = None
    date_debut: datetime | None = None
    date_fin: datetime | None = None
    client_id: UUID | None = None
    chantier_id: UUID | None = None
    devis_id: UUID | None = None
    statut: StatutIntervention | None = None
    notes: NotesIntervention | None = None

    @model_validator(mode="after")
    def _dates_coherentes(self) -> Self:
        if (
            self.date_debut is not None
            and self.date_fin is not None
            and self.date_fin <= self.date_debut
        ):
            raise ValueError("La date de fin doit être postérieure à la date de début.")
        return self


class InterventionOut(BaseModel):
    id: UUID
    titre: str
    date_debut: datetime
    date_fin: datetime
    statut: StatutIntervention
    notes: str | None
    client_id: UUID | None
    client_nom: str | None
    chantier_id: UUID | None
    chantier_libelle: str | None
    chantier_adresse: str | None
    devis_id: UUID | None
    created_at: datetime
    updated_at: datetime


class CompteurPlanning(BaseModel):
    """Nombre d'interventions actives (non annulées) prévues aujourd'hui en Europe/Paris."""

    aujourd_hui: int
