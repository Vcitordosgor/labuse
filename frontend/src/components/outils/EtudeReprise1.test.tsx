import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

// ETUDE-V6 (Lot A) — le parcours en 3 étapes. On mocke les deux appels API (validation d'assiette +
// analyse) et on VÉRIFIE le parcours : faits par parcelle, contiguïté qui refuse, aucune présélection
// de type, totaux du programme (10×T1 = 300 m² dont 60 varangues / 240 intérieur), et les surfaces qui
// NE sont JAMAIS appelées SDP. Aucun calcul réglementaire côté front : ces totaux sont des hypothèses.

const PARC = (idu: string, ref: string, zone: string, conten: number, reelle: number, qualite = 'régulière') => ({
  idu, commune: "L'Étang-Salé", section: ref.split(' ')[0], numero: ref.split(' ')[1], reference: ref,
  contenance_cadastrale_m2: conten, surface_reelle_m2: reelle, ecart_m2: Math.round((reelle - conten) * 10) / 10,
  zone_plu: zone, zone_famille: 'U', qualite_geometrique: qualite, polsby_popper: qualite === 'irrégulière' ? 0.26 : 0.77,
  largeur_inscriptible_m: 20, disparue_le: null,
  regles_plu: [
    { nom: "Hauteur à l'égout", valeur: 12, unite: 'm', article: 'UA 2.5.2', page_pdf: 19 },
    { nom: 'Emprise au sol (CES)', valeur: 70, unite: '%', article: 'UA 2.4', page_pdf: 18 },
    { nom: 'Pleine terre', valeur: 30, unite: '%', article: 'UA 2.6', page_pdf: 21 },
  ],
})
const OUT = (ok: boolean) => ({
  parcelles: [PARC('97404000AW0099', 'AW 99', 'UA', 501, 504.3), PARC('97404000AW0451', 'AW 451', 'UA', 586, 582.7, 'irrégulière')],
  union: { surface_reelle_m2: ok ? 1086.9 : 1086.9, perimetre_m: 140, aire_cadastrale_m2: 1087, ecart_m2: -0.1, nb_parcelles: 2 },
  contiguite: { ok, composantes: ok ? [['97404000AW0099', '97404000AW0451']] : [['97404000AW0099'], ['97404000AW0451']], aretes: [], tolerance_m: 0.5, message: ok ? null : 'Ces parcelles ne partagent pas de limite commune. Choisissez des parcelles contiguës ou lancez deux études.' },
  signaux: { communes_differentes: null, zones_differentes: null, ravine_traversante: null, proprietaires_presumes: null, proprietaires_statut: 'non vérifié' },
  sources: { cadastre: { source: 'Cadastre (API Carto PCI)', millesime: 'PCI', derniere_synchro: '2026-10-11' }, plu: { source: 'Urbanisme PLU/GPU (API Carto)', millesime: null, derniere_synchro: null } },
})
const GRAND = (v: number | null, statut: string) => ({ valeur_m2: v, statut, detail: '' })
const VARIANTE = (role: string, label: string, logts: number, verdict: string) => ({
  ref: role, role, role_label: label, forme: 'barre', niveaux: 4, niveaux_label: 'R+3',
  statut_etude: 'exploitable en pré-faisabilité', verdict,
  resume: { logements: logts, places: logts, sdp_m2: logts * 60 },
  limite_capacite: 'la hauteur réglementaire',
  controles_compte: { reussi: 5, echoue: 0, non_effectue: 1, non_applicable: 5, a_confirmer: 0 },
  programme: { par_type: { T2: logts }, shab_par_type_m2: {}, shab_estimee_m2: logts * 45, ratio_shab_sdp: 0.6, mixite_applicable: false, logements_aides_imposes: 0, sdp_aidee_imposee_m2: 0 },
  distribution_niveaux: [], stationnement: { places: logts, places_imposees: logts, details_places: {}, m2_par_place: 18, surface_stationnement_m2: 400, note: null, acces: null },
  surfaces_mesurees_m2: {}, emprise_sol_m2: 500, pleine_terre_m2: 600,
  grandeurs: { sol_restant: GRAND(800, 'mesuré'), emprise_mobilisable: GRAND(870, 'dérivé'), sdp_autorisee: GRAND(4888, 'dérivé'), programme_envisageable: GRAND(logts * 60, 'mesuré') },
  ecart: { demande_total: 12, variante_total: logts, reserve_logements: logts - 12, par_type_demande: { T2: 12 }, par_type_variante: { T2: logts }, prouve: true },
  controles: [{ nom: 'Emprise au sol', regle: '≤ 1 222 m²', mesure: '500 m²', resultat: 'Réussi', citation: 'PLU UA p.22', detail: null }],
  checks_geometriques: [], geojson: { type: 'FeatureCollection', features: [] },
})
const RESULTAT = {
  moteur: {}, entrees: {}, regles: { zone: 'UA', insee: '97404', lignes: [] },
  terrain: { contenance_totale_m2: 1746 },
  hypotheses: {}, programme_saisi: null, statut_global: 'exploitable en pré-faisabilité',
  verdict: 'Exploitable sous hypothèses', message: null, depassement: null,
  scenarios: [], variantes: [VARIANTE('votre_programme', 'Votre programme', 20, 'Exploitable sous hypothèses'),
                             VARIANTE('optimisation', 'Optimisation', 28, 'Exploitable sous hypothèses'),
                             VARIANTE('alternative', 'Alternative', 27, 'Exploitable sous hypothèses')],
}
// variante ABSENTE : seul le rôle + une raison (mandat §C : l'onglet reste, il dit pourquoi).
const STATIO = {
  commune: "L'Étang-Salé", insee: '97404', zone: 'UA', type_projet: 'senior',
  regimes: {
    general: { mode: 'par_logement', validee: true, ratio_par_logement: 1, article: 'Ua.12', page_pdf: 46,
      millesime: '2026-08-05', citation: '1 place par logement', applique: true, etat: 'règle vérifiée' },
    plafond_national: { categorie: 'résidence pour personnes âgées (L151-34, 3°)', reference: 'L151-35',
      ratio_plafond: 0.5, condition_tcsp_sous_500m: true, distance_tcsp_m: 120, eligibilite_categorie: 'À confirmer',
      statut: 'À confirmer', applicable_si_eligible: true, citation: 'L151-35 …', note: 'Le nom ne prouve pas…' },
  },
}
const RESULTAT_LOTISSEMENT = {
  moteur: {}, entrees: { commune: 'Saint-Leu', insee: '97413', zone: 'UD', type_projet: 'lotissement' },
  regles: {}, terrain: {}, hypotheses: {}, statut_global: 'à compléter', verdict: 'À compléter', message: null,
  type_projet: 'lotissement', logements_hypothese: { demande: { T3: 14 } },
  lotissement: {
    commune: 'Saint-Leu', insee: '97413', zone: 'UD', assiette_m2: 9578, contenance_m2: 9979,
    net_constructible_m2: 9578, lot_cible_m2: 450,
    tableau_lots: { nombre: 14, surface_moyenne_m2: 435, surface_min_m2: 357, surface_max_m2: 450,
      surfaces_m2: Array.from({ length: 14 }, (_, i) => 400 + i), acces: 'sur voirie de desserte créée' },
    voirie_m2: 700, voirie_largeur_m: 5, voirie_config: 'voirie en impasse + aire de retournement',
    voirie_largeur_source: 'Largeur hypothèse : aucune règle de voirie au PLU Ud — chaussée 5 m, trottoir à prévoir (Estimé).',
    pleine_terre: { exigee_pct: 40, exigee_m2: 3992, estimee_m2: 5261, jardins_privatifs_m2: 3503,
      communs_m2: 1758, ces_pct: 40, resultat: 'Réussi', article: 'UD 13' },
    controles: [{ nom: 'Perméabilité (pleine terre)', regle: '≥ 3 992 m² (40 % · UD 13)',
      mesure: '5 261 m² (jardins 3 503 + communs 1 758)', resultat: 'Réussi', citation: 'UD 13', detail: 'écart +1 269 m²' }],
    stationnement: { par_lot: 2, article: 'UD 12', total_lots: 28, visiteurs_estimes: 12, note: '…' },
    ebc: { m2: 0, statut: 'non trouvé dans les données LABUSE (à vérifier)' }, ppr_rouge_m2: 0,
    raccordements: [{ reseau: 'Électricité (ligne MT)', distance_m: 0, statut: 'adjacent' }],
    regime_procedural: "Permis d'aménager (lotissement de plus de 2 lots…) — à qualifier.",
    min_lot_plu: { existe: false, note: 'Zone Ud de Saint-Leu : aucune superficie/largeur minimale (loi ALUR).' },
    bilan_surfacique: { assiette_m2: 9578, lots_m2: 5839, voirie_m2: 700, communs_m2: 1758, ppr_rouge_m2: 0,
      ebc_m2: 0, hors_zone_m2: 1281, somme_m2: 9578, ecart_m2: 0, clos: true },
    geojson: { type: 'FeatureCollection', features: [] }, note: 'Pré-lotissement indicatif…',
  },
  study_id: 'EF-abc123def456',
}
// ETUDE-V6-2 (Lot 1) — résultat 10×T1 : la demande (programme_saisi) + les surfaces/varangues servies
// dans le payload. « Votre demande » DOIT lire ces surfaces payload (30/6), pas l'état de l'éditeur.
// ETUDE-V6-7 (item 2) — la variante « votre programme » porte le PLAN DESSINÉ (par_type réel) et la surface
// tenue servie ; l'écran lit CES valeurs (une seule vérité), plus la surface de la demande.
const _VP_T1 = { ...VARIANTE('votre_programme', 'Votre programme', 10, 'Exploitable sous hypothèses'),
  programme: { par_type: { T1: 10 }, shab_par_type_m2: {}, shab_estimee_m2: 450, ratio_shab_sdp: 0.6,
    mixite_applicable: false, logements_aides_imposes: 0, sdp_aidee_imposee_m2: 0, surface_tenue_m2: 300 } }
