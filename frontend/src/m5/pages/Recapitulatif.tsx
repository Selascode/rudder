import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { useMoi } from '../../m1/requetes'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { Icone } from '../../ui/Icone'
import { Pastilles } from '../../ui/Pastilles'
import { type ChoixRemise, cibleBlocage, corpsRemise, type Devis, estModifiable, pourcentageValide } from '../devis'
import { formaterEuros, prixTexte } from '../../montants'
import { useActionDevis, useModifierDevis } from '../requetes'
import { EnTeteDevis, GabaritDevis, Totaux, valeurRemiseSaisie } from './commun'
import { CarteConditions } from './ConditionsDevis'

/** Remise globale (DEC-030) : répartie par le serveur entre les taux de TVA. */
function RemiseGlobale({ devis }: { devis: Devis }) {
  const modifier = useModifierDevis(devis.id)
  const [choix, setChoix] = useState<ChoixRemise>(devis.remise_globale?.type ?? 'AUCUNE')
  const [valeur, setValeur] = useState(valeurRemiseSaisie(devis.remise_globale?.valeur))
  const [erreur, setErreur] = useState<string | null>(null)

  const appliquer = () => {
    setErreur(null)
    if (choix !== 'AUCUNE') {
      const texte = prixTexte(valeur)
      if (texte === null) return setErreur('Remise invalide : ex. 10 ou 12,50 (2 décimales, positive).')
      if (choix === 'POURCENTAGE' && !pourcentageValide(texte)) return setErreur('Une remise en pourcentage ne dépasse pas 100 %.')
    }
    modifier.mutate({ remise_globale: corpsRemise(choix, valeur) }, { onError: (e) => setErreur(messageErreur(e.erreur)) })
  }

  return (
    <Carte titre="Remise globale">
      <Pastilles<ChoixRemise>
        libelle="Remise globale"
        colonnes={3}
        options={[
          { valeur: 'AUCUNE', libelle: 'Aucune' },
          { valeur: 'POURCENTAGE', libelle: '%' },
          { valeur: 'MONTANT', libelle: '€ HT' },
        ]}
        valeurs={[choix]}
        onChange={([c]) => c && setChoix(c)}
      />
      {choix !== 'AUCUNE' && (
        <ChampTexte libelle={choix === 'POURCENTAGE' ? 'Remise globale (%)' : 'Remise globale (€ HT)'} inputMode="decimal" value={valeur} onChange={(e) => setValeur(e.target.value)} />
      )}
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      <Bouton variante="secondaire" enCours={modifier.isPending} onClick={appliquer}>
        Appliquer la remise
      </Bouton>
    </Carte>
  )
}

