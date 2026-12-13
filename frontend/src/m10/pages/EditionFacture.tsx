import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { useClients } from '../../m4/requetes'
import { Confirmation } from '../../m5/pages/commun'
import { telechargerFichier } from '../../m6/partage'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampSelection } from '../../ui/ChampSelection'
import { ChampTexte } from '../../ui/ChampTexte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { LIBELLES_PDP, LIBELLES_REGLEMENT, LIBELLES_STATUT, LIBELLES_TYPE } from '../libelles'
import {
  type FactureDetail,
  type ModeReglement,
  type TypeFacture,
  useAjouterLigneFacture,
  useCreerAvoir,
  useCreerFacture,
  useEmettreFacture,
  useEnregistrerReglement,
  useEnvoyerFacture,
  useFacture,
  useSupprimerFacture,
  useSupprimerLigneFacture,
  useSynchroniserPdp,
  useTelechargerFacturePdf,
  useTelechargerFactureXml,
  useTransmettrePdp,
} from '../requetes'

const TYPES_CREATION: Array<{ valeur: Exclude<TypeFacture, 'AVOIR'>; libelle: string }> = [
  { valeur: 'FINALE', libelle: 'Facture finale' },
  { valeur: 'ACOMPTE', libelle: 'Facture d’acompte' },
  { valeur: 'INTERMEDIAIRE', libelle: 'Situation intermédiaire' },
  { valeur: 'SOLDE', libelle: 'Facture de solde' },
]

const MODES_REGLEMENT = Object.entries(LIBELLES_REGLEMENT).map(([valeur, libelle]) => ({ valeur, libelle }))

function FormulaireCreationFacture() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const clientInitial = params.get('client_id') ?? ''
  const clients = useClients()
  const creer = useCreerFacture()

  const [clientId, setClientId] = useState(clientInitial)
  const [typeFacture, setTypeFacture] = useState<Exclude<TypeFacture, 'AVOIR'>>('FINALE')
  const [objet, setObjet] = useState('')
  const [dateEcheance, setDateEcheance] = useState('')
  const [designation, setDesignation] = useState('')
  const [quantite, setQuantite] = useState('1')
  const [prixHt, setPrixHt] = useState('')
  const [tauxTva, setTauxTva] = useState('20')
  const [erreur, setErreur] = useState<string | null>(null)

  function soumettre(e: React.FormEvent) {
    e.preventDefault()
    setErreur(null)
    if (!clientId) {
      setErreur('Sélectionnez un client pour préparer la facture.')
      return
    }
    // Ligne facultative, mais jamais à moitié remplie : aucun prix n'est supposé (RG_02).
    if (Boolean(designation.trim()) !== Boolean(prixHt.trim())) {
      setErreur('Première ligne : indiquez la désignation et le prix, ou laissez les deux vides.')
      return
    }
    creer.mutate(
      {
        client_id: clientId,
        type_facture: typeFacture,
        objet: objet.trim() || null,
        date_echeance: dateEcheance || null,
        lignes: designation.trim()
          ? [
              {
                designation: designation.trim(),
                type_ligne: 'FORFAIT',
                unite: 'FORFAIT',
                quantite: quantite || '1',
                prix_unitaire_ht: prixHt,
                taux_tva: tauxTva || '20',
              },
            ]
          : [],
      },
      {
        onSuccess: (f) => navigate(`/factures/${f.id}`, { replace: true }),
        onError: (err) => setErreur(messageErreur(err.erreur, 'Impossible de créer la facture.')),
      },
    )
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-4xl">
      <EnTeteEcran titre="Nouvelle facture" sousTitre="Brouillon préparatoire Factur-X" retour="/factures" />
      <main className="px-6 py-5 pb-12">
        <Carte className="p-5">
          <form onSubmit={soumettre} className="flex flex-col gap-4">
            <ChampSelection
              libelle="Client"
              value={clientId}
              options={(clients.data ?? []).map((c) => ({ valeur: c.id, libelle: c.nom_ou_raison_sociale }))}
              onChange={(e) => setClientId(e.target.value)}
              required
            />
            <ChampSelection
              libelle="Type de facture"
              value={typeFacture}
              options={TYPES_CREATION}
              onChange={(e) => setTypeFacture(e.target.value as Exclude<TypeFacture, 'AVOIR'>)}
            />
            <ChampTexte
              libelle="Objet"
              value={objet}
              onChange={(e) => setObjet(e.target.value)}
              placeholder="Ex. Rénovation salle de bain"
            />
            <ChampTexte
              libelle="Date d’échéance (optionnel)"
              type="date"
              value={dateEcheance}
              onChange={(e) => setDateEcheance(e.target.value)}
            />
            <div className="border-t border-border pt-3">
              <p className="mb-2 text-libelle font-bold text-text">Première ligne (optionnel)</p>
              <div className="flex flex-col gap-3">
                <ChampTexte
                  libelle="Désignation"
                  value={designation}
                  onChange={(e) => setDesignation(e.target.value)}
                  placeholder="Ex. Pose de carrelage"
                />
                <div className="grid grid-cols-3 gap-2">
                  <ChampTexte libelle="Qté" value={quantite} onChange={(e) => setQuantite(e.target.value)} />
                  <ChampTexte libelle="PU HT (€)" value={prixHt} onChange={(e) => setPrixHt(e.target.value)} />
                  <ChampTexte libelle="TVA (%)" value={tauxTva} onChange={(e) => setTauxTva(e.target.value)} />
                </div>
              </div>
            </div>
            {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
            <Bouton type="submit" enCours={creer.isPending} pleineLargeur>
              Créer le brouillon de facture
            </Bouton>
          </form>
        </Carte>
      </main>
    </div>
  )
}

