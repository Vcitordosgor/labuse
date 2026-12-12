import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import * as maplibregl from 'maplibre-gl'
import type { MultiPolygon, Polygon } from 'geojson'
import { getParcelGeojson, type Estimer3Rapport } from '../../lib/api'
import type { Fiche } from '../../lib/types'
import { fmtDec, fmtM2 } from '../../lib/format'
import { reglerWorkerMaplibre } from '../map/maplibreWorker'
import { BASEMAP_SOURCES } from '../map/basemaps'

function PlanParcelle({ geometrie, zonage }: { geometrie: Polygon | MultiPolygon; zonage: boolean }) {
  const conteneur = useRef<HTMLDivElement>(null)
  const [erreur, setErreur] = useState(false)
  useEffect(() => {
    if (!conteneur.current) return
    const limites = new maplibregl.LngLatBounds()
    const polygones = geometrie.type === 'Polygon' ? [geometrie.coordinates] : geometrie.coordinates
    for (const polygone of polygones) {
      for (const [lon, lat] of polygone[0] ?? []) limites.extend([lon, lat])
    }
    if (limites.isEmpty()) { setErreur(true); return }
    const ortho = BASEMAP_SOURCES['bm-ortho-now']
    let carte: maplibregl.Map
    try {
      reglerWorkerMaplibre()
      carte = new maplibregl.Map({
        container: conteneur.current, interactive: false, attributionControl: false,
        bounds: limites, fitBoundsOptions: { padding: 22, maxZoom: 19 },
        style: { version: 8, sources: {
          parcelle: { type: 'geojson', data: geometrie },
          ortho: { type: 'raster', tiles: ortho.tiles, tileSize: 256, maxzoom: ortho.maxzoom },
          zones: { type: 'vector', tiles: [window.location.origin + '/map/tiles/plu_gpu_zone/{z}/{x}/{y}.pbf'], maxzoom: 16 },
        }, layers: [
          { id: 'fond', type: 'raster', source: 'ortho' },
          ...(zonage ? [
            { id: 'zones', source: 'zones', 'source-layer': 'plu_gpu_zone', type: 'fill' as const, paint: { 'fill-color': ['match', ['get', 'subtype'], 'U', '#5CE6A1', 'N', '#488749', 'AU', '#e3b454', '#8a6b3f'] as maplibregl.ExpressionSpecification, 'fill-opacity': 0.53 } },
            { id: 'limites', source: 'zones', 'source-layer': 'plu_gpu_zone', type: 'line' as const, paint: { 'line-color': '#f6edce', 'line-width': 1.5 } },
          ] : []),
          { id: 'contour-noir', type: 'line', source: 'parcelle', paint: { 'line-color': '#15332b', 'line-width': 5 } },
          { id: 'contour', type: 'line', source: 'parcelle', paint: { 'line-color': '#76ffc2', 'line-width': 2.5 } },
        ] },
      })
    } catch { setErreur(true); return }
    carte.on('error', () => setErreur(true))
    const ajuster = new ResizeObserver(() => { carte.resize(); carte.fitBounds(limites, { padding: 22, maxZoom: 19, animate: false }) })
    ajuster.observe(conteneur.current)
    return () => { ajuster.disconnect(); carte.remove() }
  }, [geometrie, zonage])
  return <div className="relative">
    <div ref={conteneur} className="h-44 w-full bg-surface-3" role="img" aria-label={zonage ? 'Zonage PLU et contour cadastral sur la vue aérienne' : 'Orthophoto et contour de la parcelle'} />
    {erreur && <p className="absolute inset-x-0 bottom-0 bg-surface-2 p-2 text-xs text-txt-dim">Fond cartographique indisponible ou incomplet.</p>}
  </div>
}

export function ParcelleEstimation({ rapport, fiche: f }: { rapport: Estimer3Rapport; fiche?: Fiche }) {
  const { idu, mesures, type_bien } = rapport
  const contour = useQuery({ queryKey: ['estimer-contour', idu], queryFn: () => getParcelGeojson(idu) })
  const [zonage, changer] = useState(false)
  const geom = contour.data?.geometry as Polygon | MultiPolygon | undefined
  const zones = f?.reglement_plu?.zones ?? []
  const restant = f?.potentiel_a_batir?.sdp_restante_m2
  return <section className="overflow-hidden rounded-lg border border-line-2 bg-surface-2 text-xs text-txt-dim">
    <div className="flex items-center justify-between gap-2 p-3">
      <h3 className="font-semibold text-txt-hi">Parcelle {idu.slice(-6, -4)} {idu.slice(-4)}</h3>
      <button className="rounded border border-mint/30 px-2 py-1 text-mint" aria-pressed={zonage} onClick={() => changer(!zonage)}>{zonage ? 'Voir l’orthophoto' : 'Voir le zonage'}</button>
    </div>
    {geom && (geom.type === 'Polygon' || geom.type === 'MultiPolygon')
      ? <PlanParcelle key={String(zonage)} geometrie={geom} zonage={zonage} />
      : <p className="px-3 py-5">{contour.isPending ? 'Chargement du plan…' : 'Contour cadastral indisponible.'}</p>}
    <p className="px-3 pt-1 text-[10px] text-txt-mut">{zonage ? 'Zonage · Géoportail de l’urbanisme · ' : ''}Orthophoto © IGN · Cadastre DGFiP</p>
    <dl className="space-y-2 p-3">
      <div className="flex justify-between gap-2"><dt>{f?.contenance_m2 != null ? 'Contenance cadastrale' : 'Surface du terrain'}</dt><dd className="font-semibold text-txt-hi">{fmtM2(f?.contenance_m2 ?? mesures.terrain_m2)}</dd></div>
      <div className="flex justify-between gap-2"><dt>Zone PLU</dt><dd className="text-right font-semibold text-txt-hi">{zones.length ? zones.map(z => z.zone + (zones.length > 1 && z.part != null ? ' (' + fmtDec(z.part * 100, 1) + ' %)' : '')).join(' · ') : mesures.zone ?? 'À vérifier'}</dd></div>
      {type_bien !== 'appartement' && restant != null && <div className="flex justify-between gap-2"><dt>Plancher restant estimé</dt><dd className="font-semibold text-txt-hi">{fmtM2(restant)}</dd></div>}
    </dl>
    {type_bien !== 'appartement' && restant != null && <p className="px-3 pb-3 text-[11px] text-txt-mut">{type_bien === 'maison' ? 'Scénario à bâti conservé. ' : ''}L’implantation du projet reste à vérifier.</p>}
  </section>
}
