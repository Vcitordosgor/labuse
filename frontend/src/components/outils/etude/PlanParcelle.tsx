// ETUDE-ECRAN-1 (Lot A, étape 1) — LE PLAN EN GRAND de la ou des parcelles, avec la longueur de chaque
// côté. Tracé depuis la géométrie servie (`/parcels/{idu}/geojson`, WGS84) — aucun chiffre en dur. Les
// surcouches « zone constructible / PPR / EBC » ne sont PAS tracées ici : leur géométrie n'est pas servie
// avant le calcul complet (elle apparaît sur l'écran d'étude, où `terrain.*` est disponible).
import { useMemo } from 'react'

type Ring = [number, number][]   // WGS84 lon,lat

function ringsFromGeometry(geom: unknown): Ring[] {
  const g = geom as { type?: string; coordinates?: unknown }
  if (!g || !g.type) return []
  if (g.type === 'Polygon') return [(g.coordinates as Ring[])[0]]
  if (g.type === 'MultiPolygon') return (g.coordinates as Ring[][][]).map((p) => p[0] as unknown as Ring)
  return []
}

export interface PlanParcelleProps {
  // Features WGS84 (une par parcelle). On trace le contour de chacune + les côtés de l'enveloppe.
  features: Array<{ geometry: unknown }>
  // Zone constructible (gabarit, WGS84) tracée en aplat vert sous le contour — servie AVANT le calcul.
  zoneConstructible?: unknown
  className?: string
}

export function PlanParcelle({ features, zoneConstructible, className }: PlanParcelleProps) {
  const vue = useMemo(() => {
    const rings: Ring[] = []
    for (const f of features) for (const r of ringsFromGeometry(f.geometry)) if (r && r.length >= 3) rings.push(r)
    if (!rings.length) return null
    const lons: number[] = [], lats: number[] = []
    for (const r of rings) for (const [lo, la] of r) { lons.push(lo); lats.push(la) }
    const lat0 = (Math.min(...lats) + Math.max(...lats)) / 2
    const lon0 = (Math.min(...lons) + Math.max(...lons)) / 2
    const KX = Math.cos((lat0 * Math.PI) / 180) * 111320, KY = 110540
    const enM = (r: Ring): [number, number][] => r.map(([lo, la]) => [(lo - lon0) * KX, (la - lat0) * KY])
    const ringsM = rings.map(enM)
    const closed = (r: [number, number][]) => (r.length > 1 && r[0][0] === r[r.length - 1][0] && r[0][1] === r[r.length - 1][1] ? r.slice(0, -1) : r)
    const polys = ringsM.map(closed)

    // bbox mètres
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity
    for (const p of polys) for (const [x, y] of p) { minX = Math.min(minX, x); maxX = Math.max(maxX, x); minY = Math.min(minY, y); maxY = Math.max(maxY, y) }
    const W = 760, H = 460, PAD = 48
    const dx = (maxX - minX) || 1, dy = (maxY - minY) || 1
    const s = Math.min((W - 2 * PAD) / dx, (H - 2 * PAD) / dy)
    const ox = (W - s * dx) / 2 - s * minX, oy = (H - s * dy) / 2 - s * minY
    // y écran inversé (nord en haut)
    const P = ([x, y]: [number, number]): [number, number] => [ox + s * x, H - (oy + s * y)]

    // côtés fusionnés : on relie les sommets presque alignés (> 18°), on garde les côtés > 6 m.
    type Cote = { a: [number, number]; b: [number, number]; lenM: number }
    const cotesParPoly: Cote[][] = polys.map((p) => {
      const n = p.length
      const ang = (a: [number, number], b: [number, number]) => Math.atan2(b[1] - a[1], b[0] - a[0])
      const seg: [number, number][] = []
      let start = 0
      for (let i = 1; i <= n; i++) {
        const a1 = ang(p[(i - 1) % n], p[i % n]), a2 = ang(p[i % n], p[(i + 1) % n])
        const dd = Math.abs(((a2 - a1 + Math.PI) % (2 * Math.PI)) - Math.PI)
        if (dd > (18 * Math.PI) / 180) { seg.push([start, i]); start = i }
      }
      const out: Cote[] = []
      for (const [a, b] of seg) {
        let len = 0
        for (let j = a; j < b; j++) len += Math.hypot(p[(j + 1) % n][0] - p[j % n][0], p[(j + 1) % n][1] - p[j % n][1])
        if (len < 6) continue
        out.push({ a: p[a % n], b: p[b % n], lenM: len })
      }
      return out
    })

    // zone constructible (gabarit) projetée avec le MÊME repère que la parcelle.
    const zcRings = ringsFromGeometry(zoneConstructible).filter((r) => r && r.length >= 3).map((r) => closed(enM(r)))

    return { W, H, polys, zcRings, P, cotesParPoly }
  }, [features, zoneConstructible])

  if (!vue) return <div className={className}>—</div>

  const { W, H, polys, zcRings, P, cotesParPoly } = vue
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={className ?? 'block h-auto w-full rounded-md'}
      style={{ background: '#0C100E' }} role="img" aria-label="Plan de la parcelle, zone constructible et longueur des côtés">
      {/* zone constructible (aplat vert plein) SOUS le contour de la parcelle */}
      {zcRings.map((p, i) => {
        const d = 'M ' + p.map((q) => P(q).map((n) => n.toFixed(1)).join(' ')).join(' L ') + ' Z'
        return <path key={`zc${i}`} d={d} fill="#4ADE80" fillOpacity={0.22} stroke="#4ADE80" strokeWidth={1} />
      })}
      {polys.map((p, i) => {
        const d = 'M ' + p.map((q) => P(q).map((n) => n.toFixed(1)).join(' ')).join(' L ') + ' Z'
        return <path key={`p${i}`} d={d} fill="none" stroke="#9AA79F" strokeWidth={1.6} strokeDasharray="5 3" />
      })}
      {/* légende */}
      <g transform={`translate(14 ${H - 16})`} fontSize={11} fill="#9AA79F">
        <rect x={0} y={-9} width={11} height={11} fill="#4ADE80" fillOpacity={0.3} stroke="#4ADE80" strokeWidth={0.8} />
        <text x={16} y={0}>Zone constructible</text>
        <line x1={150} y1={-4} x2={165} y2={-4} stroke="#9AA79F" strokeWidth={1.6} strokeDasharray="5 3" />
        <text x={170} y={0}>Limite de la parcelle</text>
      </g>
      {cotesParPoly.map((cs, pi) => cs.map((c, ci) => {
        const ma: [number, number] = [(c.a[0] + c.b[0]) / 2, (c.a[1] + c.b[1]) / 2]
        // décale l'étiquette vers l'extérieur (loin du centroïde du poly)
        const cen = polys[pi].reduce((acc, q) => [acc[0] + q[0], acc[1] + q[1]], [0, 0]).map((v) => v / polys[pi].length) as [number, number]
        const vx = ma[0] - cen[0], vy = ma[1] - cen[1], vl = Math.hypot(vx, vy) || 1
        const lab = P([ma[0] + (vx / vl) * 3.5, ma[1] + (vy / vl) * 3.5])
        return (
          <text key={`c${pi}-${ci}`} x={lab[0].toFixed(0)} y={(lab[1] + 4).toFixed(0)} textAnchor="middle"
            className="font-mono" fontSize={13} fill="#B8C4BC">{c.lenM.toFixed(1).replace('.', ',')} m</text>
        )
      }))}
    </svg>
  )
}
