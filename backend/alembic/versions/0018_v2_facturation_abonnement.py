# ruff: noqa: E501  (script SQL embarqué)
"""V2 tranche 2 : Facturation & Factur-X / PDP (US-39, US-41) et Stripe Billing (US-49 V2).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-11
"""

import re
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MPD_SQL_PATH = Path(__file__).resolve().parents[1] / "sql" / "0001_mpd_v2.sql"


def _trg_devis_garde_mpd() -> str:
    sql = _MPD_SQL_PATH.read_text(encoding="utf-8")
    trouve = re.search(
        r"^CREATE OR REPLACE FUNCTION trg_devis_garde\(\).*?^END \$\$;",
        sql,
        flags=re.DOTALL | re.MULTILINE,
    )
    if trouve is None:
        raise RuntimeError(f"trg_devis_garde introuvable dans {_MPD_SQL_PATH.name}")
    return trouve.group(0)


def _trg_devis_garde_v2() -> str:
    origine = _trg_devis_garde_mpd()
    cible = "      IF v_ent.statut_abonnement <> 'ACTIF' THEN\n"
    rempl = "      IF v_ent.statut_abonnement NOT IN ('ACTIF', 'ESSAI') THEN\n"
    if origine.count(cible) != 1:
        raise RuntimeError("Contrôle statut_abonnement introuvable dans trg_devis_garde")
    return origine.replace(cible, rempl)


_UPGRADE_SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. Entreprise : statut ESSAI / IMPAYE / ANNULE (Stripe) + options PDP
-- ---------------------------------------------------------------------------
ALTER TABLE entreprise DROP CONSTRAINT IF EXISTS ck_entreprise_abo;
ALTER TABLE entreprise
  ADD CONSTRAINT ck_entreprise_abo CHECK (
    statut_abonnement IN ('ESSAI', 'ACTIF', 'IMPAYE', 'SUSPENDU', 'ANNULE', 'CLOTURE')
  );

ALTER TABLE entreprise
  ADD COLUMN IF NOT EXISTS pdp_active boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS pdp_identifiant_tiers varchar(120);

GRANT UPDATE (pdp_active, pdp_identifiant_tiers) ON entreprise TO app_user;

-- ---------------------------------------------------------------------------
-- 2. US-39 & US-41 : Factures, lignes, totaux TVA, règlements, numérotation
-- ---------------------------------------------------------------------------
ALTER TABLE compteur_numerotation DROP CONSTRAINT IF EXISTS ck_compteur_type;
ALTER TABLE compteur_numerotation
  ADD CONSTRAINT ck_compteur_type CHECK (type_document IN ('DEVIS', 'FACTURE', 'AVOIR'));

CREATE TABLE facture (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  entreprise_id       uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  devis_id            uuid,
  facture_origine_id  uuid,
  client_id           uuid,
  chantier_id         uuid,
  type_facture        varchar(20) NOT NULL DEFAULT 'FINALE',
  numero              varchar(50),
  statut              varchar(25) NOT NULL DEFAULT 'BROUILLON',
  objet               varchar(255),
  date_emission       date,
  date_echeance       date,
  conditions_paiement text,
  penalites_retard    text,
  mention_escompte    text,
  pourcentage_acompte numeric(5,2),
  total_ht            numeric(12,2) NOT NULL DEFAULT 0,
  total_tva           numeric(12,2) NOT NULL DEFAULT 0,
  total_ttc           numeric(12,2) NOT NULL DEFAULT 0,
  montant_regle_ttc   numeric(12,2) NOT NULL DEFAULT 0,
  snapshot_legal      jsonb,
  pdf_url             varchar(512),
  facturx_xml_url     varchar(512),
  pdp_statut          varchar(30) NOT NULL DEFAULT 'NON_TRANSMISE',
  pdp_reference       varchar(120),
  pdp_transmise_le    timestamptz,
  pdp_erreur          text,
  emise_le            timestamptz,
  envoyee_le          timestamptz,
  payee_le            timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_facture_devis FOREIGN KEY (devis_id, entreprise_id)
    REFERENCES devis (id, entreprise_id),
  CONSTRAINT fk_facture_client FOREIGN KEY (client_id, entreprise_id)
    REFERENCES client (id, entreprise_id),
  CONSTRAINT fk_facture_chantier FOREIGN KEY (chantier_id, client_id, entreprise_id)
    REFERENCES chantier (id, client_id, entreprise_id),
  CONSTRAINT fk_facture_origine FOREIGN KEY (facture_origine_id, entreprise_id)
    REFERENCES facture (id, entreprise_id),
  CONSTRAINT uq_facture_id_ent UNIQUE (id, entreprise_id),
  CONSTRAINT ck_facture_type CHECK (
    type_facture IN ('ACOMPTE', 'INTERMEDIAIRE', 'SOLDE', 'FINALE', 'AVOIR')
  ),
  CONSTRAINT ck_facture_statut CHECK (
    statut IN ('BROUILLON', 'EMISE', 'ENVOYEE', 'PAYEE_PARTIELLEMENT', 'PAYEE', 'EN_RETARD', 'ANNULEE')
  ),
  CONSTRAINT ck_facture_pdp_statut CHECK (
    pdp_statut IN ('NON_TRANSMISE', 'DEPOSEE', 'ACCEPTEE_PDP', 'REJETEE_PDP', 'ENCAISSEE')
  ),
  CONSTRAINT ck_facture_totaux CHECK (
    total_ttc = total_ht + total_tva AND montant_regle_ttc >= 0
  ),
  CONSTRAINT ck_facture_acompte CHECK (
    pourcentage_acompte IS NULL OR (pourcentage_acompte > 0 AND pourcentage_acompte <= 100)
  )
);

