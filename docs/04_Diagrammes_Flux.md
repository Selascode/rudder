# Diagrammes d'État et de Séquences — Devis vocal BTP (V1)

Ce document regroupe le diagramme d'états combiné (Vocal & Devis) ainsi que les 8 diagrammes de séquences couvrant 100 % des flux métier, sécurité RLS, IA asynchrone, RGPD et back-office de la V1.

---

## 0. Diagramme d'états combiné (Vocal & Devis)

> **Points d'alignement avec le MPD PostgreSQL** :
> - **Duplication vs Nouvelle version (`US-19`)** : `creer_nouvelle_version()` crée un nouveau `BROUILLON` (`numero_version + 1`) dans le **même** `dossier_devis` (`mode_creation = 'DUPLICATION'`). La duplication pour un autre client crée un **nouveau** `dossier_devis` distinct (`numero_base = NULL`) afin de ne pas hériter du numéro de l'ancien dossier.
> - **Statut « Supprimé » vs « Archivé » (`US-20`)** : un devis en statut `BROUILLON` ou `A_VALIDER` fait l'objet d'un `DELETE` physique (`trg_devis_garde`), tandis qu'un devis validé/envoyé ne peut être supprimé et passe par `archive_le` (il conserve son statut `VALIDE..REFUSE` avec `archive_le` renseigné).

```plantuml
@startuml
skinparam state {
  FontColor #FFFFFF
  AttributeFontColor #E0E0E0
  BackgroundColor #1E1E1E
  BorderColor #888888
  
  BackgroundColor<<Auto>> #0D2538
  BorderColor<<Auto>> #4FC3F7
  
  BackgroundColor<<Manuel>> #332409
  BorderColor<<Manuel>> #FFB74D
  
  BackgroundColor<<Erreur>> #3B1010
  BorderColor<<Erreur>> #EF5350
  
  BackgroundColor<<Final>> #0E2F1B
  BorderColor<<Final>> #81C784
  
  BackgroundColor<<Archive>> #2D2D2D
  BorderColor<<Archive>> #B0BEC5
}

skinparam note {
  BackgroundColor #3E2723
  BorderColor #FF8A65
  FontColor #FFFFFF
}

hide empty description
title Diagramme d'états combiné (Vocal & Devis) – Devis vocal BTP

[*] --> Brouillon : Nouveau devis

state "Brouillon (Capture & Traitement)" as Brouillon {
  
  state "Saisie manuelle / Écrite" as SaisieManuelle <<Manuel>>
  SaisieManuelle : Clavier (US-08.1), Catalogue (US-16)\nou Duplication / Version (US-19)

  state "Pipeline Enregistrement Vocal (US-08, US-09, US-10)" as Vocal {
    state "En attente d'envoi (local)" as V_Attente <<Auto>>
    V_Attente : Stockage hors-ligne (US-10)
    
    state "Envoyé (Audio)" as V_Envoye <<Auto>>
    state "Transcription" as V_Trans <<Auto>>
    state "Extraction" as V_Extr <<Auto>>
    
    state "Erreur" as V_Erreur <<Erreur>>
    V_Erreur : Message clair + Bouton « Réessayer » (US-09, US-10)\nNotification erreur (US-11)

    state "Prêt à valider" as V_Pret <<Auto>>
    V_Pret : Notification artisan (US-11)

    [*] --> V_Attente : Enregistrement vocal\n[Consentement CGU accepté (US-42)]
    V_Attente --> V_Envoye : [Auto] Réseau disponible
    V_Attente --> V_Erreur : Échec réseau répété
    
    V_Envoye --> V_Trans : [Auto] Début STT
    V_Trans --> V_Extr : [Auto] Fin STT / Début LLM
    V_Extr --> V_Pret : [Auto] Lignes extraites
    
    V_Envoye --> V_Erreur : Échec envoi
    V_Trans --> V_Erreur : Échec STT
    V_Extr --> V_Erreur : Échec extraction
    
    V_Erreur --> V_Envoye : [Manuel] Bouton « Réessayer » (US-09)
  }
  
  V_Erreur -[dashed]-> SaisieManuelle : [Manuel] Bascule en saisie manuelle\nsi le vocal échoue (US-16)
}

state "À valider" as AValider <<Auto>>
AValider : Relecture et correction des lignes (US-13)
AValider : Signalement erreur IA facultatif (US-12)
AValider : Complétion des prix « À renseigner » (RG_02 / US-17)
AValider : Rattachement client & adresse chantier (US-15)

state "Validé" as Valide <<Manuel>>
Valide : Attribution n° chronologique continu (RG_04 / US-30)
Valide : Calcul des totaux HT/TVA/TTC par le code (RG_03 / US-31)
Valide : Journalisation dans l'audit (US-14)
Valide : Génération du PDF conforme (US-29)
Valide : Suppression auto de l'audio selon rétention (US-45)

state "Envoyé" as Envoye <<Auto>>
Envoye : Devis figé / non modifiable (RG_05)
Envoye : En attente retour client (US-18)
Envoye : Relances auto en V2 (US-37)

state "Accepté" as Accepte <<Manuel>>
Accepte : Signature électronique / Factures acompte & finale en V2 (US-38 à 39)

state "Refusé" as Refuse <<Manuel>>

state "Archivé" as Archive <<Archive>>
Archive : Conservé pour traçabilité légale (US-20)

state "Supprimé" as Supprime <<Final>>
Supprime : Fichier audio supprimé (US-20)

' --- Transitions de sortie du Brouillon ---
V_Pret --> AValider : [Auto] Fin de l'extraction
SaisieManuelle --> AValider : [Auto] Saisie terminée
Brouillon --> Supprime : [Manuel] Suppression brouillon (US-20)
Supprime --> [*]

' --- Cycle de validation et d'envoi ---
AValider --> Valide : [Manuel] Validation humaine explicite (RG_01)\n[Client identifié + 0 prix « À renseigner »]

Valide --> Envoye : [Auto] Envoi email, lien ODF\nou partage PDF (US-32)

Envoye --> Accepte : [Manuel] Retour client positif (US-18)
Envoye --> Refuse : [Manuel] Retour client négatif (US-18)

' --- Règle de non-modification (RG_05) ---
Envoye -[dashed]-> SaisieManuelle : [Manuel] Modifier devis envoyé (US-19)\nCréation d'une nouvelle version liée (RG_05)

' --- Archivage (possible depuis n'importe quel statut) ---
Brouillon --> Archive : [Manuel] Archiver
AValider --> Archive : [Manuel] Archiver
Valide --> Archive : [Manuel] Archiver
Envoye --> Archive : [Manuel] Archiver (US-20)
Accepte --> Archive : [Manuel] Archiver
Refuse --> Archive : [Manuel] Archiver

Archive --> [*]

note right of Valide
  **RG_01 :** Aucun envoi sans
  validation humaine explicite.
  **RG_02 :** Validation bloquée tant
  qu'un prix est « À renseigner ».
end note

note right of Envoye
  **RG_05 & US-20 :** Un devis envoyé
  ne peut plus être ni modifié ni supprimé
  (uniquement archivé ou versionné).
end note

@enduml
```

