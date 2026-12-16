import type { Filters } from '../store/useApp'
import { surfaceTerrain } from './surface'
import { pointInPolygon, distanceMeters, type LngLat } from './geo'
import { ALL_TIER_META, effectiveTier, filterableTier, type FilterTier } from './status'
import type { Statut } from './types'

export interface ParcelProps {
  idu: string
  adresse?: string | null   // M6 2a (§1.8) : adresse postale BAN (properties geojson)
  surface_m2: number | null  // DESSIN du plan (ST_Area)
  // CONTENANCE-1 (Lot B) : surface de terrain servie (contenance si présente) + provenance + dessin.
  surface_terrain_m2?: number | null
  surface_source?: 'cadastre' | 'plan' | null
  surface_dessin_m2?: number | null
  contenance_m2?: number | null
  status: Statut
  q_score: number
  a_score: number
  completeness_score: number
  sdp_residuelle_m2: number | null
  sous_densite: number | null
  evenement: string | null
  evenement_date?: string | null   // événement daté v1.3 (badge secondaire)
  flags: string[]
  cluster?: number | null  // « même propriétaire ×N » (groupe SIREN parmi les opportunités v2)
  proprio?: string | null
  centroid?: LngLat | null // calculé une fois côté client (filtre zone)
  v_score?: number | null  // Score V (signaux propriétaire — dossier de la fiche)
  v_dernier_signal?: string | null   // CRED-4 : fraîcheur du dernier signal daté
  v_band?: string | null
  owner_type?: string | null
  // M5.1 : le verdict v2 PILOTE (tier + étage 0 du run servi) — cf. verdictMeta()
  tier_v2?: string | null
  rang_v2?: number | null
  mult_v2?: number | null
  copro_v2?: boolean
  veille?: boolean
  etage0?: boolean | number
  etat_bien?: string | null   // M131 P3 : nu | bati_encore | bati_max (affichage)
  permis_pro?: boolean        // RECETTE-3 (T4) : un professionnel a déposé un permis (signal q_v14)
  fraction?: string | null    // M135 P2 : « 1/5 » ou null (« — »)
  raison?: string | null      // M135 P3 : chip raison dominante (liste île, servi)
  top5?: unknown[] | null      // M135 P3 : contributions (geojson → raison au front)
  // ── ANALYSE-1 — le NOUVEAU moteur (run candidat, table score_labuse) : servi tel quel par /filtre ──
  bande?: string | null            // A | B | C | D | 0 | NC (BANDE_META)
  signal_niveau?: string | null    // fort | moyen | faible (SIGNAL_META)
  contributions?: { sens: 'hausse' | 'baisse'; libelle: string }[] | null   // ce qui monte / ce qui baisse (FR, moteur)
  cause?: string | null            // cause d'« Analyse incomplète » (NC), en français lisible
  // CHASSE-FIX-2 (D04) — la cause de non-retenue NOMMÉE pour le client (« Non retenue — terrain
  // trop étroit… »). Servie par _q_v2_list (même helper que fiche/Dossier/Copilote). null = calculée.
  cause_libelle?: string | null
  // CHASSE-FIX-2 (C35) — propriétaire public (État/collectivité/commune/EPCI/établissement public) :
  // badge « Propriétaire public » sur la ligne, même règle DGFiP que le filtre d'exclusion.
  proprietaire_public?: boolean | null
  non_calculable?: boolean | null
  zone_fam?: string | null         // U | AU | A | N (zone PLU dominante — affichage ligne)
  zone_lib?: string | null
  // PERIMETRE-1 — distance (m) de la parcelle au point du filtre « Périmètre ». Servie par le serveur
  // (ST_Distance sur geom_2975) en mode île ; calculée au centroïde côté client en mode commune.
  // Absente (null) hors filtre Périmètre → aucune ligne « distance ».
  distance_m?: number | null
}