CREATE UNIQUE INDEX uq_facture_numero ON facture (entreprise_id, numero)
  WHERE numero IS NOT NULL;
CREATE INDEX ix_facture_ent_date ON facture (entreprise_id, created_at DESC);
CREATE INDEX ix_facture_client ON facture (entreprise_id, client_id) WHERE client_id IS NOT NULL;
CREATE INDEX ix_facture_devis ON facture (entreprise_id, devis_id) WHERE devis_id IS NOT NULL;

CREATE TABLE ligne_facture (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  entreprise_id       uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  facture_id          uuid NOT NULL,
  ordre               integer NOT NULL CHECK (ordre >= 1),
  designation         varchar(255) NOT NULL,
  type_ligne          varchar(20) NOT NULL DEFAULT 'FORFAIT',
  unite               varchar(20) NOT NULL DEFAULT 'UNITE',
  quantite            numeric(12,3) NOT NULL,
  prix_unitaire_ht    numeric(12,2) NOT NULL,
  taux_tva            numeric(5,2) NOT NULL,
  remise_ligne_type   varchar(20),
  remise_ligne_valeur numeric(10,2),
  total_ligne_ht      numeric(12,2) NOT NULL DEFAULT 0,

  CONSTRAINT fk_ligne_facture FOREIGN KEY (facture_id, entreprise_id)
    REFERENCES facture (id, entreprise_id) ON DELETE CASCADE,
  CONSTRAINT uq_ligne_facture_ordre UNIQUE (facture_id, ordre)
);

CREATE TABLE facture_total_tva (
  facture_id    uuid NOT NULL,
  entreprise_id uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  taux_tva      numeric(5,2) NOT NULL,
  base_ht       numeric(12,2) NOT NULL,
  montant_tva   numeric(12,2) NOT NULL,

  PRIMARY KEY (facture_id, taux_tva),
  CONSTRAINT fk_ftva_facture FOREIGN KEY (facture_id, entreprise_id)
    REFERENCES facture (id, entreprise_id) ON DELETE CASCADE
);

CREATE TABLE reglement_facture (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  entreprise_id  uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  facture_id     uuid NOT NULL,
  montant_ttc    numeric(12,2) NOT NULL CHECK (montant_ttc > 0),
  date_reglement date NOT NULL DEFAULT (now() AT TIME ZONE 'Europe/Paris')::date,
  mode_reglement varchar(20) NOT NULL CHECK (
    mode_reglement IN ('VIREMENT', 'CHEQUE', 'CB', 'ESPECES', 'PRELEVEMENT')
  ),
  reference      varchar(120),
  created_at     timestamptz NOT NULL DEFAULT now(),

  CONSTRAINT fk_reglement_facture FOREIGN KEY (facture_id, entreprise_id)
    REFERENCES facture (id, entreprise_id) ON DELETE CASCADE
);

