import { useContraintesParcelle, type Alerte } from '../../lib/contraintesParcelle'
/** BLOC B · Partie 2 — les outils O sans écran (verdict Vic sur maquettes docs/mockups/).
 *  Chaque module vit dans le shell violet du registre ; tokens seulement, wording boussole
 *  (Sourcé/Estimé, « non couvert » dit — jamais un faux RAS). */
import { useQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { lireJson, messageChargement } from '../../lib/api'
import { useApp } from '../../store/useApp'
import { EntreeParcelle, type SourceParcelle } from './EntreeParcelle'   // RECETTE-1 F2
import { Squelette } from '../Loading'
import { EmptyState, ErrorState, ParcelleIntrouvable } from '../States'
import { estParcelleIntrouvable, messageParcelleIntrouvable } from '../../lib/parcelleIntrouvable'
import { Tip } from '../Tip'
import { Retour } from '../ui/Retour'   // DA-FIX-5 P6 — retour unique (haut gauche)
import { fmtDateNum } from '../../lib/format'   // COCORICO-1 pt 12 — dates de document au format FR

// COCORICO-1 (pt 12, décision du 02/12 ; reprise pt 4) — les DATES DE MISE À JOUR des données ne
// s'affichent pas dans l'app ; seules les dates de documents officiels restent. On retire du texte
// servi les mentions de fraîcheur « état … (aléas) DEAL … au <date> » et « dernière pièce connue de
// LABUSE au <date> » SANS toucher aux dates de documents (« porter à connaissance du … », « approuvé
// le … », « délibération du … », millésimes). La 1re règle est élargie (reprise pt 4) pour attraper
// les variantes « état et aléas DEAL au … » / « état des aléas DEAL au … » : un segment commençant par
// « état », contenant « DEAL » puis « au » (jamais un libellé de document, qui ne commence pas par
// « état … DEAL … au »).
function sansDatesMaj(texte: string | null | undefined): string {
  return (texte ?? '')
    .replace(/\s*[—·-]?\s*état[^.·—]*?\bDEAL\b[^.·—]*?\bau\b[^.·—]*/i, '')
    .replace(/\s*[—·-]?\s*dernière pièce connue de LABUSE au[^.·—]*/i, '')
    .replace(/\s*[—·-]\s*$/, '')
    .trim()
}

function Banner({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line-2 bg-mint/[0.05] px-3 py-2 text-[10.5px] leading-relaxed text-txt-mut">
      {children}
    </div>
  )
}

/* ───────────── O5 — SERVITUDES INVISIBLES (S46) ───────────── */

function documentsHttp(urls: string[] = []) {
  return urls.filter(url => /^https?:\/\//i.test(url))
}

export function O5Servitudes() {
  const { selectedIdu, select, focusParcelle, setModuleMap, setMobilePanelOpen } = useApp()
  const [idu, setIdu] = useState(selectedIdu ?? '')
  // RECETTE-1 (F2) — quelle entrée a désigné la parcelle (grise l'autre). INVARIANT : 'carte' seulement
  // quand la parcelle vient de selectedIdu. (Le wrapper Risques remonte O5 à chaque selectedIdu → F1 inhérent.)
  const [source, setSource] = useState<SourceParcelle>(selectedIdu ? 'carte' : null)
  useEffect(() => {
    if (selectedIdu && selectedIdu !== idu) { setIdu(selectedIdu); if (source == null) setSource('carte') }
    else if (selectedIdu == null && source === 'carte') { setIdu(''); setSource(null) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIdu])
  // RECETTE-1 (F3) — Réinitialiser : vide l'analyse + la surbrillance + rend les deux entrées.
  const resetAll = () => { if (selectedIdu) select(null); setIdu(''); setSource(null) }
  // PIEGES-RISQUES-1 pt2 — la saisie (adresse/IDU/réf courte) doit AMENER SUR la parcelle : zoom +
  // surbrillance de son contour, sans ouvrir la fiche (ça fermerait l'outil). Même geste que Permis
  // (PERMIS-CHECK-2) : `select(null)` AVANT `focusParcelle` — la carte cible `selectedIdu ?? focusIdu`,
  // une sélection périmée masquerait sinon le focus posé par la barre.
  const allerA = (id: string) => { select(null); focusParcelle(id); setIdu(id) }
  const q = useContraintesParcelle(idu)
  const d = q.data
  useEffect(() => () => setModuleMap({ idus: [], extra: null }), [idu, setModuleMap])
  const communes = useQuery({
    queryKey: ['contours-communes-risques'],
    enabled: !!d?.procedure_plu,
    queryFn: async (): Promise<GeoJSON.FeatureCollection> => {
      const response = await fetch(import.meta.env.BASE_URL + 'communes974.geojson')
      if (!response.ok) throw new Error('Contour communal indisponible')
      return response.json()
    },
  })
  const communeZone = communes.data?.features?.find(f => f.properties?.code === idu.slice(0, 5))
  function voirZone(geometries: GeoJSON.Geometry[]) {
    const features = geometries.flatMap(g => g.type === 'GeometryCollection' ? g.geometries : [g])
      .map(geometry => ({ type: 'Feature', geometry, properties: { kind: 'alerte-risque' } }))
    setModuleMap({ idus: [idu], extra: { type: 'FeatureCollection', features }, fit: true })
    setMobilePanelOpen(false)
  }
  const actionStyle = 'text-[11px] font-medium text-mint underline underline-offset-2'
  function effet(a: Alerte) {
    // COCORICO-1 (pt 12) — on retire les mentions de mise à jour des données du couple source · date
    // (« état et aléas DEAL au … », « dernière pièce connue de LABUSE au … ») ; les dates de documents
    // officiels (porter à connaissance, approbation, délibération) sont conservées.
    const src = sansDatesMaj(a.source)
    const dte = sansDatesMaj(a.date)
    // COCORICO-1 (pt 12) — « sur 100 % de la parcelle » déjà dit dans l'effet → la ligne « Toute la
    // parcelle » ferait doublon : on ne la montre pas dans ce cas.
    const dit100 = /100\s*%\s*de la parcelle/i.test(a.effet)
    return <div key={a.effet} className="mt-1">
      <p className="text-[11px] leading-snug text-txt">{a.effet}</p>
      <p className="text-[9.5px] text-txt-dim">{src}{src && dte ? ' · ' : ''}{dte}</p>
      <div className="flex flex-wrap gap-x-3">
        {/* RETOUCHES-1129 (D n° 51) — zone sur toute la parcelle (≥ 95 %) : le bouton ne ferait que rallumer la
            parcelle (préemption 18 fois sur 19) → on l'écrit. Sinon le bouton montre le morceau touché.
            COCORICO-1 (pt 12) — mais pas « Toute la parcelle » si l'effet dit déjà « sur 100 % de la parcelle ». */}
        {!!a.geometries?.length && ((a.part_parcelle_pct ?? 0) >= 95
          ? (dit100 ? null : <span data-toute-parcelle className="text-[11px] text-txt-dim">Toute la parcelle</span>)
          : <button className={actionStyle} onClick={() => voirZone(a.geometries!)}>Voir la zone sur la carte</button>)}
        {a.portee === 'parcelle' && <button className={actionStyle} onClick={() => {
          setModuleMap({ idus: [idu], extra: null }); focusParcelle(idu); setMobilePanelOpen(false)
        }}>Voir la parcelle (emprise AU indisponible)</button>}
        {documentsHttp(a.reglements).map((url, i, urls) => <a className={actionStyle} key={url} href={url} target="_blank" rel="noopener noreferrer">
          Ouvrir le règlement{urls.length > 1 && ' ' + (i + 1)}
        </a>)}
      </div>
    </div>
  }

  return (
    <>
      {/* RETOURS-25 (pt 2) — phrase d'intro « Ce qui peut bloquer un projet… » retirée. */}
      {/* RECETTE-1 (F2) — EntreeParcelle : adresse/IDU (→ allerA : zoom + contour SANS ouvrir la fiche)
          OU clic carte (capté par l'effet selectedIdu : il analyse ET ouvre la fiche). */}
      <EntreeParcelle source={source} picked={idu || null} onChanger={resetAll}
        onPick={(i, src) => { setSource(src); allerA(i) }} />
      {q.isLoading && <Squelette lignes={4} />}
      {/* CORRECTION-4 — référence absente du cadastre : pas une panne (pas de « Réessayer »). */}
      {q.isError && (estParcelleIntrouvable(q.error)
        ? <ParcelleIntrouvable className="py-6" message={messageParcelleIntrouvable(q.error)} idu={idu} />
        : <ErrorState className="py-6" message="Servitudes indisponibles." retry={() => q.refetch()} />)}
      {d && (
        <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto">
          {/* RECETTE-2 (D7) — regroupement par CATÉGORIE : deux voies classées (ex. « Classement sonore
              des voies » catégories 2 et 4) ne font plus DEUX cartes identiques mais UNE, qui liste ses
              effets (« catégorie 2 · catégorie 4 »). Dédoublonne aussi les effets strictement identiques. */}
          {(() => {
            // TESTS-PUSH-1 (décision Vic 02/12/2026) — LE compteur est celui de la fiche et du Dossier
            // (servitudes.pieges_risques : risques naturels, installations classées, servitudes qui limitent
            // la construction ; ni préemption ni clause sociale). Une catégorie est « comptée » si l'un de
            // ses effets est un élément compté ; les autres (et la procédure PLU) restent listées sous
            // « À savoir aussi » — aucune information ne disparaît.
            const elements = d.pieges_risques?.elements ?? []
            const estCompte = (a: Alerte) => elements.some(e => !!e.libelle && a.effet.startsWith(e.libelle))
            const groupes = d.groupes.filter(g => g.some(estCompte))
            const aSavoir = d.groupes.filter(g => !g.some(estCompte))
            const carte = ([s, ...autres]: Alerte[]) => {
                const inconnu = s.statut === 'a_verifier'
                const rouge = s.redhibitoire && !inconnu
                const entier = s.statut === 'rouge_total' || (!s.statut && s.effet.includes('entièrement INCONSTRUCTIBLE'))
                return <div key={s.categorie} className={`rounded-lg border px-3 py-2 shadow-elev-1 ${rouge ? 'border-red-500/50 bg-red-500/10' : 'border-st-creuser/40 bg-surface-3'}`}>
                  <div className="flex flex-wrap items-baseline gap-1.5">
                    <b className="text-[11.5px] text-txt-hi">{s.categorie}</b>
                    <span className="rounded-full border border-current px-1.5 text-[9px]">
                      {rouge ? (entier ? 'Inconstructible' : 'Inconstructible (partie rouge)') :
                        inconnu ? 'Classement PPR à vérifier' : 'sourcé'}
                    </span>
                  </div>
                  {effet(s)}
                  {autres.length > 0 && <details data-o5-detail className="mt-1">
                    <summary className="cursor-pointer text-[10px] text-mint">Détail · {autres.length} autre{autres.length > 1 && 's'}</summary>
                    {autres.map(effet)}
                  </details>}
                </div>
            }
            return (<>
              {/* OUTILS-REFONTE-1 (9a) — compteur « N contrainte(s) relevée(s) sur la parcelle ». */}
              <div className="flex flex-wrap items-baseline gap-x-1.5 gap-y-1 rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px]">
                {(() => { const nc = d.pieges_risques?.n ?? 0; return (<>
                <span data-pieges-compteur className="num-key text-base text-mint">{nc}</span>
                <span className="text-txt-mut">contrainte{nc > 1 ? 's relevées' : ' relevée'} sur la parcelle</span></>) })()}
              </div>
              {/* Décision C6-D3 (30/11/2026) — information NEUTRE (mixité sociale du Port, article du règlement) :
                  carte grise, hors compteur, sans badge d'alerte. */}
              {(d.informations ?? []).map(i => (
                <div key={i.texte} data-o5-information className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2">
                  <p className="text-[11px] leading-snug text-txt">{i.texte}</p>
                  {i.article && <p className="mt-0.5 text-[9.5px] text-txt-dim">Règlement du PLU, {i.article}{i.page ? ` (p. ${i.page})` : ''}</p>}
                </div>
              ))}
              {/* OUTILS-REFONTE-1 (9a) — une carte par contrainte : titre · badge · une phrase · source.
                  RETOURS-27 (pt 2) — liseré JAUNE FIN tout autour (plus de bord gauche épais) ; rouge si rédhibitoire. */}
              {groupes.map(carte)}
              {(aSavoir.length > 0 || !!d.procedure_plu) && (
                <p data-o5-a-savoir className="label-caps mt-1 text-[9.5px] text-txt-mut">À savoir aussi</p>
              )}
              {/* RETOURS-27 (pt 2) — PROCÉDURE PLU EN COURS (donnée de l'outil PLU) : carte dédiée ; ce point
                  a quitté « Non couvert » (le back le retire quand une procédure est servie). */}
              {d.procedure_plu && (
                <div data-o5-procedure className="rounded-lg border border-st-creuser/40 bg-surface-3 px-3 py-2 shadow-elev-1">
                  <div className="flex flex-wrap items-baseline gap-1.5">
                    <b className="text-[11.5px] text-txt-hi">Procédure PLU en cours</b>
                    <span className="rounded-full border border-st-creuser/40 bg-st-creuser/10 px-1.5 text-[8.5px] font-medium text-st-creuser">radar PLU</span>
                  </div>
                  <p className="mt-1 text-[11px] leading-snug text-txt">{d.procedure_plu.libelle}{d.procedure_plu.stade ? ` — ${d.procedure_plu.stade}` : ''}. Le document d'urbanisme peut évoluer — voir l'outil PLU.</p>
                  {/* COCORICO-1 (pt 12) — on retire la date de mise à jour « dernière pièce connue de
                      LABUSE au … » de la source, et la date de procédure s'écrit au format FR (16/12/2021). */}
                  <p className="mt-0.5 text-[9.5px] text-txt-dim">{sansDatesMaj(d.procedure_plu.source) || 'radar PLU (Sudocuh)'}{d.procedure_plu.date ? ` · ${fmtDateNum(d.procedure_plu.date) ?? d.procedure_plu.date}` : ''}</p>
                  {communeZone && <button className={actionStyle} onClick={() => voirZone([communeZone.geometry])}>Voir la commune sur la carte</button>}
                  {communes.isError && <button className={actionStyle} onClick={() => communes.refetch()}>Recharger le contour communal</button>}
                  {documentsHttp([d.procedure_plu.source_url ?? '']).map(url => <a key={url} className={actionStyle + ' ml-3'} href={url} target="_blank" rel="noopener noreferrer">Ouvrir la source de la procédure</a>)}
                </div>
              )}
              {aSavoir.map(carte)}
            </>)
          })()}
          {/* OUTILS-P0-1 (#2) — « AUCUNE INTERSECTION DÉTECTÉE » : familles interrogées DONT la source
              couvre de façon démontrée la zone de la parcelle (couche ingérée pour la commune) et qui
              n'ont rien remonté. N'affiche plus « vérifié » sans preuve : les familles non démontrées
              couvertes passent dans « Couverture inconnue » ci-dessous, les lectures échouées dans
              « Lecture indisponible ». Les listes sont servies par le back (point de vérité unique). */}
          {/* MINI-CORRECTIONS-2 (pt 27) — l'encart « Aucune intersection détectée » et ses puces sont
              RETIRÉS de l'écran (on sait déjà que ces familles ont été contrôlées sans résultat
              puisqu'elles ne figurent pas dans les risques) : la liste part dans le « i » du bas,
              avec le « Non couvert » (pt 26). */}
          {/* OUTILS-P0-1 (#2) — « COUVERTURE INCONNUE » : familles muettes dont on ne peut PAS démontrer
              que la source couvre cette zone (zone blanche / couche non ingérée sur cette commune). */}
          {(d.couverture_inconnue?.length ?? 0) > 0 && (
            <div data-o5-couverture-inconnue className="flex flex-col gap-1.5">
              {/* RETOUCHES-1129 (F, n° 49) — « l'absence d'alerte ne vaut pas absence réelle ; le certificat
                  d'urbanisme fait foi » : dans le « i » du titre (plus une phrase sous les puces). */}
              <p className="label-caps text-[9.5px] text-amber">Couverture inconnue
                <Tip garder tip="LABUSE n’a pas cette couche pour cette commune : l’absence d’alerte ne vaut pas absence réelle. Le certificat d’urbanisme fait foi.">
                  <span role="button" tabIndex={0} aria-label="Ce que veut dire couverture inconnue" className="ml-1 cursor-help rounded-full border border-line-2 px-1 text-[8px] normal-case tracking-normal text-txt-dim">i</span>
                </Tip></p>
              <div className="flex flex-wrap gap-1.5">
                {(d.couverture_inconnue ?? []).map((f) => (
                  <span key={f} className="rounded-full border border-amber/30 bg-amber/5 px-2.5 py-0.5 text-[10.5px] text-txt-mut">{f}</span>
                ))}
              </div>
            </div>
          )}
          {/* OUTILS-P0-1 (#2) — « LECTURE INDISPONIBLE » : la lecture de la famille a échoué (ex. radar
              PLU en panne) — JAMAIS présentée « rien à signaler ». */}
          {(d.lecture_indisponible?.length ?? 0) > 0 && (
            <div data-o5-lecture-indisponible className="flex flex-col gap-1.5">
              <p className="label-caps text-[9.5px] text-st-creuser">Lecture indisponible</p>
              <div className="flex flex-wrap gap-1.5">
                {(d.lecture_indisponible ?? []).map((f) => (
                  <span key={f} className="rounded-full border border-st-creuser/40 bg-st-creuser/10 px-2.5 py-0.5 text-[10.5px] text-st-creuser">{f}</span>
                ))}
              </div>
            </div>
          )}
          {/* PROD-URGENT-1206 — « DONNÉE INDISPONIBLE » : couche vide en base (jamais « hors périmètre »). */}
          {(d.donnee_indisponible?.length ?? 0) > 0 && (
            <div data-o5-donnee-indisponible className="flex flex-col gap-1.5">
              <p className="label-caps text-[9.5px] text-st-creuser">Donnée indisponible</p>
              <div className="flex flex-wrap gap-1.5">
                {(d.donnee_indisponible ?? []).map((f) => (
                  <span key={f} className="rounded-full border border-st-creuser/40 bg-st-creuser/10 px-2.5 py-0.5 text-[10.5px] text-st-creuser">{f}</span>
                ))}
              </div>
            </div>
          )}
          {d.servitudes.length === 0 && (d.verifie?.length ?? 0) === 0
            && (d.couverture_inconnue?.length ?? 0) === 0 && (d.lecture_indisponible?.length ?? 0) === 0
            && (d.donnee_indisponible?.length ?? 0) === 0 && (
            <EmptyState title="Aucune servitude détectée dans les couches ingérées à cette parcelle." />
          )}
          {/* MINI-CORRECTIONS-2 (pt 26 + pt 27) — le TEXTE « Non couvert : oléoducs… certificat
              d'urbanisme fait foi » est RETIRÉ de l'écran et, avec la LISTE des familles contrôlées
              sans résultat (ex-encart « Aucune intersection détectée »), passe dans UN SEUL « i » au
              survol. À l'écran il ne reste qu'une mention discrète + le « i ». */}
          <p data-o5-non-couvert className="mt-auto flex items-center gap-1 pt-1 text-[10px] leading-snug text-txt-dim">
            <span>Couverture des contrôles</span>
            <Tip garder side="top" tip={
              <div className="flex flex-col gap-1.5 text-left">
                {(d.verifie?.length ?? 0) > 0 && <span>Couches présentes dans la commune, sans intersection détectée sur la parcelle : {(d.verifie ?? []).join(' · ')}.</span>}
                {/* RETOUCHES-1129 (D n° 50) — UN SEUL « Non couvert » : la liste servie par l'API (réécrite sans
                    jargon), plus le doublon écrit en dur ici. */}
                {(d.non_couvert?.length ?? 0) > 0
                  ? <span>Non couvert : {d.non_couvert.join(' · ')}.</span>
                  : <span>Non couvert : servitudes non publiées au Géoportail de l'urbanisme. Le certificat d'urbanisme fait foi.</span>}
              </div>
            }>
              <span role="button" tabIndex={0} aria-label="Détail de la couverture des contrôles et du non couvert"
                className="inline-flex h-[13px] w-[13px] items-center justify-center rounded-full border border-line-2 text-[8px] font-bold leading-none text-txt-dim hover:border-mint hover:text-mint">i</span>
            </Tip>
          </p>
        </div>
      )}
      {/* RECETTE-2 (T1) — l'invite « Saisissez un IDU … ou cliquez une parcelle » est RETIRÉE : doublon de
          l'invite d'EntreeParcelle ci-dessus (une seule mention, celle de la case de saisie). */}
    </>
  )
}

/* ───────────── O6 — COMPARATEUR DE COMMUNES (S47) ───────────── */

type Comparateur = {
  communes: Record<string, string | number | boolean | null>[]
  indicateurs: Record<string, { libelle: string; direction: string; poids: number; source: string; nature: string }>
  methode: string; avertissement: string
}
// communes-tableau — UN SEUL tableau, toutes les colonnes visibles d'un coup (rendu en GRAND, overlay
// plein écran), chacune triable par clic sur son en-tête. Plus de composite ni de pondérations.
//  • `head` = intitulé LISIBLE (fini « Vélo »/« SRU » cryptiques : le mandat COMMUNES renomme).
//  • `title`/`tip` = « i » d'en-tête (les deux prix DOIVENT se distinguer : ancien ≠ neuf).
//  • `best` = sens de la « meilleure » valeur, mis en VERT pour guider l'œil — seulement là où « mieux »
//    est NON ambigu pour l'investisseur : plus de foncier (max) et instruction plus rapide (min). Les
//    prix et le déficit SRU restent neutres (pas de faux signal « bon/mauvais »).
// PERMIS : la donnée servie est un CUMUL SUR 5 ANS (comparateur.py : INTERVAL '5 years'), PAS un
// glissant 12 mois — la maquette disait « Permis 12 m », c'était illustratif et faux. On étiquette vrai.
const O6_COLS: { k: string; head: string; title: string; tip?: string; best?: 'max' | 'min' }[] = [
  // RETOURS-15 B2 (P4) — la colonne « Parcelles à potentiel » (stock) est RETIRÉE : c'est le
  // classement LABUSE, hors périmètre de ce comparateur (décision Vic).
  // OUTIL-PERMIS-FIX-5 puis FIX-8 — la colonne « Instruction (mois) » (vélocité) est RETIRÉE : le délai
  // d'instruction n'a jamais été mesuré (dépôt connu à l'année → +4 mois de gonflement médian).
  // « On ne montre pas un délai faux » (Vic). FIX-8 (LOT 3) : l'axe SORT AUSSI du score composite
  // (poids renormalisés sur les 5 axes restants) — plus aucune trace du délai, ni colonne ni classement.
  { k: 'permis', head: 'Permis (5 ans)',
    // RETOUCHES-1129 (D n° 19) — le compte n'est pas que des permis de construire : on le DIT. Décision Vic du
    // 30/11 : les permis ANNULÉS sortent du compte (règle de l'outil Permis, permis_classe.annule_sql).
    title: 'Dynamisme permis — autorisations SITADEL cumulées sur 5 ans glissants : permis de construire, mais aussi permis d’aménager, de démolir et déclarations préalables. Les autorisations annulées depuis ne sont pas comptées.' },
  { k: 'deficit_sru', head: 'Déficit SRU (pts)',
    title: 'Déficit SRU — objectif de référence − taux de logement social, en points, pour les communes SOUMISES. Les communes EXEMPTÉES (obligations suspendues sur la période, décret) affichent « exon. » et ne portent pas de déficit opposable. Inventaire du logement social au 01/01/2024 (DHUP).' },
  { k: 'prix_ancien', head: '€/m² ancien',
    // OUTIL-COMMUNES-FIX-2 #6 — ne plus attribuer un prix « local » à la fiche commune : la fiche sert
    // le MÊME prix communal (commune entière) que cette colonne, pas un prix de secteur de parcelle.
    title: '€/m² ANCIEN — médiane DVF de la commune entière (tous types bâti, ventes strictes, n ≥ 100). Vue MACRO : la même série que le Baromètre ET que la fiche commune (même prix communal).',
    // NU-3-M-H02 — depuis FIX-FINAL-1 (NU-A-002), le prix LOCAL de la fiche est typé par la NATURE
    // réelle du bien (dernière mutation DVF), plus de « appartements priorisés ».
    tip: '€/m² ANCIEN — médiane DVF COMMUNE ENTIÈRE (tous types bâti, ventes strictes, n ≥ 100). Vue macro, série du Baromètre. La FICHE COMMUNE reprend CE prix communal (identique). Le prix LOCAL (secteur autour d’une parcelle, par type) vit sur la FICHE PARCELLE §Marché — plus fin, souvent inférieur.' },
  { k: 'prix_neuf', head: '€/m² VEFA',
    // RECETTE-2 (D3) — on DIT le seuil dans le « i » : « — » = moins de 8 ventes VEFA (médiane instable).
    // PRIX-SORTIE-1 (Vic 05/10/2026) — « prix VEFA commune » (prix observé à l'acte), JAMAIS « prix de
    // sortie » (le prix de sortie servi au bilan est une autre notion, parcellaire, affichée en fiche).
    title: '€/m² VEFA — prix VEFA observé à l’acte (ventes en l’état futur d’achèvement) de la commune, €/m² habitable. À NE PAS confondre avec l’ancien, ni avec le prix de sortie servi au bilan de la fiche. « — » = moins de 8 ventes VEFA (sous ce seuil la médiane est instable, mesurée ±44 %). Ventes des 5 ans précédant la dernière vente VEFA connue.',
    tip: '€/m² VEFA — prix VEFA commune observé à l’acte (DVF), €/m² habitable. Distinct de l’ancien et du prix de sortie servi au bilan. « — » = moins de 8 ventes VEFA (médiane instable sous le seuil). Ventes des 5 ans précédant la dernière vente VEFA connue.' },
  // RETOURS-11F O14/M13 — €/m² TERRAIN NU DVF : « le chiffre du promoteur », absent jusqu'ici. MÊME
  // moteur que la fiche (Marché) — médiane DVF terrain nu par zone PLU calibrée (U de préférence, sinon
  // AU). Sous le seuil de cellule → « — ». 23/24 communes servables (mesuré base réelle).
  { k: 'prix_terrain_nu', head: '€/m² terrain nu',
    title: '€/m² TERRAIN NU — médiane DVF des ventes de terrain nu de la commune, par zone PLU calibrée (U de préférence, sinon AU). C’est la valeur foncière brute que vise un promoteur — le chiffre le plus direct pour arbitrer un achat.',
    // OUT-COMMUNE-010 — seuil réel de la cellule commune terrain nu = 10 (config/dvf_profils.yaml
    // terrain_cellule_commune), pas 5.
    tip: '€/m² TERRAIN NU — médiane DVF terrain nu par zone PLU (U sinon AU). La valeur foncière brute (« le chiffre du promoteur »). « — » = moins de 10 ventes de terrain nu (médiane instable sous le seuil).' },
]
// Rendu en GRAND (overlay ≤ 1100 px) : colonnes larges, tout lisible, zéro scroll horizontal. Dernière
// piste = affordance de clic (chevron › / « Ouvrir la fiche → » au survol).
const O6_GRID = 'grid-cols-[minmax(140px,1.5fr)_repeat(6,minmax(72px,1fr))_minmax(96px,0.7fr)] gap-x-2'
const fmtFr = (v: unknown) => (v == null ? '—' : Number(v).toLocaleString('fr-FR'))

// `onSelect` : dans l'outil Communes, cliquer une ligne ouvre la fiche commune.
export function O6Comparateur({ onSelect }: { onSelect?: (commune: string) => void } = {}) {
  // Tri par CLIC sur l'en-tête ; défaut = dynamisme des permis (5 ans) décroissant depuis que la
  // colonne « Parcelles à potentiel » est retirée (B2). Re-clic sur la même colonne inverse le sens.
  const [tri, setTri] = useState<{ k: string; dir: 'desc' | 'asc' }>({ k: 'permis', dir: 'desc' })
  const q = useQuery({ queryKey: ['o6'], queryFn: () => lireJson<Comparateur>('/comparateur-communes') })
  const clicTri = (k: string) => setTri((t) => (t.k === k ? { k, dir: t.dir === 'desc' ? 'asc' : 'desc' } : { k, dir: 'desc' }))
  const rows = [...(q.data?.communes ?? [])].sort((a, b) => {
    const av = a[tri.k], bv = b[tri.k]                    // NULL toujours en bas, quel que soit le sens
    if (av == null && bv == null) return 0
    if (av == null) return 1
    if (bv == null) return -1
    return tri.dir === 'desc' ? Number(bv) - Number(av) : Number(av) - Number(bv)
  })
  // « meilleure valeur » par colonne (invariante au tri) — seulement pour les colonnes à sens clair.
  const best = useMemo(() => {
    const m: Record<string, number> = {}
    for (const col of O6_COLS) {
      if (!col.best) continue
      const vals = (q.data?.communes ?? []).map((c) => c[col.k]).filter((v) => v != null).map(Number)
      if (vals.length) m[col.k] = col.best === 'max' ? Math.max(...vals) : Math.min(...vals)
    }
    return m
  }, [q.data])
  const arrow = (k: string) => (tri.k === k ? (tri.dir === 'desc' ? ' ↓' : ' ↑') : '')
  // OUTIL-COMMUNES-FIX-1 (mineur 9) — l'EFFECTIF et la raison du « — » sont visibles dans la cellule
  // (survol) : un « — » dit « moins de N ventes (n = …) », une valeur dit son n (et la zone pour le
  // terrain). Plus besoin d'aller chercher la légende pour savoir sur combien de ventes repose un chiffre.
  const SEUILS: Record<string, number> = { prix_ancien: 100, prix_neuf: 8, prix_terrain_nu: 10 }
  const UNITE: Record<string, string> = { prix_ancien: 'ventes', prix_neuf: 'ventes VEFA', prix_terrain_nu: 'ventes de terrain nu' }
  // OUTIL-COMMUNES-FIX-2 #2 — statut SRU exempté porté jusque dans la cellule (plus de faux « déficit »).
  const exemptee = (c: Record<string, unknown>) => String(c['sru_statut'] ?? '') === 'exemptee'
  const cellTitle = (k: string, c: Record<string, unknown>): string | undefined => {
    // #2 — SRU : une commune exemptée ne porte pas de « déficit » (obligations suspendues sur la période).
    if (k === 'deficit_sru' && exemptee(c)) return 'Commune exemptée SRU — obligations suspendues sur la période (pas de déficit opposable)'
    if (!(k in SEUILS)) return undefined
    const n = c[`${k}_n`] as number | null | undefined
    const zone = k === 'prix_terrain_nu' ? (c['prix_terrain_nu_zone'] as string | null) : null
    if (c[k] == null) {
      // #9 — sous RNU, le tiret du terrain dit sa vraie raison (pas « moins de 10 »).
      if (k === 'prix_terrain_nu' && c['plu_rnu'] === true)
        return '— : commune au RNU (pas de zone U/AU de PLU à comparer)'
      return `— : moins de ${SEUILS[k]} ${UNITE[k]}${n != null ? ` (n = ${n})` : ''}`
    }
    // #1 — terrain : effectif ENTRANT dans la médiane, zone, et actes multizone (ratio sur l'acte entier).
    const mz = k === 'prix_terrain_nu' ? (c['prix_terrain_nu_multizone'] as number | null) : null
    return `n = ${n ?? '—'} ${UNITE[k]}${zone ? ` · zone ${zone}` : ''}${mz ? ` · dont ${mz} acte(s) aussi en AU (ratio sur l'acte entier)` : ''}`
  }
  // #2 — cellule « Déficit SRU » : les exemptées affichent « exon. » (survol : obligations suspendues).
  const cellDisplay = (k: string, c: Record<string, unknown>) =>
    (k === 'deficit_sru' && exemptee(c)) ? 'exon.' : fmtFr(c[k])
  // COMMUNE-124 Lot A — l'accroche (ex-Banner) est fusionnée dans le sous-titre du panneau ; la légende
  // (ex-pied permanent) est repliée sous le bouton « Légende » du panneau (CommunesLegende). Ce moteur
  // ne rend plus QUE le tableau (en-tête collant + rangs qui défilent). Le parent borne la hauteur.
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {q.isLoading && <Squelette lignes={6} />}
      {q.isError && <ErrorState className="py-6" message={messageChargement(q.error, "Comparateur indisponible.")} retry={() => q.refetch()} />}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* RETOURS-12 T4 — thead-sticky (z-20, fond opaque) : l'en-tête « 24 communes » ne glisse plus sur les lignes. */}
        <div className={`thead-sticky grid ${O6_GRID} items-end border-b border-line-2 px-2 py-1.5`}>
          <span className="label-caps text-[10px] text-txt-mut">Commune</span>
          {O6_COLS.map((c) => (
            <span key={c.k} className="flex items-center justify-end gap-1">
              <button data-o6-tri={c.k} onClick={() => clicTri(c.k)}
                className={`text-right text-[10px] font-medium uppercase leading-tight tracking-tight ${
                  tri.k === c.k ? 'text-mint' : 'text-txt-dim hover:text-txt-mut'}`}>
                {c.head}{arrow(c.k)}</button>
              <Tip garder side="top" tip={c.tip ?? c.title}>
                <span role="button" tabIndex={0} aria-label={c.title}
                  className="flex h-[13px] w-[13px] shrink-0 items-center justify-center rounded-full border border-line-2 text-[8px] font-bold leading-none text-txt-dim hover:border-mint hover:text-mint">i</span>
              </Tip>
            </span>
          ))}
          {/* consigne d'affordance dans l'en-tête (dernière piste = « ouvrir ») */}
          <span className="text-right text-[9px] normal-case text-txt-dim">cliquez une ligne →</span>
        </div>
        {/* RETOURS-13 R11 — l'infobulle qui répétait le nom (title) est RETIRÉE ; la ligne
            survolée s'arrondit et respecte les marges (px-2 header + rangs, mêmes colonnes). */}
        {rows.map((c) => {
          const Cell = onSelect ? 'button' : 'div'
          return (
            <Cell key={String(c['insee'])} data-o6-row
              {...(onSelect ? { onClick: () => onSelect(String(c['commune'])) } : {})}
              className={`group grid w-full ${O6_GRID} items-baseline rounded-md border-b border-line px-2 py-2 text-left ${onSelect ? 'hover-fill transition-colors duration-quick' : ''}`}>
              <span className="min-w-0 truncate text-[12px] font-medium text-txt group-hover:text-txt-hi">{String(c['commune'])}</span>
              {O6_COLS.map((col) => {
                const isBest = best[col.k] != null && Number(c[col.k]) === best[col.k]
                return (
                  <span key={col.k} data-o6-cell={col.k} title={cellTitle(col.k, c)}
                    /* RECETTE-1 H6.2 — colonnes de données égales (grid `repeat(6,minmax(72px,1fr))`, corrigé
                       depuis l'ancien gabarit 26px/22px/32px… = « 2e colonne plus large ») ; `whitespace-nowrap`
                       garantit « nombres jamais coupés ». Les en-têtes, eux, peuvent passer sur 2 lignes (leading-tight). */
                    className={`tnum whitespace-nowrap text-right font-mono text-[11px] ${
                      isBest ? 'font-semibold text-mint' : tri.k === col.k ? 'font-semibold text-txt-hi' : 'text-txt-mut'}`}>
                    {cellDisplay(col.k, c)}</span>
                )
              })}
              {/* OUTILS-1 B4 — « Fiche → » PERMANENT sur chaque ligne. RETOURS-23 (pt 3) — plus d'ambre
                  pour les liens : le lien est VERT (text-mint) ; au survol de la ligne il passe à l'encre
                  (règle .hover-fill), comme les autres liens d'action. */}
              {onSelect && (
                <span className="-my-0.5 justify-self-end whitespace-nowrap px-1.5 py-0.5 text-right text-[11px] font-medium text-mint">Fiche →</span>
              )}
            </Cell>
          )
        })}
      </div>
    </div>
  )
}

/** COMMUNE-124 Lot A2 — la légende du tableau des 24 communes, EXTRAITE du pied permanent d'O6Comparateur
 *  pour vivre sous le bouton « Légende » (haut à droite du panneau CommunesTablePanel), repliée par défaut.
 *  Même contenu, mêmes clés — seule la localisation change (plus de bloc légende permanent en bas). */
export function CommunesLegende() {
  return (
    <div data-o6-legende className="text-[10px] leading-relaxed text-txt-dim">
      <b className="text-txt-mut">Légende :</b>{' '}
      {/* OUTIL-PERMIS-FIX-5 (Point 2) — « Instruction = délai médian dépôt→autorisation » RETIRÉ de la
          légende : colonne supprimée (délai jamais mesuré, dépôt connu à l'année). */}
      <b>Permis 5 ans</b> = autorisations SITADEL cumulées sur 5 ans (PC, PA, démolitions, déclarations préalables), hors annulées ·{' '}
      <b>Déficit SRU</b> = objectif de référence − taux de logement social (points), communes SOUMISES ; les EXEMPTÉES affichent « exon. » ·{' '}
      <b>€/m² ancien</b> = médiane DVF commune entière (ventes strictes) ·{' '}
      <b>€/m² VEFA</b> = prix VEFA commune observé à l’acte ·{' '}
      <b>€/m² terrain nu</b> = médiane DVF terrain nu par zone PLU (U sinon AU) — le chiffre du promoteur.
      {/* OUTIL-PERMIS-FIX-5 (Point 2) — la note « meilleure valeur en vert » disparaît : la seule colonne
          « mieux = plus bas » était l'instruction (retirée) ; les prix restent neutres (pas de faux signal). */}
      <span className="mt-0.5 block">Une donnée absente reste « — », jamais un zéro inventé.</span>
      {/* RECETTE-2 (D3) — on DIT le seuil : « — » n'est pas une absence mais une insuffisance de volume. */}
      {/* OUT-COMMUNE-010 — seuil terrain nu = 10 ventes (config terrain_cellule_commune), pas 5. */}
      <span className="mt-0.5 block"><b className="text-txt-mut">« — » = sous le seuil de fiabilité</b> : €/m² neuf sous <b>8 ventes</b> VEFA · €/m² terrain nu sous <b>10 ventes</b> (médiane instable en deçà).</span>
    </div>
  )
}

/* ───────────── O7 — CARNET DE SECTEUR (S48) ───────────── */

type CarnetListe = { secteurs: { secteur: string; commune: string; opportunites: number; brulantes: number }[]; note: string }
type CarnetSecteur = {
  secteur: string; commune: string; section: string
  stock: { total: number; opportunites: number; par_tier: Record<string, number> }
  prix: { dvf: Record<string, { mediane_prix_m2: number | null; n: number }> } | null
  signaux: { type: string; n: number }[] | null
  permis_24_mois: number | null
  note: string; avertissement: string | null
}

// DORMANT — outil « Suivi de secteur » retiré du produit le 21/08/2026 (plus câblé au menu : registry +
// ModulePanel COMPONENTS). Mesuré : nom qui promettait un suivi non fait (le vrai suivi = la Veille),
// 0 état, 0 usage, plafond muet 30/478. Vue en partie ailleurs (prix→fiche, ZAN→Communes, permis→radar) ;
// seul le compte d'opportunités agrégé PAR SECTION reste sans autre foyer. Composant conservé au dépôt
// (exporté) ; endpoints /carnet-secteur vivants. Concept-route Copilote retirée.
export function O7Carnet() {
  const [secteur, setSecteur] = useState<string | null>(null)
  const liste = useQuery({ queryKey: ['o7-liste'], queryFn: () => lireJson<CarnetListe>('/carnet-secteur') })
  const page = useQuery({
    queryKey: ['o7', secteur], queryFn: () => lireJson<CarnetSecteur>(`/carnet-secteur/${secteur}`),
    enabled: !!secteur,
  })
  const d = page.data
  if (secteur && d) {
    const dvf = Object.entries(d.prix?.dvf ?? {}).filter(([, v]) => v.mediane_prix_m2 != null)
    return (
      <>
        {/* DA-FIX-5 P6 — retour unifié (bouton secondaire, haut gauche) au lieu du texte gris fait main. */}
        <Retour label="Retour" onClick={() => setSecteur(null)} />
        <div className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2">
          <span className="font-mono text-txt-hi">{d.secteur.slice(8)}</span>
          <span className="ml-2 text-[11px] text-txt-mut">{d.commune} · section {d.section}</span>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded-lg bg-surface-3 px-3 py-2 shadow-elev-1">
            <p className="label-caps text-[9px]">Opportunités</p>
            <p className="num-key text-lg text-mint">{d.stock.opportunites}</p>
            <p className="text-[9.5px] text-txt-dim">{d.stock.par_tier['brulante'] ?? 0} brûlantes · {d.stock.total} parcelles</p>
          </div>
          <div className="rounded-lg bg-surface-3 px-3 py-2 shadow-elev-1">
            <p className="label-caps text-[9px]">Permis 24 mois</p>
            <p className="num-key text-lg">{d.permis_24_mois ?? '—'}</p>
          </div>
        </div>
        {dvf.length > 0 && (
          <div className="rounded-lg bg-surface-3 px-3 py-2 shadow-elev-1">
            <p className="label-caps text-[9px]">Prix médians DVF <span className="normal-case text-mint">Sourcé</span></p>
            {dvf.map(([k, v]) => (
              <div key={k} className="flex items-baseline justify-between text-[11px]">
                <span className="text-txt-mut">{k}</span>
                <span className="tnum font-mono text-txt">{Number(v.mediane_prix_m2).toLocaleString('fr-FR')} €/m² <span className="text-txt-dim">({v.n})</span></span>
              </div>
            ))}
          </div>
        )}
        {(d.signaux?.length ?? 0) > 0 && (
          <div className="rounded-lg bg-surface-3 px-3 py-2 shadow-elev-1">
            <p className="label-caps text-[9px]">Signaux du secteur</p>
            {d.signaux!.map((sg) => (
              <div key={sg.type} className="flex items-baseline justify-between text-[11px]">
                <span className="min-w-0 truncate text-txt-mut">{sg.type}</span>
                <span className="tnum font-mono text-txt">{sg.n}</span>
              </div>
            ))}
          </div>
        )}
        <p className="shrink-0 text-[9.5px] leading-snug text-txt-dim">{d.note}</p>
      </>
    )
  }
  return (
    <>
      <Banner>Votre <b>secteur</b> (section cadastrale) suivi comme un portefeuille — stock
        d'opportunités, prix, permis, signaux, tout sourcé. L'abonnement digest arrivera avec
        les comptes utilisateurs ; le carnet se consulte à la demande.</Banner>
      {liste.isLoading && <Squelette lignes={6} />}
      {liste.isError && <ErrorState className="py-6" message="Carnet indisponible." retry={() => liste.refetch()} />}
      {secteur && page.isLoading && <Squelette lignes={4} />}
      <div className="flex min-h-0 flex-1 flex-col gap-1.5 overflow-y-auto">
        {(liste.data?.secteurs ?? []).map((s) => (
          <button key={s.secteur} data-o7-secteur={s.secteur} onClick={() => setSecteur(s.secteur)}
            className="flex items-center gap-2 rounded-lg border border-line-2 bg-surface-3 px-3 py-2 text-left transition-colors duration-quick hover:border-mint/50">
            <span className="font-mono text-[11px] text-txt-hi">{s.secteur.slice(8)}</span>
            <span className="min-w-0 flex-1 truncate text-[10.5px] text-txt-mut">{s.commune}</span>
            <span className="tnum text-[11px] text-mint">{s.opportunites} opp.</span>
            {s.brulantes > 0 && <span className="tnum text-[10px] text-st-ecartee">{s.brulantes} brûl.</span>}
          </button>
        ))}
      </div>
    </>
  )
}

/* ───────────── O9 — PIPELINE RARETÉ (S49) ───────────── */

type Rarete = { communes: { insee: string; commune: string; rythme_conso_ha_an: number | null
  budget_zan_ha: number | null; reste_zan_ha: number | null; horizon_epuisement_ans: number | null
  pct_budget_restant: number | null  // OUT-COMMUNE-018 — % restant SERVI (rarete.py), lu tel quel par la barre
  statut: string; stock_opportunites_ha: number | null; source: string }[] }

export function O9Rarete() {
  const q = useQuery({ queryKey: ['o9'], queryFn: () => lireJson<Rarete>('/pipeline-rarete') })
  const rows = q.data?.communes ?? []
  return (
    <>
      <Banner>La <b>rareté</b> comme argument : au rythme de consommation observé
        (<b>Sourcé</b> Cerema), combien d'années de budget ZAN reste-t-il ? Horizon court =
        foncier qui s'apprécie. <b>Estimé</b> : budget −50 % loi Climat, enveloppes Schéma d'Aménagement Régional (SAR)/SCOT
        non publiées (caveat loi TRACE).</Banner>
      {q.isLoading && <Squelette lignes={6} />}
      {q.isError && <ErrorState className="py-6" message="Pipeline rareté indisponible." retry={() => q.refetch()} />}
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        <p className="label-caps sticky top-0 bg-surface-1 py-1 text-[9.5px]">Horizon d'épuisement du budget ZAN (estimé)</p>
        {rows.map((c) => {
          const depasse = c.statut === 'budget dépassé'
          // OUT-COMMUNE-018 — la barre lit le % de budget ZAN RESTANT **servi** par l'API
          // (`pct_budget_restant`), plus de recalcul front `reste/budget` ni de plancher trompeur à
          // 4 % : 0 reste → barre vide. Sémantique alignée sur « Horizon d'épuisement » (plus plein = plus de marge).
          const pct = depasse ? 100 : c.pct_budget_restant != null
            ? Math.max(0, Math.min(100, c.pct_budget_restant)) : 0
          // classes LITTÉRALES (le JIT Tailwind ne voit pas les interpolations)
          const TONES = {
            ecartee: { bar: 'bg-st-ecartee', txt: 'text-st-ecartee' },
            creuser: { bar: 'bg-st-creuser', txt: 'text-st-creuser' },
            mint: { bar: 'bg-mint', txt: 'text-mint' },
          } as const
          // FRONT-CHIFFRES-2 (F31) — plus de défaut 99 fabriqué : un horizon d'épuisement ABSENT
          // n'est pas « > 5 ans » (sain) mais INCONNU → ton neutre (mint), jamais un 99 inventé. Le
          // palier de COULEUR (< 5 ans = à creuser) reste de la présentation d'une valeur servie.
          // OUT-COMMUNE-019 — le TON suit le `statut` SERVI par l'API (rarete.py : budget dépassé /
          // non projetable / tension forte ≤5 ans / tension modérée ≤15 / détendu), plus de seuil
          // re-dérivé au front (l'ancien `horizon < 5` ne collait pas au ≤5 de l'API).
          const tone = TONES[depasse ? 'ecartee'
            : c.statut === 'tension forte' ? 'creuser' : 'mint']
          return (
            <div key={c.insee} data-o9-commune={c.insee} className="flex items-center gap-2 overflow-hidden border-b border-line py-1.5 text-[11px]">
              <span className="min-w-0 flex-1 truncate text-txt">{c.commune}</span>
              <span className="relative h-2 w-12 shrink-0 overflow-hidden rounded-full bg-surface-3">
                <span className={`absolute inset-y-0 left-0 rounded-full ${tone.bar}`} style={{ width: `${pct}%` }} />
              </span>
              <span className={`tnum w-14 shrink-0 text-right font-mono ${tone.txt}`}>
                {depasse ? 'dépassé' : c.horizon_epuisement_ans != null ? `${Math.round(c.horizon_epuisement_ans)} ans` : '—'}</span>
              <span className="tnum hidden w-[62px] shrink-0 text-right font-mono text-txt-dim sm:block">
                {c.stock_opportunites_ha != null ? `${c.stock_opportunites_ha} ha opp.` : '—'}</span>
            </div>
          )
        })}
      </div>
      {rows[0] && <p className="shrink-0 text-[9px] leading-snug text-txt-dim">Source : {rows[0].source}.</p>}
    </>
  )
}

/* ───────────── O10 — BASCULES DATÉES (S50) ───────────── */

type Bascules = { unread: number; items: { id: number; date: string; kind: string; idu: string | null
  titre: string; detail: string | null; demo?: boolean }[] }
const O10_FILTRES = [['', 'tout'], ['bascule', 'bascules'], ['match', 'matches'], ['bodacc', 'BODACC']] as const

// DORMANT — outil « Quoi de neuf » retiré du produit le 21/08/2026 (plus câblé au menu : registry +
// ModulePanel COMPONENTS). Composant conservé au dépôt (exporté pour rester compilable) ; son unique
// source, l'endpoint /events, reste VIVANT (consommé par la cloche de notifications + « le point du
// jour »). Concept-route Copilote (« quoi de neuf » / « bascules du mois ») retirée (answering.py).
export function O10Bascules() {
  const { select, setView } = useApp()
  const [kind, setKind] = useState('')
  const q = useQuery({ queryKey: ['o10'], queryFn: () => lireJson<Bascules>('/events?limit=100') })
  const items = (q.data?.items ?? []).filter((e) => !kind || e.kind.includes(kind))
  return (
    <>
      <Banner>Les <b>bascules datées</b> du run — une parcelle qui entre dans la tête du classement, un match de
        profil, un événement BODACC : chaque changement d'état avec sa date. Le « quoi de
        neuf » du lundi matin, en lecture (marquer lu reste dans la cloche).</Banner>
      <div className="flex flex-wrap gap-1.5">
        {O10_FILTRES.map(([v, l]) => (
          <button key={v} data-o10-filtre={v} onClick={() => setKind(v)}
            className={`min-h-7 rounded-full border px-2.5 py-1 text-[11px] transition-colors duration-quick ${
              kind === v ? 'border-mint text-mint' : 'border-line-2 text-txt-mut hover:text-txt'}`}>{l}</button>
        ))}
      </div>
      {q.isLoading && <Squelette lignes={6} />}
      {q.isError && <ErrorState className="py-6" message="Événements indisponibles." retry={() => q.refetch()} />}
      <div className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto">
        {items.map((e) => (
          <button key={e.id} data-o10-item onClick={() => { if (e.idu) { setView('cartes'); select(e.idu) } }}
            className="flex items-center gap-2 rounded-lg border border-line-2 bg-surface-3 px-2.5 py-1.5 text-left transition-colors duration-quick hover:border-mint/50">
            <span className="shrink-0 font-mono text-[10px] text-txt-dim">{e.date}</span>
            <span className={`shrink-0 rounded-full px-1.5 text-[8.5px] font-medium ${
              e.kind === 'match' ? 'bg-mint/15 text-mint' : 'bg-st-creuser/10 text-st-creuser'}`}>{e.kind}</span>
            {e.idu && <span className="shrink-0 font-mono text-[10.5px] text-txt-hi">{e.idu.slice(8)}</span>}
            <span className="min-w-0 flex-1 truncate text-[11px] text-txt">{e.titre.replace(/^🎯 /, '')}</span>
            {e.demo && <span className="shrink-0 rounded-full bg-mint/15 px-1.5 text-[8px] text-mint">DÉMO</span>}
          </button>
        ))}
        {!q.isLoading && items.length === 0 && (
          // M15 A2 : honnêteté — une bascule est un CHANGEMENT entre deux runs de scoring. Avec un
          // seul run servi, le flux est vide tant qu'un nouveau run n'a pas été comparé au précédent
          // (ou que la démo n'a pas été semée). Ce n'est pas un bug : l'outil lit le même journal
          // d'événements que la cloche de notifications.
          <EmptyState title="Aucune bascule sur ce filtre."
            hint={<>Une bascule apparaît quand une <b>mise à jour des données</b> change l'état d'une parcelle par rapport à la précédente (ou via un événement BODACC daté). Le flux se remplira à la prochaine mise à jour — ce sont les mêmes alertes que la cloche.</>} />
        )}
      </div>
    </>
  )
}
