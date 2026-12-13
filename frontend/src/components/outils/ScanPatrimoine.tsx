// RETOURS-4 S7 — FUSION « Veille promoteurs » → « Scan patrimoine ». Décision Vic : le nom « Scan
// patrimoine » est CONSERVÉ (on veut parfois juste regarder ce qu'une entreprise possède ; « promoteurs »
// referme le sujet à tort). La veille des opérations devient le SECOND ONGLET du même outil, pas un outil
// séparé. Le propriétaire sélectionné est PARTAGÉ entre les deux onglets — on bascule sans re-saisir.
//
// RETOURS-6 U1 (Vic 01/09) — PARCOURS EN DEUX TEMPS, UN SEUL CHAMP. À vide : la recherche SEULE — aucun
// onglet (il n'y a pas encore de propriétaire à onglet-er), une ligne d'aide et QUATRE exemples cliquables
// (nom / SIREN / IDU / adresse) qui lancent la recherche (ils remplacent le message d'attente). Propriétaire
// trouvé : le champ DISPARAÎT, remplacé par un encart en tête (raison sociale · SIREN + « changer » qui
// ramène à l'état 1), et LES ONGLETS APPARAISSENT — soulignés, pas des boutons pleins : ce sont des onglets,
// pas des actions. La bascule d'onglet ne relance AUCUNE recherche (le propriétaire est partagé).
import { useEffect, useRef, useState } from 'react'
import { Siren } from '../shared/Siren'   // RETOURS-12 T2 — SIREN cliquable Pappers
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ParcelInput } from '../ParcelInput'   // DA-FIX-4 verif — entrée canonique + « Cliquez une parcelle sur la carte »
import { banAutocomplete, getFiche, modPatrimoine, modPatrimoineSearch, parcelAt } from '../../lib/api'
import { estIdu, iduComplet } from '../../lib/format'
import { estParcelleIntrouvable, MESSAGE_PARCELLE_INTROUVABLE } from '../../lib/parcelleIntrouvable'
import { useApp } from '../../store/useApp'
import { M02 } from './ModulePanel'
import { VeillePromoteurs } from './VeillePromoteurs'
import { AcquisitionsRecentes } from './Communes'   // COCORICO-1 pt 11 — porte « Nouveaux propriétaires (sociétés) » venue de l'outil Communes

type Tab = 'possede' | 'construit'
// RETOURS-15 B5 (P11) — l'outil s'ouvre sur DEUX PORTES : « Un propriétaire » (la recherche puis ses
// onglets Possession/Construction) · « Toutes les opérations de l'île » (l'exploration générale, ex-
// « Explorer toutes les opérations → » qui quittait l'onglet). `null` = l'écran d'accueil des portes.
// COCORICO-1 (pt 11) — troisième porte « acquisitions » : les nouveaux propriétaires (sociétés),
// changements de millésime DGFiP par commune — venue de l'outil Communes, sa place de prospection.
type Porte = 'proprietaire' | 'operations' | 'acquisitions'

// U1.4 — EXEMPLES : montrent ce que le champ accepte, un par nature. Nom réel (CBO TERRITORIA), un SIREN,
// un IDU et une adresse du 974 ; le clic lance la recherche (résolution commune avec la barre).
const EXEMPLES: { k: string; v: string }[] = [
  { k: 'nom', v: 'CBO TERRITORIA' },
  { k: 'SIREN', v: '310 863 592' },
  { k: 'IDU', v: '97415000CM1799' },
  { k: 'adresse', v: '27 chemin Vidot, Saint-Denis' },
]

const PAS_DE_PM = "Cette parcelle n'a pas de propriétaire personne morale connu (particulier, ou non renseigné)."

