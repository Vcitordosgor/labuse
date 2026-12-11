/** LOI-3 (revue UI/UX) — LES formats de l'app. Un nombre, une date, un montant :
 *  le même dessin partout (fr-FR, insécables, unités collées au chiffre).
 *  Aucun `toLocaleString` inline dans les surfaces : on passe par ici.
 *
 *  CIRCUIT-1 lot 7.2 — chaque formateur ACCEPTE un `chiffreId` optionnel (id du registre).
 *  Il est NO-OP sur la chaîne rendue (le rendu éteint est identique par construction) : c'est
 *  une DÉCLARATION au point d'appel — l'étiquette visuelle vit dans le composant `Trace`
 *  (lib/trace.tsx), posé sur les points d'affichage (LigneCarte, ScoreV2Block…). */


/** entier groupé fr : 431 663 */
export const fmtInt = (n: number | null | undefined, _chiffreId?: string): string =>
  n == null ? '—' : Math.round(n).toLocaleString('fr-FR')

/** décimal fr à p décimales (défaut 1) : 63,9 */
export const fmtDec = (n: number | null | undefined, p = 1, _chiffreId?: string): string =>
  n == null ? '—' : n.toLocaleString('fr-FR', { minimumFractionDigits: p, maximumFractionDigits: p })

/** montant € entier : 245 000 € (espace insécable avant €) */
export const fmtEur = (n: number | null | undefined, _chiffreId?: string): string =>
  n == null ? '—' : `${fmtInt(n)} €`

/** surface : 1 245 m² / 2,50 ha au-delà d'un hectare */
export const fmtM2 = (m2: number | null | undefined, _chiffreId?: string): string =>
  m2 == null ? '—' : m2 >= 10_000 ? `${fmtDec(m2 / 10_000, 2)} ha` : `${fmtInt(m2)} m²`

/** OUTILS-P0-2 (recette L2, point 5) — trait d'union INSÉCABLE (U+2011) dans le nom de commune d'une
 *  adresse (le segment qui SUIT le code postal à 5 chiffres), pour qu'« …97490 Saint-Denis » ne se coupe
 *  jamais en « Saint- / Denis » en fin de ligne. N'affecte ni la rue ni le reste de l'adresse. */
export const adresseInsecable = (adresse: string | null | undefined): string =>
  !adresse ? '' : adresse.replace(/(\b\d{5}\b\s+)(.+)$/, (_m, cp: string, commune: string) => cp + commune.replace(/-/g, '‑'))

/** OUTILS-P0-2 (recette) — « à {commune} » avec la contraction française de l'article :
 *  « Le Tampon » → « au Tampon », « Le Port » → « au Port », « Les Avirons » → « aux Avirons »,
 *  « La Possession » → « à La Possession », « Saint-Denis » → « à Saint-Denis ». Jamais « à Le Tampon ». */
export const aCommune = (commune: string | null | undefined): string => {
  if (!commune) return ''
  if (/^Les\s+/i.test(commune)) return `aux ${commune.replace(/^Les\s+/i, '')}`
  if (/^Le\s+/i.test(commune)) return `au ${commune.replace(/^Le\s+/i, '')}`
  return `à ${commune}`   // « La … » (à La …) et noms sans article restent avec « à »
}

/** montant compact (cartes, badges) : 450 k€ / 2 M€ / 2,4 M€.
 *  FIX-NU3-2 (M-T13) — espace INSÉCABLE (U+00A0) avant « M€ »/« k€ », comme `fmtEur` avant « € »
 *  (le format compact cassait la règle que le commentaire de `fmtEur` promet → césure « 2,4 ⏎ M€ »). */
export const fmtEurCompact = (n: number | null | undefined): string => {
  if (n == null) return '—'
  if (n >= 1_000_000) return `${fmtDec(n / 1_000_000, n % 1_000_000 === 0 ? 0 : 1)} M€`
  if (n >= 10_000) return `${fmtInt(n / 1000)} k€`
  return fmtEur(n)
}

