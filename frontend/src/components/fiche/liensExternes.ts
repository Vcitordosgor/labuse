// RETOURS-10 (T4) — les trois liens d'accès de l'en-tête de fiche, construits ICI (fonctions pures)
// pour être VÉRIFIABLES par test : chacun doit mener à la bonne parcelle (coordonnées du centroïde) ou
// à la bonne adresse, jamais à la commune par défaut ni à une recherche texte qui tombe ailleurs.
//
// Convention de coordonnées : `coords` = [longitude, latitude] (ordre GeoJSON, comme le sert /parcels/{idu}).

export type Coords = [number, number] // [lon, lat]

// RESTES-1216 — reste sur le centroïde même avec une adresse : le permalien Géoportail n'a AUCUN
// paramètre d'adresse (seulement c=lon,lat), et le centroïde EST la parcelle cadastrale visée.
// Cadastre Géoportail — CENTRÉ sur la parcelle : le Géoportail n'accepte pas l'IDU dans le permalien,
// on centre donc sur le centroïde (paramètre `c=lon,lat`) au zoom parcellaire (19) avec la couche
// CADASTRALPARCELS.PARCELLAIRE_EXPRESS allumée → la parcelle est identifiable, pas la commune.
export function cadastreGeoportailUrl(coords: Coords): string {
  const [lon, lat] = coords
  return `https://www.geoportail.gouv.fr/carte?c=${lon},${lat}&z=19` +
    '&l0=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2::GEOPORTAIL:OGC:WMTS(1)' +
    '&l1=CADASTRALPARCELS.PARCELLAIRE_EXPRESS::GEOPORTAIL:OGC:WMTS(1)&permalink=yes'
}

// RESTES-1216 (COCORICO-1 pt 9, règle Vic) — « l'adresse si elle existe, sinon le centre de la
// parcelle ». Adresse complète = adresse servie + commune si elle n'y figure pas déjà ; null sinon.
export function adresseComplete(adresse: string | null | undefined, commune: string | null | undefined): string | null {
  const a = (adresse ?? '').trim()
  if (!a) return null
  const c = (commune ?? '').trim()
  return c && !a.includes(c) ? `${a} ${c}` : a
}

// Google Maps — l'ADRESSE quand elle existe (recherche texte), sinon ÉPINGLE le centroïde (query = lat,lon).
export function googleMapsUrl(coords: Coords, adresse?: string | null, commune?: string | null): string {
  const ou = adresseComplete(adresse, commune)
  if (ou) return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(ou)}`
  const [lon, lat] = coords
  return `https://www.google.com/maps/search/?api=1&query=${lat},${lon}`
}

// Pages jaunes — l'adresse EXACTE (numéro + voie + commune) quand elle existe ; sinon la commune seule,
// et l'appelant l'annonce (« Pages jaunes — commune »). `commune_seule` porte ce repli.
export function pagesJaunes(adresse: string | null | undefined, commune: string | null | undefined):
  { url: string | null; commune_seule: boolean } {
  const a = (adresse ?? '').trim()
  const c = (commune ?? '').trim()
  if (!a && !c) return { url: null, commune_seule: true } // ni adresse ni commune → pas de lien
  // CHASSE-NAV-FIX-1 (N-3) — n'ajouter la commune QUE si l'adresse ne la contient pas déjà : l'adresse
  // servie par l'API inclut souvent la commune (« … 97417 Saint-Denis ») → sinon « … Saint-Denis Saint-Denis ».
  // Sans adresse : la commune (PagesJaunes ne lit qu'un texte `ou=`, aucun point GPS possible).
  const ou = adresseComplete(a, c) ?? c
  // RETOURS-17 — RÉPARATION : sans le paramètre `quoiqui` (même vide), PagesJaunes renvoie 404
  // (« Aucun résultat … Commerces »). `quoiqui=` présent → page de résultats valide (HTTP 200) sur
  // l'adresse/la commune. Vérifié en navigateur : `?ou=<adresse>` seul = 404 ; `?quoiqui=&ou=<adresse>` = 200.
  return {
    url: `https://www.pagesjaunes.fr/annuaire/chercherlespros?quoiqui=&ou=${encodeURIComponent(ou)}`,
    commune_seule: !a,
  }
}

// LIENS-1 — Errial (téléservice IAL de Géorisques) : l'état des risques réglementés, PRÉ-REMPLI.
// Son appli (bundle vérifié 05/10) lit UNIQUEMENT `?adresse=` au montage (`$route.query.adresse` →
// `searchAdresse`) : PAS de pré-remplissage par parcelle/IDU côté URL. On passe donc l'adresse exacte
// quand on l'a, sinon la commune seule (repli annoncé par `commune_seule`, comme Pages Jaunes). Le
// routeur est en mode hash → la query vit APRÈS le `#/`.
export function errialUrl(adresse: string | null | undefined, commune: string | null | undefined):
  { url: string | null; commune_seule: boolean } {
  const a = (adresse ?? '').trim()
  const c = (commune ?? '').trim()
  const ou = a || c
  if (!ou) return { url: null, commune_seule: true } // ni adresse ni commune → pas de lien
  return {
    url: `https://errial.georisques.gouv.fr/#/?adresse=${encodeURIComponent(ou)}`,
    commune_seule: !a,
  }
}

// RETOURS-17 — Google Earth EN LIGNE, centré sur la parcelle (plus de téléchargement KMZ). On ouvre
// earth.google.com/web avec la caméra positionnée sur le centroïde (`@lat,lon,<alt>a,<range>d,…`).
// Vérifié en navigateur : l'URL charge Google Earth et centre sur la parcelle. `coords` = [lon, lat].
// RESTES-1216 — avec une adresse, Earth la RECHERCHE (`/web/search/<adresse>/`) ; la caméra part du
// centroïde. Sans adresse : caméra sur le centroïde, comme avant.
export function googleEarthUrl(coords: Coords, adresse?: string | null, commune?: string | null): string {
  const [lon, lat] = coords
  const camera = `@${lat},${lon},150a,600d,35y,0h,0t,0r`
  const ou = adresseComplete(adresse, commune)
  return ou ? `https://earth.google.com/web/search/${encodeURIComponent(ou)}/${camera}`
    : `https://earth.google.com/web/${camera}`
}
