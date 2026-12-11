// PAGE-ACQUEREUR-1 — projections géométriques de la « Page acquéreur ».
//
// Rien d'inventé : on ne dessine QUE ce que le gabarit réel fournit (contour cadastral, zone
// d'implantation après reculs, bandes de retrait, bâti existant, BÂTIMENTS VOISINS BD TOPO et la
// VOIE la plus proche). Deux projections : « vu du ciel » (orthographique, posé sur la photo
// aérienne IGN, qui montre déjà les voisins) et « en volume » (axonométrique). Le volume vert est le
// MAXIMUM réglementaire ; la maison actuelle est en gris foncé, les voisins en gris clair, la rue
// en bande grise.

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
  reculRueM?: number | null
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
  line?: boolean
  width?: number
}
export interface Label { x: number; y: number; text: string; rotate?: number; anchor?: string; color?: string; pill?: boolean; size?: number }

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
function centroid(ring: Ring | [number, number][]): [number, number] {
  let x = 0, y = 0
  for (const [a, b] of ring) { x += a; y += b }
  return [x / ring.length, y / ring.length]
}
function merc(lon: number, lat: number): [number, number] {
  const R = 6378137
  return [R * (lon * Math.PI) / 180, R * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))]
}
function localProjector(contour: Ring) {
  const [lon0, lat0] = centroid(contour)
  const mLon = 111_320 * Math.cos((lat0 * Math.PI) / 180)
  return (p: [number, number]): [number, number] => [(p[0] - lon0) * mLon, (p[1] - lat0) * 110_540]
}

// ── VU DU CIEL (orthographique, posé sur l'ortho IGN) ─────────────────────────────────────────
export function vuDuCiel(gab: GabaritGeo, w = 760, h = 760): { shapes: Shape[]; labels: Label[]; w: number; h: number } {
  const contour = ringsOf(gab.contourGeoJSON)[0]
  if (!contour || contour.length < 3) return { shapes: [], labels: [], w, h }
  const zone = ringsOf(gab.zoneImplantationGeoJSON)
  const retraits = featureRings(gab.retraitsGeoJSON).map((f) => f.ring)
  const batis = featureRings(gab.batiExistantGeoJSON).map((f) => f.ring)
  const voies = linesOf(gab.voie?.geometry)

  const bb = gab.fondBbox3857
  let project: (p: [number, number]) => [number, number]
  if (bb && bb.length === 4) {
    const [minx, miny, maxx, maxy] = bb
    project = ([lon, lat]) => { const [X, Y] = merc(lon, lat); return [((X - minx) / (maxx - minx)) * w, ((maxy - Y) / (maxy - miny)) * h] }
  } else {
    const toM = localProjector(contour)
    const pts = [contour, ...zone, ...retraits, ...batis, ...voies].flat().map(toM)
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1])
    const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys)
    const sw = maxX - minX || 1, sh = maxY - minY || 1
    const scale = Math.min((w - 36) / sw, (h - 36) / sh)
    const ox = (w - sw * scale) / 2, oy = (h - sh * scale) / 2
    project = (p) => { const m = toM(p); return [ox + (m[0] - minX) * scale, oy + (maxY - m[1]) * scale] }
  }

  // la photo montre DÉJÀ les voisins → on ne les repeint pas. On garde : retraits (jaune), zone
  // (vert), bâti ACTUEL en pointillés, contour du terrain en blanc.
  const shapes: Shape[] = []
  for (const r of retraits) shapes.push({ kind: 'retrait', points: r.map(project), fill: '#F5D547', stroke: '#A16207', opacity: 0.28 })
  for (const z of zone) shapes.push({ kind: 'zone', points: z.map(project), fill: '#4ADE80', stroke: '#15803D', opacity: 0.5 })
  for (const b of batis) shapes.push({ kind: 'bati', points: b.map(project), fill: 'none', stroke: '#FFFFFF', dash: '5 4', opacity: 1 })
  shapes.push({ kind: 'parcelle', points: contour.map(project), fill: 'none', stroke: '#FFFFFF', opacity: 1 })

  // COTES posées LE LONG DES CÔTÉS du terrain : la longueur sur l'arête la plus longue, la largeur
  // sur une arête à peu près perpendiculaire ; texte lisible sur pastille sombre.
  const labels: Label[] = []
  const pc = contour.map(project)
  const [pcx, pcy] = centroid(pc)
  const edges = pc.slice(0, -1).map((a, i) => {
    const b = pc[i + 1]
    const m: [number, number] = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
    const d: [number, number] = [b[0] - a[0], b[1] - a[1]]
    const len = Math.hypot(d[0], d[1])
    return { m, dir: [d[0] / (len || 1), d[1] / (len || 1)] as [number, number], len }
  }).sort((p, q) => q.len - p.len)
  const dehors = (m: [number, number], px = 15): [number, number] => {
    const vx = m[0] - pcx, vy = m[1] - pcy, n = Math.hypot(vx, vy) || 1
    return [m[0] + (vx / n) * px, m[1] + (vy / n) * px]
  }
  if (edges.length && gab.cotes?.longueur_m) {
    const [lx, ly] = dehors(edges[0].m)
    labels.push({ x: lx, y: ly, text: `${fr(gab.cotes.longueur_m)} m`, anchor: 'middle', pill: true, size: 13 })
  }
  const perp = edges.slice(1).find((e) => Math.abs(e.dir[0] * edges[0].dir[0] + e.dir[1] * edges[0].dir[1]) < 0.7)
  if (perp && gab.cotes?.largeur_m) {
    const [wx, wy] = dehors(perp.m)
    labels.push({ x: wx, y: wy, text: `${fr(gab.cotes.largeur_m)} m`, anchor: 'middle', pill: true, size: 13 })
  }
  // « 4 m de la rue » ENTRE la rue et la zone verte (vers la voie, pas dans le coin de la photo).
  const voieScreen = voies[0]?.map(project)
  if (voieScreen && voieScreen.length && gab.reculRueM) {
    const [rx, ry] = centroid(voieScreen)
    labels.push({ x: pcx + (rx - pcx) * 0.62, y: pcy + (ry - pcy) * 0.62, text: `${fr(gab.reculRueM)} m de la rue`, anchor: 'middle', pill: true, size: 12 })
  }
  return { shapes, labels, w, h }
}

