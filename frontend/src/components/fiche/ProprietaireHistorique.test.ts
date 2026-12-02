import { describe, expect, it } from 'vitest'
import { nbAnciensProprietaires } from './ProprietaireHistorique'

// FICHE-20-FIX-1 A5 — on compte les propriétaires réels, pas les années (BD0821 : 8 millésimes, 1 ancien).
const m = (millesime: number, siren: string, denomination: string) =>
  ({ millesime, siren, denomination, est_proprietaire: true, role_titulaire: null })

describe('nbAnciensProprietaires', () => {
  it('BD0821 : DOUL 2019-2021 puis SCI ANBIAZ 2022-2026 → 1 ancien propriétaire', () => {
    const h = { n_millesimes: 8, millesimes: [2019, 2020, 2021].map((a) => m(a, '429449291', 'DOUL'))
      .concat([2022, 2023, 2024, 2025, 2026].map((a) => m(a, '827887522', 'SCI ANBIAZ'))) }
    expect(nbAnciensProprietaires(h as never)).toBe(1)
  })
  it('A → B → A : 1 ancien (B), l\'actuel exclu', () => {
    const h = { n_millesimes: 3, millesimes: [m(2019, '1', 'A'), m(2020, '2', 'B'), m(2021, '1', 'A')] }
    expect(nbAnciensProprietaires(h as never)).toBe(1)
  })
  it('un seul propriétaire → 0', () => {
    const h = { n_millesimes: 2, millesimes: [m(2019, '1', 'A'), m(2020, '1', 'A')] }
    expect(nbAnciensProprietaires(h as never)).toBe(0)
  })
})
