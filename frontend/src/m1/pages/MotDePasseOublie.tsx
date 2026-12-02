import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router'
import { api } from '../../api/client'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { ChampTexte } from '../../ui/ChampTexte'
import { EcranAccueil } from '../../ui/EcranAccueil'
import { ConfianceRgpd } from '../composants/ConfianceRgpd'
import { type FormulaireEmail, schemaEmail } from '../schemas'

/** E25 — Mot de passe oublié (US-02) : réponse identique que le compte existe ou non. */
export function MotDePasseOublie() {
  const { register, handleSubmit, formState } = useForm<FormulaireEmail>({ resolver: zodResolver(schemaEmail) })
  const demande = useMutation({
    mutationFn: async ({ email }: FormulaireEmail) => {
      const { data, error } = await api.POST('/auth/forgot-password', { body: { email } })
      if (!data) throw new Error(messageErreur(error))
      return data.message
    },
  })

  return (
    <EcranAccueil titre={'Mot de passe\noublié ?'} sousTitre="Recevez un lien sécurisé pour en choisir un nouveau.">
      <form noValidate onSubmit={handleSubmit((v) => demande.mutate(v))} className="flex flex-col gap-4">
        <ChampTexte libelle="Email" type="email" autoComplete="email" inputMode="email" erreur={formState.errors.email?.message} {...register('email')} />
        <p className="text-corps font-medium text-secondary">Si un compte existe pour cette adresse, vous recevrez un lien valable 1 heure.</p>
        {demande.isSuccess && <Alerte ton="succes">{demande.data}</Alerte>}
        {demande.isError && <Alerte ton="erreur">{demande.error.message}</Alerte>}
        <Bouton type="submit" pleineLargeur enCours={demande.isPending}>
          Recevoir le lien
        </Bouton>
      </form>
      <p className="mt-5 text-center text-corps font-medium text-label">
        Vous vous en souvenez ?{' '}
        <Link to="/connexion" className="font-bold text-accent">
          Se connecter
        </Link>
      </p>
      <ConfianceRgpd />
    </EcranAccueil>
  )
}
