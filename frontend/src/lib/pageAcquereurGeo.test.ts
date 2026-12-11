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
  it('projette parcelle + zone + retraits + bâti, tout borné dans le cadre', () => {
    const { shapes, w, h } = vuDuCiel(gab, 760, 330)
    const kinds = shapes.map((s) => s.kind)
    expect(kinds).toContain('parcelle')
    expect(kinds).toContain('zone')
    expect(kinds).toContain('retrait')
    expect(kinds).toContain('bati')
    for (const s of shapes) for (const [x, y] of s.points) {
      expect(x).toBeGreaterThanOrEqual(0); expect(x).toBeLessThanOrEqual(w)
      expect(y).toBeGreaterThanOrEqual(0); expect(y).toBeLessThanOrEqual(h)
    }
  })

  it('le contour de parcelle est dessiné PAR-DESSUS (dernier)', () => {
    const { shapes } = vuDuCiel(gab)
    expect(shapes[shapes.length - 1].kind).toBe('parcelle')
  })

  it('ne dessine RIEN sans contour (jamais de forme inventée)', () => {
    expect(vuDuCiel({}, 760, 330).shapes).toEqual([])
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
