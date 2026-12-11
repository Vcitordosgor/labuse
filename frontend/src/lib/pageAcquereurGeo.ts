// PAGE-ACQUEREUR-1 — projections géométriques de la « Page acquéreur ».
//
// Rien d'inventé : on ne dessine QUE ce que le gabarit réel fournit (contour cadastral, zone
// d'implantation après reculs, bandes de retrait, bâti existant), projeté honnêtement. Pas de
// voisins fabriqués, pas de façade décorative : le volume vert est le MAXIMUM réglementaire, le
// bloc gris est le bâti mesuré (LiDAR). Deux projections : « vu du ciel » (orthographique, de
// dessus) et « en volume » (axonométrique, extrusion aux hauteurs servies).

export type Ring = [number, number][] // [lon, lat]

export interface GabaritGeo {
  contourGeoJSON?: GeoJSONGeom | null
  zoneImplantationGeoJSON?: GeoJSONGeom | null
  retraitsGeoJSON?: GeoJSONFC | null
  exclusionsGeoJSON?: GeoJSONFC | null
  batiExistantGeoJSON?: GeoJSONFC | null
  hauteurReglementaireM?: number | null
  hauteurEgoutM?: number | null
  bati?: { hauteur_faitage_m?: number | null } | null
}

type GeoJSONGeom =
  | { type: 'Polygon'; coordinates: number[][][] }
  | { type: 'MultiPolygon'; coordinates: number[][][][] }
type GeoJSONFC = { type: 'FeatureCollection'; features: { geometry: GeoJSONGeom | null; properties?: any }[] }

export interface Shape {
  kind: string
  points: [number, number][] // coordonnées écran
  fill: string
  stroke: string
  dash?: string
  opacity?: number
}

// ── conversion lon/lat → mètres locaux autour d'une origine ────────────────────────────────
function metersOf(ring: Ring, lon0: number, lat0: number): [number, number][] {
  const mLon = 111_320 * Math.cos((lat0 * Math.PI) / 180)
  return ring.map(([lon, lat]) => [(lon - lon0) * mLon, (lat - lat0) * 110_540])
}

export function ringsOf(geom: GeoJSONGeom | null | undefined): Ring[] {
  if (!geom) return []
  if (geom.type === 'Polygon') return [geom.coordinates[0] as Ring]
  if (geom.type === 'MultiPolygon') return geom.coordinates.map((p) => p[0] as Ring)
  return []
}

function featureRings(fc: GeoJSONFC | null | undefined): { ring: Ring; props: any }[] {
  if (!fc || !fc.features) return []
  const out: { ring: Ring; props: any }[] = []
  for (const f of fc.features) for (const r of ringsOf(f.geometry)) out.push({ ring: r, props: f.properties || {} })
  return out
}

function centroid(ring: Ring): [number, number] {
  let x = 0, y = 0
  for (const [lon, lat] of ring) { x += lon; y += lat }
  return [x / ring.length, y / ring.length]
}

// ── VU DU CIEL (orthographique) ───────────────────────────────────────────────────────────
export function vuDuCiel(gab: GabaritGeo, w = 760, h = 330, pad = 24): { shapes: Shape[]; w: number; h: number } {
  const contour = ringsOf(gab.contourGeoJSON)[0]
  if (!contour || contour.length < 3) return { shapes: [], w, h }
  const [lon0, lat0] = centroid(contour)

  // tous les anneaux à projeter, en mètres locaux
  const parcel = metersOf(contour, lon0, lat0)
  const zone = ringsOf(gab.zoneImplantationGeoJSON).map((r) => metersOf(r, lon0, lat0))
  const retraits = featureRings(gab.retraitsGeoJSON).map((f) => metersOf(f.ring, lon0, lat0))
  const batis = featureRings(gab.batiExistantGeoJSON).map((f) => metersOf(f.ring, lon0, lat0))

  // bbox sur la parcelle (le reste est à l'intérieur)
  const all = [parcel, ...zone, ...retraits, ...batis].flat()
  const xs = all.map((p) => p[0]), ys = all.map((p) => p[1])
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys)
  const sw = maxX - minX || 1, sh = maxY - minY || 1
  const scale = Math.min((w - 2 * pad) / sw, (h - 2 * pad) / sh)
  const ox = (w - sw * scale) / 2, oy = (h - sh * scale) / 2
  const toScreen = (p: [number, number]): [number, number] => [
    ox + (p[0] - minX) * scale,
    // y écran vers le bas : on inverse la latitude
    oy + (maxY - p[1]) * scale,
  ]

  const shapes: Shape[] = []
  // bandes de retrait (jaune) d'abord, puis zone verte par-dessus
  for (const r of retraits) shapes.push({ kind: 'retrait', points: r.map(toScreen), fill: '#F5D547', stroke: '#A16207', opacity: 0.28 })
  for (const z of zone) shapes.push({ kind: 'zone', points: z.map(toScreen), fill: '#4ADE80', stroke: '#15803D', opacity: 0.55 })
  for (const b of batis) shapes.push({ kind: 'bati', points: b.map(toScreen), fill: '#C2BCAE', stroke: '#8A8475', opacity: 1 })
  // contour de la parcelle par-dessus tout (trait blanc épais)
  shapes.push({ kind: 'parcelle', points: parcel.map(toScreen), fill: 'none', stroke: '#FFFFFF', opacity: 1 })
  return { shapes, w, h }
}

