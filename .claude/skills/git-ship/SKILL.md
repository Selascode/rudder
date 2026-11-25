---
name: git-ship
description: Prépare et exécute un commit ou une PR propre après avoir vérifié l'absence de secrets, la qualité du code (ruff/tsc), les tests pytest et le format Conventional Commits par module.
---

# Procédure de livraison Git propre

Avant tout `git commit` ou `git push`, exécute obligatoirement ces 5 vérifications :

1. **Audit des fichiers & secrets (`git status` + `git diff`)**
   - Vérifie qu'aucun fichier sensible (`.env`, clés privées, dumps SQL, fichiers temporaires) n'est suivi.
   - Vérifie que chaque modification correspond uniquement à la tranche en cours (pas de changements parasites).

2. **Contrôles qualité locaux**
   - Backend (`backend/`) : lance `ruff check .` et `pytest` (tous les tests doivent passer).
   - Frontend (`frontend/`) : lance `npm run typecheck` (ou `tsc --noEmit`).
   - Si une commande échoue, corrige avant de commiter.

3. **Branche de travail**
   - Ne commite jamais directement sur `main` pour une nouvelle fonctionnalité : crée une branche explicite (`feat/m1-auth`, `fix/m5-tva-arrondi`, `chore/docker-socle`).

4. **Message au format Conventional Commits (scopé par module)**
   - Format strict : `<type>(<scope>): <description courte à l'impératif>`
   - Types autorisés : `feat`, `fix`, `refactor`, `test`, `chore`, `docs`.
   - Scopes du projet : `socle`, `m1-auth`, `m2-ia`, `m3-catalogue`, `m4-clients`, `m5-devis`, `m6-pdf`, `m7-backoffice`, `m8-jobs`, `pwa`.
   - Exemple : `feat(m5-devis): ajoute le calcul déterministe HT/TVA/TTC en Decimal`

5. **Validation utilisateur**
   - Affiche la liste des fichiers stagés et le message de commit proposé, puis demande confirmation avant d'exécuter `git commit` (et `gh pr create` si demandé).