import { randomUUID } from 'node:crypto'
import { type APIRequestContext, test as base, expect, type Page } from '@playwright/test'

/** Boîte aux lettres de test (service `mailpit` du docker-compose.yml). */
const MAILPIT = 'http://localhost:8025/api/v1'
const MOT_DE_PASSE = 'Chantier-Solide-2026!'
export const ADRESSE = '12 rue des Lilas, 69003 Lyon'

/** Profil légal complet : sans lui, aucun devis ne se valide. */
const PROFIL = {
  nom_commercial: 'Dupont Plomberie',
  forme_juridique: 'EI',
  immatriculation_registre: 'RM Lyon 123 456 789',
  adresse_siege: '1 rue des Artisans, 69001 Lyon',
  email_contact: 'contact@dupont-plomberie.example.com',
  telephone_contact: '0472000000',
  iban_rib: 'FR7630006000011234567890189',
  conditions_paiement_defaut: '30 % à la commande, solde à réception',
  regime_tva: 'ASSUJETTI',
  taux_tva_defaut: '20.00',
  numero_tva_intracom: 'FR12345678901',
  soumis_decennale: true,
  decennale_assureur: 'AXA France',
  decennale_assureur_adresse: '313 Terrasses de l’Arche, 92727 Nanterre',
  decennale_numero: 'POL-2026-0042',
  decennale_zone: 'France métropolitaine',
  mediateur_consommation: 'Médiation du bâtiment, 10 rue de la Paix, 75002 Paris',
}

export interface Devis {
  id: string
  numero: string | null
  total_ttc: string
}

export const adresseEmail = (prefixe: string) => `${prefixe}-${randomUUID().slice(0, 12)}@rudder-e2e.example.com`

/** Texte du dernier email reçu par cette adresse dont l'objet correspond. */
export async function dernierEmail(requetes: APIRequestContext, destinataire: string, objet: RegExp): Promise<string> {
  let id: string | undefined
  await expect
    .poll(
      async () => {
        const reponse = await requetes.get(`${MAILPIT}/search`, { params: { query: `to:"${destinataire}"` } })
        const { messages } = (await reponse.json()) as { messages: Array<{ ID: string; Subject: string }> }
        id = messages.find((m) => objet.test(m.Subject))?.ID
        return id
      },
      { message: `email ${objet} pour ${destinataire}` },
    )
    .toBeDefined()
  const message = (await (await requetes.get(`${MAILPIT}/message/${id}`)).json()) as { Text: string }
  return message.Text
}

export function extraire(texte: string, motif: RegExp): string {
  const trouve = motif.exec(texte)?.[1]
  if (!trouve) throw new Error(`${motif} introuvable dans :\n${texte}`)
  return trouve
}

/**
 * Artisan prêt à travailler : compte vérifié par le lien reçu, profil complet, dictée acceptée.
 * Préparé par l'API : chaque parcours ne joue à l'écran que ce qu'il contrôle.
 */
export class Artisan {
  readonly email = adresseEmail('artisan')
  private jeton = ''

  constructor(private readonly requetes: APIRequestContext) {}

  async api<T>(methode: 'POST' | 'PATCH', chemin: string, corps?: object): Promise<T> {
    const reponse = await this.requetes.fetch(`/api${chemin}`, {
      method: methode,
      data: corps,
      headers: this.jeton ? { Authorization: `Bearer ${this.jeton}` } : {},
    })
    if (!reponse.ok()) throw new Error(`${methode} ${chemin} : ${reponse.status()} ${await reponse.text()}`)
    return (await reponse.json()) as T
  }

  async inscrire(): Promise<void> {
    await this.api('POST', '/auth/register', {
      email: this.email,
      password: MOT_DE_PASSE,
      nom: 'Dupont',
      prenom: 'Marc',
      accepte_cgu: true,
      accepte_politique_confidentialite: true,
    })
    const token = extraire(await dernierEmail(this.requetes, this.email, /./), /token=([\w-]+)/)
    await this.api('POST', '/auth/verify-email', { token })
    const session = await this.api<{ access_token: string }>('POST', '/auth/login', { email: this.email, password: MOT_DE_PASSE })
    this.jeton = session.access_token
    const siret = Array.from({ length: 14 }, () => Math.floor(Math.random() * 10)).join('')
    await this.api('PATCH', '/entreprise', { ...PROFIL, siret })
    await this.api('POST', '/consentements', { type_consentement: 'TRAITEMENT_VOCAL_IA', version_document: '2026-11' })
  }

  creerClient(champs: object = {}): Promise<{ id: string }> {
    return this.api('POST', '/clients', {
      nom_ou_raison_sociale: 'Jeanne Martin',
      type_client: 'PARTICULIER',
      adresse_facturation: ADRESSE,
      ...champs,
    })
  }

  async devisValide(clientId: string, champs: { lignes: object[]; acompte_pourcentage?: string; remise_globale?: object }): Promise<Devis> {
    const { lignes, ...conditions } = champs
    const { id } = await this.api<Devis>('POST', '/devis', { client_id: clientId, objet: 'Salle de bain', lignes })
    if (Object.keys(conditions).length > 0) await this.api('PATCH', `/devis/${id}`, conditions)
    return this.api('POST', `/devis/${id}/valider`)
  }

  async seConnecter(page: Page): Promise<void> {
    await page.goto('/connexion')
    await page.getByLabel('Email', { exact: true }).fill(this.email)
    await page.getByLabel('Mot de passe', { exact: true }).fill(MOT_DE_PASSE)
    await page.getByRole('button', { name: 'Se connecter' }).click()
    await expect(page.getByRole('heading', { name: 'Bonjour Marc' })).toBeVisible()
  }
}

export const test = base.extend<{ artisan: Artisan }>({
  artisan: async ({ playwright, baseURL }, use) => {
    // Contexte à part : la session de l'API ne doit pas connecter le navigateur.
    const requetes = await playwright.request.newContext({ baseURL })
    const artisan = new Artisan(requetes)
    await artisan.inscrire()
    await use(artisan)
    await requetes.dispose()
  },
})
export { expect }
