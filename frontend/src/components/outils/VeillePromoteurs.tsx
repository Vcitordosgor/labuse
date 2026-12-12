// SECTEUR-1 (S3) + SECTEUR-2 (T2) — outil « Veille promoteurs » : ce que les promoteurs / bailleurs /
// SEM CONSTRUISENT (leurs OPÉRATIONS), pas leur patrimoine. Une opération = groupe de permis contigus,
// même propriétaire moral, même période (règle serveur). Chaque opération : un POINT sur la carte,
// promoteur, commune, logements, dates, état. Par promoteur : une frise par année + lien vers son Scan
// patrimoine (les deux se renvoient, ne se dupliquent pas). Chiffres = comptes SQL, millésime affiché.
import { useEffect, useMemo, useState } from 'react'
import { Siren } from '../shared/Siren'   // RETOURS-12 T2 — SIREN cliquable Pappers
import { useQuery } from '@tanstack/react-query'
import { getProgrammes, getPromoteurFrise, getVeillePromoteurs, type OperationPromoteur } from '../../lib/api'
import { CP_COMMUNES } from '../panel/FiltreLabuse'
import { useApp } from '../../store/useApp'
import { Chargement, Squelette } from '../Loading'
import { EmptyState } from '../States'
import { iduComplet, fmtDateSitadel } from '../../lib/format'
import { AddressAutocomplete } from '../AddressAutocomplete'   // RETOURS-3 R4.2 — recherche adresse/IDU commune
import { OwnerParcelles } from '../OwnerParcelles'   // RECHERCHE-2 Lot 2 — propriétaire → ses parcelles
import { Tip } from '../Tip'   // MINI-CORRECTIONS-2 (pt 18) — « i » (définition d'une opération)
import { InfoI } from '../fiche/formes'
import { Bouton } from '../ui/Bouton'
import { Chevron } from '../ui/Chevron'
import { Select } from '../ui/Select'   // U3 (RECETTE-OUTILS-4) — menu déroulant partagé

// RETOUCHES-1129 (n° 38) — années proposées au filtre « déposées depuis » : de l'année en cours à 2013
// (début de l'open data Sitadel servi).
const ANNEES_DEPOT: number[] = Array.from({ length: new Date().getFullYear() - 2013 + 1 }, (_, i) => new Date().getFullYear() - i)
// RETOUCHES-1129 (E, n° 35) — date ISO → JJ/MM/AAAA.
const fmtJour = (iso: string) => { const [y, m, j] = iso.slice(0, 10).split('-'); return `${j}/${m}/${y}` }
// RETOUCHES-1129 (E, n° 40) — libellé COURT des catégories en puces (le libellé complet reste au survol).
const CAT_COURT: Record<string, string> = { promoteur: 'Promoteur', bailleur: 'Bailleur', sem: 'SEM' }

const CAT_LABEL: Record<string, string> = { promoteur: 'Société privée', bailleur: 'Bailleur social', sem: 'SEM' }

