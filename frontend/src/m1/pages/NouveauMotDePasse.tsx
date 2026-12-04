import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, useSearchParams } from 'react-router'
import { api } from '../../api/client'
import { erreursParChamp, messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { ChampTexte } from '../../ui/ChampTexte'
import { EcranAccueil } from '../../ui/EcranAccueil'
import { ConfianceRgpd } from '../composants/ConfianceRgpd'
import { JaugeMotDePasse } from '../composants/JaugeMotDePasse'
import { type NouveauMotDePasse as Valeurs, schemaNouveauMotDePasse } from '../schemas'

type Echec = { statut: number; message: string }

/**
 * E26 — Nouveau mot de passe (US-02), cible du lien `/reinitialisation-mot-de-passe?token=…`
 * (chemin fixé par le backend). Le changement révoque toutes les sessions (DEC-004).
 * `&invitation=1` : premier mot de passe d'un compte préparé par l'équipe (US-47), même
 * formulaire, textes d'accueil ; les conditions s'acceptent ensuite à la première connexion.
 */
export function NouveauMotDePasse() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const invitation = params.get('invitation') === '1'
  const { register, handleSubmit, watch, setError, formState } = useForm<Valeurs>({
    resolver: zodResolver(schemaNouveauMotDePasse),
    defaultValues: { nouveau: '', confirmation: '' },
  })
  const changement = useMutation({
    mutationFn: async ({ nouveau }: Valeurs) => {
      const { error, response } = await api.POST('/auth/reset-password', { body: { token: token ?? '', nouveau_mot_de_passe: nouveau } })
      if (!response.ok) throw { statut: response.status, message: messageErreur(error), erreur: error }
    },
    onError: (e: Echec & { erreur: unknown }) => {
      const message = erreursParChamp(e.erreur).nouveau_mot_de_passe
      if (message) setError('nouveau', { message })
    },
  })

  if (changement.isSuccess) {
    return (
      <EcranAccueil
        titre={invitation ? 'Compte\nactivé.' : 'Mot de passe\nmodifié.'}
        sousTitre={invitation ? 'Connectez-vous pour commencer.' : 'Vos autres sessions ont été déconnectées.'}
      >
        <Link
          to="/connexion"
          className="flex h-14 items-center justify-center rounded-cta bg-primary text-[17px] font-bold text-text shadow-[0_8px_20px_rgb(67_191_162/0.4)]"
        >
          Se connecter
        </Link>
      </EcranAccueil>
    )
  }

  const lienInvalide = !token || (changement.isError && changement.error.statut === 400)

  return (
    <EcranAccueil
      titre={invitation ? 'Choisissez votre\nmot de passe.' : 'Choisissez un\nnouveau mot de passe.'}
      sousTitre={invitation ? 'Votre compte Rudder est prêt. 10 caractères minimum.' : '10 caractères minimum.'}
    >
      {lienInvalide ? (
        <Alerte ton="erreur">
          Ce lien a expiré ou a déjà servi.{' '}
          <Link to="/mot-de-passe-oublie" className="underline">
            Demander un nouveau lien
          </Link>
        </Alerte>
      ) : (
        <form noValidate onSubmit={handleSubmit((v) => changement.mutate(v))} className="flex flex-col gap-4">
          <ChampTexte
            libelle="Nouveau mot de passe"
            type="password"
            autoComplete="new-password"
            erreur={formState.errors.nouveau?.message}
            aide={<JaugeMotDePasse valeur={watch('nouveau')} />}
            {...register('nouveau')}
          />
          <ChampTexte
            libelle="Confirmer le mot de passe"
            type="password"
            autoComplete="new-password"
            erreur={formState.errors.confirmation?.message}
            {...register('confirmation')}
          />
          {!invitation && <p className="text-corps font-medium text-secondary">Par sécurité, toutes vos autres sessions seront déconnectées.</p>}
          {changement.isError && changement.error.statut !== 400 && changement.error.statut !== 422 && (
            <Alerte ton="erreur">{changement.error.message}</Alerte>
          )}
          <Bouton type="submit" pleineLargeur enCours={changement.isPending}>
            {invitation ? 'Activer mon compte' : 'Enregistrer le mot de passe'}
          </Bouton>
        </form>
      )}
      <p className="mt-5 text-center text-corps font-medium text-label">
        Lien expiré ?{' '}
        <Link to="/mot-de-passe-oublie" className="font-bold text-accent">
          Demander un nouveau lien
        </Link>
      </p>
      <ConfianceRgpd />
    </EcranAccueil>
  )
}
