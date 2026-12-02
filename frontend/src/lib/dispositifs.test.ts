import { describe, expect, it } from 'vitest'
import { frrClasse, frrVerdict } from './dispositifs'

// FICHE-20-FIX-1 A1 — France Ruralités n'est affiché que si la commune y est classée.
describe('frrClasse', () => {
  it('Le Port (hors) : pas de FRR', () => {
    expect(frrClasse({ classement: 'hors', libelle: 'Commune hors zone (non classée).' })).toBeNull()
    expect(frrVerdict({ classement: 'hors', libelle: 'x' })).toBeNull()
  })
  it('commune classée en partie : FRR « en partie »', () => {
    expect(frrClasse({ classement: 'partie', libelle: 'x' })).toBe('partie')
    expect(frrVerdict({ classement: 'partie', libelle: 'x' })).toBe('France Ruralités (FRR, commune classée en partie)')
  })
  it('commune classée en totalité', () => {
    expect(frrVerdict({ classement: 'totalite', libelle: 'x' })).toBe('France Ruralités (FRR)')
  })
  it('absent', () => { expect(frrClasse(undefined)).toBeNull() })
})
