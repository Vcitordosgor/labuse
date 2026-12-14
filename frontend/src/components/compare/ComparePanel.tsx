// M54-EXPO-3 A8 / COMPARAISON (refonte 13 outils) — comparateur 2 à 3 parcelles côte à côte.
// L'outil est ANCRÉ dans Outils : `CompareModule` = le panneau gauche (stepper ① clic-carte ②
// tableau ③ retour, chips de sélection, note SOCLE) ; `ComparePanel` = le TABLEAU en surimpression
// (contenu/colonnes INCHANGÉS, mandat point 4). La carte reste active à droite pendant le picking.
import { Fragment, useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getCompare, type CompareRow } from '../../lib/api'
import { fmtInt, fmtTauxEmprise, iduCourt } from '../../lib/format'
import { useApp } from '../../store/useApp'
import { refusParcelle } from '../../lib/parcelleIntrouvable'
import { EntreeParcelle } from '../outils/EntreeParcelle'   // RECETTE-OUTILS-1 (point 17) — bloc de saisie unique
import { useOuvrirDocument } from '../../lib/ouvrirDocument'   // RECETTE-OUTILS-1 (point 21) — export PDF = Docs
import { docComparatifUrl } from '../../lib/api'
import { Squelette } from '../Loading'
import { EmptyState, ErrorState } from '../States'
import { Bouton } from '../ui/Bouton'
import { Tip } from '../Tip'   // RETOURS-29 — détail d'une contrainte au clic
import { InfoI } from '../fiche/formes'

// OUTILS-FIX-3 C1 — le verdict de scoring (verdictMeta) n'est plus affiché dans Comparer (badge « Faible »
// retiré : on n'impose pas l'Analyse LABUSE sur cet écran). Import + helper `verdict` supprimés.

// lignes du tableau (libellé, valeur) — resserrées : les doublons fiche (Capacité, CA estimé) retirés ;
// ajoutés : prix terrain nu/zone (M79) + contrainte majeure explicite.
// O9(d) — `num` + `best` permettent de surligner en vert la Valeur la plus favorable sur ce seul critère (front-side,
// comme la table Communes) : `best:'hi'` = la plus grande gagne (surface, capacité), `best:'lo'` = la
// plus basse gagne (charge foncière = moins cher). Les lignes booléennes/texte n'ont pas de gagnant.
// `title` (O9-c) = infobulle définissant la ligne au survol du libellé.
type Row = {
  label: string
  val: (r: CompareRow) => string
  num?: (r: CompareRow) => number | null
  best?: 'hi' | 'lo'
  title?: string
  // provenance : « source » = donnée publique observée · « estime » = calcul de LABUSE.
  prov: 'source' | 'estime'
  // COCORICO-2 (lot E) — le badge de provenance ne s'affiche que si la valeur est renseignée.
  // Par défaut (absent) le badge est toujours montré ; les lignes « règle non renseignée »
  // (emprise, hauteur) le masquent quand aucune parcelle n'a de valeur.
  aValeur?: (r: CompareRow) => boolean
  // RETOURS-29 — barre proportionnelle sous la valeur (lignes chiffrées).
  bar?: boolean
  // rendu personnalisé (puces de contraintes).
  render?: (r: CompareRow) => JSX.Element
}
// RECETTE-PROD-1 (12) — tag COURT de la cause (le code servi par /compare) pour la cellule SDP
// résiduelle. La phrase longue (engine.cause_libelle) vit dans l'infobulle de la ligne.
const CAUSE_COURT: Record<string, string> = {
  terrain_exigu: 'terrain exigu',
  hors_plu: 'hors PLU',
  redhibitoire: 'rédhibitoire',
  capacite_nulle: 'capacité nulle',
  bati_non_ingere: 'bâti non estimé',
  habitat_interdit: 'habitat interdit',
}
const causeCourt = (c?: string | null): string | null => {
  if (!c) return null
  if (c.startsWith('zone_non_resolue')) return 'zonage à vérifier'
  if (c.startsWith('zone_non_constructible')) return 'zone non constructible'
  // CHIRURGICAL-FIX-1 (E112a) — une cause « code:ZONE » (ex. « habitat_interdit:UE ») était rendue
  // brute « habitat interdit:UE » (deux-points + code). On écrit la cause EN CLAIR, zone entre parenthèses.
  if (c.startsWith('hors_classement:')) return c.slice('hors_classement:'.length)
  const [head, zone] = c.split(':')
  const libelle = CAUSE_COURT[head] ?? head.replace(/_/g, ' ')
  return zone ? `${libelle} (zone ${zone})` : libelle
}

