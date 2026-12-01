# Maquettes Figma — inventaire

> **Source** : fichier Figma « Rudder — design » (`yhXvT4BzlttUzGPy5EVoo4`), relevé en lecture seule le 2026-12-01.
> **Pages** : `01 Composants` (vide), `02 Wireframes` (brouillons, ignorée), `03 Maquettes` (mobile, 393 px), `04 Maquette PC` (1440 × 900).
> **Méthode de rattachement** : les noms d'écrans et les textes qu'ils contiennent sont rapprochés de `docs/01_User_Stories_V1.md`. Un écran sans US identifiable est noté « à rattacher » : aucun rattachement n'a été déduit.
> **Étapes** (`docs/03_Architecture_et_Stack.md`, tranches verticales) :
> - Étape 1 : M1 ;
> - Étape 2 : M3 et M4 ;
> - Étape 3 : M5 et M6 ;
> - Étape 4 : M2.

Lien d'un écran : `https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=<id>`.

## Écrans finaux

Le tableau est trié par étape, puis par module. Les mentions *(V2)* désignent des éléments d'écran qui relèvent de stories reportées en V2 : ils sont visibles dans la maquette, mais hors périmètre V1.

| Écran | Format | Lien Figma | US liées | Module | Étape |
|---|---|---|---|---|---|
| E01 — Connexion | mobile | [5-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=5-2) | US-02 | m1 | 1 |
| D01 — Connexion | PC | [57-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=57-2) | US-02 | m1 | 1 |
| E02 — Inscription | mobile | [4-4](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=4-4) | US-01, US-42 (case CGU / politique de confidentialité) | m1 | 1 |
| E03 — Entreprise et informations légales | mobile | [10-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=10-2) | US-04 | m1 | 1 |
| E04 — Assurance professionnelle | mobile | [12-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=12-2) | US-05 | m1 | 1 |
| E05 — Paiement et facturation | mobile | [16-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=16-2) | US-04 (IBAN), US-05 (conditions de paiement), US-06 (régime de TVA) | m1 | 1 |
| D12 — Onboarding entreprise | PC | [63-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=63-2) | US-04, US-05, US-06 | m1 | 1 |
| E20 — Paramètres | mobile | [51-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=51-2) | US-04, US-05, US-06, US-43 (entrée « Confidentialité et données »), US-11 (notifications) ; relances = US-37 *(V2)* ; « Équipe et accès » : à rattacher | m1 | 1 |
| D11 — Paramètres | PC | [62-194](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=62-194) | US-05, US-06, US-43 ; relances = US-37 *(V2)* | m1 | 1 |
| E21 — Mon compte | mobile | [52-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=52-2) | US-49 (affichage du statut d'abonnement uniquement) | m1 | 1 |
| D10 — Mon compte | PC | [62-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=62-2) | US-49 (affichage du statut d'abonnement uniquement) | m1 | 1 |
| E16 — Catalogue de prix | mobile | [48-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=48-2) | US-23, US-24, US-26 ; import PDF = US-28 *(V2)* | m3 | 2 |
| E17 — Gérer les prestations | mobile | [48-132](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=48-132) | US-24, US-25, US-27 | m3 | 2 |
| D08 — Catalogue de prix | PC | [61-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=61-2) | US-23, US-24, US-25, US-26, US-27 ; import PDF = US-28 *(V2)* | m3 | 2 |
| E18 — Clients (liste et recherche) | mobile | [49-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=49-2) | US-33 | m4 | 2 |
| E19 — Fiche client et chantier | mobile | [49-108](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=49-108) | US-15, US-35 ; « Factures » = US-39 / US-41 *(V2)* | m4 | 2 |
| D07 — Clients | PC | [60-278](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=60-278) | US-33, US-15, US-35 ; « Factures » = US-39 / US-41 *(V2)* | m4 | 2 |
| E10 — Révision du devis (défilement) | mobile | [35-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=35-2) | US-13, US-15, US-17 ; « Oublis possibles » = US-21 *(V2)* | m5 | 3 |
| E10 bis — 1 · Client | mobile | [37-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=37-2) | US-15 | m5 (création du client via le contrat m4) | 3 |
| E10 bis — 1a · Nouvelle fiche client | mobile | [44-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=44-2) | US-15, US-35 (photos du chantier) | m5 (création du client via le contrat m4) | 3 |
| E10 bis — 1b · Client créé, retour au devis | mobile | [44-173](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=44-173) | US-15 | m5 | 3 |
| E10 bis — 4 · Ligne à compléter | mobile | [37-86](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=37-86) | US-13, US-17 (RG_02) | m5 | 3 |
| E10 bis — 5 · Ligne avec prix catalogue | mobile | [40-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=40-2) | US-13, US-17 | m5 | 3 |
| E10 bis — 6 · Oublis possibles | mobile | [37-187](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=37-187) | US-21 *(V2)* | m5 | V2 |
| E11 — Récapitulatif et validation | mobile | [35-243](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=35-243) | US-14, US-15, US-30, US-31, US-07 | m5 | 3 |
| D04 — Révision du devis | PC | [58-244](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=58-244) | US-13, US-14, US-15, US-17, US-31, US-07 ; « Oublis possibles » = US-21 *(V2)* | m5 | 3 |
| E15 — Devis accepté | mobile | [45-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=45-2) | US-18 ; « Planifier le chantier » : à rattacher | m5 | 3 |
| E15 bis — Devis non accepté | mobile | [46-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=46-2) | US-18, US-19, US-20 ; relances = US-37 *(V2)* | m5 | 3 |
| D06 — Devis (liste et suivi) | PC | [60-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=60-2) | US-33, US-18, US-19, US-20 ; « Relancer le client » = US-37 *(V2)* | m5 | 3 |
| E12 — Aperçu du devis | mobile | [43-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=43-2) | US-29, US-31, US-07 | m6 | 3 |
| E13 — Envoyer le devis | mobile | [43-129](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=43-129) | US-32 | m6 | 3 |
| D05 — Aperçu, envoi et signature | PC | [59-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=59-2) | US-29, US-31, US-32 ; signature = US-38 *(V2)*, relances = US-37 *(V2)* | m6 | 3 |
| E14 — Signature du devis | mobile | [43-210](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=43-210) | US-38 *(V2)*, US-37 *(V2)* | à rattacher (aucun module V1) | V2 |
| E14 bis — Signature, relances modifiables | mobile | [47-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=47-2) | US-38 *(V2)*, US-37 *(V2)* | à rattacher (aucun module V1) | V2 |
| E08 — Capture vocale | mobile | [30-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=30-2) | US-08, US-09, US-10 (état « En attente d'envoi ») | m2 | 4 |
| E09 — Saisie de texte | mobile | [30-133](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=30-133) | US-08.1, US-09 | m2 | 4 |
| D03 — Nouveau devis (dictée) | PC | [58-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=58-2) | US-08, US-09, US-10 | m2 | 4 |
| E06 — Gestion des accès | mobile | [19-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=19-2) | à rattacher | à rattacher | à rattacher |
| E07 — Accueil et tableau de bord | mobile | [23-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=23-2) | à rattacher | à rattacher | à rattacher |
| D02 — Accueil | PC | [57-97](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=57-97) | à rattacher | à rattacher | à rattacher |
| E22 — Planning | mobile | [54-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=54-2) | à rattacher | à rattacher | à rattacher |
| D09 — Planning | PC | [61-340](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=61-340) | à rattacher | à rattacher | à rattacher |

**Révision guidée E10 bis.** Une annotation de la maquette (`37-276`) annonce l'ordre 1 Client · 2 Chantier · 3 à 5 lignes · 6 Oublis. Il n'existe pas de frame pour les étapes **2 (Chantier)** et **3** : seules 1, 1a, 1b, 4, 5 et 6 sont maquettées.

## Frames listées à part (statut d'écran final incertain)

| Frame | Lien | Nature probable |
|---|---|---|
| D00 — Gabarit PC | [56-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=56-2) | Gabarit de mise en page (barre latérale, barre haute, zone de contenu) |
| Variante — Taux personnalisé | [17-4](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=17-4) | État d'un bloc de E05 (régime de TVA) |
| Variante — Délai personnalisé | [18-4](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=18-4) | État d'un bloc de E05 (délai / acompte) |
| Variante — Acompte personnalisé | [27-25](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=27-25) | État d'un bloc de E05 (acompte) |
| Variante — Micro au repos | [33-15](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=33-15) | État du bouton micro de E08 |
| Variante — Micro en écoute (appui) | [33-30](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=33-30) | État du bouton micro de E08 |

Éléments ignorés sur la page `03 Maquettes` : 6 textes « Google » isolés, 2 textes « Met une petite », et l'annotation `37-276`.

## Écrans sans US

Ces écrans n'ont aucune user story correspondante dans `docs/01_User_Stories_V1.md`, et aucun rattachement n'a été inventé :

- **E06 — Gestion des accès** : équipe, membres, rôles, invitations. Aucune US ne couvre le multi-utilisateur ; le MPD prévoit seulement `utilisateur.role`.
- **E07 — Accueil et tableau de bord** et **D02 — Accueil** : chiffres clés, accès rapides, éléments « à valider », « prix à renseigner », « à relancer ». La barre de recherche de D02 relève de US-33, mais le tableau de bord lui-même n'a pas de story.
- **E22 — Planning** et **D09 — Planning** : aucune US. Même chose pour le bouton « Planifier le chantier » de E15.
- **Éléments V2 maquettés** (US existante mais reportée) :
  - E10 bis 6 et la section « Oublis possibles » de E10 et D04 : US-21 ;
  - E14 et E14 bis (signature électronique, relances) : US-37 et US-38 ;
  - « Importer un PDF de tarifs » dans E16 et D08 : US-28 ;
  - « Factures » dans E19 et D07 : US-39 et US-41.

## US V1 Must sans écran

Comparaison avec le récapitulatif des 26 US V1 Must (`docs/01_User_Stories_V1.md` §4).

**Sans aucun écran :**
- **US-16 — Création manuelle d'un devis** : aucun écran de création depuis le catalogue sans passer par l'IA. Le « ou saisir au clavier » de D02 mène à la saisie de texte (US-08.1), qui passe par le pipeline IA.
- **US-44 — Informer les clients finaux** : aucune mention RGPD destinée au client final ni contact pour exercer ses droits, que ce soit sur l'aperçu (E12, D05) ou à l'envoi (E13). Les mentions visibles portent sur la rétractation, la médiation et le paiement.
- **US-45 — Durée de conservation des audios** : traitement automatique (m8), aucun écran. Une interface n'est pas forcément requise.
- **US-47 — Back-office d'onboarding** : aucun écran back-office (m7).

**Couvertes partiellement :**
- **US-01** : pas d'écran de vérification d'email (lien reçu, jeton expiré).
- **US-02** : seul le lien « Mot de passe oublié ? » est présent ; il n'y a d'écran ni pour la demande ni pour la réinitialisation.
- **US-42** : la case CGU est présente à l'inscription (E02). En revanche, rien ne montre le consentement avant le premier vocal, ni le parcours de refus qui doit laisser l'application utilisable.
- **US-43** : seule l'entrée « Confidentialité et données » existe dans les Paramètres (E20, D11) ; la page d'information elle-même n'est pas maquettée.
- **US-49** : le statut « Abonnement actif » est affiché côté artisan, mais l'écran de gestion back-office (actif / suspendu) manque.

**Couvertes** : US-04, 05, 06, 08, 09, 10, 13, 14, 15, 23, 24, 25, 29, 30, 31, 32 et 33.

## Écarts entre les tokens (doc 05) et la maquette (à trancher)

**Le fichier Figma ne contient aucune variable, aucun style de couleur et aucun style de texte.** Sur 6 368 nœuds, aucun n'est lié à une variable ou à un style. Les valeurs ci-dessous sont donc des valeurs brutes, relevées sur les pages `03 Maquettes` et `04 Maquette PC`. Pour chaque valeur, le relevé indique entre parenthèses le nombre d'occurrences, sous la forme mobile / PC.

| Token | Valeur doc | Valeur Figma |
|---|---|---|
| Variables / styles | Tokens CSS `--rudder-*` (doc 05 §6) | Aucune variable, aucun style ; valeurs saisies en dur |
| `--rudder-bg` | `#F5F7F8` | `#F5F7F8` (conforme) |
| `--rudder-surface` | `#FFFFFF` | `#FFFFFF` (conforme). S'y ajoutent des blancs translucides `#FFFFFF` à 4–20 % (environ 700 fonds), absents du doc |
| `--rudder-text` | `#17243A` | `#17243A` (conforme) |
| `--rudder-secondary` | `#657588` | `#657588` (conforme), mais aussi `#566577` (34 textes mobiles) et `#8A97A6` (2) |
| `--rudder-border` | `#D8E0E6` | `#D8E0E6`, plus `#E2E8F0` (98 / 72 bordures). `#E2E8F0` n'est cité qu'en alternative au §3 du doc, sans token |
| `--rudder-primary` | `#43BFA2` | `#43BFA2` (conforme) |
| `--rudder-primary-hover` | `#35A88D` | **Absent** de la maquette |
| `--rudder-primary-soft` | `#EBF8F5` | `#EBF8F5` (conforme) |
| *(aucun token)* | — | **`#1F8A72`**, vert foncé : 50 / 35 textes et 117 / 86 bordures |
| `--rudder-success` / `-bg` | `#16A34A` / `#DCFCE7` | Conformes ; s'y ajoute `#4ADE80` (4 fonds) |
| `--rudder-warning` / `-bg` | `#D97706` / `#FEF3C7` | Conformes ; s'y ajoutent `#F59E0B` (8 fonds), `#FFFBEB` (1 fond) et `#92400E` / `#B45309` (textes) |
| `--rudder-error` / `-bg` | `#DC2626` / `#FEE2E2` | Conformes |
| *(hors charte)* | — | `#000000` (30 fonds, 8 textes), `#3B5B8C`, `#4C6B8A`, `#8E7CC3`, `#E6ECF5`, `#EEF1F4` |
| Règle « jamais de blanc sur `#43BFA2` » | Texte `#17243A` sur `#43BFA2` | Une seule exception : l'avatar « CL » de D10 (nœud `62:79`) |
| Police | Plus Jakarta Sans (Inter en repli) | Plus Jakarta Sans (conforme) |
| Graisses | 400, 500, 600, 700 | 500, 600, 700 et **800 ExtraBold** (54 / 50) ; **400 Regular jamais utilisé** |
| H1 (mobile) | 24 px / 700 | 24 px utilisé une seule fois ; titres en 26 px (16), 22 px (13) et 28 px (4) |
| H2 (mobile) | 18 px / 600 | 18 px (20), mais 17 px dominant (57) |
| Corps (mobile) | 16 px / 400–500 | 16 px (36) ; 15 px (62) et 13 px (139) plus fréquents |
| Meta (mobile) | 14 px / 500 | 14 px (142, conforme) ; 13 px également très utilisé |
| Badge (mobile) | 12 px / 600 | 12 px (200, conforme) ; s'y ajoutent 11 px (82), 10 px (54) et des tailles de 6 à 8 px (46 occurrences, non localisées) |
| Tailles non entières | — | 14,4 / 23,04 / 13,68 / 24,48 px (artefacts de mise à l'échelle) |
| Typographie PC | Non définie dans le doc | 14 px (187), 13 px (177), 12 px (110), 11 px (102), 9 px (11) |
| Rayon CTA | 12 px (`rounded-xl`) | 12 px (113 / 82, conforme) |
| Échelle de rayons | Non définie (seul le CTA est spécifié) | 10, 14, 16, 18, 20 px, pilule 999 px (59 / 58), ainsi que 1 à 9 px |
