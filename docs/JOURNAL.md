# Journal Rudder

## 2026-12-01 — chore/socle-backend-cloture
- Fait : audit du socle sur `main` ; compose (healthchecks, `minio-init`, ports 127.0.0.1, service `api` avec seulement `DATABASE_URL_APP`/`_AUTH`), `init-roles.sh` sans mot de passe en dur, `Dockerfile` uv non-root, `storage.py` / `smtp.py` minimaux, mypy strict ; tests DELETE inter-tenant, non-fuite via pool d'une connexion, cloisonnement des rôles, `journal_administration`, cycle des migrations sur base jetable, MinIO/Mailpit/santé 503 : 62 tests verts.
- Décisions : DEC-008 (boto3), DEC-009 (`journal_administration` sans RLS), DEC-010 (Docker local / conteneur API), DEC-011 (owner superutilisateur en local uniquement).
- Constat : les versions locales non versionnées de ce journal et d'AVANCEMENT décrivaient un socle frontend (`chore/socle-frontend`) absent du dépôt ; réécrites d'après l'état réel.
- Reste : merge, rebase de `feat/m1-auth` (voir AVANCEMENT), Étape 0 frontend.

## 2026-12-01 — feat/m1-auth (rebase sur main)
- Fait : rebase sur `main` après fusion de la PR #1 (conflits `pyproject.toml`, `uv.lock` régénéré par `uv lock`, `DECISIONS.md` remis dans l'ordre) ; typage mypy strict du module (`RowMapping`, contrôle `isinstance` des scalaires issus de `text()`, `TypedDict` du cookie, aucun `cast`/`type: ignore`, y compris dans les tests du socle) ; service `api` alimenté en variables M1 depuis `.env` ; `.env.example` aux valeurs locales explicites.
- Décision : `SMTP_USER`/`SMTP_PASSWORD` en `${VAR?}` (obligatoires mais vides autorisés) car Mailpit fonctionne sans authentification ; `JWT_SECRET_KEY` et `IP_HASH_PEPPER` en `${VAR:?}` (non vides).
- Constat : la section « Mémoire du projet » de CLAUDE.md, jamais commitée, a été perdue lors d'un changement de branche ; reconstituée à l'identique, à recommiter.
- Reste : pytest complet après relance de la pile Docker, commit CLAUDE.md, PR.

## 2026-12-01 — feat/m1-auth (validation)
- Fait : pile Docker relancée avec le nouveau compose (api healthy, `/health` 200) ; `pytest` complet 107/107 (dont 45 M1 et cycle des migrations couvrant `0002`), `ruff check` et `mypy` propres ; section « Mémoire du projet » restaurée dans CLAUDE.md (identique à la version perdue).
- Reste : PR `feat/m1-auth`, puis Étape 0 frontend.

## 2026-12-01 — feat/m1-renvoi-verification
- Fait : migration `0003` (`renouveler_jeton_auth`, EXECUTE pour `auth_user` uniquement) ; route `POST /auth/resend-verification` ; tests d'invalidation de l'ancien lien, du délai de 60 s, et de la réponse identique (code et corps) pour un email inconnu, un compte vérifié, un compte clôturé, un renvoi trop rapproché et le cas normal. Régression volontaire (fonction sans invalidation) détectée par 2 tests, puis fonction restaurée. 110 tests verts, ruff et mypy propres.
- Décision : DEC-013 (`consomme_le` marque aussi un jeton invalidé par renvoi).
- Reste : la note E24 / D14 de `docs/MAQUETTES.md` est à mettre à jour sur la branche frontend ; un conflit sur AVANCEMENT et JOURNAL est attendu à la fusion avec `chore/socle-frontend`.
