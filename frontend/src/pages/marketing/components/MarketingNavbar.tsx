import { Menu, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { Link, useLocation } from 'react-router'

const LIENS_NAV = [
  { to: '/fonctionnalites', label: 'Fonctionnalités' },
  { to: '/comment-ca-marche', label: 'Comment ça marche' },
  { to: '/tarifs', label: 'Tarifs' },
] as const

/** Navigation fixe du site vitrine Rudder, responsive desktop et mobile. */
export function MarketingNavbar() {
  const [menuOuvert, setMenuOuvert] = useState(false)
  const location = useLocation()

  return (
    <header className="sticky top-0 z-50 border-b border-border bg-surface/95 backdrop-blur-md">
      <div className="mx-auto flex h-20 max-w-[1280px] items-center justify-between gap-4 px-5 sm:px-8 lg:h-[88px] lg:px-10">
        {/* Logo complet */}
        <Link
          to="/"
          aria-label="Rudder — Retour à l'accueil"
          className="inline-flex shrink-0 items-center focus-visible:rounded-field focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus"
          onClick={() => setMenuOuvert(false)}
        >
          <img
            src="/assets/logo-rudder-full.svg"
            alt="Rudder"
            className="h-9 w-auto sm:h-11"
          />
        </Link>

        {/* Liens centraux desktop */}
        <nav aria-label="Navigation principale" className="hidden items-center gap-4 lg:flex">
          {LIENS_NAV.map((lien) => {
            const actif = location.pathname === lien.to
            return (
              <Link
                key={lien.to}
                to={lien.to}
                className={
                  actif
                    ? 'inline-flex h-[38px] items-center justify-center rounded-pill bg-ink px-5 text-sm font-semibold text-primary transition-colors'
                    : 'inline-flex h-[38px] items-center justify-center rounded-pill px-4 text-sm font-semibold text-text transition-colors hover:text-accent'
                }
              >
                {lien.label}
              </Link>
            )
          })}
        </nav>

        {/* Actions desktop */}
        <div className="hidden items-center gap-3 lg:flex">
          <Link
            to="/app/connexion"
            className="inline-flex h-12 items-center justify-center rounded-pill px-5 text-sm font-bold text-text transition-colors hover:bg-bg"
          >
            Se connecter
          </Link>
          <Link
            to="/app/inscription"
            className="inline-flex h-12 items-center justify-center rounded-pill bg-primary px-6 text-sm font-bold text-text shadow-[0_8px_20px_rgb(67_191_162/0.32)] transition-transform hover:-translate-y-0.5 hover:opacity-95"
          >
            Essayer gratuitement
          </Link>
        </div>

        {/* Bouton menu mobile */}
        <button
          type="button"
          onClick={() => setMenuOuvert((ouvert) => !ouvert)}
          aria-expanded={menuOuvert}
          aria-controls="menu-mobile-marketing"
          aria-label={menuOuvert ? 'Fermer le menu' : 'Ouvrir le menu'}
          className="inline-flex size-11 items-center justify-center rounded-field border border-border bg-surface text-text transition-colors hover:bg-bg lg:hidden"
        >
          {menuOuvert ? <X className="size-5" aria-hidden="true" /> : <Menu className="size-5" aria-hidden="true" />}
        </button>
      </div>

      {/* Tiroir mobile */}
      <AnimatePresence>
        {menuOuvert && (
          <motion.div
            id="menu-mobile-marketing"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden border-t border-border bg-surface lg:hidden"
          >
            <div className="mx-auto flex max-w-[1280px] flex-col gap-2 px-5 py-5 sm:px-8">
              {LIENS_NAV.map((lien) => (
                <Link
                  key={lien.to}
                  to={lien.to}
                  onClick={() => setMenuOuvert(false)}
                  className="rounded-field px-3 py-3 text-base font-semibold text-text transition-colors hover:bg-bg hover:text-accent"
                >
                  {lien.label}
                </Link>
              ))}
              <div className="mt-3 flex flex-col gap-2.5 border-t border-border pt-4">
                <Link
                  to="/app/connexion"
                  onClick={() => setMenuOuvert(false)}
                  className="inline-flex h-12 items-center justify-center rounded-pill border border-border-control bg-surface px-5 text-sm font-bold text-text"
                >
                  Se connecter
                </Link>
                <Link
                  to="/app/inscription"
                  onClick={() => setMenuOuvert(false)}
                  className="inline-flex h-12 items-center justify-center rounded-pill bg-primary px-6 text-sm font-bold text-text shadow-[0_6px_18px_rgb(67_191_162/0.3)]"
                >
                  Essayer gratuitement
                </Link>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  )
}
