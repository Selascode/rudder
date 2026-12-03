import { ArrowRight, Check, Clock, ListChecks, Plus, RotateCcw, ShieldCheck } from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { Link } from 'react-router'
import { MarketingFooter } from './components/MarketingFooter'
import { MarketingNavbar } from './components/MarketingNavbar'
import { RevealItem, RevealOnScroll, RevealStagger } from './components/RevealOnScroll'

const FONCTIONNALITES_PRO = [
  'Devis vocaux par IA illimités (même hors-ligne)',
  'Envoi par email & lien client sécurisé',
  'Génération de devis PDF conformes (TVA & mentions légales)',
  'Suivi des statuts (Accepté, En attente, Refusé)',
  'Import rapide de votre catalogue de prix (CSV)',
  'Support réactif par téléphone et email',
  'Fiches clients, suivi de chantiers & photos',
  'Hébergement 100 % en France (conforme RGPD)',
] as const

const GARANTIES_CONFIANCE = [
  {
    icone: ListChecks,
    titre: '1. Zéro prix inventé',
    description:
      'L’IA structure vos propos mais n’invente jamais vos tarifs : vous gardez 100 % du contrôle.',
  },
  {
    icone: ShieldCheck,
    titre: '2. Données protégées en France',
    description:
      'Hébergement souverain UE. Vos enregistrements vocaux sont automatiquement supprimés sous 7 jours.',
  },
  {
    icone: RotateCcw,
    titre: '3. Zéro engagement',
    description:
      'Testez librement sur vos vrais chantiers. Arrêtez ou exportez vos données à tout moment.',
  },
] as const

interface QuestionAbonnement {
  id: string
  question: string
  reponse: string
}

const QUESTIONS_ABONNEMENT: readonly QuestionAbonnement[] = [
  {
    id: 'essai-14-jours',
    question: 'Comment fonctionne l’essai gratuit de 14 jours ?',
    reponse:
      'Vous accédez à l’ensemble des fonctionnalités de Rudder Pro pendant 14 jours dès la création de votre compte, sans renseigner de carte bancaire. À la fin de l’essai, vous choisissez librement de poursuivre ou non.',
  },
  {
    id: 'resiliation',
    question: 'Puis-je résilier mon abonnement à tout moment ?',
    reponse:
      'Oui. L’abonnement est mensuel et sans engagement : vous pouvez le résilier en un clic depuis votre espace, sans frais cachés, tout en conservant la possibilité d’exporter vos données.',
  },
  {
    id: 'dictee-incluse',
    question: 'Le tarif à 19,99 € HT inclut-il bien la dictée vocale IA ?',
    reponse:
      'Oui, absolument. La dictée vocale par IA en illimité (y compris hors-ligne sur chantier), la génération de devis PDF conformes, le catalogue CSV et le suivi client sont tous inclus dans le tarif unique de 19,99 € HT / mois.',
  },
  {
    id: 'securite-donnees',
    question: 'Mes données et mes devis sont-ils sécurisés ?',
    reponse:
      'Toutes vos données sont hébergées en France en conformité RGPD. Vos enregistrements vocaux sont automatiquement supprimés sous 7 jours après transcription, et rien n’est jamais envoyé sans votre validation.',
  },
]

/**
 * Page publique `/tarifs` — reproduction fidèle de la maquette Figma « Rudder — Tarifs » (104:10).
 */
