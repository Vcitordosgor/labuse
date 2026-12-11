import { useQuery } from '@tanstack/react-query'
import { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { messageChargement, getCommuneAcquisitions, getContexteCommune, motMarcheCommune, motRarete } from '../../lib/api'
import { TOKENS } from '../../lib/tokens'
import { fmtDateNum, fmtAns } from '../../lib/format'   // RECETTE-2 (B2/B5/B6) — dates JJ/MM/AAAA, « 1,1 an »
import { catnatReste } from '../../lib/catnat'   // FIX-6 LOT 3 — « et N autres » sur le total source
import { bandeauEtatPluSous } from '../../lib/plu'   // FIX-7 LOT 3 — case « État du PLU » datée
import { Trace } from '../../lib/trace'
import { useApp } from '../../store/useApp'
import { Squelette } from '../Loading'
import { ErrorState } from '../States'
import { Chevron } from '../ui/Chevron'
// FICHES-V9 (Lot C) — « Aller plus loin » : LE composant partagé de la fiche parcelle (carte entourée de
// vert, nom + une ligne + flèche). Remplace l'ancienne GrilleOutils grise en tête de fiche. Ses styles
// `.apl*` sont scopés `.fiche-v6` : on enveloppe chaque usage dans un `<div className="fiche-v6">` dont
// on neutralise la largeur/fond (sinon .fiche-v6 imposerait la largeur de la fiche parcelle à la case).
import { AllerPlusLoin } from '../fiche/formes'

const fmt = (n: number | null | undefined) => (n == null ? '—' : Math.round(Number(n)).toLocaleString('fr-FR'))
const fmtV = (v: unknown, s = '') => (v == null ? '—' : `${Number(v).toLocaleString('fr-FR')}${s}`)
const fmtDec = (n: number | null | undefined, s = '') => (n == null ? '—' : `${Number(n).toLocaleString('fr-FR', { maximumFractionDigits: 1 })}${s}`)

// RECETTE-PROD-1 (F) — casse de phrase pour les libellés bruts GASPAR (« Chocs Mécaniques liés à l'action
// des Vagues » → « Chocs mécaniques liés à l'action des vagues ») : affichage seulement, la base reste intacte.
function sentenceCase(s: string): string {
  if (!s) return s
  const low = s.toLocaleLowerCase('fr-FR')
  return low.charAt(0).toLocaleUpperCase('fr-FR') + low.slice(1)
}

// OUTIL-COMMUNES-FIX-6 LOT 4 — `normDatesFr` RETIRÉ : la carte Urbanisme n'affiche plus la chaîne `source`
// brute du registre (qui portait la note interne « OUTIL-COMMUNES-FIX-… ») mais `source_citation` servie
// (collectivité + date, déjà formatée côté API) + le lien `source_url`.


//: statut SRU → couleur + lecture métier (une phrase sobre — le ciblage de la promotrice)
const SRU_META: Record<string, { color: string; label: string; lecture: string }> = {
  carencee: { color: TOKENS.stEcartee, label: 'CARENCÉE',
    lecture: 'Commune en constat de carence SRU (art. L302-9-1 CCH) : régime de rattrapage (prélèvement majoré, le préfet peut reprendre la délivrance des autorisations d’urbanisme) — forte pression à la production de logement social. La faisabilité d’un programme reste soumise au PLU et à l’instruction.' },
  deficitaire: { color: TOKENS.stCreuser, label: 'DÉFICITAIRE',
    lecture: 'Sous l’objectif légal : la commune doit produire du logement social — un programme mixte y répond à une obligation réelle.' },
  exemptee: { color: TOKENS.txtMut, label: 'EXEMPTÉE 2023-2025',
    lecture: 'Soumise SRU mais exemptée d’obligations sur la période (décret) — pression de production sociale suspendue.' },
  conforme: { color: TOKENS.stChaude, label: 'CONFORME',
    lecture: 'Objectif SRU atteint — pas de pression réglementaire de rattrapage social.' },
}

function Source({ nom, url }: { nom?: string | null; url?: string | null }) {
  if (!nom) return null
  return (
    <p className="mt-2 text-[10px] leading-snug text-txt-dim">
      Source :{' '}
      {url ? <a href={url} target="_blank" rel="noreferrer" className="text-mint hover:underline">{nom} ↗</a> : nom}
    </p>
  )
}

function Bar({ parts }: { parts: { label: string; pct: number; color: string }[] }) {
  return (
    <div>
      <div className="flex h-1.5 overflow-hidden rounded-full bg-line">
        {parts.map((p) => <span key={p.label} style={{ width: `${p.pct}%`, background: p.color }} />)}
      </div>
      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5">
        {parts.map((p) => (
          <span key={p.label} className="flex items-center gap-1 text-[11px] text-txt-mut">
            <span className="h-1.5 w-1.5 rounded-full" style={{ background: p.color }} />{p.label} {p.pct.toLocaleString('fr-FR')} %
          </span>
        ))}
      </div>
    </div>
  )
}

// ── FICHES-V9 (Lot D commune) — primitives des planches C-* ────────────────────────────────────
// Les planches commune montrent, à l'intérieur de chaque section : des TUILES (grand chiffre + libellé
// + sous-ligne), des LIGNES (libellé + sous-titre + valeur à droite), des BOÎTES bordées à titre en
// petites capitales, et des BARRES simples. On fabrique ces primitives une fois, réutilisées partout.
function CapsLabel({ children, right }: { children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <div className="mb-1.5 flex items-baseline justify-between gap-2">
      <p className="label-caps text-txt-dim">{children}</p>
      {right != null && <span className="shrink-0 text-[11px] text-txt-mut">{right}</span>}
    </div>
  )
}
function Boite({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-line-2 bg-surface-2/40 px-3 py-2.5 ${className}`}>{children}</div>
}
// Tuile : grand chiffre, libellé, sous-ligne. Grille 2 colonnes (Population/Foncier) ou 3 (Permis).
function Tuile({ v, lbl, sub }: { v: React.ReactNode; lbl: string; sub?: string }) {
  return (
    <div className="rounded-lg border border-line-2 bg-surface-2/40 px-3 py-2">
      <p className="tnum font-mono text-[17px] font-bold leading-tight text-txt-hi">{v}</p>
      <p className="mt-0.5 text-[12px] leading-tight text-txt">{lbl}</p>
      {sub && <p className="text-[10px] leading-tight text-txt-dim">{sub}</p>}
    </div>
  )
}
// Ligne « prix médian » : libellé (gras) + sous-titre, valeur à droite (grande/verte si `fort`).
function LigneP({ lbl, sub, val, fort }: { lbl: string; sub?: string; val: React.ReactNode; fort?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5">
      <span className="min-w-0">
        <span className="block text-[13px] font-medium text-txt">{lbl}</span>
        {sub && <span className="block text-[10px] leading-snug text-txt-dim">{sub}</span>}
      </span>
      <span className={`tnum shrink-0 whitespace-nowrap text-right ${fort ? 'font-mono text-[16px] font-bold text-mint' : 'text-[13px] font-semibold text-txt'}`}>{val}</span>
    </div>
  )
}
// Ligne « activité / taxe » : libellé à gauche, valeur à droite, sous-titre optionnel sous l'un ou l'autre.
// `valWrap` : pour une valeur textuelle longue (un nom de lieu), on laisse la valeur passer à la ligne au
// lieu de l'empêcher de se couper — sinon elle écrase le libellé (sous-titre sur trois lignes, planche cassée).
function LigneA({ lbl, sub, val, subVal, valWrap }: { lbl: string; sub?: string; val: React.ReactNode; subVal?: string; valWrap?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5">
      <span className={valWrap ? 'min-w-0 shrink-0' : 'min-w-0'}>
        <span className="block text-[13px] text-txt">{lbl}</span>
        {sub && <span className="block text-[10px] leading-snug text-txt-dim">{sub}</span>}
      </span>
      <span className={valWrap ? 'min-w-0 break-words text-right' : 'shrink-0 whitespace-nowrap text-right'}>
        <span className="tnum block text-[14px] font-semibold text-txt-hi">{val}</span>
        {subVal && <span className="block text-[10px] text-txt-dim">{subVal}</span>}
      </span>
    </div>
  )
}
// Barre simple à une valeur (part exposée) : libellé + % au-dessus, barre dessous (Risques, gold).
function BarreSimple({ lbl, pct, color }: { lbl: string; pct: number | null; color: string }) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[13px] text-txt">{lbl}</span>
        <span className="tnum shrink-0 font-mono text-[15px] font-bold" style={{ color }}>{pct != null ? `${fmtDec(pct)} %` : 'indisponible'}</span>
      </div>
      <div className="mt-1 h-2 overflow-hidden rounded-full" style={{ background: `${color}22` }}>
        <span className="block h-full rounded-full" style={{ width: `${Math.min(100, Math.max(0, pct ?? 0))}%`, background: color }} />
      </div>
    </div>
  )
}
// Repli local (lien « Voir … » qui déplie son contenu) — Tailwind, hors du scope .fiche-v6.
function RepliLocal({ label, children }: { label: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setOpen((o) => !o)} className="text-[12px] font-medium text-mint underline decoration-mint/40 underline-offset-2 hover:decoration-mint">{open ? 'Replier' : label}</button>
      {open && <div className="mt-1.5">{children}</div>}
    </>
  )
}
// Ligne dispositif : coche verte + « Nom · sigle » + phrase d'état dessous (Fiscalité).
function DispoLigne({ nom, sigle, note }: { nom: string; sigle?: string; note: string }) {
  return (
    <div className="flex gap-2 py-1">
      <span className="mt-[1px] shrink-0 text-[13px] text-mint" aria-hidden>✓</span>
      <span className="min-w-0">
        <span className="block text-[12px] font-semibold text-txt">{nom}{sigle ? <span className="font-normal text-txt-mut"> · {sigle}</span> : null}</span>
        <span className="block text-[11px] leading-snug text-txt-dim">{note}</span>
      </span>
    </div>
  )
}

// RECETTE-1 (D4, Vic 04/10) — comme la fiche parcelle : accordéon EXCLUSIF (un seul tiroir ouvert à
// la fois), le PREMIER tiroir ouvert par défaut, les autres fermés. L'état vit dans un contexte
// partagé (fini le localStorage par-section qui laissait « tous les tiroirs ouverts »).
// RETOURS-18 (pt 8) — `userActed()` dit si l'ouverture vient d'un CLIC utilisateur (vs l'ouverture par
// défaut `claimDefault`) : le recadrage (scrollIntoView) ne s'applique QU'aux toggles utilisateur, pour
// que la fiche commune s'ouvre EN HAUT (bandeau visible), jamais scrollée sur « Identité ».
const CommuneAccCtx = createContext<{ openId: string | null; toggle: (id: string) => void; claimDefault: (id: string) => void; userActed: () => boolean }>({
  openId: null, toggle: () => {}, claimDefault: () => {}, userActed: () => false,
})
function CommuneAccProvider({ children }: { children: React.ReactNode }) {
  const [openId, setOpenId] = useState<string | null>(null)
  const defaulted = useRef(false)
  const acted = useRef(false)
  const value = useMemo(() => ({
    openId,
    userActed: () => acted.current,
    toggle: (id: string) => { acted.current = true; setOpenId((cur) => (cur === id ? null : id)) },
    // le PREMIER tiroir monté (identité) revendique l'ouverture, une seule fois (remontée à la clé commune).
    claimDefault: (id: string) => { if (!defaulted.current) { defaulted.current = true; setOpenId(id) } },
  }), [openId])
  return <CommuneAccCtx.Provider value={value}>{children}</CommuneAccCtx.Provider>
}
// K2 — une ligne de coordonnée mairie : valeur, lien optionnel, ou « Absent » (jamais inventé).
function MairieLigne({ label, val, href }: { label: string; val: string | null; href?: string }) {
  return (
    <div className="flex gap-2 py-1.5">
      <dt className="w-[74px] shrink-0 text-txt-dim">{label}</dt>
      <dd className="min-w-0 flex-1 break-words text-txt">
        {val == null ? <span className="italic text-txt-dim">Absent</span>
          : href ? <a href={href} target="_blank" rel="noreferrer" className="text-mint hover:underline">{val}</a> : val}
      </dd>
    </div>
  )
}


// COMMUNE-FIX-2 — la section « Contacts » (contacts nommés + « + Ajouter un contact », source annuaire)
// est RETIRÉE de la fiche commune. Les coordonnées officielles de la mairie (adresse, téléphone, e-mail,
// site, fiche Annuaire) restent dans le bloc Identité ; seul l'ajout/listing de contacts admin est retiré.

// COMMUNE-FIX-1 (D13) — LES ACQUÉREURS RÉCENTS (PM) de la commune, servis par l'endpoint dédié
// /communes/{c}/acquisitions-pm (même point de calcul que l'outil Communes) — l'endpoint existait mais
// n'avait plus de carte sur la fiche. On montre les 5 premiers acquéreurs (par volume), chacun ouvre
// Scan patrimoine (m02Prefill + module 'patrimoine'). Constat sourcé (changement de millésime PM,
// n'affirme pas une vente), hors scoring.
// FICHES-V9 (LOT D) — les noms d'acquéreurs (DGFiP) sont servis en CAPITALES : on les remet en casse
// normale (aucun mot en capitales dans les phrases). Les particules courantes restent en minuscules.
const _PART = new Set(['de', 'du', 'des', 'la', 'le', 'les', 'et', 'd', 'l', 'à', 'au', 'aux', 'en', 'sur'])
// Pour les noms propres (acquéreurs) : seules de/du/des/et/d'/l' restent en minuscules ; le/la/les
// appartiennent au nom et gardent la capitale (« SCI Le Lac », « Les Pétrels », « de La Réunion »).
const _PART_NOM = new Set(['de', 'du', 'des', 'et', 'd', 'l'])
// Formes juridiques : restent en capitales (sigles légaux, la planche montre « SCI Le Lac »).
const _SIGLES = new Set(['sci', 'sccv', 'sarl', 'sas', 'sasu', 'sa', 'eurl', 'snc', 'gfa', 'gaec', 'scp', 'sca', 'scea', 'earl', 'scm', 'gie', 'sdc', 'scic', 'spl', 'sem'])
const casseNom = (s: string): string =>
  s.toLowerCase().replace(/(^|[\s\-'’])(\p{L}[\p{L}]*)/gu, (_m, sep: string, mot: string) =>
    _SIGLES.has(mot) ? sep + mot.toUpperCase()
      : sep + (sep && /\s/.test(sep) && _PART_NOM.has(mot) ? mot : mot.charAt(0).toUpperCase() + mot.slice(1)))
function AcquereursPmCommune({ commune }: { commune: string }) {
  const q = useQuery({ queryKey: ['commune-acq', commune], queryFn: () => getCommuneAcquisitions(commune, 200), enabled: !!commune })
  const d = q.data
  if (q.isError) return <ErrorState message={messageChargement(q.error, "Acquéreurs récents indisponibles.")} retry={() => q.refetch()} />
  if (!d || !d.acquisitions?.length) return null
  const parAcq = new Map<string, { siren: string | null; nom: string | null; n: number; dernier: number }>()
  for (const a of d.acquisitions) {
    const cle = a.siren_apres ?? '∅'
    const g = parAcq.get(cle)
    if (g) { g.n += 1; g.dernier = Math.max(g.dernier, a.a_millesime) }
    else parAcq.set(cle, { siren: a.siren_apres, nom: a.denomination_apres, n: 1, dernier: a.a_millesime })
  }
  const top = [...parAcq.values()].sort((x, y) => y.n - x.n || y.dernier - x.dernier).slice(0, 5)
  const ouvrirScan = (siren: string) => { const s = useApp.getState(); s.setM02Prefill(siren); s.setModule('patrimoine'); s.setContexteCommune(null) }
  // FICHES-V9 (Lot D, planche C-Marché) — « Acquéreurs récents · sociétés et collectivités » : titre en
  // petites capitales, noms en casse normale, valeur « N parcelles · AAAA ». La source (personnes morales,
  // DGFiP) est repliée dans la ligne de sources UNIQUE de la section Marché (pas de 2ᵉ source ici).
  return (
    <Boite className="mt-2">
      <CapsLabel>Acquéreurs récents · sociétés et collectivités</CapsLabel>
      <div className="flex flex-col divide-y divide-line/60 text-[12px]">
        {top.map((g) => (
          g.siren
            ? <button key={g.siren} data-acquereur-pm onClick={() => ouvrirScan(g.siren!)}
                className="flex items-baseline justify-between gap-2 py-1.5 text-left hover:text-mint">
                <span className="min-w-0 break-words font-medium">{g.nom ? casseNom(g.nom) : g.siren}</span>
                <span className="tnum shrink-0 text-txt-mut">{g.n} parcelle{g.n > 1 ? 's' : ''} · {g.dernier}</span>
              </button>
            : <div key="anon" className="flex items-baseline justify-between gap-2 py-1.5 text-txt-mut">
                <span className="min-w-0 break-words">Acquéreur non identifié</span><span className="tnum shrink-0">{g.n} parcelle{g.n > 1 ? 's' : ''}</span>
              </div>
        ))}
      </div>
      {d.n_total > top.length && (
        <button data-acquereurs-scan onClick={() => { const s = useApp.getState(); s.setCommune(commune); s.setModule('communes'); s.setCommunesTableOpen(true); s.setContexteCommune(null) }}
          className="mt-1 text-[11px] text-mint hover:underline">Tous les acquéreurs ({d.n_total}) dans l'outil Communes</button>
      )}
    </Boite>
  )
}

// OUTILS-6 C6 — ouvrir un outil AVEC LA COMMUNE DÉJÀ SÉLECTIONNÉE (jamais un formulaire vide). On pose la
// commune (filtre global lu par la plupart des outils) puis on ouvre le module et on ferme la fiche.
function ouvrirOutil(commune: string, insee: string | null, quoi: string) {
  const s = useApp.getState()
  s.setCommune(commune)
  s.setCommunesFilter([commune])
  if (quoi === 'plu') { if (insee) s.setPluPrefill({ insee, zone: null }); s.setModule('plu') }
  else if (quoi === 'radar') { s.openRadar() }
  else if (quoi === 'communes') { s.setModule('communes'); s.setCommunesTableOpen(true) }
  else { s.setModule(quoi) }
  s.setContexteCommune(null)
}

// FICHE-COMMUNE-2 (C2) — la MÊME grammaire que la fiche parcelle : une LIGNE-CARTE (fond carte, bordure,
// coins arrondis, icône à gauche, titre + sous-titre, valeur ou badge à droite, chevron). Fermée, elle dit
// déjà l'essentiel ; un clic ouvre son détail (rien de perdu d'OUTILS-6). L'état ouvert/fermé est mémorisé.
const TON_COL: Record<string, string> = { vert: TOKENS.mint, orange: TOKENS.stCreuser, rouge: TOKENS.stEcartee, violet: 'var(--iris)' }
function LigneCarte({ id, ic, titre, sous, val, ton, badge, defaultOpen, chiffre, children }: {
  id: string; ic: string; titre: string; sous?: string; val?: string | null
  ton?: 'vert' | 'orange' | 'rouge' | 'violet'; badge?: boolean; defaultOpen?: boolean
  // CIRCUIT-1 lot 7.2 — chiffre_id du registre : traçage allumé, la valeur porte son étiquette.
  chiffre?: string; children: React.ReactNode
}) {
  void defaultOpen   // RECETTE-1 D4 — l'ouverture par défaut est gérée par l'accordéon exclusif (premier tiroir).
  const acc = useContext(CommuneAccCtx)
  const open = acc.openId === id
  const col = ton ? TON_COL[ton] : undefined
  // RETOURS-19 (pt 4) — la fiche commune s'ouvre TOUTES SECTIONS FERMÉES, Identité comprise :
  // plus aucun tiroir ne revendique l'ouverture par défaut (openId reste null au montage).
  void acc.claimDefault
  // RECETTE-1 D4/D3 — à l'ouverture (par l'utilisateur), le titre de la section remonte EN HAUT du
  // conteneur défilant.
  // RETOURS-18 (pt 8) — MAIS la fiche commune s'ouvre EN HAUT (bandeau 9 chiffres visible), pas sur
  // « Identité » : on NE scrolle PAS pour l'ouverture PAR DÉFAUT (premier tiroir, au montage) — seul
  // un toggle utilisateur ultérieur recadre la section ouverte.
  const ref = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    if (!open || !ref.current) return
    if (!acc.userActed()) return   // ouverture PAR DÉFAUT (pas un clic) → on reste EN HAUT (bandeau visible)
    const reduced = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const tete = document.querySelector('[data-ctx-tete]') as HTMLElement | null
    ref.current.style.scrollMarginTop = `${(tete?.offsetHeight ?? 0) + 8}px`
    const t = setTimeout(() => ref.current?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' }), reduced ? 0 : 60)
    return () => clearTimeout(t)
  }, [open])
  return (
    <details ref={ref} data-acc={id} open={open} className="group mb-2"
      onToggle={(e) => { /* contrôlé par le contexte : on neutralise le toggle natif (le clic summary décide) */
        const o = (e.currentTarget as HTMLDetailsElement).open
        if (o !== open) e.currentTarget.open = open
      }}>
      {/* RETOURS-6 U2 — survol PLEIN (aplat vert dégradé, encre sombre) via .hover-fill, comme partout ailleurs :
          titre, sous-ligne, valeur/chip de droite et chevron s'inversent en encre sombre (`* { color: ink }`).
          Une carte de la fiche commune sent la même main que les cases d'outils et les lignes de la fiche parcelle. */}
      <summary data-ligne-carte={id} onClick={(e) => { e.preventDefault(); acc.toggle(id) }}
        className="hover-fill flex cursor-pointer list-none items-center gap-2.5 rounded-xl border border-line-2 bg-surface-2 px-3 py-2.5 [&::-webkit-details-marker]:hidden">
        {/* `lc-ic` : au survol plein, le carré d'icône s'éclaircit (aplat ink translucide) pour que le glyphe
            passé en encre sombre reste lisible — sinon sombre-sur-sombre. Réglé dans index.css (gaté pointeur fin). */}
        <span className="lc-ic flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line-2 bg-surface-3 text-[14px] text-txt-mut">{ic}</span>
        <span className="min-w-0 flex-1">
          <b className="block text-[12px] font-semibold text-txt-hi">{titre}</b>
          {sous && <span className="block truncate text-[11px] text-txt-mut">{sous}</span>}
        </span>
        {val != null && val !== '' && (() => {
          const rendu = badge
            ? <span className="shrink-0 rounded-md border px-1.5 py-0.5 text-[11px] font-medium" style={{ color: col, borderColor: `${col}55`, background: `${col}1a` }}>{val}</span>
            : <span className="shrink-0 text-[12px] font-semibold" style={col ? { color: col } : undefined}>{val}</span>
          return chiffre ? <Trace id={chiffre}>{rendu}</Trace> : rendu
        })()}
        <Chevron open={open} className="shrink-0" />
      </summary>
      <div className="mb-1 mt-1.5 rounded-lg border border-line-2 bg-surface-1 px-3 py-2.5">{children}</div>
    </details>
  )
}

// FICHES-V9 (Lot C) — les libellés de GROUPE (« Le territoire », « Le marché »…) sont RETIRÉS : les
// planches commune ne montrent AUCUN label de groupe, les 8 sections sont à plat. (choix noté au rapport.)

// FICHES-V9 (Lot C) — enveloppe d'un `AllerPlusLoin` partagé : il faut un ancêtre `.fiche-v6` pour que
// ses styles `.apl*` s'appliquent, mais `.fiche-v6 { width: largeur-fiche-parcelle; background: bg-0 }`
// imposerait sa propre largeur/fond — on les neutralise sur l'enveloppe (la carte reste pleine largeur
// dans la fiche commune). Aucune couleur ni style de carte nouveau : on réemploie le composant tel quel.
function APL({ outils }: { outils: { titre: React.ReactNode; sous: React.ReactNode; onClick: () => void; data?: string }[] }) {
  return (
    <div className="fiche-v6" style={{ width: 'auto', background: 'transparent' }}>
      <AllerPlusLoin outils={outils} />
    </div>
  )
}

/** FICHE COMMUNE (OUTILS-6) — un en-tête qui décide + des accordéons ordonnés selon la question d'un
 *  promoteur (constat → action → contexte). Chaque section porte son chiffre-clé sur la ligne fermée, sa
 *  ligne de sources datées, et — quand c'est utile — une passerelle vers l'outil pré-rempli sur la commune.
 *  Un seul moteur, une seule donnée : tout vient du payload `getContexteCommune` (aucun chiffre en dur). */
export function ContextePanel() {
  const { contexteCommune, setContexteCommune } = useApp()
  const q = useQuery({ queryKey: ['contexte', contexteCommune], queryFn: () => getContexteCommune(contexteCommune!), enabled: !!contexteCommune })
  const rar = useQuery({ queryKey: ['communes-rarete'], queryFn: motRarete, enabled: !!contexteCommune })
  const mar = useQuery({ queryKey: ['mu-marche', contexteCommune], queryFn: () => motMarcheCommune(contexteCommune!), enabled: !!contexteCommune })
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === 'Escape' && setContexteCommune(null)
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [setContexteCommune])
  if (!contexteCommune) return null
  const d = q.data
  const r = (rar.data?.communes ?? []).find((c) => (c as Record<string, unknown>)['commune'] === contexteCommune) as Record<string, any> | undefined
  // FICHE-COMMUNE-2 (C2) — `market_signal` (« prudence ») N'EST PLUS servi en badge : remplacé par
  // `d.signaux` (règles nommées). On garde les lignes du même moteur Marché commune pour la tendance.
  const signauxNommes = d?.signaux ?? []
  // tendance / liquidité : lues sur les lignes du MÊME moteur Marché commune (build_marche_commune)
  const marLignes = (mar.data?.['lignes'] ?? []) as Record<string, any>[]
  const ligneMar = (cle: string) => marLignes.find((l) => l['cle'] === cle)?.['valeurs'] as Record<string, any> | undefined
  // COMMUNE-RANGEMENT-1 (lot 1) — la tendance 12 mois se lit sur `delta_pct`, LA clé émise par le moteur
  // Marché commune (`build_marche_commune`, `ligne4_tendance` → `valeurs.delta_pct`) et déjà lue par
  // l'outil Marché (moteurs.tsx). L'ancien `tend['pct']` n'existait nulle part → la tendance ne
  // s'affichait jamais. Absente (fenêtre sous le seuil DVF) → `delta_pct` manque et rien n'est rendu.
  const tend = ligneMar('tendance_12m')
  const tendPct = tend?.['delta_pct'] as number | null | undefined
  const commune = contexteCommune
  const insee = d?.insee ?? null

  return (
    <CommuneAccProvider key={commune}>
    {/* RECETTE-OUTILS-2 (R5 / point 8) — z-50 (au-dessus du tableau de comparaison z-40) : la fiche
        commune s'ouvre PAR-DESSUS le tableau, qui reste monté et visible derrière (sa croix y ramène). */}
    <aside data-contexte-panel className="absolute right-0 top-0 z-50 flex h-full w-[420px] flex-col border-l border-line bg-surface-1 shadow-elev-3">
      <div className="flex shrink-0 items-start justify-between border-b border-line px-5 py-3">
        <div className="min-w-0">
          <p className="label-caps text-txt-mut">Fiche commune</p>
          <div className="flex flex-wrap items-center gap-2">
            {/* FICHE-COMMUNE-2 (C2) — le badge « signal : prudence » est RETIRÉ (boîte noire sans règle
                lisible, market_signal score<40). Les signaux nommés (règle en constante) le remplacent, en puces plus bas. */}
            <h2 className="font-display text-lg font-bold text-txt-hi">{commune}</h2>
          </div>
          {/* FICHES-V9 (Lot C, planche C-En-tête) — sous le nom : « INTERCO · code INSEE ». L'ancienne
              case « Intercommunalité » du bandeau est retirée ; son sigle vit ici (le nom long est dans la
              section « Mairie et intercommunalité »). */}
          {(d?.epci || insee) && (
            <p data-ctx-sous-titre className="mt-0.5 font-mono text-[11px] uppercase tracking-[0.06em] text-txt-mut">
              {[d?.epci, insee].filter(Boolean).join(' · ')}
            </p>
          )}
        </div>
        <button onClick={() => setContexteCommune(null)} className="shrink-0 text-txt-dim hover:text-txt-hi" aria-label="Fermer">✕</button>
      </div>

      {/* COMMUNE-FIX-2 — `overflow-x-hidden` : garde-fou dur, aucune barre horizontale quelle que soit
          la largeur du texte (le contenu revient à la ligne, cf. RowT/break-words). */}
      <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden">
        {q.isLoading && <div className="p-5"><Squelette lignes={5} /></div>}
        {q.isError && <ErrorState className="p-5" message={messageChargement(q.error, "Erreur de chargement — réessayez.")} retry={() => q.refetch()} />}
        {d && (
          <>
            {/* ── EN-TÊTE (planche C-En-tête v9) — EXACTEMENT 6 cases, 3×2 :
                Habitants (+millésime) · Surface (ha, N parcelles dessous) · Prix ancien €/m²
                (tendance 12 m dessous si servie) · Permis/an (+N logts) · PLU (statut · procédure) ·
                Part en PPR (gold). Les anciennes cases « Parcelles », « Tendance 12 m »,
                « Intercommunalité », « SRU » sont RETIRÉES : parcelles → sous Surface ; tendance → sous
                Prix ; interco → sous le nom de la commune ; SRU → section Population. Aucune case vide. ── */}
            <div className="border-b border-line bg-surface-2/40 px-5 py-3">
              <div data-bandeau-chiffres className="grid grid-cols-3 gap-2">
                {[
                  // COHERENCE-FIX-1 (lot E) — l'année de la population légale au client.
                  { v: d.population?.habitants != null ? `${fmt(d.population.habitants)}` : '—', n: 'Habitants',
                    s: d.population?.habitants_millesime ? `INSEE ${d.population.habitants_millesime}` : 'INSEE',
                    ton: undefined as string | undefined },
                  // Surface cadastrale + nombre de parcelles en sous-ligne (l'ancienne case « Parcelles » fond ici).
                  { v: d.foncier?.surface_ha != null ? `${fmt(d.foncier.surface_ha)} ha` : '—', n: 'Surface',
                    s: d.foncier?.n_parcelles != null ? `${fmt(d.foncier.n_parcelles)} parcelles` : 'Cadastre', ton: undefined },
                  // Prix ancien €/m² + tendance 12 mois en sous-ligne (uniquement si servie — pas de case « Tendance » vide).
                  { v: d.comparable?.ancien_median_eur_m2 != null ? `${fmt(d.comparable.ancien_median_eur_m2)} €/m²` : '—', n: 'Prix ancien',
                    s: tendPct != null ? `${Number(tendPct) > 0 ? '+' : ''}${fmtDec(tendPct)} % sur 12 mois` : 'DVF', ton: undefined },
                  { v: `${fmt(d.permis_bloc?.permis_12m)}`, n: 'Permis / an',
                    s: d.permis_bloc?.logements_12m != null ? `${fmt(d.permis_bloc.logements_12m)} logements` : 'SITADEL', ton: undefined },
                  // OUTIL-COMMUNES-FIX-7 LOT 3 — « État du PLU » porte la DATE de la dernière pièce.
                  // FICHES-V9 (planche C-En-tete) — cas sans procédure (ex. Cilaos) : la case affiche
                  // « sans procédure » (court) et la date en dessous, plus la phrase longue « aucune
                  // procédure connue au … » qui débordait.
                  // FICHES-V9 (retouche) — « sans procédure » sur UNE seule ligne : corps réduit (12 px, sans
                  // serif) pour tenir dans la case sans coupure (la valeur 14 px mono passait à la ligne).
                  { v: d.plu_statut?.statut?.startsWith('aucune')
                      ? <span className="whitespace-nowrap font-sans text-[12px] font-semibold">sans procédure</span>
                      : (d.plu_statut?.statut ?? 'indisponible'),
                    n: 'PLU', s: bandeauEtatPluSous(d.plu_statut?.etat_au), ton: undefined },
                  // Part des parcelles en PPR — gold (même ton d'alerte que la section Risques).
                  { v: d.risques?.ppr_pct != null ? `${fmtDec(d.risques.ppr_pct)} %` : '—', n: 'Part en PPR', s: 'risque naturel',
                    ton: TOKENS.stCreuser },
                ].map((c) => (
                  <div key={c.n} className="rounded-lg bg-surface-3 px-2.5 py-1.5">
                    <p className="tnum font-mono text-[14px] font-bold leading-tight" style={{ color: c.ton ?? 'var(--txt-hi)' }}>{c.v}</p>
                    <p className="mt-0.5 text-[10px] uppercase tracking-[0.04em] text-txt-mut">{c.n}</p>
                    <p className="text-[9px] text-txt-dim">{c.s}</p>
                  </div>
                ))}
              </div>
              {signauxNommes.length > 0 && (
                <div data-fiche-signaux className="mt-3">
                  <p className="label-caps text-txt-dim">Signaux</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {signauxNommes.map((s) => {
                      const col = s.ton === 'rouge' ? TOKENS.stEcartee : TOKENS.stCreuser
                      return (
                        <span key={s.code} data-fiche-signal={s.code}
                          className="rounded-md border px-2 py-0.5 text-[11px] font-medium"
                          style={{ color: col, borderColor: `${col}55`, background: `${col}1a` }}>{s.libelle}</span>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>

            {d.rnu && (
              <div data-rnu-bandeau className="border-b border-line px-5 py-3">
                <div className="rounded-lg border border-st-creuser/40 bg-st-creuser/[0.10] px-3 py-2.5">
                  <p className="flex items-center gap-1.5 text-[12px] font-semibold text-st-creuser"><span aria-hidden>⚑</span>{d.rnu.libelle}</p>
                  <p className="mt-1 text-[11px] leading-relaxed text-txt">{d.rnu.detail}</p>
                </div>
              </div>
            )}

            {/* ── 8 SECTIONS À PLAT (planches v9) — plus de labels de groupe. Ordre : Mairie et
                intercommunalité · Population et logement · Marché · Permis de construire · Foncier et
                rareté · Urbanisme · Fiscalité et dispositifs · Risques et contraintes. La grammaire
                LigneCarte (accordéon mémorisé) reste. ── */}
            <div className="px-5 pt-3">

              {/* ── 1 · MAIRIE ET INTERCOMMUNALITÉ (planche C-Mairie) — coordonnées officielles de la
                  mairie + nom complet de l'intercommunalité. Fermée : « INTERCO · N quartiers ». ── */}
              <LigneCarte id="mairie" ic="◈" titre="Mairie et intercommunalité"
                sous={`${d.epci ?? ''}${d.population?.quartiers ? ` · ${d.population.quartiers.n_iris} quartiers` : ''}`}
                val={d.epci ?? undefined}>
                {/* FICHES-V9 (planche C-Mairie) — deux boîtes : INTERCOMMUNALITÉ (sigle en grand + nom complet),
                    puis MAIRIE (coordonnées officielles). Une seule ligne de sources en pied. */}
                <div className="flex flex-col gap-2">
                  {d.epci && (
                    <Boite>
                      <CapsLabel>Intercommunalité</CapsLabel>
                      <p className="font-mono text-[16px] font-bold leading-tight text-txt-hi">{d.epci}</p>
                      {d.epci_nom && <p className="mt-0.5 text-[12px] text-txt-mut">{d.epci_nom}</p>}
                    </Boite>
                  )}
                  {d.mairie && (() => {
                    const siteAff = d.mairie.site_officiel ? d.mairie.site_officiel.replace(/^https?:\/\//, '').replace(/\/$/, '') : null
                    return (
                    <Boite>
                      <CapsLabel>Mairie</CapsLabel>
                      <dl className="flex flex-col divide-y divide-line/60 text-[12px]">
                        <MairieLigne label="Adresse" val={[d.mairie.adresse, [d.mairie.code_postal, d.mairie.commune].filter(Boolean).join(' ')].filter(Boolean).join(', ') || null} />
                        <MairieLigne label="Téléphone" val={d.mairie.telephone} href={d.mairie.telephone ? `tel:${d.mairie.telephone.replace(/\s/g, '')}` : undefined} />
                        <MairieLigne label="E-mail" val={d.mairie.email} href={d.mairie.email ? `mailto:${d.mairie.email}` : undefined} />
                        <MairieLigne label="Site" val={siteAff} href={d.mairie.site_officiel ?? undefined} />
                        <MairieLigne label="Annuaire" val={d.mairie.url_annuaire ? 'Fiche service-public' : null} href={d.mairie.url_annuaire ?? undefined} />
                      </dl>
                    </Boite>
                    )
                  })()}
                </div>
                <Source nom="Insee · Annuaire de l'administration (service-public.fr)" />
              </LigneCarte>

              {/* ── 2 · POPULATION ET LOGEMENT (planche C-Population) — toutes sections FERMÉES par défaut. ── */}
              {/* RECETTE-PROD-1 (F) — vraie icône (glyphe maison) au lieu de la lettre « P ». */}
              <LigneCarte id="population" chiffre="habitants_n" ic="⌂" titre="Population et logement"
                sous={`${d.population.habitants != null ? `${fmt(d.population.habitants)} habitants` : ''}${d.population.logements != null ? `${d.population.habitants != null ? ' · ' : ''}${fmt(d.population.logements)} logements` : ''}`}
                val={d.population.habitants != null ? `${fmt(d.population.habitants)} hab.` : null}>
                {/* FICHES-V9 (Lot D, planche C-Population) — 4 tuiles, puis deux barres de composition,
                    puis vacants / construits avant 1991, puis le bloc « logement social · loi SRU ». */}
                <div className="grid grid-cols-2 gap-2">
                  {/* COMMUNE-FIX-1 (A1) — habitants = population LÉGALE (municipale) INSEE ; ménages = résidences
                      principales du recensement ; le niveau de vie vient de l'agrégat Filosofi (commune entière). */}
                  <Tuile v={fmt(d.population.habitants)} lbl="Habitants"
                    sub={d.population.habitants_etiquette ?? (d.population.habitants_millesime ? `population légale ${d.population.habitants_millesime}` : 'population municipale')} />
                  <Tuile v={fmt(d.population.logements)} lbl="Logements" />
                  <Tuile v={fmt(d.population.menages)} lbl="Résidences principales" />
                  <Tuile v={d.population.niveau_vie_moyen_eur != null ? `${fmt(d.population.niveau_vie_moyen_eur)} €` : '—'} lbl="Niveau de vie moyen" sub="par an · Filosofi" />
                </div>
                {d.marche && (
                  <Boite className="mt-2 flex flex-col gap-3">
                    <div>
                      <CapsLabel>Qui occupe les logements</CapsLabel>
                      {(() => {
                        const loc = Number(d.marche.locataires_pct); const prop = Number(d.marche.proprietaires_pct)
                        const autres = (d.marche as any).autres_loges_pct != null
                          ? Number((d.marche as any).autres_loges_pct)
                          : Math.max(0, Math.round((100 - loc - prop) * 10) / 10)
                        return <Bar parts={[
                          { label: 'Propriétaires', pct: prop, color: TOKENS.mint },
                          { label: 'Locataires', pct: loc, color: TOKENS.vizCyan },
                          ...(autres >= 1 ? [{ label: 'Logés gratuitement', pct: autres, color: TOKENS.txtMut }] : []),
                        ]} />
                      })()}
                    </div>
                    <div>
                      <CapsLabel>Type de logement</CapsLabel>
                      <Bar parts={[
                        { label: 'Maisons', pct: Number(d.marche.maisons_pct), color: TOKENS.stCreuser },
                        { label: 'Appartements', pct: Number(d.marche.apparts_pct), color: TOKENS.vizCyan },
                      ]} />
                    </div>
                  </Boite>
                )}
                {/* Vacants + âge du parc — la vacance par quartier (IRIS) sert de sous-ligne « selon le quartier ». */}
                {(d.population.vacants != null || d.population.parc_ancien_pct != null) && (
                  <Boite className="mt-2 flex flex-col divide-y divide-line/60">
                    {d.population.vacants != null && (
                      <LigneA lbl="Logements vacants"
                        sub={d.population.quartiers ? `de ${fmtDec(d.population.quartiers.vacance_min_pct)} à ${fmtDec(d.population.quartiers.vacance_max_pct)} % selon le quartier` : undefined}
                        val={`${fmt(d.population.vacants)}${d.population.vacance_pct != null ? ` · ${fmtDec(d.population.vacance_pct)} %` : ''}`} />
                    )}
                    {d.population.parc_ancien_pct != null && (
                      <LigneA lbl="Construits avant 1991" val={`${fmtDec(d.population.parc_ancien_pct)} %`} />
                    )}
                  </Boite>
                )}
                {/* Logement social · loi SRU — taux en grand, barre taux/objectif, inventaire, encadré de lecture,
                    répertoire des bailleurs (parc social RPLS). */}
                {d.sru && (() => {
                  const m = SRU_META[d.sru.statut] ?? SRU_META.conforme
                  const nbLls = d.sru.detail?.nb_lls
                  const taux = Number(d.sru.taux_lls)
                  const obj = Number(d.sru.objectif_pct)
                  const fill = (taux > 0 && obj > 0) ? Math.min(100, (taux / obj) * 100) : 0
                  return (
                    <Boite className="mt-2">
                      <CapsLabel>Logement social · loi SRU</CapsLabel>
                      <p className="flex items-baseline gap-2">
                        <span className="whitespace-nowrap font-mono text-[22px] font-bold leading-none" style={{ color: m.color }}>{taux.toLocaleString('fr-FR')} %</span>
                        <span className="text-[11px] text-txt-mut">de logements sociaux, pour un objectif de {obj.toLocaleString('fr-FR')} %</span>
                      </p>
                      <div className="mt-2 h-2 overflow-hidden rounded-full bg-line">
                        <span className="block h-full rounded-full" style={{ width: `${fill}%`, background: m.color }} />
                      </div>
                      {nbLls != null && (() => {
                        // le millésime servi est une longue chaîne (« inventaire LLS 01/01/2025 · périmètre… »)
                        // — on n'en garde que la date de l'inventaire pour la phrase (planche : « du 01/01/2025 »).
                        const invDate = (d.sru.millesime?.match(/\d{2}\/\d{2}\/\d{4}|\d{4}/) ?? [])[0]
                        return <p className="mt-2 text-[11px] text-txt"><b>{fmt(nbLls)} logements sociaux</b> à l'inventaire{invDate ? ` du ${invDate}` : ''}.</p>
                      })()}
                      <div className="mt-2 rounded-lg border px-3 py-2" style={{ borderColor: `${m.color}55`, background: `${m.color}14` }}>
                        <p className="text-[11px] leading-relaxed text-txt">{m.lecture}</p>
                      </div>
                      {d.parc_social?.logements != null && (
                        <p className="mt-2 text-[11px] text-txt-dim">Répertoire des bailleurs : {fmt(d.parc_social.logements)} logements{d.parc_social.construct_median != null ? `, année de construction médiane ${d.parc_social.construct_median}` : ''}.</p>
                      )}
                    </Boite>
                  )
                })()}
                {/* FICHES-V9 (Lot C) — ALLER PLUS LOIN → Étude de zone (planche C-Population), avant la ligne de sources. */}
                <APL outils={[{ titre: 'Étude de zone', sous: 'Étudier le potentiel autour d\'un point de la commune', data: 'etude-zone', onClick: () => ouvrirOutil(commune, insee, 'etude-zone') }]} />
                <Source nom="Insee (recensement, Filosofi) · répertoire des logements sociaux (RPLS) · inventaire loi SRU (DHUP) · Insee par quartier" />
              </LigneCarte>

              {/* ── 3 · MARCHÉ (planche C-Marché) — FUSION des anciennes sections « Prix » + « Activité ».
                  Prix médians · activité (annonces Radar) · acquéreurs récents. ── */}
              <LigneCarte id="marche" chiffre="prix_ancien_median_eur_m2" ic="↗" titre="Marché"
                sous={`ancien ${fmt(d.comparable?.ancien_median_eur_m2)} €/m²${d.foncier?.mutations_12m != null ? ` · ${fmt(d.foncier.mutations_12m)} ventes / 12 mois` : ''}`}
                val={tendPct != null ? `${Number(tendPct) > 0 ? '+' : ''}${fmtDec(tendPct)} %` : null}
                ton={tendPct != null && Number(tendPct) < 0 ? 'rouge' : 'vert'}>
                {/* FICHES-V9 (Lot D, planche C-Marché) — « Prix médians de la commune » en lignes (libellé,
                    sous-titre, valeur à droite), ancien et loyer en grand vert. */}
                <Boite>
                <CapsLabel>Prix médians de la commune</CapsLabel>
                <div className="flex flex-col divide-y divide-line/60">
                  <LigneP lbl="Ancien" sub={d.comparable?.ancien_n != null ? `${fmt(d.comparable.ancien_n)} ventes` : undefined}
                    val={d.comparable?.ancien_median_eur_m2 != null ? `${fmt(d.comparable.ancien_median_eur_m2)} €/m²` : '—'} fort />
                  {(['U', 'AU'] as const).map((fam) => {
                    const pz = d.foncier?.prix_terrain_nu.par_zone?.[fam]
                    return (
                      <LigneP key={fam} lbl={`Terrain nu en zone ${fam}`}
                        sub={pz?.calculable ? `${fmt(pz.n)} ventes` : (pz?.n != null ? `échantillon insuffisant · ${fmt(pz.n)} vente${pz.n > 1 ? 's' : ''}` : 'échantillon insuffisant')}
                        val={pz?.calculable ? `${fmt(pz.median_eur_m2)} €/m²` : '—'} />
                    )
                  })}
                  {/* Neuf VEFA déclarée (prix à l'acte) — peut être absent (Cilaos) → « — » + « aucune vente déclarée ». */}
                  <LigneP lbl="Neuf (VEFA)" sub={d.comparable?.neuf_eur_m2 != null ? (d.comparable?.neuf_n != null ? `${fmt(d.comparable.neuf_n)} ventes déclarées` : 'prix à l\'acte') : 'aucune vente déclarée'}
                    val={d.comparable?.neuf_eur_m2 != null ? `${fmt(d.comparable.neuf_eur_m2)} €/m²` : '—'} />
                  {d.loyer && (
                    <LigneP lbl="Loyer médian" sub={d.loyer.type && !/tous\s*types/i.test(d.loyer.type) ? `tous types · ${d.loyer.type}` : 'tous types'}
                      val={`${fmtDec(d.loyer.median_eur_m2)} €/m²/mois`} fort />
                  )}
                </div>
                </Boite>
                {/* Bloc Activité — ventes DVF + annonces Radar. */}
                {(() => {
                  const ma = d.marche_annonces
                  const vide = !ma || ma.sous_seuil
                  return (
                  <Boite className="mt-2">
                    <CapsLabel>Activité</CapsLabel>
                    <div className="flex flex-col divide-y divide-line/60">
                      <LigneA lbl="Ventes sur 12 mois" val={fmt(d.foncier?.mutations_12m)} />
                    {vide ? (
                      <p data-annonces-sans-objet className="py-1.5 text-[12px] text-txt-mut">Trop peu d'annonces relevées pour donner un prix demandé.</p>
                    ) : (
                      (() => {
                        // RECETTE-PROD-1 (F) — seuil UNIQUE 5 biens (= Radar) : sous 5, on n'affiche NI médian NI %.
                        const n = ma!.prix_demande_n ?? 0
                        const sous = ma!.demande_sous_seuil
                        const libSeuil = `sous le seuil (${fmt(n)} bien${n > 1 ? 's' : ''})`
                        return (
                          <>
                            <LigneA lbl="Biens en vente" val={fmt(ma!.biens)} />
                            {/* OUTIL-COMMUNES-FIX-1 — demandé (annonces Radar, tous types, relevé continu). */}
                            <LigneA lbl="Prix demandé médian" sub={ma!.prix_demande_n != null ? `${fmt(ma!.prix_demande_n)} annonces` : undefined}
                              val={sous ? libSeuil : (ma!.prix_demande_median_eur_m2 != null ? `${fmt(ma!.prix_demande_median_eur_m2)} €/m²` : '—')} />
                            <LigneA lbl="Écart avec le prix acté"
                              sub={sous ? undefined : 'indicatif : annonces et ventes ne portent pas sur les mêmes biens.'}
                              val={sous ? libSeuil : (ma!.ecart_demande_acte_pct != null ? `${ma!.ecart_demande_acte_pct > 0 ? '+' : ''}${fmtDec(ma!.ecart_demande_acte_pct)} %` : '—')} />
                            {!sous && ma!.ecart_demande_acte_pct != null && (
                              <div className="py-1">
                                <RepliLocal label="Pourquoi cet écart est indicatif">
                                  <p className="text-[10px] leading-snug text-txt-dim">Deux populations non comparables : annonces tous types et statuts mêlés, relevé continu, face aux ventes « ancien » du fichier des mutations (DVF) — fenêtre et composition différentes. Un repère de tendance, pas une marge de négociation.</p>
                                </RepliLocal>
                              </div>
                            )}
                            {sous && <p className="py-1 text-[10px] text-txt-dim">Prix demandé et écart servis à partir de {ma!.demande_seuil_n} biens relevés (robustesse Radar).</p>}
                          </>
                        )
                      })()
                    )}
                    </div>
                    {/* RECETTE-PROD-1 (F) — date du dernier relevé Radar. */}
                    {ma?.derniere_collecte && <p data-radar-collecte className="mt-1.5 text-[10px] text-txt-dim">Radar — dernier relevé le {fmtDateNum(ma.derniere_collecte)}.</p>}
                  </Boite>
                  )
                })()}
                {/* COMMUNE-FIX-1 (D13) — acquéreurs récents (PM) : endpoint dédié, 5 premiers + Scan patrimoine. */}
                <AcquereursPmCommune commune={commune} />
                {/* FICHES-V9 (Lot C) — ALLER PLUS LOIN → Outil Communes (planche C-Marché), avant la ligne de sources. */}
                <APL outils={[{ titre: 'Outil Communes', sous: 'Comparer prix, rythme et foncier des 24 communes', data: 'communes', onClick: () => ouvrirOutil(commune, insee, 'communes') }]} />
                <Source nom={`Valeurs foncières (DVF, ventes) · Radar LABUSE (annonces) · fichiers fonciers DGFiP (personnes morales)${d.loyer ? ' · observatoire local des loyers' : ''}`} />
              </LigneCarte>

              {/* ── 4 · PERMIS DE CONSTRUIRE (planche C-Permis) — rythme d'autorisation.
                  OUTIL-PERMIS-FIX-5 (Point 2) — le délai médian d'instruction ne s'affiche pas (jamais
                  mesuré, dépôt connu à l'année → gonflé). ── */}
              <LigneCarte id="construire" chiffre="permis_12m_n" ic="▤" titre="Permis de construire"
                sous={`${fmt(d.permis_bloc.permis_12m)} permis / 12 mois${d.permis_bloc.logements_12m != null ? ` · ${fmt(d.permis_bloc.logements_12m)} logements` : ''}`}
                val={null}>
                {/* FICHES-V9 (Lot D, planche C-Permis) — 3 tuiles (permis 12 mois, logements autorisés,
                    permis 5 ans), puis une boîte « par type » / « annulés ». */}
                <div className="grid grid-cols-3 gap-2">
                  <Tuile v={fmt(d.permis_bloc.permis_12m)} lbl="Permis" sub="sur 12 mois" />
                  <Tuile v={fmt(d.permis_bloc.logements_12m)} lbl="Logements" sub="autorisés" />
                  <Tuile v={fmt(d.permis_bloc.permis_5a)} lbl="Permis" sub="sur 5 ans" />
                </div>
                {/* KELFONCIER-FIX-2 (Lot D) — ventilation par type (PC/PA/DP/PD) sur 12 mois, source SITADEL ;
                    le sous-titre épelle les sigles. Les annulés sont déjà compris dans le total (dits en source). */}
                {((d.permis_bloc.permis_type_12m && Object.keys(d.permis_bloc.permis_type_12m).length > 0) || (d.permis_bloc.permis_annules_12m ?? 0) > 0) && (
                  <Boite className="mt-2">
                    <div className="flex flex-col divide-y divide-line/60">
                      {d.permis_bloc.permis_type_12m && Object.keys(d.permis_bloc.permis_type_12m).length > 0 && (
                        <LigneA lbl="Par type, sur 12 mois" sub="permis de construire, permis d'aménager, déclarations préalables"
                          val={(['PC', 'PA', 'DP', 'PD'] as const)
                            .filter((t) => (d.permis_bloc.permis_type_12m?.[t] ?? 0) > 0)
                            .map((t) => `${fmt(d.permis_bloc.permis_type_12m![t])} ${t}`).join(' · ') || '—'} />
                      )}
                      {(d.permis_bloc.permis_annules_12m ?? 0) > 0 && (
                        <LigneA lbl="Annulés" sub="déjà compris dans le total 12 mois" val={fmt(d.permis_bloc.permis_annules_12m!)} />
                      )}
                    </div>
                  </Boite>
                )}
                {/* FICHES-V9 (Lot D) — « Permis dormants » (planche) NON SERVI à l'échelle commune : aucun
                    décompte de permis > 3 ans sans achèvement n'est fourni (point_mort est un délai, pas un
                    compte). On n'affiche pas un 0 trompeur ; il reste dans l'outil Permis par parcelle. */}
                {/* FICHES-V9 (Lot C) — ALLER PLUS LOIN → Permis de la commune (planche C-Permis), avant la ligne de sources. */}
                <APL outils={[{ titre: 'Permis de la commune', sous: 'Lister et filtrer les autorisations d\'urbanisme', data: 'permis', onClick: () => ouvrirOutil(commune, insee, 'permis') }]} />
                <Source nom="Sitadel (autorisations, annulés compris)" />
              </LigneCarte>

              {/* ── 5 · FONCIER ET RARETÉ (planche C-Foncier). ── */}
              <LigneCarte id="foncier" chiffre="n_parcelles_commune" ic="◫" titre="Foncier et rareté"
                // OUTILS-P1-1 (pt 6) — l'horizon ZAN n'est PLUS mis en avant dans le sous-titre (il se
                // lisait comme une échéance ferme « ZAN 1,1 an ») : le sous-titre dit le compte FACTUEL de
                // parcelles ; l'horizon devient un SCÉNARIO dans le détail (« Scénario au rythme observé »).
                sous={`${fmt(d.foncier?.n_parcelles)} parcelles${d.foncier?.surface_ha != null ? ` · ${fmt(d.foncier.surface_ha)} ha` : ''}`}
                val={null}>
                {/* FICHES-V9 (Lot D, planche C-Foncier) — 4 tuiles, puis la boîte « zéro artificialisation
                    nette » (pourcentage consommé en grand, barre, 4 lignes). */}
                {d.foncier && (
                  <div className="grid grid-cols-2 gap-2">
                    <Tuile v={fmt(d.foncier.n_parcelles)} lbl="Parcelles" sub={`${fmt(d.foncier.surface_ha)} ha`} />
                    <Tuile v={fmt(d.densifiables?.parcelles)} lbl="Parcelles densifiables" sub="capacité résiduelle" />
                    <Tuile v={d.densifiables?.sdp_residuelle_m2 != null ? `${fmt(Math.round(d.densifiables.sdp_residuelle_m2 / 1e4))} ha` : '—'} lbl="Surface de plancher restante" sub="théorique" />
                    <Tuile v={fmt(d.foncier.stock_opportunites.n)} lbl="Terrain classé opportunité" sub={`${fmt(d.foncier.stock_opportunites.ha)} ha`} />
                  </div>
                )}
                {/* OUTILS-P1-1 (pt 6) / OUTIL-COMMUNES-FIX-2 #5 / FIX-4 LOT 5 — le budget « zéro artificialisation
                    nette » : part consommée, budget total, reste estimé, rythme observé, et un SCÉNARIO daté
                    (terme de la série Cerema 2021-2024, ≈ 1ᵉʳ janvier 2024) — une projection, pas une échéance. */}
                {r && (() => {
                  const pct = r['pct_budget_consomme'] != null ? Number(r['pct_budget_consomme']) : null
                  const ans = r['horizon_epuisement_ans'] != null ? Number(r['horizon_epuisement_ans']) : null
                  const annee = ans != null && ans > 0 ? 2024 + Math.round(ans) : null
                  // thème « zéro artificialisation nette » = gold (planche) ; seul « déjà dépassé » passe en rouge.
                  const col = ans != null && ans <= 0 ? TOKENS.stEcartee : TOKENS.stCreuser
                  return (
                    <Boite className="mt-3">
                      <div className="flex items-start justify-between gap-2">
                        <p className="label-caps text-txt-dim">Zéro artificialisation nette</p>
                        <p className="shrink-0 text-right leading-none">
                          <span className="font-mono text-[20px] font-bold text-txt-hi">{pct != null ? `${fmtDec(pct)} %` : '—'}</span>
                          <span className="mt-0.5 block text-[10px] text-txt-dim">consommés</span>
                        </p>
                      </div>
                      <div className="mt-2 h-2 overflow-hidden rounded-full bg-line">
                        <span className="block h-full rounded-full" style={{ width: `${Math.min(100, Math.max(0, pct ?? 0))}%`, background: TOKENS.stCreuser }} />
                      </div>
                      <div className="mt-2 flex flex-col divide-y divide-line/60">
                        <LigneA lbl="Budget total" val={fmtV(r['budget_zan_ha'], ' ha')} />
                        <LigneA lbl="Reste à consommer" sub="estimé" val={fmtV(r['reste_zan_ha'], ' ha')} />
                        <LigneA lbl="Rythme observé" val={fmtV(r['rythme_conso_ha_an'], ' ha/an')} />
                        <LigneA lbl="À ce rythme, budget épuisé"
                          sub={ans == null ? undefined : (ans <= 0 ? 'déjà dépassé · projection, pas une échéance réglementaire' : `dans ${fmtAns(ans)} · projection, pas une échéance réglementaire`)}
                          val={<span style={{ color: col }}>{ans == null ? '—' : (annee != null ? `vers ${annee}` : 'déjà dépassé')}</span>} />
                      </div>
                    </Boite>
                  )
                })()}
                <Source nom="Cadastre DGFiP · analyse LABUSE · consommation d'espaces Cerema (estimé)" />
              </LigneCarte>

              {/* ── 6 · URBANISME (planche C-Urbanisme). ── */}
              {/* OUTIL-COMMUNES-FIX-6 LOT 2 — pour une commune EN RÉVISION, le bandeau (et le détail) portent
                  la date de la DERNIÈRE PIÈCE de procédure (etat_au), pas celle de la PRESCRIPTION
                  (date_reglement, souvent ancienne). La Plaine-des-Palmistes : 27/11/2025, pas 24/09/2015. */}
              {d.plu_statut.indisponible || !d.plu_statut.statut ? (
                /* OUTIL-COMMUNES-FIX-14 LOT 4 — bloc Urbanisme EN PANNE : « indisponible », neutre (pas de
                   badge vert), comme les autres blocs. Avant, le repli portait « document local » → badge
                   vert + « Document local — document local. », lu à tort comme un renseignement. */
                <LigneCarte id="regle-plu" chiffre="statut_plu" ic="§" titre="Urbanisme"
                  sous="indisponible" val="indisponible">
                  <p className="text-[12px] leading-relaxed text-txt-mut">
                    Vérification du document d’urbanisme momentanément indisponible — réessayez.
                  </p>
                  <APL outils={[{ titre: 'Annuaire PLU', sous: 'Consulter le règlement et le zonage de la commune', data: 'plu', onClick: () => ouvrirOutil(commune, insee, 'plu') }]} />
                </LigneCarte>
              ) : (() => {
                const _revision = d.plu_statut.statut!.startsWith('en ')
                const _bandeauDate = _revision ? d.plu_statut.etat_au : d.plu_statut.date_reglement
                return (
              <LigneCarte id="regle-plu" chiffre="statut_plu" ic="§" titre="Urbanisme"
                /* FICHES-V9 (planche C-Urbanisme) — cas sans procédure : pastille COURTE « sans procédure »
                   (plus la phrase longue « aucune procédure connue au … » qui chevauchait le titre) ;
                   le sous-titre porte la date. */
                sous={d.plu_statut.statut!.startsWith('aucune') ? `PLU${d.plu_statut.etat_au ? ` · ${fmtDateNum(d.plu_statut.etat_au)}` : ''}` : `PLU ${d.plu_statut.statut}${_bandeauDate ? ` · ${fmtDateNum(_bandeauDate)}` : ''}`}
                val={d.plu_statut.statut!.startsWith('aucune') ? 'sans procédure' : d.plu_statut.statut} badge ton={d.plu_statut.statut === 'RNU' ? 'orange' : 'vert'}>
                {/* FICHES-V9 (Lot D, planche C-Urbanisme) — boîte « plan local d'urbanisme » (pastille d'état,
                    phrase de procédure, compétence, schéma de cohérence territoriale). */}
                {(() => {
                  const stat = d.plu_statut.statut!
                  const estRnu = stat === 'RNU'
                  const opposable = stat === 'à jour' || stat.startsWith('aucune')
                  const pastille = estRnu ? 'Règlement national' : _revision ? 'En révision' : opposable ? 'Approuvé' : sentenceCase(stat)
                  const col = estRnu ? TOKENS.stCreuser : TOKENS.mint
                  // Le détail « relevé Sudocuh » (souvent un statut composite, pas une procédure active) vit
                  // dans le repli. L'accroche dit l'état d'évolution : révision en cours, ou aucune procédure.
                  const phrase = estRnu
                    ? "Pas de plan local d'urbanisme opposable : c'est le règlement national d'urbanisme qui s'applique."
                    : _revision
                      ? (d.plu_statut.stade_texte ?? "Révision du plan local d'urbanisme en cours.")
                      : `Aucune procédure en cours${d.plu_statut.etat_au ? ` au ${fmtDateNum(d.plu_statut.etat_au)}` : ''}.`
                  // nom du schéma de cohérence territoriale en casse normale (source en capitales) : « SCoT du
                  // Grand Sud », « SCoT TCO ». On garde les sigles courts tout en capitales (TCO), on remet les
                  // particules en minuscules et les points cardinaux en casse de mot.
                  let scotNom: string | null = null
                  if (d.scot?.nom) {
                    const GEO = new Set(['sud', 'nord', 'est', 'ouest'])
                    const core = d.scot.nom.replace(/^s\.?c\.?o\.?t\.?\s*/i, '').split(/\s+/).map((w) => {
                      const low = w.toLowerCase()
                      if (_PART.has(low)) return low
                      if (GEO.has(low)) return low.charAt(0).toUpperCase() + low.slice(1)
                      if (w.length <= 4 && /^[A-ZÀ-Ü0-9]+$/.test(w)) return w
                      return w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()
                    }).join(' ')
                    scotNom = `SCoT ${core}`
                  }
                  const scotApprouve = d.scot ? (!d.scot.statut || /approuv/i.test(d.scot.statut)) : false
                  return (
                    <Boite>
                      <div className="flex items-start justify-between gap-2">
                        <p className="label-caps text-txt-dim">Plan local d'urbanisme</p>
                        <span className="shrink-0 rounded-md border px-2 py-0.5 text-[11px] font-medium" style={{ color: col, borderColor: `${col}66`, background: `${col}14` }}>{pastille}</span>
                      </div>
                      <p className="mt-1.5 text-[13px] font-semibold leading-snug text-txt-hi">{phrase}</p>
                      {_revision && d.plu_statut.piece_objet && <p className="mt-1 text-[11px] text-txt-dim">{d.plu_statut.piece_objet}</p>}
                      <div className="mt-2 flex flex-col divide-y divide-line/60">
                        {/* FICHES-V9 (Lot D) — compétence « Commune » : à La Réunion, le plan local d'urbanisme
                            est communal (aucun plan intercommunal servi par le modèle). */}
                        <LigneA lbl="Compétence" val="Commune" />
                        {scotNom && (
                          <LigneA lbl={scotNom}
                            val={scotApprouve
                              ? (d.scot!.date_approbation ? `approuvé le ${fmtDateNum(d.scot!.date_approbation)}` : 'approuvé')
                              : `${d.scot!.statut}${d.scot!.date_approbation ? ` (dossier du ${fmtDateNum(d.scot!.date_approbation)})` : ''}`} />
                        )}
                      </div>
                    </Boite>
                  )
                })()}
                {/* OUTIL-COMMUNES-FIX-2 #3 — sous RNU, PAS de rubrique « Zones du PLU » (la commune n'a pas de
                    PLU local). FICHES-V9 (Lot D) — légende en toutes lettres (Naturelle, Agricole, Urbaine, À urbaniser). */}
                {d.foncier?.repartition_zonage && d.plu_statut.statut !== 'RNU' && (() => {
                  const f = d.foncier.repartition_zonage.familles
                  return (
                    <Boite className="mt-2">
                      <CapsLabel right={`${d.foncier!.repartition_zonage!.total_ha.toLocaleString('fr-FR')} ha zonés`}>Zones du PLU</CapsLabel>
                      <Bar parts={[
                        { label: 'Naturelle', pct: f.N.pct, color: TOKENS.vizGreenDeep },
                        { label: 'Agricole', pct: f.A.pct, color: TOKENS.stCreuser },
                        { label: 'Urbaine', pct: f.U.pct, color: TOKENS.mint },
                        { label: 'À urbaniser', pct: f.AU.pct, color: TOKENS.vizCyan },
                      ]} />
                    </Boite>
                  )
                })()}
                {/* Programme local de l'habitat — une ligne (objectif de l'intercommunalité). */}
                <Boite className="mt-2">
                  {d.plh ? (() => {
                    // OUTIL-COMMUNES-FIX-2 #6 — un PLH dont la période est passée est dit ÉCHU.
                    // la période servie peut être verbeuse (« 2019-2025 (1er PLH-PILHI…) ») : on n'en garde
                    // que la plage d'années pour le sous-titre.
                    const periode = d.plh.periode?.match(/\d{4}\s*[-–]\s*\d{4}/)?.[0] ?? d.plh.periode
                    const finPlh = Number((/(\d{4})\s*$/.exec(periode ?? '') ?? [])[1])
                    const echu = finPlh > 0 && finPlh < new Date().getFullYear()
                    return (
                      <LigneA lbl="Programme local de l'habitat"
                        sub={`objectif de toute l'intercommunalité${d.epci ? ` (${d.epci})` : ''}${periode ? ` · ${periode}${echu ? ' (échu)' : ''}` : ''}`}
                        val={d.plh.obj_logements_an != null ? `${fmt(d.plh.obj_logements_an)} logements / an` : '—'}
                        subVal={d.plh.part_sociale_pct != null ? `dont ${Number(d.plh.part_sociale_pct).toLocaleString('fr-FR')} % social` : undefined} />
                    )
                  })() : (
                    <p data-plh-sans-objet className="text-[12px] text-txt-mut">Aucun programme local de l'habitat recensé pour l'intercommunalité {d.epci ?? ''}.</p>
                  )}
                </Boite>
                {/* Détail de la procédure (révision, débat PADD, chronologie, relevé Sudocuh) — déplié à la
                    demande pour ne rien perdre tout en gardant la section à l'image de la planche. */}
                {(() => {
                  const ps = d.plu_statut
                  const aDetail = !!(ps.etat_au || ps.debat_padd_tenu || ps.debat_recherche_le || (ps.chronologie?.length) || ps.procedure_sudocuh?.etat || (ps.statut === 'à jour' && ps.date_reglement))
                  if (!aDetail) return null
                  return (
                    <div className="mt-2">
                      <RepliLocal label="Détail de la procédure">
                        <div className="flex flex-col gap-1">
                          {ps.statut === 'à jour' && ps.date_reglement && (
                            <p className="text-[11px] text-txt-dim">Plan local d'urbanisme approuvé le {fmtDateNum(ps.date_reglement)}.</p>
                          )}
                          {ps.etat_au && (
                            <p className="text-[11px] text-txt-dim">{ps.etat_label || 'Dernière pièce connue de LABUSE'} : {fmtDateNum(ps.etat_au)}{ps.date_constat ? ` — vérifié le ${fmtDateNum(ps.date_constat)}` : ''}.</p>
                          )}
                          {ps.debat_padd_tenu && ps.sursis_autorise ? (
                            <p className="text-[11px] text-txt-dim">Débat sur le projet d'aménagement et de développement durables tenu le {fmtDateNum(ps.debat_padd_tenu)}. Le conseil a autorisé le maire à surseoir à statuer (délibération du {ps.sursis_autorise.date_fr ?? fmtDateNum(ps.sursis_autorise.date)}, {ps.sursis_autorise.article ?? 'art. 2'}). Une décision individuelle se vérifie dans le dossier de la parcelle.</p>
                          ) : ps.debat_padd_tenu ? (
                            <p className="text-[11px] text-txt-dim">Débat sur le projet d'aménagement et de développement durables tenu le {fmtDateNum(ps.debat_padd_tenu)} — sursis à statuer non armé (décision discrétionnaire du maire, non constatée).</p>
                          ) : ps.debat_recherche_le ? (
                            <p className="text-[11px] text-txt-dim">Pièce du débat sur le projet d'aménagement non retrouvée lors de la recherche du {fmtDateNum(ps.debat_recherche_le)} — pas de sursis servi.</p>
                          ) : null}
                          {ps.chronologie && ps.chronologie.length > 0 && (
                            <div className="mt-0.5">
                              <p className="text-[11px] font-medium text-txt-mut">Chronologie de la procédure</p>
                              <ul className="mt-0.5 flex flex-col gap-0.5">
                                {ps.chronologie.map((pc, i) => (
                                  <li key={i} className="text-[11px] leading-relaxed text-txt-dim">
                                    <span className="font-mono text-txt-mut">{fmtDateNum(pc.date)}</span>{' '}
                                    <span className={`rounded px-1 text-[9px] ${pc.nature === 'acte' ? 'bg-mint/15 text-mint' : 'bg-line-2 text-txt-dim'}`}>
                                      {pc.nature === 'acte' ? 'acte' : 'avancement'}</span>{' '}
                                    {pc.source_url
                                      ? <a href={pc.source_url} target="_blank" rel="noreferrer" className="text-txt hover:text-mint underline decoration-dotted">{pc.objet}</a>
                                      : <span className="text-txt">{pc.objet}</span>}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                          {ps.procedure_sudocuh?.etat && (
                            <p className="text-[11px] leading-relaxed text-txt-mut">
                              <b className="text-txt">Procédure (relevé Sudocuh{ps.procedure_sudocuh.millesime ? ` ${ps.procedure_sudocuh.millesime}` : ''})</b> : {ps.procedure_sudocuh.etat}{ps.procedure_sudocuh.prescription ? ` · prescrite le ${ps.procedure_sudocuh.prescription}` : ' · date de prescription non publiée'}.
                            </p>
                          )}
                        </div>
                      </RepliLocal>
                    </div>
                  )
                })()}
                {/* FICHES-V9 (Lot C) — ALLER PLUS LOIN → Annuaire PLU (planche C-Urbanisme), avant la ligne de sources. */}
                <APL outils={[{ titre: 'Annuaire PLU', sous: 'Consulter le règlement et le zonage de la commune', data: 'plu', onClick: () => ouvrirOutil(commune, insee, 'plu') }]} />
                {/* OUTIL-COMMUNES-FIX-6 LOT 4 — source = collectivité + date + lien servis. */}
                <Source nom={`${d.plu_statut.source_citation || 'Géoportail de l\'urbanisme'} · zonage du plan local d'urbanisme · programme local de l'habitat`} url={d.plu_statut.source_url} />
              </LigneCarte>
                )
              })()}

              {/* ── 7 · FISCALITÉ ET DISPOSITIFS (planche C-Fiscalite) — taxes + zonages + QPV/ORT (creux dits). ── */}
              {(() => {
                const o = d.ort
                const horsOrt = !o || o.statut === 'hors'
                // FICHES-V9 (Lot D, planche C-Fiscalite) — dispositifs ACTIFS (coche + nom · sigle + état),
                // les absents regroupés en « Non concerné : … ». Sigles toujours précédés du nom complet.
                const actifs: { nom: string; sigle?: string; note: string }[] = []
                const inactifs: string[] = []
                if (d.zfang_frr) actifs.push({ nom: "Zone franche d'activité", sigle: 'ZFANG', note: d.zfang_frr.zfang.regime === 'renforce' ? 'Régime renforcé.' : 'Régime standard.' })
                if (d.zfang_frr) {
                  const c = d.zfang_frr.frr.classement
                  if (c === 'hors') inactifs.push('France Ruralités Revitalisation (FRR)')
                  else actifs.push({ nom: 'France Ruralités Revitalisation', sigle: 'FRR', note: c === 'totalite' ? 'Commune classée en totalité.' : 'Commune classée en partie (les Hauts).' })
                }
                if (horsOrt) inactifs.push('opération de revitalisation de territoire (ORT)')
                else if (o!.statut === 'acv') actifs.push({ nom: 'Action cœur de ville', sigle: 'ACV', note: 'Commune signataire.' })
                else if (o!.statut === 'pvd') actifs.push({ nom: 'Petites villes de demain', sigle: 'PVD', note: 'Commune signataire.' })
                else actifs.push({ nom: 'Opération de revitalisation de territoire', sigle: 'ORT', note: o!.ort_signee ? 'Commune signataire.' : "Dans l'intercommunalité, commune non signataire." })
                if (d.qpv.length > 0) actifs.push({ nom: 'Quartier prioritaire', sigle: 'QPV', note: `${d.qpv.length} quartier${d.qpv.length > 1 ? 's' : ''}.` })
                else inactifs.push('quartier prioritaire (QPV)')
                if (d.anru.length > 0) actifs.push({ nom: 'Renouvellement urbain', sigle: 'NPNRU', note: `${d.anru.length} périmètre${d.anru.length > 1 ? 's' : ''}.` })
                else inactifs.push('renouvellement urbain (NPNRU)')
                const fi = d.fiscalite
                return (
                <LigneCarte id="fiscalite" chiffre="tfpb_taux_pct" ic="₣" titre="Fiscalité et dispositifs"
                  sous={`${actifs.length} dispositif${actifs.length > 1 ? 's' : ''}${d.zonage_abc ? ` · zone ${d.zonage_abc.zone}` : ''}`}
                  val={horsOrt ? null : (o!.statut === 'acv' ? 'ACV' : o!.statut === 'pvd' ? 'PVD' : 'ORT')}>
                  {/* DISPOSITIFS DE LA COMMUNE */}
                  <Boite>
                    <CapsLabel>Dispositifs de la commune</CapsLabel>
                    {actifs.length > 0 ? (
                      <div className="flex flex-col divide-y divide-line/60">
                        {actifs.map((a, i) => <DispoLigne key={i} nom={a.nom} sigle={a.sigle} note={a.note} />)}
                      </div>
                    ) : <p className="text-[12px] text-txt-mut">Aucun dispositif actif recensé.</p>}
                    {inactifs.length > 0 && (
                      <p className="mt-2 border-t border-line pt-2 text-[11px] leading-snug text-txt-dim">Non concerné : {inactifs.join(' · ')}.</p>
                    )}
                  </Boite>
                  {/* TAXES ET TAUX */}
                  <Boite className="mt-2">
                    <CapsLabel>Taxes et taux</CapsLabel>
                    <div className="flex flex-col divide-y divide-line/60">
                      <LigneA lbl="Taxe foncière bâti" val={fi?.tfpb_commune_pct != null ? `${fmtDec(fi.tfpb_commune_pct)} %` : '—'}
                        subVal={fi?.tfpb_epci_pct != null ? `+ ${fmtDec(fi.tfpb_epci_pct)} % intercommunalité` : undefined} />
                      <LigneA lbl="Taxe foncière non bâti" val={fi?.tfpnb_commune_pct != null ? `${fmtDec(fi.tfpnb_commune_pct)} %` : '—'}
                        subVal={fi?.tfpnb_epci_pct != null ? `+ ${fmtDec(fi.tfpnb_epci_pct)} % intercommunalité` : undefined} />
                      <LigneA lbl="Ordures ménagères" val={fi?.teom_pct != null ? `${fmtDec(fi.teom_pct)} %` : '—'} />
                      <LigneA lbl="Taxe d'aménagement" val={d.taxe_amenagement?.part_communale_pct != null ? `${fmtDec(d.taxe_amenagement.part_communale_pct)} %` : 'non déterminée'} />
                      <LigneA lbl="Zonage A / B / C" val={d.zonage_abc ? d.zonage_abc.zone : 'non déterminée'} />
                    </div>
                    {(() => {
                      // le millésime servi peut être verbeux (« Taux communal au 01/01/2022 (délibération…) ») :
                      // on n'en garde que la date pour la note (planche : « part communale au 01/01/2022 »).
                      const taDate = (d.taxe_amenagement?.millesime?.match(/\d{2}\/\d{2}\/\d{4}|\d{4}/) ?? [])[0]
                      return <p className="mt-2 text-[11px] leading-snug text-txt-dim">Taxe d'aménagement : part communale{taDate ? ` au ${taDate}` : ''}, à confirmer en mairie.</p>
                    })()}
                    {d.fiscalite?.perime && (
                      <p data-fiscalite-perime className="mt-1 text-[11px] text-st-creuser">Taxes foncières ingérées il y a plus d'un an — à rafraîchir (fichier annuel).</p>
                    )}
                  </Boite>
                  <Source nom="DGFiP (recensement des éléments d'imposition) · DHUP (zonage A/B/C) · ANCT (dispositifs territoriaux)" />
                </LigneCarte>
                )
              })()}

              {/* ── 8 · RISQUES ET CONTRAINTES (planche C-Risques). ── */}
              <LigneCarte id="risques" chiffre="ppr_pct" ic="⚠" titre="Risques et contraintes"
                /* FICHES-V9 — sous-titre COURT (tient sur une ligne, pas de « … ») ; les arrêtés CatNat
                   vivent dans la section ouverte. */
                sous="PPR · mouvement de terrain"
                val={d.risques.ppr_pct != null ? `${fmtDec(d.risques.ppr_pct)} % en PPR` : (d.risques.parc_national ? 'Parc National' : null)}
                badge={d.risques.ppr_pct != null} ton="orange">
                {/* FICHES-V9 (Lot D, planche C-Risques) — boîte gold « part des parcelles concernées » avec
                    barres, boîte inondation / parc national, boîte catastrophes naturelles. */}
                {(() => {
                  const gold = TOKENS.stCreuser
                  const inond = d.risques.azi_tri
                  // On écarte les identifiants techniques bruts (ex. « FRL_TRI_SAINT_PAUL ») : seuls les
                  // libellés lisibles sont montrés ; sinon on dit simplement qu'un document couvre la commune.
                  const inondLibs = inond
                    ? [...(inond.azi ?? []).map((x: { libelle?: string }) => x.libelle), ...(inond.tri ?? []).map((x: { libelle?: string }) => x.libelle)]
                        .filter((l): l is string => !!l && !/^[A-Z0-9_]+$/.test(l.trim()))
                    : []
                  const nDocs = inond ? (inond.azi?.length ?? 0) + (inond.tri?.length ?? 0) : 0
                  const inondVal = inondLibs.length
                    ? inondLibs.join(' · ')
                    : (nDocs ? 'commune couverte' : (inond ? 'aucun document recensé' : null))
                  const det = d.risques.catnat_detail ?? []
                  const nTot = d.risques.catnat_arretes ?? d.risques.catnat_perils ?? det.length
                  const dateArr = (a: { date_debut: string | null; date_arrete: string | null }) => a.date_debut ? fmtDateNum(a.date_debut) : (a.date_arrete ? fmtDateNum(a.date_arrete) : '')
                  const ligneArr = (a: typeof det[number], i: number) => (
                    <div key={`${a.code_national ?? 'catnat'}-${i}`} className="flex items-baseline justify-between gap-2 py-1.5">
                      <span className="min-w-0 break-words text-[12px] text-txt">{sentenceCase(a.type_peril)}</span>
                      <span className="tnum shrink-0 text-[11px] text-txt-dim">{dateArr(a)}</span>
                    </div>
                  )
                  const reste = catnatReste(d.risques.catnat_perils, det.length, 3)
                  return (
                    <div className="flex flex-col gap-2">
                      {/* Part des parcelles concernées (exposition PPR + mouvement de terrain) */}
                      <div className="rounded-lg border px-3 py-2.5" style={{ borderColor: `${gold}55`, background: `${gold}10` }}>
                        <p className="label-caps mb-2" style={{ color: gold }}>Part des parcelles concernées</p>
                        <div className="flex flex-col gap-2.5">
                          <BarreSimple lbl="Plan de prévention des risques" pct={d.risques.ppr_pct} color={gold} />
                          <BarreSimple lbl="Aléa mouvement de terrain" pct={d.risques.mouvement_terrain_pct} color={gold} />
                        </div>
                      </div>
                      {/* Inondation / parc national */}
                      {(inondVal != null || d.risques.parc_national != null) && (
                        <Boite>
                          <div className="flex flex-col divide-y divide-line/60">
                            {inondVal != null && <LigneA lbl="Inondation" sub="atlas des zones inondables" val={inondVal} valWrap />}
                            <LigneA lbl="Parc national" val={d.risques.parc_national == null ? 'indisponible' : (d.risques.parc_national ? "Aire d'adhésion" : 'hors')} />
                          </div>
                        </Boite>
                      )}
                      {/* Catastrophes naturelles — 3 derniers arrêtés + lien vers tous */}
                      <Boite>
                        <CapsLabel>Catastrophes naturelles{d.risques.catnat_arretes != null ? ` · ${fmt(nTot)} arrêté${nTot > 1 ? 's' : ''}` : ''}</CapsLabel>
                        {d.risques.catnat_arretes == null ? (
                          <p className="text-[12px] text-txt-mut">Recensement des arrêtés momentanément indisponible.</p>
                        ) : det.length === 0 ? (
                          <p className="text-[12px] text-txt-mut">Aucun arrêté de catastrophe naturelle recensé.</p>
                        ) : (
                          <>
                            <div className="flex flex-col divide-y divide-line/60">
                              {det.slice(0, 3).map(ligneArr)}
                            </div>
                            {(det.length > 3 || reste > 0) && (
                              <div className="mt-1.5">
                                <RepliLocal label={`Voir les ${fmt(nTot)} arrêtés`}>
                                  <div className="flex flex-col divide-y divide-line/60">
                                    {det.slice(3).map((a, i) => ligneArr(a, i + 3))}
                                    {reste > 0 && <p className="py-1.5 text-[11px] text-txt-dim">et {reste} autre{reste > 1 ? 's' : ''} au relevé source…</p>}
                                  </div>
                                </RepliLocal>
                              </div>
                            )}
                          </>
                        )}
                      </Boite>
                    </div>
                  )
                })()}
                <Source nom="DEAL Réunion — plan de prévention des risques et aléas · base Gaspar (arrêtés de catastrophe naturelle) · BD TOPO (parc national)" />
              </LigneCarte>

              {/* RECETTE-PROD-1 (F) — section « Équipements et desserte » RETIRÉE : elle ne portait AUCUN
                  chiffre commune (BPE/transport/fibre/assainissement ne sont servis qu'« autour d'un point »
                  dans l'Étude de zone), juste un renvoi — or la tuile « Étude de zone » est déjà en tête de
                  fiche. Vic : pas de section vide. */}
            </div>

            {/* FICHE-COMMUNE-2 (C1) — pied : les compteurs sont PRÉCALCULÉS chaque nuit et servis tels quels
                (ouverture < 500 ms). La date du calcul est dite. `cache_calcule_le === null` = calcul en direct. */}
            {/* COMMUNE-FIX-1 (A4) — le job nocturne fiche-commune-cache est RÉINSCRIT au registre CRON
                (précalcul quotidien réel, wrapper run-job.sh) : le pied affiche la VRAIE date du dernier
                précalcul et peut de nouveau dire « rafraîchis chaque nuit » sans mentir. */}
            {/* RECETTE-2 (B1) — pied « Compteurs précalculés le … · Données de contexte … » retiré. */}
          </>
        )}
      </div>
    </aside>
    </CommuneAccProvider>
  )
}
