import { actesParParcelle, adressePermis, agePermis, surfacesPermis } from '../../lib/permisAffichage'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Siren } from '../shared/Siren'   // RETOURS-12 T2 — SIREN cliquable Pappers
import { useEffect, useRef, useState } from 'react'
import { usePiegeFocus } from '../../lib/usePiegeFocus'
import {
  ApiError, courrierPdf, getCommunes, getCourrierStatut, getFiche, modBailleur,
  modDueDiligence, modFantome, modParcellePermis, modPatrimoine, modPermis, modPermisCommunes, modPermisEtats,
  modPermisFiche, modPromesses, modPromessesCount, postCourrierDemande, postCourrierAdressage,
  postCourrierComposer,
} from '../../lib/api'
import { AddressAutocomplete } from '../AddressAutocomplete'
import { ParcelInput } from '../ParcelInput'
import { EntreeParcelle, type SourceParcelle } from './EntreeParcelle'   // RECETTE-1 F2
import { TEMPS_MILLESIMES } from '../map/basemaps'
import { fmtInt, fmtM2, fmtDateNum } from '../../lib/format'
import { iduComplet, iduCourt, estIdu } from '../../lib/format'
import { pointInPolygon } from '../../lib/geo'
// OUTIL-PERMIS-FIX-5 (Point 2) — `TOKENS` n'était utilisé que par le composant M05 (vélocité), supprimé.
import { carteEtat, etatColor, type PermisEtat, type PermisEtatCarte } from '../../lib/permisEtats'
import { ChevronSection } from '../panel/ChevronSection'
import { Tip } from '../Tip'   // MINI-CORRECTIONS-2 (pt 15/16) — infobulles « i » (en-tête permis, états)
const _cap1 = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)   // RETOUCHES-1129 (F, n° 29)
import { useApp } from '../../store/useApp'
import { Chargement, Squelette } from '../Loading'
import { EmptyState, ErrorState, ParcelleIntrouvable } from '../States'
import { estParcelleIntrouvable, messageParcelleIntrouvable } from '../../lib/parcelleIntrouvable'
import { CalculetteFonciere } from './CalculetteFonciere'
import { CompareModule } from '../compare/ComparePanel'
import { M22 } from './M22Programme'
// O10Bascules (Quoi de neuf) retiré du produit le 21/08/2026 (DORMANT) — plus importé ici ; le
// composant reste exporté dans ./blocB (endpoint /events vivant via la cloche de notifications).
// O7Carnet (Suivi de secteur) retiré du produit le 21/08/2026 (DORMANT) — plus importé ici ; le
// composant reste exporté dans ./blocB (endpoints /carnet-secteur vivants ; le vrai suivi = la Veille).
import { O5Servitudes } from './blocB'
// M17 (Simulateur ZAN) retiré du produit le 21/08/2026 (DORMANT) — plus monté ; composant exporté au
// dépôt dans ./moteurs. Enveloppe ZAN déplacée dans Communes ; endpoints /moteurs/zan* vivants.
import { M16 } from './moteurs'
// M137-Z — outil « Communes » (fusion Marché·Comparateur·Vélocité·Rareté). O6Comparateur, O9Rarete et
// MarcheCommune ne sont plus montés ici directement : Communes les réutilise.
import { Communes } from './Communes'
import { MODULES } from './registry'
// M137-P/Q — outil PLU UNIFIÉ : le hub monte 2 voies — PluAnnuaire et ProcedureChangement (qui
// réutilise VerifProcedure + M15/simulplu).
import { Plu } from './Plu'
// M137-K : ScoringV2Module (Radar des ventes) retiré du produit (DORMANT) — plus importé/monté ;
// le composant reste au dépôt dans ./ScoringV2 (cf. son en-tête).
import { ProspectionSolaire } from './ProspectionSolaire'
import { EtudeZone } from './EtudeZone'
import { AnalyserAnnonce } from './AnalyserAnnonce'   // ANNONCE-1 — « Analyser une annonce »
import { TaxeAmenagement } from './TaxeAmenagement'
import { Gabarit } from './Gabarit'   // GABARIT-1 — outil interne (registry hidden:true, flag admin)
import PageAcquereur from './PageAcquereur'   // PAGE-ACQUEREUR-1 — page claire client (maison/terrain/vendeur)
import ERP from './ERP'   // COCORICO-3 lot 1 — outil « ERP · état des risques » (Géorisques)
import { MonSecteur } from './MonSecteur'   // SECTEUR-1 (S1) — outil « Mon secteur »
import { ScanPatrimoine } from './ScanPatrimoine'   // RETOURS-4 S7 — fusion Scan patrimoine (possède + construit)
import { ouvrirBullePermis, fermerBullePermis } from '../map/MapView'   // RETOURS-23 (pt 1) — bulle permis (ancre auto)
import { OwnerParcelles } from '../OwnerParcelles'   // RECHERCHE-2 Lot 2 — sous-panneau propriétaire → ses parcelles
import { Successions } from './Successions'   // OUTILS-MUSCLER-1 Lot A — radar patrimonial servi en outil
import { Blocs } from './Blocs'   // OUTILS-MUSCLER-3 — assiettes contiguës d'un même propriétaire PM
import { TierBadge } from './TierBadge'
import { ListPaginationFooter, PAGE_SIZE } from '../ListPagination'
import { Bouton } from '../ui/Bouton'
import { Badge } from '../ui/Badge'   // KELFONCIER-FIX-2 (Lot D) — pastille d'état de permis (vert/rouge)
import { ESPACE_SOUS_RETOUR, Retour } from '../ui/Retour'
// RECETTE-1 (H2) — Chevron retiré : le bloc proximité n'est plus un accordéon.
import { Chip } from '../ui/Chip'
import { Select } from '../ui/Select'   // U3 (RECETTE-OUTILS-4) — menu déroulant partagé

/* ───────── primitives partagées (doctrine module : violet, bandeau honnête, liste→fiche) ───────── */

function Banner({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line-2 bg-mint/[0.05] px-3 py-2 text-[10.5px] leading-relaxed text-txt-mut">
      {children}
    </div>
  )
}

// RETOURS-5 T4.5 — `hoverFull` : survol PLEIN (dégradé vert, encre sombre) sur les lignes de parcelles du
// Scan patrimoine, sans changer le survol léger des autres outils qui réutilisent Row.
// RECETTE-1 R8 — `right` (pastille de palier) devient FACULTATIF : les outils ne l'affichent plus.
function Row({ idu, right, sub, fiche, hoverFull }: { idu: string; right?: React.ReactNode; sub?: string; fiche?: [string, string][]; hoverFull?: boolean }) {
  const { select, moduleFiche, setModuleFiche, module } = useApp()
  return (
    <button
      onClick={() => {
        if (fiche && module) setModuleFiche({ ...moduleFiche, [idu]: { module, lines: fiche } })
        select(idu)
      }}
      className={`flex w-full shrink-0 items-center gap-2 rounded-lg border border-line-2 bg-surface-3 px-3 py-2 text-left ${hoverFull ? 'hover-fill' : 'transition-colors duration-quick hover:border-mint/50'}`}
    >
      <div className="min-w-0 flex-1">
        <div className="font-mono text-xs text-txt-hi">{idu.slice(8, 10)} {idu.slice(10)}</div>
        {sub && <div className="truncate text-[10.5px] text-txt-mut">{sub}</div>}
      </div>
      <div className="shrink-0 text-right">{right}</div>
    </button>
  )
}

const fmt = fmtInt

/** Pousse résultats sur la carte (surlignage violet + géométries propres) — et nettoie en sortie. */
type ParDroit = Record<string, { recensees?: number } | undefined>

/** RESTES-1216 (b) — « aucune parcelle en propriété · 3 en gestion » quand la société n'a que des droits
 *  autres que la propriété ; null si elle n'a rien du tout (message « aucune parcelle » d'origine). */
export function phraseSansPropriete(pd: ParDroit | undefined | null): string | null {
  const g = pd?.gestion?.recensees ?? 0
  const a = pd?.autres?.recensees ?? 0
  if (g + a === 0) return null
  const morceaux = ['aucune parcelle en propriété']
  if (g > 0) morceaux.push(`${g.toLocaleString('fr-FR')} en gestion`)
  if (a > 0) morceaux.push(`${a.toLocaleString('fr-FR')} avec un autre droit`)
  return morceaux.join(' · ')
}

