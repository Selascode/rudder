# Avancement Rudder

## Étape en cours
Étape 3 : M5 (devis) et M6 (documents), en 4 PR : 3a backend M5 (PR #12 fusionnée), 3b frontend M5, 3c logo (US-04), 3d M6. La 3b est faite sur `feat/m5-front` ; **point d'arrêt** : relecture par le porteur de projet, puis push et PR.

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
- [x] Tranche M1 frontend (`feat/m1-frontend`) : client API typé depuis `backend/openapi.json`, session (jeton en mémoire, refresh unique), proxy Vite `/api` ; écrans E01, E02, E23–E26 (inscription, vérification, mot de passe), jauge zxcvbn (DEC-015), onboarding E03–E05 (`PATCH /entreprise`, `profil_complet`), consentement à la dictée E27 / E28, confidentialité E29 ; porte unique de la dictée `/devis/nouveau` et garde-fou d'erreur (correctif « Nouveau devis » sans effet quand le consentement était déjà donné). 59 tests Vitest ; parcours vérifiés dans Chromium contre l'API Docker. DEC-016, DEC-017. PR #5 fusionnée.
- [x] Champs entreprise manquants (`feat/m1-entreprise-champs`) : migration `0004` (`code_ape`, `decennale_date_validite`, droits par colonne, `valider_devis` qui les fige dans `snapshot_legal`), `PATCH /entreprise` et `GET /me` (normalisation du code APE, date `AAAA-MM-JJ`, indicateur `decennale_expiree` sans blocage), `openapi.json` régénéré. 140 tests verts. DEC-018. PR #6 fusionnée.
- [x] Commit 8 frontend (`feat/m1-front-entreprise-champs`) : types régénérés ; code APE (E03, normalisé comme l'API) et « Valable jusqu'au » (E04, sélecteur de date natif) ; alerte d'attestation expirée sur E04 et sur l'accueil, sans blocage. Correctif : le bandeau bleu nuit manquait à l'en-tête d'onboarding (texte blanc sur fond clair). 72 tests Vitest ; parcours vérifiés dans Chromium contre l'API du dépôt.
- [x] Étape 2 backend M3/M4 (`feat/m3-m4-backend`) : `/prestations` (liste, recherche, création, lecture, modification, désactivation), `/clients` (liste, recherche, filtre par type, création avec chantier facultatif, fiche avec chantiers actifs, modification), `POST /clients/{id}/chantiers`, `PATCH /chantiers/{id}`. Aucune route DELETE. Prix en texte, `prix_a_confirmer` calculé. Contrats en lecture seule pour m5 (`m3_catalogue/contrat.py`, `m4_clients/contrat.py`) : dataclasses immuables, éléments actifs seulement. Aucune migration. 211 tests verts (71 nouveaux), quatre régressions volontaires détectées. DEC-019 à DEC-025.
- [x] Étape 2 frontend M3/M4 (`feat/m3-m4-frontend`) : composant unique `Bientot` et registre `frontend/src/bientot.ts` (DEC-026), éléments M1 masqués ou désactivés passés en « Bientôt » ; E16 (imports et catalogue type en « Bientôt »), E17, formulaire de prestation (création, modification, désactivation, réactivation) ; E18, E10 bis 1a (premier chantier facultatif), E19 réduite, formulaire de chantier ; liens depuis l'accueil. 143 tests Vitest (71 nouveaux), deux régressions volontaires détectées ; parcours vérifiés dans Chromium à 390 px contre l'API du dépôt. DEC-027.
- [x] Import du catalogue (US-23, `feat/m3-import-csv`) : `GET /catalogue/modele-csv`, `POST /catalogue/import-csv` (classeur `.xlsx`, ou CSV en Windows-1252 ou UTF-8, « ; » ou « , », libellés français, mise à jour par désignation, prix vide qui conserve le prix existant, rapport des lignes refusées) ; pagination (`decalage`) et filtre `actif` sur `GET /prestations`. Écran d'import, « Modèle » et « Rapport d'erreurs » sur E16 (rapport gardé sur l'appareil), « Afficher plus » sur E17. 254 tests pytest, 157 tests Vitest. DEC-028, DEC-029.
- [x] Étape 3a, backend M5 (`feat/m5-devis`) : moteur de calcul `Decimal` (remises de ligne et globale, ventilation de la TVA par taux, DEC-030) ; `/devis` : création manuelle depuis le catalogue ou en saisie libre (US-16), lignes et prix « À renseigner » (US-13, US-17, ajout au catalogue en 1 clic), client et chantier (US-15), blocages de validation annoncés, validation explicite et numéro sans trou (RG_01, RG_04), nouvelle version et duplication (RG_05, US-19), accepté / refusé (US-18), archivage et suppression (US-20), liste par dossier avec recherche et filtres (US-33). Contrat de lecture m1 (`m1_auth/contrat.py`). Migration `0005` : `creer_nouvelle_version` utilisable par app_user sans quitter le RLS (DEC-032). 309 tests pytest ; `check-rls` et `devis-compliance` OK. DEC-030 à DEC-032.
- [x] Étape 3b, frontend M5 (`feat/m5-front`) : liste des devis (recherche, filtres, « Afficher plus »), E30 (création depuis le catalogue, ligne libre, ajout à un devis existant), E10 (révision, lecture seule une fois validé, menu ⋮), E10 bis client et chantier, E10 bis ligne (prix « À renseigner », TVA, remise, ajout au catalogue), E11 (totaux du serveur, remise globale, blocages reliés à leur correction, validation explicite), E15 / E15 bis (réponse du client, nouvelle version, clôture). Accès depuis l'accueil, E28, la dictée et E19 ; carte « Mentions légales des devis » dans E05 ; routes `catalogue/import` rétablies (écrans protégés déclarés une seule fois). 208 tests Vitest (51 nouveaux), 12 régressions volontaires détectées ; parcours complet vérifié dans Chromium à 390 px contre l'API du dépôt. DEC-033.
- [x] US-44 : E12, E13 et D05 complétés (mention « Données personnelles » dans le PDF, encart « Information RGPD incluse » à l'envoi). Toutes les US V1 Must ont un écran, sauf US-45 (traitement automatique).

## Prochaine tâche
1. PR de `feat/m5-front` (3b) après relecture.
2. 3c logo (US-04), puis 3d M6 : PDF WeasyPrint figé sur S3, envoi par email, lien public, passage en ENVOYE.
3. Branche `docs/` séparée : ajout des docs 01, 03, 04, 06 et des stories manquantes de `docs/01` (US-03, US-22, US-34 ; DEC-025), contenu à valider par le porteur de projet.

## Prérequis notés (décision du porteur de projet)
- **Retrait du consentement `TRAITEMENT_VOCAL_IA`** (RGPD art. 7.3) : obligatoire **avant M2 et avant les pilotes**. Aujourd'hui, E29 affiche « Retirer mon consentement » en « Bientôt » ; aucune route API n'existe.
- **Upload du logo** (US-04) : à faire **avant M6** (PDF). E03 affiche « Ajouter votre logo » en « Bientôt ».

- **Recherche insensible aux accents** (DEC-023) : prérequis de M2 (recherche d'une prestation ou d'un client par la voix). La pagination est faite pour les prestations (DEC-029) ; la liste des clients reste limitée à 200.
- **Taille des requêtes au proxy** (DEC-028) : le fichier d'import est reçu en entier avant le contrôle des 1 Mo ; limiter la taille du corps des requêtes en recette Scaleway.
- **Migration `0005` à appliquer** sur toute base existante (`alembic upgrade head`) : sans elle, « Nouvelle version » échoue (DEC-032). Appliquée sur la base Docker locale.
- **Image Docker `api` à reconstruire** : nouvelles dépendances `python-multipart`, `openpyxl` et `defusedxml` (`docker compose up -d --build api`). Ne jamais définir `OPENPYXL_DEFUSEDXML=False` : l'API refuse alors de démarrer.
- **Type OpenAPI du prix en entrée** : `openapi.json` annonce `prix_unitaire_ht` en `number | string` (entrée de `PrixHT`), alors que l'API refuse les nombres. Le frontend envoie toujours du texte (testé) ; corriger le schéma exporté côté backend pour que les types générés l'imposent.
- **Conditions par devis** (DEC-033) : durée de validité, délai d'intervention, conditions de paiement et pénalités propres à un devis ne sont pas encore modifiables à l'écran (valeurs du profil) ; à ajouter avec M6, avant l'aperçu du PDF.
- **Montants en texte dans `PATCH /entreprise`** (DEC-020, RG_03) : `capital_social` et `taux_tva_defaut` acceptent encore un nombre JSON ; à aligner sur le type `PrixHT` (refus des nombres) avec le frontend M1.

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
- **Forme juridique hors liste** : une valeur enregistrée qui ne figure pas dans la liste de E03 (par exemple « EI » saisi par l'API) s'affiche vide et doit être re-sélectionnée. Ne se produit pas avec une saisie par l'interface.
- **Écarts de mise en page assumés (E03, E04)** : code APE sous la forme juridique et « Valable jusqu'au » sous le n° de contrat, au lieu de côte à côte : en demi-colonne à 390 px, la forme juridique et la date étaient tronquées.
- **Écrans sans US** : E06 et ses équivalents (gestion des accès), E07 / D02 (tableau de bord), E22 / D09 (planning).
- `docs/03_Architecture_et_Stack.md` indique « PostgreSQL 15+ » ; PostgreSQL 16 imposé par CLAUDE.md (doc non modifiée).
- Politiques `owner_access` non exercées en local (owner superutilisateur, DEC-011) : à valider sur une recette Scaleway.
