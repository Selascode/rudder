"""Schémas de l'API m6_documents : envoi du devis (US-32)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints

from app.core.types_api import TexteNonVide

# EMAIL : envoyé par Rudder. LIEN_PARTAGE (« Copier le lien ») et MANUEL (« Partager le
# PDF ») : transmis par l'artisan lui-même, tracés comme un envoi après sa confirmation.
Canal = Literal["EMAIL", "LIEN_PARTAGE", "MANUEL"]


class EnvoiIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canal: Canal
    # Obligatoire pour EMAIL ; pour les autres canaux, nom du client par défaut.
    destinataire: Annotated[EmailStr, StringConstraints(max_length=255)] | None = None
    objet: Annotated[TexteNonVide, StringConstraints(max_length=200)] | None = None
    message: Annotated[TexteNonVide, StringConstraints(max_length=5000)] | None = None


class EnvoiPrerempli(BaseModel):
    """E13 : valeurs proposées à l'artisan, qu'il peut modifier avant d'envoyer."""

    destinataire: str | None  # email du client figé à la validation, s'il était renseigné
    objet: str
    message: str
    nom_fichier: str
    envoyable: bool  # False : archivé, ou réponse du client déjà enregistrée (409 à l'envoi)


class EnvoiOut(BaseModel):
    canal: Canal
    destinataire: str
    lien: str  # lien public en lecture seule, jeton brut montré une seule fois
    lien_expire_le: datetime
    statut_devis: str


class CopieAccepteeIn(BaseModel):
    """Envoi par e-mail de la copie PDF confirmée d'acceptation au client (E15)."""

    model_config = ConfigDict(extra="forbid")

    destinataire: Annotated[EmailStr, StringConstraints(max_length=255)] | None = None


class CopieAccepteeOut(BaseModel):
    destinataire: str
    envoye_le: datetime


class DevisPublicInfoOut(BaseModel):
    """Infos minimales affichées sur la page publique de réponse client (US-32)."""

    numero_devis: str
    objet: str | None
    statut: str
    total_ttc: Decimal
    acompte_pourcentage: Decimal | None = None
    montant_acompte_ttc: Decimal | None = None
    date_emission: date | None
    date_validite: date | None
    reponse_client_le: datetime | None
    motif_refus: str | None = None
    entreprise_nom: str | None
    client_nom: str | None
    expire_le: datetime


class ReponseClientPubliqueIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["ACCEPTE", "REFUSE"]
    motif: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class ReponseClientPubliqueOut(BaseModel):
    devis_id: UUID
    statut: str
    reponse_client_le: datetime
    motif_refus: str | None = None