export function useModuleMap(idus: string[], extra: unknown | null, deps: unknown[]) {
  const setModuleMap = useApp((s) => s.setModuleMap)
  useEffect(() => {
    setModuleMap({ idus, extra })
    return () => setModuleMap({ idus: [], extra: null })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

const featureCollection = (features: unknown[]) => ({ type: 'FeatureCollection', features })

/** RETOURS-18 X1 — barre repliable d'accordéon (panneau Permis, un seul bloc ouvert à la fois). Même
 *  geste que les tiroirs de l'app : en-tête cliquable (titre + résumé quand replié + `ChevronSection`),
 *  corps sous filet. Clavier : Entrée/Espace ouvrent (bouton natif) ; Échap referme. `grow` → le corps
 *  prend la hauteur restante et défile seul (verticalement, jamais horizontalement) — c'est la liste des
 *  permis ; sinon hauteur naturelle. Survol conforme (`.hover-fill` : aplat vert, encre sombre). */
function BlocAccordeon({ id, titre, resume, open, onOpen, onClose, grow, children }: {
  id: string; titre: string; resume?: React.ReactNode; open: boolean
  onOpen: () => void; onClose: () => void; grow?: boolean; children: React.ReactNode
}) {
  return (
    <div data-permis-bloc={id}
      className={`flex flex-col overflow-hidden rounded-lg border border-line-2 ${open && grow ? 'min-h-0 flex-1' : 'shrink-0'}`}>
      <button data-permis-bloc-toggle={id} aria-expanded={open}
        onClick={() => (open ? onClose() : onOpen())}
        onKeyDown={(e) => { if (e.key === 'Escape' && open) { e.stopPropagation(); onClose() } }}
        className="hover-fill group flex w-full shrink-0 items-center gap-2 rounded-lg px-3 py-2 text-left">
        <span className="shrink-0 text-[12px] font-medium text-txt">{titre}</span>
        {!open && resume != null && <span className="min-w-0 flex-1 truncate text-[11px] text-txt-dim">{resume}</span>}
        <span className="ml-auto shrink-0"><ChevronSection open={open} /></span>
      </button>
      {open && (
        <div className={grow
          ? 'flex min-h-0 flex-1 flex-col overflow-hidden border-t border-line-2'
          : 'flex flex-col gap-2 border-t border-line-2 px-2 py-2'}>
          {children}
        </div>
      )}
    </div>
  )
}

/** Bouton « voir plus » — plafond levé, chargement paginé (offset) sans dump complet. */
function MoreButton({ q, loaded, total }: { q: { hasNextPage: boolean; isFetchingNextPage: boolean; fetchNextPage: () => void }; loaded: number; total?: number }) {
  if (!q.hasNextPage) return null
  return (
    <Bouton niveau="secondaire" ton="vert" data-more onClick={() => q.fetchNextPage()} disabled={q.isFetchingNextPage}
      className="mt-1 min-h-8 shrink-0">
      {q.isFetchingNextPage ? <Chargement variant="inline" /> : total != null ? `Voir plus — ${fmt(loaded)} / ${fmt(total)} chargés` : `Voir plus — ${fmt(loaded)} chargés`}
    </Bouton>
  )
}

/** M15-G — sélecteur de périmètre EXPLICITE : l'outil n'hérite plus du filtre commune global.
 *  `noteFiltre` (défaut vrai) affiche la mention « choisi ici — pas hérité du filtre global » ;
 *  Successions à venir la masque (OUTILS-MUSCLER-1B pt 5) — le comportement du filtre est inchangé. */
export function CommuneScope({ commune, onChange, noteFiltre = true }: { commune: string | null; onChange: (c: string | null) => void; noteFiltre?: boolean }) {
  const communes = useQuery({ queryKey: ['communes'], queryFn: getCommunes })
  return (
    <label className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-txt-mut">
      Périmètre
      {/* U3 (RECETTE-OUTILS-4) — composant partagé `ui/Select` (chevron charte à 16 px, pr suffisant). */}
      <Select data-commune-scope value={commune ?? ''} onChange={(e) => onChange(e.target.value || null)}
        className="rounded border border-line-2 bg-surface-3 pl-1.5 py-0.5 text-txt focus:outline-none">
        <option value="">Toute l'île</option>
        {(communes.data ?? []).map((c) => <option key={c.commune} value={c.commune}>{c.commune}</option>)}
      </Select>
      {noteFiltre && <span className="text-[10px] text-txt-dim">choisi ici — pas hérité du filtre global</span>}
    </label>
  )
}

/* M129-C (Vic 19/08/2026) : M01 — Division retiré du produit (dormant) — code backend au dépôt. */

/* ───────────────────────────── M02 — PATRIMOINE ───────────────────────────── */

// Exporté pour test (SCAN — le retrait de l'action courrier est le cœur du mandat).
// RETOURS-4 S7 — « Ce qu'ils POSSÈDENT », onglet 1 de la fusion Scan patrimoine. En mode `embedded`, la
// barre de recherche interne DISPARAÎT (la fusion en fournit une seule, partagée) et le propriétaire vient
// de `sirenProp` ; le pont « Voir ses opérations » devient une BASCULE D'ONGLET (`onVoirOperations`).
export function M02({ embedded, sirenProp }: { embedded?: boolean; sirenProp?: string | null } = {}) {
  const { m02Prefill, setM02Prefill } = useApp()
  // RETOURS-3 R4.3 — pont Scan patrimoine → Veille promoteurs (« Voir ses opérations », même SIREN).
  const setVeilleFocusSiren = useApp((s) => s.setVeilleFocusSiren)
  const setModule = useApp((s) => s.setModule)
  // KELFONCIER-FIX-2 (Lot B) — les ponts Courrier (setCourrierPrefillIdus) et Comparer (addToCompare/
  // openCompare), le fil de retour (pushOutilRetour) et la sélection multiple (`sel`) ne servaient
  // qu'aux deux actions retirées du Scan patrimoine → supprimés ici. Ils restent portés par les
  // outils qui en ont besoin (Courrier, Comparateur), ailleurs dans le produit.
  const [sirenState, setSiren] = useState<string | null>(null)
  // RETOURS-12 O5 — le bandeau (nom + 3 chiffres + détail) est REPLIABLE en accordéon pour laisser
  // toute la place à la liste des parcelles (bug : la liste ne s'ouvrait pas, noyée sous le bandeau).
  const [bandeauReplie, setBandeauReplie] = useState(false)
  const siren = embedded ? (sirenProp ?? null) : sirenState
  useEffect(() => { setBandeauReplie(false) }, [siren])   // nouveau propriétaire → bandeau déplié
  useEffect(() => {
    // en mode embarqué, le SIREN vient de la fusion (sirenProp) — on ne consomme pas m02Prefill (pas de course).
    if (!embedded && m02Prefill) { setSiren(m02Prefill); setM02Prefill(null) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [m02Prefill, embedded])
  // RETOURS-11 (T4) — la LISTE du patrimoine est paginée par 200 (« Voir plus »), plus jamais tronquée
  // muettement. L'endpoint sert des pages (limit/offset) : la page 0 porte aussi les agrégats (`d`).
  const M02_PAGE = 200
  const pat = useInfiniteQuery({
    queryKey: ['m02-liste', siren],
    queryFn: ({ pageParam }) => modPatrimoine(siren!, M02_PAGE, pageParam as number),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last as Record<string, any>)['tronquee'] ? pages.length * M02_PAGE : undefined,
    enabled: !!siren,
  })
  // OUTILS-P1-1 LOT3 (pt 10) — « voir plus » des blocs contigus : la page 0 sert les 12 premiers ; au clic
  // on relève le plafond (`blocs_limit`) et un fetch LAZY (enabled seulement > 12) rapporte le reste.
  const [blocsLimit, setBlocsLimit] = useState(12)
  useEffect(() => { setBlocsLimit(12) }, [siren])   // nouveau propriétaire → replie
  const blocsPlus = useQuery({
    queryKey: ['m02-blocs', siren, blocsLimit],
    queryFn: () => modPatrimoine(siren!, 1, 0, blocsLimit),
    enabled: !!siren && blocsLimit > 12,
  })
  const pages = (pat.data?.pages ?? []) as Record<string, any>[]
  const d = pages[0]  // page 0 = agrégats (nom, n_parcelles, n_actionnables, sdp…) + 1re tranche d'items
  const items = pages.flatMap((p) => (p['items'] ?? []) as Record<string, any>[])
  const total = (d?.['n_parcelles'] as number) ?? 0
  useModuleMap(items.map((i) => i['idu'] as string), null, [pat.dataUpdatedAt])
  return (
    <>
      {/* RECHERCHE-2 Lot 2 (décision Vic) — la barre de recherche INTERNE de M02 (SIREN/nom, avec son
          typeahead maison) est RETIRÉE : c'était un doublon de l'outil Scan patrimoine (ParcelInput,
          4 familles) et elle était MORTE en production (le menu « patrimoine » rend ScanPatrimoine, qui
          embarque M02 SANS cette barre). M02 ne se pilote plus que par SIREN (fusion embarquée, ou pont
          m02Prefill). Sans SIREN → le message d'invite ci-dessous (la recherche vit dans la barre du haut). */}
      {/* PDF-RETOUCHES-1 (n° 14) — l'oiseau pendant la lecture du patrimoine (13 s d'écran vide sur CBO). */}
      {siren && pat.isLoading && <Chargement variant="bloc" label="Lecture du patrimoine…" />}
      {!siren && <p className="text-[11px] leading-snug text-txt-dim">Cherchez un propriétaire (nom, SIREN/SIRET, IDU ou adresse) dans la barre du haut pour voir ce qu'il possède.</p>}
      {/* OUTILS-FIX-3 B2 — donnée réellement vide : on le DIT, au lieu d'aligner trois zéros (0 parcelle ·
          0 actionnable · 0 m² SDP) doublés d'un encart d'interprétation. Le SIREN est bien résolu (le
          pont/la recherche a rendu un résultat), l'entreprise ne détient simplement rien à La Réunion —
          cas fréquent d'un pétitionnaire de permis basé hors de l'île (constat Vic, SIREN 392801130). */}
      {/* RESTES-1216 (b) — aucune parcelle EN PROPRIÉTÉ mais des parcelles en gestion / autres droits :
          on le DIT (« aucune parcelle en propriété · 3 en gestion »), plus jamais « aucune parcelle ». */}
      {d && (d['n_parcelles'] as number) === 0 && phraseSansPropriete(d['par_droit'] as ParDroit | undefined) && (
        <div data-m02-gestion-seule className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px] leading-snug text-txt-mut">
          {d['nom'] ? <b className="text-txt">{d['nom'] as string}</b> : <>Cette entreprise (<span className="font-mono">{d['siren'] as string}</span>)</>}
          {' : '}<b>{phraseSansPropriete(d['par_droit'] as ParDroit | undefined)}</b> à La Réunion dans les fichiers
          fonciers (DGFiP). Gérer ou administrer une parcelle (mandat, syndic…) n'en fait pas le propriétaire.
        </div>
      )}
      {d && (d['n_parcelles'] as number) === 0 && !phraseSansPropriete(d['par_droit'] as ParDroit | undefined) && (
        <div data-m02-aucune-parcelle className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px] leading-snug text-txt-mut">
          {d['nom'] ? <b className="text-txt">{d['nom'] as string}</b> : <>Cette entreprise (<span className="font-mono">{d['siren'] as string}</span>)</>}
          {' '}ne détient <b>aucune parcelle à La Réunion</b> dans les fichiers fonciers (DGFiP). Ces fichiers
          ne recensent que les personnes morales détentrices de foncier sur l'île — une société qui n'y possède
          rien n'y figure pas.
        </div>
      )}
      {d && (d['n_parcelles'] as number) > 0 && (
        <>
          {/* RECETTE-OUTILS-2 (R19) — millésime MAJIC et « Dépôt de comptes » ne sont PLUS des lignes en
              tête (elles poussaient la liste des parcelles hors champ) : regroupées EN PIED de l'accordéon
              « Chiffres clés » (fermé par défaut), plus bas. */}
          {/* SCAN-FIX-1 (bloquant 5) — FAIT DATÉ, jamais une interprétation sur une absence locale. L'avis
              BODACC porte SA DATE et SA NATURE (ouverture vs clôture) : une procédure CLÔTURÉE ne se montre
              plus comme un risque en cours (ton neutre), une procédure ouverte garde l'alerte. Le signal
              « aucun dirigeant au registre INPI → succession/sommeil » est RETIRÉ (reposait sur une absence
              dans la base locale, mis en défaut par le contre-audit). */}
          {/* CORRECTION-5 — état de la société en EN-TÊTE (point unique societe_etat) : « société radiée le … ». */}
          {(d['societe_etat'] as { libelle?: string } | null)?.libelle && (
            <div data-m02-societe-etat className="rounded-lg border border-st-creuser/40 bg-st-creuser/10 px-3 py-2 text-[11px] font-medium text-st-creuser">
              {((d['societe_etat'] as { libelle: string }).libelle).replace(/^./, (c) => c.toUpperCase())}
            </div>
          )}
          {d['bodacc'] != null && (() => {
            const b = d['bodacc'] as { type_procedure?: string; date_annonce?: string }
            const cloturee = /clôtur|cloture|clôtur|fin de|radiation/i.test(b.type_procedure ?? '')
            const dte = b.date_annonce ? fmtDateNum(b.date_annonce) : null
            return (
              <div data-m02-bodacc className={`rounded-lg border px-3 py-2 text-[11px] ${cloturee ? 'border-line-2 bg-surface-3 text-txt-mut' : 'border-st-ecartee/40 bg-st-ecartee/10 text-st-ecartee'}`}>
                ● BODACC — {b.type_procedure ?? 'procédure'}{dte ? <> · <b>{cloturee ? 'clôturée' : 'publié'} le {dte}</b></> : null}
                {cloturee && <span className="text-txt-dim"> (procédure close — fait historique)</span>}
              </div>
            )
          })()}
          {/* RECETTE-OUTILS-2 (R19) — le nom du propriétaire n'apparaît qu'UNE fois : en fusion (Scan
              patrimoine), l'encart du haut le porte déjà → on NE le répète plus ici. Hors fusion (M02
              seul, dormant), on le garde. */}
          {!embedded && <div className="truncate text-xs font-medium text-txt-hi">{d['nom'] as string}</div>}
          {/* RECETTE-OUTILS-1 (point 12) — les 4 grands chiffres passent dans un accordéon FERMÉ par
              défaut, pour laisser la place à la liste des parcelles (qui défile) — fini « AD 0548 » coupé. */}
          <details data-m02-chiffres className="group rounded-lg border border-line-2 bg-surface-2">
            <summary className="flex cursor-pointer list-none items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-medium text-txt-mut marker:hidden hover:text-mint">
              <span aria-hidden className="inline-block w-3 text-mint transition-transform duration-quick group-open:rotate-90">▸</span>
              Chiffres clés
              {/* OUTILS-P1-1 LOT3 (pt 8) — résumé replié : « N parcelles » (le détail Recensées/Rattachées/Visibles est dans le tableau dessous). */}
              <span className="ml-auto font-normal text-txt-dim">{fmt((d['n_recensees'] ?? d['n_parcelles']) as number)} parcelles · {fmtM2(d['surface_totale_m2'] as number | null)}</span>
            </summary>
            {/* OUTILS-P1-1 (pt 7) — TROIS comptes sur des ensembles DISTINCTS : Recensées (fichiers
                fonciers DGFiP) ≥ Rattachées au cadastre (ont une géométrie) ≥ Visibles selon les filtres
                (ce que la carte peint ici). L'écart recensées↔rattachées est ventilé juste dessous. */}
            <div className="grid grid-cols-2 gap-2 px-2.5 pb-2.5">
            {[
              { v: fmt((d['n_recensees'] ?? d['n_parcelles']) as number), lbl: 'Recensées (DGFiP)' },
              { v: fmt((d['n_rattachees'] ?? d['n_parcelles']) as number), lbl: 'Rattachées au cadastre' },
              { v: fmt((d['n_rattachees'] ?? d['n_parcelles']) as number), lbl: 'Visibles selon les filtres' },
              { v: fmtM2(d['surface_totale_m2'] as number | null), lbl: 'surface totale' },
              // OUTILS-P1-1 LOT3d (pt 3) — tuile composite (3 nombres) : plus petite + autorisée à passer
              // à la ligne, pour TENIR dans la case quel que soit le propriétaire (gros comptes SIDR &c.).
              { v: `${fmt(d['n_terrains_nus'] as number)} / ${fmt(d['n_terrains_batis'] as number)} / ${fmt(d['n_bati_non_renseigne'] as number)}`, lbl: 'nus / bâtis / bâti non renseigné', compo: true },
              { v: fmt(d['n_constructible_u_au'] as number), lbl: 'en zone U ou AU' },
            ].map((c) => (
              <div key={c.lbl} data-m02-kpi className="min-w-0 rounded-lg border border-line-2 bg-surface-3 px-2.5 py-2.5">
                <div className={`num-key tabular-nums text-mint ${'compo' in c && c.compo ? 'text-[12.5px] leading-tight break-words' : 'whitespace-nowrap text-[16px]'}`}>{c.v}</div>
                <div className="mt-0.5 text-[10px] leading-tight text-txt-mut">{c.lbl}</div>
              </div>
            ))}
            </div>
            {/* OUTILS-P1-1 (pt 7) — ventile l'écart Recensées ↔ Rattachées (jamais muet) : des parcelles
                recensées aux fichiers fonciers peuvent manquer au cadastre ingéré (donc hors carte). */}
            {d['n_recensees'] != null && d['n_rattachees'] != null && (d['n_recensees'] as number) > (d['n_rattachees'] as number) && (
              <p data-m02-ventile className="px-2.5 pb-2 text-[10px] leading-snug text-txt-dim">
                {fmt(d['n_recensees'] as number)} recensées (fichiers fonciers DGFiP), dont {fmt(d['n_rattachees'] as number)} rattachées au cadastre — {fmt((d['n_recensees'] as number) - (d['n_rattachees'] as number))} sans géométrie cadastrale (hors carte).
              </p>
            )}
            {/* CORRECTION-1 — note du runbook (BASCULE-PROD § Classement servi) : propriétaires du
                millésime servi, tier/classement encore sur la photo précédente. Servie par le point
                unique `proprietaire_servi.note_millesimes_classement` ; absente après recalcul. */}
            {d['note_classement'] != null && (
              <p data-note-classement className="px-2.5 pb-2 text-[10px] leading-snug text-amber">
                {String((d['note_classement'] as { texte: string }).texte)}
              </p>
            )}
            {/* SCAN-FIX-1 (bloquant 1, pt 7) — VENTILATION PAR DROIT DGFiP : la propriété (P/U/N), la
                gestion (G/mandat/syndic) et les autres droits (bailleur à construction, emphytéote…) sont
                DISTINGUÉES, dans les comptes comme dans la liste. Un SIREN seulement gestionnaire n'est
                plus compté « propriétaire » (contre-audit §1 : CBO gestionnaire/mandataire sur 14). */}
            {d['par_droit'] != null && (() => {
              const pd = d['par_droit'] as Record<string, { label: string; recensees: number; rattachees: number; surface_rattachee_m2: number }>
              return (
                <div data-m02-par-droit className="grid grid-cols-3 gap-2 px-2.5 pb-2">
                  {(['propriete', 'gestion', 'autres'] as const).map((k) => pd[k] && (
                    <div key={k} data-m02-droit={k} className="min-w-0 rounded-lg border border-line-2 bg-surface-3 px-2 py-1.5">
                      <div className="num-key tabular-nums text-[15px] text-mint">{fmt(pd[k].recensees)}</div>
                      <div className="mt-0.5 text-[10px] leading-tight text-txt-mut">{pd[k].label}</div>
                      <div className="mt-0.5 text-[9.5px] leading-tight text-txt-dim">{fmtM2(pd[k].surface_rattachee_m2)} rattachée</div>
                    </div>
                  ))}
                </div>
              )
            })()}
            {/* RECETTE-OUTILS-2 (R19) — EN PIED de l'accordéon : les trois lignes de contexte (nature de
                la donnée, millésime des fichiers fonciers, dépôt de comptes) autrefois en tête, qui
                mangeaient la hauteur de la liste. Repliées par défaut avec les chiffres. */}
            <div className="flex flex-col gap-1 border-t border-line px-2.5 pb-2.5 pt-2 text-[10px] leading-snug text-txt-dim">
              {/* RETOUCHES-1129 (F, n° 29) — UNE ligne : le périmètre (ce SIREN seul, SCAN-FIX-1 pt 7), le millésime
                  DGFiP et le dernier dépôt de comptes (fait daté, SCAN-FIX-1 bloquant 5) restent dits. La phrase
                  « ce qu'il possède, pas ce qu'il construit » est portée par les onglets Possession / Construction. */}
              <p data-m02-perimetre>
                {d['perimetre'] != null && <>{_cap1(String((d['perimetre'] as { libelle?: string }).libelle ?? 'ce SIREN seul — filiales non comprises')).replace(' — ', ', ')}</>}
                {d['millesime_majic'] && <span data-m02-millesime> · DGFiP {String(d['millesime_majic'])}</span>}
                {d['depot_comptes'] != null && <span data-m02-depot> · {(() => {
                  const dc = d['depot_comptes'] as { annee: number | null; depuis_ans: number | null; parution?: string | null }
                  const pub = dc.parution ? fmtDateNum(dc.parution) : null
                  if (dc.annee == null && !pub) return 'aucun dépôt de comptes publié'
                  return `comptes ${dc.annee ?? '—'}${pub ? ` publiés le ${pub}` : ''}`
                })()}</span>}
              </p>
            </div>
          </details>
          {/* RETOURS-15 C9 — pont Blocs fonciers : les GROUPES de parcelles contiguës du propriétaire
              (même moteur que l'outil Blocs, table parcel_blocs). Ligne « Blocs contigus : N » + les
              groupes cliquables (→ fiche de leur parcelle représentative). */}
          {(() => {
            // OUTILS-P1-1 LOT3 (pt 10) — source = le fetch « voir plus » dès qu'on a relevé le plafond, sinon la page 0.
            const bc = ((blocsLimit > 12 && blocsPlus.data ? (blocsPlus.data as Record<string, any>)['blocs_contigus'] : d['blocs_contigus'])) as { n: number; affiches?: number; items: { bloc_id: number; n_parcelles: number; surface_m2: number; communes: string[]; sdp_residuelle_m2: number; idu_repr: string | null }[] } | undefined
            if (!bc || bc.n === 0) return null
            // RECETTE-1 (H4, Vic) — le bloc « Blocs contigus » se REPLIE (disparaît) quand la liste des
            // parcelles s'ouvre (fusion ScanPatrimoine, bandeau replié) : il reprend sa place au retour.
            if (embedded && bandeauReplie) return null
            // OUT-SCAN-006 — la liste des blocs est plafonnée : on DIT « N affichés sur M » plutôt
            // qu'une troncature silencieuse (`affiches` servi par le back).
            const bcAff = bc.affiches ?? bc.items.length
            return (
              <div data-m02-blocs className="rounded-lg border border-line-2 bg-surface-2 px-2.5 py-1.5">
                <div className="text-[11px] font-medium text-txt-mut">Blocs contigus : <b className="text-txt">{fmt(bc.n)}</b>{bcAff < bc.n ? <span className="text-txt-dim"> · {fmt(bcAff)} affichés</span> : null}</div>
                <div className="mt-1 flex flex-col gap-0.5">
                  {bc.items.map((bl) => (
                    <button key={bl.bloc_id} data-m02-bloc
                      onClick={() => bl.idu_repr && useApp.getState().focusParcelle(bl.idu_repr, { fiche: true })}
                      className="hover-fill flex items-baseline justify-between gap-2 rounded px-1.5 py-0.5 text-left text-[10.5px] text-txt-mut transition-colors duration-quick">
                      {/* OUTILS-P1-1 LOT3 (pt 9) — surface du bloc en ha dès 1 ha (fmtM2), comme le total. */}
                      <span><b className="text-txt">{fmt(bl.n_parcelles)}</b> parcelles · {(bl.communes ?? []).join(', ')}</span>
                      <span className="tnum shrink-0 text-txt-dim">{fmtM2(bl.surface_m2)}</span>
                    </button>
                  ))}
                </div>
                {/* OUTILS-P1-1 LOT3b (pt 6) — pied au FORMAT COMMUN de l'app (ListPaginationFooter) :
                    « N / M affichées · Voir 200 de plus » (par paquets de PAGE_SIZE), au lieu d'un bouton
                    « Voir plus » ad hoc. Le plafond serveur `blocs_limit` grandit d'un paquet à chaque clic. */}
                {bcAff < bc.n && (
                  <ListPaginationFooter shown={bcAff} total={bc.n} step={PAGE_SIZE} uniteAccord="affichés"
                    onMore={() => setBlocsLimit((l) => Math.min(l + PAGE_SIZE, 500))}>
                    {blocsPlus.isFetching && <Chargement variant="inline" delai={0} />}
                  </ListPaginationFooter>
                )}
              </div>
            )
          })()}
          {/* RETOURS-12 O5 — en fusion (ScanPatrimoine), « Voir ses parcelles → » REPLIE le bandeau pour
              ouvrir la liste (les opérations restent dans l'onglet « Construction »). Hors fusion (M02
              seul), le pont historique « Voir ses opérations → » vers Veille promoteurs est conservé. */}
          {d['siren'] != null && (embedded ? (
            !bandeauReplie && (
              /* RECETTE-1 (H4, Vic) — vrai bouton PLEINE LARGEUR (primaire), marge standard. */
              <Bouton niveau="primaire" ton="vert" data-scan-voir-parcelles onClick={() => setBandeauReplie(true)} className="mt-1 min-h-9 w-full">
                Voir ses parcelles →</Bouton>
            )
          ) : (
            <Bouton niveau="secondaire" ton="vert" data-m02-operations
              onClick={() => { const s = String(d['siren']); setVeilleFocusSiren(s); setModule('veille-promoteurs') }}
              className="w-full">
              Voir ses opérations →</Bouton>
          ))}
          {/* liste — RETOURS-5 T4.5 : lignes en survol plein (hoverFull).
              RETOURS-13 R18 — en fusion, UN SEUL ÉTAT à la fois : au chargement la liste est
              REPLIÉE (bandeau déplié + bouton « Voir ses parcelles → ») ; le clic replie le
              bandeau ET ouvre la liste. Plus de doublon bouton + liste déjà affichée. */}
          {(!embedded || bandeauReplie) && (<>
          {/* KELFONCIER-FIX-2 (Lot B) — les deux actions « ✉ Préparer les courriers » et « Comparer »
              sont RETIRÉES du Scan patrimoine (l'outil observe, il ne démarche pas). La sélection
              multiple (cases) ne servait QU'à ces deux ponts → retirée aussi (plus de case morte).
              Les composants (Courrier, Comparateur) et leurs endpoints restent, joignables ailleurs. */}
          <div className="flex min-h-0 flex-1 flex-col gap-1.5 overflow-y-auto">
            {items.map((i) => {
              const idu = i['idu'] as string
              return (
              <div key={idu} className="min-w-0">
                {/* RECETTE-1 R8 — pastille de palier (scoring q_v14) retirée du Scan patrimoine. */}
                {/* KELFONCIER-FIX-1 (Lot H) — « occupé par N établissements » (SIRENE rattaché par
                    l'adresse BAN, même source que la fiche §3). Silencieux si 0. */}
                <Row idu={idu} hoverFull
                  sub={`${i['commune']} · ${fmt(i['surface_m2'] as number)} m² · SDP ${fmt(i['sdp'] as number)}`
                    + (Number(i['n_etablissements']) > 0 ? ` · occupé par ${fmt(i['n_etablissements'] as number)} établissement${Number(i['n_etablissements']) > 1 ? 's' : ''}` : '')
                    /* SCAN-FIX-1 (bloquant 1) — droit DGFiP affiché par parcelle quand ce n'est PAS la propriété
                       simple (P) : « gérant/mandataire », « bailleur à construction »… → la liste distingue. */
                    + (i['droit_code'] && i['droit_code'] !== 'P' ? ` · ${String(i['droit_label'] || i['droit_code'])}` : '')}
                  fiche={[['Propriétaire', String(d['nom'])], ['SIREN', String(d['siren'])],
                    ['Patrimoine', `${d['n_parcelles']} parcelles · SDP restante ${fmt(d['sdp_residuelle_m2'] as number)} m²`]]} />
              </div>
            )})}
          </div>
          {/* RETOURS-11 T4 — pied de liste PARTAGÉ (SOCLE) : compteur exact « n / total affichées » +
              « Voir 200 de plus » (jamais de dump, jamais de « Tout charger »). Trié par probabilité. */}
          <div className="shrink-0">
            {/* RECETTE-OUTILS-2 (R19) — « · triées par probabilité » remonte SUR la ligne du compteur
                (`countSuffix`), plus en dessous. Le « chargement… » reste en action additionnelle. */}
            <ListPaginationFooter shown={items.length} total={total} step={M02_PAGE}
              onMore={() => pat.fetchNextPage()}
              countSuffix={<span className="text-txt-off"> · triées par probabilité</span>}>
              {pat.isFetchingNextPage && <Chargement variant="inline" delai={0} />}
            </ListPaginationFooter>
          </div>
          </>)}
        </>
      )}
    </>
  )
}

/* ───────────────────────────── M03 — RADAR PERMIS ───────────────────────────── */

// RETOURS-15 U3 — règle d'ordre : la case « Tout » / « Tous » est TOUJOURS la dernière à droite.
const NATURES = [['PC', 'PC'], ['DP', 'DP'], ['PA', 'PA'], ['PD', 'PD'], ['', 'Tout']] as const

// CONTENU de la fiche permis — PARTAGÉ entre la modale (bloc « permis à proximité » de la fiche
// parcelle) et le PANNEAU DE DROITE (outil Permis, RETOURS-23 pt 7). Ne porte QUE le contenu ; chaque
// hôte fournit sa coque (modale centrée OU panneau latéral) et son `onClose`.
function PermitFicheCorps({ permitId, nature, onClose }: { permitId: string; nature?: string; onClose: () => void }) {
  const [choix, setChoix] = useState<string>()
  const typeActe = nature ?? choix
  const q = useQuery({ queryKey: ['permis-fiche', permitId, typeActe], queryFn: () => modPermisFiche(permitId, typeActe) })
  const d = q.data as Record<string, any> | undefined
  const select = useApp((s) => s.select)      // « Voir la parcelle » ouvre la fiche parcelle
  // OUTILS-FIX-2 A4 — pont Permis → Scan patrimoine (SIREN du porteur → m02Prefill, consommé par ScanPatrimoine).
  const setModule = useApp((s) => s.setModule)
  const setM02Prefill = useApp((s) => s.setM02Prefill)
  const pushOutilRetour = useApp((s) => s.pushOutilRetour)   // OUTILS-FIX-3 Lot D — fil de retour
  // géom du permis (centroïde parcelle) : présente ssi géocodé ; sinon on ne peut pas localiser.
  const geom = d?.['geom'] as { coordinates?: [number, number] } | null | undefined
  const parcelles = (d?.parcelles ?? []) as string[]
  const voirParcelle = (idu: string) => { select(idu); onClose() }
  const F = ({ label, value }: { label: string; value: React.ReactNode }) =>
    value == null || value === '' ? null : (
      <div className="flex justify-between gap-3 border-b border-line py-1.5 text-[11px]">
        <span className="text-txt-dim">{label}</span>
        <span className="text-right text-txt">{value}</span>
      </div>
    )
  return (
    <>
      {q.isLoading && <Squelette lignes={5} />}
      {/* audit-promesses — un permis INTROUVABLE (404) dit clairement pourquoi (avant : fiche vide). */}
      {q.isError && (
        <div data-permis-introuvable className="flex flex-col gap-2">
          <div className="flex items-start justify-between gap-2">
            <div className="font-display text-sm font-bold text-txt-hi">Permis introuvable</div>
            <button onClick={onClose} aria-label="Fermer" className="flex h-7 w-7 items-center justify-center rounded-full border border-line-2 text-[11px] text-txt-mut transition-colors duration-quick hover:text-txt">✕</button>
          </div>
          <p className="rounded-lg border border-st-creuser/40 bg-st-creuser/10 px-3 py-2 text-[11px] leading-snug text-st-creuser">
            Aucun permis <span className="font-mono">{permitId}</span> dans la base SITADEL (dép. 974).
            Vérifiez le numéro (référence exacte de l'autorisation) — la base couvre 2013 à aujourd'hui.
          </p>
        </div>
      )}
      {d?.choix && <div>
        <p>Choisir une autorisation · {permitId}</p>
        {d.choix.map((acte: { nature: string; date: string; parcelles: string[] }) => (
          <button key={acte.nature} onClick={() => setChoix(acte.nature)} className="block py-2 text-mint">
            {acte.nature} · {fmtDateNum(acte.date)} · {acte.parcelles.join(', ')}
          </button>
        ))}
      </div>}
      {d && !d.choix && (
        <>
          <div className="mb-2 flex items-start justify-between gap-2">
            <div>
              <div className="font-display text-sm font-bold text-txt-hi">{d['nature_libelle']}</div>
              <div className="font-mono text-[11px] text-txt-mut">{d['permit_id']} · {d['commune']}</div>
            </div>
            <button onClick={onClose} aria-label="Fermer" className="flex h-7 w-7 items-center justify-center rounded-full border border-line-2 text-[11px] text-txt-mut transition-colors duration-quick hover:text-txt">✕</button>
          </div>
          {/* KELFONCIER-FIX-2 (Lot D) — statut en pastille (rouge si annulé, vert sinon), même
              fonction que la fiche (etat_libelle/annule servis par /permis/{id}). */}
          <F label="Statut" value={d['statut'] ? <Badge ton={d['annule'] ? 'rouge' : 'vert'}>{String(d['statut'])}</Badge> : null} />
          {/* RETOURS-13 R30 — la DESTINATION est dite (hôtels, bureaux, commerce…) ; une position
              estimée par l'adresse (parcelle du permis disparue du cadastre) est signalée. */}
          <F label="Destination" value={d['destination_libelle']} />
          <F label="Porteur" value={d['porteur'] ?? <span className="text-txt-dim">{d['porteur_note']}</span>} />
          {d['porteur_siren'] && <F label="SIREN" value={<Siren value={String(d['porteur_siren'])} className="font-mono text-txt" />} />}
          {/* OUTILS-FIX-2 A4 — pont Scan patrimoine (porteur avec SIREN seulement ; rien pour un particulier).
              OUTILS-FIX-3 B2 — on TRONQUE à la source aux 9 chiffres du SIREN : Scan interroge
              parcelle_personne_morale.siren (9 chiffres) ; un SIRET (14) passé tel quel ne matcherait jamais
              (zéro muet). `porteur_siren` est déjà un SIREN aujourd'hui — la garde couvre le jour où la
              source SITADEL n'exposerait qu'un SIRET. */}
          {d['porteur_siren'] && (
            <Bouton niveau="secondaire" ton="vert" data-permis-scan-patrimoine
              onClick={() => { setM02Prefill(String(d['porteur_siren']).replace(/\D/g, '').slice(0, 9)); setModule('patrimoine'); onClose(); pushOutilRetour({ module: 'permis', label: 'Permis', restore: { permitToOpen: { id: permitId, nature: typeActe } } }) }}
              className="mt-1.5 w-full">
              Scan patrimoine du porteur →</Bouton>
          )}
          {/* OUTIL-PERMIS-FIX-1 (LOT 4) — le champ est alimenté par NB_LGT_TOT_CREES (logements créés),
              pas des « lots » (un lot ≠ un logement). Le libellé dit ce qui est mesuré. */}
          <F label="Logements créés" value={d['nb_lots']} />
          {surfacesPermis(d).map(s => <F key={s.label} label={s.label} value={s.valeur} />)}
          <F label="Adresse des travaux" value={adressePermis(d.adresse)} />
          {d['geoloc_note'] && <p className="mt-1 text-[10px] leading-snug text-txt-dim">Position : {String(d['geoloc_note'])}.</p>}
          {/* OUTILS-P1-1 LOT3b (pt 1) — dates au format FR JJ/MM/AAAA (jamais AAAA-MM-JJ à l'écran). */}
          <F label="Date de dépôt" value={d['date_depot'] ? fmtDateNum(d['date_depot'] as string) : null} />
          <F label="Date d'autorisation" value={d['date_autorisation'] ? fmtDateNum(d['date_autorisation'] as string) : null} />
          {/* DONNEES-6/7 — dates JAMAIS réordonnées : dépôt après autorisation = incohérence du
              producteur SDES/Dido, qualifiée par l'écart (au-delà d'1 mois = modificatif/transféré
              probable). Le délai d'instruction reste non servi. Voir lib/permis.ts. */}
          {(() => {
            const note = (d['note_incoherence'] as string | null) ?? null   // FRONT-CHIFFRES-2 (F32) — servie
            return note ? <p className="mt-1 text-[10px] leading-snug text-st-ecartee">{note} — délai d'instruction non calculé.</p> : null
          })()}
          <F label="Achèvement (DAACT)" value={d['date_achevement'] ? fmtDateNum(d['date_achevement'] as string) : null} />
          {/* OUTIL-PERMIS-FIX-8 (LOT 2) — AUCUNE durée d'instruction : le délai n'a jamais été mesuré
              (dépôt connu à l'année). Les deux dates ci-dessus suffisent, sans calcul entre elles. */}
          {parcelles.map(idu => <Bouton key={idu} niveau="secondaire" ton="vert" data-permis-localiser
            onClick={() => voirParcelle(idu)} className="mt-1 w-full">
            Voir la parcelle {iduCourt(idu)}
          </Bouton>)}
          {!geom?.coordinates && (
            <div data-permis-nongeocode className="mt-3 rounded-lg border border-st-creuser/40 bg-st-creuser/10 px-3 py-2 text-[11px] leading-snug text-st-creuser">
              <b>Permis non géocodé</b> — son adresse n'a pas pu être rattachée à une parcelle du
              cadastre, il ne peut pas être localisé sur la carte.
            </div>
          )}
          <p className="mt-2 text-[10px] text-txt-dim">{d['source']}</p>
        </>
      )}
    </>
  )
}

/** Fiche permis en MODALE — bloc « permis à proximité » de la fiche parcelle (PermitsProximityBlock). */
export function PermitDrawer({ permitId, nature, onClose }: { permitId: string; nature?: string; onClose: () => void }) {
  // FIX-NU3-2 (M-A04) — rôle dialog + piège focus + Échap.
  const drawerRef = useRef<HTMLDivElement | null>(null)
  usePiegeFocus(true, drawerRef, onClose)
  return (
    <div data-permis-drawer className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 sm:items-center" onClick={onClose}>
      <div ref={drawerRef} role="dialog" aria-modal="true" aria-label="Fiche du permis"
        className="max-h-[80vh] w-full max-w-md overflow-y-auto rounded-t-2xl border border-mint/40 bg-surface-1 p-4 shadow-elev-3 sm:rounded-2xl"
        onClick={(e) => e.stopPropagation()}>
        <PermitFicheCorps permitId={permitId} nature={nature} onClose={onClose} />
      </div>
    </div>
  )
}

// §3 (23/08/2026) — outil « PERMIS » UNIFIÉ : fusion de « Radar permis » (M03) et « Permis au point
// mort » (M04). Le radar est l'ENTRÉE (tous les permis Sitadel, points cliquables + fiche) ; « Au point
// mort » est un FILTRE qui ne garde que les PC anciens sans achèvement — désormais rendus en POINTS
// CLIQUABLES (comme le radar), plus en surlignage de parcelle. Les DEUX clés internes vivent : `promesses`
// ouvre l'outil avec le filtre déjà actif (deep-link/copilote/QA inchangés, aucun 404).
// Exporté pour test (double entrée + lignes enrichies + survol = cœur du mandat PERMIS).
// RETOURS-11 O17 — sélecteur de commune de l'outil Permis, alimenté par la liste réelle des communes
// servies. Écrit le filtre commune GLOBAL (`setCommune`) — le même que lisent déjà `modPermis` /
// `modPromesses` via `cq()` : un seul état, aucune divergence liste/carte.
function CommunePermisSelect({ value, onChange }: { value: string | null; onChange: (c: string | null) => void }) {
  const communes = useQuery({ queryKey: ['permis-communes'], queryFn: modPermisCommunes, staleTime: 300_000 })
  return (
    <>
    <Select data-permis-commune value={value ?? ''} onChange={(e) => onChange(e.target.value || null)}
      wrapClassName="w-full"
      className="w-full rounded-lg border border-line-2 bg-surface-3 pl-2 py-1 text-[11px] text-txt focus:outline-none">
      <option value="">{communes.isLoading ? 'Chargement des communes…' : 'Toute l\'île'}</option>
      {(communes.data ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
    </Select>
    {/* PDF-RETOUCHES-1 (n° 16) — une <option> ne peut pas porter l'oiseau : il s'affiche sous la liste. */}
    {communes.isLoading && <Chargement variant="inline" label="Chargement des communes…" className="mt-1" />}
    </>
  )
}

export function M03() {
  const moduleKey = useApp((s) => s.module)
  // RETOURS-17 W2 — SEGMENT à CINQ états qui PARTITIONNENT la base (somme = total ; constat Vic 05/09 :
  // trois chips lues comme une répartition alors que deux étaient des fenêtres de temps et la 3e un total) :
  //   Tous · Récent (90 derniers jours) · Dormant (PC ancien sans achèvement) · Achevé (DAACT) · Autre.
  // `pointMort` = le Dormant (endpoint /promesses, jointure parcelle+run) ; `etatSeg` = le paramètre serveur
  // recent|acheve|autre pour les états servis par /permis. La couleur sépare la veille des opportunités.
  // RETOURS-16 (point 11) — l'outil OUVRE désormais sur « Récent » = 90 DERNIERS JOURS (et non « Tous »
  // = 240 mois, qui chargeait les ~50 000 points géocodés de toute la base → ~1,2 s + 6,5 Mo). La
  // pagination serveur (useInfiniteQuery + limit/offset, has_more) et les filtres serveur (nature,
  // commune, état) existaient déjà ; c'est la FENÊTRE PAR DÉFAUT qui chargeait tout. Ouverture < 1 s.
  const [seg, setSeg] = useState<'cours' | 'mort' | 'tous' | 'acheve' | 'autre'>(moduleKey === 'promesses' ? 'mort' : 'cours')
  const pointMort = seg === 'mort'
  // F2 (OUTILS-3) — « Tous » = tous les états SUPERPOSÉS sur la carte, chacun sa couleur (récent vert,
  // dormant corail, achevé/autre gris) — avant, tout était peint en vert (« 47 000 verts, lit 5 580 »).
  const tous = seg === 'tous'
  // OUTIL-PERMIS-FIX-1 (LOT 1) — état de cycle servi par /permis : « Récent » est DÉSORMAIS un filtre
  // serveur (etat=recent, 24 mois), plus une fenêtre 3 mois dérivée. Le dormant garde /promesses (liste
  // scorée). Résultat : le total du segment (liste) = le compteur du segment, par construction.
  const etatSeg = seg === 'cours' ? 'recent' : seg === 'acheve' ? 'acheve' : seg === 'autre' ? 'autre' : null
  // La fenêtre « récent » (24 mois) est faite par le SERVEUR (prédicat d'état) : la liste travaille sur
  // toute la profondeur (240) et l'état fait le tri — plus de fenêtre 3 mois qui désaccordait les chiffres.
  const [months, setMonths] = useState(moduleKey === 'promesses' ? 36 : 240)
  const [nature, setNature] = useState('')
  // RETOURS-23 (suite, pt 1) — la fiche permis s'ouvre en BULLE sur la carte (ancre automatique : jamais
  // coupée, cf. ouvrirBullePermis), que le clic vienne d'un point carte OU d'une ligne de liste.
  // `permisOuvert` (store) surligne la ligne correspondante. On nettoie la bulle au démontage.
  const permisOuvert = useApp((s) => s.permisOuvert)
  const setPermisOuvert = useApp((s) => s.setPermisOuvert)
  // RETOURS-18 X1 — panneau en ACCORDÉON : sous le bloc total (permanent) et le bandeau Sitadel
  // (permanent), trois blocs repliables dont UN SEUL est ouvert (Filtrer par état · Affiner · Voir les
  // permis). Ouvrir l'un referme les autres. « Filtrer par état » ouvert au départ (la liste ne s'affiche
  // plus d'emblée — constat Vic : tout ouvert d'un coup, on ne voit pas le bas).
  const [bloc, setBloc] = useState<'etat' | 'affiner' | 'liste' | null>('etat')
  // O17 (e) — « non géocodés » devient un FILTRE : tous | seuls les géocodés | seuls les non géocodés.
  const [geoFiltre, setGeoFiltre] = useState<'tous' | 'geo' | 'nongeo'>('tous')
  const zone = useApp((s) => s.zone)
  const commune = useApp((s) => s.commune)
  const setCommune = useApp((s) => s.setCommune)
  // radar-permis #2a — un clic sur un point permis de la carte (MapView) demande l'ouverture du drawer
  // via `permitToOpen` ; on le consomme puis on le remet à null (même idiome que parcelPrefill).
  const permitToOpen = useApp((s) => s.permitToOpen)
  const setPermitToOpen = useApp((s) => s.setPermitToOpen)
  const setFlyTo = useApp((s) => s.setFlyTo)
  const focusParcelle = useApp((s) => s.focusParcelle)   // RETOURS-12 O12.2 — zoom+surbrillance commun (O1)
  const select = useApp((s) => s.select)   // PERMIS-CHECK-2 pt 2 — lever une fiche stale avant de focus
  // RETOURS-23 (suite, pt 1) — ouvrir la bulle permis depuis la LISTE : on surligne la ligne, on recentre
  // la carte sur le permis (sa parcelle rattachée) et on ouvre la bulle AU CENTRE (`centre=true`, ancre
  // auto) ; MÊME bulle que le clic carte, jamais coupée.
  const [ficheSansCarte, setFicheSansCarte] = useState<{ id: string; nature?: string } | null>(null)
  const ouvrirPermisBulle = (id: string, nature?: string, parcelle?: [number, number]) => {
    const m = (window as unknown as { __labuse_map?: any }).__labuse_map
    if (m) ouvrirBullePermis(m, id, parcelle ?? m.getCenter(), !parcelle, nature)
    else setFicheSansCarte({ id, nature })
  }
  useEffect(() => {
    if (!permitToOpen) return
    if (typeof permitToOpen === 'string') ouvrirPermisBulle(permitToOpen)
    else ouvrirPermisBulle(permitToOpen.id, permitToOpen.nature)
    setPermitToOpen(null)
  }, [permitToOpen, setPermitToOpen])
  // nettoie la bulle quand on quitte l'outil Permis.
  useEffect(() => () => { fermerBullePermis(); setPermisOuvert(null) }, [])   // eslint-disable-line react-hooks/exhaustive-deps
  // la clé d'ouverture (radar `permis` vs filtre `promesses`) fixe le MODE d'entrée + la fenêtre par
  // défaut ; ensuite le toggle local est maître (un deep-link vers l'autre clé re-cale l'écran).
  // RECETTE-4 — même fenêtre que `choisirSeg` : 'tous' → 240 mois (pas 24, qui appliquait « Récent »
  // sous un chip « Tous » affiché actif).
  // RETOURS-16 (point 11) — ouverture (et re-cale par clé) sur « Récent » = 3 mois (≈ 90 jours).
  useEffect(() => { const s = moduleKey === 'promesses' ? 'mort' : 'cours'; setSeg(s); setMonths(s === 'mort' ? 36 : 240) }, [moduleKey])

  const MONTHS_RADAR = [12, 24, 48, 72, 240]   // période d'AFFINAGE (240 = toute la profondeur Sitadel)
  // OUTIL-PERMIS-FIX-3 (Point 2) — dormant : 36 = « plus de 3 ans » (plancher ET défaut). Plus de « 24 » :
  // l'affinage ne peut que RESTREINDRE les 854 (le serveur clampe de toute façon à ≥ 36).
  const MONTHS_PM = [36, 48, 60, 72]
  // OUTIL-PERMIS-FIX-1 (LOT 1) — l'état de cycle fait le tri côté SERVEUR (récent = 24 mois, dormant = 36).
  // La fenêtre `months` n'est plus qu'un AFFINAGE optionnel : par défaut 240 (toute la profondeur) pour
  // que compteur et liste d'un segment portent sur les mêmes identifiants. Dormant garde 36 (son horloge).
  const choisirSeg = (s: 'cours' | 'mort' | 'tous' | 'acheve' | 'autre') => {
    setSeg(s); setMonths(s === 'mort' ? 36 : 240)
  }

  // deux sources, une seule active à la fois (enabled) : RADAR = tous les permis ; POINT MORT = PC
  // anciens sans achèvement (l'endpoint /promesses renvoie désormais aussi la géom → des points).
  // RETOURS-11 (T4) — pagination par 200 partout (doctrine SOCLE) : plus de pages de 300/1000.
  const RADAR_PAGE = 200
  const qRadar = useInfiniteQuery({
    queryKey: ['m03', months, nature, commune, etatSeg, geoFiltre],
    queryFn: ({ pageParam }) => modPermis(months, nature || null, RADAR_PAGE, pageParam as number, etatSeg, geoFiltre),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last as Record<string, any>)['has_more'] ? pages.length * RADAR_PAGE : undefined,
    enabled: !pointMort,
  })
  const PM_PAGE = 200  // RETOURS-11 (T4) — 1re page par 200 (SOCLE) → affichage rapide ; le reste en « voir plus »
  // F2 — le `months` du point mort mesure la DORMANCE (« PC plus vieux que N mois ») : sémantique
  // INVERSE du radar (« derniers N mois »). En « Tous », le radar élargit à 240 (tout), mais le point
  // mort DOIT garder sa fenêtre de caducité (36 mois) — sinon « plus vieux que 240 mois » = 0 résultat
  // (le bug F2 : aucun point mort en « Tous »). Décoré ici, une seule source de vérité.
  const pmMonths = pointMort ? months : 36
  const qPm = useInfiniteQuery({
    queryKey: ['m04', pmMonths, commune, geoFiltre],
    queryFn: ({ pageParam }) => modPromesses(pmMonths, PM_PAGE, pageParam as number, geoFiltre),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last as Record<string, any>)['has_more'] ? pages.length * PM_PAGE : undefined,
    // OUTIL-PERMIS-FIX-1 (LOT 5) — la liste DORMANTE (lourde) ne se charge QUE sur le segment Dormant.
    // En « Tous », les dormants sont déjà dans la carte /permis (chaque point porte SON `etat_cycle`,
    // colorié corail) : ouvrir « Tous » sur l'île ne déclenche plus la liste lourde des dormants.
    enabled: pointMort,
  })
  // total point mort (COUNT ~4 s) DÉCOUPLÉ : arrive en parallèle, ne bloque pas la 1re page
  const qPmCount = useQuery({ queryKey: ['m04-count', pmMonths, commune, geoFiltre], queryFn: () => modPromessesCount(pmMonths, geoFiltre), staleTime: 60_000, enabled: pointMort })

  // OUTIL-PERMIS-FIX-1 (LOT 1) — UNE SEULE requête PARTITION sert les cinq compteurs d'entrée, chacun
  // COMPTÉ par le serveur depuis la définition UNIQUE (`permis_classe`). Plus de 4 appels + soustraction
  // pour « Autres » (constat du relecteur : le filtre « Autres » trouvait 4 880 permis de moins que son
  // compteur, parce que « Récent » comptait 3 mois et « Autres » était dérivé). Récent = 24 mois partout.
  const qEtats = useQuery({ queryKey: ['permis-etats', commune], queryFn: () => modPermisEtats(240), staleTime: 60_000 })
  const etatsN = qEtats.data?.etats
  const radarEntryTotal = etatsN?.recent
  const pmEntryTotal = etatsN?.dormant
  // RETOUCHES-1129 (C, n° 15) — mesure du bâti absente sur le serveur : le compte des dormants est INCONNU
  // (« — » + motif dans le « i »), jamais « 0 ».
  const dormantIndispo = qEtats.data?.dormant_indisponible ?? qPmCount.data?.indisponible ?? null
  const acheveEntryTotal = etatsN?.acheve
  const autreEntryTotal = etatsN?.autre
  const tousEntryTotal = qEtats.data?.total
  // OUTIL-PERMIS-FIX-1 (LOT 3/4) — permis SANS point (non géolocalisés, absents du voisinage) et ligne
  // SANS date : comptés et DITS (le relecteur : « 11 géolocalisés » ne révélait aucune des deux pertes).
  const sansPoint = (qEtats.data && qEtats.data.total != null && qEtats.data.geocodes != null)
    ? Math.max(0, qEtats.data.total - qEtats.data.geocodes) : undefined
  const sansDate = qEtats.data?.sans_date
  // OUTIL-PERMIS-FIX-2 (G2) — la DATE DE MESURE du bâti (qui fonde « aucun bâtiment détecté ») est dite
  // dans le « i » du segment Dormant ; si la couche est plus vieille que la BD TOPO, on le SIGNALE.
  const batiFr = qEtats.data?.bati_fraicheur
  const dormantDefSuffixe = batiFr?.built_at
    ? ` · bâti mesuré le ${fmtDateNum(batiFr.built_at)}${batiFr.perimee ? ' ⚠ mesure périmée (BD TOPO plus récente)' : ''}`
    : ''
  const setPermitHover = useApp((s) => s.setPermitHover)
  useEffect(() => () => setPermitHover(null), [setPermitHover])   // nettoyage au démontage

  // O17 (g) — RECHERCHE PAR PARCELLE : un IDU complet (14 car.) saisi dans la barre, OU une adresse/
  // parcelle choisie dans le suggest, interroge /modules/parcelle-permis. On distingue un IDU (14 car.)
  // d'un n° de permis Sitadel (chaîne alphanumérique plus courte) sur la longueur — un seul champ, deux sens.
  // PERMIS-CHECK-1 P2 — avant, une parcelle SANS permis ne montrait rien d'utile et une parcelle AVEC
  // permis ouvrait d'office le 1er permis (l'utilisateur ne voyait pas le compte). Désormais on affiche
  // TOUJOURS une phrase de résultat (0 / X permis) et on laisse le client cliquer les points sur la carte.
  const [parcelIdu, setParcelIdu] = useState<string | null>(null)
  // RECETTE-1 (H2) — le bloc « N permis à moins de 200 m… » n'est plus un accordéon (phrase en clair).
  // RECHERCHE-2 Lot 2 — propriétaire choisi dans la barre permis → sous-panneau de ses parcelles.
  const [permisOwner, setPermisOwner] = useState<{ siren: string; nom: string } | null>(null)
  const qParcelPermis = useQuery({ queryKey: ['parcelle-permis-search', parcelIdu],
    queryFn: () => modParcellePermis(parcelIdu!), enabled: !!parcelIdu })
  // date du millésime Sitadel servi — lue de la partition (toujours active). OUTIL-PERMIS-FIX-1 (LOT 4) :
  // c'est la « dernière autorisation intégrée » (max date Sitadel), pas aujourd'hui.

  const q = pointMort ? qPm : qRadar
  const pages = (q.data?.pages ?? []) as Record<string, any>[]
  const head = pages[0]  // radar : carte (tous géocodés) + compteurs viennent de la page 0
  const inZone = (i: Record<string, any>) => {
    if (!zone || !i['geom']) return true   // non géocodé → toujours listé
    return pointInPolygon((i['geom'] as { coordinates: [number, number] }).coordinates, zone)
  }
  // O17 (e) — filtre géocodage appliqué à la liste ET à la carte (elles restent synchrones, item i).
  const passeGeo = (i: Record<string, any>) => geoFiltre === 'tous' || (geoFiltre === 'geo' ? !!i['geom'] : !i['geom'])
  // liste = items paginés accumulés (« voir plus ») ; la ZONE dessinée filtre les géocodés
  const radarListItems = pages.flatMap((p) => (p['items'] ?? []) as Record<string, any>[]).filter(inZone).filter(passeGeo)
  const geomInZone = (i: Record<string, any>) => !zone || pointInPolygon((i['geom'] as { coordinates: [number, number] }).coordinates, zone)
  // CARTE = points cliquables. OUTIL-PERMIS-FIX-1 (LOT 5) : chaque point porte SON `etat_cycle` servi par
  // le back → la couleur est celle de l'état DU PERMIS, identique quel que soit le filtre actif (même en
  // « Tous », un achevé ancien reste gris, un dormant reste corail — plus de reclassement par date au
  // front). La liste dormante lourde ne s'ouvre plus en « Tous » : les dormants sont déjà dans cette carte.
  // O17 (d/i) — le filtre « non géocodés seuls » vide la carte ; liste et carte suivent les mêmes filtres.
  const carteRadar = (pointMort || geoFiltre === 'nongeo' ? [] : ((head?.['carte'] ?? []) as Record<string, any>[])).filter(geomInZone)
  // en segment Dormant uniquement : les points viennent de /promesses (liste scorée), marqués dormant.
  const cartePm = (pointMort && geoFiltre !== 'nongeo'
    ? (qPm.data?.pages ?? []).flatMap((p) => (p['items'] ?? []) as Record<string, any>[]).filter((i) => i['geom'])
    : []).filter(geomInZone)
  // RECETTE-1 (H2.4, Vic) — PÉRIMÈTRE : dès qu'une parcelle est saisie (parcelIdu), tout l'outil
  // travaille dans ses 200 m ; jamais deux périmètres actifs.
  const perim = !!parcelIdu
  // OUTIL-PERMIS-FIX-1 (LOT 1/3) — l'état vient du SERVEUR (`etat_cycle`), la MÊME fonction qu'à l'île :
  // le mode parcelle affiche les mêmes états (dormant compris) et les mêmes couleurs. Repli `autre`.
  const serveurEtat = (i: Record<string, any>): PermisEtat => (i['etat_cycle'] as PermisEtat) || 'autre'
  const perimClasse = serveurEtat
  const radarEtat = serveurEtat
  const _feat = (i: Record<string, any>, etat: PermisEtatCarte) => ({ type: 'Feature' as const, geometry: i['geom'],
    // RECETTE-1 (H2) — commune + précision géocodage portées à la feature → lues par la BULLE (MapView).
    properties: { kind: 'permis', etat, permit_id: i['permit_id'], nature: i['type'], label: `${i['type']} ${i['date']}`,
      commune: i['commune'] ?? null, geoloc: i['geoloc'] ?? null } })
  // PERMIS-CHECK-2 pt 1 — parcelle CIBLÉE : la carte montre EXACTEMENT les permis de la parcelle
  // (/modules/parcelle-permis, ≤ 200 m, géolocalisés), INDÉPENDAMMENT du filtre d'état — sinon la
  // phrase « X permis » comptait la proximité (tous états) mais la carte ne peignait que le radar filtré
  // (constat BZ1065 : 11 permis annoncés, 0 point car tous > 24 mois et « Récent » actif). Couleur =
  // récence PROPRE du permis (récent ≤ 24 m vert, sinon gris), jamais le segment. Ces permis portent
  // `nature` (pas `type`) → feature dédiée. Hors ciblage, la carte garde le radar/point mort habituel.
  const familleParcelle = actesParParcelle(perim ? qParcelPermis.data : undefined)
  const parcelPermisItems = familleParcelle.tous
  const featParcelle = (i: Record<string, any>) => ({ type: 'Feature' as const, geometry: i['geom'],
    // RECETTE-1 (H2.4) — couleur = ÉTAT du permis (récent/achevé/autre), comme le radar (plus recent/gris).
    properties: { kind: 'permis', etat: carteEtat(perimClasse(i)),
      permit_id: i['permit_id'], nature: i['nature'], label: `${i['nature'] ?? ''} ${i['date']}`.trim(),
      commune: i['commune'] ?? null, geoloc: i['geoloc'] ?? null } })   // RECETTE-1 (H2) — pour la bulle
  // RECETTE-1 (H2.4) — compteurs par état DANS les 200 m + filtre + liste scopés au périmètre.
  // OUTIL-PERMIS-FIX-1 (LOT 3) — le mode parcelle a DÉSORMAIS un segment Dormant (serveur `etats`).
  const perimSeg = seg === 'cours' ? 'recent' : seg === 'mort' ? 'dormant'
    : seg === 'acheve' ? 'acheve' : seg === 'autre' ? 'autre' : 'tous'
  const perimItems: Record<string, any>[] = perim
    ? parcelPermisItems.filter((i) => perimSeg === 'tous' || perimClasse(i) === perimSeg)
        .map((i) => ({ ...i, type: i['nature'] }))
    : []
  // compteurs = la partition SERVIE (comptée sur les permis dessinables), pas une reclassification front.
  const perimCounts = { tous: parcelPermisItems.length, recent: 0, dormant: 0, acheve: 0, autre: 0 }
  for (const acte of parcelPermisItems) perimCounts[perimClasse(acte)]++
  const items = perim ? perimItems : radarListItems
  // OUTIL-PERMIS-FIX-1 (LOT 3) — la BANDE des 200 m est le TAMPON RÉEL servi par le back (200 m autour de
  // la LIMITE de la parcelle, `buffer_200m`), plus un cercle autour du centroïde : pour une grande
  // parcelle, le dessin correspond DÉSORMAIS à la distance réellement mesurée (le relecteur : un point à
  // 146,6 m, correctement compté, tombait hors du cercle affiché). Le contour de la parcelle reste tracé
  // par focusParcelle. La croix de la carte de sélection revient à l'île.
  const perimBuffer = (() => {
    const g = (qParcelPermis.data as Record<string, any> | undefined)?.['buffer_200m']
    if (!perim || !g) return null
    return { type: 'Feature' as const, geometry: g, properties: { kind: 'zone-iso' } }
  })()
  useModuleMap([],
    // OUTIL-PERMIS-FIX-1 (LOT 5) — carte peinte depuis l'`etat_cycle` SERVI (même couleur par permis,
    // quel que soit le filtre). En périmètre : tampon 200 m réel + permis des 200 m colorés par état.
    featureCollection(perim
      ? [...(perimBuffer ? [perimBuffer] : []), ...perimItems.filter(i => i.geom).map(featParcelle)]
      : [...carteRadar.map((i) => _feat(i, carteEtat(radarEtat(i)))), ...cartePm.map((i) => _feat(i, 'dormant'))]),
    // O17 (i) — `geoFiltre` ; pt 1 — `parcelIdu`/données ; H2.4 — `seg` pour re-peindre le périmètre.
    [seg, pointMort, tous, qRadar.dataUpdatedAt, qPm.dataUpdatedAt, zone, geoFiltre, parcelIdu, qParcelPermis.dataUpdatedAt])
  const total = perim ? perimItems.length : pointMort ? qPmCount.data?.total : ((head?.['total'] as number) ?? 0)
  const loaded = perim ? perimItems.length : pages.flatMap((p) => (p['items'] ?? []) as unknown[]).length

  // RETOURS-18 X1 — les cinq états (Tous + 4 partition), source unique du rendu ET des résumés d'accordéon.
  // DA-FIX-4 verif (task 1) — « Tous » TOUJOURS en dernier à droite (charte 5.2 / RETOURS-15 U3).
  // RECETTE-1 (H2.4) — en périmètre, les compteurs comptent DANS les 200 m (3 classes dérivables du
  // payload : récent / achevé / autre ; « dormant » exige le non-bâti par permis, non servi ici → fondu
  // dans « autre »). Hors périmètre, les compteurs servis par la base (toute l'île / commune).
  // OUTILS-P1-1 (pt 5) — la PÉRIODE est écrite dans le libellé (« Autorisés depuis 90 jours ») ; le mot
  // jargon « Dormant » devient « Ancien permis sans achèvement déclaré ». Le libellé + sa définition se
  // lisent ensemble (« Autorisés — depuis 90 jours »). En périmètre, la fenêtre « récent » vaut 24 mois.
  // OUTILS-P1-1 LOT3 (pt 2/3) — « Récents · autorisés depuis 90 jours » (la période reste dans la
  // définition) ; l'état du cycle inactif reprend le mot du sous-titre : « Permis dormants ».
  const ETATS = (perim ? ([
    ['cours', 'Récents', 'recent', perimCounts.recent, 'autorisés depuis 24 mois'],
    ['mort', 'Permis dormants', 'dormant', perimCounts.dormant, 'PC > 3 ans, sans achèvement déclaré, aucun bâtiment détecté'],
    ['acheve', 'Achevés', 'acheve', perimCounts.acheve, 'travaux déclarés (DAACT)'],
    ['autre', 'Autres', 'autre', perimCounts.autre, 'ni récent, ni dormant, ni achevé'],
    ['tous', 'Tous', null, perimCounts.tous, 'sur la parcelle et à 200 m autour'],
  ] as const) : ([
    // OUTIL-PERMIS-FIX-1 (LOT 6) — chaque état dit l'ÉVÉNEMENT (autorisation), la fenêtre et la date de
    // référence (fin des données). « Récent » = 24 mois PARTOUT (plus « 90 derniers jours »). Le dormant
    // dit ce qui est MESURÉ (« aucun bâtiment détecté »), jamais « terrain resté nu » ni « caducité ».
    ['cours', 'Récents', 'recent', radarEntryTotal, 'autorisés depuis 24 mois (fin des données)'],
    ['mort', 'Permis dormants', 'dormant', pmEntryTotal, dormantIndispo ?? `PC autorisés depuis plus de 3 ans, sans achèvement déclaré (DAACT), aucun bâtiment détecté sur leurs parcelles${dormantDefSuffixe}`],
    ['acheve', 'Achevés', 'acheve', acheveEntryTotal, 'travaux déclarés (DAACT)'],
    ['autre', 'Autres', 'autre', autreEntryTotal, 'ni récent, ni dormant, ni achevé'],
    ['tous', 'Tous', null, tousEntryTotal, 'toute la base (autorisations)'],
  ] as const))
  const actE = ETATS.find((e) => e[0] === seg) ?? ETATS[0]
  // résumé « Filtrer par état » replié : l'état actif + son compte (« Tous — 50 544 »).
  const resumeEtat = `${actE[1]} — ${total != null ? fmt(total) : '…'}`
  // résumé « Affiner » replié : les filtres actifs, ou « aucun filtre » quand tout est au défaut.
  // OUTIL-PERMIS-FIX-1 (LOT 1) — défaut = 240 pour TOUT segment non-dormant (l'état fait la fenêtre au
  // serveur ; cliquer un segment réapplique 240, cf. choisirSeg) ; dormant garde 36.
  const monthsDefaut = pointMort ? 36 : 240
  const aucunFiltre = nature === '' && !commune && geoFiltre === 'tous' && months === monthsDefaut
  // OUTIL-PERMIS-FIX-2 (Défaut E) — la fenêtre « Affiner » est plus étroite que la profondeur des compteurs
  // d'état : la liste se rétrécit, mais le compteur de l'état ACTIF suit (nShown=total) et changer d'état
  // réapplique la profondeur complète. On le DIT pour que l'écart ne surprenne pas.
  const fenetreAffinee = !perim && months !== monthsDefaut
  const resumeAffiner = aucunFiltre ? 'aucun filtre' : [
    !pointMort && nature ? NATURES.find(([v]) => v === nature)?.[1] : null,
    !pointMort && months >= 240 ? 'Tout' : `${months} m${pointMort ? '+' : ''}`,
    commune || null,
    geoFiltre !== 'tous' ? (geoFiltre === 'geo' ? 'géocodés' : 'non géocodés') : null,
  ].filter(Boolean).join(' · ')
  // résumé « Voir les permis » replié : le compte de la sélection courante (filtres appliqués).
  const resumeListe = `${total != null ? fmt(total) : '…'} dans la sélection`

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      {/* ZONE 1 — RECHERCHE. O2-1 — UN champ INTELLIGENT en tête, PLEINE LARGEUR : adresse | commune
          (autocomplete → recadre la carte) OU n° de permis OU IDU de parcelle. À la saisie Entrée sans
          suggestion, on distingue : un IDU cadastral complet (14 car.) → recherche des permis rattachés à
          la parcelle (O17 g) ; sinon une chaîne alphanumérique compacte → n° de permis (ouvre la fiche).
          F3 : enveloppe NON-flex — le wrapper interne `flex-1` d'AddressAutocomplete grandissait
          VERTICALEMENT dans ce flex-col (vide de ~300 px). */}
      <div className="shrink-0">
        <AddressAutocomplete data-testid="permis-recherche" placeholder="Adresse, n° de permis ou parcelle"
          // RETOURS-16 V5 — la barre permis accepte adresse + parcelle + COMMUNE : le suggest
          // unifié propose les trois à la frappe ; choisir une commune pose le filtre commune.
          // RECHERCHE-2 Lot 2 — + PROPRIÉTAIRE / SIREN : un pick propriétaire déroule ses parcelles
          // (sous-panneau partagé) ; en choisir une CIBLE la parcelle et cherche ses permis (comme un IDU).
          grammaires={['adresse', 'cadastre', 'commune', 'proprietaire', 'siren']}
          onPick={(it) => {
            if (it.type === 'commune' && it.commune) setCommune(it.commune)
            else if ((it.type === 'proprietaire' || it.type === 'siren') && it.siren) setPermisOwner({ siren: it.siren, nom: it.label })
          }}
          // PERMIS-CHECK-1 P2 — choisir une adresse/parcelle dans le suggest CIBLE la parcelle (zoom +
          // délimitation) ET déclenche la recherche de ses permis → phrase de résultat (0 / X), comme un
          // IDU saisi. Avant, un choix de suggestion recadrait la carte SANS jamais dire s'il y a un permis.
          // PERMIS-CHECK-2 pt 2 — `select(null)` AVANT focusParcelle : la carte cible `selectedIdu ?? focusIdu`
          // (MapView) ; si une fiche est restée ouverte sur une parcelle A (clic carte/liste), elle MASQUAIT
          // le focus B demandé ici → la carte ne bougeait pas (constat Vic). On lève la sélection stale pour
          // que la barre RECENTRE TOUJOURS sur la parcelle choisie, qu'une fiche soit ouverte ou non.
          onSelect={(sel) => { if (sel.idu) { const c = iduComplet(sel.idu); select(null); focusParcelle(c); setParcelIdu(c); setSeg('tous'); setBloc('liste') } else setFlyTo({ center: [sel.lon, sel.lat], zoom: 15 }) }}
          // RETOURS-15 B1 — « le mot effacer disparaît ; vider le champ suffit » : vider la barre lève la
          // parcelle ciblée (et donc le bloc de proximité et les points de la carte).
          onClear={() => setParcelIdu(null)}
          onEnterRaw={(t) => {
            const v = iduComplet(t)
            // RETOURS-12 O12.2 — IDU cadastral complet (14 car.) → la carte ZOOME et DÉLIMITE la parcelle
            // (focusParcelle, même geste que O1/J1) EN PLUS de chercher ses permis (O17 g).
            // pt 2 — `select(null)` d'abord : le focus barre prime sur une fiche stale (cf. onSelect).
            if (v.length === 14 && estIdu(v)) { select(null); focusParcelle(v); setParcelIdu(v); setSeg('tous'); setBloc('liste'); return }
            // sinon une référence Sitadel compacte → fiche permis
            if (/^[0-9][0-9a-z]{6,}$/i.test(v)) ouvrirPermisBulle(v)
          }} />
        {/* RECHERCHE-2 Lot 2 — propriétaire → ses parcelles ; en choisir une cible la parcelle (zoom +
            délimitation) et cherche ses permis, exactement comme un IDU saisi. */}
        {permisOwner && (
          <div className="mt-1.5">
            <OwnerParcelles siren={permisOwner.siren} nom={permisOwner.nom}
              onPick={(idu) => { const c = iduComplet(idu); select(null); focusParcelle(c); setParcelIdu(c); setSeg('tous'); setBloc('liste'); setPermisOwner(null) }}
              onChanger={() => setPermisOwner(null)} />
          </div>
        )}
        {/* CORRECTION-4 — référence absente du cadastre : le message unique, jamais « 0 permis ». */}
        {parcelIdu && qParcelPermis.isError && estParcelleIntrouvable(qParcelPermis.error) && (
          <ParcelleIntrouvable className="py-3" message={messageParcelleIntrouvable(qParcelPermis.error)} idu={parcelIdu} />
        )}
        {parcelIdu && qParcelPermis.data && (
          <div data-permis-parcelle-resultat className="mt-1 rounded-lg border border-line px-3 py-2 text-[11px]">
            <b>{iduCourt(parcelIdu)}</b> · {familleParcelle.directs.length} permis sur cette parcelle
            {' · '}{qParcelPermis.data.indisponible ? 'Voisinage indisponible' :
              `${familleParcelle.voisins.length} autre${familleParcelle.voisins.length > 1 ? 's' : ''} à 200 m ou moins`}
          </div>
        )}

      </div>

      {/* RETOURS-17 W2 — BLOC TOTAL en tête : le total sort des chips (constat Vic 05/09 : « 50k » lu
          comme une part alors que c'est le total). Nombre 24px + « permis autorisés en base ».
          PERMIS-CHECK-1 P4 — la 2e ligne (« … localisés sur la carte · toute la profondeur Sitadel,
          jusqu'au … ») est RETIRÉE (constat Vic) : le total et la mention Sitadel ci-dessous suffisent. */}
      {/* MINI-CORRECTIONS-2 (pt 15) — UNE SEULE section d'en-tête (plus de triplet répété) : le nombre,
          « permis autorisés · Sitadel au JJ/MM/AAAA », et la précision « autorisés ≠ instruction en
          cours » repliée dans un « i » au survol. */}
      <div data-permis-total className="shrink-0 rounded-lg border border-line-2 bg-surface-1 px-3 py-2">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <span className="tnum text-[24px] font-semibold leading-none text-txt-hi">{tousEntryTotal != null ? fmt(tousEntryTotal) : '…'}</span>
          {/* RETOUCHES-1129 (F, n° 14) — la FRAÎCHEUR reste visible en une courte mention (« Sitadel, à jour au … » =
              dernière autorisation intégrée, OUTIL-PERMIS-FIX-1 LOT 4) ; ce que couvre Sitadel (LOT 6) et les
              pertes de couverture (non géolocalisés, sans date : LOT 3/4) passent dans le « i ». */}
          <span data-permis-sitadel-date className="text-[12px] text-txt-mut">permis autorisés · Sitadel</span>
          <Tip garder tip={<span className="flex flex-col gap-1">
            <span>Sitadel recense les autorisations d'urbanisme ACCORDÉES (y compris celles annulées ensuite), pas les refus ni les demandes en cours d'instruction.</span>
            {(sansPoint || sansDate) ? <span data-permis-couverture>
              {sansPoint ? <>{fmt(sansPoint)} sans point sur la carte (non géolocalisés)</> : null}
              {sansPoint && sansDate ? ' · ' : null}
              {sansDate ? <>{fmt(sansDate)} sans date (hors fenêtre temporelle)</> : null}
            </span> : null}
          </span>}>
            <span role="button" tabIndex={0} aria-label="Fraîcheur et couverture des permis" className="cursor-help rounded-full border border-line-2 px-1 text-[8px] leading-none text-txt-dim">i</span>
          </Tip>
        </div>
      </div>

      {/* RETOURS-18 X1/X2 — ACCORDÉON : un seul bloc ouvert à la fois (ouvrir l'un referme les autres).
          Le bloc « Voir les permis » (grow) prend la hauteur restante et défile seul ; les autres sont à
          hauteur naturelle. X2 : la RÉGION défile (overflow-y-auto) en secours quand la fenêtre est courte
          (560 px) — avant, le wrapper d'outil était overflow-hidden et tout était ouvert d'un coup, la liste
          se retrouvait écrasée à ~0 px et le bas devenait inatteignable. Les en-têtes des blocs repliés
          restent visibles ; la liste ne s'affiche plus d'emblée. */}
      <div data-permis-accordeon className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto overflow-x-hidden">
        {/* RETOURS-17 W2 — « Filtrer par état » : quatre états empilés (+ Tous) dont la somme fait le total
            (partition exacte, W1). Pastille (= couleur de carte, source unique lib/permisEtats) · nom ·
            définition courte · compte. Un seul actif (fond accent), les autres en contour hairline. */}
        <BlocAccordeon id="etat" titre="Filtrer par état" resume={resumeEtat}
          open={bloc === 'etat'} onOpen={() => setBloc('etat')} onClose={() => setBloc(null)}>
          <div data-permis-segment className="flex flex-col gap-1">
            {ETATS.map(([k, label, etat, n, def]) => {
              const actif = seg === k
              // OUTILS-P1-1 (pt 5) — le compteur de l'état ACTIF lit le MÊME total que la liste
              // (`total`, servi par la requête active) : le compte affiché et la liste portent toujours
              // sur le même ensemble, même si la fenêtre d'« Affiner » est changée.
              const nShown = actif && total != null ? total : n
          // MINI-CORRECTIONS-2 (pt 16) — l'explication passe dans un « i » (plus de 2ᵉ ligne) ; la ligne
          // tient sur UNE ligne : pastille · nom · i · compte. La pastille porte un fin liseré neutre
          // pour rester VISIBLE quand la ligne est survolée/sélectionnée (fond menthe) — avant, le point
          // « récent » vert disparaissait sur le survol vert ; il est désormais BLEU + cerné.
          return (
            <button key={k} data-permis-seg={k} onClick={() => choisirSeg(k)} aria-pressed={actif}
              className={`group flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left transition-colors duration-quick ${
                actif ? 'bg-mint text-mint-ink' : 'border border-line-2 text-txt hover:bg-mint hover:text-mint-ink'}`}>
              {/* pastille = couleur de carte de l'état ; « Tous » n'a pas UNE couleur → anneau neutre. */}
              {etat
                ? <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: etatColor(etat), boxShadow: '0 0 0 1.5px rgba(10,15,13,.35)' }} />
                : <span className="h-2 w-2 shrink-0 rounded-full border border-current opacity-50" />}
              <span className="text-[12px] font-medium leading-snug">{label}</span>
              {def && (
                <Tip garder tip={def}>
                  <span className={`cursor-help rounded-full border px-1 text-[8px] leading-none ${actif ? 'border-mint-ink/40 text-mint-ink/70' : 'border-line-2 text-txt-dim group-hover:border-mint-ink/40 group-hover:text-mint-ink/70'}`}>i</span>
                </Tip>
              )}
              <span className="ml-auto shrink-0 tnum text-[12px] font-medium" data-permis-seg-n={k}>
                {nShown != null ? fmt(nShown) : (k === 'mort' && dormantIndispo ? '—' : '…')}</span>
            </button>
              )
            })}
          </div>
          {/* OUTIL-PERMIS-FIX-2 (Défaut E) — fenêtre affinée : le DIRE (le compteur de l'état actif suit la
              liste ; les autres restent sur toute la profondeur et changer d'état la réapplique). */}
          {fenetreAffinee && (
            <p data-permis-affinage-note className="mt-1 px-1 text-[10px] leading-snug text-txt-dim">
              Liste affinée à {months >= 240 ? 'toute la profondeur' : `${months} mois`} ; les compteurs des
              états inactifs portent sur toute la profondeur (changer d'état la réapplique).
            </p>
          )}
        </BlocAccordeon>

        {/* RETOURS-18 X1 — « Affiner » : période · type · commune · géocodage. Résumé replié = filtres
            actifs (« PC · 24 m · Saint-Denis ») ou « aucun filtre ». Le corps (filet + padding) est fourni
            par BlocAccordeon. */}
        <BlocAccordeon id="affiner" titre="Affiner" resume={resumeAffiner}
          open={bloc === 'affiner'} onOpen={() => setBloc('affiner')} onClose={() => setBloc(null)}>
            {/* PÉRIODE — pleine largeur (segments pleins). Aucun libellé tronqué (flex-wrap si besoin). */}
            <div className="flex flex-wrap overflow-hidden rounded-lg border border-line-2">
              {(pointMort ? MONTHS_PM : MONTHS_RADAR).map((m, i) => (
                <button key={m} onClick={() => setMonths(m)}
                  className={`flex-1 basis-0 border-line-2 px-1.5 py-1 text-[11px] ${i > 0 ? 'border-l' : ''} ${months === m ? 'bg-mint font-medium text-mint-ink' : 'text-txt-mut hover:text-txt'}`}>
                  {!pointMort && m >= 240 ? 'Tout' : `${m} m${pointMort ? '+' : ''}`}
                </button>
              ))}
            </div>

            {/* TYPE (nature) — masqué au point mort (PC seul par construction). */}
            {!pointMort && (
              <div className="flex flex-wrap overflow-hidden rounded-lg border border-line-2">
                {NATURES.map(([v, l], i) => (
                  <button key={v || 'tout'} onClick={() => setNature(v)}
                    className={`flex-1 basis-0 border-line-2 px-1.5 py-1 text-[11px] ${i > 0 ? 'border-l' : ''} ${nature === v ? 'bg-mint font-medium text-mint-ink' : 'text-txt-mut hover:text-txt'}`}>
                    {l}
                  </button>
                ))}
              </div>
            )}

            {/* COMMUNE (O17 f) — filtre commune, liste réelle, jamais tronqué (select). */}
            <CommunePermisSelect value={commune} onChange={setCommune} />

            {/* GÉOCODAGE (O17 e) — « non géocodés » filtre à part entière ; U3 : « Tous » en dernier. */}
            {/* RETOUCHES-1129 (n° 16) — les trois choix restent sur UNE ligne, choisis ou non (le gras du
                choix actif faisait passer « Non géocodés » sur deux lignes). */}
            <div className="flex overflow-hidden rounded-lg border border-line-2">
              {([['geo', 'Sur la carte'], ['nongeo', 'Non géocodés'], ['tous', 'Tous']] as const).map(([k, l], i) => (
                <button key={k} data-permis-geo={k} onClick={() => setGeoFiltre(k)}
                  className={`min-w-0 flex-1 basis-0 whitespace-nowrap border-line-2 px-1.5 py-1 text-[11px] ${i > 0 ? 'border-l' : ''} ${geoFiltre === k ? 'bg-mint font-medium text-mint-ink' : 'text-txt-mut hover:text-txt'}`}>
                  {l}
                </button>
              ))}
            </div>
        </BlocAccordeon>

        {/* RETOURS-18 X1 — « Voir les permis » : la liste ne s'affiche PLUS d'emblée. Ouverte, elle prend
            la hauteur restante et défile SEULE, verticalement (X2 — le blocage « on ne voit pas le bas »).
            Résumé replié = le compte de la sélection (filtres appliqués). */}
        <BlocAccordeon id="liste" titre="Voir les permis" resume={resumeListe} grow
          open={bloc === 'liste'} onOpen={() => setBloc('liste')} onClose={() => setBloc(null)}>
          {/* RETOURS-17 W2 — pied : le vivant de la vue active (carte · zone · chargement) ; le total, les
              localisés et la date vivent dans le bloc en tête. shrink-0 : reste visible au-dessus de la liste. */}
          <p data-permis-pied className="shrink-0 px-2 pt-2 text-[11px] text-txt-dim">
            {perim
              /* RECETTE-1 (H2.4) — en périmètre : le compte est celui des permis dans les 200 m. */
              ? <>{fmt(perimItems.length)} sur la parcelle et aux alentours de <span className="font-mono">{iduCourt(parcelIdu!)}</span></>
              : pointMort && dormantIndispo
              ? <span data-permis-dormant-indispo className="text-amber">{dormantIndispo}</span>
              : pointMort
              ? <>{fmt(cartePm.length)} permis dormants sur la carte{total != null && loaded < total
                  ? <> · <span data-permis-plafond>les {fmt(loaded)} plus anciens chargés — zoomez pour affiner</span></> : ''}</>
              : <>{fmt(carteRadar.length)} sur la carte
                  {total != null && loaded < total ? <> · {fmt(loaded)} / {fmt(total)} chargés</> : null}</>}
            {!perim && zone && <span className="text-mint/70"> · {items.length} dans la zone dessinée</span>}
          </p>
          {/* OUTILS-P1-1 (pt 5) — « N dossiers · M géolocalisés » (même ensemble que la liste) + la date de
              la dernière donnée Sitadel. M géolocalisés n'est servi que pour le radar/périmètre (exact). */}
          {(() => {
            const geocodesSel = perim ? perimItems.filter((i) => i['geom']).length
              : pointMort ? null : ((head?.['geocodes'] as number | undefined) ?? null)
            return (
              <p data-permis-dossiers className="shrink-0 px-2 text-[10px] leading-snug text-txt-dim">
                {total != null ? fmt(total) : '…'} dossier{(total ?? 0) > 1 ? 's' : ''}
                {geocodesSel != null && <> · <span data-permis-geocodes>{fmt(geocodesSel)} géolocalisé{geocodesSel > 1 ? 's' : ''}</span></>}
                {/* RETOUCHES-1129 (F, n° 17) — fraîcheur en courte mention (le détail est dans le « i » de l'en-tête). */}
                 · Sitadel
              </p>
            )
          })()}

          {pointMort && !perim && qPmCount.data?.sources && <p data-permis-origines className="px-2 text-[11px] text-txt-mut">
            {qPmCount.data.sources.map(s => `${fmt(s.nombre)} · ${s.libelle}`).join(' / ')}
          </p>}
          {pointMort && qPm.isLoading && <Squelette bloc className="py-8" />}

          {/* RETOURS-15 U4 — la liste ne déborde JAMAIS en largeur : elle défile verticalement seule. */}
          <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto overflow-x-hidden px-2 py-2">
        {items.map((i) => {
          const actif = permisOuvert?.id === i['permit_id'] && permisOuvert?.nature === i['type']
          // R6 — items sur UNE ligne : pastille · type · date · logements/surface · commune, puis le badge
          // d'état À DROITE de la même ligne. Pastille VERTE (en cours) / ROUGE (point mort) = même code que
          // la carte. Le badge point mort porte l'ANCIENNETÉ CALCULÉE (« Sans DAACT · X ans ») : c'est elle
          // qui mesure la dormance, donc l'intérêt. Année depuis la date d'autorisation (AAAA-…).
          const ans = agePermis(i['date'])
          // O17 (b) — commune si connue ; à défaut la section-parcelle (IDU rattaché). Jamais un « — » nu.
          const commuLbl = (i['commune'] as string) || ''
          const iduLbl = i['idu'] ? iduCourt(i['idu'] as string) : ''
          const gaucheL2 = commuLbl || (iduLbl ? `Parcelle ${iduLbl}` : '')
          // RETOURS-17 W3 — la pastille de la LIGNE = la couleur de son ÉTAT (source unique lib/permisEtats),
          // la MÊME que le point sur la carte : Récent vert · Dormant corail · Achevé/Autre gris.
          const et: PermisEtat = perim ? perimClasse(i) : pointMort ? 'dormant' : radarEtat(i)
          const etTitre = { recent: 'Récent — permis autorisé dans la fenêtre récente.',
            dormant: 'Permis dormant — permis de construire de plus de 36 mois, sans déclaration d\'achèvement (DAACT) et parcelle toujours non bâtie.',
            acheve: 'Achevé — travaux déclarés terminés (DAACT).',
            autre: 'Autre — ni récent, ni dormant, ni achevé (autre nature, permis non rattaché, ou période intermédiaire).' }[et]
          return (
          <button key={`${i['type']}-${i['permit_id']}`} data-permis-row data-geocode={i['geom'] ? '1' : '0'} data-point-mort={pointMort ? '1' : '0'} data-permis-row-etat={et}
            data-permis-actif={actif ? '1' : undefined}
            onClick={() => ouvrirPermisBulle(i['permit_id'], i['type'], i.sur_parcelle ? i.geom?.coordinates : undefined)}
            onMouseEnter={() => i['geom'] && setPermitHover(i['geom'])} onMouseLeave={() => setPermitHover(null)}
            className={`flex w-full items-center gap-2 rounded-lg border px-3 py-1.5 text-left text-[11px] transition-colors duration-quick hover:border-mint/60 ${actif ? 'border-mint bg-mint/10' : `border-line-2 ${i['geom'] ? 'bg-surface-3' : 'bg-surface-1'}`}`}>
            {/* RETOURS-11 R6 — puce sur UNE seule ligne (moitié moins haute) : pastille · type · date ·
                lgt/surface · commune (tronquée) à gauche, badge d'état (Autorisé / Sans DAACT / non géocodé)
                aligné À DROITE de la MÊME ligne (avant : le badge décrochait sur une 2ᵉ ligne). */}
            {/* RETOURS-17 W3 — pastille = couleur d'état (source unique) ; sa définition tient dans l'infobulle. */}
            <span className="h-[7px] w-[7px] shrink-0 rounded-full" style={{ background: etatColor(et) }} aria-label={etTitre} />
            {/* KELFONCIER-FIX-2 (Lot D) — le TYPE (PC / PA / DP) est TOUJOURS dans le libellé (même en
                mode Dormant, où il vaut « PC ») : le mandat le demande explicitement, et c'est cohérent
                avec la pastille d'état à droite. */}
            <span className="shrink-0 rounded border border-line-2 px-1.5 py-0.5 font-mono text-[10px] text-txt-hi">{i['type'] as string}</span>
            {/* O17 (h) — DATE = date réelle d'autorisation du permis (par ligne), PAS la date du fichier. */}
            {/* OUTILS-P1-1 LOT3b (pt 1) — date d'autorisation du permis au format FR (plus de AAAA-MM-JJ). */}
            <span className="shrink-0 font-mono text-txt-mut">{fmtDateNum(i['date'] as string)}</span>
            {i['nb_lgt'] != null && <b className="shrink-0 tnum text-txt">{String(i['nb_lgt'])} lgt{Number(i['nb_lgt']) > 1 ? 's' : ''}</b>}
            {pointMort && i['surface_m2'] != null && <span className="shrink-0 tnum text-txt-dim">{fmt(i['surface_m2'] as number)} m²</span>}
            {/* commune / parcelle en clair — tronquée pour laisser la place au badge. */}
            {perim && <span className="text-txt-mut">{i.sur_parcelle ? 'Sur la parcelle' : `${i.distance_m} m`}</span>}
            {gaucheL2 && <span className="min-w-0 truncate text-txt-mut">{gaucheL2}</span>}
            {/* badges poussés à droite, sur la même ligne. RETOURS-16 V2 — la puce de LOCALISATION
                passe EN PREMIER (elle s'affiche en entier, jamais tronquée — constat Vic « puce
                coupée ») ; le chip « Autorisé » n'arrive plus (état 2 muet côté serveur : constant
                au 974, l'information vit dans la phrase d'explication en tête d'outil). */}
            <span className={`flex shrink-0 items-center gap-1.5 ${gaucheL2 ? '' : 'ml-auto'}`}>
              {/* RECETTE-1 (H2, Vic) — les pastilles « approx. (adresse) » / « non localisé » et « autorisé »
                  (état_libelle) qui DÉBORDAIENT sont retirées de la ligne ; la précision du géocodage passe
                  dans la BULLE du point sur la carte. On garde le point de couleur d'état (à gauche) et le
                  badge « Sans DAACT » du mode Dormant (information propre, pas un débordement). */}
              {/* OUTIL-PERMIS-FIX-6 (Point 1) — le « N m » (délai) de la ligne est RETIRÉ : la couche m10
                  datait le dépôt au 1er janvier (AN_DEPOT) → délai fictif. On ne montre pas un délai faux. */}
              {pointMort && <span data-permis-badge-mort className="whitespace-nowrap rounded-full bg-st-ecartee/15 px-1.5 py-0.5 text-[9px] font-medium text-st-ecartee">Sans DAACT{ans != null ? ` · ${ans} an${ans > 1 ? 's' : ''}` : ''}</span>}
            </span>
          </button>
          )
        })}
        {/* O17 (i) — ÉTAT VIDE : message clair quand aucun permis ne correspond aux filtres. */}
        {!q.isLoading && items.length === 0 && (
          <div data-permis-vide>
            <EmptyState title={`Aucun permis ne correspond aux filtres${commune ? ` pour ${commune}` : ''}${zone ? ' dans la zone dessinée' : ''}.`}
              hint="Élargissez la période ou effacez un filtre." />
          </div>
        )}
        {/* O17 (c) — pagination SOCLE par 200 (ListPaginationFooter) au lieu du bouton « voir plus » ad hoc.
            `shown` = lignes chargées du serveur (loaded, avant filtre client) ; `total` = compteur serveur ;
            le bouton « Voir 200 de plus » ne pagine que s'il reste des pages (hasNextPage). */}
        {loaded > 0 && (
          <ListPaginationFooter
            shown={loaded}
            total={total != null ? Math.max(total, loaded) : (q.hasNextPage ? loaded + PAGE_SIZE : loaded)}
            onMore={() => { if (q.hasNextPage) q.fetchNextPage() }} />
        )}
          </div>
        </BlocAccordeon>
      </div>
      {ficheSansCarte && <PermitDrawer permitId={ficheSansCarte.id} nature={ficheSansCarte.nature}
        onClose={() => setFicheSansCarte(null)} />}
    </div>
  )
}

/* ── M04 — PERMIS AU POINT MORT : FUSIONNÉ dans l'outil « Permis » (M03 ci-dessus) le 23/08/2026 (§3).
   Devenu un FILTRE (« Au point mort ») du radar, rendu en points cliquables. Le composant M04 autonome
   est supprimé ; la clé `promesses` résout désormais M03 (filtre pré-actif). Endpoint /promesses vivant. */

/* ───────────────────────────── M05 — VÉLOCITÉ ADMIN (SUPPRIMÉ) ───────────────────────────── */
// OUTIL-PERMIS-FIX-5 (Point 2) — composant SUPPRIMÉ : le délai d'instruction n'a jamais été mesuré
// (dépôt connu à l'année → +4 mois de gonflement médian). « On ne montre pas un délai faux » (Vic).
// L'outil était déjà absorbé dans « Communes » et non câblé au menu ; on retire désormais /modules/velocite
// de TOUT écran (plus de composant, plus d'appel `modVelocite`). L'endpoint back `/modules/velocite`
// reste dormant, sans consommateur.

/* ───────────────────────────── M06 — MODE BAILLEUR ───────────────────────────── */
// M137-N (Vic 20/08/2026) — RETIRÉ du produit le 20/08/2026 (DORMANT). Plus câblé au menu (registry +
// COMPONENTS). Composant conservé au dépôt (exporté pour rester compilable) ; endpoint /modules/bailleur
// + tests conservés.
export function M06() {
  // M15-G : périmètre choisi DANS l'outil (état local), plus d'héritage du filtre commune global.
  const [commune, setCommune] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['m06', commune], queryFn: () => modBailleur(commune) })
  const d = q.data as Record<string, any> | undefined
  const items = ((d?.['items'] ?? []) as Record<string, any>[])
  useModuleMap(items.map((i) => i['idu'] as string), null, [q.dataUpdatedAt])
  return (
    <>
      <Banner>{String(d?.['lecture_lls'] ?? '…')}</Banner>
      <CommuneScope commune={commune} onChange={setCommune} />
      {q.isLoading && <Squelette bloc className="py-8" />}
      {/* Point 33 : contexte SRU (déficit logement social) — commune carencée = forte demande LLS */}
      {(d?.['sru'] as Record<string, any> | undefined) && (
        <div data-bailleur-sru className={`rounded-lg border px-3 py-2 text-[11px] ${d!['sru']['statut'] === 'carencee' ? 'border-st-creuser/50 bg-st-creuser/10' : 'border-line-2 bg-surface-2'}`}>
          <div className="flex items-center gap-2">
            <span className={`font-medium ${d!['sru']['statut'] === 'carencee' ? 'text-st-creuser' : 'text-txt'}`}>
              SRU {String(d!['sru']['statut'])}
            </span>
            <span className="text-txt-dim">· LLS {d!['sru']['taux_lls']}% / objectif {d!['sru']['objectif_pct']}%</span>
          </div>
          {d!['sru']['deficit_logements'] != null && (
            <div className="mt-1 text-txt-mut">Besoin estimé : <b className="tnum text-st-creuser">{fmt(d!['sru']['deficit_logements'] as number)}</b> logements sociaux pour atteindre l'objectif</div>
          )}
        </div>
      )}
      <p className="text-[11px] text-txt-dim">{fmt(d?.['total'] as never)} parcelles promues en QPV{(d?.['affiches'] as number) < (d?.['total'] as number) ? ` · ${fmt(d?.['affiches'] as never)} affichées` : ''}{d?.['n_communes_carencees'] ? ` · ${fmt(d['n_communes_carencees'] as number)} en communes carencées SRU` : ''}</p>
      <div className="flex min-h-0 flex-1 flex-col gap-1.5 overflow-y-auto">
        {items.map((i) => (
          <Row key={i['idu'] as string} idu={i['idu'] as string}
            sub={`${fmt(i['surface_m2'] as number)} m² · SDP ${fmt(i['sdp'] as number)} m²${i['carencee'] ? ' · SRU carencée' : ''}`}
            right={<TierBadge tier={i['tier_v2'] as string | null} etage0={i['etage0'] as boolean | null} statut={i['statut'] as string | null} />}
            fiche={[['Mode bailleur', 'Parcelle en QPV'], ['SRU commune', i['carencee'] ? 'Carencée — forte demande LLS' : '—'],
              ['Leviers LLS', 'TVA 2,1 % · abattement TFPB 30 %'], ['SDP restante', `${fmt(i['sdp'] as number)} m²`]]} />
        ))}
      </div>
    </>
  )
}

