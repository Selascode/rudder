import { type ChangeEvent, useId, useState } from 'react'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { cx } from '../../ui/classes'
import { Icone } from '../../ui/Icone'
import { refusLogo, useApercuLogo, useDeposerLogo, useRetirerLogo } from '../requetes'

const ACCEPTES = 'image/png,image/jpeg'
const FOCUS = 'has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-border-focus'

/**
 * E03 — « Ajouter votre logo » (US-04, facultatif). Sans logo, toute la carte ouvre le choix
 * du fichier ; avec un logo : aperçu, « Remplacer » et « Retirer ». Taille et type sont
 * contrôlés ici pour un retour immédiat ; l'API refait les contrôles sur le contenu et
 * réencode l'image (DEC-034).
 */
export function CarteLogo({ cle }: { cle: string | null }) {
  const idChamp = useId()
  const deposer = useDeposerLogo()
  const retirer = useRetirerLogo()
  const apercu = useApercuLogo(cle)
  const [erreur, setErreur] = useState<string | null>(null)
  const enCours = deposer.isPending || retirer.isPending

  const choisir = (e: ChangeEvent<HTMLInputElement>) => {
    const fichier = e.target.files?.[0]
    e.target.value = '' // rechoisir le même fichier redéclenche `change`
    if (!fichier) return
    const refus = refusLogo(fichier)
    setErreur(refus)
    if (!refus) deposer.mutate(fichier, { onError: (echec) => setErreur(messageErreur(echec.erreur)) })
  }

  const champ = <input id={idChamp} type="file" accept={ACCEPTES} className="sr-only" disabled={enCours} onChange={choisir} />

  return (
    <div className="flex flex-col gap-2" aria-busy={enCours}>
      {cle === null ? (
        <label
          htmlFor={idChamp}
          className={cx(
            'flex min-h-16 cursor-pointer items-center gap-4 rounded-card border border-border bg-surface p-4 shadow-[0_2px_8px_rgb(23_36_58/0.04)]',
            FOCUS,
            enCours && 'cursor-wait opacity-70',
          )}
        >
          {champ}
          <span className="flex size-14 shrink-0 items-center justify-center rounded-[14px] border-[1.5px] border-dashed border-primary bg-primary-soft">
            <Icone nom="plus" className="size-6 text-accent" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-corps font-bold">{deposer.isPending ? 'Envoi du logo…' : 'Ajouter votre logo'}</span>
            <span className="block text-meta text-secondary">PNG ou JPG, 2 Mo max · facultatif</span>
          </span>
        </label>
      ) : (
        <section aria-label="Logo de l’entreprise" className="flex flex-col gap-3 rounded-card border border-border bg-surface p-4 shadow-[0_2px_8px_rgb(23_36_58/0.04)]">
          <div className="flex items-center gap-4">
            <span className="flex size-14 shrink-0 items-center justify-center overflow-hidden rounded-[14px] border border-border bg-surface">
              {apercu.data ? (
                <img src={apercu.data} alt="Logo de l’entreprise" className="size-full object-contain" />
              ) : (
                <Icone nom={apercu.isError ? 'interdit' : 'horloge'} className="size-5 text-secondary" />
              )}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-corps font-bold">{deposer.isPending ? 'Envoi du logo…' : 'Votre logo'}</span>
              <span className="block text-meta text-secondary">
                {apercu.isError ? 'Aperçu indisponible pour le moment' : 'Il figurera sur vos devis.'}
              </span>
            </span>
          </div>
          <div className="flex gap-2">
            <label
              htmlFor={idChamp}
              className={cx(
                'inline-flex h-12 flex-1 cursor-pointer items-center justify-center gap-2 rounded-cta border-[1.5px] border-text bg-surface px-4 text-libelle font-bold',
                FOCUS,
                enCours && 'cursor-wait opacity-50',
              )}
            >
              {champ}
              <Icone nom="televerser" className="size-5 text-text" />
              Remplacer
            </label>
            <button
              type="button"
              disabled={enCours}
              onClick={() => {
                setErreur(null)
                retirer.mutate(undefined, { onError: (echec) => setErreur(messageErreur(echec.erreur)) })
              }}
              className="inline-flex h-12 flex-1 items-center justify-center gap-2 rounded-cta border-[1.5px] border-border-control bg-surface px-4 text-libelle font-bold text-error focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus disabled:opacity-50"
            >
              <Icone nom="corbeille" className="size-5" />
              {retirer.isPending ? 'Patientez…' : 'Retirer'}
            </button>
          </div>
        </section>
      )}
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
    </div>
  )
}
