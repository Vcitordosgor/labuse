// OUTILS-ETUDES-1 (planche N-Etudes qui fait foi) — LE CATALOGUE des ÉTUDES de la page « Études ».
// Aucune donnée propre : chaque entrée décrit une PORTE (nom, badges de format, description d'une
// ligne, type de cible) et le LIBELLÉ du bouton de génération. La génération lit les fonctions déjà
// servies (fiche, Étude de faisabilité) — ici, QUE de la présentation.
//
// RANGEMENT (planche N-Etudes) : deux cartes VEDETTES « Les plus utilisées » (Étude de faisabilité,
// Gabarit réglementaire), puis « Toutes les études » (Estimer un bien, Bilan promoteur, Dossier de la
// parcelle, Brief apporteur, Pré-dossier PC). La carte « Certificat d'urbanisme » de la planche N'EST
// PAS affichée : l'outil n'existe pas encore.
//
// CHAQUE CHOSE À UN SEUL ENDROIT — les documents « Comparatif », « Courrier » et « Étude de zone » ont
// QUITTÉ ce catalogue : ce sont des sorties des OUTILS du même nom (Comparer des parcelles, Courrier
// propriétaire, Étude de zone), qui les génèrent eux-mêmes (ComparePanel, outil Courrier, EtudeZone).
// La bibliothèque « Mes documents » continue de les lister (docs déjà générés) via ses filtres.

// L’estimation utilise une parcelle identifiée et une surface habitable facultative.
export type DocKind = 'parcelle' | 'annonce'

export interface DocBadge {
  label: string
}

export interface DocCatalogue {
  /** clé interne stable (jamais affichée). */
  key: string
  /** nom affiché sur la carte et en tête de la porte. */
  nom: string
  /** type de cible : une parcelle · une annonce (adresse exacte). */
  kind: DocKind
  /** planche N-Etudes — carte VEDETTE « Les plus utilisées » (grande carte) vs « Toutes les études ». */
  vedette?: boolean
  /** badges de format (PDF ; ZIP pour le pré-dossier). */
  formats: string[]
  /** description d'une ligne (carte). */
  desc: string
  /** libellé du bouton primaire de la porte (« Générer le dossier », …). */
  cta: string
  /** ligne d'explication sous la parcelle résolue (variante parcelle). */
  explication: string
  /** RETOURS-17 — nom du document dans le fichier exporté (« <IDU> — <fichier>.pdf »). Défaut = `nom`.
   *  Sert quand le NOM DE CARTE (planche) diffère du nom d'export établi (ex. « Estimation »). */
  fichier?: string
  /** OUTILS-ETUDES-1 — si présent, la carte OUVRE l'OUTIL de cette clé (setModule), au lieu d'ouvrir une
   *  porte de génération PDF. Pour les études servies par un écran interactif plein écran (Page acquéreur,
   *  qui a sa propre saisie de parcelle), comme l'Étude de faisabilité ouvre son overlay. */
  outil?: string
}

// OUTILS-ETUDES-1 — les HUIT études. Ordre : les deux vedettes d'abord (« Les plus utilisées »),
// puis les six autres (« Toutes les études »), dont la Page acquéreur arrivée de main. La parcelle se
// choisit dans la porte de chaque carte (ou dans l'écran de l'outil pour Page acquéreur / Faisabilité).
export const CATALOGUE: DocCatalogue[] = [
  // ── Les plus utilisées (vedettes) ──
  {
    // IMPLANTATION-4 (LOT A) — ouvre l'écran d'étude complet (scénarios, plan masse), génère le PDF depuis l'écran.
    key: 'etude-faisabilite', nom: 'Étude de faisabilité', kind: 'parcelle', vedette: true, formats: ['PDF'],
    desc: 'Un plan masse et un programme possibles, dessinés par le moteur.',
    cta: 'Ouvrir l’étude de faisabilité',
    explication: '',
  },
  {
    key: 'gabarit', nom: 'Gabarit réglementaire', kind: 'parcelle', vedette: true, formats: ['PDF'],
    fichier: 'Gabarit',
    desc: 'L’enveloppe réglementaire : zone d’implantation, emprise, hauteur, 3D.',
    cta: 'Générer le gabarit',
    explication: '',
  },
  // ── Toutes les études ──
  {
    // ANNONCE-3 — miroir de l'outil « Estimer un bien ». Nom d'export « Estimation » conservé.
    key: 'analyse-annonce', nom: 'Estimer un bien', kind: 'annonce', formats: ['PDF'],
    fichier: 'Estimation',
    desc: 'Le prix au m² d’après les ventes voisines, avec sa fourchette.',
    cta: 'Générer l’estimation',
    explication: '',
  },
  {
    // RECETTE-5 / rule 5 — document renommé « Bilan promoteur » (le mot « Financier » reste masqué).
    key: 'bilan', nom: 'Bilan promoteur', kind: 'parcelle', formats: ['PDF'],
    desc: '45 postes : charge foncière, coûts, chiffre d’affaires et marge.',
    cta: 'Générer le bilan',
    explication: '',
  },
  {
    key: 'dossier', nom: 'Dossier de la parcelle', kind: 'parcelle', formats: ['PDF'],
    fichier: 'Dossier',
    desc: 'Tout ce que LABUSE sait de la parcelle, en 10 pages.',
    cta: 'Générer le dossier',
    explication: '',
  },
  {
    // rule 5 — « Apporteur » devient « Brief apporteur » sur la carte (et à l'export).
    key: 'apporteur', nom: 'Brief apporteur', kind: 'parcelle', formats: ['PDF'],
    desc: 'Le brief confidentiel à remettre à un apporteur d’affaires.',
    cta: 'Générer le brief apporteur',
    explication: '',
  },
  {
    key: 'pre-dossier', nom: 'Pré-dossier PC', kind: 'parcelle', formats: ['ZIP'],
    desc: 'CERFA et pièces du permis pré-remplis, dans un ZIP.',
    cta: 'Générer le pré-dossier PC',
    explication: '',
  },
  {
    // PAGE-ACQUEREUR-1 (arrivée de main), rangée ici par OUTILS-ETUDES-1 : part d'une parcelle et produit
    // un document à remettre. `outil` → la carte ouvre l'écran interactif Page acquéreur (sa propre saisie
    // de parcelle), route #m=page-acquereur conservée. Pas de porte PDF (le document est la page elle-même).
    key: 'page-acquereur', nom: 'Page acquéreur', kind: 'parcelle', formats: ['PDF'], outil: 'page-acquereur',
    desc: 'Ce que votre client peut faire de la maison ou du terrain, à lui remettre.',
    cta: 'Ouvrir la page acquéreur',
    explication: '',
  },
  {
    // COCORICO-3 lot 1 — « ERP · état des risques ». `outil` → ouvre l'écran interactif (sa propre saisie
    // de parcelle), qui relaie Géorisques (ERRIAL) et télécharge le PDF officiel. Pas de porte PDF LABUSE.
    key: 'erp', nom: 'ERP · état des risques', kind: 'parcelle', formats: ['PDF'], outil: 'erp',
    desc: 'L’état des risques officiel de Géorisques, à l’adresse de la parcelle.',
    cta: 'Ouvrir l’état des risques',
    explication: '',
  },
]
