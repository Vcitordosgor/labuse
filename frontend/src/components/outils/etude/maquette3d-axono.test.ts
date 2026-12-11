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
// hauteur médiane d'un volume de module (sert d'échelle locale, indépendante du zoom de la vue).
function hauteurModule(polys: Polys): number {
  const hs = polys.filter((p) => p.kind === 'module').map((p) => { const ys = p.pts.map(([, y]) => y); return Math.max(...ys) - Math.min(...ys) })
    .filter((h) => h > 0).sort((a, b) => a - b)
  return hs.length ? hs[Math.floor(hs.length / 2)] : 1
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

    it('la vue éclatée ÉCARTE les niveaux (vrais vides entre étages, indépendamment du zoom)', () => {
      if (nAerien < 2) return
      for (let k = 0; k < 4; k++) {
        const asm = m.polygones(k, false), ecl = m.polygones(k, true)
        // écart entre deux étages voisins, RAPPORTÉ à la hauteur d'un module (donc insensible au zoom de
        // la vue). Assemblé : étages collés (ratio ≈ 1). Éclaté : vide entre étages (ratio nettement > 1).
        const rAsm = (cyNiveau(asm, 0)! - cyNiveau(asm, 1)!) / hauteurModule(asm)
        const rEcl = (cyNiveau(ecl, 0)! - cyNiveau(ecl, 1)!) / hauteurModule(ecl)
        expect(rEcl, `face ${k} éclaté sépare (ratio ${rEcl.toFixed(2)})`).toBeGreaterThan(1.8)
        expect(rEcl, `face ${k} éclaté > assemblé (${rEcl.toFixed(2)} vs ${rAsm.toFixed(2)})`).toBeGreaterThan(rAsm * 1.4)
      }
    })

    it('la vue ASSEMBLÉE remplit le cadre (marge 8 %) sur toutes les faces', () => {
      for (let k = 0; k < 4; k++) {
        const asm = m.polygones(k, false).filter((p) => p.niveau !== -99)
        const xs = asm.flatMap((p) => p.pts.map(([x]) => x)), ys = asm.flatMap((p) => p.pts.map(([, y]) => y))
        const dx = Math.max(...xs) - Math.min(...xs), dy = Math.max(...ys) - Math.min(...ys)
        // au moins une dimension remplit ~84 % du cadre (900×560) ; aucune face ne dégénère en bande.
        expect(Math.max(dx / 900, dy / 560), `face ${k} remplissage`).toBeGreaterThan(0.8)
        expect(Math.min(dx, dy) / Math.max(dx, dy), `face ${k} scène ${Math.round(dx)}×${Math.round(dy)} trop étroite`).toBeGreaterThan(0.3)
      }
    })
  })
}
