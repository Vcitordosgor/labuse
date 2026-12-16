import { motifTuileSdp } from '../../lib/tuileSdp'
import { useContraintesParcelle } from '../../lib/contraintesParcelle'
import { estLigneErCascade, frrClasse, frrVerdict } from '../../lib/dispositifs'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Tip } from '../Tip'
import { Bouton } from '../ui/Bouton'
import { Badge } from '../ui/Badge'
import { Chevron } from '../ui/Chevron'
import { Select } from '../ui/Select'   // U3 (RECETTE-OUTILS-4) — menu déroulant partagé
import { useEffect, useMemo, useState, useRef, type ReactNode } from 'react'
import { addToPipeline, ajouterParcelle, ApiError, archivePipeline, createProjet, docDossierUrl, getDossierStatut, getFaisabilite, getFiche, getGabarit, getParcelExposition, getPipelineForParcel, getPipelineMeta, getProjets, getWatch, is429, messageChargement, modParcelleTitulaires, patchPipeline, postSignalement, projetsPourParcelle, toggleWatch } from '../../lib/api'
// DOCS-FIX-1 (P3/P4) — ouverture propre des documents de la fiche (fetch + blob + attente + erreur FR
// au toast), le MÊME comportement que la page Docs et que le Bilan. Plus de lien <a> qui ouvre un
// onglet blanc puis du JSON sur erreur. P11 — URLs par les builders encodés (docDossierUrl…), plus de littéral.
import { useOuvrirDocument } from '../../lib/ouvrirDocument'
import { verdictMeta } from '../../lib/status'
import { AnalyseLabuseCard } from './AnalyseLabuseCard'   // RETOURS-14 P1 — carte « Analyse LABUSE » extraite (testable), affiche la version servie
import { fmtInt, fmtDec, fmtM2, fmtDateNum, fmtLibelleBrut, fmtPctConsomme, iduComplet, deShout } from '../../lib/format'
import { surfaceTerrain, surfaceDessin, surfaceSource } from '../../lib/surface'
import { layerLabel } from '../../lib/layers'
import { CLIENT } from '../../lib/strings'
import { Chargement, Squelette } from '../Loading'
import { EmptyState, ErrorState, ParcelleIntrouvable } from '../States'
import { estParcelleIntrouvable, messageParcelleIntrouvable } from '../../lib/parcelleIntrouvable'
import { DeplacerMenu } from '../crm/DeplacerMenu'   // DA-FIX-5c — menu « Déplacer vers… » partagé (kanban CRM)
import { AskBar } from './AskBar'
import { GabaritLine } from './GabaritLine'
import { cadastreGeoportailUrl, errialUrl, googleEarthUrl, googleMapsUrl, pagesJaunes } from './liensExternes'
import { LogoCadastre, LogoPagesJaunes, LogoGoogleMaps, LogoGeorisques, LogoGoogleEarth } from './logosServices'
import { PourquoiPasTab } from './PourquoiPas'
import { ScoreV2Block } from './ScoreV2Block'
import { BlocIndisponible } from './BlocIndisponible'
import { CoproprietesBlock } from './CoproprietesBlock'
import { ProprietaireHistorique } from './ProprietaireHistorique'
import type { NoteClassement, Onglet } from '../../lib/types'
import { useApp } from '../../store/useApp'
import { OutilCase, GrilleOutils } from '../shared/GrilleOutils'   // PROJETS-V5 (E9) — case d'outil partagée (tuile Dossier du pied) ; COCORICO-1 pt 8 — grille 4 colonnes du pied
import { IC, FicheAccordionCtx, RefDrawer, MicroPastilles, RateLimit429, Line, EligibiliteReplie, PorteOutil, FactRow, FactNote, Vigilance } from './primitives'
import { HauteurAVerifierPotentiel } from './HauteurAVerifierPotentiel'
// FICHE-RANGEMENT-2 Lot 1 — LE BASCULEMENT : la fiche est recomposée en 11 sections PAR NATURE,
// chacune un RefDrawer inline qui COMPOSE les blocs feuilles (extraits aux étapes 3a-3c). Les
// sections « fourre-tout » ConstructibiliteSection / LeBienSection sont dissoutes ; les quatre
// sections encore mono-nature (Risques, Réseaux, Marché, Quartier) restent des composants réutilisés.
// IMPLANTATION-2 (LOT C) — la fiche ne REND plus le panneau de calcul FaisabiliteTab : elle offre un
// bouton « Étude de faisabilité → » vers l'outil (M22). Le composant reste RÉ-EXPORTÉ (ci-dessous)
// pour CalculetteFonciere et les tests de non-régression du panneau, mais n'est plus monté ici.
import { libellePotentielNonChiffre, TaxeAmenagementBlock, RtaaFromBilan, DispositifsBody, ModeBBody } from './constructibilite'
import { BatiBlock, FiliationBlock } from './leBien'
// KELFONCIER-FIX-2 (Partie B) — les formes de la maquette v3 (Verdict · Tuiles · BarreEmpilée…).
import { Verdict, BarreEmpilee, type Part, Lignes, Ligne, AllerPlusLoin, type OutilAPL, Case, InfoI, Repli } from './formes'
import { RisquesSection } from './risques'
import { MarcheSection } from './marche'
import { ReseauxSection, EquipementsBadges } from './reseaux'
import { ProfilAltimetrique } from './ProfilAltimetrique'   // RETOURS-13 P6
import { ComprendreAnalyse } from '../panel/LeftPanel'   // ECRANS-NOV-1 §1 — « Comprendre l'analyse » (carte d'analyse)
import { AutourSection } from './autour'
import { ReglementPluBlock } from './blocks'   // FICHE-RANGEMENT-2 Lot 1 — extraits (cycle-free)
export { Calculette, FaisabiliteTab } from './constructibilite'

// FICHES-V9 (LOT D) — SIRENE sert les adresses/noms en CAPITALES ; on remet en casse normale (planche
// Identité). Les types de voie courants restent en minuscules (« 25 avenue Paul Julius Benard »).
const _VOIES = new Set(['avenue', 'rue', 'boulevard', 'chemin', 'impasse', 'allee', 'allée', 'place', 'route', 'lotissement', 'residence', 'résidence', 'quartier', 'ruelle', 'passage', 'cours', 'voie', 'sentier', 'traverse'])
const casseNormale = (s: string): string =>
  s.toLowerCase().replace(/(^|[\s\-'’])(\p{L}[\p{L}]*)/gu, (_, sep: string, mot: string) =>
    sep + (sep && /\s/.test(sep) && _VOIES.has(mot) ? mot : mot.charAt(0).toUpperCase() + mot.slice(1)))

// FICHES-V9 (LOT D) — boussole d'exposition (planche Terrain) : rose des vents + aiguille vers l'azimut
// servi (RGE ALTI), 0 = Nord, sens horaire. Aucune donnée inventée (aiguille = aspect_deg servi).
const Boussole = ({ deg }: { deg: number }) => (
  <svg width="54" height="54" viewBox="0 0 56 56" aria-hidden style={{ flex: 'none' }}>
    <circle cx="28" cy="28" r="23" fill="none" stroke="var(--line-2)" strokeWidth="1" />
    <text x="28" y="12" textAnchor="middle" fontSize="8" fill="var(--txt-dim)">N</text>
    <text x="28" y="52" textAnchor="middle" fontSize="8" fill="var(--txt-dim)">S</text>
    <text x="50" y="31" textAnchor="middle" fontSize="8" fill="var(--txt-dim)">E</text>
    <text x="6" y="31" textAnchor="middle" fontSize="8" fill="var(--txt-dim)">O</text>
    <g transform={`rotate(${deg} 28 28)`}>
      <path d="M28 10 L32 29 L28 25 L24 29 Z" fill="var(--mint)" />
    </g>
  </svg>
)
export type { CalcResult } from './constructibilite'


// FICHE-RANGEMENT-2 Lot 1 — le tiroir client « Données et méthode » est RETIRÉ (métrologie de
// complétude = lecture admin/Circuit, pas cliente) : IcdBlockView supprimé (0-caller côté fiche).
// Le payload `f.icd` reste servi par le back (disponible côté admin).

// ECRANS-NOV-1 §1 — L'ORDRE ET LES NOMS DES SECTIONS SONT LUS DE declarations/fiche/sections.yaml
// (le MIROIR du Dossier PDF), injectés au build en VITE_FICHE_SECTIONS (cf. vite.config.ts) — plus
// codés en dur ici. La fiche range ses tiroirs via `SECTION_ORDER` (flex `order`) ; `SECTION_LABELS`
// (id → libellé, pour tagger le signalement avec « la section ouverte ») en dérive. Ordre servi :
// Identité · Urbanisme · Potentiel · Risques et environnement · Terrain · Bâti · Réseaux et desserte ·
// Marché · Fiscalité et dispositifs · Quartier · (Limites et sources = le pied : mentions + signalement).
const FICHE_SECTIONS: { id: string; titre: string }[] = (() => {
  try { return JSON.parse(import.meta.env.VITE_FICHE_SECTIONS ?? '[]') as { id: string; titre: string }[] }
  catch { return [] }
})()
const SECTION_LABELS: Record<string, string> = Object.fromEntries(FICHE_SECTIONS.map((s) => [s.id, s.titre]))
// FICHES-V9 (Lot B) — l'ORDRE DE LA FICHE est désormais celui de la maquette v9, piloté UNIQUEMENT
// côté front (le YAML sections.yaml reste la source du Dossier PDF côté serveur et n'est pas touché).
// Cible : 1 Identité · 2 Terrain et bâti (fusion terrain+bâti) · 3 Réseaux · 4 Urbanisme · 5 Risques ·
// 6 Fiscalité · 7 Marché · 8 Quartier · 9 Potentiel. Le pied reste à order 99 (après tout).
// La section « bati » est fondue dans « terrain » (même order) ; elle n'est plus rendue à part.
const SECTION_ORDER_V9: Record<string, number> = {
  identite: 1, terrain: 2, bati: 2, reseaux: 3, urbanisme: 4, risques: 5,
  fiscalite: 6, marche: 7, quartier: 8, potentiel: 9,
}
// l'ordre d'une section par son id (sections absentes de la cible → poussées en fin, avant le pied).
const ordreSection = (id: string): number => SECTION_ORDER_V9[id] ?? 50

// ── M9 lot 3 — Signaler une erreur (file de QA humaine, aucune action automatique) ──
const SIGNALEMENT_TYPES: [string, string][] = [
  ['faux_positif', 'Erreur de détection (piscine, PV…)'], ['zonage', 'Zonage PLU'],
  ['bati', 'Bâti / occupation'], ['adresse', 'Adresse'], ['proprietaire', 'Propriétaire'],
  ['risque', 'Risque'], ['score', 'Score / verdict'], ['viabilisation', 'Viabilisation'], ['autre', 'Autre'],
]
// RETOURS-11 F2 — le signalement de fiche porte l'IDU, la SECTION ouverte et (côté Produit) le
// type « Donnée ». La section arrive pré-remplie dans le champ concerné (éditable) : le signalement
// atterrit dans Produit avec la mention « parcelle <IDU> — <Section> ».
function SignalerErreur({ idu, section }: { idu: string; section?: string | null }) {
  const [open, setOpen] = useState(false)
  const [type, setType] = useState('faux_positif')
  const [champ, setChamp] = useState(section ?? '')
  const [commentaire, setCommentaire] = useState('')
  // La section ouverte change pendant qu'on lit la fiche → on garde le champ à jour tant que
  // l'utilisateur n'a pas ouvert le formulaire (une fois ouvert, on ne réécrit plus sa saisie).
  useEffect(() => { if (!open) setChamp(section ?? '') }, [section, open])
  const m = useMutation({ mutationFn: () => postSignalement({ idu, type_erreur: type, champ: champ || undefined, commentaire: commentaire || undefined }) })
  if (m.isSuccess) {
    return (
      <div data-signalement-ok className="card-elev px-3 py-2.5 text-[11px] text-txt-mut">
        ✓ Signalement enregistré (n°{m.data.id}) — merci. Il sera revu manuellement.
      </div>
    )
  }
  if (!open) {
    return (
      <button data-signaler-erreur onClick={() => setOpen(true)}
        className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px] text-txt-mut hover:border-mint hover:text-mint">
        ⚑ Signaler une erreur
      </button>
    )
  }
  return (
    <div data-signalement-form className="card-elev px-3 py-2.5">
      <p className="label-caps">Signaler une erreur</p>
      <label className="mt-2 block text-[11px] text-txt-mut">Type d’erreur
        <Select data-signalement-type value={type} onChange={(e) => setType(e.target.value)} wrapClassName="mt-0.5 w-full" className="w-full rounded-md border border-line-2 bg-surface-3 px-2 py-1 text-xs text-txt">
          {SIGNALEMENT_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </Select>
      </label>
      <label className="mt-2 block text-[11px] text-txt-mut">Champ concerné (optionnel)
        <input value={champ} onChange={(e) => setChamp(e.target.value)} placeholder="ex. piscine, zonage, adresse"
          className="mt-0.5 w-full rounded-md border border-line-2 bg-surface-3 px-2 py-1 text-xs text-txt placeholder:text-txt-dim" />
      </label>
      <label className="mt-2 block text-[11px] text-txt-mut">Commentaire
        <textarea data-signalement-commentaire value={commentaire} onChange={(e) => setCommentaire(e.target.value)} rows={2} placeholder="Décrivez l’erreur constatée"
          className="mt-0.5 w-full rounded-md border border-line-2 bg-surface-3 px-2 py-1 text-xs text-txt placeholder:text-txt-dim" />
      </label>
      <div className="mt-2 flex items-center gap-2">
        <button data-signalement-submit onClick={() => m.mutate()} disabled={m.isPending}
          className="rounded-md bg-mint px-3 py-1 text-xs font-medium text-mint-ink">
          {m.isPending ? <Chargement variant="inline" accent="courant" label="Envoi…" /> : 'Envoyer'}
        </button>
        <button onClick={() => setOpen(false)} className="text-[11px] text-txt-mut hover:text-txt">Annuler</button>
        {m.isError && <span className="text-[11px] text-st-ecartee">Échec — réessayez.</span>}
      </div>
      <p className="mt-1.5 text-[10px] leading-snug text-txt-dim">Aucune modification automatique des données : votre signalement entre dans une file de vérification humaine.</p>
    </div>
  )
}


// M14 — suivi de cible : événements sur cette parcelle SANS l'entrer au pipeline.
function WatchButton({ idu }: { idu: string }) {
  const qc = useQueryClient()
  const setToast = useApp((s) => s.setToast)
  const w = useQuery({ queryKey: ['watch', idu], queryFn: () => getWatch(idu) })
  // RETOURS-11F M10 — la cloche EST le pont vers la Veille (dans les deux sens : retirer depuis
  // Veille éteint la cloche via la même clé de requête `suivis`). Le toast dit où la retrouver.
  const t = useMutation({
    mutationFn: () => toggleWatch(idu),
    onSuccess: (res: { watched?: boolean } | void) => {
      qc.invalidateQueries({ queryKey: ['watch', idu] })
      qc.invalidateQueries({ queryKey: ['suivis'] })   // la liste Veille › Parcelles reflète aussitôt
      const nowOn = (res && typeof res === 'object' && 'watched' in res) ? !!res.watched : !w.data?.watched
      setToast(nowOn ? 'Parcelle suivie — retrouvez-la dans Veille › Parcelles.'
                     : 'Parcelle retirée du suivi.')
    },
  })
  const on = w.data?.watched
  // C4 · cloche = suivi ; style référence (31×31, vert actif quand suivie).
  return (
    <button onClick={() => t.mutate()} className="hbtn"
      style={on ? { background: 'var(--mint-bg)', borderColor: 'var(--mint)', color: 'var(--mint)' } : undefined}
      aria-label={on ? CLIENT.fiche.suivreActif : CLIENT.fiche.suivre}>
      <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M10 5a2 2 0 1 1 4 0a7 7 0 0 1 4 6v3a4 4 0 0 0 2 3H4a4 4 0 0 0 2-3v-3a7 7 0 0 1 4-6" /><path d="M9 17v1a3 3 0 0 0 6 0v-1" /></svg>
    </button>
  )
}

// EXPRESS-01 · bouton « copier l'IDU » — copie la chaîne BRUTE 14 car. (sans espace),
// celle qu'on colle dans GPU/DVF/SIG. Style référence (bouton 31×31, retour visuel vert).
// M61 P5 — bouton « copier » discret, réutilisable (IDU + adresse). Libellés paramétrables.
function CopyIdu({ value, aria = 'Copier l’IDU', dataAttr = 'idu' }: {
  value: string; aria?: string; titre?: string; okTitre?: string; dataAttr?: string
}) {
  const [ok, setOk] = useState(false)
  const copier = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setOk(true)
      setTimeout(() => setOk(false), 1400)
    } catch { /* presse-papier indisponible : on ne fait rien de destructeur */ }
  }
  return (
    <button onClick={copier} data-fiche-copy={dataAttr} aria-label={aria}
      style={{ border: 'none', background: 'none', padding: 2, display: 'flex', alignItems: 'center', justifyContent: 'center', color: ok ? 'var(--mint)' : 'var(--txt-ghost)', cursor: 'pointer', flexShrink: 0 }}>
      {ok
        ? <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m5 12 5 5 9-11" /></svg>
        : <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><rect x="9" y="9" width="11" height="11" rx="2" /><path d="M5 15V5a2 2 0 0 1 2-2h9" /></svg>}
    </button>
  )
}

// M55-L point 3 — l'icône « partager » (pack apporteur : lien public filigrané) a été RETIRÉE du
// header de la fiche (décision Vic). La fonction ShareButton et l'import createShare deviennent
// 0-caller côté front → retirés aussi (endpoint back /partners/share intact, revient au besoin).

// CONNEXIONS-2 Lot 3 (KO-8) — « Ajouter au CRM » propose LA COLONNE (menu ; défaut = 1re colonne),
// au lieu d'imposer silencieusement la colonne par défaut. Le clic ouvre le menu ; le choix envoie
// `status` au back (qui le valide contre les colonnes du tenant).
function PipelineButton({ idu }: { idu: string }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const state = useQuery({ queryKey: ['pipeline-parcel', idu], queryFn: () => getPipelineForParcel(idu) })
  const inPipe = state.data?.in_pipeline
  const meta = useQuery({ queryKey: ['pipeline-meta'], queryFn: getPipelineMeta, enabled: open || !!inPipe })
  const add = useMutation({
    mutationFn: (status?: string) => addToPipeline(idu, status),
    onSuccess: () => {
      setOpen(false)
      qc.invalidateQueries({ queryKey: ['pipeline-parcel', idu] })
      qc.invalidateQueries({ queryKey: ['pipeline'] })
    },
  })
  // DA-FIX-5c — depuis la fiche, quand la parcelle est suivie, on DÉPLACE la carte vers une autre
  // colonne (même menu « Déplacer vers… » que le kanban) ou on la RETIRE du CRM (archivage réversible,
  // restaurable depuis « Archivées »). Les deux invalident le bloc pour refléter l'état à l'instant.
  const invalider = () => {
    qc.invalidateQueries({ queryKey: ['pipeline-parcel', idu] })
    qc.invalidateQueries({ queryKey: ['pipeline'] })
  }
  const deplacer = useMutation({
    mutationFn: (status: string) => patchPipeline(state.data!.entry!.id, { status }),
    onSuccess: invalider,
  })
  const retirer = useMutation({
    mutationFn: () => archivePipeline(state.data!.entry!.id),
    onSuccess: invalider,
  })
  const cols = meta.data?.columns ?? []
  // CHASSE-APP-FIX-2 (point 6) — « Dans le CRM » nomme désormais l'ÉTAPE où se trouve la carte
  // (libellé de sa colonne), plus seulement « ✓ Dans le CRM ». Le déplacement/retrait existe déjà
  // (DeplacerMenu, DA-FIX-5c ci-dessous). Repli sur le libellé générique tant que les colonnes chargent.
  const etapeLabel = cols.find((c) => c.key === state.data?.entry?.status)?.label
  // RETOURS-11 T3 (03/09) — le menu se ferme au clic n'importe où ailleurs et à Échap.
  const wrap = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown); document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])
  return (
    // ADMIN-1 AD1 — « + CRM » = VERT (contour --mint via .act-mint, survol plein vert via .hover-fill),
    // largeur ÉGALE à « + Projet » (flex-1). Le choix de colonne reste APRÈS le clic (menu ci-dessous).
    // RETOURS-11 T3 — bouton OPAQUE (act-cmp) tant que le menu est ouvert.
    <div ref={wrap} className="relative min-w-0 flex-1">
      <button
        onClick={() => !inPipe && setOpen((o) => !o)}
        disabled={!!inPipe || add.isPending}
        aria-disabled={!!inPipe}
        className={`act w-full ${inPipe ? 'act-cmp cursor-default' : open ? 'act-cmp' : 'act-mint hover-fill'}`}
      > {/* RECETTE-1 R28 — infobulle au survol retirée (le bouton porte déjà son libellé) */}
        {/* RETOURS-16 (point 1) — libellé en span `.truncate` : avec les marges intérieures de `.act`
            (index.css) il ne touche plus les bords et se coupe en « … » si l'étape est longue. */}
        <span className="min-w-0 truncate">
          {add.isPending ? 'Ajout…'
            : inPipe ? `${CLIENT.fiche.crmDedans}${etapeLabel ? ` · ${etapeLabel}` : ''}`
            : CLIENT.fiche.crmAjouter}
        </span>
      </button>
      {open && !inPipe && (
        <div data-crm-menu className="absolute right-0 z-30 mt-1 min-w-[190px] rounded-lg border border-line bg-surface-2 p-1 shadow-lg">
          <div className="px-2 py-1 text-[10.5px] uppercase tracking-wide text-txt-dim">Ajouter dans…</div>
          {cols.map((c, i) => (
            <button key={c.key} data-crm-col={c.key} onClick={() => add.mutate(c.key)}
              className="hover-fill flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-[12.5px] text-txt">
              <span>{c.label}</span>{i === 0 && <span className="text-[10px] text-txt-dim">défaut</span>}
            </button>
          ))}
          {!cols.length && <Squelette lignes={2} className="px-2 py-1.5" />}
        </div>
      )}
      {/* DA-FIX-5c — bloc CRM de la fiche : le MÊME menu « Déplacer vers… » que les cartes du kanban
          (mêmes colonnes, même composant). « ✓ Dans le CRM » reste au-dessus. */}
      {inPipe && state.data?.entry && (
        <div className="mt-1.5">
          <DeplacerMenu columns={cols} currentStatus={state.data.entry.status}
            onMove={(status) => deplacer.mutate(status)} onRetirer={() => retirer.mutate()} />
        </div>
      )}
    </div>
  )
}

/** F7 (M12) — rattacher la parcelle à un PROJET depuis la fiche. Jumeau NEUTRE de « + CRM »
 *  (RETOURS-7 Z1 : même bord/fond, survol plein vert ; plus de mauve, réservé à l'IA). Actif =
 *  accent menthe + nom du/des projet(s). La parcelle atterrit dans « À trier » (proposee).
 *  MULTI-PROJET AUTORISÉ : une parcelle peut nourrir plusieurs projets (dédup par projet côté
 *  serveur). Déjà rattachée → bouton actif (violet plein) + nom du/des projet(s) ; clic = ouvrir. */
// PROJETS-V4 (V5) — FIN DU MODE COLLANT. Le bouton ouvre TOUJOURS un menu listant tous les projets
// actifs (nom + taille du vivier) + « Nouveau projet avec cette parcelle ». Le choix ajoute la parcelle
// aux Retenues du projet et affiche une confirmation brève. RIEN n'est mémorisé (le state `projetCible`
// est supprimé) : la fiche suivante rouvre le même menu complet.
function ProjetButton({ idu }: { idu: string }) {
  const qc = useQueryClient()
  const setOpenProjet = useApp((s) => s.setOpenProjet)
  // RETOURS-16 (point 2) — la confirmation « Ajoutée à … » passe par le TOAST GLOBAL de la DA
  // (App.tsx, bas-centre, auto-disparition) au lieu d'une bulle `absolute` qui RECOUVRAIT le bouton
  // « ✓ N projets ». Elle apparaît donc à un endroit qui ne masque rien, puis disparaît.
  const setToast = useApp((s) => s.setToast)
  const [open, setOpen] = useState(false)
  const attache = useQuery({ queryKey: ['projets-parcelle', idu], queryFn: () => projetsPourParcelle(idu) })
  // RETOURS-12 J2 — le menu lit la liste À L'OUVERTURE, TOUJOURS FRAÎCHE : `staleTime 0` +
  // `refetchOnMount:'always'` → un projet créé juste avant (ailleurs, sans invalidation garantie du
  // cache) apparaît immédiatement, sans rechargement de page (bug « le projet n'apparaissait pas »).
  const projetsQ = useQuery({ queryKey: ['projets'], queryFn: getProjets, enabled: open,
    staleTime: 0, refetchOnMount: 'always' })
  const flash = (nom: string) => { setOpen(false); setToast(`✓ Ajoutée à « ${nom} »`) }
  const invalider = () => {
    qc.invalidateQueries({ queryKey: ['projets-parcelle', idu] })
    qc.invalidateQueries({ queryKey: ['projets'] })
    qc.invalidateQueries({ queryKey: ['parcours'] })   // les kanbans concernés se rafraîchissent
  }
  const add = useMutation({
    mutationFn: (pid: number) => ajouterParcelle(pid, idu),
    onSuccess: (_r, pid) => { invalider(); flash((projetsQ.data ?? []).find((x) => x.id === pid)?.nom ?? 'projet') },
  })
  // « Nouveau projet avec cette parcelle » : crée un projet DE ZÉRO puis y ajoute la parcelle (Retenues).
  const nouveau = useMutation({
    mutationFn: async () => {
      const r = await createProjet({ cadrage: {}, de_zero: true })
      await ajouterParcelle(r.projet.id, idu)
      return r.projet
    },
    onSuccess: (p) => { invalider(); flash(p.nom) },
  })
  const attaches = attache.data?.projets ?? []
  const dejaIds = new Set(attaches.map((p) => p.id))
  const inProjet = attaches.length > 0
  const candidats = (projetsQ.data ?? []).filter((p) => p.statut === 'actif')
  const vivier = (p: { counts?: { proposee?: number; retenue?: number; ecartee?: number; a_analyser?: number } }) => {
    const c = p.counts ?? {}
    return (c.proposee ?? 0) + (c.retenue ?? 0) + (c.ecartee ?? 0) + (c.a_analyser ?? 0)
  }

  // RETOURS-11 T3 (03/09) — le menu se ferme au clic ailleurs et à Échap.
  const wrap = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown); document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])
  return (
    <div ref={wrap} className="relative min-w-0 flex-1">
      <button
        data-projet-fiche onClick={() => setOpen((o) => !o)} aria-expanded={open}
        /* RETOURS-17 — « + Projet » passe en VERT (comme « + CRM ») : contour + texte --mint, survol
           plein vert (.hover-fill), rattaché/ouvert = vert opaque (.act-cmp). L'AMBRE n'est plus
           porté par un bouton — il reste réservé aux BADGES « projet » (pastilles). */
        className={`act w-full whitespace-nowrap ${inProjet || open ? 'act-cmp' : 'act-mint hover-fill'}`}
        >
        {inProjet ? (attaches.length > 1 ? `✓ ${attaches.length} projets` : `✓ ${attaches[0].nom}`) : '+ Projet'}
      </button>

      {open && (
        <div data-projet-fiche-menu className="floating absolute bottom-10 right-0 z-30 w-72 p-2 text-[11px]">
          {/* RETOURS-20 (pt 9) — le menu s'ancre à DROITE (`right-0`) : « + Projet » est dans la moitié
              droite du pied de fiche ; ouvert vers la gauche, le menu reste dans la fenêtre et aucun
              libellé n'est coupé par le bord de l'écran. */}
          <p className="label-caps px-1 pb-1 text-txt-dim">Ajouter cette parcelle à…</p>
          {projetsQ.isLoading && <Squelette lignes={2} className="px-1 py-2" />}
          {!projetsQ.isLoading && candidats.length === 0 && (
            <p className="px-1 py-2 leading-snug text-txt-dim">Aucun projet actif — créez-en un ci-dessous.</p>
          )}
          <div className="max-h-56 space-y-0.5 overflow-y-auto">
            {candidats.map((p) => {
              const deja = dejaIds.has(p.id)
              return (
                <button key={p.id} data-projet-fiche-cible={p.id} disabled={add.isPending}
                  onClick={() => (deja ? (setOpenProjet({ id: p.id, nom: p.nom }), setOpen(false)) : add.mutate(p.id))}
                  /* RETOURS-20 (pt 9) — survol = fond VERT OPAQUE + texte SOMBRE (`.hover-fill` :
                     `--fill-mint` + `--ink` sur tous les descendants), comme les autres listes
                     sélectionnables de l'app. Libellé jamais coupé (`break-words`, plus de `truncate`). */
                  className="hover-fill flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left text-txt transition-colors duration-quick"
                  >
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-mint" />
                  <span className="min-w-0 flex-1 break-words leading-snug">{p.nom}</span>
                  <span className="mt-px shrink-0 font-mono text-[10px] text-txt-dim">{deja ? 'déjà ↗' : vivier(p).toLocaleString('fr-FR')}</span>
                </button>
              )
            })}
          </div>
          <div className="my-1.5 h-px bg-line/40" />
          {/* RETOURS-20 (pt 9) — dernière ligne « Nouveau projet » (sans « avec cette parcelle ») ;
              même survol vert opaque + encre sombre que la liste. */}
          <button data-projet-fiche-nouveau disabled={nouveau.isPending} onClick={() => nouveau.mutate()}
            className="hover-fill flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-mint transition-colors duration-quick"
            >
            <span aria-hidden>＋</span><span className="flex-1">{nouveau.isPending ? 'Création…' : 'Nouveau projet'}</span>
          </button>
        </div>
      )}
    </div>
  )
}

