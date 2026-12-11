---
name: new-slice
description: Guide étape par étape pour implémenter une tranche verticale complète (Migration Alembic -> Service Python -> Route FastAPI -> Tests Pytest -> Types OpenAPI -> Écran PWA React/Tailwind).
---

# Procédure de livraison d'une tranche verticale

Suis strictement ces 6 étapes dans l'ordre. Ne passe pas à l'étape suivante tant que l'étape en cours n'est pas validée.

## Étape 1 — Cadrage & Plan (sans coder)
- Identifie le module propriétaire (`m1_auth` à `m11_abonnement`) et les User Stories concernées.
- Liste les fichiers à créer/modifier côté backend et frontend.
- Vérifie qu'aucun module n'écrit directement dans les tables d'un autre module.
- Attends la validation du plan par l'utilisateur avant d'écrire le code.

## Étape 2 — Base de données (Alembic + SQLAlchemy)
- Crée le modèle SQLAlchemy async dans le module cible.
- Génère la migration Alembic avec `entreprise_id`, index, contraintes et politiques `FORCE RLS` (cf. skill `/check-rls`).
- Applique la migration sur le PostgreSQL Docker local.

## Étape 3 — Logique métier & API (FastAPI)
- Implémente les schémas Pydantic (entrée/sortie) et le service métier en petites fonctions lisibles.
- Utilise `decimal.Decimal` pour tout montant ou quantité financière (RG_03).
- Expose les routes REST avec les dépendances d'authentification et le bon rôle DB (`app_user`, `auth_user` ou `backoffice_user`).

## Étape 4 — Tests automatisés (`pytest`)
- Écris les tests unitaires (règles métier, cas limites) et d'intégration (isolation RLS entre 2 entreprises).
- Exécute `pytest` et corrige jusqu'à obtenir 100 % de succès.

## Étape 5 — Synchronisation Frontend (React + TypeScript)
- Régénère les types TypeScript depuis le schéma OpenAPI FastAPI via `openapi-typescript`.
- Crée les hooks TanStack Query et l'écran PWA mobile-first en Tailwind CSS (boutons accessibles au pouce, contraste élevé, états de chargement et d'erreur clairs).
- Si la fonctionnalité touche à la capture terrain, gère le mode hors-ligne via Dexie.js + `idempotency_key`.

## Étape 6 — Vérification finale
- Fournis les commandes exactes pour tester la tranche en local (URL frontend, vérification Mailpit/MinIO si applicable).
- Rappelle à l'utilisateur de faire un `git commit` propre puis `/clear` avant la tranche suivante.