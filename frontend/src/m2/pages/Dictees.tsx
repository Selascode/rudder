import { Link } from 'react-router'
import { useSession } from '../../auth/contexte'
import { Bouton } from '../../ui/Bouton'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { LigneInfo } from '../../ui/LigneInfo'
import { aSuivre, LIBELLE_STATUT } from '../suivi'
import { type Capture, remettreEnAttente, supprimerCapture, synchroniser, useCaptures } from '../file'
import { useDemandes } from '../requetes'

const heure = (instant: number | string) => new Date(instant).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
const titre = (type: 'VOCAL' | 'ECRIT') => (type === 'VOCAL' ? 'Dictée vocale' : 'Saisie écrite')

function CaptureLocale({ capture }: { capture: Capture }) {
  if (capture.etat === 'attente') {
    return <LigneInfo encadree icone="hors-ligne" titre={titre(capture.type_source)} sousTitre={`En attente d’envoi · ${heure(capture.cree_le)}`} />
  }
  return (
    <div className="flex flex-col gap-2 rounded-cta border-[1.5px] border-error/40 p-3">
      <LigneInfo icone="hors-ligne" danger titre={`${titre(capture.type_source)} refusée`} sousTitre={capture.message ?? ''} />
      <div className="grid grid-cols-2 gap-2">
        <Bouton variante="secondaire" className="h-12 text-cta" onClick={() => void remettreEnAttente(capture.cle).then(() => synchroniser())}>
          Renvoyer
        </Bouton>
        <Bouton variante="secondaire" className="h-12 text-cta" onClick={() => void supprimerCapture(capture.cle)}>
          Supprimer
        </Bouton>
      </div>
    </div>
  )
}

/**
 * Dictées à suivre (DEC-040, hors maquette) : celles restées sur le téléphone, puis celles en
 * cours de traitement ou en erreur. Les dictées prêtes sont devenues des devis à valider.
 */
export function Dictees() {
  const horsLigne = useSession().statut === 'hors-ligne'
  const captures = useCaptures()
  const demandes = useDemandes()
  const serveur = demandes.data?.filter((d) => aSuivre(d))
  const enAttente = captures?.some((c) => c.etat === 'attente')

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran titre="Dictées" sousTitre="Envoi et traitement de vos dictées" retour="/devis" />
      <main className="flex flex-col gap-6 px-6 pt-5 pb-10">
        {captures && captures.length > 0 && (
          <section aria-labelledby="sur-telephone" className="flex flex-col gap-2">
            <h2 id="sur-telephone" className="text-surtitre font-bold tracking-wider text-label uppercase">
              Sur ce téléphone
            </h2>
            {captures.map((c) => (
              <CaptureLocale key={c.cle} capture={c} />
            ))}
            {enAttente && !horsLigne && (
              <Bouton variante="secondaire" onClick={() => void synchroniser().then(() => demandes.refetch())}>
                Envoyer maintenant
              </Bouton>
            )}
          </section>
        )}

        <section aria-labelledby="traitement" className="flex flex-col gap-2">
          <h2 id="traitement" className="text-surtitre font-bold tracking-wider text-label uppercase">
            Traitement
          </h2>
          {horsLigne && (
            <p className="rounded-card border border-border bg-surface p-5 text-center text-corps text-secondary">
              Hors ligne : le suivi de vos dictées s’affichera au retour du réseau.
            </p>
          )}
          {!horsLigne && demandes.isPending && <Chargement libelle="Chargement des dictées…" />}
          {!horsLigne && demandes.isError && <EchecChargement message={demandes.error.message} onReessayer={() => void demandes.refetch()} />}
          {!horsLigne && serveur?.map((d) => (
            <Link key={d.id} to={`/devis/dictees/${d.id}`} className="block rounded-cta focus-visible:outline-2 focus-visible:outline-border-focus">
              <LigneInfo
                encadree
                icone={d.type_source === 'VOCAL' ? 'micro' : 'clavier'}
                danger={d.statut === 'ERREUR'}
                titre={titre(d.type_source)}
                sousTitre={`${LIBELLE_STATUT[d.statut]} · ${heure(d.created_at)}`}
                droite={<Icone nom="chevron" className="size-5 text-secondary" />}
              />
            </Link>
          ))}
          {!horsLigne && serveur && serveur.length === 0 && (
            <p className="rounded-card border border-border bg-surface p-5 text-center text-corps text-secondary">
              Aucune dictée en cours. Les devis issus de vos dictées sont dans la liste des devis, à valider.
            </p>
          )}
        </section>
      </main>
    </div>
  )
}