//: flags métier proposés au filtre (couches à drapeau) — libellés humains.
export const FLAG_DEFS: { key: string; label: string }[] = [
  { key: 'sol_pollue', label: 'Pollution' },
  { key: 'abf', label: 'ABF' },
  { key: 'icpe', label: 'ICPE' },
  { key: 'risques', label: 'Risques (PPR/aléa)' },
  { key: 'prescription_plu', label: 'Prescription PLU' },
]

// FIX-P-1 (régression G-001) — GROUPES de flags : un flag client peut recouvrir plusieurs couches
// cascade. Le geojson porte le token cascade BRUT (dryrun_cascade_results.layer_name en SOFT_FLAG) :
// pour les risques ce token est « risques » lui-même (1,8 M lignes), PAS « ppr »/« georisque_alea »
// (ceux-là sont des `kind` de spatial_layers, page Couverture — absents du geojson et de parcel_flags).
// L'ancien mapping vers ['ppr','georisque_alea'] faisait que le filtre « Risques » ne retenait AUCUNE
// parcelle. Miroir EXACT du serveur `app.PARCEL_FLAG_GROUPES`.
export const FLAG_GROUPES: Record<string, string[]> = {
  risques: ['risques'],
}

//: un flag (client) est-il porté par la parcelle ? Expand les groupes vers leurs couches cascade.
export const flagPorte = (flag: string, portes: string[] | null | undefined): boolean => {
  const couches = FLAG_GROUPES[flag] ?? [flag]
  return couches.some((c) => (portes ?? []).includes(c))
}

// M45 (P1) : filtre « par signal » (Score V) RETIRÉ — anti-filtre acté au cadrage. Score V est
// retiré du scoring (RR 0,51, M11 Phase 0) et de l'affichage (M35) ; filtrer sur un signal mort
// est un vestige. `V_SIGNAL_DEFS`/`vSignalCodes`/`f.vSignals` supprimés (front + API). L'option
// masquée « dirigeant 65+ » disparaît avec — un critère personne physique n'a pas sa place (RGPD).

// M5.1 : appartenance au PÉRIMÈTRE PAR DÉFAUT (univers v2 hors étage 0 servi) — une
// brûlante v2 « écartée matrice » appartient au périmètre ; l'étage 0 dur n'y est pas.
export const inDefaultPerimetre = (p: ParcelProps): boolean =>
  effectiveTier(p.tier_v2, p.etage0) !== 'ecartee'

// Correspondance SCOPE (tout SAUF le tier) → les compteurs par tier restent lisibles.
export function matchScope(p: ParcelProps, f: Filters, zone: LngLat[] | null): boolean {
  // FIX-SCOREMIN : le filtre scoreMin (sur q_score, matrice morte M129-B, jamais servi →
  // p.q_score toujours absent) est RETIRÉ — il ne filtrait rien côté client non plus.
  // FILTRES-FIX-1 (lot 2) : on compare la surface ARRONDIE — la même valeur que la fiche affiche
  // (fmtM2→fmtInt=Math.round) et que le SQL (round(::numeric)) ; régler la borne sur le nombre lu
  // sur la fiche fait donc ressortir la parcelle (avant : 4 500,50 affiché « 4 501 » mais < 4501).
  // CONTENANCE-1 (Lot B) : le filtre de surface porte sur la surface de TERRAIN (contenance si
  // présente, sinon dessin) — le même chiffre que la fiche et le SQL (COALESCE côté serveur).
  if (f.surfaceMin != null && Math.round(surfaceTerrain(p) ?? 0) < f.surfaceMin) return false
  if (f.surfaceMax != null && Math.round(surfaceTerrain(p) ?? Infinity) > f.surfaceMax) return false
  // RECETTE-1 (E2, Vic 04/10) — l'encart « Capacité » (SDP restante / logements / destination) est
  // RETIRÉ : plus de prédicat sdpMin ici (les champs restent inertes pour qu'un vieux hash/vue s'ouvre
  // sans erreur — cf. NUM_KEYS, la clé est simplement ignorée).
  if (f.evenement && p.evenement !== 'rouge') return false
  if (f.veille && !p.veille) return false
  if (f.horsCopro && p.copro_v2) return false
  // FIX-NU3-2 (G-001) — le filtre « Risques (PPR/aléa) » est un GROUPE : le flag client `risques`
  // recouvre les couches cascade `ppr` et `georisque_alea` (le geojson porte ces tokens bruts, pas
  // « risques »). On expand donc au match (le serveur fait la même expansion pour le compteur).
  if (f.flags.length && !f.flags.some((fl) => flagPorte(fl, p.flags))) return false
  if (f.flagsExclus.length && f.flagsExclus.some((fl) => flagPorte(fl, p.flags))) return false
  if (zone && (!p.centroid || !pointInPolygon(p.centroid, zone))) return false
  // PERIMETRE-1 — filtre « Périmètre » (adresse + rayon), en ET avec tout le reste. Miroir CLIENT (mode
  // commune, sur le géojson) du prédicat serveur ST_DWithin : ne garde que les parcelles à moins du
  // rayon du point. Côté client on mesure au CENTROÏDE (seule géométrie en mémoire) ; le serveur, lui,
  // mesure à la géométrie réelle (bord le plus proche). L'écart ne joue qu'à la frange du rayon — même
  // compromis que `zone` (centroïde). En mode île, compteur/liste/carte passent tous par le serveur.
  if (f.perimetreLon != null && f.perimetreLat != null && f.perimetreRayon != null) {
    if (!p.centroid || distanceMeters(p.centroid, [f.perimetreLon, f.perimetreLat]) > f.perimetreRayon) return false
  }
  return true
}

