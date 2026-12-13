import { zodResolver } from '@hookform/resolvers/zod'
import { type ReactNode, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { type EchecApi, placerErreurs } from '../../api/erreurs'
import { retourDemande } from '../../navigation'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { type Chantier, corpsChantier, schemaChantier, type ValeursChantier } from '../clients'
import { AUCUN_PREREMPLI, type Prerempli, prerempliDemande } from '../prerempli'
import { useAjouterChantier, useClient, useModifierChantier } from '../requetes'

const ID_FORMULAIRE = 'fiche-chantier'
const CHAMPS: Array<keyof ValeursChantier> = ['libelle', 'adresse_chantier', 'notes_acces']

function Formulaire({ chantier, prerempli = AUCUN_PREREMPLI, enregistrer }: {
  chantier?: Chantier
  prerempli?: Prerempli
  enregistrer: (v: ValeursChantier, echec: (e: EchecApi) => void) => void
}) {
  const [erreurGlobale, setErreurGlobale] = useState<string | null>(null)
  const { register, handleSubmit, setError, formState } = useForm<ValeursChantier>({
    resolver: zodResolver(schemaChantier),
    defaultValues: {
      libelle: chantier?.libelle ?? prerempli.chantier_libelle ?? '',
      adresse_chantier: chantier?.adresse_chantier ?? prerempli.chantier_adresse ?? '',
      notes_acces: chantier?.notes_acces ?? '',
    },
  })
  const e = formState.errors
  return (
    <form
      id={ID_FORMULAIRE}
      noValidate
      onSubmit={handleSubmit((v) => {
        setErreurGlobale(null)
        enregistrer(v, (echec) => setErreurGlobale(placerErreurs(echec, CHAMPS, setError)))
      })}
      className="flex flex-col gap-4"
    >
      <Carte titre="Chantier">
        <ChampTexte libelle="Nom du chantier" placeholder="Ex. Salle de bain" erreur={e.libelle?.message} {...register('libelle')} />
        <ChampTexte libelle="Adresse du chantier" autoComplete="street-address" placeholder="Ex. 3 chemin des Vignes, 69400 Villefranche" erreur={e.adresse_chantier?.message} {...register('adresse_chantier')} />
        <ChampTexte libelle="Notes d’accès (facultatif)" placeholder="Ex. Code portail 4521, se garer rue Paul Bert" erreur={e.notes_acces?.message} {...register('notes_acces')} />
      </Carte>
      {erreurGlobale && <Alerte ton="erreur">{erreurGlobale}</Alerte>}
    </form>
  )
}

function Gabarit({ titre, clientId, enCours, children }: { titre: string; clientId: string; enCours: boolean; children: ReactNode }) {
  const retour = `/clients/${clientId}`
  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-2xl lg:max-w-4xl">
      <EnTeteEcran titre={titre} retour={retour} />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">{children}</main>
      <BarreActions>
        <Link to={retour} className="flex h-14 items-center justify-center rounded-cta border-[1.5px] border-text bg-surface px-6 text-[17px] font-bold">
          Annuler
        </Link>
        <Bouton type="submit" form={ID_FORMULAIRE} enCours={enCours} className="flex-1">
          Enregistrer
        </Bouton>
      </BarreActions>
    </div>
  )
}

/** Ajout d'un chantier à un client (US-15 : l'adresse du chantier peut différer de celle du client). */
export function NouveauChantier() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  // Depuis un devis (E10 bis 2) : retour au choix du chantier, chantier créé présélectionné ;
  // adresse citée dans la dictée préremplie (DEC-049).
  const etat: unknown = useLocation().state
  const retour = retourDemande(etat)
  const ajouter = useAjouterChantier(id)
  return (
    <Gabarit titre="Nouveau chantier" clientId={id} enCours={ajouter.isPending}>
      <Formulaire prerempli={prerempliDemande(etat)} enregistrer={(v, echec) => ajouter.mutate(corpsChantier(v), { onSuccess: (c) => (retour ? navigate(retour, { state: { clientCree: id, chantierCree: c.id } }) : navigate(`/clients/${id}`)), onError: echec })} />
    </Gabarit>
  )
}

function Modification({ clientId, chantier }: { clientId: string; chantier: Chantier }) {
  const navigate = useNavigate()
  const modifier = useModifierChantier(clientId, chantier.id)
  return <Formulaire chantier={chantier} enregistrer={(v, echec) => modifier.mutate(corpsChantier(v), { onSuccess: () => navigate(`/clients/${clientId}`), onError: echec })} />
}

/** Modification d'un chantier, lu dans la fiche du client (l'API n'a pas de GET /chantiers/{id}). */
export function ModifierChantier() {
  const { id = '', chantierId = '' } = useParams()
  const fiche = useClient(id)
  const chantier = fiche.data?.chantiers.find((c) => c.id === chantierId)
  return (
    <Gabarit titre="Modifier le chantier" clientId={id} enCours={false}>
      {fiche.isPending && <Chargement libelle="Chargement du chantier…" />}
      {fiche.isError && <EchecChargement message={fiche.error.message} onReessayer={() => void fiche.refetch()} />}
      {fiche.data && !chantier && <Alerte ton="erreur">Chantier introuvable.</Alerte>}
      {chantier && <Modification key={chantier.id} clientId={id} chantier={chantier} />}
    </Gabarit>
  )
}
