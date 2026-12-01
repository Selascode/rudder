import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { api } from '../../api/client'
import { EcranAccueil } from '../../ui/EcranAccueil'

/**
 * Cible du lien reçu par email (`/verification-email?token=…`). Le jeton est à usage
 * unique : l'appel n'est envoyé qu'une fois, même si React rejoue l'effet (StrictMode).
 * Succès → confirmation ; échec (expiré, déjà utilisé) → E24.
 */
export function VerificationEmail() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const dejaEnvoye = useRef(false)
  const verification = useMutation({
    mutationFn: async (jeton: string) => {
      const { response } = await api.POST('/auth/verify-email', { body: { token: jeton } })
      if (!response.ok) throw new Error('Lien expiré ou invalide')
    },
  })
  const { mutate } = verification

  useEffect(() => {
    if (token && !dejaEnvoye.current) {
      dejaEnvoye.current = true
      mutate(token)
    }
  }, [token, mutate])

  if (!token || verification.isError) return <Navigate to="/lien-expire" replace />

  return (
    <EcranAccueil
      titre={verification.isSuccess ? 'Adresse\nvérifiée.' : 'Vérification\nen cours…'}
      sousTitre={verification.isSuccess ? 'Votre compte est activé.' : 'Un instant, nous validons votre lien.'}
    >
      {verification.isSuccess ? (
        <Link
          to="/connexion"
          className="flex h-14 items-center justify-center rounded-cta bg-primary text-[17px] font-bold text-text shadow-[0_8px_20px_rgb(67_191_162/0.4)]"
        >
          Se connecter
        </Link>
      ) : (
        <p role="status" className="text-center text-corps font-medium text-secondary">
          Vérification du lien…
        </p>
      )}
    </EcranAccueil>
  )
}
