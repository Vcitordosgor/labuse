import type { EtudeIn, EtudePayload, EtudePdfIn, EtudeVariante } from '../../../lib/api'

export type Solution = { demande: EtudePdfIn; resultat: EtudePayload; ref: string }

// Un seul paramètre change. La clé de l'ancien PDF ne doit pas accompagner le nouveau calcul.
export function retouche(source: EtudePdfIn, action: 'parking' | 'profondeur', profondeur?: number): EtudeIn {
  const d = { ...source }
  delete d.revision_id
  delete d.scenario_ref
  delete d.empreinte
  if (action === 'parking') {
    d.stationnement = source.stationnement === 'sous_sol' ? 'aerien' : 'sous_sol'
    if (d.stationnement === 'sous_sol') d.niveaux_sous_sol = 1
    else delete d.niveaux_sous_sol
  } else {
    if (profondeur == null || !Number.isFinite(profondeur) || profondeur < 8 || profondeur > 20) {
      throw new Error('Choisissez une profondeur entre 8 et 20 m.')
    }
    d.hypotheses = { ...source.hypotheses, profondeur_m: profondeur }
  }
  return d
}

export function signature(d: EtudeIn) {
  return JSON.stringify([d.idus, d.type_projet, d.programme, d.terrain, d.objectif])
}

export function surPlan(s: Solution) {
  return s.resultat.variantes?.find(v => v.ref === s.ref && !v.absente)
}

export function couches(nom: string, v: EtudeVariante): string[] {
  const choix: Array<[RegExp, string[]]> = [
    [/accès.*PPR/i, ['batiment_emprise', 'acces', 'allee', 'rampe', 'voie', 'ppr_rouge']],
    [/PPR/i, ['ppr_rouge', 'ppr_bleue']],
    [/recul|prospect/i, ['zone', 'voie', 'batiment_emprise']],
    [/emprise du sous-sol/i, ['sous_sol_emprise', 'rampe']],
    [/stationnement vélo/i, []],
    [/stationnement|desserte|rampe|accès/i, ['place', 'allee', 'acces', 'place_ss', 'allee_ss', 'rampe', 'voie']],
    [/pleine terre|perméabilité|espaces verts/i, ['espace_libre', 'sous_sol_emprise']],
    [/distance entre|emprise au sol|hauteur|étagée/i, ['batiment_emprise']],
  ]
  const kinds = choix.find(([re]) => re.test(nom))?.[1] ?? []
  return kinds.filter(k => v.geojson?.features.some(f => f.properties?.kind === k))
}

export function bilan(v: EtudeVariante, saisies: string[]) {
  if (saisies.length !== 5 || !saisies.every(s => /^\d+(?:[.,]\d{1,2})?$/.test(s))) return null
  const [vente, travaux, stationnement, foncier, divers] = saisies.map(s => Number(s.replace(',', '.')))
  const surface = v.programme.surface_tenue_m2
  const clos = v.resume.sdp_m2
  const places = v.stationnement.places
  if (surface == null || clos == null || places == null || !v.decision?.coherent) return null
  const recettes = vente * surface
  const cout = travaux * clos + stationnement * places + foncier + divers
  if (![recettes, cout].every(x => Number.isSafeInteger(Math.round(x * 100)))) return null
  return { recettes, cout, solde: recettes - cout }
}