// ── EN VOLUME (axonométrique) ─────────────────────────────────────────────────────────────
const ISO = Math.PI / 6
function isoU(x: number, y: number, z: number): [number, number] {
  return [(x - y) * Math.cos(ISO), (x + y) * Math.sin(ISO) - z]
}
function prismU(ring: [number, number][], hz: number, fillTop: string, fillA: string, fillB: string, stroke: string, opacity: number, dash?: string): Shape[] {
  const faces: Shape[] = []
  for (let i = 0; i < ring.length - 1; i++) {
    const a = ring[i], b = ring[i + 1]
    const quad: [number, number][] = [isoU(a[0], a[1], 0), isoU(b[0], b[1], 0), isoU(b[0], b[1], hz), isoU(a[0], a[1], hz)]
    faces.push({ kind: 'mur', points: quad, fill: b[0] - a[0] + (b[1] - a[1]) >= 0 ? fillA : fillB, stroke, opacity, dash })
  }
  faces.push({ kind: 'toit', points: ring.map(([x, y]) => isoU(x, y, hz)), fill: fillTop, stroke, opacity, dash })
  return faces
}
function closeRing(r: [number, number][]): [number, number][] {
  if (r.length < 2) return r
  const a = r[0], b = r[r.length - 1]
  return a[0] === b[0] && a[1] === b[1] ? r : [...r, a]
}
function toitPoints(shapes: Shape[], kind: string): [number, number][] {
  return shapes.filter((s) => s.kind === 'toit' && (s as any)._of === kind).flatMap((s) => s.points)
}

