import { type ReactNode, useId, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { useSession } from '../auth/contexte'
import { lireSessionConnue } from '../auth/sessionConnue'
import { pourcentageProfil } from '../m1/onboarding/progression'
import { dateFr } from '../m1/onboarding/validation'
import { useApercuLogo, useMoi } from '../m1/requetes'
import { useCaptures } from '../m2/file'
import { useNombreClients } from '../m4/requetes'
import { useCompteursDevis } from '../m5/requetes'
import { useCompteurPlanningJour } from '../planning/requetes'
import { formaterEuros } from '../montants'
import { Alerte } from '../ui/Alerte'
import { Badge } from '../ui/Badge'
import { Bouton } from '../ui/Bouton'
import { FenetreFlottante } from '../ui/FenetreFlottante'
import { Icone, type NomIcone } from '../ui/Icone'

/**
 * Accueil et tableau de bord (E07, Figma 23-2, DEC-053). Données réelles seulement : nom de
 * l'entreprise, abonnement, nombre de clients, devis à valider, prix à renseigner (comptés par
 * l'API, sans plafond). Les chiffres du mois, les dossiers en cours, le planning et « Mon
 * compte » n'ont pas de story : grisés « Bientôt » (DEC-026), jamais remplis.
 */
export function Accueil() {
  const { statut } = useSession()
  const horsLigne = statut === 'hors-ligne'
  const moi = useMoi()
  const compteurs = useCompteursDevis(!horsLigne).data
  // Hors ligne (DEC-042) : prénom retenu lors de la dernière connexion, rien d'autre du serveur.
  const prenom = moi.data?.utilisateur.prenom ?? (horsLigne ? lireSessionConnue()?.prenom : undefined)
  const profilComplet = profilCompletAnnonce(useLocation().state)
  const navigate = useNavigate()

  return (
    <div className="mx-auto flex min-h-dvh max-w-[480px] flex-col bg-bg md:max-w-3xl lg:max-w-none">
      <EnTete prenom={prenom} entreprise={moi.data?.entreprise} horsLigne={horsLigne} />
      <div className="relative z-10 -mt-12 grid grid-cols-2 gap-3 px-6 lg:px-8">
        <CarteChiffre
          vers="/devis"
          icone="document"
          libelle="Devis ce mois-ci"
          valeur={compteurs?.chiffre_du_mois_ttc != null ? formaterEuros(compteurs.chiffre_du_mois_ttc) : '—'}
          detail={compteurs?.devis_du_mois != null ? `${compteurs.devis_du_mois} devis TTC` : undefined}
        />
        <CarteChiffre
          vers="/devis"
          icone="dossier"
          libelle="Dossiers en cours"
          valeur={compteurs?.dossiers_en_cours != null ? String(compteurs.dossiers_en_cours) : '—'}
          detail={compteurs?.a_valider != null ? (compteurs.a_valider > 0 ? `${compteurs.a_valider} à valider` : 'en suivi') : undefined}
        />
      </div>
      <main className="flex flex-1 flex-col gap-6 px-6 pt-6 pb-28 lg:px-8">
        {moi.isPending && !horsLigne && <p className="text-corps text-secondary">Chargement…</p>}
        {profilComplet && <Alerte ton="succes">Profil complet : vos devis porteront toutes les mentions de votre entreprise.</Alerte>}
        {moi.data && !moi.data.entreprise.profil_complet && (
          <Alerte ton="alerte">
            Profil complété à {pourcentageProfil(moi.data.entreprise)} % : il est nécessaire pour générer vos devis.{' '}
            <Link to="/onboarding/entreprise" className="underline">
              Compléter mon profil
            </Link>
          </Alerte>
        )}
        {/* Indicateur calculé par l'API (DEC-018) : avertissement seulement, rien n'est bloqué. */}
        {moi.data?.entreprise.decennale_expiree && moi.data.entreprise.decennale_date_validite && (
          <Alerte ton="alerte">
            Votre attestation décennale a expiré le {dateFr(moi.data.entreprise.decennale_date_validite)}.{' '}
            <Link to="/onboarding/assurance" className="underline">
              Mettre à jour
            </Link>
          </Alerte>
        )}
        <AccesRapides horsLigne={horsLigne} />
        {!horsLigne && <BandeauPrix />}
      </main>
      {/* /devis/nouveau décide : E27 sans consentement, dictée sinon. */}
      <div className="fixed inset-x-0 bottom-0 z-20 mx-auto max-w-[480px] bg-linear-to-t from-bg via-bg to-transparent px-6 pt-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] md:max-w-3xl lg:static lg:mx-0 lg:max-w-none lg:bg-none lg:px-8 lg:pt-0 lg:pb-8">
        <Bouton pleineLargeur onClick={() => navigate('/devis/nouveau')}>
          <Icone nom="plus" className="size-5 text-text" />
          Nouveau devis
        </Bouton>
      </div>
    </div>
  )
}

/** Message de E05 « profil complet » transmis dans l'état de navigation (type guard, pas de cast). */
function profilCompletAnnonce(etat: unknown): boolean {
  return typeof etat === 'object' && etat !== null && 'profilComplet' in etat && etat.profilComplet === true
}

const STATUTS_ABONNEMENT: Record<string, { libelle: string; pastille: string; texte: string }> = {
  ESSAI: { libelle: 'Essai gratuit (14 j)', pastille: 'bg-primary', texte: 'text-primary' },
  ACTIF: { libelle: 'Abonnement actif', pastille: 'bg-primary', texte: 'text-primary' },
  IMPAYE: { libelle: 'Paiement en attente', pastille: 'bg-warning', texte: 'text-warning' },
  SUSPENDU: { libelle: 'Abonnement suspendu', pastille: 'bg-warning', texte: 'text-warning' },
  ANNULE: { libelle: 'Abonnement résilié', pastille: 'bg-error', texte: 'text-error' },
  CLOTURE: { libelle: 'Compte clôturé', pastille: 'bg-error', texte: 'text-error' },
}

// « MERCREDI 25 NOVEMBRE » : la date du jour, à Paris.
const aujourdhui = () => new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Paris' })

function EnTete({ prenom, entreprise, horsLigne }: {
  prenom: string | null | undefined
  entreprise: { nom_commercial: string | null; statut_abonnement: string; logo_url?: string | null } | undefined
  horsLigne: boolean
}) {
  const [menuOuvert, setMenuOuvert] = useState(false)
  const idMenu = useId()
  const abonnement = entreprise ? STATUTS_ABONNEMENT[entreprise.statut_abonnement] : undefined
  const apercuLogo = useApercuLogo(horsLigne ? null : (entreprise?.logo_url ?? null))
  return (
    <header
      className="bg-ink px-6 pt-[max(3rem,calc(env(safe-area-inset-top)+1rem))] pb-20 text-on-ink lg:px-8"
      style={{
        backgroundImage:
          'linear-gradient(to right, rgb(255 255 255 / 0.05) 1px, transparent 1px), linear-gradient(to bottom, rgb(255 255 255 / 0.05) 1px, transparent 1px)',
        backgroundSize: '48px 44px',
      }}
    >
      <div className="flex items-center gap-3">
        <span
          className={
            apercuLogo.data
              ? 'flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-field bg-surface p-1'
              : 'flex size-12 shrink-0 items-center justify-center rounded-field bg-on-ink-surface'
          }
        >
          {apercuLogo.data ? (
            <img
              src={apercuLogo.data}
              alt={`Logo ${entreprise?.nom_commercial ?? 'de l’entreprise'}`}
              className="size-full object-contain"
            />
          ) : (
            <Icone nom="entreprise" className="size-6 text-on-ink" />
          )}
        </span>
        <div className="min-w-0 flex-1">
          {entreprise && <p className="truncate text-section font-bold">{entreprise.nom_commercial ?? 'Entreprise à configurer'}</p>}
          {abonnement && (
            <p className={`flex items-center gap-1.5 text-libelle font-semibold ${abonnement.texte}`}>
              <span aria-hidden="true" className={`size-2 rounded-full ${abonnement.pastille}`} />
              {abonnement.libelle}
            </p>
          )}
        </div>
        <button
          type="button"
          aria-label="Menu"
          aria-haspopup="dialog"
          aria-expanded={menuOuvert}
          aria-controls={menuOuvert ? idMenu : undefined}
          onClick={() => setMenuOuvert(true)}
          className="flex size-12 shrink-0 items-center justify-center rounded-field bg-on-ink-surface focus-visible:outline-2 focus-visible:outline-border-focus"
        >
          <Icone nom="menu" className="size-6 text-on-ink" />
        </button>
      </div>
      {menuOuvert && <Menu id={idMenu} onFermer={() => setMenuOuvert(false)} />}
      <p className="mt-6 text-libelle font-semibold tracking-wide text-on-ink-muted uppercase">{aujourdhui()}</p>
      <h1 className="mt-1 text-[28px] leading-tight font-extrabold">{prenom ? `Bonjour ${prenom}` : 'Bonjour'}</h1>
    </header>
  )
}

/**
 * Menu ☰ en fenêtre flottante sur fond flouté : écrans sans raccourci sur l'accueil, puis
 * déconnexion (DEC-040).
 */
function Menu({ id, onFermer }: { id: string; onFermer: () => void }) {
  const { deconnecter } = useSession()
  const lien = (vers: string, icone: NomIcone, titre: string, sousTitre: string) => (
    <li>
      <Link to={vers} className="flex min-h-16 items-center gap-3 rounded-cta px-2 py-2 transition-colors hover:bg-bg focus-visible:outline-2 focus-visible:outline-border-focus active:bg-primary-soft">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-[12px] bg-primary-soft">
          <Icone nom={icone} className="size-5 text-accent" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-corps font-bold">{titre}</span>
          <span className="block text-meta text-secondary">{sousTitre}</span>
        </span>
        <Icone nom="chevron" className="size-5 text-secondary" />
      </Link>
    </li>
  )
  return (
    <FenetreFlottante id={id} titre="Menu" onFermer={onFermer}>
      <nav aria-label="Menu">
        <ul className="flex flex-col gap-1">
          {lien('/factures', 'document', 'Factures', 'Acomptes, solde, Factur-X et règlements')}
          {lien('/catalogue', 'liste', 'Catalogue de prix', 'Prestations, unités et prix')}
          {lien('/devis/dictees', 'micro', 'Mes dictées', 'Envoi et traitement par l’IA')}
          {lien('/parametres', 'parametres', 'Paramètres', 'Entreprise, équipe, relances et PDP')}
          {lien('/onboarding/entreprise', 'entreprise', 'Profil de l’entreprise', 'Mentions légales, assurance, paiement')}
          {lien('/confidentialite', 'bouclier', 'Confidentialité et données', 'Consentements et données personnelles')}
        </ul>
      </nav>
      <div className="mt-3 border-t border-border pt-4">
        <Deconnexion onDeconnecter={() => void deconnecter()} />
      </div>
    </FenetreFlottante>
  )
}

/** Carte chiffrée du haut (E07) : montants et compteurs réels de l'API, neutre hors ligne. */
function CarteChiffre({
  vers,
  icone,
  libelle,
  valeur,
  detail,
}: {
  vers: string
  icone: NomIcone
  libelle: string
  valeur: string
  detail?: string
}) {
  return (
    <Link
      to={vers}
      className="flex min-h-28 flex-col justify-between rounded-card border border-border bg-surface p-4 shadow-[0_8px_24px_rgb(23_36_58/0.08)] focus-visible:outline-2 focus-visible:outline-border-focus"
    >
      <span className="flex items-center gap-1.5 text-libelle font-semibold text-secondary">
        <Icone nom={icone} className="size-4 text-accent" />
        {libelle}
      </span>
      <span className="mt-2 block">
        <span className="block text-[22px] leading-tight font-extrabold text-text">{valeur}</span>
        {detail && <span className="mt-0.5 block text-meta text-secondary">{detail}</span>}
      </span>
    </Link>
  )
}

function AccesRapides({ horsLigne }: { horsLigne: boolean }) {
  // Hors ligne (DEC-042) : rien n'est lu du serveur, les raccourcis restent sans chiffre.
  const nombreClients = useNombreClients(!horsLigne).data
  const aValider = useCompteursDevis(!horsLigne).data?.a_valider
  const interventionsJour = useCompteurPlanningJour(!horsLigne).data
  return (
    <section aria-labelledby="titre-acces-rapides" className="flex flex-col gap-3">
      <h2 id="titre-acces-rapides" className="text-section font-extrabold">
        Accès rapides
      </h2>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Raccourci vers="/clients" icone="repertoire" titre="Clients">
          {nombreClients === undefined ? 'Coordonnées et chantiers' : pluriel(nombreClients, 'contact', 'Aucun contact')}
        </Raccourci>
        <Raccourci vers="/devis" icone="documentValide" titre="Devis">
          {aValider === undefined ? 'Brouillons et suivi' : aValider > 0 ? <Badge ton="alerte">{aValider} à valider</Badge> : 'Rien à valider'}
        </Raccourci>
        <Raccourci vers="/factures" icone="document" titre="Factures">
          Factur-X &amp; paiements
        </Raccourci>
        <Raccourci vers="/planning" icone="calendrier" titre="Planning">
          {interventionsJour === undefined
            ? 'Interventions du jour'
            : interventionsJour === 0
              ? 'Aucune intervention aujourd’hui'
              : `${interventionsJour} intervention${interventionsJour > 1 ? 's' : ''} aujourd’hui`}
        </Raccourci>
        <Raccourci vers="/mon-compte" icone="utilisateur" titre="Mon compte">
          Statistiques et tarifs appliqués
        </Raccourci>
      </div>
    </section>
  )
}

const pluriel = (n: number, mot: string, aucun: string) => (n === 0 ? aucun : `${n} ${mot}${n > 1 ? 's' : ''}`)

const TUILE = 'flex min-h-30 flex-col gap-2 rounded-card border border-border p-4'

function Raccourci({ vers, icone, titre, children }: { vers: string; icone: NomIcone; titre: string; children: ReactNode }) {
  return (
    <Link to={vers} className={`${TUILE} bg-surface focus-visible:outline-2 focus-visible:outline-border-focus`}>
      <span className="flex items-start justify-between">
        <span className="flex size-10 items-center justify-center rounded-[10px] bg-primary-soft">
          <Icone nom={icone} className="size-5 text-accent" />
        </span>
        <Icone nom="ouvrir" className="size-4 text-secondary" />
      </span>
      <span className="mt-1 text-section leading-tight font-bold text-text">{titre}</span>
      <span className="text-libelle text-secondary">{children}</span>
    </Link>
  )
}

/** Bandeau « n prix à renseigner » (RG_02) : mène au devis concerné le plus récent. */
function BandeauPrix() {
  const { data } = useCompteursDevis(true)
  const devis = data?.dernier_sans_prix
  if (!data || !devis) return null
  const autres = data.devis_prix_a_renseigner - 1
  const detail = [`Devis ${devis.client_nom ?? 'sans client'}`, devis.objet].filter(Boolean).join(' · ')
  return (
    <Link
      to={`/devis/${devis.id}`}
      className="flex min-h-16 items-center gap-3 rounded-card border border-warning bg-warning-bg px-4 py-3 focus-visible:outline-2 focus-visible:outline-border-focus"
    >
      <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-surface">
        <Icone nom="attention" className="size-5 text-warning" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-corps font-bold text-text">{data.prix_a_renseigner} prix à renseigner</span>
        <span className="block truncate text-libelle text-warning-text">
          {detail}
          {autres > 0 && ` et ${autres} autre${autres > 1 ? 's' : ''} devis`}
        </span>
      </span>
      <Icone nom="chevron" className="size-5 text-text" />
    </Link>
  )
}

/**
 * Déconnexion (DEC-040) : les dictées encore sur le téléphone sont effacées ; l'artisan en
 * est averti avant.
 */
function Deconnexion({ onDeconnecter }: { onDeconnecter: () => void }) {
  const [confirmer, setConfirmer] = useState(false)
  const nonEnvoyees = useCaptures()?.length ?? 0
  if (confirmer && nonEnvoyees > 0) {
    return (
      <div className="flex flex-col gap-3">
        <Alerte ton="alerte">
          {nonEnvoyees > 1 ? `${nonEnvoyees} dictées n’ont pas été envoyées : elles seront effacées de ce téléphone.` : 'Une dictée n’a pas été envoyée : elle sera effacée de ce téléphone.'}
        </Alerte>
        <Bouton variante="secondaire" pleineLargeur onClick={onDeconnecter}>
          Se déconnecter quand même
        </Bouton>
        <Bouton variante="secondaire" pleineLargeur onClick={() => setConfirmer(false)}>
          Annuler
        </Bouton>
      </div>
    )
  }
  return (
    <Bouton variante="secondaire" pleineLargeur onClick={() => (nonEnvoyees > 0 ? setConfirmer(true) : onDeconnecter())}>
      <Icone nom="sortie" className="size-5 text-text" />
      Se déconnecter
    </Bouton>
  )
}
