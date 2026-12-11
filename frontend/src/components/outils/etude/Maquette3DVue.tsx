// ETUDE-ECRAN-1 (Lot C) — rendu React de la maquette 3D (SVG, sans bibliothèque). Rotation par quarts de
// tour, vue assemblée ou éclatée, sélection d'un niveau (les autres s'estompent, une phrase le décrit).
// Toute la géométrie vient du moteur (`creerMaquette3D`) : aucun chiffre en dur.
import { useMemo, useState } from 'react'
import type { FeatureCollection } from 'geojson'
import { creerMaquette3D, pointsAttr, COULEUR_TYPE, type Polygone } from './maquette3d'
import { Bouton } from '../../ui/Bouton'

interface Distribution { niveau: number; par_type: Record<string, number>; sdp_m2?: number }

export interface Maquette3DProps {
  geojson: FeatureCollection
  hauteurEtageM: number
  axeCoupe?: 'A–A′' | 'B–B′'
  relief?: { profil_m: [number, number][]; profil_complet: boolean; niveau_zero_estime_m: number | null }
  distribution: Distribution[]
  stationnement: { liaison?: { seuil_m?: number; longueur_m?: number; plancher_m?: number } | null; rampe_detail?: { rampe_profondeur_m: number } | null; mode?: string | null; places_sous_sol?: number | null; niveaux_sous_sol?: number | null } | null
  resume?: { logements: number; places: number }
  // phrases serveur décrivant chaque niveau (facultatif) : on retombe sur une phrase générée sinon.
  phrasesNiveaux?: Record<number, string>
  // le dernier niveau aérien est le volume des combles (labellisé « Combles », pas « Étage n »).
  comblesAuSommet?: boolean
}