const RESULTAT_T1 = {
  ...RESULTAT,
  programme_saisi: { demande: { T1: 10 } },
  hypotheses: { surfaces: { T1: 30 }, varangues: { T1: 6 } },
  variantes: [_VP_T1,
              VARIANTE('optimisation', 'Optimisation', 10, 'Exploitable sous hypothèses'),
              VARIANTE('alternative', 'Alternative', 10, 'Exploitable sous hypothèses')],
}
// ETUDE-V6-2 (Lot 2) — capacité maximale STABLE + facteurs limitants classés par impact (stationnement
// prouvé par contrefactuel). La demande (12 T2) est confrontée au maximum (28).
// ETUDE-V6-2 (Lot 4) — jauge d'enveloppe (étape 3). zone 1155 × R+3 × 0.8, moins stationnement aérien.
const JAUGE = {
  estimable: true, commune: "L'Étang-Salé", zone: 'UA', zone_implantation_m2: 1155.3,
  niveaux: 4, niveaux_label: 'R+3', coef_plancher: 0.8, m2_par_place_aerien: 18.0,
  places_par_type: { T1: 1, T2: 1, T3: 1.5, T4: 1.5 }, hauteur_egout_m: 12, ces_pct: 70,
  manquant: [], etiquette: 'estimé', note: '…',
}
vi.mock('../../lib/api', () => ({
  postEtudeParcelles: vi.fn(),
  postEtude: vi.fn(),
  postEtudeStationnement: vi.fn(),
  postEtudeJauge: vi.fn(),
  getEtudeRevisionParConfig: vi.fn(),
}))
import { postEtudeParcelles, postEtude, postEtudeStationnement, postEtudeJauge } from '../../lib/api'
import { EtudeV6 } from './EtudeV6'