// M-Q P2-73 — un SEUL formateur de montants dans l'app (LOI-3). L'ancien `fmtEurCompact()` local (seuil
// k€ à 1 000) divergeait de `fmtEurCompact` (seuil k€ à 10 000) : 5 000 € s'affichait « 5 k€ »
// en fiche, « 5 000 € » au copilote. On bascule sur `fmtEurCompact` (format.ts) — même dessin
// partout. Le copilote l'utilisait déjà correctement.

// RETOURS-11F4 (F8) : EquipementsBadges (piscine/pente) a déménagé dans `reseaux.tsx`.

// FICHE-RANGEMENT-1 Lot 1 (doublon #5) — `prescriptionsInfo` ne dérivait les drapeaux EBC/ER QUE
// pour le bloc Signaux du haut, retiré (doublon du tiroir « Dispositifs et périmètres », qui porte
// EBC/ER avec leur contexte). Plus aucun lecteur → fonction retirée.


/** SCAN-FIX-1 (bloquant 1, fiche) — ligne DISCRÈTE « + N autres titulaires » dans le tiroir Identité.
 *  Le fichier DGFiP porte souvent plusieurs titulaires par parcelle (gestionnaire, bailleur à
 *  construction, usufruitier…) que le titulaire principal masque ; on le DIT sans encombrer, détail
 *  (nom · droit) derrière le « i ». Endpoint dédié à l'écran (n'alimente aucun export). Rien si 0. */
function AutresTitulaires({ idu }: { idu: string }) {
  const q = useQuery({ queryKey: ['parcelle-titulaires', idu], queryFn: () => modParcelleTitulaires(idu) })
  const n = q.data?.n_autres ?? 0
  if (n <= 0) return null
  const liste = q.data!.titulaires
  return (
    <Lignes>
      <Ligne label="Autres titulaires" valeur={<>
        + {n} titulaire{n > 1 ? 's' : ''} (droits)
        <InfoI aria="Détail des autres titulaires de la parcelle" tip={
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <span>Autres titulaires au fichier DGFiP (hors titulaire principal) :</span>
            {liste.map((t, i) => (
              <span key={i}>• {t.denomination ?? '—'} — {t.droit_label ?? t.droit_code ?? 'droit inconnu'}
                {t.siren ? ` (${t.siren_reel ? `SIREN ${t.siren}` : `${t.siren}, identifiant fiscal`})` : ''}</span>
            ))}
          </div>
        } />
      </>} />
    </Lignes>
  )
}

/** CORRECTION-1 — note du runbook (BASCULE-PROD § Classement servi) : tant que le V-score servi n'est
 *  pas recalculé, le propriétaire affiché (millésime servi) côtoie un classement bâti sur la photo
 *  précédente. Le texte vient du serveur (point unique) ; rien quand la note est absente. */
export function NoteClassementLigne({ note }: { note?: NoteClassement | null }) {
  if (!note) return null
  return <p data-note-classement className="f-note" style={{ color: 'var(--amber, #E8B44C)' }}>{note.texte.replace(/classement encore sur la photo (\d{4}), recalcul à venir\./, 'classement fondé sur les données de $1. Mise à jour à venir.')}</p>
}

/** M11 · SURFACE C — onglet FAISABILITÉ : le résultat, le calcul TRACÉ étape par étape (déterministe,
 *  exact, sourcé), l'explication IA À LA DEMANDE (violet premium, ancrée sur les steps). M60 P1a : la
 *  calculette interactive DÉMÉNAGE dans l'outil « Calculette foncière » (moteur unique) ; la fiche garde
 *  le bilan en LECTURE (capacité, gabarit, SDP) + une PORTE pré-remplie (rendue au pied du tiroir). */
