# Avancement Rudder

## Étape en cours
Étape 1 — M1 (Identité & Profil) : `feat/m1-auth` rebasée sur `main`, mise au niveau du socle, **en attente de la validation pytest complète** (pile Docker à relancer avec le nouveau compose).

## Fait
- [x] Étape 0 backend (PR #1 fusionnée) : docker-compose (PostgreSQL 16, MinIO + bucket `minio-init`, Mailpit, service `api` cloisonné), `init-roles.sh`, Alembic 0001 (MPD figé), un engine par rôle + `set_config(..., true)` fail-closed, `/health`, sondes S3/SMTP, ruff + mypy strict + pytest. Décisions DEC-001 à 003 et DEC-008 à 011.
- [x] Rebase de `feat/m1-auth` sur `main` : conflits `pyproject.toml` (union des dépendances), `uv.lock` (régénéré), `docs/DECISIONS.md` (DEC-001 à 011 dans l'ordre). Sauvegarde de l'état antérieur : branche `backup/feat-m1-auth-avant-rebase`.
- [x] M1 conforme à mypy strict, sans `cast()` ni `# type: ignore`.
- [x] Service `api` : variables M1 explicites (JWT, `IP_HASH_PEPPER`, SMTP vers `mailpit`, `MAIL_FROM_*`, `FRONTEND_URL`, `CORS_ORIGINS`) ; secrets lus depuis `.env` (`${VAR:?}`, `${SMTP_*?}` pouvant être vides pour Mailpit).

## En cours
- `feat/m1-auth` (non poussée) : migration `0002` `session_auth`, endpoints auth / profil entreprise / consentements RGPD, 45 tests M1, DEC-004 à DEC-007.
  Avant la mise à jour du compose : 106 tests sur 107 verts ; seul échec `test_bucket_local_accessible`, la pile Docker locale tournant encore avec l'ancien compose (pas de bucket).

## Prochaine tâche
1. Relancer la pile (`docker compose up -d --build`), puis `pytest` complet, `ruff check`, `mypy`.
2. Commit `docs: restaure la section Mémoire du projet` (CLAUDE.md).
3. Pousser `feat/m1-auth` et ouvrir la PR ; supprimer `backup/feat-m1-auth-avant-rebase` après validation.
4. Étape 0 frontend : Vite + React + TypeScript + Tailwind + `vite-plugin-pwa`, tokens de la charte (CLAUDE.md §1).

## Points bloquants / à trancher
- Logos : renommage `frontend/public/assests/` → `assets/` fait en local, non commité (CLAUDE.md indique `assets/`).
- `docs/03_Architecture_et_Stack.md` indique « PostgreSQL 15+ » ; PostgreSQL 16 imposé par CLAUDE.md (doc non modifiée).
- Politiques `owner_access` non exercées en local (owner superutilisateur, DEC-011) : à valider sur une recette Scaleway.
