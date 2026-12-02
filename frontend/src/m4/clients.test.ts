import { describe, expect, it } from 'vitest'
import {
  corpsChantier,
  corpsCoordonnees,
  corpsNouveauClient,
  initiales,
  lettreDeGroupe,
  schemaChantier,
  schemaClient,
  schemaNouveauClient,
  type ValeursNouveauClient,
} from './clients'

const base: ValeursNouveauClient = {
  type_client: 'PARTICULIER',
  nom: 'DUPONT Jean',
  siret: '',
  email: '',
  telephone: '',
  adresse: '12 rue des Lilas, 69003 Lyon',
  chantier_a_adresse_client: true,
  chantier_libelle: '',
  chantier_adresse: '',
}

describe('schéma client (Zod)', () => {
  it.each([
    ['nom', '   ', 'Champ obligatoire.'],
    ['nom', 'x'.repeat(256), '255 caractères maximum.'],
    ['email', 'jean@', 'Saisissez une adresse email valide.'],
    ['telephone', 'appelez-moi', 'Numéro de téléphone invalide.'],
    ['siret', '732 829 320 00075', 'SIRET invalide : 14 chiffres avec une clé de contrôle correcte.'],
    ['type_client', 'ENTREPRISE', 'Choisissez le type de client.'],
  ])('refuse %s = %j', (champ, valeur, message) => {
    const r = schemaClient.safeParse({ ...base, [champ]: valeur })
    expect(r.error?.issues.map((i) => [i.path[0], i.message])).toEqual([[champ, message]])
  })

  it('envoie null pour les champs vides (l’API refuse la chaîne vide)', () => {
    const corps = corpsCoordonnees(schemaClient.parse({ ...base, adresse: ' ' }))
    expect(corps).toEqual({ type_client: 'PARTICULIER', nom_ou_raison_sociale: 'DUPONT Jean', siret: null, email: null, telephone: null, adresse_facturation: null })
  })

  it('n’envoie le SIRET (sans espaces) que pour un professionnel (ck_client_siret)', () => {
    const pro = schemaClient.parse({ ...base, type_client: 'PRO', nom: 'Bâti-Rhône SARL', siret: '732 829 320 00074' })
    expect(corpsCoordonnees(pro).siret).toBe('73282932000074')
    // Saisi puis repassé en particulier : le SIRET resté dans le champ n'est pas envoyé.
    expect(corpsCoordonnees({ ...pro, type_client: 'PARTICULIER' }).siret).toBeNull()
  })
})

describe('premier chantier à la création (D5)', () => {
  it('« Le chantier est à cette adresse » : chantier « Adresse du client » à l’adresse saisie', () => {
    expect(corpsNouveauClient(schemaNouveauClient.parse(base)).chantier).toEqual({ libelle: 'Adresse du client', adresse_chantier: '12 rue des Lilas, 69003 Lyon' })
  })

  it('sans adresse du client, aucun chantier n’est créé', () => {
    expect(corpsNouveauClient(schemaNouveauClient.parse({ ...base, adresse: '' })).chantier).toBeNull()
  })

  it('chantier ailleurs : facultatif, mais nom et adresse vont ensemble', () => {
    const ailleurs = { ...base, chantier_a_adresse_client: false }
    expect(corpsNouveauClient(schemaNouveauClient.parse(ailleurs)).chantier).toBeNull()
    expect(schemaNouveauClient.safeParse({ ...ailleurs, chantier_libelle: 'Cuisine' }).error?.issues[0]?.path).toEqual(['chantier_adresse'])
    expect(schemaNouveauClient.safeParse({ ...ailleurs, chantier_adresse: 'Lyon' }).error?.issues[0]?.path).toEqual(['chantier_libelle'])
    const complet = schemaNouveauClient.parse({ ...ailleurs, chantier_libelle: 'Cuisine', chantier_adresse: '3 place Bellecour, Lyon' })
    expect(corpsNouveauClient(complet).chantier).toEqual({ libelle: 'Cuisine', adresse_chantier: '3 place Bellecour, Lyon' })
  })
})

describe('chantier', () => {
  it('exige nom et adresse, notes facultatives (null si vides)', () => {
    expect(schemaChantier.safeParse({ libelle: '', adresse_chantier: ' ', notes_acces: '' }).error?.issues.map((i) => i.path[0])).toEqual(['libelle', 'adresse_chantier'])
    expect(corpsChantier(schemaChantier.parse({ libelle: 'Cuisine', adresse_chantier: 'Lyon', notes_acces: '  ' }))).toEqual({ libelle: 'Cuisine', adresse_chantier: 'Lyon', notes_acces: null })
  })
})

describe('affichage', () => {
  it('calcule initiales et lettre de groupe sans données inventées', () => {
    expect(initiales('DUPONT Jean')).toBe('DJ')
    expect(initiales('Bâti-Rhône SARL')).toBe('BS')
    expect(lettreDeGroupe('Élodie Martin')).toBe('E')
    expect(lettreDeGroupe('3F Habitat')).toBe('#')
  })
})
