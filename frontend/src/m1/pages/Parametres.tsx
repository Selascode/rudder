import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone, type NomIcone } from '../../ui/Icone'
import { Interrupteur } from '../../ui/Interrupteur'
import { ZoneTexte } from '../../ui/ZoneTexte'
import {
  useModifierEntreprise,
  useModifierRelancesEntreprise,
  useMoi,
  useRelancesEntreprise,
} from '../requetes'

function LienParametre({
  vers,
  icone,
  titre,
  sousTitre,
}: {
  vers: string
  icone: NomIcone
  titre: string
  sousTitre: string
}) {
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

/**
 * Hub Paramètres central (E20 / D11) : navigation vers identité, assurances, paiement/TVA,
 * équipe (US-03), abonnement, confidentialité, plus paramétrage des relances auto (US-37)
 * et de la facturation électronique PDP / Factur-X (US-41).
 */
export function Parametres() {
  const moi = useMoi()
  const relances = useRelancesEntreprise(Boolean(moi.data))
  const enregistrerRelances = useModifierRelancesEntreprise()
  const enregistrerEntreprise = useModifierEntreprise()

  const [relancesActives, setRelancesActives] = useState(false)
  const [delaisTexte, setDelaisTexte] = useState('3, 7, 14')
  const [relancesMax, setRelancesMax] = useState('2')
  const [messageDefaut, setMessageDefaut] = useState('')
  const [relancesOk, setRelancesOk] = useState(false)
  const [relancesErreur, setRelancesErreur] = useState<string | null>(null)

  const [pdpActive, setPdpActive] = useState(false)
  const [pdpIdentifiant, setPdpIdentifiant] = useState('')
  const [pdpOk, setPdpOk] = useState(false)
  const [pdpErreur, setPdpErreur] = useState<string | null>(null)

  useEffect(() => {
    if (!relances.data) return
    setRelancesActives(relances.data.relances_auto_actives)
    setDelaisTexte(relances.data.relances_delais_jours.join(', '))
    setRelancesMax(String(relances.data.relances_max))
    setMessageDefaut(relances.data.relances_message_defaut ?? '')
  }, [relances.data])

  useEffect(() => {
    if (!moi.data) return
    setPdpActive(moi.data.entreprise.pdp_active)
    setPdpIdentifiant(moi.data.entreprise.pdp_identifiant_tiers ?? '')
  }, [moi.data])

  function soumettreRelances(e: React.FormEvent) {
    e.preventDefault()
    setRelancesOk(false)
    setRelancesErreur(null)

    const delais = delaisTexte
      .split(/[,;\s]+/)
      .map((s) => s.trim())
      .filter(Boolean)
      .map((s) => Number.parseInt(s, 10))

    if (delais.length === 0 || delais.some((n) => Number.isNaN(n) || n < 1 || n > 180)) {
      setRelancesErreur('Saisissez des délais en jours entre 1 et 180 (ex. 3, 7, 14).')
      return
    }
    const maxN = Number.parseInt(relancesMax, 10)
    if (Number.isNaN(maxN) || maxN < 1 || maxN > 5) {
      setRelancesErreur('Le nombre maximal de relances doit être compris entre 1 et 5.')
      return
    }

    enregistrerRelances.mutate(
      {
        relances_auto_actives: relancesActives,
        relances_delais_jours: delais,
        relances_max: maxN,
        relances_message_defaut: messageDefaut.trim() || null,
      },
      {
        onSuccess: () => setRelancesOk(true),
        onError: () => setRelancesErreur('Impossible d’enregistrer les paramètres de relance.'),
      },
    )
  }

  function soumettrePdp(e: React.FormEvent) {
    e.preventDefault()
    setPdpOk(false)
    setPdpErreur(null)

    enregistrerEntreprise.mutate(
      {
        pdp_active: pdpActive,
        pdp_identifiant_tiers: pdpIdentifiant.trim() || null,
      },
      {
        onSuccess: () => setPdpOk(true),
        onError: () => setPdpErreur('Impossible d’enregistrer les réglages Factur-X / PDP.'),
      },
    )
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-[480px] flex-col bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre="Paramètres"
        sousTitre="Entreprise, équipe, relances automatiques et facturation électronique"
        retour="/accueil"
      />

      <main className="flex flex-1 flex-col gap-5 px-6 pt-5 pb-12 lg:grid lg:grid-cols-2 lg:items-start">
        {moi.isPending && <Chargement libelle="Chargement des paramètres…" />}
        {moi.isError && <EchecChargement message={moi.error.message} onReessayer={() => void moi.refetch()} />}

        <div className="flex flex-col gap-5">
          <Carte className="p-5">
            <h2 className="text-section font-extrabold text-text">Entreprise &amp; conformité</h2>
            <ul className="mt-2 divide-y divide-border">
              <LienParametre
                vers="/onboarding/entreprise"
                icone="entreprise"
                titre="Identité &amp; mentions légales"
                sousTitre="SIRET, adresse, logo, statut juridique"
              />
              <LienParametre
                vers="/onboarding/assurance"
                icone="bouclier"
                titre="Assurances professionnelles"
                sousTitre="Décennale, RC Pro et date de validité"
              />
              <LienParametre
                vers="/onboarding/paiement"
                icone="options"
                titre="Paiement, TVA &amp; IBAN"
                sousTitre="Régime TVA, taux par défaut, conditions, IBAN"
              />
              <LienParametre
                vers="/parametres/equipe"
                icone="utilisateur"
                titre="Équipe &amp; accès"
                sousTitre="Inviter des collaborateurs et gérer les rôles"
              />
            </ul>
          </Carte>

          <Carte className="p-5">
            <h2 className="text-section font-extrabold text-text">Compte &amp; données</h2>
            <ul className="mt-2 divide-y divide-border">
              <LienParametre
                vers="/mon-compte"
                icone="document"
                titre="Abonnement Stripe &amp; facturation"
                sousTitre="19,99 € HT/mois, CB ou SEPA, portail client"
              />
              <LienParametre
                vers="/confidentialite"
                icone="cadenas"
                titre="Confidentialité &amp; RGPD"
                sousTitre="Consentements, export ZIP et clôture du compte"
              />
            </ul>
          </Carte>
        </div>

        <div className="flex flex-col gap-5">
          <Carte className="p-5">
            <h2 className="text-section font-extrabold text-text">Relances automatiques des devis</h2>
            <p className="mt-1 text-meta text-secondary">
              Relancez automatiquement vos clients après l’envoi d’un devis resté sans réponse.
            </p>
            <form onSubmit={soumettreRelances} className="mt-4 flex flex-col gap-4">
              <Interrupteur
                libelle="Activer les relances automatiques"
                description="Envoi planifié tant que le devis n’est ni accepté ni refusé"
                actif={relancesActives}
                onChange={setRelancesActives}
              />
              <ChampTexte
                libelle="Délais de relance (en jours après envoi)"
                value={delaisTexte}
                onChange={(e) => setDelaisTexte(e.target.value)}
                placeholder="3, 7, 14"
              />
              <ChampTexte
                libelle="Nombre maximal de relances"
                type="number"
                min={1}
                max={5}
                value={relancesMax}
                onChange={(e) => setRelancesMax(e.target.value)}
              />
              <ZoneTexte
                libelle="Message de relance par défaut (optionnel)"
                rows={3}
                value={messageDefaut}
                onChange={(e) => setMessageDefaut(e.target.value)}
                placeholder="Bonjour, n’hésitez pas si vous avez des questions sur notre devis…"
              />
              {relancesErreur && <Alerte ton="erreur">{relancesErreur}</Alerte>}
              {relancesOk && <Alerte ton="succes">Paramètres de relance enregistrés.</Alerte>}
              <Bouton type="submit" enCours={enregistrerRelances.isPending} pleineLargeur>
                Enregistrer les relances
              </Bouton>
            </form>
          </Carte>

          <Carte className="p-5">
            <h2 className="text-section font-extrabold text-text">Facturation électronique (Factur-X &amp; PDP)</h2>
            <p className="mt-1 text-meta text-secondary">
              Vos factures sont générées au format hybride Factur-X (PDF/A-3 + XML EN 16931) et peuvent être déposées vers votre Plateforme Agréée partenaire.
            </p>
            <form onSubmit={soumettrePdp} className="mt-4 flex flex-col gap-4">
              <Interrupteur
                libelle="Activer le dépôt automatique / manuel vers la PDP"
                description="Active la transmission électronique des factures émises"
                actif={pdpActive}
                onChange={setPdpActive}
              />
              <ChampTexte
                libelle="Identifiant tiers PDP (optionnel)"
                value={pdpIdentifiant}
                onChange={(e) => setPdpIdentifiant(e.target.value)}
                placeholder="Ex. PDP-TIERS-732829320"
              />
              {pdpErreur && <Alerte ton="erreur">{pdpErreur}</Alerte>}
              {pdpOk && <Alerte ton="succes">Réglages Factur-X / PDP enregistrés.</Alerte>}
              <Bouton type="submit" variante="secondaire" enCours={enregistrerEntreprise.isPending} pleineLargeur>
                Enregistrer les réglages PDP
              </Bouton>
            </form>
          </Carte>
        </div>
      </main>
    </div>
  )
}
