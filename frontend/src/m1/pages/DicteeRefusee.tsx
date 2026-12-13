import { Link, useNavigate } from 'react-router'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { EnTeteCompact } from '../../ui/EnTeteCompact'
import { Icone } from '../../ui/Icone'
import { LigneInfo } from '../../ui/LigneInfo'

/**
 * E28 — Dictée refusée (US-42) : rien n'est enregistré, l'application reste utilisable.
 * Création manuelle depuis le catalogue (US-16, E30).
 */
export function DicteeRefusee() {
  const navigate = useNavigate()
  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-2xl lg:max-w-4xl">
      <EnTeteCompact titre="Nouveau devis" statut="Sans dictée" retour="/consentement-dictee" />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <Carte>
          <div><Badge>Sans dictée</Badge></div>
          <h1 className="text-carte leading-tight font-extrabold">Continuez sans la voix</h1>
          <p className="text-corps font-medium text-secondary">Votre choix est enregistré. Toutes les fonctions sans dictée restent disponibles.</p>
          <Link to="/devis/catalogue" className="block rounded-cta focus-visible:outline-2 focus-visible:outline-border-focus">
            <LigneInfo encadree icone="liste" titre="Créer depuis mon catalogue" sousTitre="Ligne par ligne, sans IA" droite={<Icone nom="chevron" className="size-5 text-secondary" />} />
          </Link>
          <Link to="/confidentialite" className="block rounded-cta focus-visible:outline-2 focus-visible:outline-border-focus">
            <LigneInfo encadree icone="cadenas" titre="Changer d’avis plus tard" sousTitre="Paramètres › Confidentialité et données" />
          </Link>
        </Carte>
      </main>
      <BarreActions>
        <Bouton variante="secondaire" onClick={() => navigate('/consentement-dictee')}>
          Retour
        </Bouton>
        <Bouton className="flex-1" onClick={() => navigate('/devis/catalogue')}>
          Créer le devis
        </Bouton>
      </BarreActions>
    </div>
  )
}
