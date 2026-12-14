/**
 * Outil « Prospection solaire » — données solaire/piscines de `parcel_solar` / `parcel_equipements`,
 * GELÉES au 11/07/2026 (PVGIS v5.3 SARAH3, RGE ALTI, Ortho Express RVB 20 cm 2025, détection FLAIR).
 * RETOURS-11F4 C6 : « BD ORTHO 20 cm 2025 » corrigé — le seul millésime 2025 servi au 974 par l'IGN est
 * l'Ortho Express RVB (GetTile vérifié) ; « BD ORTHO 2025 » n'existe pas au 974. RGPD :
 * aucune donnée nominative — des parcelles et des caractéristiques, jamais des personnes.
 *
 * Mandat SOLAIRE (refonte 13 outils) — DEUX MÉTIERS, DEUX ENTRÉES (fini l'écran unique illisible) :
 *   • 💧 Piscines (pisciniste) : la STAT d'abord (compteur île + par commune), carte, listing.
 *   • ☀️ Ensoleillement (installateur PV) : critères + barre unique (SOCLE) → FICHE SOLEIL (potentiel
 *     avec unité, toiture, orientation, PROFIL MENSUEL 12 barres, limites affichées).
 * Écartées MASQUÉES par défaut dans les listes (option « les inclure »). Garde-fou : aucun recalcul —
 * présentation + requêtes d'agrégats (nouveaux endpoints /prospection-piscines et .../parcelle/{idu}
 * = lecture seule de données gelées).
 */
import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useState } from 'react'
import { messageChargement, getPiscinesAgregat, getPiscinesListe, getPiscinesParcelles, getSolaireFiche,
  type SolaireFiche } from '../../lib/api'
import { fmtInt } from '../../lib/format'
import { TOKENS } from '../../lib/tokens'
import { useApp } from '../../store/useApp'
import { EntreeParcelle, type SourceParcelle } from './EntreeParcelle'   // RECETTE-1 F2
import { ListPaginationFooter } from '../ListPagination'   // RECETTE-OUTILS-1 T7 — pied de liste unifié
import { Squelette, Chargement } from '../Loading'
import { ErrorState } from '../States'
import { Tip } from '../Tip'

/** Décision du 30/11/2026 — la différence entre les deux nombres, en une phrase (jamais additionnés). */
const INFO_PISCINES = 'Une piscine est confirmée quand deux détections sur la photo aérienne IGN la voient (ou que la '
  + 'détection CoSIA la juge sûre) ; une détection à confirmer n’est vue que par CoSIA, comme « probable », et '
  + 'n’est juste qu’environ une fois sur deux : à vérifier sur la photo.'
/** COCORICO-2 (lot I) — « i » du badge « confirmées · détections à confirmer » (phrase courte imposée). */
const INFO_PISCINES_BADGE = 'Confirmées : piscines vues par la détection photo principale, ou par les deux détections. '
  + 'À confirmer : vues par une seule détection, sur au moins 8 m² ; à vérifier sur place.'

// A1 — plus de date « gelée » en dur : le millésime affiché à l'écran est celui SERVI par l'endpoint
// (parcel_solar.source_millesime). Un seul millésime par écran, jamais deux dates contradictoires.
const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']
const num = (v: number | null | undefined, unit = '') => (v == null ? '—' : `${fmtInt(v)}${unit}`)
// OUTILS-LOT-4 (pt 1) — tout décimal à l'écran avec une VIRGULE (jamais un point) : « 8,3° », pas « 8.3° ».
const dec = (v: number | string) => String(v).replace('.', ',')

export function ProspectionSolaire() {
  const [mode, setMode] = useState<'piscines' | 'ensoleillement' | null>(null)
  // RADAR-CATÉGORIE (T3) — la tuile « Solaire » de la fiche d'un bien pré-remplit l'IDU de la
  // parcelle rattachée : on ouvre DIRECTEMENT le mode ensoleillement sur cette parcelle (fiche soleil).
  const solairePrefill = useApp((s) => s.solairePrefill)
  const setSolairePrefill = useApp((s) => s.setSolairePrefill)
  const [prefillIdu, setPrefillIdu] = useState<string | null>(null)
  useEffect(() => {
    if (solairePrefill) { setPrefillIdu(solairePrefill); setMode('ensoleillement'); setSolairePrefill(null) }
  }, [solairePrefill, setSolairePrefill])
  // OUTILS-P0-1 (#1) — le RETOUR est STABILISÉ (`useCallback`, `setMode` est stable). Avant, il était
  // recréé à chaque rendu : chaque mode l'écrit dans `outilSousRetour` (store) via un effet dont `onBack`
  // est une dépendance ; comme le panneau hôte (ModulePanel) se ré-abonnait au store entier, l'écriture
  // déclenchait un rendu → nouveau `onBack` → l'effet enfant réécrivait → « Maximum update depth exceeded ».
  // Un retour d'identité stable casse la boucle même si l'hôte re-rend à chaque écriture du store.
  const back = useCallback(() => setMode(null), [])
  if (mode === 'piscines') return <ModePiscines onBack={back} />
  if (mode === 'ensoleillement') return <ModeEnsoleillement onBack={back} prefillIdu={prefillIdu} />
  return <EntreeSolaire onChoose={setMode} />
}

