import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { Icone } from '../ui/Icone'

/**
 * Extrait audio et transcription de la dictée d'origine (US-13, E10 bis 1 et 2).
 * L'audio est servi par GET /demandes/{id}/audio sous session ; s'il a été purgé (RGPD 7 j),
 * la transcription ou un message clair s'affiche à la place.
 */
export function ExtraitDictee({
  demandeId,
  texte,
  audioDisponible,
  libelle,
}: {
  demandeId: string
  texte: string | null
  audioDisponible: boolean
  libelle: string
}) {
  const [urlAudio, setUrlAudio] = useState<string | null>(null)
  const [chargement, setChargement] = useState(false)
  const [erreurAudio, setErreurAudio] = useState(false)

  useEffect(() => {
    return () => {
      if (urlAudio) URL.revokeObjectURL(urlAudio)
    }
  }, [urlAudio])

  const chargerAudio = async () => {
    if (urlAudio || chargement) return
    setChargement(true)
    setErreurAudio(false)
    try {
      const { data } = await api.GET('/demandes/{demande_id}/audio', {
        params: { path: { demande_id: demandeId } },
        parseAs: 'blob',
      })
      if (!data) {
        setErreurAudio(true)
      } else {
        setUrlAudio(URL.createObjectURL(data))
      }
    } catch {
      setErreurAudio(true)
    } finally {
      setChargement(false)
    }
  }

  return (
    <div className="flex flex-col gap-2 rounded-field border border-border bg-bg p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-libelle font-bold text-text">
          <Icone nom="lecture" className="size-4 text-accent" />
          {libelle}
        </span>
        {audioDisponible && !urlAudio && (
          <button
            type="button"
            disabled={chargement}
            onClick={() => void chargerAudio()}
            className="inline-flex h-9 items-center rounded-pill border border-border-control bg-surface px-3 text-meta font-bold text-accent"
          >
            {chargement ? 'Chargement…' : 'Écouter l’audio'}
          </button>
        )}
      </div>
      {urlAudio && (
        // eslint-disable-next-line jsx-a11y/media-has-caption -- dictée de l'artisan, sa transcription est affichée à côté
        <audio controls src={urlAudio} className="h-10 w-full">
          Votre navigateur ne prend pas en charge la lecture audio.
        </audio>
      )}
      {erreurAudio && <p className="text-meta text-secondary">Audio indisponible ou déjà purgé.</p>}
      {texte ? (
        <p className="text-meta whitespace-pre-wrap text-label">« {texte} »</p>
      ) : (
        !audioDisponible && <p className="text-meta text-secondary">Extrait effacé après 7 jours (RGPD).</p>
      )}
    </div>
  )
}
