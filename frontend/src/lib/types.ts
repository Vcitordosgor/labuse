export type Statut = 'chaude' | 'a_surveiller' | 'a_creuser' | 'ecartee' | 'exclue'

// ── Score V (Vendabilité, Stage 3) ──
export type VBand = 'fort' | 'present' | 'faible' | 'aucun' | 'na'
export type OwnerType = 'pm' | 'pp' | 'public' | 'bailleur' | 'copro'

export interface VSignal {
  code: string
  famille: string
  label: string
  points: number
  source: string
  ref: string | null
  url: string | null
  date_evenement: string | null
  match: { type: string; valeur: string; confiance: number } | null
}

export interface ScoreV {
  v_score: number | null        // NULL = non applicable (public / bailleur social)
  v_band: VBand | null
  v_band_label: string | null
  v_coverage: 'full' | 'partial'
  v_confidence: number | null
  owner_type: OwnerType | null
  owner_siren: string | null
  owner_denomination: string | null
  badge: string | null          // « Foncier public — démarche dédiée », « Bailleur social »…
  signals: VSignal[]
  computed_at: string | null
}

export interface ParcelResult {
  idu: string
  commune: string
  surface_m2: number | null
  lieu_dit: string | null
  // M-Q P2-69 : `status` (matrice legacy éteinte M37) OPTIONNEL — le verdict vient du tier v2 ;
  // le repli legacy (verdictMeta) ne s'arme jamais sur le parc servi et, s'il s'armait, s'affiche
  // en « Classement historique » distinct. Consommé seulement via `verdictMeta(p.status, …)`.
  status?: Statut
  q_score: number
  a_score: number
  completeness_score: number
  evenement: string | null
  evenement_date?: string | null   // événement daté v1.3 (badge secondaire)
  cluster?: number | null   // taille du groupe « même propriétaire » parmi les opportunités v2 (île)
  proprio?: string | null
  v_score?: number | null
  v_dernier_signal?: string | null   // CRED-4 : date du signal V daté le plus récent
  v_band?: VBand | null
  owner_type?: OwnerType | null
  // M5.1 : le scoring v2 pilote — tier/rang/×N + étage 0 servi, copro, veille succession
  tier_v2?: string | null
  rang_v2?: number | null
  mult_v2?: number | null
  copro_v2?: boolean
  veille?: boolean
  etage0?: boolean
  etat_bien?: string | null   // M131 P3 : nu | bati_encore | bati_max (affichage)
  fraction?: string | null    // M135 P2 : probabilité en fraction humaine
  raison?: string | null      // M135 P3 : raison dominante (chip)
  top5?: unknown[] | null      // M135 P3 : contributions (raison front pour geojson)
  distance_m?: number | null   // PERIMETRE-1 : distance (m) de la parcelle au point du filtre « Périmètre » (ST_Distance serveur)
}

// M5.1 : /stats ventile par TIERS v2 effectifs (l'étage 0 du run servi prime).
// « Opportunités » = brûlantes v2 + chaudes v2. La ventilation matrice n'existe
// plus qu'en legacy=1 (non requêtée par le front).
export interface Stats {
  total: number
  tiers: { brulante: number; chaude: number; reserve_fonciere: number;
           a_creuser: number; ecartee: number }
  opportunites: number
  opportunites_evenement: number
  // dossiers = propriétaires uniques identifiés (SIREN) parmi les opportunités v2 ; le
  // reliquat « sans identité » est affiché tel quel (jamais un total prétendu exact)
  dossiers_opportunites: number
  opportunites_avec_dossier: number
  opportunites_sans_identite: number
}

export type Onglet = 'regles' | 'risques' | 'marche' | 'proprio'

export interface FicheLine {
  layer: string
  axis: 'q' | 'a'
  onglet: Onglet
  result: string
  severity: string | null
  weight: number | null
  detail: string
  source: string | null
  source_table: string | null
  source_id: number | string | null
  date: string | null
  millesime_amont: string | null   // FIX-FICHE F4 — vraie fraîcheur AMONT (data_sources.source_millesime), affichée inline
}

export interface PipelineColumn {
  key: string
  label: string
  tone?: 'cold' | 'warm' | 'hot' | 'reject' | null
  id?: number
}

export interface PipelineMeta {
  columns: PipelineColumn[]
  priorities: { key: string; label: string }[]
  defaults: { status?: string; priority?: string }
  proprietaire_statuts?: { key: string; label: string }[]   // M137 — pour l'écran d'édition de carte
  // SCORING-3 (L5) — les 8 étiquettes de contact (données back conservées ; plus servies en UI :
  // DA-FIX-5c a remplacé le sélecteur par le menu « Déplacer vers… » côté kanban ET fiche)
  contact_etiquettes?: { key: string; label: string }[]
}

// M12 LOT H — colonnes CRM personnalisables (par tenant)
export interface CrmColumn {
  id: number
  key: string
  label: string
  tone: 'cold' | 'warm' | 'hot' | 'reject' | null
  position: number
  is_default: boolean
  cards: number
}

export interface PipelineEntry {
  id: number
  idu: string
  status: string
  priority: string
  notes: string
  reminder_date?: string | null   // M137 — date de relance (éditable via l'écran de carte)
  // FRONT-CHIFFRES-2 (F18) — échéance de relance décidée au back sur le jour Réunion (plus au fuseau navigateur).
  relance_echeance?: 'due_aujourdhui' | 'echue' | null
  prospection?: Record<string, string>   // M137 — statut proprio + contact manuel (édité via PATCH)
  proprietaire_label?: string
  has_manual_contact?: boolean
  created_at: string | null
  archived_at?: string | null   // M137 — archivage réversible (NULL = active)
  // CHASSE-APP-FIX-2 (point 3) — la carte CRM affiche la contenance cadastrale (surface_terrain_m2),
  // comme la fiche. Le back renvoie désormais les champs de surface.ts (champs_terrain).
  parcel: { commune: string; section: string; surface_m2: number | null
    surface_terrain_m2?: number | null; surface_source?: 'cadastre' | 'plan' | null
    surface_dessin_m2?: number | null; contenance_m2?: number | null
    // RETOURS-16 (point 10) — zone PLU servie pour le « secteur » de la carte CRM (commune · zone).
    zone_plu?: string | null }
  // M137 Lot 2 — `premium` (score/rang : q_score/a_score/rang_v2…) RETIRÉ du payload CRM et du type
  // (M133 B.6 ; plus rien ne le rend depuis P1 ; type `q_score`/`a_score` était mensonger).
  // Phase 2 : d'où vient la piste (projet) + contact proprio (PRIVACY : PM publique OU particulier masqué)
  projet?: { id: number; nom: string } | null
  proprietaire_public?: { type: 'personne_morale'; denomination: string; siren: string | null; groupe: string | null }
    | { type: 'particulier' } | null
  // CONNEXIONS-2 Lot 4 (KO-6) — statut du courrier rattaché à cette piste (relu sur la carte Kanban)
  courrier?: { statut: string; libelle: string; demande_id: number; ts: string | null } | null
  // SCORING-3 (L5) — étiquette de contact (par compte, horodatée) ; champ back conservé, plus servi en UI
  contact_etiquette?: string | null
  contact_etiquette_label?: string | null
  contact_etiquette_at?: string | null
}

export interface SourceInfo {
  id: number
  name: string
  display_name?: string | null
  category: string | null
  provider: string | null
  access_type: string | null
  status: string | null
  statut?: string | null   // RETOUCHES-1 D.16 — statut servi ('live' = producteur externe sans réservoir)
  reliability_level: string | null
  last_sync_at: string | null
  documentation_url: string | null
  legal_notes: string | null
  // FIX-SOURCES S6 — licence DÉRIVÉE de legal_notes CÔTÉ SERVEUR (libellé court + lien officiel) :
  // le front ne code plus aucune licence en dur, il rend ce que la base dit.
  license_label?: string | null
  license_url?: string | null
  testable: boolean
  // UX V1 ajout A : fraîcheur RÉELLE lue dans ingestion_runs (jamais codée en dur)
  derniere_ingestion: string | null
  derniere_donnee?: string | null   // J+2 : date de la dernière DONNÉE en base (≠ ingestion)
  source_millesime?: string | null   // M86 : millésime amont centralisé (lu ici, plus jamais en dur au front)
  // M84 : verdict de fraîcheur live (seuil = 2× cadence). « en_retard » = décrochage à VOIR ;
  // « cadence_libre »/« sans_donnee » ne sont jamais une alerte (anti-faux-positif).
  // CRON-2 — vocabulaire du job sources-fraicheur (persisté) : en_panne / sans_echeance, en plus des
  // valeurs du calcul live historique (cadence_libre / sans_donnee).
  fraicheur_statut?: 'en_retard' | 'en_panne' | 'a_jour' | 'sans_echeance' | 'cadence_libre' | 'sans_donnee' | 'en_erreur' | null
  fraicheur_seuil_jours?: number | null
  fraicheur_delta_jours?: number | null
  // CONNEXIONS-2 Lot 6.2 (KO-14) — dernier échec d'ingestion : badge rouge « en erreur » + date + motif.
  fraicheur_erreur_at?: string | null
  fraicheur_erreur_message?: string | null
  // RETOURS-8 (R2) — l'état CLIENT à deux valeurs (arbitre unique etats_sources) + publication producteur
  // et cadence habituelle, à titre d'information. « pas_a_jour » = mise à jour en cours, jamais « retard ».
  etat_client?: 'a_jour' | 'pas_a_jour'
  publie_le?: string | null
  cadence_mention?: string | null
  // REPARATIONS-1 lot 3 — la couverture réelle, dite (trou chez nous ou chez le producteur).
  couverture_note?: string | null
  ingestion_runs: number
  // VUES item 4 : vérification « dernière version publiée » (source_checks) — NULL tant que
  // le mandat d'audit data n'a pas tourné ; la mention ne s'affiche qu'avec cette date
  verified_at: string | null
  // B3 (BLOC B) : l'état du RADAR de publication amont — null tant que `labuse
  // radar-sources` n'a jamais tourné. Le radar signale, l'humain décide.
  radar: {
    mode: 'auto' | 'manuel'
    cadence: string | null
    sonde: string
    valeur: string | null
    derniere_verif: string | null
    dernier_changement: string | null
    statut: 'a_jour' | 'nouvelle_publication' | 'verification_manuelle' | 'non_sondable' | 'erreur'
    detail: string | null
  } | null
  // M71 BLOC A : ligne marquée DOUBLON au catalogue (même donnée qu'une autre ligne) —
  // listée pour la traçabilité mais EXCLUE du comptage du bandeau.
  doublon?: boolean
  // COUVERTURE-24 — la ligne compte-t-elle dans LE nombre de sources (règle serveur unique) ;
  // sinon le motif (sous-ensemble d'une autre source, hub, aucun lecteur…)
  comptee?: boolean
  comptee_motif?: string | null
  // M74 C bis : NATURE de la source (proxy / servi par proxys) — visible, jamais repliée :
  // une source proxy ne doit pas être présentée comme la source officielle.
  // `dashed` (M87) : proxy / servi par proxys / curée manuellement → rendu badge en pointillé.
  nature?: { label: string; detail: string; dashed?: boolean } | null
}

