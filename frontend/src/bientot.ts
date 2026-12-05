/**
 * Registre UNIQUE des fonctionnalités maquettées mais pas encore disponibles (DEC-026,
 * CLAUDE.md §6). Chaque élément s'affiche grisé avec le badge « Bientôt » via
 * `<Bientot id="…">` (ui/Bientot.tsx), jamais masqué, jamais rempli de données inventées.
 *
 * Pour activer une fonctionnalité : implémenter l'élément, retirer `<Bientot>` et l'entrée
 * ci-dessous (le test du registre vérifie que chaque entrée est utilisée).
 */
export interface EntreeBientot {
  /** Nom de la fonctionnalité, lu par les lecteurs d'écran avec « Bientôt disponible ». */
  libelle: string
  /** Écran de la maquette Figma (docs/MAQUETTES.md) : E mobile, D PC, B back-office. */
  ecran: string
  /** US ou version qui l'activera. */
  activation: string
}

export const BIENTOT = {
  // Accueil et tableau de bord (E07 : aucune US, MAQUETTES)
  'e07.chiffre-du-mois': { libelle: 'Devis ce mois-ci', ecran: 'E07', activation: 'Non planifié (aucune US : tableau de bord, MAQUETTES)' },
  'e07.dossiers-en-cours': { libelle: 'Dossiers en cours', ecran: 'E07', activation: 'Non planifié (aucune US : tableau de bord, MAQUETTES)' },
  'e07.planning': { libelle: 'Planning', ecran: 'E07', activation: 'Non planifié (aucune US)' },
  'e07.mon-compte': { libelle: 'Mon compte', ecran: 'E07', activation: 'Non planifié (aucune US : statistiques et tarifs appliqués)' },
  // M1 — onboarding et confidentialité
  'e03.sirene': { libelle: 'Remplissage depuis le registre officiel', ecran: 'E03', activation: 'Hors V1 (API Sirene de l’Insee, service externe)' },
  'e04.scan-attestation': { libelle: 'Scanner mon attestation', ecran: 'E04', activation: 'V2 (lecture de l’attestation par l’IA)' },
  'e04.autres-couvertures': { libelle: 'RC Pro, multirisque et autres couvertures', ecran: 'E04', activation: 'Non planifié (US-05 ne couvre que la décennale)' },
  'e05.acompte': { libelle: 'Demander un acompte', ecran: 'E05', activation: 'US-38 (V2, facture d’acompte)' },
  'e05.scan-rib': { libelle: 'Scanner un RIB', ecran: 'E05', activation: 'V2 (lecture du RIB par l’IA)' },
  'e29.export': { libelle: 'Exporter mes données', ecran: 'E29', activation: 'US-46' },
  'e29.suppression': { libelle: 'Supprimer mon compte', ecran: 'E29', activation: 'US-46' },
  // M3 — catalogue
  'e16.import-pdf': { libelle: 'Importer un PDF de tarifs', ecran: 'E16', activation: 'US-28 (V2)' },
  'e16.catalogue-type': { libelle: 'Catalogue type par métier', ecran: 'E16', activation: 'US-26' },
  'e16.metiers': { libelle: 'Regroupement par métier', ecran: 'E16', activation: 'US-26' },
  'e17.filtres-metier': { libelle: 'Filtrer par métier', ecran: 'E17', activation: 'US-26' },
  'e17.alias': { libelle: 'Alias et synonymes vocaux', ecran: 'E17', activation: 'US-27' },
  // M4 — clients
  'e18.devis-en-cours': { libelle: 'Devis en cours', ecran: 'E18', activation: 'US-33 (M5)' },
  'e19.itineraire': { libelle: 'Itinéraire', ecran: 'E19', activation: 'Non planifié (service de cartographie externe)' },
  'e19.photos-notes': { libelle: 'Photos et notes de chantier', ecran: 'E19', activation: 'US-35' },
  'e19.historique': { libelle: 'Devis, factures et historique du client', ecran: 'E19', activation: 'US-34 avec M5 (devis), US-39 et US-41 (V2, factures), US-36 (V2, historique)' },
  'e10bis1a.photos': { libelle: 'Photos du chantier', ecran: 'E10 bis 1a', activation: 'US-35' },
  // M5 — devis
  'e10.oublis': { libelle: 'Oublis possibles', ecran: 'E10', activation: 'US-21 (V2, suggestions de l’IA)' },
  'e10bis.oublis': { libelle: 'Suggestions de lignes souvent oubliées', ecran: 'E10 bis 6 (révision guidée)', activation: 'US-21 (V2, suggestions de l’IA)' },
  'e10bis.extrait-audio': { libelle: 'Extrait audio de la dictée', ecran: 'E10 bis 1 et 2', activation: 'US-13 (audio et transcription à côté des champs extraits)' },
  'e11.acompte': { libelle: 'Acompte demandé', ecran: 'E11', activation: 'US-38 (V2, facture d’acompte)' },
  'e15.acompte': { libelle: 'Acompte exigible', ecran: 'E15', activation: 'US-38 (V2, facture d’acompte)' },
  'e15.planifier': { libelle: 'Planifier le chantier', ecran: 'E15', activation: 'Non planifié (aucune US, MAQUETTES)' },
  'e15.copie-signee': { libelle: 'Envoyer la copie signée', ecran: 'E15', activation: 'US-38 (V2, signature électronique)' },
  'e15bis.motif': { libelle: 'Motif indiqué par le client', ecran: 'E15 bis', activation: 'US-32 (M6, réponse depuis le lien public)' },
  'd06.indicateurs': { libelle: 'Devis en cours et taux d’acceptation', ecran: 'D06', activation: 'Non planifié (aucune US)' },
  // M7 — back-office de l'équipe (application séparée, DEC-047)
  'b01.parametres': { libelle: 'Paramètres du back-office', ecran: 'B01 et B03', activation: 'Non planifié (aucune US)' },
  'b01.notifications': { libelle: 'Notifications', ecran: 'B01 et B03', activation: 'Non planifié (aucune US)' },
  'b01.contacter': { libelle: 'Contacter le pilote', ecran: 'B01', activation: 'Non planifié (aucune US)' },
  'b01.cloturer': { libelle: 'Clôturer et anonymiser', ecran: 'B01', activation: 'US-46 (clôture et anonymisation RGPD)' },
  'b02.sirene': { libelle: 'Remplissage et vérification depuis le SIRET', ecran: 'B02', activation: 'Hors V1 (API Sirene de l’Insee, service externe)' },
  'b02.brouillon': { libelle: 'Enregistrer le brouillon', ecran: 'B02', activation: 'Non planifié (aucune US)' },
  'b02.catalogue-type': { libelle: 'Catalogue type par métier', ecran: 'B02', activation: 'US-26' },
  'b03.recherche': { libelle: 'Recherche dans le journal', ecran: 'B03', activation: 'Non planifié (aucune US)' },
} as const satisfies Record<string, EntreeBientot>

export type IdBientot = keyof typeof BIENTOT
