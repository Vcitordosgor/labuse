// ETUDE-ECRAN-1 (Lot C) — rendu React de la maquette 3D (SVG, sans bibliothèque). Rotation par quarts de
// tour, vue assemblée ou éclatée, sélection d'un niveau (les autres s'estompent, une phrase le décrit).
// Toute la géométrie vient du moteur (`creerMaquette3D`) : aucun chiffre en dur.
import { useMemo, useState } from 'react'
import type { FeatureCollection } from 'geojson'
import { creerMaquette3D, pointsAttr, COULEUR_TYPE, type Polygone } from './maquette3d'
import { Bouton } from '../../ui/Bouton'

interface Distribution { niveau: number; par_type: Record<string, number>; sdp_m2: number }

export interface Maquette3DProps {
  geojson: FeatureCollection
  hauteurEtageM: number
  distribution: Distribution[]
  stationnement: { mode?: string | null; places_sous_sol?: number | null; niveaux_sous_sol?: number | null } | null
  resume: { logements: number; places: number }
  // phrases serveur décrivant chaque niveau (facultatif) : on retombe sur une phrase générée sinon.
  phrasesNiveaux?: Record<number, string>
}

export function Maquette3D({ geojson, hauteurEtageM, distribution, stationnement, resume, phrasesNiveaux }: Maquette3DProps) {
  const m = useMemo(() => creerMaquette3D({ geojson, hauteurEtageM, distribution, stationnement, resume }),
    [geojson, hauteurEtageM, distribution, stationnement, resume])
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
    if (sel == null) return logt ? 1 : 0.34
    if (p.niveau === -99) return 0.1                 // contexte terrain très discret quand on isole un niveau
    if (p.niveau === sel) return logt ? 1 : 0.82     // niveau choisi : net
    return logt ? 0.1 : 0.05                          // autres niveaux : estompés
  }

  const phrase = sel == null
    ? 'Choisissez un niveau pour voir ce qu\'il contient. « Tourner » montre le projet sous ses quatre faces.'
    : (phrasesNiveaux?.[sel] ?? phraseNiveau(sel, distribution, stationnement))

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

      {/* scène */}
      <svg viewBox={m.viewBox} className="block h-auto w-full rounded-md" style={{ background: '#0C100E' }}
        role="img" aria-label="Maquette 3D du projet par niveau">
        {polys.map((p, i) => {
          const logt = estLogement(p)
          const op = opacite(p)
          const net = sel == null || p.niveau === sel
          // contour : net sur les logements et sur le niveau sélectionné (délimite les places), effacé ailleurs.
          const strokeOp = logt ? (net ? 0.5 : 0) : (sel != null && p.niveau === sel ? 0.45 : net ? 0.15 : 0)
          return (
            <polygon key={i} points={pointsAttr(p.pts)} fill={p.fill} fillOpacity={op}
              stroke="#0A0C0B" strokeWidth={logt ? 0.5 : 0.25} strokeOpacity={strokeOp} />
          )
        })}
      </svg>

      <p className="min-h-[2.5rem] text-sm text-txt-mut">{phrase}</p>

      {/* légende par type */}
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {typesPresents.map((t) => (
          <span key={t} className="inline-flex items-center gap-1.5 text-xs text-txt-mut">
            <span className="inline-block h-3 w-3 rounded-sm" style={{ background: COULEUR_TYPE[t] ?? '#4ADE80' }} />{t}
          </span>
        ))}
      </div>
    </div>
  )
}

// phrase décrivant un niveau à partir de distribution_niveaux / stationnement (repli si le serveur n'en
// fournit pas) — n'invente aucun chiffre : ne lit que ce qui est compté.
function phraseNiveau(idx: number, dist: Distribution[], st: Maquette3DProps['stationnement']): string {
  if (idx === -1) {
    const n = st?.places_sous_sol ?? 0
    return `Sous-sol : ${n} place${n > 1 ? 's' : ''} de stationnement.`
  }
  const d = dist.find((x) => x.niveau === idx)
  if (!d) return ''
  const détail = Object.entries(d.par_type).filter(([, n]) => n > 0).map(([t, n]) => `${n} ${t}`).join(', ')
  const nom = idx === 0 ? 'Rez-de-chaussée' : `Étage ${idx}`
  const sdp = d.sdp_m2 ? `, soit ${Math.round(d.sdp_m2).toLocaleString('fr-FR')} m² de plancher` : ''
  return `${nom} : ${détail}${sdp}.`
}
