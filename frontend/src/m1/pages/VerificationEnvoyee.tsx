import { Link, useSearchParams } from 'react-router'
import { EcranAccueil } from '../../ui/EcranAccueil'
import { ConfianceRgpd } from '../composants/ConfianceRgpd'

/** E23 — Lien de vérification envoyé (US-01). */
export function VerificationEnvoyee() {
  const [params] = useSearchParams()
  const email = params.get('email') ?? ''
  return (
    <EcranAccueil titre={'Vérifiez votre\nboîte mail.'} sousTitre="Un lien d’activation vient de vous être envoyé.">
      <p className="text-libelle font-semibold text-text">Lien envoyé à</p>
      <p className="mt-1.5 flex h-[54px] items-center rounded-field border-[1.5px] border-border-control px-4 text-base font-medium break-all">
        {email || 'votre adresse email'}
      </p>
      <p className="mt-4 text-corps font-medium text-secondary">
        Cliquez sur le lien reçu pour activer votre compte. Il est valable 24 heures et ne sert qu’une seule fois.
      </p>
      <Link
        to="/connexion"
        className="mt-5 flex h-14 items-center justify-center rounded-cta bg-primary text-[17px] font-bold text-text shadow-[0_8px_20px_rgb(67_191_162/0.4)]"
      >
        J’ai activé mon compte
      </Link>
      <p className="mt-5 text-center text-corps font-medium text-label">
        Rien reçu ? Vérifiez vos courriers indésirables, ou{' '}
        <Link to={`/lien-expire?email=${encodeURIComponent(email)}`} className="font-bold text-accent">
          demandez un nouveau lien
        </Link>
        .
      </p>
      <ConfianceRgpd />
    </EcranAccueil>
  )
}
