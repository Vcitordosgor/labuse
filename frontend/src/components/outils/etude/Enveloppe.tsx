import type { EnveloppeEtude, ParametresEnveloppe } from '../../../lib/api'

export const defauts = { prudent: 60, haut: 85, rendement_bas: 70, rendement_haut: 80, ouvrage: 22, surface: 15, comble: 60 }
const labels = {
  prudent: 'Emprise prudente (%)', haut: 'Emprise haute (%)', rendement_bas: 'Rendement prudent (%)',
  rendement_haut: 'Rendement haut (%)', ouvrage: 'Ouvrage (m²/place)', surface: 'Surface (m²/place)', comble: 'Combles ou attique (%)',
}
const cles = Object.keys(labels) as Array<keyof ParametresEnveloppe>
const mini = (k: keyof ParametresEnveloppe) => k === 'comble' ? 0 : k === 'ouvrage' || k === 'surface' ? 12.5 : 1
export const valide = (p: ParametresEnveloppe) => cles.every(k => p[k] >= mini(k) && p[k] <= 100) &&
  p.prudent <= p.haut && p.rendement_bas <= p.rendement_haut

export function Reglages({ valeur, changer }: { valeur: ParametresEnveloppe; changer: (p: ParametresEnveloppe) => void }) {
  return <details className="rounded border border-line p-3 text-sm">
    <summary className="cursor-pointer text-mint">Hypothèses de la fourchette</summary>
    <p className="my-2 text-xs">L’emprise est la part du sol utilisable bâtie. Le rendement convertit le plancher en surface habitable. Les valeurs initiales sont des hypothèses inspirées d’esquisses locales, pas des normes. Ces réglages ne modifient ni le dessin ni le bilan.</p>
    {cles.map(k => <label key={k} className="my-1 flex items-center justify-between gap-1 text-xs">{labels[k]}
      <input className="w-16 rounded border border-line bg-surface-2 p-1" type="number" step="any" min={mini(k)} max={100}
        value={Number.isFinite(valeur[k]) ? valeur[k] : ''} onChange={e => changer({ ...valeur, [k]: e.target.valueAsNumber })} />
    </label>)}
    {!valide(valeur) && <p role="alert">Vérifiez les bornes et les surfaces par place (12,5 à 100 m²). La valeur prudente doit rester sous la valeur haute ou l’égaler.</p>}
    <button className="mt-1 text-mint underline" type="button" onClick={() => changer(defauts)}>Rétablir les hypothèses initiales</button>
  </details>
}

const fr = (v: number) => v.toLocaleString('fr-FR')
export function Enveloppe({ estimation: e, plan, compact }: { estimation?: EnveloppeEtude; plan?: number | null; compact?: boolean }) {
  if (!e) return null
  if ('motif' in e) return <p className="text-sm text-amber">Enveloppe non établie · {e.motif}</p>
  const { prudent: a, haut: b, hypotheses: p } = e
  return <div className="mb-3 border-b border-line pb-3 text-sm">
    {compact ? <p><strong className="text-mint">{a.logements} à {b.logements}</strong> · {a.limite === b.limite ? a.limite : a.limite + ' / ' + b.limite}</p> : <div className="flex flex-wrap gap-x-8 gap-y-2">
      <div>Capacité selon l’enveloppe réglementaire
        <p><strong className="text-lg text-mint">De {a.logements} à {b.logements} logements</strong> · estimation, non dessinée</p>
        <p className="text-xs text-txt-mut">Limites · {a.limite === b.limite ? a.limite : a.limite + ' / ' + b.limite}</p>
      </div>
      <div>Plan dessiné<p className="text-lg font-semibold">{plan == null ? 'Non établi' : plan + ' logements'}</p></div>
    </div>}
    {plan != null && plan < a.logements && <p className="mt-1 text-amber">Le plan dessiné n’utilise pas toute l’enveloppe ; un architecte peut loger davantage.</p>}
    {plan != null && plan > b.logements && <p role="alert" className="text-coral">Incohérence à vérifier. Le plan dépasse la borne haute.</p>}
    <details className="mt-1 text-xs">
      <summary className="cursor-pointer text-mint">Calcul et hypothèses de l’estimation</summary>
      <p className="my-2">{e.surfaces} · moyenne pondérée {fr(e.moyenne_m2)} m². Étage de {fr(e.etage_m)} m. Réserve de sol {fr(e.sol_reserve_m2)} m².</p>
      <p>Combles ou attique jusqu’à {fr(p.comble)} % · {fr(p.ouvrage)} m²/place en ouvrage · {fr(p.surface)} m²/place en surface.</p>
      {[a, b].map((v,i) => <p key={i} className="my-2"><strong>{i ? 'Haute' : 'Prudente'}</strong> · {fr(i ? p.haut : p.prudent)} % de {fr(v.utilisable_m2)} m² utilisables après reculs et plafonds, soit {fr(v.bati_m2)} m² bâtis · {v.niveaux} niveaux + {fr(v.comble_pct)} % sous toiture · {fr(v.plancher_m2)} m² de plancher à {fr(i ? p.rendement_haut : p.rendement_bas)} % de rendement, soit {fr(v.habitable_m2)} m² habitables · {v.places} places dont {v.ouvrage} en ouvrage{v.niveaux_parking > 0 ? (v.niveaux_parking === 1 ? ' sur un niveau' : ' sur deux niveaux') : ''}, {v.rdc} au RDC et {v.surface} en surface.</p>)}
      <p>{e.source}. {e.note} Réglages à l’étape Programme. Seul le plan sert au bilan.</p>
    </details>
  </div>
}
