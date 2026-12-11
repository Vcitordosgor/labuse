import { describe, expect, it } from 'vitest'
import type { EtudePdfIn, EtudeVariante } from '../../../lib/api'
import { retouche, signature, couches, bilan } from './negociation'

const source: EtudePdfIn = {
  idus: ['a', 'b'], type_projet: 'collectif', stationnement: 'sous_sol', niveaux_sous_sol: 1,
  revision_id: 'ER-ancienne', scenario_ref: 'optimisation',
  programme: { mode: 'saisi', lignes: [{ type: 'T2', nombre: 2, surface_m2: 46.6, varangue_m2: 9 }] },
}
const plan = {
  programme: { surface_tenue_m2: 93.2 }, resume: { sdp_m2: 100 }, stationnement: { places: 4 },
  decision: { coherent: true }, geojson: { features: [{ properties: { kind: 'place_ss' } }] },
} as unknown as EtudeVariante

describe('Essai contrôlé', () => {
  it('ne transmet ni l’ancienne révision ni un sous-sol résiduel', () => {
    const autre = retouche(source, 'parking')
    expect(signature(autre)).toEqual(signature(source))
    expect(autre.stationnement).toBe('aerien')
    expect(autre).not.toHaveProperty('revision_id')
    expect(autre).not.toHaveProperty('niveaux_sous_sol')
    expect(source.revision_id).toBe('ER-ancienne')
    expect(source.niveaux_sous_sol).toBe(1)
  })
  it('refuse les profondeurs que le moteur écrêterait', () => {
    for (const n of [7.9, NaN, 20.1]) expect(() => retouche(source, 'profondeur', n)).toThrow()
    expect(retouche(source, 'profondeur', 9.6).hypotheses?.profondeur_m).toBe(9.6)
  })
  it('ne montre que les couches disponibles', () => {
    expect(couches('Stationnement', plan)).toEqual(['place_ss'])
    expect(couches('Stationnement vélo', plan)).toEqual([])
    expect(couches('PPR', plan)).toEqual([])
  })
  it('ne calcule aucun solde implicite', () => {
    expect(bilan(plan, ['100', '100', '0', '', '0'])).toBeNull()
    expect(bilan(plan, ['100', '100', '0', '0', '0'])?.solde).toBe(-680)
    expect(bilan(plan, ['2000', '1000', '3000', '25000', '5000'])?.solde).toBe(44400)
    expect(bilan({ ...plan, decision: undefined }, ['2000', '1000', '3000', '0', '0'])).toBeNull()
  })
})
