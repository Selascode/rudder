import { useState } from 'react'
import { messageErreur } from '../api/erreurs'
import { Alerte } from '../ui/Alerte'
import { Bouton } from '../ui/Bouton'
import { FenetreFlottante } from '../ui/FenetreFlottante'
import { Icone } from '../ui/Icone'
import { OBJETS_SIGNALEMENT, type ObjetSignalement, useSignalerDictee } from './requetes'

const MAX_COMMENTAIRE = 1000

/**
 * Bouton et fenêtre de signalement d'une erreur IA (US-12) : choix d'un objet + commentaire
 * facultatif transmis à l'équipe Rudder (sans exposer la transcription).
 */
export function BoutonSignalement({ demandeId }: { demandeId: string }) {
  const [ouvert, setOuvert] = useState(false)
  const [objet, setObjet] = useState<ObjetSignalement>('TRANSCRIPTION')
  const [commentaire, setCommentaire] = useState('')
  const [envoye, setEnvoye] = useState(false)
  const signaler = useSignalerDictee(demandeId)

  const soumettre = () => {
    const propre = commentaire.trim()
    signaler.mutate(
      { objet, commentaire: propre ? propre : null },
      {
        onSuccess: () => {
          setEnvoye(true)
          setCommentaire('')
          setOuvert(false)
        },
      },
    )
  }

  return (
    <div className="flex flex-col gap-2">
      {envoye && <Alerte ton="succes">Merci, votre signalement a bien été transmis à l’équipe.</Alerte>}
      <button
        type="button"
        onClick={() => {
          signaler.reset()
          setOuvert(true)
        }}
        className="flex min-h-12 items-center justify-center gap-2 rounded-field border border-border-control bg-surface px-4 py-2 text-libelle font-bold text-label focus-visible:outline-2 focus-visible:outline-border-focus"
      >
        <Icone nom="attention" className="size-4 text-warning" />
        Signaler une erreur de l’IA
      </button>

      {ouvert && (
        <FenetreFlottante titre="Signaler une erreur de l’IA" onFermer={() => setOuvert(false)}>
          <div className="flex flex-col gap-4">
            <p className="text-libelle text-secondary">
              Indiquez ce qui n’allait pas dans la dictée : seul votre choix et votre commentaire sont transmis à l’équipe.
            </p>
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-libelle font-bold text-text">Quel est le problème ?</legend>
              {OBJETS_SIGNALEMENT.map((opt) => (
                <label
                  key={opt.valeur}
                  className={`flex min-h-12 cursor-pointer items-center gap-3 rounded-field border-[1.5px] px-3 py-2 text-corps font-semibold ${
                    objet === opt.valeur ? 'border-accent bg-primary-soft text-text' : 'border-border-control bg-surface text-text'
                  }`}
                >
                  <input
                    type="radio"
                    name="objet-signalement"
                    value={opt.valeur}
                    checked={objet === opt.valeur}
                    onChange={() => setObjet(opt.valeur)}
                    className="size-4 accent-accent"
                  />
                  {opt.libelle}
                </label>
              ))}
            </fieldset>
            <label className="flex flex-col gap-1.5">
              <span className="text-libelle font-bold text-label">Commentaire (facultatif)</span>
              <textarea
                rows={3}
                maxLength={MAX_COMMENTAIRE}
                value={commentaire}
                onChange={(e) => setCommentaire(e.target.value)}
                placeholder="Ex. : quantité mal comprise, prestation du catalogue non retrouvée…"
                className="w-full rounded-field border-[1.5px] border-border-control bg-surface px-3 py-2 text-corps text-text focus-visible:outline-2 focus-visible:outline-border-focus"
              />
              <span className="text-right text-meta text-secondary">
                {commentaire.length} / {MAX_COMMENTAIRE}
              </span>
            </label>
            {signaler.isError && <Alerte ton="erreur">{messageErreur(signaler.error.erreur, 'Impossible d’envoyer le signalement.')}</Alerte>}
            <div className="flex gap-3">
              <Bouton variante="secondaire" onClick={() => setOuvert(false)}>
                Annuler
              </Bouton>
              <Bouton className="flex-1" enCours={signaler.isPending} onClick={soumettre}>
                Envoyer
              </Bouton>
            </div>
          </div>
        </FenetreFlottante>
      )}
    </div>
  )
}
