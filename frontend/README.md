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
├── src/
│   ├── index.css           # tokens du doc 05 + Tailwind
│   ├── main.tsx            # polices, styles, montage React
│   └── App.tsx             # écran témoin du socle (remplacé par E01 à la tranche M1)
└── vite.config.ts          # React, Tailwind, PWA, port 5173
```

Arriveront avec les tranches qui les utilisent : Dexie.js (hors-ligne), React Hook Form et Zod, TanStack Query, `openapi-typescript`.
