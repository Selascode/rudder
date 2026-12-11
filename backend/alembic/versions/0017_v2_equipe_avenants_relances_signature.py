# ruff: noqa: E501  (script SQL embarqué)
"""V2 tranche 1 : Équipe multi-utilisateurs (US-03), avenants (US-22), relances auto (US-37)
et signature électronique simple eIDAS (US-38).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-11
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UPGRADE_SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. US-03 : Multi-utilisateurs (invitations collaborateur & gestion des rôles)
-- ---------------------------------------------------------------------------
ALTER TABLE jeton_authentification DROP CONSTRAINT IF EXISTS ck_jeton_type;
ALTER TABLE jeton_authentification
  ADD CONSTRAINT ck_jeton_type CHECK (
    type_jeton IN ('VERIFICATION_EMAIL', 'REINITIALISATION_MDP', 'INVITATION_COLLABORATEUR')
  );

CREATE OR REPLACE FUNCTION inviter_collaborateur(
  p_email varchar,
  p_nom varchar,
  p_prenom varchar,
  p_role varchar,
  p_token_hash char(64),
  p_expire_le timestamptz
) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_ent_id    uuid := app_entreprise_id();
  v_actor_id  uuid := app_utilisateur_id();
  v_role      varchar(20);
  v_uid       uuid;
BEGIN
  IF v_ent_id IS NULL OR v_actor_id IS NULL THEN
    RAISE EXCEPTION 'Contexte tenant requis' USING ERRCODE = 'insufficient_privilege';
  END IF;
  SELECT role INTO v_role FROM utilisateur
   WHERE id = v_actor_id AND entreprise_id = v_ent_id AND supprime_le IS NULL;
  IF NOT FOUND OR v_role <> 'PROPRIETAIRE' THEN
    RAISE EXCEPTION 'Action réservée au propriétaire' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF p_role NOT IN ('PROPRIETAIRE', 'COLLABORATEUR') THEN
    RAISE EXCEPTION 'Rôle invalide' USING ERRCODE = 'check_violation';
  END IF;

  INSERT INTO utilisateur (entreprise_id, nom, prenom, email, password_hash, email_verifie, role)
  VALUES (v_ent_id, NULLIF(btrim(p_nom), ''), NULLIF(btrim(p_prenom), ''), lower(btrim(p_email)),
          'INVITATION_EN_ATTENTE', false, p_role)
  RETURNING id INTO v_uid;

  INSERT INTO jeton_authentification (entreprise_id, utilisateur_id, type_jeton, token_hash, expire_le)
  VALUES (v_ent_id, v_uid, 'INVITATION_COLLABORATEUR', p_token_hash, p_expire_le);

  RETURN v_uid;
END $$;

CREATE OR REPLACE FUNCTION modifier_role_utilisateur(
  p_utilisateur_id uuid,
  p_role varchar
) RETURNS utilisateur
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_ent_id    uuid := app_entreprise_id();
  v_actor_id  uuid := app_utilisateur_id();
  v_role      varchar(20);
  v_cible     utilisateur%ROWTYPE;
BEGIN
  IF v_ent_id IS NULL OR v_actor_id IS NULL THEN
    RAISE EXCEPTION 'Contexte tenant requis' USING ERRCODE = 'insufficient_privilege';
  END IF;
  SELECT role INTO v_role FROM utilisateur
   WHERE id = v_actor_id AND entreprise_id = v_ent_id AND supprime_le IS NULL;
  IF NOT FOUND OR v_role <> 'PROPRIETAIRE' THEN
    RAISE EXCEPTION 'Action réservée au propriétaire' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF p_role NOT IN ('PROPRIETAIRE', 'COLLABORATEUR') THEN
    RAISE EXCEPTION 'Rôle invalide' USING ERRCODE = 'check_violation';
  END IF;

  SELECT * INTO v_cible FROM utilisateur
   WHERE id = p_utilisateur_id AND entreprise_id = v_ent_id AND supprime_le IS NULL
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Membre introuvable' USING ERRCODE = 'no_data_found';
  END IF;

  IF v_cible.role = 'PROPRIETAIRE' AND p_role <> 'PROPRIETAIRE' THEN
    IF NOT EXISTS (
      SELECT 1 FROM utilisateur
       WHERE entreprise_id = v_ent_id AND id <> p_utilisateur_id
         AND role = 'PROPRIETAIRE' AND supprime_le IS NULL AND email_verifie = true
    ) THEN
      RAISE EXCEPTION 'Impossible de rétrograder le dernier propriétaire actif'
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;

  UPDATE utilisateur SET role = p_role WHERE id = v_cible.id RETURNING * INTO v_cible;
  RETURN v_cible;
END $$;

CREATE OR REPLACE FUNCTION revoquer_collaborateur(p_utilisateur_id uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_ent_id    uuid := app_entreprise_id();
  v_actor_id  uuid := app_utilisateur_id();
  v_role      varchar(20);
  v_cible     utilisateur%ROWTYPE;
BEGIN
  IF v_ent_id IS NULL OR v_actor_id IS NULL THEN
    RAISE EXCEPTION 'Contexte tenant requis' USING ERRCODE = 'insufficient_privilege';
  END IF;
  SELECT role INTO v_role FROM utilisateur
   WHERE id = v_actor_id AND entreprise_id = v_ent_id AND supprime_le IS NULL;
  IF NOT FOUND OR v_role <> 'PROPRIETAIRE' THEN
    RAISE EXCEPTION 'Action réservée au propriétaire' USING ERRCODE = 'insufficient_privilege';
  END IF;

  SELECT * INTO v_cible FROM utilisateur
   WHERE id = p_utilisateur_id AND entreprise_id = v_ent_id AND supprime_le IS NULL
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Membre introuvable' USING ERRCODE = 'no_data_found';
  END IF;

  IF v_cible.role = 'PROPRIETAIRE' THEN
    IF NOT EXISTS (
      SELECT 1 FROM utilisateur
       WHERE entreprise_id = v_ent_id AND id <> p_utilisateur_id
         AND role = 'PROPRIETAIRE' AND supprime_le IS NULL AND email_verifie = true
    ) THEN
      RAISE EXCEPTION 'Impossible de retirer le dernier propriétaire actif'
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;

  UPDATE utilisateur SET supprime_le = now() WHERE id = v_cible.id;
  UPDATE session_auth SET revoque_le = now() WHERE utilisateur_id = v_cible.id AND revoque_le IS NULL;
  DELETE FROM jeton_authentification WHERE utilisateur_id = v_cible.id AND consomme_le IS NULL;
END $$;

CREATE OR REPLACE FUNCTION accepter_invitation_collaborateur(
  p_token_hash char(64),
  p_password_hash varchar
) RETURNS TABLE (
  utilisateur_id uuid,
  entreprise_id uuid,
  email varchar,
  role varchar
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_j jeton_authentification%ROWTYPE;
  v_u utilisateur%ROWTYPE;
BEGIN
  IF NULLIF(btrim(p_password_hash), '') IS NULL THEN
    RAISE EXCEPTION 'Mot de passe requis' USING ERRCODE = 'check_violation';
  END IF;

  SELECT * INTO v_j FROM jeton_authentification
   WHERE token_hash = p_token_hash AND type_jeton = 'INVITATION_COLLABORATEUR'
   FOR UPDATE;
  IF NOT FOUND OR v_j.consomme_le IS NOT NULL OR v_j.expire_le <= now() THEN
    RAISE EXCEPTION 'Invitation invalide ou expirée' USING ERRCODE = 'check_violation';
  END IF;

  SELECT * INTO v_u FROM utilisateur
   WHERE id = v_j.utilisateur_id AND supprime_le IS NULL
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Invitation invalide ou expirée' USING ERRCODE = 'check_violation';
  END IF;

  UPDATE jeton_authentification SET consomme_le = now() WHERE id = v_j.id;
  UPDATE utilisateur
     SET password_hash = p_password_hash,
         email_verifie = true
   WHERE id = v_u.id
   RETURNING * INTO v_u;

  RETURN QUERY SELECT v_u.id, v_u.entreprise_id, v_u.email, v_u.role;
END $$;

REVOKE ALL ON FUNCTION inviter_collaborateur(varchar, varchar, varchar, varchar, char(64), timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION inviter_collaborateur(varchar, varchar, varchar, varchar, char(64), timestamptz) TO app_user;
REVOKE ALL ON FUNCTION modifier_role_utilisateur(uuid, varchar) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION modifier_role_utilisateur(uuid, varchar) TO app_user;
REVOKE ALL ON FUNCTION revoquer_collaborateur(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION revoquer_collaborateur(uuid) TO app_user;
REVOKE ALL ON FUNCTION accepter_invitation_collaborateur(char(64), varchar) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION accepter_invitation_collaborateur(char(64), varchar) TO auth_user;

-- ---------------------------------------------------------------------------
-- 2. US-22 : Avenants dans valider_devis()
-- ---------------------------------------------------------------------------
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
  v_num_principal varchar(60);
  v_acompte_pct   numeric(5,2);
  v_acompte_ttc   numeric(12,2);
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

  IF d.type_devis = 'AVENANT' AND d.devis_principal_id IS NOT NULL THEN
    SELECT COALESCE(dp.snapshot_legal ->> 'numero_devis', dd.numero_base)
      INTO v_num_principal
      FROM devis dp
      JOIN dossier_devis dd ON dd.id = dp.dossier_id
     WHERE dp.id = d.devis_principal_id AND dp.entreprise_id = v_ent_id;
  END IF;

  SELECT COALESCE(d.acompte_pourcentage, e.acompte_pourcentage_defaut)
    INTO v_acompte_pct
    FROM entreprise e WHERE e.id = v_ent_id;

  IF v_acompte_pct IS NOT NULL AND v_acompte_pct > 0 THEN
    v_acompte_ttc := round((d.total_ttc * v_acompte_pct) / 100.0, 2);
  ELSE
    v_acompte_pct := NULL;
    v_acompte_ttc := NULL;
  END IF;

  SELECT jsonb_build_object(
           'numero_devis', v_num_complet,
           'type_devis', d.type_devis,
           'numero_devis_principal', v_num_principal,
           'entreprise', jsonb_build_object(
             'nom_commercial', e.nom_commercial,
             'forme_juridique', e.forme_juridique,
             'capital_social', e.capital_social,
             'siret', e.siret,
             'immatriculation_registre', e.immatriculation_registre,
             'code_ape', e.code_ape,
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
             'decennale_date_validite', e.decennale_date_validite,
             'autres_assurances', e.autres_assurances,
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
           'acompte_pourcentage', v_acompte_pct,
           'montant_acompte_ttc', v_acompte_ttc,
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
         acompte_pourcentage = v_acompte_pct,
         montant_acompte_ttc = v_acompte_ttc,
         snapshot_legal      = v_snapshot,
         conditions_paiement = COALESCE(d.conditions_paiement, v_snapshot ->> 'conditions_paiement'),
         penalites_retard    = COALESCE(d.penalites_retard,    v_snapshot ->> 'penalites_retard'),
         mention_dechets     = COALESCE(d.mention_dechets,     v_snapshot ->> 'mention_dechets')
   WHERE id = p_devis_id AND entreprise_id = v_ent_id
   RETURNING * INTO d;

  RETURN d;
END $$;

-- ---------------------------------------------------------------------------
-- 3. US-37 : Relances automatiques et manuelles des devis
-- ---------------------------------------------------------------------------
ALTER TABLE entreprise
  ADD COLUMN IF NOT EXISTS relances_auto_actives boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS relances_delais_jours integer[] NOT NULL DEFAULT ARRAY[3, 7, 14],
  ADD COLUMN IF NOT EXISTS relances_max integer NOT NULL DEFAULT 3,
  ADD COLUMN IF NOT EXISTS relances_message_defaut text;

ALTER TABLE entreprise DROP CONSTRAINT IF EXISTS ck_entreprise_relances_max;
ALTER TABLE entreprise
  ADD CONSTRAINT ck_entreprise_relances_max CHECK (relances_max BETWEEN 1 AND 10);

GRANT UPDATE (relances_auto_actives, relances_delais_jours, relances_max, relances_message_defaut)
  ON entreprise TO app_user;

ALTER TABLE devis
  ADD COLUMN IF NOT EXISTS relances_actives boolean NOT NULL DEFAULT true,
  ADD COLUMN IF NOT EXISTS relances_delais_jours integer[];

CREATE TABLE relance_devis (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  entreprise_id        uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  devis_id             uuid NOT NULL,
  numero_relance       integer NOT NULL CHECK (numero_relance >= 1),
  canal                varchar(20) NOT NULL DEFAULT 'EMAIL' CHECK (canal IN ('EMAIL')),
  destinataire_email   varchar(255) NOT NULL,
  statut               varchar(20) NOT NULL CHECK (statut IN ('PLANIFIEE', 'ENVOYEE', 'ECHEC', 'ANNULEE')),
  declenchee_par       varchar(10) NOT NULL DEFAULT 'AUTO' CHECK (declenchee_par IN ('AUTO', 'MANUEL')),
  planifiee_le         timestamptz NOT NULL DEFAULT now(),
  envoyee_le           timestamptz,
  message_personnalise text,
  erreur               text,
  created_at           timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_relance_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id) ON DELETE CASCADE
);

CREATE INDEX ix_relance_devis_devis ON relance_devis (devis_id, created_at DESC);
CREATE INDEX ix_relance_devis_ent ON relance_devis (entreprise_id, statut);

ALTER TABLE relance_devis ENABLE ROW LEVEL SECURITY;
ALTER TABLE relance_devis FORCE ROW LEVEL SECURITY;
CREATE POLICY isolation_tenant ON relance_devis FOR ALL TO app_user
  USING (entreprise_id = app_entreprise_id()) WITH CHECK (entreprise_id = app_entreprise_id());
DO $$
BEGIN
  EXECUTE format(
    'CREATE POLICY owner_access ON relance_devis FOR ALL TO %I USING (true) WITH CHECK (true)',
    current_user
  );
END $$;
GRANT SELECT, INSERT, UPDATE ON relance_devis TO app_user;

CREATE OR REPLACE FUNCTION reclamer_relances_dues(p_limite integer DEFAULT 50)
RETURNS TABLE (
  entreprise_id uuid,
  devis_id uuid,
  numero_relance integer
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  WITH candidats AS (
    SELECT d.entreprise_id,
           d.id AS devis_id,
           COALESCE(d.relances_delais_jours, e.relances_delais_jours) AS delais,
           e.relances_max,
           d.envoye_le,
           (
             SELECT count(*)::integer FROM relance_devis r
              WHERE r.devis_id = d.id AND r.statut IN ('PLANIFIEE', 'ENVOYEE')
           ) AS nb_faites
      FROM devis d
      JOIN entreprise e ON e.id = d.entreprise_id
      JOIN client c ON c.id = d.client_id AND c.entreprise_id = d.entreprise_id
     WHERE d.statut = 'ENVOYE'
       AND d.archive_le IS NULL
       AND d.relances_actives = true
       AND d.envoye_le IS NOT NULL
       AND (d.date_validite IS NULL OR d.date_validite >= (now() AT TIME ZONE 'Europe/Paris')::date)
       AND e.cloture_le IS NULL
       AND e.statut_abonnement IN ('ACTIF', 'ESSAI')
       AND e.relances_auto_actives = true
       AND NULLIF(btrim(c.email), '') IS NOT NULL
  )
  SELECT c.entreprise_id,
         c.devis_id,
         (c.nb_faites + 1) AS numero_relance
    FROM candidats c
   WHERE c.nb_faites < LEAST(c.relances_max, COALESCE(cardinality(c.delais), 0))
     AND c.delais[c.nb_faites + 1] IS NOT NULL
     AND now() >= c.envoye_le + make_interval(days => c.delais[c.nb_faites + 1])
   ORDER BY c.envoye_le ASC
   LIMIT GREATEST(1, LEAST(p_limite, 200))
$$;

REVOKE ALL ON FUNCTION reclamer_relances_dues(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION reclamer_relances_dues(integer) TO app_user;

-- ---------------------------------------------------------------------------
-- 4. US-38 : Signature électronique simple (SES eIDAS) + OTP Email / SMS
-- ---------------------------------------------------------------------------
CREATE TABLE signature_otp (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  entreprise_id       uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  devis_id            uuid NOT NULL,
  lien_partage_id     uuid NOT NULL REFERENCES lien_partage_devis(id) ON DELETE CASCADE,
  canal               varchar(10) NOT NULL CHECK (canal IN ('EMAIL', 'SMS')),
  destinataire_masque varchar(120) NOT NULL,
  code_hash           char(64) NOT NULL,
  tentatives          integer NOT NULL DEFAULT 0 CHECK (tentatives >= 0),
  expire_le           timestamptz NOT NULL,
  verifie_le          timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_sig_otp_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id) ON DELETE CASCADE
);

CREATE INDEX ix_sig_otp_lien ON signature_otp (lien_partage_id, created_at DESC);

ALTER TABLE signature_otp ENABLE ROW LEVEL SECURITY;
ALTER TABLE signature_otp FORCE ROW LEVEL SECURITY;
CREATE POLICY isolation_tenant ON signature_otp FOR ALL TO app_user
  USING (entreprise_id = app_entreprise_id()) WITH CHECK (entreprise_id = app_entreprise_id());
DO $$
BEGIN
  EXECUTE format(
    'CREATE POLICY owner_access ON signature_otp FOR ALL TO %I USING (true) WITH CHECK (true)',
    current_user
  );
END $$;
GRANT SELECT ON signature_otp TO app_user;

CREATE TABLE signature_devis (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  entreprise_id        uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  devis_id             uuid NOT NULL UNIQUE,
  signataire_nom       varchar(200) NOT NULL,
  signataire_email     varchar(255),
  signataire_telephone varchar(40),
  canal_otp            varchar(10) NOT NULL CHECK (canal_otp IN ('EMAIL', 'SMS')),
  otp_verifie_le       timestamptz NOT NULL,
  signature_png_b64    text NOT NULL,
  hash_pdf_original    char(64) NOT NULL,
  hash_pdf_signe       char(64),
  pdf_signe_url        varchar(512),
  ip_hash              char(64) NOT NULL,
  user_agent           text,
  mention_accord       text NOT NULL,
  signe_le             timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_sig_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id) ON DELETE CASCADE
);

ALTER TABLE signature_devis ENABLE ROW LEVEL SECURITY;
ALTER TABLE signature_devis FORCE ROW LEVEL SECURITY;
CREATE POLICY isolation_tenant ON signature_devis FOR ALL TO app_user
  USING (entreprise_id = app_entreprise_id()) WITH CHECK (entreprise_id = app_entreprise_id());
DO $$
BEGIN
  EXECUTE format(
    'CREATE POLICY owner_access ON signature_devis FOR ALL TO %I USING (true) WITH CHECK (true)',
    current_user
  );
END $$;
GRANT SELECT ON signature_devis TO app_user;

CREATE OR REPLACE FUNCTION _masquer_email(p_val text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN p_val IS NULL OR position('@' in p_val) <= 1 THEN NULL
    ELSE left(split_part(p_val, '@', 1), 2) || '***@' || split_part(p_val, '@', 2)
  END
$$;

CREATE OR REPLACE FUNCTION _masquer_telephone(p_val text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN p_val IS NULL OR length(btrim(p_val)) < 4 THEN NULL
    ELSE repeat('*', GREATEST(2, length(btrim(p_val)) - 2)) || right(btrim(p_val), 2)
  END
$$;

DROP FUNCTION IF EXISTS info_lien_partage(char(64));
CREATE FUNCTION info_lien_partage(p_token_hash char(64))
RETURNS TABLE (
  devis_id uuid,
  numero_devis text,
  objet text,
  statut text,
  total_ttc numeric(12,2),
  acompte_pourcentage numeric(5,2),
  montant_acompte_ttc numeric(12,2),
  date_emission date,
  date_validite date,
  reponse_client_le timestamptz,
  motif_refus text,
  entreprise_nom text,
  client_nom text,
  expire_le timestamptz,
  signe_le timestamptz,
  signataire_nom text,
  pdf_signe_disponible boolean,
  client_email_masque text,
  client_telephone_masque text,
  type_devis text,
  numero_devis_principal text
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_p lien_partage_devis%ROWTYPE;
BEGIN
  SELECT * INTO v_p FROM lien_partage_devis
   WHERE token_hash = p_token_hash
     AND revoque_le IS NULL
     AND lien_partage_devis.expire_le > now();
  IF NOT FOUND THEN
    RETURN;
  END IF;

  RETURN QUERY
  SELECT d.id,
         (d.snapshot_legal ->> 'numero_devis')::text,
         d.objet::text,
         d.statut::text,
         d.total_ttc,
         d.acompte_pourcentage,
         d.montant_acompte_ttc,
         d.date_emission,
         d.date_validite,
         d.reponse_client_le,
         d.motif_refus,
         (d.snapshot_legal -> 'entreprise' ->> 'nom_commercial')::text,
         (d.snapshot_legal -> 'client' ->> 'nom_ou_raison_sociale')::text,
         v_p.expire_le,
         sg.signe_le,
         sg.signataire_nom::text,
         (sg.pdf_signe_url IS NOT NULL),
         _masquer_email(d.snapshot_legal -> 'client' ->> 'email'),
         _masquer_telephone(d.snapshot_legal -> 'client' ->> 'telephone'),
         d.type_devis::text,
         (d.snapshot_legal ->> 'numero_devis_principal')::text
    FROM devis d
    LEFT JOIN signature_devis sg ON sg.devis_id = d.id
   WHERE d.id = v_p.devis_id AND d.archive_le IS NULL;
END $$;

CREATE OR REPLACE FUNCTION creer_otp_signature(
  p_token_hash char(64),
  p_canal varchar(10),
  p_code_hash char(64),
  p_expire_le timestamptz
)
RETURNS TABLE (
  otp_id uuid,
  destinataire_reel text,
  destinataire_masque text,
  numero_devis text,
  entreprise_nom text
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_p   lien_partage_devis%ROWTYPE;
  v_d   devis%ROWTYPE;
  v_dst text;
  v_msk text;
  v_oid uuid;
BEGIN
  IF p_canal NOT IN ('EMAIL', 'SMS') THEN
    RAISE EXCEPTION 'Canal OTP invalide' USING ERRCODE = 'check_violation';
  END IF;

  SELECT * INTO v_p FROM lien_partage_devis
   WHERE token_hash = p_token_hash
     AND revoque_le IS NULL
     AND lien_partage_devis.expire_le > now();
  IF NOT FOUND THEN
    RETURN;
  END IF;

  SELECT * INTO v_d FROM devis WHERE id = v_p.devis_id FOR UPDATE;
  IF NOT FOUND OR v_d.archive_le IS NOT NULL THEN
    RETURN;
  END IF;
  IF v_d.statut <> 'ENVOYE' THEN
    RAISE EXCEPTION 'Ce devis a déjà reçu une réponse.' USING ERRCODE = 'check_violation';
  END IF;

  IF p_canal = 'EMAIL' THEN
    v_dst := NULLIF(btrim(v_d.snapshot_legal -> 'client' ->> 'email'), '');
    v_msk := _masquer_email(v_dst);
  ELSE
    v_dst := NULLIF(btrim(v_d.snapshot_legal -> 'client' ->> 'telephone'), '');
    v_msk := _masquer_telephone(v_dst);
  END IF;

  IF v_dst IS NULL THEN
    RAISE EXCEPTION 'Coordonnée client indisponible pour ce canal OTP.' USING ERRCODE = 'check_violation';
  END IF;

  INSERT INTO signature_otp (entreprise_id, devis_id, lien_partage_id, canal, destinataire_masque, code_hash, expire_le)
  VALUES (v_d.entreprise_id, v_d.id, v_p.id, p_canal, v_msk, p_code_hash, p_expire_le)
  RETURNING id INTO v_oid;

  RETURN QUERY
  SELECT v_oid,
         v_dst,
         v_msk,
         (v_d.snapshot_legal ->> 'numero_devis')::text,
         (v_d.snapshot_legal -> 'entreprise' ->> 'nom_commercial')::text;
END $$;

CREATE OR REPLACE FUNCTION valider_otp_et_signer_devis(
  p_token_hash char(64),
  p_code_hash char(64),
  p_signataire_nom text,
  p_signature_png_b64 text,
  p_hash_pdf_original char(64),
  p_ip_hash char(64),
  p_user_agent text,
  p_mention_accord text
)
RETURNS TABLE (
  signature_id uuid,
  devis_id uuid,
  entreprise_id uuid,
  pdf_url varchar,
  numero_devis text,
  client_email text,
  entreprise_email text,
  entreprise_nom text,
  signe_le timestamptz,
  canal_otp text,
  otp_verifie_le timestamptz
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_p   lien_partage_devis%ROWTYPE;
  v_d   devis%ROWTYPE;
  v_otp signature_otp%ROWTYPE;
  v_sig signature_devis%ROWTYPE;
  v_now timestamptz := now();
BEGIN
  SELECT * INTO v_p FROM lien_partage_devis
   WHERE token_hash = p_token_hash
     AND revoque_le IS NULL
     AND lien_partage_devis.expire_le > v_now;
  IF NOT FOUND THEN
    RETURN;
  END IF;

  SELECT * INTO v_d FROM devis WHERE id = v_p.devis_id FOR UPDATE;
  IF NOT FOUND OR v_d.archive_le IS NOT NULL THEN
    RETURN;
  END IF;
  IF v_d.statut <> 'ENVOYE' THEN
    RAISE EXCEPTION 'Ce devis a déjà reçu une réponse.' USING ERRCODE = 'check_violation';
  END IF;

  SELECT * INTO v_otp FROM signature_otp
   WHERE lien_partage_id = v_p.id AND verifie_le IS NULL
   ORDER BY created_at DESC LIMIT 1
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Demandez d''abord un code de vérification.' USING ERRCODE = 'check_violation';
  END IF;

  IF v_otp.expire_le <= v_now THEN
    RAISE EXCEPTION 'Code de vérification expiré. Demandez un nouveau code.' USING ERRCODE = 'check_violation';
  END IF;
  IF v_otp.tentatives >= 5 THEN
    RAISE EXCEPTION 'Trop de tentatives. Demandez un nouveau code.' USING ERRCODE = 'check_violation';
  END IF;

  IF v_otp.code_hash <> p_code_hash THEN
    UPDATE signature_otp SET tentatives = tentatives + 1 WHERE id = v_otp.id;
    RAISE EXCEPTION 'Code de vérification incorrect.' USING ERRCODE = 'check_violation';
  END IF;

  UPDATE signature_otp SET verifie_le = v_now WHERE id = v_otp.id;

  INSERT INTO signature_devis (
    entreprise_id, devis_id, signataire_nom, signataire_email, signataire_telephone,
    canal_otp, otp_verifie_le, signature_png_b64, hash_pdf_original,
    ip_hash, user_agent, mention_accord, signe_le
  )
  VALUES (
    v_d.entreprise_id,
    v_d.id,
    btrim(p_signataire_nom),
    NULLIF(btrim(v_d.snapshot_legal -> 'client' ->> 'email'), ''),
    NULLIF(btrim(v_d.snapshot_legal -> 'client' ->> 'telephone'), ''),
    v_otp.canal,
    v_now,
    p_signature_png_b64,
    p_hash_pdf_original,
    p_ip_hash,
    NULLIF(btrim(p_user_agent), ''),
    btrim(p_mention_accord),
    v_now
  )
  RETURNING * INTO v_sig;

  UPDATE devis SET statut = 'ACCEPTE', motif_refus = NULL WHERE id = v_d.id RETURNING * INTO v_d;

  RETURN QUERY
  SELECT v_sig.id,
         v_d.id,
         v_d.entreprise_id,
         v_d.pdf_url,
         (v_d.snapshot_legal ->> 'numero_devis')::text,
         (v_d.snapshot_legal -> 'client' ->> 'email')::text,
         (v_d.snapshot_legal -> 'entreprise' ->> 'email_contact')::text,
         (v_d.snapshot_legal -> 'entreprise' ->> 'nom_commercial')::text,
         v_sig.signe_le,
         v_sig.canal_otp::text,
         v_sig.otp_verifie_le;
END $$;

CREATE OR REPLACE FUNCTION enregistrer_pdf_signe_public(
  p_token_hash char(64),
  p_pdf_signe_url varchar(512),
  p_hash_pdf_signe char(64)
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_p lien_partage_devis%ROWTYPE;
BEGIN
  SELECT * INTO v_p FROM lien_partage_devis WHERE token_hash = p_token_hash;
  IF NOT FOUND THEN RETURN; END IF;
  UPDATE signature_devis
     SET pdf_signe_url = p_pdf_signe_url,
         hash_pdf_signe = p_hash_pdf_signe
   WHERE devis_id = v_p.devis_id;
END $$;

CREATE OR REPLACE FUNCTION consulter_pdf_signe_public(p_token_hash char(64))
RETURNS TABLE (devis_id uuid, numero_devis text, pdf_signe_url varchar)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_p lien_partage_devis%ROWTYPE;
BEGIN
  SELECT * INTO v_p FROM lien_partage_devis
   WHERE token_hash = p_token_hash AND revoque_le IS NULL AND lien_partage_devis.expire_le > now();
  IF NOT FOUND THEN RETURN; END IF;
  RETURN QUERY
  SELECT d.id, (d.snapshot_legal ->> 'numero_devis')::text, sg.pdf_signe_url
    FROM devis d
    JOIN signature_devis sg ON sg.devis_id = d.id
   WHERE d.id = v_p.devis_id AND d.archive_le IS NULL AND sg.pdf_signe_url IS NOT NULL;
END $$;

REVOKE ALL ON FUNCTION info_lien_partage(char(64)) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION info_lien_partage(char(64)) TO auth_user;
REVOKE ALL ON FUNCTION creer_otp_signature(char(64), varchar(10), char(64), timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION creer_otp_signature(char(64), varchar(10), char(64), timestamptz) TO auth_user;
REVOKE ALL ON FUNCTION valider_otp_et_signer_devis(char(64), char(64), text, text, char(64), char(64), text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION valider_otp_et_signer_devis(char(64), char(64), text, text, char(64), char(64), text, text) TO auth_user;
REVOKE ALL ON FUNCTION enregistrer_pdf_signe_public(char(64), varchar(512), char(64)) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION enregistrer_pdf_signe_public(char(64), varchar(512), char(64)) TO auth_user;
REVOKE ALL ON FUNCTION consulter_pdf_signe_public(char(64)) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION consulter_pdf_signe_public(char(64)) TO auth_user;
"""

