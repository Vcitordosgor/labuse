// OUTIL-COMMUNES-FIX-11 LOT 0/1 — filet : l'en-tête Marché tire prix + type + effectif + périmètre
// d'UNE SEULE série. ROUGE avant le fix (fonction absente / ancien mélange bâti-prix × terrain-effectif).
import { describe, expect, it } from 'vitest'
import { enteteMarche } from './marche'

describe('enteteMarche — les 4 éléments d\'une seule série', () => {
  it('terrain sous le seuil → repli ANCIEN (bâti) avec SON effectif/rayon/type, terrain dit à part', () => {
    // cas Saint-Joseph AY0082 : terrain 1 vente masqué, maisons 2947 €/m² sur 10 ventes à 500 m
    const e = enteteMarche(
      { mediane_prix_m2: null, n_ventes: 1, perimetre: 'section cadastrale' },
      { median: 2947, n: 10, radius_m: 500, commune_fallback: false, type_prix: 'maison' },
    )
    expect(e.serie).toBe('ancien')
    expect(e.valeur).toBe('2 947 €/m²')             // fr-FR : espace fine insécable des milliers
    expect(e.contexte).toContain('maison')
    expect(e.contexte).toContain('10 ventes')
    expect(e.contexte).toContain('rayon 500 m')
    expect(e.contexte).not.toContain('section cadastrale')  // JAMAIS le périmètre du terrain avec le prix bâti
    expect(e.terrainInsuffisant).toBe('terrain : échantillon insuffisant, 1 vente (section cadastrale)')
  })

  it('terrain diffusable → série TERRAIN cohérente (prix + n + section), rien à part', () => {
    const e = enteteMarche(
      { mediane_prix_m2: 418, n_ventes: 69, perimetre: 'section cadastrale' },
      { median: 3000, n: 20, radius_m: 1500, type_prix: 'mixte (appart+maison)' },
    )
    expect(e.serie).toBe('terrain')
    expect(e.valeur).toBe('418 €/m²')
    expect(e.contexte).toBe('terrain nu · 69 ventes · section cadastrale · DVF')
    expect(e.terrainInsuffisant).toBeNull()
  })

  it('mixte appart+maison au rayon 1500 m (cas Saint-Paul CD) : type + rayon de la MÊME série', () => {
    const e = enteteMarche(
      { mediane_prix_m2: null, n_ventes: 1, perimetre: 'section cadastrale' },
      { median: 3188, n: 12, radius_m: 1500, type_prix: 'mixte (appart+maison)' },
    )
    expect(e.serie).toBe('ancien')
    expect(e.contexte).toContain('mixte (appart+maison)')
    expect(e.contexte).toContain('12 ventes')
    expect(e.contexte).toContain('rayon 1 500 m')   // fmtInt : séparateur de milliers fr-FR
  })

  it('aucune donnée → tiret, pas d\'invention', () => {
    const e = enteteMarche(null, null)
    expect(e.serie).toBe('aucune')
    expect(e.valeur).toBe('—')
  })
})
