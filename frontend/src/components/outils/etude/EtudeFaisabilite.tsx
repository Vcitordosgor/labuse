import { PlansStationnement } from './PlansStationnement'
import { defauts, Enveloppe, Reglages, valide as valideEnveloppe } from './Enveloppe'
import { ProgrammeCommande, description as texteCommande, valide as commandeValide, type Programme as Commande } from './ProgrammeCommande'
import { useCalculEtude } from './useCalculEtude'
// ETUDE-ECRAN-1 — LE nouvel écran de l'Étude de faisabilité (maquette validée par Vic le 10/12/2026).
// Remplace EtudeV6 dans l'overlay Docs (monté par EtudeEcran). Cinq écrans : ① Parcelles · ② Projet ·
// ③ Programme · ④ Calcul (l'oiseau) · ⑤ Étude (trois colonnes). L'écran n'affiche QUE ce que le moteur
// calcule déjà ; aucun calcul nouveau, aucun chiffre/voisin/voie/libellé de la maquette en dur. Une donnée
// que le moteur ne renvoie pas n'est pas affichée. Hors lot (non construits) : vue aérienne, vue dans la
// ville, mode Retoucher, bouton de partage.
import { useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  postEtudeParcelles, postEtudeStationnement, postEtudeJauge, getParcelGeojson,
  getEtudeRevision, getEtudeRevisionParConfig, getGabarit, getFiche, ETUDE_PDF_URL, etudePdfInit, messageEtudeErreur,
} from '../../../lib/api'
import type {
  EtudeIn, EtudePdfIn, EtudePayload, EtudeVariante, EtudeParcellesOut, EtudeJaugeOut,
} from '../../../lib/api'
import { fmtInt, fmtDec } from '../../../lib/format'
import { Bouton } from '../../ui/Bouton'
import { Chargement } from '../../Loading'
import { ParcelInput } from '../../ParcelInput'
import { LotissementResultat } from '../EtudeV6'
import { PlanMasseSvg } from '../PlanMasseSvg'
import { PlanParcelle } from './PlanParcelle'
import { useBasePrix } from './useBasePrix'
import { Comparer, BilanVariante } from './NegociationEtude'
import { chercherStationnement, nomParking, surPlan, couches, type Solution } from './negociation'
import { AlertesPlan, ControleLigne, nomControle } from './LectureEtude'
import { VuesGradins } from './VuesGradins'
import { Maquette3D } from './Maquette3DVue'
import { VueAerienne } from './VueAerienne'
import { VueVille } from './VueVille'
import { useOuvrirDocument } from '../../../lib/ouvrirDocument'
import type { EtudeProgramme } from '../M22Programme'

// ── Types & constantes de saisie ────────────────────────────────────────────────────────────────────
type TypeK = 'Studio' | 'T1' | 'T2' | 'T3' | 'T4' | 'T5'
// Surfaces par défaut de la SAISIE = décision Vic (varangue comprise comme dans le moteur). Ce sont des
// valeurs produit (déjà dans le repo pour T1–T4), pas des chiffres de la maquette. Le RÉSULTAT affiche,
// lui, les surfaces réellement retenues (hypotheses.surfaces du payload). Toutes modifiables.
const PROG: { k: TypeK; surf: number; varangue: number }[] = [
  { k: 'Studio', surf: 20, varangue: 3 },
  { k: 'T1', surf: 30, varangue: 6 },
  { k: 'T2', surf: 56, varangue: 9 },
  { k: 'T3', surf: 70, varangue: 12 },
  { k: 'T4', surf: 80, varangue: 14 },
  { k: 'T5', surf: 95, varangue: 11 },
]
const LOI_L151 = 'Stationnement : au plus 1 place par logement (Code de l\'urbanisme, L151-35).'
type ProjetK = 'foyers' | 'collectif_villas' | 'maisons' | 'collectif' | 'etudiante' | 'senior' | 'social' | 'lotissement'
const PROJETS: { k: ProjetK; label: string; desc: string; park: string; horsMaquette?: boolean }[] = [
  { k: 'collectif', label: 'Logement collectif', desc: 'Immeuble de logements, en accession ou en location.', park: 'Stationnement : règle du PLU, selon le type de logement.' },
  { k: 'etudiante', label: 'Résidence étudiante', desc: 'Studios et T1 avec services communs.', park: "Plafond sous conditions d’éligibilité à l’article L. 151-35. Vérifier la catégorie de résidence."  },
  { k: 'senior', label: 'Résidence senior', desc: 'Logements adaptés avec services communs.', park: "Plafond sous conditions d’éligibilité à l’article L. 151-35. Vérifier la catégorie de résidence."  },
  { k: 'social', label: 'Logement social', desc: 'Logements locatifs aidés.', park: LOI_L151 },
  { k: 'foyers', label: 'Foyers et résidences', desc: 'Saint-Denis · personnes âgées ou en situation de handicap, en studios autonomes.', park: 'PLU XVII p. 19 · une place pour trois logements.' },
  { k: 'collectif_villas', label: 'Collectif et villas', desc: 'Saint-Denis · appartements et maisons sur une même unité foncière.', park: 'Parking groupé en surface ou en sous-sol.' },
  { k: 'maisons', label: 'Maisons et villas', desc: 'T4 de plain-pied ou à étage, isolés ou jumelés sur le même terrain.', park: 'Parking groupé en surface. Sans division parcellaire.' },
  { k: 'lotissement', label: 'Lotissement', desc: 'Division du terrain en lots à bâtir, avec une voie de desserte.', park: 'Périmètre résidentiel complet ou contour GeoJSON importé.' },
]
const ETAPES = ['Parcelles', 'Projet', 'Programme', 'Étude'] as const

// Enveloppe estimée (jauge serveur) — même méthode que EtudeV6 (server-fed, pas un calcul moteur local).
function enveloppeJauge(jd: EtudeJaugeOut, cnt: Record<TypeK, number>, surfaceDe: (t: TypeK) => number,
                        varangueDe: (t: TypeK) => number, places: number): number | null {
  const bande = jd.bande_batiment_m2 ?? jd.zone_implantation_m2
  const coef = jd.coef_plancher
  if (!jd.estimable || !bande || !jd.niveaux || !coef || (places && jd.sous_sol_places_par_niveau == null)) return null
  const total = Object.values(cnt).reduce((s, n) => s + n, 0)
  const besoin = PROG.reduce((s, { k }) => s + cnt[k] * (surfaceDe(k) - varangueDe(k) * (1 - coef)), 0)
  if (besoin <= 0 || !total) return null
  const bati = bande * jd.niveaux * coef * total / besoin
  const parking = places > 0 ? jd.sous_sol_places_par_niveau! * total / places : bati
  return Math.floor(Math.min(bati, parking))
}

// Règles du PLU affichées : valeur + unité sur une ligne (« 3 m », « 30 % »). Une règle sans valeur (le
// barème de stationnement) montre le BARÈME SERVI (`stationnement_regimes.general.regle_courte`) sur sa
// propre ligne, jamais un tiret seul ; à défaut de barème, la ligne est retirée.
function reglesAffichees(payload: EtudePayload): Array<{ nom: string; ref: string; val: string | null; bareme: string | null }> {
  const reg = payload.stationnement_regimes?.general
  const out: Array<{ nom: string; ref: string; val: string | null; bareme: string | null }> = []
  for (const l of payload.regles?.lignes ?? []) {
    const ref = l.article ? `${l.article}${l.page_pdf ? ` · p. ${l.page_pdf}` : ''}` : ''
    if (l.valeur != null) {
      out.push({ nom: l.nom, ref, val: `${fmtDec(l.valeur, l.valeur % 1 ? 1 : 0)} ${l.unite ?? ''}`.trim(), bareme: null })
    } else if (/stationnement/i.test(l.nom) && reg?.regle_courte) {
      const sref = reg.article ? `${reg.article}${reg.page_pdf ? ` · p. ${reg.page_pdf}` : ''}` : ref
      out.push({ nom: 'Stationnement', ref: sref, val: null, bareme: reg.regle_courte })
    }
    // sinon (valeur nulle, pas de barème) : ligne retirée
  }
  return out
}