// filtre COMPLET : scope + tiers (vide = périmètre par défaut ; « ecartee » = étage 0 dur).
// M30 item 3 : filterableTier — les declasse_* sont sélectionnables ; vide inchangé.
export const matchAll = (p: ParcelProps, f: Filters, zone: LngLat[] | null) => {
  if (!matchScope(p, f, zone)) return false
  const t = filterableTier(p.tier_v2, p.etage0)
  if (f.tiers.length === 0) return t !== 'ecartee'
  return t != null && f.tiers.includes(t)
}

export const hasScopeFilters = (f: Filters, zone: LngLat[] | null) =>
  f.surfaceMin != null || f.surfaceMax != null ||
  f.evenement || f.veille || f.horsCopro || f.flags.length > 0 ||
  f.flagsExclus.length > 0 || f.communes.length > 0 || !!zone ||
  (f.perimetreLon != null && f.perimetreLat != null && f.perimetreRayon != null)   // PERIMETRE-1

// ── Chips actifs (token → suppression ciblée) ──
export interface Chip { token: string; label: string }

// M55-D (phase 2) : le badge « Filtres (N) » du header compte TOUS les critères actifs, où qu'ils
// aient été posés (rapides du header OU panneau). Le MODE (analyseLabuse) n'est PAS un filtre → exclu.
const F_ARRAYS: (keyof Filters)[] = ['tiers', 'flags', 'flagsExclus', 'communes', 'zonagePlu',
  'constructibilite', 'etatSol', 'zonePlu', 'proprietaireType', 'etatSociete', 'copro', 'signaux', 'droitsResiduels',
  'pmForme', 'pmApe', 'pmAge',   // KF1 (rattrapage KelFoncier) — facettes propriétaire ; pmAge = tranche d'âge (KELFONCIER-FIX-1 Lot B)
  'zfangRegime', 'frrClassement']   // FILTRES-FIX-1 (lot 1) — ZFANG/FRR comptés comme les autres facettes (badge, compteur vivant)
// RECETTE-1 (E2) — l'encart « Capacité » retiré : sdpMin/sdpMax/capaciteMin/renouvellement/
// destinationAutorisee ne sont plus comptés ni persistés (champs gardés inertes dans le store pour
// qu'un vieux hash/vue s'ouvre sans erreur ; voir NUM_KEYS/BOOL_KEYS/STR_KEYS d'où ils sont retirés).
const F_NUMS: (keyof Filters)[] = ['surfaceMin', 'surfaceMax',
  'multMin', 'rangMax', 'budgetMax', 'chargeMin', 'chargeMax',
  'prixMarcheMin', 'prixMarcheMax', 'caMin', 'pmDirigMin', 'pmDirigMax',
  'hauteurMin', 'hauteurMax', 'empriseMin', 'empriseMax']   // KELFONCIER-FIX-1 (Lot D) — filtres bâti
