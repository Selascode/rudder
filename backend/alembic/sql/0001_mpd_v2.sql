-- COPIE FIGÉE de docs/02_MPD_Base_De_Donnees.sql (sha256 7df014ac27ddc861cd79ce64b74f4a90312674d2cdb9264e955d2a74b9ab1f0a), le 2026-11-25.
-- NE PAS MODIFIER : toute évolution du schéma passe par une nouvelle migration Alembic.
-- Seules différences avec la source : lignes "BEGIN;" et "COMMIT;" retirées
-- (la transaction est gérée par Alembic).

-- =====================================================================
-- MPD PostgreSQL - BTP Assist (devis vocal BTP) - V2 (Durcie & Juridique)
-- Cible : PostgreSQL 15+ (uuidv7() natif en 18 ; fonction de repli fournie)
--
-- Architecture des rôles :
--   * Rôle de migration (CURRENT_USER) : propriétaire des objets (ne jamais
--     connecter l'API métier avec ce rôle).
--   * app_user        : API métier authentifiée (strictement soumis à la RLS).
--   * auth_user       : routes publiques (inscription, login, reset MDP,
--                       consultation d'un lien de partage PDF) ; zéro accès
--                       direct aux tables, uniquement via fonctions dédiées.
--   * backoffice_user : administration interne et jobs de purge RGPD.
--
-- Utilisation côté API métier (à CHAQUE transaction, même derrière un pooler
-- en mode transaction — le 3e paramètre 'true' est impératif) :
--   SELECT set_config('app.entreprise_id', '<uuid>', true);
--   SELECT set_config('app.utilisateur_id', '<uuid>', true);
-- =====================================================================


CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gin;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
    CREATE ROLE app_user NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'auth_user') THEN
    CREATE ROLE auth_user NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'backoffice_user') THEN
    CREATE ROLE backoffice_user NOLOGIN;
  END IF;
END $$;

-- ---------------------------------------------------------------------
-- 0. FONCTIONS UTILITAIRES
-- ---------------------------------------------------------------------

-- UUID v7 (repli PostgreSQL < 18 ; utilise floor() pour éviter l'arrondi futur)
CREATE OR REPLACE FUNCTION uuid_v7() RETURNS uuid
LANGUAGE sql VOLATILE PARALLEL SAFE AS $$
  SELECT encode(
    set_bit(set_bit(
      overlay(uuid_send(gen_random_uuid())
              PLACING substring(int8send(floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint) FROM 3)
              FROM 1 FOR 6),
      52, 1), 53, 1),
    'hex')::uuid
$$;

CREATE OR REPLACE FUNCTION app_entreprise_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('app.entreprise_id', true), '')::uuid
$$;

CREATE OR REPLACE FUNCTION app_utilisateur_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('app.utilisateur_id', true), '')::uuid
$$;

-- ---------------------------------------------------------------------
-- 1. TABLES
-- ---------------------------------------------------------------------

CREATE TABLE entreprise (
  id                          uuid PRIMARY KEY DEFAULT uuid_v7(),
  -- Identité & immatriculation (art. R.123-237 C. com.)
  nom_commercial              varchar(255),
  forme_juridique             varchar(50),          -- EI, EURL, SARL, SAS, SASU...
  capital_social              numeric(14,2),        -- NULL si entreprise individuelle
  siret                       char(14),
  immatriculation_registre    varchar(120),         -- ex. RCS Lyon 123 456 789 / RM / RNE
  numero_tva_intracom         varchar(20),          -- obligatoire si ASSUJETTI
  adresse_siege               text,
  email_contact               varchar(255),
  telephone_contact           varchar(30),
  iban_rib                    varchar(34),
  logo_url                    varchar(512),
  -- Assurance décennale (art. L.243-2 C. assurances / Loi Pinel)
  soumis_decennale            boolean NOT NULL DEFAULT true,
  decennale_assureur          varchar(255),
  decennale_assureur_adresse  text,                 -- coordonnées géographiques exigées
  decennale_numero            varchar(100),
  decennale_zone              varchar(255),
  -- Fiscalité & TVA (art. 293 B CGI)
  regime_tva                  varchar(20),
  taux_tva_defaut             numeric(5,2),
  -- Mentions légales sectorielles BTP & Consommation (RG_07)
  conditions_paiement_defaut  text,
  penalites_retard_defaut     text,                 -- B2B : taux + indemnité forfaitaire 40 EUR (art. L.441-10 C. com.)
  mention_dechets_defaut      text,                 -- BTP : gestion des déchets (loi AGEC, art. L.541-21-2-3 C. env.)
  mediateur_consommation      text,                 -- B2C : nom et coordonnées du médiateur (art. L.616-1 C. conso.)
  -- TRUE quand le profil légal minimal est configuré (US-04/05/06)
  profil_complet              boolean GENERATED ALWAYS AS (
      NULLIF(btrim(nom_commercial), '') IS NOT NULL
      AND NULLIF(btrim(forme_juridique), '') IS NOT NULL
      AND siret IS NOT NULL
      AND NULLIF(btrim(immatriculation_registre), '') IS NOT NULL
      AND NULLIF(btrim(adresse_siege), '') IS NOT NULL
      AND NULLIF(btrim(email_contact), '') IS NOT NULL
      AND NULLIF(btrim(telephone_contact), '') IS NOT NULL
      AND NULLIF(btrim(iban_rib), '') IS NOT NULL
      AND NULLIF(btrim(conditions_paiement_defaut), '') IS NOT NULL
      AND regime_tva IS NOT NULL
      AND (
        NOT soumis_decennale OR (
          NULLIF(btrim(decennale_assureur), '') IS NOT NULL
          AND NULLIF(btrim(decennale_assureur_adresse), '') IS NOT NULL
          AND NULLIF(btrim(decennale_numero), '') IS NOT NULL
          AND NULLIF(btrim(decennale_zone), '') IS NOT NULL
        )
      )
      AND (
        regime_tva = 'FRANCHISE_BASE' OR (
          taux_tva_defaut IS NOT NULL
          AND NULLIF(btrim(numero_tva_intracom), '') IS NOT NULL
        )
      )
  ) STORED,
  statut_abonnement           varchar(20) NOT NULL DEFAULT 'ACTIF',
  cloture_le                  timestamptz,          -- clôture / anonymisation RGPD (US-46)
  created_at                  timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT ck_entreprise_siret     CHECK (siret IS NULL OR siret ~ '^[0-9]{14}$'),
  CONSTRAINT ck_entreprise_capital   CHECK (capital_social IS NULL OR capital_social >= 0),
  CONSTRAINT ck_entreprise_tva_intra CHECK (numero_tva_intracom IS NULL OR numero_tva_intracom ~ '^[A-Z]{2}[0-9A-Z]{2,13}$'),
  CONSTRAINT ck_entreprise_regime    CHECK (regime_tva IS NULL OR regime_tva IN ('ASSUJETTI', 'FRANCHISE_BASE')),
  CONSTRAINT ck_entreprise_tva       CHECK (taux_tva_defaut IS NULL OR taux_tva_defaut BETWEEN 0 AND 100),
  CONSTRAINT ck_entreprise_franchise CHECK (
      regime_tva IS NULL OR regime_tva <> 'FRANCHISE_BASE'
      OR (COALESCE(taux_tva_defaut, 0) = 0 AND numero_tva_intracom IS NULL)),
  CONSTRAINT ck_entreprise_abo       CHECK (statut_abonnement IN ('ACTIF', 'SUSPENDU', 'CLOTURE')),
  CONSTRAINT ck_entreprise_cloture   CHECK ((statut_abonnement = 'CLOTURE') = (cloture_le IS NOT NULL))
);

-- Un SIRET clôturé/anonymisé n'empêche pas une réinscription ultérieure
CREATE UNIQUE INDEX uq_entreprise_siret ON entreprise (siret)
  WHERE siret IS NOT NULL AND cloture_le IS NULL;

CREATE TABLE utilisateur (
  id             uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id  uuid NOT NULL REFERENCES entreprise(id),
  nom            varchar(100),
  prenom         varchar(100),
  email          varchar(255) NOT NULL,
  password_hash  varchar(255) NOT NULL,
  email_verifie  boolean NOT NULL DEFAULT false,
  role           varchar(20) NOT NULL DEFAULT 'PROPRIETAIRE',
  supprime_le    timestamptz,                       -- anonymisation RGPD (US-46)
  created_at     timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT ck_utilisateur_email CHECK (btrim(email) <> ''),
  CONSTRAINT ck_utilisateur_role  CHECK (role IN ('PROPRIETAIRE', 'COLLABORATEUR')),
  CONSTRAINT uq_utilisateur_id_ent UNIQUE (id, entreprise_id)
);

CREATE UNIQUE INDEX uq_utilisateur_email ON utilisateur (lower(email))
  WHERE supprime_le IS NULL;