/* ───────────────────────────── M07 — FONCIER FANTÔME ───────────────────────────── */
// M137-N (Vic 20/08/2026) — RETIRÉ du produit le 20/08/2026 (DORMANT) : nom non fidèle au contenu
// (74 % successions et structures collectives, pas des sociétés fantômes), levier « dirigeant inactif »
// à 0. Le signal succession sera repris en facette. Plus câblé au menu ; composant conservé au dépôt
// (exporté pour rester compilable) ; endpoint /modules/fantome + tests conservés.
export function M07() {
  // M15-G : périmètre choisi DANS l'outil (état local), plus d'héritage du filtre commune global.
  const [commune, setCommune] = useState<string | null>(null)
  const q = useInfiniteQuery({
    queryKey: ['m07', commune],
    queryFn: ({ pageParam }) => modFantome(300, pageParam as number, commune),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last as Record<string, any>)['has_more'] ? pages.length * 300 : undefined,
  })
  const pages = (q.data?.pages ?? []) as Record<string, any>[]
  const items = pages.flatMap((p) => (p['items'] ?? []) as Record<string, any>[])
  const total = (pages[0]?.['total'] as number) ?? 0
  useModuleMap(items.map((i) => i['idu'] as string), null, [q.dataUpdatedAt])
  return (
    <>
      {/* M15 E3 (RG2) : expliquer « fantôme » + le score, sans jargon (Q, RNE). */}
      <Banner>Du foncier <b className="text-txt">constructible mais « fantôme »</b> : le terrain a du
        potentiel, mais son propriétaire est <b>difficile à joindre</b> — société introuvable au
        registre des entreprises, ou dirigeant inactif. C'est le constructible que les autres ne
        voient pas. Le <b className="text-mint">nombre vert</b> = le <b>potentiel constructible
        de la parcelle</b> (0-100). Un levier d'approche est indiqué par cas — vérification notariale
        indispensable.</Banner>
      {/* M15-G : périmètre explicite (RG1, plus hérité du filtre global) */}
      <CommuneScope commune={commune} onChange={setCommune} />
      {/* M15-B : compteur piloté par la pagination (« voir plus ») */}
      <p className="text-[11px] text-txt-dim">{fmt(total)} parcelles gelées{items.length < total ? ` · ${fmt(items.length)} affichées` : ''}</p>
      <div className="flex min-h-0 flex-1 flex-col gap-1.5 overflow-y-auto">
        {items.map((i) => (
          <Row key={i['idu'] as string} idu={i['idu'] as string}
            sub={`${(i['denomination'] as string) ?? ''} · ${i['verrou']}`}
            right={undefined}
            fiche={[['▲ Gelé', String(i['verrou'])], ['Levier', String(i['levier'])],
              ['Propriétaire', `${i['denomination']} (${i['siren']})`]]} />
        ))}
        <MoreButton q={q} loaded={items.length} total={total} />
      </div>
    </>
  )
}

