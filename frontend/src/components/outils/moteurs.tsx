import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Siren } from '../shared/Siren'   // RETOURS-12 T2 — SIREN cliquable Pappers
import { useEffect, useState } from 'react'
import { ListPaginationFooter } from '../ListPagination'
import { ParcelInput } from '../ParcelInput'   // OUTILS-MUSCLER-1 B1 — entrée par parcelle (omnibox)
import { ApiError, addProfile, getCommunes, getMoteursConfig, getProfiles, getResults, motAssemblage, motBarometre, motMarcheCommune, motSimulPlu, motSimulPluZones, motZan, promoteursActifs, zanParcelle } from '../../lib/api'
import { CLIENT } from '../../lib/strings'
import { fmtDec, fmtEurCompact, fmtInt } from '../../lib/format'
import { TOKENS } from '../../lib/tokens'
import { EMPTY_FILTERS, useApp } from '../../store/useApp'
import { Chargement, Squelette } from '../Loading'
import { EmptyState, ErrorState } from '../States'
import { Tip } from '../Tip'
import { CP_COMMUNES } from '../panel/FiltreLabuse'   // RETOURS-11 T6 — source unique des 24 communes
import { trierCommunes } from '../../lib/communes'
import { Bouton } from '../ui/Bouton'
import { Badge } from '../ui/Badge'   // MINI-CORRECTIONS-2 (pt 21) — badge « estimé » habituel (neutre)
import { Select } from '../ui/Select'   // U3 (RECETTE-OUTILS-4) — menu déroulant partagé
import { EntreeParcelle } from './EntreeParcelle'   // RECETTE-1 H5 — entrée parcelle (adresse OU clic carte)

const fmt = fmtInt

function Banner({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line-2 bg-mint/[0.05] px-3 py-2 text-[10.5px] leading-relaxed text-txt-mut">
      {children}
    </div>
  )
}

/* ───────────── M15 — SIMULATEUR PLU ───────────── */

// M137-Q — le périmètre est piloté par l'outil PLU unifié (choix EXPLICITE, `communeOverride`).
// Sans prop, repli sur le filtre global (compat) — mais l'outil unifié passe toujours le choix.
export function M15({ communeOverride }: { communeOverride?: string | null } = {}) {
  const globalCommune = useApp((s) => s.commune)
  const commune = communeOverride !== undefined ? communeOverride : globalCommune
  const qc = useQueryClient()
  const zones = useQuery({ queryKey: ['m15z', commune], queryFn: () => motSimulPluZones(commune) })
  const [zone, setZone] = useState<string | null>(null)
  // PLU Lot A — pagination SOCLE : le recalcul à blanc se pagine par `offset` (cap serveur par page)
  // jusqu'à épuisement ; les totaux (n_total, SDP estimée, bascules) sont servis STABLES par le back.
  const sim = useInfiniteQuery({
    queryKey: ['m15', zone, commune],
    queryFn: ({ pageParam, signal }) => motSimulPlu(zone!, commune, pageParam, signal),
    initialPageParam: 0,
    getNextPageParam: (last: any, pages) => { const n = pages.reduce((s, p: any) => s + (p.items?.length ?? 0), 0); return n < (last.n_total ?? 0) ? n : undefined },
    enabled: !!zone,
  })
  useEffect(() => { setZone(null) }, [commune])   // les zones AU diffèrent par commune → on repart à zéro
  const { setModuleMap, select } = useApp()   // fix : la liste était inerte (select non branché)
  const pages = (sim.data?.pages ?? []) as Record<string, any>[]
  const meta = pages[0]
  const items = pages.flatMap((p) => (p.items ?? []) as Record<string, any>[])
  const total = meta?.n_total ?? 0

  // RETOURS-10 (T3) — plus de « Tout charger » : on ne tire jamais tout d'un coup. « Voir 200 de plus ».

  useEffect(() => {
    setModuleMap({ idus: items.filter((i) => i.bascule_potentielle).map((i) => i.idu), extra: null })
    return () => setModuleMap({ idus: [], extra: null })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sim.dataUpdatedAt])

  // Annulation EFFECTIVE (Lot B, UI honnête) : abort la requête en vol + retour au choix de zone.
  const annuler = () => { qc.cancelQueries({ queryKey: ['m15', zone, commune] }); setZone(null) }

  return (
    // §1a — un seul conteneur de défilement (wrapper ModulePanel = overflow-hidden).
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto pr-0.5">
      {/* RETOURS-14 S10 — le paragraphe « recalcul à blanc » vit désormais dans l'accordéon
          UNIQUE « Attention (2) » de l'écran Procédures (ProcedureChangement) — plus deux
          accordéons empilés. */}
      <div className="flex flex-wrap gap-1.5">
        {(zones.data ?? []).map((z) => (
          <button key={z.zone} onClick={() => setZone(z.zone)}
            className={`rounded-full border px-2.5 py-1 text-[11px] ${zone === z.zone ? 'border-mint text-mint' : 'border-line-2 text-txt-mut'}`}>
            {z.zone} → U
          </button>
        ))}
      </div>

      {/* UI DE CHARGEMENT HONNÊTE (Lot B) — points menthe + Annuler pendant le recalcul (~2 s). */}
      {sim.isLoading && (
        <div data-m15-loading className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between">
            <p className="text-[11px] text-txt-mut">Recalcul à blanc en cours…</p>
            <Bouton niveau="lien" data-m15-annuler onClick={annuler}>Annuler</Bouton>
          </div>
          <Chargement variant="bloc" />
        </div>
      )}
      {sim.isError && <ErrorState message="Recalcul indisponible — réessayez." retry={() => sim.refetch()} />}

      {meta && !sim.isLoading && (
        <>
          <div className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px] text-txt-mut">
            {/* CHASSE-DONNEES-FIX-1 (Lot 4, E-83) — sans parcelle U comparable, l'analogie est NON
                CALCULABLE : on le DIT, jamais un ratio 0 / « SDP estimée 0 m² » présenté comme mesuré. */}
            {meta.calculable === false ? (
              <div><b className="text-txt">{fmt(total)}</b> parcelles en {meta.zone} · simulation <b className="text-txt">non calculable</b> — aucune parcelle U comparable dans le périmètre (pas d'analogie possible, aucune SDP estimée).</div>
            ) : (
              <>
                <div><b className="text-txt">{fmt(total)}</b> parcelles en {meta.zone} · ratio analogie <b className="text-txt">{meta.ratio_analogie}</b></div>
                <div className="mt-1">SDP estimée totale <b className="tnum text-mint">{fmt(meta.sdp_totale_estimee_m2)} m²</b> ·{' '}
                  <b className="tnum text-mint">{fmt(meta.bascules_potentielles)}</b> bascules potentielles (surlignées)</div>
              </>
            )}
          </div>
          <div className="flex flex-col gap-1">
            {items.map((i) => (
              <button key={i.idu} data-m15-item onClick={() => select(i.idu)}
                className="flex items-center gap-2 rounded-lg border border-line-2 bg-surface-3 px-3 py-1.5 text-left text-[11px] transition-colors duration-quick hover:border-mint/60">
                <span className="font-mono text-txt-hi">{i.idu.slice(8)}</span>
                <span className="text-txt-dim">{fmt(i.surface_m2)} m²</span>
                <span className={`ml-auto tnum ${i.bascule_potentielle ? 'text-mint' : 'text-txt-dim'}`}>
                  SDP est. {fmt(i.sdp_estimee_m2)} m²{i.bascule_potentielle ? ' ▲' : ''}
                </span>
              </button>
            ))}
          </div>
          {/* PAGINATION SOCLE (RETOURS-10 T3) — « Voir N de plus » seul, compteur toujours visible. */}
          <ListPaginationFooter
            className="flex flex-wrap items-center gap-3 border-t border-line pt-2 text-[11px] text-txt-mut"
            shown={items.length} total={total} step={meta.cap ?? 200}
            onMore={() => sim.fetchNextPage()}>
            {sim.isFetchingNextPage && <Chargement variant="inline" delai={0} />}
          </ListPaginationFooter>
        </>
      )}
    </div>
  )
}

/* ───────────── M16 — ASSEMBLAGE ───────────── */

const ASM_MAX_DEFAUT = 8   // repli ; CHASSE-DONNEES-FIX-1 (E-78) la valeur vient de /moteurs/config.

