// Registre des modules outils — « filtres savants ».
// M82 #DA (M61) : le mauve est RÉSERVÉ à l'IA. La couleur des outils passe au VERT (--mint) : l'action,
// pas l'IA. Les noms d'export restent (VIOLET/VIOLET_DIM = ~120 usages) mais pointent le vert — point
// unique de bascule. Ce constant est outils-only (page Outils + un bloc fiche non-IA) ; le Copilote,
// lui, garde le mauve (classes Tailwind cp-violet, indépendantes de ce token).
import { TOKENS } from '../../lib/tokens'

export const VIOLET = TOKENS.mint
export const VIOLET_DIM = TOKENS.vizGreenDeep

// Les codes M01…M22 restent EN INTERNE (`num`, logs/URL/QA), jamais affichés. Chaque outil porte un
// titre clair + une phrase de bénéfice, un GROUPE d'intention et un flag `phare`.
// M82 (tri validé Vic) — CINQ groupes dans l'ordre du geste client : Trouver · Instruire · Agir ·
// Comprendre le marché · Suivre le temps. « Trouver » = partir sans cible (repérage parcellaire) ;
// « Instruire » = jauger CE terrain / ce projet ; « Agir » = préparer et lancer l'approche ;
// « Comprendre le marché » = lectures de territoire (prix, rythmes, prospective) ; « Suivre le temps » =
// évolution et veille. (Matching promoteurs retiré en M82.)

export type OutilGroup = 'trouver' | 'instruire' | 'agir' | 'marche' | 'temps'

export interface ModuleDef {
  key: string
  num: string          // code interne (M01…M22) — jamais affiché, gardé pour logs/URL/QA
  label: string
  desc: string         // bénéfice, orienté « pourquoi je paie »
  group: OutilGroup
  phare?: boolean      // outil à forte valeur → mis en avant
  hidden?: boolean     // clé RÉSOLVANTE (en-tête + composant) mais PAS de carte au menu — pour une clé
                       // ALIASÉE vers un outil fusionné (ex. M23 calculette → « Étudier un bien »),
                       // qu'une porte/deep-link/copilote ouvre sans jamais 404, sans doublonner la carte.
  descSmall?: boolean  // RETOURS-7 Z3 — la desc dépasse la largeur du panneau même en nowrap : on réduit
                       // la police d'un point (10,5 → 9,5 px) plutôt que d'ellipser. Mesuré, pas deviné.
}

//: les 5 intentions, dans l'ordre du geste (affichage). menu-sous-titres — les sous-titres (hint) sont
//: retirés du menu : seuls les TITRES de groupe restent. (Le groupe « trouver » est VIDE après les
//: retraits de la semaine — Rail.tsx ne rend pas un groupe sans outil, il n'apparaît donc pas.)
export const GROUPS: { key: OutilGroup; label: string }[] = [
  { key: 'trouver', label: 'Trouver' },
  { key: 'instruire', label: 'Instruire' },
  { key: 'agir', label: 'Agir' },
  { key: 'marche', label: 'Comprendre le marché' },
  { key: 'temps', label: 'Suivre le temps' },
]

