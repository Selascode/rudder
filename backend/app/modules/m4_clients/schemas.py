"""Schémas Pydantic du module m4_clients (fiches clients et chantiers, version minimale).

Requêtes en `extra="forbid"`. Champ facultatif : texte non vide ou `null` (convention m1 ;
`null` efface la valeur en PATCH). Types et formats repris du MPD (`ck_client_type`,
`ck_client_siret`, `ck_chantier_champs`).
"""

import re
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.types_api import TexteNonVide

TypeClient = Literal["PARTICULIER", "PRO"]
Texte255 = Annotated[TexteNonVide, StringConstraints(max_length=255)]
Telephone = Annotated[TexteNonVide, StringConstraints(max_length=30)]
Email = Annotated[EmailStr, StringConstraints(max_length=255)]

_MOTIF_SIRET = re.compile(r"[0-9]{14}")


def _siret(valeur: object) -> object:
    """14 chiffres ; les espaces de saisie (« 123 456 789 00012 ») sont retirés."""
    if isinstance(valeur, str):
        compact = re.sub(r"\s", "", valeur)
        if _MOTIF_SIRET.fullmatch(compact):
            return compact
    raise ValueError("SIRET attendu : 14 chiffres")


Siret = Annotated[str, BeforeValidator(_siret)]

_SIRET_PRO = "Le SIRET n'est accepté que pour un client professionnel (PRO)"


def _non_nul(v: object) -> object:
    # Colonnes NOT NULL : omettre le champ pour ne pas le modifier.
    if v is None:
        raise ValueError("ce champ ne peut pas être null")
    return v


# ---------------------------------------------------------------------------
# Chantier
# ---------------------------------------------------------------------------


class ChantierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    libelle: Texte255
    adresse_chantier: TexteNonVide
    notes_acces: TexteNonVide | None = None


class ChantierUpdate(BaseModel):
    """Mise à jour partielle ; `actif: false` désactive (pas de DELETE pour app_user)."""

    model_config = ConfigDict(extra="forbid")

    libelle: Texte255 | None = None
    adresse_chantier: TexteNonVide | None = None
    notes_acces: TexteNonVide | None = None
    actif: bool | None = None

    _champs_non_nuls = field_validator("libelle", "adresse_chantier", "actif")(_non_nul)


class ChantierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_id: UUID
    libelle: str
    adresse_chantier: str
    notes_acces: str | None
    actif: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class ClientCreate(BaseModel):
    """Création d'un client, avec en option son premier chantier (créés ensemble ou pas du
    tout). Un seul champ de nom : « Nom et prénom » ou « Raison sociale » (DEC-022)."""

    model_config = ConfigDict(extra="forbid")

    nom_ou_raison_sociale: Texte255
    type_client: TypeClient
    siret: Siret | None = None
    email: Email | None = None
    telephone: Telephone | None = None
    adresse_facturation: TexteNonVide | None = None
    chantier: ChantierCreate | None = None

    @model_validator(mode="after")
    def _siret_reserve_aux_pro(self) -> Self:
        if self.siret is not None and self.type_client != "PRO":
            raise ValueError(_SIRET_PRO)
        return self


class ClientUpdate(BaseModel):
    """Mise à jour partielle. La cohérence SIRET / type, qui dépend aussi de l'état en base,
    est garantie par `ck_client_siret` (violation renvoyée en 422)."""

    model_config = ConfigDict(extra="forbid")

    nom_ou_raison_sociale: Texte255 | None = None
    type_client: TypeClient | None = None
    siret: Siret | None = None
    email: Email | None = None
    telephone: Telephone | None = None
    adresse_facturation: TexteNonVide | None = None
    actif: bool | None = None

    _champs_non_nuls = field_validator("nom_ou_raison_sociale", "type_client", "actif")(_non_nul)

    @model_validator(mode="after")
    def _siret_reserve_aux_pro(self) -> Self:
        if self.siret is not None and self.type_client == "PARTICULIER":
            raise ValueError(_SIRET_PRO)
        return self


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nom_ou_raison_sociale: str
    type_client: str
    siret: str | None
    email: str | None
    telephone: str | None
    adresse_facturation: str | None
    actif: bool
    created_at: datetime


class ClientDetail(ClientOut):
    """Fiche client (E19 réduite) : coordonnées et chantiers ACTIFS."""

    chantiers: list[ChantierOut]


class CompteurClients(BaseModel):
    """Nombre de clients actifs (accueil E07) : la liste, elle, s'arrête à 200."""

    clients: int
