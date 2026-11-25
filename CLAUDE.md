# CLAUDE.md — Règles permanentes du projet [Rudder]

## 1. Identité & Charte visuelle (FIGÉE)
- **Nom de l'application** : Rudder (`RUDDER`)
- **Logo** : Gouvernail bleu nuit + séparateur vertical + logotype `RUDDER` (`frontend/public/assets/logo-rudder-full.svg` et `logo-rudder-icon.svg`).
- **Cible** : Artisans du BTP (PWA mobile-first, forte lisibilité plein soleil sur chantier, cibles tactiles >= 48px).
- **Couleurs** :
  - Fond principal : `#F5F7F8` | Cartes/Surfaces : `#FFFFFF`
  - Texte principal : `#17243A`
  - Secondaire (sous-titres, bordures, icônes inactives) : `#657588`
  - Action / Primaire (micro, CTA) : `#43BFA2` (hover `#35A88D`) — **OBLIGATOIRE : texte `#17243A` sur fond `#43BFA2` pour le contraste plein soleil, jamais de blanc**.
  - États fixes (devis) : Succès `#16A34A`, Alerte prix à vérifier `#D97706`, Erreur `#DC2626`.
- **Typographie** : `Plus Jakarta Sans` (fallback `Inter`), `tabular-nums` obligatoire sur tous les montants.


## 2. Stack technique imposée
- **Frontend (`frontend/`)** : React + TypeScript + Vite (`vite-plugin-pwa`) + Tailwind CSS + Dexie.js (IndexedDB hors-ligne) + React Hook Form / Zod + TanStack Query + `openapi-typescript`.
- **Backend (`backend/`)** : Python 3.12 + FastAPI + SQLAlchemy (async) + `asyncpg` + Alembic + WeasyPrint (PDF) + Pytest + Argon2 (`pwdlib`) + JWT.
- **Infrastructure locale (`docker-compose.yml`)** : PostgreSQL 15+ (`FORCE RLS`), MinIO (simulation S3 UE), Mailpit (simulation Scaleway TEM).

## 3. Architecture : Monolithe modulaire strict
Le backend est découpé dans `backend/app/modules/` :
- `m1_auth` : Comptes, JWT, profil entreprise, consentement RGPD (US-42), clôture.
- `m2_ia` : Capture vocale/écrite idempotente (`idempotency_key`), file PostgreSQL (`ix_demande_queue`), Worker Whisper + LLM UE.
- `m3_catalogue` : Prestations, unités, import CSV, alias vocaux.
- `m4_clients` : Fiches clients, chantiers, photos/notes.
- `m5_devis` : Cycle de vie, moteur de calcul HT/TVA/TTC, validation, numérotation, versions.
- `m6_documents` : Génération PDF figé sur S3, envoi email, lien public `/public/devis/{token}`.
- `m7_backoffice` : Onboarding pilotes, abonnements manuels (`ACTIF`/`SUSPENDU`), métriques agrégées sans contenu métier.
- `m8_jobs` : Purge RGPD audios/transcriptions (≤ 7 jours), rattrapage de file.

**Règle d'isolation** : un module ne doit JAMAIS écrire directement dans les tables SQL d'un autre module. Il passe par les services/contrats exposés par le module propriétaire.

## 4. Les 7 Règles de Gestion INVIOLABLES
- **RG_01 (Validation humaine)** : Aucun devis n'est validé ou envoyé automatiquement par l'IA. L'artisan valide explicitement.
- **RG_02 (Zéro prix inventé)** : L'IA ne doit JAMAIS inventer de prix unitaire. Si une prestation n'est pas dans le catalogue de l'artisan, le prix reste `None` (« à renseigner »).
- **RG_03 (Calculs déterministes)** : Tous les calculs HT, TVA et TTC se font exclusivement en Python avec `decimal.Decimal` (arrondi `ROUND_HALF_UP` au centime). Jamais de `float`, jamais de calcul confié au LLM ou au frontend.
- **RG_04 (Numérotation sans trou)** : La numérotation des devis validés est continue, séquentielle par entreprise, sans trou ni réutilisation.
- **RG_05 (Immuabilité)** : Un devis validé ne se modifie pas en place ; toute modification crée une nouvelle version liée.
- **RG_06 (Isolation multi-tenant)** : Toutes les tables métier portent `entreprise_id` + `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`. Chaque transaction applicative injecte `SET LOCAL app.current_entreprise_id` (via `set_config(..., true)`). Rôles séparés : `owner` (migrations Alembic uniquement), `auth_user` (login/lien public), `app_user` (API/Worker), `backoffice_user` (M7/M8).
- **RG_07 (Mentions légales)** : Les mentions obligatoires B2B/B2C sont codées en dur dans les templates HTML/PDF, jamais générées librement par l'IA.

## 5. Règles de travail
- Toujours proposer un plan court avant de modifier plus de 2 fichiers.
- Écrire des tests `pytest` systématiques sur les calculs financiers, les transitions d'états et l'isolation RLS entre deux entreprises.
- Ne jamais commiter de secrets (`.env` ignoré, utiliser `.env.example`).