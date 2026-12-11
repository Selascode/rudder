"""Constantes du module m1_auth."""

from datetime import timedelta
from zoneinfo import ZoneInfo

# Versions des documents légaux acceptés à l'inscription (preuve de consentement, US-42).
# À incrémenter à chaque nouvelle version publiée des CGU / de la politique de confidentialité.
CGU_VERSION = "2026-11"
POLITIQUE_CONFIDENTIALITE_VERSION = "2026-11"

# Types de jetons à usage unique (CHECK ck_jeton_type du MPD / 0017).
JETON_VERIFICATION_EMAIL = "VERIFICATION_EMAIL"
JETON_REINITIALISATION_MDP = "REINITIALISATION_MDP"
JETON_INVITATION_COLLABORATEUR = "INVITATION_COLLABORATEUR"

# Durées de validité (US-01 : 24 h ; US-02 : 1 h ; US-03 : 72 h).
VERIFICATION_EMAIL_DUREE = timedelta(hours=24)
REINITIALISATION_MDP_DUREE = timedelta(hours=1)
INVITATION_COLLABORATEUR_DUREE = timedelta(hours=72)

# Renvoi de l'email de vérification (E24 / D14) : délai minimal entre deux jetons (anti-abus).
RENVOI_VERIFICATION_DELAI_MIN = timedelta(seconds=60)

# Refresh token : cookie HttpOnly limité au préfixe /auth (jamais envoyé à l'API métier).
REFRESH_COOKIE_NAME = "rudder_refresh"
REFRESH_COOKIE_PATH = "/auth"

# Mot de passe : borne haute contre le déni de service par hachage Argon2 de très gros corps.
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128

ROLE_PROPRIETAIRE = "PROPRIETAIRE"
ROLE_COLLABORATEUR = "COLLABORATEUR"
STATUT_CLOTURE = "CLOTURE"

USER_AGENT_MAX_LENGTH = 255  # varchar(255) du MPD

# Fuseau de référence des dates légales (validité de la décennale : « valable jusqu'au »).
FUSEAU_LEGAL = ZoneInfo("Europe/Paris")
