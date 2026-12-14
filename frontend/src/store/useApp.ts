import { create } from 'zustand'
import type { FicheLine, ReferencePermis } from '../lib/types'
import type { FilterTier } from '../lib/status'

// M26-B : 'copilote' = l'écran Copilote (instruction de dossier, event log SSE) — vue de
// premier niveau, la maquette B4 est pleine largeur (pas un module du panneau 320 px).
// M65 P4 : la vue 'ia' (IAStub « Recherche ») est retirée du rail et de l'app — la recherche NL
// vit dans l'omnibox du header, le montage de projet dans le Copilote.
// DASHBOARD-V1 — 'admin' = Tour de contrôle (accès réservé ; les endpoints /admin/* portent la garde).
// RADAR-CATÉGORIE (T1) — 'radar' devient une VUE de premier niveau (plein écran, comme crm/projets),
// plus un module du panneau Outils. Layout : rail · panneau listing (434px) · carte.
// RV2-V3 — 'veille' rejoint les vues plein écran : la Veille quitte le panneau à DROITE pour une
// catégorie plein écran à GAUCHE (patron Radar), avec ses deux portes (Le foncier / Les annonces).
// DOCS-1 (Lot A) — 'documents' = la catégorie Documents (catalogue + porte + bibliothèque), vue de
// premier niveau pleine largeur (comme crm/projets/sources). 3ᵉ dans le rail, après Outils.
export type View = 'cartes' | 'crm' | 'sources' | 'projets' | 'copilote' | 'admin' | 'radar' | 'veille' | 'documents'

// RADAR-2 (Lot 1) — les écrans du hub Radar plein écran (SANS carte). La Veille n'est plus une entrée
// du rail : on l'atteint par la porte « Veille » du hub Radar (view:'radar'). 'veille' = ses deux portes.
export type RadarEcran = 'portes' | 'radar' | 'veille' | 'veille-foncier' | 'veille-annonces'
// JOHN-TAYLOR-2 — une enquête à poser à John depuis une carte « ça casse » du Tableau de bord.
export type JohnEnquete = { cle?: string; titre?: string; mode?: 'casse' | 'code' }

// FIX-FILTRES F6 (choix assumé, non un bug) : ces couches sont du CONTEXTE — elles s'affichent
// ENTIÈRES, DÉCOUPLÉES des filtres du panneau (qui, eux, ne pilotent que la couche Parcelles).
// Restreindre les parcelles ne restreint pas les équipements/zonages/dispositifs affichés.
export interface LayerToggles {
  zonage: boolean
  zonage_parcelle: boolean // M6.1 / M55-A : couche parcellaire UNIQUE — colore toutes les parcelles
                           // par famille PLU (U/AU/A/N), + étiquette du code au zoom et popup au clic
                           // (l'ancienne case « colorisation » y est fusionnée, M55-A fusion A)
  parcelles: boolean
  ppr: boolean
  parc: boolean
  znieff: boolean       // M137-U : ZNIEFF (inventaire patrimoine naturel, type I/II) — CONTRAINTE
  limites: boolean
  anru: boolean
  equipements: boolean         // équipements OpenStreetMap (kind 'amenite')
  equipements_bpe: boolean     // M137-U : équipements INSEE BPE (kind 'amenite_bpe') — item séparé
  communes: boolean   // P11 : limites communales (ligne verte, contours officiels)
  cinquante_pas: boolean // M6.1 : réserve des 50 pas géométriques (bande littorale outre-mer)
  alea_inondation: boolean // M106 P1 : aléa inondation DEAL (kind=georisque_alea, subtype dédié) —
  alea_mvt: boolean        // le zonage PPR réglementaire reste agrégé (multirisque insécable)
  transport: boolean       // RETOURS-14 S7 : transport public — LIGNES ET ARRÊTS ensemble (fusion,
                           // demande Vic) ; les arrêts restent cliquables (bulle nom + lignes + réseau)
  lignes_ht: boolean       // RETOURS-14 S9 : LIGNES ÉLECTRIQUES fusionnées — HTA (EDF open data) +
                           // HTB (BD TOPO) sous une seule entrée, deux styles en légende
  tcsp: boolean            // RETOURS-14 S8 : « Stationnement allégé — TCSP (art. L151-36) » —
                           // zone 800 m + parcelles teintées + stations + voies en site propre
  axes: boolean            // M106-B P3 : axes structurants BD TOPO (importance IGN 1-2, ardoise)
  renouv: boolean     // M-RENOUV : segment Renouvellement (occupées, potentiel) — OFF par défaut
  couleurs_verdict: boolean // M55-G point 8 : palette des tiers en COUCHE activable — imposée
                            // seulement en mode analyse ; en tri factuel rien n'est imposé
  // M134 — couche « Dispositifs et périmètres » (anru y est déjà réuni)
  qpv: boolean         // quartiers prioritaires (QPV 2024, géométrie)
  tva_primo: boolean   // bande TVA réduite primo-accédant (QPV + 500 m, dérivé LABUSE)
  zfang: boolean       // zone franche d'activité (aplat commune, régime renforcé/standard)
  frr: boolean         // france ruralités revitalisation (aplat commune)
  vefa_neuf: boolean   // SECTEUR-2 (T4) : prix du logement neuf (VEFA acté DVF), aplat commune choropleth
  // SOURCES-1 lot 1 — contraintes du droit des sols (GPU / DGAC via GPU) : ER, EBC, DPU, PEB, SUP
  er: boolean          // emplacements réservés (prescriptions GPU typepsc 05)
  ebc: boolean         // espaces boisés classés (typepsc 01, L113-1 CU)
  dpu: boolean         // droit de préemption urbain (info-surf typeinf 04, couverture partielle dite)
  peb: boolean         // plan d'exposition au bruit (typeinf 27, zones A-D — Pierrefonds non publié)
  sup: boolean         // servitudes d'utilité publique (assiettes GPU, une catégorie par subtype)
  // SOURCES-1 lot 2 — la nature et l'eau (DEAL Carmen, RPG)
  dpf: boolean         // ravines et reculs — domaine public fluvial (marchepied 3,25 m)
  endiguement: boolean // SOURCES-2 lot 3 — digues + zones protégées (inondation résiduelle)
  zone_humide: boolean // zones humides (inventaires DEAL par secteurs)
  sis: boolean         // secteurs d'information sur les sols (périmètres réglementaires)
  casias: boolean      // anciens sites industriels (inventaire historique)
  bruit_route: boolean // classement sonore : bandes des secteurs affectés (cat 1-5)
  bruit_carte: boolean // cartes de bruit stratégiques : dépassements Lden/Ln
  artificialisation: boolean // REPARATIONS-1 lot 5 — Artificialisation (OCS GE), off par défaut
  enp: boolean         // espaces naturels protégés (réserves, APB, conservatoire, Ramsar, sites)
  rpg: boolean         // cultures déclarées (RPG — canne CSA dominante)
}

// Filtres actifs — appliqués EN MÊME TEMPS à la carte, la liste et les compteurs, et
// SÉRIALISÉS DANS L'URL (#f=…) : une recherche = un lien partageable.
// M5.1 : le PILOTAGE passe aux TIERS v2 (`tiers`) — le filtre `statuts` (matrice) et le
// tier v1.3 `brulantes` disparaissent de l'app (API : deprecated, servis par legacy=1).
export interface Filters {
  tiers: FilterTier[]        // vide = univers v2 hors étage 0 servi (M30 : déclassements inclus)
  surfaceMin: number | null
  surfaceMax: number | null
  sdpMin: number | null      // SDP résiduelle minimale (m²)
  evenement: boolean         // seulement les parcelles à événement (BODACC rouge)
  veille: boolean            // veille succession (radar patrimonial)
  horsCopro: boolean         // toggle copro : masquer les copropriétés
  flags: string[]            // flags actifs requis (au moins un)
  flagsExclus: string[]      // copilote-projet : contraintes RÉDHIBITOIRES (aucun de ces flags)
  communes: string[]         // R2 : secteur du cadreur (multi-communes, mode île)
  personneMorale: boolean    // M11 B2 : détenue par une personne morale (DGFiP public — SCI/société/…)
  zonagePlu: string[]        // M11 B2 : zonage PLU par famille (U/AU/A/N) — au moins une
  // M45 (P2a) — barre niveau 1 + tiroir « Puis-je construire ? »
  sdpMax: number | null              // SDP résiduelle maximale (m²)
  constructibilite: string[]         // constructible / au_conditionnelle / fermee / inconstructible / rnu
  etatSol: string[]                  // nu / bati_marginal / bati_sature / bati_revele
  capaciteMin: number | null         // capacité logements ESTIMÉE >= N (dérivée SDP)
  destinationAutorisee: string | null  // FAISABILITE-1 lot B — sous-destination R151-28 (slug) admise dans la zone
  zonePlu: string[]                  // zone PLU EXACTE (libellés, ex. UA, UB, 2AU)
  analyseLabuse: boolean             // interrupteur : appliquer le classement LABUSE (tiers). ÉTEINT par défaut (cf. EMPTY_FILTERS ci-dessous, M55-D stage 4 — tri factuel sans opinion).
  // M45 (P2d) — tiroirs éco / mutation / propriété / veille
  sousDensite: boolean
  multMin: number | null
  rangMax: number | null
  renouvellement: boolean
  proprietaireType: string[]
  droitsResiduels: string[]   // M129-D P3 : 'encore' | 'maximum' (fait M125)         // pm / bailleur / pp
  etatSociete: string[]              // cessee / radiee / procedure (M43 factuel)
  copro: string[]                    // avec / sans (RNIC)
  npnru: boolean
  adresseAbsente: boolean
  // COUCHES-2 point 4 — statut ZFANG (renforce/standard) et FRR (totalite/partie/hors) de la commune
  // de la parcelle. Multi-sélection ; source unique territoire_fiscal (carte + fiche + filtre).
  zfangRegime: string[]
  frrClassement: string[]
  // M45-B (Lot 1) — tiroir Économie
  budgetMax: number | null           // prix d'achat max admissible ≤ budget (Mon budget)
  chargeMin: number | null
  chargeMax: number | null
  prixMarcheMin: number | null       // €/m² terrain DVF
  prixMarcheMax: number | null
  marcheFiable: boolean              // secteur n≥3 ventes
  caMin: number | null               // bilan CA indicatif ≥ N
  modeBRentable: boolean             // mode B rentable au paramètre courant (curseur session)
  // M55-D stage 6 — SIGNAUX DE VIE (8 validés Vic) : événements SOURCÉS, filtrables sans analyse.
  // OU entre signaux du groupe, ET avec le reste. Clés : procedure, permis_actif, permis_caduc,
  // defisc, nu_pm, friche, cession, assemblage.
  signaux: string[]
  // KF1 (rattrapage KelFoncier) — section « Propriétaire », branchée sur les facettes DGFiP
  // (millésime 2025). personneMorale (booléen ci-dessus) porte déjà « oui ». Les critères fins :
  pmDenom: string | null        // dénomination exacte (autocomplétée) → pm_denom
  pmSiren: string | null         // un ou plusieurs SIREN, séparés par virgule → pm_siren
  pmForme: string[]              // formes juridiques (codes réels des facettes) → pm_forme
  pmApe: string[]                // codes APE / activités (codes réels des facettes) → pm_ape
  pmDirigMin: number | null      // nombre de dirigeants (min) → pm_dirig_min
  pmDirigMax: number | null      // nombre de dirigeants (max) → pm_dirig_max
  // KELFONCIER-FIX-1 (Lot B) — TRANCHE d'âge du dirigeant (jamais l'âge exact) : moins50 / 50_69 / 70plus → pm_age
  pmAge: string[]
  // KELFONCIER-FIX-1 (Lot D) — filtres BÂTI : hauteur LiDAR faîtage (m) et emprise bâtie (%),
  // MÊME source que la fiche §3 Bâti (batiment_hauteur_lidar / parcel_residuel.taux_emprise_pct du run servi).
  hauteurMin: number | null      // hauteur LiDAR faîtage minimale (m) → hauteur_min
  hauteurMax: number | null      // hauteur LiDAR faîtage maximale (m) → hauteur_max
  empriseMin: number | null      // emprise bâtie minimale (%) → emprise_min
  empriseMax: number | null      // emprise bâtie maximale (%) → emprise_max
  // CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — « Saturé » (bâti dépasse le plafond d'emprise, taux > 100 %)
  // est une VALEUR à part entière : le range 0–100 ne peut pas l'atteindre, cette case la retrouve.
  empriseSature: boolean         // emprise bâtie saturée (> 100 %) → emprise_sature
  // CLASSEMENT-USAGE-1 — tri par usage « À construire » : ne garde que les parcelles où l'on peut
  // RÉELLEMENT bâtir (zone ouverte ET SDP restante > 0, règle unique back) → a_construire=1. Classées
  // par probabilité de vente (rang). Coule dans la liste ET la carte (mêmes filterParams). Mémorisé compte.
  aConstruire: boolean
  // PERIMETRE-1 — filtre « Périmètre » (adresse + rayon). Un POINT (lon/lat, fourni par la recherche
  // d'adresse EXISTANTE — AddressAutocomplete, aucun géocodeur neuf) + un rayon en MÈTRES (1000 / 2000
  // / 5000). Ne ressortent que les parcelles dont la géométrie est à moins du rayon du point
  // (ST_DWithin sur geom_2975, projection locale La Réunion). Se combine en ET avec tout le reste. Les
  // 4 champs sont sérialisés dans le hash (padr/plon/plat/pray) → URL, Mes vues, veille ; le COMPTEUR
  // les voit comme UN seul filtre (cf. countActiveFilters). perimetreAdresse = le libellé d'affichage ;
  // le filtre, lui, ne dépend QUE de lon/lat/rayon (un vieux lien sans libellé filtre quand même).
  perimetreAdresse: string | null
  perimetreLon: number | null
  perimetreLat: number | null
  perimetreRayon: number | null   // rayon en mètres (1000 par défaut quand une adresse est posée)
  // EPF-1 — filtre « Terrains EPF », porte sur la PROPRIÉTÉ ACTUELLE (DGFiP, SIREN 444704977, lu en
  // direct). Trois états : null (peu importe) | 'seulement' | 'exclure'. Sérialisé `epf` (comme les
  // autres STR_KEYS : absent ↔ null, d'où le défaut null — round-trip hash stable).
  terrainEpf: string | null
  // COCORICO-4 (lot M, temps 2) — case « Afficher les voiries et espaces communs ». Par défaut FAUX :
  // les parcelles marquées parcel_voirie sont MASQUÉES des listes (serveur). Cochée, elle les
  // réaffiche. Sérialisée dans le hash (`av`) comme les autres bool (URL, Mes vues, veille).
  afficherVoiries: boolean
}

