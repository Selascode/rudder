"""Schémas Pydantic du module m1_auth.

Toutes les requêtes interdisent les champs inconnus (`extra="forbid"`) : c'est ce qui
rend `statut_abonnement`, `cloture_le` et `profil_complet` non modifiables via l'API
(422), en plus de la restriction de colonnes du `GRANT UPDATE` côté PostgreSQL.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.modules.m1_auth.constants import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

Email = Annotated[EmailStr, StringConstraints(max_length=255)]
NouveauMotDePasse = Annotated[
    str, StringConstraints(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
]
Token = Annotated[str, StringConstraints(min_length=1, max_length=256)]


class _Requete(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Lecture(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# /auth
# ---------------------------------------------------------------------------


class RegisterRequest(_Requete):
    email: Email
    password: NouveauMotDePasse
    nom: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
        | None
    ) = None
    prenom: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
        | None
    ) = None
    accepte_cgu: bool
    accepte_politique_confidentialite: bool

    @model_validator(mode="after")
    def _consentements_obligatoires(self) -> "RegisterRequest":
        if not (self.accepte_cgu and self.accepte_politique_confidentialite):
            raise ValueError(
                "L'acceptation des CGU et de la politique de confidentialité est requise"
            )
        return self


class MessageResponse(BaseModel):
    message: str


class VerifyEmailRequest(_Requete):
    token: Token


class LoginRequest(_Requete):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=PASSWORD_MAX_LENGTH)]


class TokenResponse(BaseModel):
    """Access token JWT. Le refresh token n'est JAMAIS dans le corps : cookie HttpOnly."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Durée de validité de l'access token, en secondes")


class ForgotPasswordRequest(_Requete):
    email: Email


class ResendVerificationRequest(_Requete):
    email: Email


class ResetPasswordRequest(_Requete):
    token: Token
    nouveau_mot_de_passe: NouveauMotDePasse


# ---------------------------------------------------------------------------
# /me, /entreprise
# ---------------------------------------------------------------------------

_Texte = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class EntrepriseUpdate(_Requete):
    """Mise à jour partielle : seuls les champs fournis sont modifiés, `null` efface.

    Liste blanche alignée sur le `GRANT UPDATE (...) ON entreprise TO app_user` du MPD.
    `logo_url` en est volontairement exclu tant que l'upload S3 (US-04) n'existe pas :
    une URL libre serait un vecteur SSRF lors du rendu PDF (WeasyPrint, m6).
    """

    nom_commercial: Annotated[_Texte, StringConstraints(max_length=255)] | None = None
    forme_juridique: Annotated[_Texte, StringConstraints(max_length=50)] | None = None
    capital_social: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    siret: Annotated[str, StringConstraints(pattern=r"^[0-9]{14}$")] | None = None
    immatriculation_registre: Annotated[_Texte, StringConstraints(max_length=120)] | None = None
    numero_tva_intracom: (
        Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}[0-9A-Z]{2,13}$")] | None
    ) = None
    adresse_siege: _Texte | None = None
    email_contact: Email | None = None
    telephone_contact: Annotated[_Texte, StringConstraints(max_length=30)] | None = None
    iban_rib: Annotated[_Texte, StringConstraints(max_length=34)] | None = None
    soumis_decennale: bool | None = None
    decennale_assureur: Annotated[_Texte, StringConstraints(max_length=255)] | None = None
    decennale_assureur_adresse: _Texte | None = None
    decennale_numero: Annotated[_Texte, StringConstraints(max_length=100)] | None = None
    decennale_zone: Annotated[_Texte, StringConstraints(max_length=255)] | None = None
    regime_tva: Literal["ASSUJETTI", "FRANCHISE_BASE"] | None = None
    taux_tva_defaut: Decimal | None = Field(
        default=None, ge=0, le=100, max_digits=5, decimal_places=2
    )
    conditions_paiement_defaut: _Texte | None = None
    penalites_retard_defaut: _Texte | None = None
    mention_dechets_defaut: _Texte | None = None
    mediateur_consommation: _Texte | None = None

    @field_validator("soumis_decennale")
    @classmethod
    def _soumis_decennale_non_nul(cls, v: bool | None) -> bool:
        # Colonne NOT NULL : `null` n'a pas de sens (omettre le champ pour ne pas le modifier).
        if v is None:
            raise ValueError("soumis_decennale ne peut pas être null")
        return v


class EntrepriseOut(_Lecture):
    id: UUID
    nom_commercial: str | None
    forme_juridique: str | None
    capital_social: Decimal | None
    siret: str | None
    immatriculation_registre: str | None
    numero_tva_intracom: str | None
    adresse_siege: str | None
    email_contact: str | None
    telephone_contact: str | None
    iban_rib: str | None
    logo_url: str | None
    soumis_decennale: bool
    decennale_assureur: str | None
    decennale_assureur_adresse: str | None
    decennale_numero: str | None
    decennale_zone: str | None
    regime_tva: str | None
    taux_tva_defaut: Decimal | None
    conditions_paiement_defaut: str | None
    penalites_retard_defaut: str | None
    mention_dechets_defaut: str | None
    mediateur_consommation: str | None
    # Lecture seule : colonne GENERATED calculée par PostgreSQL / modifiable par le back-office.
    profil_complet: bool
    statut_abonnement: str
    created_at: datetime


class UtilisateurOut(_Lecture):
    id: UUID
    email: str
    nom: str | None
    prenom: str | None
    role: str
    email_verifie: bool


class MeOut(BaseModel):
    utilisateur: UtilisateurOut
    entreprise: EntrepriseOut


# ---------------------------------------------------------------------------
# /consentements
# ---------------------------------------------------------------------------

TypeConsentement = Literal["CGU", "POLITIQUE_CONFIDENTIALITE", "TRAITEMENT_VOCAL_IA"]


class ConsentementCreate(_Requete):
    type_consentement: TypeConsentement
    version_document: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)
    ]


class ConsentementOut(_Lecture):
    id: UUID
    type_consentement: str
    version_document: str
    accepte_le: datetime
    revoque_le: datetime | None
