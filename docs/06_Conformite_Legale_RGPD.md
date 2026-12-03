# Conformité Légale, Devis B2B/B2C & RGPD — Spécifications pour le développement

> **Avertissement (`RG_07`)** : Les règles légales (TVA, mentions obligatoires sur devis) ainsi que les projets de CGV, CGU, Politique de confidentialité et DPA sont des versions de travail qui **doivent être validées par un expert-comptable ou un juriste avant la mise en production**.

---

## 1. Conformité légale des devis & génération PDF (`RG_04`, `RG_05`, `RG_07`, `US-04`, `US-05`, `US-07`, `US-29`, `US-30`, `US-44`)

### 1.1 Informations obligatoires de l'entreprise artisanale
Pour autoriser la validation d'un devis (`profil_complet = true`) et générer un PDF conforme (`US-04`, `US-05`, `US-29`, séquences 3 & 8) :
- **Identité & coordonnées** : nom commercial / entreprise, forme juridique, adresse, code postal / ville, **SIRET** (obligatoire pour générer un PDF), immatriculation au registre (`RCS` / `RM`).
- **Assurance décennale (`US-05`)** : assureur, numéro de contrat, zone géographique.
- **Facturation & paiement** : régime de TVA, conditions de paiement par défaut, RIB / IBAN.
- **Logo** : facultatif (formats image courants JPG/PNG, taille limitée).