// ── ÉCRAN D'ENTRÉE — deux cartes ──
function EntreeSolaire({ onChoose }: { onChoose: (m: 'piscines' | 'ensoleillement') => void }) {
  const Carte = ({ k, ic, titre, desc }: { k: 'piscines' | 'ensoleillement'; ic: string; titre: string; desc: string }) => (
    <button data-solaire-mode={k} onClick={() => onChoose(k)}
      className="hover-fill flex items-center gap-3 rounded-lg border border-line-2 bg-surface-2 px-3 py-3 text-left transition-colors duration-quick">
      {/* RETOUCHES-1129 (n° 56) — marges haute et basse ÉGALES : titre et description en colonne à
          interlignes serrés (le <b> en ligne héritait d'une hauteur de ligne plus grande en haut). */}
      <span className="text-xl leading-none">{ic}</span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <b className="text-[13px] leading-tight text-txt">{titre}</b>
        <span className="block text-[10.5px] leading-snug text-txt-dim">{desc}</span>
      </span>
      {/* MINI-CORRECTIONS-2 (pt 31) — flèche « → » retirée des tuiles Piscines et Ensoleillement. */}
    </button>
  )
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      {/* RETOURS-25 (pt 9) — « Deux métiers, deux entrées. » retiré. */}
      {/* RECETTE-2 (S16) — description RACCOURCIE : elle débordait sur 3 lignes (la carte
          Ensoleillement en fait 2) ; le titre « Piscines » + l'icône disent déjà le sujet. */}
      {/* RETOUCHES-1129 (n° 57) — Ensoleillement d'abord, Piscines ensuite. */}
      <Carte k="ensoleillement" ic="☀️" titre="Ensoleillement" desc="Installateur PV — potentiel, orientation, toiture" />
      <Carte k="piscines" ic="💧" titre="Piscines" desc="Pisciniste — rénovation, couverture, entretien" />
      {/* RECETTE-3 (D13) — pied « Détection FLAIR … » retiré de l'écran d'entrée Solaire. */}
    </div>
  )
}

// RETOURS-23 (pt 1) — le « ← Retour » interne est retiré : le bouton UNIQUE du haut recule d'une
// section (via outilSousRetour, posé par chaque mode). BackBar ne porte plus que le TITRE de section.
function BackBar({ titre }: { titre: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-[12px] font-medium text-txt-hi">{titre}</span>
    </div>
  )
}

// ── MODE PISCINES (pisciniste) — Étape 1 « Périmètre » (toute l'île OU une commune, avec son compte) →
// résultat : compte, CARTE EN PARCELLES COLORÉES, liste paginée par 50. Source UNIQUE fusionnée
// `piscines` (FLAIR ∪ CoSIA dédoublonnées). RECETTE-PROD-1 (#9, précision Vic) — UNE SEULE catégorie
// « Piscines » : aucune notion de statut (ni « confirmées » ni « à confirmer »), une couleur, un compteur.
// Le paramètre `statut='tous'` interne = « toutes les piscines » (la source agrège les deux bandes).
type PiscStatut = 'servie' | 'a_confirmer' | 'tous'

