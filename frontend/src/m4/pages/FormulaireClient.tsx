import { zodResolver } from '@hookform/resolvers/zod'
import { type ChangeEvent, type ReactNode, useId, useState } from 'react'
import { type FieldErrors, type UseFormRegisterReturn, useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { type EchecApi, erreursParChamp, messageErreur } from '../../api/erreurs'
import { retourDemande } from '../../navigation'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { CaseACocher } from '../../ui/CaseACocher'
import { ChampTexte } from '../../ui/ChampTexte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { Pastilles } from '../../ui/Pastilles'
import {
  corpsCoordonnees,
  corpsNouveauClient,
  type FicheClient,
  schemaClient,
  schemaNouveauClient,
  type TypeClient,
  TYPES_CLIENT,
  typeClientOuDefaut,
  type ValeursClient,
  type ValeursNouveauClient,
} from '../clients'
import { prerempliDemande } from '../prerempli'
import { useAjouterPhoto, useClient, useCreerClient, useModifierClient } from '../requetes'

const ID_FORMULAIRE = 'fiche-client'
const PHOTO_TYPES = ['image/png', 'image/jpeg']
const PHOTO_TAILLE_MAX = 5 * 1024 * 1024

/** Champs de l'API → champs du formulaire, pour afficher un 422 sous le bon champ. */
const CHAMP_FORMULAIRE: Record<string, keyof ValeursClient> = {
  nom_ou_raison_sociale: 'nom',
  type_client: 'type_client',
  siret: 'siret',
  email: 'email',
  telephone: 'telephone',
  adresse_facturation: 'adresse',
}

/** Répartit un échec d'API : 422 sous le champ concerné, sinon message global. */
function placer(echec: EchecApi, poser: (champ: keyof ValeursClient, message: string) => void): string | null {
  let place = false
  for (const [champApi, message] of Object.entries(erreursParChamp(echec.erreur))) {
    const champ = CHAMP_FORMULAIRE[champApi]
    if (champ) {
      poser(champ, message)
      place = true
    }
  }
  return place ? null : messageErreur(echec.erreur)
}

/** Coordonnées communes à la création et à la modification (E10 bis 1a). */
function Coordonnees({ type, choisirType, champ, erreurs }: {
  type: TypeClient
  choisirType: (type: TypeClient) => void
  champ: (nom: keyof ValeursClient) => UseFormRegisterReturn
  erreurs: FieldErrors<ValeursClient>
}) {
  const pro = type === 'PRO'
  return (
    <Carte>
      <Pastilles<TypeClient>
        libelle="Type de client"
        colonnes={2}
        options={[
          { valeur: 'PARTICULIER', libelle: TYPES_CLIENT.PARTICULIER },
          { valeur: 'PRO', libelle: TYPES_CLIENT.PRO },
        ]}
        valeurs={[type]}
        onChange={([choix]) => choix && choisirType(choix)}
      />
      {/* D4 : un seul champ de nom (colonne nom_ou_raison_sociale du MPD). */}
      <ChampTexte
        libelle={pro ? 'Raison sociale' : 'Nom et prénom'}
        placeholder={pro ? 'Ex. Bâti-Rhône SARL' : 'DUPONT Jean'}
        autoComplete={pro ? 'organization' : 'name'}
        erreur={erreurs.nom?.message}
        {...champ('nom')}
      />
      {pro && <ChampTexte libelle="SIRET (facultatif)" inputMode="numeric" placeholder="812 345 678 00019" erreur={erreurs.siret?.message} {...champ('siret')} />}
      <ChampTexte libelle="E-mail" type="email" inputMode="email" autoComplete="email" erreur={erreurs.email?.message} {...champ('email')} />
      <ChampTexte libelle="Téléphone" type="tel" inputMode="tel" autoComplete="tel" erreur={erreurs.telephone?.message} {...champ('telephone')} />
      <ChampTexte libelle="Adresse" autoComplete="street-address" placeholder="Ex. 12 rue des Lilas, 69003 Lyon" erreur={erreurs.adresse?.message} {...champ('adresse')} />
    </Carte>
  )
}

function Gabarit({ titre, retour, libelleEnvoi, enCours, children }: { titre: string; retour: string; libelleEnvoi: string; enCours: boolean; children: ReactNode }) {
  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-2xl lg:max-w-4xl">
      <EnTeteEcran titre={titre} retour={retour} />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">{children}</main>
      <BarreActions>
        <Link to={retour} className="flex h-14 items-center justify-center rounded-cta border-[1.5px] border-text bg-surface px-6 text-[17px] font-bold">
          Annuler
        </Link>
        <Bouton type="submit" form={ID_FORMULAIRE} enCours={enCours} className="flex-1">
          {libelleEnvoi}
        </Bouton>
      </BarreActions>
    </div>
  )
}