export function volume(gab: GabaritGeo, w = 760, h = 420, pad = 30): { shapes: Shape[]; labels: Label[]; w: number; h: number } {
  const contour = ringsOf(gab.contourGeoJSON)[0]
  const zoneRing = ringsOf(gab.zoneImplantationGeoJSON)[0]
  if (!contour || contour.length < 3) return { shapes: [], labels: [], w, h }
  const toM = localProjector(contour)
  const parcel = closeRing(contour.map(toM))
  const zone = zoneRing ? closeRing(zoneRing.map(toM)) : null
  const batis = featureRings(gab.batiExistantGeoJSON).map((f) => closeRing(f.ring.map(toM)))
  const voisins = featureRings(gab.voisinsGeoJSON).map((f) => ({ ring: closeRing(f.ring.map(toM)), h: Number(f.props?.hauteur_m) || 4 }))
  const voies = linesOf(gab.voie?.geometry).map((r) => r.map(toM))

  const hMax = Number(gab.hauteurReglementaireM) || 9
  const hBati = Number(gab.bati?.hauteur_faitage_m) || 0

  const raw: Shape[] = []
  for (const r of voies) raw.push({ kind: 'rue', points: r.map(([x, y]) => isoU(x, y, 0)), fill: 'none', stroke: '#AEB6B0', line: true, width: 10, opacity: 0.9 })
  for (const v of voisins) for (const f of prismU(v.ring, v.h, '#CDD3CE', '#C2C9C3', '#D6DBD7', '#9AA29A', 1)) raw.push({ ...f, _of: 'voisin' } as any)
  raw.push({ kind: 'sol', points: parcel.map(([x, y]) => isoU(x, y, 0)), fill: '#FDF3B4', stroke: '#A16207', opacity: 1 })
  // la MAISON ACTUELLE en gris foncé OPAQUE (elle doit se voir) — dessinée AVANT le volume vert.
  for (const b of batis) if (hBati > 0) for (const f of prismU(b, hBati, '#7A837C', '#656E67', '#6E776F', '#3D4742', 1)) raw.push({ ...f, _of: 'bati' } as any)
  // le VOLUME AUTORISÉ : enveloppe verte quasi en CONTOUR pointillé (remplissage minuscule pour que
  // les faces empilées ne teintent pas la maison) → on voit la maison à travers, comme la planche.
  if (zone) for (const f of prismU(zone, hMax, '#4ADE80', '#4ADE80', '#86EFAC', '#15803D', 0.08, '5 4')) raw.push({ ...f, _of: 'vert', width: 1.5 } as any)

  // CADRE SERRÉ : on cadre sur la PARCELLE (+ marge), pas sur l'ensemble — les voisins lointains
  // sont rognés par le SVG. La parcelle occupe ainsi ~2/3 de la largeur.
  const solPts = parcel.map(([x, y]) => isoU(x, y, 0)).concat(zone ? zone.map(([x, y]) => isoU(x, y, hMax)) : [])
  const fxs = solPts.map((p) => p[0]), fys = solPts.map((p) => p[1])
  const fMinX = Math.min(...fxs), fMaxX = Math.max(...fxs), fMinY = Math.min(...fys), fMaxY = Math.max(...fys)
  const fw = (fMaxX - fMinX) || 1, fh = (fMaxY - fMinY) || 1
  const marge = Math.max(fw, fh) * 0.22
  const bMinX = fMinX - marge, bMaxX = fMaxX + marge, bMinY = fMinY - marge, bMaxY = fMaxY + marge
  const bw = bMaxX - bMinX, bh = bMaxY - bMinY
  const scale = Math.min((w - 2 * pad) / bw, (h - 2 * pad) / bh)
  const ox = (w - bw * scale) / 2 - bMinX * scale
  const oy = (h - bh * scale) / 2 - bMinY * scale
  const place = (p: [number, number]): [number, number] => [ox + p[0] * scale, oy + p[1] * scale]
  const shapes = raw.map((s) => ({ ...s, points: s.points.map(place) }))

  // hauteurs écrites : au sommet du volume vert, et sur la maison actuelle.
  const labels: Label[] = []
  const vertTop = toitPoints(shapes, 'vert')
  if (vertTop.length) {
    const tx = Math.max(...vertTop.map((p) => p[0])), ty = Math.min(...vertTop.map((p) => p[1]))
    if (gab.hauteurEgoutM != null) labels.push({ x: tx + 4, y: ty + 2, text: `${fr(gab.hauteurEgoutM)} m à l'égout`, anchor: 'start', color: '#15803D' })
    if (gab.hauteurReglementaireM != null) labels.push({ x: tx + 4, y: ty + 15, text: `${fr(gab.hauteurReglementaireM)} m au faîtage`, anchor: 'start', color: '#15803D' })
  }
  const batiTop = toitPoints(shapes, 'bati')
  if (batiTop.length && hBati > 0) {
    const bx = batiTop.reduce((s, p) => s + p[0], 0) / batiTop.length
    const by = Math.min(...batiTop.map((p) => p[1]))
    labels.push({ x: bx, y: by - 10, text: `maison actuelle · ${fr(hBati)} m`, anchor: 'middle', pill: true, size: 11 })
  }
  return { shapes, labels, w, h }
}

