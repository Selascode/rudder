# CLAUDE.md — Règles permanentes du projet Rudder

## 1. Identité & Charte visuelle
- **Application** : Rudder — SaaS B2B de devis vocaux pour artisans du BTP (PWA mobile-first utilisable sur chantier, forte lisibilité en plein soleil).
- **Source de vérité visuelle** : la maquette Figma « Rudder — design » (`yhXvT4BzlttUzGPy5EVoo4`), traduite en tokens dans `docs/05_Identite_Visuelle_Rudder.md` (DEC-012) ; inventaire des écrans dans `docs/MAQUETTES.md`.
- **Palette HEX** (extrait, détail et tokens dans le doc 05) :
  - Fond : `#F5F7F8` | Surface : `#FFFFFF` | Bandeau sombre (en-têtes, barre latérale) : `#17243A`
  - Texte principal : `#17243A` | Secondaire : `#657588` | Libellés forts : `#566577`
  - Accent (icônes, liens, badges) : `#1F8A72`
  - Bordures : structure `#E2E8F0` | contrôles `#D8E0E6`
  - Action / Primaire (micro vocal, CTA) : `#43BFA2` (texte `#17243A`, jamais blanc) | fond doux `#EBF8F5`
  - États devis : Succès `#16A34A` | Alerte prix à vérifier `#D97706` | Erreur `#DC2626`
- **Typographie** : Plus Jakarta Sans, graisses 500 à 800.
- **Logos** (`frontend/public/assets/`) : sources officielles `logo-rudder-full.svg` et `logo-rudder-icon.svg` (bleu nuit `#17243A`), déclinaisons `logo-rudder-full.png` / `logo-rudder-icon.png` ; icônes PWA générées depuis le SVG (`pwa-64x64.png`, `pwa-192x192.png`, `pwa-512x512.png`, `maskable-icon-512x512.png`, `apple-touch-icon-180x180.png`, `favicon.ico`).

## 2. Stack technique imposée
- **Frontend (`frontend/`)** : React + TypeScript + Vite (`vite-plugin-pwa`) + Tailwind CSS + Dexie.js (IndexedDB hors-ligne) + React Hook Form / Zod + TanStack Query + `openapi-typescript`.
- **Backend (`backend/`)** : Python 3.12 + FastAPI + SQLAlchemy (async) + `asyncpg` + Alembic + WeasyPrint (PDF) + Pytest + Argon2 (`pwdlib`) + JWT.
- **Infrastructure locale (`docker-compose.yml`)** : PostgreSQL 16 (`FORCE RLS`), MinIO (simulation S3 UE), Mailpit (simulation Scaleway TEM). Déploiement cible : Scaleway France (UE).

## 3. Architecture : Monolithe modulaire strict
Le backend est découpé dans `backend/app/modules/` :
- `m1_auth` : Inscription, connexion JWT, jetons, profil entreprise, consentement RGPD (US-42), clôture/anonymisation.
- `m2_ia` : Capture vocale/écrite hors-ligne idempotente (`idempotency_key`), file PostgreSQL (`ix_demande_queue`), Worker Whisper + LLM UE.
- `m3_catalogue` : Prestations, unités, import CSV, alias vocaux.
- `m4_clients` : Fiches clients, chantiers, photos et notes.
- `m5_devis` : Cycle de vie, moteur de calcul HT/TVA/TTC, validation, numérotation, versions.
- `m6_documents` : Génération PDF figé sur S3, envoi email, lien public `/public/devis/{token}`.
- `m7_backoffice` : Onboarding pilotes, abonnements manuels (`ACTIF`/`SUSPENDU`), métriques agrégées sans contenu métier.
- `m8_jobs` : Purge RGPD audios/transcriptions (≤ 7 jours), rattrapage de file.
- `m9_planning` : Interventions planifiées de l'artisan (table `intervention`), compteur du jour.
- `m10_facturation` : Factures (acompte, situation, solde, finale) et avoirs, numérotation sans trou, règlements, Factur-X EN 16931, transmission à une PDP partenaire.
- `m11_abonnement` : Abonnement Stripe Billing (Checkout, portail client, webhooks signés HMAC et idempotents).

**Isolation des modules** : un module ne doit JAMAIS écrire directement dans les tables SQL d'un autre module. Il passe uniquement par les services/contrats exposés par le module propriétaire.

## 4. Les 7 Règles de Gestion INVIOLABLES
- **RG_01 (Validation humaine)** : Aucun devis n'est validé ou envoyé automatiquement par l'IA. L'artisan valide explicitement.
- **RG_02 (Zéro prix inventé)** : L'IA ne doit JAMAIS inventer de prix unitaire. Si absent du catalogue/alias, le prix reste `None` (`prix_a_renseigner`).
- **RG_03 (Calculs déterministes)** : Tous les calculs HT, TVA et TTC se font exclusivement en Python avec `decimal.Decimal` (`ROUND_HALF_UP` au centime). Jamais de `float`, jamais de calcul confié au LLM ou au frontend.
- **RG_04 (Numérotation sans trou)** : La numérotation des devis validés (`valider_devis()`) est continue, séquentielle par entreprise, sans trou ni réutilisation.
- **RG_05 (Immuabilité)** : Un devis validé/envoyé ne se modifie jamais en place ; toute modification crée une nouvelle version liée (`creer_nouvelle_version()`).
- **RG_06 (Isolation multi-tenant)** : Tables métier avec `entreprise_id` + `ENABLE` & `FORCE ROW LEVEL SECURITY`. Chaque transaction `app_user` injecte le contexte local (`set_config('app.entreprise_id' / 'app.utilisateur_id', ..., true)` conformément au MPD et aux migrations Alembic). Rôles strictement séparés : `rudder_owner` (Alembic uniquement), `auth_user` (login/lien public), `app_user` (API/Worker), `backoffice_user` (M7/M8, conteneur isolé).
- **RG_07 (Mentions légales)** : Mentions obligatoires B2B/B2C codées en dur dans les templates HTML/PDF, jamais générées librement par l'IA.

