import { fmtDateNum } from '../../lib/format'
import { useQuery } from '@tanstack/react-query'
import * as maplibregl from 'maplibre-gl'   // MAPLIBRE-1 Lot B — v6 ESM : plus d'export par défaut
import { useEffect, useMemo, useRef, useState } from 'react'
import { reglerWorkerMaplibre } from '../map/maplibreWorker'   // MAPLIBRE-1 Lot B — worker Vite (dev + build)
import { getParcelGeojson, getParcelsGeojson, getParcellaireEpoque, parcelAt } from '../../lib/api'
import { useApp } from '../../store/useApp'
import { BASEMAP_SOURCES, basemapLabel, TEMPS_MILLESIMES, type BasemapDef } from '../map/basemaps'
import { Chip } from '../ui/Chip'
// RETOURS-15 C2 — la frise du bas (ventes/permis/propriétaire/découpe) est retirée : HistoireFrise n'est
// plus rendue par le comparateur.

const SP_BOUNDS: [number, number, number, number] = [55.21, -21.14, 55.35, -20.97]

// Comparateur générique : les deux fonds sont choisis (défaut 1950 ↔ aujourd'hui, l'usage « 1950 »).

/** Carte nue (fond sombre) — le fond de plan est posé/échangé ensuite par applyBasemap. */
function mkMap(el: HTMLDivElement) {
  reglerWorkerMaplibre()   // MAPLIBRE-1 Lot B — URL du worker AVANT la carte (dev + build)
  return new maplibregl.Map({
    container: el,
    style: {
      version: 8, sources: {},
      layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#060A08' } }],
    },
    bounds: SP_BOUNDS, fitBoundsOptions: { padding: 40 }, attributionControl: false,
  })
}

/** Pose/échange le fond de plan SUR PLACE (même instance → caméra, synchro et parcelles préservées).
 *  Le raster 'bm' est réinséré SOUS la couche parcelles 'p' pour que le contour reste au-dessus. */
function applyBasemap(m: maplibregl.Map, def: BasemapDef) {
  const add = () => {
    if (m.getLayer('bm')) m.removeLayer('bm')
    if (m.getSource('bm')) m.removeSource('bm')
    m.addSource('bm', { type: 'raster', tiles: def.tiles, tileSize: 256, attribution: def.attribution, maxzoom: def.maxzoom ?? 19 })
    // RETOURS-15 C2 — le raster ortho reste SOUS le parcellaire (contours au-dessus), puis sous 'p'.
    const below = m.getLayer('parcellaire') ? 'parcellaire' : m.getLayer('p') ? 'p' : undefined
    m.addLayer({ id: 'bm', type: 'raster', source: 'bm' }, below)
  }
  if (m.getLayer('parcellaire')) add()
  else m.once('load', add)
  return () => { m.off('load', add) }
}

function muteTileErrors(m: maplibregl.Map) {
  m.on('error', (e) => {
    const msg = String(e.error?.message ?? '')   // MAPLIBRE-1 Lot B — v6 type l'event error (ErrorLike)
    if (/AJAXError|40[04]/.test(msg)) return
    console.error(e.error ?? e)
  })
}

/** M08 / point 24 — comparateur SWIPE de fonds de plan : deux cartes superposées, celle de droite
 *  rognée par la poignée (clip-path). Caméras synchronisées dans les deux sens (garde anti-boucle).
 *  Défaut = 1950 ↔ aujourd'hui (l'usage historique « 1950 ») ; les deux fonds sont maintenant
 *  librement choisis. Parcelles promues affichées des deux côtés. */
