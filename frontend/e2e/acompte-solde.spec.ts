import type { Page } from '@playwright/test'
import { expect, test } from './outils'

/** Montant affiché (« 1 416,18 € ») en centimes entiers. */
const centimes = (texte: string) => Number(texte.replace(/[^\d-]/g, ''))

const total = async (page: Page) => centimes(await page.getByText('Total TTC', { exact: true }).locator('xpath=following-sibling::span').innerText())

async function emettre(page: Page, numero: RegExp) {
  await page.getByRole('button', { name: 'Émettre la facture' }).click()
  await page.getByRole('button', { name: 'Oui, émettre' }).click()
  await expect(page.getByText('Facture émise avec succès.')).toBeVisible()
  await expect(page.getByRole('heading', { name: numero })).toBeVisible()
}

test('acompte émis et réglé → facture finale nette de l’acompte', async ({ artisan, page }) => {
  // Deux taux de TVA, des centimes et une remise globale : le cas où un centime se perd.
  const client = await artisan.creerClient()
  const devis = await artisan.devisValide(client.id, {
    lignes: [
      { designation: 'Plomberie', type_ligne: 'FORFAIT', unite: 'FORFAIT', quantite: '1', prix_unitaire_ht: '1033.33', taux_tva: '10' },
      { designation: 'Meuble vasque', type_ligne: 'FORFAIT', unite: 'FORFAIT', quantite: '1', prix_unitaire_ht: '457.77', taux_tva: '20' },
    ],
    acompte_pourcentage: '30',
    remise_globale: { type: 'POURCENTAGE', valeur: '7.50' },
  })
  await artisan.api('POST', `/devis/${devis.id}/envoyer`, { canal: 'LIEN_PARTAGE' })
  await artisan.api('POST', `/devis/${devis.id}/accepter`)
  await artisan.seConnecter(page)

  await page.goto(`/app/devis/${devis.id}/retour`)
  await page.getByRole('button', { name: 'Facture d’acompte' }).click()
  await expect(page.getByRole('heading', { name: 'Facture brouillon' })).toBeVisible()
  const acompte = await total(page)
  expect(acompte).toBeGreaterThan(0)
  await emettre(page, /^F-\d{4}-001$/)
  await page.getByRole('button', { name: 'Enregistrer le paiement' }).click()
  await expect(page.getByText('Règlement enregistré.')).toBeVisible()
  await expect(page.getByText('Payée', { exact: true })).toBeVisible()

  await page.goto(`/app/devis/${devis.id}/retour`)
  await page.getByRole('button', { name: 'Créer la facture finale' }).click()
  await expect(page.getByRole('heading', { name: 'Facture brouillon' })).toBeVisible()
  await expect(page.getByText(/F-\d{4}-001/).first()).toBeVisible()
  expect(acompte + (await total(page))).toBe(centimes(devis.total_ttc))
  await emettre(page, /^F-\d{4}-002$/)

  // RG_05 : une facture émise n'offre plus ni suppression ni retrait de ligne.
  await expect(page.getByRole('button', { name: /Retirer|Supprimer/ })).toHaveCount(0)
})
