# Avancement Rudder

## Étape en cours
Tranche M1 frontend **terminée** sur `feat/m1-frontend` (PR à ouvrir). Prochaine étape : tranche backend « champs entreprise manquants », puis commit 8 frontend.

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
- [x] Tranche M1 frontend (`feat/m1-frontend`) : client API typé depuis `backend/openapi.json`, session (jeton en mémoire, refresh unique), proxy Vite `/api` ; écrans E01, E02, E23–E26 (inscription, vérification, mot de passe), jauge zxcvbn (DEC-015), onboarding E03–E05 (`PATCH /entreprise`, `profil_complet`), consentement à la dictée E27 / E28, confidentialité E29 ; porte unique de la dictée `/devis/nouveau` et garde-fou d'erreur (correctif « Nouveau devis » sans effet quand le consentement était déjà donné). 59 tests Vitest ; parcours vérifiés dans Chromium contre l'API Docker. DEC-016, DEC-017.
- [x] US-44 : E12, E13 et D05 complétés (mention « Données personnelles » dans le PDF, encart « Information RGPD incluse » à l'envoi). Toutes les US V1 Must ont un écran, sauf US-45 (traitement automatique).

## Prochaine tâche
1. Pousser `feat/m1-frontend` et ouvrir la PR.
2. **Tranche backend « champs entreprise manquants »** : branche `feat/m1-entreprise-champs`, depuis `main`, après la fusion de la PR frontend. Plan court à valider avant de coder.
   1. **Migration `0004`** (le MPD n'est jamais modifié) :
      - `entreprise.code_ape` : nullable, format `^[0-9]{4}[A-Z]$`, contrainte CHECK ;
      - date de validité de la décennale : nullable, type `date` ;
      - GRANT par colonne pour `app_user` (champs modifiables via `PATCH /entreprise`) ; RLS et FORCE intacts.
   2. **Champs optionnels** : ils ne modifient pas le calcul de `profil_complet`.
   3. **Adresse de l'assureur** : vérifier qu'elle est stockée, relue par `GET /entreprise` et présente dans `snapshot_legal`.
   4. **`valider_devis`** (redéfini dans la migration) : `snapshot_legal` inclut le code APE, la date de validité de la décennale et l'adresse de l'assureur. Aucun test existant ne doit casser.
   5. **API** : `PATCH` et `GET /entreprise` exposent les nouveaux champs, avec validation Pydantic. Ajouter un indicateur calculé `decennale_expiree` (date passée) dans `GET /entreprise`. Il s'agit d'un **avertissement seulement, sans aucun blocage de validation**, à consigner dans une DEC.
   6. **Tests** : cycle des migrations, format APE refusé, date acceptée ou refusée, `profil_complet` inchangé, `snapshot_legal` contenant les champs, isolation RLS entre deux entreprises.
   7. **`backend/openapi.json`** régénéré (le test de fraîcheur doit passer).
   8. DECISIONS, AVANCEMENT et JOURNAL mis à jour.
3. **Commit 8 frontend** : réafficher le code APE (E03) et « Valable jusqu'au » (E04), masqués en attendant la tranche backend ; afficher l'avertissement `decennale_expiree`.

## Prérequis notés (décision du porteur de projet)
- **Retrait du consentement `TRAITEMENT_VOCAL_IA`** (RGPD art. 7.3) : obligatoire **avant M2 et avant les pilotes**. Aujourd'hui, E29 affiche « Retirer mon consentement » en « Bientôt » ; aucune route API n'existe.
- **Upload du logo** (US-04) : à faire **avant M6** (PDF). E03 affiche « Ajouter votre logo » en « Bientôt ».

## Points bloquants / à trancher
- **Maquette Figma, points ouverts** :
  - aucune variable ni aucun style ;
  - avatar « CL » de D10 en blanc sur menthe (conservé tel quel, décision du 2026-12-01) ;
  - état survol du primaire non dessiné ;
  - teintes ponctuelles à confirmer (doc 05 §2).
- **Longueur minimale du mot de passe, 10 ou 12 caractères** : la maquette E02 annonce 12, alors que le backend (`PASSWORD_MIN_LENGTH`) et le frontend appliquent 10. Décision attendue du porteur de projet ; le backend n'est pas modifié d'ici là.
- **Purge des audios (m8)** : E27 et E29 annoncent « effacés sous 7 jours ». La purge (m8, US-45) doit donc exister avant la première dictée réelle (M2).
- **Texte RGPD provisoire (RG_07)** : la mention « Données personnelles » et l'encart « Information RGPD incluse » (E12, E13, D05), ainsi que les textes d'information de E27 et E29, sont provisoires. Ils doivent être validés par un professionnel (juriste ou DPO) avant la mise en production.
- **`npm audit`** : 4 vulnérabilités modérées dans l'outillage de build (`minimatch` via `workbox-build`) ; à réévaluer à chaque mise à jour de `vite-plugin-pwa` (DEC-014).
- **Vérification visuelle du frontend** : le serveur Playwright MCP attend un Chrome système, absent de la machine (`npx playwright install chrome` pour l'activer). En attendant, les parcours sont vérifiés par un script Playwright hors dépôt, avec le Chromium déjà en cache.
- **Écrans sans US** : E06 et ses équivalents (gestion des accès), E07 / D02 (tableau de bord), E22 / D09 (planning).
- `docs/03_Architecture_et_Stack.md` indique « PostgreSQL 15+ » ; PostgreSQL 16 imposé par CLAUDE.md (doc non modifiée).
- Politiques `owner_access` non exercées en local (owner superutilisateur, DEC-011) : à valider sur une recette Scaleway.
