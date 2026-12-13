import { useQuery } from '@tanstack/react-query'
import { getMoi } from '../lib/api'
import { useApp, type View } from '../store/useApp'
import { MODULES, GROUPS } from './outils/registry'

// Icônes 20×20, trait 1.6, arrondi — redessinées pour être nettes à 20 px (les précédentes
// rendaient mal). Cohérence : contour simple, pas de remplissage sauf CRM (barres).
// RETOURS-3 R2 — le rail suit UN ordre imposé, unique, de haut en bas (Carte · Outils · Copilote ·
// Radar · Veille · Projets · CRM · Sources), puis Admin APRÈS Sources (hors liste du mandat, signalé).
// 'veille'/'sources' sont désormais DANS la liste (plus au pied) ; 'admin' reste gated à la fin.
type Zone = Exclude<View, 'admin'> | 'outils'

const ICONS: Record<Zone, JSX.Element> = {
  // M62-P1 (a/b) : l'entrée « IA » du rail = le Copilote (view 'copilote') → ÉTINCELLES.
  // M65 P4 : l'entrée « Recherche » (IAStub, view 'ia') est RETIRÉE — le Copilote absorbe le
  // montage de projet (entretienDirect) et la recherche NL reste dans l'omnibox du header.
  copilote: (
    <>
      <path d="M10 3.5 L11.6 8.4 L16.5 10 L11.6 11.6 L10 16.5 L8.4 11.6 L3.5 10 L8.4 8.4 Z"
        fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
    </>
  ),
  cartes: (
    <>
      <path d="M3.5 6.5 L8 4.5 L12 6.5 L16.5 4.5 V13.5 L12 15.5 L8 13.5 L3.5 15.5 Z"
        fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <line x1="8" y1="4.5" x2="8" y2="13.5" stroke="currentColor" strokeWidth="1.2" opacity="0.6" />
      <line x1="12" y1="6.5" x2="12" y2="15.5" stroke="currentColor" strokeWidth="1.2" opacity="0.6" />
    </>
  ),
  // RADAR-CATÉGORIE (T1) — icône radar de la maquette (cercles concentriques + point + balayage),
  // adaptée au viewBox 20 du rail.
  radar: (
    <>
      <circle cx="10" cy="10" r="7.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="10" cy="10" r="3.8" fill="none" stroke="currentColor" strokeWidth="1.3" />
      <circle cx="10" cy="10" r="1" fill="currentColor" />
      <path d="M10 2.5v2.4M17.5 10h-2.4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </>
  ),
  outils: (
    <>
      <circle cx="10" cy="10" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M12.6 7.4 L11 11 L7.4 12.6 L9 9 Z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
    </>
  ),
  // DOCS-1 (Lot A) — page cornée + lignes : la catégorie Documents (catalogue des documents à générer).
  documents: (
    <>
      <path d="M5.5 3.5 H11.5 L15 7 V16.5 H5.5 Z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path d="M11.5 3.5 V7 H15" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
      <path d="M7.8 10.5 H12.2 M7.8 13 H12.2" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </>
  ),
  crm: (
    <>
      <rect x="3.5" y="9" width="3.6" height="7.5" rx="0.8" fill="currentColor" />
      <rect x="8.2" y="5" width="3.6" height="11.5" rx="0.8" fill="currentColor" />
      <rect x="12.9" y="11.5" width="3.6" height="5" rx="0.8" fill="currentColor" />
    </>
  ),
  // dossier + étoile : un projet formalisé, gardé (copilote-projet)
  projets: (
    <>
      <path d="M3.5 6 H8.2 L9.6 7.6 H16.5 V15 A0.8 0.8 0 0 1 15.7 15.8 H4.3 A0.8 0.8 0 0 1 3.5 15 Z"
        fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path d="M10 9 L10.7 10.7 L12.5 10.9 L11.2 12.1 L11.6 13.9 L10 13 L8.4 13.9 L8.8 12.1 L7.5 10.9 L9.3 10.7 Z"
        fill="currentColor" stroke="none" />
    </>
  ),
  // RV2-V3 — Veille : cercles concentriques + repères cardinaux (radar de veille).
  veille: (
    <>
      <circle cx="10" cy="10" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <circle cx="10" cy="10" r="2" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10 1v2M10 17v2M1 10h2M17 10h2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </>
  ),
  // « base de données / fraîcheur » : stack de disques (remplace l'ancien badge « J-2 »)
  sources: (
    <>
      <ellipse cx="10" cy="5.5" rx="5.5" ry="2.2" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <path d="M4.5 5.5 V10 c0 1.2 2.5 2.2 5.5 2.2 s5.5 -1 5.5 -2.2 V5.5" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <path d="M4.5 10 v4.5 c0 1.2 2.5 2.2 5.5 2.2 s5.5 -1 5.5 -2.2 V10" fill="none" stroke="currentColor" strokeWidth="1.4" />
    </>
  ),
}

