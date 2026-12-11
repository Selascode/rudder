import {
  ArrowRight,
  Check,
  CheckCircle2,
  HardHat,
  MessageSquareText,
  Mic,
  RefreshCw,
  Send,
} from 'lucide-react'
import { Link } from 'react-router'
import { FaqSection } from './components/FaqSection'
import { GlobeSection } from './components/GlobeSection'
import { HeroSection } from './components/HeroSection'
import { MarketingFooter } from './components/MarketingFooter'
import { MarketingNavbar } from './components/MarketingNavbar'
import { RevealItem, RevealOnScroll, RevealStagger } from './components/RevealOnScroll'

const REPERES_REASSURANCE = [
  { id: 'terrain', icone: HardHat, texte: 'Conçu pour le terrain' },
  { id: 'jargon', icone: MessageSquareText, texte: 'Zéro jargon technique' },
  { id: 'sync', icone: RefreshCw, texte: 'Synchronisé mobile & web' },
] as const

const ONDES_ETAPE_1 = [
  6, 26, 8, 25, 10, 24, 12, 24, 14, 22, 16, 20, 18, 22, 16, 24, 12, 26, 10, 24, 14, 22, 18, 20, 16,
  24, 12, 22, 14, 20,
] as const

const ENGAGEMENTS_CONFIANCE = [
  {
    titre: 'Vous validez chaque devis',
    description: 'L’IA prépare. Votre expertise décide.',
  },
  {
    titre: 'Vos informations restent les vôtres',
    description: 'Une gestion claire de vos données et de vos accès.',
  },
  {
    titre: 'Rien ne part sans votre accord',
    description: 'Vous choisissez quoi envoyer, et à qui.',
  },
] as const

/**
 * Page d'accueil vitrine de Rudder (« Le terrain, connecté »).
 * Respecte la maquette Figma (100:2), les tokens Rudder et les animations au scroll.
 */
