import { Link } from 'react-router'

/** Pied de page du site vitrine Rudder. */
export function MarketingFooter() {
  return (
    <footer className="border-t border-border bg-bg">
      <div className="mx-auto max-w-[1280px] px-5 pt-14 pb-10 sm:px-8 lg:px-10 lg:pt-16">
        <div className="grid grid-cols-1 gap-10 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1fr]">
          {/* Colonne marque */}
          <div>
            <Link to="/" className="inline-flex items-center gap-3">
              <img
                src="/assets/logo-rudder-icon.svg"
                alt=""
                aria-hidden="true"
                className="size-7"
              />
              <span className="text-[22px] font-extrabold tracking-tight text-text">RUDDER</span>
            </Link>
            <p className="mt-4 text-[13px] leading-relaxed text-secondary">
              Gardez le cap sur votre métier.
              <br />
              L’assistant des pros qui bougent.
            </p>
          </div>

          {/* Colonne Produit */}
          <div>
            <h2 className="text-[13px] font-bold text-text">Produit</h2>
            <ul className="mt-4 space-y-2.5 text-xs text-secondary">
              <li>
                <Link to="/fonctionnalites" className="transition-colors hover:text-text">
                  Fonctionnalités
                </Link>
              </li>
              <li>
                <Link to="/comment-ca-marche" className="transition-colors hover:text-text">
                  Comment ça marche
                </Link>
              </li>
              <li>
                <Link to="/tarifs" className="transition-colors hover:text-text">
                  Tarifs
                </Link>
              </li>
            </ul>
          </div>

          {/* Colonne Ressources */}
          <div>
            <h2 className="text-[13px] font-bold text-text">Ressources</h2>
            <ul className="mt-4 space-y-2.5 text-xs text-secondary">
              <li>
                <a href="/#faq" className="transition-colors hover:text-text">
                  Questions fréquentes
                </a>
              </li>
              <li>
                <a
                  href="mailto:contact@rudder.app"
                  className="transition-colors hover:text-text"
                >
                  Nous contacter
                </a>
              </li>
              <li>
                <Link to="/app/connexion" className="transition-colors hover:text-text">
                  Se connecter
                </Link>
              </li>
            </ul>
          </div>

          {/* Colonne Informations légales */}
          <div>
            <h2 className="text-[13px] font-bold text-text">Informations légales</h2>
            <ul className="mt-4 space-y-2.5 text-xs text-secondary">
              <li>
                <Link to="/app/confidentialite" className="transition-colors hover:text-text">
                  Mentions légales
                </Link>
              </li>
              <li>
                <Link to="/app/confidentialite" className="transition-colors hover:text-text">
                  Confidentialité
                </Link>
              </li>
              <li>
                <Link to="/app/confidentialite" className="transition-colors hover:text-text">
                  Conditions d’utilisation
                </Link>
              </li>
            </ul>
          </div>
        </div>

        {/* Barre inférieure */}
        <div className="mt-12 flex flex-col items-start justify-between gap-3 border-t border-border pt-6 text-[11px] text-secondary sm:flex-row sm:items-center">
          <p>© 2025 Rudder. Tous droits réservés.</p>
          <p>Pensé pour le terrain. Conçu pour avancer.</p>
        </div>
      </div>
    </footer>
  )
}
