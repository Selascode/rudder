# Identité Visuelle & Design System — RUDDER

> **Source de vérité** : la maquette Figma « Rudder — design » ([lien](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design)). Ce document en est dérivé (DEC-012). En cas d'écart, la maquette prévaut, et ce document doit être mis à jour.
> **Méthode** : les valeurs ci-dessous ont été relevées le 2026-12-01 sur les pages `03 Maquettes` (mobile 393 px) et `04 Maquette PC` (1440 × 900). Le fichier Figma ne définit ni variable ni style : les tokens ci-dessous sont les valeurs dominantes par rôle.
> **Usage** : référence pour le frontend (PWA React + TypeScript + Tailwind CSS) et pour les devis PDF (WeasyPrint).

---

## 1. Identité de marque & Logo

- **Nom de l'application** : **Rudder** (logotype en capitales : `RUDDER`).
- **Positionnement** : assistant mobile-first de création de devis vocaux et écrits par IA pour les artisans du BTP.
- **Personnalité visuelle** : fiable, carrée, moderne, robuste et immédiatement lisible en extérieur (plein soleil sur chantier).

### Logo dans la maquette
> La maquette utilise une **version simplifiée** du symbole (mire construite en formes, texte en Plus Jakarta Sans). Le **logo officiel** est celui des fichiers SVG ci-dessous : roue de gouvernail à rayons en pagaie, lettrage `RUDDER` sur mesure. Il prévaut pour l'application, les icônes et les PDF.

- **Symbole** : barre de gouvernail / boussole stylisée, en vert menthe `#43BFA2`.
- **Séparateur** : filet vertical fin entre le symbole et le nom (écrans de connexion mobiles).
- **Logotype** : `RUDDER` en capitales géométriques ExtraBold.
- **Sur fond sombre** `#17243A` (en-têtes, panneau de marque, barre latérale) : le logotype est blanc `#FFFFFF` et le symbole reste menthe. Sur PC, le symbole est placé dans une pastille menthe arrondie.

### Fichiers
- **Sources officielles** (`frontend/public/assets/`) : `logo-rudder-full.svg` (logo horizontal) et `logo-rudder-icon.svg` (symbole seul), en tracés vectoriels bleu nuit `#17243A`.
- **Déclinaisons PNG** : `logo-rudder-full.png` (1510 × 380) et `logo-rudder-icon.png` (400 × 400).
- **Icônes PWA** : générées depuis `logo-rudder-icon.svg` (`frontend/pwa-assets.config.ts`) : `pwa-64x64.png`, `pwa-192x192.png`, `pwa-512x512.png`, `maskable-icon-512x512.png` (fond blanc), `apple-touch-icon-180x180.png`, `favicon.ico`.
- **Zone de protection** : un espace vide au moins égal à la hauteur de la lettre `R` autour du logo.
- **Interdictions** : ne pas déformer le logo et ne pas modifier ses couleurs.

---

## 2. Palette de couleurs

### Surfaces

| Rôle | Token | HEX | Usage relevé dans la maquette |
| :--- | :--- | :--- | :--- |
| Fond principal | `--rudder-bg` | `#F5F7F8` | Arrière-plan des écrans et des listes |
| Surface / carte | `--rudder-surface` | `#FFFFFF` | Cartes, champs, feuilles, barres d'actions |
| Bandeau sombre | `--rudder-ink` | `#17243A` | En-têtes mobiles (avec trame de plan), barre latérale PC, panneau de marque, boutons segmentés actifs |
| Voile sur sombre | `--rudder-on-ink-surface` | `#FFFFFF` à 4–8 % | Cartes et trame posées sur le bandeau sombre |
| Bordure sur sombre | `--rudder-on-ink-border` | `#FFFFFF` à 10–20 % | Contours des éléments sur le bandeau sombre |

### Textes et icônes

