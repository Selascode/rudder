import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { EnTeteDevis, GabaritDevis } from '../../m5/pages/commun'
import type { Devis } from '../../m5/devis'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { cx } from '../../ui/classes'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { estEnvoyable } from '../envoi'
import { useApercuDevis, usePdfDevis } from '../requetes'

/** Largeur A4 à 96 ppp : le gabarit du PDF est mis en page pour cette largeur, puis réduit. */
const LARGEUR_A4 = 794

/**
 * Mêmes restrictions que l'en-tête CSP du serveur, qui ne s'applique pas à un `srcdoc` :
 * aucune ressource hors `data:`, aucun script.
 */
const CSP = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'">`
export const avecCsp = (html: string): string => (html.includes('<head>') ? html.replace('<head>', `<head>${CSP}`) : `${CSP}${html}`)

/**
 * Page du devis réduite à la largeur de l'écran. Iframe `sandbox` sans `allow-scripts` :
 * aucun script ne s'y exécute ; `allow-same-origin` sert seulement à lire la hauteur.
 */
function Feuillet({ html, titre }: { html: string; titre: string }) {
  const cadre = useRef<HTMLDivElement>(null)
  const iframe = useRef<HTMLIFrameElement>(null)
  const [largeur, setLargeur] = useState(0)
  const [hauteur, setHauteur] = useState(1123) // A4 en attendant la mesure

  useLayoutEffect(() => {
    const element = cadre.current
    if (!element) return
    const mesurer = () => setLargeur(element.clientWidth)
    mesurer()
    if (typeof ResizeObserver === 'undefined') return
    const observateur = new ResizeObserver(mesurer)
    observateur.observe(element)
    return () => observateur.disconnect()
  }, [])

  const echelle = largeur > 0 ? Math.min(1, largeur / LARGEUR_A4) : 1
  const mesurerContenu = () => {
    const doc = iframe.current?.contentDocument
    // Hauteur du contenu (pas celle de la fenêtre de l'iframe, qui fausserait scrollHeight).
    if (doc) setHauteur(doc.documentElement.offsetHeight)
  }

  return (
    <div ref={cadre} className="overflow-hidden rounded-card border border-border bg-surface shadow-[0_8px_24px_rgb(23_36_58/0.08)]" style={{ height: Math.ceil(hauteur * echelle) }}>
      <iframe
        ref={iframe}
        title={titre}
        sandbox="allow-same-origin"
        srcDoc={avecCsp(html)}
        onLoad={mesurerContenu}
        // transform plutôt que zoom : à cette taille, zoom remet le texte en page avec des
        // espacements irréguliers (vérifié dans Chromium), la réduction reste plus lisible.
        className="block origin-top-left border-0"
        style={{ width: LARGEUR_A4, height: hauteur, transform: `scale(${echelle})` }}
      />
    </div>
  )
}

/** « PDF complet » : lien réel vers le PDF déjà chargé (pas de fenêtre bloquée par le navigateur). */
function LienPdf({ devis, className }: { devis: Devis; className?: string }) {
  const pdf = usePdfDevis(devis.id)
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    if (!pdf.data) return
    const objet = URL.createObjectURL(pdf.data)
    setUrl(objet)
    return () => URL.revokeObjectURL(objet)
  }, [pdf.data])

  const classes = cx(
    'inline-flex h-14 items-center justify-center gap-2 rounded-cta border-[1.5px] border-text bg-surface px-3 text-cta font-bold text-text',
    'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
    className,
  )
  if (!url) {
    return (
      <Bouton variante="secondaire" className={cx('px-3! text-cta!', className)} disabled aria-busy={pdf.isPending || undefined} title={pdf.error?.message}>
        <Icone nom="oeil" className="size-5 text-text" />
        PDF complet
      </Bouton>
    )
  }
  return (
    <a href={url} target="_blank" rel="noopener" className={classes}>
      <Icone nom="oeil" className="size-5 text-text" />
      PDF complet
    </a>
  )
}

function Contenu({ devis }: { devis: Devis }) {
  const navigate = useNavigate()
  const apercu = useApercuDevis(devis.id)
  const envoyable = estEnvoyable(devis)
  return (
    <>
      <EnTeteDevis devis={devis} retour={`/devis/${devis.id}`} />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <h1 className="text-ecran leading-tight font-extrabold">Aperçu du devis</h1>
        {apercu.isPending && <Chargement libelle="Préparation de l’aperçu…" />}
        {apercu.isError && <EchecChargement message={apercu.error.message} onReessayer={() => void apercu.refetch()} />}
        {apercu.data !== undefined && <Feuillet html={apercu.data} titre={`Aperçu du devis ${devis.numero ?? ''}`.trim()} />}
      </main>
      <BarreActions>
        <LienPdf devis={devis} className={envoyable ? 'shrink-0' : 'flex-1'} />
        {envoyable && (
          // Libellés de la maquette en 16 px : les deux boutons tiennent sur une ligne à 390 px.
          <Bouton className="min-w-0 flex-1 px-3! text-cta! whitespace-nowrap" onClick={() => navigate(`/devis/${devis.id}/envoyer`)}>
            <Icone nom="navigation" className="size-5 text-text" />
            Envoyer le devis
          </Bouton>
        )}
      </BarreActions>
    </>
  )
}

/**
 * E12 — Aperçu du devis (US-29, US-31, US-44) : le gabarit du PDF figé, sans le télécharger.
 * Un devis encore en brouillon n'a pas d'aperçu : retour à sa révision.
 */
export function ApercuDevis() {
  return <GabaritDevis retour={(id) => `/devis/${id}`} contenu={(d) => (d.numero ? <Contenu key={d.id} devis={d} /> : <Navigate to={`/devis/${d.id}`} replace />)} />
}