// M33 — mode B (réhabilitation) : lecture de fiche, TOUJOURS Estimé, jamais persisté.
// M125 (boussole) — état PANNE d'un bloc de fiche : un builder back qui LÈVE renvoie
// `{ indisponible: true, raison: 'erreur technique' }` au lieu de null. À rendre EN CLAIR
// (« Donnée indisponible — erreur technique »), jamais en absence/« rien à signaler ».
export interface Indisponible { indisponible?: boolean; raison?: string }

export interface ModeB extends Indisponible {
  disponible: boolean
  motif?: string
  trop_petit?: boolean   // M59-P1 (Q4) : SHAB < 50 m² → thèse non pertinente, on le DIT
  shab_rehabilitable_m2?: number   // servi au niveau racine quand trop_petit (message)
  population_tier?: string
  etiquette?: string
  note_seuil?: string | null   // OUTIL-COMMUNES-FIX-9 LOT C (3) : phrase d'explication du seuil (3 au Bilan vs 8 à l'affichage)
  achat_max_eur?: number
  achat_max_libelle?: string   // M37 Lot 0.1 : formaté k€ côté serveur (point unique)
  negatif?: boolean
  message_negatif?: string | null
  surface_parcelle_m2?: number | null   // M59-P1 (Q1) : foncier, pour « hors valeur du terrain »
  // M59-P1 (Q1) : repère « terrain nu au prix du secteur » (Estimé, hors formule réhab) + drapeau
  // « valeur portée par le terrain » (le foncier vaut plus que ce que le bâti justifie).
  terrain_nu?: { valeur_eur: number; valeur_libelle: string; prix_m2: number; surface_m2: number
    // FIX-PRIX-ET-OPPORTUNITES (lot 1) — fourchette ±30 % + mention d'incertitude (backtest VT2).
    valeur_bas_eur?: number; valeur_haut_eur?: number; valeur_fourchette_libelle?: string; incertitude?: string
    // OUTIL-COMMUNES-FIX-8 — effectif (nb de ventes) servi à côté du prix de section (3-7 ventes), étiqueté « Estimé ».
    // FIX-9 LOT C (3) — effectif_unite : « ventes » (secteur) ou « sections » (repli communal).
    effectif?: number | null; effectif_unite?: string
    niveau: string; libelle: string; etiquette: string } | null
  porte_par_terrain?: boolean
  // M101 A2 : la PORTE du mode B — pourquoi cette parcelle est « bâtie », en français lisible
  // (phrase unique servie par compute_mode_b, calée sur la règle mesurée — jamais de jargon).
  porte?: string | null
  composantes?: {
    surface: { emprise_bati_m2: number; niveaux: number; niveaux_reels: boolean
      niveaux_etiquette: string; sdp_existante_m2: number; shab_rehabilitable_m2: number
      source_emprise: string; etiquette_emprise: string }
    prix_sortie: { prix_m2: number; niveau: string; libelle: string; etiquette: string; perimetre?: string; effectif?: number | null; effectif_unite?: string }
    travaux: { hypothese_m2: number; defaut_m2: number; bornes: [number, number]
      etiquette: string; libelle: string }
    frais_marge: { coef_ca: number; libelle: string; etiquette: string }
  }
  formule?: string
  avertissement?: string
  // M44 — sortie LOCATIVE, côte à côte avec la revente (jamais fusionnée). Loyer plafond Sourcé
  // ou marché Estimé ; prix d'achat max à rendement cible (Estimé, contient les travaux).
  sortie_locative?: {
    loyer: { m2_mois_effectif: number; plafond_brut_m2: number | null; coef_surface: number | null
      regime: string; mensuel_eur: number; annuel_eur: number; etiquette: string
      source: string | null; date: string | null }
    rendement_cible_pct: number; rendement_cible_etiquette: string
    etiquette: string; achat_max_eur: number; achat_max_libelle: string
    negatif: boolean; message_negatif: string | null; formule: string; mention_fiscale: string
  } | null
}

// M52 L4 — qualité par commune, DITE (mesure réelle gelée, audit RR fold 2025 OOS).
export interface QualiteCommune {
  commune: string; insee: string; rr_intra: number; rr_ile: number | null
  rr_ile_dit?: string | null   // M52-B : RR île DIT en ordre de grandeur (« ~6,7 ») — jamais la fausse précision
  echantillon: number; taux_base_pct: number | null; fragile: boolean; degradee: boolean
  libelle: string; source: string
}

// COCORICO-4 (lot M, temps 2) — marquage « voirie ou espace commun » servi par le back (parcel_voirie).
export interface VoirieMarquage {
  marquee: boolean
  regle: 'A' | 'B'
  badge: string            // « Voirie ou espace commun »
  motif: string            // « Parcelle de voirie ou d'espace commun »
  phrase_potentiel: string // ligne de la section Potentiel
  sdp_mention: string      // « voirie probable »
  mesures: { axe_m: number | null; imperm_pct: number | null; bati_pct: number | null; forme: number | null }
}