function ModePiscines({ onBack }: { onBack: () => void }) {
  const focusParcelle = useApp((s) => s.focusParcelle)
  const setModuleMap = useApp((s) => s.setModuleMap)
  // RECETTE-PROD-1 (9c + 9d) — l'étape « Statut » (3 choix servie/à confirmer/les deux) est RETIRÉE :
  // un seul mode « confirmées et à confirmer ». Cliquer une commune (ou « Toute l'île ») mène DIRECTEMENT
  // au résultat de ce périmètre (comportement d'avant : clic commune → ses piscines), les deux statuts
  // colorés distinctement sur la carte + listés. `statut` est donc constant ('tous').
  const [step, setStep] = useState<'perimetre' | 'resultat'>('perimetre')
  // RETOURS-23 (pt 1) — le bouton unique du haut recule d'une section : résultat → périmètre, puis
  // périmètre → accueil des deux chemins (onBack).
  const setOutilSousRetour = useApp((s) => s.setOutilSousRetour)
  useEffect(() => {
    setOutilSousRetour(step === 'resultat' ? () => setStep('perimetre') : onBack)
    return () => setOutilSousRetour(null)
  }, [step, onBack, setOutilSousRetour])
  const [commune, setCommune] = useState<string | null>(null)   // null = toute l'île
  const statut: PiscStatut = 'tous'
  const [pasPiscine, setPasPiscine] = useState<Set<string>>(new Set())
  const carte = useQuery({
    queryKey: ['piscines-carte', commune, statut],
    queryFn: () => getPiscinesParcelles(commune, statut),
    enabled: step === 'resultat',
    staleTime: 60_000,
  })

  // AGRÉGAT (île, les deux bandes) chargé une fois : alimente le compte des deux étapes (périmètre +
  // statut). confiance.haute = confirmées de l'île · confiance.incertaines = à confirmer de l'île.
  const agg = useQuery({ queryKey: ['piscines-agg'], queryFn: () => getPiscinesAgregat(null, 0, true), staleTime: 60_000 })

  // Comptes du PÉRIMÈTRE choisi (île = totaux confiance ; commune = sa ligne dans communes).
  const ileConf = agg.data?.confiance?.haute ?? 0
  const ileAConf = agg.data?.confiance?.incertaines ?? 0
  const cRow = commune ? agg.data?.communes.find((c) => c.commune === commune) : null
  const nbConf = commune ? (cRow?.confirmees ?? 0) : ileConf
  const nbAConf = commune ? (cRow?.a_confirmer ?? 0) : ileAConf
  // CORRECTION-3 — les deux nombres restent distincts (plus de total fondu « confirmées + à confirmer »).

  const PAGE = 200   // RECETTE-OUTILS-1 (T7) — page unifiée à 200 (« Voir 200 de plus »).
  const list = useInfiniteQuery({
    queryKey: ['piscines-liste', commune, statut],
    queryFn: ({ pageParam }) => getPiscinesListe({ commune, statut, limit: PAGE, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last) => last.a_suite ? last.offset + last.n : undefined,
    staleTime: 60_000, enabled: step === 'resultat',
  })
  const annulerPasPiscine = (idu: string) => setPasPiscine((s) => { const n = new Set(s); n.delete(idu); return n })
  const total = list.data?.pages[0]?.total ?? 0
  const items = (list.data?.pages.flatMap((p) => p.items) ?? []).filter((it) => !pasPiscine.has(it.idu))

  useEffect(() => {
    if (step === 'resultat' && carte.data) setModuleMap({ idus: [], extra: carte.data, fit: true })
    return () => setModuleMap({ idus: [], extra: null })
  }, [step, carte.data, setModuleMap])

  // RECETTE-PROD-1 (#9, précision Vic) — UN SEUL compteur par périmètre (plus de « N conf · N à conf ») :
  // la catégorie « Piscines » est unique, le total agrège les deux bandes de la source.
  // CORRECTION-3 (mandat du 29/11/2026, revient sur RECETTE-PROD-1 #9) — DEUX nombres distincts :
  // « confirmées » (précision mesurée ≥ 85 %) et « à confirmer » (30–60 %), jamais fondus en un seul.
  const CompteBadge = ({ c, a }: { c: number; a: number }) => (
    // PDF-RETOUCHES-1 (n° 27) — plus de shrink-0 : la phrase n'est plus coupée à droite ; elle passe à la
    // ligne entre ses deux moitiés (chacune insécable) quand la carte est étroite.
    <span className="tnum min-w-0 text-right text-[11px] leading-snug" data-piscines-badge>
      <span className="whitespace-nowrap"><b style={{ color: TOKENS.mint }}>{fmtInt(c)}</b><span className="text-txt-mut"> confirmées ·</span></span>{' '}
      <span className="whitespace-nowrap text-txt-mut">{fmtInt(a)} détections à confirmer</span>{' '}
      {/* COCORICO-2 (lot I) — « i » explicatif à côté du badge. */}
      <Tip garder side="top" tip={<span className="text-left">{INFO_PISCINES_BADGE}</span>}>
        <span role="button" tabIndex={0} aria-label="Différence entre piscines confirmées et détections à confirmer"
          className="inline-flex h-[13px] w-[13px] items-center justify-center rounded-full border border-line-2 text-[8px] font-bold leading-none text-txt-dim hover:border-mint hover:text-mint">i</span>
      </Tip>
    </span>
  )

  // ── ÉTAPE 1 — PÉRIMÈTRE ──
  if (step === 'perimetre') {
    return (
      <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
        <BackBar titre="💧 Piscines" />
        <p className="text-[11px] font-medium text-txt-hi">Étape 1 · Périmètre</p>
        {/* RETOUCHES-1129 (F, n° 58) — « Toute l’île ou une commune — le compte est à côté. » retiré (décoratif : la liste le montre). */}
        {agg.isLoading && <Squelette bloc />}
        {agg.isError && <ErrorState message="Détection piscines momentanément indisponible." retry={() => agg.refetch()} />}
        {agg.data && (
          <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
            {/* RECETTE-2 (T10) — l'ancien fond inline mint 0f (quasi transparent) ÉCRASAIT le survol
                `.hover-fill` (style inline > règle :hover) : au survol, texte sombre sur fond sombre =
                illisible. Fond neutre + bord mint en classes → survol = vert opaque, contenu sombre. */}
            <button data-piscines-perim="ile" onClick={() => { setCommune(null); setStep('resultat') }}
              className="hover-fill flex items-center justify-between gap-2 rounded-lg border border-mint/40 bg-surface-3 px-3 py-2.5 text-left transition-colors duration-quick">
              <b className="shrink-0 text-[12px] text-txt-hi">Toute l’île</b>
              <CompteBadge c={ileConf} a={ileAConf} />
            </button>
            {/* RECETTE-1 H13.1 — les 24 communes, chacune avec son compte unique de piscines (plus de top-8 tronqué). */}
            {agg.data.communes.map((c) => (
              <button key={c.commune} data-piscines-perim={c.commune} onClick={() => { setCommune(c.commune); setStep('resultat') }}
                className="hover-fill flex items-center justify-between gap-2 rounded-lg border border-line-2 bg-surface-3 px-3 py-1.5 text-left transition-colors duration-quick">
                <span className="shrink-0 text-[11px] text-txt">{c.commune}</span>
                <CompteBadge c={c.confirmees ?? c.n ?? 0} a={c.a_confirmer ?? 0} />
              </button>
            ))}
          </div>
        )}
        <div data-piscines-source className="text-[9px] leading-snug text-txt-dim">Source : IGN FLAIR et CoSIA (millésime servi en page Sources)</div>
      </div>
    )
  }

  // RECETTE-PROD-1 (9c + 9d) — l'étape 2 « Statut » (3 choix) est SUPPRIMÉE : un seul mode (confirmées
  // et à confirmer), le clic sur un périmètre mène directement au résultat ci-dessous.

  // ── RÉSULTAT — compte · carte (parcelles colorées) · liste paginée ──
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      {/* RECETTE-OUTILS-1 (point 37 / T3) — UN SEUL « Retour » : sur le résultat il revient au choix du
          périmètre (section précédente). L'ancien double (« ← Prospection solaire » + « ← Changer le
          périmètre ») est fusionné. */}
      <BackBar titre="💧 Piscines" />
      {/* Compte — RECETTE-PROD-1 (#9, précision Vic) : UNE SEULE catégorie « Piscines », un seul
          compteur, aucune notion de statut (ni « confirmées » ni « à confirmer »), une seule couleur. */}
      <div className="rounded-lg border px-3 py-2.5" style={{ borderColor: `${TOKENS.mint}4d`, background: `${TOKENS.mint}0f` }}>
        <div>
          <b data-piscines-total className="tnum text-2xl font-semibold" style={{ color: TOKENS.mint }}>{fmtInt(nbConf)}</b>
          <span className="ml-2 text-[11px] text-txt-mut">piscines confirmées {commune ? `à ${commune}` : 'sur toute l’île'}</span>
        </div>
        {/* Décision du 30/11/2026 — « détections à confirmer » en SECONDAIRE, avec un « i » d'une phrase ;
            jamais de total des deux nombres. */}
        <div data-piscines-info className="mt-1 flex items-center gap-1 text-[11px] text-txt-mut">
          <span data-piscines-a-confirmer className="tnum font-medium text-txt">{fmtInt(nbAConf)}</span>
          <span data-piscines-a-confirmer-libelle>détections à confirmer</span>
          <Tip garder side="top" tip={<span className="text-left">{INFO_PISCINES}</span>}>
            <span role="button" tabIndex={0} aria-label="Différence entre piscines confirmées et détections à confirmer"
              className="inline-flex h-[13px] w-[13px] items-center justify-center rounded-full border border-line-2 text-[8px] font-bold leading-none text-txt-dim hover:border-mint hover:text-mint">i</span>
          </Tip>
          {carte.isFetching && <Chargement variant="inline" delai={0} className="ml-2" />}
        </div>
      </div>

      {/* LISTE paginée : IDU · commune · source · statut · Fiche → · « pas une piscine » (icône).
          RECETTE-1 H13.4 — colonne m² par piscine RETIRÉE. H13.3 — tri commune puis section (serveur). */}
      {carte.isError && <ErrorState message="Carte des piscines momentanément indisponible." retry={() => carte.refetch()} />}
      {list.isLoading && <Squelette lignes={6} />}
      {list.isError && <ErrorState message="Liste momentanément indisponible." retry={() => list.refetch()} />}
      {list.data && (
        <>
          <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
            {items.map((it, i) => (
              <button type="button" key={`${it.idu}-${i}`} data-piscines-row aria-label={`Ouvrir la fiche ${it.idu}`}
                onClick={() => focusParcelle(it.idu, { fiche: true })}
                className="hover-fill cursor-pointer text-left rounded-lg border border-line-2 bg-surface-3 px-2.5 py-1.5 transition-colors duration-quick">
                {/* RECETTE-2 (D14b) — colonne SOURCE (CoSIA / FLAIR+CoSIA) et croix « pas une piscine » retirées. */}
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[11px] text-txt-hi">{it.idu.slice(8)}</span>
                  <span className="shrink-0 text-[10.5px] text-txt-mut">{it.commune}</span>
                  <span className="ml-auto flex shrink-0 items-center gap-2">
                    {/* RECETTE-PROD-1 (#9, précision Vic) — badge « à confirmer » retiré : une seule catégorie. */}
                    {/* RETOUCHES-1129 (n° 59) — « Fiche » retiré (la ligne entière ouvre déjà la fiche) : la flèche reste. */}
                    <span aria-hidden className="text-[11px] text-mint">→</span>
                  </span>
                </div>
              </button>
            ))}
            {pasPiscine.size > 0 && (
              <div className="px-1 text-[9.5px] text-txt-dim">
                {fmtInt(pasPiscine.size)} retirée(s) cette session · <button className="text-mint hover:underline" onClick={() => [...pasPiscine].forEach(annulerPasPiscine)}>Annuler tout</button>
              </div>
            )}
          </div>
          {/* RECETTE-OUTILS-1 (point 37 / T7) — pied de liste UNIFIÉ : « N / M affichées » + « Voir 200
              de plus » (composant partagé ListPaginationFooter, comme Permis/Blocs/Successions). */}
          <ListPaginationFooter shown={items.length} total={total} step={PAGE}
            onMore={() => list.fetchNextPage()} />
        </>
      )}
      {/* RETOUCHES-1129 (F, n° 60) — même source, sans jargon (« fusionnée FLAIR ∪ CoSIA ») ; le millésime reste en page Sources. */}
      <p className="text-[9.5px] leading-snug text-txt-dim">Source : IGN (FLAIR et CoSIA, images 20 cm) · propriétaire DGFiP</p>
    </div>
  )
}

