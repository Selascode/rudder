# Journal des décisions techniques — Rudder

## DEC-001 — Gestion des sessions SQLAlchemy avec rôles multiples (2026-11-25)
- **Module** : `socle` (`app/core/database.py`)
- **Choix** : 3 engines asynchrones dédiés (`app_user`, `auth_user`, `backoffice_user`) + dépendance FastAPI injectant `set_config(..., true)` en début de transaction.
- **Alternative écartée** : Un seul pool avec `SET ROLE` dynamique (risque de fuite de privilèges en cas de mauvaise gestion du pooler).
- **Impact** : Cloisonnement strict garanti dès l'Étape 0, compatible PgBouncer en mode transaction.
- **Implémentation** : engines créés à la demande ; `DATABASE_URL_OWNER`/`_BACKOFFICE` optionnels (absents du conteneur API public) avec erreur explicite à l'appel ; `get_tenant_context` répondait 401 (fail-closed) en attendant m1_auth ; il décode désormais le JWT d'accès (cf. DEC-005).

## DEC-002 — Gestionnaire de paquets Python : uv (2026-11-25)
- **Contexte** : Socle backend Python 3.12 ; besoin d'un environnement reproductible local, CI et Docker.
- **Choix** : `uv` (`pyproject.toml` + `[dependency-groups] dev` + `uv.lock`, `.venv` dans `backend/`, `package = false`).
- **Alternatives écartées** : Poetry (plus lent, format de lock propriétaire), pip + requirements.txt (pas de lock transitif natif).
- **Impact** : `uv sync` suffit pour installer ; le Dockerfile devra utiliser `uv sync --frozen --no-dev`.