export interface Fiche {
  idu: string
  commune: string
  // SOURCES-MAJ-1 — si posé, la parcelle est sortie de la trame cadastrale : la fiche affiche un
  // bandeau « disparue — remplacée par […] » au lieu du contenu normal (jamais une erreur).
  cadastre_disparue?: {
    disparue_le: string | null
    message: string
    remplacee_par: { idu: string; commune: string | null; recouvrement: number | string | null }[]
  }
  // ── ANALYSE-1 — le verdict du NOUVEAU moteur (Score LABUSE + Signal de mutation, run candidat) ──
  // Servi tel quel : bande (BANDE_META), Signal de mutation (SIGNAL_META), contributions FR EN ENTIER,
  // cause d'incomplétude. null = parcelle absente du run candidat.
  analyse_labuse?: {
    bande: string | null; signal_niveau: string | null
    contributions: { sens: 'hausse' | 'baisse'; libelle: string }[] | null
    cause: string | null; cause_libelle?: string | null; non_calculable: boolean | null; sdp_residuelle_m2: number | null
  } | null
  adresse?: string | null   // M6 2a (§1.8) : meilleure adresse postale BAN — null si aucune
  // COCORICO-4 (lot M) — marquage « voirie ou espace commun » (parcel_voirie, lu à l'affichage).
  // null = non marquée. Les libellés (badge/motif/phrase) viennent du back (source unique).
  voirie?: VoirieMarquage | null
  secteur?: string | null   // GEOPF-3 : lieu-dit BD NYME le plus proche (rayon borné) — null si aucun
  proprietaire_moral: {
    denomination: string | null; siren: string | null; groupe_label: string | null
    // CHASSE-FIX-2 (C35) — propriétaire public (État/collectivité/commune/EPCI/établissement public) :
    // badge sur la fiche, même règle DGFiP (groupes 1-4/9) que la liste et le filtre.
    proprietaire_public?: boolean | null
    etat_societe?: {
      etats: { type: string; date: string | null; libelle: string; source: string; etiquette: string }[]
      libelle: string; note: string
    } | null
    // RETOURS-11F3 F11 — carte d'identité publique SIRENE (activité APE, siège, date de création, état actif)
    identite?: {
      ape: string | null; activite: string | null; siege: string | null; siege_commune: string | null
      date_creation: string | null; actif: boolean | null; annuaire_url: string; source: string
    } | null
    // Dirigeant aîné (personne physique) connu au RNE : nom + âge. null = inconnu → rien affiché.
    // CHASSE-INVARIANTS-FIX-1 Lot 6 (E-05) : age peut être null (date INPI aberrante) → « âge inconnu ».
    dirigeant?: { nom: string; age: number | null; fonction?: string | null } | null
    // CORRECTION-1 — propriétaire servi par le point unique `proprietaire_servi` : `denomination`/`siren`
    // = TOUJOURS le propriétaire (famille P/X/U/N/B/V). `est_proprietaire` : true (droit connu), false
    // (le fichier ne porte qu'un titulaire NON propriétaire — servi à part), null (droit non chargé).
    est_proprietaire?: boolean | null
    droit_code?: string | null; droit_label?: string | null
    titulaire_non_proprietaire?: { denomination: string | null; siren: string | null; droit_code: string | null; droit_label: string | null } | null
    libelle?: string | null
    role_titulaire?: string | null   // « Emphytéote : X » — le titulaire avec son VRAI rôle
    mention?: string | null          // « n'est pas le propriétaire — propriétaire non identifié … »
    autres_titulaires?: { denomination: string | null; siren: string | null; droit_code: string | null; droit_label: string | null }[]
    // CORRECTION-1 — note du runbook : propriétaire servi (millésime N) vs classement (photo N-1).
    note_classement?: NoteClassement | null
  } | null
  // L1 (KF-2) — historique du propriétaire PM par millésime + diff CONSTATÉ (hors scoring, PM only)
  proprietaire_historique?: {
    source: string; note: string; n_millesimes: number; n_changements: number; n_transitions?: number
    millesimes: { millesime: number; situation: string; siren: string | null; denomination: string | null; forme_juridique: string | null; groupe: string | null
      est_proprietaire?: boolean | null; role_titulaire?: string | null }[]
    // DONNEES-FIX-1 lot B — `non_identifiable` : transition non affirmable (SIREN pseudo « U… » /
    // absent d'un côté) → « propriétaire PM non identifiable », jamais un faux changement.
    changements: { de_millesime: number; a_millesime: number; siren_avant: string | null; denomination_avant: string | null; siren_apres: string | null; denomination_apres: string | null; non_identifiable?: boolean }[]
  } | null
  surface_m2: number | null
  // CONTENANCE-1 : surface de terrain (contenance|dessin) + provenance + dessin + garde-fou.
  surface_terrain_m2?: number | null
  surface_source?: 'cadastre' | 'plan' | null
  surface_dessin_m2?: number | null
  contenance_m2?: number | null
  surface_incertaine?: boolean          // contenance < moitié du dessin → « Analyse incomplète »
  surface_incertaine_libelle?: string | null
  statut?: Statut   // M48 (F4) : retiré du payload (matrice morte) — le tier vient de score_v2 ; repli legacy seulement
  mode_b?: ModeB
  q_score: number
  a_score: number
  completeness_score: number
  coords: [number, number]
  evenement: string | null
  evenement_detail: string | null
  lines: FicheLine[]
  flags: FicheLine[]
  score_v: ScoreV | null
  // correctif M5 : verdict d'en-tête piloté par le tier v2 quand un run existe ;
  // etage0 = exclusion dure du run SERVI (prime toujours sur le tier v2)
  score_v2: {
    tier: string; rang: number | null; mult_base: number | null; fraction?: string | null; percentile: number | null; copro: boolean
    hors_classement?: string | null   // M89 — copro : motif « hors univers de classement » (fiche)
    // M52 Lot 1 (présentation) : mot verbal + ⓘ + fréquence par tier + « pourquoi » (top5 traduites).
    verbal?: {
      mot?: string; cle?: string; info: string; reglette_pct?: number
      frequence?: { sur_100: number; base_sur_100: number; fenetre: string; sous_moyenne: boolean; source_dite: string }
    }
    pourquoi?: { feature: string; libelle: string; phrase?: string; signe?: string }[]
  } | null
  etage0: boolean
  parc_analysees?: number | null   // M52 L2 — théâtre « N parcelles analysées » (compte gelé du run)
  // M52 L3 — « Les données » : sources réellement utilisées sur cette fiche (0 nouvelle donnée).
  data_sources?: { nom: string; categorie: string | null; fournisseur: string | null; millesime: string | null; fiabilite: string | null }[]
  // M52 L4 — qualité par commune, DITE (mesure réelle gelée ; degradee = arme le rappel discret).
  qualite_commune?: QualiteCommune | null
  // M9 lot 1 : indice de confiance données (ICD) — méta d'affichage, CLOISONNÉE du score P.
  icd?: IcdBlock | null
  // M9 lot 2 : lien règlement PLU par zone (article/page ou document + repli GPU).
  reglement_plu?: ReglementPlu | null
  // KELFONCIER-FIX-1 (Lot A) — statut d'ouverture de la zone AU (§4 Urbanisme + cause §10).
  au_ouverture?: { classe: string; statut: string; zone_lib: string | null; motif: string | null; bloquant: boolean; source: string } | null
  // M32 §2 : fraîcheur GPU-vs-mairie du zonage (horizon = date mairie ; statut = écart exposé).
  plu_fraicheur?: {
    idurba: string | null; horizon: string | null
    statut: 'a_jour' | 'annule_partiel' | 'opposabilite_en_attente' | 'rnu'
    libelle: string; note?: string | null; cadence?: string
    // M40 : les 3 choses distinctes (jamais mélangées) + action.
    document_servi?: string | null; fait_foi?: string | null
    en_cours?: string | null; action?: string | null; fait_foi_ok?: boolean
  } | null
  // PLU-VEILLE-FIX-1 : bandeau PROPORTIONNEL (desync). niveau = fort | prescriptions | informations ;
  // avec_a_verifier = les parcelles de la commune passent « À vérifier » (pas pour informations).
  plu_modifie?: {
    date: string | null; niveau: 'fort' | 'prescriptions' | 'informations' | null
    ancien: string | null; nouveau: string | null
    couches: string[]; avec_a_verifier: boolean; message: string
  } | null
  // M41 : radar procédures PLU (stade + conséquences parcellaires servables ; jamais l'issue).
  radar_procedure?: {
    indisponible?: boolean; raison?: string   // M125 — état PANNE (≠ absence)
    commune?: string; confiance?: string
    // OUTIL-COMMUNES-FIX-14 LOT 5/6 — sursis_autorise (conseil) + recherche infructueuse datée, servis
    // au MÊME champ que le vérificateur et la carte commune (source unique = radar).
    synthese?: { etat: string; prochaine_etape?: string | null; servi_en_vigilance?: boolean;
      debat_padd_tenu?: string | null
      sursis_autorise?: { date: string; date_fr?: string | null; article?: string | null; base_legale?: string | null; source_url?: string | null } | null
      debat_recherche_le?: string | null } | null
    sursis?: { texte: string; base_legale: string } | null
    veille_au?: string | null
  } | null
  // M42 : « Sur cette parcelle » (historique permis + caducité) — contexte, 0 tier.
  // KELFONCIER-FIX-1 (Lot H) — établissements SIRENE rattachés à la parcelle par l'adresse BAN (§3 Bâti).
  etablissements?: {
    n: number; affiches: number; note: string; source: string
    liste: { siret: string; nom: string; nom_masque: boolean; naf: string | null; naf_label: string | null;
             tranche_effectif: string | null; actif: boolean; precision: string | null;
             regime_collectif: { type: string; libelle: string; source: string } | null }[]
  } | null
  historique_site?: {
    indisponible?: boolean; raison?: string   // M125 — état PANNE (≠ absence)
    titre: string; n_permis: number; source: string; honnetete: string
    // KELFONCIER-FIX-1 (Lot C) — type libellé (PA/DP/PC/PD) + état (annulé compris), source unique.
    permis: { permit_id: string; type: string | null; type_label?: string | null; date_autorisation: string | null; date_depot: string | null; etat_libelle?: string | null; annule?: boolean; note_incoherence?: string | null }[]
    // OUTIL-PERMIS-FIX-16 (LOT 1) — preuve servie au même endroit : n° du/des PC, date d'autorisation,
    // échéance estimée, base légale, réserve « sur les seules données Sitadel ».
    caducite?: { pc_annee?: number; caduc_depuis?: string | null; libelle_court?: string | null; detail?: string | null;
      pc_numeros?: string[]; base_legale?: string | null; date_autorisation?: string | null; echeance?: string | null;
      reserve?: string | null } | null
  } | null
  // M42 : « Autour, à moins de 100 m » (ventes DVF + permis, 36 mois) — contexte, 0 tier.
  voisinage_proche?: {
    indisponible?: boolean; raison?: string   // M125 — état PANNE (≠ absence)
    titre: string; rayon_m: number; fenetre_mois: number
    ventes_dvf: number; prix_median_eur: number | null; prix_note: string | null; permis: number
    source: string; honnetete: string
  } | null
  // M9 lot 4 : potentiel de transformation (fond de l'ancien outil Mutabilité).
  potentiel_transformation?: PotentielTransformation | null
  // CLASSEMENT-USAGE-1 : le « potentiel à bâtir » — information À PART (jamais le palier de vente),
  // servie partout de la même façon (une seule fonction de lecture back `potentiel_batir`).
  potentiel_a_batir?: PotentielABatir | null
  // M-VIA : indicateur de viabilisation (faisceau de preuves) + gestionnaires (contact admin).
  viabilisation?: Viabilisation | null
  // M88 : assainissement (ANC / tout-à-l'égout) — Sourcé / Sourcé secteur (taux INSEE) / Absent.
  anc?: AncStatut | null
  gestionnaires?: Gestionnaires | null
  // M75 : obligation APER (ombrières PV, grand parking > 1 500 m²) — tiroir Urbanisme, information.
  // `note` = libellé client (point de calcul unique = mêmes mots que les exports).
  aper?: { surface_m2: number; echeance: string | null; equipe: boolean; note: string; etat: string } | null
  // M19 : marché DVF de la parcelle (présent dans le payload) — typé pour la valeur fermée du
  // tiroir Marché (médiane €/m² structurée = donnée propre, ≠ nombre brut de la ligne dvf).
  dvf_parcelle?: DvfParcelle | null
  // M-RENOUV : segment Renouvellement (parcelle OCCUPÉE, potentiel de renouvellement urbain —
  // jamais « opportunité »). Le verdict d'en-tête reste « Écartée » ; badge + pourquoi seulement.
  renouvellement?: Renouvellement | null
  // M106 P3 — dispositifs fiscaux territoriaux (ZFANG / FRR ex-ZRR) : attribut de COMMUNE,
  // des ÉTATS sourcés + lien vers le texte — JAMAIS un chiffre fiscal (interdit du mandat).
  territoire_fiscal?: {
    commune?: string
    zfang?: { regime: 'standard' | 'renforce'; libelle: string; source_ref: string; lien: string }
    frr?: { classement: 'totalite' | 'partie' | 'hors'; libelle: string; source_ref: string; lien: string }
    avertissement?: string
    // M134 — les périmètres FINS qui touchent la parcelle (QPV dedans, ou bande TVA 500 m dérivée)
    perimetres?: { libelle: string; detail: string; source: string; derive: boolean }[]
    // RETOURS-11F3 F10 — dispositifs valables sur toute La Réunion (zonage B1, TVA DOM 8,5 / 2,1 LLS)
    dispositifs_dom?: { libelle: string; detail: string; source: string }[]
  } | null
  // DONNEES-1216 — voie nommée la plus proche (≤ 15 m), BD TOPO IGN. null si aucune.
  voie_desserte?: { nom: string; distance_m: number; source?: string } | null
  // M106 P4 — PROXIMITÉS (distance, jamais un booléen) : transport + ligne HT (contrainte).
  proximites?: {
    indisponible?: boolean; raison?: string   // M125 — état PANNE (≠ absence)
    arret?: { nom: string; reseau: string | null; distance_m: number }
    pole?: { nom: string; distance_m: number; statut: 'Sourcé' | 'Estimé'; source: string
      concordance: string | null; nb_lignes: number | null }
    telepherique?: { station: string; distance_m: number; licence: string }
    // M106-B P3 — axe structurant (BD TOPO importance 1-2) : libellé à DEUX FACES
    axe?: { nom: string; nature: string; distance_m: number; libelle: string; source: string }
    ligne_ht?: { distance_m: number; tension: string; libelle: string; source: string }
    // FICHE-COUCHES-2 lot 1 — moyenne tension (HTA, contrainte de proximité) et tracé de transport (desserte)
    ligne_mt?: { distance_m: number; tension: string; libelle: string; source: string }
    transport_ligne?: { nom: string; reseau: string | null; distance_m: number; libelle: string; source: string }
    // GEOPF-3 — poste de transformation le plus proche (BD TOPO) : signal de coût de raccordement.
    poste_transformation?: { nom: string; distance_m: number; libelle: string; source: string }
    // RETOURS-13 R5 — station TCSP en service la plus proche (drapeau 800 m, art. L151-36) : distance
    // + drapeau < 500 m (modulation possible du stationnement, à vérifier au PLU — jamais promis).
    tcsp?: { station: string; distance_m: number; sous_800m: boolean; libelle: string; source: string }
  } | null
  // RETOURS-7 Z5 — « À proximité » : équipements du quotidien nommés + distance (moteur BPE branché).
  proximites_equipements?: {
    indisponible?: boolean; raison?: string
    items?: { cat: string; nom: string; distance_m: number }[]
    source?: string
  } | null
  // MANDAT RNU : commune sans document local (flag général config/rnu_communes.yaml) —
  // étiquetage obligatoire, jamais une affirmation de constructibilité.
  rnu?: { libelle: string; detail: string; commune_nom: string | null; statut_detail: string | null; verifie_le: string | null; dans_pau: boolean | null; avertissement_pau: string } | null
  // M38 — activité de dépôt (Sitadel3 date_depot), informatif seul ; null hors couverture.
  // M125 — peut porter l'état PANNE `{ indisponible: true }` (≠ absence, ≠ null).
  depots?: {
    indisponible?: boolean; raison?: string
    fenetre_mois: number; source: string; sourcage: string; millesime: string | null
    libelle: string; granularite: string
    parcelle: { count: number; dernier: string | null } | null
    secteur: { count: number; dernier: string | null; maille?: string } | null
  } | null
  // M125-2 — copropriété(s) RNIC rattachées (cible bailleur/copro) ; [] hors couverture.
  coproprietes?: Copropriete[]
  // RADAR P3 (C3) — un bien du Radar en vente rattaché à cette parcelle (fait + statut + lien), hors scoring.
  radar_bien?: { bien_id: number; statut: string; rattachement_niveau: string; prix: number | null; type_bien: string | null; portail: string; url_sortante: string } | null
  // M125-2 — contexte socio-éco du secteur (Filosofi 200 m + parc social RPLS), hors scoring.
  marche_secteur?: MarcheSecteur | null
  // fiche-secteur — compte d'opportunités de la SECTION cadastrale (ex-carnet) : parcelles des tiers
  // « Priorité » (brulante) + « À suivre » (chaude) du run servi. Cliquable → carte sur la section.
  secteur_opportunites?: { section: string; n: number } | null
  // FICHE-1 lot 1 — « Le bien » : le bâtiment existant. null (ou disponible=false) → tiroir omis.
  le_bien?: LeBien | null
  // FICHE-1 lot 2 — DPE du bâtiment rattaché (rendu dans « Le bien »). null → « non déterminée ».
  dpe_connu?: {
    etiquette: string; etiquette_ges?: string | null; date?: string | null
    annee?: number | null; type_batiment?: string | null; n: number; source: string
  } | null
  // FICHE-1 lot 6 — annonces Radar rattachées à la parcelle (Marché et secteur). null → aucune.
  radar_annonces?: {
    n: number; dvf_date: string | null
    liste: {
      bien_id: number; date: string | null; prix_demande_eur: number | null
      type_bien: string | null; statut: string; en_cours: boolean
      portail: string | null; url_sortante: string | null
      ecart_demande_acte_pct: number | null
    }[]
  } | null
  // RECETTE-8 W2 — taxe d'aménagement : le TAUX communal de référence, jamais un montant sans
  // projet (elle se paie sur la SDP créée par un projet, chiffrée au Financier). null → commune inconnue.
  taxe_amenagement?: {
    projet_saisi: boolean; total_eur: number | null
    taux_communal_pct: number | null; taux_communal_source: string | null
    taux_communal_millesime?: string | null; taux_communal_perime?: boolean | null
    taux_communal_secteur_majore?: boolean | null   // TAXE-FIX-1 point 3
    taux_departemental_pct: number | null; taux_departemental_confirme: boolean
    taux_communal_manquant: boolean; message_taux_communal: string | null
    annee: string | number; source: string; url: string
  } | null
  // FICHE-1 lot 3 — aléas en détail (dérivés de la cascade servie, accord avec Pièges et risques).
  aleas?: {
    n: number
    n_hazards?: number   // NU-3-J#4 — familles d'aléas distinctes (compteur partagé fiche/Estimer/PDF)
    // COUVERTURE-24 lot 1 — familles d'aléas NON couvertes sur la commune (registre de couverture)
    non_verifie?: string[]
    non_verifie_phrase?: string
    liste: {
      nature: string; niveau: string | null; libelle: string; provenance_alea?: string | null
      part_pct: number | null; redhibitoire: boolean
      source: string | null; millesime: string | null
      ppr: { document: string; approbation: string | null }[] | null
    }[]
    // FRONT-CHIFFRES-2 (F01e) — synthèse du niveau de risque décidée au back (jamais au front).
    synthese?: 'redhibitoire' | 'fort' | null
  } | null
  // SOURCES-1 lot 1 — « Dispositifs et périmètres » du droit des sols (ER, EBC, DPU, PEB, SUP).
  // null → aucune couche ingérée (le front omet le bloc). Chaque absence est TYPÉE (jamais un zéro).
  // SOURCES-1 lot 5 — fibre Arcep (immeuble le plus proche, distance dite)
  fibre?: {
    phrase?: { courte: string; longue: string }   // FICHE-20-FIX-1 B9 — même phrase que le Dossier
    etat: 'servi' | 'aucun_immeuble'
    ftth?: boolean
    operateurs?: string[]
    distance_m?: number
    adresse?: string | null
    detail?: string
    millesime: string
  } | null
  dispositifs?: {
    // COCORICO-3 lot 2 — `numero` (attrs->txt) servi ; `objet_absent` déclenche le lien Annuaire PLU.
    er: { libelle: string; part_pct: number; numero?: string | null; objet_absent?: boolean }[] | null
    ebc: { libelle: string; part_pct: number }[] | null
    dpu: { etat: 'servi'; statut: 'simple' | 'renforce'; libelle?: string | null; base?: string | null }
       | { etat: 'hors' } | { etat: 'non_determinee'; detail: string }
    // COUVERTURE-24 lot 1 — l'absence d'ER/EBC ne vaut que si la commune a publié ses prescriptions
    prescriptions?: { etat: 'verifie' | 'non_verifie' | 'rnu'; detail: string | null }
    // COUVERTURE-24 lot 3 — ZAD, préemption ENS, Conservatoire du littoral, SAFER (chacun avec sa base)
    preemption_autres?: { type: string; libelle: string; nom: string | null; part_pct: number | null
                          detail: string | null; date: string | null
                          reserve?: string | null; etat?: 'servi' | 'non_verifie'; indisponible?: boolean }[] | null
    // SOURCES-2 lot 2 — procédure d'évolution du PLU en cours (Saint-Leu : révision,
    // enquête publique 01/09–09/10/2026), servie sur toutes les parcelles de la commune.
    plu_procedure?: { etat: string; detail: string; lien: string } | null
    peb: { zone: string; part_pct?: number; libelle?: string | null; detail?: string }
    sup: { categorie: string; libelle: string | null; part_pct: number }[] | null
    // EPF-1 — ligne « Foncier EPF » (cas A/B ; absente = cas C). A = propriété actuelle EPF ;
    // B = ancien portage (n'appartient plus à l'EPF). Propriété actuelle lue en direct (jamais copiée).
    epf?: {
      cas: 'A' | 'B'
      statut: string                        // « Propriété de l'EPF Réunion » | « Ancien portage EPF »
      source: string
      millesime?: string | null
      fiche_epf?: boolean                   // A : rattachée à une fiche 2021 ?
      mention?: string                      // A avec fiche : « fiche EPF de 2021 »
      fiche_source?: string                 // A avec fiche : source de la fiche EPF (acquisition…)
      fiche_millesime?: string              // A avec fiche : millésime de la fiche (2021)
      annee_acquisition?: number | null
      annee_retrocession?: number | null    // B
      destination?: string | null
      programme?: string | null
      repreneur?: string | null             // A : repreneur prévu
      avancement?: string | null
      proprietaire_actuel?: string | null   // B
      proprietaire_actuel_source?: string | null
      proprietaire_actuel_millesime?: string | null
    } | null
  } | null
  // SOURCES-1 lot 3 — « Sols » (SIS / CASIAS), producteur _sols_block. null = couche non ingérée.
  sols?: {
    sis: { nom: string | null; part_pct: number; identifiant_ssp: string | null; fiche_risque: string | null } | null
    sis_classe: 'dans' | 'hors'
    casias: { nom: string | null; subtype: string; statut: string | null; distance_m: number; sur_place: boolean; fiche_risque: string | null } | null
    casias_statut: 'sur_place' | 'proche_100m' | 'hors'
  } | null
  // SOURCES-1 lot 6 — historique cadastral OFFICIEL (filiation DFI, DGFiP)
  filiation?: {
    meres: { idu: string; nature: string | null; date: string | null }[] | null
    filles: { idu: string; nature: string | null; date: string | null }[] | null
    division_recente: boolean
    source: string
  } | null
  // SOURCES-1 lot 6 — le quartier INSEE (IRIS) de la parcelle (RP2022, maille dite)
  iris_quartier?: {
    iris: string
    nom: string | null
    millesime: string
    logements: number | null
    vacants: number | null
    menages: number | null
    habitants: number | null
    vacance_pct: number | null
    part_bati_avant_1990_pct: number | null
    taille_menages: number | null
    part_60_plus_pct: number | null
    part_65_plus_pct?: number | null
    part_locataires_pct: number | null
    part_hlm_pct: number | null
    source: string
  } | null
  // RECETTE-5 (V4) — les champs déjà SERVIS par le payload parcelle, typés pour l'en-tête à 8 tuiles.
  // `terrain` : pente du terrain (RGE ALTI) — tuile Pente. `prix_ancien` : prix du bâti ancien au m²
  // (marche_service, même chiffre que la synthèse et les documents) — tuile Bâti ancien.
  terrain?: { pente_moy_deg: number | null; pente_max_deg: number | null; flag_terrassement_lourd: boolean; pente_bande?: string | null } | null
  prix_ancien?: {
    type_prix: string | null; n: number | null; fiabilite?: string | null; commune_fallback?: boolean
    distribution?: { apres?: { median: number | null; n: number | null } | null } | null
  } | null
  marche_synthese?: string | null
  // RECETTE-5 (V4) — TFPB part communale (REI DGFiP), ajoutée au payload parcelle (même producteur
  // que la fiche commune). Tuile « Taxe foncière ». `perime` = fraîcheur > 1 an. null = non ingéré.
  fiscalite?: {
    tfpb_commune_pct: number | null; tfpb_epci_pct: number | null; teom_pct: number | null
    tfpnb_commune_pct?: number | null; tfpnb_epci_pct?: number | null
    // RETOUCHES-1 point 2 — ligne(s) canonique(s) « Taxe foncière (bâti/non bâti) — part communale … »,
    // producteur unique partagé par la fiche, le Dossier et le Copilote (jamais recomposée à l'écran).
    lignes?: { label: string; detail: string; ligne: string }[]
    millesime: string; maj_at?: string | null; perime?: boolean; source: string
  } | null
  // RETOUCHES-1 lot C (FICHE-3) — six blocs sourcés/millésimés, `disponible=false` = « sans objet ».
  cartofriches?: { disponible: boolean; friches: { nom: string | null; statut: string | null; type: string | null; etat: string | null; surface_m2: number | null }[]; source: string; millesime: string } | null
  loyers_oll?: { disponible: boolean; zone?: number; loyer_median_eur_m2?: number; par_type?: Record<string, number> | null; n_obs?: number | null; source: string; millesime: string } | null
  trafic_rn?: { disponible: boolean; route?: string; tmja?: number; poids_lourds?: number | null; distance_m?: number | null; rayon_m?: number; source: string; millesime: string | null } | null
  catnat?: { disponible: boolean; total: number; arretes: { peril: string | null; date_arrete: string | null; debut: string | null; fin: string | null }[]; source: string; millesime: string } | null
  pm_voisines?: { disponible: boolean; rayon_m: number; mois: number; acquereurs: { denomination: string | null; siren: string | null; date: string | null }[]; source: string; millesime: string } | null
  anciennete_detention?: { disponible: boolean; type?: string; denomination?: string | null; siren?: string | null; depuis_annee?: number; depuis_ans?: number; source: string; millesime: string | null } | null
  // SOURCES-FIX-1 (A1/A2/A3) — 3 contraintes de zonage servies à la parcelle (mêmes couches que la carte).
  enr_exclue_toiture?: { disponible: boolean; zones: { libelle: string | null; zonage: string | null; gestionnaire: string | null }[]; source: string; millesime: string } | null
  mesures_compensatoires?: { disponible: boolean; mesures: { type_mesure: string | null; projet: string | null; classe: string | null; date_decision: string | null }[]; source: string; millesime: string } | null
  scot?: { disponible: boolean; nom?: string | null; statut?: string | null; date_approbation?: string | null; source: string; millesime: string } | null
}

