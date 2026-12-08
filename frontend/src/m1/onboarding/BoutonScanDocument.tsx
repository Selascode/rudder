import { type ChangeEvent, useId } from 'react'
import { Icone } from '../../ui/Icone'
import { refusDocumentScan } from '../requetes'

/**
 * Déclencheur de scan IA d'un document administratif (E04 attestation décennale, E05 RIB).
 * Accepte photo (PNG/JPG) ou PDF ≤ 5 Mo ; la lecture se fait en mémoire côté serveur sans
 * enregistrement automatique (RG_01).
 */
export function BoutonScanDocument({
  libelle,
  sousTitre,
  forme = 'bloc',
  enCours,
  onFichier,
  onErreur,
}: {
  libelle: string
  sousTitre?: string
  forme?: 'bloc' | 'texte'
  enCours: boolean
  onFichier: (fichier: File) => void
  onErreur: (message: string) => void
}) {
  const id = useId()

  const choisir = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    const refus = refusDocumentScan(f)
    if (refus) {
      onErreur(refus)
      return
    }
    onFichier(f)
  }

  if (forme === 'texte') {
    return (
      <label
        htmlFor={id}
        className={`inline-flex min-h-12 cursor-pointer items-center gap-1.5 text-libelle font-bold text-accent ${enCours ? 'pointer-events-none opacity-60' : ''}`}
      >
        <Icone nom="scan" className="size-4 text-accent" />
        <input
          id={id}
          type="file"
          accept="image/png,image/jpeg,application/pdf"
          className="sr-only"
          disabled={enCours}
          onChange={choisir}
        />
        {enCours ? 'Analyse…' : libelle}
      </label>
    )
  }

  return (
    <label
      htmlFor={id}
      className={`flex min-h-16 cursor-pointer items-center gap-3 rounded-card border-[1.5px] border-dashed border-accent bg-primary-soft px-4 py-3 text-text ${enCours ? 'pointer-events-none opacity-60' : ''}`}
    >
      <span className="flex size-10 shrink-0 items-center justify-center rounded-[10px] bg-surface">
        <Icone nom="scan" className="size-5 text-accent" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-corps font-bold">{enCours ? 'Analyse du document…' : libelle}</span>
        {sousTitre && <span className="block text-meta text-secondary">{sousTitre}</span>}
      </span>
      <input
        id={id}
        type="file"
        accept="image/png,image/jpeg,application/pdf"
        className="sr-only"
        disabled={enCours}
        onChange={choisir}
      />
    </label>
  )
}