## 5. Documentation de référence (à lire uniquement à la demande)
Ne charge pas tout le dossier `docs/` d'office. Lis uniquement le fichier requis pour la tâche en cours :
- `docs/02_MPD_Base_De_Donnees.sql` : Schéma initial FIGÉ (tables, rôles, triggers, fonctions, politiques RLS), appliqué par la migration `0001`. **Ne jamais le modifier.**
- `backend/alembic/versions/` : **source de vérité vivante du schéma**. Toute évolution (table, fonction, GRANT, RLS) passe par une migration `0002+`, jamais par une édition du MPD ; lire le MPD **puis** les migrations postérieures à `0001`.
- `docs/01_User_Stories_V1.md`, `docs/03_Architecture_et_Stack.md`, `docs/04_Diagrammes_Flux.md`, `docs/05_Identite_Visuelle_Rudder.md`, `docs/06_Conformite_Legale_RGPD.md`.
- **Graphe graphify** (DEC-066, règles d'usage dans la section `## graphify` en fin de fichier) : sert à trouver quel fichier ou quelle section lire. Il est local (`graphify-out/`, non versionné) ; s'il est absent, travailler normalement ou le créer avec `graphify update .`. Limites à connaître :
  - **SQL des migrations `0002+` absent** (écrit dans des chaînes Python) : pour une table, une fonction, un GRANT ou une politique RLS, chercher dans `backend/alembic/versions/`. Le graphe ne voit que le schéma initial `0001`.
  - **`graphify importers` sur un contrat** : donner le module pointé (`app.modules.m5_devis.contrat`), jamais le chemin, qui mélange tous les `contrat.py`.
  - Le graphe oriente, il ne prouve rien : un audit RLS ou de conformité se fait sur le code source.

## 6. Règles de travail & Traçabilité
- **Plan avant action** : Toujours proposer un plan court (fichiers touchés, arbitrages) avant de modifier plus de 2 fichiers.
- **Tests obligatoires** : Écrire et faire passer les tests `pytest` sur les calculs financiers, transitions d'états et isolation RLS entre 2 entreprises.
- **Journal des décisions (`docs/DECISIONS.md`)** : À chaque choix technique structurant non spécifié dans `docs/` (bibliothèque, schéma, contournement de bug, arbitrage d'API), ajouter une entrée courte (5 lignes max : Contexte, Choix, Alternatives écartées, Impact).
- **Essais du worker IA** : ne jamais lancer le worker en local contre la base de développement (il réclame les demandes en attente) ; tout test de démarrage se fait sur une base jetable (ou via `pytest`, qui restreint la file à l'entreprise du test).
- **Git & Secrets** : Ne jamais commiter `.env` ou de secrets. Commits atomiques au format Conventional Commits scopés par module (`feat(m1-auth): ...`).
- **Fonctionnalités non implémentées : « Bientôt », jamais masquées (DEC-026)** : tout élément visible dans la maquette Figma mais non implémenté (hors périmètre de la tranche, V2, ou dépendant d'un service externe) s'affiche grisé avec le badge « Bientôt ». Cette règle remplace tous les « masquer » décidés auparavant.
  - **Un seul composant partagé** (`<Bientot>` ou prop `soon`) : couleur secondaire `#657588`, opacité réduite mais texte lisible, badge visible, fond neutre, zone de 48 px minimum.
  - **Comportement** : aucune action, aucune navigation, aucun appel API ; `aria-disabled="true"` et libellé accessible « Bientôt disponible ».
  - **Jamais de donnée inventée** (ni faux compteur, ni faux statut, ni faux nom) : on grise la structure seulement.
  - **Registre unique `frontend/src/bientot.ts`** : pour chaque élément, son identifiant, l'écran Figma et l'US ou la version qui l'activera.

## Mémoire du projet (obligatoire)
- En début de session : lire docs/AVANCEMENT.md et les 3 dernières entrées de docs/JOURNAL.md, puis résumer où on en est avant toute action.
- En fin de tâche (avant la PR) : mettre à jour docs/AVANCEMENT.md et ajouter une entrée datée dans docs/JOURNAL.md, dans le même commit que le code.
- Toute décision technique ou métier non triviale est consignée (journal ou fichier de décisions).

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, use the graph before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. For a precise structural lookup, run a terse `file:line` command — `graphify def NAME`, `graphify callers NAME` / `graphify callees NAME` (add `--depth 3` for callers of callers), `graphify chain FROM TO`, `graphify importers FILE`, `graphify tests NAME`, or `graphify outline FILE`; `callers` already cross-checks with rg, so do not grep again to confirm. Use `graphify query "<question>"` for a broad question about how a feature spans files. Read raw files only for the lines these commands point to. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