// FICHE-1 lot 1 — bloc « Le bien » (producteur bati.le_bien_block).
export interface LeBien {
  disponible: boolean
  code?: string | null
  occupation_label?: string | null
  emprise_batie_m2: number
  emprise_source: string
  cosia_detecte_m2?: number | null   // CoSIA « détecté non cartographié » (dit à part), sinon null
  nb_batiments: number | null
  hauteur_bati_m: number | null
  // RECETTE-9 T9 — faîtage/égout MESURÉS au LiDAR HD (sourcé) quand la parcelle a été ingérée.
  hauteur_faitage_m?: number | null
  hauteur_egout_m?: number | null
  hauteur_nature?: 'sourcé' | 'estimé' | null
  hauteur_survol?: string | null   // RECETTE-11 A3 — date de survol LiDAR HD
  hauteur_source?: string | null
  // DONNEES-FIX-1 lot A — hauteur BD TOPO déclarée (≈ égout) + les deux écarts. Le badge « sources
  // discordantes » compare l'ÉGOUT LiDAR à BD TOPO (même grandeur) ou signale un faîtage aberrant ;
  // `hauteur_discordance_motif` nomme lequel.
  hauteur_bdtopo_m?: number | null
  ecart_faitage_bdtopo_m?: number | null
  ecart_egout_bdtopo_m?: number | null
  hauteur_discordante?: boolean
  hauteur_discordance_motif?: string | null
  surface_libre_m2: number | null
  surface_parcelle_m2: number | null
  source_bati: string
  // toit LiDAR HD (cache seul) — null = non encore relevé ; sinon 3 états U5 (verdict).
  toit?: {
    verdict: string; libelle: string; libelle_court: string
    pente_mediane_deg: number | null; pans_orientation_deg: number[]
    part_pentue: number | null; confiance: number | null; seuil: number; statut: string; methode: string
  } | null
  // REPARATIONS-1 lot 4 — identifiants RNB des bâtiments de la parcelle (lien officiel).
  rnb?: { rnb_id: string; statut: string | null; lien: string }[]
  // FICHE-RANGEMENT-3 Lot 5 — adresses BAN PLUS (IGN) : lien adresse ↔ bâtiment sur la parcelle.
  adresses_bati?: { liens: number; adresses: number; batiments: number; source: string } | null
  // REPARATIONS-1 lot 5 — occupation du sol / artificialisation d'après OCS GE (donnée d'îlot).
  ocsge?: { part_artif_pct: number | null; cs_dominant: string | null; us_dominant: string | null
    millesime: string | null; source: string } | null
  // DONNEES-2 — couverture du sol CoSIA (20 cm), 3 parts, en complément d'OCS GE. null = hors couverture.
  cosia_couverture?: { part_impermeabilisee_pct: number | null; part_vegetalisee_boisee_pct: number | null
    part_sol_nu_pct: number | null; source: string; maille?: string; millesime?: string } | null
}