| Rôle | Token | HEX | Usage |
| :--- | :--- | :--- | :--- |
| Texte principal | `--rudder-text` | `#17243A` | Titres, valeurs, montants, texte des CTA |
| Texte secondaire | `--rudder-secondary` | `#657588` | Méta, aides, placeholders, en-têtes de tableau |
| Libellé fort | `--rudder-label` | `#566577` | Surtitres en capitales (`IDENTITÉ`, `CONTRAT`) et aides sous les champs |
| Accent | `--rudder-accent` | `#1F8A72` | **Icônes**, liens, texte des badges sur `#EBF8F5`, étiquettes de type (`Prestation`, `Forfait`) |
| Texte sur sombre | `--rudder-on-ink` | `#FFFFFF` | Titres des en-têtes, élément de navigation actif |
| Texte sur sombre atténué | `--rudder-on-ink-muted` | `#FFFFFF` à 60–70 % | Sous-titres des en-têtes, navigation inactive (PC) |

### Bordures

| Rôle | Token | HEX | Usage |
| :--- | :--- | :--- | :--- |
| Bordure de structure | `--rudder-border` | `#E2E8F0` | Cartes, barres d'actions fixes, groupes de liste, séparateurs |
| Bordure de contrôle | `--rudder-border-control` | `#D8E0E6` | Champs, cases à cocher, boutons radio, sélecteurs |
| Bordure active | `--rudder-border-focus` | `#43BFA2` | Champ en cours de saisie, option sélectionnée |

### Action

| Rôle | Token | HEX | Usage |
| :--- | :--- | :--- | :--- |
| Primaire | `--rudder-primary` | `#43BFA2` | Bouton micro, CTA principaux (« Se connecter », « Continuer », « Valider le devis ») |
| Primaire doux | `--rudder-primary-soft` | `#EBF8F5` | Fond des badges, des options sélectionnées, des encarts d'aide et de l'élément de menu actif |

L'état survol ou pressé du primaire **n'est pas dessiné dans la maquette**. L'ancien `#35A88D` est retiré tant qu'il n'est pas maquetté.

### États (devis et alertes)

| État | Token | HEX | Fond | Usage |
| :--- | :--- | :--- | :--- | :--- |
| Succès | `--rudder-success` | `#16A34A` | `#DCFCE7` | `Accepté`, `Validé`, `Vérifié`, abonnement `Actif` |
| Alerte | `--rudder-warning` | `#D97706` | `#FEF3C7` | RG_02 « Prix à renseigner », `Envoyé` / en attente, hors-ligne, champ à vérifier |
| Erreur | `--rudder-error` | `#DC2626` | `#FEE2E2` | `Refusé`, échec, suspension, action destructrice |
| Neutre | — | `#657588` | `#F5F7F8` | `Brouillon`, `Archivé`, `Clôturé` |
| Succès fort | `--rudder-success-strong` | `#166534` | — | Jauge de mot de passe « Excellent » (ajout du 2026-12-02, hors maquette) |

**Jauge de robustesse du mot de passe** (E02, E26) : 4 segments ; Faible `#DC2626`, Moyen `#D97706`, Bon `#16A34A`, Excellent `#166534`. Un libellé texte accompagne toujours la couleur.

**Teintes ponctuelles non tokenisées**, relevées en faible nombre et à confirmer avant tout usage :
- `#F59E0B` : pastille d'état ;
- `#4ADE80` ;
- `#92400E` et `#B45309` : texte sur fond d'alerte ;
- `#3B5B8C`, `#4C6B8A` et `#8E7CC3` : catégories du planning ;
- `#000000` : barre d'état iOS.

---

## 3. Accessibilité & contraintes chantier