/* ───────────────────────────── M08 — REMONTER LE TEMPS ───────────────────────────── */

// M82 (refonte) — la PARCELLE d'abord : IDU / adresse / clic carte (motif parcelPrefill de M-ENTREE),
// PUIS l'année ancienne (UN seul choix, via la FRISE des millésimes) ; l'« après » est TOUJOURS
// aujourd'hui (verrouillé). L'accès depuis la fiche (bouton « 1950 » → parcelPrefill) reste.
// TEMPS (refonte) — les millésimes de la frise sont ceux VÉRIFIÉS servant des dalles sur le 974
// (cf. TEMPS_MILLESIMES / basemaps.ts). La parcelle désignée est ÉPINGLÉE sur les deux fonds.
const TEMPS_KEYS = TEMPS_MILLESIMES.map((m) => m.key) as string[]

// Exporté pour test (TEMPS — la frise des millésimes + l'épingle de la parcelle sont le cœur du mandat).
export function M08() {
  const { cmpLeft, setCmpLeft, setCmpRight, parcelPrefill, setParcelPrefill, setTempsPinIdu, select } = useApp()
  const selectedIdu = useApp((s) => s.selectedIdu)   // RECETTE-OUTILS-2 (R1) — adopter le clic carte
  const [idu, setIdu] = useState('')
  // RECETTE-1 (F2) — quelle entrée a désigné la parcelle (grise l'autre dans EntreeParcelle).
  const [source, setSource] = useState<SourceParcelle>(null)
  // « après » = TOUJOURS aujourd'hui (verrouillé) ; « avant » démarre sur 1950 si hors frise.
  useEffect(() => {
    setCmpRight('bm-ortho-now')
    if (!TEMPS_KEYS.includes(cmpLeft)) setCmpLeft('bm-ortho-1950')
  }, [])   // eslint-disable-line react-hooks/exhaustive-deps
  // CORRECTION-4 — référence absente du cadastre : ni comparateur, ni phrase sur le contour.
  const [introuvable, setIntrouvable] = useState<string | null>(null)
  const designer = async (code: string, src: 'adresse' | 'carte', coords?: [number, number]) => {
    const c = code.trim(); if (c.length < 10) return
    setIntrouvable(null)
    if (!coords) {
      try { await getFiche(c) } catch (e) {
        if (estParcelleIntrouvable(e)) { setIdu(''); setTempsPinIdu(null); setIntrouvable(messageParcelleIntrouvable(e)); return }
      }
    }
    setIdu(c); setSource(src)
    // COCORICO-2 (lot D) — désigner = ÉPINGLER le contour sur les deux fonds ; le comparateur recentre
    // tout seul (effet `cible`/`center` de TimeMachine, via getParcelGeojson(pinIdu)). On n'ouvre PLUS
    // la fiche par-dessus (plus de `select`) ni ne pilote la carte principale masquée (plus de `setFlyTo`),
    // et plus de second `getFiche` : zéro double chargement. La fiche reste à un clic via « Ouvrir la fiche → ».
    setTempsPinIdu(c)
  }
  // parcelPrefill (fiche « 1950 », Copilote) → désigne la parcelle (source carte).
  useEffect(() => {
    if (parcelPrefill) { void designer(parcelPrefill, 'carte'); setParcelPrefill(null) }
  }, [parcelPrefill])   // eslint-disable-line react-hooks/exhaustive-deps
  // RECETTE-OUTILS-2 (R1) — clic carte : MapView appelle `select(idu)` → on l'adopte comme les autres
  // outils à parcelle (setIdu + épingle + fiche). Le garde `selectedIdu !== idu` évite toute boucle.
  useEffect(() => {
    if (!parcelPrefill && selectedIdu && selectedIdu !== idu) void designer(selectedIdu, 'carte')
  }, [selectedIdu])   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => setTempsPinIdu(null), [])   // eslint-disable-line react-hooks/exhaustive-deps
  // RECETTE-1 (F3) — Réinitialiser : vide la parcelle épinglée + rend les deux entrées + remet l'année ancienne au défaut.
  const resetAll = () => { setIdu(''); setSource(null); setTempsPinIdu(null); setCmpLeft('bm-ortho-1950'); useApp.getState().select(null) }

  // DA-FIX-2 Lot 2 (DA-004) — OMNIBOX PERMANENTE : le champ « désigner la parcelle » reste EN TÊTE,
  // même une fois la parcelle choisie (plus de bandeau + « changer » qui la masquaient). La frise des
  // millésimes apparaît DESSOUS dès qu'une parcelle est désignée ; changer de parcelle = retaper.
  return (
    <>
      {/* RECETTE-OUTILS-2 (R6) — encart « La parcelle d'abord… / choisissez l'année… » retiré. */}
      <div className="flex flex-col gap-2 rounded-lg border border-line-2 bg-surface-2 p-3">
        {/* RETOURS-26 (pt 7) — plus de « Changer de parcelle » : la boîte parcelle (EntreeParcelle) porte
            la croix (✕) qui vide le champ (onChanger=resetAll). */}
        <div className="flex flex-col gap-1.5">
          <p className="label-caps text-[9.5px]">Quelle parcelle voir évoluer ?</p>
        </div>
        {/* RECETTE-1 (F2) — EntreeParcelle : adresse/IDU OU clic carte, l'une grise l'autre. */}
        <EntreeParcelle source={source} picked={idu} onChanger={resetAll}
          onPick={(id, src) => void designer(id, src)} />
        {/* COCORICO-2 (lot D) — la fiche ne s'ouvre plus automatiquement (elle recouvrait le comparateur) :
            on la propose explicitement, comme dans Pièges et risques. */}
        {idu && !introuvable && (
          <button type="button" data-temps-ouvrir-fiche onClick={() => select(idu)}
            className="self-start text-[11px] font-medium text-mint hover:underline">Ouvrir la fiche →</button>
        )}
      </div>
      {introuvable ? (
        <ParcelleIntrouvable className="py-3" message={introuvable} />
      ) : !idu ? (
        <p className="text-[11px] text-txt-mut">Accès direct depuis toute fiche : bouton « 1950 ».</p>
      ) : (
      <div className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2.5">
        <p className="label-caps text-[9.5px]">Vue ancienne</p>
        {/* RETOURS-15 C2 (P16) — une rangée de Chip par millésime (lisible, sans troncature : flex-wrap),
            le millésime actif en vert plein (Chip on). « Aujourd'hui » est la borne « après » verrouillée. */}
        <div data-temps-frise className="mt-2 flex flex-wrap gap-1.5">
          {TEMPS_MILLESIMES.map((m) => (
            <Chip key={m.key} data-cmp-left={m.key} on={cmpLeft === m.key} ton="vert"
              aria-label={m.label} onClick={() => setCmpLeft(m.key)}>{m.label}</Chip>
          ))}
        </div>
        <p className="mt-2 text-[11px] text-txt">
          À droite · <span data-cmp-aujourdhui>Ortho Express 2025 (IGN)</span>
        </p>
        <p className="mt-2 text-[10.5px] text-txt-dim">Glissez la poignée ou utilisez les flèches du clavier. Le contour blanc situe la parcelle actuelle sur les deux vues.</p>
      </div>
      )}
    </>
  )
}

