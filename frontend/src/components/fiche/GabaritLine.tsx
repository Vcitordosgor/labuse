import { useQuery } from '@tanstack/react-query'
import { getGabarit, type GabGeom } from '../../lib/api'
import { fmtInt } from '../../lib/format'
import { Vigilance } from './primitives'
import { Chargement } from '../Loading'

// Tiroir §10 Potentiel — ligne « Gabarit réglementaire » (GABARIT-2). Réutilise les primitives
// .fiche-v6 (FactRow/PorteOutil/Vigilance), aucun redesign. La hauteur PLU vit en §4 Urbanisme :
// le tiroir la CITE (source « §4 Urbanisme »), ne la redéclare pas. Mini-plan 2D = SVG des géométries
// servies (contour / retraits / zone / exclusion), sans carte ni recalcul.

const C_ZONE = '#36c99a'
const C_RETRAIT = '#e0a44a'
const C_EXCL = '#e8491d'

function* rings(geom: GabGeom): Generator<number[][]> {
  if (!geom) return
  const co = (geom as { coordinates: unknown }).coordinates
  if (geom.type === 'Polygon') {
    for (const r of co as number[][][]) yield r
  } else if (geom.type === 'MultiPolygon') {
    for (const poly of co as number[][][][]) for (const r of poly) yield r
  }
}

/** Mini-plan 2D des géométries réglementaires servies (schéma, pas une carte). */
function MiniPlan({ contour, zone, retrait, excl }: {
  contour?: GabGeom; zone?: GabGeom; retrait?: GabGeom; excl?: GabGeom
}) {
  const W = 150, H = 110, PAD = 6
  let minx = 1e9, miny = 1e9, maxx = -1e9, maxy = -1e9
  for (const g of [contour, zone, retrait, excl]) {
    for (const r of rings(g ?? null)) for (const [x, y] of r) {
      minx = Math.min(minx, x); miny = Math.min(miny, y)
      maxx = Math.max(maxx, x); maxy = Math.max(maxy, y)
    }
  }
  if (minx > maxx) return null
  const sx = (W - 2 * PAD) / Math.max(maxx - minx, 1e-9)
  const sy = (H - 2 * PAD) / Math.max(maxy - miny, 1e-9)
  const s = Math.min(sx, sy)
  const px = (x: number) => PAD + (x - minx) * s
  const py = (y: number) => H - PAD - (y - miny) * s   // flip : lat vers le haut
  const path = (g?: GabGeom) => {
    let d = ''
    for (const r of rings(g ?? null)) {
      d += 'M' + r.map(([x, y]) => `${px(x).toFixed(1)},${py(y).toFixed(1)}`).join('L') + 'Z'
    }
    return d
  }
  return (
    <svg data-gabarit-miniplan viewBox={`0 0 ${W} ${H}`} width={W} height={H}
      className="rounded-md border border-line-2 bg-surface-3/40" role="img"
      aria-label="Plan de la zone d'implantation réglementaire">
      {retrait && <path d={path(retrait)} fill={C_RETRAIT} fillOpacity={0.3} stroke="none" />}
      {excl && <path d={path(excl)} fill={C_EXCL} fillOpacity={0.45} stroke="none" />}
      {zone && <path d={path(zone)} fill={C_ZONE} fillOpacity={0.55} stroke={C_ZONE} strokeWidth={0.6} />}
      {contour && <path d={path(contour)} fill="none" stroke="#9aa0a6" strokeWidth={0.8} strokeDasharray="3 1.5" />}
    </svg>
  )
}

export function GabaritLine({ idu }: { idu: string }) {
  const q = useQuery({ queryKey: ['gabarit', idu], queryFn: () => getGabarit(idu), retry: false })
  const r = q.data

  if (!q.isLoading && !q.isError && r?.status !== 'ok' && r?.status !== 'incomplete') return null

  return (
    <div data-gabarit-fiche className="flex flex-col gap-2 rounded-lg border border-line-2 bg-surface-2/60 p-2.5">
      <p className="label-caps text-[9.5px] text-txt-dim">Gabarit réglementaire</p>
      {q.isLoading && <Chargement variant="inline" label="Calcul…" />}
      {q.isError && <span className="text-[11px] text-st-ecartee">Gabarit indisponible.</span>}
      {r && r.status === 'incomplete' && (
        <Vigilance title="Calcul incomplet — donnée réglementaire manquante">
          {(r.validationErrors?.[0] ?? r.message ?? '')}
        </Vigilance>
      )}
      {r && r.status === 'ok' && (
        /* FICHES-V9 (LOT D, planche Potentiel) — dessin à GAUCHE, à DROITE : le chiffre en grand
            (« N m² de zone d'implantation ») puis la LÉGENDE (3 lignes). La hauteur max et le plafond
            d'emprise vivent uniquement en §4 Urbanisme. */
        <div className="flex items-center gap-3.5">
          <div className="flex-none">
            <MiniPlan contour={r.contourGeoJSON} zone={r.zoneImplantationGeoJSON}
              retrait={r.retraitsGeoJSON} excl={r.exclusionsGeoJSON} />
          </div>
          <div className="flex min-w-0 flex-col gap-2.5">
            <div>
              <div className="text-[22px] font-bold leading-tight text-txt-hi">{fmtInt(r.zoneImplantationM2)} m²</div>
              <div className="text-[12px] text-txt-dim">de zone d'implantation</div>
            </div>
            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-2 text-[12px] text-txt"><span className="flex-none" style={{ width: 10, height: 10, borderRadius: 2, background: C_ZONE }} />Zone d'implantation</div>
              <div className="flex items-center gap-2 text-[12px] text-txt"><span className="flex-none" style={{ width: 10, height: 10, borderRadius: 2, background: C_RETRAIT }} />Reculs</div>
              <div className="flex items-center gap-2 text-[12px] text-txt"><span className="flex-none" style={{ width: 10, height: 10, borderRadius: 2, background: '#070A09', border: '1px solid #8A968F' }} />Bâti existant</div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