// RETOURS-29 (Comparatif v2, maquette 15-comparatif-v2) — SEULES les lignes que l'API sert, dans l'ordre
// de la maquette. AUCUN classement LABUSE, AUCUNE puce de vente, AUCUN prix de marché (hors maquette).
// CHIRURGICAL-FIX-1 (LOT H pt4) — « non déterminé » quand LABUSE n'a pas identifié le propriétaire
// (ni personne morale) : même libellé que le Dossier et la fiche. Plus de « particulier » affirmé à tort.
const PROPRIO: Record<string, string> = { morale: 'personne morale', public: 'public', particulier: 'particulier', succession: 'succession', indivision: 'indivision', non_determine: 'non déterminé' }
const ROWS: Row[] = [
  // TERRAIN
  { label: 'Surface', prov: 'source', bar: true, best: 'hi', num: (r) => r.surface_m2 ?? null,
    val: (r) => r.surface_m2 != null ? `${fmtInt(r.surface_m2)} m²` : '—' },
  { label: 'Bâti existant', prov: 'source', best: 'lo', num: (r) => r.bati_etat === 'non_mesure' ? null : r.bati_existant_pct ?? null,
    val: (r) => r.bati_etat === 'non_mesure' ? 'Bâti détecté, à vérifier' : r.bati_etat === 'nu' ? 'aucun' : r.bati_existant_pct == null ? '—' : r.bati_existant_pct <= 0 ? 'aucun' : `${fmtInt(r.bati_existant_pct)} % du terrain`,
    title: 'Part du terrain déjà couverte par le bâti (emprise au sol / surface) — plus bas = plus de place à bâtir.' },
  // EXPORTS-FIX-4 (F10) — la société est nommée, comme au Dossier et au PDF Comparatif.
  { label: 'Propriétaire', prov: 'source', val: (r) => (r.proprietaire_nom && r.proprietaire === 'morale') ? `Personne morale — ${r.proprietaire_nom}`
      : (r.proprietaire_nom && r.proprietaire === 'public') ? `Propriétaire public — ${r.proprietaire_nom}` : PROPRIO[r.proprietaire as string] ?? '—',
    title: 'Public / personne morale / succession / indivision / particulier — issu du fichier DGFiP.' },
  // URBANISME
  { label: 'Hauteur autorisée', prov: 'source', aValeur: (r) => !!r.hauteur_reglement, val: (r) => r.hauteur_reglement || 'Règle à vérifier' },
  // OUTILS-P1-1 (pt 3) — « PLU sans plafond d'emprise » SEULEMENT si une règle est identifiée (silence
  // prouvé du règlement) ; sinon « Règle non renseignée » (on ne sait pas). Plus de « non réglementée »
  // qui confondait les deux.
  { label: 'Emprise au sol maximale', prov: 'source', best: 'hi',
    // COCORICO-2 (lot E) — « Règle non renseignée » = `emprise_ces_etat === 'non_renseigne'` (le backend
    // place alors la phrase dans `emprise_ces_detail`, non nul) → aucun badge. « PLU sans plafond » et une
    // valeur chiffrée restent sourcées (badge affiché).
    aValeur: (r) => r.emprise_ces_etat !== 'non_renseigne',
    num: (r) => r.emprise_ces_pct ?? null,
    val: (r) => r.emprise_ces_detail ?? (r.emprise_ces_pct != null ? `${fmtInt(r.emprise_ces_pct)} %`
      : r.emprise_ces_etat === 'sans_plafond' ? 'PLU sans plafond d\'emprise'
      : 'Règle non renseignée'),
    title: 'Emprise au sol maximale fixée par le règlement de la zone (CES). « PLU sans plafond d\'emprise » = le règlement ne fixe pas de plafond (silence prouvé) ; « Règle non renseignée » = aucune règle d\'emprise identifiée pour la zone.' },
  // POTENTIEL CONSTRUCTIBLE
  { label: 'Capacité du projet', prov: 'estime', val: (r) => r.lecture_capacite || 'Capacité non calculée' },
  { label: 'Plancher possible · bâti conservé', prov: 'estime', bar: true, best: 'hi', num: (r) => r.sdp_residuelle_m2 ?? null,
    val: (r) => {
      if (r.bati_etat === 'nu') return 'sans objet (terrain nu)'   // EXPORTS-FIX-4 (F4/E9) — comme le PDF
      if (r.sdp_residuelle_m2 != null && r.sdp_residuelle_m2 > 0) return `${fmtInt(r.sdp_residuelle_m2)} m²`
      const base = r.sdp_residuelle_m2 === 0 ? '0 m²' : '—'
      const sc = causeCourt(r.cause)
      return sc ? `${base} · ${sc}` : base
    },
    title: 'Surface de plancher qui reste à bâtir en gardant le bâti existant.' },
  { label: 'Plancher possible · reconstruction', prov: 'estime', bar: true, best: 'hi', num: (r) => r.sdp_max_m2 ?? null,
    val: (r) => r.bati_etat === 'nu' ? 'sans objet (terrain nu)' : r.sdp_max_m2 != null ? `${fmtInt(r.sdp_max_m2)} m²` : '—',
    title: 'Surface de plancher estimée, terrain libéré (après démolition du bâti existant) — estimation : emprise × occupation (hypothèse) × niveaux, pas un maximum réglementaire.' },
  { label: 'Surface à retenir', prov: 'estime', val: (r) => r.surface_a_retenir?.phrase || '—' },
  { label: 'Part de l’emprise au sol déjà occupée', prov: 'estime', best: 'lo', num: (r) => r.taux_emprise_pct ?? null,
    val: (r) => r.bati_etat === 'nu' ? 'sans objet (terrain nu)' : fmtTauxEmprise(r.taux_emprise_pct),
    title: 'Bâti existant ÷ emprise constructible (plus bas = plus de marge à bâtir). Au-delà de 100 % : « Saturé ».' },
  { label: 'Charge foncière', prov: 'estime', bar: true, best: 'hi', num: (r) => r.charge_fonciere_m2 ?? null,
    val: (r) => r.charge_fonciere_m2 != null ? `${fmtInt(r.charge_fonciere_m2)} €/m² de terrain${r.capacite_a_verifier ? " · capacité à vérifier" : ""}` : '—',
    title: 'Charge foncière supportable ramenée au m² de terrain — plus haut = plus intéressant (négatif = l\'opération ne dégage rien pour le foncier).' },
  // RISQUES ET CONTRAINTES
  // OUTILS-P1-1 (pt 3) — statistique de SECTEUR (zonage d'assainissement par secteur, pas un
  // raccordement vérifié à la parcelle) : préfixée « Secteur : » pour le dire sans ambiguïté.
  { label: 'Assainissement', prov: 'source', val: (r) => r.assainissement ? `Secteur : ${r.assainissement}` : '—',
    title: 'Desserte d\'assainissement — constat de SECTEUR (statistique du zonage d\'assainissement), pas un raccordement vérifié à la parcelle. D\'où le préfixe « Secteur : ».' },
  { label: 'Contraintes relevées', prov: 'source',
    // EXPORTS-FIX-4 (F3) — même compte que la pastille de la fiche (catégories de Pièges et risques).
    val: (r) => { const n = r.n_categories_contraintes ?? dedupContraintes(r.contraintes ?? []).length; return n ? `${n} contrainte${n > 1 ? 's' : ''} relevée${n > 1 ? 's' : ''}` : 'aucune relevée' },
    render: (r) => {
      const cs = dedupContraintes(r.contraintes ?? [])
      if (!cs.length) return <span className="text-txt-dim">aucune relevée</span>
      return (
        <div className="flex flex-wrap gap-1">
          {cs.map((c, i) => (
            <Tip key={i} garder side="top" tip={c}>
              <span data-compare-contrainte role="button" tabIndex={0}
                className="cursor-help rounded-full border border-line-2 px-2 py-0.5 text-[10px] text-txt-mut hover:border-mint hover:text-txt">{contrainteCourt(c)}</span>
            </Tip>
          ))}
        </div>
      )
    } },
]

