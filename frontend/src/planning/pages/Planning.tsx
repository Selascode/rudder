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
import { cx } from '../../ui/classes'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { FenetreFlottante } from '../../ui/FenetreFlottante'
import { Icone } from '../../ui/Icone'
import { Pastilles } from '../../ui/Pastilles'
import { ZoneTexte } from '../../ui/ZoneTexte'
import { URL_IMPORT_GOOGLE_AGENDA, urlGoogleAgenda, urlItineraireMaps } from '../calendrierGoogle'
import {
  type Intervention,
  type StatutIntervention,
  useCreerIntervention,
  useInterventions,
  useModifierIntervention,
  useSupprimerIntervention,
  useTelechargerCalendrierIcs,
} from '../requetes'

type Vue = 'semaine' | 'mois' | 'tout'

const STATUTS: Record<
  StatutIntervention,
  { libelle: string; ton: 'accent' | 'alerte' | 'succes' | 'neutre'; bordure: string }
> = {
  PLANIFIEE: { libelle: 'Planifiée', ton: 'accent', bordure: 'border-l-accent' },
  EN_COURS: { libelle: 'En cours', ton: 'alerte', bordure: 'border-l-warning' },
  TERMINEE: { libelle: 'Terminée', ton: 'succes', bordure: 'border-l-success' },
  ANNULEE: { libelle: 'Annulée', ton: 'neutre', bordure: 'border-l-border' },
}

const JOURS_COURTS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'] as const

const cleDateLocale = (d: Date): string => d.toLocaleDateString('fr-CA', { timeZone: 'Europe/Paris' })

const formaterJour = (iso: string) =>
  new Date(iso).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Paris' })

const formaterHeure = (iso: string) =>
  new Date(iso).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Paris' })

const cleJour = (iso: string) => cleDateLocale(new Date(iso))

function dureeTexte(debutIso: string, finIso: string): string {
  const min = Math.max(0, Math.round((new Date(finIso).getTime() - new Date(debutIso).getTime()) / 60000))
  const h = Math.floor(min / 60)
  const r = min % 60
  if (h === 0) return `${r} min`
  return r === 0 ? `${h} h` : `${h} h ${String(r).padStart(2, '0')}`
}

function parseDateLocale(cle: string): Date {
  const [y = 2026, m = 1, d = 1] = cle.split('-').map(Number)
  return new Date(y, m - 1, d, 12, 0, 0)
}

function debutSemaineLundi(ref: Date): Date {
  const d = new Date(ref.getFullYear(), ref.getMonth(), ref.getDate(), 12, 0, 0)
  const jour = (d.getDay() + 6) % 7 // 0 = Lundi .. 6 = Dimanche
  d.setDate(d.getDate() - jour)
  return d
}

function joursDeLaSemaine(ref: Date): Date[] {
  const lundi = debutSemaineLundi(ref)
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(lundi)
    d.setDate(lundi.getDate() + i)
    return d
  })
}

function grilleDuMois(ref: Date): Array<{ date: Date; dansLeMois: boolean }> {
  const premier = new Date(ref.getFullYear(), ref.getMonth(), 1, 12, 0, 0)
  const decalage = (premier.getDay() + 6) % 7
  const debut = new Date(premier)
  debut.setDate(1 - decalage)
  return Array.from({ length: 42 }, (_, i) => {
    const d = new Date(debut)
    d.setDate(debut.getDate() + i)
    return { date: d, dansLeMois: d.getMonth() === ref.getMonth() }
  })
}

function bornesPeriode(vue: Vue, ref: Date): { du?: string; au?: string } {
  if (vue === 'tout') return {}
  if (vue === 'semaine') {
    const lundi = debutSemaineLundi(ref)
    const debut = new Date(lundi.getFullYear(), lundi.getMonth(), lundi.getDate(), 0, 0, 0)
    const fin = new Date(debut)
    fin.setDate(fin.getDate() + 7)
    return { du: debut.toISOString(), au: fin.toISOString() }
  }
  const debut = new Date(ref.getFullYear(), ref.getMonth(), 1, 0, 0, 0)
  const fin = new Date(ref.getFullYear(), ref.getMonth() + 1, 1, 0, 0, 0)
  return { du: debut.toISOString(), au: fin.toISOString() }
}

