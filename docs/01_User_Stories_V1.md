# User Stories  V1

> **Source** : Version 2 du 16 novembre 2026.  
> **Cible** : PWA mobile, monolithe modulaire, API-first.  
> Cette version reprend la liste initiale, corrige les incohérences et ajoute les stories manquantes.

---

## 1. Légende & Priorisation

- **V1 Must** : indispensable pour qu’un pilote fasse un devis de bout en bout.
- **V1 Should** : visé en V1 si le temps le permet.
- **V2** : après les pilotes.
- *[Nouveau]* : story ajoutée.
- *[Corrigé]* : story reprise et nettoyée (ancien numéro entre parenthèses).
- **Test pour un Must** : « Sans cette story, un pilote peut-il quand même produire et envoyer un devis ? » Si oui, ce n’est pas un Must.

---

## 2. Statuts de référence

### Enregistrement vocal
`En attente d’envoi (local)` → `Envoyé` → `Transcription` → `Extraction` → `Prêt à valider`, ou `Erreur` (avec bouton « Réessayer »).

### Devis
`Brouillon` → `À valider` → `Validé` → `Envoyé` → `Accepté` ou `Refusé`.  
`Archivé` est possible depuis n’importe quel statut.

- **Transitions automatiques** : `Brouillon` → `À valider` (fin de l’extraction), `Validé` → `Envoyé` (à l’envoi).
- **Transitions manuelles** : `Validé` (action humaine explicite), `Accepté`, `Refusé`, `Archivé`.

---

## 3. Règles de gestion (Inviolables)

- **RG_01** : rien n’est envoyé au client sans validation humaine explicite.
- **RG_02** : l’IA n’invente aucun prix. Un prix absent du catalogue est marqué « À renseigner ».
- **RG_03** : les totaux et la TVA sont calculés par le code, jamais par le LLM.
- **RG_04** *(nouveau)* : numérotation chronologique continue, sans trou ni doublon, par entreprise.
- **RG_05** *(nouveau)* : un devis envoyé n’est plus modifiable. Toute modification crée une nouvelle version.
- **RG_06** *(nouveau)* : isolation stricte des données par entreprise (identifiant d’entreprise sur chaque table).
- **RG_07** *(nouveau)* : les règles légales (TVA, mentions) sont codées en dur et validées par un expert-comptable ou un juriste avant la mise en production.

---

## 4. Récapitulatif officiel des 26 User Stories « V1 Must »

`US-01`, `US-02`, `US-04`, `US-05`, `US-06`, `US-08`, `US-09`, `US-10`, `US-13`, `US-14`, `US-15`, `US-16`, `US-23`, `US-24`, `US-25`, `US-29`, `US-30`, `US-31`, `US-32`, `US-33`, `US-42`, `US-43`, `US-44`, `US-45`, `US-47`, `US-49`.

---

## 5. Détail des User Stories
### Compte, Authentification & Paramétrage entreprise

#### US-01 – Inscription & vérification d'email – V1 Must
- Création de compte (nom, prénom, email, mot de passe, acceptation CGU / Politique RGPD) avec création d'un espace entreprise isolé (`RG_06`) et vérification d'email par jeton à usage unique (24 h).

#### US-02 – Connexion & réinitialisation de mot de passe – V1 Must
- Connexion par email et mot de passe (compte vérifié et non clôturé) et parcours « Mot de passe oublié » par lien sécurisé (1 h) avec réponse neutre anti-énumération.

#### US-03 – Plusieurs utilisateurs par entreprise – V2 *[Nouveau]*
En tant qu’artisan, je veux donner accès à un collaborateur (secrétaire, conjoint) afin qu’il m’aide sur les devis.
- Rôles à définir (propriétaire, collaborateur).
- Hors périmètre V1 : un compte = une entreprise = un utilisateur.

#### US-04 – Paramétrer mon entreprise – V1 Must *[Corrigé]* (ex US-00.1)
En tant qu’artisan, je veux renseigner mon entreprise (coordonnées, SIRET, RIB, logo) afin qu’elles figurent sur mes documents.
- Coordonnées et SIRET obligatoires pour générer un PDF.
- Logo facultatif (formats image courants, taille limitée).

#### US-05 – Assurance décennale et conditions de paiement – V1 Must *[Corrigé]* (ex US-00.2)
En tant qu’artisan, je veux saisir mon attestation d’assurance décennale et mes conditions de paiement afin de respecter mes obligations légales sur mes devis.