/** COUVERTURE-24 — part de parcelle : UNE décimale au plus, virgule (17,8 · 100 · 0,4). Jamais un flottant
 *  brut (« 17.7907176966909 »). Rend la PARTIE NOMBRE (l'appelant pose « % »).
 *  FICHE-20-FIX-1 C14 — bornée à [0 ; 100] : une intersection géométrique peut servir 100,00000000004. */
export const fmtPart = (n: number | null | undefined): string => {
  if (n == null || !Number.isFinite(n)) return '—'
  if (n >= 100) return '100'
  if (n <= 0) return '0'
  if (n < 0.05) return 'moins de 0,1'
  if (n >= 99.95) return 'plus de 99,9'
  return n.toLocaleString('fr-FR', { minimumFractionDigits: 0, maximumFractionDigits: 1 })
}

/** pourcentage entier : 74 % */
export const fmtPct = (n: number | null | undefined, _chiffreId?: string): string =>
  n == null ? '—' : `${Math.round(n)} %`

/** COHERENCE-FIX-1 (lot B) — % de densité consommée (SDP ou emprise) : exact jusqu'à 300,
 *  « > 300 » au-delà (bâti très au-delà du plafond de zone — le chiffre exact n'apporte rien
 *  au client, l'« i » porte le détail), « — » si absent (jamais un 0 à la place d'une absence).
 *  Rend la PARTIE NOMBRE seule (l'appelant pose l'unité %) pour garder les <small>%</small>. */
export const PCT_CONSOMME_SEUIL = 100   // FICHE-20-FIX-1 C14 — jamais plus de 100 % affiché
export const fmtPctConsomme = (n: number | null | undefined): string =>
  n == null ? '—' : n > PCT_CONSOMME_SEUIL ? '> 100' : String(Math.round(n))

/** CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — TAUX D'OCCUPATION DU GABARIT (emprise bâtie ÷ emprise
 *  constructible). Au-delà de 100 % on n'affiche JAMAIS le pourcentage brut (c'était le « 19 569 % »
 *  de l'export) : le message « Saturé … » unique, mirroir du Python `fmt_taux_emprise`. '—' si absent. */
// EXPORTS-FIX-3 LOT 3g (revue) — au-delà de 100 % le bâti sature le gabarit, mais le verrou est la
// SURFACE DE PLANCHER (droits à bâtir), pas l'emprise (le Gabarit peut laisser quelques m²). Miroir
// exact de residuel.TAUX_EMPRISE_SATURE.
export const TAUX_EMPRISE_SATURE = 'Saturé : la surface de plancher autorisée est déjà consommée par le bâti existant'
export const fmtTauxEmprise = (n: number | null | undefined): string => {
  if (n == null) return '—'
  const r = Math.round(n)              // on compare la valeur ARRONDIE (celle servie), comme le Python
  return r > 100 ? TAUX_EMPRISE_SATURE : `${r} %`
}

/** FIX-NU3-2 (I-TPS-01/04 — doctrine « tout en heure de La Réunion ») — LE fuseau d'affichage des
 *  dates. `new Date("AAAA-MM-JJ")` parse à MINUIT UTC ; un `toLocaleDateString` SANS fuseau rendait
 *  alors J-1 pour tout navigateur à l'ouest d'UTC. On fige `Indian/Reunion` dans TOUS les formateurs
 *  de date (et on dérive jour/mois/année dans ce fuseau là où la logique teste une date). */
const TZ_REUNION = 'Indian/Reunion'

