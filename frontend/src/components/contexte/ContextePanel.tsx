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

// RECETTE-PROD-1 (F) — `ton` optionnel : colore la valeur selon la tension (vert/orange/rouge), au lieu
// du vert systématique de `strong`. Sert à aligner « Horizon d'épuisement » sur le signal ZAN (alerte).
function RowT({ lbl, val, strong, ton }: { lbl: string; val: string; strong?: boolean; ton?: 'vert' | 'orange' | 'rouge' }) {
  return (
    <div className="flex items-baseline justify-between gap-2 py-0.5">
      <span className="min-w-0 text-txt-mut">{lbl}</span>
      {/* COMMUNE-FIX-2 (défilement horizontal) — la valeur peut être une longue phrase (p. ex. la
          ligne « Par quartier … ») : `min-w-0` + `break-words` au lieu de `shrink-0` pour qu'elle
          revienne à la ligne au lieu de pousser la largeur de la fiche (plus de scroll horizontal). */}
      <span className={`tnum min-w-0 break-words text-right ${strong ? 'font-semibold ' : ''}${ton ? '' : strong ? 'text-mint' : 'text-txt'}`}
        style={ton ? { color: TON_COL[ton] } : undefined}>{val}</span>
    </div>
  )
}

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
    <div className="flex gap-2">
      <dt className="w-[74px] shrink-0 text-txt-dim">{label}</dt>
      <dd className="min-w-0 flex-1 break-words text-txt">
        {val == null ? <span className="italic text-txt-dim">Absent</span>
          : href ? <a href={href} target="_blank" rel="noreferrer" className="text-mint hover:underline">{val}</a> : val}
      </dd>
    </div>
  )
}

