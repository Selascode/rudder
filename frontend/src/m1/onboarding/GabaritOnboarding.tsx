import type { ReactNode } from 'react'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { useMoi } from '../requetes'
import { EnTeteOnboarding } from './EnTeteOnboarding'
import { pourcentageProfil } from './progression'

type Entreprise = NonNullable<ReturnType<typeof useMoi>['data']>['entreprise']

/** Gabarit commun de E03–E05 : en-tête, cartes, barre d'actions fixe. */
export function GabaritOnboarding({ etape, titre, sousTitre, actions, children }: {
  etape: 1 | 2 | 3
  titre: string
  sousTitre: string
  actions: ReactNode
  children: (entreprise: Entreprise) => ReactNode
}) {
  const moi = useMoi()
  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-4xl">
      <EnTeteOnboarding etape={etape} titre={titre} sousTitre={sousTitre} pourcentage={moi.data ? pourcentageProfil(moi.data.entreprise) : 0} />
      <main className="relative -mt-6 flex flex-col gap-4 px-6 pb-36 lg:px-8">
        {moi.isPending && <p role="status" className="rounded-card bg-surface p-5 text-corps text-secondary">Chargement…</p>}
        {moi.isError && <Alerte ton="erreur">{moi.error.message}</Alerte>}
        {moi.data && children(moi.data.entreprise)}
      </main>
      <BarreActions>{actions}</BarreActions>
    </div>
  )
}