// ── EN VOLUME (axonométrique) ─────────────────────────────────────────────────────────────
const ISO = Math.PI / 6 // 30°

// projection iso en unités « mètres » (échelle 1) — on normalise TOUT à la fin.
function isoU(x: number, y: number, z: number): [number, number] {
  return [(x - y) * Math.cos(ISO), (x + y) * Math.sin(ISO) - z]
}

/** Extrude un anneau (mètres locaux) à la hauteur `hz` → faces (murs puis toit), en unités iso. */
function prismU(ring: [number, number][], hz: number, fillTop: string, fillA: string, fillB: string, stroke: string, opacity: number): Shape[] {
  const faces: Shape[] = []
  for (let i = 0; i < ring.length - 1; i++) {
    const a = ring[i], b = ring[i + 1]
    const quad: [number, number][] = [isoU(a[0], a[1], 0), isoU(b[0], b[1], 0), isoU(b[0], b[1], hz), isoU(a[0], a[1], hz)]
    const fill = b[0] - a[0] + (b[1] - a[1]) >= 0 ? fillA : fillB
    faces.push({ kind: 'mur', points: quad, fill, stroke, opacity })
  }
  faces.push({ kind: 'toit', points: ring.map(([x, y]) => isoU(x, y, hz)), fill: fillTop, stroke, opacity })
  return faces
}

export function volume(gab: GabaritGeo, w = 760, h = 420, pad = 30): { shapes: Shape[]; w: number; h: number } {
  const contour = ringsOf(gab.contourGeoJSON)[0]
  const zoneRing = ringsOf(gab.zoneImplantationGeoJSON)[0]
  if (!contour || contour.length < 3) return { shapes: [], w, h }
  const [lon0, lat0] = centroid(contour)
  const parcel = closeRing(metersOf(contour, lon0, lat0))
  const zone = zoneRing ? closeRing(metersOf(zoneRing, lon0, lat0)) : null
  const batis = featureRings(gab.batiExistantGeoJSON).map((f) => closeRing(metersOf(f.ring, lon0, lat0)))

  const hMax = Number(gab.hauteurReglementaireM) || 9
  const hBati = Number(gab.bati?.hauteur_faitage_m) || 0

  // Construit toutes les faces en unités iso (ordre = peinture : sol, bâti, volume vert au-dessus).
  const raw: Shape[] = []
  raw.push({ kind: 'sol', points: parcel.map(([x, y]) => isoU(x, y, 0)), fill: '#FDF3B4', stroke: '#A16207', opacity: 1 })
  for (const b of batis) if (hBati > 0) raw.push(...prismU(b, hBati, '#F4F4F1', '#D8D8D2', '#E6E6E0', '#6B746E', 1))
  // volume AUTORISÉ en vert SEMI-TRANSPARENT : il se lit comme une enveloppe AU-DESSUS du bâti gris
  // (jamais un bloc opaque qui le cacherait) — le message est « ce qu'on peut encore construire ».
  if (zone) raw.push(...prismU(zone, hMax, '#4ADE80', '#22C55E', '#34D399', '#15803D', 0.42))

  // Normalise l'ENSEMBLE des faces d'un coup (bbox → échelle → translation, y écran vers le bas).
  const pts = raw.flatMap((s) => s.points)
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1])
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys)
  const sw = maxX - minX || 1, sh = maxY - minY || 1
  const scale = Math.min((w - 2 * pad) / sw, (h - 2 * pad) / sh)
  const ox = (w - sw * scale) / 2
  const oy = (h - sh * scale) / 2
  const place = (p: [number, number]): [number, number] => [ox + (p[0] - minX) * scale, oy + (p[1] - minY) * scale]
  return { shapes: raw.map((s) => ({ ...s, points: s.points.map(place) })), w, h }
}

function closeRing(r: [number, number][]): [number, number][] {
  if (r.length < 2) return r
  const a = r[0], b = r[r.length - 1]
  return a[0] === b[0] && a[1] === b[1] ? r : [...r, a]
}

export function pointsToStr(points: [number, number][]): string {
  return points.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')
}
