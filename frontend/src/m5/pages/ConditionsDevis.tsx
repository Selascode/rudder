import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { type FieldErrors, useForm, type UseFormRegister } from 'react-hook-form'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { type EchecApi, erreursParChamp, messageErreur } from '../../api/erreurs'
import { type Entreprise, useMoi } from '../../m1/requetes'
import { retourDemande } from '../../navigation'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { Pastilles } from '../../ui/Pastilles'
import { ZoneTexte } from '../../ui/ZoneTexte'
import {
  CODES_CONDITION_PROFIL,
  CONDITION_MAX,
  CONDITIONS_PROFIL,
  type ConditionProfil,
  corpsConditions,
  type Devis,
  DUREE_VALIDITE_MAX,
  estModifiable,
  LIBELLES_CONDITION,
  resumeConditions,
  schemaConditions,
  type ValeursConditions,
  valeursConditions,
} from '../devis'
import { useModifierDevis } from '../requetes'
import { EnTeteDevis, GabaritDevis } from './commun'

const recapitulatif = (id: string) => `/devis/${id}/recapitulatif`

/**
 * Carte « Conditions du devis » (E11 ; E10 en lecture seule une fois validé) : ce que le PDF
 * imprimera. Brouillon : une condition vide reprend le profil, marqué « Profil ».
 */
export function CarteConditions({ devis, modifiable }: { devis: Devis; modifiable: boolean }) {
  const profil = useMoi().data?.entreprise
  return (
    <Carte titre="Conditions du devis">
      <dl className="-my-1 flex flex-col divide-y divide-border">
        {resumeConditions(devis, profil).map((l) => (
          <div key={l.libelle} className="flex flex-col gap-0.5 py-2.5">
            <dt className="flex items-center gap-2 text-meta font-semibold text-label">
              {l.libelle}
              {l.source === 'profil' && <Badge ton="neutre">Profil</Badge>}
            </dt>
            <dd className={l.source === 'aucune' ? 'text-libelle text-secondary' : 'text-libelle font-medium whitespace-pre-line text-text'}>{l.valeur}</dd>
          </div>
        ))}
      </dl>
      {modifiable && (
        <Link
          to={`/devis/${devis.id}/conditions`}
          state={{ retour: recapitulatif(devis.id) }}
          className="flex h-12 items-center justify-center gap-2 rounded-cta border-[1.5px] border-border-control text-corps font-bold text-text"
        >
          <Icone nom="crayon" className="size-5 text-text" />
          Modifier les conditions
        </Link>
      )}
    </Carte>
  )
}

/** Champ de l'API (422) → champ du formulaire. */
const CHAMPS_API: Record<string, 'duree' | 'delai' | `${ConditionProfil}.texte`> = {
  duree_validite_jours: 'duree',
  delai_intervention: 'delai',
  conditions_paiement: 'conditions_paiement.texte',
  penalites_retard: 'penalites_retard.texte',
  mention_dechets: 'mention_dechets.texte',
}

const AIDES: Record<ConditionProfil, string | null> = {
  conditions_paiement: null,
  penalites_retard: 'Imprimées seulement pour un client professionnel.',
  mention_dechets: null,
}

type Choix = 'profil' | 'propre'

/** Une condition reprise du profil (E05) ou propre à ce devis. */
function ChoixCondition({ code, profil, valeurs, register, erreurs, choisir }: {
  code: ConditionProfil
  profil: string | null
  valeurs: ValeursConditions[ConditionProfil]
  register: UseFormRegister<ValeursConditions>
  erreurs: FieldErrors<ValeursConditions>
  choisir: (propre: boolean) => void
}) {
  const libelle = LIBELLES_CONDITION[code]
  const aide = AIDES[code]
  return (
    <Carte titre={libelle}>
      {aide && <p className="-mt-2 text-meta text-secondary">{aide}</p>}
      <Pastilles<Choix>
        libelle={libelle}
        colonnes={2}
        options={[
          { valeur: 'profil', libelle: 'Valeur du profil' },
          { valeur: 'propre', libelle: 'Propre à ce devis' },
        ]}
        valeurs={[valeurs.propre ? 'propre' : 'profil']}
        onChange={([c]) => c && choisir(c === 'propre')}
      />
      {valeurs.propre ? (
        <ZoneTexte libelle={`${libelle} de ce devis`} rows={3} maxLength={CONDITION_MAX} erreur={erreurs[code]?.texte?.message} {...register(`${code}.texte`)} />
      ) : profil ? (
        <p className="text-libelle whitespace-pre-line text-text">
          <span className="block text-meta font-semibold text-label">Valeur du profil</span>
          {profil}
        </p>
      ) : (
        <p className="text-libelle text-secondary">Aucune dans le profil : rien ne sera imprimé.</p>
      )}
    </Carte>
  )
}

