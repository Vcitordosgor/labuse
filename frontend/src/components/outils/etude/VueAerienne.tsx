// ETUDE-ECRAN-2 — onglet « Vue aérienne » : photo ortho IGN (le fond que la carte LABUSE utilise déjà),
// vue de DESSUS cadrée sur le terrain, avec les surcouches tirées du geojson du moteur : limite de la
// parcelle, bande des reculs, emprise du bâtiment, zone du PPR, espace boisé (s'il y en a), longueur des
// côtés, nord, échelle, légende. RIEN D'INVENTÉ : toute la géométrie vient de la réponse du moteur ;
// l'ortho est la vraie photo IGN. Carte montée seulement à l'ouverture de l'onglet (lazy).
import { useEffect, useRef } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { reglerWorkerMaplibre } from '../../map/maplibreWorker'
import { ORTHO_PROXY, ORTHO_MONDE } from '../../map/basemaps'
import type { FeatureCollection } from 'geojson'
import { bornesProjet, cotesPoints, featuresOf } from './mapEtudeUtils'

export function VueAerienne({ geojson }: { geojson: FeatureCollection }) {
  const hostRef = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)

  useEffect(() => {
    if (!hostRef.current) return
    reglerWorkerMaplibre()
    // cadrage DE DÉPART centré sur le projet (≥ 1/3 du cadre), cf. bornesProjet.
    const bb = bornesProjet(geojson) ?? [55.36, -21.26, 55.361, -21.259]
    const m = new maplibregl.Map({
      container: hostRef.current,
      style: { version: 8, glyphs: `${window.location.origin}${import.meta.env.BASE_URL}fonts/{fontstack}/{range}.pbf`,
        sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#0B0F0D' } }] },
      bounds: [[bb[0], bb[1]], [bb[2], bb[3]]], fitBoundsOptions: { padding: 70 },
      attributionControl: false, dragRotate: false, pitchWithRotate: false, maxPitch: 0, maxZoom: 20,
    })
    mapRef.current = m
    m.touchZoomRotate.disableRotation()
    m.addControl(new maplibregl.ScaleControl({ maxWidth: 120, unit: 'metric' }), 'bottom-left')
    // zoom en BAS À DROITE : le coin haut-droit est réservé à la légende (sinon les +/− recouvrent la fin
    // des libellés longs « Emprise du bâtiment »/« Zone constructible »).
    m.addControl(new maplibregl.NavigationControl({ showCompass: false, showZoom: true }), 'bottom-right')

    m.on('load', () => {
      // fond ortho IGN (Express 2025) + mosaïque monde dessous (petits zooms)
      m.addSource('ortho-monde', { type: 'raster', tiles: ORTHO_MONDE.tiles, tileSize: 256, maxzoom: 12 })
      m.addLayer({ id: 'ortho-monde', type: 'raster', source: 'ortho-monde' })
      m.addSource('ortho', { type: 'raster', tiles: [ORTHO_PROXY('express')], tileSize: 256, maxzoom: 19, attribution: '© IGN Ortho Express 2025' })
      m.addLayer({ id: 'ortho', type: 'raster', source: 'ortho' })

      // surcouches du projet, par couche (filtres sur `kind`)
      m.addSource('proj', { type: 'geojson', data: geojson as never })
      // BANDE DES RECULS : la parcelle en aplat ambre SOUS la zone constructible → l'ambre ne reste
      // visible que dans l'anneau de recul (parcelle moins zone), sans calcul de différence.
      m.addLayer({ id: 'p-recul', type: 'fill', source: 'proj', filter: ['==', ['get', 'kind'], 'parcelle'],
        paint: { 'fill-color': '#E0A94F', 'fill-opacity': 0.22 } })
      m.addLayer({ id: 'p-zone', type: 'fill', source: 'proj', filter: ['==', ['get', 'kind'], 'zone'],
        paint: { 'fill-color': '#4ADE80', 'fill-opacity': 0.25 } })
      m.addLayer({ id: 'p-ebc', type: 'fill', source: 'proj', filter: ['in', ['get', 'kind'], ['literal', ['ebc', 'espace_boise']]],
        paint: { 'fill-color': '#16A34A', 'fill-opacity': 0.35 } })
      m.addLayer({ id: 'p-ppr', type: 'fill', source: 'proj', filter: ['==', ['get', 'kind'], 'ppr_bleue'],
        paint: { 'fill-color': '#3B82F6', 'fill-opacity': 0.3 } })
      m.addLayer({ id: 'p-bat', type: 'fill', source: 'proj', filter: ['==', ['get', 'kind'], 'batiment_emprise'],
        paint: { 'fill-color': '#4ADE80', 'fill-opacity': 0.82 } })
      m.addLayer({ id: 'p-bat-l', type: 'line', source: 'proj', filter: ['==', ['get', 'kind'], 'batiment_emprise'],
        paint: { 'line-color': '#07130C', 'line-width': 1.4 } })
      m.addLayer({ id: 'p-zone-l', type: 'line', source: 'proj', filter: ['==', ['get', 'kind'], 'zone'],
        paint: { 'line-color': '#4ADE80', 'line-width': 1, 'line-dasharray': [3, 2] } })
      m.addLayer({ id: 'p-voie', type: 'line', source: 'proj', filter: ['==', ['get', 'kind'], 'voie'],
        paint: { 'line-color': '#F0A87A', 'line-width': 3, 'line-opacity': 0.9 } })
      m.addLayer({ id: 'p-parc-l', type: 'line', source: 'proj', filter: ['==', ['get', 'kind'], 'parcelle'],
        paint: { 'line-color': '#E8EFEA', 'line-width': 1.6, 'line-dasharray': [4, 2.4] } })

      // longueur des côtés (symbol-layer)
      m.addSource('cotes', { type: 'geojson', data: cotesPoints(geojson) as never })
      // côtés : décollision gérée par maplibre (text-allow-overlap false) → une cote qui en recouvrirait
      // une autre est automatiquement masquée (jamais de chevauchement). Padding pour les espacer.
      m.addLayer({ id: 'cotes', type: 'symbol', source: 'cotes',
        layout: { 'text-field': ['get', 'label'], 'text-font': ['Open Sans Regular'], 'text-size': 13, 'text-allow-overlap': false, 'text-padding': 8, 'symbol-avoid-edges': true },
        paint: { 'text-color': '#F4F7F5', 'text-halo-color': '#0A0C0B', 'text-halo-width': 1.6 } })
    })

    return () => { m.remove(); mapRef.current = null }
  }, [geojson])

  const aEbc = featuresOf(geojson, 'ebc').length > 0 || featuresOf(geojson, 'espace_boise').length > 0
  const aPpr = featuresOf(geojson, 'ppr_bleue').length > 0

  return (
    <div>
      <div className="relative">
        <div ref={hostRef} className="h-[460px] w-full overflow-hidden rounded-md border border-line-2" />
        {/* nord */}
        <div className="pointer-events-none absolute left-3 top-3 flex flex-col items-center rounded bg-bg/70 px-2 py-1 text-txt-hi">
          <span className="text-xs leading-none">N</span><span className="text-[10px] leading-none">▲</span>
        </div>
      </div>
      {/* Légende SOUS la carte (jamais tronquée, à toutes les largeurs) */}
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-txt">
        <LegItem couleur="#4ADE80" op={0.82} label="Emprise du bâtiment" />
        <LegItem couleur="#4ADE80" op={0.25} label="Zone constructible" />
        <LegItem couleur="#E0A94F" op={0.3} label="Bande des reculs" />
        {aPpr && <LegItem couleur="#3B82F6" op={0.4} label="Zone du PPR" />}
        {aEbc && <LegItem couleur="#16A34A" op={0.45} label="Espace boisé classé" />}
        <LegItem couleur="#E8EFEA" op={1} trait label="Limite de la parcelle" />
      </div>
    </div>
  )
}

function LegItem({ couleur, op, label, trait }: { couleur: string; op: number; label: string; trait?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      {trait
        ? <svg width="16" height="8" aria-hidden><line x1="0" y1="4" x2="16" y2="4" stroke={couleur} strokeWidth="1.6" strokeDasharray="4 2" /></svg>
        : <span className="inline-block h-3 w-3 rounded-sm" style={{ background: couleur, opacity: op }} />}
      {label}
    </span>
  )
}
