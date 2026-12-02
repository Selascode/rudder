import { Alerte } from './Alerte'
import { Bouton } from './Bouton'

/** État de chargement visible et annoncé (jamais d'écran blanc pendant une requête). */
export function Chargement({ libelle = 'Chargement…' }: { libelle?: string }) {
  return (
    <p role="status" className="py-6 text-center text-corps font-medium text-secondary">
      {libelle}
    </p>
  )
}

/** Échec d'une requête : message lisible et « Réessayer » (zone tactile de 56 px). */
export function EchecChargement({ message, onReessayer }: { message: string; onReessayer: () => void }) {
  return (
    <div className="flex flex-col gap-3">
      <Alerte ton="erreur">{message}</Alerte>
      <Bouton variante="secondaire" onClick={onReessayer}>
        Réessayer
      </Bouton>
    </div>
  )
}