export function EtudeFaisabilite({ initialIdus, onClose, rouvrir, onBilan }: {
  initialIdus?: string[]; rouvrir?: EtudePdfIn; onClose?: () => void; onBilan?: (prog: EtudeProgramme, idus: string[]) => void
}) {
  const [step, setStep] = useState<1 | 2 | 3 | 4 | 5>(rouvrir ? 5 : 1)
  const [sel, setSel] = useState<string[]>(initialIdus ?? [])
  const [projet, setProjet] = useState<ProjetK | null>(null)
  const [commande, setCommande] = useState<Commande>()
  const [petits, setPetits] = useState(false)
  const [maximum, setMaximum] = useState(false)
  const [fourchette, setFourchette] = useState(rouvrir?.hypotheses?.enveloppe ?? defauts)
  const avecFourchette = projet !== 'lotissement' && (maximum || projet === 'maisons' || projet === 'foyers' || projet === 'collectif_villas')
  const [usage, setUsage] = useState<'' | 'commerce' | 'bureaux' | 'local_commun'>('')
  const [surfaceLocal, setSurfaceLocal] = useState('')
  const localValide = Number.isFinite(Number(surfaceLocal)) && Number(surfaceLocal) > 0
  const [cnt, setCnt] = useState<Record<TypeK, number>>({ Studio: 0, T1: 0, T2: 0, T3: 0, T4: 0, T5: 0 })
  const [ext, setExt] = useState<Partial<Record<TypeK, number>>>({})
  const [srf, setSrf] = useState<Partial<Record<TypeK, number>>>({})
  const [park, setPark] = useState<'air' | 'ss'>('ss')
  const [pctAffiche, setPctAffiche] = useState(false)
  const pdf = useOuvrirDocument()
  const [cible, setCible] = useState(rouvrir?.hypotheses?.lot_cible_m2 ?? 400)
  const [contour, setContour] = useState(rouvrir?.hypotheses?.perimetre_geojson)
  const [erreurContour, setErreurContour] = useState('')
  const [lectureContour, setLectureContour] = useState(false)
  const [autre, garder] = useState<Solution>()
  const [retenue, retenir] = useState<EtudePayload>()
  const [recette, setRecette] = useState<EtudePdfIn | undefined>(rouvrir)
  const [ref, setRef] = useState<string | null>(rouvrir?.scenario_ref ?? null)
  const [archive, setArchive] = useState(!!rouvrir)
  const lecture = useQuery({
    queryKey: ['etude-archive', rouvrir], enabled: archive && !!rouvrir, retry: false,
    staleTime: Infinity,
    queryFn: () => rouvrir?.revision_id ? getEtudeRevision(rouvrir.revision_id) : getEtudeRevisionParConfig(rouvrir!),
  })
  useEffect(() => {
    if (!rouvrir) return
    setUsage(rouvrir.programme?.rdc?.usage ?? '')
    setSurfaceLocal(String(rouvrir.programme?.rdc?.surface_m2 ?? ''))
    setMaximum(rouvrir.programme?.mode === 'maximum')
    setCommande(rouvrir.programme?.commande ? rouvrir.programme : undefined)
    setPetits(rouvrir.programme?.parts?.T1 === 100 && !rouvrir.programme.commande)
    const lignes = rouvrir.programme?.lignes ?? []
    const t = PROJETS.find(p => p.k === rouvrir.type_projet)
    if (t) setProjet(t.k)
    setPark(rouvrir.stationnement === 'aerien' ? 'air' : 'ss')
    setCnt(Object.fromEntries(PROG.map(p => [p.k, lignes.filter(l => l.type === p.k).reduce((a,l) => a+l.nombre,0)])) as Record<TypeK, number>)
    setExt(Object.fromEntries(lignes.filter(l => l.varangue_m2 != null).map(l => [l.type, l.varangue_m2])))
    setSrf(Object.fromEntries(lignes.filter(l => l.surface_m2 != null).map(l => [l.type, l.surface_m2])))
  }, [rouvrir])

  const surfOf = (t: TypeK) => srf[t] ?? PROG.find((p) => p.k === t)!.surf
  const varOf = (t: TypeK) => ext[t] ?? PROG.find((p) => p.k === t)!.varangue
  const modifiee = PROG.some(p => surfOf(p.k) !== p.surf || varOf(p.k) !== p.varangue)
  const valideSurfaces = PROG.every(({ k }) => !cnt[k] || (surfOf(k) >= 15 && surfOf(k) < 10000 && varOf(k) >= 0 && varOf(k) < surfOf(k)))
  const total = (Object.values(cnt) as number[]).reduce((a, b) => a + b, 0)
  const shabVarangues = PROG.reduce((s, p) => s + (cnt[p.k] || 0) * surfOf(p.k), 0)
  const programme: EtudeIn['programme'] = useMemo(() => ({
    mode: 'saisi', lignes: PROG.filter((p) => cnt[p.k] > 0).map((p) => ({
      type: p.k, nombre: cnt[p.k], surface_m2: srf[p.k] ?? p.surf, varangue_m2: ext[p.k] ?? p.varangue,
    })),
  }), [cnt, srf, ext])
  const [saisie, setSaisie] = useState(programme)
  useEffect(() => {
    const timer = setTimeout(() => setSaisie(programme), 250)
    return () => clearTimeout(timer)
  }, [programme])

  // ── requêtes amont (validées par le moteur, pas de calcul local) ──
  const valide = useQuery({
    queryKey: ['ecran-parcelles', sel.join(',')], queryFn: () => postEtudeParcelles(sel),
    enabled: sel.length > 0, staleTime: 60_000,
  })
  const v: EtudeParcellesOut | undefined = valide.data
  const geo1 = useQuery({
    queryKey: ['ecran-geo', sel.join(',')], enabled: sel.length > 0, staleTime: 300_000,
    queryFn: async () => Promise.all(sel.map((idu) => getParcelGeojson(idu))),
  })
  const statio = useQuery({
    queryKey: ['ecran-statio', sel.join(','), projet, saisie], queryFn: () => postEtudeStationnement(sel, projet!, saisie),
    enabled: step >= 2 && step <= 3 && valideSurfaces && !!projet && sel.length > 0, staleTime: 60_000,
  })
  const places = valideSurfaces && programme === saisie ? statio.data?.besoin?.places : undefined
  const jaugeQ = useQuery({
    queryKey: ['ecran-jauge', sel.join(','), projet], queryFn: () => postEtudeJauge(sel, projet!, undefined),
    enabled: step === 3 && !!projet && projet !== 'lotissement' && projet !== 'maisons' && projet !== 'foyers' && projet !== 'collectif_villas' && !!v?.contiguite.ok, staleTime: 60_000,
  })
  const jauge = places == null || !total || !jaugeQ.data || park === 'air' ? null
    : enveloppeJauge(jaugeQ.data, cnt, surfOf, varOf, places)

  // ── analyse (le SEUL appel moteur lourd) ──
  const { calculer, attente } = useCalculEtude()
  const recherche = useRef<AbortController | null>(null)
  const [phase, setPhase] = useState('')
  useEffect(() => () => recherche.current?.abort(), [])
  const analyse = useMutation({
    mutationFn: ({ body, signal }: { body: EtudeIn; signal: AbortSignal }) =>
      chercherStationnement(body, calculer, signal, setPhase),
  })
  const [declaration, declarer] = useState({ terrain: '', secteur: '' })
  const cleTerrain = [...sel].sort().join(',')
  const avap = v?.parcelles?.some(p => p.zone_plu?.trim().toLowerCase() === 'uavap') && projet !== 'lotissement'
  const secteur = avap && declaration.terrain === cleTerrain ? declaration.secteur : ''
  const corps = (): EtudeIn => projet === 'foyers' ? {
    idus: sel, type_projet: projet, stationnement: 'aerien', objectif: 'plus_logements',
    programme: { mode: 'maximum', parts: { Studio: 100 } },
  } : projet === 'collectif_villas' ? {
    idus: sel, type_projet: projet, stationnement: 'aerien', objectif: 'plus_logements',
    programme: { mode: 'maximum', parts: { T2: 30, T3: 40, T4: 30 } },
  } : projet === 'maisons' ? {
    idus: sel, type_projet: projet, stationnement: 'aerien', objectif: 'plus_logements',
    programme: { mode: 'maximum', parts: { T4: 100 } },
  } : projet === 'lotissement' ? {
    idus: sel, type_projet: projet, stationnement: 'aerien',
    hypotheses: { lot_cible_m2: cible, perimetre_geojson: contour },
  } : ({
    idus: sel, type_projet: projet ?? 'collectif',
    stationnement: park === 'ss' ? 'sous_sol' : 'aerien',
    niveaux_sous_sol: park === 'ss' ? 1 : undefined,
    objectif: maximum ? 'plus_logements' : 'equilibre',
    programme: { ...(maximum ? { mode: 'maximum' as const, parts: projet === 'etudiante' || projet === 'senior'
      ? { Studio: 100 } : { T2: 30, T3: 40, T4: 30 } } : programme), ...(usage ? { rdc: { usage, surface_m2: Number(surfaceLocal) } } : {}) },
  })
  const lancer = () => {
    const body = corps()
    if (commande) body.programme = { ...commande, rdc: body.programme?.rdc }
    else if (petits && maximum && (projet === 'social' || projet === 'collectif'))
      body.programme = { ...body.programme, mode: 'maximum', parts: { T1: 100 } }
    if (body.programme?.mode === 'maximum') body.hypotheses = { ...body.hypotheses, enveloppe: fourchette }
    if (secteur) body.hypotheses = { ...body.hypotheses, secteur_avap: secteur }
    retenir(undefined); garder(undefined)
    setRecette(body); setArchive(false); setRef(null); setStep(4)
    recherche.current?.abort()
    recherche.current = new AbortController()
    setPhase('')
    analyse.mutate({ body, signal: recherche.current.signal }, {
      onSuccess: ({ selection }) => setRecette(selection.demande),
    })
  }
  const resultat = retenue ?? (archive ? lecture.data : analyse.data?.selection.resultat)
  const variantes = resultat?.variantes?.filter(v => !v.absente) ?? []
  const active = ref ? variantes.find(v => v.ref === ref) : variantes.find(v => v.role === 'votre_programme') ?? variantes[0]

  const solution = recette && resultat && active ? { demande: recette, resultat, ref: active.ref } : undefined
  const base = useBasePrix(step === 5 && !resultat?.reserve_activite && !resultat?.reserve_sol && !resultat?.reserve_terrain ? solution : undefined)
  const prix = resultat?.reserve_activite || base.solution?.resultat.reserve_sol || base.solution?.resultat.reserve_terrain ? undefined : base.solution
  const planPrix = prix?.resultat.variantes?.find(v => v.ref === prix.ref && !v.absente)
  function choisir(cible: Solution) {
    if (!solution) return
    garder(solution)
    retenir(cible.resultat)
    setRef(cible.ref)
    setRecette(cible.demande)
    setPark(cible.demande.stationnement === 'sous_sol' ? 'ss' : 'air')
  }

  // À la première ouverture, montrer directement la révision retenue pour le prix.
  // Une sélection manuelle ou une archive garde son propre dessin.
  useEffect(() => {
    if (step === 5 && !archive && !retenue && !ref && base.surfaceRequise && prix &&
        recette?.programme?.mode === 'maximum') {
      choisir(prix)
    }
  }, [step, archive, retenue, ref, base.surfaceRequise, prix, recette])

  // quand l'analyse aboutit (ou échoue), l'écran de calcul laisse place à l'étude (ou au message).
  useEffect(() => { if (step === 4 && (analyse.isSuccess || analyse.isError)) setStep(analyse.isError ? 3 : 5) }, [analyse.isSuccess, analyse.isError, step])

  const contiguOk = sel.length > 0 && !!v?.contiguite.ok
  const peutContinuer = step === 3 && avecFourchette && !valideEnveloppe(fourchette) ? false : step === 1 ? (contiguOk && !valide.isFetching) : step === 2 ? !!projet && (!commande || commandeValide(commande)) : commande && !commandeValide(commande) ? false : (projet === 'foyers' || projet === 'collectif_villas') ? sel.every(i => i.startsWith('97411')) : projet === 'maisons' ? true : projet === 'lotissement' ? cible > 0 && !erreurContour && !lectureContour : (!usage || localValide) && (maximum || (total > 0 && valideSurfaces))

  // ── en-tête commun ──
  const titre = useMemo(() => {
    if (step === 5 && resultat?.entrees?.idus?.length) {
      const { idus, commune, zone } = resultat.entrees
      const refs = idus.length === 1 ? idus[0] : idus.map(id => id.replace(/^\d{8}([A-Z0-9]{2})0*(\d+)$/, '$1 $2')).join(' + ')
      const cad = resultat.perimetre?.cadastre
      return [refs, commune, zone && `zone ${zone}`, cad != null && `${fmtInt(cad)} m²`].filter(Boolean).join(' · ')
    }
    if (!v?.parcelles?.length) return sel.length ? sel.join(' + ') : 'Nouvelle étude'
    const p0 = v.parcelles[0]
    // Une parcelle : l'IDU (comme la maquette). Plusieurs : toutes les références citées « AX 255 + AX 256 ».
    const refs = v.parcelles.length === 1 ? sel[0] : v.parcelles.map((p) => `${p.section} ${Number(p.numero)}`).join(' + ')
    const zone = p0.zone_plu ? ` · zone ${p0.zone_plu}` : ''
    // Surface = contenance cadastrale totale de l'assiette (cf. fiche « terrain.contenance_totale_m2 »).
    const surf = v.union.aire_cadastrale_m2 ? ` · ${fmtInt(v.union.aire_cadastrale_m2)} m²` : ''
    return `${refs} · ${p0.commune}${zone}${surf}`
  }, [v, sel, step, resultat])

  const Entete = (
    <header className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
      {onClose && <Bouton niveau="secondaire" onClick={onClose}>← Fermer</Bouton>}
      <span className="font-display text-base font-semibold tracking-tight text-txt-hi">LA<span className="text-mint">BUSE</span></span>
      <span className="text-[11px] uppercase tracking-wide text-txt-mut">Docs · Étude de faisabilité</span>
      <span className="truncate text-sm font-medium text-txt-hi">{titre}</span>
      <nav className="flex w-full flex-wrap items-center gap-1.5 sm:ml-auto sm:w-auto">
        {ETAPES.map((nm, i) => {
          const k = (i + 1) as 1 | 2 | 3 | 4
          const cur = Math.min(step, 4)
          const act = k === cur, done = k < cur
          return (
            <button key={nm} type="button" disabled={!done}
              onClick={() => { if (done) setStep(k) }}
              className={`h-8 rounded-pill border px-3 text-[13px] ${act ? 'border-mint bg-mint text-mint-on' : done ? 'border-mint text-mint hover:bg-surface-3' : 'border-line-2 text-txt-mut'}`}>
              {k} · {nm}
            </button>
          )
        })}
        {step === 5 && (active || resultat?.lotissement || resultat?.hors_perimetre || resultat?.secteurs_avap?.capacites) && resultat?.revision_id && recette && (
          <Bouton niveau="secondaire" onClick={() => pdf.ouvrir(ETUDE_PDF_URL, 'etude-pdf', etudePdfInit({ ...recette, annexe_economique: undefined, scenario_ref: active?.ref, revision_id: resultat.revision_id }))}
            loading={!!pdf.enCours} loadingLabel="Préparation du PDF…">{base.surfaceRequise ? 'Exporter l’esquisse sous-sol' : 'Exporter le PDF ↓'}</Bouton>
        )}
        {base.surfaceRequise && prix && <Bouton niveau="secondaire" loading={!!pdf.enCours} loadingLabel="Préparation du PDF…"
          onClick={() => pdf.ouvrir(ETUDE_PDF_URL, 'etude-pdf', etudePdfInit({ ...prix.demande, scenario_ref: prix.ref, revision_id: prix.resultat.revision_id }))}>
          Exporter le PDF de la base de prix
        </Bouton>}
      </nav>
    </header>
  )

  // récapitulatif (colonne droite, étapes 1 à 3)
  const dash = '—'
  const recap: { k: string; v: string }[] = [
    { k: 'Parcelles', v: v?.parcelles?.length ? `${v.parcelles.map((p: any) => `${p.section} ${Number(p.numero)}`).join(' + ')} · ${v.parcelles[0].commune}` : dash },
    { k: 'Surface', v: v?.union.aire_cadastrale_m2 ? `${fmtInt(v.union.aire_cadastrale_m2)} m²` : dash },
    { k: 'Zone du PLU', v: v?.parcelles?.[0]?.zone_plu ?? dash },
    { k: 'Type de projet', v: projet ? PROJETS.find((p) => p.k === projet)!.label : dash },
    { k: 'Programme', v: commande ? 'Programme commandé' : projet === 'foyers' ? 'Studios et services communs' : projet === 'collectif_villas' ? 'Collectif et villas T4' : projet === 'maisons' ? 'Maisons T4' : maximum && projet !== 'lotissement' ? 'Capacité maximale' : total ? `${total} logement${total > 1 ? 's' : ''}` : dash },
    { k: 'Détail', v: commande ? texteCommande(commande) : !maximum && total ? PROG.filter((p) => cnt[p.k] > 0).map((p) => `${cnt[p.k]} ${p.k}`).join(' · ') : dash },
    { k: 'Stationnement', v: (projet === 'foyers' || projet === 'collectif_villas') ? 'Surface et sous-sol comparés' : projet === 'maisons' ? 'Surface' : maximum && projet !== 'lotissement' ? usage ? 'Surface et sous-sol comparés' : 'Quatre modes comparés' : step >= 3 ? (park === 'ss' ? 'Sous-sol, 1 niveau' : 'Aérien') : dash },
    { k: 'Places exigées', v: !maximum && total && places != null ? String(places) : 'À vérifier' },
  ]

  const RecapCol = (
    <aside className="flex w-full min-w-0 flex-col gap-3 md:w-[270px] md:shrink-0 lg:w-[300px]">
      <div className="rounded-md border border-line bg-surface-2 p-4">
        <div className="mb-2 text-[11px] uppercase tracking-wide text-txt-mut">Récapitulatif</div>
        <dl className="divide-y divide-line">
          {recap.map((r) => (
            <div key={r.k} className="flex items-center justify-between gap-3 py-2">
              <dt className="text-sm text-txt-mut">{r.k}</dt>
              <dd className={`text-right text-sm ${r.v === dash ? 'text-txt-mut' : 'font-medium text-txt-hi'}`}>{r.v}</dd>
            </div>
          ))}
        </dl>
      </div>
      {step === 3 && avecFourchette && <Reglages valeur={fourchette} changer={setFourchette} />}
      <div className="flex gap-2">
        <Bouton niveau="secondaire" onClick={() => setStep((s) => (s > 1 ? ((s - 1) as 1 | 2 | 3) : s))} disabled={step === 1}>Retour</Bouton>
        <Bouton niveau="primaire" className="flex-1" disabled={!peutContinuer}
          onClick={() => { if (!peutContinuer) return; step === 3 ? lancer() : setStep((s) => ((s + 1) as 2 | 3)) }}>
          {step === 3 ? 'Analyser' : 'Continuer'}
        </Bouton>
      </div>
      {analyse.isError && <p className="text-sm text-coral">{messageEtudeErreur(analyse.error)}</p>}
    </aside>
  )

  // ── rendu ──
  return (
    <div className="flex min-h-full flex-col bg-bg text-txt">
      {Entete}
      {step === 1 && <EtapeParcelles {...{ sel, setSel, v, valide, geo1, RecapCol }} />}
      {step === 2 && <EtapeProjet {...{ projet, RecapCol, avap, secteur }}
        setProjet={(t: ProjetK) => { if (t !== projet) { setCommande(undefined); setPetits(false) }; setProjet(t) }}
        saisie={projet && ['collectif','social','etudiante','senior','collectif_villas'].includes(projet) &&
          <ProgrammeCommande projet={projet} valeur={commande} choisir={p => { setCommande(p); if (p) setMaximum(true) }} />}
        choisirSecteur={(secteur: string) => declarer({ terrain: cleTerrain, secteur })} />}
      {step === 3 && projet === 'foyers' && <section className="grid gap-5 p-6 md:grid-cols-2">
        <div><h2 className="text-xl font-semibold">Capacité en foyers</h2>
          <p>Hypothèse de départ · un module de studio réservé aux services communs au rez-de-chaussée. Le reste est étudié en studios.</p>
          <p>Accessibilité, besoins de chaque foyer et statut médico-social à vérifier. Services, commerces et bureaux hors chiffrage.</p>
          {!sel.every(i => i.startsWith('97411')) && <p role="alert">Barème vérifié uniquement à Saint-Denis.</p>}
        </div>{RecapCol}
      </section>}
      {step === 3 && projet === 'collectif_villas' && <section className="grid gap-5 p-6 md:grid-cols-2">
        <div><h2 className="text-xl font-semibold">Capacité en collectif et villas</h2>
          <p>Le calcul cherche des villas de plain-pied ou à étage selon la hauteur autorisée autour des bâtiments collectifs, sans division. Les accès individuels restent à étudier.</p>
          <p>{commande ? texteCommande(commande) : "Répartition indicative du collectif · 30 % de T2, 40 % de T3, 30 % de T4."}</p>
          {!sel.every(i => i.startsWith('97411')) && <p role="alert">Barème commun vérifié seulement à Saint-Denis. Choisissez une autre opération.</p>}
        </div>{RecapCol}
      </section>}
      {step === 3 && projet === 'maisons' && <section className="grid gap-5 p-6 md:grid-cols-2">
        <div><h2 className="text-xl font-semibold">Capacité en maisons T4</h2>
          <p>La recherche compare des maisons isolées et jumelées, de plain-pied ou à étage avec escalier intérieur à étudier, sur une unité foncière sans division.</p>
          <p className="mt-2">Le nombre de maisons est limité aux plans avec stationnement en surface. Les accès individuels et les jardins restent à étudier.</p>
        </div>{RecapCol}
      </section>}
      {step === 3 && projet === 'lotissement' && <div className="flex min-w-0 flex-1 flex-col gap-4 p-3 md:flex-row md:gap-6 md:p-6">
        <section className="flex-1 space-y-4">
          <h1 className="text-xl font-semibold">Quel périmètre faut-il diviser ?</h1>
          <p>Sans fichier, l’étude prend toute la partie résidentielle compatible. Une surface seule ne définit pas la limite du projet.</p>
          <label className="block">Surface visée par lot en m²
            <input className="ml-3 w-28 rounded border border-line bg-surface-2 p-2" type="number" min="1" value={cible || ''} onChange={e => setCible(Number(e.target.value))} />
          </label>
          <label className="block">Contour facultatif · un polygone GeoJSON en WGS84
            <input className="mt-2 block" type="file" accept=".geojson,.json" disabled={lectureContour} onChange={async e => {
              const fichier = e.target.files?.[0]
              e.target.value = ''
              if (!fichier) return
              setLectureContour(true)
              try {
                if (fichier.size > 2000000) throw Error()
                const data = JSON.parse(await fichier.text())
                const g = data.type === 'Feature' ? data.geometry : data
                if (g?.type !== 'Polygon' || !Array.isArray(g.coordinates) || data.crs) throw Error()
                setContour(g); setErreurContour('')
              } catch { setErreurContour('Fichier invalide. Choisir un polygone GeoJSON WGS84 de moins de 2 Mo ou revenir au périmètre complet.') }
              finally { setLectureContour(false) }
            }} />
          </label>
          <p className="text-mint">{contour ? 'Contour importé · inclusion contrôlée au calcul' : 'Périmètre résidentiel complet'}</p>
          {erreurContour && <p role="alert" className="text-coral">{erreurContour}</p>}
          {(contour || erreurContour) && <Bouton onClick={() => { setContour(undefined); setErreurContour('') }}>Revenir au périmètre complet</Bouton>}
        </section>{RecapCol}
      </div>}
      {step === 3 && projet !== 'maisons' && projet !== 'foyers' && projet !== 'collectif_villas' && projet !== 'lotissement' && <section className="px-6 pt-4">
        <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
          <label>Rez-de-chaussée <select className="rounded border border-line bg-surface-2 p-2" value={usage}
            onChange={e => setUsage(e.target.value as typeof usage)}>
            <option value="">Logements seuls</option><option value="commerce">Commerce</option>
            <option value="bureaux">Bureaux</option><option value="local_commun">Local commun</option>
          </select></label>
          {usage && <label>Surface minimale du local (m²) <input className="w-24 rounded border border-line bg-surface-2 p-2"
            type="number" step="any" min="0" value={surfaceLocal} onChange={e => setSurfaceLocal(e.target.value)} /></label>}
          {usage && <p className="w-full">{!localValide ? 'Précisez la surface du local pour continuer.' :
            'Le local remplace des modules entiers. Bilan des logements avec parking si le barème est établi. Local hors chiffrage.'}</p>}
        </div>
        <label><input type="checkbox" checked={maximum} disabled={!!commande} onChange={e => setMaximum(e.target.checked)} /> Rechercher la capacité maximale</label>
        {commande && <p>{texteCommande(commande)} · Répartition à cinq points près. Modification à l’étape Projet.</p>}
        {maximum && !commande && (projet === 'collectif' || projet === 'social') &&
          <div className="my-3 flex gap-4">
            <label><input type="radio" name="profil" checked={!petits} onChange={() => setPetits(false)} /> Mélange équilibré</label>
            <label><input type="radio" name="profil" checked={petits} onChange={() => setPetits(true)} /> Maximum de logements · 100 % T1</label>
          </div>}
        {maximum && !commande && !petits && <p>Meilleure capacité dessinée pour la répartition suivante : {projet === 'etudiante' || projet === 'senior' ? '100 % studios' : '30 % T2, 40 % T3, 30 % T4'}. Les contrôles du plan précisent les réserves.</p>}
      </section>}
      {step === 3 && projet !== 'maisons' && projet !== 'foyers' && projet !== 'collectif_villas' && projet !== 'lotissement' && maximum && <div className="p-4">{RecapCol}</div>}
      {step === 3 && projet !== 'maisons' && projet !== 'foyers' && projet !== 'collectif_villas' && projet !== 'lotissement' && !maximum && <EtapeProgramme {...{ cnt, setCnt, srf, setSrf, setExt, valideSurfaces, surfOf, varOf, modifiee, total, shabVarangues, places, projet, park, setPark, pctAffiche, setPctAffiche, jauge, statioData: saisie === programme ? statio.data : undefined, RecapCol }} />}
      {step === 4 && <EcranCalcul maximum={projet === 'foyers' || projet === 'collectif_villas' || projet === 'maisons' || (maximum && projet !== 'lotissement')} attente={attente ?? (phase || null)} commune={v?.parcelles?.[0]?.commune} zone={v?.parcelles?.[0]?.zone_plu} total={projet === 'lotissement' ? null : total} onAnnuler={() => { recherche.current?.abort(); analyse.reset(); setStep(3) }} />}
      {step === 5 && pdf.erreur && <p role="alert" className="p-3 text-coral">{pdf.erreur}</p>}
      {step === 5 && archive && !rouvrir?.revision_id && <p className="p-3 text-amber">Ancien dossier. Dernier calcul disponible pour ces paramètres, version d’origine non garantie.</p>}
      {step === 5 && archive && lecture.isLoading && <p className="p-6">Ouverture de l’étude enregistrée…</p>}
      {step === 5 && (lecture.isError && archive || (resultat && !active && !resultat.lotissement)) && <div role="alert" className="p-6">
        {resultat?.revision_id && <p className="mb-2 text-xs text-txt-mut">Révision {resultat.revision_id}</p>}
        <p>{resultat?.repli_sous_sol && resultat.message?.includes('la variante tient')
          ? 'Cette révision comporte un essai en sous-sol. Relancez le calcul pour vérifier la répartition des logements demandés.'
          : resultat?.message || 'Cette version est indisponible. Aucun calcul de remplacement n’a été lancé.'}</p>
        <Enveloppe estimation={resultat?.enveloppe} />
        {resultat?.secteurs_avap?.capacites && <section className="mt-4 max-w-4xl overflow-auto">
          <h2 className="font-semibold">Capacité selon le secteur</h2>
          {resultat.secteurs_avap.capacites.some(l => l.enveloppe) && <p>Capacité selon l’enveloppe réglementaire en logements · estimation, non dessinée. Aucun prix sans secteur établi.</p>}
          <p className="my-2 text-sm">Point bas de la voie {resultat.secteurs_avap.voie_supposee ? 'supposée, alignement à confirmer' : ''}
            {' · '}{resultat.secteurs_avap.voie_m == null ? 'non mesuré' : fmtDec(resultat.secteurs_avap.voie_m, 2) + ' m'} · {resultat.secteurs_avap.source_relief}</p>
          <table className="w-full text-left text-sm"><thead><tr>{['Secteur','Enveloppe estimée','Plan dessiné','Clos estimé','Places','Égout / plafond','Sommet / plafond'].map(x => <th className="p-2" key={x}>{x}</th>)}</tr></thead>
          <tbody>{resultat.secteurs_avap.capacites.map(l => <tr key={l.secteur} className="border-t border-line">
            <th className="p-2">{l.secteur}</th><td className="min-w-64"><Enveloppe compact estimation={l.enveloppe} plan={l.logements} /></td>{l.logements == null ? <td colSpan={5}>{l.motif}</td> : <>
            <td>{l.logements}</td><td>{fmtDec(l.surface_m2!, 1)} m²</td><td className="min-w-36">{l.places}{l.parking && <div className="text-xs">{l.parking}</div>}</td>
            <td>{fmtDec(l.egout_m!, 2)} / {l.he} m</td><td>{fmtDec(l.sommet_m!, 2)} / {l.h} m</td></>}
          </tr>)}</tbody></table>
          {resultat.secteurs_avap.capacites.map(l => l.plan_parking && <PlansStationnement key={l.secteur}
            secteur={l.secteur} plan={l.plan_parking} alternative={l.alternative} />)}
          <p className="mt-3 text-sm text-amber">{resultat.secteurs_avap.precisions}</p>
          <button type="button" className="my-2 text-mint underline" onClick={() => setStep(2)}>Revoir le secteur déclaré</button>
        </section>}
        {resultat?.secteurs_avap && <details className="my-4 text-sm">
          <summary className="cursor-pointer">{resultat.secteurs_avap.secteur ? 'Voir les plafonds du secteur déclaré' : 'Voir les six secteurs et leurs règles'}</summary>
          {resultat.secteurs_avap.lignes.map(ligne => <p className="mt-2" key={ligne}>{ligne}</p>)}
          {resultat.secteurs_avap.capacites?.map(l => l.detail && <p className="my-2" key={l.secteur}>{l.secteur} · {l.detail}</p>)}
          {!resultat.secteurs_avap.capacites && <p className="my-2">{resultat.secteurs_avap.precisions}</p>}
          <a className="underline" target="_blank" rel="noreferrer" href={resultat.secteurs_avap.plu}>PLU Uavap.6 à 13, p. 28-29</a>
          {' · '}<a className="underline" target="_blank" rel="noreferrer" href={resultat.secteurs_avap.avap}>AVAP de 2013, p. 56-65</a>
        </details>}
        {resultat?.repli_sous_sol && <Bouton onClick={() => { setPark('ss'); setStep(3) }}>Reprendre le programme en sous-sol</Bouton>}
        <Bouton onClick={() => setStep(1)}>Revoir les parcelles</Bouton>
      </div>}
      {step === 5 && resultat?.lotissement && <>
        <div className="flex items-center justify-between p-4">
          <p>{resultat.lotissement.contour_importe ? 'Contour importé' : 'Périmètre résidentiel'} · {fmtInt(resultat.lotissement.assiette_m2)} m² étudiés</p>
          <Bouton onClick={() => setStep(3)}>Modifier le périmètre</Bouton>
        </div>
        <LotissementResultat lot={resultat.lotissement} />
      </>}
      {step === 5 && active && <section aria-label="Résultat principal" className="mx-4 mt-4 rounded-md border border-line bg-surface-2 p-4">
        <Enveloppe estimation={resultat?.enveloppe} plan={active.decision?.coherent === false ? null : active.resume.logements} />
        {!resultat?.reserve_activite && resultat?.comparaison_terrain && active.role === 'votre_programme' && <ComparaisonTerrain bilan={resultat.comparaison_terrain} />}
        {resultat?.reserve_activite && <p role="alert">{resultat.reserve_activite}</p>}
        {active.programme.rdc_activite?.stationnement && <details><summary>Local hors chiffrage · stationnement inclus</summary>{active.programme.rdc_activite.stationnement} Destination et accès à vérifier.</details>}
        {projet === 'foyers' && active.programme.rdc_activite && <p>Services communs au RDC · {fmtDec(active.programme.rdc_activite.surface_m2, 1)} m² réservés. Bilan des studios seuls. Services, commerces et bureaux hors chiffrage. Accessibilité à vérifier.</p>}
        {resultat?.reserve_terrain ? <>
          <h2 className="font-semibold">Capacité sur le terrain non établie</h2>
          <p role="alert">{resultat.reserve_terrain}</p>
        </> : resultat?.reserve_sol ? <>
          <h2 className="font-semibold">Capacité réglementaire non établie</h2>
          <p role="alert">{resultat.reserve_sol.message}</p>
          {active.conditions_sol && <details>
            <summary>Voir les limites du dessin</summary>
            <p>Pour conserver ce plan, l’emprise autorisée doit atteindre au moins {fmtDec(active.conditions_sol.ces_min_pct, 1)} %.
              Le sol disponible permet au plus {fmtDec(active.conditions_sol.permeabilite_max_pct, 1)} % de perméabilité avant aménagements.</p>
          </details>}
        </> : <>
        {resultat?.reserve_activite ? <h2 className="font-semibold">{active.programme.rdc_activite ? <>{active.resume.logements} logements · {active.programme.rdc_activite.usage === 'local_commun' ? 'local commun' : active.programme.rdc_activite.usage} · {fmtDec(active.programme.rdc_activite.surface_m2, 1)} m² réservés au RDC</> : 'Local non démontré au plan'}</h2> : <>
        <h2 className="font-semibold">Résultat principal pour le prix</h2>
        {planPrix && prix && planPrix.decision?.coherent && planPrix.decision.plan === planPrix.resume.logements
          ? <p>{fmtInt(planPrix.resume.logements)} logements · {planPrix.stationnement?.mode === 'aerien' ? 'stationnement en surface' : planPrix.stationnement?.mode === 'rdc' ? 'stationnement sous immeuble' : planPrix.stationnement?.mode === 'sous_sol' ? 'stationnement en sous-sol' : 'mode de stationnement à préciser'} · révision {prix.resultat.revision_id?.slice(3, 11)}</p>
          : <p>{base.recherche.isFetching ? 'Le plan de stationnement en surface est en cours de calcul.' : 'Aucun effectif vérifié pour le prix.'}</p>}
        </>}
        {planPrix?.stationnement?.prix_sous_reserve && <p className="text-amber">Sous-sol · rampe d'accès à confirmer par l'architecte{planPrix.stationnement.places_niveau_moins2 ? ' · liaison au second niveau à étudier' : ''}</p>}
        {!!planPrix?.stationnement?.places_sous_immeuble && <p>{planPrix.stationnement.places_sous_immeuble} places au RDC sous le bâtiment · poteaux et hauteur libre à confirmer.</p>}
        </>}
        {!archive && analyse.data && analyse.data.essais.length > 1 && <details>
          <summary className="cursor-pointer text-mint">Comparer les stationnements</summary>
          {analyse.data.essais.map(essai => {
            const plan = surPlan(essai)
            return <button className="mr-3 my-2 rounded-md border border-line p-2" key={nomParking(essai.demande)}
              disabled={!plan || essai.resultat.revision_id === resultat?.revision_id}
              onClick={() => choisir(essai)}>{nomParking(essai.demande)} · {essai.resultat.reserve_terrain ? 'terrain non démontré' : plan ? plan.resume.logements + ' logements' : 'aucun plan'}</button>
          })}
        </details>}
        {resultat?.terrain?.voie_hypothese && <p className="text-amber">Voie supposée · alignement à confirmer</p>}
        {base.surfaceRequise && <p className="text-sm text-txt-mut">Le dessin en sous-sol est une variante secondaire. Son accès reste à démontrer.</p>}
      </section>}
      {step === 5 && resultat && active && solution && <EcranEtude payload={resultat} variante={active} selectionner={setRef} onModifier={() => setStep(commande ? 2 : 3)}
        comparaison={<Comparer key={JSON.stringify([resultat.revision_id, active.ref])} actuel={solution} base={base} autre={autre} garder={garder} choisir={choisir} />}
        bilan={prix && planPrix ? <BilanVariante key={JSON.stringify([prix.resultat.revision_id, prix.ref, prix.demande.annexe_economique])}
          solution={prix} enSurface={base.surfaceRequise} enCours={!!pdf.enCours}
          exporter={h => pdf.ouvrir(ETUDE_PDF_URL, 'etude-pdf', etudePdfInit({ ...prix.demande,
            revision_id: h.revision_id, scenario_ref: h.scenario_ref, annexe_economique: h }))}
          ouvrir={onBilan && prix.resultat.entrees.idus.length === 1 && planPrix.decision?.coherent && planPrix.decision.plan === planPrix.resume.logements && prix.resultat.revision_id
            ? () => onBilan({ ref: prix.resultat.revision_id + ' · ' + planPrix.role_label, logements: planPrix.resume.logements,
              par_type: planPrix.programme.par_type, sdp_m2: planPrix.resume.sdp_m2, shab_m2: planPrix.programme.surface_tenue_m2 }, prix.resultat.entrees.idus) : undefined} />
          : <p className="text-sm text-txt-mut">{resultat?.reserve_activite ? 'Bilan indisponible pour le programme mixte.' : resultat?.reserve_terrain ? 'Bilan indisponible sans implantation adaptée au terrain.' : resultat?.reserve_sol ? 'Bilan indisponible tant que les règles du sol restent à vérifier.' : 'Bilan en attente du plan en surface.'}</p>}
      />}
    </div>
  )
}

