import { describe, expect, it } from 'vitest'
import { motifTuileSdp } from './tuileSdp'

// FICHE-20-FIX-2 (3) — même cause que le Dossier (faits_parcelle.motif_tuile_sdp).
describe('motifTuileSdp', () => {
  it('zone à urbaniser fermée', () => {
    expect(motifTuileSdp({ fermeture_au: true, zone_lib: '1AUmut' })).toEqual({ v: 'non calculé', s: 'zone à urbaniser fermée (1AUmut)' })
  })
  it('sinon rien', () => { expect(motifTuileSdp({ fermeture_au: false })).toBeNull() })
})