/** jour/mois/année d'une date DANS le fuseau de La Réunion (pour toute logique qui compare une date). */
const partsReunion = (dt: Date): { y: number; m: number; d: number } => {
  const p = new Intl.DateTimeFormat('fr-CA',
    { timeZone: TZ_REUNION, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(dt)
  const g = (t: string) => parseInt(p.find((x) => x.type === t)?.value ?? '0', 10)
  return { y: g('year'), m: g('month'), d: g('day') }
}

/** date courte lisible : 12 juil. 2026 (jamais un ISO brut à l'écran), en heure de La Réunion */
export const fmtDate = (d: string | Date | null | undefined): string => {
  if (!d) return '—'
  const dt = typeof d === 'string' ? new Date(d) : d
  return Number.isNaN(dt.getTime()) ? '—'
    : dt.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric', timeZone: TZ_REUNION })
}

/** OUTIL-COMMUNES-FIX-10 LOT 2 — mois français, pour les dates de précision VARIABLE (pièces PLU). */
const _MOIS_FR = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin',
  'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'] as const

/** date numérique compacte (tables) : 12/07/2026, en heure de La Réunion.
 *  OUTIL-COMMUNES-FIX-10 LOT 2 — PRÉCISION HONNÊTE : une date connue au MOIS (« 2025-05 ») s'affiche
 *  « mai 2025 », à l'ANNÉE (« 2025 ») « 2025 » — JAMAIS un 1er du mois/de l'an fabriqué. Point UNIQUE :
 *  tout l'écran passe ici, donc la correction vaut partout (bandeau, carte Urbanisme, « dernière pièce »…). */
export const fmtDateNum = (d: string | Date | null | undefined): string => {
  if (!d) return '—'
  if (typeof d === 'string') {
    const m = /^(\d{4})-(\d{2})$/.exec(d)
    if (m) return `${_MOIS_FR[Number(m[2]) - 1]} ${m[1]}`
    const y = /^(\d{4})$/.exec(d)
    if (y) return y[1]
  }
  const dt = typeof d === 'string' ? new Date(d) : d
  return Number.isNaN(dt.getTime()) ? '—' : dt.toLocaleDateString('fr-FR', { timeZone: TZ_REUNION })
}

/** OUTILS-FIX-4 A3 — date Sit@del à granularité VARIABLE : la source ne connaît souvent que l'ANNÉE,
 *  stockée « AAAA-01-01 » (83 % des permits). La rendre « 01/01/2024 » ment sur la précision. Quand la
 *  date tombe au 1ᵉʳ janvier (= année seule connue), on affiche l'ANNÉE (« 2024 ») ; sinon la date réelle
 *  (jour/mois de mesure, format numérique). Présentation pure — aucune valeur inventée. Détection du
 *  1ᵉʳ janvier et rendu FIGÉS en heure de La Réunion (sinon le test J-1 basculait le 31/12 à l'ouest). */
export const fmtDateSitadel = (d: string | Date | null | undefined): string => {
  if (!d) return '—'
  const dt = typeof d === 'string' ? new Date(d) : d
  if (Number.isNaN(dt.getTime())) return '—'
  const { y, m, d: jour } = partsReunion(dt)
  return m === 1 && jour === 1 ? String(y) : dt.toLocaleDateString('fr-FR', { timeZone: TZ_REUNION })
}

/** FICHE-FIX-4 (Lot B) — Date SIRENE : la valeur « 1900 » (souvent 1900-01-01) = date de création
 *  INCONNUE chez l'INSEE, pas une vraie création → « n.c. ». Sinon JJ/MM/AAAA. Présentation pure,
 *  année et rendu en heure de La Réunion. */
export const fmtDateSirene = (d: string | Date | null | undefined): string => {
  if (!d) return 'n.c.'
  const dt = typeof d === 'string' ? new Date(d) : d
  if (Number.isNaN(dt.getTime()) || partsReunion(dt).y <= 1901) return 'n.c.'
  return dt.toLocaleDateString('fr-FR', { timeZone: TZ_REUNION })
}

/** FICHE-FIX-4 (Lot B) — ANNÉE de création SIRENE (tuile « Créée · état ») : « 2005 », ou « n.c. »
 *  quand la source ne connaît que 1900 (année sentinelle). Accepte une date ISO ou une année. */
export const anneeSirene = (d: string | number | null | undefined): string => {
  if (d == null || d === '') return 'n.c.'
  const an = typeof d === 'number' ? d : parseInt(String(d).slice(0, 4), 10)
  return !Number.isFinite(an) || an <= 1901 ? 'n.c.' : String(an)
}

/** Date relative FR courte : « à l'instant », « il y a 5 min », « il y a 2 h », « il y a 3 j »,
 *  au-delà d'une semaine la date. Pour l'historique du Copilote (M78-quater #2). */
export const ilYA = (d: string | Date | null | undefined): string => {
  if (!d) return ''
  const t = new Date(d).getTime()
  if (Number.isNaN(t)) return ''
  const s = Math.max(0, Math.floor((Date.now() - t) / 1000))
  if (s < 60) return "à l'instant"
  const m = Math.floor(s / 60)
  if (m < 60) return `il y a ${m} min`
  const h = Math.floor(m / 60)
  if (h < 24) return `il y a ${h} h`
  const j = Math.floor(h / 24)
  if (j < 7) return `il y a ${j} j`
  return fmtDate(d)
}

// CHASSE-FIX-1 (A-3) — LES formateurs de date/durée restants, centralisés ICI (fuseau Réunion),
// pour qu'AUCUN composant ne fasse de `toLocaleDateString`/`toLocaleString`-de-date ni de calcul
// d'âge relatif à la main (navigateur) : c'était la grappe de bugs « J-1 » (classe SILENCE-1). Un
// test (`__tests__/format-dates.test.ts`) refuse ces appels hors de ce fichier.

/** date numérique « JJ/MM » (sans année), heure de La Réunion (badges, pastilles de date courtes). */
export const fmtDateCourt = (d: string | Date | null | undefined): string => {
  if (!d) return '—'
  const dt = typeof d === 'string' ? new Date(d) : d
  return Number.isNaN(dt.getTime()) ? '—'
    : dt.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', timeZone: TZ_REUNION })
}

/** « juillet 2026 » (mois en toutes lettres + année), heure de La Réunion (ventes DVF, millésimes). */
export const fmtMoisAn = (d: string | Date | null | undefined): string => {
  if (!d) return '—'
  const dt = typeof d === 'string' ? new Date(d) : d
  return Number.isNaN(dt.getTime()) ? '—'
    : dt.toLocaleDateString('fr-FR', { month: 'long', year: 'numeric', timeZone: TZ_REUNION })
}

/** « 4 septembre 2026 » (jour + mois en toutes lettres + année), heure de La Réunion (échéances). */
export const fmtDateLong = (d: string | Date | null | undefined): string => {
  if (!d) return '—'
  const dt = typeof d === 'string' ? new Date(d) : d
  return Number.isNaN(dt.getTime()) ? '—'
    : dt.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: TZ_REUNION })
}

