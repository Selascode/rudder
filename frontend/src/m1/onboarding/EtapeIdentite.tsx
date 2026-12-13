import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'
import { api } from '../../api/client'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampSelection } from '../../ui/ChampSelection'
import { ChampTexte } from '../../ui/ChampTexte'
import { Icone } from '../../ui/Icone'
import { type Entreprise, useModifierEntreprise } from '../requetes'
import { CarteLogo } from './CarteLogo'
import { appliquerErreurs } from './erreurs'
import { GabaritOnboarding } from './GabaritOnboarding'
import { codeApeValide, decimalTexte, normaliserCodeApe, sansEspaces, siretValide } from './validation'

const FORMES = ['EI (dont micro-entreprise)', 'EURL', 'SARL', 'SASU', 'SAS', 'SA', 'SNC', 'Autre']
const requis = (max: number) => z.string().trim().min(1, { error: 'Champ obligatoire.' }).max(max, { error: `${max} caractères maximum.` })

const schema = z.object({
  nom_commercial: requis(255),
  forme_juridique: requis(50),
  code_ape: z.string().refine((v) => !v.trim() || codeApeValide(v), { error: '4 chiffres et une lettre (ex. 4322A).' }),
  capital_social: z.string().refine((v) => !v.trim() || decimalTexte(v) !== null, { error: 'Montant invalide (ex. 1000 ou 1000,50).' }),
  siret: z.string().refine(siretValide, { error: 'SIRET invalide : 14 chiffres avec une clé de contrôle correcte.' }),
  immatriculation_registre: requis(120),
  adresse_siege: requis(500),
  email_contact: z.email({ error: 'Saisissez une adresse email valide.' }),
  telephone_contact: z.string().trim().regex(/^[+0-9 ().-]{6,30}$/, { error: 'Numéro de téléphone invalide.' }),
})
type Valeurs = z.infer<typeof schema>
const CHAMPS = Object.keys(schema.shape) as Array<keyof Valeurs>