_DOWNGRADE_SQL = r"""
DROP FUNCTION IF EXISTS consulter_pdf_signe_public(char(64));
DROP FUNCTION IF EXISTS enregistrer_pdf_signe_public(char(64), varchar(512), char(64));
DROP FUNCTION IF EXISTS valider_otp_et_signer_devis(char(64), char(64), text, text, char(64), char(64), text, text);
DROP FUNCTION IF EXISTS creer_otp_signature(char(64), varchar(10), char(64), timestamptz);

DROP FUNCTION IF EXISTS info_lien_partage(char(64));
CREATE FUNCTION info_lien_partage(p_token_hash char(64))
RETURNS TABLE (
  devis_id uuid,
  numero_devis text,
  objet text,
  statut text,
  total_ttc numeric(12,2),
  acompte_pourcentage numeric(5,2),
  montant_acompte_ttc numeric(12,2),
  date_emission date,
  date_validite date,
  reponse_client_le timestamptz,
  motif_refus text,
  entreprise_nom text,
  client_nom text,
  expire_le timestamptz
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_p lien_partage_devis%ROWTYPE;
BEGIN
  SELECT * INTO v_p FROM lien_partage_devis
   WHERE token_hash = p_token_hash
     AND revoque_le IS NULL
     AND lien_partage_devis.expire_le > now();
  IF NOT FOUND THEN
    RETURN;
  END IF;

  RETURN QUERY
  SELECT d.id,
         (d.snapshot_legal ->> 'numero_devis')::text,
         d.objet::text,
         d.statut::text,
         d.total_ttc,
         d.acompte_pourcentage,
         d.montant_acompte_ttc,
         d.date_emission,
         d.date_validite,
         d.reponse_client_le,
         d.motif_refus,
         (d.snapshot_legal -> 'entreprise' ->> 'nom_commercial')::text,
         (d.snapshot_legal -> 'client' ->> 'nom_ou_raison_sociale')::text,
         v_p.expire_le
    FROM devis d
   WHERE d.id = v_p.devis_id AND d.archive_le IS NULL;
END $$;
REVOKE ALL ON FUNCTION info_lien_partage(char(64)) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION info_lien_partage(char(64)) TO auth_user;

DROP FUNCTION IF EXISTS _masquer_telephone(text);
DROP FUNCTION IF EXISTS _masquer_email(text);

REVOKE ALL ON signature_devis FROM app_user;
DROP TABLE IF EXISTS signature_devis;
REVOKE ALL ON signature_otp FROM app_user;
DROP TABLE IF EXISTS signature_otp;

DROP FUNCTION IF EXISTS reclamer_relances_dues(integer);
REVOKE ALL ON relance_devis FROM app_user;
DROP TABLE IF EXISTS relance_devis;

ALTER TABLE devis
  DROP COLUMN IF EXISTS relances_delais_jours,
  DROP COLUMN IF EXISTS relances_actives;

REVOKE UPDATE (relances_auto_actives, relances_delais_jours, relances_max, relances_message_defaut)
  ON entreprise FROM app_user;
ALTER TABLE entreprise
  DROP CONSTRAINT IF EXISTS ck_entreprise_relances_max,
  DROP COLUMN IF EXISTS relances_message_defaut,
  DROP COLUMN IF EXISTS relances_max,
  DROP COLUMN IF EXISTS relances_delais_jours,
  DROP COLUMN IF EXISTS relances_auto_actives;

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
  v_acompte_pct   numeric(5,2);
  v_acompte_ttc   numeric(12,2);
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

  SELECT COALESCE(d.acompte_pourcentage, e.acompte_pourcentage_defaut)
    INTO v_acompte_pct
    FROM entreprise e WHERE e.id = v_ent_id;

  IF v_acompte_pct IS NOT NULL AND v_acompte_pct > 0 THEN
    v_acompte_ttc := round((d.total_ttc * v_acompte_pct) / 100.0, 2);
  ELSE
    v_acompte_pct := NULL;
    v_acompte_ttc := NULL;
  END IF;

  SELECT jsonb_build_object(
           'numero_devis', v_num_complet,
           'entreprise', jsonb_build_object(
             'nom_commercial', e.nom_commercial,
             'forme_juridique', e.forme_juridique,
             'capital_social', e.capital_social,
             'siret', e.siret,
             'immatriculation_registre', e.immatriculation_registre,
             'code_ape', e.code_ape,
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
             'decennale_date_validite', e.decennale_date_validite,
             'autres_assurances', e.autres_assurances,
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
           'acompte_pourcentage', v_acompte_pct,
           'montant_acompte_ttc', v_acompte_ttc,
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
         acompte_pourcentage = v_acompte_pct,
         montant_acompte_ttc = v_acompte_ttc,
         snapshot_legal      = v_snapshot,
         conditions_paiement = COALESCE(d.conditions_paiement, v_snapshot ->> 'conditions_paiement'),
         penalites_retard    = COALESCE(d.penalites_retard,    v_snapshot ->> 'penalites_retard'),
         mention_dechets     = COALESCE(d.mention_dechets,     v_snapshot ->> 'mention_dechets')
   WHERE id = p_devis_id AND entreprise_id = v_ent_id
   RETURNING * INTO d;

  RETURN d;
END $$;

DROP FUNCTION IF EXISTS accepter_invitation_collaborateur(char(64), varchar);
DROP FUNCTION IF EXISTS revoquer_collaborateur(uuid);
DROP FUNCTION IF EXISTS modifier_role_utilisateur(uuid, varchar);
DROP FUNCTION IF EXISTS inviter_collaborateur(varchar, varchar, varchar, varchar, char(64), timestamptz);

DELETE FROM jeton_authentification WHERE type_jeton = 'INVITATION_COLLABORATEUR';
ALTER TABLE jeton_authentification DROP CONSTRAINT IF EXISTS ck_jeton_type;
ALTER TABLE jeton_authentification
  ADD CONSTRAINT ck_jeton_type CHECK (type_jeton IN ('VERIFICATION_EMAIL', 'REINITIALISATION_MDP'));
"""


def _execute_script(sql: str) -> None:
    ctx = op.get_context()
    if ctx.as_sql:
        ctx.impl.static_output(sql)
        return
    bind = op.get_bind()
    raw = bind.connection.driver_connection
    if raw is None:
        raise RuntimeError("Connexion asyncpg sous-jacente indisponible")
    if not raw.is_in_transaction():
        bind.exec_driver_sql("SELECT 1")
    await_only(raw.execute(sql))


def upgrade() -> None:
    _execute_script(_UPGRADE_SQL)


def downgrade() -> None:
    _execute_script(_DOWNGRADE_SQL)