const F_BOOLS: (keyof Filters)[] = ['evenement', 'veille', 'horsCopro', 'personneMorale',
  'sousDensite', 'npnru', 'adresseAbsente', 'marcheFiable', 'modeBRentable',
  'empriseSature',   // CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — « Saturé » (emprise > 100 %)
  'afficherVoiries']   // COCORICO-4 (lot M) — « Afficher les voiries et espaces communs »
// KF1 — champs texte libres (dénomination, SIREN) : comptés/persistés comme les autres.
// EPF-1 — terrainEpf (seulement|exclure) compté comme un critère actif (vide = peu importe).
const F_STRS: (keyof Filters)[] = ['pmDenom', 'pmSiren', 'terrainEpf']

export function countActiveFilters(f: Filters): number {
  let n = 0
  for (const k of F_ARRAYS) if ((f[k] as unknown[]).length) n++
  for (const k of F_NUMS) if (f[k] != null) n++
  for (const k of F_BOOLS) if (f[k]) n++
  for (const k of F_STRS) if (f[k]) n++
  // PERIMETRE-1 — le « Périmètre » compte pour UN seul filtre (jamais +3 pour lon/lat/rayon) : ses
  // champs sont sérialisés dans le hash (NUM_KEYS/STR_KEYS) mais volontairement HORS des tables de
  // comptage (F_NUMS/F_STRS) — le trio lon/lat/rayon est le fait déclencheur, compté une fois.
  if (f.perimetreLon != null && f.perimetreLat != null && f.perimetreRayon != null) n++
  return n
}

// M55-D stage 4 : ÉTAGE① « le terrain » = faits objectifs, valables sans aucune analyse. Tout le
// RESTE = ÉTAGE② « le regard LABUSE » (opinion, issue du scoring). Un critère d'opinion actif
// ALLUME l'interrupteur (biunivoque) ; le défaut est ÉTEINT (analyse coupée, tri factuel).
const TERRAIN_FIELDS = new Set<keyof Filters>(['surfaceMin', 'surfaceMax', 'zonagePlu', 'zonePlu',
  'etatSol', 'flags', 'flagsExclus', 'communes',
  'signaux',   // M55-D stage 6 : les Signaux de vie = ÉVÉNEMENTS SOURCÉS, filtrables sans analyse
  // RECETTE-1 (E2) — la Capacité (SDP restante / logements / destination) est retirée du panneau.
  'pmForme', 'pmApe', 'pmAge', 'pmDirigMin', 'pmDirigMax',   // KF1 — critères propriétaire = faits (DGFiP/INPI), pas une opinion LABUSE
  'hauteurMin', 'hauteurMax', 'empriseMin', 'empriseMax', 'empriseSature',   // KELFONCIER-FIX-1 (Lot D) + CHASSE-INVARIANTS-FIX-1 (Lot 1) — le bâti mesuré = un FAIT (LiDAR/run servi), pas une opinion
  'zfangRegime', 'frrClassement',   // FILTRES-FIX-1 (lot 1) — statut fiscal de la commune = un FAIT (territoire_fiscal), pas une opinion
  'afficherVoiries'])   // COCORICO-4 (lot M) — réafficher les voiries = un choix d'affichage FACTUEL (jamais une opinion LABUSE)
export function hasOpinion(f: Filters): boolean {
  for (const k of F_ARRAYS) if (!TERRAIN_FIELDS.has(k) && (f[k] as unknown[]).length) return true
  for (const k of F_NUMS) if (!TERRAIN_FIELDS.has(k) && f[k] != null) return true
  for (const k of F_BOOLS) if (!TERRAIN_FIELDS.has(k) && f[k]) return true
  return false
}

