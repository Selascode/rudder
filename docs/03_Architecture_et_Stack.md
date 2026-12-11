# Architecture Technique, Modules & Stack — rudder

> **Style architectural** : Monolithe modulaire API-first + PWA mobile-first.  
> **Hébergement cible** : Scaleway Cloud — Région Paris (`fr-par`, France / Union européenne).  
> **Nom provisoire dans les schémas** : `BTP Assist` (nom définitif et charte HEX à figer).

---

## 1. Stack technique complète

| Couche | Brique / Besoin | Technologie retenue | Rôle précis dans BTP Assist |
| :--- | :--- | :--- | :--- |
| **Frontend** | Langage & Framework | **React + TypeScript** | Interface de la PWA mobile-first, du portail client public (`/public/devis/{token}`) et du back-office interne. |
| **Frontend** | Build & Mode PWA | **Vite + `vite-plugin-pwa`** | Compilation rapide, génération du **Service Worker** et installation de l'application sur l'écran d'accueil mobile. |
| **Frontend** | Design & Mise en page | **Tailwind CSS** | Interface moderne, fluide et lisible sur smartphone en conditions de chantier. |
| **Frontend** | Stockage hors-ligne | **IndexedDB** *(via **Dexie.js**)* | Sauvegarde locale des captures vocales/écrites avec `idempotency_key` hors réseau et synchronisation automatique au retour de connexion. |
| **Frontend** | Capture vocale & Formulaires | **MediaRecorder API + React Hook Form / Zod** | Enregistrement audio natif depuis le navigateur et validation des saisies (profil, catalogue, devis). |
| **Frontend** | Appels API & Typage | **TanStack Query + `openapi-typescript`** | Gestion des requêtes REST, du cache et génération automatique des types TypeScript à partir du backend FastAPI. |
| **Backend** | Langage & Framework | **Python 3.12 + FastAPI** | Monolithe modulaire API-first découpé en modules isolés (`m1` à `m8`) avec documentation OpenAPI générée automatiquement. |
| **Backend** | ORM & Sécurité RLS | **SQLAlchemy (async) + `asyncpg`** | Connexions asynchrones, séparation des rôles (`app_user`, `auth_user`, `backoffice_user`) et injection `set_config(..., true)` dans chaque transaction. |
| **Backend** | Migrations de schéma | **Alembic** | Gestion versionnée des tables, triggers et politiques RLS, exécutée exclusivement avec le rôle propriétaire (`owner` / `migration_user`). |
| **Backend** | Moteur de calcul | **Python natif (`decimal.Decimal`)** | Calculs déterministes HT/TVA/TTC au centime près (`ROUND_HALF_UP`) et règles légales B2B/B2C codées en dur, jamais confiés à l'IA. |
| **Backend** | Worker IA & File | **Worker Python + PostgreSQL (`ix_demande_queue`)** | Dépilage asynchrone des demandes sans serveur Redis en V1, pilotage STT/LLM et création des brouillons de devis. |
| **Backend** | Génération PDF | **WeasyPrint** *(ou Playwright)* | Conversion de modèles HTML/CSS conformes en PDF figés avant stockage sur S3. |
| **Backend** | Authentification | **JWT + Argon2 (`pwdlib`)** | Connexion sécurisée, hachage des mots de passe et jetons à usage unique. |
| **Backend** | Jobs planifiés (Cron) | **Conteneur Cron Python** | Purge automatique RGPD des audios/transcriptions ($\le 7$ jours) et clôture de comptes sous `backoffice_user`. |
| **Backend** | Tests automatisés | **Pytest** | Tests unitaires du moteur financier, des transitions d'états de devis et de l'étanchéité multi-tenant (RLS). |
| **Données** | Base de données | **PostgreSQL 15+ Managé + PgBouncer** | Données relationnelles hébergées en UE avec `FORCE RLS`, sauvegardes quotidiennes chiffrées et pooler en mode transaction. |
| **Données** | Stockage fichiers | **Scaleway Object Storage (S3)** *(local : **MinIO**)* | Buckets privés chiffrés en UE cloisonnés par entreprise : `audios/` (7j max), `pdfs/` (figés 10 ans), `medias/` (logos, photos). |
| **Services externes** | IA (Transcription & Extraction) | **API Whisper + LLM UE (Scaleway AI / Mistral AI)** | Transcription vocale et structuration JSON en région UE, avec engagement de non-réentraînement et interdiction d'inventer des prix. |
| **Services externes** | Emails transactionnels | **Scaleway TEM** *(local : **Mailpit**)* | Vérification de compte, réinitialisation de mot de passe, notifications et envoi des devis par email. |
| **Infra & DevOps** | Conteneurisation | **Docker & Docker Compose** | Environnement de test local identique à la prod et empaquetage des conteneurs séparés (API Métier, Worker IA, Back-office & Cron). |
| **Infra & DevOps** | Hébergement & Edge | **Scaleway (France / UE — `fr-par`)** | Serverless Containers, Serverless Jobs, Reverse Proxy / CDN (TLS 1.3, WAF, *rate limiting*), accès back-office restreint (VPN/IP + MFA) et réseau privé données (VPC). |
| **Infra & DevOps** | Déploiement continu | **Git + GitHub Actions** | Exécution automatique des tests, build des images Docker, push vers Scaleway Container Registry, application des migrations SQL (`owner`) et mise en ligne. |