/** « lundi 4 septembre » (jour de semaine + jour + mois), heure de La Réunion (brief du Copilote). */
export const fmtJourSemaine = (d: string | Date | null | undefined): string => {
  if (!d) return '—'
  const dt = typeof d === 'string' ? new Date(d) : d
  return Number.isNaN(dt.getTime()) ? '—'
    : dt.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: TZ_REUNION })
}

/** horodatage « JJ/MM HH:MM », heure de La Réunion (journaux/ops admin : Circuit, Journal, Cron…). */
export const fmtHorodatage = (d: string | Date | null | undefined): string => {
  if (!d) return '—'
  const dt = typeof d === 'string' ? new Date(d) : d
  return Number.isNaN(dt.getTime()) ? '—'
    : dt.toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit',
                                    minute: '2-digit', timeZone: TZ_REUNION })
}

/** numéro de jour calendaire DANS le fuseau de La Réunion (pour comparer deux dates SANS dérive). */
const jourReunion = (dt: Date): number => {
  const { y, m, d } = partsReunion(dt)
  return Math.floor(Date.UTC(y, m - 1, d) / 86_400_000)
}

/** Âge en JOURS calendaires (fuseau Réunion) depuis `d` jusqu'à aujourd'hui ; `null` si absent/NaN.
 *  Calculé sur les jours calendaires des DEUX dates (pas un delta de millisecondes brut) → pas de
 *  dérive navigateur/UTC. Remplace les `(Date.now() - …) / 86_400_000` éparpillés dans les écrans. */
