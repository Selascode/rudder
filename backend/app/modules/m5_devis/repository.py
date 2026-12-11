"""Accès SQL du module m5_devis (rôle app_user, FORCE RLS).

Seules les tables du module sont écrites ici : `dossier_devis` (INSERT), `devis`,
`ligne_devis` et `devis_total_tva`. Le numéro (RG_04) n'est écrit que par `valider_devis()`
et les versions par `creer_nouvelle_version()` (fonctions du MPD). `client` et `chantier`
(m4) ne sont que LUS, en jointure, pour afficher et rechercher les devis (DEC-031).
L'entreprise courante vient du contexte transactionnel, jamais d'un paramètre de requête.
"""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.recherche import LIMITE_LISTE, motif_contient
from app.modules.m5_devis.calcul import Totaux

_COLONNES_DEVIS = """
  d.id, d.dossier_id, d.snapshot_legal ->> 'numero_devis' AS numero,
  dd.numero_base AS numero_dossier, d.numero_version, d.type_devis, d.devis_principal_id,
  d.statut, d.mode_creation, d.objet,
  d.client_id, c.nom_ou_raison_sociale AS client_nom, d.total_ht, d.total_ttc, d.created_at,
  d.valide_le, d.envoye_le, d.reponse_client_le, d.archive_le
"""
_COLONNES_DETAIL = """,
  d.chantier_id, ch.libelle AS chantier_libelle, d.date_emission, d.duree_validite_jours,
  d.date_validite, d.delai_intervention, d.conditions_paiement, d.penalites_retard,
  d.mention_dechets, d.motif_refus, d.acompte_pourcentage, d.montant_acompte_ttc,
  d.remise_globale_type, d.remise_globale_valeur, d.total_tva,
  d.relances_actives, d.relances_delais_jours,
  (SELECT COALESCE(dp.snapshot_legal ->> 'numero_devis', ddp.numero_base)
     FROM devis dp JOIN dossier_devis ddp ON ddp.id = dp.dossier_id
    WHERE dp.id = d.devis_principal_id) AS numero_devis_principal,
  d.snapshot_legal, d.demande_source_id
"""
_JOINTURES = """
  FROM devis d
  JOIN dossier_devis dd ON dd.id = d.dossier_id
  LEFT JOIN client c ON c.id = d.client_id
"""
_COLONNES_LIGNE = (
    "id, ordre, prestation_catalogue_id, designation, type_ligne, unite, quantite, "
    "prix_unitaire_ht, prix_a_renseigner, taux_tva, remise_ligne_type, remise_ligne_valeur, "
    "faible_confiance_ia, total_ligne_ht"
)

# Recopiées telles quelles par la duplication (US-19), comme le fait creer_nouvelle_version().
COLONNES_COPIEES = (
    "prestation_catalogue_id",
    "designation",
    "type_ligne",
    "unite",
    "quantite",
    "prix_unitaire_ht",
    "prix_a_renseigner",
    "taux_tva",
    "remise_ligne_type",
    "remise_ligne_valeur",
)

_DEVIS_MODIFIABLES = frozenset(
    {
        "client_id",
        "chantier_id",
        "objet",
        "duree_validite_jours",
        "delai_intervention",
        "conditions_paiement",
        "penalites_retard",
        "mention_dechets",
        "acompte_pourcentage",
        "montant_acompte_ttc",
        "remise_globale_type",
        "remise_globale_valeur",
    }
)
_LIGNE_MODIFIABLES = frozenset(
    {
        "prestation_catalogue_id",
        "designation",
        "type_ligne",
        "unite",
        "quantite",
        "prix_unitaire_ht",
        "prix_a_renseigner",
        "taux_tva",
        "remise_ligne_type",
        "remise_ligne_valeur",
        "faible_confiance_ia",  # seulement retiré (révision guidée, DEC-051)
    }
)


def _affectations(champs: Mapping[str, Any], autorises: frozenset[str]) -> str:
    """Clause SET d'un UPDATE partiel ; noms de colonnes contrôlés par liste blanche."""
    inconnus = set(champs) - autorises
    if inconnus or not champs:
        raise ValueError(f"Colonnes non modifiables ou absentes : {sorted(inconnus)}")
    return ", ".join(f"{c} = :{c}" for c in champs)


# ---------------------------------------------------------------------------
# Lecture
# ---------------------------------------------------------------------------