// M125-2 — copropriété immatriculée (RNIC) rattachée à la parcelle. Information, jamais un verdict.
export interface Copropriete {
  numero_immatriculation: string
  nom_usage: string | null
  adresse: string | null
  nb_lots_total: number | null
  nb_lots_habitation: number | null
  periode_construction: string | null
  syndic_type: string | null
  syndic_nom: string | null
  syndic_siret: string | null           // SOURCES-4 lot 1 — surfacé (colonne en base)
  rattachement: string | null
  nb_lots_stationnement: number | null  // SOURCES-4 lot 1 — raw ANAH
  nb_lots_hab_bur_com: string | null    // SOURCES-4 lot 1 — raw ANAH
  residence_service: string | null      // SOURCES-4 lot 1 — raw ANAH (oui/non)
  syndicat_cooperatif: string | null    // SOURCES-4 lot 1 — raw ANAH (oui/non)
}

// M125-2 — contexte socio-économique du secteur. Chaque sous-bloc porte SON millésime (daté).
export interface MarcheSecteur {
  filosofi_200m: {
    ind: number; men: number; men_pauv: number; men_prop: number
    nivvie_moyen_eur: number | null; taux_pauvrete_pct: number | null
    // FRONT-CHIFFRES-2 (F58) — part de propriétaires servie (100 × men_prop / men), plus recalculée au front.
    part_proprietaires_pct: number | null; millesime: string
  } | null
  rpls_commune: {
    nb_logements: number; construct_median: number | null; pct_qpv: number | null; millesime: string
  } | null
}

