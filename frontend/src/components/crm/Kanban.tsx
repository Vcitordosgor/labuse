import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import {
  archivePipeline, createCrmColumn, deleteCrmColumn, getArchivedPipeline, getEventsCount, getPipeline,
  getPipelineMeta, patchPipeline, renameCrmColumn, reorderCrmColumns, resetCrmColumns, restorePipeline,
} from '../../lib/api'
import { fmtM2 } from '../../lib/format'
import { surfaceTerrain } from '../../lib/surface'
import type { PipelineColumn, PipelineEntry, PipelineMeta } from '../../lib/types'
import { Tip } from '../Tip'
import { EmptyState, ErrorState } from '../States'
import { useApp } from '../../store/useApp'
import { Squelette } from '../Loading'
import { Bouton } from '../ui/Bouton'
import { DeplacerMenu } from './DeplacerMenu'   // DA-FIX-5c — menu « Déplacer vers… » partagé avec la fiche
import { Select } from '../ui/Select'   // RETOUCHES-1129 — liste LABUSE

/* accents de colonnes = tokens (txt-dim / st-creuser / mint / st-ecartee) en valeur
   hex car servis via style= (pas de classe dynamique). */
const TONE_ACCENT: Record<string, string> = {
  cold: '#5C7268', warm: '#E8B44C', hot: '#5CE6A1', reject: '#E8695A',
}

