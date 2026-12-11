// ETUDE-ECRAN-1 (bug 3D bande plate) — garde-fou d'AXONOMÉTRIE : sur chaque face et chaque gabarit,
// (1) le bâtiment a une HAUTEUR dessinée non négligeable (volume/étages visibles, jamais une bande plate),
// (2) aucune face ne dégénère en bande étroite, et (3) la vue ÉCLATÉE écarte nettement les niveaux (image
// différente de l'assemblé). Témoins = vraies réponses du moteur, formes variées : la 4-parcelles
// L'Étang-Salé (27 logts, dalle plate en L — qui déclenchait le bug), AW0008 (compact R+3), une GRANDE
// parcelle (34 logts R+1) et une parcelle en forte PENTE (R+0, un seul niveau aérien).
import { describe, it, expect } from 'vitest'
import { creerMaquette3D } from './maquette3d'
import type { FeatureCollection } from 'geojson'
import fx4 from './__fixtures__/etangsale-4parc-27logts.json'
import fxAW from './__fixtures__/aw0008-variante0.json'
import fxGrande from './__fixtures__/grande.json'
import fxPente from './__fixtures__/pentue.json'

function moteur(fx: any) {
  return creerMaquette3D({
    geojson: fx.geojson as unknown as FeatureCollection,
    hauteurEtageM: fx.hauteur_etage_m,
    distribution: fx.distribution_niveaux as any,
    stationnement: fx.stationnement, resume: fx.resume,
  })
}
type Polys = ReturnType<ReturnType<typeof moteur>['polygones']>
// y-centroïde des modules d'un niveau (écran : y croît vers le bas, donc plus petit = plus haut).
function cyNiveau(polys: Polys, L: number): number | null {
  const ys = polys.filter((p) => p.kind === 'module' && p.niveau === L).flatMap((p) => p.pts.map(([, y]) => y))
  return ys.length ? ys.reduce((a, b) => a + b, 0) / ys.length : null
}
// hauteur DESSINÉE du bâtiment : amplitude verticale de TOUS les volumes de logements (faces incluses) —
// vaut aussi pour un R+0 (l'extrusion d'un seul niveau a une hauteur).
function hauteurBati(polys: Polys): number {
  const ys = polys.filter((p) => p.kind === 'module').flatMap((p) => p.pts.map(([, y]) => y))
  return ys.length ? Math.max(...ys) - Math.min(...ys) : 0
}

for (const [nom, fx] of [['ETANG-4PARC-27', fx4], ['AW0008-19', fxAW], ['GRANDE-34', fxGrande], ['PENTE-R0', fxPente]] as const) {
  describe(`maquette 3D axonométrie — ${nom}`, () => {
    const m = moteur(fx)
    const nAerien = m.summary.niveauxAeriens

    it('chaque face dessine un bâtiment HAUT (volume lisible, jamais une bande plate)', () => {
      for (let k = 0; k < 4; k++) {
        expect(hauteurBati(m.polygones(k, false)), `face ${k} hauteur bâtiment`).toBeGreaterThan(18)
      }
    })

    it('les niveaux s\'empilent (rez en bas, étages au-dessus)', () => {
      if (nAerien < 2) return
      for (let k = 0; k < 4; k++) {
        for (let L = 1; L < nAerien; L++) {
          expect(cyNiveau(m.polygones(k, false), L)!, `face ${k} niveau ${L} au-dessus de ${L - 1}`)
            .toBeLessThan(cyNiveau(m.polygones(k, false), L - 1)!)
        }
      }
    })

    it('la vue éclatée ÉCARTE les niveaux (gap bien plus grand qu\'assemblé)', () => {
      if (nAerien < 2) return
      for (let k = 0; k < 4; k++) {
        const asm = m.polygones(k, false), ecl = m.polygones(k, true)
        const gapAsm = cyNiveau(asm, 0)! - cyNiveau(asm, 1)!
        const gapEcl = cyNiveau(ecl, 0)! - cyNiveau(ecl, 1)!
        expect(gapEcl, `face ${k} écart éclaté > 1,4× assemblé`).toBeGreaterThan(gapAsm * 1.4)
      }
    })

    it('aucune face ne dégénère en bande (rapport largeur/hauteur de la scène raisonnable)', () => {
      for (let k = 0; k < 4; k++) {
        const asm = m.polygones(k, false)
        const xs = asm.flatMap((p) => p.pts.map(([x]) => x)), ys = asm.flatMap((p) => p.pts.map(([, y]) => y))
        const dx = Math.max(...xs) - Math.min(...xs), dy = Math.max(...ys) - Math.min(...ys)
        const ratio = Math.min(dx, dy) / Math.max(dx, dy)
        expect(ratio, `face ${k} scène ${Math.round(dx)}×${Math.round(dy)} trop étroite`).toBeGreaterThan(0.3)
      }
    })
  })
}