function FormulaireIntervention({
  initiale,
  dateParDefaut,
  onFermer,
}: {
  initiale: Intervention | null
  dateParDefaut: string
  onFermer: () => void
}) {
  const idFenetre = useId()
  const creer = useCreerIntervention()
  const modifier = useModifierIntervention()
  const clients = useClients({ q: '' })

  const [titre, setTitre] = useState(initiale?.titre ?? '')
  const [date, setDate] = useState(initiale ? cleJour(initiale.date_debut) : dateParDefaut)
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

function FenetreGoogleAgenda({ onFermer }: { onFermer: () => void }) {
  const idFenetre = useId()
  const telecharger = useTelechargerCalendrierIcs()
  const [telecharge, setTelecharge] = useState(false)

  const lancerExport = () => {
    setTelecharge(false)
    telecharger.mutate(undefined, {
      onSuccess: (blob) => {
        const url = URL.createObjectURL(blob)
        const lien = document.createElement('a')
        lien.href = url
        lien.download = 'planning-rudder.ics'
        lien.click()
        URL.revokeObjectURL(url)
        setTelecharge(true)
      },
    })
  }

  return (
    <FenetreFlottante id={idFenetre} titre="Connecter à Google Agenda" onFermer={onFermer}>
      <div className="flex flex-col gap-4">
        <p className="text-libelle text-secondary">
          Ajoutez tout votre planning Rudder directement dans votre compte Google Agenda (ou Apple Calendar / Outlook).
        </p>

        <div className="flex flex-col gap-2 rounded-field border border-border bg-bg p-3">
          <p className="text-libelle font-bold text-text">1. Importer tout le calendrier (.ics)</p>
          <p className="text-meta text-secondary">
            Téléchargez votre fichier calendrier à jour, puis importez-le en un clic dans votre agenda Google connecté.
          </p>
          <Bouton type="button" pleineLargeur enCours={telecharger.isPending} onClick={lancerExport}>
            <Icone nom="export" className="size-4 text-text" />
            Télécharger le calendrier (.ics)
          </Bouton>
          {telecharge && (
            <Alerte ton="succes">Fichier planning-rudder.ics téléchargé. Importez-le maintenant dans Google Agenda.</Alerte>
          )}
          {telecharger.isError && <Alerte ton="erreur">{telecharger.error.message}</Alerte>}
          <a
            href={URL_IMPORT_GOOGLE_AGENDA}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-field border border-border-control bg-surface px-4 text-libelle font-bold text-accent"
          >
            <Icone nom="ouvrir" className="size-4 text-accent" />
            Ouvrir l’import Google Agenda
          </a>
        </div>

        <div className="flex flex-col gap-1 rounded-field border border-border bg-bg p-3">
          <p className="text-libelle font-bold text-text">2. Ajout rapide d’un chantier</p>
          <p className="text-meta text-secondary">
            Sur chaque intervention du planning, cliquez sur « Google Agenda » pour l’enregistrer directement dans votre compte Google.
          </p>
        </div>
      </div>
    </FenetreFlottante>
  )
}

function CarteIntervention({
  item,
  onTerminer,
  onModifier,
  onSupprimer,
}: {
  item: Intervention
  onTerminer: () => void
  onModifier: () => void
  onSupprimer: () => void
}) {
  const st = STATUTS[item.statut]
  return (
    <Carte className={cx('border-l-4', st.bordure)}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-pill bg-primary-soft px-2.5 py-0.5 text-meta font-bold text-accent">
              <Icone nom="horloge" className="size-3.5 text-accent" />
              {formaterHeure(item.date_debut)} – {formaterHeure(item.date_fin)}
            </span>
            <span className="text-meta font-medium text-secondary">{dureeTexte(item.date_debut, item.date_fin)}</span>
          </div>
          <p className="mt-1.5 text-section leading-snug font-bold text-text">{item.titre}</p>
        </div>
        <Badge ton={st.ton}>{st.libelle}</Badge>
      </div>

      {(item.client_nom || item.chantier_adresse) && (
        <div className="flex items-start justify-between gap-2 rounded-field bg-bg px-3 py-2 text-libelle text-secondary">
          <div className="min-w-0">
            {item.client_nom && <p className="font-semibold text-text">{item.client_nom}</p>}
            {item.chantier_libelle && <p className="text-meta">{item.chantier_libelle}</p>}
            {item.chantier_adresse && <p className="text-meta">{item.chantier_adresse}</p>}
          </div>
          {item.chantier_adresse && (
            <a
              href={urlItineraireMaps(item.chantier_adresse)}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={`Itinéraire vers ${item.chantier_adresse}`}
              className="inline-flex h-9 shrink-0 items-center gap-1 rounded-field border border-border-control bg-surface px-2.5 text-meta font-bold text-accent"
            >
              <Icone nom="navigation" className="size-3.5 text-accent" />
              Y aller
            </a>
          )}
        </div>
      )}

      {item.notes && <p className="text-meta whitespace-pre-wrap text-label">{item.notes}</p>}

      <div className="flex flex-wrap items-center gap-2 pt-1">
        <a
          href={urlGoogleAgenda(item)}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex h-9 items-center gap-1.5 rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-accent"
        >
          <Icone nom="calendrier" className="size-3.5 text-accent" />
          Google Agenda
        </a>
        {item.statut !== 'TERMINEE' && (
          <button
            type="button"
            onClick={onTerminer}
            className="inline-flex h-9 items-center gap-1 rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-text"
          >
            <Icone nom="coche" className="size-3.5 text-success" />
            Terminée
          </button>
        )}
        <button
          type="button"
          onClick={onModifier}
          className="inline-flex h-9 items-center rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-text"
        >
          Modifier
        </button>
        <button
          type="button"
          aria-label={`Supprimer ${item.titre}`}
          onClick={onSupprimer}
          className="inline-flex h-9 items-center rounded-field border border-border-control bg-surface px-3 text-meta font-bold text-error"
        >
          Supprimer
        </button>
      </div>
    </Carte>
  )
}

/** E22 — Agenda moderne des interventions avec connexion Google Agenda (.ics et lien direct). */
export function Planning() {
  const aujourdHuiCle = cleDateLocale(new Date())
  const [vue, setVue] = useState<Vue>('semaine')
  const [dateRef, setDateRef] = useState<Date>(() => new Date())
  const [jourChoisi, setJourChoisi] = useState<string | null>(null)
  const [edition, setEdition] = useState<{ ouvert: boolean; item: Intervention | null }>({ ouvert: false, item: null })
  const [googleOuvert, setGoogleOuvert] = useState(false)

  const bornes = useMemo(() => bornesPeriode(vue, dateRef), [vue, dateRef])
  const interventions = useInterventions(bornes)
  const modifier = useModifierIntervention()
  const supprimer = useSupprimerIntervention()

  const comptesParJour = useMemo(() => {
    const counts = new Map<string, number>()
    for (const item of interventions.data ?? []) {
      if (item.statut === 'ANNULEE') continue
      const cle = cleJour(item.date_debut)
      counts.set(cle, (counts.get(cle) ?? 0) + 1)
    }
    return counts
  }, [interventions.data])

  const interventionsFiltrees = useMemo(() => {
    const liste = interventions.data ?? []
    if (vue !== 'tout' && jourChoisi) {
      return liste.filter((item) => cleJour(item.date_debut) === jourChoisi)
    }
    return liste
  }, [interventions.data, vue, jourChoisi])

  const groupes = useMemo(() => {
    const map = new Map<string, { libelle: string; items: Intervention[] }>()
    for (const item of interventionsFiltrees) {
      const cle = cleJour(item.date_debut)
      const entree = map.get(cle) ?? { libelle: formaterJour(item.date_debut), items: [] }
      entree.items.push(item)
      map.set(cle, entree)
    }
    return [...map.entries()]
  }, [interventionsFiltrees])

  const semaine = useMemo(() => joursDeLaSemaine(dateRef), [dateRef])
  const mois = useMemo(() => grilleDuMois(dateRef), [dateRef])

  const titrePeriode = useMemo(() => {
    if (vue === 'semaine') {
      const debut = semaine[0]!
      const fin = semaine[6]!
      const m1 = debut.toLocaleDateString('fr-FR', { month: 'short' })
      const m2 = fin.toLocaleDateString('fr-FR', { month: 'short', year: 'numeric' })
      return m1 === fin.toLocaleDateString('fr-FR', { month: 'short' })
        ? `${debut.getDate()} – ${fin.getDate()} ${m2}`
        : `${debut.getDate()} ${m1} – ${fin.getDate()} ${m2}`
    }
    return dateRef.toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' })
  }, [vue, dateRef, semaine])

  const decalerPeriode = (sens: -1 | 1) => {
    const next = new Date(dateRef)
    if (vue === 'semaine') next.setDate(next.getDate() + sens * 7)
    else next.setMonth(next.getMonth() + sens)
    setDateRef(next)
    setJourChoisi(null)
  }

  const allerAujourdHui = () => {
    const auj = new Date()
    setDateRef(auj)
    setJourChoisi(vue === 'mois' ? cleDateLocale(auj) : null)
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <header className="bg-ink px-6 pt-12 pb-6 text-on-ink">
        <div className="flex items-center gap-3">
          <Link
            to="/accueil"
            aria-label="Retour"
            className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface"
          >
            <Icone nom="retour" className="size-6 text-on-ink" />
          </Link>
          <div className="min-w-0 flex-1">
            <h1 className="text-carte leading-tight font-extrabold">Agenda</h1>
            <p className="text-libelle text-on-ink-muted">Interventions et chantiers</p>
          </div>
          <button
            type="button"
            onClick={() => setGoogleOuvert(true)}
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-field bg-on-ink-surface px-3 text-meta font-bold text-on-ink"
          >
            <Icone nom="calendrier" className="size-4 text-primary" />
            Google Agenda
          </button>
        </div>
      </header>

      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <Pastilles<Vue>
          libelle="Affichage de l’agenda"
          colonnes={3}
          options={[
            { valeur: 'semaine', libelle: 'Semaine' },
            { valeur: 'mois', libelle: 'Mois' },
            { valeur: 'tout', libelle: 'Tout' },
          ]}
          valeurs={[vue]}
          onChange={([v]) => {
            if (!v) return
            setVue(v)
            setJourChoisi(v === 'mois' ? cleDateLocale(dateRef) : null)
          }}
        />

        {vue !== 'tout' && (
          <Carte className="gap-3 p-4!">
            <div className="flex items-center justify-between gap-2">
              <p className="text-corps font-extrabold capitalize text-text">{titrePeriode}</p>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  aria-label="Période précédente"
                  onClick={() => decalerPeriode(-1)}
                  className="flex size-9 items-center justify-center rounded-field border border-border-control bg-surface"
                >
                  <Icone nom="retour" className="size-4 text-text" />
                </button>
                <button
                  type="button"
                  onClick={allerAujourdHui}
                  className="h-9 rounded-field border border-border-control bg-surface px-2.5 text-meta font-bold text-accent"
                >
                  Aujourd’hui
                </button>
                <button
                  type="button"
                  aria-label="Période suivante"
                  onClick={() => decalerPeriode(1)}
                  className="flex size-9 items-center justify-center rounded-field border border-border-control bg-surface"
                >
                  <Icone nom="chevron" className="size-4 text-text" />
                </button>
              </div>
            </div>

            {vue === 'semaine' ? (
              <div role="group" aria-label="Jours de la semaine" className="grid grid-cols-7 gap-1">
                {semaine.map((d, i) => {
                  const cle = cleDateLocale(d)
                  const nb = comptesParJour.get(cle) ?? 0
                  const actif = jourChoisi === cle
                  const auj = cle === aujourdHuiCle
                  return (
                    <button
                      key={cle}
                      type="button"
                      onClick={() => setJourChoisi((prev) => (prev === cle ? null : cle))}
                      className={cx(
                        'flex flex-col items-center gap-1 rounded-field py-2 text-center transition-colors',
                        actif
                          ? 'bg-ink text-on-ink'
                          : auj
                            ? 'border border-accent bg-primary-soft text-text'
                            : 'bg-bg text-text hover:bg-surface',
                      )}
                    >
                      <span className={cx('text-[11px] font-semibold', actif ? 'text-on-ink-muted' : 'text-secondary')}>
                        {JOURS_COURTS[i]}
                      </span>
                      <span className="text-corps font-extrabold">{d.getDate()}</span>
                      <span
                        className={cx(
                          'size-1.5 rounded-full',
                          nb > 0 ? (actif ? 'bg-primary' : 'bg-accent') : 'bg-transparent',
                        )}
                      />
                    </button>
                  )
                })}
              </div>
            ) : (
              <div className="flex flex-col gap-1">
                <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-bold text-secondary">
                  {JOURS_COURTS.map((j) => (
                    <span key={j} className="py-1">
                      {j}
                    </span>
                  ))}
                </div>
                <div role="group" aria-label="Calendrier du mois" className="grid grid-cols-7 gap-1">
                  {mois.map(({ date, dansLeMois }) => {
                    const cle = cleDateLocale(date)
                    const nb = comptesParJour.get(cle) ?? 0
                    const actif = jourChoisi === cle
                    const auj = cle === aujourdHuiCle
                    return (
                      <button
                        key={cle}
                        type="button"
                        onClick={() => {
                          setJourChoisi(cle)
                          setDateRef(parseDateLocale(cle))
                        }}
                        className={cx(
                          'flex h-11 flex-col items-center justify-center rounded-field text-meta font-bold transition-colors',
                          actif
                            ? 'bg-ink text-on-ink'
                            : auj
                              ? 'border border-accent bg-primary-soft text-text'
                              : dansLeMois
                                ? 'bg-bg text-text'
                                : 'text-secondary/50',
                        )}
                      >
                        <span>{date.getDate()}</span>
                        <span
                          className={cx(
                            'mt-0.5 size-1.5 rounded-full',
                            nb > 0 ? (actif ? 'bg-primary' : 'bg-accent') : 'bg-transparent',
                          )}
                        />
                      </button>
                    )
                  })}
                </div>
              </div>
            )}
          </Carte>
        )}

        {interventions.isPending && <Chargement libelle="Chargement du planning…" />}
        {interventions.isError && (
          <EchecChargement message={interventions.error.message} onReessayer={() => void interventions.refetch()} />
        )}

        {interventions.data && groupes.length === 0 && (
          <Carte>
            <p className="text-corps text-secondary">
              {jourChoisi
                ? `Aucune intervention le ${formaterJour(`${jourChoisi}T12:00:00`)}.`
                : 'Aucune intervention sur cette période.'}
            </p>
            {jourChoisi && vue === 'semaine' && (
              <button
                type="button"
                onClick={() => setJourChoisi(null)}
                className="self-start text-libelle font-bold text-accent underline"
              >
                Afficher toute la semaine
              </button>
            )}
          </Carte>
        )}

        {groupes.map(([cle, groupe]) => (
          <section key={cle} className="flex flex-col gap-2">
            <h2 className="text-libelle font-bold text-label uppercase">{groupe.libelle}</h2>
            <ul className="flex flex-col gap-2.5">
              {groupe.items.map((item) => (
                <li key={item.id}>
                  <CarteIntervention
                    item={item}
                    onTerminer={() => modifier.mutate({ id: item.id, corps: { statut: 'TERMINEE' } })}
                    onModifier={() => setEdition({ ouvert: true, item })}
                    onSupprimer={() => supprimer.mutate(item.id)}
                  />
                </li>
              ))}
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
          dateParDefaut={jourChoisi ?? aujourdHuiCle}
          onFermer={() => setEdition({ ouvert: false, item: null })}
        />
      )}

      {googleOuvert && <FenetreGoogleAgenda onFermer={() => setGoogleOuvert(false)} />}
    </div>
  )
}
