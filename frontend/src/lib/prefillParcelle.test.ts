import { describe, expect, it, vi } from 'vitest'
import { consommerPrefillParcelle } from './prefillParcelle'

// FICHE-20-FIX-1 D15 — un outil ouvert depuis la fiche (Gabarit, Taxe d'aménagement) s'ouvre sur la
// parcelle de la fiche : le préremplissage est consommé une fois, puis remis à null.
describe('consommerPrefillParcelle', () => {
  it('désigne la parcelle de la fiche puis vide le préremplissage', () => {
    const designer = vi.fn(); const vider = vi.fn()
    expect(consommerPrefillParcelle('97415000AV0342', designer, vider)).toBe('97415000AV0342')
    expect(designer).toHaveBeenCalledWith('97415000AV0342')
    expect(vider).toHaveBeenCalled()
  })
  it('rien à faire sans préremplissage', () => {
    const designer = vi.fn(); const vider = vi.fn()
    expect(consommerPrefillParcelle(null, designer, vider)).toBeNull()
    expect(designer).not.toHaveBeenCalled()
  })
})
