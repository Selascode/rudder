import { type ReactNode, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { useAudioDemande, useDemande } from '../../m2/requetes'
import { libelleTypeClient } from '../../m4/clients'
import { motDeRecherche, type Prerempli } from '../../m4/prerempli'
import { useClient, usePagesClients } from '../../m4/requetes'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { ChampTexte } from '../../ui/ChampTexte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useDiffere } from '../../useDiffere'
import { type Devis, estModifiable } from '../devis'
import { useModifierDevis } from '../requetes'
import { Choix, EnTeteDevis, GabaritDevis } from './commun'

/** Retour depuis la création d'un client ou d'un chantier (E10 bis 1b) : ids à présélectionner. */
export function idCree(etat: unknown, cle: 'clientCree' | 'chantierCree'): string | null {
  if (typeof etat !== 'object' || etat === null || !(cle in etat)) return null
  const valeur: unknown = Reflect.get(etat, cle)
  return typeof valeur === 'string' ? valeur : null
}

/** Client, type, adresse et extrait source de la dictée d'origine (DEC-049, US-13). */
export interface Cites {
  demandeId: string
  client: string | null
  type_client: 'PARTICULIER' | 'PRO' | null
  adresse: string | null
  audioDisponible: boolean
  texte: string | null
}

const STYLE_LIEN_CHOIX = 'flex min-h-16 items-center gap-3 rounded-cta border-[1.5px] border-border-control bg-surface px-4 py-3'

/** US-13 : écoute audio et transcription de la dictée à côté des champs extraits (E10 bis 1 et 2). */
function ExtraitDictee({ cites }: { cites: Cites }) {
  const [ecouteOuverte, setEcouteOuverte] = useState(false)
  const [texteOuvert, setTexteOuvert] = useState(false)
  const audio = useAudioDemande(cites.demandeId, ecouteOuverte && cites.audioDisponible)
  const [urlAudio, setUrlAudio] = useState<string | null>(null)

  useEffect(() => {
    if (!audio.data) return setUrlAudio(null)
    const objet = URL.createObjectURL(audio.data)
    setUrlAudio(objet)
    return () => URL.revokeObjectURL(objet)
  }, [audio.data])

  if (!cites.audioDisponible && !cites.texte) {
    return (
      <p className="rounded-field border border-border bg-bg px-3 py-2 text-meta text-secondary">
        Audio et transcription effacés après 7 jours (conservation limitée RGPD).
      </p>
    )
  }

  return (
    <div className="flex flex-col gap-2 rounded-field border border-border bg-bg p-3">
      <div className="flex flex-wrap items-center gap-2">
        {cites.audioDisponible && (
          <button
            type="button"
            aria-expanded={ecouteOuverte}
            onClick={() => setEcouteOuverte((v) => !v)}
            className="inline-flex h-10 items-center gap-2 rounded-pill border border-border-control bg-surface px-3 text-libelle font-bold text-text"
          >
            <Icone nom="lecture" className="size-4 text-accent" />
            {ecouteOuverte ? 'Masquer l’audio' : 'Écouter la dictée'}
          </button>
        )}
        {cites.texte && (
          <button
            type="button"
            aria-expanded={texteOuvert}
            onClick={() => setTexteOuvert((v) => !v)}
            className="inline-flex h-10 items-center gap-2 rounded-pill border border-border-control bg-surface px-3 text-libelle font-bold text-text"
          >
            <Icone nom="document" className="size-4 text-accent" />
            {texteOuvert ? 'Masquer le texte' : 'Voir la transcription'}
          </button>
        )}
      </div>
      {ecouteOuverte && (
        <div>
          {audio.isPending && <p className="text-meta text-secondary">Chargement de l’audio…</p>}
          {audio.isError && <p className="text-meta text-error">{audio.error.message}</p>}
          {urlAudio && <audio controls src={urlAudio} aria-label="Enregistrement de la dictée" className="w-full" />}
        </div>
      )}
      {texteOuvert && cites.texte && (
        <p className="rounded-field bg-surface p-2.5 text-meta whitespace-pre-wrap text-text">{cites.texte}</p>
      )}
    </div>
  )
}

/** Nom ou adresse cités, en titre (maquette E10 bis 1 et 2), avec « Modifier » éventuel. */
function Cite({ valeur, modifier }: { valeur: string; modifier?: { vers: string; etat: object; libelle: string } }) {
  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-[22px] leading-tight font-extrabold break-words">{valeur}</p>
        {modifier && (
          <Link
            to={modifier.vers}
            state={modifier.etat}
            aria-label={modifier.libelle}
            className="inline-flex min-h-12 items-center gap-1.5 rounded-pill border-[1.5px] border-border-control bg-surface px-3 text-libelle font-bold text-accent"
          >
            <Icone nom="crayon" className="size-4" />
            Modifier
          </Link>
        )}
      </div>
      <p className="text-meta text-secondary">Cité dans la dictée</p>
    </div>
  )
}

