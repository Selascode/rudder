import { ArrowRight, CheckCircle2, Mic, Play } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { Link } from 'react-router'

const BARRES_VOIX_HERO = [
  8, 36, 10, 20, 9, 25, 13, 38, 16, 34, 14, 15, 11, 28, 21, 36, 24, 32, 16, 10, 15, 29, 28, 35, 30,
  26, 16, 10, 21, 27, 33, 29, 31, 20, 14,
] as const

/** Section Hero sombre (« Vos devis avancent. Même loin du bureau. »). */
export function HeroSection() {
  const reduireAnimations = useReducedMotion()

  const fadeUp = (delay: number) =>
    reduireAnimations
      ? {}
      : {
          initial: { opacity: 0, y: 20 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.55, delay, ease: [0.22, 1, 0.36, 1] as const },
        }

  return (
    <section className="relative overflow-hidden bg-ink text-on-ink">
      {/* Halo radial menthe subtil */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-20 right-[-10%] size-[480px] rounded-full bg-primary/15 blur-3xl lg:size-[620px]"
      />

      <div className="relative mx-auto max-w-[1280px] px-5 pt-12 pb-8 sm:px-8 sm:pt-16 lg:px-10 lg:pt-16 lg:pb-10">
        <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)] lg:gap-10">
          {/* Colonne gauche : promesse et CTAs */}
          <div className="max-w-xl">
            <motion.div {...fadeUp(0)}>
              <span className="inline-flex items-center rounded-pill border border-on-ink-border bg-on-ink-surface px-4 py-1.5 text-[10px] font-bold tracking-[0.14em] text-primary uppercase">
                LE BON CAP POUR VOTRE ACTIVITÉ
              </span>
            </motion.div>

            <motion.h1
              {...fadeUp(0.08)}
              className="mt-6 text-[38px] leading-[1.08] font-extrabold tracking-tight text-on-ink sm:text-[52px] lg:text-[60px] xl:text-[64px]"
            >
              Vos devis avancent.
              <br />
              Même loin
              <br />
              du bureau.
            </motion.h1>

            <motion.p
              {...fadeUp(0.16)}
              className="mt-6 text-base leading-relaxed text-on-ink/80 sm:text-lg"
            >
              Une note vocale, un devis prêt à envoyer. Rudder relie vos clients, vos chantiers et
              votre agenda, depuis votre poche.
            </motion.p>

            <motion.div
              {...fadeUp(0.24)}
              className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-4"
            >
              <Link
                to="/app/inscription"
                className="inline-flex h-[54px] items-center justify-center gap-2 rounded-pill bg-primary px-7 text-sm font-bold text-text shadow-[0_10px_28px_rgb(67_191_162/0.35)] transition-transform hover:-translate-y-0.5 hover:opacity-95"
              >
                <span>Essayer gratuitement</span>
                <ArrowRight className="size-4" aria-hidden="true" />
              </Link>

              <a
                href="#comment-ca-marche"
                className="inline-flex h-[54px] items-center justify-center gap-2 rounded-pill border border-on-ink-border bg-on-ink-surface px-6 text-sm font-bold text-on-ink transition-colors hover:bg-on-ink/10"
              >
                <Play className="size-3.5 fill-current" aria-hidden="true" />
                <span>Voir la démo</span>
              </a>
            </motion.div>

            <motion.p
              {...fadeUp(0.32)}
              className="mt-5 text-xs text-on-ink-muted"
            >
              Sans carte bancaire · Prêt en quelques minutes
            </motion.p>
          </div>

          {/* Colonne droite : maquette produit multicouche */}
          <div className="relative mx-auto w-full max-w-[540px] lg:mx-0 lg:ml-auto">
            <div className="relative flex flex-col items-center lg:min-h-[540px] lg:block">
              {/* Cadre smartphone arrière-plan (visible dès sm, empilé proprement sur 390px) */}
              <motion.div
                initial={reduireAnimations ? undefined : { opacity: 0, y: 24 }}
                animate={reduireAnimations ? undefined : { opacity: 1, y: 0 }}
                transition={{ duration: 0.65, delay: 0.14, ease: [0.22, 1, 0.36, 1] }}
                className="hidden w-[290px] rounded-[34px] border border-on-ink-border bg-ink/90 p-2.5 shadow-[0_24px_60px_rgb(0_0_0/0.38)] sm:block lg:ml-auto lg:mr-4 lg:w-[300px]"
              >
                <div className="rounded-[26px] bg-bg p-4 text-text">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-bold">9:41</span>
                    <span className="h-4 w-24 rounded-pill bg-ink" aria-hidden="true" />
                    <span className="w-6" aria-hidden="true" />
                  </div>
                  <p className="mt-5 text-lg font-extrabold text-text">Bonjour, Thomas</p>
                  <p className="mt-0.5 text-[11px] text-secondary">
                    Votre journée, au bon endroit.
                  </p>
                  <div className="mt-4 rounded-[14px] bg-surface p-3.5 shadow-xs">
                    <p className="text-[9px] font-bold tracking-wider text-secondary uppercase">
                      AUJOURD’HUI · 12 JUIN
                    </p>
                    <p className="mt-2.5 text-xs font-bold text-text">09:00 &nbsp;Visite chez Martin</p>
                    <p className="mt-1.5 text-[11px] text-secondary">
                      14:00 &nbsp;Chantier République
                    </p>
                  </div>
                  <div className="h-44" aria-hidden="true" />
                </div>
              </motion.div>

              {/* Carte flottante 1 : Note vocale vers devis */}
              <motion.div
                initial={reduireAnimations ? undefined : { opacity: 0, x: -20, y: 12 }}
                animate={reduireAnimations ? undefined : { opacity: 1, x: 0, y: 0 }}
                transition={{ duration: 0.6, delay: 0.24, ease: [0.22, 1, 0.36, 1] }}
                className="w-full rounded-card border border-on-ink-border bg-[#21364B]/95 p-5 shadow-[0_18px_40px_rgb(0_0_0/0.3)] backdrop-blur-md sm:-mt-80 sm:max-w-[360px] sm:self-start lg:absolute lg:top-16 lg:left-0 lg:mt-0 lg:w-[355px]"
              >
                <div className="flex items-center gap-3">
                  <span className="inline-flex size-8 items-center justify-center rounded-full bg-primary/20 text-primary">
                    <Mic className="size-4" aria-hidden="true" />
                  </span>
                  <p className="text-[13px] font-semibold text-on-ink">
                    Votre voix devient un devis
                  </p>
                </div>

                <div className="mt-4 flex items-center gap-3">
                  <div className="flex h-10 flex-1 items-center gap-[3px] overflow-hidden" aria-hidden="true">
                    {BARRES_VOIX_HERO.map((hauteur, idx) => (
                      <motion.span
                        key={idx}
                        className="w-[3px] shrink-0 rounded-pill bg-primary"
                        style={{ height: `${hauteur}px` }}
                        animate={
                          reduireAnimations
                            ? undefined
                            : { scaleY: [0.75, 1.15, 0.8] }
                        }
                        transition={{
                          duration: 1.9,
                          repeat: Infinity,
                          delay: (idx % 7) * 0.12,
                          ease: 'easeInOut',
                        }}
                      />
                    ))}
                  </div>
                  <span className="text-[11px] font-semibold text-on-ink/80 tabular-nums">0:24</span>
                </div>

                <p className="mt-3 text-[11px] text-on-ink-muted">
                  « Pour la salle de bain de M. Martin… »
                </p>
              </motion.div>

              {/* Carte flottante 2 : Devis structuré */}
              <motion.div
                initial={reduireAnimations ? undefined : { opacity: 0, y: 24 }}
                animate={reduireAnimations ? undefined : { opacity: 1, y: 0 }}
                transition={{ duration: 0.65, delay: 0.34, ease: [0.22, 1, 0.36, 1] }}
                className="mt-4 w-full overflow-hidden rounded-card bg-surface text-text shadow-[0_20px_48px_rgb(0_0_0/0.32)] sm:mt-4 sm:max-w-[430px] lg:absolute lg:top-[232px] lg:left-12 lg:mt-0 lg:w-[430px]"
              >
                <div className="p-5 sm:p-6">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-bold tracking-wider text-secondary uppercase">
                      DEVIS N° 2025–042
                    </span>
                    <span className="inline-flex items-center rounded-pill bg-primary-soft px-3 py-1 text-[10px] font-bold text-accent">
                      Prêt à envoyer
                    </span>
                  </div>

                  <p className="mt-3 text-xl font-extrabold text-text sm:text-[22px]">
                    Salle de bain — Martin
                  </p>
                  <p className="mt-0.5 text-xs text-secondary">
                    Rénovation · 12 rue des Tilleuls, Nantes
                  </p>

                  <div className="mt-4 space-y-2.5 border-t border-border pt-4 text-xs sm:text-[13px]">
                    <div className="flex items-center justify-between">
                      <span className="text-text">Dépose &amp; préparation</span>
                      <span className="font-semibold text-text tabular-nums">850 €</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-text">Plomberie &amp; installation</span>
                      <span className="font-semibold text-text tabular-nums">4 000 €</span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between bg-primary-soft px-5 py-4 sm:px-6">
                  <span className="text-xs font-bold text-text">Total TTC</span>
                  <span className="text-2xl font-extrabold text-text tabular-nums sm:text-[26px]">
                    4 850 €
                  </span>
                </div>
              </motion.div>

              {/* Pastille flottante : Synchronisation terminée */}
              <motion.div
                initial={reduireAnimations ? undefined : { opacity: 0, scale: 0.92 }}
                animate={reduireAnimations ? undefined : { opacity: 1, scale: 1 }}
                transition={{ duration: 0.45, delay: 0.48, ease: [0.22, 1, 0.36, 1] }}
                className="mt-4 inline-flex items-center gap-2 self-end rounded-pill border border-primary/40 bg-[#1E3B39] px-4 py-2 text-[11px] font-semibold text-primary-soft shadow-md lg:absolute lg:right-0 lg:bottom-0 lg:mt-0"
              >
                <CheckCircle2 className="size-4 text-primary" aria-hidden="true" />
                <span>Synchronisé avec le bureau</span>
              </motion.div>
            </div>
          </div>
        </div>

        {/* Repère bas du Hero */}
        <div className="mt-12 flex flex-col items-start justify-between gap-2 border-t border-on-ink-border pt-5 text-[10px] font-semibold tracking-[0.14em] text-on-ink-muted uppercase sm:flex-row sm:items-center lg:mt-14">
          <span>MOINS D’ADMINISTRATIF. PLUS DE MÉTIER.</span>
          <span>MOBILE + WEB</span>
        </div>
      </div>
    </section>
  )
}
