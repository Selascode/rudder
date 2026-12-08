import { type FormEvent, useId, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { useClients } from '../../m4/requetes'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampSelection } from '../../ui/ChampSelection'
import { ChampTexte } from '../../ui/ChampTexte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { FenetreFlottante } from '../../ui/FenetreFlottante'
import { Icone } from '../../ui/Icone'
import { Pastilles } from '../../ui/Pastilles'
import { ZoneTexte } from '../../ui/ZoneTexte'
import {
  type Intervention,
  type StatutIntervention,
  useCreerIntervention,
  useInterventions,
  useModifierIntervention,
  useSupprimerIntervention,
} from '../requetes'

type Vue = 'jour' | 'semaine' | 'tout'

const STATUTS: Record<StatutIntervention, { libelle: string; ton: 'accent' | 'alerte' | 'succes' | 'neutre' }> = {
  PLANIFIEE: { libelle: 'Planifiée', ton: 'accent' },
  EN_COURS: { libelle: 'En cours', ton: 'alerte' },
  TERMINEE: { libelle: 'Terminée', ton: 'succes' },
  ANNULEE: { libelle: 'Annulée', ton: 'neutre' },
}

const formaterJour = (iso: string) =>
  new Date(iso).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Paris' })

const formaterHeure = (iso: string) =>
  new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Paris' })

const cleJour = (iso: string) =>
  new Date(iso).toLocaleDateString('fr-CA', { timeZone: 'Europe/Paris' })

function bornesVue(vue: Vue): { du?: string; au?: string } {
  if (vue === 'tout') return {}
  const debut = new Date()
  debut.setHours(0, 0, 0, 0)
  const fin = new Date(debut)
  fin.setDate(fin.getDate() + (vue === 'jour' ? 1 : 7))
  return { du: debut.toISOString(), au: fin.toISOString() }
}

function FormulaireIntervention({
  initiale,
  onFermer,
}: {
  initiale: Intervention | null
  onFermer: () => void
}) {
  const idFenetre = useId()
  const creer = useCreerIntervention()
  const modifier = useModifierIntervention()
  const clients = useClients({ q: '' })

  const aujourdHui = new Date().toLocaleDateString('fr-CA', { timeZone: 'Europe/Paris' })
  const [titre, setTitre] = useState(initiale?.titre ?? '')
  const [date, setDate] = useState(initiale ? cleJour(initiale.date_debut) : aujourdHui)
  const [heureDebut, setHeureDebut] = useState(initiale ? formaterHeure(initiale.date_debut) : '08:30')
  const [heureFin, setHeureFin] = useState(initiale ? formaterHeure(initiale.date_fin) : '12:00')
  const [clientId, setClientId] = useState(initiale?.client_id ?? '')
  const [statut, setStatut] = useState<StatutIntervention>(initiale?.statut ?? 'PLANIFIEE')
  const [notes, setNotes] = useState(initiale?.notes ?? '')
  const [erreur, setErreur] = useState<string | null>(null)

  const enCours = creer.isPending || modifier.isPending

  const soumettre = (e: FormEvent) => {
    e.preventDefault()
    if (!titre.trim()) return setErreur('Indiquez le titre de l’intervention.')
    const debut = new Date(`${date}T${heureDebut}:00`)
    const fin = new Date(`${date}T${heureFin}:00`)
    if (Number.isNaN(debut.getTime()) || Number.isNaN(fin.getTime()) || fin <= debut) {
      return setErreur('L’heure de fin doit être postérieure à l’heure de début.')
    }
    setErreur(null)
    const corps = {
      titre: titre.trim(),
      date_debut: debut.toISOString(),
      date_fin: fin.toISOString(),
      client_id: clientId || null,
      statut,
      notes: notes.trim() || null,
    }
    if (initiale) {
      modifier.mutate(
        { id: initiale.id, corps },
        {
          onSuccess: onFermer,
          onError: (err) => setErreur(messageErreur(err.erreur, 'Impossible de modifier l’intervention.')),
        },
      )
    } else {
      creer.mutate(corps, {
        onSuccess: onFermer,
        onError: (err) => setErreur(messageErreur(err.erreur, 'Impossible de créer l’intervention.')),
      })
    }
  }

  return (
    <FenetreFlottante
      id={idFenetre}
      titre={initiale ? 'Modifier l’intervention' : 'Nouvelle intervention'}
      onFermer={onFermer}
    >
      <form onSubmit={soumettre} className="flex flex-col gap-3">
        <ChampTexte
          libelle="Titre"
          placeholder="Ex. Pose carrelage salle de bain"
          value={titre}
          onChange={(e) => setTitre(e.target.value)}
        />
        <ChampTexte libelle="Date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        <div className="grid grid-cols-2 gap-3">
          <ChampTexte libelle="Début" type="time" value={heureDebut} onChange={(e) => setHeureDebut(e.target.value)} />
          <ChampTexte libelle="Fin" type="time" value={heureFin} onChange={(e) => setHeureFin(e.target.value)} />
        </div>
        {clients.data && clients.data.length > 0 && (
          <ChampSelection
            libelle="Client (facultatif)"
            options={clients.data.map((c) => ({ valeur: c.id, libelle: c.nom_ou_raison_sociale }))}
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
          />
        )}
        {initiale && (
          <div className="flex flex-col gap-1.5">
            <span className="text-libelle font-semibold">Statut</span>
            <Pastilles<StatutIntervention>
              libelle="Statut"
              colonnes={2}
              options={[
                { valeur: 'PLANIFIEE', libelle: 'Planifiée' },
                { valeur: 'EN_COURS', libelle: 'En cours' },
                { valeur: 'TERMINEE', libelle: 'Terminée' },
                { valeur: 'ANNULEE', libelle: 'Annulée' },
              ]}
              valeurs={[statut]}
              onChange={([s]) => s && setStatut(s)}
            />
          </div>
        )}
        <ZoneTexte
          libelle="Notes (facultatif)"
          rows={2}
          placeholder="Code d’accès, matériel à prévoir…"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
        <Bouton type="submit" pleineLargeur enCours={enCours}>
          {initiale ? 'Enregistrer' : 'Ajouter au planning'}
        </Bouton>
      </form>
    </FenetreFlottante>
  )
}