const SECTIONS = ['Terrain', 'Urbanisme', 'Potentiel constructible', 'Risques et contraintes'] as const
type Section = typeof SECTIONS[number]
const SECTION_OF: Record<string, Section> = {
  'Surface': 'Terrain', 'Bâti existant': 'Terrain', 'Propriétaire': 'Terrain',
  'Hauteur autorisée': 'Urbanisme', 'Emprise au sol maximale': 'Urbanisme',
  'Capacité du projet': 'Potentiel constructible',
  'Plancher possible · bâti conservé': 'Potentiel constructible', 'Plancher possible · reconstruction': 'Potentiel constructible',
  'Surface à retenir': 'Potentiel constructible', 'Part de l’emprise au sol déjà occupée': 'Potentiel constructible', 'Charge foncière': 'Potentiel constructible',
  'Assainissement': 'Risques et contraintes', 'Contraintes relevées': 'Risques et contraintes',
}

// RETOURS-29 — puce COURTE d'une contrainte ; son détail complet s'ouvre au clic (Tip).
function contrainteCourt(c: string): string {
  const court = c.split(/\s[—·:(]/)[0].trim()
  return court.length > 34 ? `${court.slice(0, 32)}…` : court
}

// CHIRURGICAL-FIX-1 (E112b) — une même contrainte (même libellé COURT) pouvait apparaître plusieurs
// fois (un aléa par niveau : « Aléa mouvement de terrain » ×3, « Aléa inondation » ×2…). On
// Chaque détail distinct reste accessible, même quand deux aléas ont le même intitulé court.
function dedupContraintes(cs: string[]): string[] {
  const vus = new Set<string>()
  const out: string[] = []
  for (const c of cs) {
    const k = c.trim()
    if (!vus.has(k)) { vus.add(k); out.push(c) }
  }
  return out
}

// RETOURS-29 (maquette 15) — badge de provenance en OUTLINE : « sourcé » (vert) / « estimé » (ambre).
// RETOUCHES-1129 (F, n° 46) — la provenance (donnée publique / calcul de LABUSE) est portée par le BADGE
// lui-même (survol, clic ou clavier), plus par une légende en pied de tableau.
function ProvBadge({ prov }: { prov: 'source' | 'estime' }) {
  return prov === 'source'
    ? <Tip garder side="top" tip="Sourcé : donnée publique (cadastre, PLU, DVF…)."><span role="button" tabIndex={0} data-prov="source" className="cursor-help rounded-full border border-mint/50 px-1.5 py-0.5 text-[9px] font-medium text-mint">sourcé</span></Tip>
    : <Tip garder side="top" tip="Estimé : calcul de LABUSE à partir de données publiques."><span role="button" tabIndex={0} data-prov="estime" className="cursor-help rounded-full border border-amber/50 px-1.5 py-0.5 text-[9px] font-medium text-amber">estimé</span></Tip>
}

// indice de la cellule gagnante. RETOURS-28/29 : AUCUN vert en cas d'égalité (gagnant UNIQUE) ni sur une
// valeur ABSENTE (null) ou NÉGATIVE. Un 0 RÉEL reste un gagnant valable pour une ligne « lo » (ex. « aucun »
// bâti, « 0 % » de gabarit occupé — cf. maquette).
function bestIdx(row: Row, parcels: CompareRow[]): Set<number> {
  const out = new Set<number>()
  if (!row.num || !row.best) return out
  const nums = parcels.map((p) => row.num!(p))
  const present = nums.filter((v): v is number => v != null)
  if (present.length < 2) return out
  const target = row.best === 'hi' ? Math.max(...present) : Math.min(...present)
  if (target < 0) return out                                    // pas de vert sur une valeur négative
  if (present.filter((v) => v === target).length !== 1) return out   // pas d'égalité
  nums.forEach((v, i) => { if (v != null && v === target) out.add(i) })
  return out
}

// RETOURS-29 — valeur MAX (> 0) d'une ligne à barre, pour la largeur proportionnelle des barres.
function barMax(row: Row, parcels: CompareRow[]): number {
  if (!row.num || !row.bar) return 0
  const pos = parcels.map((p) => row.num!(p)).filter((v): v is number => v != null && v > 0)
  return pos.length ? Math.max(...pos) : 0
}

// ── LE PANNEAU GAUCHE (outil « comparer », hôte ModulePanel) — ancré dans Outils, carte active à droite.
export function CompareModule() {
  const compareIdus = useApp((s) => s.compareIdus)
  const selectedIdu = useApp((s) => s.selectedIdu)   // O9(e) — parcelle courante (fiche ouverte)
  const addToCompare = useApp((s) => s.addToCompare)
  const [refus, setRefus] = useState<{ idu: string; message: string } | null>(null)
  const removeFromCompare = useApp((s) => s.removeFromCompare)
  const clearCompare = useApp((s) => s.clearCompare)
  const setCompareOpen = useApp((s) => s.setCompareOpen)
  const setComparePicking = useApp((s) => s.setComparePicking)
  const setModuleMap = useApp((s) => s.setModuleMap)
  const n = compareIdus.length
  // panneau monté = picking ON (le clic-carte AJOUTE) + surlignage de la sélection ; nettoyage au démontage.
  useEffect(() => {
    setComparePicking(true)
    return () => { setComparePicking(false); setModuleMap({ idus: [], extra: null }) }
  }, [setComparePicking, setModuleMap])
  useEffect(() => { setModuleMap({ idus: compareIdus, extra: null }) }, [compareIdus, setModuleMap])
  // RECETTE-OUTILS-1 (point 23 / T1) — quitter l'outil VIDE la sélection (plus de persistance 15 min).
  useEffect(() => () => { clearCompare() }, [])   // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      {/* RECETTE-OUTILS-1 (point 17 / T5) — bloc de saisie UNIQUE, comme les autres outils (barre
          « Adresse, IDU ou référence » + « — ou — cliquez une parcelle sur la carte »). Jusqu'à 3
          parcelles en puces retirables. Plus de « + 1 libre », plus d'étape numérotée, plus de
          « Réinitialiser » en tête. */}
      {/* MINI-CORRECTIONS-2 (pt 25) — suffixe « — barre ou clic carte » retiré (le bloc de saisie le dit déjà). */}
      <p className="text-[11px] font-medium text-txt">Jusqu'à 3 parcelles.</p>
      {n < 3 && (<>
        <EntreeParcelle source={null} viderApresPick
          onPick={async (idu) => {
            if (compareIdus.includes(idu)) return
            // CORRECTION-4 — référence absente du cadastre : refusée à la saisie, en rouge (comme le Courrier).
            const r = await refusParcelle(idu)
            if (r) { setRefus({ idu, message: r }); return }
            setRefus(null); addToCompare(idu)
          }} />
        {refus && <p data-compare-refus className="text-[10.5px] text-st-ecartee">{refus.idu} — {refus.message}</p>}
      </>)}
      {n > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {compareIdus.map((i, k) => (
            <span key={i} data-compare-chip className="flex items-center gap-1.5 rounded-lg border border-mint/50 bg-surface-2 px-2 py-1 font-mono text-[11px] text-txt">
              <b className="text-mint">{k + 1}</b>{iduCourt(i)}
              <button onClick={() => removeFromCompare(i)} className="text-txt-dim hover:text-st-ecartee" aria-label="Retirer">✕</button>
            </span>
          ))}
        </div>
      )}
      {/* ajouter la parcelle courante (fiche ouverte) sans la re-cliquer sur la carte */}
      {selectedIdu && !compareIdus.includes(selectedIdu) && n < 3 && (
        <Bouton niveau="secondaire" ton="vert" data-compare-ajouter-courante onClick={() => addToCompare(selectedIdu)} className="w-full">
          + Ajouter la parcelle courante ({iduCourt(selectedIdu)})
        </Bouton>
      )}
      <Bouton niveau="primaire" ton="vert" data-compare-ouvrir onClick={() => setCompareOpen(true)} disabled={n < 1} className="w-full">
        Comparer ({n}/3)
      </Bouton>
    </div>
  )
}

