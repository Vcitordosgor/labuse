import type { EtudeIn } from '../../../lib/api'

export type Programme = NonNullable<EtudeIn['programme']>
const catalogue: Record<string, number> = { Studio: 20, T1: 30, T2: 56, T3: 70, T4: 80, T5: 95 }

export function initial(projet: string): Programme {
  return { mode: 'maximum', commande: true,
    parts: ['etudiante', 'senior'].includes(projet) ? { Studio: 100 } : { T2: 30, T3: 40, T4: 30 },
    ...(projet === 'collectif_villas' ? { part_villas: 10, type_villa: 'T5' as const } : {}) }
}

export function valide(p: Programme) {
  const valeurs = Object.values(p.parts ?? {})
  return valeurs.every(x => x >= 0 && x <= 100 && Math.round(x*10) === x*10)
    && valeurs.reduce((a,b) => a+Math.round(b*10),0) === 1000
    && (p.part_villas == null || (p.part_villas > 0 && p.part_villas < 100 && Number.isInteger(p.part_villas*10)))
    && Object.values(p.surfaces ?? {}).every(x => x >= 20 && x <= 160)
}

export function description(p: Programme) {
  const resume = Object.entries(p.parts ?? {}).filter(([,n]) => n).map(([k,n]) =>
    n.toLocaleString('fr-FR') + ' % ' + k + ' · ' + (p.surfaces?.[k] ?? catalogue[k]) + ' m²' + (p.surfaces?.[k] ? '' : ' estimés'))
  if (p.part_villas) resume.push(p.part_villas + ' % du total en villas ' + p.type_villa + ' · ' +
    (p.surfaces?.Villa ?? catalogue[p.type_villa ?? 'T4']) + ' m²' + (p.surfaces?.Villa ? '' : ' estimés'))
  return resume.join(' / ') + (p.interieur ? ' · surfaces saisies hors varangue' : ' · varangue comprise')
}

export function ProgrammeCommande({ projet, valeur, choisir }: {
  projet: string; valeur?: Programme; choisir: (p?: Programme) => void
}) {
  const p = valeur
  const css = 'w-full rounded border border-line-2 bg-surface-2 p-2'
  function surface(k: string) {
    if (!p) return null
    return <input className={css} aria-label={'Surface ' + k} type="number" step="any" min={20} max={160}
      placeholder={String(catalogue[k === 'Villa' ? p.type_villa ?? 'T4' : k])}
      disabled={k !== 'Villa' && !p.parts?.[k]} value={p.surfaces?.[k] ?? ''}
      onChange={e => {
        const surfaces = { ...p.surfaces }
        if (e.target.value) surfaces[k] = Number(e.target.value)
        else delete surfaces[k]
        choisir({ ...p, surfaces })
      }} />
  }
  return <section className="mt-4 rounded-md border border-line-2 p-4 text-sm">
    <label><input type="checkbox" checked={!!p} onChange={e => choisir(e.target.checked ? initial(projet) : undefined)} /> Programme commandé</label>
    {p && <>
      <p className="my-2">Maximum à cinq points près par type. Chaque type demandé doit rester présent. Une surface vide utilise la valeur estimée en gris.</p>
      <div className="grid grid-cols-3 items-center gap-2"><span>Appartements</span><span>Part (%)</span><span>Surface (m²)</span></div>
      {Object.keys(catalogue).map(k => <div key={k} className="my-1 grid grid-cols-3 items-center gap-2">
        <span>{k}</span><input aria-label={'Part ' + k} type="number" step="0.1" min={0} max={100}
          className={css} value={p.parts?.[k] ?? ''} onChange={e => {
            const parts = { ...p.parts }, surfaces = { ...p.surfaces }
            if (e.target.value) parts[k] = Number(e.target.value)
            else delete parts[k]
            if (!parts[k]) delete surfaces[k]
            choisir({ ...p, parts, surfaces })
          }} />{surface(k)}
      </div>)}
      <p>Total appartements · {Object.values(p.parts ?? {}).reduce((a,b) => a+b,0).toLocaleString('fr-FR')} %</p>
      {projet === 'collectif_villas' && <>
        <p className="mt-3">Villas · part de toute l’opération (%) et surface (m²)</p>
        <div className="my-2 grid grid-cols-3 gap-2">
          <select className={css} aria-label="Type de villa" value={p.type_villa}
            onChange={e => choisir({ ...p, type_villa: e.target.value as 'T4' | 'T5' })}>
            <option>T4</option><option>T5</option></select>
          <input className={css} aria-label="Part villas" type="number" min={0.1} max={99.9} step={0.1}
            value={p.part_villas || ''} onChange={e => choisir({ ...p, part_villas: Number(e.target.value) })} />
          {surface('Villa')}
        </div></>}
      <label><input type="checkbox" checked={!!p.interieur} onChange={e => choisir({ ...p, interieur: e.target.checked })} /> Surfaces saisies hors varangue (aucune varangue ajoutée)</label>
      {!valide(p) && <p role="alert">Total attendu de 100 % pour les appartements. Parts au dixième de point, surfaces de 20 à 160 m².</p>}
    </>}
  </section>
}
