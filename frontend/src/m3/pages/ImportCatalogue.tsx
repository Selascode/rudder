import { type FormEvent, useState } from 'react'
import { Link } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { useMoi } from '../../m1/requetes'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { cx } from '../../ui/classes'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Icone } from '../../ui/Icone'
import { enregistrerRapport, FORMAT_IMPORT, lireRapport, type RapportImport, telechargerRapport } from '../importCsv'
import { telechargerModele, useImporterCsv } from '../requetes'

const ID_FORMULAIRE = 'import-catalogue'
/** Lignes refusées affichées à l'écran ; toutes figurent dans le rapport téléchargé. */
const ERREURS_AFFICHEES = 20

const accord = (n: number, singulier: string, pluriel: string) => `${n} ${n > 1 ? pluriel : singulier}`

const LIEN = 'flex h-12 items-center gap-1.5 text-libelle font-bold'

/** Liens « Modèle » et « Rapport d'erreurs » (E16 et écran d'import). */
export function LiensImport({ rapport }: { rapport: RapportImport | null }) {
  const [erreur, setErreur] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)
  const modele = () => {
    setErreur(null)
    setEnCours(true)
    telechargerModele()
      .catch((e: unknown) => setErreur(e instanceof Error ? e.message : 'Impossible de télécharger le modèle.'))
      .finally(() => setEnCours(false))
  }
  // Pas d'erreur à télécharger : lien inactif (ce n'est pas une fonctionnalité « Bientôt »).
  const absent = rapport === null ? 'aucun import sur cet appareil' : rapport.erreurs.length === 0 ? 'aucune ligne refusée au dernier import' : null
  return (
    <div>
      <div className="flex flex-wrap gap-x-5">
        <button type="button" onClick={modele} aria-busy={enCours} className={cx(LIEN, 'text-accent')}>
          <Icone nom="export" className="size-4 text-accent" />
          Modèle
        </button>
        {rapport && !absent ? (
          <button type="button" onClick={() => telechargerRapport(rapport)} className={cx(LIEN, 'text-accent')}>
            <Icone nom="export" className="size-4 text-accent" />
            Rapport d’erreurs
          </button>
        ) : (
          <span aria-disabled="true" title={absent ?? undefined} className={cx(LIEN, 'text-secondary')}>
            <Icone nom="export" className="size-4 text-secondary" />
            Rapport d’erreurs
            <span className="sr-only"> ({absent})</span>
          </span>
        )}
      </div>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
    </div>
  )
}

function Resultat({ rapport }: { rapport: RapportImport }) {
  const { nb_importees: ajoutees, nb_mises_a_jour: majs, erreurs } = rapport
  const restantes = erreurs.length - ERREURS_AFFICHEES
  return (
    <section aria-label="Résultat de l’import" className="flex flex-col gap-4">
      <Alerte ton={erreurs.length === 0 ? 'succes' : 'alerte'}>
        {accord(ajoutees, 'prestation ajoutée', 'prestations ajoutées')}, {accord(majs, 'mise à jour', 'mises à jour')}
        {erreurs.length > 0 ? `, ${accord(erreurs.length, 'ligne refusée', 'lignes refusées')}.` : '. Aucune ligne refusée.'}
      </Alerte>
      {erreurs.length > 0 && (
        <Carte titre="Lignes refusées">
          <ul aria-label="Lignes refusées" className="flex flex-col gap-2">
            {erreurs.slice(0, ERREURS_AFFICHEES).map((e) => (
              <li key={e.numero_ligne} className="text-libelle">
                <span className="font-bold">Ligne {e.numero_ligne} :</span> {e.motif_rejet}
              </li>
            ))}
          </ul>
          {restantes > 0 && <p className="text-meta text-secondary">… et {accord(restantes, 'autre ligne', 'autres lignes')} : voir le rapport.</p>}
          <Bouton variante="secondaire" pleineLargeur onClick={() => telechargerRapport(rapport)}>
            Télécharger le rapport
          </Bouton>
        </Carte>
      )}
      <Link to="/catalogue/prestations" className="flex h-12 items-center justify-center text-corps font-bold text-accent">
        Voir mes prestations
      </Link>
    </section>
  )
}