## DEC-003 — Exécution du MPD dans la migration Alembic 0001 (2026-11-25)
- **Contexte** : Le MPD (`docs/02_…sql`) est un script multi-instructions (blocs `$$`, `DO`, plpgsql) avec son propre `BEGIN/COMMIT`, refusé par les requêtes préparées SQLAlchemy/asyncpg.
- **Choix** : Copie figée `backend/alembic/sql/0001_mpd_v2.sql` (BEGIN/COMMIT retirés, sha256 source en en-tête) exécutée via la connexion asyncpg brute (protocole simple) dans la transaction Alembic ; `REVOKE ALL ON alembic_version` des rôles applicatifs (le `GRANT ON ALL TABLES` du MPD l'aurait couverte).
- **Alternatives écartées** : lire `docs/` à chaud (historique mutable, `docs/` absent de l'image), découper le SQL en Python (fragile avec `$$`), driver psycopg dédié (dépendance de plus).
- **Impact** : Toute évolution du schéma = nouvelle migration avec GRANT/RLS explicites. Downgrade sans suppression des rôles/extensions (`init-roles.sql`). En local `rudder_owner` est superutilisateur (image Docker) : non représentatif de Scaleway managé.

## DEC-004 — Table `session_auth` et rotation des refresh tokens (2026-11-25)
- **Contexte** : le MPD ne prévoit aucune table de sessions ; `/auth/refresh` et `/auth/logout` exigent une révocation réelle.
- **Choix** : migration 0002 : `session_auth` (FORCE RLS, aucun droit direct pour `app_user`/`auth_user`) + 4 fonctions SECURITY DEFINER (`creer_session`, `rotater_session`, `revoquer_session`, `revoquer_sessions_utilisateur`). Refresh opaque haché SHA-256, rotation à chaque usage, rejeu d'un token roté ⇒ révocation de toutes les sessions ; reset MDP révoque tout. `rotater_session` retourne zéro ligne (jamais de RAISE) pour ne pas annuler la révocation en cascade.
- **Alternatives écartées** : refresh JWT stateless (pas de révocation réelle, logout = suppression du cookie).
- **Impact** : écart assumé vs `docs/02`, qui reste figé (schéma initial 0001) : les migrations `0002+` sont la source de vérité vivante (cf. CLAUDE.md §5). Les sessions d'un compte clôturé sont refusées au refresh ; l'access token reste valide ≤ 15 min.

## DEC-005 — Transport des jetons : access Bearer + refresh en cookie HttpOnly (2026-11-25)
- **Contexte** : le diagramme 1 laisse le choix « cookies HttpOnly / tokens ».
- **Choix** : access JWT HS256 de 15 min (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`) dans le JSON, envoyé en `Authorization: Bearer` ; refresh opaque en cookie `HttpOnly; SameSite=Lax; Path=/auth`, `Secure` piloté par `REFRESH_COOKIE_SECURE` (`false` en local HTTP, `true` en production HTTPS), jamais dans le corps. Lax bloque déjà l'envoi sur les POST cross-site (refresh/logout). `get_tenant_context` lit `eid`/`sub`/`role` du JWT uniquement.
- **Alternatives écartées** : tout en Bearer/IndexedDB (refresh lisible par le JS en cas de XSS) ; tout en cookies (CSRF sur l'API métier).
- **Impact** : CORS avec `allow_credentials=True` et origines explicites ; la PWA garde l'access en mémoire et appelle `/auth/refresh` au démarrage.

## DEC-006 — Emails transactionnels : `aiosmtplib` + abstraction `EmailSender` (2026-11-25)
- **Contexte** : Mailpit en local, Scaleway TEM en production (relais SMTP 587 STARTTLS).
- **Choix** : `aiosmtplib` (async natif) ; STARTTLS + authentification activés si `SMTP_USER` est défini. Protocole `EmailSender` injectable (`Depends`), envoi en `BackgroundTasks`, échec journalisé sans le jeton.
- **Alternatives écartées** : API HTTP Scaleway TEM (couplage fournisseur), `smtplib` en thread.
- **Impact** : tests sans Mailpit (boîte d'envoi en mémoire). Un échec SMTP n'est pas remonté au client (pas de « renvoi d'email » pour l'instant).

## DEC-007 — `ip_hash` des consentements : HMAC-SHA256 avec `IP_HASH_PEPPER` (2026-11-25)
- **Contexte** : `consentement_utilisateur.ip_hash char(64)` (minimisation RGPD) ; un SHA-256 nu d'IP est inversable par énumération (IPv4).
- **Choix** : HMAC-SHA256 hex avec secret dédié `IP_HASH_PEPPER` (distinct de `PUBLIC_LINK_TOKEN_PEPPER`) ; IP lue via `request.client.host`.
- **Alternatives écartées** : SHA-256 sans secret ; réutilisation de `JWT_SECRET_KEY`.
- **Impact** : variable à définir dans chaque environnement ; derrière un proxy, uvicorn doit tourner avec `--proxy-headers`. `logo_url` volontairement exclu de `PATCH /entreprise` jusqu'à l'upload S3 (risque SSRF au rendu PDF).

## DEC-008 — Client S3 : `boto3` appelé via `asyncio.to_thread` (2026-12-01)
- **Contexte** : le socle doit vérifier l'accès au bucket MinIO (local) / Scaleway Object Storage (prod) ; M1 (logo) et M6 (PDF) écriront ensuite dans S3.
- **Choix** : `boto3` (client unique thread-safe, path-style, s3v4, timeouts courts) ; appels réseau via `asyncio.to_thread`. `app/core/storage.py` reste minimal (client + `verifier_bucket()`), aucun upload/download avant M1/M6. Sonde SMTP sans dépendance (`app/core/smtp.py`).
- **Alternatives écartées** : `aioboto3`/`aiobotocore` (contraintes de versions fragiles avec botocore), client HTTP S3 maison.
- **Impact** : `boto3` en dépendance, `boto3-stubs[s3]` en dev (mypy strict).

## DEC-009 — `journal_administration` sans RLS (accepté tel quel) (2026-12-01)
- **Contexte** : la table porte `entreprise_id` mais le MPD ne lui applique pas de RLS ; RG_06 exige la RLS sur les tables métier.
- **Choix** : journal interne du back-office (pas une table métier) : accès fermé par les droits (`REVOKE ALL` pour `app_user`, aucun droit pour `auth_user`), écrit uniquement par `backoffice_user` et les fonctions SECURITY DEFINER. Pas de migration.
- **Alternatives écartées** : migration `0003` ajoutant ENABLE/FORCE RLS avec politiques `USING (true)` (aucun gain : seul `backoffice_user`, qui voit tout, y accède).
- **Impact** : `tests/test_socle_roles.py` vérifie qu'`app_user` et `auth_user` n'ont aucun droit de table ni de colonne dessus ; à revoir si un rôle applicatif doit un jour y accéder.

## DEC-010 — Environnement Docker local : secrets dans `.env`, conteneur API cloisonné (2026-12-01)
- **Contexte** : mots de passe des rôles écrits en dur dans `init-roles.sql` et désalignés avec `.env.example` ; `Dockerfile` vide ; aucune preuve que l'API ne peut pas utiliser `backoffice_user`.
- **Choix** : `init-roles.sh` lit les mots de passe dans l'environnement (compose ← `.env`) ; `.env.example` contient des valeurs locales fonctionnelles ; service `api` recevant uniquement `DATABASE_URL_APP`/`_AUTH` (jamais `env_file: .env`) ; nom de projet compose fixe, `container_name` retirés, ports sur 127.0.0.1 ; bucket créé par le service ponctuel `minio-init`.
- **Alternatives écartées** : garder les valeurs en dur et aligner `.env.example` ; tester seulement `Settings` sans service `api`.
- **Impact** : chaque module ajoute explicitement ses variables au service `api` (JWT, SMTP, S3…) ; le test du compose refuse toute autre URL PostgreSQL. `init-roles.sh` ne s'exécute qu'à la création du volume `postgres_data`.

## DEC-011 — `rudder_owner` superutilisateur en local UNIQUEMENT (2026-12-01)
- **Contexte** : l'image Docker fait de `POSTGRES_USER` (`rudder_owner`) un superutilisateur (cf. DEC-003) ; superutilisateur = contournement de toute RLS.
- **Choix** : toléré en local seulement. Sur Scaleway, le rôle de migration est propriétaire des objets SANS `SUPERUSER` ni `BYPASSRLS` ; extensions (`pg_trgm`, `btree_gin`) et rôles applicatifs provisionnés via la console/API Scaleway.
- **Alternatives écartées** : rôle owner non superutilisateur dès le local (initdb plus complexe, extensions à créer par un autre superutilisateur).
- **Impact** : en local, les politiques `owner_access` (utilisées par les fonctions SECURITY DEFINER sous FORCE RLS) ne sont pas réellement exercées : à valider sur un environnement Scaleway de recette avant la mise en production.

## DEC-012 — La maquette Figma fait foi pour l'identité visuelle (2026-12-01)
- **Contexte** : le doc 05 et la maquette Figma divergeaient. La maquette utilise des teintes sans token (`#1F8A72`, `#566577`, `#E2E8F0`), une typographie et des rayons différents, et ne définit ni variable ni style.
- **Choix** : la maquette est la référence. Le doc 05 et CLAUDE.md §1 sont réécrits à partir des valeurs dominantes relevées par rôle. Les écrans manquants (US-01, 02, 16, 42, 43, 47, 49, étapes 2 et 3 de la révision guidée) sont générés dans Figma en clonant les écrans existants, sans composant ni valeur nouvelle.
- **Alternatives écartées** : corriger la maquette d'après le doc 05 ; créer une bibliothèque de composants Figma avant d'ajouter les écrans (le fichier n'en a aucune, les styles auraient divergé).
- **Impact** : les tokens frontend viennent du doc 05 §7. `--rudder-primary-hover` est retiré (non maquetté). E24 / D14 « Recevoir un nouveau lien » supposent un endpoint de renvoi absent de M1 (DEC-006). US-44 (mention RGPD client) reste sans écran.

## DEC-013 — Renvoi de l'email de vérification et invalidation par `consomme_le` (2026-12-01)
- **Contexte** : les écrans E24 / D14 (lien expiré) proposent « Recevoir un nouveau lien » et promettent que l'ancien lien est désactivé dès l'envoi du suivant. Or `creer_jeton_auth` (MPD) n'invalide aucun jeton précédent, et M1 n'avait pas d'endpoint de renvoi (DEC-006).
- **Choix** : migration `0003`, fonction SECURITY DEFINER `renouveler_jeton_auth` (EXECUTE pour `auth_user` uniquement) qui, en une transaction, vérifie l'éligibilité (non supprimé, non clôturé, email non vérifié), refuse un renvoi à moins de 60 s du jeton précédent, invalide les jetons actifs du même type puis crée le nouveau. `consomme_le` sert désormais **à deux usages** : lien effectivement cliqué **ou** jeton invalidé par un renvoi. Dans les deux cas, `consommer_jeton_auth` le refuse. Route `POST /auth/resend-verification` : code 200 et corps strictement identiques dans tous les cas (anti-énumération).
- **Alternatives écartées** : colonne `invalide_le` (évolution de table pour un seul besoin) ; supprimer les anciens jetons (perte de traçabilité) ; garder plusieurs liens valides (contredit E24 / D14).
- **Impact** : un `consomme_le` renseigné ne prouve plus à lui seul un clic. Le délai de 60 s s'applique aussi juste après l'inscription. Aucune modification de table ni de politique RLS ; le cycle des migrations couvre `0003`.

## DEC-014 — Pile du socle frontend (2026-12-01)
- **Contexte** : l'Étape 0 frontend impose React + TypeScript + Vite + Tailwind + `vite-plugin-pwa` (CLAUDE.md §2) sans en fixer les versions ni les outils.
- **Choix** :
  - npm, React 19, Vite 8, TypeScript 7 (`tsc -b` en mode strict) ;
  - Tailwind v4 : `@theme inline` alimenté par les tokens du doc 05 §7, palette par défaut désactivée ;
  - Plus Jakarta Sans auto-hébergée via `@fontsource` ;
  - `vite-plugin-pwa` 2 : service worker actif seulement dans le build, icônes générées depuis le SVG officiel et commitées.
- **Alternatives écartées** : pnpm (outil de plus) ; Google Fonts en CDN (transfert d'IP à un tiers, RGPD) ; TypeScript 5.9 (la v7 fonctionne avec `tsc -b`) ; icônes générées à chaque build (dépendance `sharp` en CI, rendu non relu).
- **Impact** : 4 vulnérabilités modérées (`minimatch` via `workbox-build`), limitées à l'outillage de build ; le seul correctif rétrograderait `vite-plugin-pwa` en v1, il n'est pas appliqué. Dexie, React Hook Form, Zod, TanStack Query et `openapi-typescript` arriveront avec les tranches qui les utilisent.

## DEC-015 — Robustesse du mot de passe : zxcvbn indicatif, sans règle de complexité (2026-12-02)
- **Contexte** : E02 (inscription) et E26 (nouveau mot de passe) affichent une jauge de robustesse ; un comptage de chiffres et de symboles juge « fort » un mot de passe trivial comme `password123`.
- **Choix** : `@zxcvbn-ts/core` (v4) avec les dictionnaires commun et français, évalué **dans le navigateur** (le mot de passe n'est jamais envoyé pour l'estimation), chargé par `import()` dans un chunk exclu du bundle initial et du précache PWA. Prénom, nom et email servent de mots du contexte. Quatre niveaux (Faible, Moyen, Bon, Excellent), toujours doublés d'un libellé texte en `aria-live`. **La jauge est indicative** : aucune exigence de majuscule, de chiffre ou de symbole ; seule la règle du backend (10 à 128 caractères) bloque.
- **Alternatives écartées** : règles de composition (contournées par `Password1!`, déconseillées par les recommandations actuelles de l'ANSSI et du NIST) ; estimation côté serveur (envoi du mot de passe en clair avant inscription) ; zxcvbn dans le bundle initial (~1,1 Mo).
- **Impact** : nouveau token `--rudder-success-strong` (`#166534`) pour « Excellent » ; dictionnaires mis en cache au premier usage (`CacheFirst`).

## DEC-016 — Choix techniques de la tranche M1 frontend (2026-12-02)
- **Contexte** : premier branchement de la PWA sur l'API M1 (session, client typé, routage, consentements).
- **Choix** : TypeScript **5.9.3** au lieu de 7 (openapi-typescript a besoin de l'API JS du compilateur, absente de TS 7 ; revient sur DEC-014) ; client `openapi-fetch` typé par `openapi-typescript` depuis `backend/openapi.json` ; React Router v7 ; jeton d'accès en mémoire et **refresh unique partagé** sur 401 (refresh token rotatif, DEC-004). En dev, proxy Vite `/api` → API, cookie de refresh réécrit de `/auth` en `/api/auth`. Version du consentement à la dictée = celle de la politique de confidentialité (`VERSION_TRAITEMENT_VOCAL`, à aligner sur `constants.py`).
- **Alternatives écartées** : TypeScript 7 avec types écrits à la main ; jeton en `localStorage` (lisible en cas de XSS) ; CORS entre deux origines en dev (cookie tiers) ; TanStack Router (plus lourd pour une douzaine d'écrans).
- **Impact** : en production, servir l'API sous `/api` en réécrivant le chemin du cookie, ou faire poser `Path=/api/auth` par l'API. Exposer un jour la version des documents par l'API supprimerait la constante dupliquée.

## DEC-017 — Porte unique de la dictée et garde-fou d'erreur (2026-12-02)
- **Contexte** : sur l'accueil, « Nouveau devis » ne faisait rien quand le consentement à la dictée était déjà donné (aucune destination avant M2) ; un échec de rendu ou de requête pouvait laisser un écran vide.
- **Choix** : route `/devis/nouveau`, **seule porte vers la dictée** : sans consentement `TRAITEMENT_VOCAL_IA` actif, elle redirige vers E27 ; sinon elle ouvre la dictée (écran provisoire jusqu'à M2). E27 renvoie vers cette route si le consentement est déjà actif. Route racine sans chemin avec `errorElement` (`PageErreur`) ; états de chargement et d'erreur avec « Réessayer » (`ui/Etats.tsx`) sur E27, E29 et la porte.
- **Alternatives écartées** : décider de la destination dans l'accueil (règle à recopier partout où l'on lance une dictée, et contournable par l'URL) ; bouton désactivé avec « Bientôt » (masque le fait que le consentement est pris en compte).
- **Impact** : M2 remplacera le contenu de `NouveauDevis` en gardant la porte, ce qui garantit qu'aucune dictée ne démarre sans consentement (US-42).

## DEC-018 — Code APE, validité de la décennale et alerte d'expiration (2026-12-02)
- **Contexte** : E03 (code APE) et E04 (« Valable jusqu'au ») sont maquettés, mais le MPD n'a pas ces colonnes.
- **Choix** : migration `0004` avec `code_ape` (`^[0-9]{4}[A-Z]$`, CHECK) et `decennale_date_validite` (`date`), facultatifs (`profil_complet` inchangé) et figés dans `snapshot_legal` (`valider_devis` redéfinie). L'API normalise la saisie Insee (« 43.22a » donne `4322A`) et n'accepte que des dates `AAAA-MM-JJ`. `decennale_expiree` est calculé à la lecture (soumis, date renseignée et antérieure au jour à Paris ; le jour même reste valable) : **avertissement seulement**, aucune validation bloquée, non figé dans le snapshot.
- **Alternatives écartées** : bloquer la validation d'un devis si l'attestation est expirée (l'artisan peut être couvert par une attestation pas encore saisie) ; rendre les champs obligatoires dans `profil_complet` (bloquerait les profils existants) ; colonne générée en base (dépend de la date du jour, non immuable).
- **Impact** : le frontend affiche l'alerte (commit 8) ; la downgrade restaure `valider_devis` depuis la copie figée du MPD (DEC-003).


## DEC-019 — `prix_a_confirmer` calculé par le serveur (2026-12-02)
- **Contexte** : le MPD a deux colonnes, `prix_unitaire_ht` (nullable) et `prix_a_confirmer`, liées par `ck_cat_prix` ; un client pourrait les envoyer incohérentes.
- **Choix** : `prix_a_confirmer` est en lecture seule dans l'API et vaut vrai si et seulement si le prix est vide (RG_02). Un prix absent reste `NULL`, sans valeur par défaut. L'envoyer à la création ou en modification donne 422.
- **Alternatives écartées** : champ modifiable (prix renseigné mais « à confirmer », sens flou en V1) ; prix 0 par défaut (prix inventé).
- **Impact** : m5 lit `prix_a_confirmer` par le contrat ; une ligne sans prix reste « À renseigner » jusqu'à la saisie de l'artisan.

## DEC-020 — Montants en texte dans l'API (2026-12-02)
- **Contexte** : RG_03 interdit les `float` ; un nombre JSON est souvent décodé en flottant avant même d'atteindre le serveur.
- **Choix** : type partagé `PrixHT` (`app/core/types_api.py`) : chaîne `^[0-9]{1,8}(\.[0-9]{1,2})?$` uniquement, convertie en `Decimal` ; nombre JSON, virgule, signe, exposant, `NaN` et plus de 2 décimales refusés (422). Sortie toujours en texte (`"45.50"`).
- **Alternatives écartées** : accepter les nombres JSON (perte de précision silencieuse) ; montants en centimes entiers (contrat d'API moins lisible, conversions partout).
- **Impact** : `PATCH /entreprise` accepte encore un nombre pour `capital_social` et `taux_tva_defaut` (m1) ; alignement noté dans AVANCEMENT.

## DEC-021 — Pas de suppression : désactivation par `PATCH {actif}` (2026-12-02)
- **Contexte** : le MPD retire `DELETE` à `app_user` sur `prestation_catalogue`, `client` et `chantier` ; une ligne de devis peut référencer une prestation.
- **Choix** : aucune route `DELETE` (405) ; « supprimer » une prestation (US-24) = `PATCH {"actif": false}`, réactivation par `{"actif": true}`. Une réactivation ou un renommage qui crée un doublon actif (`uq_cat_designation_actif`, casse et espaces de bord ignorés) donne 409. Les lignes de devis recopient désignation, unité, type et prix : un devis validé n'est jamais touché.
- **Alternatives écartées** : suppression physique (droit absent, historique perdu) ; route `POST /{id}/desactiver` (deux routes pour un booléen).
- **Impact** : les listes masquent les inactifs par défaut (`inclure_inactives` / `inclure_inactifs`) ; les contrats m3 et m4 ne rendent que des éléments actifs.

## DEC-022 — Fiche client : un seul champ de nom, chantier facultatif à la création (2026-12-02)
- **Contexte** : la maquette E10 bis 1a sépare prénom et nom ; le MPD n'a qu'une colonne `nom_ou_raison_sociale`. US-15 : l'adresse du chantier peut différer de celle du client.
- **Choix** : un champ unique, « Nom et prénom » (particulier, exemple « DUPONT Jean ») ou « Raison sociale » (pro), sans migration. `POST /clients` accepte un `chantier` facultatif, créé dans la même transaction (tout ou rien). Si « Le chantier est à cette adresse », le frontend envoie l'adresse de facturation comme adresse de chantier, avec le libellé « Adresse du client ». SIRET (14 chiffres, espaces retirés) réservé aux PRO : schéma, plus `ck_client_siret` traduit en 422.
- **Alternatives écartées** : colonnes prénom et nom (migration, et le MPD fige `snapshot_legal` sur `nom_ou_raison_sociale`) ; chantier créé par un second appel (client orphelin si le second échoue).
- **Impact** : `GET /clients/{id}` renvoie la fiche avec ses chantiers actifs ; `POST /clients/{id}/chantiers` et `PATCH /chantiers/{id}` complètent.

## DEC-023 — Recherche « contient » limitée à 200 résultats (2026-12-02)
- **Contexte** : E17 et E18 ont une barre de recherche ; pas de pagination maquettée, catalogues et carnets d'adresses courts en pilote.
- **Choix** : `q` = « contient », casse ignorée, accents pris en compte (`lower(...) LIKE`, `%`, `_` et `\` échappés) ; tri alphabétique ; 200 résultats au plus, sans pagination (`app/core/recherche.py`, partagé par m3 et m4).
- **Alternatives écartées** : `unaccent` (extension et index à ajouter par migration) ; recherche trigramme (index existants, mais classement par similarité inutile ici).
- **Impact** : recherche insensible aux accents et pagination au-delà de 200 : prérequis de l'import CSV (US-23) et de M2 (recherche par la voix), notés dans AVANCEMENT.

## DEC-024 — Périmètre de l'interface M3/M4 minimale (2026-12-02)
- **Contexte** : E16 à E19 montrent bien plus que la tranche minimale (import, alias, photos, historique des devis).
- **Choix** : libellés des unités (« m² », « heure »…) côté frontend, l'API gardant les codes du MPD ; fiche E19 réduite aux coordonnées et chantiers ; `actif` des clients et chantiers exposé par l'API mais sans commande dans l'interface ; les éléments maquettés hors périmètre s'affichent « Bientôt » (règle DEC-026).
- **Alternatives écartées** : libellés servis par l'API (traduction côté serveur sans besoin) ; écrans complets avec données fictives.
- **Impact** : US-34 (historique des devis du client) se complète avec M5.

## DEC-025 — Numérotation des user stories : le document Tal Academy fait foi (2026-12-02)
- **Contexte** : le document « Tal academy » (Google Drive, cahier des charges) liste US-34 « Dossier client simplifié – V1 Should », absente de `docs/01_User_Stories_V1.md`.
- **Choix** : comparaison faite le 2026-12-02 : **même numérotation** de US-01 à US-49. `docs/01` en est une copie condensée qui omet US-03 (V2), US-22 (V2) et US-34 (V1 Should), et regroupe US-37 à US-41. Le document Drive fait foi pour le contenu des stories ; `docs/01` sera complété (branche `docs/` séparée).
- **Alternatives écartées** : renuméroter `docs/01` (casse les références dans le code, les tests et la maquette) ; ignorer US-34 (la fiche client E19 en dépend).
- **Impact** : la tranche M3/M4 couvre US-24, US-25 et US-34 (partie coordonnées), et prépare US-15.

## DEC-026 — Fonctionnalités maquettées non implémentées : « Bientôt », jamais masquées (2026-12-02)
- **Contexte** : plusieurs tranches masquaient les éléments maquettés hors périmètre (SIRENE sur E03, scans E04 et E05, import et alias de E16–E17, photos et onglets de E19…) ; l'interface s'écartait de la maquette et l'artisan ignorait ce qui arrive.
- **Choix** (porteur de projet) : tout élément maquetté non implémenté (hors tranche, V2, service externe) s'affiche grisé avec le badge « Bientôt », via un composant partagé unique (`#657588`, opacité réduite mais lisible, 48 px minimum, `aria-disabled="true"`, libellé « Bientôt disponible », aucune action ni appel API). Structure grisée seulement, jamais de donnée inventée. Registre unique `frontend/src/bientot.ts` (identifiant, écran Figma, US ou version d'activation). Règle inscrite dans CLAUDE.md §6.
- **Alternatives écartées** : masquer (écart à la maquette, découverte impossible) ; afficher avec des données d'exemple (données inventées, confusion avec des données réelles).
- **Impact** : remplace tous les « masquer » antérieurs, dont D8 du cadrage M3/M4 (Itinéraire de E19) ; les masquages M1 existants (SIRENE E03, scan d'attestation E04, scan de RIB E05) passent en « Bientôt » dans la tranche frontend M3/M4.

## DEC-027 — Interface M3/M4 : écarts assumés avec la maquette (2026-12-03)
- **Contexte** : formulaire de prestation et fiche chantier absents de Figma ; actions rapides de E19 dessinées dans le bandeau sombre, alors que le composant « Bientôt » est prévu pour un fond clair ; l'espace fine insécable U+202F ne s'affiche pas en Plus Jakarta Sans (« 1945,50 € »).
- **Choix** : formulaires dérivés de E10 bis 1a (mêmes cartes, `BarreActions` Annuler / Enregistrer) ; actions de E19 (Appeler, Itinéraire en « Bientôt », E-mail) sous l'en-tête, en grille de 3 tuiles ; pas de badge « Dictée » (aucune dictée en M3/M4) ni de statut de devis (pas de M5) : rien d'inventé ; recherche E17/E18 sur la désignation ou le nom seulement (API) ; montants affichés avec U+00A0, calculés uniquement à partir du texte reçu de l'API (RG_03).
- **Alternatives écartées** : attendre les maquettes des formulaires (bloque la tranche) ; actions dans le bandeau (badge « Bientôt » illisible sur `#17243A`) ; formatage `Intl` par défaut (U+202F invisible).
- **Impact** : à reporter dans Figma (formulaires, position des actions de E19) ; écarts listés dans `docs/MAQUETTES.md`.

## DEC-028 — Import du catalogue (CSV et Excel) : formats et règles de mise à jour (2026-12-03)
- **Contexte** : US-23 et doc 04 (flux 7) fixent l'API (`GET /catalogue/modele-csv`, `POST /catalogue/import-csv` en multipart, réponse `{nb_importees, nb_mises_a_jour, erreurs}`) ; les artisans exportent depuis Excel en français (Windows-1252, « ; », « 45,50 € »).
- **Choix** (porteur de projet pour les formats et le prix vide) : `.xlsx` (première feuille, `openpyxl` en lecture seule ; XML lu par `defusedxml`, dont l'absence empêche le démarrage ; archive de 30 Mo décompressés au plus ; nombre Excel passé par `repr` puis `Decimal`, écart de représentation < 1e-9 ramené au centime) ou CSV (UTF-8 avec ou sans BOM ou Windows-1252, « ; » ou « , ») ; `.xls` refusé ; libellés français ou codes du MPD ; prix lu en `Decimal` (RG_03). Lignes valides importées, autres rapportées avec leur numéro de ligne ; fichier illisible refusé en entier (422). Désignation active identique (casse et espaces ignorés) : mise à jour du type et de l'unité, et du prix **seulement s'il est fourni** (une cellule vide ne remplace jamais un prix). Doublon dans le fichier : ligne refusée. 1 Mo et 2 000 lignes au plus. Modèle réduit à l'en-tête (une ligne d'exemple serait importée avec un prix inventé, RG_02). Dépendance `python-multipart`, requise par FastAPI pour les fichiers.
- **Alternatives écartées** : CSV seul (premier arbitrage, revu le même jour par le porteur de projet : Excel est le format de travail des artisans) ; import tout ou rien (un fichier de 500 lignes bloqué par une coquille) ; prix vide qui efface (doc 04 : risque de perdre des prix avec un fichier incomplet).
- **Impact** : une prestation désactivée n'est pas réactivée par l'import (une nouvelle est créée). Le corps multipart est reçu en entier avant le contrôle des 1 Mo : limiter la taille des requêtes au proxy en recette Scaleway.

## DEC-029 — Rapport du dernier import sur l'appareil, listes du catalogue paginées (2026-12-03)
- **Contexte** : E16 propose « Rapport d'erreurs » hors de l'écran d'import ; Dexie n'est pas encore installé et l'ajouter toucherait `package.json`, en cours de modification (vitrine) ; un import peut dépasser les 200 prestations de DEC-023.
- **Choix** (porteur de projet) : rapport du dernier import gardé dans le `localStorage`, une clé par entreprise (`rudder.import-catalogue.<id>`), relu avec une garde de type, généré en CSV dans le navigateur (BOM, « ; », débuts de formule neutralisés). Lien inactif si aucun import ou aucune ligne refusée. `GET /prestations` accepte `decalage` (pages de 200) et `actif` (filtre exact, pour que « Désactivées » de E17 ne reçoive pas des pages d'actives) ; E17 affiche « Afficher plus ».
- **Alternatives écartées** : table de rapports en base (migration pour un fichier jetable) ; rapport visible seulement juste après l'import (lien de E16 inutile) ; Dexie dès maintenant (arrivera avec la capture hors ligne de M2).
- **Impact** : rapport propre à l'appareil et au navigateur. La liste des clients reste limitée à 200 ; la recherche sans accents reste un prérequis de M2.

## DEC-030 — Moteur de calcul des devis : arrondis, remises et ventilation de la TVA (2026-12-03)
- **Contexte** : RG_03 et US-31 imposent un calcul déterministe en `Decimal` ; le MPD prévoit une remise par ligne et une remise globale (pourcentage ou montant) sans fixer leur effet sur la TVA multi-taux.
- **Choix** (porteur de projet) : `m5_devis/calcul.py`, fonctions pures, `ROUND_HALF_UP` au centime. Ligne : arrondi(quantité × prix) − remise arrondie ; ligne « À renseigner » = 0, remise ignorée. Remise globale calculée sur la somme des lignes puis répartie entre les taux au prorata de leur base HT ; reste d'arrondi sur la plus grosse base (à égalité, le taux le plus élevé), jamais au-delà d'une base. TVA calculée une fois par taux sur la base nette. Remise supérieure au montant, ou montant au-delà de `numeric(12,2)` : 422. Taux : celui de la ligne, sinon celui de l'entreprise ; 0 imposé en franchise en base (taux non nul refusé).
- **Alternatives écartées** : TVA ligne par ligne puis additionnée (écarts d'un centime avec la facture) ; remise globale sans ventilation (base TVA fausse en multi-taux) ; taux par défaut de 20 % quand le profil n'en a pas (valeur inventée : 422 « Précisez le taux »).
- **Impact** : totaux, ventilation `devis_total_tva` et totaux de lignes recalculés côté serveur après chaque modification, dans la même transaction ; le sous-total et la remise globale sont recalculés en lecture (non stockés).

## DEC-031 — API des devis : validation, liste par dossier et accès aux autres modules (2026-12-03)
- **Contexte** : US-13 à US-20, US-33 ; isolation des modules (CLAUDE.md §3) ; triggers du MPD qui refusent sans pouvoir lister tout ce qui manque.
- **Choix** : `POST /devis/{id}/valider` accepte un BROUILLON (passage par A_VALIDER dans la même transaction) ; le détail expose `blocages_validation` (mêmes contrôles que `trg_devis_garde`, annoncés à l'avance), le trigger reste le dernier rempart (refus traduit en 409). `GET /devis` ne montre que la dernière version de chaque dossier (les autres dans `versions` du détail), pages de 200. m5 lit m1, m3 et m4 par leurs contrats ; seule écriture hors du module : `m3.contrat.ajouter_prestation` (US-17), qui passe par le service de m3. Client et chantier sont lus en jointure SQL pour la liste et la recherche (lecture seule).
- **Alternatives écartées** : validation exigeant un `soumettre` préalable (deux appels pour un seul geste) ; toutes les versions dans la liste (doublons V1/V2 pour un même chantier) ; nom du client résolu par le contrat m4 ligne à ligne (recherche par nom impossible en SQL).
- **Impact** : le passage en ENVOYE (PDF obligatoire) reste à M6 ; accepter et refuser sont prêts mais testés avec un envoi simulé en base.

## DEC-032 — Migration 0005 : `creer_nouvelle_version` utilisable par app_user, RLS conservé (2026-12-03)
- **Contexte** : la fonction du MPD (SECURITY INVOKER) verrouille le dossier par `SELECT … FROM dossier_devis FOR UPDATE` ; ce verrou exige le droit UPDATE, que le MPD retire à app_user sur `dossier_devis` : « permission denied », RG_05 inutilisable depuis l'API.
- **Choix** (porteur de projet, option B) : migration `0005` qui reprend la fonction de la copie figée du MPD en ne changeant qu'une ligne : le verrou porte sur les versions du dossier (`devis`, où app_user a UPDATE). Fonction toujours SECURITY INVOKER, aucun droit ajouté ; `uq_devis_version_en_cours` et `uq_devis_version` en filet (4 demandes simultanées : une seule V2, les autres en 409).
- **Alternatives écartées** : passer la fonction en SECURITY DEFINER avec contrôle du tenant (option A : une seconde fonction hors RLS) ; accorder un UPDATE par colonne sur `dossier_devis` (droit sans usage métier) ; recopier les versions en Python (contourne la fonction prévue par RG_05).
- **Impact** : downgrade vers la fonction d'origine, testé par aller-retour sur base jetable. Le MPD n'est pas modifié.

## DEC-033 — Frontend des devis : écarts à la maquette et mentions légales dans E05 (2026-12-03)
- **Contexte** : les écrans E10, E10 bis et E11 sont dessinés pour un devis dicté (audio, transcription, confiance IA, étapes 1 à 6) ; aucun écran ne saisit le médiateur (B2C) ni les pénalités de retard (B2B), sans lesquels l'API refuse la validation ; la fusion de la vitrine avait perdu la route `catalogue/import` (deux arbres de routes recopiés à la main).
- **Choix** (porteur de projet) : devis manuel sans éléments de dictée ; E10 bis sans compteur d'étapes, comme pages d'édition ; devis validé = E10 en lecture seule (nouvelle version, duplication, archivage ; « Aperçu et envoi » en « Bientôt » jusqu'à M6) ; pastille « Validés » en plus de D06. Carte « Mentions légales des devis » dans E05 (médiateur, pénalités et indemnité de 40 €, déchets facultatif, texte libre de l'artisan, jamais prérempli). Chaque blocage de E11 mène à sa correction, avec retour au récapitulatif (état `retour`, chemin interne seulement). Écrans protégés déclarés une fois, montés sous `/app` et à la racine.
- **Alternatives écartées** : écran « Mentions légales » séparé (non maquetté, hors du parcours d'onboarding) ; masquer la validation pour un particulier ; total de ligne calculé à l'écran pendant la saisie (RG_03 : affiché une fois enregistré).
- **Impact** : réponse du client (accepté / refusé) enregistrée à la main depuis E10 ; sans M6, un devis n'atteint ENVOYE qu'en base (vérification). Durée de validité, délai d'intervention et conditions par devis : valeurs du profil, pas encore modifiables à l'écran.


## DEC-034 — Logo de l'entreprise : contrôle du contenu, réencodage et stockage privé (2026-12-03)
- **Contexte** : US-04 ; le logo sera rendu dans le PDF (WeasyPrint, M6). Un fichier d'artisan peut porter du script (SVG), des métadonnées (GPS d'une photo) ou une bombe de décompression ; le bucket est privé et, en local, le navigateur n'atteint pas `minio:9000`.
- **Choix** (porteur de projet) : `PUT /entreprise/logo` (propriétaire) : 2 Mo au plus, PNG ou JPEG reconnus aux premiers octets (SVG refusé), décodage Pillow plafonné à 25 Mpx, orientation EXIF appliquée, plus grand côté réduit à 1200 px, réencodage dans le même format (JPEG qualité 90) sans EXIF, ICC ni blocs texte. Objet `medias/{entreprise_id}/logo/{uuid}.png|jpg` ; `logo_url` garde la clé S3, posée par le serveur (jamais via `PATCH /entreprise`). `GET /entreprise/logo` sert les octets à l'équipe ; `DELETE` efface la référence seulement. Remplacer ne supprime pas l'ancien objet : un devis validé fige sa clé (RG_05). Contrat m1 `logo_entreprise(s, cle)` pour M6, clé vérifiée contre le tenant.
- **Alternatives écartées** : URL présignée (hôte MinIO injoignable du navigateur en local, URL qui fuit dans l'historique) ; conversion de tout en PNG (JPEG photo alourdi) ; suppression de l'ancien objet au remplacement (PDF d'un devis validé impossible à régénérer à l'identique).
- **Impact** : nouvelle dépendance Pillow (image `api` à reconstruire). Les anciens logos ne sont supprimés qu'à la clôture du compte (purge S3 à ajouter avec la clôture) ; le corps de requête est reçu en entier avant le contrôle des 2 Mo (limite du proxy, comme DEC-028).


## DEC-035 — M6 : PDF figé à la validation, envoi et lien public (2026-12-03)
- **Contexte** : US-29, US-32, US-44 ; le PDF doit refléter exactement le devis figé (RG_05, RG_07) sans jamais bloquer la validation, et le lien public ne doit rien exposer d'autre que ce PDF.
- **Choix** (porteur de projet) : PDF WeasyPrint généré à la validation (SAVEPOINT : une panne n'annule pas la validation) puis rattrapé à la première demande ; gabarit Jinja (autoescape, StrictUndefined) lu sur `snapshot_legal` relu en `Decimal`, mentions B2C/B2B/TVA/RGPD codées en dur ; chargeur d'URL `data:` seul (anti-SSRF), polices et logo intégrés. Objet `pdfs/{entreprise_id}/{devis_id}.pdf`, lu via le contrat m5 (`devis_fige`, `enregistrer_pdf`, `marquer_envoye`). Jeton public : empreinte HMAC-SHA256 avec `PUBLIC_LINK_TOKEN_PEPPER`, lien valable jusqu'à la fin de validité + 30 jours (7 jours au moins), qui sert le PDF directement (no-store, noindex). « Copier le lien » et « Partager le PDF » comptent comme envoi (LIEN_PARTAGE, MANUEL) ; échec SMTP tracé ECHEC, lien révoqué, réponse 502, devis resté VALIDE.
- **Alternatives écartées** : génération à l'envoi (PDF différent selon le moment) ; page HTML publique (surface plus large) ; SHA-256 nu du jeton (rejouable hors base) ; rollback complet en cas d'échec SMTP (aucune trace).
- **Impact** : dépendances `weasyprint`, `jinja2` (Pango et HarfBuzz dans l'image, `XDG_CACHE_HOME=/tmp`) ; le service `api` du compose reçoit enfin les variables S3 (le logo 3c ne marchait pas dans Docker) et le poivre. Textes légaux provisoires, à faire valider par un juriste.

## DEC-036 — Migration 0006 : `consulter_lien_partage` utilisable (2026-12-03)
- **Contexte** : la fonction du MPD échouait à chaque appel (`expire_le` ambigu entre la colonne et le paramètre de sortie) : aucun lien public n'aurait pu être consulté.
- **Choix** (porteur de projet) : `CREATE OR REPLACE` qui ne change que cette ligne (`lien_partage_devis.expire_le`), droits et `SECURITY DEFINER` inchangés ; descente vers le texte d'origine extrait du MPD figé. Testé aller-retour.
- **Alternatives écartées** : contourner la fonction par une requête directe d'auth_user (droits élargis sur la table) ; modifier le MPD (interdit).
- **Impact** : `alembic upgrade head` obligatoire sur toute base existante (appliquée sur la base Docker locale).

## DEC-037 — E12 / E13 : aperçu isolé, envoi prérempli par le serveur, partage depuis le téléphone (2026-12-03)
- **Contexte** : US-29, US-32, US-44 côté écran ; l'aperçu affiche du HTML produit par le serveur, et les navigateurs mobiles refusent copie, partage ou ouverture d'un fichier qui ne suivent pas directement un geste de l'utilisateur.
- **Choix** (porteur de projet pour le prérempli) : `GET /devis/{id}/envoi` renvoie destinataire (email du client figé), objet et message par défaut, qui restent écrits à un seul endroit, le backend. E12 : iframe `sandbox="allow-same-origin"` sans `allow-scripts` (hauteur lue, aucun script), CSP recopiée dans le `srcdoc`, réduite par `transform` (plus lisible que `zoom` dans Chromium). PDF chargé dès l'ouverture : « PDF complet » est un vrai lien, « Partager le PDF » ouvre la feuille de partage dans le geste ; l'envoi MANUEL n'est tracé qu'après un partage réussi (annulé = rien), téléchargement sans partage de fichiers. « Copier le lien » : confirmation, création, copie, puis lien affiché avec un second bouton si le navigateur refuse la copie.
- **Alternatives écartées** : texte par défaut recopié dans le frontend (deux sources qui divergent) ; aperçu en images (pdf.js, lourd) ; tracer l'envoi avant le partage (devis marqué envoyé sans rien transmis).
- **Impact** : page de E13 sans nombre de pages (non fourni par l'API) ni « signer en ligne » (US-38, V2) ; `Bouton` accepte `ref` (React 19).

## DEC-038 — Retrait du consentement à la dictée et recherche sans accents (2026-12-03)
- **Contexte** : prérequis de M2 notés dans AVANCEMENT : retrait du consentement `TRAITEMENT_VOCAL_IA` (RGPD art. 7.3) et recherche insensible aux accents (DEC-023), indispensable à la recherche par la voix.
- **Choix** (porteur de projet pour la normalisation) : `POST /consentements/TRAITEMENT_VOCAL_IA/retrait` pose `revoque_le` (seule colonne modifiable, historique conservé, 409 s'il n'y a rien à retirer, nouveau consentement possible) ; CGU et politique ne se retirent qu'à la clôture (US-46). Migration `0007` : fonction SQL pure `normaliser_recherche` (IMMUTABLE, minuscules, `translate` des lettres latines accentuées majuscules comprises, œ/æ/ß, apostrophes typographiques), appliquée à la colonne et à la saisie dans m3, m4 et m5, index trigrammes du MPD remplacés par des index sur cette expression.
- **Alternatives écartées** : extension `unaccent` (droit d'extension sur la base managée, fonction non IMMUTABLE) ; normalisation en Python (colonne non indexable) ; retrait par `DELETE` (preuve du consentement perdue).
- **Impact** : M2 devra vérifier `TRAITEMENT_VOCAL_IA` actif avant toute ingestion : le trigger `trg_vocal_consentement` du MPD ne contrôle que les CGU et la politique. Couverture limitée à l'alphabet latin.

## DEC-039 — M2 : file sous app_user, consentement IA, simulateur et rapprochement par le code (2026-12-03)
- **Contexte** : US-08 à US-10, US-42, RG_02. Sous `app_user` (docs/03), la RLS ne montre au worker que les demandes d'une entreprise, alors qu'il dépile celles de toutes ; aucun fournisseur d'IA n'est encore contractualisé (clés, DPA).
- **Choix** (porteur de projet : fonction dédiée, consentement pour le vocal ET l'écrit, US-11 et US-12 reportés) : migration `0008`, `reclamer_demande()` SECURITY DEFINER (EXECUTE à `app_user` seul) : `FOR UPDATE SKIP LOCKED`, avance d'un cran, bail de 10 min puis reprise, ERREUR après 3 interruptions, ne rend que des identifiants ; traitement ensuite sous `tenant_transaction`. Rien ne part à l'IA sans CGU, politique et `TRAITEMENT_VOCAL_IA` actifs (revérifié par le worker). Fournisseurs derrière deux interfaces, simulateur déterministe par défaut (refusé en production) ; réponse validée sans champ prix, catalogue transmis sans prix, rapprochement refait par m3 (désignation ou alias normalisés, référence ambiguë refusée) ; brouillon A_VALIDER créé par le contrat m5. Audio reconnu à son contenu, clé S3 dérivée de l'`idempotency_key`. Conteneur `worker` (profil `ia`) avec `DATABASE_URL_APP` seule (`DATABASE_URL_AUTH` devient facultative).
- **Alternatives écartées** : réclamation sous `backoffice_user` (rôle réservé à M7/M8) ; prix ou identifiant de prestation acceptés depuis le modèle ; client détecté par l'IA (le brouillon reste sans client, choisi à la relecture).
- **Impact** : l'API, sous `app_user`, peut techniquement appeler `reclamer_demande()` (avancer une demande, lire des identifiants, jamais de contenu). Arrêter le worker Docker avant `pytest`. Objet S3 orphelin possible si la transaction échoue après le dépôt : à couvrir par la purge M8 ou une règle de cycle de vie `audios/`.

## DEC-040 — M2 frontend : file locale des dictées, suivi hors maquette, effacement à la déconnexion (2026-12-03)
- **Contexte** : US-08 à US-10 côté écran (E08, E09) ; une dictée faite sur chantier ne doit pas se perdre quand le réseau tombe, ni rester sur un téléphone partagé.
- **Choix** (porteur de projet : hors-ligne « pendant l'usage », bandeau dans la liste des devis, effacement avec avertissement) : toute capture est d'abord écrite dans IndexedDB (Dexie, base `rudder-dictees`) avec son `idempotency_key`, puis envoyée une à une, dans l'ordre, passes mises à la suite ; effacée seulement une fois reçue (200 / 202). Réseau absent, 401 ou 5xx : gardée, renvoyée à l'ouverture d'un écran connecté et à l'événement `online` ; 403 / 413 / 415 / 422 : gardée « refusée » avec le message, jusqu'à « Renvoyer » ou « Supprimer ». Écran `/devis/dictees` et bandeau de la liste des devis (hors maquette) : dictées du téléphone, en cours, ou en erreur depuis moins de 7 jours. Déconnexion : file vidée, après un avertissement s'il en reste. Limite de saisie écrite ramenée à 2 000 caractères côté API (compteur de E09).
- **Alternatives écartées** : ouverture hors-ligne de l'application (session en mémoire, à traiter dans une tranche dédiée) ; envoi direct sans file locale (dictée perdue à la première coupure) ; captures gardées après déconnexion (appareil partagé).
- **Impact** : nouvelle dépendance `dexie` (et `fake-indexeddb` en test, Blobs conservés par le setup) ; D03 (PC) non fait, la dictée restant mobile ; sans réseau, les listes déjà ouvertes restent « Chargement… » (requêtes en pause) jusqu'au retour du réseau.

## DEC-041 — M8 : purge RGPD des dictées sous backoffice_user, saisies écrites comprises (2026-12-03)
- **Contexte** : US-45 ; E27 et E29 annoncent l'effacement sous 7 jours. Le MPD décrit la purge des audios et transcriptions (commentaire §7), sans la saisie écrite, et y efface une dictée en ERREUR immédiatement, ce qui empêcherait « Réessayer » (4c).
- **Choix** (porteur de projet : écrit effacé aussi, erreur gardée 7 jours) : migration `0009` (`saisie_ecrite.texte_saisi` facultatif, `date_suppression_prevue`, `texte_supprime_le`, contraintes de cohérence, index partiel). Job `python -m app.modules.m8_jobs` (boucle horaire ou `--une-fois`), conteneur `purge` (profil `jobs`) avec `DATABASE_URL_BACKOFFICE` seule. Effacement à l'échéance, dès que le devis est clos (validé, envoyé, accepté, refusé, archivé) ou que son brouillon est supprimé. Objet S3 supprimé avant la base ; objets `audios/` orphelins supprimés après 1 h. Lecture et effacement par les contrats m2 et m5 ; compteurs par entreprise dans `journal_administration`, sans contenu.
- **Alternatives écartées** : purge par une fonction SQL (aucun accès S3) ; job sous `app_user` (rôle réservé à l'API et au worker) ; règle de cycle de vie S3 seule (la base garderait transcriptions et textes).
- **Impact** : `alembic upgrade head` et image à reconstruire ; arrêter le conteneur `purge` avant `pytest`. `DATABASE_URL_APP` devient facultative (absente du conteneur `purge`). « Réessayer » renvoie 409 une fois le contenu effacé. À la clôture d'un compte, textes et objets S3 partent au passage suivant, sous 7 jours.

## DEC-042 — Ouverture de l'application sans réseau, pour dicter (2026-12-03)
- **Contexte** : sans réseau, le refresh échouait et l'application renvoyait à la connexion (limite de DEC-040) ; de plus, le précache du service worker n'avait jamais fonctionné (entrées en double : `includeAssets` et icônes du manifeste déjà couverts par `globPatterns`), donc rien ne s'ouvrait hors ligne.
- **Choix** (porteur de projet : dictée seulement, dictées d'un autre compte effacées avec avertissement) : marqueur non secret `rudder-session-connue` (identifiants, prénom, dictée autorisée), mis à jour depuis le cache des requêtes, jamais le jeton (DEC-005). Refresh manqué faute de réseau ou sur une erreur 5xx, compte connu : état `hors-ligne`. Accueil, dictée et liste des dictées seulement ; les autres écrans disent « Indisponible hors ligne ». Nouvel essai au retour du réseau et toutes les 30 s ; 401 : connexion. Dictées marquées de leur auteur (claim `sub`), envoyées seulement sous ce compte, effacées si un autre se connecte (avertissement sur E01). Précache réparé, vérifié à chaque build (`scripts/verifier-precache.mjs`).
- **Alternatives écartées** : jeton ou refresh stocké sur le téléphone (lisible par un script injecté) ; consultation hors ligne des devis et clients (données client sur l'appareil) ; dictées d'un autre compte gardées.
- **Impact** : un tiers qui ouvre le téléphone d'un artisan sans déconnexion peut dicter, mais rien ne part sans session valide et aucune donnée du serveur n'est visible. Pas de consentement hors ligne (E27 demande le réseau). Icônes `assets/` précachées sans révision : changer leur nom si elles changent.

## DEC-043 — Mot de passe de 10 caractères minimum (2026-12-04)
- **Contexte** : la maquette E02 annonce 12 caractères, le backend (`PASSWORD_MIN_LENGTH`) et le frontend en appliquent 10 depuis M1 ; point laissé ouvert dans AVANCEMENT.
- **Choix** (porteur de projet) : 10 caractères minimum, 128 au plus, sans règle de complexité ; la jauge zxcvbn reste indicative (DEC-015). Code inchangé : `constants.py`, `openapi.json` (inscription et réinitialisation), `MOT_DE_PASSE_MIN`, jauge et E26 affichent déjà 10.
- **Alternatives écartées** : 12 caractères, comme la maquette E02.
- **Impact** : la maquette E02 est à corriger (12 → 10) ; aucune migration, aucun compte existant touché.

## DEC-044 — M2 : fournisseurs d'IA modulaires, localisation déclarée, hors UE refusé (2026-12-04)
- **Contexte** : brancher n'importe quelle IA (locale, API UE, API hors UE) sans toucher au pipeline (DEC-039), transcription et extraction réglées séparément, sans jamais affaiblir RG_02 ni le RGPD (doc 06).
- **Choix** (porteur de projet : 3 adaptateurs, profil `ia-local`, Scaleway pour la recette ; hors UE non tranché, règle la plus stricte) : `m2_ia/fournisseurs/` (registre par capacité, `AI_STT_*` / `AI_LLM_*`, `AI_PROVIDER=simulateur` gardé) ; `simulateur`, `compatible_openai` (schéma JSON strict, mode JSON ou appel d'outil), `whisper_cpp`. Chaque adaptateur déclare sa localisation ; « local » vérifié (hôte privé ou service Docker), https et clé exigés sinon, `hors_ue` refusé hors `development`, configuration invalide = worker arrêté. httpx : tentative bornée par `asyncio.timeout`, relance seulement sur réseau / 429 / 5xx, total plus court que le bail ; tout échec en `FournisseurIndisponible` générique, logs sans contenu.
- **Alternatives écartées** : faster-whisper dans le worker (image de plusieurs Go) ; SDK propres à chaque fournisseur ; option d'autorisation hors UE ; relance des 4xx.
- **Impact** : httpx passe en dépendance d'exécution (image à reconstruire). La localisation « ue » reste déclarative (DPA à tenir à jour). Réponse inexploitable non relancée automatiquement : « Réessayer ». Logs de whisper.cpp et Ollama hors de notre contrôle (pas d'impression du texte).

## DEC-045 — M5 : conditions propres à un devis, profil par défaut (2026-12-04)
- **Contexte** : DEC-033 laissait les conditions du devis (validité, délai d'intervention, paiement, pénalités, déchets) aux valeurs du profil ; le MPD les stocke déjà par devis (`NULL` = profil, figées par `valider_devis()`), l'API les acceptait, l'écran manquait.
- **Choix** (porteur de projet) : carte « Conditions du devis » dans E11 menant à une page dédiée (sans maquette), même résumé en lecture seule dans E10 validé ; durée de validité par devis seulement (30 jours par défaut, pas de migration) ; pour paiement, pénalités et déchets, « Valeur du profil » (`null`) ou « Propre à ce devis » ; le blocage « Client professionnel : pénalités » mène toujours au profil (E05). API : 1 000 caractères au plus, texte vide refusé.
- **Alternatives écartées** : durée de validité par défaut dans le profil (migration) ; champs dans E10 (écran déjà long) ; copier le profil dans le devis à la création (le brouillon ne suivrait plus le profil).
- **Impact** : un brouillon suit le profil jusqu'à sa validation, puis tout est figé (RG_05) ; nouvelle version et duplication reprennent les valeurs figées comme valeurs propres.

## DEC-046 — M7 : back-office isolé, comptes d'équipe avec TOTP, contenu métier verrouillé en SQL (2026-12-04)
- **Contexte** : US-47, US-48, US-49 ; le MPD donne à `backoffice_user` tous les droits (`USING (true)`) sans définir comment l'équipe s'authentifie ni ce qu'elle peut lire ; doc 04 flux 8 (compte `PENDING_ACTIVATION`, lien 72 h, consentements à la première connexion).
- **Choix** (porteur de projet : comptes propres + MFA, app séparée et écrans en 7b, socle US-48, verrou SQL en 0010) : application `m7_backoffice.app` (conteneur `backoffice`, profil dédié, `DATABASE_URL_BACKOFFICE` seule) ; table `membre_equipe` (Argon2 + TOTP RFC 6238 en bibliothèque standard, pas TOTP déjà utilisé refusé), créée en ligne de commande ; JWT signé par `BACKOFFICE_JWT_SECRET` (audience et type propres, 30 min, membre relu à chaque requête, secret différent exigé au démarrage). Migration 0010 : lecture de `backoffice_user` limitée par colonne (identifiants, statuts, dates, indicateurs ; ni texte, ni montant, ni client, ni empreinte), écriture retirée sur ces tables, purge M8 via fonctions `SECURITY DEFINER` booléennes. Chaque action et son entrée de `journal_administration` (auteur obligatoire, détails sans donnée personnelle) dans la même transaction, validée avant la réponse (`Depends(scope="function")`). Métriques : délai médian dictée → premier envoi, versions correctives par dossier envoyé, taux de dictées en erreur, en `Decimal`. Pilote : consentements CGU et politique demandés à la première connexion par une porte de la PWA.
- **Alternatives écartées** : routes `/admin` dans l'API publique ; secret JWT partagé ; bibliothèque TOTP externe ; filtrage du contenu dans le code seul ; consentements posés par l'équipe à la création.
- **Impact** : `alembic upgrade head` (0010) ; `BACKOFFICE_JWT_SECRET` à ajouter au `.env` avant de lancer le conteneur ; tests et préparations qui lisaient du contenu sous `backoffice_user` passent par le rôle owner. Pas de limitation du nombre d'essais de connexion (à placer au proxy en recette). Écrans B01 à B03 en tranche 7b.

## DEC-047 — M7 : écrans du back-office (B01 à B03), application Vite séparée, session en mémoire (2026-12-04)
- **Contexte** : tranche 7b (DEC-046) ; les écrans B01 à B03 n'ont pas de place dans la PWA des artisans ; aucune maquette pour la connexion de l'équipe ni pour l'emplacement des métriques US-48.
- **Choix** (porteur de projet : config Vite séparée, session en mémoire, usage dans le panneau du pilote, champs de la maquette en B02) : `vite.backoffice.config.ts` (racine `backoffice/`, alias `/src`, sortie `dist-backoffice/`, port 5175, proxy `/bo-api`, sans PWA) et client typé par `openapi-backoffice.json` (test : fichier à jour, chemins disjoints de l'API publique) ; jeton d'équipe en mémoire seulement (rechargement ou 30 min : mot de passe + TOTP redemandés, un 401 ferme la session) ; bloc « Usage (30 j) » dans la fiche B01 ; B02 crée le compte à la fin de l'étape 2 (logo déposé juste après, catalogue en étape 3) ; frise « Onboardé » = mot de passe choisi ; actions ajoutées hors maquette : Suspendre, Renvoyer l'invitation. « Bientôt » : paramètres, notifications, contacter, clôturer, SIRET vérifié, brouillon, catalogue type, recherche du journal.
- **Alternatives écartées** : seconde entrée dans la config de la PWA (risque de code back-office dans le bundle artisan) ; jeton en `sessionStorage` ; page de métriques dédiée ; tous les champs de E03–E05 en B02.
- **Impact** : `npm run dev:backoffice` / `build:backoffice` / `api:types:backoffice` ; `dist-backoffice/` à servir à part, accès restreint ; le registre « Bientôt » accepte les écrans `B`.

## DEC-048 — M2 : IA locale de test (whisper.cpp en Docker, Ollama de la machine, worker hors Docker) et consigne d'extraction renforcée (2026-12-04)
- **Contexte** : demande du porteur de projet : une IA locale réellement utilisable pour les essais. Machine sans GPU, 16 Go libres ; Ollama déjà installé (`qwen2.5:7b`), à l'écoute de 127.0.0.1 seulement. Premier essai réel : la consigne laissait le modèle rattacher un article hors catalogue à une prestation voisine (prix du catalogue appliqué à tort) et oublier des lignes ; il recopiait aussi la désignation du catalogue sans remplir la référence.
- **Choix** : whisper.cpp (service `whisper` existant, modèle `small`) publié sur 127.0.0.1:8090 seulement ; worker lancé hors Docker par `backend/scripts/worker_ia_locale.sh` (whisper, Ollama, modèle et configuration contrôlés ; `--verifier` sans traitement) avec `qwen2.5:7b` en schéma JSON strict, 240 s × 2 tentatives, bail de 20 min. Consigne : une ligne par élément demandé, y compris hors catalogue ; référence seulement pour la même prestation (doute → null) ; objet sans nom de personne ; un exemple court. Rapprochement : sans référence reconnue, la désignation est essayée par m3 (identité exacte normalisée, jamais un terme voisin). Essai réel à la demande : `RUDDER_IA_LOCALE=1 pytest tests/test_ia_locale.py` (écrit et vocal, voix de synthèse piper de 19 Ko).
- **Alternatives écartées** : service `ollama` en Docker (image d'environ 3,5 Go, modèle de 4,7 Go retéléchargé) ; Ollama ouvert sur 0.0.0.0 (réglage système, exposé au réseau) ; worker Docker en `network_mode: host` ; référence remplie par rapprochement approché (risque de prix appliqué à tort, RG_02).
- **Impact** : le garde-fou compose accepte un port pour whisper, sur la boucle locale seulement. Sur processeur : transcription 2 à 3 s, extraction 30 à 90 s par dictée. Le worker local dépile la base du `.env` : arrêter le conteneur `worker` avant ; ne pas le lancer sur la base de développement sans décision du porteur de projet.

## DEC-049 — M2 : client, type et adresse cités dans la dictée, mots mal transcrits compris par l'IA (2026-12-04)
- **Contexte** : premier essai de l'artisan en IA locale : « Pause de 20 mètres carrés de Carlogges pour M. … » ; l'IA ne renvoyait qu'un objet et des lignes (nom interdit dans l'objet), le client cité était perdu et les mots déformés n'étaient pas compris. Doc 04 (séquence 2) prévoit un « client détecté » ; la maquette E10 bis 1 et 2 montre le nom et l'adresse cités.
- **Choix** (porteur de projet) : l'IA relève `client`, `type_client` (PARTICULIER / PRO) et `adresse_chantier` ; un élément mal formé est ignoré, jamais bloquant. Rattachement par le code (m4 `client_au_nom`) seulement si UNE fiche active porte exactement ce nom (civilité, ordre, accents, casse ignorés) ; jamais de client créé par l'IA. Stockage sur `demande_source` (migration 0011), effacé avec le texte par `effacer_dictee()` et jamais écrit après lui ; illisible par `backoffice_user`. La consigne demande à l'IA de comprendre les mots déformés d'après le catalogue (ligne marquée « à vérifier ») ; en amont, whisper.cpp reçoit les désignations et alias du catalogue en amorce (`prompt`, jamais de nom de client). E10 bis : nom et adresse cités en titre, fiche client ou chantier préremplie, recherche amorcée ; extrait audio en « Bientôt » (US-13).
- **Alternatives écartées** : création automatique du client (doublons avec des noms mal transcrits) ; rapprochement approché (« M. Dupont » → « DUPONT Jean ») ; colonnes sur le devis (conservées au-delà de 7 jours) ; liste des clients envoyée au transcripteur ; amorce transmise à l'adaptateur compatible OpenAI avant vérification chez Scaleway.
- **Impact** : `GET /demandes/{id}` rend les éléments cités, `DevisDetail` sa `demande_source_id`. Sur processeur, extraction de 60 à 120 s par dictée. Avant la recette : vérifier le champ `prompt` chez Scaleway, puis l'activer dans l'adaptateur.

## DEC-050 — M2 : remarques de la dictée en note interne, antisèche pendant l'enregistrement, essai sur téléphone (2026-12-05)
- **Contexte** : demande du porteur de projet : essayer ce soir une dictée jusqu'au PDF depuis son téléphone, avec le moins de friction possible ; ce que l'artisan dit en dehors des prestations (accès, horaires, matériel) était perdu.
- **Choix** (porteur de projet) : l'IA relève `remarques` (sans prix, 1 000 caractères au plus) ; le worker les écrit en note du devis (`piece_jointe_note` de type NOTE) par le contrat m4 `ajouter_note_devis`, jamais directement ; `DevisDetail.notes`, carte « Remarques » de E10 : note interne, jamais imprimée (RG_07). Antisèche sur E08 pendant l'enregistrement seulement (Client • Travaux • Quantités • Remarques, apparition en cascade, repère mis en avant à tour de rôle, sans animation si elle est désactivée). Téléphone : serveur Vite HTTPS sur le Wi-Fi local (`npm run telephone`, port 5174, certificat autosigné de 30 jours, `scripts/certificat-telephone.sh`) ; worker local qui garde le modèle Ollama en mémoire ; catalogue de démonstration `tests/fichiers/catalogue_artisan.csv`.
- **Alternatives écartées** : remarques sur le devis ou dans le PDF (mentions libres de l'IA, RG_07) ; colonne nouvelle sur `devis` (table de notes déjà prévue par le MPD) ; tunnel public vers le poste (données exposées hors du réseau local) ; certificat d'une autorité locale à installer sur le téléphone.
- **Impact** : aucune migration. Le micro du téléphone exige HTTPS, d'où le certificat à accepter une fois. Répétition complète sur une pile jetable : dictée de synthèse → 6 lignes sur 6 au prix du catalogue, note « Accès par la cour, prévoir une bâche. », devis D-2026-001 validé, PDF sans la note.

## DEC-051 — M5 : révision guidée d'un devis dicté, une carte par étape (2026-12-05)
- **Contexte** : demande du porteur de projet : valider les champs page par page plutôt que tout sur E10. La maquette prévoit E10 bis en « révision guidée » (annotation 37-276 : une carte à la fois, 1 Client · 2 Chantier · une ligne par carte · Oublis possibles, puis E11) ; le signalement « faible confiance » de l'IA était stocké mais jamais affiché ni levé.
- **Choix** (porteur de projet) : `/devis/:id/revision/:etape` pour les devis dictés seulement (« Vérifier le devis » à la fin de la dictée ; E10 reste la vue d'ensemble, bandeau « Reprendre la révision guidée ») ; barre « Étape n sur N », carte qui glisse vers le haut puis carte suivante. `PATCH …/lignes/{id}` accepte `verifiee: true` (seulement `true`) : « Valider la ligne » retire le signalement, jamais remis ; reprise au client s'il manque, sinon à la première ligne encore signalée. Dernière étape : suggestions en « Bientôt » (US-21, V2), ajout à la main.
- **Alternatives écartées** : révision imposée aux devis manuels (lignes déjà choisies une à une) ; progression gardée dans l'adresse seulement (perdue en revenant par la liste) ; colonne « vérifiée » par ligne (migration pour une information que le signalement porte déjà).
- **Impact** : à la reprise, les lignes jamais signalées sont considérées comme vues ; E11 les montre toutes avant la validation explicite (RG_01). Une modification par E10 bis ligne vaut aussi vérification.

## DEC-052 — M2 : l'IA énumère les travaux avant les lignes, filet de sécurité dans le code (2026-12-06)
- **Contexte** : en répétition, « le raccordement de la hotte » (hors catalogue) était omis ; le modèle signalait rarement une quantité « environ ». Demande du porteur de projet : corriger, puis éprouver l'IA sur un corpus de dictées d'artisans.
- **Choix** : la consigne demande d'abord `travaux` (chaque demande, mots de l'artisan, fourniture citée avec sa pose à part) puis une ligne par travail avec son numéro `travail` ; une ligne du catalogue « dite autrement » (pluriel, sans verbe) y est rattachée, exemples hors catalogue de démonstration. `Extraction` ajoute une ligne « à vérifier » (quantité 1, sans prix, RG_02) pour tout travail sans ligne et signale les quantités approximatives (« environ », « à peu près »…) ; rien si un numéro manque ou déborde. Corpus de 25 dictées (`tests/test_ia_corpus.py`, à la demande, IA locale ou fournisseur configuré) avec écarts par cas. Clé d'API illisible (non ASCII, espace, « < > ») refusée au démarrage.
- **Alternatives écartées** : relancer le modèle quand il oublie (double latence) ; rapprochement approché dans le code (risque de mauvais prix) ; régler la consigne sur le petit modèle local.
- **Impact** : consigne plus longue (latence locale ×1,5 à ×2). Corpus sur `qwen2.5:7b` : 4 dictées parfaites sur 9 mesurées (87 s en moyenne), rapprochement trop prudent et une erreur de prestation voisine ; 16 cas interrompus par une clé d'exemple recopiée dans `.env`. Sur Gemini (`gemini-4-hydrogen`, clé payante, développement seulement) : 15 dictées parfaites sur 17 mesurées (28 s en moyenne), aucun prix inventé ni repris ; 2 écarts discutables (note « ne pas peindre le plafond », pose du tableau électrique séparée de la fourniture), 8 dictées non passées (arrêt demandé).

## DEC-053 — Accueil E07 : chiffres comptés par l'API, le reste en « Bientôt » (2026-12-06)
- **Contexte** : l'accueil était provisoire ; la maquette E07 (23-2) montre des chiffres sans story (CA du mois, dossiers en cours, planning, « Mon compte ») et des chiffres réels (clients, devis à valider, prix à renseigner). Les listes `/clients` et `/devis` s'arrêtent à 200 : y compter donnerait un faux chiffre au-delà.
- **Choix** (porteur de projet, option A) : deux routes de comptage en lecture, sous RLS : `GET /devis/compteurs` (m5 : devis à valider, lignes au prix à renseigner et devis concernés, plus récent d'entre eux, devis en préparation seulement, archivés exclus) et `GET /clients/compteur` (m4 : clients actifs). Accueil : nom, abonnement, date, raccourcis Clients et Devis chiffrés, bandeau « n prix à renseigner » vers le devis concerné ; les quatre éléments sans story en « Bientôt » (`e07.*`) ; menu ☰ en fenêtre flottante sur fond flouté (`ui/FenetreFlottante`, demande du porteur de projet : modale accessible, Échap, clic sur le fond, focus gardé puis rendu ; catalogue, dictées, profil, confidentialité, déconnexion) ; « Nouveau devis » fixé en bas. Hors ligne, aucun compteur n'est demandé.
- **Alternatives écartées** : compter sur les listes avec « 200+ » au plafond (bandeau prix impossible) ; une route « tableau de bord » unique (mêlerait m4 et m5) ; catalogue en raccourci (absent de la maquette, gardé dans le menu).
- **Impact** : aucune migration ; compteurs relus à chaque retour sur l'accueil. Déconnexion et catalogue passent par le menu.

## DEC-054 — M2/M1/M7 : notifications de traitement (US-11) et signalements d'erreur IA (US-12) (2026-12-06)
- **Contexte** : US-11 (prévenir l'artisan quand une dictée passe en `PRET` ou `ERREUR`) et US-12 (signaler une erreur IA visible par l'équipe), arbitrés le 2026-12-04.
- **Choix** : migration `0012` (`utilisateur.notifications_email_actives` vrai par défaut, `demande_source.notification_vue_le` pour le bandeau in-app réinitialisé au « Réessayer », `signalement_ia.objet` sur liste fermée + contrainte `commentaire` ≤ 1 000 car. ; `GRANT SELECT (objet, commentaire)` à `backoffice_user`, transcriptions/audios restant verrouillés). `m1_auth` expose `PATCH /me/preferences` et le contrat `destinataire_notification()` ; le worker `m2_ia` envoie un e-mail neutre hors transaction (sans contenu métier, échec SMTP non bloquant) ; `m2_ia` expose `POST /demandes/{id}/notification-vue` et `POST /demandes/{id}/signalements` (plafonné à 5, après traitement) ; `m7_backoffice` expose `GET /admin/signalements` affiché dans B01.
- **Alternatives écartées** : Web Push (complexité VAPID / iOS hors V1) ; ouvrir toute la table `signalement_ia` ou la transcription au back-office ; bloquer le traitement sur échec SMTP.
- **Impact** : le conteneur `worker` reçoit les variables SMTP et `FRONTEND_URL` ; interrupteur dans E29, bandeau dans les écrans protégés, bouton « Signaler une erreur de l'IA » sur Suivi, E10 et E10 bis.

## DEC-055 — M1/M7 : portabilité RGPD en ZIP et clôture/anonymisation avec purge S3 (US-46) (2026-12-06)
- **Contexte** : US-46 (export des données et suppression/anonymisation du compte depuis E29 et B01) et purge S3 des anciens logos signalée en DEC-034.
- **Choix** : migration `0013` enrichissant `cloturer_et_anonymiser_compte` (purge `saisie_ecrite`, éléments cités `demande_source`, révocation `session_auth`, refus si déjà `CLOTURE`) et ajoutant `cloturer_compte_equipe(uuid, uuid, text)` (`backoffice_user` seul, motif obligatoire) et `cloturer_mon_compte()` (`app_user` seul, propriétaire vérifié, scopé à `app_entreprise_id()`). Export `GET /me/export` en `.zip` (`donnees.json` en `Decimal` texte sans secrets + `catalogue.csv`, `clients.csv`, `devis.csv` neutralisés contre l'injection Excel + `LISEZMOI.txt`), alimenté par des contrats lecture seule de m3, m4 et m5. Clôture `POST /me/cloturer` (mot de passe + `SUPPRIMER`) et `POST /admin/pilotes/{id}/cloturer` (motif) déclenchant la purge S3 de `medias/{eid}/` (tous les logos, anciens compris) et `audios/{eid}/`, sans jamais toucher à `pdfs/{eid}/` (conservation légale 10 ans, art. L.123-22 C. com.).
- **Alternatives écartées** : JSON seul sans CSV ouvrables dans Excel ; suppression des devis validés ou de leurs PDF ; accès SQL direct d'un module aux tables d'un autre pour l'export.
- **Impact** : `e29.export`, `e29.suppression` et `b01.cloturer` retirés de `bientot.ts` ; point ouvert DEC-034 sur les anciens logos S3 clos.

## DEC-056 — M3/M7 : catalogues de départ par métier sans prix et alias vocaux (US-26, US-27) (2026-12-06)
- **Contexte** : US-26 (catalogues types par métier BTP sur E16, E17 et B02) et US-27 (gestion des alias / synonymes vocaux exploités par l'extraction IA) ; la table `alias_prestation` et sa lecture par `m3.contexte_extraction` / `m3.rapprocher` existaient déjà dans le MPD.
- **Choix** : migration `0014` ajoutant `prestation_catalogue.metier` (nullable, contrainte `ck_cat_metier` sur 8 codes BTP) + index `ix_cat_metier_actif` et `ix_alias_prestation_id`. Module `m3_catalogue/metiers.py` fournissant 7 catalogues BTP prêts à charger (`PLOMBERIE`, `ELECTRICITE`, `PEINTURE`, `MACONNERIE`, `CARRELAGE`, `MENUISERIE`, `PLATRERIE`) avec alias vocaux par défaut et **strictement sans prix** (`prix_unitaire_ht = None`, `prix_a_confirmer = True`, RG_02) ; chargement idempotent (`ON CONFLICT DO NOTHING` pour ne jamais écraser un tarif existant). API : `GET /catalogue/metiers`, `POST /catalogue/metiers/{code}`, filtre `GET /prestations?metier=...`, recherche `q` étendue aux alias vocaux (normalisation sans accents), CRUD des `alias` (max 20, conflit 409 sur `uq_alias_terme`) sur `POST/PATCH /prestations`. Back-office B02 : `GET /admin/catalogue/metiers` et `POST /admin/pilotes/{id}/catalogue-metier` (journalisé `CATALOGUE_METIER_PILOTE`, compteurs seuls).
- **Alternatives écartées** : proposer des prix moyens indicatifs dans les catalogues types (contraire à RG_02) ; table de catalogues globaux en base plutôt qu'un référentiel versionné dans le code (complexité superflue en V1) ; routes séparées `POST/DELETE /prestations/{id}/alias` alors que le remplacement atomique sur la fiche est plus simple côté mobile.
- **Impact** : `e16.catalogue-type`, `e16.metiers`, `e17.filtres-metier`, `e17.alias` et `b02.catalogue-type` retirés de `bientot.ts` ; l'export RGPD (`catalogue.csv` / `donnees.json`) inclut aussi `metier`.

## DEC-057 — M4/M5 : dossier client simplifié (US-34) et photos/notes S3 (US-35) (2026-12-06)
- **Contexte** : US-34 (devis d'un client sur E19 et filtre « Devis en cours » sur E18) et US-35 (photos et notes de chantier sur E19 et E10 bis 1a), sur la table `piece_jointe_note` déjà présente au MPD (sans migration).
- **Choix** : contrat lecture seule `m5_devis.contrat` (`devis_en_cours_par_client`, `devis_du_client`) consommé par `m4_clients` (isolation respectée) ; `GET /clients` paginé via `decalage` + filtre `avec_devis_en_cours` + `nb_devis_en_cours` ; `GET /clients/{id}` renvoie aussi `devis` et `pieces`. Photos (`m4_clients/photo.py`) : PNG/JPG ≤ 5 Mo reconnus à la signature, réencodés par Pillow sans EXIF/GPS (1600 px max), rangés sous `medias/{entreprise_id}/pieces/` (donc automatiquement purgés à la clôture RGPD US-46), lus par `GET /pieces/{id}/contenu` sous RLS et supprimables via `DELETE /pieces/{id}` (nettoyage S3 en arrière-plan).
- **Alternatives écartées** : URLs S3 publiques ou présignées longue durée (fuite hors session) ; accès SQL direct de `m4_clients` à la table `devis`.
- **Impact** : `e18.devis-en-cours`, `e19.photos-notes`, `e19.historique` et `e10bis1a.photos` retirés de `bientot.ts` ; E18 paginé sans plafond à 200 (« Afficher plus »).

## DEC-058 — Accueil E07 complet, Mon compte E21, Planning E22, scans IA E04/E05 et itinéraire E19 (2026-12-08)
- **Contexte** : levée des 7 « Bientôt » demandés : les 4 éléments de l'accueil E07 (`e07.chiffre-du-mois`, `e07.dossiers-en-cours`, `e07.planning`, `e07.mon-compte`), les scans IA `e04.scan-attestation` et `e05.scan-rib`, et `e19.itineraire`.
- **Choix** :
  - `GET /devis/compteurs` étendu (`chiffre_du_mois_ttc` en `Decimal` sur les devis émis du mois en `Europe/Paris`, `dossiers_en_cours` incluant `BROUILLON`, `A_VALIDER`, `VALIDE`, `ENVOYE`, plus `devis_acceptes`, `devis_refuses`, `taux_acceptation` pour E21).
  - Module dédié `m9_planning` + migration `0015` (`intervention` sous `FORCE RLS`, aucun droit pour `backoffice_user` / `auth_user`, rattachements vérifiés via le contrat `m4_clients`), écran E22 (`/planning`) et compteur du jour sur E07.
  - Scans IA (`m2_ia/documents.py` exposé par contrat dans `m1_auth/router_profil.py`) : traitement synchrone en mémoire sans stockage S3 ni BDD (RGPD), validation au contenu PNG/JPG/PDF ≤ 5 Mo, contrôle IBAN mod 97 déterministe en Python, pipeline hybride (PDF natif via `pypdf` + LLM configuré ou heuristique ; images via modèle vision local gratuit Ollama `qwen2.5vl`/`llama3.2-vision` ou compatible OpenAI UE ; simulateur déterministe en dev/tests), aucune écriture automatique en base (RG_01).
  - Itinéraire E19 (`FenetreItineraire`) : sélecteur de destination (chantiers + facturation) ouvrant Google Maps, Apple Plans ou Waze par liens HTTPS universels sans clé API ni traceur.
- **Alternatives écartées** : stocker les attestations/RIB sur S3 (inutile et plus lourd RGPD) ; calcul du taux d'acceptation ou des montants côté frontend (contraire à RG_03) ; SDK cartographique payant pour l'itinéraire.
- **Impact** : 7 entrées retirées de `frontend/src/bientot.ts` (19 restantes) ; l'accueil E07 n'a plus aucun élément « Bientôt ».

## DEC-059 — Levée des 19 derniers « Bientôt » (0 restant sur PWA et back-office) (2026-12-08)
- **Contexte** : fin complète des 19 derniers éléments marqués « Bientôt » dans `frontend/src/bientot.ts`, après arbitrage du porteur de projet sur 3 points : (1) envoi par e-mail d'une copie PDF horodatée d'acceptation sans prestataire eIDAS payant ; (2) réponse du client (`ACCEPTE` / `REFUSE` + motif facultatif) directement depuis le lien public `/public/devis/:jeton` ; (3) remplissage SIRET via l'API officielle publique gratuite Annuaire des Entreprises (`recherche-entreprises.api.gouv.fr`, données INSEE Sirene sans clé).
- **Choix** :
  - **Migration `0016_fin_bientot.py`** (idempotente) : `entreprise.autres_assurances` (`jsonb`) et `entreprise.acompte_pourcentage_defaut` (`numeric(5,2)`) + droits `UPDATE` par colonne pour `app_user` ; `devis.motif_refus`, `devis.acompte_pourcentage`, `devis.montant_acompte_ttc` ; `membre_equipe.notifications_lues_le` ; `valider_devis` fige `autres_assurances`, `acompte_pourcentage` et `montant_acompte_ttc` dans `snapshot_legal` ; fonctions `SECURITY DEFINER` `info_lien_partage(char(64))` et `repondre_lien_partage(char(64), varchar(10), text)` accordées uniquement à `auth_user` (RLS intact).
  - **Tranche 1 (D06 & E15)** : barre d'indicateurs réels sur D06 (`useCompteursDevis`), modale `FenetrePlanifier` sur E15 reliée à `POST /interventions`.
  - **Tranche 2 (audio & motif de refus)** : `GET /demandes/{id}/audio` + composant `ExtraitDictee` (E10 bis 1/2 et révision guidée, dégradé proprement après purge RGPD 7 j) ; `motif` sur `POST /devis/{id}/refuser` ; routes publiques `GET /public/devis/{jeton}/info` et `POST /public/devis/{jeton}/reponse` + page `/public/devis/:jeton` (`ReponsePublique.tsx`).
  - **Tranche 3 (assurances, acomptes & copie confirmée)** : RC Pro et Multirisque pro (`autres_assurances`) sur E04 ; acompte par défaut sur E05 et acompte par devis sur E11 calculé uniquement côté serveur en `Decimal` (RG_03), imprimé sur le PDF et affiché sur E15 ; `POST /devis/{id}/copie-acceptee` envoyant une copie PDF horodatée de confirmation d'acceptation par e-mail au client.
  - **Tranche 4 (import PDF catalogue & suggestions d'oublis)** : `POST /catalogue/import-pdf/analyser` (extraction en mémoire sans stockage, validation humaine obligatoire RG_01) et écran `/catalogue/import-pdf` ; `GET /devis/{id}/suggestions-oublis` (RG_02 strict : l'IA ne renvoie aucun prix, rapprochement exclusif avec le catalogue via `m3.rapprocher` / `m3.trouver_prestation_active`) et composant `SuggestionsOublis` sur E10 et E10 bis 6.
  - **Tranche 5 (Sirene)** : `app/core/sirene.py` interrogeant `recherche-entreprises.api.gouv.fr` après contrôle Luhn, exposé via `GET /entreprise/sirene/{siret}` (E03) et `GET /admin/sirene/{siret}` (B02).
  - **Tranche 6 (back-office B01–B03)** : recherche `q` sur `GET /admin/journal` et `GET /admin/journal/export` ; `POST /admin/pilotes/{id}/contacter` (journalisé sans corps de message) ; `GET /admin/notifications` et `POST /admin/notifications/lues` (cloche d'en-tête) ; `GET /admin/membres`, `PATCH /admin/moi`, `POST /admin/membres/{id}/desactiver` et page `/parametres` ; brouillon local `localStorage` sur B02.
- **Alternatives écartées** : prestataire de signature électronique payant en V1 ; stockage S3 des PDF importés pour le catalogue ; laisser le LLM suggérer des prix sur les oublis (interdit par RG_02).
- **Impact** : `frontend/src/bientot.ts` est désormais vide (**0 élément « Bientôt »** restant sur toute l'application et le back-office). Schémas OpenAPI (`openapi.json`, `openapi-backoffice.json`) et types TS régénérés.

## DEC-060 — V1.5 : gabarit PC adaptatif D00–D20, hub Paramètres E20/D11 et cache hors ligne étendu (2026-12-11)
- **Contexte** : déploiement des écrans et de l'ergonomie V1.5 (desktop PC ≥ 1024 px, écran central Paramètres et consultation hors ligne des devis, clients et catalogue).
- **Choix** :
  - `GabaritApplication` (`D00`) enveloppant `RouteProtegee` : transparent sur mobile (`< 1024 px` ou `jsdom`) afin de ne pas altérer la PWA terrain, et barre latérale fixe `#17243A` sur desktop (`>= 1024 px`) avec élargissement des conteneurs principaux (`lg:max-w-5xl` / `lg:max-w-none`).
  - Hub `Paramètres` (`/parametres`, `E20`/`D11`) centralisant identité, assurances, paiement/TVA, équipe, abonnement Stripe, confidentialité RGPD, relances automatiques (`GET/PATCH /entreprise/relances`) et facturation électronique PDP (`pdp_active`, `pdp_identifiant_tiers`).
  - Cache local Dexie (`rudder-cache-hors-ligne`) scopé par `utilisateur_id` pour devis, clients et prestations : synchronisation silencieuse (`SynchroHorsLigne`), lecture seule avec bandeau `BandeauLectureHorsLigne` lorsque la session est `hors-ligne`, purge complète à la déconnexion (`viderCacheHorsLigne()`).
- **Alternatives écartées** : dupliquer toutes les pages mobile/PC dans deux arborescences distinctes ; autoriser des écritures hors ligne sur devis/clients (conflits de numérotation `RG_04` et de totaux `RG_03`).
- **Impact** : ergonomie PC native sans régression mobile ; consultation hors ligne fiable et cloisonnée par compte.

## DEC-061 — V2 M1/M5/M4 : multi-utilisateurs (US-03), avenants (US-22) et dossier client complet (US-36) (2026-12-11)
- **Contexte** : ouverture de la collaboration multi-utilisateurs en entreprise, émission d'avenants rattachés à un devis et dossier client unifié.
- **Choix** :
  - Migration `0017` : jetons `INVITATION_COLLABORATEUR` (validité 72 h), fonctions `SECURITY DEFINER` (`inviter_collaborateur`, `modifier_role_utilisateur`, `revoquer_collaborateur`, `accepter_invitation_collaborateur`), routes `/equipe/*` + `/auth/accepter-invitation` et écrans `Equipe.tsx` (`E06`) & `AccepterInvitation.tsx`. Seul le rôle `PROPRIETAIRE` gère l'équipe.
  - Avenants `US-22` : `devis.type_devis` (`STANDARD` / `AVENANT`) et `devis_principal_id` ; `POST /devis/{id}/avenant` autorisé uniquement sur un devis `STANDARD` validé, envoyé ou accepté ; numérotation continue commune `D-AAAA-NNN` (`RG_04`) et mention `AVENANT` sur le PDF.
  - Dossier client complet `US-36` : endpoint agrégé `GET /clients/{id}/dossier-complet` via les contrats lecture seule `m5_devis`, `m9_planning` et `m10_facturation` (4 indicateurs `Decimal`, factures, interventions et chronologie unifiée) affiché dans `FicheClient.tsx`.
- **Alternatives écartées** : séquence de numérotation séparée `AVN-*` (moins lisible côté artisan qu'une série continue `RG_04`) ; accès SQL croisé entre `m4_clients` et les tables des autres modules.

## DEC-062 — V2 M6/M8 : relances manuelles et automatiques de devis (US-37) (2026-12-11)
- **Contexte** : relancer les clients après l'envoi d'un devis resté sans réponse.
- **Choix** :
  - Table `relance_devis` sous `FORCE RLS`, réglages par entreprise (`relances_auto_actives`, `relances_delais_jours`, `relances_max`, `relances_message_defaut`) et par devis (`relances_actives`, `relances_delais_jours`), avec réclamation sans verrou bloquant via `reclamer_relances_dues(integer)`.
  - Job périodique dédié `app.modules.m8_jobs.relances` (`--une-fois` ou boucle horaire) ouvrant une transaction `FORCE RLS` par entreprise et déléguant à `m6.envoyer_relance_auto` ; routes artisan `GET/POST /devis/{id}/relances` et `/relancer`. Dès que le devis sort de `ENVOYE` (accepté, refusé, archivé), aucune relance automatique ne part.
- **Alternatives écartées** : planifier des tâches différées en mémoire non persistantes ; relancer sans opt-out par devis.

## DEC-063 — V2 M6 : signature électronique simple (SES) conforme eIDAS + OTP Email/SMS (US-38) (2026-12-11)
- **Contexte** : recueillir nativement le consentement et la signature électronique sur `/public/devis/:jeton`, sans dépendance à un prestataire externe payant en V2.
- **Choix** :
  - Tables `signature_otp` et `signature_devis` sous `FORCE RLS`, avec opérations publiques bornées par des fonctions `SECURITY DEFINER` pour `auth_user` (`creer_otp_signature`, `valider_otp_et_signer_devis`, `enregistrer_pdf_signe_public`, `consulter_pdf_signe_public`).
  - Parcours en 2 temps sur `ReponsePublique.tsx` : saisie du signataire + tracé tactile/souris `SignatureCanvas.tsx` (PNG vérifié via Pillow) + case « Bon pour accord », puis code OTP à 6 chiffres envoyé par e-mail ou SMS (`app/core/sms.py`, `simulateur` en local / `http` en prod).
  - Génération d'un PDF signé contenant le certificat eIDAS (horodatage UTC, canal OTP, empreintes SHA-256 du PDF original et du PDF signé, hash IP), stocké sur S3 (`{eid}/{devis_id}_signe.pdf`) et envoyé par e-mail avec copie aux deux parties.
- **Alternatives écartées** : QES / prestataire externe coûteux dès V2 ; stockage direct d'un PDF modifiable sans empreinte cryptographique ni vérification OTP.

## DEC-064 — V2 M10 : facturation complète, format hybride Factur-X EN 16931 et adaptateur PDP partenaire (US-39, US-41) (2026-12-11)
- **Contexte** : couvrir le cycle de facturation (acompte, situation, solde, finale, avoir) avec génération native Factur-X PDF/A-3 + XML CII EN 16931 et connexion API vers une Plateforme Agréée (PDP) partenaire, sans devenir soi-même PDP.
- **Choix** :
  - Migration `0018` et module `m10_facturation` (`FORCE RLS`) : calcul serveur `Decimal` `ROUND_HALF_UP`, émission explicite (`F-AAAA-NNN`) et avoir (`AV-AAAA-NNN`) gapless via `compteur_numerotation` + `emettre_facture()`, trigger `trg_facture_immuable`, suivi des règlements (`reglement_facture`) et inclusion dans l'export RGPD (`factures.csv`).
  - Générateur XML `m10_facturation/facturx.py` (CrossIndustryInvoice EN 16931) embarqué dans le PDF WeasyPrint en pièce jointe `factur-x.xml` via `pypdf` (`rendu.py`).
  - Adaptateur `m10_facturation/pdp.py` (`PDP_PROVIDER=simulateur` local ou `http` avec clé Bearer `PDP_API_URL` / `PDP_API_KEY`) : dépôt (`POST /factures/{id}/transmettre-pdp`) et suivi d'état (`DEPOSEE`, `ACCEPTEE_PDP`, `REJETEE_PDP`, `ENCAISSEE`).
- **Alternatives écartées** : devenir PDP immatriculée DGFiP en propre ; déléguer la génération du PDF et du XML à un SaaS payant externe.

## DEC-065 — V2 M11 : abonnement Stripe Billing 19,99 € HT / 23,99 € TTC, CB & SEPA, essai 14 jours (US-49 V2) (2026-12-11)
- **Contexte** : monétisation de Rudder par abonnement unique à 19,99 € HT/mois (23,99 € TTC), carte bancaire et prélèvement SEPA, avec 14 jours d'essai gratuit.
- **Choix** :
  - Tables `abonnement_stripe` et `facture_abonnement` (`FORCE RLS`), table technique `stripe_webhook_event` (idempotence des événements) accessible uniquement via `traiter_webhook_stripe()` sous `auth_user` + `synchroniser_abonnement_tenant()`.
  - Statuts `ESSAI` et `ACTIF` autorisant la validation de devis (`trg_devis_garde` et `m5_devis`) et l'émission de factures (`m10_facturation`) ; `IMPAYE`, `SUSPENDU` et `ANNULE` bloquent les nouvelles validations/émissions (409 Conflict).
  - Client `stripe_client.py` (`STRIPE_MODE=simulateur` en local ou `stripe` réel via API Checkout/Portail), vérification HMAC-SHA256 en temps constant de `Stripe-Signature` (`POST /webhooks/stripe`), et intégration UI dans `MonCompte.tsx` (`E21`/`D10`).
- **Alternatives écartées** : gestion multi-paliers complexe ; écriture directe sur `entreprise.statut_abonnement` par `app_user` sans passer par webhook HMAC ni back-office.

## DEC-066 — Outillage : graphe de connaissances graphify, local et non versionné (2026-12-11)
- **Contexte** : le dépôt dépasse 400 fichiers utiles ; retrouver un appelant, un contrat ou une décision coûtait de nombreuses recherches.
- **Choix** : `graphifyy[sql]` en outil `uv` (hors dépendances du produit), extraction locale sans LLM, `.graphifyignore` (skills tierces, `.mcp.json`, exports OpenAPI, binaires), `graphify-out/` ignoré par Git, section `## graphify` de CLAUDE.md et hooks non bloquants, sans effet si l'outil est absent.
- **Alternatives écartées** : versionner `graph.json` (plus de 7 Mo réécrits à chaque mise à jour) ; extraction sémantique des docs par LLM (coût en jetons) ; hook Git post-commit ; mode `--strict`, qui bloque des lectures.
- **Impact** : `graphify update .` après une modification du code. Le SQL des migrations `0002+` n'est pas indexé : `backend/alembic/versions/` reste la source de vérité.

## DEC-067 — M10 : assurance décennale figée sur les factures, indemnité de 40 € réservée aux professionnels (2026-12-11)
- **Contexte** : la décennale figurait sur les devis, mais ni sur le PDF des factures ni dans leur `snapshot_legal` (RG_07) ; l'indemnité de recouvrement s'affichait aussi pour les particuliers.
- **Choix** : migration `0019` : `emettre_facture` fige les six champs `decennale_*` / `soumis_decennale`, comme `valider_devis` ; le gabarit lit uniquement le `snapshot_legal`.
- **Alternatives écartées** : lire l'entreprise au moment du rendu (la mention changerait après l'émission, RG_05) ; recopier toute la fonction SQL dans la migration (relue depuis `0018`, qui reste figée).
- **Impact** : `alembic upgrade head` et image `api` à reconstruire. Une facture émise avant `0019` reste sans la mention ; la corriger passe par un avoir.

## DEC-068 — Packaging multi-plateforme Web (PWA) + App Store (iOS) + Google Play (Android) via Capacitor (2026-12-11)
- **Contexte** : proposer une application installable sur App Store (iOS), Google Play Store (Android) et navigateur Web (PWA) à partir d'une seule base de code React/TypeScript.
- **Choix** :
  - Intégration de Capacitor (`@capacitor/core`, `@capacitor/ios` via Swift Package Manager, `@capacitor/android`) dans `frontend/` (`appId: 'fr.rudder.app'`, `capacitor.config.ts`).
  - `CapacitorHttp: { enabled: true }` afin de router les appels HTTP par la pile native (`URLSession` / `HttpURLConnection`) et préserver le cookie `HttpOnly` de rafraîchissement sans contournement ITP/CORS ; `REFRESH_COOKIE_SAMESITE` configurable côté backend (`lax` par défaut) et `"PUT"` ajouté à `CORSMiddleware`.
  - `VitePWA` activé sur le build Web (`npm run build`) et désactivé lors du build natif (`CAPACITOR=1` via `npm run build:mobile`).
  - Centralisation des liens publics PDF (`/public/devis/...`) sur `API_BASE_URL`, partage natif PDF via `@capacitor/filesystem` + `@capacitor/share` (`frontend/src/m6/partage.ts`), gestion du bouton retour matériel Android (`frontend/src/plateforme.ts`), zones sûres (`env(safe-area-inset-top)` / `bottom`) et permissions `Info.plist` / `AndroidManifest.xml`.
- **Alternatives écartées** : réécrire l'application en React Native ou Flutter (duplication complète de la logique métier et UI) ; stocker le refresh token dans `localStorage` côté mobile (vulnérable XSS, violation des choix sécurité M1).
- **Impact** : une seule base frontend pour Web PWA, iOS (TestFlight/App Store) et Android (Google Play/Firebase App Distribution) ; guide dédié dans `docs/DEPLOIEMENT_MOBILE_STORES.md`.

## DEC-069 — Finitions RG_03 OpenAPI, ergonomie D03/E03 et collecte de retours bêta sous FORCE RLS (2026-12-11)
- **Contexte** : solder les finitions techniques ouvertes dans `AVANCEMENT.md` et outiller le partage à des collègues testeurs avec remontée centralisée de leurs feedbacks.
- **Choix** :
  - Typage strict `RG_03` : `PrixHT`, `MontantTexte` (`capital_social`), `PourcentageTexte` (`taux_tva_defaut`, `acompte_pourcentage_defaut`), `PourcentageStrictPositifTexte` (`pourcentage_acompte`), `Quantite` et `TauxTva` annotés par `WithJsonSchema(..., mode="validation")` pour exposer `string` (et non `number | string`) dans `openapi.json` et `schema.d.ts`, et refuser tout nombre JSON à l'entrée (`422`).
  - Finitions UI : `EtapeIdentite.tsx` (E03) conserve toute `forme_juridique` hors liste et traite `EI` sans capital social ; `Capture.tsx` (D03) adopte une grille 2 colonnes dédiée sur ordinateur (`>= 1024 px`) sans modifier la capture terrain mobile (`< 1024 px`).
  - Retours bêta intégrés : migration `0020_feedback_beta.py` (`feedback_beta` sous `FORCE RLS`), routes artisan `POST/GET /feedback`, contrat `m1_auth/contrat_backoffice.py`, route `GET /admin/feedbacks`, bouton flottant `BoutonFeedbackBeta.tsx` (capturant route, plateforme et taille d'écran) et onglet `Retours bêta` (`/feedbacks`) dans le back-office ; tunnel HTTPS instantané via `scripts/partager_demo.sh` (`cloudflared`, `allowedHosts: ['.trycloudflare.com']`).
- **Alternatives écartées** : outil SaaS tiers de feedback (coût, fuite potentielle d'URL/contexte hors infra UE) ; contournement `RG_03` en tolérant des nombres flottants dans `EntrepriseUpdate`.
- **Impact** : `openapi.json`, `openapi-backoffice.json` et types TS stricts régénérés ; `alembic upgrade head` requis pour `0020`.

## DEC-070 — Solde, remise globale, avoirs et retard des factures (2026-12-13)
- **Contexte** : une facture de solde reprenait tout le devis sans déduire les acomptes, perdait la remise globale, et un avoir ne réduisait pas l'encours.
- **Choix** : migration `0021`. La remise du devis est copiée sur la facture ; SOLDE et FINALE portent une ligne négative par facture déjà émise et par taux (quantité −1, car EN 16931 BR-27 interdit un prix négatif), nette des avoirs, avec la TVA exacte de la facture déduite (`tva_deduite`). Émission refusée si le total facturé dépasse le devis ou si les déductions ne sont plus à jour. « En retard » et « Annulée » sont calculés à la lecture, jamais écrits.
- **Alternatives écartées** : `TotalPrepaidAmount` (la TVA de l'acompte serait facturée deux fois) ; recalculer la TVA déduite par `montant × taux` (écart d'un centime) ; écrire le statut par un job quotidien.
- **Impact** : acomptes + solde = devis, au centime. Comme la TVA du solde est obtenue par différence, elle peut différer d'un centime de base × taux. **À valider par l'expert-comptable avant tout pilote** (présentation des acomptes et Factur-X). La situation de travaux reprend encore tout le devis.

## DEC-071 — Code de signature : essais comptés et demandes plafonnées (2026-12-13)
- **Contexte** : dans la `0017`, le `RAISE` sur code faux annulait aussi l'incrément de `tentatives` : les 5 essais n'étaient jamais atteints, et les demandes de code (SMS payants) étaient illimitées.
- **Choix** : migration `0022`. Un code faux renvoie une ligne sans `signature_id`, et l'API répond 400 après le `COMMIT` ; au plus 5 codes par lien et par heure, sinon 429.
- **Alternatives écartées** : compteur dans une transaction séparée ; limite au proxy seulement.
- **Impact** : 25 essais par heure et par lien au plus, sur un million de codes.

## DEC-072 — Aucun simulateur hors développement (2026-12-13)
- **Contexte** : SMS, PDP et Stripe simulaient par défaut, même en production : une facture s'affichait « Déposée » sans être partie.
- **Choix** : hors `APP_ENV=development`, chaque appel à un simulateur lève `MissingSettingError` (réponse 503 en clair). Le refus a lieu à l'appel et non au démarrage : l'application reste utilisable sans ces services (code de signature par e-mail, envoi du PDF).
- **Alternatives écartées** : refuser de démarrer (bloquerait un pilote sans SMS ni PDP) ; liste d'environnements interdits (un nom oublié simulerait).
- **Impact** : en recette, `SMS_*`, `PDP_*` et `STRIPE_*` sont à renseigner pour activer ces fonctions. La simulation d'abonnement et les webhooks Stripe non signés suivent la même règle.

## DEC-073 — Intégration continue GitHub Actions (2026-12-13)
- **Contexte** : aucun contrôle automatique ; tout reposait sur des lancements manuels.
- **Choix** : `.github/workflows/ci.yml`, sur chaque PR et sur `main` : backend (`ruff`, `mypy`, migrations sur base vide, `pytest` contre les services du `docker-compose.yml`), frontend (types conformes à l'OpenAPI, `tsc`, Vitest, trois builds), image Docker. Configuration issue de `.env.example`, aucun secret, jeton en lecture seule, actions épinglées par empreinte.
- **Alternatives écartées** : services déclarés dans le workflow (dupliqueraient `docker-compose.yml` et la création des rôles RG_06) ; filtres par dossier (un contrôle obligatoire jamais lancé bloquerait la PR).
- **Impact** : environ 5 minutes par PR. Les tests d'IA réels restent manuels. `main` n'est pas encore protégée : les contrôles informent mais ne bloquent pas la fusion.

## DEC-074 — ESLint sur le frontend (2026-12-13)
- **Contexte** : `tsc` ne voit ni les erreurs de hooks React, ni l'accessibilité, ni les promesses oubliées ; aucun linter côté frontend.
- **Choix** : `npm run lint` (`eslint.config.js`), zéro avertissement toléré, joué en CI. Règles recommandées de `typescript-eslint` (avec types), `react-hooks` et `jsx-a11y`. ESLint 9, car `jsx-a11y` ne prend pas encore en charge la version 10.
- **Alternatives écartées** : Biome ou Oxlint (pas d'équivalent complet à `jsx-a11y` et aux règles typées) ; Prettier (reformaterait tout le code sans gain immédiat).
- **Impact** : les règles désactivées le sont dans la configuration, avec leur raison. Dépendances de développement seulement.

## DEC-075 — Limite d'essais de connexion, artisans et équipe (2026-12-13)
- **Contexte** : aucun plafond dans l'application (DEC-046 le renvoyait au proxy) ; un mot de passe ou un code TOTP se devinait sans frein.
- **Choix** : compteur en base (`0023`, `m1_auth/tentatives.py`) sur 15 minutes glissantes : 5 échecs par compte et adresse, 20 par compte, 50 par adresse (IPv6 au /64). Essai réservé avant la vérification, effacé en cas de succès ; un essai refusé ne compte pas ; la réinitialisation du mot de passe débloque. Réponse 429 identique pour un compte inconnu. Empreintes HMAC seulement, purgées au fil des connexions.
- **Alternatives écartées** : proxy seul (ne connaît pas le compte) ; mémoire du processus (faux dès deux processus) ; Redis (service de plus) ; verrouillage du compte (une seule adresse bloquerait un artisan).
- **Impact** : `alembic upgrade head` ; `FORWARDED_ALLOW_IPS` obligatoire derrière un proxy. Au moins 4 adresses coordonnées peuvent encore bloquer un compte 15 minutes.

## DEC-076 — Le lien envoyé au client ouvre la page de signature (2026-12-13)
- **Contexte** : le lien public était bâti sur `API_BASE_URL` : il ouvrait le PDF servi par l'API, jamais la page de la PWA où l'on signe ou refuse (US-32, US-38). La signature électronique était donc inaccessible au client.
- **Choix** : lien bâti sur `FRONTEND_URL` (`/public/devis/{jeton}`), dans l'envoi comme dans les relances ; page exclue des moteurs de recherche, comme le PDF.
- **Alternatives écartées** : redirection de l'API vers la PWA (le même chemin sert déjà le PDF) ; régler `API_BASE_URL` sur l'adresse de la PWA (nom trompeur, erreur assurée en recette).
- **Impact** : `API_BASE_URL` supprimée. `FRONTEND_URL` doit être l'adresse publique de la PWA, aussi pour le conteneur `relances`. Les liens déjà envoyés continuent d'ouvrir le PDF.

## DEC-077 — Tests de bout en bout Playwright (2026-12-13)
- **Contexte** : `pytest` et Vitest simulent chacun l'autre moitié de l'application ; aucun test ne voyait DEC-076.
- **Choix** : 3 parcours (`frontend/e2e`) sur le build de production, au format téléphone : dictée au micro → devis validé, email → signature, acompte → facture finale. Base `rudder_e2e` recréée, API et worker lancés par `backend/scripts/pile_e2e.py`, fournisseurs simulés. Joués en CI, sans nouvelle tentative, traces gardées 7 jours en cas d'échec.
- **Alternatives écartées** : pile Docker complète (image à reconstruire à chaque essai) ; base de développement (le worker y prendrait les vraies demandes) ; Safari et Firefox (à ajouter si un défaut propre à iOS apparaît).
- **Impact** : `npm run e2e` (environ 20 secondes). Nouvelle dépendance de développement `@playwright/test`.
