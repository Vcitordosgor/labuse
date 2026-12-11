// ETUDE-ECRAN-2 — utilitaires PARTAGÉS des deux vues cartographiques (aérienne & dans la ville).
// Tout vient du `geojson` servi par le moteur (WGS84) : aucun chiffre, aucune géométrie inventés.
import type { FeatureCollection, Feature, Geometry } from 'geojson'

type LL = [number, number]

export function featuresOf(fc: FeatureCollection, kind: string): Feature[] {
  return (fc?.features ?? []).filter((f) => ((f.properties as { kind?: string } | null)?.kind ?? '') === kind)
}
export function ringsOf(g: Geometry | null): LL[][] {
  if (!g) return []
  if (g.type === 'Polygon') return g.coordinates as LL[][]
  if (g.type === 'MultiPolygon') return (g.coordinates as LL[][][]).flat()
  if (g.type === 'LineString') return [g.coordinates as LL[]]
  return []
}

// bornes [W,S,E,N] de l'ensemble des features d'un ou plusieurs kinds (défaut : la parcelle).
export function bornes(fc: FeatureCollection, kinds: string[] = ['parcelle', 'assiette']): [number, number, number, number] | null {
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity
  for (const k of kinds) for (const f of featuresOf(fc, k)) for (const r of ringsOf(f.geometry as Geometry)) for (const [lo, la] of r) {
    if (lo < w) w = lo; if (lo > e) e = lo; if (la < s) s = la; if (la > n) n = la
  }
  if (!isFinite(w)) return null
  return [w, s, e, n]
}

// Bornes de CADRAGE centrées sur le PROJET (emprise du bâtiment, sinon la parcelle), ÉLARGIES d'un
// facteur pour garder un peu de contexte : avec facteur 0,6 le projet occupe ≈ 1/(1+2·0,6) ≈ 45 % de la
// largeur du cadre (≥ 1/3 demandé par le mandat). Repli sur la parcelle si pas d'emprise.
export function bornesProjet(fc: FeatureCollection, facteur = 0.6): [number, number, number, number] | null {
  const b = bornes(fc, ['batiment_emprise']) ?? bornes(fc, ['parcelle', 'assiette'])
  if (!b) return null
  const [w, s, e, n] = b
  const dx = (e - w) || 0.0002, dy = (n - s) || 0.0002
  return [w - facteur * dx, s - facteur * dy, e + facteur * dx, n + facteur * dy]
}

// Longueur d'un segment (m) en WGS84 (équirectangulaire local — exact à l'échelle d'une parcelle).
function distM(a: LL, b: LL): number {
  const lat0 = ((a[1] + b[1]) / 2) * Math.PI / 180
  const dx = (b[0] - a[0]) * Math.cos(lat0) * 111320, dy = (b[1] - a[1]) * 110540
  return Math.hypot(dx, dy)
}