export function Fiche({ idu }: { idu: string }) {
  const fermerFiche = useApp((s) => s.fermerFicheParcelle)
  const focusParcelle = useApp((s) => s.focusParcelle)   // CHASSE-NAV-FIX-1 (N-2/C-obs1) — ouvrir une parcelle = recentrer la carte + fiche
  // M55-L point 5 — verdict à la demande : mémoire par parcelle pour la session (store).
  const verdictRevele = useApp((s) => !!s.verdictRevele[idu])
  const revelerVerdict = useApp((s) => s.revelerVerdict)
  const masquerVerdict = useApp((s) => s.masquerVerdict)
  // RETOURS-18 (pt 13) — la carte d'analyse se REFERME au clic AILLEURS (hors carte ET hors bouton
  // « Analyse LABUSE ») ; le bouton « Analyse LABUSE » la ROUVRE (revelerVerdict).
  useEffect(() => {
    if (!verdictRevele) return
    const onDown = (e: MouseEvent) => {
      const t = e.target as HTMLElement
      if (t.closest?.('[data-analyse-labuse-card]') || t.closest?.('[data-demander-analyse]') || t.closest?.('[data-modale]')) return
      masquerVerdict(idu)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [verdictRevele, idu, masquerVerdict])
  // ECRANS-NOV-1 §1 — pied de la carte d'analyse : « Classer par » renvoie au tri des résultats (on
  // révèle l'analyse et on ferme la fiche → la liste classée s'affiche) ; « Comprendre l'analyse »
  // ouvre le même panneau pédagogique que l'écran d'analyse (modale locale, indépendante de la pile).
  const setVerdictGlobal = useApp((s) => s.setVerdict)
  const [comprendreOuvert, setComprendreOuvert] = useState(false)
  // M61 P2 — bloc Analyse repliable : déplié par défaut (absent du map), état par parcelle/session.
  const analyseReplie = useApp((s) => !!s.analyseReplie[idu])
  const toggleAnalyseReplie = useApp((s) => s.toggleAnalyseReplie)
  const moduleFiche = useApp((s) => s.moduleFiche)
  const setModule = useApp((s) => s.setModule)
  const setM02Prefill = useApp((s) => s.setM02Prefill)     // M60 P1c — porte Scan patrimoine (SIREN)
  const setCourrierPrefill = useApp((s) => s.setCourrierPrefill)  // CONNEXIONS-2 Lot 3 (KO-5) — Courrier pré-rempli sur la parcelle
  const setParcelPrefill = useApp((s) => s.setParcelPrefill)  // RECETTE-6 (D2) — porte « Remonter le temps »
  // FICHES-V9 (Lot B) — Étude de zone et Estimer ont quitté le pied (→ sections Quartier / Marché) :
  // leurs prefills ne sont plus posés depuis la fiche parcelle. Gabarit/Remonter le temps utilisent
  // setParcelPrefill + setFlyToF (conservés).
  const setFlyToF = useApp((s) => s.setFlyTo)
  const setPluPrefillF = useApp((s) => s.setPluPrefill)    // M60 P1c — porte Annuaire PLU (insee+zone)
  const setPluVueF = useApp((s) => s.setPluVue)            // M137-P — porte directe vers une vue de l'outil PLU
  const setCalcPrefill = useApp((s) => s.setCalcPrefill)   // FICHE-RANGEMENT-2 Lot 1 — porte Calculette (§11)
  const modBlock = moduleFiche[idu]
  // EXPORTS-2 lot 8 — `calculette` ne pilote plus le PDF/Argumentaire (retirés) ; le Financier lit
  // le questionnaire persisté. La calculette de la fiche reste (store), sans sélecteur ici.
  // M55-O phase 2.1c : `setTab` retiré (0-caller après retrait de goDrawer) — `tab` reste figé à
  // 'synthese' (le seul contenu), gardé pour le garde de rendu.
  const [tab] = useState<'synthese' | Onglet | 'bilan' | 'faisabilite' | 'pourquoi'>('synthese')
  // M19 · migration strangler onglets → tiroirs. MIGRATED = onglets déjà fondus dans la pile
  // Synthèse (leur contenu vit en FicheDrawer). Un clic d'onglet migré ouvre + scrolle le tiroir
  // (au lieu de basculer la vue) ; les onglets non migrés gardent l'ancienne bascule `tab`.
  // M55-L point 10 — accordéon EXCLUSIF des tiroirs (store, par parcelle). openId = tiroir ouvert
  // (null = tout fermé). La valeur du contexte est mémoïsée (identité stable tant que rien ne bouge).
  const tiroirOuvert = useApp((s) => s.ficheTiroir[idu] ?? null)
  const setFicheTiroir = useApp((s) => s.setFicheTiroir)
  // FICHES-V9 (Lot A) — bouton « 3D » de l'en-tête : le MÊME menu que le bouton 3D de la carte
  // (MapToolbar). Mode courant lu de terrain3d/batiVisible, bascule par les mêmes setters du store.
  const terrain3d = useApp((s) => s.terrain3d)
  const batiVisible = useApp((s) => s.batiVisible)
  const setTerrain3d = useApp((s) => s.setTerrain3d)
  const setBatiVisible = useApp((s) => s.setBatiVisible)
  const accValue = useMemo(
    () => ({ openId: tiroirOuvert, toggle: (id: string) => setFicheTiroir(idu, tiroirOuvert === id ? null : id) }),
    [tiroirOuvert, idu, setFicheTiroir],
  )
  // M55-O phase 2.1c : `goDrawer`/`pendingScroll` retirés — leurs seuls appelants (liens vers les
  // tiroirs « pourquoi »/« renouvellement ») ont disparu avec l'absorption de ces tiroirs dans le
  // bloc Analyse. Le lien « voir pourquoi » de l'écartée scrolle désormais vers les motifs inline.
  // A6 (post-revue) : recherche DANS la fiche (≠ barre du haut). La loupe de la fiche filtre le
  // CONTENU de la fiche (toutes les lignes tracées, tous onglets), pas le dashboard.
  const [ficheSearchOpen, setFicheSearchOpen] = useState(false)
  const [ficheQuery, setFicheQuery] = useState('')
  const [menu3dOuvert, setMenu3dOuvert] = useState(false)   // FICHES-V9 (Lot A) — menu du bouton 3D de l'en-tête
  // RETOURS-8 (R7) — la fiche en ONGLETS : Analyse (la fiche détaillée), Autour (le voisinage isochrone),
  // Actions (CRM · Projet · Courrier · exports) — accès direct aux actions sans faire défiler l'analyse.
  // RETOURS-9 (Q8.1) — onglets de fiche retirés : plus d'état d'onglet, la fiche défile d'un tenant.
  // M61 P1 — panneau IA unifié : 'aucun' = les deux boutons ; 'question' = AskBar pleine largeur ;
  // 'synthese' = panneau Synthèse pleine largeur. Le panneau actif REMPLACE la rangée de boutons
  // (ne se pose plus À CÔTÉ). Synthèse : la mutation vit ICI (persiste au repli) → replier puis
  // rouvrir ne relance AUCUN appel IA. Réinitialisée seulement au changement de parcelle.
  // RETOURS-13 P1 — « Synthèse IA » retirée : l'IA en tête se réduit à « Poser une question »
  // (Copilote / AskBar). Plus de mutation de synthèse (getExplain) portée par la fiche.
  const [iaOuvert, setIaOuvert] = useState<'aucun' | 'question'>('aucun')
  useEffect(() => { setIaOuvert('aucun') }, [idu])  // eslint-disable-line react-hooks/exhaustive-deps
  const { data: f, isLoading, isError, error, refetch } = useQuery({ queryKey: ['fiche', idu], queryFn: () => getFiche(idu) })
  const contraintes = useContraintesParcelle(idu)
  // FICHE-20-FIX-1 B8 — tuile = compteur UNIQUE servi (risques naturels, installations classées,
  // servitudes qui limitent la construction ; ni DPU ni clause sociale) + le risque le plus grave.
  const pieges = contraintes.data?.pieges_risques
  const nbContraintes = pieges?.n
  const etatContraintes = contraintes.isLoading ? 'Chargement…' : 'Indisponible'
  // RECETTE-8 W22 — l'exposition (orientation + pente) remplace la vue mer dans la tête de fiche.
  // Calcul lazy (MNT RGE ALTI + gdaldem ~0,5 s) : la tuile affiche « … » puis la valeur.
  const expo = useQuery({ queryKey: ['exposition', idu], queryFn: () => getParcelExposition(idu),
    enabled: !!idu, staleTime: 6 * 60 * 60 * 1000, retry: false })
  const fq = ficheQuery.trim().toLowerCase()
  // FICHE-RANGEMENT-2 Lot 3 / FICHE-RECHERCHE-1 — « recherche dans tout » : une requête ouvre TOUS
  // les tiroirs (forceOpen via le contexte accordéon), surligne en place ET liste les résultats
  // (effet ci-dessous → `results`), qui pilotent la liste sous la barre.
  const accValueF = useMemo(() => ({ ...accValue, forceOpen: !!fq }), [accValue, fq])
  // FICHE-RECHERCHE-1 — la loupe fonctionne comme une barre de recherche : en tapant, une LISTE de
  // résultats (libellé de la ligne + nom de sa section) apparaît sous la barre ; un clic ouvre la
  // section et scrolle jusqu'à la ligne. Le surlignage EN PLACE (API Custom Highlight, sans mutation
  // du DOM React) est conservé pour le reste. `results` alimente la liste ; `focusKey` le résultat cliqué.
  type FicheResult = { key: string; label: string; section: string; el: HTMLElement }
  const [results, setResults] = useState<FicheResult[]>([])
  const [focusKey, setFocusKey] = useState<string | null>(null)
  useEffect(() => {
    const HL: any = (typeof CSS !== 'undefined' && (CSS as any).highlights) ? (CSS as any).highlights : null
    const q = ficheQuery.trim().toLowerCase()
    if (!HL) { setResults([]); return }
    if (!q) { HL.delete('fiche-search'); HL.delete('fiche-search-focus'); setResults([]); setFocusKey(null); return }
    let raf = 0
    const run = () => {
      const box = document.querySelector('.fiche-v6') as HTMLElement | null
      if (!box) return
      box.querySelectorAll('details:not([open])').forEach((d) => { (d as HTMLDetailsElement).open = true })
      const ranges: Range[] = []
      const res: FicheResult[] = []
      const seen = new Set<HTMLElement>()
      const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT, {
        acceptNode: (n) => {
          const p = (n as Text).parentElement
          if (!p || p.closest('input,textarea,script,style,[data-fiche-results]')) return NodeFilter.FILTER_REJECT
          return (n.textContent || '').toLowerCase().includes(q) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT
        },
      })
      let node: Node | null
      while ((node = walker.nextNode())) {
        const low = (node.textContent || '').toLowerCase()
        let i = low.indexOf(q); let matched = false
        while (i !== -1) {
          const r = document.createRange(); r.setStart(node, i); r.setEnd(node, i + q.length)
          ranges.push(r); matched = true
          i = low.indexOf(q, i + q.length)
        }
        if (!matched) continue
        // le RÉSULTAT = la « ligne » qui contient la correspondance (FactRow, filet, porte, item de
        // liste, paragraphe…), dédupliquée ; sa SECTION = le tiroir conteneur (SECTION_LABELS).
        const p = (node as Text).parentElement!
        const lineEl = (p.closest('.f-row, .f-vig, .f-rappel, .porte-outil, li, p, .stat, [data-fiche-perimetre], [data-dispositif-dom], [data-aleas-detail] > div') as HTMLElement) || p
        if (seen.has(lineEl)) continue
        seen.add(lineEl)
        const sid = p.closest('[data-drawer]')?.getAttribute('data-drawer') || ''
        const section = SECTION_LABELS[sid] || 'Analyse LABUSE'
        const label = (lineEl.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 80)
        if (label) res.push({ key: `${sid}#${res.length}#${label.slice(0, 24)}`, label, section, el: lineEl })
      }
      HL.set('fiche-search', new (window as any).Highlight(...ranges))
      setResults(res)
    }
    run()
    // le MutationObserver rattrape les blocs asynchrones (bilan, traducteur…) MAIS ignore les
    // mutations de notre propre liste de résultats (sinon boucle : liste rendue → mutation → run).
    const obs = new MutationObserver((muts) => {
      if (muts.every((m) => (m.target as Element).parentElement?.closest?.('[data-fiche-results]') || (m.target as Element).closest?.('[data-fiche-results]'))) return
      cancelAnimationFrame(raf); raf = requestAnimationFrame(run)
    })
    const box0 = document.querySelector('.fiche-v6')
    if (box0) obs.observe(box0, { childList: true, subtree: true, characterData: true })
    return () => { cancelAnimationFrame(raf); obs.disconnect(); HL.delete('fiche-search'); HL.delete('fiche-search-focus') }
  }, [ficheQuery, f])
  // FICHE-RECHERCHE-1 — clic sur un résultat : ouvre (déjà ouvert via forceOpen) + scrolle la ligne
  // au centre + surligne PLUS FORT la correspondance cliquée (registre `fiche-search-focus`).
  const goToResult = (r: { key: string; el: HTMLElement }) => {
    setFocusKey(r.key)
    r.el.scrollIntoView({ block: 'center', behavior: 'smooth' })
    const HL: any = (typeof CSS !== 'undefined' && (CSS as any).highlights) ? (CSS as any).highlights : null
    const q = ficheQuery.trim().toLowerCase()
    if (!HL || !q) return
    const ranges: Range[] = []
    const w = document.createTreeWalker(r.el, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => (n.textContent || '').toLowerCase().includes(q) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT,
    })
    let n: Node | null
    while ((n = w.nextNode())) {
      const low = (n.textContent || '').toLowerCase(); let i = low.indexOf(q)
      while (i !== -1) { const rg = document.createRange(); rg.setStart(n, i); rg.setEnd(n, i + q.length); ranges.push(rg); i = low.indexOf(q, i + q.length) }
    }
    HL.set('fiche-search-focus', new (window as any).Highlight(...ranges))
  }

  // Correctif M5 (verdict d'en-tête) : étage 0 prime (bannière écartée + motifs, inchangé) ;
  // sinon un run v2 présent pilote bannière + badge (tier, rang, ×N) ; le statut matrice
  // legacy descend en « historique » dans la section Qualité — plus jamais verdict principal.
  // CHASSE-NAV-FIX-1 (N-2) — ces deux requêtes montent ICI (avant les dérivés) pour que le GARDE
  // « parcelle disparue » ci-dessous puisse retourner tôt sans violer les règles des hooks (tous les
  // hooks de Fiche sont désormais au-dessus du retour anticipé).
  const faisa = useQuery({ queryKey: ['bilan', idu], queryFn: () => getFaisabilite(idu), enabled: !!f })
  const gab = useQuery({ queryKey: ['gabarit', idu], queryFn: () => getGabarit(idu), retry: false, enabled: !!f })
  // CHASSE-NAV-FIX-1 (N-2) — GARDE « parcelle disparue » placé AVANT tout calcul dérivé : une disparue
  // a un payload {idu, commune, cadastre_disparue} SANS `lines`, or les dérivés plus bas (hardLines,
  // proprioLines…) lisent `f.lines.filter(...)` et plantaient l'app (ErrorBoundary) avant d'atteindre
  // ce garde. Le back renvoie `cadastre_disparue` (message + remplacee_par) ; on l'affiche, les
  // remplaçantes sont cliquables (focusParcelle → fiche + recentrage carte, cf. C-obs1).
  if (f?.cadastre_disparue) {
    const cd = f.cadastre_disparue
    return (
      <aside className="fiche-v6 apparition absolute right-0 top-0 z-10 flex h-full max-w-full flex-col border-l border-line shadow-2xl">
        <div className="flex shrink-0 items-center justify-between border-b border-line px-5 py-3">
          <div className="text-sm font-medium">{iduComplet(idu)}{f.commune ? ` · ${f.commune}` : ''}</div>
          <button type="button" onClick={fermerFiche} aria-label="Fermer la fiche" className="text-sm">✕</button>
        </div>
        <div className="space-y-4 p-5 text-sm">
          <div className="border border-st-ecartee/40 bg-st-ecartee/15 px-4 py-3 text-st-ecartee">
            <div className="font-medium">Parcelle disparue du cadastre</div>
            <div className="mt-1 text-[12px] leading-snug">{cd.message}</div>
          </div>
          {cd.remplacee_par && cd.remplacee_par.length > 0 ? (
            <div>
              <div className="mb-1 text-[12px] font-medium" style={{ color: 'var(--txt-dim)' }}>Remplacée par</div>
              <ul className="space-y-1">
                {cd.remplacee_par.map((r) => (
                  <li key={r.idu}>
                    <button type="button" className="underline" onClick={() => focusParcelle(r.idu, { fiche: true })}>
                      {iduComplet(r.idu)}{r.commune ? ` · ${r.commune}` : ''}
                    </button>
                    {r.recouvrement != null && (
                      <span className="ml-1 text-[11px]" style={{ color: 'var(--txt-dim)' }}>
                        ({Math.round(Number(r.recouvrement) * 100)} %)
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="text-[12px]" style={{ color: 'var(--txt-dim)' }}>Aucune parcelle de remplacement identifiée.</div>
          )}
        </div>
      </aside>
    )
  }

  const verdict = f ? verdictMeta(f.statut, f.score_v2?.tier, f.etage0) : null
  const v2Pilote = !!(f?.score_v2 && !f.etage0)
  const verdictEcartee = f ? (f.etage0 || (v2Pilote ? f.score_v2!.tier === 'ecartee' : f.statut === 'ecartee')) : false
  // C1 : motif principal d'écartement, affiché À CÔTÉ du badge (plus de bandeau rouge séparé).
  // Le détail complet reste dans l'onglet « Pourquoi pas » (rien n'est supprimé — R1).
  const hardLines = f?.lines.filter((l) => l.result === 'HARD_EXCLUDE') ?? []
  const ecarteeMotif = hardLines[0] ? layerLabel(hardLines[0].layer) : (f ? 'exclusion légale ou physique — motif détaillé dans l’analyse' : '')  // M129-D : plus de Q/q_score à l'écran
  // M52 L2 (correction #1) : parcelle écartée/déclassée MAIS à signal ×N fort → cadrage « signal
  // brut ». Sans lui, « Déclassée » + « très forte probabilité relative » côte à côte forment une
  // contradiction (famille M48 : un statut mort à côté d'une promesse). Le ×N reste (réel), il
  // devient « signal brut » ; le mot passe en atténué ; un encadré dit que l'écartement PRIME et
  // pourquoi la fréquence est absente. Déclenché hors tiers servables (verdict.tier == null) et
  // seulement si le signal dépasse la moyenne (×N ≥ 2) — l'écartée simple ×1,3 reste sobre.
  const multBase = f?.score_v2?.mult_base ?? null
  const signalEcarte = !!(f?.score_v2 && verdict && verdict.tier == null && (multBase ?? 0) >= 2)
  // PALIERS-1 — le ×N (rapport à la moyenne de la commune) s'affiche À CÔTÉ de Priorité et À
  // suivre SEULEMENT (rang + réglette de position). « Sans signal » n'a pas de ×N à l'écran ;
  // le cas écartée-à-signal-fort (M52, « signal brut ») reste, il est cadré à part.
  const montreMultiple = verdict?.tier === 'priorite' || verdict?.tier === 'a_suivre'
  const motifEcart = verdict?.label.includes(' — ') ? verdict.label.split(' — ').slice(1).join(' — ') : ecarteeMotif
  // M52 L2 — hiérarchie : l'essentiel (droit du sol + économie) s'ouvre à l'arrivée pour un tier
  // SERVABLE (verdict.tier ≠ null : brûlante/chaude/à-creuser/réserve). L'écartée simple n'ouvre
  // M55-L point 10 : `servable` (ex-pilote de defaultOpen des tiroirs Règles/Faisabilité) retiré —
  // l'accordéon est désormais tout fermé à l'ouverture (état initial légal), plus d'auto-ouverture.
  // FICHE-RANGEMENT-2 Lot 1 — `donneesAbsentes` (« Ce que LABUSE ne peut pas savoir ») vivait dans le
  // tiroir client « Données et méthode », retiré (métrologie admin) → calcul supprimé (0-caller).
  const ongletLines = (o: Onglet) => f?.lines.filter((l) => l.onglet === o) ?? []
  // RETOURS-11F4 (F6/F7) : les lignes Risques ET Marché (marcheLines, prix de sortie, socio-éco)
  // vivent dans `RisquesSection` / `MarcheSection`. RECETTE-6 (C5) : les tuiles « Terrain nu » et
  // « Bâti ancien » ayant quitté l'en-tête, `dvfSecteur` n'est plus dérivé ici (le prix du terrain nu
  // vit dans MarcheSection — dont la « Valeur au prix du secteur » rapatriée, cf. C2).
  // Proprio : le signal dominant s'il existe (gérant âgé, procédure…), sinon le type de
  // propriétaire. Jamais d'identité de personne physique (boussole).
  // RETOURS-11F F11 — 🔴 double en-tête : quand un propriétaire moral est connu (ex. « PACIFIC »),
  // une ligne cascade résiduelle « propriétaire inconnu / non renseigné » ne doit PLUS coexister
  // (deux affirmations contradictoires sur le même écran). On masque ces lignes-là dès qu'un PM est su.
  // FICHE-RANGEMENT-3 Lot 4 — les lignes SANS OBJET PAR NATURE n'apprennent rien : quand le
  // propriétaire est une personne physique, les attributs de personne morale (âge du dirigeant,
  // BODACC, dénomination PM) ne s'affichent plus. (PM connu : on masque déjà les résidus « inconnu ».)
  const proprioLines = ongletLines('proprio').filter((l) => {
    const det = l.detail ?? ''
    if (f?.proprietaire_moral && /inconnu|non renseign|non recens/i.test(det)) return false
    if (!f?.proprietaire_moral && /sans objet|dirigeant|personne morale|bodacc/i.test(det)) return false
    return true
  })
  // FICHE-SANS-OBJET-1 — même repli qu'en §4/§5 pour §1 Identité : les vérifications proprio
  // SANS OBJET PAR NATURE d'une personne physique (BODACC, âge dirigeant, dénomination PM) ne sont
  // plus JETÉES en silence (Lot 4 les retirait du flux) — elles reviennent dans un repli « N sans
  // objet », replié par défaut (flux principal inchangé). Côté PM, les résidus « inconnu » masqués
  // sont des CONTRADICTIONS (RETOURS-11F F11), pas des « sans objet » → jamais surfacés.
  const proprioSansObjet = f && !f.proprietaire_moral
    ? ongletLines('proprio').filter((l) => /sans objet|dirigeant|personne morale|bodacc/i.test(l.detail ?? ''))
    : []
  const proprioSignal = proprioLines.filter((l) => (l.weight ?? 0) > 0).sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0))[0]
  // CORRECTION-1 — titulaire DGFiP non propriétaire (gérant, emphytéote…) : jamais « personne morale ».
  const proprioType = f?.proprietaire_moral?.est_proprietaire === false
    ? (f.proprietaire_moral.role_titulaire ?? 'propriétaire non identifié')
    : (f?.proprietaire_moral?.denomination ?? (f?.proprietaire_moral ? 'personne morale' : 'personne physique / non recensé'))
  // MINI-CORRECTIONS-2 (pt 6) — quand il n'y a PAS de personne morale au fichier DGFiP mais que la
  // base RATTACHE une copropriété (RNIC, déjà servie en `f.coproprietes` et affichée dans le tiroir),
  // l'en-tête disait « Non identifié » en contradiction avec son propre corps. On l'étiquette donc
  // « Copropriété » : le terrain d'une copro appartient au syndicat des copropriétaires, absent du
  // fichier des personnes morales — ce n'est pas un propriétaire « non identifié ». (OWNER_TYPES :
  // « copropriete » → « Copropriété ».) Fallback « Non identifié » conservé si ni PM ni copro.
  const copro0 = f?.coproprietes && f.coproprietes.length > 0 ? f.coproprietes[0] : undefined
  // Règles : zone PLU + SDP résiduelle (données déjà chargées).
  const reglesLines = ongletLines('regles')
  const reglesZone = f?.reglement_plu?.zones?.[0]?.zone
  // FRONT-CHIFFRES-2 (F01a) — famille de zone + verdict de constructibilité NEUVE SERVIS par la
  // cascade (moteur zone_servie, famille via labuse_zone_famille sur le subtype GPU) : même valeur
  // que le Pré-dossier et la garde SDP résiduelle. Le front ne dérive plus par regex sur le libellé.
  const zoneFamille = f?.reglement_plu?.zone_famille ?? null
  const reglesSdp = f?.surface_incertaine ? null : f?.potentiel_transformation?.sdp_residuelle_m2
  // RECETTE-PROD-1 (A1) — LECTURE UNIQUE DU BÂTI pour toute la fiche (tuile, Bâti, Urbanisme, Potentiel) :
  // même règle que BatiBlock (leBien.tsx:58). Sinon la fiche disait « bâti présent » / « bâti conservé »
  // (dérivés de reglesSdp>0) sur une parcelle que ses propres badges déclarent terrain nu (nb=0, emprise=0).
  const bati = (f?.le_bien?.nb_batiments ?? 0) > 0 || (f?.le_bien?.emprise_batie_m2 ?? 0) > 0
  // PPR-PARTIEL-FIX-1 (étape B) — partie HORS zone rouge d'une parcelle partiellement rouge servie 0
  // par prudence (foncier brut, reculs non appliqués, PAS une SDP). null hors gisement. Badge « à
  // étudier » sous la tuile SDP et au tiroir Potentiel — MÊME chiffre que le Dossier/Copilote.
  const horsRouge = f?.potentiel_transformation?.hors_ppr_rouge
  // SDP-UNIQUE-1 (E-007) — la SDP restante « bâti conservé » déduit un bâti dont la hauteur a été
  // SUPPOSÉE R+1 (ni LiDAR ni BD TOPO) : on le dit sous la tuile (ligne légende ambre, comme horsRouge).
  const hauteurSupposee = f?.potentiel_transformation?.hauteur_bati_supposee === true
  // M19 réf. · faisabilité au niveau fiche pour la MICRO-PREUVE fermée (gabarit / logements /
  // charge). MÊME queryKey ['bilan', idu] que Faisabilité/Bilan → cache partagé, zéro requête en +.
  // CHASSE-NAV-FIX-1 (N-2) : la requête `faisa` est montée plus haut (avant le garde disparue).
  const cap = faisa.data?.capacite
  const fo = cap?.fourchette
  // GABARIT-6 (P1) — l'en-tête « Urbanisme » lit la HAUTEUR RÉGLEMENTAIRE SOURCÉE par la MÊME fonction
  // que le tiroir §10 et l'outil (endpoint /outils/gabarit ; MÊME clé react-query que <GabaritLine>, cache
  // partagé, zéro requête en plus). Corrige GABARIT-AUDIT-1 : l'en-tête servait niveaux × 3 m (une
  // estimation d'étages présentée comme un « max »), qui contredisait le règlement cité et le tiroir §10.
  // CHASSE-NAV-FIX-1 (N-2) : la requête `gab` est montée plus haut (avant le garde disparue).
  // FRONT-CHIFFRES-2 (F01a) — verdict de constructibilité NEUVE servi par la cascade (famille ∉
  // A/N). Remplace la regex front `/^(A(?!U)|N)/` : la famille GPU (subtype) prime sur le libellé,
  // ce qui corrige les libellés-collision (cf. CHANGEMENTS.csv). `null` (famille inconnue) ≠ non
  // constructible : on ne barre pas une parcelle dont la zone n'est pas publiée.
  const nonConstructible = f?.reglement_plu?.constructible_neuf === false
  const motifSdpAbsente = f?.surface_incertaine ? 'surface incertaine'
    : f?.potentiel_transformation?.niveau === 'ppr_partiel' ? 'à étudier hors zone rouge'
    : 'capacité non chiffrée'
  // EXPORTS-FIX-4 (F4) — terrain NU : la tuile porte LE plancher des documents (surface à retenir), sous le
  // nom « Plancher possible » — jamais un second chiffre « bâti conservé » sur une parcelle sans bâti.
  const plancherNu = f?.potentiel_a_batir?.plancher_a_retenir ?? null
  const libTuileSdp = plancherNu ? 'Plancher possible' : 'SDP restante'
  const causeAu = motifTuileSdp(f?.potentiel_a_batir)   // FICHE-20-FIX-2 (3) — même cause que le Dossier
  // COCORICO-4 (lot M, temps 2) — parcelle marquée voirie/espace commun : la tuile « SDP restante »
  // affiche « — » + « voirie probable » (aucun chiffre), prime sur toute autre cause. Affichage pur
  // (le scoring/résiduel ne change pas). La section Potentiel porte la phrase (constructibilite.tsx).
  const voirie = f?.voirie?.marquee ? f.voirie : null
  const tuileSdp = voirie ? { v: '—', s: voirie.sdp_mention, vide: true, i: voirie.phrase_potentiel }
    : causeAu ? { v: causeAu.v, s: causeAu.s, vide: true,
    i: f?.potentiel_a_batir?.motif ?? 'Zone à urbaniser fermée : capacité non calculée.' } : plancherNu ? {
    v: `${fmtInt(plancherNu.valeur_m2)} m²`,
    s: plancherNu.source === "esquisse d'implantation" ? 'esquisse · terrain nu' : 'estimation rapide · terrain nu',
    vide: false,
    i: plancherNu.phrase ?? 'Surface de plancher à retenir (même chiffre que le Dossier, le Comparatif et le Bilan).',
  } : {
    v: reglesSdp == null ? '—' : `${fmtInt(reglesSdp)} m²`,
    s: reglesSdp == null ? motifSdpAbsente : reglesSdp === 0 ? 'pas de potentiel résiduel'
      : bati ? 'bâti conservé' : 'terrain libre',
    vide: reglesSdp == null,
    i: f?.surface_incertaine ? f.surface_incertaine_libelle ?? 'Surface du terrain incertaine.'
      : f?.potentiel_transformation?.libelle ?? 'Surface de plancher restant à bâtir en conservant les bâtiments existants.',
  }
  const libelleNonChiffre = reglesSdp == null && !nonConstructible && !f?.au_ouverture?.bloquant
    ? libellePotentielNonChiffre(f?.potentiel_a_batir) : null
  // CHIRURGICAL-FIX-1 (LOT A / LOT H pt 10) — le VERDICT servi (potentiel_a_batir) prime sur la seule
  // famille de zone : une parcelle en zone U mais non retenue pour une AUTRE raison (habitat interdit,
  // zone rouge) ne doit PAS afficher « PLU · constructible » dans la tuile Zone — le libellé
  // cohabitait avec « habitat interdit » de l'Analyse. Dans ce cas la tuile Zone reste neutre (« PLU »).
  const verdictNonConstructible = f?.potentiel_a_batir?.constructible === false
  // RETOURS-11F4 (F5) : logMax/capaciteNulle/logementsTxt (valeur d'en-tête Constructibilité) vivent
  // désormais dans `ConstructibiliteSection` (constructibilite.tsx). Fiche ne les calcule plus.
  // micro-preuve Règles : jauge = part de SDP DÉJÀ consommée (le reste = potentiel).
  const pctConsomme = f?.potentiel_transformation?.pct_consomme
  const reglesArticle = f?.reglement_plu?.zones?.[0]?.articles?.[0]?.reference
  // M55-N point 8 : l'en-tête « Règles d'urbanisme » porte une CONTRAINTE de gabarit (hauteur max)
  // — plus la SDP résiduelle, qui vivait AUSSI dans l'en-tête « Faisabilité » (doublon M55-L P14).
  // Faisabilité garde la SDP ; la SDP reste accessible dans le corps du tiroir (potentiel/faisa).
  // Hauteur absente (faisabilité non calculée) → pas de valeur d'en-tête (le micro-jauge porte
  // déjà zone + article), jamais la SDP ni un doublon du zonage.
  // M56-B3 fix 6 : la colonne droite d'Urbanisme n'est JAMAIS vide. Hauteur connue → « N m max » ;
  // sinon l'ÉTAT de constructibilité de la zone (A/N = non constructible) ; à défaut, le RefDrawer
  // affiche « — » (--txt-faint). Zone A (agricole) et N (naturelle) = inconstructibles par principe.
  // M57-P1 (Q5) : « non constructible » affirmait plus que ce que le code sait (préfixe de zone
  // seul ; STECAL différé, extensions non traitées). Reformulé « constructibilité très limitée »
  // + « i » citant les exceptions non évaluées. Le CALCUL et la règle de zone sont inchangés.
  // faîtage = le « max » réglementaire ; l'égout, si la règle le distingue, part en sous-ligne. Hauteur en
  // prospect (ex. Saint-Denis Ud) → « Non chiffrée ». Le calcul niveaux × étage reste dans la capacité
  // (11 étapes) sous « niveaux constructibles », jamais ici sous « max ».
  const gd = gab.data && gab.data.status === 'ok' ? gab.data : null
  const fmtH = (m: number) => m.toLocaleString('fr-FR')
  const reglesGabarit: ReactNode =
    gd && gd.hauteurStatus !== 'not_integrated' && gd.hauteurReglementaireM != null
      ? (gd.hauteurBase === 'egout'
          /* RECETTE-PROD-1 (A7) — hauteur table-graphique : valeur servie + étiquette « Estimé ». */
          ? `${fmtH(gd.hauteurReglementaireM)} m à l'égout${gd.hauteurEstimee ? ' · Estimé' : ''}`
          /* FICHES-V9 — sous-titre de section fermée = UNE info courte : « N m max » seul (l'égout
             descend dans la grille des règles ouverte, plus de sous-ligne « égout N m » ici). */
          : `${fmtH(gd.hauteurReglementaireM)} m max`)
      : gd && gd.hauteurStatus === 'not_integrated'
        /* not_integrated = hauteur en prospect (L≥H) ; la table graphique est désormais servie « Estimé » (branche ci-dessus). */
        ? <span className="t-val absent" style={{ maxWidth: 'none' }}>Non chiffrée (prospect)</span>
        : nonConstructible
          /* RETOURS-17 — le « i » (infobulle exceptions) est RETIRÉ du badge : libellé seul. */
          ? <span className="t-val absent" style={{ maxWidth: 'none' }}>constructibilité très limitée</span>
          : undefined
  // FICHE-RANGEMENT-1 Lot 1 (doublon #5) — `presc` (drapeaux EBC/ER) alimentait le bloc Signaux du
  // haut, retiré (doublon du tiroir « Dispositifs et périmètres »). Plus de lecteur → const retirée.

  // M56-B5 : conteneur fiche ramené de 440px (M55-L, +10 %) à 400px — sa largeur d'avant.
  // VALEUR UNIQUE ici (un critère, un seul endroit). `max-w-full` garde la fiche dans l'écran
  // aux petites largeurs (aucun débordement horizontal). Ne PAS toucher les tailles de texte
  // ni les paddings (calés en M56-B3 : panneau 14, .gr 10 vertical, .gr partagée).
  // SOURCES-MAJ-1 — parcelle sortie du cadastre : bandeau de courtoisie + liens cliquables vers les
  // remplaçantes (ouverte depuis un projet / le CRM / un suivi, elle ne doit JAMAIS donner une erreur).
  return (
    <FicheAccordionCtx.Provider value={accValueF}>
    <aside aria-label="Fiche de la parcelle" className="fiche-v6 apparition absolute right-0 top-0 z-10 flex h-full max-w-full flex-col border-l border-line shadow-2xl">
      {/* FIX-NU3-2 (M-A05) — la fiche est une région NOMMÉE (aria-label) et son IDU porte un rôle de
          titre de niveau 1 (plus bas) : le lecteur d'écran a enfin un point de repère + un titre. */}
      {/* C1 : le bandeau « écartée » séparé est retiré — le motif s'affiche à côté du badge
          (en-tête, plus bas) et « voir pourquoi » ouvre l'onglet « Pourquoi pas ». Les motifs
          sourcés y restent intégralement (R1 : rien n'est supprimé). */}
      {f?.evenement === 'rouge' && (
        <div className="shrink-0 border-b border-st-ecartee/40 bg-st-ecartee/15 px-5 py-2.5">
          {/* R3 (PJ5) : vocabulaire matrice non thermique — « priorité dossier » (thermique = tier P servi) */}
          <div className="flex items-center gap-2 text-xs font-medium text-st-ecartee">● ÉVÉNEMENT — force « priorité dossier »</div>
          {f.evenement_detail && <div className="mt-1 text-[11px] leading-snug text-st-ecartee/90">{f.evenement_detail}</div>}
        </div>
      )}

      {/* bloc MODULE (doctrine : en tête de fiche, violet) */}
      {modBlock && (
        <div className="shrink-0 border-b border-violet/20 bg-violet/[0.07] px-5 py-3">
          <p className="label-caps text-violet">Module · {modBlock.module}</p>
          <div className="mt-1.5 flex flex-col gap-1">
            {modBlock.lines.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3 text-[11px]">
                <span className="text-txt-dim">{k}</span>
                <span className="text-right text-txt">{v}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ═══ EN-TÊTE + CARTE VERDICT (DA §4). M56-B3 fix 3 : plus de filet ni de fond distinct
          sous l'en-tête — le panneau est un seul fond continu --bg-1 du haut au pied.
          M56-B3 fix 7 : padding panneau 16→14 (densité). ═══ */}
      {/* RECETTE-8 W12 — le conteneur défilant s'ouvre DÈS la carte d'en-tête : la tête ne « colle »
          plus au défilement (elle était flex-shrink:0, fixe, et recouvrait le contenu qui passait
          dessous). Elle défile désormais AVEC le reste — un seul corps qui défile du haut au pied.
          M56-B6 · DA-FICHE-v6 — EN-TÊTE en CARTE .head (identité + chiffres). */}
      {/* RETOURS-14 P3 — PLUS de pt-1 : le padding-haut du conteneur défilant décalait l'en-tête collé
          (sticky top:0 se cale au bord du padding), laissant un liseré de 4px au-dessus par lequel le
          contenu défilait. Sans padding-haut, l'en-tête colle au BORD du panneau (voir .tete-collee, coins
          hauts carrés = fond plein jusqu'au bord). L'espacement des tuiles reste porté par gap-3. */}
      {/* FICHE-FIX-5 (Lot B) — AUCUNE marge au-dessus de l'en-tête : le bloc collant est opaque
          (--bg-2) jusqu'au bord HAUT du panneau (lui-même --bg-0 opaque), plus de trou par lequel on
          voyait les boutons de carte derrière. (Annule le pt-2.5 flottant de FIX-4 A1.) */}
      {/* RECETTE-PROD-1 (A4) — pt-2 : petit espace (fond du panneau) au-dessus de la carte d'en-tête ;
          la carte se recolle à top:8px (.tete-collee) → pas de contenu qui défile dans l'interstice. */}
      {/* RETOURS-17 — plus de pt-2 : le petit espace noir au-dessus de la carte grise vit DANS le bloc
          collant (.tete-collee padding-top), qui se colle à top:0 — sinon la bande de 8 px laissait voir
          le contenu défiler au-dessus de l'en-tête. */}
      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto overflow-x-clip px-[14px] pb-4">
      {/* RETOURS-13 P7 — EN-TÊTE COLLÉ. SEUL le bloc identité (PARCELLE·commune, IDU, adresse, icônes,
          croix de fermeture) reste collé en haut au défilement — un client ferme la fiche sans remonter.
          Les 6 tuiles NE collent PAS (carte séparée dessous). Le bloc est un ENFANT DIRECT du conteneur
          défilant (sinon il décolle avec son parent) et NON dans une carte `overflow:hidden` (qui
          clipperait le sticky) : fond opaque + ombre pour couvrir ce qui passe dessous. FINITIONS-2 avait
          annulé un sticky qui embarquait AUSSI les tuiles et recouvrait le contenu ; ici, identité seule. */}
      <div className="tete-collee" data-fiche-tete-collee>
        {/* RETOURS-17 — la CARTE GRISE à bords arrondis (.tete-carte) est un enfant du bloc collant
            opaque (.tete-collee, fond --bg-0) : elle reste telle quelle, le fond noir la coiffe. */}
        <div className="tete-carte">
          {/* LIENS-1 (maquette Vic) — UNE ligne de boutons sur TOUTE la largeur, en deux groupes :
              à GAUCHE les liens vers l'extérieur (nouvel onglet) Cadastre · Pages Jaunes · Google Maps ·
              État des risques (Errial) · Google Earth ; à DROITE, séparées par un trait vertical fin,
              les actions sur la fiche : cloche · loupe · croix. La ligne
              « PARCELLE · COMMUNE » est RETIRÉE (doublon avec l'adresse, ci-dessous). Chaque bouton a
              son infobulle au survol (Tip). Mêmes boutons carrés, même taille, même style (.hbtn) ;
              les deux nouveaux (Errial, Earth) sans style particulier (monochrome, comme loupe/croix). */}
          <div className="head-actions" data-fiche-actions>
            <div className="hbtns hbtns-ext">
              {/* URL construites par les fonctions pures testées (liensExternes.ts). Logos publics
                  stockés en local (SVG inline, aucune requête externe). */}
              {f && (() => {
                const pj = pagesJaunes(f.adresse, f.commune)
                const er = errialUrl(f.adresse, f.commune)
                return (
                  <>
                    {f.coords && (
                      <Tip side="bottom" tip="Cadastre" garder>
                        <a data-cadastre-link className="hbtn" target="_blank" rel="noreferrer noopener"
                          href={cadastreGeoportailUrl(f.coords)} aria-label="Cadastre">
                          <LogoCadastre />
                        </a>
                      </Tip>
                    )}
                    {pj.url && (
                      <Tip side="bottom" tip="Pages Jaunes" garder>
                        <a data-fiche-pj data-pj-commune-seule={pj.commune_seule || undefined} className="hbtn"
                          target="_blank" rel="noreferrer noopener" href={pj.url} aria-label="Pages Jaunes">
                          <LogoPagesJaunes />
                        </a>
                      </Tip>
                    )}
                    {f.coords && (
                      <Tip side="bottom" tip="Google Maps" garder>
                        <a data-maps-link className="hbtn" target="_blank" rel="noreferrer noopener"
                          href={googleMapsUrl(f.coords, f.adresse, f.commune)} aria-label="Google Maps">
                          <LogoGoogleMaps />
                        </a>
                      </Tip>
                    )}
                    {/* État des risques — Errial (téléservice IAL de Géorisques) pré-rempli par
                        ADRESSE (son appli ne lit que ?adresse= ; repli commune annoncé). Triangle d'alerte. */}
                    {er.url && (
                      <Tip side="bottom" tip="État des risques (Errial)" garder>
                        <a data-errial-link data-errial-commune-seule={er.commune_seule || undefined} className="hbtn"
                          target="_blank" rel="noreferrer noopener" href={er.url} aria-label="État des risques (Géorisques / Errial)">
                          <LogoGeorisques />
                        </a>
                      </Tip>
                    )}
                    {/* RETOURS-17 — Google Earth EN LIGNE, centré sur la parcelle (plus de KMZ) :
                        ouvre earth.google.com/web positionné sur le centroïde. Globe. */}
                    {f.coords && (
                      <Tip side="bottom" tip="Ouvrir dans Google Earth" garder>
                        <a data-earth-link className="hbtn" target="_blank" rel="noreferrer noopener"
                          href={googleEarthUrl(f.coords, f.adresse, f.commune)} aria-label="Ouvrir dans Google Earth">
                          <LogoGoogleEarth />
                        </a>
                      </Tip>
                    )}
                  </>
                )
              })()}
            </div>
            <div className="hbtns hbtns-act">
              {/* RETOURS-17 — le trait vertical (.hsep) à côté de la cloche est RETIRÉ (demande Vic). */}
              <Tip side="bottom" tip="Suivre cette parcelle" garder>
                <WatchButton idu={idu} />
              </Tip>
              <Tip side="bottom" tip="Chercher dans la fiche" garder>
                <button className="hbtn" onClick={() => setFicheSearchOpen((o) => { if (o) setFicheQuery(''); return !o })}
                  style={ficheSearchOpen ? { borderColor: 'var(--mint)', color: 'var(--mint)' } : undefined}
                  aria-label="Rechercher dans cette fiche">
                  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"><circle cx="11" cy="11" r="6" /><path d="m20 20-3.5-3.5" /></svg>
                </button>
              </Tip>
              <Tip side="bottom" tip="Fermer" garder>
                <button className="hbtn" onClick={fermerFiche} aria-label="Fermer la fiche">
                  <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"><path d="M18 6 6 18" /><path d="m6 6 12 12" /></svg>
                </button>
              </Tip>
            </div>
          </div>
          {/* IDU complet (mono) en grand + copier, sous la ligne de boutons (RETOURS-15 : l'adresse
              et le secteur suivent en rangées pleine largeur). */}
          <div className="ref ref-sous-actions" data-fiche-idu role="heading" aria-level={1}>{iduComplet(idu) || 'Absent'}{iduComplet(idu) && <CopyIdu value={iduComplet(idu)} />}</div>

          {/* RETOURS-15 U7 — ADRESSE en rangée PLEINE LARGEUR (moins l'icône copier) : une ligne
              tant que ça tient, ellipse avec l'adresse complète au survol (title) sinon. Elle ne
              partage plus sa largeur avec les logos/cloche. M61 P5 — copiable (user-select). */}
          <div className={`addr addr-row${f?.secteur ? ' has-sect' : ''}`} data-fiche-adresse>
            <span style={{ userSelect: 'text', minWidth: 0 }}>{f?.adresse ?? CLIENT.fiche.adresseAbsente}</span>
            {f?.adresse && <CopyIdu value={f.adresse} aria="Copier l’adresse" titre="Copier l’adresse" okTitre="Adresse copiée" dataAttr="adresse" />}
            {!f?.adresse && (
              // RECETTE-8 W11 — « i » fonctionnel icône-seule → `garder` (sinon bulle muette, S10).
              <Tip side="top" tip={CLIENT.fiche.adresseAbsenteInfo} garder>
                <span data-adresse-absente-i role="button" tabIndex={0} aria-label="Pourquoi l’adresse manque"
                  style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', width: 14, height: 14, borderRadius: 9999, border: '1px solid var(--line-3)', color: 'var(--txt-dim)', fontSize: 9, fontWeight: 700, lineHeight: 1, cursor: 'help', verticalAlign: 'middle' }}>i</span>
              </Tip>
            )}
          </div>
          {/* COCORICO-4 (lot M, temps 2) — BADGE « Voirie ou espace commun » sous l'adresse, sur les
              parcelles marquées (parcel_voirie). Libellé servi par le back (voirie.badge). */}
          {voirie && (
            <div className="sect-line" data-fiche-voirie>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '2px 9px',
                borderRadius: 9999, background: 'rgba(245,158,11,.12)', color: '#f59e0b',
                border: '1px solid rgba(245,158,11,.32)', fontSize: 11, fontWeight: 600 }}>
                <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M4 19 10 5M14 5l6 14M9 10h6M8 14h8" /></svg>
                {voirie.badge}
              </span>
            </div>
          )}
          {/* GEOPF-3 — SECTEUR : lieu-dit BD NYME le plus proche (rayon borné), sous l'adresse. Rien si aucun.
              KELFONCIER-FIX-2 (Lot A) — RENTRÉ DANS LA CARTE : même padding horizontal (14px) que l'adresse
              via `.sect-line` (avant : `.addr` nu, sans padding → la ligne débordait à gauche, hors carte).
              Libellé gris (--txt-dim = maquette --mut), nom en clair (--txt-hi = maquette --txt), comme .sect. */}
          {f?.secteur && (
            <div className="sect-line" data-fiche-secteur>
              Secteur : <b>{f.secteur}</b>
            </div>
          )}
        </div>{/* /.tete-carte — RETOURS-17 : la carte grise arrondie */}
      </div>{/* /.tete-collee — RETOURS-13 P7 : bloc identité COLLÉ (les 6 tuiles ne collent pas) */}

      {/* RETOURS-13 P7 — les 6 tuiles vivent dans leur PROPRE carte, sous l'en-tête collé : elles
          DÉFILENT (elles ne collent pas). `shrink-0` OBLIGATOIRE : cette carte est un enfant flex
          DIRECT du conteneur défilant et son `overflow:hidden` ramène sa taille mini flex à 0 → sans
          shrink-0 elle s'écrase à 1px et clippe les 6 tuiles (l'ancien code l'enveloppait dans un div
          sans overflow, ce qui l'en protégeait). */}
      {/* RETOURS-26 (pt 6) — `marginTop:6` retiré : le `gap-3` (12px) du conteneur défilant suffit à
          séparer les tuiles de l'en-tête, au MÊME rythme que le reste de la fiche (plus de 6px en trop). */}
      <div className="head shrink-0" data-fiche-tuiles>
        {/* RETOURS-11 F1 — les trois accès (Cadastre · Pages Jaunes · Google Maps) ont MONTÉ dans
            l'en-tête à côté de la cloche, en boutons-logos (voir .hbtns ci-dessus). Les anciennes
            pastilles pleines sur deux lignes sont retirées. */}

        {/* FICHE-TUILES-OUTILS-1 Lot 1 — LE BANDEAU DE SIX CHIFFRES est REMIS sous l'en-tête (il avait
            été dissous en FICHE-RANGEMENT-2 Lot 1 ; à l'usage, la vue d'ensemble manquait avec un
            accordéon tout replié). Style d'origine (data-bandeau-chiffres, « i » de source par tuile).
            CHANGEMENT : « Taxe foncière » → « Risques » (compteur + niveau, comme le badge de §5).
            DOUBLON ASSUMÉ : ces six valeurs vivent AUSSI dans leur section — c'est un SOMMAIRE, pas
            une duplication. NE PAS les retirer lors d'un audit « une notion, un endroit ». */}
        {f && (() => {
          const nf = (n: number) => n.toLocaleString('fr-FR')
          // FRONT-CHIFFRES-2 (F01a) — sous-titre lu de la famille de zone SERVIE (cascade), plus du
          // préfixe du libellé.
          // CHIRURGICAL-FIX-1 (LOT A / LOT H pt 10) — famille U/AU : on n'affiche « constructible » /
          // « à urbaniser » QUE si le verdict ne ferme pas la parcelle (sinon « habitat interdit » et
          // « constructible » cohabiteraient). A/N gardent « agricole »/« naturelle » (déjà justes).
          const zoneSous = !zoneFamille ? undefined
            : (verdictNonConstructible && (zoneFamille === 'U' || zoneFamille === 'AU')) ? undefined
            : zoneFamille === 'AU' ? 'à urbaniser' : zoneFamille === 'U' ? 'constructible'
            : zoneFamille === 'A' ? 'agricole' : zoneFamille === 'N' ? 'naturelle' : undefined
          const pente = f.terrain?.pente_moy_deg
          // ECRANS-NOV-1 §1 — la 3e ligne = SOURCE : « RGE ALTI » + la pente en % (tan), comme la maquette
          // (« RGE ALTI · 25 % »). La bande verbale (modérée/forte) reste au tiroir Terrain.
          const pentePct = pente != null ? Math.round(Math.tan(pente * Math.PI / 180) * 100) : null
          const penteSous = pentePct != null ? `RGE ALTI · ${pentePct} %` : 'RGE ALTI'
          type Tuile = { l: string; v: string; s?: string; i?: string; vide?: boolean }
          const tuiles: Tuile[] = [
            (() => {
              // CONTENANCE-1 (garde-fou) — contenance < moitié du dessin : surface INDÉTERMINÉE.
              // Valeur COURTE (« Incertaine ») pour ne jamais tronquer ; sous-titre « plan ≠ cadastre » ;
              // l'explication complète (les deux mesures + la conséquence) vit dans l'infobulle.
              if (f.surface_incertaine) {
                return { l: 'Surface', v: 'Incertaine', s: 'plan ≠ cadastre',
                  vide: true,
                  i: `Plan : ${fmtM2(surfaceDessin(f))} · Cadastre : ${fmtM2(f.contenance_m2)}. Le plan cadastral et la contenance inscrite au cadastre diffèrent de plus du double — surface indéterminée, aucune capacité ni prix au m² n’est calculé tant que la source n’est pas tranchée.` } as Tuile
              }
              // CONTENANCE-1 (Lot B) — la Surface affichée = contenance cadastrale (chiffre de
              // l'acte) si présente, sinon dessin du plan (repli). B3 : ligne discrète « Dessin du
              // plan » quand l'écart dépasse 1 % ; B4 : mention « mesurée sur le plan » en repli.
              const st = surfaceTerrain(f)
              const cadastre = surfaceSource(f) === 'cadastre'
              // ECRANS-NOV-1 §1 — la 3e ligne de la tuile = la SOURCE (style fiche commune), plus le
              // détail « Dessin du plan » (qui reste dans l'infobulle « i » et dans la section Terrain).
              const sous = cadastre ? 'contenance cadastrale' : 'mesurée sur plan'   // FICHE-20-FIX-1 C12
              const info = cadastre
                ? 'Contenance inscrite au cadastre (DGFiP).'
                : 'Contenance cadastrale indisponible : surface mesurée sur le contour du plan cadastral (géométrie).'
              return { l: 'Surface', v: st != null ? fmtM2(st) : '—', s: sous, vide: st == null, i: info } as Tuile
            })(),
            { l: 'Zone', v: reglesZone ?? 'Non publié au GPU', s: zoneSous ? `PLU · ${zoneSous}` : 'PLU', vide: reglesZone == null },
            // FICHES-V9 (Lot A) — BÂTI en 3e position (remplace l'Exposition, qui redescend dans Terrain) :
            // emprise bâtie au sol + « N bâtiment(s) ». le_bien absent ou nb_batiments==0 → « Nu ».
            (() => {
              const lb = f.le_bien
              const nb = lb?.nb_batiments ?? 0
              const emprise = lb?.emprise_batie_m2
              if (!lb || nb === 0) return { l: 'Bâti', v: 'Nu', s: 'terrain nu', vide: true } as Tuile
              return { l: 'Bâti', v: emprise != null ? fmtM2(emprise) : '—', s: `${nf(nb)} bâtiment${nb > 1 ? 's' : ''}`, vide: emprise == null } as Tuile
            })(),
            { l: 'Pente', v: pente != null ? `${nf(pente)}°` : '—', s: penteSous, vide: pente == null },
            { l: 'Pièges et risques', v: nbContraintes == null ? '—' : nf(nbContraintes),
              // FICHES-V9 (correction) — sous-titre COURT du piège le plus grave, sur une ligne (sans le
              // préfixe « le plus grave : » qui débordait de la case) : « aléa faible », « zone rouge »…
              s: nbContraintes == null ? etatContraintes : (() => {
                const pg = pieges?.plus_grave
                if (!pg) return 'aucun relevé'
                const niv = pg.libelle.match(/niveau (fort|moyen|faible)/i)?.[1]
                if (/^al[ée]a/i.test(pg.libelle) && niv) return `aléa ${niv}`
                if (/zone rouge/i.test(pg.libelle)) return 'zone rouge'
                if (/zone bleue/i.test(pg.libelle)) return 'zone bleue'
                return pg.libelle.split(' — ')[0].split(' (')[0]
              })(),
              vide: nbContraintes == null },
            { l: libTuileSdp, ...tuileSdp, i: undefined },
          ]
          return (
            <div className="stats" data-bandeau-chiffres>
              {tuiles.map((c) => (
                <div className="stat" key={c.l}>
                  {/* ECRANS-NOV-1 §1 — style fiche commune : la VALEUR (mono, en grand) d'abord, puis le
                      LIBELLÉ, puis la SOURCE. (Avant : libellé en tête, valeur dessous.) */}
                  <div className={`stat-v${c.vide ? ' vide' : ''}`}>{c.v}</div>
                  {/* FICHES-V9 (Lot A) — plus de « i » de source ni de nom de source dans les cases :
                      valeur + libellé + note courte seulement (maquette En-tete). */}
                  <div className="stat-l">
                    {c.l.toUpperCase()}
                  </div>
                  {c.s && <div className="stat-s">{c.s}</div>}
                  {/* PPR-PARTIEL-FIX-1 (étape B) — sous la tuile SDP restante : la parcelle touche une
                      zone rouge PPR (servie 0 par prudence) mais garde du foncier HORS rouge (≥ 200 m²).
                      On le RÉVÈLE « à étudier » (jamais « constructible »). Même chiffre que le tiroir
                      Potentiel, le Dossier et le Copilote (source unique db.surface_hors_ppr_rouge). */}
                  {/* RECETTE-PROD-1 (3) — la pastille `<Badge>` (inline-flex, rounded-full, padding)
                      débordait de la case « SDP RESTANTE » (grille 3 colonnes, cellule ~130 px) : son
                      texte + le « i » ne tiennent pas dans la pilule sans sortir du cadre. Vic : « ligne
                      compacte sous la valeur, dans la DA ». On remplace la pilule par une LIGNE de
                      légende ambre (même échelle 9 px que `.stat-s`), qui passe à la ligne dans la
                      cellule (`min-w-0`, pas de pilule) → plus de débordement. Chiffre/source inchangés. */}
                  {c.l === libTuileSdp && horsRouge && (
                    <div data-hors-ppr-rouge className="mt-1 flex items-start gap-1 text-[9px] leading-tight text-amber">
                      <span className="min-w-0 break-words">Hors zone rouge : {fmtInt(horsRouge.hors_rouge_m2)} m² ({horsRouge.pct} %) — à étudier</span>
                      <InfoI aria="Sur la partie hors zone rouge"
                        tip={`Les droits sont servis à 0 par prudence : la parcelle touche une zone rouge PPR. ${fmtInt(horsRouge.hors_rouge_m2)} m² restent hors de cette zone. Surface brute, reculs non appliqués, accès et unité du terrain à vérifier. Ce n'est pas un certificat de constructibilité.`} />
                    </div>
                  )}
                  {/* SDP-UNIQUE-1 (E-007) — le bâti déduit a une hauteur SUPPOSÉE R+1 (ni LiDAR ni BD
                      TOPO) : ligne légende sous la tuile, même échelle 9 px que horsRouge. La SDP
                      restante « bâti conservé » est donc à confirmer. */}
                  {c.l === libTuileSdp && hauteurSupposee && (
                    <div data-hauteur-supposee className="mt-1 flex items-start gap-1 text-[9px] leading-tight text-amber">
                      <span className="min-w-0 break-words">Hauteur du bâti supposée R+1 — SDP restante à confirmer</span>
                      <InfoI aria="Hauteur du bâti supposée"
                        tip="La SDP restante « bâti conservé » déduit le bâti existant. Faute de mesure (ni LiDAR à l'égout, ni hauteur BD TOPO), sa hauteur est supposée R+1 (un niveau). La surface déduite — donc la SDP restante — est à confirmer par une étude." />
                    </div>
                  )}
                </div>
              ))}
            </div>
          )
        })()}
        </div>{/* /.head — carte des 6 tuiles (défile ; l'en-tête identité au-dessus reste collé, P7) */}
        {/* RETOURS-9 (Q8.1) — ONGLETS Analyse · Autour · Actions RETIRÉS : retour à la fiche UNIQUE qui
            défile. « Autour » est un tiroir de la fiche (et existe dans les outils) ; « Actions » (CRM/
            Projet/exports) vit déjà en pied de fiche. Plus rien à choisir : tout défile d'un seul tenant. */}

      {/* M68 P1a — DÉFILEMENT UNIQUE : le bloc Analyse (CTA + carte verdict), la bannière RNU, les
          signaux, puis les tiroirs / actions / exports / mention légale vivent tous DANS ce conteneur
          `overflow-y-auto flex-1`. La fiche défile donc jusqu'au pied EN TOUTE circonstance (bloc
          Analyse absent / déplié / replié, synthèse ouverte, n'importe quel tiroir ouvert). Avant M68,
          le bloc Analyse était dans le wrapper flex-shrink:0 et affamait ce conteneur (cf. RAPPORT_M68).
          RETOURS-9 (Q8.1) — plus d'onglet : ce conteneur est le SEUL corps défilant de la fiche.
          RECETTE-8 W12 — ce conteneur est désormais OUVERT plus haut (juste avant la carte d'en-tête)
          pour que la tête défile avec le reste ; ici on ne rouvre plus rien. */}
        {/* wrapper NON-flex : conserve l'espacement interne d'origine du bloc Analyse (marges inline). */}
        <div>

        {/* M55-L point 5 — VERDICT À LA DEMANDE. À l'ouverture (verdict non encore demandé pour
            cette parcelle dans la session), un BOUTON vert remplace le bloc verdict — l'avis n'est
            jamais imposé à qui veut d'abord des informations. C'est le SEUL élément vert de ce
            niveau. Au clic, le bloc verdict complet se déploie (mémorisé par parcelle, session).
            Vaut aussi en mode factuel (le bouton apparaît pareillement : rien n'est imposé, tout
            est accessible). Les PDF gardent le verdict sans condition (rail back inchangé). */}
        {/* RETOURS-13 P1 — EN-TÊTE À DEUX BOUTONS (« Synthèse IA » retirée). Même rangée (.ia = flex),
            même hauteur (Bouton 32px) : « Demander à LABUSE d'analyser la parcelle → » (principal,
            plein, vert) + « Poser une question » (secondaire, Copilote). L'analyse RÉVÈLE le verdict
            SERVI : f.analyse_labuse vient de getFiche(idu) = `/parcels/{idu}?source=${SOURCE}`, où
            SOURCE = VITE_RUN_LABEL injecté depuis config/served_run.txt (run servi). Aucune version
            de scoring codée en dur : la bascule q_v11→q_v15 change le run servi, la fiche suit sans
            toucher au code. « Poser une question » déploie le Copilote (AskBar) juste dessous. */}
        {f && (
          <>
            {iaOuvert !== 'question' && (
              <div className="ia">
                {/* ECRANS-NOV-1 §1 — « Analyse LABUSE » (vert) RESTE côte à côte avec « Copilote » (mauve)
                    même une fois l'analyse révélée (la carte se déploie dessous) : les deux boutons, même
                    taille, sont toujours la paire d'entrée (maquette). */}
                {verdict && (
                  <Bouton data-demander-analyse niveau="primaire" ton="vert" className="flex-1" onClick={() => revelerVerdict(idu)}>
                    {CLIENT.fiche.demanderAnalyse}
                  </Bouton>
                )}
                {/* MINI-CORRECTIONS-2 (pt 2) — icône retirée, texte « Copilote » seul (demande Vic). */}
                {/* FICHES-V9 (Lot A) — Copilote reprend sa largeur de mot (plus de flex-1) : « Analyse
                    LABUSE » prend la place restante, Copilote et 3D restent compacts (maquette En-tete). */}
                <Bouton onClick={() => setIaOuvert('question')} data-askbar-open niveau="secondaire" ton="ia">
                  Copilote
                </Bouton>
                {/* FICHES-V9 (Lot A) — bouton « 3D » (bord vert) : ouvre le MÊME menu de relief que la
                    carte (MapToolbar RELIEFS) — Aucun (2D) / Relief seul / Relief + bâtiments —, câblé sur
                    terrain3d + batiVisible du store useApp. Mode courant lu des mêmes champs. */}
                {(() => {
                  const mode = !terrain3d ? 'flat' : batiVisible ? 'bati' : 'relief'
                  const reliefs = [
                    { key: 'flat', label: 'Aucun (2D)', apply: () => setTerrain3d(false) },
                    { key: 'relief', label: 'Relief seul', apply: () => { setTerrain3d(true); setBatiVisible(false) } },
                    { key: 'bati', label: 'Relief + bâtiments', apply: () => { setTerrain3d(true); setBatiVisible(true) } },
                  ]
                  return (
                    <div className="relative shrink-0">
                      <button data-fiche-3d aria-expanded={menu3dOuvert} aria-haspopup="menu"
                        onClick={() => setMenu3dOuvert((o) => !o)} aria-label="Voir la parcelle en 3D"
                        className={`flex h-8 items-center rounded-md border px-3 text-[13px] font-bold transition-colors duration-quick ${
                          menu3dOuvert || terrain3d ? 'border-mint bg-mint text-mint-ink' : 'border-mint bg-transparent text-mint hover-fill'}`}>
                        3D
                      </button>
                      {menu3dOuvert && (
                        <>
                          <div className="fixed inset-0 z-10" onClick={() => setMenu3dOuvert(false)} />
                          <div role="menu" className="floating absolute right-0 top-9 z-20 w-56 p-2">
                            <p className="label-caps px-1">Relief</p>
                            <div className="mt-1 flex flex-col gap-0.5">
                              {reliefs.map((r) => (
                                <button key={r.key} role="menuitemradio" data-relief={r.key} aria-checked={mode === r.key}
                                  onClick={() => { r.apply(); setMenu3dOuvert(false) }}
                                  className={`rounded-md px-2 py-1.5 text-left text-[13px] transition-colors duration-quick ${
                                    mode === r.key ? 'bg-mint font-semibold text-mint-ink' : 'text-txt hover-fill'}`}>
                                  {r.label}
                                </button>
                              ))}
                            </div>
                          </div>
                        </>
                      )}
                    </div>
                  )
                })()}
              </div>
            )}
            {iaOuvert === 'question' && <AskBar idu={idu} zone={null} startOpen onClose={() => setIaOuvert('aucun')} />}
          </>
        )}
        {/* ══════ ANALYSE-1 — CARTE « ANALYSE LABUSE » (nouveau moteur : Score LABUSE + Signal) ══════
            À la demande (verdictRevele). La BANDE en toutes lettres (mot + couleur franche, dominante),
            le Signal de mutation en BADGE SECONDAIRE, et les contributions FR EN ENTIER (ce qui monte /
            ce qui baisse). Aucun chiffre brut de score ni de probabilité. « Analyse incomplète » montre
            sa cause. Le score ne s'affiche QUE sur la fiche et dans l'Analyse (mandat §4). */}
        {f?.analyse_labuse?.bande && verdictRevele && (
          // RETOURS-17 — la carte n'affiche plus l'identifiant de run : plus de prop `version`.
          // La fiche lit toujours le run servi via getFiche(idu) = `/parcels/{idu}?source=${SOURCE}`,
          // mais ce détail serveur n'est jamais montré côté client.
          <AnalyseLabuseCard analyse={f.analyse_labuse!} zone={zoneFamille}
            onClasserPar={() => { setVerdictGlobal(true); fermerFiche() }}
            onComprendre={() => setComprendreOuvert(true)} />
        )}
        {/* ECRANS-NOV-1 §1 — « Comprendre l'analyse » : même panneau que l'écran d'analyse, en modale. */}
        {comprendreOuvert && <ComprendreAnalyse onClose={() => setComprendreOuvert(false)} />}
        {/* CARTE VERDICT (ancien moteur, run servi) — teintée selon le tier. ANALYSE-1 : MASQUÉE dès que
            le nouveau moteur porte un verdict (`analyse_labuse`), pour qu'aucun ancien mot (Priorité / À
            suivre / Sans signal / Écartée) n'apparaisse sur la fiche. La réglette « ×N vs moyenne » et la
            fréquence par tier (ancien moteur) tombent avec elle — à re-brancher sur le nouveau moteur si
            Vic le souhaite (hors mandat ANALYSE-1). */}
        {f && verdict && verdictRevele && !f.analyse_labuse && (
          // M61 P2 — le bloc Analyse est un TIROIR : en-tête cliquable (Analyse LABUSE + verdict au
          // repli + chevron), corps repliable. État par parcelle (analyseReplie), déplié par défaut,
          // INDÉPENDANT de l'accordéon exclusif des 7 tiroirs (aucun autre tiroir ne se ferme).
          <div data-verdict-card style={{ marginTop: 8, background: `${verdict.color}12`, border: `1px solid ${verdict.color}59`, borderRadius: 6, overflow: 'hidden' }}>
            <button data-analyse-toggle onClick={() => toggleAnalyseReplie(idu)} aria-expanded={!analyseReplie}
              style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, background: 'none', border: 0, cursor: 'pointer', padding: '13px 16px', textAlign: 'left' }}>
              <span style={{ display: 'flex', alignItems: 'baseline', gap: 9, minWidth: 0, flexWrap: 'wrap' }}>
                <span style={{ fontSize: 10, letterSpacing: 1.4, color: 'var(--lab)', textTransform: 'uppercase' }}>Analyse LABUSE</span>
                {analyseReplie && <span data-analyse-verdict style={{ fontSize: 14, fontWeight: 600, color: verdict.color }}>{verdict.label}</span>}
              </span>
              {/* RECETTE-2 (T8) — chevron UNIQUE partagé (fermé = ◀, ouvert = ▼ vert) comme la fiche commune. */}
              <Chevron open={!analyseReplie} />
            </button>
            {!analyseReplie && (
            <div data-analyse-corps style={{ padding: '0 16px 15px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
              <div style={{ minWidth: 0 }}>
                <p style={{ margin: 0, fontSize: 10, letterSpacing: 1.4, color: 'var(--lab)' }}>VERDICT LABUSE</p>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 9, marginTop: 5, flexWrap: 'wrap' }}>
                  <span data-badge-verdict style={{ fontSize: 23, fontWeight: 500, color: verdict.color, lineHeight: 1 }}>{verdict.label}</span>
                  {v2Pilote && f.score_v2?.rang != null && montreMultiple && (
                    <span style={{ fontSize: 12, color: 'var(--lab)' }}>rang {f.score_v2.rang}</span>
                  )}
                  {verdictEcartee && (
                    <span data-ecartee-motif style={{ fontSize: 12, color: 'var(--lab)' }}>
                      · {ecarteeMotif} <button onClick={() => document.querySelector('[data-analyse-motifs]')?.scrollIntoView({ behavior: 'smooth', block: 'center' })} style={{ background: 'none', border: 0, padding: 0, color: '#E8695A', textDecoration: 'underline', cursor: 'pointer', fontSize: 12 }}>{CLIENT.fiche.ecarteeVoir}</button>
                    </span>
                  )}
                </div>
              </div>
              {f.score_v2 != null && (
                <div style={{ textAlign: 'right', flexShrink: 0 }}>
                  {/* FICHE-RANGEMENT-1 Lot 1 (doublon #7) — la « Probabilité de vente sous 1 an » (fraction)
                      vit UNE fois, dans le bloc canonique ScoreV2Block plus bas (qui seul porte percentile,
                      rang et les badges copro/veille/événement). On retire l'écho de l'en-tête du verdict ;
                      le mot d'échelle (unique) reste ici, à côté du verdict. */}
                  {/* mot d'échelle : en couleur du tier quand servable ; ATTÉNUÉ quand écartée à
                      signal fort (le mot ne doit pas faire promesse à côté d'un statut mort). */}
                  {f.score_v2.verbal?.mot && (
                    <p style={{ margin: '2px 0 0', fontSize: 11.5, fontWeight: 600, color: signalEcarte ? '#8C7468' : verdict.color }}>
                      {signalEcarte ? <>{f.score_v2.verbal.mot} <span style={{ fontWeight: 500, color: 'var(--lab)' }}>· écartée</span></> : f.score_v2.verbal.mot}
                    </p>
                  )}
                </div>
              )}
            </div>
            {/* M52 Lot 1 — réglette de position (×N, échelle LOG — arbitrage Vic L2, plus le
                percentile rang), fréquence mesurée par tier, « pourquoi ce score ». Présentation ;
                aucun calcul. Pas de note /100, pas d'étoiles (doctrine). */}
            {f.score_v2 && (
              <div style={{ margin: '12px 0 0' }}>
                {/* PALIERS-1 — la réglette de position (×N vs moyenne commune) : Priorité / À suivre
                    seulement (+ le cas écartée-signal-brut). « Sans signal » ne l'affiche pas. */}
                {f.score_v2.verbal?.reglette_pct != null && (montreMultiple || signalEcarte) && (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 9.5, color: 'var(--txt-off)', marginBottom: 3 }}>
                      <span>moyenne</span><span>très forte</span>
                    </div>
                    <div style={{ position: 'relative', height: 7, borderRadius: 4, background: 'linear-gradient(90deg,#3a4d44,#6fb3d9 35%,#ffc266 70%,#ff7a59)' }}>
                      <i data-reglette style={{ position: 'absolute', top: -3, left: `${f.score_v2.verbal.reglette_pct}%`, width: 3, height: 13, background: '#fff', borderRadius: 4, boxShadow: '0 0 5px #000' }} />
                    </div>
                  </>
                )}
                {/* écartée/déclassée à signal fort : l'écartement PRIME — dit pourquoi la fréquence
                    est absente (doctrine étage 0 M5). Bordure « terre éteinte », pas de menthe. */}
                {signalEcarte && (
                  <p data-signal-ecarte style={{ margin: '9px 0 0', fontSize: 11, color: '#b9a898', borderLeft: '3px solid #8C7468', paddingLeft: 8 }}>
                    La parcelle porte {(multBase ?? 0) >= 4 ? 'un signal fort' : 'un signal au-dessus de la moyenne'}{f.score_v2.fraction ? <> ({f.score_v2.fraction} sous 1 an)</> : null} <b>mais elle est écartée</b>{motifEcart ? <> : {motifEcart.toLowerCase()}</> : null} — l’écartement prime. La fréquence par tier ne s’affiche pas.
                    <span aria-label="Le signal est réel ; l’écartement (étage 0) prime sur le signal (doctrine M5). On montre le signal ET la raison de l’écart." style={{ marginLeft: 4, cursor: 'help', borderBottom: '1px dotted #5f7568' }}>ⓘ</span>
                  </p>
                )}
                {f.score_v2.verbal?.frequence && (
                  <p data-freq style={{ margin: '9px 0 0', fontSize: 11, color: 'var(--txt-dim)', borderLeft: '3px solid #5fd0a8', paddingLeft: 8 }}>
                    {f.score_v2.verbal.frequence.sous_moyenne
                      ? <>Fréquence de vente en dessous de la moyenne de l’île (à horizon plus lointain).</>
                      : <>Parmi les parcelles de ce niveau, environ <b>{f.score_v2.verbal.frequence.sur_100} sur 100</b> ont été vendues en {f.score_v2.verbal.frequence.fenetre}, contre ~{f.score_v2.verbal.frequence.base_sur_100} sur 100 en moyenne.</>}
                    <span aria-label={f.score_v2.verbal.frequence.source_dite} style={{ marginLeft: 4, cursor: 'help', borderBottom: '1px dotted #5f7568' }}>ⓘ</span>
                  </p>
                )}
                {/* FICHE-RANGEMENT-1 Lot 1 (doublon #6) — « Pourquoi ce score » vivait DEUX fois dans la
                    même carte Analyse (ici en inline + dans ScoreV2Block juste dessous). On garde le bloc
                    canonique ScoreV2Block (self-fetch /v2/score, versionné, porte percentile/rang/badges)
                    et on retire l'écho inline. Réglette et fréquence (non dupliquées) restent au-dessus. */}
              </div>
            )}
            {/* chips d'arguments — M61 P3 : les pastilles « constructible {zone} » et « N vigilance(s) »
                sont RETIRÉES (doublon au mot près des tiroirs Urbanisme et Risques). Reste le seul
                signal qui n'existe nulle part ailleurs à ce niveau : le signal propriétaire (violet). */}
            {proprioSignal && (
              <div style={{ margin: '13px 0 0', paddingTop: 12, borderTop: `1px solid ${verdict.color}33`, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <span style={{ fontSize: 11, background: '#1c1630', color: '#c9b6f2', border: '1px solid #3d3159', borderRadius: 6, padding: '3px 9px' }}>{fmtLibelleBrut(proprioSignal.detail).replace(/\s*—.*$/, '').slice(0, 34)}</span>
              </div>
            )}
            {/* DENSIFIER-PLI (PISCINES-2 Lot B) — le badge « Densifier l'existant — rang N/M » lisait le
                précalcul figé `parcel_renouvellement` (plus aucun écran ne le lit). Le potentiel de
                densification s'obtient maintenant via le filtre « Déjà bâti » + « SDP restante » (porte
                ci-dessus), sur le run servi. Badge retiré. */}

            {/* ═══ M55-O phase 2.1b — BLOC ANALYSE : TOUT l'avis LABUSE rassemblé (déployé au clic) ═══
                Aujourd'hui éparpillé (P dans « Les données », motifs dans « Pourquoi pas ? »,
                renouvellement et éligibilité en tiroirs) → réuni ici. Aucune donnée nouvelle. */}
            {/* P (probabilité de mutation) + « Pourquoi ce score » — déménagé du tiroir Les données. */}
            <div data-analyse-p style={{ marginTop: 13, paddingTop: 12, borderTop: `1px solid ${verdict.color}33` }}>
              <ScoreV2Block idu={idu} montreRang={montreMultiple} />
            </div>
            {/* M61 P4 — la section « RENOUVELLEMENT — POURQUOI CE RANG » a été REGROUPÉE dans le
                dépliant « Pourquoi ce rang » juste sous le rang (voir data-renouv-pourquoi ci-dessus). */}
            {/* Motifs rédhibitoires (« Pourquoi pas ? ») — tiroir entier absorbé. */}
            {(verdictEcartee || f.lines.some((l) => l.result === 'SOFT_FLAG')) && (
              <div data-analyse-motifs style={{ marginTop: 12, paddingTop: 12, borderTop: `1px solid ${verdict.color}33` }}>
                <p style={{ margin: '0 0 8px', fontSize: 10, letterSpacing: 0.8, color: 'var(--lab)', textTransform: 'uppercase' }}>Pourquoi pas ?</p>
                <PourquoiPasTab idu={idu} />
              </div>
            )}
            {/* Vérifications d'éligibilité — ✓ N passées (contrôles PASS du tiroir Urbanisme, repliés). */}
            <EligibiliteReplie lines={reglesLines} color={verdict.color} />
            </div>
            )}
          </div>
        )}

        {/* M65 P1 — le BANDEAU D'ATTENTION ambre « Marché peu actif à … » (ancien .band replié
            sur f.qualite_commune.degradee) est SUPPRIMÉ. La donnée n'est pas perdue : le tiroir
            « Qualité de la mesure · <commune> » (data-qualite-commune, plus bas) porte le détail
            complet (RR intra, échantillon, base %, libellé, source) dès que qualite_commune existe. */}

        {/* MANDAT RNU (B3) : bannière commune sans document local — étiquetage OBLIGATOIRE,
            flag général (config/rnu_communes.yaml). Jamais une affirmation de constructibilité ;
            la PAU est une ESTIMATION (wording validé Vic, servi par l'API — jamais reformulé ici). */}
        {/* MINI-CORRECTIONS-2 (pt 3) — version COMPACTE pour les communes au RNU (Saint-Philippe…) :
            le bandeau tenait sur 5-6 lignes. On garde (1) la ligne de titre, (2) la ligne « Parcelle
            DANS/HORS l'enveloppe urbanisée estimée » ; TOUT le reste (le détail du régime national +
            l'avertissement sur l'estimation de l'enveloppe) passe dans le « i » au survol. Aucune
            information supprimée — seulement repliée. */}
        {f?.rnu && (
          <div data-rnu-banner style={{ marginTop: 10, background: '#2a2213', border: '1px solid #4a3c20', borderRadius: 6, padding: '9px 12px' }}>
            <p style={{ margin: 0, fontSize: 11.5, fontWeight: 600, color: '#e6b15c', display: 'flex', alignItems: 'baseline', gap: 2 }}>
              <span style={{ minWidth: 0 }}>⚠ {f.rnu.libelle}</span>
              <InfoI aria="Détail du régime au règlement national d'urbanisme" tip={
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxWidth: 260 }}>
                  <span>{f.rnu.detail}</span>
                  {f.rnu.avertissement_pau && <span>{f.rnu.avertissement_pau}</span>}
                </div>
              } />
            </p>
            {f.rnu.dans_pau != null && (
              <p data-rnu-pau style={{ margin: '4px 0 0', fontSize: 10.5, lineHeight: 1.5, color: '#e6b15c' }}>
                {f.rnu.dans_pau ? 'Parcelle DANS l’enveloppe urbanisée estimée.' : 'Parcelle HORS de l’enveloppe urbanisée estimée.'}
              </p>
            )}
          </div>
        )}

        {/* M29 (b)/(b) — signaux mérite/héritage (#9) et acquérabilité (#11) : information
            seule, libellés factuels arbitrés, AUCUN effet de classement. Champs absents = rien. */}
        {(f as any)?.entree_tete?.libelle && (
          <p data-entree-tete style={{ margin: '8px 0 0', fontSize: 11, color: '#8FA69A' }}>
            {(f as any).entree_tete.libelle} <span style={{ color: '#5a6b62' }}>({(f as any).entree_tete.etiquette})</span>
          </p>
        )}
        {(f as any)?.acquerabilite?.libelle && (
          <p data-acquerabilite style={{ margin: '4px 0 0', fontSize: 11, color: '#8FA69A' }}>
            assemblage : {(f as any).acquerabilite.libelle}
          </p>
        )}

        {/* M56-B4 point 2 — les drapeaux EBC / ER (prescriptions PLU, information seule) ne
            flottent plus dans le flux d'ACTIONS : ils descendent sous un micro-label « SIGNAUX »,
            juste avant LE TERRAIN (rendu plus bas). */}
        </div>{/* /wrapper non-flex du bloc Analyse (M68 P1a) — la suite défile aussi */}

      {ficheSearchOpen && (
        <div className="shrink-0 border-b border-line bg-surface-2">
          <div className="flex items-center gap-2 px-5 py-2">
            <input autoFocus data-fiche-search value={ficheQuery} onChange={(e) => setFicheQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Escape' && (setFicheQuery(''), setFicheSearchOpen(false))}
              placeholder="Chercher dans cette fiche (risque, réseau, ICPE…)"
              className="min-w-0 flex-1 rounded-md border border-line-2 bg-surface-3 px-2.5 py-1 text-xs text-txt placeholder:text-txt-dim focus:outline-none" />
            {/* FICHE-RECHERCHE-1 — accord correct (« 1 résultat surligné ») ; « aucun résultat »
                (jamais un compteur à zéro). Le compteur = le nombre de LIGNES trouvées (la liste). */}
            {fq && <span data-fiche-search-count className="shrink-0 text-[11px] text-txt-mut">{results.length === 0
              ? 'aucun résultat'
              : `${results.length} résultat${results.length > 1 ? 's' : ''} surligné${results.length > 1 ? 's' : ''}`}</span>}
          </div>
          {/* FICHE-RECHERCHE-1 — la LISTE des résultats sous la barre : libellé de la ligne + sa
              section. Un clic ouvre la section (déjà ouverte via forceOpen) et scrolle jusqu'à la
              ligne, surlignée plus fort (goToResult). */}
          {fq && results.length > 0 && (
            <div data-fiche-results className="max-h-52 overflow-y-auto border-t border-line/60">
              {results.map((r) => (
                <button key={r.key} data-fiche-result onClick={() => goToResult(r)}
                  className={`flex w-full items-baseline justify-between gap-3 px-5 py-1.5 text-left text-[11px] transition-colors hover:bg-surface-3 ${focusKey === r.key ? 'bg-surface-3' : ''}`}>
                  <span className="min-w-0 truncate text-txt">{r.label}</span>
                  <span className="shrink-0 text-[10px] uppercase tracking-wide text-txt-dim">{r.section}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* M19 (réf. ordre) : la barre d'onglets est RETIRÉE — la fiche est une pile de tiroirs
          empilés, navigable au scroll ; plus de navigation par onglets. */}

      {/* M68 P1a — l'ancien conteneur de défilement est FUSIONNÉ dans celui ouvert après l'en-tête
          (plus haut) : un seul conteneur `overflow-y-auto flex-1` pour tout le corps de la fiche. */}
        {/* FICHE-RANGEMENT-2 Lot 3 — plus de liste à plat qui remplaçait la fiche : la recherche
            garde la pile, ouvre tous les tiroirs (forceOpen) + les « sans objet », et surligne
            les correspondances en place (effet CSS.highlights). Le compteur est dans la barre. */}
        {isLoading && <Squelette lignes={6} label="Chargement de la fiche" />}
        {isError && (is429(error) ? (
          <RateLimit429 error={error} refetch={refetch} />
        ) : estParcelleIntrouvable(error) ? (
          /* CORRECTION-4 — la référence n'existe pas au cadastre : on le DIT (pas « hors périmètre »). */
          <ParcelleIntrouvable message={messageParcelleIntrouvable(error)} idu={idu} />
        ) : error instanceof ApiError && error.status === 404 ? (
          /* G1 (M12) : une parcelle absente du run (copro non classée, hors périmètre, ou clic
             sur une trame sans idu) N'EST PAS une panne. Message NEUTRE, sans tonalité d'erreur —
             on invite simplement à re-sélectionner une parcelle. Aucun « serveur injoignable ». */
          <div data-fiche-hors-run>
            <EmptyState
              title="Cette parcelle n'est pas dans le périmètre analysé."
              hint="Sélectionnez une parcelle sur la carte pour afficher sa fiche."
              action={
                <button onClick={fermerFiche} className="min-h-7 rounded border border-line-2 px-2 py-1 text-txt transition-colors duration-quick hover:border-mint/60 hover:text-txt-hi">Fermer</button>
              } />
          </div>
        ) : (
          <div data-fiche-erreur>
            {/* Item 3 (UX V1) : wording client — plus jamais « relancer labuse api » face à un
                utilisateur. Le détail technique reste lisible, en ligne discrète (hint). */}
            <ErrorState
              message={messageChargement(error, "Connexion au serveur impossible — vérifiez votre réseau ou réessayez.")}
              retry={() => refetch()}
              hint={!(error instanceof ApiError && error.status === 503) && error instanceof Error && error.message
                ? <span className="break-all font-mono text-[10px] text-txt-dim">détail : {error.message}</span>
                : undefined} />
          </div>
        ))}
        {f && tab === 'synthese' && (() => {
          // micro-preuves (spec) dérivées des données déjà chargées
          const shorten = (s: string) => fmtLibelleBrut(s).replace(/\s*[—(].*$/, '').trim()
          const proprioPastilles = proprioLines.filter((l) => (l.weight ?? 0) > 0).slice(0, 3).map((l) => shorten(l.detail).slice(0, 26))
          // ALGO-1 item 2 : l'accent proprio ne dépend plus du Score V (retiré de l'affichage)
          const proprioAccent = !!proprioSignal
          // FICHE-RANGEMENT-2 Lot 1 — les 6 tuiles d'en-tête sont DISSOUTES : chaque valeur (et son
          // « i » de source) est reportée VERBATIM dans le RefDrawer de sa section (RECETTE-5..8).
          const nf = (n: number) => n.toLocaleString('fr-FR')
          // Surface → bandeau de tête (le bloc `data-fiche-tuiles`) UNIQUEMENT ; retirée d'Identité
          // (KELFONCIER-FIX-2 Lot G, maquette v3 : la contenance ne se répète pas dans la section).
          // Zone → §4 Urbanisme (zone PLU au point de la parcelle) + son sous-titre lisible.
          // FRONT-CHIFFRES-2 (F01a) — sous-titre lu de la famille de zone SERVIE (cascade).
          // CHIRURGICAL-FIX-1 (LOT A / LOT H pt 10) — famille U/AU : on n'affiche « constructible » /
          // « à urbaniser » QUE si le verdict ne ferme pas la parcelle (sinon « habitat interdit » et
          // « constructible » cohabiteraient). A/N gardent « agricole »/« naturelle » (déjà justes).
          const zoneSous = !zoneFamille ? undefined
            : (verdictNonConstructible && (zoneFamille === 'U' || zoneFamille === 'AU')) ? undefined
            : zoneFamille === 'AU' ? 'à urbaniser' : zoneFamille === 'U' ? 'constructible'
            : zoneFamille === 'A' ? 'agricole' : zoneFamille === 'N' ? 'naturelle' : undefined
          void zoneSous   // FICHES-V9 (LOT D) — la zone/constructibilité vit dans la carte verte d'Urbanisme.
          // Pente → §2 Terrain (RGE ALTI). FRONT-CHIFFRES-2 (F01b) — bande SERVIE (terrain.pente_bande),
          // plus de seuils 5/15/30° au front.
          const penteDeg = f.terrain?.pente_moy_deg
          const penteSous = f.terrain?.pente_bande ?? undefined
          // FICHE-ORFEVRERIE-1 (Lot A, pt 5) — la pente de la PARCELLE exprimée aussi en % (tan), la
          // même unité que le profil altimétrique ci-dessous, pour que les deux chiffres se comparent
          // (sans quoi « plus forte pente de l'axe 13,3 % » semblait, à tort, sous la pente parcelle).
          const tuilePente = { v: penteDeg != null ? `${nf(penteDeg)}°` : '—', s: penteSous, vide: penteDeg == null,
            i: 'Pente moyenne du terrain, calculée sur le modèle de relief RGE ALTI (IGN). À La Réunion elle commande le coût de terrassement autant que la constructibilité. « — » : relief non disponible sur la parcelle.' }
          // Exposition → §2 Terrain (orientation du versant + pente, MNT RGE ALTI, sans ligne de vue).
          const expoData = expo.data
          const expoOrient = expoData?.orientation
          // FICHE-FIX-2 P6 — l'Exposition ne montre plus la pente du versant (fenêtre 200 m ≠ emprise) :
          // la pente vit UNE fois dans la tuile « Pente » (emprise). L'azimut du versant reste servi
          // ci-dessous (aspect_deg) car l'orientation, elle, a besoin du contexte du versant.
          const tuileExpo = {
            v: expo.isLoading ? '…' : (expoOrient && expoOrient !== 'plat' ? expoOrient : expoOrient === 'plat' ? 'Plat' : '—'),
            s: expoOrient === 'plat' ? 'terrain quasi plat'
              : expo.isLoading ? 'calcul en cours'
              : !expoOrient ? 'relief non disponible' : 'versant · RGE ALTI',
            vide: !expoOrient,
            i: 'Orientation du versant de la parcelle (Nord, Sud-Est…), calculée sur le modèle d’altitude RGE ALTI (IGN) dans une fenêtre de 200 m autour du centroïde. La pente affichée est celle de l’emprise (tuile « Pente ») ; l’exposition n’en affiche pas une seconde. « — » : relief non disponible sur la parcelle.' }
          // Taxe foncière → §7 Fiscalité (TFPB part communale, REI DGFiP) — désormais en Tuile (Lot I).
          const tfpb = f.fiscalite?.tfpb_commune_pct
          // RETOURS-11F4 (F8) : viabValue/viabColor/viabConfirmee/viabContext vivent dans `ReseauxSection`.
          return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 0 }}>
            {/* rien ne flotte : équipements, alerte accès, Q/A, statut, signaux → DANS les tiroirs (R1). */}

            {/* M55-L point 11 — BOUTONS IA EN TÊTE de fiche (mauve = couleur IA LABUSE, cf. « + Projet »
                / « Pourquoi ce score »), mis en valeur, visibles sans défilement dès l'ouverture.
                « Une question ? » (AskBar) + « Synthèse ». Même palette violette qu'avant (aucun
                nouveau composant), remontée + encadrée. */}
            {/* DA §4 — DEUX boutons .b-iris côte à côte, un libellé chacun. Les résultats
                (réponse AskBar, synthèse) se déploient en dessous. */}
            {/* M56-B3 fix 5 — DEUX .b-iris LÉGERS (moins que le bouton d'analyse) : hauteur réduite
                (padding 8px 11px), contenu aligné à GAUCHE, icône mauve 13px + libellé 12.5px. */}
            {/* M56-B6 · DA-FICHE-v6 — deux .ia-btn (34px) côte à côte ; icônes SVG conservées. */}
            {/* M61 P1 — le panneau actif (question ou synthèse) REMPLACE la rangée des deux boutons,
                pleine largeur ; « Replier » y ramène les boutons. Repli/réouverture de la synthèse
                ne relance aucun appel (mutation portée par la fiche, cf. syntheseM). */}
            {/* RETOURS-13 P1 — la rangée IA d'en-tête (« Poser une question » + ex-« Synthèse IA »)
                a REMONTÉ à côté du bouton d'analyse (bloc Analyse, plus haut) : les deux boutons
                de tête vivent désormais sur UNE rangée. Plus rien à rendre ici. */}

            {/* M55-O phase 2.1c : Mode B unifié et rattaché à la Constructibilité (rendu unique plus
                bas). L'ancien rendu « remonté » pour la déclassée à signal fort est retiré. */}

            {/* FICHE-RANGEMENT-1 Lot 1 (doublon #5) — les badges SIGNAUX (EBC / ER) faisaient doublon avec
                le tiroir « Dispositifs et périmètres », qui porte EBC et ER AVEC leur contexte (n° d'ER,
                part d'emprise, aux côtés des SUP / DPU / PEB). On retire le teaser du haut ; la présence
                reste signalée en un coup d'œil par la pastille « N périmètres » de la ligne fermée du tiroir. */}

            {/* M55-O phase 3.4 — GROUPE SILENCIEUX « LE TERRAIN » : Urbanisme · Constructibilité
                (+ Mode B) · Risques et protections. */}
            {/* M137-E — le Copilote embarqué « Demander au Copilote sur cette parcelle… » est RETIRÉ :
                la loupe (recherche intra-fiche) + « Poser une question » (AskBar) couvrent déjà le besoin. */}

            {/* ═══ FICHE-RANGEMENT-2 Lot 1 — LES 10 SECTIONS PAR NATURE (basculement) ═══
                Groupes silencieux : Le bien (Identité·Terrain·Bâti) · Le droit du sol (Urbanisme·
                Risques·Réseaux·Fiscalité) · Le marché (Marché·Quartier) · Le projet (Potentiel, qui
                absorbe la Simulation — FICHE-ORFEVRERIE-1 Lot B pt 16). Accordéon exclusif inchangé
                (RefDrawer / FicheAccordionCtx). Chaque section COMPOSE des blocs feuilles. */}
            {/* ECRANS-NOV-1 §1 — les groupes silencieux (« Le bien / Le droit du sol / Le marché /
                Le projet ») sont RETIRÉS : la fiche est à plat, MIROIR du Dossier (11 sections,
                sections.yaml). Chaque section porte son `order` (flex) lu du YAML. */}

            {/* ① IDENTITÉ — ce qui identifie le bien : surface (ex-tuile), propriétaire (relocalisé
                §1), dernière vente DVF (ex-Marché), filiation cadastrale, historique des permis DE la
                parcelle (ex-Autour). CARTE ACCENTUÉE VIOLETTE = le signal propriétaire chaud. */}
            {/* FICHE-RANGEMENT-3 Lot 4 — la commune n'est plus rappelée en sous-titre (déjà dans
                l'en-tête « PARCELLE · <COMMUNE> ») : le sous-titre ne porte que le signal propriétaire. */}
            <RefDrawer id="identite" order={ordreSection('identite')} icon={IC.proprio} name="Identité" accent={proprioAccent}
              context={proprioSignal ? (f.proprietaire_moral ? proprioType : (copro0 ? 'copropriété' : 'non identifié')) : undefined}
              value={proprioSignal ? shorten(proprioSignal.detail).slice(0, 20) : (f.proprietaire_moral ? proprioType : (copro0 ? 'Copropriété' : 'Non identifié'))  /* CHASSE-FIX-1 (C24) : absence de PM ≠ personne physique — le tiroir le dit déjà. OUTILS-LOT-4 (pt 9) : nom du propriétaire NON tronqué (ex. « RESIDENCE LES BAMBOUS ») — `.t-val` l'enroule (max-width 150px, break-word). MINI-CORRECTIONS-2 (pt 6) : copropriété connue → « Copropriété » plutôt que « Non identifié ». */}
              micro={proprioPastilles.length ? <MicroPastilles items={proprioPastilles} /> : undefined}>
              <div className="flex flex-col gap-3">
                {/* KELFONCIER-FIX-2 (Lot G) — maquette v3 : Verdict + Tuiles×4 (SIREN · Créée·état ·
                    Activité · BODACC). Surface retirée d'ici (elle vit dans le bandeau de tête, doublon
                    assumé §sommaire). Aucune donnée recalculée : SIREN, activité, état, procédure sont
                    servis (SIRENE / DGFiP) et réagencés tels quels. */}
                {/* ⑤ PROPRIÉTÉ (relocalisée §1) — société (M43) + signaux vendeur. */}
                <div className="flex flex-col gap-2">
                {f.proprietaire_moral?.est_proprietaire === false ? (
                  /* CORRECTION-1 — le fichier DGFiP ne porte qu'un titulaire NON propriétaire (gérant,
                     syndic, emphytéote, preneur…) : on ne le présente JAMAIS comme propriétaire. */
                  <div data-titulaire-non-proprietaire>
                    <Verdict ton="ambre" reponse={f.proprietaire_moral.role_titulaire ?? 'Propriétaire non identifié'}
                      contexte={f.proprietaire_moral.mention ?? "n'est pas le propriétaire — propriétaire non identifié"} />
                    {/* FICHES-V9 (Lot B) — phrase orange sur le classement RETIRÉE de l'Identité (maquette). */}
                  </div>
                ) : f.proprietaire_moral ? (() => {
                  const pm = f.proprietaire_moral
                  const id = pm.identite
                  const anc = f.anciennete_detention
                  const proc = pm.etat_societe
                  // FICHES-V9 (LOT D) — carte propriétaire de la planche Identite-connu : type + état,
                  // nom en GRAND, activité (+ code NAF), puis une grille Détention / Création / Procédure.
                  // FICHES-V9 (LOT D) — le TYPE s'adapte : succession / indivision (lues de la dénomination),
                  // collectivité (public), personne morale (SIREN pseudo « U… » ou sans carte SIRENE), sinon société.
                  const denom = pm.denomination ?? ''
                  const sirenReel = pm.siren && !/^U/i.test(pm.siren) ? pm.siren : null
                  const kind = pm.proprietaire_public ? 'collectivité'
                    : /\bsuccession\b/i.test(denom) ? 'succession'
                    : /\bindivision\b/i.test(denom) ? 'indivision'
                    : (!sirenReel || !id) ? 'personne morale'
                    : 'société'
                  const typeLabel = `Propriétaire · ${kind}`
                  const groupeReel = pm.groupe_label && !/personne morale\s*[—-]\s*fichier dgfip/i.test(pm.groupe_label)
                    ? pm.groupe_label : null
                  const Col = ({ l, v, s, ton }: { l: string; v: ReactNode; s?: ReactNode; ton?: string }) => (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0 }}>
                      <div style={{ fontSize: 10, fontWeight: 600, letterSpacing: '.06em', textTransform: 'uppercase', color: 'var(--txt-dim)' }}>{l}</div>
                      <div style={{ fontSize: 15, fontWeight: 600, color: ton ?? 'var(--txt-hi)' }}>{v}</div>
                      {s != null && <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>{s}</div>}
                    </div>
                  )
                  return (
                    <div>
                      {/* carte à bord vert (B1) — pas un bandeau de résumé : l'identité de la société. */}
                      <div data-proprietaire-societe style={{ background: 'var(--mint-bg)', border: '1px solid var(--mint-line, #2A5A3D)', borderRadius: 6, padding: 14, display: 'flex', flexDirection: 'column', gap: 12 }}>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                          <div style={{ fontSize: 10.5, fontWeight: 600, letterSpacing: '.06em', textTransform: 'uppercase', color: 'var(--txt-dim)' }}>{typeLabel}</div>
                          {id?.actif != null && (
                            <span style={{ fontSize: 11.5, fontWeight: 600, color: id.actif ? 'var(--mint)' : 'var(--st-ecartee)', border: `1px solid ${id.actif ? 'var(--mint)' : 'var(--st-ecartee)'}`, borderRadius: 9999, padding: '1px 9px' }}>{id.actif ? 'Active' : 'Cessée'}</span>
                          )}
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                          <div style={{ fontSize: 22, fontWeight: 700, lineHeight: 1.15, color: 'var(--txt-hi)' }}>{pm.denomination ?? 'Propriétaire (personne morale)'}</div>
                          {id?.activite && (
                            <div style={{ fontSize: 12.5, color: 'var(--txt)' }}>{id.activite}{id.ape ? <span className="font-mono" style={{ color: 'var(--txt-dim)' }}> · {id.ape}</span> : null}</div>
                          )}
                          {pm.proprietaire_public && (
                            <div style={{ fontSize: 11, color: 'var(--txt-dim)' }}>Propriétaire public — démarche dédiée (reste au classement ; filtrable).</div>
                          )}
                        </div>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 12, borderTop: '1px solid var(--mint-line, #2A5A3D)', paddingTop: 12 }}>
                          <Col l="Détention"
                            v={anc?.disponible && anc.depuis_ans ? <>≥ {anc.depuis_ans} an{anc.depuis_ans > 1 ? 's' : ''}</> : '—'}
                            s={anc?.disponible && anc.depuis_annee ? `depuis ${anc.depuis_annee}` : undefined}
                            ton={anc?.disponible && anc.depuis_ans ? undefined : 'var(--txt-dim)'} />
                          <Col l="Création"
                            v={id?.date_creation ? id.date_creation.slice(0, 4) : '—'}
                            s={id?.date_creation ? 'de la société' : undefined}
                            ton={id?.date_creation ? undefined : 'var(--txt-dim)'} />
                          <Col l="Procédure"
                            v={proc ? proc.libelle : 'Aucune'}
                            s="collective"
                            ton={proc ? 'var(--amber)' : 'var(--mint)'} />
                        </div>
                      </div>
                      {/* FICHES-V9 (LOT D, planche Identite-connu) — SIREN / Établissement / Dirigeant :
                          LIBELLÉ au-dessus, VALEUR en casse normale en dessous (sur deux lignes). */}
                      {(sirenReel || id?.siege || pm.dirigeant || groupeReel) && (
                        /* FICHES-V9 (LOT D, planche) — SIREN / Établissement / Dirigeant dans un bloc ENCADRÉ. */
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, border: '1px solid var(--line)', borderRadius: 6, background: 'var(--bg-3)', padding: 12 }}>
                          {/* SIREN affiché seulement s'il est RÉEL (pas un pseudo « U… » d'une succession). */}
                          {sirenReel && (
                            <div>
                              <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>SIREN</div>
                              <a data-annuaire-entreprises href={id?.annuaire_url ?? `https://annuaire-entreprises.data.gouv.fr/entreprise/${sirenReel}`}
                                target="_blank" rel="noreferrer noopener" className="font-mono" style={{ fontSize: 13, color: 'var(--blue, #7DB8FF)', textDecoration: 'underline' }}>{sirenReel}</a>
                            </div>
                          )}
                          {/* CHASSE-FIX-3 — « Établissement » (le 974 le plus ancien actif), pas le siège. */}
                          {id?.siege && (
                            <div>
                              <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>Établissement</div>
                              <div style={{ fontSize: 13, color: 'var(--txt-hi)' }}>{casseNormale(id.siege)}{id.siege_commune ? <><br />{casseNormale(id.siege_commune)}</> : null}</div>
                            </div>
                          )}
                          {/* Dirigeant aîné au RNE (INPI). CHASSE-INVARIANTS-FIX-1 — âge hors [18;110] → « âge inconnu ». */}
                          {pm.dirigeant && (
                            <div>
                              <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>Dirigeant</div>
                              <div style={{ fontSize: 13, color: 'var(--txt-hi)' }}>{casseNormale(pm.dirigeant.nom)}<br /><span style={{ color: 'var(--txt-dim)' }}>{pm.dirigeant.fonction ? `${pm.dirigeant.fonction} · ` : ''}{pm.dirigeant.age != null ? `${pm.dirigeant.age} ans` : 'âge inconnu'}</span></div>
                            </div>
                          )}
                          {groupeReel && (
                            <div>
                              <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>Groupe</div>
                              <div style={{ fontSize: 13, color: 'var(--txt-hi)' }}>{groupeReel}</div>
                            </div>
                          )}
                        </div>
                      )}
                      {/* SCAN-FIX-1 — ligne discrète « + N autres titulaires » (détail derrière le « i »). */}
                      <AutresTitulaires idu={idu} />
                      {proc && (
                        <FactNote>{proc.libelle} (Sourcé {proc.etats.map((e) => e.source).filter((s, i, a) => a.indexOf(s) === i).join(' / ')}) — {proc.note}</FactNote>
                      )}
                    </div>
                  )
                })() : (
                  /* FICHE-FIX-5 (Lot C) — personne physique : Verdict clair, le paragraphe SPF/CERFA
                     derrière le « i » (plus de paragraphe gris dans le flux). Le bouton « Courrier SPF »
                     reste en pied (OutilsSection, plus bas). */
                  <>
                    {/* FICHES-V9 (Lot B, règle 1) — « Non identifié » n'est PAS un bandeau vert de résumé
                        (le vert = positif, trompeur ici) : bloc NEUTRE « Propriétaire / Non identifié »
                        comme la planche Main (le statut est déjà dans la pastille du titre de section). */}
                    <div style={{ border: '1px solid var(--line)', borderRadius: 6, background: 'var(--bg-3)', padding: '14px' }}>
                      <div style={{ fontSize: 10.5, letterSpacing: '.06em', textTransform: 'uppercase', color: 'var(--txt-dim)' }}>Propriétaire</div>
                      <div style={{ fontSize: 20, fontWeight: 700, color: 'var(--txt-hi)', marginTop: 2 }}>Non identifié</div>
                      <div style={{ fontSize: 12.5, color: 'var(--txt)', marginTop: 6, lineHeight: 1.45 }}>Cette parcelle n’est pas inscrite au fichier des personnes morales (sociétés, collectivités, associations). Le nom d’un particulier n’est pas public.</div>
                    </div>
                  </>
                )}
                {/* FICHE-FIX-4 (Lot C) — la liste brute des lignes « proprio » (BODACC, « personne
                    morale »…) FAISAIT DOUBLON avec les Tuiles/Verdict ci-dessus (maquette : aucune
                    liste grise ici). Les signaux vendeur restent portés par les pastilles de l'en-tête
                    du tiroir (proprioPastilles) ; `proprioLines` reste calculé pour elles. */}
                {/* L1 (KF-2) — historique du propriétaire moral par millésime + diff constaté (hors
                    scoring). R6 : `pm` dit au composant si la parcelle a un propriétaire moral —
                    absence de timeline = ligne honnête (PM) ou silence justifié (PP). */}
                <ProprietaireHistorique h={f.proprietaire_historique} pm={!!f.proprietaire_moral} />
                {/* FICHE-FIX-4 (Lot C) — ancienneté de détention en une Ligne « Détention ≥ N ans
                    (depuis AAAA) », source derrière le « i ». RETOUCHES-1 C.14 : PM = millésimes DGFiP
                    (1ʳᵉ apparition du SIREN) ; PP = dernière mutation DVF (jamais nommée).
                    FICHES-V9 (Lot B) — pour une SOCIÉTÉ, la détention vit désormais dans la tuile
                    « Détention » de la carte propriétaire (§5 pt1) : on ne la répète pas ici. */}
                {f.anciennete_detention?.disponible && !f.proprietaire_moral && (
                  <div data-anciennete><Lignes>
                    {/* FICHE-V8 point C — le millésime de la source (date de mise à jour de la donnée)
                        est retiré de l'infobulle ; l'année « depuis AAAA » reste dans la valeur. */}
                    <Ligne label={<>Détention<InfoI tip={f.anciennete_detention.source} aria="Source de l'ancienneté de détention" /></>}
                      valeur={<>≥ {f.anciennete_detention.depuis_ans} an{(f.anciennete_detention.depuis_ans ?? 0) > 1 ? 's' : ''}{f.anciennete_detention.depuis_annee ? ` (depuis ${f.anciennete_detention.depuis_annee})` : ''}</>} />
                  </Lignes></div>
                )}
                {/* M125-2 — copropriété(s) RNIC rattachées (donnée réelle, cible bailleur/copro) */}
                {f.coproprietes && f.coproprietes.length > 0 && <CoproprietesBlock copros={f.coproprietes} />}
                {/* FICHES-V9 (LOT D, planche Identité) — filiation cadastrale AVANT « Aller plus loin ». */}
                <FiliationBlock f={f} />
                {/* FICHES-V9 (Lot B) — Aller plus loin : propriétaire connu → Scan patrimoine + Courrier
                    (sous-titre adapté au type) ; non identifié → Demander le nom + Courrier au service de la
                    publicité foncière. */}
                {f.proprietaire_moral?.siren ? (
                  <AllerPlusLoin outils={[
                    { titre: 'Scan patrimoine du propriétaire',
                      /* le sous-titre s'adapte au type de propriétaire (société / collectivité). */
                      sous: (() => {
                        const d = f.proprietaire_moral!.denomination ?? ''
                        const sr = f.proprietaire_moral!.siren && !/^U/i.test(f.proprietaire_moral!.siren) ? f.proprietaire_moral!.siren : null
                        const k = f.proprietaire_moral!.proprietaire_public ? 'la collectivité'
                          : /\bsuccession\b/i.test(d) ? 'la succession'
                          : /\bindivision\b/i.test(d) ? 'l’indivision'
                          : (!sr || !f.proprietaire_moral!.identite) ? 'la personne morale'
                          : 'la société'
                        return `Toutes les parcelles détenues par ${k}`
                      })(),
                      data: 'patrimoine',
                      onClick: () => { setM02Prefill(f.proprietaire_moral!.siren!); setModule('patrimoine') } },
                    { titre: 'Courrier', sous: 'Écrire au propriétaire', data: 'courrier-proprio',
                      onClick: () => { setCourrierPrefill(idu); setModule('courriers') } },
                  ]} />
                ) : !f.proprietaire_moral ? (
                  <AllerPlusLoin outils={[
                    { titre: 'Demander le nom du propriétaire', sous: 'Courrier au service de la publicité foncière', data: 'spf-letter',
                      onClick: () => { setCourrierPrefill(idu); setModule('courriers') } },
                  ]} />
                ) : null}
                {/* FICHES-V9 (LOT D) — la planche Identité se termine par « Aller plus loin ». La dernière
                    vente DVF vit en §Marché ; les permis de la parcelle en §Marché aussi (plus de doublon). */}
                </div>
                {/* FICHE-SANS-OBJET-1 — repli « N sans objet » de §1 : vérifications proprio sans objet
                    (personne physique) repliées plutôt que jetées en silence. */}
                {proprioSansObjet.length > 0 && (
                  <details data-identite-sans-objet>
                    <summary className="cursor-pointer text-[12px] font-semibold text-txt-mut" style={{ listStyle: 'none' }}>
                      <span className="text-mint">✓</span> {proprioSansObjet.length} vérification{proprioSansObjet.length > 1 ? 's' : ''} sans objet
                    </summary>
                    <div className="mt-1.5 flex flex-col gap-1">
                      {proprioSansObjet.map((l, i) => <Line key={i} line={l} hideWeight hideDate />)}
                    </div>
                  </details>
                )}
                {/* FICHES-V9 (LOT D) — une seule ligne de sources en bas de section (planche Identité). */}
                <FactNote>{f.proprietaire_moral
                  ? 'Sources : DGFiP — parcelles des personnes morales, filiation · répertoire des entreprises (Insee) · INPI (RNE) · BODACC.'
                  : 'Sources : DGFiP — parcelles des personnes morales, documents de filiation.'}</FactNote>
              </div>
            </RefDrawer>

            {/* ② TERRAIN ET BÂTI (FICHES-V9 Lot B) — FUSION des ex-sections Terrain et Bâti : surface
                (cadastre + sol libre + mesurée/écart), relief (pente + exposition, descendue de l'en-tête),
                couverture du sol, profil altimétrique, PUIS le bâtiment existant (BatiBlock). */}
            <RefDrawer id="terrain" order={ordreSection('terrain')} icon={IC.terrain} name="Terrain et bâti"
              context={[
                (f.le_bien?.nb_batiments ?? 0) > 0 ? `${nf(f.le_bien!.nb_batiments!)} bâtiment${f.le_bien!.nb_batiments! > 1 ? 's' : ''}` : (f.le_bien ? 'terrain nu' : null),
                penteSous ? `pente ${penteSous}` : null,
                expoOrient && expoOrient !== 'plat' ? String(expoOrient) : null,
              ].filter(Boolean).join(' · ') || undefined}
              /* FICHES-V9 — pas de valeur en plus : la pente (°) vit dans la case d'en-tête et dans le
                 contexte « pente modérée » ; sous-titre = « N bâtiment · pente modérée · Ouest » (court). */
              value={undefined}>
              <div className="flex flex-col gap-3">
                {/* FICHES-V9 (Lot B) — SURFACE : contenance cadastrale (grand) + sol libre hors bâti ;
                    sous, la surface mesurée sur le plan avec l'écart (ambre si > 5 %) ; disclaimer bornage.
                    La surface ne vit QU'ICI dans le corps (retirée d'Urbanisme et de Potentiel). */}
                {(() => {
                  const cad = f.contenance_m2
                  const dessin = surfaceDessin(f)
                  const src = surfaceSource(f)
                  const libre = f.le_bien?.surface_libre_m2
                  const grand = src === 'cadastre' && cad != null ? cad : dessin
                  const ecartPct = (cad != null && dessin != null && cad > 0) ? Math.round(Math.abs(dessin - cad) / cad * 100) : null
                  if (grand == null) return null
                  return (
                    <Case titre="Surface">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <div className="font-mono text-[20px] font-medium text-txt-hi">{fmtM2(grand)}</div>
                          <div className="text-[12px] text-txt-dim">{src === 'cadastre' ? 'au cadastre (contenance)' : 'mesurée sur le plan'}</div>
                        </div>
                        {libre != null && (
                          <div className="text-right">
                            <div className="font-mono text-[20px] font-medium text-mint">{fmtM2(libre)}</div>
                            <div className="text-[12px] text-txt-dim">de sol libre, hors bâti</div>
                          </div>
                        )}
                      </div>
                      {src === 'cadastre' && dessin != null && ecartPct != null && (
                        <FactRow label="Mesurée sur le plan"
                          value={<>{fmtM2(dessin)}{ecartPct > 0 ? <small className={ecartPct > 5 ? 'text-amber' : 'text-txt-dim'}> · écart de {ecartPct} %</small> : null}</>}
                          tone={ecartPct > 5 ? 'warn' : undefined} />
                      )}
                      <FactNote>Les études partent de la surface du cadastre. Seul un bornage fait foi.</FactNote>
                    </Case>
                  )
                })()}
                {/* FICHES-V9 (LOT D) — BÂTIMENT PRINCIPAL (planche Terrain) : coupe du bâti (faîtage /
                    égout mesurés au LiDAR) + emprise bâtie au sol, puis la note de survol. Le BANDEAU
                    VERT de résumé et les trois tuiles (emprise/faîtage/égout) de l'ex-BatiBlock sont
                    SUPPRIMÉS : leurs valeurs vivent désormais dans la coupe. */}
                {(() => {
                  const b = f.le_bien
                  if (!b || !b.disponible) return null
                  const emprise = b.emprise_batie_m2
                  const bati = (b.nb_batiments != null && b.nb_batiments > 0) || (emprise ?? 0) > 0
                  const faitageSourced = b.hauteur_nature === 'sourcé' && b.hauteur_faitage_m != null
                  const egout = b.hauteur_egout_m
                  if (!bati) return null
                  return (
                    <Case titre="Bâtiment principal">
                      {faitageSourced ? (
                        <div className="flex items-center gap-3.5">
                          {/* coupe du bâti (planche) : silhouette + lignes faîtage / égout en pointillé */}
                          <svg role="img" aria-label={`Coupe du bâtiment : faîtage à ${fmtDec(b.hauteur_faitage_m)} m${egout != null ? `, égout à ${fmtDec(egout)} m` : ''}`}
                            width="178" height="112" viewBox="0 0 178 112" style={{ flex: 'none' }}>
                            <line x1="4" y1="100" x2="174" y2="100" stroke="var(--line-2)" strokeWidth="1.5" />
                            <polygon points="20,100 20,62 65,30 110,62 110,100" fill="var(--mint-bg)" stroke="var(--mint)" strokeWidth="1.5" strokeLinejoin="round" />
                            {egout != null && <>
                              <line x1="110" y1="62" x2="170" y2="62" stroke="var(--txt-dim)" strokeWidth="1" strokeDasharray="3 3" />
                              <text x="170" y="56" fontSize="10" fill="var(--txt-mut)" textAnchor="end">égout</text>
                            </>}
                            <line x1="65" y1="30" x2="170" y2="30" stroke="var(--txt-dim)" strokeWidth="1" strokeDasharray="3 3" />
                            <text x="170" y="24" fontSize="10" fill="var(--txt-mut)" textAnchor="end">faîtage</text>
                          </svg>
                          <div className="flex min-w-0 flex-col gap-2">
                            <div>
                              <div className="text-[18px] font-bold leading-tight text-txt-hi">{fmtDec(b.hauteur_faitage_m)} m</div>
                              <div className="text-[12px] text-txt-dim">au faîtage</div>
                            </div>
                            {egout != null && (
                              <div>
                                <div className="text-[18px] font-bold leading-tight text-txt-hi">{fmtDec(egout)} m</div>
                                <div className="text-[12px] text-txt-dim">à l’égout, bord de toit</div>
                              </div>
                            )}
                          </div>
                        </div>
                      ) : b.hauteur_bati_m != null ? (
                        <FactRow label="Hauteur du bâti" value={<>{fmtDec(b.hauteur_bati_m)} <small>m</small></>} src="BD TOPO" />
                      ) : null}
                      {(emprise ?? 0) > 0 && (
                        <FactRow label="Emprise bâtie au sol" value={<span className="text-[18px] font-bold text-txt-hi">{fmtInt(emprise!)} m²</span>} />
                      )}
                      {faitageSourced && b.hauteur_survol && (
                        <FactNote>Hauteurs mesurées au LiDAR, survol de {b.hauteur_survol}.</FactNote>
                      )}
                    </Case>
                  )
                })()}
                {/* FICHES-V9 (LOT D) — RECENSEMENT (planche Terrain) : une seule phrase « N bâtiment selon
                    l'IGN et le référentiel national des bâtiments · N adresse ». */}
                {(() => {
                  const b = f.le_bien
                  if (!b || !b.disponible) return null
                  const nb = b.nb_batiments
                  const nbRnb = b.rnb?.length ?? 0
                  const nbBan = b.adresses_bati?.adresses ?? 0
                  const bati = (nb != null && nb > 0) || (b.emprise_batie_m2 ?? 0) > 0
                  if (!bati) return null
                  return (
                    <Case titre="Recensement">
                      <p className="text-[13px] text-txt">
                        <b>{nb != null ? `${fmtInt(nb)} bâtiment${nb > 1 ? 's' : ''}` : 'Bâti présent'}</b> selon l’IGN et le référentiel national des bâtiments
                        {nbRnb > 0 && nb != null && nb !== nbRnb ? <> <span className="text-amber">· {fmtInt(nbRnb)} au référentiel national</span></> : null}
                        {nbBan > 0 ? <> · <b>{fmtInt(nbBan)} adresse{nbBan > 1 ? 's' : ''}</b></> : null}
                      </p>
                    </Case>
                  )
                })()}
                {/* FICHES-V9 (LOT D) — « Détail du bâti » (planche Terrain) : le reste du bâti existant
                    (hauteur BD TOPO, toit, DPE, RNB, établissements, discordances) sous un dépliant,
                    plus les équipements détectés (piscine, PV). Le BatiBlock n'affiche plus son bandeau
                    ni ses tuiles en tête — on le remet ICI, dans le dépliant. */}
                {f.le_bien?.disponible && (
                  <Repli label="Détail du bâti">
                    <EquipementsBadges idu={idu} />
                    <BatiBlock f={f} variant="detail" />
                  </Repli>
                )}
                {/* RELIEF (planche Terrain) : pente + exposition (boussole) + profil altimétrique DANS
                    le même bloc. Valeurs servies (RGE ALTI), aucun recalcul. */}
                {(() => {
                  return (
                    <Case titre="Relief">
                      {/* FICHES-V9 (LOT D, planche Terrain) — Pente à gauche, Exposition + BOUSSOLE à droite. */}
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                        <div style={{ border: '1px solid var(--line)', borderRadius: 6, background: 'var(--bg-3)', padding: '8px 10px' }}>
                          <div style={{ fontSize: 14, fontWeight: 600, color: tuilePente.vide ? 'var(--txt-dim)' : 'var(--txt-hi)' }}>{tuilePente.v}{tuilePente.s ? <small style={{ color: 'var(--txt-dim)', fontWeight: 400 }}> {tuilePente.s}</small> : null}</div>
                          <div style={{ fontSize: 10.5, color: 'var(--txt-dim)', marginTop: 1 }}>Pente</div>
                        </div>
                        <div style={{ border: '1px solid var(--line)', borderRadius: 6, background: 'var(--bg-3)', padding: '8px 10px', display: 'flex', alignItems: 'center', gap: 10 }}>
                          {expoData?.aspect_deg != null && <Boussole deg={expoData.aspect_deg} />}
                          <div style={{ minWidth: 0 }}>
                            <div style={{ fontSize: 14, fontWeight: 600, color: tuileExpo.vide ? 'var(--txt-dim)' : 'var(--txt-hi)' }}>{tuileExpo.v}</div>
                            <div style={{ fontSize: 10.5, color: 'var(--txt-dim)', marginTop: 1 }}>Exposition</div>
                            {expoData?.aspect_deg != null && <div style={{ fontSize: 10.5, color: 'var(--txt-dim)' }}>azimut {nf(expoData.aspect_deg)}° (0 = Nord)</div>}
                          </div>
                        </div>
                      </div>
                      <ProfilAltimetrique idu={idu} />
                    </Case>
                  )
                })()}
                {/* COUVERTURE DU SOL (planche Terrain) : la barre imperméabilisé / végétalisé / sol nu,
                    puis la ligne « Îlot autour de la parcelle · N % artificialisé » (OCS GE). */}
                {(() => {
                  const lb = f.le_bien
                  const cos = lb?.cosia_couverture
                  const artif = lb?.ocsge?.part_artif_pct
                  const parts = ([
                    cos?.part_impermeabilisee_pct != null ? { pct: cos.part_impermeabilisee_pct, color: '#6b7280', label: `Imperméabilisé ${cos.part_impermeabilisee_pct.toLocaleString('fr-FR')} %` } : null,
                    cos?.part_vegetalisee_boisee_pct != null ? { pct: cos.part_vegetalisee_boisee_pct, color: 'var(--mint)', label: `Végétalisé ${cos.part_vegetalisee_boisee_pct.toLocaleString('fr-FR')} %` } : null,
                    cos?.part_sol_nu_pct != null ? { pct: cos.part_sol_nu_pct, color: 'var(--line-2)', label: `Sol nu ${cos.part_sol_nu_pct.toLocaleString('fr-FR')} %` } : null,
                  ].filter(Boolean) as Part[])
                  if (parts.length === 0 && artif == null) return null
                  return (
                    <div data-le-bien-terrain>
                      <Case titre="Couverture du sol de la parcelle">
                        {parts.length > 0 && <BarreEmpilee parts={parts} />}
                        {artif != null && (
                          <FactRow label="Îlot autour de la parcelle" value={<>{artif.toLocaleString('fr-FR')} % artificialisé</>} />
                        )}
                      </Case>
                    </div>
                  )
                })()}
                {/* FICHES-V9 (Lot B) — Aller plus loin : Remonter le temps (photos aériennes anciennes). */}
                <AllerPlusLoin outils={[{ titre: 'Remonter le temps', sous: 'Photos aériennes anciennes', data: 'temps-terrain',
                  onClick: () => { setParcelPrefill(idu); if (f.coords) setFlyToF({ center: f.coords, zoom: 18 }); setModule('temps') } }]} />
                <FactNote>IGN — BD TOPO V3 et LiDAR HD (bâti) · RGE ALTI (pente, exposition, profil) · CoSIA (couverture de la parcelle, détection par IA) · OCS GE (îlot, décret 2023-1096).</FactNote>
              </div>
            </RefDrawer>


            {/* ④ URBANISME — droit du sol : zone (ex-tuile) + PLU/procédure/traducteur/règlement/
                situation (ex-tiroir Règles) + RTAA DOM (§4) + dispositifs ER/EBC/DPU/PEB/SUP (§4) +
                mixité sociale (non renseignée à ce jour). */}
            {/* FICHE-RANGEMENT-1 Lot 1 (doublon #2) — le CODE DE ZONE vit UNE fois : ici en tuile
                dissoute (glance) + en détail dans ReglementPluBlock (« Règlement — zone X »). */}
            {/* FICHE-RANGEMENT-3 Lot 2 — « N % SDP consommée » n'apparaît plus DANS le sous-titre :
                la micro-jauge (première ligne du tiroir ouvert) le porte déjà. Le sous-titre ne garde
                que l'article/zone non publiée (rien quand la zone est connue → la jauge suffit). */}
            {/* FICHE-FIX-5 (Lot E) — la jauge « N % SDP consommée » ne FLOTTE plus en tête (micro
                retiré) : elle descend en Ligne dans le corps (voir plus bas). */}
            <RefDrawer id="urbanisme" order={ordreSection('urbanisme')} icon={IC.regles} name="Urbanisme"
              value={reglesGabarit}
              context={reglesZone || (reglesArticle ? `art. ${reglesArticle}` : 'zone non publiée au GPU')}>
              <div className="flex flex-col gap-3">
                {/* FICHE-FIX-4 (Lot F) — VERDICT COMPLET pour TOUTES les zones (calibrées ou non) :
                    zone + nature + « N destinations interdites · N sous condition » (comptes servis
                    reglement_plu.zones[].destinations). Aucun nombre recalculé. */}
                {/* FICHES-V9 (Lot B, règle 1) — plus de bandeau VERT de résumé en tête de section : la zone
                    (U3c · constructible) vit déjà dans la case « Le document » (carte verte Zone/PLU/SCoT),
                    au bandeau de tête et au sous-titre ; les comptes de destinations vivent dans la barre
                    « Destinations ». On ne garde ici que l'AMBRE d'une VRAIE contrainte (zone AU fermée),
                    comme l'aléa en Risques — jamais un résumé vert. */}
                {f.au_ouverture?.bloquant && (
                  <Verdict ton="ambre"
                    reponse={reglesZone
                      ? <>{reglesZone}{zoneSous ? `, ${zoneSous}` : ''} : {f.au_ouverture.statut}</>
                      : 'Zone non publiée au GPU'} />
                )}
                {!reglesZone && !f.au_ouverture && <Verdict ton="ambre" reponse={f.rnu?.libelle ?? "Zonage non publié"} contexte={f.rnu ? undefined : "Vérifier le document applicable auprès de la mairie."} />}
                {/* M41 — Radar procédures PLU : stade + conséquences parcellaires servables. */}
                {f.radar_procedure?.indisponible && <BlocIndisponible titre="Radar procédures PLU" />}
                {f.radar_procedure?.synthese?.etat && (
                  <div data-radar-procedure style={{ background: 'var(--amber-bg, #1D1708)', border: '1px solid var(--amber-line, #5A4417)', borderRadius: 6, padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {/* FICHES-V9 (LOT D, planche Urbanisme) — « PLU en révision » : titre + phrase (certificat
                        d'urbanisme fige 18 mois) + deux liens. Le détail du sursis/débat reste en repli. */}
                    <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '.08em', textTransform: 'uppercase', color: 'var(--amber)' }}>PLU en révision</div>
                    {(() => {
                      // FICHES-V9 (LOT D) — phrase au format de la planche : « Révision générale {stade} le
                      // {date}. Le PLU de {année} reste en vigueur. Un certificat d'urbanisme fige les règles
                      // pendant 18 mois. » (pas de double point ; stade/date/année lus du servi).
                      const et = f.radar_procedure!.synthese!.etat ?? ''
                      const stade = et.match(/«\s*([^»]+?)\s*»/)?.[1]
                      const dateP = et.match(/(\d{2}\/\d{2}\/\d{4})/)?.[1]
                      const anPlu = (f.reglement_plu?.zones?.[0]?.approbation ?? f.plu_fraicheur?.libelle ?? '').match(/\b(?:19|20)\d{2}\b/)?.[0]
                      const phrase = stade && dateP
                        ? `Révision générale ${stade} le ${dateP}.${anPlu ? ` Le PLU de ${anPlu} reste en vigueur.` : ''} Un certificat d’urbanisme fige les règles pendant 18 mois.`
                        : `${et.replace(/\.\s*$/, '')}. Un certificat d’urbanisme fige les règles pendant 18 mois.`
                      return <div style={{ fontSize: 13, color: 'var(--txt)', lineHeight: 1.45 }}>{phrase}</div>
                    })()}
                    <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                      <a role="button" tabIndex={0} onClick={() => { setPluPrefillF({ insee: idu.slice(0, 5), zone: reglesZone ?? null, idu }); setPluVueF('procedure'); setModule('plu') }} style={{ color: 'var(--mint)', cursor: 'pointer', fontSize: 13 }}>Détails de la procédure</a>
                      <a role="button" tabIndex={0} onClick={() => { setPluPrefillF({ insee: idu.slice(0, 5), zone: reglesZone ?? null, idu }); setPluVueF('procedure'); setModule('plu') }} style={{ color: 'var(--mint)', cursor: 'pointer', fontSize: 13 }}>Suivre la révision</a>
                    </div>
                    <Repli label="Sursis à statuer et débat">
                      {f.radar_procedure.veille_au && (
                        <span className="block text-[10px] text-mint">Veille AU — {f.radar_procedure.veille_au}</span>
                      )}
                      {f.radar_procedure.sursis ? (
                        <span className="block text-[10px] text-st-ecartee">
                          Sursis à statuer — {f.radar_procedure.sursis.texte}
                          <span className="block text-txt-dim">{f.radar_procedure.sursis.base_legale}</span>
                        </span>
                      ) : f.radar_procedure.synthese?.debat_padd_tenu && f.radar_procedure.synthese?.sursis_autorise ? (
                        /* OUTIL-COMMUNES-FIX-14 LOT 5 — débat tenu ET autorisation expresse de surseoir
                           (conseil) : les deux faits ensemble, sans conclure à un sursis sur la parcelle
                           (aucune décision individuelle connue). Saint-Louis : délib. 29/10/2024, art. 2. */
                        <span className="block text-[10px] text-txt-dim">Débat PADD tenu le {fmtDateNum(f.radar_procedure.synthese.debat_padd_tenu)}. Le conseil a autorisé le maire à surseoir à statuer (délibération du {f.radar_procedure.synthese.sursis_autorise.date_fr ?? fmtDateNum(f.radar_procedure.synthese.sursis_autorise.date)}, {f.radar_procedure.synthese.sursis_autorise.article ?? 'art. 2'}) — aucune décision de sursis connue pour cette parcelle.</span>
                      ) : f.radar_procedure.synthese?.debat_padd_tenu ? (
                        /* OUTIL-COMMUNES-FIX-12 LOT 2 — fait daté « débat PADD tenu le … » SÉPARÉ du sursis :
                           on consigne la tenue du débat sans conclure qu'un sursis s'applique à la parcelle. */
                        <span className="block text-[10px] text-txt-dim">Débat PADD tenu le {fmtDateNum(f.radar_procedure.synthese.debat_padd_tenu)} — sursis à statuer non armé (décision discrétionnaire du maire, non constatée).</span>
                      ) : f.radar_procedure.synthese?.debat_recherche_le ? (
                        /* OUTIL-COMMUNES-FIX-14 LOT 6 — recherche infructueuse DATÉE (Étang-Salé/Saint-Denis/Saint-Paul).
                           FICHE-V8 point 8 — « servi » (mot interne) retiré ; la date de recherche reste (cf. maquette). */
                        <span className="block text-[10px] text-txt-dim">Pièce du débat PADD non retrouvée lors de la recherche du {fmtDateNum(f.radar_procedure.synthese.debat_recherche_le)} — pas de sursis à statuer connu.</span>
                      ) : (
                        <span className="block text-[10px] text-txt-dim">Sursis à statuer : non connu (débat PADD non constaté à ce jour).</span>
                      )}
                    </Repli>
                  </div>
                )}
                {/* FICHES-V9 (LOT D) — CARTE ZONE (planche Urbanisme) : zone en GRAND + pastille
                    constructible/non constructible, puis PLU (approuvé le…) et SCoT (approuvé le…),
                    puis le bouton « Ouvrir le règlement de la zone ». */}
                {(() => {
                  const zone0 = f.reglement_plu?.zones?.[0]
                  const zoneLib = reglesZone
                  const constructible = f.reglement_plu?.constructible_neuf
                  // date d'approbation du PLU : extraite du libellé servi (dd/mm/yyyy), sans champ interne.
                  const pluDate = (zone0?.approbation ?? f.plu_fraicheur?.libelle ?? '').match(/(\d{2}\/\d{2}\/\d{4})/)?.[1] ?? null
                  const docUrl = zone0?.url_document ?? zone0?.url
                  const scotNom = f.scot?.disponible ? (f.scot.nom ?? 'SCoT').replace(/\bSCOT\b/gi, 'SCoT').replace(/\b(DE|DU|DES|LA|LE|LES|D')\b/g, (m) => m.toLowerCase()) : null
                  return (
                    <div data-zone-card style={{ order: -1, background: 'var(--mint-bg)', border: '1px solid var(--mint-line, #2A5A3D)', borderRadius: 6, padding: 14, display: 'flex', flexDirection: 'column', gap: 12 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                        <div style={{ fontSize: 10.5, fontWeight: 600, letterSpacing: '.06em', textTransform: 'uppercase', color: 'var(--txt-dim)' }}>Zone du PLU</div>
                        {constructible != null && (
                          <span style={{ fontSize: 11.5, fontWeight: 600, color: constructible ? 'var(--mint)' : 'var(--amber)', border: `1px solid ${constructible ? 'var(--mint)' : 'var(--amber)'}`, borderRadius: 9999, padding: '1px 9px' }}>{constructible ? 'Constructible' : 'Non constructible'}</span>
                        )}
                      </div>
                      <div style={{ fontSize: 26, fontWeight: 700, lineHeight: 1.1, color: 'var(--txt-hi)' }}>{zoneLib ?? 'Non publié au GPU'}</div>
                      {(pluDate || scotNom) && (
                        <div style={{ borderTop: '1px solid var(--mint-line, #2A5A3D)', paddingTop: 2 }}>
                          {pluDate && (
                            <Ligne label="PLU" valeur={<>approuvé le <span className="font-mono">{pluDate}</span></>} />
                          )}
                          {scotNom && (
                            <div data-scot><Ligne label={scotNom}
                              valeur={f.scot!.date_approbation ? <>approuvé le <span className="font-mono">{fmtDateNum(f.scot!.date_approbation)}</span></> : (f.scot!.statut ?? '—')} /></div>
                          )}
                        </div>
                      )}
                      {docUrl && (
                        <a data-plu-link href={docUrl} target="_blank" rel="noreferrer"
                          style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, minHeight: 42, padding: '0 14px', border: '1px solid var(--mint)', borderRadius: 6, textDecoration: 'none', fontSize: 14, fontWeight: 600, color: 'var(--mint)' }}>
                          Ouvrir le règlement de la zone <span aria-hidden>→</span>
                        </a>
                      )}
                    </div>
                  )
                })()}
                {/* M75 — obligation APER (ombrières PV, grand parking > 1 500 m²) : contrainte
                    réglementaire portant sur le terrain, INFORMATION. Libellé backend (mêmes mots
                    que les exports). « potentiellement concerné », jamais « soumis à ». */}
                {/* FICHE-RANGEMENT-2 Lot 4 — grammaire visuelle unique : APER, fraîcheur PLU et Radar
                    procédures partageaient le MÊME motif (filet gauche + titre + prose) codé à la main
                    trois fois. Ils passent au filet partagé <Vigilance> (ambre par défaut ; mint « à
                    jour » ; creuser « en cours »). Contenu inchangé ; le style est désormais unique. */}
                {f.aper && (
                  <div data-aper>
                    <Vigilance title={<>Ombrières photovoltaïques sur le parking<InfoI aria="Conditions et échéance" tip={f.aper.note} /></>}>
                      {f.aper.etat}.
                    </Vigilance>
                  </div>
                )}
                {/* PLU-VEILLE-FIX-1 — le document d'urbanisme a changé au Géoportail et les règles ne
                    sont pas encore recalibrées/validées : on PRÉVIENT le client (bandeau ambre), et
                    les parcelles de la commune sont « À vérifier » dans l'Analyse le temps de la mise
                    à jour. Servi tant que la commune est en cours de mise à jour (desync). */}
                {f.plu_modifie && (() => {
                  const pm = f.plu_modifie!
                  const titre = pm.niveau === 'prescriptions' ? 'Prescriptions du PLU'
                    : pm.niveau === 'informations' ? 'Informations du PLU' : 'PLU modifié'
                  return (
                    <div data-plu-modifie={pm.niveau || 'desync'}>
                      <Vigilance title={<><span aria-hidden className="mr-1">🔄</span>{titre}</>}>
                        {pm.message}
                        {pm.nouveau ? ` Nouveau document : plan local d’urbanisme${pm.date ? ` du ${pm.date}` : ''}.` : ''}
                      </Vigilance>
                    </div>
                  )
                })()}
                {/* M55-O phase 2.2 — la jauge « Qualité » (q_score) est RETIRÉE de la fiche : mesurée
                    non discriminante en M55-N (82,5 % à la base neutre 50). Seule « Confiance données »
                    (ICD, tiroir Données) reste. Le champ back q_score n'est PAS touché (consommé
                    ailleurs : App, Kanban, MapView, filtres…) — seul l'affichage fiche disparaît. */}
                {/* FINITIONS-1 (P13) — l'encart « Demander à l'IA de traduire le PLU » est RETIRÉ. */}
                {/* FICHE-ORFEVRERIE-1 (reprise, pt 9) — le plafond L151-36 couvre « gare / station de
                    transport public GUIDÉ ou de transport collectif en SITE PROPRE » sous 800 m. Le
                    téléphérique urbain (Papang) est un transport public GUIDÉ : s'il est sous 800 m, il
                    déclenche le plafond au même titre qu'un TCSP en site propre. On prend la station
                    qualifiante la plus proche (site propre prioritaire, sinon téléphérique). */}
                {/* FICHES-V9 (LOT D) — RÈGLES DE LA ZONE (planche Urbanisme) : cases sur 2 colonnes,
                    chaque règle avec sa valeur et « Art. X · p. Y ». Valeurs servies (regles_valeurs). */}
                {(() => {
                  const z0 = f.reglement_plu?.zones?.[0]
                  const rv = z0?.regles_valeurs ?? []
                  if (rv.length === 0) return null
                  const cleanRef = (r: string | null | undefined) =>
                    r ? r.replace(/\s*\((PLU|GPU)[^)]*\)/i, '').replace(/^Zone \S+ /, '').replace(/\bp\.(\d)/g, 'p. $1').trim() : null
                  return (
                    <div data-regles-zone className="flex flex-col gap-2.5">
                      <div className="label-caps text-txt-dim">Règles de la zone</div>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 10 }}>
                        {rv.map((r) => {
                          const regle = r.etat === 'chiffre' || r.etat === 'texte' || r.etat === 'formule'
                          const absent = r.etat === 'absent'
                          const valeur = regle && r.valeur ? r.valeur
                            : absent ? (r.reference ? 'Non précisée au règlement' : 'Non précisée au règlement')
                            : (r.valeur || 'non calibré')
                          const ref = cleanRef(r.reference)
                          return (
                            <div key={r.cle} style={{ background: 'var(--bg-3)', border: '1px solid var(--line)', borderRadius: 6, padding: 12, display: 'flex', flexDirection: 'column', gap: 3, minWidth: 0 }}>
                              <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>{r.libelle}</div>
                              <div style={{ fontSize: 16, fontWeight: 700, lineHeight: 1.25, color: regle ? 'var(--txt-hi)' : 'var(--txt-dim)', overflowWrap: 'anywhere' }}>{valeur}</div>
                              {regle && ref && r.url
                                ? <a className="f-ref" href={r.url} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>{ref}</a>
                                : absent ? <span style={{ fontSize: 12, color: 'var(--txt-faint)' }}>pas d’article</span>
                                : ref ? <span style={{ fontSize: 12, color: 'var(--txt-dim)' }}>{ref}</span> : null}
                            </div>
                          )
                        })}
                      </div>
                    </div>
                  )
                })()}
                {/* FICHES-V9 (LOT D) — DESTINATIONS (planche Urbanisme) : barre + comptes autorisées /
                    interdites / sous condition. */}
                {(() => {
                  const dst = f.reglement_plu?.zones?.[0]?.destinations
                  if (!dst) return null
                  const na = dst.autorisees?.length ?? 0
                  const ni = dst.interdites?.length ?? 0
                  const ns = dst.sous_conditions?.length ?? 0
                  if (na + ni + ns === 0) return null
                  return (
                    <Case titre="Destinations">
                      <div style={{ display: 'flex', gap: 3, height: 8, marginTop: 2 }}>
                        {na > 0 && <div style={{ flex: na, background: 'var(--mint)', borderRadius: 9999 }} />}
                        {ni > 0 && <div style={{ flex: ni, background: 'var(--st-ecartee)', borderRadius: 9999 }} />}
                        {ns > 0 && <div style={{ flex: ns, background: 'var(--amber)', borderRadius: 9999 }} />}
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 8, fontSize: 12, color: 'var(--txt-dim)', marginTop: 8 }}>
                        <div><span style={{ fontSize: 16, fontWeight: 700, color: 'var(--mint)' }}>{na}</span> autorisée{na > 1 ? 's' : ''}</div>
                        <div><span style={{ fontSize: 16, fontWeight: 700, color: 'var(--st-ecartee)' }}>{ni}</span> interdite{ni > 1 ? 's' : ''}</div>
                        <div><span style={{ fontSize: 16, fontWeight: 700, color: 'var(--amber)' }}>{ns}</span> sous condition</div>
                      </div>
                    </Case>
                  )
                })()}
                {/* détail complet du règlement (toutes zones à cheval, exceptions, barème) sous un dépliant. */}
                {f.reglement_plu && (() => {
                  const sp = f.proximites?.tcsp
                  const tel = f.proximites?.telepherique
                  const tcspPlaf = sp?.sous_800m
                    ? { station: sp.station, distance_m: sp.distance_m, sous_800m: true, mode: 'transport collectif en site propre' }
                    : (tel && tel.distance_m < 800)
                    ? { station: tel.station, distance_m: tel.distance_m, sous_800m: true, mode: 'transport public guidé (téléphérique)' }
                    : null
                  return <Repli label="Règlement détaillé de la zone"><ReglementPluBlock rp={f.reglement_plu} tcsp={tcspPlaf} /></Repli>
                })()}
                {/* KELFONCIER-FIX-1 (Lot A) — STATUT D'OUVERTURE de la zone AU, sous la zone. Une zone
                    AU n'est constructible que si son règlement l'a ouverte ; « fermée »/« sous condition »
                    en ambre, avec le motif cité du règlement. Rien si la parcelle n'est pas en AU marquée. */}
                {f.au_ouverture && (
                  <div data-au-ouverture className="mt-1">
                    <FactRow label={`Zone AU${f.au_ouverture.zone_lib ? ` (${f.au_ouverture.zone_lib})` : ''}`}
                      value={<span className={f.au_ouverture.bloquant ? 'text-amber' : undefined}>{f.au_ouverture.statut}</span>}
                      tone={f.au_ouverture.bloquant ? 'warn' : undefined}
                      src={f.au_ouverture.source} />
                    {f.au_ouverture.motif && <Repli label="Conditions d’ouverture de la zone"><FactNote>{f.au_ouverture.motif}</FactNote></Repli>}
                    {/* KELFONCIER-FIX-1 (Lot A) — PONT depuis la ligne vers l'outil PLU « Procédure &
                        changement », qui simule la bascule d'une zone AU en U (« Simuler l'ouverture »). */}
                    <PorteOutil ico="⇢" data="simuler-ouverture" titre="Simuler l'ouverture de la zone AU"
                      sous={f.au_ouverture.zone_lib ? `Ce que la bascule ${f.au_ouverture.zone_lib} → U changerait` : 'Ce que la bascule AU → U changerait'}
                      onClick={() => { setPluVueF('changement'); setModule('plu') }} />
                  </div>
                )}
                {/* M55-O phase 2.1c : le potentiel de transformation (SDP consommée/résiduelle/
                    surélévation) DÉMÉNAGE vers « Constructibilité » — il relève de la capacité, pas
                    du droit du sol pur. */}
                {/* M55-O phase 2.1b : les contrôles PASS (« sans objet ») partent dans
                    « Vérifications d'éligibilité » (bloc Analyse) ; ici, seules les lignes PLU
                    substantielles (non-PASS) restent — fini le mur de lignes « sans objet ». */}
                {/* M57-P1 (Q4) : points signés RETIRÉS ici (hideWeight) — le fait, la source et la
                    date restent. « Pourquoi ce score » (bloc Analyse) garde ses contributions. */}
                {/* RETOURS-23 — les faits de situation (zonage, SDP résiduelle, surface, parc…) sous un
                    kicker « Situation », comme la maquette ; primitive Line inchangée (détail + source). */}
                {/* FICHE-RANGEMENT-3 Lot 2 — la ligne « Zonage PLU » (layer zonage_plu_gpu) répète la
                    tuile « Zone » en tête → retirée (une seule ligne pour la zone). La ligne « bâti :
                    N bâtiments » (layer bati) répète §3 Bâti (nb_batiments) → retirée. */}
                {/* FICHE-ORFEVRERIE-1 (Lot B, pt 14) — DPU et PEB vivent UNE fois, dans « Dispositifs et
                    périmètres » (DispositifsBody) ci-dessous : on les retire de « Situation » pour ne pas
                    les répéter dans la même section.
                    FICHE-ORFEVRERIE-1 (reprise, pt 18) — `residuel_socle` est un SIGNAL DE SCORING (socle
                    −25…+30) qui fuite en Situation un VERDICT DÉDUIT (« petit collectif / 2-4 lots ») + du
                    jargon de barème : retiré de l'affichage de la fiche (la SDP restante, elle, vit déjà
                    au bandeau et en Potentiel). Le scoring n'est PAS touché (la couche calcule toujours). */}
                {(() => {
                  // RECETTE-PROD-1 (A1) — la ligne OCS GE BD CARTO V5 (grain grossier) « sol classé naturel —
                  // artificialisation à justifier » contredisait les deux mesures fines de la MÊME fiche
                  // (OCS GE part_artif_pct, CoSIA part_impermeabilisée). Quand une mesure fine existe, on
                  // retire la ligne grossière (elle ne sert que de repli en l'absence de donnée fine).
                  const hasFinArtif = f.le_bien?.ocsge?.part_artif_pct != null || f.le_bien?.cosia_couverture?.part_impermeabilisee_pct != null
                  // FICHES-V9 (Lot B) — « surface » DÉMÉNAGE en Terrain et bâti (règle : une seule place) ;
                  // « zone_humide » DÉMÉNAGE en Risques (« Non vérifié »). On les retire ici pour ne pas
                  // répéter la surface (378/426) ni la zone humide dans deux sections.
                  const rl = reglesLines.filter((l) => l.result !== 'PASS' && !['zonage_plu_gpu', 'bati', 'dpu', 'peb', 'residuel_socle', 'surface', 'zone_humide'].includes(l.layer) && !(l.layer === 'ocs_ge' && hasFinArtif) && !estLigneErCascade(l))
                  if (!rl.length) return null
                  const details = rl.slice(2)
                  // FICHES-V9 (LOT D) — aucun mot en capitales dans ces phrases servies (« SANS déclaration »…).
                  const ds = (l: typeof rl[number]) => ({ ...l, detail: deShout(l.detail) })
                  return <Case titre="Situation de la parcelle">
                    {rl.slice(0, 2).map((l, i) => <Line key={i} line={ds(l)} hideWeight hideDate />)}
                    {details.length > 0 && <Repli label="Autres éléments de situation" compteur={details.length}>
                      {details.map((l, i) => <Line key={i} line={ds(l)} hideWeight hideDate />)}
                    </Repli>}
                  </Case> })()}
                {/* FICHES-V9 (LOT D) — MIXITÉ SOCIALE (planche Urbanisme) : UNE phrase (quota + seuil)
                    + produits visés + renvoi à l'article. Non modélisée → une ligne honnête. */}
                {(() => {
                  const mx = f.reglement_plu?.mixite
                  const valide = mx?.statut === 'valide' && mx?.quota_pct != null
                  const seuil = mx?.seuil_m2 != null
                    ? <><b>{fmtInt(mx.seuil_m2)} m²</b> de surface de plancher</>
                    : (mx?.seuil_logements != null ? <><b>{mx.seuil_logements}</b> logements</> : null)
                  // FICHES-V9 (LOT D) — « mixité non modélisée » (ex. AS0523) ne s'affiche PAS ici : elle
                  // part dans « vérifications sans objet ». Le bloc Mixité ne paraît que si une clause est servie.
                  if (!valide) return null
                  return (
                    <div data-mixite><Case titre="Mixité sociale">
                      <p className="text-[14px] text-txt">
                        <b>{mx!.quota_pct} %</b> de logements sociaux{seuil ? <> à partir de {seuil}</> : null}.
                      </p>
                      <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 12, marginTop: 4 }}>
                        {mx!.produits && mx!.produits.length > 0 && (
                          <span style={{ fontSize: 13, color: 'var(--txt-dim)' }}>Produits visés : <span style={{ color: 'var(--txt-hi)' }}>{mx!.produits.join(', ')}</span></span>
                        )}
                        {/* FICHES-V9 (LOT D) — « Lire l'article » : lien SIMPLE (planche), plus de case « Déplier ». */}
                        <a role="button" tabIndex={0} onClick={() => { setPluPrefillF({ insee: idu.slice(0, 5), zone: reglesZone ?? null }); setModule('plu') }} style={{ color: 'var(--mint)', cursor: 'pointer', fontSize: 13, flex: 'none' }}>Lire l’article</a>
                      </div>
                    </Case></div>
                  )
                })()}
                {/* FICHES-V9 (LOT D) — les lignes Préemption (DPU) · Bruit aérien (PEB) · Construction
                    outre-mer (RTAA DOM) de la planche + les servitudes/périmètres (ER/EBC/SUP), servies
                    par DispositifsBody et RtaaFromBilan. Une servitude n'apparaît qu'ICI, une seule fois. */}
                <Case titre="Servitudes et obligations">
                {/* Construction outre-mer (RTAA DOM) — rappel de conception, servi par le bilan. */}
                <RtaaFromBilan idu={idu} />
                {/* Préemption (DPU) · Bruit aérien (PEB) · ER / EBC / SUP (SOURCES-1 lot 1). */}
                {f.dispositifs && <DispositifsBody d={f.dispositifs} idu={idu} />}
                </Case>
                {/* FICHE-V8 point 5 — les 2 outils PLU (Annuaire · Vérifier la procédure) en liste
                    « Aller plus loin ». M137-P : Annuaire ouvre le hub pré-rempli (commune + zone servie) ;
                    Vérif procédure lit selectedIdu. */}
                {/* FICHES-V9 (LOT D) — « Vérifier la procédure » RETIRÉ : il doublait le lien « Suivre la
                    révision » du bloc « PLU en révision ». Reste « Annuaire PLU » (planche). */}
                <AllerPlusLoin outils={[
                  { titre: 'Annuaire PLU', sous: 'Le règlement complet de la commune', data: 'annuaire',
                    onClick: () => { setPluPrefillF({ insee: idu.slice(0, 5), zone: reglesZone ?? null }); setModule('plu') } },
                ]} />
                {/* FICHE-SANS-OBJET-1 — §4 a désormais SON propre repli « N sans objet », calqué EXACT
                    sur §5 Risques (même libellé, même style, replié par défaut). Les lignes PASS de
                    l'onglet `regles` (« Hors forêt publique », « Hors zone humide », « Hors parc
                    national », « Non concerné SAFER »…) y sont ramassées au lieu de disparaître en
                    silence. EXCLUES car déjà re-servies ailleurs (jamais deux fois) : `bati` (→ §2
                    Terrain et bâti), `dpu` & `peb` (→ Dispositifs et périmètres), `zonage_plu_gpu`
                    (→ tuile Zone). FICHES-V9 (Lot B) — `zone_humide` quitte Urbanisme (→ Risques, bloc
                    « Non vérifié »). */}
                {(() => {
                  const so = reglesLines.filter((l) => l.result === 'PASS' && !['bati', 'dpu', 'peb', 'zonage_plu_gpu', 'zone_humide'].includes(l.layer))
                  return so.length > 0 ? (
                    <details data-urbanisme-sans-objet>
                      <summary className="cursor-pointer text-[12px] font-semibold text-txt-mut" style={{ listStyle: 'none' }}>
                        <span className="text-mint">✓</span> {so.length} vérification{so.length > 1 ? 's' : ''} sans objet
                      </summary>
                      <div className="mt-1.5 flex flex-col gap-1">
                        {so.map((l, i) => <Line key={i} line={l} hideWeight hideDate />)}
                      </div>
                    </details>
                  ) : null
                })()}
              </div>
            </RefDrawer>

            {/* ⑤ RISQUES ET ENVIRONNEMENT — aléas, sols, vigilances, SUP, lignes HT/MT → risques.tsx. */}
            <div style={{ order: ordreSection('risques') }}><RisquesSection f={f} contraintes={contraintes.data} etat={etatContraintes} /></div>

            {/* ⑥ RÉSEAUX ET DESSERTE — fibre, accès + transport, gestionnaires, viabilisation (+ solaire),
                axes et nuisances → reseaux.tsx. */}
            <div style={{ order: ordreSection('reseaux') }}><ReseauxSection f={f} idu={idu} /></div>

            {/* ⑦ FISCALITÉ ET DISPOSITIFS — taxe foncière (ex-tuile) + fiscal & leviers (QPV/TVA §7) +
                taxe d'aménagement (§7) + dispositifs territoriaux ZFANG/FRR/DOM (relocalisés §7). */}
            {/* FICHE-RANGEMENT-3 Lot 4 — la commune (sous-titre) est retirée : déjà dans l'en-tête. */}
            <RefDrawer id="fiscalite" order={ordreSection('fiscalite')} icon={IC.fiscal} name="Fiscalité et dispositifs"
              context={(() => {
                // FICHES-V9 (LOT D) — sous-titre « N dispositifs · zone A/B/C » : compte les dispositifs
                // de la commune SERVIS + la zone d'investissement locatif A/B/C (pas codé en dur).
                const terf = f.territoire_fiscal
                const dom = terf?.dispositifs_dom ?? []
                const allTxt = [...(terf?.perimetres ?? []).map((p) => p.libelle), ...dom.map((d) => d.libelle)].join(' | ').toLowerCase()
                let n = 0
                if (terf?.zfang) n++
                if (frrClasse(terf?.frr)) n++
                if (/\bort\b|revitalisation/.test(allTxt)) n++
                if (/petites villes/.test(allTxt)) n++
                if (/c[œo]eur de ville/.test(allTxt)) n++
                const zonageVal = dom.find((d) => /zonage/i.test(d.libelle))?.libelle.split(':').pop()?.trim()
                return [n > 0 ? `${n} dispositif${n > 1 ? 's' : ''}` : null, zonageVal ? `zone ${zonageVal}` : null].filter(Boolean).join(' · ') || undefined
              })()}>
              <div className="flex flex-col gap-3">
                {/* FICHES-V9 (LOT D) — maquette Fiscalite : (1) Dispositifs de la commune (lignes nom
                    entier + sigle + état), (2) UNE liste « Taxes et taux » (5 lignes), (3) Aller plus
                    loin. Taux et dispositifs servis (REI DGFiP · CGI · DHUP) ; aucun taux recalculé. */}
                {(() => {
                  const terf = f.territoire_fiscal
                  const ta = f.taxe_amenagement
                  const dom = terf?.dispositifs_dom ?? []
                  const zonageVal = dom.find((d) => /zonage/i.test(d.libelle))?.libelle.split(':').pop()?.trim()
                  const tvaM = dom.find((d) => /tva/i.test(d.libelle))?.libelle.match(/(\d+[,.]?\d*)\s*%/)
                  const allTxt = [...(terf?.perimetres ?? []).map((p) => p.libelle), ...dom.map((d) => d.libelle)].join(' | ').toLowerCase()
                  const has = (re: RegExp) => re.test(allTxt)
                  const ortDate = dom.find((d) => /revitalisation|\bort\b/i.test(d.libelle))?.libelle.match(/(\d{4}-\d{2}-\d{2})/)?.[1]
                  const qpvDans = (terf?.perimetres ?? []).some((p) => !p.derive && /quartier prioritaire\s*[—-]\s*qpv/i.test(p.libelle))
                  const qpvBande = (terf?.perimetres ?? []).some((p) => /bande autour d.un quartier prioritaire/i.test(p.libelle))
                  // Dispositifs de la commune : nom ENTIER puis sigle, + sous-ligne d'état. Les actifs
                  // sont listés ; les inactifs rejoignent la ligne « Non concernée : … ».
                  type Disp = { nom: string; sigle: string; on: boolean; sous: ReactNode }
                  const disp: Disp[] = [
                    { nom: 'Zone franche d’activité', sigle: 'ZFANG', on: !!terf?.zfang, sous: terf?.zfang ? (terf.zfang.regime === 'renforce' ? 'Commune classée — régime renforcé.' : 'Commune classée.') : 'Non classée.' },
                    { nom: 'France Ruralités Revitalisation', sigle: 'FRR', on: !!frrClasse(terf?.frr),
                      sous: frrClasse(terf?.frr) === 'partie' ? 'Commune classée en partie. Position de la parcelle non déterminée.' : 'Commune classée.' },
                    { nom: 'Opération de revitalisation de territoire', sigle: 'ORT', on: has(/\bort\b|revitalisation/),
                      sous: ortDate ? <>Signée le <span className="font-mono">{fmtDateNum(ortDate)}</span>.</> : 'En vigueur.' },
                    { nom: 'Petites villes de demain', sigle: 'PVD', on: has(/petites villes/), sous: null },
                    { nom: 'Action cœur de ville', sigle: 'ACV', on: has(/c[œo]eur de ville/), sous: null },
                  ]
                  const actifs = disp.filter((d) => d.on)
                  const inactifs = disp.filter((d) => !d.on)
                  // Taxes et taux : UNE seule liste de cinq lignes (planche).
                  const taxLignes: { l: string; s: ReactNode; v: string }[] = []
                  if (ta && (ta.taux_communal_pct != null || ta.taux_departemental_pct != null))
                    taxLignes.push({ l: 'Taxe d’aménagement', s: 'commune + département',
                      v: `${ta.taux_communal_pct != null ? ta.taux_communal_pct.toLocaleString('fr-FR') : '—'} + ${ta.taux_departemental_pct != null ? ta.taux_departemental_pct.toLocaleString('fr-FR') : '—'} %` })
                  if (tvaM) taxLignes.push({ l: 'TVA', s: 'DOM · 2,1 % en logement social', v: `${tvaM[1]} %` })
                  if (zonageVal) taxLignes.push({ l: 'Zonage A / B / C', s: 'prêt à taux zéro, plafonds de loyers', v: zonageVal })
                  const tf = f.fiscalite
                  if (tf?.tfpb_commune_pct != null) taxLignes.push({ l: 'Taxe foncière bâti', s: 'part communale', v: `${tf.tfpb_commune_pct.toLocaleString('fr-FR')} %` })
                  if (tf?.tfpnb_commune_pct != null) taxLignes.push({ l: 'Taxe foncière non bâti', s: 'part communale', v: `${tf.tfpnb_commune_pct.toLocaleString('fr-FR')} %` })
                  void frrVerdict; void tfpb
                  return (
                    <>
                      <Case titre="Dispositifs de la commune">
                        {actifs.map((d) => (
                          <div key={d.sigle} className="f-row" style={{ alignItems: 'flex-start' }}>
                            <span className="l" style={{ minWidth: 0 }}>
                              <span style={{ fontWeight: 600, color: 'var(--txt-hi)' }}>{d.nom}</span> <span style={{ color: 'var(--txt-dim)' }}>· {d.sigle}</span>
                              {d.sous && <span style={{ display: 'block', fontSize: 12, color: 'var(--txt-dim)', fontWeight: 400 }}>{d.sous}</span>}
                            </span>
                            <span className="v" style={{ color: 'var(--mint)' }}>✓</span>
                          </div>
                        ))}
                        {inactifs.length > 0 && (
                          <FactNote>Non concernée : {inactifs.map((d) => d.nom).join(' · ')}.</FactNote>
                        )}
                      </Case>
                      {taxLignes.length > 0 && (
                        <Case titre="Taxes et taux">
                          {taxLignes.map((t, i) => (
                            <Ligne key={i} label={<span>{t.l}<small style={{ display: 'block', color: 'var(--txt-dim)' }}>{t.s}</small></span>}
                              valeur={<span className="font-mono">{t.v}</span>} />
                          ))}
                        </Case>
                      )}
                      {/* FICHE-ORFEVRERIE-1 (Lot A, pt 11) — statut QPV À LA PARCELLE (géométrie), dit en clair. */}
                      {(qpvDans || qpvBande) && (
                        <p data-qpv-parcelle className="text-[11px] leading-snug text-txt-mut">
                          <span className="text-txt-dim">QPV (parcelle) :</span>{' '}
                          {qpvDans ? <b className="text-amber">dans un quartier prioritaire</b>
                            : <>hors QPV <span className="text-txt-dim">— à moins de 500 m (bande TVA accession, cf. détail)</span></>}
                        </p>
                      )}
                      {/* FICHE-V8 point 5 — la taxe d'aménagement en liste « Aller plus loin ». */}
                      {f.taxe_amenagement && (
                        <AllerPlusLoin outils={[{ titre: "Taxe d'aménagement", sous: 'Calculer le montant pour un projet', data: 'taxe-amenagement-outil',
                          onClick: () => { setParcelPrefill(idu); setModule('taxe-amenagement') } }]} />
                      )}
                      {/* détail des dispositifs (les 4 paragraphes) + calcul de taxe (RAP, exonérations) → Repli. */}
                      {(f.taxe_amenagement || terf) && (
                        <Repli label="détail des dispositifs">
                          {f.taxe_amenagement && <TaxeAmenagementBlock t={f.taxe_amenagement} />}
                          {terf && (
                            <div className="flex flex-col gap-2.5" data-territoire-fiscal>
                              {(terf.perimetres ?? []).map((p) => (
                                <div key={p.libelle} data-fiche-perimetre className="border-l-2 border-mint pl-3">
                                  <p className="text-[12px] font-semibold text-txt-hi">{p.libelle}{p.derive && <span className="ml-1.5 rounded bg-surface-2 px-1 py-px text-[9px] uppercase tracking-wide text-txt-dim">estimé</span>}</p>
                                  <p className="mt-0.5 text-[11.5px] leading-snug text-txt">{p.detail}</p>
                                  <FactNote>{p.source}</FactNote>
                                </div>
                              ))}
                              {([['ZFANG — zone franche d’activité', terf.zfang],
                                 ['FRR — France Ruralités Revitalisation (ex-ZRR)', frrClasse(terf.frr) ? terf.frr : null]] as const)
                                .filter(([, a]) => !!a).map(([titre, a]) => (
                                <div key={titre}>
                                  <p className="text-[12px] font-semibold text-txt-hi">{titre}</p>
                                  <p className="mt-0.5 text-[11.5px] leading-snug text-txt">{a!.libelle}</p>
                                  <FactNote>{a!.source_ref} · <a href={a!.lien} target="_blank" rel="noreferrer" className="underline hover:text-mint">voir le texte</a></FactNote>
                                </div>
                              ))}
                              {(terf.dispositifs_dom ?? []).map((d) => (
                                <div key={d.libelle} data-dispositif-dom>
                                  <p className="text-[12px] font-semibold text-txt-hi">{d.libelle}</p>
                                  <p className="mt-0.5 text-[11.5px] leading-snug text-txt">{d.detail}</p>
                                  <FactNote>{d.source}</FactNote>
                                </div>
                              ))}
                            </div>
                          )}
                        </Repli>
                      )}
                      {f.territoire_fiscal?.avertissement && <Repli label="Conditions fiscales"><FactNote>{f.territoire_fiscal.avertissement}</FactNote></Repli>}
                    </>
                  )
                })()}
              </div>
            </RefDrawer>


            {/* ⑧ MARCHÉ — prix de secteur, prix de sortie, VEFA, voisinage, annonces Radar → marche.tsx. */}
            <div style={{ order: ordreSection('marche') }}><MarcheSection f={f} idu={idu} /></div>

            {/* ⑨ QUARTIER — équipements, socio-éco, IRIS, isochrone, permis à proximité → autour.tsx. */}
            <div style={{ order: ordreSection('quartier') }}><AutourSection f={f} idu={idu} /></div>

            {/* ⑩ POTENTIEL — SDP restante (ex-tuile) + potentiel de transformation (SDP conso/résid,
                marge H) + capacité constructible (SHAB vendable, calcul tracé). Lecture ; la simulation
                interactive (charge foncière, outils) vit en §11. */}
            <RefDrawer id="potentiel" order={ordreSection('potentiel')} icon={IC.potentiel} name="Potentiel"
              /* FICHE-V8 point 8 — « calcul tracé » (mot interne) retiré du résumé ; on garde le gabarit (R+N).
                 COCORICO-4 (lot M, temps 2) — parcelle voirie : le sous-titre ne porte PAS de capacité
                 chiffrée (le corps dit « aucun potentiel n'est chiffré » en une ligne). */
              context={voirie ? 'voirie ou espace commun'
                : libelleNonChiffre ? 'surface non chiffrée' : fo?.niveaux ?? ((nonConstructible || f.au_ouverture?.bloquant) ? 'Construction neuve non autorisée' : motifSdpAbsente)}
              value={voirie ? undefined
                : plancherNu ? `${fmtInt(plancherNu.valeur_m2)} m² possibles` /* EXPORTS-FIX-4 (F4) — même chiffre que la tuile et les documents */
                : reglesSdp != null && reglesSdp > 0 ? `${fmtInt(reglesSdp)} m² SDP` : undefined}>
              <div className="flex flex-col gap-3">
                {/* COCORICO-4 (lot M, temps 2) — parcelle marquée voirie/espace commun : la section
                    Potentiel se résume à UNE ligne (phrase servie par le back) ; aucun chiffrage. */}
                {voirie
                  ? <FactNote>{voirie.phrase_potentiel}</FactNote>
                  : <>
                {/* KELFONCIER-FIX-2 (Lot J) — maquette v3 : Verdict en tête (rouge quand la construction
                    neuve n'est pas autorisée : zone AU non ouverte ou zone A/N). Réagence des faits
                    déjà servis (au_ouverture, zone, SDP résiduelle), aucun calcul de capacité refait. */}
                {/* FICHE-FIX-4 (Lot L) — UNE seule phrase de verdict (avant, écrite 3× : ici + dans
                    FaisabiliteTab + GabaritLine). Quand la construction neuve n'est pas autorisée :
                    verdict ROUGE + tuile SDP + ligne « pourquoi » + boutons ; le panneau Faisabilité
                    (Terrain libéré, Tester un projet, hypothèses, gabarit) est REPLIÉ sous « Étudier
                    quand même ». Sinon : panneau ouvert. On ne modifie PAS FaisabiliteTab/GabaritLine. */}
                {(() => {
                  const inconstructible = !!f.au_ouverture?.bloquant || nonConstructible
                  // FICHE-FIX-5 (Lot J) — le panneau se replie dès que la SDP résiduelle est 0, QUELLE
                  // QUE SOIT la cause (destination interdite, terrain exigu, densité atteinte…).
                  const sdpNulle = reglesSdp === 0
                  // FICHES-V9 (LOT D) — en zone NON constructible (A/N), UN SEUL message : le verdict
                  // rouge ci-dessous suffit. On ne rajoute pas de paragraphe « pourquoi » qui le répète.
                  const pourquoi = inconstructible ? null
                    : (sdpNulle ? 'Aucune surface de plancher restante exploitable sur cette parcelle — le détail du calcul est dans « Étudier quand même ».' : null)
                  // FICHE-V8 point 5 — les outils du Potentiel passent en liste « Aller plus loin »
                  // (nom + une ligne de description + flèche, survol vert plein). Mêmes actions/cibles.
                  // FICHES-V9 (LOT D) — en zone non constructible (A/N), on ne propose QUE les outils qui
                  // ont du sens (Assemblage, Calculette foncière) : pas d'Étude de faisabilité / Gabarit /
                  // Densifier, qui supposent une construction de logements autorisée.
                  const outils: OutilAPL[] = []
                  if (!inconstructible) {
                    // IMPLANTATION-4 (LOT A) — l'étude de faisabilité OUVRE l'écran d'étude sur la parcelle.
                    outils.push({ titre: 'Étude de faisabilité', sous: 'Plan masse et nombre de logements', data: 'etude-outil',
                      onClick: () => useApp.getState().ouvrirEtude([idu]) })
                    // FICHES-V9 (Lot B) — « Gabarit réglementaire » : zone d'implantation et volume en 3D.
                    outils.push({ titre: 'Gabarit réglementaire', sous: "Zone d'implantation et volume en 3D", data: 'gabarit-outil',
                      onClick: () => { setParcelPrefill(idu); if (f.coords) setFlyToF({ center: f.coords, zoom: 18 }); setModule('gabarit') } })
                    // FICHE-20-FIX-1 D15 — filtre « Densifier l'existant » sur la COMMUNE de la fiche.
                    if (f.commune) outils.push({ titre: `Densifier l'existant — ${f.commune}`, sous: 'Surélever ou étendre le bâti', data: 'densifier-filtre',
                      onClick: () => { const st = useApp.getState(); st.setCommunesFilter([f.commune!]); st.setFilter('renouvellement', true); st.setFilter('sdpMin', 200); st.openFiltres() } })
                  }
                  outils.push({ titre: 'Calculette foncière', sous: "Prix d'achat maximum du terrain", data: 'calculette',
                    onClick: () => { setCalcPrefill(idu); setModule('calculette-fonciere') } })
                  outils.push({ titre: 'Assemblage', sous: 'Regrouper avec les parcelles voisines', data: 'assemblage-outil',
                    onClick: () => { setParcelPrefill(idu); setModule('assemblage') } })
                  // Prix de sortie NEUF servi (source unique `prix_sortie`) — une LIGNE du Potentiel, base
                  // du bilan de charge foncière ci-dessous (ex-verdict de « Simulation »).
                  const ps = faisa.data?.prix_sortie
                  const prixSortie = ps && !ps.non_calculable ? ps.prix : null
                  // FICHES-V9 (LOT D, planche Potentiel) — « Marge en hauteur » est une CARTE propre (titre +
                  // valeur à droite + phrase), plus le bloc « Potentiel de transformation ». Le détail du
                  // calcul (chaîne d'arrivée à N m²) vit dans « Comment c'est calculé ».
                  const pt = f.potentiel_transformation
                  const margeCard = pt?.hauteur_marge_m != null && bati ? (
                    <Case titre="Marge en hauteur" right={<span style={{ fontSize: 18, fontWeight: 700 }}>≈ {fmtDec(pt.hauteur_marge_m)} m</span>}>
                      Sous la règle à l’{pt.hauteur_contrainte === 'faîtage' ? 'faîtage' : 'égout'}{pt.hauteur_regle_m != null ? ` (${fmtInt(pt.hauteur_regle_m)} m)` : ''}. Hauteur du bâti mesurée au LiDAR{pt.hauteur_survol ? `, survol de ${pt.hauteur_survol}` : ''}.
                    </Case>
                  ) : null
                  // Détail « Marge en hauteur » + schéma Gabarit (dans l'ordre de la planche).
                  const detailBlocs = <>{margeCard}<GabaritLine idu={idu} /></>
                  return (
                    <>
                      {/* FICHES-V9 (Lot B) — plus de bandeau VERT de résumé en tête (règle maquette) : le
                          sous-titre du tiroir porte déjà la capacité (R+N / m² SDP). Seule subsiste la
                          mention ROUGE quand la construction neuve n'est pas autorisée (contrainte réelle,
                          comme l'aléa en Risques), jamais un résumé vert. */}
                      {(inconstructible || libelleNonChiffre) && (
                        <Verdict ton="rouge"
                          reponse={libelleNonChiffre ?? `Construction neuve non autorisée${reglesZone ? ` en ${reglesZone}` : ''}`} />
                      )}
                      {/* FICHES-V9 (LOT D) — les blocs de CAPACITÉ (surface de plancher restante, marge
                          hauteur, prix de sortie, gabarit, « comment c'est calculé ») n'ont de sens QUE
                          si la construction neuve est autorisée. En zone A/N on ne garde que le message
                          unique ci-dessus + les outils qui ont du sens (Assemblage / Calculette). */}
                      {!inconstructible && <>
                      {/* FICHES-V9 (LOT D, planche Potentiel) — ORDRE : carte « Surface de plancher restante »
                          (chiffre en grand + pastilles « Bâti conservé »/« Capacité R+N » + barre) → Marge en
                          hauteur → Gabarit → Prix de sortie. */}
                      <div data-sdp-card style={{ background: 'var(--mint-bg)', border: '1px solid var(--mint-sub)', borderRadius: 6, padding: 14, display: 'flex', flexDirection: 'column', gap: 12 }}>
                        <div className="label-caps">Surface de plancher restante</div>
                        <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
                          <span style={{ fontSize: 30, fontWeight: 700, lineHeight: 1.05 }}>{tuileSdp.v}</span>
                          {/* FICHES-V9 (LOT D) — « bâti conservé » est déjà la pastille ci-dessous : on ne
                              le répète pas à côté du chiffre. Un sous-texte DIFFÉRENT (hors rouge…) reste. */}
                          {tuileSdp.s && !/^b[âa]ti conserv/i.test(String(tuileSdp.s)) && <span style={{ fontSize: 13, color: 'var(--txt)' }}>{tuileSdp.s}</span>}
                          <InfoI aria={libTuileSdp} tip={tuileSdp.i} />
                        </div>
                        {(bati || fo?.niveaux) && (
                          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                            {bati && <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--mint)', border: '1px solid var(--mint)', borderRadius: 9999, padding: '2px 10px' }}>Bâti conservé</span>}
                            {fo?.niveaux && <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--mint)', border: '1px solid var(--mint)', borderRadius: 9999, padding: '2px 10px' }}>Capacité {fo.niveaux}</span>}
                          </div>
                        )}
                        {pctConsomme != null && bati && (
                          <div data-sdp-consommee style={{ borderTop: '1px solid var(--mint-sub)', paddingTop: 12, display: 'flex', flexDirection: 'column', gap: 8 }}>
                            <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 12 }}>
                              <span style={{ fontSize: 13, color: 'var(--txt)' }}>Surface de plancher déjà consommée<InfoI aria="Sur la SDP consommée" tip={CLIENT.fiche.sdpConsommeeTip(reglesSdp ?? null)} /></span>
                              <span style={{ fontSize: 14, fontWeight: 700, color: pctConsomme >= 100 ? 'var(--amber)' : 'var(--txt-hi)' }}>{fmtPctConsomme(pctConsomme)} %</span>
                            </div>
                            <div style={{ height: 8, borderRadius: 9999, background: 'var(--line)', overflow: 'hidden' }}>
                              <div style={{ width: `${Math.min(100, Math.max(0, pctConsomme))}%`, height: '100%', background: 'var(--mint)', borderRadius: 9999 }} />
                            </div>
                          </div>
                        )}
                      </div>
                      {/* RETOURS-1216 (a) — avertissement « hauteur à vérifier » servi par la faisabilité
                          (ex. AP0762 : bande de 50 m non cartographiée) : affiché SOUS la capacité. */}
                      <HauteurAVerifierPotentiel avertissements={cap?.avertissements} />
                      {sdpNulle
                        ? <Repli label={libelleNonChiffre ? "Détails de l’étude" : "Étudier quand même"}>{detailBlocs}</Repli>
                        : detailBlocs}
                      {fo?.reserve_alignement && (
                        <FactNote>{fo.reserve_alignement}</FactNote>
                      )}
                      {/* FICHES-V9 (§5 pt3) — périmètre NOMMÉ : le prix de sortie du Potentiel est le prix
                          de sortie estimé du NEUF, médiane locale des ventes autour de la parcelle (base du
                          bilan) — à distinguer du « logement neuf VEFA de la commune » du Marché. */}
                      {/* FICHES-V9 (retouche) — « Estimé » devient une pastille à côté du titre ; une seule
                          phrase simple, le nombre de ventes vient du libellé servi (aucun chiffre changé). */}
                      {prixSortie != null && (() => {
                        const lbl = String(ps?.label ?? '')
                        const etiq = lbl.split('—')[0].trim() || 'Estimé'
                        const ventes = lbl.match(/(\d[\d   ]*)\s*ventes?/i)?.[1]?.replace(/[  ]/g, ' ').trim()
                        return (
                          <Case titre="Prix de sortie · neuf" right={<Badge ton="neutre">{etiq}</Badge>}>
                            {ventes ? `Médiane locale de ${ventes} ventes autour de la parcelle. ` : 'Médiane locale des ventes autour de la parcelle. '}Sert de base au bilan.
                          </Case>
                        )
                      })()}
                      </>}
                      {/* PPR-PARTIEL-FIX-1 (étape B) — tiroir Potentiel : la parcelle touche une zone
                          rouge PPR (servie 0 par prudence) mais garde du foncier HORS rouge (≥ 200 m²).
                          On le RÉVÈLE « à étudier » (jamais « constructible »). Même chiffre que la tuile
                          SDP, le Dossier et le Copilote (source unique db.surface_hors_ppr_rouge). */}
                      {horsRouge && (
                        <div data-hors-ppr-rouge-tiroir>
                          <Badge ton="ambre" className="!whitespace-normal leading-tight">Partie hors zone rouge : {fmtInt(horsRouge.hors_rouge_m2)} m² ({horsRouge.pct} %) — à étudier
                            <InfoI aria="Sur la partie hors zone rouge"
                              tip={`Les droits sont servis à 0 par prudence : la parcelle touche une zone rouge PPR. ${fmtInt(horsRouge.hors_rouge_m2)} m² restent hors de cette zone. Surface brute, reculs non appliqués, accès et unité du terrain à vérifier. Ce n'est pas un certificat de constructibilité.`} /></Badge>
                        </div>
                      )}
                      {sdpNulle && !libelleNonChiffre && !f.au_ouverture?.motif && pourquoi && <p className="text-[11.5px] leading-snug text-txt-mut" data-potentiel-pourquoi>{pourquoi}</p>}
                      {faisa.data?.delaisse && <div data-delaisse><Vigilance title={faisa.data.delaisse.libelle} /></div>}
                      {f.mode_b?.indisponible
                        ? <BlocIndisponible titre="Réhabilitation (Mode B)" />
                        : f.mode_b?.disponible && <ModeBBody idu={idu} initial={f.mode_b} />}
                      <AllerPlusLoin outils={outils} />
                      {/* FICHES-V9 (§5 pt4) — « Comment c'est calculé » : d'où vient la largeur de la
                          fourchette de valeur du terrain (méthode à fourchette, pas contenance × €/m²).
                          Hors sujet en zone non constructible. */}
                      {!inconstructible && (
                      <Repli label="Comment c'est calculé">
                        <FactNote>
                          La surface de plancher restante est le plancher encore mobilisable après application
                          des règles de la zone (reculs, emprise, hauteur) et déduction du bâti conservé.
                          La valeur du terrain n'est pas la contenance multipliée par un prix au m² : c'est une
                          fourchette obtenue en appliquant le prix médian du terrain nu du secteur à une surface
                          valorisable encadrée (haute et basse), puis en passant par le bilan de charge foncière
                          (prix de sortie du neuf retenu ci-dessus). D'où une borne basse et une borne haute.
                        </FactNote>
                        {/* FICHES-V9 (retouche) — la méthode « marge en hauteur / surélévation » (ex-phrase
                            technique sous Marge en hauteur) réécrite simplement, sans capitales. */}
                        <FactNote>
                          la marge en hauteur compare la hauteur du bâti existant, mesurée au lidar, à la hauteur
                          autorisée par la zone : l'écart indique ce qui peut encore être surélevé. le taux de
                          densité rapporte la surface de plancher déjà construite à celle que la zone autorise.
                        </FactNote>
                      </Repli>
                      )}
                    </>
                  )
                })()}
                  </>}
              </div>
            </RefDrawer>

            {/* M55-L point 11 : le bloc IA (« Une question ? » + « Synthèse ») est REMONTÉ en tête
                de fiche (voir plus haut, data-ia-tete). Il ne vit plus en bas de la pile. */}

            {/* ═══ BARRE D'ACTIONS · 2 niveaux (spec) — DANS le flux (fin du « double écran de vide ») ═══ */}
            {/* ECRANS-NOV-1 §1 — le pied (actions, outils, mentions, signalement) = « Limites et sources »,
                toujours APRÈS les onze sections quel que soit l'ordre YAML (order élevé). */}
            <div style={{ order: 99 }}>
              {/* M56-B6 · DA-FICHE-v6 — actions de pied en .actions (+ CRM · + Projet · Comparer),
                  sans filet séparateur (le relief vient du contraste fond/carte). */}
              {/* M60 P1d — « Comparer » DÉPLACÉ dans le groupe « OUTILS SUR CETTE PARCELLE » (portes,
                  plus bas). La barre d'actions garde + CRM · + Projet (actions de suivi, pas des outils). */}
              <div className="actions">
                <PipelineButton idu={idu} />
                <ProjetButton idu={idu} />
              </div>
              {/* RECETTE-7 (B4) — une respiration entre la rangée + CRM / + Projet et la grille
                  des 6 boutons (elles se touchaient).
                  RECETTE-1 (D2, Vic 04/10) — la BARRE GRISE horizontale (filet 1 px) est RETIRÉE :
                  aucune barre horizontale (règle DA, le relief vient du contraste fond/carte). On
                  garde la respiration (height) ; plus de `borderTop`. */}
              <div aria-hidden style={{ height: 24, marginTop: 8 }} />
              {/* M55-L point 8 — BARRE D'ACTIONS sur une GRILLE 4×2 (décision Vic).
                  Ligne 1 : PDF · Dossier · Finance · Cadastre. Ligne 2 : 1950 · Maps · Courrier ·
                  Pré-dossier PC. M137-F : Pré-dossier PC RENTRE dans la grille (4e case de la 2e
                  ligne, ex-ligne pleine largeur retirée) — même gabarit `.exp` que les autres.
                  Les tuiles Cadastre / 1950 / Maps restent conditionnées à f.coords. */}
              {/* M60 P1d — « EXPORTS ET OUTILS » SCINDÉ en deux groupes : EXPORTS (documents,
                  inchangés) puis « OUTILS SUR CETTE PARCELLE » (portes compactes, plus bas). */}
              {/* PROJETS-V5 (E9) — les EXPORTS passent sur le composant PARTAGÉ GrilleOutils (même rendu +
                  survol que la grille d'outils de la fiche commune). Les icônes SVG et la logique des tuiles
                  (PDF, Dossier, Financier, Pré-dossier…) sont conservées. */}
              {/* RECETTE-6 (D1, décision Vic) — le titre « EXPORTS » est RETIRÉ : ce ne sont pas que des
                  exports (Courrier, Remonter le temps sont des OUTILS). La grille reste, sans en-tête. */}
              {/* COCORICO-1 (pt 8) — le pied porte une RANGÉE DE QUATRE boutons sur une seule ligne
                  (384 px) : Dossier (le PDF) · Gabarit (outil Gabarit réglementaire) · Acquéreur
                  (Page acquéreur) · Estimer (Estimer un bien), tous sur CETTE parcelle. Les portes
                  déjà présentes dans les sections (Gabarit → Potentiel, Estimer → Marché, etc.)
                  RESTENT ; ces quatre viennent EN PLUS. Chaque porte reprend le même amorçage que
                  sa porte de section (parcelPrefill / annonceParcellePrefill, recadrage carte pour
                  Gabarit). */}
              <div className="w-[384px] max-w-full">
                <GrilleOutils cols={4}>
                  <DossierTile idu={idu} />
                  <OutilCase nom="Gabarit"
                    ic={<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z" /><path d="M12 3v18M4 7.5l8 4.5 8-4.5" /></svg>}
                    onClick={() => { setParcelPrefill(idu); if (f.coords) setFlyToF({ center: f.coords, zoom: 18 }); setModule('gabarit') }}
                    data-pied-gabarit title="Gabarit réglementaire — zone d'implantation, emprise, hauteur, volume 3D" />
                  <OutilCase nom="Acquéreur"
                    ic={<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="8" r="3.2" /><path d="M5.5 20a6.5 6.5 0 0 1 13 0" /></svg>}
                    onClick={() => { setParcelPrefill(idu); setModule('page-acquereur') }}
                    data-pied-acquereur title="Page acquéreur — le document à remettre à votre client" />
                  <OutilCase nom="Estimer"
                    ic={<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M16.5 7.5a5.5 5.5 0 1 0 0 9" /><path d="M5 10.5h8M5 13.5h8" /></svg>}
                    onClick={() => { useApp.getState().setAnnonceParcellePrefill(idu); setModule('analyser-annonce') }}
                    data-pied-estimer title="Estimer un bien — prix par adresse exacte ou référence cadastrale" />
                </GrilleOutils>
              </div>
              {/* M70 déc. 12 — la grille terminale « OUTILS SUR CETTE PARCELLE » est SUPPRIMÉE
                  (elle recréait une page Outils bis). Chaque outil est désormais une PORTE
                  contextuelle en pied du tiroir où il a un rapport étroit avec les données :
                  Comparer + Remonter le temps → Marché ; Vérif procédure PLU → Urbanisme ;
                  Contrôle avant achat + Servitudes invisibles → Risques ; Courrier SPF + Scan
                  patrimoine → Propriétaire ; Faisabilité + Calculette + Assemblage → Constructibilité
                  (M-ENTREE : Faisabilité accepte un IDU en mode « par parcelle » ; Assemblage l'ajoute en
                  1ʳᵉ du lot). */}
              {/* Mention légale conservée (présente aussi dans les PDF, back). */}
              <p data-disclaimer-legal className="legal">
                Estimations indicatives issues de données publiques — ni conseil juridique/notarial ni garantie de constructibilité. <span data-disclaimer-cu>Ces informations ne remplacent pas un certificat d'urbanisme.</span>
              </p>
              {/* RETOURS-11 F2 — « Signaler une erreur » = DERNIER bloc de la fiche (F0). Il porte
                  la section ouverte : le signalement arrive dans Produit « parcelle <IDU> — <Section> ». */}
              <div className="mt-2">
                <SignalerErreur idu={idu} section={SECTION_LABELS[tiroirOuvert ?? ''] ?? null} />
              </div>
            </div>
          </div>
          )
        })()}
      </div>


    </aside>
    </FicheAccordionCtx.Provider>
  )
}


