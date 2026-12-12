/**
 * Outil « Blocs fonciers » — OUTILS-MUSCLER-3. Sert la table `parcel_blocs` (batch
 * `labuse blocs-build`) : les parcelles CONTIGUËS (0,5 m) d'un même propriétaire personne morale
 * (SIREN), regroupées en une assiette, sur toute l'île. Le propriétaire est TOUJOURS une PM nommée
 * (les particuliers, sans identité stable d'une parcelle à l'autre, sont hors périmètre — dit à
 * l'écran). Aucun calcul métier au front (/modules/blocs sert tout) ; aucun badge de score ; aucun
 * export ; aucune surface IA. SDP résiduelle agrégée = Estimé (somme des résiduels de la fiche).
 * Patrons SOCLE : CommuneScope (choix explicite), filtres à paliers, cartes empilées, pagination
 * 200, tiroir méthode, fil de retour. Ponts : Courrier (sélection), Scan patrimoine (SIREN) et
 * Assembler (les IDU du bloc) par carte, « Voir la fiche » sur chaque IDU du détail.
 */
import { useQuery, useInfiniteQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { BLOCS_PAGE, getBlocDetail, getBlocs, getCommunes, getMoteursConfig, type BlocItem } from '../../lib/api'
import { fmtInt } from '../../lib/format'
import { useApp } from '../../store/useApp'
import { ListPaginationFooter } from '../ListPagination'
import { Squelette, Chargement } from '../Loading'
import { ErrorState } from '../States'
import { Siren } from '../shared/Siren'
import { Tip } from '../Tip'
import { useModuleMap } from './ModulePanel'
import { Bouton } from '../ui/Bouton'
import { Case } from '../ui/Case'
import { Select } from '../ui/Select'   // U3 (RECETTE-OUTILS-4) — menu déroulant partagé

const fmtM2 = (v: number | null | undefined) => (v == null ? '—' : `${fmtInt(v)} m²`)

// Paliers fixes (un select tient dans les 320 px ; le tri serveur reste résiduel décroissant).
const SURFACE_MIN = [
  { v: 0, label: 'toutes' }, { v: 1000, label: '≥ 1 000 m²' }, { v: 5000, label: '≥ 5 000 m²' },
  { v: 10000, label: '≥ 1 ha' }, { v: 50000, label: '≥ 5 ha' },
]
const SDP_MIN = [
  { v: 0, label: 'tous' }, { v: 200, label: '≥ 200 m²' }, { v: 500, label: '≥ 500 m²' },
  { v: 1000, label: '≥ 1 000 m²' }, { v: 5000, label: '≥ 5 000 m²' },
]
const N_MIN = [
  { v: 2, label: '≥ 2' }, { v: 3, label: '≥ 3' }, { v: 6, label: '≥ 6' }, { v: 11, label: '≥ 11' },
]

const Estime = () => (
  <span className="rounded bg-amber-500/15 px-1 text-[8.5px] font-medium text-amber-500">Estimé</span>
)

// Détail d'un bloc (ouvert au clic) — les IDU, chacun avec surface + zone + « Voir la fiche »,
// et l'emprise du bloc mise en surbrillance sur la carte (mécanisme moduleMap).
function BlocDetail({ blocId, siren }: { blocId: number; siren: string | null }) {
  const select = useApp((s) => s.select)
  const setMselPrefill = useApp((s) => s.setMselPrefill)
  const setM02Prefill = useApp((s) => s.setM02Prefill)
  const setModule = useApp((s) => s.setModule)
  const pushOutilRetour = useApp((s) => s.pushOutilRetour)
  const q = useQuery({ queryKey: ['bloc', blocId], queryFn: () => getBlocDetail(blocId) })
  const config = useQuery({ queryKey: ['moteurs-config'], queryFn: getMoteursConfig, staleTime: 3600_000 })
  // RETOUCHES-1129 (C, n° 66) — `null` = sélection par défaut (petit bloc : tout ; grand bloc : rien).
  const [selection, setSelection] = useState<string[] | null>(null)
  const max = config.data?.assemblage_max_ecran ?? 8
  const membres = q.data?.membres ?? []
  // Emprise = les parcelles du bloc surlignées sur la carte tant que le détail est ouvert.
  useModuleMap(membres.map((m) => m.idu), null, [q.dataUpdatedAt])

  if (q.isLoading) return <div className="px-2 py-1"><Squelette lignes={3} /></div>
  if (q.isError || !q.data) return (
    <div onClick={(e) => e.stopPropagation()}>
      <ErrorState message="Détail du bloc indisponible." retry={() => q.refetch()} />
    </div>
  )
  const grandBloc = membres.length > max
  // RETOUCHES-1129 (C, n° 66) — chaque parcelle est COCHABLE, quel que soit la taille du bloc (avant : cases
  // seulement au-delà de `max`, un petit bloc ne s'assemblait qu'en entier). Petit bloc : tout coché d'office
  // (on décoche ce qu'on laisse) ; grand bloc : rien coché, on choisit de 2 à `max` voisines.
  const choisies = selection ?? (grandBloc ? [] : membres.map((m) => m.idu))
  const idus = choisies.filter((idu) => membres.some((m) => m.idu === idu))
  const toutLeBloc = !grandBloc && idus.length === membres.length
  return (
    <div onClick={(e) => e.stopPropagation()} className="mt-1.5 flex flex-col gap-0.5 border-t border-line-2 pt-1.5">
      {/* RECETTE-1 R21 — cliquer la LIGNE (IDU) ouvre la fiche parcelle. */}
      <p className="text-[11px] text-txt-mut">{grandBloc
        ? <>Pour assembler une partie de ce bloc, cochez de 2 à {max} parcelles voisines.</>
        : <>Décochez les parcelles à laisser hors de l’assemblage (2 au moins).</>}</p>
      {/* RETOUCHES-1129 (n° 67) — une parcelle = UNE ligne en colonnes alignées (référence · zone ·
          terrain · plancher restant), sous un en-tête de colonnes ; l'IDU complet reste dans l'infobulle. */}
      <div aria-hidden className={`grid ${BLOC_COLS} items-baseline gap-x-1.5 px-1 pb-0.5 pl-6 text-[9px] text-txt-dim`}>
        <span>Parcelle</span><span>Zone</span><span className="text-right">Terrain</span><span className="whitespace-nowrap text-right">Plancher rest.</span>
      </div>
      {membres.map((m) => (
        <div key={m.idu} className="flex items-center gap-1">
          <Case aria-label={`Inclure ${m.idu} dans l’assemblage`} checked={idus.includes(m.idu)}
            disabled={!idus.includes(m.idu) && idus.length >= max}
            onChange={(e) => setSelection(e.target.checked ? [...idus, m.idu] : idus.filter((i) => i !== m.idu))} />
          <button type="button" data-bloc-membre data-bloc-fiche onClick={() => select(m.idu)} title={m.idu}
            aria-label={`${m.idu} · terrain ${fmtM2(m.surface_m2)}${m.zone ? ` · zone ${m.zone}` : ''} · plancher restant ${fmtM2(m.sdp_residuelle_m2)}`}
            className={`grid min-w-0 flex-1 ${BLOC_COLS} items-baseline gap-x-1.5 rounded px-1 py-0.5 text-left text-[10px] hover-fill`}>
            <span className="truncate font-mono text-txt-hi">{m.idu.slice(8)}</span>
            <span className="truncate text-txt-dim">{m.zone ?? '—'}</span>
            <span className="tnum whitespace-nowrap text-right text-txt-dim">{fmtM2(m.surface_m2)}</span>
            <span className="tnum whitespace-nowrap text-right text-txt-mut">{fmtM2(m.sdp_residuelle_m2)}</span>
          </button>
        </div>
      ))}
      {/* OUTILS-REFONTE-1 (9d) — les actions du bloc vivent DANS le détail ouvert (la carte, elle, n'a plus
          de bouton) : Assembler (IDU du bloc) · Scan patrimoine (SIREN). Fil de retour vers Blocs. */}
      <div className="mt-1 flex flex-wrap gap-1.5">
        <Bouton niveau="secondaire" ton="vert" data-bloc-assembler disabled={idus.length < 2 || idus.length > max || config.isLoading}
          onClick={(e) => { e.stopPropagation(); setMselPrefill(idus); setModule('assemblage'); pushOutilRetour({ module: 'blocs-fonciers', label: 'Unités foncières' }) }}>
          {toutLeBloc ? 'Assembler ce bloc →' : `Assembler la sélection (${idus.length}) →`}
        </Bouton>
        {siren && (
          <Bouton niveau="secondaire" ton="vert" data-bloc-scan
            onClick={(e) => { e.stopPropagation(); setM02Prefill(siren); setModule('patrimoine'); pushOutilRetour({ module: 'blocs-fonciers', label: 'Unités foncières' }) }}>
            Scan patrimoine →
          </Bouton>
        )}
      </div>
    </div>
  )
}

// RECETTE-OUTILS-3 (pt 41 — « variante B · Cartes ») — une carte par bloc, trois lignes :
// (1) chevron + dénomination + « Commune · SIREN » / pastille « N parcelles » ;
// (2) deux tuiles Surface totale / SDP résiduelle estimée ;
// (3) zonages PLU + petit bouton « Scan patrimoine → » (pt 42). Détail des parcelles à l'ouverture.
function Carte({ it, ouvert, onToggle }: { it: BlocItem; ouvert: boolean; onToggle: () => void }) {
  // OUTILS-REFONTE-1 (9d) — zonages PLU : 5 puces au maximum, « +N » déplie le reste au clic.
  const [zonesDepliees, setZonesDepliees] = useState(false)
  const communes = it.communes.join(', ')
  const ZONES_MAX = 5
  // RETOUCHES-1129 (D n° 68) — puces triées par poids (nombre de parcelles), le nombre dans la puce.
  const nZone = (z: string) => it.zonages_n?.[z] ?? 0
  const zonesTriees = it.zonages_n ? [...it.zonages].sort((a, b) => nZone(b) - nZone(a) || a.localeCompare(b)) : it.zonages
  const zonesVisibles = zonesDepliees ? zonesTriees : zonesTriees.slice(0, ZONES_MAX)
  const zonesCachees = it.zonages.length - ZONES_MAX
  const sansZone = it.zonages_n ? it.n_parcelles - it.zonages.reduce((s, z) => s + nZone(z), 0) : 0
  return (
    // OUTILS-REFONTE-1 (9d) — carte CLIQUABLE, SANS bouton : nom · SIREN · commune · N parcelles ·
    // surface · plancher restant · zones. Un clic ouvre le bloc (parcelles, carte, Scan patrimoine).
    <div data-bloc-row onClick={onToggle}
      className="cursor-pointer rounded-lg border border-line-2 bg-surface-3 px-3 py-2.5 transition-colors duration-quick hover:border-mint/50">
      {/* ligne 1 : dénomination · SIREN (droite, vert) */}
      <div className="flex items-start justify-between gap-2">
        <button type="button" aria-expanded={ouvert}
          className="min-w-0 break-words text-left text-[14px] font-semibold leading-tight text-txt">
          {it.denomination || 'Titulaire sans dénomination'}
          {it.societe_etat?.libelle && (
            <span data-bloc-radiee className="ml-1.5 align-middle text-[10.5px] font-medium text-st-creuser">· {it.societe_etat.libelle}</span>
          )}
        </button>
        {it.siren && (
          <span className="shrink-0 whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
            <Siren value={it.siren} className="font-mono text-[11px] text-mint" />
          </span>
        )}
      </div>
      {/* ligne 2 : commune · N parcelles */}
      <div className="mt-0.5 text-[10.5px] text-txt-mut">
        {communes || '—'} · <span className="tnum">{it.n_parcelles}</span> parcelles
      </div>
      {/* ligne 3 : surface · plancher restant (vert) */}
      <div className="mt-1.5 flex items-start gap-8">
        <div>
          <div className="tnum text-[13px] text-txt">{fmtM2(it.surface_totale_m2)}</div>
          <div className="text-[9px] uppercase tracking-wide text-txt-dim">surface</div>
        </div>
        <div>
          <div className="tnum text-[13px] font-medium text-mint">{it.sdp_couverture ? fmtM2(it.sdp_residuelle_m2) : 'Non renseigné'}</div>
          <div className="text-[9px] uppercase tracking-wide text-txt-dim">plancher restant {it.sdp_couverture > 0 && <Estime />}</div>
          {/* OUTILS-P1-1 (pt 4) — couverture ET méthode d'agrégation EN CLAIR, à côté de la valeur :
              « estimé sur 5 des 9 parcelles (somme par parcelle) » (ou « sur les N parcelles » si complet). */}
          <div data-bloc-couverture className="mt-0.5 text-[9px] normal-case leading-snug text-txt-dim">
            {it.sdp_couverture === 0 ? 'Aucune parcelle renseignée' : it.sdp_couverture < it.n_parcelles
              ? <>estimé sur {it.sdp_couverture} des {it.n_parcelles} parcelles (somme par parcelle)</>
              : <>estimé sur les {it.n_parcelles} parcelles (somme par parcelle)</>}
          </div>
        </div>
      </div>
      {/* ligne 4 : zonages PLU en puces (5 max + « +N » dépliable) */}
      <div className="mt-1.5 flex flex-wrap items-center gap-1">
        {it.zonages.length === 0 && <span className="font-mono text-[10.5px] text-txt-dim">—</span>}
        {zonesVisibles.map((z, i) => (
          <span key={i} data-bloc-zone className="rounded-full border border-line-2 px-1.5 py-0.5 font-mono text-[10px] text-txt-dim">
            {z}{it.zonages_n && nZone(z) > 0 && <span className="tnum text-txt-mut"> ·{nZone(z)}</span>}
          </span>
        ))}
        {!zonesDepliees && zonesCachees > 0 && (
          <button data-bloc-zones-plus onClick={(e) => { e.stopPropagation(); setZonesDepliees(true) }}
            className="rounded-full border border-line-2 px-1.5 py-0.5 font-mono text-[10px] text-mint hover:underline">+{zonesCachees}</button>
        )}
        {it.zonages.length > 0 && (
          <span onClick={(e) => e.stopPropagation()}>
            <Tip garder side="top" tip={`Zone du PLU majoritaire de chaque parcelle, et le nombre de parcelles par zone. Une parcelle à cheval ne compte que dans sa zone principale.${sansZone > 0 ? ` ${sansZone} parcelle${sansZone > 1 ? 's' : ''} sans zone du PLU connue (commune au RNU notamment), non comptée${sansZone > 1 ? 's' : ''}.` : ''}`}>
              <span role="button" tabIndex={0} aria-label="Lecture des zones du bloc" data-bloc-zones-i
                className="inline-flex h-[13px] w-[13px] items-center justify-center rounded-full border border-line-2 text-[8px] font-bold leading-none text-txt-dim hover:border-mint hover:text-mint">i</span>
            </Tip>
          </span>
        )}
      </div>

      {ouvert && <BlocDetail blocId={it.bloc_id} siren={it.siren} />}
    </div>
  )
}

// RETOUCHES-1129 (n° 67) — colonnes de la liste des parcelles d'un bloc (référence · zone · terrain · plancher).
// Largeurs FIXES (sauf la zone) : l'en-tête et chaque ligne sont des grilles distinctes, elles doivent tomber juste.
const BLOC_COLS = 'grid-cols-[2.875rem_minmax(1.75rem,1fr)_4.25rem_4.5rem]'

export function Blocs() {
  // OUTILS-S1 (Lot D) — plus de pont Courrier ici : `setModule`/`pushOutilRetour` restent portés par
  // les cartes (Scan patrimoine, Assembler), pas par le conteneur.
  const [commune, setCommune] = useState<string | null>(null)   // Toute l'île par défaut
  const [surfMin, setSurfMin] = useState(0)
  const [sdpMin, setSdpMin] = useState(0)
  const [nMin, setNMin] = useState(2)
  const [inclurePublics, setInclurePublics] = useState(false)   // publics écartés par défaut
  const [openId, setOpenId] = useState<number | null>(null)
  // RETOURS-27 (pt 5) — plus de « Voir les parcelles » : la liste se charge TOUT DE SUITE et se met à
  // jour à chaque filtre (la clé de requête porte les filtres). Les filtres restent déployés.
  const communes = useQuery({ queryKey: ['communes'], queryFn: getCommunes })
  const select = useApp((s) => s.select)             // RECETTE-1 F3 — fermer la fiche ouverte par un bloc
  const selectedIdu = useApp((s) => s.selectedIdu)

  // OUTILS-S1 (Lot D) — la sélection multiple ne servait QU'au pont Courrier (retiré) : plus de cases
  // à cocher par bloc (hors DA des autres outils). Le seul geste par bloc = « Scan patrimoine → ».
  const reset = () => { setOpenId(null) }
  // RECETTE-1 (F3) — Réinitialiser : remet TOUS les filtres au défaut, ferme la fiche éventuellement
  // ouverte par un bloc. Reste dans l'outil.
  const dirty = commune !== null || surfMin > 0 || sdpMin > 0 || nMin !== 2 || inclurePublics
  const resetAll = () => {
    setCommune(null); setSurfMin(0); setSdpMin(0); setNMin(2); setInclurePublics(false)
    setOpenId(null)
    if (selectedIdu) select(null)
  }
  const q = useInfiniteQuery({
    queryKey: ['blocs', commune, surfMin, sdpMin, nMin, inclurePublics],
    queryFn: ({ pageParam }) => getBlocs(commune, surfMin, sdpMin, nMin, inclurePublics, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => { const n = pages.reduce((s, p) => s + p.items.length, 0); return n < last.total ? n : undefined },
    // RETOURS-27 (pt 5) — chargée tout de suite (plus de gate « montre »).
  })
  const items = q.data?.pages.flatMap((p) => p.items) ?? []
  const meta = q.data?.pages[0]
  const total = meta?.total ?? 0

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      {/* RECETTE-OUTILS-1 (T5) — plus de « Réinitialiser » en tête : le lien « Réinitialiser les filtres »
          vit DANS le bloc Filtres (ci-dessous), visible seulement quand un filtre diffère du défaut. */}
      {/* RETOURS-25 (pt 11) — bandeau d'intro « Les parcelles contiguës d'un même propriétaire… » retiré. */}

      {/* RETOURS-27 (pt 5) — filtres TOUJOURS déployés : 4 menus en grille 2×2 (sans chevauchement),
          puis la case « publics » et « Réinitialiser » sur UNE ligne. La liste se met à jour à chaque
          changement (pas de bouton « Voir les parcelles »). */}
      <div data-blocs-filtres className="flex flex-col gap-2">
        {/* MINI-CORRECTIONS-2 (pt 11 bis) — « Réinitialiser les filtres » remplacé par LA MÊME CROIX que
            partout ailleurs, en HAUT À DROITE du bloc de filtres, qui remet tous les filtres à leur
            valeur de départ. Visible seulement si un filtre a été modifié (`dirty`). */}
        {dirty && (
          <div className="flex justify-end">
            <button data-blocs-reset-filtres onClick={resetAll} aria-label="Réinitialiser les filtres"
              className="flex h-6 w-6 items-center justify-center rounded-md border border-line-2 text-[11px] text-txt-mut transition-colors duration-quick hover:border-mint hover:text-txt-hi">
              ✕
            </button>
          </div>
        )}
        {/* RETOURS-28 (Blocs, 9d) — 4 BOUTONS-MENUS : le libellé est DANS le bouton (option sélectionnée),
            pas d'intitulé extérieur ; grille de 2 colonnes ÉGALES (wrapClassName w-full) ; police resserrée
            + pl-1 pour que « Plancher restant : tous » tienne SANS troncature sous le chevron (pr-9). */}
        <div className="grid grid-cols-2 gap-2">
          <Select data-blocs-commune aria-label="Commune" wrapClassName="w-full" value={commune ?? ''} onChange={(e) => { setCommune(e.target.value || null); reset() }}
            className="h-8 w-full rounded-md border border-line-2 bg-surface-3 pl-2 text-[10px] text-txt focus:outline-none">
            <option value="">Toute l'île</option>
            {(communes.data ?? []).map((c) => <option key={c.commune} value={c.commune}>{c.commune}</option>)}
          </Select>
          <Select data-blocs-surf-min aria-label="Surface" wrapClassName="w-full" value={surfMin} onChange={(e) => { setSurfMin(Number(e.target.value)); reset() }}
            className="h-8 w-full rounded-md border border-line-2 bg-surface-3 pl-2 text-[10px] text-txt focus:outline-none">
            {SURFACE_MIN.map((o) => <option key={o.v} value={o.v}>Surface : {o.label}</option>)}
          </Select>
          <Select data-blocs-sdp-min aria-label="Plancher restant" wrapClassName="w-full" value={sdpMin} onChange={(e) => { setSdpMin(Number(e.target.value)); reset() }}
            className="h-8 w-full rounded-md border border-line-2 bg-surface-3 pl-2 text-[10px] text-txt focus:outline-none">
            {SDP_MIN.map((o) => <option key={o.v} value={o.v}>Plancher restant : {o.label}</option>)}
          </Select>
          <Select data-blocs-n-min aria-label="Nombre de parcelles" wrapClassName="w-full" value={nMin} onChange={(e) => { setNMin(Number(e.target.value)); reset() }}
            className="h-8 w-full rounded-md border border-line-2 bg-surface-3 pl-2 text-[10px] text-txt focus:outline-none">
            {N_MIN.map((o) => <option key={o.v} value={o.v}>{o.label} parcelles</option>)}
          </Select>
        </div>
        {/* RETOUCHES-1129 (n° 69) — la case fait partie des FILTRES : même cadre et même fond que les
            listes au-dessus, pleine largeur, sur une ligne. */}
        <div data-blocs-filtre-publics className="-mt-1 flex h-8 items-center gap-2 rounded-md border border-line-2 bg-surface-3 pl-2 pr-2 text-[10px] text-txt">
          <Case data-blocs-inclure-publics className="min-w-0 flex-1 [&>span:last-child]:truncate [&>span:last-child]:text-[10px]"
            checked={inclurePublics} onChange={(e) => { setInclurePublics(e.target.checked); reset() }}
            label="Inclure les propriétaires publics et parapublics" />
          <Tip garder tip="Communes, État, Région/Département/EPCI, établissements publics (dont EPF), SEM et bailleurs sociaux — classés par leur catégorie et leur forme juridiques (fichiers des personnes morales, DGFiP), jamais par une liste de noms. Écartés par défaut car rarement cessibles à un promoteur.">
            <span className="cursor-help rounded-full border border-line-2 px-1 text-[8px] text-txt-dim">i</span>
          </Tip>
          {/* MINI-CORRECTIONS-2 (pt 11 bis) — « Réinitialiser » retiré d'ici : remplacé par la croix en haut du bloc. */}
        </div>
      </div>

      {q.isLoading && <Squelette lignes={6} />}
      {q.isError && <ErrorState message="Liste des blocs momentanément indisponible." retry={() => q.refetch()} />}
      {meta && total === 0 && (
        // ÉTAT VIDE HONNÊTE — jamais de zéros : le périmètre est nommé.
        <p data-blocs-vide className="rounded-lg bg-surface-2 px-3 py-2 text-[11px] leading-snug text-txt-mut">
          Aucun bloc de deux parcelles ou plus
          {commune ? <> à <b className="text-txt">{commune}</b></> : ' sur l’île'}
          {surfMin ? ` (surface ≥ ${fmtInt(surfMin)} m²)` : ''}{sdpMin ? ` (résiduel ≥ ${fmtInt(sdpMin)} m²)` : ''}
          {nMin > 2 ? ` (≥ ${nMin} parcelles)` : ''}.
          {/* OUTILS-P1-1 (pt 4) — l'unité comptée est le BLOC (« blocs publics »), pas « propriétaires publics ». */}
          {!inclurePublics && meta.n_publics > 0 && (
            <> {fmtInt(meta.n_publics)} bloc{meta.n_publics > 1 ? 's' : ''} public{meta.n_publics > 1 ? 's' : ''} ou parapublic{meta.n_publics > 1 ? 's' : ''} écarté{meta.n_publics > 1 ? 's' : ''} (cochez « Inclure les propriétaires publics et parapublics » ci-dessus pour les voir).</>
          )}
          {/* OUTILS-P1-1 (pt 4) — millésime de propriété affiché même à l'état vide. */}
          {meta.maj && <> Blocs calculés le {meta.maj}.</>}
          {meta.millesime && <> Dernier millésime DGFiP chargé : {meta.millesime}.</>}
        </p>
      )}
      {meta && total > 0 && (
        <>
          {/* RETOURS-29 (Blocs) — compteur : « N blocs rattaché{total > 1 ? 's' : ''} à des personnes morales · M blocs publics
              masqués » ; la 2ᵉ partie disparaît quand « Inclure les propriétaires publics et parapublics » est coché. */}
          <div data-blocs-bandeau className="rounded-lg bg-surface-2 px-3 py-2 text-[10.5px] leading-snug text-txt-mut">
            {/* RETOUCHES-1129 (F, n° 63) — UNE ligne courte. Le nombre de blocs masqués RESTE (la case « Inclure les
                propriétaires publics et parapublics », juste au-dessus, dit lesquels : pas de redite) ; la fraîcheur
                (millésime DGFiP, date de calcul) reste visible. (n° 64) la règle de regroupement est dans le « i ». */}
            <b data-blocs-total className="tnum text-txt">{fmtInt(total)}</b> bloc{total > 1 ? 's' : ''}{commune ? ` — ${commune}` : ''}
            {!inclurePublics && meta.n_publics > 0 && (
              <span data-blocs-ecartes className="text-txt-dim"> · {fmtInt(meta.n_publics)} propriétaire{meta.n_publics > 1 ? 's' : ''} public{meta.n_publics > 1 ? 's' : ''} masqué{meta.n_publics > 1 ? 's' : ''}</span>
            )}
            {/* OUTILS-P1-1 (pt 4) — millésime de la donnée de propriété (fichiers PM DGFiP) affiché. */}
            {meta.millesime && <span data-blocs-millesime className="text-txt-dim"> · DGFiP {meta.millesime}</span>}
            {meta.maj && <span>{meta.millesime ? ', ' : ' · '}calcul du {meta.maj}</span>}
            <Tip garder tip="Un bloc = des parcelles d’une même société propriétaire (personne morale), reliées à 0,5 m ou moins, y compris par un coin. Pour chaque parcelle, l’outil retient le titulaire principal recensé par la DGFiP, et seulement s’il est propriétaire — jamais un gérant, un syndic ni un preneur à bail. Les droits des autres propriétaires (indivision) restent à vérifier.">
              <span role="button" tabIndex={0} aria-label="Comment un bloc est formé" data-blocs-regle className="ml-1 cursor-help rounded-full border border-line-2 px-1 text-[8px] text-txt-dim">i</span>
            </Tip>
          </div>

          {/* OUTILS-S1 (Lot D) — plus de « Tout sélectionner » ni de case par bloc : la sélection multiple
              ne servait qu'au Courrier (retiré). Chaque carte porte son seul geste : « Scan patrimoine → ». */}
          <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
            {items.map((it) => (
              <Carte key={it.bloc_id} it={it} ouvert={openId === it.bloc_id}
                onToggle={() => setOpenId((o) => (o === it.bloc_id ? null : it.bloc_id))} />
            ))}
          </div>
          <ListPaginationFooter shown={items.length} total={total} step={BLOCS_PAGE} onMore={() => q.fetchNextPage()}>
            {q.isFetchingNextPage && <Chargement variant="inline" delai={0} />}
          </ListPaginationFooter>
          {/* OUTILS-REFONTE-1 (9d) — ligne discrète : ce qu'un clic sur une carte ouvre. */}
          {/* RETOUCHES-1129 (F, n° 64) — règle de regroupement dans le « i » du bandeau, réécrite sur la règle
              CORRECTION-1 (propriétaire d'abord : jamais un gérant, un syndic ni un preneur). */}
        </>
      )}
      {/* OUTILS-S1 (Lot D) — pied retiré : « Détail et méthode » remonté dans le « i » de l'en-tête ;
          raccourci « Préparer les courriers » supprimé (pont Courrier + sélection multiple abandonnés). */}
    </div>
  )
}
