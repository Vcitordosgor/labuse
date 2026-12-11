// ETUDE-ECRAN-2 — onglet « Dans la ville » : vue 3D (bâtiments). Les bâtiments VOISINS viennent de la MÊME
// source que le mode « Relief + bâtiments » de la carte (`/map/batiments.geojson`, IGN BD TOPO), en volumes
// GRIS à leur hauteur réelle. Le BÂTI EXISTANT des parcelles de l'étude (que l'Étude suppose démoli) n'est
// PAS dessiné en volume : il est tracé en simple contour pointillé au sol, et dit sous la vue. Le PROJET est
// extrudé niveau par niveau (hauteur du moteur) en volume vert, posé sur sa parcelle. La vue de départ
// regarde le projet depuis la RUE (côté le moins masqué) et cadre large (rue + une rangée de voisins).
// Fond = ortho IGN (photo, SANS texte → pas de numéros à l'envers quand on tourne). TERRAIN REPRÉSENTÉ À
// PLAT (maplibre n'empile pas proprement des volumes sur une pente). RIEN D'INVENTÉ : pas d'arbres, de
// façades, de textures. Carte montée seulement à l'ouverture de l'onglet.
import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { reglerWorkerMaplibre } from '../../map/maplibreWorker'
import { ORTHO_PROXY, ORTHO_MONDE } from '../../map/basemaps'
import { getBatiments } from '../../../lib/api'
import type { FeatureCollection, Feature } from 'geojson'
import { bornes, bearingVoieVersProjet, featuresOf, separerBati } from './mapEtudeUtils'

// Projet extrudé NIVEAU PAR NIVEAU : une copie de l'emprise par niveau, base = L×h, sommet = (L+1)×h.
// Teintes alternées de vert de marque pour détacher les étages. Hauteur = niveaux × hauteur d'étage (moteur).
function projetParNiveau(geojson: FeatureCollection, niveaux: number, h: number): FeatureCollection {
  const feats: Feature[] = []
  const emprises = featuresOf(geojson, 'batiment_emprise')
  for (let L = 0; L < Math.max(1, niveaux); L++) {
    for (const e of emprises) {
      feats.push({ type: 'Feature', geometry: e.geometry,
        properties: { base: L * h, top: (L + 1) * h, col: L % 2 === 0 ? '#4ADE80' : '#38C06B' } })
    }
  }
  return { type: 'FeatureCollection', features: feats }
}

