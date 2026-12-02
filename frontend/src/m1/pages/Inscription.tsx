import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router'
import { api } from '../../api/client'
import { erreursParChamp, messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { CaseACocher } from '../../ui/CaseACocher'
import { ChampTexte } from '../../ui/ChampTexte'
import { EcranAccueil } from '../../ui/EcranAccueil'
import { JaugeMotDePasse } from '../composants/JaugeMotDePasse'
import { OngletsAuth } from '../composants/OngletsAuth'
import { type Inscription as Valeurs, schemaInscription } from '../schemas'

/** E02 — Inscription (US-01, consentement CGU / politique : US-42). */
export function Inscription() {
  const navigate = useNavigate()
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const { register, handleSubmit, watch, setError, formState } = useForm<Valeurs>({
    resolver: zodResolver(schemaInscription),
    defaultValues: { prenom: '', nom: '', email: '', password: '' },
  })

  const inscription = useMutation({
    mutationFn: async ({ accepte, prenom, nom, ...reste }: Valeurs) => {
      const { error, response } = await api.POST('/auth/register', {
        body: {
          ...reste,
          prenom: prenom || null,
          nom: nom || null,
          accepte_cgu: accepte,
          accepte_politique_confidentialite: accepte,
        },
      })
      if (!response.ok) throw { statut: response.status, erreur: error }
      return reste.email
    },
    onSuccess: (email) => navigate(`/verification-envoyee?email=${encodeURIComponent(email)}`),
    onError: ({ statut, erreur }: { statut: number; erreur: unknown }) => {
      if (statut === 409) return setError('email', { message: messageErreur(erreur) })
      const parChamp = erreursParChamp(erreur)
      for (const [champ, message] of Object.entries(parChamp)) {
        if (champ === 'email' || champ === 'password' || champ === 'prenom' || champ === 'nom') setError(champ, { message })
      }
      if (Object.keys(parChamp).length === 0) setErreurGlobale(messageErreur(erreur))
    },
  })

  return (
    <EcranAccueil titre={'Créez votre espace\nen 2 minutes.'} sousTitre="Sans carte bancaire. Vos données restent en France.">
      <OngletsAuth />
      <form noValidate onSubmit={handleSubmit((v) => { setErreurGlobale(null); inscription.mutate(v) })} className="mt-6 flex flex-col gap-4">
        <div className="grid grid-cols-2 gap-3">
          <ChampTexte libelle="Prénom" autoComplete="given-name" erreur={formState.errors.prenom?.message} {...register('prenom')} />
          <ChampTexte libelle="Nom" autoComplete="family-name" erreur={formState.errors.nom?.message} {...register('nom')} />
        </div>
        <ChampTexte libelle="Email professionnel" type="email" autoComplete="email" inputMode="email" erreur={formState.errors.email?.message} {...register('email')} />
        <ChampTexte
          libelle="Mot de passe"
          type="password"
          autoComplete="new-password"
          erreur={formState.errors.password?.message}
          aide={<JaugeMotDePasse valeur={watch('password')} motsDuContexte={[watch('prenom'), watch('nom'), watch('email')]} />}
          {...register('password')}
        />
        <CaseACocher erreur={formState.errors.accepte?.message} {...register('accepte')}>
          J’accepte les <strong className="font-bold text-accent">Conditions d’utilisation</strong> et la{' '}
          <strong className="font-bold text-accent">Politique de confidentialité</strong>.
        </CaseACocher>
        {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
        <Bouton type="submit" pleineLargeur enCours={inscription.isPending}>
          Créer mon compte
        </Bouton>
      </form>
      <p className="mt-5 text-center text-corps font-medium text-label">
        Déjà un compte ?{' '}
        <Link to="/connexion" className="font-bold text-accent">
          Se connecter
        </Link>
      </p>
    </EcranAccueil>
  )
}
