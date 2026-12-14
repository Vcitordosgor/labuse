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
// OUTILS-ETUDES-1 (planche N-Outils qui fait foi) — TROIS familles dans l'ordre du geste client :
//   « Le secteur » (lectures de territoire autour d'un lieu) · « Sur une parcelle » (jauger CE terrain /
//   ce projet) · « Prospecter » (repérer des cibles et lancer l'approche). Le Rail rend ces familles
//   AVEC leur en-tête, dans CET ordre ; au sein d'une famille, l'ordre suit la déclaration de MODULES.
//   (Remplace les CINQ groupes d'intention M82 — trouver/instruire/agir/marche/temps — jamais rendus.)

export type OutilGroup = 'secteur' | 'parcelle' | 'prospecter'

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
  // (OUTILS-ETUDES-1 — `descSmall` retiré : la desc du menu n'est plus tronquée, elle passe sur 2 lignes.)
}

//: les 3 familles, dans l'ordre d'affichage de la planche N-Outils. Rail.tsx rend chaque famille avec
//: son en-tête, et ne rend pas une famille sans outil visible.
export const GROUPS: { key: OutilGroup; label: string }[] = [
  { key: 'secteur', label: 'Le secteur' },
  { key: 'parcelle', label: 'Sur une parcelle' },
  { key: 'prospecter', label: 'Prospecter' },
]