---

## 1. Authentification, gestion des jetons & consentement RGPD (US-01, US-02, US-42)

```plantuml
@startuml
title 1. Authentification, gestion des jetons & consentement RGPD (US-01, US-02, US-42)
autonumber
skinparam shadowing false
skinparam sequenceMessageAlign center

actor "Artisan" as U
participant "PWA" as PWA
participant "API Métier" as API
database "PostgreSQL\n(rôle auth_user)" as DB_AUTH
database "PostgreSQL\n(rôle app_user + RLS)" as DB_APP
participant "Service Email" as MAIL

== Inscription & vérification email (US-01) ==
U -> PWA : Saisit nom, prénom, email, MDP\n+ coche CGU / Politique RGPD
PWA -> API : POST /auth/register
API -> API : Hash du mot de passe (Argon2/bcrypt)\nGénère token aléatoire + token_hash (SHA-256)
API -> DB_AUTH : SELECT * FROM creer_compte(email, password_hash, nom, prenom)
activate DB_AUTH
note right of DB_AUTH
  SECURITY DEFINER :
  1. INSERT INTO entreprise (espace isolé RG_06)
  2. INSERT INTO utilisateur (role='PROPRIETAIRE', email_verifie=false)
end note
DB_AUTH --> API : (entreprise_id, utilisateur_id)
deactivate DB_AUTH

API -> DB_AUTH : SELECT creer_jeton_auth(utilisateur_id, 'VERIFICATION_EMAIL', token_hash, '24h')
DB_AUTH --> API : jeton_id

API -> DB_APP : BEGIN\nSELECT set_config('app.entreprise_id', ent_id, true)\nSELECT set_config('app.utilisateur_id', usr_id, true)
API -> DB_APP : INSERT INTO consentement_utilisateur\n(CGU, POLITIQUE_CONFIDENTIALITE, version, ip_hash, user_agent)
API -> DB_APP : COMMIT

API -> MAIL : Envoi email de vérification (lien contenant token brut)
API --> PWA : 201 Created (vérifiez votre boîte mail)

U -> PWA : Clique sur le lien de vérification
PWA -> API : POST /auth/verify-email (token brut)
API -> API : Calcule token_hash = SHA-256(token)
API -> DB_AUTH : SELECT consommer_jeton_auth(token_hash, 'VERIFICATION_EMAIL')
alt Jeton valide et non expiré
  DB_AUTH --> API : utilisateur_id (consomme_le=now(), email_verifie=true)
  API --> PWA : 200 OK (compte activé)
else Jeton invalide, expiré ou déjà consommé
  DB_AUTH --> API : ERREUR check_violation
  API --> PWA : 400 Bad Request (lien expiré ou invalide)
end

== Connexion (US-02) ==
U -> PWA : Saisit email + mot de passe
PWA -> API : POST /auth/login
API -> DB_AUTH : SELECT * FROM utilisateur_par_email(email)
DB_AUTH --> API : (id, entreprise_id, password_hash,\nemail_verifie, role, statut_abonnement)
alt Mot de passe valide ET email_verifie = true ET statut_abonnement <> 'CLOTURE'
  API -> API : Génère session longue / JWT\n(entreprise_id, utilisateur_id, role)
  API --> PWA : 200 OK (cookies HttpOnly / tokens)
else Identifiants invalides ou compte non vérifié / clôturé
  API --> PWA : 401 Unauthorized / 403 Forbidden
end

== Mot de passe oublié (US-02) ==
U -> PWA : Demande réinitialisation MDP (email)
PWA -> API : POST /auth/forgot-password
API -> DB_AUTH : SELECT * FROM utilisateur_par_email(email)
opt Utilisateur existant
  API -> API : Génère token + token_hash (SHA-256)
  API -> DB_AUTH : SELECT creer_jeton_auth(user_id, 'REINITIALISATION_MDP', token_hash, '1h')
  API -> MAIL : Envoi lien de réinitialisation
end
API --> PWA : 200 OK (réponse neutre anti-énumération)

U -> PWA : Saisit nouveau MDP via le lien
PWA -> API : POST /auth/reset-password (token, nouveau_mdp)
API -> API : Calcule token_hash + nouveau_password_hash
API -> DB_AUTH : SELECT consommer_jeton_auth(token_hash, 'REINITIALISATION_MDP', nouveau_password_hash)
DB_AUTH --> API : utilisateur_id
API --> PWA : 200 OK (mot de passe mis à jour)
@enduml
```

