// ETUDE-ECRAN-2 — onglet « Dans la ville » : vue 3D (relief + bâtiments). Les bâtiments voisins viennent
// de la MÊME source que le mode « Relief + bâtiments » de la carte (`/map/batiments.geojson`, IGN BD TOPO),
// en volumes gris à leur hauteur réelle ; un voisin sans hauteur connue reste à plat (height 0). Le PROJET
// est extrudé niveau par niveau (hauteur du moteur) en volume coloré, posé sur sa parcelle. On tourne et on
// zoome ; la vue de départ montre le projet de trois quarts. Noms des voies = le fond Plan IGN (s'il les a).
// RIEN D'INVENTÉ : pas d'arbres, de façades, de textures. Carte montée seulement à l'ouverture de l'onglet.
import { useEffect, useRef } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { reglerWorkerMaplibre } from '../../map/maplibreWorker'
import { WMTS } from '../../map/basemaps'
import { getBatiments } from '../../../lib/api'
import type { FeatureCollection, Feature } from 'geojson'
import { bornes, featuresOf } from './mapEtudeUtils'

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

  useEffect(() => {
    if (!hostRef.current) return
    reglerWorkerMaplibre()
    // CADRAGE DE DÉPART centré sur le projet (emprise du bâtiment, sinon la parcelle). On fixe le zoom
    // depuis la TAILLE RÉELLE du projet (mètres), pas par fitBounds : l'inclinaison à 58° rapetisse le
    // volume d'un facteur ~constant, donc en visant une fraction d'écran fixe AVANT inclinaison on garantit
    // que le projet occupe ≥ 1/3 de la largeur APRÈS, quelle que soit sa taille (un petit R+1 est zoomé
    // davantage qu'un grand R+3). Vérifié Saint-André/Saint-Denis.
    const pb = bornes(geojson, ['batiment_emprise']) ?? bornes(geojson) ?? [55.36, -21.26, 55.361, -21.259]
    const cx = (pb[0] + pb[2]) / 2, cy = (pb[1] + pb[3]) / 2
    const cosf = Math.cos((cy * Math.PI) / 180)
    const largeurM = Math.max((pb[2] - pb[0]) * 111320 * cosf, (pb[3] - pb[1]) * 110540, 10)
    const Wpx = hostRef.current.clientWidth || 700
    // CIBLE 0,36 : l'emprise au sol vise ~1/3 de la largeur du cadre à plat. Après l'inclinaison à 52° le
    // volume bâti occupe ≥ 1/3 de la largeur (un grand R+3 paraît plus imposant), tout en laissant voir les
    // voisins immédiats. Un projet moyen/grand reste SOUS le plafond ; seul un tout petit (R+1) atteint le
    // plafond 20,5 pour rester ≥ 1/3 (léger flou du sol au-delà du zoom natif 19 ; les voisins vecteur restent nets).
    const CIBLE = 0.36
    const zBrut = Math.log2((CIBLE * Wpx * 156543.03 * cosf) / largeurM)
    const zoom = Math.max(15.5, Math.min(20.5, zBrut))
    const m = new maplibregl.Map({
      container: hostRef.current,
      style: { version: 8, glyphs: `${window.location.origin}${import.meta.env.BASE_URL}fonts/{fontstack}/{range}.pbf`,
        sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#0B0F0D' } }] },
      center: [cx, cy], zoom, pitch: 52, bearing: -24,
      attributionControl: false, maxPitch: 70, maxZoom: 21,
    })
    mapRef.current = m

    m.on('load', () => {
      // relief IGN (le projet et les bâtiments partent du sol du MNT). On SONDE d'abord une tuile : si le
      // service relief est indisponible (503), on reste au sol plat plutôt que de spammer des erreurs.
      // La sonde est au zoom RÉEL d'affichage (≈ échelle parcelle) : à ce zoom le relief sert la donnée
      // LiDAR 0,5 m ; sonder plus large (z16) retomberait sur le MNT 1 m/5 m, absent en local → faux 503.
      m.addSource('dem', { type: 'raster-dem', encoding: 'terrarium', tileSize: 512, minzoom: 8, maxzoom: 19,
        bounds: [55.20, -21.40, 55.86, -20.85], tiles: [`${window.location.origin}/map/tiles/relief/{z}/{x}/{y}.png`] })
      const z = Math.max(17, Math.min(19, Math.round(m.getZoom()))), nn = 2 ** z
      const xt = Math.floor(((cx + 180) / 360) * nn)
      const latr = (cy * Math.PI) / 180
      const yt = Math.floor(((1 - Math.log(Math.tan(latr) + 1 / Math.cos(latr)) / Math.PI) / 2) * nn)
      fetch(`${window.location.origin}/map/tiles/relief/${z}/${xt}/${yt}.png`)
        .then((r) => { if (r.ok && mapRef.current === m) m.setTerrain({ source: 'dem', exaggeration: 1 }) })
        .catch(() => {})
      // fond Plan IGN v2 (porte les noms de voies quand ils existent)
      m.addSource('plan', { type: 'raster', tiles: [WMTS('GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2', 'image/png')], tileSize: 256, maxzoom: 18, attribution: '© IGN Plan IGN v2' })
      m.addLayer({ id: 'plan', type: 'raster', source: 'plan', paint: { 'raster-opacity': 0.9 } })

      // BÂTIMENTS VOISINS (IGN BD TOPO) — GRIS NEUTRE (aucune teinte verte, pour que le projet vert
      // ressorte nettement) ; hauteur réelle `h` ; sans hauteur → height 0 (à plat).
      m.addSource('voisins', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } as never })
      m.addLayer({ id: 'voisins', type: 'fill-extrusion', source: 'voisins',
        paint: { 'fill-extrusion-color': '#A6A9AC', 'fill-extrusion-height': ['coalesce', ['get', 'h'], 0], 'fill-extrusion-base': 0, 'fill-extrusion-opacity': 0.9 } })
      m.addLayer({ id: 'voisins-plat', type: 'line', source: 'voisins',
        paint: { 'line-color': '#7B7F83', 'line-width': 1, 'line-opacity': 0.8 } })

      // parcelle + voies du moteur (au sol)
      m.addSource('proj2d', { type: 'geojson', data: geojson as never })
      m.addLayer({ id: 'proj-parc', type: 'line', source: 'proj2d', filter: ['==', ['get', 'kind'], 'parcelle'],
        paint: { 'line-color': '#E8EFEA', 'line-width': 2, 'line-dasharray': [3, 2] } })
      m.addLayer({ id: 'proj-voie', type: 'line', source: 'proj2d', filter: ['==', ['get', 'kind'], 'voie'],
        paint: { 'line-color': '#F0A87A', 'line-width': 3 } })

      // PROJET extrudé niveau par niveau (volume coloré)
      m.addSource('projet', { type: 'geojson', data: projetParNiveau(geojson, niveaux, hauteurEtageM) as never })
      m.addLayer({ id: 'projet', type: 'fill-extrusion', source: 'projet',
        paint: { 'fill-extrusion-color': ['get', 'col'], 'fill-extrusion-height': ['get', 'top'], 'fill-extrusion-base': ['get', 'base'], 'fill-extrusion-opacity': 0.96 } })

      // voisins chargés par BBOX (élargie autour du terrain), à l'ouverture.
      const marge = 0.0016
      getBatiments([pb[0] - marge, pb[1] - marge, pb[2] + marge, pb[3] + marge])
        .then((fc) => { const s = m.getSource('voisins') as maplibregl.GeoJSONSource | undefined; s?.setData(fc as never) })
        .catch(() => {})
    })

    // zoom/boussole en BAS À DROITE : le coin haut-droit porte la légende (pas de recouvrement).
    m.addControl(new maplibregl.NavigationControl({ visualizePitch: true, showZoom: true, showCompass: true }), 'bottom-right')
    return () => { m.remove(); mapRef.current = null }
  }, [geojson, niveaux, hauteurEtageM])

  // nombre de voisins posés (pour la légende) — recompté par le fill si besoin ; ici simple légende fixe.
  return (
    <div className="relative">
      <div ref={hostRef} className="h-[460px] w-full overflow-hidden rounded-md border border-line-2" />
      <div className="pointer-events-none absolute right-3 top-3 flex flex-col gap-1 rounded bg-bg/80 p-2 text-[11px] text-txt">
        <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: '#4ADE80' }} />Le projet</span>
        <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: '#A6A9AC' }} />Bâtiments voisins</span>
      </div>
      <div className="pointer-events-none absolute left-3 top-3 rounded bg-bg/70 px-2 py-1 text-[11px] text-txt-mut">Glissez pour tourner · molette pour zoomer</div>
    </div>
  )
}
