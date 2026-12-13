import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { BandeauLectureHorsLigne } from '../../horsLigne/SynchroHorsLigne'
import { LIMITE_LISTE, nombreEnTexte } from '../../listes'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useMoi } from '../../m1/requetes'
import { CODES_METIER, libelleMetier, type Metier, type MetierCatalogue, type ResultatCatalogueMetier } from '../catalogue'
import { lireRapport } from '../importCsv'
import { useCataloguesMetiers, useChargerCatalogueMetier, usePrestations } from '../requetes'
import { LiensImport } from './ImportCatalogue'

/** Panneau dépliable de chargement d'un catalogue de départ par métier (US-26, RG_02). */
function CarteCatalogueType() {
  const [ouvert, setOuvert] = useState(false)
  const [resultat, setResultat] = useState<ResultatCatalogueMetier | null>(null)
  const [metierEnCours, setMetierEnCours] = useState<MetierCatalogue | null>(null)
  const metiers = useCataloguesMetiers(ouvert)
  const charger = useChargerCatalogueMetier()

  const lancer = (code: MetierCatalogue) => {
    setResultat(null)
    setMetierEnCours(code)
    charger.mutate(code, {
      onSuccess: (res) => {
        setResultat(res)
        setMetierEnCours(null)
      },
      onError: () => setMetierEnCours(null),
    })
  }

  return (
    <div className="rounded-card border border-border bg-surface">
      <button
        type="button"
        aria-expanded={ouvert}
        onClick={() => setOuvert((v) => !v)}
        className="flex min-h-16 w-full items-center gap-3 px-4 py-3 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus"
      >
        <span className="flex size-10 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
          <Icone nom="mallette" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-corps font-bold">Catalogue type par métier</span>
          <span className="block text-meta text-secondary">Partir d’une base prête à ajuster (prix à renseigner)</span>
        </span>
        <Icone nom="chevron" className={`size-5 shrink-0 text-secondary transition-transform ${ouvert ? 'rotate-90' : ''}`} />
      </button>

      {ouvert && (
        <div className="flex flex-col gap-3 border-t border-border px-4 py-4">
          <p className="text-meta text-secondary">
            Ajoute les prestations courantes d’un métier et leurs alias vocaux. Aucun prix n’est inventé : vous fixez vos propres tarifs.
          </p>
          {resultat && (
            <Alerte ton="succes">
              {resultat.nb_ajoutees > 0 ? (
                <>
                  {nombreEnTexte(resultat.nb_ajoutees, 'prestation ajoutée', 'prestations ajoutées')} ({resultat.libelle})
                  {resultat.nb_deja_presentes > 0 && ` · ${resultat.nb_deja_presentes} déjà présente${resultat.nb_deja_presentes > 1 ? 's' : ''}`}.
                  {' '}Pensez à renseigner vos tarifs.{' '}
                  <Link to={`/catalogue/prestations?metier=${resultat.metier}`} className="underline">
                    Voir ces prestations
                  </Link>
                </>
              ) : (
                <>Toutes les prestations du catalogue « {resultat.libelle} » sont déjà dans votre catalogue.</>
              )}
            </Alerte>
          )}
          {charger.isError && <Alerte ton="erreur">{messageErreur(charger.error.erreur, 'Impossible de charger ce catalogue.')}</Alerte>}
          {metiers.isPending && <Chargement libelle="Chargement des métiers…" />}
          {metiers.isError && <EchecChargement message={metiers.error.message} onReessayer={() => void metiers.refetch()} />}
          {metiers.data && (
            <ul aria-label="Catalogues types par métier" className="flex flex-col gap-2">
              {metiers.data.map((m) => (
                <li key={m.code} className="flex items-center gap-3 rounded-field border border-border bg-bg p-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-corps font-bold">{m.libelle}</p>
                    <p className="text-meta text-secondary">
                      {nombreEnTexte(m.nb_prestations, 'prestation', 'prestations')} · {m.description}
                    </p>
                  </div>
                  <Bouton
                    variante="secondaire"
                    enCours={metierEnCours === m.code}
                    disabled={charger.isPending && metierEnCours !== m.code}
                    onClick={() => lancer(m.code)}
                  >
                    Charger
                  </Bouton>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

/**
 * E16 — Catalogue de prix (US-23, US-24, US-26). Import CSV avec modèle et rapport
 * d'erreurs, chargement d'un catalogue type par métier (sans prix inventé, RG_02), et
 * regroupement réel par métier. Import PDF en « Bientôt » (US-28, V2).
 */
export function Catalogue() {
  const navigate = useNavigate()
  const prestations = usePrestations()
  const entrepriseId = useMoi().data?.entreprise.id
  const [recherche, setRecherche] = useState('')
  const nombre = prestations.data?.length

  // Comptage réel par métier parmi les prestations actives (aucune donnée inventée).
  const parMetier: Array<{ code: Metier; total: number }> = []
  if (prestations.data) {
    const comptes = new Map<Metier, number>()
    for (const p of prestations.data) {
      if (p.metier) comptes.set(p.metier, (comptes.get(p.metier) ?? 0) + 1)
    }
    for (const code of CODES_METIER) {
      const total = comptes.get(code)
      if (total) parMetier.push({ code, total })
    }
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre="Catalogue de prix"
        retour="/accueil"
        sousTitre={nombre === undefined ? '…' : nombreEnTexte(nombre, 'prestation active', 'prestations actives')}
      />
      <main className="flex flex-col gap-5 px-6 py-5">
        <BandeauLectureHorsLigne />
        <form
          role="search"
          onSubmit={(e) => {
            e.preventDefault()
            void navigate(`/catalogue/prestations${recherche.trim() ? `?q=${encodeURIComponent(recherche.trim())}` : ''}`)
          }}
        >
          <ChampRecherche libelle="Rechercher une prestation" placeholder="Rechercher une prestation ou un alias…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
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
          <CarteCatalogueType />
          <Link to="/catalogue/import-pdf" className="flex min-h-16 items-center gap-3 rounded-card border border-border bg-surface px-4 py-3">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
              <Icone nom="document" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-corps font-bold">Importer un PDF de tarifs</span>
              <span className="block text-meta text-secondary">Rudder lit les prix, vous validez</span>
            </span>
            <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
          </Link>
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
          {parMetier.length > 0 && (
            <ul aria-label="Prestations par métier" className="divide-y divide-border overflow-hidden rounded-card border border-border bg-surface">
              {parMetier.map(({ code, total }) => (
                <li key={code}>
                  <Link to={`/catalogue/prestations?metier=${code}`} className="flex min-h-14 items-center gap-3 px-4 py-3">
                    <span className="flex size-10 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
                      <Icone nom="grille" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-corps font-bold">{libelleMetier(code)}</span>
                      <span className="block text-meta text-secondary">{nombreEnTexte(total, 'prestation', 'prestations')}</span>
                    </span>
                    <Icone nom="chevron" className="size-5 text-secondary" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <Link to="/catalogue/prestations/nouvelle" className="flex h-14 items-center justify-center gap-2 rounded-card border-[1.5px] border-dashed border-primary bg-surface text-corps font-bold text-text">
            <Icone nom="plus" className="size-5 text-accent" />
            Nouvelle prestation
          </Link>
        </section>
      </main>
    </div>
  )
}