/** M54-EXPO-2 — « Synthèse IA » : prose IA de toute la fiche (GET /parcels/{idu}/explain). La
 *  couche 2 M-T garantit une sortie soit VALIDÉE (available) soit un repli STUB déterministe
 *  (available=false, stub=true) — on affiche le libellé de repli quand c'est un stub. Le quota IA
 *  existant s'applique au niveau du socle IA ; un 429 tombe dans le message d'erreur. */
// RETOURS-13 P1 — « Synthèse IA » retirée de la fiche : le panneau SyntheseIAPanel (mutation
// getExplain portée par la fiche) est SUPPRIMÉ. Le Copilote reste accessible par « Poser une
// question » (AskBar). L'endpoint GET /parcels/{idu}/explain n'a plus de point d'entrée front
// (NON supprimé côté back — peut resservir ; décision Vic).


// M55-L point 7 : le widget feedback `FeedbackStrip` (« Ce lead vous est-il utile ? ») est retiré
// de la fiche → fonction 0-caller supprimée, imports `postFeedback`/`FeedbackVerdict` retirés.
// ⚠ BACKEND : le endpoint POST /feedback (M54-EXPO A4, models.ParcelFeedback) n'a plus AUCUN point
// d'entrée côté front — NON supprimé côté back (décision Vic requise ; peut revenir, p. ex. CRM).