// ── MODE ENSOLEILLEMENT — barre unique → fiche soleil « Ma parcelle » ──
// O13a (RETOURS-11) — l'onglet « Top parcelles » (classement) est retiré : l'installateur PV part
// d'UNE parcelle désignée, pas d'une liste globale. Reste la barre unique (SOCLE) → fiche soleil.
function ModeEnsoleillement({ onBack, prefillIdu }: { onBack: () => void; prefillIdu?: string | null }) {
  const select = useApp((s) => s.select)
  const selectedIdu = useApp((s) => s.selectedIdu)   // RECETTE-1 F1 — adopter un clic carte
  const [ficheIdu, setFicheIdu] = useState<string | null>(prefillIdu ?? selectedIdu ?? null)
  // RECETTE-1 (F2) — quelle entrée a désigné la parcelle (grise l'autre dans EntreeParcelle).
  // INVARIANT (comme Taxe/Gabarit) : source='carte' UNIQUEMENT quand la parcelle vient de selectedIdu
  // (sinon l'effet F1 la viderait au montage). Un prefill (tuile Solaire de la fiche) laisse source=null.
  const [source, setSource] = useState<SourceParcelle>(selectedIdu ? 'carte' : null)

  const fiche = useQuery({ queryKey: ['solaire-fiche', ficheIdu], queryFn: () => getSolaireFiche(ficheIdu!), enabled: !!ficheIdu, retry: false })

  // RECETTE-1 (F1) — un clic carte (selectedIdu) est adopté ; fermer la fiche (selectedIdu → null)
  // alors que la parcelle venait de la carte VIDE la fiche soleil.
  useEffect(() => {
    if (selectedIdu && selectedIdu !== ficheIdu) { setFicheIdu(selectedIdu); if (source == null) setSource('carte') }
    else if (selectedIdu == null && source === 'carte') { setFicheIdu(null); setSource(null) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIdu])
  // RECETTE-1 (F3) — Réinitialiser : vide la fiche soleil + ferme la fiche parcelle + rend les deux entrées.
  const resetAll = () => { if (selectedIdu) select(null); setFicheIdu(null); setSource(null) }
  // RETOURS-23 (pt 1) — le bouton unique du haut ramène à l'accueil des deux chemins (onBack).
  const setOutilSousRetour = useApp((s) => s.setOutilSousRetour)
  useEffect(() => {
    setOutilSousRetour(onBack)
    return () => setOutilSousRetour(null)
  }, [onBack, setOutilSousRetour])

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      <BackBar titre="☀️ Ensoleillement" />
      {/* RECETTE-OUTILS-1 (T5) — « Réinitialiser » retiré au profit de « Changer de parcelle ».
          (point 38) — la parcelle résolue OUVRE sa fiche parcelle (select) comme les autres outils. */}
      <EntreeParcelle source={source} picked={ficheIdu} onChanger={resetAll}
        onPick={(i, src) => { setSource(src); setFicheIdu(i); select(i) }} />
      {ficheIdu && fiche.isLoading && <Squelette lignes={4} />}
      {ficheIdu && fiche.isError && <ErrorState message={messageChargement(fiche.error, "Fiche solaire momentanément indisponible.")} retry={() => fiche.refetch()} />}
      {ficheIdu && fiche.data && <FicheSoleil f={fiche.data} />}
      {/* RECETTE-2 (D13) — retirés : l'invite « Saisissez une parcelle … », l'encart « 💡 Couche carte
          Contraintes EnR … », et le pied « Détection FLAIR · PVGIS … · RGE ALTI ». */}
    </div>
  )
}