#### US-06 – Paramétrage entreprise (Régime de TVA / Profil complet) – V1 Must
- Paramétrage complémentaire de l'entreprise (notamment régime de TVA) conditionnant `profil_complet`.

#### US-07 – Mentions légales selon le type de client – V1 Should *[Nouveau]*
En tant qu’artisan, je veux que mon PDF s’adapte à un client particulier ou professionnel afin d’avoir les bonnes mentions.
- Le type de client est choisi sur le devis.
- Les mentions propres à chaque cas (délai de rétractation, médiation, etc.) sont codées en dur, après validation par un professionnel (`RG_07`).

---

### EPIC C – Capture

#### US-08 – Enregistrer un message vocal – V1 Must *[Corrigé]* (ex US-01)
En tant qu’artisan, je veux enregistrer un message vocal depuis la PWA (téléphone ou PC) afin de créer un devis sans clavier.

#### US-08.1 – Saisie écrite (clavier)
- Saisie texte libre au clavier comme alternative à l'enregistrement vocal (`type_source = 'ECRIT'`).

#### US-09 – Suivi du traitement & reprise sur erreur (« Réessayer ») – V1 Must
- Affichage des étapes de traitement, message d'erreur clair et bouton « Réessayer » en cas d'échec d'envoi, de transcription (STT) ou d'extraction (LLM).

#### US-10 – Stockage hors-ligne & envoi idempotent – V1 Must
- Stockage local hors-ligne (`En attente d'envoi`) avec `idempotency_key` (UUID) et reprise automatique au retour réseau sans création de doublon.

#### US-11 – Notifications de traitement (« Prêt à valider » / « Erreur »)
- Notification à l'artisan lorsque le devis est prêt à valider ou en cas d'erreur de traitement.

#### US-12 – Signaler une erreur de transcription ou d’extraction – V1 Should *[Nouveau]*
En tant qu’artisan, je veux signaler qu’une transcription ou une ligne extraite est fausse afin d’améliorer l’outil.
- Bouton de signalement sur l’écran de validation, commentaire facultatif.
- Le signalement est relié à l’enregistrement concerné et visible par l’équipe.

---

### EPIC D – Validation et cycle de vie du devis

#### US-13 – Relire et corriger les lignes extraites – V1 Must *[Corrigé]* (ex US-04)
En tant qu’artisan, je veux relire et corriger les lignes extraites afin d’éviter toute erreur avant l’envoi.
- L’audio original (ou sa transcription) est visible à côté des champs extraits.
- Les lignes à faible confiance sont mises en évidence.
- Une ligne sans prix catalogue affiche « À renseigner » (`RG_02`) et bloque la validation tant qu’elle n’est pas complétée.
- Je peux ajouter, modifier ou supprimer une ligne.

#### US-14 – Valider explicitement le devis avec journal d’audit – V1 Must *[Corrigé]* (ex US-05)
En tant qu’artisan, je veux valider explicitement mon devis afin que rien ne parte sans mon accord (`RG_01`).
- Journalisation de la validation dans le journal d'audit (`journal_audit`, confirmé en séquence 3).

#### US-15 – Rattachement client & adresse chantier / facturation – V1 Must
- Rattachement ou création rapide du client et de l'adresse de chantier ; client et adresse de facturation non vides exigés à la validation.

#### US-16 – Création manuelle d'un devis – V1 Must
- Création manuelle d'un devis depuis le catalogue / saisie manuelle (utilisable même en cas d'échec vocal ou de refus du consentement vocal `US-42`).

#### US-17 – Complétion des prix « À renseigner » & ajout rapide au catalogue
- Complétion des prix marqués « À renseigner » (`RG_02`) et possibilité d'ajouter la prestation au catalogue en 1 clic.

#### US-18 – Suivi du retour client (Accepté / Refusé)
- Passage manuel d'un devis `Envoyé` à `Accepté` ou `Refusé`.

#### US-19 – Nouvelle version d'un devis envoyé & duplication
- « Nouvelle version » crée un brouillon lié au devis envoyé (`RG_05`).
- « Dupliquer » permet de réutiliser un devis pour un autre client (dans un nouveau dossier indépendant).

#### US-20 – Archiver ou supprimer un devis – V1 Should *[Nouveau]*
En tant qu’artisan, je veux ranger ou supprimer des devis afin de garder une liste lisible.
- Un brouillon peut être supprimé. Un devis envoyé ne peut qu’être archivé (traçabilité).
- Supprimer un enregistrement vocal supprime aussi son fichier audio.