export const ageEnJours = (d: string | Date | null | undefined): number | null => {
  if (!d) return null
  const dt = typeof d === 'string' ? new Date(d) : d
  if (Number.isNaN(dt.getTime())) return null
  return jourReunion(new Date()) - jourReunion(dt)
}

/** Âge en MOIS (≈ 30,44 j) depuis `d` ; `null` si absent/NaN. */
export const ageEnMois = (d: string | Date | null | undefined): number | null => {
  const j = ageEnJours(d)
  return j == null ? null : Math.floor(j / 30.44)
}

/** Âge d'une conversation/visite : « aujourd'hui » / « hier » / « il y a N j » ; '' si absent. */
export const ageConversation = (d: string | Date | null | undefined): string => {
  const j = ageEnJours(d)
  if (j == null) return ''
  if (j <= 0) return "aujourd'hui"
  if (j === 1) return 'hier'
  return `il y a ${j} j`
}

/** Libellé d'âge en mois : « ce mois-ci » / « il y a 1 mois » / « il y a N mois » ; '' si absent. */
export const ageMoisLabel = (d: string | Date | null | undefined): string => {
  const m = ageEnMois(d)
  if (m == null) return ''
  if (m < 1) return 'ce mois-ci'
  if (m === 1) return 'il y a 1 mois'
  return `il y a ${m} mois`
}

/** Libellé d'âge en jours à partir d'un NOMBRE déjà fourni (ex. `age_jours` servi par le backend). */
export const labelJours = (n: number | null | undefined): string =>
  n == null ? '?' : `il y a ${Math.floor(n)} j`

/** IDU cadastral = code INSEE(5) + préfixe de section(3) + section(2) + numéro(4) = 14 car.
 *  LE SEUL formateur d'IDU de l'app (LOI-3 : un dessin, un seul endroit). Deux formes :
 *  - `iduComplet` : la chaîne BRUTE 14 car., sans espace ni séparateur. C'est elle qu'on
 *    affiche en position primaire et qu'on copie — collable telle quelle dans GPU/DVF/SIG.
 *  - `iduCourt`   : section + numéro (« IL 0061 »). AFFICHAGE SECONDAIRE uniquement, jamais
 *    à la place de la forme complète.
 *  Boussole : ne JAMAIS reconstruire un IDU absent — chaîne vide → chaîne vide (l'appelant
 *  affiche « Absent »). */
export const iduComplet = (idu: string | null | undefined): string =>
  (idu ?? '').trim().replace(/\s+/g, '')

export const iduCourt = (idu: string | null | undefined): string => {
  const s = iduComplet(idu)
  return s.length >= 14 ? `${s.slice(8, 10)} ${s.slice(10)}` : s
}

/** RECONNAISSANCE D'UN IDU (patron omnibox M137) — LE SEUL endroit où vit cette règle (LOI-3).
 *  Un IDU cadastral commence par ≥ 5 chiffres (code INSEE), suite contiguë sans espace, 6–14 car.
 *  On l'utilise pour distinguer, DANS UN SEUL CHAMP, une référence cadastrale d'une adresse : sur un
 *  IDU on N'interroge PAS la BAN (elle répondrait « aucune adresse » à tort). Partagé par
 *  AddressAutocomplete (skip BAN) et ParcelInput (aiguillage IDU/adresse) — chemin unique. */
