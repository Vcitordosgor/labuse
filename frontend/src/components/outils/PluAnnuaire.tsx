import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useState, type ReactNode } from 'react'
import { ApiError, pluAnnuaireSearch, pluAnnuaireCommunes, pluAnnuairePack, type PluCommune, type PluExtrait } from '../../lib/api'
import { fmtDateNum } from '../../lib/format'

// OUTIL-PLU-FIX-10 (LOT 5, point 7) — une couverture peut ne porter que le MOIS (« DOSSIER APPROUVE
// FEVRIER 2024 » à Saint-Denis, « juin 2024 » à Saint-Pierre) : on ne fabrique jamais un quantième. Un
// « YYYY-MM » est rendu « février 2024 » et DIT sans jour ; un « YYYY-MM-DD » garde la date complète.
const _MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']
function approbationLabel(d: string): { phrase: string; sansJour: boolean } {
  const m = /^(\d{4})-(\d{2})$/.exec(d)
  if (m) return { phrase: `en ${_MOIS[+m[2] - 1] ?? m[2]} ${m[1]}`, sansJour: true }
  return { phrase: `le ${fmtDateNum(d) ?? d}`, sansJour: false }
}
import { useApp } from '../../store/useApp'
import { Chargement, Squelette } from '../Loading'
import { ErrorState } from '../States'
import { Bouton } from '../ui/Bouton'
import { InfoI } from '../fiche/formes'

// RETOUCHES-1129 (F, n° 7) — l'état du document (procédure en cours, dates d'approbation / de modification /
// de mise en ligne, opposabilité SOUS RÉSERVE d'un acte postérieur) quitte le bloc de l'étape recherche
// pour un « i » : sur la pastille de la liste et dans l'en-tête de la commune. Rien n'est perdu ; le
// libellé interne du relevé (« relecteur », « contre-audit ») n'est pas montré au client.
const _cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)
const _interne = (t?: string) => !t || /relecteur|contre-audit/i.test(t)
function infoPlu(c: PluCommune | undefined): ReactNode | null {
  if (!c) return null
  const lignes: ReactNode[] = []
  if (c.procedure_active) {
    lignes.push(<span key="p"><b>{_cap(c.procedure_active)}</b>{c.procedure_date ? ` prescrite le ${fmtDateNum(c.procedure_date)}` : ''}, en cours. Le PLU actuel reste celui qui s’applique.</span>)
  }
  for (const [i, pr] of (c.procedures_inventaire ?? []).entries()) {
    if (pr.type === c.procedure_active) continue
    const precision = pr.date ? ` (délibération du ${fmtDateNum(pr.date)})` : !_interne(pr.source) ? ` (${pr.source})` : ''
    lignes.push(<span key={`i${i}`}><b>{_cap(pr.type)}</b>{precision} : signalée en cours, à confirmer en mairie.</span>)
  }
  // Dates DISTINCTES, qualifiées comme le règlement les écrit (OUTIL-PLU-FIX-1/FIX-15 : « en couverture »).
  const dates: string[] = []
  if (c.date_approbation) {
    const a = approbationLabel(c.date_approbation)
    dates.push(`Approbation indiquée en couverture ${a.phrase}${a.sansJour ? ' (jour non précisé)' : ''}`)
  }
  if (c.derniere_modification_couverture) dates.push(`Dernière modification en couverture le ${fmtDateNum(c.derniere_modification_couverture)}`)
  if (c.publication_gpu) dates.push(`mis en ligne au Géoportail le ${fmtDateNum(c.publication_gpu) ?? c.publication_gpu}`)
  if (dates.length) lignes.push(<span key="d">{dates.join(' · ')}.</span>)
  for (const [i, mo] of (c.modifications ?? []).entries()) {
    lignes.push(<span key={`m${i}`} className="text-amber">⚠ Opposabilité sous réserve de la {mo.type}{mo.date ? ` du ${fmtDateNum(mo.date) ?? mo.date}` : ''} : vérifiez en mairie l’état en vigueur.
      {mo.url && <> Source : <a href={mo.url} target="_blank" rel="noreferrer" className="underline">{mo.source}</a>.</>}</span>)
  }
  if (!lignes.length) return null
  return <span className="flex flex-col gap-1.5 text-left">{lignes}</span>
}

/** En-tête de la commune : ce que le client attend (approuvé / modifié), pas la date interne du dépôt. */
function datesPlu(c: PluCommune | undefined): string {
  if (!c) return ''
  if (c.date_approbation) {
    return `PLU approuvé ${approbationLabel(c.date_approbation).phrase}${c.derniere_modification_couverture ? ` · modifié le ${fmtDateNum(c.derniere_modification_couverture)}` : ''}`
  }
  return c.publication_gpu ? `texte mis en ligne le ${fmtDateNum(c.publication_gpu) ?? c.publication_gpu}` : ''
}

// M51 / M82 puis M137-P (fusion outil PLU) — ANNUAIRE PLU en DEUX ÉTAPES : (1) les 24 communes, on
// clique celle dont on veut le PLU ; (2) deux voies — le PLU INTÉGRAL (pack officiel GPU .zip, à
// télécharger : aucun PDF n'est stocké en base) OU la RECHERCHE verbatim dans le règlement. Les 3
// communes sans règlement servi (RNU / révision) sont CLIQUABLES et DISENT leur statut — jamais un
// bouton qui ne mène nulle part. Source Géoportail de l'Urbanisme.
const RAISON: Record<string, string> = {
  rnu: 'RNU — pas de règlement communal',
  revision: 'révision en cours — vérifier en mairie',
  non_ingere: 'non ingéré',
}