---

## 2. Capture hors-ligne, envoi idempotent & pipeline IA asynchrone (US-08 à US-11, RG_02, RG_03)

```plantuml
@startuml
title 2. Capture hors-ligne, envoi idempotent & pipeline IA asynchrone (US-08 à US-11, RG_02, RG_03)
autonumber
skinparam shadowing false
skinparam sequenceMessageAlign center

actor "Artisan" as U
participant "PWA\n(IndexedDB / Service Worker)" as PWA
participant "API Métier" as API
participant "Stockage Objet\n(S3 UE)" as S3
database "PostgreSQL\n(app_user / worker)" as DB
participant "Worker IA\n(Queue)" as W
participant "STT (Whisper)\n& LLM (UE)" as IA
participant "Service Email" as MAIL

== Capture locale & fiabilité hors-ligne (US-08, US-08.1, US-10) ==
U -> PWA : Enregistre vocal (ou saisit texte)
PWA -> PWA : Génère idempotency_key (UUID)\nStocke localement (statut = ATTENTE_ENVOI)
PWA --> U : Affiche « En attente d'envoi »

loop Retour réseau ou clic « Réessayer » (US-10)
  PWA -> API : POST /demandes (idempotency_key, type_source,\naudio ou texte, duree_secondes)
  opt type_source = 'VOCAL'
    API -> S3 : PUT audio (clé isolée par entreprise_id)
    S3 --> API : fichier_audio_url
  end
  API -> DB : BEGIN\nSELECT set_config('app.entreprise_id', ent_id, true)\nSELECT set_config('app.utilisateur_id', usr_id, true)
  API -> DB : INSERT INTO demande_source\n(entreprise_id, utilisateur_id, type_source, idempotency_key, statut='ENVOYE')\nON CONFLICT (entreprise_id, idempotency_key) DO NOTHING
  alt Déjà existant (anti-doublon uq_demande_idempotence)
    DB --> API : Demande déjà créée (id existant)
    API -> DB : COMMIT
    API --> PWA : 200 OK (idempotent, aucun doublon créé)
  else Nouvelle demande
    alt type_source = 'VOCAL'
      API -> DB : INSERT INTO enregistrement_vocal\n(id, entreprise_id, fichier_audio_url, duree_secondes)
      note right of DB
        Trigger trg_vocal_consentement :
        vérifie consentement actif CGU +
        POLITIQUE_CONFIDENTIALITE (US-42)
      end note
    else type_source = 'ECRIT'
      API -> DB : INSERT INTO saisie_ecrite (id, entreprise_id, texte_saisi)
    end
    API -> DB : COMMIT
    API --> PWA : 202 Accepted (demande_id, statut='ENVOYE')
  end
  PWA -> PWA : Supprime brouillon audio local
end

== Traitement asynchrone (US-09, US-11, RG_02, RG_03) ==
W -> DB : Poll file (ix_demande_queue : statut='ENVOYE')
opt type_source = 'VOCAL'
  W -> DB : UPDATE demande_source SET statut='TRANSCRIPTION'
  W -> S3 : GET fichier_audio_url
  S3 --> W : Flux audio
  W -> IA : Appel STT (Whisper)
  IA --> W : transcription_texte
  W -> DB : UPDATE enregistrement_vocal SET transcription_texte=...
end
W -> DB : UPDATE demande_source SET statut='EXTRACTION'
W -> DB : SELECT prestation_catalogue + alias_prestation\n+ client + entreprise.taux_tva_defaut / regime_tva
W -> IA : Appel LLM (texte/transcription + contexte catalogue/alias)

alt Succès extraction IA
  IA --> W : JSON structuré (client détecté, lignes,\nquantités, unités, faible_confiance_ia)
  W -> W : Code déterministe (RG_02 / RG_03) :\n- Rapprochement catalogue/alias\n- Si prix absent : prix_a_renseigner=true, PU=NULL\n- Calcul total_ligne_ht, devis_total_tva,\ntotal_ht, total_tva, total_ttc
  W -> DB : BEGIN (contexte tenant)
  W -> DB : INSERT INTO dossier_devis (numero_base=NULL)
  W -> DB : INSERT INTO devis (statut='BROUILLON',\nmode_creation=VOCAL|ECRIT, demande_source_id, totaux...)
  W -> DB : INSERT INTO ligne_devis (...)
  W -> DB : INSERT INTO devis_total_tva (...)
  W -> DB : UPDATE devis SET statut='A_VALIDER'
  W -> DB : UPDATE demande_source SET statut='PRET'
  W -> DB : COMMIT
  W -> MAIL : Notification « Devis prêt à valider » (US-11)
  W --> PWA : Mise à jour temps réel / polling (statut = PRET)
else Échec STT ou Extraction
  IA --> W : Erreur / Timeout
  W -> DB : UPDATE demande_source\nSET statut='ERREUR', nb_tentatives=nb_tentatives+1,\nerreur_message=...
  W -> MAIL : Notification d'erreur (US-11)
  W --> PWA : Affiche erreur + bouton « Réessayer »\nou bascule saisie manuelle (US-09, US-16)
end
@enduml
```

