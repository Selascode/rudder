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
npm run preview              # sert dist/ pour tester la PWA installée
npm run generate-pwa-assets  # régénère les icônes depuis public/assets/logo-rudder-icon.svg
```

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