function Formulaire({ entreprise, idFormulaire }: { entreprise: Entreprise; idFormulaire: string }) {
  const navigate = useNavigate()
  const modifier = useModifierEntreprise()
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const [sireneEnCours, setSireneEnCours] = useState(false)
  const [messageSirene, setMessageSirene] = useState<string | null>(null)
  const [erreurSirene, setErreurSirene] = useState<string | null>(null)
  const { register, handleSubmit, setError, setValue, watch, formState } = useForm<Valeurs>({
    resolver: zodResolver(schema),
    defaultValues: {
      nom_commercial: entreprise.nom_commercial ?? '',
      forme_juridique: entreprise.forme_juridique ?? '',
      code_ape: entreprise.code_ape ?? '',
      capital_social: entreprise.capital_social ?? '',
      siret: entreprise.siret ?? '',
      immatriculation_registre: entreprise.immatriculation_registre ?? '',
      adresse_siege: entreprise.adresse_siege ?? '',
      email_contact: entreprise.email_contact ?? '',
      telephone_contact: entreprise.telephone_contact ?? '',
    },
  })
  const e = formState.errors
  const formeCourante = watch('forme_juridique')
  const optionsFormes =
    entreprise.forme_juridique && !FORMES.includes(entreprise.forme_juridique)
      ? [entreprise.forme_juridique, ...FORMES]
      : FORMES
  const societe = !['', 'EI', 'EI (dont micro-entreprise)'].includes(formeCourante)
  const siretSaisi = sansEspaces(watch('siret'))

  const remplirDepuisSirene = async () => {
    setErreurSirene(null)
    setMessageSirene(null)
    if (!siretValide(siretSaisi)) {
      setErreurSirene('Saisissez d’abord un SIRET valide à 14 chiffres.')
      return
    }
    setSireneEnCours(true)
    try {
      const { data, error } = await api.GET('/entreprise/sirene/{siret}', {
        params: { path: { siret: siretSaisi } },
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
            ? 'Entreprise trouvée dans le registre officiel : vérifiez les champs préremplis.'
            : 'Entreprise trouvée, mais signalée comme cessée dans le registre officiel.',
        )
      }
    } finally {
      setSireneEnCours(false)
    }
  }

  const envoyer = (v: Valeurs) => {
    setErreurGlobale(null)
    modifier.mutate(
      {
        ...v,
        siret: sansEspaces(v.siret),
        capital_social: societe ? decimalTexte(v.capital_social) : null,
        code_ape: v.code_ape.trim() ? normaliserCodeApe(v.code_ape) : null,
      },
      {
        onSuccess: () => navigate('/onboarding/assurance'),
        onError: (echec) => setErreurGlobale(appliquerErreurs<Valeurs>(echec, CHAMPS, setError)),
      },
    )
  }

  return (
    <form id={idFormulaire} noValidate onSubmit={handleSubmit(envoyer)} className="flex flex-col gap-4" aria-busy={modifier.isPending}>
      <CarteLogo cle={entreprise.logo_url} />
      <Carte titre="Identité">
        <ChampTexte libelle="Nom commercial" autoComplete="organization" erreur={e.nom_commercial?.message} {...register('nom_commercial')} />
        <ChampSelection libelle="Forme juridique" options={optionsFormes} erreur={e.forme_juridique?.message} {...register('forme_juridique')} />
        {/* Sous la forme juridique (la maquette les met côte à côte) : en demi-colonne à 390 px,
            « EI (dont micro-entreprise) » est tronqué. */}
        <ChampTexte libelle="Code APE (facultatif)" placeholder="Ex. 4321A" autoCapitalize="characters" erreur={e.code_ape?.message} {...register('code_ape')} />
        {societe && <ChampTexte libelle="Capital social (€, facultatif)" inputMode="decimal" erreur={e.capital_social?.message} {...register('capital_social')} />}
        <ChampTexte libelle="SIRET" inputMode="numeric" placeholder="812 345 678 00019" erreur={e.siret?.message} {...register('siret')} />
        <ChampTexte libelle="Immatriculation (RCS ou RM)" placeholder="RCS Lyon 812 345 678" erreur={e.immatriculation_registre?.message} {...register('immatriculation_registre')} />
        <ChampTexte libelle="Adresse du siège" autoComplete="street-address" placeholder="Ex. 12 rue des Lilas, 69003 Lyon" erreur={e.adresse_siege?.message} {...register('adresse_siege')} />
      </Carte>
      <button
        type="button"
        disabled={sireneEnCours}
        onClick={() => void remplirDepuisSirene()}
        className="flex min-h-16 items-center gap-3 rounded-card border-[1.5px] border-dashed border-accent bg-primary-soft px-4 py-3 text-left text-text focus-visible:outline-2 focus-visible:outline-border-focus disabled:opacity-60"
      >
        <span className="flex size-10 shrink-0 items-center justify-center rounded-[10px] bg-surface">
          <Icone nom="documentValide" className="size-5 text-accent" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-corps font-bold">
            {sireneEnCours ? 'Recherche dans le registre officiel…' : 'Remplir depuis le registre officiel'}
          </span>
          <span className="block text-meta text-secondary">Saisir le SIRET pour compléter le reste (Annuaire des Entreprises)</span>
        </span>
      </button>
      {messageSirene && <Alerte ton="succes">{messageSirene}</Alerte>}
      {erreurSirene && <Alerte ton="erreur">{erreurSirene}</Alerte>}
      <Carte titre="Contact sur vos documents">
        <ChampTexte libelle="Email de contact" type="email" inputMode="email" autoComplete="email" erreur={e.email_contact?.message} {...register('email_contact')} />
        <ChampTexte libelle="Téléphone" type="tel" inputMode="tel" autoComplete="tel" erreur={e.telephone_contact?.message} {...register('telephone_contact')} />
      </Carte>
      {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
    </form>
  )
}

/** E03 — Entreprise et informations légales (US-04). */
export function EtapeIdentite() {
  const navigate = useNavigate()
  const id = 'onboarding-identite'
  return (
    <GabaritOnboarding
      etape={1}
      titre="Votre entreprise"
      sousTitre="Ces informations apparaîtront sur tous vos documents."
      actions={
        <>
          <Bouton variante="secondaire" onClick={() => navigate('/accueil')}>Plus tard</Bouton>
          <Bouton type="submit" form={id} className="flex-1">Continuer</Bouton>
        </>
      }
    >
      {(entreprise) => <Formulaire entreprise={entreprise} idFormulaire={id} />}
    </GabaritOnboarding>
  )
}
