import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { BoutonSignalement } from '../../m2/BoutonSignalement'
import { useMoi } from '../../m1/requetes'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bientot } from '../../ui/Bientot'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { type Devis, estModifiable } from '../devis'
import { useModifierDevis } from '../requetes'
import { ETAPE_CHANTIER, ETAPE_CLIENT, etapeDeReprise, indexLigne, libelleEtape, nombreEtapes, urlRevision } from '../revision'
import { AvecCites, CarteClient, Chantiers, type Cites, idCree } from './ClientDevis'
import { EnTeteDevis, GabaritDevis } from './commun'
import { FormulaireLigne } from './LigneDevis'

const DUREE_SORTIE_MS = 260 // --animate-disparition (index.css)

/**
 * Enchaînement des cartes : la carte validée glisse vers le haut et disparaît, puis l'étape
 * suivante s'affiche (et apparaît). Sans animation si l'artisan l'a désactivée.
 */
function useSortie() {
  const navigate = useNavigate()
  const [sortie, setSortie] = useState(false)
  const sortir = (vers: string) => {
    const reduit = typeof window.matchMedia !== 'function' || window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (reduit) return void navigate(vers)
    setSortie(true)
    window.setTimeout(() => void navigate(vers), DUREE_SORTIE_MS)
  }
  return { classe: sortie ? 'animate-disparition' : 'animate-apparition motion-reduce:animate-none', sortir }
}

/** « Étape n sur N » et un segment par étape : faites en menthe, en cours en bleu nuit. */
function Progression({ devis, etape }: { devis: Devis; etape: number }) {
  const total = nombreEtapes(devis)
  const libelle = libelleEtape(devis, etape)
  return (
    <div className="flex flex-col gap-2 px-6 pt-4">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-libelle font-extrabold">
          Étape {etape} sur {total}
        </p>
        <p className="text-meta font-semibold text-secondary">{libelle}</p>
      </div>
      <div
        role="progressbar"
        aria-label="Révision guidée"
        aria-valuemin={1}
        aria-valuemax={total}
        aria-valuenow={etape}
        aria-valuetext={`Étape ${etape} sur ${total} : ${libelle}`}
        className="flex gap-1.5"
      >
        {Array.from({ length: total }, (_, i) => (
          <span key={i} className={`h-1 flex-1 rounded-pill transition-colors duration-300 ${i + 1 < etape ? 'bg-primary' : i + 1 === etape ? 'bg-ink' : 'bg-border'}`} />
        ))}
      </div>
    </div>
  )
}

function EtapeClient({ devis, cites }: { devis: Devis; cites: Cites | null }) {
  const navigate = useNavigate()
  const { classe, sortir } = useSortie()
  const clientCree = idCree(useLocation().state, 'clientCree')
  const [clientId, setClientId] = useState<string | null>(clientCree ?? devis.client_id)
  const [erreur, setErreur] = useState<string | null>(null)
  const modifier = useModifierDevis(devis.id)
  const suivant = urlRevision(devis.id, ETAPE_CHANTIER)

  const valider = () => {
    setErreur(null)
    if (!clientId) return setErreur('Choisissez un client ou créez sa fiche.')
    if (clientId === devis.client_id) return sortir(suivant)
    // Nouveau client : le chantier se choisit à l'étape suivante, parmi les siens.
    modifier.mutate({ client_id: clientId, chantier_id: null }, { onSuccess: () => sortir(suivant), onError: (e) => setErreur(messageErreur(e.erreur)) })
  }

  return (
    <>
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <div className={classe}>
          <CarteClient cites={cites} clientId={clientId} choisir={setClientId} retour={urlRevision(devis.id, ETAPE_CLIENT)} objet={devis.objet} />
        </div>
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      </main>
      <BarreActions>
        <Bouton variante="secondaire" onClick={() => navigate(`/devis/${devis.id}`)}>
          Retour
        </Bouton>
        <Bouton className="flex-1" enCours={modifier.isPending} onClick={valider}>
          <Icone nom="coche" className="size-5 text-text" />
          Valider le client
        </Bouton>
      </BarreActions>
    </>
  )
}

function EtapeChantier({ devis, clientId, cites }: { devis: Devis; clientId: string; cites: Cites | null }) {
  const navigate = useNavigate()
  const { classe, sortir } = useSortie()
  const [chantierId, setChantierId] = useState<string | null>(idCree(useLocation().state, 'chantierCree') ?? devis.chantier_id)
  const [erreur, setErreur] = useState<string | null>(null)
  const modifier = useModifierDevis(devis.id)
  const suivant = urlRevision(devis.id, ETAPE_CHANTIER + 1)

  const valider = () => {
    setErreur(null)
    if (chantierId === devis.chantier_id) return sortir(suivant)
    modifier.mutate({ chantier_id: chantierId }, { onSuccess: () => sortir(suivant), onError: (e) => setErreur(messageErreur(e.erreur)) })
  }

  return (
    <>
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <div className={classe}>
          <Chantiers clientId={clientId} choisi={chantierId} choisir={setChantierId} retour={urlRevision(devis.id, ETAPE_CHANTIER)} adresseCitee={cites?.adresse ?? null} objet={devis.objet} cites={cites} />
        </div>
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      </main>
      <BarreActions>
        <Bouton variante="secondaire" onClick={() => navigate(urlRevision(devis.id, ETAPE_CLIENT))}>
          Retour
        </Bouton>
        <Bouton className="flex-1" enCours={modifier.isPending} onClick={valider}>
          <Icone nom="coche" className="size-5 text-text" />
          Valider le chantier
        </Bouton>
      </BarreActions>
    </>
  )
}

