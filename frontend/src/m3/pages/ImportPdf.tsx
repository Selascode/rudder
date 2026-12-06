import { type FormEvent, useState } from 'react'
import { Link } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { prixSaisie, prixTexte } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampSelection } from '../../ui/ChampSelection'
import { ChampTexte } from '../../ui/ChampTexte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Icone } from '../../ui/Icone'
import {
  CODES_METIER,
  CODES_TYPE,
  CODES_UNITE,
  METIERS,
  metierOuRien,
  type TypeLigne,
  TYPES_LIGNE,
  type Unite,
  UNITES,
} from '../catalogue'
import type { ResultatImport } from '../importCsv'
import { type ApercuImportPdf, useAnalyserImportPdf, useValiderImportPdf } from '../requetes'

const ID_UPLOAD = 'import-pdf-analyse'
const ID_VALIDATION = 'import-pdf-validation'

const accord = (n: number, singulier: string, pluriel: string) => `${n} ${n > 1 ? pluriel : singulier}`

interface LigneEditable {
  cle: number
  inclure: boolean
  designation: string
  type_ligne: TypeLigne
  unite: Unite
  prix: string
  confiance: 'HAUTE' | 'A_VERIFIER'
  ligne_source: string | null
}

/**
 * Import d'une grille tarifaire PDF en 2 étapes (US-28, RG_01, RG_02, RG_03) :
 * 1. Analyse du PDF sans rien enregistrer (« Rudder lit les prix ») ;
 * 2. Validation et correction explicite par l'artisan (« vous validez »).
 */
