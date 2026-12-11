"""Schémas de l'API du back-office (DEC-046). Aucun ne porte de contenu métier : ni texte de
devis, ni montant, ni client, ni dictée ; des statuts, des nombres et des dates."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.m1_auth.schemas import Email, EntrepriseUpdate
from app.modules.m3_catalogue.metiers import MetierCatalogue

_Texte = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
CodeTotp = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9 ]{6,7}$")]


class _Requete(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Connexion de l'équipe ----------------------------------------------------


class ConnexionEquipe(_Requete):
    email: Email
    mot_de_passe: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    code_totp: CodeTotp | None = None


class JetonEquipe(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class MembreOut(BaseModel):
    id: UUID
    nom_affiche: str


# --- Pilotes (US-47) ----------------------------------------------------------


class PiloteCreate(_Requete):
    """Compte d'un pilote créé par l'équipe : titulaire et, si connu, profil de l'entreprise
    (mêmes champs et contrôles que `PATCH /entreprise`)."""

    email: Email
    prenom: Annotated[_Texte, StringConstraints(max_length=100)] | None = None
    nom: Annotated[_Texte, StringConstraints(max_length=100)] | None = None
    entreprise: EntrepriseUpdate = Field(default_factory=EntrepriseUpdate)


class PiloteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    entreprise_id: UUID
    nom_commercial: str | None
    siret: str | None
    statut_abonnement: str
    profil_complet: bool
    cree_le: datetime
    cloture_le: datetime | None
    contact_prenom: str | None
    contact_nom: str | None
    contact_email: str | None
    en_attente_activation: bool


class PiloteResume(PiloteOut):
    """Ligne de la liste B01 : la fiche et l'activité des 30 derniers jours."""

    devis_30j: int
    derniere_activite: datetime | None


class ChangementAbonnement(BaseModel):
    ancien_statut: str
    nouveau_statut: str
    motif: str | None
    par: str | None
    le: datetime


class AbonnementStripeBoOut(BaseModel):
    statut: str
    moyen_paiement: str | None = None
    essai_fin_le: datetime | None = None
    periode_courante_fin_le: datetime | None = None
    stripe_lie: bool = False


class PiloteDetail(PiloteOut):
    """Fiche B02/B03 : profil, état du compte, taille du catalogue, dernier changement
    d'abonnement (motif saisi par l'équipe) et état Stripe."""

    nb_prestations: int
    dernier_changement_abonnement: ChangementAbonnement | None
    abonnement_stripe: AbonnementStripeBoOut | None = None


class PiloteCree(BaseModel):
    pilote: PiloteOut
    invitation_envoyee_a: str


class InvitationOut(BaseModel):
    invitation_envoyee_a: str


class ErreurImportOut(BaseModel):
    numero_ligne: int
    motif_rejet: str


class ImportCatalogueOut(BaseModel):
    nb_importees: int
    nb_mises_a_jour: int
    erreurs: list[ErreurImportOut]


class CatalogueMetierBoOut(BaseModel):
    """Catalogue de départ disponible par métier pour l'installation d'un pilote (US-26, B02)."""

    code: MetierCatalogue
    libelle: str
    description: str
    nb_prestations: int
    exemples: list[str]


class ChargerCatalogueMetierRequest(_Requete):
    metier: MetierCatalogue


class ResultatCatalogueMetierBoOut(BaseModel):
    metier: MetierCatalogue
    libelle: str
    nb_ajoutees: int
    nb_deja_presentes: int


# --- Abonnement (US-49) -------------------------------------------------------


class AbonnementUpdate(_Requete):
    statut: Literal["ACTIF", "SUSPENDU"]
    # Motif interne (facturation, relance...) : ni donnée bancaire ni contenu métier.
    motif: Annotated[_Texte, StringConstraints(max_length=500)] | None = None


class CloturePiloteRequest(_Requete):
    """Clôture et anonymisation RGPD d'un pilote par l'équipe (US-46) : motif obligatoire."""

    motif: Annotated[_Texte, StringConstraints(min_length=3, max_length=500)]