/**
 * E10 bis 1a — Nouvelle fiche client (US-15, US-34, US-35) : coordonnées, premier chantier
 * facultatif et photos de chantier facultatives, envoyées aussitôt la fiche créée.
 * Depuis une dictée : préremplie avec le client et l'adresse du chantier cités (DEC-049).
 */
export function NouveauClient() {
  const navigate = useNavigate()
  const etat: unknown = useLocation().state
  const idPhotos = useId()
  // Depuis un devis (E10 bis 1b) : retour au choix du client, fiche créée présélectionnée.
  const retour = retourDemande(etat)
  // Depuis une dictée (DEC-049) : nom, type et adresse du chantier cités, modifiables.
  const p = prerempliDemande(etat)
  const creer = useCreerClient()
  const ajouterPhoto = useAjouterPhoto('')
  const [photos, setPhotos] = useState<File[]>([])
  const [erreurPhoto, setErreurPhoto] = useState<string | null>(null)
  const [envoiPhotos, setEnvoiPhotos] = useState(false)
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const formulaire = useForm<ValeursNouveauClient>({
    resolver: zodResolver(schemaNouveauClient),
    defaultValues: {
      type_client: p.type_client ?? 'PARTICULIER',
      nom: p.nom ?? '',
      siret: '',
      email: '',
      telephone: '',
      adresse: '',
      chantier_a_adresse_client: p.chantier_adresse === null,
      chantier_libelle: p.chantier_adresse === null ? '' : (p.chantier_libelle ?? ''),
      chantier_adresse: p.chantier_adresse ?? '',
    },
  })
  const { register, handleSubmit, watch, setValue, setError, formState } = formulaire
  const aAdresseClient = watch('chantier_a_adresse_client')
  const e = formState.errors

  const choisirPhotos = (ev: ChangeEvent<HTMLInputElement>) => {
    const fichiers = Array.from(ev.target.files ?? [])
    ev.target.value = ''
    if (!fichiers.length) return
    const valides: File[] = []
    for (const f of fichiers) {
      if (f.type && !PHOTO_TYPES.includes(f.type)) {
        setErreurPhoto('Format non pris en charge : PNG ou JPG uniquement.')
        return
      }
      if (f.size > PHOTO_TAILLE_MAX) {
        setErreurPhoto('Photo trop lourde : 5 Mo maximum.')
        return
      }
      valides.push(f)
    }
    setErreurPhoto(null)
    setPhotos((prev) => [...prev, ...valides].slice(0, 10))
  }

  const envoyer = (v: ValeursNouveauClient) => {
    setErreurGlobale(null)
    creer.mutate(corpsNouveauClient(v), {
      onSuccess: async (fiche) => {
        if (photos.length > 0) {
          setEnvoiPhotos(true)
          const premierChantierId = fiche.chantiers[0]?.id
          for (const fichier of photos) {
            try {
              await ajouterPhoto.mutateAsync({ fichier, chantierId: premierChantierId, clientIdCible: fiche.id })
            } catch {
              // Photo optionnelle : la fiche est déjà créée, l'artisan pourra réessayer sur E19.
            }
          }
          setEnvoiPhotos(false)
        }
        if (retour) void navigate(retour, { replace: true, state: { clientCree: fiche.id } })
        else void navigate(`/clients/${fiche.id}`, { replace: true })
      },
      onError: (echec) => setErreurGlobale(placer(echec, (champ, message) => setError(champ, { message }))),
    })
  }

  const enCours = creer.isPending || envoiPhotos
  return (
    <Gabarit titre="Nouvelle fiche client" retour="/clients" libelleEnvoi="Créer la fiche" enCours={enCours}>
      <form id={ID_FORMULAIRE} noValidate onSubmit={handleSubmit(envoyer)} aria-busy={enCours} className="flex flex-col gap-4">
        <Coordonnees type={watch('type_client')} choisirType={(t) => setValue('type_client', t)} champ={(nom) => register(nom)} erreurs={e} />
        <CaseACocher {...register('chantier_a_adresse_client')}>Le chantier est à cette adresse</CaseACocher>
        {!aAdresseClient && (
          <Carte titre="Chantier (facultatif)">
            <ChampTexte libelle="Nom du chantier" placeholder="Ex. Salle de bain" erreur={e.chantier_libelle?.message} {...register('chantier_libelle')} />
            <ChampTexte libelle="Adresse du chantier" placeholder="Ex. 3 chemin des Vignes, 69400 Villefranche" erreur={e.chantier_adresse?.message} {...register('chantier_adresse')} />
          </Carte>
        )}
        <Carte titre="Photos du chantier (facultatif)">
          <p className="text-meta text-secondary">PNG ou JPG, 5 Mo maximum par photo.</p>
          <label
            htmlFor={idPhotos}
            className="inline-flex h-12 w-fit cursor-pointer items-center gap-2 rounded-cta border-[1.5px] border-border-control bg-surface px-4 text-libelle font-bold text-text"
          >
            <Icone nom="appareilPhoto" className="size-4 text-accent" />
            <input id={idPhotos} type="file" accept="image/png,image/jpeg" multiple className="sr-only" onChange={choisirPhotos} />
            Ajouter des photos
          </label>
          {erreurPhoto && <Alerte ton="erreur">{erreurPhoto}</Alerte>}
          {photos.length > 0 && (
            <ul aria-label="Photos sélectionnées" className="flex flex-wrap gap-2">
              {photos.map((f, idx) => (
                <li key={`${f.name}-${idx}`} className="inline-flex items-center gap-1.5 rounded-pill border border-border bg-bg py-1 pr-2 pl-3 text-meta font-semibold">
                  <span className="max-w-[180px] truncate">{f.name}</span>
                  <button
                    type="button"
                    aria-label={`Retirer ${f.name}`}
                    onClick={() => setPhotos((prev) => prev.filter((_, i) => i !== idx))}
                    className="flex size-5 items-center justify-center rounded-pill text-secondary hover:text-text"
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
    </Gabarit>
  )
}

function Modification({ fiche }: { fiche: FicheClient }) {
  const navigate = useNavigate()
  const retour = retourDemande(useLocation().state) // ex. récapitulatif d'un devis (adresse manquante)
  const modifier = useModifierClient(fiche.id)
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const formulaire = useForm<ValeursClient>({
    resolver: zodResolver(schemaClient),
    defaultValues: {
      type_client: typeClientOuDefaut(fiche.type_client),
      nom: fiche.nom_ou_raison_sociale,
      siret: fiche.siret ?? '',
      email: fiche.email ?? '',
      telephone: fiche.telephone ?? '',
      adresse: fiche.adresse_facturation ?? '',
    },
  })
  const envoyer = (v: ValeursClient) => {
    setErreurGlobale(null)
    modifier.mutate(corpsCoordonnees(v), {
      onSuccess: () => navigate(retour ?? `/clients/${fiche.id}`),
      onError: (echec) => setErreurGlobale(placer(echec, (champ, message) => formulaire.setError(champ, { message }))),
    })
  }
  return (
    <form id={ID_FORMULAIRE} noValidate onSubmit={formulaire.handleSubmit(envoyer)} aria-busy={modifier.isPending} className="flex flex-col gap-4">
      <Coordonnees
        type={formulaire.watch('type_client')}
        choisirType={(t) => formulaire.setValue('type_client', t)}
        champ={(nom) => formulaire.register(nom)}
        erreurs={formulaire.formState.errors}
      />
      {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
    </form>
  )
}

/** Modification des coordonnées d'un client (D10 : pas de désactivation dans l'interface). */
export function ModifierClient() {
  const { id = '' } = useParams()
  const fiche = useClient(id)
  return (
    <Gabarit titre="Modifier le client" retour={`/clients/${id}`} libelleEnvoi="Enregistrer" enCours={false}>
      {fiche.isPending && <Chargement libelle="Chargement de la fiche…" />}
      {fiche.isError && <EchecChargement message={fiche.error.message} onReessayer={() => void fiche.refetch()} />}
      {fiche.data && <Modification key={fiche.data.id} fiche={fiche.data} />}
    </Gabarit>
  )
}