function fmtDateFr(iso: string): string {
  try { return new Intl.DateTimeFormat('fr-FR', { day: '2-digit', month: 'long', year: 'numeric' }).format(new Date(iso)) }
  catch { return iso }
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
const casseNom = (s: string): string =>
  s.toLowerCase().replace(/(^|[\s\-'’])(\p{L}[\p{L}]*)/gu, (_m, sep: string, mot: string) =>
    sep + (sep && /\s/.test(sep) && _PART.has(mot) ? mot : mot.charAt(0).toUpperCase() + mot.slice(1)))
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
  return (
    <div className="mt-2 border-t border-line pt-2">
      <p className="mb-1 text-[11px] text-txt-dim">Acquéreurs récents (personnes morales) <span className="text-txt-mut">depuis {d.depuis_millesime}</span></p>
      <div className="flex flex-col gap-0.5 text-[12px]">
        {top.map((g) => (
          g.siren
            ? <button key={g.siren} data-acquereur-pm onClick={() => ouvrirScan(g.siren!)}
                className="flex items-baseline justify-between gap-2 py-0.5 text-left hover:text-mint">
                <span className="min-w-0 break-words">{g.nom ? casseNom(g.nom) : g.siren}</span>
                <span className="tnum shrink-0 text-txt-mut">{g.n} parc. · {g.dernier}</span>
              </button>
            : <div key="anon" className="flex items-baseline justify-between gap-2 py-0.5 text-txt-mut">
                <span className="min-w-0 break-words">Acquéreur non identifié</span><span className="tnum shrink-0">{g.n} parc.</span>
              </div>
        ))}
      </div>
      {d.n_total > top.length && (
        <button data-acquereurs-scan onClick={() => { const s = useApp.getState(); s.setCommune(commune); s.setModule('communes'); s.setCommunesTableOpen(true); s.setContexteCommune(null) }}
          className="mt-1 text-[11px] text-mint hover:underline">Tous les acquéreurs ({d.n_total}) dans l'outil Communes</button>
      )}
      <p className="mt-1 text-[10px] leading-snug text-txt-dim">{d.source ?? 'Fichiers fonciers (changement de propriétaire PM entre millésimes) — un constat, pas une vente affirmée.'}</p>
    </div>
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
                sous={`${d.epci ?? ''}${d.population?.quartiers ? ` · ${d.population.quartiers.n_iris} quartiers (IRIS)` : ''}`}
                val={d.epci ?? undefined}>
                <div className="flex flex-col gap-0.5 text-[12px]">
                  <RowT lbl="Intercommunalité" val={d.epci ?? '—'} />
                  {d.epci_nom && <p className="-mt-0.5 mb-0.5 text-[10px] text-txt-dim">{d.epci_nom}</p>}
                </div>
                {d.mairie && (
                  <div className="mt-2 border-t border-line pt-2">
                    <dl className="space-y-1.5 text-[12px]">
                      <MairieLigne label="Adresse" val={[d.mairie.adresse, [d.mairie.code_postal, d.mairie.commune].filter(Boolean).join(' ')].filter(Boolean).join(', ') || null} />
                      <MairieLigne label="Téléphone" val={d.mairie.telephone} href={d.mairie.telephone ? `tel:${d.mairie.telephone.replace(/\s/g, '')}` : undefined} />
                      <MairieLigne label="E-mail" val={d.mairie.email} href={d.mairie.email ? `mailto:${d.mairie.email}` : undefined} />
                      <MairieLigne label="Site officiel" val={d.mairie.site_officiel} href={d.mairie.site_officiel ?? undefined} />
                      <MairieLigne label="Annuaire" val={d.mairie.url_annuaire ? 'Fiche service-public' : null} href={d.mairie.url_annuaire ?? undefined} />
                    </dl>
                    <p className="mt-2 text-[10px] leading-snug text-txt-dim">{d.mairie.source}{d.mairie.date_import ? ` · relevé le ${fmtDateFr(d.mairie.date_import)}` : ''}</p>
                  </div>
                )}
                <Source nom="INSEE · Annuaire de l'administration" />
              </LigneCarte>

              {/* ── 2 · POPULATION ET LOGEMENT (planche C-Population) — toutes sections FERMÉES par défaut. ── */}
              {/* RECETTE-PROD-1 (F) — vraie icône (glyphe maison) au lieu de la lettre « P ». */}
              <LigneCarte id="population" chiffre="habitants_n" ic="⌂" titre="Population et logement"
                sous={`${d.population.logements != null ? `${fmt(d.population.logements)} logts` : ''}${d.population.vacance_pct != null ? ` · ${fmtDec(d.population.vacance_pct)} % vacants` : ''} · INSEE`}
                val={d.population.habitants != null ? `${fmt(d.population.habitants)} hab.` : null}>
                <div className="mb-2 flex flex-col gap-0.5 text-[12px]">
                  {/* COMMUNE-FIX-1 (A1) — habitants = population LÉGALE (municipale) INSEE, plus l'agrégat
                      Filosofi qui sous-estimait ; ménages = résidences principales (RP). Filosofi ne sert
                      plus QUE le niveau de vie. */}
                  {d.population.habitants != null && <RowT lbl="Habitants (population municipale)" val={fmt(d.population.habitants)} strong />}
                  {/* COHERENCE-FIX-1 (lot E) — l'étiquette du back (« Population légale 2023 (INSEE) ») :
                      la source et SON année, jamais un chiffre daté sans date. */}
                  {(d.population.habitants_etiquette || d.population.habitants_millesime) && <p className="-mt-0.5 mb-0.5 text-[10px] text-txt-dim">{d.population.habitants_etiquette ?? `Population municipale légale INSEE · millésime ${d.population.habitants_millesime}`}{d.population.habitants_pop_totale != null ? ` · population totale ${fmt(d.population.habitants_pop_totale)}` : ''}</p>}
                  {/* OUTIL-COMMUNES-FIX-2 #6 — la valeur servie EST le compte de résidences principales du RP
                      (base légale), pas la série INSEE « ménages » (non ingérée) : on la nomme pour ce
                      qu'elle est, sans l'appeler « ménages ». */}
                  {d.population.menages != null && <RowT lbl="Résidences principales (RP)" val={fmt(d.population.menages)} />}
                  {/* #6 — le niveau de vie Filosofi vient d'une AGRÉGATION GÉOGRAPHIQUE locale (dépend du
                      rattachement des parcelles), pas de la valeur communale officielle INSEE : on le dit. */}
                  {d.population.niveau_vie_moyen_eur != null && <RowT lbl="Niveau de vie moyen (commune entière, Filosofi)" val={`${fmt(d.population.niveau_vie_moyen_eur)} €/an`} />}
                  {d.population.logements != null && <RowT lbl="Logements" val={`${fmt(d.population.logements)}${d.population.vacants != null ? ` · ${fmt(d.population.vacants)} vacants (${fmtDec(d.population.vacance_pct)} %)` : ''}`} />}
                  {/* DONNEES-1 lot 2.4 — âge du parc (RP2022) : part construit avant 1991 = stock ancien. */}
                  {d.population.parc_ancien_pct != null && <RowT lbl="Parc construit avant 1991" val={`${fmtDec(d.population.parc_ancien_pct)} %`} />}
                  {d.parc_social?.logements != null && <RowT lbl="Parc social (RPLS)" val={`${fmt(d.parc_social.logements)} logts${d.parc_social.construct_median != null ? ` · constr. médiane ${d.parc_social.construct_median}` : ''}`} />}
                </div>
                {d.marche && (
                  <div className="mb-2 flex flex-col gap-2.5">
                    {(() => {
                      const loc = Number(d.marche.locataires_pct); const prop = Number(d.marche.proprietaires_pct)
                      const autres = (d.marche as any).autres_loges_pct != null
                        ? Number((d.marche as any).autres_loges_pct)
                        : Math.max(0, Math.round((100 - loc - prop) * 10) / 10)
                      return <Bar parts={[
                        { label: 'locataires', pct: loc, color: TOKENS.vizCyan },
                        { label: 'propriétaires', pct: prop, color: TOKENS.mint },
                        ...(autres >= 1 ? [{ label: 'logés gratuitement', pct: autres, color: TOKENS.txtMut }] : []),
                      ]} />
                    })()}
                    <Bar parts={[
                      { label: 'maisons', pct: Number(d.marche.maisons_pct), color: TOKENS.stSurveiller },
                      { label: 'appartements', pct: Number(d.marche.apparts_pct), color: TOKENS.vizCyan },
                    ]} />
                  </div>
                )}
                {/* Parc social / SRU — taux et objectif (maquette : « Parc social RPLS, taux SRU, objectif »). */}
                {d.sru && (() => {
                  const m = SRU_META[d.sru.statut] ?? SRU_META.conforme
                  const nbLls = d.sru.detail?.nb_lls
                  const taux = Number(d.sru.taux_lls)
                  // COMMUNE-FIX-1 (A3) — la base du taux SRU est le nombre de RÉSIDENCES PRINCIPALES
                  // (base légale SRU), pas les ménages Filosofi ni le parc de logements : on la reconstitue
                  // (nb_lls / taux) et on l'écrit, pour que 7 499 LLS et 18,33 % soient lus cohéremment.
                  const baseSru = (nbLls != null && taux > 0) ? Math.round(nbLls / (taux / 100)) : null
                  return (
                    <div className="rounded-lg border px-3 py-2" style={{ borderColor: `${m.color}55`, background: `${m.color}14` }}>
                      <span className="font-mono text-[14px] font-bold" style={{ color: m.color }}>SRU {taux.toLocaleString('fr-FR')} %</span>
                      <span className="ml-2 text-[11px] text-txt-mut">objectif {Number(d.sru.objectif_pct).toLocaleString('fr-FR')} %</span>
                      {nbLls != null && (
                        <p className="mt-1 text-[11px] text-txt"><b>{fmt(nbLls)} logements sociaux (LLS)</b> — stock au dernier inventaire SRU{d.sru.millesime ? ` · ${d.sru.millesime}` : ''}.</p>
                      )}
                      {baseSru != null && (
                        <p className="mt-0.5 text-[10px] text-txt-dim">Le taux de {taux.toLocaleString('fr-FR')} % rapporte ces LLS aux résidences principales retenues pour la SRU (≈ {fmt(baseSru)}) — base différente des ménages ci-dessus.</p>
                      )}
                      <p className="mt-1 text-[11px] leading-relaxed text-txt">{m.lecture}</p>
                    </div>
                  )
                })()}
                {/* FICHES-V9 (Lot C) — « vacance par quartier » (IRIS) déplacée ici depuis l'ancienne
                    section Identité : la planche Population montre la ventilation du logement par quartier.
                    Médiane EN PREMIER (l'étendue brute 0→100 % vient de petits IRIS, trompeuse comme lecture). */}
                {d.population?.quartiers && (
                  <div className="mt-2 border-t border-line pt-2 text-[12px]">
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="min-w-0 text-txt-mut">Vacance par quartier ({d.population.quartiers.n_iris} IRIS)</span>
                      <span className="tnum shrink-0 text-right text-txt">médiane {fmtDec(d.population.quartiers.vacance_mediane_pct)} %</span>
                    </div>
                    <p className="mt-0.5 text-[10px] leading-snug text-txt-dim">étendue {fmtDec(d.population.quartiers.vacance_min_pct)}–{fmtDec(d.population.quartiers.vacance_max_pct)} % selon l'IRIS (petits IRIS inclus)</p>
                  </div>
                )}
                <Source nom={`${d.population.source}${d.parc_social ? ` · ${d.parc_social.source}` : ''} · Inventaire SRU (DHUP) · Insee RP par IRIS`} />
                {/* FICHES-V9 (Lot C) — ALLER PLUS LOIN → Étude de zone (planche C-Population). */}
                <APL outils={[{ titre: 'Étude de zone', sous: 'Étudier le potentiel autour d\'un point de la commune', data: 'etude-zone', onClick: () => ouvrirOutil(commune, insee, 'etude-zone') }]} />
              </LigneCarte>

              {/* ── 3 · MARCHÉ (planche C-Marché) — FUSION des anciennes sections « Prix » + « Activité ».
                  Prix médians · activité (annonces Radar) · acquéreurs récents. ── */}
              <LigneCarte id="marche" chiffre="prix_ancien_median_eur_m2" ic="↗" titre="Marché"
                sous={`ancien ${fmt(d.comparable?.ancien_median_eur_m2)} €/m²${d.foncier?.mutations_12m != null ? ` · ${fmt(d.foncier.mutations_12m)} ventes / 12 mois` : ''}`}
                val={tendPct != null ? `${Number(tendPct) > 0 ? '+' : ''}${fmtDec(tendPct)} %` : null}
                ton={tendPct != null && Number(tendPct) < 0 ? 'rouge' : 'vert'}>
                {/* Bloc Prix médians */}
                <p className="mb-1 text-[11px] font-medium text-txt-mut">Prix médians</p>
                <div className="flex flex-col gap-0.5 text-[12px]">
                  <RowT lbl="Ancien médian (commune entière)" val={`${fmt(d.comparable?.ancien_median_eur_m2)} €/m²${d.comparable?.ancien_n != null ? ` · n ${fmt(d.comparable.ancien_n)}` : ''}`} strong />
                  {/* Neuf VEFA déclarée (prix à l'acte) — peut être absent (Cilaos : neuf_eur_m2 = null) → « — ».
                      FICHES-V9 (Lot C) — la ligne « Neuf inféré sur la parcelle » (prix_neuf_observe) est RETIRÉE. */}
                  <RowT lbl="Neuf (VEFA déclarée, prix à l'acte)" val={d.comparable?.neuf_eur_m2 != null ? `${fmt(d.comparable.neuf_eur_m2)} €/m²${d.comparable?.neuf_n != null ? ` · n ${fmt(d.comparable.neuf_n)}` : ''}` : '—'} />
                  {tendPct != null && <RowT lbl="Tendance sur 12 mois" val={`${Number(tendPct) > 0 ? '+' : ''}${fmtDec(tendPct)} %`} />}
                </div>
                {d.foncier?.prix_terrain_nu.par_zone && (
                  <div className="mt-2 flex gap-5 border-t border-line pt-2">
                    {(['U', 'AU'] as const).map((fam) => {
                      const pz = d.foncier!.prix_terrain_nu.par_zone?.[fam]
                      return pz?.calculable
                        ? <div key={fam}><p className="font-mono text-lg font-bold text-txt-hi">{fmt(pz.median_eur_m2)} €/m²</p><p className="text-[10px] text-txt-dim">terrain nu zone {fam} · {fmt(pz.n)} ventes</p></div>
                        // OUTILS-P1-1 (pt 6) — prix masqué (sous le seuil) : « Échantillon insuffisant · N vente(s) »
                        // avec le COMPTE réel (jamais un chiffre trompeur), plutôt qu'un « < seuil » muet.
                        : <div key={fam}><p className="font-mono text-[12px] text-txt-mut">zone {fam} —</p><p className="text-[10px] text-txt-dim">Échantillon insuffisant · {pz?.n != null ? `${fmt(pz.n)} vente${pz.n > 1 ? 's' : ''}` : `moins de ${d.foncier!.prix_terrain_nu.seuil_n} ventes`}</p></div>
                    })}
                  </div>
                )}
                {d.loyer && (
                  <div className="mt-2 flex flex-col gap-0.5 border-t border-line pt-2 text-[12px]">
                    <RowT lbl={`Loyer médian${d.loyer.type ? ` (${d.loyer.type})` : ''}`} val={`${fmtDec(d.loyer.median_eur_m2)} €/m²`} strong />
                  </div>
                )}
                {/* Bloc Activité (fusion de l'ancienne section « Activité ») — ventes DVF + annonces Radar. */}
                {(() => {
                  const ma = d.marche_annonces
                  const vide = !ma || ma.sous_seuil
                  return (
                  <div className="mt-2 border-t border-line pt-2">
                    <p className="mb-1 text-[11px] font-medium text-txt-mut">Activité</p>
                    <div className="flex flex-col gap-0.5 text-[12px]">
                      <RowT lbl="Ventes (12 mois, DVF)" val={fmt(d.foncier?.mutations_12m)} />
                    </div>
                    {vide ? (
                      <p data-annonces-sans-objet className="mt-1 text-[12px] text-txt-mut">Pas d'annonce repérée sur cette commune{ma ? ` (${ma.biens} bien(s), seuil ${ma.seuil_n})` : ''}. Le Radar affine la couverture au fil des relevés.</p>
                    ) : (
                      (() => {
                        // RECETTE-PROD-1 (F) — seuil UNIQUE 5 biens (= Radar) : sous 5, on n'affiche NI médian NI %.
                        const n = ma!.prix_demande_n ?? 0
                        const sous = ma!.demande_sous_seuil
                        const libSeuil = `sous le seuil (${fmt(n)} bien${n > 1 ? 's' : ''})`
                        return (
                          <div className="flex flex-col gap-0.5 text-[12px]">
                            <RowT lbl="Biens en vente" val={fmt(ma!.biens)} />
                            {/* OUTIL-COMMUNES-FIX-1 (à corriger 6) — demandé (annonces Radar, tous types, relevé continu). */}
                            <RowT lbl="Prix demandé médian (annonces, Radar)" val={sous ? libSeuil : (ma!.prix_demande_median_eur_m2 != null ? `${fmt(ma!.prix_demande_median_eur_m2)} €/m²${ma!.prix_demande_n != null ? ` · n ${fmt(ma!.prix_demande_n)}` : ''}` : '—')} />
                            <RowT lbl="Écart demandé / acté (indicatif)" strong={!sous && ma!.ecart_demande_acte_pct != null}
                              val={sous ? libSeuil : (ma!.ecart_demande_acte_pct != null ? `${ma!.ecart_demande_acte_pct > 0 ? '+' : ''}${fmtDec(ma!.ecart_demande_acte_pct)} %` : '—')} />
                            {!sous && ma!.ecart_demande_acte_pct != null && (
                              <p className="text-[10px] leading-snug text-txt-dim">Deux populations non comparables (annonces tous types et statuts mêlés, relevé continu face aux ventes « ancien » DVF, fenêtre et composition différentes) : écart indicatif, pas une marge de négociation.</p>
                            )}
                            {sous && <p className="text-[10px] text-txt-dim">Prix demandé et écart servis à partir de {ma!.demande_seuil_n} biens relevés (robustesse Radar).</p>}
                          </div>
                        )
                      })()
                    )}
                    {/* RECETTE-PROD-1 (F) — date du dernier relevé Radar. */}
                    {ma?.derniere_collecte && <p data-radar-collecte className="mt-1.5 text-[10px] text-txt-dim">Radar — dernier relevé le {fmtDateNum(ma.derniere_collecte)}.</p>}
                  </div>
                  )
                })()}
                {/* COMMUNE-FIX-1 (D13) — acquéreurs récents (PM) : endpoint dédié, 5 premiers + Scan patrimoine. */}
                <AcquereursPmCommune commune={commune} />
                <Source nom={`DVF — médiane commune entière · terrain nu par zone PLU · mutations${d.loyer ? ` · ${d.loyer.source}` : ''}${d.marche_annonces ? ` · ${d.marche_annonces.source}` : ' · Radar LABUSE'}`} />
                {/* FICHES-V9 (Lot C) — ALLER PLUS LOIN → Outil Communes (planche C-Marché). */}
                <APL outils={[{ titre: 'Outil Communes', sous: 'Comparer prix, rythme et foncier des 24 communes', data: 'communes', onClick: () => ouvrirOutil(commune, insee, 'communes') }]} />
              </LigneCarte>

              {/* ── 4 · PERMIS DE CONSTRUIRE (planche C-Permis) — rythme d'autorisation.
                  OUTIL-PERMIS-FIX-5 (Point 2) — le délai médian d'instruction ne s'affiche pas (jamais
                  mesuré, dépôt connu à l'année → gonflé). ── */}
              <LigneCarte id="construire" chiffre="permis_12m_n" ic="▤" titre="Permis de construire"
                sous={`${fmt(d.permis_bloc.permis_12m)} permis / 12 mois${d.permis_bloc.logements_12m != null ? ` · ${fmt(d.permis_bloc.logements_12m)} logts` : ''}`}
                val={null}>
                <div className="flex flex-col gap-0.5 text-[12px]">
                  {/* OUTIL-PERMIS-FIX-1 (LOT 6) — l'événement compté est l'AUTORISATION (colonne `date`,
                      ancrée sur la fin des données), PAS le dépôt : « déposés » prêtait à confusion avec le
                      vrai bloc Dépôts (date_depot, section). Le total inclut les annulés, séparés ci-dessous. */}
                  <RowT lbl="Permis autorisés (12 mois, annulés compris)" val={`${fmt(d.permis_bloc.permis_12m)}${d.permis_bloc.permis_5a != null ? ` · ${fmt(d.permis_bloc.permis_5a)} sur 5 ans` : ''}`} strong />
                  {/* KELFONCIER-FIX-2 (Lot D) — ventilation PC / PA / DP (+ PD) sur 12 mois, à côté du chiffre
                      existant. Servie par le back (permis_type_12m, KELFONCIER-FIX-1 Lot C), même source SITADEL.
                      Ordre stable PC · PA · DP · PD ; seuls les types présents s'affichent. */}
                  {d.permis_bloc.permis_type_12m && Object.keys(d.permis_bloc.permis_type_12m).length > 0 && (
                    <RowT lbl="Dont, par type (12 mois)"
                      val={(['PC', 'PA', 'DP', 'PD'] as const)
                        .filter((t) => (d.permis_bloc.permis_type_12m?.[t] ?? 0) > 0)
                        .map((t) => `${t} ${fmt(d.permis_bloc.permis_type_12m![t])}`).join(' · ') || '—'} />
                  )}
                  {/* Annulés (ETAT_DAU=4) — séparés des autorisés, même fenêtre 12 mois. Silencieux si 0. */}
                  {(d.permis_bloc.permis_annules_12m ?? 0) > 0 && (
                    <RowT lbl="Annulés (12 mois)" val={fmt(d.permis_bloc.permis_annules_12m!)} />
                  )}
                  {d.permis_bloc.logements_12m != null && <RowT lbl="Offre engagée" val={`${fmt(d.permis_bloc.logements_12m)} logts / 12 mois`} />}
                  {/* FICHES-V9 (Lot C) — « Permis dormants » RETIRÉ : non servi à l'échelle commune
                      (permis_bloc.point_mort = « point mort », pas un décompte de dormants). On ne montre
                      pas un 0 trompeur ; le point mort reste dans l'outil Permis. */}
                </div>
                <Source nom={d.permis_bloc.source} />
                {/* FICHES-V9 (Lot C) — ALLER PLUS LOIN → Permis de la commune (planche C-Permis). */}
                <APL outils={[{ titre: 'Permis de la commune', sous: 'Lister et filtrer les autorisations d\'urbanisme', data: 'permis', onClick: () => ouvrirOutil(commune, insee, 'permis') }]} />
              </LigneCarte>

              {/* ── 5 · FONCIER ET RARETÉ (planche C-Foncier). ── */}
              <LigneCarte id="foncier" chiffre="n_parcelles_commune" ic="◫" titre="Foncier et rareté"
                // OUTILS-P1-1 (pt 6) — l'horizon ZAN n'est PLUS mis en avant dans le sous-titre (il se
                // lisait comme une échéance ferme « ZAN 1,1 an ») : le sous-titre dit le compte FACTUEL de
                // parcelles ; l'horizon devient un SCÉNARIO dans le détail (« Scénario au rythme observé »).
                sous={`${fmt(d.foncier?.n_parcelles)} parcelles`}
                val={d.foncier ? `${fmt(d.foncier.stock_opportunites.ha)} ha` : null} ton="orange">
                {d.foncier && (
                  <>
                    <div className="mb-3 flex gap-5">
                      <div><p className="font-mono text-lg font-bold text-txt-hi">{fmt(d.foncier.n_parcelles)}</p><p className="text-[11px] text-txt-dim">parcelles<i className="block not-italic text-[10px]">{fmt(d.foncier.surface_ha)} ha</i></p></div>
                      {/* RECETTE-2 (B5) — libellés explicites lus du registre (stock_opportunites =
                          « Stock d'opportunités (brûlantes + chaudes) ») : le 196 = nb de terrains classés
                          opportunité par LABUSE, les 50 ha = leur surface cumulée. */}
                      <div><p className="font-mono text-lg font-bold text-txt-hi">{fmt(d.foncier.stock_opportunites.n)}</p><p className="text-[11px] text-txt-dim">terrains classés opportunité<i className="block not-italic text-[10px]">{fmt(d.foncier.stock_opportunites.ha)} ha cumulés</i></p></div>
                    </div>
                    {d.densifiables?.parcelles != null && (
                      <div className="mb-2 flex gap-5">
                        <div><p className="font-mono text-lg font-bold text-txt-hi">{fmt(d.densifiables.parcelles)}</p><p className="text-[11px] text-txt-dim">densifiables<i className="block not-italic text-[10px]">capacité résiduelle</i></p></div>
                        {/* RECETTE-2 (B5) — « 7 M m² » → « 700 ha » (hectares, lisibles par un client). */}
                        {d.densifiables.sdp_residuelle_m2 != null && <div><p className="font-mono text-lg font-bold text-txt-hi">{fmt(Math.round(d.densifiables.sdp_residuelle_m2 / 1e4))} ha</p><p className="text-[11px] text-txt-dim">SDP restante théorique</p></div>}
                      </div>
                    )}
                  </>
                )}
                <div className="flex flex-col gap-0.5 border-t border-line pt-2 text-[12px]">
                  <RowT lbl="Consommation NAF (budget ZAN consommé)" val={r?.['pct_budget_consomme'] != null ? `${fmtDec(r['pct_budget_consomme'])} %${r?.['budget_zan_ha'] != null ? ` de ${fmtV(r['budget_zan_ha'], ' ha')}` : ''}` : '—'} />
                  <RowT lbl="Budget ZAN restant (estimé)" val={fmtV(r?.['reste_zan_ha'], ' ha')} />
                  <RowT lbl="Rythme de consommation" val={fmtV(r?.['rythme_conso_ha_an'], ' ha/an')} />
                  {/* OUTILS-P1-1 (pt 6) — l'horizon devient un SCÉNARIO « au rythme observé » (couleur
                      alignée sur le signal ZAN, seuil 5 ans), avec son HYPOTHÈSE (le rythme de consommation)
                      et ses ANNÉES dit juste dessous : une PROJECTION, pas une échéance réglementaire. */}
                  {/* OUTIL-COMMUNES-FIX-2 #5 — la CARTE DÉTAILLÉE porte la DATE DE DÉPART du scénario (terme
                      de la série Cerema 2021-2024, ≈ 1ᵉʳ janvier 2024) et l'épuisement en ANNÉE ABSOLUE :
                      plus de « 1,1 an avant épuisement » sans date, qui se lisait comme un futur en 2026.
                      OUTIL-COMMUNES-FIX-4 LOT 5 — UNE SEULE date de départ : le libellé disait « base fin
                      2024 » quand l'hypothèse et le calcul (2024 + ans) partent du 1ᵉʳ janvier 2024 (reste
                      ZAN mesuré au terme de la série 2021-2024). Sur ~1,1 an, un an d'écart changeait le
                      sens : on aligne le libellé sur le 1ᵉʳ janvier 2024 (sans toucher au chiffre servi). */}
                  <RowT lbl="Scénario au rythme observé (base 1ᵉʳ janvier 2024)" val={r?.['horizon_epuisement_ans'] != null
                      ? (Number(r['horizon_epuisement_ans']) <= 0 ? 'déjà dépassé' : `${fmtAns(r['horizon_epuisement_ans'])} → vers ${2024 + Math.round(Number(r['horizon_epuisement_ans']))}`)
                      : '—'}
                    ton={r?.['horizon_epuisement_ans'] != null ? (r['horizon_epuisement_ans'] <= 0 ? 'rouge' : r['horizon_epuisement_ans'] < 5 ? 'orange' : 'vert') : undefined} strong />
                  {r?.['horizon_epuisement_ans'] != null && (
                    <p data-zan-hypothese className="text-[10px] leading-snug text-txt-dim">Projection datée (à partir du terme de la série Cerema 2021-2024, ≈ 1ᵉʳ janvier 2024), pas une échéance réglementaire : au rythme observé{r?.['rythme_conso_ha_an'] != null ? ` de ${fmtV(r['rythme_conso_ha_an'], ' ha/an')}` : ''}, le budget ZAN restant serait consommé {Number(r['horizon_epuisement_ans']) <= 0 ? 'dès avant 2025' : `vers ${2024 + Math.round(Number(r['horizon_epuisement_ans']))}`}.</p>
                  )}
                </div>
                <Source nom={`Cadastre DGFiP · ${d.densifiables?.source ?? 'analyse LABUSE'} · Consommation ENAF Cerema (estimé)`} />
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
                <p className="text-[12px] leading-relaxed text-txt">
                  {d.plu_statut.statut === 'RNU' ? "Pas de PLU opposable : c'est le Règlement National d'Urbanisme qui s'applique."
                    : d.plu_statut.statut === 'à jour' ? `Le PLU est opposable${d.plu_statut.date_reglement ? ` (approuvé le ${fmtDateNum(d.plu_statut.date_reglement)})` : ''}.`
                      : _revision ? d.plu_statut.stade_texte ?? `Document local — ${d.plu_statut.statut}.`
                      : `Document local — ${d.plu_statut.statut}${d.plu_statut.date_reglement ? ` · ${fmtDateNum(d.plu_statut.date_reglement)}` : ''}.`}
                </p>
                {_revision && d.plu_statut.piece_objet && <p className="mt-1 text-[11px] text-txt-dim">{d.plu_statut.piece_objet}</p>}
                {/* OUTIL-COMMUNES-FIX-4/7 LOT 2 — l'état porte la date de sa pièce. Libellé « dernière pièce
                    connue de LABUSE », avec la date de notre dernière vérification (date_constat).
                    FIX-10 LOT 2 — « : » (pas « le ») car la date peut être au MOIS (« mai 2025 ») : « le mai » serait fautif. */}
                {d.plu_statut.etat_au && (
                  <p className="mt-1 text-[11px] text-txt-dim">{d.plu_statut.etat_label || 'Dernière pièce connue de LABUSE'} : {fmtDateNum(d.plu_statut.etat_au)}{d.plu_statut.date_constat ? ` — vérifié le ${fmtDateNum(d.plu_statut.date_constat)}` : ''}.</p>
                )}
                {/* OUTIL-COMMUNES-FIX-13 LOT 2 — la carte commune lit le MÊME champ `debat_padd_tenu` que la
                    fiche parcelle (radar) et l'outil Vérif procédure : « débat PADD tenu le … », sans armer
                    le sursis (décision discrétionnaire du maire, non constatée). */}
                {d.plu_statut.debat_padd_tenu && d.plu_statut.sursis_autorise ? (
                  /* OUTIL-COMMUNES-FIX-14 LOT 5 — débat tenu ET autorisation expresse de surseoir (conseil) :
                     les deux faits ensemble (Saint-Louis : délib. 29/10/2024, art. 2), sans conclure à un
                     sursis sur la parcelle. */
                  <p className="mt-1 text-[11px] text-txt-dim">Débat PADD tenu le {fmtDateNum(d.plu_statut.debat_padd_tenu)}. Le conseil a autorisé le maire à surseoir à statuer (délibération du {d.plu_statut.sursis_autorise.date_fr ?? fmtDateNum(d.plu_statut.sursis_autorise.date)}, {d.plu_statut.sursis_autorise.article ?? 'art. 2'}). Une décision individuelle se vérifie dans le dossier de la parcelle.</p>
                ) : d.plu_statut.debat_padd_tenu ? (
                  <p className="mt-1 text-[11px] text-txt-dim">Débat PADD tenu le {fmtDateNum(d.plu_statut.debat_padd_tenu)} — sursis à statuer non armé (décision discrétionnaire du maire, non constatée).</p>
                ) : d.plu_statut.debat_recherche_le ? (
                  /* OUTIL-COMMUNES-FIX-14 LOT 6 — recherche infructueuse DATÉE (Étang-Salé/Saint-Denis/Saint-Paul). */
                  <p className="mt-1 text-[11px] text-txt-dim">Pièce du débat PADD non retrouvée lors de la recherche du {fmtDateNum(d.plu_statut.debat_recherche_le)} — pas de sursis servi.</p>
                ) : null}
                {/* OUTIL-COMMUNES-FIX-10 LOT 3 — CHRONOLOGIE des pièces : chaque acte de procédure et chaque
                    mention d'avancement, avec sa date (précision honnête) et son lien ; les mentions sont
                    distinguées des actes (badge). Chaque lien a été ouvert avant d'être cité. */}
                {d.plu_statut.chronologie && d.plu_statut.chronologie.length > 0 && (
                  <div className="mt-1.5">
                    <p className="text-[11px] font-medium text-txt-mut">Chronologie de la procédure</p>
                    <ul className="mt-0.5 flex flex-col gap-0.5">
                      {d.plu_statut.chronologie.map((pc, i) => (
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
                {/* COMMUNE-FIX-1 (D12) — procédure PLU en cours au dernier relevé Sudocuh (révision, modification…). */}
                {d.plu_statut.procedure_sudocuh?.etat && (
                  <p className="mt-1 text-[11px] leading-relaxed text-txt-mut">
                    <b className="text-txt">Procédure (Sudocuh{d.plu_statut.procedure_sudocuh.millesime ? ` ${d.plu_statut.procedure_sudocuh.millesime}` : ''})</b> : {d.plu_statut.procedure_sudocuh.etat}{d.plu_statut.procedure_sudocuh.prescription ? ` · prescrite le ${d.plu_statut.procedure_sudocuh.prescription}` : ' · date de prescription non publiée'}.
                  </p>
                )}
                {/* GEOPF-3 — SCOT (planification supra-communale, GPU) : nom + vrai statut.
                    NU5-FIX-1 (E-1) — on ne dit « approuvé le {date} » QUE si le statut est approuvé :
                    un SCOT « en projet » ou « en révision » n'affiche jamais « approuvé » (il portait
                    une date de dossier qui le faisait afficher comme approuvé). */}
                {d.scot?.nom && (() => {
                  const approuve = !d.scot.statut || /approuv/i.test(d.scot.statut)
                  const suffix = approuve
                    ? (d.scot.date_approbation ? ` — approuvé le ${fmtDateNum(d.scot.date_approbation)}` : ' — approuvé')
                    : ` — ${d.scot.statut}${d.scot.date_approbation ? ` (dossier du ${fmtDateNum(d.scot.date_approbation)})` : ''}`
                  return (
                    <p data-scot className="mt-1 text-[11px] leading-relaxed text-txt-mut">
                      <b className="text-txt">SCOT</b> : {d.scot.nom}{suffix}.
                    </p>
                  )
                })()}
                {/* OUTIL-COMMUNES-FIX-2 #3 — sous RNU, PAS de rubrique « Zones du PLU » : la commune n'a pas
                    de PLU local (Saint-Philippe affichait à tort 621 ha en N). On masque le zonage. */}
                {d.foncier?.repartition_zonage && d.plu_statut.statut !== 'RNU' && (() => {
                  const f = d.foncier.repartition_zonage.familles
                  return (
                    <div className="mt-2 border-t border-line pt-2">
                      {/* RECETTE-PROD-1 (F) — « ha zonés » : emprise du ZONAGE PLU, nommée distinctement de la
                          surface CADASTRALE de l'en-tête (deux grandeurs légitimes, même unité → on les nomme). */}
                      <p className="mb-1 flex items-center gap-1.5 text-[11px] text-txt-dim">Zones du PLU <span className="text-txt-mut">(emprise du zonage)</span>
                        <span className="rounded bg-mint/10 px-1 text-[9px] text-mint">{d.foncier!.repartition_zonage!.total_ha.toLocaleString('fr-FR')} ha zonés</span></p>
                      <Bar parts={[
                        { label: 'U', pct: f.U.pct, color: TOKENS.mint },
                        { label: 'AU', pct: f.AU.pct, color: TOKENS.vizCyan },
                        { label: 'A', pct: f.A.pct, color: TOKENS.stCreuser },
                        { label: 'N', pct: f.N.pct, color: TOKENS.vizGreenDeep },
                      ]} />
                    </div>
                  )
                })()}
                <div className="mt-2 flex flex-col gap-0.5 border-t border-line pt-2 text-[12px]">
                  {d.plh ? (() => {
                    // OUTIL-COMMUNES-FIX-2 #6 — un PLH dont la période est passée est dit ÉCHU (avec ses
                    // années), jamais présenté au présent (Saint-Philippe : PLH 2018-2023 échu).
                    const finPlh = Number((/(\d{4})\s*$/.exec(d.plh.periode) ?? [])[1])
                    const echu = finPlh > 0 && finPlh < new Date().getFullYear()
                    const suffixe = d.plh.periode ? ` (${d.plh.periode}${echu ? ' — échu' : ''})` : ''
                    return (
                    <>
                      <RowT lbl={`PLH ${d.epci ?? ''} — objectif${suffixe}`} val={d.plh.obj_logements_an != null ? `${fmt(d.plh.obj_logements_an)} logts/an` : '—'} />
                      {d.plh.part_sociale_pct != null && <RowT lbl="Part sociale visée" val={`${Number(d.plh.part_sociale_pct).toLocaleString('fr-FR')} %`} />}
                    </>
                    )
                  })() : (
                    <p data-plh-sans-objet className="text-[12px] text-txt-mut">Aucun programme local de l'habitat recensé pour l'intercommunalité {d.epci ?? ''}.</p>
                  )}
                </div>
                {/* OUTIL-COMMUNES-FIX-6 LOT 4 — la ligne de source montre au promoteur la COLLECTIVITÉ, la
                    DATE de la pièce et le LIEN (source_citation + source_url servis), plus jamais la note
                    interne « OUTIL-COMMUNES-FIX-… » du registre. */}
                <Source nom={`${d.plu_statut.source_citation || 'GPU'} · Zonage PLU (GPU) · PLH (EPCI)`} url={d.plu_statut.source_url} />
                {/* FICHES-V9 (Lot C) — ALLER PLUS LOIN → Annuaire PLU (planche C-Urbanisme). */}
                <APL outils={[{ titre: 'Annuaire PLU', sous: 'Consulter le règlement et le zonage de la commune', data: 'plu', onClick: () => ouvrirOutil(commune, insee, 'plu') }]} />
              </LigneCarte>
                )
              })()}

              {/* ── 7 · FISCALITÉ ET DISPOSITIFS (planche C-Fiscalite) — taxes + zonages + QPV/ORT (creux dits). ── */}
              {(() => {
                const o = d.ort
                const horsOrt = !o || o.statut === 'hors'
                const aucunQpv = d.qpv.length === 0 && d.anru.length === 0
                return (
                <LigneCarte id="fiscalite" chiffre="tfpb_taux_pct" ic="₣" titre="Fiscalité et dispositifs"
                  sous={`${d.fiscalite?.tfpb_commune_pct != null ? `TFPB ${fmtDec(d.fiscalite.tfpb_commune_pct)} %` : 'taxes'}${d.zonage_abc ? ` · zone ${d.zonage_abc.zone}` : ''}`}
                  val={horsOrt ? null : (o!.statut === 'acv' ? 'ACV' : o!.statut === 'pvd' ? 'PVD' : 'ORT')}>
                  {d.fiscalite && (
                    <div className="flex flex-col gap-0.5 text-[12px]">
                      <RowT lbl="TFPB commune" val={d.fiscalite.tfpb_commune_pct != null ? `${fmtDec(d.fiscalite.tfpb_commune_pct)} %` : '—'} strong />
                      <RowT lbl="TFPB intercommunalité" val={d.fiscalite.tfpb_epci_pct != null ? `${fmtDec(d.fiscalite.tfpb_epci_pct)} %` : '—'} />
                      <RowT lbl="TFPNB commune (non bâti)" val={d.fiscalite.tfpnb_commune_pct != null ? `${fmtDec(d.fiscalite.tfpnb_commune_pct)} %` : '—'} />
                      <RowT lbl="TFPNB intercommunalité" val={d.fiscalite.tfpnb_epci_pct != null ? `${fmtDec(d.fiscalite.tfpnb_epci_pct)} %` : '—'} />
                      <RowT lbl="TEOM (taux plein)" val={d.fiscalite.teom_pct != null ? `${fmtDec(d.fiscalite.teom_pct)} %` : '—'} />
                    </div>
                  )}
                  {/* COMMUNE-FIX-1 (D10) — taux communal de la taxe d'aménagement (même source que l'outil Taxe). */}
                  <div className="flex flex-col gap-0.5 text-[12px]">
                    {/* OUTIL-COMMUNES-FIX-2 #6 — le MILLÉSIME de la taxe d'aménagement est affiché (son
                        maintien en vigueur n'est pas garanti au-delà). */}
                    <RowT lbl={`Taxe d'aménagement (part communale)${d.taxe_amenagement?.millesime ? ` — ${d.taxe_amenagement.millesime}` : ''}`} val={d.taxe_amenagement?.part_communale_pct != null ? `${fmtDec(d.taxe_amenagement.part_communale_pct)} %` : 'non déterminée'} />
                  </div>
                  {d.fiscalite?.perime && (
                    <p data-fiscalite-perime className="mt-1 text-[11px] text-st-creuser">Donnée ingérée il y a plus d'un an — à rafraîchir (fichier REI annuel).</p>
                  )}
                  <div className="mt-2 flex flex-col gap-0.5 border-t border-line pt-2 text-[12px]">
                    {/* RECETTE-PROD-1 (F) — « Classe ABC : A / B1 » (sans le mot « zone » qui prête à confusion
                        avec le zonage PLU A/U/AU/N de la même fiche) ; même valeur brute que la source DHUP. */}
                    <RowT lbl="Classe ABC (zonage A/B/C)" val={d.zonage_abc ? d.zonage_abc.zone : 'non déterminée'} />
                    {/* FICHES-V9 (Lot C, règle commune §6) — sigles écrits en entier suivis du sigle. */}
                    {d.zfang_frr && <RowT lbl="Zone franche d'activité (ZFANG)" val={d.zfang_frr.zfang.regime === 'renforce' ? 'Régime renforcé' : 'Régime standard'} />}
                    {d.zfang_frr && <RowT lbl="France Ruralités Revitalisation (FRR)" val={d.zfang_frr.frr.classement === 'totalite' ? 'Classée en totalité' : d.zfang_frr.frr.classement === 'partie' ? 'Classée en partie (les Hauts)' : 'Hors dispositif'} />}
                    {/* COMMUNE-FIX-1 (B8) — le libellé distingue les 3 états réels : la commune SIGNATAIRE
                        d'une ORT (ort_signee), une commune de l'EPCI où existe une ORT mais NON signataire,
                        ou aucune. Avant : « ORT (autre commune signataire) » — faux pour Saint-Paul, qui
                        signe l'ORT du TCO. */}
                    {/* RECETTE-2 (B3) — « Dispositif — Aucune ORT » → « ORT — aucune ». */}
                    <RowT lbl={horsOrt ? "Opération de revitalisation de territoire (ORT)" : 'Dispositif'} val={
                      horsOrt ? 'aucune'
                        : o!.statut === 'acv' ? 'Action Cœur de Ville (signataire)'
                          : o!.statut === 'pvd' ? 'Petites Villes de Demain (PVD, signataire)'
                            : o!.ort_signee ? 'ORT — commune signataire'
                              : "ORT dans l'EPCI — commune non signataire"} />
                    <RowT lbl="Quartier prioritaire de la ville (QPV)" val={aucunQpv ? 'aucun' : `${d.qpv.length} quartier(s)`} />
                    <RowT lbl="Rénovation urbaine (NPNRU)" val={d.anru.length > 0 ? `${d.anru.length} périmètre(s)` : 'aucun'} />
                  </div>
                  {/* RECETTE-2 (B3) — phrase interne « hors ORT — dit, jamais une carte absente. » retirée
                      (l'état ORT/QPV est déjà dit dans les lignes ci-dessus). */}
                  <Source nom="DGFiP REI · DHUP (zonage A/B/C) · territoire_fiscal (ZFANG/FRR) · DGALN (ORT) · ANCT (QPV/NPNRU)" />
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
                <div className="flex flex-col gap-0.5 text-[12px]">
                  {/* FIX-4 LOT 3 — l'EXPOSITION (PPR/mvt) vient de scans spatiaux qui peuvent être
                      indisponibles (statement_timeout sur les grosses communes) : on affiche alors
                      « indisponible », jamais « — » qui se lit comme 0 %. */}
                  <RowT lbl="PPR (risque naturel)" val={d.risques.ppr_pct != null ? `${fmtDec(d.risques.ppr_pct)} % des parcelles` : 'indisponible'} />
                  {/* RECETTE-PROD-1 (F) — dire DE QUOI : part des parcelles exposées à l'aléa. */}
                  <RowT lbl="Mouvement de terrain" val={d.risques.mouvement_terrain_pct != null ? `${fmtDec(d.risques.mouvement_terrain_pct)} % des parcelles` : 'indisponible'} />
                  {/* OUTIL-COMMUNES-FIX-2 #3 — on DISTINGUE les arrêtés (par date d'arrêté) des entrées par
                      péril (un arrêté couvre plusieurs périls) : Saint-Denis 14 arrêtés / 21 périls.
                      FIX-4 LOT 3 — catnat_arretes null = INDISPONIBLE (bloc en échec), jamais « 0 »
                      (qui se confondrait avec une commune réellement sans arrêté). */}
                  <RowT lbl="Arrêtés CatNat (distincts)" val={d.risques.catnat_arretes == null ? 'indisponible' : `${fmt(d.risques.catnat_arretes)}${d.risques.catnat_perils != null && d.risques.catnat_perils !== d.risques.catnat_arretes ? ` · ${fmt(d.risques.catnat_perils)} entrées par péril` : ''}`} />
                  {d.risques.catnat_detail?.length ? (
                    /* RECETTE-2 (B2) — chaque arrêté sur DEUX lignes : libellé pleine largeur, puis
                       « JJ/MM/AAAA → JJ/MM/AAAA · code » (plus de libellé coupé mot par mot, plus de
                       dates qui chevauchent la colonne de droite). */
                    <div className="ml-2 flex flex-col gap-1.5 border-l border-line pl-2">
                      {/* A-03-1 — clé unique : le code national d'un arrêté CatNat peut être dupliqué
                          (GASPAR renvoie parfois deux fois le même code) ; on combine code + index pour
                          que React ne voie plus deux enfants à la même clé (même rendu). */}
                      {d.risques.catnat_detail.slice(0, 6).map((a, i) => (
                        <div key={`${a.code_national ?? 'catnat'}-${i}`}>
                          <div className="text-[12px] text-txt">{sentenceCase(a.type_peril)}</div>
                          <div className="text-[11px] text-txt-dim">{[a.date_debut && a.date_fin ? `${fmtDateNum(a.date_debut)} → ${fmtDateNum(a.date_fin)}` : (a.date_arrete ? fmtDateNum(a.date_arrete) : ''),
                                a.code_national].filter(Boolean).join(' · ')}</div>
                        </div>
                      ))}
                      {/* OUTIL-COMMUNES-FIX-6 LOT 3 — le « et N autres » se calcule sur le TOTAL de la
                          source (catnat_perils), pas sur la liste tronquée à 12 (sinon « et 6 autres »
                          alors qu'il en reste 18). Helper pur `catnatReste`. */}
                      {(() => {
                        const reste = catnatReste(d.risques.catnat_perils, d.risques.catnat_detail.length, 6)
                        return reste > 0 ? (
                          <div className="text-[11px] text-txt-dim">et {reste} autre{reste > 1 ? 's' : ''}…</div>
                        ) : null
                      })()}
                    </div>
                  ) : null}
                  {d.risques.azi_tri && (d.risques.azi_tri.azi?.length || d.risques.azi_tri.tri?.length) ? (
                    /* RECETTE-2 (B2) — même traitement : libellé pleine largeur, détail dessous. */
                    <div>
                      <div className="text-[12px] text-txt">Inondation (AZI / TRI)</div>
                      <div className="text-[11px] text-txt-dim">{[...(d.risques.azi_tri.azi ?? []).map((x: { libelle?: string }) => `AZI ${x.libelle ?? ''}`),
                            ...(d.risques.azi_tri.tri ?? []).map((x: { libelle?: string }) => `TRI ${x.libelle ?? ''}`)].join(' · ')}</div>
                    </div>
                  ) : d.risques.azi_tri ? (
                    <RowT lbl="Inondation (AZI / TRI)" val="aucun document recensé (GASPAR)" />
                  ) : null}
                  <RowT lbl="Aire d'adhésion Parc National" val={d.risques.parc_national == null ? 'indisponible' : (d.risques.parc_national ? 'oui' : 'non')} />
                </div>
                <Source nom={d.risques.source} />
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
