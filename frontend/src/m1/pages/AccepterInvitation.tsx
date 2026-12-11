import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { CaseACocher } from '../../ui/CaseACocher'
import { ChampTexte } from '../../ui/ChampTexte'
import { useAccepterInvitation } from '../requetes'

/**
 * Page publique d'acceptation d'une invitation collaborateur (US-03) :
 * /invitation-collaborateur?token=...
 */
export function AccepterInvitation() {
  const [params] = useSearchParams()
  const token = params.get('token')?.trim() ?? ''
  const accepter = useAccepterInvitation()

  const [motDePasse, setMotDePasse] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [cguAcceptees, setCguAcceptees] = useState(false)
  const [politiqueAcceptee, setPolitiqueAcceptee] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)
  const [messageSucces, setMessageSucces] = useState<string | null>(null)

  function soumettre(e: React.FormEvent) {
    e.preventDefault()
    setErreur(null)

    if (!token) {
      setErreur('Lien d’invitation incomplet ou invalide.')
      return
    }
    if (motDePasse.length < 12) {
      setErreur('Le mot de passe doit contenir au moins 12 caractères.')
      return
    }
    if (motDePasse !== confirmation) {
      setErreur('Les deux mots de passe ne correspondent pas.')
      return
    }
    if (!cguAcceptees || !politiqueAcceptee) {
      setErreur('Veuillez accepter les conditions d’utilisation et la politique de confidentialité.')
      return
    }

    accepter.mutate(
      {
        token,
        nouveau_mot_de_passe: motDePasse,
        cgu_acceptees: true,
        politique_acceptee: true,
      },
      {
        onSuccess: (res) => setMessageSucces(res.message),
        onError: (err) => setErreur(messageErreur(err.erreur, 'Ce lien d’invitation est invalide ou expiré.')),
      },
    )
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-[480px] flex-col justify-center bg-bg px-6 py-10 md:max-w-xl">
      <Carte className="p-6">
        <div className="mb-4 flex items-center gap-3">
          <img src="/assets/logo-rudder-icon.svg" alt="" className="size-10 rounded-lg border border-border bg-surface p-1" />
          <div>
            <h1 className="text-section font-extrabold text-text">Rejoindre l’équipe sur Rudder</h1>
            <p className="text-meta text-secondary">Finalisez votre accès collaborateur</p>
          </div>
        </div>

        {messageSucces ? (
          <div className="flex flex-col gap-4">
            <Alerte ton="succes">{messageSucces}</Alerte>
            <Link
              to="/connexion"
              className="inline-flex h-14 items-center justify-center rounded-cta bg-primary px-6 text-[17px] font-bold text-text"
            >
              Me connecter
            </Link>
          </div>
        ) : !token ? (
          <div className="flex flex-col gap-4">
            <Alerte ton="erreur">Lien d’invitation manquant. Demandez une nouvelle invitation à votre responsable.</Alerte>
            <Link to="/connexion" className="text-corps font-bold text-accent underline">
              Retour à la connexion
            </Link>
          </div>
        ) : (
          <form onSubmit={soumettre} className="flex flex-col gap-4">
            <ChampTexte
              libelle="Nouveau mot de passe (12 caractères minimum)"
              type="password"
              value={motDePasse}
              onChange={(e) => setMotDePasse(e.target.value)}
              required
            />
            <ChampTexte
              libelle="Confirmer le mot de passe"
              type="password"
              value={confirmation}
              onChange={(e) => setConfirmation(e.target.value)}
              required
            />
            <CaseACocher
              checked={cguAcceptees}
              onChange={(e) => setCguAcceptees(e.target.checked)}
            >
              J’accepte les Conditions Générales d’Utilisation de Rudder.
            </CaseACocher>
            <CaseACocher
              checked={politiqueAcceptee}
              onChange={(e) => setPolitiqueAcceptee(e.target.checked)}
            >
              J’accepte la Politique de confidentialité.
            </CaseACocher>
            {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
            <Bouton type="submit" enCours={accepter.isPending} pleineLargeur>
              Activer mon accès
            </Bouton>
          </form>
        )}
      </Carte>
    </div>
  )
}
