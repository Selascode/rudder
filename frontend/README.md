# Rudder — Frontend

PWA mobile-first (React 19 + TypeScript 7 + Vite 8 + Tailwind CSS v4 + `vite-plugin-pwa`).
Règles du projet : [`CLAUDE.md`](../CLAUDE.md) ; charte visuelle : [`docs/05_Identite_Visuelle_Rudder.md`](../docs/05_Identite_Visuelle_Rudder.md) ;
écrans de référence : [`docs/MAQUETTES.md`](../docs/MAQUETTES.md) (la maquette Figma fait foi, DEC-012).

## Prérequis

- Node.js 24 et npm 11 (DEC-014)
- API locale pour les tranches suivantes : voir [`backend/README.md`](../backend/README.md)

## Commandes

```bash
cd frontend
npm ci                       # installation reproductible (package-lock.json)
npm run dev                  # http://localhost:5173 (origine autorisée par CORS_ORIGINS côté API)
npm run typecheck            # tsc -b, mode strict
npm run build                # typecheck + build de production (dist/, service worker inclus)
npm run preview              # sert dist/ pour tester la PWA installée (proxy /api inclus)
npm test                     # Vitest + Testing Library
npm run e2e                  # parcours de bout en bout (Playwright), voir ci-dessous
npm run api:types            # régénère src/api/schema.d.ts depuis backend/openapi.json
npm run generate-pwa-assets  # régénère les icônes depuis public/assets/logo-rudder-icon.svg
```

## Développement local : proxy API

En développement (`npm run dev`) et en prévisualisation (`npm run preview`), Vite redirige
**`/api/*` vers l'API** (`http://localhost:8000` par défaut) en retirant le préfixe `/api`.
La PWA et l'API partagent donc la même origine : aucune configuration CORS n'est nécessaire,
et le cookie de refresh n'est jamais traité comme un cookie tiers.

- **Préfixe côté code** : `VITE_API_BASE_URL`, qui vaut `/api` par défaut (`src/config.ts`).
- **Cookie de refresh** : l'API le pose avec `Path=/auth`. Le proxy le réécrit en
  `Path=/api/auth` (`cookiePathRewrite`) ; sans cela, le navigateur ne le renverrait pas
  à `/api/auth/refresh`.
- **API lancée hors Docker** (par exemple `uv run uvicorn app.main:app --port 8001`) :
  `API_PROXY_TARGET=http://localhost:8001 npm run dev`.
- **Service worker** : il ignore `/api/*` (`navigateFallbackDenylist`).
- **En production**, le reverse proxy devra servir l'API sous `/api` avec la même
  réécriture du chemin du cookie, ou bien l'API devra poser directement `Path=/api/auth`
  (DEC-016).

### Tester le parcours d'inscription

1. `docker compose up -d --build api`, pour une image d'API à jour.
2. `cd frontend && npm run dev`, puis ouvrir http://localhost:5173/inscription.
3. Ouvrir l'email reçu dans Mailpit (http://localhost:8025) et cliquer sur le lien
   `/verification-email?token=…`.
4. Se connecter sur http://localhost:5173/connexion.

## Tests de bout en bout

```bash
docker compose up -d db minio mailpit   # à la racine du dépôt
cd frontend
npx playwright install chromium         # la première fois
npm run e2e
npx playwright show-trace test-results/<test>/trace.zip   # revoir un échec pas à pas
```

Playwright construit la PWA, recrée la base **`rudder_e2e`** et lance l'API et le worker IA
(`backend/scripts/pile_e2e.py`) sur des ports à part, 4174 et 8010. La base de développement
n'est jamais touchée ; l'IA, les SMS, la PDP et Stripe sont simulés.

Un parcours ne joue à l'écran que ce qu'il contrôle : compte, client et catalogue sont préparés
par l'API (`e2e/outils.ts`). Réserver ces tests aux parcours qui traversent plusieurs modules ;
un écran seul se teste avec Vitest, une règle métier avec `pytest`.

## Charte et tokens

- `src/index.css` contient **à l'identique** le bloc `:root` du doc 05 §7. Toute évolution passe d'abord par le doc 05.
- Les tokens sont exposés à Tailwind via `@theme inline`. **La palette par défaut de Tailwind est désactivée** : seules les couleurs de la charte existent.
  - Couleurs : `bg-ink`, `bg-primary`, `text-label`, `border-control`…
  - Rayons : `rounded-cta`, `rounded-card`…
  - Tailles de texte par rôle : `text-ecran`, `text-carte`, `text-meta`…
