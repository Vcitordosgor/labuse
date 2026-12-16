import { describe, expect, it } from 'vitest'
import { countActiveFilters, filtersFromHash, filtersToHash, hasOpinion } from './filters'
import { EMPTY_FILTERS, type Filters } from '../store/useApp'

// M55-D : la persistance couvre TOUS les champs, reste rétro-compatible, et l'interrupteur
// « analyse » (analyseLabuse) est biunivoque avec la présence de critères d'opinion (stage 4).
describe('filters URL persistence (M55-D)', () => {
  it('round-trips EVERY field (terrain + opinion + interrupteur allumé)', () => {
    const f: Filters = {
      ...EMPTY_FILTERS,
      tiers: ['brulante', 'chaude'],
      // RECETTE-1 (E2) — l'encart « Capacité » (sdpMin/sdpMax/capaciteMin/renouvellement/
      // destinationAutorisee) est retiré : ces champs ne sont plus persistés (test de leur ignore
      // gracieux plus bas) — on ne les met donc pas dans le round-trip « every field ».
      surfaceMin: 1000, surfaceMax: 5000,
      multMin: 2, rangMax: 100, budgetMax: 200000,
      chargeMin: 1000, chargeMax: 90000, prixMarcheMin: 100, prixMarcheMax: 900, caMin: 1_000_000,
      veille: true, horsCopro: true, personneMorale: true, sousDensite: true,
      npnru: true, adresseAbsente: true,
      marcheFiable: true, modeBRentable: true,
      flagsExclus: ['icpe'], communes: ['Saint-Paul'],
      zonagePlu: ['U', 'AU'], constructibilite: ['constructible'], etatSol: ['nu'],
      zonePlu: ['UA'], proprietaireType: ['pm'], etatSociete: ['radiee'], copro: ['sans'],
      pmForme: ['SCI'], pmApe: ['68.20B'], pmAge: ['70plus'], pmDenom: 'OMEGA', pmSiren: '900000001',   // KELFONCIER-FIX-1 (Lot B) — critères propriétaire persistent
      pmDirigMin: 1, pmDirigMax: 5,
      signaux: ['defisc', 'friche'],   // stage 6 : le groupe Signaux de vie persiste (clé sv)
      zfangRegime: ['renforce'], frrClassement: ['partie'],   // FILTRES-FIX-1 (lot 1) — ZFANG/FRR persistent (clés zfa/frr)
      hauteurMin: 3, hauteurMax: 12, empriseMin: 5, empriseMax: 80,   // KELFONCIER-FIX-1 (Lot D) — filtres bâti persistent (hmin/hmax/emin/emax)
      analyseLabuse: true,   // stage 4 : allumé (cohérent avec les critères d'opinion présents)
    }
    const hash = filtersToHash(f, null)
    const back = { ...EMPTY_FILTERS, ...(filtersFromHash(hash)!.filters) }
    expect(back).toEqual(f)
  })

  it('RETOUCHES-1216 : État / Région / Département / Autre public persistent séparément (pt)', () => {
    const f: Filters = { ...EMPTY_FILTERS, proprietaireType: ['etat', 'departement', 'etab_public'] }
    const hash = filtersToHash(f, null)
    expect(hash).toContain('pt=etat%2Cdepartement%2Cetab_public')
    expect(filtersFromHash(hash)!.filters.proprietaireType).toEqual(['etat', 'departement', 'etab_public'])
    expect(countActiveFilters({ ...EMPTY_FILTERS, ...filtersFromHash(hash)!.filters })).toBe(1)   // « Propriétaire » = 1 critère (le panneau détaille 3 cases)
  })

  it('RETOUCHES-1216 : un ancien lien / vue / veille `pt=autre_public` se déplie en ses 4 cases', () => {
    const back = filtersFromHash('#f=1&pt=commune,autre_public')!.filters
    expect(back.proprietaireType).toEqual(['commune', 'etat', 'region', 'departement', 'etab_public'])
  })

  it('stage 4 : un lien TERRAIN-only laisse l\'interrupteur ÉTEINT', () => {
    const back = filtersFromHash('#f=1&smin=1500')!.filters
    expect(back.analyseLabuse).toBe(false)
    expect(back.surfaceMin).toBe(1500)
  })

  it('stage 4 : un lien portant un tier ALLUME l\'interrupteur (vieux lien)', () => {
    const back = filtersFromHash('#f=1&tv=chaude&smin=2000')!.filters
    expect(back.analyseLabuse).toBe(true)
    expect(back.tiers).toEqual(['chaude'])
    expect(back.surfaceMin).toBe(2000)
  })

  it('hasOpinion distingue terrain (faux) et opinion (vrai)', () => {
    expect(hasOpinion({ ...EMPTY_FILTERS, surfaceMin: 1000, zonagePlu: ['U'], etatSol: ['nu'] })).toBe(false)
    expect(hasOpinion({ ...EMPTY_FILTERS, tiers: ['chaude'] })).toBe(true)
    expect(hasOpinion({ ...EMPTY_FILTERS, rangMax: 70 })).toBe(true)   // rangMax = opinion (classement)
  })

  it('stage 6 : le legacy ev=1 mappe vers le signal « procédure collective »', () => {
    const back = filtersFromHash('#f=1&ev=1&smin=1000')!.filters
    expect(back.evenement).toBe(false)
    expect(back.signaux).toEqual(['procedure'])
    expect(back.surfaceMin).toBe(1000)
  })

  it('keeps historical keys readable (retro-compat) — legacy q= et fl= IGNORÉS sans erreur', () => {
    // FIX-SCOREMIN : un vieux lien portant `q=` (scoreMin, matrice morte) s'ouvre toujours, mais
    // `q` est désormais IGNORÉ (comme `fl=`) — jamais lu dans un champ puis silencieusement non filtré.
    const back = filtersFromHash('#f=1&tv=chaude&q=70&hc=1&fl=pente,ravine')!.filters
    expect(back.tiers).toEqual(['chaude'])
    expect('scoreMin' in back).toBe(false)   // la clé q n'alimente plus aucun champ
    expect(back.horsCopro).toBe(true)
    expect(back.flags ?? []).toEqual([])   // la clé contraintes est ignorée, le lien s'ouvre
  })

  // RECETTE-1 (E2) — l'encart « Capacité » est retiré : un vieux hash / une vue / une veille qui
  // porte sdp/sdpx/cap/rnv/dst s'ouvre SANS erreur, les clés sont IGNORÉES (comme q/fl), et rien
  // n'allume de filtre orphelin. Le reste du lien (surface, tier) s'ouvre normalement.
  it('E2 — les clés de l\'encart Capacité (sdp/sdpx/cap/rnv/dst) sont ignorées sans erreur', () => {
    const back = { ...EMPTY_FILTERS, ...filtersFromHash('#f=1&tv=chaude&smin=1000&sdp=300&sdpx=2000&cap=10&rnv=1&dst=logement')!.filters }
    expect(back.tiers).toEqual(['chaude'])
    expect(back.surfaceMin).toBe(1000)        // le reste du lien s'ouvre
    expect(back.sdpMin).toBeNull()            // clé ignorée → reste au défaut (inerte)
    expect(back.sdpMax).toBeNull()
    expect(back.capaciteMin).toBeNull()
    expect(back.renouvellement).toBe(false)
    expect(back.destinationAutorisee).toBeNull()
    // seuls tier + surface comptent ; aucune clé Capacité orpheline
    expect(countActiveFilters(back as Filters)).toBe(2)
  })

  // KELFONCIER-FIX-1 (Lot D) — les filtres bâti entrent dans le hash (URL/Mes vues/veille), le
  // compteur de critères actifs (badge « Filtres (N) »), et restent des FAITS (n'allument PAS
  // l'interrupteur d'analyse — hasOpinion faux).
  it('Lot D — filtres bâti persistent (hmin/hmax/emin/emax) et sont des faits', () => {
    const back = filtersFromHash('#f=1&hmin=3&hmax=12&emin=5&emax=80')!.filters
    expect(back.hauteurMin).toBe(3)
    expect(back.hauteurMax).toBe(12)
    expect(back.empriseMin).toBe(5)
    expect(back.empriseMax).toBe(80)
    expect(back.analyseLabuse).toBe(false)   // bâti mesuré = terrain, pas une opinion
    expect(hasOpinion(back as Filters)).toBe(false)
  })

  // KELFONCIER-FIX-1 (Lot B) — la tranche d'âge du dirigeant (pmAge → pag) persiste au hash et
  // compte comme critère (badge « Filtres (N) »), sans jamais porter l'âge exact.
  it('Lot B — tranche d\'âge dirigeant (pag) persiste et compte', () => {
    const back = filtersFromHash('#f=1&pag=50_69,70plus')!.filters
    expect(back.pmAge).toEqual(['50_69', '70plus'])
    expect(countActiveFilters({ ...EMPTY_FILTERS, pmAge: ['70plus'] })).toBe(1)
  })

  // KELFONCIER-FIX-1 (Lot E) — rappel : « sans copropriété » (hc) reste au hash + compteur.
  it('Lot E — « sans copropriété » (hc) persiste dans le hash et compte comme critère', () => {
    const hash = filtersToHash({ ...EMPTY_FILTERS, horsCopro: true }, null)
    expect(hash).toContain('hc=1')
    const back = filtersFromHash(hash)!.filters
    expect(back.horsCopro).toBe(true)
    expect(countActiveFilters({ ...EMPTY_FILTERS, horsCopro: true })).toBe(1)   // badge « Filtres (N) »
  })
})
