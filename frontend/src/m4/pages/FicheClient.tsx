import type { ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { BarreActions } from '../../ui/BarreActions'
import { Bientot } from '../../ui/Bientot'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone, type NomIcone } from '../../ui/Icone'
import { type FicheClient as Fiche, libelleTypeClient } from '../clients'
import { useClient } from '../requetes'
import { Avatar } from './Clients'

const moisAnnee = (iso: string) => new Date(iso).toLocaleDateString('fr-FR', { month: 'short', year: 'numeric', timeZone: 'Europe/Paris' })

/** Raccourci « Appeler » / « E-mail » : lien natif si la coordonnée existe, sinon tuile inactive. */
function Raccourci({ icone, libelle, href, absent }: { icone: NomIcone; libelle: string; href: string | null; absent: string }) {
  const contenu = (
    <>
      <Icone nom={icone} className="size-5 text-accent" />
      {libelle}
    </>
  )
  // Tuile verticale (icône au-dessus du libellé) : trois tuiles tiennent à 390 px sans retour à la ligne.
  const classes = 'flex h-20 flex-col items-center justify-center gap-1 rounded-cta border-[1.5px] text-libelle font-bold'
  return href ? (
    <a href={href} className={`${classes} border-border-control bg-surface text-text`}>
      {contenu}
    </a>
  ) : (
    // Coordonnée non renseignée : rien à appeler (ce n'est pas une fonctionnalité « Bientôt »).
    <span aria-disabled="true" title={absent} className={`${classes} border-border bg-bg text-secondary opacity-90`}>
      {contenu}
      <span className="sr-only"> ({absent})</span>
    </span>
  )
}

function Ligne({ libelle, children }: { libelle: string; children: ReactNode }) {
  return (
    <div>
      <p className="text-meta font-semibold text-label">{libelle}</p>
      <p className="text-corps font-medium break-words">{children}</p>
    </div>
  )
}

function Contenu({ fiche }: { fiche: Fiche }) {
  return (
    <>
      <div className="grid grid-cols-3 gap-2">
        <Raccourci icone="telephone" libelle="Appeler" href={fiche.telephone ? `tel:${fiche.telephone.replace(/[^+0-9]/g, '')}` : null} absent="aucun téléphone" />
        <Bientot id="e19.itineraire" forme="bouton" className="h-20! flex-col! gap-0.5! px-1! text-libelle!">
          <Icone nom="navigation" className="size-5 text-secondary" />
          Itinéraire
        </Bientot>
        <Raccourci icone="enveloppe" libelle="E-mail" href={fiche.email ? `mailto:${fiche.email}` : null} absent="aucun e-mail" />
      </div>

      <Carte titre="Coordonnées" action={<Link to={`/clients/${fiche.id}/modifier`} className="flex h-12 items-center text-libelle font-bold text-accent">Modifier</Link>}>
        <Ligne libelle="Adresse">{fiche.adresse_facturation ?? 'Non renseignée'}</Ligne>
        <Ligne libelle="Téléphone">{fiche.telephone ?? 'Non renseigné'}</Ligne>
        <Ligne libelle="E-mail">{fiche.email ?? 'Non renseigné'}</Ligne>
        {fiche.type_client === 'PRO' && <Ligne libelle="SIRET">{fiche.siret ?? 'Non renseigné'}</Ligne>}
      </Carte>

      <Carte titre="Chantiers" action={<Link to={`/clients/${fiche.id}/chantiers/nouveau`} className="flex h-12 items-center text-libelle font-bold text-accent">Ajouter</Link>}>
        {fiche.chantiers.length === 0 ? (
          <p className="text-corps text-secondary">Aucun chantier : ajoutez l’adresse des travaux.</p>
        ) : (
          <ul aria-label="Chantiers" className="-my-2 divide-y divide-border">
            {fiche.chantiers.map((c) => (
              <li key={c.id}>
                <Link to={`/clients/${fiche.id}/chantiers/${c.id}`} className="flex min-h-16 items-center gap-3 py-2">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
                    <Icone nom="repere" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-corps font-bold">{c.libelle}</span>
                    <span className="block text-meta text-secondary">{c.adresse_chantier}</span>
                    {c.notes_acces && <span className="block text-meta text-label">{c.notes_acces}</span>}
                  </span>
                  <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Carte>

      <Bientot id="e19.photos-notes" icone="appareilPhoto" sousTitre="Photos du chantier, code d’accès, consignes" />
      <Bientot id="e19.historique" icone="document" sousTitre="Onglets Devis, Factures et Historique" />
    </>
  )
}

/**
 * E19 — Fiche client réduite (D9, US-34 : coordonnées ; US-15 : chantiers). Itinéraire,
 * photos et notes, onglets Devis / Factures / Historique : « Bientôt ». « Nouveau devis »
 * ouvre E30 pour ce client.
 * Actions rapprochées du contenu (fond clair) : le composant « Bientôt » est prévu pour lui.
 */
export function FicheClient() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const fiche = useClient(id)
  const f = fiche.data

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <header className="bg-ink px-6 pt-12 pb-7 text-on-ink">
        <div className="flex items-center justify-between">
          <Link to="/clients" aria-label="Retour" className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface">
            <Icone nom="retour" className="size-6 text-on-ink" />
          </Link>
          {f && (
            <Link to={`/clients/${f.id}/modifier`} aria-label="Modifier le client" className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface">
              <Icone nom="crayon" className="size-5 text-on-ink" />
            </Link>
          )}
        </div>
        {f ? (
          <div className="mt-4 flex items-center gap-4">
            <Avatar nom={f.nom_ou_raison_sociale} grand />
            <div className="min-w-0">
              <h1 className="text-carte leading-tight font-extrabold break-words">{f.nom_ou_raison_sociale}</h1>
              {f.adresse_facturation && <p className="text-libelle text-on-ink-muted">{f.adresse_facturation}</p>}
              <p className="mt-1 inline-block rounded-pill bg-on-ink-surface px-2.5 py-0.5 text-meta font-semibold">
                {libelleTypeClient(f.type_client)} · client depuis {moisAnnee(f.created_at)}
              </p>
            </div>
          </div>
        ) : (
          <h1 className="mt-4 text-carte font-extrabold">Fiche client</h1>
        )}
      </header>
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        {fiche.isPending && <Chargement libelle="Chargement de la fiche…" />}
        {fiche.isError && <EchecChargement message={fiche.error.message} onReessayer={() => void fiche.refetch()} />}
        {f && <Contenu fiche={f} />}
      </main>
      <BarreActions>
        {/* Sans dictée pour l'instant (M2) : devis depuis le catalogue, client prérempli (US-15, US-16). */}
        <Bouton className="flex-1" disabled={!f} onClick={() => navigate(`/devis/catalogue?client=${id}`)}>
          Nouveau devis
        </Bouton>
      </BarreActions>
    </div>
  )
}
