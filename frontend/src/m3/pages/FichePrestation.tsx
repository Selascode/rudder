import { zodResolver } from '@hookform/resolvers/zod'
import { type ReactNode, useState } from 'react'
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
import { Pastilles } from '../../ui/Pastilles'
import {
  CODES_TYPE,
  CODES_UNITE,
  corpsPrestation,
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

const CHAMPS: Array<keyof ValeursPrestation> = ['designation', 'type_ligne', 'unite']
const ID_FORMULAIRE = 'fiche-prestation'
const RETOUR = '/catalogue/prestations'

function Formulaire({ prestation, enregistrer, enCours }: {
  prestation?: Prestation
  enregistrer: (v: ValeursPrestation, echec: (e: EchecApi) => void) => void
  enCours: boolean
}) {
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const { register, handleSubmit, setError, setValue, watch, formState } = useForm<ValeursPrestation>({
    resolver: zodResolver(schemaPrestation),
    defaultValues: {
      designation: prestation?.designation ?? '',
      type_ligne: prestation && typeOuRien(prestation.type_ligne),
      unite: prestation && uniteOuRien(prestation.unite),
      prix: prixSaisie(prestation?.prix_unitaire_ht ?? null),
    },
  })
  const e = formState.errors
  const type = watch('type_ligne')

  const envoyer = (v: ValeursPrestation) => {
    setErreurGlobale(null)
    // 409 : une prestation active porte déjà cette désignation (casse et espaces ignorés).
    enregistrer(v, (echec) => setErreurGlobale(placerErreurs(echec, CHAMPS, setError, 'designation')))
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
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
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

/** Fiche d'une prestation : modification, désactivation et réactivation (US-24). */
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
