import { useState } from 'react'
import type { FeatureCollection } from 'geojson'
import type { EtudeVariante } from '../../../lib/api'
import { PlanMasseSvg } from '../PlanMasseSvg'
import { Maquette3D } from './Maquette3DVue'

type Gradins = NonNullable<EtudeVariante['gradins']>

export function VuesGradins({ gradins, contexte }: { gradins: Gradins; contexte: FeatureCollection }) {
  const [vue, choisirVue] = useState<'coupe' | 'plan' | '3d'>('coupe')
  const [altitude, choisirAltitude] = useState<number>()
  const modele = gradins.modele
  if (!modele) return <PlanMasseSvg svg={gradins.coupe_svg} />

  const terrain = contexte.features.filter(f => ['assiette', 'parcelle', 'ppr_rouge', 'ppr_bleue', 'voie'].includes(f.properties?.kind))
  const dessin: FeatureCollection = { type: 'FeatureCollection', features: [...terrain, ...modele.objets] }
  const niveaux = new Map<number, Record<string, number>>()
  const parAltitude = new Map<number, typeof modele.objets>()
  for (const f of modele.objets) {
    const p = f.properties
    if (!p || !['module', 'noyau', 'coursive'].includes(p.kind)) continue
    const base = gradins.plateformes[p.ref]?.rdc_m
    if (!Number.isFinite(base) || !Number.isFinite(p.z_relatif_m)) continue
    const z = Math.round((base + p.z_relatif_m) * 100) / 100
    const plan = parAltitude.get(z) ?? []
    plan.push(f)
    parAltitude.set(z, plan)
    if (p.kind === 'module' && p.type_logement) {
      const types = niveaux.get(p.niveau) ?? {}
      types[p.type_logement] = (types[p.type_logement] ?? 0) + 1
      niveaux.set(p.niveau, types)
    }
  }
  const altitudes = [...parAltitude.keys()].sort((a, b) => a - b)
  const z = altitude !== undefined && parAltitude.has(altitude) ? altitude : altitudes[0]
  const distribution = [...niveaux].map(([niveau, par_type]) => ({ niveau, par_type }))
  return <div className="my-3">
    <div className="mb-2 flex flex-wrap gap-2" role="group" aria-label="Dessin en gradins">
      {([['coupe', 'Coupe en gradins'], ['plan', 'Plan par altitude'], ['3d', 'Maquette en gradins']] as const).map(([v, lib]) =>
        <button key={v} type="button" aria-pressed={vue === v} onClick={() => choisirVue(v)}
          className={vue === v ? 'rounded border border-mint px-2 py-1 text-mint' : 'rounded border border-line-2 px-2 py-1'}>{lib}</button>)}
    </div>
    {vue === 'coupe' && <PlanMasseSvg svg={gradins.coupe_svg} />}
    {vue === 'plan' && z !== undefined && <>
      <label className="flex items-center gap-2 text-sm">Altitude du plancher
        <select value={z} onChange={e => choisirAltitude(Number(e.target.value))} className="rounded border border-line-2 bg-surface px-2 py-1">
          {altitudes.map(a => <option value={a} key={a}>{a.toLocaleString('fr-FR', { minimumFractionDigits: 2 })} m</option>)}
        </select>
      </label>
      <PlanMasseSvg fc={{ type: 'FeatureCollection', features: [...terrain, ...(parAltitude.get(z) ?? [])] }} />
    </>}
    {vue === '3d' && <Maquette3D geojson={dessin} hauteurEtageM={modele.hauteur_etage_m} relief={modele} axeCoupe="B–B′"
      distribution={distribution} stationnement={null} />}
  </div>
}
