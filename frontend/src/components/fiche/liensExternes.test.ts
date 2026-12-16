import { describe, expect, it } from 'vitest'
import { adresseComplete, cadastreGeoportailUrl, errialUrl, googleEarthUrl, googleMapsUrl, pagesJaunes, type Coords } from './liensExternes'

// RETOURS-10 (T4.3) — chaque lien de l'en-tête mène à la BONNE donnée : les cartes (Cadastre/Maps)
// centrées sur le centroïde de la parcelle, Pages jaunes sur l'adresse exacte (repli commune annoncé).
// Parcelle témoin (maquette) : 97408000AP1599, La Possession. Centroïde fictif [lon, lat].
const COORDS: Coords = [55.335, -20.925] // [longitude, latitude]

describe('T4 — liens externes de la fiche', () => {
  it('Cadastre Géoportail : centré sur le centroïde (c=lon,lat), zoom parcellaire, couche cadastre', () => {
    const u = new URL(cadastreGeoportailUrl(COORDS))
    expect(u.host).toBe('www.geoportail.gouv.fr')
    expect(u.searchParams.get('c')).toBe('55.335,-20.925') // lon,lat — ordre Géoportail
    expect(u.searchParams.get('z')).toBe('19')             // zoom parcellaire
    // la couche PARCELLAIRE_EXPRESS (cadastre) est allumée → la parcelle est identifiable
    expect(u.search).toContain('CADASTRALPARCELS.PARCELLAIRE_EXPRESS')
  })

  it('Google Maps : épingle l\'emplacement (query=lat,lon), pas une recherche texte', () => {
    const u = new URL(googleMapsUrl(COORDS))
    expect(u.host).toBe('www.google.com')
    expect(u.searchParams.get('api')).toBe('1')
    expect(u.searchParams.get('query')).toBe('-20.925,55.335') // lat,lon — ordre Google Maps
  })

  it('Cadastre et Maps ne confondent JAMAIS lat et lon', () => {
    // même centroïde, deux ordres : la latitude (négative à La Réunion) doit tomber au bon endroit.
    expect(cadastreGeoportailUrl(COORDS)).toContain('c=55.335,-20.925')
    expect(googleMapsUrl(COORDS)).toContain('query=-20.925,55.335')
  })

  it('Pages jaunes AVEC adresse : porte l\'adresse exacte + la commune', () => {
    const { url, commune_seule } = pagesJaunes('14 rue Françoise-Dolto', 'La Possession')
    expect(commune_seule).toBe(false)
    const u = new URL(url!)
    expect(u.host).toBe('www.pagesjaunes.fr')
    expect(u.searchParams.get('ou')).toBe('14 rue Françoise-Dolto La Possession')
  })

  // RETOURS-17 — RÉPARATION : le paramètre `quoiqui` DOIT être présent (même vide), sinon PagesJaunes
  // renvoie 404 (« Aucun résultat … Commerces »). Sa présence suffit à obtenir une page de résultats.
  it('Pages jaunes : le paramètre quoiqui est présent (répare le 404)', () => {
    const u = new URL(pagesJaunes('14 rue Françoise-Dolto', 'La Possession').url!)
    expect(u.searchParams.has('quoiqui')).toBe(true)
    const v = new URL(pagesJaunes(null, 'Saint-Joseph').url!)
    expect(v.searchParams.has('quoiqui')).toBe(true)
  })

  it('Pages jaunes SANS adresse : commune seule + drapeau commune_seule', () => {
    const { url, commune_seule } = pagesJaunes(null, 'Saint-Joseph')
    expect(commune_seule).toBe(true)
    expect(new URL(url!).searchParams.get('ou')).toBe('Saint-Joseph')
  })

  it('Pages jaunes sans adresse NI commune : aucun lien (jamais un lien vide)', () => {
    expect(pagesJaunes(null, null).url).toBeNull()
    expect(pagesJaunes('', '  ').url).toBeNull()
  })

  // LIENS-1 — Errial (IAL Géorisques) : son appli ne lit QUE ?adresse= (pas la parcelle) → on
  // pré-remplit par adresse exacte quand on l'a, sinon commune seule (repli annoncé). Routeur hash.
  it('Errial AVEC adresse : pré-rempli par adresse exacte, pas de repli commune', () => {
    const { url, commune_seule } = errialUrl('14 rue Françoise-Dolto', 'La Possession')
    expect(commune_seule).toBe(false)
    expect(url!.startsWith('https://errial.georisques.gouv.fr/#/?adresse=')).toBe(true)
    expect(url).toContain(encodeURIComponent('14 rue Françoise-Dolto'))
  })

  it('Errial SANS adresse : commune seule + drapeau commune_seule', () => {
    const { url, commune_seule } = errialUrl(null, 'Saint-Joseph')
    expect(commune_seule).toBe(true)
    expect(url).toBe(`https://errial.georisques.gouv.fr/#/?adresse=${encodeURIComponent('Saint-Joseph')}`)
  })

  it('Errial sans adresse NI commune : aucun lien', () => {
    expect(errialUrl(null, null).url).toBeNull()
    expect(errialUrl('  ', '').url).toBeNull()
  })

  // RETOURS-17 — Google Earth EN LIGNE : caméra centrée sur le centroïde (@lat,lon,…), plus de KMZ.
  it('Google Earth : URL en ligne centrée sur la parcelle (lat,lon, jamais inversés)', () => {
    const u = googleEarthUrl(COORDS) // COORDS = [lon, lat] = [55.335, -20.925]
    expect(u.startsWith('https://earth.google.com/web/@')).toBe(true)
    expect(u).toContain('@-20.925,55.335,') // lat,lon — ordre Google Earth
    expect(u).not.toContain('.kmz')
  })

  // RESTES-1216 (COCORICO-1 pt 9) — règle Vic : l'adresse si elle existe, sinon le centre de la parcelle.
  it('Google Maps AVEC adresse : recherche l\'adresse complète (plus le centroïde)', () => {
    const u = new URL(googleMapsUrl(COORDS, '14 rue Françoise-Dolto', 'La Possession'))
    expect(u.searchParams.get('query')).toBe('14 rue Françoise-Dolto La Possession')
  })

  it('Google Maps SANS adresse : centroïde (lat,lon)', () => {
    expect(new URL(googleMapsUrl(COORDS, null, 'La Possession')).searchParams.get('query')).toBe('-20.925,55.335')
    expect(new URL(googleMapsUrl(COORDS, '  ', 'La Possession')).searchParams.get('query')).toBe('-20.925,55.335')
  })

  it('Google Earth AVEC adresse : recherche l\'adresse, caméra sur le centroïde', () => {
    const u = googleEarthUrl(COORDS, '14 rue Françoise-Dolto', 'La Possession')
    expect(u.startsWith('https://earth.google.com/web/search/')).toBe(true)
    expect(u).toContain(encodeURIComponent('14 rue Françoise-Dolto La Possession'))
    expect(u).toContain('/@-20.925,55.335,')
  })

  it('Google Earth SANS adresse : centroïde seul', () => {
    expect(googleEarthUrl(COORDS, null, null)).toBe('https://earth.google.com/web/@-20.925,55.335,150a,600d,35y,0h,0t,0r')
  })

  it('adresseComplete : n\'ajoute pas la commune deux fois', () => {
    expect(adresseComplete('3 rue X 97417 Saint-Denis', 'Saint-Denis')).toBe('3 rue X 97417 Saint-Denis')
    expect(adresseComplete('3 rue X', 'Saint-Denis')).toBe('3 rue X Saint-Denis')
    expect(adresseComplete(null, 'Saint-Denis')).toBeNull()
  })
})
