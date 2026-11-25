-- Extensions requises par le MPD
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gin;

-- Rôles cloisonnés (RG_06)
CREATE ROLE auth_user LOGIN PASSWORD 'auth_pass_local';
CREATE ROLE app_user LOGIN PASSWORD 'app_pass_local';
CREATE ROLE backoffice_user LOGIN PASSWORD 'bo_pass_local';

-- Droits de base (les GRANT/REVOKE par table seront posés par la migration Alembic)
GRANT CONNECT ON DATABASE rudder TO auth_user, app_user, backoffice_user;
GRANT USAGE ON SCHEMA public TO auth_user, app_user, backoffice_user;