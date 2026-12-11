// Les révisions mesurées décrivent les contours de chaque étage.
// Le repli par répétition du rez ne concerne que les anciennes données sans dalles.
// INVARIANT « ce qui est compté est dessiné » (vérifié par maquette3d.test.ts) : le nombre de modules
// dessinés par niveau et par type == `distribution_niveaux[L].par_type` ; le total == `resume.logements` ;
// les places dessinées (sol + sous-sol) == `resume.places` ; les niveaux aériens == `distribution_niveaux.length` ;
// le sous-sol n'est dessiné que si `stationnement.mode === 'sous_sol'`.
import type { FeatureCollection, Feature, Geometry } from 'geojson'

// Couleurs des VOLUMES (data-viz des logements, reprises des captures) — hors chrome de l'app.
export const COULEUR_TYPE: Record<string, string> = {
  S: '#15803D', Studio: '#15803D', T1: '#22C55E', T2: '#4ADE80',
  T3: '#D1FAE5', T4: '#FBBF24', T5: '#B45309',
}
const COUL_DALLE = '#2D3833'
const COUL_NOYAU = '#55615B'
const COUL_COURSIVE = '#3F4A44'
const COUL_SOL_ALLEE = '#2A332E'
const COUL_SOL_PLACE = '#3A4640'
const COUL_SS_DALLE = '#1C2420'
const COUL_SS_ALLEE = '#262E2A'
const COUL_SS_PLACE = '#3A4640'
const COUL_SS_RAMPE = '#566259'
const COUL_PPR = '#3B82F6'        // PPR : SEUL bleu autorisé par la DA (symbole du risque)

type Pt = [number, number]
interface Distribution { niveau: number; par_type: Record<string, number>; sdp_m2?: number }

export interface Polygone {
  pts: Pt[]            // coordonnées écran (avant mise à l'échelle commune)
  fill: string
  kind: string         // module | noyau | coursive | dalle | place | allee | sol | ...
  niveau: number       // -1 = sous-sol, 0..n = aérien, -99 = terrain/contexte
  type?: string        // type de logement pour les modules
  z: number            // profondeur de tri (grand = au fond)
}

export interface Maquette3D {
  viewBox: string
  // renvoie les polygones d'une face (k = quart de tour) et d'un état (éclaté ou non), prêts à peindre
  // dans l'ordre (du fond vers l'avant, du bas vers le haut).
  polygones(k: number, eclate: boolean): Polygone[]
  summary: {
    niveauxAeriens: number
    sousSol: boolean
    modulesParNiveau: Array<Record<string, number>>
    logementsDessines: number
    placesDessinees: number
  }
  // phrase décrivant un niveau (pour la légende de sélection), source = distribution_niveaux + stationnement.
  niveaux: Array<{ idx: number; label: string }>
  // face (quart de tour) à afficher par défaut : celle qui montre le plus de logements.
  faceDefaut: number
}

interface Entree {
  geojson: FeatureCollection
  hauteurEtageM: number
  relief?: { profil_m: [number, number][]; profil_complet: boolean; niveau_zero_estime_m: number | null }
  distribution: Distribution[]
  stationnement: { liaison?: { seuil_m?: number; longueur_m?: number; plancher_m?: number } | null; rampe_detail?: { rampe_profondeur_m: number } | null; mode?: string | null; places_sous_sol?: number | null; niveaux_sous_sol?: number | null } | null
  resume?: { logements: number; places: number }
  // Le dernier niveau aérien est le volume des COMBLES (toit), pas un étage : il est labellisé « Combles »
  // (cohérent avec « R+3 » qui ne compte pas les combles). Source : variante.combles du moteur.
  comblesAuSommet?: boolean
}

