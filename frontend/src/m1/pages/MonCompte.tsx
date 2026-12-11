import { useState } from 'react'
import { Link } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { useSession } from '../../auth/contexte'
import { usePrestations } from '../../m3/requetes'
import { useNombreClients } from '../../m4/requetes'
import { useCompteursDevis } from '../../m5/requetes'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone, type NomIcone } from '../../ui/Icone'
import {
  useAbonnement,
  useCheckoutStripe,
  useMoi,
  usePortailStripe,
  useSimulerAbonnement,
} from '../requetes'

const STATUT_ABONNEMENT: Record<string, { libelle: string; ton: 'succes' | 'alerte' | 'erreur'; detail: string }> = {
  ESSAI: {
    libelle: 'Essai gratuit (14 j)',
    ton: 'succes',
    detail: 'Profitez gratuitement de toutes les fonctionnalités pendant 14 jours.',
  },
  ACTIF: { libelle: 'Actif', ton: 'succes', detail: 'Votre abonnement Rudder (19,99 € HT/mois · 23,99 € TTC) est actif.' },
  IMPAYE: {
    libelle: 'Impayé',
    ton: 'alerte',
    detail: 'Le dernier renouvellement a échoué. Régularisez votre moyen de paiement (CB ou SEPA).',
  },
  SUSPENDU: {
    libelle: 'Suspendu',
    ton: 'alerte',
    detail: 'La validation de nouveaux devis et l’émission de factures sont suspendues.',
  },
  ANNULE: {
    libelle: 'Résilié',
    ton: 'erreur',
    detail: 'Votre abonnement a pris fin. Réactivez-le à tout moment pour retrouver la création et l’émission.',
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
      <p className="mt-1 text-[20px] leading-tight font-extrabold text-text">{valeur}</p>
      {detail && <p className="mt-0.5 text-meta text-secondary">{detail}</p>}
    </div>
  )
}

/**
 * E21 / D10 — Mon compte & abonnement Stripe Billing (US-49 V2) :
 * - Abonnement unique 19,99 € HT / mois (23,99 € TTC) avec 14 jours d'essai gratuit
 * - Carte bancaire & prélèvement SEPA via Stripe Checkout et Portail Client
 * - Mode simulateur en environnement local
 */
