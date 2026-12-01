# Journal Rudder

## 2026-12-01 — chore/socle-backend-cloture
- Fait : audit du socle sur `main` ; compose (healthchecks, `minio-init`, ports 127.0.0.1, service `api` avec seulement `DATABASE_URL_APP`/`_AUTH`), `init-roles.sh` sans mot de passe en dur, `Dockerfile` uv non-root, `storage.py` / `smtp.py` minimaux, mypy strict ; tests DELETE inter-tenant, non-fuite via pool d'une connexion, cloisonnement des rôles, `journal_administration`, cycle des migrations sur base jetable, MinIO/Mailpit/santé 503 : 62 tests verts.
- Décisions : DEC-008 (boto3), DEC-009 (`journal_administration` sans RLS), DEC-010 (Docker local / conteneur API), DEC-011 (owner superutilisateur en local uniquement).
- Constat : les versions locales non versionnées de ce journal et d'AVANCEMENT décrivaient un socle frontend (`chore/socle-frontend`) absent du dépôt ; réécrites d'après l'état réel.
- Reste : merge, rebase de `feat/m1-auth` (voir AVANCEMENT), Étape 0 frontend.