// ── Étape 1 — Parcelles ─────────────────────────────────────────────────────────────────────────────
function EtapeParcelles({ setSel, v, valide, geo1, RecapCol }: any) {
  const ajouter = (idu: string) => setSel((xs: string[]) => (xs.includes(idu) || xs.length >= 8 ? xs : [...xs, idu]))
  const retirer = (idu: string) => setSel((xs: string[]) => xs.filter((x: string) => x !== idu))
  const features = (geo1.data ?? []).filter(Boolean)
  // AVANT le calcul, le moteur sert déjà (sans nouveau calcul) : la ZONE CONSTRUCTIBLE (gabarit) et la
  // PENTE (fiche). L'espace boisé et le PPR, eux, ne sont chiffrés que par l'étude → dits « après calcul ».
  const idu0: string | undefined = v?.parcelles?.[0]?.idu
  const gab = useQuery({ queryKey: ['ecran-gab', idu0], queryFn: () => getGabarit(idu0!), enabled: !!idu0, staleTime: 300_000, retry: false })
  const fiche = useQuery({ queryKey: ['ecran-fiche', idu0], queryFn: () => getFiche(idu0!), enabled: !!idu0, staleTime: 300_000, retry: false })
  const g = gab.data
  const penteDeg: number | null = (fiche.data as any)?.terrain?.pente_moy_deg ?? null
  const zcPct = g?.zoneImplantationM2 && g?.surfaceParcelleM2 ? Math.round((g.zoneImplantationM2 / g.surfaceParcelleM2) * 100) : null
  const multi = (v?.parcelles?.length ?? 0) > 1
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-4 p-3 md:flex-row md:gap-6 md:p-6">
      <div className="min-w-0 flex-1">
        <h1 className="text-2xl font-semibold text-txt-hi">Sur quelles parcelles porte l'étude ?</h1>
        <p className="mt-1 text-sm text-txt-mut">Jusqu'à 8 parcelles qui se touchent. L'étude se fait toujours sur terrain nu.</p>
        <div className="mt-4 flex flex-wrap items-center gap-2 rounded-md border border-line bg-surface-2 p-2">
          {(v?.parcelles ?? []).map((p: any) => (
            <span key={p.idu} className="inline-flex items-center gap-1.5 rounded-pill border border-mint bg-mint-bg px-3 py-1 text-sm text-txt-hi">
              {p.section} {Number(p.numero)} · {p.commune}
              <button type="button" onClick={() => retirer(p.idu)} className="text-txt-mut hover:text-coral" aria-label="Retirer">×</button>
            </span>
          ))}
          <div className="min-w-0 grow basis-56">
            <ParcelInput onPick={ajouter} placeholder="Ajouter une référence cadastrale ou une adresse" viderApresPick withCarte={false} />
          </div>
        </div>
        {valide.isFetching && <div className="mt-4"><Chargement variant="bloc" label="Vérification de l'assiette" /></div>}
        {v && !v.contiguite.ok && v.contiguite.message && (
          <p className="mt-3 rounded-md border border-coral-bg bg-coral-bg px-3 py-2 text-sm text-coral">{v.contiguite.message}</p>
        )}
        {features.length > 0 && (
          <div className="mt-4 rounded-md border border-line bg-surface-1 p-3">
            <PlanParcelle features={features} zoneConstructible={multi ? undefined : (g?.zoneImplantationGeoJSON ?? undefined)} />
            <p className="mt-2 text-[11px] text-txt-mut">Contour et longueur des côtés d'après la géométrie cadastrale{g?.zoneImplantationGeoJSON && !multi ? ', zone constructible d\'après le gabarit réglementaire' : ''}. Le PPR et l'espace boisé apparaissent une fois le calcul fait.</p>
          </div>
        )}

        {/* Quatre chiffres servis AVANT le calcul : zone constructible (gabarit) + pente (fiche). */}
        {!multi && (g?.zoneImplantationM2 != null || penteDeg != null) && (
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {g?.zoneImplantationM2 != null && (
              <Chiffre1 val={`${fmtInt(g.zoneImplantationM2)} m²`} lib="Gabarit avant démolition" sub={zcPct != null ? `${zcPct} % de ${fmtInt(g.surfaceParcelleM2!)} m² de référence` : undefined} />
            )}
            {g?.plafondEmpriseM2 != null && (
              <Chiffre1 val={`${fmtInt(g.plafondEmpriseM2)} m²`} lib="Emprise au sol max" sub="plafond du gabarit" />
            )}
            {penteDeg != null && (
              <Chiffre1 val={`${fmtDec(penteDeg, 1)}°`} lib="Pente moyenne" sub={(fiche.data as any)?.terrain?.pente_max_deg != null ? `max ${fmtDec((fiche.data as any).terrain.pente_max_deg, 0)}°` : undefined} />
            )}
            {g?.batiEmpriseM2 != null && g.batiEmpriseM2 > 0 && (
              <Chiffre1 val={`${fmtInt(g.batiEmpriseM2)} m²`} lib="Bâti existant" sub="supposé démoli" />
            )}
          </div>
        )}

        {/* « Aussi à savoir » — ce qui est servi, et le renvoi EBC/PPR après calcul. */}
        {!multi && v?.parcelles?.length > 0 && (
          <div className="mt-4 rounded-md border border-line bg-surface-2 p-4 text-sm">
            <div className="mb-2 text-[11px] uppercase tracking-wide text-txt-mut">Aussi à savoir</div>
            <ul className="space-y-1 text-txt-mut">
              <li>Surface de la parcelle : <span className="text-txt-hi">{fmtInt(v.union.aire_cadastrale_m2)} m²</span>{v.union.surface_reelle_m2 ? <> · aire géométrique {fmtInt(v.union.surface_reelle_m2)} m²</> : null}.</li>
              <li>L'étude se fait sur terrain nu{g?.batiEmpriseM2 && g.batiEmpriseM2 > 0 ? <> (bâti existant {fmtInt(g.batiEmpriseM2)} m² supposé démoli)</> : null}.</li>
              <li className="text-amber">L'espace boisé classé et la zone du PPR sont chiffrés par l'étude : ils apparaissent après le calcul.</li>
            </ul>
          </div>
        )}
        {v?.parcelles?.[0]?.regles_plu?.length > 0 && (
          <div className="mt-4">
            <div className="mb-1 text-[11px] uppercase tracking-wide text-txt-mut">Règles clés du PLU · {v.parcelles[0].commune} · zone {v.parcelles[0].zone_plu}</div>
            <ul className="divide-y divide-line rounded-md border border-line bg-surface-2">
              {v.parcelles[0].regles_plu.map((r: any, i: number) => (
                <li key={i} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                  <span className="text-txt">{r.nom}</span>
                  <span className="flex shrink-0 items-center gap-3 whitespace-nowrap">
                    <span className="text-[11px] text-txt-mut">{r.article ? `${r.article}${r.page_pdf ? ` · p. ${r.page_pdf}` : ''}` : ''}</span>
                    {r.valeur != null && <span className="font-mono text-txt-hi">{`${fmtDec(r.valeur, r.valeur % 1 ? 1 : 0)} ${r.unite ?? ''}`}</span>}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      {RecapCol}
    </div>
  )
}

// Ligne sous les vues aérienne / dans la ville : rappel « volume de principe » + source IGN des voisins,
// et le rappel d'implantation étagée s'il est actif (affiché aussi dans ces vues).
function ComparaisonTerrain({ bilan }: { bilan: NonNullable<EtudePayload['comparaison_terrain']> }) {
  const { maximum_reglementaire: plat, capacite_terrain: reel, rouge_m2: rouge } = bilan
  if (plat == null) return null
  const depassement = bilan.initial.some(c => c.a_plat?.some(h => !h.conforme))
  const resume = (mesures: typeof bilan.initial[number]['a_plat']) => mesures?.map(h =>
    h.point + ' aval ' + fmtDec(h.hauteur_aval_m, 2) + ' m sur ' + fmtDec(h.plafond_m, 2) + ' m' + (h.conforme ? '' : ' · non conforme')
  ).join(' · ')
  return <div className="mb-2 text-sm">
    <p><strong>Terrain · {reel == null ? 'non établi' : fmtInt(reel) + ' logements'}</strong> · {bilan.avant_tri ? 'Dessin à plat avant exclusion TRI, hors prix' : 'Maximum réglementaire trouvé à plat'} · {fmtInt(plat)} logements</p>
    {depassement && <p>Le plan initial dépasse la hauteur autorisée en aval. {reel == null ? 'Aucun plan conforme démontré.' : 'Le calcul retient le plan adapté au terrain.'}</p>}
    {rouge > 0 && <p>Le périmètre de risque exclut {fmtDec(rouge, 1)} m² dans les deux calculs.</p>}
    {bilan.bleu_m2 > 0 && <p>Zone bleue · prescriptions du PPR à respecter. {bilan.hors_bleu == null ? 'Consulter les contrôles par ouvrage' : fmtInt(bilan.hors_bleu) + ' logements trouvés hors bleu avant étude de la rampe'}.</p>}
      {bilan.distance_critique && <p>Distance {bilan.distance_critique.a} – {bilan.distance_critique.b} · {fmtDec(bilan.distance_critique.distance_m, 3)} m pour {fmtDec(bilan.distance_critique.minimum_m, 3)} m exigés · marge {fmtDec(bilan.distance_critique.marge_m, 3)} m ({bilan.distance_critique.article}).</p>}
    <details>
      <summary className="cursor-pointer text-mint">Voir le détail du relief</summary>
      <p>Comparaison à stationnement identique. {bilan.hypothese}</p>
      {bilan.disposition && <p>{bilan.disposition === 'parallele' ? 'Implantation dans des bandes de niveau.' : 'Ailes orientées selon les replats du terrain.'}</p>}
      {bilan.retenu.map(c => c.pente_toit_pct != null && c.faitage_m != null && <p key={'toit-' + c.ref}>
        {c.ref} · Toit à {c.croupes ? 'quatre versants, croupes à 100 %, pans principaux' : 'deux versants'} de {fmtDec(c.pente_toit_pct, 2)} % · faîtage à {fmtDec(c.faitage_m, 2)} m du RDC.
        La hauteur réglementaire est mesurée depuis le terrain au droit de chaque versant.
      </p>)}
      {bilan.initial.map(c => <p key={'plat-' + c.ref}>Plan à plat · {c.ref} · {resume(c.a_plat)} · dénivelé {fmtDec(c.denivele_m, 2)} m pour {fmtDec(c.seuil_m, 2)} m admissibles dans cette hypothèse · {c.article}{c.page ? ' p. ' + c.page : ''}</p>)}
      {bilan.retenu.map(({ ref, prospect_limite: p }) => p && <p key={'prospect-' + ref}>
        {ref} · Sommet à la cote {fmtDec(p.sommet_altim_m, 2)} m pour une cote maximale de {fmtDec(p.plafond_altim_m, 2)} m.
        Limite voisine à la cote {fmtDec(p.limite_altim_m, 2)} m, à {fmtDec(p.distance_m, 2)} m du bâtiment · {p.article} p. {p.page_pdf}
      </p>)}
      {bilan.retenu.map(c => <p key={'reel-' + c.ref}>Plan retenu · {c.ref} · {resume(c.hauteurs)} · déblai {fmtDec(c.deblai_m, 2)} m · remblai {fmtDec(c.remblai_m, 2)} m. {c.plancher_ppr_m != null && c.rdc_m != null && <>Plancher retenu {fmtDec(c.rdc_m, 2)} m · minimum de calcul PPR {fmtDec(c.plancher_ppr_m, 2)} m. </>}{c.definition} · {c.source}</p>)}
    </details>
  </div>
}

function ParkingSousGradins({ mesure }: { mesure: NonNullable<NonNullable<EtudeVariante['gradins']>['sous_sol_initial']> }) {
  const bas = mesure.sous_vehicule_m2 > 0
  return <details className="my-2 text-sm" data-comparaison-planchers>
    <summary className="cursor-pointer">Parking initial sous les gradins · {fmtDec(mesure.minimum_m, 2)} m entre planchers au point le plus bas</summary>
    <p>Cette mesure compare le niveau −1 du plan initial aux seuls planchers qui le recouvrent.
      L’épaisseur de dalle, les poutres et les réseaux réduisent la hauteur libre.</p>
    {bas && <p>Sur {fmtDec(mesure.sous_vehicule_m2, 1)} m², l’intervalle est inférieur à la hauteur à vide du véhicule
      ({fmtDec(mesure.hauteur_vehicule_m, 3)} m). Places entièrement dans cette zone · {mesure.places_entieres}.
      {' '}<a className="text-mint underline" href={mesure.source}>Cote H du véhicule</a>.</p>}
  </details>
}

function NoteVue({ etagee, plat }: { etagee: boolean; plat?: boolean }) {
  return (
    <>
      <p className="mt-2 text-[11px] text-txt-mut">Volume de principe. Bâtiments voisins : IGN.{plat ? ' Terrain représenté à plat.' : ''}</p>
      {etagee && <p className="mt-1 text-[12px] text-amber">Implantation étagée à confirmer : la maquette montre le volume sans les décrochements, voir la coupe.</p>}
    </>
  )
}

function Chiffre1({ val, lib, sub }: { val: string; lib: string; sub?: string }) {
  return (
    <div className="rounded-md border border-line bg-surface-2 p-3">
      <div className="font-mono text-xl text-txt-hi">{val}</div>
      <div className="mt-0.5 text-[11px] uppercase tracking-wide text-txt-mut">{lib}</div>
      {sub && <div className="text-[11px] text-txt-mut">{sub}</div>}
    </div>
  )
}

// ── Étape 2 — Projet ────────────────────────────────────────────────────────────────────────────────
function EtapeProjet({ projet, setProjet, RecapCol, avap, secteur, choisirSecteur, saisie }: any) {
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-4 p-3 md:flex-row md:gap-6 md:p-6">
      <div className="min-w-0 flex-1">
        <h1 className="text-2xl font-semibold text-txt-hi">Quel type de projet ?</h1>
        {avap && <label className="my-3 block text-sm">Secteur indiqué sur le plan de l’AVAP de Saint-Denis
          <select className="ml-2 rounded border border-line-2 bg-surface-2 p-2" value={secteur}
            onChange={e => choisirSecteur(e.target.value)}>
            <option value="">Secteur inconnu</option>
            {['S1', 'S2', 'S3', 'S4', 'S5', 'S6'].map(s => <option key={s}>{s}</option>)}
          </select>
          <span className="mt-1 block text-txt-mut">En capacité maximale collective, laissez le secteur inconnu pour comparer les six hypothèses.</span>
        </label>}
        <p className="mt-1 text-sm text-txt-mut">Le type change les règles appliquées, en particulier le stationnement.</p>
        <p className="mt-2 text-sm text-txt-mut">Pour un commerce ou des bureaux, précisez la surface à l’étape Programme.</p>
        <div className="mt-4 grid grid-cols-2 gap-3">
          {PROJETS.map((p) => {
            const on = projet === p.k
            return (
              <button key={p.k} type="button" disabled={p.horsMaquette}
                onClick={() => !p.horsMaquette && setProjet(p.k)}
                className={`rounded-md border p-4 text-left ${on ? 'border-mint bg-mint text-mint-on' : 'border-line-2 bg-surface-2 hover:bg-surface-3'} ${p.horsMaquette ? 'opacity-50' : ''} ${p.k === 'lotissement' ? 'col-span-2' : ''}`}>
                <div className="flex items-center justify-between">
                  <span className={`font-medium ${on ? 'text-mint-on' : 'text-txt-hi'}`}>{p.label}</span>
                  {p.horsMaquette && <span className="text-[11px] text-txt-mut">hors maquette</span>}
                </div>
                <p className={`mt-1 text-sm ${on ? 'text-mint-on/80' : 'text-txt-mut'}`}>{p.desc}</p>
                <p className={`mt-1 text-[12px] ${on ? 'text-mint-on/70' : 'text-txt-mut'}`}>{p.park}</p>
              </button>
            )
          })}
        </div>
        {saisie}
      </div>
      {RecapCol}
    </div>
  )
}

// ── Étape 3 — Programme ─────────────────────────────────────────────────────────────────────────────
function ChampSurface({ label, valeur, minimum, modifie, changer }: {
  label: string; valeur: number; minimum: number; modifie: boolean; changer: (v: number) => void
}) {
  const [texte, setTexte] = useState(String(valeur).replace('.', ','))
  useEffect(() => {
    if (valeur >= 0 && Number(texte.replace(',', '.')) !== valeur) setTexte(String(valeur).replace('.', ','))
  }, [valeur])
  const n = Number(texte.replace(',', '.'))
  const ok = /^\d+(?:[.,]\d{0,3})?$/.test(texte) && n >= minimum && n < 10000
  return <label className="inline-flex items-center gap-1">
    <input aria-label={label} inputMode="decimal" value={texte} aria-invalid={!ok}
      onChange={e => {
        const t = e.target.value
        if (!/^\d*(?:[.,]\d{0,3})?$/.test(t)) return
        setTexte(t)
        const v = Number(t.replace(',', '.'))
        changer(/[0-9]/.test(t) && v >= minimum && v < 10000 ? v : -1)
      }}
      onBlur={() => { if (valeur >= 0) setTexte(String(valeur).replace('.', ',')) }}
      onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur() }}
      className={`h-8 w-20 rounded-md border bg-surface-1 text-center font-mono ${!ok ? 'border-coral text-coral' : modifie ? 'border-mint text-mint' : 'border-line-2 text-txt-hi'}`} /> m²
  </label>
}

