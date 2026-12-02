import { Link, useLocation, useNavigate } from 'react-router'
import { useSession } from '../auth/contexte'
import { pourcentageProfil } from '../m1/onboarding/progression'
import { consentementActif, useConsentements, useMoi } from '../m1/requetes'
import { Alerte } from '../ui/Alerte'
import { Bouton } from '../ui/Bouton'

/**
 * Accueil PROVISOIRE : E07 (tableau de bord) n'a pas d'US. Sert de destination après
 * connexion le temps de la tranche M1.
 */
export function Accueil() {
  const { deconnecter } = useSession()
  const moi = useMoi()
  const prenom = moi.data?.utilisateur.prenom
  const etat = useLocation().state as { profilComplet?: boolean; dicteeAutorisee?: boolean } | null
  const navigate = useNavigate()
  const consentements = useConsentements()
  const dicteeAutorisee = Boolean(consentementActif(consentements.data, 'TRAITEMENT_VOCAL_IA'))

  return (
    <main className="mx-auto flex min-h-dvh max-w-[480px] flex-col gap-6 px-6 py-16">
      <h1 className="text-ecran font-extrabold">{prenom ? `Bonjour ${prenom}` : 'Bonjour'}</h1>
      {moi.isPending && <p className="text-corps text-secondary">Chargement…</p>}
      {moi.data && <p className="text-corps text-secondary">{moi.data.entreprise.nom_commercial ?? 'Entreprise à configurer'}</p>}
      {etat?.profilComplet && <Alerte ton="succes">Profil complet : vos devis porteront toutes les mentions de votre entreprise.</Alerte>}
      {moi.data && !moi.data.entreprise.profil_complet && (
        <Alerte ton="alerte">
          Profil complété à {pourcentageProfil(moi.data.entreprise)} % : il est nécessaire pour générer vos devis.{' '}
          <Link to="/onboarding/entreprise" className="underline">
            Compléter mon profil
          </Link>
        </Alerte>
      )}
      {etat?.dicteeAutorisee && <Alerte ton="succes">Dictée autorisée. La capture vocale arrive avec la tranche M2.</Alerte>}
      <Bouton
        disabled={consentements.isPending}
        onClick={() => (dicteeAutorisee ? undefined : navigate('/consentement-dictee'))}
        aria-describedby={dicteeAutorisee ? 'dictee-bientot' : undefined}
      >
        Nouveau devis
      </Bouton>
      {dicteeAutorisee && (
        <p id="dictee-bientot" className="-mt-3 text-meta text-secondary">
          Dictée autorisée : la capture vocale arrive avec la tranche M2.
        </p>
      )}
      <Link to="/confidentialite" className="flex h-12 items-center text-corps font-bold text-accent">
        Confidentialité et données
      </Link>
      <Bouton variante="secondaire" onClick={() => void deconnecter()}>
        Se déconnecter
      </Bouton>
    </main>
  )
}