/* ───────────────────────────── M09 — COURRIERS ───────────────────────────── */

// M09 — parcours GUIDÉ en 4 étapes (parcelle → motif → rédaction → demande). C'est une DEMANDE
// d'envoi (l'équipe LABUSE la traite), pas un envoi auto. Le brouillon est GROUNDÉ (faits réels de
// la parcelle, gabarit serveur) et ÉDITABLE. Privacy : adressage générique, aucun particulier nommé.
// COURRIER-SERVICE (refonte 13 outils) — modèles à VARIABLES ({parcelle} {commune} {surface}
// remplacées PAR courrier, un courrier par destinataire). Adressage générique conservé (SPF/CERFA
// côté LABUSE), aucune identité de propriétaire particulier.
// RECETTE-5 (V22, décision Vic) — LE FOND DU COURRIER RÉÉCRIT. Cette lettre part dans une boîte aux
// lettres et doit donner envie de répondre. Structure gravée, dans cet ordre :
//   1. QUI ÉCRIT — LABUSE, l'outil d'intelligence foncière de La Réunion (une phrase, sans jargon, qui
//      rassure sur le sérieux ; le nom LABUSE est VISIBLE — c'est ce qui donne une raison de répondre) ;
//   2. POURQUOI CETTE PARCELLE — une raison concrète et vraie, portée par le modèle choisi (potentiel
//      restant / secteur qui bouge / projet à proximité). L'émetteur choisit le modèle qui correspond au
//      fait ; jamais une raison inventée ;
//   3. CE QU'ON PROPOSE — une étude gratuite de sa parcelle, ou simplement un échange. Sans engagement,
//      y compris s'il ne vend pas ;
//   4. COMMENT RÉPONDRE — par mail à victor@labuse.immo, expert LABUSE.
// Ton : posé, respectueux, jamais commercial agressif. La mise en page reste celle de la DA.
// COURRIER-2 Lot 3 — les anciens gabarits ({parcelle}, « potentiel »/« valorisation ») sont RETIRÉS :
// la lettre est composée serveur (ouverture A→E sur les faits), même texte que le PDF. « Ne pas
// reformuler » (Vic). `remplirGabaritCourrier` (substitution pure, sans champ vide) reste exportée
// pour ses tests, mais n'est plus branchée dans le flux M09.
type Dest = { idu: string; commune: string; surface: number | null }