// OUTILS-S1 (Lot A) — chaque fait porte sa provenance, MÊME vocabulaire que la fiche : « Sourcé »
// (mesuré/relevé : emprise BD TOPO, pente RGE ALTI/LiDAR) vs « Estimé » (modélisé : potentiel PVGIS,
// dimensionnement, azimut d'enveloppe, nature de toit interprétée).
function ProvTag({ t }: { t: 'Sourcé' | 'Estimé' }) {
  const src = t === 'Sourcé'
  return (
    <span className={`rounded px-1 text-[8px] font-medium ${src ? 'bg-mint/15 text-mint' : 'bg-amber-500/15 text-amber-500'}`}>{t}</span>
  )
}
function KPI({ k, v, u, prov }: { k: string; v: string; u?: string; prov?: 'Sourcé' | 'Estimé' }) {
  return (
    // RETOUCHES-1129 (n° 62) — essayé : titre pleine largeur, étiquette à côté de la valeur. Résultat mesuré :
    // « Production annuelle théorique » ne tient toujours pas sur une ligne et l'étiquette déborde à côté
    // des unités longues (« kWh/kWc/an ») → mise en page d'origine gardée (consigne : « si trop grand, on garde »).
    <div className="rounded bg-surface-2 px-2 py-1">
      <div className="flex items-center justify-between gap-1">
        <span className="text-[9px] text-txt-dim">{k}</span>
        {prov && <ProvTag t={prov} />}
      </div>
      <div className="text-[13px] font-semibold text-txt">{v}{u && <span className="ml-1 text-[9px] font-normal text-txt-dim">{u}</span>}</div>
    </div>
  )
}