---

## 2. Découpage fonctionnel des modules (Monolithe modulaire)

| Module | Dossier Backend | Responsabilités clés & règles métier | Exécution & Rôle DB | Cible |
| :--- | :--- | :--- | :--- | :--- |
| **M1. Identité, Accès & RGPD** | `m1_auth` | Inscription, connexion, reset MDP, jetons à usage unique, profil entreprise & décennale, consentements CGU/confidentialité avant vocal (`US-42`), clôture & anonymisation de compte (`US-46`). | API Métier (`auth_user` / `app_user`) | **V1 Must** |
| **M2. Ingestion & Pipeline IA** | `m2_ia` | Capture vocale/écrite hors-ligne idempotente (`idempotency_key`), mise en file (`ix_demande_queue`), transcription STT (Whisper), extraction structurée LLM avec contexte catalogue/alias sans inventer de prix (`RG_02`). | API Métier + Worker IA (`app_user`) | **V1 Must** |
| **M3. Catalogue & Tarification** | `m3_catalogue` | CRUD prestations (unités, types main-d’œuvre/fourniture/forfait), alias IA, recherche, import CSV (Excel) avec modèle téléchargeable et rapport d'erreurs, catalogue type par métier. | API Métier (`app_user`) | **V1 Must** / **Should** (CSV, métiers) |
| **M4. Clients & Dossiers** | `m4_clients` | Fiches clients, coordonnées/adresses de facturation & chantier, historique des devis, ajout de photos et notes rattachées au dossier client ou devis (`US-35`). | API Métier (`app_user`) | **V1 Must** (client devis) / **Should** (CRM, photos) |
| **M5. Devis & Moteur de Calcul** | `m5_devis` | Cycle de vie (`Brouillon` → `À valider` → `Validé` → `Envoyé` → `Accepté`/`Refusé`/`Archivé`), **calcul déterministe HT/TVA/TTC** (`RG_03`), mentions légales B2B/B2C codées en dur (`RG_07`), validation humaine obligatoire (`RG_01`), numérotation continue sans trou (`RG_04`), nouvelle version immuable (`RG_05`) & duplication. | API Métier + Worker IA (`app_user`) | **V1 Must** / **Should** (statuts, versions) |
| **M6. PDF, Envoi & Partage** | `m6_documents` | Génération et figeage PDF conforme sur S3 (`US-29`), envoi par email, création de lien public sécurisé (`/public/devis/{token}` avec `token_hash` SHA-256), consultation client en lecture seule (`US-32`) et notifications (`US-11`). | API Métier (`app_user` / `auth_user`) | **V1 Must** |
| **M7. Administration & Onboarding** | `m7_backoffice` | Onboarding assisté des pilotes (`US-47`), gestion manuelle des abonnements `ACTIF`/`SUSPENDU` (`US-49`), métriques d’usage agrégées sans contenu métier (`US-48`). | Conteneur Back-office (`backoffice_user`) | **V1 Must** / **Should** (métriques) |
| **M8. Jobs Planifiés RGPD & Queue** | `m8_jobs` | Purge planifiée des audios/transcriptions $\le 7$ jours (`US-45`), clôture/anonymisation (`US-46`) et rattrapage de file IA (`ix_demande_queue`). | Conteneur Jobs / Cron (`backoffice_user`) | **V1 Must** |
| **M9. Planning** | `m9_planning` | Interventions planifiées de l'artisan (table `intervention`), compteur du jour affiché sur l'accueil (DEC-058). | API Métier (`app_user`) | **Livré** (E22, aucune US) |
| **M10. Facturation** | `m10_facturation` | Factures d'acompte, de situation, de solde et finales, avoirs, numérotation continue `F-AAAA-NNN` / `AV-AAAA-NNN`, règlements, Factur-X EN 16931 et transmission à une PDP partenaire (`US-39`, `US-41`, DEC-064). | API Métier (`app_user`) | **V2** |
| **M11. Abonnement en ligne** | `m11_abonnement` | Abonnement Stripe Billing (carte et SEPA, essai de 14 jours), Checkout, portail client, webhooks signés et idempotents (`US-49` V2, DEC-065). | API Métier (`app_user`) ; webhook Stripe sous `auth_user` | **V2** |
| **Extensions V2 des modules existants** | `m1_auth`, `m3_catalogue`, `m4_clients`, `m5_devis`, `m6_documents`, `m8_jobs` | Équipe (`US-03`), import PDF de tarifs (`US-28`), dossier client complet (`US-36`), avenants (`US-22`), relances (`US-37`), signature électronique simple (`US-38`). | Rôles de chaque module | **V2** |

