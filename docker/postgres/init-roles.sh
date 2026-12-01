#!/usr/bin/env bash
# Initialisation du cluster PostgreSQL local (exécuté UNE SEULE FOIS, à la création
# du volume postgres_data, par l'entrypoint de l'image officielle).
#
# Les mots de passe viennent de l'environnement du conteneur (lui-même alimenté par
# le .env via docker-compose.yml) : aucun mot de passe n'est écrit dans ce fichier.
# Les noms de rôles sont FIXES : le MPD (docs/02_MPD_Base_De_Donnees.sql) les référence.
set -euo pipefail

: "${POSTGRES_APP_PASSWORD:?POSTGRES_APP_PASSWORD manquant}"
: "${POSTGRES_AUTH_PASSWORD:?POSTGRES_AUTH_PASSWORD manquant}"
: "${POSTGRES_BACKOFFICE_PASSWORD:?POSTGRES_BACKOFFICE_PASSWORD manquant}"

# psql interpole :'var' (littéral) et :"var" (identifiant) dans l'entrée standard.
psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v db="$POSTGRES_DB" \
  -v app_pwd="$POSTGRES_APP_PASSWORD" \
  -v auth_pwd="$POSTGRES_AUTH_PASSWORD" \
  -v bo_pwd="$POSTGRES_BACKOFFICE_PASSWORD" <<'EOSQL'
-- Extensions requises par le MPD
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gin;

-- Rôles cloisonnés (RG_06) : ni SUPERUSER, ni BYPASSRLS, ni CREATEROLE.
CREATE ROLE auth_user LOGIN PASSWORD :'auth_pwd';
CREATE ROLE app_user LOGIN PASSWORD :'app_pwd';
CREATE ROLE backoffice_user LOGIN PASSWORD :'bo_pwd';

-- Droits de base (les GRANT/REVOKE par table sont posés par les migrations Alembic)
GRANT CONNECT ON DATABASE :"db" TO auth_user, app_user, backoffice_user;
GRANT USAGE ON SCHEMA public TO auth_user, app_user, backoffice_user;
EOSQL