#### US-21 – Suggestions de l’IA sur les oublis – V2 *[Corrigé]* (ex US-06)
En tant qu’artisan, je veux que l’IA me signale les points que j’ai pu oublier sur le devis afin de ne rien omettre.
- Les suggestions sont proposées, jamais ajoutées sans mon clic.
- Aucun prix inventé (`RG_02`).

#### US-22 – Avenant lié au devis principal – V2 (ex US-13)
En tant qu’artisan, je veux générer un avenant si le client demande des ajouts en cours de chantier.
- L’avenant est lié au devis principal.
- Même numérotation et même validation que les devis (`RG_01`, `RG_04`).

---

### Catalogue & Tarification

#### US-23 – Import CSV de la bibliothèque de prix – V1 Must
- Téléchargement d'un modèle CSV, import de prestations avec mise à jour anti-doublon et rapport d'erreurs téléchargeable.

#### US-24 – Gérer mes prestations catalogue – V1 Must
- Création, modification, suppression (désactivation `actif = false`) et recherche d’une prestation.
- Modifier un prix n’altère pas les devis déjà validés.

#### US-25 – Unités et types de ligne – V1 Must *[Nouveau]*
En tant qu’artisan, je veux préciser l’unité et le type de chaque prestation afin d’avoir des devis lisibles.
- Unités : au minimum heure, unité, forfait, mètre, m² (liste à compléter selon les métiers ; séquence 7 mentionne `HEURE, JOUR, UNITE, FORFAIT, LOT, M, ML, M2, M3, KG`).
- Types : main-d’œuvre, fourniture, forfait.
- Unité et type figurent sur le PDF.

#### US-26 – Catalogue de départ par métier – V1 Should *[Nouveau]*
- Chargement d'un catalogue type par métier avec prix à confirmer (`prix_unitaire_ht = NULL`, `prix_a_confirmer = true`, respectant `RG_02`).

#### US-27 – Alias / synonymes vocaux sur les prestations
- Association de synonymes oraux (ex. « prise ») à une prestation pour améliorer le rapprochement catalogue lors de l'extraction IA.