// ÉTUDE DE ZONE Z3 — le tiroir « Autour de cette parcelle ». Un seul moteur ; ici en mode fiche
// (isochrone auto depuis le centroïde). Le REVENU reste la valeur au centroïde servie par la fiche
// (source unique). Dégradé honnête si l'isochrone IGN est indisponible (`disponible=false`).
export interface ZonePopulation {
  inhabitee: boolean
  habitants?: number; menages?: number
  revenu_median_eur?: number | null; revenu_estime?: boolean; revenu_source?: string
  revenu_impute_n?: number | null; revenu_carreaux_n?: number | null; revenu_majorite_imputee?: boolean
  pct_moins_25?: number | null; taux_pauvrete_pct?: number | null
  n_carreaux?: number; millesime: string
}
export interface ZoneEquipement { domaine: string; nom: string; temps_min: number | null }
export interface ParcelleZone {
  disponible: boolean
  statut: string        // 'ign' | 'cache' | 'indisponible' | 'polygone'
  mode: 'pied' | 'voiture'
  minutes: number
  hors_trafic: boolean
  renvoi: string
  note: string
  detail?: string       // présent si disponible=false (échec nommé)
  geom?: { type: 'Polygon' | 'MultiPolygon'; coordinates: number[][][] | number[][][][] }
  population?: ZonePopulation
  equipements?: ZoneEquipement[]
}

// ÉTUDE DE ZONE Z4 — l'outil de chalandise. Faits sourcés, aucune prévision de CA.
export interface NafOption { code: string; label: string }
export interface NafFamille { section: string; nom: string; activites: NafOption[] }
export interface ZoneConcurrent { siret: string; naf: string; nom: string; diffusible: boolean; lon: number; lat: number; temps_min: number | null; annee_creation: number | null; date_maj: string | null; maj_ancienne?: boolean }
// F3 (OUTILS-4) — toutes les entreprises de la zone, groupées par famille d'activité (section NAF).
export interface ZoneEntreprise { siret: string; naf: string; naf_label: string | null; nom: string; diffusible: boolean; lon: number; lat: number; annee_creation: number | null; date_maj: string | null }
export interface ZoneFamille { section: string; nom: string; n: number; etablissements: ZoneEntreprise[]; charges: number }
export interface ZoneEntreprises { total: number; familles: ZoneFamille[]; n_charges: number; cap_carte: number; millesime: string | null }
export interface ZoneGenerateur { label: string; source: string }
// OUTILS-P0-2 (P3) — le prix médian du bâti décrit le CERCLE dessiné (effectif + période portés) ;
// `prix_secteur_fiche` = prix du secteur de la fiche (autre périmètre, rayon réel), servi à part.
// `annonces_actives` : null quand la source Radar n'est pas ingérée → l'écran affiche « — », jamais 0.
export interface ZoneMarche {
  ventes_12m: number
  prix_m2_median_bati: number | null
  prix_m2_median_n?: number | null
  prix_m2_median_fenetre_mois?: number | null   // OUTILS-P0-2 : fenêtre DEMANDÉE (36 mois), pas les dates extrêmes
  prix_m2_median_periode?: [string, string] | null
  // OUTILS-P0-2 (recette) — le secteur de la fiche DIT ce qu'il mesure : type (maison/appartement/mixte)
  // + fenêtre réelle (années du segment, jamais un « 24 mois » inventé) + rayon réel + effectif.
  prix_secteur_fiche?: { median: number; n: number | null; radius_m: number | null; commune_fallback: boolean; type_prix?: string | null; periode?: [number, number] | null } | null
  annonces_actives: number | null
  permis_36m: number
}
export type ZoneCouverture = 'servie' | 'non_couverte' | 'erreur'
// DESTINATIONS-1 (X4.1) — verdict de la sous-destination choisie sur une zone PLU recouverte.
// La `phrase` est SERVIE par le backend (même moteur que fiche/Copilote) — jamais reformulée au front.
export type DestinationEtat = 'autorise' | 'sous_condition' | 'interdit' | 'en_cours_de_calibration'
export interface DestinationCdac { seuil_m2: number; mention: string; source: string }
export interface DestinationZoneVerdict {
  zone: string | null; commune: string | null; part_pct: number | null
  etat: DestinationEtat
  statut?: string | null; condition?: string | null; seuil_m2?: number | null; seuil_type?: string | null
  article?: string | null; page_pdf?: number | null; millesime?: string | null
  etat_calibration?: string | null; cdac?: DestinationCdac | null; phrase: string
}
export interface EtudeZoneDestinations {
  sous_destination?: string; libelle?: string
  zones?: DestinationZoneVerdict[]
  referentiel?: string; cdac_regle?: string
  erreur?: string   // sous-destination inconnue (garde backend)
}
// Référentiel R151-27/28 servi pour le sélecteur d'activité (Étude de zone · Faisabilité).
export interface DestinationRef { slug: string; libelle: string }
export interface SousDestinationRef { slug: string; destination: string; libelle: string }
export interface DestinationsReferentiel {
  destinations: DestinationRef[]; sous_destinations: SousDestinationRef[]; source: string
}
// ETUDE-ZONE-2 Lot B — enrichissements par section (faits sourcés et datés, jamais une projection).
export interface ZoneAgeStructure {
  n_iris: number; pop_iris: number
  // RETOUCHES-1129 (C, n° 53) — une tranche absente du recensement chargé : n et pct à null (jamais 0 %) ;
  // `partielle` = connue sur une partie seulement des IRIS ; `complete`/`note` le disent.
  tranches: { label: string; n: number | null; pct: number | null; partielle?: boolean }[]
  complete?: boolean; note?: string | null
  millesime: string; evolution_indisponible?: string
}
export interface ZonePrixType { type: string; label: string; base: string; n: number; median_eur_m2: number | null; periode: [string, string] | null }
export interface ZonePermisType { type: string; label: string; n: number; detail: string | null }
export interface ZoneProprietairePM { siren: string; denomination: string | null; n_parcelles: number; surface_m2: number }
export interface ZoneRisques {
  ppr: { niveau: string; label: string; pct: number }[]
  aleas: { risque: string; label: string; niveau: string; pct: number }[]
  source: string
}
export interface ZoneAssainissement { couvert: boolean; collectif_pct?: number; anc_pct?: number; millesime?: string }
export interface ZoneEspaces { items: { kind: string; label: string; pct: number }[]; source?: string }
export interface ZoneBpe { domaines: { domaine: string; label: string; n: number; liste: { nom: string | null; type: string }[]; proches: { nom: string; temps_min: number | null }[] }[]; millesime: string }
export interface ZoneAcquisitionsPM {
  acquereurs: { siren: string; denomination: string | null; n_parcelles: number }[]
  n_parcelles: number; millesime_courant?: number; millesime_precedent?: number; source?: string
}
export interface ZoneCommuneContexte { commune: string; insee: string; echelle: string; loyer_median_eur_m2: number | null; millesime?: string;
  // KELFONCIER-FIX-1 (Lot F) — dispositif de commune (PVD / ACV / ORT), à l'échelle de la commune.
  dispositif_ort?: { libelle: string; ort_signee: boolean; date_signature: string | null; source: string } | null }