async def lister(
    s: AsyncSession,
    *,
    q: str | None,
    statut: str | None,
    client_id: UUID | None,
    archives: bool,
    decalage: int,
) -> list[RowMapping]:
    """Dernière version de chaque dossier (les précédentes restent dans le détail)."""
    conditions = [
        "d.entreprise_id = app_entreprise_id()",
        "d.archive_le IS NOT NULL" if archives else "d.archive_le IS NULL",
        "NOT EXISTS (SELECT 1 FROM devis v WHERE v.dossier_id = d.dossier_id "
        "AND v.numero_version > d.numero_version)",
    ]
    params: dict[str, Any] = {"limite": LIMITE_LISTE, "decalage": decalage}
    if statut:
        conditions.append("d.statut = :statut")
        params["statut"] = statut
    if client_id:
        conditions.append("d.client_id = :client_id")
        params["client_id"] = client_id
    if q:
        conditions.append(
            "(normaliser_recherche(dd.numero_base) LIKE normaliser_recherche(:motif) ESCAPE '\\' "
            "OR normaliser_recherche(c.nom_ou_raison_sociale) "
            "LIKE normaliser_recherche(:motif) ESCAPE '\\' "
            "OR normaliser_recherche(d.objet) LIKE normaliser_recherche(:motif) ESCAPE '\\')"
        )
        params["motif"] = motif_contient(q)
    sql = (
        f"SELECT {_COLONNES_DEVIS} {_JOINTURES} WHERE {' AND '.join(conditions)} "
        "ORDER BY d.created_at DESC, d.id DESC LIMIT :limite OFFSET :decalage"
    )
    return list((await s.execute(text(sql), params)).mappings().all())


# Dernière version non archivée de chaque dossier de l'entreprise courante.
_DERNIERES_ACTIVES = """
  FROM devis d
  LEFT JOIN client c ON c.id = d.client_id
  WHERE d.entreprise_id = app_entreprise_id() AND d.archive_le IS NULL
    AND NOT EXISTS (SELECT 1 FROM devis v WHERE v.dossier_id = d.dossier_id
                    AND v.numero_version > d.numero_version)
"""
# Devis en cours de préparation : dernière version, non archivée, encore modifiable.
_EN_PREPARATION = f"{_DERNIERES_ACTIVES}    AND d.statut IN ('BROUILLON', 'A_VALIDER')\n"
_SANS_PRIX = "(SELECT count(*) FROM ligne_devis l WHERE l.devis_id = d.id AND l.prix_a_renseigner)"
_MOIS_COURANT = (
    "d.statut IN ('VALIDE', 'ENVOYE', 'ACCEPTE') "
    "AND d.date_emission >= date_trunc('month', now() AT TIME ZONE 'Europe/Paris')::date "
    "AND d.date_emission < (date_trunc('month', now() AT TIME ZONE 'Europe/Paris') "
    "+ interval '1 month')::date"
)


async def compteurs(s: AsyncSession) -> RowMapping:
    """Compteurs de l'accueil E07 et statistiques E21 (dernière version non archivée)."""
    sql = (
        "SELECT count(*) FILTER (WHERE d.statut = 'A_VALIDER') AS a_valider, "
        f"coalesce(sum({_SANS_PRIX}) FILTER (WHERE d.statut IN ('BROUILLON', 'A_VALIDER')), 0) "
        "AS prix_a_renseigner, "
        f"count(*) FILTER (WHERE d.statut IN ('BROUILLON', 'A_VALIDER') AND {_SANS_PRIX} > 0) "
        "AS devis_prix_a_renseigner, "
        f"coalesce(sum(d.total_ttc) FILTER (WHERE {_MOIS_COURANT}), 0) AS chiffre_du_mois_ttc, "
        f"count(*) FILTER (WHERE {_MOIS_COURANT}) AS devis_du_mois, "
        "count(*) FILTER (WHERE d.statut IN ('BROUILLON', 'A_VALIDER', 'VALIDE', 'ENVOYE')) "
        "AS dossiers_en_cours, "
        "count(*) FILTER (WHERE d.statut = 'ACCEPTE') AS devis_acceptes, "
        "count(*) FILTER (WHERE d.statut = 'REFUSE') AS devis_refuses "
        f"{_DERNIERES_ACTIVES}"
    )
    return (await s.execute(text(sql))).mappings().one()


async def dernier_devis_sans_prix(s: AsyncSession) -> RowMapping | None:
    """Le plus récent des devis en préparation ayant une ligne au prix à renseigner."""
    sql = (
        f"SELECT d.id, c.nom_ou_raison_sociale AS client_nom, d.objet, {_SANS_PRIX} AS sans_prix "
        f"{_EN_PREPARATION} AND {_SANS_PRIX} > 0 ORDER BY d.created_at DESC, d.id DESC LIMIT 1"
    )
    return (await s.execute(text(sql))).mappings().one_or_none()