export function ImportPdf() {
  const analyser = useAnalyserImportPdf()
  const valider = useValiderImportPdf()

  const [fichier, setFichier] = useState<File | null>(null)
  const [cleChamp, setCleChamp] = useState(0)
  const [apercu, setApercu] = useState<ApercuImportPdf | null>(null)
  const [lignes, setLignes] = useState<LigneEditable[]>([])
  const [metierGlobal, setMetierGlobal] = useState('')
  const [erreurSaisie, setErreurSaisie] = useState<string | null>(null)
  const [resultat, setResultat] = useState<ResultatImport | null>(null)

  const lancerAnalyse = (e: FormEvent) => {
    e.preventDefault()
    if (!fichier) return
    setResultat(null)
    setErreurSaisie(null)
    analyser.mutate(fichier, {
      onSuccess: (donnees) => {
        setApercu(donnees)
        setLignes(
          donnees.lignes.map((lg, index) => ({
            cle: index,
            inclure: true,
            designation: lg.designation,
            type_ligne: lg.type_ligne,
            unite: lg.unite,
            prix: prixSaisie(lg.prix_unitaire_ht),
            confiance: lg.confiance,
            ligne_source: lg.ligne_source ?? null,
          })),
        )
        window.scrollTo({ top: 0 })
      },
    })
  }

  const modifierLigne = (cle: number, patch: Partial<LigneEditable>) => {
    setErreurSaisie(null)
    setLignes((courantes) => courantes.map((lg) => (lg.cle === cle ? { ...lg, ...patch } : lg)))
  }

  const reinitialiser = () => {
    setApercu(null)
    setLignes([])
    setFichier(null)
    setMetierGlobal('')
    setErreurSaisie(null)
    setCleChamp((c) => c + 1)
    analyser.reset()
    valider.reset()
  }

  const selectionnees = lignes.filter((lg) => lg.inclure)

  const confirmerImport = (e: FormEvent) => {
    e.preventDefault()
    if (selectionnees.length === 0) {
      setErreurSaisie('Sélectionnez au moins une prestation à importer.')
      return
    }
    const metier = metierOuRien(metierGlobal) ?? null
    const prestations = []
    for (let i = 0; i < selectionnees.length; i += 1) {
      const lg = selectionnees[i]!
      const designation = lg.designation.trim()
      if (!designation) {
        setErreurSaisie(`La désignation de la ligne ${i + 1} est vide.`)
        return
      }
      const brut = lg.prix.trim()
      const normalise = brut === '' ? null : prixTexte(brut)
      if (brut !== '' && normalise === null) {
        setErreurSaisie(`Prix invalide pour « ${designation} » : utilisez ex. 45 ou 45,50.`)
        return
      }
      prestations.push({
        designation,
        type_ligne: lg.type_ligne,
        unite: lg.unite,
        prix_unitaire_ht: normalise,
        metier,
      })
    }
    setErreurSaisie(null)
    valider.mutate(
      { prestations },
      {
        onSuccess: (res) => {
          setResultat(res)
          setApercu(null)
          setLignes([])
          setFichier(null)
          setCleChamp((c) => c + 1)
          window.scrollTo({ top: 0 })
        },
      },
    )
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <EnTeteEcran
        titre="Importer un PDF de tarifs"
        retour="/catalogue"
        sousTitre="Rudder lit les prix, vous validez"
      />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        {analyser.isError && (
          <Alerte ton="erreur">{messageErreur(analyser.error.erreur, 'Impossible de lire ce PDF.')}</Alerte>
        )}
        {valider.isError && (
          <Alerte ton="erreur">{messageErreur(valider.error.erreur, 'L’import a échoué. Réessayez.')}</Alerte>
        )}
        {erreurSaisie && <Alerte ton="erreur">{erreurSaisie}</Alerte>}

        {resultat && (
          <section aria-label="Résultat de l’import PDF" className="flex flex-col gap-4">
            <Alerte ton={resultat.erreurs.length === 0 ? 'succes' : 'alerte'}>
              {accord(resultat.nb_importees, 'prestation ajoutée', 'prestations ajoutées')},{' '}
              {accord(resultat.nb_mises_a_jour, 'mise à jour', 'mises à jour')}
              {resultat.erreurs.length > 0
                ? `, ${accord(resultat.erreurs.length, 'doublon ignoré', 'doublons ignorés')}.`
                : '.'}
            </Alerte>
            {resultat.erreurs.length > 0 && (
              <Carte titre="Lignes ignorées">
                <ul className="flex flex-col gap-1 text-libelle">
                  {resultat.erreurs.map((err) => (
                    <li key={err.numero_ligne}>
                      <span className="font-bold">Ligne {err.numero_ligne} :</span> {err.motif_rejet}
                    </li>
                  ))}
                </ul>
              </Carte>
            )}
            <Link to="/catalogue/prestations" className="flex h-12 items-center justify-center text-corps font-bold text-accent">
              Voir mes prestations
            </Link>
          </section>
        )}

        {!apercu ? (
          <>
            <Carte titre="Comment ça marche">
              <p className="text-libelle">
                Envoyez votre grille tarifaire ou un ancien devis au format PDF (texte lisible, 5 Mo et 30 pages au plus).
              </p>
              <p className="text-meta text-secondary">
                Rien n’est enregistré sans votre accord : vous vérifiez chaque désignation, unité et prix HT avant d’importer. Aucun prix n’est jamais inventé.
              </p>
            </Carte>

            <form id={ID_UPLOAD} noValidate onSubmit={lancerAnalyse} aria-busy={analyser.isPending}>
              <Carte titre="Votre fichier PDF">
                <input
                  key={cleChamp}
                  id="fichier-pdf"
                  type="file"
                  accept=".pdf,application/pdf"
                  className="peer sr-only"
                  onChange={(e) => {
                    setFichier(e.target.files?.[0] ?? null)
                    analyser.reset()
                    setResultat(null)
                  }}
                />
                <label
                  htmlFor="fichier-pdf"
                  className="flex min-h-14 cursor-pointer items-center gap-3 rounded-field border-[1.5px] border-dashed border-border-control bg-bg px-4 py-2 peer-focus-visible:outline-2 peer-focus-visible:outline-border-focus"
                >
                  <Icone nom="document" className="size-6 shrink-0 text-accent" />
                  <span className="min-w-0 flex-1 text-corps font-bold break-words">
                    {fichier ? fichier.name : 'Choisir un fichier PDF'}
                  </span>
                </label>
              </Carte>
            </form>
          </>
        ) : (
          <form id={ID_VALIDATION} noValidate onSubmit={confirmerImport} aria-busy={valider.isPending} className="flex flex-col gap-4">
            <Alerte ton="alerte">
              {accord(apercu.lignes.length, 'prestation lue', 'prestations lues')} sur{' '}
              {accord(apercu.nb_pages, 'page', 'pages')}. Vérifiez et corrigez si besoin avant d’importer.
            </Alerte>

            {apercu.avertissements.length > 0 && (
              <ul aria-label="Avertissements de lecture" className="flex flex-col gap-1 rounded-card border border-border bg-surface px-4 py-3 text-meta text-secondary">
                {apercu.avertissements.map((avert) => (
                  <li key={avert}>• {avert}</li>
                ))}
              </ul>
            )}

            <Carte titre="Option commune">
              <ChampSelection
                libelle="Métier à associer (facultatif)"
                options={CODES_METIER.map((code) => ({ valeur: code, libelle: METIERS[code] }))}
                value={metierGlobal}
                onChange={(e) => setMetierGlobal(e.target.value)}
              />
            </Carte>

            <ul aria-label="Prestations détectées dans le PDF" className="flex flex-col gap-3">
              {lignes.map((lg) => {
                const aVerifier = lg.confiance === 'A_VERIFIER' || lg.prix.trim() === ''
                return (
                  <li
                    key={lg.cle}
                    className={`flex flex-col gap-3 rounded-card border border-border bg-surface p-4 ${lg.inclure ? '' : 'opacity-60'}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <label className="flex min-h-11 cursor-pointer items-center gap-2 text-libelle font-bold">
                        <input
                          type="checkbox"
                          checked={lg.inclure}
                          aria-label={`Inclure ${lg.designation || 'cette prestation'}`}
                          onChange={(e) => modifierLigne(lg.cle, { inclure: e.target.checked })}
                          className="size-5 accent-primary"
                        />
                        <span>Importer</span>
                      </label>
                      <Badge ton={aVerifier ? 'alerte' : 'succes'}>
                        {aVerifier ? 'À vérifier' : 'Lu'}
                      </Badge>
                    </div>

                    <ChampTexte
                      libelle="Désignation"
                      value={lg.designation}
                      disabled={!lg.inclure}
                      onChange={(e) => modifierLigne(lg.cle, { designation: e.target.value })}
                    />

                    <div className="grid grid-cols-2 gap-3">
                      <ChampSelection
                        libelle="Type"
                        options={CODES_TYPE.map((code) => ({ valeur: code, libelle: TYPES_LIGNE[code] }))}
                        value={lg.type_ligne}
                        disabled={!lg.inclure}
                        onChange={(e) => {
                          if (e.target.value) modifierLigne(lg.cle, { type_ligne: e.target.value as TypeLigne })
                        }}
                      />

                      <ChampSelection
                        libelle="Unité"
                        options={CODES_UNITE.map((code) => ({ valeur: code, libelle: UNITES[code].long }))}
                        value={lg.unite}
                        disabled={!lg.inclure}
                        onChange={(e) => {
                          if (e.target.value) modifierLigne(lg.cle, { unite: e.target.value as Unite })
                        }}
                      />
                    </div>

                    <ChampTexte
                      libelle="Prix unitaire HT (€)"
                      inputMode="decimal"
                      placeholder="À renseigner"
                      value={lg.prix}
                      disabled={!lg.inclure}
                      onChange={(e) => modifierLigne(lg.cle, { prix: e.target.value })}
                    />

                    {lg.ligne_source && (
                      <p className="text-meta text-secondary break-words">
                        Ligne du PDF : {lg.ligne_source}
                      </p>
                    )}
                  </li>
                )
              })}
            </ul>
          </form>
        )}
      </main>

      <BarreActions>
        {!apercu ? (
          <Bouton type="submit" form={ID_UPLOAD} enCours={analyser.isPending} disabled={!fichier} className="flex-1">
            Analyser le PDF
          </Bouton>
        ) : (
          <>
            <Bouton type="button" variante="secondaire" onClick={reinitialiser} disabled={valider.isPending}>
              Autre PDF
            </Bouton>
            <Bouton
              type="submit"
              form={ID_VALIDATION}
              enCours={valider.isPending}
              disabled={selectionnees.length === 0}
              className="flex-1"
            >
              Importer {accord(selectionnees.length, 'prestation', 'prestations')}
            </Bouton>
          </>
        )}
      </BarreActions>
    </div>
  )
}