export const EMPTY_FILTERS: Filters = {
  tiers: [], surfaceMin: null, surfaceMax: null, sdpMin: null,
  evenement: false, veille: false, horsCopro: false,
  flags: [], flagsExclus: [], communes: [],
  personneMorale: false, zonagePlu: [],
  sdpMax: null, constructibilite: [], etatSol: [], capaciteMin: null, destinationAutorisee: null, zonePlu: [],
  analyseLabuse: false,   // M55-D stage 4 : interrupteur « regard LABUSE » ÉTEINT par défaut (tri factuel)
  sousDensite: false, multMin: null, rangMax: null, renouvellement: false,
  proprietaireType: [], droitsResiduels: [], etatSociete: [], copro: [], npnru: false, adresseAbsente: false,
  zfangRegime: [], frrClassement: [],
  budgetMax: null, chargeMin: null, chargeMax: null, prixMarcheMin: null, prixMarcheMax: null,
  marcheFiable: false, caMin: null, modeBRentable: false,
  signaux: [],
  pmDenom: null, pmSiren: null, pmForme: [], pmApe: [], pmDirigMin: null, pmDirigMax: null,
  pmAge: [],
  hauteurMin: null, hauteurMax: null, empriseMin: null, empriseMax: null, empriseSature: false,
  aConstruire: false,   // CLASSEMENT-USAGE-1 — tri par usage « Va se vendre » par défaut
  perimetreAdresse: null, perimetreLon: null, perimetreLat: null, perimetreRayon: null,   // PERIMETRE-1
  terrainEpf: null,   // EPF-1 (null = peu importe)
  afficherVoiries: false,   // COCORICO-4 (lot M) — voiries/espaces communs masqués par défaut
}

// M45-B (Lot 2) — curseur mode B PARTAGÉ (session unique, rien persisté) : travaux + loyer +
// rendement, lus par la fiche ET le filtre (mode_b_rentable). Défauts = plafond BOFiP base + repères.
export interface ModeBParams { travauxM2: number; loyerM2: number; rendementPct: number }
// M59-P1 (bug défaut travaux) : SOURCE UNIQUE = le back (bilan.py MODE_B_TRAVAUX_M2_DEFAUT = 1500,
// ce qui a servi à la mesure P0 : fiche initiale = compute_mode_b sans paramètre). Ce miroir front
// DOIT suivre cette valeur — sinon le montant initial (1500) et le montant après premier mouvement
// de curseur (ex-1200) divergeaient. Toute évolution se fait côté back.
export const MODE_B_DEFAUT: ModeBParams = { travauxM2: 1500, loyerM2: 12.21, rendementPct: 6 }

// brouillon d'un projet issu de l'entretien : la fiche + la dérivation moteur (filtres, SDP
// besoin) — porté jusqu'à la restitution où « Enregistrer ce projet » le persiste (V3).
export interface ProjetBrouillon {
  fiche: Record<string, unknown>
  nom: string
  filtres: Record<string, unknown>
  sdp_besoin_m2: number | null
}

// restitution : compteur + top cliquables ; V3 : « pourquoi » par parcelle + contexte projet.
export interface IaTop { idu: string; commune: string; q_score: number; mult_v2?: number | null; rang_v2?: number | null; pourquoi?: string[] }
export interface IaRestitution {
  n: number
  phrase: string
  top: IaTop[]
  // présent = restitution de PROJET : active « Enregistrer ce projet » + « Exporter PDF »
  projet?: { nom: string; fiche: Record<string, unknown>; id?: number; programme?: Record<string, unknown> | null } | null
  // Item 2 (UX V1) : la traduction EXACTE du serveur voyage jusqu'à la restitution — l'utilisateur
  // ne prend JAMAIS un repli mots-clés pour une vraie traduction (badge « mode mots-clés »).
  explanation?: string | null
  stub?: boolean
  // M11 B1 : critères compris mais hors des 14 champs — voyagent jusqu'ici (on quitte la vue IA),
  // affichés en bannière ⚠ sur la restitution : jamais avalés, jamais confondus avec un résultat servi.
  criteres_non_appliques?: string[]
  // Ajout C (UX V1) : à 0 résultat, proposition de relâchement — le critère numérique le plus
  // serré est retiré et la recherche relancée d'un clic (jamais un zéro sec).
  relance?: { label: string; raw: Record<string, unknown> } | null
}

export type Basemap = 'dark' | 'clair' | 'plan' | 'ortho'   // M63-P1 : + fond clair
// M65 P8 (précision Vic) : le SOMBRE est le fond par défaut — au chargement à froid COMME après un
// rechargement. « Clair » est une BASCULE MANUELLE, jamais l'état initial → on NE restaure PLUS le
// choix depuis localStorage (la persistance M63 aurait rouvert la carte en Clair après un reload).
// Le choix vit dans le store le temps de la session ; un reload repart toujours en Sombre.
const readBasemap = (): Basemap => 'dark'
// FIX-FONDS B5 — les 7 millésimes d'ortho (Actuelle + les 6 de TEMPS_MILLESIMES) : le sélecteur de
// fonds et l'outil TEMPS partagent le même jeu (cf. basemaps.ORTHO_YEARS).
// GEOPF-3 — cartes anciennes (Remonter le temps) : SCAN 50 de 1950 et EduGéo Réunion 1980.
export type OrthoYear = 'now' | 'scan1950' | '1950' | 'edugeo1980' | '2000' | '2006' | '2011' | '2016' | '2021'
// RETOURS-13 P6 — 'profil' : tracer une ligne sur la carte → coupe altimétrique (bouton « Tracer un
// autre profil » du tiroir Terrain). Réutilise la machine à mesurer (points cliqués + Entrée valide).
export type MapTool = 'distance' | 'surface' | 'alti' | 'zone' | 'profil'

// OUTILS-FIX-3 Lot D — FIL DE RETOUR ENTRE OUTILS. Une pile (`outilRetour`) empilée par les ponts
// FIX-2 (Scan→Courrier, Densifier→Faisabilité, Étudier→Faisabilité/Assemblage, Permis→Scan,
// listes→Comparer, Solaire→Courrier). Chaque entrée décrit l'outil de DÉPART : son `module`, son
// `label` (« Densifier », « Permis »…) et le `restore` = les champs store à réappliquer pour le
// rouvrir dans son état (overlay déplié, prefill de parcelle/SIREN/permis). Le composant unique
// <RetourOutil/> (en tête de l'outil cible) dépile via `retourOutil()`. La pile est VIDÉE par toute
// navigation manuelle (elle est incluse dans CLOSE_OVERLAYS, spreadé par setModule/openCompare/…) :
// un outil ouvert depuis le menu n'a donc jamais de retour. Les ponts empilent APRÈS avoir navigué.
export type OutilRetour = {
  module: string
  label: string
  restore?: {
    densifierTableOpen?: boolean
    m02Prefill?: string | null
    permitToOpen?: string | ReferencePermis | null
    calcPrefill?: string | null
    solairePrefill?: string | null
    parcelPrefill?: string | null
    // OUTILS-MUSCLER-1 Lot B (B5) — pont Assemblage → Scan patrimoine : le retour restaure la
    // sélection d'assiette via un PREFILL consommé au montage (idiome parcelPrefill), PAS `msel`
    // directement : le cleanup GB-010 (`setMsel([])`) rejoue au montage sous React.StrictMode
    // (double-invocation dev) et effacerait une valeur posée d'avance — le prefill, lui, survit
    // (la closure de l'effet garde la valeur à la ré-invocation).
    mselPrefill?: string[] | null
  }
}

interface AppState {
  // CIRCUIT-1 lot 7.2 — MODE TRAÇAGE (admin) : allumé, chaque nombre étiqueté (composant Trace)
  // porte son chiffre_id et ouvre le tiroir de trace ; éteint, rendu STRICTEMENT identique.
  tracage: boolean
  setTracage: (on: boolean) => void
  traceOuvert: string | null            // chiffre_id du tiroir de trace ouvert (null = fermé)
  setTraceOuvert: (id: string | null) => void

