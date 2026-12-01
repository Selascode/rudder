# Avancement Rudder

## Étape en cours
Étape 0 frontend : branche `chore/socle-frontend` (chemin des logos corrigé, inventaire des maquettes Figma fait) ; init Vite non commencée.

## Fait
- [x] Étape 0 backend (PR #1 fusionnée) : docker-compose (PostgreSQL 16, MinIO + bucket `minio-init`, Mailpit, service `api` cloisonné), `init-roles.sh`, Alembic 0001 (MPD figé), un engine par rôle + `set_config(..., true)` fail-closed, `/health`, sondes S3/SMTP, ruff + mypy strict + pytest. Décisions DEC-001 à 003 et DEC-008 à 011.
- [x] Étape 1 M1 (PR #2 fusionnée) : migration `0002` `session_auth`, endpoints auth / profil entreprise / consentements RGPD, conformité mypy strict, variables M1 du service `api`. 107 tests verts. Décisions DEC-004 à 007.
- [x] Ménage Git : branches `backup/feat-m1-auth-avant-rebase` et `feat/m1-auth` supprimées (locale et remote).
- [x] Logos : `frontend/public/assests/` → `assets/` (`git mv`, historique conservé).
- [x] `docs/MAQUETTES.md` : inventaire des écrans Figma (mobile E01–E22, PC D01–D12) rattachés aux US, modules et étapes ; écarts entre tokens et maquette.

## Prochaine tâche
Init frontend : Vite + React + TypeScript + Tailwind + `vite-plugin-pwa`, tokens de la charte (CLAUDE.md §1, doc 05 §6), après arbitrage des écarts ci-dessous.

## Points bloquants / à trancher
- **Écarts tokens / maquette** (`docs/MAQUETTES.md`, dernière section) :
  - aucune variable ni aucun style dans Figma ;
  - `#1F8A72` et `#566577` utilisés sans token ;
  - `--rudder-primary-hover` absent de la maquette ;
  - graisse ExtraBold utilisée, Regular jamais ;
  - tailles H1, H2 et corps différentes du doc ;
  - pas d'échelle de rayons dans le doc.
- **Logos** : le doc 05 exige des fichiers `.svg` (`logo-rudder-full.svg`, `logo-rudder-icon.svg`), alors que le dépôt et CLAUDE.md utilisent du `.png`. L'icône fait 400×400, insuffisant pour l'icône PWA en 512×512. La source `rudder-logo.JPG` est absente du dépôt.
- **Écrans sans US** : E06 et ses équivalents (gestion des accès), E07 / D02 (tableau de bord), E22 / D09 (planning).
- **US V1 Must sans écran** : US-16, US-44, US-45 et US-47. Partiellement couvertes : US-01, 02, 42, 43 et 49.
- **Révision guidée E10 bis** : les étapes 2 (Chantier) et 3 ne sont pas maquettées.
- `docs/03_Architecture_et_Stack.md` indique « PostgreSQL 15+ » ; PostgreSQL 16 imposé par CLAUDE.md (doc non modifiée).
- Politiques `owner_access` non exercées en local (owner superutilisateur, DEC-011) : à valider sur une recette Scaleway.
- La branche `chore/socle-backend-cloture` (PR #1 fusionnée) existe encore, en local et sur le remote.