export function Chantiers({ clientId, choisi, choisir, retour, adresseCitee, objet, cites }: {
  clientId: string
  choisi: string | null
  choisir: (id: string | null) => void
  retour: string
  adresseCitee: string | null
  objet: string | null
  cites?: Cites | null
}) {
  const fiche = useClient(clientId)
  const prerempli: Prerempli = { nom: null, type_client: null, chantier_adresse: adresseCitee, chantier_libelle: objet }
  return (
    <Carte titre="Chantier">
      <h2 className="text-carte leading-tight font-extrabold">Où a lieu le chantier ?</h2>
      {fiche.data && <p className="-mt-2 text-libelle font-semibold text-label">Client : {fiche.data.nom_ou_raison_sociale}</p>}
      {adresseCitee && (
        <>
          {cites && <ExtraitDictee cites={cites} />}
          <Cite valeur={adresseCitee} />
          <Link to={`/clients/${clientId}/chantiers/nouveau`} state={{ retour, prerempli }} className={STYLE_LIEN_CHOIX}>
            <Icone nom="plus" className="size-5 shrink-0 text-label" />
            <span>
              <span className="block text-corps font-bold">Créer le chantier à cette adresse</span>
              <span className="block text-meta text-secondary">Adresse préremplie, modifiable</span>
            </span>
          </Link>
        </>
      )}
      {fiche.isPending && <Chargement libelle="Chargement des chantiers…" />}
      {fiche.isError && <EchecChargement message={fiche.error.message} onReessayer={() => void fiche.refetch()} />}
      {fiche.data && (
        <div role="radiogroup" aria-label="Chantier" className="flex flex-col gap-2">
          <Choix
            role="radio"
            choisi={choisi === null}
            onClick={() => choisir(null)}
            icone="repere"
            titre="Adresse de facturation"
            sousTitre={fiche.data.adresse_facturation ?? 'Adresse du client non renseignée'}
          />
          {fiche.data.chantiers.map((c) => (
            <Choix key={c.id} role="radio" choisi={choisi === c.id} onClick={() => choisir(c.id)} icone="repere" titre={c.libelle} sousTitre={c.adresse_chantier} />
          ))}
          <Link
            to={`/clients/${clientId}/chantiers/nouveau`}
            state={{ retour }}
            className="flex min-h-16 items-center gap-3 rounded-cta border-[1.5px] border-border-control bg-surface px-4 py-3"
          >
            <Icone nom="plus" className="size-5 shrink-0 text-label" />
            <span>
              <span className="block text-corps font-bold">Autre adresse de chantier</span>
              <span className="block text-meta text-secondary">Saisir une adresse différente</span>
            </span>
          </Link>
        </div>
      )}
    </Carte>
  )
}

/**
 * Carte « Qui est le client ? » (E10 bis 1) : nom cité, extrait audio/transcription (US-13),
 * création de fiche préremplie, recherche paginée sans plafond 200.
 */
export function CarteClient({ cites, clientId, choisir, retour, objet }: {
  cites: Cites | null
  clientId: string | null
  choisir: (id: string) => void
  retour: string
  objet: string | null
}) {
  // Client cité mais non reconnu (nom pas exactement celui d'une fiche) : recherche amorcée.
  const [recherche, setRecherche] = useState(cites?.client && clientId === null ? motDeRecherche(cites.client) : '')
  const q = useDiffere(recherche.trim())
  const clients = usePagesClients({ q })
  const affiches = clients.data?.pages.flat()
  const nomCite = cites?.client ?? null
  // Fiche préremplie avec ce que la dictée cite (DEC-049) ; sans dictée, fiche vierge.
  const prerempli: Prerempli = {
    nom: nomCite,
    type_client: cites?.type_client ?? null,
    chantier_adresse: cites?.adresse ?? null,
    chantier_libelle: cites?.adresse ? objet : null,
  }
  const creation = cites ? { retour, prerempli } : { retour }

  return (
    <Carte titre="Client">
      <h1 className="text-carte leading-tight font-extrabold">Qui est le client ?</h1>
      {cites && <ExtraitDictee cites={cites} />}
      {nomCite && <Cite valeur={nomCite} modifier={clientId === null ? { vers: '/clients/nouveau', etat: creation, libelle: `Modifier « ${nomCite} » avant de créer la fiche` } : undefined} />}
      <Link to="/clients/nouveau" state={creation} className={STYLE_LIEN_CHOIX}>
        <Icone nom="plus" className="size-5 shrink-0 text-label" />
        {nomCite && clientId === null ? (
          <span>
            <span className="block text-corps font-bold break-words">Créer la fiche « {nomCite} »</span>
            <span className="block text-meta text-secondary">Aucune fiche à ce nom exact</span>
          </span>
        ) : (
          <span>
            <span className="block text-corps font-bold">Créer une fiche client</span>
            <span className="block text-meta text-secondary">Nouveau contact</span>
          </span>
        )}
      </Link>
      <ChampRecherche libelle="Rechercher un client" placeholder="Choisir un client existant…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
      {clients.isPending && <Chargement libelle="Chargement de vos clients…" />}
      {clients.isError && !clients.isFetchNextPageError && <EchecChargement message={clients.error.message} onReessayer={() => void clients.refetch()} />}
      {affiches?.length === 0 && <p className="text-corps text-secondary">{q ? `Aucun client ne contient « ${q} ».` : 'Aucun client : créez la première fiche.'}</p>}
      {affiches && affiches.length > 0 && (
        <div role="radiogroup" aria-label="Client" aria-busy={clients.isFetching} className="flex flex-col gap-2">
          {affiches.map((c) => (
            <Choix
              key={c.id}
              role="radio"
              choisi={clientId === c.id}
              onClick={() => choisir(c.id)}
              icone="repertoire"
              titre={c.nom_ou_raison_sociale}
              sousTitre={[libelleTypeClient(c.type_client), c.adresse_facturation].filter(Boolean).join(' · ')}
            />
          ))}
        </div>
      )}
      {clients.hasNextPage && (
        <Bouton variante="secondaire" pleineLargeur enCours={clients.isFetchingNextPage} onClick={() => void clients.fetchNextPage()}>
          Afficher plus
        </Bouton>
      )}
    </Carte>
  )
}

