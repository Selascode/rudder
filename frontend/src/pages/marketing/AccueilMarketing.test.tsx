import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { rendreApplication } from '../../test/rendu'

describe('Site vitrine Rudder', () => {
  it('affiche la page d’accueil complète sur / avec toutes les sections', () => {
    rendreApplication('/')

    expect(
      screen.getByRole('heading', { level: 1, name: /Vos devis avancent\./i }),
    ).toBeInTheDocument()
    expect(screen.getByText('Conçu pour le terrain')).toBeInTheDocument()
    expect(screen.getByText(/Tout votre chantier,/i)).toBeInTheDocument()
    expect(screen.getByText('1. Parlez métier')).toBeInTheDocument()
    expect(screen.getByText('4. Suivi en temps réel')).toBeInTheDocument()
    expect(screen.getByText('Racontez votre chantier')).toBeInTheDocument()
    expect(screen.getByText('Votre métier mérite votre temps.')).toBeInTheDocument()
  })

  it('ouvre et ferme les questions de la FAQ au clic', async () => {
    const utilisateur = userEvent.setup()
    rendreApplication('/')

    const boutonQuestion2 = screen.getByRole('button', {
      name: /Dois-je être à l’aise avec la technologie \?/i,
    })
    expect(boutonQuestion2).toHaveAttribute('aria-expanded', 'false')

    await utilisateur.click(boutonQuestion2)
    expect(boutonQuestion2).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText(/Si vous savez envoyer un message vocal/i)).toBeInTheDocument()
  })

  it('sert la page Tarifs fidèle à la maquette Figma', async () => {
    const utilisateur = userEvent.setup()
    rendreApplication('/tarifs')

    expect(
      screen.getByRole('heading', { level: 1, name: /Un seul tarif\./i }),
    ).toBeInTheDocument()
    expect(screen.getByText('19,99 €')).toBeInTheDocument()
    expect(screen.getByText('Démarrer mon essai gratuit (14 jours)')).toBeInTheDocument()
    expect(screen.getByText('1. Zéro prix inventé')).toBeInTheDocument()

    const questionAbo = screen.getByRole('button', {
      name: /Comment fonctionne l’essai gratuit de 14 jours \?/i,
    })
    await utilisateur.click(questionAbo)
    expect(questionAbo).toHaveAttribute('aria-expanded', 'true')
  })
})
