import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { useSession } from '../auth/contexte'
import { lireSessionConnue } from '../auth/sessionConnue'
import { pourcentageProfil } from '../m1/onboarding/progression'
import { dateFr } from '../m1/onboarding/validation'
import { useMoi } from '../m1/requetes'
import { useCaptures } from '../m2/file'
import { Alerte } from '../ui/Alerte'
import { Bouton } from '../ui/Bouton'
import { Icone } from '../ui/Icone'
import { LigneInfo } from '../ui/LigneInfo'

/**
 * Accueil PROVISOIRE : E07 (tableau de bord) n'a pas d'US. Sert de destination après
 * connexion le temps de la tranche M1.
 */
export function Accueil() {
  const { deconnecter, statut } = useSession()
  const horsLigne = statut === 'hors-ligne'
  const moi = useMoi()
  // Hors ligne (DEC-042) : prénom retenu lors de la dernière connexion, rien d'autre du serveur.
  const prenom = moi.data?.utilisateur.prenom ?? (horsLigne ? lireSessionConnue()?.prenom : undefined)
  const etat = useLocation().state as { profilComplet?: boolean } | null
  const navigate = useNavigate()

  return (
    <main className="mx-auto flex min-h-dvh max-w-[480px] flex-col gap-6 px-6 py-16">
      <h1 className="text-ecran font-extrabold">{prenom ? `Bonjour ${prenom}` : 'Bonjour'}</h1>
      {moi.isPending && !horsLigne && <p className="text-corps text-secondary">Chargement…</p>}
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
      {/* Indicateur calculé par l'API (DEC-018) : avertissement seulement, rien n'est bloqué. */}
      {moi.data?.entreprise.decennale_expiree && moi.data.entreprise.decennale_date_validite && (
        <Alerte ton="alerte">
          Votre attestation décennale a expiré le {dateFr(moi.data.entreprise.decennale_date_validite)}.{' '}
          <Link to="/onboarding/assurance" className="underline">
            Mettre à jour
          </Link>
        </Alerte>
      )}
      {/* /devis/nouveau décide : E27 sans consentement, dictée sinon. */}
      <Bouton onClick={() => navigate('/devis/nouveau')}>Nouveau devis</Bouton>
      <nav aria-label="Mon activité" className="flex flex-col gap-2">
        <Link to="/devis" className="rounded-cta focus-visible:outline-2 focus-visible:outline-border-focus">
          <LigneInfo encadree icone="document" titre="Devis" sousTitre="Brouillons, devis validés et suivi" droite={<Icone nom="chevron" className="size-5 text-secondary" />} />
        </Link>
        <Link to="/catalogue" className="rounded-cta focus-visible:outline-2 focus-visible:outline-border-focus">
          <LigneInfo encadree icone="liste" titre="Catalogue de prix" sousTitre="Prestations, unités et prix" droite={<Icone nom="chevron" className="size-5 text-secondary" />} />
        </Link>
        <Link to="/clients" className="rounded-cta focus-visible:outline-2 focus-visible:outline-border-focus">
          <LigneInfo encadree icone="repertoire" titre="Clients" sousTitre="Coordonnées et chantiers" droite={<Icone nom="chevron" className="size-5 text-secondary" />} />
        </Link>
      </nav>
      <Link to="/confidentialite" className="flex h-12 items-center text-corps font-bold text-accent">
        Confidentialité et données
      </Link>
      <Deconnexion onDeconnecter={() => void deconnecter()} />
    </main>
  )
}

/**
 * Déconnexion (DEC-040) : les dictées encore sur le téléphone sont effacées ; l'artisan en
 * est averti avant.
 */
function Deconnexion({ onDeconnecter }: { onDeconnecter: () => void }) {
  const [confirmer, setConfirmer] = useState(false)
  const nonEnvoyees = useCaptures()?.length ?? 0
  if (confirmer && nonEnvoyees > 0) {
    return (
      <div className="flex flex-col gap-3">
        <Alerte ton="alerte">
          {nonEnvoyees > 1 ? `${nonEnvoyees} dictées n’ont pas été envoyées : elles seront effacées de ce téléphone.` : 'Une dictée n’a pas été envoyée : elle sera effacée de ce téléphone.'}
        </Alerte>
        <Bouton variante="secondaire" onClick={onDeconnecter}>
          Se déconnecter quand même
        </Bouton>
        <Bouton variante="secondaire" onClick={() => setConfirmer(false)}>
          Annuler
        </Bouton>
      </div>
    )
  }
  return (
    <Bouton variante="secondaire" onClick={() => (nonEnvoyees > 0 ? setConfirmer(true) : onDeconnecter())}>
      Se déconnecter
    </Bouton>
  )
}
