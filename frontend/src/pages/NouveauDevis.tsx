import { Link, Navigate } from 'react-router'
import { consentementActif, useConsentements } from '../m1/requetes'
import { Badge } from '../ui/Badge'
import { Bientot } from '../ui/Bientot'
import { Carte } from '../ui/Carte'
import { EnTeteCompact } from '../ui/EnTeteCompact'
import { Chargement, EchecChargement } from '../ui/Etats'
import { Icone } from '../ui/Icone'
import { LigneInfo } from '../ui/LigneInfo'

/**
 * Point d'entrée unique de « Nouveau devis » (US-42) : sans consentement actif à la dictée,
 * redirige vers E27 ; sinon ouvre la dictée. PROVISOIRE : la capture vocale arrive avec M2,
 * qui remplacera le contenu de cet écran en gardant cette porte.
 */
export function NouveauDevis() {
  const consentements = useConsentements()

  if (consentements.isSuccess && !consentementActif(consentements.data, 'TRAITEMENT_VOCAL_IA')) {
    return <Navigate to="/consentement-dictee" replace />
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <EnTeteCompact titre="Nouveau devis" statut="Dictée vocale" retour="/devis" />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-10">
        {consentements.isPending && <Chargement />}
        {consentements.isError && <EchecChargement message={consentements.error.message} onReessayer={() => void consentements.refetch()} />}
        {consentements.isSuccess && (
          <Carte>
            <div>
              <Badge ton="succes">Dictée autorisée</Badge>
            </div>
            <h1 className="text-carte leading-tight font-extrabold">Dictée vocale</h1>
            <p className="text-corps font-medium text-secondary">
              Votre consentement est enregistré. La capture vocale arrive avec la prochaine version de Rudder.
            </p>
            <Bientot id="e08.capture-vocale" icone="micro" sousTitre="Dicter un devis sur le chantier" />
            <Link to="/devis/catalogue" className="block rounded-cta focus-visible:outline-2 focus-visible:outline-border-focus">
              <LigneInfo encadree icone="liste" titre="Créer depuis mon catalogue" sousTitre="Ligne par ligne, sans dictée" droite={<Icone nom="chevron" className="size-5 text-secondary" />} />
            </Link>
            <Link to="/confidentialite" className="flex h-12 items-center text-corps font-bold text-accent">
              Confidentialité et données
            </Link>
          </Carte>
        )}
      </main>
    </div>
  )
}
