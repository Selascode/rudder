import { cx } from '../../ui/classes'

const ETAPES = ['Identité', 'Assurance', 'Paiement'] as const

/** Anneau de progression du profil (E03–E05) : arc menthe sur piste translucide. */
function Anneau({ pourcentage }: { pourcentage: number }) {
  const rayon = 30
  const perimetre = 2 * Math.PI * rayon
  return (
    <div className="relative size-[72px] shrink-0" role="img" aria-label={`Profil complété à ${pourcentage} %`}>
      <svg viewBox="0 0 72 72" className="size-full -rotate-90">
        <circle cx="36" cy="36" r={rayon} fill="none" stroke="rgb(255 255 255 / 0.15)" strokeWidth="6" />
        <circle
          cx="36" cy="36" r={rayon} fill="none" stroke="#43BFA2" strokeWidth="6" strokeLinecap="round"
          strokeDasharray={perimetre} strokeDashoffset={perimetre * (1 - pourcentage / 100)}
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-section font-bold text-on-ink tabular-nums">{pourcentage} %</span>
    </div>
  )
}

/** En-tête bleu nuit de l'onboarding : étape, titre, anneau, onglets et segments. */
export function EnTeteOnboarding({ etape, titre, sousTitre, pourcentage }: { etape: 1 | 2 | 3; titre: string; sousTitre: string; pourcentage: number }) {
  return (
    <header
      className="bg-ink px-6 pt-14 pb-12 text-on-ink"
      style={{
        backgroundImage:
          'linear-gradient(to right, rgb(255 255 255 / 0.05) 1px, transparent 1px), linear-gradient(to bottom, rgb(255 255 255 / 0.05) 1px, transparent 1px)',
        backgroundSize: '48px 44px',
      }}
    >
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-surtitre font-bold tracking-wider text-primary">ÉTAPE {etape} SUR 3</p>
          <h1 className="mt-1 text-ecran leading-tight font-extrabold">{titre}</h1>
          <p className="mt-1 text-corps font-medium text-on-ink-muted">{sousTitre}</p>
        </div>
        <Anneau pourcentage={pourcentage} />
      </div>
      <ol className="mt-6 grid grid-cols-3 gap-2" aria-label="Étapes">
        {ETAPES.map((nom, i) => {
          const numero = i + 1
          const faite = numero < etape
          return (
            <li key={nom} aria-current={numero === etape ? 'step' : undefined} className="flex flex-col gap-2">
              <span className={cx('text-meta font-semibold', numero <= etape ? 'text-on-ink' : 'text-on-ink-muted')}>
                {faite ? `✓ ${nom}` : nom}
              </span>
              <span className={cx('h-1 rounded-full', numero <= etape ? 'bg-primary' : 'bg-on-ink-border')} />
            </li>
          )
        })}
      </ol>
    </header>
  )
}