export function Maquette3D({ geojson, hauteurEtageM, relief, distribution, stationnement, resume, phrasesNiveaux, comblesAuSommet, axeCoupe = 'A–A′' }: Maquette3DProps) {
  const m = useMemo(() => creerMaquette3D({ geojson, hauteurEtageM, relief, distribution, stationnement, resume, comblesAuSommet }),
    [geojson, hauteurEtageM, relief, distribution, stationnement, resume, comblesAuSommet])
  const [profil, voirProfil] = useState(false)
  const [face, setFace] = useState(m.faceDefaut)   // 0..3 quarts de tour (défaut = plus de logements)
  const [eclate, setEclate] = useState(false)
  const [sel, setSel] = useState<number | null>(null)   // niveau sélectionné (idx), null = aucun

  const polys = useMemo(() => m.polygones(face, eclate), [m, face, eclate])

  // LES LOGEMENTS DOMINENT : les volumes qui ne sont pas des logements (dalles, noyaux/circulations,
  // sous-sol, stationnement, allées) passent en aplat discret. À la sélection d'un niveau, CE niveau
  // devient NET (y compris ses places/allées — les 30 places du sous-sol doivent se voir) et les autres
  // s'estompent fortement.
  const estLogement = (p: Polygone) => p.kind === 'module'
  const opacite = (p: Polygone): number => {
    const logt = estLogement(p)
    if (sel == null) return p.niveau >= 0 ? 1 : 0.46
    if (p.niveau === -99) return 0.08                // contexte terrain quasi invisible quand on isole un niveau
    if (p.niveau === sel) return 1                   // niveau choisi : PLEINE COULEUR (dalle, places comprises)
    return logt ? 0.07 : 0.04                         // autres niveaux : très estompés
  }

  const labelSel = sel == null ? '' : (m.niveaux.find((n) => n.idx === sel)?.label ?? '')
  const phrase = sel == null
    ? 'Choisissez un niveau pour voir ce qu\'il contient. « Tourner » montre le projet sous ses quatre faces.'
    : sel < 0 && geojson.features.some(f => f.properties?.kind === 'dalle')
      ? `${labelSel} · ${geojson.features.filter(f => f.properties?.kind === 'place_ss' && f.properties?.niveau === sel).length} places au plan`
      : (phrasesNiveaux?.[sel] ?? phraseNiveau(sel, labelSel, distribution, stationnement))

  // types présents (pour la légende) — dans l'ordre d'apparition.
  const typesPresents = useMemo(() => {
    const s: string[] = []
    for (const d of distribution) for (const t of Object.keys(d.par_type)) if (d.par_type[t] > 0 && !s.includes(t)) s.push(t)
    return s
  }, [distribution])

  return (
    <div data-maquette-3d className="flex flex-col gap-3">
      {/* barre d'outils : assemblé/éclaté · tourner · niveaux */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="inline-flex overflow-hidden rounded-md border border-line-2">
          <button type="button" onClick={() => setEclate(false)}
            className={`h-8 px-3 text-[13px] ${!eclate ? 'bg-mint text-mint-on' : 'text-txt hover:bg-surface-3'}`}>Assemblé</button>
          <button type="button" onClick={() => setEclate(true)}
            className={`h-8 px-3 text-[13px] ${eclate ? 'bg-mint text-mint-on' : 'text-txt hover:bg-surface-3'}`}>Éclaté</button>
        </div>
        <div className="ml-auto inline-flex items-center gap-1">
          <Bouton niveau="secondaire" icone onClick={() => setFace((f) => (f + 3) % 4)} aria-label="Tourner à gauche">‹</Bouton>
          <span className="px-1 font-mono text-xs text-txt-mut">Face {face + 1}/4</span>
          <Bouton niveau="secondaire" icone onClick={() => setFace((f) => (f + 1) % 4)} aria-label="Tourner à droite">›</Bouton>
        </div>
      </div>

      {/* onglets niveaux (sous-sol → haut) */}
      <div className="flex flex-wrap gap-1.5">
        {m.niveaux.map((n) => {
          const on = sel === n.idx
          return (
            <button key={n.idx} type="button" onClick={() => setSel(on ? null : n.idx)}
              className={`h-8 rounded-md border px-3 text-[13px] ${on ? 'border-mint bg-mint text-mint-on' : 'border-line-2 text-txt hover:bg-surface-3'}`}>
              {n.label}
            </button>
          )
        })}
      </div>

      {sel == null && polys.some(p => p.kind === 'profil') &&
        <label className="flex items-center gap-2 text-xs text-txt-mut">
          <input type="checkbox" checked={profil} onChange={ev => voirProfil(ev.target.checked)} />
          Superposer le profil de terrain {axeCoupe}
        </label>}
      {/* scène */}
      <svg viewBox={m.viewBox} className="block h-auto w-full rounded-md" style={{ background: '#0C100E' }}
        role="img" aria-label="Maquette 3D du projet par niveau">
        {polys.map((p, i) => {
          // limite de parcelle : contour pointillé gris, sans aplat (contexte).
          if (p.kind === 'profil') return sel == null && profil ? (
            <polyline key={i} points={pointsAttr(p.pts)} fill="none" stroke="#ff876e" strokeWidth={2.2} />
          ) : null
          if (p.kind === 'parcelle') return (
            <polygon key={i} points={pointsAttr(p.pts)} fill="none" stroke="#9AA79F" strokeWidth={1.2}
              strokeDasharray="5 3" strokeOpacity={sel == null ? 0.55 : 0.2} />
          )
          const logt = estLogement(p)
          const op = opacite(p)
          const selNiveau = sel != null && p.niveau === sel
          const net = sel == null || selNiveau
          // contour : net sur les logements ; sur le NIVEAU CHOISI, contour marqué (chaque place du sous-sol
          // se détache une par une) ; effacé sur les niveaux estompés.
          const strokeOp = logt ? (net ? 0.5 : 0) : (selNiveau ? 0.7 : net ? 0.15 : 0)
          return (
            <polygon key={i} points={pointsAttr(p.pts)} fill={p.fill} fillOpacity={op}
              stroke="#0A0C0B" strokeWidth={logt ? 0.95 : selNiveau ? 0.4 : 0.25} strokeOpacity={strokeOp} />
          )
        })}
      </svg>

      <p className="min-h-[2.5rem] text-sm text-txt-mut">{phrase}</p>

      {/* légende complète : logements par type, puis cages/coursives, places, PPR, limite de parcelle */}
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {typesPresents.map((t) => (
          <span key={t} className="inline-flex items-center gap-1.5 text-xs text-txt-mut">
            <span className="inline-block h-3 w-3 rounded-sm" style={{ background: COULEUR_TYPE[t] ?? '#4ADE80' }} />{t}
          </span>
        ))}
        <span className="inline-flex items-center gap-1.5 text-xs text-txt-mut">
          <span className="inline-block h-3 w-3 rounded-sm" style={{ background: '#55615B' }} />Cages et coursives
        </span>
        {m.summary.placesDessinees > 0 && <span className="inline-flex items-center gap-1.5 text-xs text-txt-mut">
          <span className="inline-block h-3 w-3 rounded-sm" style={{ background: '#3A4640' }} />Places
        </span>}
        {polys.some(p => p.kind === 'ppr_bleue') && <span className="inline-flex items-center gap-1.5 text-xs text-txt-mut">
          <span className="inline-block h-3 w-3 rounded-sm" style={{ background: '#3B82F6' }} />PPR bleu
        </span>}
        {polys.some(p => p.kind === 'ppr_rouge') && <span className="inline-flex items-center gap-1.5 text-xs text-txt-mut">
          <span className="inline-block h-3 w-3 rounded-sm" style={{ background: '#C65E4C' }} />PPR rouge
        </span>}
        <span className="inline-flex items-center gap-1.5 text-xs text-txt-mut">
          <svg width="16" height="8" aria-hidden><line x1="0" y1="4" x2="16" y2="4" stroke="#9AA79F" strokeWidth="1.2" strokeDasharray="4 2" /></svg>Limite de parcelle
        </span>
      </div>
    </div>
  )
}

// phrase décrivant un niveau à partir de distribution_niveaux / stationnement (repli si le serveur n'en
// fournit pas) — n'invente aucun chiffre : ne lit que ce qui est compté.
function phraseNiveau(idx: number, label: string, dist: Distribution[], st: Maquette3DProps['stationnement']): string {
  if (idx === -1) {
    const n = st?.places_sous_sol ?? 0
    return `Sous-sol : ${n} place${n > 1 ? 's' : ''} de stationnement.`
  }
  const d = dist.find((x) => x.niveau === idx)
  if (!d) return ''
  const détail = Object.entries(d.par_type).filter(([, n]) => n > 0).map(([t, n]) => `${n} ${t}`).join(', ')
  const nom = label || (idx === 0 ? 'Rez-de-chaussée' : `Étage ${idx}`)   // « Combles » pour le dernier niveau si c'est le volume de toit
  const sdp = d.sdp_m2 ? `, soit ${Math.round(d.sdp_m2).toLocaleString('fr-FR')} m² clos estimés` : ''
  return `${nom} : ${détail}${sdp}.`
}