function DetailFacture({ facture }: { facture: FactureDetail }) {
  const navigate = useNavigate()
  const ajouterLigne = useAjouterLigneFacture(facture.id)
  const supprimerLigne = useSupprimerLigneFacture(facture.id)
  const supprimerBrouillon = useSupprimerFacture(facture.id)
  const emettre = useEmettreFacture(facture.id)
  const envoyer = useEnvoyerFacture(facture.id)
  const regler = useEnregistrerReglement(facture.id)
  const creerAvoir = useCreerAvoir(facture.id)
  const transmettrePdp = useTransmettrePdp(facture.id)
  const syncPdp = useSynchroniserPdp(facture.id)
  const dlPdf = useTelechargerFacturePdf(facture.id)
  const dlXml = useTelechargerFactureXml(facture.id)

  const [designation, setDesignation] = useState('')
  const [quantite, setQuantite] = useState('1')
  const [prixHt, setPrixHt] = useState('')
  const [tauxTva, setTauxTva] = useState('20')
  const [destinataire, setDestinataire] = useState('')
  const [montantReglement, setMontantReglement] = useState(facture.reste_a_payer_ttc)
  const [modeReglement, setModeReglement] = useState<ModeReglement>('VIREMENT')
  const [referenceReglement, setReferenceReglement] = useState('')
  const [feedback, setFeedback] = useState<{ ton: 'succes' | 'erreur'; texte: string } | null>(null)

  const [aConfirmer, setAConfirmer] = useState<'emission' | 'suppression' | null>(null)

  const estBrouillon = facture.statut === 'BROUILLON'
  const statut = LIBELLES_STATUT[facture.statut]
  const pdp = LIBELLES_PDP[facture.pdp_statut]
  const estEmise = !estBrouillon && facture.statut !== 'ANNULEE'

  function soumettreLigne(e: React.FormEvent) {
    e.preventDefault()
    if (!designation.trim() || !prixHt.trim()) return
    setFeedback(null)
    ajouterLigne.mutate(
      {
        designation: designation.trim(),
        type_ligne: 'FORFAIT',
        unite: 'FORFAIT',
        quantite: quantite || '1',
        prix_unitaire_ht: prixHt,
        taux_tva: tauxTva || '20',
      },
      {
        onSuccess: () => {
          setDesignation('')
          setPrixHt('')
        },
        onError: (err) => setFeedback({ ton: 'erreur', texte: messageErreur(err.erreur, 'Ligne invalide.') }),
      },
    )
  }

  function soumettreReglement(e: React.FormEvent) {
    e.preventDefault()
    setFeedback(null)
    regler.mutate(
      {
        montant_ttc: montantReglement,
        mode_reglement: modeReglement,
        reference: referenceReglement.trim() || null,
      },
      {
        onSuccess: (maj) => {
          setMontantReglement(maj.reste_a_payer_ttc)
          setReferenceReglement('')
          setFeedback({ ton: 'succes', texte: 'Règlement enregistré.' })
        },
        onError: (err) => setFeedback({ ton: 'erreur', texte: messageErreur(err.erreur, 'Règlement refusé.') }),
      },
    )
  }

  function confirmerEmission() {
    emettre.mutate(undefined, {
      onSuccess: () => setFeedback({ ton: 'succes', texte: 'Facture émise avec succès.' }),
      onError: (err) => setFeedback({ ton: 'erreur', texte: messageErreur(err.erreur, 'Émission impossible.') }),
      onSettled: () => setAConfirmer(null),
    })
  }

  function confirmerSuppression() {
    supprimerBrouillon.mutate(undefined, {
      onSuccess: () => navigate('/factures', { replace: true }),
      onError: (err) => {
        setAConfirmer(null)
        setFeedback({ ton: 'erreur', texte: messageErreur(err.erreur, 'Suppression impossible.') })
      },
    })
  }

  function telechargerPdf() {
    dlPdf.mutate(undefined, {
      onSuccess: (blob) => {
        telechargerFichier(new File([blob], `${facture.numero ?? facture.id}-facturx.pdf`, { type: 'application/pdf' }))
      },
    })
  }

  function telechargerXml() {
    dlXml.mutate(undefined, {
      onSuccess: (blob) => {
        telechargerFichier(new File([blob], `${facture.numero ?? facture.id}-facturx.xml`, { type: 'application/xml' }))
      },
    })
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre={facture.numero ?? 'Facture brouillon'}
        sousTitre={`${facture.client_nom ?? 'Client non défini'} · ${LIBELLES_TYPE[facture.type_facture]}`}
        retour="/factures"
      />

      <main className="flex flex-col gap-5 px-6 py-5 pb-16 lg:grid lg:grid-cols-2 lg:items-start">
        <div className="flex flex-col gap-4">
          {feedback && <Alerte ton={feedback.ton}>{feedback.texte}</Alerte>}

          {estBrouillon && facture.blocages_emission.length > 0 && (
            <Alerte ton="alerte">
              Éléments requis avant émission : {facture.blocages_emission.join(' ')}
            </Alerte>
          )}

          <Carte titre="Montants & état">
            <div className="flex items-center justify-between gap-2">
              <span className="text-corps font-bold">Statut</span>
              <Badge ton={statut.ton}>{statut.libelle}</Badge>
            </div>
            {Number(facture.remise_globale_ht) > 0 && (
              <div className="flex items-center justify-between text-libelle">
                <span className="text-secondary">Remise globale HT (déduite)</span>
                <span className="font-bold">{formaterEuros(facture.remise_globale_ht)}</span>
              </div>
            )}
            <div className="flex items-center justify-between text-libelle">
              <span className="text-secondary">Total HT</span>
              <span className="font-bold">{formaterEuros(facture.total_ht)}</span>
            </div>
            <div className="flex items-center justify-between text-libelle">
              <span className="text-secondary">TVA</span>
              <span className="font-bold">{formaterEuros(facture.total_tva)}</span>
            </div>
            <div className="flex items-center justify-between border-t border-border pt-2">
              <span className="text-corps font-bold">Total TTC</span>
              <span className="text-[22px] font-extrabold">{formaterEuros(facture.total_ttc)}</span>
            </div>
            <div className="flex items-center justify-between text-libelle">
              <span className="text-secondary">Réglé / Reste à payer</span>
              <span className="font-bold">
                {formaterEuros(facture.montant_regle_ttc)} / {formaterEuros(facture.reste_a_payer_ttc)}
              </span>
            </div>
            {Number(facture.montant_avoirs_ttc) > 0 && (
              <div className="flex items-center justify-between text-libelle">
                <span className="text-secondary">Avoirs émis</span>
                <span className="font-bold">{formaterEuros(facture.montant_avoirs_ttc)}</span>
              </div>
            )}
            {facture.devis_id && (
              <Link to={`/devis/${facture.devis_id}`} className="text-meta font-bold text-accent underline">
                Voir le devis d’origine
              </Link>
            )}
          </Carte>

          <Carte titre={`Lignes (${facture.lignes.length})`}>
            {facture.lignes.length === 0 ? (
              <p className="text-meta text-secondary">Aucune ligne sur cette facture.</p>
            ) : (
              <ul className="divide-y divide-border">
                {facture.lignes.map((l) => (
                  <li key={l.id} className="flex items-center justify-between gap-3 py-2.5">
                    <div className="min-w-0">
                      <p className="text-corps font-bold text-text">{l.designation}</p>
                      <p className="text-meta text-secondary">
                        {l.quantite} × {formaterEuros(l.prix_unitaire_ht)} HT (TVA {l.taux_tva} %)
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <span className="text-corps font-extrabold">{formaterEuros(l.total_ligne_ht)}</span>
                      {estBrouillon && (!l.facture_deduite_id || facture.type_facture === 'AVOIR') && (
                        <button
                          type="button"
                          onClick={() => supprimerLigne.mutate(l.id)}
                          className="text-meta font-bold text-error underline"
                        >
                          Retirer
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}

            {estBrouillon && (
              <form onSubmit={soumettreLigne} className="mt-2 flex flex-col gap-3 border-t border-border pt-3">
                <p className="text-libelle font-bold">Ajouter une ligne</p>
                <ChampTexte libelle="Désignation" value={designation} onChange={(e) => setDesignation(e.target.value)} />
                <div className="grid grid-cols-3 gap-2">
                  <ChampTexte libelle="Qté" value={quantite} onChange={(e) => setQuantite(e.target.value)} />
                  <ChampTexte libelle="PU HT (€)" value={prixHt} onChange={(e) => setPrixHt(e.target.value)} />
                  <ChampTexte libelle="TVA (%)" value={tauxTva} onChange={(e) => setTauxTva(e.target.value)} />
                </div>
                <Bouton type="submit" variante="secondaire" enCours={ajouterLigne.isPending} pleineLargeur>
                  Ajouter la ligne
                </Bouton>
              </form>
            )}
          </Carte>
        </div>

        <div className="flex flex-col gap-4">
          {estBrouillon ? (
            <Carte titre="Émission légale">
              <p className="text-meta text-secondary">
                L’émission attribue un numéro officiel continu (F-AAAA-NNN), fige les mentions légales et rend la facture immuable.
              </p>
              {aConfirmer === 'emission' ? (
                <Confirmation
                  message={`Émettre cette facture de ${formaterEuros(facture.total_ttc)} TTC\u00a0? Elle prendra un numéro définitif et ne pourra plus être modifiée ni supprimée\u00a0: seul un avoir pourra l’annuler.`}
                  libelle="Oui, émettre"
                  enCours={emettre.isPending}
                  onAnnuler={() => setAConfirmer(null)}
                  onConfirmer={confirmerEmission}
                />
              ) : aConfirmer === 'suppression' ? (
                <Confirmation
                  message="Supprimer ce brouillon et toutes ses lignes ?"
                  libelle="Oui, supprimer"
                  enCours={supprimerBrouillon.isPending}
                  onAnnuler={() => setAConfirmer(null)}
                  onConfirmer={confirmerSuppression}
                />
              ) : (
                <>
                  <Bouton
                    pleineLargeur
                    disabled={facture.blocages_emission.length > 0}
                    onClick={() => setAConfirmer('emission')}
                  >
                    Émettre la facture
                  </Bouton>
                  <Bouton variante="secondaire" pleineLargeur onClick={() => setAConfirmer('suppression')}>
                    Supprimer ce brouillon
                  </Bouton>
                </>
              )}
            </Carte>
          ) : (
            <>
              <Carte titre="Factur-X & Plateforme Agréée (PDP)">
                <div className="flex flex-wrap gap-2">
                  <Bouton variante="secondaire" className="flex-1" enCours={dlPdf.isPending} onClick={telechargerPdf}>
                    PDF Factur-X
                  </Bouton>
                  <Bouton variante="secondaire" className="flex-1" enCours={dlXml.isPending} onClick={telechargerXml}>
                    XML EN 16931
                  </Bouton>
                </div>

                <div className="flex flex-col gap-2 border-t border-border pt-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-libelle font-bold">Statut PDP</span>
                    <Badge ton={pdp.ton}>{pdp.libelle}</Badge>
                  </div>
                  {facture.pdp_reference && (
                    <p className="font-mono text-[11px] text-secondary">Référence PDP : {facture.pdp_reference}</p>
                  )}
                  {facture.pdp_erreur && <Alerte ton="erreur">{facture.pdp_erreur}</Alerte>}
                  <div className="flex gap-2">
                    <Bouton
                      variante="secondaire"
                      className="flex-1"
                      enCours={transmettrePdp.isPending}
                      onClick={() =>
                        transmettrePdp.mutate(undefined, {
                          onSuccess: () => setFeedback({ ton: 'succes', texte: 'Facture déposée sur la PDP.' }),
                          onError: (err) => setFeedback({ ton: 'erreur', texte: messageErreur(err.erreur, 'Dépôt PDP impossible.') }),
                        })
                      }
                    >
                      Transmettre à la PDP
                    </Bouton>
                    <Bouton
                      variante="secondaire"
                      className="flex-1"
                      enCours={syncPdp.isPending}
                      onClick={() => syncPdp.mutate()}
                    >
                      Actualiser PDP
                    </Bouton>
                  </div>
                </div>
              </Carte>

              {estEmise && (
                <Carte titre="Envoi au client">
                  <form
                    onSubmit={(e) => {
                      e.preventDefault()
                      envoyer.mutate(
                        { destinataire: destinataire.trim() || null },
                        {
                          onSuccess: () => setFeedback({ ton: 'succes', texte: 'Facture Factur-X envoyée par e-mail.' }),
                          onError: (err) => setFeedback({ ton: 'erreur', texte: messageErreur(err.erreur, 'Envoi impossible.') }),
                        },
                      )
                    }}
                    className="flex flex-col gap-3"
                  >
                    <ChampTexte
                      libelle="Destinataire e-mail (laisse l’e-mail client par défaut si vide)"
                      type="email"
                      value={destinataire}
                      onChange={(e) => setDestinataire(e.target.value)}
                      placeholder="client@exemple.fr"
                    />
                    <Bouton type="submit" enCours={envoyer.isPending} pleineLargeur>
                      Envoyer la facture par e-mail
                    </Bouton>
                  </form>
                </Carte>
              )}

              {facture.type_facture !== 'AVOIR' && Number(facture.reste_a_payer_ttc) > 0 && (
                <Carte titre="Enregistrer un règlement">
                  <form onSubmit={soumettreReglement} className="flex flex-col gap-3">
                    <div className="grid grid-cols-2 gap-2">
                      <ChampTexte
                        libelle="Montant TTC (€)"
                        value={montantReglement}
                        onChange={(e) => setMontantReglement(e.target.value)}
                      />
                      <ChampSelection
                        libelle="Moyen"
                        value={modeReglement}
                        options={MODES_REGLEMENT}
                        onChange={(e) => setModeReglement(e.target.value as ModeReglement)}
                      />
                    </div>
                    <ChampTexte
                      libelle="Référence bancaire (optionnel)"
                      value={referenceReglement}
                      onChange={(e) => setReferenceReglement(e.target.value)}
                      placeholder="VIR-2026-..."
                    />
                    <Bouton type="submit" enCours={regler.isPending} pleineLargeur>
                      Enregistrer le paiement
                    </Bouton>
                  </form>
                </Carte>
              )}

              {facture.reglements.length > 0 && (
                <Carte titre={`Règlements (${facture.reglements.length})`}>
                  <ul className="divide-y divide-border">
                    {facture.reglements.map((r) => (
                      <li key={r.id} className="flex items-center justify-between py-2 text-meta">
                        <span>
                          {r.date_reglement} · {LIBELLES_REGLEMENT[r.mode_reglement]}
                          {r.reference ? ` (${r.reference})` : ''}
                        </span>
                        <span className="font-bold text-success">{formaterEuros(r.montant_ttc)}</span>
                      </li>
                    ))}
                  </ul>
                </Carte>
              )}

              {facture.type_facture !== 'AVOIR' && facture.statut !== 'ANNULEE' && (
                <Carte titre="Rectification comptable">
                  <Bouton
                    variante="secondaire"
                    enCours={creerAvoir.isPending}
                    pleineLargeur
                    onClick={() =>
                      creerAvoir.mutate(undefined, {
                        onSuccess: (avoir) => navigate(`/factures/${avoir.id}`),
                        onError: (err) => setFeedback({ ton: 'erreur', texte: messageErreur(err.erreur, 'Impossible de créer un avoir.') }),
                      })
                    }
                  >
                    Émettre un avoir total (AV-AAAA-NNN)
                  </Bouton>
                </Carte>
              )}
            </>
          )}
        </div>
      </main>
    </div>
  )
}

export function EditionFacture() {
  const { id } = useParams()
  const estCreation = !id || id === 'nouvelle'
  const facture = useFacture(estCreation ? '' : id)

  if (estCreation) return <FormulaireCreationFacture />
  if (facture.isPending) return <Chargement libelle="Chargement de la facture…" />
  if (facture.isError) return <EchecChargement message={facture.error.message} onReessayer={() => void facture.refetch()} />
  if (!facture.data) return null
  return <DetailFacture key={facture.data.id} facture={facture.data} />
}
