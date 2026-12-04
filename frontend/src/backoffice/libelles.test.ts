import { describe, expect, it } from 'vitest'
import { contact, decimalFr, decrireEntree, detailsEnClair, duree, moisAnnee, pourcentage, siretLisible } from './libelles'
import { corpsCreation, erreursCreation } from './pages/NouveauPilote'
import { jalons } from './pages/PanneauPilote'
import { compteurs } from './pages/Pilotes'
import { nomExport } from './pages/Journal'
import { pilote } from './test/rendu'

describe('libellés du journal (B03)', () => {
  it('décrit chaque action à partir de ses nombres et statuts', () => {
    expect(decrireEntree({ action: 'ONBOARDING_PILOTE', details: { profil_complet: true } })).toEqual({ titre: 'Compte pilote créé', detail: 'Invitation envoyée · profil complet' })
    expect(decrireEntree({ action: 'CATALOGUE_PILOTE', details: { nb_importees: 86, nb_mises_a_jour: 0, nb_erreurs: 2 } })).toEqual({
      titre: 'Catalogue pré-rempli',
      detail: '86 prestations importées · 2 lignes refusées',
    })
    expect(decrireEntree({ action: 'CHANGEMENT_ABONNEMENT', details: { ancien_statut: 'ACTIF', nouveau_statut: 'SUSPENDU' } })).toEqual({ titre: 'Abonnement suspendu', detail: 'ACTIF → SUSPENDU' })
    expect(decrireEntree({ action: 'CHANGEMENT_ABONNEMENT', details: { ancien_statut: 'SUSPENDU', nouveau_statut: 'ACTIF' } }).titre).toBe('Abonnement réactivé')
    expect(decrireEntree({ action: 'PURGE_RGPD', details: { audios: 3, transcriptions: 1, saisies_ecrites: 0, audios_orphelins: 0 } }).detail).toBe('3 audios · 1 transcription effacé(s)')
  })

  it('affiche le code brut d’une action inconnue, jamais une phrase inventée', () => {
    expect(decrireEntree({ action: 'ACTION_FUTURE', details: { x: 1 } })).toEqual({ titre: 'ACTION_FUTURE', detail: null })
  })

  it('ajoute le motif saisi par l’équipe aux détails', () => {
    expect(detailsEnClair({ action: 'CHANGEMENT_ABONNEMENT', details: { ancien_statut: 'ACTIF', nouveau_statut: 'SUSPENDU', motif: 'facture impayée' } })).toBe(
      'ACTIF → SUSPENDU · motif : facture impayée',
    )
  })
})

describe('formats', () => {
  it('nombres décimaux de l’API lus sans flottant', () => {
    expect(pourcentage('0.11')).toBe('11 %')
    expect(pourcentage('1.00')).toBe('100 %')
    expect(pourcentage('0.5')).toBe('50 %')
    expect(pourcentage(null)).toBe('—')
    expect(decimalFr('0.67')).toBe('0,67')
  })

  it('durées en minutes, heures, jours', () => {
    expect(duree('45.00')).toBe('45 min')
    expect(duree('90.50')).toBe('1 h 30')
    expect(duree('3060')).toBe('2 j 3 h')
    expect(duree(null)).toBe('—')
  })

  it('SIRET, contact, dates à l’heure de Paris', () => {
    expect(siretLisible('81234567800019')).toBe('812 345 678 00019')
    expect(siretLisible(null)).toBe('—')
    expect(contact({ contact_prenom: null, contact_nom: null, contact_email: 'a@b.fr' })).toBe('a@b.fr')
    // 31/08 à 23 h UTC = 1er septembre à Paris.
    expect(moisAnnee('2026-08-31T23:00:00Z')).toBe('09/2026')
    expect(nomExport(new Date('2026-11-28T08:42:00Z'))).toBe('journal-administration-20261128-0942.csv')
  })
})

describe('B01', () => {
  it('compte les pilotes par abonnement', () => {
    const liste = [pilote(1), pilote(2), pilote(3, { statut_abonnement: 'SUSPENDU' }), pilote(4, { statut_abonnement: 'CLOTURE' })]
    expect(compteurs(liste)).toBe('4 pilotes · 2 actifs · 1 suspendu · 1 clôturé')
  })

  it('frise : « Onboardé » seulement une fois le mot de passe choisi', () => {
    expect(jalons({ en_attente_activation: true, statut_abonnement: 'ACTIF' }).map((j) => j.etat)).toEqual(['fait', 'a-venir', 'a-venir'])
    expect(jalons({ en_attente_activation: false, statut_abonnement: 'SUSPENDU' })).toEqual([
      { libelle: 'Créé', etat: 'fait' },
      { libelle: 'Onboardé', etat: 'fait' },
      { libelle: 'Actif', etat: 'fait' },
      { libelle: 'Suspendu', etat: 'arret' },
    ])
  })
})

describe('B02', () => {
  const valeurs = {
    siret: '812 345 678 00019', nom_commercial: ' Bâti-Rhône ', forme_juridique: '', code_ape: '43.33z', adresse_siege: ' ',
    numero_tva_intracom: 'fr 54 912345678', telephone_contact: '', email: ' marc@exemple.fr ', prenom: 'Marc', nom: '',
  }

  it('normalise les identifiants et omet les champs vides', () => {
    expect(corpsCreation(valeurs)).toEqual({
      email: 'marc@exemple.fr',
      prenom: 'Marc',
      nom: null,
      entreprise: { nom_commercial: 'Bâti-Rhône', siret: '81234567800019', code_ape: '4333Z', numero_tva_intracom: 'FR54912345678' },
    })
  })

  it('lit les erreurs 422 du profil imbriqué et du compte', () => {
    const erreur = {
      detail: [
        { loc: ['body', 'entreprise', 'siret'], msg: 'SIRET invalide', type: 'value_error' },
        { loc: ['body', 'email'], msg: 'Email invalide', type: 'value_error' },
        { loc: ['body', 'entreprise', 'iban_rib'], msg: 'hors écran', type: 'value_error' },
      ],
    }
    expect(erreursCreation(erreur)).toEqual({ siret: 'SIRET invalide', email: 'Email invalide' })
    expect(erreursCreation({ detail: 'texte' })).toEqual({})
  })
})