// RETOURS-3 R2.1 / RETOURS-4 S2 — l'ORDRE IMPOSÉ, de haut en bas. `ia` marque la seule surface IA
// (Copilote → survol/actif mauve). RETOURS-4 S2 : Sources et Admin quittent la liste HAUTE pour la ZONE
// BASSE (épinglée au pied, séparateur au-dessus) — Sources tout en bas, Admin juste au-dessus.
type RailKey = Zone
const RAIL: { key: RailKey; label: string; ia?: boolean }[] = [
  { key: 'cartes', label: 'Carte' },
  { key: 'outils', label: 'Outils' },
  // OUTILS-ETUDES-1 — la catégorie Documents devient « Études » (planche N-Etudes) ; vue interne
  // 'documents' inchangée (clé technique), seul le libellé affiché change.
  { key: 'documents', label: 'Études' },
  { key: 'copilote', label: 'Copilote', ia: true },
  // RADAR-2 (Lot 1) — « Veille » QUITTE le rail : on l'atteint par la porte « Veille » du hub Radar.
  { key: 'radar', label: 'Radar' },
  { key: 'projets', label: 'Projets' },
  { key: 'crm', label: 'CRM' },
]
// titres NON redondants seulement (R2.3 : le tooltip qui répète le libellé sous l'icône est retiré).
const RAIL_TITLE: Partial<Record<RailKey, string>> = {
  // RETOURS-11 T9 (03/09) — explication au survol de « Veille » retirée.
  sources: 'Fraîcheur des données — sources et mises à jour',
}

// §2 (23/08/2026) — une carte OUTIL au GABARIT UNIQUE : plus de distinction « phare » (ni étoile,
// ni graisse renforcée). Chaque carte porte la BARRE VERTICALE GAUCHE (door-hot = border-left mint).
// Aucun code M à l'écran (gardé en interne seulement).
function OutilCard({ m, open }: { m: (typeof MODULES)[number]; open: (k: string) => void }) {
  return (
    <button
      key={m.key}
      data-outil={m.key}
      onClick={() => open(m.key)}
      /* RETOURS-4 S3/S8 — survol PLEIN (dégradé vert profond, contenu inversé en encre sombre) via .hover-fill. */
      /* OUTILS-ETUDES-1 (retouche lisibilité, planche N-Outils) — liseré vert 3 px (override local du
         2 px de .door-hot, pour ne pas toucher les autres cartes .door-hot). */
      className="door door-hot hover-fill mb-0 w-full text-left"
      style={{ borderLeftWidth: '3px' }}
    >
      <div className="text-[13px] font-semibold text-txt">{m.label}</div>
      {/* COCORICO-1 (pt 1) — description 12 px calée sur EXACTEMENT deux lignes : `line-clamp-2`
          (jamais trois) + hauteur minimale de deux interlignes (jamais une seule, cartes de
          hauteur identique). Les textes du registre sont écrits pour remplir ces deux lignes. */}
      <div
        className="mt-0.5 leading-snug text-[12px] text-txt-dim line-clamp-2"
        style={{ minHeight: 'calc(2 * 1.375 * 12px)' }}
      >
        {m.desc}
      </div>
    </button>
  )
}

