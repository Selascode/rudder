import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { api } from '../../api/client'
import { messageErreur } from '../../api/erreurs'
import type { components } from '../../api/schema'
import { API_BASE_URL } from '../../config'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { CaseACocher } from '../../ui/CaseACocher'
import { ChampTexte } from '../../ui/ChampTexte'
import { cx } from '../../ui/classes'
import { Chargement } from '../../ui/Etats'
import { ZoneTexte } from '../../ui/ZoneTexte'
import { SignatureCanvas } from '../SignatureCanvas'

type InfoPublique = components['schemas']['DevisPublicInfoOut']
type CanalOtp = components['schemas']['DemandeOtpIn']['canal']
type SignaturePreuve = components['schemas']['SignaturePreuveOut']

/**
 * Page publique de consultation, refus ou signature électronique simple (SES eIDAS) d'un devis
 * (US-32 & US-38, /public/devis/:jeton).
 */
export function ReponsePublique() {
  const { jeton = '' } = useParams()
  const [info, setInfo] = useState<InfoPublique | null>(null)
  const [chargement, setChargement] = useState(true)
  const [erreur, setErreur] = useState<string | null>(null)
  const [mode, setMode] = useState<'CHOIX' | 'SIGNER' | 'REFUS'>('CHOIX')
  const [motif, setMotif] = useState('')
  const [envoi, setEnvoi] = useState(false)

  // États SES eIDAS
  const [signataireNom, setSignataireNom] = useState('')
  const [signaturePng, setSignaturePng] = useState<string | null>(null)
  const [bonPourAccord, setBonPourAccord] = useState(false)
  const [canalOtp, setCanalOtp] = useState<CanalOtp>('EMAIL')
  const [otpEnvoyeA, setOtpEnvoyeA] = useState<string | null>(null)
  const [codeDev, setCodeDev] = useState<string | null>(null)
  const [codeOtp, setCodeOtp] = useState('')
  const [preuve, setPreuve] = useState<SignaturePreuve | null>(null)

  useEffect(() => {
    let actif = true
    setChargement(true)
    setErreur(null)
    api
      .GET('/public/devis/{jeton}/info', { params: { path: { jeton } } })
      .then(({ data, error }) => {
        if (!actif) return
        if (!data) {
          setErreur(messageErreur(error, 'Ce lien n’est plus valide.'))
        } else {
          setInfo(data)
          if (data.client_nom) setSignataireNom(data.client_nom)
          if (!data.client_email_masque && data.client_telephone_masque) {
            setCanalOtp('SMS')
          }
        }
      })
      .catch(() => actif && setErreur('Impossible de charger ce devis.'))
      .finally(() => actif && setChargement(false))
    return () => {
      actif = false
    }
  }, [jeton])

  async function demanderOtp(canal: CanalOtp) {
    setErreur(null)
    if (!signataireNom.trim()) {
      setErreur('Indiquez votre nom et prénom avant de demander le code de vérification.')
      return
    }
    if (!signaturePng) {
      setErreur('Tracez votre signature manuscrite dans le cadre ci-dessus.')
      return
    }
    if (!bonPourAccord) {
      setErreur('Cochez la mention « Bon pour accord » pour confirmer votre consentement.')
      return
    }

    setEnvoi(true)
    try {
      const { data, error } = await api.POST('/public/devis/{jeton}/signature/otp', {
        params: { path: { jeton } },
        body: { canal },
      })
      if (!data) {
        setErreur(messageErreur(error, 'Impossible d’envoyer le code de vérification.'))
        return
      }
      setCanalOtp(data.canal)
      setOtpEnvoyeA(data.destinataire_masque)
      setCodeDev(data.code_dev ?? null)
    } finally {
      setEnvoi(false)
    }
  }

  async function signerDevis(e: React.FormEvent) {
    e.preventDefault()
    setErreur(null)
    if (!signaturePng || !bonPourAccord || !signataireNom.trim()) {
      setErreur('Complétez la signature et la mention « Bon pour accord ».')
      return
    }
    if (!/^\d{6}$/.test(codeOtp.trim())) {
      setErreur('Saisissez le code à 6 chiffres reçu.')
      return
    }

    setEnvoi(true)
    try {
      const { data, error } = await api.POST('/public/devis/{jeton}/signature/signer', {
        params: { path: { jeton } },
        body: {
          signataire_nom: signataireNom.trim(),
          signature_png_data_url: signaturePng,
          bon_pour_accord: true,
          code_otp: codeOtp.trim(),
        },
      })
      if (!data) {
        setErreur(messageErreur(error, 'Code incorrect ou expiré.'))
        return
      }
      setPreuve(data)
      setInfo((prev) =>
        prev
          ? {
              ...prev,
              statut: 'ACCEPTE',
              reponse_client_le: data.signe_le,
              signataire_nom: data.signataire_nom,
              signe_le: data.signe_le,
              pdf_signe_disponible: data.pdf_signe_disponible,
            }
          : prev,
      )
      setMode('CHOIX')
    } finally {
      setEnvoi(false)
    }
  }

  async function refuserDevis() {
    setEnvoi(true)
    setErreur(null)
    try {
      const { data, error } = await api.POST('/public/devis/{jeton}/reponse', {
        params: { path: { jeton } },
        body: { decision: 'REFUSE', motif: motif.trim() ? motif.trim() : null },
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
        setMode('CHOIX')
      }
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-2xl lg:max-w-3xl">
      {/* Document privé accessible par son lien : jamais indexé (même règle que le PDF de l'API). */}
      <meta name="robots" content="noindex, nofollow" />
      <header className="bg-ink px-6 pt-12 pb-8 text-on-ink">
        <p className="text-libelle font-semibold text-on-ink-muted">{info?.entreprise_nom ?? 'Rudder'}</p>
        <h1 className="mt-1 text-ecran leading-tight font-extrabold">
          {info ? `Devis ${info.numero_devis}` : 'Consultation du devis'}
        </h1>
        {info?.type_devis === 'AVENANT' && info.numero_devis_principal && (
          <p className="mt-1 text-libelle text-on-ink-muted">Avenant au devis {info.numero_devis_principal}</p>
        )}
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
                href={`${API_BASE_URL}/public/devis/${encodeURIComponent(jeton)}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-12 items-center justify-center rounded-cta border-[1.5px] border-border-control bg-surface px-4 text-corps font-bold text-accent"
              >
                Télécharger / ouvrir le PDF
              </a>
            </Carte>

            {info.statut === 'ENVOYE' ? (
              <Carte titre="Votre décision">
                {mode === 'CHOIX' && (
                  <div className="flex flex-col gap-3">
                    <p className="text-meta text-secondary">
                      Acceptez et signez ce devis électroniquement (conforme eIDAS) ou indiquez un refus.
                    </p>
                    <Bouton pleineLargeur onClick={() => setMode('SIGNER')}>
                      Accepter et signer électroniquement
                    </Bouton>
                    <Bouton variante="secondaire" pleineLargeur onClick={() => setMode('REFUS')}>
                      Refuser ce devis
                    </Bouton>
                  </div>
                )}

                {mode === 'SIGNER' && (
                  <form onSubmit={(e) => void signerDevis(e)} className="flex flex-col gap-4">
                    <ChampTexte
                      libelle="Nom et prénom du signataire"
                      value={signataireNom}
                      onChange={(e) => setSignataireNom(e.target.value)}
                      placeholder="Jean Martin"
                      required
                    />
                    <SignatureCanvas onChange={setSignaturePng} />
                    <CaseACocher
                      checked={bonPourAccord}
                      onChange={(e) => setBonPourAccord(e.target.checked)}
                    >
                      Bon pour accord — j’accepte les conditions de ce devis et je confirme ma signature électronique.
                    </CaseACocher>

                    <div className="flex flex-col gap-2 rounded-field border border-border bg-bg p-3.5">
                      <p className="text-libelle font-bold text-text">Validation par code à usage unique (OTP)</p>
                      <div className="grid grid-cols-2 gap-2">
                        {(['EMAIL', 'SMS'] as const).map((canal) => {
                          const masque = canal === 'EMAIL' ? info.client_email_masque : info.client_telephone_masque
                          const indisponible = !masque
                          return (
                            <button
                              key={canal}
                              type="button"
                              disabled={indisponible || envoi}
                              onClick={() => void demanderOtp(canal)}
                              className={cx(
                                'min-h-12 rounded-field border px-3 py-2 text-left text-meta font-bold transition-colors disabled:opacity-45',
                                canalOtp === canal && otpEnvoyeA
                                  ? 'border-primary bg-primary-soft text-text'
                                  : 'border-border-control bg-surface text-text',
                              )}
                            >
                              <span className="block">{canal === 'EMAIL' ? 'Recevoir par e-mail' : 'Recevoir par SMS'}</span>
                              <span className="block truncate font-normal text-secondary">{masque ?? 'Non renseigné'}</span>
                            </button>
                          )
                        })}
                      </div>

                      {otpEnvoyeA && (
                        <Alerte ton="info">
                          Code envoyé à {otpEnvoyeA} (valable 10 min).
                          {codeDev && <span className="block font-mono font-bold">Code simulateur : {codeDev}</span>}
                        </Alerte>
                      )}

                      <ChampTexte
                        libelle="Code de confirmation (6 chiffres)"
                        inputMode="numeric"
                        maxLength={6}
                        value={codeOtp}
                        onChange={(e) => setCodeOtp(e.target.value)}
                        placeholder="123456"
                      />
                    </div>

                    <div className="flex gap-2">
                      <Bouton variante="secondaire" className="flex-1" disabled={envoi} onClick={() => setMode('CHOIX')}>
                        Retour
                      </Bouton>
                      <Bouton type="submit" className="flex-1" enCours={envoi}>
                        Signer et accepter
                      </Bouton>
                    </div>
                  </form>
                )}

                {mode === 'REFUS' && (
                  <div className="flex flex-col gap-3">
                    <ZoneTexte
                      libelle="Motif du refus (facultatif)"
                      rows={3}
                      placeholder="Ex. budget, délai, changement de projet…"
                      value={motif}
                      onChange={(e) => setMotif(e.target.value)}
                    />
                    <div className="flex gap-2">
                      <Bouton variante="secondaire" className="flex-1" disabled={envoi} onClick={() => setMode('CHOIX')}>
                        Annuler
                      </Bouton>
                      <Bouton className="flex-1" enCours={envoi} onClick={() => void refuserDevis()}>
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
                    {info.statut === 'ACCEPTE' ? 'Devis accepté et signé' : 'Devis refusé'}
                  </Badge>
                </div>
                {(preuve || info.signataire_nom) && (
                  <div className="flex flex-col gap-1 rounded-field border border-border bg-bg p-3 text-meta">
                    <p className="font-bold text-text">Signataire : {preuve?.signataire_nom ?? info.signataire_nom}</p>
                    {(preuve?.signe_le ?? info.signe_le) && (
                      <p className="text-secondary">
                        Horodatage : {new Date((preuve?.signe_le ?? info.signe_le) as string).toLocaleString('fr-FR')}
                      </p>
                    )}
                    {preuve?.hash_pdf_signe && (
                      <p className="truncate font-mono text-[11px] text-secondary">SHA-256 : {preuve.hash_pdf_signe}</p>
                    )}
                  </div>
                )}
                {info.pdf_signe_disponible && (
                  <a
                    href={`${API_BASE_URL}/public/devis/${encodeURIComponent(jeton)}/pdf-signe`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex h-12 items-center justify-center rounded-cta bg-primary px-4 text-corps font-bold text-text"
                  >
                    Télécharger le devis signé (PDF)
                  </a>
                )}
                {info.motif_refus && <p className="text-corps text-secondary">Motif : {info.motif_refus}</p>}
              </Carte>
            )}
          </>
        )}
      </main>
    </div>
  )
}
