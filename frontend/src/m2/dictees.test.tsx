import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { definirJeton } from '../auth/jeton'
import { getParChemin, jetonDeTest, rendreApplication, reponseApi } from '../test/rendu'
import { ajouterCapture, compterCaptures, type Demande, viderCaptures } from './file'
import type { DemandeDetail } from './requetes'

vi.mock('../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn() } }))
const POST = vi.mocked(api.POST)
const GET = vi.mocked(api.GET)

const connecte = { statut: 'connecte' as const }
const consentement = (type: string) => ({ id: type, type_consentement: type, version_document: '2026-11', accepte_le: '2026-11-26T09:00:00Z', revoque_le: null })
const consentements = ['CGU', 'POLITIQUE_CONFIDENTIALITE', 'TRAITEMENT_VOCAL_IA'].map(consentement)
const moi = { utilisateur: { prenom: 'Camille' }, entreprise: { nom_commercial: 'Atelier', profil_complet: true } }

const maintenant = new Date().toISOString()
const demande = (statut: Demande['statut'], plus: Partial<Demande> = {}): Demande => ({
  id: 'dem-1', idempotency_key: 'cle-1', type_source: 'ECRIT', statut, devis_id: null, erreur_message: null, nb_tentatives: 1, created_at: maintenant, updated_at: maintenant, ...plus,
})
const detail = (statut: DemandeDetail['statut'], plus: Partial<DemandeDetail> = {}): DemandeDetail => ({
  ...demande(statut), texte: null, duree_secondes: null, audio_disponible: false, client_cite: null, type_client_cite: null, adresse_citee: null, signalements: [], ...plus,
})

/** Corps multipart des POST /demandes, dans l'ordre. */
const envoyes: FormData[] = []
type Reponse = ReturnType<typeof reponseApi>
/** POST simulé ; `demandes` décide du sort de chaque envoi de dictée. */
function serveur(demandes: (corps: FormData) => Promise<Reponse>, autres: (chemin: string) => Promise<Reponse> = () => Promise.resolve(reponseApi(404, {}))) {
  POST.mockImplementation(((chemin: string, options?: { bodySerializer?: () => FormData }) => {
    if (chemin !== '/demandes' || !options?.bodySerializer) return autres(chemin)
    const corps = options.bodySerializer()
    envoyes.push(corps)
    return demandes(corps)
  }) as never)
}
const recue = (statut: Demande['statut'] = 'ENVOYE') => () => Promise.resolve(reponseApi(202, demande(statut)))
const horsLigne = () => Promise.reject(new TypeError('Failed to fetch'))

beforeEach(async () => {
  POST.mockReset()
  GET.mockReset()
  envoyes.length = 0
  await viderCaptures()
  definirJeton(jetonDeTest())
})
afterEach(() => definirJeton(null))

describe('E09 — Saisie de texte', () => {
  const ouvrir = async () => {
    const rendu = rendreApplication('/devis/nouveau', connecte)
    await userEvent.click(await screen.findByRole('radio', { name: 'Écrit (clavier)' }))
    expect(screen.getByRole('heading', { name: 'Saisie de texte' })).toBeInTheDocument()
    return rendu
  }

  it('enregistre le texte, l’envoie puis ouvre le suivi de la dictée', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': consentements, '/demandes/{demande_id}': detail('ENVOYE', { texte: 'Pose de 3 prises' }) }) as never)
    serveur(recue())
    const { routeur } = await ouvrir()
    await userEvent.type(screen.getByLabelText('Description des travaux'), 'Pose de 3 prises')
    expect(screen.getByText(/^16 \/ 2\s000$/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))

    expect(await screen.findByRole('heading', { name: 'Suivi de la dictée' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/devis/dictees/dem-1')
    expect(envoyes).toHaveLength(1)
    expect(envoyes[0]!.get('type_source')).toBe('ECRIT')
    expect(envoyes[0]!.get('texte')).toBe('Pose de 3 prises')
    expect(await compterCaptures()).toBe(0)
  })

  it('refuse un texte vide, sans rien envoyer', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': consentements }) as never)
    await ouvrir()
    await userEvent.type(screen.getByLabelText('Description des travaux'), '   ')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect(await screen.findByText('Décrivez les travaux à chiffrer.')).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
    expect(await compterCaptures()).toBe(0)
  })

  it('limite la saisie à 2 000 caractères, comme l’API', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': consentements }) as never)
    await ouvrir()
    expect(screen.getByLabelText('Description des travaux')).toHaveAttribute('maxLength', '2000')
    expect(screen.getByLabelText('Guide de dictée sur ordinateur')).toBeInTheDocument()
  })

  it('sans réseau : la dictée attend sur le téléphone, « Réessayer » la renvoie avec la même clé', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': consentements, '/demandes/{demande_id}': detail('ENVOYE') }) as never)
    serveur(horsLigne)
    const { routeur } = await ouvrir()
    await userEvent.type(screen.getByLabelText('Description des travaux'), 'Peinture du salon')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))

    expect(await screen.findByText('En attente d’envoi')).toBeInTheDocument()
    expect(screen.getByText('À envoyer').closest('li')).toHaveAttribute('aria-current', 'step')
    expect(await compterCaptures()).toBe(1)

    const reessayer = await screen.findByRole('button', { name: 'Réessayer' }) // « Envoi… » tant que le premier envoi échoue
    serveur(recue())
    await userEvent.click(reessayer)
    expect(await screen.findByRole('heading', { name: 'Suivi de la dictée' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/devis/dictees/dem-1')
    expect(envoyes.map((c) => c.get('idempotency_key'))).toEqual([envoyes[0]!.get('idempotency_key'), envoyes[0]!.get('idempotency_key')])
    expect(await compterCaptures()).toBe(0)
  })

  it('part toute seule au retour du réseau, l’écran passe au suivi', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': consentements, '/demandes': [], '/demandes/{demande_id}': detail('ENVOYE') }) as never)
    serveur(horsLigne)
    const { routeur } = await ouvrir()
    await userEvent.type(screen.getByLabelText('Description des travaux'), 'Peinture du salon')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect(await screen.findByText('En attente d’envoi')).toBeInTheDocument()

    serveur(recue())
    window.dispatchEvent(new Event('online'))
    expect(await screen.findByRole('heading', { name: 'Suivi de la dictée' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/devis/dictees/dem-1')
  })

  it('refus du serveur (403) : message, lien vers le consentement, suppression possible', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': consentements }) as never)
    serveur(() => Promise.resolve(reponseApi(403, { detail: 'Consentement à la dictée requis : créer le devis à la main.' })))
    await ouvrir()
    await userEvent.type(screen.getByLabelText('Description des travaux'), 'Peinture du salon')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Consentement à la dictée requis')
    expect(screen.getByRole('link', { name: 'Revoir mon consentement à la dictée' })).toHaveAttribute('href', '/consentement-dictee')
    await userEvent.click(screen.getByRole('button', { name: 'Supprimer cette dictée' }))
    expect(await screen.findByRole('radiogroup', { name: 'Mode de saisie' })).toBeInTheDocument()
    expect(await compterCaptures()).toBe(0)
  })
})

describe('E08 — Capture vocale', () => {
  /** MediaRecorder minimal : `stop()` livre un morceau d'audio puis déclenche `onstop`. */
  class FauxRecorder {
    static isTypeSupported = (format: string) => format === 'audio/webm'
    state: RecordingState = 'inactive'
    mimeType = 'audio/webm'
    ondataavailable: ((e: { data: Blob }) => void) | null = null
    onstop: (() => void) | null = null
    start() {
      this.state = 'recording'
    }
    pause() {
      this.state = 'paused'
    }
    resume() {
      this.state = 'recording'
    }
    stop() {
      this.state = 'inactive'
      this.ondataavailable?.({ data: new Blob(['son'], { type: 'audio/webm' }) })
      this.onstop?.()
    }
  }
  const piste = { stop: vi.fn() }
  const getUserMedia = vi.fn()

  beforeEach(() => {
    getUserMedia.mockReset()
    piste.stop.mockReset()
    vi.stubGlobal('MediaRecorder', FauxRecorder)
    vi.stubGlobal('navigator', { ...navigator, mediaDevices: { getUserMedia } })
    GET.mockImplementation(getParChemin({ '/consentements': consentements, '/demandes/{demande_id}': detail('ENVOYE', { type_source: 'VOCAL' }) }) as never)
  })
  afterEach(() => vi.unstubAllGlobals())

  it('enregistre, met en pause, puis envoie l’audio avec sa durée', async () => {
    getUserMedia.mockResolvedValue({ getTracks: () => [piste] })
    serveur(recue())
    const { routeur } = rendreApplication('/devis/nouveau', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Démarrer l’enregistrement' }))
    expect(await screen.findByText('Enregistrement en cours')).toBeInTheDocument()
    expect(getUserMedia).toHaveBeenCalledWith({ audio: true })

    await userEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(screen.getByText('En pause')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Reprendre' }))
    await userEvent.click(screen.getByRole('button', { name: 'Terminer et analyser' }))

    expect(await screen.findByRole('heading', { name: 'Suivi de la dictée' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/devis/dictees/dem-1')
    const corps = envoyes[0]!
    expect(corps.get('type_source')).toBe('VOCAL')
    expect(corps.get('duree_secondes')).toBe('1') // jamais 0 : le serveur exige une durée
    expect(corps.get('fichier')).toBeInstanceOf(Blob)
    expect(piste.stop).toHaveBeenCalled() // micro libéré
  })

  it('anime le bouton micro pendant l’enregistrement et arrête l’animation en pause ou à la fin', async () => {
    getUserMedia.mockResolvedValue({ getTracks: () => [piste] })
    rendreApplication('/devis/nouveau', connecte)

    const demarrer = await screen.findByRole('button', { name: 'Démarrer l’enregistrement' })
    expect(demarrer).toHaveAttribute('data-animation', 'arret')
    expect(screen.queryByTestId('onde-enregistrement-1')).not.toBeInTheDocument()

    await userEvent.click(demarrer)
    const arreter = await screen.findByRole('button', { name: 'Arrêter l’enregistrement' })
    expect(arreter).toHaveAttribute('data-animation', 'active')
    expect(screen.getByTestId('onde-enregistrement-1')).toBeInTheDocument()
    expect(screen.getByTestId('onde-enregistrement-2')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Pause' }))
    expect(screen.getByRole('button', { name: 'Arrêter l’enregistrement' })).toHaveAttribute('data-animation', 'arret')
    expect(screen.queryByTestId('onde-enregistrement-1')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Reprendre' }))
    expect(screen.getByRole('button', { name: 'Arrêter l’enregistrement' })).toHaveAttribute('data-animation', 'active')

    await userEvent.click(screen.getByRole('button', { name: 'Arrêter l’enregistrement' }))
    expect(await screen.findByText('Enregistrement terminé')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Démarrer l’enregistrement' })).toHaveAttribute('data-animation', 'arret')
    expect(screen.queryByTestId('onde-enregistrement-1')).not.toBeInTheDocument()
  })

  it('« Recommencer » efface l’enregistrement sans rien envoyer', async () => {
    getUserMedia.mockResolvedValue({ getTracks: () => [piste] })
    rendreApplication('/devis/nouveau', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Démarrer l’enregistrement' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Recommencer' }))
    expect(screen.getByText('Appuyez pour parler')).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
    expect(await compterCaptures()).toBe(0)
  })

  it('micro refusé : message clair et passage à l’écrit', async () => {
    getUserMedia.mockRejectedValue(new DOMException('refus', 'NotAllowedError'))
    rendreApplication('/devis/nouveau', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Démarrer l’enregistrement' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Accès au micro refusé')
    await userEvent.click(screen.getByRole('button', { name: 'Passer à l’écrit' }))
    expect(screen.getByRole('heading', { name: 'Saisie de texte' })).toBeInTheDocument()
    expect(screen.getByLabelText('Description des travaux')).toBeInTheDocument()
  })

  it('navigateur sans enregistrement : propose l’écrit', async () => {
    vi.stubGlobal('MediaRecorder', undefined)
    rendreApplication('/devis/nouveau', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Démarrer l’enregistrement' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('ne permet pas d’enregistrer')
    expect(getUserMedia).not.toHaveBeenCalled()
  })
})

describe('Suivi de la dictée (US-09)', () => {
  const etape = (libelle: string) => screen.getByText(libelle, { selector: 'li *' }).closest('li')

  it('en cours : étapes à jour et transcription affichée', async () => {
    GET.mockImplementation(getParChemin({ '/demandes/{demande_id}': detail('EXTRACTION', { type_source: 'VOCAL', texte: '3 prises électriques' }) }) as never)
    rendreApplication('/devis/dictees/dem-1', connecte)
    expect(await screen.findByText('Lecture des lignes et des quantités')).toBeInTheDocument()
    expect(etape('Transcription')).toHaveTextContent('terminée')
    expect(etape('Extraction')).toHaveAttribute('aria-current', 'step')
    expect(etape('Prêt à valider')).toHaveTextContent('à venir')
    expect(screen.getByText('3 prises électriques')).toBeInTheDocument()
  })

  it('prête : « Vérifier le devis » ouvre la révision guidée à l’étape 1 (DEC-051)', async () => {
    GET.mockImplementation(getParChemin({ '/demandes/{demande_id}': detail('PRET', { devis_id: 'devis-9' }) }) as never)
    const { routeur } = rendreApplication('/devis/dictees/dem-1', connecte)
    expect(await screen.findByRole('link', { name: 'Voir tout le devis' })).toHaveAttribute('href', '/devis/devis-9')
    await userEvent.click(screen.getByRole('button', { name: 'Vérifier le devis' }))
    expect(routeur.state.location.pathname).toBe('/devis/devis-9/revision/1')
  })

  it('prête mais brouillon supprimé : le dit, sans bouton', async () => {
    GET.mockImplementation(getParChemin({ '/demandes/{demande_id}': detail('PRET') }) as never)
    rendreApplication('/devis/dictees/dem-1', connecte)
    expect(await screen.findByText('Le brouillon issu de cette dictée a été supprimé.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Vérifier le devis' })).not.toBeInTheDocument()
  })

  it('en erreur : message, « Réessayer » relance le traitement, création manuelle proposée', async () => {
    GET.mockImplementation(getParChemin({ '/demandes/{demande_id}': detail('ERREUR', { erreur_message: 'Transcription impossible.' }) }) as never)
    POST.mockResolvedValue(reponseApi(200, detail('ENVOYE')) as never)
    rendreApplication('/devis/dictees/dem-1', connecte)
    expect(await screen.findByRole('alert')).toHaveTextContent('Transcription impossible.')
    expect(etape('Extraction')).toHaveTextContent('en échec')
    expect(screen.getByRole('link', { name: 'Créer le devis à la main' })).toHaveAttribute('href', '/devis/catalogue')

    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    expect(POST).toHaveBeenCalledWith('/demandes/{demande_id}/reessayer', { params: { path: { demande_id: 'dem-1' } } })
    expect(await screen.findByRole('status')).toHaveTextContent('En file d’attente')
  })

  it('« Réessayer » refusé faute de consentement : lien vers le consentement', async () => {
    GET.mockImplementation(getParChemin({ '/demandes/{demande_id}': detail('ERREUR', { erreur_message: 'Consentement retiré.' }) }) as never)
    POST.mockResolvedValue(reponseApi(403, { detail: 'Consentement à la dictée requis.' }) as never)
    rendreApplication('/devis/dictees/dem-1', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Réessayer' }))
    expect(await screen.findByText('Consentement à la dictée requis.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Revoir mon consentement à la dictée' })).toHaveAttribute('href', '/consentement-dictee')
  })
})

describe('Dictées à suivre (DEC-040)', () => {
  const ancienne = new Date(Date.now() - 8 * 24 * 3600 * 1000).toISOString()

  it('liste les dictées du téléphone puis celles en cours ou en erreur récente', async () => {
    serveur(horsLigne)
    await ajouterCapture({ type_source: 'VOCAL', duree_secondes: 3, audio: new Blob(['son']) })
    GET.mockImplementation(
      getParChemin({
        '/demandes': [
          demande('EXTRACTION', { id: 'a' }),
          demande('ERREUR', { id: 'b', type_source: 'VOCAL' }),
          demande('ERREUR', { id: 'c', created_at: ancienne }),
          demande('PRET', { id: 'd' }),
        ],
      }) as never,
    )
    rendreApplication('/devis/dictees', connecte)
    const telephone = await screen.findByRole('region', { name: 'Sur ce téléphone' })
    expect(within(telephone).getByText(/En attente d’envoi/)).toBeInTheDocument()
    expect(within(telephone).getByRole('button', { name: 'Envoyer maintenant' })).toBeInTheDocument()

    const traitement = screen.getByRole('region', { name: 'Traitement' })
    const liens = await within(traitement).findAllByRole('link')
    expect(liens.map((l) => l.getAttribute('href'))).toEqual(['/devis/dictees/a', '/devis/dictees/b'])
    expect(liens[0]).toHaveTextContent('Analyse en cours')
    expect(liens[1]).toHaveTextContent('En erreur')
  })

  it('rien à suivre : le dit', async () => {
    GET.mockImplementation(getParChemin({ '/demandes': [demande('PRET')] }) as never)
    rendreApplication('/devis/dictees', connecte)
    expect(await screen.findByText(/Aucune dictée en cours/)).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Sur ce téléphone' })).not.toBeInTheDocument()
  })

  it('dictée refusée : « Renvoyer » la remet dans la file et l’envoie', async () => {
    serveur(() => Promise.resolve(reponseApi(422, { detail: 'Audio illisible.' })))
    GET.mockImplementation(getParChemin({ '/demandes': [] }) as never)
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Texte' })
    rendreApplication('/devis/dictees', connecte)
    // La synchronisation à l'ouverture essuie le refus.
    expect(await screen.findByText('Audio illisible.')).toBeInTheDocument()
    serveur(recue())
    await userEvent.click(screen.getByRole('button', { name: 'Renvoyer' }))
    await vi.waitFor(async () => expect(await compterCaptures()).toBe(0))
    expect(envoyes).toHaveLength(2)
  })
})

describe('Bandeau de la liste des devis', () => {
  const chemins = (demandes: Demande[]) => getParChemin({ '/me': moi, '/devis': [], '/demandes': demandes })

  it('résume les dictées à suivre et mène à leur liste', async () => {
    serveur(horsLigne)
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Texte' })
    GET.mockImplementation(chemins([demande('ENVOYE', { id: 'a' }), demande('TRANSCRIPTION', { id: 'b' }), demande('ERREUR', { id: 'c' })]) as never)
    const { routeur } = rendreApplication('/devis', connecte)
    const bandeau = await screen.findByRole('link', { name: /1 dictée en attente d’envoi · 2 dictées en cours · 1 en erreur/ })
    await userEvent.click(bandeau)
    expect(routeur.state.location.pathname).toBe('/devis/dictees')
  })

  it('absent quand il n’y a rien à suivre', async () => {
    GET.mockImplementation(chemins([demande('PRET')]) as never)
    rendreApplication('/devis', connecte)
    await vi.waitFor(() => expect(GET).toHaveBeenCalledWith('/demandes'))
    expect(screen.queryByRole('link', { name: /dictée/ })).not.toBeInTheDocument()
  })
})

describe('Déconnexion avec des dictées non envoyées', () => {
  beforeEach(() => GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': consentements }) as never))

  it('avertit qu’elles seront effacées ; « Annuler » garde la session', async () => {
    serveur(horsLigne)
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Texte' })
    const { session } = rendreApplication('/accueil', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Menu' }))
    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }))
    expect(await screen.findByText('Une dictée n’a pas été envoyée : elle sera effacée de ce téléphone.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Annuler' }))
    expect(session.deconnecter).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }))
    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter quand même' }))
    expect(session.deconnecter).toHaveBeenCalledOnce()
  })

  it('sans dictée en attente : déconnexion directe', async () => {
    const { session } = rendreApplication('/accueil', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Menu' }))
    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }))
    expect(session.deconnecter).toHaveBeenCalledOnce()
    expect(screen.queryByText(/sera effacée/)).not.toBeInTheDocument()
  })
})