export const MODULES: ModuleDef[] = [
  // RECETTE-1 R18 (Vic 08/09/2026) — MENU PLAT dont l'ORDRE EST FIXÉ par le mandat. Rail rend
  // `MODULES.filter((m) => !m.hidden)` dans CET ordre, gabarit unique :
  //   1 PLU · 2 Permis · 3 Communes · 4 Scan patrimoine · 5 Assemblage · 6 Comparer des parcelles ·
  //   7 Pièges et risques · 8 Étude de zone · 9 Remonter le temps · 10 Gabarit réglementaire ·
  //   11 Taxe d'aménagement · 12 Prospection solaire · 13 Blocs fonciers · 14 Successions à venir ·
  //   15 Courrier propriétaire.
  // IMPLANTATION-4 (LOT A) — « Étude de faisabilité » (clé `programme`) a QUITTÉ le menu : elle vit
  // désormais dans Docs (9e carte + overlay plein écran). L'entrée reste au registre en `hidden: true`
  // (clé valide pour COMPONENTS, la garde clic-carte de MapView et la rétro-compat des liens
  // #m=programme redirigés par App.tsx vers l'overlay) — mais SANS carte au Rail. Le compte de tuiles
  // passe de 16 à 15 (le « verrou du nombre d'outils » : il est DYNAMIQUE, cf. Rail `…!m.hidden).length`).
  // Les champs `group`/`phare` RESTENT en donnée (internes, inertes à l'affichage) ; les clés `hidden`
  // sont des ALIAS sans carte, placées près de l'outil qui les résout (ordre sans effet sur le menu).

  // 1. PLU — M137-P/Q : Annuaire PLU (O13) + « Procédure & changement » unifiés (hub Plu.tsx, 2 voies).
  // MINI-CORRECTIONS-2 (pt 10) — sous-titres réécrits en UNE ligne, sans « … ». OUTIL-PLU-FIX-1 (LOT 6)
  // valide cette phrase : honnête (plus de « chaque zone » qui surpromettait une couverture exhaustive).
  { key: 'plu', num: 'O13', group: 'instruire', phare: true,
    label: 'PLU', desc: 'Le règlement d\'urbanisme de chaque commune.' },

  // 2. Permis — §3 : Radar permis (M03) + « au point mort » (M04, devenu un filtre ; clé promesses aliasée).
  // OUTIL-PERMIS-FIX-1 (LOT 6) — formule EXACTE : on compte des AUTORISATIONS Sitadel, pas des chantiers
  // observés (« Qui construit quoi » laissait croire que l'exécution avait été constatée).
  { key: 'permis', num: 'M03', group: 'marche',
    label: 'Permis', desc: 'Les autorisations d\'urbanisme (Sitadel) : récentes, dormantes, achevées — par commune et parcelle.' },
  { key: 'promesses', num: 'M04', group: 'marche', hidden: true,
    label: 'Permis', desc: 'Les « dormants » (PC accordés jamais réalisés) sont un filtre de l’outil Permis' },

  // 3. Commune — M137-Z : « Communes » (Marché · Comparateur · Vélocité · Rareté) ; onglet Évolution =
  // Baromètre (M18 aliasé). Entrée = table des 24 communes, clic → fiche commune.
  { key: 'communes', num: 'O6', group: 'marche', phare: true,
    label: 'Communes', desc: 'Les 24 communes : marché, rythme, rareté.' },
  { key: 'barometre', num: 'M18', group: 'marche', hidden: true,
    label: 'Communes', desc: 'L’évolution du marché et le Rapport PDF sont dans l’onglet « Évolution » de Communes' },

  // 4. Calculette foncière (M23) — ETUDIER-BIEN-2 : l'outil « Étudier un bien » (scoreur-adresse O2)
  // est SUPPRIMÉ ; son marché de secteur vit désormais dans la §Marché de la FICHE, l'entrée par
  // adresse dans la barre de recherche → fiche. Restent (hidden, résolvants) la Calculette foncière
  // (M23, ouverte par la fiche §11 / Constructibilité / RadarView / copilote via calcPrefill) et
  // « Mon secteur » (S1, deep-link/copilote historiques).
  { key: 'calculette-fonciere', num: 'M23', group: 'instruire', hidden: true,
    label: 'Calculette foncière', desc: 'La charge foncière supportable d’une parcelle (bilan à rebours).' },
  { key: 'mon-secteur', num: 'S1', group: 'marche', hidden: true,
    label: 'Mon secteur', desc: 'Les prix du secteur sont désormais dans la fiche parcelle (§ Marché).' },

  // 5. Scan patrimoine — RETOURS-4 S7 : absorbe « Veille promoteurs » (S3 aliasé, onglet « Ce qu'ils construisent »).
  { key: 'patrimoine', num: 'M02', group: 'agir', phare: true,
    label: 'Scan patrimoine', desc: 'Ce qu\'un propriétaire possède et construit.' },
  { key: 'veille-promoteurs', num: 'S3', group: 'marche', hidden: true,
    label: 'Veille promoteurs', desc: 'Les opérations sont désormais dans « Scan patrimoine » (onglet « Ce qu\'ils construisent »).' },

  // 6. Assemblage — le potentiel de parcelles voisines réunies.
  { key: 'assemblage', num: 'M16', group: 'instruire', phare: true,
    label: 'Assemblage', desc: 'Le potentiel de parcelles voisines réunies.' },

  // 7. Comparer des parcelles.
  { key: 'comparer', num: 'A8', group: 'instruire',
    label: 'Comparer des parcelles', desc: 'Des parcelles côte à côte, critère par critère.' },  // MINI-CORRECTIONS-2 (pt 10) : inchangé, déjà sur 1 ligne.

  // 8. Pièges et risques — M137-T : Contrôle avant achat (M10) + Servitudes invisibles (O5) fusionnés.
  { key: 'risques', num: 'M10', group: 'instruire', phare: true,
    label: 'Pièges et risques', desc: 'Ce qui peut bloquer le projet, avant d\'acheter.' },

  // 9. Étude de zone — Z4 : la chalandise (isochrone IGN, habitants/emplois/concurrents SIRENE).
  { key: 'etude-zone', num: 'M27', group: 'marche',
    label: 'Étude de zone', desc: 'Habitants, emplois, marché autour d\'une adresse.' },

  { key: 'analyser-annonce', num: 'N1', group: 'marche',
    // RECETTE-4 — libellé renommé « Estimer un bien » (clé interne `analyser-annonce`/num N1 inchangés).
    label: 'Estimer un bien', desc: 'Le prix d\'un bien, par adresse exacte ou référence cadastrale.' },

  // 10. Remonter le temps — la frise des faits datés + le comparateur d'orthos.
  { key: 'temps', num: 'M08', group: 'temps',
    label: 'Remonter le temps', desc: 'La parcelle vue du ciel, année après année.' },

  // Étude de faisabilité — M22 : le moteur d'implantation collectif EN LIGNE (assiette 1–8 parcelles →
  //   scénarios dessinés + contrôles 4 états). IMPLANTATION-4 (LOT A) : `hidden: true` — l'Étude a quitté
  //   le menu Outils pour vivre dans Docs (9e carte + overlay). La clé reste valide (COMPONENTS, garde
  //   clic-carte MapView, rétro-compat #m=programme → ouvrirEtude), mais plus de carte au Rail.
  { key: 'programme', num: 'M22', group: 'instruire', phare: true, hidden: true,
    label: 'Étude de faisabilité', desc: 'Ce que le terrain peut recevoir en collectif, dessiné et contrôlé.' },

  // Gabarit réglementaire — M24 : où et jusqu'où implanter, selon les règles sourcées (PLU + PPR +
  // classification des limites voie/séparative = adjacence cadastre + BD TOPO, mesurée 0 faux/70).
  // GABARIT-2 : servi sur le réel → carte VISIBLE au menu (le `hidden` de GABARIT-1 est retiré).
  { key: 'gabarit', num: 'M24', group: 'instruire',
    label: 'Gabarit réglementaire', desc: 'Où et jusqu’où implanter, selon les règles.' },

  // 12. Taxe d'aménagement — K3 : assiette, part communale/départementale, barème servi par le back.
  { key: 'taxe-amenagement', num: 'K3', group: 'instruire',
    label: 'Taxe d\'aménagement', desc: 'La taxe du projet, calculée d\'avance.' },

  // Page acquéreur — PAGE-ACQUEREUR-1 : page claire à montrer/envoyer au client (variantes maison/
  // terrain + vendeur), bâtie sur le gabarit, la surface restante du run servi, les risques et le
  // marché. S'ouvre sur une parcelle choisie (champ IDU / amorce parcelPrefill).
  { key: 'page-acquereur', num: 'M32', group: 'agir',
    label: 'Page acquéreur', desc: 'Une page claire sur le potentiel d’une parcelle, à montrer ou envoyer au client.' },

  // 13. Prospection solaire — M26 : toits exposés + piscines (parcel_solar/PVGIS, gelé 11/07/2026).
  { key: 'prospection-solaire', num: 'M26', group: 'agir',
    label: 'Prospection solaire', desc: 'Les toits bien exposés et les piscines déjà construites.' },   // RETOUCHES-1129 (n° 61)

  // DENSIFIER-PLI (PISCINES-2 Lot B) — l'outil « Densifier l'existant » (ex-clé `renouvellement`) est
  // RETIRÉ du menu : plié dans le filtre Capacité (case « Déjà bâti » + « SDP restante ≥ X », run servi).
  // Le précalcul figé `parcel_renouvellement` n'est plus lu par aucun écran (table conservée en base).

  // Blocs fonciers — OUTILS-MUSCLER-3 : assiettes contiguës d'un même propriétaire PM (parcel_blocs).
  { key: 'blocs-fonciers', num: 'M29', group: 'agir', descSmall: true,
    label: 'Blocs fonciers', desc: 'Parcelles voisines rattachées à une même personne morale.' },

  // 16. Successions à venir — OUTILS-MUSCLER-1 A : radar patrimonial (jamais « est en succession »).
  { key: 'successions', num: 'M28', group: 'agir',
    label: 'Successions à venir', desc: 'Parcelles de sociétés repérées par l’âge des dirigeants ou l’ancienneté de la SCI.' },

  // 17. Courrier propriétaire — M09 : le client prépare, LABUSE envoie.
  { key: 'courriers', num: 'M09', group: 'agir',
    label: 'Courrier propriétaire', desc: 'Écrivez au propriétaire, LABUSE envoie.' },

  // ── RETIRÉS DU PRODUIT (dormants — composants, endpoints et tests conservés au dépôt) ──
  // M137-K : « Radar des ventes » (M25 — recouvre l'Analyse LABUSE). · M137-N : « Foncier fantôme » (M07,
  // nom non fidèle) & « Mode bailleur » (M06). · M129-C : « division ». · 21/08/2026 : « Simulateur ZAN »
  // (M17 — enveloppe reprise dans Communes), « Quoi de neuf » (O10 — endpoint /events VIVANT : cloche +
  // point du jour), « Suivi de secteur » (O7 — vues reprises ailleurs). · M137-P : « Changement PLU »
  // (M15) rejoint l'outil PLU unifié. Concept-routes Copilote des dormants retirées (answering.py).
]