// M55-D stage 6 : RÉCAP des critères pour la phrase de la Révélation — les plus parlants,
// plafonné à `max` (4 par défaut, sinon « … ») ; vide → null (la phrase dit « Selon vos
// critères : » tel quel). M55-M point 3 : `max` réglable — le bandeau d'analyse stocke le récap
// COMPLET (max=Infinity, aucun « … ») pour le title/survol, la troncature d'affichage étant
// portée par le CSS (truncate). Les appelants historiques gardent le plafond 4.
export function resumeCriteres(f: Filters, signalLabels: Record<string, string> = {}, max = 4): string | null {
  const parts: string[] = []
  if (f.communes.length) parts.push(f.communes.length === 1 ? f.communes[0] : `${f.communes.length} communes`)
  // PERIMETRE-1 — « ≤ 1 km de <adresse> » dans le récap (veille + bandeau de la Révélation).
  if (f.perimetreLon != null && f.perimetreLat != null && f.perimetreRayon != null) {
    const r = f.perimetreRayon >= 1000 ? `${f.perimetreRayon / 1000} km` : `${f.perimetreRayon} m`
    parts.push(`≤ ${r}${f.perimetreAdresse ? ` de ${f.perimetreAdresse}` : ''}`)
  }
  if (f.surfaceMin != null && f.surfaceMax != null) parts.push(`${f.surfaceMin.toLocaleString('fr-FR')}–${f.surfaceMax.toLocaleString('fr-FR')} m²`)
  else if (f.surfaceMin != null) parts.push(`> ${f.surfaceMin.toLocaleString('fr-FR')} m²`)
  else if (f.surfaceMax != null) parts.push(`< ${f.surfaceMax.toLocaleString('fr-FR')} m²`)
  if (f.zonagePlu.length) parts.push(`zone ${f.zonagePlu.join('/')}`)
  // RECETTE-1 (E2) — groupe Capacité (SDP restante / logements / destination) retiré du récap.
  if (f.etatSol.length === 1) parts.push(f.etatSol[0] === 'nu' ? 'terrain nu' : 'bâti')
  // KELFONCIER-FIX-1 (Lot D) — filtres bâti dans le récap de la Révélation.
  if (f.hauteurMin != null && f.hauteurMax != null) parts.push(`hauteur ${f.hauteurMin}–${f.hauteurMax} m`)
  else if (f.hauteurMin != null) parts.push(`hauteur ≥ ${f.hauteurMin} m`)
  else if (f.hauteurMax != null) parts.push(`hauteur ≤ ${f.hauteurMax} m`)
  if (f.empriseMin != null && f.empriseMax != null) parts.push(`emprise ${f.empriseMin}–${f.empriseMax} %`)
  else if (f.empriseMin != null) parts.push(`emprise ≥ ${f.empriseMin} %`)
  else if (f.empriseMax != null) parts.push(`emprise ≤ ${f.empriseMax} %`)
  for (const sg of f.signaux) parts.push(signalLabels[sg] ?? sg)
  if (f.tiers.length) parts.push(`tiers ${f.tiers.length}`)
  if (!parts.length) return null
  return parts.length > max ? parts.slice(0, max).join(', ') + ', …' : parts.join(', ')
}

export function activeChips(f: Filters): Chip[] {
  const out: Chip[] = []
  for (const t of f.tiers) out.push({ token: `tier:${t}`, label: ALL_TIER_META[t].label })
  if (f.surfaceMin != null) out.push({ token: 'surfaceMin', label: `≥ ${f.surfaceMin.toLocaleString('fr-FR')} m²` })
  if (f.surfaceMax != null) out.push({ token: 'surfaceMax', label: `≤ ${f.surfaceMax.toLocaleString('fr-FR')} m²` })
  // RECETTE-1 (E2) — chip « SDP ≥ … » (Capacité) retiré.
  if (f.evenement) out.push({ token: 'evenement', label: '● Événement' })
  if (f.veille) out.push({ token: 'veille', label: 'Veille succession' })
  if (f.horsCopro) out.push({ token: 'horsCopro', label: 'Hors copro' })
  for (const fl of f.flags) out.push({ token: `flag:${fl}`, label: FLAG_DEFS.find((d) => d.key === fl)?.label ?? fl })
  for (const fl of f.flagsExclus) out.push({ token: `flagx:${fl}`, label: `Sans ${FLAG_DEFS.find((d) => d.key === fl)?.label ?? fl}` })
  if (f.communes.length) out.push({ token: 'communes', label: `Secteur (${f.communes.length} communes)` })
  // PERIMETRE-1 — chip « Périmètre » (une seule croix pour tout retirer, cf. removeToken).
  if (f.perimetreLon != null && f.perimetreLat != null && f.perimetreRayon != null) {
    const r = f.perimetreRayon >= 1000 ? `${f.perimetreRayon / 1000} km` : `${f.perimetreRayon} m`
    out.push({ token: 'perimetre', label: `Périmètre ≤ ${r}` })
  }
  return out
}

