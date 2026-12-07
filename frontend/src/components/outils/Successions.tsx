/** Veille patrimoniale sur les sociétés propriétaires. Critères et dates servis par l’API. */
import { useInfiniteQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { getSuccessions, estDelaiDepasse, SUCCESSIONS_PAGE, type SuccessionItem } from '../../lib/api'
import { fmtInt } from '../../lib/format'
import { useApp } from '../../store/useApp'
import { ListPaginationFooter } from '../ListPagination'
import { Squelette, Chargement } from '../Loading'
import { ErrorState } from '../States'
import { Siren } from '../shared/Siren'
import { Tip } from '../Tip'
import { CommuneScope } from './ModulePanel'

const fmtM2 = (v: number | null | undefined) => (v == null ? '—' : `${fmtInt(v)} m²`)

// RETOURS-25 (pt 12) — `methodeTip` (contenu du « i » méthode) retiré avec la section explicative.

export function Successions() {
  const focusParcelle = useApp((s) => s.focusParcelle)   // RETOURS-15 C8 — clic ligne → zoom + contour + fiche
  const select = useApp((s) => s.select)                  // RECETTE-1 F3 — fermer la fiche ouverte par une ligne
  const selectedIdu = useApp((s) => s.selectedIdu)

  const [commune, setCommune] = useState<string | null>(null)   // Toute l'île par défaut
  // RECETTE-1 (F3) — Réinitialiser : revient à « toute l'île » + ferme la fiche éventuellement ouverte.
  const resetAll = () => { setCommune(null); if (selectedIdu) select(null) }

  // CORRECTION-5 — filtre « sociétés radiées encore propriétaires » (signal distinct du dirigeant âgé).
  const [radiees, setRadiees] = useState(false)
  const q = useInfiniteQuery({
    queryKey: ['successions', commune, radiees],
    queryFn: ({ pageParam }) => getSuccessions(commune, 0, pageParam, radiees),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => { const n = pages.reduce((s, p) => s + p.items.length, 0); return n < last.total ? n : undefined },
    // PDF-RETOUCHES-1 (n° 30) — délai dépassé : pas de relance automatique (elle doublerait l'attente),
    // le message ci-dessous le dit et propose de réessayer.
    retry: (n, e) => !estDelaiDepasse(e) && n < 1,
  })
  const delaiDepasse = q.isError && estDelaiDepasse(q.error)
  const items = q.data?.pages.flatMap((p) => p.items) ?? []
  const meta = q.data?.pages[0]
  const total = meta?.total ?? 0
  // OUTILS-P1-1 (pt 1) — parcelles écartées (âge dirigeant ≥ 100 ans, donnée amont invraisemblable) :
  // comptées, jamais écartées en silence ; la date de la donnée RNE est dite au bandeau et à l'état vide.
  const ageEcarte = meta?.n_age_ecarte ?? 0
  const nRadiees = meta?.n_societes_radiees ?? 0
  const rne = meta?.rne_sync

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      {/* RETOURS-25 (pt 12) — section explicative (« Les parcelles … approche une succession » + « i »
          méthode) retirée. */}

      {/* entrée : périmètre EXPLICITE (Toute l'île par défaut). RETOURS-15 C8 — le filtre « Résiduel
          minimum (SDP) » est retiré (le tri serveur reste résiduel décroissant). */}
      <div className="flex flex-col gap-1">
        {/* MINI-CORRECTIONS-2 (pt 11 bis) — « Réinitialiser les filtres » remplacé par LA MÊME CROIX que
            partout ailleurs, en HAUT À DROITE du bloc de filtres, qui remet le périmètre à son départ
            (Toute l'île). Visible seulement si le filtre a été modifié (commune ≠ défaut). */}
        {commune && (
          <div className="flex justify-end">
            <button data-successions-reset-filtres onClick={resetAll} aria-label="Réinitialiser les filtres"
              className="flex h-6 w-6 items-center justify-center rounded-md border border-line-2 text-[11px] text-txt-mut transition-colors duration-quick hover:border-mint hover:text-txt-hi">
              ✕
            </button>
          </div>
        )}
        <div className="min-w-0 flex-1"><CommuneScope commune={commune} noteFiltre={false} onChange={(c) => setCommune(c)} /></div>
      </div>

      {q.isLoading && <Squelette lignes={6} />}
      {q.isError && (delaiDepasse
        ? <div data-successions-delai><ErrorState message="Le classement est en cours de calcul côté serveur (environ une minute après une mise à jour ou un redémarrage). Réessayez dans un instant." retry={() => q.refetch()} /></div>
        : <ErrorState message="Signal momentanément indisponible — réessayez." retry={() => q.refetch()} />)}
      {meta && total === 0 && (
        // ÉTAT VIDE HONNÊTE — jamais trois zéros : le périmètre, le signal et son millésime sont dits.
        <p data-successions-vide className="rounded-lg bg-surface-2 px-3 py-2 text-[11px] leading-snug text-txt-mut">
          Aucune parcelle correspondant aux critères de veille
          {commune ? <> à <b className="text-txt">{commune}</b></> : ' sur l’île'}.
          {/* OUTILS-P1-1 (pt 1) — la date de la donnée RNE est affichée. */}
          {meta.maj && <> Signal calculé le <b className="text-txt">{meta.maj}</b>.</>}
          {rne && <> Dernier chargement RNE le <b className="text-txt">{rne}</b>.</>}
          {ageEcarte > 0 && <> {fmtInt(ageEcarte)} parcelle{ageEcarte > 1 ? 's' : ''} écartée{ageEcarte > 1 ? 's' : ''} : âge du dirigeant ≥ 100 ans (donnée amont à vérifier).</>}
        </p>
      )}
      {meta && total > 0 && (
        <>
          {/* RETOUCHES-1129 (F, n° 72) — en-tête en DEUX lignes courtes. Restent visibles : le compte, le tri, la
              fraîcheur (date du signal, chargement RNE — OUTILS-P1-1 pt 1 : le nom et l'âge en viennent) et la réserve
              « des indices, pas la preuve d'une succession ». Dans le « i » : l'avertissement complet servi par l'API
              et les parcelles écartées (âge ≥ 100 ans, OUTILS-P1-1 pt 1). */}
          <div data-successions-bandeau className="rounded-lg bg-surface-2 px-3 py-2 text-[10.5px] leading-snug text-txt-mut">
            <b data-successions-total className="tnum text-txt">{fmtInt(total)}</b> parcelle{total > 1 ? 's' : ''}{commune ? ` — ${commune}` : ''},
            <span data-successions-tri> triées par plancher restant</span>
            {meta.maj && <> · signal du <b className="text-txt">{meta.maj}</b></>}
            {rne && <> · RNE au <b className="text-txt">{rne}</b></>}
            {/* CORRECTION-5 — combien de lignes portent une société RADIÉE encore propriétaire + filtre. */}
            <div className="mt-0.5">
              <label data-successions-radiees className="inline-flex cursor-pointer items-center gap-1 text-txt-mut">
                <input type="checkbox" checked={radiees} onChange={(e) => setRadiees(e.target.checked)} />
                Sociétés radiées encore propriétaires{!radiees && nRadiees > 0 ? ` (${fmtInt(nRadiees)})` : ''}
              </label>
            </div>
            <div className="mt-0.5 text-txt-dim">Des indices, pas la preuve d’une succession.
              <Tip garder tip={<span className="flex flex-col gap-1">
                {meta.avertissement && <span>{meta.avertissement}</span>}
                <span>Tri : plancher restant estimé (SDP), du plus grand au plus petit.</span>
                {ageEcarte > 0 && <span data-successions-age-ecarte>{fmtInt(ageEcarte)} parcelle{ageEcarte > 1 ? 's' : ''} écartée{ageEcarte > 1 ? 's' : ''} : âge du dirigeant ≥ 100 ans (donnée amont à vérifier).</span>}
              </span>}>
                <span role="button" tabIndex={0} aria-label="Détail du signal de succession" className="ml-1 cursor-help rounded-full border border-line-2 px-1 text-[8px] text-txt-dim">i</span>
              </Tip>
            </div>
          </div>

          <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
            {items.map((it) => (
              <Carte key={it.idu} it={it} onOpen={() => focusParcelle(it.idu, { fiche: true })} />
            ))}
          </div>
          <ListPaginationFooter shown={items.length} total={total} step={SUCCESSIONS_PAGE} onMore={() => q.fetchNextPage()}>
            {q.isFetchingNextPage && <Chargement variant="inline" delai={0} />}
          </ListPaginationFooter>
        </>
      )}
    </div>
  )
}