function EtapeProgramme({ cnt, setCnt, srf, setSrf, setExt, valideSurfaces, surfOf, varOf, modifiee, total, shabVarangues, places, park, setPark, pctAffiche, setPctAffiche, jauge, statioData, RecapCol }: any) {
  const setC = (t: TypeK, d: number) => setCnt((c: any) => ({ ...c, [t]: Math.max(0, (c[t] || 0) + d) }))
  const setCval = (t: TypeK, s: string) => { const n = parseInt(s, 10); setCnt((c: any) => ({ ...c, [t]: isNaN(n) ? 0 : Math.max(0, n) })) }

  const est = jauge
  const over = est != null && total > est
  // Règle de stationnement = ce que le moteur sert (règle générale PLU + plafond L151-35), pas un libellé
  // en dur. Repli sur le texte L151-35 si le régime n'est pas encore chargé.
  const gen = statioData?.regimes?.general
  const parkRule = gen?.regle_courte
    ? `${gen.regle_courte}${gen.article ? ` (${gen.article}${gen.page_pdf ? ` · p. ${gen.page_pdf}` : ''})` : ''}`
    : 'Barème local à vérifier.'
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-4 p-3 md:flex-row md:gap-6 md:p-6">
      <div className="min-w-0 flex-1">
        <h1 className="text-2xl font-semibold text-txt-hi">Quel programme souhaitez-vous ?</h1>
        <p className="mt-1 text-sm text-txt-mut">Chaque type a une surface par défaut, que vous pouvez modifier.</p>
        <div className="mt-4 rounded-md border border-line bg-surface-2">
          <div className="flex items-center justify-between border-b border-line px-4 py-2">
            <span className="text-[11px] uppercase tracking-wide text-txt-mut">Logements</span>
            <div className="inline-flex overflow-hidden rounded-md border border-line-2">
              <button type="button" onClick={() => setPctAffiche(false)} className={`h-8 px-3 text-[13px] ${!pctAffiche ? 'bg-mint text-mint-on' : 'text-txt'}`}>En nombre</button>
              <button type="button" onClick={() => setPctAffiche(true)} className={`h-8 px-3 text-[13px] ${pctAffiche ? 'bg-mint text-mint-on' : 'text-txt'}`}>En pourcentage</button>
            </div>
          </div>
          <div className="overflow-x-auto" role="region" aria-label="Programme par type de logement" tabIndex={0}><table className="w-full text-sm">
            <thead><tr className="text-[11px] uppercase tracking-wide text-txt-mut">
              <th className="px-4 py-2 text-left font-normal">Type</th>
              <th className="px-4 py-2 text-left font-normal">Surface</th>
              <th className="px-4 py-2 text-left font-normal">Varangue</th>
              <th className="px-4 py-2 text-center font-normal">Logements</th>
              <th className="px-4 py-2 text-right font-normal">Sous-total</th>
            </tr></thead>
            <tbody className="divide-y divide-line">
              {PROG.map((p) => {
                const s = surfOf(p.k), modif = srf[p.k] != null && srf[p.k] !== p.surf
                const n = cnt[p.k] || 0
                return (
                  <tr key={p.k}>
                    <td className="px-4 py-2 font-medium text-txt-hi">{p.k}</td>
                    <td className="px-4 py-2">
                      <ChampSurface label={`Surface ${p.k}`} valeur={s} modifie={modif}
                        minimum={15} changer={v => setSrf((o: object) => ({ ...o, [p.k]: v }))} />
                    </td>
                    <td className="px-4 py-2 text-txt-mut">dont <ChampSurface key={p.k + '-var-' + varOf(p.k)}
                      label={`Varangue ${p.k}`} valeur={varOf(p.k)} modifie={varOf(p.k) !== p.varangue} minimum={0}
                      changer={v => setExt((o: object) => ({ ...o, [p.k]: v }))} /></td>
                    <td className="px-4 py-2">
                      <span className="flex items-center justify-center gap-1">
                        <StepBtn onClick={() => setC(p.k, -1)}>−</StepBtn>
                        {pctAffiche
                          ? <span className="w-14 text-center font-mono text-txt-hi">{total ? Math.round((n / total) * 100) : 0} %</span>
                          : <input aria-label={`Nombre ${p.k}`} value={n} onChange={(e) => setCval(p.k, e.target.value)} inputMode="numeric"
                              className="h-8 w-14 rounded-md border border-line-2 bg-surface-1 text-center font-mono text-txt-hi" />}
                        <StepBtn onClick={() => setC(p.k, 1)}>+</StepBtn>
                      </span>
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-txt-hi">{s < 0 ? '—' : fmtDec(n * s, 1)} m²</td>
                  </tr>
                )
              })}
            </tbody>
            <tfoot><tr className="border-t border-line">
              <td className="px-4 py-2 font-medium text-txt-hi">Total</td><td /><td /><td />
              <td className="px-4 py-2 text-right font-mono text-mint">{total} logement{total > 1 ? 's' : ''} · {valideSurfaces ? fmtDec(shabVarangues, 1) : '—'} m² avec varangues</td>
            </tr></tfoot>
          </table></div>
        </div>
        {!valideSurfaces && <p role="alert" className="mt-2 text-coral">Chaque logement doit mesurer au moins 15 m². Sa varangue est comprise dans la surface et doit rester plus petite.</p>}
        {modifiee && <button type="button" onClick={() => { setSrf({}); setExt({}) }} className="mt-2 text-sm text-mint underline underline-offset-2">Rétablir les surfaces par défaut</button>}

        <div className="mt-4 grid grid-cols-2 gap-4">
          <div className="rounded-md border border-line bg-surface-2 p-4">
            <div className="mb-2 text-[11px] uppercase tracking-wide text-txt-mut">Stationnement</div>
            <div className="inline-flex overflow-hidden rounded-md border border-line-2">
              <button type="button" onClick={() => setPark('air')} className={`h-8 px-3 text-[13px] ${park === 'air' ? 'bg-mint text-mint-on' : 'text-txt'}`}>Aérien</button>
              <button type="button" onClick={() => setPark('ss')} className={`h-8 px-3 text-[13px] ${park === 'ss' ? 'bg-mint text-mint-on' : 'text-txt'}`}>Sous-sol, 1 niveau</button>
            </div>
            <div className="mt-3 font-mono text-lg text-txt-hi">{places == null ? 'Besoin à vérifier' : `${places} places selon la saisie`}</div>
            {statioData?.besoin?.residents != null && <p className="mt-1 text-sm text-txt">
              {statioData.besoin.residents} résidents · {statioData.besoin.visiteurs} visiteurs
              {statioData.besoin.publiques > 0 && ` · ${statioData.besoin.publiques} publiques en plus`}
              {statioData.besoin.page_arrondi && ` · arrondi inférieur p. ${statioData.besoin.page_arrondi}`}
            </p>}
            <p className="mt-1 text-[12px] text-txt-mut">{parkRule}</p>
            {statioData?.besoin?.conditions.map((c: string) => <p key={c} className="text-xs text-txt-mut">{c}</p>)}
          </div>
          <div className="rounded-md border border-line bg-surface-2 p-4">
            <div className="mb-2 text-[11px] uppercase tracking-wide text-txt-mut">Estimation avant calcul</div>
            {park === 'air' ? (
              <p className="text-sm text-txt-mut">L'estimation n'est chiffrée qu'avec un sous-sol. Le calcul complet reste disponible.</p>
            ) : est == null ? (
              <p className="text-sm text-txt-mut">Estimation indisponible pour cette assiette.</p>
            ) : (
              <>
                <div className="font-mono text-txt-hi"><b>{total} demandés</b> · environ {est} possibles</div>
                <div className="mt-2 h-2 w-full overflow-hidden rounded-pill bg-surface-1">
                  <div className="h-full rounded-pill" style={{ width: `${Math.min(100, Math.round((total / Math.max(est, 1)) * 100))}%`, background: over ? '#E2726A' : '#4ADE80' }} />
                </div>
                <p className="mt-2 text-[12px] text-txt-mut">{over
                  ? `Votre demande dépasse l'estimation de ${total - est} logement${total - est > 1 ? 's' : ''}. L'étude sera quand même générée : elle montrera ce qui tient et ce qui bloque.`
                  : 'Ordre de grandeur avant dessin. Seul le calcul vérifie la répartition demandée.'}</p>
              </>
            )}
          </div>
        </div>
      </div>
      {RecapCol}
    </div>
  )
}
function StepBtn({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return <button type="button" onClick={onClick} className="grid h-8 w-8 place-items-center rounded-md border border-mint text-mint hover:bg-mint hover:text-mint-on">{children}</button>
}

// ── Étape 4 — Calcul (l'oiseau) ─────────────────────────────────────────────────────────────────────
function EcranCalcul({ maximum, commune, zone, total, attente, onAnnuler }: { maximum: boolean; attente: string | null; commune?: string | null; zone?: string | null; total: number | null; onAnnuler: () => void }) {
  const [secondes, setSecondes] = useState(0)
  useEffect(() => {
    const debut = Date.now()
    const timer = setInterval(() => setSecondes(Math.floor((Date.now() - debut) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [])
  return <div className="flex flex-1 flex-col items-center justify-center gap-5 p-10">
    <Chargement variant="bloc" />
    <h2 className="text-xl text-txt-hi">{commune} · {zone} · {maximum ? 'Recherche de capacité maximale' : total == null ? 'Division en lots' : `${total} logements demandés`}</h2>
    <p role="status">{attente ?? `En attente du résultat depuis ${secondes} s.`}</p>
    <Bouton niveau="secondaire" onClick={onAnnuler}>Quitter le suivi</Bouton>
    <p className="text-sm text-txt-mut">Le calcul peut continuer sur le serveur.</p>
  </div>
}

// ── Étape 5 — Étude (trois colonnes) ────────────────────────────────────────────────────────────────
const coteMetres = (x: number) => x.toLocaleString('fr-FR', { maximumFractionDigits: 2 })

function EcranEtude({ payload, variante, selectionner, onModifier, comparaison, bilan }: { comparaison: React.ReactNode; bilan: React.ReactNode; payload: EtudePayload; variante: EtudeVariante; selectionner: (ref: string) => void; onModifier: () => void }) {
  const vs = payload.variantes ?? []
  const varVotre: EtudeVariante | undefined = vs.find((x) => x.role === 'votre_programme' && !x.absente) ?? vs.find((x) => !x.absente) ?? vs[0]
  // « Voir cette version » : la variante d'OPTIMISATION = la capacité maximale, avec sa géométrie complète.
  const varMax: EtudeVariante | undefined = vs.find((x) => x.role === 'optimisation' && !x.absente)
  const vueMax = variante.role === 'optimisation'
  const [vue, setVue] = useState<'3d' | 'ville' | 'aerienne' | 'plan' | 'coupe'>('3d')
  const [contrainte, cibler] = useState<string>()
  const [niveau, changerNiveau] = useState('')
  const modele = variante.modele_niveaux
  const cotes = Object.entries(modele?.plateformes ?? {})
  const dessin = useMemo<GeoJSON.FeatureCollection>(() => modele ? {
    type: 'FeatureCollection',
    features: [...variante.geojson.features.filter(f =>
      !['module', 'noyau', 'coursive', 'rdc_activite'].includes(f.properties?.kind)), ...modele.objets],
  } : variante.geojson, [modele, variante.geojson])
  const etages = Array.from(new Set((dessin?.features ?? []).flatMap(f =>
    ['dalle', 'place_ss'].includes(f.properties?.kind) && Number.isInteger(f.properties?.niveau)
      ? [Number(f.properties?.niveau)] : []))).sort((a, b) => a - b)
  const etage = niveau !== '' && etages.includes(Number(niveau)) ? niveau : ''
  const clePlan = payload.revision_id + variante.ref
  const regles = reglesAffichees(payload)
  const sources = regles.filter(r => r.ref)
  const montrer = (nom: string) => {
    cibler(nom); setVue('plan')
    requestAnimationFrame(() => document.getElementById('etude-dessin')?.scrollIntoView({ block: 'center' }))
  }
  const filtre = contrainte ? couches(contrainte, variante) : []
  const [voirReussis, setVoirReussis] = useState(false)
  if (!varVotre) return <div className="p-6 text-txt-mut">Aucun scénario à afficher.</div>
  const archiveIncoherente = !!variante.decision && variante.decision.plan !== variante.resume.logements
  const d = variante.decision
  const lecture = d?.lecture
  const surfaces = payload.perimetre && {
    ...payload.perimetre, implantation: lecture?.implantation ?? payload.perimetre.implantation,
  }
  const r = variante.resume
  const cap = payload.capacite_maximale
  const signalements = payload.terrain?.contraintes_signalees ?? []
  const controles = variante.controles ?? []
  const echoues = controles.filter((c) => c.resultat === 'Échoué')
  const aConf = controles.filter((c) => c.resultat === 'À confirmer')
  const reussis = controles.filter((c) => c.resultat === 'Réussi')
  const sansObjet = controles.filter((c) => c.resultat === 'Non applicable')
  const nonFaits = controles.filter(c => c.resultat === 'Non effectué')
  const noteEtagee = controles.some((c) => /étag/i.test(c.nom) && c.resultat === 'À confirmer')

  const kpis = [
    { l: 'Logements', v: String(r.logements), sub: Object.entries(variante.programme?.par_type ?? {}).map(([k, n]) => `${n} ${k}`).join(' · ') },
    { l: 'Niveaux', v: variante.niveaux_label, sub: variante.combles?.logements ? `dont combles (${variante.combles.logements} logement${variante.combles.logements > 1 ? 's' : ''})` : 'Niveaux du projet' },
    { l: 'Clos estimé', v: `${fmtInt(r.sdp_m2)} m²`, sub: 'Noyaux inclus, avant déductions' },
    { l: 'Places', v: String(variante.stationnement?.places ?? r.places), sub: variante.stationnement?.places_imposees != null ? `${variante.stationnement.places_imposees} calculées selon les hypothèses` : 'Stationnement dessiné' },
    { l: 'Emprise', v: `${fmtInt(variante.emprise_sol_m2)} m²`, sub: 'Projection au sol du plan' },
    { l: 'Sol disponible', v: variante.pleine_terre_m2 == null ? '—' : `${fmtInt(variante.pleine_terre_m2)} m²`, sub: 'Pleine terre à vérifier' },
  ]

  return (
    <div className="flex min-w-0 flex-1 flex-col gap-4 p-3 sm:p-4 xl:flex-row">
      {/* Gauche : votre programme + règles PLU */}
      <aside className="flex w-full min-w-0 flex-col gap-3 xl:w-[300px] xl:shrink-0">
        <div className="rounded-md border border-line bg-surface-2 p-4">
          <div className="text-[11px] uppercase tracking-wide text-txt-mut">{PROJETS.find(p => p.k === payload.entrees?.type_projet)?.label ?? 'Étude'} · {payload.revision_id?.slice(3, 11)}</div>
          <h2 className="my-2 text-lg font-semibold text-txt-hi">{payload.reserve_terrain ? 'Esquisse écartée · ' : payload.entrees?.programme_mode === 'maximum' ? 'Capacité dessinée · ' : `${d?.demande ?? '—'} demandés · `}{archiveIncoherente ? '—' : d?.plan ?? '—'} au plan</h2>
          {payload.entrees?.programme_maximum?.startsWith('Programme commandé') &&
            <details className="mb-2 text-sm"><summary className="cursor-pointer text-mint">Programme commandé</summary>
              <p>{payload.entrees.programme_maximum}</p></details>}
          {!!variante.resume.villas && !archiveIncoherente && <p>{variante.resume.logements - variante.resume.villas} en collectif et {variante.resume.villas} en maison individuelle. Accès individuels à vérifier.</p>}
          <a className="mb-2 inline-block text-sm text-mint underline xl:hidden" href="#etude-dessin">Voir le dessin de cette variante</a>
          {archiveIncoherente && <p role="alert" className="text-coral">Le total archivé contredit le résumé du plan. Relancer le calcul.</p>}
          {variante.programme.commande && !archiveIncoherente ? <div className="text-sm">
            <p>La surface habitable du bilan exclut les espaces couverts sans logement.</p>
            {variante.programme.commande.map(l => <div key={l.type_logement} className="border-t border-line py-2">
              <strong>{l.logements} {l.type_logement}</strong> sur {l.base} · {l.obtenu_pct == null ? '—' : fmtDec(l.obtenu_pct, 1) + ' %'} pour {fmtDec(l.vise_pct, 1)} % visés
              <p className="text-xs text-txt-mut">{l.moyenne_m2 == null ? 'Surface non mesurée' : fmtDec(l.moyenne_m2, 1) + ' m² en moyenne'} · {l.vise_m2 == null ? 'hypothèse du catalogue' : fmtDec(l.vise_m2, 1) + ' m² visés'}</p>
            </div>)}
          </div> : <table className="w-full text-right text-sm tabular-nums">
            <thead className="text-xs text-txt-mut"><tr><th className="text-left">Type</th><th>Demande</th><th>Plan</th><th>Manque</th></tr></thead>
            <tbody>{d?.lignes.map(l => <tr key={l.type} className="border-t border-line"><td className="py-1 text-left">{l.type}</td><td>{l.demande ?? '—'}</td><td>{l.plan ?? '—'}</td><td className={l.manque ? 'text-coral' : 'text-txt-mut'}>{l.manque ?? '—'}</td></tr>)}</tbody>
          </table>}
          {variante.programme.duplex && <details className="mt-2 text-xs">
            <summary className="cursor-pointer text-mint">Duplex sur le plan · {variante.programme.duplex.apparies} {variante.programme.duplex.apparies > 1 ? 'paires' : 'paire'} de modules</summary>
            <p className="mt-2">Chaque paire compte une fois, au niveau bas. L’escalier intérieur reste à dessiner.</p>
            {variante.programme.duplex.demi_modules_sans_paire > 0 && <p>{variante.programme.duplex.demi_modules_sans_paire} demi-modules sans paire. Leur surface indicative de {fmtDec(variante.programme.duplex.surface_sans_paire_m2, 1)} m² est exclue des logements. Le clos construit reste au plan.</p>}
          </details>}
          {surfaces && <details className="mt-3 border-t border-line pt-2 text-xs"><summary className="cursor-pointer text-mint">Surfaces et périmètre</summary><dl>
            {([['cadastre','Cadastre entier'],['part_etudiee','Part étudiée au prorata'],['contour_mesure','Contour SIG étudié']] as const).map(([k,label]) => <div key={k} className="flex justify-between py-0.5"><dt>{label}</dt><dd>{surfaces[k] == null ? 'Inconnu' : fmtInt(surfaces[k]) + ' m²'}</dd></div>)}
            {payload.terrain?.bilan_assiette?.map(ligne => <div key={ligne.libelle} className="flex justify-between gap-2 py-0.5">
              <dt>{ligne.libelle}</dt><dd className="whitespace-nowrap">{fmtDec(ligne.surface_m2, 1)} m²</dd></div>)}
            {!payload.terrain?.bilan_assiette && payload.terrain?.aire_nette_m2 != null && <div>Base d’emprise et de perméabilité après exclusions · {fmtDec(payload.terrain.aire_nette_m2, 1)} m²</div>}
            <div className="flex justify-between py-0.5"><dt>Zone d’implantation</dt><dd>{surfaces.implantation == null ? 'Inconnu' : fmtInt(surfaces.implantation) + ' m²'}</dd></div>
            {lecture && lecture.morceaux.length > 1 && <div className="mt-1">
              <dt>Secteurs distincts</dt><dd>{lecture.morceaux.map(s => s.toLocaleString('fr-FR') + ' m²').join(' + ')}</dd>
            </div>}
          </dl></details>}
          <div className="mt-2 text-[12px] text-txt-mut">Stationnement : {variante.stationnement?.mode === 'sous_sol' ? `sous-sol · ${variante.stationnement.niveaux_sous_sol ?? '—'} niv.` : variante.stationnement?.mode === 'rdc' ? 'RDC sous immeuble' : variante.stationnement?.mode === 'aerien' ? 'aérien' : 'à préciser'}</div>
          {variante.stationnement?.residents != null && <p className="mt-1 text-xs text-txt-mut">
            {variante.stationnement.residents} résidents · {variante.stationnement.visiteurs ?? '—'} visiteurs
            {variante.stationnement.page_arrondi != null && ' · arrondi inférieur'}
          </p>}
          {(variante.stationnement?.conditions?.length ?? 0) > 0 && <details className="mt-1 text-xs"><summary className="cursor-pointer text-mint">Hypothèses de stationnement</summary>{variante.stationnement.conditions?.map(c => <p key={c} className="mt-2">{c}</p>)}</details>}
          {payload.terrain_suppose_libere && <div className="mt-1 text-[11px] text-txt-mut">Étude sur terrain nu (bâti supposé démoli).</div>}
          <button type="button" onClick={onModifier} className="mt-3 text-sm text-mint underline underline-offset-2">← Modifier le programme</button>
        </div>
        <div className="rounded-md border border-line bg-surface-2 p-4">
          <details><summary className="cursor-pointer text-xs text-mint">Règles du PLU · {payload.regles?.commune} · zone {payload.regles?.zone}{payload.regles?.millesime ? ` · ${payload.regles.millesime}` : ''}</summary>
          <ul className="divide-y divide-line">
            {regles.map((r, i) => (
              <li key={i} className="py-2 text-sm">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-txt">{r.nom}</span>
                  <span className="flex shrink-0 items-center gap-2 whitespace-nowrap">
                    {r.val && <span className="font-mono text-txt-hi">{r.val}</span>}
                  </span>
                </div>
                {r.bareme && <div className="mt-0.5 text-[12px] text-txt">{r.bareme}</div>}
              </li>
            ))}
          </ul>
          {(sources.length > 0 || variante.stationnement?.page_arrondi != null) && <details key={clePlan} className="mt-2 text-xs">
            <summary className="cursor-pointer text-mint">Voir le détail des articles</summary>
            <dl className="mt-2 space-y-2 text-txt-mut">{sources.map((r, i) =>
              <div key={i} className="flex justify-between gap-2"><dt>{r.nom}</dt><dd className="shrink-0">{r.ref}</dd></div>)}
              {variante.stationnement?.page_arrondi != null && <div className="flex justify-between gap-2">
                <dt>Arrondi inférieur du stationnement</dt><dd className="shrink-0">p. {variante.stationnement.page_arrondi}</dd>
              </div>}
            </dl>
          </details>}
          </details>
        </div>
      </aside>

      {/* Centre : vues + 6 chiffres */}
      <section className="flex min-w-0 flex-1 flex-col gap-3">
        {comparaison}
        {vs.filter(v => !v.absente).length > 1 && <div className="flex flex-wrap gap-2" aria-label="Plans issus du calcul">
          {vs.filter(v => !v.absente).map(v => <button key={v.ref} type="button" aria-pressed={v.ref === variante.ref}
            className={`rounded-md border px-3 py-1.5 text-sm ${v.ref === variante.ref ? 'border-mint text-mint' : 'border-line-2 text-txt'}`}
            onClick={() => { cibler(undefined); changerNiveau(''); selectionner(v.ref) }}>
            {v.role === 'votre_programme' ? 'Plan initial' : v.role === 'optimisation' ? 'Capacité' : 'Alternative'} · {v.resume.logements} logement{v.resume.logements > 1 ? 's' : ''} · {v.decision?.manque == null ? 'écart inconnu' : `${v.decision.manque} manquant${v.decision.manque > 1 ? 's' : ''}`}
          </button>)}
        </div>}
        {vueMax && varMax && (
          <div className="flex items-center justify-between gap-3 rounded-md border border-mint bg-mint-bg px-3 py-2 text-sm">
            <span className="text-txt-hi">Variante explorée · <b>{varMax.resume.logements} logements</b></span>
            <button type="button" onClick={() => selectionner(varVotre.ref)} className="shrink-0 text-mint underline underline-offset-2">← Revenir à mon programme</button>
          </div>
        )}
        {/* onglets dans l'ordre de la planche 5 : Maquette 3D · Dans la ville · Vue aérienne · Plan masse · Coupe */}
        <div className="flex flex-wrap gap-1.5">
          {([['3d', 'Maquette 3D'], ['ville', 'Dans la ville'], ['aerienne', 'Vue aérienne'], ['plan', 'Plan masse'], ['coupe', 'Coupe']] as const).map(([k, lab]) => (
            <button key={k} type="button" onClick={() => { cibler(undefined); setVue(k) }}
              className={`h-8 rounded-md border px-3 text-[13px] ${vue === k ? 'border-mint bg-mint text-mint-on' : 'border-line-2 text-txt hover:bg-surface-3'}`}>{lab}</button>
          ))}
        </div>
        <AlertesPlan key={`alertes-${clePlan}`} decision={d} liaison={variante.stationnement?.liaison}
          voirCoupure={() => montrer('Accès en zone rouge (PPR)')} />
        {variante.gradins && vue !== 'coupe' && <button type="button" onClick={() => setVue('coupe')} className="self-start text-sm text-mint underline">Étudier l’implantation en gradins</button>}
        <div id="etude-dessin" key={clePlan}
          data-revision={payload.revision_id} data-variante={variante.ref} data-vue={vue} className="rounded-md border border-line bg-surface-1 p-3">
          {vue === '3d' && (!modele || !etages.some(n => n >= 0)) &&
            <p className="text-sm text-txt-mut">Géométrie des étages indisponible pour cette révision. Consultez le plan masse.</p>}
          {vue === '3d' && modele && etages.some(n => n >= 0) && (
            <>
              <Maquette3D key={variante.ref} geojson={dessin} relief={modele} hauteurEtageM={modele.hauteur_etage_m}
                distribution={variante.distribution_niveaux} stationnement={variante.stationnement} resume={r}
                comblesAuSommet={!!variante.combles?.logements} />
              <p className="mt-2 text-xs text-txt-mut">Contours par niveau · trois axes à la même échelle · dalles et profondeurs schématiques.
                {cotes.length ? ' Cotes des plateformes dans la coupe.' : modele.niveau_zero_estime_m != null ? ` Niveau zéro supposé à ${modele.niveau_zero_estime_m.toLocaleString('fr-FR')} m sur la coupe.` : ' Altitude de projet inconnue.'}
                {noteEtagee && ' Décrochements à étudier.'}</p>
            </>
          )}
          {vue === 'ville' && variante.geojson && (
            <>
              {modele && etages.some(n => n >= 0)
                ? <VueVille geojson={dessin} niveaux={variante.niveaux} hauteurEtageM={modele.hauteur_etage_m} />
                : <p>Volumes indisponibles pour cette révision.</p>}
              <NoteVue etagee={noteEtagee} plat />
            </>
          )}
          {vue === 'aerienne' && variante.geojson && (
            <>
              <VueAerienne geojson={variante.geojson} />
              <NoteVue etagee={noteEtagee} />
            </>
          )}
          {vue === 'plan' && contrainte && filtre.length > 0 && <>
            <div className="mb-2 flex items-center justify-between gap-2 text-sm"><b>{nomControle(contrainte)}</b>
              <button type="button" className="text-mint underline" onClick={() => cibler(undefined)}>Revoir tout le plan</button>
            </div>
            <PlanMasseSvg fc={{ type: 'FeatureCollection', features: variante.geojson.features.filter(f =>
              ['parcelle', 'assiette', ...filtre].includes(f.properties?.kind)) }} />
            <p className="mt-1 text-xs text-txt-mut">Objets concernés, dans leur contour cadastral. Cette vue isole les couches du contrôle. Elle ne localise pas un défaut précis.</p>
          </>}
          {vue === 'plan' && !filtre.length && modele && <div className="mb-3 flex flex-wrap items-center justify-between gap-3 text-sm">
            <label>Plan
              <select aria-label="Niveau du plan" value={etage} onChange={e => changerNiveau(e.target.value)}
                className="ml-2 rounded-md border border-line-2 bg-surface-2 px-3 py-1.5">
                <option value="">Plan masse</option>
                {etages.map(n => <option key={n} value={n}>{n < 0 ? `Sous-sol ${-n}` : n === 0 ? 'Rez-de-chaussée' : modele.objets.some(f => f.properties?.niveau === n && f.properties?.comble) ? 'Combles' : `R+${n}`}</option>)}
              </select>
            </label>
            {payload.revision_id && <a className="text-mint underline" download
              href={`/modules/etude/revision/${encodeURIComponent(payload.revision_id)}/plan/${encodeURIComponent(variante.ref)}.dxf`}>
              DXF 2D · tous niveaux · mètres · EPSG 2975
            </a>}
          </div>}
          {vue === 'plan' && !filtre.length && etage !== '' && modele && <>
            <PlanMasseSvg fc={{type: 'FeatureCollection', features: dessin.features.filter(f =>
              ['assiette', 'parcelle', 'axe_coupe', 'voie'].includes(f.properties?.kind) ||
              (etage === '0' && ['place', 'allee', 'acces'].includes(f.properties?.kind)) ||
              (f.properties?.niveau === Number(etage) && ['noyau', 'module', 'coursive', 'rdc_activite', 'place_ss', 'allee_ss', 'rampe', 'sous_sol_emprise'].includes(f.properties?.kind)))}} />
            <p className="mt-2 text-xs text-txt-mut">Axe de coupe en violet. Contours de principe, hors cloisons et structure.</p>
          </>}
          {vue === 'plan' && !filtre.length && (etage === '' || !modele) && (variante.planche_svg
            ? <><PlanMasseSvg svg={variante.planche_svg} /><p className="mt-2 text-[11px] text-txt-mut">Plan masse produit par le moteur LABUSE pour cette parcelle.</p></>
            : <PlanMasseSvg fc={variante.geojson} />)}
          {vue === 'coupe' && variante.gradins && <details key={`gradins-${clePlan}`} className="mb-3 rounded-md border border-mint/40 p-3 text-sm">
            <summary className="cursor-pointer text-mint">Proposition en gradins · {variante.gradins.logements} logements · voir la coupe</summary>
            <p className="my-2">Hauteur aval à l’égout de {coteMetres(variante.gradins.egout_aval_m)} m au plus pour un plafond de {coteMetres(variante.gradins.plafond_m)} m {variante.source_relief ? 'sur les cellules du terrain sous les plateformes' : 'sur les points mesurés'}.</p>
            {variante.gradins.demande_satisfaite != null && <p>{variante.gradins.demande_satisfaite} des {variante.gradins.demande_totale} logements demandés retrouvés par typologie.</p>}
            {variante.gradins.sous_sol_initial && <ParkingSousGradins mesure={variante.gradins.sous_sol_initial} />}
            {payload.revision_id && variante.gradins.sous_sol_initial && variante.stationnement?.liaison?.manoeuvre?.virages_a_plat &&
              <a className="my-2 block text-sm text-mint underline" target="_blank" rel="noopener noreferrer"
                href={`/modules/etude/revision/${encodeURIComponent(payload.revision_id)}/parking-gradins/${encodeURIComponent(variante.ref)}.pdf`}>
                Voir le plan et la coupe de chaque place sous les gradins (PDF)
              </a>}
            {variante.gradins.circulation && variante.gradins.circulation.modules_etage > 0 && <p>
              Une coursive de {coteMetres(variante.gradins.circulation.largeur_m)} m relie {variante.gradins.circulation.relies_a_une_cage} des {variante.gradins.circulation.modules_etage} modules d’étage à une cage superposée jusqu’au RDC.
            </p>}
            <VuesGradins gradins={variante.gradins} contexte={variante.geojson} />
            {variante.gradins.ecart_rdc_aval_m != null && <p className="mt-2">Au point bas, le plancher se trouve jusqu’à {coteMetres(variante.gradins.ecart_rdc_aval_m)} m au-dessus du terrain. Fondation ou soutènement à étudier.</p>}
            <p className="mt-2 text-xs text-txt-mut">Déblai amont limité à un demi-étage. Nouvelle répartition sur la trame du rez-de-chaussée. {Object.entries(variante.gradins.par_type).map(([t,n]) => `${n} ${t}`).join(' · ')}. Accès depuis la rue, portes, escaliers, sous-sol et soutènements à étudier.</p>
            <details className="mt-2 text-xs"><summary className="cursor-pointer text-mint">Cotes des gradins et article</summary>
              {payload.revision_id && variante.gradins.modele && <a className="my-2 block text-mint underline" download
                href={`/modules/etude/revision/${encodeURIComponent(payload.revision_id)}/plan/${encodeURIComponent(variante.ref)}.dxf?gradins=true`}>
                Télécharger les gradins en DXF · planchers cotés par altitude
              </a>}
              {variante.gradins.reserve_hauteur && <p className="my-2">Réserve verticale sur le modèle · {Math.round(variante.gradins.reserve_hauteur.marge_finale_m * 100)} cm sous le plafond le plus proche. Essai de projet à 10 cm, en conservant les coursives de plain-pied et le déblai amont admis. {variante.gradins.reserve_hauteur.abaissement_max_m > 0 && `Planchers abaissés de ${Math.round(variante.gradins.reserve_hauteur.abaissement_max_m * 100)} cm au plus. `}Le relevé du terrain reste nécessaire.</p>}
              {variante.gradins.terre_plein && <p className="my-2">Si le sol était nivelé jusqu’aux planchers sur {fmtDec(variante.gradins.terre_plein.emprise_m2, 1)} m², il faudrait enlever environ {fmtDec(variante.gradins.terre_plein.au_dessus_m3, 0)} m³ et combler environ {fmtDec(variante.gradins.terre_plein.au_dessous_m3, 0)} m³. Maille du terrain de {coteMetres(variante.gradins.terre_plein.maille_m)} m. Hypothèse de terre-plein, hors sous-sol, fondations, talus et soutènements.</p>}
              {Object.entries(variante.gradins.plateformes).map(([ref,c]) => <p key={ref}>{ref} · RDC {coteMetres(c.rdc_m)} m · terrain de {coteMetres(c.min_m)} à {coteMetres(c.max_m)} m · égout aval {coteMetres(c.egout_aval_m)} m</p>)}
              <p>{variante.gradins.article}{variante.gradins.page ? ` · p. ${variante.gradins.page}` : ''}</p>
            </details>
          </details>}
          {vue === 'coupe' && cotes.length > 0 && <div className="space-y-1 px-2 pb-3 text-xs leading-5 text-txt-mut">
            <b className="text-txt">Calage proposé par bâtiment · {variante.source_relief?.libelle || 'Source altimétrique non renseignée'}</b>
            {cotes.map(([ref, c]) => <p key={ref}><b>{ref}</b> · terrain de {coteMetres(c.min_m)} à {coteMetres(c.max_m)} m ·
              RDC à {coteMetres(c.rdc_m)} m · écarts au sol de {coteMetres(c.rdc_m - c.max_m)} à {coteMetres(c.rdc_m - c.min_m)} m</p>)}
            <p>Cotes de projet sur le modèle de terrain. Soutènements, terrassements et hauteurs à vérifier au relevé.</p>
          </div>}
          {vue === 'coupe' && (variante.coupe_svg
            ? <><PlanMasseSvg svg={variante.coupe_svg} /><p className="mt-2 text-[11px] text-txt-mut">Coupe de principe produite par le moteur LABUSE pour cette parcelle.</p></>
            : <p className="text-sm text-txt-mut">Coupe non disponible pour cette étude.</p>)}
        </div>
        {variante.surfaces_plan && <div className="text-xs leading-5 text-txt-mut">
          {([['Varangues saisies', variante.surfaces_plan.varangues], ['Coursives ouvertes', variante.surfaces_plan.coursives],
            ['Avec parties ouvertes hors stationnement', variante.surfaces_plan.avec_ouverts], ['Emprise distincte du sous-sol', variante.surfaces_plan.socle_enterre]] as const)
            .filter(([, m]) => m != null).map(([l, m]) => <div key={l} className="flex justify-between gap-2"><span>{l}</span><b>{fmtDec(m!, 1)} m²</b></div>)}
        </div>}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {kpis.map((k) => (
            <div key={k.l} className="rounded-md border border-line bg-surface-2 p-3">
              <div className="text-[11px] uppercase tracking-wide text-txt-mut">{k.l}</div>
              <div className="font-mono text-xl text-txt-hi">{k.v}</div>
              {k.sub && <div className="mt-0.5 text-[11px] text-txt-mut">{k.sub}</div>}
            </div>
          ))}
        </div>
      </section>

      {/* Droite : verdict + capacité max + contrôles */}
      <aside className="flex w-full min-w-0 flex-col gap-3 xl:w-[320px] xl:shrink-0">
        <div className="rounded-md border border-line bg-surface-2 p-4">
          <div className="text-[11px] uppercase tracking-wide text-txt-mut">Verdict</div>
          <div className={d?.manque || !d?.coherent ? 'text-coral' : 'text-txt-hi'}>{d?.verdict ?? 'À vérifier'}</div>
          <p className="mt-1 text-sm text-amber">{d?.statut}</p>
          {payload.recherche?.note && <p className="text-sm text-amber">{payload.recherche.note}</p>}
          {variante.reserves?.map(x => <p key={x} className="mt-1 text-xs text-txt-mut">{x}</p>)}
        </div>
        {bilan}
        {cap && cap.logements > varVotre.resume.logements && !vueMax && (!varMax || varMax.resume.logements === cap.logements) && (
          <div className="rounded-md border border-line bg-surface-2 p-4">
            <div className="text-[11px] uppercase tracking-wide text-txt-mut">Autre programme trouvé</div>
            <div className="mt-1 font-mono text-lg text-txt-hi">{cap.logements} logements</div>
            <p className="mt-1 text-sm text-txt-mut">Programme exploré · {cap.niveaux_label}, {Object.entries(cap.par_type).map(([k, n]) => `${n} ${k}`).join(' · ')} — {fmtInt(cap.sdp_m2)} m² clos estimés, {cap.places} places.</p>
            {varMax && (
              <Bouton niveau="secondaire" className="mt-3" onClick={() => selectionner(vueMax ? varVotre.ref : varMax.ref)}>
                {vueMax ? '← Revenir à mon programme' : 'Voir cette version'}
              </Bouton>
            )}
            {varMax == null && <p className="mt-2 text-[11px] text-txt-mut">La version dessinée de cette capacité n'est pas disponible pour cette étude.</p>}
          </div>
        )}
        <div className="rounded-md border border-line bg-surface-2 p-4">
          <div className="mb-1 text-[11px] uppercase tracking-wide text-txt-mut">Contrôles</div>
          {/* Ligne de compte : total, puis par état. */}
          <div className="mb-3 flex flex-wrap gap-x-3 gap-y-1 text-[12px]">
            <span className="text-txt-hi">{controles.length} contrôles</span>
            {echoues.length > 0 && <span className="text-coral">{echoues.length} échoué{echoues.length > 1 ? 's' : ''}</span>}
            {aConf.length > 0 && <span className="text-amber">{aConf.length} à confirmer</span>}
            {reussis.length > 0 && <span className="text-mint">{reussis.length} réussi{reussis.length > 1 ? 's' : ''}</span>}
            {nonFaits.length > 0 && <span className="text-amber">{nonFaits.length} non effectué{nonFaits.length > 1 ? 's' : ''}</span>}
            {sansObjet.length > 0 && <span className="text-txt-mut">{sansObjet.length} sans objet</span>}
          </div>
          <div className="space-y-0.5">
            {[...echoues, ...aConf, ...nonFaits].map((c, i) => <ControleLigne key={`${clePlan}-b${i}`} c={c} voir={couches(c.nom, variante).length ? () => montrer(c.nom) : undefined} />)}
          </div>
          {reussis.length > 0 && (
            <>
              <button type="button" onClick={() => setVoirReussis((x) => !x)} className="mt-3 text-sm text-mint underline underline-offset-2">
                {voirReussis ? 'Masquer' : `Voir les ${reussis.length} contrôles réussis`}
              </button>
              {voirReussis && <div className="mt-2 space-y-0.5">{reussis.map((c, i) => <ControleLigne key={`${clePlan}-g${i}`} c={c} voir={couches(c.nom, variante).length ? () => montrer(c.nom) : undefined} />)}</div>}
            </>
          )}
          {sansObjet.length > 0 && (
            <p className="mt-3 text-[12px] text-txt-mut">Sans objet : {sansObjet.map((c) => nomControle(c.nom)).join(', ')}.</p>
          )}
          <details className="mt-3 border-t border-line pt-2 text-sm">
            <summary className="cursor-pointer text-mint">Signalements sur les parcelles{signalements.length > 0 ? ` · ${signalements.length}` : ''}</summary>
            {signalements.length ? <>
              <p className="my-2 text-xs text-txt-mut">Portée à vérifier sur l’emprise du projet.</p>
              <ul className="list-disc space-y-1 pl-4">{signalements.map((s, i) => <li key={i}>
                {s.replace(/périmètre non publié par la commune|non ingéré pour cette commune/g, 'périmètre absent des données consultées')}
              </li>)}</ul>
            </> : <p className="mt-2 text-txt-mut">Non renseignés dans cette révision.</p>}
          </details>
        </div>
      </aside>
    </div>
  )
}

export default EtudeFaisabilite