/** E22 — Planning des interventions. */
export function Planning() {
  const [vue, setVue] = useState<Vue>('semaine')
  const [edition, setEdition] = useState<{ ouvert: boolean; item: Intervention | null }>({ ouvert: false, item: null })
  const bornes = useMemo(() => bornesVue(vue), [vue])
  const interventions = useInterventions(bornes)
  const modifier = useModifierIntervention()
  const supprimer = useSupprimerIntervention()

  const groupes = useMemo(() => {
    const map = new Map<string, { libelle: string; items: Intervention[] }>()
    for (const item of interventions.data ?? []) {
      const cle = cleJour(item.date_debut)
      const entree = map.get(cle) ?? { libelle: formaterJour(item.date_debut), items: [] }
      entree.items.push(item)
      map.set(cle, entree)
    }
    return [...map.entries()]
  }, [interventions.data])

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <header className="bg-ink px-6 pt-12 pb-7 text-on-ink">
        <div className="flex items-center gap-3">
          <Link
            to="/accueil"
            aria-label="Retour"
            className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface"
          >
            <Icone nom="retour" className="size-6 text-on-ink" />
          </Link>
          <div className="min-w-0 flex-1">
            <h1 className="text-carte leading-tight font-extrabold">Planning</h1>
            <p className="text-libelle text-on-ink-muted">Interventions et chantiers</p>
          </div>
        </div>
      </header>

      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <Pastilles<Vue>
          libelle="Période affichée"
          colonnes={3}
          options={[
            { valeur: 'jour', libelle: 'Aujourd’hui' },
            { valeur: 'semaine', libelle: '7 jours' },
            { valeur: 'tout', libelle: 'Tout' },
          ]}
          valeurs={[vue]}
          onChange={([v]) => v && setVue(v)}
        />

        {interventions.isPending && <Chargement libelle="Chargement du planning…" />}
        {interventions.isError && (
          <EchecChargement message={interventions.error.message} onReessayer={() => void interventions.refetch()} />
        )}

        {interventions.data && groupes.length === 0 && (
          <Carte>
            <p className="text-corps text-secondary">Aucune intervention sur cette période.</p>
          </Carte>
        )}

        {groupes.map(([cle, groupe]) => (
          <section key={cle} className="flex flex-col gap-2">
            <h2 className="text-libelle font-bold text-label uppercase">{groupe.libelle}</h2>
            <ul className="flex flex-col gap-2">
              {groupe.items.map((item) => {
                const st = STATUTS[item.statut]
                return (
                  <li key={item.id}>
                    <Carte>
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0 flex-1">
                          <p className="text-meta font-semibold text-accent">
                            {formaterHeure(item.date_debut)} – {formaterHeure(item.date_fin)}
                          </p>
                          <p className="text-section leading-snug font-bold text-text">{item.titre}</p>
                        </div>
                        <Badge ton={st.ton}>{st.libelle}</Badge>
                      </div>

                      {(item.client_nom || item.chantier_adresse) && (
                        <div className="text-libelle text-secondary">
                          {item.client_nom && <p className="font-semibold text-text">{item.client_nom}</p>}
                          {item.chantier_libelle && <p>{item.chantier_libelle}</p>}
                          {item.chantier_adresse && <p>{item.chantier_adresse}</p>}
                        </div>
                      )}

                      {item.notes && <p className="text-meta whitespace-pre-wrap text-label">{item.notes}</p>}

                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        {item.statut !== 'TERMINEE' && (
                          <button
                            type="button"
                            onClick={() => modifier.mutate({ id: item.id, corps: { statut: 'TERMINEE' } })}
                            className="inline-flex h-10 items-center rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-accent"
                          >
                            Marquer terminée
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setEdition({ ouvert: true, item })}
                          className="inline-flex h-10 items-center rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-text"
                        >
                          Modifier
                        </button>
                        <button
                          type="button"
                          aria-label={`Supprimer ${item.titre}`}
                          onClick={() => supprimer.mutate(item.id)}
                          className="inline-flex h-10 items-center rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-error"
                        >
                          Supprimer
                        </button>
                      </div>
                    </Carte>
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
      </main>

      <BarreActions>
        <Bouton className="flex-1" onClick={() => setEdition({ ouvert: true, item: null })}>
          <Icone nom="plus" className="size-5 text-text" />
          Nouvelle intervention
        </Bouton>
      </BarreActions>

      {edition.ouvert && (
        <FormulaireIntervention
          initiale={edition.item}
          onFermer={() => setEdition({ ouvert: false, item: null })}
        />
      )}
    </div>
  )
}
