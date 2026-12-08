import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { api } from '../../api/client'
import { messageErreur } from '../../api/erreurs'
import type { components } from '../../api/schema'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { Chargement } from '../../ui/Etats'
import { ZoneTexte } from '../../ui/ZoneTexte'

type InfoPublique = components['schemas']['DevisPublicInfoOut']

/**
 * Page publique de consultation et de réponse client (US-32, /public/devis/:jeton).
 * Aucun compte requis : le jeton dans l'URL borne l'accès à ce seul devis.
 */
export function ReponsePublique() {
  const { jeton = '' } = useParams()
  const [info, setInfo] = useState<InfoPublique | null>(null)
  const [chargement, setChargement] = useState(true)
  const [erreur, setErreur] = useState<string | null>(null)
  const [modeRefus, setModeRefus] = useState(false)
  const [motif, setMotif] = useState('')
  const [envoi, setEnvoi] = useState(false)

  useEffect(() => {
    let actif = true
    setChargement(true)
    setErreur(null)
    api
      .GET('/public/devis/{jeton}/info', { params: { path: { jeton } } })
      .then(({ data, error }) => {
        if (!actif) return
        if (!data) setErreur(messageErreur(error, 'Ce lien n’est plus valide.'))
        else setInfo(data)
      })
      .catch(() => actif && setErreur('Impossible de charger ce devis.'))
      .finally(() => actif && setChargement(false))
    return () => {
      actif = false
    }
  }, [jeton])

  const repondre = async (decision: 'ACCEPTE' | 'REFUSE') => {
    setEnvoi(true)
    setErreur(null)
    try {
      const { data, error } = await api.POST('/public/devis/{jeton}/reponse', {
        params: { path: { jeton } },
        body: { decision, motif: decision === 'REFUSE' && motif.trim() ? motif.trim() : null },
      })
      if (!data) {
        setErreur(messageErreur(error, 'Impossible d’enregistrer votre réponse.'))
      } else {
        setInfo((prev) =>
          prev
            ? {
                ...prev,
                statut: data.statut,
                reponse_client_le: data.reponse_client_le,
                motif_refus: data.motif_refus ?? null,
              }
            : prev,
        )
        setModeRefus(false)
      }
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <header className="bg-ink px-6 pt-12 pb-8 text-on-ink">
        <p className="text-libelle font-semibold text-on-ink-muted">{info?.entreprise_nom ?? 'Rudder'}</p>
        <h1 className="mt-1 text-ecran leading-tight font-extrabold">
          {info ? `Devis ${info.numero_devis}` : 'Consultation du devis'}
        </h1>
        {info?.objet && <p className="mt-1 text-corps text-on-ink-muted">{info.objet}</p>}
      </header>

      <main className="flex flex-col gap-4 px-6 py-6">
        {chargement && <Chargement libelle="Chargement du devis…" />}
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}

        {info && (
          <>
            <Carte titre="Résumé">
              <div className="flex items-center justify-between gap-2">
                <span className="text-corps font-bold">Montant TTC</span>
                <span className="text-[22px] font-extrabold">{formaterEuros(info.total_ttc)}</span>
              </div>
              {info.montant_acompte_ttc && (
                <p className="text-libelle text-secondary">
                  Acompte demandé : {formaterEuros(info.montant_acompte_ttc)}
                  {info.acompte_pourcentage ? ` (${Number(info.acompte_pourcentage).toString().replace('.', ',')} %)` : ''}
                </p>
              )}
              {info.client_nom && <p className="text-libelle text-secondary">Client : {info.client_nom}</p>}
              <a
                href={`/api/public/devis/${encodeURIComponent(jeton)}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-12 items-center justify-center rounded-cta border-[1.5px] border-border-control bg-surface px-4 text-corps font-bold text-accent"
              >
                Télécharger / ouvrir le PDF
              </a>
            </Carte>

            {info.statut === 'ENVOYE' ? (
              <Carte titre="Votre réponse">
                {!modeRefus ? (
                  <div className="flex flex-col gap-3">
                    <Bouton pleineLargeur enCours={envoi} onClick={() => void repondre('ACCEPTE')}>
                      Accepter ce devis
                    </Bouton>
                    <Bouton variante="secondaire" pleineLargeur disabled={envoi} onClick={() => setModeRefus(true)}>
                      Refuser ce devis
                    </Bouton>
                  </div>
                ) : (
                  <div className="flex flex-col gap-3">
                    <ZoneTexte
                      libelle="Motif du refus (facultatif)"
                      rows={3}
                      placeholder="Ex. budget, délai, changement de projet…"
                      value={motif}
                      onChange={(e) => setMotif(e.target.value)}
                    />
                    <div className="flex gap-2">
                      <Bouton variante="secondaire" className="flex-1" disabled={envoi} onClick={() => setModeRefus(false)}>
                        Annuler
                      </Bouton>
                      <Bouton className="flex-1" enCours={envoi} onClick={() => void repondre('REFUSE')}>
                        Confirmer le refus
                      </Bouton>
                    </div>
                  </div>
                )}
              </Carte>
            ) : (
              <Carte titre="Décision enregistrée">
                <div className="flex items-center gap-2">
                  <Badge ton={info.statut === 'ACCEPTE' ? 'succes' : 'erreur'}>
                    {info.statut === 'ACCEPTE' ? 'Devis accepté' : 'Devis refusé'}
                  </Badge>
                </div>
                {info.motif_refus && <p className="text-corps text-secondary">Motif : {info.motif_refus}</p>}
              </Carte>
            )}
          </>
        )}
      </main>
    </div>
  )
}
