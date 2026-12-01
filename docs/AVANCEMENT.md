# Avancement Rudder

## Étape en cours
Étape 0 — Socle : **backend terminé** (branche `chore/socle-backend-cloture`, PR à fusionner) ; frontend à démarrer.

## Fait
- [x] Étape 0 backend : docker-compose (PostgreSQL 16, MinIO + bucket `minio-init`, Mailpit, service `api` cloisonné), `init-roles.sh`, Alembic 0001 (MPD figé), un engine par rôle + `set_config(..., true)` fail-closed, `/health`, sondes S3/SMTP, ruff + mypy strict + pytest (62 tests socle). Décisions DEC-001 à 003 et DEC-008 à 011.

## En cours
- `feat/m1-auth` (Étape 1, **non fusionnée**, basée sur l'ancien `main`) : migration `0002` `session_auth` + fonctions SECURITY DEFINER, endpoints auth / profil entreprise / consentements RGPD, 45 tests M1, décisions DEC-004 à DEC-007.

## Ordre prévu
1. Merge de `chore/socle-backend-cloture` sur `main`.
2. Rebase de `feat/m1-auth` sur `main`. Conflits attendus :
   - `docs/DECISIONS.md` (ajouts en fin de fichier : garder DEC-004 à 007 puis DEC-008 à 011) ;
   - `backend/pyproject.toml` / `uv.lock` (fusionner les dépendances puis `uv lock`).
3. Mises à niveau M1 imposées par le socle :
   - mypy strict s'applique au code M1 (migration `0002` : même garde `driver_connection is None` que `0001`) ;
   - service `api` du compose : ajouter explicitement les variables M1 (`JWT_SECRET_KEY`, `IP_HASH_PEPPER`, `REFRESH_COOKIE_SECURE`, `SMTP_*`, `MAIL_FROM_*`, `CORS_ORIGINS`) ;
   - `.env.example` : `IP_HASH_PEPPER`, `REFRESH_COOKIE_SECURE`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15`.
4. Relance des tests M1 + socle (`pytest`, `ruff check`, `mypy`) ; le test du cycle des migrations couvre alors `0002`.

## Prochaine tâche
Étape 0 frontend : Vite + React + TypeScript + Tailwind + `vite-plugin-pwa`, tokens de la charte (CLAUDE.md §1).

## Points bloquants / à trancher
- Logos dans `frontend/public/assests/` (faute de frappe) alors que CLAUDE.md indique `assets/` : à corriger à l'Étape 0 frontend.
- `docs/03_Architecture_et_Stack.md` indique « PostgreSQL 15+ » ; PostgreSQL 16 imposé par CLAUDE.md (doc non modifiée).
- Politiques `owner_access` non exercées en local (owner superutilisateur, DEC-011) : à valider sur une recette Scaleway.
