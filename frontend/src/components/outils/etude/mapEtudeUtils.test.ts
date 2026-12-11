import { expect, it } from 'vitest'
import type { Feature } from 'geojson'
import { projetParNiveau } from './mapEtudeUtils'

it('conserve le retrait de l’étage et ne fabrique pas les étages absents', () => {
  const dalle = (n: number, x: number): Feature => ({
    type: 'Feature', properties: { kind: 'dalle', niveau: n },
    geometry: { type: 'Polygon', coordinates: [[[0,0],[x,0],[0,x],[0,0]]] },
  })
  const bas = dalle(0, 10), haut = dalle(1, 6)
  const fc = projetParNiveau({ type: 'FeatureCollection', features: [
    { ...bas, properties: { kind: 'batiment_emprise' } }, bas, haut, dalle(-1, 12),
  ] }, 3)
  expect(fc.features.map(f => f.geometry)).toEqual([bas.geometry, haut.geometry])
  expect(fc.features.map(f => [f.properties?.base, f.properties?.top])).toEqual([[0, 3], [3, 6]])
})
