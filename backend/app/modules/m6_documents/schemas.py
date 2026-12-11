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
    """Infos minimales affichées sur la page publique de réponse client (US-32 / US-38)."""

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
    signe_le: datetime | None = None
    signataire_nom: str | None = None
    pdf_signe_disponible: bool = False
    client_email_masque: str | None = None
    client_telephone_masque: str | None = None
    type_devis: str = "STANDARD"
    numero_devis_principal: str | None = None


class DemandeOtpIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canal: Literal["EMAIL", "SMS"]


class DemandeOtpOut(BaseModel):
    canal: Literal["EMAIL", "SMS"]
    destinataire_masque: str
    expire_le: datetime
    # Renseigné uniquement en développement avec simulateur pour permettre les tests manuels.
    code_dev: str | None = None


class SignerDevisIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code_otp: Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]
    signataire_nom: Annotated[TexteNonVide, StringConstraints(max_length=200)]
    signature_png_data_url: Annotated[str, StringConstraints(min_length=30, max_length=450_000)]
    bon_pour_accord: Literal[True]


class SignaturePreuveOut(BaseModel):
    id: UUID
    devis_id: UUID
    signataire_nom: str
    signataire_email: str | None = None
    signataire_telephone: str | None = None
    canal_otp: Literal["EMAIL", "SMS"]
    otp_verifie_le: datetime
    hash_pdf_original: str
    hash_pdf_signe: str | None = None
    pdf_signe_disponible: bool
    mention_accord: str
    signe_le: datetime


class RelancerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class RelanceOut(BaseModel):
    id: UUID
    devis_id: UUID
    numero_relance: int
    canal: str
    destinataire_email: str
    statut: str
    declenchee_par: str
    planifiee_le: datetime
    envoyee_le: datetime | None = None
    message_personnalise: str | None = None
    erreur: str | None = None
    created_at: datetime


class ReponseClientPubliqueIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["ACCEPTE", "REFUSE"]
    motif: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class ReponseClientPubliqueOut(BaseModel):
    devis_id: UUID
    statut: str
    reponse_client_le: datetime
    motif_refus: str | None = None
