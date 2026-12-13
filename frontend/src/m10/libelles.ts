import type { FactureResume, ModeReglement, PdpStatut, StatutFacture } from './requetes'

/** Codes de l'API → mots affichés, partagés par la liste et la fiche facture. */
interface Libelle {
  libelle: string
  ton: 'neutre' | 'accent' | 'succes' | 'alerte' | 'erreur'
}

export const LIBELLES_STATUT: Record<StatutFacture, Libelle> = {
  BROUILLON: { libelle: 'Brouillon', ton: 'neutre' },
  EMISE: { libelle: 'Émise', ton: 'accent' },
  ENVOYEE: { libelle: 'Envoyée', ton: 'accent' },
  PAYEE_PARTIELLEMENT: { libelle: 'Payée partiellement', ton: 'alerte' },
  PAYEE: { libelle: 'Payée', ton: 'succes' },
  EN_RETARD: { libelle: 'En retard', ton: 'erreur' },
  ANNULEE: { libelle: 'Annulée', ton: 'neutre' },
}

export const LIBELLES_PDP: Record<PdpStatut, Libelle> = {
  NON_TRANSMISE: { libelle: 'PDP non transmise', ton: 'neutre' },
  DEPOSEE: { libelle: 'PDP déposée', ton: 'accent' },
  ACCEPTEE_PDP: { libelle: 'PDP acceptée', ton: 'succes' },
  REJETEE_PDP: { libelle: 'PDP rejetée', ton: 'erreur' },
  ENCAISSEE: { libelle: 'PDP encaissée', ton: 'succes' },
}

export const LIBELLES_TYPE: Record<FactureResume['type_facture'], string> = {
  ACOMPTE: 'Acompte',
  INTERMEDIAIRE: 'Situation',
  SOLDE: 'Solde',
  FINALE: 'Finale',
  AVOIR: 'Avoir',
}

export const LIBELLES_REGLEMENT: Record<ModeReglement, string> = {
  VIREMENT: 'Virement bancaire',
  CB: 'Carte bancaire',
  CHEQUE: 'Chèque',
  PRELEVEMENT: 'Prélèvement',
  ESPECES: 'Espèces',
}
