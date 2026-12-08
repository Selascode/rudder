import { type FormEvent, useState } from 'react'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { dateHeure } from '../libelles'
import { useDesactiverMembreBo, useMembresBo, useModifierMonProfilBo } from '../requetes'
import { useSessionEquipe } from '../session'

/** Paramètres du back-office (B01/B03) : profil du membre connecté et membres d'équipe. */
export function Parametres() {
  const { membre } = useSessionEquipe()
  const membres = useMembresBo()
  const modifierProfil = useModifierMonProfilBo()
  const desactiver = useDesactiverMembreBo()

  const [nom, setNom] = useState(membre?.nom_affiche ?? '')
  const [ancienMdp, setAncienMdp] = useState('')
  const [nouveauMdp, setNouveauMdp] = useState('')
  const [succes, setSucces] = useState<string | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  const enregistrer = (e: FormEvent) => {
    e.preventDefault()
    setSucces(null)
    setErreur(null)
    const corps: { nom_affiche?: string; ancien_mot_de_passe?: string; nouveau_mot_de_passe?: string } = {}
    if (nom.trim()) corps.nom_affiche = nom.trim()
    if (nouveauMdp) {
      if (nouveauMdp.length < 10) return setErreur('Le nouveau mot de passe doit contenir au moins 10 caractères.')
      corps.ancien_mot_de_passe = ancienMdp
      corps.nouveau_mot_de_passe = nouveauMdp
    }
    modifierProfil.mutate(corps, {
      onSuccess: () => {
        setAncienMdp('')
        setNouveauMdp('')
        setSucces('Paramètres mis à jour.')
      },
      onError: (err) => setErreur(messageErreur(err.erreur, 'Mise à jour impossible.')),
    })
  }

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <header>
        <h1 className="text-[28px] leading-tight font-bold">Paramètres du back-office</h1>
        <p className="mt-1 text-corps font-medium text-secondary">
          Profil du membre connecté, mot de passe et gestion des accès d’équipe (MFA TOTP obligatoire).
        </p>
      </header>

      <Carte titre="Mon profil d’équipe">
        <form onSubmit={enregistrer} className="flex flex-col gap-4">
          <ChampTexte libelle="Nom affiché" value={nom} onChange={(e) => setNom(e.target.value)} />
          <div className="grid grid-cols-2 gap-4">
            <ChampTexte
              libelle="Mot de passe actuel (pour changer)"
              type="password"
              value={ancienMdp}
              onChange={(e) => setAncienMdp(e.target.value)}
            />
            <ChampTexte
              libelle="Nouveau mot de passe (10 car. min.)"
              type="password"
              value={nouveauMdp}
              onChange={(e) => setNouveauMdp(e.target.value)}
            />
          </div>
          {succes && <Alerte ton="succes">{succes}</Alerte>}
          {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
          <div className="flex justify-end">
            <Bouton type="submit" enCours={modifierProfil.isPending}>
              Enregistrer
            </Bouton>
          </div>
        </form>
      </Carte>

      <Carte titre="Membres de l’équipe">
        {membres.isPending && <Chargement />}
        {membres.isError && <EchecChargement message={membres.error.message} onReessayer={() => void membres.refetch()} />}
        {membres.data && (
          <ul className="divide-y divide-border">
            {membres.data.map((m) => (
              <li key={m.id} className="flex items-center justify-between gap-4 py-3">
                <div className="min-w-0">
                  <p className="text-corps font-bold text-text">{m.nom_affiche}</p>
                  <p className="text-meta text-secondary">
                    {m.email}
                    {m.derniere_connexion_le ? ` · dernière connexion ${dateHeure(m.derniere_connexion_le)}` : ' · jamais connecté'}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Badge ton={m.actif ? 'succes' : 'neutre'}>{m.actif ? 'Actif' : 'Désactivé'}</Badge>
                  {m.actif && m.id !== membre?.id && (
                    <button
                      type="button"
                      disabled={desactiver.isPending}
                      onClick={() => desactiver.mutate(m.id)}
                      className="h-9 rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-error"
                    >
                      Désactiver
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Carte>
    </div>
  )
}