export interface ZoneFibre { immeubles: number; ftth: number; pct_ftth: number; source: string }
export interface EtudeZoneResult {
  statut: string
  zone_disponible: boolean
  detail?: string
  minutes: number
  mode: 'pied' | 'voiture'
  entree?: 'point' | 'polygone' | 'rayon'   // RETOURS-15 B9 — ampleur par rayon (défaut)
  rayon_km?: number | null
  surface_ha?: number | null
  adresse?: string | null
  geom?: { type: 'Polygon' | 'MultiPolygon'; coordinates: number[][][] | number[][][][] }
  bandes?: { minutes: number; geom: { type: 'Polygon' | 'MultiPolygon'; coordinates: number[][][] | number[][][][] } }[]
  origine?: { lon: number; lat: number }
  naf_label?: string | null
  population?: ZonePopulation
  emplois?: { postes_min: number; postes_max: number; postes_max_ouvert: boolean; n_etablissements: number; n_avec_tranche: number; n_sans_tranche: number; libelle: string }
  emplois_couverture?: ZoneCouverture
  equipements?: ZoneEquipement[]
  generateurs_flux?: ZoneGenerateur[]
  marche?: ZoneMarche
  concurrents?: { n: number; naf: string; naf_label?: string | null; seuil_fraicheur_mois?: number; items: ZoneConcurrent[]; couverture?: ZoneCouverture; millesime?: string }
  zone_demain?: { logements_autorises_36m: number | null; permis_36m: number | null; au_zones_n: number | null; au_zones_ha: number | null; source: string }
  contraintes_plu?: { zones: { zone: string; part_pct: number; commune: string | null; document: string | null }[]; cdac_vigilance?: string; note?: string }
  trafic?: { couverte: boolean; axes: { route: string; tmja: number; annee: number }[]; libelle?: string; vide?: boolean }
  // DESTINATIONS-1 (X4.1) — présent quand `sous_destination` a été envoyée : verdict par zone PLU recouverte.
  destinations?: EtudeZoneDestinations | null
  habitants_par_concurrent?: number | null
  // ETUDE-ZONE-2 Lot B — enrichissements par section
  age?: ZoneAgeStructure | null
  prix_par_type?: { types: ZonePrixType[]; seuil: number; millesime: string }
  permis_par_type?: { types: ZonePermisType[]; note?: string; millesime: string }
  proprietaires_pm?: { proprietaires: ZoneProprietairePM[]; millesime: string }
  risques?: ZoneRisques
  assainissement?: ZoneAssainissement
  espaces_zonages?: ZoneEspaces
  bpe?: ZoneBpe
  acquisitions_pm?: ZoneAcquisitionsPM
  commune_contexte?: ZoneCommuneContexte | null
  fibre?: ZoneFibre
  note?: string
}

export interface Renouvellement {
  libelle: string
  // M47 : étiquette source · millésime (run servi + date de matérialisation).
  source: string
  run_label: string
  maj: string | null
  renouv_score: number
  rang_segment: number
  total_segment: number
  rang_commune: number
  total_commune: number
  code_bati_origine: string
  zone_plu: string | null
  sdp_residuelle_m2: number | null
  // RETOURS-11F M9 — capacité NETTE des contraintes (données servies du run).
  // OUTILS-FIX-1 C1 — surélévation retirée du segment (batch débranché) ; vivante dans la Faisabilité.
  sdp_nette_m2: number | null
  contrainte_pct: number | null
  surface_m2: number | null
  composantes: { cle: string; points: number; max: number; libelle: string }[]
}

export interface DvfSecteur {
  type_bien: string
  n_ventes: number | null
  mediane_valeur: number | null
  mediane_prix_m2: number | null
  fenetre?: string | null
  perimetre?: string | null   // COHERENCE-FIX-2 : périmètre servi par le back (« section cadastrale »)
}
export interface DvfParcelle {
  derniere_mutation?: unknown
  secteur?: DvfSecteur[] | null
  // FRONT-CHIFFRES-2 (F46) — valeur estimée au prix du secteur (contenance × médiane terrain), servie
  // par le back (le front ne multiplie plus). null si pas de médiane terrain ou pas de surface.
  valeur_terrain_secteur_eur?: number | null
  // M101 B2 : le NEUF que l'acte déclare (VEFA), grain commune, profil dvf_profils.yaml —
  // sous le seuil, insuffisant_libelle est servi À LA PLACE de la médiane (état normal, dit).
  neuf_vefa?: { grandeur: string; grain: string; fenetre_ans: number; n: number
    seuil_effectif: number; effectif_suffisant: boolean
    mediane_prix_m2_bati: number | null; insuffisant_libelle: string | null
    reserve: string } | null
}

export interface IcdBlock {
  score: number
  bande: 'haute' | 'partielle' | 'faible' | 'inconnu'
  libelle: string
  detail: Record<string, boolean>
  manquants: string[]
  cloisonnement: string
}

// PLU-EXCEPTIONS-1 — une exception au règlement, servie AVEC sa règle (id `<cle>.exception`).
// `texte` = verbatim du règlement (jamais reformulé) ; `porte` = à quoi elle s'applique.
export interface PluException {
  id?: string
  texte: string
  article: string | null
  page_pdf: number | null
  porte: string | null
  modifie_calcul?: boolean
}

export interface ReglementZone {
  zone: string
  calibree: boolean
  document: string | null
  url: string | null
  url_document?: string | null
  approbation?: string | null
  edition?: string | null
  idurba?: string | null
  // COUCHES-1 lot 3 (item 12 / B4) — part de la SURFACE de la parcelle couverte par cette zone
  // (0-1). Sert l'affichage « à cheval » : quand plusieurs zones, on montre leurs surfaces réelles
  // au lieu de la seule zone dominante (le backend `_reglement_plu_block` la renvoyait déjà).
  part?: number | null
  articles: { regle: string; reference: string; page_imprimee: number | null; url: string | null }[]
  // RETOURS-11F3 F4 — les règles clés de la zone AVEC leurs valeurs (hauteur, emprise, reculs,
  // pleine terre, stationnement). etat : chiffre | texte | absent (« non réglementé ») | a_verifier.
  // PLU-EXCEPTIONS-1 — exception au règlement d'une règle (cf. PluException plus bas).
  regles_valeurs?: { cle: string; libelle: string; valeur: string | null; etat: string; reference: string | null; url: string | null
    // PLU-EXCEPTIONS-1 — exceptions au règlement de la règle (texte verbatim + article + page + porte).
    exceptions?: PluException[]
    // OUTIL-PLU-FIX-10 (LOT 4) — conditions du tableau de stationnement (logement social, part publique,
    // lotissement individuel…) non réductibles à un nombre, servies sur la fiche sous le barème.
    conditions?: { texte: string }[] }[]
  annuaire?: { insee: string | null; zone: string | null } | null   // M51 — deep-link outil O13
  note: string | null
  // PLU-FIX-1 (D1) — hauteur non déterminée pour la parcelle (secteur non cartographié) : la note dit la
  // fourchette du règlement (ou « hauteur à vérifier au règlement ») et « capacité non calculée ».
  hauteur_a_verifier?: boolean | null
  // DESTINATIONS-1 (X4.2) — ligne « Destinations » de la zone : résumé + dépliable 23 sous-destinations
  // sourcées. Commune non calibrée / zone non lue → `phrase` seule (jamais un vide).
  destinations?: FicheZoneDestinations | null
}
// DESTINATIONS-1 (X4.2) — résumé destinations d'une zone (zone_resume backend).
export interface FicheDestinationLigne {
  sous_destination: string; libelle: string
  statut?: string | null; statut_effectif?: string | null; condition?: string | null
  seuil_m2?: number | null; seuil_type?: string | null; article?: string | null
  page_pdf?: number | null; cdac?: DestinationCdac | null; phrase: string
}
export interface FicheZoneDestinations {
  etat_calibration: string
  zone?: string | null; millesime?: string | null; document?: string | null; url?: string | null
  autorisees?: string[]; interdites?: string[]; sous_conditions?: string[]
  seuil_commerce_m2?: number | null; seuil_commerce_type?: string | null
  commerce_cdac?: DestinationCdac | null
  lignes?: FicheDestinationLigne[]; referentiel?: string
  phrase?: string   // non calibrée / zone non lue — affichée telle quelle
}
// FICHE-FIX-2 P4 / PLU-CALIBRAGE-9 — clause de mixité sociale (LLS) de la zone dominante, servie par
// _reglement_plu_block. Seuil en m² de SDP (seuil_m2, forme majoritaire 974) OU en logements.
export interface MixiteRegle {
  seuil_m2?: number | null
  seuil_logements?: number | null
  quota_pct?: number | null
  quota_base?: string | null
  produits?: string[] | null
  seuil_type?: string | null
  portee?: string | null
  article?: string | null
  page_pdf?: number | null
  citation?: string | null
  statut?: string | null   // 'valide' → branchée ; 'propose'/absente → non modélisée
}
// FRONT-CHIFFRES-2 (F01a) — `zone_famille` (U/AU/A/N) et `constructible_neuf` viennent de la CASCADE
// (moteur zone_servie, même valeur que le Pré-dossier et la garde SDP résiduelle) : le front lit le
// verdict de constructibilité au lieu de le dériver par regex sur le libellé de zone.
export interface ReglementPlu extends Indisponible { zones: ReglementZone[]; disclaimer: string; mixite?: MixiteRegle | null; zone_famille?: string | null; constructible_neuf?: boolean | null; a_cheval?: boolean | null }

