import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useLocation, useNavigate } from 'react-router'
import { z } from 'zod'
import { messageErreur } from '../../api/erreurs'
import { retourDemande } from '../../navigation'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { Pastilles } from '../../ui/Pastilles'
import { ZoneTexte } from '../../ui/ZoneTexte'
import { type Entreprise, useModifierEntreprise, useScannerRib } from '../requetes'
import { BoutonScanDocument } from './BoutonScanDocument'
import { type ChoixDelai, delaiVersTexte, texteVersDelai } from './delaiPaiement'
import { appliquerErreurs } from './erreurs'
import { GabaritOnboarding } from './GabaritOnboarding'
import { champsRequis } from './progression'
import { decimalTexte, ibanValide, sansEspaces, tvaIntracomValide } from './validation'

const TAUX = ['20', '10', '5.5'] as const
type ChoixTaux = (typeof TAUX)[number] | 'autre'

const schema = z
  .object({
    regime_tva: z.enum(['ASSUJETTI', 'FRANCHISE_BASE']),
    choixTaux: z.enum(['20', '10', '5.5', 'autre']),
    tauxPersonnalise: z.string(),
    numero_tva_intracom: z.string(),
    choixDelai: z.enum(['reception', '30', '60', 'autre']),
    delaiAutre: z.string(),
    acompteChoix: z.enum(['aucun', '20', '30', '40']),
    iban_rib: z.string().refine(ibanValide, { error: 'IBAN invalide : vérifiez sa saisie.' }),
    mediateur: z.string(),
    penalites: z.string(),
    dechets: z.string(),
  })
  .superRefine((v, ctx) => {
    if (v.regime_tva === 'ASSUJETTI') {
      if (v.choixTaux === 'autre') {
        const t = decimalTexte(v.tauxPersonnalise)
        if (t === null || Number(t) > 100) ctx.addIssue({ code: 'custom', path: ['tauxPersonnalise'], message: 'Taux entre 0 et 100, deux décimales au plus.' })
      }
      if (!tvaIntracomValide(v.numero_tva_intracom)) ctx.addIssue({ code: 'custom', path: ['numero_tva_intracom'], message: 'Numéro invalide (ex. FR12345678901).' })
    }
    if (v.choixDelai === 'autre' && v.delaiAutre.trim() === '') {
      ctx.addIssue({ code: 'custom', path: ['delaiAutre'], message: 'Indiquez un nombre de jours ou vos conditions de paiement.' })
    }
  })
type Valeurs = z.infer<typeof schema>

const tauxInitial = (taux: string | null): { choixTaux: ChoixTaux; tauxPersonnalise: string } => {
  if (taux === null) return { choixTaux: '20', tauxPersonnalise: '' }
  const normalise = String(Number(taux)) // « 20.00 » → « 20 » (affichage uniquement)
  return (TAUX as readonly string[]).includes(normalise)
    ? { choixTaux: normalise as ChoixTaux, tauxPersonnalise: '' }
    : { choixTaux: 'autre', tauxPersonnalise: taux.replace('.', ',') }
}

/** Champ facultatif : vide = null (l'API refuse la chaîne vide et efface avec null). */
const texteOuNull = (v: string): string | null => (v.trim() === '' ? null : v.trim())

const ETAPE_DU_CHAMP: Record<string, string> = {
  nom_commercial: 'Identité', forme_juridique: 'Identité', siret: 'Identité', immatriculation_registre: 'Identité',
  adresse_siege: 'Identité', email_contact: 'Identité', telephone_contact: 'Identité',
  decennale_assureur: 'Assurance', decennale_assureur_adresse: 'Assurance', decennale_numero: 'Assurance', decennale_zone: 'Assurance',
}