function Formulaire({ devis, cites }: { devis: Devis; cites: Cites | null }) {
  const navigate = useNavigate()
  const etat = useLocation().state
  const retour = `/devis/${devis.id}/client`
  const clientCree = idCree(etat, 'clientCree')
  const [objet, setObjet] = useState(devis.objet ?? '')
  const [clientId, setClientId] = useState<string | null>(clientCree ?? devis.client_id)
  const [chantierId, setChantierId] = useState<string | null>(idCree(etat, 'chantierCree') ?? (clientCree ? null : devis.chantier_id))
  const modifier = useModifierDevis(devis.id)
  const [erreur, setErreur] = useState<string | null>(null)

  const choisirClient = (id: string) => {
    if (id !== clientId) setChantierId(null) // le chantier suit son client
    setClientId(id)
  }

  const valider = () => {
    setErreur(null)
    if (objet.trim().length > 255) return setErreur('Objet : 255 caractères maximum.')
    modifier.mutate(
      { objet: objet.trim() || null, client_id: clientId, chantier_id: clientId ? chantierId : null },
      { onSuccess: () => navigate(`/devis/${devis.id}`), onError: (e) => setErreur(messageErreur(e.erreur)) },
    )
  }

  if (!estModifiable(devis)) {
    return (
      <main className="px-6 pt-5">
        <Alerte ton="info">Ce devis est validé : son client ne change plus. Créez une nouvelle version pour le corriger.</Alerte>
      </main>
    )
  }

  return (
    <>
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <Carte titre="Devis">
          <ChampTexte libelle="Objet du devis" placeholder="Ex. Salle de bain" value={objet} onChange={(e) => setObjet(e.target.value)} maxLength={255} />
        </Carte>
        <CarteClient cites={cites} clientId={clientId} choisir={choisirClient} retour={retour} objet={objet.trim() || null} />
        {clientId && (
          <Chantiers clientId={clientId} choisi={chantierId} choisir={setChantierId} retour={retour} adresseCitee={cites?.adresse ?? null} objet={objet.trim() || null} cites={cites} />
        )}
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

/** Devis dicté : client, type, adresse et extrait lus sur la dictée (m2) avant d'afficher la suite. */
function AvecDictee({ demandeId, children }: { demandeId: string; children: (cites: Cites | null) => ReactNode }) {
  const demande = useDemande(demandeId)
  if (demande.isPending) {
    return (
      <main className="px-6 pt-5">
        <Chargement libelle="Lecture de la dictée…" />
      </main>
    )
  }
  const d = demande.data
  return children(
    d
      ? {
          demandeId: d.id,
          client: d.client_cite,
          type_client: d.type_client_cite,
          adresse: d.adresse_citee,
          audioDisponible: d.audio_disponible,
          texte: d.texte,
        }
      : null,
  )
}

/** Éléments cités par la dictée d'un devis modifiable (DEC-049) ; `null` pour un devis manuel. */
export function AvecCites({ devis, children }: { devis: Devis; children: (cites: Cites | null) => ReactNode }) {
  return devis.demande_source_id && estModifiable(devis) ? <AvecDictee demandeId={devis.demande_source_id}>{children}</AvecDictee> : children(null)
}

/** E10 bis 1 et 2 — Client et chantier du devis (US-13, US-15). */
export function ClientDevis() {
  return (
    <GabaritDevis
      retour={(id) => `/devis/${id}`}
      contenu={(d) => (
        <>
          <EnTeteDevis devis={d} retour={`/devis/${d.id}`} statut="Client et chantier" />
          <AvecCites key={d.id} devis={d}>
            {(cites) => <Formulaire devis={d} cites={cites} />}
          </AvecCites>
        </>
      )}
    />
  )
}