---

## 3. Relecture, correction, validation atomique & génération PDF (US-12 à US-17, US-29 à US-31)

```plantuml
@startuml
title 3. Relecture, correction, validation atomique & génération PDF (US-12 à US-17, US-29 à US-31)
autonumber
skinparam shadowing false
skinparam sequenceMessageAlign center

actor "Artisan" as U
participant "PWA" as PWA
participant "API Métier\n(Moteur calcul + PDF)" as API
database "PostgreSQL\n(rôle app_user + RLS)" as DB
participant "Stockage Objet\n(S3 UE)" as S3

== Chargement & relecture (US-13) ==
U -> PWA : Ouvre le devis (statut = A_VALIDER)
PWA -> API : GET /devis/{id}
API -> DB : set_config(ent_id, usr_id, true)\nSELECT devis, ligne_devis, devis_total_tva,\nenregistrement_vocal (audio/transcription)
DB --> API : Données complètes
API --> PWA : Affiche audio/transcription + lignes\n(surligne faible_confiance_ia & « À renseigner »)

opt Signalement d'une erreur IA (US-12)
  U -> PWA : Clique « Signaler erreur IA » + commentaire
  PWA -> API : POST /signalements-ia
  API -> DB : INSERT INTO signalement_ia (demande_source_id, commentaire)
end

== Corrections, rattachement client & recalcul déterministe (US-13, US-15, US-17, US-31) ==
loop Modifications avant validation
  U -> PWA : Rattache/crée client & chantier,\ncorrige quantités / remises / TVA / prix « À renseigner »
  opt Ajouter prestation au catalogue en 1 clic (US-17)
    PWA -> API : POST /catalogue
    API -> DB : INSERT INTO prestation_catalogue
  end
  PWA -> API : PUT /devis/{id}
  API -> API : Recalcul déterministe (RG_03) :\ntotal_ligne_ht, devis_total_tva,\ntotal_ht, total_tva, total_ttc
  API -> DB : BEGIN + set_config(..., true)
  API -> DB : UPDATE devis + UPSERT/DELETE ligne_devis\n+ REPLACE devis_total_tva
  note right of DB
    Triggers trg_ligne_fige & trg_total_tva_fige :
    verrou FOR SHARE sur devis (anti race condition)
    et blocage si statut NOT IN (BROUILLON, A_VALIDER)
  end note
  API -> DB : COMMIT
  API --> PWA : 200 OK (totaux recalculés)
end

== Validation humaine explicite (RG_01, RG_04, RG_07, US-14, US-30) ==
U -> PWA : Clique « Valider le devis » (parcours point par point)
PWA -> API : POST /devis/{id}/valider
API -> DB : BEGIN\nSELECT set_config('app.entreprise_id', ent_id, true)\nSELECT set_config('app.utilisateur_id', usr_id, true)
API -> DB : SELECT * FROM valider_devis(p_devis_id)
activate DB
note right of DB
  Fonction SECURITY DEFINER valider_devis() :
  1. Verrou FOR UPDATE sur devis & dossier_devis
  2. Si numero_base IS NULL : incrémente compteur_numerotation
     sans trou (D-AAAA-NNN) et met à jour dossier_devis
  3. Construit et fige snapshot_legal (entreprise, décennale,
     TVA, client, chantier, mentions B2B/B2C)
  4. UPDATE devis SET statut='VALIDE', snapshot_legal=...
  5. Trigger trg_devis_garde contrôle :
     - abonnement ACTIF & profil_complet = true
     - client + adresse_facturation non vides
     - B2C : médiateur conso / B2B : pénalités retard
     - >= 1 ligne & 0 prix_a_renseigner (RG_02)
     - cohérence devis_total_tva vs regime_tva (RG_03)
  6. Trigger trg_devis_audit :
     INSERT INTO journal_audit (action='VALIDATION')
end note

alt Tous les contrôles métier et légaux passent
  DB --> API : Enregistrement devis validé (numéro + snapshot_legal)
  deactivate DB
  API -> DB : COMMIT

  == Génération du PDF conforme (US-29) ==
  API -> API : Génère PDF depuis snapshot_legal,\nligne_devis et devis_total_tva (mentions RG_07 + RGPD US-44)
  API -> S3 : PUT PDF immuable (entreprise_id/devis_id.pdf)
  S3 --> API : pdf_url
  API -> DB : BEGIN + set_config(..., true)\nUPDATE devis SET pdf_url = $url WHERE id = $id\nCOMMIT
  API --> PWA : 200 OK (devis VALIDE + aperçu PDF)
else Échec d'un garde-fou (profil incomplet, prix manquant, mention B2B/B2C...)
  DB --> API : ERREUR check_violation (message précis)
  API -> DB : ROLLBACK
  API --> PWA : 422 Unprocessable Entity (détail des champs bloquants)
end
@enduml
```

---

## 4. Envoi du devis au client & consultation du lien partagé (US-32, RG_01)

