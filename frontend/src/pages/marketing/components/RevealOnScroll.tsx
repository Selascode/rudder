import { motion, useReducedMotion, type Variants } from 'motion/react'
import type { ReactNode } from 'react'

interface RevealOnScrollProps {
  children: ReactNode
  className?: string
  delay?: number
  y?: number
}

const EASE_OUT = [0.22, 1, 0.36, 1] as const

/**
 * Révélation fluide au scroll pour les sections et blocs marketing.
 * Respecte automatiquement `prefers-reduced-motion`.
 */
export function RevealOnScroll({ children, className, delay = 0, y = 24 }: RevealOnScrollProps) {
  const reduireAnimations = useReducedMotion()

  if (reduireAnimations) {
    return <div className={className}>{children}</div>
  }

  return (
    <motion.div
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.2 }}
      transition={{ duration: 0.55, delay, ease: EASE_OUT }}
      className={className}
    >
      {children}
    </motion.div>
  )
}

interface RevealStaggerProps {
  children: ReactNode
  className?: string
  staggerDelay?: number
}

const conteneurVariantes = (staggerDelay: number): Variants => ({
  hidden: {},
  visible: {
    transition: {
      staggerChildren: staggerDelay,
    },
  },
})

const elementVariantes: Variants = {
  hidden: { opacity: 0, y: 24 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.5, ease: EASE_OUT },
  },
}

/** Conteneur en cascade (`staggerChildren`) pour cartes et listes. */
export function RevealStagger({ children, className, staggerDelay = 0.1 }: RevealStaggerProps) {
  const reduireAnimations = useReducedMotion()

  if (reduireAnimations) {
    return <div className={className}>{children}</div>
  }

  return (
    <motion.div
      variants={conteneurVariantes(staggerDelay)}
      initial="hidden"
      whileInView="visible"
      viewport={{ once: true, amount: 0.2 }}
      className={className}
    >
      {children}
    </motion.div>
  )
}

/** Élément enfant d'un `<RevealStagger>`. */
export function RevealItem({ children, className }: { children: ReactNode; className?: string }) {
  const reduireAnimations = useReducedMotion()

  if (reduireAnimations) {
    return <div className={className}>{children}</div>
  }

  return (
    <motion.div variants={elementVariantes} className={className}>
      {children}
    </motion.div>
  )
}