// RETOURS-12 O7 — PHOTO AÉRIENNE DU TOIT : vignette ortho IGN (WMS GetMap) centrée sur la parcelle,
// ~60 m de côté. Nord en haut (ortho standard) ; la rosace ci-dessous porte l'aiguille de l'azimut.
function orthoUrl(lon: number, lat: number): string {
  const d = 0.00030   // ~33 m de demi-côté
  const bbox = `${lat - d},${lon - d},${lat + d},${lon + d}`   // WMS 1.3.0 · EPSG:4326 = lat,lon
  return 'https://data.geopf.fr/wms-r/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap'
    + '&LAYERS=ORTHOIMAGERY.ORTHOPHOTOS&STYLES=&CRS=EPSG:4326&FORMAT=image/jpeg'
    + `&WIDTH=480&HEIGHT=320&BBOX=${bbox}`
}

// RETOURS-12 O7 — ROSACE d'orientation : cardinaux (N/S/E/O, N en haut) + aiguille sur l'azimut RÉEL
// du bâti (0° = Nord, sens horaire). Sans azimut, la rosace montre les cardinaux sans aiguille.
function Rosace({ azimut }: { azimut: number | null }) {
  const rad = azimut == null ? null : (azimut * Math.PI) / 180
  return (
    <svg viewBox="0 0 60 60" className="pointer-events-none absolute right-1.5 top-1.5 h-14 w-14">
      <circle cx="30" cy="30" r="18" fill="rgba(7,16,9,.5)" stroke="#fff" strokeWidth="1" />
      <text x="30" y="15" textAnchor="middle" fontSize="8" fontWeight="700" fill="#fff">N</text>
      <text x="30" y="53" textAnchor="middle" fontSize="7" fill="#fff">S</text>
      <text x="48" y="33" textAnchor="middle" fontSize="7" fill="#fff">E</text>
      <text x="12" y="33" textAnchor="middle" fontSize="7" fill="#fff">O</text>
      {rad != null && (
        <line x1="30" y1="30" x2={30 + 15 * Math.sin(rad)} y2={30 - 15 * Math.cos(rad)}
          stroke="#4ADE80" strokeWidth="2.2" strokeLinecap="round" />
      )}
    </svg>
  )
}

