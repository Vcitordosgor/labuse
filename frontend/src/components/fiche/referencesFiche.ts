import type { Fiche } from '../../lib/types'

const SECTIONS: Record<string, string> = {
  anciennete_detention: 'Identité', filiation: 'Identité', proprietaire_moral: 'Identité',
  scot: 'Urbanisme', dispositifs: 'Urbanisme', reglement_plu: 'Urbanisme',
  potentiel_transformation: 'Potentiel', potentiel_a_batir: 'Potentiel',
  aleas: 'Risques et environnement', catnat: 'Risques et environnement', sols: 'Risques et environnement',
  mesures_compensatoires: 'Risques et environnement',
  le_bien: 'Terrain et bâti', dpe_connu: 'Bâti', etablissements: 'Bâti', cartofriches: 'Terrain',
  anc: 'Réseaux et desserte', viabilisation: 'Réseaux et desserte', trafic_rn: 'Réseaux et desserte',
  proximites: 'Réseaux et desserte',
  fiscalite: 'Fiscalité et dispositifs', territoire_fiscal: 'Fiscalité et dispositifs', taxe_amenagement: 'Fiscalité et dispositifs',
  loyers_oll: 'Marché', market_signal: 'Marché', pm_voisines: 'Marché', dvf_parcelle: 'Marché',
  iris_quartier: 'Quartier', marche_secteur: 'Quartier', proximites_equipements: 'Quartier', depots: 'Quartier',
}

/** Le catalogue des contrôles ne couvre pas tous les enrichissements. Réunir
 * leurs références servies, sans inventer de fournisseur ni de date. */
export function referencesFiche(f: Fiche) {
  const result: { section: string; source: string; millesime: string | null }[] = []
  const seen = new Set<string>()
  function walk(value: unknown, section: string) {
    if (!value || typeof value !== 'object') return
    if (Array.isArray(value)) { value.forEach(v => walk(v, section)); return }
    const obj = value as Record<string, unknown>
    const millesime = typeof obj.millesime === 'string' ? obj.millesime : null
    for (const key of ['source', 'source_bati', 'emprise_source', 'hauteur_source']) {
      const source = obj[key]
      if (typeof source !== 'string' || !source.trim()) continue
      const id = `${section}|${source}|${millesime ?? ''}`
      if (!seen.has(id)) { seen.add(id); result.push({ section, source, millesime }) }
    }
    Object.values(obj).forEach(v => walk(v, section))
  }
  for (const [key, section] of Object.entries(SECTIONS)) walk(f[key as keyof Fiche], section)
  return result
}
