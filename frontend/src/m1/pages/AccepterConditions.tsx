import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { useSession } from '../../auth/contexte'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { CaseACocher } from '../../ui/CaseACocher'
import { EcranAccueil } from '../../ui/EcranAccueil'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { ConfianceRgpd } from '../composants/ConfianceRgpd'
import { conditionsAcceptees, useAccepterConditions, useConsentements } from '../requetes'

/** Chemin d'origine transmis par la porte des conditions (`state.depuis`), sans conversion de type. */
export function cheminDepuis(state: unknown): string | undefined {
  if (typeof state !== 'object' || state === null || !('depuis' in state)) return undefined
  const { depuis } = state
  return typeof depuis === 'string' && depuis.startsWith('/') ? depuis : undefined
}

/**
 * Première connexion d'un compte préparé par l'équipe (US-47, doc 04 flux 8) : l'artisan
 * accepte les CGU et la politique de confidentialité (US-42) avant tout autre écran. Même
 * case que l'inscription (E02) ; aucun écran dédié dans la maquette. Consentement explicite :
 * rien n'est enregistré sans la case cochée ; refuser revient à se déconnecter.
 */
export function AccepterConditions() {
  const navigate = useNavigate()
  const location = useLocation()
  const { deconnecter } = useSession()
  const consentements = useConsentements()
  const accepter = useAccepterConditions()
  const [accepte, setAccepte] = useState(false)
  const suite = cheminDepuis(location.state) ?? '/accueil'

  if (!accepter.isPending && conditionsAcceptees(consentements.data)) return <Navigate to={suite} replace />

  return (
    <EcranAccueil titre={'Bienvenue\nsur Rudder.'} sousTitre="Une dernière étape avant de commencer.">
      {consentements.isPending && <Chargement />}
      {consentements.isError && <EchecChargement message={consentements.error.message} onReessayer={() => void consentements.refetch()} />}
      {consentements.isSuccess && (
        <div className="flex flex-col gap-4">
          <p className="text-corps font-medium text-secondary">
            L’équipe Rudder a préparé votre compte. Pour l’utiliser, acceptez nos conditions d’utilisation et notre politique de confidentialité.
          </p>
          <CaseACocher checked={accepte} onChange={(e) => setAccepte(e.target.checked)}>
            J’accepte les <strong className="font-bold text-accent">Conditions d’utilisation</strong> et la{' '}
            <strong className="font-bold text-accent">Politique de confidentialité</strong>.
          </CaseACocher>
          {accepter.isError && <Alerte ton="erreur">{accepter.error.message}</Alerte>}
          <Bouton
            pleineLargeur
            disabled={!accepte}
            enCours={accepter.isPending}
            onClick={() => accepter.mutate(undefined, { onSuccess: () => navigate(suite, { replace: true }) })}
          >
            Accepter et continuer
          </Bouton>
          <Bouton variante="secondaire" pleineLargeur onClick={() => void deconnecter()}>
            Refuser et me déconnecter
          </Bouton>
        </div>
      )}
      <ConfianceRgpd />
    </EcranAccueil>
  )
}
