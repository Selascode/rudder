import { useId, useState } from 'react'
import { FenetreFlottante } from './FenetreFlottante'
import { Icone } from './Icone'

export interface DestinationItineraire {
  libelle: string
  adresse: string
}

export const SERVICES_ITINERAIRE = [
  {
    id: 'google-maps',
    nom: 'Google Maps',
    description: 'Ouvrir dans Google Maps',
    url: (adresse: string) => `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(adresse)}`,
  },
  {
    id: 'apple-plans',
    nom: 'Apple Plans',
    description: 'Ouvrir dans Plans (iOS / macOS)',
    url: (adresse: string) => `https://maps.apple.com/?daddr=${encodeURIComponent(adresse)}`,
  },
  {
    id: 'waze',
    nom: 'Waze',
    description: 'Lancer la navigation Waze',
    url: (adresse: string) => `https://waze.com/ul?q=${encodeURIComponent(adresse)}&navigate=yes`,
  },
] as const

/**
 * Fenêtre de choix du service de navigation (Google Maps, Apple Plans, Waze),
 * avec sélecteur d'adresse si le client possède plusieurs chantiers.
 */
export function FenetreItineraire({
  destinations,
  onFermer,
}: {
  destinations: DestinationItineraire[]
  onFermer: () => void
}) {
  const id = useId()
  const [index, setIndex] = useState(0)
  const cible = destinations[index] ?? destinations[0]
  if (!cible) return null

  return (
    <FenetreFlottante id={id} titre="Itinéraire" onFermer={onFermer}>
      <div className="flex flex-col gap-4">
        {destinations.length > 1 ? (
          <div className="flex flex-col gap-1.5">
            <p className="text-libelle font-semibold text-label">Destination</p>
            <div className="flex flex-col gap-1.5">
              {destinations.map((d, i) => (
                <button
                  key={`${d.libelle}-${d.adresse}`}
                  type="button"
                  aria-pressed={i === index}
                  onClick={() => setIndex(i)}
                  className={`flex flex-col items-start rounded-field border p-3 text-left ${
                    i === index ? 'border-accent bg-primary-soft' : 'border-border bg-surface'
                  }`}
                >
                  <span className="text-corps font-bold text-text">{d.libelle}</span>
                  <span className="text-meta text-secondary">{d.adresse}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="rounded-field border border-border bg-bg p-3">
            <p className="text-meta font-semibold text-label">{cible.libelle}</p>
            <p className="text-corps font-medium text-text">{cible.adresse}</p>
          </div>
        )}

        <div className="flex flex-col gap-2">
          <p className="text-libelle font-semibold text-label">Choisir une application</p>
          <ul className="flex flex-col gap-2">
            {SERVICES_ITINERAIRE.map((service) => (
              <li key={service.id}>
                <a
                  href={service.url(cible.adresse)}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={onFermer}
                  className="flex min-h-14 items-center gap-3 rounded-cta border-[1.5px] border-border-control bg-surface px-4 py-2.5 text-text focus-visible:outline-2 focus-visible:outline-border-focus"
                >
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
                    <Icone nom="navigation" className="size-5 text-accent" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-corps font-bold">{service.nom}</span>
                    <span className="block text-meta text-secondary">{service.description}</span>
                  </span>
                  <Icone nom="ouvrir" className="size-4 shrink-0 text-secondary" />
                </a>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </FenetreFlottante>
  )
}