CREATE INDEX ix_reglement_facture ON reglement_facture (facture_id, date_reglement DESC);

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['facture', 'ligne_facture', 'facture_total_tva', 'reglement_facture']
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format(
      'CREATE POLICY isolation_tenant ON %I FOR ALL TO app_user USING (entreprise_id = app_entreprise_id()) WITH CHECK (entreprise_id = app_entreprise_id())',
      t
    );
    EXECUTE format(
      'CREATE POLICY owner_access ON %I FOR ALL TO %I USING (true) WITH CHECK (true)',
      t, current_user
    );
    EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I TO app_user', t);
  END LOOP;
END $$;

REVOKE DELETE ON reglement_facture FROM app_user;

-- Immuabilité comptable des factures émises (RG_05)
CREATE OR REPLACE FUNCTION trg_facture_immuable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.statut <> 'BROUILLON' THEN
      RAISE EXCEPTION 'Une facture émise ne peut jamais être supprimée' USING ERRCODE = 'check_violation';
    END IF;
    RETURN OLD;
  END IF;

  IF OLD.statut <> 'BROUILLON' AND (
       NEW.entreprise_id, NEW.devis_id, NEW.facture_origine_id, NEW.client_id, NEW.chantier_id,
       NEW.type_facture, NEW.numero, NEW.objet, NEW.date_emission, NEW.date_echeance,
       NEW.conditions_paiement, NEW.penalites_retard, NEW.mention_escompte,
       NEW.pourcentage_acompte, NEW.total_ht, NEW.total_tva, NEW.total_ttc,
       NEW.snapshot_legal, NEW.emise_le, NEW.created_at
     ) IS DISTINCT FROM (
       OLD.entreprise_id, OLD.devis_id, OLD.facture_origine_id, OLD.client_id, OLD.chantier_id,
       OLD.type_facture, OLD.numero, OLD.objet, OLD.date_emission, OLD.date_echeance,
       OLD.conditions_paiement, OLD.penalites_retard, OLD.mention_escompte,
       OLD.pourcentage_acompte, OLD.total_ht, OLD.total_tva, OLD.total_ttc,
       OLD.snapshot_legal, OLD.emise_le, OLD.created_at
     ) THEN
    RAISE EXCEPTION 'Facture % émise et immuable (utilisez un avoir)', OLD.numero
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_facture_immuable
  BEFORE UPDATE OR DELETE ON facture
  FOR EACH ROW EXECUTE FUNCTION trg_facture_immuable();

CREATE OR REPLACE FUNCTION trg_ligne_facture_fige() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE v_id uuid; v_statut text;
BEGIN
  v_id := CASE WHEN TG_OP = 'DELETE' THEN OLD.facture_id ELSE NEW.facture_id END;
  SELECT statut INTO v_statut FROM facture WHERE id = v_id FOR SHARE;
  IF v_statut IS NOT NULL AND v_statut <> 'BROUILLON' THEN
    RAISE EXCEPTION 'Facture % émise : lignes non modifiables', v_id USING ERRCODE = 'check_violation';
  END IF;
  RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;

CREATE TRIGGER trg_ligne_facture_fige
  BEFORE INSERT OR UPDATE OR DELETE ON ligne_facture
  FOR EACH ROW EXECUTE FUNCTION trg_ligne_facture_fige();

CREATE TRIGGER trg_tva_facture_fige
  BEFORE INSERT OR UPDATE OR DELETE ON facture_total_tva
  FOR EACH ROW EXECUTE FUNCTION trg_ligne_facture_fige();

CREATE OR REPLACE FUNCTION emettre_facture(p_facture_id uuid) RETURNS facture
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_ent_id        uuid := app_entreprise_id();
  f               facture%ROWTYPE;
  v_ent           entreprise%ROWTYPE;
  v_cli           client%ROWTYPE;
  v_date_emission date;
  v_date_echeance date;
  v_annee         integer;
  v_seq           integer;
  v_type_cpt      varchar(10);
  v_prefixe       varchar(4);
  v_numero        varchar(50);
  v_num_devis     text;
  v_num_origine   text;
  v_snapshot      jsonb;
