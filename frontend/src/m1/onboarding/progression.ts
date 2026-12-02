import type { components } from '../../api/schema'

type Entreprise = components['schemas']['EntrepriseOut']

const rempli = (v: string | null | undefined): boolean => Boolean(v && v.trim())

/**
 * Champs exigés par la colonne générée `profil_complet` (MPD, table entreprise), répliqués
 * pour afficher une progression. `profil_complet` renvoyé par l'API reste la seule vérité.
 */
export function champsRequis(e: Entreprise): Record<string, boolean> {
  const requis: Record<string, boolean> = {
    nom_commercial: rempli(e.nom_commercial),
    forme_juridique: rempli(e.forme_juridique),
    siret: rempli(e.siret),
    immatriculation_registre: rempli(e.immatriculation_registre),
    adresse_siege: rempli(e.adresse_siege),
    email_contact: rempli(e.email_contact),
    telephone_contact: rempli(e.telephone_contact),
    iban_rib: rempli(e.iban_rib),
    conditions_paiement_defaut: rempli(e.conditions_paiement_defaut),
    regime_tva: rempli(e.regime_tva),
  }
  if (e.soumis_decennale) {
    requis.decennale_assureur = rempli(e.decennale_assureur)
    requis.decennale_assureur_adresse = rempli(e.decennale_assureur_adresse)
    requis.decennale_numero = rempli(e.decennale_numero)
    requis.decennale_zone = rempli(e.decennale_zone)
  }
  if (e.regime_tva !== 'FRANCHISE_BASE') {
    requis.taux_tva_defaut = e.taux_tva_defaut !== null
    requis.numero_tva_intracom = rempli(e.numero_tva_intracom)
  }
  return requis
}

/** Pourcentage de champs requis renseignés (anneau de l'en-tête E03–E05). */
export function pourcentageProfil(e: Entreprise): number {
  if (e.profil_complet) return 100
  const valeurs = Object.values(champsRequis(e))
  return Math.min(99, Math.round((100 * valeurs.filter(Boolean).length) / valeurs.length))
}
