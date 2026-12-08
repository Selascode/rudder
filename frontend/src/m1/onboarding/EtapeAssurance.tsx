import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { Pastilles } from '../../ui/Pastilles'
import { type Entreprise, useModifierEntreprise, useScannerAttestation } from '../requetes'
import { BoutonScanDocument } from './BoutonScanDocument'
import { appliquerErreurs } from './erreurs'
import { GabaritOnboarding } from './GabaritOnboarding'
import { dateFr, decennaleExpiree } from './validation'

const texte = (max: number) => z.string().trim().max(max, { error: `${max} caractères maximum.` })
const schema = z
  .object({
    soumis_decennale: z.boolean(),
    decennale_assureur: texte(255),
    decennale_assureur_adresse: texte(500),
    decennale_numero: texte(100),
    decennale_zone: texte(255),
    // Facultative (DEC-018) ; le champ natif type="date" fournit '' ou AAAA-MM-JJ.
    decennale_date_validite: z.string().refine((v) => v === '' || /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(v), { error: 'Date invalide.' }),
    rc_pro_active: z.boolean(),
    rc_pro_assureur: texte(255),
    rc_pro_numero: texte(100),
    multirisque_active: z.boolean(),
    multirisque_assureur: texte(255),
    multirisque_numero: texte(100),
  })
  .superRefine((v, ctx) => {
    if (!v.soumis_decennale) return
    for (const champ of ['decennale_assureur', 'decennale_assureur_adresse', 'decennale_numero', 'decennale_zone'] as const) {
      if (!v[champ]) ctx.addIssue({ code: 'custom', path: [champ], message: 'Champ obligatoire pour la décennale.' })
    }
  })
type Valeurs = z.infer<typeof schema>
const CHAMPS: Array<keyof Valeurs> = ['decennale_assureur', 'decennale_assureur_adresse', 'decennale_numero', 'decennale_zone', 'decennale_date_validite']

type Couverture = 'decennale' | 'rc_pro' | 'multirisque'

