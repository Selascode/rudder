import { motion, useReducedMotion, useScroll, useTransform } from 'motion/react'
import { useRef, useState } from 'react'
import { RevealOnScroll } from './RevealOnScroll'

type CarteId = 'vocal' | 'client' | 'agenda' | 'suivi'

const ONDES_VOCALES = [
  6, 26, 16, 20, 24, 10, 27, 12, 23, 22, 14, 27, 8, 25, 18, 18, 25, 8, 27, 14, 22, 23, 12, 27, 10,
  24, 20, 16, 26, 6,
] as const

interface NoeudGlobe {
  id: CarteId
  cx: number
  cy: number
  label: string
}

const NOEUDS_GLOBE: readonly NoeudGlobe[] = [
  { id: 'vocal', cx: 156, cy: 148, label: 'Devis vocal' },
  { id: 'agenda', cx: 286, cy: 138, label: 'Agenda intelligent' },
  { id: 'client', cx: 164, cy: 292, label: 'Relation client' },
  { id: 'suivi', cx: 280, cy: 278, label: 'Suivi des devis' },
]

/**
 * Globe filaire interactif en SVG avec rotation légère liée au scroll,
 * nœuds pulsants et mise en évidence des connexions au survol des cartes.
 */
function GlobeFilaire({ carteActive }: { carteActive: CarteId | null }) {
  const reduireAnimations = useReducedMotion()

  return (
    <div className="relative mx-auto flex aspect-square w-full max-w-[230px] items-center justify-center sm:max-w-[320px] lg:max-w-[440px]">
      {/* Halo doux derrière le globe */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-6 rounded-full bg-primary/10 blur-2xl"
      />

      <svg
        viewBox="0 0 440 440"
        fill="none"
        role="img"
        aria-label="Illustration interactive d'un globe connecté reliant devis vocal, clients, agenda et suivi"
        className="relative z-10 h-full w-full"
      >
        <defs>
          <radialGradient id="globe-bg" cx="50%" cy="45%" r="50%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.95" />
            <stop offset="70%" stopColor="#EBF8F5" stopOpacity="0.55" />
            <stop offset="100%" stopColor="#F5F7F8" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="globe-arc" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#43BFA2" stopOpacity="0.9" />
            <stop offset="100%" stopColor="#1F8A72" stopOpacity="0.3" />
          </linearGradient>
        </defs>

        {/* Disque de fond subtil */}
        <circle cx="220" cy="220" r="168" fill="url(#globe-bg)" />

        {/* Cercle extérieur et anneau orbital */}
        <circle cx="220" cy="220" r="168" stroke="#D8E0E6" strokeWidth="1.25" />
        <circle
          cx="220"
          cy="220"
          r="192"
          stroke="#43BFA2"
          strokeOpacity="0.22"
          strokeWidth="1"
          strokeDasharray="4 6"
        />

        {/* Parallèles (latitudes) */}
        <ellipse cx="220" cy="220" rx="168" ry="52" stroke="#D8E0E6" strokeWidth="1" />
        <ellipse cx="220" cy="156" rx="154" ry="36" stroke="#E2E8F0" strokeWidth="1" />
        <ellipse cx="220" cy="284" rx="154" ry="36" stroke="#E2E8F0" strokeWidth="1" />
        <ellipse cx="220" cy="108" rx="118" ry="22" stroke="#E2E8F0" strokeWidth="0.9" />
        <ellipse cx="220" cy="332" rx="118" ry="22" stroke="#E2E8F0" strokeWidth="0.9" />

        {/* Méridiens (longitudes) animés doucement */}
        <motion.g
          animate={reduireAnimations ? undefined : { rotate: 360 }}
          transition={{ duration: 90, repeat: Infinity, ease: 'linear' }}
          style={{ originX: '220px', originY: '220px' }}
        >
          <ellipse cx="220" cy="220" rx="56" ry="168" stroke="#D8E0E6" strokeWidth="1" />
          <ellipse cx="220" cy="220" rx="116" ry="168" stroke="#E2E8F0" strokeWidth="1" />
          <line x1="220" y1="52" x2="220" y2="388" stroke="#E2E8F0" strokeWidth="1" />
          <line x1="52" y1="220" x2="388" y2="220" stroke="#E2E8F0" strokeWidth="1" />
        </motion.g>

        {/* Arcs de connexion internes entre les 4 pôles */}
        <path
          d="M 156 148 Q 220 112 286 138"
          stroke="url(#globe-arc)"
          strokeWidth={carteActive === 'vocal' || carteActive === 'agenda' ? 2.2 : 1.4}
          strokeDasharray="5 5"
          className="transition-all duration-300"
        />
        <path
          d="M 164 292 Q 220 326 280 278"
          stroke="url(#globe-arc)"
          strokeWidth={carteActive === 'client' || carteActive === 'suivi' ? 2.2 : 1.4}
          strokeDasharray="5 5"
          className="transition-all duration-300"
        />
        <path
          d="M 156 148 Q 132 220 164 292"
          stroke="url(#globe-arc)"
          strokeWidth={carteActive === 'vocal' || carteActive === 'client' ? 2.2 : 1.4}
          strokeDasharray="5 5"
          className="transition-all duration-300"
        />
        <path
          d="M 286 138 Q 312 208 280 278"
          stroke="url(#globe-arc)"
          strokeWidth={carteActive === 'agenda' || carteActive === 'suivi' ? 2.2 : 1.4}
          strokeDasharray="5 5"
          className="transition-all duration-300"
        />

        {/* Connecteurs latéraux vers les 4 cartes (visibles sur grand écran) */}
        <path
          d="M 156 148 L 62 110 L 8 110"
          stroke="#43BFA2"
          strokeOpacity={carteActive === 'vocal' ? 0.95 : 0.35}
          strokeWidth={carteActive === 'vocal' ? 2 : 1.25}
          className="hidden transition-all duration-300 lg:block"
        />
        <path
          d="M 286 138 L 378 110 L 432 110"
          stroke="#43BFA2"
          strokeOpacity={carteActive === 'agenda' ? 0.95 : 0.35}
          strokeWidth={carteActive === 'agenda' ? 2 : 1.25}
          className="hidden transition-all duration-300 lg:block"
        />
        <path
          d="M 164 292 L 62 330 L 8 330"
          stroke="#43BFA2"
          strokeOpacity={carteActive === 'client' ? 0.95 : 0.35}
          strokeWidth={carteActive === 'client' ? 2 : 1.25}
          className="hidden transition-all duration-300 lg:block"
        />
        <path
          d="M 280 278 L 378 330 L 432 330"
          stroke="#43BFA2"
          strokeOpacity={carteActive === 'suivi' ? 0.95 : 0.35}
          strokeWidth={carteActive === 'suivi' ? 2 : 1.25}
          className="hidden transition-all duration-300 lg:block"
        />

        {/* Points de grille décoratifs */}
        {[
          [190, 185],
          [245, 192],
          [214, 232],
          [258, 236],
          [180, 244],
          [226, 165],
        ].map(([x, y]) => (
          <circle key={`${x}-${y}`} cx={x} cy={y} r="2" fill="#657588" fillOpacity="0.35" />
        ))}

        {/* 4 nœuds actifs synchronisés */}
        {NOEUDS_GLOBE.map((noeud, index) => {
          const estActif = carteActive === noeud.id
          return (
            <g key={noeud.id}>
              <motion.circle
                cx={noeud.cx}
                cy={noeud.cy}
                r={estActif ? 18 : 13}
                fill="#43BFA2"
                fillOpacity={estActif ? 0.28 : 0.16}
                animate={
                  reduireAnimations
                    ? undefined
                    : { scale: [1, 1.25, 1], opacity: [0.35, 0.15, 0.35] }
                }
                transition={{
                  duration: 2.8,
                  repeat: Infinity,
                  delay: index * 0.5,
                  ease: 'easeInOut',
                }}
                style={{ originX: `${noeud.cx}px`, originY: `${noeud.cy}px` }}
              />
              <circle
                cx={noeud.cx}
                cy={noeud.cy}
                r={estActif ? 7 : 5.5}
                fill="#43BFA2"
                stroke="#FFFFFF"
                strokeWidth="2"
                className="transition-all duration-200"
              />
            </g>
          )
        })}
      </svg>
    </div>
  )
}

/**
 * Section Globe et fonctionnalités (« Tout votre chantier, piloté de n'importe où »).
 * Les 4 cartes UI flottantes apparaissent au fil du scroll avec micro-élévation au survol.
 */
export function GlobeSection() {
  const sectionRef = useRef<HTMLElement>(null)
  const reduireAnimations = useReducedMotion()
  const [carteActive, setCarteActive] = useState<CarteId | null>(null)

  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ['start end', 'end start'],
  })

  const globeY = useTransform(scrollYProgress, [0, 1], reduireAnimations ? [0, 0] : [22, -22])
  const globeScale = useTransform(scrollYProgress, [0, 0.5, 1], reduireAnimations ? [1, 1, 1] : [0.95, 1.02, 0.98])

  const cardMotionProps = (delay: number) =>
    reduireAnimations
      ? {}
      : {
          initial: { opacity: 0, y: 24 },
          whileInView: { opacity: 1, y: 0 },
          viewport: { once: true, amount: 0.2 },
          transition: { duration: 0.5, delay, ease: [0.22, 1, 0.36, 1] as const },
          whileHover: { y: -4, transition: { duration: 0.2 } },
        }

  return (
    <section
      id="fonctionnalites"
      ref={sectionRef}
      className="relative overflow-hidden bg-bg py-16 sm:py-20 lg:py-24"
    >
      <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
        {/* En-tête de section */}
        <RevealOnScroll className="mx-auto max-w-3xl text-center">
          <p className="text-[11px] font-bold tracking-[0.14em] text-accent uppercase">
            VOTRE ACTIVITÉ, SANS POINT MORT
          </p>
          <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-text sm:text-4xl lg:text-[48px] lg:leading-[1.14]">
            Tout votre chantier,
            <br />
            piloté de n’importe où.
          </h2>
          <p className="mt-4 text-base text-secondary sm:text-[17px]">
            Sur place, sur la route ou au bureau : tout le monde garde le même cap.
          </p>
        </RevealOnScroll>

        {/* Grille responsive : sur mobile pile verticale compacte (1→2→3→4), tablette 2×2, desktop 3 colonnes (2 gauche · Globe · 2 droite) */}
        <div className="mt-10 grid grid-cols-1 items-center gap-4 sm:mt-12 sm:gap-6 lg:mt-16 lg:grid-cols-[minmax(0,350px)_1fr_minmax(0,350px)] lg:gap-4">
          {/* Colonne gauche : cartes 01 et 02 */}
          <div className="order-2 grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6 lg:order-1 lg:grid-cols-1 lg:gap-10">
            {/* Carte 01 — Devis vocal */}
            <motion.article
              {...cardMotionProps(0.05)}
              onMouseEnter={() => setCarteActive('vocal')}
              onMouseLeave={() => setCarteActive(null)}
              className="flex h-full flex-col justify-between rounded-card border border-border bg-surface p-5 shadow-[0_12px_28px_rgb(23_36_58/0.06)] transition-colors hover:border-primary/60 sm:p-6"
            >
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-extrabold text-accent tabular-nums">
                    01
                  </span>
                  <p className="text-[11px] font-bold tracking-[0.12em] text-accent uppercase">
                    DEVIS VOCAL
                  </p>
                </div>
                <h3 className="mt-3 text-lg leading-snug font-bold text-text sm:text-xl">
                  1. Parlez métier
                </h3>
                <p className="mt-1.5 text-[13px] leading-relaxed text-secondary">
                  Vos mots deviennent des lignes de devis.
                </p>
              </div>

              <div>
                {/* Onde vocale */}
                <div className="mt-4 flex items-center justify-between gap-3 rounded-[10px] bg-primary-soft px-3.5 py-2.5">
                  <div className="flex h-7 flex-1 items-center gap-[3px] overflow-hidden" aria-hidden="true">
                    {ONDES_VOCALES.map((hauteur, idx) => (
                      <motion.span
                        key={idx}
                        className="w-[2px] shrink-0 rounded-pill bg-primary"
                        style={{ height: `${hauteur}px` }}
                        animate={
                          reduireAnimations
                            ? undefined
                            : { scaleY: [0.8, 1.18, 0.85] }
                        }
                        transition={{
                          duration: 1.8,
                          repeat: Infinity,
                          delay: (idx % 6) * 0.14,
                          ease: 'easeInOut',
                        }}
                      />
                    ))}
                  </div>
                  <span className="shrink-0 text-[11px] font-semibold text-accent tabular-nums">
                    0:24
                  </span>
                </div>

                <div className="mt-4 flex items-center justify-between gap-2 border-b border-border pb-3 text-xs">
                  <span className="min-w-0 truncate font-medium text-text">
                    Fourniture et pose de carrelage
                  </span>
                  <span className="shrink-0 font-bold text-text tabular-nums">1 280 €</span>
                </div>
              </div>
            </motion.article>

            {/* Carte 02 — Relation client */}
            <motion.article
              {...cardMotionProps(0.18)}
              onMouseEnter={() => setCarteActive('client')}
              onMouseLeave={() => setCarteActive(null)}
              className="flex h-full flex-col justify-between rounded-card border border-border bg-surface p-5 shadow-[0_12px_28px_rgb(23_36_58/0.06)] transition-colors hover:border-primary/60 sm:p-6"
            >
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-extrabold text-accent tabular-nums">
                    02
                  </span>
                  <p className="text-[11px] font-bold tracking-[0.12em] text-accent uppercase">
                    RELATION CLIENT
                  </p>
                </div>
                <h3 className="mt-3 text-lg leading-snug font-bold text-text sm:text-xl">
                  2. Chaque client bien suivi
                </h3>
                <p className="mt-1.5 text-[13px] leading-relaxed text-secondary">
                  Les bonnes infos, jamais loin de vous.
                </p>
              </div>

              <div className="mt-4 rounded-[10px] bg-bg p-3.5">
                <p className="text-sm font-bold text-text">Julien Martin</p>
                <p className="mt-0.5 text-xs text-secondary">Rénovation de salle de bain</p>
                <div className="mt-3 flex items-center justify-between gap-2 border-t border-border pt-2.5 text-[11px]">
                  <span className="text-secondary">Dernier échange</span>
                  <span className="font-semibold text-text">Aujourd’hui, 10:42</span>
                </div>
              </div>
            </motion.article>
          </div>

          {/* Centre : Globe interactif */}
          <motion.div
            style={{ y: globeY, scale: globeScale }}
            className="order-1 py-1 lg:order-2 lg:py-0"
          >
            <GlobeFilaire carteActive={carteActive} />
          </motion.div>

          {/* Colonne droite : cartes 03 et 04 */}
          <div className="order-3 grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6 lg:grid-cols-1 lg:gap-10">
            {/* Carte 03 — Agenda intelligent */}
            <motion.article
              {...cardMotionProps(0.12)}
              onMouseEnter={() => setCarteActive('agenda')}
              onMouseLeave={() => setCarteActive(null)}
              className="flex h-full flex-col justify-between rounded-card border border-border bg-surface p-5 shadow-[0_12px_28px_rgb(23_36_58/0.06)] transition-colors hover:border-primary/60 sm:p-6"
            >
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-extrabold text-accent tabular-nums">
                    03
                  </span>
                  <p className="text-[11px] font-bold tracking-[0.12em] text-accent uppercase">
                    AGENDA INTELLIGENT
                  </p>
                </div>
                <h3 className="mt-3 text-lg leading-snug font-bold text-text sm:text-xl">
                  3. Un calendrier
                  <br className="hidden lg:inline" /> de vos journées
                </h3>
                <p className="mt-1.5 text-[13px] leading-relaxed text-secondary">
                  Vos rendez-vous au rythme du terrain.
                </p>
              </div>

              <div className="mt-4 flex items-start gap-3 rounded-[10px] border-l-[3px] border-primary bg-primary-soft px-3.5 py-3">
                <span className="shrink-0 text-xs font-bold text-accent tabular-nums">09:00</span>
                <div className="min-w-0">
                  <p className="text-xs font-bold text-text">Visite technique · Martin</p>
                  <p className="mt-0.5 text-[11px] text-secondary">
                    12 rue des Tilleuls, Nantes
                  </p>
                </div>
              </div>
            </motion.article>

            {/* Carte 04 — Suivi des devis */}
            <motion.article
              {...cardMotionProps(0.24)}
              onMouseEnter={() => setCarteActive('suivi')}
              onMouseLeave={() => setCarteActive(null)}
              className="flex h-full flex-col justify-between rounded-card border border-border bg-surface p-5 shadow-[0_12px_28px_rgb(23_36_58/0.06)] transition-colors hover:border-primary/60 sm:p-6"
            >
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-extrabold text-accent tabular-nums">
                    04
                  </span>
                  <p className="text-[11px] font-bold tracking-[0.12em] text-accent uppercase">
                    SUIVI DES DEVIS
                  </p>
                </div>
                <h3 className="mt-3 text-lg leading-snug font-bold text-text sm:text-xl">
                  4. Suivi en temps réel
                </h3>
                <p className="mt-1.5 text-[13px] leading-relaxed text-secondary">
                  Sachez où vous en êtes. Sans relancer à l’aveugle.
                </p>
              </div>

              <div className="mt-4 divide-y divide-border">
                <div className="flex items-center justify-between gap-2 pb-3">
                  <span className="min-w-0 truncate text-xs font-semibold text-text">
                    Salle de bain — Martin
                  </span>
                  <span className="inline-flex shrink-0 items-center rounded-pill bg-success-bg px-2.5 py-1 text-[11px] font-bold text-success-strong">
                    Accepté
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2 pt-3">
                  <span className="min-w-0 truncate text-xs font-semibold text-text">
                    Terrasse — Dubois
                  </span>
                  <span className="inline-flex shrink-0 items-center rounded-pill bg-warning-bg px-2.5 py-1 text-[11px] font-bold text-warning-text">
                    En attente
                  </span>
                </div>
              </div>
            </motion.article>
          </div>
        </div>

        {/* Pastille bas de section */}
        <RevealOnScroll delay={0.15} className="mt-10 flex justify-center lg:mt-14">
          <div className="inline-flex items-center gap-2 rounded-pill bg-primary-soft px-4 py-1.5 text-xs font-semibold text-accent">
            <span className="size-2 rounded-full bg-primary" aria-hidden="true" />
            <span>Mobile et web, toujours à jour</span>
          </div>
        </RevealOnScroll>
      </div>
    </section>
  )
}