export function PageTarifs() {
  const [questionOuverte, setQuestionOuverte] = useState<string | null>(null)
  const reduireAnimations = useReducedMotion()

  const basculerQuestion = (id: string) => {
    setQuestionOuverte((courant) => (courant === id ? null : id))
  }

  return (
    <div className="min-h-dvh bg-bg text-text">
      <MarketingNavbar />

      <main>
        {/* 1. Hero sombre — Tarif simple (104:11) */}
        <section className="bg-ink pt-12 pb-44 text-on-ink sm:pt-14 sm:pb-52 lg:pt-14 lg:pb-56">
          <div className="mx-auto max-w-[1040px] px-5 text-center sm:px-8">
            <RevealOnScroll>
              <span className="inline-flex items-center rounded-pill bg-primary/15 px-6 py-2 text-[10px] font-bold tracking-[0.14em] text-primary uppercase">
                TARIF SIMPLE ET TRANSPARENT
              </span>

              <h1 className="mt-7 text-4xl leading-[1.12] font-extrabold tracking-tight text-on-ink sm:text-5xl lg:text-[54px]">
                Un seul tarif.
                <br />
                Toutes les fonctionnalités.
              </h1>

              <p className="mx-auto mt-6 max-w-2xl text-base leading-[1.65] text-on-ink/80 sm:text-[18px]">
                Pas d’options cachées, pas de jargon. Passez moins de temps
                <br className="hidden sm:inline" /> sur vos devis et plus sur vos chantiers.
              </p>

              <p className="mt-6 text-xs font-medium text-on-ink/75">
                Facturation mensuelle · Sans engagement
              </p>
            </RevealOnScroll>
          </div>
        </section>

        {/* 2. Section Offres en chevauchement sur le Hero (104:12) */}
        <section aria-label="Offres Rudder" className="relative z-10 -mt-32 pb-16 sm:-mt-40 lg:-mt-44 lg:pb-20">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
            <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[minmax(0,810fr)_minmax(0,438fr)]">
              {/* Carte principale — Rudder Pro (104:55) */}
              <RevealOnScroll>
                <article className="rounded-[24px] border-2 border-primary bg-surface p-6 shadow-[0_16px_42px_rgb(23_36_58/0.09)] sm:p-8 lg:p-9">
                  <span className="inline-flex items-center rounded-pill bg-primary/12 px-5 py-1.5 text-[10px] font-bold tracking-[0.12em] text-text uppercase">
                    OFFRE ARTISAN — TOUT INCLUS
                  </span>

                  <h2 className="mt-6 text-[26px] font-extrabold text-text sm:text-[28px]">
                    Rudder Pro
                  </h2>

                  <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
                    <span className="text-5xl leading-[1.1] font-extrabold tracking-tight text-text tabular-nums sm:text-[64px] lg:text-[68px]">
                      19,99 €
                    </span>
                    <span className="text-base font-medium text-secondary sm:text-[17px]">
                      HT / mois
                    </span>
                  </div>

                  <p className="mt-3 text-[13px] text-secondary">
                    Sans engagement — résiliable en 1 clic
                  </p>

                  <Link
                    to="/app/inscription"
                    className="mt-6 inline-flex h-14 w-full items-center justify-center rounded-pill bg-primary px-6 text-center text-sm font-bold text-text shadow-[0_10px_24px_rgb(67_191_162/0.3)] transition-transform hover:-translate-y-0.5 hover:opacity-95"
                  >
                    Démarrer mon essai gratuit (14 jours)
                  </Link>

                  <p className="mt-3.5 text-center text-xs text-secondary">
                    Aucune carte bancaire requise pour essayer.
                  </p>

                  <div className="mt-8 border-t border-border pt-7">
                    <h3 className="text-[15px] font-bold text-text">
                      Tout ce qu’il faut pour piloter votre activité
                    </h3>

                    <ul className="mt-6 grid grid-cols-1 gap-x-8 gap-y-5 sm:grid-cols-2">
                      {FONCTIONNALITES_PRO.map((element) => (
                        <li key={element} className="flex items-start gap-3 text-sm leading-[1.6] text-text">
                          <Check
                            className="mt-1 size-5 shrink-0 text-primary"
                            strokeWidth={2.4}
                            aria-hidden="true"
                          />
                          <span>{element}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </article>
              </RevealOnScroll>

              {/* Colonne droite — Carte Équipes + mention (104:91 & 104:103) */}
              <RevealOnScroll delay={0.12}>
                <article className="rounded-[24px] bg-ink p-7 text-on-ink shadow-[0_16px_40px_rgb(23_36_58/0.14)] sm:p-8 lg:p-9">
                  <p className="text-[10px] font-bold tracking-[0.14em] text-primary uppercase">
                    POUR LES ÉQUIPES
                  </p>

                  <h2 className="mt-5 text-[26px] leading-[1.22] font-extrabold text-on-ink sm:text-[28px]">
                    Vous avez plusieurs
                    <br />
                    salariés ou une équipe ?
                  </h2>

                  <p className="mt-5 text-[15px] leading-[1.7] text-on-ink/80 sm:text-base">
                    Besoin d’un accès multi-utilisateurs pour vos chefs de chantier et votre bureau
                    ? Nous adaptons Rudder à la taille de votre entreprise.
                  </p>

                  <a
                    href="mailto:contact@rudder.app?subject=Rudder%20%C3%89quipe"
                    className="mt-8 inline-flex h-14 w-full items-center justify-center rounded-pill border border-primary px-6 text-sm font-bold text-on-ink transition-colors hover:bg-primary/15"
                  >
                    Nous contacter
                  </a>

                  <div className="my-8 border-t border-on-ink-border" />

                  <div className="rounded-[14px] bg-primary/15 p-5">
                    <Clock className="size-6 text-primary" aria-hidden="true" />
                    <p className="mt-3.5 text-base font-bold text-on-ink">
                      Rentabilisé dès le 1er devis :
                    </p>
                    <p className="mt-1.5 text-sm leading-[1.6] text-on-ink/80">
                      économisez en moyenne 4h d’administratif par semaine.
                    </p>
                  </div>
                </article>

                <p className="mt-6 text-center text-xs font-medium text-secondary">
                  Un tarif clair. Une activité mieux organisée.
                </p>
              </RevealOnScroll>
            </div>
          </div>
        </section>

        {/* 3. Confiance et sécurité (104:13) */}
        <section className="bg-bg pt-4 pb-16 sm:pb-20 lg:pb-24">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
            <RevealOnScroll>
              <p className="text-[11px] font-bold tracking-[0.14em] text-secondary uppercase">
                LA CONFIANCE EST INCLUSE
              </p>
            </RevealOnScroll>

            <RevealStagger
              staggerDelay={0.1}
              className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3"
            >
              {GARANTIES_CONFIANCE.map(({ icone: IconeGarantie, titre, description }) => (
                <RevealItem key={titre}>
                  <article className="h-full rounded-[18px] border border-border bg-bg p-6">
                    <div className="inline-flex size-12 items-center justify-center rounded-[12px] bg-surface text-text shadow-xs">
                      <IconeGarantie className="size-6" strokeWidth={1.8} aria-hidden="true" />
                    </div>
                    <h2 className="mt-6 text-lg font-bold text-text">{titre}</h2>
                    <p className="mt-3 text-sm leading-[1.7] text-secondary">{description}</p>
                  </article>
                </RevealItem>
              ))}
            </RevealStagger>
          </div>
        </section>

        {/* 4. FAQ abonnement (104:14) */}
        <section id="faq-abonnement" className="bg-surface py-16 sm:py-20 lg:py-24">
          <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,0.82fr)_minmax(0,1.18fr)] lg:gap-16">
              <RevealOnScroll>
                <p className="text-[11px] font-bold tracking-[0.14em] text-secondary uppercase">
                  L’ABONNEMENT, EN TOUTE CLARTÉ
                </p>
                <h2 className="mt-4 text-3xl leading-[1.2] font-extrabold tracking-tight text-text sm:text-[36px]">
                  Questions fréquentes
                  <br />
                  sur l’abonnement
                </h2>
                <p className="mt-5 text-base leading-[1.7] text-secondary">
                  Vous hésitez encore ?
                  <br />
                  Voici de quoi prendre votre décision.
                </p>
              </RevealOnScroll>

              <RevealOnScroll delay={0.1}>
                <div className="divide-y divide-border border-b border-border">
                  {QUESTIONS_ABONNEMENT.map((item) => {
                    const estOuvert = questionOuverte === item.id
                    const panneauId = `faq-abo-${item.id}`
                    return (
                      <div key={item.id}>
                        <button
                          type="button"
                          onClick={() => basculerQuestion(item.id)}
                          aria-expanded={estOuvert}
                          aria-controls={panneauId}
                          className="flex w-full cursor-pointer items-center justify-between gap-4 py-6 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus"
                        >
                          <span className="text-[15px] font-bold text-text">{item.question}</span>
                          <motion.span
                            animate={{ rotate: estOuvert ? 45 : 0 }}
                            transition={{ duration: reduireAnimations ? 0 : 0.2 }}
                            className="inline-flex size-8 shrink-0 items-center justify-center text-text"
                            aria-hidden="true"
                          >
                            <Plus className="size-5" />
                          </motion.span>
                        </button>

                        <AnimatePresence initial={false}>
                          {estOuvert && (
                            <motion.div
                              id={panneauId}
                              role="region"
                              initial={reduireAnimations ? undefined : { height: 0, opacity: 0 }}
                              animate={reduireAnimations ? undefined : { height: 'auto', opacity: 1 }}
                              exit={reduireAnimations ? undefined : { height: 0, opacity: 0 }}
                              transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                              className="overflow-hidden"
                            >
                              <p className="pb-6 pr-8 text-sm leading-relaxed text-secondary">
                                {item.reponse}
                              </p>
                            </motion.div>
                          )}
                        </AnimatePresence>
                      </div>
                    )
                  })}
                </div>
              </RevealOnScroll>
            </div>
          </div>
        </section>

        {/* 5. Dernier appel à l'action (104:15) */}
        <section className="bg-ink py-16 text-on-ink sm:py-20 lg:py-24">
          <div className="mx-auto max-w-[960px] px-5 text-center sm:px-8">
            <RevealOnScroll>
              <p className="text-[10px] font-bold tracking-[0.16em] text-primary uppercase">
                14 JOURS POUR CHANGER VOTRE QUOTIDIEN
              </p>
              <h2 className="mt-4 text-3xl leading-[1.2] font-extrabold tracking-tight text-on-ink sm:text-[42px]">
                Prêt à chiffrer vos chantiers à la voix ?
              </h2>
              <p className="mx-auto mt-4 max-w-2xl text-base text-on-ink/80 sm:text-[17px]">
                Essayez Rudder Pro gratuitement. Votre prochain devis commence par vos mots.
              </p>

              <div className="mt-8 flex justify-center">
                <Link
                  to="/app/inscription"
                  className="inline-flex h-14 items-center justify-center gap-2 rounded-pill bg-primary px-9 text-sm font-bold text-text shadow-[0_12px_30px_rgb(67_191_162/0.35)] transition-transform hover:-translate-y-0.5 hover:opacity-95"
                >
                  <span>Créer mon compte gratuitement</span>
                  <ArrowRight className="size-4" aria-hidden="true" />
                </Link>
              </div>

              <p className="mt-5 text-xs text-on-ink/75">
                14 jours offerts · Aucune carte bancaire requise
              </p>
            </RevealOnScroll>
          </div>
        </section>
      </main>

      <MarketingFooter />
    </div>
  )
}
