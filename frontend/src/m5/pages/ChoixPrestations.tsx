import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { type EchecApi, messageErreur } from '../../api/erreurs'
import { libelleType, uniteCourte } from '../../m3/catalogue'
import { usePagesPrestations } from '../../m3/requetes'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { EnTeteCompact } from '../../ui/EnTeteCompact'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useDiffere } from '../../useDiffere'
import type { Devis } from '../devis'
import { useAjouterLignes, useCreerDevis } from '../requetes'
import { Choix } from './commun'

type Suite = 'devis' | 'ligne-libre'

/**
 * E30 — Nouveau devis depuis le catalogue (US-16, sans IA) : choix de prestations, chacune
 * devient une ligne (prix du catalogue recopié par le serveur, « À renseigner » s'il est vide,
 * RG_02). « Ajouter une ligne libre » : ligne hors catalogue, prix à renseigner.
 * Sert aussi à compléter un devis existant (`/devis/:id/catalogue`).
 * Depuis une fiche client (`?client=…`), le devis est créé pour ce client.
 */
export function ChoixPrestations() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const clientId = params.get('client')
  const navigate = useNavigate()
  const [recherche, setRecherche] = useState('')
  const q = useDiffere(recherche.trim())
  const prestations = usePagesPrestations({ q, actif: true })
  const affichees = prestations.data?.pages.flat()
  const [choisies, setChoisies] = useState<string[]>([])
  const [erreur, setErreur] = useState<string | null>(null)
  const creer = useCreerDevis()
  const ajouter = useAjouterLignes(id ?? '')
  const enCours = creer.isPending || ajouter.isPending
  const annuler = id ? `/devis/${id}` : clientId ? `/clients/${clientId}` : '/accueil'

  const basculer = (prestationId: string) =>
    setChoisies((c) => (c.includes(prestationId) ? c.filter((x) => x !== prestationId) : [...c, prestationId]))

  const continuer = (suite: Suite) => {
    setErreur(null)
    const lignes = choisies.map((prestation_id) => ({ prestation_id, quantite: '1' }))
    const ouvrir = (devisId: string) => navigate(suite === 'devis' ? `/devis/${devisId}` : `/devis/${devisId}/lignes/nouvelle`, { replace: true })
    const rappels = { onSuccess: (d: Devis) => ouvrir(d.id), onError: (e: EchecApi) => setErreur(messageErreur(e.erreur)) }
    if (!id) return creer.mutate({ client_id: clientId, lignes }, rappels)
    if (lignes.length === 0) return ouvrir(id)
    ajouter.mutate(lignes, rappels)
  }

  const nombre = choisies.length
  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <EnTeteCompact titre={id ? 'Ajouter des lignes' : 'Nouveau devis'} statut="Sans dictée" retour={annuler} />
      <main className="px-6 pt-5 pb-36">
        <section className="flex flex-col gap-4 rounded-card border border-border bg-surface p-5 shadow-[0_2px_8px_rgb(23_36_58/0.04)]">
          <div><Badge>Catalogue</Badge></div>
          <h1 className="text-carte leading-tight font-extrabold">Ajoutez vos prestations</h1>
          <ChampRecherche libelle="Rechercher une prestation" placeholder="Rechercher une prestation…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
          {prestations.isPending && <Chargement libelle="Chargement du catalogue…" />}
          {prestations.isError && !prestations.isFetchNextPageError && <EchecChargement message={prestations.error.message} onReessayer={() => void prestations.refetch()} />}
          {affichees?.length === 0 && (
            <p className="text-corps text-secondary">
              {q ? `Aucune prestation ne contient « ${q} ».` : 'Votre catalogue est vide : ajoutez une ligne libre, ou '}
              {!q && <Link to="/catalogue" className="font-bold text-accent">créez vos prestations</Link>}
              {!q && '.'}
            </p>
          )}
          {affichees && affichees.length > 0 && (
            <div role="group" aria-label="Prestations du catalogue" aria-busy={prestations.isFetching} className="flex flex-col gap-2">
              {affichees.map((p) => (
                <Choix
                  key={p.id}
                  role="checkbox"
                  choisi={choisies.includes(p.id)}
                  onClick={() => basculer(p.id)}
                  icone="liste"
                  titre={p.designation}
                  sousTitre={`${p.prix_unitaire_ht === null ? 'Prix à renseigner' : `${formaterEuros(p.prix_unitaire_ht)} HT / ${uniteCourte(p.unite)}`} · ${libelleType(p.type_ligne)}`}
                />
              ))}
            </div>
          )}
          {prestations.hasNextPage && (
            <Bouton variante="secondaire" pleineLargeur enCours={prestations.isFetchingNextPage} onClick={() => void prestations.fetchNextPage()}>
              Afficher plus
            </Bouton>
          )}
          <button
            type="button"
            onClick={() => continuer('ligne-libre')}
            disabled={enCours}
            className="flex min-h-16 w-full items-center gap-3 rounded-cta border-[1.5px] border-border-control bg-surface px-4 py-3 text-left disabled:opacity-50"
          >
            <Icone nom="plus" className="size-5 shrink-0 text-label" />
            <span>
              <span className="block text-corps font-bold">Ajouter une ligne libre</span>
              <span className="block text-meta text-secondary">Hors catalogue · prix à renseigner</span>
            </span>
          </button>
          {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
        </section>
      </main>
      <BarreActions>
        <Bouton variante="secondaire" onClick={() => navigate(annuler)}>
          Annuler
        </Bouton>
        <Bouton className="flex-1" disabled={nombre === 0} enCours={enCours} onClick={() => continuer('devis')}>
          <Icone nom="coche" className="size-5 text-text" />
          Continuer ({nombre} {nombre > 1 ? 'lignes' : 'ligne'})
        </Bouton>
      </BarreActions>
    </div>
  )
}