// DASHBOARD-V1 — entrée « Tour de contrôle » au pied de rail : VISIBLE seulement pour l'admin
// (role 'admin' ou session locale dev). La visibilité est du confort d'UI — la vraie garde est
// côté backend (exiger_admin sur chaque /admin/*, 403 client).
function AdminRailEntry() {
  const { view, setView, outilsOpen } = useApp()
  const moi = useQuery({ queryKey: ['moi'], queryFn: getMoi, staleTime: 3_600_000 })
  const admin = (moi.data != null && moi.data.mode !== 'compte') || moi.data?.role === 'admin'
  if (!admin) return null
  const on = view === 'admin' && !outilsOpen
  return (
    <button data-rail-admin data-rail="admin" onClick={() => setView('admin')} aria-current={on ? 'page' : undefined}
      className={`rail-item ${on ? 'active' : ''}`}>
      {/* jauge/compteur — le pilotage */}
      <svg viewBox="0 0 20 20" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.5">
        <path d="M3.5 13.5 a6.5 6.5 0 1 1 13 0" strokeLinecap="round" />
        <path d="M10 13.5 L13.2 8.6" strokeLinecap="round" />
        <circle cx="10" cy="13.5" r="1.2" fill="currentColor" stroke="none" />
      </svg>
      <span className="rail-label">Admin</span>
    </button>
  )
}

export function Rail() {
  const { view, setView, outilsOpen, toggleOutils, openSources, openRadar } = useApp()
  // M104 — UNE seule entrée « Surveillance » (fusion Suivis + Secteurs + Critères, arbitrage
  // 17/08). Les notifications restent à la CLOCHE (chrome global) : la section configure et
  // liste ce qu'on surveille, la cloche affiche ce qui en sort.
  // RETOURS-18 (pt 5) — `openOutil` a migré dans `OutilsPanel` (le panneau outils vit désormais sous
  // l'en-tête, pas dans le rail). `setModule` n'est plus utilisé par le rail lui-même.
  return (
    <>
      {/* RETOURS-5 T2 — rail +10 % (64 → 70 px) : moins serré, libellés au large. */}
      <nav className="flex h-full w-[70px] shrink-0 flex-col items-center border-r border-line bg-surface-1">
        {/* RETOURS-4 S6 — ZONE SIGNATURE : l'oiseau vert EXISTANT (asset à l'identique) au sommet du rail,
            juste au-dessus de « Carte », centré, hauteur du bandeau, séparateur dessous. Non cliquable,
            non survolable, non focusable, jamais d'état actif (un simple visuel, hors flux d'interaction). */}
        {/* RETOURS-4 S9 — l'oiseau (asset large, ratio ~2,9) débordait le rail (78 px) et touchait les
            bords : on le CONTRAINT à 36 px de large, hauteur auto, centré (≥ 12 px de marge de chaque côté
            dans un rail de 64 px), et borné en hauteur pour ne pas dépasser sa zone signature (h-14). */}
        <div className="flex h-14 w-full shrink-0 items-center justify-center border-b border-line px-3" aria-hidden>
          {/* RETOURS-5 T2 — l'oiseau suit la proportion du rail : max-width 40 px, marges ≥ 12 px (rail 70 px). */}
          {/* feat/ouverture — cible d'atterrissage de l'oiseau de l'animation d'ouverture (LogoIntro). */}
          <img data-logo-cible src="/socle/marque/labuseicone4ADE80.svg" alt="" className="h-auto max-h-8 w-10 max-w-[40px]"
            style={{ filter: 'drop-shadow(0 0 6px rgba(74,222,128,0.35))' }} />
        </div>

        <div className="flex w-full flex-1 flex-col items-center gap-1.5 overflow-y-auto px-1.5 py-4">
          {/* RETOURS-3 R2 — ordre imposé unique (RAIL), survol plein + sélection route-dérivée (.rail-item).
              L'entrée active dérive de `view`/`outilsOpen` : AUCUNE classe .active posée en JS en plus. */}
          {RAIL.map(({ key, label, ia }) => {
            const on = key === 'outils' ? outilsOpen : view === key && !outilsOpen
            const act = () => {
              if (key === 'outils') return toggleOutils()
              // RADAR-2 (Lot 1) — le hub Radar plein écran repart toujours de ses deux portes.
              if (key === 'radar') return openRadar()
              setView(key as View)
            }
            return (
              <button key={key} data-rail={key}
                onClick={act} aria-current={on ? 'page' : undefined}
                className={`rail-item ${on ? 'active' : ''} ${ia ? 'ia' : ''}`}
                {...(RAIL_TITLE[key] ? { title: RAIL_TITLE[key] } : {})}>
                <svg viewBox="0 0 20 20" className="h-5 w-5">{ICONS[key]}</svg>
                <span className="rail-label">{label}</span>
              </button>
            )
          })}
        </div>

        {/* RETOURS-12 T3 — ZONE BASSE (Admin/Sources) SORTIE du scroller. Avant, elle était DANS le
            conteneur `overflow-y-auto` avec `mt-auto` : sur une fenêtre de faible hauteur (< ~600 px),
            le contenu du rail défilait en interne et Admin/Sources sortaient de la vue (symptôme « le
            rail bouge » vu côté client). Désormais : seul le bloc des catégories défile si besoin ;
            l'oiseau reste en haut, Admin/Sources restent épinglés en bas, toujours visibles. */}
        <div className="flex w-full shrink-0 flex-col items-center gap-1.5 border-t border-line px-1.5 pb-3 pt-3">
          <AdminRailEntry />
          <button data-rail="sources" onClick={() => openSources()}
            aria-current={view === 'sources' && !outilsOpen ? 'page' : undefined}
            className={`rail-item ${view === 'sources' && !outilsOpen ? 'active' : ''}`}>
            <svg viewBox="0 0 20 20" className="h-5 w-5">{ICONS.sources}</svg>
            <span className="rail-label">Sources</span>
          </button>
        </div>
      </nav>

      {/* RETOURS-18 (pt 5) — le panneau Outils ne vit PLUS dans le rail (il élargissait la colonne et
          POUSSAIT le logo + la barre de recherche vers la droite). Il est monté par App.tsx DANS le
          <main>, SOUS l'en-tête (composant `OutilsPanel` ci-dessous) : le chrome ne bouge plus. */}
    </>
  )
}

