import { useSession } from '../auth/contexte'
import { useMoi } from '../m1/requetes'
import { Bouton } from '../ui/Bouton'

/**
 * Accueil PROVISOIRE : E07 (tableau de bord) n'a pas d'US. Sert de destination après
 * connexion le temps de la tranche M1.
 */
export function Accueil() {
  const { deconnecter } = useSession()
  const moi = useMoi()
  const prenom = moi.data?.utilisateur.prenom

  return (
    <main className="mx-auto flex min-h-dvh max-w-[480px] flex-col gap-6 px-6 py-16">
      <h1 className="text-ecran font-extrabold">{prenom ? `Bonjour ${prenom}` : 'Bonjour'}</h1>
      {moi.isPending && <p className="text-corps text-secondary">Chargement…</p>}
      {moi.data && <p className="text-corps text-secondary">{moi.data.entreprise.nom_commercial ?? 'Entreprise à configurer'}</p>}
      <Bouton variante="secondaire" onClick={() => void deconnecter()}>
        Se déconnecter
      </Bouton>
    </main>
  )
}
