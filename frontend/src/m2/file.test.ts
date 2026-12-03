import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { definirJeton } from '../auth/jeton'
import { jetonDeTest, reponseApi } from '../test/rendu'
import { ajouterCapture, compterCaptures, type Demande, demandeEnvoyee, remettreEnAttente, synchroniser, viderCaptures } from './file'

vi.mock('../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn() } }))
const POST = vi.mocked(api.POST)

const demande = (cle: string, id = `d-${cle}`): Demande => ({
  id, idempotency_key: cle, type_source: 'ECRIT', statut: 'ENVOYE', devis_id: null, erreur_message: null, nb_tentatives: 0, created_at: '2026-12-03T09:00:00Z', updated_at: '2026-12-03T09:00:00Z',
})

/** Corps multipart réellement envoyé, par appel (le `body` typé n'est qu'un leurre pour OpenAPI). */
const envoyes: FormData[] = []
const cleDe = (f: FormData | undefined) => f?.get('idempotency_key')

/** POST /demandes simulé : `reponse(cle)` décide du sort de chaque envoi. */
function serveur(reponse: (cle: string) => Promise<unknown>) {
  POST.mockImplementation(((_chemin: string, options: { bodySerializer: () => FormData }) => {
    const corps = options.bodySerializer()
    envoyes.push(corps)
    return reponse(String(corps.get('idempotency_key')))
  }) as never)
}
const recoit = () => serveur((cle) => Promise.resolve(reponseApi(202, demande(cle))))

/** Deux captures écrites, créées dans cet ordre (horodatages distincts). */
async function deuxCaptures() {
  vi.spyOn(Date, 'now').mockReturnValueOnce(1_000).mockReturnValueOnce(2_000)
  const premiere = await ajouterCapture({ type_source: 'ECRIT', texte: 'Première' })
  const seconde = await ajouterCapture({ type_source: 'ECRIT', texte: 'Seconde' })
  return { premiere, seconde }
}

beforeEach(async () => {
  POST.mockReset()
  envoyes.length = 0
  vi.restoreAllMocks()
  await viderCaptures()
  definirJeton(jetonDeTest())
})
afterEach(() => definirJeton(null))

describe('file locale des dictées (US-10, DEC-040)', () => {
  it('envoie le texte avec sa clé d’idempotence, puis efface la capture reçue', async () => {
    recoit()
    const cle = await ajouterCapture({ type_source: 'ECRIT', texte: 'Pose de 3 prises' })
    const recues = await synchroniser()
    expect(envoyes).toHaveLength(1)
    expect(Object.fromEntries(envoyes[0]!.entries())).toEqual({ idempotency_key: cle, type_source: 'ECRIT', texte: 'Pose de 3 prises' })
    expect(recues.get(cle)?.id).toBe(`d-${cle}`)
    expect(demandeEnvoyee(cle)?.id).toBe(`d-${cle}`)
    expect(await compterCaptures()).toBe(0)
  })

  it('envoie l’audio avec sa durée', async () => {
    recoit()
    await ajouterCapture({ type_source: 'VOCAL', audio: new Blob(['son'], { type: 'audio/webm' }), duree_secondes: 42 })
    await synchroniser()
    const corps = envoyes[0]!
    expect(corps.get('type_source')).toBe('VOCAL')
    expect(corps.get('duree_secondes')).toBe('42')
    expect(corps.get('fichier')).toBeInstanceOf(Blob)
    expect(corps.has('texte')).toBe(false)
  })

  it('envoie dans l’ordre de création', async () => {
    recoit()
    const { premiere, seconde } = await deuxCaptures()
    await synchroniser()
    expect(envoyes.map(cleDe)).toEqual([premiere, seconde])
  })

  it('sans réseau : garde tout et s’arrête à la première capture (pas de rafale inutile)', async () => {
    serveur(() => Promise.reject(new TypeError('Failed to fetch')))
    await deuxCaptures()
    expect((await synchroniser()).size).toBe(0)
    expect(envoyes).toHaveLength(1)
    expect(await compterCaptures()).toBe(2)
  })

  it.each([401, 500, 503])('réponse %i : capture gardée pour plus tard', async (statut) => {
    serveur(() => Promise.resolve(reponseApi(statut, { detail: 'Indisponible' })))
    const { premiere } = await deuxCaptures()
    await synchroniser()
    expect(envoyes.map(cleDe)).toEqual([premiere])
    expect(await compterCaptures()).toBe(2)

    recoit() // retour du réseau : la même clé est rejouée, sans doublon côté serveur
    await synchroniser()
    expect(envoyes.map(cleDe)).toEqual([premiere, premiere, expect.any(String)])
    expect(await compterCaptures()).toBe(0)
  })

  it('refus définitif (403) : capture gardée avec le message, les suivantes partent quand même', async () => {
    const { premiere, seconde } = await deuxCaptures()
    serveur((cle) =>
      Promise.resolve(cle === premiere ? reponseApi(403, { detail: 'Consentement requis : créer le devis à la main.' }) : reponseApi(202, demande(cle))),
    )
    const recues = await synchroniser()
    expect([...recues.keys()]).toEqual([seconde])
    expect(await compterCaptures()).toBe(1)

    // Pas renvoyée tant que l'artisan ne l'a pas remise dans la file.
    await synchroniser()
    expect(envoyes.map(cleDe)).toEqual([premiere, seconde])

    recoit()
    await remettreEnAttente(premiere)
    expect([...(await synchroniser()).keys()]).toEqual([premiere])
    expect(await compterCaptures()).toBe(0)
  })

  it('deux synchronisations simultanées n’envoient chaque capture qu’une fois', async () => {
    let repondre: () => void = () => undefined
    serveur((cle) => new Promise((ok) => (repondre = () => ok(reponseApi(202, demande(cle))))))
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Une seule fois' })
    const a = synchroniser()
    const b = synchroniser()
    await vi.waitFor(() => expect(envoyes).toHaveLength(1))
    repondre()
    await Promise.all([a, b])
    expect(envoyes).toHaveLength(1)
  })

  it('une passe en échec n’empêche pas les suivantes', async () => {
    POST.mockImplementation((() => Promise.resolve(undefined)) as never) // réponse inexploitable : la passe échoue
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Texte' })
    await expect(synchroniser()).rejects.toThrow()
    recoit()
    expect((await synchroniser()).size).toBe(1)
  })

  it('la déconnexion efface les captures du téléphone', async () => {
    await deuxCaptures()
    await viderCaptures()
    expect(await compterCaptures()).toBe(0)
  })
})
