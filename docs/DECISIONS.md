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

> Numérotation : DEC-004 à DEC-007 sont portées par la branche `feat/m1-auth` (non fusionnée au 2026-12-01).

## DEC-008 — Client S3 : `boto3` appelé via `asyncio.to_thread` (2026-12-01)
- **Contexte** : le socle doit vérifier l'accès au bucket MinIO (local) / Scaleway Object Storage (prod) ; M1 (logo) et M6 (PDF) écriront ensuite dans S3.
- **Choix** : `boto3` (client unique thread-safe, path-style, s3v4, timeouts courts) ; appels réseau via `asyncio.to_thread`. `app/core/storage.py` reste minimal (client + `verifier_bucket()`), aucun upload/download avant M1/M6. Sonde SMTP sans dépendance (`app/core/smtp.py`).
- **Alternatives écartées** : `aioboto3`/`aiobotocore` (contraintes de versions fragiles avec botocore), client HTTP S3 maison.
- **Impact** : `boto3` en dépendance, `boto3-stubs[s3]` en dev (mypy strict).

## DEC-009 — `journal_administration` sans RLS (accepté tel quel) (2026-12-01)
- **Contexte** : la table porte `entreprise_id` mais le MPD ne lui applique pas de RLS ; RG_06 exige la RLS sur les tables métier.
- **Choix** : journal interne du back-office (pas une table métier) : accès fermé par les droits (`REVOKE ALL` pour `app_user`, aucun droit pour `auth_user`), écrit uniquement par `backoffice_user` et les fonctions SECURITY DEFINER. Pas de migration.
- **Alternatives écartées** : migration `0003` ajoutant ENABLE/FORCE RLS avec politiques `USING (true)` (aucun gain : seul `backoffice_user`, qui voit tout, y accède).
- **Impact** : `tests/test_socle_roles.py` vérifie qu'`app_user` et `auth_user` n'ont aucun droit de table ni de colonne dessus ; à revoir si un rôle applicatif doit un jour y accéder.

## DEC-010 — Environnement Docker local : secrets dans `.env`, conteneur API cloisonné (2026-12-01)
- **Contexte** : mots de passe des rôles écrits en dur dans `init-roles.sql` et désalignés avec `.env.example` ; `Dockerfile` vide ; aucune preuve que l'API ne peut pas utiliser `backoffice_user`.
- **Choix** : `init-roles.sh` lit les mots de passe dans l'environnement (compose ← `.env`) ; `.env.example` contient des valeurs locales fonctionnelles ; service `api` recevant uniquement `DATABASE_URL_APP`/`_AUTH` (jamais `env_file: .env`) ; nom de projet compose fixe, `container_name` retirés, ports sur 127.0.0.1 ; bucket créé par le service ponctuel `minio-init`.
- **Alternatives écartées** : garder les valeurs en dur et aligner `.env.example` ; tester seulement `Settings` sans service `api`.
- **Impact** : chaque module ajoute explicitement ses variables au service `api` (JWT, SMTP, S3…) ; le test du compose refuse toute autre URL PostgreSQL. `init-roles.sh` ne s'exécute qu'à la création du volume `postgres_data`.

## DEC-011 — `rudder_owner` superutilisateur en local UNIQUEMENT (2026-12-01)
- **Contexte** : l'image Docker fait de `POSTGRES_USER` (`rudder_owner`) un superutilisateur (cf. DEC-003) ; superutilisateur = contournement de toute RLS.
- **Choix** : toléré en local seulement. Sur Scaleway, le rôle de migration est propriétaire des objets SANS `SUPERUSER` ni `BYPASSRLS` ; extensions (`pg_trgm`, `btree_gin`) et rôles applicatifs provisionnés via la console/API Scaleway.
- **Alternatives écartées** : rôle owner non superutilisateur dès le local (initdb plus complexe, extensions à créer par un autre superutilisateur).
- **Impact** : en local, les politiques `owner_access` (utilisées par les fonctions SECURITY DEFINER sous FORCE RLS) ne sont pas réellement exercées : à valider sur un environnement Scaleway de recette avant la mise en production.