1. **Contraste sur `#43BFA2`** : jamais de texte blanc sur un fond `#43BFA2` (environ 2,3:1). On utilise toujours `#17243A` (environ 7,5:1, WCAG AAA). La maquette respecte cette règle partout, sauf l'avatar « CL » de D10 (nœud `62:79`), à corriger dans Figma.
2. **Texte d'alerte** : `#D97706` sur `#FEF3C7` (environ 3:1) n'atteint pas le niveau AA pour un texte courant. On le réserve aux badges courts et aux icônes. Pour un paragraphe sur fond d'alerte, on utilise `#92400E` (écran E10 bis 3).
3. **Ergonomie tactile** : zone cliquable d'au moins 44 × 44 px (pastilles « Retour » de la maquette) ; CTA principaux de 56 px de haut.
4. **Hiérarchie par la surface** : cartes blanches sur `#F5F7F8`, bordure `#E2E8F0` et ombre légère plutôt que des ombres lourdes.

---

## 4. Typographie

- **Police** : `Plus Jakarta Sans`, seule police de la maquette, avec `Inter` en repli technique.
- **Graisses utilisées** : 500 (Medium), 600 (SemiBold), 700 (Bold) et 800 (ExtraBold). **Le 400 n'est pas utilisé.**
- **Chiffres financiers** : `font-variant-numeric: tabular-nums` (`tabular-nums` en Tailwind) sur les prix, quantités et totaux.
- **Hors échelle** : l'aperçu PDF miniature (E12) utilise des tailles de 6 à 8 px, propres à la vignette. Elles ne font pas partie de l'échelle de l'interface.

### Mobile (393 px)

| Rôle | Taille | Graisse | Couleur | Exemples dans la maquette |
| :--- | :--- | :--- | :--- | :--- |
| Titre d'écran (bandeau sombre) | 26 px | 800 | `#FFFFFF` | « Votre entreprise », « Capture vocale » |
| Titre de carte | 22 px | 800 | `#17243A` | « Qui est le client ? », « Oublis possibles » |
| Titre de section | 18 px | 700 | `#17243A` | « Accès rapides », « Lignes de prestations » |
| Titre d'en-tête compact | 17 px | 700 | `#FFFFFF` | « Salle de bain — Martin » |
| CTA / bouton | 16 px | 700 | `#17243A` | « Continuer », « Valider le client » |
| Valeur saisie | 15–16 px | 500 | `#17243A` | Valeurs de champs |
| Titre de ligne / d'option | 14–15 px | 700 | `#17243A` | « Ajouter votre logo », titres de réglages |
| Libellé de champ | 13 px | 600 | `#17243A` | « Email », « Mot de passe » |
| Texte secondaire | 14 px | 500 | `#657588` | Placeholders, aides |
| Méta | 12 px | 500 | `#657588` | « 48 contacts », sous-titres |
| Badge | 12 px | 600 | `#1F8A72` sur `#EBF8F5`, ou couleur d'état | « Client », « Ligne 2 sur 3 » |
| Surtitre (capitales) | 10–12 px | 700 | `#566577` / `#657588` | « IDENTITÉ », « QUANTITÉ » |
| Étape de traitement | 11 px | 600 | `#657588` | « Transcription », « Extraction » |

### PC (1440 × 900)

| Rôle | Taille | Graisse | Couleur | Exemples |
| :--- | :--- | :--- | :--- | :--- |
| Titre de page | 26 px | 800 | `#17243A` | « Nouveau devis », « Bonjour Camille » |
| Titre de carte / CTA | 15–16 px | 700 | `#17243A` | « Se connecter », « Terminer et analyser » |
| Titre de ligne de tableau | 14 px | 700 | `#17243A` | « Salle de bain », montants |
| Navigation latérale | 14 px | 600 | `#FFFFFF` (actif) / `#FFFFFF` à 65 % | « Accueil », « Devis » |
| Corps / libellé | 13 px | 500–600 | `#17243A` / `#657588` | Libellés, sous-titres |
| Méta | 12 px | 500 | `#657588` | « 48 contacts » |
| En-tête de tableau | 11 px | 700, capitales | `#657588` | « CHANTIER », « CLIENT » |

---

## 5. Rayons