/** « Avant de valider » : les blocages calculés par l'API, chacun avec l'écran qui le lève. */
function AvantDeValider({ devis }: { devis: Devis }) {
  const blocages = devis.blocages_validation
  return (
    <Carte>
      <h2 className="text-[17px] font-bold">Avant de valider</h2>
      {blocages.length === 0 ? (
        <p className="flex items-center gap-3 text-corps font-semibold">
          <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-success-bg">
            <Icone nom="coche" className="size-4 text-success" />
          </span>
          Tout est prêt : le devis peut être validé.
        </p>
      ) : (
        <ul aria-label="Points à régler avant validation" className="-my-1 flex flex-col">
          {blocages.map((message) => {
            const cible = cibleBlocage(message, devis)
            const contenu = (
              <>
                <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-warning-bg">
                  <Icone nom="croix" className="size-4 text-warning-text" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-corps font-semibold">{message}</span>
                  {cible && <span className="block text-meta font-semibold text-accent">{cible.action}</span>}
                </span>
                {cible && <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />}
              </>
            )
            return (
              <li key={message}>
                {cible ? (
                  <Link to={cible.vers} state={cible.etat} className="flex min-h-14 items-center gap-3 py-2">
                    {contenu}
                  </Link>
                ) : (
                  <p className="flex min-h-14 items-center gap-3 py-2">{contenu}</p>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </Carte>
  )
}

function BlocAcompte({ devis, modifiable }: { devis: Devis; modifiable: boolean }) {
  const modifier = useModifierDevis(devis.id)
  const [erreur, setErreur] = useState<string | null>(null)
  const pct = devis.acompte_pourcentage ? String(Number(devis.acompte_pourcentage)) : 'aucun'
  const choisir = (val: string) => {
    setErreur(null)
    modifier.mutate(
      { acompte_pourcentage: val === 'aucun' ? null : val },
      { onError: (e) => setErreur(messageErreur(e.erreur, 'Impossible de modifier l’acompte.')) },
    )
  }

  return (
    <div className="flex flex-col gap-2 rounded-field border border-border bg-bg p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-libelle font-bold text-text">
          <Icone nom="horloge" className="size-4 text-accent" />
          Acompte demandé
        </span>
        {devis.montant_acompte_ttc ? (
          <span className="text-corps font-extrabold text-accent">
            {formaterEuros(devis.montant_acompte_ttc)}
          </span>
        ) : (
          <span className="text-meta text-secondary">Aucun</span>
        )}
      </div>
      {modifiable && (
        <Pastilles<string>
          libelle="Pourcentage d’acompte"
          colonnes={4}
          options={[
            { valeur: 'aucun', libelle: 'Aucun' },
            { valeur: '20', libelle: '20 %' },
            { valeur: '30', libelle: '30 %' },
            { valeur: '40', libelle: '40 %' },
          ]}
          valeurs={[['aucun', '20', '30', '40'].includes(pct) ? pct : 'aucun']}
          onChange={([v]) => v && choisir(v)}
        />
      )}
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
    </div>
  )
}

function Contenu({ devis }: { devis: Devis }) {
  const navigate = useNavigate()
  const franchise = useMoi().data?.entreprise.regime_tva === 'FRANCHISE_BASE'
  const action = useActionDevis(devis.id)
  const modifiable = estModifiable(devis)
  const pret = devis.blocages_validation.length === 0

  // RG_01 : la validation est toujours un geste explicite de l'artisan, jamais automatique.
  const valider = () => action.mutate('valider', { onSuccess: (d) => navigate(`/devis/${d.id}`, { state: { valide: true } }) })

  return (
    <main className="flex flex-col gap-4 px-6 pt-5 pb-10">
      <h1 className="text-[22px] font-extrabold">Récapitulatif des totaux</h1>
      <Totaux devis={devis} franchise={franchise}>
        <BlocAcompte devis={devis} modifiable={modifiable} />
      </Totaux>
      {modifiable ? (
        <>
          <RemiseGlobale devis={devis} />
          <CarteConditions devis={devis} modifiable />
          <AvantDeValider devis={devis} />
          {action.error && <Alerte ton="erreur">{messageErreur(action.error.erreur)}</Alerte>}
          <Bouton pleineLargeur disabled={!pret} enCours={action.isPending} onClick={valider}>
            {!pret && <Icone nom="cadenas" className="size-5" />}
            Valider le devis
          </Bouton>
          <p className="text-center text-meta text-secondary">
            Après validation, le devis reçoit son numéro définitif et ne peut plus être modifié : toute correction crée une nouvelle version.
          </p>
        </>
      ) : (
        <Bouton variante="secondaire" pleineLargeur onClick={() => navigate(`/devis/${devis.id}`)}>
          Voir le devis
        </Bouton>
      )}
    </main>
  )
}

/**
 * E11 — Récapitulatif et validation (US-14, US-30, US-31) : totaux du serveur (RG_03), remise
 * globale, points bloquants avec un lien vers leur correction, validation explicite (RG_01)
 * qui attribue le numéro (RG_04).
 */
export function Recapitulatif() {
  return (
    <GabaritDevis
      retour={(id) => `/devis/${id}`}
      contenu={(d) => (
        <>
          <EnTeteDevis devis={d} retour={`/devis/${d.id}`} />
          <Contenu key={d.id} devis={d} />
        </>
      )}
    />
  )
}
