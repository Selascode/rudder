# Avancement Rudder

## Étape en cours
Étape 0 frontend : branche `chore/socle-frontend` (logos, inventaire Figma, identité visuelle alignée sur la maquette, écrans manquants générés) ; init Vite non commencée.

## Fait
- [x] Étape 0 backend (PR #1 fusionnée) : docker-compose (PostgreSQL 16, MinIO + bucket `minio-init`, Mailpit, service `api` cloisonné), `init-roles.sh`, Alembic 0001 (MPD figé), un engine par rôle + `set_config(..., true)` fail-closed, `/health`, sondes S3/SMTP, ruff + mypy strict + pytest. Décisions DEC-001 à 003 et DEC-008 à 011.
- [x] Étape 1 M1 (PR #2 fusionnée) : migration `0002` `session_auth`, endpoints auth / profil entreprise / consentements RGPD, conformité mypy strict, variables M1 du service `api`. 107 tests verts. Décisions DEC-004 à 007.
- [x] Ménage Git : branches `backup/feat-m1-auth-avant-rebase` et `feat/m1-auth` supprimées (locale et remote).
- [x] Logos : `frontend/public/assests/` → `assets/` (`git mv`, historique conservé).
- [x] `docs/MAQUETTES.md` : inventaire des écrans Figma rattachés aux US, modules et étapes.
- [x] Maquette = vérité visuelle (DEC-012) : doc 05 réécrit (palette par rôle, typographie mobile et PC, rayons, tokens CSS), CLAUDE.md §1 aligné.
- [x] 21 écrans générés dans Figma : E23–E30, E10 bis 2 et 3 (mobile), D13–D20 (PC), B01–B03 (page `05 Back-office`). Couvrent US-01, 02, 16, 42, 43, 47 et 49.
- [x] US-44 : E12, E13 et D05 complétés (mention « Données personnelles » dans le PDF, encart « Information RGPD incluse » à l'envoi). Toutes les US V1 Must ont un écran, sauf US-45 (traitement automatique).

## Prochaine tâche
Init frontend : Vite + React + TypeScript + Tailwind + `vite-plugin-pwa`, avec les tokens du doc 05 §7.

## Points bloquants / à trancher
- **Maquette Figma, points ouverts** :
  - aucune variable ni aucun style ;
  - avatar « CL » de D10 en blanc sur menthe (conservé tel quel, décision du 2026-12-01) ;
  - état survol du primaire non dessiné ;
  - teintes ponctuelles à confirmer (doc 05 §2).
- **E24 / D14 « Recevoir un nouveau lien »** : M1 n'a pas d'endpoint de renvoi de l'email de vérification (DEC-006).
- **Logos** : le dépôt contient du PNG ; l'icône fait 400×400, alors que la PWA exige du 512×512. Source vectorielle à fournir.
- **Écrans sans US** : E06 et ses équivalents (gestion des accès), E07 / D02 (tableau de bord), E22 / D09 (planning).
- `docs/03_Architecture_et_Stack.md` indique « PostgreSQL 15+ » ; PostgreSQL 16 imposé par CLAUDE.md (doc non modifiée).
- Politiques `owner_access` non exercées en local (owner superutilisateur, DEC-011) : à valider sur une recette Scaleway.
- La branche `chore/socle-backend-cloture` (PR #1 fusionnée) existe encore, en local et sur le remote.
