---
name: check-rls
description: Audite les migrations Alembic, les modèles SQLAlchemy et les routes FastAPI pour garantir l'isolation multi-tenant PostgreSQL (FORCE RLS, rôles et contexte transactionnel). À invoquer après toute création ou modification de table ou d'endpoint.
---

# Audit de sécurité Multi-Tenant & RLS (RG_06)

Lorsque ce skill est invoqué, inspecte les fichiers modifiés ou demandés et vérifie systématiquement chaque point ci-dessous. Produis un rapport clair avec **OK** ou **KO (+ correctif exact)**.

## Checklist obligatoire

1. **Présence de `entreprise_id`**
   - Toute table métier possède une colonne `entreprise_id UUID NOT NULL` référençant `entreprise(id)` (table `entreprise` du MPD, au singulier) avec un index adapté.
2. **Activation stricte du RLS dans Alembic**
   - La migration contient explicitement :
     - `ALTER TABLE <table_name> ENABLE ROW LEVEL SECURITY;`
     - `ALTER TABLE <table_name> FORCE ROW LEVEL SECURITY;`
   - La politique (`CREATE POLICY`) compare `entreprise_id = app_entreprise_id()` (fonction du MPD qui lit `current_setting('app.entreprise_id', true)`). Pour la table `entreprise` elle-même : `id = app_entreprise_id()`.
   - Aucune politique permissive `USING (true)` sur `app_user`.
3. **Séparation des rôles PostgreSQL**
   - Les migrations Alembic s'exécutent uniquement sous `rudder_owner` (`DATABASE_URL_OWNER`, jamais utilisé par l'API).
   - Les routes authentifiées de l'API Métier et du Worker IA utilisent `app_user`.
   - Les routes d'authentification (login, reset MDP) et le portail `/public/devis/{token}` utilisent `auth_user` (accès strictement scopé, hash de token comparé en temps constant).
   - Seuls `m7_backoffice` et `m8_jobs` utilisent `backoffice_user`.
4. **Injection du contexte transactionnel**
   - Chaque session DB applicative exécute `SELECT set_config('app.entreprise_id', :eid, true), set_config('app.utilisateur_id', :uid, true)` (lus par `app_entreprise_id()` / `app_utilisateur_id()` ; cf. `tenant_transaction` dans `backend/app/core/database.py`) (`is_local = true`, compatible PgBouncer en mode transaction).
   - Aucun `SET` global au niveau de la session qui pourrait fuiter entre deux requêtes.
5. **Test d'étanchéité `pytest`**
   - Vérifie qu'il existe un test automatisé créant deux entreprises (A et B) et prouvant qu'une requête authentifiée en tant que A ne peut ni lire, ni modifier, ni supprimer une ressource de B (même en connaissant son UUID).

Si un seul point est **KO**, propose et applique la correction avant de valider la tâche.