import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, useSearchParams } from 'react-router'
import { api } from '../../api/client'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { ChampTexte } from '../../ui/ChampTexte'
import { EcranAccueil } from '../../ui/EcranAccueil'
import { ConfianceRgpd } from '../composants/ConfianceRgpd'
import { type FormulaireEmail, schemaEmail } from '../schemas'

/** E24 — Lien expiré : renvoi d'un lien de vérification (US-01, DEC-013). */
export function LienExpire() {
  const [params] = useSearchParams()
  const { register, handleSubmit, formState } = useForm<FormulaireEmail>({
    resolver: zodResolver(schemaEmail),
    defaultValues: { email: params.get('email') ?? '' },
  })
  const renvoi = useMutation({
    mutationFn: async ({ email }: FormulaireEmail) => {
      const { data, error } = await api.POST('/auth/resend-verification', { body: { email } })
      if (!data) throw new Error(messageErreur(error))
      return data.message
    },
  })

  return (
    <EcranAccueil titre={'Ce lien\na expiré.'} sousTitre="Les liens d’activation sont valables 24 heures et à usage unique.">
      <form noValidate onSubmit={handleSubmit((v) => renvoi.mutate(v))} className="flex flex-col gap-4">
        <ChampTexte libelle="Adresse du compte" type="email" autoComplete="email" inputMode="email" erreur={formState.errors.email?.message} {...register('email')} />
        <p className="text-corps font-medium text-secondary">Demandez un nouveau lien : l’ancien est désactivé dès l’envoi du suivant.</p>
        {renvoi.isSuccess && <Alerte ton="succes">{renvoi.data}</Alerte>}
        {renvoi.isError && <Alerte ton="erreur">{renvoi.error.message}</Alerte>}
        <Bouton type="submit" pleineLargeur enCours={renvoi.isPending}>
          Recevoir un nouveau lien
        </Bouton>
      </form>
      <p className="mt-5 text-center text-corps font-medium text-label">
        Compte déjà activé ?{' '}
        <Link to="/connexion" className="font-bold text-accent">
          Se connecter
        </Link>
      </p>
      <ConfianceRgpd />
    </EcranAccueil>
  )
}
