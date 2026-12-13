import { useState } from 'react'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampSelection } from '../../ui/ChampSelection'
import { ChampTexte } from '../../ui/ChampTexte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import {
  type MembreEquipe,
  type RoleEntreprise,
  useChangerRoleMembre,
  useEquipe,
  useInviterMembre,
  useMoi,
  useRevoquerMembre,
} from '../requetes'

const ROLES: Array<{ valeur: RoleEntreprise; libelle: string }> = [
  { valeur: 'COLLABORATEUR', libelle: 'Collaborateur' },
  { valeur: 'PROPRIETAIRE', libelle: 'Propriétaire' },
]

/**
 * E06 — Gestion de l'équipe multi-utilisateurs (US-03) :
 * - le propriétaire invite, modifie les rôles et révoque des collaborateurs ;
 * - un collaborateur consulte la composition en lecture seule.
 */
export function Equipe() {
  const moi = useMoi()
  const equipe = useEquipe()
  const inviter = useInviterMembre()
  const changerRole = useChangerRoleMembre()
  const revoquer = useRevoquerMembre()

  const estProprietaire = moi.data?.utilisateur.role === 'PROPRIETAIRE'
  const monId = moi.data?.utilisateur.id

  const [email, setEmail] = useState('')
  const [prenom, setPrenom] = useState('')
  const [nom, setNom] = useState('')
  const [role, setRole] = useState<RoleEntreprise>('COLLABORATEUR')
  const [erreurForm, setErreurForm] = useState<string | null>(null)
  const [messageSucces, setMessageSucces] = useState<string | null>(null)

  function soumettreInvitation(e: React.FormEvent) {
    e.preventDefault()
    setErreurForm(null)
    setMessageSucces(null)

    const adresse = email.trim()
    if (!adresse) {
      setErreurForm('Renseignez l’adresse e-mail du collaborateur.')
      return
    }

    inviter.mutate(
      {
        email: adresse,
        prenom: prenom.trim() || null,
        nom: nom.trim() || null,
        role,
      },
      {
        onSuccess: (membre) => {
          setEmail('')
          setPrenom('')
          setNom('')
          setRole('COLLABORATEUR')
          setMessageSucces(`Invitation envoyée à ${membre.email} (valable 72 h).`)
        },
        onError: (err) => setErreurForm(messageErreur(err.erreur, 'Impossible d’envoyer l’invitation.')),
      },
    )
  }

  function basculerRole(membre: MembreEquipe) {
    const nouveauRole: RoleEntreprise = membre.role === 'PROPRIETAIRE' ? 'COLLABORATEUR' : 'PROPRIETAIRE'
    setMessageSucces(null)
    setErreurForm(null)
    changerRole.mutate(
      { utilisateurId: membre.id, role: nouveauRole },
      {
        onSuccess: (maj) => setMessageSucces(`Rôle mis à jour pour ${maj.email} : ${maj.role === 'PROPRIETAIRE' ? 'Propriétaire' : 'Collaborateur'}.`),
        onError: (err) => setErreurForm(messageErreur(err.erreur, 'Impossible de modifier le rôle.')),
      },
    )
  }

  function confirmerRevocation(membre: MembreEquipe) {
    setMessageSucces(null)
    setErreurForm(null)
    revoquer.mutate(membre.id, {
      onSuccess: () => setMessageSucces(`L’accès de ${membre.email} a été révoqué.`),
      onError: (err) => setErreurForm(messageErreur(err.erreur, 'Impossible de révoquer cet accès.')),
    })
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-[480px] flex-col bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre="Équipe &amp; accès"
        sousTitre="Membres rattachés à votre entreprise"
        retour="/parametres"
      />

      <main className="flex flex-1 flex-col gap-5 px-6 pt-5 pb-12 lg:grid lg:grid-cols-2 lg:items-start">
        {equipe.isPending && <Chargement libelle="Chargement de l’équipe…" />}
        {equipe.isError && <EchecChargement message={equipe.error.message} onReessayer={() => void equipe.refetch()} />}

        <div className="flex flex-col gap-4">
          {messageSucces && <Alerte ton="succes">{messageSucces}</Alerte>}
          {erreurForm && <Alerte ton="erreur">{erreurForm}</Alerte>}

          {equipe.data && (
            <Carte titre={`Membres (${equipe.data.length})`}>
              <ul className="divide-y divide-border">
                {equipe.data.map((m) => {
                  const nomComplet = [m.prenom, m.nom].filter(Boolean).join(' ') || m.email
                  const estMoi = m.id === monId
                  return (
                    <li key={m.id} className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-corps font-bold text-text">
                            {nomComplet} {estMoi && <span className="text-meta font-normal text-secondary">(vous)</span>}
                          </p>
                          <p className="truncate text-meta text-secondary">{m.email}</p>
                        </div>
                        <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
                          <Badge ton={m.role === 'PROPRIETAIRE' ? 'accent' : 'neutre'}>
                            {m.role === 'PROPRIETAIRE' ? 'Propriétaire' : 'Collaborateur'}
                          </Badge>
                          {!m.email_verifie && <Badge ton="alerte">Invitation en attente</Badge>}
                        </div>
                      </div>
                      {estProprietaire && !estMoi && (
                        <div className="flex flex-wrap gap-2 pt-1">
                          <button
                            type="button"
                            disabled={changerRole.isPending}
                            onClick={() => basculerRole(m)}
                            className="min-h-10 rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-text hover:bg-bg disabled:opacity-50"
                          >
                            {m.role === 'PROPRIETAIRE' ? 'Passer collaborateur' : 'Passer propriétaire'}
                          </button>
                          <button
                            type="button"
                            disabled={revoquer.isPending}
                            onClick={() => confirmerRevocation(m)}
                            className="min-h-10 rounded-field border border-error/40 bg-error-bg px-3 text-meta font-bold text-error disabled:opacity-50"
                          >
                            Révoquer l’accès
                          </button>
                        </div>
                      )}
                    </li>
                  )
                })}
              </ul>
            </Carte>
          )}
        </div>

        <div>
          {estProprietaire ? (
            <Carte titre="Inviter un collaborateur">
              <p className="text-meta text-secondary">
                Le collaborateur recevra un lien valable 72 heures pour définir son mot de passe et accéder aux devis, clients et factures de l’entreprise.
              </p>
              <form onSubmit={soumettreInvitation} className="mt-2 flex flex-col gap-3">
                <ChampTexte
                  libelle="Adresse e-mail"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="collaborateur@entreprise.fr"
                  required
                />
                <div className="grid grid-cols-2 gap-3">
                  <ChampTexte
                    libelle="Prénom (optionnel)"
                    value={prenom}
                    onChange={(e) => setPrenom(e.target.value)}
                  />
                  <ChampTexte
                    libelle="Nom (optionnel)"
                    value={nom}
                    onChange={(e) => setNom(e.target.value)}
                  />
                </div>
                <ChampSelection
                  libelle="Rôle"
                  value={role}
                  options={ROLES}
                  onChange={(e) => setRole(e.target.value as RoleEntreprise)}
                />
                <Bouton type="submit" enCours={inviter.isPending} pleineLargeur>
                  Envoyer l’invitation
                </Bouton>
              </form>
            </Carte>
          ) : (
            <Alerte ton="info">
              Seul un propriétaire de l’entreprise peut inviter de nouveaux membres ou modifier les accès.
            </Alerte>
          )}
        </div>
      </main>
    </div>
  )
}
