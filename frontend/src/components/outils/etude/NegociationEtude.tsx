import { useCalculEtude } from './useCalculEtude'
import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { type EtudeHypothesesEconomiques, type EtudeVariante } from '../../../lib/api'
import type { useBasePrix } from './useBasePrix'
import { fmtDec } from '../../../lib/format'
import { bilan, reserveFonciere, montantCentimes, retouche, signature, surPlan, type Solution } from './negociation'

const action = 'rounded-md border border-line-2 px-3 py-1.5 text-sm text-mint hover:bg-surface-3 disabled:opacity-50'
const champ = 'w-24 rounded-md border border-line-2 bg-surface-1 px-2 py-1 text-right tabular-nums text-txt-hi'

function Ligne({ titre, a, b }: { titre: string; a?: string | number | null; b?: string | number | null }) {
  return <tr className="border-t border-line"><th className="py-1 text-left font-normal text-txt-mut">{titre}</th><td>{a ?? '—'}</td><td>{b ?? '—'}</td></tr>
}

export function Comparer({ actuel, autre: comparaisonChoisie, base, garder, choisir }: {
  actuel: Solution; autre?: Solution; base: ReturnType<typeof useBasePrix>; garder: (s: Solution) => void; choisir: (s: Solution) => void
}) {
  const [prof, setProf] = useState('')
  const { calculer, attente } = useCalculEtude()
  const m = useMutation({
    mutationFn: async (choix: 'parking' | 'profondeur') => {
      const demande = retouche(actuel.demande, choix, Number(prof.replace(',', '.')))
      const resultat = await calculer(demande)
      const ref = resultat.variantes?.find(v => !v.absente && v.role === 'votre_programme')?.ref
      if (!ref && choix === 'parking' && demande.stationnement === 'aerien' && resultat.verdict === 'Aucun plan trouvé sous ces hypothèses') {
        return { issue: 'sans_plan_surface' as const, motif: resultat.message || resultat.verdict }
      }
      if (!ref) throw new Error(resultat.message || 'Aucun plan calculé pour cet essai.')
      if (!resultat.revision_id) throw new Error('Cet essai n’a pas pu être archivé.')
      if (resultat.revision_id === actuel.resultat.revision_id) throw new Error('Cet essai reprend le calcul affiché.')
      return { issue: 'plan' as const, solution: { demande, resultat, ref } }
    },
    onSuccess: essai => { if (essai.issue === 'plan') garder(essai.solution) },
  })
  const a = surPlan(actuel)
  const mode = (v: EtudeVariante) => v.stationnement.mode === 'rdc' ? 'RDC sous immeuble' : v.stationnement.mode === 'sous_sol' ? 'Sous-sol' : v.stationnement.mode === 'aerien' ? 'Aérien' : '—'
  const mesure = (x?: number | null) => x == null ? '—' : fmtDec(x, 1)
  const gradins = a?.gradins
  const tropBas = (gradins?.sous_sol_initial?.places_entieres ?? 0) > 0
  const essaiSurface = base.surfaceRequise
  const surface = essaiSurface ? base.solution : undefined
  const planSurface = surface && surPlan(surface)
  const autre = comparaisonChoisie ?? surface
  const b = autre && signature(autre.demande) === signature(actuel.demande) ? surPlan(autre) : null
  if (!a) return null
  const fiable = (v: EtudeVariante) => v.decision?.coherent && v.decision.plan === v.resume.logements
  const comparerParking = <button type="button" className={action} disabled={m.isPending} onClick={() => m.mutate('parking')}>
    {actuel.demande.stationnement === 'sous_sol' ? 'Tester le stationnement en surface' : 'Tester un sous-sol'}
  </button>
  return <section className="rounded-md border border-line bg-surface-2 p-3 text-sm">
    {tropBas && gradins && <p className="mb-2 font-medium text-txt-hi">Avec {gradins.logements} logements en gradins, le parking initial ne tient pas sous les planchers.</p>}
    {essaiSurface && <div className="mb-2 space-y-2">
      <p className="font-medium text-txt-hi">Sous-sol à confier à un architecte. L’accès depuis la rue jusqu’aux places reste à démontrer.</p>
      {surface && planSurface
        ? <><p role="status"><strong>Base de prix en surface · {planSurface.resume.logements} logements</strong>{fiable(a) && ` contre ${a.resume.logements} sur le plan affiché`}, avec {planSurface.stationnement.places} places dessinées{planSurface.stationnement.places_imposees == null ? ' pour un besoin inconnu' : ` pour ${planSurface.stationnement.places_imposees} demandées`}. {planSurface.decision?.statut}{reserveFonciere(planSurface) ? ' · Prix foncier en attente.' : ''}</p>
          <button type="button" className={action} onClick={() => choisir(surface)}>Voir le plan en surface</button></>
        : base.recherche.isError ? <><p role="alert">Base de prix indisponible. {base.recherche.error.message}</p>
          <button className={action} type="button" onClick={() => base.recherche.refetch()}>Réessayer le plan en surface</button></>
        : base.recherche.data?.motif ? <><p role="status">Faute de plan en surface utilisable, le prix reste en attente.</p>
          <details><summary>Voir le détail de l’essai</summary><p>{base.recherche.data.motif}</p></details></>
        : <p role="status">{base.recherche.fetchStatus === 'fetching' ? (base.attente ?? 'Préparation du plan en surface pour le prix…') : 'Base de prix en attente d’une révision vérifiable.'}</p>}
    </div>}
    {m.data?.issue === 'sans_plan_surface' && <div className="mb-2">
      <p role="status">Faute de plan en surface pour ce programme, faites étudier une autre implantation par un architecte.</p>
      {m.data.motif && <details className="mt-1 text-xs"><summary className="cursor-pointer text-mint">Voir le détail de l’essai</summary><p>{m.data.motif}</p></details>}
    </div>}
    {m.isPending && <p role="status" className="mb-2">{attente ?? 'Calcul en cours. Le dessin actuel est conservé.'}</p>}
    {m.error && <p className="mb-2 text-amber" role="alert">{m.error.message}</p>}
    <details>
    <summary className="cursor-pointer font-medium text-txt-hi">Comparer à demande constante</summary>
    <p className="my-2 text-xs text-txt-mut">Même terrain, mêmes logements et mêmes surfaces demandées. Chaque essai est recalculé et contrôlé. Le plan affiché reste celui du PDF.</p>
    <div className="flex flex-wrap items-center gap-2">
      {!essaiSurface && comparerParking}
      <label>Profondeur <input aria-label="Profondeur de la barre" className={champ} inputMode="decimal" placeholder="8 à 20" value={prof} onChange={e => setProf(e.target.value)} /> m</label>
      <button type="button" className={action} disabled={m.isPending || !prof} onClick={() => m.mutate('profondeur')}>Tester cette profondeur</button>
    </div>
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
      <button type="button" disabled={m.isPending} className={action} onClick={() => choisir(autre)}>Afficher l’autre plan et son dossier</button>
    </>}
  </details>
  </section>
}