export function removeToken(f: Filters, token: string): Filters {
  if (token.startsWith('tier:')) return { ...f, tiers: f.tiers.filter((t) => t !== token.slice(5)) }
  if (token.startsWith('flag:')) return { ...f, flags: f.flags.filter((x) => x !== token.slice(5)) }
  if (token.startsWith('flagx:')) return { ...f, flagsExclus: f.flagsExclus.filter((x) => x !== token.slice(6)) }
  if (token === 'communes') return { ...f, communes: [] }
  // PERIMETRE-1 — une croix retire le périmètre ENTIER (point + rayon + libellé).
  if (token === 'perimetre') return { ...f, perimetreAdresse: null, perimetreLon: null, perimetreLat: null, perimetreRayon: null }
  if (token === 'evenement') return { ...f, evenement: false }
  if (token === 'veille') return { ...f, veille: false }
  if (token === 'horsCopro') return { ...f, horsCopro: false }
  return { ...f, [token]: null }
}

// ── URL partageable (hash #f=…) : une recherche = un lien ──
// M5.1 : `tv` (tiers v2) remplace `st` (statuts matrice) — les anciens liens `st=`
// sont ignorés proprement (périmètre par défaut), consigné au rapport.
// M55-D (phase 2, Q2 Vic) : persistance COMPLÈTE — CHAQUE champ de `Filters` a une clé courte, si
// bien que l'URL, « Mes vues » et les veilles (qui appellent tous filtersToHash) capturent enfin
// tout (avant : 11 champs sur ~35, le reste session-only). Piloté par tables → aucun oubli
// possible. Clés HISTORIQUES conservées (tv/smin/smax/sdp/ev/vs2/hc/fl/fx/cs/z) : un ancien
// lien s'ouvre à l'identique. FIX-SCOREMIN : la clé `q` (scoreMin, matrice morte) est RETIRÉE —
// un vieux lien portant `q=` est désormais ignoré proprement (au lieu d'être lu puis jamais filtré).
// RECETTE-1 (E2) — les clés de l'encart Capacité (sdp/sdpx/cap/rnv/dst) sont RETIRÉES des tables de
// hash : un vieux lien / une vue / une veille qui les porte s'ouvre SANS erreur, la clé est simplement
// ignorée (même mécanique que les clés mortes `q`/`fl` plus haut). Aucune nouvelle vue ne les sérialise.
const NUM_KEYS: [keyof Filters, string][] = [
  ['surfaceMin', 'smin'], ['surfaceMax', 'smax'],
  ['multMin', 'mm'], ['rangMax', 'rm'],
  ['budgetMax', 'bud'], ['chargeMin', 'chmin'], ['chargeMax', 'chmax'],
  ['prixMarcheMin', 'pmin'], ['prixMarcheMax', 'pmax'], ['caMin', 'ca'],
  ['pmDirigMin', 'pdmin'], ['pmDirigMax', 'pdmax'],   // KF1 — nombre de dirigeants
  ['hauteurMin', 'hmin'], ['hauteurMax', 'hmax'],   // KELFONCIER-FIX-1 (Lot D) — hauteur LiDAR (m)
  ['empriseMin', 'emin'], ['empriseMax', 'emax'],   // KELFONCIER-FIX-1 (Lot D) — emprise bâtie (%)
  // PERIMETRE-1 — point + rayon du filtre « Périmètre », PERSISTÉS (URL, Mes vues, veille) comme toute
  // facette, pour ne PAS refaire le défaut ZFANG/FRR (champs oubliés des tables → hors du hash). Hors
  // des tables de comptage (F_NUMS) : comptés une fois via countActiveFilters, pas trois.
  ['perimetreLon', 'plon'], ['perimetreLat', 'plat'], ['perimetreRayon', 'pray'],
]
const BOOL_KEYS: [keyof Filters, string][] = [
  ['evenement', 'ev'], ['veille', 'vs2'], ['horsCopro', 'hc'], ['personneMorale', 'pm'],
  ['sousDensite', 'sd'], ['npnru', 'np'],
  ['adresseAbsente', 'aa'], ['marcheFiable', 'mf'], ['modeBRentable', 'mb'],
  ['empriseSature', 'esa'],   // CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — « Saturé » (emprise > 100 %)
  ['afficherVoiries', 'av'],   // COCORICO-4 (lot M) — « Afficher les voiries et espaces communs »
]
// M55-D stage 7 : la clé legacy `fl` (flags contraintes de secteur) n'est PLUS lue ni écrite —
// la sous-section a quitté le panneau (les flags restent en fiche/couches). Un vieux lien
// portant fl=… s'ouvre SANS erreur, la clé est simplement ignorée (aucun état filtre orphelin).
const CSV_KEYS: [keyof Filters, string][] = [
  ['flagsExclus', 'fx'], ['communes', 'cs'], ['zonagePlu', 'zf'],
  ['signaux', 'sv'],
  ['constructibilite', 'cst'], ['etatSol', 'es'], ['zonePlu', 'zpx'],
  ['proprietaireType', 'pt'], ['etatSociete', 'soc'], ['copro', 'cp'], ['droitsResiduels', 'drr'],
  ['pmForme', 'pmf'], ['pmApe', 'pma'], ['pmAge', 'pag'],   // KF1 — forme juridique / code APE / tranche d'âge dirigeant (KELFONCIER-FIX-1 Lot B)
  ['zfangRegime', 'zfa'], ['frrClassement', 'frr'],   // FILTRES-FIX-1 (lot 1) — ZFANG/FRR persistés (URL, Mes vues, veille)
]
// KF1 — clés texte (dénomination, SIREN) : persistées telles quelles dans le hash.
// RECETTE-1 (E2) — `dst` (destination autorisée, encart Capacité) retiré : clé ignorée à l'ouverture.
const STR_KEYS: [keyof Filters, string][] = [['pmDenom', 'pmd'], ['pmSiren', 'pms'],
  ['perimetreAdresse', 'padr'],   // PERIMETRE-1 — libellé d'affichage du point (le filtre vit dans plon/plat/pray)
  ['terrainEpf', 'epf']]   // EPF-1 — « Terrains EPF » (seulement|exclure)

