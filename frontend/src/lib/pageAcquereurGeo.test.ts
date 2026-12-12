import { describe, expect, it } from 'vitest'
import { ringsOf, vuDuCiel, volume, scenarioVolume, pointsToStr, type GabaritGeo } from './pageAcquereurGeo'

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
  // deux plus grands côtés, cotés à leur longueur RÉELLE (servie par le back, en EPSG 2975).
  cotes: { segments: [
    { length_m: 25.6, a: [55.2899, -21.0101], b: [55.2901, -21.0101] },
    { length_m: 19.4, a: [55.2899, -21.0099], b: [55.2899, -21.0101] },
  ] },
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
  it('garde contour + zone + retraits + bâti en POINTILLÉS, sans repeindre les voisins (la photo suffit)', () => {
    const { shapes, labels } = vuDuCiel({ ...gab, reculRueM: 4 }, 760, 760)
    const kinds = shapes.map((s) => s.kind)
    expect(kinds).toContain('parcelle')
    expect(kinds).toContain('zone')
    expect(kinds).toContain('retrait')
    expect(kinds).toContain('bati')
    expect(kinds).not.toContain('voisin') // la photo aérienne montre déjà les voisins
    const bati = shapes.find((s) => s.kind === 'bati')!
    expect(bati.fill).toBe('none'); expect(bati.dash).toBe('5 4') // pointillés
    const txt = labels.map((l) => l.text)
    expect(txt).toContain('25,6 m'); expect(txt).toContain('19,4 m')
    expect(txt).toContain('4 m de la rue') // sur le côté de la voie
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
  it('extrude sol + bâti + voisins + rue, et ÉCRIT les hauteurs (égout, faîtage, maison actuelle)', () => {
    const { shapes, labels } = volume(gab, 760, 420)
    const kinds = new Set(shapes.map((s) => s.kind))
    expect(kinds.has('sol')).toBe(true)
    expect(kinds.has('toit')).toBe(true)
    expect(kinds.has('mur')).toBe(true)
    expect(shapes.some((s) => s.kind === 'rue' && s.line)).toBe(true) // rue en bande
    const txt = labels.map((l) => l.text)
    expect(txt).toContain("9 m à l'égout")
    expect(txt).toContain('12 m au faîtage')
    expect(txt.some((t) => t.startsWith('maison actuelle'))).toBe(true)
  })

  it('sans zone d’implantation, pas de volume vert (rien d’inventé)', () => {
    const sansZone: GabaritGeo = { ...gab, zoneImplantationGeoJSON: null }
    const verts = volume(sansZone).shapes.filter((s) => s.fill === '#4ADE80')
    expect(verts).toHaveLength(0)
  })
})

describe('scenarioVolume', () => {
  it('dessine la maison en gris et l’ajout en vert, borné dans la vignette', () => {
    for (const cle of ['piece', 'etage', 'maximum']) {
      const { shapes, w, h } = scenarioVolume(gab, cle)
      expect(shapes.some((s) => s.fill === '#A7AFA9')).toBe(true) // maison grise
      expect(shapes.some((s) => s.fill === '#4ADE80')).toBe(true) // ajout vert
      for (const s of shapes) for (const [x, y] of s.points) {
        expect(x).toBeGreaterThanOrEqual(-0.5); expect(x).toBeLessThanOrEqual(w + 0.5)
        expect(y).toBeGreaterThanOrEqual(-0.5); expect(y).toBeLessThanOrEqual(h + 0.5)
      }
    }
  })
})

describe('pointsToStr', () => {
  it('formate pour l’attribut points d’un polygone SVG', () => {
    expect(pointsToStr([[1.234, 5.678], [9, 10]])).toBe('1.2,5.7 9.0,10.0')
  })
})
