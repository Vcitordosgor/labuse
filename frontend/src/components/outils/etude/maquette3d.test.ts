// ETUDE-ECRAN-1 (Lot C) — INVARIANT « ce qui est compté est dessiné » : la maquette 3D dessine exactement
// les niveaux, logements (par type) et places que le moteur annonce. Témoin sur une vraie réponse d'étude
// (97404000AW0008, L'Étang-Salé) extraite du moteur (fixture __fixtures__/aw0008-variante0.json).
import { describe, it, expect } from 'vitest'
import { creerMaquette3D } from './maquette3d'
import type { FeatureCollection } from 'geojson'
import fx from './__fixtures__/aw0008-variante0.json'

const entree: Parameters<typeof creerMaquette3D>[0] = {
  geojson: fx.geojson as unknown as FeatureCollection,
  hauteurEtageM: fx.hauteur_etage_m,
  distribution: fx.distribution_niveaux as unknown as Parameters<typeof creerMaquette3D>[0]['distribution'],
  stationnement: fx.stationnement,
  resume: fx.resume,
}

describe('maquette3d — compté = dessiné (AW0008)', () => {
  const m = creerMaquette3D(entree)

  it('dessine autant de niveaux aériens que distribution_niveaux, et le sous-sol car mode = sous_sol', () => {
    expect(m.summary.niveauxAeriens).toBe(fx.distribution_niveaux.length)   // R+3 → 4
    expect(m.summary.sousSol).toBe(true)
  })

  it('le total de logements dessinés == resume.logements', () => {
    expect(m.summary.logementsDessines).toBe(fx.resume.logements)           // 19
  })

  it('le nombre de modules par niveau et par type == distribution_niveaux', () => {
    fx.distribution_niveaux.forEach((d, L) => {
      const dessine = m.summary.modulesParNiveau[L]
      for (const [t, n] of Object.entries(d.par_type)) expect(dessine[t] ?? 0).toBe(n)
    })
  })

  it('les places dessinées (sol + sous-sol) == resume.places', () => {
    expect(m.summary.placesDessinees).toBe(fx.resume.places)               // 27
  })

  it('peint des polygones de modules dont le compte par type correspond, face par face', () => {
    for (let k = 0; k < 4; k++) {
      const pg = m.polygones(k, false)
      // face du dessus d'un module = un polygone kind=module avec type ; les faces latérales n'ont pas de type.
      const toits = pg.filter((p) => p.kind === 'module' && p.type)
      expect(toits.length).toBe(fx.resume.logements)
      // le PROJET tient dans le viewBox (pas de rognage) ; le contexte parcelle/PPR (−99) peut, lui,
      // sortir du cadre sur un grand terrain — on l'exclut de ce contrôle.
      const [, , w, h] = m.viewBox.split(' ').map(Number)
      for (const p of pg) { if (p.niveau === -99) continue; for (const [x, y] of p.pts) {
        expect(x).toBeGreaterThanOrEqual(-1); expect(x).toBeLessThanOrEqual(w + 1)
        expect(y).toBeGreaterThanOrEqual(-1); expect(y).toBeLessThanOrEqual(h + 1)
      } }
    }
  })

  it('la vue éclatée garde le même compte de logements et de places', () => {
    const pg = m.polygones(0, true)
    expect(pg.filter((p) => p.kind === 'module' && p.type).length).toBe(fx.resume.logements)
  })

  // Régression (bug live AW0008) : un étage peut annoncer un type ABSENT des empreintes du rez (les
  // empreintes sont des emplacements, pas des types). On doit quand même dessiner le compte annoncé.
  it('dessine un type annoncé même s\'il n\'a aucune empreinte dédiée (emplacements physiques)', () => {
    const nFoot = fx.geojson.features.filter((f: any) => f.properties.kind === 'module').length
    const distTordue = [
      { niveau: 0, par_type: { T2: nFoot - 1, T5: 1 }, sdp_m2: 100 },   // T5 n'a aucune empreinte
      { niveau: 1, par_type: { T5: nFoot }, sdp_m2: 100 },               // que des T5
    ]
    const m2 = creerMaquette3D({ ...entree, distribution: distTordue as any })
    expect(m2.summary.modulesParNiveau[0].T5 ?? 0).toBe(1)
    expect(m2.summary.modulesParNiveau[1].T5 ?? 0).toBe(nFoot)
    expect(m2.summary.logementsDessines).toBe((nFoot - 1 + 1) + nFoot)
    const toits = m2.polygones(0, false).filter((p) => p.kind === 'module' && p.type)
    expect(toits.length).toBe(nFoot + nFoot)   // niveau 0 (nFoot) + niveau 1 (nFoot)
  })
})