// RETOURS-18 (pt 5) — le panneau Outils, rendu dans le <main> (sous l'en-tête) à la place du panneau
// gauche quand `outilsOpen`. Même contenu qu'avant (liste plate des outils visibles).
export function OutilsPanel() {
  const { setModule } = useApp()
  const openOutil = (k: string) => {
    if (k === 'comparer') { useApp.getState().openCompare(); return }
    setModule(k)
  }
  const visibles = MODULES.filter((m) => !m.hidden)
  return (
    <aside className="flex h-full w-[320px] shrink-0 flex-col border-r border-line bg-surface-1">
      <div className="shrink-0 px-5 pb-2 pt-5">
        {/* OUTILS-ETUDES-1 (retouche lisibilité) — titre 16 px, sous-titre 12 px (planche N-Outils). */}
        <h2 className="text-[16px] font-semibold text-txt-hi">Outils</h2>
        <p className="mt-0.5 text-[12px] leading-snug text-txt-dim">
          {visibles.length} outils pour chercher, comparer et regarder.
        </p>
      </div>
      {/* OUTILS-ETUDES-1 (planche N-Outils) — les outils visibles sont groupés par FAMILLE (GROUPS),
          chacune précédée de son en-tête ; une famille sans outil visible n'est pas rendue. L'ordre des
          cartes dans une famille suit la déclaration de MODULES. */}
      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-5 pb-5">
        {GROUPS.map((g) => {
          const outils = visibles.filter((m) => m.group === g.key)
          if (outils.length === 0) return null
          return (
            <div key={g.key} className="flex flex-col gap-2">
              <div className="label-caps text-[11px] text-txt-dim">{g.label}</div>
              {outils.map((m) => (
                <OutilCard key={m.key} m={m} open={openOutil} />
              ))}
            </div>
          )
        })}
      </div>
    </aside>
  )
}