// FICHE SOLEIL — potentiel (unité), toiture, orientation, PROFIL MENSUEL (12 barres), limites.
function FicheSoleil({ f }: { f: SolaireFiche }) {
  if (!f.ok) return <ErrorState message={f.message ?? 'Données solaires indisponibles'} />
  const pm = f.prod_mensuel ?? []
  const max = Math.max(...pm, 1)
  // A6 — dimensionnement SERVI PAR LE BACK (plus de calcul métier au front) : puissance installable
  // (kWc) et production annuelle sont lues telles quelles ; le ratio kWc/m² est servi et écrit à l'écran.
  const kwc = f.kwc ?? null
  const prodAn = f.prod_annuel ?? null
  const kwcParM2 = f.kwc_par_m2   // hypothèse (kWc/m²) écrite à côté du résultat
  return (
    <div data-solaire-fiche className="rounded-lg border px-3 py-2.5" style={{ borderColor: `${TOKENS.mint}55` }}>
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[11px] text-txt">{f.idu}</span>
        {/* OUTILS-LOT-4 (pt 2) — le CLASSEMENT LABUSE (« Écartée »…) est retiré : la prospection solaire
            ne porte aucune analyse/verdict LABUSE, seulement des faits (potentiel, toiture, orientation). */}
        <span className="text-[10px] text-txt-dim">{f.commune}</span>
      </div>
      {/* CORRECTION-6.L (L3) — l'hypothèse PVGIS est écrite à côté du chiffre. */}
      {f.hypothese && <p data-solaire-hypothese className="mt-1 text-[9.5px] leading-snug text-txt-dim">{f.hypothese}</p>}
      <div className="mt-2 grid grid-cols-2 gap-1.5">
        <KPI k="Potentiel" v={num(f.productible)} u="kWh/kWc/an" prov="Estimé" />
        <KPI k="Emprise bâtie au sol" v={num(f.toit_m2, ' m²')} prov="Sourcé" />
        {/* A6 — puissance installable + production annuelle SERVIES par le back ; ratio kWc/m² écrit ci-dessous. */}
        <KPI k="Puissance théorique" v={kwc == null ? '—' : String(kwc).replace('.', ',')} u="kWc" prov="Estimé" />
        <KPI k="Production annuelle théorique" v={num(prodAn)} u="kWh/an" prov="Estimé" />
        {/* orientation = azimut DU BÂTI (Estimé), pas une orientation « optimale » (non calculée) ;
            l'inclinaison optimale n'est pas servie par la V1 → non affichée (jamais inventée). */}
        <KPI k="Orientation du bâti" v={f.azimut == null ? '—' : `${dec(f.azimut)}°`} prov="Estimé" />
        {/* RETOURS-14 S11 — nature du toit DANS la grille des faits (visible sans clic), servie
            seulement au-dessus du seuil de confiance (LiDAR) ; « non déterminée (LiDAR) » sinon. */}
        <KPI k="Nature du toit" v={f.toiture ? f.toiture.libelle_court : '—'} prov="Estimé" />
        <KPI k="Pente du terrain" v={f.pente == null ? '—' : `${dec(f.pente)}°`} prov="Sourcé" />
        {/* CORRECTION-6.L (L2) — sous le seuil de confiance, la pente est « Estimé », jamais « Sourcé ». */}
        <KPI k="Pente du toit (médiane)" v={f.toiture?.pente_mediane_deg == null ? '—' : `${String(f.toiture.pente_mediane_deg).replace('.', ',')}°`} prov={f.toiture?.pente_etiquette === 'Estimé' ? 'Estimé' : 'Sourcé'} />
      </div>
      {/* A6 — l'hypothèse de dimensionnement (ratio kWc/m²) est ÉCRITE à côté du résultat, servie de la config. */}
      {kwcParM2 != null && kwc != null && (
        <p data-solaire-kwc-hyp className="mt-1 text-[9px] leading-snug text-txt-dim">
          Le calcul applique {dec(kwcParM2)} kWc/m² à toute l’emprise bâtie, puis multiplie la puissance par le potentiel PVGIS.
          La surface équipable et les ombres proches restent à vérifier sur place.
        </p>
      )}
      {/* RETOURS-25 (pt 9) — ligne « Nature du toit : {statut} — {méthode} » RETIRÉE (doublon de la tuile
          « Nature du toit » ci-dessus, qui porte déjà la valeur et la provenance « Estimé »). */}
      {/* RETOURS-12 O7 — PHOTO DU TOIT (ortho IGN) + ROSACE alignée sur l'azimut réel du bâti. */}
      {f.lon != null && f.lat != null && (
        <div data-solaire-photo className="mt-2">
          <div className="relative overflow-hidden rounded-lg border border-line-2">
            <img src={orthoUrl(f.lon, f.lat)} alt="Vue aérienne du toit (ortho IGN)"
              className="block h-36 w-full object-cover" loading="lazy" />
            <Rosace azimut={f.azimut ?? null} />
          </div>
          <p className="mt-1 text-[9px] leading-snug text-txt-dim">
            {/* RETOURS-25 (pt 9) — phrase « La lecture LiDAR … se vérifie sur cette photo » retirée (filler).
                On garde la légende de la rosace et la levée d'ambiguïté « pente du terrain ≠ pente du toit ». */}
            Photo aérienne (ortho IGN) — rosace alignée sur l'orientation du bâti{f.azimut != null ? ` (${dec(f.azimut)}°${f.azimut_confiance ? ', confiance ' + f.azimut_confiance : ''})` : ' (orientation non estimée)'}.
            « Pente du terrain » ci-dessus = pente moyenne du sol (RGE ALTI), pas la pente du toit.
          </p>
        </div>
      )}
      {/* GEOPF-3 — FILTRE D'EXCLUSION EnR AU SOL (loi APER) : la parcelle est dans une zone exclue
          (Parc national, réserve naturelle) → un projet solaire AU SOL y est exclu ; la TOITURE reste possible. */}
      {f.enr_au_sol_exclu && (
        <div data-solaire-enr-exclu className="mt-1.5 rounded px-2 py-1 text-[10px] leading-snug"
          style={{ background: 'rgba(214,69,80,.12)', color: '#D64550' }}>
          ⛔ Zone d'exclusion EnR au sol{f.enr_sol_exclu_zone ? ` — ${f.enr_sol_exclu_zone}` : ''} (loi APER) :
          <b> projet solaire au sol exclu</b> ici. Le solaire <b>en toiture</b> reste possible.
        </div>
      )}
      {/* O13b — croisement piscine sur la parcelle (champ déjà servi par la fiche) : signal métier
          (climatisation / bassin à chauffer). Surface piscine NON affichée (mesure aérienne fausse, O12a). */}
      {f.piscine && (
        <div data-solaire-piscine className="mt-1.5 rounded px-2 py-1 text-[10px]" style={{ background: `${TOKENS.mint}12`, color: TOKENS.mint }}>
          💧 Piscine détectée sur la parcelle
        </div>
      )}
      {pm.length === 12 && (
        <>
          <p className="mt-2 text-[9px] text-txt-dim">Profil mensuel (kWh/kWc · {f.millesime || 'PVGIS'}){f.mois_optimal ? ` · pic en ${MOIS[f.mois_optimal - 1]}` : ''}</p>
          <div className="mt-0.5 flex h-14 items-end gap-0.5">
            {pm.map((v, i) => (
              <div key={i} data-solaire-bar className="flex-1 rounded-t" aria-label={`${MOIS[i]} : ${fmtInt(v)} kWh/kWc`}
                style={{ height: `${Math.max(4, Math.round((v / max) * 100))}%`, background: i + 1 === f.mois_optimal ? TOKENS.mint : `${TOKENS.mint}55` }} />
            ))}
          </div>
          <div className="flex gap-0.5 text-[8px] text-txt-dim">{MOIS.map((m, i) => <span key={i} className="flex-1 text-center" title={m}>{m[0].toUpperCase()}</span>)}</div>
        </>
      )}
      {/* RECETTE-4 — les deux paragraphes d'explication sous le graphique mensuel (« Productible estimé… »
          maille PVGIS et « En clair… ») sont RETIRÉS (décision Vic) : le graphe mensuel se suffit, la
          mention de maille reste portée par le bloc annuel plus haut. */}
      {/* RECETTE-OUTILS-1 (point 38) — lien « Ouvrir la fiche complète → » retiré : la fiche s'ouvre
          désormais d'elle-même (panneau de droite) dès que la parcelle est résolue. */}
    </div>
  )
}