// RETOUCHES-1129 (n° 43, décision Vic) — la frise par année est RETIRÉE de la carte. Reste la ligne
// « Permis qu'elle a déposés (pétitionnaire) » : c'est elle qui distingue le DEMANDEUR (pétitionnaire
// Sitadel) du PROPRIÉTAIRE foncier en tête de carte. Lue sur la même route que l'ancienne frise.
function DeposesPetitionnaire({ siren }: { siren: string }) {
  const q = useQuery({ queryKey: ['promoteur-frise', siren], queryFn: () => getPromoteurFrise(siren) })
  if (q.isLoading) return <Chargement variant="inline" delai={0} />
  const f = q.data
  if (!f) return null
  return (
      <p data-frise-deposes className="text-[10.5px] leading-snug text-txt-mut">
        <b className="text-txt-hi">Permis qu'elle a déposés</b> (pétitionnaire) : <b className="text-txt">{f.deposes_petitionnaire.n_permis}</b> permis{f.deposes_petitionnaire.n_logements > 0 && <> · <b className="text-txt">{f.deposes_petitionnaire.n_logements.toLocaleString('fr-FR')}</b> logements</>}
        {(f.filiales_identifiees?.length ?? 0) > 0 && <> · +{f.filiales_identifiees.reduce((s, x) => s + x.n_permis, 0)} via {f.filiales_identifiees.length} filiale{f.filiales_identifiees.length > 1 ? 's' : ''} ({f.filiales_identifiees.map((x) => x.nom ?? x.siren).join(', ')})</>}
        {f.deposes_petitionnaire.n_permis === 0 && <span className="text-txt-dim"> — aucun pétitionnaire identifié dans l'open Sitadel</span>}
      </p>
  )
}

// RETOURS-4 S7 — « Ce qu'ils CONSTRUISENT », onglet 2 de la fusion Scan patrimoine. En mode `embedded`, le
// focus SIREN vient de `focusSiren` (partagé par la fusion) et le pont « voir son patrimoine » devient une
// BASCULE D'ONGLET (`onVoirPatrimoine`) au lieu de rouvrir un module.
export function VeillePromoteurs({ embedded, focusSiren, onVoirPatrimoine, onCount }: { embedded?: boolean; focusSiren?: string | null; onVoirPatrimoine?: (siren: string) => void; onCount?: (n: number | null) => void } = {}) {
  const select = useApp((s) => s.select)
  const setModuleMap = useApp((s) => s.setModuleMap)
  const setFlyTo = useApp((s) => s.setFlyTo)
  // RETOURS-3 R4.3 — pont Scan patrimoine → « Voir son patrimoine » (même SIREN, module M02).
  const setM02Prefill = useApp((s) => s.setM02Prefill)
  const setModule = useApp((s) => s.setModule)
  // RETOURS-3 R4.3 — pont Scan patrimoine → Veille : si un SIREN est ciblé, on ouvre sa frise d'emblée.
  const storeFocus = useApp((s) => s.veilleFocusSiren)
  const setVeilleFocusSiren = useApp((s) => s.setVeilleFocusSiren)
  const [commune, setCommune] = useState('')
  const [categorie, setCategorie] = useState('')
  const [depuis, setDepuis] = useState('')
  // Chaque opération (groupe promoteur) est un accordéon FERMÉ par défaut : on tient les sirens ouverts
  // dans un Set (vide au départ — aucun auto-déploiement). L'en-tête (nom + résumé + SIREN) reste visible ;
  // la liste des opérations/programmes n'apparaît qu'une fois déplié.
  const [openGroupes, setOpenGroupes] = useState<Set<string>>(new Set())
  const basculerGroupe = (k: string) => setOpenGroupes((prev) => {
    const next = new Set(prev)
    if (next.has(k)) next.delete(k); else next.add(k)
    return next
  })
  // RECHERCHE-2 Lot 2 — propriétaire choisi dans la barre « se positionner » → ses parcelles.
  const [veilleOwner, setVeilleOwner] = useState<{ siren: string; nom: string } | null>(null)
  // ADMIN-1 (AD3) — MODE STRICT : quand un propriétaire est choisi (Scan patrimoine embarqué + focusSiren),
  // on ne montre QUE ses opérations — aucun filtre commune/catégorie, aucun total de l'île, pas de champ
  // « se positionner ». RETOURS-15 B5 — l'exploration générale n'est plus un lien in-onglet (« Explorer
  // toutes les opérations → », retiré) : c'est la seconde PORTE de l'accueil de Scan patrimoine.
  const strict = !!(embedded && focusSiren)
  // pont entrant : ouvrir la frise du SIREN ciblé. Embarqué → `focusSiren` (fusion) ; autonome → store (consommé).
  const effFocus = embedded ? (focusSiren ?? null) : storeFocus
  useEffect(() => {
    if (effFocus) { setOpenGroupes((prev) => new Set(prev).add(effFocus)); if (!embedded) setVeilleFocusSiren(null) }
  }, [effFocus, embedded, setVeilleFocusSiren])
  // pont sortant : embarqué → bascule d'onglet ; autonome → ouvre le module Scan patrimoine pré-rempli.
  const voirPatrimoine = (siren: string) => { if (embedded && onVoirPatrimoine) onVoirPatrimoine(siren); else { setM02Prefill(siren); setModule('patrimoine') } }
  const q = useQuery({
    queryKey: strict ? ['veille-promoteurs', 'siren', focusSiren, depuis] : ['veille-promoteurs', commune, categorie, depuis],
    queryFn: () => getVeillePromoteurs(strict
      ? { siren: focusSiren!, depuis: depuis || undefined, limit: 200 }
      : { commune: commune || undefined, categorie: categorie || undefined, depuis: depuis || undefined, limit: 200 }),
  })
  const d = q.data

  // LOT S1 — programmes déjà collectés, uniquement quand un propriétaire est ciblé (Scan patrimoine embarqué).
  const ownerSiren = embedded ? (focusSiren ?? null) : null
  const progs = useQuery({
    queryKey: ['programmes-admin', ownerSiren],
    queryFn: () => getProgrammes(ownerSiren!),
    enabled: !!ownerSiren,
  })

  // RETOURS-15 B5 (P11) — le compteur de l'onglet « Construction » = le nombre d'OPÉRATIONS servies,
  // celui-là même que l'onglet AFFICHE (« N opérations »). Avant : opérations + programmes publiés →
  // un « (30) » qui ne correspondait ni aux 21 opérations listées ni aux permis (constat Vic). Un
  // seul chiffre, cohérent avec ce qu'on voit ; les programmes restent listés, sans gonfler le badge.
  const nOperations = d?.n_total ?? null
  useEffect(() => {
    if (!onCount) return
    onCount(nOperations)
  }, [onCount, nOperations])

  // ADMIN-1 (AD3) — sous-titre du mode strict : période RÉELLE des permis (plus ancienne année vue) +
  // millésime Sitadel. Aucun chiffre inventé : dérivé des opérations servies.
  const anneeDepuis = d ? Math.min(...(d.operations.map((o) => (o.date_min ? new Date(o.date_min).getFullYear() : NaN)).filter((y) => !Number.isNaN(y)) as number[]), Infinity) : Infinity
  const sel = 'h-8 rounded-md border border-line-2 bg-surface-1 px-2 text-[11.5px] text-txt'

  // RETOURS-12 O6 — UN PROPRIÉTAIRE MORAL = UNE CARTE. Le listing servait une carte PAR OPÉRATION, si
  // bien qu'un promoteur à plusieurs opérations (ex. CBO TERRITORIA) apparaissait plusieurs fois, chaque
  // carte répétant la même frise. On REGROUPE les opérations par SIREN : une carte par promoteur, ses
  // compteurs (permis, logements) = somme de SES opérations (même périmètre que la frise), ses opérations
  // listées dessous, ses programmes publiés dédoublonnés (une seule fois).
  const promoteurs = useMemo(() => {
    const m = new Map<string, {
      siren: string | null; denomination: string | null; categorie: string
      ops: OperationPromoteur[]; nb_logements: number; n_permis: number; radar: boolean
      programmes: NonNullable<OperationPromoteur['programme']>[]
    }>()
    for (const o of d?.operations ?? []) {
      const key = o.siren ?? `∅${o.denomination ?? ''}`
      const g = m.get(key) ?? { siren: o.siren, denomination: o.denomination, categorie: o.categorie,
        ops: [], nb_logements: 0, n_permis: 0, radar: false, programmes: [] }
      g.ops.push(o); g.nb_logements += o.nb_logements; g.n_permis += o.n_permis
      if (o.radar_cite) g.radar = true
      if (o.programme && !g.programmes.some((p) => p.nom === o.programme!.nom && p.url === o.programme!.url)) g.programmes.push(o.programme)
      m.set(key, g)
    }
    // ordre : plus d'opérations d'abord (les gros promoteurs en tête)
    return [...m.values()].sort((a, b) => b.ops.length - a.ops.length || b.nb_logements - a.nb_logements)
  }, [d])

  // SECTEUR-2 (T2) — pousse les OPÉRATIONS localisées sur la carte (kind='operation', ambre / menthe si
  // citée par une annonce Radar). Nettoie au démontage (jamais un pin fantôme d'un autre outil).
  const extra = useMemo(() => ({
    type: 'FeatureCollection' as const,
    features: (d?.operations ?? []).filter((o) => o.lon != null && o.lat != null).map((o) => ({
      type: 'Feature' as const, geometry: { type: 'Point' as const, coordinates: [o.lon, o.lat] },
      // RETOURS-3 R4.1 — le popup carte a besoin des FAITS de l'opération (propriétaire moral, permis,
      // période, programme rattaché + lien). Props plates (strings/nums) pour la couche vectorielle.
      properties: { kind: 'operation', siren: o.siren, idu: o.idus[0] ?? null, radar_cite: o.radar_cite,
                    nb_logements: o.nb_logements, denomination: o.denomination ?? '', categorie: o.categorie ?? '',
                    n_permis: o.n_permis, commune: o.commune ?? '', libelle: o.libelle ?? '',
                    date_min: o.date_min ?? '', date_max: o.date_max ?? '',
                    prog_nom: o.programme?.nom ?? '', prog_url: o.programme?.url ?? '',
                    prog_promoteur: o.programme?.promoteur_nom ?? '' },
    })),
  }), [d])
  useEffect(() => { setModuleMap({ idus: [], extra }); return () => setModuleMap({ idus: [], extra: null }) }, [extra, setModuleMap])

  const filtrePeriode = (<label className="flex min-w-0 flex-col gap-0.5 text-[10px] text-txt-mut">
                Déposées depuis
                <Select data-vp-depuis wrapClassName="w-full" value={depuis ? depuis.slice(0, 4) : ''}
                  onChange={(e) => setDepuis(e.target.value ? `${e.target.value}-01-01` : '')} className={`${sel} w-full`}>
                  <option value="">Toutes</option>
                  {ANNEES_DEPOT.map((y) => <option key={y} value={String(y)}>{y}</option>)}
                </Select>
              </label>)

  // MINI-CORRECTIONS-2 (pt 20) — onglet « Construction » (mode strict) À ZÉRO opération : on n'affiche
  // QUE « Aucune opération pour ce filtre. » (+ le geste admin). Pas de titre, pas de texte d'explication,
  // pas de compteur, pas de note de bas. `strictVide` gate ces éléments quand le propriétaire ciblé n'a
  // rien construit.
  const strictVide = strict && !!d && d.n_total === 0
  // SCAN-FIX-2 (A1) + SCAN-FIX-1 — notes du total : logements de DP et d'annulés comptés À PART, ops ambiguës.
  const notesLgt = d ? [
    d.n_logements_dp > 0 ? `${d.n_logements_dp.toLocaleString('fr-FR')} logement${d.n_logements_dp > 1 ? 's' : ''} de déclaration préalable comptés à part` : null,
    d.n_logements_annules > 0 ? `${d.n_logements_annules.toLocaleString('fr-FR')} logement${d.n_logements_annules > 1 ? 's' : ''} de permis annulés exclus` : null,
    d.n_operations_ambigues > 0 ? `${d.n_operations_ambigues} opération${d.n_operations_ambigues > 1 ? 's' : ''} à propriétaire ambigu` : null,
  ].filter(Boolean).join(' · ') : ''

  return (
    <div data-veille-promoteurs className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto p-1 text-[12.5px]">
      {/* MINI-CORRECTIONS-2 (pt 20) — titre + explication masqués quand l'onglet Construction est vide. */}
      {!strictVide && (
        <div>
          {/* SCAN-FIX-1 (bloquant 2) — plus de titre « ce qu'ils construisent » sur une attribution PAR LE
              FONCIER : le titre dit honnêtement que ce sont les permis SUR SON FONCIER (propriétaire du
              terrain), pas forcément déposés par elle. La frise sépare « déposés » vs « sur son foncier ». */}
          {/* RETOUCHES-1129 (F, n° 34) — la note de pied (OUTIL-PERMIS-FIX-16 LOT 4 : regroupement par
              PROPRIÉTAIRE FONCIER, qui n'est pas le demandeur) passe dans le « i » du titre. */}
          <h2 className="font-display text-base font-bold text-txt-hi">{strict ? 'Permis sur son foncier' : 'Veille promoteurs'}
            <InfoI aria="Propriétaire du terrain ou demandeur" tip="Opérations regroupées par propriétaire du terrain (cadastre DGFiP) — ce n’est pas le demandeur. Le demandeur est celui que Sitadel nomme, affiché sur chaque opération quand Sitadel l’identifie. Une opération = des permis proches, déposés sur la même période." /></h2>
          {/* RETOURS-23 (pt 15) — en mode général, la phrase générale est RETIRÉE (Vic). Sous-titre strict reste,
              RACCOURCI (RETOUCHES-1129, F n° 31) : propriétaire ≠ demandeur reste dit à l'écran. */}
          {strict && <p data-vp-sous-titre className="mt-0.5 text-[11.5px] text-txt-mut">Opérations de logement repérées par Sitadel sur les terrains que cette société possède encore. Le permis peut avoir été déposé par un tiers.</p>}
        </div>
      )}

      {/* RETOUCHES-1129 (n° 32, Vic) — le bloc « Admin · collecter ses programmes depuis son site » est
          RETIRÉ de cet écran. La collecte reste dans l'administration (page Programmes). */}
      {/* ADMIN-1 (AD3) — en mode STRICT : pas de « se positionner », pas de filtres, pas de total d'île.
          L'exploration générale est à un clic (« Explorer toutes les opérations → »). */}
      {!strict && (
        <>
          {/* RETOURS-3 R4.2 — barre de recherche adresse/IDU (se positionner sur la carte).
              RECHERCHE-2 Lot 2 — + propriétaire/SIREN : un pick propriétaire déroule ses parcelles ;
              en choisir une recentre la carte et la sélectionne. */}
          {/* RETOUCHES-1129 (E, n° 40) — UN SEUL BLOC de filtres (au lieu de quatre blocs empilés) :
              recherche · Commune + Depuis (année) sur une ligne · catégorie en PUCES (3 valeurs, lisibles en
              entier — plus de « Promoteur / soc… » coupé). */}
          <div data-vp-filtres className="flex flex-col gap-2 rounded-lg border border-line-2 bg-surface-2 p-2">
            <AddressAutocomplete placeholder="Propriétaire, adresse ou IDU"
              className="h-8 w-full rounded-md border border-line-2 bg-surface-1 px-2 text-[11.5px] text-txt placeholder:text-txt-dim focus:outline-none"
              grammaires={['adresse', 'cadastre', 'proprietaire', 'siren']}
              onPick={(it) => { if ((it.type === 'proprietaire' || it.type === 'siren') && it.siren) setVeilleOwner({ siren: it.siren, nom: it.label }) }}
              onSelect={(s2) => { if (s2.lon != null && s2.lat != null) setFlyTo({ center: [s2.lon, s2.lat], zoom: 16 }); if (s2.idu) select(s2.idu) }} />
            {veilleOwner && (
              <OwnerParcelles siren={veilleOwner.siren} nom={veilleOwner.nom}
                onPick={(idu, centre) => { if (centre) setFlyTo({ center: [centre.lon, centre.lat], zoom: 16 }); select(idu); setVeilleOwner(null) }}
                onChanger={() => setVeilleOwner(null)} />
            )}
            <div className="grid grid-cols-2 gap-2">
              <label className="flex min-w-0 flex-col gap-0.5 text-[10px] text-txt-mut">
                Commune
                <Select data-vp-commune wrapClassName="w-full" value={commune} onChange={(e) => setCommune(e.target.value)} className={`${sel} w-full`}>
                  <option value="">Toute l'île</option>
                  {CP_COMMUNES.map(([, n]) => <option key={n} value={n}>{n}</option>)}
                </Select>
              </label>
              {/* RETOUCHES-1129 (n° 38) — l'année seulement (le 1er janvier de l'année choisie), plus de jour/mois. */}
              {filtrePeriode}
            </div>
            <div data-vp-categorie className="flex flex-wrap gap-1">
              {[{ cle: '', label: 'Toutes' }, ...(d?.categories ?? [])].map((c) => {
                const actif = categorie === c.cle
                return (
                  <button key={c.cle || 'toutes'} type="button" data-vp-categorie-opt={c.cle} aria-pressed={actif}
                    title={c.label} onClick={() => setCategorie(c.cle)}
                    className={`rounded-md px-2 py-0.5 text-[11px] transition-colors duration-quick ${
                      actif ? 'bg-mint text-mint-ink' : 'border border-line-2 text-txt hover:bg-mint hover:text-mint-ink'}`}>
                    {CAT_COURT[c.cle] ?? c.label}
                  </button>
                )
              })}
            </div>
          </div>
        </>
      )}
      {strict && filtrePeriode}
      {q.isLoading && <Squelette lignes={6} className="mt-4" />}
      {d && (
        <>
          {strict
            ? (strictVide ? null : <>
                <p className="text-[12px] text-txt"><b>{d.n_total.toLocaleString('fr-FR')}</b> opération{d.n_total > 1 ? 's' : ''} · <b>{d.n_logements_total.toLocaleString('fr-FR')}</b> logements
                  {/* RETOUCHES-1129 (F, n° 33) — la fraîcheur reste visible (« Sitadel, à jour au … ») ; « construit ou en
                      cours » et l'année de départ passent dans le « i ». */}
                  {d.millesime && <span className="text-txt-mut"> · Sitadel, à jour au {fmtDateSitadel(d.millesime)}</span>}
                  <InfoI aria="Ce que comptent ces totaux" tip={`Construit ou en cours${Number.isFinite(anneeDepuis) ? `, permis déposés depuis ${anneeDepuis}` : ''}.`} /></p>
                {/* SCAN-FIX-2 (A1)/SCAN-FIX-1 (bloquants 3-4) — DP et annulés comptés à part ; ambiguës signalées ; plafond annoncé AUSSI en mode propriétaire. */}
                {notesLgt && <p className="text-[10px] leading-snug text-txt-dim">{notesLgt}</p>}
                {d.tronquee && <p className="text-[10px] leading-snug text-txt-dim">Les {d.plafond} premières sont affichées : affinez la recherche.</p>}
              </>)
            : <>
                {/* RETOUCHES-1129 (C, n° 37) — le filtre de date écarte les permis IMPOSSIBLES À DATER : on le dit
                    (sinon un « 0 opération » paraît un fait, alors que la date manque dans les données). */}
                {depuis && (d.n_permis_depot_inconnu ?? 0) > 0 && (
                  <p data-vp-depot-inconnu className="text-[10px] leading-snug text-amber">
                    {d.n_permis_depot_inconnu!.toLocaleString('fr-FR')} permis sans date de dépôt connue (ni jour ni année) :
                    le filtre par date ne peut pas les retenir.
                  </p>
                )}
                {/* MINI-CORRECTIONS-2 (pt 18) — compteur « N opérations · N logements » sur UNE ligne + « i »
                    (définition réelle, étendue). SCAN-FIX-1 — annulés exclus + dits ; ambiguës signalées. */}
                <p className="flex items-center gap-1.5 text-[11px] text-txt-dim">
                  <span><b className="text-txt-mut">{d.n_total.toLocaleString('fr-FR')}</b> opérations · <b className="text-txt-mut">{d.n_logements_total.toLocaleString('fr-FR')}</b> logements</span>
                  {(d.n_depots_a_confirmer ?? 0) > 0 && <span>· dépôt à confirmer pour {d.n_depots_a_confirmer} opération{d.n_depots_a_confirmer === 1 ? '' : 's'} (jour inconnu)</span>}
                  <Tip garder tip={`${d.regle.phrase}.`}>
                    <span className="cursor-help rounded-full border border-line-2 px-1 text-[8px] leading-none text-txt-dim">i</span>
                  </Tip>
                </p>
                {notesLgt && <p className="text-[10px] leading-snug text-txt-dim">{notesLgt}</p>}
                {d.tronquee && <p className="text-[10px] leading-snug text-txt-dim">Les {d.plafond} premières sont affichées : affinez la recherche.</p>}
              </>}
          <div className="flex flex-col gap-1.5">
            {/* MINI-CORRECTIONS-2 (pt 20, 2ᵉ passe) — onglet Construction vide : JUSTE le texte, « et basta »
                (pas d'oiseau/illustration de l'EmptyState). L'exploration générale garde l'EmptyState. */}
            {promoteurs.length === 0 && (strict
              ? <p data-vp-vide className="px-6 py-10 text-center text-sm font-medium text-txt">Aucune opération pour ce filtre.</p>
              : <EmptyState title="Aucune opération pour ce filtre." />)}
            {/* RETOURS-12 O6 — UNE CARTE PAR PROMOTEUR (regroupée par SIREN). En-tête : nom + total permis
                + total logements (= somme de ses opérations, même périmètre que la frise). Ses opérations
                sont listées dessous ; ses programmes publiés une seule fois ; sa frise une seule fois. */}
            {promoteurs.map((g, i) => {
              const gkey = g.siren ?? `∅${i}`
              const ouvert = openGroupes.has(gkey)
              // SCAN-FIX-1 (pt 7) — compteurs de la carte = TOTAUX de la société (par_promoteur, calculé sur
              // TOUTES ses opérations), jamais la somme des seules opérations servies dans la page (≤ 200).
              const carte = (d.par_promoteur ?? []).find((c) => (c.siren ?? '') === (g.siren ?? ''))
              const nOps = carte?.n_operations ?? g.ops.length
              const nPermis = carte?.n_permis ?? g.n_permis
              const nLgt = carte?.nb_logements ?? g.nb_logements
              const nAnnules = carte?.nb_logements_annules ?? 0
              const nDp = carte?.nb_logements_dp ?? 0
              return (
              <div key={gkey} data-vp-promoteur data-vp-siren={g.siren ?? ''} className="flex flex-col gap-1 rounded-lg border border-line-2 bg-surface-2 p-2.5">
                {/* EN-TÊTE accordéon (toujours visible) : nom + résumé + SIREN + chevron. Fermé par défaut ;
                    un clic déplie/replie le détail. Le chevron fermé pointe à droite (charte Chevron). */}
                <button data-vp-promoteur-toggle onClick={() => basculerGroupe(gkey)}
                  aria-expanded={ouvert} className="flex w-full items-start justify-between gap-2 text-left">
                  <span className="flex min-w-0 flex-col gap-1">
                    <span className="text-[10px] text-txt-mut">Propriétaire cadastral</span>
                    <b className="truncate text-[12.5px] text-txt-hi">{g.denomination ?? '(propriétaire non nommé)'}</b>
                    <span className="text-[11px] text-txt-mut">{/* SCAN-FIX-1 (pt 7) — libellé justifié (SIRENE/DGFiP), « Promoteur » jamais par défaut sur le groupe 0. */}{carte?.categorie_label ?? CAT_LABEL[g.categorie] ?? g.categorie} · <b className="text-txt">{nOps}</b> opération{nOps > 1 ? 's' : ''} · <b className="text-txt">{nPermis}</b> permis · <b className="text-txt">{nLgt}</b> logement{nLgt > 1 ? 's' : ''}{nDp > 0 ? <span className="text-txt-dim"> · {nDp} en déclaration préalable</span> : null}{nAnnules > 0 ? <span className="text-txt-dim"> · {nAnnules} annulé{nAnnules > 1 ? 's' : ''} exclu{nAnnules > 1 ? 's' : ''}</span> : null}{carte?.ambigu ? <span className="text-st-creuser"> · propriétaire ambigu</span> : null}</span>
                    {g.siren && <span className="truncate font-mono text-[10px] text-txt-off">SIREN <Siren value={g.siren} className="font-mono text-txt-off" /></span>}
                    {g.radar && <span data-vp-radar-cite className="w-fit rounded bg-mint/12 px-1.5 py-px text-[9.5px] font-medium text-mint">annonce neuve Radar rattachée</span>}
                  </span>
                  <Chevron open={ouvert} className="mt-0.5" />
                </button>

                {ouvert && (
                  <>
                    {/* ses OPÉRATIONS (une sous-ligne chacune) — le détail sans répéter le nom du promoteur. */}
                    <div className="mt-0.5 flex flex-col gap-1 border-t border-line/60 pt-1">
                      {g.ops.map((o: OperationPromoteur, k) => (
                        <div key={k} data-vp-operation className="flex flex-col gap-0.5 rounded-md bg-surface-3 px-2 py-1">
                          {/* OUTILS-FIX-4 A3 — date Sit@del : année seule si seule l'année est connue (fmtDateSitadel),
                              plus jamais un « 01/01/2024 » qui ment sur la précision. A4 — le nombre nu final était
                              le CODE d'état Sit@del brut (etat_dau) : on affiche son LIBELLÉ servi (autorisé/achevé). */}
                          <span className="text-[10.5px] text-txt">{o.commune} · <b className="text-txt-hi">{o.nb_logements}</b> lgt · {o.n_permis} permis{o.date_max ? ` · ${fmtDateSitadel(o.date_max)}` : ''}{o.etat_libelle ? ` · ${o.etat_libelle}` : ''}{o.depot_jour_connu === false ? <span className="text-txt-dim"> · jour de dépôt inconnu</span> : null}</span>
                          {/* OUTIL-PERMIS-FIX-16 (LOT 4) — PÉTITIONNAIRE que Sitadel nomme (le demandeur), distinct
                              du propriétaire cadastral (l'en-tête du groupe). Affiché seulement s'il est identifié. */}
                          {(o.petitionnaires ?? (o.petitionnaire_nom ? [{ nom: o.petitionnaire_nom, siren: o.petitionnaire_siren }] : [])).map(pet => (
                            <span key={pet.siren ?? pet.nom} data-vp-petitionnaire className="text-[10px] text-txt-mut">Pétitionnaire (Sitadel) · <b className="text-txt">{pet.nom}</b>{pet.siren ? <> · SIREN {pet.siren}</> : null}</span>
                          ))}
                          {o.idus[0] && (
                            <button data-vp-parcelle onClick={() => select(iduComplet(o.idus[0]))}
                              className="block truncate text-left font-mono text-[10px] text-mint hover:underline">{o.idus[0]} →</button>
                          )}
                        </div>
                      ))}
                    </div>

                    {/* PROMO-1 (P4) — programmes rattachés (dédoublonnés) : FAIT (nom) + LIEN, jamais un visuel. */}
                    {g.programmes.map((p, k) => (
                      <div key={k} data-vp-programme className="mt-0.5 rounded-md border border-mint/25 bg-mint/[0.05] px-2 py-1 text-[11px]">
                        <b className="block truncate text-txt-hi">{p.nom}</b>
                        {p.url && <a data-vp-programme-lien href={p.url} target="_blank" rel="noreferrer" className="text-mint hover:underline">voir sur le site de {p.promoteur_nom ?? 'ce promoteur'} →</a>}
                      </div>
                    ))}

                    {/* RECETTE-OUTILS-2 (R20) — deux colonnes ÉGALES (grille 1fr 1fr) côte à côte.
                        RETOURS-23 (pt 16) — les libellés tiennent DANS leur cadre : plus de `whitespace-nowrap`
                        (qui débordait à largeur minimale, cartes imbriquées) → le texte passe À LA LIGNE,
                        centré, sans jamais sortir du bouton. */}
                    {/* RETOUCHES-1129 (n° 43) — plus de « Voir sa frise » : la ligne pétitionnaire reste sur la
                        carte, et « Voir son patrimoine » tient sur UNE ligne, seul. */}
                    {g.siren && (
                      <div className="mt-1 flex flex-col gap-1.5 border-t border-line/60 pt-1.5">
                        <DeposesPetitionnaire siren={g.siren} />
                        <Bouton niveau="secondaire" ton="vert" data-vp-patrimoine onClick={() => voirPatrimoine(g.siren!)} className="w-full justify-center whitespace-nowrap text-[11px]">Voir son patrimoine →</Bouton>
                      </div>
                    )}
                  </>
                )}
              </div>
              )
            })}
          </div>
          {/* MINI-CORRECTIONS-2 (pt 20) — note de bas masquée quand l'onglet Construction est vide. */}
          {/* RETOUCHES-1129 (F, n° 34) — la note (servie par l'API) est dite dans le « i » du titre. */}

          {/* LOT S1 — programmes DÉJÀ collectés sur le site du promoteur (référentiel), scopés au SIREN
              courant. Un FAIT (nom · commune · année) + le rattachement à une opération quand connu +
              le lien externe. Aucun visuel du promoteur, comme partout ailleurs. */}
          {ownerSiren && (progs.data?.n ?? 0) > 0 && (
            /* RETOUCHES-1129 (E, n° 35) — une LIGNE par programme en trois colonnes (programme · commune et
               année · opération liée en puce), et la DATE DU RELEVÉ en tête : la liste vient d'une collecte
               manuelle (réponse B n° 36), on dit donc quand elle a été relevée. */
            <div data-vp-programmes-publies className="mt-1 rounded-lg border border-line-2 bg-surface-2 p-2.5">
              {(() => {
                const ps = progs.data!.programmes
                const releves = ps.map((p) => p.date_releve).filter((x): x is string => !!x).sort()
                const dernier = releves.length ? releves[releves.length - 1] : null
                return (
                  <>
                    <div className="mb-1.5 flex items-baseline justify-between gap-2">
                      <p className="text-[11.5px] font-medium text-txt-hi">Publiés sur son site <span className="font-normal text-txt-dim">· {progs.data!.n}</span></p>
                      {dernier && <span data-vp-programmes-releve className="shrink-0 text-[10px] text-txt-dim">relevés le {fmtJour(dernier)}</span>}
                    </div>
                    <div className="flex flex-col">
                      {ps.map((p) => (
                        <div key={p.id} data-vp-programme-publie className="flex items-center justify-between gap-2 border-t border-line/60 py-1 first:border-t-0">
                          <span className="min-w-0">
                            <span className="block break-words text-[11px] font-medium leading-snug">
                              {p.url ? <a href={p.url} target="_blank" rel="noreferrer" className="text-mint hover:underline">{p.nom} ↗</a> : <span className="text-txt">{p.nom}</span>}
                            </span>
                            <span className="block text-[10px] text-txt-mut">{[p.commune, p.annee].filter(Boolean).join(' · ') || '—'}</span>
                          </span>
                          {p.rattachement_mode
                            ? <span className="shrink-0 whitespace-nowrap rounded-full border border-mint/40 px-1.5 py-px text-[10px] text-mint" title={`Rattaché à une opération connue : ${p.op_commune ?? '—'} ${p.op_annee ?? ''}`}>opération {p.op_annee ?? '—'}</span>
                            : <span className="shrink-0 text-[10px] text-txt-off">sans opération liée</span>}
                        </div>
                      ))}
                    </div>
                    <p className="mt-1.5 flex items-center text-[9.5px] leading-snug text-txt-dim">Opération liée : une opération connue (permis Sitadel) du même propriétaire, même commune, année proche.
                      <InfoI aria="Comment la liste est tenue" tip="Liste relevée sur le site du promoteur par l’administrateur, puis validée ligne par ligne. Elle ne se met pas à jour toute seule : la date du relevé est en tête." /></p>
                  </>
                )
              })()}
            </div>
          )}
        </>
      )}
    </div>
  )
}