/**
 * Import du catalogue depuis un fichier Excel (.xlsx) ou CSV (US-23, doc 04 flux 7, DEC-028) ;
 * écran non maquetté, ouvert depuis E16.
 * Les lignes valides sont importées, les autres listées ; le rapport du dernier import est
 * gardé sur l'appareil (DEC-029) pour le lien « Rapport d'erreurs » de E16.
 */
export function ImportCatalogue() {
  const entrepriseId = useMoi().data?.entreprise.id
  const importer = useImporterCsv()
  const [fichier, setFichier] = useState<File | null>(null)
  const [rapport, setRapport] = useState<RapportImport | null>(null)
  const [cleChamp, setCleChamp] = useState(0) // vide le champ fichier après un import

  const envoyer = (e: FormEvent) => {
    e.preventDefault()
    if (!fichier) return
    setRapport(null)
    importer.mutate(fichier, {
      onSuccess: (resultat) => {
        const nouveau: RapportImport = { ...resultat, fichier: fichier.name, date: new Date().toISOString() }
        setRapport(nouveau)
        if (entrepriseId) enregistrerRapport(entrepriseId, nouveau)
        setFichier(null)
        setCleChamp((c) => c + 1)
        window.scrollTo({ top: 0 }) // le résultat est en haut ; « Importer » est en bas de l'écran
      },
    })
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran titre="Importer des tarifs" retour="/catalogue" sousTitre="Fichier Excel (.xlsx) ou CSV" />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        {importer.isError && <Alerte ton="erreur">{messageErreur(importer.error.erreur, 'L’import a échoué. Réessayez.')}</Alerte>}
        {rapport && <Resultat rapport={rapport} />}

        <Carte titre="Format du fichier">
          <p className="text-libelle">Une ligne par prestation, avec 4 colonnes : désignation, type, unité et prix HT. Partez du modèle.</p>
          <ul className="flex flex-col gap-1 text-libelle text-label">
            <li><span className="font-bold">Types :</span> {FORMAT_IMPORT.types}</li>
            <li><span className="font-bold">Unités :</span> {FORMAT_IMPORT.unites}</li>
            <li><span className="font-bold">Prix HT :</span> « 45,50 » ; vide s’il est encore à renseigner</li>
          </ul>
          <p className="text-meta text-secondary">
            Une prestation déjà présente (même désignation) est mise à jour ; un prix vide ne remplace jamais un prix existant. Excel : seule la première feuille est lue, en-tête en ligne 1. 1 Mo et 2 000 lignes au plus.
          </p>
          <LiensImport rapport={entrepriseId ? lireRapport(entrepriseId) : null} />
        </Carte>

        <form id={ID_FORMULAIRE} noValidate onSubmit={envoyer} aria-busy={importer.isPending}>
          <Carte titre="Votre fichier">
            <input
              key={cleChamp}
              id="fichier-csv"
              type="file"
              accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
              className="peer sr-only"
              onChange={(e) => {
                setFichier(e.target.files?.[0] ?? null)
                importer.reset()
                setRapport(null)
              }}
            />
            <label
              htmlFor="fichier-csv"
              className="flex min-h-14 cursor-pointer items-center gap-3 rounded-field border-[1.5px] border-dashed border-border-control bg-bg px-4 py-2 peer-focus-visible:outline-2 peer-focus-visible:outline-border-focus"
            >
              <Icone nom="tableur" className="size-6 shrink-0 text-accent" />
              <span className="min-w-0 flex-1 text-corps font-bold break-words">{fichier ? fichier.name : 'Choisir un fichier Excel ou CSV'}</span>
            </label>
          </Carte>
        </form>
      </main>
      {/* Retour : flèche de l'en-tête (un seul lien « Retour » par écran). */}
      <BarreActions>
        <Bouton type="submit" form={ID_FORMULAIRE} enCours={importer.isPending} disabled={!fichier} className="flex-1">
          Importer
        </Bouton>
      </BarreActions>
    </div>
  )
}
