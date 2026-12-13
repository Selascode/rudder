import { type ChangeEvent, useId, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../../api/client'
import { messageErreur } from '../../api/erreurs'
import type { components } from '../../api/schema'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Icone } from '../../ui/Icone'
import { useCreerPrestation } from '../requetes'

type Proposition = components['schemas']['PropositionPrestationPdfOut']

interface LigneProposee extends Proposition {
  selectionnee: boolean
}

const TAILLE_MAX_PDF = 5 * 1024 * 1024

/**
 * Import d'un PDF de tarifs (E16, US-28) : l'API lit le PDF en mémoire et renvoie des
 * propositions ; l'artisan choisit celles à ajouter à son catalogue (RG_01).
 */
export function ImportPdfCatalogue() {
  const idInput = useId()
  const navigate = useNavigate()
  const creer = useCreerPrestation()
  const [analyseEnCours, setAnalyseEnCours] = useState(false)
  const [importEnCours, setImportEnCours] = useState(false)
  const [lignes, setLignes] = useState<LigneProposee[] | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [resume, setResume] = useState<string | null>(null)

  const analyser = async (e: ChangeEvent<HTMLInputElement>) => {
    const fichier = e.target.files?.[0]
    e.target.value = ''
    if (!fichier) return
    if (fichier.type && fichier.type !== 'application/pdf') {
      return setErreur('Format non pris en charge : fichier PDF uniquement.')
    }
    if (fichier.size > TAILLE_MAX_PDF) {
      return setErreur('PDF trop lourd : 5 Mo maximum.')
    }
    setErreur(null)
    setResume(null)
    setAnalyseEnCours(true)
    try {
      const { data, error } = await api.POST('/catalogue/import-pdf/analyser', {
        body: { fichier: fichier.name },
        bodySerializer: () => {
          const fd = new FormData()
          fd.append('fichier', fichier)
          return fd
        },
      })
      if (!data) {
        setErreur(messageErreur(error, 'Impossible de lire ce PDF.'))
      } else {
        setLignes(data.map((p) => ({ ...p, selectionnee: true })))
      }
    } finally {
      setAnalyseEnCours(false)
    }
  }

  const selectionnees = lignes?.filter((l) => l.selectionnee) ?? []

  const importer = async () => {
    if (selectionnees.length === 0) return
    setImportEnCours(true)
    setErreur(null)
    let ajoutes = 0
    let ignores = 0
    for (const l of selectionnees) {
      try {
        await creer.mutateAsync({
          designation: l.designation,
          type_ligne: l.type_ligne,
          unite: l.unite,
          prix_unitaire_ht: l.prix_unitaire_ht ?? null,
        })
        ajoutes += 1
      } catch {
        ignores += 1
      }
    }
    setImportEnCours(false)
    setResume(
      `${ajoutes} prestation${ajoutes > 1 ? 's' : ''} ajoutée${ajoutes > 1 ? 's' : ''} au catalogue` +
        (ignores > 0 ? ` (${ignores} déjà présente${ignores > 1 ? 's' : ''} ou ignorée${ignores > 1 ? 's' : ''}).` : '.'),
    )
    setLignes(null)
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran titre="Importer un PDF de tarifs" retour="/catalogue" />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <Carte titre="Choisir un document">
          <p className="text-libelle text-secondary">
            Importez une grille tarifaire ou un ancien devis PDF (5 Mo max). Rudder extrait les prestations sans rien enregistrer avant votre validation.
          </p>
          <label
            htmlFor={idInput}
            className={`flex min-h-14 cursor-pointer items-center justify-center gap-2 rounded-cta border-[1.5px] border-dashed border-accent bg-primary-soft px-4 py-3 text-corps font-bold text-text ${analyseEnCours ? 'pointer-events-none opacity-60' : ''}`}
          >
            <Icone nom="document" className="size-5 text-accent" />
            <input id={idInput} type="file" accept="application/pdf" className="sr-only" disabled={analyseEnCours} onChange={(e) => void analyser(e)} />
            {analyseEnCours ? 'Analyse du PDF…' : 'Choisir un PDF'}
          </label>
        </Carte>

        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
        {resume && (
          <Alerte ton="succes">
            {resume}{' '}
            <button type="button" onClick={() => navigate('/catalogue/prestations')} className="underline">
              Voir mon catalogue
            </button>
          </Alerte>
        )}

        {lignes && (
          <Carte titre={`Prestations détectées (${lignes.length})`}>
            {lignes.length === 0 ? (
              <p className="text-corps text-secondary">
                Aucune ligne tarifaire détectée dans ce PDF. Vérifiez qu’il contient du texte sélectionnable ou utilisez l’import Excel / CSV.
              </p>
            ) : (
              <ul className="flex flex-col gap-2">
                {lignes.map((l, idx) => (
                  <li key={`${l.designation}-${idx}`}>
                    <label className="flex cursor-pointer items-start gap-3 rounded-field border border-border bg-bg p-3">
                      <input
                        type="checkbox"
                        checked={l.selectionnee}
                        onChange={(ev) =>
                          setLignes((prev) =>
                            prev ? prev.map((it, i) => (i === idx ? { ...it, selectionnee: ev.target.checked } : it)) : prev,
                          )
                        }
                        className="mt-1 size-5 accent-accent"
                      />
                      <span className="min-w-0 flex-1">
                        <span className="block text-corps font-bold text-text">{l.designation}</span>
                        <span className="block text-meta text-secondary">
                          {l.unite} · {l.prix_unitaire_ht ? `${formaterEuros(l.prix_unitaire_ht)} HT` : 'Prix à renseigner'}
                        </span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
          </Carte>
        )}
      </main>

      {lignes && lignes.length > 0 && (
        <BarreActions>
          <Bouton className="flex-1" disabled={selectionnees.length === 0} enCours={importEnCours} onClick={() => void importer()}>
            Ajouter {selectionnees.length} prestation{selectionnees.length > 1 ? 's' : ''}
          </Bouton>
        </BarreActions>
      )}
    </div>
  )
}