function EtapeLigne({ devis, etape, index }: { devis: Devis; etape: number; index: number }) {
  const moi = useMoi()
  const { classe, sortir } = useSortie()
  const ligne = devis.lignes[index]
  if (moi.isPending) return <main className="px-6 pt-5"><Chargement /></main>
  if (moi.isError) return <main className="px-6 pt-5"><EchecChargement message={moi.error.message} onReessayer={() => void moi.refetch()} /></main>
  return (
    <FormulaireLigne
      devis={devis}
      ligne={ligne}
      entreprise={moi.data.entreprise}
      revision={{ precedent: urlRevision(devis.id, etape - 1), apresValidation: () => sortir(urlRevision(devis.id, etape + 1)), classeCarte: classe }}
    />
  )
}

/** Dernière étape (E10 bis 6) : suggestions de l'IA en « Bientôt » (US-21, V2), ajout à la main. */
function EtapeOublis({ devis, etape }: { devis: Devis; etape: number }) {
  const navigate = useNavigate()
  const { classe } = useSortie()
  return (
    <>
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <div className={classe}>
          <Carte>
            <div className="flex items-center gap-2">
              <Icone nom="cible" className="size-5 text-accent" />
              <Badge>Dernière étape</Badge>
            </div>
            <h1 className="text-carte leading-tight font-extrabold">Oublis possibles</h1>
            <Bientot id="e10bis.oublis" icone="cible" sousTitre="Lignes souvent ajoutées sur ce type de chantier" />
            <Link
              to={`/devis/${devis.id}/lignes/nouvelle`}
              className="flex min-h-14 items-center justify-center gap-2 rounded-cta border-[1.5px] border-dashed border-border-control text-corps font-bold"
            >
              <Icone nom="plus" className="size-5 text-text" />
              Ajouter une ligne à la main
            </Link>
          </Carte>
          {devis.demande_source_id && <BoutonSignalement demandeId={devis.demande_source_id} />}
        </div>
      </main>
      <BarreActions>
        <Bouton variante="secondaire" onClick={() => navigate(urlRevision(devis.id, etape - 1))}>
          Retour
        </Bouton>
        <Bouton className="flex-1" onClick={() => navigate(`/devis/${devis.id}/recapitulatif`)}>
          Récapitulatif
          <Icone nom="chevron" className="size-5 text-text" />
        </Bouton>
      </BarreActions>
    </>
  )
}

function Etape({ devis, etape }: { devis: Devis; etape: number }) {
  const index = indexLigne(devis, etape)
  if (index !== null) return <EtapeLigne key={devis.lignes[index]?.id} devis={devis} etape={etape} index={index} />
  if (etape === nombreEtapes(devis)) return <EtapeOublis devis={devis} etape={etape} />
  return (
    <AvecCites devis={devis}>
      {(cites) =>
        etape === ETAPE_CLIENT ? (
          <EtapeClient devis={devis} cites={cites} />
        ) : devis.client_id ? (
          <EtapeChantier devis={devis} clientId={devis.client_id} cites={cites} />
        ) : (
          <Navigate to={urlRevision(devis.id, ETAPE_CLIENT)} replace />
        )
      }
    </AvecCites>
  )
}

function Ecran({ devis }: { devis: Devis }) {
  const { etape: param } = useParams()
  if (!estModifiable(devis)) return <Navigate to={`/devis/${devis.id}`} replace />
  const etape = Number(param)
  // Sans étape (ou étape hors du devis) : reprise là où la révision s'est arrêtée.
  if (!Number.isInteger(etape) || etape < 1 || etape > nombreEtapes(devis)) return <Navigate to={urlRevision(devis.id, etapeDeReprise(devis))} replace />
  return (
    <>
      <EnTeteDevis devis={devis} retour={`/devis/${devis.id}`} statut="Révision guidée" />
      <Progression devis={devis} etape={etape} />
      <Etape key={etape} devis={devis} etape={etape} />
    </>
  )
}

/**
 * E10 bis — Révision guidée d'un devis dicté (DEC-051, annotation Figma 37-276) : une seule
 * carte à la fois, 1 Client · 2 Chantier · une ligne par carte · Oublis possibles, puis E11.
 * Valider une ligne signalée par l'IA retire son signalement : la révision reprend ensuite à
 * la première ligne non vérifiée. E10 reste la vue d'ensemble du devis.
 */
export function Revision() {
  return <GabaritDevis retour={(id) => `/devis/${id}`} contenu={(d) => <Ecran devis={d} />} />
}
