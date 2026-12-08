import { Link } from 'react-router'
import { useSession } from '../../auth/contexte'
import { formaterEuros } from '../../montants'
import { usePrestations } from '../../m3/requetes'
import { useNombreClients } from '../../m4/requetes'
import { useCompteursDevis } from '../../m5/requetes'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone, type NomIcone } from '../../ui/Icone'
import { useMoi } from '../requetes'

const STATUT_ABONNEMENT: Record<string, { libelle: string; ton: 'succes' | 'alerte' | 'erreur'; detail: string }> = {
  ACTIF: { libelle: 'Actif', ton: 'succes', detail: 'Votre accès Rudder est actif.' },
  SUSPENDU: {
    libelle: 'Suspendu',
    ton: 'alerte',
    detail: 'La validation de nouveaux devis est suspendue. Contactez l’équipe Rudder.',
  },
  CLOTURE: { libelle: 'Clôturé', ton: 'erreur', detail: 'Ce compte est clôturé.' },
}

function LienCompte({ vers, icone, titre, sousTitre }: { vers: string; icone: NomIcone; titre: string; sousTitre: string }) {
  return (
    <li>
      <Link
        to={vers}
        className="flex min-h-16 items-center gap-3 rounded-field py-2.5 focus-visible:outline-2 focus-visible:outline-border-focus"
      >
        <span className="flex size-10 shrink-0 items-center justify-center rounded-[12px] bg-primary-soft">
          <Icone nom={icone} className="size-5 text-accent" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-corps font-bold text-text">{titre}</span>
          <span className="block text-meta text-secondary">{sousTitre}</span>
        </span>
        <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
      </Link>
    </li>
  )
}

function Stat({ libelle, valeur, detail }: { libelle: string; valeur: string; detail?: string }) {
  return (
    <div className="rounded-field border border-border bg-bg p-3">
      <p className="text-meta font-semibold text-label">{libelle}</p>
      <p className="mt-1 text-carte leading-tight font-extrabold text-text">{valeur}</p>
      {detail && <p className="mt-0.5 text-meta text-secondary">{detail}</p>}
    </div>
  )
}

/**
 * E21 — Mon compte (US-49 + statistiques d'activité réelles et tarifs appliqués).
 */
export function MonCompte() {
  const { deconnecter } = useSession()
  const moi = useMoi()
  const compteurs = useCompteursDevis(true)
  const clients = useNombreClients(true)
  const prestations = usePrestations()

  const u = moi.data?.utilisateur
  const e = moi.data?.entreprise
  const abo = e ? STATUT_ABONNEMENT[e.statut_abonnement] : undefined
  const stats = compteurs.data
  const nbPrestations = prestations.data?.length
  const taux = stats?.taux_acceptation != null ? `${stats.taux_acceptation.replace('.', ',')} %` : '—'

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <header className="bg-ink px-6 pt-12 pb-7 text-on-ink">
        <div className="flex items-center gap-3">
          <Link
            to="/accueil"
            aria-label="Retour"
            className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface"
          >
            <Icone nom="retour" className="size-6 text-on-ink" />
          </Link>
          <div className="min-w-0 flex-1">
            <h1 className="text-carte leading-tight font-extrabold">Mon compte</h1>
            {u && <p className="truncate text-libelle text-on-ink-muted">{u.email}</p>}
          </div>
        </div>
      </header>

      <main className="flex flex-col gap-4 px-6 pt-5 pb-12">
        {moi.isPending && <Chargement libelle="Chargement du compte…" />}
        {moi.isError && <EchecChargement message={moi.error.message} onReessayer={() => void moi.refetch()} />}

        {u && e && (
          <>
            <Carte titre="Abonnement">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-section font-bold">{e.nom_commercial ?? 'Entreprise à configurer'}</p>
                  <p className="text-meta text-secondary">
                    {u.prenom} {u.nom}
                  </p>
                </div>
                {abo && <Badge ton={abo.ton}>{abo.libelle}</Badge>}
              </div>
              {abo && <p className="text-libelle text-secondary">{abo.detail}</p>}
            </Carte>

            <Carte titre="Statistiques d’activité">
              <div className="grid grid-cols-2 gap-3">
                <Stat
                  libelle="Devis ce mois-ci"
                  valeur={stats?.chiffre_du_mois_ttc != null ? formaterEuros(stats.chiffre_du_mois_ttc) : '—'}
                  detail={stats?.devis_du_mois != null ? `${stats.devis_du_mois} devis émis TTC` : undefined}
                />
                <Stat
                  libelle="Taux d’acceptation"
                  valeur={taux}
                  detail={stats?.devis_acceptes != null ? `${stats.devis_acceptes} accepté${stats.devis_acceptes > 1 ? 's' : ''} · ${stats.devis_refuses} refusé${stats.devis_refuses > 1 ? 's' : ''}` : undefined}
                />
                <Stat
                  libelle="Dossiers en cours"
                  valeur={stats?.dossiers_en_cours != null ? String(stats.dossiers_en_cours) : '—'}
                  detail={stats?.a_valider != null ? `${stats.a_valider} à valider` : undefined}
                />
                <Stat
                  libelle="Clients actifs"
                  valeur={clients.data !== undefined ? String(clients.data) : '—'}
                  detail={nbPrestations !== undefined ? `${nbPrestations} prestation${nbPrestations > 1 ? 's' : ''} au catalogue` : undefined}
                />
              </div>
            </Carte>

            <Carte titre="Tarifs et réglages appliqués">
              <div className="flex flex-col gap-2 text-corps">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-secondary">Régime de TVA</span>
                  <span className="font-bold">
                    {e.regime_tva === 'FRANCHISE_BASE'
                      ? 'Franchise en base'
                      : e.taux_tva_defaut
                        ? `Assujetti (${Number(e.taux_tva_defaut).toString().replace('.', ',')} %)`
                        : 'Assujetti'}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-secondary">Conditions de paiement</span>
                  <span className="text-right font-bold">{e.conditions_paiement_defaut ?? 'Non renseignées'}</span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-secondary">Profil entreprise</span>
                  <Badge ton={e.profil_complet ? 'succes' : 'alerte'}>
                    {e.profil_complet ? 'Complet' : 'À compléter'}
                  </Badge>
                </div>
              </div>
            </Carte>

            <Carte titre="Gérer mon espace">
              <ul className="-my-2 divide-y divide-border">
                <LienCompte
                  vers="/onboarding/entreprise"
                  icone="entreprise"
                  titre="Profil de l’entreprise"
                  sousTitre="Identité, logo, assurance et mentions légales"
                />
                <LienCompte
                  vers="/catalogue"
                  icone="liste"
                  titre="Catalogue de prix"
                  sousTitre="Prestations, unités, tarifs et alias vocaux"
                />
                <LienCompte
                  vers="/confidentialite"
                  icone="bouclier"
                  titre="Confidentialité et données"
                  sousTitre="Consentements IA, export ZIP et clôture"
                />
              </ul>
            </Carte>

            <Bouton variante="secondaire" pleineLargeur onClick={() => void deconnecter()}>
              <Icone nom="sortie" className="size-5 text-text" />
              Se déconnecter
            </Bouton>
          </>
        )}
      </main>
    </div>
  )
}
