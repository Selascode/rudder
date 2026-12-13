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

## 2026-12-01 — chore/socle-frontend (ménage + inventaire Figma)
- Fait : PR #2 vérifiée dans `main` ; branches `backup/feat-m1-auth-avant-rebase` (`-D` autorisé : commits pré-rebase, contenu présent dans `main` d'après `git cherry` et `diff`) et `feat/m1-auth` supprimées ; logos `assests/` → `assets/` en `git mv` ; `docs/MAQUETTES.md` : 42 écrans finaux (30 mobiles, 12 PC, gabarit D00 exclu) rattachés aux US, modules et étapes, 6 frames à part (gabarit, variantes).
- Constats : Figma sans aucune variable ni style (valeurs en dur) ; logos PNG alors que le doc 05 demande du SVG ; 4 US V1 Must sans écran (US-16, US-44, US-45, US-47) ; écrans sans US (gestion des accès, tableau de bord, planning).
- Reste : arbitrage des écarts de tokens, puis init Vite / Tailwind / PWA.

## 2026-12-01 — chore/socle-frontend (maquette = vérité, écrans manquants)
- Fait : 21 écrans générés dans Figma en clonant les écrans existants. Ils couvrent l'authentification (E23–E26, D13–D16), le consentement à la dictée et son refus (E27, E28, D17, D18), la confidentialité (E29, D19), le devis sans dictée (E30, D20), les étapes 2 et 3 de la révision guidée, et le back-office B01–B03 sur la page `05 Back-office`. Vérifiés par capture et par contrôle structurel (Plus Jakarta Sans partout, aucune image raster). Doc 05 réécrit d'après les valeurs relevées par rôle ; CLAUDE.md §1 et MAQUETTES.md mis à jour.
- Décision : DEC-012 (la maquette fait foi).
- Constats : le fichier Figma n'a ni composant ni bibliothèque utilisable (bibliothèque d'équipe vide) ; textes alignés sur le backend M1 (mot de passe de 10 caractères minimum, liens valables 24 h et 1 h, sessions révoquées) et sur le MPD (statuts ACTIF / SUSPENDU / CLOTURE, acteurs du journal).
- Reste : US-44 (mention RGPD client), endpoint de renvoi de l'email de vérification, puis init Vite / Tailwind / PWA.

