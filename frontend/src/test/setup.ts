import '@testing-library/jest-dom/vitest'
// IndexedDB en mémoire (file locale des dictées, Dexie) : jsdom n'en fournit pas.
import 'fake-indexeddb/auto'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// fake-indexeddb clone les valeurs avec le `structuredClone` de Node, qui ne connaît pas le Blob
// de jsdom (l'audio d'une dictée en ressortirait vide). Un navigateur conserve les Blobs ; on
// fait de même : un Blob est immuable, le partager équivaut à le cloner.
const cloneNatif = globalThis.structuredClone
const estObjetSimple = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && Object.getPrototypeOf(v) === Object.prototype
function cloneAvecBlobs(valeur: unknown, options?: StructuredSerializeOptions): unknown {
  if (valeur instanceof Blob) return valeur
  if (estObjetSimple(valeur)) return Object.fromEntries(Object.entries(valeur).map(([cle, v]) => [cle, cloneAvecBlobs(v, options)]))
  return cloneNatif(valeur, options)
}
// La signature générique de `structuredClone` (T -> T) n'est pas exprimable sans assertion :
// `cloneAvecBlobs` rend bien une valeur de même forme que celle reçue.
globalThis.structuredClone = cloneAvecBlobs as typeof structuredClone

if (typeof globalThis.IntersectionObserver === 'undefined') {
  class IntersectionObserverMock implements IntersectionObserver {
    readonly root: Element | Document | null = null
    readonly rootMargin = '0px'
    readonly thresholds: ReadonlyArray<number> = [0]
    disconnect() {}
    observe() {}
    takeRecords(): IntersectionObserverEntry[] {
      return []
    }
    unobserve() {}
  }
  globalThis.IntersectionObserver = IntersectionObserverMock
}

afterEach(() => cleanup())