export function AccueilMarketing() {
  return (
    <div className="min-h-dvh bg-bg text-text">
      <MarketingNavbar />

      <main>
        {/* 1. Hero sombre */}
        <HeroSection />

        {/* 2. Bandeau de réassurance */}
        <section aria-label="Engagements clés" className="border-b border-border bg-surface">
          <div className="mx-auto max-w-[1280px] px-5 py-7 sm:px-8 lg:px-10 lg:py-9">
            <RevealStagger
              staggerDelay={0.08}
              className="grid grid-cols-1 gap-5 sm:grid-cols-3 sm:gap-6"
            >
              {REPERES_REASSURANCE.map(({ id, icone: IconeRepere, texte }) => (
                <RevealItem
                  key={id}
                  className="flex items-center justify-start gap-3.5 sm:justify-center"
                >
                  <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-primary-soft text-accent">
                    <IconeRepere className="size-4" aria-hidden="true" />
                  </span>
                  <span className="text-[15px] font-bold text-text">{texte}</span>
                </RevealItem>
              ))}
            </RevealStagger>
          </div>
        </section>

        {/* 3. Section Globe et fonctionnalités */}
        <GlobeSection />

        {/* 4. Trois étapes (01 - 03) */}
        <section id="comment-ca-marche" className="bg-surface py-16 sm:py-20 lg:py-24">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
            <RevealOnScroll className="max-w-2xl">
              <p className="text-[11px] font-bold tracking-[0.14em] text-accent uppercase">
                DU TERRAIN AU DEVIS, TOUT SIMPLEMENT
              </p>
              <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-text sm:text-4xl lg:text-[44px] lg:leading-[1.15]">
                Vous parlez métier.
                <br />
                Rudder met les formes.
              </h2>
              <p className="mt-4 text-base text-secondary sm:text-[17px]">
                Vous gardez la main, du premier mot au dernier détail.
              </p>
            </RevealOnScroll>

            <RevealStagger
              staggerDelay={0.12}
              className="mt-10 grid grid-cols-1 gap-6 lg:mt-12 lg:grid-cols-3"
            >
              {/* Étape 01 */}
              <RevealItem>
                <article className="flex h-full flex-col justify-between rounded-card border border-border bg-bg p-6 transition-transform duration-200 hover:-translate-y-1">
                  <div>
                    <p className="text-[22px] font-extrabold text-accent tabular-nums">01</p>
                    <h3 className="mt-2 text-xl font-bold text-text">Racontez votre chantier</h3>
                    <p className="mt-2.5 text-[13px] leading-relaxed text-secondary">
                      Dictez les travaux, les quantités et vos prix. Comme vous les expliqueriez à
                      un collègue.
                    </p>
                  </div>

                  <div className="mt-6 flex items-center gap-3.5 rounded-field border border-border bg-surface p-3.5">
                    <span className="inline-flex size-11 shrink-0 items-center justify-center rounded-full bg-primary-soft text-accent">
                      <Mic className="size-5" aria-hidden="true" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex h-7 items-center gap-[3px] overflow-hidden" aria-hidden="true">
                        {ONDES_ETAPE_1.map((hauteur, idx) => (
                          <span
                            key={idx}
                            className="w-[2px] shrink-0 rounded-pill bg-primary"
                            style={{ height: `${hauteur}px` }}
                          />
                        ))}
                      </div>
                      <p className="mt-1 truncate text-[10px] text-secondary">
                        Je prépare mon prochain chantier…
                      </p>
                    </div>
                  </div>
                </article>
              </RevealItem>

              {/* Étape 02 */}
              <RevealItem>
                <article className="flex h-full flex-col justify-between rounded-card border border-border bg-bg p-6 transition-transform duration-200 hover:-translate-y-1">
                  <div>
                    <p className="text-[22px] font-extrabold text-accent tabular-nums">02</p>
                    <h3 className="mt-2 text-xl font-bold text-text">Ajustez, c’est votre devis</h3>
                    <p className="mt-2.5 text-[13px] leading-relaxed text-secondary">
                      Rudder structure votre devis. Vérifiez les lignes, ajoutez votre touche,
                      validez.
                    </p>
                  </div>

                  <div className="mt-6 rounded-field border border-border bg-surface p-3.5">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-text">Pose de carrelage</span>
                      <div className="flex items-center gap-2">
                        <span className="rounded-[6px] border border-border bg-bg px-2 py-0.5 text-[10px] font-semibold text-text tabular-nums">
                          24 m²
                        </span>
                        <span className="font-bold text-text tabular-nums">1 280 €</span>
                      </div>
                    </div>
                    <div className="mt-3 flex items-center gap-2 border-t border-border pt-2.5 text-[11px] text-secondary">
                      <CheckCircle2 className="size-4 shrink-0 text-success" aria-hidden="true" />
                      <span>Tout est prêt. À vous de valider.</span>
                    </div>
                  </div>
                </article>
              </RevealItem>

              {/* Étape 03 */}
              <RevealItem>
                <article className="flex h-full flex-col justify-between rounded-card border border-border bg-bg p-6 transition-transform duration-200 hover:-translate-y-1">
                  <div>
                    <p className="text-[22px] font-extrabold text-accent tabular-nums">03</p>
                    <h3 className="mt-2 text-xl font-bold text-text">Envoyez. Et avancez.</h3>
                    <p className="mt-2.5 text-[13px] leading-relaxed text-secondary">
                      Partagez un devis clair et professionnel. Retrouvez son statut au même
                      endroit.
                    </p>
                  </div>

                  <div className="mt-6 rounded-field border border-border bg-surface p-3.5">
                    <div className="flex items-start gap-3">
                      <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-accent">
                        <Send className="size-4" aria-hidden="true" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-bold text-text">Devis envoyé à Julien Martin</p>
                        <p className="mt-0.5 text-[11px] text-secondary">
                          Le suivi se met à jour automatiquement.
                        </p>
                      </div>
                    </div>
                    <div className="mt-2.5 flex justify-end">
                      <span className="inline-flex items-center rounded-pill bg-success-bg px-2.5 py-0.5 text-[10px] font-bold text-success-strong">
                        Accepté ✓
                      </span>
                    </div>
                  </div>
                </article>
              </RevealItem>
            </RevealStagger>
          </div>
        </section>

        {/* 5. Vos données & confiance */}
        <section className="bg-primary-soft py-16 sm:py-20 lg:py-24">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
            <div className="grid grid-cols-1 items-start gap-10 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)] lg:gap-16">
              <RevealOnScroll>
                <p className="text-[11px] font-bold tracking-[0.14em] text-accent uppercase">
                  LA CONFIANCE, SANS DÉTOUR
                </p>
                <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-text sm:text-4xl lg:leading-[1.18]">
                  Votre activité vous appartient.
                  <br />
                  Vos décisions aussi.
                </h2>
                <p className="mt-5 max-w-xl text-base leading-relaxed text-secondary">
                  Rudder vous accompagne. Vous restez aux commandes de vos devis, de vos clients et
                  de votre organisation.
                </p>
              </RevealOnScroll>

              <RevealStagger staggerDelay={0.1} className="divide-y divide-primary/20">
                {ENGAGEMENTS_CONFIANCE.map((engagement) => (
                  <RevealItem key={engagement.titre} className="flex items-start gap-4 py-5 first:pt-0 last:pb-0">
                    <span className="mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-surface text-accent shadow-xs">
                      <Check className="size-4" aria-hidden="true" />
                    </span>
                    <div>
                      <h3 className="text-[17px] font-bold text-text">{engagement.titre}</h3>
                      <p className="mt-1 text-[13px] text-secondary">{engagement.description}</p>
                    </div>
                  </RevealItem>
                ))}
              </RevealStagger>
            </div>
          </div>
        </section>

        {/* 6. FAQ en accordéon interactif */}
        <FaqSection />

        {/* 7. Dernier appel à l'action */}
        <section className="bg-ink py-16 text-on-ink sm:py-20 lg:py-24">
          <div className="mx-auto max-w-[960px] px-5 text-center sm:px-8">
            <RevealOnScroll>
              <p className="text-[10px] font-bold tracking-[0.16em] text-primary uppercase">
                VOTRE PROCHAIN CHANTIER COMMENCE ICI
              </p>
              <h2 className="mt-4 text-3xl font-extrabold tracking-tight text-on-ink sm:text-4xl lg:text-[48px] lg:leading-[1.14]">
                Votre métier mérite votre temps.
              </h2>
              <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-on-ink/80 sm:text-[17px]">
                Moins de soirées sur vos devis. Plus d’énergie pour ce qui compte.
                <br className="hidden sm:inline" /> Embarquez avec Rudder, votre nouveau réflexe
                terrain.
              </p>

              <div className="mt-9 flex justify-center">
                <Link
                  to="/app/inscription"
                  className="inline-flex h-14 items-center justify-center gap-2 rounded-pill bg-primary px-8 text-sm font-bold text-text shadow-[0_12px_30px_rgb(67_191_162/0.35)] transition-transform hover:-translate-y-0.5 hover:opacity-95 sm:px-10"
                >
                  <span>Créer mon compte gratuitement</span>
                  <ArrowRight className="size-4" aria-hidden="true" />
                </Link>
              </div>

              <p className="mt-5 text-xs text-on-ink-muted">
                Sans carte bancaire · Sur mobile et sur le web
              </p>
            </RevealOnScroll>
          </div>
        </section>
      </main>

      <MarketingFooter />
    </div>
  )
}