export function VueVille({ geojson, niveaux, hauteurEtageM }: { geojson: FeatureCollection; niveaux: number; hauteurEtageM: number }) {
  const hostRef = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const [batiDemoli, setBatiDemoli] = useState(false)

  useEffect(() => {
    if (!hostRef.current) return
    reglerWorkerMaplibre()
    // CADRAGE DE DÉPART centré sur le projet (emprise du bâtiment, sinon la parcelle). Zoom calculé sur la
    // TAILLE RÉELLE du projet (mètres) pour viser ~1/4 à 1/3 de la largeur du cadre QUELLE QUE SOIT la taille
    // du projet → on voit toujours la rue et une rangée de voisins tout autour.
    const pb = bornes(geojson, ['batiment_emprise']) ?? bornes(geojson) ?? [55.36, -21.26, 55.361, -21.259]
    const cx = (pb[0] + pb[2]) / 2, cy = (pb[1] + pb[3]) / 2
    const cosf = Math.cos((cy * Math.PI) / 180)
    const largeurM = Math.max((pb[2] - pb[0]) * 111320 * cosf, (pb[3] - pb[1]) * 110540, 10)
    const Wpx = hostRef.current.clientWidth || 700
    // La hauteur bâtie élargit la silhouette à l'écran : un R+3 paraît ~2× plus large qu'un R+1 à emprise
    // égale. On vise donc une EMPRISE AU SOL d'autant plus petite que le projet est haut (≈ 0,58 / niveaux),
    // pour que le VOLUME occupe ~1/4 à 1/3 de la largeur dans tous les cas. Bornée (R+0 très bas / très haut).
    const CIBLE = Math.max(0.1, Math.min(0.5, 0.58 / Math.max(1, niveaux)))
    const zBrut = Math.log2((CIBLE * Wpx * 156543.03 * cosf) / largeurM)
    const zoom = Math.max(15.5, Math.min(20, zBrut))
    // ANGLE DE DÉPART : on regarde depuis la rue (voie au premier plan) → projet le moins masqué par les
    // voisins. Sans voie connue, défaut de trois quarts.
    const bearing = bearingVoieVersProjet(geojson) ?? -24
    const m = new maplibregl.Map({
      container: hostRef.current,
      style: { version: 8, glyphs: `${window.location.origin}${import.meta.env.BASE_URL}fonts/{fontstack}/{range}.pbf`,
        sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#0B0F0D' } }] },
      center: [cx, cy], zoom, pitch: 45, bearing,
      attributionControl: false, maxPitch: 68, maxZoom: 20,
    })
    mapRef.current = m

    m.on('load', () => {
      // FOND = ortho IGN (photo, aucun texte → pas de numéros de rue à l'envers quand on tourne). SOL PLAT.
      m.addSource('ortho-monde', { type: 'raster', tiles: ORTHO_MONDE.tiles, tileSize: 256, maxzoom: 12 })
      m.addLayer({ id: 'ortho-monde', type: 'raster', source: 'ortho-monde' })
      m.addSource('ortho', { type: 'raster', tiles: [ORTHO_PROXY('express')], tileSize: 256, maxzoom: 19, attribution: '© IGN Ortho Express 2025' })
      m.addLayer({ id: 'ortho', type: 'raster', source: 'ortho' })

      // BÂTIMENTS VOISINS (IGN BD TOPO) — GRIS NEUTRE (aucune teinte verte) ; hauteur réelle `h` ; sans
      // hauteur → height 0 (à plat). Le bâti existant DES parcelles de l'étude est retiré de cette couche.
      m.addSource('voisins', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } as never })
      m.addLayer({ id: 'voisins', type: 'fill-extrusion', source: 'voisins',
        paint: { 'fill-extrusion-color': '#A6A9AC', 'fill-extrusion-height': ['coalesce', ['get', 'h'], 0], 'fill-extrusion-base': 0, 'fill-extrusion-opacity': 0.9 } })

      // BÂTI EXISTANT de la parcelle (supposé démoli) — simple empreinte au sol : aplat discret + contour
      // pointillé. PAS de volume (il n'existera plus).
      m.addSource('demoli', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } as never })
      m.addLayer({ id: 'demoli-fill', type: 'fill', source: 'demoli', paint: { 'fill-color': '#0A0C0B', 'fill-opacity': 0.14 } })
      m.addLayer({ id: 'demoli-l', type: 'line', source: 'demoli', paint: { 'line-color': '#F4F7F5', 'line-width': 1.4, 'line-dasharray': [2, 2] } })

      // parcelle + voies du moteur (au sol)
      m.addSource('proj2d', { type: 'geojson', data: geojson as never })
      m.addLayer({ id: 'proj-parc', type: 'line', source: 'proj2d', filter: ['==', ['get', 'kind'], 'parcelle'],
        paint: { 'line-color': '#E8EFEA', 'line-width': 2, 'line-dasharray': [3, 2] } })
      m.addLayer({ id: 'proj-voie', type: 'line', source: 'proj2d', filter: ['==', ['get', 'kind'], 'voie'],
        paint: { 'line-color': '#F0A87A', 'line-width': 3 } })

      // PROJET extrudé niveau par niveau (volume coloré), base 0 (sol plat)
      m.addSource('projet', { type: 'geojson', data: projetParNiveau(geojson, niveaux, hauteurEtageM) as never })
      m.addLayer({ id: 'projet', type: 'fill-extrusion', source: 'projet',
        paint: { 'fill-extrusion-color': ['get', 'col'], 'fill-extrusion-height': ['get', 'top'], 'fill-extrusion-base': ['get', 'base'], 'fill-extrusion-opacity': 0.96 } })

      // bâtiments chargés par BBOX, à l'ouverture, puis séparés voisins / bâti de la parcelle.
      const marge = 0.0016
      getBatiments([pb[0] - marge, pb[1] - marge, pb[2] + marge, pb[3] + marge])
        .then((fc) => {
          if (mapRef.current !== m) return
          const { surParcelle, voisins } = separerBati(fc as FeatureCollection, geojson)
          ;(m.getSource('voisins') as maplibregl.GeoJSONSource | undefined)?.setData(voisins as never)
          ;(m.getSource('demoli') as maplibregl.GeoJSONSource | undefined)?.setData(surParcelle as never)
          setBatiDemoli(surParcelle.features.length > 0)
        })
        .catch(() => {})
    })

    m.addControl(new maplibregl.NavigationControl({ visualizePitch: true, showZoom: true, showCompass: true }), 'bottom-right')
    return () => { m.remove(); mapRef.current = null }
  }, [geojson, niveaux, hauteurEtageM])

  return (
    <div>
      <div className="relative">
        <div ref={hostRef} className="h-[460px] w-full overflow-hidden rounded-md border border-line-2" />
        <div className="pointer-events-none absolute left-3 top-3 rounded bg-bg/70 px-2 py-1 text-[11px] text-txt-mut">Glissez pour tourner · molette pour zoomer</div>
      </div>
      {/* Légende SOUS la carte (jamais tronquée, à toutes les largeurs) */}
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-txt">
        <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: '#4ADE80' }} />Le projet</span>
        <span className="inline-flex items-center gap-1.5"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: '#A6A9AC' }} />Bâtiments voisins</span>
        {batiDemoli && (
          <span className="inline-flex items-center gap-1.5">
            <svg width="16" height="8" aria-hidden><rect x="0.5" y="0.5" width="15" height="7" fill="#0A0C0B" fillOpacity="0.14" stroke="#F4F7F5" strokeWidth="1" strokeDasharray="2 2" /></svg>Bâti existant supposé démoli
          </span>
        )}
      </div>
    </div>
  )
}
