import { NavLink, Outlet } from 'react-router'
import { Bientot } from '../../ui/Bientot'
import { cx } from '../../ui/classes'
import { Icone, type NomIcone } from '../../ui/Icone'
import { useSessionEquipe } from '../session'
import { Logo, PanneauSombre } from './Trame'

const initiales = (nom: string): string =>
  nom
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((mot) => mot[0]?.toUpperCase() ?? '')
    .join('')

function Lien({ vers, icone, children }: { vers: string; icone: NomIcone; children: string }) {
  return (
    <NavLink
      to={vers}
      end
      className={({ isActive }) =>
        cx(
          'flex min-h-12 items-center gap-3 rounded-cta px-3 text-corps font-semibold whitespace-nowrap',
          'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
          isActive ? 'bg-on-ink-surface text-on-ink' : 'text-on-ink-muted hover:text-on-ink',
        )
      }
    >
      <Icone nom={icone} className="size-5" />
      {children}
    </NavLink>
  )
}

/** Gabarit PC du back-office (B01, B03) : barre latérale bleu nuit et contenu. */
export function Gabarit() {
  const { membre, deconnecter } = useSessionEquipe()
  return (
    <div className="flex min-h-dvh">
      <PanneauSombre className="sticky top-0 h-dvh w-62 gap-6 px-3 py-6">
        <div className="px-3">
          <Logo />
        </div>
        <NavLink
          to="/pilotes/nouveau"
          className="mx-1 flex h-12 items-center justify-center gap-2 rounded-cta bg-primary text-[15px] font-bold text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-on-ink"
        >
          <Icone nom="plus" className="size-5 text-text" />
          Nouveau pilote
        </NavLink>
        <nav aria-label="Back-office" className="flex flex-col gap-1">
          <Lien vers="/pilotes" icone="repertoire">Pilotes</Lien>
          <Lien vers="/journal" icone="liste">Journal d’administration</Lien>
        </nav>
        <div className="mt-auto flex flex-col gap-3">
          {/* Fond neutre clair de « Bientôt » : lisible sur la barre sombre (DEC-026). */}
          <Bientot id="b01.parametres">
            <Icone nom="parametres" className="size-5 text-secondary" />
            <span>Paramètres</span>
          </Bientot>
          {membre && (
            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-3 rounded-cta bg-on-ink-surface p-3">
                <span aria-hidden="true" className="flex size-10 shrink-0 items-center justify-center rounded-pill bg-primary text-libelle font-bold text-text">
                  {initiales(membre.nom_affiche)}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-corps font-bold">{membre.nom_affiche}</span>
                  <span className="block text-meta text-on-ink-muted">Back-office · journalisé</span>
                </span>
              </div>
              <button
                type="button"
                onClick={deconnecter}
                className="flex min-h-12 items-center gap-3 rounded-cta px-3 text-corps font-semibold text-on-ink-muted hover:text-on-ink focus-visible:outline-2 focus-visible:outline-border-focus"
              >
                <Icone nom="sortie" className="size-5" />
                Se déconnecter
              </button>
            </div>
          )}
        </div>
      </PanneauSombre>
      <main className="min-w-0 flex-1 px-8 py-6">
        <Outlet />
      </main>
    </div>
  )
}
