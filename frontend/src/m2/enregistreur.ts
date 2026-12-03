import { useCallback, useEffect, useRef, useState } from 'react'

/** Durée maximale d'un message (backend : `DUREE_MAX_SECONDES`, 15 min). */
export const DUREE_MAX_SECONDES = 15 * 60
/** Barres de l'onde sonore affichées (niveaux réels du micro, jamais simulés). */
const NB_NIVEAUX = 28

export type EtatEnregistreur = 'repos' | 'demarrage' | 'enregistrement' | 'pause' | 'termine' | 'erreur'

export interface Enregistrement {
  audio: Blob
  duree_secondes: number
}

/** Formats produits par les navigateurs, par ordre de préférence (WebM Chrome, MP4 Safari, Ogg Firefox). */
const FORMATS = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']

export const enregistrementPossible = () =>
  typeof navigator !== 'undefined' && typeof navigator.mediaDevices?.getUserMedia === 'function' && typeof MediaRecorder !== 'undefined'

function formatPrefere(): string | undefined {
  return FORMATS.find((f) => typeof MediaRecorder.isTypeSupported === 'function' && MediaRecorder.isTypeSupported(f))
}

function messageErreurMicro(erreur: unknown): string {
  const nom = erreur instanceof DOMException ? erreur.name : ''
  if (nom === 'NotAllowedError' || nom === 'SecurityError') return 'Accès au micro refusé. Autorisez-le dans les réglages du navigateur, ou passez à l’écrit.'
  if (nom === 'NotFoundError') return 'Aucun micro détecté sur cet appareil. Passez à l’écrit.'
  return 'Le micro n’a pas pu démarrer. Réessayez ou passez à l’écrit.'
}

/** « 00:42 » */
export const minutage = (secondes: number) => `${String(Math.floor(secondes / 60)).padStart(2, '0')}:${String(secondes % 60).padStart(2, '0')}`

/**
 * Enregistrement au micro (US-08) : démarrer, pause, reprise, arrêt (automatique à 15 min),
 * recommencer. L'audio n'est jamais envoyé d'ici : l'écran le confie à la file locale.
 */
export function useEnregistreur() {
  const [etat, setEtat] = useState<EtatEnregistreur>('repos')
  const [secondes, setSecondes] = useState(0)
  const [niveaux, setNiveaux] = useState<number[]>([])
  const [resultat, setResultat] = useState<Enregistrement | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  const recorder = useRef<MediaRecorder | null>(null)
  const flux = useRef<MediaStream | null>(null)
  const morceaux = useRef<Blob[]>([])
  const minuteur = useRef<number | null>(null)
  const contexteAudio = useRef<AudioContext | null>(null)
  const animation = useRef<number | null>(null)
  const secondesRef = useRef(0)
  const surFin = useRef<((e: Enregistrement) => void) | null>(null)

  const liberer = useCallback(() => {
    if (minuteur.current !== null) window.clearInterval(minuteur.current)
    if (animation.current !== null) cancelAnimationFrame(animation.current)
    minuteur.current = null
    animation.current = null
    flux.current?.getTracks().forEach((piste) => piste.stop())
    flux.current = null
    void contexteAudio.current?.close().catch(() => undefined)
    contexteAudio.current = null
  }, [])

  useEffect(() => liberer, [liberer])

  const arreter = useCallback((ensuite?: (e: Enregistrement) => void) => {
    surFin.current = ensuite ?? null
    if (recorder.current && recorder.current.state !== 'inactive') recorder.current.stop()
  }, [])

  const lancerMinuteur = useCallback(() => {
    minuteur.current = window.setInterval(() => {
      secondesRef.current += 1
      setSecondes(secondesRef.current)
      if (secondesRef.current >= DUREE_MAX_SECONDES) arreter()
    }, 1000)
  }, [arreter])

  /** Niveaux réels du micro (AnalyserNode), si le navigateur le permet ; sinon pas d'onde. */
  const suivreNiveaux = useCallback((stream: MediaStream) => {
    if (typeof AudioContext === 'undefined') return
    const contexte = new AudioContext()
    const analyseur = contexte.createAnalyser()
    analyseur.fftSize = 512
    contexte.createMediaStreamSource(stream).connect(analyseur)
    contexteAudio.current = contexte
    const echantillons = new Uint8Array(analyseur.fftSize)
    let derniere = 0
    const boucle = (instant: number) => {
      if (instant - derniere > 90 && recorder.current?.state === 'recording') {
        derniere = instant
        analyseur.getByteTimeDomainData(echantillons)
        let somme = 0
        for (const v of echantillons) somme += ((v - 128) / 128) ** 2
        const niveau = Math.min(1, Math.sqrt(somme / echantillons.length) * 4)
        setNiveaux((n) => [...n, niveau].slice(-NB_NIVEAUX))
      }
      animation.current = requestAnimationFrame(boucle)
    }
    animation.current = requestAnimationFrame(boucle)
  }, [])

  const demarrer = useCallback(async () => {
    if (!enregistrementPossible()) {
      setErreur('Ce navigateur ne permet pas d’enregistrer. Passez à l’écrit.')
      setEtat('erreur')
      return
    }
    setEtat('demarrage')
    setErreur(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const format = formatPrefere()
      const mr = format ? new MediaRecorder(stream, { mimeType: format }) : new MediaRecorder(stream)
      flux.current = stream
      recorder.current = mr
      morceaux.current = []
      secondesRef.current = 0
      setSecondes(0)
      setNiveaux([])
      setResultat(null)
      mr.ondataavailable = (e) => {
        if (e.data.size > 0) morceaux.current.push(e.data)
      }
      mr.onstop = () => {
        liberer()
        const enregistrement = {
          audio: new Blob(morceaux.current, { type: mr.mimeType || format || 'audio/webm' }),
          duree_secondes: Math.max(1, secondesRef.current),
        }
        setResultat(enregistrement)
        setEtat('termine')
        surFin.current?.(enregistrement)
        surFin.current = null
      }
      mr.start(1000)
      lancerMinuteur()
      suivreNiveaux(stream)
      setEtat('enregistrement')
    } catch (e) {
      liberer()
      setErreur(messageErreurMicro(e))
      setEtat('erreur')
    }
  }, [lancerMinuteur, liberer, suivreNiveaux])

  const basculerPause = useCallback(() => {
    const mr = recorder.current
    if (!mr) return
    if (mr.state === 'recording') {
      mr.pause()
      if (minuteur.current !== null) window.clearInterval(minuteur.current)
      minuteur.current = null
      setEtat('pause')
    } else if (mr.state === 'paused') {
      mr.resume()
      lancerMinuteur()
      setEtat('enregistrement')
    }
  }, [lancerMinuteur])

  const recommencer = useCallback(() => {
    surFin.current = null
    const mr = recorder.current
    recorder.current = null
    if (mr && mr.state !== 'inactive') {
      mr.onstop = null
      mr.stop()
    }
    liberer()
    morceaux.current = []
    secondesRef.current = 0
    setSecondes(0)
    setNiveaux([])
    setResultat(null)
    setErreur(null)
    setEtat('repos')
  }, [liberer])

  return { etat, secondes, niveaux, resultat, erreur, demarrer, basculerPause, arreter, recommencer }
}