  // Commune active — null = « Toute l'île » (défaut). Pilote carte, compteurs, liste, modules,
  // et vit dans l'URL (#…&c=…). Sélecteur dans le header.
  commune: string | null
  setCommune: (c: string | null) => void
  setCommunesFilter: (list: string[]) => void
  // M55-D stage 9 bloc 4 : l'ACCORDÉON est une propriété de l'ÉTAT — UNE seule section ouverte
  // à la fois, quel que soit le chemin d'ouverture (titre, chevron, header, « Commencer → »,
  // programmatique). M55-H point 8 (décision Vic) : hors listing, TOUJOURS une section ouverte.
  // M55-M point 1 (décision Vic) : l'automate gagne un TROISIÈME état — `'listing'` = les DEUX
  // sections rétractées, légal UNIQUEMENT quand un listing est affiché (tri factuel ou analyse
  // révélée) → le listing prend toute la hauteur. Hors listing l'invariant M55-I tient (exactement
  // une ouverte : 'couches' ou 'filtres'). Champ UNIQUE, jamais deux booléens.
  panneauSection: 'couches' | 'filtres' | 'listing'
  setPanneauSection: (s: 'couches' | 'filtres' | 'listing') => void
  // M55-D stage 8 : l'écran d'accueil (présentation) disparaît après le PREMIER geste de la
  // session (Commencer, ouverture d'une section, analyse) — état de session, jamais persisté.
  accueilVu: boolean
  setAccueilVu: () => void
  mobilePanelOpen: boolean
  setMobilePanelOpen: (v: boolean) => void
  openFiltres: () => void
  openListing: () => void
  // volet CONTEXTE COMMUNE (SRU/ANRU/PLH/marché) — ouvert depuis le sélecteur ou le header
  contexteCommune: string | null
  setContexteCommune: (c: string | null) => void
  // M55-C point 4 : cliquer un NOM de commune = UN seul geste à trois effets — ouvrir la fiche,
  // caler le PÉRIMÈTRE sur la commune (comme le sélecteur : liste/compteurs/filtres suivent) et
  // recadrer la carte (l'effet de fit sur `commune` s'en charge). À câbler partout où un nom de
  // commune est cliquable, pour un comportement identique.
  focusCommune: (c: string) => void
  // toast produit (C6) : une action utilisateur ne tombe JAMAIS dans le vide
  toast: string | null
  setToast: (t: string | null) => void
  // M55-J point 5 : DEUX modales distinctes, une seule ouverte à la fois — « classement » (la
  // méthode : tri, ×N, validation) et « scoring » (le sens des paliers). null = fermée.
  // ANALYSE-2 : « comprendre » = le panneau UNIQUE « Comprendre l'analyse » (nouveau moteur).
  algoModale: 'classement' | 'scoring' | 'comprendre' | null
  setAlgoModale: (v: 'classement' | 'scoring' | 'comprendre' | null) => void
  // M55-M point 3 : le RÉCAP des critères DU RUN d'analyse (« 2 communes, zone U, terrain nu, … »),
  // FIGÉ au lancement depuis le SNAPSHOT (jamais l'état courant des filtres — même invariant que la
  // carte d'analyse M55-J p1). Écrit par FiltreLabuse.lancer(), lu par le bandeau (VerdictHero) qui
  // porte désormais les critères (le bloc « ANALYSE EN COURS » a disparu). null = pas d'analyse décrite.
  analyseRecap: string | null
  setAnalyseRecap: (s: string | null) => void
  // M55-G point 10 : ce que la carte PEINT réellement à l'écran (zoom, mode île/commune,
  // couches) — écrit par MapView, lu par la légende. Règle : une légende n'existe que si
  // ses couleurs sont effectivement à l'écran (jamais de légende orpheline).
  mapPeint: { parcelles: boolean; equipements: boolean; zonage: boolean }
  setMapPeint: (p: { parcelles: boolean; equipements: boolean; zonage: boolean }) => void
  // R1 (revue Vic n°2) : le VERDICT est un GESTE — la carte s'ouvre en cadastre neutre,
  // « Afficher l'analyse LABUSE » (P2, revue n°3) allume couleurs + entonnoir + liste. URL : v=1.
  verdict: boolean
  setVerdict: (v: boolean) => void
  // M55-J point 7 : « Retour » (ex-« Masquer ») — LA destination unique, définie ICI (pas
  // recopiée dans chaque handler) : sortir de la vue verdict (analyse OU tri factuel) et
  // atterrir sur Filtres OUVERT et éditable (analyse coupée), jamais sur Couches.
  retourFiltres: () => void
  // R2 : restitution chorégraphiée du copilote (compteur animé + top 3 cliquables).
  // V3 : le top peut porter le « pourquoi » relié au projet ; `projet` active « Enregistrer / PDF ».
  iaRestitution: IaRestitution | null
  setIaRestitution: (r: IaRestitution | null) => void
  // copilote-projet : brouillon issu de l'entretien (« Lancer la recherche ») → « Enregistrer ce projet » (V3)
  projetBrouillon: ProjetBrouillon | null
  setProjetBrouillon: (b: ProjetBrouillon | null) => void
  // Parcours de sélection (Tinder) : projet en cours de tri — la carte passe en fond plein,
  // la carte de décision flotte par-dessus. null = pas de parcours actif.
  parcours: { id: number; nom: string } | null
  setParcours: (p: { id: number; nom: string } | null) => void
  // entrée dans le parcours : bascule sur la carte (fond) ET arme le parcours en un seul geste
  // (setView nettoierait parcours — nav exclusive) ; ferme les panneaux de la vue quittée.
  // NB : openParcours PRÉSERVE openProjet → « Quitter » le tri revient sur le kanban du projet.
  openParcours: (p: { id: number; nom: string }) => void
  // Projet UNIFIÉ : le projet OUVERT (kanban 3 colonnes) dans la vue Projets. null = liste « Mes
  // projets ». setView/nav principale le remet à null (retour à la liste). setOpenProjet(null) aussi.
  openProjet: { id: number; nom: string } | null
  setOpenProjet: (p: { id: number; nom: string } | null) => void
  view: View
  setView: (v: View) => void
  // SECTEUR-2 (T3) — section admin à ouvrir au montage (deep-link depuis le bouton « Publier une
  // annonce » de l'en-tête Radar). null = comportement normal (AdminView démarre sur Pilotage).
  adminSection: string | null
  goAdminSection: (s: string) => void
  clearAdminSection: () => void
  // JOHN-TAYLOR-2 — une enquête à poser à John depuis une carte « ça casse » du Tableau de bord : on
  // bascule sur la page « John Taylor » et John ouvre lui-même la conversation. null = rien à poser.
  adminJohnEnquete: JohnEnquete | null
  demanderAJohn: (e: JohnEnquete) => void
  clearJohnEnquete: () => void
  // SECTEUR-2b (U1) — commune sélectionnée sur la couche VEFA (clic carte) → panneau de détail. null = fermé.
  vefaCommune: string | null
  setVefaCommune: (c: string | null) => void
  // RADAR-CATÉGORIE (T1) — ouvrir la catégorie Radar (plein écran) : même nettoyage exclusif que
  // les autres vues de premier niveau. Ferme la Veille et les overlays (bug « deux catégories
  // ouvertes » de RETOURS-1 R8 : une seule catégorie du rail à la fois).
  openRadar: () => void
  // RADAR-2 (Lot 1) — le hub Radar plein écran (SANS carte) est un petit automate d'écrans : deux
  // portes (Radar / Veille), l'écran Radar (liste + marché), et les trois écrans Veille (deux portes,
  // le foncier, les annonces). Un SEUL état pilote l'écran courant ; `openRadar` repart des portes.
  radarEcran: RadarEcran
  setRadarEcran: (e: RadarEcran) => void
  // RADAR-2 (Lot 2/4) — critères transportés dans l'écran Radar : « M'alerter » lit les filtres du
  // moment, « Voir dans Radar » (depuis une alerte) applique ses critères à la liste. null = liste nue.
  radarPrefill: Record<string, unknown> | null
  setRadarPrefill: (f: Record<string, unknown> | null) => void
  // F2 (M12) : « + Décrire un projet » ouvre l'entretien « Votre projet » DIRECTEMENT (pas l'écran
  // à deux portes). La valeur = amorce de l'entretien ; consommée (remise à null) par le copilote
  // à l'ouverture de l'entretien. null = accès normal au copilote (deux portes).
  entretienDirect: string | null
  ouvrirEntretien: (amorce?: string) => void
  clearEntretienDirect: () => void
  outilsOpen: boolean
  toggleOutils: () => void
  selectedIdu: string | null
  select: (idu: string | null) => void
  fermerFicheParcelle: () => void
  // RETOURS-12 O1/O12/J1 — FOCUS PARCELLE : zoome + met en surbrillance la parcelle sur la carte.
  // Geste commun réutilisé par « Étudier un bien », « Permis » et l'œil ambre des Projets. `ortho` :
  // bascule le fond en orthophoto (J1).
  // RETOURS-15 S3 — LA fonction unique « aller à une parcelle » : zoom + contour surligné (liseré de
  // la vue Ortho, via `cible = selectedIdu ?? focusIdu`) + ouverture de la fiche quand `fiche:true`
  // (clic d'un IDU dans une liste, résolution d'adresse d'un outil qui veut la fiche). `fiche:false`
  // (défaut) = zoom + contour SANS fiche (résolution dans Gabarit/Taxe…, point Permis).
  focusIdu: string | null
  focusNonce: number                    // ré-déclenche le zoom même si l'idu est identique
  focusParcelle: (idu: string | null, opts?: { ortho?: boolean; fiche?: boolean }) => void
  // M55-L point 5 — verdict À LA DEMANDE : la fiche s'ouvre sur un bouton « Demander l'analyse
  // LABUSE » ; au clic, le bloc verdict se déploie. Choix MÉMORISÉ PAR PARCELLE pour la SESSION
  // (jamais persisté) : rouvrir la même fiche ne redemande pas le clic ; nouvelle session = retour
  // au bouton. Idu → true = analyse demandée.
  verdictRevele: Record<string, boolean>
  revelerVerdict: (idu: string) => void
  masquerVerdict: (idu: string) => void   // RETOURS-18 (pt 13) — referme la carte d'analyse (clic ailleurs)
  // M61 P2 — le bloc Analyse est un TIROIR repliable : déplié par défaut à la première demande,
  // l'état de repli est mémorisé PAR PARCELLE pour la session (idu → true = replié). INDÉPENDANT
  // de l'accordéon exclusif des 7 tiroirs (le replier/déplier ne ferme aucun autre tiroir).
  analyseReplie: Record<string, boolean>
  toggleAnalyseReplie: (idu: string) => void
  // M55-L point 10 — TIROIRS de la fiche en accordéon EXCLUSIF : un seul ouvert à la fois, zéro
  // ouvert légal (état initial). État à champ unique PAR PARCELLE (session) : idu → id du tiroir
  // ouvert, ou null (tout fermé).
  ficheTiroir: Record<string, string | null>
  setFicheTiroir: (idu: string, tiroir: string | null) => void
  layers: LayerToggles
  toggleLayer: (k: keyof LayerToggles) => void
  // COUCHES-TUYAU-1 lot 2 — état des 52 nouvelles couches vectorielles (dynamique, hors LayerToggles
  // typé) : actives (toutes ON par défaut), et signal d'échec de tuile PAR couche (jamais muet).
  tuyauActives: Record<string, boolean>
  toggleTuyau: (k: string) => void
  setTuyauActives: (m: Record<string, boolean>) => void
  tuyauErrors: Record<string, boolean>
  setTuyauError: (k: string, v: boolean) => void
  // COMPTE-2 (Lot 6) — hydrate le fond + les couches depuis les préférences EN BASE du compte (à
  // l'ouverture, y compris sur un autre poste). N'écrit que des valeurs connues (jamais de clé pirate).
  appliquerPrefsCarte: (p: { basemap?: string | null; couches?: Record<string, boolean> | null; tri_usage?: string | null }) => void
  // M137-V — filtre par domaine de la couche « Équipements (INSEE BPE) » : codes A..G visibles.
  // Défaut = tous. Sans lui, à l'échelle île les ~16 k services (A) noient les autres domaines.
  bpeDomains: string[]
  toggleBpeDomain: (code: string) => void
  panelOpen: boolean
  togglePanel: () => void
  query: string
  setQuery: (q: string) => void
  filters: Filters
  setFilter: <K extends keyof Filters>(k: K, v: Filters[K]) => void
  setFilters: (f: Filters) => void
  resetFilters: () => void
  // CLASSEMENT-USAGE-1 — tri par usage (listes + carte), mémorisé par compte (prefs-carte).
  triUsage: 'va_se_vendre' | 'a_construire'
  setTriUsage: (mode: 'va_se_vendre' | 'a_construire') => void
  modeB: ModeBParams                                   // M45-B (L2) : curseur session partagé fiche/filtre
  setModeB: (p: Partial<ModeBParams>) => void
  sourcesFocus: string | null // nom de source à surligner sur la page Sources
  openSources: (focus?: string | null) => void
  // M104 — LA section SURVEILLANCE (fusion Suivis + Secteurs + Critères, arbitrage 17/08) :
  // une entrée, trois volets. En surimpression de la carte (l'outil de dessin reste dispo).
  surveillanceOpen: boolean
  // A-08-3 — le volet « secteurs » a été RETIRÉ (l'outil secteur n'existe plus) : il n'est
  // plus une valeur gérée ni exposée. Les deux volets réels : 'parcelles' | 'criteres'.
  surveillanceVolet: 'parcelles' | 'criteres'
  // RADAR-CATÉGORIE (T4) — la porte de la Veille : 'accueil' (deux portes) · 'interne' (le foncier) ·
  // 'externe' (les annonces Radar).
  surveillancePorte: 'accueil' | 'interne' | 'externe'
  setSurveillancePorte: (p: 'accueil' | 'interne' | 'externe') => void
  openSurveillance: (volet?: 'parcelles' | 'criteres') => void
  setSurveillanceOpen: (v: boolean) => void
  toggleSurveillance: () => void
  // anciennes entrées (Secteurs / Suivis) : REDIRECTIONS vers la section unifiée — jamais un 404.
  toggleVeilles: () => void
  toggleSuivis: () => void
  // M54-EXPO-3 A8 — comparateur : 2 à 3 parcelles côte à côte (GET /compare). Sélection cumulative
  // depuis la fiche (« Comparer ») et la shortlist ; panneau en surimpression.
  compareIdus: string[]
  compareOpen: boolean
  // SOCLE (refonte 13 outils) — la sélection à comparer SURVIT à la sortie de l'outil (retour sans
  // RECETTE-OUTILS-1 (point 23) — plus de persistance 15 min : sélection de session, vidée à la sortie.
  addToCompare: (idu: string) => void
  removeFromCompare: (idu: string) => void
  clearCompare: () => void
  setCompareOpen: (v: boolean) => void
  // SOCLE — ouverture de l'overlay Comparaison (Rail) : applique le TTL puis ouvre, en mode
  // « picking » si la sélection est vide/périmée. Centralise ce que le Rail bricolait à la main.
  openCompare: () => void
  // M82 — mode « cliquer sur la carte » : la carte reste cliquable (barre compacte), le clic AJOUTE
  // une parcelle à la comparaison (motif du clic-sélection d'Assemblage).
  comparePicking: boolean
  setComparePicking: (v: boolean) => void
  // §4 (23/08/2026) — l'outil « Communes » ouvre sa table des 24 communes en SECTION FLOTTANTE plein
  // écran (patron ex-Comparateur), pilotée par ce drapeau. La fiche commune et l'onglet « Évolution »
  // restent dans le panneau ; seule la table déborde en grand. Communes.tsx est le seul contrôleur.
  communesTableOpen: boolean
  // RETOURS-13 R13 — « Évolution du marché » s'ouvre EN GRAND (même modale plein écran que la
  // comparaison des 24 communes), plus dans le panneau étroit.
  evolutionTableOpen: boolean
  setEvolutionTableOpen: (v: boolean) => void
  // RETOURS-14 S1 — le tableau du Radar (annonces) a SA modale, nommée avec son compteur.
  radarTableOpen: boolean
  setRadarTableOpen: (v: boolean) => void
  setCommunesTableOpen: (v: boolean) => void
  // DENSIFIER (refonte 13 outils) — l'outil « Densifier l'existant » ouvre son GRAND tableau
  // (67 214 parcelles) en overlay plein écran, même patron que Comparaison/Communes. Piloté par ce
  // drapeau ; overlay monté au niveau App, contrôleur = Renouvellement.tsx. Ajouté à CLOSE_OVERLAYS
  // (se ferme au changement d'outil/route) ; s'ouvre via openDensifier() façon openCompare().
  densifierTableOpen: boolean
  setDensifierTableOpen: (v: boolean) => void
  openDensifier: () => void
  // Drawer source (depuis une ligne de fiche) : jamais un cul-de-sac, la fiche reste ouverte dessous.
  sourceLine: FicheLine | null
  openSourceDrawer: (line: FicheLine) => void
  closeSourceDrawer: () => void
  // Carto : fond de plan, ortho historique, relief 3D, outil de mesure, zone dessinée (filtre).
  basemap: Basemap
  setBasemap: (b: Basemap) => void
  orthoYear: OrthoYear
  setOrthoYear: (y: OrthoYear) => void
  terrain3d: boolean
  toggleTerrain: () => void
  setTerrain3d: (v: boolean) => void   // RETOURS-14 P4 — le relief 3D se choisit dans un menu (voir MapToolbar)
  // RECETTE-OUTILS-3 (S11) — le contrôle 3D « Recentrer » (coin de carte) demande au propriétaire de la
  // caméra (le Gabarit) de remettre la vue sur la parcelle à l'angle de départ. Nonce = re-déclenchable.
  recentrer3dNonce: number
  recentrer3d: () => void
  // RETOURS-13 P4 — le bâti extrudé est OPTIONNEL en 3D (chip « Bâtiments »). État de SESSION
  // (pas en base). On par défaut : passer en 3D montre relief + bâti comme avant. Off → relief seul
  // (le bâti reste à plat : l'empreinte 2D grise du Gabarit demeure ; carte principale = pas d'extrusion).
  batiVisible: boolean
  setBatiVisible: (v: boolean) => void
  tool: MapTool | null
  setTool: (t: MapTool | null) => void
  // RETOURS-13 P6 — ligne dessinée pour la coupe altimétrique (sommets [lon, lat]) ; posée par la
  // machine à mesurer (MapView, tool 'profil', validée par Entrée), lue par le tiroir Terrain.
  profilLigne: [number, number][] | null
  setProfilLigne: (l: [number, number][] | null) => void
  zone: [number, number][] | null // polygone [lng,lat] dessiné → filtre les résultats
  setZone: (z: [number, number][] | null) => void
  // ── Modules outils (filtres savants, accent violet) ──
  module: string | null
  setModule: (m: string | null) => void
  // OUTILS-FIX-3 Lot D — pile de retour entre outils (posée par les ponts, vidée par la nav manuelle).
  outilRetour: OutilRetour[]
  pushOutilRetour: (e: OutilRetour) => void
  retourOutil: () => void
  // RETOURS-23 (pt 1) — RETOUR INTERNE d'un outil à plusieurs chemins. L'outil enregistre ici un
  // « reculer d'un niveau » quand il est dans un sous-écran (null au niveau racine). Le bouton UNIQUE
  // du haut (PanelRetour) l'appelle EN PRIORITÉ : sous-écran → liste des chemins, PUIS pont, PUIS
  // fermeture de l'outil. Remplace les « ← Retour » internes, retirés de tous les outils.
  outilSousRetour: (() => void) | null
  setOutilSousRetour: (fn: (() => void) | null) => void
  // M15 D1 : comparateur « Remonter le temps » — les DEUX fonds choisis vivent dans le store
  // pour que les sélecteurs soient rendus dans le BANDEAU GAUCHE (M08), pas en surimpression carte.
  cmpLeft: string
  cmpRight: string
  setCmpLeft: (k: string) => void
  setCmpRight: (k: string) => void
  // TEMPS (refonte) — la parcelle DÉSIGNÉE, épinglée sur LES DEUX fonds du comparateur (contour mint)
  // pour ne jamais la perdre en glissant la poignée. Posée par M08, lue par TimeMachine.
  tempsPinIdu: string | null
  setTempsPinIdu: (idu: string | null) => void
  // ce que le module affiche sur la carte : parcelles surlignées (idus) + géométries propres (lots, permis)
  // `fit` (optionnel) demande à la carte de cadrer sur l'emprise de `extra` (RECETTE-1 H13.3 : montrer
  // « tout le périmètre » des parcelles à piscine — sinon, au zoom île, les parcelles colorées sont invisibles).
  moduleMap: { idus: string[]; extra: unknown | null; fit?: boolean }
  setModuleMap: (m: { idus: string[]; extra: unknown | null; fit?: boolean }) => void
  // ECRANS-NOV-2 (recette 2) — la carte peint EXACTEMENT la liste choisie de l'analyse par scénario :
  // le panneau pose les IDU des cohortes cochées (null si > 20 000 = trop large pour peindre). La carte
  // les préfère au raccord /filtre quand il est posé ; le panneau le remet à null en quittant.
  scenarioPaint: { idus: string[] | null; tronque: boolean; foncierPublic?: string[] | null } | null
  setScenarioPaint: (p: { idus: string[] | null; tronque: boolean; foncierPublic?: string[] | null } | null) => void
  // IMPLANTATION-4 (LOT A) — l'Étude de faisabilité QUITTE les Outils et vit dans Docs : overlay plein
  // écran (patron BilanEcran) monté au niveau App, piloté par ce drapeau. `etudeIdus` = l'assiette
  // (1 à 8 parcelles) ou null (fermé). Ouvert depuis la 9e carte Docs, la tuile fiche et le pont
  // Assemblage ; les anciens liens #m=programme y REDIRIGENT (App.tsx). Rejoint CLOSE_OVERLAYS (toute
  // navigation le ferme). L'overlay est SANS carte : le plan masse est DESSINÉ en SVG (PlanMasseSvg)
  // à partir de la géométrie du scénario — jamais la carte de fond.
  etudeIdus: string[] | null
  // ETUDE-FIABLE-1 (LOT B2) — ROUVRIR une étude : la config archivée (recette) à relire SANS recalcul.
  // null = nouvelle étude (parcours normal). Typé souplement pour ne pas tirer l'API dans le store.
  etudeRouvrir: Record<string, unknown> | null
  ouvrirEtude: (idus: string[], rouvrir?: Record<string, unknown> | null) => void
  fermerEtude: () => void
  // ÉTUDE DE ZONE Z3 — segment du tiroir « Autour de cette parcelle » : 0 = à pied 15 min, 1 = voiture 5 min
  zoneSeg: number
  setZoneSeg: (i: number) => void
  // bloc module en tête de fiche : idu → lignes [libellé, valeur]
  moduleFiche: Record<string, { module: string; lines: [string, string][] }>
  setModuleFiche: (f: Record<string, { module: string; lines: [string, string][] }>) => void
  flyTo: { center: [number, number]; zoom: number } | null
  setFlyTo: (f: { center: [number, number]; zoom: number } | null) => void
  // COMMUNE-FIX-1 (B5) — recadrage FORCÉ sur la commune courante. L'effet de fit ne se déclenche que
  // sur CHANGEMENT de `commune` ; « Voir ses parcelles » depuis la fiche (où commune est déjà la bonne)
  // ne bougeait donc pas la carte. Ce compteur force un refit sans changer la valeur de commune.
  fitCommuneNonce: number
  revenirVueIle: () => void
  refitCommune: () => void
  // radar-permis — clic sur un POINT permis de la carte → ouvre la fiche permis (drawer M03).
  // Consommé-puis-reset par M03 (même idiome que parcelPrefill) : MapView écrit, M03 lit et remet à null.
  permitToOpen: string | ReferencePermis | null
  setPermitToOpen: (id: string | ReferencePermis | null) => void
  // RADAR P3 — clic sur un PIN Radar (bien rattaché) de la carte → ouvre la fiche du bien dans l'outil
  // Radar. Même idiome consommé-puis-reset : MapView écrit le bien_id, RadarClient lit et remet à null.
  radarToOpen: number | null
  setRadarToOpen: (id: number | null) => void
  // PERMIS (refonte) — SURVOL d'une ligne de la liste = le point s'allume sur la carte. La liste écrit
  // la géométrie du permis survolé ; MapView la rend en anneau surligné (source dédiée, léger).
  permitHover: unknown | null
  setPermitHover: (g: unknown | null) => void
  msel: string[] // sélection multi-parcelles (module assemblage M16)
  setMsel: (m: string[]) => void
  // OUTILS-MUSCLER-1 B5 — restauration de la sélection d'assemblage au retour (consommé-puis-reset).
  mselPrefill: string[] | null
  setMselPrefill: (m: string[] | null) => void
  // FAISABILITE-1 (lot C) — l'ancien mode « Par critères » de M22 est retiré : « chercher des
  // parcelles par capacité » passe par le groupe Capacité du panneau Filtre. Un programme (copilote
  // ou projet) est TRADUIT en filtre (SDP restante / logements) puis la carte s'ouvre sur les Filtres.
  chercherParCapacite: (prog?: Record<string, number> | null) => void
  m02Prefill: string | null // fiche → scan patrimoine du propriétaire (SIREN)
  setM02Prefill: (s: string | null) => void
  // RETOURS-3 R4 — pont Scan patrimoine → Veille promoteurs (« Voir ses opérations », même SIREN).
  veilleFocusSiren: string | null
  setVeilleFocusSiren: (s: string | null) => void
  // fiche → annuaire PLU (O13) : commune + zone. OUTIL-COMMUNES-FIX-14 LOT 1 — `idu` optionnel : le
  // bouton « Vérif procédure » de la fiche fait setModule('plu') qui EFFACE selectedIdu ; la parcelle
  // voyage donc par ce prefill (qui survit au changement d'outil) et amorce la vérification sans ressaisie.
  pluPrefill: { insee: string; zone: string | null; idu?: string | null } | null
  setPluPrefill: (p: { insee: string; zone: string | null; idu?: string | null } | null) => void
  // M137-P — l'outil PLU unifié ouvre directement une de ses 3 vues (consommé-puis-remis-à-null par le hub).
  pluVue: 'annuaire' | 'procedure' | 'changement' | null
  setPluVue: (v: 'annuaire' | 'procedure' | 'changement' | null) => void
  // M60 P1a — fiche → outil Calculette foncière (M23) : IDU pré-rempli (saute le ParcelPicker).
  calcPrefill: string | null
  setCalcPrefill: (s: string | null) => void
  // RADAR-CATÉGORIE (T3) — fiche d'un bien Radar → tuile « Solaire » : IDU de la parcelle rattachée,
  // consommé-puis-reset par ProspectionSolaire au montage (mode ensoleillement). Même idiome que
  // calcPrefill/parcelPrefill ; l'outil solaire n'avait aucune entrée directe par parcelle (finding
  // RC : les 5 autres tuiles réutilisent un prefill existant, seule Solaire en manquait).
  solairePrefill: string | null
  setSolairePrefill: (s: string | null) => void
  // RETOURS-16 (point 4) — fiche → bouton « Estimer » : ouvre « Estimer un bien » directement sur la
  // PARCELLE courante (écran rapport parcelle), consommé-puis-reset au montage comme les autres prefills.
  annonceParcellePrefill: string | null
  setAnnonceParcellePrefill: (s: string | null) => void
  // Assemblage → Courrier : une parcelle de l'assiette ouvre l'outil Courrier prérempli sur SON IDU
  // (consommé-puis-reset au montage). Le « N particuliers » devient un geste, plus un cul-de-sac.
  courrierPrefill: string | null
  setCourrierPrefill: (s: string | null) => void
  // COURRIER-SERVICE (refonte 13 outils) — import EN UN GESTE de PLUSIEURS parcelles vers le Courrier
  // (« les 3 parcelles » depuis Assemblage, un lot depuis Pièges). Consommé-puis-reset au montage,
  // prioritaire sur le prefill mono. Le pont Assemblage (mandat ASSEMBLAGE) pose ce champ + module.
  courrierPrefillIdus: string[] | null
  setCourrierPrefillIdus: (s: string[] | null) => void
  // CONNEXIONS-2 Lot 4 (KO-6) — piste CRM → Courrier SANS RESSAISIE : la carte Kanban pose l'IDU + le
  // pipeline_entry_id (+ projet_id) ; l'outil Courrier amorce le destinataire ET rattache la demande à
  // la piste d'origine (le statut remonte alors dans le Kanban / Mes courriers / dashboard).
  courrierPrefillPiste: { idu: string; pipeline_entry_id: number; projet_id: number | null } | null
  setCourrierPrefillPiste: (p: { idu: string; pipeline_entry_id: number; projet_id: number | null } | null) => void
  // M-ENTREE — amorçage parcelle PARTAGÉ (un seul motif, plusieurs consommateurs) : Faisabilité
  // (M22, mode « par parcelle ») et Assemblage (M16, 1ʳᵉ du lot). Consommation-puis-reset : la porte
  // fait setParcelPrefill(idu)+setModule(clé) ; l'outil lit parcelPrefill AU MONTAGE, l'amorce à sa
  // façon, puis setParcelPrefill(null). Ouvert sans porte (page Outils) → reste null → inchangé.
  // BACKLOG : à terme calcPrefill (M23) devrait rejoindre ce champ — pas dans ce mandat (on ne
  // refactore pas ce qui marche pendant qu'on ajoute).
  parcelPrefill: string | null
  setParcelPrefill: (s: string | null) => void
  // RECETTE-OUTILS-1 (T4) — signal « une parcelle vient d'être cliquée sur la carte PENDANT qu'un outil
  // multi-parcelles est actif » (ex. Pièges et risques). MapView l'écrit au lieu d'ouvrir une fiche ;
  // l'outil le consomme (ajoute au lot, comme une saisie) puis le remet à null. One-shot.
  carteOutilIdu: string | null
  setCarteOutilIdu: (s: string | null) => void
  // RECETTE-OUTILS-1 (points 6 & 7) — permis actuellement ouvert en bulle sur la carte (pour surligner
  // la ligne correspondante dans la liste Permis ; la bulle elle-même vit dans MapView/maplibre).
  permisOuvert: ReferencePermis | null
  setPermisOuvert: (s: ReferencePermis | null) => void
  // DESTINATIONS-1 (X4.4) — Copilote (outil destination_zone) → Étude de zone préremplie (parcelle +
  // sous-destination R151-28). Même idiome consommé-puis-reset : EtudeZone lit AU MONTAGE, remet à null.
  etudeZonePrefill: { idu?: string | null; commune?: string | null; zone?: string | null; sous_destination: string } | null
  setEtudeZonePrefill: (p: { idu?: string | null; commune?: string | null; zone?: string | null; sous_destination: string } | null) => void
  // M137-Z — même idiome pour l'outil « Communes » : une porte (fiche « Voir le marché de X ») fait
  // setCommunePrefill(commune)+setModule('communes') ; Communes lit communePrefill AU MONTAGE, ouvre
  // directement la fiche de cette commune, puis setCommunePrefill(null). Menu (page Outils) → null →
  // entrée sur la table des 24 communes (comportement par défaut).
  communePrefill: string | null
  setCommunePrefill: (s: string | null) => void
  // calculette de charge foncière (mandat bilan-calculette) : les hypothèses courantes du
  // promoteur, partagées avec le bouton PDF (l'export reflète « selon vos hypothèses »)
  // vrd_m2 optionnel (M144) : hypothèse de la calculette ; le PDF fiche l'ignore (typage structurel).
  calculette: { cout_construction_m2: number; marge_frais_pct: number; vrd_m2?: number; prix_demande_eur: number | null } | null
  setCalculette: (c: { cout_construction_m2: number; marge_frais_pct: number; vrd_m2?: number; prix_demande_eur: number | null } | null) => void
}