export const estIdu = (s: string): boolean => /^\d{5}[0-9A-Za-z]{1,9}$/.test(iduComplet(s))

/** RETOURS-12 T1 — RÉFÉRENCE CADASTRALE COURTE (section + numéro), « le chiffre que les pros
 *  citent le plus ». Formes acceptées : `BW0917`, `BW 917`, `bw 0917`, `BW-917`. LE SEUL endroit
 *  où vit cette règle (LOI-3). Distincte d'un IDU (qui commence par 5 chiffres) : ici 1–2 lettres
 *  de section suivies de 1–4 chiffres de numéro. Sert d'aiguillage : sur une référence courte on
 *  N'interroge PAS la BAN, on résout via /parcels/search (fin d'IDU) avec désambiguïsation commune. */
export const estSectionNumero = (s: string): boolean =>
  /^[A-Za-z]{1,2}[\s-]?\d{1,4}$/.test((s ?? '').trim())

/** Normalise une référence courte : majuscules, sans espace ni tiret, numéro sur 4 chiffres
 *  (zéros de tête) — la forme que /parcels/search matche en fin d'IDU (« BW0917 »). */
export const normSectionNumero = (s: string): string => {
  const m = (s ?? '').trim().toUpperCase().replace(/[\s-]/g, '').match(/^([A-Z]{1,2})(\d{1,4})$/)
  if (!m) return (s ?? '').trim().toUpperCase().replace(/[\s-]/g, '')
  const [, sec, num] = m
  return `${sec.padStart(2, '0')}${num.padStart(4, '0')}`
}

/** B4 (BLOC B) — libellés BRUTS de source (PPR/Géorisques) : « INONDATION_MOUVEMENT_DE_TERRAIN »
 *  → « Inondation mouvement de terrain ». AFFICHAGE SEULEMENT, données intactes. Ne touche que
 *  les chaînes qui crient (tout-majuscules avec au moins un mot ≥ 4 lettres) ; les acronymes
 *  courts (PPR, ZAC…) et les mots-outils restent dignes. */