// Côtés de la parcelle : fusionne les sommets presque alignés (> 18°), garde les côtés > 6 m, et renvoie
// un FeatureCollection de POINTS au milieu de chaque côté, propriété `label` = « 58,5 m » (pour un
// symbol-layer maplibre). Même logique que le plan de l'étape 1.
export function cotesPoints(fc: FeatureCollection): FeatureCollection {
  const feats: Feature[] = []
  for (const pf of featuresOf(fc, 'parcelle')) {
    for (const ring0 of ringsOf(pf.geometry as Geometry)) {
      const r = ring0.length > 1 && ring0[0][0] === ring0[ring0.length - 1][0] && ring0[0][1] === ring0[ring0.length - 1][1]
        ? ring0.slice(0, -1) : ring0
      const nb = r.length
      if (nb < 3) continue
      const ang = (a: LL, b: LL) => Math.atan2(b[1] - a[1], b[0] - a[0])
      const seg: [number, number][] = []
      let start = 0
      for (let i = 1; i <= nb; i++) {
        const a1 = ang(r[(i - 1) % nb], r[i % nb]), a2 = ang(r[i % nb], r[(i + 1) % nb])
        const dd = Math.abs(((a2 - a1 + Math.PI) % (2 * Math.PI)) - Math.PI)
        if (dd > (18 * Math.PI) / 180) { seg.push([start, i]); start = i }
      }
      const cen: LL = [r.reduce((s, q) => s + q[0], 0) / nb, r.reduce((s, q) => s + q[1], 0) / nb]
      for (const [a, b] of seg) {
        let len = 0
        for (let j = a; j < b; j++) len += distM(r[j % nb], r[(j + 1) % nb])
        if (len <= 5) continue   // seulement les côtés de plus de 5 m
        const pa = r[a % nb], pb = r[b % nb]
        const mid: LL = [(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2]
        // décale l'étiquette vers l'extérieur (loin du centroïde)
        const vx = mid[0] - cen[0], vy = mid[1] - cen[1], vl = Math.hypot(vx, vy) || 1
        const off = 0.00004
        feats.push({ type: 'Feature', geometry: { type: 'Point', coordinates: [mid[0] + (vx / vl) * off, mid[1] + (vy / vl) * off] },
          properties: { label: `${len.toFixed(1).replace('.', ',')} m` } })
      }
    }
  }
  return { type: 'FeatureCollection', features: feats }
}

// Cap (°, compas) de la VOIE vers le PROJET : en l'utilisant comme bearing de la carte 3D, la voie se
// retrouve au premier plan (bas de l'écran, côté caméra) et le projet est regardé depuis la rue — le côté
// le plus ouvert, donc le MOINS masqué par les voisins. null si pas de voie (l'appelant garde son défaut).
export function bearingVoieVersProjet(fc: FeatureCollection): number | null {
  const pb = bornes(fc, ['batiment_emprise']) ?? bornes(fc, ['parcelle', 'assiette'])
  if (!pb) return null
  const pcx = (pb[0] + pb[2]) / 2, pcy = (pb[1] + pb[3]) / 2
  let sx = 0, sy = 0, n = 0
  for (const vf of featuresOf(fc, 'voie')) for (const r of ringsOf(vf.geometry as Geometry)) for (const [lo, la] of r) { sx += lo; sy += la; n++ }
  if (!n) return null
  const dLat = pcy - sy / n, dLon = (pcx - sx / n) * Math.cos((pcy * Math.PI) / 180)
  if (Math.hypot(dLon, dLat) < 1e-9) return null
  return ((Math.atan2(dLon, dLat) * 180) / Math.PI + 360) % 360
}

// Sépare les bâtiments IGN en deux : ceux dont le centre tombe DANS une parcelle de l'étude (= bâti
// existant de la parcelle, que l'Étude suppose démoli → PAS un voisin) et les vrais voisins. Test simple
// centre-dans-polygone (rayon) sur les anneaux des parcelles ; suffisant à l'échelle d'une parcelle.
function centroideAnneaux(rings: LL[][]): LL | null {
  let sx = 0, sy = 0, n = 0
  for (const r of rings) for (const [lo, la] of r) { sx += lo; sy += la; n++ }
  return n ? [sx / n, sy / n] : null
}
function pointDansAnneau(ring: LL[], pt: LL): boolean {
  let dedans = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j]
    if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < ((xj - xi) * (pt[1] - yi)) / ((yj - yi) || 1e-12) + xi) dedans = !dedans
  }
  return dedans
}
export function separerBati(bat: FeatureCollection, parcelleFc: FeatureCollection): { surParcelle: FeatureCollection; voisins: FeatureCollection } {
  const anneaux = featuresOf(parcelleFc, 'parcelle').flatMap((f) => ringsOf(f.geometry as Geometry))
  const sur: Feature[] = [], vois: Feature[] = []
  for (const b of bat?.features ?? []) {
    const c = centroideAnneaux(ringsOf(b.geometry as Geometry))
    ;(c && anneaux.some((r) => pointDansAnneau(r, c)) ? sur : vois).push(b)
  }
  return { surParcelle: { type: 'FeatureCollection', features: sur }, voisins: { type: 'FeatureCollection', features: vois } }
}

// FeatureCollection filtré sur un ou plusieurs kinds (pour les sources maplibre par couche).
export function fcDeKinds(fc: FeatureCollection, kinds: string[]): FeatureCollection {
  const set = new Set(kinds)
  return { type: 'FeatureCollection', features: (fc?.features ?? []).filter((f) => set.has((f.properties as { kind?: string } | null)?.kind ?? '')) }
}

// Une dalle par corps et par niveau. Ne pas répéter le rez dans les retraits.
export function projetParNiveau(geojson: FeatureCollection, h: number): FeatureCollection {
  const features: Feature[] = []
  for (const dalle of featuresOf(geojson, 'dalle')) {
    const n = dalle.properties?.niveau
    if (!Number.isInteger(n) || n < 0 || !(h > 0)) continue
    const dz = dalle.properties?.decalage_m ?? 0
    features.push({ type: 'Feature', geometry: dalle.geometry,
      properties: { base: n * h + dz, top: (n + 1) * h + dz, col: n % 2 === 0 ? '#4ADE80' : '#38C06B' } })
  }
  return { type: 'FeatureCollection', features }
}
