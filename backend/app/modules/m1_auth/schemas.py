"""Schémas Pydantic du module m1_auth.

Toutes les requêtes interdisent les champs inconnus (`extra="forbid"`) : c'est ce qui
rend `statut_abonnement`, `cloture_le` et `profil_complet` non modifiables via l'API
(422), en plus de la restriction de colonnes du `GRANT UPDATE` côté PostgreSQL.
"""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    computed_field,
    field_validator,
    model_validator,
)

from app.core.types_api import MontantTexte, PourcentageTexte
from app.modules.m1_auth.constants import FUSEAU_LEGAL, PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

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


def _normaliser_code_ape(valeur: object) -> object:
    """« 43.22a » ou « 43 22 A » (saisie recopiée de l'Insee) -> « 4322A » (DEC-018)."""
    if isinstance(valeur, str):
        return "".join(c for c in valeur if c not in ". ").upper()
    return valeur


# Code NAF rév. 2 : 4 chiffres + 1 lettre (CHECK ck_entreprise_code_ape, migration 0004).
CodeApe = Annotated[
    str, BeforeValidator(_normaliser_code_ape), StringConstraints(pattern=r"^[0-9]{4}[A-Z]$")
]


def _date_iso_stricte(valeur: object) -> object:
    """Seul le format AAAA-MM-JJ est accepté : le mode souple de Pydantic prendrait aussi
    un horodatage Unix (nombre ou chaîne numérique) pour une date."""
    if valeur is None or isinstance(valeur, date):
        return valeur
    if isinstance(valeur, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", valeur):
        return valeur
    raise ValueError("Date attendue au format AAAA-MM-JJ")


DateIso = Annotated[date, BeforeValidator(_date_iso_stricte)]


def aujourd_hui_legal() -> date:
    """Date du jour à Paris : référence des échéances légales (décennale)."""
    return datetime.now(FUSEAU_LEGAL).date()


class AutreAssurance(BaseModel):
    """Couverture professionnelle complémentaire à la décennale (E04 : RC Pro, multirisque…)."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["RC_PRO", "MULTIRISQUE", "AUTRE"]
    assureur: Annotated[_Texte, StringConstraints(max_length=255)] | None = None
    numero: Annotated[_Texte, StringConstraints(max_length=100)] | None = None


class EntrepriseUpdate(_Requete):
    """Mise à jour partielle : seuls les champs fournis sont modifiés, `null` efface.

    Liste blanche alignée sur le `GRANT UPDATE (...) ON entreprise TO app_user` du MPD.
    `logo_url` en est volontairement exclu : il ne se pose que via `PUT /entreprise/logo`
    (clé S3 calculée par le serveur) ; une URL libre serait un vecteur SSRF lors du rendu
    PDF (WeasyPrint, m6).
    """

    nom_commercial: Annotated[_Texte, StringConstraints(max_length=255)] | None = None
    forme_juridique: Annotated[_Texte, StringConstraints(max_length=50)] | None = None
    capital_social: MontantTexte | None = None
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
    # Date ISO stricte (AAAA-MM-JJ) ; une date passée est acceptée (alerte, pas de blocage).
    decennale_date_validite: DateIso | None = None
    autres_assurances: list[AutreAssurance] | None = Field(default=None, max_length=10)
    code_ape: CodeApe | None = None
    regime_tva: Literal["ASSUJETTI", "FRANCHISE_BASE"] | None = None
    taux_tva_defaut: PourcentageTexte | None = None
    acompte_pourcentage_defaut: PourcentageTexte | None = None
    conditions_paiement_defaut: _Texte | None = None
    penalites_retard_defaut: _Texte | None = None
    mention_dechets_defaut: _Texte | None = None
    mediateur_consommation: _Texte | None = None
    pdp_active: bool | None = None
    pdp_identifiant_tiers: Annotated[_Texte, StringConstraints(max_length=120)] | None = None

    @field_validator("soumis_decennale", "pdp_active")
    @classmethod
    def _booleen_non_nul(cls, v: bool | None) -> bool:
        # Colonne NOT NULL : `null` n'a pas de sens (omettre le champ pour ne pas le modifier).
        if v is None:
            raise ValueError("Ce champ booléen ne peut pas être null")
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
    decennale_date_validite: date | None
    autres_assurances: list[AutreAssurance] = []
    code_ape: str | None
    regime_tva: str | None
    taux_tva_defaut: Decimal | None
    acompte_pourcentage_defaut: Decimal | None = None
    conditions_paiement_defaut: str | None
    penalites_retard_defaut: str | None
    mention_dechets_defaut: str | None
    mediateur_consommation: str | None
    # Lecture seule : colonne GENERATED calculée par PostgreSQL / modifiable par le back-office.
    profil_complet: bool
    statut_abonnement: str
    pdp_active: bool = False
    pdp_identifiant_tiers: str | None = None
    relances_auto_actives: bool = False
    relances_delais_jours: list[int] = [3, 7, 14]
    relances_max: int = 3
    relances_message_defaut: str | None = None
    created_at: datetime

    @computed_field(
        description=(
            "Vrai si l'entreprise est soumise à la décennale et que la date de validité est "
            "dépassée (heure de Paris). Avertissement seulement : ne bloque aucune validation."
        )
    )
    def decennale_expiree(self) -> bool:
        # Sans @property : computed_field l'ajoute lui-même (mypy refuse un décorateur
        # au-dessus de @property, et la règle du projet exclut tout « type: ignore »).
        return (
            self.soumis_decennale
            and self.decennale_date_validite is not None
            and self.decennale_date_validite < aujourd_hui_legal()
        )


class UtilisateurOut(_Lecture):
    id: UUID
    email: str
    nom: str | None
    prenom: str | None
    role: str
    email_verifie: bool
    notifications_email_actives: bool


class PreferencesUpdate(_Requete):
    """Préférences de l'utilisateur connecté (US-11)."""

    notifications_email_actives: bool


class ClotureCompteRequest(_Requete):
    """Confirmation explicite de clôture et anonymisation RGPD (US-46)."""

    mot_de_passe: Annotated[str, StringConstraints(min_length=1, max_length=PASSWORD_MAX_LENGTH)]
    confirmation: Literal["SUPPRIMER"]


class ScanAttestationOut(BaseModel):
    """Proposition extraite d'une attestation décennale (E04, RG_01 : jamais enregistrée seule)."""

    decennale_assureur: str | None = None
    decennale_assureur_adresse: str | None = None
    decennale_numero: str | None = None
    decennale_zone: str | None = None
    decennale_date_validite: str | None = None
    source: str


class ScanRibOut(BaseModel):
    """Proposition extraite d'un RIB (E05, RG_01 : jamais enregistrée seule)."""

    iban_rib: str | None = None
    iban_valide: bool = False
    source: str


class InfoSireneOut(BaseModel):
    """Données publiques officielles issues de l'Annuaire des Entreprises (INSEE Sirene)."""

    siret: str
    siren: str
    nom_commercial: str
    forme_juridique: str | None = None
    code_ape: str | None = None
    adresse_siege: str | None = None
    actif: bool = True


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


# ---------------------------------------------------------------------------
# US-03 : Équipe multi-utilisateurs & US-37 : Relances automatiques
# ---------------------------------------------------------------------------

RoleEquipe = Literal["PROPRIETAIRE", "COLLABORATEUR"]


class MembreEquipeOut(_Lecture):
    id: UUID
    email: str
    nom: str | None
    prenom: str | None
    role: RoleEquipe
    email_verifie: bool
    created_at: datetime


NomOptionnel = (
    Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None
)


class InviterCollaborateurRequest(_Requete):
    email: Email
    nom: NomOptionnel = None
    prenom: NomOptionnel = None
    role: RoleEquipe = "COLLABORATEUR"


class ChangerRoleRequest(_Requete):
    role: RoleEquipe


class AcceptInviteRequest(_Requete):
    token: Token
    nouveau_mot_de_passe: NouveauMotDePasse
    cgu_acceptees: Literal[True]
    politique_acceptee: Literal[True]


class RelancesConfigOut(_Lecture):
    relances_auto_actives: bool
    relances_delais_jours: list[int]
    relances_max: int
    relances_message_defaut: str | None = None


class RelancesConfigUpdate(_Requete):
    relances_auto_actives: bool | None = None
    relances_delais_jours: (
        Annotated[list[Annotated[int, Field(ge=1, le=180)]], Field(min_length=1, max_length=10)]
        | None
    ) = None
    relances_max: Annotated[int, Field(ge=1, le=10)] | None = None
    relances_message_defaut: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None
    ) = None

    @field_validator("relances_auto_actives", "relances_delais_jours", "relances_max")
    @classmethod
    def _non_null(cls, v: object) -> object:
        if v is None:
            raise ValueError("Ce champ ne peut pas être null")
        return v


# ---------------------------------------------------------------------------
# Retours bêta (/feedback)
# ---------------------------------------------------------------------------

CategorieFeedback = Literal["BUG", "UX", "IDEE", "AUTRE"]
PlateformeFeedback = Literal["web", "ios", "android"]


class FeedbackCreate(_Requete):
    categorie: CategorieFeedback
    note: Annotated[int, Field(ge=1, le=5)] | None = None
    page: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    plateforme: PlateformeFeedback = "web"
    viewport: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]


class FeedbackOut(_Lecture):
    id: UUID
    categorie: CategorieFeedback
    note: int | None = None
    page: str
    plateforme: PlateformeFeedback
    viewport: str | None = None
    message: str
    created_at: datetime