```plantuml
@startuml
title 4. Envoi du devis au client & consultation du lien partagé (US-32, RG_01)
autonumber
skinparam shadowing false
skinparam sequenceMessageAlign center

actor "Artisan" as U
participant "PWA" as PWA
participant "API Métier" as API
database "PostgreSQL\n(app_user + RLS)" as DB_APP
database "PostgreSQL\n(auth_user)" as DB_AUTH
participant "Stockage Objet\n(S3 UE)" as S3
participant "Service Email" as MAIL
actor "Client final" as C

== Envoi par l'artisan (US-32) ==
U -> PWA : Choisit canal (EMAIL / LIEN_PARTAGE / PARTAGE PDF),\nédite le message et confirme l'envoi
PWA -> API : POST /devis/{id}/envoyer (canal, destinataire, message)
API -> API : Génère token public aléatoire\n+ token_hash = SHA-256(token)
API -> DB_APP : BEGIN + set_config(ent_id, usr_id, true)
API -> DB_APP : INSERT INTO lien_partage_devis\n(devis_id, cree_par_utilisateur_id, token_hash, expire_le)
note right of DB_APP
  Trigger trg_lien_partage_garde :
  exige statut IN (VALIDE..REFUSE)
  ET pdf_url non vide (RG_01)
end note
API -> DB_APP : INSERT INTO envoi_devis\n(devis_id, utilisateur_id, canal, destinataire, statut_envoi='ENVOYE')
API -> DB_APP : COMMIT

opt canal = 'EMAIL'
  API -> S3 : GET pdf_url
  S3 --> API : Fichier PDF
  API -> C : Envoi email via Service Email (PDF en pièce jointe + lien public + mention RGPD US-44)
  alt Succès envoi SMTP/API Mail
    MAIL --> API : 200 OK
  else Échec d'envoi
    MAIL --> API : Erreur prestataire
    API -> DB_APP : BEGIN + set_config(..., true)\nUPDATE envoi_devis SET statut_envoi='ECHEC', erreur_detail=...\nCOMMIT
    API --> PWA : 502 Bad Gateway (envoi en échec tracé)
  end
end

opt Envoi réussi ET devis.statut = 'VALIDE'
  API -> DB_APP : BEGIN + set_config(..., true)
  API -> DB_APP : UPDATE devis SET statut='ENVOYE' WHERE id=$id
  note right of DB_APP
    1. trg_devis_garde : fixe envoye_le=now(),
       fige pdf_url et envoye_le définitivement
    2. trg_devis_audit : INSERT journal_audit (action='ENVOI')
  end note
  API -> DB_APP : COMMIT
end
API --> PWA : 200 OK (statut='ENVOYE', lien partageable)

== Consultation du lien public par le client (US-32) ==
C -> API : GET /public/devis/{token_brut}
API -> API : Calcule token_hash = SHA-256(token_brut)
API -> DB_AUTH : SELECT * FROM consulter_lien_partage(token_hash)
activate DB_AUTH
note right of DB_AUTH
  SECURITY DEFINER (rôle auth_user) :
  - Vérifie revoque_le IS NULL AND expire_le > now() (FOR UPDATE)
  - Incrémente nb_consultations & derniere_consultation_le
  - Retourne (devis_id, pdf_url, numero_devis, expire_le)
end note

alt Lien valide et actif
  DB_AUTH --> API : (devis_id, pdf_url, numero_devis, expire_le)
  deactivate DB_AUTH
  API -> S3 : GET pdf_url (ou URL présignée courte durée)
  S3 --> API : Flux PDF
  API --> C : 200 OK (Affichage / téléchargement PDF)
else Lien inconnu, expiré ou révoqué
  DB_AUTH --> API : 0 ligne
  API --> C : 404 Not Found / 410 Gone
end
@enduml
```

---

## 5. Versionnement, duplication, suivi statut, archivage & suppression (US-18, US-19, US-20, RG_05)