/** M54-EXPO-2 Volet C — tuile « Dossier » enrichie du STATUT (GET /dossier/statut) : quota
 *  restant du mois affiché, ou grisée + raison si le générateur n'est pas déployé (501). La barre
 *  à 7 tuiles n'est PAS réordonnée : c'est la même cellule, avec l'état en plus. */
function DossierTile({ idu }: { idu: string }) {
  const st = useQuery({ queryKey: ['dossier-statut'], queryFn: getDossierStatut })
  const setToast = useApp((s) => s.setToast)
  const { ouvrir, enCours } = useOuvrirDocument(setToast)   // DOCS-FIX-1 (P3/P4) — ouverture propre
  const busy = enCours === 'dossier'
  const icon = <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></svg>
  const d = st.data
  if (d && !d.disponible) return (
    <OutilCase nom="Dossier" ic={icon} disabled data-dossier-indispo title={d.raison ?? 'Générateur de dossier (PDF) indisponible'} />
  )
  const compteur = d && !d.illimite && d.restants != null
  const tip = d ? (d.illimite ? 'Dossier parcelle PDF brandé (illimité — Intégral)' : `Dossier parcelle PDF brandé — ${d.restants}/${d.quota_mois} restants ce mois`) : 'Dossier parcelle PDF brandé'
  // DOCS-FIX-1 (P3/P4/P11) — onClick (fetch+blob) + URL par le builder encodé ; pendant la génération
  // la tuile montre « … » et se désactive (l'app ne fige pas) ; l'erreur part au toast, jamais un onglet blanc.
  return (
    <OutilCase nom="Dossier" ic={icon} onClick={() => void ouvrir(docDossierUrl(idu), 'dossier')} disabled={busy}
      title={tip} data-dossier-tile chiffre={busy ? '…' : (compteur ? `· ${d!.restants}` : undefined)} />
  )
}


// RETOURS-16 (point 4) — ApporteurTile · PreDossierTile · BanquierButton (Financier/Bilan) RETIRÉS
// de la fiche (décision Vic) : ces trois documents restent générables depuis la page Docs (cartes
// Apporteur / Pré-dossier PC / Bilan), et le Financier depuis l'onglet Outils. Les fonctions sont
// donc supprimées ici (plus aucun appel côté fiche).


