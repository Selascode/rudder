import { zodResolver } from '@hookform/resolvers/zod'
import { type KeyboardEvent, type ReactNode, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useParams } from 'react-router'
import { type EchecApi, messageErreur, placerErreurs } from '../../api/erreurs'
import { prixSaisie } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampSelection } from '../../ui/ChampSelection'
import { ChampTexte } from '../../ui/ChampTexte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { Pastilles } from '../../ui/Pastilles'
import {
  CODES_METIER,
  CODES_TYPE,
  CODES_UNITE,
  corpsPrestation,
  MAX_ALIAS,
  METIERS,
  metierOuRien,
  type Prestation,
  schemaPrestation,
  type TypeLigne,
  TYPES_LIGNE,
  typeOuRien,
  UNITES,
  uniteOuRien,
  type ValeursPrestation,
} from '../catalogue'
import { useCreerPrestation, useModifierPrestation, usePrestation } from '../requetes'

const CHAMPS: Array<keyof ValeursPrestation> = ['designation', 'type_ligne', 'unite', 'metier']
const ID_FORMULAIRE = 'fiche-prestation'
const RETOUR = '/catalogue/prestations'

function Formulaire({ prestation, enregistrer, enCours }: {
  prestation?: Prestation
  enregistrer: (v: ValeursPrestation, echec: (e: EchecApi) => void) => void
  enCours: boolean
}) {
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const [nouvelAlias, setNouvelAlias] = useState('')
  const [erreurAlias, setErreurAlias] = useState<string | null>(null)

  const { register, handleSubmit, setError, setValue, watch, formState } = useForm<ValeursPrestation>({
    resolver: zodResolver(schemaPrestation),
    defaultValues: {
      designation: prestation?.designation ?? '',
      type_ligne: prestation && typeOuRien(prestation.type_ligne),
      unite: prestation && uniteOuRien(prestation.unite),
      prix: prixSaisie(prestation?.prix_unitaire_ht ?? null),
      metier: (prestation && metierOuRien(prestation.metier)) ?? '',
      alias: prestation?.alias ?? [],
    },
  })
  const e = formState.errors
  const type = watch('type_ligne')
  const alias = watch('alias')

  const ajouterAlias = () => {
    const brut = nouvelAlias.trim()
    if (!brut) return
    const candidats = brut.split(',').map((s) => s.trim()).filter(Boolean)
    const suivants = [...alias]
    for (const terme of candidats) {
      if (terme.length > 100) {
        setErreurAlias('100 caractères maximum par alias.')
        return
      }
      if (suivants.some((a) => a.toLowerCase() === terme.toLowerCase())) continue
      if (suivants.length >= MAX_ALIAS) {
        setErreurAlias(`Au plus ${MAX_ALIAS} alias par prestation.`)
        return
      }
      suivants.push(terme)
    }
    setErreurAlias(null)
    setValue('alias', suivants, { shouldDirty: true })
    setNouvelAlias('')
  }

  const retirerAlias = (terme: string) => {
    setErreurAlias(null)
    setValue('alias', alias.filter((a) => a !== terme), { shouldDirty: true })
  }

  const toucheAlias = (ev: KeyboardEvent<HTMLInputElement>) => {
    if (ev.key === 'Enter' || ev.key === ',') {
      ev.preventDefault()
      ajouterAlias()
    }
  }

  const envoyer = (v: ValeursPrestation) => {
    setErreurGlobale(null)
    // 409 : désignation ou alias vocal déjà utilisé par une autre prestation active.
    enregistrer(v, (echec) => {
      const msg = messageErreur(echec.erreur)
      if (echec.statut === 409 && msg.toLowerCase().includes('alias')) {
        setErreurAlias(msg)
        return
      }
      setErreurGlobale(placerErreurs(echec, CHAMPS, setError, 'designation'))
    })
  }

  return (
    <form id={ID_FORMULAIRE} noValidate onSubmit={handleSubmit(envoyer)} aria-busy={enCours} className="flex flex-col gap-4">
      <Carte titre="Prestation">
        <ChampTexte libelle="Désignation" placeholder="Ex. Pose de carrelage" erreur={e.designation?.message} {...register('designation')} />
        <div className="flex flex-col gap-1.5">
          <p className="text-libelle font-semibold text-text">Type de ligne</p>
          <Pastilles<TypeLigne>
            libelle="Type de ligne"
            colonnes={3}
            options={CODES_TYPE.map((code) => ({ valeur: code, libelle: TYPES_LIGNE[code] }))}
            valeurs={type ? [type] : []}
            onChange={([choix]) => choix && setValue('type_ligne', choix, { shouldValidate: formState.isSubmitted })}
          />
          {e.type_ligne && <p className="text-libelle font-semibold text-error">{e.type_ligne.message}</p>}
        </div>
        <ChampSelection
          libelle="Unité"
          options={CODES_UNITE.map((code) => ({ valeur: code, libelle: UNITES[code].long }))}
          erreur={e.unite?.message}
          {...register('unite')}
        />
        <ChampTexte
          libelle="Prix unitaire HT (€, facultatif)"
          inputMode="decimal"
          placeholder="Ex. 45,50"
          erreur={e.prix?.message}
          aide="Laissé vide, le prix sera « à renseigner » sur vos devis : Rudder n’invente jamais de prix."
          {...register('prix')}
        />
        <ChampSelection
          libelle="Métier (facultatif)"
          options={CODES_METIER.map((code) => ({ valeur: code, libelle: METIERS[code] }))}
          erreur={e.metier?.message}
          {...register('metier')}
        />
      </Carte>

      <Carte titre="Alias et synonymes vocaux">
        <p className="text-meta text-secondary">
          Mots employés à l’oral pendant vos dictées (« faïence », « cumulus », « placo »…) pour retrouver automatiquement cette prestation.
        </p>
        <div className="flex items-end gap-2">
          <ChampTexte
            libelle="Ajouter un alias vocal"
            placeholder="Ex. faïence, carreaux"
            value={nouvelAlias}
            onChange={(ev) => setNouvelAlias(ev.target.value)}
            onKeyDown={toucheAlias}
            erreur={erreurAlias ?? e.alias?.message}
            className="min-w-0 flex-1"
          />
          <Bouton variante="secondaire" onClick={ajouterAlias} disabled={!nouvelAlias.trim() || alias.length >= MAX_ALIAS}>
            Ajouter
          </Bouton>
        </div>
        {alias.length > 0 && (
          <ul aria-label="Alias enregistrés" className="flex flex-wrap gap-2">
            {alias.map((terme) => (
              <li key={terme} className="inline-flex items-center gap-1.5 rounded-pill border border-border-control bg-bg py-1.5 pr-2 pl-3 text-libelle font-semibold">
                <span>{terme}</span>
                <button
                  type="button"
                  aria-label={`Retirer l’alias ${terme}`}
                  onClick={() => retirerAlias(terme)}
                  className="flex size-6 items-center justify-center rounded-pill text-secondary hover:bg-border hover:text-text"
                >
                  <Icone nom="croix" className="size-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Carte>

      {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
    </form>
  )
}

/** Activation : « supprimer » une prestation = la désactiver (US-24) ; les devis déjà validés gardent leur copie. */
function CarteStatut({ prestation }: { prestation: Prestation }) {
  const modifier = useModifierPrestation(prestation.id)
  const [erreur, setErreur] = useState<string | null>(null)
  const basculer = () => {
    setErreur(null)
    modifier.mutate({ actif: !prestation.actif }, { onError: (echec) => setErreur(messageErreur(echec.erreur)) })
  }
  return (
    <Carte titre="Statut" action={prestation.actif ? <Badge ton="succes">Active</Badge> : <Badge ton="neutre">Désactivée</Badge>}>
      <p className="text-corps text-secondary">
        {prestation.actif
          ? 'Proposée dans vos devis. La désactiver ne modifie pas les devis déjà validés.'
          : 'Plus proposée dans vos devis. Vous pouvez la réactiver à tout moment.'}
      </p>
      <Bouton variante="secondaire" enCours={modifier.isPending} onClick={basculer}>
        {prestation.actif ? 'Désactiver la prestation' : 'Réactiver la prestation'}
      </Bouton>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
    </Carte>
  )
}

function Gabarit({ titre, enCours, children }: { titre: string; enCours: boolean; children: ReactNode }) {
  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-2xl lg:max-w-4xl">
      <EnTeteEcran titre={titre} retour={RETOUR} />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">{children}</main>
      <BarreActions>
        <Link to={RETOUR} className="flex h-14 items-center justify-center rounded-cta border-[1.5px] border-text bg-surface px-6 text-[17px] font-bold">
          Annuler
        </Link>
        <Bouton type="submit" form={ID_FORMULAIRE} enCours={enCours} className="flex-1">
          Enregistrer
        </Bouton>
      </BarreActions>
    </div>
  )
}

/** Création d'une prestation (formulaire non maquetté sur mobile : champs du MPD, charte E03). */
export function NouvellePrestation() {
  const navigate = useNavigate()
  const creer = useCreerPrestation()
  return (
    <Gabarit titre="Nouvelle prestation" enCours={creer.isPending}>
      <Formulaire enCours={creer.isPending} enregistrer={(v, echec) => creer.mutate(corpsPrestation(v), { onSuccess: () => navigate(RETOUR), onError: echec })} />
    </Gabarit>
  )
}

function Modification({ prestation }: { prestation: Prestation }) {
  const navigate = useNavigate()
  const modifier = useModifierPrestation(prestation.id)
  return (
    <>
      <Formulaire prestation={prestation} enCours={modifier.isPending} enregistrer={(v, echec) => modifier.mutate(corpsPrestation(v), { onSuccess: () => navigate(RETOUR), onError: echec })} />
      <CarteStatut prestation={prestation} />
    </>
  )
}

/** Fiche d'une prestation : modification, métier, alias vocaux, désactivation et réactivation (US-24, US-26, US-27). */
export function FichePrestation() {
  const { id = '' } = useParams()
  const prestation = usePrestation(id)
  return (
    <Gabarit titre="Modifier la prestation" enCours={false}>
      {prestation.isPending && <Chargement libelle="Chargement de la prestation…" />}
      {prestation.isError && <EchecChargement message={prestation.error.message} onReessayer={() => void prestation.refetch()} />}
      {/* key : le formulaire repart des valeurs relues après une réactivation ou un rechargement. */}
      {prestation.data && <Modification key={prestation.data.id} prestation={prestation.data} />}
    </Gabarit>
  )
}
