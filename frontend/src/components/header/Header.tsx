import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Fragment, useEffect, useRef, useState } from 'react'
import { banAutocomplete, deleteLogo, getCommunes, getEvents, getMarque, getMoi, getNotifPrefs, getParcelsGeojson, markEventRead, modPatrimoineSearch, parcelAt, patchDigestFrequence, patchNotifPref, postLogo, postMarque, postRetour, searchParcels, type LabuseEvent } from '../../lib/api'
import { estIdu, estSectionNumero, iduComplet, normSectionNumero, ilYA, fmtDateLong } from '../../lib/format'
import { communePastille, trierCommunes } from '../../lib/communes'
import { Chargement } from '../Loading'

// M87 P5.1 — REGROUPER les notifications : une ligne par commune quand plusieurs événements de même
// nature s'y produisent (« 8 nouveaux permis à Saint-Louis » + « Voir les 8 → »), au lieu de N lignes
// qui noient la cloche. Les événements sans commune (veilles de zone, système) restent en ligne propre.
// VEILLE-2 (Lot 3) — LA CLOCHE DU HAUT porte une LISTE FERMÉE de quatre catégories, chacune son
// libellé et son clic : parcelle suivie (→ fiche), Radar (→ annonce), marché (→ fiche), nouveauté de
// l'app (→ page Sources). Tout autre kind d'event_log n'apparaît pas côté client (filtré au back).
const _NOM_KIND: Record<string, string> = {
  parcelle_suivie: 'changements sur vos parcelles suivies',   // → fiche
  radar: 'nouvelles annonces de vos veilles',                 // → annonce
  bascule: 'basculements de statut', bodacc: 'procédures BODACC', match: 'correspondances de marché', // → fiche
  nouveaute: 'nouveautés de LABUSE',                          // → page Sources
}

// RETOURS-11 A5 — HUMANISATION des libellés bruts servis à la cloche. Deux sources de « clés brutes » :
//   · le STATUT interne du Radar (`en_vente_longue`, `a_reverifier`, `retiree_sans_vente`…) inséré tel
//     quel dans le titre par pige/cycle.py (« Statut → en_vente_longue — bien #58 (Saint-Denis) ») ;
//   · la RÉFÉRENCE technique « bien #58 » (id interne, aucun sens pour le client).
// On traduit ce qu'on SAIT lire, sans rien inventer : le statut → phrase française, « bien #N » retiré.
// La commune (entre parenthèses dans le titre d'origine, ou e.commune) est conservée quand présente.
const _STATUT_HUMAIN: Record<string, string> = {
  en_vente_longue: 'En vente depuis plus de 90 jours',
  a_reverifier: 'Annonce à revérifier (plus de 60 jours sans confirmation)',
  retiree_sans_vente: 'Retirée sans vente constatée',
  retiree: 'Annonce retirée',
  vendue: 'Vendue (mutation DVF constatée)',
  active: 'Remise en vente',
}
// remplace toute clé brute résiduelle qui apparaîtrait dans un texte libre (défense en profondeur).
const _CLE_BRUTE = /\b(en_vente_longue|retiree_sans_vente|a_reverifier|retiree|vendue|active)\b/g
function _detechnifier(s: string): string {
  // retire « bien #58 » et «  — bien #58 » (référence interne) puis toute clé brute restante.
  return s.replace(/\s*[—-]?\s*bien\s*#\d+/gi, '').replace(_CLE_BRUTE, (k) => _STATUT_HUMAIN[k] ?? k).trim()
}
// Titre HUMAIN d'un événement : reconstruit les titres Radar « Statut → <clé> — bien #N (Commune) »
// en « <phrase française> — <Commune> » ; sinon nettoie le titre existant (retrait clé/technique).
function titreHumain(e: LabuseEvent): string {
  const t = e.titre ?? ''
  const m = t.match(/statut\s*[→:>-]+\s*([a-z_]+)/i)   // « Statut → en_vente_longue … »
  if (m && _STATUT_HUMAIN[m[1]]) {
    const commune = e.commune ?? (t.match(/\(([^)]+)\)\s*$/)?.[1] ?? '')
    return commune ? `${_STATUT_HUMAIN[m[1]]} — ${commune}` : _STATUT_HUMAIN[m[1]]
  }
  return _detechnifier(t) || t
}
type Bloc =
  | { type: 'single'; e: LabuseEvent }
  | { type: 'groupe'; cle: string; nature: string; commune: string; items: LabuseEvent[] }
function grouperEvents(items: LabuseEvent[]): Bloc[] {
  const par = new Map<string, LabuseEvent[]>()
  for (const e of items) {
    const cle = e.commune ? `${e.kind}|${e.commune}` : `__solo__${e.id}`
    if (!par.has(cle)) par.set(cle, [])
    par.get(cle)!.push(e)
  }
  const out: Bloc[] = []
  for (const [cle, es] of par) {
    if (es.length >= 2 && es[0].commune)
      out.push({ type: 'groupe', cle, nature: _NOM_KIND[es[0].kind] ?? 'événements', commune: es[0].commune, items: es })
    else for (const e of es) out.push({ type: 'single', e })
  }
  return out
}
import { useApp } from '../../store/useApp'
import { ListPaginationFooter, PAGE_SIZE } from '../ListPagination'
import { AddressAutocomplete, type AddressSelection } from '../AddressAutocomplete'
import { CP_COMMUNES } from '../panel/FiltreLabuse'
import { Bouton } from '../ui/Bouton'
import { Case } from '../ui/Case'

// RETOURS-1 R2 (Vic) — le retrait du CP par M65 P7 est ANNULÉ : le sélecteur de communes
// ré-affiche le code postal (source unique CP_COMMUNES, table mesurée du panneau).
const CP_PAR_COMMUNE: Record<string, string> = Object.fromEntries(CP_COMMUNES.map(([cp, nom]) => [nom, cp]))