// SOCLE (refonte 13 outils) — CYCLE DE VIE DES OVERLAYS PLEIN ÉCRAN. Comparaison, table des 24
// communes (et le futur grand tableau Densifier) sont montés au niveau App, pilotés par des drapeaux
// de store. Règle unique : TOUTE sortie d'outil / changement de route les ferme. Ce fragment est le
// « cleanup on-leave centralisé » du mandat — spreadé dans CHAQUE action de navigation ; ajouter un
// overlay plein écran = l'ajouter ICI, une seule fois (plus de reset recopié — et oublié — dans un
// handler sur deux, la cause du « panneau fantôme » constaté). NB : la SÉLECTION (compareIdus) n'y
// est pas touchée — elle survit à la sortie, bornée par le TTL ci-dessous.
// FIX-INTEGRATION I7 — `sourceLine` (le tiroir de source d'une ligne de fiche) rejoint le cleanup
// centralisé : il survivait à `setModule` (changement d'outil) faute d'y être remis. Ici, il tombe
// avec les overlays plein écran à CHAQUE navigation. L'ouverture du tiroir (`openSourceDrawer`) NE
// spread PAS CLOSE_OVERLAYS → aucun auto-fermeture.
// OUTILS-FIX-3 Lot D — `outilRetour: []` rejoint le cleanup centralisé : TOUTE navigation (setModule,
// openCompare, setView, toggleOutils…) vide la pile de retour, donc un outil ouvert depuis le menu n'a
// jamais de « ← ». Les ponts empilent APRÈS avoir navigué ; `retourOutil` réécrit la pile après ce spread.
// IMPLANTATION-4 (LOT A) — `etudeIdus: null` rejoint le cleanup centralisé : l'overlay Étude (monté au
// niveau App) tombe à TOUTE navigation (setModule, setView, openCompare…), comme les autres overlays
// plein écran. `ouvrirEtude` pose le drapeau APRÈS ce spread (il ne spread pas CLOSE_OVERLAYS) → pas
// d'auto-fermeture.
const CLOSE_OVERLAYS = { compareOpen: false, comparePicking: false, communesTableOpen: false, evolutionTableOpen: false, radarTableOpen: false, densifierTableOpen: false, sourceLine: null, outilRetour: [] as OutilRetour[], outilSousRetour: null as (() => void) | null, etudeIdus: null as string[] | null, etudeRouvrir: null as Record<string, unknown> | null } as const