| Composant | Mobile | PC |
| :--- | :--- | :--- |
| Badge, statut, filtre, pilule | 999 px | 999 px |
| CTA principal | 14 px | 12 px |
| Bouton secondaire | 14 px | 12–14 px |
| Champ de saisie | 12 px | 12 px |
| Option sélectionnable | 14 px | — |
| Groupe de liste (réglages) | 16 px | — |
| Carte | 20 px (18 px) | 18 px |
| Feuille basse (connexion, inscription) | 28 px (haut uniquement) | — |
| Pastille d'icône | 10–12 px | — |
| Élément de navigation | — | 10 px |

---

## 6. Composants & devis PDF

### Composants PWA (tels que maquettés)
- **Bouton micro** : élément focal de la capture. Cercle `#17243A` avec icône menthe, anneaux concentriques menthe, halo animé pendant l'écoute (E08, D03).
- **CTA primaire** : fond `#43BFA2`, texte `#17243A` 16 px Bold, hauteur 56 px, rayon 14 px sur mobile et 12 px sur PC.
- **Bouton secondaire** (« Retour », « Plus tard ») : fond `#FFFFFF`, bordure `#17243A`, texte `#17243A`.
- **Barre d'actions fixe** (mobile) : fond blanc, bordure haute `#E2E8F0`, avec un bouton secondaire et le CTA côte à côte.
- **Option sélectionnable** : carte bordée `#D8E0E6`. Une fois sélectionnée, elle prend un fond `#EBF8F5`, une bordure `#43BFA2` et un bouton radio plein.
- **Ligne « Prix à renseigner » (RG_02)** : mise en avant `#D97706` et badge sur `#FEF3C7`, qui imposent la relecture avant validation.
- **Hors-ligne / en attente d'envoi** : encart `#FEF3C7`, icône `#D97706` et bouton « Réessayer » `#17243A` (D03).

### Devis PDF (WeasyPrint, module M6)
- **Fond** : blanc `#FFFFFF`.
- **En-tête** : logo de l'artisan ; titres et encadré des totaux en `#17243A`.
- **Accents** : `#43BFA2` en touches sobres, fond `#F5F7F8` pour les en-têtes de tableau.
- **Mentions légales** : en `#657588`, de 9 à 10 pt (aperçu E12 / D05).

---

## 7. Tokens prêts pour le code

À intégrer dans `frontend/src/index.css` :

```css
:root {
  /* Surfaces */
  --rudder-bg: #F5F7F8;
  --rudder-surface: #FFFFFF;
  --rudder-ink: #17243A;                    /* bandeau sombre */
  --rudder-on-ink-surface: rgb(255 255 255 / 0.06);
  --rudder-on-ink-border: rgb(255 255 255 / 0.15);

  /* Textes & icônes */
  --rudder-text: #17243A;
  --rudder-secondary: #657588;
  --rudder-label: #566577;
  --rudder-accent: #1F8A72;
  --rudder-on-ink: #FFFFFF;
  --rudder-on-ink-muted: rgb(255 255 255 / 0.65);

  /* Bordures */
  --rudder-border: #E2E8F0;
  --rudder-border-control: #D8E0E6;
  --rudder-border-focus: #43BFA2;

  /* Action */
  --rudder-primary: #43BFA2;
  --rudder-primary-soft: #EBF8F5;

  /* États */
  --rudder-success: #16A34A;
  --rudder-success-bg: #DCFCE7;
  --rudder-success-strong: #166534;         /* jauge mot de passe « Excellent » */
  --rudder-warning: #D97706;
  --rudder-warning-bg: #FEF3C7;
  --rudder-warning-text: #92400E;           /* paragraphe sur fond d'alerte (AA) */
  --rudder-error: #DC2626;
  --rudder-error-bg: #FEE2E2;

  /* Rayons */
  --rudder-radius-pill: 999px;
  --rudder-radius-field: 12px;
  --rudder-radius-cta: 14px;                /* 12px sur PC */
  --rudder-radius-list: 16px;
  --rudder-radius-card: 20px;               /* 18px sur PC */
  --rudder-radius-sheet: 28px;              /* feuille basse mobile (E01, E02) */
}
```