export const MODULES: ModuleDef[] = [
  // OUTILS-ETUDES-1 (planche N-Outils qui fait foi) — QUINZE outils, TROIS familles. Le Rail rend
  // `MODULES.filter((m) => !m.hidden)` groupé par famille (GROUPS), dans CET ordre :
  //   Le secteur       : 1 Annuaire PLU · 2 Permis · 3 Communes · 4 Étude de zone
  //   Sur une parcelle : 5 Pièges et risques · 6 Remonter le temps · 7 Comparer des parcelles ·
  //                      8 Assemblage · 9 Gabarit réglementaire · 10 Taxe d'aménagement · 11 Courrier propriétaire
  //   Prospecter       : 12 Scan patrimoine · 13 Unités foncières · 14 Successions à venir · 15 Solaire et piscines
  // GABARIT-OUTIL-1 (mandat Vic) — le « Gabarit réglementaire » RETROUVE sa carte au menu Outils (famille
  // « Sur une parcelle ») : l'écran de l'outil (panneau, zone d'implantation, 3D, bouton admin « Vue 3D
  // pilote »). Sa carte Études (catalogue documents) RESTE en place et continue de produire le PDF.
  // Les SIX études restantes (Étude de faisabilité, Estimer un bien, Bilan promoteur, Dossier de la
  // parcelle, Brief apporteur, Pré-dossier PC) ne sont PAS au menu Outils : elles vivent dans la page
  // Études (catalogue documents). Les clés `programme`, `analyser-annonce`, `page-acquereur` restent au
  // registre en `hidden: true` — clés VALIDES (COMPONENTS, garde clic-carte MapView, rétro-compat des
  // liens #m=… et points d'entrée fiche) mais SANS carte au Rail. Les champs `group`/`phare` restent en
  // donnée ; les clés `hidden` sont des ALIAS sans carte (leur ordre/famille sont inertes à l'affichage).

  // ── Le secteur ──
  // 1. Annuaire PLU — M137-P/Q : Annuaire PLU (O13) + « Procédure & changement » unifiés (hub Plu.tsx).
  { key: 'plu', num: 'O13', group: 'secteur', phare: true,
    label: 'Annuaire PLU', desc: 'Le règlement d\'urbanisme de chaque commune.' },

  // 2. Permis — Radar permis (M03) + « au point mort » (M04, filtre ; clé promesses aliasée).
  { key: 'permis', num: 'M03', group: 'secteur',
    label: 'Permis', desc: 'Les autorisations d\'urbanisme, récentes ou anciennes.' },
  { key: 'promesses', num: 'M04', group: 'secteur', hidden: true,
    label: 'Permis', desc: 'Les « dormants » (PC accordés jamais réalisés) sont un filtre de l’outil Permis' },

  // 3. Communes — « Communes » (Marché · Comparateur · Vélocité · Rareté) ; onglet Évolution = Baromètre (M18 aliasé).
  { key: 'communes', num: 'O6', group: 'secteur', phare: true,
    label: 'Communes', desc: 'Les 24 communes comparées : marché, rythme et rareté.' },
  { key: 'barometre', num: 'M18', group: 'secteur', hidden: true,
    label: 'Communes', desc: 'L’évolution du marché et le Rapport PDF sont dans l’onglet « Évolution » de Communes' },

  // 4. Étude de zone — Z4 : la chalandise (isochrone IGN, habitants/emplois/concurrents SIRENE).
  { key: 'etude-zone', num: 'M27', group: 'secteur',
    label: 'Étude de zone', desc: 'Habitants, emplois, marché autour d\'une adresse.' },

  // ── Sur une parcelle ──
  // 5. Pièges et risques — M137-T : Contrôle avant achat (M10) + Servitudes invisibles (O5) fusionnés.
  { key: 'risques', num: 'M10', group: 'parcelle', phare: true,
    label: 'Pièges et risques', desc: 'Ce qui peut bloquer le projet, à vérifier avant d\'acheter.' },

  // 6. Remonter le temps — la frise des faits datés + le comparateur d'orthos.
  { key: 'temps', num: 'M08', group: 'parcelle',
    label: 'Remonter le temps', desc: 'La parcelle vue du ciel d\'une année sur l\'autre, image après image.' },

  // 7. Comparer des parcelles.
  { key: 'comparer', num: 'A8', group: 'parcelle',
    label: 'Comparer des parcelles', desc: 'Plusieurs parcelles mises côte à côte, critère par critère.' },

  // 8. Assemblage — le potentiel de parcelles voisines réunies.
  { key: 'assemblage', num: 'M16', group: 'parcelle', phare: true,
    label: 'Assemblage', desc: 'Le potentiel de plusieurs parcelles voisines réunies en un projet.' },

  // 9. Gabarit réglementaire — M24. GABARIT-OUTIL-1 : carte REMISE au menu Outils (le `hidden` de
  // OUTILS-ETUDES-1 est retiré). La carte ouvre l'écran de l'outil (COMPONENTS.gabarit → Gabarit.tsx) :
  // panneau, zone d'implantation, 3D, et le bouton admin « Vue 3D pilote » (data-gabarit-viewer-3d).
  // La carte Études (catalogue.ts) reste en place et produit toujours le PDF ; route #m=gabarit conservée.
  { key: 'gabarit', num: 'M24', group: 'parcelle',
    label: 'Gabarit réglementaire', desc: 'Où et jusqu’où implanter, selon les règles.' },

  // 10. Taxe d'aménagement — K3 : assiette, part communale/départementale, barème servi par le back.
  { key: 'taxe-amenagement', num: 'K3', group: 'parcelle',
    label: 'Taxe d\'aménagement', desc: 'Le montant de la taxe d\'aménagement du projet, calculé d\'avance.' },

  // 11. Courrier propriétaire — M09 : le client prépare, LABUSE envoie.
  { key: 'courriers', num: 'M09', group: 'parcelle',
    label: 'Courrier propriétaire', desc: 'Écrivez au propriétaire : LABUSE met en forme et envoie.' },

  // ── Prospecter ──
  // 12. Scan patrimoine — RETOURS-4 S7 : absorbe « Veille promoteurs » (S3 aliasé, onglet « Ce qu'ils construisent »).
  { key: 'patrimoine', num: 'M02', group: 'prospecter', phare: true,
    label: 'Scan patrimoine', desc: 'Tout ce qu\'un propriétaire possède et construit sur l\'île.' },
  { key: 'veille-promoteurs', num: 'S3', group: 'prospecter', hidden: true,
    label: 'Veille promoteurs', desc: 'Les opérations sont désormais dans « Scan patrimoine » (onglet « Ce qu\'ils construisent »).' },

  // 13. Unités foncières — OUTILS-MUSCLER-3 : assiettes contiguës d'un même propriétaire PM (parcel_blocs).
  { key: 'blocs-fonciers', num: 'M29', group: 'prospecter',
    label: 'Unités foncières', desc: 'Parcelles voisines rattachées à une même personne.' },

  // 14. Successions à venir — OUTILS-MUSCLER-1 A : radar patrimonial (jamais « est en succession »).
  { key: 'successions', num: 'M28', group: 'prospecter',
    label: 'Successions à venir', desc: 'Parcelles de sociétés repérées par l’âge des dirigeants.' },

  // 15. Solaire et piscines — M26 : toits exposés + piscines (parcel_solar/PVGIS, gelé 11/07/2026).
  { key: 'prospection-solaire', num: 'M26', group: 'prospecter',
    label: 'Solaire et piscines', desc: 'Les toits bien exposés et les piscines déjà construites.' },

  // ── Clés RÉSOLVANTES sans carte (hidden) ──
  // Calculette foncière (M23) — ouverte par la fiche §11 / Constructibilité / RadarView / copilote (calcPrefill).
  { key: 'calculette-fonciere', num: 'M23', group: 'parcelle', hidden: true,
    label: 'Calculette foncière', desc: 'La charge foncière supportable d’une parcelle (bilan à rebours).' },
  { key: 'mon-secteur', num: 'S1', group: 'secteur', hidden: true,
    label: 'Mon secteur', desc: 'Les prix du secteur sont désormais dans la fiche parcelle (§ Marché).' },

  // Étude de faisabilité — M22 : moteur d'implantation collectif. OUTILS-ETUDES-1 : `hidden` — vit dans la
  // page Études (carte « Les plus utilisées » + overlay). Clé valide (COMPONENTS, garde clic-carte MapView,
  // rétro-compat #m=programme → ouvrirEtude).
  { key: 'programme', num: 'M22', group: 'parcelle', phare: true, hidden: true,
    label: 'Étude de faisabilité', desc: 'Ce que le terrain peut recevoir en collectif, dessiné et contrôlé.' },

  // Estimer un bien — N1 (clé interne `analyser-annonce`). OUTILS-ETUDES-1 : SORT du menu Outils (`hidden`)
  // pour ne vivre que dans la page Études (carte « Toutes les études »). Route #m=analyser-annonce conservée.
  { key: 'analyser-annonce', num: 'N1', group: 'secteur', hidden: true,
    label: 'Estimer un bien', desc: 'Le prix d\'un bien, par adresse exacte ou référence cadastrale.' },

  // Page acquéreur — M32 (PAGE-ACQUEREUR-1, arrivée de main). OUTILS-ETUDES-1 : part d'une parcelle et
  // PRODUIT un document → sa place est la page Études (carte « Toutes les études »), pas le menu Outils.
  // `hidden` : route #m=page-acquereur et tous les points d'entrée existants (fiche, deep-link, copilote)
  // continuent de résoudre l'outil ; simplement plus de carte au Rail. Le menu reste à 14.
  { key: 'page-acquereur', num: 'M32', group: 'parcelle', hidden: true,
    label: 'Page acquéreur', desc: 'Ce que votre client peut faire de la maison ou du terrain, à lui remettre.' },

  // ERP · état des risques — COCORICO-3 lot 1 (M33). Comme Page acquéreur : part d'une parcelle et
  // produit un document officiel (Géorisques/ERRIAL) → sa place est la page Études (carte « Toutes les
  // études »), pas le menu Outils. `hidden` : la carte Études et le bouton ERP de la fiche (§Risques)
  // résolvent l'outil ; pas de carte au Rail.
  { key: 'erp', num: 'M33', group: 'parcelle', hidden: true,
    label: 'ERP · état des risques', desc: 'L’état des risques officiel de Géorisques, à l’adresse de la parcelle.' },

  // ── RETIRÉS DU PRODUIT (dormants — composants, endpoints et tests conservés au dépôt) ──
  // M137-K : « Radar des ventes » (M25 — recouvre l'Analyse LABUSE). · M137-N : « Foncier fantôme » (M07,
  // nom non fidèle) & « Mode bailleur » (M06). · M129-C : « division ». · 21/08/2026 : « Simulateur ZAN »
  // (M17 — enveloppe reprise dans Communes), « Quoi de neuf » (O10 — endpoint /events VIVANT : cloche +
  // point du jour), « Suivi de secteur » (O7 — vues reprises ailleurs). · M137-P : « Changement PLU »
  // (M15) rejoint l'outil PLU unifié. Concept-routes Copilote des dormants retirées (answering.py).
]
