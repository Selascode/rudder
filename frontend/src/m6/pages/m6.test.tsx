import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { Devis } from '../../m5/devis'
import { reponseApi, rendreApplication } from '../../test/rendu'
import { copierTexte, partagerFichier, peutPartagerFichier, telechargerFichier } from '../partage'
import type { Envoi, EnvoiPrerempli } from '../requetes'
import { avecCsp } from './ApercuDevis'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() } }))
vi.mock('../partage', () => ({ copierTexte: vi.fn(), partagerFichier: vi.fn(), peutPartagerFichier: vi.fn(), telechargerFichier: vi.fn() }))
const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)
const connecte = { statut: 'connecte' as const }

const devisDe = (surcharges: Partial<Devis> = {}): Devis => ({
  id: 'd1', dossier_id: 'dos1', numero: 'D-2026-042', numero_dossier: 'D-2026-042', numero_version: 1, statut: 'VALIDE', mode_creation: 'MANUEL',
  objet: 'Salle de bain', client_id: 'c1', client_nom: 'Jean Martin', demande_source_id: null, notes: [], total_ht: '1735.00', total_ttc: '2047.00', created_at: '2026-11-20T09:00:00Z',
  valide_le: '2026-11-21T10:00:00Z', envoye_le: null, reponse_client_le: null, archive_le: null, chantier_id: null, chantier_libelle: null,
  date_emission: '2026-11-21', duree_validite_jours: 30, date_validite: '2026-12-21', delai_intervention: null, conditions_paiement: null,
  penalites_retard: null, mention_dechets: null, remise_globale: null, sous_total_ht: '1735.00', remise_globale_ht: '0.00', total_tva: '312.00',
  lignes: [], totaux_tva: [], versions: [{ id: 'd1', numero_version: 1, statut: 'VALIDE', archive_le: null }],
  blocages_validation: [], snapshot_legal: null, avenants: [], type_devis: 'STANDARD', relances_actives: true, ...surcharges,
})

const PREREMPLI: EnvoiPrerempli = {
  destinataire: 'jean.martin@exemple.fr',
  objet: 'Votre devis Salle de bain — Studio Lemoine',
  message: 'Bonjour,\n\nVeuillez trouver ci-joint notre devis D-2026-042.',
  nom_fichier: 'Devis-D-2026-042.pdf',
  envoyable: true,
}
const envoiDe = (surcharges: Partial<Envoi> = {}): Envoi => ({
  canal: 'EMAIL', destinataire: 'jean.martin@exemple.fr', lien: 'https://api.rudder.test/public/devis/jeton-public-de-test-0123456789abcdef',
  lien_expire_le: '2027-01-20T22:59:59Z', statut_devis: 'ENVOYE', ...surcharges,
})
const HTML = '<!DOCTYPE html><html><head><title>Devis</title></head><body><p>Studio Lemoine</p><script>alert(1)</script></body></html>'

function simulerApi({ devis = devisDe(), prerempli = PREREMPLI, pdf = true } = {}) {
  GET.mockImplementation(((chemin: string) => {
    const reponses: Record<string, unknown> = {
      '/devis/{devis_id}': devis,
      '/devis/{devis_id}/apercu': HTML,
      '/devis/{devis_id}/envoi': prerempli,
    }
    if (chemin === '/devis/{devis_id}/pdf') {
      return Promise.resolve(pdf ? reponseApi(200, new Blob(['%PDF-1.7'], { type: 'application/pdf' })) : reponseApi(503, { detail: 'Stockage des documents indisponible.' }))
    }
    return Promise.resolve(chemin in reponses ? reponseApi(200, reponses[chemin]) : reponseApi(404, { detail: 'Introuvable' }))
  }) as never)
}
/** Appels POST /envoyer pour un canal (corps lu sans assertion de type). */
const appels = (canal: string) => {
  const liste: unknown[][] = POST.mock.calls // surcharges d'openapi-fetch : appels typés `never`
  return liste.filter(([, options]) => {
    const corps: unknown = typeof options === 'object' && options !== null ? Reflect.get(options, 'body') : undefined
    return typeof corps === 'object' && corps !== null && Reflect.get(corps, 'canal') === canal
  })
}

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
  vi.mocked(copierTexte).mockResolvedValue(true)
  vi.mocked(peutPartagerFichier).mockReturnValue(true)
  vi.mocked(partagerFichier).mockResolvedValue('partage')
  vi.mocked(telechargerFichier).mockReset()
  URL.createObjectURL = vi.fn(() => 'blob:pdf-du-devis')
  URL.revokeObjectURL = vi.fn()
})
afterEach(() => vi.clearAllMocks())