export function Omnibox() {
  // CONNEXIONS-2 Lot 8 (C1) — la barre résout, dans l'ordre : IDU · SIREN/SIRET · nom de propriétaire ·
  // projet du compte · commune · adresse. Nom et SIREN ouvrent Scan patrimoine à l'ÉTAT 2 (propriétaire
  // posé, via setM02Prefill) ; un projet ouvre le projet (setOpenProjet). La résolution propriétaire
  // RÉUTILISE la recherche self-contained de Scan patrimoine (modPatrimoineSearch) — pas une 4e impl.
  const { focusParcelle, setView, commune, setToast, setM02Prefill, setModule } = useApp()
  const geo = useQuery({ queryKey: ['geojson', commune], queryFn: getParcelsGeojson, enabled: commune != null })
  const ouvrirScan = (siren: string) => { setM02Prefill(siren); setModule('patrimoine') }
  // M55-B point 3 : la recherche « lancée » (loupe ou Entrée sans suggestion) doit se VOIR —
  // spinner sobre dans le bouton pendant la résolution ; l'état vide reste le toast honnête.
  const [searching, setSearching] = useState(false)

  const revision = useRef(0)
  useEffect(() => () => { revision.current++ }, [])
  const annulerRecherche = () => { revision.current++; setSearching(false) }
  const ouvrirParcelle = (idu: string) => {
    setView('cartes')
    focusParcelle(idu, { fiche: true })
  }

  // raccourci « / » → focus de l'omnibox (le kbd a disparu mais le raccourci reste, pratique)
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === '/' && document.activeElement?.tagName !== 'INPUT') {
        e.preventDefault()
        document.querySelector<HTMLInputElement>('[data-omnibox]')?.focus()
      }
    }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [])

  // M13-B1 : la barre du HAUT est désormais une VRAIE autocomplétion d'adresse (source interne
  // /adresses/autocomplete). Choisir une suggestion → atterrissage DIRECT sur la parcelle
  // (l'idu accompagne la suggestion ; repli parcelAt si absent). Le champ reste polyvalent :
  // Entrée SANS suggestion sélectionnée retombe sur la recherche COMMUNE puis IDU (onEnterRaw).

  // atterrissage à partir d'une suggestion d'adresse choisie
  // MINI-CORRECTIONS-1 (pt 4) — choisir une proposition de la liste doit TOUJOURS aboutir à une parcelle :
  //  1. l'idu rattaché à l'adresse (atterrissage direct sur la parcelle de l'adresse) ;
  //  2. sinon la parcelle QUI CONTIENT le point géocodé (parcelAt, distance 0) ;
  //  3. sinon la parcelle la PLUS PROCHE, avec sa distance indiquée (parcelAt la sert désormais —
  //     point BAN sur voirie/hors cadastre). On n'affiche plus « aucune adresse/aucune parcelle »
  //     tant que la base n'est pas vide (cas où idu ET parcelle la plus proche sont absents).
  const ouvrirAdresse = async (sel: AddressSelection, demande: number) => {
    if (sel.idu) { ouvrirParcelle(sel.idu); return }
    const at = await parcelAt(sel.lon, sel.lat).catch(() => null)
    if (revision.current !== demande) return
    if (at?.idu) {
      ouvrirParcelle(at.idu)
      if (at.distance_m != null && at.distance_m > 0) {
        setToast(`« ${sel.label} » — pas de parcelle exactement à ce point ; ouverture de la plus proche (${Math.round(at.distance_m)} m).`)
      }
      return
    }
    setToast(`« ${sel.label} » localisée, mais aucune parcelle en base à ce point.`)
  }

  // CONNEXIONS-2 Lot 8 (C1) — résolution multi-type par la barre du bandeau. Ordre : IDU · SIREN/SIRET ·
  // nom de propriétaire · projet · commune · adresse. (Commune AVANT adresse : sinon « Saint-Paul »
  // serait géocodé en une parcelle au lieu d'ouvrir le périmètre de la commune — écart assumé.)
  const onEnterRaw = async (raw: string) => {
    if (!raw) return
    const demande = ++revision.current
    setSearching(true)
    try {
      const val = raw.trim()
      const dg = val.replace(/\s+/g, '')

      // 1. IDU explicite → fiche
      if (estIdu(val)) {
        const idu = iduComplet(dg.toUpperCase())
        const localHit = geo.data?.features.find((f) => String(f.properties?.idu ?? '').toUpperCase() === idu)
        if (localHit) { ouvrirParcelle(idu); return }
        const rem = await searchParcels(idu, { ileEntiere: true }).catch(() => [])
        if (revision.current !== demande) return
        const exacte = rem.find((r) => iduComplet(r.idu).toUpperCase() === idu)
        if (exacte) { ouvrirParcelle(exacte.idu); return }
        if (idu.length === 14 && /[A-Z]/.test(idu)) {
          setToast(`Aucune parcelle « ${idu} » trouvée.`)
          return
        }
        if (rem[0]) { ouvrirParcelle(rem[0].idu); return }
      }

      // 2. SIREN (9) / SIRET (14) → Scan patrimoine à l'état 2 (propriétaire posé)
      if (/^\d{9}$/.test(dg) || /^\d{14}$/.test(dg)) { ouvrirScan(dg.slice(0, 9)); return }

      // 2bis. RÉFÉRENCE CADASTRALE COURTE (section + numéro, ex. « BW0917 ») — RETOURS-12 T1.
      // Grammaire UNIQUE (estSectionNumero/normSectionNumero, LOI-3), résolue AVANT le nom de
      // propriétaire (sinon « BW0917 » — qui contient des lettres — filerait en recherche d'owner).
      // Jamais de choix au hasard : plusieurs communes → on présélectionne celle du contexte si elle
      // correspond, sinon on nomme les communes et on demande de préciser (jamais muet).
      if (estSectionNumero(val)) {
        const needle = normSectionNumero(val)
        const cands = (await searchParcels(needle, { ileEntiere: true }).catch(() => []))
          .filter((r) => iduComplet(r.idu).toUpperCase().endsWith(needle))
        if (revision.current !== demande) return
        if (cands.length === 1) { ouvrirParcelle(cands[0].idu); return }
        if (cands.length > 1) {
          const daccord = commune ? cands.find((c) => c.commune === commune) : undefined
          if (daccord) { ouvrirParcelle(daccord.idu); return }
          const comms = [...new Set(cands.map((c) => c.commune))]
          setToast(`« ${val.toUpperCase()} » existe dans ${comms.length} communes (${comms.slice(0, 4).join(', ')}${comms.length > 4 ? '…' : ''}) — ouvrez la commune, puis ressaisissez la référence.`)
          return
        }
        setToast(`Aucune parcelle « ${val.toUpperCase()} » (référence section + numéro) sur l'île.`)
        return
      }

      // 3. NOM de propriétaire → Scan patrimoine état 2 (réutilise la recherche de Scan patrimoine)
      if (/[a-zA-Zà-ÿ]/.test(val)) {
        // SCAN-FIX-1 (pt 8) — la recherche renvoie désormais { resultats, total, masqués } (plus une liste nue).
        const res = await modPatrimoineSearch(val).catch(() => null)
        const owners = res?.resultats ?? []
        if (revision.current !== demande) return
        if (owners[0]) { ouvrirScan(owners[0].siren); return }
      }

      // RECETTE-2 S5 (décision Vic) — « commune » et « nom de projet » RETIRÉS des formats
      // acceptés de la barre : ni annoncés (placeholder/suggestions), ni résolus ici. Le
      // sélecteur de communes du bandeau (« Toute l'île ») reste le chemin pour cadrer une commune.

      // IDU partiel / recherche parcelle
      const qn = val.toUpperCase().replace(/\s+/g, '')
      const hit = geo.data?.features.find((f) => {
        const idu = String(f.properties?.idu ?? '').toUpperCase()
        return idu.includes(qn) || idu.slice(8).includes(qn)
      })
      if (hit) { ouvrirParcelle(String(hit.properties?.idu)); return }
      const remote = await searchParcels(qn, { ileEntiere: true }).catch(() => [])
      if (revision.current !== demande) return
      if (remote[0]) { ouvrirParcelle(remote[0].idu); return }

      // 7. ADRESSE libre → 1re suggestion interne → parcelle
      if (/[a-zA-Zà-ÿ]/.test(val)) {
        const feats = await banAutocomplete(val).catch(() => [])
        if (revision.current !== demande) return
        if (feats[0]) { await ouvrirAdresse({ label: feats[0].label, lon: feats[0].lon, lat: feats[0].lat, idu: feats[0].idu }, demande); return }
      }
      setToast(`Aucun résultat (IDU, SIREN, propriétaire ou adresse) pour « ${val} »`)
    } finally {
      if (revision.current === demande) setSearching(false)
    }
  }

  return (
    // FIX-NU3-2 (H-m03) — le champ de recherche RÉTRÉCIT au lieu de déborder : largeur idéale 360 px,
    // mais min-w-0 + max-w le laissent se contracter quand la fenêtre de bureau est en demi-écran
    // (la porte appareil.ts ne filtre que l'écran PHYSIQUE, pas la fenêtre).
    // RETOURS-18 (pt 7) — barre de recherche MOINS HAUTE (h-9 ≈ cloche) : logo, recherche, « Fiche
    // commune », Signaler, cloche et avatar partagent la même ligne de base dans l'en-tête h-14.
    <div className="flex h-9 w-full min-w-0 max-w-[360px] items-center gap-2 rounded-md border border-line-2 bg-surface-3 px-3 transition-colors duration-quick focus-within:border-mint">
      {/* DA §10 — LA LOUPE EST DANS LE CHAMP (leading). Elle reste cliquable (lance la recherche
          sur le texte courant) ; pendant la résolution elle devient un spinner sobre (M55-B). */}
      <button
        onClick={() => {
          const el = document.querySelector<HTMLInputElement>('[data-omnibox]')
          if (el) onEnterRaw(el.value.trim())
        }}
        aria-label="Lancer la recherche" aria-busy={searching}
        className="flex h-6 w-6 shrink-0 items-center justify-center text-txt-faint transition-colors duration-quick hover:text-mint disabled:cursor-wait">
        {searching ? (
          /* CHARGEMENT-1 — l'indicateur unique (points menthe) pendant la résolution de la recherche. */
          <Chargement variant="inline" />
        ) : (
          <svg viewBox="0 0 20 20" className="h-[15px] w-[15px]">
            <circle cx="9" cy="9" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.7" />
            <line x1="13" y1="13" x2="17.5" y2="17.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
          </svg>
        )}
      </button>
      <AddressAutocomplete
        data-omnibox
        onTextChange={annulerRecherche}
        onSelect={(sel) => ouvrirAdresse(sel, ++revision.current)}
        onEnterRaw={onEnterRaw}
        // RECETTE-2 S5 (décision Vic) — l'omnibox propose les grammaires QUI ATTERRISSENT :
        // adresse, référence cadastrale, propriétaire (PM) et SIREN. « commune » et « projet »
        // sont retirés des formats acceptés (le cadrage commune passe par le sélecteur du bandeau).
        // GEOPF-3 — + lieu_dit (BD NYME) : un lieu-dit ATTERRIT (un clic zoome sur le secteur).
        grammaires={['adresse', 'cadastre', 'proprietaire', 'siren', 'lieu_dit']}
        onPick={(it) => {
          if ((it.type === 'siren' || it.type === 'proprietaire') && it.siren) ouvrirScan(it.siren)
        }}
        placeholder="Rechercher : IDU, SIREN, propriétaire, adresse…"
        aria-label="Rechercher une parcelle, une adresse, un propriétaire ou un SIREN"
        className="w-full min-w-0 bg-transparent text-xs text-txt placeholder:text-txt-mut focus:outline-none"
      />
    </div>
  )
}