```plantuml
@startuml
title 5. Versionnement, duplication, suivi statut, archivage & suppression (US-18, US-19, US-20, RG_05)
autonumber
skinparam shadowing false
skinparam sequenceMessageAlign center

actor "Artisan" as U
participant "PWA" as PWA
participant "API Métier" as API
database "PostgreSQL\n(rôle app_user + RLS)" as DB
participant "Stockage Objet\n(S3 UE)" as S3

== Cas A : Nouvelle version d'un devis figé (RG_05, US-19) ==
U -> PWA : Clique « Modifier / Nouvelle version » sur un devis VALIDE/ENVOYE/REFUSE
PWA -> API : POST /devis/{id}/nouvelle-version
API -> DB : BEGIN + set_config(ent_id, usr_id, true)
API -> DB : SELECT * FROM creer_nouvelle_version(p_devis_id)
activate DB
note right of DB
  1. Vérifie statut IN ('VALIDE','ENVOYE','REFUSE')
  2. Verrou FOR UPDATE sur dossier_devis
  3. Crée devis dans le MÊME dossier_id :
     numero_version = max + 1, statut='BROUILLON',
     mode_creation='DUPLICATION'
     (bloqué par uq_devis_version_en_cours si un brouillon existe déjà)
  4. Recopie ligne_devis et devis_total_tva
end note
DB --> API : Nouveau devis BROUILLON (V2, V3...)
deactivate DB
API -> DB : COMMIT
API --> PWA : 201 Created (ouvre l'éditeur sur la nouvelle version)

== Cas B : Duplication pour un autre client (US-19) ==
U -> PWA : Clique « Dupliquer pour un autre client »
PWA -> API : POST /devis/{id}/dupliquer
API -> DB : BEGIN + set_config(ent_id, usr_id, true)
API -> DB : INSERT INTO dossier_devis (numero_base=NULL)
API -> DB : INSERT INTO devis (nouveau dossier_id, numero_version=1,\nclient_id=NULL, chantier_id=NULL, statut='BROUILLON',\nmode_creation='DUPLICATION', ...)
API -> DB : INSERT INTO ligne_devis (...) + devis_total_tva (...)
API -> DB : COMMIT
API --> PWA : 201 Created (nouveau dossier indépendant)

== Cas C : Suivi du retour client (US-18) ==
U -> PWA : Passe le devis ENVOYE à ACCEPTE ou REFUSE
PWA -> API : PATCH /devis/{id}/statut (ACCEPTE | REFUSE)
API -> DB : BEGIN + set_config(ent_id, usr_id, true)
API -> DB : UPDATE devis SET statut = $nouveau_statut WHERE id = $id
note right of DB
  1. trg_devis_garde : vérifie transition ENVOYE -> ACCEPTE|REFUSE
     et renseigne reponse_client_le=now()
  2. trg_devis_audit : INSERT journal_audit (action='CHANGEMENT_STATUT')
end note
API -> DB : COMMIT
API --> PWA : 200 OK

== Cas D : Archivage d'un devis (US-20) ==
U -> PWA : Clique « Archiver »
PWA -> API : POST /devis/{id}/archiver
API -> DB : BEGIN + set_config(ent_id, usr_id, true)
API -> DB : UPDATE devis SET archive_le = now() WHERE id = $id
note right of DB
  - Devis conservé pour traçabilité légale
  - trg_devis_audit : INSERT journal_audit (action='ARCHIVAGE')
    si statut IN (VALIDE..REFUSE)
  - Toute modification ultérieure bloquée par trg_devis_garde
end note
API -> DB : COMMIT
API --> PWA : 200 OK

== Cas E : Suppression d'un brouillon non validé (US-20) ==
U -> PWA : Clique « Supprimer » sur un devis BROUILLON / A_VALIDER
PWA -> API : DELETE /devis/{id}
API -> DB : BEGIN + set_config(ent_id, usr_id, true)
API -> DB : SELECT fichier_audio_url FROM enregistrement_vocal\nJOIN devis ON devis.demande_source_id = enregistrement_vocal.id\nWHERE devis.id = $id
API -> DB : DELETE FROM devis WHERE id = $id
alt Devis en statut BROUILLON ou A_VALIDER
  note right of DB
    1. trg_devis_garde autorise DELETE
    2. ON DELETE CASCADE supprime ligne_devis, devis_total_tva, piece_jointe_note
    3. trg_devis_nettoyer_dossier supprime dossier_devis s'il est orphelin et sans numero_base
  end note
  API -> DB : COMMIT
  opt Audio associé existant
    API -> S3 : DELETE fichier_audio_url
    API -> DB : UPDATE enregistrement_vocal\nSET fichier_audio_url=NULL, transcription_texte=NULL,\naudio_supprime_le=now(), transcription_supprimee_le=now()
  end
  API --> PWA : 204 No Content
else Devis déjà VALIDE / ENVOYE / ACCEPTE / REFUSE
  DB --> API : ERREUR check_violation (archivage obligatoire)
  API -> DB : ROLLBACK
  API --> PWA : 409 Conflict (impossible de supprimer un devis validé)
end
@enduml
```

---

## 6. Purge RGPD des audios & export / clôture de compte (US-45, US-46)

```plantuml
@startuml
title 6. Purge RGPD des audios & export / clôture de compte (US-45, US-46)
autonumber
skinparam shadowing false
skinparam sequenceMessageAlign center

actor "Artisan" as U
participant "PWA" as PWA
participant "API Métier" as API
participant "Job Cron / Back-office\n(rôle backoffice_user)" as JOB
participant "Stockage Objet\n(S3 UE)" as S3
database "PostgreSQL\n(rôle backoffice_user)" as DB

== Flux 1 : Job périodique de purge des audios & transcriptions (US-45) ==
loop Exécution planifiée (ex. toutes les heures)
  JOB -> DB : SELECT v.id, v.fichier_audio_url\nFROM enregistrement_vocal v\nJOIN demande_source ds ... LEFT JOIN devis d ...\nWHERE non purgé ET (devis validé/archivé OR orphelin PRET/ERREUR\nOR date_suppression_prevue <= now()) LIMIT 100
  DB --> JOB : Lot de vocaux à purger (max 100)

  loop Pour chaque enregistrement du lot
    opt fichier_audio_url IS NOT NULL
      JOB -> S3 : DELETE fichier_audio_url
      S3 --> JOB : 204 No Content (ou 404 déjà supprimé)
    end
    JOB -> DB : UPDATE enregistrement_vocal\nSET fichier_audio_url = NULL, transcription_texte = NULL,\naudio_supprime_le = COALESCE(audio_supprime_le, now()),\ntranscription_supprimee_le = COALESCE(transcription_supprimee_le, now())\nWHERE id = $id
  end
end

== Flux 2 : Export des données & suppression / anonymisation du compte (US-46) ==
opt Export préalable des données
  U -> PWA : Clique « Exporter mes données »
  PWA -> API : GET /entreprise/export
  API -> DB : (app_user + RLS) SELECT client, chantier,\nprestation_catalogue, devis, ligne_devis
  API --> PWA : Archive ZIP / CSV / JSON téléchargeable
end

U -> PWA : Clique « Supprimer mon compte » + confirmation explicite
PWA -> API : POST /entreprise/cloturer
API -> JOB : Déclenche procédure de clôture (entreprise_id, acteur_id)

JOB -> DB : SELECT fichier_audio_url FROM enregistrement_vocal\nWHERE entreprise_id = $ent_id AND fichier_audio_url IS NOT NULL
DB --> JOB : Liste des clés S3 audio restantes
loop Pour chaque audio restant
  JOB -> S3 : DELETE fichier_audio_url
end

JOB -> DB : BEGIN
JOB -> DB : SELECT cloturer_et_anonymiser_compte(p_entreprise_id, p_acteur_id)
activate DB
note right of DB
  Fonction SECURITY DEFINER (backoffice_user) :
  1. Purge champs audio/transcription enregistrement_vocal
  2. DELETE devis en BROUILLON / A_VALIDER
  3. Révoque tous les lien_partage_devis actifs
  4. DELETE jeton_authentification
  5. Anonymise utilisateur (deleted-<id>@anonymized.local,
     supprime_le=now() -> libère l'unicité email)
  6. Clôture entreprise (statut='CLOTURE', cloture_le=now(),
     efface IBAN/contact/logo -> libère l'unicité SIRET)
  7. INSERT journal_administration (CLOTURE_ANONYMISATION_RGPD)
  * Conserve devis validés & journal_audit (obligation légale 10 ans)
end note
DB --> JOB : void
deactivate DB
JOB -> DB : COMMIT

JOB --> API : Clôture confirmée
API -> API : Révoque les sessions actives
API --> PWA : 200 OK (compte clôturé et anonymisé)
PWA --> U : Déconnexion et confirmation
@enduml
```