export function ScanPatrimoine({ defaultTab = 'possede' }: { defaultTab?: Tab } = {}) {
  const [owner, setOwner] = useState<string | null>(null)   // le SIREN partagé entre les deux onglets
  const [ownerLabel, setOwnerLabel] = useState<string | null>(null)  // raison sociale connue à la sélection (sinon résolue)
  const [tab, setTab] = useState<Tab>(defaultTab)
  const [porte, setPorte] = useState<Porte | null>(null)   // RETOURS-15 B5 — accueil = deux portes
  // LOT S1 — compteur réel de l'onglet « Ce qu'ils construisent », remonté par VeillePromoteurs
  // (opérations + programmes collectés). null tant qu'inconnu → l'onglet reste sans nombre (rien d'inventé).
  const [nConstruit, setNConstruit] = useState<number | null>(null)
  const [q, setQ] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  // SCAN-PATRIMOINE-1 (écart 1) — quand la recherche par NOM matche PLUSIEURS sociétés, on ne
  // tranche plus au plus gros en silence : on affiche la liste (nom · SIREN · nb parcelles) et on
  // laisse choisir (même geste que le Copilote). Vidée dès qu'un propriétaire est retenu ou re-saisi.
  const [candidats, setCandidats] = useState<{ siren: string; nom: string; n: number; siren_reel?: boolean }[]>([])
  // SCAN-FIX-1 (pt 8) — nombre de sociétés correspondantes NON affichées (au-delà du plafond), annoncé.
  const [masques, setMasques] = useState(0)
  // SCAN-FIX-1 (pt 8) — une adresse peut porter PLUSIEURS parcelles : on ne prend plus la première en
  // silence, on propose le choix (idu · commune). Vidé dès qu'un propriétaire est retenu ou re-saisi.
  const [candidatsParcelles, setCandidatsParcelles] = useState<{ idu: string; label: string }[]>([])
  const [busy, setBusy] = useState(false)
  const qc = useQueryClient()

  // ponts EXTERNES (popup carte « voir son patrimoine », porte Scan de la fiche, deep-link) → sélection
  // partagée + bon onglet. Consommés ICI (M02/VeillePromoteurs embarqués ne lisent plus le store → 0 course).
  const m02Prefill = useApp((s) => s.m02Prefill); const setM02Prefill = useApp((s) => s.setM02Prefill)
  const veilleFocusSiren = useApp((s) => s.veilleFocusSiren); const setVeilleFocusSiren = useApp((s) => s.setVeilleFocusSiren)
  // un pont externe (popup carte, porte de fiche, deep-link) ouvre directement la porte « propriétaire ».
  useEffect(() => { if (m02Prefill) { setOwner(m02Prefill); setOwnerLabel(null); setTab('possede'); setPorte('proprietaire'); setM02Prefill(null) } }, [m02Prefill, setM02Prefill])
  useEffect(() => { if (veilleFocusSiren) { setOwner(veilleFocusSiren); setOwnerLabel(null); setTab('construit'); setPorte('proprietaire'); setVeilleFocusSiren(null) } }, [veilleFocusSiren, setVeilleFocusSiren])

  // U1.5 — encart propriétaire (état 2) : raison sociale + SIREN. Partage la CLÉ react-query de M02
  // (['m02', siren]) → aucune requête en double. Le payload patrimoine n'expose PAS de « qualité »
  // (forme juridique / rôle) : on n'en invente pas — l'encart montre le nom et le SIREN, rien de plus.
  // LOT S1 — au changement de propriétaire, on oublie le compteur « construit » (VeillePromoteurs le
//  re-remontera pour le nouveau SIREN) ; évite d'afficher un nombre hérité du promoteur précédent.
  useEffect(() => { setNConstruit(null) }, [owner])
  const ownerQ = useQuery({ queryKey: ['m02', owner], queryFn: () => modPatrimoine(owner!), enabled: !!owner })
  const ownerNom = (ownerQ.data as { nom?: string } | undefined)?.nom ?? ownerLabel

  // RETOURS-16 V5 — la query de suggestions maison (`sug`, par nom) est retirée : le composant
  // de barre partagé porte désormais la suggestion (propriétaire/SIREN/parcelle/adresse, typée).
  const choisir = (siren: string, nom?: string) => { setOwner(siren); setOwnerLabel(nom ?? null); setMsg(null); setCandidats([]); setMasques(0); setCandidatsParcelles([]) }
  const changer = () => { setOwner(null); setOwnerLabel(null); setQ(''); setMsg(null); setCandidats([]); setMasques(0); setCandidatsParcelles([]) }
  // résout l'IDU → propriétaire moral de la fiche ; null si particulier / non renseigné.
  // OUTILS-FIX-5 L1 — on lit le MÊME id que la fiche §1 (`proprietaire_moral.siren`, app.py:3839,
  // id registre `type_proprietaire`). L'ancienne lecture `f.owner_siren` visait un champ RACINE
  // inexistant (il ne vit que sous `score_v.owner_siren`) : le cast `as {owner_siren}` masquait
  // l'erreur au compilateur → l'entrée par IDU/adresse rendait TOUJOURS « pas de PM », même quand
  // la fiche affichait le propriétaire (mesuré cassé sur AN0347 avant ce correctif).
  // CORRECTION-4 — une référence ABSENTE du cadastre n'est pas « sans propriétaire PM » : on le dit.
  const introuvable = useRef(false)
  const ownerDeIdu = async (idu: string): Promise<string | null> => {
    const clean = iduComplet(idu.toUpperCase().replace(/\s/g, ''))
    introuvable.current = false
    const f = await qc.fetchQuery({ queryKey: ['scan-idu', clean], queryFn: () => getFiche(clean) })
      .catch((e) => { introuvable.current = estParcelleIntrouvable(e); return null })
    const s = f?.proprietaire_moral?.siren
    return s ? String(s) : null
  }
  const pasDePm = () => (introuvable.current ? MESSAGE_PARCELLE_INTROUVABLE : PAS_DE_PM)

  // RETOURS-6 U1 — résolution ROBUSTE et self-contained (fetchQuery), utilisée par la barre ET les exemples.
  //   SIREN/SIRET → 9 chiffres · IDU → propriétaire de la fiche · sinon NOM (fichiers fonciers, cas
  //   principal) puis REPLI ADRESSE (BAN → parcelle → propriétaire) quand le nom ne matche aucune dénomination.
  const resoudre = async (raw?: string) => {
    const val = (raw ?? q).trim()
    if (raw != null) setQ(raw)
    setMsg(null)
    setCandidats([]); setMasques(0); setCandidatsParcelles([])   // SCAN-PATRIMOINE-1 — nouvelle résolution = listes vides
    if (val.length < 2) return
    setBusy(true)
    try {
      const dg = val.replace(/\s/g, '')
      if (/^\d{9}$/.test(dg) || /^\d{14}$/.test(dg)) { choisir(dg.slice(0, 9)); return }   // SIRET → SIREN = 9 premiers
      if (estIdu(val)) {
        const s = await ownerDeIdu(dg)
        if (s) choisir(s); else setMsg(pasDePm())
        return
      }
      // NOM d'entreprise — le cas d'usage principal (recherche sur les dénominations des fichiers fonciers).
      // SCAN-PATRIMOINE-1 (écart 1) — UN seul résultat : on le retient. PLUSIEURS : on affiche la liste
      // (nom · SIREN · nb parcelles) et on laisse choisir — plus d'auto-sélection du plus gros en silence.
      const results = await qc.fetchQuery({ queryKey: ['scan-search', val], queryFn: () => modPatrimoineSearch(val) })
      const list = results?.resultats ?? []
      // SCAN-FIX-1 (pt 8) — on annonce les résultats masqués (au-delà du plafond) pour TOUTE liste servie.
      if (list.length >= 1) setMasques(results?.masques ?? 0)
      if (list.length === 1 && (results?.masques ?? 0) === 0) { choisir(list[0].siren, list[0].nom); return }
      if (list.length >= 1) { setCandidats(list); return }
      // REPLI ADRESSE : une adresse ne matche aucune dénomination → on la géocode (BAN, publique) et on
      // remonte à la/aux parcelle(s) puis au propriétaire. SCAN-FIX-1 (pt 8) — PLUSIEURS parcelles à la
      // même adresse : on propose le choix (idu · commune) au lieu de prendre la première en silence.
      const feats = await banAutocomplete(val)
      const parcelles: { idu: string; label: string }[] = []
      for (const f of feats.slice(0, 8)) {
        let idu = f?.idu ?? null
        if (f && !idu) { const at = await parcelAt(f.lon, f.lat).catch(() => null); idu = at?.idu ?? null }
        if (idu && !parcelles.some((p) => p.idu === idu)) parcelles.push({ idu, label: f?.label ?? idu })
      }
      if (parcelles.length === 1) {
        const s = await ownerDeIdu(parcelles[0].idu)
        if (s) choisir(s); else setMsg(pasDePm())
        return
      }
      if (parcelles.length > 1) { setCandidatsParcelles(parcelles); return }
      setMsg('Aucun propriétaire trouvé — précisez le nom, un SIREN/SIRET, un IDU ou une adresse.')
    } finally { setBusy(false) }
  }

  // RETOURS-23 (pt 14) — un clic carte relance le scan sur le PROPRIÉTAIRE de la parcelle cliquée, À
  // CHAQUE clic et dans TOUS les états (y compris quand un propriétaire est déjà affiché). L'outil
  // consomme lui-même le clic (ParcelInput en `withCarte={false}` ci-dessous) via cet effet sur
  // `selectedIdu` — avant, une fois un propriétaire trouvé le champ disparaissait et le clic suivant
  // n'était plus écouté.
  const selectedIdu = useApp((s) => s.selectedIdu)
  const dernierClicScan = useRef<string | null>(null)
  useEffect(() => {
    if (selectedIdu && selectedIdu !== dernierClicScan.current) {
      dernierClicScan.current = selectedIdu
      setPorte('proprietaire'); setOwner(null); setOwnerLabel(null)
      void resoudre(selectedIdu)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIdu])

  // RETOURS-23 (pt 1) — « ← Retour » internes retirés : hors de l'accueil (deux portes), le bouton
  // unique du haut ramène d'abord à l'accueil des chemins (puis à l'outil de départ / au menu Outils).
  const setOutilSousRetour = useApp((s) => s.setOutilSousRetour)
  useEffect(() => {
    // RETOUCHES-1129 (C, n° 41) — le retour aux portes OUBLIE aussi la dernière recherche (`changer` : q,
    // message, listes de choix) : sinon, en revenant sur « Un propriétaire », le champ affiché était vide
    // mais `q` gardait l'ancienne saisie et les EXEMPLES restaient masqués.
    setOutilSousRetour(porte !== null ? () => { changer(); setPorte(null) } : null)
    return () => setOutilSousRetour(null)
  }, [porte, setOutilSousRetour])

  return (
    <div data-scan-patrimoine className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-1 text-[12.5px]">
      {porte === null && !owner ? (
        /* ───────── ACCUEIL — DEUX PORTES (B5). ─────────
           RETOURS-23 (pt 13) — l'en-tête « Scan patrimoine · Ce qu'un propriétaire possède… » est RETIRÉ
           (doublon de l'en-tête du panneau Outils) ; espacement des chemins aligné sur Communes (gap-2). */
        <div className="flex flex-col gap-2">
          {/* RECETTE-2 (T9) — cartes de CHOIX internes : pas de bord gauche vert (door-hot réservé au
              listing du menu Outils). */}
          {/* RETOURS-26 (pt 3) — `mb-0` : la classe `.door` porte `margin-bottom:8px` ; sans le neutraliser,
              l'écart entre les deux chemins valait 8px (gap) + 8px (marge) = 16px, le double des autres
              outils (Communes, Solaire). Avec `mb-0`, seul le `gap-2` (8px) compte. */}
          <button data-scan-porte="proprietaire" onClick={() => setPorte('proprietaire')} className="door hover-fill mb-0 w-full text-left">
            <div className="text-[12.5px] font-medium text-txt">Un propriétaire</div>
            <div className="mt-0.5 text-[10.5px] leading-snug text-txt-dim">Ce qu'une société possède et construit — par nom, SIREN, adresse ou IDU.</div>
          </button>
          <button data-scan-porte="operations" onClick={() => setPorte('operations')} className="door hover-fill mb-0 w-full text-left">
            <div className="text-[12.5px] font-medium text-txt">Toutes les opérations de l'île</div>
            <div className="mt-0.5 text-[10.5px] leading-snug text-txt-dim">Ce que les promoteurs, bailleurs et SEM construisent — filtrable par commune et période.</div>
          </button>
          {/* COCORICO-1 (pt 11) — porte venue de l'outil Communes : les changements de propriétaire
              (sociétés) d'un millésime DGFiP à l'autre, par commune. */}
          <button data-scan-porte="acquisitions" onClick={() => setPorte('acquisitions')} className="door hover-fill mb-0 w-full text-left">
            <div className="text-[12.5px] font-medium text-txt">Nouveaux propriétaires (sociétés)</div>
            <div className="mt-0.5 text-[10.5px] leading-snug text-txt-dim">D’un millésime DGFiP à l’autre, par commune — pas forcément un achat.</div>
          </button>
        </div>
      ) : porte === 'operations' ? (
        /* ───────── PORTE « TOUTES LES OPÉRATIONS » — l'exploration générale. ───────── */
        /* RETOURS-23 (pt 1) — « ← Retour » interne retiré : le bouton unique du haut ramène à l'accueil. */
        <VeillePromoteurs embedded />
      ) : porte === 'acquisitions' ? (
        /* ───────── PORTE « NOUVEAUX PROPRIÉTAIRES (SOCIÉTÉS) » (COCORICO-1 pt 11). ───────── */
        <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-hidden">
          <AcquisitionsRecentes />
        </div>
      ) : !owner ? (
        /* ───────── ÉTAT 1 — aucun propriétaire : la recherche SEULE, pas d'onglets. ───────── */
        <>
          {/* DA-FIX-4 verif (task 1) — ENTRÉE CANONIQUE : ParcelInput (omnibox + invite P19 « — ou —
              cliquez une parcelle sur la carte »). RETOURS-23 (pt 14) — l'outil consomme LUI-MÊME le clic
              carte (effet `selectedIdu` ci-dessus, actif dans tous les états) → ParcelInput en
              `withCarte={false} inviteCarte` : il montre l'invite mais ne double pas la résolution. */}
          <ParcelInput dataAttr="scan-search" withCarte={false} inviteCarte placeholder="Société, SIREN, adresse ou IDU"   /* RETOUCHES-1129 (n° 28) — tenait coupé (« …ou ID ») */
            onPick={(v) => { setQ(v); void resoudre(v) }}
            onProprietaire={(siren, nom) => { setQ(nom ?? siren); choisir(siren, nom) }}
            onAddress={(v) => { setQ(v); void resoudre(v) }} />
          {/* U1.3 — ligne d'aide sous le champ. */}
          <p className="text-[11px] leading-snug text-txt-off">Une société, une parcelle, une adresse — LABUSE remonte au propriétaire.</p>
          {msg && <p data-scan-msg className="text-[11px] leading-snug text-st-creuser">{msg}</p>}
          {/* SCAN-PATRIMOINE-1 (écart 1) — CHOIX quand plusieurs sociétés matchent le nom : la liste,
              nom · SIREN · nb parcelles, on laisse trancher (comme le Copilote). Plus d'auto-sélection. */}
          {candidats.length > 0 && (
            <div data-scan-candidats className="flex flex-col gap-1.5">
              <p className="text-[11px] leading-snug text-txt">
                {candidats.length === 1 ? 'Une société correspond :' : 'Plusieurs sociétés correspondent — laquelle ?'}
              </p>
              {candidats.map((c) => (
                <button key={c.siren} data-scan-candidat={c.siren} onClick={() => choisir(c.siren, c.nom)} disabled={busy}
                  className="hover-fill flex items-center justify-between gap-2.5 rounded-lg border border-line-2 bg-surface-3 px-3 py-2 text-left disabled:opacity-40">
                  <span className="min-w-0">
                    <span className="block truncate text-[12.5px] text-txt">{c.nom}</span>
                    {/* SCAN-FIX-1 (pt 8) — un « U… » est un identifiant fiscal MAJIC, PAS un SIREN : on le dit. */}
                    <span className="mt-0.5 block font-mono text-[10.5px] text-txt-dim">
                      {c.siren_reel === false ? `${c.siren} · identifiant fiscal, pas un SIREN` : `SIREN ${c.siren}`}
                    </span>
                  </span>
                  <span className="shrink-0 whitespace-nowrap font-mono text-[11px] text-txt-dim">{c.n} parcelles</span>
                </button>
              ))}
              {/* SCAN-FIX-1 (pt 8) — résultats masqués au-delà du plafond, ANNONCÉS (plus de silence). */}
              {masques > 0 && (
                <p data-scan-masques className="text-[10.5px] leading-snug text-txt-off">
                  {masques} autre{masques > 1 ? 's' : ''} résultat{masques > 1 ? 's' : ''} non affiché{masques > 1 ? 's' : ''} — précisez le nom pour les voir.
                </p>
              )}
            </div>
          )}
          {/* SCAN-FIX-1 (pt 8) — une ADRESSE qui porte plusieurs parcelles : on laisse choisir. */}
          {candidatsParcelles.length > 0 && (
            <div data-scan-candidats-parcelles className="flex flex-col gap-1.5">
              <p className="text-[11px] leading-snug text-txt">Plusieurs parcelles à cette adresse — laquelle&nbsp;?</p>
              {candidatsParcelles.map((p) => (
                <button key={p.idu} data-scan-candidat-parcelle={p.idu} disabled={busy}
                  onClick={async () => { setBusy(true); try { const s = await ownerDeIdu(p.idu); if (s) choisir(s); else setMsg(pasDePm()) } finally { setBusy(false) } }}
                  className="hover-fill flex items-center justify-between gap-2.5 rounded-lg border border-line-2 bg-surface-3 px-3 py-2 text-left disabled:opacity-40">
                  <span className="min-w-0 truncate text-[12.5px] text-txt">{p.label}</span>
                  <span className="shrink-0 whitespace-nowrap font-mono text-[10.5px] text-txt-dim">{p.idu}</span>
                </button>
              ))}
            </div>
          )}
          {/* U1.4 — bloc EXEMPLES : à vide seulement (remplace le message d'attente ; montre ce que le champ accepte). */}
          {q.trim().length < 2 && candidats.length === 0 && (
            <div className="flex flex-col gap-1.5">
              <div className="font-mono text-[10px] uppercase tracking-[0.18em] text-txt-dim">Exemples</div>
              {EXEMPLES.map((e) => (
                <button key={e.k} data-scan-exemple={e.k} onClick={() => resoudre(e.v)} disabled={busy}
                  className="hover-fill flex items-center gap-2.5 rounded-lg border border-line-2 bg-surface-3 px-3 py-2 text-left disabled:opacity-40">
                  {/* RETOURS-13 R16 — mécanique T6 (.chip) : sur la ligne survolée en vert plein,
                      le libellé de type garde un FOND SOMBRE PLEIN et un texte clair (contraste). */}
                  <span className="chip chip-mint shrink-0 rounded bg-mint/10 px-1.5 py-0.5 font-mono text-[10px] text-mint">{e.k}</span>
                  <span className="truncate text-[12.5px] text-txt">{e.v}</span>
                </button>
              ))}
            </div>
          )}
        </>
      ) : (
        /* ───────── ÉTAT 2 — propriétaire trouvé : encart en tête + onglets soulignés. ───────── */
        <>
          {/* MINI-CORRECTIONS-2 (pt 11) — carte de sélection de référence UNIFIÉE (même grammaire que
              EntreeParcelle) : la société choisie s'affiche ici, et la CROIX (✕) remet l'outil à zéro.
              Plus de lien « changer » : partout une seule façon de recommencer, la croix. */}
          <div className="flex flex-col gap-1">
            <div data-scan-owner className="flex items-start gap-2 rounded-lg border border-mint/50 bg-surface-2 px-2.5 py-2">
              <div className="min-w-0 flex-1">
                {/* OUTILS-P1-1 LOT3c (pt 6) — raison sociale JAMAIS coupée par « … » : elle passe sur deux
                    lignes au besoin (`break-words`, plus de `truncate`). */}
                <div className="break-words text-[13.5px] font-semibold leading-tight text-txt-hi">{ownerNom ?? '…'}</div>
                <div className="mt-0.5 font-mono text-[10.5px] text-txt-dim">SIREN <Siren value={owner} className="font-mono text-txt-dim" /></div>
              </div>
              <button data-scan-vider onClick={changer} aria-label="Vider le champ — choisir un autre propriétaire"
                className="-mr-0.5 -mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-line-2 text-[11px] text-txt-mut transition-colors duration-quick hover:border-mint hover:text-txt-hi">
                ✕
              </button>
            </div>
            <p className="px-0.5 text-[10px] leading-snug text-txt-dim">La croix vide le champ : tapez un autre propriétaire ou SIREN.</p>
          </div>

          {/* U1.6 — onglets SOULIGNÉS (pas des boutons pleins) ; le propriétaire est partagé (aucune relance).
              RETOURS-11 O11(a) — libellés courts « Possession » / « Construction », chacun sur UNE ligne
              (whitespace-nowrap) : ce sont deux natures de chiffre, pas deux phrases. */}
          <div className="flex gap-6 border-b border-line-2" role="tablist">
            {([['possede', 'Possession'], ['construit', 'Construction']] as const).map(([k, label]) => (
              <button key={k} data-scan-tab={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                className={`-mb-px whitespace-nowrap border-b-2 pb-2 pt-1 text-[13px] transition-colors ${tab === k ? 'border-mint font-medium text-mint' : 'border-transparent text-txt-mut hover:text-txt'}`}>
                {/* LOT S1 — compteur réel sur l'onglet « Construction » quand VeillePromoteurs l'a remonté.
                    RETOURS-11 O11(d) — CE nombre = opérations Sitadel + programmes publiés sur leur site.
                    Il est DONC plus grand que le « N opérations » affiché dans l'onglet (qui ne compte que
                    les opérations regroupées) : la parenthèse le dit pour que les deux ne se contredisent pas. */}
                {label}{k === 'construit' && nConstruit != null && (
                  <span className="ml-1 text-txt-dim">({nConstruit})</span>
                )}
              </button>
            ))}
          </div>

          {/* RETOURS-11 O11(d) — LÉGENDE des deux natures de chiffre, pour lever la contradiction
              apparente entre l'onglet « Possession » (parcelles détenues, fichiers fonciers) et l'onglet
              « Construction » (opérations + programmes, Sitadel). Deux sources, deux comptes : on le dit. */}
          {/* RECETTE-OUTILS-2 (R19) — en Possession, cette ligne est reprise EN PIED de l'accordéon
              « Chiffres clés » de M02 (pour libérer la hauteur de la liste) → on ne la rend ici que pour
              l'onglet Construction. */}
          {/* MINI-CORRECTIONS-2 (pt 20, 2ᵉ passe) — ce texte d'explication est AUSSI masqué quand l'onglet
              Construction est à zéro opération (nConstruit === 0) : l'onglet vide ne montre QUE
              « Aucune opération pour ce filtre. » (+ le geste admin pour l'admin). */}
          {/* RETOUCHES-1129 (F, n° 30) — « Opérations bâties et programmes (Sitadel + sites promoteurs) —
              indépendant du nombre de parcelles possédées. » retiré : redondant avec l'onglet et ses cartes. */}

          <div className="flex min-h-0 flex-1 flex-col gap-1.5">
            {tab === 'possede'
              ? <M02 embedded sirenProp={owner} />
              : <VeillePromoteurs embedded focusSiren={owner} onCount={setNConstruit} onVoirPatrimoine={(s) => { setOwner(s); setOwnerLabel(null); setTab('possede') }} />}
          </div>
        </>
      )}
    </div>
  )
}
