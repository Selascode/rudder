import { useState } from 'react'
import { Link } from 'react-router'
import { BandeauLectureHorsLigne } from '../../horsLigne/SynchroHorsLigne'
import { nombreEnTexte } from '../../listes'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { cx } from '../../ui/classes'
import { ActionEnTete, EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useDiffere } from '../../useDiffere'
import { type Client, initiales, lettreDeGroupe, libelleTypeClient, type TypeClient } from '../clients'
import { usePagesClients } from '../requetes'

const FILTRES: Array<{ valeur: TypeClient | undefined; libelle: string }> = [
  { valeur: undefined, libelle: 'Tous' },
  { valeur: 'PARTICULIER', libelle: 'Particuliers' },
  { valeur: 'PRO', libelle: 'Professionnels' },
]

/** Pastille d'initiales (E18, E19) : menthe douce, texte accent. */
export function Avatar({ nom, grand = false }: { nom: string; grand?: boolean }) {
  return (
    <span aria-hidden="true" className={cx('flex shrink-0 items-center justify-center rounded-full bg-primary-soft font-extrabold text-accent', grand ? 'size-16 text-[22px]' : 'size-11 text-corps')}>
      {initiales(nom)}
    </span>
  )
}

/** Regroupe la liste (déjà triée par l'API) par lettre initiale. */
function parLettre(clients: Client[]): Array<[string, Client[]]> {
  const groupes = new Map<string, Client[]>()
  for (const c of clients) {
    const lettre = lettreDeGroupe(c.nom_ou_raison_sociale)
    groupes.set(lettre, [...(groupes.get(lettre) ?? []), c])
  }
  return [...groupes]
}

/**
 * E18 — Clients (US-34) : recherche par nom, filtres par type et « Devis en cours »,
 * pagination infinie par pages de 200 (« Afficher plus », plus aucun plafond).
 */
export function Clients() {
  const [recherche, setRecherche] = useState('')
  const [type, setType] = useState<TypeClient | undefined>(undefined)
  const [avecDevisEnCours, setAvecDevisEnCours] = useState(false)
  const q = useDiffere(recherche.trim())
  const clients = usePagesClients({ q, type, avecDevisEnCours })
  const liste = clients.data?.pages.flat()

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre="Clients"
        retour="/accueil"
        action={<ActionEnTete vers="/clients/nouveau">Nouveau</ActionEnTete>}
        sousTitre={liste === undefined ? '…' : nombreEnTexte(liste.length, 'client', 'clients', clients.hasNextPage)}
      />
      <main className="flex flex-col gap-4 px-6 py-5">
        <BandeauLectureHorsLigne />
        <ChampRecherche libelle="Rechercher un client" placeholder="Nom du client…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
        <div role="group" aria-label="Filtres" className="-mx-6 flex gap-2 overflow-x-auto px-6 pb-1">
          {FILTRES.map((f) => (
            <button
              key={f.libelle}
              type="button"
              aria-pressed={type === f.valeur}
              onClick={() => setType(f.valeur)}
              className={cx(
                'h-12 shrink-0 rounded-pill px-4 text-libelle font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
                type === f.valeur ? 'bg-ink text-on-ink' : 'border-[1.5px] border-border-control bg-surface text-text',
              )}
            >
              {f.libelle}
            </button>
          ))}
          <button
            type="button"
            aria-pressed={avecDevisEnCours}
            onClick={() => setAvecDevisEnCours((v) => !v)}
            className={cx(
              'h-12 shrink-0 rounded-pill px-4 text-libelle font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
              avecDevisEnCours ? 'bg-ink text-on-ink' : 'border-[1.5px] border-border-control bg-surface text-text',
            )}
          >
            Devis en cours
          </button>
        </div>

        {clients.isPending && <Chargement libelle="Chargement de vos clients…" />}
        {clients.isError && !clients.isFetchNextPageError && <EchecChargement message={clients.error.message} onReessayer={() => void clients.refetch()} />}
        {liste && liste.length === 0 && (
          <p className="rounded-card border border-border bg-surface p-5 text-center text-corps text-secondary">
            {q || type || avecDevisEnCours ? 'Aucun client ne correspond à votre recherche.' : 'Aucun client : créez le premier avec « Nouveau ».'}
          </p>
        )}
        {liste && liste.length > 0 && (
          <div aria-busy={clients.isFetching} className="overflow-hidden rounded-card border border-border bg-surface">
            {parLettre(liste).map(([lettre, groupe]) => (
              <section key={lettre} aria-label={`Lettre ${lettre}`}>
                <h2 className="bg-bg px-4 py-1.5 text-meta font-bold text-label">{lettre}</h2>
                <ul aria-label={`Clients ${lettre}`}>
                  {groupe.map((c) => (
                    <li key={c.id}>
                      <Link to={`/clients/${c.id}`} className="flex min-h-16 items-center gap-3 px-4 py-2.5">
                        <Avatar nom={c.nom_ou_raison_sociale} />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[15px] font-bold">{c.nom_ou_raison_sociale}</span>
                          <span className="flex flex-wrap items-center gap-2 text-meta text-secondary">
                            <span>{libelleTypeClient(c.type_client)}</span>
                            {(c.nb_devis_en_cours ?? 0) > 0 && (
                              <Badge ton="accent">
                                {c.nb_devis_en_cours} devis en cours
                              </Badge>
                            )}
                          </span>
                        </span>
                        <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
        {clients.hasNextPage && (
          <Bouton variante="secondaire" pleineLargeur enCours={clients.isFetchingNextPage} onClick={() => void clients.fetchNextPage()}>
            Afficher plus
          </Bouton>
        )}
        {clients.isFetchNextPageError && <EchecChargement message={clients.error.message} onReessayer={() => void clients.fetchNextPage()} />}
      </main>
    </div>
  )
}
