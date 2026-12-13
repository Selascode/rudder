import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { CaseACocher } from '../../ui/CaseACocher'
import { Carte } from '../../ui/Carte'
import { EnTeteCompact } from '../../ui/EnTeteCompact'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { LigneInfo } from '../../ui/LigneInfo'
import { consentementActif, useAccepterDictee, useConsentements, VERSION_TRAITEMENT_VOCAL } from '../requetes'

/**
 * E27 — Consentement avant la première dictée (US-42). Le consentement est explicite :
 * case à cocher puis « Accepter et dicter » ; un refus n'enregistre rien (E28).
 * Consentement déjà actif : renvoi direct vers la dictée (/devis/nouveau).
 */
export function ConsentementDictee() {
  const navigate = useNavigate()
  const [accepte, setAccepte] = useState(false)
  const accepter = useAccepterDictee()
  const consentements = useConsentements()

  if (consentementActif(consentements.data, 'TRAITEMENT_VOCAL_IA')) return <Navigate to="/devis/nouveau" replace />

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-2xl lg:max-w-4xl">
      <EnTeteCompact titre="Nouveau devis" statut="Dictée vocale" retour="/accueil" />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        {consentements.isPending && <Chargement />}
        {consentements.isError && <EchecChargement message={consentements.error.message} onReessayer={() => void consentements.refetch()} />}
        {consentements.isSuccess && (
          <Carte>
            <div><Badge>Vos données</Badge></div>
            <h1 className="text-carte leading-tight font-extrabold">Avant votre première dictée</h1>
            <p className="text-corps font-medium text-secondary">Votre voix est transcrite pour rédiger le devis. Voici ce que Rudder en fait :</p>
            <LigneInfo encadree icone="bouclier" titre="Hébergé en France" sousTitre="Audio et texte restent dans l’Union européenne." />
            <LigneInfo encadree icone="horloge" titre="Effacé sous 7 jours" sousTitre="L’audio et sa transcription sont supprimés automatiquement." />
            <LigneInfo encadree icone="interdit" titre="Jamais utilisé pour entraîner l’IA" sousTitre="Vos devis et ceux de vos clients restent les vôtres." />
            <CaseACocher checked={accepte} onChange={(e) => setAccepte(e.target.checked)}>
              J’accepte le traitement de ma voix par l’IA, selon la politique de confidentialité (version {VERSION_TRAITEMENT_VOCAL}).
            </CaseACocher>
          </Carte>
        )}
        {accepter.isError && <Alerte ton="erreur">{accepter.error.message}</Alerte>}
      </main>
      {consentements.isSuccess && (
        <BarreActions>
          <Bouton variante="secondaire" onClick={() => navigate('/consentement-dictee/refus')}>
            Refuser
          </Bouton>
          <Bouton
            className="flex-1"
            disabled={!accepte}
            enCours={accepter.isPending}
            onClick={() => accepter.mutate(undefined, { onSuccess: () => navigate('/devis/nouveau', { replace: true }) })}
          >
            Accepter et dicter
          </Bouton>
        </BarreActions>
      )}
    </div>
  )
}