// Carte lisible (OUTILS-S2 Lot A) : IDU · résiduel Estimé — commune · surface · zone — société · SIREN · motif.
// Plus de case de sélection (le pont Courrier est retiré) ; la carte entière ouvre la fiche.
function Carte({ it, onOpen }: { it: SuccessionItem; onOpen: () => void }) {
  return (
    <div data-successions-row
      className="hover-fill cursor-pointer rounded-lg border border-line-2 bg-surface-3 px-2.5 py-1.5"
      onClick={(event) => { if (!(event.target as Element).closest('a, button')) onOpen() }}>
      <div className="flex items-start gap-2">
        <button type="button" onClick={onOpen} aria-label={`Ouvrir la fiche de ${it.idu}`} className="mt-0.5 font-mono text-[11px] text-txt-hi">{it.idu}</button>
        {/* OUTILS-P1-1 LOT3 (pt 5) — le grand chiffre à droite est LIBELLÉ : « plancher restant » (SDP
            résiduelle estimée), c'est aussi la clé de tri de la liste. */}
        <span className="ml-auto flex flex-col items-end leading-none">
          <span className="flex items-center gap-1">
            <span className="tnum text-[11px] text-txt">{fmtM2(it.sdp_residuelle_m2)}</span>
            {it.sdp_residuelle_m2 != null && <span className="rounded bg-amber-500/15 px-1 text-[8.5px] font-medium text-amber-500">Estimé</span>}
          </span>
          <span className="mt-0.5 text-[8px] uppercase tracking-wide text-txt-dim">SDP restante</span>
        </span>
      </div>
      {/* OUTILS-P1-1 LOT3b (pt 4) — parcelle À CHEVAL : la ligne de zone dit la COMPOSITION bizone au
          format de la fiche (« A 65 % · Ua 35 % ») au lieu de la seule zone dominante (qui cachait la
          part constructible d'où vient la SDP restante) ; sinon la zone dominante, comme avant. */}
      <div className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-[10.5px]">
        <span className="shrink-0 text-txt-mut">{it.commune}</span>
        <span className="text-txt-dim">·</span>
        <span className="shrink-0 text-txt-dim">{fmtM2(it.surface_m2)}</span>
        {it.zone_parts_libelle
          ? <><span className="text-txt-dim">·</span><span data-successions-bizone className="text-amber-500">{it.zone_parts_libelle}</span></>
          : it.zone && <><span className="text-txt-dim">·</span><span className="shrink-0 text-txt-dim">{it.zone}</span></>}
      </div>
      <div className="mt-0.5 flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5 text-[10.5px]">
        {/* PM nommée par construction (SIREN confirmé exigé) ; le repli particulier reste en ceinture */}
        {/* RECETTE-OUTILS-1 (pt 43) — dénomination + SIREN jamais tronqués : repli sur une 2e ligne au besoin */}
        <span className="min-w-0">
          {it.proprio.type === 'personne_morale'
            ? <span className="text-txt">
                {it.proprio.denomination}{it.proprio.siren ? <> · <Siren value={it.proprio.siren} className="font-mono text-[10px] text-txt-dim" /></> : null}
              </span>
            : <span className="italic text-txt-dim">particulier — non nommé</span>}
        </span>
        <Motif it={it} />
      </div>
    </div>
  )
}

