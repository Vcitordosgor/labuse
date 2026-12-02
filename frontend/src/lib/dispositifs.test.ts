import { describe, expect, it } from 'vitest'
import { estLigneErCascade, frrClasse, frrVerdict, libellePlusGrave } from './dispositifs'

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

describe('estLigneErCascade', () => {
  it('retire la ligne ER figée de la cascade', () => {
    expect(estLigneErCascade({ layer: 'prescription_plu', detail: "Emplacement réservé : ER - Mise à l'alignement" })).toBe(true)
  })
  it('garde les autres prescriptions', () => {
    expect(estLigneErCascade({ layer: 'prescription_plu', detail: 'Prescription PLU : Périmètre transport en commun' })).toBe(false)
  })
})

describe('libellePlusGrave', () => {
  it('zone rouge', () => {
    expect(libellePlusGrave({ libelle: 'PPR inondation — zone rouge sur plus de 99 % de la parcelle', gravite: 5 }))
      .toBe('le plus grave : PPR inondation · zone rouge')
  })
  it('aléa moyen', () => {
    expect(libellePlusGrave({ libelle: 'Aléa mouvement de terrain — niveau moyen sur 26 % de la parcelle', gravite: 3 }))
      .toBe('le plus grave : Aléa mouvement de terrain · moyen')
  })
  it('rien', () => { expect(libellePlusGrave(null)).toBe('aucun relevé') })
})
