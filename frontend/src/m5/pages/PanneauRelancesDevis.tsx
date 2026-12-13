import { useState } from 'react'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { Interrupteur } from '../../ui/Interrupteur'
import { ZoneTexte } from '../../ui/ZoneTexte'
import { dateCourte, type Devis } from '../devis'
import {
  useConfigurerRelancesDevis,
  useHistoriqueRelancesDevis,
  useRelancerDevis,
} from '../requetes'

const STATUT_RELANCE: Record<string, { libelle: string; ton: 'neutre' | 'accent' | 'succes' | 'alerte' | 'erreur' }> = {
  PLANIFIEE: { libelle: 'Planifiée', ton: 'accent' },
  ENVOYEE: { libelle: 'Envoyée', ton: 'succes' },
  ANNULEE: { libelle: 'Annulée', ton: 'neutre' },
  ECHEC: { libelle: 'Échec', ton: 'erreur' },
}

export function PanneauRelancesDevis({
  devis,
  permettreEnvoi = true,
}: {
  devis: Devis
  permettreEnvoi?: boolean
}) {
  const historique = useHistoriqueRelancesDevis(devis.id, devis.statut === 'ENVOYE' || devis.statut === 'ACCEPTE' || devis.statut === 'REFUSE')
  const configurer = useConfigurerRelancesDevis(devis.id)
  const relancer = useRelancerDevis(devis.id)
  const [messagePerso, setMessagePerso] = useState('')
  const [succes, setSucces] = useState<string | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  function basculerAuto(actif: boolean) {
    setErreur(null)
    configurer.mutate(
      { relances_actives: actif },
      {
        onError: (err) => setErreur(messageErreur(err.erreur, 'Impossible de modifier la relance automatique.')),
      },
    )
  }

  function envoyerRelanceManuelle(e: React.FormEvent) {
    e.preventDefault()
    setSucces(null)
    setErreur(null)
    relancer.mutate(
      { message: messagePerso.trim() || null },
      {
        onSuccess: (r) => {
          setMessagePerso('')
          setSucces(`Relance envoyée à ${r.destinataire_email}.`)
        },
        onError: (err) => setErreur(messageErreur(err.erreur, 'Impossible d’envoyer la relance.')),
      },
    )
  }

  return (
    <Carte titre="Relances client">
      {permettreEnvoi && devis.statut === 'ENVOYE' && (
        <>
          <Interrupteur
            libelle="Relances automatiques sur ce devis"
            description="Si désactivé, aucune relance automatique ne partira pour ce dossier"
            actif={devis.relances_actives}
            desactive={configurer.isPending}
            onChange={basculerAuto}
          />
          <form onSubmit={envoyerRelanceManuelle} className="flex flex-col gap-3 border-t border-border pt-3">
            <ZoneTexte
              libelle="Message de relance manuelle (optionnel)"
              rows={2}
              value={messagePerso}
              onChange={(e) => setMessagePerso(e.target.value)}
              placeholder="Bonjour, suite à notre devis, restons-nous disponibles pour en échanger…"
            />
            <Bouton type="submit" variante="secondaire" enCours={relancer.isPending} pleineLargeur>
              Relancer maintenant
            </Bouton>
          </form>
        </>
      )}

      {succes && <Alerte ton="succes">{succes}</Alerte>}
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}

      {historique.data && historique.data.length > 0 ? (
        <ul className="divide-y divide-border border-t border-border pt-2">
          {historique.data.map((r) => {
            const st = STATUT_RELANCE[r.statut] ?? { libelle: r.statut, ton: 'neutre' as const }
            return (
              <li key={r.id} className="flex items-center justify-between gap-3 py-2 text-meta">
                <div className="min-w-0">
                  <p className="font-bold text-text">
                    Relance n° {r.numero_relance} ({r.declenchee_par === 'AUTO' ? 'automatique' : 'manuelle'})
                  </p>
                  <p className="truncate text-secondary">
                    {r.envoyee_le ? `Envoyée le ${dateCourte(r.envoyee_le)}` : `Prévue le ${dateCourte(r.planifiee_le)}`} · {r.destinataire_email}
                  </p>
                </div>
                <Badge ton={st.ton}>{st.libelle}</Badge>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="text-meta text-secondary">Aucune relance enregistrée pour ce devis.</p>
      )}
    </Carte>
  )
}