// Motif RÉEL du signal, par parcelle (la seule donnée datée est le calcul — servie au bandeau).
// DONNEES-1 lot 2.3 — le silence de dépôt de comptes BODACC (≥ 3 ans) renforce le motif « sommeil ».
function Motif({ it }: { it: SuccessionItem }) {
  // FRONT-CHIFFRES-2 (F27) — « dépôt muet » servi à plat (seuil back SEUIL_DEPOT_MUET_ANS) ; le front
  // ne recalcule plus l'ancienneté du silence de dépôt.
  const depotMuet = it.depot_comptes?.muet ?? false
  // OUTILS-P1-1 (pt 1) — libellé FACTUEL, sans pronostic : « Nom · N ans » quand le dirigeant est nommé
  // (nom ET âge du même millésime RNE), sinon « Dirigeant de N ans » (jamais « dirigeant · » orphelin).
  // OUTILS-P1-1 LOT3 (pt 7) — « N ans » insécable (espace insécable  ) : le nombre et « ans » ne se
  // coupent jamais en bout de ligne, même quand le motif passe à la ligne (break-words).
  const base = it.sci_dormante ? 'SCI ancienne · mise à jour RNE ancienne ou inconnue'
    : it.dirigeant_age != null
      ? (it.dirigeant_nom ? `${it.dirigeant_nom} · ${it.dirigeant_age} ans` : `Dirigeant de ${it.dirigeant_age} ans`)
      : null
  const radiee = it.societe_etat?.libelle
  if (!base && !depotMuet && !radiee) return null
  // RECETTE-OUTILS-2 (R23) — plus de troncature (« aucun dépôt de compt… ») : le texte PEUT PASSER à la
  // ligne (`break-words`, plus de `shrink-0`), et la mention de dépôt descend sur SA ligne (« Nom · âge »,
  // puis « aucun dépôt de comptes » dessous), comme le demande le mandat.
  return (
    <span className="min-w-0 break-words text-txt-dim">
      {radiee && <span data-succ-radiee className="block font-medium text-st-creuser">{radiee.charAt(0).toUpperCase() + radiee.slice(1)} — encore propriétaire</span>}
      {base}{!it.sci_dormante && it.age_au_calcul && ' (âge au calcul du signal)'}
      {depotMuet && it.depot_comptes?.annee_parution != null && (
        <span className="block">Dernière publication de comptes repérée au BODACC en {it.depot_comptes.annee_parution}</span>
      )}
    </span>
  )
}
