# Avancement Rudder

## Étape en cours
Étape 0 frontend **terminée** (PR #4) : Vite + React + TypeScript, Tailwind v4 et tokens, PWA. Prochaine étape : tranche M1 frontend.

## Fait
- [x] Étape 0 backend (PR #1 fusionnée) : docker-compose (PostgreSQL 16, MinIO + bucket `minio-init`, Mailpit, service `api` cloisonné), `init-roles.sh`, Alembic 0001 (MPD figé), un engine par rôle + `set_config(..., true)` fail-closed, `/health`, sondes S3/SMTP, ruff + mypy strict + pytest. Décisions DEC-001 à 003 et DEC-008 à 011.
- [x] Renvoi de l'email de vérification (PR #3 fusionnée) : migration `0003` `renouveler_jeton_auth`, route `POST /auth/resend-verification` (réponse neutre, ancien lien invalidé, délai de 60 s). 110 tests verts. DEC-013.
- [x] Étape 1 M1 (PR #2 fusionnée) : migration `0002` `session_auth`, endpoints auth / profil entreprise / consentements RGPD, conformité mypy strict, variables M1 du service `api`. 107 tests verts. Décisions DEC-004 à 007.
- [x] Ménage Git : branches `backup/feat-m1-auth-avant-rebase` et `feat/m1-auth` supprimées (locale et remote).
- [x] Logos : `frontend/public/assests/` → `assets/` (`git mv`, historique conservé).
- [x] `docs/MAQUETTES.md` : inventaire des écrans Figma rattachés aux US, modules et étapes.
- [x] Maquette = vérité visuelle (DEC-012) : doc 05 réécrit (palette par rôle, typographie mobile et PC, rayons, tokens CSS), CLAUDE.md §1 aligné.
- [x] 21 écrans générés dans Figma : E23–E30, E10 bis 2 et 3 (mobile), D13–D20 (PC), B01–B03 (page `05 Back-office`). Couvrent US-01, 02, 16, 42, 43, 47 et 49.
- [x] Socle frontend : Vite 8 + React 19 + TypeScript 7, Tailwind v4 avec les tokens du doc 05 (palette restreinte à la charte), Plus Jakarta Sans auto-hébergée, PWA (manifeste, service worker uniquement dans le build, icônes générées depuis le SVG officiel). DEC-014.
- [x] Logos SVG officiels fournis (couleur passée au bleu nuit `#17243A`) ; chemins à jour dans CLAUDE.md et le doc 05.
- [x] US-44 : E12, E13 et D05 complétés (mention « Données personnelles » dans le PDF, encart « Information RGPD incluse » à l'envoi). Toutes les US V1 Must ont un écran, sauf US-45 (traitement automatique).

## Prochaine tâche
Tranche M1 frontend : écrans E01–E05 et E23–E29, branchés sur l'API M1 (TanStack Query, `openapi-typescript`, React Hook Form et Zod).

## Points bloquants / à trancher
- **Maquette Figma, points ouverts** :
  - aucune variable ni aucun style ;
  - avatar « CL » de D10 en blanc sur menthe (conservé tel quel, décision du 2026-12-01) ;
  - état survol du primaire non dessiné ;
  - teintes ponctuelles à confirmer (doc 05 §2).
- **Longueur minimale du mot de passe, 10 ou 12 caractères** : la maquette E02 annonce 12, alors que le backend (`PASSWORD_MIN_LENGTH`) et le frontend appliquent 10. Décision attendue du porteur de projet ; le backend n'est pas modifié d'ici là.
- **Texte RGPD provisoire (RG_07)** : la mention « Données personnelles » et l'encart « Information RGPD incluse » (E12, E13, D05) sont provisoires. Ils doivent être validés par un professionnel (juriste ou DPO) avant la mise en production.
- **`npm audit`** : 4 vulnérabilités modérées dans l'outillage de build (`minimatch` via `workbox-build`) ; à réévaluer à chaque mise à jour de `vite-plugin-pwa` (DEC-014).
- **Vérification visuelle du frontend** : le serveur Playwright attend un Chrome système, absent de la machine. Installer `chrome` (`npx playwright install chrome`) pour activer les captures automatiques.
- **Écrans sans US** : E06 et ses équivalents (gestion des accès), E07 / D02 (tableau de bord), E22 / D09 (planning).
- `docs/03_Architecture_et_Stack.md` indique « PostgreSQL 15+ » ; PostgreSQL 16 imposé par CLAUDE.md (doc non modifiée).
- Politiques `owner_access` non exercées en local (owner superutilisateur, DEC-011) : à valider sur une recette Scaleway.
