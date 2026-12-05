# Maquettes Figma — inventaire

> **Source** : fichier Figma « Rudder — design » (`yhXvT4BzlttUzGPy5EVoo4`), relevé le 2026-12-01, puis complété le même jour par 21 écrans générés pour les US manquantes (marqués *[ajouté]*).
> **Pages** : `01 Composants` (vide), `02 Wireframes` (brouillons, ignorée), `03 Maquettes` (mobile, 393 px), `04 Maquette PC` (1440 × 900), `05 Back-office` (PC, équipe Rudder).
> **Vérité visuelle** : la maquette fait foi ; les tokens qui en sont dérivés sont dans `docs/05_Identite_Visuelle_Rudder.md` (DEC-012).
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
| E23 — Vérification de l’email *[ajouté]* | mobile | [80-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=80-2) | US-01 | m1 | 1 |
| D13 — Vérification de l’email *[ajouté]* | PC | [86-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=86-2) | US-01 | m1 | 1 |
| E24 — Lien de vérification expiré *[ajouté]* | mobile | [80-58](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=80-58) | US-01 (« Recevoir un nouveau lien » : `POST /auth/resend-verification`, ancien lien invalidé, DEC-013, branche `feat/m1-renvoi-verification`) | m1 | 1 |
| D14 — Lien de vérification expiré *[ajouté]* | PC | [86-98](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=86-98) | US-01 (idem) | m1 | 1 |
| E25 — Mot de passe oublié *[ajouté]* | mobile | [80-114](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=80-114) | US-02 (réponse neutre, lien 1 h) | m1 | 1 |
| D15 — Mot de passe oublié *[ajouté]* | PC | [86-393](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=86-393) | US-02 | m1 | 1 |
| E26 — Nouveau mot de passe *[ajouté]* | mobile | [80-170](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=80-170) | US-02 (10 caractères min., sessions révoquées) | m1 | 1 |
| D16 — Nouveau mot de passe *[ajouté]* | PC | [86-290](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=86-290) | US-02 | m1 | 1 |
| E02 — Inscription | mobile | [4-4](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=4-4) | US-01, US-42 (case CGU / politique de confidentialité) | m1 | 1 |
| E03 — Entreprise et informations légales | mobile | [10-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=10-2) | US-04 | m1 | 1 |
| E04 — Assurance professionnelle | mobile | [12-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=12-2) | US-05 | m1 | 1 |
| E05 — Paiement et facturation | mobile | [16-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=16-2) | US-04 (IBAN), US-05 (conditions de paiement), US-06 (régime de TVA) | m1 | 1 |
| D12 — Onboarding entreprise | PC | [63-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=63-2) | US-04, US-05, US-06 | m1 | 1 |
| E20 — Paramètres | mobile | [51-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=51-2) | US-04, US-05, US-06, US-43 (entrée « Confidentialité et données »), US-11 (notifications) ; relances = US-37 *(V2)* ; « Équipe et accès » : à rattacher | m1 | 1 |
| D11 — Paramètres | PC | [62-194](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=62-194) | US-05, US-06, US-43 ; relances = US-37 *(V2)* | m1 | 1 |
| E27 — Consentement avant la première dictée *[ajouté]* | mobile | [82-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=82-2) | US-42 | m1 (consentements) · utilisé par m2 | 1 |
| D17 — Consentement avant la première dictée *[ajouté]* | PC | [87-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=87-2) | US-42 | m1 · utilisé par m2 | 1 |
| E28 — Dictée refusée, continuer sans la voix *[ajouté]* | mobile | [82-127](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=82-127) | US-42 (refus), US-16 | m1 · m5 | 1 |
| D18 — Dictée refusée, continuer sans la voix *[ajouté]* | PC | [87-283](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=87-283) | US-42 (refus), US-16 | m1 · m5 | 1 |
| E29 — Confidentialité et données *[ajouté]* | mobile | [83-213](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=83-213) | US-43 ; export / suppression = US-46 (Should) | m1 | 1 |
| D19 — Confidentialité et données *[ajouté]* | PC | [87-553](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=87-553) | US-43 ; US-46 (Should) | m1 | 1 |
| E21 — Mon compte | mobile | [52-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=52-2) | US-49 (affichage du statut d'abonnement uniquement) | m1 | 1 |
| D10 — Mon compte | PC | [62-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=62-2) | US-49 (affichage du statut d'abonnement uniquement) | m1 | 1 |
| E16 — Catalogue de prix | mobile | [48-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=48-2) | US-23, US-24, US-26 ; import PDF = US-28 *(V2)* | m3 | 2 |
| E17 — Gérer les prestations | mobile | [48-132](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=48-132) | US-24, US-25, US-27 | m3 | 2 |
| D08 — Catalogue de prix | PC | [61-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=61-2) | US-23, US-24, US-25, US-26, US-27 ; import PDF = US-28 *(V2)* | m3 | 2 |
| E18 — Clients (liste et recherche) | mobile | [49-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=49-2) | US-33 | m4 | 2 |
| E19 — Fiche client et chantier | mobile | [49-108](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=49-108) | US-15, US-35 ; « Factures » = US-39 / US-41 *(V2)* | m4 | 2 |
| D07 — Clients | PC | [60-278](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=60-278) | US-33, US-15, US-35 ; « Factures » = US-39 / US-41 *(V2)* | m4 | 2 |
| E30 — Nouveau devis depuis le catalogue *[ajouté]* | mobile | [82-218](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=82-218) | US-16 (sans IA ; ligne libre = prix à renseigner, RG_02) | m5 | 3 |
| D20 — Nouveau devis depuis le catalogue *[ajouté]* | PC | [87-905](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=87-905) | US-16 | m5 | 3 |
| E10 — Révision du devis (défilement) | mobile | [35-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=35-2) | US-13, US-15, US-17 ; « Oublis possibles » = US-21 *(V2)* | m5 | 3 |
| E10 bis — 1 · Client | mobile | [37-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=37-2) | US-15 | m5 (création du client via le contrat m4) | 3 |
| E10 bis — 1a · Nouvelle fiche client | mobile | [44-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=44-2) | US-15, US-35 (photos du chantier) | m5 (création du client via le contrat m4) | 3 |
| E10 bis — 1b · Client créé, retour au devis | mobile | [44-173](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=44-173) | US-15 | m5 | 3 |
| E10 bis — 2 · Chantier *[ajouté]* | mobile | [81-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=81-2) | US-15 (adresse de chantier) | m5 | 3 |
| E10 bis — 3 · Ligne avec quantité estimée *[ajouté]* | mobile | [81-92](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=81-92) | US-13 (champ à faible confiance mis en évidence) | m5 | 3 |
| E10 bis — 4 · Ligne à compléter | mobile | [37-86](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=37-86) | US-13, US-17 (RG_02) | m5 | 3 |
| E10 bis — 5 · Ligne avec prix catalogue | mobile | [40-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=40-2) | US-13, US-17 | m5 | 3 |
| E10 bis — 6 · Oublis possibles | mobile | [37-187](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=37-187) | US-21 *(V2)* | m5 | V2 |
| E11 — Récapitulatif et validation | mobile | [35-243](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=35-243) | US-14, US-15, US-30, US-31, US-07 | m5 | 3 |
| D04 — Révision du devis | PC | [58-244](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=58-244) | US-13, US-14, US-15, US-17, US-31, US-07 ; « Oublis possibles » = US-21 *(V2)* | m5 | 3 |
| E15 — Devis accepté | mobile | [45-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=45-2) | US-18 ; « Planifier le chantier » : à rattacher | m5 | 3 |
| E15 bis — Devis non accepté | mobile | [46-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=46-2) | US-18, US-19, US-20 ; relances = US-37 *(V2)* | m5 | 3 |
| D06 — Devis (liste et suivi) | PC | [60-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=60-2) | US-33, US-18, US-19, US-20 ; « Relancer le client » = US-37 *(V2)* | m5 | 3 |
| E12 — Aperçu du devis | mobile | [43-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=43-2) | US-29, US-31, US-07, US-44 (mention « Données personnelles » ajoutée au PDF) | m6 | 3 |
| E13 — Envoyer le devis | mobile | [43-129](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=43-129) | US-32, US-44 (encart « Information RGPD incluse » ajouté) | m6 | 3 |
| D05 — Aperçu, envoi et signature | PC | [59-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=59-2) | US-29, US-31, US-32, US-44 (mention PDF et encart RGPD ajoutés) ; signature = US-38 *(V2)*, relances = US-37 *(V2)* | m6 | 3 |
| E14 — Signature du devis | mobile | [43-210](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=43-210) | US-38 *(V2)*, US-37 *(V2)* | à rattacher (aucun module V1) | V2 |
| E14 bis — Signature, relances modifiables | mobile | [47-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=47-2) | US-38 *(V2)*, US-37 *(V2)* | à rattacher (aucun module V1) | V2 |
| E08 — Capture vocale | mobile | [30-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=30-2) | US-08, US-09, US-10 (état « En attente d'envoi ») | m2 | 4 |
| E09 — Saisie de texte | mobile | [30-133](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=30-133) | US-08.1, US-09 | m2 | 4 |
| D03 — Nouveau devis (dictée) | PC | [58-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=58-2) | US-08, US-09, US-10 | m2 | 4 |
| B01 — Pilotes et abonnements *[ajouté]* | PC (back-office) | [88-3](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=88-3) | US-49 (statut ACTIF / SUSPENDU / CLOTURE), US-47 | m7 | 7b, fait (API en 7a) |
| B02 — Nouveau pilote (onboarding) *[ajouté]* | PC (back-office) | [89-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=89-2) | US-47 (création, pré-remplissage entreprise et catalogue) | m7 | 7b, fait (API en 7a) |
| B03 — Journal d’administration *[ajouté]* | PC (back-office) | [89-126](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=89-126) | US-47 (accès journalisé) | m7 | 7b, fait (API en 7a) |
| E06 — Gestion des accès | mobile | [19-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=19-2) | à rattacher | à rattacher | à rattacher |
| E07 — Accueil et tableau de bord | mobile | [23-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=23-2) | aucune US (tableau de bord) ; chiffres du mois, dossiers en cours, planning et « Mon compte » en « Bientôt » | m5 (`GET /devis/compteurs`), m4 (`GET /clients/compteur`) | fait (DEC-053) |
| D02 — Accueil | PC | [57-97](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=57-97) | à rattacher | à rattacher | à rattacher |
| E22 — Planning | mobile | [54-2](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=54-2) | à rattacher | à rattacher | à rattacher |
| D09 — Planning | PC | [61-340](https://www.figma.com/design/yhXvT4BzlttUzGPy5EVoo4/Rudder---design?node-id=61-340) | à rattacher | à rattacher | à rattacher |

**Révision guidée E10 bis.** L'annotation `37-276` annonce l'ordre 1 Client · 2 Chantier · 3 à 5 lignes · 6 Oublis. Les étapes 2 et 3, absentes à l'origine, ont été ajoutées (`81-2`, `81-92`, sous la rangée E10 bis). Le parcours est complet.

**Étapes du plan de tranches.** `docs/03_Architecture_et_Stack.md` ne place pas M7 (back-office) dans les tranches 0 à 4. Tranche 7 décidée par le porteur de projet (DEC-046) : 7a, API du back-office dans son conteneur ; 7b, écrans B01 à B03 (seconde entrée Vite). Éléments de B01 à B03 sans API en 7a (remplissage par SIRET, brouillon, notifications, « Contacter le pilote », clôture, paramètres) : « Bientôt » en 7b.

**Première connexion d'un pilote (sans maquette).** Acceptation des CGU et de la politique de confidentialité (`/conditions`) : gabarit et case de E02 ; textes d'invitation sur E26 (`invitation=1`).

**Back-office B01 à B03 (DEC-047).** Connexion de l'équipe sans maquette : gabarit de B02 (panneau sombre), email, mot de passe, code TOTP. B01 : bloc « Usage (30 j) » ajouté à la fiche, carte « Suspendre l'abonnement » pour un pilote actif, « Renvoyer l'invitation » pour un compte en attente ; la cloche n'affiche pas de pastille rouge (aucune notification en V1). B02 : logo « PNG ou JPG » (la maquette indique « PNG ou SVG », refusé par l'API, DEC-034) ; étape 3 = import d'un fichier de prestations. « Bientôt » : paramètres, notifications, contacter le pilote, clôturer et anonymiser, SIRET vérifié et remplissage automatique, brouillon, catalogue type par métier, recherche du journal.

## Écarts de l'implémentation, étape 2 (M3 et M4)

Éléments hors périmètre affichés en « Bientôt » (DEC-026, registre `frontend/src/bientot.ts`) et écarts assumés (DEC-022, DEC-024, DEC-027) :
- **E16** : import Excel (.xlsx) / CSV actif (US-23, DEC-028) avec « Modèle » et « Rapport d'erreurs » (inactif sans import ou sans ligne refusée) ; import PDF (US-28, V2), catalogue type et regroupement par métier (US-26) en « Bientôt » ; aperçu des prestations avec lien vers E17. L'écran d'import n'a pas de maquette : format attendu, choix du fichier, résultat et lignes refusées.
- **E17 (pagination)** : « Afficher plus » au-delà de 200 prestations (DEC-029), non maquetté.
- **E17** : filtre par métier (US-26) et alias vocaux (US-27) en « Bientôt » ; pas de badge « Dictée » ; prix absent affiché « À renseigner ». Le formulaire de prestation n'a pas de maquette : il reprend les cartes de E10 bis 1a.
- **E18** : pastille « Devis en cours » en « Bientôt », sans statut par client (M5) ; recherche sur le nom seulement.
- **E10 bis 1a** : un seul champ « Nom et prénom » ou « Raison sociale » (DEC-022) ; photos en « Bientôt » (US-35) ; pas de badge « Dictée ».
- **E19** : Appeler, Itinéraire (« Bientôt ») et E-mail sous l'en-tête et non dans le bandeau sombre ; photos et notes (US-35), onglets Devis / Factures / Historique en « Bientôt » ; « Nouveau devis » actif depuis l'étape 3b. Le formulaire de chantier n'a pas de maquette.

## Écarts de l'implémentation, étape 3b (M5, devis)

Éléments en « Bientôt » (registre `frontend/src/bientot.ts`) et écarts assumés (DEC-033) :
- **Devis manuel (E30)** : pas d'audio, de transcription, de confiance IA ni de nom détecté dans E10 et E10 bis ; E10 bis sans compteur « Étape n sur 6 » ; « Oublis possibles » en « Bientôt » (US-21).
- **Devis dicté, E10 bis 1 et 2 (DEC-049)** : nom et adresse cités en titre (« Cité dans la dictée »), « Modifier » et « Créer la fiche « … » » ouvrent E10 bis 1a préremplie, « Créer le chantier à cette adresse » ouvre le formulaire de chantier prérempli ; client reconnu par le serveur déjà choisi ; extrait audio en « Bientôt » (US-13).
- **E30** : sert aussi à ajouter des lignes à un devis existant ; depuis E19, le devis est créé pour le client de la fiche.
- **E10 bis 1 et 2, depuis E10** : un seul écran pour l'objet, le client (recherche, « Créer une fiche client » avec retour au devis, 1b) et le chantier (« Adresse de facturation », chantiers du client, « Autre adresse de chantier »).
- **Révision guidée E10 bis d'un devis dicté (DEC-051)** : `/devis/:id/revision/:etape`, une carte par étape comme dans la maquette (Client, Chantier, une ligne par carte, Oublis possibles, puis E11), barre « Étape n sur N » dont le nombre d'étapes suit le nombre de lignes. Écarts : objet du devis modifiable dans E10 et E11 seulement ; extrait de la dictée de chaque carte en « Bientôt » (US-13) ; suggestions de la dernière étape en « Bientôt » (US-21, V2), « Ignorer / Ajouter n lignes » remplacés par « Retour / Récapitulatif » ; ligne signalée par l'IA : alerte générale (pas encore la phrase entendue) et quantité soulignée en orange. Bandeau « Reprendre la révision guidée » sur E10 (non maquetté).
- **E10, carte « Remarques »** (DEC-050, non maquettée) : remarques de la dictée en note interne, jamais imprimées.
- **E08, antisèche** (DEC-050, non maquettée) : pendant l'enregistrement, quatre repères « Client • Travaux • Quantités • Remarques » avec un exemple chacun, mis en avant à tour de rôle ; disparaissent à l'arrêt.
- **E10 bis 3 à 5** : type, unité et désignation modifiables ; remise par pastilles Aucune / % / € HT ; « Enregistrer ce prix dans mon catalogue » seulement pour une ligne hors catalogue ; total de la ligne affiché une fois enregistré (calcul serveur) ; suppression de la ligne avec confirmation.
- **E11** : remise globale (non maquettée) ; « Avant de valider » liste les blocages de l'API, chacun avec un lien vers sa correction, ou « Tout est prêt » ; acompte en « Bientôt » (US-38).
- **Conditions du devis** (DEC-045, non maquetté) : carte dans E11 (validité, délai d'intervention, paiement, pénalités, déchets ; badge « Profil » pour une valeur reprise du profil) et page `/devis/:id/conditions` ; même carte en lecture seule dans E10 validé.
- **E05** : carte « Mentions légales des devis » ajoutée (médiateur, pénalités de retard, déchets), non maquettée.
- **E10 validé** (non maquetté) : lecture seule, totaux, versions du dossier, « Nouvelle version », menu ⋮ (dupliquer, archiver ; supprimer pour un brouillon) ; « Aperçu et envoi » en « Bientôt » (US-32, M6). Devis envoyé : « Refusé » / « Accepté » enregistrés par l'artisan.
- **E15 / E15 bis** : « Réponse enregistrée le … » au lieu de « a signé » (pas de signature en V1, US-38) ; acompte, planification, copie signée et motif du client en « Bientôt ».
- **D06 en mobile** : liste avec recherche, pastilles (dont « Validés », ajoutée) et « Afficher plus » ; indicateurs en « Bientôt ». Le panneau de suivi PC n'est pas fait (pas de mise en page PC en V1).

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

Comparaison avec le récapitulatif des 26 US V1 Must (`docs/01_User_Stories_V1.md` §4), après ajout des écrans du 2026-12-01.

**Sans écran dédié :**
- **US-45 — Durée de conservation des audios** : traitement automatique (m8). La durée est affichée dans E27 et E29 ; aucun écran dédié n'est nécessaire.

**Couvertes par les écrans ajoutés :**
- US-01 : E23, E24, D13, D14 ;
- US-02 : E25, E26, D15, D16 ;
- US-16 : E30, D20, E28, D18 ;
- US-42 : E27, E28, D17, D18 ;
- US-43 : E29, D19 ;
- US-47 : B02, B03 ;
- US-49 : B01 ;
- US-44 : E12, E13, D05 (écrans existants complétés le 2026-12-01 : mention « Données personnelles » codée en dur dans le PDF, encart dans l'envoi, RG_07).

**Déjà couvertes** : US-04, 05, 06, 08, 09, 10, 13, 14, 15, 23, 24, 25, 29, 30, 31, 32 et 33.

## Tokens

La maquette fait foi (DEC-012). Les tokens qui en sont dérivés (palette par rôle, typographie mobile et PC, rayons) sont dans `docs/05_Identite_Visuelle_Rudder.md`. Le relevé initial des écarts (doc 05 de départ contre maquette) est conservé dans l'historique git de ce fichier, au commit `f102de6`.

**Points ouverts côté maquette** (à traiter dans Figma, non modifiés) :
- **Aucune variable ni aucun style** : toutes les valeurs sont saisies en dur. Les transformer en variables faciliterait la synchronisation avec le code.
- **Avatar « CL » de D10** (`62:79`) : texte blanc sur `#43BFA2`, contraire à la règle de contraste.
- **État survol / pressé du primaire** : non dessiné.
- **Teintes ponctuelles** `#F59E0B`, `#4ADE80`, `#3B5B8C`, `#4C6B8A`, `#8E7CC3` : rôle à confirmer.