---

## 7. Import CSV du catalogue, catalogue type & gestion des alias (US-23 à US-27, RG_02)

```plantuml
@startuml
title 7. Import CSV du catalogue, catalogue type & gestion des alias (US-23 à US-27, RG_02)
autonumber
skinparam shadowing false
skinparam sequenceMessageAlign center

actor "Artisan" as U
participant "PWA" as PWA
participant "API Métier" as API
database "PostgreSQL\n(rôle app_user + RLS)" as DB

== Flux A : Import CSV de la bibliothèque de prix (US-23, US-25) ==
opt Téléchargement du modèle CSV
  U -> PWA : Clique « Télécharger le modèle »
  PWA -> API : GET /catalogue/modele-csv
  API --> PWA : Fichier CSV modèle (designation, type_ligne, unite, prix_unitaire_ht)
end

U -> PWA : Sélectionne son fichier CSV et lance l'import
PWA -> API : POST /catalogue/import-csv (multipart/form-data)
API -> API : Parse le CSV (UTF-8 / séparateur) et contrôle chaque ligne :\n- designation non vide\n- type_ligne IN (MAIN_OEUVRE, FOURNITURE, FORFAIT)\n- unite IN (HEURE, JOUR, UNITE, FORFAIT, LOT, M, ML, M2, M3, KG)\n- prix_unitaire_ht >= 0 (ou prix_a_confirmer = true)

API -> DB : BEGIN\nSELECT set_config('app.entreprise_id', ent_id, true)\nSELECT set_config('app.utilisateur_id', usr_id, true)
loop Pour chaque ligne valide du CSV
  API -> DB : INSERT INTO prestation_catalogue\n(entreprise_id, designation, type_ligne, unite,\nprix_unitaire_ht, prix_a_confirmer, actif)\nVALUES (..., true)\nON CONFLICT (entreprise_id, lower(btrim(designation))) WHERE actif\nDO UPDATE SET type_ligne=EXCLUDED.type_ligne,\nunite=EXCLUDED.unite, prix_unitaire_ht=EXCLUDED.prix_unitaire_ht,\nprix_a_confirmer=EXCLUDED.prix_a_confirmer
  note right of DB
    Index partiel uq_cat_designation_actif :
    empêche les doublons actifs lors d'un ré-import
    et met à jour le tarif sans altérer les devis validés (US-24)
  end note
  DB --> API : OK (insérée ou mise à jour)
end
API -> DB : COMMIT
API --> PWA : 200 OK\n{ nb_importees, nb_mises_a_jour,\nerreurs: [{ numero_ligne, motif_rejet }] }
PWA --> U : Affiche le compteur d'import + rapport d'erreurs téléchargeable

== Flux B : Chargement d'un catalogue type par métier (US-26, RG_02) ==
U -> PWA : Choisit un métier (ex. Électricien) et confirme
PWA -> API : POST /catalogue/modele-metier (metier)
API -> DB : BEGIN + set_config(ent_id, usr_id, true)
API -> DB : INSERT INTO prestation_catalogue\n(entreprise_id, designation, type_ligne, unite,\nprix_unitaire_ht=NULL, prix_a_confirmer=true)\nON CONFLICT (entreprise_id, lower(btrim(designation))) WHERE actif DO NOTHING
note right of DB
  Contrainte ck_cat_prix :
  autorise prix_unitaire_ht = NULL uniquement
  si prix_a_confirmer = true (RG_02 : aucun prix inventé)
end note
API -> DB : COMMIT
API --> PWA : 201 Created (prestations ajoutées « à confirmer »)

== Flux C : Ajout d'un alias vocal & désactivation d'une prestation (US-24, US-27) ==
U -> PWA : Associe un synonyme oral (ex. « prise ») à une prestation
PWA -> API : POST /catalogue/{prestation_id}/alias (terme_alias)
API -> DB : BEGIN + set_config(ent_id, usr_id, true)
API -> DB : INSERT INTO alias_prestation (entreprise_id, prestation_id, terme_alias)
alt Alias disponible pour cette entreprise
  DB --> API : 201 (alias_id)
  API -> DB : COMMIT
  API --> PWA : 201 Created
else Alias déjà utilisé (violation uq_alias_terme)
  DB --> API : ERREUR unique_violation
  API -> DB : ROLLBACK
  API --> PWA : 409 Conflict (cet alias pointe déjà vers une autre prestation)
end

U -> PWA : Supprime une prestation du catalogue
PWA -> API : DELETE /catalogue/{prestation_id}
API -> DB : BEGIN + set_config(ent_id, usr_id, true)
API -> DB : UPDATE prestation_catalogue SET actif = false WHERE id = $prestation_id
note right of DB
  DELETE physique révoqué pour app_user :
  - préserve l'intégrité des devis existants (US-24)
  - libère uq_cat_designation_actif en cas de recréation future
end note
API -> DB : COMMIT
API --> PWA : 204 No Content
@enduml
```

