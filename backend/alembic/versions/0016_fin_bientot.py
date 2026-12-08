# ruff: noqa: E501  (script SQL embarqué)
"""Évolutions schéma pour la levée des derniers « Bientôt » (DEC-059).

1. `entreprise` : `autres_assurances` (jsonb : RC Pro, multirisque...) et
   `acompte_pourcentage_defaut` (numeric(5,2)) + GRANT UPDATE à `app_user`.
2. `devis` : `motif_refus` (US-32), `acompte_pourcentage` et `montant_acompte_ttc` (US-38).
3. `valider_devis` : fige `autres_assurances`, `acompte_pourcentage` et `montant_acompte_ttc`
   dans `snapshot_legal`.
4. Fonctions `SECURITY DEFINER` pour `auth_user` : `info_lien_partage` et
   `repondre_lien_partage` (réponse client Accepter / Refuser + motif depuis le lien public).
5. `membre_equipe.notifications_lues_le` (notifications back-office B01/B03).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-08
"""

from collections.abc import Sequence

from sqlalchemy.util import await_only

from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UPGRADE_SQL = r"""
ALTER TABLE entreprise
  ADD COLUMN IF NOT EXISTS autres_assurances jsonb NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS acompte_pourcentage_defaut numeric(5,2);
ALTER TABLE entreprise DROP CONSTRAINT IF EXISTS ck_entreprise_acompte_pct;
ALTER TABLE entreprise
  ADD CONSTRAINT ck_entreprise_acompte_pct CHECK (
    acompte_pourcentage_defaut IS NULL
    OR (acompte_pourcentage_defaut >= 0 AND acompte_pourcentage_defaut <= 100)
  );

GRANT UPDATE (autres_assurances, acompte_pourcentage_defaut) ON entreprise TO app_user;

ALTER TABLE devis
  ADD COLUMN IF NOT EXISTS motif_refus text,
  ADD COLUMN IF NOT EXISTS acompte_pourcentage numeric(5,2),
  ADD COLUMN IF NOT EXISTS montant_acompte_ttc numeric(12,2);
ALTER TABLE devis DROP CONSTRAINT IF EXISTS ck_devis_motif_refus;
ALTER TABLE devis DROP CONSTRAINT IF EXISTS ck_devis_acompte_pct;
ALTER TABLE devis DROP CONSTRAINT IF EXISTS ck_devis_acompte_ttc;
ALTER TABLE devis
  ADD CONSTRAINT ck_devis_motif_refus CHECK (
    motif_refus IS NULL OR length(btrim(motif_refus)) <= 1000
  ),
  ADD CONSTRAINT ck_devis_acompte_pct CHECK (
    acompte_pourcentage IS NULL
    OR (acompte_pourcentage >= 0 AND acompte_pourcentage <= 100)
  ),
  ADD CONSTRAINT ck_devis_acompte_ttc CHECK (
    montant_acompte_ttc IS NULL OR montant_acompte_ttc >= 0
  );

ALTER TABLE membre_equipe
  ADD COLUMN IF NOT EXISTS notifications_lues_le timestamptz;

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

CREATE OR REPLACE FUNCTION info_lien_partage(p_token_hash char(64))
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

CREATE OR REPLACE FUNCTION repondre_lien_partage(
  p_token_hash char(64),
  p_decision varchar(10),
  p_motif text DEFAULT NULL
)
RETURNS TABLE (
  devis_id uuid,
  statut text,
  reponse_client_le timestamptz,
  motif_refus text
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_p lien_partage_devis%ROWTYPE;
  v_d devis%ROWTYPE;
  v_motif text;
BEGIN
  IF p_decision NOT IN ('ACCEPTE', 'REFUSE') THEN
    RAISE EXCEPTION 'Décision invalide (ACCEPTE ou REFUSE attendu)' USING ERRCODE = 'check_violation';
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
    RAISE EXCEPTION 'Ce devis a déjà reçu une réponse ou ne peut plus être modifié.'
      USING ERRCODE = 'check_violation';
  END IF;

  v_motif := CASE WHEN p_decision = 'REFUSE' THEN NULLIF(btrim(p_motif), '') ELSE NULL END;

  UPDATE devis
     SET statut = p_decision,
         motif_refus = v_motif
   WHERE id = v_d.id
   RETURNING * INTO v_d;

  RETURN QUERY SELECT v_d.id, v_d.statut::text, v_d.reponse_client_le, v_d.motif_refus;
END $$;

REVOKE ALL ON FUNCTION repondre_lien_partage(char(64), varchar(10), text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION repondre_lien_partage(char(64), varchar(10), text) TO auth_user;
"""

_DOWNGRADE_SQL = r"""
DROP FUNCTION IF EXISTS repondre_lien_partage(char(64), varchar(10), text);
DROP FUNCTION IF EXISTS info_lien_partage(char(64));
ALTER TABLE membre_equipe DROP COLUMN IF EXISTS notifications_lues_le;
ALTER TABLE devis
  DROP CONSTRAINT IF EXISTS ck_devis_acompte_ttc,
  DROP CONSTRAINT IF EXISTS ck_devis_acompte_pct,
  DROP CONSTRAINT IF EXISTS ck_devis_motif_refus,
  DROP COLUMN IF EXISTS montant_acompte_ttc,
  DROP COLUMN IF EXISTS acompte_pourcentage,
  DROP COLUMN IF EXISTS motif_refus;
REVOKE UPDATE (autres_assurances, acompte_pourcentage_defaut) ON entreprise FROM app_user;
ALTER TABLE entreprise
  DROP CONSTRAINT IF EXISTS ck_entreprise_acompte_pct,
  DROP COLUMN IF EXISTS acompte_pourcentage_defaut,
  DROP COLUMN IF EXISTS autres_assurances;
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