// OUTILS-S2 Lot B — montant TTC avec les centimes (tarif courrier 4,04 € l'unité), virgule décimale FR.
const fmtEur2 = (n: number) => `${n.toFixed(2).replace('.', ',')} €`
// OUTILS-P1-1 LOT3c (pt 5) — trait d'union INSÉCABLE (U+2011) : « Saint-Denis » ne se coupe jamais en
// bout de ligne au tiret (les espaces entre communes restent, eux, des points de césure normaux).
const insecTiret = (s: string | null | undefined) => (s ?? '').replace(/-/g, '‑')
// OUTILS-P1-1 (pt 10) — libellés CLIENT des statuts de demande (miroir de courrier.STATUT_LIBELLES côté
// serveur) : l'écran affiche l'ÉTAT RÉEL de la demande, jamais « Posté » tant qu'elle n'est pas déposée.
const COURRIER_STATUT_LIBELLE: Record<string, string> = {
  demande: 'À déposer', depose: 'Déposé', envoye: 'Envoyé', repondu: 'Réponse reçue', sans_reponse: 'Sans réponse',
}

// RECETTE-2 (S8) — substitution PURE d'un gabarit de courrier, exportée pour être verrouillée par test.
// RÈGLE : un champ vide ne s'imprime JAMAIS (ni « — », ni « (—) », ni « à — ») dans une lettre qui part
// dans une boîte aux lettres. Commune/surface absente → le SEGMENT entier disparaît, la phrase se
// reformule sans lui. Les gabarits restent lisibles à l'écriture (aucun marqueur).
export function remplirGabaritCourrier(tpl: string, parcelleCourt: string, commune: string, surfaceTxt: string): string {
  const rep = (s: string, a: string, b: string) => s.split(a).join(b)
  let s = rep(tpl, '{parcelle}', parcelleCourt)
  s = rep(s, ' ({surface})', surfaceTxt ? ` (${surfaceTxt})` : '')
  s = rep(s, '({surface})', surfaceTxt ? `(${surfaceTxt})` : '')
  s = rep(s, '{surface}', surfaceTxt)
  if (commune) {
    s = rep(s, '{commune}', commune)
  } else {
    for (const pat of [', située à {commune}', ', à {commune}', ' située à {commune}', ' à {commune}', '{commune}'])
      s = rep(s, pat, '')
  }
  return s
    .replace(/\(\s*\)/g, '')
    .replace(/ {2,}/g, ' ')
    .replace(/ +([,.])/g, '$1')
    .replace(/,\s*,/g, ',')
    .replace(/ +\n/g, '\n')
}
// OUTILS-1 A4/B6 — les états internes (Demandé → Imprimé → Posté) ne sont PLUS exposés côté client
// (décision Vic : le suivi d'exécution reste chez LABUSE). La timeline client a été retirée ; l'admin
// (Tour de contrôle) garde le cycle complet.

/** COURRIER-SERVICE (refonte 13 outils) — l'outil devient un SERVICE : le client prépare
 *  (① destinataires ② rédaction), puis ③ DEMANDE l'envoi à LABUSE. Trois étapes, variables par
 *  courrier, statut visible (Demandé → Imprimé → Posté). PDF relégué en aperçu de relecture.
 *  Exporté pour test (le flux service est le cœur du mandat COURRIER). */
