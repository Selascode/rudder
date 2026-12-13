"""Configuration Rudder, alignée strictement sur les noms de variables de `.env.example`.

Les noms d'attributs reprennent exactement ceux des variables d'environnement
(sensibles à la casse). Les variables non consommées par le backend (POSTGRES_*,
VITE_*, ...) sont ignorées (`extra="ignore"`).
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent

DatabaseUrlVar = Literal[
    "DATABASE_URL_OWNER",
    "DATABASE_URL_APP",
    "DATABASE_URL_AUTH",
    "DATABASE_URL_BACKOFFICE",
]


class MissingSettingError(RuntimeError):
    """Variable d'environnement requise par un composant mais absente du conteneur."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # .env racine (développement local), surchargé par backend/.env s'il existe.
        # En conteneur, les variables d'environnement réelles priment sur ces fichiers.
        env_file=(_REPO_ROOT / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
        env_ignore_empty=True,
    )

    # --- Application ---
    APP_NAME: str = "Rudder"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_BASE_URL: str | None = None
    FRONTEND_URL: str | None = None
    CORS_ORIGINS: str = ""

    # --- Sécurité & Authentification (M1) ---
    JWT_SECRET_KEY: SecretStr | None = None
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    # Attribut `Secure` du cookie de refresh : False en local HTTP, True en production HTTPS.
    REFRESH_COOKIE_SECURE: bool = False
    REFRESH_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    PUBLIC_LINK_TOKEN_PEPPER: SecretStr | None = None
    # Secret dédié au hachage des IP (consentements RGPD), distinct des autres peppers.
    IP_HASH_PEPPER: SecretStr | None = None

    # --- Back-office M7 (conteneur isolé, DEC-046) ---
    # Secret propre aux jetons de l'équipe : jamais celui de l'API publique (JWT_SECRET_KEY).
    BACKOFFICE_JWT_SECRET: SecretStr | None = None
    BACKOFFICE_JWT_EXPIRE_MINUTES: int = 30
    BACKOFFICE_TOTP_REQUIS: bool = True
    # Origines de l'interface du back-office (tranche 7b), séparées par des virgules.
    BACKOFFICE_CORS_ORIGINS: str = ""
    # Lien d'invitation d'un pilote (création du mot de passe), doc 04 flux 8.
    PILOTE_ACTIVATION_HEURES: int = 72

    # --- PostgreSQL : une URL par rôle (RG_06) ---
    # Owner (Alembic) et back-office : absents du conteneur API public en production ;
    # auth_user : absent du conteneur du worker IA (seul app_user y est défini) ;
    # app_user : absent du conteneur de purge M8 (seul backoffice_user y est défini).
    DATABASE_URL_OWNER: SecretStr | None = None
    DATABASE_URL_APP: SecretStr | None = None
    DATABASE_URL_AUTH: SecretStr | None = None
    DATABASE_URL_BACKOFFICE: SecretStr | None = None

    # --- Stockage objet S3 ---
    S3_ENDPOINT_URL: str | None = None
    S3_REGION: str = "fr-par"
    S3_ACCESS_KEY: SecretStr | None = None
    S3_SECRET_KEY: SecretStr | None = None
    S3_BUCKET_NAME: str | None = None
    S3_PREFIX_AUDIOS: str = "audios/"
    S3_PREFIX_PDFS: str = "pdfs/"
    S3_PREFIX_MEDIAS: str = "medias/"

    # --- Emails transactionnels ---
    MAIL_PROVIDER: str = "smtp"
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 1025
    SMTP_USER: str | None = None
    SMTP_PASSWORD: SecretStr | None = None
    MAIL_FROM_EMAIL: str | None = None
    MAIL_FROM_NAME: str = "Rudder"
    SCW_TEM_API_KEY: SecretStr | None = None
    SCW_PROJECT_ID: str | None = None

    # --- SMS OTP (US-38 Signature SES eIDAS) ---
    SMS_PROVIDER: str = "simulateur"  # simulateur | http
    SMS_API_URL: str | None = None
    SMS_API_KEY: SecretStr | None = None
    SMS_SENDER: str = "Rudder"

    # --- Facturation électronique PDP partenaire (US-41 Factur-X) ---
    PDP_PROVIDER: str = "simulateur"  # simulateur | http
    PDP_BASE_URL: str | None = None
    PDP_API_KEY: SecretStr | None = None
    PDP_WEBHOOK_SECRET: SecretStr | None = None

    # --- Abonnement Stripe Billing (US-49 V2) ---
    STRIPE_MODE: str = "simulateur"  # simulateur | stripe
    STRIPE_SECRET_KEY: SecretStr | None = None
    STRIPE_WEBHOOK_SECRET: SecretStr | None = None
    STRIPE_PRICE_ID: str | None = None
    STRIPE_TRIAL_DAYS: int = 14

    # --- Pipeline IA (M2, DEC-039, DEC-044) ---
    # Transcription (STT) et extraction (LLM) configurées séparément, contrôlées au démarrage
    # du worker (`m2_ia/fournisseurs/registre.py`). Sans réglage : simulateur (refusé en
    # production) ; `AI_PROVIDER=simulateur` le choisit pour les deux capacités.
    AI_PROVIDER: str | None = None
    AI_STT_PROVIDER: str | None = None  # simulateur | compatible_openai | whisper_cpp
    AI_STT_MODEL: str | None = None
    AI_STT_BASE_URL: str | None = None
    AI_STT_API_KEY: SecretStr | None = None
    AI_STT_LOCALISATION: str | None = None  # local | ue | hors_ue (compatible_openai)
    AI_LLM_PROVIDER: str | None = None  # simulateur | compatible_openai
    AI_LLM_MODEL: str | None = None
    AI_LLM_BASE_URL: str | None = None
    AI_LLM_API_KEY: SecretStr | None = None
    AI_LLM_LOCALISATION: str | None = None
    AI_LLM_SORTIE: str = "json_schema"  # json_schema | json_object | outil
    # Vision / lecture de documents (E04 attestation, E05 RIB) : modèle vision local gratuit
    # (Ollama qwen2.5vl / llama3.2-vision) ou compatible OpenAI UE ; simulateur par défaut en dev.
    AI_VISION_PROVIDER: str | None = None  # simulateur | compatible_openai
    AI_VISION_MODEL: str | None = None
    AI_VISION_BASE_URL: str | None = None
    AI_VISION_API_KEY: SecretStr | None = None
    AI_VISION_LOCALISATION: str | None = None  # local | ue | hors_ue
    # Par appel au fournisseur : durée maximale d'une tentative et nombre de tentatives.
    AI_TIMEOUT_SECONDS: float = 60
    AI_MAX_TENTATIVES: int = 3

    # --- Jobs & conformité RGPD (M8) ---
    RGPD_AUDIO_RETENTION_DAYS: int = 7
    WORKER_POLL_INTERVAL_SECONDS: int = 5
    # Bail d'une demande en cours : au-delà, le worker est réputé arrêté et elle est reprise.
    WORKER_BAIL_MINUTES: int = 10
    WORKER_MAX_TENTATIVES: int = 3
    # Purge RGPD (US-45, DEC-041) : passage périodique, par lots ; un objet `audios/` sans
    # ligne en base n'est effacé qu'au-delà de ce délai (dépôt en cours d'enregistrement).
    PURGE_INTERVAL_MINUTES: int = 60
    PURGE_LOT: int = 200
    PURGE_DELAI_ORPHELINS_MINUTES: int = 60

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def refuser_simulateur(self, reglage: str) -> None:
        """Un service simulé ne fait que semblant d'envoyer : développement seulement (DEC-072)."""
        if self.APP_ENV != "development":
            raise MissingSettingError(
                f"{reglage} : simulateur interdit hors développement (APP_ENV={self.APP_ENV})."
            )

    def database_url(self, var: DatabaseUrlVar) -> str:
        """URL de connexion du rôle demandé ; erreur explicite si absente du conteneur."""
        value: SecretStr | None = getattr(self, var)
        if value is None:
            raise MissingSettingError(
                f"{var} n'est pas défini : la connexion PostgreSQL correspondante n'est pas "
                f"disponible dans ce conteneur (APP_ENV={self.APP_ENV})."
            )
        return value.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()  # champs requis lus depuis l'environnement