// M55-D stage 3 : AddFilter (popover « Filtres (N) ») + NumField RETIRÉS du header — les filtres
// vivent désormais dans la section repliable « Filtres » du panneau gauche (LeftPanel).

// M55-D stage 9 bloc 3 — « le périmètre PROPOSE, le filtre DISPOSE » : le sélecteur du header
// est RESTAURÉ (mono-commune) — choisir « Saint-Leu » zoome la carte ET pré-coche son CP dans le
// filtre Communes (setCommune : vue + pré-coche) ; le client décoche librement au panneau (la
// carte reste où elle est — sens unique). « Toute l'île » dézoome ET décoche. En MULTI (≥2,
// posé au panneau), le header devient une VUE (« 3 communes ») dont le clic ouvre le panneau.
// RECETTE-4 — le sélecteur « Toute l'île ▾ » de l'en-tête est RETIRÉ : choisir une commune y appelait
// `setCommune` (cadrage carte + pré-coche filtre + chargement geojson de toute la commune) qui faisait
// « mouliner puis bloquer » l'app. Le FILTRE par commune reste dans le panneau Filtres. À sa place, un
// SEUL bouton « Fiche commune ▾ » qui ouvre la liste des 24 communes ; choisir une commune ouvre SA FICHE
// (`setContexteCommune`, volet flottant) — SANS filtrer ni recharger la carte (aucun `setCommune`).
function CommuneSelect() {
  const { commune, focusCommune, setCommune, setContexteCommune } = useApp()
  const [open, setOpen] = useState(false)
  const communes = useQuery({ queryKey: ['communes'], queryFn: getCommunes })
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open])
  const pick = (c: string) => { focusCommune(c); setOpen(false) }
  return (
    <div className="relative shrink-0">
      {/* RETOURS-19 (pt 5) — bouton SECONDAIRE de l'en-tête, identique à « Signaler » (plus d'ambre) :
          liseré neutre au repos, aplat vert plein / encre sombre quand le menu est ouvert. */}
      {/* RETOURS-21 (pt 7) — EXACTEMENT la hauteur de la barre de recherche (`h-9`), alignée haut/bas. */}
      <button onClick={() => setOpen((o) => !o)} data-commune-select data-fiche-commune-menu aria-pressed={open}
        className={`flex h-9 shrink-0 items-center gap-1.5 rounded-lg border px-3 text-xs transition-colors duration-quick ${
          open ? 'border-mint bg-mint font-medium text-mint-ink' : 'border-line-2 text-txt-mut hover:text-txt'}`}>
        {/* RETOURS-20 (pt 1) — plus de chevron sur le bouton « Fiche commune ». */}
        Fiche commune
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          {/* COMMUNE-FIX-2 — le menu « Fiche commune » refait : largeur AJUSTÉE AU CONTENU (w-max, plus de
              320px fixe), apparition animée comme les autres déroulants (`.floating` → @keyframes apparition),
              et les 24 communes sur DEUX COLONNES, triées alphabétiquement (article ignoré), chacune avec son
              code postal. Choisir = ouvrir la FICHE de la commune (volet), jamais filtrer la carte. */}
          <div className="floating absolute left-0 top-9 z-20 grid max-h-[70vh] w-max grid-cols-2 gap-x-1 overflow-y-auto p-1.5">
            <button className="hover-fill col-span-2 rounded-lg px-3 py-2 text-left text-xs" aria-pressed={!commune} onClick={() => { setCommune(null); setContexteCommune(null); setOpen(false) }}>Toute l’île</button>
            {trierCommunes(communes.data ?? [], (c) => c.commune).map((c) => (
              <button key={c.insee} data-fiche-commune aria-pressed={commune === c.commune} style={commune === c.commune ? { background: 'var(--mint-bg)', color: 'var(--mint)' } : undefined} onClick={() => pick(c.commune)}
                /* RETOURS-18 (pt 10) — SURVOL VERT (aplat vert opaque, encre sombre) via `.hover-fill`,
                   comme les lignes de la fiche parcelle et les cases d'outils — plus de survol gris. */
                className="hover-fill group flex min-w-0 items-center justify-between gap-3 whitespace-nowrap rounded-lg px-3 py-2 text-left text-xs text-txt transition-colors duration-quick">
                <span className="truncate">{communePastille(c.commune)}</span>
                <span className="shrink-0 font-mono text-[11px] tabular-nums text-txt-dim group-hover:text-[color:var(--ink)]/70">{CP_PAR_COMMUNE[c.commune] ?? c.insee}</span>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  )
}

// M55-D stage 3 : le header ne porte aucun filtre. RECETTE-4 — ne reste que le bouton « Fiche commune ▾ ».
function FilterChips() {
  // FIX-NU3-2 (H-m03) — le badge « Fiche commune » (secondaire, aussi atteignable par la fiche commune)
  // est masqué sous ~560 px pour qu'une fenêtre de bureau rétrécie ne chevauche plus la recherche.
  return (
    <div className="hidden min-[560px]:flex min-w-0 items-center gap-2">
      <CommuneSelect />
    </div>
  )
}

// M9 lot 4 : le toggle carte « Verdict / Mutabilité » est RETIRÉ. Le potentiel de
// transformation (fond de l'ancien mode Mutabilité) vit désormais dans la fiche, à la
// parcelle (bloc « Potentiel de transformation »), alimenté par le ratio SDP consommée/
// autorisée du bloc D + le signal surélévation. Cf. reports/m9-fiche/SYNTHESE-M9.md.

// M85 — date relative sobre. CHASSE-FIX-1 (A-3) — délègue au formateur unique `ilYA` (fuseau Réunion) ;
// repli sur la chaîne brute si elle n'est pas une date lisible (comportement historique conservé).
function tempsRelatif(iso: string): string {
  return ilYA(iso) || iso
}

// RETOURS-11 A6 — date ISO (jour) → « 4 septembre 2026 » (échéances du compte). CHASSE-FIX-1 (A-3) —
// via `fmtDateLong` (fuseau Réunion) ; repli brut si illisible.
function dateFr(iso: string): string {
  const r = fmtDateLong(iso)
  return r === '—' ? iso : r
}

export function NotifBell() {   // RETOURS-19 (pt 2) — exportée pour le test du compteur « non vues ».
  const [open, setOpen] = useState(false)
  // M104 P3 — la config des recherches sauvegardées (NL, exemples, liste) a déménagé dans la
  // section Surveillance (volet Critères) : la cloche affiche des événements, rien d'autre.
  const qc = useQueryClient()
  const { select, setView, openSources, openSurveillance } = useApp()
  // RETOURS-11 A5 (T4) — pagination par 200 (ListPaginationFooter). `limite` grandit au clic ; la
  // clé de query l'inclut pour refetch. « Voir plus » n'apparaît que si la fenêtre est pleine.
  const [limite, setLimite] = useState(PAGE_SIZE)
  const ev = useQuery({ queryKey: ['events', limite], queryFn: () => getEvents(limite), refetchInterval: 60_000 })
  // M87 P5 — l'en-tête est DÉRIVÉ du registre (jamais écrit à la main) : on ne promet que le détectable.
  // RECETTE-4 — l'intro Notifications (libellés d'en-tête cloche) est retirée : plus de requête entete-cloche.
  const invalidate = () => { qc.invalidateQueries({ queryKey: ['events'] }); qc.invalidateQueries({ queryKey: ['events-count'] }) }
  const readOne = useMutation({ mutationFn: markEventRead, onSuccess: invalidate })
  // RETOURS-17 — « tout lire » retiré de l'en-tête : plus de mutation markAll (le ✓ par ligne reste).
  // M87 P5.1 — la carte d'un événement, réutilisée en ligne seule ET dans un groupe déplié.
  const carte = (e: LabuseEvent) => (
    <div key={e.id} className={`hover-fill rounded-lg border px-3 py-2 ${e.lu ? 'border-line-2 opacity-55' : 'border-line-2 bg-bg-2'}`}>
      {/* DA §15 — non-lue en PORTE (fond bg-2) + pastille AMBRE ; lues estompées à 55 %. */}
      <div className="flex items-center gap-2">
        {/* FIX-FINAL-1 (NU-F-039) — l'état lu/non-lu ne tenait qu'à la COULEUR de la pastille : on ajoute
            une étiquette accessible (role img + aria-label) pour les lecteurs d'écran / le daltonisme. */}
        <span className="dot shrink-0" role="img" aria-label={e.lu ? 'Lue' : 'Non lue'}
              style={{ background: e.lu ? 'var(--line-3)' : 'var(--amber)' }} />
        {e.demo && <span className="rounded-full bg-surface-3 px-1.5 py-0.5 text-[8.5px] font-medium text-txt-dim">DÉMO</span>}
        <button onClick={() => {
            // RETOURS-19 (pt 2) — CLIQUER la notif la marque LUE (son point disparaît), en plus d'ouvrir sa cible.
            if (!e.lu) readOne.mutate(e.id)
            if (e.idu) { setView('cartes'); select(e.idu) }
            else if (e.lien?.startsWith('/sources')) openSources()
            // VEILLE-2 (Lot 3) — Radar : le lien est l'ANNONCE (http) → ouvrir dans un onglet.
            else if (/^https?:\/\//.test(e.lien ?? '')) window.open(e.lien!, '_blank', 'noopener')
            else if (e.lien?.startsWith('/copilote')) setView('copilote')
            // GB-026 — notif de Veille (veille_zone/foncier) : lien « …#surveillance=… » ouvre le bon
            // volet. A-08-3 — le volet 'secteurs' a été retiré : on n'accepte que les volets réels
            // (parcelles / criteres) ; toute autre valeur ouvre la Veille sur 'parcelles'.
            else if (e.lien?.includes('#surveillance=')) {
              const t = e.lien.split('#surveillance=')[1]
              openSurveillance(t === 'criteres' ? 'criteres' : 'parcelles')
            }
            setOpen(false)
          }}
          className="min-w-0 flex-1 truncate text-left text-xs text-txt hover:text-txt-hi">{titreHumain(e)}</button>
        {!e.lu && <button onClick={() => readOne.mutate(e.id)} className="shrink-0 text-[11px] text-txt-dim hover:text-mint" aria-label="Marquer comme lu">✓</button>}
      </div>
      {e.detail && <p className="mt-0.5 whitespace-pre-line text-[11px] leading-snug text-txt-dim">{_detechnifier(e.detail)}</p>}
      <p className="mt-0.5 flex items-center gap-1.5 text-[9px] text-txt-dim">
        {e.source && <><span className="font-medium text-txt-mut">{e.source}</span><span>·</span></>}
        <span className="font-mono">{tempsRelatif(e.ts ?? e.date)}</span>
      </p>
    </div>
  )
  // M85 — préférences par type et par canal (cloche / e-mail), l'écran minimal in-app.
  const [prefsOpen, setPrefsOpen] = useState(false)
  const [ouverts, setOuverts] = useState<Set<string>>(() => new Set())   // M87 P5.1 — groupes dépliés
  const notifPrefs = useQuery({ queryKey: ['notif-prefs'], queryFn: getNotifPrefs, enabled: open && prefsOpen })
  const setPref = useMutation({ mutationFn: patchNotifPref, onSuccess: () => { invalidate(); qc.invalidateQueries({ queryKey: ['notif-prefs'] }) } })
  // VEILLE-FIX-2 (Lot C) — la FRÉQUENCE des mails (quotidien / hebdo / cloche seule), réglable ici.
  const setFreq = useMutation({ mutationFn: patchDigestFrequence, onSuccess: () => qc.invalidateQueries({ queryKey: ['notif-prefs'] }) })
  // RETOURS-18 (pt 4) — la cloche CLIENT ne montre QUE les notifications qui le concernent : liste
  // BLANCHE des kinds (_NOM_KIND). Tout kind d'EXPLOITATION/ADMIN est écarté ICI en défense de
  // profondeur, même s'il franchissait le filtre serveur — et le compteur « non lues » suit la même
  // liste (plus de badge gonflé par des événements d'exploitation).
  const itemsClient = (ev.data?.items ?? []).filter((e) => e.kind in _NOM_KIND)
  // RETOURS-19 (pt 2) — le COMPTEUR (badge) compte les NON VUES : les événements arrivés depuis la
  // dernière OUVERTURE de la cloche. Ouvrir la cloche marque tout comme VU (`vuMax` = plus grand id vu,
  // persisté) → le badge retombe à 0. Le POINT de chaque ligne, lui, reste tant que la notif n'est pas
  // CLIQUÉE (état `lu`, serveur) — « vu » (badge) et « lu » (point) sont deux choses distinctes.
  const [vuMax, setVuMax] = useState<number>(() => { try { return Number(localStorage.getItem('labuse:notif-vu-max') || 0) } catch { return 0 } })
  const nonVues = itemsClient.filter((e) => e.id > vuMax).length
  const unread = itemsClient.filter((e) => !e.lu).length   // NON LUES — l'en-tête du volet (« Notifications · N ») l'affiche.
  const marquerVues = () => {
    const m = itemsClient.reduce((mx, e) => Math.max(mx, e.id), vuMax)
    if (m !== vuMax) { setVuMax(m); try { localStorage.setItem('labuse:notif-vu-max', String(m)) } catch { /* privé/quota */ } }
  }
  // ouvrir la cloche = tout VU (badge → 0) ; fermer n'y touche pas.
  const toggleCloche = () => setOpen((o) => { const n = !o; if (n) marquerVues(); return n })
  // GB-004 : Escape ferme le dropdown Notifications (il n'avait aucun handler clavier — seul le clic sur
  // le backdrop fermait). Aligné sur le patron des overlays. Listener actif uniquement quand ouvert.
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open])
  // RETOURS-11 A6 — « Préférences de notifications » (menu Mon compte) ouvre la cloche sur son volet
  // Préférences (les réglages cloche/e-mail par type vivent ICI ; pas de duplication d'écran).
  useEffect(() => {
    const h = () => { setOpen(true); setPrefsOpen(true) }
    window.addEventListener('labuse:open-notif-prefs', h)
    return () => window.removeEventListener('labuse:open-notif-prefs', h)
  }, [])
  return (
    <div className="relative">
      {/* RETOURS-9 (Q9) — la cloche OUVERTE devient pleine de sa couleur (vert, encre sombre), pas un liseré. */}
      {/* NU5-FIX-1 (F4) — label-in-name : le nom accessible CONTIENT le texte visible (« 99+ ») pour que
          la commande vocale (« clique 99+ ») marche et que le lecteur d'écran annonce le compte. */}
      <button onClick={toggleCloche}
        aria-label={nonVues ? `Notifications ${nonVues > 99 ? '99+' : nonVues} non vues` : 'Notifications'}
        aria-pressed={open}
        className={`relative flex h-9 w-9 items-center justify-center rounded-full border transition-colors duration-quick ${
          open ? 'border-mint bg-mint text-mint-ink' : 'border-line-2 bg-surface-3 text-txt-mut hover:text-txt'}`}>
        <svg viewBox="0 0 20 20" className="h-[18px] w-[18px]">
          <path d="M10 3 a4 4 0 0 1 4 4 v3 l1.5 2.5 h-11 L6 10 V7 a4 4 0 0 1 4-4Z" fill="none" stroke="currentColor" strokeWidth="1.4" />
          <path d="M8.5 15 a1.5 1.5 0 0 0 3 0" fill="none" stroke="currentColor" strokeWidth="1.4" />
        </svg>
        {nonVues > 0 && (
          // NU5-FIX-1 (F4) — le compte est DÉCORATIF (déjà porté par l'aria-label « Notifications (N
          // non lues) ») : aria-hidden pour que le texte visible du bouton n'entre pas en conflit avec
          // son nom accessible (label-in-name) et ne soit pas annoncé deux fois.
          <span aria-hidden className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-mint px-1 font-mono text-[9px] font-bold text-mint-ink">
            {nonVues > 99 ? '99+' : nonVues}{/* RETOURS-19 (pt 2) — badge = NON VUES (remis à 0 à l'ouverture) ; capé 99+ */}
          </span>
        )}
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="floating absolute right-0 top-11 z-20 flex max-h-[70vh] w-[min(440px,92vw)] flex-col overflow-hidden">
            {/* M104 P3 — en-tête refondu : classes du panneau brief (DA-ACCUEIL-BRIEF-v1, même
                famille de surface) — titre mono capitales + actions à droite, UNE ligne. */}
            <header data-notif-entete className="flex shrink-0 items-center gap-3 border-b border-line px-[22px] py-4">
              {/* M16-B5 : plus d'incohérence « 0 non lue » sur liste pleine — « à jour » quand tout est lu */}
              <h2 className="m-0 whitespace-nowrap font-mono text-[11px] uppercase tracking-[.16em] text-txt-mut">
                Notifications{unread > 0 ? ` · ${unread}` : ''}
              </h2>
              {/* RETOURS-17 — les actions « préférences » et « tout lire » sont RETIRÉES de l'en-tête
                  Notifications (demande Vic). Le volet Préférences reste atteignable par l'événement
                  `labuse:open-notif-prefs` ; `markAll`/`markOne` restent câblés (✓ par ligne). */}
            </header>
            {/* M85 — l'écran minimal : par type, cloche / e-mail / les deux / rien. */}
            {prefsOpen && (
              <div data-notif-prefs className="shrink-0 border-b border-line bg-surface-2 px-4 py-3">
                <p className="mb-2 text-[11px] font-medium text-txt">Que recevoir, et où ?</p>
                {/* RETOURS-11F3 A5 — TROIS canaux : cloche · brief (du matin) · e-mail, par type. */}
                <div className="grid grid-cols-[1fr_auto_auto_auto] items-center gap-x-4 gap-y-2 text-[11px]">
                  <span className="text-txt-dim">Type</span>
                  <span className="text-center text-txt-dim">Cloche</span>
                  <span className="text-center text-txt-dim">Brief</span>
                  <span className="text-center text-txt-dim">E-mail</span>
                  {(notifPrefs.data?.types ?? []).map((t) => (
                    <Fragment key={t.key}>
                      <span className="text-txt">{t.label}{t.verrou && <span className="text-txt-dim"> · toujours actif</span>}</span>
                      <Case checked={t.cloche} aria-label={`${t.label} — cloche`} data-pref={`${t.key}-cloche`}
                        onChange={(e) => setPref.mutate({ pref_type: t.key, cloche: e.target.checked, email: t.email, brief: t.brief })}
                        className="mx-auto" />
                      {/* BRIEF — canal du matin, applicable aux chaînes 1+2 seulement (chaîne 3 = immédiat → grisé). */}
                      <Case checked={t.brief && !t.brief_na} disabled={t.brief_na} aria-label={`${t.label} — brief`} data-pref={`${t.key}-brief`}
                        onChange={(e) => setPref.mutate({ pref_type: t.key, cloche: t.cloche, email: t.email, brief: e.target.checked })}
                        className="mx-auto" />
                      {/* M85-B — maintenance : e-mail VERROUILLÉ (non désactivable, conséquences réelles). */}
                      <Case checked={t.email} disabled={t.verrou} aria-label={`${t.label} — e-mail`} data-pref={`${t.key}-email`}
                        onChange={(e) => setPref.mutate({ pref_type: t.key, cloche: t.cloche, email: e.target.checked, brief: t.brief })}
                        className="mx-auto" />
                    </Fragment>
                  ))}
                </div>
                {/* VEILLE-FIX-2 (Lot C) — Fréquence des mails : quotidien · hebdo (lundi) · cloche seule. */}
                <div data-freq-mails className="mt-3 border-t border-line pt-3">
                  <p className="mb-1.5 text-[11px] font-medium text-txt">Fréquence des mails</p>
                  <div className="flex flex-wrap gap-1.5">
                    {([['quotidien', 'Quotidien'], ['hebdo', 'Hebdomadaire'], ['cloche_seule', 'Cloche seulement']] as const)
                      .filter(([v]) => (notifPrefs.data?.frequences ?? ['quotidien', 'hebdo', 'cloche_seule']).includes(v))
                      .map(([v, lbl]) => {
                        const actif = (notifPrefs.data?.frequence ?? 'quotidien') === v
                        return (
                          <button key={v} data-freq={v} aria-pressed={actif} disabled={setFreq.isPending}
                            onClick={() => setFreq.mutate(v)}
                            className={`rounded-full border px-2.5 py-1 text-[11px] transition ${actif ? 'border-mint bg-mint text-bg' : 'border-line-2 text-txt-mut hover:text-txt'}`}>
                            {lbl}
                          </button>
                        )
                      })}
                  </div>
                </div>
                <p className="mt-2 text-[10px] leading-snug text-txt-dim">La cloche est instantanée · le brief est le résumé du matin (Copilote) · l'e-mail est un résumé (7h, heure Réunion) : quotidien, hebdomadaire (lundi), ou aucun (cloche seulement). Tout décocher = ne rien recevoir.</p>
              </div>
            )}
            {/* RECETTE-4 — le paragraphe d'intro « Ce qui bouge sur vos parcelles suivies … réellement
                détecter. » de la page Notifications est RETIRÉ (décision Vic). */}
            <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2">
              {itemsClient.length === 0 && <p className="p-3 text-xs leading-snug text-txt-dim">Aucune notification pour l'instant — nous vous préviendrons dès qu'une parcelle suivie change ou qu'une de vos veilles se déclenche.</p>}
              {/* M87 P5.1 — REGROUPÉ par commune (une ligne + « Voir les N → ») ; sinon carte simple. */}
              {grouperEvents(itemsClient).map((b) => {
                if (b.type === 'single') return carte(b.e)
                const ouvert = ouverts.has(b.cle)
                const nonLus = b.items.filter((e) => !e.lu).length
                return (
                  <div key={b.cle} className={`rounded-lg border ${nonLus ? 'border-line-2 bg-bg-2' : 'border-line-2 opacity-55'}`}>
                    <div className="hover-fill flex items-center gap-2 rounded-lg px-3 py-2">
                      <span className="dot shrink-0" style={{ background: nonLus ? 'var(--amber)' : 'var(--line-3)' }} />
                      <span className="min-w-0 flex-1 truncate text-xs text-txt">
                        <b className="font-semibold">{b.items.length}</b> {b.nature} à {b.commune}
                      </span>
                      <button onClick={() => setOuverts((s) => { const n = new Set(s); n.has(b.cle) ? n.delete(b.cle) : n.add(b.cle); return n })}
                        className="shrink-0 text-[11px] text-txt-dim hover:text-mint">{ouvert ? 'Réduire ↑' : `Voir les ${b.items.length} →`}</button>
                    </div>
                    {ouvert && <div className="flex flex-col gap-1 px-2 pb-2">{b.items.map(carte)}</div>}
                  </div>
                )
              })}
              {/* RETOURS-11 A5 (T4) — « Voir plus » par 200. Le back ne renvoie pas de total ; on
                  n'affiche l'action QUE si la fenêtre est PLEINE (donc probablement d'autres après),
                  et « Voir plus » remonte la limite d'un cran. Compteur honnête : N chargées. */}
              {itemsClient.length >= limite && (
                <ListPaginationFooter shown={itemsClient.length} total={itemsClient.length + PAGE_SIZE}
                  onMore={() => setLimite((l) => l + PAGE_SIZE)} className="flex flex-wrap items-center gap-3 border-t border-line px-3 pt-2 text-[11px] text-txt-mut" />
              )}
            </div>
            {/* M104 P3 — l'encart « Vos veilles — alertes sur mesure » a DÉMÉNAGÉ dans la section
                Surveillance (volet Critères) : la cloche affiche des ÉVÉNEMENTS, rien d'autre.
                Un renvoi garde la boucle visible depuis ici — aucune régression, tout est là-bas. */}
            <div className="shrink-0 border-t border-line px-[22px] py-2.5">
              {/* RECETTE-2 (E5) — ouvre la PORTE Radar · Veille (page d'accueil, radarEcran='portes'),
                  plus l'écran annonces/critères ; libellé « Personnaliser les notifications → ». */}
              <button data-notif-vers-surveillance onClick={() => { useApp.getState().openRadar(); setOpen(false) }}
                className="text-[11px] text-mint hover:underline">
                Personnaliser les notifications →
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

// RETOURS-1 R1 (Vic) : « Proposer une amélioration » (SuggestionForm) est RETIRÉ du menu compte —
// doublon du bouton « Signaler » de la barre (SignalerButton → /retours). L'endpoint /suggestions
// reste au backend (réversible).

/** M54-EXPO-2 A6 — widget marque blanche : logo (upload body brut ≤512 Ko png/jpg/svg) + 3
 *  libellés. GET /moi/marque préremplit et prévisualise ; les documents brandés (dossier,
 *  briques…) portent déjà cette marque côté générateurs — on ne l'ajoute nulle part ailleurs. */
function MarqueForm() {
  const qc = useQueryClient()
  const m = useQuery({ queryKey: ['marque'], queryFn: getMarque })
  const [rs, setRs] = useState<string | null>(null)
  const [co, setCo] = useState<string | null>(null)
  const [me, setMe] = useState<string | null>(null)
  const d = m.data
  // valeurs affichées = édition locale si commencée, sinon la valeur serveur relue
  const vRs = rs ?? d?.raison_sociale ?? ''
  const vCo = co ?? d?.coordonnees ?? ''
  const vMe = me ?? d?.mention ?? ''
  const inval = () => qc.invalidateQueries({ queryKey: ['marque'] })
  const upLogo = useMutation({ mutationFn: (f: File) => postLogo(f), onSuccess: inval })
  const delLogo = useMutation({ mutationFn: () => deleteLogo(), onSuccess: inval })
  const save = useMutation({ mutationFn: () => postMarque({ raison_sociale: vRs, coordonnees: vCo, mention: vMe }), onSuccess: () => { inval(); setRs(null); setCo(null); setMe(null) } })
  const field = 'w-full rounded-md border border-line-2 bg-surface-3 px-2 py-1.5 text-[12px] text-txt placeholder:text-txt-dim'
  return (
    <div data-marque-form className="flex flex-col gap-2 p-3 text-[12px]">
      <div className="flex items-center gap-3">
        <div className="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-md border border-line-2 bg-surface-3">
          {d?.logo_data_uri ? <img data-marque-logo src={d.logo_data_uri} alt={d.raison_sociale ? `Logo ${d.raison_sociale}` : 'Logo de la marque'} className="max-h-full max-w-full" /> : <span className="text-[9px] text-txt-dim">logo</span>}
        </div>
        <div className="flex flex-col gap-1">
          <label className="cursor-pointer text-[11px] text-mint hover:underline">
            {upLogo.isPending ? 'Envoi…' : d?.has_logo ? 'Remplacer le logo' : 'Ajouter un logo'}
            <input type="file" accept="image/png,image/jpeg,image/svg+xml" className="hidden"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) upLogo.mutate(f) }} />
          </label>
          {d?.has_logo && <button onClick={() => delLogo.mutate()} className="text-left text-[10.5px] text-txt-dim hover:text-st-ecartee">Retirer</button>}
          <span className="text-[9.5px] text-txt-dim">png/jpg/svg · ≤ 512 Ko</span>
        </div>
      </div>
      {upLogo.isError && <p className="text-[10.5px] text-st-ecartee">Logo refusé (format ou taille).</p>}
      <input className={field} aria-label="Raison sociale" placeholder="Raison sociale" value={vRs} onChange={(e) => setRs(e.target.value)} />
      <input className={field} aria-label="Coordonnées (tél, email…)" placeholder="Coordonnées (tél, email…)" value={vCo} onChange={(e) => setCo(e.target.value)} />
      <input className={field} aria-label="Mention libre (bas de page)" placeholder="Mention libre (bas de page)" value={vMe} onChange={(e) => setMe(e.target.value)} />
      <Bouton niveau="primaire" ton="vert" data-marque-save className="mt-0.5 w-full" disabled={save.isPending} onClick={() => save.mutate()}>
        {save.isSuccess && rs === null ? '✓ Enregistré' : save.isPending ? 'Enregistrement…' : 'Enregistrer'}
      </Bouton>
      <p className="text-[10px] leading-snug text-txt-dim">Apparaît sur vos documents brandés (Dossier, briques PDF). Champs vides = rien ne s’imprime.</p>
    </div>
  )
}


/** M16-C — menu compte (avatar VL). RETOURS-1 R1 (Vic) : STATUT RÉEL du compte connecté — plan
 *  réel (comptes.plan, libellé/prix source unique offres.py via /moi) + e-mail. Compte interne =
 *  « Compte interne », jamais un prix. Plus aucune mention de l'ère pilote. */
function AccountMenu() {
  const [open, setOpen] = useState(false)
  const [marqueOpen, setMarqueOpen] = useState(false)   // M54-EXPO-2 A6
  // RETOURS-18 (pt 6) — ouvrir le compte FERME une fiche commune ouverte (le menu compte n'était pas
  // atteignable « par-dessus » elle). On nettoie `contexteCommune` à l'ouverture du menu.
  const setContexteCommune = useApp((s) => s.setContexteCommune)
  const moi = useQuery({ queryKey: ['moi'], queryFn: getMoi, enabled: open })
  const d = moi.data
  const close = () => { setOpen(false); setMarqueOpen(false) }
  return (
    <div className="relative">
      {/* RECETTE-PROD-1 (13) — ICÔNE utilisateur générique (style feather/lucide de l'app, comme les
          glyphes du Rail/LeftPanel) au lieu des initiales « VL » : plus aucune initiale calculée pour
          le compte. Même bulle (h-8 w-8, rond, bord), même taille, même comportement au clic. */}
      <button data-account-btn onClick={() => { if (!open) setContexteCommune(null); setOpen((o) => !o) }} aria-label="Mon compte"
        className="flex h-8 w-8 items-center justify-center rounded-full border border-line-2 bg-surface-3 text-mint transition-colors duration-quick hover:border-mint/50">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className="h-[17px] w-[17px]" aria-hidden="true">
          <path d="M19 21v-1a5 5 0 0 0-5-5h-4a5 5 0 0 0-5 5v1" />
          <circle cx="12" cy="8" r="4" />
        </svg>
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={close} />
          <div data-account-menu className="floating absolute right-0 top-11 z-20 flex w-[300px] flex-col overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
              <p className="label-caps">{marqueOpen ? 'Marque blanche' : 'Mon compte'}</p>
              {marqueOpen && <button onClick={() => setMarqueOpen(false)} className="text-[11px] text-txt-mut hover:text-txt">← retour</button>}
            </div>
            {marqueOpen ? (
              <MarqueForm />
            ) : (
              <div className="flex flex-col p-2 text-[12px]">
                {/* RETOURS-11 A6 — IDENTITÉ : e-mail + nom du compte. « Session locale (dev) » n'est
                    montrée QUE si le back dit mode !== 'compte' (jamais en prod, où le rideau d'auth
                    impose une session). */}
                <div className="rounded-lg bg-surface-2 px-3 py-2">
                  {/* RETOUCHES-1129 (n° 86) — l'intitulé dit ce qu'on lit : l'adresse e-mail (« Mail »). */}
                  <p className="text-[10px] uppercase tracking-wide text-txt-dim">{d?.mode === 'compte' ? 'Mail' : 'Compte'}</p>
                  {d?.mode === 'compte' ? (
                    <>
                      {d.email && <p className="mt-0.5 truncate text-txt">{d.email}</p>}
                      {/* CORRECTIFS-1 C3 — le nom ne s'affiche QUE s'il diffère de l'e-mail ET n'est pas
                          une valeur de test/placeholder (ex. « ton-email@test.com » : email-like ou « test »). */}
                      {d.nom && d.nom !== d.email && !d.nom.includes('@') && !/\btest\b/i.test(d.nom)
                        && <p className="mt-0.5 truncate text-[11px] text-txt-mut">{d.nom}</p>}
                    </>
                  ) : d ? (
                    <p className="mt-0.5 text-txt-dim">Session locale (dev) — aucun compte connecté.</p>
                  ) : (
                    <p className="mt-0.5 text-txt-dim">…</p>
                  )}
                </div>
                {/* ABONNEMENT + ÉCHÉANCE — « Intégral depuis le … » (depuis) ou « Essai jusqu'au … »
                    (essai_jusqu) ; compte interne sans prix. Dates lues du back, jamais inventées. */}
                <div className="mt-1.5 rounded-lg bg-surface-2 px-3 py-2">
                  <p className="text-[10px] uppercase tracking-wide text-txt-dim">Abonnement</p>
                  {d?.plan === 'interne' ? (
                    <p className="mt-0.5 text-txt">Compte interne</p>
                  ) : (
                    <>
                      <p className="mt-0.5 text-txt">Plan <b className="text-mint">{d?.plan_label ?? '…'}</b>
                        {d?.plan_eur_mois != null && <span className="text-txt-dim"> · {d.plan_eur_mois} €/mois</span>}</p>
                      {/* CORRECTIFS-1 C3 — ligne « [Plan] depuis le [date] » retirée (date d'ouverture
                          non fiable comme date d'abonnement). On garde l'échéance d'essai, utile. */}
                      {d?.essai_jusqu
                        ? <p className="mt-0.5 text-[10.5px] text-amber">Essai jusqu'au {dateFr(d.essai_jusqu)}</p>
                        : null}
                    </>
                  )}
                </div>
                {/* ACTIONS — compte réel uniquement. RECETTE-PROD-1 (14) — entrées « Préférences de
                    notifications » et « Marque blanche » RETIRÉES DU MENU (sur demande Vic). Le code
                    derrière reste en place (MarqueForm, événement labuse:open-notif-prefs via la
                    cloche) : seul l'accès par ce menu est retiré. Reste « Changer mon mot de passe ». */}
                {d?.mode === 'compte' && (
                  <>
                    {/* CHANGER MON MOT DE PASSE — self-service existant (/reset envoie un lien) */}
                    <a data-account-motdepasse href="/reset"
                      className="mt-1.5 flex items-center gap-2 rounded-lg px-3 py-2 text-left text-txt transition-colors duration-quick hover:bg-surface-3">
                      <svg viewBox="0 0 20 20" className="h-4 w-4 text-mint" fill="none" stroke="currentColor" strokeWidth="1.4"><rect x="4" y="9" width="12" height="8" rx="1.5" /><path d="M7 9V6.5a3 3 0 0 1 6 0V9" /></svg>
                      Changer mon mot de passe
                    </a>
                  </>
                )}
                {/* RETOURS-11 R4 — « Contact » : mailto contact@labuse.immo, sujet pré-rempli avec le
                    compte (le bouton « Signaler » de la barre reste, distinct). */}
                <a data-account-ecrire href={`mailto:contact@labuse.immo?subject=${encodeURIComponent(`Contact LABUSE — ${d?.email ?? d?.nom ?? 'compte'}`)}`}
                  className="mt-0.5 flex items-center gap-2 rounded-lg px-3 py-2 text-left text-txt transition-colors duration-quick hover:bg-surface-3">
                  <svg viewBox="0 0 20 20" className="h-4 w-4 text-mint" fill="none" stroke="currentColor" strokeWidth="1.4"><rect x="3" y="5" width="14" height="10" rx="1.5" /><path d="M3.5 6l6.5 5 6.5-5" /></svg>
                  Contact
                </a>
                {/* DÉCONNEXION */}
                <a href="/logout" className="mt-0.5 flex items-center gap-2 rounded-lg px-3 py-2 text-txt-mut transition-colors duration-quick hover:bg-surface-3 hover:text-st-ecartee">
                  <svg viewBox="0 0 20 20" className="h-4 w-4"><path d="M7 3H4v14h3M13 14l4-4-4-4M17 10H8" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" /></svg>
                  Se déconnecter
                </a>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}

// DASHBOARD-V1 · D1 — bouton « Signaler » (en haut à droite) : bug/idée/question + message →
// table retours, suivie au dashboard admin (statut nouveau/traité/répondu). RGPD-sobre : le
// client écrit ce qu'il veut transmettre, rien d'autre n'est capté ici.
const RETOUR_TYPES = [
  { key: 'bug' as const, label: 'Bug' },
  { key: 'idee' as const, label: 'Idée' },
  { key: 'question' as const, label: 'Question' },
]
function SignalerButton() {
  const [open, setOpen] = useState(false)
  const [type, setType] = useState<'bug' | 'idee' | 'question'>('bug')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const setToast = useApp((s) => s.setToast)
  // COMPTE-2 (Lot 7) — contexte capturé au clic : outil courant + IDU si on est sur une fiche.
  const view = useApp((s) => s.view)
  const moduleCourant = useApp((s) => s.module)
  const selectedIdu = useApp((s) => s.selectedIdu)
  // Échap ferme le panneau (cohérence app — G6) ; le brouillon reste (fermeture ≠ abandon).
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open])
  const envoyer = async () => {
    if (msg.trim().length < 3 || busy) return
    setBusy(true)
    try {
      // contexte : outil (module ouvert sinon vue), page (vue), IDU si fiche ouverte, navigateur, écran.
      const ecran = typeof window !== 'undefined' ? `${window.innerWidth}×${window.innerHeight}` : undefined
      await postRetour({
        type, message: msg.trim(),
        idu: selectedIdu ?? undefined,
        url: typeof window !== 'undefined' ? window.location.href : undefined,
        page: view,
        outil: moduleCourant ?? view,
        navigateur: typeof navigator !== 'undefined' ? navigator.userAgent : undefined,
        ecran,
      })
      setToast('Merci — votre retour est transmis.')
      setOpen(false)
      setMsg('')
    } catch {
      setToast('Envoi impossible pour le moment — réessayez.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="relative">
      {/* RETOURS-10 (T6) — bouton ACTIF = PLEIN vert, encre sombre (règle DA RETOURS-9), comme la
          cloche : plus de simple liseré quand le panneau est ouvert. */}
      <button data-signaler onClick={() => setOpen((o) => !o)} aria-pressed={open}
        className={`rounded-lg border px-3 py-1.5 text-xs transition-colors duration-quick ${
          open ? 'border-mint bg-mint font-medium text-mint-ink' : 'border-line-2 text-txt-mut hover:text-txt'}`}>
        Signaler
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="floating absolute right-0 top-10 z-20 w-80 p-4">
            <p className="label-caps">Signaler à l'équipe</p>
            <div className="mt-2 flex gap-1.5">
              {RETOUR_TYPES.map((t) => (
                <button key={t.key} data-retour-type={t.key} onClick={() => setType(t.key)}
                  /* RETOURS-21 (pt 2) — RÈGLE DE SÉLECTION UNIQUE : chip choisi = FOND VERT OPAQUE + texte
                     SOMBRE (comme les lignes de filtre / puces de tri), jamais un simple contour vert. */
                  className={`rounded-full border px-3 py-1 text-[11px] transition-colors duration-quick ${
                    type === t.key ? 'border-mint bg-mint font-medium text-mint-on' : 'border-line-2 text-txt-mut hover:text-txt'}`}>
                  {t.label}
                </button>
              ))}
            </div>
            <textarea value={msg} onChange={(e) => setMsg(e.target.value)} rows={4} maxLength={2000}
              aria-label="Décrivez le bug, l'idée ou la question" placeholder="Décrivez le bug, l'idée ou la question…" data-retour-message
              className="mt-3 w-full resize-none rounded-md border border-line-2 bg-bg p-2 text-xs text-txt outline-none" />
            <div className="mt-2 flex items-center justify-between">
              <span className="text-[10px] text-txt-mut">Transmis avec votre licence — jamais anonyme.</span>
              <button data-retour-envoyer onClick={envoyer} disabled={msg.trim().length < 3 || busy}
                className="rounded-md border border-mint/40 bg-mint/10 px-3 py-1.5 text-xs text-mint transition-colors duration-quick">
                {busy ? 'Envoi…' : 'Envoyer'}
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

export function Header() {
  // M12-D4 : « Scorer une adresse » a quitté l'en-tête pour le tiroir Outils (registry).
  return (
    <header className="flex h-14 shrink-0 items-center gap-3 border-b border-line bg-bg px-4">
      {/* RETOURS-4 S6 — l'OISEAU part au sommet du rail ; le MOT-SYMBOLE reste ici, seul, AGRANDI (~29 px,
          gras) pour occuper l'espace libéré, et BICOLORE : « LA » blanc, « BUSE » vert. Un seul bloc de
          texte, aucun espace entre les deux moitiés. */}
      <div className="flex shrink-0 items-center pr-1">
        <span data-logo className="font-display text-[29px] font-extrabold leading-none tracking-[.04em]">
          <span className="text-white">LA</span><span className="text-mint">BUSE</span>
        </span>
      </div>
      <Omnibox />
      <FilterChips />
      <div className="ml-auto flex shrink-0 items-center gap-3">
        <SignalerButton />
        <NotifBell />
        <AccountMenu />
      </div>
    </header>
  )
}