export function MonCompte() {
  const { deconnecter } = useSession()
  const moi = useMoi()
  const abonnement = useAbonnement(Boolean(moi.data))
  const checkout = useCheckoutStripe()
  const portail = usePortailStripe()
  const simuler = useSimulerAbonnement()
  const compteurs = useCompteursDevis(Boolean(moi.data))
  const clients = useNombreClients(Boolean(moi.data))
  const prestations = usePrestations()
  const [messageStripe, setMessageStripe] = useState<string | null>(null)
  const [erreurStripe, setErreurStripe] = useState<string | null>(null)

  const u = moi.data?.utilisateur
  const e = moi.data?.entreprise
  const aboInfo = abonnement.data
  const abo = e ? STATUT_ABONNEMENT[aboInfo?.statut ?? e.statut_abonnement] : undefined
  const stats = compteurs.data
  const nbPrestations = prestations.data?.length
  const taux = stats?.taux_acceptation != null ? `${stats.taux_acceptation.replace('.', ',')} %` : '—'

  function lancerCheckout() {
    setMessageStripe(null)
    setErreurStripe(null)
    checkout.mutate(undefined, {
      onSuccess: (res) => {
        if (res.url && res.mode !== 'simulateur' && typeof window !== 'undefined') {
          window.location.assign(res.url)
        } else {
          setMessageStripe('Session Stripe Checkout prête (mode simulateur local).')
        }
      },
      onError: (err) => setErreurStripe(messageErreur(err.erreur, 'Impossible d’ouvrir Stripe Checkout.')),
    })
  }

  function lancerPortail() {
    setMessageStripe(null)
    setErreurStripe(null)
    portail.mutate(undefined, {
      onSuccess: (res) => {
        if (res.url && res.mode !== 'simulateur' && typeof window !== 'undefined') {
          window.location.assign(res.url)
        } else {
          setMessageStripe('Portail client Stripe ouvert (mode simulateur local).')
        }
      },
      onError: (err) => setErreurStripe(messageErreur(err.erreur, 'Impossible d’ouvrir le portail Stripe.')),
    })
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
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
                    {u.prenom} {u.nom} · {aboInfo ? `${aboInfo.prix_ht_mensuel} € HT/mois (${aboInfo.prix_ttc_mensuel} € TTC)` : '19,99 € HT/mois (23,99 € TTC)'}
                  </p>
                </div>
                {abo && <Badge ton={abo.ton}>{abo.libelle}</Badge>}
              </div>
              {abo && <p className="text-libelle text-secondary">{abo.detail}</p>}
              {aboInfo?.statut === 'ESSAI' && aboInfo.jours_essai_restants != null && (
                <Alerte ton="info">
                  Essai gratuit : il reste {aboInfo.jours_essai_restants} jour{aboInfo.jours_essai_restants > 1 ? 's' : ''}. Paiement accepté par Carte bancaire ou prélèvement SEPA.
                </Alerte>
              )}
              {messageStripe && <Alerte ton="succes">{messageStripe}</Alerte>}
              {erreurStripe && <Alerte ton="erreur">{erreurStripe}</Alerte>}

              <div className="flex flex-wrap gap-2 pt-1">
                <Bouton className="flex-1" enCours={checkout.isPending} onClick={lancerCheckout}>
                  Souscrire (CB / SEPA)
                </Bouton>
                <Bouton variante="secondaire" className="flex-1" enCours={portail.isPending} onClick={lancerPortail}>
                  Portail client &amp; factures
                </Bouton>
              </div>

              {aboInfo?.mode === 'simulateur' && (
                <div className="mt-2 rounded-field border border-dashed border-border-control bg-bg p-3">
                  <p className="mb-2 text-meta font-bold text-text">Mode simulateur Stripe (développement)</p>
                  <div className="flex flex-wrap gap-1.5">
                    {(
                      [
                        ['ACTIVER_CB', 'Activer CB'],
                        ['ACTIVER_SEPA', 'Activer SEPA'],
                        ['DEMARRER_ESSAI', 'Essai 14 j'],
                        ['SIMULER_IMPAYE', 'Simuler impayé'],
                        ['ANNULER', 'Résilier'],
                      ] as const
                    ).map(([action, label]) => (
                      <button
                        key={action}
                        type="button"
                        disabled={simuler.isPending}
                        onClick={() => simuler.mutate({ action })}
                        className="rounded-field border border-border-control bg-surface px-2.5 py-1.5 text-meta font-bold text-text hover:bg-primary-soft"
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {aboInfo && aboInfo.factures.length > 0 && (
                <div className="border-t border-border pt-3">
                  <p className="mb-2 text-libelle font-bold text-text">Factures d’abonnement</p>
                  <ul className="divide-y divide-border">
                    {aboInfo.factures.map((fa) => (
                      <li key={fa.id} className="flex items-center justify-between gap-2 py-2 text-meta">
                        <span>
                          {fa.numero ?? fa.emise_le.slice(0, 10)} · {fa.statut}
                        </span>
                        <span className="font-bold">{formaterEuros(fa.montant_ttc)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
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
                  vers="/parametres"
                  icone="parametres"
                  titre="Paramètres avancés"
                  sousTitre="Équipe, relances automatiques, Factur-X & PDP"
                />
                <LienCompte
                  vers="/parametres/equipe"
                  icone="utilisateur"
                  titre="Équipe &amp; collaborateurs"
                  sousTitre="Inviter des membres et gérer les rôles"
                />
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