export function filtersToHash(f: Filters, zone: LngLat[] | null): string {
  const p = new URLSearchParams()
  if (f.tiers.length) p.set('tv', f.tiers.join(','))
  for (const [k, key] of NUM_KEYS) { const v = f[k] as number | null; if (v != null) p.set(key, String(v)) }
  for (const [k, key] of BOOL_KEYS) { if (f[k]) p.set(key, '1') }
  for (const [k, key] of CSV_KEYS) { const a = f[k] as string[]; if (a.length) p.set(key, a.join(',')) }
  for (const [k, key] of STR_KEYS) { const v = f[k] as string | null; if (v) p.set(key, v) }   // KF1
  // M55-D stage 4 : l'interrupteur « analyse » est ÉTEINT par défaut — on écrit l'exception (allumé).
  if (f.analyseLabuse) p.set('al', '1')
  if (zone) p.set('z', zone.map(([x, y]) => `${x.toFixed(5)}_${y.toFixed(5)}`).join('~'))
  const s = p.toString()
  return s ? `#f=1&${s}` : ''
}

const TIER_KEYS = Object.keys(ALL_TIER_META)   // M30 : liens partagés avec declasse_* valides
// M55-G suite point 4 : les 7 signaux SERVIS par l'UI (même liste que le panneau Filtres) —
// toute autre clé sv= est ignorée à la lecture (nu_pm / cession supprimés de l'UI).
// FILTRE-NETTOYAGE #4 — « succession » (parcel_veille_succession) rejoint les signaux servis ;
// « assemblage » reste valide (relocalisé dans « Le bien », toujours un signal backend).
const SIGNAUX_VALIDES = ['pm_privee', 'procedure', 'permis_actif', 'permis_caduc',
  'friche', 'assemblage', 'defisc', 'succession']

