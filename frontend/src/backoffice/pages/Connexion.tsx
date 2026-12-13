import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { z } from 'zod'
import { messageErreur } from '../../api/erreurs'
import { retourDemande } from '../../navigation'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { ChampTexte } from '../../ui/ChampTexte'
import { Logo, PanneauSombre } from '../composants/Trame'
import { useConnexionEquipe } from '../requetes'
import { useSessionEquipe } from '../session'

const schema = z.object({
  email: z.email({ error: 'Saisissez une adresse email valide.' }),
  mot_de_passe: z.string().min(1, { error: 'Saisissez votre mot de passe.' }),
  code_totp: z
    .string()
    .trim()
    .refine((val) => val === '' || /^[0-9]{3} ?[0-9]{3}$/.test(val), {
      error: 'Code à 6 chiffres de votre application d’authentification.',
    }),
})
type Valeurs = z.infer<typeof schema>

/**
 * Connexion de l'équipe (DEC-046) : mot de passe ET code TOTP. Aucun écran dans la maquette ;
 * même gabarit que B02. Réponse d'échec unique de l'API, quel que soit le facteur refusé.
 */
export function Connexion() {
  const navigate = useNavigate()
  const location = useLocation()
  const { membre, expiree, connecter } = useSessionEquipe()
  const connexion = useConnexionEquipe()
  const [erreur, setErreur] = useState<string | null>(null)
  const [ouverture, setOuverture] = useState(false)
  const { register, handleSubmit, resetField, formState } = useForm<Valeurs>({ resolver: zodResolver(schema) })
  const e = formState.errors
  const suite = retourDemande(location.state) ?? '/pilotes'

  if (membre) return <Navigate to={suite} replace />

  const envoyer = (v: Valeurs) => {
    setErreur(null)
    connexion.mutate(
      { email: v.email, mot_de_passe: v.mot_de_passe, ...(v.code_totp ? { code_totp: v.code_totp } : {}) },
      {
      onSuccess: async (j) => {
        setOuverture(true)
        try {
          await connecter(j.access_token, j.expires_in)
          void navigate(suite, { replace: true })
        } catch (echec) {
          setErreur(echec instanceof Error ? echec.message : messageErreur(echec))
        } finally {
          setOuverture(false)
        }
      },
      onError: (echec) => {
        // Un code TOTP ne sert qu'une fois : il faut attendre le suivant.
        resetField('code_totp')
        setErreur(echec.statut === 401 ? 'Email, mot de passe ou code incorrect.' : messageErreur(echec.erreur))
      },
    })
  }

  return (
    <div className="flex min-h-dvh">
      <PanneauSombre className="w-100 gap-12 px-12 py-12">
        <Logo />
        <div>
          <h1 className="text-[32px] leading-tight font-bold">Back-office</h1>
          <p className="mt-6 text-[15px] font-medium text-on-ink-muted">
            Accès réservé à l’équipe Rudder, double authentification obligatoire. Chaque action est journalisée.
          </p>
        </div>
      </PanneauSombre>
      <main className="flex flex-1 items-center justify-center px-8 py-12">
        <form noValidate onSubmit={handleSubmit(envoyer)} className="flex w-full max-w-md flex-col gap-4" aria-busy={connexion.isPending || ouverture}>
          <h2 className="text-ecran font-bold">Connexion de l’équipe</h2>
          {expiree && <Alerte ton="alerte">Session expirée : reconnectez-vous.</Alerte>}
          <ChampTexte libelle="Email" type="email" autoComplete="username" erreur={e.email?.message} {...register('email')} />
          <ChampTexte libelle="Mot de passe" type="password" autoComplete="current-password" erreur={e.mot_de_passe?.message} {...register('mot_de_passe')} />
          <ChampTexte
            libelle="Code d’authentification"
            inputMode="numeric"
            autoComplete="one-time-code"
            placeholder="123 456"
            aide="Facultatif en local (6 chiffres si activé)."
            erreur={e.code_totp?.message}
            {...register('code_totp')}
          />
          {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
          <Bouton type="submit" pleineLargeur enCours={connexion.isPending || ouverture}>
            Se connecter
          </Bouton>
        </form>
      </main>
    </div>
  )
}