// ── VIGNETTE par scénario (maison grise + partie ajoutée verte) ─────────────────────────────
export function scenarioVolume(gab: GabaritGeo, cle: string, w = 230, h = 150): { shapes: Shape[]; w: number; h: number } {
  const contour = ringsOf(gab.contourGeoJSON)[0]
  const batis = featureRings(gab.batiExistantGeoJSON).map((f) => f.ring)
  if (!contour || contour.length < 3) return { shapes: [], w, h }
  const toM = localProjector(contour)
  const parcel = closeRing(contour.map(toM))
  const house = batis.length ? closeRing(batis[0].map(toM)) : null
  const hBati = Number(gab.bati?.hauteur_faitage_m) || 3
  const hMax = Number(gab.hauteurReglementaireM) || (hBati + 3)

  const raw: Shape[] = []
  raw.push({ kind: 'sol', points: parcel.map(([x, y]) => isoU(x, y, 0)), fill: '#FDF3B4', stroke: '#A16207', opacity: 1 })
  if (house) {
    // la maison actuelle, en gris
    for (const f of prismU(house, hBati, '#A7AFA9', '#949C96', '#9DA59F', '#6B746E', 1)) raw.push(f)
    if (cle === 'piece') {
      // une pièce de plain-pied, en vert, accolée à l'arrière de la maison
      const [cx, cy] = centroid(house)
      const ext = closeRing(house.map(([x, y]) => [cx + (x - cx) * 0.55 + 5, cy + (y - cy) * 0.55 + 5] as [number, number]))
      for (const f of prismU(ext, 3, '#4ADE80', '#22C55E', '#34D399', '#15803D', 1)) raw.push(f)
    } else {
      // étage / maximum : un (ou plusieurs) niveau vert posé SUR la maison
      const haut = cle === 'maximum' ? Math.max(hBati + 3, hMax) : hBati + 3
      for (const f of etageSur(house, hBati, haut)) raw.push(f)
    }
  } else if (gab.zoneImplantationGeoJSON) {
    const z = closeRing(ringsOf(gab.zoneImplantationGeoJSON)[0].map(toM))
    for (const f of prismU(z, hMax, '#4ADE80', '#22C55E', '#34D399', '#15803D', 1)) raw.push(f)
  }

  const pts = raw.flatMap((s) => s.points)
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1])
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys)
  const sw = (maxX - minX) || 1, sh = (maxY - minY) || 1
  const scale = Math.min((w - 20) / sw, (h - 20) / sh)
  const ox = (w - sw * scale) / 2, oy = (h - sh * scale) / 2
  return { shapes: raw.map((s) => ({ ...s, points: s.points.map(([x, y]) => [ox + (x - minX) * scale, oy + (y - minY) * scale] as [number, number]) })), w, h }
}

// un niveau vert posé sur la maison, de z0 à z1 (murs + toit uniquement de la tranche haute).
function etageSur(ring: [number, number][], z0: number, z1: number): Shape[] {
  const faces: Shape[] = []
  for (let i = 0; i < ring.length - 1; i++) {
    const a = ring[i], b = ring[i + 1]
    const quad: [number, number][] = [isoU(a[0], a[1], z0), isoU(b[0], b[1], z0), isoU(b[0], b[1], z1), isoU(a[0], a[1], z1)]
    faces.push({ kind: 'mur', points: quad, fill: b[0] - a[0] + (b[1] - a[1]) >= 0 ? '#22C55E' : '#34D399', stroke: '#15803D', opacity: 1 })
  }
  faces.push({ kind: 'toit', points: ring.map(([x, y]) => isoU(x, y, z1)), fill: '#4ADE80', stroke: '#15803D', opacity: 1 })
  return faces
}

export function pointsToStr(points: [number, number][]): string {
  return points.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')
}
function fr(n: number): string {
  return Math.abs(n - Math.round(n)) < 0.05 ? String(Math.round(n)) : n.toFixed(1).replace('.', ',')
}