const qc = () => new QueryClient({ defaultOptions: { queries: { retry: false } } })
const renderV6 = (idus: string[]) => render(<QueryClientProvider client={qc()}><EtudeV6 initialIdus={idus} /></QueryClientProvider>)

afterEach(() => vi.clearAllMocks())
beforeEach(() => {
  vi.mocked(postEtudeStationnement).mockResolvedValue(STATIO as any)
  vi.mocked(postEtudeJauge).mockResolvedValue(JAUGE as any)
})


// ETUDE-REPRISE-1 — bugs de parcours 16, 17, 19 (rouges d'abord).
describe('ETUDE-REPRISE-1 — parcours', () => {
  it('17 : « Modifier le programme » garde le stationnement Sous-sol choisi à l\'étape 3', async () => {
    vi.mocked(postEtudeParcelles).mockResolvedValue(OUT(true) as any)
    vi.mocked(postEtude).mockResolvedValue(RESULTAT_T1 as any)
    renderV6(['97404000AW0099', '97404000AW0451'])
    await waitFor(() => screen.getByText('AW 99'))
    fireEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => screen.getByText('Quel type de projet ?'))
    fireEvent.click(screen.getByText('Collectif'))
    fireEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => screen.getByText('Combien de logements souhaitez-vous ?'))
    fireEvent.change(document.querySelector('[data-etude-count="T1"]') as HTMLInputElement, { target: { value: '10' } })
    fireEvent.click(document.querySelector('[data-statio-etape3="sous_sol"]') as HTMLButtonElement)
    fireEvent.click(screen.getByRole('button', { name: /Analyser mon projet/ }))
    await waitFor(() => screen.getByText("Verdict de l'étude"))
    expect(vi.mocked(postEtude).mock.calls[0][0].stationnement).toBe('sous_sol')
    fireEvent.click(screen.getByRole('button', { name: /Modifier le programme/ }))
    await waitFor(() => screen.getByText('Combien de logements souhaitez-vous ?'))
    const ss = document.querySelector('[data-statio-etape3="sous_sol"]') as HTMLButtonElement
    expect(ss.className).toContain('bg-mint')
    fireEvent.click(screen.getByText('Chercher le maximum de logements'))
    expect((document.querySelector('[data-statio-etape3="sous_sol"]') as HTMLButtonElement).className).toContain('bg-mint')
  })

  it('16 : « La capacité ci-dessus » n\'est jamais affichée sans capacité au-dessus (mode maximum)', async () => {
    vi.mocked(postEtudeParcelles).mockResolvedValue(OUT(true) as any)
    renderV6(['97404000AW0099', '97404000AW0451'])
    await waitFor(() => screen.getByText('AW 99'))
    fireEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => screen.getByText('Quel type de projet ?'))
    fireEvent.click(screen.getByText('Collectif'))
    fireEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => screen.getByText('Combien de logements souhaitez-vous ?'))
    expect(document.body.textContent).not.toContain('La capacité ci-dessus')   // 0 logement : pas de jauge
    fireEvent.click(screen.getByText('Chercher le maximum de logements'))
    expect(document.body.textContent).not.toContain('La capacité ci-dessus')
  })

  it('19 : lotissement — le n° de document n\'apparaît qu\'une fois', async () => {
    vi.mocked(postEtudeParcelles).mockResolvedValue(OUT(true) as any)
    vi.mocked(postEtude).mockResolvedValue({ ...RESULTAT_LOTISSEMENT, study_id: 'EF-3ac9fc89abcd' } as any)
    renderV6(['97413000AC0264'])
    await waitFor(() => screen.getByText('AW 99'))
    fireEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => screen.getByText('Quel type de projet ?'))
    fireEvent.click(screen.getByText('Lotissement'))
    fireEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => screen.getByText('Combien de logements souhaitez-vous ?'))
    fireEvent.click(screen.getByRole('button', { name: /Analyser mon projet/ }))
    await waitFor(() => expect(screen.getByText('Division foncière')).toBeTruthy())
    expect(document.querySelectorAll('[data-num-doc]').length).toBe(1)
  })
})


