import { describe, expect, it } from 'vitest'
import type { Fiche } from '../../lib/types'
import { referencesFiche } from './referencesFiche'

describe('Références des enrichissements', () => {
  it('conserve les sources imbriquées et leurs millésimes sans inventer de date', () => {
    const f = {
      fiscalite: { source: 'DGFiP REI', millesime: '2025' },
      le_bien: { source_bati: 'IGN', emprise_source: 'IGN', cosia_couverture: { source: 'CoSIA', millesime: '2025' } },
      sols: { source: 'BRGM', liste: [{ source: 'Inventaire local' }] },
    } as unknown as Fiche
    expect(referencesFiche(f)).toEqual(expect.arrayContaining([
      { section: 'Fiscalité et dispositifs', source: 'DGFiP REI', millesime: '2025' },
      { section: 'Terrain et bâti', source: 'CoSIA', millesime: '2025' },
      { section: 'Risques et environnement', source: 'Inventaire local', millesime: null },
    ]))
    expect(referencesFiche(f).filter(r => r.source === 'IGN')).toHaveLength(1)
  })
})