async def lire(s: AsyncSession, devis_id: UUID, *, verrouiller: bool = False) -> RowMapping | None:
    """Devis complet. `verrouiller` : FOR UPDATE sur la ligne `devis`, pour sérialiser les
    modifications concurrentes de ses lignes et de ses totaux (RG_03)."""
    verrou = " FOR UPDATE OF d" if verrouiller else ""
    sql = text(
        f"SELECT {_COLONNES_DEVIS} {_COLONNES_DETAIL} {_JOINTURES} "
        f"LEFT JOIN chantier ch ON ch.id = d.chantier_id WHERE d.id = :id{verrou}"
    )
    return (await s.execute(sql, {"id": devis_id})).mappings().first()


async def lignes(s: AsyncSession, devis_id: UUID) -> list[RowMapping]:
    sql = text(f"SELECT {_COLONNES_LIGNE} FROM ligne_devis WHERE devis_id = :d ORDER BY ordre, id")
    return list((await s.execute(sql, {"d": devis_id})).mappings().all())


async def totaux_tva(s: AsyncSession, devis_id: UUID) -> list[RowMapping]:
    sql = text(
        "SELECT taux_tva, base_ht, montant_tva FROM devis_total_tva "
        "WHERE devis_id = :d ORDER BY taux_tva"
    )
    return list((await s.execute(sql, {"d": devis_id})).mappings().all())


async def versions(s: AsyncSession, dossier_id: UUID) -> list[RowMapping]:
    sql = text(
        "SELECT id, numero_version, statut, archive_le FROM devis "
        "WHERE dossier_id = :d ORDER BY numero_version"
    )
    return list((await s.execute(sql, {"d": dossier_id})).mappings().all())


async def avenants(s: AsyncSession, devis_principal_id: UUID) -> list[RowMapping]:
    sql = text(
        f"SELECT {_COLONNES_DEVIS} {_JOINTURES} "
        "WHERE d.devis_principal_id = :dp "
        "AND NOT EXISTS (SELECT 1 FROM devis v WHERE v.dossier_id = d.dossier_id "
        "AND v.numero_version > d.numero_version) "
        "ORDER BY d.created_at DESC, d.id DESC"
    )
    return list((await s.execute(sql, {"dp": devis_principal_id})).mappings().all())


# ---------------------------------------------------------------------------
# Écriture : devis
# ---------------------------------------------------------------------------


async def creer(s: AsyncSession, champs: Mapping[str, Any]) -> UUID:
    """Nouveau dossier et sa première version, en BROUILLON (trg_devis_insert_garde)."""
    sql = text(
        "WITH dossier AS (INSERT INTO dossier_devis (entreprise_id) "
        "VALUES (app_entreprise_id()) RETURNING id) "
        "INSERT INTO devis (entreprise_id, dossier_id, type_devis, devis_principal_id, "
        "mode_creation, demande_source_id, "
        "client_id, chantier_id, objet, duree_validite_jours, delai_intervention, "
        "conditions_paiement, penalites_retard, mention_dechets, remise_globale_type, "
        "remise_globale_valeur) "
        "SELECT app_entreprise_id(), dossier.id, :type_devis, :devis_principal_id, "
        ":mode_creation, :demande_source_id, "
        ":client_id, :chantier_id, :objet, :duree_validite_jours, :delai_intervention, "
        ":conditions_paiement, :penalites_retard, :mention_dechets, :remise_globale_type, "
        ":remise_globale_valeur FROM dossier RETURNING id"
    )
    valeurs = {
        "type_devis": "STANDARD",
        "devis_principal_id": None,
        "demande_source_id": None,
        "client_id": None,
        "chantier_id": None,
        "objet": None,
        "duree_validite_jours": 30,
        "delai_intervention": None,
        "conditions_paiement": None,
        "penalites_retard": None,
        "mention_dechets": None,
        "remise_globale_type": None,
        "remise_globale_valeur": None,
        **champs,
    }
    resultat: UUID = (await s.execute(sql, valeurs)).scalar_one()
    return resultat


async def modifier_relances(
    s: AsyncSession, devis_id: UUID, champs: Mapping[str, Any]
) -> None:
    autorises = frozenset({"relances_actives", "relances_delais_jours"})
    sql = text(f"UPDATE devis SET {_affectations(champs, autorises)} WHERE id = :_id")
    await s.execute(sql, {**champs, "_id": devis_id})


async def modifier(s: AsyncSession, devis_id: UUID, champs: Mapping[str, Any]) -> None:
    sql = text(f"UPDATE devis SET {_affectations(champs, _DEVIS_MODIFIABLES)} WHERE id = :_id")
    await s.execute(sql, {**champs, "_id": devis_id})


async def changer_statut(
    s: AsyncSession, devis_id: UUID, statut: str, *, motif_refus: str | None = None
) -> None:
    """Transition contrôlée par trg_devis_garde ; journalisée par trg_devis_audit."""
    if statut == "REFUSE" and motif_refus is not None:
        await s.execute(
            text("UPDATE devis SET statut = :st, motif_refus = :motif WHERE id = :id"),
            {"st": statut, "motif": motif_refus, "id": devis_id},
        )
    else:
        await s.execute(
            text("UPDATE devis SET statut = :st WHERE id = :id"), {"st": statut, "id": devis_id}
        )