BEGIN
  IF v_ent_id IS NULL THEN
    RAISE EXCEPTION 'Contexte app.entreprise_id manquant' USING ERRCODE = 'insufficient_privilege';
  END IF;

  SELECT * INTO f FROM facture
   WHERE id = p_facture_id AND entreprise_id = v_ent_id
   FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Facture introuvable' USING ERRCODE = 'no_data_found';
  END IF;
  IF f.statut <> 'BROUILLON' THEN
    RAISE EXCEPTION 'Seul un brouillon de facture peut être émis' USING ERRCODE = 'check_violation';
  END IF;

  SELECT * INTO v_ent FROM entreprise WHERE id = v_ent_id;
  IF v_ent.statut_abonnement NOT IN ('ACTIF', 'ESSAI') THEN
    RAISE EXCEPTION 'Abonnement non actif : émission impossible' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT v_ent.profil_complet THEN
    RAISE EXCEPTION 'Profil légal entreprise incomplet pour émettre une facture'
      USING ERRCODE = 'check_violation';
  END IF;
  IF f.client_id IS NULL THEN
    RAISE EXCEPTION 'Client obligatoire pour émettre une facture' USING ERRCODE = 'check_violation';
  END IF;
  SELECT * INTO v_cli FROM client WHERE id = f.client_id AND entreprise_id = v_ent_id;
  IF NOT FOUND OR NULLIF(btrim(v_cli.adresse_facturation), '') IS NULL THEN
    RAISE EXCEPTION 'Adresse de facturation du client manquante' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM ligne_facture WHERE facture_id = f.id) THEN
    RAISE EXCEPTION 'Une facture sans ligne ne peut pas être émise' USING ERRCODE = 'check_violation';
  END IF;

  v_date_emission := COALESCE(f.date_emission, (now() AT TIME ZONE 'Europe/Paris')::date);
  v_date_echeance := COALESCE(f.date_echeance, v_date_emission + 30);
  v_annee         := extract(year FROM v_date_emission)::integer;
  v_type_cpt      := CASE WHEN f.type_facture = 'AVOIR' THEN 'AVOIR' ELSE 'FACTURE' END;
  v_prefixe       := CASE WHEN f.type_facture = 'AVOIR' THEN 'AV' ELSE 'F' END;

  INSERT INTO compteur_numerotation (entreprise_id, type_document, annee, derniere_valeur)
  VALUES (v_ent_id, v_type_cpt, v_annee, 1)
  ON CONFLICT (entreprise_id, type_document, annee)
  DO UPDATE SET derniere_valeur = compteur_numerotation.derniere_valeur + 1
  RETURNING derniere_valeur INTO v_seq;

  v_numero := format('%s-%s-%s', v_prefixe, v_annee, lpad(v_seq::text, 3, '0'));

  IF f.devis_id IS NOT NULL THEN
    SELECT snapshot_legal ->> 'numero_devis' INTO v_num_devis
      FROM devis WHERE id = f.devis_id AND entreprise_id = v_ent_id;
  END IF;
  IF f.facture_origine_id IS NOT NULL THEN
    SELECT numero INTO v_num_origine
      FROM facture WHERE id = f.facture_origine_id AND entreprise_id = v_ent_id;
  END IF;

  SELECT jsonb_build_object(
           'numero_facture', v_numero,
           'type_facture', f.type_facture,
           'numero_devis', v_num_devis,
           'numero_facture_origine', v_num_origine,
           'entreprise', jsonb_build_object(
             'nom_commercial', v_ent.nom_commercial,
             'forme_juridique', v_ent.forme_juridique,
             'capital_social', v_ent.capital_social,
             'siret', v_ent.siret,
             'immatriculation_registre', v_ent.immatriculation_registre,
             'code_ape', v_ent.code_ape,
             'numero_tva_intracom', v_ent.numero_tva_intracom,
             'adresse_siege', v_ent.adresse_siege,
             'email_contact', v_ent.email_contact,
             'telephone_contact', v_ent.telephone_contact,
             'iban_rib', v_ent.iban_rib,
             'logo_url', v_ent.logo_url,
             'regime_tva', v_ent.regime_tva,
             'mention_tva_legale', CASE WHEN v_ent.regime_tva = 'FRANCHISE_BASE'
                                        THEN 'TVA non applicable, art. 293 B du CGI' ELSE NULL END,
             'mediateur_consommation', v_ent.mediateur_consommation),
           'client', jsonb_build_object(
             'nom_ou_raison_sociale', v_cli.nom_ou_raison_sociale,
             'type_client', v_cli.type_client,
             'siret', v_cli.siret,
             'email', v_cli.email,
             'telephone', v_cli.telephone,
             'adresse_facturation', v_cli.adresse_facturation),
           'chantier', (
             SELECT CASE WHEN ch.id IS NULL THEN NULL
                         ELSE jsonb_build_object('libelle', ch.libelle, 'adresse_chantier', ch.adresse_chantier) END
               FROM chantier ch WHERE ch.id = f.chantier_id AND ch.entreprise_id = v_ent_id
           ),
           'conditions_paiement', COALESCE(f.conditions_paiement, v_ent.conditions_paiement_defaut),
           'penalites_retard', COALESCE(f.penalites_retard, v_ent.penalites_retard_defaut),
           'mention_escompte', COALESCE(f.mention_escompte, 'Pas d''escompte pour paiement anticipé.'),
           'fige_le', now())
    INTO v_snapshot;

  UPDATE facture
     SET statut              = 'EMISE',
         numero              = v_numero,
         date_emission       = v_date_emission,
         date_echeance       = v_date_echeance,
         conditions_paiement = COALESCE(f.conditions_paiement, v_snapshot ->> 'conditions_paiement'),
         penalites_retard    = COALESCE(f.penalites_retard, v_snapshot ->> 'penalites_retard'),
         mention_escompte    = COALESCE(f.mention_escompte, v_snapshot ->> 'mention_escompte'),
         snapshot_legal      = v_snapshot,
         emise_le            = now()
   WHERE id = f.id AND entreprise_id = v_ent_id
   RETURNING * INTO f;

  RETURN f;