// CLASSEMENT-USAGE-1 — le « potentiel à bâtir » servi par le back (faisabilite/potentiel_batir).
export interface PotentielABatir {
  sdp_restante_m2: number | null
  zone_ouverte: boolean | null
  zone_fam: string | null
  zone_lib: string | null
  constructible: boolean | null
  rien_a_batir: boolean | null
  motif: string | null
  libelle: string
  // EXPORTS-FIX-4 (F4) — parcelle NON BÂTIE : le plancher mis en avant par les documents (surface à retenir).
  plancher_a_retenir?: { valeur_m2: number; phrase?: string | null; source?: string | null } | null
}

export interface PotentielTransformation extends Indisponible {
  niveau: 'fort' | 'modere' | 'faible' | 'nul' | 'indetermine' | 'differe' | 'exclu' | 'ppr_partiel'
  libelle: string
  // CHASSE-CALCULS-FIX-1 Lot 3 (E-B1) — surface (contenance) QU'A UTILISÉE le run pour la SDP, la
  // surface cadastrale actuelle, et une note datée si elles divergent (jamais de ratio vif/gelé muet).
  surface_calcul_m2?: number | null
  surface_actuelle_m2?: number | null
  surface_calcul_note?: string | null
  // CHASSE-CALCULS-FIX-1 Lot 5 (E-B3) — chiffres du moteur de secours (gabarit indisponible) :
  // mention « estimation simplifiée » ; aucun intermédiaire impossible (> 100 %) n'est servi.
  estimation_simplifiee?: boolean
  estimation_simplifiee_note?: string | null
  // CHASSE-FIX-2 (D03/D04) — cause STRUCTURÉE de non-retenue (terrain_exigu, redhibitoire,
  // zone_non_constructible:…) + raison fine du terrain exigu. `libelle` ci-dessus la NOMME ;
  // null = parcelle calculée (potentiel disponible). Servi aussi en liste/Dossier/Copilote.
  cause?: string | null
  exigu_raison?: string | null
  // PPR-PARTIEL-FIX-1 (étape B) — une parcelle partiellement rouge servie 0 par prudence garde du
  // foncier HORS zone rouge. {hors_rouge_m2, pct} (foncier BRUT, reculs non appliqués, PAS une SDP)
  // ou null. Alimente le badge « à étudier » (fiche/tuile SDP/tiroir Potentiel). Jamais en listing/carte.
  hors_ppr_rouge?: { hors_rouge_m2: number; pct: number } | null
  // PLU-EXCEPTIONS-1 — exceptions du règlement qui POURRAIENT changer le calcul (à vérifier). Ne
  // sont PAS appliquées ; renvoient vers §Urbanisme.
  exceptions_calcul?: { regle: string; porte: string | null; article: string | null; page_pdf: number | null }[]
  // PLU-CALIBRAGE-5 — exceptions du règlement NON modélisées que cette parcelle PORTE : la capacité
  // reste « Estimé » et la fiche l'affiche sous la capacité, avec le texte verbatim (jamais approximé).
  regles_non_modelisees?: { regle: string; porte: string | null; article: string | null; page_pdf: number | null; texte: string | null }[]
  pct_consomme: number | null
  pct_residuel: number | null
  sdp_residuelle_m2: number | null
  // SDP-UNIQUE-1 (E-007) — provenance de la hauteur du bâti DÉDUIT pour la SDP restante :
  // 'lidar'/'bdtopo' (mesurée) ou 'sans' (supposée R+1). `hauteur_bati_supposee` n'est vrai que
  // lorsqu'un bâti est réellement retranché → le client sait quand la SDP restante est à confirmer.
  hauteur_bati_source?: string | null
  hauteur_bati_supposee?: boolean | null
  hauteur_bati_supposee_note?: string | null
  // FICHE-ORFEVRERIE-1 (Lot A, pt 7) — la chaîne lisible du calcul (comment on arrive à N m²) +
  // l'étape qui limite. Présent seulement quand elle retombe sur la SDP servie (sinon null).
  calcul?: {
    surface_m2: number | null
    emprise_constructible_m2: number | null
    niveaux_max: number | null
    sdp_max_m2: number | null
    emprise_batie_m2: number | null
    niveaux_existants: number | null
    sdp_existante_m2: number | null
    sdp_residuelle_m2: number | null
    etape_limitante: string | null
  } | null
  sous_densite: boolean | null
  capacite_estimee: boolean | null
  surelevation_possible: boolean | null
  hauteur_bati_m: number | null
  hauteur_max_m: number | null
  hauteur_marge_m: number | null
  // RECETTE-10 T1 — la hauteur qui mord (« égout »/« faîtage ») quand le LiDAR a mesuré les deux.
  hauteur_contrainte?: string | null
  // FICHE-ORFEVRERIE-1 (Lot A, pt 4) — la règle qui mord, chiffrée (ex. 7 m à l'égout) + sa base.
  hauteur_regle_m?: number | null
  hauteur_base?: string | null
  // RECETTE-11 A3 — date de survol LiDAR HD, servie avec la mesure.
  hauteur_survol?: string | null
  hauteur_nature?: string | null
  // RECETTE-11 A4 — permis autorisé après le survol : mesure possiblement dépassée.
  hauteur_permis_posterieur?: string | null
  // DONNEES-FIX-1 lot A — la marge bornée par une mesure LiDAR discordante de BD TOPO (égout ↔ BD
  // TOPO, même grandeur, ou faîtage aberrant) hérite du doute. Même règle que la fiche §Bâti.
  hauteur_faitage_lidar_m?: number | null
  hauteur_egout_lidar_m?: number | null
  hauteur_bdtopo_m?: number | null
  ecart_egout_bdtopo_m?: number | null
  hauteur_discordante?: boolean
  hauteur_discordance_motif?: string | null
  confiance: string | null
  source: string
  note: string
}

export interface ViaContribution { libelle: string; points: number; detail: string; signe: '+' | '−' | '·' }
// M86-B — état ANC servi (point de calcul unique côté back). M95 : 3 ÉCHELLES de Sourcé (parcelle /
// secteur / commune), + Absent — l'échelle est DITE, jamais confondue.
export interface AncStatut {
  // M88 : plus d'« estime » (proba_anc retiré) — « source_secteur » = taux INSEE brut du secteur.
  // M95 : « source_commune » = commune classée intégralement en ANC (Office de l'eau).
  statut: 'source' | 'source_secteur' | 'source_commune' | 'absent'
  libelle: string
  phrase: string
  anc?: boolean            // pour Sourcé : true = ANC, false = collectif
  commune?: string | null
  source?: string
  maille?: string          // « secteur IRIS « … » » | « commune de … » (maille DITE à l'écran)
  maille_type?: string     // 'iris' | 'commune'
  millesime?: string       // 'RP2022' (millésime DIT à l'écran)
  taux_non_racc?: number   // % de logements non raccordés du secteur (fait, jamais un verdict)
  methode?: string
  couverture?: { communes_avec_zonage: number; communes_total: number }
}

export interface Viabilisation {
  score: number
  band: 'confirmee' | 'probable' | 'incertaine' | 'lourde'
  libelle: string
  // FRONT-CHIFFRES-2 (F23) — mot court + ton du badge servis (le front ne mappe plus band→DA).
  mot?: string; ton?: 'vert' | 'ambre' | 'neutre'
  contributions: ViaContribution[]
  cout_raccordement: { niveau: string; assainissement: string; disclaimer: string }
  disclaimer: string
  elec_pv?: { statut: string; note: string; source?: string; disclaimer: string } | null
  // M75 — gisement solaire PVGIS (INFORMATION seule) : le libellé client `note` est le point de
  // calcul unique (fiche + exports au mot près). `prod_kwh_kwc` sourcé PVGIS, jamais de score /100.
  solaire?: { prod_kwh_kwc: number; qualite: string; ombrage: boolean; note: string; etat: string } | null
}
export interface GestOperateur { operateur: string; type?: string; confidence?: 'high' | 'med' | 'low' }
export interface Gestionnaires extends Indisponible {
  commune: string
  a_jour_au: string | null
  epci: { code: string | null; nom: string | null; contact: string | null }
  eau: GestOperateur | null
  assainissement: GestOperateur | null
  spanc: string | null
  electricite: { gestionnaire: string; detail?: string; raccordement?: string } | null
  note: string | null
  disclaimer: string | null
}

export interface ReferencePermis {
  id: string
  nature?: string
}

/** CORRECTION-1 — note « propriétaires 2026 ; classement sur la photo 2025 » (runbook BASCULE-PROD),
 *  servie par `proprietaire_servi.note_millesimes_classement` ; null quand le classement est recalculé. */
export interface NoteClassement {
  texte: string
  proprietaires_millesime: number
  classement_millesime: number
  run: string
}
