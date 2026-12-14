import { describe, expect, it } from 'vitest'
import { description, initial, valide } from './ProgrammeCommande'

describe('Programme commandé', () => {
  it('ne confond pas le total des appartements et la part de villas', () => {
    const p = initial('collectif_villas')
    expect(valide(p)).toBe(true)
    expect(valide({ ...p, part_villas: 0 })).toBe(false)
    expect(valide({ ...p, parts: { T2: 90 } })).toBe(false)
    expect(description(p)).toContain('10 % du total')
  })
  it('distingue la surface demandée et une hypothèse du catalogue', () => {
    const p = { ...initial('collectif'), parts: { T2: 47.5, T3: 52.5 }, surfaces: { T2: 42 } }
    expect(valide(p)).toBe(true)
    expect(description(p)).toContain('70 m² estimés')
    expect(description(p)).not.toContain('42 m² estimés')
    expect(valide({ ...p, surfaces: { T2: 0 } })).toBe(false)
    expect(valide({ ...p, parts: { T2: 35.55, T3: 64.45 } })).toBe(false)
  })
})
