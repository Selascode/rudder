import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Navigate, useNavigate, useParams } from 'react-router'
import { type EchecApi, erreursParChamp, messageErreur } from '../../api/erreurs'
import { CODES_TYPE, CODES_UNITE, TYPES_LIGNE, typeOuRien, UNITES, uniteCourte, uniteOuRien } from '../../m3/catalogue'
import { type Entreprise, useMoi } from '../../m1/requetes'
import { formaterEuros, prixSaisie } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { CaseACocher } from '../../ui/CaseACocher'
import { ChampSelection } from '../../ui/ChampSelection'
import { ChampTexte } from '../../ui/ChampTexte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { Pastilles } from '../../ui/Pastilles'
import {
  type ChoixRemise,
  corpsLigne,
  type Devis,
  estModifiable,
  libelleTaux,
  type Ligne,
  pasQuantite,
  quantiteAffichee,
  sansZerosInutiles,
  schemaLigne,
  TAUX_TVA,
  type ValeursLigne,
} from '../devis'
import { useEnregistrerLigne, useSupprimerLigne } from '../requetes'
import { Confirmation, EnTeteDevis, GabaritDevis, valeurRemiseSaisie } from './commun'

/** Champ de l'API (422) → champ du formulaire. */
const CHAMPS_API: Record<string, keyof ValeursLigne> = {
  designation: 'designation',
  type_ligne: 'type_ligne',
  unite: 'unite',
  quantite: 'quantite',
  prix_unitaire_ht: 'prix',
  taux_tva: 'taux',
  remise: 'remiseValeur',
}

function valeursInitiales(ligne: Ligne | undefined, entreprise: Entreprise): Partial<ValeursLigne> {
  const franchise = entreprise.regime_tva === 'FRANCHISE_BASE'
  if (!ligne) {
    return {
      designation: '',
      quantite: '1',
      prix: '',
      // Taux du profil, sans choix imposé s'il n'y en a pas ; 0 en franchise (art. 293 B).
      taux: franchise ? '0' : entreprise.taux_tva_defaut ? sansZerosInutiles(entreprise.taux_tva_defaut) : '',
      remise: 'AUCUNE',
      remiseValeur: '',
      enregistrerAuCatalogue: false,
    }
  }
  return {
    designation: ligne.designation,
    type_ligne: typeOuRien(ligne.type_ligne),
    unite: uniteOuRien(ligne.unite),
    quantite: quantiteAffichee(ligne.quantite),
    prix: prixSaisie(ligne.prix_unitaire_ht),
    // Franchise : taux forcé à 0 (art. 293 B), même si la ligne date d'un autre régime.
    taux: franchise ? '0' : sansZerosInutiles(ligne.taux_tva),
    remise: ligne.remise?.type ?? 'AUCUNE',
    remiseValeur: valeurRemiseSaisie(ligne.remise?.valeur),
    enregistrerAuCatalogue: false,
  }
}

/**
 * Ligne présentée par la révision guidée (E10 bis 3 à 5, DEC-051) : « Retour » vers l'étape
 * précédente, `apresValidation` enchaîne sur la carte suivante, `classeCarte` l'anime.
 */
export interface LigneEnRevision {
  precedent: string
  apresValidation: () => void
  classeCarte: string
}