#### US-28 – Import PDF de tarifs – V2
*[Mentionné dans le diagramme d'architecture des modules comme extension V2]*

---

### PDF, Numérotation, Calculs, Envoi, Recherche & Dossiers clients

#### US-29 – Génération du PDF conforme – V1 Must
- Génération et stockage d'un PDF figé conforme à partir du `snapshot_legal`, des lignes et totaux TVA, incluant les mentions `RG_07` et la mention RGPD `US-44`.

#### US-30 – Numérotation chronologique continue – V1 Must
- Attribution d'un numéro chronologique continu sans trou ni doublon (`D-AAAA-NNN`) par entreprise lors de la validation (`RG_04`).

#### US-31 – Calcul déterministe des totaux HT / TVA / TTC – V1 Must
- Calcul par le code (jamais par l'IA) des totaux par ligne, ventilation par taux de TVA, total HT, total TVA et total TTC (`RG_03`).

#### US-32 – Envoi du devis au client & lien de partage public – V1 Must
- Envoi par email (PDF joint + lien public + mention RGPD `US-44`), lien de partage public sécurisé (`/public/devis/{token}`) ou partage PDF, avec consultation en lecture seule par le client final.

#### US-33 – Liste de mes devis – V1 Must *[Nouveau]*
En tant qu’artisan, je veux voir tous mes devis et leur statut afin de suivre mon activité.
- Liste triée par date avec statut, client et montant.
- Filtre par statut, recherche par client ou numéro.
- Accès rapide aux devis « À valider ».

#### US-34 – Dossier client simplifié – V1 Should *[Corrigé]* (ex US-10.1)
En tant qu’artisan, je veux accéder à la fiche d’un client afin de retrouver ses coordonnées et ses devis.
- Coordonnées et historique des devis du client.
- Création et modification d’un client.

#### US-35 – Photos et notes au dossier – V1 Should *[Corrigé]* (ex US-03)
En tant qu’artisan, je veux ajouter des photos et des notes à un client ou à un devis afin d’avoir un dossier complet.
- Exemple : photo du compteur électrique existant.
- Taille limitée, stockage dans l’espace de l’artisan.
- Pas de reconnaissance automatique d’image en V1.

#### US-36 – Dossier client complet – V2 *[Corrigé]* (ex US-10)
En tant qu’artisan, je veux suivre l’avancement complet d’un client afin de tout retrouver au même endroit.

#### US-37 à US-41 – Extensions V2 (Relances, Signature, Facturation)
*[Référencées dans le diagramme d'état, les décisions à trancher et l'architecture des modules]*
- **US-37 (V2)** : Relances automatiques.
- **US-38 à US-39 (V2)** : Signature électronique / Factures d'acompte & finale.
- **US-41 (V2)** : Facturation électronique (calendrier et format à trancher).

---

### EPIC I – RGPD et confiance

#### US-42 – Consentement et CGU – V1 Must *[Corrigé]* (ex US-X)
En tant qu’artisan, je veux accepter clairement les CGU et la politique de confidentialité avant mon premier enregistrement vocal afin de savoir à quoi je consens.
- Acceptation obligatoire avant le premier vocal. La version acceptée et la date sont conservées.
- En cas de refus, le reste de l’appli reste utilisable (création manuelle, `US-16`).

#### US-43 – Comprendre le traitement de mes données – V1 Must *[Corrigé]* (ex US-X)
En tant qu’artisan, je veux savoir comment mes données sont traitées afin d’avoir confiance dans l’application.
- Une page claire : quelles données, pourquoi, hébergement dans l’UE, prestataires IA, durée de conservation.
- Accessible depuis les paramètres.

#### US-44 – Informer les clients finaux – V1 Must *[Corrigé]* (ex US-X)
En tant qu’artisan, je veux que mes clients soient informés du traitement de leurs données afin d’être en règle vis-à-vis d’eux.
- Mention d’information sur le PDF ou dans l’email d’envoi (texte à valider).
- Un contact pour exercer leurs droits.

#### US-45 – Durée de conservation des audios – V1 Must *[Nouveau]*
En tant qu’artisan, je veux que mes enregistrements ne soient pas gardés indéfiniment afin de protéger mes données et celles de mes clients.
- Une durée de conservation est définie (par exemple, suppression de l’audio après validation du devis) et appliquée automatiquement.
- À arrêter en tenant compte des obligations de conservation des devis et factures, qui ne se traitent pas comme un audio.

#### US-46 – Exporter et supprimer mes données – V1 Should *[Nouveau]*
En tant qu’artisan, je veux exporter mes données et supprimer mon compte afin de garder la maîtrise de mes informations.
- Export des clients, devis et catalogue dans un format réutilisable.
- Suppression du compte après confirmation. Les documents soumis à une obligation de conservation suivent la règle définie en `US-45`.

---

### EPIC J – Exploitation et pilote

#### US-47 – Back-office d’onboarding – V1 Must *[Nouveau]*
En tant que membre de l’équipe, je veux créer et configurer un compte pour un artisan pilote afin d’assurer l’installation clé en main.
- Création du compte, pré-remplissage de l’entreprise et du catalogue pour le compte de l’artisan.
- Accès réservé à l’équipe et journalisé.

#### US-48 – Mesurer l’usage des pilotes – V1 Should *[Nouveau]*
En tant qu’équipe, je veux mesurer l’usage afin de savoir si la V1 fonctionne.
- Indicateurs par pilote : temps entre le vocal et l’envoi du devis, nombre de corrections par devis, erreurs de l’IA.
- Données agrégées, sans le contenu des devis.

#### US-49 – Abonnement – V1 Must (manuel), V2 (en ligne) *[Nouveau]*
En tant que membre de l’équipe, je veux gérer l’installation et l’abonnement des pilotes afin de les facturer.
- **V1** : facturation manuelle par l’équipe, statut du compte (actif ou suspendu) géré dans le back-office.
- **V2** : paiement en ligne de l’abonnement.

---

## 6. Décisions à trancher (Issues du document consolidé)

1. **Prestataires de transcription et d’IA** : hébergement et conformité UE (`US-43`).
2. **Durée de conservation des audios** (`US-45`).
3. **Règles de TVA et mentions légales** : validation par un expert-comptable avant la production (`RG_07`).
4. **Catalogue de départ (`US-26`)** : BTP/Peintres /Restaurateur.(tranché)
5. **Facturation électronique** : calendrier et format (`US-41`). (Format francais).(tranché)
6. **Retour de l’étude de marché** : les électriciens veulent une aide à l’estimation des prix, alors que `RG_02` l’interdit. Suggestions IA reportées en V2 (`US-21`).