const champs = ['Vente par m² de logement avec varangue', 'Travaux par m² clos hors parking', 'Coût par place dessinée', 'Foncier de toute l’assiette', 'Autres coûts de l’opération']

const cles = ['vente_m2', 'travaux_m2', 'parking_place', 'foncier', 'autres'] as const
const euros = (n: number) => n.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'

export function BilanVariante({ solution, enSurface, ouvrir, exporter, enCours }: {
  solution: Solution; enSurface?: boolean; ouvrir?: () => void; exporter: (h: EtudeHypothesesEconomiques) => void; enCours: boolean
}) {
  const revision = solution.resultat.revision_id
  const enregistree = solution.demande.annexe_economique
  const h = enregistree?.revision_id === revision && enregistree?.scenario_ref === solution.ref ? enregistree : undefined
  const [saisies, setSaisies] = useState(cles.map(k => h?.[k] ?? ''))
  const [cible, setCible] = useState(h?.solde_vise ?? '')
  const [source, setSource] = useState(h?.source ?? '')
  const objectif = montantCentimes(cible)
  const v = surPlan(solution)
  if (!v) return null
  const reserve = reserveFonciere(v)
  const b = bilan(v, saisies)
  const liaison = v.stationnement.liaison
  const accesParking = (liaison?.manoeuvre?.virages_a_plat && liaison.avis) || (v.stationnement.mode === 'sous_sol'
    ? 'La desserte des places chiffrées en sous-sol reste à démontrer.' : undefined)
  return <details className="rounded-md border border-line bg-surface-2 p-3 text-sm">
    <summary className="cursor-pointer font-medium text-txt-hi">{enSurface ? 'Bilan de la base de prix en surface' : 'Bilan de cette variante'}</summary>
    <p className="my-2 text-xs text-txt-mut">{solution.resultat.revision_id?.slice(3,11)} · {v.role_label} · {v.resume.logements} logements · {v.stationnement.places} places</p>
    {v.stationnement.prix_sous_reserve && <p className="text-amber">Prix sous réserve · rampe d'accès à confirmer par l'architecte.</p>}
    {reserve && <p className="mb-2"><strong>Prix foncier en attente.</strong> {reserve}</p>}
    <p className="mb-2 text-xs">Hypothèses en euros HT sur toute l’assiette. Saisissez les cinq postes, y compris les zéros. Le prix de vente s’applique aux logements dessinés à leurs surfaces saisies par type, varangues comprises.</p>
    <p className="mb-2 text-xs text-txt-mut">La valeur foncière DVF inclut la TVA éventuelle. Un prix communal par m² bâti doit être rapproché de votre prix HT par m² avec varangues. <a className="text-mint underline" href="https://explore.data.gouv.fr/fr/immobilier?onglet=faq" target="_blank" rel="noreferrer">Lire la méthode DVF</a></p>
    {solution.resultat.marche_vefa && <details className="my-2 text-xs">
      <summary className="cursor-pointer text-mint">Ventes en VEFA dans la commune</summary>
      {solution.resultat.marche_vefa.etat === 'lu' ? <>
        <p>Ventes avec un prix au m² utilisable · {solution.resultat.marche_vefa.ventes} sur {solution.resultat.marche_vefa.annees} ans, jusqu’au {solution.resultat.marche_vefa.fin.split('-').reverse().join('/')}. Seuil du profil · {solution.resultat.marche_vefa.seuil} ventes.</p>
        <p>{solution.resultat.marche_vefa.mediane_ttc_m2_bati == null ? 'Échantillon insuffisant pour publier une médiane.'
          : `Médiane communale · ${solution.resultat.marche_vefa.mediane_ttc_m2_bati.toLocaleString('fr-FR')} € TTC par m² bâti d’habitation. Un acte peut comprendre d’autres lots.`}</p>
      </> : <p>Référence communale indisponible lors du calcul de cette révision.</p>}
      <a className="text-mint underline" href="https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres-geolocalisees" target="_blank" rel="noreferrer">Source DGFiP · DVF géolocalisées</a>
    </details>}
    {champs.map((champNom, i) => <label key={champNom} className="my-1 flex items-center justify-between gap-2 text-xs">
      {champNom}<input className={champ} inputMode="decimal" value={saisies[i]} placeholder="—"
        onChange={e => setSaisies(saisies.map((x,j) => i === j ? e.target.value : x))} />
    </label>)}
    <p className="my-2 text-xs text-txt-mut">Vérifiez que les coûts couvrent démolition, soutènements, réseaux, honoraires, financement, frais d’acquisition, taxes et aléas.</p>
    <label className="my-2 flex items-center justify-between gap-2 text-xs">Solde avant impôt à conserver (€ HT, facultatif)
      <input className={champ} inputMode="decimal" value={cible} placeholder="—" onChange={e => setCible(e.target.value)} />
    </label>
    <label className="my-2 block text-xs">Référence du chiffrage (facultative)
      <input className="mt-1 w-full rounded border border-line-2 bg-surface-1 px-2 py-1" maxLength={240} value={source} onChange={e => setSource(e.target.value)} />
    </label>
    {b ? <div className="mt-3 space-y-1 tabular-nums">
      <p>Recettes estimées {euros(b.recettes)}</p><p>Coût total saisi {euros(b.cout)}</p>
      <p><strong className={b.solde < 0 ? 'text-coral' : 'text-mint'}>Solde avant impôt {euros(b.solde)}</strong></p>
      {objectif != null && !reserve && <p>{b.disponibleCentimes >= objectif ? 'Foncier disponible pour ce solde' : 'Déficit avant tout achat de terrain'} · {euros(Math.abs(b.disponibleCentimes - objectif) / 100)}</p>}
      {[v.decision?.lecture?.acces_isole, accesParking].filter(Boolean).map(texte =>
        <p key={texte} className="text-xs text-txt-mut"><b>Accès sur ce plan</b> · {texte}</p>)}
      {cible !== '' && objectif == null && <p role="alert">Vérifiez le solde à conserver.</p>}
      {revision && <button type="button" className={action} disabled={enCours || (cible !== '' && objectif == null)} onClick={() => {
        const [vente_m2, travaux_m2, parking_place, foncier, autres] = saisies.map(x => x.replace(',', '.'))
        exporter({ revision_id: revision, scenario_ref: solution.ref, vente_m2, travaux_m2, parking_place, foncier, autres,
          solde_vise: cible === '' ? null : cible.replace(',', '.'), source: source.trim() })
      }}>Exporter le dossier avec ce bilan</button>}
    </div> : <p className="my-2 text-xs text-txt-mut">Solde non calculé. Vérifier les montants et les surfaces du plan.</p>}
    {ouvrir && !reserve && <button type="button" className={action} onClick={ouvrir}>Ouvrir le bilan détaillé</button>}
  </details>
}
