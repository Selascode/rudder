import { useEffect, useRef, useState } from 'react'

export interface SignatureCanvasProps {
  onChange: (dataUrl: string | null) => void
  hauteur?: number
}

/**
 * Zone de tracé tactile (doigt sur mobile) et souris / stylet (Pointer Events) pour la
 * signature électronique simple (SES eIDAS, US-38).
 */
export function SignatureCanvas({ onChange, hauteur = 180 }: SignatureCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const dessinEnCours = useRef(false)
  const aTrace = useRef(false)
  const [vide, setVide] = useState(true)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ratio = typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1
    const largeur = canvas.clientWidth || 360
    canvas.width = Math.round(largeur * ratio)
    canvas.height = Math.round(hauteur * ratio)
    const ctx = canvas.getContext('2d')
    if (ctx) {
      ctx.scale(ratio, ratio)
      ctx.lineWidth = 2.5
      ctx.lineCap = 'round'
      ctx.lineJoin = 'round'
      ctx.strokeStyle = '#17243A'
    }
  }, [hauteur])

  function coordonnees(e: React.PointerEvent<HTMLCanvasElement>): { x: number; y: number } {
    const rect = e.currentTarget.getBoundingClientRect()
    return {
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
    }
  }

  function debutTrace(e: React.PointerEvent<HTMLCanvasElement>) {
    e.currentTarget.setPointerCapture?.(e.pointerId)
    const ctx = canvasRef.current?.getContext('2d')
    if (!ctx) return
    const { x, y } = coordonnees(e)
    dessinEnCours.current = true
    aTrace.current = true
    ctx.beginPath()
    ctx.moveTo(x, y)
    // Trace un point immédiat si l'utilisateur appuie sans glisser.
    ctx.lineTo(x + 0.01, y + 0.01)
    ctx.stroke()
    setVide(false)
  }

  function mouvementTrace(e: React.PointerEvent<HTMLCanvasElement>) {
    if (!dessinEnCours.current) return
    const ctx = canvasRef.current?.getContext('2d')
    if (!ctx) return
    const { x, y } = coordonnees(e)
    ctx.lineTo(x, y)
    ctx.stroke()
  }

  function finTrace() {
    if (!dessinEnCours.current) return
    dessinEnCours.current = false
    const canvas = canvasRef.current
    if (!canvas || !aTrace.current) return
    onChange(canvas.toDataURL('image/png'))
  }

  function effacer() {
    const canvas = canvasRef.current
    const ctx = canvas?.getContext('2d')
    if (canvas && ctx) {
      ctx.clearRect(0, 0, canvas.width, canvas.height)
    }
    dessinEnCours.current = false
    aTrace.current = false
    setVide(true)
    onChange(null)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-libelle font-semibold text-text">Votre signature (au doigt ou à la souris)</span>
        {!vide && (
          <button
            type="button"
            onClick={effacer}
            className="text-meta font-bold text-accent underline focus-visible:outline-2 focus-visible:outline-border-focus"
          >
            Effacer
          </button>
        )}
      </div>
      <div className="relative overflow-hidden rounded-field border-[1.5px] border-border-control bg-surface">
        <canvas
          ref={canvasRef}
          aria-label="Zone de signature"
          style={{ height: `${hauteur}px`, touchAction: 'none' }}
          className="block w-full cursor-crosshair select-none"
          onPointerDown={debutTrace}
          onPointerMove={mouvementTrace}
          onPointerUp={finTrace}
          onPointerCancel={finTrace}
        />
        {vide && (
          <p className="pointer-events-none absolute inset-0 flex items-center justify-center text-meta text-secondary">
            Signez ici dans le cadre
          </p>
        )}
      </div>
    </div>
  )
}