export function TimeMachine({ center }: { center?: [number, number] | null }) {
  const leftRef = useRef<HTMLDivElement>(null)
  const rightRef = useRef<HTMLDivElement>(null)
  const maps = useRef<[maplibregl.Map, maplibregl.Map] | null>(null)
  const [split, setSplit] = useState(50)
  // M15 D1 : les DEUX fonds sont pilotés depuis le BANDEAU GAUCHE (M08) via le store — plus de
  // barre de contrôle en surimpression sur la carte. Seule la poignée de glissement reste sur la carte.
  const leftKey = useApp((s) => s.cmpLeft)
  const rightKey = useApp((s) => s.cmpRight)
  // COCORICO-2 (lot D) — le fond ancien ne dépasse JAMAIS son zoom natif : le comparateur s'ouvre au
  // plus petit `maxzoom` des deux fonds choisis (plafonné à 17), au lieu de forcer 17 et de sur-zoomer
  // (le fond 1950-1965 s'arrête à z15 → ouverture à z15, net ; les vues récentes gardent 17).
  const openZoom = useMemo(() => Math.min(17,
    BASEMAP_SOURCES[leftKey]?.maxzoom ?? 17, BASEMAP_SOURCES[rightKey]?.maxzoom ?? 17), [leftKey, rightKey])
  // TEMPS (refonte) — la parcelle DÉSIGNÉE (M08), épinglée sur LES DEUX fonds (contour mint appuyé),
  // pour ne jamais la perdre en glissant la poignée. Son contour ignore le filtre de statut de 'p'.
  const pinIdu = useApp((s) => s.tempsPinIdu)
  const viewport = useRef<HTMLDivElement>(null)
  const commune = useApp((s) => s.commune)
  const labelMarkers = useRef<maplibregl.Marker[]>([])
  // RECETTE-9 T6 — le contour BLANC (W13) ne s'affichait JAMAIS depuis la fiche : la source `cible`
  // restait à 0 feature (prouvé : geojson 200, source présente, mais setData jamais appliqué). Cause :
  // course entre la (re)création des cartes en StrictMode et l'effet qui pose la géométrie — quand la
  // donnée arrive avant que la source de la NOUVELLE carte soit ajoutée, le `setData` tombe dans le vide
  // et rien ne le rejoue. On garde la FC voulue dans un ref, réappliquée À LA FOIS quand la donnée
  // change ET quand une carte (re)charge et (re)crée la source — plus de course possible.
  const cibleFC = useRef<{ type: 'FeatureCollection'; features: unknown[] }>({ type: 'FeatureCollection', features: [] })
  // REMONTER-TEMPS-2 Lot B — « Parcellaire de l'époque » (off par défaut) : superpose sur la vue AVANT
  // le contour de la parcelle MÈRE d'origine (cadastre_historique, parcelles disparues). Disponible
  // pour les millésimes cadastraux compris dans la période du fond ancien. Cadastre plein
  // écran NON servi (choix RT-2 : version minimale — l'ancien contour de CETTE parcelle, sinon message).
  const [cadastreOn, setCadastreOn] = useState(false)
  const periode = TEMPS_MILLESIMES.find((m) => m.key === leftKey)?.periode
  const cadastreDispo = !!periode && periode[1] >= 2008
  const cadEpoque = useQuery({
    queryKey: ['cad-epoque', pinIdu],
    queryFn: () => getParcellaireEpoque(pinIdu!),
    enabled: !!pinIdu && cadastreOn && cadastreDispo, retry: false,
  })
  const archives = useMemo(() => {
    if (!cadastreOn || !periode || !pinIdu) return []
    return (cadEpoque.data?.features ?? []).filter(({ properties }) => {
      const an = Number(properties.millesime?.slice(0, 4))
      return an >= periode[0] && an <= periode[1]
    })
  }, [cadastreOn, periode, pinIdu, cadEpoque.data])
  const cadFC = useRef<{ type: 'FeatureCollection'; features: unknown[] }>({ type: 'FeatureCollection', features: [] })
  // mode île : pas de GeoJSON (431k features) — le comparateur reste utilisable sans la
  // surcouche parcelles (l'ortho historique est l'objet de l'outil)
  const geo = useQuery({ queryKey: ['geojson', commune], queryFn: getParcelsGeojson, enabled: commune != null })
  // O2-4 (OUTILS-2) — géométrie de LA parcelle désignée, chargée SEULE (indépendante de la commune) :
  // c'est elle qui garantit le contour sur les deux volets même en mode île (l'ancienne épingle
  // dépendait du GeoJSON commune, jamais chargé sans commune → parcelle invisible, tout l'objet raté).
  const communeFC = useRef(geo.data)
  const cible = useQuery({ queryKey: ['temps-cible', pinIdu], queryFn: () => getParcelGeojson(pinIdu!), enabled: !!pinIdu, retry: false })

  useEffect(() => {
    if (!leftRef.current || !rightRef.current || maps.current) return
    const past = mkMap(leftRef.current)
    const now = mkMap(rightRef.current)
    maps.current = [past, now]
    muteTileErrors(past)
    muteTileErrors(now)
    ;(window as unknown as Record<string, unknown>).__labuse_tm = { past, now } // hook QA (synchro)
    let lock = false
    const sync = (src: maplibregl.Map, dst: maplibregl.Map) => () => {
      if (lock) return
      lock = true
      dst.jumpTo({ center: src.getCenter(), zoom: src.getZoom(), bearing: src.getBearing(), pitch: src.getPitch() })
      lock = false
    }
    past.on('move', sync(past, now))
    now.on('move', sync(now, past))
    // M82 (refonte) — CLIC CARTE = désigner la parcelle : parcelAt(point)→idu→parcelPrefill (motif
    // M-ENTREE, pas un nouveau mécanisme). Le bandeau M08 consomme parcelPrefill et recentre.
    let pick = 0
    const onPick = (e: maplibregl.MapMouseEvent) => {
      const request = ++pick
      parcelAt(e.lngLat.lng, e.lngLat.lat).then((r) => { if (request === pick && r.idu) useApp.getState().setParcelPrefill(r.idu) }).catch(() => {})
    }
    past.on('click', onPick); now.on('click', onPick)
    const addParcels = (m: maplibregl.Map) => m.on('load', () => {
      // RETOURS-15 C2 — LE PARCELLAIRE ET SES CONTOURS comme dans la vue Ortho de l'accueil : mêmes
      // tuiles vectorielles (`parcels-ile`, /map/tiles), même contour discret sur l'ortho. Rendu sous
      // le contour blanc de la parcelle étudiée. Fonctionne sans commune (tuiles île, pas de GeoJSON).
      m.addSource('parcels-ile', { type: 'vector', minzoom: 9, maxzoom: 15,
        tiles: [`${window.location.origin}/map/tiles/{z}/{x}/{y}.pbf`] })
      m.addLayer({ id: 'parcellaire', type: 'line', source: 'parcels-ile', 'source-layer': 'parcels',
        paint: { 'line-color': '#ECF5EF', 'line-width': 0.5, 'line-opacity': 0.4 } })
      m.addSource('p', { type: 'geojson', data: (communeFC.current ?? { type: 'FeatureCollection', features: [] }) as never })
      m.addLayer({ id: 'p', type: 'line', source: 'p',
        filter: ['in', ['get', 'status'], ['literal', ['chaude', 'a_surveiller', 'a_creuser']]],
        paint: { 'line-color': '#5CE6A1', 'line-width': 1 } })
      // O2-4 — CONTOUR de la parcelle désignée : source DÉDIÉE `cible` (une seule feature, chargée par
      // IDU), indépendante du GeoJSON commune. Casing sombre (halo léger, lisible sur l'ortho claire de
      // 1950) + trait BLANC appuyé.
      // RECETTE-8 W13 (B5) — le contour de la parcelle est BLANC (#ECF5EF), pas vert : sur les deux
      // fonds d'époque (ortho claire ancienne ET récente), un trait blanc à casing sombre reste
      // lisible des DEUX côtés du curseur, là où le vert se noyait dans la végétation. Il est tracé
      // une fois sur la carte partagée → présent sur les deux volets du swipe.
      m.addSource('cible', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } as never })
      m.addLayer({ id: 'cible-casing', type: 'line', source: 'cible',
        paint: { 'line-color': '#06110B', 'line-width': 5, 'line-opacity': 0.85, 'line-blur': 0.5 } })
      m.addLayer({ id: 'cible', type: 'line', source: 'cible',
        paint: { 'line-color': '#ECF5EF', 'line-width': 2.5 } })
      // RECETTE-9 T6 — dès que la source existe (y compris après un remount StrictMode), on lui pose la
      // géométrie DÉJÀ connue (ref) : le contour survit à la course donnée↔carte.
      ;(m.getSource('cible') as maplibregl.GeoJSONSource | undefined)?.setData(cibleFC.current as never)
      // Lot B — parcellaire d'époque (contour de la mère d'origine) : trait AMBRE fin en tirets, sous
      // le contour blanc de la parcelle courante. Vide tant que le chip est off ; posé depuis un ref
      // (même parade à la course donnée↔carte que `cible`). Tracé sur les deux volets ; ne porte de
      // donnée que sur le volet AVANT (setData ciblé), pour rester « sur la vue avant ».
      m.addSource('cad-epoque', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } as never })
      m.addLayer({ id: 'cad-epoque', type: 'line', source: 'cad-epoque',
        paint: { 'line-color': '#E0A94F', 'line-width': 1.4, 'line-dasharray': [3, 2], 'line-opacity': 0.9 } },
        m.getLayer('cible-casing') ? 'cible-casing' : undefined)
      if (m === past) (m.getSource('cad-epoque') as maplibregl.GeoJSONSource | undefined)?.setData(cadFC.current as never)
    })
    addParcels(past); addParcels(now)
    if (center) { past.jumpTo({ center, zoom: openZoom }) }
    return () => { pick++; past.remove(); now.remove(); maps.current = null }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // M82 (refonte) — recentrer sur la parcelle désignée après le montage (le bandeau M08 pose flyTo
  // → center change ; l'init ne s'exécute qu'une fois). jumpTo l'une → la synchro recadre l'autre.
  useEffect(() => {
    if (!center) return
    for (const m of maps.current ?? []) m.jumpTo({ center, zoom: openZoom })
  }, [center, openZoom])
  // COCORICO-2 (lot D) — si le fond choisi change pour un fond à maxzoom plus bas (ex. passage à 1950),
  // on ramène la vue à son zoom natif pour ne jamais sur-zoomer (on ne force pas le zoom-in à l'inverse).
  useEffect(() => {
    for (const m of maps.current ?? []) if (m.getZoom() > openZoom) m.jumpTo({ center: m.getCenter(), zoom: openZoom })
  }, [openZoom])

  // Fond de gauche / de droite : posés au montage, ré-échangés sur place si le choix change.
  useEffect(() => {
    const m = maps.current?.[0]
    if (m && BASEMAP_SOURCES[leftKey]) return applyBasemap(m, BASEMAP_SOURCES[leftKey])
  }, [leftKey])
  useEffect(() => {
    const m = maps.current?.[1]
    if (m && BASEMAP_SOURCES[rightKey]) return applyBasemap(m, BASEMAP_SOURCES[rightKey])
  }, [rightKey])

  useEffect(() => {
    communeFC.current = geo.data
    for (const m of maps.current ?? []) {
      const source = m.getSource('p') as maplibregl.GeoJSONSource | undefined
      source?.setData((geo.data ?? { type: 'FeatureCollection', features: [] }) as never)
    }
  }, [geo.data])

  // O2-4 — pose la géométrie de la parcelle désignée sur les DEUX volets (source `cible`), recentre la
  // vue dessus, et place une étiquette IDU (Marker HTML) qui traverse la poignée du comparateur. Vidée
  // proprement quand la parcelle change ou disparaît.
  useEffect(() => {
    const feat = cible.data
    const fc = { type: 'FeatureCollection' as const, features: feat ? [feat] : [] }
    cibleFC.current = fc          // RECETTE-9 T6 — mémorise la FC pour la (re)pose au (re)chargement des cartes
    for (const m of maps.current ?? []) {
      // applique si la source existe DÉJÀ ; sinon la pose se fera à l'ajout de la source (load handler,
      // qui lit `cibleFC.current`). Plus de `once('load')` qui manque le train quand load a déjà eu lieu.
      ;(m.getSource('cible') as maplibregl.GeoJSONSource | undefined)?.setData(fc as never)
    }
    // étiquette IDU — un seul Marker (sur le volet gauche, plein écran) : les deux cartes partageant la
    // même caméra, sa position écran vaut pour les deux. Le contour, lui, est tracé sur chaque volet.
    labelMarkers.current.forEach((mk) => mk.remove())
    labelMarkers.current = []
    const past = maps.current?.[0]
    if (feat && past) {
      const el = document.createElement('div')
      el.setAttribute('data-temps-idu', pinIdu ?? '')
      el.textContent = pinIdu ?? ''
      // COCORICO-2 (lot D) — z-index 20 (> poignée z-10) : l'étiquette IDU passe AU-DESSUS de la poignée du volet.
      el.style.cssText = 'font:600 10px ui-monospace,Menlo,monospace;color:#4ADE80;background:rgba(6,17,11,.82);'
        + 'padding:2px 7px;border-radius:5px;letter-spacing:.06em;white-space:nowrap;pointer-events:none;z-index:20;transform:translateY(-8px)'
      // RETOURS-11 C9 (03/09) — l'étiquette IDU se pose AU-DESSUS DU CONTOUR (bord haut de la parcelle),
      // jamais dessus : ancre = [centroïde en X, latitude MAX de la géométrie en Y], ancrée par le bas.
      const centroid = feat.centroid as [number, number]
      let maxLat = -Infinity
      const walk = (a: unknown): void => {
        if (Array.isArray(a) && typeof a[0] === 'number') { if ((a[1] as number) > maxLat) maxLat = a[1] as number }
        else if (Array.isArray(a)) a.forEach(walk)
      }
      walk((feat.geometry as { coordinates?: unknown })?.coordinates ?? [])
      const ancre: [number, number] = Number.isFinite(maxLat) ? [centroid[0], maxLat] : centroid
      const mk = new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat(ancre).addTo(past)
      labelMarkers.current.push(mk)
    }
    if (feat) for (const m of maps.current ?? []) m.jumpTo({ center: feat.centroid as [number, number], zoom: openZoom })
  }, [cible.data, pinIdu, openZoom])

  // Lot B — pose le parcellaire d'époque (mère d'origine) sur le volet AVANT (carte gauche) uniquement,
  // et l'efface dès que le chip retombe / la période change / la parcelle change. Le contour
  // n'est JAMAIS inventé : si la mère n'est pas captée, la FC reste vide (le message le dit à côté).
  useEffect(() => {
    const past = maps.current?.[0]
    const fc = { type: 'FeatureCollection' as const, features: archives }
    cadFC.current = fc
    ;(past?.getSource('cad-epoque') as maplibregl.GeoJSONSource | undefined)?.setData(fc as never)
  }, [archives])

  return (
    // OUTILS-MUSCLER-2 C1 — le comparateur (inchangé : mêmes curseurs, mêmes libellés) prend la
    // hauteur restante ; la FRISE DES FAITS se pose DESSOUS quand une parcelle est désignée.
    <div className="flex min-w-0 flex-1 flex-col">
    <div
      className="relative min-w-0 flex-1 select-none"
      ref={viewport}
    >
      {/* maplibre-gl.css (`.maplibregl-map{position:relative}`, chargée APRÈS l'app via le lazy-load
          M-V) écrase la classe Tailwind `.absolute` posée sur ces conteneurs → les deux cartes
          retombaient en FLUX NORMAL (empilées verticalement : « now » poussée hors écran sous
          « past »), si bien qu'on ne voyait QUE le fond de gauche (1950) sur toute la largeur — le
          comparateur montrait la MÊME image des deux côtés (bug M137). Correctif : `position`
          + `inset` en STYLE INLINE (spécificité > règle de classe) → les cartes se superposent
          bien, celle de droite rognée par la poignée. `h-full w-full` gardé pour la hauteur. */}
      <div ref={leftRef} className="h-full w-full" style={{ position: 'absolute', inset: 0 }} />
      <div ref={rightRef} className="h-full w-full" style={{ position: 'absolute', inset: 0, clipPath: `inset(0 0 0 ${split}%)` }} />
      {/* M15 D1 : la barre de contrôle « Comparer » (choix des deux fonds + Quitter) a été
          DÉPLACÉE dans le bandeau gauche (M08, ModulePanel). Seule la poignée reste sur la carte. */}
      {/* poignée */}
      <div className="absolute inset-y-0 z-10 w-[2px] bg-mint" style={{ left: `${split}%` }}>
        <button
          role="slider" aria-valuemin={8} aria-valuemax={92} aria-valuenow={Math.round(split)}
          aria-valuetext={`${Math.round(split)} % de la vue ancienne`}
          onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
          onPointerMove={(e) => {
            if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
            const rect = viewport.current?.getBoundingClientRect()
            if (rect?.width) setSplit(Math.max(8, Math.min(92, 100 * (e.clientX - rect.left) / rect.width)))
          }}
          onKeyDown={(e) => {
            const positions: Record<string, number> = { ArrowLeft: split - 2, ArrowRight: split + 2, Home: 8, End: 92 }
            if (!(e.key in positions)) return
            e.preventDefault()
            setSplit(Math.max(8, Math.min(92, positions[e.key])))
          }}
          className="absolute left-1/2 top-1/2 flex h-10 w-10 -translate-x-1/2 -translate-y-1/2 touch-none cursor-ew-resize items-center justify-center rounded-full border border-mint bg-[#0F1A14] text-mint"
          aria-label="Glisser pour comparer"
        >
          <span aria-hidden="true">⇔</span>
        </button>
      </div>
      <span className="absolute bottom-3 left-3 rounded-full border border-line-2 bg-surface-2 px-3 py-1 font-mono text-[11px] text-txt">{basemapLabel(leftKey)}</span>
      <span className="absolute bottom-3 right-3 rounded-full border border-line-2 bg-surface-2 px-3 py-1 font-mono text-[11px] text-txt">{basemapLabel(rightKey)}</span>
      {/* RECETTE-OUTILS-1 (point 24) — l'encart « Zones noires » (en haut à gauche de la carte) est retiré. */}
      {/* Lot B — chip « Parcellaire de l'époque » (haut-droite ; la légende des zones noires est à
          gauche). Off par défaut, grisé quand la période « avant » est < 2017. Millésime et état
          (contour trouvé / pas de parcellaire) dits sous le chip. Survol = rien (règle DA). */}
      {pinIdu && (
        <div className="absolute left-3 top-3 z-10 flex max-w-[17rem] flex-col items-start gap-1">
          <Chip data-temps-cadastre ton="ambre" on={cadastreOn && cadastreDispo} disabled={!cadastreDispo}
            onClick={() => setCadastreOn((v) => !v)}>Parcellaire de l'époque</Chip>
          {cadastreOn && cadastreDispo && cadEpoque.isLoading && <span role="status" className="rounded bg-surface-2 px-2 text-xs">Recherche du contour archivé…</span>}
          {cadastreOn && cadastreDispo && cadEpoque.isError && <button onClick={() => void cadEpoque.refetch()} className="rounded bg-surface-2 px-2 text-xs">Archives indisponibles · Réessayer</button>}
          {!cadastreDispo && (
            <span className="rounded bg-surface-2/95 px-2 py-0.5 text-left text-[9.5px] leading-snug text-txt-dim">
              Les archives cadastrales commencent en 2008.
            </span>
          )}
          {cadastreOn && cadastreDispo && archives.length > 0 && (
            <span data-temps-cadastre-mil className="rounded bg-surface-2/95 px-2 py-0.5 text-left text-[9.5px] leading-snug text-amber">
              Contour d’origine en ambre · archive du {Array.from(new Set(archives.map((f) => f.properties.millesime))).sort().map(fmtDateNum).join(' · ')}
            </span>
          )}
          {cadastreOn && cadastreDispo && cadEpoque.isSuccess && archives.length === 0 && (
            <span data-temps-cadastre-vide className="rounded bg-surface-2/95 px-2 py-0.5 text-left text-[9.5px] leading-snug text-txt-mut">
              Aucun contour d’origine archivé pour cette parcelle sur la période choisie.
            </span>
          )}
        </div>
      )}
    </div>
    </div>
  )
}
