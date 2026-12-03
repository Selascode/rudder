"""Schémas de l'API m6_documents : envoi du devis (US-32)."""

from datetime import datetime
from typing import Annotated, Literal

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