export function M09() {
  const qc = useQueryClient()
  const courrierPrefill = useApp((s) => s.courrierPrefill)
  const setCourrierPrefill = useApp((s) => s.setCourrierPrefill)
  const courrierPrefillIdus = useApp((s) => s.courrierPrefillIdus)
  const setCourrierPrefillIdus = useApp((s) => s.setCourrierPrefillIdus)
  const courrierPrefillPiste = useApp((s) => s.courrierPrefillPiste)
  const setCourrierPrefillPiste = useApp((s) => s.setCourrierPrefillPiste)

  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [dest, setDest] = useState<Dest[]>([])
  // CONNEXIONS-2 Lot 4 (KO-6) — rattachement de la demande à la piste d'origine (courrier depuis le CRM).
  const [rattach, setRattach] = useState<{ pipeline_entry_id: number; projet_id: number | null } | null>(null)
  const [demande, setDemande] = useState<{ id: number; rang_compte?: number; reference?: string; statut: string; n: number; communes: string | null } | null>(null)
  const [pdfBusy, setPdfBusy] = useState(false)
  const [pdfErr, setPdfErr] = useState<string | null>(null)
  // OUTILS-S2 Lot B — un pli « à l'occupant » n'atteint personne sur un terrain nu ou sans adresse :
  // l'ajout est REFUSÉ et l'on renvoie au Courrier SPF (identification du propriétaire via la fiche).
  const [ajoutsEnCours, setAjoutsEnCours] = useState(0)
  const [ajoutBloque, setAjoutBloque] = useState<{ idu: string; code: string; motif: string } | null>(null)
  const select = useApp((s) => s.select)

  // RETOURS-23 (pt 1) — « ← Retour » internes (étape 2→1, 3→2) retirés : le bouton UNIQUE du haut
  // recule d'une étape tant qu'on n'est pas à l'étape 1, puis ferme l'outil / revient à l'outil de départ.
  const setOutilSousRetour = useApp((s) => s.setOutilSousRetour)
  useEffect(() => {
    setOutilSousRetour(step > 1 && !demande ? () => setStep((s) => (s > 1 ? ((s - 1) as 1 | 2 | 3) : s)) : null)
    return () => setOutilSousRetour(null)
  }, [step, demande, setOutilSousRetour])

  // Enrichit commune + surface depuis la fiche (cache partagé) une fois le destinataire retenu.
  const _enrichir = (id: string) => {
    setDest((prev) => prev.some((d) => d.idu === id) ? prev : [...prev, { idu: id, commune: '', surface: null }])
    qc.fetchQuery({ queryKey: ['fiche', id], queryFn: () => getFiche(id) })
      .then((f) => setDest((prev) => prev.map((d) => d.idu === id ? { ...d, commune: f.commune, surface: f.surface_m2 } : d)))
      .catch(() => { /* parcelle introuvable : la chip reste, commune inconnue (jamais inventée) */ })
  }
  // Ajoute un destinataire (dédupliqué). OUTILS-S2 Lot B : on résout d'abord l'adressabilité ; un
  // terrain nu / sans adresse (aucun occupant joignable) bloque l'ajout avec un message + renvoi SPF.
  // L'opposition n'est PAS bloquée ici (traitée au dépôt, étape 3). Adressage indisponible → repli : on
  // ajoute sans blocage (jamais un faux blocage sur une panne réseau).
  const AJOUT_REFUSE = new Set(['nu', 'sans_adresse', 'sans_canal', 'inconnue', 'disparue', 'proprio_non_identifie', 'societe_radiee', 'siege_ferme', 'personne_publique'])  // CORRECTION-5 : société radiée / siège fermé  // CORRECTION-1 : titulaire DGFiP non propriétaire
  const ajouter = (raw: string) => {
    const id = iduComplet(raw).toUpperCase()
    if (id.length < 10 || dest.some((d) => d.idu === id)) return
    setAjoutBloque(null)
    setAjoutsEnCours((n) => n + 1)
    postCourrierAdressage([id])
      .then((r) => {
        const res = r.resolutions[0]
        if (res?.bloque && res.code && AJOUT_REFUSE.has(res.code)) {
          setAjoutBloque({ idu: id, code: res.code, motif: res.motif ?? '' })
        } else _enrichir(id)
      })
      .catch(() => _enrichir(id))
      .finally(() => setAjoutsEnCours((n) => n - 1))
  }
  const retirer = (id: string) => setDest((prev) => prev.filter((d) => d.idu !== id))

  // LOT7 (OUTILS-FINALE) — le prefill se consomme UNE fois au montage et ne persiste NULLE PART.
  // SEULS les ponts intentionnels one-shot amorcent des destinataires : Assemblage / Pièges
  // (courrierPrefillIdus, posé par « Préparer les courriers (n) ») > tuile fiche mono (courrierPrefill).
  // On NE lit plus `selectedIdu` (la parcelle sélectionnée sur la carte n'est PAS un import demandé —
  // c'est elle qui pré-remplissait un chip fantôme « ET 2164 » à l'ouverture, sans geste utilisateur).
  useEffect(() => {
    // KO-6 — la piste (courrierPrefillPiste) est prioritaire : elle amorce le destinataire ET rattache
    // la demande à la piste d'origine (statut relu ensuite dans le Kanban / Mes courriers / dashboard).
    const seed = courrierPrefillPiste ? [courrierPrefillPiste.idu]
      : courrierPrefillIdus?.length ? courrierPrefillIdus
      : courrierPrefill ? [courrierPrefill] : []
    if (courrierPrefillPiste) {
      setRattach({ pipeline_entry_id: courrierPrefillPiste.pipeline_entry_id, projet_id: courrierPrefillPiste.projet_id })
      setCourrierPrefillPiste(null)
    }
    if (courrierPrefillIdus) setCourrierPrefillIdus(null)
    if (courrierPrefill) setCourrierPrefill(null)
    seed.forEach(ajouter)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const recapCommunes = () => {
    const c: Record<string, number> = {}
    dest.forEach((d) => { const k = d.commune || '—'; c[k] = (c[k] || 0) + 1 })
    return Object.entries(c).map(([k, n]) => `${k} ×${n}`).join(' · ')
  }

  // OUTILS-FIX-4 D1/D2 — l'état du service (disponible/indisponible) et le plafond du jour (avec le reste)
  // sont lus À L'OUVERTURE, affichés avant toute saisie — plus seulement découverts au moment d'envoyer.
  const statut = useQuery({ queryKey: ['courrier-statut'], queryFn: getCourrierStatut, staleTime: 60_000 })
  // RECETTE-OUTILS-1 (point 47) — la requête « Vos demandes » (getCourrierDemandes) est retirée avec
  // l'encart : les demandes se consultent depuis Projets → Mes courriers.
  // COURRIER-2 Lot 3 — le courrier est COMPOSÉ serveur (ouverture A→E sur les faits) ; l'étape ② est un
  // APERÇU (lecture seule) du 1ᵉʳ destinataire — même texte que le PDF. « Ne pas reformuler » (Vic).
  const apercu = useQuery({ queryKey: ['courrier-apercu', dest[0]?.idu], enabled: step === 2 && !!dest[0],
    queryFn: () => postCourrierComposer(dest[0].idu) })
  const corps = apercu.data?.recto ?? ''
  const modele = apercu.data?.ouverture ? `auto-${apercu.data.ouverture}` : 'auto'
  // COURRIER-2 Lot 2 — adressage résolu (destinataire + adresse d'envoi + bien + motif de blocage).
  const iduKey = dest.map((d) => d.idu).join(',')
  const adressage = useQuery({ queryKey: ['courrier-adressage', iduKey], enabled: step === 3 && dest.length > 0,
    queryFn: () => postCourrierAdressage(dest.map((d) => d.idu)) })
  const resolutions = adressage.data?.resolutions ?? []
  const bloquees = resolutions.filter((r) => r.bloque)
  const adresses = new Set(resolutions.map((r) => r.idu))
  const complet = resolutions.length === dest.length && dest.every((d) => adresses.has(d.idu))
  const depotBloque = bloquees.length > 0
  const depotPossible = adressage.isSuccess && !adressage.isFetching && complet && !depotBloque
  const envoyer = useMutation({
    mutationFn: () => postCourrierDemande(dest.map((d) => d.idu), corps, modele, recapCommunes(), rattach ?? undefined),
    onSuccess: (d) => { setDemande(d); qc.invalidateQueries({ queryKey: ['courrier-demandes'] }); qc.invalidateQueries({ queryKey: ['pipeline'] }) },
  })
  const apercuPdf = async () => {
    const first = dest[0]; if (!first) return
    setPdfBusy(true); setPdfErr(null)
    try { await courrierPdf(first.idu, modele, corps || '(aperçu)') }
    catch (e) { setPdfErr(e instanceof ApiError && e.status === 422 && e.detail ? e.detail : 'Le téléchargement du PDF a échoué. Réessayez.') }
    finally { setPdfBusy(false) }
  }

  // CHASSE-APP-FIX-2 (point 4 S) — l'étape 2 s'appelle « Relecture », pas « Rédaction » : elle ne
  // contient aucun champ de saisie, seulement la lettre générée automatiquement, en lecture (décision
  // Vic : renommer plutôt qu'ajouter une saisie libre).
  const STEPS: [1 | 2 | 3, string][] = [[1, 'Destinataires'], [2, 'Relecture'], [3, 'Envoi']]

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      <Banner>Un <b>service d'envoi</b> : vous préparez vos courriers (destinataires + relecture), LABUSE
        <b> les imprime, les affranchit et les poste</b>. Adressage générique — aucune identité
        de propriétaire particulier.
        {/* RETOURS-25 (pt 13) — prix et délai LUS DE LA CONFIG (/courrier/statut), jamais écrits en dur. */}
        {statut.data?.tarif_unitaire_eur != null && (
          <> <b>{statut.data.tarif_unitaire_eur.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} € par courrier</b>,
            impression, enveloppe et affranchissement compris{statut.data.delai_jours ? <> · envoi sous {statut.data.delai_jours} jours</> : null}.</>
        )}</Banner>
      {/* OUTILS-FIX-4 D1/D2 — ÉTAT DU SERVICE + PLAFOND DU JOUR, à l'ouverture, avant toute saisie.
          CHASSE-APP-FIX-2 (point 1) — REVIENT sur RECETTE-1 R27 : tant que /courrier/statut renvoie
          disponible:false, on AFFICHE la raison du serveur (le fournisseur est un bouchon ; la demande
          est seulement enregistrée). Sans ça, le client lisait un tarif + « Demander l'envoi » et
          croyait que sa lettre partait. Disponible → carte verte + plafond ; indisponible → raison. */}
      {statut.data?.disponible ? (
        <div data-courrier-etat className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-lg border border-line-2 bg-surface-2 px-3 py-1.5 text-[11px]">
          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-mint" />
            <span className="text-mint">Service d’envoi disponible</span>
          </span>
          {statut.data.plafond_jour != null && (
            <span data-courrier-plafond className="whitespace-nowrap text-txt-mut">Plafond du jour : <b className="tnum text-txt">{statut.data.reste_jour}</b>/{statut.data.plafond_jour} restant{(statut.data.reste_jour ?? 0) > 1 ? 's' : ''}</span>
          )}
        </div>
      ) : null}
      {/* RECETTE-OUTILS-2 (R7) — bandeau « La demande est enregistrée — LABUSE procède à l'envoi. »
          retiré (l'envoi est fait à la main par LABUSE ; inutile d'afficher un statut de service). */}
      {/* stepper 3 étapes */}
      <div className="flex items-center gap-1 text-[10px]">
        {STEPS.map(([n, l], i) => (
          <div key={n} className={`flex items-center gap-1 ${step >= n ? 'text-mint' : 'text-txt-dim'}`}>
            {/* OUTILS-P1-1 LOT3 (pt 11) — UN SEUL chiffre : la pastille porte le numéro (ou ✓), le texte ne
                le répète plus (« ③ 3 · Envoi » → « ③ Envoi »). */}
            <span className={`flex h-4 w-4 items-center justify-center rounded-full border text-[9px] ${step >= n ? 'border-mint' : 'border-line-2'}`}>{step > n ? '✓' : n}</span>
            {l}{i < 2 && <span className="text-txt-dim">›</span>}
          </div>
        ))}
      </div>

      {step === 1 && (
        <div className="flex min-h-0 flex-1 flex-col gap-2">
          {/* RETOURS-25 (pt 13) — phrase « Les parcelles à démarcher — une barre… » retirée. */}
          <ParcelInput dataAttr="courrier-idu" placeholder="Adresse, IDU ou réf. BW0917"
            onPick={ajouter} />
          {/* LOT7 — l'import Assemblage passe UNIQUEMENT par le pont one-shot « Préparer les courriers (n) »
              (Assemblage → courrierPrefillIdus, consommé au montage ci-dessus). L'ancien bouton lisait le
              `msel` DURABLE (sélection d'assiette qui survivait au changement d'outil) → compteur fantôme
              « Importer depuis Assemblage (118) » sans import demandé. Supprimé : plus de lecture durable. */}
          {dest.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {dest.map((d) => (
                <span key={d.idu} data-courrier-dest className="flex items-center gap-1.5 rounded-lg border border-mint/50 bg-surface-2 px-2 py-1 text-[11px]">
                  <span className="font-mono text-txt">{iduCourt(d.idu)}</span>
                  {d.commune && <span className="text-txt-dim">{d.commune}</span>}
                  <button onClick={() => retirer(d.idu)} className="text-txt-dim hover:text-st-ecartee" aria-label="Retirer">✕</button>
                </span>
              ))}
            </div>
          )}
          {/* OUTILS-S2 Lot B — terrain nu / sans adresse : aucun occupant à qui écrire → ajout refusé,
              renvoi vers le Courrier SPF (ouvre la fiche, qui porte le pli SPF d'identification). */}
          {ajoutBloque && (
            <div data-courrier-ajout-bloque className="rounded-lg border border-st-ecartee/50 bg-st-ecartee/[0.06] px-3 py-2 text-[11px] leading-snug text-txt-mut">
              <span className="text-st-ecartee">⛔ {iduCourt(ajoutBloque.idu)} — </span>
              {ajoutBloque.code === 'nu'
                ? 'Terrain nu, aucun occupant à qui écrire'
                : ['inconnue', 'disparue'].includes(ajoutBloque.code) ? ajoutBloque.motif
                : 'Aucune adresse d’envoi (aucun occupant joignable)'}
              {!['inconnue', 'disparue'].includes(ajoutBloque.code) && <> — passez par le <b className="text-txt-mut">Courrier SPF</b> pour identifier le propriétaire.</>}
              {!['inconnue', 'disparue'].includes(ajoutBloque.code) && (
                <button data-courrier-spf-lien onClick={() => select(ajoutBloque.idu)}
                  className="mt-1 block text-mint hover:underline">Ouvrir la fiche (Courrier SPF) →</button>
              )}
            </div>
          )}
          <p className="text-[10px] text-txt-dim">{dest.length} destinataire{dest.length > 1 ? 's' : ''} — un courrier par parcelle.</p>
          <Bouton niveau="primaire" ton="vert" data-courrier-next onClick={() => dest.length && setStep(2)} disabled={dest.length === 0 || ajoutsEnCours > 0}
            className="mt-auto">{ajoutsEnCours ? 'Vérification des destinataires…' : 'Relire ›'}</Bouton>
        </div>
      )}

      {step === 2 && (
        <div className="flex min-h-0 flex-1 flex-col gap-2">
          <p className="text-[10.5px] text-txt-mut">
            Lettre <b className="text-txt">générée automatiquement</b> à partir des données réelles de la
            parcelle — un courrier par destinataire, adapté à ses faits. Aperçu du 1ᵉʳ destinataire :
          </p>
          {apercu.isLoading && <Squelette lignes={4} />}
          {apercu.isError && <ErrorState message="Impossible de charger la lettre." retry={() => apercu.refetch()} />}
          {apercu.data && (
            <>
              <div data-courrier-apercu className="min-h-[160px] flex-1 overflow-auto whitespace-pre-wrap rounded-lg border border-line-2 bg-surface-3 px-3 py-2 text-[11px] leading-snug text-txt">
                {apercu.data.recto}
              </div>
              {apercu.data.verso.length > 0 && (
                <details className="rounded-lg border border-line-2 bg-surface-2 px-3 py-1.5 text-[10.5px] text-txt-mut">
                  {/* RECETTE-OUTILS-1 (point 46) — doublon de titre retiré : le libellé du dépliant
                      devient neutre (« Au dos ») ; le seul titre « Synthèse de la parcelle » est celui
                      du verso lui-même (généré côté serveur). */}
                  <summary className="cursor-pointer text-txt-dim">Au dos</summary>
                  <div className="mt-1 whitespace-pre-wrap">{apercu.data.verso.join('\n')}</div>
                </details>
              )}
            </>
          )}
          {/* RETOURS-23 (pt 1) — « ← Retour » interne retiré : le bouton unique du haut recule d'une étape. */}
          <div className="flex gap-2">
            <Bouton niveau="primaire" ton="vert" data-courrier-next onClick={() => setStep(3)} disabled={!apercu.isSuccess || !apercu.data.ouverture || corps.trim().length < 10}
              className="flex-1">Vérifier l'envoi ›</Bouton>
          </div>
        </div>
      )}

      {step === 3 && (
        <div className="flex min-h-0 flex-1 flex-col gap-2">
          {/* récap */}
          <div className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px]">
            <div className="flex justify-between"><span className="text-txt-mut">Courriers</span><b className="tnum text-txt">{dest.length}</b></div>
            <div className="flex justify-between gap-2"><span className="text-txt-mut">Communes</span><span className="text-right text-txt">{recapCommunes() ? insecTiret(recapCommunes()) : '—'}</span></div>
          </div>

          {/* COURRIER-2 Lot 2 — ADRESSAGE par destinataire : Destinataire · Adresse d'envoi · Bien concerné.
              Aucune substitution silencieuse : un blocage (nu / sans adresse / opposition) porte son motif. */}
          <div data-courrier-adressage className="flex flex-col gap-1.5">
            {adressage.isLoading && <Squelette lignes={2} />}
            {(adressage.isError || (adressage.isSuccess && !complet)) && (
              <ErrorState message="La vérification des destinataires est incomplète." retry={() => adressage.refetch()} />
            )}
            {resolutions.map((r) => (
              <div key={r.idu} data-courrier-resolution={r.idu}
                className={`rounded-lg border px-3 py-2 text-[11px] ${r.bloque ? 'border-st-ecartee/50 bg-st-ecartee/[0.06]' : 'border-line-2 bg-surface-2'}`}>
                {r.bloque ? (
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-mono text-txt-mut">{r.bien.reference}{r.bien.commune ? ` · ${insecTiret(r.bien.commune)}` : ''}</span>
                    <span data-courrier-motif className="text-right text-st-ecartee">⛔ {r.motif}</span>
                  </div>
                ) : (
                  <div className="flex flex-col gap-0.5">
                    <div className="flex justify-between gap-2"><span className="text-txt-mut">Destinataire</span><span className="text-right text-txt">{insecTiret(r.destinataire)}</span></div>
                    <div className="flex justify-between gap-2"><span className="text-txt-mut">Adresse d’envoi</span><span className="text-right text-txt">{insecTiret(r.adresse_envoi)}</span></div>
                    <div className="flex justify-between gap-2"><span className="text-txt-mut">Bien concerné</span><span className="text-right text-txt-dim">{insecTiret(r.bien.adresse ?? r.bien.reference)} · {r.bien.reference}</span></div>
                    {/* OUTILS-P1-1 LOT3c (pt 5) — « au siège social déclaré » n'est PAS répété : la mention
                        n'est affichée que si elle n'est pas DÉJÀ dans le libellé du destinataire. */}
                    {r.mention && !String(r.destinataire ?? '').includes(r.mention) && <div className="text-[10px] text-txt-dim">{r.mention}</div>}
                  </div>
                )}
              </div>
            ))}
            {depotBloque && (
              <p data-courrier-bloque className="text-[10.5px] text-st-ecartee">
                {bloquees.length} pli{bloquees.length > 1 ? 's' : ''} bloqué{bloquees.length > 1 ? 's' : ''} — retirez-le{bloquees.length > 1 ? 's' : ''} pour déposer.
              </p>
            )}
          </div>

          {/* OUTILS-S2 Lot B (décision Vic) — ligne de prix DISCRÈTE avant le bouton : N × tarif unitaire
              = total TTC. Tarif lu du back (config/param admin), jamais codé ici. Repli honnête si absent.
              CHASSE-APP-FIX-2 (point 1) — la ligne de prix (prestation en cours : impression + affranch. +
              suivi) ne s'affiche QUE si le service est disponible ; sinon la raison (bandeau du haut) dit
              que la demande est seulement enregistrée — on ne facture pas une prestation qui n'a pas lieu. */}
          {!demande && statut.data?.disponible && (
            <p data-courrier-tarif className="text-[10.5px] leading-snug text-txt-dim">
              {statut.data?.tarif_unitaire_eur != null ? (
                <>{dest.length} courrier{dest.length > 1 ? 's' : ''} × {fmtEur2(statut.data.tarif_unitaire_eur)} = <b className="text-txt-mut">{fmtEur2(statut.data.tarif_unitaire_eur * dest.length)} TTC</b> — impression, mise sous pli, affranchissement, suivi.</>
              ) : 'Tarif communiqué sous 24 h ouvrées.'}
            </p>
          )}
          {/* OUTILS-P1-1 LOT3 (pt 12) — ligne « Total » (nombre de courriers × prix unitaire) JUSTE au-dessus
              du bouton, dès que le prix est connu. Montant ESTIMÉ (le prestataire confirme avant envoi) —
              distinct de la ligne détaillée ci-dessus, gated sur la disponibilité du service. */}
          {!demande && statut.data?.tarif_unitaire_eur != null && (
            <div data-courrier-total className="flex items-baseline justify-between gap-2 border-t border-line pt-1.5 text-[11.5px]">
              <span className="font-medium text-txt">Total</span>
              <span className="font-mono tabular-nums text-txt-hi">{dest.length} × {fmtEur2(statut.data.tarif_unitaire_eur)} = <b>{fmtEur2(statut.data.tarif_unitaire_eur * dest.length)}</b></span>
            </div>
          )}
          {!demande ? (
            // OUTILS-P1-1 (pt 10) — le bouton dit ce qui se passe VRAIMENT : on DÉPOSE une demande d'envoi
            // (LABUSE la traite à la main), on n'envoie pas le courrier d'un clic.
            <Bouton niveau="primaire" ton="vert" data-courrier-demander onClick={() => { if (!envoyer.isPending) envoyer.mutate() }} disabled={!depotPossible}
              loading={envoyer.isPending} loadingLabel="Dépôt de la demande…">
              {depotBloque ? 'Dépôt bloqué — voir les motifs' : "Déposer une demande d'envoi"}</Bouton>
          ) : (
            // OUTILS-1 A4/B6 — la confirmation porte la RÉFÉRENCE de la demande et renvoie vers le suivi.
            // RECETTE-4 — plus de numéro séquentiel « Demande n° 2 » : une référence NON séquentielle
            // (lettres + date), servie par le back (`reference` = C-DDMM-XX). Repli sur rang/id si absente.
            <div data-courrier-confirm className="rounded-lg border border-line-2 bg-mint/[0.05] px-3 py-2 text-[11px] leading-snug text-txt-mut">
              {/* OUTILS-P1-1 (pt 10) — l'écran dit l'ÉTAT RÉEL : « Demande reçue », puis l'état servi par
                  le back (À déposer → Déposé → Envoyé). « Déposé »/« Envoyé » n'apparaissent qu'une fois le
                  pli EFFECTIVEMENT posté par LABUSE — jamais au moment de la demande. */}
              <b className="text-mint">✓ Demande reçue — {demande.reference ?? `n° ${demande.rang_compte ?? demande.id}`}.</b>
              {' '}
              <span data-courrier-etat-reel className="text-txt-mut">État : <b className="text-txt">{COURRIER_STATUT_LIBELLE[demande.statut] ?? demande.statut}</b>.</span>
              <span className="mt-1 block text-[10px] text-txt-dim">LABUSE dépose puis poste le courrier ; l’état passe à « Déposé » puis « Envoyé » seulement une fois le pli effectivement posté.</span>
              {/* OUTILS-S2 Lot B — le MÊME montant qu'à l'étape 3 est repris ici.
                  CHASSE-APP-FIX-2 (point 1) — tant que le service est un bouchon, on ne reprend PAS la
                  prestation tarifée : la raison serveur dit que la demande est seulement enregistrée. */}
              {/* RECETTE-OUTILS-2 (R7) — plus de « La demande est enregistrée — LABUSE procède à l'envoi. »
                  (le « ✓ Demande transmise » + « Projets → Mes courriers » suffisent). */}
              {statut.data && !statut.data.disponible
                ? ''
                : statut.data?.tarif_unitaire_eur != null
                ? <> {demande.n} courrier{demande.n > 1 ? 's' : ''} × {fmtEur2(statut.data.tarif_unitaire_eur)} = <b className="text-txt-mut">{fmtEur2(statut.data.tarif_unitaire_eur * demande.n)} TTC</b> — impression, mise sous pli, affranchissement et suivi compris.</>
                : ' LABUSE vous rappelle sous 24 h ouvrées avec le tarif — impression, mise sous pli, affranchissement et suivi compris.'}
              <span className="mt-1.5 block text-[10.5px] text-txt-dim">Retrouvez vos demandes dans <b className="text-txt-mut">Projets → Mes courriers</b>.</span>
            </div>
          )}
          {envoyer.isError && <ErrorState message="La demande n'a pas pu être transmise — réessayez." retry={depotPossible ? () => envoyer.mutate() : undefined} />}

          {/* aperçu PDF de RELECTURE (secondaire) — corps rempli pour le 1er destinataire */}
          <Bouton niveau="lien" data-courrier-pdf onClick={apercuPdf} disabled={pdfBusy || dest.length === 0} className="self-start">
            {pdfBusy ? 'Génération…' : '⬇ Télécharger l’aperçu PDF (relecture)'}</Bouton>
          {pdfErr && <p data-courrier-pdf-err className="text-[10.5px] text-st-ecartee">{pdfErr}</p>}

          {/* RECETTE-OUTILS-1 (point 47) — encart « Vos demandes » retiré du Courrier : les demandes se
              voient depuis Projets (« Projets → Mes courriers »). */}

          {/* RETOURS-23 (pt 1) — « ← Retour » interne retiré : le bouton unique du haut recule à l'étape 2. */}
        </div>
      )}
    </div>
  )
}

/* ───────────────────────────── M10 — DUE DILIGENCE ───────────────────────────── */