class AbonnementOut(BaseModel):
    entreprise_id: UUID
    ancien_statut: str
    statut_abonnement: str


# --- Journal d'administration -------------------------------------------------


class EntreeJournal(BaseModel):
    id: UUID
    entreprise_id: UUID
    nom_commercial: str | None
    acteur_type: str
    acteur: str | None  # nom affiché du membre ; None pour SYSTEME / UTILISATEUR
    action: str
    details: dict[str, object] | None
    horodatage: datetime


# --- Métriques (US-48) --------------------------------------------------------


class MetriquesPilote(BaseModel):
    """Indicateurs d'un pilote sur la période. Taux et moyennes : Decimal arrondi au
    centième (texte JSON), None quand le dénominateur est nul."""

    entreprise_id: UUID
    nom_commercial: str | None
    statut_abonnement: str
    dictees_vocales: int
    dictees_ecrites: int
    dictees_en_erreur: int
    taux_erreur_ia: Decimal | None
    devis_crees: int
    devis_valides: int
    devis_envoyes: int
    devis_acceptes: int
    devis_refuses: int
    corrections_par_devis_envoye: Decimal | None
    delai_median_dictee_envoi_minutes: Decimal | None
    derniere_activite: datetime | None


class Metriques(BaseModel):
    periode_jours: int
    depuis: datetime
    entreprises_par_statut: dict[str, int]
    utilisateurs: int
    pilotes: list[MetriquesPilote]


# --- Signalements d'erreur IA (US-12) -----------------------------------------


class SignalementIAOut(BaseModel):
    """Signalement envoyé par un artisan (objet + commentaire, jamais de transcription)."""

    id: UUID
    entreprise_id: UUID
    nom_commercial: str | None
    demande_source_id: UUID
    objet: str
    commentaire: str | None
    created_at: datetime


class ContacterPiloteRequest(_Requete):
    """Message envoyé par e-mail au propriétaire du pilote depuis B01."""

    objet: Annotated[_Texte, StringConstraints(min_length=2, max_length=200)]
    message: Annotated[_Texte, StringConstraints(min_length=5, max_length=5000)]


class ContacterPiloteOut(BaseModel):
    destinataire: str
    envoye_le: datetime


class InfoSireneBoOut(BaseModel):
    """Résultat de la recherche Annuaire des Entreprises (INSEE Sirene) pour B02."""

    siret: str
    siren: str
    nom_commercial: str
    forme_juridique: str | None = None
    code_ape: str | None = None
    adresse_siege: str | None = None
    actif: bool = True


class NotificationBoOut(BaseModel):
    id: str
    type: Literal["SIGNALEMENT_IA", "PILOTE_SUSPENDU", "INVITATION_EN_ATTENTE"]
    entreprise_id: UUID
    titre: str
    detail: str
    horodatage: datetime
    lue: bool


class NotificationsBoListeOut(BaseModel):
    non_lues: int
    notifications: list[NotificationBoOut]


class MembreEquipeDetailOut(BaseModel):
    id: UUID
    email: str
    nom_affiche: str
    actif: bool
    derniere_connexion_le: datetime | None
    created_at: datetime


class ProfilEquipeUpdate(_Requete):
    nom_affiche: Annotated[_Texte, StringConstraints(min_length=2, max_length=120)] | None = None
    ancien_mot_de_passe: str | None = None
    nouveau_mot_de_passe: (
        Annotated[str, StringConstraints(min_length=10, max_length=128)] | None
    ) = None


class FeedbackBetaBoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    entreprise_id: UUID
    entreprise_nom: str | None = None
    utilisateur_email: str | None = None
    categorie: Literal["BUG", "UX", "IDEE", "AUTRE"]
    note: int | None = None
    page: str
    plateforme: Literal["web", "ios", "android"]
    viewport: str | None = None
    message: str
    created_at: datetime