// RECETTE-OUTILS-2 (R4) — `onHub` RETIRÉ (plus de hub PLU : l'Annuaire est la seule voie).
// Historique — RECETTE-OUTILS-1 (T3 / point 1) : `onHub` ramenait à la page des 2 voies. Le retour
// interne devient UN SEUL « Retour » hiérarchique : dans une commune → les 24 communes ; sur la liste
// → le choix du chemin (onHub). Les anciens « ← Choix PLU » (wrapper Plu) + « ← Les 24 communes » fusionnent.
// RETOUCHES-1129 (n° 10) — les règles qu'on cherche le plus dans un règlement de PLU.
// RETOUCHES-1129 (C, n° 11) — message d'une recherche refusée : le motif servi par l'API quand il existe,
// sinon une phrase qui distingue « indisponible » (réponse en erreur) de « injoignable » (pas de réponse).
const messageRecherche = (e: unknown): string =>
  e instanceof ApiError
    ? (e.detail || 'Recherche momentanément indisponible — réessayez dans un instant.')
    : 'Le serveur ne répond pas — réessayez dans un instant.'

const EXEMPLES_PLU = ['hauteur', 'clôture', 'stationnement', 'emprise au sol', 'recul', 'espaces verts']

export function PluAnnuaire() {
  const LIMIT = 25
  const [q, setQ] = useState('')
  const [insee, setInsee] = useState('')                     // '' = les 24 communes ; sinon une commune
  const [zone, setZone] = useState('')                       // filtre zone (lien contextuel fiche → recherche)
  const [page, setPage] = useState(0)                        // OUTIL-PLU-FIX-1 (LOT 5) — page servie (offset)
  const [mode, setMode] = useState<'choix' | 'recherche'>('choix')   // étape 2 : voie choisie
  const pluPrefill = useApp((s) => s.pluPrefill)
  const setPluPrefill = useApp((s) => s.setPluPrefill)
  const communes = useQuery({ queryKey: ['plu-communes'], queryFn: pluAnnuaireCommunes })
  // OUTIL-PLU-FIX-1 (LOT 5) — la recherche pagine RÉELLEMENT par offset : mutate(offset).
  // RETOUCHES-1129 (n° 10) — le texte cherché est passé à la mutation (un exemple cliqué lance SA recherche
  // sans attendre la mise à jour de l'état du champ).
  const m = useMutation({ mutationFn: ({ off = 0, texte }: { off?: number; texte: string }) => pluAnnuaireSearch(texte, insee || undefined, zone || undefined, off) })
  const d = m.data
  const run = () => { if (q.trim().length >= 2) { setPage(0); m.mutate({ off: 0, texte: q.trim() }) } }
  const goPage = (p: number) => { setPage(p); m.mutate({ off: p * LIMIT, texte: q.trim() }) }
  const chercherExemple = (ex: string) => { setQ(ex); setPage(0); m.mutate({ off: 0, texte: ex }) }

  // Ouvert depuis une fiche / le Copilote (zone servie) : commune + zone pré-remplies → droit en RECHERCHE.
  useEffect(() => {
    if (pluPrefill) {
      setInsee(pluPrefill.insee)
      setZone(pluPrefill.zone ?? '')
      setMode('recherche')
      setPluPrefill(null)
    }
  }, [pluPrefill, setPluPrefill])

  const info = (code: string) => communes.data?.communes.find((c) => c.insee === code)
  const nomInsee = (code: string | null) => (code ? info(code)?.commune : null)
  const entrer = (code: string) => { setInsee(code); setQ(''); setZone(''); setMode('choix'); m.reset() }
  const communesVue = () => { setInsee(''); setZone(''); setQ(''); setMode('choix'); m.reset() }

  // RETOURS-23 (pt 1) — le « ← Retour » interne est retiré : dans une commune, le bouton UNIQUE du
  // haut ramène aux 24 communes (sinon au menu Outils). On enregistre ce recul tant qu'on est entré
  // dans une commune ; au niveau racine (les 24), le retour de l'en-tête ferme l'outil.
  const setOutilSousRetour = useApp((s) => s.setOutilSousRetour)
  useEffect(() => {
    setOutilSousRetour(insee ? communesVue : null)
    return () => setOutilSousRetour(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [insee, setOutilSousRetour])

  const cur = insee ? info(insee) : undefined
  const servable = cur?.statut === 'servable'

  return (
    <div data-plu-annuaire className="flex min-h-0 flex-1 flex-col gap-2 overflow-x-hidden overflow-y-auto">
      {/* RETOURS-23 (pt 1) — le « ← Retour » interne est retiré : le bouton unique de l'en-tête
          recule d'un niveau (commune → les 24 communes, via outilSousRetour ci-dessus). */}
      {/* ── ÉTAPE 1 — les 24 communes ─────────────────────────────────────────────── */}
      {!insee && (
        <>
          {/* CHASSE-APP-FIX-1 (pt 3) — squelette IMMÉDIAT pendant le chargement des 24 communes :
              avant, la liste était rendue sous `{communes.data && …}` seulement → zone BLANCHE tant que
              la réponse n'arrivait pas (constat chasse : PLU 37 s au 1er chargement, rien à l'écran). */}
          {communes.isLoading && <Squelette lignes={8} className="mt-1" label="Chargement des communes" />}
          {communes.data && (
            <div data-plu-biblio>
              {/* RETOURS-12 O4 — le bandeau lit désormais la SOURCE UNIQUE des procédures (veille_plu,
                  la même que « Vérif procédure » et la fiche) : `n_procedures` = procédures PLU EN COURS
                  (révision/élaboration prescrites, Sudocuh) — inclut Les Trois-Bassins, que l'ancien
                  compteur (disponibilité du règlement GPU) ratait. Le RNU (absence de PLU) et le règlement
                  non servi restent distincts. Plus jamais deux comptes qui se contredisent. */}
              {/* RETOURS-13 R22 — un PLU en révision RESTE EN VIGUEUR : le compteur dit les PLU
                  existants (24 − RNU), les procédures, et NOMME les trous de source (règlement en
                  vigueur mais non servi par le GPU) au lieu d'un « 21 disponibles » faux. */}
              {/* COCORICO-1 (pt 2) — le titre tient sur UNE seule ligne (nowrap + interlettrage réduit
                  pour qu'il entre dans le panneau sans débordement), son « i » soudé au dernier mot ;
                  16 px (mb-4) le séparent de la première commune. */}
              <p className="mb-4 px-0.5 whitespace-nowrap font-mono text-[9px] uppercase tracking-[.04em] text-txt-dim">
                {communes.data.n_plu_vigueur ?? communes.data.servables} PLU en vigueur ({communes.data.n_communes}{' '}
                {/* PDF-RETOUCHES-1 (n° 5) — le « i » ne passe plus seul à la ligne : il est soudé au dernier mot. */}
                <span data-plu-titre-fin className="whitespace-nowrap">communes{communes.data.n_rnu > 0 && <>, {communes.data.n_rnu} au RNU</>})
                {/* RETOUCHES-1129 (F, n° 13) — « pas de badge ≠ pas de procédure » : dans le « i ». */}
                <span className="normal-case tracking-normal"><InfoI aria="Ce que disent les badges" tip="Un badge signale une procédure connue de LABUSE (révision, modification). Sans badge, aucune procédure n’est connue — ce n’est pas une garantie : vérifiez en mairie." /></span></span>
                {/* RECETTE-1 R26 — « · N procédures en cours » RETIRÉ de ce bandeau (demande Vic). */}
              </p>
              {/* RETOURS-23 (pt 5) — bandeau « N PLU en révision … N règlements non servis … texte à
                  consulter en mairie » RETIRÉ (demande Vic) : l'état par commune reste porté par le
                  badge « révision » / « RNU » / « non servi » de chaque carte ci-dessous. */}
              {/* R21 — UNE COLONNE : le nom de commune est TOUJOURS entier (la grille à 2 colonnes
                  écrasait « Saint-André » en « S… » dès qu'un badge s'ajoutait). */}
              <div className="grid grid-cols-1 gap-1.5">
                {communes.data.communes.map((c) => {
                  const ok = c.statut === 'servable'
                  // RETOURS-14 S3 — MÊME fond, MÊME texte pour les 24 (un PLU en révision est en
                  // vigueur ; le RNU est cliquable — il mène au règlement national) : le BADGE
                  // porte l'information, la carte ne s'éteint pas.
                  return (
                    <button key={c.insee} data-plu-commune={c.insee} onClick={() => entrer(c.insee)}
                      className="hover-fill flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-line bg-surface-2 px-2.5 py-2 text-left">
                      {/* RETOURS-13 R21 — le NOM DE COMMUNE d'abord, toujours visible ; le badge dit
                          « révision », UN MOT, à droite, sur une ligne (le détail vit dans le title).
                          R23 — nowrap partout : jamais un badge sur deux lignes. */}
                      <span className="min-w-0 flex-1 text-[11.5px] font-medium text-txt">{c.commune}</span>
                      {/* UN SEUL badge, UN MOT (« révision »), à droite, sur une ligne — le détail
                          (prescription, règlement non servi) vit dans le title + la note ambre. */}
                      {/* OUTIL-PLU-FIX-10 (LOT 5, point 8) — le badge de la LISTE reflète la MÊME information
                          que le détail : une procédure connue (veille OU inventaire contre-audit) OU une
                          évolution postérieure non intégrée. Sinon Saint-Benoît / La Possession / Saint-Pierre
                          / Le Tampon portaient une procédure DANS le détail et AUCUN badge dans la liste. */}
                      {(() => {
                        const proc = c.procedure_active || c.procedures_inventaire?.[0]?.type
                        const evo = !proc && (c.modifications?.length ?? 0) > 0
                        return (
                      // COCORICO-1 (pt 4) — deux colonnes de largeur FIXE pour que, d'une ligne à l'autre
                      // (survol compris), tous les « i » partagent le même axe vertical et tous les badges
                      // le même : un emplacement « i » (w-4) puis un emplacement badge (w-20) aligné à droite,
                      // réservés même quand ils sont vides.
                      <span className="flex shrink-0 items-center gap-1 whitespace-nowrap">
                        <span className="flex w-4 shrink-0 justify-center">
                          {(proc || evo) && infoPlu(c) && <span data-plu-info={c.insee}><InfoI aria={`État du PLU de ${c.commune}`} tip={infoPlu(c)} /></span>}
                        </span>
                        <span className="flex w-20 shrink-0 justify-end">
                        {proc
                          ? <span data-plu-procedure={c.insee} title={proc} className="pastille-fixe whitespace-nowrap rounded bg-cp-amber/15 px-1 font-mono text-[8px] text-cp-amber">{proc.split(' ')[0]}</span>
                          : evo
                          ? <span data-plu-evolution={c.insee} title="évolution postérieure connue, non intégrée au lot GPU" className="pastille-fixe whitespace-nowrap rounded bg-cp-amber/15 px-1 font-mono text-[8px] text-cp-amber">évolution</span>
                          : !ok ? <span className="pastille-fixe whitespace-nowrap rounded px-1 font-mono text-[8px] text-cp-amber">
                              {c.statut === 'rnu' ? 'RNU' : 'non servi'}</span> : null}
                        </span>
                      </span>
                        ) })()}
                    </button>
                  )
                })}
              </div>
              {/* OUTIL-PLU-FIX-1 (LOT 1) — l'absence de badge ne vaut PAS « aucune procédure » : dit dans le
                  « i » du compteur ci-dessus (RETOUCHES-1129, F n° 13). */}
            </div>
          )}
        </>
      )}

      {/* fil « dans une commune » — le Retour unique est en tête du panneau (point 1) ; ici ne reste
          que le nom de la commune + le millésime/état. */}
      {insee && (
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-txt-mut">
          <b className="text-txt">{nomInsee(insee) ?? insee}</b>
          {servable
            ? <span data-plu-entete-dates className="text-[10px] text-txt-dim">{datesPlu(cur)}{infoPlu(cur) && <InfoI aria="État du PLU" tip={infoPlu(cur)} />}</span>
            : <span className="font-mono text-[9px] text-cp-amber">{RAISON[cur?.statut ?? ''] ?? ''}</span>}
        </div>
      )}

      {/* ── ÉTAPE 2 — commune SANS règlement servi : on DIT pourquoi (aucun bouton mort) ── */}
      {insee && !servable && (
        <div data-plu-indispo className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11.5px] text-txt-mut">
          <span className="mr-1">🕓</span>{cur?.message ?? 'Règlement non disponible pour cette commune.'}
          {/* OUTIL-PLU-FIX-1 (LOT 1) — commune en révision dont le PLU opposable existe (Saint-André 2019,
              Saint-Leu 2007) : on DIT qu'il fait foi et on pointe la mairie, jamais « aucun document ». */}
          {cur?.note_doc && <p className="mt-1 text-[10.5px] text-txt-dim">{cur.note_doc}</p>}
          {/* RETOURS-14 S3 — le RNU est une VRAIE règle : la carte mène à son texte. */}
          {cur?.statut === 'rnu' && (
            <p className="mt-1.5">
              <a data-plu-rnu-lien href="https://www.legifrance.gouv.fr/codes/section_lc/LEGITEXT000006074075/LEGISCTA000031720025/"
                target="_blank" rel="noreferrer" className="text-mint hover:underline">
                Lire le règlement national d'urbanisme (art. R111-1 s., Légifrance) ↗
              </a>
            </p>
          )}
          {/* RETOURS-15 U8 — une commune en RÉVISION propose quand même son PLU EN VIGUEUR
              (résolu en direct sur le GPU). GPU vide (cas mesuré : Saint-André, Saint-Leu) →
              on le DIT et on donne la mairie ; GPU injoignable → dit comme tel. */}
          {cur?.statut === 'revision' && <PackVigueur insee={insee} />}
        </div>
      )}

      {/* ── ÉTAPE 2 — commune SERVABLE, voie à choisir : PLU intégral / Rechercher ── */}
      {insee && servable && mode === 'choix' && (
        <div data-plu-choix className="flex flex-col gap-2">
          {/* OUTIL-PLU-FIX-2 (C6) — le lien « intégral » est résolu EN DIRECT sur le GPU (comme pour une
              commune en révision), pas gelé à l'ingestion : si le dépôt actif change, le lien suit. */}
          <PackIntegral insee={insee} fallback={cur?.source_url ?? undefined} />
          <button data-plu-rechercher onClick={() => setMode('recherche')}
            className="hover-fill flex flex-col gap-0.5 rounded-lg border border-line-2 bg-surface-2 px-3 py-2.5 text-left">
            <span className="text-[12.5px] font-medium text-txt">Rechercher dans le PLU →
              {/* RETOUCHES-1129 (F, n° 6) — le texte servi est celui d'un dépôt DATÉ au Géoportail : dit ici. */}
              <InfoI aria="D’où vient le texte" tip={`Texte publié au Géoportail de l’Urbanisme${cur?.publication_gpu ? `, mis en ligne le ${fmtDateNum(cur.publication_gpu) ?? cur.publication_gpu}` : ''}${cur?.idurba ? ` (dépôt ${cur.idurba})` : ''}. Une évolution plus récente de la commune peut ne pas y figurer : la mairie fait foi.`} /></span>
            {/* OUTIL-PLU-FIX-10 (LOT 5, point 8) — on ne promet plus « le verbatim opposable » : le texte
                servi est celui du LOT publié au Géoportail (daté), pas nécessairement l'état opposable du
                jour (une évolution communale postérieure peut ne pas y être intégrée — cf. doc-état). */}
            {/* RETOUCHES-1129 (n° 5) — sous-texte réécrit (ce qu'on y trouve) ; (F, n° 6) la date du dépôt
                est passée dans le « i » du titre. */}
            <span className="text-[10px] leading-snug text-txt-dim">Une règle précise (hauteur, clôture, stationnement…) : le texte exact de l’article, avec sa page et le lien vers le PDF.</span>
          </button>
        </div>
      )}

      {/* ── ÉTAPE 2 — RECHERCHE : la barre + le verbatim sourcé ── */}
      {insee && servable && mode === 'recherche' && (
        <>
          {/* FUSION MINI-CORRECTIONS-2 × OUTIL-PLU-FIX-1 — l'encadré VERBEUX de pt 14 (nom de fichier +
              « édition <millésime> » + « Indexé : N extraits ») est bien RETIRÉ (grief Vic : du bruit).
              Mais le contre-audit EXIGE à l'écran : l'IDENTIFIANT du dépôt actif (idurba), les dates
              DISTINCTES (approbation / édition / publication, format FR — fini le « édition 17/12/2025 »
              faux), les actes postérieurs, les procédures, et la PART INDEXÉE. On réintroduit donc un
              bloc ÉPURÉ, porteur de cette seule information utile — pas l'ancien encadré. */}
          {/* RETOUCHES-1129 (F, n° 7) — dépôt, dates, actes postérieurs, opposabilité sous réserve et procédures
              sont dans le « i » de l'en-tête (et de la pastille de la liste). Le bloc garde ce qui ne vit
              nulle part ailleurs : la part indexée, les pages en image, la note d'édition. */}
          {(cur?.pct_indexe != null || cur?.peu_structure || cur?.note_doc) && (
          <div data-plu-doc-etat className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[10px] leading-snug text-txt-dim">
            {/* LOT 3 — part INDEXÉE + pages en image : l'écran ne laisse plus croire qu'une commune
                sous-couverte « n'a pas la règle ». */}
            {cur?.pct_indexe != null && (
              <div className="mt-0.5">
                Indexé pour la recherche : ≈ {cur.pct_indexe} % des pages de texte
                {/* OUTIL-PLU-FIX-4 (critère 3) — part indexée À L'ARTICLE vs AU CHAPITRE, dite séparément. */}
                {cur.pct_article != null ? <> (dont ≈ {cur.pct_article} % à l’article{cur.pct_chapitre ? `, ${cur.pct_chapitre} % au chapitre` : ''})</> : null}
                {cur.pages_image ? <> · <b className="text-cp-amber">{cur.pages_image} page{cur.pages_image > 1 ? 's' : ''} en image</b> (non indexée{cur.pages_image > 1 ? 's' : ''})</> : null}
                {cur?.pagination_ambigue ? ' · pagination à vérifier' : ''}
                {cur.pct_indexe < 100 ? ' — le reste est dans le PDF intégral.' : '.'}
              </div>
            )}
            {/* OUTIL-PLU-FIX-4 (critère 3) — règlement peu structuré (scanné / en-têtes non détectés) :
                certains résultats sont servis AU CHAPITRE, pas à l'article. On le DIT à l'écran. */}
            {cur?.peu_structure && (
              <div className="mt-0.5 text-cp-amber">⚠ Règlement peu structuré : certains résultats sont donnés par chapitre (et non par article).</div>
            )}
            {/* OUTIL-PLU-FIX-2 (C7) — note d'édition (ex. La Possession : texte indexé déc. 2025, lien PDF
                juin 2026) servie aussi sur une commune SERVABLE, pas seulement en révision. */}
            {cur?.note_doc && <div className="mt-0.5 text-cp-amber">{cur.note_doc} {cur.pdf_url && <a href={cur.pdf_url} target="_blank" rel="noreferrer" className="underline">Règlement écrit ↗</a>}</div>}
          </div>
          )}
          <div className="flex flex-col gap-2 rounded-lg border border-line-2 bg-surface-2 p-3">
            {/* RETOURS-15 C1 (P1) — le bouton « ← Voies » est retiré de l'annuaire (demande Vic). */}
            <p className="text-[10.5px] leading-snug text-txt-mut">
              Cherchez dans le règlement de <b className="text-txt">{nomInsee(insee)}</b> — verbatim
              sourcé (article, page, lien), jamais un résumé.
              {/* RETOUCHES-1129 (F, n° 9) — le périmètre de la recherche (texte, pas plans/SUP/PPR) : dans le « i ». */}
              <InfoI aria="Ce que la recherche ne vérifie pas" tip="Recherche dans le texte du règlement de la commune. Elle ne vérifie pas, à la parcelle, les prescriptions graphiques, les servitudes d’utilité publique ni le PPR : à contrôler sur la fiche parcelle et au plan de zonage." />
            </p>
            {/* OUTIL-PLU-FIX-1 (LOT 6) — le périmètre de la recherche (TEXTE du règlement, pas les plans, SUP ni
                PPR de la parcelle) reste dit : dans le « i » de la phrase ci-dessus (RETOUCHES-1129, F n° 9). */}
            <div className="flex gap-2">
              {/* RETOURS-5 T6 — plus d'autoFocus (même correction que « Étudier un bien ») : bord neutre au repos. */}
              {/* RECETTE-1 (H1, Vic) — placeholder RACCOURCI : « dans <commune> » était redondant (la
                  phrase au-dessus le dit déjà) et se faisait COUPER dans le champ étroit sur les noms de
                  commune longs. Reste l'exemple seul, qui tient toujours. */}
              <input data-plu-q value={q} onChange={(e) => setQ(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') run() }}
                placeholder="ex. hauteur clôture / Ua"
                className="min-w-0 flex-1 rounded-md border border-line-2 bg-surface-3 px-2.5 py-1.5 text-[12px] text-txt focus:outline-none" />
              <Bouton niveau="secondaire" ton="vert" onClick={() => { if (!m.isPending) run() }} disabled={q.trim().length < 2}
                loading={m.isPending} loadingLabel="Recherche…" className="shrink-0 whitespace-nowrap">
                Chercher
              </Bouton>
            </div>
            {/* RETOUCHES-1129 (n° 10) — exemples cliquables (comme Scan patrimoine) : un clic lance la
                recherche sur ce mot, dans le règlement de la commune ouverte. Visibles tant qu'aucune
                recherche n'a été lancée. */}
            {!m.data && !m.isPending && !m.isError && (
              <div data-plu-exemples className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono text-[9.5px] uppercase tracking-[0.16em] text-txt-dim">Exemples</span>
                {EXEMPLES_PLU.map((ex) => (
                  <button key={ex} type="button" data-plu-exemple={ex} onClick={() => chercherExemple(ex)}
                    className="hover-fill rounded-md border border-line-2 bg-surface-3 px-2 py-0.5 text-[11px] text-txt">
                    {ex}
                  </button>
                ))}
              </div>
            )}
            {zone && (
              <div className="flex items-center gap-1.5 text-[10.5px] text-txt-mut">
                <span>Filtré sur la <span className="font-mono text-mint">zone {zone}</span> (depuis la fiche)</span>
                <button onClick={() => setZone('')} className="rounded bg-surface-3 px-1 text-txt-dim hover:text-txt">✕ retirer</button>
              </div>
            )}
            {/* OUTIL-PLU-FIX-6 (point 1) — renvoi de secteur : « AU3c : le règlement renvoie à U3c ». */}
            {d?.renvoi_note && (
              <div data-plu-renvoi className="text-[10.5px] text-cp-amber">↪ {d.renvoi_note}</div>
            )}
          </div>

          {/* RETOUCHES-1129 (C, n° 11) — l'écran dit la RAISON du refus (503 « service momentanément chargé »,
              serveur injoignable…) au lieu d'un « Erreur de recherche. » muet ; « Réessayer » relance la MÊME
              recherche (mêmes mot et page), même si le champ a été modifié entre-temps. */}
          {m.isError && (
            <ErrorState message={messageRecherche(m.error)} retry={() => { if (m.variables) m.mutate(m.variables) }} />
          )}

          {/* OUTIL-PLU-FIX-2 (M2) — le 🕓 bandeau de STATUT ne vaut que pour RNU / révision (retour
              anticipé sans n_total) ; un 0-résultat de recherche (n_total === 0) passe par le bloc
              « aucun extrait » ci-dessous, qui garde le lien « Ouvrir le règlement ». */}
          {d?.message && d.n_total == null && (
            <div className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11.5px] text-txt-mut">
              <span className="mr-1">🕓</span>{d.message}
            </div>
          )}

          {/* OUTIL-PLU-FIX-1 (LOT 5) — le bloc d'exceptions est rendu HORS du bloc « résultats » : il
              s'affiche MÊME sans extrait trouvé (un filtre de zone erroné ne masque plus l'exception),
              et il DIT sa provenance (calibrage LABUSE, pas le texte indexé). */}
          {d && d.n_total != null && d.exceptions_zone && d.exceptions_zone.length > 0 && (
            <div data-plu-exceptions className="rounded-lg border border-amber/40 bg-amber/10 px-3 py-2">
              <div className="mb-1 text-[11px] font-medium text-amber">
                Exception{d.exceptions_zone.length > 1 ? 's' : ''} au règlement — zone {zone}
              </div>
              <div className="flex flex-col gap-1.5">
                {d.exceptions_zone.map((e, i) => (
                  <div key={i} className="text-[11px] leading-snug text-txt">
                    <em>« {e.texte} »</em>
                    {(e.article || e.page_pdf != null) && (
                      <span className="text-txt-mut"> — {[e.article, e.page_pdf != null ? `p. ${e.page_pdf}` : null].filter(Boolean).join(' · ')}</span>
                    )}
                  </div>
                ))}
              </div>
              {d.exceptions_source && <div className="mt-1 text-[9.5px] text-txt-dim">{d.exceptions_source}</div>}
            </div>
          )}

          {/* OUTILS-P1-1 (pt 9) — recherche VIDE sur un document (partiellement) indexé : on le DIT
              honnêtement (« Aucun extrait trouvé dans les documents indexés ») et on offre d'ouvrir le
              règlement intégral — le reste du règlement, non indexé, peut contenir d'autres passages. */}
          {/* OUTIL-PLU-FIX-6 (point 5) — « Aucun extrait » ne s'affiche PLUS en même temps qu'une
              disposition commune : si le filtre de zone ne rend rien MAIS qu'une disposition commune
              s'applique (ex. « piscine » filtré sur UA à Saint-Denis), le bloc ci-dessous la montre. */}
          {d?.absence_article && (
            <div data-plu-absence-article className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2.5 text-[11px]">
              <p>{d.absence_article.texte}</p>
              <a className="text-mint underline" href={d.absence_article.url} target="_blank" rel="noreferrer">
                Règlement · {d.absence_article.page_fin === d.absence_article.page_debut
                  ? 'p. ' + d.absence_article.page_debut
                  : 'pp. ' + d.absence_article.page_debut + '–' + d.absence_article.page_fin}
              </a>
              {d.absence_article.complement && (
                <div className="mt-2">
                  <p>{d.absence_article.complement.texte}</p>
                  <a className="text-mint underline" href={d.absence_article.complement.url} target="_blank" rel="noreferrer">
                    Fiche du secteur · p. {d.absence_article.complement.page}
                  </a>
                </div>
              )}
            </div>
          )}
          {d && !d.absence_article && d.n_total != null && d.resultats.length === 0 &&
           (!d.dispositions_communes || d.dispositions_communes.length === 0) && (
            <div data-plu-aucun className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2.5 text-[11px] leading-snug text-txt-mut">
              <p>Aucun extrait trouvé dans les documents indexés{zone ? <> pour la zone <span className="font-mono text-mint">{zone}</span></> : null}.</p>
              <p className="mt-1 text-[10px] text-txt-dim">La recherche porte sur les articles indexés par LABUSE ; le règlement complet peut contenir d’autres passages.</p>
              {cur?.source_url && (
                <a data-plu-ouvrir-reglement href={cur.source_url} target="_blank" rel="noreferrer"
                  className="mt-1.5 inline-block text-[11px] font-medium text-mint hover:underline">Ouvrir le règlement ↗</a>
              )}
            </div>
          )}

          {d && d.n_total != null && d.resultats.length > 0 && (
            <div data-plu-results className="flex flex-col gap-2">
              <div className="text-[11px] text-txt-mut">
                {/* OUT-PLU-008 + LOT 5 — « X–Y sur M » : le décalage de page est DIT (jamais le compte
                    plafonné pris pour le total). */}
                {d.n_total != null && d.n_total > d.n
                  ? <>Extraits {page * LIMIT + 1}–{page * LIMIT + d.n} sur {d.n_total} — {nomInsee(insee)}</>
                  : <>{d.n} extrait{d.n > 1 ? 's' : ''} — {nomInsee(insee)}</>}
              </div>
              {/* O7(c) — chaque extrait : titre, aperçu, « Lire tout », sources (page PDF, lien PDF/zip). */}
              {d.resultats.map((r: PluExtrait, i: number) => (
                <PluExtraitCard key={i} r={r} premier={i === 0 && page === 0} />
              ))}
              {/* OUTIL-PLU-FIX-1 (LOT 5) — pagination : TOUS les résultats sont atteignables (offset réel). */}
              {d.n_total != null && d.n_total > LIMIT && (
                <div data-plu-pagination className="flex items-center justify-between gap-2 text-[11px]">
                  <button disabled={page === 0 || m.isPending} onClick={() => goPage(page - 1)}
                    className="rounded border border-line-2 px-2 py-1 text-txt-mut disabled:opacity-40 hover:text-txt">← Précédent</button>
                  <span className="text-txt-dim">page {page + 1} / {Math.ceil(d.n_total / LIMIT)}</span>
                  <button disabled={(page + 1) * LIMIT >= d.n_total || m.isPending} onClick={() => goPage(page + 1)}
                    className="rounded border border-line-2 px-2 py-1 text-txt-mut disabled:opacity-40 hover:text-txt">Suivant →</button>
                </div>
              )}
              {d.avis && <div className="text-[10px] text-txt-dim">{d.avis}</div>}
            </div>
          )}

          {/* OUTIL-PLU-FIX-3 (point 8) — les DISPOSITIONS COMMUNES (articles sans zone propre, communs à
              toutes les zones) sont présentées À PART, jamais mélangées aux articles de la zone filtrée. */}
          {d && d.n_total != null && d.dispositions_communes && d.dispositions_communes.length > 0 && (
            <div data-plu-communes className="flex flex-col gap-2">
              <div className="mt-1 text-[11px] font-medium text-txt-mut">
                Extraits sans zone propre — {d.dispositions_communes.length}
              </div>
              {d.dispositions_communes.map((r: PluExtrait, i: number) => (
                <PluExtraitCard key={`c${i}`} r={r} />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}

// RETOURS-23 (pt 6) — carte d'un extrait de règlement, maquette 8-plu-articles : numéro d'article en
// VERT mono, zone + commune en PUCES, TITRE en clair (lu côté back, remis en casse de phrase — jamais
// les majuscules recopiées du PDF), aperçu de TROIS lignes, « Lire tout ▾ » qui déplie DANS la carte,
// pied d'une ligne « Règlement du jj/mm/aaaa · p. N » + « PDF ↗ ». Le premier extrait porte un liseré
// vert (mis en avant). Plus de surlignage : le backend ne renvoie pas d'offset d'occurrence.
function numeroArticle(ref: string | null): string {
  if (!ref) return 'Article'
  const court = ref.replace(/^\s*(?:ARTICLE|Article|article)\s+/i, '').replace(/\s*[-–—]\s*$/, '').trim()
  return court || ref
}
function PluExtraitCard({ r, premier = false }: { r: PluExtrait; premier?: boolean }) {
  const [ouvert, setOuvert] = useState(false)
  const complet = r.texte_verbatim ?? ''
  const corps = r.corps && r.corps.trim() ? r.corps : complet
  const long = complet.trim().length > 180 || complet.length > corps.length + 8
  return (
    <div data-plu-carte className={`rounded-lg border bg-surface-2 px-3 py-2.5 ${premier ? 'border-mint/60' : 'border-line-2'}`}>
      {/* en-tête : numéro vert mono à gauche, puces zone/commune à droite */}
      <div className="flex items-start justify-between gap-2">
        <span className="shrink-0 font-mono text-[12px] font-medium text-mint">{numeroArticle(r.article_ref)}</span>
        <div className="flex flex-wrap items-center justify-end gap-1">
          {/* OUTIL-PLU-FIX-9 (point 4) — règle servie à l'identique sous plusieurs zones : on liste TOUTES
              les zones concernées (un seul extrait), sinon la zone unique. */}
          {r.zones_concernees && r.zones_concernees.length > 1
            ? <span className="rounded border border-line-2 bg-surface-3 px-1.5 py-0.5 text-[9.5px] text-txt-mut">zones {r.zones_concernees.join(', ')}</span>
            : r.zone && <span className="rounded border border-line-2 bg-surface-3 px-1.5 py-0.5 text-[9.5px] text-txt-mut">zone {r.zone}</span>}
          {/* OUTIL-PLU-FIX-10 (LOT 3) — bassin de vie (livret) de l'extrait, quand le règlement en a. */}
          {r.livret && <span className="rounded border border-line-2 bg-surface-3 px-1.5 py-0.5 text-[9.5px] text-txt-mut">{r.livret}</span>}
          <span className="rounded border border-line-2 bg-surface-3 px-1.5 py-0.5 text-[9.5px] text-txt-mut">{r.commune}</span>
        </div>
      </div>
      {/* OUTIL-PLU-FIX-10 (LOT 3) — même règle rééditée dans d'autres bassins de vie : on les cite tous
          (nom du livret + page) pour que le lecteur retrouve le livret de son terrain. */}
      {r.mention_rattachement && <p data-plu-rattachement className="mt-1 text-[10px] text-txt-mut">{r.mention_rattachement}</p>}
      {r.livrets && r.livrets.length > 1 && (
        <div className="mt-1 text-[10px] text-txt-mut">Aussi dans · {r.livrets.map((l, i) => {
          const page = l.page_pdf ?? l.page_debut
          const label = `${l.livret ?? 'Livret'}${page ? ` (p. ${page})` : ''}`
          return <span key={`${l.livret}-${page}`}>{i > 0 && ' · '}{r.pdf_url && page
            ? <a data-plu-livret href={`${r.pdf_url}#page=${page}`} target="_blank" rel="noreferrer" className="text-mint underline">{label}</a>
            : label}</span>
        })}</div>
      )}
      {/* OUTIL-PLU-FIX-13 — extrait d'un DOSSIER de modification collé au PDF (pas un article du règlement
          de base) : on l'étiquette comme tel et on dit que le texte est restitué tel que publié (le document
          source a des espaces parasites). */}
      {r.dossier && (
        <div data-plu-dossier className="mt-1 rounded border border-cp-amber/40 bg-cp-amber/10 px-1.5 py-0.5 text-[9.5px] leading-snug text-cp-amber">
          {r.dossier} — texte restitué tel que publié : espaces parasites dans le document source.
        </div>
      )}
      {/* OUTIL-PLU-FIX-13 — article du règlement de base visé par une modification POSTÉRIEURE non intégrée. */}
      {r.modif_note && (
        <div data-plu-modif className="mt-1 text-[10px] leading-snug text-cp-amber">⚠ {r.modif_note}</div>
      )}
      {/* titre « en clair », deux lignes au plus */}
      {r.titre && <p className="mt-1 line-clamp-2 text-[12px] font-medium leading-snug text-txt-hi">{r.titre}</p>}
      {/* aperçu 3 lignes (corps, sans le titre) ; déplié → verbatim complet */}
      <p className={`mt-1 whitespace-pre-wrap break-words text-[11px] leading-snug text-txt ${ouvert ? '' : 'line-clamp-3'}`}>
        {ouvert ? complet : corps}
      </p>
      {r.renvoi_article && (
        <a className="mt-1 block text-[11px] text-mint underline" href={r.renvoi_article.url} target="_blank" rel="noreferrer">
          Barème de stationnement · article {r.renvoi_article.article} · p. {r.renvoi_article.page}
        </a>
      )}
      {r.explication && (
        <details className="mt-1 text-[11px] text-txt-mut">
          <summary>Explication non opposable · p. {r.explication.page_pdf}</summary>
          <p className="whitespace-pre-line">{r.explication.texte}</p>
        </details>
      )}
      {r.doute && (
        <span className="mt-1 inline-block rounded bg-st-ecartee/15 px-1 text-[9.5px] text-st-ecartee">doute — vérifier au PDF</span>
      )}
      {/* pied une ligne : règlement daté + PAGE DU MOT (+ étendue de l'article) · Lire tout ▾ · PDF ↗ */}
      <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 border-t border-line/60 pt-1.5 text-[10px] text-txt-dim">
        {/* OUTIL-PLU-FIX-3 — p. = page où le mot apparaît ; « article p. X-Y » quand l'article court
            sur plusieurs pages. « Lire tout » montre l'article ENTIER (exceptions comprises). */}
        {/* OUTIL-PLU-FIX-4 (point 1) — p. = TOUTES les pages où le mot apparaît (pluriels compris) ;
            « article p. X-Y » = étendue de l'article. Le lien ouvre la 1re page du mot. */}
        {/* CORRECTION-6.A (A5) — la date de l'idurba est celle de l'APPROBATION (pas un « dépôt » GPU). */}
        <span className="text-txt-mut">Règlement{r.millesime_lot ? ` · approbation de la dernière évolution : ${fmtDateNum(r.millesime_lot)}` : ''} · p. {r.pages_match && r.pages_match.length > 1 ? r.pages_match.join(', ') : r.page_pdf}{r.page_debut != null && r.page_fin != null && r.page_fin !== r.page_debut ? ` (article p. ${r.page_debut}-${r.page_fin})` : ''}</span>
        {long && (
          <button data-plu-lire onClick={() => setOuvert((o) => !o)} className="text-mint hover:underline">
            {ouvert ? 'Réduire ▲' : 'Lire l’article entier ▾'}
          </button>
        )}
        {/* OUTIL-PLU-FIX-1 (LOT 2) — un lien « PDF » ouvre un PDF (règlement écrit direct, + ancre
            #page) ; à défaut on dit clairement que c'est le pack .zip. Plus de « PDF ↗ » qui ouvrait un zip. */}
        {r.pdf_url
          ? <a href={`${r.pdf_url}#page=${r.page_pdf}`} target="_blank" rel="noreferrer" className="text-mint hover:underline">règlement PDF ↗ (p. {r.page_pdf})</a>
          : <a href={r.source_url} target="_blank" rel="noreferrer" className="text-txt-mut hover:underline">pack PLU (.zip) ↗</a>}
        {r.pagination_note && <span className="text-st-creuser">⚠ {r.pagination_note}</span>}
      </div>
    </div>
  )
}

// OUTIL-PLU-FIX-2 (C6) — bouton « PLU intégral (.zip) » d'une commune SERVABLE, résolu EN DIRECT sur le
// GPU (comme PackVigueur) : plus de lien gelé à l'ingestion. On garde le lien stocké en REPLI (GPU
// injoignable) et on ALERTE si le dépôt actif du GPU a dérivé depuis l'ingestion (idurba différent).
function PackIntegral({ insee, fallback }: { insee: string; fallback?: string }) {
  const pack = useQuery({ queryKey: ['plu-pack', insee], queryFn: () => pluAnnuairePack(insee), staleTime: 300_000 })
  const p = pack.data
  const live = p?.disponible && p.url ? p.url : undefined
  const href = live ?? fallback ?? '#'
  return (
    <a data-plu-integral href={href} target="_blank" rel="noreferrer"
      className="hover-fill flex flex-col gap-0.5 rounded-lg border border-line-2 bg-mint/[0.05] px-3 py-2.5">
      <span className="text-[12.5px] font-medium text-mint">Télécharger le PLU intégral (.zip) ↓</span>
      <span className="text-[10px] leading-snug text-txt-dim">
        {/* RETOUCHES-1129 (n° 5) — sous-texte réécrit : ce que contient le dossier, d'où il vient. Le nom
            de fichier interne (« contient 97404_reglement_….pdf ») est retiré.
            COCORICO-1 (pt 3) — mention « Lien vérifié à l'instant. » retirée (demande Vic). */}
        Le dossier complet tel que publié au Géoportail de l’Urbanisme : règlement écrit, plans de zonage et annexes.
        {!live && pack.isLoading ? <> <Chargement variant="inline" label="Vérification du lien…" /></> : ''}
      </span>
    </a>
  )
}

// RETOURS-15 U8 — le PLU EN VIGUEUR d'une commune en révision, résolu EN DIRECT sur le GPU.
// Trois issues DISTINCTES, jamais confondues : trouvé (lien .zip + millésime + mention « reste
// applicable ») · GPU vide (dit, mairie servie — source K2) · GPU injoignable (dit comme tel).
function PackVigueur({ insee }: { insee: string }) {
  const pack = useQuery({ queryKey: ['plu-pack', insee], queryFn: () => pluAnnuairePack(insee), staleTime: 300_000 })
  if (pack.isLoading) return <Squelette lignes={2} className="mt-1.5" />
  const p = pack.data
  if (!p) return <ErrorState message="Vérification GPU impossible — réessayez." retry={() => pack.refetch()} />
  if (p.disponible && p.url) {
    return (
      <div className="mt-2">
        <a data-plu-pack-vigueur href={p.url} target="_blank" rel="noreferrer"
          className="hover-fill flex flex-col gap-0.5 rounded-lg border border-line-2 bg-mint/[0.05] px-3 py-2.5">
          <span className="text-[12px] font-medium text-mint">Télécharger le PLU en vigueur (.zip) ↓</span>
          <span className="text-[10px] leading-snug text-txt-dim">
            Pack officiel Géoportail de l'Urbanisme{p.millesime ? ` — lot du ${p.millesime}` : ''}{p.idurba ? ` (${p.idurba})` : ''}
          </span>
        </a>
        <p className="mt-1 text-[10px] leading-snug text-txt-dim">
          Révision en cours — ce document reste applicable jusqu'à l'approbation du nouveau.
        </p>
      </div>
    )
  }
  return (
    <div data-plu-pack-absent className="mt-2 text-[10.5px] leading-snug">
      <p className={p.erreur === 'gpu_injoignable' ? 'text-st-creuser' : 'text-txt-mut'}>{p.message}</p>
      {p.mairie && !p.erreur && (
        <p className="mt-1 text-txt-dim">
          {p.mairie.nom}{p.mairie.telephone ? ` · ${p.mairie.telephone}` : ''}{p.mairie.email ? ` · ${p.mairie.email}` : ''}
          {p.mairie.site_officiel && (
            <> · <a href={p.mairie.site_officiel} target="_blank" rel="noreferrer" className="text-mint hover:underline">site officiel ↗</a></>
          )}
        </p>
      )}
    </div>
  )
}
