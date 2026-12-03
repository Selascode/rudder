import { Plus } from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { RevealOnScroll } from './RevealOnScroll'

interface QuestionFaq {
  id: string
  question: string
  reponse: string
}

const QUESTIONS_FAQ: readonly QuestionFaq[] = [
  {
    id: 'metier',
    question: 'Rudder est-il adapté à mon métier ?',
    reponse:
      'Oui. Rudder est pensé pour les artisans du bâtiment, les indépendants et les petites entreprises (plomberie, électricité, carrelage, peinture, maçonnerie, rénovation). Vous parlez avec vos mots métier, Rudder s’adapte à votre catalogue et à vos habitudes.',
  },
  {
    id: 'technologie',
    question: 'Dois-je être à l’aise avec la technologie ?',
    reponse:
      'Pas du tout. Si vous savez envoyer un message vocal sur votre téléphone, vous savez utiliser Rudder. L’interface est volontairement épurée, sans menus cachés ni jargon technique.',
  },
  {
    id: 'modifier',
    question: 'Puis-je modifier un devis généré ?',
    reponse:
      'Toujours. Rudder prépare la structure, les quantités et les libellés à partir de votre dictée, puis vous relisez et ajustez librement chaque ligne, tarif ou mention avant de valider et d’envoyer.',
  },
  {
    id: 'mobile-web',
    question: 'Puis-je travailler sur mobile et sur ordinateur ?',
    reponse:
      'Oui. Dictez votre chantier sur le terrain depuis votre smartphone, et retrouvez instantanément votre devis, vos fiches clients et votre suivi sur votre ordinateur au bureau.',
  },
  {
    id: 'essai-tarifs',
    question: 'Comment essayer Rudder et découvrir les tarifs ?',
    reponse:
      'Vous pouvez créer un compte gratuitement en quelques minutes, sans carte bancaire, pour tester la création de vos premiers devis vocaux et découvrir nos offres adaptées à votre activité.',
  },
]

/** Section FAQ avec accordéon interactif accessible et animé. */
export function FaqSection() {
  const [ouvertId, setOuvertId] = useState<string | null>(QUESTIONS_FAQ[0]?.id ?? null)
  const reduireAnimations = useReducedMotion()

  const basculer = (id: string) => {
    setOuvertId((courant) => (courant === id ? null : id))
  }

  return (
    <section id="faq" className="bg-surface py-16 sm:py-20 lg:py-24">
      <div className="mx-auto max-w-[1280px] px-5 sm:px-8 lg:px-10">
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:gap-16">
          {/* Colonne gauche */}
          <RevealOnScroll className="lg:sticky lg:top-28 lg:self-start">
            <p className="text-[11px] font-bold tracking-[0.14em] text-accent uppercase">
              ON RÉPOND À VOS QUESTIONS
            </p>
            <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-text sm:text-4xl lg:text-[46px] lg:leading-[1.14]">
              Avant de
              <br />
              vous lancer
            </h2>
            <p className="mt-5 text-base leading-relaxed text-secondary sm:text-[17px]">
              L’essentiel pour prendre le bon départ avec Rudder.
            </p>
            <p className="mt-8 text-[13px] font-semibold leading-relaxed text-accent">
              Simple à prendre en main.
              <br />
              Encore plus simple à adopter.
            </p>
          </RevealOnScroll>

          {/* Colonne droite : accordéon */}
          <RevealOnScroll delay={0.1}>
            <div className="divide-y divide-border border-t border-b border-border">
              {QUESTIONS_FAQ.map((item) => {
                const estOuvert = ouvertId === item.id
                const panneauId = `faq-reponse-${item.id}`
                return (
                  <div key={item.id}>
                    <button
                      type="button"
                      onClick={() => basculer(item.id)}
                      aria-expanded={estOuvert}
                      aria-controls={panneauId}
                      className="flex w-full cursor-pointer items-center justify-between gap-4 py-6 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus"
                    >
                      <span className="text-[15px] font-bold text-text sm:text-base">
                        {item.question}
                      </span>
                      <motion.span
                        animate={{ rotate: estOuvert ? 45 : 0 }}
                        transition={{ duration: reduireAnimations ? 0 : 0.2 }}
                        className="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-accent"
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
                          transition={{ duration: 0.26, ease: [0.22, 1, 0.36, 1] }}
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
  )
}