function Card({ e, onDragStart, newEvents, onArchive, onEdit, onEditNote, columns, onMove }: {
  e: PipelineEntry; onDragStart: (ev: React.DragEvent) => void; newEvents: number
  onArchive: () => void; onEdit: () => void
  // DA-FIX-5 P7 — « Déplacer vers… » = les colonnes du kanban (même source que les colonnes), +
  // « Retirer du CRM » en ton danger.
  // RETOURS-17 — le champ de note INLINE du kanban est retiré : la note s'édite dans le détail de la
  // carte. `onEditNote` ouvre ce détail DIRECTEMENT sur la section « Notes ». `onNote` supprimé.
  onEditNote: () => void
  columns: { key: string; label: string }[]
  onMove: (status: string) => void
}) {
  const { focusParcelle } = useApp()   // CHASSE-NAV-FIX-1 (C-obs1) — ouvrir une fiche = recentrer la carte + fiche
  const clos = e.courrier?.statut === 'repondu' || e.courrier?.statut === 'sans_reponse'
  // M137 — indicateur de relance CONDITIONNEL : visible seulement si la relance est
  // échue OU due aujourd'hui. Sinon rien. Un point ambre discret + l'échéance, à gauche du titre.
  // FRONT-CHIFFRES-2 (F18) — l'échéance est SERVIE (jour Réunion, tz du back) ; le front ne compare
  // plus au fuseau du navigateur (drift d'un jour aux limites de fuseau).
  const reminderDue = !!e.relance_echeance
  // RETOURS-16 (point 10) — carte parcelle refaite selon la maquette validée : IDU · surface ·
  // secteur (commune · zone PLU) · note en entier (« + Note » si vide) · « Déplacer vers ». Le NOM
  // DU PROJET et la MENTION PROPRIÉTAIRE quittent la carte (décision Vic). Glisser-déposer conservé.
  const surf = surfaceTerrain(e.parcel)
  const zone = e.parcel.zone_plu
  const note = (e.notes ?? '').trim()
  const stop = (ev: React.SyntheticEvent) => ev.stopPropagation()
  return (
    <div
      draggable
      onDragStart={onDragStart}
      // NU5-FIX-1 (F-2) — la carte N'EST PLUS un `role="button"` focusable contenant d'autres
      // contrôles focusables (nested-interactive ×187 : lecteur d'écran et clavier s'y perdaient).
      // C'est un conteneur simple ; le clic sur le corps ouvre l'édition (confort SOURIS), et un bouton
      // DÉDIÉ « Ouvrir le suivi » (pied) donne l'accès CLAVIER/lecteur d'écran. Le glisser-déposer reste
      // sur toute la carte ; l'alternative clavier est « Déplacer vers… ».
      onClick={(ev) => {
        if ((ev.target as HTMLElement).closest('button, select, textarea, input, a')) return
        onEdit()
      }}
      className="group flex cursor-pointer flex-col gap-3 rounded-lg bg-surface-3 p-3.5 shadow-elev-1 ring-1 ring-transparent transition-shadow duration-quick active:cursor-grabbing hover:ring-mint/30"
    >
      {/* IDU + poignée de glissement (affordance ; le glisser-déposer reste sur toute la carte) */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          {reminderDue && (
            <Tip garder tip={e.relance_echeance === 'due_aujourdhui' ? 'Relance due aujourd’hui' : 'Relance échue'}>
              <span className="flex shrink-0 items-center gap-1 text-[10px] font-medium text-amber" aria-label="Relance échue ou due aujourd’hui">
                <span className="h-1.5 w-1.5 rounded-full bg-amber" aria-hidden />
                {e.reminder_date!.slice(8, 10)}/{e.reminder_date!.slice(5, 7)}
              </span>
            </Tip>
          )}
          <button
            onClick={() => focusParcelle(e.idu, { fiche: true })}
            aria-label={`Ouvrir la fiche de la parcelle ${e.idu}`}
            className="inline-flex min-h-[24px] items-center truncate font-mono text-[13px] font-medium text-txt-hi transition-colors duration-quick hover:text-mint"
          >
            {e.idu}
          </button>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          {newEvents > 0 && (
            <Tip tip="Événements non lus sur cette parcelle (cloche)">
              <span className="rounded-full bg-mint/15 px-1.5 py-0.5 text-[9px] font-medium text-mint">
                {newEvents} nouveau{newEvents > 1 ? 'x' : ''}
              </span>
            </Tip>
          )}
          <span aria-hidden className="text-txt-dim/60" data-crm-grip>
            <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor">
              <circle cx="5" cy="3" r="1.2" /><circle cx="9" cy="3" r="1.2" />
              <circle cx="5" cy="7" r="1.2" /><circle cx="9" cy="7" r="1.2" />
              <circle cx="5" cy="11" r="1.2" /><circle cx="9" cy="11" r="1.2" />
            </svg>
          </span>
        </div>
      </div>
      {/* surface · secteur (commune · zone PLU) */}
      <div className="flex flex-wrap items-center gap-1.5">
        {surf != null && (
          <span className="rounded-full border border-line-2 bg-surface-2 px-2 py-0.5 text-[11px] text-txt">
            <b className="tnum font-medium">{fmtM2(surf)}</b>
          </span>
        )}
        <span className="rounded-full border border-line-2 bg-surface-2 px-2 py-0.5 text-[11px] text-txt">
          {e.parcel.commune}{zone ? <span className="ml-1 font-mono text-[10px] text-mint">{zone}</span> : null}
        </span>
      </div>
      {/* statut du courrier rattaché (info, pas un pont) */}
      {e.courrier && (
        <span data-piste-courrier-statut
          className={`-mt-1 inline-block w-max rounded-[5px] border px-1.5 py-px text-[10px] ${clos ? 'border-mint/40 text-mint' : 'border-amber/40 text-amber'}`}>
          ✉ {e.courrier.libelle}
        </span>
      )}
      {/* RETOURS-17 — note AFFICHÉE EN ENTIER, en LECTURE SEULE (clic = ouvrir le détail de la carte,
          section « Notes »). Plus de champ de saisie inline : l'édition vit dans le panneau onEdit.
          Hauteur bornée + défilement interne : une note longue ne casse pas la colonne. */}
      {/* RETOURS-19 (pt 14) — la note s'affiche EN ENTIER, jamais coupée en haut : plus de hauteur
          bornée ni de défilement interne (qui masquait la première ligne). Elle s'enroule librement. */}
      {note && (
        // CHIRURGICAL-FIX-1 (E113) — la note est TRONQUÉE à 4 lignes (line-clamp) : une note longue
        // n'étire plus la carte sur toute la hauteur de la colonne. Le clic ouvre l'édition et montre
        // la note entière (le bouton le fait déjà) ; `title` donne l'aperçu complet au survol.
        <button data-crm-note-edit onClick={(ev) => { stop(ev); onEditNote() }} title={note}
          className="line-clamp-4 w-full whitespace-pre-wrap [overflow-wrap:anywhere] rounded-md px-0 text-left text-[12.5px] leading-snug text-txt transition-colors duration-quick hover:text-txt-hi">
          {note}
        </button>
      )}
      {/* pied : « Ouvrir » (accès au détail/édition) + « Déplacer » (alternative au glisser-déposer)
          + « + Note » (ouvre le détail à la section Notes) si la carte n'en a pas. */}
      <div className="flex items-center gap-2 border-t border-line-2 pt-2.5">
        {/* NU5-FIX-1 (F-2) — le point d'entrée FOCUSABLE de la carte (remplace l'ancien role=button
            sur tout le conteneur) ; ≥ 24 px de haut (F-3). */}
        <button data-crm-ouvrir onClick={(ev) => { stop(ev); onEdit() }}
          aria-label={`Ouvrir le suivi de la parcelle ${e.idu}`}
          className="shrink-0 whitespace-nowrap rounded-md border border-line-2 bg-surface-2 px-2 py-1 text-[11px] text-txt-dim transition-colors duration-quick hover:border-mint/40 hover:text-mint min-h-[24px]">
          Ouvrir
        </button>
        {/* RETOUCHES-1129 (n° 85) — le menu ne rétrécit plus sous sa largeur utile : la flèche n'est plus coupée. */}
        <div className="min-w-max flex-1">
          <DeplacerMenu columns={columns} currentStatus={e.status} onMove={onMove} onRetirer={onArchive} />
        </div>
        {/* RETOURS-18 (pt 18) — bouton « Note » présent sur TOUTES les cartes, quelle que soit la colonne
            (avant : seulement quand la carte n'avait PAS de note). « + Note » si vide, « Note » sinon ;
            les deux ouvrent le détail à la section Notes. */}
        <button data-crm-note-add onClick={(ev) => { stop(ev); onEditNote() }}
          className="shrink-0 whitespace-nowrap rounded-md border border-line-2 bg-surface-2 px-2 py-1 text-[11px] text-txt-dim transition-colors duration-quick hover:border-mint/40 hover:text-mint min-h-[24px]">
          {note ? 'Note' : '+ Note'}
        </button>
      </div>
    </div>
  )
}

/* ── M12 LOT H — dialogue « où déplacer les cartes ? » avant suppression d'une colonne peuplée.
   La boussole produit : une carte ne disparaît JAMAIS en silence — le déplacement est obligatoire. */
function DeleteColumnDialog({ col, others, onCancel, onConfirm }: {
  col: PipelineColumn; others: PipelineColumn[]; onCancel: () => void
  onConfirm: (moveTo: number | null) => void
}) {
  const [target, setTarget] = useState<number | ''>(others[0]?.id ?? '')
  const populated = (col as { cards?: number }).cards ?? 0
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onCancel}>
      <div className="w-full max-w-sm rounded-xl border border-line-2 bg-surface-1 p-5 shadow-elev-2"
        onClick={(ev) => ev.stopPropagation()}>
        <h3 className="font-display text-sm font-bold text-txt-hi">Supprimer « {col.label} »</h3>
        {populated > 0 ? (
          <>
            <p className="mt-2 text-[12px] text-txt-mut">
              Cette colonne contient <span className="text-txt">{populated} carte{populated > 1 ? 's' : ''}</span>.
              Choisissez où les déplacer — aucune carte n'est perdue.
            </p>
            <label className="mt-3 block text-[11px] text-txt-dim">Déplacer les cartes vers</label>
            <Select wrapClassName="mt-1 w-full"
              value={target}
              onChange={(ev) => setTarget(ev.target.value ? Number(ev.target.value) : '')}
              className="w-full rounded-md border border-line-2 bg-surface-2 px-2 py-1.5 text-[12px] text-txt"
            >
              {others.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
            </Select>
          </>
        ) : (
          <p className="mt-2 text-[12px] text-txt-mut">Cette colonne est vide — suppression immédiate.</p>
        )}
        <div className="mt-4 flex justify-end gap-2">
          <Bouton niveau="lien" onClick={onCancel}>Annuler</Bouton>
          <Bouton niveau="primaire" ton="danger"
            onClick={() => onConfirm(populated > 0 ? (target === '' ? null : target) : null)}
            disabled={populated > 0 && target === ''}
          >Supprimer</Bouton>
        </div>
      </div>
    </div>
  )
}