export function FormulaireLigne({ devis, ligne, entreprise, revision }: { devis: Devis; ligne: Ligne | undefined; entreprise: Entreprise; revision?: LigneEnRevision }) {
  const navigate = useNavigate()
  const enregistrer = useEnregistrerLigne(devis.id)
  const supprimer = useSupprimerLigne(devis.id)
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const [confirmer, setConfirmer] = useState(false)
  const franchise = entreprise.regime_tva === 'FRANCHISE_BASE'
  const { register, handleSubmit, setValue, getValues, setError, watch, formState } = useForm<ValeursLigne>({
    resolver: zodResolver(schemaLigne),
    defaultValues: valeursInitiales(ligne, entreprise),
  })
  const v = watch()
  const e = formState.errors
  const retour = `/devis/${devis.id}`
  const position = ligne ? devis.lignes.findIndex((l) => l.id === ligne.id) + 1 : devis.lignes.length + 1
  const total = ligne ? devis.lignes.length : devis.lignes.length + 1
  const taux = (TAUX_TVA as readonly string[]).includes(v.taux) || v.taux === '' ? [...TAUX_TVA] : [...TAUX_TVA, v.taux]

  const placer = (echec: EchecApi) => {
    let place = false
    for (const [champ, message] of Object.entries(erreursParChamp(echec.erreur))) {
      const cible = CHAMPS_API[champ]
      if (cible) {
        setError(cible, { message })
        place = true
      }
    }
    setErreurGlobale(place ? null : messageErreur(echec.erreur))
  }

  const envoyer = (val: ValeursLigne) => {
    setErreurGlobale(null)
    enregistrer.mutate(
      // « Valider la ligne » vaut vérification : le signalement de l'IA est retiré (DEC-051).
      { ligneId: ligne?.id ?? null, corps: ligne?.faible_confiance_ia ? { ...corpsLigne(val), verifiee: true } : corpsLigne(val), auCatalogue: val.enregistrerAuCatalogue },
      {
        onSuccess: ({ avertissement }) => {
          if (!revision) return navigate(retour, { state: avertissement ? { avertissement } : null })
          // Ligne enregistrée mais pas ajoutée au catalogue : l'artisan le lit avant de poursuivre.
          return avertissement ? setErreurGlobale(avertissement) : revision.apresValidation()
        },
        onError: placer,
      },
    )
  }

  const pas = (sens: 1 | -1) => {
    const suivante = pasQuantite(getValues('quantite'), sens)
    if (suivante !== null) setValue('quantite', suivante, { shouldDirty: true, shouldValidate: true })
  }

  const totalLigne = !ligne || formState.isDirty ? 'Calculé à l’enregistrement' : ligne.prix_a_renseigner ? 'Prix à renseigner' : `${formaterEuros(ligne.total_ligne_ht)} HT`

  return (
    <>
      <main className="px-6 pt-5 pb-36">
        <form id="ligne-devis" noValidate onSubmit={handleSubmit(envoyer)} aria-busy={enregistrer.isPending} className={`flex flex-col gap-4 rounded-card border border-border bg-surface p-5 shadow-[0_2px_8px_rgb(23_36_58/0.04)] ${revision?.classeCarte ?? ''}`}>
          <div className="flex flex-wrap gap-2">
            <Badge>{ligne ? `Ligne ${position} sur ${total}` : 'Nouvelle ligne'}</Badge>
            {ligne?.prestation_catalogue_id && <Badge ton="neutre">Catalogue</Badge>}
          </div>
          {ligne?.faible_confiance_ia && (
            <Alerte ton="alerte">L’IA n’est pas sûre de cette ligne : vérifiez la désignation, la quantité et l’unité avant de valider.</Alerte>
          )}
          <ChampTexte libelle="Désignation" placeholder="Ex. Pose de faïence murale" erreur={e.designation?.message} {...register('designation')} />
          <div className="flex flex-col gap-1.5">
            <p className="text-libelle font-semibold">Type de ligne</p>
            <Pastilles<(typeof CODES_TYPE)[number]>
              libelle="Type de ligne"
              colonnes={3}
              options={CODES_TYPE.map((c) => ({ valeur: c, libelle: TYPES_LIGNE[c] }))}
              valeurs={v.type_ligne ? [v.type_ligne] : []}
              onChange={([t]) => t && setValue('type_ligne', t, { shouldDirty: true, shouldValidate: true })}
            />
            {e.type_ligne && <p className="text-libelle font-semibold text-error">{e.type_ligne.message}</p>}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="quantite" className="text-libelle font-semibold">Quantité</label>
              <div className={`flex h-[54px] items-center rounded-field border-[1.5px] bg-surface focus-within:border-2 focus-within:border-border-focus ${ligne?.faible_confiance_ia ? 'border-warning' : 'border-border-control'}`}>
                <button type="button" aria-label="Diminuer la quantité" onClick={() => pas(-1)} className="flex size-12 shrink-0 items-center justify-center">
                  <Icone nom="moins" className="size-5 text-text" />
                </button>
                <input
                  id="quantite"
                  inputMode="decimal"
                  aria-invalid={e.quantite ? true : undefined}
                  className="h-full min-w-0 flex-1 bg-transparent text-center text-base font-bold outline-none"
                  {...register('quantite')}
                />
                <button type="button" aria-label="Augmenter la quantité" onClick={() => pas(1)} className="flex size-12 shrink-0 items-center justify-center">
                  <Icone nom="plus" className="size-5 text-accent" />
                </button>
              </div>
            </div>
            <ChampSelection libelle="Unité" options={CODES_UNITE.map((c) => ({ valeur: c, libelle: UNITES[c].court }))} erreur={e.unite?.message} {...register('unite')} />
          </div>
          {e.quantite && <p className="-mt-2 text-libelle font-semibold text-error">{e.quantite.message}</p>}
          <ChampTexte
            libelle="Prix unitaire HT"
            inputMode="decimal"
            placeholder="À renseigner"
            erreur={e.prix?.message}
            aide={`€ HT / ${v.unite ? uniteCourte(v.unite) : 'unité'}`}
            {...register('prix')}
          />
          {v.prix.trim() === '' && (
            <Alerte ton="alerte">Aucun prix pour cette ligne. Rudder n’invente jamais de prix : saisissez le vôtre.</Alerte>
          )}
          {!ligne?.prestation_catalogue_id && <CaseACocher {...register('enregistrerAuCatalogue')}>Enregistrer ce prix dans mon catalogue</CaseACocher>}
          <div className="flex flex-col gap-1.5">
            <p className="text-libelle font-semibold">TVA</p>
            {franchise ? (
              <p className="text-libelle text-secondary">TVA non applicable, art. 293 B du CGI (franchise en base).</p>
            ) : (
              <Pastilles
                libelle="Taux de TVA"
                colonnes={4}
                options={taux.map((t) => ({ valeur: t, libelle: libelleTaux(t) }))}
                valeurs={[v.taux]}
                onChange={([t]) => t !== undefined && setValue('taux', t, { shouldDirty: true, shouldValidate: true })}
              />
            )}
            {e.taux && <p className="text-libelle font-semibold text-error">{e.taux.message}</p>}
          </div>
          <div className="flex flex-col gap-1.5">
            <p className="text-libelle font-semibold">Remise</p>
            <Pastilles<ChoixRemise>
              libelle="Remise de la ligne"
              colonnes={3}
              options={[
                { valeur: 'AUCUNE', libelle: 'Aucune' },
                { valeur: 'POURCENTAGE', libelle: '%' },
                { valeur: 'MONTANT', libelle: '€ HT' },
              ]}
              valeurs={[v.remise]}
              onChange={([r]) => r && setValue('remise', r, { shouldDirty: true })}
            />
          </div>
          {v.remise !== 'AUCUNE' && (
            <ChampTexte
              libelle={v.remise === 'POURCENTAGE' ? 'Remise (%)' : 'Remise (€ HT)'}
              inputMode="decimal"
              erreur={e.remiseValeur?.message}
              {...register('remiseValeur')}
            />
          )}
          <div className="flex flex-wrap items-baseline justify-between gap-x-3 border-t border-border pt-3">
            <span className="text-libelle text-secondary">Total de la ligne</span>
            <span className={!ligne || formState.isDirty ? 'text-libelle font-semibold text-secondary' : 'text-[17px] font-extrabold'}>{totalLigne}</span>
          </div>
          {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
          {ligne && !confirmer && (
            <button type="button" onClick={() => setConfirmer(true)} className="flex h-12 items-center justify-center gap-2 text-corps font-bold text-error">
              <Icone nom="corbeille" className="size-5 text-error" />
              Supprimer la ligne
            </button>
          )}
          {ligne && confirmer && (
            <Confirmation
              message={`Supprimer la ligne « ${ligne.designation} » ?`}
              libelle="Supprimer"
              enCours={supprimer.isPending}
              onAnnuler={() => setConfirmer(false)}
              onConfirmer={() => supprimer.mutate(ligne.id, { onSuccess: () => (revision ? setConfirmer(false) : navigate(retour)), onError: (x) => setErreurGlobale(messageErreur(x.erreur)) })}
            />
          )}
        </form>
      </main>
      <BarreActions>
        <Bouton variante="secondaire" onClick={() => navigate(revision?.precedent ?? retour)}>
          Retour
        </Bouton>
        <Bouton type="submit" form="ligne-devis" className="flex-1" enCours={enregistrer.isPending}>
          <Icone nom="coche" className="size-5 text-text" />
          Valider la ligne
        </Bouton>
      </BarreActions>
    </>
  )
}

function Ecran({ devis }: { devis: Devis }) {
  const { ligneId } = useParams()
  const moi = useMoi()
  const ligne = ligneId ? devis.lignes.find((l) => l.id === ligneId) : undefined
  if (!estModifiable(devis) || (ligneId && !ligne)) return <Navigate to={`/devis/${devis.id}`} replace />
  return (
    <>
      <EnTeteDevis devis={devis} retour={`/devis/${devis.id}`} statut={ligne ? 'Modifier la ligne' : 'Nouvelle ligne'} />
      {moi.isPending && <main className="px-6 pt-5"><Chargement /></main>}
      {moi.isError && <main className="px-6 pt-5"><EchecChargement message={moi.error.message} onReessayer={() => void moi.refetch()} /></main>}
      {moi.data && <FormulaireLigne key={ligne?.id ?? 'nouvelle'} devis={devis} ligne={ligne} entreprise={moi.data.entreprise} />}
    </>
  )
}

/**
 * E10 bis 3 à 5 — Ligne du devis (US-13, US-17) : quantité, unité, prix (vide = « À
 * renseigner », RG_02), TVA, remise ; « Enregistrer ce prix dans mon catalogue » pour une
 * ligne hors catalogue. Le total de la ligne vient du serveur (RG_03) : il s'affiche une fois
 * enregistré. Sans compteur d'étapes (devis manuel, DEC-033). Ligne signalée par l'IA : alerte
 * et quantité soulignées ; « Valider la ligne » retire le signalement (DEC-051).
 */
export function LigneDevis() {
  return <GabaritDevis retour={(id) => `/devis/${id}`} contenu={(d) => <Ecran devis={d} />} />
}