describe('E12 — aperçu du devis', () => {
  it('depuis E10 validé : aperçu isolé, PDF complet, puis envoi', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/devis/d1', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Aperçu et envoi/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/apercu'))

    const cadre = await screen.findByTitle('Aperçu du devis D-2026-042')
    expect(cadre).toHaveAttribute('sandbox', 'allow-same-origin') // jamais allow-scripts
    expect(cadre.getAttribute('srcdoc')).toContain("default-src 'none'")
    expect(cadre.getAttribute('srcdoc')).toContain('Studio Lemoine')
    expect(GET).toHaveBeenCalledWith('/devis/{devis_id}/apercu', expect.objectContaining({ parseAs: 'text' }))

    const pdf = await screen.findByRole('link', { name: /PDF complet/ })
    expect(pdf).toHaveAttribute('href', 'blob:pdf-du-devis')
    expect(pdf).toHaveAttribute('target', '_blank')

    await userEvent.click(screen.getByRole('button', { name: /Envoyer le devis/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/envoyer'))
    expect(POST).not.toHaveBeenCalled() // ouvrir l'écran d'envoi n'envoie rien (RG_01)
  })

  it('réponse du client enregistrée : PDF seulement, aucun envoi proposé', async () => {
    simulerApi({ devis: devisDe({ statut: 'ACCEPTE' }) })
    rendreApplication('/devis/d1/apercu', connecte)
    expect(await screen.findByRole('link', { name: /PDF complet/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Envoyer le devis/ })).not.toBeInTheDocument()
  })

  it('brouillon : pas d’aperçu, retour à la révision', async () => {
    simulerApi({ devis: devisDe({ statut: 'BROUILLON', numero: null, numero_dossier: null }) })
    const { routeur } = rendreApplication('/devis/d1/apercu', connecte)
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
    expect(GET).not.toHaveBeenCalledWith('/devis/{devis_id}/apercu', expect.anything())
  })

  it('CSP ajoutée au document de l’iframe (l’en-tête du serveur ne s’applique pas à srcdoc)', () => {
    expect(avecCsp('<html><head><title>x</title></head></html>')).toMatch(/^<html><head><meta http-equiv="Content-Security-Policy" content="default-src 'none';/)
    expect(avecCsp('<p>x</p>')).toMatch(/^<meta http-equiv="Content-Security-Policy"/)
  })
})

describe('E13 — envoyer le devis', () => {
  it('prérempli par le serveur, envoyé par email avec les valeurs modifiées', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(200, envoiDe({ destinataire: 'autre@exemple.fr' })) as never)
    rendreApplication('/devis/d1/envoyer', connecte)
    expect(await screen.findByLabelText('Destinataire')).toHaveValue('jean.martin@exemple.fr')
    expect(screen.getByLabelText('Objet')).toHaveValue(PREREMPLI.objet)
    expect(screen.getByLabelText('Message')).toHaveValue(PREREMPLI.message)
    expect(screen.getByText('Devis-D-2026-042.pdf')).toBeInTheDocument()
    expect(screen.getByText(/2\s047,00\s€ TTC/)).toBeInTheDocument()
    expect(await screen.findByRole('img', { name: 'PDF prêt' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Information RGPD incluse' })).toBeInTheDocument()

    await userEvent.clear(screen.getByLabelText('Destinataire'))
    await userEvent.type(screen.getByLabelText('Destinataire'), ' autre@exemple.fr ')
    await userEvent.click(screen.getByRole('button', { name: /Envoyer par e-mail/ }))
    await waitFor(() => expect(POST).toHaveBeenCalledTimes(1))
    expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/envoyer', {
      params: { path: { devis_id: 'd1' } },
      body: { canal: 'EMAIL', destinataire: 'autre@exemple.fr', objet: PREREMPLI.objet, message: PREREMPLI.message },
    })
    expect(await screen.findByText(/Devis envoyé à autre@exemple.fr/)).toHaveTextContent('jusqu’au 20/01/2027')
  })

  it('sans adresse valide : rien ne part', async () => {
    simulerApi({ prerempli: { ...PREREMPLI, destinataire: null } })
    rendreApplication('/devis/d1/envoyer', connecte)
    expect(await screen.findByLabelText('Destinataire')).toHaveValue('')
    await userEvent.click(screen.getByRole('button', { name: /Envoyer par e-mail/ }))
    expect(await screen.findByText('Saisissez l’adresse email du client.')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Destinataire'), 'pas-une-adresse')
    await userEvent.click(screen.getByRole('button', { name: /Envoyer par e-mail/ }))
    expect(POST).not.toHaveBeenCalled()
  })

  it('email refusé par le relais (502) : message de l’API, le formulaire reste', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(502, { detail: 'L’email n’est pas parti : vérifiez l’adresse puis réessayez.' }) as never)
    rendreApplication('/devis/d1/envoyer', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Envoyer par e-mail/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('L’email n’est pas parti')
    expect(screen.getByLabelText('Destinataire')).toBeInTheDocument()
  })

  it('erreur 422 de l’API placée sous le champ', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(422, { detail: [{ loc: ['body', 'destinataire'], msg: 'Adresse refusée par le serveur' }] }) as never)
    rendreApplication('/devis/d1/envoyer', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Envoyer par e-mail/ }))
    expect(await screen.findByText('Adresse refusée par le serveur')).toBeInTheDocument()
  })

  it('copier le lien : confirmation, puis lien créé et copié', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(200, envoiDe({ canal: 'LIEN_PARTAGE', destinataire: 'Jean Martin' })) as never)
    rendreApplication('/devis/d1/envoyer', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Copier le lien/ }))
    const dialogue = screen.getByRole('alertdialog', { name: 'Créer le lien' })
    expect(dialogue).toHaveTextContent('marqué « Envoyé »')
    await userEvent.click(within(dialogue).getByRole('button', { name: 'Annuler' }))
    expect(POST).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('button', { name: /Copier le lien/ }))
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Créer le lien' }))
    await waitFor(() => expect(appels('LIEN_PARTAGE')).toHaveLength(1))
    expect(copierTexte).toHaveBeenCalledWith(envoiDe().lien)
    expect(await screen.findByText(/Lien copié/)).toBeInTheDocument()
    expect(screen.getByLabelText('Lien de consultation')).toHaveValue(envoiDe().lien)
  })

  it('copie refusée par le navigateur : lien affiché et second geste « Copier le lien »', async () => {
    simulerApi()
    vi.mocked(copierTexte).mockResolvedValue(false)
    POST.mockResolvedValue(reponseApi(200, envoiDe({ canal: 'LIEN_PARTAGE' })) as never)
    rendreApplication('/devis/d1/envoyer', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Copier le lien/ }))
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Créer le lien' }))
    expect(await screen.findByText(/Lien créé/)).toBeInTheDocument()
    vi.mocked(copierTexte).mockResolvedValue(true)
    await userEvent.click(screen.getByRole('button', { name: 'Copier le lien' }))
    expect(await screen.findByText(/Lien copié/)).toBeInTheDocument()
    expect(appels('LIEN_PARTAGE')).toHaveLength(1) // un seul lien, une seule trace
  })

  it('partager le PDF : feuille de partage d’abord, envoi compté seulement après', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(200, envoiDe({ canal: 'MANUEL', destinataire: 'Jean Martin' })) as never)
    rendreApplication('/devis/d1/envoyer', connecte)
    await screen.findByRole('img', { name: 'PDF prêt' })
    await userEvent.click(screen.getByRole('button', { name: /Partager le PDF/ }))
    await userEvent.click(within(screen.getByRole('alertdialog', { name: 'Partager' })).getByRole('button', { name: 'Partager' }))
    await waitFor(() => expect(appels('MANUEL')).toHaveLength(1))
    const [fichier, titre] = vi.mocked(partagerFichier).mock.calls[0]!
    expect([fichier.name, fichier.type, titre]).toEqual(['Devis-D-2026-042.pdf', 'application/pdf', 'Devis D-2026-042'])
    expect(vi.mocked(partagerFichier).mock.invocationCallOrder[0]).toBeLessThan(POST.mock.invocationCallOrder[0]!)
    expect(await screen.findByText(/PDF partagé : le devis est marqué envoyé/)).toBeInTheDocument()
  })

  it('partage annulé : rien n’est compté', async () => {
    simulerApi()
    vi.mocked(partagerFichier).mockResolvedValue('annule')
    rendreApplication('/devis/d1/envoyer', connecte)
    await screen.findByRole('img', { name: 'PDF prêt' })
    await userEvent.click(screen.getByRole('button', { name: /Partager le PDF/ }))
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Partager' }))
    expect(await screen.findByText(/Partage annulé : le devis n’est pas marqué envoyé/)).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('sans partage de fichiers (ordinateur) : téléchargement après confirmation', async () => {
    simulerApi()
    vi.mocked(peutPartagerFichier).mockReturnValue(false)
    POST.mockResolvedValue(reponseApi(200, envoiDe({ canal: 'MANUEL' })) as never)
    rendreApplication('/devis/d1/envoyer', connecte)
    await screen.findByRole('img', { name: 'PDF prêt' })
    await userEvent.click(screen.getByRole('button', { name: /Partager le PDF/ }))
    expect(screen.getByRole('alertdialog')).toHaveTextContent('Télécharger le PDF pour le transmettre vous-même')
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Télécharger' }))
    await waitFor(() => expect(appels('MANUEL')).toHaveLength(1))
    expect(telechargerFichier).toHaveBeenCalledTimes(1)
    expect(partagerFichier).not.toHaveBeenCalled()
    expect(await screen.findByText(/PDF téléchargé/)).toBeInTheDocument()
  })

  it('PDF indisponible : partage impossible, l’email reste possible', async () => {
    simulerApi({ pdf: false })
    rendreApplication('/devis/d1/envoyer', connecte)
    expect(await screen.findByText('Stockage des documents indisponible.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Partager le PDF/ })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Envoyer par e-mail/ })).toBeEnabled()
  })

  it('devis archivé : plus d’envoi possible', async () => {
    simulerApi({ devis: devisDe({ archive_le: '2026-11-30T10:00:00Z' }) })
    rendreApplication('/devis/d1/envoyer', connecte)
    expect(await screen.findByText('Ce devis est archivé : il ne s’envoie plus.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Envoyer par e-mail/ })).not.toBeInTheDocument()
    expect(GET).not.toHaveBeenCalledWith('/devis/{devis_id}/envoi', expect.anything())
  })
})
