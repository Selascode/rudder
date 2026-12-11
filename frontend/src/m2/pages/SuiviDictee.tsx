import { Link, useNavigate, useParams } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { ETAPE_CLIENT, urlRevision } from '../../m5/revision'
import { BoutonSignalement } from '../BoutonSignalement'
import { EtapesTraitement, etapesDe } from '../composants'
import { type DemandeDetail, estTerminee, useDemande, useReessayer } from '../requetes'

const EN_COURS: Partial<Record<DemandeDetail['statut'], string>> = {
  ENVOYE: 'En file d’attente',
  TRANSCRIPTION: 'Transcription de l’enregistrement',
  EXTRACTION: 'Lecture des lignes et des quantités',
}

function Resultat({ demande }: { demande: DemandeDetail }) {
  const navigate = useNavigate()
  const reessayer = useReessayer(demande.id)

  if (demande.statut === 'PRET') {
    const devisId = demande.devis_id
    return devisId ? (
      <div className="flex flex-col gap-3">
        <Alerte ton="succes">Votre devis est prêt : vérifiez-le étape par étape (client, chantier, puis chaque ligne), puis validez-le.</Alerte>
        <Bouton pleineLargeur onClick={() => navigate(urlRevision(devisId, ETAPE_CLIENT))}>
          Vérifier le devis
        </Bouton>
        <Link to={`/devis/${devisId}`} className="flex h-12 items-center justify-center text-corps font-bold text-accent">
          Voir tout le devis
        </Link>
      </div>
    ) : (
      <Alerte>Le brouillon issu de cette dictée a été supprimé.</Alerte>
    )
  }
  if (demande.statut === 'ERREUR') {
    return (
      <div className="flex flex-col gap-3">
        <Alerte ton="erreur">{demande.erreur_message ?? 'Le traitement a échoué.'}</Alerte>
        {reessayer.isError && <Alerte ton="erreur">{messageErreur(reessayer.error.erreur, 'Impossible de relancer cette dictée.')}</Alerte>}
        {reessayer.isError && reessayer.error.statut === 403 && (
          <Link to="/consentement-dictee" className="flex h-12 items-center text-corps font-bold text-accent">
            Revoir mon consentement à la dictée
          </Link>
        )}
        <Bouton pleineLargeur enCours={reessayer.isPending} onClick={() => reessayer.mutate()}>
          Réessayer
        </Bouton>
        <Link to="/devis/catalogue" className="flex h-12 items-center justify-center text-corps font-bold text-accent">
          Créer le devis à la main
        </Link>
      </div>
    )
  }
  return (
    <div role="status" className="flex items-center gap-3 rounded-card border border-primary/40 bg-primary-soft p-4">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-field bg-surface">
        <Icone nom="chargement" className="size-5 animate-spin text-accent motion-reduce:animate-none" />
      </span>
      <div>
        <p className="text-corps font-bold text-text">Analyse en cours</p>
        <p className="text-meta font-medium text-secondary">{EN_COURS[demande.statut] ?? 'Traitement en cours'}</p>
      </div>
    </div>
  )
}

/** Suivi d'une dictée reçue par le serveur (US-09) : étapes, résultat, « Réessayer ». */
export function SuiviDictee() {
  const { id = '' } = useParams()
  const demande = useDemande(id)
  const d = demande.data

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre="Suivi de la dictée"
        sousTitre={d ? `${d.type_source === 'VOCAL' ? 'Dictée vocale' : 'Saisie écrite'} du ${new Date(d.created_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}` : undefined}
        retour="/devis/dictees"
      />
      <main className="flex flex-col gap-5 px-6 pt-5 pb-10">
        {demande.isPending && <Chargement libelle="Chargement de la dictée…" />}
        {demande.isError && <EchecChargement message={demande.error.message} onReessayer={() => void demande.refetch()} />}
        {d && (
          <>
            <Resultat demande={d} />
            <EtapesTraitement etapes={etapesDe({ local: false, demande: d, transcrite: d.texte !== null })} />
            {d.texte && (
              <Carte titre={d.type_source === 'VOCAL' ? 'Transcription' : 'Votre texte'}>
                <p className="text-corps font-medium whitespace-pre-line text-text">{d.texte}</p>
              </Carte>
            )}
            {estTerminee(d.statut) && <BoutonSignalement demandeId={d.id} />}
          </>
        )}
      </main>
    </div>
  )
}
