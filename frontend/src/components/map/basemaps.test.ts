import { describe, expect, it } from 'vitest'
import { BASEMAP_SOURCES, ORTHO_MONDE, ORTHO_YEARS, TEMPS_MILLESIMES, activeBasemapKey, basemapLabel } from './basemaps'

// FIX-FONDS — un seul jeu de millésimes pour les deux surfaces (B5), attribution exacte par fond ET
// par millésime (B2), plus de BASEMAP_CHOICES (B6).
describe('FIX-FONDS — fonds de carte', () => {
  it('B5 : ORTHO_YEARS = Actuelle + les 6 millésimes de TEMPS_MILLESIMES (source unique)', () => {
    expect(ORTHO_YEARS).toHaveLength(TEMPS_MILLESIMES.length + 1)
    expect(ORTHO_YEARS[0].an).toBe('now')
    for (const m of TEMPS_MILLESIMES) {
      const y = ORTHO_YEARS.find((o) => o.key === m.key)
      expect(y?.an).toBe(m.an)                          // même identifiant des deux côtés
      expect(BASEMAP_SOURCES[m.key]).toBeTruthy()       // un fond réel derrière chaque millésime
    }
  })

  it('B5 : activeBasemapKey rend les millésimes récents SÉLECTIONNABLES (plus de couches mortes)', () => {
    expect(activeBasemapKey('clair', 'now')).toBeNull()          // Clair = aucune tuile
    expect(activeBasemapKey('dark', 'now')).toBeNull()           // FOND-SOMBRE : Sombre = aucune tuile (CARTO retiré)
    expect(activeBasemapKey('plan', 'now')).toBe('bm-plan')
    expect(activeBasemapKey('ortho', 'now')).toBe('bm-ortho-now')
    expect(activeBasemapKey('ortho', '2016')).toBe('bm-ortho-2016')   // avant : couche morte, maintenant servie
    expect(activeBasemapKey('ortho', '1950')).toBe('bm-ortho-1950')
  })

  it('B2 : l\'attribution de chaque fond ortho porte son millésime', () => {
    expect(BASEMAP_SOURCES['bm-ortho-2000'].attribution).toContain('2000-2005')
    expect(BASEMAP_SOURCES['bm-ortho-2016'].attribution).toContain('2016-2020')
    expect(BASEMAP_SOURCES['bm-ortho-now'].attribution).toContain('IGN')
  })

  it('B6 : basemapLabel résout tous les fonds SANS BASEMAP_CHOICES', () => {
    // RETOURS-11F4 C6 — « Actuelle » = Ortho Express 2025, millésime réellement le plus récent servi
    // au 974 (GetTile vérifié 8/8 points île, z15/18/19 ; la mosaïque ORTHOPHOTOS ne sert que 2022).
    expect(basemapLabel('bm-ortho-now')).toBe('Actuelle · Ortho Express 2025')
    expect(basemapLabel('bm-ortho-2011')).toBe('2013')   // CORRECTION-6.K — année de prise de vue
    expect(basemapLabel('bm-plan')).toBe('Plan IGN')
  })

  // RETOURS-15 U1 — REMPLACE le verrou C6 (bounds) : bounds et masque de mer DÉCOUPAIENT la côte
  // (jetées/ports en biseau, constat Vic 05/09). Nouveau contrat : AUCUN fond n'est borné (rien ne
  // découpe une orthophoto) ; la mer vient de la SOUS-COUCHE monde (mosaïque ORTHOPHOTOS, maxzoom
  // source 12 = mer photographiée aux petits zooms puis étirée — jamais de tuile blanche demandée).
  it('U1 : aucun fond borné ; la sous-couche ortho monde porte la terre aux petits zooms', () => {
    for (const [key, def] of Object.entries(BASEMAP_SOURCES)) {
      expect((def as { bounds?: unknown }).bounds, `${key} ne doit pas être borné`).toBeUndefined()
    }
    expect(ORTHO_MONDE.tiles[0]).toContain('/map/tiles/ortho/monde/')   // la mosaïque, pas l'Express
    expect(ORTHO_MONDE.maxzoom).toBe(12)
  })

  // RETOURS-16 V1 — plus AUCUN fond ortho brut : toutes les sources ortho passent par le proxy
  // backend /map/tiles/ortho/* (mer photo limitée à la bande côtière, fondu vers l'aplat unique,
  // blanc no-data rogné). Constat Vic 05/09 (4e recette) : rectangles bleus en escalier au large.
  it('V1 : toutes les sources ortho passent par le proxy backend', () => {
    for (const [key, def] of Object.entries(BASEMAP_SOURCES)) {
      if (!key.startsWith('bm-ortho')) continue
      expect(def.tiles[0], `${key} doit passer par le proxy`).toContain('/map/tiles/ortho/')
      expect(def.tiles[0]).not.toContain('data.geopf.fr')
    }
    expect(ORTHO_MONDE.tiles[0]).toContain('/map/tiles/ortho/monde/')
  })

  // CARTE-TRAITS-1 — le fond Plan IGN v2 est borné à maxzoom 18 : son parcellaire (traits mauves +
  // numéros) n'apparaît qu'à son dernier niveau z19 et se DÉCALAIT du nôtre (« fines bandes », constat
  // Vic). En plafonnant la source à z18, MapLibre sur-zoome z18 (sans parcellaire) au-delà → un seul
  // tracé de cadastre à l'écran (le nôtre), à tous les zooms. Seul le Plan porte un cadastre dans son
  // raster (l'ortho est une photo) → c'est le SEUL fond à borner. Verrou : la régression se verrait ici.
  it('CARTE-TRAITS-1 : bm-plan borné à maxzoom 18 (un seul tracé de cadastre ; fond n\'affiche plus le sien)', () => {
    expect(BASEMAP_SOURCES['bm-plan'].maxzoom).toBe(18)
  })

  // FOND-SOMBRE : plus AUCUNE source CARTO (clé requise) — le Sombre est rendu sans raster.
  it('FOND-SOMBRE : aucun fond ne pointe vers cartocdn/carto.com', () => {
    expect(BASEMAP_SOURCES['bm-carto']).toBeUndefined()
    for (const def of Object.values(BASEMAP_SOURCES)) {
      for (const url of def.tiles) expect(url).not.toMatch(/cartocdn|carto\.com/)
    }
  })
})