- Règle de contraste : sur `bg-primary`, le texte est toujours `text-text` (`#17243A`), jamais blanc.
- Montants : toujours `tabular-nums`. Aucun calcul HT, TVA ou TTC n'est fait côté frontend (RG_03).
- Police : Plus Jakarta Sans auto-hébergée (`@fontsource`, graisses 500 à 800). Aucun CDN tiers n'est utilisé (RGPD).

## PWA

- **Service worker** : actif **uniquement dans le build** (`devOptions.enabled: false`). Pour le tester, lancer `npm run build && npm run preview`.
- **Mise à jour** : `registerType: 'autoUpdate'`. Le précache Workbox couvre le JS, le CSS, le HTML, les polices `woff2` et les images.
- **Icônes** (`public/assets/`) : elles sont générées depuis le SVG officiel par `pwa-assets.config.ts` (64, 192 et 512, maskable 512 sur fond blanc, Apple 180, favicon). Après tout changement de logo, relancer `npm run generate-pwa-assets` et committer les PNG.

## Structure

```
frontend/
├── index.html              # lang="fr", theme-color, favicon / apple-touch-icon
├── public/assets/          # logos (SVG officiels + PNG) et icônes PWA générées
├── pwa-assets.config.ts    # génération des icônes
├── vite.config.ts          # React, Tailwind, PWA, proxy /api, chunk zxcvbn
├── vitest.config.ts        # tests (jsdom)
└── src/
    ├── api/                # schema.d.ts (généré), client openapi-fetch, fetch authentifié, erreurs
    ├── auth/               # jeton en mémoire, refresh unique, session, route protégée
    ├── ui/                 # composants de la charte (Bouton, ChampTexte, Pastilles, Carte…)
    ├── m1/                 # module M1 : pages, onboarding, schémas Zod, requêtes TanStack Query
    ├── pages/              # accueil et porte de la dictée provisoires, page d'erreur (errorElement)
    ├── routes.tsx          # table des routes (React Router v7)
    └── index.css           # tokens du doc 05 + Tailwind
```

## Écrans de la tranche M1

| Route | Écran | Remarque |
|---|---|---|
| `/connexion`, `/inscription` | E01, E02 | onglets, jauge de robustesse (DEC-015) |
| `/verification-envoyee`, `/verification-email`, `/lien-expire` | E23, vérification, E24 | `/verification-email` est fixé par le lien des emails |
| `/mot-de-passe-oublie`, `/reinitialisation-mot-de-passe` | E25, E26 | `/reinitialisation-mot-de-passe` est fixé par le lien des emails |
| `/onboarding/entreprise`, `/assurance`, `/paiement` | E03, E04, E05 | `PATCH /entreprise` par étape ; profil incomplet → onboarding après connexion |
| `/devis/nouveau` | porte de la dictée | sans consentement → E27 ; sinon dictée (provisoire jusqu'à M2), DEC-017 |
| `/consentement-dictee`, `/consentement-dictee/refus` | E27, E28 | consentement `TRAITEMENT_VOCAL_IA` ; E27 renvoie vers `/devis/nouveau` si déjà donné |
| `/confidentialite` | E29 | export, suppression et retrait du consentement : « Bientôt » |

Toute erreur de rendu affiche `PageErreur` (`errorElement` de la route racine) ; les écrans qui
chargent des données affichent un état de chargement et, en cas d'échec, un message avec
« Réessayer » (`src/ui/Etats.tsx`). Aucun échec ne doit produire un écran blanc.

Les éléments maquettés sans API sont affichés désactivés avec « Bientôt » (logo, acompte, couvertures
autres que la décennale, export et suppression, retrait du consentement) ; les fonctions hors V1
(remplissage SIRENE, scan d'attestation, scan de RIB) sont masquées. Le code APE (E03) et la date
de validité de la décennale (E04) sont facultatifs ; une attestation expirée déclenche une alerte
sur E04 pendant la saisie et sur l'accueil (indicateur `decennale_expiree` de l'API), sans rien
bloquer (DEC-018).