### 1.2 Mentions légales codées en dur selon le type de client (`US-07`, `RG_07`, séquence 3)
Le type de client (**Particulier / B2C** ou **Professionnel / B2B**) est sélectionné sur le devis. Les mentions propres à chaque cas sont **codées en dur** dans les templates HTML/PDF (jamais générées librement par l'IA) et contrôlées dans `trg_devis_garde` au moment de `valider_devis()` :
- **Client particulier (B2C)** : délai de rétractation, coordonnées du **médiateur de la consommation** (bloquant à la validation dans `trg_devis_garde`).
- **Client professionnel (B2B)** : **pénalités de retard** (bloquant à la validation dans `trg_devis_garde`) et indemnité forfaitaire légale de 40 € pour frais de recouvrement.
- **Lignes & calculs (`US-25`, `RG_03`)** : unité et type de ligne (`main-d'œuvre`, `fourniture`, `forfait`) affichés sur le PDF ; totaux HT, ventilation TVA (cohérente avec `regime_tva`) et TTC calculés exclusivement par le code (`decimal.Decimal`).
- **Figeage (`snapshot_legal` & `RG_05`)** : à la validation, le contexte légal (entreprise, décennale, TVA, client, chantier, mentions B2B/B2C) est figé dans `snapshot_legal`, un numéro chronologique continu sans trou (`D-AAAA-NNN`, `RG_04`) est attribué, l'action est inscrite dans `journal_audit` (`US-14`), et le PDF généré est stocké de manière immuable dans `pdfs/`.
- **Information RGPD du client final (`US-44`)** : une mention d'information sur le traitement de ses données personnelles et un contact pour exercer ses droits figurent sur le PDF ou dans l'email d'envoi (texte exact à valider).

---

## 2. Exigences RGPD de l'application (`US-42` à `US-46`)

### 2.1 Qualification juridique (Responsable de traitement vs Sous-traitant)
- **Responsable de traitement (la SAS)** : création et gestion des comptes utilisateurs (exécution du contrat), abonnements et paiements (exécution du contrat / obligations légales), support et sécurité (intérêt légitime / obligations légales), prospection commerciale, obligations comptables et fiscales (obligation légale).
- **Sous-traitant (article 28 RGPD / DPA)** : pour les données que les artisans importent et traitent dans le logiciel afin de gérer leur propre activité (clients, prospects, devis, factures, chantiers, photos, salariés, enregistrements vocaux). L'artisan demeure **Responsable de traitement**.

### 2.2 Obligations principales RGPD

| Obligation | Exigence applicable au logiciel |
| :--- | :--- |
| **Registre des traitements** | Recenser les traitements de données |
| **Sécurité** | Protéger les informations (authentification, habilitations, RLS, sauvegardes, protection des infrastructures) |
| **Confidentialité** | Limiter les accès et engager la confidentialité des personnes autorisées |
| **Conservation** | Ne pas conserver indéfiniment les données |
| **Droits des personnes** | Permettre accès, rectification, effacement, limitation, opposition et portabilité lorsque applicable |
| **Sous-traitants** | Encadrer juridiquement les prestataires (DPA / liste actualisée) |
| **Incidents** | Prévoir une procédure de gestion des violations de données |
| **Transferts internationaux** | Encadrer tout transfert hors EEE |

### 2.3 Règles produit RGPD à implémenter dans le code

1. **Consentement explicite avant le premier vocal (`US-42`, séquences 1 & 2)** :
   - Acceptation obligatoire des CGU et de la Politique de confidentialité avant le premier enregistrement vocal.
   - Conservation en base dans `consentement_utilisateur` : type (`CGU`, `POLITIQUE_CONFIDENTIALITE`), version acceptée, date, `ip_hash`, `user_agent`.
   - Verrou base de données : trigger `trg_vocal_consentement` bloque toute insertion dans `enregistrement_vocal` sans consentement actif.
   - En cas de refus, le reste de l'application (création manuelle `US-16`) reste utilisable.
2. **Transparence (`US-43`)** :
   - Page dédiée accessible depuis les paramètres : quelles données sont traitées, pourquoi, hébergement dans l'UE (Scaleway `fr-par`), prestataires IA, durées de conservation.
3. **Encadrement IA & Données vocales / photos (Drive + CGV Art. 10 + CGU Art. 5, 6 & 7 + Politique de confidentialité §5)** :
   - Informer clairement les utilisateurs lors d'un enregistrement vocal ; finalité et durée de conservation définies.
   - Une donnée vocale n'est pas automatiquement une donnée biométrique sensible (dépend de son utilisation pour identifier une personne) ; les données sensibles au sens de l'article 9 du RGPD ne doivent pas être transmises.
   - L'utilisateur doit s'assurer que les personnes susceptibles d'être enregistrées sont informées, éviter de capter des conversations de tiers sans autorisation, et ne pas utiliser les photos/enregistrements pour surveiller illicitement des personnes.
   - **Zéro réentraînement IA** : les données des clients ne doivent pas être réutilisées pour entraîner des modèles d'IA pour le compte du Prestataire sans base juridique appropriée, information et encadrement contractuel adaptés (fournisseurs IA ciblés en région UE : Scaleway AI / Mistral AI).
   - **Vérification humaine obligatoire** : les résultats IA constituent une assistance et non une validation professionnelle ou juridique (`RG_01`).
   - Évaluer si une **AIPD** (Analyse d'Impact relative à la Protection des Données) est nécessaire.
4. **Durée de conservation & purge automatique des audios (`US-45`, séquence 6)** :
   - Principe (Politique de confidentialité §7) : durée aussi courte que possible, idéalement suppression après transcription ou traitement lorsque leur conservation n'est pas nécessaire.
   - Mécanisme technique prévu (séquence 6 & architecture) : job cron planifié (`backoffice_user`) qui supprime physiquement le fichier audio sur S3 (`audios/`, rétention cible $\le 7$ jours max dans les schémas) puis efface en base (`fichier_audio_url = NULL`, `transcription_texte = NULL`, renseigne `audio_supprime_le` et `transcription_supprimee_le`) dès que le devis est validé/archivé, ou que la demande est orpheline (`PRET`/`ERREUR`), ou lorsque `date_suppression_prevue <= now()`.
   - En cas de suppression manuelle d'un brouillon (`US-20`), le fichier audio associé et la transcription sont supprimés immédiatement (séquence 5).
5. **Export, clôture de compte & conciliation avec la conservation légale (`US-46`, séquence 6)** :
   - Export préalable des données (`GET /entreprise/export` : clients, chantiers, catalogue, devis, lignes de devis) en archive ZIP / CSV / JSON.
   - Clôture après confirmation explicite (`POST /entreprise/cloturer` → `cloturer_et_anonymiser_compte()`) :
     - Suppression des fichiers audio restants sur S3 et purge des champs audio/transcription.
     - Suppression des devis en `BROUILLON` / `A_VALIDER`.
     - Révocation de tous les `lien_partage_devis` actifs et suppression des `jeton_authentification`.
     - Anonymisation de `utilisateur` (`deleted-<id>@anonymized.local`, `supprime_le = now()` → libère l'unicité email).
     - Clôture de `entreprise` (`statut = 'CLOTURE'`, `cloture_le = now()`, effacement IBAN/contact/logo → libère l'unicité SIRET).
     - Journalisation dans `journal_administration` (`CLOTURE_ANONYMISATION_RGPD`).
     - **Conservation légale de 10 ans** : les devis validés (et leurs PDF figés dans `pdfs/`) ainsi que `journal_audit` sont conservés conformément aux obligations légales.

---

## 3. Mentions légales du site / application & Politique de cookies (Document Drive)

### Mentions légales (obligatoires et facilement accessibles)
- Dénomination sociale
- Forme juridique (`SAS`)
- Adresse du siège social
- Capital social
- Numéro SIREN
- Coordonnées de contact
- Informations relatives à l'hébergement

### Politique de cookies
- Les cookies strictement nécessaires au fonctionnement du service (ex. session/authentification) peuvent bénéficier d'une exemption.
- Tout cookie ou traceur non essentiel soumis au consentement exige un consentement préalable, libre et éclairé (CNIL).

---

## 4. Textes juridiques provisoires à intégrer dans l'application (Extraits du Drive)

> **Statut** : Versions provisoires comportant des balises `[À COMPLÉTER]` à finaliser et faire relire par un professionnel du droit avant mise en ligne.

### 4.1 Conditions Générales d'Utilisation (CGU) — Points clés pour l'UI
- **Art. 1 – Objet** : règles d'accès et d'utilisation du logiciel `[NOM DU LOGICIEL]`, édité par `[DÉNOMINATION SOCIALE]`.
- **Art. 2 – Accès au service** : connexion Internet, équipement compatible, création de compte avec informations exactes.
- **Art. 3 – Gestion des comptes** : responsabilité du Client sur les accès collaborateurs et la confidentialité des identifiants.
- **Art. 4 – Utilisation autorisée** : usage professionnel uniquement ; interdiction de fraude, tentative d'accès aux données d'autres clients, contournement de sécurité, perturbation, malware, extraction massive non autorisée, atteinte à la PI.
- **Art. 5 – Contenus importés** : responsabilité de l'utilisateur sur les documents, photos et vocaux importés ; garantie de base légale et d'information des personnes concernées ; interdiction de surveillance illicite.
- **Art. 6 – Intelligence artificielle** : résultats = assistance uniquement, vérification obligatoire par l'utilisateur (montants, TVA, quantités, délais, mentions contractuelles) qui reste responsable de la validation et de l'envoi.
- **Art. 7 – Données vocales et photos** : information préalable des personnes enregistrées, éviter de capter des tiers sans autorisation, respect des droits des personnes photographiées.
- **Art. 8 – Sécurité** : mesures techniques/organisationnelles du Prestataire ; signalement de toute anomalie à `[EMAIL DE CONTACT]`.
- **Art. 9 – Suspension d'accès** : suspension temporaire possible en cas de risque sécurité/disponibilité/droits de tiers (information préalable sauf urgence grave ou imminente).
- **Art. 10 à 12** : propriété intellectuelle du Prestataire, évolution des CGU avec délai raisonnable, contact `[EMAIL DE CONTACT]`.

### 4.2 Politique de confidentialité — Structure pour l'écran `US-43`
1. **Responsable de traitement** : `[DÉNOMINATION SOCIALE]`, `[FORME JURIDIQUE]`, `[SIÈGE SOCIAL]`, `[EMAIL]`, DPO `[COORDONNÉES SI DÉSIGNÉ]`. Double casquette (Responsable de traitement pour ses propres besoins / Sous-traitant pour le compte des clients professionnels).
2. **Personnes concernées** : dirigeants/représentants, utilisateurs/collaborateurs, clients et prospects des artisans, salariés/intervenants chantiers, fournisseurs/partenaires.
3. **Catégories de données** : compte & identification, données commerciales, données administratives & financières, données chantiers (adresses, travaux, photos), données vocales (audios, transcriptions, instructions). Principe de minimisation.
4. **Finalités & bases légales** : exécution du contrat, obligations légales, intérêt légitime (pour les traitements propres) ; instruction du client responsable de traitement (en tant que sous-traitant).
5. **Fonctionnalités IA** : transparence sur les fournisseurs, données transmises, lieux de traitement et durées de conservation ; interdiction de réentraînement sans base juridique et encadrement.
6. **Hébergement & destinataires** : hébergement dans l'UE auprès de `[NOM DE L'HÉBERGEUR À COMPLÉTER]` (Scaleway `fr-par` dans l'architecture technique) ; catégories de sous-traitants (hébergeur, IA, paiement, emails, sauvegarde/maintenance) ; encadrement des éventuels transferts hors UE.
7. **Durées de conservation** : à figer dans le tableau de conservation avant mise en production (principe de suppression rapide des audios après traitement).
8. **Sécurité** : habilitations, authentification, protection des accès, sauvegardes, sécurité des infrastructures, gestion des incidents, confidentialité.
9. **Droits des personnes** : accès, rectification, effacement, limitation, opposition, portabilité ; contact `[EMAIL RGPD]` (ou directement auprès de l'artisan responsable de traitement pour les données clients finaux, avec assistance du Prestataire) ; réclamation possible auprès de la CNIL (`www.cnil.fr`).
10. **Cookies et traceurs** : exemption cookies nécessaires, consentement pour cookies non essentiels.
11. **Modification** : version applicable à la date en tête du document.
12. **Contact** : `[EMAIL RGPD]`.

### 4.3 Contrat de sous-traitance RGPD (DPA — Article 28) — Résumé des clauses présentes dans le Drive
- **Parties** : Responsable de traitement (client professionnel souscrivant à `[NOM DU LOGICIEL]`) et Sous-traitant (`[DÉNOMINATION SOCIALE]`, `[FORME JURIDIQUE]`, `[ADRESSE]`, `[SIREN]`, `[NOM DU REPRÉSENTANT]`).
- **Art. 1 – Objet** : traitement pour le compte du Responsable de traitement sur instructions documentées.
- **Art. 2 – Description du traitement** : finalités (clients/prospects, devis, factures, chantiers, documents/photos, salariés, transcription vocale, assistance IA) ; durée = durée d'utilisation + période de restitution/suppression.
- **Art. 3 – Catégories de données** : identification, coordonnées, clients/prospects, données commerciales/contractuelles, devis/factures, chantiers, photos/documents, salariés, données vocales et transcriptions. Exclusion des données sensibles art. 9 RGPD.
- **Art. 4 – Catégories de personnes concernées** : clients/prospects, salariés/collaborateurs, dirigeants/représentants, fournisseurs/partenaires, personnes sur photos/enregistrements.
- **Art. 5 – Obligations du Sous-traitant** : 10 engagements conformes à l'art. 28 RGPD (instructions, confidentialité, sécurité, pas d'usage non autorisé, assistance droits des personnes, assistance sécurité/violations, suppression/restitution en fin de contrat, démonstration de conformité, alerte en cas d'instruction illicite).
- **Art. 6 – Sécurité des données** : droits d'accès, authentification, protection infrastructures, sauvegardes régulières, protection accès non autorisés, confidentialité, procédure incidents (à détailler en annexe technique).
- **Art. 7 – Sous-traitants ultérieurs** : autorisation sur liste communiquée (hébergeur, IA, sauvegarde, paiement, maintenance/support), délai de prévenance `[À DÉFINIR]` pour objection motivée, obligations équivalentes répercutées.
- *[Note documentaire : les Articles 8 à 13 du DPA n'apparaissent pas dans les extraits récupérés du document Drive — à reprendre depuis le document complet avant finalisation.]*
- **Art. 14 – Durée** : durée du traitement, sous réserve des obligations de restitution, suppression et conservation.
- **Art. 15 – Contacts** : `[EMAIL DU CLIENT]` / `[EMAIL RGPD DE VOTRE SOCIÉTÉ]`.

---

## 5. Anticipation réglementaire V2 — Facturation électronique (`US-41` & Document Drive §10)

Le logiciel ciblant uniquement les devis en V1 mais prévoyant la facturation en V2, les échéances françaises officielles notées dans le document Drive sont à anticiper :
- **1er septembre 2026** : toutes les entreprises concernées doivent pouvoir **recevoir** des factures électroniques.
- **1er septembre 2027** : les PME, TPE et micro-entreprises doivent également **émettre** leurs factures sous format électronique.
- **Point d'attention technique** : générer un simple PDF de facture ne suffit pas. La V2 devra prévoir les formats structurés acceptés, l'intégration avec une plateforme agréée, la transmission/réception des factures et les obligations d'e-reporting le cas échéant.

---

## 6. Points juridiques et RGPD restant à finaliser avant mise en production

1. Compléter toutes les mentions d'identification de la SAS (`[DÉNOMINATION SOCIALE]`, capital, siège, SIREN, RCS, `[EMAIL DE CONTACT]`, `[EMAIL RGPD]`, directeur de publication, hébergeur `Scaleway`).
2. Faire valider par un **expert-comptable / juriste** les règles de TVA et les mentions légales B2B/B2C codées en dur sur les devis (`RG_07`) ainsi que le texte de la mention RGPD client final (`US-44`).
3. Arrêter officiellement la **durée exacte de conservation des audios/transcriptions** (`US-45`, cible technique actuelle $\le 7$ jours max dans les schémas) et établir le tableau complet des durées de conservation.
4. Confirmer les **prestataires IA (STT/LLM) en UE** et vérifier leurs DPA + engagement contractuel de non-réentraînement (`US-43`).
5. Évaluer la nécessité d'une **AIPD** pour les traitements vocaux et IA, et mettre en place le **registre des traitements** ainsi que la **procédure de gestion des violations de données**.