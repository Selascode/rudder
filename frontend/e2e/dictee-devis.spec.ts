import { expect, test } from './outils'

// Phrase rendue par le simulateur de transcription, quel que soit l'audio :
// « 3 prises électriques, 2 heures de main-d'œuvre et 12,5 m2 de peinture. »
test('dictée au micro → révision guidée → devis validé', async ({ artisan, page }) => {
  await artisan.creerClient()
  await artisan.api('POST', '/prestations', { designation: 'Prises électriques', type_ligne: 'FOURNITURE', unite: 'UNITE', prix_unitaire_ht: '45.00' })
  await artisan.api('POST', '/prestations', { designation: 'Main-d’œuvre', type_ligne: 'MAIN_OEUVRE', unite: 'HEURE', prix_unitaire_ht: '48.00' })
  await artisan.seConnecter(page)

  await page.goto('/app/devis/nouveau')
  await page.getByRole('button', { name: 'Démarrer l’enregistrement' }).click()
  await expect(page.getByText('(00:02)')).toBeAttached()
  await page.getByRole('button', { name: 'Terminer et analyser' }).click()
  await page.getByRole('button', { name: 'Vérifier le devis' }).click({ timeout: 30_000 })

  await page.getByRole('radio', { name: /Jeanne Martin/ }).click()
  await page.getByRole('button', { name: 'Valider le client' }).click()
  await page.getByRole('button', { name: 'Valider le chantier' }).click()

  // Les deux prestations du catalogue arrivent avec leur prix.
  const designation = page.getByLabel('Désignation')
  const prix = page.getByLabel('Prix unitaire HT')
  const validerLigne = page.getByRole('button', { name: 'Valider la ligne' })
  await expect(designation).toHaveValue('Prises électriques')
  await expect(prix).toHaveValue('45,00')
  await validerLigne.click()
  await expect(designation).toHaveValue('Main-d’œuvre')
  await expect(prix).toHaveValue('48,00')
  await validerLigne.click()

  // RG_02 : la peinture n'est pas au catalogue, aucun prix n'est proposé.
  await expect(designation).toHaveValue('Peinture')
  await expect(prix).toHaveValue('')
  await prix.fill('20')
  await validerLigne.click()

  // RG_01 : rien n'est validé sans le geste de l'artisan. 3 × 45 + 2 × 48 + 12,5 × 20 = 481 € HT.
  await page.getByRole('button', { name: 'Récapitulatif' }).click()
  await expect(page.getByText('Tout est prêt : le devis peut être validé.')).toBeVisible()
  await expect(page.getByText(/^481,00\s€$/)).toBeVisible()
  await expect(page.getByText(/^577,20\s€$/)).toBeVisible()
  await page.getByRole('button', { name: 'Valider le devis' }).click()
  await expect(page.getByText(/Devis validé : n° D-\d{4}-001/)).toBeVisible()
})
