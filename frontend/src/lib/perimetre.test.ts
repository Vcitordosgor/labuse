import { describe, expect, it } from 'vitest'
import { countActiveFilters, filtersFromHash, filtersToHash } from './filters'
import { EMPTY_FILTERS, type Filters } from '../store/useApp'

// PERIMETRE-1 — gardes du filtre « Périmètre » côté front (sans réseau) : l'adresse, le point et le
// rayon font l'aller-retour dans le lien partagé, et le périmètre compte pour UN seul filtre actif.
const PERIM: Filters = {
  ...EMPTY_FILTERS,
  perimetreAdresse: '12 rue de Paris, Saint-Denis',
  perimetreLon: 55.4481,
  perimetreLat: -20.8823,
  perimetreRayon: 2000,
}

describe('filtre Périmètre — lien partagé et compteur (PERIMETRE-1)', () => {
  it("l'adresse, le point et le rayon font l'aller-retour dans le lien", () => {
    const back = filtersFromHash(filtersToHash(PERIM, null))
    expect(back).not.toBeNull()
    expect(back!.filters.perimetreAdresse).toBe('12 rue de Paris, Saint-Denis')
    expect(back!.filters.perimetreLon).toBe(55.4481)
    expect(back!.filters.perimetreLat).toBe(-20.8823)
    expect(back!.filters.perimetreRayon).toBe(2000)
  })

  it('le périmètre compte pour un seul filtre actif (pas trois)', () => {
    expect(countActiveFilters(EMPTY_FILTERS)).toBe(0)
    expect(countActiveFilters(PERIM)).toBe(1)
    // et s'ajoute normalement aux autres filtres
    expect(countActiveFilters({ ...PERIM, surfaceMin: 500 })).toBe(countActiveFilters({ ...EMPTY_FILTERS, surfaceMin: 500 }) + 1)
  })

  it('un périmètre incomplet (sans rayon) ne compte pas', () => {
    expect(countActiveFilters({ ...PERIM, perimetreRayon: null })).toBe(0)
  })
})