export function M16() {
  const { msel, setMsel, setModuleMap, parcelPrefill, setParcelPrefill, select } = useApp()   // MINI-CORRECTIONS-2 (pt 23) — `ouvrirEtude` retiré (bouton Étude supprimé)
  // CHASSE-DONNEES-FIX-1 (suite 2, E-78) — plafond d'écran SERVI (config/moteurs.yaml), plus codé en
  // dur : un seul endroit décide « 8 max » (décision Vic RECETTE-1 H5), le back plafonne à 30 (API).
  const cfgMot = useQuery({ queryKey: ['moteurs-config'], queryFn: getMoteursConfig, staleTime: 3600_000 })
  const ASM_MAX = cfgMot.data?.assemblage_max_ecran ?? ASM_MAX_DEFAUT
  const run = useMutation({ mutationFn: () => motAssemblage(msel) })
  // RECETTE-PROD-1 (1) — ouvrir l'Assemblage FERME la fiche parcelle en cours : sinon une fiche « sans
  // rapport » restait ouverte à droite (état résiduel). Le clic-carte en mode assemblage compose msel
  // (MapView, module='assemblage') et n'ouvre PAS de fiche → l'ancienne ne « ressuscite » pas.
  useEffect(() => { select(null) }, [])  // eslint-disable-line react-hooks/exhaustive-deps
  // RECETTE-1 (H5, Vic) — refonte en ÉTAPES (modèle Comparer communes). Étape 1 = choisir les parcelles
  // (EntreeParcelle + clic carte), 8 max. La section « parcelles voisines » (rings/voisines) est RETIRÉE.
  const [max8, setMax8] = useState(false)
  const addDepart = (idu: string) => {
    const i = idu.trim().toUpperCase()
    if (!i || msel.includes(i)) return
    if (msel.length >= ASM_MAX) { setMax8(true); return }
    setMax8(false); setMsel([...msel, i])
  }
  // garde-fou : un clic carte (MapView, module='assemblage') pousse directement dans msel → on plafonne
  // aussi côté store à 8 et on dit pourquoi (la 9ᵉ est refusée, pas coupée en silence).
  useEffect(() => {
    if (msel.length > ASM_MAX) { setMsel(msel.slice(0, ASM_MAX)); setMax8(true) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [msel])
  // RECETTE-1 (H5, F3) — Réinitialiser : vide la liste + le résultat ; reste dans l'outil.
  // RECETTE-OUTILS-1 (T5) — plus de bouton « Réinitialiser » ni de resetAll : la sélection se gère
  // par les puces retirables (× sur chaque parcelle, ci-dessous).
  // M-ENTREE — porte fiche → Assemblage : la parcelle devient la 1ʳᵉ du lot (motif parcelPrefill
  // partagé, consommation-puis-reset) ; l'utilisateur agrège les autres au clic-carte / à l'omnibox.
  useEffect(() => {
    if (parcelPrefill) { setMsel([parcelPrefill]); setParcelPrefill(null) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [parcelPrefill])
  // B5 — retour du Scan patrimoine : la sélection d'assiette revient par PREFILL consommé (idiome
  // parcelPrefill — survit à la double-invocation StrictMode, contrairement à un msel posé d'avance
  // que le cleanup GB-010 effacerait au montage).
  const mselPrefill = useApp((s) => s.mselPrefill)
  const setMselPrefill = useApp((s) => s.setMselPrefill)
  useEffect(() => {
    if (mselPrefill?.length) { setMsel(mselPrefill); setMselPrefill(null) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mselPrefill])
  useEffect(() => {
    setModuleMap({ idus: msel, extra: null })
    // RETOURS-25 (pt 1) — le message « 8 parcelles maximum » DISPARAÎT dès qu'on repasse sous 8 (quelle
    // que soit la voie de retrait : puce ×, « Retirer les vides », clic carte). Avant, certains retraits
    // (ex. « Retirer les vides ») ne remettaient pas max8 à false → le message collait.
    if (msel.length < ASM_MAX) setMax8(false)
    // RECETTE-PROD-1 (1) — toute modification de la sélection PÉRIME le résultat précédent : on le
    // réinitialise pour que le bouton « Vérifier l'assemblage » RÉAPPARAISSE (et qu'aucun résultat
    // obsolète ne traîne sous une sélection qui a changé).
    run.reset()
    return () => setModuleMap({ idus: [], extra: null })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [msel])
  // GB-010 (patron LOT7 Courrier) : la sélection msel NE SURVIT PAS à l'outil — purgée au démontage de
  // l'Assemblage, pour qu'elle ne réapparaisse pas à la réouverture ni ne fuie vers un autre outil.
  useEffect(() => () => setMsel([]), [])  // eslint-disable-line react-hooks/exhaustive-deps
  // M15 A1 : la visibilité des parcelles (couche de picking violette `ile-pick`) est gérée par
  // MapView quand `module === 'assemblage'` — les contours de toutes les parcelles apparaissent,
  // bien lisibles, dès qu'on zoome (les tuiles se chargent). Voir MapView `ile-pick`.
  const d = run.data
  // RETOURS-25 (pt 1) — la tuile « vs meilleure seule » (gain_ratio/gain_pct) est retirée ; plus de lecture ici.
  return (
    // §1a — UN SEUL conteneur de défilement (wrapper ModulePanel = overflow-hidden).
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto pr-0.5">
      {/* RECETTE-OUTILS-1 (T5) — plus de « Réinitialiser » en tête. Assemblage étant un outil MULTI-
          parcelles, la sélection se gère par les puces retirables (× sur chaque parcelle, ci-dessous) ;
          pas de ligne « Changer de parcelle » (qui ne vaut que pour une parcelle unique). */}
      {/* RECETTE-4 — l'encart d'explication en tête (« Réunissez des parcelles voisines… ») est RETIRÉ
          (décision Vic) : l'outil se lit directement par ses étapes. */}
      {/* RECETTE-1 (H5, Vic) — ÉTAPE 1 « Choisir les parcelles » : EntreeParcelle (adresse OU clic carte)
          + liste des parcelles retenues (✕), 8 maximum, puis « Vérifier l'assemblage ». */}
      {/* RETOURS-26 (pt 2) — « Étape 1 — » retiré : il n'y a qu'une étape. */}
      <p className="label-caps text-[9.5px]">Choisir les parcelles ({ASM_MAX} maximum)</p>
      <EntreeParcelle source={null} viderApresPick onPick={(i) => addDepart(i)} />
      <div className="flex flex-wrap gap-1">
        {msel.map((i) => (
          <button key={i} data-asm-chip onClick={() => { setMsel(msel.filter((x) => x !== i)); setMax8(false) }}
            className="min-h-7 rounded-full border border-mint/60 px-2 py-0.5 font-mono text-[11px] text-mint transition-colors duration-quick hover:bg-mint/10">
            {i.slice(8)} ×
          </button>
        ))}
        {msel.length === 0 && <span className="text-[11px] text-txt-dim">aucune parcelle sélectionnée</span>}
      </div>
      {max8 && <p data-asm-max className="text-[10.5px] text-st-creuser">{ASM_MAX} parcelles maximum pour un assemblage.</p>}
      {/* RECETTE-PROD-1 (1) — le bouton DISPARAÎT une fois l'assemblage vérifié (résultat `d` présent) :
          il ne reste plus affiché sous le résultat. Il réapparaît dès que la sélection change (run.reset
          dans l'effet [msel] ci-dessus) pour permettre une nouvelle vérification. */}
      {!d && (
        <Bouton niveau="primaire" ton="vert" data-asm-verifier onClick={() => msel.length >= 2 && run.mutate()} disabled={msel.length < 2 || run.isPending}
          className="w-full">
          {run.isPending ? 'Vérification…' : `Vérifier l'assemblage (${msel.length})`}
        </Bouton>
      )}
      {/* OUTIL-ASSEMBLAGE-FIX-3 (LOT 4) — erreur « moins de 2 valides » : on NOMME les introuvables (lues
          dans le détail structuré du 404), au lieu d'un message générique. La promesse « introuvable nommé »
          est tenue même quand TOUT est introuvable (cas où l'API lève 404 avant tout calcul). */}
      {run.isError && (() => {
        const _e = run.error as ApiError | undefined
        const _do = (_e?.detailObj && typeof _e.detailObj === 'object') ? _e.detailObj as Record<string, any> : null
        const _intr = Array.isArray(_do?.introuvables) ? _do!.introuvables as string[] : []
        if (_intr.length > 0) {
          return (
            <div data-asm-introuvables-err className="flex flex-col gap-1 rounded-lg border border-st-ecartee/50 bg-st-ecartee/[0.09] px-3 py-2 text-[11px] leading-snug text-st-ecartee">
              <b>{_intr.length} identifiant{_intr.length > 1 ? 's' : ''} introuvable{_intr.length > 1 ? 's' : ''} — pas d'assemblage possible</b>
              <div className="flex flex-wrap gap-1">
                {_intr.map((i) => (
                  <span key={i} className="rounded-full border border-st-ecartee/50 px-2 py-0.5 font-mono text-[11px]">{i.slice(8) || i}</span>
                ))}
              </div>
              <span className="text-txt-dim">{_do?.n_demandes ?? _intr.length} parcelle{(_do?.n_demandes ?? _intr.length) > 1 ? 's' : ''} demandée{(_do?.n_demandes ?? _intr.length) > 1 ? 's' : ''}, {_do?.n_trouvees ?? 0} trouvée{(_do?.n_trouvees ?? 0) > 1 ? 's' : ''} — il faut au moins 2 parcelles valides.</span>
              <button onClick={() => run.mutate()} className="mt-1 self-start text-[11px] underline">Réessayer</button>
            </div>
          )
        }
        return <ErrorState message={_e?.detail || 'Erreur — au moins 2 parcelles valides ?'} retry={() => run.mutate()} />
      })()}

      {/* OUTIL-ASSEMBLAGE-FIX-2 (LOT 4, pt 6) — identifiant(s) INTROUVABLE(S) nommé(s) : le calcul ne
          porte QUE sur les parcelles trouvées ; on ne dit plus « N parcelles » quand il en manque. */}
      {d && Array.isArray(d.introuvables) && d.introuvables.length > 0 && (
        <div data-asm-introuvables className="flex flex-col gap-1 rounded-lg border border-st-ecartee/50 bg-st-ecartee/[0.09] px-3 py-2 text-[11px] leading-snug text-st-ecartee">
          <b>{d.introuvables.length} identifiant{d.introuvables.length > 1 ? 's' : ''} introuvable{d.introuvables.length > 1 ? 's' : ''} — écarté{d.introuvables.length > 1 ? 's' : ''} du calcul</b>
          <div className="flex flex-wrap gap-1">
            {(d.introuvables as string[]).map((i) => (
              <span key={i} className="rounded-full border border-st-ecartee/50 px-2 py-0.5 font-mono text-[11px]">{i.slice(8) || i}</span>
            ))}
          </div>
          <span className="text-txt-dim">{d.n_demandes} parcelle{d.n_demandes > 1 ? 's' : ''} demandée{d.n_demandes > 1 ? 's' : ''}, {d.n} trouvée{d.n > 1 ? 's' : ''} — le bilan ci-dessous porte sur ces {d.n}.</span>
        </div>
      )}

      {/* RECETTE-1 (H5, Vic) — ÉTAPE 2 « Assemblage ». NON contiguës → « pas d'assemblage possible » +
          les parcelles ISOLÉES, RIEN D'AUTRE (deux blocs séparés ne font pas une opération). */}
      {d && !d.relie && (
        <div data-asm-pas-possible className="flex flex-col gap-2 rounded-lg border border-st-ecartee/50 bg-st-ecartee/[0.09] px-3 py-2.5 text-[11.5px] leading-snug text-st-ecartee">
          <b>Pas d'assemblage possible : ces parcelles ne se touchent pas.</b>
          {(d.isolees as string[] | undefined)?.length ? (
            <>
              <span className="text-txt-dim">Parcelle{(d.isolees as string[]).length > 1 ? 's' : ''} isolée{(d.isolees as string[]).length > 1 ? 's' : ''} (hors du bloc d'un seul tenant) :</span>
              <div className="flex flex-wrap gap-1">
                {(d.isolees as string[]).map((i) => (
                  <span key={i} data-asm-isolee className="rounded-full border border-st-ecartee/50 px-2 py-0.5 font-mono text-[11px] text-st-ecartee">{i.slice(8)}</span>
                ))}
              </div>
            </>
          ) : null}
        </div>
      )}

      {/* ÉTAPE 2 — assiette RELIÉE (d'un bloc) : l'en-tête puis le résultat. OUTIL-ASSEMBLAGE-FIX-1
          (LOT 1) — « contiguës » n'est dit QUE pour de vrais bords partagés (tenant_unique) ; reliée
          par un contact ponctuel ou un petit vide → on le DIT et on réserve le chiffrage. */}
      {d && d.relie && (
        <>
          {/* RETOURS-25 (pt 1) — « · surface totale … » retiré de cet en-tête (la surface vit UNE SEULE
              fois dans la tuile « Surface d'assiette » ci-dessous). */}
          {d.tenant_unique ? (
            <p data-asm-contigu className="text-[11.5px] text-mint">
              <b className="tnum">{d.n}</b> parcelle{d.n > 1 ? 's' : ''} contiguë{d.n > 1 ? 's' : ''}
            </p>
          ) : (
            <p data-asm-contigu data-asm-lien-faible className="text-[11.5px] text-st-creuser">
              <b className="tnum">{d.n}</b> parcelle{d.n > 1 ? 's' : ''} reliée{d.n > 1 ? 's' : ''} — <b>pas d'un seul tenant</b>
            </p>
          )}
          {/* Détail de chaque lien : bord commun mesuré (longueur), contact par un point, petit vide. */}
          {Array.isArray(d.liens) && d.liens.length > 0 && (
            <ul data-asm-liens className="flex flex-col gap-0.5 text-[10.5px] leading-snug text-txt-dim">
              {(d.liens as Record<string, any>[]).map((ln, k) => (
                <li key={k} data-asm-lien={ln.type}>
                  <span className="font-mono">{(ln.a as string).slice(8)}–{(ln.b as string).slice(8)}</span>{' '}
                  {/* OUTIL-ASSEMBLAGE-FIX-8 (LOT 4) — le moteur renvoie QUATRE types (bord / bord_court /
                      point / vide). `bord_court` (bord cadastral partagé < seuil, vide_m = null) n'avait PAS
                      de branche : il tombait sur « petit vide » et `(ln.vide_m).toFixed(2)` plantait l'écran
                      (null → TypeError). On le rend AVEC sa longueur de bord et un « à vérifier », et on
                      protège la branche vide d'un vide_m absent. */}
                  {ln.type === 'bord'
                    ? <>bord commun <b className="text-mint">{fmt(ln.longueur_bord_m)} m</b></>
                    : ln.type === 'bord_court'
                      ? <span className="text-st-creuser">bord commun très court <b>{fmtDec(ln.longueur_bord_m as number, 2)} m</b> — à vérifier</span>
                      : ln.type === 'point'
                        ? <span className="text-st-creuser">contact par un point (aucun bord commun)</span>
                        : <span className="text-st-creuser">petit vide cadastral <b>{ln.vide_m != null ? (ln.vide_m as number).toFixed(2) : fmt(ln.longueur_bord_m)} m</b></span>}
                </li>
              ))}
            </ul>
          )}
          {d.tenant_avertissement && (
            <p data-asm-tenant-avert className="rounded-lg border border-st-creuser/50 bg-st-creuser/[0.09] px-3 py-2 text-[10.5px] leading-snug text-st-creuser">
              {d.tenant_avertissement as string}
            </p>
          )}
          {d.tronquee && <p className="text-[10.5px] text-st-creuser">Assiette limitée aux {fmt(d.cap)} premières parcelles.</p>}
          {/* RETOURS-25 (pt 1) — chips « d'un seul tenant » + « N interlocuteurs » RETIRÉES : doublons
              (« contiguës » dit déjà le seul tenant ; les interlocuteurs sont dans « approche propriétaire »). */}
          {(() => {
            const vides = (d.items as Record<string, any>[]).filter((i) => i.sdp_m2 === 0)
            if (vides.length === 0) return null
            const n = vides.length
            return (
              <div data-asm-sans-droits className="flex flex-col gap-1.5 rounded-lg border border-st-creuser/50 bg-st-creuser/[0.09] px-3 py-2 text-[11px] leading-snug text-st-creuser">
                <span><b>{n} parcelle{n > 1 ? 's' : ''} avec une reconstruction individuelle estimée à 0 m²</b> <span className="text-txt-dim">Le calcul de l’union tient compte de la géométrie réunie. Les retirer ?</span></span>
                <Bouton niveau="secondaire" ton="vert" data-asm-retirer-vides onClick={() => { const rm = new Set(vides.map((i) => i.idu as string)); setMsel(msel.filter((x) => !rm.has(x))) }}
                  className="self-start">
                  Retirer {n > 1 ? `ces ${n} parcelles` : 'cette parcelle'}
                </Bouton>
              </div>
            )
          })()}

          {/* OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 6) — l'HYPOTHÈSE de maîtrise foncière est dite AVANT le
              résultat : le chiffrage suppose la maîtrise de TOUTE l'assiette (acquisition de toutes les
              parcelles) et la disparition des limites internes. L'outil ne vérifie ni propriétaire unique
              ni accord. */}
          <p data-asm-maitrise className="rounded-md border border-line-2 bg-surface-2 px-3 py-1.5 text-[10.5px] leading-snug text-txt-dim">
            <b className="text-txt">Hypothèse :</b> le chiffrage suppose la maîtrise de toute l'assiette (acquisition des {d.n} parcelles) et la disparition des limites internes. Propriétaires, accords et faisabilité restent à vérifier.
          </p>
          {/* OUTIL-ASSEMBLAGE-FIX-2 (LOT 1, pts 1-2) — l'obligation de MIXITÉ portée à l'écran COMME LA
              FICHE : règle, article, page, part concernée. Et quand le résultat est une BORNE HAUTE
              (régime intermédiaire / part aidée non chiffrée), on le DIT clairement — ce n'est pas le
              chiffre réglementaire de l'opération. */}
          {d.mixite && (d.mixite as any).servitude && (() => {
            const m = d.mixite as Record<string, any>
            const cite = [m.article, m.page].filter(Boolean).join(' · ')
            // OUTIL-ASSEMBLAGE-FIX-8 (LOT 2 / « mieux » 1) — à Saint-Paul (secteur SMS), on affiche le
            // DÉNOMINATEUR : 30 % de la SDP affectée aux logements, arrondi supérieur en nombre de logements.
            const log = Number(m.logements)   // NaN si absent → clause omise (jamais « 0 logements » fabriqué)
            const denom = (m.origine === 'secteur_sms' && m.quota_pct)
              ? `30 % de la SDP affectée aux logements, arrondi supérieur en nombre de logements (Art. 2 p. 106)${log ? ` — soit ≈ ${Math.ceil(m.quota_pct / 100 * log)} sur ${Math.round(log)} logements` : ''}.`
              : null
            // OUTIL-ASSEMBLAGE-FIX-8 (LOT 2) — avertissements PORTÉS par le canal mixité (ex. exclusion ZAC
            // Marie Caze / Sans Souci) : l'écran Assemblage ne les perdait plus que le moteur les connaît.
            const averts = Array.isArray(m.avertissements) ? (m.avertissements as string[]) : []
            return (
              <div data-asm-mixite className={`rounded-lg border px-3 py-2 text-[11px] leading-snug ${m.borne_haute ? 'border-st-creuser/50 bg-st-creuser/[0.09] text-st-creuser' : 'border-line-2 bg-surface-2 text-txt'}`}>
                <div className="font-medium">Obligation de mixité sociale{cite ? <span className="text-txt-dim"> · {cite}</span> : null}</div>
                {m.declenchee ? (
                  <div className="mt-0.5">
                    {m.regime === 'plein'
                      ? <>Programme soumis : <b>{m.quota_pct}%</b> {m.produits} ({m.critere}).</>
                      : <>Programme soumis (régime intermédiaire) : <b>{m.quota_pct}%</b> du nombre de logements en {m.produits} ({m.critere}).</>}
                    {denom && <div data-asm-mixite-denom className="mt-0.5 text-txt-dim">Dénominateur : {denom}</div>}
                  </div>
                ) : (
                  <div className="mt-0.5 text-txt-dim">Secteur de mixité sociale — clause non déclenchée sur ce programme ({m.detail}).</div>
                )}
                {m.borne_haute && (
                  <div data-asm-mixite-borne className="mt-1 font-medium">
                    ⚠ Charge foncière = <b>borne haute</b> (chiffre d'affaires au prix libre). La <b>part aidée</b> n'est PAS chiffrée (aucun prix social/accession sourcé) : ce n'est pas le résultat réglementaire de l'opération, mais son plafond.
                  </div>
                )}
                {averts.map((a, k) => (
                  <div key={k} data-asm-mixite-avert className="mt-1 text-[10.5px] leading-snug text-amber">⚠ {a}</div>
                ))}
              </div>
            )
          })()}
          {/* RETOURS-26 (pt 1) — `flex flex-col gap-2` : un espace NORMAL (et constant) entre les tuiles et
              « Bilan » — avant, les deux blocs étaient collés, et « Bilan » ouvert empiétait sur les tuiles. */}
          <div className="flex flex-col gap-2 rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px]">
            {/* CAS I — assiette sans potentiel : on le DIT, pas de bloc gain trompeur. */}
            {d.lecture_capacite && <p data-asm-capacite className="text-[12px] text-txt">{d.lecture_capacite}</p>}
            {d.sans_potentiel ? (
              <div data-asm-sans-potentiel className="rounded-md bg-st-ecartee/[0.08] px-2 py-1.5 text-[11px] leading-snug text-st-ecartee">
                Aucun bilan financier retenu pour cet assemblage.
              </div>
            ) : (
              <>
                {/* point 1 — DEUX GRANDEURS DISTINCTES : surface d'assiette ≠ SDP cumulée (fini
                    « assiette 11 065 m² SDP » qui mélangeait tout). + logements + ×gain (point 2).
                    OUTILS-P1-1 (pt 2) — pile verticale pleine largeur : la SDP porte TROIS lectures
                    (existant / si conservé / après démolition) qui ont besoin de la largeur. */}
                <div className="flex flex-col gap-1.5">
                  <div data-asm-kpi="surface" className="rounded-md bg-surface-3 px-2 py-1.5">
                    <div className="text-[9px] text-txt-dim">Surface d'assiette</div>
                    {/* RETOURS-29 (Assemblage) — « 196 m² » ne se coupe plus (whitespace-nowrap). */}
                    <div className="tnum whitespace-nowrap text-[14px] font-semibold text-txt">{fmt(d.surface_totale_m2)} m²</div>
                    {/* NU-G-007 — la SDP cumulée est bornée à la PART EN ZONE CONSTRUCTIBLE (comme l'Étude
                        du même assemblage) : on DIT la part constructible et le % hors zone, pour ne pas
                        laisser croire que toute l'assiette se bâtit (ex. 40 % hors zone → Étude « Impossible »). */}
                    {d.pct_hors_zone != null && d.pct_hors_zone > 0 && (
                      <div data-asm-hors-zone className="mt-0.5 text-[9px] leading-tight text-amber">
                        dont {fmt(d.surface_constructible_m2)} m² en zone constructible · {d.pct_hors_zone} % hors zone
                      </div>
                    )}
                  </div>
                  {/* OUTIL-ASSEMBLAGE-FIX-1 (LOT 2) — capacité PAR ZONE : chaque portion avec ses règles
                      (emprise au sol après recul, hauteur en niveaux, recul limites/voie), puis sommée.
                      Affiché seulement quand l'assiette est à cheval sur plusieurs zones (sinon redondant). */}
                  {Array.isArray(d.zones_detail) && (d.zones_detail as any[]).filter((z) => z.constructible).length > 1 && (
                    <div data-asm-zones className="rounded-md bg-surface-3 px-2 py-1.5">
                      <div className="text-[9px] text-txt-dim">Capacité par zone (règles propres à chaque portion)</div>
                      <table className="mt-1 w-full text-[10px] text-txt">
                        <thead><tr className="text-txt-dim">
                          <th className="text-left font-normal">Zone</th>
                          <th className="text-right font-normal">emprise</th>
                          <th className="text-right font-normal">niv.</th>
                          <th className="text-right font-normal">recul</th>
                          <th className="text-right font-normal">SDP</th>
                        </tr></thead>
                        <tbody>
                          {(d.zones_detail as Record<string, any>[]).map((z, k) => (
                            <tr key={k} data-asm-zone={z.zone} className={z.constructible ? '' : 'text-txt-dim'}>
                              <td className="text-left font-mono">{z.zone}</td>
                              <td className="tnum text-right">{fmt(z.emprise_m2)} m²</td>
                              <td className="tnum text-right">{z.niveaux ?? '—'}</td>
                              <td className="tnum text-right">{z.recul_limites_m ?? '—'} m{z.recul_voirie_m != null && z.recul_voirie_m !== z.recul_limites_m ? ` · voie ${z.recul_voirie_m} m` : ''}</td>
                              <td className="tnum text-right font-semibold">{fmt(z.sdp_m2)} m²</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      <div className="mt-0.5 text-[8.5px] leading-tight text-txt-dim">
                        {/* OUTIL-ASSEMBLAGE-FIX-6 (LOT 6) — on DIT clairement que le recul sur voie n'est PAS
                            appliqué (la façade sur rue n'est pas identifiable au cadastre), au lieu d'un
                            « s'ajoute » qui pouvait se lire comme déjà fait. */}
                        Recul des limites séparatives appliqué à tout le contour. Le recul sur voie (ex. 4 m côté rue) n'est PAS déduit ici : la façade sur rue n'est pas identifiable au cadastre — capacité à minorer d'autant sur la rue.
                      </div>
                    </div>
                  )}
                  {/* OUTIL-ASSEMBLAGE-FIX-8 (LOT 6) — la phrase sur le recul côté voie vivait UNIQUEMENT dans
                      le tableau multizone (≥ 2 zones) : elle DISPARAISSAIT sur une assiette MONO-zone (trio
                      CV0724 + CV1506 + CV1507, 1 seule zone AU3c, recul voie 4 m). On la porte aussi quand il
                      n'y a qu'une zone constructible avec un recul sur voie réel. */}
                  {Array.isArray(d.zones_detail) && (() => {
                    const zc = (d.zones_detail as any[]).filter((z) => z.constructible)
                    const z0 = zc.length === 1 ? zc[0] : null
                    if (!z0 || !(z0.recul_voirie_m > 0)) return null
                    return (
                      <div data-asm-recul-voie className="rounded-md bg-surface-3 px-2 py-1 text-[8.5px] leading-tight text-txt-dim">
                        Recul des limites séparatives ({z0.recul_limites_m ?? '—'} m) appliqué à tout le contour. Le recul sur voie ({z0.recul_voirie_m} m côté rue) n'est PAS déduit ici : la façade sur rue n'est pas identifiable au cadastre — capacité à minorer d'autant sur la rue.
                      </div>
                    )
                  })()}
                  {/* LOT 2 / OUTIL-ASSEMBLAGE-FIX-6 (LOT 6) — surface AU SOL de chaque contrainte présente sur
                      l'assiette. Seul « hors zone constructible » est RETRANCHÉ du total (surface cumulée −
                      hors zone = surface constructible affichée) ; les emprises PPR rouge / emplacement
                      réservé / EBC sont la surface VISIBLE de la contrainte — leur effet NET est déjà intégré
                      dans la capacité (SDP) zone par zone (emprise après contraintes), pas re-déduit ici. On
                      ne présente donc plus ces footprints bruts comme « déduits de la capacité » (audit
                      finding 6 : 935 m² de rouge dont ~41 m² nets ; 2 386 m² d'ER dont ~1 827 m² nets). */}
                  {d.retranchements && (((d.retranchements as any).hors_zone_m2 > 0) || ((d.retranchements as any).ppr_rouge_m2 > 0) || ((d.retranchements as any).emplacement_reserve_m2 > 0) || ((d.retranchements as any).ebc_m2 > 0)) && (
                    <div data-asm-retranche className="rounded-md border border-amber/40 bg-amber/[0.07] px-2 py-1.5 text-[9.5px] leading-snug text-amber">
                      <div className="text-[9px] text-txt-dim">Contraintes présentes sur l'assiette — surface au sol (voir détail)</div>
                      {/* OUTIL-ASSEMBLAGE-FIX-8 (LOT 6) — on affiche la surface BRUTE (au sol) ET la surface
                          EFFECTIVEMENT retranchée de l'enveloppe constructible (contrainte ∩ enveloppe
                          post-recul) : « 935 m² dont ~41 m² retirés de l'assiette constructible ». */}
                      {(() => {
                        const rt = d.retranchements as Record<string, number>
                        const eff = (brut: number, e?: number) => (e != null && e < brut)
                          ? <span className="text-txt-dim"> — surface au sol, dont <b className="text-amber">~{fmt(e)} m²</b> retranchés de l'enveloppe constructible</span>
                          : <span className="text-txt-dim"> — surface au sol (effet déjà dans la capacité par zone)</span>
                        return (
                          <ul className="mt-0.5 flex flex-col gap-0.5">
                            {rt.hors_zone_m2 > 0 && <li>Hors zone constructible : {fmt(rt.hors_zone_m2)} m² <span className="text-txt-dim">— retranché du total</span></li>}
                            {rt.ppr_rouge_m2 > 0 && <li data-asm-retranche-ppr>Zone rouge du PPR : {fmt(rt.ppr_rouge_m2)} m²{eff(rt.ppr_rouge_m2, rt.ppr_rouge_effectif_m2)}</li>}
                            {rt.emplacement_reserve_m2 > 0 && <li data-asm-retranche-er>Emplacement réservé : {fmt(rt.emplacement_reserve_m2)} m²{eff(rt.emplacement_reserve_m2, rt.emplacement_reserve_effectif_m2)}</li>}
                            {rt.ebc_m2 > 0 && <li>Espace boisé classé : {fmt(rt.ebc_m2)} m²{eff(rt.ebc_m2, rt.ebc_effectif_m2)}</li>}
                          </ul>
                        )
                      })()}
                    </div>
                  )}
                  {/* OUTILS-P1-1 (pt 2) — TROIS LECTURES ancrées sur l'existant, au lieu d'empiler
                      « Reconstruction » SOUS « Bâti conservé » (qui se lisait comme une sous-ligne) :
                      • « Existant · N m² » — la surface de plancher déjà bâtie ;
                      • « Si conservé · aucun ajout estimé » (ou « +N m² estimés ») — le résiduel au-dessus ;
                      • « Après démolition · N m² estimés · ±Δ m² par rapport à l'existant » — l'ÉCART est
                        SIGNÉ, et ABSENT AVEC SA RAISON quand l'existant n'est pas mesuré. */}
                  <div data-asm-kpi="sdp" className="rounded-md bg-surface-3 px-2 py-1.5">
                    <div data-asm-sdp-existant className="text-[11px] leading-tight text-txt">
                      <span className="text-txt-dim">Existant · </span>
                      {d.sdp_existante_totale_m2 != null
                        ? <b className="tnum whitespace-nowrap">{fmt(d.sdp_existante_totale_m2)} m²</b>
                        : <span className="text-txt-dim">non mesuré</span>}
                      {/* OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 4) — existant PARTIEL : total sur une partie
                          seulement des parcelles (≥1 sans bâti mesuré) — distinct d'un zéro mesuré ; aucun
                          ajout précis n'en est déduit. */}
                      {d.existant_partiel && (
                        <span data-asm-existant-partiel className="ml-1 text-[10px] text-st-creuser">
                          (partiel — {d.existant_mesurees} parcelle{d.existant_mesurees > 1 ? 's' : ''} mesurée{d.existant_mesurees > 1 ? 's' : ''} sur {d.n})
                        </span>
                      )}
                    </div>
                    {/* MINI-CORRECTIONS-2 (pt 21) — plus de texte coloré hors charte (le vert/orange
                        signalaient à tort une opinion sur un simple CHIFFRE estimé) : le nombre est en
                        texte normal, « estimé » passe par le BADGE habituel (neutre). */}
                    <div data-asm-sdp-conserve className="mt-0.5 flex flex-wrap items-baseline gap-x-1 text-[11px] leading-tight text-txt">
                      {/* OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 4) — « Si conservé » dit ce qu'il mesure : le
                          plancher constructible EN GARDANT le bâti existant (capacité − existant). Quand
                          l'existant est PARTIEL, ce « + » n'est pas fiable (existant sous-estimé) → on le dit. */}
                      <span className="text-txt-dim" title="Plancher constructible en conservant le bâti existant (capacité − existant)">Si conservé · </span>
                      {d.existant_partiel
                        ? <span className="text-st-creuser">ajout non déterminé (existant partiel)</span>
                        : d.sdp_bati_conserve_m2 > 0
                        ? <><b className="tnum whitespace-nowrap text-txt-hi">+{fmt(d.sdp_bati_conserve_m2)} m²{d.sdp_conserve_estimation ? ' *' : ''}</b> <Badge ton="neutre">estimé</Badge></>
                        : <span className="text-txt-dim">aucun ajout estimé</span>}
                    </div>
                    {d.sdp_terrain_libere_m2 != null && (
                      /* MINI-CORRECTIONS-2 (pt 22) — plus de `whitespace-nowrap` sur l'écart : « par rapport
                         à l'existant » passe À LA LIGNE au lieu de déborder de la case. */
                      <div data-asm-sdp-libere className="mt-0.5 flex flex-wrap items-baseline gap-x-1 text-[11px] leading-snug text-txt">
                        <span className="text-txt-dim">Après démolition · </span>
                        <b className="tnum whitespace-nowrap text-txt-hi">{fmt(d.sdp_terrain_libere_m2)} m²</b> <Badge ton="neutre">estimé</Badge>
                        {/* MINI-CORRECTIONS-2 (pt 21-22, 2ᵉ passe) — plus de « · » en tête d'écart : quand la
                            ligne passe à la ligne, le point médian isolé était orphelin. L'espacement
                            vient du `gap-x-1` du conteneur flex. */}
                        {d.sdp_existante_totale_m2 != null
                          ? (() => {
                              const ecart = (d.sdp_terrain_libere_m2 as number) - (d.sdp_existante_totale_m2 as number)
                              return <span data-asm-sdp-ecart className="text-txt-dim">{ecart >= 0 ? '+' : '−'}{fmt(Math.abs(ecart))} m² par rapport à l'existant</span>
                            })()
                          : <span data-asm-sdp-ecart-absent className="text-txt-dim">écart non calculé (existant non mesuré)</span>}
                      </div>
                    )}
                  </div>
                  {/* IMPLANTATION-4 (LOT B) — la tuile « Logements » (fourchette cumulée de l'ancien
                      moteur) est RETIRÉE : le nombre de logements se lit dans l'Étude de faisabilité
                      (pont « Étude de faisabilité de cet assemblage » ci-dessous). */}
                  {/* RETOURS-25 (pt 1) — tuile « vs meilleure seule » RETIRÉE. */}
                </div>
                {/* OUTILS-LOT-4 (pt 6) — la note en astérisque ne s'affiche QUE si un astérisque est
                    réellement posé sur une ligne, c.-à-d. quand une SDP « bâti conservé » > 0 est montrée
                    (ligne « Si conservé · +N m² estimés * »). Si « aucun ajout estimé » (conservé = 0),
                    aucun astérisque n'est écrit → pas de note orpheline. */}
                {d.sdp_conserve_estimation && d.sdp_bati_conserve_m2 > 0 && (
                  <p data-asm-sdp-estimation className="text-[9px] leading-tight text-txt-dim">* SDP bâti conservé estimée — le bâti existant déduit repose sur une hypothèse de niveaux (comme la fiche) quand la mesure manque.</p>
                )}
                {/* RECETTE-OUTILS-1 (point 15) — le bloc rouge « Charge foncière cumulée (estimée) » ET le
                    paragraphe « Capacité et bilan calculés sur l'UNION… » (note_sdp) passent dans un
                    accordéon « Bilan » FERMÉ par défaut : l'écran d'arrivée ne montre que le descriptif
                    (surface, SDP cumulée, ×N, parcelles/interlocuteurs). */}
                {/* RETOURS-25 (pt 1) — Bilan réduit à L'ESSENTIEL : 4 lignes (charge foncière estimée · prix
                    de sortie · marché de la zone · parcelles chiffrables). Le texte d'explication (bilan à
                    rebours, hypothèses, CA, note d'union) part dans le « i » du titre. */}
                {/* RETOURS-27 (pt 7) — Bilan OUVERT par défaut. */}
                <details data-asm-bilan open className="group rounded-lg border border-line-2 bg-surface-2">
                  <summary className="flex cursor-pointer list-none items-center gap-1.5 px-3 py-2 text-[11px] font-medium text-txt-dim marker:hidden hover:text-mint">
                    <span aria-hidden className="inline-block w-3 text-mint transition-transform duration-quick group-open:rotate-90">▸</span> Bilan
                    <Tip garder tip={[
                      'Bilan À REBOURS, estimé — pas une valeur de marché. Il repose sur un prix de sortie estimé (écart médian mesuré ~27 % au backtest DVF) et des hypothèses de coût.',
                      d.ca?.central != null ? `Chiffre d'affaires (CA) cumulé ~${fmtEurCompact(d.ca.central)}.` : '',
                      d.note_sdp ?? '',
                    ].filter(Boolean).join(' ')}>
                      <span className="ml-0.5 cursor-help rounded-full border border-line-2 px-1 text-[8px] font-normal text-txt-dim">i</span>
                    </Tip>
                  </summary>
                  {/* RETOURS-26 (pt 1) — chaque ligne tient sur UNE ligne : libellé à gauche, valeur à
                      droite ; la précision (€/m², source DVF) passe EN DESSOUS (petite, alignée à droite)
                      au lieu d'allonger la valeur et de la faire passer à la ligne. */}
                  <div data-asm-bilan-corps className="flex flex-col gap-1.5 px-3 pb-2 text-[11px]">
                    {d.bilan_conditionnel && <p className="text-amber">Simulation financière incluant la surface à vérifier. Le montant dépend de la confirmation de son ouverture.</p>}
                    {d.charge_fonciere && (() => {
                      const c = d.charge_fonciere.central as number
                      const neg = c < 0
                      return (
                        <div data-asm-charge data-neg={neg ? '1' : '0'}>
                          <div className="flex items-baseline justify-between gap-2">
                            <span className="text-txt-dim">Charge foncière estimée</span>
                            {/* MINI-CORRECTIONS-2 (pt 21 suite) — plus de rouge/vert hors charte : la charge
                                foncière est en texte normal, le SIGNE (− / +) dit le négatif/positif. */}
                            <span className="font-medium text-txt-hi">{fmtEurCompact(c)}</span>
                          </div>
                          <div className="text-right text-[9px] leading-tight text-txt-dim">{fmt(d.charge_fonciere.par_m2_terrain)} €/m²</div>
                        </div>
                      )
                    })()}
                    {d.prix_sortie_eur_m2 != null && (
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-txt-dim">Prix de sortie</span>
                        <span data-asm-prix-sortie className="text-txt">{fmt(d.prix_sortie_eur_m2)} €/m²</span>
                      </div>
                    )}
                    {d.terrain_zone_eur_m2 != null && (
                      <div>
                        <div className="flex items-baseline justify-between gap-2">
                          {/* OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 5) — on NOMME la zone du repère (« marché de
                              la zone Uh ») et sa règle de choix ; ce repère de terrain nu n'entre PAS dans
                              la charge foncière (qui part du prix de SORTIE, ligne au-dessus). */}
                          {/* OUTIL-ASSEMBLAGE-FIX-6 (LOT 8) — la médiane porte sur TOUTE la famille U/AU de
                              la commune (toutes sous-zones confondues), pas la seule sous-zone AU3c : on nomme
                              « zones AU de {commune} » (le périmètre réel de la médiane). */}
                          <span className="text-txt-dim">Marché du terrain nu{d.terrain_zone_famille ? <> · zones <span className="font-mono text-txt">{String(d.terrain_zone_famille)}</span>{d.terrain_zone_commune ? ` de ${String(d.terrain_zone_commune)}` : ''}</> : (d.terrain_zone_zone ? <> · zone <span className="font-mono text-txt">{String(d.terrain_zone_zone)}</span></> : '')}</span>
                          <span className="text-txt">{fmt(d.terrain_zone_eur_m2)} €/m²</span>
                        </div>
                        <div className="text-right text-[9px] leading-tight text-txt-dim">
                          DVF · fiabilité {String(d.terrain_zone_fiabilite ?? '—')}{d.terrain_zone_n != null ? <> · {fmt(d.terrain_zone_n)} ventes</> : ''}{d.zones_mixtes ? ' · zone la plus représentée' : ''}
                        </div>
                      </div>
                    )}
                    {/* OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 5) — « Prix connu pour N parcelle sur M » RETIRÉ :
                        ce compteur valait 1 dès que l'union avait un CA (jamais un décompte de parcelles au
                        prix d'achat connu) — et son infobulle était fausse. Le bilan à rebours part du prix
                        de SORTIE de l'union (une assiette) ; sa réserve d'estimation est dans le « i » du
                        Bilan et la note « UNION ». On ne sert plus un chiffre qui ne mesure rien. */}
                  </div>
                </details>
              </>
            )}
          </div>

          {/* RETOURS-27 (pt 7) — le bouton « Étude de faisabilité de cet assemblage » est déplacé TOUT EN
              BAS, après la liste des parcelles (voir en pied du bloc). */}

          {/* B — approche propriétaire (privacy : PM nommée / particulier masqué) */}
          <div data-asm-proprio className={`rounded-lg border px-3 py-1.5 text-[11px] ${d.tous_personnes_morales ? 'border-mint/40 bg-mint/[0.06]' : 'border-line-2 bg-surface-2'}`}>
            {/* RETOURS-28/29 (Assemblage) — pluriel résolu sans « (s) » ; RETOURS-29 : « 0 personne morale »
                n'est PAS affiché (on ne montre la part PM que si > 0). */}
            {/* OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 6) — on compte les PERSONNES MORALES identifiées et on
                QUALIFIE les parcelles restantes (« sans personne morale identifiée »), jamais « N
                particuliers » : plusieurs parcelles peuvent appartenir au même propriétaire, aucun
                particulier n'est nommé. */}
            {d.tous_personnes_morales ? (
              <span className="text-mint">✓ Approche simplifiée — {d.n_personnes_morales} personne{d.n_personnes_morales > 1 ? 's' : ''} morale{d.n_personnes_morales > 1 ? 's' : ''} identifiée{d.n_personnes_morales > 1 ? 's' : ''} ; toutes les parcelles rattachées</span>
            ) : (
              <span className="text-txt-mut">
                {d.n_personnes_morales > 0 && <>{d.n_personnes_morales} personne{d.n_personnes_morales > 1 ? 's' : ''} morale{d.n_personnes_morales > 1 ? 's' : ''} identifiée{d.n_personnes_morales > 1 ? 's' : ''} · </>}
                <b className="text-txt">{(d.n_parcelles_sans_pm ?? d.n_particuliers)} parcelle{(d.n_parcelles_sans_pm ?? d.n_particuliers) > 1 ? 's' : ''} sans personne morale identifiée</b>
              </span>
            )}
            {/* RECETTE-4 — noms des personnes morales EN ENTIER (plusieurs lignes si besoin) : plus de troncature (break-words). */}
            {(d.proprietaires_pm as string[]).length > 0 && (
              <div className="mt-0.5 break-words text-txt-dim">PM : {(d.proprietaires_pm as string[]).join(' · ')}</div>
            )}
          </div>

          <div className="flex flex-col gap-1">
            {(d.items as Record<string, any>[]).map((i) => {
              const pr = i.proprio as Record<string, any>
              return (
              <div key={i.idu} className="rounded-lg border border-line-2 bg-surface-3 px-3 py-1.5 text-[11px]">
                {/* OUTILS-P1-1 LOT3c (pt 10) — la ligne par parcelle N'EST PLUS TRONQUÉE : `items-baseline`
                    + `min-w-0 break-words` → le détail passe à la ligne au lieu d'être coupé à droite. */}
                <div className="flex items-baseline gap-2">
                  <span className="shrink-0 font-mono text-txt-hi">{i.idu.slice(8)}</span>
                  {/* OUTILS-P1-1 (pt 2) — « surface · bâti conservé X m² · reconstruction Y m² ». Quand la
                      SDP du bâti conservé n'est pas estimée, on DIT « non estimé » plutôt que d'y recopier
                      la valeur de reconstruction (table rase) : la reconstruction n'est plus présentée SOUS
                      « bâti conservé ». */}
                  {/* OUTIL-ASSEMBLAGE-FIX-6 (LOT 7) — « reconstruction » dit « non calculée » quand la
                      parcelle n'a pas de capacité (fiche sans fourchette), au lieu d'un « 0 m² » muet qui
                      se lisait comme un calcul. */}
                  <span className="min-w-0 break-words text-txt-dim">{fmt(i.surface_m2)} m² · bâti conservé {i.sdp_residuelle_m2 != null ? `${fmt(i.sdp_residuelle_m2)} m²` : 'non estimé'} · reconstruction {i.capacite_absente || i.sdp_m2 == null ? 'non calculée' : `${fmt(i.sdp_m2)} m²`}</span>
                  {/* RECETTE-1 R8 — pastille de palier (scoring q_v14) retirée de l'Assemblage. */}
                </div>
                <div className="mt-0.5 flex items-center gap-2">
                  {/* PRIVACY : PM = dénomination + SIREN (public) ; particulier = jamais nommé */}
                  {/* OUTIL-ASSEMBLAGE-FIX-6 (LOT 8) — « sans personne morale identifiée » : on ne présente
                      pas l'absence d'identification comme un « propriétaire particulier » (aucun particulier
                      n'est nommé, et plusieurs parcelles peuvent avoir le même propriétaire). */}
                  <div className="min-w-0 flex-1 break-words text-[11px] text-txt-dim">
                    {pr.type === 'personne_morale'
                      ? <><span className="text-txt">{pr.denomination}</span>{pr.siren ? <span> · SIREN <Siren value={pr.siren} className="font-mono text-txt-dim" /></span> : null}</>
                      : <span className="italic">sans personne morale identifiée</span>}
                  </div>
                  {/* point 4 : plus de bouton courrier PAR parcelle — un seul geste en pied (pont Courrier). */}
                </div>
              </div>
            )})}
          </div>
          {/* RECETTE-1 (H5, Vic) — bouton « Préparer courrier propriétaire » RETIRÉ de l'Assemblage. */}
          {/* RETOURS-26 (pt 1) — phrase « Indivision : non détectable en open data… » retirée. */}
          {/* MINI-CORRECTIONS-2 (pt 23) — pont « Étude de faisabilité de cet assemblage → » RETIRÉ de
              l'Assemblage (demande Vic). L'Étude de faisabilité reste accessible par Docs. */}
        </>
      )}
    </div>
  )
}

/* ───────────── M17 — ZAN ───────────── */

// Étiquette Sourcé (observé, vert) / Estimé (dérivé, ambre) — la boussole d'honnêteté (comme DVF).
const SrcTag = ({ src }: { src: boolean }) => (
  <span className={`ml-1 rounded px-1 py-0.5 align-middle text-[8.5px] font-medium ${src ? 'bg-mint/10 text-mint' : 'bg-st-creuser/10 text-st-creuser'}`}>{src ? 'Sourcé' : 'Estimé'}</span>
)

/** Indicateur ZAN d'une commune : consommé (Sourcé) + budget/reste (Estimé) + caveat loi TRACE. */
function IndicateurCommune({ ind, caveat }: { ind: Record<string, any>; caveat: string }) {
  const dep = ind.depasse
  return (
    <div className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px]">
      <div className="flex items-center justify-between">
        <span className="font-medium text-txt">{ind.commune} — enveloppe ZAN (estimée)</span>
      </div>
      {/* audit-zan — le budget en POURCENTAGE d'abord (c'est lui qui parle) ; le caveat ESTIMÉ juste à
          côté (un « % restant » se lit trop vite comme un droit ferme), pas seulement en bas de bloc. */}
      {ind.pct_consomme != null && (
        <div className="mt-1.5 rounded-md bg-surface-3 px-2.5 py-1.5">
          <div className="flex items-baseline gap-1.5">
            <b className={`tnum text-[16px] ${dep ? 'text-st-ecartee' : 'text-st-creuser'}`}>{ind.pct_consomme} %</b>
            <span className="text-[10.5px] text-txt-mut">du budget consommé</span>
            <span className={`ml-auto tnum text-[11.5px] ${dep ? 'text-st-ecartee' : 'text-txt'}`}>{ind.pct_restant} % restant</span>
          </div>
          <p className="mt-0.5 text-[9px] leading-snug text-st-creuser">
            <b>Estimé</b> (budget = conso 2011-21 × 0,5, SAR non territorialisé) — <b>pas un droit à construire</b>.</p>
        </div>
      )}
      {/* les hectares restent à côté — la donnée source */}
      <div className="mt-1.5 grid grid-cols-2 gap-x-3 gap-y-0.5 text-txt-mut">
        <span>Consommé 2011-21 : <b className="text-txt">{ind.conso_2011_2021_ha}</b> ha<SrcTag src /></span>
        {ind.consommation_observee?.conso_2024_2025_m2 != null && (
          <div className="col-span-full text-txt" data-enaf-observe>
            <p>Consommation observée 2024–2025 · <b>{(ind.consommation_observee.conso_2024_2025_m2 / 10000).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} ha</b>
              {ind.consommation_observee.hab_2024_2025_m2 != null && <> dont {(ind.consommation_observee.hab_2024_2025_m2 / 10000).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} ha pour l’habitat</>}.
            </p>
            {ind.consommation_observee.conso_2021_2025_m2 != null && <p>Cumul 2021–2025 · {(ind.consommation_observee.conso_2021_2025_m2 / 10000).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} ha.</p>}
            {ind.consommation_observee.source_url && <a className="f-ref" href={ind.consommation_observee.source_url} target="_blank" rel="noreferrer">Données Cerema</a>}
          </div>
        )}
        <span>Consommé 2021-24 : <b className="text-txt">{ind.conso_2021_2024_ha}</b> ha<SrcTag src /></span>
        <span>Budget 2021-31 : <b className="tnum text-st-creuser">{ind.budget_2021_2031_ha}</b> ha<SrcTag src={false} /></span>
        <span>Reste (théorique) : <b className={`tnum ${dep ? 'text-st-ecartee' : 'text-st-creuser'}`}>{ind.reste_theorique_ha}</b> ha<SrcTag src={false} /></span>
      </div>
      {dep && <p className="mt-1 text-[10.5px] text-st-ecartee">▲ Rythme déjà « dépassé » sur la période estimée (reste négatif).</p>}
      <p className="mt-1 text-[10px] italic leading-snug text-st-creuser">{caveat}</p>
      <p className="mt-0.5 text-[9px] text-txt-dim">Observé : {ind.source} · {ind.millesime}</p>
    </div>
  )
}

// DORMANT — outil « Simulateur ZAN » retiré du produit le 21/08/2026 (plus câblé au menu : registry +
// ModulePanel COMPONENTS). Mesuré avant retrait : ses 3 briques étaient (1) une LISTE MORTE « parcelles
// alignées ZAN » (filtre ocs_ge weight>0, jamais >0 → 0 en permanence — un mensonge silencieux), (2) un
// SIGNAL PARCELLE déjà servi sur la fiche (doublon), (3) l'ENVELOPPE communale = même formule que la
// section « Rareté & ZAN » de l'outil Communes. L'enveloppe (dont le budget en %) vit désormais dans
// Communes. Composant conservé au dépôt (exporté, compilable) ; endpoints /moteurs/zan* vivants (lus par
// briques_pdf). Le retrait de l'outil suffit à ne plus AFFICHER ni la liste morte ni le doublon.
export function M17() {
  const q = useQuery({ queryKey: ['m17'], queryFn: motZan })
  const { setModuleMap, select, selectedIdu } = useApp()
  const d = q.data
  const [idu, setIdu] = useState(selectedIdu ?? '')
  useEffect(() => { if (selectedIdu) setIdu(selectedIdu) }, [selectedIdu])
  const sig = useQuery({ queryKey: ['zan-parc', idu], queryFn: () => zanParcelle(idu.trim()), enabled: idu.trim().length >= 10 })
  const s = sig.data
  useEffect(() => {
    const items = (d?.zan_compatibles ?? []) as Record<string, any>[]
    setModuleMap({ idus: items.map((i) => i.idu), extra: null })
    return () => setModuleMap({ idus: [], extra: null })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q.dataUpdatedAt])
  const sigColor = s?.signal === 'aligne' ? TOKENS.mint : s?.signal === 'contrainte' ? TOKENS.stEcartee : TOKENS.txtMut
  const sigLabel = s?.signal === 'aligne' ? 'Aligné ZAN' : s?.signal === 'contrainte' ? 'Sous contrainte ZAN' : 'À instruire'
  return (
    <>
      <Banner>{d?.bandeau ?? '…'}</Banner>
      {q.isLoading && <Squelette bloc className="py-8" />}

      {/* SIGNAL PAR PARCELLE (mène — robuste, sourcé, indépendant des quotas) */}
      <p className="label-caps">Signal ZAN par parcelle</p>
      {/* RECHERCHE-2 Lot 2 — la barre ZAN passe sur le MOTEUR UNIQUE (ParcelInput) : les 4 familles
          (propriétaire · adresse · IDU · référence courte) + le clic-carte, comme le reste de l'app. */}
      <ParcelInput dataAttr="zan-idu" placeholder="Propriétaire, adresse ou IDU"
        onPick={(i) => setIdu(i)} />
      {s && (
        <div data-zan-signal className="flex flex-col gap-1.5 rounded-lg border px-3 py-2" style={{ borderColor: `${sigColor}55` }}>
          <div className="flex items-center gap-2">
            <span className="rounded-full px-2 py-0.5 text-[11px] font-medium" style={{ background: `${sigColor}22`, color: sigColor }}>{sigLabel}</span>
            <span className="text-[10.5px] text-txt-dim">{s.commune}</span>
          </div>
          {(s.raisons as string[]).map((r, i) => (
            <div key={i} className="flex gap-1.5 text-[10.5px] text-txt-mut"><span style={{ color: sigColor }}>•</span><span>{r}<SrcTag src /></span></div>
          ))}
          {s.exemption_sru && (
            <div className="rounded border border-mint/40 bg-mint/[0.06] px-2 py-1 text-[10.5px] text-mint">★ {s.exemption_sru}<SrcTag src /></div>
          )}
        </div>
      )}
      {/* CONTEXTE COMMUNE : indicateur estimé + caveat */}
      {s?.indicateur && <IndicateurCommune ind={s.indicateur} caveat={s.caveat as string} />}

      {/* audit-zan #1 — les 24 communes (la donnée est complète : commune_conso_enaf = 24/24). Le
          « .slice(0, 8) » était un LIMIT d'affichage caché, comme celui du baromètre : retiré. Chaque
          ligne dit son % de budget CONSOMMÉ (Estimé), avec les ha (consommé / budget) à côté. */}
      <p className="label-caps mt-1">Budget ZAN par commune — les {((d?.indicateurs ?? []) as unknown[]).length}
        <span className="ml-1 normal-case text-txt-dim">(% consommé <span className="text-st-creuser">Estimé</span> · ha observés)</span></p>
      <div className="flex max-h-48 shrink-0 flex-col overflow-y-auto">
        {((d?.indicateurs ?? []) as Record<string, any>[]).map((c) => (
          <button key={c.commune} onClick={() => setIdu('')}
            className="flex items-center gap-2 border-b border-line py-1 text-left text-[11px]">
            <span className="min-w-0 flex-1 truncate text-txt">{c.commune}</span>
            <span className={`w-12 text-right font-mono tnum ${c.depasse ? 'text-st-ecartee' : 'text-st-creuser'}`}>{c.pct_consomme != null ? `${c.pct_consomme} %` : '—'}</span>
            <span className="w-[86px] text-right font-mono text-[10px] text-txt-dim">{c.conso_2021_2024_ha}/{c.budget_2021_2031_ha} ha</span>
          </button>
        ))}
      </div>
      <p className="text-[11px] text-txt-dim">{fmt((d?.zan_compatibles ?? []).length)} parcelles déjà artificialisées promues (surlignées) — <b className="text-mint">alignées ZAN</b></p>
      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
        {((d?.zan_compatibles ?? []) as Record<string, any>[]).slice(0, 60).map((i) => (
          <button key={i.idu} onClick={() => { setIdu(i.idu); select(i.idu) }}
            className="flex items-center gap-2 rounded-lg border border-line-2 bg-surface-3 px-3 py-1.5 text-left text-[11px] transition-colors duration-quick hover:border-mint/50">
            <span className="font-mono text-txt-hi">{i.idu.slice(8)}</span>
            <span className="text-txt-dim">{fmt(i.surface_m2)} m²</span>
            {/* RECETTE-1 R8 — pastille de palier (scoring q_v14) retirée du simulateur ZAN. */}
          </button>
        ))}
      </div>
    </>
  )
}

/* ───────────── M18 — BAROMÈTRE → onglet « Évolution » de Communes ─────────────
   L'outil autonome a disparu du menu ; ce composant est l'onglet « Évolution » du hub Communes.
   Trois séries (ancien bâti, terrain nu, permis) + tendance annuelle + neuf en référence + PDF. */

// une série trimestrielle : barres (volume) + médiane ; un trimestre PARTIEL est GRISÉ et dit
// « données partielles (délai DVF) » — jamais une barre courte muette (§1a véracité).
// RETOURS-12 O10 — ÉVOLUTION DU MARCHÉ en VRAI TABLEAU (une ligne par trimestre, en-tête collant),
// même grammaire que la comparaison des communes. Les 3 séries (ancien bâti · terrain nu · permis) sont
// fusionnées par trimestre ; les tendances /an et les notes restent en pied. Aucune donnée nouvelle.
function M18Tableau({ d }: { d: Record<string, any> }) {
  const ancien: Record<string, any>[] = d.dvf_trimestres ?? []
  const terr = Object.fromEntries((d.terrain_trimestres ?? []).map((r: any) => [r.trimestre, r]))
  const perm = Object.fromEntries((d.permis_trimestres ?? []).map((r: any) => [r.trimestre, r]))
  // union des trimestres (l'ancien porte l'axe de référence), tri chronologique.
  const tris = [...new Set([...ancien.map((r) => r.trimestre), ...Object.keys(terr), ...Object.keys(perm)])].sort()
  // OUTIL-COMMUNES-FIX-2 #5 — plus de drapeau « partiel » GLOBAL lu sur la seule série ancien : chaque
  // cellule porte LA marque de SA série (couverture de SA source), un trimestre incomplet est grisé
  // colonne par colonne.
  const ancByT = Object.fromEntries(ancien.map((r) => [r.trimestre, r]))
  const th = 'sticky top-0 z-10 bg-bg-3 px-2 py-1.5 text-right font-medium text-txt-dim first:text-left'
  return (
    <div className="flex min-h-0 flex-col">
      {/* DA-FIX-4 Lot 4 (DA-030) — plein écran (overlay 1240px) + 4 colonnes : aucune barre horizontale. */}
      <div>
        <table className="w-full border-collapse text-[11px]">
          <thead>
            <tr className="border-b border-line-2">
              <th scope="col" className={`thead-sticky ${th}`}>Trimestre</th>
              <th scope="col" className={`thead-sticky ${th}`}>Ancien €/m² <span className="text-txt-off">(n)</span></th>
              <th scope="col" className={`thead-sticky ${th}`}>Terrain €/m² <span className="text-txt-off">(n)</span></th>
              <th scope="col" className={`thead-sticky ${th}`}>Permis</th>
            </tr>
          </thead>
          <tbody>
            {tris.map((t) => {
              const a = ancByT[t] ?? {}; const tn = terr[t] ?? {}; const pe = perm[t] ?? {}
              const part = (r: any) => r?.partiel ? 'opacity-45' : ''
              const mark = (r: any) => r?.partiel ? <span className="text-st-creuser" title="trimestre incomplet (données non couvertes jusqu'à la fin du trimestre)"> ·part.</span> : null
              return (
                <tr key={t} className="border-b border-line">
                  <td className="px-2 py-1 font-mono text-txt-dim">{t}</td>
                  <td className={`px-2 py-1 text-right font-mono text-txt ${part(a)}`}><b className="text-txt-hi">{fmt(a.median_eur_m2_bati)}</b> <span className="text-txt-off">{a.mutations != null ? `(${fmt(a.mutations)})` : ''}</span>{mark(a)}</td>
                  <td className={`px-2 py-1 text-right font-mono text-txt ${part(tn)}`}><b className="text-txt-hi">{fmt(tn.median_eur_m2_terrain)}</b> <span className="text-txt-off">{tn.mutations != null ? `(${fmt(tn.mutations)})` : ''}</span>{mark(tn)}</td>
                  <td className={`px-2 py-1 text-right font-mono text-txt-hi ${part(pe)}`}>{fmt(pe.permis)}{mark(pe)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {/* RETOURS-15 B3 (P6) — la ligne de pied « Ancien bâti +N %/an · Terrain nu +N %/an ·
          Permis −N %/an » est RETIRÉE (demande Vic). On garde la méthode en note discrète. */}
      <div className="mt-1.5 flex flex-wrap items-center gap-1 text-[10px] text-txt-dim">
        Méthode
        <Tip garder tip="Ancien : médiane €/m² bâti, ventes strictes DVF (VEFA exclu). Terrain : médiane €/m² terrain nu (bâti=0). Permis : autorisés/trimestre (Sitadel). Volume (n) entre parenthèses."><span className="cursor-help rounded-full border border-line-2 px-1 text-[8px]">i</span></Tip>
      </div>
      {(ancien.some((r) => r.partiel) || Object.values(terr).some((r: any) => r?.partiel) || Object.values(perm).some((r: any) => r?.partiel)) && <p className="mt-0.5 text-[9.5px] text-st-creuser">· « part. » = trimestre INCOMPLET pour CETTE série (source non couverte jusqu'à la fin du trimestre) — cellule grisée, hors tendance.</p>}
      {/* RECETTE-OUTILS-1 (point 10) — encart « Ancien & terrain : DVF publié jusqu'au … » retiré. */}
    </div>
  )
}

export function M18() {
  // sélecteur de commune : '' = île entière (défaut, comportement historique).
  const [insee, setInsee] = useState('')
  // COMMUNE-124 Lot B2 — le sélecteur se source désormais sur `/communes` (INSEE CADASTRAL faisant
  // autorité, la MÊME clé que le comparateur), et NON plus sur CP_COMMUNES (codes POSTAUX). L'endpoint
  // baromètre résout le nom par `left(idu,5)=:insee` sur le cadastre : un CP (97440 Saint-André) n'y
  // matche jamais → le filtre commune devenait inerte et le back servait l'ÎLE ENTIÈRE sous le libellé
  // de la commune (constat : Saint-André montrait 2 738 €/m² île au lieu de 1 600, terrain vide).
  // Les 24 INSEE de `/communes` résolvent 24/24 (vérifié) → chaque commune sert enfin SES chiffres.
  const communes = useQuery({ queryKey: ['communes'], queryFn: getCommunes })
  const communesTriees = trierCommunes(communes.data ?? [], (c) => c.commune)
  const q = useQuery({ queryKey: ['m18', insee || 'ile'], queryFn: () => motBarometre(insee || null) })
  const d = q.data as Record<string, any> | undefined
  const nr = d?.neuf_reference as Record<string, any> | undefined
  // RECETTE-1 (H3, Vic) — l'en-tête dit le nombre de trimestres RÉELLEMENT affichés (union des 3 séries),
  // plus « 8 derniers trimestres » en dur (l'union en compte souvent 11 : DVF + permis en avance).
  const nbTri = d ? new Set([
    ...((d.dvf_trimestres ?? []) as any[]).map((r) => r.trimestre),
    ...((d.terrain_trimestres ?? []) as any[]).map((r) => r.trimestre),
    ...((d.permis_trimestres ?? []) as any[]).map((r) => r.trimestre),
  ]).size : 0
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
      {/* M141 Partie 1 — bouton « Rapport PDF » RETIRÉ (le baromètre ne sort plus en PDF, décision Vic).
          RETOURS-11F M13 — sélecteur de commune (île entière par défaut). */}
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-[10.5px] text-txt-mut">Périmètre</label>
        <Select value={insee} onChange={(e) => setInsee(e.target.value)}
          className="min-h-7 rounded border border-line-2 bg-bg-2 px-2 py-1 text-[11px] text-txt transition-colors duration-quick hover:border-mint/60">
          <option value="">Toute l'île</option>
          {communesTriees.map((c) => <option key={c.insee} value={c.insee}>{c.commune}</option>)}
        </Select>
        {/* RETOUCHES-1129 (n° 21) — une seule ligne : sources + nombre de trimestres affichés + lecture du « — »
            (le périmètre est déjà dit par la liste à gauche). */}
        <span className="text-[10px] text-txt-dim">DVF ancien bâti · DVF terrain nu · permis Sitadel{nbTri ? ` — ${nbTri} trimestres` : ''} · « — » = aucune vente ce trimestre.</span>
      </div>
      {/* COMMUNE-124 (RETOUCHES-1 lot B) — le back refuse désormais un code qui ne résout aucune commune
          (code postal, code hors 24) par un 400 explicite au lieu de servir l'île entière en silence.
          Le sélecteur ci-dessus n'émet que des INSEE valides ; ce message est le filet (partenaires API,
          régression) : on AFFICHE « commune inconnue » plutôt qu'un tableau vide muet. */}
      {q.isError && (
        <p className="text-[10.5px] text-st-ecartee">
          {(q.error as { detail?: string } | null)?.detail ?? 'Commune inconnue.'}
        </p>
      )}
      {nr && (nr.prix_m2_neuf != null ? (
        <p className="text-[10.5px] text-txt-dim">Neuf : <b className="text-txt">~{fmt(nr.prix_m2_neuf)} €/m²</b> (référence actuelle, sur {fmt(nr.n)} ventes)
          <Tip garder tip="La VEFA (neuf) est trop rare dans DVF (0-4 ventes/trimestre) pour une série trimestrielle honnête : on sert la référence VEFA ACTUELLE de la commune (ou le repli île), pas une fausse courbe. C'est un prix VEFA observé à l'acte, distinct du prix de sortie servi au bilan d'une parcelle."><span className="ml-1 cursor-help rounded-full border border-line-2 px-1 text-[8px] text-txt-dim">i</span></Tip>
        </p>
      ) : (
        // OUTILS-FIX-5 L5 — sous le seuil de fiabilité (même que la fiche/le tableau Communes), aucun
        // prix neuf fragile : « — » assumé, le n est dit. Fini le 1 304 €/m² sur 6 ventes ici seul.
        <p className="text-[10.5px] text-txt-dim">Neuf : <b className="text-txt">—</b> (VEFA trop rare : {fmt(nr.n)} vente{nr.n > 1 ? 's' : ''} &lt; seuil de {fmt(nr.seuil)} — même règle que la fiche et le tableau Communes)
        </p>
      ))}
      {/* RETOURS-12 O10 — les 3 séries (ancien · terrain · permis) fusionnées en UN VRAI TABLEAU,
          une ligne par trimestre, en-tête collant (.thead-sticky, T4) : « ça respire », même grammaire
          que la comparaison des communes. Les tendances /an restent en pied (légende). */}
      {d && <M18Tableau d={d} />}

      {/* RETOURS-14 S1 — le tableau du RADAR a QUITTÉ cet écran : deux sources confondues sous
          un même titre (Vic voyait la table Radar par commune en croyant lire l'évolution DVF).
          Il vit désormais dans SA modale nommée « Marché des annonces (Radar) — N biens
          collectés » (Communes › porte dédiée). */}
    </div>
  )
}


/* ───────────── M-U — MARCHÉ PAR COMMUNE (Agent Prix) ───────────── */

// RETOURS-11 T6 — dérivé du référentiel unique CP_COMMUNES, trié sans tenir compte de l'article.
const MU_COMMUNES = trierCommunes(CP_COMMUNES.map(([, nom]) => nom), (n) => n)

const MU_FIAB: Record<string, string> = { bonne: TOKENS.mint, moyenne: TOKENS.stCreuser,
  faible: TOKENS.txtMut, insuffisant: TOKENS.txtDim }

function MuSignal({ sig }: { sig: Record<string, any> | undefined }) {
  if (!sig?.disponible) return <p className="text-[10.5px] text-txt-dim">{CLIENT.marche.signalIndispo}</p>
  const col = sig.label === 'favorable' ? TOKENS.mint : sig.label === 'prudence' ? TOKENS.stEcartee : TOKENS.stCreuser
  return (
    <div data-marche-signal className="rounded-lg border px-3 py-2" style={{ borderColor: `${col}55` }}>
      <span className="rounded-full px-2 py-0.5 text-[11px] font-medium" style={{ background: `${col}22`, color: col }}>
        {CLIENT.marche.signal} : {sig.label}</span>
      {/* jamais un mot nu : les 2 composantes DVF/Sitadel sont toujours affichées */}
      {(sig.composantes as Record<string, any>[]).map((c, i) => (
        <div key={i} className="mt-1 flex gap-1.5 text-[10.5px] text-txt-mut">
          <span style={{ color: col }}>{c.sens}</span><span>{c.cle} — {c.valeur}</span></div>
      ))}
      <p className="mt-1 text-[9px] text-txt-dim">{sig.source}</p>
    </div>
  )
}

function MuLigne({ l }: { l: Record<string, any> }) {
  const label = CLIENT.marche.lignes[l.cle as keyof typeof CLIENT.marche.lignes] ?? l.cle
  return (
    <div className="border-b border-line py-1.5 text-[11px]">
      <div className="flex items-start gap-2">
        <span className="min-w-0 flex-1 text-txt">{label}</span>
        <span className={`shrink-0 text-right font-mono tnum ${l.calculable ? 'text-txt-hi' : 'text-txt-dim'}`}>
          {l.calculable ? muValeur(l) : CLIENT.marche.nonCalculable}
        </span>
      </div>
      <div className="mt-0.5 flex items-center gap-2 text-[9.5px] text-txt-dim">
        <span>{l.etiquette}</span>
        {l.date_amont && <span>· {l.date_amont}</span>}
        {!l.calculable && l.motif && <span className="text-st-ecartee">· {l.motif}</span>}
        <span className="ml-auto rounded px-1" style={{ color: MU_FIAB[l.fiabilite] ?? TOKENS.txtDim }}>{l.fiabilite}</span>
      </div>
    </div>
  )
}

function muValeur(l: Record<string, any>): string {
  const v = l.valeurs ?? {}
  switch (l.cle) {
    case 'prix_ancien_median': return `${fmt(v.median_eur_m2)} €/m² (q1 ${fmt(v.q1)}–q3 ${fmt(v.q3)}, n${v.n})`
    case 'prix_terrain_nu_par_zone': {
      const cell = (z: string) => v.par_zone?.[z]?.calculable ? `${fmt(v.par_zone[z].median_eur_m2)} €/m²` : '—'
      return `U ${cell('U')} · AU ${cell('AU')}`
    }
    case 'prix_sortie_neuf': return `${fmt(v.prix_eur_m2)} €/m²`
    case 'tendance_12m': return `${v.delta_pct > 0 ? '↑' : v.delta_pct < 0 ? '↓' : '→'} ${v.delta_pct}% (${v.sens})`
    case 'liquidite': return `${fmt(v.mutations_dernier_trim)} mut./trim (${v.delta_pct_an ?? '—'}% an)`
    case 'offre_engagee': return `${fmt(v.logements_12m)} lgt./12 m`
    case 'gisement_constructible': return `${fmt(v.sdp_residuelle_m2)} m² SDP`
    case 'pression_dpe': return `${v.pct_fg}% F/G (${v.fg}/${v.dpe_connus})`
    case 'loyer_median': return `${v.loyer_eur_m2} €/m²`
    default: return '—'
  }
}

// M137-Z — `communeProp` : quand l'outil Communes pilote la fiche, la commune vient de la table
// (sélecteur interne masqué, bannière masquée). Sans prop = ancien comportement autonome.
export function MarcheCommune({ communeProp }: { communeProp?: string } = {}) {
  const appCommune = useApp((s) => s.commune)
  const [commune, setCommune] = useState(communeProp ?? (appCommune && MU_COMMUNES.includes(appCommune) ? appCommune : 'Saint-Paul'))
  useEffect(() => {
    if (communeProp) setCommune(communeProp)
    else if (appCommune && MU_COMMUNES.includes(appCommune)) setCommune(appCommune)
  }, [communeProp, appCommune])
  const q = useQuery({ queryKey: ['mu-marche', commune], queryFn: () => motMarcheCommune(commune) })
  const d = q.data
  const groupes: [string, string][] = [['PRIX', 'Prix'], ['DYNAMIQUE', 'Dynamique'], ['OFFRE', 'Offre'], ['LOYER', 'Loyer']]
  return (
    <>
      {!communeProp && <Banner>{CLIENT.marche.banner}</Banner>}
      {!communeProp && (
      <Select data-marche-commune value={commune} onChange={(e) => setCommune(e.target.value)}
        wrapClassName="self-start"
        className="rounded-lg border border-line-2 bg-surface-3 px-2 py-1.5 text-[12px] text-txt focus:outline-none">
        {MU_COMMUNES.map((c) => <option key={c} value={c}>{c}</option>)}
      </Select>)}
      {q.isLoading && <Squelette bloc className="py-8" />}
      {d && <>
        {/* M137-Z : le signal est HISSÉ dans l'en-tête sticky de la fiche commune (Communes) — on ne le
            re-rend ici que dans l'usage AUTONOME (sans communeProp) pour ne pas le doublonner. */}
        {!communeProp && <MuSignal sig={d.market_signal} />}
        {/* Mandat COMMUNES (fix scroll) : embarqué dans la fiche (communeProp), on NE crée PAS de
            conteneur de défilement propre — la fiche a un scroll unique et ce div interne le bridait
            (flex-1 collapsé → contenu sous la ligne de flottaison inatteignable). Autonome = inchangé. */}
        <div className={communeProp ? 'flex flex-col' : 'flex min-h-0 flex-1 flex-col overflow-y-auto'}>
          {groupes.map(([g, titre]) => {
            const lignes = (d.lignes as Record<string, any>[]).filter((l) => l.groupe === g)
            if (!lignes.length) return null
            // data-anchor : cible des ancres du header sticky de la fiche (prix / dynamique / offre / loyer).
            return <div key={g} data-anchor={g.toLowerCase()}>
              <p className="label-caps mt-1">{titre}</p>
              {lignes.map((l) => <MuLigne key={l.cle} l={l} />)}
            </div>
          })}
        </div>
        <p className="text-[9.5px] italic text-txt-dim">{CLIENT.marche.note}</p>
      </>}
    </>
  )
}


/* ───────────── M19 — MATCHING TERRAIN ↔ PROMOTEUR ───────────── */


// M15 A3 — REFONTE. DÉMO/RÉEL nettement séparés (le client ne doit jamais douter du réel).
// Les cartes de PROFIL (démo) sont cliquables : un clic ALLUME les parcelles matchées sur la carte
// (un seul profil actif à la fois) ; cliquer une parcelle allumée ouvre sa fiche avec la RAISON du
// match en tête. L'outil démarre VIERGE — rien n'est hérité du filtre carte (RG1).
export function M19() {
  const profiles = useQuery({ queryKey: ['m19'], queryFn: getProfiles })
  const setModuleMap = useApp((s) => s.setModuleMap)
  const setModuleFiche = useApp((s) => s.setModuleFiche)
  const [activeId, setActiveId] = useState<number | null>(null)
  const [nom, setNom] = useState('')
  const [smin, setSmin] = useState('')
  const add = useMutation({ mutationFn: () => addProfile({ nom, surface_min: smin ? Number(smin) : null }),
    onSuccess: () => { setNom(''); setSmin(''); profiles.refetch() } })

  const list = (profiles.data ?? []) as Record<string, any>[]
  const active = list.find((p) => p.id === activeId) ?? null

  // parcelles matchées = les critères du profil (surface/SDP/commune) appliqués comme FILTRE via
  // /parcels (aucun nouveau back). Vierge tant qu'aucun profil n'est actif (RG1 : rien d'hérité).
  const matched = useQuery({
    queryKey: ['m19-matched', activeId],
    queryFn: () => getResults({ ...EMPTY_FILTERS,
      surfaceMin: active?.surface_min ?? null, surfaceMax: active?.surface_max ?? null,
      sdpMin: active?.sdp_min ?? null, communes: active?.commune ? [active.commune] : [] }, 400),
    enabled: activeId != null,
  })

  // ALLUMER les parcelles matchées + poser la RAISON du match sur chaque fiche (moduleFiche).
  useEffect(() => {
    if (activeId == null || !active) { setModuleMap({ idus: [], extra: null }); setModuleFiche({}); return }
    const items = (matched.data ?? []) as Record<string, any>[]
    setModuleMap({ idus: items.map((i) => i.idu as string), extra: null })
    const lines: [string, string][] = [
      ['Correspond au profil', String(active.nom)],
      ['Surface', `${fmt(active.surface_min ?? 0)}–${fmt(active.surface_max ?? 0)} m² ✓`],
    ]
    if (active.sdp_min) lines.push(['SDP restante', `≥ ${fmt(active.sdp_min)} m² ✓`])
    if (active.commune) lines.push(['Commune', `${active.commune} ✓`])
    const mf: Record<string, { module: string; lines: [string, string][] }> = {}
    for (const i of items) mf[i.idu as string] = { module: 'matching', lines }
    setModuleFiche(mf)
    return () => { setModuleMap({ idus: [], extra: null }); setModuleFiche({}) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [matched.dataUpdatedAt, activeId])

  const nMatch = (matched.data as Record<string, any>[] | undefined)?.length ?? 0

  return (
    <>
      <Banner>Deux blocs bien distincts. <b className="text-mint">Profils de démonstration</b>
        (des exemples, pour illustrer) et les <b className="text-mint">promoteurs réellement actifs</b>
        du secteur (donnée SITADEL). <b>Cliquez un profil</b> : les parcelles qui lui correspondent
        <b> s'allument sur la carte</b> — cliquez-en une pour ouvrir sa fiche avec la raison du match.</Banner>

      {/* ── DÉMO — profils cliquables (un seul actif à la fois) ── */}
      <div className="flex items-center gap-1.5">
        <p className="label-caps">Profils de recherche</p>
        <span className="rounded bg-mint/15 px-1.5 py-0.5 text-[8px] font-medium text-mint">DÉMO · EXEMPLES</span>
      </div>
      <div className="flex flex-col gap-1.5">
        {list.map((p) => {
          const on = p.id === activeId
          return (
            <button key={p.id} data-m19-profil aria-pressed={on}
              onClick={() => setActiveId(on ? null : p.id)}
              className={`rounded-lg border px-3 py-2 text-left text-[11px] transition-colors duration-quick ${
                on ? 'border-mint bg-mint/10' : 'border-line-2 bg-surface-3 hover:border-mint/50'}`}>
              <div className="flex items-center gap-2">
                <span className={`font-medium ${on ? 'text-mint' : 'text-txt'}`}>{on ? '● ' : ''}{p.nom}</span>
                <span className="ml-auto text-[9px] text-txt-dim">{on ? 'actif — voir la carte' : 'cliquer pour voir'}</span>
              </div>
              <div className="mt-0.5 text-[10.5px] text-txt-dim">
                {p.commune ?? 'toute commune'} · surface {fmt(p.surface_min)}–{fmt(p.surface_max)} m² · SDP ≥ {p.sdp_min ?? '—'}
              </div>
              {on && <div className="mt-1 text-[10.5px] text-mint">{matched.isFetching ? 'recherche des parcelles…' : `${fmt(nMatch)} parcelle(s) allumée(s) sur la carte — cliquez-en une`}</div>}
            </button>
          )
        })}
      </div>
      {/* ajout d'un profil de démo */}
      <div className="flex gap-1.5">
        <input value={nom} onChange={(e) => setNom(e.target.value)} placeholder="Nouveau profil…"
          className="min-w-0 flex-1 rounded border border-line-2 bg-surface-3 px-2 py-1 text-[11px] text-txt focus:outline-none" />
        <input value={smin} onChange={(e) => setSmin(e.target.value)} placeholder="surf. min" type="number"
          className="w-20 rounded border border-line-2 bg-surface-3 px-2 py-1 text-[11px] text-txt focus:outline-none" />
        <Bouton niveau="primaire" ton="vert" icone onClick={() => nom.trim() && add.mutate()} disabled={!nom.trim()} aria-label="Ajouter le profil">+</Bouton>
      </div>

      {/* ── RÉEL — promoteurs actifs SITADEL (commune du profil actif) ── */}
      <div className="mt-1 flex items-center gap-1.5">
        <p className="label-caps min-w-0 truncate">Promoteurs actifs du secteur</p>
        <span className="shrink-0 whitespace-nowrap rounded bg-mint/10 px-1.5 py-0.5 text-[8px] font-medium text-mint">RÉEL · SITADEL</span>
      </div>
      <PromoteursActifs commune={active?.commune ?? null} />
    </>
  )
}

// RÉEL — promoteurs SITADEL du secteur (pilotés par la commune du profil actif ; pas d'héritage carte).
function PromoteursActifs({ commune }: { commune: string | null }) {
  const actifs = useQuery({ queryKey: ['m19-actifs', commune], queryFn: () => promoteursActifs(commune!), enabled: !!commune })
  if (!commune) return <p className="text-[10.5px] text-txt-dim">Choisissez un profil ciblant une commune pour voir les promoteurs réellement actifs (SITADEL).</p>
  if (!actifs.data) return <Squelette lignes={4} />
  const promos = (actifs.data.promoteurs as Record<string, any>[]) ?? []
  return (
    <div data-m19-actifs className="flex max-h-48 flex-col gap-1 overflow-y-auto">
      <p className="text-[9.5px] leading-snug text-txt-dim">{actifs.data.source}</p>
      {promos.map((p, k) => (
        <div key={k} className="rounded-lg border border-mint/25 bg-mint/[0.04] px-3 py-1.5 text-[11px]">
          <div className="truncate text-txt">{p.nom}</div>
          <div className="text-[10.5px] text-txt-dim">SIREN <Siren value={p.siren} className="font-mono text-txt-dim" /> · <b className="text-txt-mut">{p.n_permis}</b> permis (5 ans){p.logements ? ` · ${p.logements} logements` : ''}</div>
        </div>
      ))}
      {promos.length === 0 && <EmptyState title="Aucun promoteur (personne morale) avec ≥ 2 permis récents ici." />}
    </div>
  )
}
