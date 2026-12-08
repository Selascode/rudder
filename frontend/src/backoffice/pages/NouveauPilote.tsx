import { zodResolver } from '@hookform/resolvers/zod'
import { type ChangeEvent, useEffect, useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router'
import { z } from 'zod'
import { messageErreur } from '../../api/erreurs'
import { codeApeValide, normaliserCodeApe, sansEspaces, siretValide, tvaIntracomValide } from '../../m1/onboarding/validation'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { ChampSelection } from '../../ui/ChampSelection'
import { ChampTexte } from '../../ui/ChampTexte'
import { cx } from '../../ui/classes'
import { Icone } from '../../ui/Icone'
import { apiBo } from '../api/client'
import { Logo, PanneauSombre } from '../composants/Trame'
import {
  type ImportCatalogue,
  type MetierCatalogueBo,
  type PiloteCreation,
  type ProfilEntreprise,
  type ResultatCatalogueMetierBo,
  useChargerCatalogueMetierPilote,
  useCreerPilote,
  useDeposerLogoPilote,
  useImporterCatalogue,
  useMetiersCatalogueBo,
} from '../requetes'

// Mêmes listes et limites que l'onboarding de l'artisan (E03) et que l'API.
const FORMES = ['EI (dont micro-entreprise)', 'EURL', 'SARL', 'SASU', 'SAS', 'SA', 'SNC', 'Autre']
const LOGO_TYPES = ['image/png', 'image/jpeg']
const LOGO_TAILLE_MAX = 2 * 1024 * 1024
const CATALOGUE_TAILLE_MAX = 1_000_000

const facultatif = (max: number) => z.string().trim().max(max, { error: `${max} caractères maximum.` })
const schema = z.object({
  // Étape 1 : entreprise du pilote (champs de la maquette B02 ; le reste en onboarding E03–E05).
  siret: z.string().refine((v) => !v.trim() || siretValide(v), { error: 'SIRET invalide : 14 chiffres avec une clé de contrôle correcte.' }),
  nom_commercial: facultatif(255).min(1, { error: 'Champ obligatoire.' }),
  forme_juridique: z.string(),
  code_ape: z.string().refine((v) => !v.trim() || codeApeValide(v), { error: '4 chiffres et une lettre (ex. 4322A).' }),
  adresse_siege: facultatif(500),
  numero_tva_intracom: z.string().refine((v) => !v.trim() || tvaIntracomValide(v), { error: 'Ex. FR54912345678.' }),
  telephone_contact: z.string().refine((v) => !v.trim() || /^[+0-9 ().-]{6,30}$/.test(v.trim()), { error: 'Numéro de téléphone invalide.' }),
  // Étape 2 : compte de l'artisan.
  email: z.email({ error: 'Saisissez une adresse email valide.' }),
  prenom: facultatif(100),
  nom: facultatif(100),
})
type Valeurs = z.infer<typeof schema>
type Champ = keyof Valeurs
const ETAPE_1: Champ[] = ['siret', 'nom_commercial', 'forme_juridique', 'code_ape', 'adresse_siege', 'numero_tva_intracom', 'telephone_contact']
const ETAPE_2: Champ[] = ['email', 'prenom', 'nom']
const estChamp = (c: string): c is Champ => ETAPE_1.some((x) => x === c) || ETAPE_2.some((x) => x === c)

/** Corps de POST /admin/pilotes : champs vides omis, identifiants normalisés comme en E03. */
export function corpsCreation(v: Valeurs): PiloteCreation {
  const entreprise: ProfilEntreprise = { nom_commercial: v.nom_commercial.trim() }
  if (v.siret.trim()) entreprise.siret = sansEspaces(v.siret)
  if (v.forme_juridique) entreprise.forme_juridique = v.forme_juridique
  if (v.code_ape.trim()) entreprise.code_ape = normaliserCodeApe(v.code_ape)
  if (v.adresse_siege.trim()) entreprise.adresse_siege = v.adresse_siege.trim()
  if (v.numero_tva_intracom.trim()) entreprise.numero_tva_intracom = sansEspaces(v.numero_tva_intracom).toUpperCase()
  if (v.telephone_contact.trim()) entreprise.telephone_contact = v.telephone_contact.trim()
  return { email: v.email.trim(), prenom: v.prenom.trim() || null, nom: v.nom.trim() || null, entreprise }
}

/** Erreurs 422 par champ, y compris celles du profil imbriqué (`loc = ["body", "entreprise", champ]`). */
export function erreursCreation(erreur: unknown): Partial<Record<Champ, string>> {
  const resultat: Partial<Record<Champ, string>> = {}
  if (typeof erreur !== 'object' || erreur === null || !('detail' in erreur) || !Array.isArray(erreur.detail)) return resultat
  for (const d of erreur.detail) {
    if (typeof d !== 'object' || d === null || !('loc' in d) || !('msg' in d) || !Array.isArray(d.loc) || typeof d.msg !== 'string') continue
    const chemin = d.loc[0] === 'body' ? d.loc.slice(1) : []
    const champ = chemin[0] === 'entreprise' ? chemin[1] : chemin[0]
    if (typeof champ === 'string' && estChamp(champ) && !resultat[champ]) resultat[champ] = d.msg
  }
  return resultat
}

const ETAPES = [
  { titre: 'Entreprise du pilote', sousTitre: 'Identité et informations légales' },
  { titre: 'Compte artisan', sousTitre: 'Email, nom, invitation' },
  { titre: 'Catalogue de départ', sousTitre: 'Fichier de prestations' },
]

function Etapes({ courante }: { courante: number }) {
  return (
    <ol className="flex flex-col gap-2">
      {ETAPES.map((e, i) => {
        const n = i + 1
        const faite = n < courante
        return (
          <li
            key={e.titre}
            aria-current={n === courante ? 'step' : undefined}
            className={cx('flex items-center gap-4 rounded-cta px-3 py-3', n === courante && 'bg-on-ink-surface')}
          >
            <span
              className={cx(
                'flex size-9 shrink-0 items-center justify-center rounded-pill text-corps font-bold',
                n === courante ? 'bg-primary text-text' : faite ? 'bg-success text-on-ink' : 'border-[1.5px] border-on-ink-border text-on-ink',
              )}
            >
              {faite ? <Icone nom="coche" className="size-4 text-on-ink" /> : n}
              {faite && <span className="sr-only">Étape {n} terminée</span>}
            </span>
            <span>
              <span className="block text-[15px] font-bold">{e.titre}</span>
              <span className="block text-meta text-on-ink-muted">{e.sousTitre}</span>
            </span>
          </li>
        )
      })}
    </ol>
  )
}

/** Logo choisi à l'étape 1, déposé juste après la création du compte. */
function CarteLogo({ fichier, onChange }: { fichier: File | null; onChange: (f: File | null) => void }) {
  const idChamp = useId()
  const [erreur, setErreur] = useState<string | null>(null)
  const [apercu, setApercu] = useState<string | null>(null)

  useEffect(() => {
    if (!fichier) return setApercu(null)
    const url = URL.createObjectURL(fichier)
    setApercu(url)
    return () => URL.revokeObjectURL(url)
  }, [fichier])

  const choisir = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    const refus = f.type && !LOGO_TYPES.includes(f.type) ? 'Format non pris en charge : PNG ou JPG uniquement.' : f.size > LOGO_TAILLE_MAX ? 'Logo trop lourd : 2 Mo maximum.' : null
    setErreur(refus)
    if (!refus) onChange(f)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-4 rounded-card border border-border bg-surface p-4">
        <span className="flex size-[72px] shrink-0 items-center justify-center overflow-hidden rounded-[14px] border-[1.5px] border-dashed border-primary bg-primary-soft">
          {apercu ? <img src={apercu} alt="Aperçu du logo" className="size-full object-contain" /> : <Icone nom="image" className="size-6 text-accent" />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[15px] font-bold">Logo de l’entreprise</span>
          <span className="block text-meta text-secondary">{fichier ? fichier.name : 'Affiché en haut de vos devis · PNG ou JPG, 2 Mo max'}</span>
        </span>
        {fichier && (
          <button type="button" onClick={() => onChange(null)} className="h-12 px-3 text-libelle font-semibold text-accent">
            Retirer
          </button>
        )}
        <label
          htmlFor={idChamp}
          className="inline-flex h-12 cursor-pointer items-center rounded-cta border-[1.5px] border-text bg-surface px-4 text-corps font-bold has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-border-focus"
        >
          <input id={idChamp} type="file" accept="image/png,image/jpeg" className="sr-only" onChange={choisir} />
          {fichier ? 'Remplacer' : 'Importer'}
        </label>
      </div>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
    </div>
  )
}

/** Étape 3 : catalogue de départ importé depuis un fichier (US-23) ou un métier type (US-26). */
function Catalogue({ id }: { id: string }) {
  const idChamp = useId()
  const importer = useImporterCatalogue()
  const metiers = useMetiersCatalogueBo()
  const chargerMetier = useChargerCatalogueMetierPilote()
  const [refus, setRefus] = useState<string | null>(null)
  const [rapport, setRapport] = useState<ImportCatalogue | null>(null)
  const [metierChoisi, setMetierChoisi] = useState<string>('')
  const [resultatMetier, setResultatMetier] = useState<ResultatCatalogueMetierBo | null>(null)

  const choisir = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    if (f.size > CATALOGUE_TAILLE_MAX) return setRefus('Fichier trop lourd : 1 Mo maximum.')
    setRefus(null)
    importer.mutate({ id, fichier: f }, { onSuccess: setRapport })
  }

  const lancerMetier = () => {
    const trouve = metiers.data?.find((m) => m.code === metierChoisi)
    if (!trouve) return
    setResultatMetier(null)
    chargerMetier.mutate({ id, metier: trouve.code as MetierCatalogueBo }, { onSuccess: setResultatMetier })
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-4 rounded-card border border-border bg-surface p-4" aria-busy={importer.isPending}>
        <span className="flex size-12 shrink-0 items-center justify-center rounded-[12px] bg-primary-soft">
          <Icone nom="tableur" className="size-6 text-accent" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[15px] font-bold">Importer un fichier de prestations</span>
          <span className="block text-meta text-secondary">Classeur .xlsx ou CSV, 1 Mo max · même modèle que l’import de l’artisan</span>
        </span>
        <label
          htmlFor={idChamp}
          className={cx(
            'inline-flex h-12 cursor-pointer items-center rounded-cta border-[1.5px] border-text bg-surface px-4 text-corps font-bold',
            'has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-border-focus',
            importer.isPending && 'cursor-wait opacity-60',
          )}
        >
          <input id={idChamp} type="file" accept=".xlsx,.csv,text/csv" className="sr-only" disabled={importer.isPending} onChange={choisir} />
          {importer.isPending ? 'Import…' : 'Choisir le fichier'}
        </label>
      </div>
      {refus && <Alerte ton="erreur">{refus}</Alerte>}
      {importer.isError && <Alerte ton="erreur">{messageErreur(importer.error.erreur, 'L’import n’a pas abouti. Réessayez.')}</Alerte>}
      {rapport && (
        <Alerte ton={rapport.erreurs.length ? 'alerte' : 'succes'}>
          <p>
            {rapport.nb_importees} prestation{rapport.nb_importees > 1 ? 's' : ''} importée{rapport.nb_importees > 1 ? 's' : ''}
            {rapport.nb_mises_a_jour > 0 && ` · ${rapport.nb_mises_a_jour} mise${rapport.nb_mises_a_jour > 1 ? 's' : ''} à jour`}
            {rapport.erreurs.length > 0 && ` · ${rapport.erreurs.length} ligne${rapport.erreurs.length > 1 ? 's' : ''} refusée${rapport.erreurs.length > 1 ? 's' : ''}`}
          </p>
          {rapport.erreurs.length > 0 && (
            <ul className="mt-2 list-disc pl-5 font-medium">
              {rapport.erreurs.slice(0, 20).map((e) => (
                <li key={e.numero_ligne}>
                  Ligne {e.numero_ligne} : {e.motif_rejet}
                </li>
              ))}
              {rapport.erreurs.length > 20 && <li>… et {rapport.erreurs.length - 20} autre(s)</li>}
            </ul>
          )}
        </Alerte>
      )}
      <div className="flex flex-col gap-3 rounded-card border border-border bg-surface p-4" aria-busy={chargerMetier.isPending}>
        <div className="flex items-center gap-4">
          <span className="flex size-12 shrink-0 items-center justify-center rounded-[12px] bg-primary-soft">
            <Icone nom="liste" className="size-6 text-accent" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-[15px] font-bold">Catalogue type par métier</span>
            <span className="block text-meta text-secondary">Prestations types et alias vocaux du métier du pilote (prix à renseigner par l’artisan)</span>
          </span>
        </div>
        <div className="flex items-end gap-3">
          <ChampSelection
            libelle="Métier du pilote"
            options={(metiers.data ?? []).map((m) => ({ valeur: m.code, libelle: `${m.libelle} (${m.nb_prestations} prestations)` }))}
            value={metierChoisi}
            onChange={(ev) => setMetierChoisi(ev.target.value)}
            disabled={metiers.isPending || chargerMetier.isPending}
            className="min-w-0 flex-1"
          />
          <Bouton variante="secondaire" enCours={chargerMetier.isPending} disabled={!metierChoisi} onClick={lancerMetier}>
            Charger ce métier
          </Bouton>
        </div>
        {chargerMetier.isError && <Alerte ton="erreur">{messageErreur(chargerMetier.error.erreur, 'Le chargement du catalogue métier n’a pas abouti.')}</Alerte>}
        {resultatMetier && (
          <Alerte ton="succes">
            {resultatMetier.nb_ajoutees} prestation{resultatMetier.nb_ajoutees > 1 ? 's' : ''} ajoutée{resultatMetier.nb_ajoutees > 1 ? 's' : ''} ({resultatMetier.libelle})
            {resultatMetier.nb_deja_presentes > 0 && ` · ${resultatMetier.nb_deja_presentes} déjà présente${resultatMetier.nb_deja_presentes > 1 ? 's' : ''}`} — prix à renseigner par l’artisan.
          </Alerte>
        )}
      </div>
    </div>
  )
}

