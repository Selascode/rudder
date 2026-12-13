import { useState } from 'react'
import { useLocation } from 'react-router'
import { api } from '../api/client'
import { messageErreur } from '../api/erreurs'
import { plateformeCourante } from '../plateforme'
import { Alerte } from './Alerte'
import { Bouton } from './Bouton'
import { cx } from './classes'
import { FenetreFlottante } from './FenetreFlottante'
import { Icone } from './Icone'
import { ZoneTexte } from './ZoneTexte'

type Categorie = 'BUG' | 'UX' | 'IDEE' | 'AUTRE'

const CATEGORIES: ReadonlyArray<{ valeur: Categorie; libelle: string }> = [
  { valeur: 'BUG', libelle: 'Bug' },
  { valeur: 'UX', libelle: 'Ergonomie / UX' },
  { valeur: 'IDEE', libelle: 'Idée' },
  { valeur: 'AUTRE', libelle: 'Autre' },
]

/**
 * Bouton flottant de recueil de retours bêta pour les testeurs (collègues et pilotes).
 * Désactivable via `VITE_FEEDBACK_BETA=false`.
 */
export function BoutonFeedbackBeta() {
  const actif = import.meta.env.VITE_FEEDBACK_BETA !== 'false'
  const location = useLocation()
  const [ouvert, setOuvert] = useState(false)
  const [categorie, setCategorie] = useState<Categorie>('UX')
  const [note, setNote] = useState<number | null>(null)
  const [message, setMessage] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoye, setEnvoye] = useState(false)

  if (!actif) return null

  const plateforme = plateformeCourante()
  const viewport = typeof window !== 'undefined' ? `${window.innerWidth}x${window.innerHeight}` : null

  const reinitialiser = () => {
    setCategorie('UX')
    setNote(null)
    setMessage('')
    setErreur(null)
    setEnvoye(false)
  }

  const fermer = () => {
    setOuvert(false)
    reinitialiser()
  }

  const soumettre = async (e: React.FormEvent) => {
    e.preventDefault()
    setErreur(null)
    const texte = message.trim()
    if (texte.length < 3) {
      setErreur('Décrivez votre retour en au moins 3 caractères.')
      return
    }
    setEnvoi(true)
    try {
      const { error } = await api.POST('/feedback', {
        body: {
          categorie,
          note,
          page: location.pathname || '/accueil',
          plateforme,
          viewport,
          message: texte,
        },
      })
      if (error) {
        setErreur(messageErreur(error, 'Impossible d’enregistrer votre retour pour le moment.'))
        return
      }
      setEnvoye(true)
      setMessage('')
      setNote(null)
    } catch {
      setErreur('Connexion impossible : vérifiez votre réseau.')
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <>
      <button
        type="button"
        aria-label="Donner un avis bêta"
        onClick={() => setOuvert(true)}
        className="fixed right-4 bottom-[calc(5.5rem+env(safe-area-inset-bottom))] z-30 flex h-11 items-center gap-2 rounded-pill border border-on-ink-border bg-ink px-4 text-libelle font-bold text-on-ink shadow-[0_8px_24px_rgb(23_36_58/0.25)] transition-transform hover:scale-[1.02] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus lg:right-6 lg:bottom-6 print:hidden"
      >
        <Icone nom="bulle" className="size-4 text-primary" />
        <span>Avis bêta</span>
      </button>

      {ouvert && (
        <FenetreFlottante titre="Avis bêta" onFermer={fermer}>
          {envoye ? (
            <div className="flex flex-col gap-4">
              <Alerte ton="succes">Merci pour votre retour ! Il a bien été transmis à l’équipe.</Alerte>
              <div className="flex gap-2">
                <Bouton variante="secondaire" className="flex-1" onClick={reinitialiser}>
                  Nouveau retour
                </Bouton>
                <Bouton className="flex-1" onClick={fermer}>
                  Fermer
                </Bouton>
              </div>
            </div>
          ) : (
            <form onSubmit={(e) => void soumettre(e)} className="flex flex-col gap-4" noValidate>
              <div>
                <p className="mb-1.5 text-libelle font-semibold text-text">Type de retour</p>
                <div role="radiogroup" aria-label="Type de retour" className="grid grid-cols-2 gap-2">
                  {CATEGORIES.map((c) => {
                    const selectionne = categorie === c.valeur
                    return (
                      <button
                        key={c.valeur}
                        type="button"
                        role="radio"
                        aria-checked={selectionne}
                        onClick={() => setCategorie(c.valeur)}
                        className={cx(
                          'h-11 rounded-field border text-libelle font-bold transition-colors',
                          selectionne
                            ? 'border-primary bg-primary-soft text-text'
                            : 'border-border-control bg-surface text-secondary',
                        )}
                      >
                        {c.libelle}
                      </button>
                    )
                  })}
                </div>
              </div>

              <div>
                <p className="mb-1.5 text-libelle font-semibold text-text">Note rapide (facultatif)</p>
                <div role="radiogroup" aria-label="Note sur 5" className="grid grid-cols-5 gap-2">
                  {[1, 2, 3, 4, 5].map((n) => {
                    const selectionnee = note === n
                    return (
                      <button
                        key={n}
                        type="button"
                        role="radio"
                        aria-checked={selectionnee}
                        aria-label={`${n} sur 5`}
                        onClick={() => setNote(selectionnee ? null : n)}
                        className={cx(
                          'h-10 rounded-field border text-corps font-extrabold transition-colors',
                          selectionnee
                            ? 'border-ink bg-ink text-on-ink'
                            : 'border-border-control bg-surface text-text',
                        )}
                      >
                        {n}
                      </button>
                    )
                  })}
                </div>
              </div>

              <ZoneTexte
                libelle="Votre retour"
                rows={4}
                maxLength={2000}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Ce qui fonctionne bien, un blocage rencontré, une idée d’amélioration…"
              />

              <p className="rounded-field bg-bg px-3 py-2 text-meta text-secondary">
                Contexte joint : <span className="font-mono text-text">{location.pathname}</span> · {plateforme}
                {viewport ? ` · ${viewport}` : ''}
              </p>

              {erreur && <Alerte ton="erreur">{erreur}</Alerte>}

              <div className="flex gap-2">
                <Bouton variante="secondaire" className="flex-1" onClick={fermer} disabled={envoi}>
                  Annuler
                </Bouton>
                <Bouton type="submit" className="flex-1" enCours={envoi}>
                  Envoyer
                </Bouton>
              </div>
            </form>
          )}
        </FenetreFlottante>
      )}
    </>
  )
}
