/**
 * Écran témoin du socle : vérifie l'application des tokens de la charte
 * (bandeau sombre, feuille blanche, CTA menthe, badges d'état, chiffres tabulaires).
 * Il sera remplacé par la connexion (E01) lors de la tranche M1 frontend.
 */
const ETATS = [
  { libelle: 'Accepté', classes: 'bg-success-bg text-success' },
  { libelle: 'Prix à renseigner', classes: 'bg-warning-bg text-warning' },
  { libelle: 'Refusé', classes: 'bg-error-bg text-error' },
  { libelle: 'Brouillon', classes: 'bg-bg text-secondary' },
] as const

export default function App() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-[430px] flex-col bg-ink">
      <header className="px-6 pt-14 pb-10">
        <p className="text-meta font-bold tracking-widest text-on-ink-muted">RUDDER</p>
        <h1 className="mt-4 text-ecran leading-tight font-extrabold text-on-ink">
          Parlez.
          <br />
          Rudder s’occupe du reste.
        </h1>
        <p className="mt-3 text-corps text-on-ink-muted">
          Devis, documents et suivi client, à partir de votre voix.
        </p>
      </header>

      <main className="flex-1 rounded-t-card bg-surface px-6 pt-8 pb-10">
        <section className="rounded-card border border-border p-5">
          <p className="text-surtitre font-bold tracking-wider text-label">SOCLE FRONTEND</p>
          <h2 className="mt-2 text-carte font-extrabold">Charte appliquée</h2>
          <p className="mt-1 text-corps text-secondary">Tokens du doc 05, police Plus Jakarta Sans.</p>

          <ul className="mt-4 flex flex-wrap gap-2">
            {ETATS.map((etat) => (
              <li key={etat.libelle} className={`rounded-pill px-3 py-1 text-meta font-semibold ${etat.classes}`}>
                {etat.libelle}
              </li>
            ))}
          </ul>

          <div className="mt-5 flex items-baseline justify-between rounded-field bg-primary-soft px-4 py-3">
            <span className="text-libelle font-semibold">Net à payer TTC</span>
            <span className="text-section font-bold tabular-nums">2 047,00 €</span>
          </div>
        </section>

        <div className="mt-6 flex gap-3">
          <button type="button" className="h-14 rounded-cta border-[1.5px] border-text bg-surface px-6 text-cta font-bold">
            Retour
          </button>
          <button type="button" className="h-14 flex-1 rounded-cta bg-primary text-cta font-bold text-text">
            Créer le devis
          </button>
        </div>
      </main>
    </div>
  )
}