const STOP_FR = new Set(['DE', 'DU', 'LA', 'LE', 'LES', 'DES', 'ET', 'EN', 'AUX', 'AU', 'SUR', 'D', 'L'])
export const fmtLibelleBrut = (v: string | null | undefined): string => {
  if (!v) return v ?? ''
  const brut = v.replace(/_/g, ' ').trim()
  const mots = brut.split(/\s+/)
  const crie = /^[A-ZÀ-Ý0-9 '\-()/.]+$/.test(brut) && mots.some((m) => m.length >= 4)
  if (!crie) return v
  // la longueur se juge sur le cœur alphanumérique — « (R2) » reste « (R2) »
  const bas = mots.map((m) => {
    const coeur = m.replace(/[^A-ZÀ-Ý0-9]/g, '')
    return coeur.length <= 3 && !STOP_FR.has(coeur) ? m : m.toLowerCase()
  })
  const out = bas.join(' ')
  return out.charAt(0).toUpperCase() + out.slice(1)
}

/** RECETTE-2 (T5) — distance : « 850 m » / « 1,25 km » (virgule décimale, unité collée). Entrée en mètres. */
export const fmtDist = (m: number | null | undefined): string =>
  m == null ? '—' : m < 1000 ? `${fmtInt(m)} m` : `${fmtDec(m / 1000, m % 1000 === 0 ? 0 : 2)} km`

/** RECETTE-2 (T5) — durée en années : « 1,1 an » / « 2,5 ans » (virgule, pluriel à partir de 2). */
export const fmtAns = (n: number | null | undefined, p = 1): string => {
  if (n == null) return '—'
  const txt = fmtDec(n, p)
  return `${txt} ${n < 2 ? 'an' : 'ans'}`
}

/** RECETTE-2 (T6) — intensité d'aléa : plus de code brut (`tres_fort` → « très fort »). */
const INTENSITE: Record<string, string> = {
  negligeable: 'négligeable', eleve: 'élevé', tres_eleve: 'très élevé', tres_faible: 'très faible', faible: 'faible', moyen: 'moyen', modere: 'modéré', moyennement_fort: 'moyennement fort',
  fort: 'fort', tres_fort: 'très fort', nul: 'nul', inconnu: 'inconnu',
}
export const fmtIntensite = (v: string | null | undefined): string =>
  v == null ? '—' : (INTENSITE[v.toLowerCase()] ?? v.replace(/_/g, ' '))

/** RECETTE-2 (T6) — nature d'aléa : plus de code brut (`mouvement_terrain` → « mouvement de terrain »). */
const ALEA: Record<string, string> = {
  mouvement_terrain: 'mouvement de terrain', inondation: 'inondation', inondation_crue: 'inondation (crue)',
  submersion_marine: 'submersion marine', houle: 'houle', cyclone: 'cyclone', vent_cyclonique: 'vent cyclonique',
  feux_foret: 'feux de forêt', feu_foret: 'feu de forêt', seisme: 'séisme', volcan: 'volcanique',
  eruption_volcanique: 'éruption volcanique', retrait_gonflement_argiles: 'retrait-gonflement des argiles',
  argiles: 'retrait-gonflement des argiles', radon: 'radon', chute_blocs: 'chute de blocs',
  glissement_terrain: 'glissement de terrain', rupture_barrage: 'rupture de barrage', tsunami: 'tsunami',
}
export const fmtAlea = (v: string | null | undefined): string =>
  v == null ? '—' : (ALEA[v.toLowerCase()] ?? v.replace(/_/g, ' '))

/** RECETTE-2 (A5c/T6) — libellé d'une servitude d'utilité publique (SUP) depuis sa catégorie
 *  (nomenclature nationale GPU). Code connu → libellé officiel ; inconnu → « Servitude <code> »
 *  (jamais un code brut à underscores comme « EL10_Reunion_ass »). Le code exact reste dans le `i`. */
const SUP_LABELS: Record<string, string> = {
  AC1: 'Monuments historiques', AC2: 'Sites inscrits et classés', AC4: 'Secteur sauvegardé / AVAP',
  AS1: 'Protection des eaux potables et minérales', A1: 'Forêts de protection',
  A4: "Servitude de passage le long des cours d'eau", A5: "Canalisations d'eau et d'assainissement",
  EL3: 'Halage et marchepied', EL7: 'Alignement des voies', EL9: 'Accès au rivage',
  EL11: 'Routes express et déviations', I3: 'Canalisations de gaz', I4: "Lignes électriques",
  I6: 'Stockage souterrain de gaz', PT1: 'Protection des réceptions radioélectriques',
  PT2: 'Protection des transmissions radioélectriques', PT3: 'Réseaux de télécommunications',
  T1: 'Voies ferrées', T5: 'Dégagement des aérodromes', T7: 'Balisage aéronautique',
  PM1: 'Plan de prévention des risques naturels', PM2: 'Risques technologiques', PM3: 'Risques miniers',
  INT1: 'Voisinage des cimetières',
}
export const fmtSup = (categorie: string | null | undefined): string => {
  if (!categorie) return 'Servitude'
  const c = categorie.toUpperCase().trim()
  return SUP_LABELS[c] ?? `Servitude ${c}`
}

// FICHE-ORFEVRERIE-1 (Lot C/D, pts 20 & 28) — casse normale d'un nom de société/lieu écrit en
// CAPITALES (« SCCV LE JARDIN DE LA BOURGOGNE » → « SCCV Le Jardin de la Bourgogne », « TI PLUS
// FORMATION » → « Ti Plus Formation »). Les sigles de forme juridique restent en majuscules ; les
// petits mots de liaison restent en minuscules (hors première position). N'agit que sur un texte
// TOUT EN CAPITALES (sinon on respecte la casse d'origine, déjà soignée).
const _SIGLES = new Set(['SCCV', 'SCI', 'SARL', 'SAS', 'SASU', 'SA', 'EURL', 'SNC', 'SCA', 'GFA',
  'GAEC', 'EARL', 'SCM', 'SEM', 'SEML', 'OPH', 'HLM', 'CCAS', 'SDIS', 'EHPAD', 'CHU', 'CHR', 'RSMA'])
const _PETITS = new Set(['de', 'du', 'des', 'la', 'le', 'les', 'et', 'en', 'au', 'aux', 'sur', 'sous'])
export function casseSociete(s: string | null | undefined): string {
  if (!s) return ''
  const t = s.trim()
  if (t !== t.toUpperCase()) return t   // déjà en casse normale → on ne touche pas
  return t.toLowerCase().split(/\s+/).map((w, i) => {
    if (_SIGLES.has(w.toUpperCase())) return w.toUpperCase()
    if (i > 0 && _PETITS.has(w)) return w
    // garde les apostrophes/traits d'union : capitalise chaque segment
    return w.replace(/(^|[-'’])([a-zà-ÿ])/g, (_, sep, c) => sep + c.toUpperCase())
  }).join(' ')
}

// FICHES-V9 (planche Urbanisme) — pas de MAJUSCULES qui CRIENT dans une phrase servie : on
// minuscule les mots tout en capitales (« SANS déclaration » → « sans déclaration »), en gardant
// les sigles légitimes (PPR, PEB, DPU, ER, EBC, SUP, SAFER, GPU, PLU…). La première lettre de la
// phrase est remise en capitale ; on ne devine pas les noms propres (une minuscule déshurlée vaut
// mieux qu'un « Sans » fautif) — la casse exacte d'un lieu reste du ressort de la source.
const _SIGLES_OK = new Set(['PPR', 'PEB', 'DPU', 'ER', 'EBC', 'SUP', 'SAFER', 'GPU', 'PLU', 'JO',
  'DGAC', 'STAC', 'PM1', 'PM2', 'PM3', 'AUPM', 'TVA', 'RTAA', 'DOM', 'AS1', 'T5', 'PT1', 'PT2',
  'DIA', 'RNU', 'PPRI', 'PPRN', 'PPRT', 'ZAC', 'OAP', 'CU', 'SCI', 'SARL', 'SAS', 'EDF', 'ONF'])
export const deShout = (s: string | null | undefined): string => {
  if (!s) return ''
  const out = s.replace(/[A-ZÀ-Ý][A-ZÀ-Ý0-9'’-]{1,}/g, (w) => {
    const core = w.replace(/[^A-ZÀ-Ý0-9]/g, '')
    return _SIGLES_OK.has(core) ? w : w.toLowerCase()
  })
  // capitale de début de phrase (jamais sur un sigle gardé)
  return out.replace(/^(\s*)([a-zà-ÿ])/, (_, sp, c) => sp + c.toUpperCase())
}

/** FICHE-V8 point C — retire d'une phrase servie les DATES DE MISE À JOUR de la donnée
 *  (« contacts à jour en MM/AAAA », « état au JJ/MM/AAAA », « mise à jour le … », « millésime … »).
 *  Les DATES DE DOCUMENT (approbation, délibération, arrêté, transfert de compétence daté, vente,
 *  permis) ne contiennent aucun de ces marqueurs : elles restent. Découpe en phrases et écarte
 *  CELLES qui portent un marqueur de fraîcheur — jamais une date d'acte. */
export const sansDateMaj = (s: string | null | undefined): string => {
  if (!s) return ''
  const marqueur = /(à\s+jour\s+(en|au|le)|état\s+au\b|mise?\s+à\s+jour\s+le|millésime)/i
  return s.split(/(?<=[.;])\s+/).map((p) => p.trim()).filter((p) => p && !marqueur.test(p))
    .join(' ').replace(/\s{2,}/g, ' ').trim()
}
