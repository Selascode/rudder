import { afterEach, describe, expect, it, vi } from 'vitest'
import { copierTexte, partagerFichier, peutPartagerFichier, telechargerFichier } from './partage'

const fichier = new File(['%PDF'], 'Devis-D-2026-042.pdf', { type: 'application/pdf' })

function definir(nom: 'share' | 'canShare' | 'clipboard', valeur: unknown) {
  Object.defineProperty(navigator, nom, { value: valeur, configurable: true, writable: true })
}

afterEach(() => {
  for (const nom of ['share', 'canShare', 'clipboard'] as const) Reflect.deleteProperty(navigator, nom)
  vi.useRealTimers()
})

describe('partage du devis', () => {
  it('partage de fichiers : seulement si le navigateur le permet pour ce fichier', () => {
    expect(peutPartagerFichier(fichier)).toBe(false)
    definir('share', vi.fn())
    definir('canShare', vi.fn(() => false))
    expect(peutPartagerFichier(fichier)).toBe(false)
    definir('canShare', vi.fn(() => true))
    expect(peutPartagerFichier(fichier)).toBe(true)
  })

  it('feuille refermée : « annule » ; autre échec : propagé', async () => {
    const share = vi.fn().mockResolvedValueOnce(undefined)
    definir('share', share)
    await expect(partagerFichier(fichier, 'Devis D-2026-042')).resolves.toBe('partage')
    expect(share).toHaveBeenCalledWith({ files: [fichier], title: 'Devis D-2026-042' })
    share.mockRejectedValueOnce(new DOMException('fermée', 'AbortError'))
    await expect(partagerFichier(fichier, 'x')).resolves.toBe('annule')
    share.mockRejectedValueOnce(new DOMException('refusé', 'NotAllowedError'))
    await expect(partagerFichier(fichier, 'x')).rejects.toThrow('refusé')
  })

  it('copie : false si le presse-papiers est absent ou refuse', async () => {
    await expect(copierTexte('lien')).resolves.toBe(false)
    definir('clipboard', { writeText: vi.fn().mockRejectedValue(new DOMException('refus', 'NotAllowedError')) })
    await expect(copierTexte('lien')).resolves.toBe(false)
    const writeText = vi.fn().mockResolvedValue(undefined)
    definir('clipboard', { writeText })
    await expect(copierTexte('lien')).resolves.toBe(true)
    expect(writeText).toHaveBeenCalledWith('lien')
  })

  it('téléchargement : lien temporaire au nom du fichier, URL libérée ensuite', () => {
    vi.useFakeTimers()
    URL.createObjectURL = vi.fn(() => 'blob:pdf')
    URL.revokeObjectURL = vi.fn()
    const clic = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    telechargerFichier(fichier)
    const lien = clic.mock.contexts[0]
    if (!(lien instanceof HTMLAnchorElement)) throw new Error('aucun lien cliqué')
    expect([lien.download, lien.getAttribute('href')]).toEqual(['Devis-D-2026-042.pdf', 'blob:pdf'])
    expect(document.querySelector('a[download]')).toBeNull()
    vi.runAllTimers()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:pdf')
    clic.mockRestore()
  })
})