async def valider(s: AsyncSession, devis_id: UUID) -> None:
    """Numéro sans trou, snapshot légal et passage en VALIDE, atomiques (RG_04, MPD 4.1)."""
    await s.execute(text("SELECT valider_devis(:id)"), {"id": devis_id})


async def nouvelle_version(s: AsyncSession, devis_id: UUID) -> UUID:
    """Brouillon lié, lignes et TVA recopiées (RG_05, MPD 4.2)."""
    sql = text("SELECT (creer_nouvelle_version(:id)).id")
    resultat: UUID = (await s.execute(sql, {"id": devis_id})).scalar_one()
    return resultat


async def archiver(s: AsyncSession, devis_id: UUID) -> None:
    await s.execute(text("UPDATE devis SET archive_le = now() WHERE id = :id"), {"id": devis_id})


async def supprimer(s: AsyncSession, devis_id: UUID) -> None:
    """Lignes et TVA en cascade ; dossier non numéroté nettoyé par trigger (MPD 3.7)."""
    await s.execute(text("DELETE FROM devis WHERE id = :id"), {"id": devis_id})


# ---------------------------------------------------------------------------
# Écriture : lignes et totaux
# ---------------------------------------------------------------------------


async def inserer_ligne(s: AsyncSession, devis_id: UUID, champs: Mapping[str, Any]) -> UUID:
    """Ajoutée en fin de devis (le devis est verrouillé par l'appelant : ordre sans doublon)."""
    sql = text(
        "INSERT INTO ligne_devis (entreprise_id, devis_id, prestation_catalogue_id, ordre, "
        "designation, type_ligne, unite, quantite, prix_unitaire_ht, prix_a_renseigner, "
        "taux_tva, remise_ligne_type, remise_ligne_valeur, faible_confiance_ia) "
        "SELECT app_entreprise_id(), :devis_id, :prestation_catalogue_id, "
        "COALESCE(max(ordre), 0) + 1, :designation, :type_ligne, :unite, :quantite, "
        ":prix_unitaire_ht, :prix_a_renseigner, :taux_tva, :remise_ligne_type, "
        ":remise_ligne_valeur, :faible_confiance_ia "
        "FROM ligne_devis WHERE devis_id = :devis_id RETURNING id"
    )
    valeurs = {"faible_confiance_ia": False, **champs, "devis_id": devis_id}
    resultat: UUID = (await s.execute(sql, valeurs)).scalar_one()
    return resultat


async def modifier_ligne(
    s: AsyncSession, devis_id: UUID, ligne_id: UUID, champs: Mapping[str, Any]
) -> bool:
    sql = text(
        f"UPDATE ligne_devis SET {_affectations(champs, _LIGNE_MODIFIABLES)} "
        "WHERE id = :_id AND devis_id = :_devis RETURNING id"
    )
    resultat = await s.execute(sql, {**champs, "_id": ligne_id, "_devis": devis_id})
    return resultat.first() is not None


async def supprimer_ligne(s: AsyncSession, devis_id: UUID, ligne_id: UUID) -> bool:
    sql = text("DELETE FROM ligne_devis WHERE id = :id AND devis_id = :d RETURNING id")
    return (await s.execute(sql, {"id": ligne_id, "d": devis_id})).first() is not None


async def ecrire_totaux(
    s: AsyncSession, devis_id: UUID, ids_lignes: Sequence[UUID], totaux: Totaux
) -> None:
    """Totaux de lignes, récapitulatif TVA et totaux du devis, dans la transaction courante."""
    for ligne_id, montant in zip(ids_lignes, totaux.totaux_lignes, strict=True):
        await s.execute(
            text(
                "UPDATE ligne_devis SET total_ligne_ht = :m "
                "WHERE id = :id AND total_ligne_ht IS DISTINCT FROM :m"
            ),
            {"id": ligne_id, "m": montant},
        )
    await s.execute(text("DELETE FROM devis_total_tva WHERE devis_id = :d"), {"d": devis_id})
    for t in totaux.tva:
        await s.execute(
            text(
                "INSERT INTO devis_total_tva (devis_id, entreprise_id, taux_tva, base_ht, "
                "montant_tva) VALUES (:d, app_entreprise_id(), :taux, :base, :tva)"
            ),
            {"d": devis_id, "taux": t.taux_tva, "base": t.base_ht, "tva": t.montant_tva},
        )
    await s.execute(
        text("UPDATE devis SET total_ht = :ht, total_tva = :tva, total_ttc = :ttc WHERE id = :id"),
        {"id": devis_id, "ht": totaux.total_ht, "tva": totaux.total_tva, "ttc": totaux.total_ttc},
    )