/**
 * B02 — Nouveau pilote (US-47, doc 04 flux 8) : installation clé en main par l'équipe.
 * Le compte est créé à la fin de l'étape 2 (l'artisan reçoit son lien d'activation), le logo
 * est déposé aussitôt, puis le catalogue de départ est importé (facultatif).
 */
const CLE_BROUILLON_B02 = 'rudder-bo-brouillon-pilote'

function lireBrouillon(): Partial<Valeurs> | null {
  try {
    const brut = localStorage.getItem(CLE_BROUILLON_B02)
    if (!brut) return null
    const parsed: unknown = JSON.parse(brut)
    return typeof parsed === 'object' && parsed !== null ? (parsed as Partial<Valeurs>) : null
  } catch {
    return null
  }
}

export function NouveauPilote() {
  const navigate = useNavigate()
  const creer = useCreerPilote()
  const deposerLogo = useDeposerLogoPilote()
  const [etape, setEtape] = useState(1)
  const [logo, setLogo] = useState<File | null>(null)
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const [sireneEnCours, setSireneEnCours] = useState(false)
  const [messageSirene, setMessageSirene] = useState<string | null>(null)
  const [erreurSirene, setErreurSirene] = useState<string | null>(null)
  const [messageBrouillon, setMessageBrouillon] = useState<string | null>(null)
  const initial = lireBrouillon()
  const { register, handleSubmit, trigger, setError, setValue, getValues, reset, watch, formState } = useForm<Valeurs>({
    resolver: zodResolver(schema),
    defaultValues: {
      siret: initial?.siret ?? '',
      nom_commercial: initial?.nom_commercial ?? '',
      forme_juridique: initial?.forme_juridique ?? '',
      code_ape: initial?.code_ape ?? '',
      adresse_siege: initial?.adresse_siege ?? '',
      numero_tva_intracom: initial?.numero_tva_intracom ?? '',
      telephone_contact: initial?.telephone_contact ?? '',
      email: initial?.email ?? '',
      prenom: initial?.prenom ?? '',
      nom: initial?.nom ?? '',
    },
  })
  const e = formState.errors
  const cree = creer.data

  const remplirDepuisSirene = async () => {
    setErreurSirene(null)
    setMessageSirene(null)
    const siret = sansEspaces(watch('siret'))
    if (!siretValide(siret)) {
      setErreurSirene('Saisissez d’abord un SIRET valide à 14 chiffres.')
      return
    }
    setSireneEnCours(true)
    try {
      const { data, error } = await apiBo.GET('/admin/sirene/{siret}', {
        params: { path: { siret } },
      })
      if (!data) {
        setErreurSirene(messageErreur(error, 'Entreprise introuvable dans le registre officiel.'))
      } else {
        setValue('nom_commercial', data.nom_commercial, { shouldDirty: true })
        if (data.forme_juridique) {
          const forme = data.forme_juridique === 'EI' ? 'EI (dont micro-entreprise)' : data.forme_juridique
          if (FORMES.includes(forme)) setValue('forme_juridique', forme, { shouldDirty: true })
        }
        if (data.code_ape) setValue('code_ape', data.code_ape, { shouldDirty: true })
        if (data.adresse_siege) setValue('adresse_siege', data.adresse_siege, { shouldDirty: true })
        setMessageSirene(
          data.actif
            ? 'Entreprise trouvée dans le registre officiel : champs préremplis.'
            : 'Entreprise trouvée, mais signalée comme cessée dans le registre officiel.',
        )
      }
    } finally {
      setSireneEnCours(false)
    }
  }

  const enregistrerBrouillon = () => {
    try {
      localStorage.setItem(CLE_BROUILLON_B02, JSON.stringify(getValues()))
      setMessageBrouillon('Brouillon enregistré sur ce navigateur.')
    } catch {
      setMessageBrouillon('Impossible d’enregistrer le brouillon localement.')
    }
  }

  const effacerBrouillon = () => {
    try {
      localStorage.removeItem(CLE_BROUILLON_B02)
    } catch {
      // ignore
    }
    reset({ siret: '', nom_commercial: '', forme_juridique: '', code_ape: '', adresse_siege: '', numero_tva_intracom: '', telephone_contact: '', email: '', prenom: '', nom: '' })
    setMessageBrouillon(null)
  }

  const continuer = async () => {
    if (await trigger(ETAPE_1)) setEtape(2)
  }

  const creerCompte = (v: Valeurs) => {
    setErreurGlobale(null)
    creer.mutate(corpsCreation(v), {
      onSuccess: (resultat) => {
        try {
          localStorage.removeItem(CLE_BROUILLON_B02)
        } catch {
          // ignore
        }
        if (logo) deposerLogo.mutate({ id: resultat.pilote.entreprise_id, fichier: logo })
        setEtape(3)
      },
      onError: (echec) => {
        if (echec.statut === 409) {
          const message = messageErreur(echec.erreur)
          const surSiret = message.includes('SIRET')
          setError(surSiret ? 'siret' : 'email', { message })
          if (surSiret) setEtape(1)
          return
        }
        const parChamp = Object.entries(erreursCreation(echec.erreur)).filter((x): x is [Champ, string] => estChamp(x[0]) && typeof x[1] === 'string')
        for (const [champ, message] of parChamp) setError(champ, { message })
        if (parChamp.some(([champ]) => ETAPE_1.includes(champ))) setEtape(1)
        if (!parChamp.length) setErreurGlobale(messageErreur(echec.erreur))
      },
    })
  }

  const titre = ETAPES[etape - 1]?.titre ?? ''
  return (
    <div className="flex min-h-dvh">
      <PanneauSombre className="sticky top-0 h-dvh w-100 gap-10 px-10 py-12">
        <Logo />
        <div>
          <Link to="/pilotes" className="inline-flex min-h-12 items-center gap-2 text-libelle font-semibold text-on-ink-muted hover:text-on-ink">
            <Icone nom="retour" className="size-4" />
            Pilotes
          </Link>
          <h1 className="mt-2 text-[32px] leading-tight font-bold">Nouveau pilote</h1>
          <p className="mt-6 text-[15px] font-medium text-on-ink-muted">
            Installation clé en main par l’équipe. Accès réservé, chaque action est journalisée.
          </p>
        </div>
        <Etapes courante={etape} />
      </PanneauSombre>
      <main className="flex-1 px-12 py-16">
        <div className="mx-auto flex max-w-[720px] flex-col gap-5">
          <div>
            <p className="text-surtitre font-bold tracking-wider text-accent uppercase">Étape {etape} sur 3</p>
            <h2 className="mt-1 text-[30px] leading-tight font-bold">{titre}</h2>
          </div>
          <form
            noValidate
            onSubmit={(ev) => {
              // Entrée à l'étape 1 : passage à l'étape 2, jamais une création incomplète.
              if (etape === 1) {
                ev.preventDefault()
                void continuer()
              } else void handleSubmit(creerCompte)(ev)
            }}
            className="flex flex-col gap-5" aria-busy={creer.isPending}>
            {etape === 1 && (
              <>
                <CarteLogo fichier={logo} onChange={setLogo} />
                <div className="grid grid-cols-2 gap-x-4 gap-y-4 rounded-card border border-border bg-surface p-5">
                  <ChampTexte libelle="SIRET" inputMode="numeric" placeholder="912 345 678 00014" erreur={e.siret?.message} {...register('siret')} />
                  <ChampTexte libelle="Nom commercial" autoComplete="off" erreur={e.nom_commercial?.message} {...register('nom_commercial')} />
                  <ChampSelection libelle="Forme juridique" options={FORMES} erreur={e.forme_juridique?.message} {...register('forme_juridique')} />
                  <ChampTexte libelle="Code APE" placeholder="Ex. 4333Z" autoCapitalize="characters" erreur={e.code_ape?.message} {...register('code_ape')} />
                  <ChampTexte libelle="Adresse du siège" className="col-span-2" placeholder="Ex. 8 quai Saint-Vincent, 69001 Lyon" erreur={e.adresse_siege?.message} {...register('adresse_siege')} />
                  <ChampTexte libelle="N° TVA intracommunautaire" placeholder="FR54912345678" autoCapitalize="characters" erreur={e.numero_tva_intracom?.message} {...register('numero_tva_intracom')} />
                  <ChampTexte libelle="Téléphone" type="tel" erreur={e.telephone_contact?.message} {...register('telephone_contact')} />
                </div>
                <button
                  type="button"
                  disabled={sireneEnCours}
                  onClick={() => void remplirDepuisSirene()}
                  className="flex min-h-14 items-center gap-3 rounded-card border-[1.5px] border-dashed border-accent bg-primary-soft px-4 py-3 text-left text-text focus-visible:outline-2 focus-visible:outline-border-focus disabled:opacity-60"
                >
                  <Icone nom="info" className="size-5 shrink-0 text-accent" />
                  <span className="min-w-0 flex-1">
                    <span className="block text-corps font-bold">
                      {sireneEnCours ? 'Recherche dans le registre officiel…' : 'Remplir et vérifier depuis le SIRET'}
                    </span>
                    <span className="block text-meta text-secondary">
                      Annuaire des Entreprises (INSEE Sirene) : nom, forme juridique, code APE et adresse
                    </span>
                  </span>
                </button>
                {messageSirene && <Alerte ton="succes">{messageSirene}</Alerte>}
                {erreurSirene && <Alerte ton="erreur">{erreurSirene}</Alerte>}
                {messageBrouillon && (
                  <Alerte ton="info">
                    {messageBrouillon}{' '}
                    <button type="button" onClick={effacerBrouillon} className="underline">
                      Effacer
                    </button>
                  </Alerte>
                )}
                <div className="flex justify-end gap-3">
                  <Bouton type="button" variante="secondaire" onClick={enregistrerBrouillon}>
                    Enregistrer le brouillon
                  </Bouton>
                  <Bouton type="submit">Continuer</Bouton>
                </div>
              </>
            )}
            {etape === 2 && (
              <>
                <div className="grid grid-cols-2 gap-x-4 gap-y-4 rounded-card border border-border bg-surface p-5">
                  <ChampTexte libelle="Email de l’artisan" className="col-span-2" type="email" autoComplete="off" erreur={e.email?.message} {...register('email')} />
                  <ChampTexte libelle="Prénom (facultatif)" autoComplete="off" erreur={e.prenom?.message} {...register('prenom')} />
                  <ChampTexte libelle="Nom (facultatif)" autoComplete="off" erreur={e.nom?.message} {...register('nom')} />
                </div>
                <Alerte ton="info">
                  L’artisan reçoit un lien valable 72 h pour choisir son mot de passe, puis accepte les conditions d’utilisation et la politique de
                  confidentialité à sa première connexion. Il complète ensuite son profil (assurance, paiement).
                </Alerte>
                {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
                <div className="flex justify-end gap-3">
                  <Bouton variante="secondaire" onClick={() => setEtape(1)} disabled={creer.isPending}>
                    Retour
                  </Bouton>
                  <Bouton type="submit" enCours={creer.isPending}>
                    Créer le compte et inviter
                  </Bouton>
                </div>
              </>
            )}
          </form>
          {etape === 3 && cree && (
            <>
              <Alerte ton="succes">Compte créé : invitation envoyée à {cree.invitation_envoyee_a}.</Alerte>
              {deposerLogo.isPending && <Alerte ton="info">Envoi du logo…</Alerte>}
              {deposerLogo.isError && (
                <Alerte ton="erreur">Logo non enregistré : {messageErreur(deposerLogo.error.erreur)} L’artisan pourra l’ajouter depuis son profil.</Alerte>
              )}
              <Catalogue id={cree.pilote.entreprise_id} />
              <div className="flex justify-end">
                <Bouton onClick={() => navigate(`/pilotes?pilote=${cree.pilote.entreprise_id}`)}>Terminer</Bouton>
              </div>
            </>
          )}
        </div>
      </main>
    </div>
  )
}
