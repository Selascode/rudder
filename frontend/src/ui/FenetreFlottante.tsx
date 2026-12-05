import { type ReactNode, useEffect, useRef } from 'react'
import { createPortal } from 'react-dom'
import { Icone } from './Icone'

const FOCUSABLES = 'a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])'

/**
 * Fenêtre flottante au-dessus de l'écran (menu ☰ de l'accueil, DEC-053) : fond bleu nuit
 * translucide et flouté, carte qui apparaît depuis le haut (sans animation si l'appareil la
 * refuse). Modale accessible : focus gardé dans la fenêtre, Échap, clic sur le fond ou « ✕ »
 * pour fermer, focus rendu à l'élément d'origine, défilement de la page bloqué.
 */
export function FenetreFlottante({ titre, id, onFermer, children }: {
  titre: string
  id?: string
  onFermer: () => void
  children: ReactNode
}) {
  const carte = useRef<HTMLDivElement>(null)
  const fermer = useRef(onFermer)
  useEffect(() => {
    fermer.current = onFermer
  })

  useEffect(() => {
    const origine = document.activeElement
    const defilement = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    carte.current?.querySelector<HTMLElement>(FOCUSABLES)?.focus()

    const auClavier = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        fermer.current()
        return
      }
      if (e.key !== 'Tab' || !carte.current) return
      // Tabulation circulaire : le focus ne sort pas de la fenêtre.
      const elements = [...carte.current.querySelectorAll<HTMLElement>(FOCUSABLES)]
      const premier = elements[0]
      const dernier = elements[elements.length - 1]
      if (!premier || !dernier) return
      if (e.shiftKey && document.activeElement === premier) {
        e.preventDefault()
        dernier.focus()
      } else if (!e.shiftKey && document.activeElement === dernier) {
        e.preventDefault()
        premier.focus()
      }
    }
    document.addEventListener('keydown', auClavier)
    return () => {
      document.removeEventListener('keydown', auClavier)
      document.body.style.overflow = defilement
      if (origine instanceof HTMLElement) origine.focus()
    }
  }, [])

  return createPortal(
    <div className="fixed inset-0 z-50">
      <div
        aria-hidden="true"
        data-testid="fond-fenetre"
        onClick={onFermer}
        className="absolute inset-0 bg-ink/45 backdrop-blur-md motion-safe:animate-fondu"
      />
      <div
        ref={carte}
        id={id}
        role="dialog"
        aria-modal="true"
        aria-label={titre}
        className="relative mx-auto mt-4 flex max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-[440px] origin-top flex-col overflow-y-auto rounded-sheet bg-surface/95 p-5 text-text shadow-[0_24px_64px_rgb(23_36_58/0.35)] ring-1 ring-white/60 backdrop-blur-xl motion-safe:animate-apparition"
      >
        <div className="mb-3 flex items-center justify-between">
          <p className="text-section font-extrabold">{titre}</p>
          <button
            type="button"
            aria-label={`Fermer le ${titre.toLowerCase()}`}
            onClick={onFermer}
            className="flex size-12 items-center justify-center rounded-full bg-bg focus-visible:outline-2 focus-visible:outline-border-focus"
          >
            <Icone nom="croix" className="size-5 text-text" />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  )
}