END $$;

REVOKE ALL ON FUNCTION emettre_facture(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION emettre_facture(uuid) TO app_user;

-- ---------------------------------------------------------------------------
-- 3. US-49 V2 : Stripe Billing (Checkout, Portail, Webhooks idempotents)
-- ---------------------------------------------------------------------------
CREATE TABLE abonnement_stripe (
  id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  entreprise_id            uuid NOT NULL UNIQUE REFERENCES entreprise(id) ON DELETE CASCADE,
  stripe_customer_id       varchar(120),
  stripe_subscription_id   varchar(120),
  statut                   varchar(20) NOT NULL DEFAULT 'ESSAI'
    CHECK (statut IN ('ESSAI', 'ACTIF', 'IMPAYE', 'SUSPENDU', 'ANNULE')),
  plan_code                varchar(40) NOT NULL DEFAULT 'RUDDER_PRO_MENSUEL',
  prix_ht_mensuel          numeric(10,2) NOT NULL DEFAULT 19.99,
  prix_ttc_mensuel         numeric(10,2) NOT NULL DEFAULT 23.99,
  moyen_paiement           varchar(20)
    CHECK (moyen_paiement IS NULL OR moyen_paiement IN ('CARD', 'SEPA_DEBIT')),
  essai_debut_le           timestamptz,
  essai_fin_le             timestamptz,
  periode_courante_fin_le  timestamptz,
  annulation_fin_periode   boolean NOT NULL DEFAULT false,
  updated_at               timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE facture_abonnement (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  entreprise_id     uuid NOT NULL REFERENCES entreprise(id) ON DELETE CASCADE,
  stripe_invoice_id varchar(120) UNIQUE,
  numero            varchar(60),
  montant_ht        numeric(10,2) NOT NULL,
  montant_ttc       numeric(10,2) NOT NULL,
  statut            varchar(30) NOT NULL,
  pdf_url           varchar(512),
  emise_le          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE stripe_webhook_event (
  event_id      varchar(120) PRIMARY KEY,
  type_event    varchar(120) NOT NULL,
  entreprise_id uuid,
  recu_le       timestamptz NOT NULL DEFAULT now(),
  traite_le     timestamptz
);

ALTER TABLE abonnement_stripe ENABLE ROW LEVEL SECURITY;
ALTER TABLE abonnement_stripe FORCE ROW LEVEL SECURITY;
CREATE POLICY isolation_tenant ON abonnement_stripe FOR ALL TO app_user
  USING (entreprise_id = app_entreprise_id()) WITH CHECK (entreprise_id = app_entreprise_id());
CREATE POLICY backoffice_access ON abonnement_stripe FOR SELECT TO backoffice_user USING (true);
DO $$
BEGIN
  EXECUTE format(
    'CREATE POLICY owner_access ON abonnement_stripe FOR ALL TO %I USING (true) WITH CHECK (true)',
    current_user
  );
END $$;
GRANT SELECT, INSERT, UPDATE ON abonnement_stripe TO app_user;
GRANT SELECT ON abonnement_stripe TO backoffice_user;

ALTER TABLE facture_abonnement ENABLE ROW LEVEL SECURITY;
ALTER TABLE facture_abonnement FORCE ROW LEVEL SECURITY;
CREATE POLICY isolation_tenant ON facture_abonnement FOR ALL TO app_user
  USING (entreprise_id = app_entreprise_id()) WITH CHECK (entreprise_id = app_entreprise_id());
DO $$
BEGIN
  EXECUTE format(
    'CREATE POLICY owner_access ON facture_abonnement FOR ALL TO %I USING (true) WITH CHECK (true)',
    current_user
  );
END $$;
GRANT SELECT, INSERT ON facture_abonnement TO app_user;

ALTER TABLE stripe_webhook_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE stripe_webhook_event FORCE ROW LEVEL SECURITY;
DO $$
BEGIN
  EXECUTE format(
    'CREATE POLICY owner_access ON stripe_webhook_event FOR ALL TO %I USING (true) WITH CHECK (true)',
    current_user
  );
END $$;
REVOKE ALL ON stripe_webhook_event FROM app_user, auth_user, backoffice_user;

CREATE OR REPLACE FUNCTION synchroniser_abonnement_tenant(
  p_statut varchar(20),
  p_stripe_customer_id varchar(120) DEFAULT NULL,
  p_stripe_subscription_id varchar(120) DEFAULT NULL,
  p_moyen_paiement varchar(20) DEFAULT NULL,
  p_essai_fin_le timestamptz DEFAULT NULL,
  p_periode_fin_le timestamptz DEFAULT NULL,
  p_annulation_fin boolean DEFAULT false
) RETURNS abonnement_stripe
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_ent_id uuid := app_entreprise_id();
  v_abo    abonnement_stripe%ROWTYPE;
BEGIN
  IF v_ent_id IS NULL THEN
    RAISE EXCEPTION 'Contexte app.entreprise_id manquant' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF p_statut NOT IN ('ESSAI', 'ACTIF', 'IMPAYE', 'SUSPENDU', 'ANNULE') THEN
    RAISE EXCEPTION 'Statut abonnement invalide' USING ERRCODE = 'check_violation';
  END IF;

  INSERT INTO abonnement_stripe (
    entreprise_id, stripe_customer_id, stripe_subscription_id, statut, moyen_paiement,
    essai_debut_le, essai_fin_le, periode_courante_fin_le, annulation_fin_periode, updated_at
  )
  VALUES (
    v_ent_id, p_stripe_customer_id, p_stripe_subscription_id, p_statut, p_moyen_paiement,
    CASE WHEN p_statut = 'ESSAI' THEN now() ELSE NULL END,
    p_essai_fin_le, p_periode_fin_le, p_annulation_fin, now()
  )
  ON CONFLICT (entreprise_id) DO UPDATE SET
    stripe_customer_id      = COALESCE(EXCLUDED.stripe_customer_id, abonnement_stripe.stripe_customer_id),
    stripe_subscription_id  = COALESCE(EXCLUDED.stripe_subscription_id, abonnement_stripe.stripe_subscription_id),
    statut                  = EXCLUDED.statut,
    moyen_paiement          = COALESCE(EXCLUDED.moyen_paiement, abonnement_stripe.moyen_paiement),
    essai_fin_le            = COALESCE(EXCLUDED.essai_fin_le, abonnement_stripe.essai_fin_le),
    periode_courante_fin_le = COALESCE(EXCLUDED.periode_courante_fin_le, abonnement_stripe.periode_courante_fin_le),
    annulation_fin_periode  = EXCLUDED.annulation_fin_periode,
    updated_at              = now()
  RETURNING * INTO v_abo;

  UPDATE entreprise
     SET statut_abonnement = p_statut
   WHERE id = v_ent_id AND cloture_le IS NULL;

  RETURN v_abo;
END $$;

REVOKE ALL ON FUNCTION synchroniser_abonnement_tenant(varchar, varchar, varchar, varchar, timestamptz, timestamptz, boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION synchroniser_abonnement_tenant(varchar, varchar, varchar, varchar, timestamptz, timestamptz, boolean) TO app_user;

CREATE OR REPLACE FUNCTION traiter_webhook_stripe(
  p_event_id varchar(120),
  p_type_event varchar(120),
  p_entreprise_id uuid DEFAULT NULL,
  p_stripe_customer_id varchar(120) DEFAULT NULL,
  p_stripe_subscription_id varchar(120) DEFAULT NULL,
  p_statut varchar(20) DEFAULT NULL,
  p_moyen_paiement varchar(20) DEFAULT NULL,
  p_essai_fin_le timestamptz DEFAULT NULL,
  p_periode_fin_le timestamptz DEFAULT NULL,
  p_annulation_fin boolean DEFAULT false,
  p_invoice_id varchar(120) DEFAULT NULL,
  p_invoice_numero varchar(60) DEFAULT NULL,
  p_invoice_ht numeric(10,2) DEFAULT NULL,
  p_invoice_ttc numeric(10,2) DEFAULT NULL,
  p_invoice_statut varchar(30) DEFAULT NULL,
  p_invoice_pdf_url varchar(512) DEFAULT NULL
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_ent_id uuid := p_entreprise_id;
BEGIN
  INSERT INTO stripe_webhook_event (event_id, type_event, entreprise_id)
  VALUES (p_event_id, p_type_event, p_entreprise_id)
  ON CONFLICT (event_id) DO NOTHING;

  IF NOT FOUND THEN
    RETURN false;
  END IF;

  IF v_ent_id IS NULL AND p_stripe_customer_id IS NOT NULL THEN
    SELECT entreprise_id INTO v_ent_id FROM abonnement_stripe
     WHERE stripe_customer_id = p_stripe_customer_id LIMIT 1;
  END IF;
  IF v_ent_id IS NULL AND p_stripe_subscription_id IS NOT NULL THEN
    SELECT entreprise_id INTO v_ent_id FROM abonnement_stripe
     WHERE stripe_subscription_id = p_stripe_subscription_id LIMIT 1;
  END IF;

  IF v_ent_id IS NOT NULL AND EXISTS (SELECT 1 FROM entreprise WHERE id = v_ent_id AND cloture_le IS NULL) THEN
    IF p_statut IS NOT NULL THEN
      INSERT INTO abonnement_stripe (
        entreprise_id, stripe_customer_id, stripe_subscription_id, statut, moyen_paiement,
        essai_fin_le, periode_courante_fin_le, annulation_fin_periode, updated_at
      )
      VALUES (
        v_ent_id, p_stripe_customer_id, p_stripe_subscription_id, p_statut, p_moyen_paiement,
        p_essai_fin_le, p_periode_fin_le, p_annulation_fin, now()
      )
      ON CONFLICT (entreprise_id) DO UPDATE SET
        stripe_customer_id      = COALESCE(EXCLUDED.stripe_customer_id, abonnement_stripe.stripe_customer_id),
        stripe_subscription_id  = COALESCE(EXCLUDED.stripe_subscription_id, abonnement_stripe.stripe_subscription_id),
        statut                  = EXCLUDED.statut,
        moyen_paiement          = COALESCE(EXCLUDED.moyen_paiement, abonnement_stripe.moyen_paiement),
        essai_fin_le            = COALESCE(EXCLUDED.essai_fin_le, abonnement_stripe.essai_fin_le),
        periode_courante_fin_le = COALESCE(EXCLUDED.periode_courante_fin_le, abonnement_stripe.periode_courante_fin_le),
        annulation_fin_periode  = EXCLUDED.annulation_fin_periode,
        updated_at              = now();

      UPDATE entreprise SET statut_abonnement = p_statut WHERE id = v_ent_id AND cloture_le IS NULL;
    END IF;

    IF p_invoice_id IS NOT NULL AND p_invoice_ttc IS NOT NULL THEN
      INSERT INTO facture_abonnement (
        entreprise_id, stripe_invoice_id, numero, montant_ht, montant_ttc, statut, pdf_url
      )
      VALUES (
        v_ent_id, p_invoice_id, p_invoice_numero, COALESCE(p_invoice_ht, 19.99), p_invoice_ttc,
        COALESCE(p_invoice_statut, 'paid'), p_invoice_pdf_url
      )
      ON CONFLICT (stripe_invoice_id) DO UPDATE SET
        statut  = EXCLUDED.statut,
        pdf_url = COALESCE(EXCLUDED.pdf_url, facture_abonnement.pdf_url);
    END IF;

    UPDATE stripe_webhook_event SET entreprise_id = v_ent_id, traite_le = now()
     WHERE event_id = p_event_id;
  ELSE
    UPDATE stripe_webhook_event SET traite_le = now() WHERE event_id = p_event_id;
  END IF;

  RETURN true;
END $$;

REVOKE ALL ON FUNCTION traiter_webhook_stripe(varchar, varchar, uuid, varchar, varchar, varchar, varchar, timestamptz, timestamptz, boolean, varchar, varchar, numeric, numeric, varchar, varchar) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION traiter_webhook_stripe(varchar, varchar, uuid, varchar, varchar, varchar, varchar, timestamptz, timestamptz, boolean, varchar, varchar, numeric, numeric, varchar, varchar) TO auth_user;

CREATE OR REPLACE FUNCTION trg_entreprise_cloture_v2() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  DELETE FROM facture WHERE entreprise_id = NEW.id AND statut = 'BROUILLON';
  UPDATE abonnement_stripe SET statut = 'ANNULE', updated_at = now()
   WHERE entreprise_id = NEW.id;
  RETURN NULL;
END $$;

CREATE TRIGGER trg_entreprise_cloture_v2
  AFTER UPDATE OF statut_abonnement ON entreprise
  FOR EACH ROW
  WHEN (NEW.statut_abonnement = 'CLOTURE' AND OLD.statut_abonnement IS DISTINCT FROM 'CLOTURE')
  EXECUTE FUNCTION trg_entreprise_cloture_v2();
"""

_DOWNGRADE_SQL = r"""
DROP TRIGGER IF EXISTS trg_entreprise_cloture_v2 ON entreprise;
DROP FUNCTION IF EXISTS trg_entreprise_cloture_v2();

DROP FUNCTION IF EXISTS traiter_webhook_stripe(varchar, varchar, uuid, varchar, varchar, varchar, varchar, timestamptz, timestamptz, boolean, varchar, varchar, numeric, numeric, varchar, varchar);
DROP FUNCTION IF EXISTS synchroniser_abonnement_tenant(varchar, varchar, varchar, varchar, timestamptz, timestamptz, boolean);

DROP TABLE IF EXISTS stripe_webhook_event;
REVOKE ALL ON facture_abonnement FROM app_user;
DROP TABLE IF EXISTS facture_abonnement;
REVOKE ALL ON abonnement_stripe FROM app_user, backoffice_user;
DROP TABLE IF EXISTS abonnement_stripe;

DROP FUNCTION IF EXISTS emettre_facture(uuid);
DROP TRIGGER IF EXISTS trg_tva_facture_fige ON facture_total_tva;
DROP TRIGGER IF EXISTS trg_ligne_facture_fige ON ligne_facture;
DROP FUNCTION IF EXISTS trg_ligne_facture_fige();
DROP TRIGGER IF EXISTS trg_facture_immuable ON facture;
DROP FUNCTION IF EXISTS trg_facture_immuable();

REVOKE ALL ON reglement_facture FROM app_user;
DROP TABLE IF EXISTS reglement_facture;
REVOKE ALL ON facture_total_tva FROM app_user;
DROP TABLE IF EXISTS facture_total_tva;
REVOKE ALL ON ligne_facture FROM app_user;
DROP TABLE IF EXISTS ligne_facture;
REVOKE ALL ON facture FROM app_user;
DROP TABLE IF EXISTS facture;

DELETE FROM compteur_numerotation WHERE type_document IN ('FACTURE', 'AVOIR');
ALTER TABLE compteur_numerotation DROP CONSTRAINT IF EXISTS ck_compteur_type;
ALTER TABLE compteur_numerotation
  ADD CONSTRAINT ck_compteur_type CHECK (type_document IN ('DEVIS'));

REVOKE UPDATE (pdp_active, pdp_identifiant_tiers) ON entreprise FROM app_user;
ALTER TABLE entreprise
  DROP COLUMN IF EXISTS pdp_identifiant_tiers,
  DROP COLUMN IF EXISTS pdp_active;

UPDATE entreprise SET statut_abonnement = 'ACTIF'
 WHERE statut_abonnement IN ('ESSAI', 'IMPAYE', 'ANNULE');
ALTER TABLE entreprise DROP CONSTRAINT IF EXISTS ck_entreprise_abo;
ALTER TABLE entreprise
  ADD CONSTRAINT ck_entreprise_abo CHECK (statut_abonnement IN ('ACTIF', 'SUSPENDU', 'CLOTURE'));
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
    _execute_script(_UPGRADE_SQL + "\n" + _trg_devis_garde_v2())


def downgrade() -> None:
    _execute_script(_DOWNGRADE_SQL + "\n" + _trg_devis_garde_mpd())
