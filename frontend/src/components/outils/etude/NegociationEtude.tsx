import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { postEtude, type EtudeVariante } from '../../../lib/api'
import { fmtDec, fmtInt } from '../../../lib/format'
import { bilan, retouche, signature, surPlan, type Solution } from './negociation'

const action = 'rounded-md border border-line-2 px-3 py-1.5 text-sm text-mint hover:bg-surface-3 disabled:opacity-50'
const champ = 'w-24 rounded-md border border-line-2 bg-surface-1 px-2 py-1 text-right tabular-nums text-txt-hi'

function Ligne({ titre, a, b }: { titre: string; a?: string | number | null; b?: string | number | null }) {
  return <tr className="border-t border-line"><th className="py-1 text-left font-normal text-txt-mut">{titre}</th><td>{a ?? '—'}</td><td>{b ?? '—'}</td></tr>
}

export function Comparer({ actuel, autre, garder, choisir }: {
  actuel: Solution; autre?: Solution; garder: (s: Solution) => void; choisir: () => void
}) {
  const [prof, setProf] = useState('')
  const m = useMutation({
    mutationFn: async (choix: 'parking' | 'profondeur') => {
      const demande = retouche(actuel.demande, choix, Number(prof.replace(',', '.')))
      const resultat = await postEtude(demande)
      const ref = resultat.variantes?.find(v => !v.absente && v.role === 'votre_programme')?.ref
      if (!ref) throw new Error(resultat.message || 'Aucun plan calculé pour cet essai.')
      if (!resultat.revision_id) throw new Error('Cet essai n’a pas pu être archivé.')
      if (resultat.revision_id === actuel.resultat.revision_id) throw new Error('Cet essai reprend le calcul affiché.')
      return { demande, resultat, ref }
    },
    onSuccess: garder,
  })
  const a = surPlan(actuel)
  const b = autre && signature(autre.demande) === signature(actuel.demande) ? surPlan(autre) : null
  if (!a) return null
  const mode = (v: EtudeVariante) => v.stationnement.mode === 'sous_sol' ? 'Sous-sol' : v.stationnement.mode === 'aerien' ? 'Aérien' : '—'
  const mesure = (x?: number | null) => x == null ? '—' : fmtDec(x, 1)
  return <details className="rounded-md border border-line bg-surface-2 p-3 text-sm">
    <summary className="cursor-pointer font-medium text-txt-hi">Comparer à demande constante</summary>
    <p className="my-2 text-xs text-txt-mut">Même terrain, mêmes logements et mêmes surfaces demandées. Chaque essai est recalculé et contrôlé. Le plan affiché reste celui du PDF.</p>
    <div className="flex flex-wrap items-center gap-2">
      <button type="button" className={action} disabled={m.isPending} onClick={() => m.mutate('parking')}>
        {actuel.demande.stationnement === 'sous_sol' ? 'Tester le parking aérien' : 'Tester un sous-sol'}
      </button>
      <label>Profondeur <input aria-label="Profondeur de la barre" className={champ} inputMode="decimal" placeholder="8 à 20" value={prof} onChange={e => setProf(e.target.value)} /> m</label>
      <button type="button" className={action} disabled={m.isPending || !prof} onClick={() => m.mutate('profondeur')}>Tester cette profondeur</button>
    </div>
    {m.isPending && <p role="status" className="mt-2">Calcul en cours. Le dessin actuel est conservé.</p>}
    {m.error && <p className="mt-2 text-amber" role="alert">{m.error.message}</p>}
    {autre && b && <>
      <table className="my-3 w-full text-right text-xs tabular-nums">
        <thead><tr><th /><th>Affiché · {actuel.resultat.revision_id?.slice(3, 11)}</th><th>Autre · {autre.resultat.revision_id?.slice(3, 11)}</th></tr></thead>
        <tbody>
          <Ligne titre="Parking" a={mode(a)} b={mode(b)} />
          <Ligne titre="Profondeur imposée (m)" a={actuel.demande.hypotheses?.profondeur_m ?? 'Libre'} b={autre.demande.hypotheses?.profondeur_m ?? 'Libre'} />
          <Ligne titre="Logements au plan" a={a.resume.logements} b={b.resume.logements} />
          <Ligne titre="Manque par rapport à la demande" a={a.decision?.manque} b={b.decision?.manque} />
          {Array.from(new Set([a,b].flatMap(v => v.decision?.lignes.map(l => l.type) ?? []))).sort().map(k =>
            <Ligne key={k} titre={k + ' au plan'} a={a.programme.par_type[k] ?? 0} b={b.programme.par_type[k] ?? 0} />)}
          <Ligne titre="Clos estimé (m²)" a={mesure(a.resume.sdp_m2)} b={mesure(b.resume.sdp_m2)} />
          <Ligne titre="Places dessinées / besoin" a={a.stationnement.places + ' / ' + (a.stationnement.places_imposees ?? '—')} b={b.stationnement.places + ' / ' + (b.stationnement.places_imposees ?? '—')} />
          <Ligne titre="Sol disponible (m²)" a={mesure(a.pleine_terre_m2)} b={mesure(b.pleine_terre_m2)} />
          <Ligne titre="Verdict" a={a.decision?.statut} b={b.decision?.statut} />
        </tbody>
      </table>
      <button type="button" disabled={m.isPending} className={action} onClick={choisir}>Afficher l’autre plan et son dossier</button>
    </>}
  </details>
}

const champs = ['Vente par m² de logement avec varangue', 'Travaux par m² clos hors parking', 'Coût par place dessinée', 'Foncier de toute l’assiette', 'Autres coûts de l’opération']

export function BilanVariante({ solution, ouvrir }: { solution: Solution; ouvrir?: () => void }) {
  const [saisies, setSaisies] = useState(champs.map(() => ''))
  const v = surPlan(solution)
  if (!v) return null
  const b = bilan(v, saisies)
  return <details className="rounded-md border border-line bg-surface-2 p-3 text-sm">
    <summary className="cursor-pointer font-medium text-txt-hi">Bilan de cette variante</summary>
    <p className="my-2 text-xs text-txt-mut">{solution.resultat.revision_id?.slice(3,11)} · {v.role_label} · {v.resume.logements} logements · {v.stationnement.places} places</p>
    <p className="mb-2 text-xs">Hypothèses en euros HT sur toute l’assiette. Saisissez les cinq postes, y compris les zéros. Simulation locale, hors PDF, effacée au changement de plan.</p>
    {champs.map((champNom, i) => <label key={champNom} className="my-1 flex items-center justify-between gap-2 text-xs">
      {champNom}<input className={champ} inputMode="decimal" value={saisies[i]} placeholder="—"
        onChange={e => setSaisies(saisies.map((x,j) => i === j ? e.target.value : x))} />
    </label>)}
    {b ? <div className="mt-3 space-y-1 tabular-nums">
      <p>Recettes estimées {fmtInt(b.recettes)} €</p><p>Coût total saisi {fmtInt(b.cout)} €</p>
      <strong className={b.solde < 0 ? 'text-coral' : 'text-mint'}>Solde avant impôt {fmtInt(b.solde)} €</strong>
    </div> : <p className="my-2 text-xs text-txt-mut">Solde non calculé. Vérifier les montants et les surfaces du plan.</p>}
    {ouvrir && <button type="button" className={action} onClick={ouvrir}>Ouvrir le bilan détaillé</button>}
  </details>
}
