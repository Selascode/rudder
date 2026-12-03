import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { LIMITE_LISTE, nombreEnTexte } from '../../listes'
import { Bientot } from '../../ui/Bientot'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useMoi } from '../../m1/requetes'
import { lireRapport } from '../importCsv'
import { usePrestations } from '../requetes'
import { LiensImport } from './ImportCatalogue'

/**
 * E16 — Catalogue de prix (US-23, US-24). Import CSV avec modèle et rapport d'erreurs ;
 * import PDF et catalogue type en « Bientôt » (US-28, US-26) ; regroupement par métier en
 * « Bientôt » sans compteurs (aucune donnée inventée).
 */
export function Catalogue() {
  const navigate = useNavigate()
  const prestations = usePrestations()
  const entrepriseId = useMoi().data?.entreprise.id
  const [recherche, setRecherche] = useState('')
  const nombre = prestations.data?.length

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <EnTeteEcran
        titre="Catalogue de prix"
        retour="/accueil"
        sousTitre={nombre === undefined ? '…' : nombreEnTexte(nombre, 'prestation active', 'prestations actives')}
      />
      <main className="flex flex-col gap-5 px-6 py-5">
        <form
          role="search"
          onSubmit={(e) => {
            e.preventDefault()
            navigate(`/catalogue/prestations${recherche.trim() ? `?q=${encodeURIComponent(recherche.trim())}` : ''}`)
          }}
        >
          <ChampRecherche libelle="Rechercher une prestation" placeholder="Rechercher une prestation…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
        </form>

        <section className="flex flex-col gap-2" aria-label="Importer des prix">
          <div className="rounded-card border border-border bg-surface px-4">
            <Link to="/catalogue/import" className="flex min-h-16 items-center gap-3 pt-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
                <Icone nom="tableur" />
              </span>
              <span className="min-w-0 flex-1 text-corps font-bold">Importer un fichier Excel / CSV</span>
              <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
            </Link>
            <div className="pl-[52px]">
              <LiensImport rapport={entrepriseId ? lireRapport(entrepriseId) : null} />
            </div>
          </div>
          <Bientot id="e16.import-pdf" icone="document" sousTitre="Rudder lit les prix, vous validez" />
          <Bientot id="e16.catalogue-type" icone="mallette" sousTitre="Partir d’une base prête à ajuster" />
        </section>

        <section className="flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h2 className="text-section font-extrabold">Mes prestations</h2>
            <Link to="/catalogue/prestations" className="flex h-12 items-center text-libelle font-bold text-accent">
              Tout voir
            </Link>
          </div>
          {prestations.isPending && <Chargement libelle="Chargement du catalogue…" />}
          {prestations.isError && <EchecChargement message={prestations.error.message} onReessayer={() => void prestations.refetch()} />}
          {nombre !== undefined && (
            <Link to="/catalogue/prestations" className="flex min-h-16 items-center gap-3 rounded-card border border-border bg-surface px-4 py-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
                <Icone nom="liste" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-corps font-bold">Toutes mes prestations</span>
                <span className="block text-meta text-secondary">
                  {nombre === 0 ? 'Aucune prestation pour l’instant' : nombreEnTexte(nombre, 'prestation', 'prestations')}
                  {nombre >= LIMITE_LISTE && ' (affichage limité)'}
                </span>
              </span>
              <Icone nom="chevron" className="size-5 text-secondary" />
            </Link>
          )}
          <Bientot id="e16.metiers" icone="grille" sousTitre="Maçonnerie, plomberie, électricité…" />
          <Link to="/catalogue/prestations/nouvelle" className="flex h-14 items-center justify-center gap-2 rounded-card border-[1.5px] border-dashed border-primary bg-surface text-corps font-bold text-text">
            <Icone nom="plus" className="size-5 text-accent" />
            Nouvelle prestation
          </Link>
        </section>
      </main>
    </div>
  )
}