function Formulaire({ entreprise, idFormulaire }: { entreprise: Entreprise; idFormulaire: string }) {
  const navigate = useNavigate()
  const retour = retourDemande(useLocation().state)
  const modifier = useModifierEntreprise()
  const scannerRib = useScannerRib()
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const [messageScanRib, setMessageScanRib] = useState<string | null>(null)
  const [erreurScanRib, setErreurScanRib] = useState<string | null>(null)
  const delai = texteVersDelai(entreprise.conditions_paiement_defaut)
  const { register, handleSubmit, setValue, setError, watch, formState } = useForm<Valeurs>({
    resolver: zodResolver(schema),
    defaultValues: {
      regime_tva: entreprise.regime_tva === 'FRANCHISE_BASE' ? 'FRANCHISE_BASE' : 'ASSUJETTI',
      ...tauxInitial(entreprise.taux_tva_defaut),
      numero_tva_intracom: entreprise.numero_tva_intracom ?? '',
      choixDelai: delai.choix,
      delaiAutre: delai.autre,
      acompteChoix:
        entreprise.acompte_pourcentage_defaut && ['20', '30', '40'].includes(String(Number(entreprise.acompte_pourcentage_defaut)))
          ? (String(Number(entreprise.acompte_pourcentage_defaut)) as '20' | '30' | '40')
          : 'aucun',
      iban_rib: entreprise.iban_rib ?? '',
      mediateur: entreprise.mediateur_consommation ?? '',
      penalites: entreprise.penalites_retard_defaut ?? '',
      dechets: entreprise.mention_dechets_defaut ?? '',
    },
  })
  const v = watch()
  const e = formState.errors

  const envoyer = (val: Valeurs) => {
    setErreurGlobale(null)
    const assujetti = val.regime_tva === 'ASSUJETTI'
    modifier.mutate(
      {
        regime_tva: val.regime_tva,
        // Franchise en base : ni taux ni n° de TVA (contrainte ck_entreprise_franchise).
        taux_tva_defaut: assujetti ? (val.choixTaux === 'autre' ? decimalTexte(val.tauxPersonnalise) : val.choixTaux) : null,
        numero_tva_intracom: assujetti ? sansEspaces(val.numero_tva_intracom).toUpperCase() : null,
        conditions_paiement_defaut: delaiVersTexte({ choix: val.choixDelai, autre: val.delaiAutre }),
        ...(val.acompteChoix !== 'aucun' || entreprise.acompte_pourcentage_defaut != null
          ? { acompte_pourcentage_defaut: val.acompteChoix === 'aucun' ? null : val.acompteChoix }
          : {}),
        iban_rib: sansEspaces(val.iban_rib).toUpperCase(),
        mediateur_consommation: texteOuNull(val.mediateur),
        penalites_retard_defaut: texteOuNull(val.penalites),
        mention_dechets_defaut: texteOuNull(val.dechets),
      },
      {
        onSuccess: (resultat) => {
          if (resultat.profil_complet) return retour ? navigate(retour) : navigate('/accueil', { state: { profilComplet: true } })
          const etapes = [...new Set(Object.entries(champsRequis(resultat)).filter(([, ok]) => !ok).map(([c]) => ETAPE_DU_CHAMP[c] ?? 'Paiement'))]
          setErreurGlobale(`Profil encore incomplet : vérifiez l’étape ${etapes.join(' et ')}.`)
        },
        onError: (echec) => setErreurGlobale(appliquerErreurs<Valeurs>(echec, ['numero_tva_intracom', 'iban_rib'], setError)),
      },
    )
  }

  return (
    <form id={idFormulaire} noValidate onSubmit={handleSubmit(envoyer)} className="flex flex-col gap-4" aria-busy={modifier.isPending}>
      <Carte titre="Régime de TVA">
        <Pastilles<Valeurs['regime_tva']>
          libelle="Régime de TVA"
          colonnes={2}
          options={[{ valeur: 'ASSUJETTI', libelle: 'Assujetti' }, { valeur: 'FRANCHISE_BASE', libelle: 'Franchise' }]}
          valeurs={[v.regime_tva]}
          onChange={([r]) => r && setValue('regime_tva', r)}
        />
        {v.regime_tva === 'ASSUJETTI' ? (
          <>
            <p className="text-libelle font-semibold">Taux par défaut</p>
            <Pastilles<ChoixTaux>
              libelle="Taux de TVA par défaut"
              options={[
                { valeur: '20', libelle: '20 %' },
                { valeur: '10', libelle: '10 %' },
                { valeur: '5.5', libelle: '5,5 %' },
                { valeur: 'autre', libelle: 'Autre', ouverte: true },
              ]}
              valeurs={[v.choixTaux]}
              onChange={([t]) => t && setValue('choixTaux', t)}
            />
            {v.choixTaux === 'autre' && (
              <ChampTexte libelle="Taux personnalisé (%)" inputMode="decimal" placeholder="2,1" erreur={e.tauxPersonnalise?.message} {...register('tauxPersonnalise')} />
            )}
            <ChampTexte libelle="N° de TVA intracommunautaire" placeholder="FR12345678901" autoCapitalize="characters" erreur={e.numero_tva_intracom?.message} {...register('numero_tva_intracom')} />
          </>
        ) : (
          <Alerte ton="info">Franchise en base : vos devis indiqueront « TVA non applicable, art. 293 B du CGI ».</Alerte>
        )}
      </Carte>
      <Carte titre="Délai de paiement">
        <Pastilles<ChoixDelai>
          libelle="Délai de paiement"
          options={[
            { valeur: 'reception', libelle: 'À réception' },
            { valeur: '30', libelle: '30 jours' },
            { valeur: '60', libelle: '60 jours' },
            { valeur: 'autre', libelle: 'Autre', ouverte: true },
          ]}
          valeurs={[v.choixDelai]}
          onChange={([d]) => d && setValue('choixDelai', d)}
        />
        {v.choixDelai === 'autre' && (
          <>
            <ZoneTexte
              libelle="Autre délai ou conditions de paiement"
              rows={2}
              placeholder="Ex. 45, ou 30 % à la commande, solde à réception"
              erreur={e.delaiAutre?.message}
              {...register('delaiAutre')}
            />
            <p className="-mt-2 text-meta text-label">
              Un nombre seul devient « Paiement à N jours » ; un texte est imprimé tel quel. Entre professionnels, la loi plafonne à 60 jours ou 45 jours fin de mois.
            </p>
          </>
        )}
        <div className="flex flex-col gap-2 pt-1">
          <p className="text-libelle font-semibold">Demander un acompte par défaut</p>
          <Pastilles<Valeurs['acompteChoix']>
            libelle="Acompte par défaut"
            colonnes={4}
            options={[
              { valeur: 'aucun', libelle: 'Aucun' },
              { valeur: '20', libelle: '20 %' },
              { valeur: '30', libelle: '30 %' },
              { valeur: '40', libelle: '40 %' },
            ]}
            valeurs={[v.acompteChoix]}
            onChange={([a]) => a && setValue('acompteChoix', a)}
          />
        </div>
      </Carte>
      <Carte
        titre="Coordonnées bancaires"
        action={
          <BoutonScanDocument
            libelle="Scanner un RIB"
            forme="texte"
            enCours={scannerRib.isPending}
            onErreur={setErreurScanRib}
            onFichier={(fichier) => {
              setErreurScanRib(null)
              setMessageScanRib(null)
              scannerRib.mutate(fichier, {
                onSuccess: (res) => {
                  if (res.iban_rib) {
                    setValue('iban_rib', res.iban_rib, { shouldDirty: true, shouldValidate: true })
                    setMessageScanRib(
                      res.iban_valide
                        ? 'IBAN extrait et vérifié : contrôlez-le avant de terminer.'
                        : 'IBAN extrait mais incomplet ou invalide : vérifiez sa saisie.',
                    )
                  } else {
                    setErreurScanRib('Aucun IBAN détecté sur ce document.')
                  }
                },
                onError: (echec) => setErreurScanRib(messageErreur(echec.erreur, 'Lecture du RIB impossible.')),
              })
            }}
          />
        }
      >
        {messageScanRib && <Alerte ton="succes">{messageScanRib}</Alerte>}
        {erreurScanRib && <Alerte ton="erreur">{erreurScanRib}</Alerte>}
        <ChampTexte
          libelle="IBAN"
          autoCapitalize="characters"
          placeholder="FR76 3000 4000 0000 0000 0000 189"
          erreur={e.iban_rib?.message}
          aide={ibanValide(v.iban_rib) ? <Badge ton="succes">Valide</Badge> : undefined}
          {...register('iban_rib')}
        />
      </Carte>
      {/* Pas de maquette (DEC-033) : sans ces mentions, un devis ne peut pas être validé. */}
      <Carte titre="Mentions légales des devis">
        <ChampTexte
          libelle="Médiateur de la consommation"
          placeholder="Nom et site web du médiateur"
          aide="Obligatoire pour valider un devis destiné à un particulier."
          erreur={e.mediateur?.message}
          {...register('mediateur')}
        />
        <ChampTexte
          libelle="Pénalités de retard"
          placeholder="Ex. 3 fois le taux d’intérêt légal"
          aide="Obligatoire entre professionnels, avec l’indemnité forfaitaire de 40 € pour frais de recouvrement."
          erreur={e.penalites?.message}
          {...register('penalites')}
        />
        <ChampTexte
          libelle="Gestion des déchets (facultatif)"
          placeholder="Ex. évacuation en déchetterie agréée"
          erreur={e.dechets?.message}
          {...register('dechets')}
        />
      </Carte>
      {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
    </form>
  )
}

/** E05 — Paiement et facturation (US-05 conditions de paiement, US-06 régime de TVA). */
export function EtapePaiement() {
  const navigate = useNavigate()
  const id = 'onboarding-paiement'
  return (
    <GabaritOnboarding
      etape={3}
      titre="Paiement & TVA"
      sousTitre="Vos réglages par défaut, modifiables sur chaque document."
      actions={
        <>
          <Bouton variante="secondaire" onClick={() => navigate('/onboarding/assurance')}>Retour</Bouton>
          <Bouton type="submit" form={id} className="flex-1">Terminer</Bouton>
        </>
      }
    >
      {(entreprise) => <Formulaire entreprise={entreprise} idFormulaire={id} />}
    </GabaritOnboarding>
  )
}