function Formulaire({ devis, entreprise }: { devis: Devis; entreprise: Entreprise }) {
  const navigate = useNavigate()
  const retour = retourDemande(useLocation().state) ?? recapitulatif(devis.id)
  const modifier = useModifierDevis(devis.id)
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const { register, handleSubmit, setValue, setError, watch, formState } = useForm<ValeursConditions>({
    resolver: zodResolver(schemaConditions),
    defaultValues: valeursConditions(devis, entreprise),
  })
  const v = watch()
  const e = formState.errors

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

  const envoyer = (val: ValeursConditions) => {
    setErreurGlobale(null)
    modifier.mutate(corpsConditions(val), { onSuccess: () => navigate(retour), onError: placer })
  }

  // Le texte propre part de celui du profil (valeursConditions), prêt à être adapté.
  const choisir = (code: ConditionProfil) => (propre: boolean) => setValue(`${code}.propre`, propre, { shouldDirty: true })

  return (
    <>
      <main className="px-6 pt-5 pb-36">
        <form id="conditions-devis" noValidate onSubmit={handleSubmit(envoyer)} aria-busy={modifier.isPending} className="flex flex-col gap-4">
          <p className="text-libelle text-secondary">
            Imprimées sur ce devis seulement. « Valeur du profil » reprend celle du profil de l’entreprise au moment de la validation.
          </p>
          <Carte titre="Validité et intervention">
            <ChampTexte
              libelle="Durée de validité (jours)"
              inputMode="numeric"
              aide={`Entre 1 et ${DUREE_VALIDITE_MAX} jours, à compter de la validation.`}
              erreur={e.duree?.message}
              {...register('duree')}
            />
            <ZoneTexte
              libelle="Délai d’intervention"
              rows={2}
              maxLength={CONDITION_MAX}
              placeholder="Ex. Début des travaux sous 3 semaines"
              erreur={e.delai?.message}
              {...register('delai')}
            />
            <p className="-mt-2 text-meta text-secondary">Laissé vide, rien n’est imprimé.</p>
          </Carte>
          {CODES_CONDITION_PROFIL.map((code) => (
            <ChoixCondition
              key={code}
              code={code}
              profil={entreprise[CONDITIONS_PROFIL[code]]}
              valeurs={v[code]}
              register={register}
              erreurs={e}
              choisir={choisir(code)}
            />
          ))}
          {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
        </form>
      </main>
      <BarreActions>
        <Bouton variante="secondaire" onClick={() => navigate(retour)}>
          Annuler
        </Bouton>
        <Bouton type="submit" form="conditions-devis" className="flex-1" enCours={modifier.isPending}>
          <Icone nom="coche" className="size-5 text-text" />
          Enregistrer
        </Bouton>
      </BarreActions>
    </>
  )
}

function Ecran({ devis }: { devis: Devis }) {
  const moi = useMoi()
  const retour = retourDemande(useLocation().state) ?? recapitulatif(devis.id)
  // RG_05 : un devis validé garde ses conditions ; toute correction passe par une nouvelle version.
  if (!estModifiable(devis)) return <Navigate to={`/devis/${devis.id}`} replace />
  return (
    <>
      <EnTeteDevis devis={devis} retour={retour} statut="Conditions du devis" />
      {moi.isPending && <main className="px-6 pt-5"><Chargement /></main>}
      {moi.isError && <main className="px-6 pt-5"><EchecChargement message={moi.error.message} onReessayer={() => void moi.refetch()} /></main>}
      {moi.data && <Formulaire key={devis.id} devis={devis} entreprise={moi.data.entreprise} />}
    </>
  )
}

/**
 * Conditions du devis (DEC-045, écran sans maquette) : durée de validité, délai
 * d'intervention, conditions de paiement, pénalités de retard et gestion des déchets propres à
 * ce devis. `null` reprend le profil (E05) ; à la validation, tout est figé (RG_05).
 */
export function ConditionsDevis() {
  return <GabaritDevis retour={recapitulatif} contenu={(d) => <Ecran key={d.id} devis={d} />} />
}