-- Jetons de vérification d'email et de réinitialisation MDP (US-01, US-02)
CREATE TABLE jeton_authentification (
  id              uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id   uuid NOT NULL REFERENCES entreprise(id),
  utilisateur_id  uuid NOT NULL,
  type_jeton      varchar(30) NOT NULL,
  token_hash      char(64) NOT NULL UNIQUE,         -- SHA-256 hexadécimal du jeton
  expire_le       timestamptz NOT NULL,
  consomme_le     timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_jeton_utilisateur FOREIGN KEY (utilisateur_id, entreprise_id)
    REFERENCES utilisateur (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT ck_jeton_type   CHECK (type_jeton IN ('VERIFICATION_EMAIL', 'REINITIALISATION_MDP')),
  CONSTRAINT ck_jeton_expire CHECK (expire_le > created_at)
);

-- Preuve horodatée et versionnée des consentements (art. 7 RGPD, US-42)
CREATE TABLE consentement_utilisateur (
  id                 uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id      uuid NOT NULL REFERENCES entreprise(id),
  utilisateur_id     uuid NOT NULL,
  type_consentement  varchar(30) NOT NULL,
  version_document   varchar(30) NOT NULL,
  accepte_le         timestamptz NOT NULL DEFAULT now(),
  revoque_le         timestamptz,
  ip_hash            char(64),                      -- IP hashée (minimisation RGPD)
  user_agent         varchar(255),

  CONSTRAINT fk_consentement_utilisateur FOREIGN KEY (utilisateur_id, entreprise_id)
    REFERENCES utilisateur (id, entreprise_id),
  CONSTRAINT ck_consentement_type    CHECK (type_consentement IN ('CGU', 'POLITIQUE_CONFIDENTIALITE', 'TRAITEMENT_VOCAL_IA')),
  CONSTRAINT ck_consentement_version CHECK (btrim(version_document) <> ''),
  CONSTRAINT ck_consentement_revoque CHECK (revoque_le IS NULL OR revoque_le >= accepte_le)
);

CREATE TABLE client (
  id                     uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id          uuid NOT NULL REFERENCES entreprise(id),
  nom_ou_raison_sociale  varchar(255) NOT NULL,
  type_client            varchar(20) NOT NULL,
  siret                  char(14),                  -- facultatif, utile pour type_client = 'PRO'
  email                  varchar(255),
  telephone              varchar(30),
  adresse_facturation    text,                      -- exigée non vide à la validation (US-15)
  actif                  boolean NOT NULL DEFAULT true,
  created_at             timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT ck_client_nom   CHECK (btrim(nom_ou_raison_sociale) <> ''),
  CONSTRAINT ck_client_type  CHECK (type_client IN ('PARTICULIER', 'PRO')),
  CONSTRAINT ck_client_siret CHECK (siret IS NULL OR (type_client = 'PRO' AND siret ~ '^[0-9]{14}$')),
  CONSTRAINT uq_client_id_ent UNIQUE (id, entreprise_id)
);

CREATE TABLE chantier (
  id               uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id    uuid NOT NULL REFERENCES entreprise(id),
  client_id        uuid NOT NULL,
  libelle          varchar(255) NOT NULL,
  adresse_chantier text NOT NULL,
  notes_acces      text,
  actif            boolean NOT NULL DEFAULT true,
  created_at       timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_chantier_client FOREIGN KEY (client_id, entreprise_id) REFERENCES client (id, entreprise_id),
  CONSTRAINT ck_chantier_champs CHECK (btrim(libelle) <> '' AND btrim(adresse_chantier) <> ''),
  CONSTRAINT uq_chantier_id_ent UNIQUE (id, entreprise_id),
  CONSTRAINT uq_chantier_id_client_ent UNIQUE (id, client_id, entreprise_id)
);

CREATE TABLE prestation_catalogue (
  id                uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id     uuid NOT NULL REFERENCES entreprise(id),
  designation       varchar(255) NOT NULL,
  type_ligne        varchar(20) NOT NULL,
  unite             varchar(20) NOT NULL,
  prix_unitaire_ht  numeric(10,2),
  prix_a_confirmer  boolean NOT NULL DEFAULT false, -- RG_02
  actif             boolean NOT NULL DEFAULT true,
  created_at        timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT ck_cat_designation CHECK (btrim(designation) <> ''),
  CONSTRAINT ck_cat_type        CHECK (type_ligne IN ('MAIN_OEUVRE', 'FOURNITURE', 'FORFAIT')),
  CONSTRAINT ck_cat_unite       CHECK (unite IN ('HEURE', 'JOUR', 'UNITE', 'FORFAIT', 'LOT', 'M', 'ML', 'M2', 'M3', 'KG')),
  CONSTRAINT ck_cat_prix        CHECK (prix_a_confirmer OR prix_unitaire_ht IS NOT NULL),
  CONSTRAINT ck_cat_prix_pos    CHECK (prix_unitaire_ht IS NULL OR prix_unitaire_ht >= 0),
  CONSTRAINT uq_cat_id_ent UNIQUE (id, entreprise_id)
);

-- Empêche les doublons actifs lors d'un ré-import CSV (US-23)
CREATE UNIQUE INDEX uq_cat_designation_actif
  ON prestation_catalogue (entreprise_id, lower(btrim(designation)))
  WHERE actif;

CREATE TABLE alias_prestation (
  id             uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id  uuid NOT NULL REFERENCES entreprise(id),
  prestation_id  uuid NOT NULL,
  terme_alias    varchar(100) NOT NULL,

  CONSTRAINT fk_alias_prestation FOREIGN KEY (prestation_id, entreprise_id)
    REFERENCES prestation_catalogue (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT ck_alias_terme CHECK (btrim(terme_alias) <> '')
);
CREATE UNIQUE INDEX uq_alias_terme ON alias_prestation (entreprise_id, lower(btrim(terme_alias)));

-- ----- Demande source (supertype) et sous-types ----------------------

CREATE TABLE demande_source (
  id               uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id    uuid NOT NULL REFERENCES entreprise(id),
  utilisateur_id   uuid NOT NULL,
  type_source      varchar(10) NOT NULL,
  idempotency_key  uuid NOT NULL,                   -- anti-doublon hors-ligne (US-10)
  statut           varchar(20) NOT NULL,
  nb_tentatives    integer NOT NULL DEFAULT 0,
  erreur_message   text,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_demande_utilisateur FOREIGN KEY (utilisateur_id, entreprise_id) REFERENCES utilisateur (id, entreprise_id),
  CONSTRAINT ck_demande_type        CHECK (type_source IN ('VOCAL', 'ECRIT')),
  CONSTRAINT ck_demande_statut      CHECK (statut IN ('ATTENTE_ENVOI', 'ENVOYE', 'TRANSCRIPTION', 'EXTRACTION', 'PRET', 'ERREUR')),
  CONSTRAINT ck_demande_tentatives  CHECK (nb_tentatives >= 0),
  CONSTRAINT uq_demande_idempotence UNIQUE (entreprise_id, idempotency_key),
  CONSTRAINT uq_demande_id_ent      UNIQUE (id, entreprise_id),
  CONSTRAINT uq_demande_id_type     UNIQUE (id, type_source)
);

CREATE TABLE enregistrement_vocal (
  id                          uuid PRIMARY KEY,
  entreprise_id               uuid NOT NULL,
  type_source                 varchar(10) NOT NULL DEFAULT 'VOCAL',
  fichier_audio_url           varchar(512),         -- NULL après purge (US-45)
  duree_secondes              integer NOT NULL,
  transcription_texte         text,                 -- NULL avant transcription / après purge
  -- Rétention maximale par défaut : 7 jours même sans validation (minimisation RGPD)
  date_suppression_prevue     timestamptz NOT NULL DEFAULT (now() + interval '7 days'),
  audio_supprime_le           timestamptz,
  transcription_supprimee_le  timestamptz,

  CONSTRAINT fk_vocal_demande_ent   FOREIGN KEY (id, entreprise_id) REFERENCES demande_source (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT fk_vocal_demande_type  FOREIGN KEY (id, type_source)   REFERENCES demande_source (id, type_source)   ON DELETE CASCADE,
  CONSTRAINT ck_vocal_type          CHECK (type_source = 'VOCAL'),
  CONSTRAINT ck_vocal_duree         CHECK (duree_secondes > 0),
  CONSTRAINT ck_vocal_audio_purge   CHECK (audio_supprime_le IS NULL OR fichier_audio_url IS NULL),
  CONSTRAINT ck_vocal_transcr_purge CHECK (transcription_supprimee_le IS NULL OR transcription_texte IS NULL)
);

CREATE TABLE saisie_ecrite (
  id             uuid PRIMARY KEY,
  entreprise_id  uuid NOT NULL,
  type_source    varchar(10) NOT NULL DEFAULT 'ECRIT',
  texte_saisi    text NOT NULL,

  CONSTRAINT fk_ecrite_demande_ent  FOREIGN KEY (id, entreprise_id) REFERENCES demande_source (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT fk_ecrite_demande_type FOREIGN KEY (id, type_source)   REFERENCES demande_source (id, type_source)   ON DELETE CASCADE,
  CONSTRAINT ck_ecrite_type         CHECK (type_source = 'ECRIT'),
  CONSTRAINT ck_ecrite_texte        CHECK (btrim(texte_saisi) <> '')
);

CREATE TABLE signalement_ia (
  id                 uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id      uuid NOT NULL REFERENCES entreprise(id),
  demande_source_id  uuid NOT NULL,
  commentaire        text,
  created_at         timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_signalement_demande FOREIGN KEY (demande_source_id, entreprise_id)
    REFERENCES demande_source (id, entreprise_id) ON DELETE CASCADE
);

-- ----- Devis -----------------------------------------------------------

CREATE TABLE dossier_devis (
  id             uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id  uuid NOT NULL REFERENCES entreprise(id),
  numero_base    varchar(50),                       -- NULL tant qu'aucune version n'est validée (RG_04)
  created_at     timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT ck_dossier_numero CHECK (numero_base IS NULL OR numero_base ~ '^D-[0-9]{4}-[0-9]{3,}$'),
  CONSTRAINT uq_dossier_numero UNIQUE (entreprise_id, numero_base),
  CONSTRAINT uq_dossier_id_ent UNIQUE (id, entreprise_id)
);

CREATE TABLE compteur_numerotation (
  entreprise_id    uuid NOT NULL REFERENCES entreprise(id),
  type_document    varchar(10) NOT NULL DEFAULT 'DEVIS',
  annee            integer NOT NULL,
  derniere_valeur  integer NOT NULL,
  PRIMARY KEY (entreprise_id, type_document, annee),

  CONSTRAINT ck_compteur_type  CHECK (type_document IN ('DEVIS')),
  CONSTRAINT ck_compteur_annee CHECK (annee BETWEEN 2000 AND 2999),
  CONSTRAINT ck_compteur_val   CHECK (derniere_valeur >= 1)
);

CREATE TABLE devis (
  id                      uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id           uuid NOT NULL REFERENCES entreprise(id),
  dossier_id              uuid NOT NULL,
  numero_version          integer NOT NULL DEFAULT 1,
  type_devis              varchar(20) NOT NULL DEFAULT 'STANDARD',
  devis_principal_id      uuid,                     -- avenant -> devis principal (V2)
  client_id               uuid,
  chantier_id             uuid,
  demande_source_id       uuid,
  statut                  varchar(20) NOT NULL DEFAULT 'BROUILLON',
  mode_creation           varchar(20) NOT NULL,
  objet                   varchar(255),
  date_emission           date,
  duree_validite_jours    integer NOT NULL DEFAULT 30,
  date_validite           date,
  delai_intervention      text,
  conditions_paiement     text,
  penalites_retard        text,                     -- surchargeable ; hérité de entreprise à la validation
  mention_dechets         text,                     -- surchargeable ; hérité de entreprise à la validation
  remise_globale_type     varchar(20),
  remise_globale_valeur   numeric(10,2),
  total_ht                numeric(12,2) NOT NULL DEFAULT 0, -- calculés par le code (RG_03)
  total_tva               numeric(12,2) NOT NULL DEFAULT 0,
  total_ttc               numeric(12,2) NOT NULL DEFAULT 0,
  snapshot_legal          jsonb,                    -- figé à la validation
  pdf_url                 varchar(512),
  valide_le               timestamptz,
  envoye_le               timestamptz,
  reponse_client_le       timestamptz,
  archive_le              timestamptz,
  created_at              timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_devis_dossier   FOREIGN KEY (dossier_id, entreprise_id) REFERENCES dossier_devis (id, entreprise_id),
  CONSTRAINT fk_devis_client    FOREIGN KEY (client_id, entreprise_id) REFERENCES client (id, entreprise_id),
  CONSTRAINT fk_devis_chantier  FOREIGN KEY (chantier_id, client_id, entreprise_id) REFERENCES chantier (id, client_id, entreprise_id),
  CONSTRAINT fk_devis_demande   FOREIGN KEY (demande_source_id, entreprise_id) REFERENCES demande_source (id, entreprise_id),
  CONSTRAINT fk_devis_principal FOREIGN KEY (devis_principal_id, entreprise_id) REFERENCES devis (id, entreprise_id),

  CONSTRAINT uq_devis_id_ent    UNIQUE (id, entreprise_id),
  CONSTRAINT uq_devis_version   UNIQUE (dossier_id, numero_version),
  CONSTRAINT uq_devis_demande   UNIQUE (demande_source_id),

  CONSTRAINT ck_devis_version         CHECK (numero_version >= 1),
  CONSTRAINT ck_devis_type            CHECK (type_devis IN ('STANDARD', 'AVENANT')),
  CONSTRAINT ck_devis_avenant         CHECK ((type_devis = 'AVENANT') = (devis_principal_id IS NOT NULL)),
  CONSTRAINT ck_devis_statut          CHECK (statut IN ('BROUILLON', 'A_VALIDER', 'VALIDE', 'ENVOYE', 'ACCEPTE', 'REFUSE')),
  CONSTRAINT ck_devis_mode            CHECK (mode_creation IN ('VOCAL', 'ECRIT', 'MANUEL', 'DUPLICATION')),
  CONSTRAINT ck_devis_chantier_client CHECK (chantier_id IS NULL OR client_id IS NOT NULL),
  CONSTRAINT ck_devis_duree_validite  CHECK (duree_validite_jours > 0),
  CONSTRAINT ck_devis_validite        CHECK (date_validite IS NULL OR date_emission IS NULL OR date_validite >= date_emission),
  CONSTRAINT ck_devis_totaux          CHECK (total_ht >= 0 AND total_tva >= 0 AND total_ttc >= 0 AND total_ttc = total_ht + total_tva),
  CONSTRAINT ck_devis_remise          CHECK (
      (remise_globale_type IS NULL AND COALESCE(remise_globale_valeur, 0) = 0)
      OR (remise_globale_type IN ('POURCENTAGE', 'MONTANT') AND remise_globale_valeur >= 0
          AND (remise_globale_type <> 'POURCENTAGE' OR remise_globale_valeur <= 100))),
  -- À partir de VALIDE, le devis est complet et figé (RG_01, RG_02, RG_05)
  CONSTRAINT ck_devis_fige CHECK (
      statut IN ('BROUILLON', 'A_VALIDER')
      OR (snapshot_legal IS NOT NULL AND client_id IS NOT NULL AND valide_le IS NOT NULL
          AND date_emission IS NOT NULL AND date_validite IS NOT NULL
          AND (statut = 'VALIDE' OR (envoye_le IS NOT NULL AND NULLIF(btrim(pdf_url), '') IS NOT NULL))
          AND (statut NOT IN ('ACCEPTE', 'REFUSE') OR reponse_client_le IS NOT NULL)))
);

-- Une seule version en cours d'édition par dossier
CREATE UNIQUE INDEX uq_devis_version_en_cours ON devis (dossier_id)
  WHERE statut IN ('BROUILLON', 'A_VALIDER') AND archive_le IS NULL;

-- Récapitulatif de TVA par taux, figé à la validation (US-31)
CREATE TABLE devis_total_tva (
  devis_id       uuid NOT NULL,
  entreprise_id  uuid NOT NULL,
  taux_tva       numeric(5,2) NOT NULL,
  base_ht        numeric(12,2) NOT NULL,
  montant_tva    numeric(12,2) NOT NULL,
  PRIMARY KEY (devis_id, taux_tva),

  CONSTRAINT fk_total_tva_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT ck_total_tva_valeurs CHECK (taux_tva BETWEEN 0 AND 100 AND base_ht >= 0 AND montant_tva >= 0)
);

CREATE TABLE ligne_devis (
  id                        uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id             uuid NOT NULL REFERENCES entreprise(id),
  devis_id                  uuid NOT NULL,
  prestation_catalogue_id   uuid,
  ordre                     integer NOT NULL,
  designation               varchar(255) NOT NULL,  -- snapshot (US-24)
  type_ligne                varchar(20) NOT NULL,
  unite                     varchar(20) NOT NULL,
  quantite                  numeric(10,2) NOT NULL,
  prix_unitaire_ht          numeric(10,2),
  prix_a_renseigner         boolean NOT NULL DEFAULT false, -- bloque validation (RG_02)
  taux_tva                  numeric(5,2) NOT NULL,
  remise_ligne_type         varchar(20),
  remise_ligne_valeur       numeric(10,2),
  faible_confiance_ia       boolean NOT NULL DEFAULT false,
  total_ligne_ht            numeric(12,2) NOT NULL DEFAULT 0, -- calculé code (RG_03)

  CONSTRAINT fk_ligne_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT fk_ligne_prestation FOREIGN KEY (prestation_catalogue_id, entreprise_id)
    REFERENCES prestation_catalogue (id, entreprise_id),
  CONSTRAINT uq_ligne_ordre     UNIQUE (devis_id, ordre) DEFERRABLE INITIALLY DEFERRED,
  CONSTRAINT ck_ligne_desig     CHECK (btrim(designation) <> ''),
  CONSTRAINT ck_ligne_type      CHECK (type_ligne IN ('MAIN_OEUVRE', 'FOURNITURE', 'FORFAIT')),
  CONSTRAINT ck_ligne_unite     CHECK (unite IN ('HEURE', 'JOUR', 'UNITE', 'FORFAIT', 'LOT', 'M', 'ML', 'M2', 'M3', 'KG')),
  CONSTRAINT ck_ligne_qte       CHECK (quantite > 0),
  CONSTRAINT ck_ligne_tva       CHECK (taux_tva BETWEEN 0 AND 100),
  CONSTRAINT ck_ligne_total_pos CHECK (total_ligne_ht >= 0),
  CONSTRAINT ck_ligne_prix      CHECK (
      (prix_a_renseigner AND prix_unitaire_ht IS NULL)
      OR (NOT prix_a_renseigner AND prix_unitaire_ht IS NOT NULL AND prix_unitaire_ht >= 0)),
  CONSTRAINT ck_ligne_remise    CHECK (
      (remise_ligne_type IS NULL AND COALESCE(remise_ligne_valeur, 0) = 0)
      OR (remise_ligne_type IN ('POURCENTAGE', 'MONTANT') AND remise_ligne_valeur >= 0
          AND (remise_ligne_type <> 'POURCENTAGE' OR remise_ligne_valeur <= 100)))
);

-- Liens de partage PDF sécurisés (remplace lien_partage_odf, US-32)
CREATE TABLE lien_partage_devis (
  id                       uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id            uuid NOT NULL REFERENCES entreprise(id),
  devis_id                 uuid NOT NULL,
  cree_par_utilisateur_id  uuid NOT NULL,
  token_hash               char(64) NOT NULL UNIQUE, -- SHA-256 du token public
  expire_le                timestamptz NOT NULL,
  revoque_le               timestamptz,
  nb_consultations         integer NOT NULL DEFAULT 0,
  derniere_consultation_le timestamptz,
  created_at               timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_partage_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT fk_partage_user  FOREIGN KEY (cree_par_utilisateur_id, entreprise_id)
    REFERENCES utilisateur (id, entreprise_id),
  CONSTRAINT ck_partage_expire CHECK (expire_le > created_at),
  CONSTRAINT ck_partage_nb     CHECK (nb_consultations >= 0)
);

-- Traçabilité juridique des envois et renvois au client (US-32)
CREATE TABLE envoi_devis (
  id              uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id   uuid NOT NULL REFERENCES entreprise(id),
  devis_id        uuid NOT NULL,
  utilisateur_id  uuid NOT NULL,
  canal           varchar(20) NOT NULL,
  destinataire    varchar(255) NOT NULL,
  statut_envoi    varchar(20) NOT NULL DEFAULT 'ENVOYE',
  erreur_detail   text,
  horodatage      timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_envoi_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id) ON DELETE RESTRICT,
  CONSTRAINT fk_envoi_user  FOREIGN KEY (utilisateur_id, entreprise_id)
    REFERENCES utilisateur (id, entreprise_id),
  CONSTRAINT ck_envoi_canal  CHECK (canal IN ('EMAIL', 'LIEN_PARTAGE', 'SMS', 'MANUEL')),
  CONSTRAINT ck_envoi_dest   CHECK (btrim(destinataire) <> ''),
  CONSTRAINT ck_envoi_statut CHECK (statut_envoi IN ('ENVOYE', 'ECHEC'))
);

-- Photos et notes : exactement UN parent pour éviter les incohérences et cascades accidentelles
CREATE TABLE piece_jointe_note (
  id             uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id  uuid NOT NULL REFERENCES entreprise(id),
  client_id      uuid,
  chantier_id    uuid,
  devis_id       uuid,
  type_element   varchar(10) NOT NULL,
  fichier_url    varchar(512),
  texte_note     text,
  taille_octets  integer,
  created_at     timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_pj_client   FOREIGN KEY (client_id, entreprise_id)   REFERENCES client (id, entreprise_id),
  CONSTRAINT fk_pj_chantier FOREIGN KEY (chantier_id, entreprise_id) REFERENCES chantier (id, entreprise_id),
  CONSTRAINT fk_pj_devis    FOREIGN KEY (devis_id, entreprise_id)    REFERENCES devis (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT ck_pj_parent   CHECK (num_nonnulls(client_id, chantier_id, devis_id) = 1),
  CONSTRAINT ck_pj_contenu  CHECK (
      (type_element = 'PHOTO' AND NULLIF(btrim(fichier_url), '') IS NOT NULL AND texte_note IS NULL
         AND taille_octets IS NOT NULL AND taille_octets > 0)
      OR (type_element = 'NOTE' AND NULLIF(btrim(texte_note), '') IS NOT NULL AND fichier_url IS NULL
         AND taille_octets IS NULL))
);

-- ----- Journaux (ajout seul) -------------------------------------------

CREATE TABLE journal_audit (
  id                uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id     uuid NOT NULL REFERENCES entreprise(id),
  devis_id          uuid NOT NULL,
  utilisateur_id    uuid,
  acteur_type       varchar(15) NOT NULL,
  action            varchar(30) NOT NULL,
  statut_precedent  varchar(20),
  nouveau_statut    varchar(20) NOT NULL,
  numero_version    integer NOT NULL,
  horodatage        timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_audit_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id) ON DELETE RESTRICT,
  CONSTRAINT fk_audit_utilisateur FOREIGN KEY (utilisateur_id, entreprise_id)
    REFERENCES utilisateur (id, entreprise_id),
  CONSTRAINT ck_audit_acteur      CHECK (acteur_type IN ('UTILISATEUR', 'SYSTEME')),
  CONSTRAINT ck_audit_action      CHECK (action IN ('VALIDATION', 'ENVOI', 'CHANGEMENT_STATUT', 'ARCHIVAGE')),
  CONSTRAINT ck_audit_utilisateur CHECK (acteur_type <> 'UTILISATEUR' OR utilisateur_id IS NOT NULL)
);

-- Actions back-office et clôture RGPD (survit à l'anonymisation/suppression)
CREATE TABLE journal_administration (
  id             uuid PRIMARY KEY DEFAULT uuid_v7(),
  entreprise_id  uuid NOT NULL,
  acteur_type    varchar(15) NOT NULL,
  acteur_id      uuid,
  action         varchar(40) NOT NULL,
  details        jsonb,
  horodatage     timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT ck_admin_acteur CHECK (acteur_type IN ('EQUIPE', 'UTILISATEUR', 'SYSTEME'))
);

-- ---------------------------------------------------------------------
-- 2. INDEX (Optimisés multi-tenant, recherche US-24/US-33, purge US-45)
-- ---------------------------------------------------------------------

CREATE INDEX ix_utilisateur_entreprise   ON utilisateur (entreprise_id);
CREATE INDEX ix_jeton_utilisateur        ON jeton_authentification (utilisateur_id, type_jeton) WHERE consomme_le IS NULL;
CREATE INDEX ix_consentement_user_type   ON consentement_utilisateur (utilisateur_id, type_consentement, accepte_le DESC) WHERE revoque_le IS NULL;

-- Recherches trigrammes cloisonnées par entreprise (via btree_gin)
CREATE INDEX ix_client_nom_trgm          ON client USING gin (entreprise_id, lower(nom_ou_raison_sociale) gin_trgm_ops);
CREATE INDEX ix_dossier_numero_trgm      ON dossier_devis USING gin (entreprise_id, lower(numero_base) gin_trgm_ops) WHERE numero_base IS NOT NULL;
CREATE INDEX ix_catalogue_desig_trgm     ON prestation_catalogue USING gin (entreprise_id, lower(designation) gin_trgm_ops) WHERE actif;

CREATE INDEX ix_client_entreprise        ON client (entreprise_id, actif);
CREATE INDEX ix_chantier_client          ON chantier (entreprise_id, client_id);
CREATE INDEX ix_catalogue_entreprise     ON prestation_catalogue (entreprise_id, actif);
CREATE INDEX ix_alias_prestation         ON alias_prestation (prestation_id);

-- File d'attente workers et purge RGPD
CREATE INDEX ix_demande_queue            ON demande_source (statut, created_at) WHERE statut IN ('ENVOYE', 'TRANSCRIPTION', 'EXTRACTION');
CREATE INDEX ix_demande_entreprise       ON demande_source (entreprise_id, statut);
CREATE INDEX ix_vocal_a_purger           ON enregistrement_vocal (date_suppression_prevue)
  WHERE audio_supprime_le IS NULL OR transcription_supprimee_le IS NULL;
CREATE INDEX ix_signalement_demande      ON signalement_ia (demande_source_id);

-- Liste des devis (actifs tous statuts, actifs filtrés par statut, par client/chantier)
CREATE INDEX ix_devis_actifs             ON devis (entreprise_id, created_at DESC) WHERE archive_le IS NULL;
CREATE INDEX ix_devis_actifs_statut      ON devis (entreprise_id, statut, created_at DESC) WHERE archive_le IS NULL;
CREATE INDEX ix_devis_client             ON devis (entreprise_id, client_id) WHERE client_id IS NOT NULL;
CREATE INDEX ix_devis_chantier           ON devis (entreprise_id, chantier_id) WHERE chantier_id IS NOT NULL;
CREATE INDEX ix_ligne_prestation         ON ligne_devis (prestation_catalogue_id) WHERE prestation_catalogue_id IS NOT NULL;

CREATE INDEX ix_partage_devis            ON lien_partage_devis (devis_id) WHERE revoque_le IS NULL;
CREATE INDEX ix_envoi_devis              ON envoi_devis (devis_id, horodatage DESC);
CREATE INDEX ix_pj_client                ON piece_jointe_note (client_id)   WHERE client_id IS NOT NULL;
CREATE INDEX ix_pj_chantier              ON piece_jointe_note (chantier_id) WHERE chantier_id IS NOT NULL;
CREATE INDEX ix_pj_devis                 ON piece_jointe_note (devis_id)    WHERE devis_id IS NOT NULL;
CREATE INDEX ix_audit_devis              ON journal_audit (devis_id, horodatage);
CREATE INDEX ix_admin_entreprise         ON journal_administration (entreprise_id, horodatage);

-- ---------------------------------------------------------------------
-- 3. TRIGGERS D'INTÉGRITÉ MÉTIER ET JURIDIQUE
-- ---------------------------------------------------------------------

-- 3.1 Protection des consentements (seule la révocation unique est autorisée)
CREATE OR REPLACE FUNCTION trg_consentement_garde() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'Les preuves de consentement RGPD ne peuvent pas être supprimées' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.revoque_le IS NOT NULL OR
     (NEW.entreprise_id, NEW.utilisateur_id, NEW.type_consentement, NEW.version_document,
      NEW.accepte_le, NEW.ip_hash, NEW.user_agent)
     IS DISTINCT FROM
     (OLD.entreprise_id, OLD.utilisateur_id, OLD.type_consentement, OLD.version_document,
      OLD.accepte_le, OLD.ip_hash, OLD.user_agent)
  THEN
    RAISE EXCEPTION 'Un consentement ne peut être modifié (seule une révocation unique est permise)'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_consentement_garde
  BEFORE UPDATE OR DELETE ON consentement_utilisateur
  FOR EACH ROW EXECUTE FUNCTION trg_consentement_garde();

-- 3.2 Garde demande_source (transitions workers + updated_at)
CREATE OR REPLACE FUNCTION trg_demande_source_garde() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  IF OLD.statut = 'PRET' AND NEW.statut <> 'PRET' THEN
    RAISE EXCEPTION 'Une demande PRET ne peut plus changer de statut (% -> %)', OLD.statut, NEW.statut
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_demande_source_garde
  BEFORE UPDATE ON demande_source
  FOR EACH ROW EXECUTE FUNCTION trg_demande_source_garde();

-- 3.3 Contrôle du consentement RGPD avant enregistrement vocal (US-42)
CREATE OR REPLACE FUNCTION trg_vocal_consentement() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE v_uid uuid;
BEGIN
  SELECT utilisateur_id INTO v_uid FROM demande_source WHERE id = NEW.id;
  IF NOT EXISTS (
       SELECT 1 FROM consentement_utilisateur
        WHERE utilisateur_id = v_uid AND type_consentement = 'CGU' AND revoque_le IS NULL)
     OR NOT EXISTS (
       SELECT 1 FROM consentement_utilisateur
        WHERE utilisateur_id = v_uid AND type_consentement = 'POLITIQUE_CONFIDENTIALITE' AND revoque_le IS NULL)
  THEN
    RAISE EXCEPTION 'Consentement CGU et politique de confidentialité requis avant enregistrement vocal (US-42)'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_vocal_consentement
  BEFORE INSERT ON enregistrement_vocal
  FOR EACH ROW EXECUTE FUNCTION trg_vocal_consentement();

-- 3.4 Immutabilité du numéro de dossier une fois attribué (RG_04)
CREATE OR REPLACE FUNCTION trg_dossier_numero_immuable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.numero_base IS NOT NULL AND NEW.numero_base IS DISTINCT FROM OLD.numero_base THEN
    RAISE EXCEPTION 'Le numéro de dossier % est immuable (RG_04)', OLD.numero_base
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_dossier_numero_immuable
  BEFORE UPDATE ON dossier_devis
  FOR EACH ROW EXECUTE FUNCTION trg_dossier_numero_immuable();

-- 3.5 Garde INSERT sur devis : empêche de contourner la validation et l'audit
CREATE OR REPLACE FUNCTION trg_devis_insert_garde() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.statut <> 'BROUILLON' THEN
    RAISE EXCEPTION 'Un devis doit être créé en statut BROUILLON (reçu : %)', NEW.statut
      USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.valide_le IS NOT NULL OR NEW.envoye_le IS NOT NULL
     OR NEW.reponse_client_le IS NOT NULL OR NEW.archive_le IS NOT NULL
     OR NEW.snapshot_legal IS NOT NULL THEN
    RAISE EXCEPTION 'Les champs de validation/envoi/snapshot doivent être NULL à la création'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_devis_insert_garde
  BEFORE INSERT ON devis
  FOR EACH ROW EXECUTE FUNCTION trg_devis_insert_garde();

-- 3.6 Garde UPDATE/DELETE sur devis (RG_01, RG_02, RG_03, RG_04, RG_05, RG_07)
CREATE OR REPLACE FUNCTION trg_devis_garde() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v_ent         entreprise%ROWTYPE;
  v_cli         client%ROWTYPE;
  v_num         varchar;
  v_sum_ht      numeric(12,2);
  v_sum_tva     numeric(12,2);
  v_cnt_tva     integer;
BEGIN
  IF TG_OP = 'DELETE' THEN
    -- Suppression physique autorisée uniquement avant validation (BROUILLON / A_VALIDER, US-20)
    IF OLD.statut NOT IN ('BROUILLON', 'A_VALIDER') THEN
      RAISE EXCEPTION 'Seul un devis non validé (BROUILLON/A_VALIDER) peut être supprimé : archivez le devis %', OLD.id
        USING ERRCODE = 'check_violation';
    END IF;
    RETURN OLD;
  END IF;

  IF OLD.archive_le IS NOT NULL THEN
    RAISE EXCEPTION 'Le devis % est archivé : aucune modification possible', OLD.id
      USING ERRCODE = 'check_violation';
  END IF;

  -- Transitions de statut
  IF NEW.statut <> OLD.statut THEN
    IF (OLD.statut, NEW.statut) NOT IN (
         ('BROUILLON', 'A_VALIDER'), ('A_VALIDER', 'BROUILLON'),
         ('A_VALIDER', 'VALIDE'), ('VALIDE', 'ENVOYE'),
         ('ENVOYE', 'ACCEPTE'), ('ENVOYE', 'REFUSE')) THEN
      RAISE EXCEPTION 'Transition interdite : % -> %', OLD.statut, NEW.statut
        USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.statut = 'VALIDE' THEN
      SELECT * INTO v_ent FROM entreprise WHERE id = NEW.entreprise_id;
      IF v_ent.statut_abonnement <> 'ACTIF' THEN
        RAISE EXCEPTION 'Abonnement non actif : validation impossible (US-49)' USING ERRCODE = 'check_violation';
      END IF;
      IF NOT v_ent.profil_complet THEN
        RAISE EXCEPTION 'Profil légal entreprise incomplet (SIRET, RCS/RM, décennale, TVA, coordonnées...)'
          USING ERRCODE = 'check_violation';
      END IF;
      IF NEW.client_id IS NULL THEN
        RAISE EXCEPTION 'Client obligatoire pour valider (US-15)' USING ERRCODE = 'check_violation';
      END IF;
      SELECT * INTO v_cli FROM client WHERE id = NEW.client_id;
      IF NULLIF(btrim(v_cli.adresse_facturation), '') IS NULL THEN
        RAISE EXCEPTION 'Adresse de facturation du client manquante' USING ERRCODE = 'check_violation';
      END IF;
      -- Contrôles légaux B2C / B2B (RG_07)
      IF v_cli.type_client = 'PARTICULIER' AND NULLIF(btrim(v_ent.mediateur_consommation), '') IS NULL THEN
        RAISE EXCEPTION 'Coordonnées du médiateur de la consommation obligatoires pour un client particulier (art. L.616-1 C. conso.)'
          USING ERRCODE = 'check_violation';
      END IF;
      IF v_cli.type_client = 'PRO'
         AND NULLIF(btrim(COALESCE(NEW.penalites_retard, v_ent.penalites_retard_defaut)), '') IS NULL THEN
        RAISE EXCEPTION 'Mention des pénalités de retard et indemnité 40 EUR obligatoire en B2B (art. L.441-10 C. com.)'
          USING ERRCODE = 'check_violation';
      END IF;
      -- Contrôle des lignes et RG_02
      IF NOT EXISTS (SELECT 1 FROM ligne_devis WHERE devis_id = NEW.id) THEN
        RAISE EXCEPTION 'Un devis sans ligne ne peut pas être validé' USING ERRCODE = 'check_violation';
      END IF;
      IF EXISTS (SELECT 1 FROM ligne_devis WHERE devis_id = NEW.id AND prix_a_renseigner) THEN
        RAISE EXCEPTION 'Des prix restent « À renseigner » (RG_02)' USING ERRCODE = 'check_violation';
      END IF;
      -- Contrôle cohérence TVA (US-06, US-31, RG_03)
      SELECT count(*), COALESCE(sum(base_ht), 0), COALESCE(sum(montant_tva), 0)
        INTO v_cnt_tva, v_sum_ht, v_sum_tva
        FROM devis_total_tva WHERE devis_id = NEW.id;
      IF v_ent.regime_tva = 'FRANCHISE_BASE' THEN
        IF NEW.total_tva <> 0 OR EXISTS (SELECT 1 FROM ligne_devis WHERE devis_id = NEW.id AND taux_tva <> 0) THEN
          RAISE EXCEPTION 'TVA interdite en franchise en base (art. 293 B CGI)' USING ERRCODE = 'check_violation';
        END IF;
        IF v_cnt_tva > 0 AND (v_sum_ht <> NEW.total_ht OR v_sum_tva <> 0) THEN
          RAISE EXCEPTION 'Incohérence entre devis_total_tva et les totaux du devis' USING ERRCODE = 'check_violation';
        END IF;
      ELSE
        IF v_cnt_tva = 0 OR v_sum_ht <> NEW.total_ht OR v_sum_tva <> NEW.total_tva THEN
          RAISE EXCEPTION 'Récapitulatif devis_total_tva manquant ou incohérent avec total_ht/total_tva (RG_03, US-31)'
            USING ERRCODE = 'check_violation';
        END IF;
      END IF;
      -- Contrôle numérotation (RG_04)
      SELECT numero_base INTO v_num FROM dossier_devis WHERE id = NEW.dossier_id;
      IF v_num IS NULL THEN
        RAISE EXCEPTION 'Numéro non attribué : utiliser valider_devis() (RG_04)' USING ERRCODE = 'check_violation';
      END IF;

      NEW.valide_le     := now();
      NEW.date_emission := COALESCE(NEW.date_emission, (now() AT TIME ZONE 'Europe/Paris')::date);
      NEW.date_validite := COALESCE(NEW.date_validite, NEW.date_emission + NEW.duree_validite_jours);
    ELSIF NEW.statut = 'ENVOYE' THEN
      IF NULLIF(btrim(NEW.pdf_url), '') IS NULL THEN
        RAISE EXCEPTION 'PDF obligatoire avant passage en statut ENVOYE' USING ERRCODE = 'check_violation';
      END IF;
      NEW.envoye_le := now();
    ELSIF NEW.statut IN ('ACCEPTE', 'REFUSE') THEN
      NEW.reponse_client_le := now();
    END IF;
  END IF;

  -- Immutabilité stricte dès VALIDE (RG_05)
  IF OLD.statut NOT IN ('BROUILLON', 'A_VALIDER') AND
     (NEW.entreprise_id, NEW.dossier_id, NEW.numero_version, NEW.type_devis, NEW.devis_principal_id,
      NEW.client_id, NEW.chantier_id, NEW.demande_source_id, NEW.mode_creation, NEW.objet,
      NEW.date_emission, NEW.duree_validite_jours, NEW.date_validite, NEW.delai_intervention,
      NEW.conditions_paiement, NEW.penalites_retard, NEW.mention_dechets,
      NEW.remise_globale_type, NEW.remise_globale_valeur,
      NEW.total_ht, NEW.total_tva, NEW.total_ttc, NEW.snapshot_legal,
      NEW.valide_le, NEW.created_at)
     IS DISTINCT FROM
     (OLD.entreprise_id, OLD.dossier_id, OLD.numero_version, OLD.type_devis, OLD.devis_principal_id,
      OLD.client_id, OLD.chantier_id, OLD.demande_source_id, OLD.mode_creation, OLD.objet,
      OLD.date_emission, OLD.duree_validite_jours, OLD.date_validite, OLD.delai_intervention,
      OLD.conditions_paiement, OLD.penalites_retard, OLD.mention_dechets,
      OLD.remise_globale_type, OLD.remise_globale_valeur,
      OLD.total_ht, OLD.total_tva, OLD.total_ttc, OLD.snapshot_legal,
      OLD.valide_le, OLD.created_at)
  THEN
    RAISE EXCEPTION 'Devis % figé (statut %) : créer une nouvelle version (RG_05)', OLD.id, OLD.statut
      USING ERRCODE = 'check_violation';
  END IF;

  -- Une fois ENVOYE, le PDF et la date d'envoi sont également figés
  IF OLD.statut IN ('ENVOYE', 'ACCEPTE', 'REFUSE') AND
     (NEW.pdf_url, NEW.envoye_le) IS DISTINCT FROM (OLD.pdf_url, OLD.envoye_le)
  THEN
    RAISE EXCEPTION 'Le PDF et la date d''envoi du devis % sont figés après envoi', OLD.id
      USING ERRCODE = 'check_violation';
  END IF;

  IF OLD.statut IN ('ACCEPTE', 'REFUSE') AND NEW.reponse_client_le IS DISTINCT FROM OLD.reponse_client_le THEN
    RAISE EXCEPTION 'La date de réponse client du devis % est figée', OLD.id
      USING ERRCODE = 'check_violation';
  END IF;

  RETURN NEW;
END $$;

CREATE TRIGGER trg_devis_garde
  BEFORE UPDATE OR DELETE ON devis
  FOR EACH ROW EXECUTE FUNCTION trg_devis_garde();

-- 3.7 Nettoyage d'un dossier orphelin non numéroté après suppression d'un brouillon
CREATE OR REPLACE FUNCTION trg_devis_nettoyer_dossier() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  DELETE FROM dossier_devis d
   WHERE d.id = OLD.dossier_id
     AND d.numero_base IS NULL
     AND NOT EXISTS (SELECT 1 FROM devis dv WHERE dv.dossier_id = d.id);
  RETURN NULL;
END $$;

CREATE TRIGGER trg_devis_nettoyer_dossier
  AFTER DELETE ON devis
  FOR EACH ROW EXECUTE FUNCTION trg_devis_nettoyer_dossier();

-- 3.8 Verrouillage des lignes et TVA dès validation (FOR SHARE contre race condition)
CREATE OR REPLACE FUNCTION trg_bloquer_si_devis_fige() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE v_id uuid; v_statut text;
BEGIN
  IF TG_OP = 'UPDATE' AND NEW.devis_id <> OLD.devis_id THEN
    RAISE EXCEPTION 'Déplacement d''une ligne vers un autre devis interdit (RG_05)'
      USING ERRCODE = 'check_violation';
  END IF;

  v_id := CASE WHEN TG_OP = 'DELETE' THEN OLD.devis_id ELSE NEW.devis_id END;
  -- FOR SHARE sérialise toute écriture de ligne avec le FOR UPDATE de valider_devis()
  SELECT statut INTO v_statut FROM devis WHERE id = v_id FOR SHARE;
  IF v_statut IS NOT NULL AND v_statut NOT IN ('BROUILLON', 'A_VALIDER') THEN
    RAISE EXCEPTION 'Devis % figé (statut %) : modification interdite (RG_05)', v_id, v_statut
      USING ERRCODE = 'check_violation';
  END IF;

  RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;

CREATE TRIGGER trg_ligne_fige
  BEFORE INSERT OR UPDATE OR DELETE ON ligne_devis
  FOR EACH ROW EXECUTE FUNCTION trg_bloquer_si_devis_fige();

CREATE TRIGGER trg_total_tva_fige
  BEFORE INSERT OR UPDATE OR DELETE ON devis_total_tva
  FOR EACH ROW EXECUTE FUNCTION trg_bloquer_si_devis_fige();

-- 3.9 Garde lien de partage et envoi : uniquement sur devis validé avec PDF
CREATE OR REPLACE FUNCTION trg_partage_ou_envoi_garde() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE v_statut text; v_pdf text;
BEGIN
  SELECT statut, pdf_url INTO v_statut, v_pdf FROM devis WHERE id = NEW.devis_id FOR SHARE;
  IF v_statut NOT IN ('VALIDE', 'ENVOYE', 'ACCEPTE', 'REFUSE') OR NULLIF(btrim(v_pdf), '') IS NULL THEN
    RAISE EXCEPTION 'Un devis doit être validé avec un PDF généré avant partage ou envoi (RG_01)'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_lien_partage_garde
  BEFORE INSERT ON lien_partage_devis
  FOR EACH ROW EXECUTE FUNCTION trg_partage_ou_envoi_garde();

CREATE TRIGGER trg_envoi_devis_garde
  BEFORE INSERT ON envoi_devis
  FOR EACH ROW EXECUTE FUNCTION trg_partage_ou_envoi_garde();

-- 3.10 Journal d'audit automatique (SECURITY DEFINER : app_user n'a pas INSERT)
CREATE OR REPLACE FUNCTION trg_devis_audit() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_uid    uuid := app_utilisateur_id();
  v_acteur text := CASE WHEN app_utilisateur_id() IS NULL THEN 'SYSTEME' ELSE 'UTILISATEUR' END;
  v_action text;
BEGIN
  IF NEW.statut IS DISTINCT FROM OLD.statut AND NEW.statut IN ('VALIDE', 'ENVOYE', 'ACCEPTE', 'REFUSE') THEN
    v_action := CASE NEW.statut
                  WHEN 'VALIDE' THEN 'VALIDATION'
                  WHEN 'ENVOYE' THEN 'ENVOI'
                  ELSE 'CHANGEMENT_STATUT'
                END;
    INSERT INTO journal_audit (entreprise_id, devis_id, utilisateur_id, acteur_type, action,
                               statut_precedent, nouveau_statut, numero_version)
    VALUES (NEW.entreprise_id, NEW.id, v_uid, v_acteur, v_action, OLD.statut, NEW.statut, NEW.numero_version);
  END IF;

  -- Bloc IF indépendant (ne rate pas l'archivage lors d'un UPDATE combiné)
  IF OLD.archive_le IS NULL AND NEW.archive_le IS NOT NULL
     AND NEW.statut IN ('VALIDE', 'ENVOYE', 'ACCEPTE', 'REFUSE') THEN
    INSERT INTO journal_audit (entreprise_id, devis_id, utilisateur_id, acteur_type, action,
                               statut_precedent, nouveau_statut, numero_version)
    VALUES (NEW.entreprise_id, NEW.id, v_uid, v_acteur, 'ARCHIVAGE', OLD.statut, NEW.statut, NEW.numero_version);
  END IF;

  RETURN NULL;
END $$;

CREATE TRIGGER trg_devis_audit
  AFTER UPDATE ON devis
  FOR EACH ROW EXECUTE FUNCTION trg_devis_audit();

-- 3.11 Journaux en ajout seul (audit, administration, envois)
CREATE OR REPLACE FUNCTION trg_journal_immuable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'La table % est en ajout seul', TG_TABLE_NAME USING ERRCODE = 'check_violation';
END $$;

CREATE TRIGGER trg_audit_immuable BEFORE UPDATE OR DELETE ON journal_audit
  FOR EACH ROW EXECUTE FUNCTION trg_journal_immuable();
CREATE TRIGGER trg_audit_no_truncate BEFORE TRUNCATE ON journal_audit
  FOR EACH STATEMENT EXECUTE FUNCTION trg_journal_immuable();

CREATE TRIGGER trg_admin_immuable BEFORE UPDATE OR DELETE ON journal_administration
  FOR EACH ROW EXECUTE FUNCTION trg_journal_immuable();
CREATE TRIGGER trg_admin_no_truncate BEFORE TRUNCATE ON journal_administration
  FOR EACH STATEMENT EXECUTE FUNCTION trg_journal_immuable();

CREATE TRIGGER trg_envoi_no_delete BEFORE DELETE ON envoi_devis
  FOR EACH ROW EXECUTE FUNCTION trg_journal_immuable();
CREATE TRIGGER trg_envoi_no_truncate BEFORE TRUNCATE ON envoi_devis
  FOR EACH STATEMENT EXECUTE FUNCTION trg_journal_immuable();

-- ---------------------------------------------------------------------
-- 4. FONCTIONS MÉTIER, AUTHENTIFICATION & BACK-OFFICE
-- ---------------------------------------------------------------------

-- 4.1 Validation atomique d'un devis (RG_01, RG_02, RG_04, RG_07, US-14/30)
-- SECURITY DEFINER uniquement pour incrémenter compteur_numerotation et écrire
-- dossier_devis.numero_base ; contrôle strictement app_entreprise_id().
CREATE OR REPLACE FUNCTION valider_devis(p_devis_id uuid) RETURNS devis
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_ent_id        uuid := app_entreprise_id();
  d               devis%ROWTYPE;
  v_date_emission date;
  v_date_validite date;
  v_annee         integer;
  v_seq           integer;
  v_num_base      varchar(50);
  v_num_complet   varchar(60);
  v_snapshot      jsonb;
BEGIN
  IF v_ent_id IS NULL THEN
    RAISE EXCEPTION 'Contexte app.entreprise_id manquant' USING ERRCODE = 'insufficient_privilege';
  END IF;

  SELECT * INTO d FROM devis
   WHERE id = p_devis_id AND entreprise_id = v_ent_id
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Devis introuvable';
  END IF;
  IF d.statut <> 'A_VALIDER' THEN
    RAISE EXCEPTION 'Le devis doit être A_VALIDER (statut actuel : %)', d.statut
      USING ERRCODE = 'check_violation';
  END IF;

  v_date_emission := COALESCE(d.date_emission, (now() AT TIME ZONE 'Europe/Paris')::date);
  v_date_validite := COALESCE(d.date_validite, v_date_emission + d.duree_validite_jours);
  v_annee         := extract(year FROM v_date_emission)::integer;

  -- Numérotation sans trou, attribuée une seule fois par dossier (RG_04)
  SELECT numero_base INTO v_num_base FROM dossier_devis
   WHERE id = d.dossier_id AND entreprise_id = v_ent_id
   FOR UPDATE;

  IF v_num_base IS NULL THEN
    INSERT INTO compteur_numerotation (entreprise_id, type_document, annee, derniere_valeur)
    VALUES (v_ent_id, 'DEVIS', v_annee, 1)
    ON CONFLICT (entreprise_id, type_document, annee)
    DO UPDATE SET derniere_valeur = compteur_numerotation.derniere_valeur + 1
    RETURNING derniere_valeur INTO v_seq;

    v_num_base := format('D-%s-%s', v_annee, lpad(v_seq::text, 3, '0'));
    UPDATE dossier_devis SET numero_base = v_num_base
     WHERE id = d.dossier_id AND entreprise_id = v_ent_id;
  END IF;

  v_num_complet := CASE WHEN d.numero_version > 1
                        THEN format('%s-V%s', v_num_base, d.numero_version)
                        ELSE v_num_base END;

  SELECT jsonb_build_object(
           'numero_devis', v_num_complet,
           'entreprise', jsonb_build_object(
             'nom_commercial', e.nom_commercial,
             'forme_juridique', e.forme_juridique,
             'capital_social', e.capital_social,
             'siret', e.siret,
             'immatriculation_registre', e.immatriculation_registre,
             'numero_tva_intracom', e.numero_tva_intracom,
             'adresse_siege', e.adresse_siege,
             'email_contact', e.email_contact,
             'telephone_contact', e.telephone_contact,
             'iban_rib', e.iban_rib,
             'logo_url', e.logo_url,
             'soumis_decennale', e.soumis_decennale,
             'decennale_assureur', e.decennale_assureur,
             'decennale_assureur_adresse', e.decennale_assureur_adresse,
             'decennale_numero', e.decennale_numero,
             'decennale_zone', e.decennale_zone,
             'regime_tva', e.regime_tva,
             'mention_tva_legale', CASE WHEN e.regime_tva = 'FRANCHISE_BASE'
                                        THEN 'TVA non applicable, art. 293 B du CGI' ELSE NULL END,
             'mediateur_consommation', e.mediateur_consommation),
           'client', jsonb_build_object(
             'nom_ou_raison_sociale', c.nom_ou_raison_sociale,
             'type_client', c.type_client,
             'siret', c.siret,
             'email', c.email,
             'telephone', c.telephone,
             'adresse_facturation', c.adresse_facturation),
           'chantier', CASE WHEN ch.id IS NULL THEN NULL
                            ELSE jsonb_build_object('libelle', ch.libelle, 'adresse_chantier', ch.adresse_chantier) END,
           'conditions_paiement', COALESCE(d.conditions_paiement, e.conditions_paiement_defaut),
           'penalites_retard', COALESCE(d.penalites_retard, e.penalites_retard_defaut),
           'mention_dechets', COALESCE(d.mention_dechets, e.mention_dechets_defaut),
           'fige_le', now())
    INTO v_snapshot
    FROM entreprise e
    LEFT JOIN client c    ON c.id  = d.client_id   AND c.entreprise_id  = v_ent_id
    LEFT JOIN chantier ch ON ch.id = d.chantier_id AND ch.entreprise_id = v_ent_id
   WHERE e.id = v_ent_id;

  UPDATE devis
     SET statut              = 'VALIDE',
         date_emission       = v_date_emission,
         date_validite       = v_date_validite,
         snapshot_legal      = v_snapshot,
         conditions_paiement = COALESCE(d.conditions_paiement, v_snapshot ->> 'conditions_paiement'),
         penalites_retard    = COALESCE(d.penalites_retard,    v_snapshot ->> 'penalites_retard'),
         mention_dechets     = COALESCE(d.mention_dechets,     v_snapshot ->> 'mention_dechets')
   WHERE id = p_devis_id AND entreprise_id = v_ent_id
   RETURNING * INTO d;

  RETURN d;
END $$;

-- 4.2 Création d'une nouvelle version (RG_05, US-19) depuis VALIDE, ENVOYE ou REFUSE
CREATE OR REPLACE FUNCTION creer_nouvelle_version(p_devis_id uuid) RETURNS devis
LANGUAGE plpgsql AS $$
DECLARE
  src     devis%ROWTYPE;
  nouveau devis%ROWTYPE;
  v_max   integer;
BEGIN
  SELECT * INTO src FROM devis WHERE id = p_devis_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Devis introuvable'; END IF;
  IF src.statut NOT IN ('VALIDE', 'ENVOYE', 'REFUSE') THEN
    RAISE EXCEPTION 'Seul un devis VALIDE, ENVOYE ou REFUSE peut être versionné (statut actuel : %)', src.statut
      USING ERRCODE = 'check_violation';
  END IF;

  PERFORM 1 FROM dossier_devis WHERE id = src.dossier_id FOR UPDATE;
  SELECT max(numero_version) INTO v_max FROM devis WHERE dossier_id = src.dossier_id;

  INSERT INTO devis (entreprise_id, dossier_id, numero_version, type_devis, devis_principal_id,
                     client_id, chantier_id, statut, mode_creation, objet, duree_validite_jours,
                     delai_intervention, conditions_paiement, penalites_retard, mention_dechets,
                     remise_globale_type, remise_globale_valeur,
                     total_ht, total_tva, total_ttc)
  VALUES (src.entreprise_id, src.dossier_id, v_max + 1, src.type_devis, src.devis_principal_id,
          src.client_id, src.chantier_id, 'BROUILLON', 'DUPLICATION', src.objet, src.duree_validite_jours,
          src.delai_intervention, src.conditions_paiement, src.penalites_retard, src.mention_dechets,
          src.remise_globale_type, src.remise_globale_valeur,
          src.total_ht, src.total_tva, src.total_ttc)
  RETURNING * INTO nouveau;

  INSERT INTO ligne_devis (entreprise_id, devis_id, prestation_catalogue_id, ordre, designation,
                           type_ligne, unite, quantite, prix_unitaire_ht, prix_a_renseigner, taux_tva,
                           remise_ligne_type, remise_ligne_valeur, faible_confiance_ia, total_ligne_ht)
  SELECT entreprise_id, nouveau.id, prestation_catalogue_id, ordre, designation,
         type_ligne, unite, quantite, prix_unitaire_ht, prix_a_renseigner, taux_tva,
         remise_ligne_type, remise_ligne_valeur, faible_confiance_ia, total_ligne_ht
    FROM ligne_devis WHERE devis_id = src.id;

  INSERT INTO devis_total_tva (devis_id, entreprise_id, taux_tva, base_ht, montant_tva)
  SELECT nouveau.id, entreprise_id, taux_tva, base_ht, montant_tva
    FROM devis_total_tva WHERE devis_id = src.id;

  RETURN nouveau;
END $$;

-- 4.3 Fonctions hors-tenant réservées EXCLUSIVEMENT au rôle auth_user
CREATE OR REPLACE FUNCTION creer_compte(
  p_email text,
  p_password_hash text,
  p_nom text DEFAULT NULL,
  p_prenom text DEFAULT NULL
) RETURNS TABLE (entreprise_id uuid, utilisateur_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_ent uuid; v_usr uuid;
BEGIN
  INSERT INTO entreprise DEFAULT VALUES RETURNING id INTO v_ent;
  INSERT INTO utilisateur (entreprise_id, nom, prenom, email, password_hash)
  VALUES (v_ent, p_nom, p_prenom, lower(btrim(p_email)), p_password_hash)
  RETURNING id INTO v_usr;
  RETURN QUERY SELECT v_ent, v_usr;
END $$;

CREATE OR REPLACE FUNCTION utilisateur_par_email(p_email text)
RETURNS TABLE (
  id uuid, entreprise_id uuid, password_hash varchar,
  email_verifie boolean, role varchar, statut_abonnement varchar
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT u.id, u.entreprise_id, u.password_hash, u.email_verifie, u.role, e.statut_abonnement
    FROM utilisateur u
    JOIN entreprise e ON e.id = u.entreprise_id
   WHERE lower(u.email) = lower(btrim(p_email))
     AND u.supprime_le IS NULL
$$;

CREATE OR REPLACE FUNCTION creer_jeton_auth(
  p_utilisateur_id uuid,
  p_type_jeton varchar,
  p_token_hash char(64),
  p_duree interval DEFAULT interval '24 hours'
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_ent uuid; v_id uuid;
BEGIN
  SELECT entreprise_id INTO v_ent FROM utilisateur
   WHERE id = p_utilisateur_id AND supprime_le IS NULL;
  IF NOT FOUND THEN RAISE EXCEPTION 'Utilisateur introuvable'; END IF;

  INSERT INTO jeton_authentification (entreprise_id, utilisateur_id, type_jeton, token_hash, expire_le)
  VALUES (v_ent, p_utilisateur_id, p_type_jeton, p_token_hash, now() + p_duree)
  RETURNING id INTO v_id;
  RETURN v_id;
END $$;

CREATE OR REPLACE FUNCTION consommer_jeton_auth(
  p_token_hash char(64),
  p_type_jeton varchar,
  p_nouveau_password_hash text DEFAULT NULL
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_j jeton_authentification%ROWTYPE;
BEGIN
  SELECT * INTO v_j FROM jeton_authentification
   WHERE token_hash = p_token_hash AND type_jeton = p_type_jeton
   FOR UPDATE;
  IF NOT FOUND OR v_j.consomme_le IS NOT NULL OR v_j.expire_le <= now() THEN
    RAISE EXCEPTION 'Jeton invalide ou expiré' USING ERRCODE = 'check_violation';
  END IF;

  UPDATE jeton_authentification SET consomme_le = now() WHERE id = v_j.id;

  IF p_type_jeton = 'VERIFICATION_EMAIL' THEN
    UPDATE utilisateur SET email_verifie = true WHERE id = v_j.utilisateur_id;
  ELSIF p_type_jeton = 'REINITIALISATION_MDP' THEN
    IF NULLIF(btrim(p_nouveau_password_hash), '') IS NULL THEN
      RAISE EXCEPTION 'Nouveau mot de passe requis';
    END IF;
    UPDATE utilisateur SET password_hash = p_nouveau_password_hash WHERE id = v_j.utilisateur_id;
  END IF;
  RETURN v_j.utilisateur_id;
END $$;

-- Consultation sécurisée d'un lien de partage PDF public (US-32)
CREATE OR REPLACE FUNCTION consulter_lien_partage(p_token_hash char(64))
RETURNS TABLE (devis_id uuid, pdf_url varchar, numero_devis text, expire_le timestamptz)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE v_p lien_partage_devis%ROWTYPE;
BEGIN
  SELECT * INTO v_p FROM lien_partage_devis
   WHERE token_hash = p_token_hash
     AND revoque_le IS NULL
     AND expire_le > now()
   FOR UPDATE;
  IF NOT FOUND THEN RETURN; END IF;

  UPDATE lien_partage_devis
     SET nb_consultations = nb_consultations + 1,
         derniere_consultation_le = now()
   WHERE id = v_p.id;

  RETURN QUERY
    SELECT d.id, d.pdf_url, d.snapshot_legal ->> 'numero_devis', v_p.expire_le
      FROM devis d
     WHERE d.id = v_p.devis_id AND d.entreprise_id = v_p.entreprise_id;
END $$;

-- 4.4 Clôture et anonymisation RGPD d'un compte (US-46, art. 17 RGPD vs art. L.123-22 C. com.)
-- Conserve les devis validés et journal_audit (obligation légale 10 ans) tout en purgeant
-- brouillons, vocaux, accès et PII du titulaire ; libère SIRET et email.
CREATE OR REPLACE FUNCTION cloturer_et_anonymiser_compte(
  p_entreprise_id uuid,
  p_acteur_id uuid DEFAULT NULL
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  PERFORM 1 FROM entreprise WHERE id = p_entreprise_id FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Entreprise introuvable'; END IF;

  -- 1. Purge immédiate des vocaux / transcriptions restants (objets S3 à supprimer en amont)
  UPDATE enregistrement_vocal
     SET fichier_audio_url = NULL,
         transcription_texte = NULL,
         audio_supprime_le = COALESCE(audio_supprime_le, now()),
         transcription_supprimee_le = COALESCE(transcription_supprimee_le, now())
   WHERE entreprise_id = p_entreprise_id;

  -- 2. Suppression physique des brouillons non validés et révocation des liens publics
  DELETE FROM devis WHERE entreprise_id = p_entreprise_id AND statut IN ('BROUILLON', 'A_VALIDER');
  UPDATE lien_partage_devis SET revoque_le = now()
   WHERE entreprise_id = p_entreprise_id AND revoque_le IS NULL;
  DELETE FROM jeton_authentification WHERE entreprise_id = p_entreprise_id;

  -- 3. Anonymisation des comptes utilisateurs (libère l'email pour réinscription)
  UPDATE utilisateur
     SET nom = NULL,
         prenom = NULL,
         email = format('deleted-%s@anonymized.local', id),
         password_hash = 'ANONYMIZED',
         supprime_le = now()
   WHERE entreprise_id = p_entreprise_id AND supprime_le IS NULL;

  -- 4. Clôture de l'entreprise (libère l'unicité SIRET via index partiel)
  UPDATE entreprise
     SET statut_abonnement = 'CLOTURE',
         cloture_le = now(),
         iban_rib = NULL,
         email_contact = NULL,
         telephone_contact = NULL,
         logo_url = NULL
   WHERE id = p_entreprise_id;

  -- 5. Traçabilité back-office conservée
  INSERT INTO journal_administration (entreprise_id, acteur_type, acteur_id, action, details)
  VALUES (p_entreprise_id,
          CASE WHEN p_acteur_id IS NULL THEN 'SYSTEME' ELSE 'EQUIPE' END,
          p_acteur_id, 'CLOTURE_ANONYMISATION_RGPD',
          jsonb_build_object('horodatage', now()));
END $$;

-- ---------------------------------------------------------------------
-- 5. ROW LEVEL SECURITY (RG_06) - FORCE RLS compatible DB managée
-- ---------------------------------------------------------------------

ALTER TABLE entreprise ENABLE ROW LEVEL SECURITY;
ALTER TABLE entreprise FORCE ROW LEVEL SECURITY;

CREATE POLICY isolation_tenant ON entreprise FOR ALL TO app_user
  USING (id = app_entreprise_id()) WITH CHECK (id = app_entreprise_id());
CREATE POLICY backoffice_access ON entreprise FOR ALL TO backoffice_user
  USING (true) WITH CHECK (true);

DO $$
DECLARE t text;
BEGIN
  -- Permet aux fonctions SECURITY DEFINER du rôle de migration d'opérer
  EXECUTE format('CREATE POLICY owner_access ON entreprise FOR ALL TO %I USING (true) WITH CHECK (true)', current_user);

  FOREACH t IN ARRAY ARRAY[
    'utilisateur', 'jeton_authentification', 'consentement_utilisateur',
    'client', 'chantier', 'prestation_catalogue', 'alias_prestation',
    'demande_source', 'enregistrement_vocal', 'saisie_ecrite', 'signalement_ia',
    'dossier_devis', 'compteur_numerotation', 'devis', 'devis_total_tva', 'ligne_devis',
    'lien_partage_devis', 'envoi_devis', 'piece_jointe_note', 'journal_audit']
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY isolation_tenant ON %I FOR ALL TO app_user USING (entreprise_id = app_entreprise_id()) WITH CHECK (entreprise_id = app_entreprise_id())', t);
    EXECUTE format(
      'CREATE POLICY backoffice_access ON %I FOR ALL TO backoffice_user USING (true) WITH CHECK (true)', t);
    EXECUTE format(
      'CREATE POLICY owner_access ON %I FOR ALL TO %I USING (true) WITH CHECK (true)', t, current_user);
  END LOOP;
END $$;

-- ---------------------------------------------------------------------
-- 6. MATRICE DE DROITS (Principe du moindre privilège)
-- ---------------------------------------------------------------------

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO app_user, auth_user, backoffice_user;

-- 6.1 Droits app_user
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_user;

-- Interdiction de suppression physique sur les référentiels et l'audit
REVOKE DELETE ON entreprise, utilisateur, consentement_utilisateur,
                 client, chantier, prestation_catalogue,
                 dossier_devis, compteur_numerotation,
                 envoi_devis, journal_audit FROM app_user;

-- Interdiction d'écrire/modifier directement les tables critiques
REVOKE INSERT, UPDATE ON compteur_numerotation FROM app_user;
REVOKE INSERT, UPDATE, TRUNCATE ON journal_audit FROM app_user;
REVOKE UPDATE ON dossier_devis FROM app_user;          -- numero_base géré par valider_devis()
REVOKE ALL ON journal_administration FROM app_user;    -- back-office uniquement
REVOKE ALL ON jeton_authentification FROM app_user;    -- auth_user uniquement

-- Restriction d'UPDATE par colonnes sur entreprise (protège statut_abonnement et cloture_le)
REVOKE UPDATE ON entreprise FROM app_user;
GRANT UPDATE (
  nom_commercial, forme_juridique, capital_social, siret, immatriculation_registre,
  numero_tva_intracom, adresse_siege, email_contact, telephone_contact, iban_rib, logo_url,
  soumis_decennale, decennale_assureur, decennale_assureur_adresse, decennale_numero, decennale_zone,
  regime_tva, taux_tva_defaut, conditions_paiement_defaut, penalites_retard_defaut,
  mention_dechets_defaut, mediateur_consommation
) ON entreprise TO app_user;

-- Restriction d'UPDATE par colonnes sur utilisateur (protège role, email_verifie, supprime_le)
REVOKE UPDATE ON utilisateur FROM app_user;
GRANT UPDATE (nom, prenom, password_hash) ON utilisateur TO app_user;

-- Restriction d'UPDATE sur consentement_utilisateur (révocation uniquement)
REVOKE UPDATE ON consentement_utilisateur FROM app_user;
GRANT UPDATE (revoque_le) ON consentement_utilisateur TO app_user;

-- Restriction d'UPDATE sur envoi_devis (suivi statut asynchrone uniquement)
REVOKE UPDATE ON envoi_devis FROM app_user;
GRANT UPDATE (statut_envoi, erreur_detail) ON envoi_devis TO app_user;

-- 6.2 Droits backoffice_user
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO backoffice_user;
REVOKE UPDATE, DELETE, TRUNCATE ON journal_audit, journal_administration FROM backoffice_user;

-- 6.3 Droits sur les fonctions
REVOKE ALL ON FUNCTION valider_devis(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION creer_nouvelle_version(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION creer_compte(text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION utilisateur_par_email(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION creer_jeton_auth(uuid, varchar, char, interval) FROM PUBLIC;
REVOKE ALL ON FUNCTION consommer_jeton_auth(char, varchar, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION consulter_lien_partage(char) FROM PUBLIC;
REVOKE ALL ON FUNCTION cloturer_et_anonymiser_compte(uuid, uuid) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION valider_devis(uuid) TO app_user;
GRANT EXECUTE ON FUNCTION creer_nouvelle_version(uuid) TO app_user;

GRANT EXECUTE ON FUNCTION creer_compte(text, text, text, text) TO auth_user;
GRANT EXECUTE ON FUNCTION utilisateur_par_email(text) TO auth_user;
GRANT EXECUTE ON FUNCTION creer_jeton_auth(uuid, varchar, char, interval) TO auth_user;
GRANT EXECUTE ON FUNCTION consommer_jeton_auth(char, varchar, text) TO auth_user;
GRANT EXECUTE ON FUNCTION consulter_lien_partage(char) TO auth_user;

GRANT EXECUTE ON FUNCTION cloturer_et_anonymiser_compte(uuid, uuid) TO backoffice_user;


-- =====================================================================
-- 7. JOB DE PURGE DES AUDIOS ET TRANSCRIPTIONS (US-45, RGPD)
-- Exécuté périodiquement sous le rôle backoffice_user.
-- Couvre : devis validés, devis archivés, brouillons supprimés (orphelins),
-- demandes en ERREUR, et vocaux ayant dépassé date_suppression_prevue.
-- =====================================================================
-- 1) Sélectionner le lot à purger :
--    SELECT v.id, v.fichier_audio_url
--      FROM enregistrement_vocal v
--      JOIN demande_source ds ON ds.id = v.id
--      LEFT JOIN devis d ON d.demande_source_id = v.id
--     WHERE (v.audio_supprime_le IS NULL OR v.transcription_supprimee_le IS NULL)
--       AND (
--             (d.id IS NOT NULL AND (d.statut NOT IN ('BROUILLON', 'A_VALIDER') OR d.archive_le IS NOT NULL))
--          OR (d.id IS NULL AND ds.statut IN ('PRET', 'ERREUR'))
--          OR v.date_suppression_prevue <= now()
--       )
--     ORDER BY v.date_suppression_prevue ASC
--     LIMIT 100;
-- 2) Si v.fichier_audio_url IS NOT NULL : supprimer l'objet S3 correspondant ;
-- 3) Confirmer la purge en base :
--    UPDATE enregistrement_vocal
--       SET fichier_audio_url = NULL,
--           transcription_texte = NULL,
--           audio_supprime_le = COALESCE(audio_supprime_le, now()),
--           transcription_supprimee_le = COALESCE(transcription_supprimee_le, now())
--     WHERE id = $1;
