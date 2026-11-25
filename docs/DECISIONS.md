# Journal des décisions techniques — Rudder

## DEC-001 — Gestion des sessions SQLAlchemy avec rôles multiples (2026-11-25)
- **Module** : `socle` (`app/core/database.py`)
- **Choix** : 3 engines asynchrones dédiés (`app_user`, `auth_user`, `backoffice_user`) + dépendance FastAPI injectant `set_config(..., true)` en début de transaction.
- **Alternative écartée** : Un seul pool avec `SET ROLE` dynamique (risque de fuite de privilèges en cas de mauvaise gestion du pooler).
- **Impact** : Cloisonnement strict garanti dès l'Étape 0, compatible PgBouncer en mode transaction.
- **Implémentation** : engines créés à la demande ; `DATABASE_URL_OWNER`/`_BACKOFFICE` optionnels (absents du conteneur API public) avec erreur explicite à l'appel ; `get_tenant_context` répond 401 (fail-closed) tant que m1_auth n'a pas branché le JWT.

## DEC-002 — Gestionnaire de paquets Python : uv (2026-11-25)
- **Contexte** : Socle backend Python 3.12 ; besoin d'un environnement reproductible local, CI et Docker.
- **Choix** : `uv` (`pyproject.toml` + `[dependency-groups] dev` + `uv.lock`, `.venv` dans `backend/`, `package = false`).
- **Alternatives écartées** : Poetry (plus lent, format de lock propriétaire), pip + requirements.txt (pas de lock transitif natif).
- **Impact** : `uv sync` suffit pour installer ; le Dockerfile devra utiliser `uv sync --frozen --no-dev`.

## DEC-003 — Exécution du MPD dans la migration Alembic 0001 (2026-11-25)
- **Contexte** : Le MPD (`docs/02_…sql`) est un script multi-instructions (blocs `$$`, `DO`, plpgsql) avec son propre `BEGIN/COMMIT`, refusé par les requêtes préparées SQLAlchemy/asyncpg.
- **Choix** : Copie figée `backend/alembic/sql/0001_mpd_v2.sql` (BEGIN/COMMIT retirés, sha256 source en en-tête) exécutée via la connexion asyncpg brute (protocole simple) dans la transaction Alembic ; `REVOKE ALL ON alembic_version` des rôles applicatifs (le `GRANT ON ALL TABLES` du MPD l'aurait couverte).
- **Alternatives écartées** : lire `docs/` à chaud (historique mutable, `docs/` absent de l'image), découper le SQL en Python (fragile avec `$$`), driver psycopg dédié (dépendance de plus).
- **Impact** : Toute évolution du schéma = nouvelle migration avec GRANT/RLS explicites. Downgrade sans suppression des rôles/extensions (`init-roles.sql`). En local `rudder_owner` est superutilisateur (image Docker) : non représentatif de Scaleway managé.