## 2026-12-01 — chore/socle-frontend (US-44 dans la maquette)
- Fait : doc 05 commité ; E12, E13 et D05 complétés pour US-44 (paragraphe « Données personnelles » dans le PDF : responsable, finalité, hébergement UE, conservation, droits, contact, CNIL ; encart « Information RGPD incluse » à l'envoi). Le champ « Message » est raccourci pour garder la mise en page.
- Décision : l'avatar « CL » de D10 est conservé tel quel, à la demande du porteur de projet.
- Reste : endpoint de renvoi de l'email de vérification (E24 / D14), init Vite / Tailwind / PWA.

## 2026-12-01 — feat/m1-renvoi-verification
- Fait : migration `0003` (`renouveler_jeton_auth`, EXECUTE pour `auth_user` uniquement) ; route `POST /auth/resend-verification` ; tests d'invalidation de l'ancien lien, du délai de 60 s, et de la réponse identique (code et corps) pour un email inconnu, un compte vérifié, un compte clôturé, un renvoi trop rapproché et le cas normal. Régression volontaire (fonction sans invalidation) détectée par 2 tests, puis fonction restaurée. 110 tests verts, ruff et mypy propres.
- Décision : DEC-013 (`consomme_le` marque aussi un jeton invalidé par renvoi).
- Reste : la note E24 / D14 de `docs/MAQUETTES.md` est à mettre à jour sur la branche frontend ; un conflit sur AVANCEMENT et JOURNAL est attendu à la fusion avec `chore/socle-frontend`.

## 2026-12-01 — chore/socle-frontend (init Vite / Tailwind / PWA)
- Fait : squelette Vite 8 + React 19 + TypeScript 7 ; Tailwind v4 avec les tokens du doc 05 §7 (palette par défaut désactivée : aucune couleur hors charte dans le CSS généré) ; Plus Jakarta Sans auto-hébergée ; PWA (manifeste, service worker uniquement dans le build, vérifié : aucun enregistrement en dev) ; icônes 64/192/512, maskable, Apple et favicon générées depuis le SVG officiel. `typecheck` et `build` passent ; précache de 34 fichiers (399 Ko).
- Décisions : DEC-014 (pile frontend) ; `fill` des SVG fournis passé de `#000000` à `#17243A` (couleur de la marque).
- Constats : le logo de la maquette Figma est une version simplifiée, le SVG officiel prévaut (doc 05 §1) ; pas de capture visuelle automatique possible (Chrome système absent).
- Reste : pousser les deux branches et ouvrir les PR, puis tranche M1 frontend.

## 2026-12-01 — chore/socle-frontend (fusion de main après la PR #3)
- Fait : `origin/main` fusionné dans la branche (pas de rebase sur un historique déjà poussé). Les conflits dans AVANCEMENT, JOURNAL et DECISIONS sont résolus en gardant les deux côtés : DEC-012, DEC-013 et DEC-014 dans l'ordre, journal chronologique, avancement mis à jour (PR #3 fusionnée).
- Reste : tranche M1 frontend.

## 2026-12-02 — feat/m1-frontend (jauge de robustesse)
- Fait : jauge zxcvbn-ts (dictionnaires commun et français, chargés à la demande dans un chunk exclu du précache) ; 4 niveaux colorés et un libellé `aria-live` ; aucune règle de complexité. Nouveau token `--rudder-success-strong`. 5 nouveaux tests (22 au total).
- Décision : DEC-015.
- Question ouverte : mot de passe de 10 ou 12 caractères minimum (maquette 12, backend 10), notée dans AVANCEMENT.

## 2026-12-02 — feat/m1-frontend (tranche M1 frontend)
- Fait : 8 commits. Export du schéma OpenAPI et test de fraîcheur ; client typé et session (refresh unique) ; composants de la charte (zones tactiles ≥ 48 px) ; E01, E02, E23, E24 ; jauge zxcvbn ; E25, E26 ; onboarding E03–E05 ; consentement à la dictée E27 / E28 et confidentialité E29. 53 tests Vitest. Parcours vérifiés contre la vraie API (inscription → Mailpit → vérification → connexion, réinitialisation avec révocation des sessions, `profil_complet`, consentement).
- Décisions : DEC-015 (zxcvbn), DEC-016 (TypeScript 5.9, proxy, session, routage). Côté porteur de projet : code APE et « Valable jusqu'au » à ajouter au backend (tranche suivante) ; RC Pro, multirisque et autres couvertures en « Bientôt ».
- Écarts avec la maquette : E23 « J'ai activé mon compte » au lieu de « Ouvrir ma messagerie » (`mailto:` ouvre un nouveau message, pas la boîte de réception) ; champs exigés par `profil_complet` ajoutés à E03–E05 ; logo entièrement blanc sur fond sombre (SVG monochrome).
- Reste : PR frontend, tranche backend « champs entreprise manquants », commit 8.

## 2026-12-02 — feat/m1-frontend (correctif « Nouveau devis »)
- Constat : reproduit dans Chromium. Avec un consentement à la dictée déjà actif, le clic sur « Nouveau devis » laissait l'URL sur `/accueil`, sans erreur dans la console ni sur le réseau (le gestionnaire ne faisait rien dans ce cas). Le compte de test avait reçu ce consentement lors de la vérification par l'API du commit 7, d'où E27 jamais affiché. Le test existant validait ce comportement.
- Fait : porte unique `/devis/nouveau` (E27 sans consentement, dictée provisoire sinon) ; E27 renvoie vers la porte si le consentement est actif et l'ouvre après acceptation ; états de chargement et d'erreur avec « Réessayer » sur E27, E29 et la porte ; `errorElement` racine (`PageErreur`). 59 tests, dont la régression (échoue sur l'ancien accueil). Parcours E27, E28, E29, « Autoriser » et panne simulée (503) vérifiés dans Chromium.
- Décision : DEC-017.

## 2026-12-02 — feat/m1-entreprise-champs
- Fait : migration `0004` (colonnes `code_ape` et `decennale_date_validite`, CHECK, droits par colonne pour `app_user`, `valider_devis` qui fige les deux champs dans `snapshot_legal`, downgrade qui restaure la fonction du MPD) ; API `PATCH /entreprise` et `GET /me` (normalisation du code APE, date ISO stricte, `decennale_expiree` calculé) ; `openapi.json` régénéré. 30 nouveaux tests, 140 au total ; deux régressions volontaires détectées (snapshot sans `code_ape`, expiration le jour même). `check-rls` : 5 points OK.
- Décision : DEC-018 (alerte sans blocage, saisie Insee normalisée).
- Constats : l'adresse de l'assureur était déjà stockée, relue et figée dans le snapshot (vérifié par test) ; aucune route `GET /entreprise`, l'entreprise se lit par `GET /me`. Outils de test des migrations mis en commun (`tests/outils_migrations.py`).
- Reste : PR, puis commit 8 frontend.

## 2026-12-02 — feat/m1-front-entreprise-champs (commit 8)
- Fait : `schema.d.ts` régénéré ; code APE sur E03 (normalisé comme l'API, facultatif) ; « Valable jusqu'au » sur E04 (date native, facultative) ; alerte d'attestation expirée sur E04 pendant la saisie (même règle que l'API, jour à Paris) et sur l'accueil (indicateur `decennale_expiree`), sans blocage. 13 nouveaux tests, 72 au total ; régressions volontaires détectées (code APE non normalisé, bandeau absent).
- Constat et correctif : l'en-tête d'onboarding n'avait pas de fond `bg-ink` depuis le commit 6 (titre blanc sur fond clair), visible pour la première fois en capture ; corrigé dans un commit séparé, avec un test.
- Écarts : code APE et date de validité en pleine largeur plutôt que côte à côte (troncature à 390 px).
- Vérifié dans Chromium contre l'API du dépôt (port 8001, le conteneur `api` précède 0004) : saisie refusée puis normalisée, date passée acceptée avec alerte, alerte et lien « Mettre à jour » sur l'accueil, disparition après une date future, valeurs relues.
- Reste : PR ; reconstruire l'image `api` (`docker compose up -d --build api`) pour tester par le port 8000.


## 2026-12-02 — feat/m3-m4-backend (étape 2, M3 et M4 minimaux)
- Fait : commit m3 (`/prestations`, contrat `trouver_prestation_active`, 36 tests) et commit m4 (`/clients`, `/clients/{id}/chantiers`, `/chantiers/{id}`, contrats `trouver_client_actif` et `trouver_chantier_actif`, 35 tests). Types partagés `PrixHT` et `TexteNonVide`, lecture des erreurs PostgreSQL et recherche « contient » dans `app/core`. `openapi.json` régénéré. 211 tests verts ; ruff et mypy stricts propres.
- Vérifié par les tests : isolation A/B en API (404, liste vide) et en base (lecture vide, UPDATE sans effet, INSERT au nom de A refusé, chantier rattaché au client de A refusé par la clé étrangère, DELETE refusé même sur ses propres lignes) ; validation (prix négatif, nombre JSON, unité ou type hors MPD, SIRET d'un particulier) ; doublons 409 ; création client + chantier tout ou rien ; devis validé intact après modification puis désactivation de sa prestation (scénario annulé).
- Régressions volontaires détectées : contrat m3 rendant une prestation inactive ; prix en nombre JSON accepté ; contrat m4 rendant un chantier désactivé ; PATCH client écrasant les champs non fournis.
- Décisions : DEC-019 à DEC-025. US-34 : même numérotation dans le document Tal Academy et `docs/01`, qui en omet trois stories (DEC-025).
- Reste : point d'arrêt (validation de l'API), PR, puis tranche frontend.

## 2026-12-03 — feat/m3-m4-frontend (étape 2, interface M3 et M4)
- Fait : 4 commits. `feat(ui)` : composant unique `Bientot` (bloc, bouton, pastille, texte) et registre `frontend/src/bientot.ts`, avec un test qui exige que chaque entrée soit utilisée ; masquages et boutons désactivés de M1 passés en « Bientôt » (E03, E04, E05, E08, E28, E29). `feat(m3-front)` : E16 (imports, catalogue type et métiers en « Bientôt »), E17 (recherche, prix « À renseigner »), création, modification, désactivation et réactivation d'une prestation, 409 sous la désignation. `feat(m4-front)` : E18 (regroupement par lettre, filtre Particuliers / Professionnels), E10 bis 1a (premier chantier « Adresse du client » ou ailleurs, SIRET pour les PRO), E19 réduite, ajout et modification de chantier ; liens « Catalogue de prix » et « Clients » sur l'accueil.
- Tests : 143 tests Vitest (71 nouveaux) : règles Zod (prix en texte, SIRET, chantier tout ou rien, champs vides envoyés à `null`), navigation par le routeur, chargement, erreur et « Réessayer », erreurs 409 et 422 sous le bon champ. Régressions volontaires détectées : SIRET envoyé pour un particulier, filtre de type non transmis à l'API.
- Vérifié dans Chromium à 390 px contre l'API du dépôt (port 8001) : prestation créée, modifiée et désactivée (réactivation couverte par les tests seulement) ; client créé avec e-mail invalide puis valide, chantier « Adresse du client », chantier « Cuisine » avec notes, e-mail vidé (NULL en base), client PRO avec SIRET sans espaces, filtre Professionnels. Aucun débordement horizontal sur les écrans M1, M3 et M4.
- Correctifs trouvés en capture : texte `sr-only` du badge qui élargissait E18 à 464 px (racine `Bientot` en `relative`, commit `fix(ui)` séparé) ; « E-mail » sur deux lignes dans E19 (tuiles verticales) ; U+202F invisible remplacée par U+00A0.
- Décision : DEC-027. Constat : l'OpenAPI annonce `prix_unitaire_ht` en `number | string` en entrée alors que l'API refuse les nombres (noté dans AVANCEMENT).
- Reste : PR, puis import CSV du catalogue (US-23).

## 2026-12-03 — feat/m3-import-csv (US-23, import CSV du catalogue)
- Arbitrages du porteur de projet : rapport gardé sur l'appareil (localStorage, Dexie non installé pour ne pas toucher au `package.json` de la vitrine), CSV seulement, prix vide qui conserve le prix existant, pagination incluse (recherche sans accents reportée avant M2).
- Fait : backend `import_csv.py` (encodages et séparateurs d'Excel, libellés français, prix en `Decimal`, doublons dans le fichier, limites), `INSERT … ON CONFLICT … WHERE actif DO UPDATE` avec `COALESCE` sur le prix, routes `/catalogue/modele-csv` et `/catalogue/import-csv`, `decalage` et `actif` sur `GET /prestations`. Frontend : écran d'import (non maquetté), ligne d'import active sur E16 avec « Modèle » et « Rapport d'erreurs », « Afficher plus » sur E17.
- Tests : 38 nouveaux tests pytest (249 au total, isolation A/B et devis validé intact compris) ; 13 nouveaux tests Vitest (156 au total). `check-rls` : 5 points OK. Régressions volontaires détectées : prix vide qui écrase, doublon du fichier accepté, rapport non rangé par entreprise, page suivante jamais proposée.
- Vérifié dans Chromium à 390 px contre l'API du dépôt : modèle téléchargé ; CSV Windows-1252 « ; » importé avec accents, « m² » et « 1 945,5 » ; 2 lignes refusées et rapport téléchargé ; ré-import en mise à jour ; rapport téléchargé depuis E16 ; 205 prestations importées puis « Afficher plus » ; `.xlsx` refusé avec la marche à suivre.
- Corrigé pendant la vérification : deux liens « Retour » sur l'écran d'import ; résultat affiché sous le formulaire, donc hors de l'écran ; libellé du bouton de rapport sur deux lignes.
- Décisions : DEC-028, DEC-029.

## 2026-12-03 — feat/m3-import-csv (import des classeurs Excel)
- Arbitrage revu par le porteur de projet : les fichiers `.xlsx` sont acceptés en plus du CSV (DEC-028 mis à jour).
- Fait : lecture de la première feuille avec `openpyxl` (lecture seule, valeurs calculées des formules) ; `defusedxml` obligatoire (sinon l'API ne démarre pas : l'option `OPENPYXL_DEFUSEDXML=False` le coupait sans bruit) ; archive limitée à 30 Mo décompressés ; nombres Excel convertis par `repr` puis `Decimal`, écart de représentation (`45.499999999999993`) ramené au centime ; `.xls` refusé. Écran : « Importer des tarifs », fichiers `.xlsx` et `.csv` acceptés ; rapport toujours en CSV.
- Tests : 5 nouveaux tests pytest (254), 1 nouveau test Vitest (157). Régressions volontaires détectées : `defusedxml` coupé, garde-fou de taille retiré, écart flottant non ramené au centime.
- Vérifié dans Chromium à 390 px : classeur avec ligne vide, seconde feuille, flottant bruité, prix en texte « 1 250,00 € » ; erreurs aux bons numéros de ligne ; `.xls` refusé.

## 2026-12-03 — feat/m5-devis (étape 3a, backend M5)
- Arbitrages du porteur de projet : découpage de l'étape 3 en 4 PR (3a backend M5, 3b frontend M5, 3c logo, 3d M6) ; remises de ligne et globale, la globale répartie entre les taux au prorata avec le reste d'arrondi sur la plus grosse base ; TVA calculée par taux ; liste fixe de taux à l'écran, toute valeur de 0 à 100 acceptée par l'API ; option B pour la migration 0005.
- Fait : `m5_devis` (calcul, schémas, accès SQL, service, routes `/devis`), contrat de lecture m1, `ajouter_prestation` au contrat m3 (US-17), `message_pg` pour remonter les refus des triggers en 409. Types du frontend régénérés.
- Bloquant levé : `creer_nouvelle_version()` du MPD échouait pour app_user (`FOR UPDATE` sur `dossier_devis` sans droit UPDATE) ; migration `0005` qui ne change que la ligne du verrou (DEC-032), appliquée sur la base Docker locale.
- Tests : 55 nouveaux tests pytest (309 au total) : calculs (arrondis, remises, multi-taux, 2,75 m²), transitions, numérotation avec 6 validations simultanées, refus sans numéro consommé, 4 nouvelles versions simultanées, isolation A/B par l'API et en base, migration aller-retour. Régressions volontaires détectées : arrondi bancaire, reste d'arrondi ignoré, TVA ligne par ligne, prix saisi sans lever « À renseigner », prix absent du catalogue remplacé par 0, blocages non vérifiés, franchise non imposée, totaux non recalculés. `check-rls` : 5 points OK ; `devis-compliance` : RG_01 à RG_05 OK (M2 et M6 hors périmètre).
- Décisions : DEC-030 à DEC-032.

## 2026-12-03 — feat/m5-front (étape 3b, frontend M5)
- Arbitrages du porteur de projet : pas d'éléments de dictée pour un devis manuel ; E10 bis comme pages d'édition, sans compteur d'étapes ; devis validé en lecture seule, « Aperçu et envoi » en « Bientôt » ; pastille « Validés » ajoutée à la liste ; bloquant levé par une carte « Mentions légales des devis » dans E05 (aucun écran ne saisissait le médiateur ni les pénalités, la validation d'un devis particulier était impossible).
- Fait : module `src/m5` (règles d'affichage en texte, requêtes, écrans liste, E30, E10, E10 bis client et ligne, E11, E15 / E15 bis) ; accès depuis l'accueil, E28, la dictée et E19 (`e28.*`, `e19.nouveau-devis` retirés du registre « Bientôt », 8 entrées M5 ajoutées) ; retour au devis après création d'un client ou d'un chantier, et au récapitulatif après E05 ou la fiche client ; routes : écrans protégés déclarés une fois pour `/app` et la racine (la route `catalogue/import`, perdue à la fusion de la vitrine, est rétablie : 6 tests rouges sur `main` repassent).
- Correctif trouvé par les tests : en franchise, modifier une ligne gardait son ancien taux (refusé par l'API) ; le taux est désormais ramené à 0. Mise en page corrigée après capture : barres d'actions de E10 validé et de E15 bis, total de la ligne.
- Tests : 208 tests Vitest (51 nouveaux). Régressions volontaires détectées (12) : prix vide envoyé à 0, quantité en nombre, taux non ramené à 0 en franchise, validation automatique, validation non verrouillée, lignes modifiables après validation, suppression sans confirmation, total affiché erroné, lien de blocage perdu, retour externe accepté, refus du catalogue traité en erreur (ligne en double au nouvel essai), route d'import perdue.
- Vérifié dans Chromium à 390 px contre l'API du dépôt : parcours complet (E28 → E30 → E10 → client → E11 bloqué → ligne → ligne libre ajoutée au catalogue → E05 → remise globale → validation → envoi simulé en base → accepté ; duplication → refus → nouvelle version), aucune largeur au-delà de 390 px. L'envoi simulé renseigne un `pdf_url` fictif sur des devis de comptes de test (M6 absent).
- Décision : DEC-033.


## 2026-12-03 — feat/m1-logo (étape 3c, logo de l'entreprise)
- Arbitrages du porteur de projet : ancien logo conservé sur S3 au remplacement (un devis validé fige sa clé, RG_05), « Retirer » n'efface que la référence ; format d'origine gardé (JPEG qualité 90) ; image servie par l'API, pas d'URL présignée.
- Fait : `m1_auth/logo.py` (signature PNG/JPEG, Pillow plafonné à 25 Mpx, orientation EXIF, 1200 px, réencodage sans EXIF, ICC ni texte), dépôt et lecture S3 dans `core/storage.py`, routes `PUT`, `GET`, `DELETE /entreprise/logo` (propriétaire pour écrire, équipe pour lire, 413 / 415 / 422 / 503), contrat `logo_entreprise(s, cle)` pour M6 (clé vérifiée contre le tenant, forme exacte). Frontend : carte logo de E03 (choix du fichier, contrôles immédiats, aperçu chargé avec la session, « Remplacer », « Retirer »), icône « téléverser ».
- Tests : 18 nouveaux tests pytest sur MinIO (327 au total) : métadonnées et données ajoutées retirées, SVG déguisé en PNG, GIF, fichier vide, trop lourd, bombe, tronqué, remplacement et retrait, collaborateur, sans jeton, stockage indisponible, isolation A/B (clé fournie par B ignorée, clé de A refusée par le contrat). 7 nouveaux tests Vitest (215). Régressions volontaires détectées : 10 backend (nettoyage des métadonnées, plafond de pixels, signature, orientation, réduction, poids, forme de la clé, propriétaire, retrait, lecture bornée), 7 frontend.
- Vérifié dans Chromium à 390 px contre l'API du dépôt : carte conforme à la maquette, refus d'un fichier de 2,2 Mo sans appel, logo Rudder déposé (aperçu 1200 × 302), présent après rechargement, focus clavier visible sur « Remplacer », retrait.
- Corrigé pendant la vérification : « Remplacer » portait l'icône d'export (flèche vers le bas) ; icône « téléverser » ajoutée.
- Décision : DEC-034. Reste : reconstruire l'image `api` (Pillow) après fusion ; purge S3 des logos à la clôture du compte.


## 2026-12-03 — feat/m6-documents (étape 3d-1, backend M6)
- Arbitrages du porteur de projet : 3d en 2 PR (backend puis E12/E13) ; PDF généré à la validation, rattrapé à la première demande ; lien public qui sert le PDF ; « Copier le lien » et « Partager le PDF » comptent comme envoi après confirmation ; bloquant levé par la migration 0006.
- Fait : `m6_documents` (rendu WeasyPrint et gabarit E12, polices intégrées, routes `GET /devis/{id}/pdf`, `GET /devis/{id}/apercu`, `POST /devis/{id}/envoyer`, `GET /public/devis/{jeton}`), contrat m5 (`devis_fige`, `enregistrer_pdf`, `marquer_envoye`), email avec pièce jointe, Reply-To et information RGPD (US-44), génération dans la validation m5. Compose : variables S3 et poivre du service `api` ; Dockerfile : Pango et HarfBuzz.
- Tests : 23 nouveaux tests pytest (350 au total) sur MinIO. Régressions volontaires détectées (13) : chargeur anti-SSRF, HMAC, marge d'expiration, passage en ENVOYE, trace et révocation à l'échec, mentions RGPD, indemnité B2B, rétractation, art. 293 B, snapshot relu en float, autoescape, garde du PDF déjà posé. 4 survivaient au premier passage : tests renforcés. `check-rls` et `devis-compliance` (RG_07) OK.
- Vérifié de bout en bout (API locale, MinIO et Mailpit) : validation et PDF en 0,2 s, envoi par email (« Studio Lemoine via Rudder », Reply-To de l'artisan, pièce jointe), lien public identique et non indexé ; image Docker construite et rendu dans le conteneur.
- Corrigé pendant la vérification : séparateur de milliers invisible (espace fine), IBAN collé aux conditions de paiement, ventilation de TVA triée par taux décroissant.
- Décisions : DEC-035, DEC-036.

## 2026-12-03 — feat/m6-front (étape 3d-2, E12 / E13)
- Arbitrage du porteur de projet : texte prérempli de E13 fourni par une route backend (`GET /devis/{id}/envoi`), plutôt que recomposé à l'écran.
- Fait : backend : route de prérempli et règle `envoyable` partagée avec l'envoi, 1 test pytest (351 au total) ; image `api` reconstruite. Frontend : module `src/m6` (requêtes, partage, E12 aperçu isolé et « PDF complet », E13 email, lien copié, PDF partagé ou téléchargé, avec confirmation), bouton « Aperçu et envoi » de E10 actif, `e10.apercu-envoi` retiré du registre « Bientôt », icônes œil et lien, champ `ZoneTexte`.
- Tests : 19 nouveaux tests Vitest (234 au total). Régressions volontaires détectées (11 sur 12) : scripts dans l'iframe, CSP du srcdoc, lien sans confirmation, partage annulé compté, copie supposée réussie, envoi d'un devis accepté, valeurs saisies ignorées, AbortError confondue, URL jamais libérée, partage avant PDF prêt, entrée « Bientôt » oubliée ; l'adresse non nettoyée survit (le champ email du navigateur retire déjà les espaces).
- Vérifié dans Chromium à 390 px contre l'API Docker : E10 → E12 (aperçu, PDF complet) → E13 → lien créé, copié, consultable (200, PDF) → devis « Envoyé » → renvoi par email reçu dans Mailpit (Reply-To, pièce jointe, message modifié). Aucune largeur au-delà de 390 px.
- Corrigé pendant la vérification : « Envoyer le devis » débordait de la barre ; vide sous l'aperçu (hauteur de la fenêtre au lieu du contenu) ; confirmation cachée sous la barre du bas (défilement et focus ajoutés) ; image `api` antérieure à la nouvelle route (404).
- Décision : DEC-037.

## 2026-12-03 — docs/specs-v1 (documentation de référence)
- Arbitrages du porteur de projet pour la suite : prérequis avant M2 (4a), puis M2 backend, M2 frontend et purge M8 ; simulateur IA local, fournisseur choisi plus tard ; cette PR de documentation en parallèle.
- Fait : `docs/01`, `03`, `04` et `06` versionnés tels que fournis. `docs/01` complété depuis le document « Tal academy », qui fait foi (DEC-025) : US-03 (V2), US-22 (V2), US-34 (V1 Should) ajoutées ; énoncés de US-21 et US-33 recopiés à la place des renvois (US-33 s'intitule « Liste de mes devis » dans la source).
- À valider par le porteur de projet : le contenu de ces stories. Écart connu non corrigé : `docs/03` annonce PostgreSQL 15+ (16 imposé par CLAUDE.md).

## 2026-12-03 — feat/m1-retrait-consentement (étape 4a, prérequis de M2)
- Arbitrage du porteur de projet : normalisation par une fonction SQL maison plutôt que l'extension `unaccent`.
- Fait : route de retrait du consentement à la dictée et E29 (« Retirer mon consentement » avec confirmation, « Retirée le … », `e29.retrait-consentement` retiré du registre « Bientôt ») ; migration `0007` (`normaliser_recherche`, index trigrammes) appliquée sur la base Docker locale ; recherches des prestations, clients et devis insensibles aux accents.
- Tests : 7 nouveaux tests pytest (358 au total : retrait, double retrait, CGU non retirables, isolation A/B, « electricite » / « main-d'oeuvre » / « helene dupre », jokers, migration aller-retour) ; 2 nouveaux tests Vitest (236). Régressions volontaires détectées (8) : retrait de tous les types, 409 absent, m3, m4 et m5 sensibles aux accents, œ non traité, retrait sans confirmation, cache non mis à jour.
- Vérifié dans Chromium à 390 px (API de la branche) : consentement donné, retiré après confirmation, dictée renvoyée vers E27.
- Point relevé pour M2 : `trg_vocal_consentement` (MPD) ne vérifie pas `TRAITEMENT_VOCAL_IA`.
- Décision : DEC-038.

## 2026-12-03 — feat/m2-ia (étape 4b, M2 backend)
- Arbitrages du porteur de projet : file par une fonction dédiée sous `app_user` (plutôt que `backoffice_user`) ; consentement à l'IA exigé pour le vocal et l'écrit ; notifications (US-11) et signalement (US-12) reportés.
- Fait : migration `0008` (`reclamer_demande()`) appliquée sur la base Docker locale ; routes `/demandes` (dépôt idempotent, suivi, « Réessayer ») ; worker et simulateur ; contrats m1 (`consentement_ia_actif`), m3 (`contexte_extraction` sans prix, `rapprocher`) et m5 (`creer_brouillon_ia`, `devis_des_demandes`) ; service Docker `worker` (profil `ia`, `app_user` seul) ; `openapi.json` et types frontend régénérés.
- Tests : 27 nouveaux tests pytest (385 au total) : parcours écrit et vocal jusqu'au brouillon A_VALIDER, idempotence (rejeu, envois simultanés, un seul objet S3), contenus refusés (415, 413, 422), consentement absent ou retiré, aucun prix venu de l'IA (prix cités, autre entreprise, référence ambiguë), erreurs puis « Réessayer », reprise après arrêt du worker, deux workers, isolation A/B, migration aller-retour, conteneur `worker` sans `auth_user`. 15 régressions volontaires détectées (dont rapprochement ignoré, consentement non revérifié, rétention 30 jours, garde de statut retirée).
- Vérifié sur la pile Docker (API et worker) : saisie écrite et vocal jusqu'au brouillon aux prix du catalogue, rejeu 200, panne simulée puis « Réessayer ».
- Audits `check-rls` et `devis-compliance` : conformes ; risque résiduel noté (l'API peut appeler `reclamer_demande()`, identifiants seulement).
- Décision : DEC-039.

## 2026-12-03 — feat/m2-front (étape 4c, M2 frontend)
- Arbitrages du porteur de projet : hors-ligne « pendant l'usage » (ouverture hors-ligne reportée) ; dictées à suivre dans un bandeau de la liste des devis ; dictées non envoyées effacées à la déconnexion, après avertissement.
- Fait : module `src/m2` (file Dexie et synchronisation, enregistreur MediaRecorder, E08 / E09, suivi, écran « Dictées », bandeau) ; synchronisation lancée dans les écrans protégés et au retour du réseau ; avertissement de déconnexion sur l'accueil, file vidée par la session ; `e08.capture-vocale` retiré du registre « Bientôt ». Backend : `TEXTE_MAX_CARACTERES` passé de 5 000 à 2 000 (compteur de E09), `openapi.json` régénéré.
- Tests : 34 nouveaux tests Vitest (270 au total) et test pytest de la limite (385 au total). 13 régressions volontaires détectées : arrêt à la première coupure, 403 traité comme temporaire, capture non effacée, passes simultanées, navigation après envoi automatique, avertissement de déconnexion, file non vidée, erreurs suivies sans limite, durée nulle, micro non libéré, lien de consentement, retour du réseau ignoré, étapes fausses.
- Vérifié dans Chromium à 390 px contre l'API et le worker Docker (micro simulé) : dictée vocale et saisie écrite jusqu'au brouillon, panne simulée et « Réessayer », saisie hors-ligne « En attente d'envoi », bandeau et liste, envoi au retour du réseau, avertissement puis file vide après déconnexion. Aucune largeur au-delà de 390 px.
- Corrigé pendant la vérification : rien côté application ; setup de test adapté (Blob de jsdom perdu par le clonage de fake-indexeddb).
- Décision : DEC-040.

## 2026-12-03 — feat/m8-purge (étape 4d, purge RGPD M8)
- Arbitrages du porteur de projet : saisies écrites effacées comme les transcriptions (migration `0009`) ; dictée en erreur gardée jusqu'à l'échéance de 7 jours pour permettre « Réessayer » (le commentaire du MPD l'effaçait tout de suite). Demande associée : ouverture de l'application sans réseau, traitée ensuite en 4e.
- Fait : migration `0009` appliquée sur la base Docker locale ; module `m8_jobs` (`purge.py`, `__main__.py`) ; contrats m2 (`contenus_conserves`, `effacer_contenu`, `cles_audio_referencees`) et m5 (`devis_clos_des_demandes`) ; liste et suppression S3 dans `storage.py` ; service Docker `purge` (profil `jobs`, `backoffice_user` seul) ; échéance posée aussi sur les saisies écrites ; « Réessayer » refusé (409) et message du worker clair une fois le contenu effacé.
- Tests : 19 nouveaux tests pytest (404 au total) : règle de conservation, brouillon gardé puis devis validé effacé, archivé, brouillon supprimé, échéance, erreur gardée 7 jours puis « Réessayer » refusé, écrit effacé avant traitement, échec S3 sans marquage, purge concurrente, orphelins et délai de garde, journal sans contenu, conteneur et configuration sans `app_user`, migration aller-retour avec descente refusée. 13 régressions volontaires détectées (dont échéance ignorée, erreur effacée tout de suite, échec S3 marqué effacé, audio cité pris pour orphelin, archivage ignoré, une seule page traitée).
- Vérifié sur la pile Docker : image reconstruite, `docker compose --profile jobs run --rm purge python -m app.modules.m8_jobs --une-fois` se connecte sous `backoffice_user`, liste le bucket ; rien à effacer dans les données locales (toutes récentes ou à relire).
- Décision : DEC-041.

## 2026-12-03 — feat/m2-hors-ligne (étape 4e, ouverture sans réseau)
- Arbitrages du porteur de projet : hors ligne, la dictée seulement (accueil, capture, liste des dictées) ; les dictées d'un autre compte sont effacées, avec un avertissement sur l'écran de connexion.
- Fait : `auth/sessionConnue.ts` (marqueur non secret, identité lue dans le jeton) ; état de session `hors-ligne` (refresh manqué faute de réseau ou sur 5xx, compte connu), nouvel essai au retour du réseau et toutes les 30 s ; `RouteProtegee` : bandeau et écran « Indisponible hors ligne » ; accueil, « Nouveau devis » et liste des dictées sans appel au serveur ; captures attribuées à leur auteur, envoi seulement sous ce compte ; avertissement sur E01 ; déconnexion qui oublie le compte.
- Bug préexistant trouvé à la vérification : le service worker s'activait sans rien précacher (Workbox « add-to-cache-list-conflicting-entries » : icônes listées deux fois). `includeAssets` retiré, `includeManifestIcons: false`, garde-fou `scripts/verifier-precache.mjs` dans `npm run build`.
- Tests : 16 nouveaux tests Vitest (286 au total). 17 régressions volontaires détectées : refus traité en hors-ligne, 5xx traité en refus, tous les écrans ouverts, retour du réseau ignoré, pas de relance, envoi sans jeton, dictées d'un autre compte envoyées, capture sans auteur, compte gardé à la déconnexion, consentement non retenu, dictée sans consentement, prénom absent, chargement infini, avertissement absent, prénom hérité par un autre compte, pas de synchro une fois connecté, doublon de précache (script).
- Vérifié dans Chromium à 390 px sur le build de production (aperçu, API et worker Docker) : en mode avion, application fermée puis rouverte, « Bonjour Camille » et bandeau, écran indisponible, dictée écrite « En attente d'envoi », liste des dictées ; réseau revenu : reconnexion, envoi, demande PRET avec son brouillon.
- Décision : DEC-042.

## 2026-12-04 — docs/m1-mot-de-passe-10 (longueur du mot de passe)
- Arbitrage du porteur de projet : 10 caractères minimum.
- Vérifié : `PASSWORD_MIN_LENGTH = 10`, `openapi.json` (`minLength: 10` à l'inscription et à la réinitialisation), schéma Zod, jauge et sous-titre de E26 à 10 ; aucun « 12 caractères » dans le dépôt hors de la question ouverte, retirée d'AVANCEMENT. Aucun code modifié.
- Reste : maquette Figma E02 à corriger (12 → 10), non modifiée ici.
- Décision : DEC-043.

## 2026-12-04 — feat/m2-fournisseurs (fournisseurs d'IA modulaires)
- Arbitrages du porteur de projet : 3 adaptateurs (simulateur, compatible OpenAI, whisper.cpp), modèles locaux en profil compose `ia-local`, Scaleway Generative APIs par défaut en recette ; hors UE « non précisé » : refusé hors développement, point laissé ouvert.
- Fait : `fournisseurs.py` devenu le paquet `fournisseurs/` (mêmes noms exportés ; worker, rapprochement m3 et brouillon m5 inchangés) ; registre et contrôle de configuration ; client httpx commun ; schéma de sortie sans prix calqué sur `LigneExtraite` ; catalogue transmis champ par champ ; worker arrêté (code 2) sur configuration invalide. Compose : variables IA au seul worker, services `ollama` et `whisper` (images figées, sans port).
- Tests : 178 nouveaux (582 au total), sans aucun appel réseau (`httpx.MockTransport`) : contrat commun à tous les adaptateurs, pannes passagères bornées, refus non relancés, délai par tentative, réponses inexploitables, RG_02, journal sans contenu ni clé, 24 configurations refusées, bout en bout du worker. 31 régressions volontaires détectées sur 32 (JSON invalide changé en `{}` : rejeté ensuite à l'identique). Une régression a révélé que le contrôle des logs lisait la phase de nettoyage : corrigé.
- Vérifié hors Docker : worker refusé avec message clair (code 2), démarrage annoncé sans secret. Pendant ce démarrage, une demande ECRIT de la base de développement a été réclamée puis abandonnée (hôte `ollama` injoignable, rien envoyé) : reprise automatique après le bail.
- Image `rudder-api:local` reconstruite : dans le conteneur `worker`, configuration hors UE en production refusée (code 2, clé non affichée), httpx présent. Non fait : IA locale non essayée (Ollama et whisper.cpp non téléchargés, disque presque plein au moment des essais).
- Ajouté à la demande du porteur de projet : prérequis avant toute vraie clé en recette (DPA du fournisseur vérifié, Whisper testé sur 10 vocaux de test sans données clients) ; règle CLAUDE.md : aucun démarrage du worker en local contre la base de développement, base jetable pour ces essais.
- Décision : DEC-044.

## 2026-12-04 — feat/m5-conditions (conditions propres à un devis)
- Arbitrages du porteur de projet : carte dans E11 et page dédiée, durée de validité par devis seulement, blocage des pénalités toujours vers E05.
- Constat : base (MPD), PATCH et gabarit PDF géraient déjà les conditions par devis et le repli sur le profil ; manquaient l'écran, les bornes et les tests.
- Fait : backend, `TexteCondition` (1 000 caractères, vide refusé) sur les 4 textes de `DevisUpdate`, `openapi.json` régénéré (types TS inchangés). Frontend, page `/devis/:id/conditions` (React Hook Form + Zod, un seul PATCH, retour au récapitulatif), carte « Conditions du devis » dans E11 (badge « Profil » pour une valeur reprise), résumé figé dans E10 validé, redirection vers le devis si la page est ouverte sur un devis validé.
- Tests : `test_m5_conditions.py` (16 cas, dont validation figée, profil modifié ensuite, nouvelle version, duplication, bornes, isolation A/B) et un test du PDF (599 au total) ; 8 Vitest (294 au total). Régressions volontaires : backend 4/4 (une borne lue dans la constante a d'abord survécu, borne écrite en dur dans le test) ; frontend 15/16, la survivante révélant un préremplissage redondant, retiré. Vérifié au navigateur avec une API simulée (390 px).
- E05 corrigé à la demande du porteur de projet : un texte libre du profil était rapproché d'un choix (tout texte contenant « réception » devenait « Paiement à réception ») ou bloqué (« Autre » n'acceptait qu'un nombre de jours). « Autre » accepte désormais un nombre ou un texte, conservé tel quel ; reconnaissance des seuls textes écrits par l'application. 1 test d'écran de plus et 2 tests unitaires étendus (295 Vitest) ; 6 régressions volontaires détectées sur 7 (la 7e, un `trim` sans effet car l'API retire déjà les espaces, a été retirée). Vérifié avec l'API réelle sur un compte d'essai.
- Inscription vérifiée avant la PR : test E02 (un échec isolé pendant une suite complète) vert sur 7 passes, dont 3 suites en parallèle, cause non reproduite ; parcours réel au navigateur (formulaire, refus d'un mot de passe de 9 caractères à l'écran et par l'API, email reçu dans Mailpit, lien de vérification, connexion vers l'onboarding). Deux comptes `inscription-…@rudder-tests.example.com` créés dans la base de développement.
- Décision : DEC-045.

## 2026-12-04 — feat/m7-backoffice (tranche 7a : API du back-office)
- Arbitrages du porteur de projet : comptes d'équipe propres avec TOTP obligatoire, application séparée (écrans B01 à B03 en 7b), socle US-48 pour les métriques, verrou SQL du contenu en migration 0010.
- Fait : migration 0010 (`membre_equipe` en RLS forcée, lecture par colonne de `backoffice_user`, fonctions de purge et `comptes_en_attente`, auteur obligatoire dans le journal) ; contrats m1 (`contrat_backoffice` : compte pilote, jeton d'activation, abonnement, logo, liste), m2, m3 (import pour un pilote, nombre de prestations) et m5 (statistiques) ; module m7 (connexion mot de passe + TOTP, pilotes, invitation, logo, catalogue, abonnement, journal et export CSV, métriques) ; `m7_backoffice.app` et service compose `backoffice` ; outil `membres` (création, désactivation). Frontend : porte « conditions » à la première connexion (`/conditions`), textes d'invitation sur E26.
- Tests : `test_m7_backoffice.py` (59 cas : vecteurs RFC 6238, rejeu, membre désactivé, jetons cloisonnés, API publique en 404 sur chaque route `/admin`, onboarding complet jusqu'aux consentements, catalogue cloisonné entre deux pilotes, suspension → validation m5 refusée (aussi en SQL) → réactivation, atomicité action + journal, métriques et réponses sans contenu sentinelle, droits SQL de `app_user`, `auth_user` et `backoffice_user`) ; tests compose du conteneur ; outils de test passés au rôle owner pour le contenu (660 pytest). Vitest : 7 nouveaux, mocks de 4 fichiers complétés par des CGU signées (302). `/check-rls` : tout OK.
- Régressions volontaires : 8 backend (journal retiré, rejeu TOTP, routes admin montées dans l'API publique, contenu lu par les métriques, secret public accepté ; en SQL : `app_user` qui change l'abonnement, `backoffice_user` qui lit un nom de client, `app_user` qui lit le journal) et 4 frontend, toutes détectées ; droits rétablis et vérifiés ensuite.
- Vérifié : app du back-office lancée hors Docker sur un port local (santé OK sous `backoffice_user`, `/admin/moi` en 401, `/me` absent), refus de démarrer sans `BACKOFFICE_JWT_SECRET`. Conteneur non lancé : le secret n'est pas encore dans le `.env` local. Correctif d'outil de test : l'extraction du jeton des emails gardait `&invitation=1`.
- Décision : DEC-046.

## 2026-12-04 — feat/m7-backoffice-front (tranche 7b : écrans du back-office)
- Arbitrages du porteur de projet : usage US-48 dans la fiche du pilote (B01), champs de la maquette en B02 (le reste en onboarding E03–E05), jeton d'équipe en mémoire, config Vite séparée.
- Fait : `vite.backoffice.config.ts` et `frontend/backoffice/index.html` ; script `export_openapi_backoffice.py` et types `src/backoffice/api/schema.d.ts` ; client (jeton en mémoire, 401 → fin de session sauf sur la connexion), session (expiration à 30 min) ; écrans connexion (sans maquette), B01, B02, B03 ; icônes cloche, paramètres, image, sortie, info ; 8 entrées « Bientôt » (écrans `B` acceptés par le test du registre).
- Tests : 36 Vitest (libellés et formats sans flottant, session et client, accès et connexion, B01, B02 avec erreurs 422 imbriquées et 409, B03 avec pagination et export) ; pytest : `openapi-backoffice.json` à jour et chemins disjoints de l'API publique (662). 6 régressions volontaires détectées (401 de connexion qui ferme la session, erreurs imbriquées ignorées, frise « Onboardé » toujours faite, code TOTP conservé après échec, recherche masquée au lieu de « Bientôt », pas d'expiration à 30 min).
- Vérifié : parcours complet dans Chromium à 1440 px (connexion TOTP, création d'un pilote avec logo, import de catalogue refusé lisiblement, suspension avec motif, journal) contre l'API du back-office lancée sur une base jetable, supprimée ensuite. Corrigé pendant l'essai : chemin du script en dev (alias `/src`), libellés de la barre latérale qui passaient à la ligne, segment vert de la frise vers « Suspendu ».
- Décision : DEC-047.

## 2026-12-04 — feat/m2-ia-locale (IA locale fonctionnelle)
- Demande du porteur de projet : une IA locale utilisable pour les essais. US-11 et US-12 mises en attente, arbitrages déjà faits (voir AVANCEMENT).
- Fait : whisper.cpp (modèle `small`, téléchargé sur la machine puis copié dans le volume : 60 Ko/s depuis le conteneur) publié sur 127.0.0.1:8090 ; `scripts/worker_ia_locale.sh` (worker hors Docker, Ollama `qwen2.5:7b` de la machine, contrôles préalables, `--verifier`) ; consigne d'extraction renforcée ; rapprochement par désignation exacte quand la référence manque ; `.env.example` (`WHISPER_PORT`).
- Constat du premier essai réel (avant correction) : « meuble vasque » rattaché à « prise », « démontage de la cuisine » à « gravats », plinthe et hotte oubliées, objet vide ; ensuite, « Évacuation des gravats » recopiée sans référence.
- Tests : `test_ia_locale.py` à la demande (`RUDDER_IA_LOCALE=1`) : saisie écrite et dictée vocale (voix de synthèse piper, 19 Ko) jusqu'au devis « À valider », invariants RG_01 et RG_02, prestations retrouvées ; 2 passent, deux fois de suite (environ 1 min). Test unitaire du rapprochement par désignation ; garde-fou compose resserré (whisper sur 127.0.0.1 seulement). 663 pytest. Régressions volontaires : ancienne consigne (2 essais réels en échec), rapprochement retiré (test unitaire et essai réel en échec), port publié sur toutes les interfaces (garde-fou en échec).
- Mesures sur processeur : transcription 2,5 s pour 8 s d'audio, extraction 30 à 90 s.
- Décision : DEC-048.

## 2026-12-04 — feat/m2-ia-locale (client et adresse cités, mots déformés)
- Retour de l'essai du porteur de projet : transcription « Pause de 20 mètres carrés de Carlogges pour M. … » ; il demande que l'IA distingue les champs (noms…) et corrige d'elle-même les termes mal transcrits. Arbitrages : nom du client, adresse du chantier et type de client ; rattachement seulement si sûr ; stockage sur la demande, purgé.
- Fait : migration `0011` (colonnes sur `demande_source`, `effacer_dictee()` étendue) ; schéma et consigne de l'IA ; `m4.client_au_nom` (nom exact, fiche unique) ; m5 accepte le client au brouillon ; amorce whisper.cpp (essai : « Pause » → « Pose ») ; E10 bis 1 et 2 d'après la maquette (37-2, 81-2), formulaires client et chantier préremplis.
- Essai Ollama sur des phrases déformées : « Carlogges », « plainte », « gras-vas » rapportés au catalogue, SCI reconnue comme PRO.
- Tests : 674 pytest, 341 Vitest, 3 essais réels passent (2 min 40). Régressions volontaires détectées : nom ambigu rattaché, civilité comptée, éléments cités écrits après la purge, amorce non transmise, fiche non préremplie, recherche non amorcée.
- Incident : `ruff format` sur `alembic/` avait reformaté 0010 (déjà fusionnée), restaurée telle quelle ; seule 0011 est formatée.
- Décision : DEC-049.

## 2026-12-05 — feat/parcours-telephone (remarques, antisèche, téléphone, révision guidée)
- Demande du porteur de projet : accueil complet, IA éprouvée sur des dictées d'artisans, antisèche pendant le vocal, essai ce soir sur téléphone jusqu'au PDF. Arbitrages : remarques = note interne jamais imprimée ; téléphone en HTTPS sur le Wi-Fi local ; ordre : téléphone et antisèche d'abord, corpus et accueil ensuite.
- Fait (DEC-050) : champ `remarques` de l'IA écrit en note du devis par le contrat m4 ; carte « Remarques » de E10 ; antisèche E08 ; `npm run telephone` (HTTPS, port 5174) et script de certificat ; modèle Ollama gardé en mémoire ; catalogue de démonstration.
- Répétition sur une pile jetable (projet compose `rudderclean`, ports 55432/58000…, jamais la base de développement) avec une voix de synthèse et un micro simulé dans Chromium : dictée « salle de bain » → 6 lignes sur 6 au prix du catalogue, client et adresse cités, note interne → fiche client préremplie → devis D-2026-001 validé → PDF conforme, sans la note. Oubli de la pile : bucket MinIO absent (service `minio-init` non lancé), corrigé.
- Puis demande du porteur de projet : valider page par page au lieu de tout sur E10 → révision guidée E10 bis d'après la maquette (DEC-051), pour les devis dictés, reprise à la première ligne signalée. Deuxième dictée de répétition : « le raccordement de la hotte » (hors catalogue) omis par l'IA, à traiter avec le corpus.
- Tests : 676 pytest, 351 Vitest. Régressions volontaires détectées (9) : vérification sans effet, signalement remis par `false` ou `null`, ligne jamais marquée vérifiée, ligne sûre marquée vérifiée, reprise qui ignore les signalements, client validé sans choix, révision d'un devis validé, bandeau sur un devis manuel.
- Machine : disque interne à 90 % ; 4 modèles Ollama inutilisés par Rudder copiés (empreintes vérifiées) sur le disque externe puis retirés, caches Docker, pip et npm vidés : 65 %. `qwen2.5:7b` reste sur le disque interne.
- Décisions : DEC-050, DEC-051.

## 2026-12-06 — feat/parcours-telephone (IA : travaux énumérés, corpus ; accueil E07)
- Demande du porteur de projet : corriger l'oubli de « le raccordement de la hotte » puis continuer (corpus, accueil E07) ; arbitrage E07 : option A (routes de comptage) ; puis menu ☰ en fenêtre flottante sur fond flouté et question sur le passage à une clé d'API.
- Fait (DEC-052) : `travaux` avant `lignes`, filet de sécurité dans `Extraction`, corpus de 25 dictées. Banc : la hotte retrouvée (168 s au lieu de 93 s). Corpus local `qwen2.5:7b` : 4 parfaites sur 9 mesurées, 87 s en moyenne ; défauts : rapprochement trop prudent (« prises », « interrupteurs »), fourniture fondue dans la pose, « pose de cloison » rattachée à « Démolition de cloison ».
- Incidents : premier passage du corpus tué par manque de mémoire (Vitest en parallèle d'Ollama, 14 Go) ; second passage : 16 cas en erreur après que l'exemple « <ta clé> » a été recopié dans `.env` (en-tête HTTP non ASCII) → clé illisible désormais refusée au démarrage.
- Fait (DEC-053) : compteurs m5/m4, accueil E07, `ui/FenetreFlottante`. Captures Chromium à 393 px (pile jetable, puis API simulée faute de mémoire) ; tuiles « Bientôt » compactées pour que le bandeau « prix à renseigner » reste visible.
- Clé d'API : déjà prise en charge par l'adaptateur `compatible_openai` (DEC-044), configuration seulement. Choix du porteur de projet : Gemini (hors UE) pour l'extraction en développement ; la règle DEC-044 le refuse hors `development`, donc fournisseur UE à retenir avant les pilotes. Corpus local arrêté à sa demande (il était déjà terminé).
- Gemini (clé payante, `gemini-4-hydrogen`) : 15 dictées parfaites sur 17 en 28 s en moyenne (local : 4 sur 9 en 87 s), aucun prix inventé ni repris ; écarts : note « ne pas peindre le plafond » ajoutée, pose du tableau électrique séparée de la fourniture. Passage interrompu, 8 dictées restantes non passées à la demande du porteur de projet. Arrêt du worker natif refusé à l'agent : c'est au porteur de projet de l'arrêter avant `pytest`.
- Tests : 683 pytest, 357 Vitest. Régressions volontaires détectées (18) : ligne de repli absente, approximation non signalée, repli sans numéro, `travaux` hors schéma, consigne retirée, clé illisible acceptée, archivés comptés, clients inactifs comptés, badge à zéro, bandeau vers la liste, compteurs hors ligne, chiffre inventé en « Bientôt », menu sans Échap, sans clic sur le fond, sans piège du focus (et 3 des essais précédents de cette tranche).
- Décisions : DEC-052, DEC-053.

## 2026-12-06 — fix(m2-ia) : worker Docker (Whisper + Gemini Hydrogen) et parcours téléphone jusqu'au PDF
- Constat : sur téléphone, les dictées restaient en `ENVOYE` / `EXTRACTION` faute de worker actif ; l'image Docker `rudder-api:local` datait d'avant la fin de la PR #30 ; `.env` portait `AI_STT_BASE_URL=http://127.0.0.1:8090` (injoignable depuis le conteneur `worker`) et des espaces en fin de ligne sur `AI_LLM_MODEL` et `AI_LLM_SORTIE`, conservés par Docker Compose et refusés par `registre.py`.
- Fait : `.strip()` ajouté sur `AI_LLM_SORTIE` dans `m2_ia/fournisseurs/registre.py` (`_choix` et `_sortie`) + test unitaire dans `test_m2_fournisseurs.py` (182 tests verts, ruff + mypy strict propres). `.env` nettoyé (Option A : `AI_STT_BASE_URL=http://whisper:8080`), image `rudder-api:local` reconstruite, `api`, `backoffice`, `whisper` et `worker` relancés.
- Vérifié : parcours complet validé de bout en bout (dictée vocale → Whisper 3,0 s → Gemini Hydrogen 6,1 s → révision → validation `D-2026-001` → aperçu E12 + PDF WeasyPrint de 21 507 octets, comptes jetables purgés) et confirmé sur téléphone via `npm run telephone` (`https://10.17.30.118:5174/`). `worker`, `whisper` et serveur téléphone arrêtés ensuite.

## 2026-12-06 — feat/us11-us12-notifications (US-11 & US-12)
- Fait : migration `0012` (`utilisateur.notifications_email_actives`, `demande_source.notification_vue_le`, `signalement_ia.objet` + `GRANT SELECT (objet, commentaire)` à `backoffice_user`) ; `PATCH /me/preferences` et contrat `m1.destinataire_notification` ; e-mails neutres du worker sur `PRET` / `ERREUR` (sans contenu métier, résistant à une panne SMTP, variables SMTP ajoutées au service compose `worker`) ; `POST /demandes/{id}/notification-vue` et `POST /demandes/{id}/signalements` ; `GET /admin/signalements` dans le back-office ; OpenAPI et types TS régénérés ; bandeau in-app `BandeauNotifications`, interrupteur E29, modale `BoutonSignalement` (Suivi, E10, E10 bis) et bloc « Signalements IA » dans B01.
- Décision : DEC-054 ; corpus IA clos à la demande du porteur de projet (résultats jugés satisfaisants).
- Tests : suite complète `pytest` (dont 6 nouveaux tests US-11/US-12 + migration 0012 aller-retour + audit RLS/rôles), `ruff`, `mypy` strict, 360 tests Vitest et builds PWA + back-office verts.

## 2026-12-06 — feat/us46-rgpd (US-46 : export ZIP, clôture/anonymisation, purge S3)
- Fait : migration `0013` (`cloturer_et_anonymiser_compte` étendue, `cloturer_compte_equipe` backoffice_user seul, `cloturer_mon_compte` app_user seul) ; contrats d'export lecture seule (`m3.exporter_catalogue`, `m4.exporter_clients`, `m5.exporter_devis`) et `m1_auth/export_rgpd.py` (ZIP : `donnees.json`, `catalogue.csv`, `clients.csv`, `devis.csv`, `LISEZMOI.txt`) ; `GET /me/export`, `POST /me/cloturer`, `POST /admin/pilotes/{id}/cloturer` + purge S3 `medias/{eid}/` (anciens logos compris) et `audios/{eid}/` sans toucher aux `pdfs/{eid}/` ; écrans E29 et B01 actifs (`e29.export`, `e29.suppression`, `b01.cloturer` retirés de `bientot.ts`).
- Décision : DEC-055.
- Tests : suite complète `pytest` (dont 3 tests bout en bout US-46 avec MinIO + cycle migration `0013` + isolation rôles/RLS), `ruff`, `mypy` strict, Vitest (dont `rgpd.test.tsx` et clôture B01) et builds PWA + back-office verts.

## 2026-12-06 — feat/us26-us27-catalogue (US-26 & US-27 : catalogues métier et alias vocaux)
- Fait : migration `0014` (`prestation_catalogue.metier` + index partiel + index `ix_alias_prestation_id`) ; `m3_catalogue/metiers.py` (7 catalogues types BTP sans prix inventé `RG_02` + alias vocaux par défaut) ; `GET /catalogue/metiers`, `POST /catalogue/metiers/{code}`, filtre `?metier=`, recherche `q` étendue aux alias, CRUD `alias` sur `POST/PATCH /prestations` (conflit 409) ; routes back-office B02 `GET /admin/catalogue/metiers` et `POST /admin/pilotes/{id}/catalogue-metier` (journalisé) ; UI E16 (catalogue type + regroupement réel par métier), E17 (filtres métier + affichage des alias), fiche prestation (sélecteur métier + éditeur d'alias vocaux) et B02 (chargement métier pilote). Clés `e16.catalogue-type`, `e16.metiers`, `e17.filtres-metier`, `e17.alias`, `b02.catalogue-type` retirées de `bientot.ts`.
- Décision : DEC-056.
- Tests : suite complète `pytest` (dont `test_m3_metiers_alias.py` + cycle migration `0014` + OpenAPI), `ruff`, `mypy` strict, Vitest (E16, E17, fiche prestation, B02, registre `Bientot`) et builds PWA + back-office verts.

## 2026-12-06 — feat/us34-us35-dossier-client (US-34 & US-35 : dossier client, photos et notes S3)
- Fait : contrat m5 (`devis_en_cours_par_client`, `devis_du_client`) ; `GET /clients` paginé (`decalage`) + filtre `avec_devis_en_cours` + `nb_devis_en_cours` ; `GET /clients/{id}` enrichi (`devis`, `pieces`) ; `m4_clients/photo.py` (PNG/JPG ≤ 5 Mo, Pillow sans EXIF, S3 `medias/{eid}/pieces/` purgé au RGPD), `GET /clients/{id}/pieces`, `POST /clients/{id}/notes`, `POST /clients/{id}/photos`, `GET /pieces/{id}/contenu`, `DELETE /pieces/{id}` ; UI E18 (filtre « Devis en cours », badge, « Afficher plus »), E19 (photos, notes, devis du client), E10 bis 1a (photos à la création). Clés `e18.devis-en-cours`, `e19.photos-notes`, `e19.historique`, `e10bis1a.photos` retirées de `bientot.ts`.
- Décision : DEC-057.
- Tests : `pytest` (dont `test_m4_dossier_pieces.py` avec MinIO + RLS), `ruff`, `mypy` strict, Vitest et builds PWA + back-office verts.

## 2026-12-08 — Accueil E07 complet, E21 Mon compte, E22 Planning, scans IA E04/E05 et itinéraire E19
- Fait :
  - Tranche 1 : `GET /devis/compteurs` enrichi (`chiffre_du_mois_ttc`, `devis_du_mois`, `dossiers_en_cours` incluant `BROUILLON` et `A_VALIDER`, `devis_acceptes`, `devis_refuses`, `taux_acceptation`), cartes chiffrées réelles sur E07, page E21 `/mon-compte` avec statistiques réelles et tarifs appliqués.
  - Tranche 2 : migration `0015_planning.py` (`intervention` sous `FORCE RLS`), module `m9_planning` (`/interventions`, `/interventions/compteur-jour`), écran E22 `/planning` et compteur du jour sur E07.
  - Tranche 3 : `m2_ia/documents.py` + `POST /entreprise/scan-attestation` et `POST /entreprise/scan-rib` (mémoire seule RGPD, PDF `pypdf` + modèle vision local/UE compatible OpenAI + simulateur déterministe + contrôle IBAN mod 97, RG_01), intégration E04 et E05.
  - Tranche 4 : `FenetreItineraire` sur E19 proposant Google Maps, Apple Plans et Waze avec choix d'adresse (chantiers + facturation).
- Décision : DEC-058. 7 entrées retirées de `frontend/src/bientot.ts` (19 restantes).
- Tests : `ruff`, `mypy` strict (137 fichiers), 99 tests `pytest` ciblés (dont OpenAPI, RLS, rôles, m5, m9, scans), 367 tests Vitest et builds PWA + back-office verts.

## 2026-12-08 — Levée des 19 derniers « Bientôt » (0 restant sur PWA et back-office)
- Arbitrages du porteur de projet : copie confirmée d'acceptation par e-mail (PDF horodaté, sans prestataire payant), réponse client (`ACCEPTE` / `REFUSE` + motif) depuis le lien public `/public/devis/:jeton`, remplissage SIRET via l'API officielle gratuite Annuaire des Entreprises (`recherche-entreprises.api.gouv.fr`).
- Fait :
  - Migration `0016_fin_bientot.py` appliquée et testée en cycle complet upgrade/downgrade.
  - Tranche 1 : indicateurs D06 réels (`ListeDevis.tsx`), planification chantier depuis E15 (`RetourClient.tsx`).
  - Tranche 2 : `GET /demandes/{id}/audio` + `ExtraitDictee.tsx` ; `motif` sur refus ; `GET /public/devis/{jeton}/info`, `POST /public/devis/{jeton}/reponse` et page `/public/devis/:jeton` (`ReponsePublique.tsx`).
  - Tranche 3 : RC Pro / Multirisque pro (`EtapeAssurance.tsx`), acomptes en `Decimal` (E05, E11, PDF, E15), envoi copie confirmée d'acceptation (`POST /devis/{id}/copie-acceptee`, E15).
  - Tranche 4 : `POST /catalogue/import-pdf/analyser` + `/catalogue/import-pdf` (`ImportPdfCatalogue.tsx`) ; `GET /devis/{id}/suggestions-oublis` (RG_02 strict, aucun prix IA) + `SuggestionsOublis.tsx` (E10, E10 bis 6).
  - Tranche 5 : client Sirene `app/core/sirene.py`, `GET /entreprise/sirene/{siret}` (E03) et `GET /admin/sirene/{siret}` (B02).
  - Tranche 6 : back-office recherche journal (`q` + export CSV), contacter un pilote (`POST /admin/pilotes/{id}/contacter`), cloche notifications (`GET /admin/notifications`, `POST /admin/notifications/lues`), paramètres et membres (`/parametres`, `GET /admin/membres`, `PATCH /admin/moi`, `POST /admin/membres/{id}/desactiver`), brouillon local B02.
  - `frontend/src/bientot.ts` vidé (0 entrée restante) ; OpenAPI public + back-office et types TS régénérés ; conteneurs Docker `api` et `backoffice` reconstruits et vérifiés.
- Décision : DEC-059.
- Tests : `ruff` (0 erreur), `mypy` strict (140 fichiers, 0 erreur), `pytest` complet (**703 passed**, 28 skipped IA live, 0 failed — dont `test_fin_bientot.py`, `test_socle_migrations.py`, `test_socle_rls.py`, `test_socle_roles.py`, `test_openapi_a_jour.py`), `tsc -b`, Vitest (**366 passed** sur 37 fichiers) et builds PWA + back-office verts.

## 2026-12-11 — Déploiement complet V1.5 (ergonomie PC, Paramètres, hors-ligne) & Roadmap V2
- Fait :
  - **Migrations `0017_v2_equipe_avenants_relances_signature.py` et `0018_v2_facturation_abonnement.py`** appliquées et vérifiées en cycle migration/RLS/rôles.
  - **V1.5** : barre latérale desktop `D00` (`GabaritApplication.tsx` >= 1024 px), hub `Paramètres` (`E20`/`D11`), cache local Dexie hors ligne (lecture seule devis/clients/prestations, purgé à la déconnexion).
  - **US-03 Équipe (`E06`)** : `/equipe*` + `/auth/accepter-invitation`, `Equipe.tsx` et `AccepterInvitation.tsx`.
  - **US-22 Avenants & US-37 Relances** : `POST /devis/{id}/avenant`, PDF `AVENANT`, `relance_devis` + job `m8_jobs.relances`, `PanneauRelancesDevis.tsx`, configuration relances entreprise & devis.
  - **US-36 Dossier client complet** : `GET /clients/{id}/dossier-complet` + onglets et KPI dans `FicheClient.tsx`.
  - **US-38 Signature électronique simple (SES eIDAS)** : `SignatureCanvas.tsx` tactile/souris + OTP 6 chiffres par e-mail ou SMS (`app/core/sms.py`) + PDF signé avec certificat SHA-256 sur `/public/devis/:jeton` et `RetourClient.tsx`.
  - **US-39 & US-41 Facturation Factur-X & PDP** : `m10_facturation` (`ACOMPTE`, `INTERMEDIAIRE`, `SOLDE`, `FINALE`, `AVOIR`), `F-AAAA-NNN` / `AV-AAAA-NNN`, règlements, XML CII EN 16931 embarqué en PDF/A-3 (`pypdf`), connecteur PDP partenaire (`simulateur`/`http`), export RGPD (`factures.csv`), écrans `ListeFactures.tsx` & `EditionFacture.tsx`.
  - **US-49 V2 Stripe Billing** : `m11_abonnement` (19,99 € HT/mois / 23,99 € TTC, CB + SEPA, 14 j essai gratuit, Checkout, Portail Client, webhooks HMAC idempotents), intégration back-office et `MonCompte.tsx`.
  - Correctifs identifiés par les tests d'intégration : suppression d'un deadlock PostgreSQL dans `signer_devis_public` (séparation des transactions `auth_user` / `tenant_transaction`), suppression de deux `AmbiguousParameterError` `asyncpg` dans `maj_relance` et `maj_paiement_facture`, isolation `BACKOFFICE_TOTP_REQUIS` dans `test_m7_backoffice.py`.
- Décisions : DEC-060 à DEC-065.
- Tests : `ruff` (0 erreur), `mypy` strict (167 fichiers, 0 erreur), `pytest` complet (**712 passed**, 28 skipped IA live, 0 failed), `tsc -b` (0 erreur), Vitest (**373 passed** sur 38 fichiers, dont `v2.test.tsx`), `npm run build` et `npm run build:backoffice` verts.

## 2026-12-11 — Graphe de connaissances graphify
- Fait : `.graphifyignore`, `graphify-out/` dans `.gitignore`, graphe construit en local (403 fichiers, 5 574 nœuds, 18 673 liens avant cette mise à jour des docs), section `## graphify` et limites dans CLAUDE.md, hooks Claude Code dans `.claude/settings.json` (commande portable au lieu du chemin absolu écrit par l'installateur), mode d'emploi dans `backend/README.md`, arborescence du doc 03.
- Documentation remise à niveau : `m9_planning`, `m10_facturation` et `m11_abonnement` ajoutés à CLAUDE.md §3 et au doc 03 (§2 et §6).
- Skills du projet `new-slice` (modules jusqu'à `m11_abonnement`) et `devis-compliance` versionnées ; `devis-compliance` couvre désormais `m10_facturation`.
- Écart constaté en rédigeant ce contrôle, non corrigé : assurance décennale absente des factures (voir AVANCEMENT, points bloquants).
- Décision : DEC-066.
- Vérifié : `.env` et `.mcp.json` absents du graphe ; hooks sans erreur avec et sans graphify ; `importers app.modules.m5_devis.contrat` identique à `grep` (10 fichiers).
- Limites constatées : SQL des migrations `0002+` non indexé ; `importers` avec un chemin mélange les `contrat.py`.
- Signalé par `graphify cycles`, non traité : cycle d'import `m1_auth/contrat` → `m1_auth/service` → `m5_devis/contrat` → `m5_devis/service` → `m1_auth/contrat`, sans effet au démarrage car l'import de m5 par m1 est fait dans une fonction.
- Aucun code applicatif modifié. Tests : `pytest` (**712 passed**, 28 skipped), `ruff` et `tsc -b` verts ; Vitest non relancé.

## 2026-12-11 — Mentions légales des factures (décennale, indemnité de 40 €)
- Fait : migration `0019` appliquée à la base Docker locale (aucune facture émise avant elle), gabarit et rendu de `m10_facturation`, 5 tests ajoutés (migration aller-retour, mentions selon le type de client, décennale figée à l'émission, entreprise non soumise). Rendu du PDF contrôlé visuellement.
- Décision : DEC-067.
- Tests : `pytest` complet (**717 passed**, 28 skipped), `ruff` et `mypy` strict (168 fichiers) verts. Aucun changement d'API ni de frontend.
- Reste : reconstruire l'image `api` ; validation des libellés par le juriste.

## 2026-12-11 — Réconciliation Git/GitHub, finitions, multi-plateforme Web/App Store/Google Play et partage feedback collègues
- Fait :
  - **Git/GitHub** : fusion de `origin/main` dans `feat/v1.5-v2-frontend` et ouverture de la PR #45 vers `main` pour intégrer PR #44 et les commits `6010343..0d0a415`.
  - **Finitions** : typage strict `RG_03` (`PrixHT`, `Quantite`, `TauxTva`, `MontantTexte`, `PourcentageTexte`, `PourcentageStrictPositifTexte` avec `WithJsonSchema` OpenAPI `string` + rejet des nombres sur `EntrepriseUpdate` et `FactureDepuisDevisCreate`) ; `REFRESH_COOKIE_SAMESITE` configurable + `"PUT"` dans `CORSMiddleware` ; `EtapeIdentite` (`forme_juridique` hors liste et `EI`) ; `Capture` PC 2 colonnes (`D03`, `>= 1024 px`).
  - **Multi-plateforme (Web PWA, iOS, Android)** : intégration Capacitor (`capacitor.config.ts`, `CapacitorHttp`, `plateforme.ts`, `partage.ts` natif via `@capacitor/filesystem` + `@capacitor/share`, safe-areas `EnTeteEcran`/`EnTeteCompact`, `VitePWA` coupé sous `CAPACITOR=1`, `${API_BASE_URL}/public/devis/...` dans `ReponsePublique.tsx`, projets natifs `frontend/ios/` et `frontend/android/` générés et configurés, guide `docs/DEPLOIEMENT_MOBILE_STORES.md`).
  - **Partage & feedback collègues** : migration `0020_feedback_beta.py` (`FORCE RLS`), `POST/GET /feedback`, contrat back-office `lister_feedbacks_backoffice`, `GET /admin/feedbacks`, widget `BoutonFeedbackBeta.tsx` dans `RouteProtegee.tsx`, page back-office `/feedbacks`, script HTTPS `scripts/partager_demo.sh` (`cloudflared`, `allowedHosts: ['.trycloudflare.com']`) et guide `docs/PARTAGE_TESTS_FEEDBACK.md`.
- Décisions : DEC-068, DEC-069.
- Vérifié : `ruff` (0 erreur), `mypy` strict (171 fichiers, 0 erreur), `pytest` complet (**731 passed**, 28 skipped, 0 failed — dont `test_feedback_beta.py`, `test_socle_migrations.py`, `test_socle_rls.py`, `test_openapi_a_jour.py`), `tsc -b`, Vitest (**379 passed** sur 41 fichiers), `npm audit --omit=dev` (0 vulnérabilité), `npm run build` (PWA 31 entrées précache), `npm run build:backoffice` et `npm run cap:sync` verts.

## 2026-12-13 — fix/facturation-signature-lot1 (audit, lot 1 : 9 défauts)
- Fait : acomptes déduits du solde et remise globale reprise, sur le PDF et le XML ; avoirs déduits de l'encours ; filtre « En retard » aligné sur le compteur (`0021`) ; essais et demandes de code de signature limités (`0022`) ; simulateurs SMS, PDP et Stripe refusés hors développement ; écran facture sans valeur préremplie, avec confirmation avant émission et suppression, libellés français ; service Docker `relances`.
- Décisions : DEC-070, DEC-071, DEC-072.
- Vérifié : tests écrits d'abord (19 échecs avant correctif) ; 753 tests pytest, 383 tests Vitest, `ruff`, `mypy`, `tsc -b`, build ; parcours acompte → solde → émission dans Chromium à 400 px contre l'API du dépôt ; PDF du solde et de l'avoir relus.
- Constats hors lot : la remise de ligne n'est pas traduite dans le XML Factur-X ; un avoir affiche « Net à payer » ; le bouton « Avis bêta » recouvre des montants et des boutons sur mobile ; la situation de travaux reprend tout le devis.
- Reste : validation de DEC-070 par l'expert-comptable, reconstruction de l'image `api`, lots 2 à 5 de l'audit à arbitrer.

## 2026-12-13 — ci/integration-continue (audit, lot 2)
- Fait : CI GitHub Actions sur chaque PR (backend, frontend, image Docker) ; noms de services corrigés dans `scripts/partager_demo.sh` ; `frontend/.agents/` (configuration locale) ignoré.
- Décision : DEC-073.
- Vérifié : première exécution verte sur la PR #48 (backend 4 min 43, frontend 1 min 19, image 25 s).
- Constat : le dépôt GitHub est public.
- Reste : protéger `main`, fusionner #45 à #48, puis la suite du lot 2 (tests de bout en bout, limite d'essais de connexion, supervision, tri des skills).

## 2026-12-13 — chore/eslint-frontend (audit, lot 2)
- Fait : ESLint 9 (`npm run lint`, zéro avertissement, joué en CI) ; signalements corrigés (promesses oubliées, valeurs `any`, types inutiles dans les tests), règles sans objet désactivées avec leur raison.
- Décision : DEC-074.
- Vérifié : 383 tests Vitest, `tsc -b`, builds PWA et back-office ; un composant volontairement fautif est bien refusé (hooks et accessibilité).

## 2026-12-13 — fix/m1-limite-connexion (audit, lot 2)
- Fait : essais de connexion limités pour les artisans et pour l'équipe du back-office, code TOTP compris (migration `0023`, `m1_auth/tentatives.py`) ; réponse 429 avec délai d'attente, affichée telle quelle par les deux écrans ; `FORWARDED_ALLOW_IPS` transmis aux services `api` et `backoffice`.
- Décision : DEC-075.
- Vérifié : tests écrits d'abord (10 échecs sans le branchement), rafale simultanée comprise ; 774 tests pytest, 385 tests Vitest, `ruff`, `mypy`, `tsc -b`, ESLint, builds ; essai sur un vrai serveur (`X-Forwarded-For` cru seulement s'il vient du proxy déclaré).
- Constat : `/auth/forgot-password` n'a aucun plafond d'envoi d'emails.
- Reste : renseigner `FORWARDED_ALLOW_IPS` en recette ; suite du lot 2 (protection de `main`, tests de bout en bout, supervision, tri des skills).

## 2026-12-13 — test/bout-en-bout (audit, lot 2)
- Fait : PR #45 à #50 fusionnées dans `main` ; 3 parcours Playwright (`npm run e2e`) et leur job de CI ; **lien client corrigé** : il ouvrait le PDF au lieu de la page de signature.
- Décisions : DEC-076, DEC-077.
- Vérifié : 15 exécutions sur 15 réussies (chaque parcours 5 fois) ; trois régressions volontaires détectées (lien vers l'API, acompte non déduit, prix inventé) ; 774 tests pytest, 385 tests Vitest, `ruff`, `mypy`, `tsc -b`, ESLint.
- Constat : l'écran du devis accepté propose « acompte » et « finale » ; la facture de solde (type `SOLDE`) n'a pas de bouton, la finale en tient lieu.
- Reste : `FRONTEND_URL` à renseigner en recette pour `api`, `worker` et `relances` ; protection de `main`, supervision, tri des skills.
