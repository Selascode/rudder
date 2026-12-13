import { type ReactNode, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { useSessionOptionnelle } from '../auth/contexte'
import { Icone, type NomIcone } from './Icone'
import { cx } from './classes'

const LIENS_PC: Array<{ vers: string; libelle: string; icone: NomIcone; horsLigne?: boolean }> = [
  { vers: '/accueil', libelle: 'Accueil', icone: 'grille', horsLigne: true },
  { vers: '/devis/nouveau', libelle: 'Nouveau devis', icone: 'micro', horsLigne: true },
  { vers: '/devis', libelle: 'Devis', icone: 'documentValide', horsLigne: true },
  { vers: '/factures', libelle: 'Factures', icone: 'document' },
  { vers: '/clients', libelle: 'Clients', icone: 'repertoire', horsLigne: true },
  { vers: '/catalogue', libelle: 'Catalogue', icone: 'liste', horsLigne: true },
  { vers: '/planning', libelle: 'Planning', icone: 'calendrier' },
  { vers: '/parametres', libelle: 'Paramètres', icone: 'parametres' },
  { vers: '/mon-compte', libelle: 'Mon compte', icone: 'utilisateur' },
]

function useEstDesktop(): boolean {
  const lire = () =>
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(min-width: 1024px)').matches

  const [desktop, setDesktop] = useState(lire)

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
    const mq = window.matchMedia('(min-width: 1024px)')
    const maj = () => setDesktop(mq.matches)
    maj()
    mq.addEventListener('change', maj)
    return () => mq.removeEventListener('change', maj)
  }, [])

  return desktop
}

/**
 * Gabarit PC D00 : transparent sur mobile (< 1024px) afin de préserver la PWA terrain,
 * barre latérale fixe #17243A et zone de travail élargie sur ordinateur.
 */
export function GabaritApplication({ children, actif = true }: { children: ReactNode; actif?: boolean }) {
  const desktop = useEstDesktop()
  const location = useLocation()
  const session = useSessionOptionnelle()

  if (!actif || !desktop) return <>{children}</>

  const chemin = location.pathname.replace(/^\/app/, '') || '/accueil'
  const horsLigne = session?.statut === 'hors-ligne'

  return (
    <div className="flex min-h-dvh bg-bg text-text">
      <aside
        aria-label="Navigation principale"
        className="sticky top-0 flex h-dvh w-64 shrink-0 flex-col justify-between bg-ink px-4 py-6 text-on-ink"
      >
        <div className="flex flex-col gap-6">
          <Link to="/accueil" className="flex items-center gap-3 px-2">
            <img src="/assets/logo-rudder-icon.svg" alt="" className="size-9 rounded-lg bg-surface p-1" />
            <div>
              <span className="block text-section font-extrabold tracking-tight">Rudder</span>
              <span className="block text-meta text-on-ink-muted">Espace artisan</span>
            </div>
          </Link>

          <nav aria-label="Menu ordinateur" className="flex flex-col gap-1">
            {LIENS_PC.map((item) => {
              const selectionne = chemin === item.vers || (item.vers !== '/accueil' && chemin.startsWith(`${item.vers}/`))
              const bloque = horsLigne && !item.horsLigne
              return (
                <Link
                  key={item.vers}
                  to={item.vers}
                  aria-current={selectionne ? 'page' : undefined}
                  className={cx(
                    'flex h-11 items-center gap-3 rounded-field px-3 text-libelle font-bold transition-colors',
                    selectionne
                      ? 'bg-primary text-text'
                      : bloque
                        ? 'text-on-ink-muted/60 hover:bg-on-ink-surface'
                        : 'text-on-ink-muted hover:bg-on-ink-surface hover:text-on-ink',
                  )}
                >
                  <Icone nom={item.icone} className={cx('size-5 shrink-0', selectionne ? 'text-text' : 'text-on-ink-muted')} />
                  <span>{item.libelle}</span>
                </Link>
              )
            })}
          </nav>
        </div>

        {session && (
          <button
            type="button"
            onClick={() => void session.deconnecter()}
            className="flex h-11 items-center gap-3 rounded-field px-3 text-libelle font-bold text-on-ink-muted transition-colors hover:bg-on-ink-surface hover:text-on-ink"
          >
            <Icone nom="sortie" className="size-5 shrink-0 text-on-ink-muted" />
            <span>Se déconnecter</span>
          </button>
        )}
      </aside>

      <div className="min-w-0 flex-1">
        <div className="mx-auto w-full max-w-6xl">{children}</div>
      </div>
    </div>
  )
}
