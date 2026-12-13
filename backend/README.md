# Rudder — Backend

API FastAPI (Python 3.12) du monolithe modulaire Rudder. Règles du projet : [`CLAUDE.md`](../CLAUDE.md) ;
décisions techniques : [`docs/DECISIONS.md`](../docs/DECISIONS.md).

## Prérequis

- Docker + Docker Compose v2
- [`uv`](https://docs.astral.sh/uv/) (gestionnaire Python, cf. DEC-002)

## Démarrage depuis un clone propre

```bash
# 1. Configuration locale (valeurs de développement fonctionnelles telles quelles)
cp .env.example .env

# 2. Infrastructure : PostgreSQL 16, MinIO (+ bucket), Mailpit, API
docker compose up -d
docker compose ps            # db, minio, mailpit, api : healthy ; minio-init : Exited (0)

# 3. Environnement Python
cd backend
uv sync

# 4. Schéma (rôle rudder_owner, DATABASE_URL_OWNER uniquement)
uv run alembic upgrade head

# 5. Qualité et tests (contre la vraie base Docker)
uv run pytest
uv run ruff check .
uv run mypy
```

L'API conteneurisée répond sur <http://localhost:8000/health>. Pour développer avec rechargement
à chaud sur l'hôte : `docker compose stop api` puis `uv run uvicorn app.main:app --reload`.

## Services locaux

| Service | Port hôte (127.0.0.1) | Variable | Rôle |
|---|---|---|---|
| `db` | 5432 | `POSTGRES_PORT` | PostgreSQL 16, rôles créés par `docker/postgres/init-roles.sh` |
| `minio` | 9000 / console 9001 | `MINIO_PORT` / `MINIO_CONSOLE_PORT` | S3 local ; bucket `S3_BUCKET_NAME` créé par `minio-init` |
| `mailpit` | SMTP 1025 / UI 8025 | `SMTP_PORT` / `MAILPIT_UI_PORT` | Emails capturés : <http://localhost:8025> |
| `api` | 8000 | `API_PORT` | Reçoit **uniquement** `DATABASE_URL_APP` et `DATABASE_URL_AUTH` |

`docker compose up -d --wait` renvoie un code d'erreur à cause du service ponctuel `minio-init`
(qui se termine normalement) : utiliser `up -d` puis `ps`.

## Rôles PostgreSQL (RG_06)

| Rôle | Utilisé par | Variable |
|---|---|---|
| `rudder_owner` | Alembic uniquement (superutilisateur **en local seulement**, DEC-011) | `DATABASE_URL_OWNER` |
| `app_user` | API métier / worker, soumis à FORCE RLS | `DATABASE_URL_APP` |
| `auth_user` | Routes publiques, fonctions SECURITY DEFINER | `DATABASE_URL_AUTH` |
| `backoffice_user` | M7/M8, conteneur isolé (jamais dans `api`) | `DATABASE_URL_BACKOFFICE` |

## Tests

| Fichier | Couvre | Prérequis |
|---|---|---|
| `tests/test_socle_rls.py` | Santé 200, isolation A/B (lecture, écriture, insertion, DELETE), fail-closed, non-fuite du contexte via le pool | base migrée |
| `tests/test_socle_roles.py` | Attributs des rôles, `alembic_version`, DDL interdits, `journal_administration`, config du conteneur API | base migrée |
| `tests/test_socle_migrations.py` | `upgrade head` → `downgrade base` → `upgrade head` sur une base **jetable** (créée puis supprimée) | `DATABASE_URL_OWNER` |
| `tests/test_socle_services.py` | Bucket MinIO, SMTP Mailpit, santé 503 | pile Docker |
| `tests/test_m1_entreprise_champs.py` | Migration `0004` aller-retour (base jetable), code APE et date de validité de la décennale (base et API), `decennale_expiree`, `profil_complet` inchangé, isolation A/B, `snapshot_legal` (scénario annulé par ROLLBACK) | base migrée, `DATABASE_URL_OWNER` |

Les tests ne touchent jamais au schéma de la base de développement ; les données de test sont
créées puis supprimées par les fixtures.

## Graphe de connaissances (facultatif)

[graphify](https://pypi.org/project/graphifyy/) indexe le code, le schéma SQL initial et `docs/` pour retrouver
vite une définition, ses appelants ou une décision (DEC-066). L'analyse est locale, sans clé d'API.
À lancer depuis la racine du dépôt :

```bash
uv tool install "graphifyy[sql]"      # l'extra sql est nécessaire pour lire le MPD
graphify install                      # skill /graphify pour Claude Code
graphify update .                     # crée ou met à jour graphify-out/ (quelques secondes)

graphify def valider_devis            # où est-ce défini ?
graphify callers tenant_transaction   # qui l'appelle ?
graphify importers app.modules.m5_devis.contrat   # module pointé, pas le chemin
graphify section DEC-044              # texte d'une décision ou d'une section de docs/
```

- `graphify-out/` n'est pas versionné ; les exclusions sont dans `.graphifyignore`.
- Le SQL des migrations `0002+` n'est pas indexé : le chercher dans `alembic/versions/`.
- Les hooks Claude Code sont déjà dans `.claude/settings.json` et ne font rien si graphify n'est pas installé.
  Relancer `graphify claude install` y réécrit des chemins propres à la machine : ne pas commiter ce changement.

## Schéma OpenAPI (types du frontend)

`backend/openapi.json` est la source des types TypeScript du frontend. Après toute modification
d'une route ou d'un schéma Pydantic :

```bash
uv run python -m scripts.export_openapi   # régénère backend/openapi.json (sans base de données)
cd ../frontend && npm run api:types       # régénère src/api/schema.d.ts
```

`tests/test_openapi_a_jour.py` échoue si le fichier commité n'est plus à jour.

## Réinitialiser la base locale

`init-roles.sh` ne s'exécute qu'à la création du volume. Pour repartir d'une base vide
(**toutes les données locales sont perdues**, MinIO est conservé) :

```bash
docker compose down
docker volume rm rudder_postgres_data
docker compose up -d
cd backend && uv run alembic upgrade head
```

## Pièges connus

- Un `VIRTUAL_ENV` actif pointant vers un autre projet est ignoré par `uv` (avertissement sans gravité).
- Ne jamais ajouter `env_file: .env` au service `api` : il recevrait les URL owner et back-office
  (un test le refuse).