// Exporté pour test (le flux « Un lot » est le cœur du mandat PIEGES).
export function M10() {
  // PIEGES-RISQUES-2 (Lot A) — « un lot » = l'UNION des contraintes des parcelles, lues par la MÊME
  // fonction que « une parcelle » (couches en direct). Plus de score de risque ni de checklist cascade :
  // l'outil ne dépend plus de l'ancien scoring. Chaque contrainte porte « N parcelles sur M ».
  const [lot, setLot] = useState<string[]>([])
  const [paste, setPaste] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const setCourrierPrefillIdus = useApp((s) => s.setCourrierPrefillIdus)
  const setModule = useApp((s) => s.setModule)
  // PIEGES-RISQUES-1 pt2 — ajouter une parcelle au lot AMÈNE la carte dessus (zoom + surbrillance de la
  // DERNIÈRE ajoutée), même geste que la barre « une parcelle » (select(null) avant focusParcelle, O1/Permis).
  const select = useApp((s) => s.select)
  const focusParcelle = useApp((s) => s.focusParcelle)
  // O6(b) — n'ajoute QUE des références cadastrales résolues (IDU complet ou SECTION+NUMÉRO).
  // Une adresse brute non rattachée à une parcelle NE DOIT JAMAIS entrer dans le lot comme chip.
  const ajouter = (v: string) => {
    const t = iduComplet(v).toUpperCase(); if (!t) return
    if (!estIdu(t)) return   // pas une référence cadastrale (ex. adresse brute) → ignorée
    setMsg(null)
    setLot((l) => l.includes(t) ? l : [...l, t])
    select(null); focusParcelle(t)   // PIEGES-RISQUES-1 pt2 — zoom sur la dernière ajoutée
  }
  const ajouterListe = () => {
    paste.split(/[\n,;]+/).map((x) => x.trim()).filter(Boolean).forEach(ajouter)
    setPaste('')
  }
  const retirer = (t: string) => setLot((l) => l.filter((x) => x !== t))
  // RECETTE-OUTILS-1 (T4) — clic carte (MapView pose carteOutilIdu quand l'outil « risques » est actif)
  // → on AJOUTE au lot, exactement comme une saisie, puis on consomme le signal.
  const carteOutilIdu = useApp((s) => s.carteOutilIdu)
  const setCarteOutilIdu = useApp((s) => s.setCarteOutilIdu)
  useEffect(() => {
    if (carteOutilIdu) { ajouter(carteOutilIdu); setCarteOutilIdu(null) }
  }, [carteOutilIdu])   // eslint-disable-line react-hooks/exhaustive-deps
  const run = useMutation({ mutationFn: () => modDueDiligence(lot.join('\n')) })
  const d = run.data
  const iduxResolus = (d?.parcelles ?? []).map((p) => p.idu)
  return (
    // O6(c) — le PANNEAU ENTIER scrolle (le wrapper d'outil est overflow-hidden).
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      <Banner>Passez plusieurs parcelles au crible d'un coup : la même lecture des couches que « Une
        parcelle », mais réunie — chaque contrainte est listée une fois, avec le nombre de parcelles du
        lot qu'elle touche. Ajoutez-les en tapant une adresse ou un IDU, ou en cliquant la carte.</Banner>
      {/* BARRE UNIQUE (SOCLE) + « + Ajouter » → chips du lot */}
      <div className="flex flex-col gap-1.5 rounded-lg border border-line-2 bg-surface-2 px-2.5 py-2">
        <ParcelInput dataAttr="diligence-idu" cadre={false} placeholder="Adresse, IDU ou réf. BW0917"
          onPick={ajouter}
          onAddress={() => setMsg("Cette adresse n'a pas de parcelle rattachée — saisissez un IDU ou cliquez la parcelle sur la carte.")} />
        {msg && <p data-diligence-msg className="text-[10.5px] leading-snug text-st-creuser">{msg}</p>}
        <details className="text-[10.5px] text-txt-dim">
          <summary className="cursor-pointer hover:text-txt-mut">ou collez une liste (une par ligne)</summary>
          <div className="mt-1.5 flex flex-col gap-1.5">
            <textarea data-diligence-paste value={paste} onChange={(e) => setPaste(e.target.value)} rows={3}
              placeholder={'97415000AC0253\nAC0254\nBK 63…'}
              className="rounded-lg border border-line-2 bg-surface-3 px-2 py-1.5 font-mono text-[10.5px] text-txt focus:outline-none" />
            <Bouton niveau="secondaire" ton="vert" data-diligence-add onClick={ajouterListe} disabled={!paste.trim()} className="self-start">+ Ajouter la liste</Bouton>
          </div>
        </details>
      </div>

      {/* LA LISTE DU BAS — chips retirables (le lot en cours) */}
      {lot.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {lot.map((t) => (
            <span key={t} data-diligence-chip className="flex items-center gap-1.5 rounded-lg border border-mint/50 bg-surface-2 px-2 py-1 font-mono text-[10.5px] text-txt">
              {t.length >= 14 ? t.slice(8) : t}
              <button onClick={() => retirer(t)} className="text-txt-dim hover:text-st-ecartee" aria-label="Retirer">✕</button>
            </span>
          ))}
        </div>
      )}
      <p className="text-[10px] text-txt-dim">{lot.length} référence{lot.length > 1 ? 's' : ''} dans le lot.</p>

      <Bouton niveau="primaire" ton="vert" data-diligence-analyser onClick={() => lot.length && !run.isPending && run.mutate()} disabled={lot.length === 0}
        loading={run.isPending} loadingLabel="Analyse…">
        {`Analyser le lot (${lot.length})`}
      </Bouton>
      {d && (
        <>
          <p className="text-[11px] text-txt-dim">
            <b className="text-txt-hi">{d.n_trouvees}</b> parcelle{d.n_trouvees > 1 ? 's' : ''} sur {d.n_demandes} · {' '}
            <b className="text-txt-hi">{d.contraintes.length}</b> contrainte{d.contraintes.length > 1 ? 's' : ''} distincte{d.contraintes.length > 1 ? 's' : ''}
          </p>
          {/* références non résolues — dites, jamais avalées */}
          {d.erreurs.length > 0 && (
            <div data-diligence-erreurs className="rounded-lg border border-st-ecartee/40 bg-st-ecartee/10 px-3 py-2 text-[10.5px] text-st-ecartee">
              {d.erreurs.length} référence{d.erreurs.length > 1 ? 's' : ''} introuvable{d.erreurs.length > 1 ? 's' : ''} : {d.erreurs.join(', ')}
            </div>
          )}
          {/* NON COUVERT reporté sur le LOT (source unique servitudes.NON_COUVERT) — jamais un « RAS » muet. */}
          {(d.non_couvert ?? []).length > 0 && (
            <div data-diligence-noncouvert className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2">
              <p className="label-caps text-[9.5px]">Non couvert par la base — à vérifier ailleurs (vaut pour tout le lot)</p>
              <div className="mt-1 space-y-0.5">
                {d.non_couvert.map((n, i) => <p key={i} className="text-[10.5px] leading-snug text-txt-mut">○ {n}</p>)}
              </div>
            </div>
          )}
          {/* UNION PAR CONTRAINTE — même carte que « Une parcelle » (catégorie · Sourcé · source·date · effet),
              + badge « N parcelles sur M ». Les libellés/source/date sont ceux du mode parcelle, à l'identique. */}
          <div className="flex flex-col gap-1.5">
            {d.contraintes.map((c, k) => (
              <div key={k} data-diligence-contrainte className="rounded-lg bg-surface-3 px-3 py-2 shadow-elev-1">
                <div className="flex flex-wrap items-baseline gap-1.5">
                  <b className="text-[11.5px] text-txt-hi">{c.categorie}</b>
                  <span className="rounded-full border border-mint/40 bg-mint/10 px-1.5 text-[8.5px] font-medium text-mint">Sourcé</span>
                  <span className="text-[9.5px] text-txt-dim">{c.source}{c.date ? ` · ${c.date}` : ''}</span>
                  <span data-diligence-part className="ml-auto rounded-full bg-surface-2 px-1.5 py-0.5 text-[9.5px] text-txt-mut">
                    {c.n_parcelles} parcelle{c.n_parcelles > 1 ? 's' : ''} sur {d.n_parcelles}
                  </span>
                </div>
                <p className="mt-1 text-[11px] leading-snug text-txt">{c.effet}</p>
              </div>
            ))}
            {d.n_trouvees > 0 && d.contraintes.length === 0 && (
              <p className="rounded-lg bg-surface-2/60 px-3 py-2 text-[11px] text-txt-mut">
                Aucune contrainte dormante détectée sur les {d.n_trouvees} parcelle{d.n_trouvees > 1 ? 's' : ''} du lot (couches ingérées).</p>
            )}
          </div>
          {/* PONT COURRIER — le lot s'exporte vers l'outil Courrier pré-rempli (courrierPrefillIdus). */}
          {iduxResolus.length > 0 && (
            <Bouton niveau="secondaire" ton="vert" data-diligence-courrier
              onClick={() => { setCourrierPrefillIdus(iduxResolus); setModule('courriers') }}>
              ✉ Préparer les courriers ({iduxResolus.length})
            </Bouton>
          )}
        </>
      )}
    </div>
  )
}


/* ───────────────────── OUTIL « RISQUES » (M137-T) — fusion O5 + M10 ─────────────────────
   Deux outils répondaient à la MÊME question (« qu'est-ce qui cloche ? ») avec deux forces.
   Ils fusionnent en UN, deux entrées :
     A — « une parcelle » : lecture géométrique directe + SUP→effet + source/date + NON COUVERT (O5) ;
     B — « un lot »        : jusqu'à 60 parcelles, risque + checklist + PDF + propriétaire (M10),
                             avec le bloc NON COUVERT reporté (fin du RAS muet à l'échelle du lot).
   Le nom ne promet pas l'exhaustivité (pas de « contrôle complet » / « due diligence »). */
function Risques() {
  const selectedIdu = useApp((s) => s.selectedIdu)
  // RETOURS-15 B8 (P14) — le mode « Un lot » est RETIRÉ : l'outil ne fait plus que « Une parcelle »
  // (plus de bascule d'entrée). M10 (le flux lot) reste exporté pour son test unitaire, mais n'est
  // plus câblé à l'outil.
  return <O5Servitudes key={selectedIdu ?? 'o5'} />
}


const COMPONENTS: Record<string, () => JSX.Element> = {
  // §3 — outil « Permis » unifié : `permis` (radar, carte au menu) ET `promesses` (filtre « Au point
  // mort », clé ALIASÉE hidden) résolvent le MÊME composant M03. `promesses` ouvre le filtre pré-actif
  // (deep-link/copilote/QA inchangés). Composant M04 autonome supprimé (absorbé).
  // RETOURS-4 S7 — « patrimoine » ouvre l'outil FUSIONNÉ (onglets possède/construit) ; « veille-promoteurs »
  // (hidden au menu) redirige vers le MÊME outil, onglet « Ce qu'ils construisent » (redirection conservée).
  patrimoine: ScanPatrimoine, permis: M03, promesses: M03,
  'veille-promoteurs': () => <ScanPatrimoine defaultTab="construit" />,
  // M137-N (Vic 20/08/2026) : 'bailleur' (M06) et 'fantome' (M07) retirés du produit (DORMANT) —
  // plus câblés au menu. Composants M06/M07 conservés au dépôt (exportés, cf. leur en-tête).
  // M137-T — 'duediligence' (M10) et 'o5-servitudes' (O5) fusionnés dans l'outil « risques ».
  temps: M08, courriers: M09, risques: Risques,
  // COMPARAISON (refonte) — « comparer » devient un outil ANCRÉ : ModulePanel monte son panneau gauche
  // (stepper + chips + « Comparer (n/3) »), la carte reste active à droite, le tableau s'ouvre en overlay.
  comparer: CompareModule,
  // Retiré du produit le 21/08/2026 (DORMANT) : 'zan' (M17, Simulateur ZAN) — enveloppe communale
  // (+ budget en %) déplacée dans l'outil Communes ; signal parcelle = doublon fiche ; liste morte.
  assemblage: M16, programme: M22,
  // Baromètre retiré du menu → clé 'barometre' ALIASÉE vers Communes (l'onglet Évolution y vit) :
  // aucun lien mort (deep-link/copilote historique). M18 reste importé, réutilisé par cet onglet.
  barometre: Communes,
  // M137-Z — outil « Communes » : fusion Marché (MU1) · Comparateur (O6) · Rareté (O9). La Vélocité (M05)
  // est SUPPRIMÉE (OUTIL-PERMIS-FIX-5 : délai jamais mesuré, non montré).
  // Les 3 clés absorbées ('marche', 'o6-comparateur', 'o9-rarete') sont retirées du menu ;
  // leurs composants (MarcheCommune, O6Comparateur, O9Rarete) restent au dépôt, réutilisés par Communes.
  communes: Communes,
  // M137-P — les 3 outils PLU (simulplu · verif-procedure · plu-annuaire) fusionnés dans le hub « plu ».
  plu: Plu,
  // M137-K (Vic 20/08/2026) : 'scoring-v2' (Radar des ventes) retiré du produit (DORMANT) —
  // recouvre l'Analyse LABUSE. Composant ScoringV2Module + endpoints /v2/* conservés au dépôt.
  // DENSIFIER-PLI (PISCINES-2 Lot B) — 'renouvellement' (Densifier l'existant) retiré du menu et plié
  // dans le filtre Capacité (« Déjà bâti » + « SDP restante »).
  'prospection-solaire': ProspectionSolaire,
  // OUTILS-MUSCLER-1 Lot A — « Successions » (parcel_veille_succession, succession PROBABLE jamais
  // « en succession »). Ponts : Courrier/Comparer sur sélection, « Assembler → » par carte (Lot B).
  successions: Successions,
  // OUTILS-MUSCLER-3 — « Blocs fonciers » : les assiettes CONTIGUËS d'un même propriétaire PM
  // (parcel_blocs, batch blocs-build). PM seulement (particuliers hors périmètre). Ponts : Courrier
  // (sélection), Scan patrimoine (SIREN) et Assembler (les IDU du bloc) par carte.
  'blocs-fonciers': Blocs,
  // ÉTUDE DE ZONE Z4 — l'outil de chalandise (isochrones IGN + INSEE/SIRENE/BPE).
  'etude-zone': EtudeZone,
  // ANNONCE-1 — « Analyser une annonce » : rendu EN PLEINE HAUTEUR (voir `bare` ci-dessous) pour porter
  // son propre en-tête à 3 écrans (entrée / rapport parcelle / rapport lien), un seul Retour par écran.
  'analyser-annonce': AnalyserAnnonce,
  // ETUDIER-BIEN-2 (Lot C) — l'outil « Étudier un bien » (clé 'scoreur-adresse', EtudierBien) est
  // SUPPRIMÉ : ses 3 faits de marché uniques vivent dans la §Marché de la fiche (Lot A), l'entrée par
  // adresse dans la barre de recherche → fiche. Ne reste que la CALCULETTE FONCIÈRE (M23), restaurée
  // en hôte minimal du <Calculette> partagé (CalculetteFonciere) — clé résolvante, ouverte par la fiche
  // §11 / Constructibilité / RadarView / copilote via calcPrefill (jamais un 404). Le composant
  // EtudierBien et le binding front scoreurAdresse sont retirés ; l'endpoint /scoreur-adresse (dormant,
  // partage `_geocode`) reste au dépôt.
  // Retiré du produit le 21/08/2026 (DORMANT) : 'o7-carnet' (Suivi de secteur) — le vrai suivi = la
  // Veille. Composant O7Carnet conservé au dépôt ; endpoints /carnet-secteur vivants.
  // Retiré du produit le 21/08/2026 (DORMANT) : 'o10-bascules' (Quoi de neuf) — plus monté. Composant
  // O10Bascules conservé au dépôt (exporté) ; son endpoint /events reste vivant (cloche de notifications).
  'calculette-fonciere': CalculetteFonciere,
  // K3 (rattrapage KelFoncier) — calculette « Taxe d'aménagement ». Marche à vide ; s'ouvre aussi
  // depuis une parcelle sélectionnée (getTaxePrefill : commune + zone en référence, surface saisie).
  'taxe-amenagement': TaxeAmenagement,
  gabarit: Gabarit,   // GABARIT-1 — résout la clé (carte masquée) ; s'ouvre sur fixtures / deep-link admin
  // PAGE-ACQUEREUR-1 — « Page acquéreur » : document plein écran (en-tête propre, thème clair) → monté
  // en mode « bare » ci-dessous (comme analyser-annonce), sans le panneau 320px ni l'en-tête sombre.
  'page-acquereur': PageAcquereur,
  // COCORICO-3 lot 1 — « ERP · état des risques » : panneau standard (DA app), ParcelInput + listes
  // Géorisques + PDF officiel. Ouvert depuis la carte Études et le bouton ERP de la fiche (§Risques).
  erp: ERP,
  // RETOURS-3 R5 — « Mon secteur » est hidden au menu (fusionné dans « Étudier un bien »), mais la clé
  // reste RÉSOLVANTE ici : deep-link/copilote historique ouvrent toujours l'outil autonome (redirection conservée).
  'mon-secteur': MonSecteur,   // SECTEUR-1 (S1)
  // 'veille-promoteurs' est mappé plus haut (→ ScanPatrimoine, onglet construit) — RETOURS-4 S7.
  // RADAR-CATÉGORIE (T1) — 'radar' n'est plus un module du panneau Outils : c'est la view 'radar'
  // (catégorie plein écran, RadarView). Ancien composant RadarClient supprimé.
}

// DA-FIX-2 Lot 1 (DA-011) — LE retour du panneau outil, un seul composant `<Retour/>` en haut à gauche.
// Après un pont (pile `outilRetour` non vide) il restitue l'outil de DÉPART (« ← [outil de départ] ») ;
// sinon il ramène au menu Outils (« ← Outils »). Remplace l'ancien fil « ← Outils » ET l'ancien
// `RetourOutil` post-pont (deux mécanismes fusionnés en un).
function PanelRetour() {
  const stack = useApp((s) => s.outilRetour)
  const sousRetour = useApp((s) => s.outilSousRetour)
  const retourOutil = useApp((s) => s.retourOutil)
  const toggleOutils = useApp((s) => s.toggleOutils)
  const top = stack.length ? stack[stack.length - 1] : null
  // RETOURS-23 (pt 1) — UN SEUL bouton de retour, toujours « ← Retour ». Priorité : (1) reculer d'un
  // niveau DANS l'outil (sous-écran → liste des chemins) si l'outil a posé un retour interne ;
  // (2) dépiler un pont (outil de départ) ; (3) fermer l'outil (menu Outils). Les « ← Retour » internes
  // des outils sont retirés : ils passent tous par ici.
  const onClick = sousRetour ?? (top ? retourOutil : toggleOutils)
  return <Retour label="Retour" onClick={onClick} />
}

export function ModulePanel() {
  // OUTILS-P0-1 (#1) — abonnement CIBLÉ (sélecteurs) et non plus au store ENTIER (`useApp()`) : le
  // panneau ne se ré-abonnait à tout le store que pour lire `module`/`setModule`, si bien qu'il re-rendait
  // à CHAQUE écriture du store (dont `outilSousRetour`, posé par chaque outil). Couplé à un retour recréé
  // à chaque rendu, cela faisait boucler Prospection solaire. On ne re-rend plus que quand `module` change.
  const module = useApp((s) => s.module)
  const setModule = useApp((s) => s.setModule)
  const def = MODULES.find((m) => m.key === module)
  // M6.1 item 3 : Échap ferme le panneau (cohérent fiche/contexte). La fiche et les
  // tiroirs gardent la priorité : si l'un d'eux est ouvert, c'est LUI qu'Échap ferme.
  // Phase CAPTURE : il faut lire l'état AVANT que le handler de la fiche (bulle,
  // Fiche.tsx) ne fasse select(null) — sinon, fiche montée avant le panneau = un seul
  // Échap fermerait les deux d'un coup (zustand est synchrone).
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      const st = useApp.getState()
      // COMPARAISON : tant que le TABLEAU est ouvert, Échap le ferme (ComparePanel) — on ne recule pas
      // l'outil par-dessous. Le 2ᵉ Échap (tableau fermé) reculera l'outil.
      if (st.selectedIdu || st.sourceLine || st.tool || st.compareOpen) return
      // DA-FIX-2 Lot 1 (DA-012) : Échap RECULE, il ne FERME plus. RETOURS-23 (pt 1) — même priorité
      // que le bouton : d'abord reculer DANS l'outil (sous-écran → chemins), puis dépiler un pont,
      // puis menu Outils. La croix ✕ reste le seul geste de fermeture du panneau.
      if (st.outilSousRetour) st.outilSousRetour()
      else if (st.outilRetour.length) st.retourOutil()
      else st.toggleOutils()
    }
    window.addEventListener('keydown', h, true)
    return () => window.removeEventListener('keydown', h, true)
  }, [])
  if (!def) return null
  const Body = COMPONENTS[def.key]
  // RECETTE-4 (T1 — racine) — changer d'outil doit VIDER tout l'état de l'outil quitté. Le store le fait
  // déjà (setModule remet selectedIdu/contexteCommune/moduleMap… à null), mais l'ÉTAT LOCAL React (useState
  // internes : sous-vue, commune choisie, onglet…) ne tombe QUE si React remonte le composant. Or `<Body/>`
  // n'était pas KEYÉ : quand deux clés d'outil résolvent le MÊME composant (communes↔barometre → Communes,
  // permis↔promesses → M03), React réutilisait l'instance → la sous-vue « Acquisitions récentes » (et sa
  // commune) survivait au changement d'outil (constat Vic). `key={def.key}` force un montage NEUF à chaque
  // changement de clé — garantie uniforme pour TOUS les outils, pas seulement les paires aliasées.
  // ANNONCE-1 — cet outil porte SON PROPRE en-tête (3 écrans : entrée / rapport parcelle / rapport lien)
  // avec un seul Retour par écran dont le libellé change (« ← Outils » à l'entrée, « ← Retour » dans un
  // rapport). On le monte donc SANS l'en-tête fixe du panneau (qui afficherait un 2ᵉ retour + un titre
  // figé) : il remplit l'`aside` et rend lui-même le bandeau DA (mêmes classes que ci-dessous).
  if (def.key === 'analyser-annonce') {
    return (
      <aside data-outil-panel className="apparition relative z-20 flex h-full w-[min(960px,calc(100vw-70px))] max-w-full shrink-0 flex-col border-r border-line bg-surface-1">
        <Body key={def.key} />
      </aside>
    )
  }
  // PAGE-ACQUEREUR-1 — document plein écran : il porte son propre en-tête (barre d'outils + page
  // claire) et occupe toute la largeur disponible, comme un aperçu imprimable.
  if (def.key === 'page-acquereur') {
    return (
      <aside data-outil-panel className="apparition relative z-20 flex h-full w-[calc(100vw-70px)] max-w-full shrink-0 flex-col border-r border-line bg-surface-1">
        <Body key={def.key} />
      </aside>
    )
  }
  return (
    <aside data-outil-panel className="apparition flex h-full w-[320px] shrink-0 flex-col border-r border-line bg-surface-1">
      <div className="flex shrink-0 flex-col border-b border-mint/20 bg-mint/[0.07] px-4 py-3">
        {/* M6.1 item 3 : retour direct au menu Outils (fil d'Ariane) — plus besoin de
            repasser par le rail pour changer d'outil. */}
        {/* DA-FIX-2 Lot 1 : le RETOUR unique en haut à gauche (← Outils / ← outil de départ après un
            pont), la croix ✕ en haut à droite FERME le panneau (elle ne recule jamais). */}
        <div className="flex items-center justify-between gap-2">
          <PanelRetour />
          <button onClick={() => setModule(null)} aria-label="Fermer le module"
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-txt-mut transition-colors duration-quick hover:bg-mint/10 hover:text-txt-hi">✕</button>
        </div>
        <div className={ESPACE_SOUS_RETOUR}>
          {/* P3 (revue Vic n°3) : plus de code M à l'écran — l'intitulé métier + le bénéfice */}
          <h2 className="text-sm font-medium text-txt-hi">{def.label}</h2>
          <p className="mt-0.5 text-[10.5px] leading-snug text-txt-dim">{def.desc}</p>
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-hidden p-4">
        <Body key={def.key} />
      </div>
    </aside>
  )
}