export function filtersFromHash(hash: string): { filters: Partial<Filters>; zone: LngLat[] | null } | null {
  if (!hash.includes('f=1')) return null
  const p = new URLSearchParams(hash.replace(/^#/, ''))
  const num = (k: string) => (p.get(k) != null && p.get(k) !== '' ? Number(p.get(k)) : null)
  const zone = p.get('z')
    ? (p.get('z')!.split('~').map((s) => s.split('_').map(Number) as LngLat)) : null
  const f: Record<string, unknown> = {
    tiers: (p.get('tv')?.split(',').filter((t) => TIER_KEYS.includes(t)) ?? []) as FilterTier[],
  }
  for (const [k, key] of NUM_KEYS) f[k] = num(key)
  for (const [k, key] of BOOL_KEYS) f[k] = p.get(key) === '1'
  for (const [k, key] of CSV_KEYS) f[k] = p.get(key)?.split(',').filter(Boolean) ?? []
  for (const [k, key] of STR_KEYS) f[k] = p.get(key) || null   // KF1 — dénomination / SIREN
  // M55-G suite point 4 : seules les clés de signaux SERVIES par l'UI passent — un vieux lien
  // portant `sv=nu_pm` ou `sv=cession` (signaux supprimés) s'ouvre sans erreur, la clé est
  // ignorée (jamais un filtre actif invisible ; le backend, lui, reste intact).
  f.signaux = (f.signaux as string[]).filter((s) => SIGNAUX_VALIDES.includes(s))
  // M101 A2 : les clés legacy d'état du sol (bati_marginal/bati_sature/bati_revele) se PLIENT
  // sur 'bati' — un vieux lien reste actif (jamais un no-op silencieux), le backend fait de même.
  f.etatSol = Array.from(new Set((f.etatSol as string[])
    .map((s) => (['bati_marginal', 'bati_sature', 'bati_revele'].includes(s) ? 'bati' : s))
    .filter((s) => ['nu', 'bati'].includes(s))))
  // RETOUCHES-1216 (3) — « Autre public » découpé : une ancienne clé `autre_public` (groupes DGFiP 1, 2, 3,
  // 9) se DÉPLIE en ses quatre cases (État, Région, Département, établissements publics) — même périmètre,
  // un vieux lien / une vue / une veille s'ouvre à l'identique et affiche les cases réellement cochées.
  const pt = f.proprietaireType as string[]
  if (pt.includes('autre_public')) {
    f.proprietaireType = Array.from(new Set(pt.flatMap((x) => (x === 'autre_public'
      ? ['etat', 'region', 'departement', 'etab_public'] : [x]))))
  }
  // M55-D stage 6 : le flag binaire « Avec événement (BODACC) » est REMPLACÉ par le groupe
  // Signaux de vie — un vieux lien `ev=1` mappe vers le signal « procédure collective ».
  if (p.get('ev') === '1') {
    f.evenement = false
    f.signaux = Array.from(new Set([...(f.signaux as string[]), 'procedure']))
  }
  // M55-D stage 4 : interrupteur ALLUMÉ si `al=1` OU si un critère d'opinion est présent (vieux lien
  // `tv=chaude` → allumé, « il porte un tier »). Terrain-only (ex. `smin=2000`) → éteint.
  f.analyseLabuse = p.get('al') === '1' || hasOpinion(f as unknown as Filters)
  return { filters: f as Partial<Filters>, zone: zone && zone.length >= 3 ? zone : null }
}
