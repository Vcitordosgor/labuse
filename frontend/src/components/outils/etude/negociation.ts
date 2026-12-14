import type { EtudeIn, EtudePayload, EtudePdfIn, EtudeVariante } from '../../../lib/api'

export type Solution = { demande: EtudePdfIn; resultat: EtudePayload; ref: string }

// Un seul paramètre change. La clé de l'ancien PDF ne doit pas accompagner le nouveau calcul.
export function retouche(source: EtudePdfIn, action: 'parking' | 'profondeur', profondeur?: number): EtudeIn {
  const d = { ...source }
  delete d.annexe_economique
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

export function reserveFonciere(v: EtudeVariante) {
  const echecs = (v.controles ?? []).filter(c => c.resultat === 'Échoué' && c.nom).map(c => c.nom)
  if (echecs.length) return 'Contrôle en échec · ' + [...new Set(echecs)].join(', ')
  if (v.decision?.statut === 'À revoir' || v.decision?.controles?.['Échoué']) return 'Le plan est à revoir.'
  if (v.decision?.lecture?.acces_isole) return 'La desserte d’une partie des logements reste à justifier.'
  if (v.controles?.some(c => c.nom === 'Accès en zone rouge (PPR)' && c.resultat === 'À confirmer')) {
    return 'Le raccord à la rue traverse la zone rouge du PPR. Sa recevabilité reste à établir.'
  }
  return null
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

export function montantCentimes(saisie: string) {
  if (!/^\d{1,12}(?:[.,]\d{1,2})?$/.test(saisie)) return null
  const [unites, centimes = ''] = saisie.replace(',', '.').split('.')
  return Number(unites) * 100 + Number(centimes.padEnd(2, '0'))
}

export function sousSolAConfier(v: EtudeVariante, modeDemande?: EtudeIn['stationnement']) {
  // Les anciennes révisions ne certifiaient jamais la continuité depuis la rue.
  return (v.stationnement?.mode ?? modeDemande) === 'sous_sol' && !v.stationnement?.prix_sous_reserve && v.decision?.sous_sol_a_confier !== false
}

export function bilan(v: EtudeVariante, saisies: string[]) {
  if (sousSolAConfier(v) || saisies.length !== 5 || !v.decision?.coherent || !Number.isInteger(v.resume.logements) ||
      v.resume.logements < 0 || v.decision.plan !== v.resume.logements) return null
  const quantites = [v.programme.surface_tenue_m2, v.resume.sdp_m2, v.stationnement.places, 1, 1]
  const lignes: number[] = []
  for (const [i, quantite] of quantites.entries()) {
    const tarif = montantCentimes(saisies[i])
    if (tarif == null || quantite == null || !Number.isFinite(quantite) || quantite < 0) return null
    // Les quantités archivées sont publiées au dixième de m². Calcul entier, puis
    // un arrondi au centime par ligne, comme dans le dossier joint à la révision.
    const milli = Math.round(quantite * 1000)
    if (Math.abs(milli - quantite * 1000) > 1e-6) return null
    const produit = tarif * milli
    if (!Number.isSafeInteger(produit)) return null
    lignes.push(Math.floor(produit / 1000) + (produit % 1000 >= 500 ? 1 : 0))
  }
  const [recettes, travaux, stationnement, foncier, divers] = lignes
  const cout = travaux + stationnement + foncier + divers
  if (!Number.isSafeInteger(cout)) return null
  return { recettes: recettes / 100, cout: cout / 100, solde: (recettes - cout) / 100,
    disponibleCentimes: recettes - travaux - stationnement - divers }
}

export function nomParking(d: EtudeIn) {
  if (d.stationnement === 'rdc') return 'RDC sous immeuble'
  if (d.stationnement === 'sous_sol') return d.niveaux_sous_sol === 2 ? 'Deux sous-sols' : 'Un sous-sol'
  return 'Surface'
}

export async function chercherStationnement(body: EtudeIn, calculer: (d: EtudeIn) => Promise<EtudePayload>,
  signal: AbortSignal, progression: (message: string) => void) {
  const essais: Solution[] = []
  const demandes = body.programme?.mode === 'maximum' && body.type_projet !== 'maisons' ? [
    { ...body, stationnement: 'aerien', niveaux_sous_sol: undefined },
    { ...body, stationnement: 'rdc', niveaux_sous_sol: undefined },
    { ...body, stationnement: 'sous_sol', niveaux_sous_sol: 1 },
    { ...body, stationnement: 'sous_sol', niveaux_sous_sol: 2 },
  ].filter(d => (!body.programme?.rdc && body.type_projet !== 'foyers' && body.type_projet !== 'collectif_villas') || d.stationnement !== 'rdc') : [body]
  let meilleure: Solution | undefined
  let capacite = 0
  for (const demande of demandes) {
    signal.throwIfAborted()
    if (demandes.length > 1) progression(nomParking(demande))
    const resultat = await calculer(demande)
    signal.throwIfAborted()
    const plan = resultat.variantes?.find(v => !v.absente && v.role === 'votre_programme')
    const essai = { demande, resultat, ref: plan?.ref ?? '' }
    essais.push(essai)
    if (resultat.hors_perimetre || resultat.secteurs_avap?.capacites || demandes.length === 1) break
    if (resultat.reserve_sol || resultat.reserve_terrain || !plan || !resultat.revision_id || !plan.decision?.coherent ||
        plan.decision.plan !== plan.resume.logements || plan.decision.statut === 'À revoir' ||
        plan.controles?.some(c => c.resultat === 'Échoué') || sousSolAConfier(plan)) continue
    if (plan.resume.logements > capacite) {
      meilleure = essai
      capacite = plan.resume.logements
    }
  }
  const reference = essais.reduce((a, b) => (b.resultat.comparaison_terrain?.maximum_reglementaire ?? 0)
    > (a.resultat.comparaison_terrain?.maximum_reglementaire ?? 0) ? b : a)
  return { selection: meilleure ?? reference, essais }
}
