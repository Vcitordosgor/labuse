// PAGE-ACQUEREUR-1 — projections géométriques de la « Page acquéreur ».
//
// Rien d'inventé : on ne dessine QUE ce que le gabarit réel fournit (contour cadastral, zone
// d'implantation après reculs, bandes de retrait, bâti existant, BÂTIMENTS VOISINS BD TOPO et la
// VOIE la plus proche). Deux projections : « vu du ciel » (orthographique, posé sur la photo
// aérienne IGN quand elle charge) et « en volume » (axonométrique, aux hauteurs servies). Le volume
// vert est le MAXIMUM réglementaire ; le gris est le bâti mesuré ; la rue et les voisins donnent le
// contexte, comme la planche.

export type Ring = [number, number][] // [lon, lat]

type GeoJSONGeom =
  | { type: 'Polygon'; coordinates: number[][][] }
  | { type: 'MultiPolygon'; coordinates: number[][][][] }
  | { type: 'LineString'; coordinates: number[][] }
  | { type: 'MultiLineString'; coordinates: number[][][] }
type GeoJSONFC = { type: 'FeatureCollection'; features: { geometry: GeoJSONGeom | null; properties?: any }[] }

export interface GabaritGeo {
  contourGeoJSON?: GeoJSONGeom | null
  zoneImplantationGeoJSON?: GeoJSONGeom | null
  retraitsGeoJSON?: GeoJSONFC | null
  exclusionsGeoJSON?: GeoJSONFC | null
  batiExistantGeoJSON?: GeoJSONFC | null
  voisinsGeoJSON?: GeoJSONFC | null
  voie?: { geometry: GeoJSONGeom | null; largeur_m?: number | null } | null
  cotes?: { largeur_m?: number | null; longueur_m?: number | null } | null
  fondBbox3857?: number[] | null
  hauteurReglementaireM?: number | null
  hauteurEgoutM?: number | null
  bati?: { hauteur_faitage_m?: number | null } | null
}

export interface Shape {
  kind: string
  points: [number, number][]
  fill: string
  stroke: string
  dash?: string
  opacity?: number
  line?: boolean // polyligne (rue) plutôt que polygone
  width?: number
}
export interface Label { x: number; y: number; text: string; rotate?: number; anchor?: string }

// ── géométrie : accès aux anneaux / lignes ─────────────────────────────────────────────────
export function ringsOf(geom: GeoJSONGeom | null | undefined): Ring[] {
  if (!geom) return []
  if (geom.type === 'Polygon') return [geom.coordinates[0] as Ring]
  if (geom.type === 'MultiPolygon') return geom.coordinates.map((p) => p[0] as Ring)
  return []
}
function linesOf(geom: GeoJSONGeom | null | undefined): Ring[] {
  if (!geom) return []
  if (geom.type === 'LineString') return [geom.coordinates as Ring]
  if (geom.type === 'MultiLineString') return geom.coordinates as Ring[]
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
function merc(lon: number, lat: number): [number, number] {
  const R = 6378137
  return [R * (lon * Math.PI) / 180, R * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))]
}

// ── VU DU CIEL (orthographique) ─────────────────────────────────────────────────────────────
export function vuDuCiel(gab: GabaritGeo, w = 760, h = 760, pad = 18): { shapes: Shape[]; labels: Label[]; w: number; h: number } {
  const contour = ringsOf(gab.contourGeoJSON)[0]
  if (!contour || contour.length < 3) return { shapes: [], labels: [], w, h }

  const zone = ringsOf(gab.zoneImplantationGeoJSON)
  const retraits = featureRings(gab.retraitsGeoJSON).map((f) => f.ring)
  const batis = featureRings(gab.batiExistantGeoJSON).map((f) => f.ring)
  const voisins = featureRings(gab.voisinsGeoJSON).map((f) => f.ring)
  const voies = linesOf(gab.voie?.geometry)

  // projection : si la bbox de l'ortho est fournie, on projette EN MERCATOR dedans (le dessin
  // s'aligne pile sur la photo) ; sinon, repli orthographique local auto-cadré.
  const bb = gab.fondBbox3857
  let project: (p: [number, number]) => [number, number]
  if (bb && bb.length === 4) {
    const [minx, miny, maxx, maxy] = bb
    project = ([lon, lat]) => { const [X, Y] = merc(lon, lat); return [((X - minx) / (maxx - minx)) * w, ((maxy - Y) / (maxy - miny)) * h] }
  } else {
    const [lon0, lat0] = centroid(contour)
    const mLon = 111_320 * Math.cos((lat0 * Math.PI) / 180)
    const toM = (p: [number, number]): [number, number] => [(p[0] - lon0) * mLon, (p[1] - lat0) * 110_540]
    const pts = [contour, ...zone, ...retraits, ...batis, ...voisins, ...voies].flat().map(toM)
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1])
    const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys)
    const sw = maxX - minX || 1, sh = maxY - minY || 1
    const scale = Math.min((w - 2 * pad) / sw, (h - 2 * pad) / sh)
    const ox = (w - sw * scale) / 2, oy = (h - sh * scale) / 2
    project = (p) => { const m = toM(p); return [ox + (m[0] - minX) * scale, oy + (maxY - m[1]) * scale] }
  }

  const shapes: Shape[] = []
  for (const r of voies) shapes.push({ kind: 'rue', points: r.map(project), fill: 'none', stroke: '#9AA29A', line: true, width: 10, opacity: 0.85 })
  for (const v of voisins) shapes.push({ kind: 'voisin', points: v.map(project), fill: '#C2BCAE', stroke: '#8A8475', opacity: 0.9 })
  for (const r of retraits) shapes.push({ kind: 'retrait', points: r.map(project), fill: '#F5D547', stroke: '#A16207', opacity: 0.3 })
  for (const z of zone) shapes.push({ kind: 'zone', points: z.map(project), fill: '#4ADE80', stroke: '#15803D', opacity: 0.5 })
  for (const b of batis) shapes.push({ kind: 'bati', points: b.map(project), fill: '#DADFDB', stroke: '#6B746E', opacity: 0.9 })
  shapes.push({ kind: 'parcelle', points: contour.map(project), fill: 'none', stroke: '#FFFFFF', opacity: 1 })

  // cotes : longueur en haut, largeur à gauche, sur la boîte écran de la parcelle.
  const labels: Label[] = []
  const pc = contour.map(project)
  const xs = pc.map((p) => p[0]), ys = pc.map((p) => p[1])
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys)
  if (gab.cotes?.longueur_m) labels.push({ x: (x0 + x1) / 2, y: Math.max(12, y0 - 6), text: `${fr(gab.cotes.longueur_m)} m`, anchor: 'middle' })
  if (gab.cotes?.largeur_m) labels.push({ x: Math.max(10, x0 - 6), y: (y0 + y1) / 2, text: `${fr(gab.cotes.largeur_m)} m`, anchor: 'middle', rotate: -90 })
  return { shapes, labels, w, h }
}