function Formulaire({ entreprise, idFormulaire }: { entreprise: Entreprise; idFormulaire: string }) {
  const navigate = useNavigate()
  const modifier = useModifierEntreprise()
  const scanner = useScannerAttestation()
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const [messageScan, setMessageScan] = useState<string | null>(null)
  const [erreurScan, setErreurScan] = useState<string | null>(null)
  const autres = entreprise.autres_assurances ?? []
  const rcPro = autres.find((a) => a.type === 'RC_PRO')
  const multirisque = autres.find((a) => a.type === 'MULTIRISQUE')
  const { register, handleSubmit, setError, setValue, watch, formState } = useForm<Valeurs>({
    resolver: zodResolver(schema),
    defaultValues: {
      soumis_decennale: entreprise.soumis_decennale,
      decennale_assureur: entreprise.decennale_assureur ?? '',
      decennale_assureur_adresse: entreprise.decennale_assureur_adresse ?? '',
      decennale_numero: entreprise.decennale_numero ?? '',
      decennale_zone: entreprise.decennale_zone ?? '',
      decennale_date_validite: entreprise.decennale_date_validite ?? '',
      rc_pro_active: Boolean(rcPro),
      rc_pro_assureur: rcPro?.assureur ?? '',
      rc_pro_numero: rcPro?.numero ?? '',
      multirisque_active: Boolean(multirisque),
      multirisque_assureur: multirisque?.assureur ?? '',
      multirisque_numero: multirisque?.numero ?? '',
    },
  })
  const soumis = watch('soumis_decennale')
  const rcProActive = watch('rc_pro_active')
  const multiActive = watch('multirisque_active')
  const validite = watch('decennale_date_validite')
  const e = formState.errors

  const couverturesChoisies: Couverture[] = [
    ...(soumis ? (['decennale'] as const) : []),
    ...(rcProActive ? (['rc_pro'] as const) : []),
    ...(multiActive ? (['multirisque'] as const) : []),
  ]

  const lancerScan = (fichier: File) => {
    setErreurScan(null)
    setMessageScan(null)
    scanner.mutate(fichier, {
      onSuccess: (res) => {
        setValue('soumis_decennale', true, { shouldDirty: true })
        if (res.decennale_assureur) setValue('decennale_assureur', res.decennale_assureur, { shouldDirty: true })
        if (res.decennale_assureur_adresse) setValue('decennale_assureur_adresse', res.decennale_assureur_adresse, { shouldDirty: true })
        if (res.decennale_numero) setValue('decennale_numero', res.decennale_numero, { shouldDirty: true })
        if (res.decennale_zone) setValue('decennale_zone', res.decennale_zone, { shouldDirty: true })
        if (res.decennale_date_validite) setValue('decennale_date_validite', res.decennale_date_validite, { shouldDirty: true })
        setMessageScan('Informations préremplies depuis votre document : vérifiez chaque champ avant de continuer.')
      },
      onError: (echec) => setErreurScan(messageErreur(echec.erreur, 'Lecture du document impossible.')),
    })
  }

  const envoyer = (v: Valeurs) => {
    setErreurGlobale(null)
    const autresAssurances: Array<{ type: 'RC_PRO' | 'MULTIRISQUE'; assureur: string | null; numero: string | null }> = []
    if (v.rc_pro_active) {
      autresAssurances.push({ type: 'RC_PRO', assureur: v.rc_pro_assureur || null, numero: v.rc_pro_numero || null })
    }
    if (v.multirisque_active) {
      autresAssurances.push({ type: 'MULTIRISQUE', assureur: v.multirisque_assureur || null, numero: v.multirisque_numero || null })
    }
    const base = v.soumis_decennale
      ? {
          soumis_decennale: true,
          decennale_assureur: v.decennale_assureur,
          decennale_assureur_adresse: v.decennale_assureur_adresse,
          decennale_numero: v.decennale_numero,
          decennale_zone: v.decennale_zone,
          decennale_date_validite: v.decennale_date_validite || null,
        }
      : { soumis_decennale: false }
    modifier.mutate(
      autresAssurances.length > 0 || (entreprise.autres_assurances?.length ?? 0) > 0
        ? { ...base, autres_assurances: autresAssurances }
        : base,
      {
        onSuccess: () => navigate('/onboarding/paiement'),
        onError: (echec) => setErreurGlobale(appliquerErreurs<Valeurs>(echec, CHAMPS, setError)),
      },
    )
  }

  return (
    <form id={idFormulaire} noValidate onSubmit={handleSubmit(envoyer)} className="flex flex-col gap-4" aria-busy={modifier.isPending}>
      <BoutonScanDocument
        libelle="Scanner mon attestation"
        sousTitre="Photo ou PDF · remplit les champs pour vous"
        enCours={scanner.isPending}
        onFichier={lancerScan}
        onErreur={setErreurScan}
      />
      {messageScan && <Alerte ton="succes">{messageScan}</Alerte>}
      {erreurScan && <Alerte ton="erreur">{erreurScan}</Alerte>}
      <Carte titre="Type de couverture">
        <Pastilles<Couverture>
          libelle="Type de couverture"
          multiple
          colonnes={3}
          options={[
            { valeur: 'decennale', libelle: 'Décennale' },
            { valeur: 'rc_pro', libelle: 'RC Pro' },
            { valeur: 'multirisque', libelle: 'Multirisque' },
          ]}
          valeurs={couverturesChoisies}
          onChange={(v) => {
            setValue('soumis_decennale', v.includes('decennale'), { shouldDirty: true })
            setValue('rc_pro_active', v.includes('rc_pro'), { shouldDirty: true })
            setValue('multirisque_active', v.includes('multirisque'), { shouldDirty: true })
          }}
        />
      </Carte>
      {soumis ? (
        <Carte titre="Contrat décennale">
          <ChampTexte libelle="Assureur" erreur={e.decennale_assureur?.message} {...register('decennale_assureur')} />
          <ChampTexte libelle="Adresse de l’assureur" erreur={e.decennale_assureur_adresse?.message} {...register('decennale_assureur_adresse')} />
          <ChampTexte libelle="N° de contrat" erreur={e.decennale_numero?.message} {...register('decennale_numero')} />
          {/* Pleine largeur (la maquette la met à côté du n° de contrat) : en demi-colonne à 390 px,
              le sélecteur de date natif tronque la date. */}
          <ChampTexte libelle="Valable jusqu’au (facultatif)" type="date" erreur={e.decennale_date_validite?.message} {...register('decennale_date_validite')} />
          {decennaleExpiree(validite) && (
            <Alerte ton="alerte">
              Attestation expirée depuis le {dateFr(validite)} : demandez la nouvelle à votre assureur. Vous pouvez continuer en attendant.
            </Alerte>
          )}
          <ChampTexte libelle="Zone géographique couverte" placeholder="Ex. France métropolitaine" erreur={e.decennale_zone?.message} {...register('decennale_zone')} />
        </Carte>
      ) : (
        <Alerte ton="info">Activité non soumise à la décennale : aucune mention d’assurance décennale sur vos devis.</Alerte>
      )}
      {rcProActive && (
        <Carte titre="RC Professionnelle">
          <ChampTexte libelle="Assureur RC Pro" placeholder="Ex. AXA Pro" {...register('rc_pro_assureur')} />
          <ChampTexte libelle="N° de contrat RC Pro" {...register('rc_pro_numero')} />
        </Carte>
      )}
      {multiActive && (
        <Carte titre="Multirisque professionnelle">
          <ChampTexte libelle="Assureur multirisque" placeholder="Ex. MAAF Pro" {...register('multirisque_assureur')} />
          <ChampTexte libelle="N° de contrat multirisque" {...register('multirisque_numero')} />
        </Carte>
      )}
      {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
    </form>
  )
}

/** E04 — Assurance professionnelle (US-05 : décennale). */
export function EtapeAssurance() {
  const navigate = useNavigate()
  const id = 'onboarding-assurance'
  return (
    <GabaritOnboarding
      etape={2}
      titre="Votre assurance"
      sousTitre="Mentionnée sur vos documents quand votre activité l’exige."
      actions={
        <>
          <Bouton variante="secondaire" onClick={() => navigate('/onboarding/entreprise')}>Retour</Bouton>
          <Bouton type="submit" form={id} className="flex-1">Continuer</Bouton>
        </>
      }
    >
      {(entreprise) => <Formulaire entreprise={entreprise} idFormulaire={id} />}
    </GabaritOnboarding>
  )
}
