import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router'
import { GlobeSection } from './components/GlobeSection'
import { MarketingFooter } from './components/MarketingFooter'
import { MarketingNavbar } from './components/MarketingNavbar'
import { RevealItem, RevealOnScroll, RevealStagger } from './components/RevealOnScroll'

/** Page publique `/fonctionnalites`. */
export function PageFonctionnalites() {
  return (
    <div className="min-h-dvh bg-bg text-text">
      <MarketingNavbar />
      <main>
        <section className="bg-ink py-16 text-on-ink sm:py-20">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
            <RevealOnScroll className="max-w-2xl">
              <p className="text-[11px] font-bold tracking-[0.14em] text-primary uppercase">
                FONCTIONNALITÉS
              </p>
              <h1 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-5xl">
                Tout pour chiffrer et suivre vos chantiers sans perte de temps.
              </h1>
              <p className="mt-4 text-base text-on-ink/80 sm:text-lg">
                De la dictée vocale sur site au suivi de vos devis acceptés, Rudder relie terrain et
                bureau.
              </p>
            </RevealOnScroll>
          </div>
        </section>

        <GlobeSection />
      </main>
      <MarketingFooter />
    </div>
  )
}

const ETAPES_PARCOURS = [
  {
    numero: '01',
    titre: 'Parlez métier sur le terrain',
    description:
      'Enregistrez une note vocale de quelques secondes avec le client, les prestations et les quantités.',
  },
  {
    numero: '02',
    titre: 'Vérifiez et ajustez les lignes',
    description:
      'Rudder structure le devis à partir de votre catalogue. Vous gardez un contrôle total sur chaque prix.',
  },
  {
    numero: '03',
    titre: 'Validez et envoyez en un geste',
    description:
      'Générez un PDF propre à vos couleurs et partagez-le directement avec votre client.',
  },
  {
    numero: '04',
    titre: 'Suivez les retours au même endroit',
    description:
      'Consultez en un coup d’œil les devis acceptés, en attente ou à relancer depuis mobile ou ordinateur.',
  },
] as const

/** Page publique `/comment-ca-marche`. */
export function PageCommentCaMarche() {
  return (
    <div className="min-h-dvh bg-bg text-text">
      <MarketingNavbar />
      <main>
        <section className="bg-ink py-16 text-on-ink sm:py-20">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
            <RevealOnScroll className="max-w-2xl">
              <p className="text-[11px] font-bold tracking-[0.14em] text-primary uppercase">
                COMMENT ÇA MARCHE
              </p>
              <h1 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-5xl">
                Du chantier au devis prêt à partir en quelques minutes.
              </h1>
              <p className="mt-4 text-base text-on-ink/80 sm:text-lg">
                Quatre étapes simples pensées pour s’intégrer naturellement dans votre journée.
              </p>
            </RevealOnScroll>
          </div>
        </section>

        <section className="py-12 sm:py-16 lg:py-20">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
            <RevealStagger
              staggerDelay={0.1}
              className="grid grid-cols-1 gap-4 sm:gap-6 md:grid-cols-2"
            >
              {ETAPES_PARCOURS.map((etape) => (
                <RevealItem key={etape.numero}>
                  <article className="flex h-full flex-col rounded-card border border-border bg-surface p-5 shadow-[0_8px_24px_rgb(23_36_58/0.04)] sm:p-7">
                    <div className="flex items-center gap-3">
                      <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-primary-soft text-sm font-extrabold text-accent tabular-nums">
                        {etape.numero}
                      </span>
                      <h2 className="text-lg leading-snug font-bold text-text sm:text-xl">
                        {etape.titre}
                      </h2>
                    </div>
                    <p className="mt-3 text-sm leading-relaxed text-secondary sm:pl-12">
                      {etape.description}
                    </p>
                  </article>
                </RevealItem>
              ))}
            </RevealStagger>

            <div className="mt-12 text-center">
              <Link
                to="/app/inscription"
                className="inline-flex h-14 items-center justify-center gap-2 rounded-pill bg-primary px-8 text-sm font-bold text-text shadow-[0_10px_24px_rgb(67_191_162/0.35)]"
              >
                <span>Essayer gratuitement</span>
                <ArrowRight className="size-4" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </section>
      </main>
      <MarketingFooter />
    </div>
  )
}
