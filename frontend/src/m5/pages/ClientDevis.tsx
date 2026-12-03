import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { libelleTypeClient } from '../../m4/clients'
import { useClient, useClients } from '../../m4/requetes'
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
function idCree(etat: unknown, cle: 'clientCree' | 'chantierCree'): string | null {
  if (typeof etat !== 'object' || etat === null || !(cle in etat)) return null
  const valeur: unknown = Reflect.get(etat, cle)
  return typeof valeur === 'string' ? valeur : null
}

function Chantiers({ clientId, choisi, choisir, retour }: { clientId: string; choisi: string | null; choisir: (id: string | null) => void; retour: string }) {
  const fiche = useClient(clientId)
  return (
    <Carte titre="Chantier">
      <h2 className="text-carte leading-tight font-extrabold">Où a lieu le chantier ?</h2>
      {fiche.data && <p className="-mt-2 text-libelle font-semibold text-label">Client : {fiche.data.nom_ou_raison_sociale}</p>}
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

function Formulaire({ devis }: { devis: Devis }) {
  const navigate = useNavigate()
  const etat = useLocation().state
  const retour = `/devis/${devis.id}/client`
  const clientCree = idCree(etat, 'clientCree')
  const [objet, setObjet] = useState(devis.objet ?? '')
  const [clientId, setClientId] = useState<string | null>(clientCree ?? devis.client_id)
  const [chantierId, setChantierId] = useState<string | null>(idCree(etat, 'chantierCree') ?? (clientCree ? null : devis.chantier_id))
  const [recherche, setRecherche] = useState('')
  const q = useDiffere(recherche.trim())
  const clients = useClients({ q })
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
        <Carte titre="Client">
          <h1 className="text-carte leading-tight font-extrabold">Qui est le client ?</h1>
          <Link
            to="/clients/nouveau"
            state={{ retour }}
            className="flex min-h-16 items-center gap-3 rounded-cta border-[1.5px] border-border-control bg-surface px-4 py-3"
          >
            <Icone nom="plus" className="size-5 shrink-0 text-label" />
            <span>
              <span className="block text-corps font-bold">Créer une fiche client</span>
              <span className="block text-meta text-secondary">Nouveau contact</span>
            </span>
          </Link>
          <ChampRecherche libelle="Rechercher un client" placeholder="Choisir un client existant…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
          {clients.isPending && <Chargement libelle="Chargement de vos clients…" />}
          {clients.isError && <EchecChargement message={clients.error.message} onReessayer={() => void clients.refetch()} />}
          {clients.data?.length === 0 && <p className="text-corps text-secondary">{q ? `Aucun client ne contient « ${q} ».` : 'Aucun client : créez la première fiche.'}</p>}
          {clients.data && clients.data.length > 0 && (
            <div role="radiogroup" aria-label="Client" aria-busy={clients.isFetching} className="flex flex-col gap-2">
              {clients.data.map((c) => (
                <Choix
                  key={c.id}
                  role="radio"
                  choisi={clientId === c.id}
                  onClick={() => choisirClient(c.id)}
                  icone="repertoire"
                  titre={c.nom_ou_raison_sociale}
                  sousTitre={[libelleTypeClient(c.type_client), c.adresse_facturation].filter(Boolean).join(' · ')}
                />
              ))}
            </div>
          )}
        </Carte>
        {clientId && <Chantiers clientId={clientId} choisi={chantierId} choisir={setChantierId} retour={retour} />}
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

/**
 * E10 bis 1 et 2 — Client et chantier du devis (US-15). Pas de dictée (devis manuel) : ni
 * extrait audio, ni nom détecté. « Créer une fiche client » ouvre E10 bis 1a et revient ici
 * avec le client créé (1b) ; « Autre adresse de chantier » ajoute un chantier au client.
 */
export function ClientDevis() {
  return (
    <GabaritDevis
      retour={(id) => `/devis/${id}`}
      contenu={(d) => (
        <>
          <EnTeteDevis devis={d} retour={`/devis/${d.id}`} statut="Client et chantier" />
          <Formulaire key={d.id} devis={d} />
        </>
      )}
    />
  )
}
