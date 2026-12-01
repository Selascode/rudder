import { NavLink } from 'react-router'
import { cx } from '../../ui/classes'

/** Onglets Connexion / Inscription (E01, E02) : 48 px de haut. */
export function OngletsAuth() {
  const onglet = ({ isActive }: { isActive: boolean }) =>
    cx(
      'flex h-12 flex-1 items-center justify-center rounded-[11px] text-[15px]',
      isActive ? 'bg-surface font-bold text-text shadow-[0_2px_6px_rgb(23_36_59/0.08)]' : 'font-semibold text-label',
    )
  return (
    <nav aria-label="Compte" className="flex rounded-cta bg-bg p-1">
      <NavLink to="/connexion" className={onglet}>
        Connexion
      </NavLink>
      <NavLink to="/inscription" className={onglet}>
        Inscription
      </NavLink>
    </nav>
  )
}