// ETUDE-REPRISE-2 (étape 3) — hauteur d'étage et toiture : hypothèses AFFICHÉES et MODIFIABLES (rouge d'abord).
describe('ETUDE-REPRISE-2 — hauteurs', () => {
  it('étape 3 : étage courant et toiture saisis partent dans la requête, le résultat les affiche, « Modifier » les garde', async () => {
    vi.mocked(postEtudeParcelles).mockResolvedValue(OUT(true) as any)
    vi.mocked(postEtude).mockResolvedValue({ ...RESULTAT_T1, hypotheses: { ...RESULTAT_T1.hypotheses,
      hauteur_etage_m: 3, toiture: 'terrasse', toiture_m: 0.5,
      toiture_libelle: 'toiture-terrasse — acrotère à 0,50 m au-dessus du dernier plafond (égout = sommet)',
      hauteur_note: 'hypothèse modifiable' } } as any)
    renderV6(['97404000AW0099', '97404000AW0451'])
    await waitFor(() => screen.getByText('AW 99'))
    fireEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => screen.getByText('Quel type de projet ?'))
    fireEvent.click(screen.getByText('Collectif'))
    fireEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => screen.getByText('Combien de logements souhaitez-vous ?'))
    const etage = document.querySelector('[data-hyp-etage]') as HTMLInputElement
    expect(etage.placeholder).toBe('2,80')
    expect((document.querySelector('[data-toiture="pente"]') as HTMLButtonElement).className).toContain('bg-mint')
    fireEvent.change(etage, { target: { value: '3' } })
    fireEvent.click(document.querySelector('[data-toiture="terrasse"]') as HTMLButtonElement)
    fireEvent.change(document.querySelector('[data-etude-count="T1"]') as HTMLInputElement, { target: { value: '10' } })
    fireEvent.click(screen.getByRole('button', { name: /Analyser mon projet/ }))
    await waitFor(() => screen.getByText("Verdict de l'étude"))
    const corps = vi.mocked(postEtude).mock.calls[0][0]
    expect(corps.hypotheses?.hauteur_etage_m).toBe(3)
    expect(corps.hypotheses?.toiture).toBe('terrasse')
    const aff = document.querySelector('[data-hyp-hauteurs]') as HTMLElement
    expect(aff.textContent).toContain('3,00 m')
    expect(aff.textContent).toContain('toiture-terrasse')
    fireEvent.click(screen.getByRole('button', { name: /Modifier le programme/ }))
    await waitFor(() => screen.getByText('Combien de logements souhaitez-vous ?'))
    expect((document.querySelector('[data-hyp-etage]') as HTMLInputElement).value).toBe('3')
    expect((document.querySelector('[data-toiture="terrasse"]') as HTMLButtonElement).className).toContain('bg-mint')
  })
})
