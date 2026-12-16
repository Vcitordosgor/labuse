import { describe, expect, it } from 'vitest'
import { phraseSansPropriete } from './ModulePanel'

// RESTES-1216 (b) — 4C IMMOBILIER : 0 en propriété, 3 en gestion (prod 16/12/2026).
describe('Scan patrimoine — société sans parcelle en propriété', () => {
  it('3 en gestion → le dit', () => {
    expect(phraseSansPropriete({ propriete: { recensees: 0 }, gestion: { recensees: 3 }, autres: { recensees: 0 } }))
      .toBe('aucune parcelle en propriété · 3 en gestion')
  })
  it('gestion + autres droits', () => {
    expect(phraseSansPropriete({ gestion: { recensees: 2 }, autres: { recensees: 1 } }))
      .toBe('aucune parcelle en propriété · 2 en gestion · 1 avec un autre droit')
  })
  it('rien du tout → null (message « aucune parcelle » d\'origine)', () => {
    expect(phraseSansPropriete({ gestion: { recensees: 0 }, autres: { recensees: 0 } })).toBeNull()
    expect(phraseSansPropriete(undefined)).toBeNull()
  })
})
