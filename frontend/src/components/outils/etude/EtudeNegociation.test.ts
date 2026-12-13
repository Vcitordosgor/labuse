import { describe, expect, it } from 'vitest'
import type { EtudePayload, EtudePdfIn, EtudeVariante } from '../../../lib/api'
import { chercherStationnement, retouche, signature, couches, bilan, montantCentimes } from './negociation'

const source: EtudePdfIn = {
  idus: ['a', 'b'], type_projet: 'collectif', stationnement: 'sous_sol', niveaux_sous_sol: 1,
  revision_id: 'ER-ancienne', scenario_ref: 'optimisation',
  programme: { mode: 'saisi', lignes: [{ type: 'T2', nombre: 2, surface_m2: 46.6, varangue_m2: 9 }] },
}
const plan = {
  programme: { surface_tenue_m2: 93.2 }, resume: { logements: 2, sdp_m2: 100 }, stationnement: { places: 4 },
  decision: { plan: 2, coherent: true }, geojson: { features: [{ properties: { kind: 'place_ss' } }] },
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

describe('Bilan chiffré de la révision', () => {
  it('arrondit une seule fois par ligne et conserve le déficit', () => {
    const demi = { ...plan, programme: { ...plan.programme, surface_tenue_m2: 1.5 } }
    expect(bilan(demi, ['0,01', '0', '0', '1', '0'])).toEqual({
      recettes: 0.02, cout: 1, solde: -0.98, disponibleCentimes: 2,
    })
  })
  it('écarte du prix un ancien sous-sol sans preuve de la desserte depuis la rue', () => {
    const ancien = { ...plan, stationnement: { ...plan.stationnement, mode: 'sous_sol' as const } }
    expect(bilan(ancien, Array(5).fill('1'))).toBeNull()
  })
  it('garde une quantité ou un compte inconnu vide', () => {
    expect(bilan({ ...plan, resume: {} } as EtudeVariante, Array(5).fill('1'))).toBeNull()
    expect(bilan({ ...plan, programme: { ...plan.programme, surface_tenue_m2: null } }, Array(5).fill('1'))).toBeNull()
    for (const texte of ['', '1.234', '-1', '1e4', 'NaN']) expect(montantCentimes(texte)).toBeNull()
    expect(montantCentimes('10,01')).toBe(1001)
  })
  it('détache le prix de la solution retouchée', () => {
    const h = { revision_id: 'ER-ancienne', scenario_ref: 'optimisation', vente_m2: '1',
      travaux_m2: '1', parking_place: '1', foncier: '0', autres: '0', source: 'Essai' }
    expect(retouche({ ...source, annexe_economique: h }, 'profondeur', 10)).not.toHaveProperty('annexe_economique')
  })
})

it('compare les quatre parkings et exclut le plus grand plan si un contrôle échoue', async () => {
  const essais: string[] = []
  const resultat = await chercherStationnement({ idus: ['a'], programme: { mode: 'maximum' } }, async demande => {
    const logements = 10 + essais.length
    const variante = {
      ...plan, role: 'votre_programme', ref: 'votre_programme',
      resume: { logements }, decision: { plan: logements, coherent: true, sous_sol_a_confier: true },
      stationnement: { mode: demande.stationnement, prix_sous_reserve: demande.stationnement === 'sous_sol' },
      controles: demande.niveaux_sous_sol === 2 ? [{ resultat: 'Échoué' }] : [],
    }
    return { revision_id: 'ER-' + logements, variantes: [variante] } as unknown as EtudePayload
  }, new AbortController().signal, nom => essais.push(nom))
  expect(essais).toEqual(['Surface', 'RDC sous immeuble', 'Un sous-sol', 'Deux sous-sols'])
  expect(resultat.selection.demande.niveaux_sous_sol).toBe(1)
  expect(resultat.selection.resultat.revision_id).toBe('ER-13')
})

it('écarte le plan à plat du prix quand le terrain ne le permet pas', async () => {
  const resultat = await chercherStationnement({ idus: ['a'], programme: { mode: 'maximum' } }, async demande => {
    const retenu = demande.stationnement === 'aerien'
    const logements = retenu ? 8 : 35
    return {
      revision_id: 'ER-' + logements,
      reserve_terrain: retenu ? undefined : 'Terrassement hors borne',
      comparaison_terrain: { maximum_reglementaire: 35, capacite_terrain: retenu ? 8 : null },
      variantes: [{ ...plan, role: 'votre_programme', ref: 'votre_programme',
        resume: { logements }, decision: { plan: logements, coherent: true },
        stationnement: { mode: demande.stationnement, prix_sous_reserve: true } }],
    } as unknown as EtudePayload
  }, new AbortController().signal, () => {})
  expect(resultat.selection.resultat.revision_id).toBe('ER-8')
})
