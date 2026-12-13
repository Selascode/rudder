import { adresseEmail, dernierEmail, expect, extraire, test } from './outils'

test('envoi par email → le client signe → l’artisan voit la signature', async ({ artisan, page, browser, request, baseURL }) => {
  const emailClient = adresseEmail('client')
  const client = await artisan.creerClient({ email: emailClient })
  const devis = await artisan.devisValide(client.id, {
    lignes: [{ designation: 'Pose de carrelage', type_ligne: 'FORFAIT', unite: 'FORFAIT', quantite: '1', prix_unitaire_ht: '1000.00' }],
    acompte_pourcentage: '30',
  })

  await artisan.seConnecter(page)
  await page.goto(`/app/devis/${devis.id}/envoyer`)
  await expect(page.getByLabel('Destinataire')).toHaveValue(emailClient)
  await page.getByRole('button', { name: 'Envoyer par e-mail' }).click()
  await expect(page.getByText(`Devis envoyé à ${emailClient}.`, { exact: false })).toBeVisible()

  // Le client, sur un autre téléphone : il n'a que le lien reçu par email.
  const courriel = await dernierEmail(request, emailClient, /Votre devis/)
  const lien = extraire(courriel, /(https?:\/\/\S+\/public\/devis\/\S+)/)
  expect(new URL(lien).origin).toBe(baseURL)
  const contexteClient = await browser.newContext()
  const vue = await contexteClient.newPage()
  await vue.goto(lien)
  await expect(vue.getByRole('heading', { name: `Devis ${devis.numero}` })).toBeVisible()
  await expect(vue.getByText(/^1\s200,00\s€$/)).toBeVisible()
  const pdf = await contexteClient.request.get((await vue.getByRole('link', { name: /PDF/ }).getAttribute('href')) ?? '')
  expect(pdf.headers()['content-type']).toBe('application/pdf')

  await vue.getByRole('button', { name: 'Accepter et signer électroniquement' }).click()
  await vue.getByLabel('Nom et prénom du signataire').fill('Jeanne Martin')
  const zone = vue.getByLabel('Zone de signature')
  await zone.scrollIntoViewIfNeeded()
  const cadre = await zone.boundingBox()
  if (!cadre) throw new Error('zone de signature invisible')
  await vue.mouse.move(cadre.x + 40, cadre.y + 100)
  await vue.mouse.down()
  await vue.mouse.move(cadre.x + 120, cadre.y + 50, { steps: 8 })
  await vue.mouse.move(cadre.x + 200, cadre.y + 120, { steps: 8 })
  await vue.mouse.up()
  await vue.getByRole('checkbox', { name: /Bon pour accord/ }).check()
  await vue.getByRole('button', { name: /Recevoir par e-mail/ }).click()
  await expect(vue.getByText(/Code envoyé à/)).toBeVisible()

  const code = extraire(await dernierEmail(request, emailClient, /code/i), /\b(\d{6})\b/)
  const champCode = vue.getByLabel('Code de confirmation (6 chiffres)')
  const signer = vue.getByRole('button', { name: 'Signer et accepter' })
  await champCode.fill(code === '000000' ? '111111' : '000000')
  await signer.click()
  await expect(vue.getByText(/incorrect/)).toBeVisible()
  await champCode.fill(code)
  await signer.click()
  await expect(vue.getByText('Devis accepté et signé')).toBeVisible()
  await expect(vue.getByRole('link', { name: 'Télécharger le devis signé (PDF)' })).toBeVisible()
  await contexteClient.close()

  await page.goto(`/app/devis/${devis.id}/retour`)
  await expect(page.getByRole('heading', { name: 'Devis accepté' })).toBeVisible()
  await expect(page.getByText(/Signé par Jeanne Martin le/)).toBeVisible()
})