// ISOMÉTRIE ÉQUILIBRÉE (axonométrie à 30°) : ux = (x−y)·C, uy = −(x+y)·S − z·ZS. Les DEUX axes du plan
// contribuent symétriquement → un bâtiment profond ne dégénère JAMAIS en bande verticale, et les quatre
// quarts de tour se valent (la rotation 90° échange seulement les deux axes).
const A = (30 * Math.PI) / 180
const C = Math.cos(A)   // 0,866 — étalement horizontal
const S = Math.sin(A)   // 0,5 — fuite du plan de sol
const ZS = 1            // même longueur projetée pour les trois axes
const GAP_ECLATE = 8.0  // séparation verticale ajoutée entre niveaux en vue éclatée (m) — vide net entre étages

function kindOf(f: Feature): string {
  return ((f.properties as { kind?: string } | null)?.kind ?? '')
}
function ringsOf(g: Geometry): number[][][] {
  if (g.type === 'Polygon') return g.coordinates as number[][][]
  if (g.type === 'MultiPolygon') return (g.coordinates as number[][][][]).flat()
  if (g.type === 'LineString') return [g.coordinates as number[][]]
  return []
}
// anneau extérieur d'un polygone, sans le point de fermeture dupliqué.
function anneau(f: Feature): Pt[] | null {
  const g = f.geometry as Geometry | null
  if (!g) return null
  const rs = ringsOf(g)
  if (!rs.length) return null
  const r = rs[0]
  const closed = r.length > 1 && r[0][0] === r[r.length - 1][0] && r[0][1] === r[r.length - 1][1]
  return (closed ? r.slice(0, -1) : r) as Pt[]
}

function aireSignee(p: Pt[]): number {
  let s = 0
  for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length]; s += a[0] * b[1] - b[0] * a[1] }
  return s / 2
}
function centroide(p: Pt[]): Pt {
  let x = 0, y = 0
  for (const q of p) { x += q[0]; y += q[1] }
  return [x / p.length, y / p.length]
}
function rot(p: Pt, k: number): Pt {
  let [x, y] = p
  for (let i = 0; i < ((k % 4) + 4) % 4; i++) { const nx = -y, ny = x; x = nx; y = ny }
  return [x, y]
}
// projection isométrique UNITAIRE (échelle 1) — la mise à l'échelle est appliquée ensuite.
function projU(p: Pt, z: number, k: number): Pt {
  const [x, y] = rot(p, k)
  const ux = (x - y) * C
  const uy = -(x + y) * S - z * ZS   // fond (grand x+y) et haut (grand z) vers le HAUT de l'écran
  return [ux, uy]
}
function profondeur(p: Pt[], k: number): number {
  const c = rot(centroide(p), k)
  return c[0] + c[1]   // profondeur = x+y : plus grand = plus au fond (dessiné en premier)
}
function assombrir(hex: string, f: number): string {
  const r = parseInt(hex.slice(1, 3), 16), g = parseInt(hex.slice(3, 5), 16), b = parseInt(hex.slice(5, 7), 16)
  const h = (n: number) => Math.max(0, Math.min(255, Math.round(n * f))).toString(16).padStart(2, '0')
  return `#${h(r)}${h(g)}${h(b)}`
}