export const useApp = create<AppState>((set, get) => ({
  tuyauActives: {},
  toggleTuyau: (k) => set((s) => ({ tuyauActives: { ...s.tuyauActives, [k]: !s.tuyauActives[k] } })),
  setTuyauActives: (m) => set({ tuyauActives: m }),
  tuyauErrors: {},
  setTuyauError: (k, v) => set((s) => (Boolean(s.tuyauErrors[k]) === v ? {} : { tuyauErrors: { ...s.tuyauErrors, [k]: v } })),
  tracage: false,
  setTracage: (on) => set({ tracage: on, traceOuvert: null }),
  traceOuvert: null,
  setTraceOuvert: (id) => set({ traceOuvert: id }),

  commune: null,
  // changer de commune remet la zone dessinée à zéro (elle appartenait à l'ancienne emprise)
  // M55-D stage 6 : le MAÎTRE du périmètre est le filtre `filters.communes` (multi). `commune`
  // (mono) est DÉRIVÉE — elle pilote la carte (fit/mode commune) et les endpoints existants :
  // 1 commune sélectionnée → mode commune ; 0 ou ≥2 → mode île (le filtre borne les résultats).
  // M55-D stage 9 bloc 3 : le panneau ne touche QUE le filtre — la carte reste où elle est
  // (décocher ≠ dézoomer). Lien à SENS UNIQUE : setCommune (header/clic-commune) propose
  // (zoom + pré-coche) ; le filtre dispose. « Toute l'île » au header dézoome ET décoche.
  setCommunesFilter: (list) => set((s) => ({
    filters: { ...s.filters, communes: list },
    zone: null,
  })),
  // compat : tous les appelants existants (header-reflet, omnibox, clic-commune M55-C, outils)
  // passent par ici — un seul état, plus de parallèle.
  setCommune: (commune) => set((s) => ({
    filters: { ...s.filters, communes: commune ? [commune] : [] },
    commune, zone: null,
  })),
  contexteCommune: null,
  // RECETTE-5 (V14) — la fiche COMMUNE et la fiche PARCELLE se ferment MUTUELLEMENT : ouvrir l'une
  // ferme l'autre (dans les deux sens). Sans ça, ouvrir la fiche commune puis cliquer une parcelle
  // laissait la commune (z-30) PAR-DESSUS la parcelle (z-10), qui restait cachée.
  setContexteCommune: (contexteCommune) => set((s) => ({ contexteCommune, selectedIdu: contexteCommune ? null : s.selectedIdu })),
  // M55-C point 4 : périmètre + fiche en un geste ; le recadrage carte suit (effet fit sur `commune`).
  // M55-D stage 6 : écrit dans le filtre communes (maître) — un seul état.
  focusCommune: (c) => set((s) => ({
    filters: { ...s.filters, communes: [c] }, commune: c, contexteCommune: c, zone: null,
    selectedIdu: null,   // RECETTE-5 (V14) — ouvrir la fiche commune ferme la fiche parcelle
  })),
  panneauSection: 'couches',   // Couches ouverte par défaut (comportement historique M14)
  setPanneauSection: (panneauSection) => set({ panneauSection }),
  accueilVu: false,
  setAccueilVu: () => set({ accueilVu: true }),
  mobilePanelOpen: false,
  setMobilePanelOpen: (mobilePanelOpen) => set({ mobilePanelOpen }),
  // FIX-ACCUEIL A3 : diffuse CLOSE_OVERLAYS comme les autres transitions (setView, toggleOutils…) —
  // ouvrir les Filtres (accueil « Commencer », sélecteur de commune du header) ferme tout overlay
  // plein écran resté ouvert (Comparaison / table communes / Densifier), plus de panneau fantôme.
  openFiltres: () => set({ panelOpen: true, panneauSection: 'filtres', mobilePanelOpen: true, accueilVu: true, ...CLOSE_OVERLAYS }),
  // M137-I — le panneau OUVERT sur le LISTING (les parcelles retenues). Utilisé quand on arrive sur la
  // carte avec un résultat DÉJÀ prêt à voir (ex. « Voir sur la carte » du Copilote) : plus de filtre à
  // confirmer. Doit aller de pair avec `verdict: true` (c'est lui qui monte ResultsSection).
  openListing: () => set({ panelOpen: true, panneauSection: 'listing', mobilePanelOpen: true, accueilVu: true }),
  toast: null,
  setToast: (toast) => set({ toast }),
  algoModale: null,
  setAlgoModale: (algoModale) => set({ algoModale }),
  analyseRecap: null,
  setAnalyseRecap: (analyseRecap) => set({ analyseRecap }),
  mapPeint: { parcelles: false, equipements: false, zonage: false },
  // garde d'égalité : le handler zoom de la carte appelle à chaque frame — pas de re-render inutile
  setMapPeint: (p) => set((s) =>
    s.mapPeint.parcelles === p.parcelles && s.mapPeint.equipements === p.equipements
      && s.mapPeint.zonage === p.zonage ? {} : { mapPeint: p }),
  verdict: false,
  // une-seule-recherche — allumer le listing (filtres, Copilote « voir sur la carte », rejeu) EFFACE
  // la restitution flottante du Copilote (iaRestitution) : une seule recherche vivante, jamais deux
  // listes concurrentes. Le Copilote R2 (useApplySearch) RE-POSE sa carte APRÈS son setVerdict(true),
  // donc sa restitution survit ; tout autre producteur nettoie le résidu.
  setVerdict: (verdict) => set({ verdict, iaRestitution: null }),
  retourFiltres: () => set((s) => ({
    verdict: false, panneauSection: 'filtres', analyseRecap: null,
    filters: { ...s.filters, analyseLabuse: false },
  })),
  iaRestitution: null,
  setIaRestitution: (iaRestitution) => set({ iaRestitution }),
  projetBrouillon: null,
  setProjetBrouillon: (projetBrouillon) => set({ projetBrouillon }),
  view: 'cartes',
  // B2 (mandat bilan-calculette) — NAVIGATION EXCLUSIVE : changer de vue principale FERME la
  // fiche parcelle et tout panneau secondaire de la vue quittée (module, contexte commune,
  // drawer source, restitution IA, tiroir outils). Une seule vue active à la fois — plus de
  // fiche/kanban fantôme qui persiste à travers les vues. Les flux « ouvrir une fiche depuis
  // X » appellent setView('cartes') PUIS select(idu) (ordre respecté partout).
  // M87 P3 — bug de fermeture : les panneaux Secteurs (« Mes veilles ») et Suivis se FERMENT à tout
  // changement de section, sans exception (sinon ils réapparaissent au retour sur Cartes).
  setView: (view) => set({ view, outilsOpen: false, selectedIdu: null, module: null,
    contexteCommune: null, iaRestitution: null, parcours: null, openProjet: null,
    entretienDirect: null, surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  // SECTEUR-2 (T3) — ouvre la Tour de contrôle DIRECTEMENT sur une section (Radar pour le dépôt).
  adminSection: null,
  goAdminSection: (s) => set({ view: 'admin', adminSection: s, outilsOpen: false, selectedIdu: null,
    module: null, contexteCommune: null, iaRestitution: null, parcours: null, openProjet: null,
    entretienDirect: null, surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  clearAdminSection: () => set({ adminSection: null }),
  // JOHN-TAYLOR-2 — « Demander à John » (carte du Tableau de bord) : pose l'enquête ET ouvre la page John.
  adminJohnEnquete: null,
  demanderAJohn: (e) => set({ view: 'admin', adminSection: 'john-taylor', adminJohnEnquete: e,
    outilsOpen: false, selectedIdu: null, module: null, contexteCommune: null, iaRestitution: null,
    parcours: null, openProjet: null, entretienDirect: null, surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  clearJohnEnquete: () => set({ adminJohnEnquete: null }),
  vefaCommune: null,
  setVefaCommune: (vefaCommune) => set({ vefaCommune }),
  // M65 P4 : « Décrire un projet » bascule sur le Copilote ET arme l'amorce (même nettoyage
  // exclusif que setView). L'IAStub (view 'ia') est retiré ; CopiloteView lit `entretienDirect`
  // au montage et l'amorce prend place dans le brief (la recherche NL reste dans l'omnibox header).
  entretienDirect: null,
  ouvrirEntretien: (amorce = '') => set({ entretienDirect: amorce, view: 'copilote', outilsOpen: false,
    selectedIdu: null, module: null, contexteCommune: null, iaRestitution: null,
    parcours: null, openProjet: null, surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  clearEntretienDirect: () => set({ entretienDirect: null }),
  parcours: null,
  setParcours: (parcours) => set({ parcours }),
  openParcours: (parcours) => set({ parcours, view: 'cartes', outilsOpen: false,
    selectedIdu: null, module: null, contexteCommune: null, iaRestitution: null,
    surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  // Ouvrir un projet = la vue kanban unifiée (nav exclusive) ; retour du tri via cette même action.
  openProjet: null,
  setOpenProjet: (openProjet) => set({ openProjet, view: 'projets', outilsOpen: false,
    selectedIdu: null, module: null, contexteCommune: null,
    iaRestitution: null, parcours: null, surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  outilsOpen: false,
  // P1 (dernière passe) — NAV EXCLUSIVE : ouvrir Outils bascule sur le fond CARTE (le tiroir
  // outils vit au-dessus de la carte) et FERME la vue précédente (IA/Projets/CRM) + ses panneaux.
  // Sans ça, ouvrir Outils depuis Projets laissait « Mes projets » en fond derrière le tiroir.
  // M60 P1e — `selectedIdu:null` RETIRÉ : la fiche (carte-overlay) n'est PAS une « vue » ; le rationale
  // nav-exclusive vise view/module/parcours/openProjet/iaRestitution. Effacer la parcelle en ouvrant le
  // tiroir Outils était un vestige du reset large (dette M55-L) — un outil doit pouvoir lire la parcelle
  // regardée (M09/M10 la pré-remplissent), et la fiche doit se retrouver à la fermeture de l'outil.
  // SOCLE : n'ajouter CLOSE_OVERLAYS QU'À la branche d'OUVERTURE. La branche de fermeture est aussi
  // celle empruntée juste après openCompare() (Rail : setCompareOpen ouvre, puis toggleOutils ferme le
  // tiroir) — y fermer les overlays refermerait la comparaison qu'on vient d'ouvrir.
  // RETOURS-1 R8 (Vic) : `surveillanceOpen:false` sur la branche d'OUVERTURE — le panneau Veille
  // restait ouvert derrière le tiroir Outils (une seule catégorie du rail ouverte à la fois).
  // RECETTE-OUTILS-2 (R2 / T1) — « ← Outils » (toggleOutils) VIDE aussi la parcelle : `selectedIdu`
  // n'était pas remis à null, si bien que la fiche/parcelle de l'outil précédent restait « en cache »
  // et réapparaissait. On la ferme, comme le fait déjà `setModule`.
  toggleOutils: () => set((s) => s.outilsOpen
    ? { outilsOpen: false }
    : { outilsOpen: true, view: 'cartes', module: null, selectedIdu: null,
        contexteCommune: null, iaRestitution: null, parcours: null, openProjet: null,
        surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  selectedIdu: null,
  // G1 (M12) : filet de sécurité global — un idu vide ou la chaîne « undefined » (issue d'un
  // `String(undefined)` sur une feature sans propriété idu) n'ouvre JAMAIS la fiche. Elle
  // afficherait un titre « undefined » et un faux « serveur injoignable ». `null` ferme la fiche.
  // RECETTE-5 (V14) — sélectionner une PARCELLE ferme la fiche COMMUNE (les deux ne coexistent plus).
  select: (idu) => set((s) => {
    const clean = idu === '' || idu === 'undefined' ? null : idu
    return { selectedIdu: clean, contexteCommune: clean ? null : s.contexteCommune }
  }),
  fermerFicheParcelle: () => set((s) => ({ selectedIdu: null, focusIdu: null, focusNonce: s.focusNonce + 1 })),
  // RETOURS-12 O1/O12/J1 — focus SANS ouvrir la fiche (zoom + surbrillance sur la carte). Bascule
  // sur 'cartes' pour que la carte soit visible ; option ortho (J1). `focusIdu` réamorcé même valeur.
  focusIdu: null,
  focusNonce: 0,
  focusParcelle: (idu, opts) => set((s) => {
    const clean = idu === '' || idu === 'undefined' ? null : idu
    return {
      focusIdu: clean,
      view: 'cartes', outilsOpen: false,
      ...(opts?.ortho ? { basemap: 'ortho' as const } : {}),
      // RETOURS-15 S3 — `fiche:true` ouvre la fiche (select) : selectedIdu pilote le contour (cible)
      // ET le rendu de l'overlay Fiche ; fermer la fiche commune pour ne pas coexister (cf. `select`).
      ...(opts?.fiche ? { selectedIdu: clean, contexteCommune: null } : {}),
      // ré-déclencher l'effet carte même si l'idu est identique : un compteur nonce.
      focusNonce: (s.focusNonce ?? 0) + 1,
    }
  }),
  verdictRevele: {},
  revelerVerdict: (idu) => set((s) => ({ verdictRevele: { ...s.verdictRevele, [idu]: true } })),
  masquerVerdict: (idu) => set((s) => ({ verdictRevele: { ...s.verdictRevele, [idu]: false } })),
  analyseReplie: {},
  toggleAnalyseReplie: (idu) => set((s) => ({ analyseReplie: { ...s.analyseReplie, [idu]: !s.analyseReplie[idu] } })),
  ficheTiroir: {},
  setFicheTiroir: (idu, tiroir) => set((s) => ({ ficheTiroir: { ...s.ficheTiroir, [idu]: tiroir } })),
  // M55-A (fusion A) : plus de `zonage_colorise` — la couche parcellaire unique `zonage_parcelle`
  // colore d'emblée toutes les parcelles ET révèle le code au zoom/clic.
  layers: { zonage: false, zonage_parcelle: false, parcelles: true, ppr: false, parc: false, znieff: false, limites: true, anru: false, equipements: false, equipements_bpe: false, communes: true, cinquante_pas: false, alea_inondation: false, alea_mvt: false, transport: false, lignes_ht: false, tcsp: false, axes: false, renouv: false, couleurs_verdict: false, qpv: false, tva_primo: false, zfang: false, frr: false, vefa_neuf: false, er: false, ebc: false, dpu: false, peb: false, sup: false, dpf: false, endiguement: false, zone_humide: false, enp: false, rpg: false, sis: false, casias: false, bruit_route: false, bruit_carte: false, artificialisation: false },
  // M55-B point 6 : la couche « Zonage par parcelle » COLORE la couche Parcelles (elle repeint
  // parcels-fill). L'activer seule ne montrait RIEN si « Parcelles » était décochée. On active
  // donc automatiquement sa dépendance (parcelles) au clic — dépendance technique, dite dans le « i ».
  toggleLayer: (k) => set((s) => {
    const next = { ...s.layers, [k]: !s.layers[k] }
    if (k === 'zonage_parcelle' && next.zonage_parcelle) next.parcelles = true
    return { layers: next }
  }),
  // COMPTE-2 (Lot 6) — applique les préférences EN BASE : fond validé (liste blanche) + couches connues
  // uniquement (on ignore toute clé inconnue et toute valeur non booléenne).
  appliquerPrefsCarte: (p) => set((s) => {
    const out: Partial<{ basemap: Basemap; layers: LayerToggles; triUsage: 'va_se_vendre' | 'a_construire'; filters: Filters }> = {}
    if (p.basemap && (['dark', 'clair', 'plan', 'ortho'] as string[]).includes(p.basemap)) {
      out.basemap = p.basemap as Basemap
    }
    // CLASSEMENT-USAGE-1 — restaure le tri par usage du compte (et le filtre `aConstruire` qui en découle).
    if (p.tri_usage === 'a_construire' || p.tri_usage === 'va_se_vendre') {
      out.triUsage = p.tri_usage
      out.filters = { ...s.filters, aConstruire: p.tri_usage === 'a_construire' }
    }
    if (p.couches) {
      const next = { ...s.layers }
      for (const k of Object.keys(s.layers) as (keyof LayerToggles)[]) {
        if (typeof p.couches[k as string] === 'boolean') next[k] = p.couches[k as string]
      }
      out.layers = next
    }
    return out
  }),
  // M137-V — un domaine BPE ne peut jamais tomber à zéro visible : décocher le dernier les rallume tous.
  bpeDomains: ['A', 'B', 'C', 'D', 'E', 'F', 'G'],
  toggleBpeDomain: (code) => set((s) => {
    const has = s.bpeDomains.includes(code)
    const next = has ? s.bpeDomains.filter((c) => c !== code) : [...s.bpeDomains, code]
    return { bpeDomains: next.length ? next : ['A', 'B', 'C', 'D', 'E', 'F', 'G'] }
  }),
  panelOpen: true,
  togglePanel: () => set((s) => ({ panelOpen: !s.panelOpen })),
  query: '',
  setQuery: (query) => set({ query }),
  filters: EMPTY_FILTERS,
  setFilter: (k, v) => set((s) => ({ filters: { ...s.filters, [k]: v } })),
  setFilters: (filters) => set({ filters }),
  resetFilters: () => set((s) => ({
    // CLASSEMENT-USAGE-1 — la remise à zéro des filtres GARDE le tri par usage choisi (préférence de
    // présentation mémorisée, pas un critère de recherche) : on réinjecte aConstruire depuis triUsage.
    filters: { ...EMPTY_FILTERS, aConstruire: s.triUsage === 'a_construire' }, zone: null,
  })),
  // CLASSEMENT-USAGE-1 — tri par usage : « va_se_vendre » (défaut, classement actuel) / « a_construire »
  // (ne garde que le constructible, classé par probabilité de vente). Pose le filtre `aConstruire` (liste
  // + carte) ET mémorise le choix par compte (best-effort : un échec réseau ne casse pas la session).
  triUsage: 'va_se_vendre',
  setTriUsage: (mode) => {
    set((s) => ({ triUsage: mode, filters: { ...s.filters, aConstruire: mode === 'a_construire' } }))
    import('../lib/api').then(({ postPrefsCarte }) => postPrefsCarte({ tri_usage: mode })).catch(() => {})
  },
  modeB: MODE_B_DEFAUT,
  setModeB: (p) => set((s) => ({ modeB: { ...s.modeB, ...p } })),
  sourcesFocus: null,
  // B2 : ouvrir Sources est un changement de vue principale → même nettoyage exclusif.
  // RETOURS-1 R8 (Vic) : `surveillanceOpen:false` manquait ICI — bug repro « Veille restée
  // ouverte derrière Sources ». Une seule catégorie du rail ouverte à la fois.
  openSources: (focus = null) => set({ view: 'sources', sourcesFocus: focus, outilsOpen: false,
    selectedIdu: null, module: null, contexteCommune: null, iaRestitution: null,
    parcours: null, openProjet: null, surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  // RADAR-CATÉGORIE (T1) — ouvrir la catégorie Radar : nettoyage exclusif identique. La fiche du bien
  // vit dans le panneau Radar (état local), pas dans selectedIdu — mais on repart propre (null).
  openRadar: () => set({ view: 'radar', radarEcran: 'portes', outilsOpen: false, selectedIdu: null, module: null,
    contexteCommune: null, iaRestitution: null, parcours: null, openProjet: null,
    surveillanceOpen: false, ...CLOSE_OVERLAYS }),
  // RADAR-2 (Lot 1) — écran courant du hub Radar (deux portes / Radar / Veille×3).
  radarEcran: 'portes',
  setRadarEcran: (e) => set({ radarEcran: e }),
  radarPrefill: null,
  setRadarPrefill: (f) => set({ radarPrefill: f }),
  // M104 — Surveillance : une entrée, trois volets (parcelles / secteurs / critères).
  // RETOURS-1 R8 (Vic) : ouvrir la Veille ferme le tiroir Outils (réciproque de toggleOutils).
  surveillanceOpen: false,
  surveillanceVolet: 'parcelles',
  // RADAR-CATÉGORIE (T4) — la Veille s'ouvre sur un écran d'entrée à DEUX portes (patron Communes R3) :
  // 'interne' (le foncier, écran existant) · 'externe' (les annonces Radar). Le clic rail ouvre
  // l'accueil ; les deep-links de notif (openSurveillance/toggleVeilles/toggleSuivis) ciblent un
  // volet interne → ils vont DIRECTEMENT à la porte interne (aucun lien de notif cassé).
  surveillancePorte: 'accueil',
  setSurveillancePorte: (p) => set({ surveillancePorte: p }),
  // RV2-V3 — la Veille est une VUE plein écran (plus un overlay). Le volet 'secteurs' n'existe
  // plus (A-08-3) : il n'est plus accepté. `surveillanceOpen` reste true tant que la vue est ouverte.
  // RADAR-2 (Lot 1) — la Veille vit désormais DANS le hub Radar (view:'radar'). VEILLE-3 — une seule page :
  // les deep-links de notif ('parcelles'/'criteres') atterrissent tous sur la Veille unifiée (les deux
  // colonnes y sont visibles ensemble). `surveillanceVolet` est conservé (compat), sans écran dédié.
  openSurveillance: (volet) => set((s) => ({ surveillanceOpen: true, view: 'radar',
    radarEcran: 'veille', surveillancePorte: 'interne',
    outilsOpen: false, surveillanceVolet: volet ?? s.surveillanceVolet,
    selectedIdu: null, module: null, ...CLOSE_OVERLAYS })),
  setSurveillanceOpen: (v) => set(v ? { surveillanceOpen: true, view: 'radar', radarEcran: 'veille' } : { surveillanceOpen: false, view: 'cartes' }),
  toggleSurveillance: () => set((s) => (s.view === 'radar' && s.radarEcran.startsWith('veille')
    ? { surveillanceOpen: false, view: 'cartes', module: null, selectedIdu: null, ...CLOSE_OVERLAYS }
    : { surveillanceOpen: true, view: 'radar', radarEcran: 'veille', surveillancePorte: 'accueil', outilsOpen: false,
        selectedIdu: null, module: null, ...CLOSE_OVERLAYS })),
  // anciennes entrées : elles REDIRIGENT vers la Veille unifiée (hub Radar) — VEILLE-3, une seule page.
  toggleVeilles: () => set({ surveillanceOpen: true, surveillanceVolet: 'parcelles', view: 'radar',
    radarEcran: 'veille', surveillancePorte: 'interne', outilsOpen: false, selectedIdu: null, module: null, ...CLOSE_OVERLAYS }),
  toggleSuivis: () => set({ surveillanceOpen: true, surveillanceVolet: 'parcelles', view: 'radar',
    radarEcran: 'veille', surveillancePorte: 'interne', outilsOpen: false, ...CLOSE_OVERLAYS }),
  compareIdus: [],
  compareOpen: false,
  // RECETTE-OUTILS-1 (point 23 / T1) — plus de persistance 15 min : la sélection Comparer est de SESSION
  // (en mémoire), vidée quand on quitte l'outil (CompareModule au démontage). Plus de `compareTouchedAt`,
  // plus de TTL. Un ajout n'ouvre pas le tableau (bouton « Comparer (n/3) »), le clic-carte alimente.
  addToCompare: (idu) => set((s) => {
    const next = s.compareIdus.includes(idu) ? s.compareIdus : [...s.compareIdus, idu].slice(0, 3)
    return { compareIdus: next, view: 'cartes' }
  }),
  removeFromCompare: (idu) => set((s) => { const r = s.compareIdus.filter((x) => x !== idu); return { compareIdus: r, compareOpen: r.length > 0 && s.compareOpen } }),
  // vider NE coupe PAS le picking : on reste dans l'outil, prêt à recliquer la carte.
  clearCompare: () => set({ compareIdus: [], compareOpen: false }),
  setCompareOpen: (v) => set({ compareOpen: v }),   // le picking reste piloté par l'outil (CompareModule)
  // openCompare ouvre l'OUTIL « comparer » (panneau gauche hôte), ancré dans Outils, carte active à
  // droite ; picking ON (le clic-carte ajoute). Le tableau s'ouvre via « Comparer (n/3) ».
  openCompare: () => set((s) => ({
    module: 'comparer', view: 'cartes', outilsOpen: false, selectedIdu: null,
    moduleMap: { idus: [], extra: null }, moduleFiche: {},
    parcours: null, openProjet: null, iaRestitution: null, surveillanceOpen: false,
    ...CLOSE_OVERLAYS,                    // table Communes/Densifier fermées, compareOpen=false
    comparePicking: true,                 // le panneau est là → clic-carte ajoute
    compareIdus: s.compareIdus,
  })),
  comparePicking: false,
  setComparePicking: (comparePicking) => set({ comparePicking }),
  communesTableOpen: false,
  setCommunesTableOpen: (communesTableOpen) => set({ communesTableOpen }),
  evolutionTableOpen: false,
  setEvolutionTableOpen: (evolutionTableOpen) => set({ evolutionTableOpen }),
  radarTableOpen: false,
  setRadarTableOpen: (radarTableOpen) => set({ radarTableOpen }),
  densifierTableOpen: false,
  setDensifierTableOpen: (densifierTableOpen) => set({ densifierTableOpen }),
  // façon openCompare : ouvre le grand tableau ET ferme les autres overlays plein écran.
  openDensifier: () => set({ ...CLOSE_OVERLAYS, densifierTableOpen: true }),
  sourceLine: null,
  openSourceDrawer: (line) => set({ sourceLine: line }),
  closeSourceDrawer: () => set({ sourceLine: null }),
  basemap: readBasemap(),   // M65 P8 : toujours 'dark' au boot/reload (Sombre = défaut).
  setBasemap: (basemap) => set({ basemap }),   // M65 P8 : bascule de session, non persistée.
  orthoYear: 'now',
  setOrthoYear: (orthoYear) => set({ orthoYear, basemap: 'ortho' }),
  terrain3d: false,
  toggleTerrain: () => set((s) => ({ terrain3d: !s.terrain3d })),
  setTerrain3d: (v) => set({ terrain3d: v }),   // RETOURS-14 P4 — menu Relief (2D / relief / relief+bâti)
  recentrer3dNonce: 0,                                                   // RECETTE-OUTILS-3 (S11)
  recentrer3d: () => set((s) => ({ recentrer3dNonce: s.recentrer3dNonce + 1 })),
  batiVisible: true,   // RETOURS-13 P4 — bâti extrudé visible par défaut en 3D

  setBatiVisible: (v) => set({ batiVisible: v }),
  tool: null,
  setTool: (tool) => set({ tool }),
  profilLigne: null,   // RETOURS-13 P6
  setProfilLigne: (profilLigne) => set({ profilLigne }),
  zone: null,
  setZone: (zone) => set({ zone }),
  module: null,
  // une-seule-recherche — ouvrir un outil (porte) prend la main : efface la restitution Copilote résiduelle.
  // §1b — « une seule recherche vivante » : ouvrir un autre outil FERME le bandeau Comparer
  // (compareOpen/comparePicking), qui sinon persistait. `comparer` s'ouvre par setCompareOpen
  // (Rail, cas spécial), jamais par setModule → aucune course.
  // RETOURS-1 R8 : ouvrir un outil ferme aussi le panneau Veille (une seule catégorie ouverte).
  // ZONE-RECETTE LOT F : le polygone de travail (`zone`) est une emprise ÉPHÉMÈRE de l'outil — comme
  // les overlays plein écran, il est effacé au changement d'outil (il ne doit pas survivre à la sortie
  // d'Étude de zone : le pointillé restait sur la carte). Les veilles enregistrées vivent au serveur,
  // pas ici — elles ne sont pas touchées.
  // RECETTE-1 R5 : `focusIdu` (zoom+surbrillance posé par un outil via focusParcelle, SANS ouvrir la
  // fiche — cf. MapView effet `cible = selectedIdu ?? focusIdu`) N'ÉTAIT PAS effacé au changement
  // d'outil → la carte restait verrouillée/recentrée sur la parcelle saisie dans TOUS les outils
  // suivants (six outils enchaînés, toujours bloquée). Comme `zone` (emprise éphémère) et les overlays,
  // le focus est une cible éphémère de l'outil : on le remet à null ici. Les ponts appellent
  // focusParcelle APRÈS setModule (tool déjà ouvert), donc l'effacement ne touche que l'outil quitté.
  setModule: (module) => {
    // DENSIFIER-PLI (PISCINES-2 Lot B) — l'outil « Densifier l'existant » (clé `renouvellement`) est
    // plié dans le filtre Capacité : tout lien vers ce module (Copilote « densifier », deep-link) ouvre
    // le panneau Filtre avec « Déjà bâti » coché et « SDP restante ≥ 200 m² » pré-rempli (run servi).
    if (module === 'renouvellement') {
      set((s) => ({ panelOpen: true, panneauSection: 'filtres', mobilePanelOpen: true, accueilVu: true,
        ...CLOSE_OVERLAYS, filters: { ...s.filters, renouvellement: true, sdpMin: s.filters.sdpMin ?? 200 } }))
      return
    }
    // RECETTE-OUTILS-1 (T1) — changer d'outil VIDE TOUT : `setModule` était la SEULE navigation qui ne
    // remettait pas `selectedIdu`/`contexteCommune` à null (tous les autres — setView, openRadar,
    // openSurveillance… — le font). D'où le constat Vic : une fiche parcelle d'un outil précédent restait
    // ouverte (et son liseré « en fond ») dans Remonter le temps / PLU. On ferme la fiche et la fiche
    // commune au changement d'outil, comme toute autre transition. Les prefills (parcelPrefill, m02Prefill,
    // courrierPrefill…) ne sont PAS touchés ici : ce sont des amorces transitoires posées par les ponts
    // AVANT setModule puis consommées-et-remises-à-null au montage de l'outil cible.
    set({ module, view: 'cartes', outilsOpen: false, selectedIdu: null, contexteCommune: null, moduleMap: { idus: [], extra: null }, moduleFiche: {}, parcours: null, openProjet: null, iaRestitution: null, surveillanceOpen: false, zone: null, tool: null, focusIdu: null, ...CLOSE_OVERLAYS })
  },
  // IMPLANTATION-4 (LOT A) — ouverture/fermeture de l'overlay Étude. `ouvrirEtude` NE spread PAS
  // CLOSE_OVERLAYS (il ne se saborde pas) : il pose seulement l'assiette. La fermeture rend la main à
  // l'écran dessous (Docs, fiche, Assemblage) inchangé.
  etudeIdus: null,
  etudeRouvrir: null,
  ouvrirEtude: (idus, rouvrir = null) => set({ etudeIdus: idus, etudeRouvrir: rouvrir }),
  fermerEtude: () => set({ etudeIdus: null, etudeRouvrir: null }),
  // OUTILS-FIX-3 Lot D — fil de retour entre outils. `pushOutilRetour` est appelé par un pont APRÈS sa
  // navigation (la nav a déjà vidé la pile via CLOSE_OVERLAYS) → il ne reste que l'entrée de départ.
  outilRetour: [],
  pushOutilRetour: (e) => set((s) => ({ outilRetour: [...s.outilRetour, e] })),
  // RETOURS-23 (pt 1) — enregistrement du retour interne d'un outil (null = niveau racine). Remis à
  // null par CLOSE_OVERLAYS (toute nav), re-posé par l'effet de l'outil selon son sous-écran courant.
  outilSousRetour: null,
  setOutilSousRetour: (fn) => set({ outilSousRetour: fn }),
  // `retourOutil` rouvre l'outil de départ (comme setModule, mais SANS re-vider la pile) : on dépile la
  // dernière entrée, on applique son `restore` (overlay/prefill) APRÈS CLOSE_OVERLAYS, on garde le reste.
  retourOutil: () => set((s) => {
    const stack = s.outilRetour
    if (!stack.length) return {}
    const top = stack[stack.length - 1]
    return {
      module: top.module, view: 'cartes' as const, outilsOpen: false,
      moduleMap: { idus: [], extra: null }, moduleFiche: {},
      parcours: null, openProjet: null, iaRestitution: null, surveillanceOpen: false,
      zone: null, tool: null,
      ...CLOSE_OVERLAYS,                 // ferme les overlays ET vide outilRetour…
      ...(top.restore ?? {}),            // …puis rouvre l'état de départ (densifierTableOpen, prefill…)
      outilRetour: stack.slice(0, -1),   // …et on ne garde que le reste de la pile (ponts chaînés)
    }
  }),
  moduleMap: { idus: [], extra: null },
  setModuleMap: (moduleMap) => set({ moduleMap }),
  scenarioPaint: null,
  setScenarioPaint: (scenarioPaint) => set({ scenarioPaint }),
  zoneSeg: 0,
  setZoneSeg: (zoneSeg) => set({ zoneSeg }),
  cmpLeft: 'bm-ortho-1950',
  cmpRight: 'bm-ortho-now',
  setCmpLeft: (cmpLeft) => set({ cmpLeft }),
  setCmpRight: (cmpRight) => set({ cmpRight }),
  tempsPinIdu: null,
  setTempsPinIdu: (tempsPinIdu) => set({ tempsPinIdu }),
  moduleFiche: {},
  setModuleFiche: (moduleFiche) => set({ moduleFiche }),
  flyTo: null,
  setFlyTo: (flyTo) => set({ flyTo }),
  fitCommuneNonce: 0,
  revenirVueIle: () => set((s) => ({
    commune: null, filters: { ...s.filters, communes: [] }, zone: null,
    contexteCommune: null, selectedIdu: null, focusIdu: null, flyTo: null,
    fitCommuneNonce: s.fitCommuneNonce + 1,
  })),
  refitCommune: () => set((s) => ({ fitCommuneNonce: (s.fitCommuneNonce ?? 0) + 1 })),
  permitToOpen: null,
  setPermitToOpen: (permitToOpen) => set({ permitToOpen }),
  radarToOpen: null,
  setRadarToOpen: (radarToOpen) => set({ radarToOpen }),
  permitHover: null,
  setPermitHover: (permitHover) => set({ permitHover }),
  msel: [],
  setMsel: (msel) => set({ msel }),
  mselPrefill: null,
  setMselPrefill: (mselPrefill) => set({ mselPrefill }),
  // FAISABILITE-1 (lot C) — traduit un programme en filtre Capacité (SDP restante ≥ X, logements ≥ N —
  // MÊME formule que l'ex-« Par critères » : unités × m²/unité × (1 + circulations %)) puis ouvre la
  // carte sur le panneau Filtres (section Capacité). Sans programme : simple navigation vers le filtre.
  chercherParCapacite: (prog) => {
    if (prog) {
      const unites = Math.max(0, Math.round((Number(prog.batiments) || 1) * (Number(prog.logements_par_batiment) || 0)))
      const sdp = Math.round(unites * (Number(prog.surface_unite_m2) || 0) * (1 + (Number(prog.circulation_pct) || 0) / 100))
      set((s) => ({ filters: { ...s.filters,
        sdpMin: sdp > 0 ? sdp : s.filters.sdpMin,
        capaciteMin: unites > 0 ? unites : s.filters.capaciteMin } }))
    }
    get().setView('cartes')
    get().setModule(null)
    get().openFiltres()
  },
  m02Prefill: null,
  setM02Prefill: (m02Prefill) => set({ m02Prefill }),
  veilleFocusSiren: null,
  setVeilleFocusSiren: (veilleFocusSiren) => set({ veilleFocusSiren }),
  pluPrefill: null,
  setPluPrefill: (pluPrefill) => set({ pluPrefill }),
  pluVue: null,
  setPluVue: (pluVue) => set({ pluVue }),
  calcPrefill: null,
  setCalcPrefill: (calcPrefill) => set({ calcPrefill }),
  solairePrefill: null,
  setSolairePrefill: (solairePrefill) => set({ solairePrefill }),
  annonceParcellePrefill: null,
  setAnnonceParcellePrefill: (annonceParcellePrefill) => set({ annonceParcellePrefill }),
  courrierPrefill: null,
  setCourrierPrefill: (courrierPrefill) => set({ courrierPrefill }),
  courrierPrefillIdus: null,
  setCourrierPrefillIdus: (courrierPrefillIdus) => set({ courrierPrefillIdus }),
  courrierPrefillPiste: null,
  setCourrierPrefillPiste: (courrierPrefillPiste) => set({ courrierPrefillPiste }),
  parcelPrefill: null,
  setParcelPrefill: (parcelPrefill) => set({ parcelPrefill }),
  carteOutilIdu: null,
  setCarteOutilIdu: (carteOutilIdu) => set({ carteOutilIdu }),
  permisOuvert: null,
  setPermisOuvert: (permisOuvert) => set({ permisOuvert }),
  etudeZonePrefill: null,
  setEtudeZonePrefill: (etudeZonePrefill) => set({ etudeZonePrefill }),
  communePrefill: null,
  setCommunePrefill: (communePrefill) => set({ communePrefill }),
  calculette: null,
  setCalculette: (calculette) => set({ calculette }),
}))