// ── LE TABLEAU (surimpression plein écran) — contenu/colonnes INCHANGÉS (mandat point 4).
export function ComparePanel() {
  const { compareIdus, removeFromCompare, select, setCompareOpen } = useApp()
  const { ouvrir, enCours, erreur } = useOuvrirDocument()   // RECETTE-OUTILS-1 (point 21) — export = doc Comparatif
  const q = useQuery({ queryKey: ['compare', compareIdus.join(',')], queryFn: () => getCompare(compareIdus), enabled: compareIdus.length > 0 })
  const parcels = q.data?.parcels ?? []
  const count = parcels.length

  // OUTILS-FIX-3 Lot E — l'export CSV du tableau (bouton + générateur client `exporterCsv`) est RETIRÉ
  // (décision Vic 06/09 : aucun export CSV dans l'app pour l'instant). Aucune capacité back touchée —
  // le tableau reste consultable à l'écran.

  // Échap ferme LE TABLEAU (retour carte + panneau) — capture, pour passer AVANT le handler « Échap =
  // fermer le module » de ModulePanel (qui, lui, ignore Échap tant que le tableau est ouvert).
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopImmediatePropagation(); setCompareOpen(false) } }
    window.addEventListener('keydown', h, true)
    return () => window.removeEventListener('keydown', h, true)
  }, [setCompareOpen])

  return (
    // RETOURS-28 (Comparatif) — un clic HORS du tableau (sur le fond) ferme l'overlay (Échap aussi).
    <div data-compare-panel onClick={(e) => { if (e.target === e.currentTarget) setCompareOpen(false) }}
      className="absolute inset-0 z-40 flex items-center justify-center bg-black/50 p-6">
      {/* RETOURS-15 B7 (P13) — le tableau s'élargit à la largeur disponible (880 → 1240 px) pour que
          chaque libellé et chaque valeur tiennent sur UNE ligne à 1440 px (whitespace-nowrap plus bas). */}
      <div className="floating flex max-h-full w-full max-w-[1240px] flex-col overflow-hidden">
        <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
          {/* RETOURS-29 (maquette 15) — titre + sous-titre « ● Valeur la plus favorable sur ce seul critère ». */}
          <div className="min-w-0">
            <p className="text-sm font-medium text-txt-hi">{q.isSuccess ? `${count} parcelle${count > 1 ? 's comparées' : ' comparée'}` : 'Comparaison de parcelles'}</p>
            <p className="flex items-center gap-1.5 text-[10.5px] text-txt-dim"><span aria-hidden className="inline-block h-2.5 w-3.5 rounded-sm bg-mint/[0.18] shadow-[inset_0_0_0_1px_rgba(74,222,128,0.45)]" /> Case verte : valeur la plus favorable sur ce seul critère</p>
          </div>
          <div className="flex items-center gap-3 text-[11px]">
            {/* RECETTE-OUTILS-1 (point 21 / T6) — « Exporter en PDF » = le document « Comparatif » de Docs
                (même générateur back `/comparatif.pdf`). Requiert ≥ 2 parcelles. */}
            <Bouton niveau="secondaire" ton="vert" data-compare-export
              disabled={!q.isSuccess || count < 2} loading={enCours != null} loadingLabel="Génération du PDF…"
              onClick={() => enCours == null && ouvrir(docComparatifUrl(parcels.map((r) => r.idu)), 'comparatif', undefined,
                `Comparatif - ${parcels.map((r) => r.idu).join(' - ')}.pdf`)}>
              Exporter en PDF
            </Bouton>
            {/* RECETTE-OUTILS-1 (point 19) — « Retour à la carte » et « Tout vider » retirés : seule la
                croix ferme le tableau (et ramène à la carte). */}
            <button onClick={() => setCompareOpen(false)} className="text-txt-mut hover:text-txt" aria-label="Fermer">✕</button>
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-auto p-3">
          {erreur && <p role="alert" className="mb-2 text-amber">{erreur}</p>}
          {compareIdus.length === 0 && (
            <div data-compare-vide>
              <EmptyState title="Aucune parcelle à comparer."
                hint={<>Cliquez-en sur la carte ou ouvrez une fiche → Comparer.</>}
                action={<Bouton niveau="lien" onClick={() => setCompareOpen(false)}>Cliquez-en sur la carte</Bouton>} />
            </div>
          )}
          {compareIdus.length > 0 && q.isPending && <div className="p-4"><Squelette lignes={4} /></div>}
          {/* MINI-CORRECTIONS-2 (pt 24) — CAUSE du « seulement la barre de titre, sans tableau » : le
              rendu ne traitait QUE trois cas (0 parcelle · en cours · parcels>0). Si la requête ÉCHOUE
              ou RÉPOND SANS parcelle exploitable (parcelles ignorées / hors périmètre), plus rien ne
              s'affichait sous le titre. On ajoute les deux états manquants : erreur (avec réessai) et
              « aucune donnée » — l'utilisateur a TOUJOURS un retour. */}
          {compareIdus.length > 0 && q.isError && (
            <div data-compare-erreur className="p-4">
              <ErrorState message="Comparaison indisponible — réessayez." retry={() => q.refetch()} />
            </div>
          )}
          {compareIdus.length > 0 && !q.isPending && !q.isError && parcels.length === 0 && !Object.keys(q.data?.capacites_sans_fiche ?? {}).length && (
            <div data-compare-aucune className="p-4">
              <EmptyState title="Aucune donnée à comparer pour ces parcelles."
                hint={<>Les parcelles demandées n'ont pas de fiche comparable (hors périmètre ou introuvables). Retirez-en une (✕) ou choisissez-en d'autres.</>} />
            </div>
          )}
          {/* OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 7) — identifiants DEMANDÉS mais non rendus, nommés par
              cause : échec de calcul (trouvée, fiche non calculable — ex. DH0098), introuvable, au-delà
              de 3, doublon. Plus jamais une colonne manquante en silence. */}
          {(() => {
            const ec = (q.data?.echecs ?? []), ig = (q.data?.ignores ?? []), tr = (q.data?.tronques ?? []), db = (q.data?.doublons ?? [])
            if (ec.length + ig.length + tr.length + db.length === 0) return null
            const chip = (i: string) => <span key={i} className="rounded-full border border-amber/50 px-2 py-0.5 font-mono text-[11px] text-amber">{i}</span>
            return (
              <div data-compare-ecartees className="mb-2 flex flex-col gap-1.5 rounded-lg border border-amber/40 bg-amber/[0.07] px-3 py-2 text-[11px] leading-snug text-amber">
                {ec.length > 0 && <div className="flex flex-wrap items-center gap-1"><b>Non comparée(s) — fiche non calculable :</b> {ec.map(chip)}</div>}
                {Object.entries(q.data?.capacites_sans_fiche ?? {}).map(([idu, lecture]) => (
                  <p key={idu}><b>{idu}</b> · {lecture}</p>
                ))}
                {ig.length > 0 && <div className="flex flex-wrap items-center gap-1"><b>Introuvable(s) :</b> {ig.map(chip)}</div>}
                {tr.length > 0 && <div className="flex flex-wrap items-center gap-1"><b>Au-delà de 3 (non affichée) :</b> {tr.map(chip)}</div>}
                {db.length > 0 && <div className="flex flex-wrap items-center gap-1"><b>Doublon(s) retiré(s) :</b> {db.map(chip)}</div>}
              </div>
            )
          })()}
          {/* RECETTE-2 (D6) — table-fixed : les 3 colonnes de données se partagent la largeur à ÉGALITÉ et
              tiennent dans l'overlay (jamais de défilement horizontal) ; le texte long passe à la ligne
              dans sa cellule (whitespace-nowrap retiré plus bas). */}
          {parcels.length > 0 && (
            <table className="w-full table-fixed border-collapse text-[12px]">
              <thead>
                <tr>
                  {/* RETOURS-29 — en-tête de la colonne libellé : « N parcelles · commune ». */}
                  <th scope="col" className="w-[190px] p-2 align-bottom text-left text-[10px] font-normal text-txt-dim">
                    Critère
                  </th>
                  {/* colonne dédiée aux badges « sourcé »/« estimé », entre le libellé et les valeurs. */}
                  <th scope="col" className="w-[58px] p-2" />
                  {parcels.map((r) => (
                    // RETOURS-29 (maquette 15) — en-tête colonne : IDU · adresse (aperçu) · zone · surface ·
                    // « Ouvrir la fiche → » · croix. Aucun classement/bande.
                    <th scope="col" key={r.idu} data-compare-col className="border-l border-line p-2 align-top">
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-mono text-[11px] font-semibold tracking-tight text-txt-hi">{r.idu}</span>
                        <button onClick={() => removeFromCompare(r.idu)} aria-label="Retirer" className="shrink-0 text-[11px] text-txt-dim hover:text-st-ecartee">✕</button>
                      </div>
                      <p className="mt-0.5 break-words text-[10.5px] font-normal text-txt">{r.adresse || r.commune || '—'}</p>
                      <p className="mt-0.5 text-[10px] font-normal text-txt-dim">
                        {[r.zone, r.surface_m2 != null ? `${fmtInt(r.surface_m2)} m²` : null].filter(Boolean).join(' · ') || '—'}
                      </p>
                      {r.zonage_detail && <p className="text-amber">Répartition du terrain · {r.zonage_detail}. Règles affichées pour la zone dominante.</p>}
                      {r.cause?.startsWith('hors_classement:') && <p className="text-amber">{r.cause_libelle}</p>}
                      {r.constructible === false && !r.lecture_capacite && <p className="text-amber">Non constructible · {r.verdict_motif || r.cause_libelle || 'Voir la fiche'}</p>}
                      {r.au_ouverture && <p className="text-amber">{[r.au_ouverture.statut, r.au_ouverture.motif].filter(Boolean).join(' · ')}</p>}
                      <button data-compare-fiche onClick={() => select(r.idu)} className="mt-1 text-[10.5px] font-medium text-mint hover:underline">Ouvrir la fiche →</button>
                    </th>
                  ))}
                </tr>
              </thead>
              {/* RETOURS-29 (maquette 15) — lignes regroupées en 4 sections ; badge en 2e colonne ; valeur
                  avec point vert sur le gagnant + fine barre proportionnelle sur les lignes chiffrées. */}
              <tbody>
                {SECTIONS.map((sec) => {
                  // RETOUCHES-1129 (E, n° 45) — une surface = une ligne. Sans Étude dessinée (aucune esquisse),
                  // « Capacité du projet » et « Surface à retenir » redisent la ligne « reconstruction » : on les
                  // masque quand elles n'ajoutent rien (chaque colonne a son plancher chiffré et la surface à
                  // retenir lui est égale). Elles reviennent dès qu'une colonne dit quelque chose de plus.
                  const sansEtude = parcels.every((r) => r.surface_a_retenir?.esquisse_m2 == null)
                  const redite = (row: Row) => sansEtude && (
                    (row.label === 'Capacité du projet' && parcels.every((r) => r.sdp_max_m2 != null && r.constructible !== false && !r.au_ouverture?.bloquant))
                    || (row.label === 'Surface à retenir' && parcels.every((r) => (r.surface_a_retenir?.valeur_m2 ?? null) === (r.sdp_max_m2 ?? null))))
                  const secRows = ROWS.filter((row) => SECTION_OF[row.label] === sec && !redite(row))
                  return (
                    <Fragment key={sec}>
                      <tr data-compare-section={sec}>
                        <td colSpan={2 + parcels.length} className="px-2 pb-1 pt-3 text-[10px] font-semibold uppercase tracking-[.1em] text-mint">{sec}</td>
                      </tr>
                      {secRows.map((row) => {
                        const masque = (r: CompareRow) => row.label !== 'Capacité du projet' && ((r.constructible === false || r.au_ouverture?.bloquant) && (sec === 'Potentiel constructible')) /* EXPORTS-FIX-4 (F12) — la hauteur est une règle, jamais masquée */
                          || (row.label === 'Charge foncière' && !r.bilan_hypotheses?.length)
                        const visible = { ...row, num: (r: CompareRow) => masque(r) ? null : row.num?.(r) ?? null }
                        const winners = bestIdx(visible, parcels)     // gagnant unique (ou aucun)
                        const bmax = barMax(visible, parcels)         // max > 0 pour la largeur des barres
                        return (
                          <tr key={row.label} className="border-t border-line">
                            <td className="break-words p-2 align-top text-[10.5px] text-txt-dim">
                              {row.title
                                ? <Tip garder tip={row.title}><span tabIndex={0} className="cursor-help border-b border-dotted border-line-2">{row.label}</span></Tip>
                                : row.label}
                            </td>
                            {/* badge de provenance dans SA colonne (entre libellé et valeurs).
                                COCORICO-2 (lot E) — pas de badge si aucune parcelle n'a de valeur renseignée. */}
                            <td className="p-2 align-top">{(!row.aValeur || parcels.some((r) => row.aValeur!(r))) && <ProvBadge prov={row.prov} />}</td>
                            {parcels.map((r, i) => {
                              const win = winners.has(i)
                              const v = visible.num(r)
                              const barW = row.bar && bmax > 0 && v != null && v > 0 ? Math.max(4, Math.round((v / bmax) * 100)) : 0
                              return (
                                // RETOUCHES-1129 (n° 47) — la case la plus favorable est TEINTÉE de vert en entier
                                // (fond + liseré), au lieu d'une petite puce devant la valeur.
                                <td key={r.idu} data-cmp-meilleure={win || undefined}
                                  className={`border-l border-line p-2 align-top ${win ? 'bg-mint/[0.10] shadow-[inset_0_0_0_1px_rgba(74,222,128,0.35)]' : ''}`}>
                                  <div className="flex items-baseline gap-1">
                                    <span className={`break-words ${win ? 'font-semibold text-mint' : 'text-txt'}`}>
                                      {masque(r) ? '—' : row.render ? row.render(r) : row.val(r)}
                                    </span>
                                    {win && <span className="sr-only">(valeur la plus favorable)</span>}
                                  </div>
                                  {row.label === 'Charge foncière' && !masque(r) && r.charge_fonciere_m2 != null && <>
                                    {/* RETOUCHES-1129 (E, n° 45) — la mixité en une ligne ; son détail (« programme chiffré
                                        ~598 m² », autre surface que le plancher ci-dessus) passe dans le « i ». */}
                                    {/* Une clause qui PÈSE sur le chiffre (déclenchée ou borne haute) reste écrite en entier. */}
                                    {r.mixite?.detail && (r.mixite.declenchee || r.mixite.borne_haute) && <p>{[r.mixite.detail, r.mixite.article, r.mixite.page].filter(Boolean).join(' · ')}</p>}
                                    {r.mixite?.detail && !(r.mixite.declenchee || r.mixite.borne_haute) && <p data-cmp-mixite className="flex items-center text-[10.5px] text-txt-dim">Mixité sociale : non déclenchée
                                      <InfoI aria="Détail de la mixité sociale" tip={`${[r.mixite.detail, r.mixite.article, r.mixite.page].filter(Boolean).join(' · ')}. Le programme chiffré est la surface de logements du bilan (après déductions), qui sert au seuil de mixité — pas le plancher possible.`} /></p>}
                                    {r.mixite?.borne_haute && <p className="text-amber">Borne haute · part aidée à chiffrer</p>}
                                    <details className="mt-1 text-[11px]"><summary>Hypothèses du bilan</summary>
                                      <ul>{r.bilan_hypotheses?.map((h) => <li key={h}>{h}</li>)}</ul>
                                    </details>
                                  </>}
                                  {row.bar && barW > 0 && (
                                    <div className="mt-1.5 h-[2px] w-full max-w-[180px] overflow-hidden rounded-full bg-line-2">
                                      <div className={`h-full rounded-full ${win ? 'bg-mint' : 'bg-txt-ghost'}`} style={{ width: `${barW}%` }} />
                                    </div>
                                  )}
                                </td>
                              )
                            })}
                          </tr>
                        )
                      })}
                    </Fragment>
                  )
                })}
              </tbody>
            </table>
          )}
          {/* RETOUCHES-1129 (F, n° 46) — pied retiré : la provenance est sur chaque badge ; « un clic sur une
              contrainte en affiche le détail » était décoratif (les puces de contrainte ont leur infobulle). */}
        </div>
      </div>
    </div>
  )
}