---

## 3. Règles de conception, sécurité & rôles PostgreSQL

### Règles d'architecture du monolithe
- **Zéro logique financière dans l'IA** : le module `m2_ia` n'effectue jamais d'écriture finale de montants ; il transmet les lignes extraites au moteur déterministe de `m5_devis` qui applique seul les calculs HT/TVA/TTC (`RG_03`) en `decimal.Decimal` et marque tout tarif manquant « À renseigner » (`RG_02`).
- **Frontière stricte entre modules et tables PostgreSQL** : chaque module est seul propriétaire en écriture de ses tables (`m3_catalogue` sur le catalogue, `m5_devis` sur `dossier_devis`/`devis`/`ligne_devis`, `m1_auth` sur `utilisateur`/`entreprise`/`consentement_utilisateur`). Un module n'écrit jamais directement dans les tables d'un autre module ; il passe par ses services applicatifs ou des lectures contrôlées sous RLS.
- **Étanchéité sécurité (API vs Back-office)** : bien que partagés dans le même dépôt de code (monolithe modulaire), les modules `m7_backoffice` et `m8_jobs` sont empaquetés dans un conteneur distinct afin que le rôle `backoffice_user` ne soit jamais accessible depuis l'API publique.
- **Prêt pour la V2 sans réécriture** : le découplage entre `m5_devis` et `m6_documents` permet d'ajouter le futur module Facturation / Avenants en consommant les devis au statut `ACCEPTE` et en réutilisant le moteur de calcul TVA et le générateur PDF existants.