/* M137 — écran d'édition d'une carte : câble ce que le modèle + le PATCH portaient déjà mais que
   AUCUNE UI n'exposait (note, priorité, date de relance, prospection). Tout passe par le PATCH
   existant (cloison compte_id en place). */
function CardEditPanel({ e, meta, onCancel, onSave, onMove, saving, focusNotes }: {
  e: PipelineEntry; meta: PipelineMeta | undefined; onCancel: () => void
  onSave: (body: Record<string, unknown>) => void; onMove: (status: string) => void; saving: boolean
  focusNotes?: boolean   // RETOURS-17 — ouvert depuis « Note » : focus + scroll direct sur la section Notes
}) {
  const { focusParcelle } = useApp()   // CHASSE-NAV-FIX-1 (C-obs1) — ouvrir une fiche = recentrer la carte + fiche
  const pr = e.prospection ?? {}
  const [priority, setPriority] = useState(e.priority)
  const [reminder, setReminder] = useState(e.reminder_date ?? '')
  const [notes, setNotes] = useState(e.notes ?? '')
  // RETOURS-17 — quand le panneau est ouvert via « Note »/« + Note », on amène la section Notes à
  // l'écran et on y place le curseur (fin de texte) : « ouvre la fiche à la section note ».
  const notesRef = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    if (!focusNotes) return
    const t = setTimeout(() => {
      const el = notesRef.current
      if (!el) return
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      el.focus()
      el.setSelectionRange(el.value.length, el.value.length)
    }, 60)
    return () => clearTimeout(t)
  }, [focusNotes])
  const [statutProp, setStatutProp] = useState(pr.statut_proprietaire ?? 'inconnu')
  const [action, setAction] = useState(pr.prochaine_action ?? '')
  const [nom, setNom] = useState(pr.contact_nom ?? '')
  const [tel, setTel] = useState(pr.contact_telephone ?? '')
  const [mail, setMail] = useState(pr.contact_email ?? '')
  const inputCls = 'mt-1 w-full rounded-md border border-line-2 bg-surface-2 px-2 py-1.5 text-[12px] text-txt focus:outline-none'
  const submit = () => onSave({
    priority, notes, reminder_date: reminder,
    prospection: { statut_proprietaire: statutProp, prochaine_action: action,
                   contact_nom: nom, contact_telephone: tel, contact_email: mail },
  })
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onCancel}>
      <div className="flex max-h-[85vh] w-full max-w-md flex-col rounded-xl border border-line-2 bg-surface-1 shadow-elev-2"
        onClick={(ev) => ev.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-line-2 px-5 py-3">
          <button onClick={() => focusParcelle(e.idu, { fiche: true })}
            className="font-mono text-xs font-medium text-txt-hi hover:text-mint">{e.idu}</button>
          <button onClick={onCancel} className="text-txt-dim hover:text-txt" aria-label="Fermer">✕</button>
        </div>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-5 py-4">
          {/* GB-027 (a11y) — déplacer la carte d'étape SANS souris : un sélecteur clavier-accessible
              (le drag-drop reste, ce select est la voie alternative). Déplacement immédiat, comme le drag. */}
          <label className="block text-[11px] text-txt-dim">Étape
            <Select wrapClassName="mt-1 w-full" value={e.status} onChange={(ev) => onMove(ev.target.value)} className={inputCls.replace('mt-1 ', '')}>
              {(meta?.columns ?? []).map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </Select>
          </label>
          <label className="block text-[11px] text-txt-dim">Priorité
            <Select wrapClassName="mt-1 w-full" value={priority} onChange={(ev) => setPriority(ev.target.value)} className={inputCls.replace('mt-1 ', '')}>
              {(meta?.priorities ?? []).map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
            </Select>
          </label>
          <label className="block text-[11px] text-txt-dim">Date de relance
            <input type="date" value={reminder} onChange={(ev) => setReminder(ev.target.value)} className={inputCls} />
          </label>
          <label className="block text-[11px] text-txt-dim">Statut du propriétaire
            <Select wrapClassName="mt-1 w-full" value={statutProp} onChange={(ev) => setStatutProp(ev.target.value)} className={inputCls.replace('mt-1 ', '')}>
              {(meta?.proprietaire_statuts ?? []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
            </Select>
          </label>
          <label className="block text-[11px] text-txt-dim">Prochaine action
            <input value={action} maxLength={2000} onChange={(ev) => setAction(ev.target.value)}
              placeholder="ex. rappeler le propriétaire" className={inputCls} />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="block text-[11px] text-txt-dim">Contact — nom
              <input value={nom} maxLength={2000} onChange={(ev) => setNom(ev.target.value)} className={inputCls} />
            </label>
            <label className="block text-[11px] text-txt-dim">Téléphone
              <input value={tel} maxLength={2000} onChange={(ev) => setTel(ev.target.value)} className={inputCls} />
            </label>
          </div>
          <label className="block text-[11px] text-txt-dim">Email
            <input value={mail} maxLength={2000} onChange={(ev) => setMail(ev.target.value)} className={inputCls} />
          </label>
          <label className="block text-[11px] text-txt-dim">Notes
            <textarea ref={notesRef} data-crm-notes value={notes} maxLength={4000} rows={3} onChange={(ev) => setNotes(ev.target.value)}
              className={`${inputCls} resize-none`} />
          </label>
          {/* RETOURS-19 (pt 14) — la mention « Contact saisi manuellement — … aucune donnée
              propriétaire automatiquement » est RETIRÉE (demande Vic). */}
        </div>
        <div className="flex justify-end gap-2 border-t border-line-2 px-5 py-3">
          <Bouton niveau="lien" onClick={onCancel}>Annuler</Bouton>
          <Bouton niveau="primaire" ton="vert" onClick={submit} disabled={saving}>
            {saving ? '…' : 'Enregistrer'}</Bouton>
        </div>
      </div>
    </div>
  )
}

export function Kanban() {
  const qc = useQueryClient()
  const { setToast } = useApp()
  const meta = useQuery({ queryKey: ['pipeline-meta'], queryFn: getPipelineMeta })
  const entries = useQuery({ queryKey: ['pipeline'], queryFn: getPipeline })
  const evCount = useQuery({ queryKey: ['events-count'], queryFn: getEventsCount, refetchInterval: 60_000 })
  const [dragId, setDragId] = useState<number | null>(null)
  const [overCol, setOverCol] = useState<string | null>(null)
  const [editMode, setEditMode] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editLabel, setEditLabel] = useState('')
  const [pendingDelete, setPendingDelete] = useState<PipelineColumn | null>(null)
  // M137 — archivage réversible : confirmation avant d'archiver, panneau pour consulter/restaurer.
  const [pendingArchive, setPendingArchive] = useState<PipelineEntry | null>(null)
  const [showArchived, setShowArchived] = useState(false)
  const [editingEntryId, setEditingEntryId] = useState<number | null>(null)   // M137 — écran d'édition de carte
  const [editToNotes, setEditToNotes] = useState(false)                           // RETOURS-17 — ouvert via « Note » → section Notes
  const [search, setSearch] = useState('')                                        // GB-027 — recherche CRM
  const archived = useQuery({ queryKey: ['pipeline-archived'], queryFn: getArchivedPipeline, enabled: showArchived })
  // QA-46 (M13-C) : le kanban NE DÉFILE PLUS horizontalement (barre de scroll proscrite). Les
  // colonnes qui ne tiennent pas côte à côte sont paginées : on affiche une FENÊTRE de COLS_PAR_VUE
  // colonnes qui remplissent la largeur (flex-1), et deux flèches ‹ › font glisser la fenêtre.
  // Le drag-drop reste possible vers toute colonne visible ; pour une colonne hors fenêtre, on
  // pagine d'abord. Choix consigné au rapport (mandat : « pas une barre horizontale »).
  const COLS_PAR_VUE = 5
  const [winStart, setWinStart] = useState<number | null>(null)
  // M13-B3 : plus AUCUN window.prompt/confirm — ajout inline + dialogue de réinitialisation en DA.
  const [adding, setAdding] = useState(false)
  const [newColLabel, setNewColLabel] = useState('')
  const [confirmReset, setConfirmReset] = useState(false)
  // M137 (C1) — optimistic + rollback + toast : un état affiché que le serveur n'a PAS confirmé ne
  // persiste jamais. onMutate applique localement + snapshot ; onError restaure le snapshot + prévient.
  const move = useMutation({
    mutationFn: ({ id, status }: { id: number; status: string }) => patchPipeline(id, { status }),
    onMutate: async ({ id, status }) => {
      await qc.cancelQueries({ queryKey: ['pipeline'] })
      const prev = qc.getQueryData<PipelineEntry[]>(['pipeline'])
      qc.setQueryData<PipelineEntry[]>(['pipeline'], (old) => old?.map((x) => (x.id === id ? { ...x, status } : x)))
      return { prev }
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(['pipeline'], ctx.prev)
      setToast('Déplacement échoué — la carte est revenue à son étape.')
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['pipeline'] }),
  })
  const archive = useMutation({
    mutationFn: (id: number) => archivePipeline(id),
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: ['pipeline'] })
      const prev = qc.getQueryData<PipelineEntry[]>(['pipeline'])
      qc.setQueryData<PipelineEntry[]>(['pipeline'], (old) => old?.filter((x) => x.id !== id))
      return { prev }
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(['pipeline'], ctx.prev)
      setToast("Archivage échoué — la carte est toujours là.")
    },
    onSuccess: () => {
      setToast('Carte archivée. Pour la restaurer, ouvrez la fiche parcelle et ajoutez-la au CRM.')
      qc.invalidateQueries({ queryKey: ['pipeline-parcel'] })
    },
    onSettled: () => {
      setPendingArchive(null)
      qc.invalidateQueries({ queryKey: ['pipeline'] })
      qc.invalidateQueries({ queryKey: ['pipeline-archived'] })
    },
  })
  const restore = useMutation({
    mutationFn: (id: number) => restorePipeline(id),
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: ['pipeline-archived'] })
      const prev = qc.getQueryData<PipelineEntry[]>(['pipeline-archived'])
      qc.setQueryData<PipelineEntry[]>(['pipeline-archived'], (old) => old?.filter((x) => x.id !== id))
      return { prev }
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(['pipeline-archived'], ctx.prev)
      setToast('Restauration échouée — réessayez.')
    },
    onSuccess: () => setToast('Carte restaurée.'),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['pipeline'] })
      qc.invalidateQueries({ queryKey: ['pipeline-archived'] })
    },
  })
  // M137 Lot 3 — édition de carte (note/priorité/relance/prospection) via le PATCH existant.
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) => patchPipeline(id, body),
    onMutate: async ({ id, body }) => {
      await qc.cancelQueries({ queryKey: ['pipeline'] })
      const prev = qc.getQueryData<PipelineEntry[]>(['pipeline'])
      qc.setQueryData<PipelineEntry[]>(['pipeline'], (old) => old?.map((x) => (x.id === id
        ? { ...x, ...body, prospection: { ...(x.prospection ?? {}), ...((body.prospection as Record<string, string>) ?? {}) } }
        : x)))
      return { prev }
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(['pipeline'], ctx.prev)
      setToast('Édition échouée — vos changements ne sont pas enregistrés.')
    },
    onSuccess: () => { setEditingEntryId(null); setToast('Carte mise à jour.') },
    onSettled: () => qc.invalidateQueries({ queryKey: ['pipeline'] }),
  })
  // M12 LOT H — mutations colonnes (invalident meta + pipeline : le remap de cartes est visible)
  const invalidateAll = () => {
    qc.invalidateQueries({ queryKey: ['pipeline-meta'] })
    qc.invalidateQueries({ queryKey: ['pipeline'] })
  }
  // M137 (C1) — un échec de mutation ne tombe plus dans le vide : message visible (les mutations de
  // colonnes invalident au succès, sans optimistic, donc pas de rollback à faire — juste prévenir).
  const onColError = () => setToast("Action sur la colonne échouée — réessayez.")
  const addCol = useMutation({
    mutationFn: (label: string) => createCrmColumn(label),
    onSuccess: () => { setAdding(false); setNewColLabel(''); invalidateAll() }, onError: onColError,
  })
  const renameCol = useMutation({
    mutationFn: ({ id, label }: { id: number; label: string }) => renameCrmColumn(id, label),
    onSuccess: () => { setEditingId(null); invalidateAll() }, onError: onColError,
  })
  const reorderCol = useMutation({ mutationFn: (order: number[]) => reorderCrmColumns(order), onSuccess: invalidateAll, onError: onColError })
  const delCol = useMutation({
    mutationFn: ({ id, moveTo }: { id: number; moveTo: number | null }) => deleteCrmColumn(id, moveTo),
    onSuccess: () => { setPendingDelete(null); invalidateAll() }, onError: onColError,
  })
  const resetCols = useMutation({ mutationFn: () => resetCrmColumns(), onSuccess: () => { setConfirmReset(false); invalidateAll() }, onError: onColError })

  if (meta.isError || entries.isError) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <ErrorState message="Pipeline inaccessible"
          hint="Le serveur ne répond pas — vos données sont intactes, seule la connexion est en cause."
          retry={() => { meta.refetch(); entries.refetch() }} />
      </div>
    )
  }

  const cols = meta.data?.columns ?? []
  // GB-027 — RECHERCHE CRM (nom, commune, IDU, société), insensible à la CASSE et aux ACCENTS. Les
  // entrées sont déjà toutes chargées → simple filtre client, aucun aller-retour serveur.
  const fold = (s: unknown) => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  const q = fold(search).trim()
  const matchSearch = (e: PipelineEntry) => !q || [
    e.idu, e.parcel?.commune, e.projet?.nom, e.prospection?.contact_nom,
    e.proprietaire_public?.type === 'personne_morale' ? e.proprietaire_public.denomination : '',
  ].some((f) => fold(f).includes(q))
  const allEntries = entries.data ?? []
  const matchingEntries = q ? allEntries.filter(matchSearch) : allEntries
  const byCol = (key: string) => matchingEntries.filter((entry) => entry.status === key)
  const cardCount = (key: string) => byCol(key).length
  // Fenêtre paginée (QA-46) : quand il y a plus de COLS_PAR_VUE colonnes, on n'en montre qu'une
  // tranche. maxStart = dernier décalage laissant une fenêtre pleine ; start est borné.
  const paginated = cols.length > COLS_PAR_VUE
  const maxStart = Math.max(0, cols.length - COLS_PAR_VUE)
  const editingEntry = entries.data?.find((entry) => entry.id === editingEntryId)
  const matchingStages = new Set(q ? matchingEntries.map((entry) => entry.status) : [])
  const firstMatch = q ? cols.findIndex((col) => matchingStages.has(col.key)) : 0
  const start = Math.min(winStart ?? Math.max(0, firstMatch), maxStart)
  const visibleCols = paginated ? cols.slice(start, start + COLS_PAR_VUE) : cols
  // CHASSE-APP-FIX-2 (point 6) — déplacer une carte vers une colonne HORS fenêtre (menu « Déplacer
  // vers… ») la faisait disparaître de l'écran : il fallait paginer à la main pour la retrouver. On
  // fait désormais DÉFILER la fenêtre jusqu'à la colonne de destination après le déplacement.
  const revealCol = (status: string) => {
    const idx = cols.findIndex((c) => c.key === status)
    if (idx < 0 || !paginated) return
    setWinStart((s) => {
      const cur = Math.min(s ?? start, maxStart)
      if (idx < cur) return idx
      if (idx > cur + COLS_PAR_VUE - 1) return Math.min(maxStart, idx - COLS_PAR_VUE + 1)
      return cur
    })
  }
  const moveAndReveal = (id: number, status: string) => {
    move.mutate({ id, status }, { onSuccess: () => revealCol(status) })
  }
  // NU-F-010 — le dialogue de suppression lit le compteur NON filtré par la recherche. `/pipeline` ne
  // sert que les cartes actives (archived_at IS NULL) → ce compte est EXACTEMENT celui de la garde
  // backend `_cards_in` (NU-F-009). Sans ça, une recherche masquant les cartes faisait croire « 0 carte
  // · suppression immédiate » puis le backend refusait (422 muet) : colonne jamais supprimable.
  const cardCountAll = (key: string) => (entries.data ?? []).filter((e) => e.status === key).length

  const startEdit = (c: PipelineColumn) => { setEditingId(c.id ?? null); setEditLabel(c.label) }
  const commitEdit = () => {
    if (editingId != null && editLabel.trim()) renameCol.mutate({ id: editingId, label: editLabel.trim() })
    else setEditingId(null)
  }
  const doAdd = () => { setAdding(true); setNewColLabel('') }
  const commitAdd = () => {
    const label = newColLabel.trim()
    if (label) addCol.mutate(label)
    else setAdding(false)
  }
  const moveCol = (idx: number, dir: -1 | 1) => {
    const ids = cols.map((c) => c.id!).filter((i) => i != null)
    const j = idx + dir
    if (j < 0 || j >= ids.length) return
    ;[ids[idx], ids[j]] = [ids[j], ids[idx]]
    reorderCol.mutate(ids)
  }
  // colonne enrichie du nombre de cartes (le dialogue de suppression en a besoin)
  const withCounts = cols.map((c) => ({ ...c, cards: cardCount(c.key) })) as (PipelineColumn & { cards: number })[]

  return (
    <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
      <div className="flex shrink-0 flex-wrap items-baseline justify-between gap-2 px-4 pt-5 sm:px-6">
        <div>
          <h2 className="font-display text-lg font-bold text-txt-hi">CRM — pipeline de prospection</h2>
          {/* RETOURS-16 (point 8) — la phrase « N parcelles suivies · glisser… · ajout depuis la
              fiche (+ CRM) » est retirée (décision Vic). Le titre suffit. */}
        </div>
        {/* H (M12) : barre d'édition des colonnes (personnaliser/ajouter/réinitialiser). */}
        <div className="flex shrink-0 items-center gap-2">
          {/* GB-027 — recherche CRM (nom, commune, IDU, société), accents insensibles, filtre client. */}
          <input value={search} onChange={(ev) => { setSearch(ev.target.value); setWinStart(null) }} type="search"
            placeholder="Rechercher (nom, commune, IDU…)" aria-label="Rechercher dans le CRM"
            className="w-44 rounded-md border border-line-2 bg-surface-2 px-2 py-1 text-[11px] text-txt placeholder:text-txt-dim focus:outline-none" />
          {/* QA-46 (M13-C) : pagination par FLÈCHES (plus de défilement horizontal). Les flèches
              n'apparaissent que si toutes les colonnes ne tiennent pas dans la fenêtre. */}
          {q && <span role="status" className="text-xs text-txt-mut">{matchingEntries.length} résultat{matchingEntries.length > 1 ? 's' : ''}</span>}
          {paginated && (
            <span className="flex shrink-0 items-center gap-1.5">
              {/* DA-FIX-4 verif (task 2) — icônes du kanban en Bouton icone 32. */}
              <Bouton icone niveau="secondaire" ton="vert"
                onClick={() => setWinStart(Math.max(0, start - 1))}
                disabled={start === 0}
                aria-label="Colonnes précédentes">‹</Bouton>
              <span className="whitespace-nowrap font-mono text-[10.5px] text-txt-mut">
                {start + 1}–{Math.min(start + COLS_PAR_VUE, cols.length)} / {cols.length}
              </span>
              <Bouton icone niveau="secondaire" ton="vert"
                onClick={() => setWinStart(Math.min(maxStart, start + 1))}
                disabled={start >= maxStart}
                aria-label="Colonnes suivantes">›</Bouton>
            </span>
          )}
          {editMode && (
            <>
              {/* M13-B3 : ajout INLINE (plus de window.prompt) — le champ apparaît ici,
                  Entrée valide, Échap annule, la colonne apparaît immédiatement (invalidateAll). */}
              {adding ? (
                <span className="flex items-center gap-1">
                  <input
                    autoFocus
                    value={newColLabel}
                    onChange={(ev) => setNewColLabel(ev.target.value)}
                    onKeyDown={(ev) => { if (ev.key === 'Enter') commitAdd(); if (ev.key === 'Escape') { setAdding(false); setNewColLabel('') } }}
                    placeholder="Nom de la colonne…"
                    maxLength={80}
                    className="w-40 rounded-md border border-mint/50 bg-surface-2 px-2 py-1 text-[11px] text-txt focus:outline-none"
                    aria-label="Nom de la nouvelle colonne"
                  />
                  <Bouton niveau="primaire" ton="vert" onClick={commitAdd} disabled={!newColLabel.trim() || addCol.isPending}
                    >{addCol.isPending ? '…' : 'Ajouter'}</Bouton>
                  <Bouton niveau="lien" onClick={() => { setAdding(false); setNewColLabel('') }}>Annuler</Bouton>
                </span>
              ) : (
                <Bouton niveau="secondaire" ton="vert" onClick={doAdd}>+ Colonne</Bouton>
              )}
              <Bouton niveau="secondaire" ton="danger" onClick={() => setConfirmReset(true)}>Réinitialiser</Bouton>
            </>
          )}
          {/* RETOURS-16 (point 7) — bouton « Archivées » retiré du CRM (décision Vic). Le panneau
              d'archives (restauration) reste au dépôt mais n'a plus d'entrée dans la barre. */}
          <Bouton niveau="secondaire" ton="vert"
            onClick={() => { setEditMode((v) => !v); setEditingId(null) }}
          >{editMode ? 'Terminé' : 'Personnaliser'}</Bouton>
        </div>
      </div>
      <div className="relative mt-4 min-h-0 flex-1">
        {/* QA-46 (M13-C) : plus de `overflow-x-auto`. Les colonnes de la fenêtre visible sont
            `flex-1 basis-0 min-w-0` — elles se PARTAGENT la largeur, aucune barre horizontale.
            G6 (M12) : items-start préservé (une colonne vide ne s'étire pas sur toute la hauteur). */}
        <div data-crm-cols className="flex h-full items-start gap-3 overflow-x-clip px-4 pb-5 sm:px-6">
        {meta.isLoading && <div className="p-2"><Squelette lignes={4} /></div>}
        {visibleCols.map((c) => {
          const idx = cols.indexOf(c)
          const items = byCol(c.key)
          const accent = TONE_ACCENT[c.tone ?? ''] ?? '#5C7268'
          return (
            <div
              key={c.key}
              onDragOver={(ev) => { ev.preventDefault(); setOverCol(c.key) }}
              onDragLeave={() => setOverCol((o) => (o === c.key ? null : o))}
              onDrop={(ev) => {
                ev.preventDefault()
                setOverCol(null)
                if (dragId != null) move.mutate({ id: dragId, status: c.key })
                setDragId(null)
              }}
              className={`flex max-h-full min-w-0 flex-1 basis-0 flex-col rounded-xl border bg-surface-1 shadow-elev-1 transition-colors duration-quick ${
                overCol === c.key ? 'border-mint ring-1 ring-mint/40' : 'border-transparent'}`}
            >
              <div className="flex shrink-0 items-center gap-2 px-3 py-2.5">
                <span className="h-1.5 w-1.5 rounded-full" style={{ background: accent }} />
                {editMode && editingId === c.id ? (
                  <input
                    autoFocus
                    value={editLabel}
                    onChange={(ev) => setEditLabel(ev.target.value)}
                    onBlur={commitEdit}
                    onKeyDown={(ev) => { if (ev.key === 'Enter') commitEdit(); if (ev.key === 'Escape') setEditingId(null) }}
                    className="min-w-0 flex-1 rounded border border-mint/40 bg-surface-2 px-1 py-0.5 text-[11px] text-txt"
                    aria-label="Renommer la colonne"
                  />
                ) : (
                  <button
                    disabled={!editMode}
                    onClick={() => editMode && startEdit(c)}
                    className={`min-w-0 flex-1 truncate text-left text-[11px] font-medium text-txt ${editMode ? 'cursor-text hover:text-mint' : 'cursor-default'}`}
                  >{c.label}</button>
                )}
                {!editMode && <span className="ml-auto font-mono text-[11px] text-txt-dim">{items.length}</span>}
                {editMode && (
                  <span className="ml-auto flex shrink-0 items-center gap-0.5">
                    <Bouton icone niveau="secondaire" ton="vert" onClick={() => moveCol(idx, -1)} disabled={idx === 0}
                      aria-label="Déplacer la colonne à gauche">←</Bouton>
                    <Bouton icone niveau="secondaire" ton="vert" onClick={() => moveCol(idx, 1)} disabled={idx === cols.length - 1}
                      aria-label="Déplacer la colonne à droite">→</Bouton>
                    <Bouton icone niveau="secondaire" ton="danger"
                      onClick={() => setPendingDelete({ ...withCounts[idx], cards: cardCountAll(withCounts[idx].key) } as PipelineColumn)}
                      disabled={cols.length <= 1}
                      aria-label="Supprimer la colonne">✕</Bouton>
                  </span>
                )}
              </div>
              {/* G6 (M12) : min-h modeste = zone de dépôt confortable pour une colonne vide, sans
                  la colonne géante de ~800 px. Une colonne pleine défile en interne (max-h-full). */}
              {/* MINI-CORRECTIONS-2 (pt 33) — `pt-2.5` ajouté : sans espace en haut, la 1ʳᵉ carte était
                  collée sous l'en-tête de colonne et son bord supérieur (ring/ombre/badge) était coupé
                  par `overflow-y-auto`. L'espace la dégage. */}
              <div className="flex min-h-[72px] flex-1 flex-col gap-2.5 overflow-y-auto overflow-x-clip px-2.5 pb-2.5 pt-2.5">
                {items.map((e) => (
                  <Card key={e.id} e={e} onDragStart={() => setDragId(e.id)}
                    newEvents={evCount.data?.par_parcelle[e.idu] ?? 0}
                    onArchive={() => setPendingArchive(e)}
                    onEdit={() => { setEditToNotes(false); setEditingEntryId(e.id) }}
                    onEditNote={() => { setEditToNotes(true); setEditingEntryId(e.id) }}
                    columns={meta.data?.columns ?? []}
                    onMove={(status) => moveAndReveal(e.id, status)} />
                ))}
                {items.length === 0 && (
                  /* DA §8 — colonne vide PARLANTE (dit quoi faire), pas un « vide » muet. */
                  <EmptyState className="empty px-2 py-6" title="Aucune parcelle" hint="glissez-en une ici" />
                )}
              </div>
            </div>
          )
        })}
        </div>
      </div>
      {pendingDelete && (
        <DeleteColumnDialog
          col={pendingDelete}
          others={withCounts.filter((c) => c.id !== pendingDelete.id)}
          onCancel={() => setPendingDelete(null)}
          onConfirm={(moveTo) => delCol.mutate({ id: pendingDelete.id!, moveTo })}
        />
      )}
      {/* M13-B3 : réinitialisation confirmée par un dialogue en DA LABUSE (plus de window.confirm). */}
      {confirmReset && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setConfirmReset(false)}>
          <div className="w-full max-w-sm rounded-xl border border-line-2 bg-surface-1 p-5 shadow-elev-2"
            onClick={(ev) => ev.stopPropagation()}>
            <h3 className="font-display text-sm font-bold text-txt-hi">Réinitialiser le kanban</h3>
            <p className="mt-2 text-[12px] text-txt-mut">
              Restaurer le kanban LABUSE par défaut ? Toutes les cartes seront replacées dans la
              première colonne — aucune n'est perdue.
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <Bouton niveau="lien" onClick={() => setConfirmReset(false)}>Annuler</Bouton>
              <Bouton niveau="primaire" ton="danger" onClick={() => resetCols.mutate()} disabled={resetCols.isPending}>
                {resetCols.isPending ? '…' : 'Réinitialiser'}</Bouton>
            </div>
          </div>
        </div>
      )}
      {/* M137 — écran d'édition d'une carte (note/priorité/relance/prospection) via le PATCH existant. */}
      {editingEntry && (
        <CardEditPanel
          e={editingEntry}
          meta={meta.data}
          saving={patch.isPending}
          focusNotes={editToNotes}
          onCancel={() => setEditingEntryId(null)}
          onSave={(body) => patch.mutate({ id: editingEntry.id, body })}
          onMove={(status) => moveAndReveal(editingEntry.id, status)}
        />
      )}
      {/* M137 — confirmation avant ARCHIVAGE (réversible, mais on prévient : la carte quitte le tableau). */}
      {pendingArchive && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setPendingArchive(null)}>
          <div className="w-full max-w-sm rounded-xl border border-line-2 bg-surface-1 p-5 shadow-elev-2"
            onClick={(ev) => ev.stopPropagation()}>
            <h3 className="font-display text-sm font-bold text-txt-hi">Archiver cette carte</h3>
            <p className="mt-2 text-[12px] text-txt-mut">
              <span className="font-mono text-txt">{pendingArchive.idu.slice(8)}</span> quitte le tableau
              avec ses notes et sa prospection conservées. Pour la restaurer, ouvrez sa fiche
              parcelle et choisissez une colonne dans « + CRM ».
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <Bouton niveau="lien" onClick={() => setPendingArchive(null)}>Annuler</Bouton>
              <Bouton niveau="primaire" ton="danger" onClick={() => archive.mutate(pendingArchive.id)} disabled={archive.isPending}>
                {archive.isPending ? '…' : 'Archiver'}</Bouton>
            </div>
          </div>
        </div>
      )}
      {/* M137 — panneau des cartes ARCHIVÉES : consulter + restaurer. Aucune purge automatique. */}
      {showArchived && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setShowArchived(false)}>
          <div className="flex max-h-[80vh] w-full max-w-md flex-col rounded-xl border border-line-2 bg-surface-1 p-5 shadow-elev-2"
            onClick={(ev) => ev.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h3 className="font-display text-sm font-bold text-txt-hi">Cartes archivées</h3>
              <button onClick={() => setShowArchived(false)} className="text-txt-dim hover:text-txt" aria-label="Fermer">✕</button>
            </div>
            <div className="mt-3 min-h-0 flex-1 space-y-2 overflow-y-auto">
              {archived.isLoading && <Squelette lignes={3} />}
              {archived.data?.length === 0 && <EmptyState title="Aucune carte archivée." />}
              {(archived.data ?? []).map((e) => (
                <div key={e.id} className="flex items-center gap-2 rounded-lg border border-line-2 bg-surface-3 px-3 py-2">
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-mono text-xs text-txt-hi">{e.idu.slice(8)}</div>
                    <div className="truncate text-[10.5px] text-txt-mut">{e.parcel.commune}</div>
                  </div>
                  <Bouton niveau="secondaire" ton="vert" onClick={() => restore.mutate(e.id)} disabled={restore.isPending}
                    className="shrink-0">
                    Restaurer</Bouton>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