---

## 8. Back-office d'onboarding pilote & gestion manuelle d'abonnement (US-47, US-49)

```plantuml
@startuml
title 8. Back-office d'onboarding pilote & gestion manuelle d'abonnement (US-47, US-49)
autonumber
skinparam shadowing false
skinparam sequenceMessageAlign center

actor "Équipe interne\n(Admin)" as ADM
participant "Interface\nBack-office" as BO
participant "API Back-office" as API
participant "Stockage Objet\n(S3 UE)" as S3
database "PostgreSQL\n(rôle backoffice_user)" as DB
participant "Service Email" as MAIL
actor "Artisan pilote" as U

== Flux A : Onboarding clé en main d'un artisan pilote (US-47) ==
ADM -> BO : Saisit infos légales entreprise (SIRET, RCS/RM,\ndécennale, TVA, IBAN, mentions), email artisan,\nlogo + CSV catalogue initial
BO -> API : POST /admin/pilotes/onboarding

opt Logo fourni
  API -> S3 : PUT logo (clé isolée par future entreprise_id)
  S3 --> API : logo_url
end

API -> API : Génère token d'activation aléatoire\n+ token_hash = SHA-256(token)

API -> DB : BEGIN (rôle backoffice_user — politique backoffice_access)
API -> DB : INSERT INTO entreprise\n(nom_commercial, forme_juridique, siret, immatriculation_registre,\ndecennale_*, regime_tva, conditions_paiement_defaut, logo_url,\nstatut_abonnement='ACTIF', ...)
note right of DB
  Colonne générée STORED :
  PostgreSQL calcule automatiquement
  entreprise.profil_complet = true/false
end note
DB --> API : entreprise_id, profil_complet

API -> DB : INSERT INTO utilisateur\n(entreprise_id, nom, prenom, email,\npassword_hash='PENDING_ACTIVATION', email_verifie=true, role='PROPRIETAIRE')
DB --> API : utilisateur_id

opt Catalogue initial fourni
  API -> DB : INSERT INTO prestation_catalogue (...) + alias_prestation (...)
end

API -> DB : INSERT INTO jeton_authentification\n(entreprise_id, utilisateur_id, type_jeton='REINITIALISATION_MDP',\ntoken_hash, expire_le=now() + interval '72 hours')

API -> DB : INSERT INTO journal_administration\n(entreprise_id, acteur_type='EQUIPE', acteur_id=admin_id,\naction='ONBOARDING_PILOTE', details={profil_complet, nb_prestations})
note right of DB
  journal_administration : ajout seul (trg_admin_immuable),
  UPDATE/DELETE/TRUNCATE révoqués même pour backoffice_user
end note
API -> DB : COMMIT

API -> MAIL : Envoi email de bienvenue + lien de création du mot de passe (token brut)
API --> BO : 201 Created (compte pilote prêt)

U -> API : Ouvre le lien et définit son mot de passe\n(flux consommer_jeton_auth du diagramme 1)
note over U, API
  À sa première connexion, l'artisan valide ses consentements
  CGU & Politique de confidentialité (US-42) avant tout vocal.
end note

== Flux B : Gestion manuelle de l'abonnement (US-49) ==
ADM -> BO : Passe le statut de l'entreprise à SUSPENDU (ou ACTIF)\n+ saisit le motif (ex. impayé / fin pilote)
BO -> API : PATCH /admin/entreprises/{entreprise_id}/abonnement\n(statut_abonnement, motif)

API -> DB : BEGIN (rôle backoffice_user)
API -> DB : UPDATE entreprise\nSET statut_abonnement = $nouveau_statut\nWHERE id = $entreprise_id AND statut_abonnement <> 'CLOTURE'
note right of DB
  Sécurité MPD :
  app_user n'a aucun droit UPDATE sur statut_abonnement.
  Seul backoffice_user peut modifier ce champ.
end note

API -> DB : INSERT INTO journal_administration\n(entreprise_id, acteur_type='EQUIPE', acteur_id=admin_id,\naction='CHANGEMENT_ABONNEMENT',\ndetails={ancien_statut, nouveau_statut, motif})
API -> DB : COMMIT
API --> BO : 200 OK (abonnement mis à jour et journalisé)

opt Effet côté artisan si statut_abonnement = 'SUSPENDU'
  U -> API : Tente de valider un devis (POST /devis/{id}/valider)
  API -> DB : (rôle app_user) SELECT * FROM valider_devis(p_devis_id)
  DB --> API : ERREUR check_violation\n« Abonnement non actif : validation impossible (US-49) »
  API --> U : 403 Forbidden (consultation conservée, validation bloquée)
end
@enduml
```