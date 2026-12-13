import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate } from 'react-router'
import { api } from '../../api/client'
import { messageErreur } from '../../api/erreurs'
import { useSession } from '../../auth/contexte'
import { lireSessionConnue } from '../../auth/sessionConnue'
import { useCaptures } from '../../m2/file'
import { CLE_MOI, chargerMoi } from '../requetes'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { ChampTexte } from '../../ui/ChampTexte'
import { EcranAccueil } from '../../ui/EcranAccueil'
import { ConfianceRgpd } from '../composants/ConfianceRgpd'
import { OngletsAuth } from '../composants/OngletsAuth'
import { type Connexion as Valeurs, schemaConnexion } from '../schemas'

type Echec = { statut: number; message: string }

/**
 * Dictées restées sur le téléphone (session expirée, DEC-042) : elles ne partent que sous leur
 * compte ; si un autre compte se connecte, elles sont effacées. On prévient avant.
 */
function DicteesEnAttente() {
  const nombre = useCaptures()?.length ?? 0
  if (nombre === 0) return null
  const prenom = lireSessionConnue()?.prenom
  const compte = prenom ? ` (compte de ${prenom})` : ''
  return (
    <Alerte ton="alerte" className="mt-6">
      {nombre > 1
        ? `${nombre} dictées faites hors ligne attendent sur ce téléphone${compte}. Connectez-vous avec ce compte pour les envoyer : si un autre compte se connecte, elles seront effacées.`
        : `Une dictée faite hors ligne attend sur ce téléphone${compte}. Connectez-vous avec ce compte pour l’envoyer : si un autre compte se connecte, elle sera effacée.`}
    </Alerte>
  )
}

/** E01 — Connexion (US-02). */
export function Connexion() {
  const session = useSession()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const [echec, setEchec] = useState<Echec | null>(null)
  const { register, handleSubmit, getValues, formState } = useForm<Valeurs>({ resolver: zodResolver(schemaConnexion) })

  const connexion = useMutation({
    mutationFn: async (valeurs: Valeurs) => {
      const { data, error, response } = await api.POST('/auth/login', { body: valeurs })
      if (!data) throw { statut: response.status, message: messageErreur(error) } satisfies Echec
      return data
    },
    onSuccess: async (data) => {
      session.connecter(data.access_token)
      // Profil incomplet (US-04/05/06) : l'onboarding d'abord ; sinon la page demandée.
      const moi = await queryClient.fetchQuery({ queryKey: CLE_MOI, queryFn: chargerMoi }).catch(() => null)
      const depart = (location.state as { depuis?: string } | null)?.depuis
      void navigate(moi && !moi.entreprise.profil_complet ? '/onboarding/entreprise' : (depart ?? '/accueil'), { replace: true })
    },
    onError: (e: Echec) => setEchec(e),
  })

  const emailNonVerifie = echec?.statut === 403 && echec.message.includes('non vérifiée')

  return (
    <EcranAccueil titre={'Parlez.\nRudder s’occupe du reste.'} sousTitre="Devis, documents et suivi client, à partir de votre voix.">
      <OngletsAuth />
      <DicteesEnAttente />
      <form noValidate onSubmit={handleSubmit((v) => { setEchec(null); connexion.mutate(v) })} className="mt-6 flex flex-col gap-4">
        <ChampTexte libelle="Email" type="email" autoComplete="email" inputMode="email" erreur={formState.errors.email?.message} {...register('email')} />
        <ChampTexte libelle="Mot de passe" type="password" autoComplete="current-password" erreur={formState.errors.password?.message} {...register('password')} />
        <Link to="/mot-de-passe-oublie" className="-mt-2 inline-flex h-12 items-center self-end text-corps font-bold text-accent">
          Mot de passe oublié ?
        </Link>

        {echec && (
          <Alerte ton="erreur">
            {echec.statut === 401 ? 'Email ou mot de passe incorrect.' : echec.message}
            {emailNonVerifie && (
              <>
                {' '}
                <Link to={`/lien-expire?email=${encodeURIComponent(getValues('email'))}`} className="underline">
                  Recevoir un nouveau lien
                </Link>
              </>
            )}
          </Alerte>
        )}

        <Bouton type="submit" pleineLargeur enCours={connexion.isPending} className="mt-2">
          Se connecter
        </Bouton>
      </form>
      <p className="mt-5 text-center text-corps font-medium text-label">
        Pas encore de compte ?{' '}
        <Link to="/inscription" className="font-bold text-accent">
          Créer mon compte
        </Link>
      </p>
      <ConfianceRgpd />
    </EcranAccueil>
  )
}