### Séparation stricte des 4 rôles PostgreSQL & RLS (`RG_06`)
- **`owner` / `migration_user`** : utilisé exclusivement par Alembic / CI/CD lors des déploiements de migrations SQL.
- **`auth_user`** : utilisé pour les opérations hors-tenant (inscription/connexion via fonctions `SECURITY DEFINER`, gestion des jetons d'authentification et consultation publique de lien `/public/devis/{token}`).
- **`app_user`** : utilisé par l'API Métier et le Worker IA ; soumis à `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`. Chaque transaction injecte le contexte tenant via `SELECT set_config('app.entreprise_id', ent_id, true)` et `SELECT set_config('app.utilisateur_id', usr_id, true)` (`is_local = true` pour compatibilité avec PgBouncer en mode transaction). Aucun droit `UPDATE` sur `entreprise.statut_abonnement` ni `DELETE` physique sur `prestation_catalogue`.
- **`backoffice_user`** : utilisé uniquement dans les conteneurs Back-office et Jobs Cron (politique `backoffice_access`, gestion des abonnements, onboarding pilotes, purge RGPD `US-45`, clôture/anonymisation `US-46`). `UPDATE`/`DELETE`/`TRUNCATE` révoqués sur `journal_administration` (ajout seul).

---

## 4. Diagramme d'Architecture des modules (PlantUML)

```plantuml
@startuml
title Architecture des Modules — BTP Assist (Monolithe Modulaire V1 + Extensions V2)
skinparam shadowing false
skinparam componentStyle rectangle
skinparam packageStyle rectangle
top to bottom direction

skinparam component {
  FontColor #F8FAFC
  StereotypeFontColor #CBD5E1

  BackgroundColor<<Must>> #122B44
  BorderColor<<Must>> #4DA3FF
  FontColor<<Must>> #F8FAFC

  BackgroundColor<<Should>> #103325
  BorderColor<<Should>> #48BB78
  FontColor<<Should>> #F8FAFC

  BackgroundColor<<Transverse>> #2A1B47
  BorderColor<<Transverse>> #B794F4
  FontColor<<Transverse>> #F8FAFC

  BackgroundColor<<V2>> #262A30
  BorderColor<<V2>> #94A3B8
  FontColor<<V2>> #CBD5E1
}

' ======================== COUCHE PRÉSENTATION ========================
package "Couche Présentation (Clients)" as FRONT {
  package "PWA Mobile-First (Artisan)" as PWA {
    component "UI Capture & Hors-ligne\n(Audio/Texte, IndexedDB,\nService Worker, idempotency_key)" as UI_CAP <<Must>>
    component "UI Éditeur & Suivi Devis\n(Relecture, Validation,\nVersions, Statuts)" as UI_DEV <<Must>>
    component "UI Catalogue & Clients\n(Prestations, Import CSV,\nFiches, Photos/Notes)" as UI_CAT <<Should>>
    component "UI Compte & RGPD\n(Auth, Profil, Consentement)" as UI_ACC <<Must>>
  }

  component "Portail Public Client\n(/public/devis/{token}\nConsultation PDF)" as UI_PUB <<Must>>
  component "UI Back-office Interne\n(VPN/IP + MFA : Pilotes,\nAbonnements, Métriques)" as UI_BO <<Must>>
}

' ======================== COUCHE APPLICATIVE ========================
package "Plateforme Applicative — Monolithe Modulaire (API-First)" as CORE {

  package "Socle Transverse (Shared Kernel)" as SHARED {
    component "Passerelle REST & Sécurité\n(JWT, Rate Limit, Garde Abonnement ACTIF)" as GW <<Transverse>>
    component "Contexte Multi-tenant (RG_06)\n(Transaction + SET LOCAL entreprise_id/utilisateur_id)" as TENANT <<Transverse>>
    component "Audit & Télémétrie\n(journal_audit, Métriques agrégées US-48)" as AUDIT <<Transverse>>
  }

  package "Domaines Métier V1 (Conteneur API Métier + Worker IA)" as MODULES {
    component "M1. Identité, Accès & RGPD\n(Auth, Jetons, Profil entreprise,\nConsentements US-42, Clôture US-46)" as M_AUTH <<Must>>

    component "M2. Ingestion & Pipeline IA\n(demande_source, Queue ix_demande_queue,\nWorker STT Whisper -> Extraction LLM)" as M_IA <<Must>>

    component "M3. Catalogue & Tarification\n(Prestations, Unités/Types, Alias IA,\nImport CSV + Rapport, Catalogue métier)" as M_CAT <<Must>>

    component "M4. Clients & Dossiers\n(Fiches clients, Adresses chantier,\nPhotos & Notes US-35)" as M_CLI <<Should>>

    component "M5. Devis & Moteur de Calcul\n(Machine d'états, Calcul HT/TVA/TTC RG_03,\nRègles légales RG_07, Numérotation RG_04,\nVersions RG_05 & Duplication)" as M_DEV <<Must>>

    component "M6. PDF, Envoi & Partage\n(Rendu PDF conforme US-29, Liens SHA-256,\nEnvoi Email US-32, Notifications US-11)" as M_DOC <<Must>>
  }

  package "Exploitation Isolée (Conteneur Back-office & Jobs)" as BO_PKG {
    component "M7. Administration & Onboarding\n(Pré-remplissage pilote US-47,\nAbonnement manuel US-49, Stats US-48)" as M_BO <<Must>>
    component "M8. Jobs Planifiés RGPD & Queue\n(Purge audios/transcriptions <= 7j US-45,\nRattrapage file IA)" as M_JOBS <<Must>>
  }

  package "Extensions V2 (Modules découplés prévus)" as V2_PKG {
    component "Facturation, Avenants &\nFacturation électronique (US-41)" as V2_FACT <<V2>>
    component "Signature électronique &\nPaiement abonnement en ligne" as V2_PAY <<V2>>
    component "Suivi Chantier complet (US-36)\n& Import PDF Tarifs (US-28)" as V2_CH <<V2>>
  }
}

' ======================== ADAPTATEURS & INFRASTRUCTURE ========================
package "Couche Infrastructure & Adaptateurs (Scaleway UE fr-par / DPA RGPD)" as INFRA {
  database "PostgreSQL 15+ Managé\n(FORCE RLS, Triggers, Fonctions SQL)\nRôles : app_user | auth_user | backoffice_user" as PG
  storage "Stockage Objet S3 (UE)\n(audios/ 7j | pdfs/ 10 ans | medias/)" as S3
  cloud "API IA Externe (UE)\n(STT Whisper + LLM\nZéro réentraînement)" as EXT_IA
  cloud "Service Email (Scaleway TEM)\n(Auth, Envoi devis, Notifs)" as EXT_MAIL
}

' ======================== RELATIONS FRONT -> CORE ========================
PWA --> GW : HTTPS / REST (JWT)
UI_PUB --> GW : HTTPS (/public/devis/{token})
UI_BO --> M_BO : HTTPS /admin/* (Restreint)

GW --> TENANT : Injecte contexte\n(app_user / auth_user)
GW --> M_AUTH
GW --> M_IA
GW --> M_CAT
GW --> M_CLI
GW --> M_DEV
GW --> M_DOC

' ======================== RELATIONS INTER-MODULES ========================
M_IA --> M_CAT : Lecture prestations\n& alias (contexte LLM)
M_IA --> M_CLI : Rapprochement client
M_IA --> M_DEV : Création brouillon +\nCalcul déterministe (RG_03)
M_IA --> M_DOC : Déclenche notif\n« Prêt / Erreur » (US-11)

M_DEV --> M_CAT : Lecture tarif / Ajout\nrapide « À renseigner »
M_DEV --> M_CLI : Contrôle client &\nadresse facturation (US-15)
M_DEV --> M_AUTH : Contrôle profil_complet\n& régime TVA
M_DOC --> M_DEV : Lecture devis VALIDE +\nTransition -> ENVOYE

M_BO --> M_AUTH : Création compte pilote
M_BO --> M_CAT : Pré-remplissage catalogue
M_BO --> AUDIT : Lecture métriques agrégées

M_JOBS --> M_IA : Rattrapage demandes\nen erreur / expirées

M_DEV ..> V2_FACT : Devis ACCEPTE -> Facture
M_CLI ..> V2_CH : Dossier client étendu

' ======================== RELATIONS CORE -> INFRA ========================
TENANT --> PG : SQL poolé\n(PgBouncer transaction)
M_BO --> PG : SQL (backoffice_user)
M_JOBS --> PG : SQL (backoffice_user)

M_IA --> S3 : PUT / GET audio
M_DOC --> S3 : PUT / GET PDF figé
M_CLI --> S3 : PUT / GET photos
M_AUTH --> S3 : PUT / GET logo
M_JOBS --> S3 : DELETE audios purgés

M_IA --> EXT_IA : HTTPS (Audio / Texte)
M_DOC --> EXT_MAIL : Envoi devis & notifs
M_AUTH --> EXT_MAIL : Vérif email & reset MDP
M_BO --> EXT_MAIL : Lien activation pilote

@enduml
```

---

## 5. Schéma de déploiement V1 — Scaleway France (`fr-par`)

```plantuml
@startuml
title Schéma de déploiement V1 — BTP Assist (Scaleway France fr-par, Serverless & Managé)
skinparam shadowing false
skinparam componentStyle rectangle
left to right direction

' ======================== ZONE CLIENTS ========================
cloud "Internet (HTTPS / TLS 1.3)" as NET {
  node "Smartphone / PC Artisan" as DEV_ART {
    artifact "PWA Mobile-First\n(Service Worker + IndexedDB)" as PWA
  }
  node "Navigateur Client Final" as DEV_CLI {
    artifact "Consultation PDF public\n(/public/devis/{token})" as PUB_VIEW
  }
  node "Poste Équipe Interne" as DEV_ADM {
    artifact "Interface Back-office\n(Accès restreint IP / MFA)" as BO_UI
  }
}

' ======================== INFRASTRUCTURE SCALEWAY ========================
frame "Scaleway Cloud — Région Paris (fr-par, France / UE)" as SCW {

  node "Exposition Web & Assets" as EDGE {
    component "Object Storage Web / Edge\n(Fichiers statiques PWA + TLS)" as CDN
    component "Passerelle HTTPS Serverless\n(TLS 1.3, Domaine personnalisé)" as GW
  }

  frame "Calcul Managé (Docker — Scaleway Serverless)" as COMPUTE {
    node "Serverless Container : API" as NODE_API {
      component "API Monolithe Modulaire\n(Auth, Métier, Calcul TVA, PDF)" as API
    }

    node "Serverless Container : Worker IA" as NODE_WORKER {
      component "Worker Asynchrone\n(STT -> Extraction LLM)" as WORKER
    }

    node "Serverless Container : Back-office" as NODE_BO {
      component "API Back-office\n(Onboarding US-47, Abonnements US-49)" as BO_API
    }

    node "Serverless Jobs (Cron)" as NODE_JOBS {
      component "Job Purge RGPD\n(Audios/transcriptions US-45)" as CRON_RGPD
      component "Job Rattrapage Queue\n(Reprise demandes en attente)" as CRON_RETRY
    }
  }

  frame "Réseau Privé VPC (Non exposé Internet)" as DATA_NET {
    database "Managed PostgreSQL 15+ (DB-DEV-S)\n[FORCE RLS + Pooler mode transaction]" as PG {
      artifact "Rôles : app_user | auth_user\nbackoffice_user | owner" as ROLES
    }

    storage "Snapshots Automatiques\n(Sauvegardes chiffrées fr-par)" as BACKUP
  }

  frame "Services Managés Scaleway (fr-par)" as SCW_SVC {
    storage "Scaleway Object Storage (S3)\n[Buckets privés chiffrés]" as S3 {
      folder "audios/ (éphémère 7j max)"
      folder "pdfs/ (figés 10 ans)"
      folder "medias/ (logos, photos)"
    }

    component "Scaleway TEM\n(Emails transactionnels)" as TEM
    storage "Scaleway Container Registry\n(Images Docker privées)" as REG
  }
}

' ======================== SERVICES EXTERNES & CI/CD ========================
cloud "Sous-traitant IA (Région UE / Zéro entraînement)" as EXT {
  component "API STT (Whisper) & LLM\n(ex. Scaleway AI / Mistral AI)" as IA_EXT
}

node "CI/CD (GitHub Actions)" as CICD {
  component "Build Docker & Déploiement" as CI_BUILD
  component "Migrations SQL (rôle owner)" as CI_MIG
}

' ======================== FLUX APPLICATIFS ========================
PWA --> CDN : HTTPS (Assets PWA)
PWA --> GW : HTTPS (API REST)
PUB_VIEW --> GW : HTTPS (/public/devis/{token})
BO_UI --> GW : HTTPS (/admin/*)

GW --> API : Routage interne
GW --> BO_API : Routage interne (restreint)

API --> WORKER : Déclenchement asynchrone\n(HTTPS privé après INSERT)
CRON_RETRY --> WORKER : Relance tâches non traitées\n(ix_demande_queue)

' ======================== FLUX BASE DE DONNÉES ========================
API --> PG : VPC / TLS\n(app_user + SET LOCAL | auth_user)
WORKER --> PG : VPC / TLS\n(app_user + SET LOCAL)
BO_API --> PG : VPC / TLS\n(backoffice_user)
CRON_RGPD --> PG : VPC / TLS\n(backoffice_user)
CRON_RETRY --> PG : VPC / TLS\n(backoffice_user / lecture queue)
PG ..> BACKUP : Backup quotidien chiffré

' ======================== FLUX STOCKAGE, MAIL & IA ========================
API --> S3 : PUT/GET (audio, PDF, médias)
WORKER --> S3 : GET (audio à transcrire)
BO_API --> S3 : PUT (logo onboarding)
CRON_RGPD --> S3 : DELETE (audios purgés)

WORKER --> IA_EXT : HTTPS (Audio / Texte)

API --> TEM : API HTTPS (Auth, Envoi devis)
WORKER --> TEM : API HTTPS (Notif devis prêt/erreur)
BO_API --> TEM : API HTTPS (Lien activation pilote)

' ======================== FLUX CI/CD ========================
CI_BUILD --> REG : Push images Docker
REG ..> COMPUTE : Pull au déploiement
CI_MIG --> PG : SQL direct (owner)\n[Uniquement lors des releases]

@enduml
```

---

## 6. Structure du dépôt (Monorepo) & Méthodologie de développement

### Arborescence cible
```text
btp-assist/
├── CLAUDE.md                   # Règles permanentes du projet
├── .graphifyignore             # Exclusions du graphe de connaissances (DEC-066)
├── graphify-out/               # Graphe du code et des docs : local, non versionné, régénérable
├── docker-compose.yml          # PostgreSQL 15+ + MinIO (S3 local) + Mailpit (Emails locaux)
├── frontend/                   # React + TypeScript + Vite (PWA, Portail Public, Back-office)
└── backend/                    # Python 3.12 + FastAPI
    ├── Dockerfile              # Image unique pour API, Worker IA, Back-office et Jobs
    ├── alembic/                # Migrations SQL exécutées avec le rôle owner
    └── app/
        ├── core/               # Config, connexion DB, middleware JWT, contexte RLS
        └── modules/
            ├── m1_auth/        # Inscription, connexion, jetons, profil entreprise, RGPD
            ├── m2_ia/          # Ingestion audio/texte, file d'attente, Whisper + LLM
            ├── m3_catalogue/   # Prestations, import CSV, alias vocaux
            ├── m4_clients/     # Fiches clients, chantiers, photos/notes
            ├── m5_devis/       # Moteur de calcul HT/TVA/TTC, validation, versions
            ├── m6_documents/   # Génération PDF, envoi email, lien public sécurisé
            ├── m7_backoffice/  # Onboarding pilotes, abonnements manuels
            ├── m8_jobs/        # Purge RGPD <= 7 jours, rattrapage de file, relances
            ├── m9_planning/    # Interventions planifiées
            ├── m10_facturation/ # Factures, avoirs, Factur-X, PDP
            └── m11_abonnement/ # Abonnement Stripe Billing
```

### Méthode des « tranches verticales » (Ordre d'implémentation V1)
1. **Étape 0 — Socle** : dépôt Git, `docker-compose.yml` (PostgreSQL 15+, MinIO, Mailpit), connexion DB, rôles SQL (`app_user`, `auth_user`, `backoffice_user`, `owner`), `SET LOCAL` + `FORCE RLS`, thème Tailwind.
2. **Étape 1 — Module M1 (Identité & Profil)** : inscription, connexion JWT, consentement RGPD (`US-42`), profil entreprise (SIRET, décennale, régime TVA, logo S3).
3. **Étape 2 — Modules M3 & M4 (version minimale)** : création manuelle de prestations et de clients (import CSV complet et photos/notes juste après).
4. **Étape 3 — Modules M5 & M6 (Devis & PDF)** : moteur de calcul déterministe HT/TVA/TTC avec tests `pytest`, mentions légales B2B/B2C codées en dur, numérotation continue sans trou, génération PDF S3 et lien public `/public/devis/{token}`.
5. **Étape 4 — Module M2 (Capture & Pipeline IA)** : enregistrement vocal/texte hors-ligne (`IndexedDB` + `idempotency_key`), file PostgreSQL (`ix_demande_queue`), STT Whisper et extraction LLM rattachée au catalogue M3 sans inventer de prix.
6. **Étape 5 — Modules M7 & M8 (Back-office & Jobs RGPD)** : onboarding pilotes, abonnements manuels et purge automatique des audios ($\le 7$ jours).