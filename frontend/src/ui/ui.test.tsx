import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { Bouton } from './Bouton'
import { CaseACocher } from './CaseACocher'
import { ChampTexte } from './ChampTexte'

describe('ChampTexte', () => {
  it('relie le libellé et annonce l’erreur', () => {
    render(<ChampTexte libelle="Email" erreur="Adresse invalide" />)
    const champ = screen.getByLabelText('Email')
    expect(champ).toHaveAttribute('aria-invalid', 'true')
    expect(champ).toHaveAccessibleDescription('Adresse invalide')
  })

  it('affiche puis masque un mot de passe', async () => {
    render(<ChampTexte libelle="Mot de passe" type="password" />)
    const champ = screen.getByLabelText('Mot de passe')
    expect(champ).toHaveAttribute('type', 'password')
    await userEvent.click(screen.getByRole('button', { name: 'Afficher' }))
    expect(champ).toHaveAttribute('type', 'text')
    await userEvent.click(screen.getByRole('button', { name: 'Masquer' }))
    expect(champ).toHaveAttribute('type', 'password')
  })
})

describe('Bouton', () => {
  it('a une zone tactile d’au moins 48 px et se désactive pendant l’envoi', () => {
    render(<Bouton enCours>Se connecter</Bouton>)
    const bouton = screen.getByRole('button')
    expect(bouton.className).toContain('min-h-12')
    expect(bouton).toBeDisabled()
    expect(bouton).toHaveAttribute('aria-busy', 'true')
  })
})

describe('CaseACocher', () => {
  it('se coche au clic sur son texte', async () => {
    render(<CaseACocher>J’accepte les CGU</CaseACocher>)
    const caseCgu = screen.getByRole('checkbox', { name: 'J’accepte les CGU' })
    await userEvent.click(screen.getByText('J’accepte les CGU'))
    expect(caseCgu).toBeChecked()
  })
})