export function creerMaquette3D(e: Entree): Maquette3D {
  const feats = e.geojson?.features ?? []
  const byKind = (k: string) => feats.filter((f) => kindOf(f) === k)

  // 1) lon/lat → mètres locaux centrés sur le centroïde de la parcelle (équirectangulaire).
  const lons: number[] = [], lats: number[] = []
  for (const f of feats) for (const r of ringsOf(f.geometry as Geometry)) for (const [x, y] of r) { lons.push(x); lats.push(y) }
  const lat0 = lats.length ? (Math.min(...lats) + Math.max(...lats)) / 2 : 0
  const lon0 = lons.length ? (Math.min(...lons) + Math.max(...lons)) / 2 : 0
  const KX = Math.cos((lat0 * Math.PI) / 180) * 111320
  const KY = 110540
  // Une façade presque parallèle au regard cache les étages derrière leur voisin.
  // Aligner la plus longue arête au repère isométrique, sans déformer le plan.
  const metre = ([lon, lat]: Pt): Pt => [(lon - lon0) * KX, (lat - lat0) * KY]
  let angle = 0, longueur = 0
  for (const f of byKind('dalle')) {
    if (f.properties?.niveau !== 0) continue
    const r = (anneau(f) ?? []).map(metre)
    r.forEach(([x, y], i) => {
      const [u, v] = r[(i + 1) % r.length]
      const d = Math.hypot(u-x, v-y)
      if (d > longueur) { longueur = d; angle = Math.atan2(v-y, u-x) }
    })
  }
  const ca = Math.cos(angle), sa = Math.sin(angle)
  const enM = (ring: Pt[]): Pt[] => ring.map(metre).map(([x, y]) => [x*ca + y*sa, y*ca - x*sa])

  const dist = [...e.distribution].sort((a, b) => a.niveau - b.niveau)
  const mesure = byKind('dalle').length > 0
  // Les anciennes maquettes sans géométrie d’étages conservaient une hauteur exagérée.
  const projeter = (p: Pt, z: number, k: number) => projU(p, mesure ? z : z * 2.1, k)
  const auNiveau = (kind: string, niveau: number) => byKind(kind).filter(f => f.properties?.niveau === niveau)
  const decalages = new WeakMap<Pt[], number>()
  const localiser = (r: Pt[], f: Feature) => {
    const ring = enM(r)
    if (Number.isFinite(f.properties?.decalage_m)) decalages.set(ring, f.properties!.decalage_m)
    return ring
  }
  const contours = (kind: string, niveau: number) => auNiveau(kind, niveau).flatMap(f => {
    const ring = anneau(f)
    return ring ? [localiser(ring, f)] : []
  })
  const nAerien = dist.length
  const hEtage = e.hauteurEtageM || 2.8
  const sousSol = (e.stationnement?.mode === 'sous_sol') && (e.stationnement?.niveaux_sous_sol ?? 1) > 0

  // 2) emprises, noyaux, coursives (rez), modules groupés par type (dans l'ordre du geojson).
  const emprises = byKind('batiment_emprise').map(anneau).filter(Boolean).map((r) => enM(r as Pt[]))
  const noyaux = byKind('noyau').map(anneau).filter(Boolean).map((r) => enM(r as Pt[]))
  const coursives = byKind('coursive').map(anneau).filter(Boolean).map((r) => enM(r as Pt[]))
  // Les empreintes de modules du geojson sont des EMPLACEMENTS physiques (le plan du rez), étiquetés par
  // le type du RDC. Les étages reprennent le MÊME plan mais une autre répartition de types (un étage peut
  // loger un T3 là où le rez a un T2). On traite donc les empreintes comme des emplacements et on les
  // colore selon `distribution_niveaux[L]` — JAMAIS selon le type RDC de l'empreinte — pour garantir
  // « compté = dessiné » même quand un type annoncé n'a pas d'empreinte dédiée.
  const slots: Pt[][] = []
  for (const f of byKind('module')) { const r = anneau(f); if (r) slots.push(enM(r)) }
  const ORDRE_TYPE = ['Studio', 'S', 'T1', 'T2', 'T3', 'T4', 'T5']
  function typesDuNiveau(L: number): string[] {
    const d = dist[L]?.par_type ?? {}
    const types = Object.keys(d).sort((a, b) => {
      const ia = ORDRE_TYPE.indexOf(a), ib = ORDRE_TYPE.indexOf(b)
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib)
    })
    const out: string[] = []
    for (const t of types) for (let i = 0; i < (d[t] ?? 0); i++) out.push(t)
    return out
  }
  // sol & sous-sol
  const sol = {
    allee: byKind('allee').concat(byKind('acces')).map(anneau).filter(Boolean).map((r) => enM(r as Pt[])),
    place: byKind('place').map(anneau).filter(Boolean).map((r) => enM(r as Pt[])),
  }
  const ss = {
    emprise: byKind('sous_sol_emprise').map(anneau).filter(Boolean).map((r) => enM(r as Pt[])),
    allee: byKind('allee_ss').map(anneau).filter(Boolean).map((r) => enM(r as Pt[])),
    place: byKind('place_ss').map(anneau).filter(Boolean).map((r) => enM(r as Pt[])),
    rampe: byKind('rampe').map(anneau).filter(Boolean).map((r) => enM(r as Pt[])),
  }
  // CONTEXTE (niveau −99) : limite de parcelle + zone du PPR, dessinés au sol MAIS exclus du cadrage
  // (ils peuvent sortir du cadre sur un grand terrain — cf. cadrer()).
  const ctx = {
    parcelle: byKind('parcelle').map(anneau).filter(Boolean).map((r) => enM(r as Pt[])),
    rouge: byKind('ppr_rouge').flatMap(f => {
      if (f.geometry.type === 'MultiPolygon') return f.geometry.coordinates.flatMap(poly =>
        poly.length === 1 ? [enM(poly[0] as Pt[])] : [])
      if (f.geometry.type !== 'Polygon' || f.geometry.coordinates.length !== 1) return []
      return [enM(f.geometry.coordinates[0] as Pt[])]
    }),
    ppr: byKind('ppr_bleue').map(anneau).filter(Boolean).map((r) => enM(r as Pt[])),
  }
  // modules à dessiner au niveau L : on affecte les types annoncés aux emplacements physiques, dans
  // l'ordre. Le compte par type == distribution_niveaux[L] (compté = dessiné). Si un niveau annonce plus
  // de logements que d'emplacements (cas non rencontré), on borne au nombre d'emplacements.
  function modulesDuNiveau(L: number): Array<{ ring: Pt[]; type: string }> {
    if (mesure) return auNiveau('module', dist[L].niveau).flatMap(f => {
      const r = anneau(f)
      return r ? [{ring: localiser(r, f), type: f.properties?.type_logement || 'Indéterminé'}] : []
    })
    const types = typesDuNiveau(L)
    const out: Array<{ ring: Pt[]; type: string }> = []
    for (let i = 0; i < Math.min(types.length, slots.length); i++) out.push({ ring: slots[i], type: types[i] })
    return out
  }

  // profondeur enterrée du sous-sol (m) — sous le rez.
  const profondeurSS = e.stationnement?.rampe_detail?.rampe_profondeur_m
  const Z_SS = mesure && profondeurSS && profondeurSS > 0 ? -profondeurSS - 0.2 : -3.4
  const H_DALLE = 0.25, H_MODULE = mesure ? hEtage - H_DALLE : 2.3, H_COURSIVE = 0.12, H_SS = 0.2

  // base z (m) d'un niveau selon l'état.
  const separation = mesure ? GAP_ECLATE * 2.1 : GAP_ECLATE
  function zBase(L: number, eclate: boolean): number {
    return (mesure ? dist[L].niveau : L) * (hEtage + (eclate ? separation : 0))
  }
  function zBaseSS(eclate: boolean): number {
    return Z_SS - (eclate ? separation : 0)
  }

  // un prisme : faces latérales visibles (ombrées) + face du dessus, trié par profondeur.
  function prisme(ring: Pt[], z0: number, h: number, col: string, k: number, kind: string, niveau: number, type?: string): Polygone[] {
    z0 += decalages.get(ring) ?? 0
    let p = ring.map((q) => q)
    if (aireSignee(p.map((q) => rot(q, k))) < 0) p = [...p].reverse()
    const out: Polygone[] = []
    const z = profondeur(p, k)
    for (let i = 0; i < p.length; i++) {
      const a = p[i], b = p[(i + 1) % p.length]
      const ra = rot(a, k), rb = rot(b, k)
      const dx = rb[0] - ra[0], dy = rb[1] - ra[1]
      const nx = dy, ny = -dx
      const ln = Math.hypot(nx, ny) || 1
      // face visible si sa normale regarde vers l'avant (vers x+y décroissant) : nx+ny < 0.
      if (nx + ny < -1e-9) {
        // deux faces avant ombrées différemment pour le relief (celle tournée vers −x plus sombre).
        const f = Math.min(0.89, Math.max(0.55, 0.83 + 0.26 * (nx / ln)))
        out.push({ pts: [projeter(a, z0, k), projeter(b, z0, k), projeter(b, z0 + h, k), projeter(a, z0 + h, k)], fill: assombrir(col, f), kind, niveau, z })
      }
    }
    out.push({ pts: p.map((q) => projeter(q, z0 + h, k)), fill: col, kind, niveau, type, z: z - 0.01 })
    return out
  }
  function plat(ring: Pt[], z: number, col: string, k: number, kind: string, niveau: number): Polygone {
    return { pts: ring.map((q) => projeter(q, z, k)), fill: col, kind, niveau, z: profondeur(ring, k) }
  }

  // construit la scène d'une face/état.
  function construire(k: number, eclate: boolean): Polygone[] {
    const out: Polygone[] = []
    // Contexte au sol (niveau −99, EXCLU du cadrage) : zone du PPR (aplat bleu) puis limite de parcelle
    // (contour). Ils situent le projet sans entrer dans le cadrage de l'emprise.
    for (const r of ctx.ppr) out.push(plat(r, 0, COUL_PPR, k, 'ppr_bleue', -99))
    for (const r of ctx.rouge) out.push(plat(r, 0, '#C65E4C', k, 'ppr_rouge', -99))
    for (const r of ctx.parcelle) out.push({ pts: r.map((q) => projeter(q, 0, k)), fill: 'none', kind: 'parcelle', niveau: -99, z: profondeur(r, k) })
    // Le sol du projet (allées, places), puis le sous-sol, puis les niveaux.
    for (const r of sol.allee) out.push(plat(r, 0, COUL_SOL_ALLEE, k, 'allee', -99))
    for (const r of sol.place) out.push(plat(r, 0, COUL_SOL_PLACE, k, 'place', -99))
    // sous-sol
    if (sousSol) {
      const zs = zBaseSS(eclate)
      if (mesure) {
        for (const n of [-2, -1]) {
          const z = zs * -n
          for (const r of contours('sous_sol_emprise', n)) out.push(...prisme(r, z, H_SS, COUL_SS_DALLE, k, 'ss_dalle', n))
          for (const r of contours('allee_ss', n)) out.push(plat(r, z + H_SS, COUL_SS_ALLEE, k, 'allee_ss', n))
          for (const r of contours('place_ss', n)) out.push(plat(r, z + H_SS, COUL_SS_PLACE, k, 'place_ss', n))
        }
        // Les deux premiers sommets sont sur la voie, les deux derniers au pied de la rampe.
        for (const r of ss.rampe) if (r.length === 4) {
          const lien = e.stationnement?.liaison
          const origine = e.relief?.niveau_zero_estime_m
          const tete = lien?.seuil_m != null && origine != null ? lien.seuil_m - origine : 0
          const pente = lien?.plancher_m != null ? lien.longueur_m : undefined
          const proj = (q: Pt) => projeter(q, tete, k)
          const debut = (q: Pt, pied: Pt): Pt => {
            const d = Math.hypot(q[0]-pied[0], q[1]-pied[1])
            const t = pente && d ? Math.min(1, pente/d) : 1
            return [pied[0]+t*(q[0]-pied[0]), pied[1]+t*(q[1]-pied[1])]
          }
          const a = debut(r[0], r[3]), b = debut(r[1], r[2])
          if (pente) out.push({ pts: [proj(r[0]), proj(r[1]), proj(b), proj(a)], fill: '#82998B',
            kind: 'seuil', niveau: -1, z: profondeur(r, k) })
          out.push({ pts: [proj(a), proj(b), projeter(r[2], zs+H_SS, k), projeter(r[3], zs+H_SS, k)],
            fill: COUL_SS_RAMPE, kind: 'rampe', niveau: -1, z: profondeur(r, k) })
        }
      } else {
        for (const r of ss.emprise) out.push(...prisme(r, zs, H_SS, COUL_SS_DALLE, k, 'ss_dalle', -1))
        for (const r of ss.allee) out.push(plat(r, zs + H_SS, COUL_SS_ALLEE, k, 'allee_ss', -1))
        for (const r of ss.place) out.push(plat(r, zs + H_SS, COUL_SS_PLACE, k, 'place_ss', -1))
        for (const r of ss.rampe) out.push(plat(r, zs + H_SS, COUL_SS_RAMPE, k, 'rampe', -1))
      }
    }
    // niveaux aériens, du bas vers le haut
    for (let L = 0; L < nAerien; L++) {
      const z0 = zBase(L, eclate)
      // dalle (emprise) — triée au fond de son niveau
      const dalles: Polygone[] = []
      for (const r of mesure ? contours('dalle', dist[L].niveau) : emprises) dalles.push(...prisme(r, z0, H_DALLE, COUL_DALLE, k, 'dalle', L))
      // volumes du niveau : modules + noyaux + coursives
      const items: Array<{ ring: Pt[]; col: string; h: number; kind: string; type?: string }> = []
      for (const m of modulesDuNiveau(L)) items.push({ ring: m.ring, col: COULEUR_TYPE[m.type] ?? '#4ADE80', h: H_MODULE, kind: 'module', type: m.type })
      for (const r of mesure ? contours('noyau', dist[L].niveau) : noyaux) items.push({ ring: r, col: COUL_NOYAU, h: H_MODULE, kind: 'noyau' })
      for (const r of mesure ? contours('coursive', dist[L].niveau) : coursives) items.push({ ring: r, col: COUL_COURSIVE, h: H_COURSIVE, kind: 'coursive' })
      if (mesure) for (const r of contours('rdc_activite', dist[L].niveau)) items.push({ ring: r, col: '#cba466', h: H_MODULE, kind: 'rdc_activite' })
      const vols: Polygone[] = []
      for (const it of items) vols.push(...prisme(it.ring, z0 + H_DALLE, it.h, it.col, k, it.kind, L, it.type))
      // Une dalle est sous tous ses locaux, même si son centre est plus proche.
      out.push(...dalles.sort((a, b) => b.z - a.z), ...vols.sort((a, b) => b.z - a.z))
    }
    const profil = e.relief
    const axe = byKind('axe_coupe')[0]
    if (!eclate && axe && profil?.profil_complet && profil.niveau_zero_estime_m != null) {
      const origine = profil.niveau_zero_estime_m
      const [a, b] = enM(anneau(axe) ?? [])
      const longueur = profil.profil_m.at(-1)?.[0]
      if (a && b && longueur && longueur > 0) {
        const pts = profil.profil_m.map(([d, alt]) => projeter(
          [a[0] + (b[0]-a[0])*d/longueur, a[1] + (b[1]-a[1])*d/longueur], alt-origine, k))
        out.push({ pts, fill: 'none', kind: 'profil', niveau: -98, z: 0 })
      }
    }
    return out
  }

  // 3) cadrage PAR VUE : chaque état (assemblé / éclaté) REMPLIT le cadre avec une marge de 8 %.
  // L'assemblé remplit donc toujours le cadre ; l'éclaté, plus haut, DÉZOOME pour tenir. La séparation des
  // niveaux de l'éclaté reste visible (vrais vides entre étages) — c'est le test qui le garantit, pas une
  // échelle figée. La limite de parcelle / le PPR (niveau −99) sont EXCLUS du cadrage (ils peuvent sortir
  // du cadre sur un grand terrain) : on cadre sur l'emprise du PROJET.
  const W = 900, H = 560, MARGE = 0.08
  function cadrer(scene: Polygone[]): Polygone[] {
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity
    for (const pg of scene) {
      if (pg.niveau === -99) continue   // contexte terrain : hors cadrage
      for (const [x, y] of pg.pts) { if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y }
    }
    if (!isFinite(minX)) { minX = 0; maxX = 1; minY = 0; maxY = 1 }
    const dx = (maxX - minX) || 1, dy = (maxY - minY) || 1
    const s = Math.min((W * (1 - 2 * MARGE)) / dx, (H * (1 - 2 * MARGE)) / dy)
    const ox = (W - s * dx) / 2 - s * minX
    const oy = (H - s * dy) / 2 - s * minY
    return scene.map((pg) => ({ ...pg, pts: pg.pts.map(([x, y]) => [ox + s * x, oy + s * y]) }))
  }

  // résumé (compté = dessiné) — compte réellement les modules affectés aux emplacements, par niveau/type.
  const modulesParNiveau = dist.map((_d, L) => {
    const r: Record<string, number> = {}
    for (const m of modulesDuNiveau(L)) r[m.type] = (r[m.type] ?? 0) + 1
    return r
  })
  const logementsDessines = modulesParNiveau.reduce((acc, r) => acc + Object.values(r).reduce((a, b) => a + b, 0), 0)
  const placesDessinees = sol.place.length + (sousSol ? ss.place.length : 0)

  // libellés des niveaux (bas → haut) + sous-sol — source : distribution_niveaux / stationnement.
  const niveaux: Array<{ idx: number; label: string }> = []
  if (sousSol && mesure && auNiveau('place_ss', -2).length) niveaux.push({ idx: -2, label: 'Sous-sol 2' })
  if (sousSol && (!mesure || auNiveau('place_ss', -1).length)) niveaux.push({ idx: -1, label: mesure ? 'Sous-sol 1' : 'Sous-sol' })
  for (let L = 0; L < nAerien; L++) {
    const combles = e.comblesAuSommet && L === nAerien - 1 && nAerien > 1
    niveaux.push({ idx: L, label: combles ? 'Combles' : L === 0 ? 'Rez-de-chaussée' : `Étage ${L}` })
  }

  // face par défaut : celle où les LOGEMENTS sont le plus étalés (vue la plus large de leurs toits) —
  // sur un terrain profond, on évite la face où ils se chevauchent derrière les dalles/parking.
  // Favoriser les côtés de logement donnant sur l'extérieur du plateau.
  // Une moyenne des centres favorisait parfois la vue depuis les coursives.
  const bords = contours('dalle', 0).flatMap(r => r.map((a, i) => [a, r[(i+1) % r.length]]))
  const facades = auNiveau('module', 0).flatMap(f => {
    const r = enM(anneau(f) ?? [])
    if (aireSignee(r) < 0) r.reverse()
    return r.flatMap((a, i) => {
      const b = r[(i+1) % r.length]
      const x = (a[0]+b[0])/2, y = (a[1]+b[1])/2
      const dehors = bords.some(([u, v]) => {
        const dx = v[0]-u[0], dy = v[1]-u[1]
        const t = ((x-u[0])*dx + (y-u[1])*dy)/(dx*dx + dy*dy)
        return t >= 0 && t <= 1 && Math.hypot(u[0]+t*dx-x, u[1]+t*dy-y) < 0.01
      })
      return dehors ? [[a, b]] : []
    })
  })
  let faceDefaut = 0, meilleur = -1
  for (let k = 0; k < 4; k++) {
    const mods = construire(k, false).filter((p) => p.kind === 'module' && p.type)
    let mn = Infinity, mx = -Infinity
    for (const p of mods) for (const [x] of p.pts) { if (x < mn) mn = x; if (x > mx) mx = x }
    const visible = facades.reduce((s, [a, b]) =>
      s + Math.max(0, projU(b, 0, k)[0] - projU(a, 0, k)[0]), 0)
    const ext = mods.length ? mx - mn + 0.25 * visible : -1
    if (ext > meilleur) { meilleur = ext; faceDefaut = k }
  }

  return {
    viewBox: `0 0 ${W} ${H}`,
    polygones: (k: number, eclate: boolean) => cadrer(construire(k, eclate)),
    summary: { niveauxAeriens: nAerien, sousSol, modulesParNiveau, logementsDessines, placesDessinees },
    niveaux, faceDefaut,
  }
}

// util partagé : "x,y x,y …" pour l'attribut points d'un <polygon>.
export function pointsAttr(pts: Pt[]): string {
  return pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
}