// ── EN VOLUME (axonométrique) ─────────────────────────────────────────────────────────────
const ISO = Math.PI / 6
function isoU(x: number, y: number, z: number): [number, number] {
  return [(x - y) * Math.cos(ISO), (x + y) * Math.sin(ISO) - z]
}
function prismU(ring: [number, number][], hz: number, fillTop: string, fillA: string, fillB: string, stroke: string, opacity: number): Shape[] {
  const faces: Shape[] = []
  for (let i = 0; i < ring.length - 1; i++) {
    const a = ring[i], b = ring[i + 1]
    const quad: [number, number][] = [isoU(a[0], a[1], 0), isoU(b[0], b[1], 0), isoU(b[0], b[1], hz), isoU(a[0], a[1], hz)]
    faces.push({ kind: 'mur', points: quad, fill: b[0] - a[0] + (b[1] - a[1]) >= 0 ? fillA : fillB, stroke, opacity })
  }
  faces.push({ kind: 'toit', points: ring.map(([x, y]) => isoU(x, y, hz)), fill: fillTop, stroke, opacity })
  return faces
}
function closeRing(r: [number, number][]): [number, number][] {
  if (r.length < 2) return r
  const a = r[0], b = r[r.length - 1]
  return a[0] === b[0] && a[1] === b[1] ? r : [...r, a]
}

export function volume(gab: GabaritGeo, w = 760, h = 430, pad = 28): { shapes: Shape[]; w: number; h: number } {
  const contour = ringsOf(gab.contourGeoJSON)[0]
  const zoneRing = ringsOf(gab.zoneImplantationGeoJSON)[0]
  if (!contour || contour.length < 3) return { shapes: [], w, h }
  const [lon0, lat0] = centroid(contour)
  const mLon = 111_320 * Math.cos((lat0 * Math.PI) / 180)
  const toM = (p: [number, number]): [number, number] => [(p[0] - lon0) * mLon, (p[1] - lat0) * 110_540]

  const parcel = closeRing(contour.map(toM))
  const zone = zoneRing ? closeRing(zoneRing.map(toM)) : null
  const batis = featureRings(gab.batiExistantGeoJSON).map((f) => closeRing(f.ring.map(toM)))
  const voisins = featureRings(gab.voisinsGeoJSON).map((f) => ({ ring: closeRing(f.ring.map(toM)), h: Number(f.props?.hauteur_m) || 4 }))
  const voies = linesOf(gab.voie?.geometry).map((r) => r.map(toM))

  const hMax = Number(gab.hauteurReglementaireM) || 9
  const hBati = Number(gab.bati?.hauteur_faitage_m) || 0

  const raw: Shape[] = []
  for (const r of voies) raw.push({ kind: 'rue', points: r.map(([x, y]) => isoU(x, y, 0)), fill: 'none', stroke: '#B4BCB6', line: true, width: 7, opacity: 0.8 })
  for (const v of voisins) raw.push(...prismU(v.ring, v.h, '#F4F4F1', '#D8D8D2', '#E6E6E0', '#9AA29A', 1))
  raw.push({ kind: 'sol', points: parcel.map(([x, y]) => isoU(x, y, 0)), fill: '#FDF3B4', stroke: '#A16207', opacity: 1 })
  for (const b of batis) if (hBati > 0) raw.push(...prismU(b, hBati, '#F4F4F1', '#D8D8D2', '#E6E6E0', '#6B746E', 1))
  // volume AUTORISÉ en vert SEMI-TRANSPARENT : enveloppe AU-DESSUS du bâti gris (jamais un bloc opaque).
  if (zone) raw.push(...prismU(zone, hMax, '#4ADE80', '#22C55E', '#34D399', '#15803D', 0.42))

  const pts = raw.flatMap((s) => s.points)
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1])
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys)
  const sw = maxX - minX || 1, sh = maxY - minY || 1
  const scale = Math.min((w - 2 * pad) / sw, (h - 2 * pad) / sh)
  const ox = (w - sw * scale) / 2, oy = (h - sh * scale) / 2
  const place = (p: [number, number]): [number, number] => [ox + (p[0] - minX) * scale, oy + (p[1] - minY) * scale]
  return { shapes: raw.map((s) => ({ ...s, points: s.points.map(place) })), w, h }
}

export function pointsToStr(points: [number, number][]): string {
  return points.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')
}
function fr(n: number): string {
  return Math.abs(n - Math.round(n)) < 0.05 ? String(Math.round(n)) : n.toFixed(1).replace('.', ',')
}
