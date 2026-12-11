import { describe, expect, it } from 'vitest'
import { ringsOf, vuDuCiel, volume, pointsToStr, type GabaritGeo } from './pageAcquereurGeo'

// Un carré ~20 m de côté autour de Saint-Paul, avec une zone d'implantation réduite (reculs) et un
// petit bâti. Valeurs géographiques plausibles ; on vérifie que la projection RESTE bornée et
// honnête (on ne dessine que ce qui est fourni).
const square = (cx: number, cy: number, d: number): number[][] => {
  const k = d / 2 / 111_320
  return [[cx - k, cy - k], [cx + k, cy - k], [cx + k, cy + k], [cx - k, cy + k], [cx - k, cy - k]]
}

const gab: GabaritGeo = {
  contourGeoJSON: { type: 'Polygon', coordinates: [square(55.29, -21.01, 20)] },
  zoneImplantationGeoJSON: { type: 'Polygon', coordinates: [square(55.29, -21.01, 12)] },
  retraitsGeoJSON: { type: 'FeatureCollection', features: [{ geometry: { type: 'Polygon', coordinates: [square(55.29, -21.01, 16)] }, properties: {} }] },
  batiExistantGeoJSON: { type: 'FeatureCollection', features: [{ geometry: { type: 'Polygon', coordinates: [square(55.29, -21.01, 8)] }, properties: { hauteur_m: 5.3 } }] },
  voisinsGeoJSON: { type: 'FeatureCollection', features: [{ geometry: { type: 'Polygon', coordinates: [square(55.2904, -21.0104, 8)] }, properties: { hauteur_m: 6 } }] },
  voie: { geometry: { type: 'LineString', coordinates: [[55.2894, -21.0106], [55.2906, -21.0106]] }, largeur_m: 5 },
  cotes: { largeur_m: 19.4, longueur_m: 25.6 },
  hauteurReglementaireM: 12,
  hauteurEgoutM: 9,
  bati: { hauteur_faitage_m: 5.3 },
}

describe('ringsOf', () => {
  it('extrait l’anneau extérieur d’un Polygon et d’un MultiPolygon', () => {
    expect(ringsOf({ type: 'Polygon', coordinates: [square(0, 0, 10)] })).toHaveLength(1)
    expect(ringsOf({ type: 'MultiPolygon', coordinates: [[square(0, 0, 10)], [square(1, 1, 10)]] })).toHaveLength(2)
    expect(ringsOf(null)).toEqual([])
  })
})

describe('vuDuCiel', () => {
  it('projette parcelle + zone + retraits + bâti + voisins + rue, tout borné dans le cadre', () => {
    const { shapes, labels, w, h } = vuDuCiel(gab, 760, 760)
    const kinds = shapes.map((s) => s.kind)
    expect(kinds).toContain('parcelle')
    expect(kinds).toContain('zone')
    expect(kinds).toContain('retrait')
    expect(kinds).toContain('bati')
    expect(kinds).toContain('voisin')   // bâtiments voisins BD TOPO
    expect(kinds).toContain('rue')      // la voie la plus proche
    for (const s of shapes) for (const [x, y] of s.points) {
      expect(x).toBeGreaterThanOrEqual(0); expect(x).toBeLessThanOrEqual(w)
      expect(y).toBeGreaterThanOrEqual(0); expect(y).toBeLessThanOrEqual(h)
    }
    // les cotes du terrain apparaissent en labels
    const txt = labels.map((l) => l.text)
    expect(txt).toContain('25,6 m'); expect(txt).toContain('19,4 m')
  })

  it('la rue est une POLYLIGNE, pas un polygone', () => {
    const rue = vuDuCiel(gab).shapes.find((s) => s.kind === 'rue')
    expect(rue?.line).toBe(true)
  })

  it('le contour de parcelle est dessiné PAR-DESSUS (dernier)', () => {
    const { shapes } = vuDuCiel(gab)
    expect(shapes[shapes.length - 1].kind).toBe('parcelle')
  })

  it('ne dessine RIEN sans contour (jamais de forme inventée)', () => {
    expect(vuDuCiel({}, 760, 760).shapes).toEqual([])
  })

  it('s’aligne sur la bbox de l’ortho quand elle est fournie (projection mercator)', () => {
    const merc = (lon: number, lat: number) => [6378137 * (lon * Math.PI) / 180, 6378137 * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))]
    const [cx, cy] = merc(55.29, -21.01)
    const bb = [cx - 40, cy - 40, cx + 40, cy + 40]
    const { shapes } = vuDuCiel({ ...gab, fondBbox3857: bb }, 760, 760)
    const parcelle = shapes.find((s) => s.kind === 'parcelle')!
    // le centre de la parcelle doit tomber au centre du cadre (±quelques px)
    const cxs = parcelle.points.map((p) => p[0])
    expect((Math.min(...cxs) + Math.max(...cxs)) / 2).toBeGreaterThan(360)
    expect((Math.min(...cxs) + Math.max(...cxs)) / 2).toBeLessThan(400)
  })
})

describe('volume', () => {
  it('extrude le volume vert et le bâti gris, bornés dans le cadre', () => {
    const { shapes, w, h } = volume(gab, 760, 420)
    const kinds = new Set(shapes.map((s) => s.kind))
    expect(kinds.has('sol')).toBe(true)
    expect(kinds.has('toit')).toBe(true)
    expect(kinds.has('mur')).toBe(true)
    for (const s of shapes) for (const [x, y] of s.points) {
      expect(x).toBeGreaterThanOrEqual(-0.01); expect(x).toBeLessThanOrEqual(w + 0.01)
      expect(y).toBeGreaterThanOrEqual(-0.01); expect(y).toBeLessThanOrEqual(h + 0.01)
    }
  })

  it('sans zone d’implantation, pas de volume vert (rien d’inventé)', () => {
    const sansZone: GabaritGeo = { ...gab, zoneImplantationGeoJSON: null }
    const verts = volume(sansZone).shapes.filter((s) => s.fill === '#4ADE80')
    expect(verts).toHaveLength(0)
  })
})

describe('pointsToStr', () => {
  it('formate pour l’attribut points d’un polygone SVG', () => {
    expect(pointsToStr([[1.234, 5.678], [9, 10]])).toBe('1.2,5.7 9.0,10.0')
  })
})
