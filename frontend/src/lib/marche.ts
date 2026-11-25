// OUTIL-COMMUNES-FIX-11 LOT 1 — en-tête Marché COHÉRENT : prix + type + effectif + périmètre d'UNE
// SEULE série. Extrait en fonction PURE (testable) pour garantir qu'on ne mélange plus le prix du bâti
// avec l'effectif/périmètre du terrain (défaut ASTRA-8 §1 : « 2947 €/m² · 1 vente · section cadastrale »
// où 2947 = maisons sur 10 ventes à 500 m).
import { fmtInt } from './format'

/** Secteur TERRAIN NU servi par la fiche (`dvf_parcelle.secteur[type='terrain']`). */
export interface TerrainSecteur { mediane_prix_m2: number | null; n_ventes: number | null; perimetre?: string | null }
/** Série « ancien » (bâti) de `faisa.marche` : même type/effectif/rayon que la médiane servie. */
export interface MarcheAncien {
  median?: number | null; n?: number | null; radius_m?: number | null
  commune_fallback?: boolean; type_prix?: string | null
}
export interface EnteteMarche { serie: 'terrain' | 'ancien' | 'aucune'; valeur: string; contexte: string; terrainInsuffisant: string | null }

const _vent = (n: number) => `${n} vente${n > 1 ? 's' : ''}`

/** RÈGLE : terrain nu diffusable (médiane ≥ seuil) → série TERRAIN (prix + n + section) ; sinon repli
 *  sur l'ANCIEN (bâti) AVEC SON propre effectif/rayon/type ; terrain sous le seuil dit À PART. */
export function enteteMarche(terrain: TerrainSecteur | null | undefined, mb: MarcheAncien | null | undefined): EnteteMarche {
  const tN = terrain?.n_ventes ?? 0
  const tServable = terrain != null && terrain.mediane_prix_m2 != null
  const mbMed = mb?.median
  const mbN = mb?.n ?? 0
  const mbRayon = mb?.commune_fallback ? 'commune entière' : (mb?.radius_m != null ? `rayon ${fmtInt(mb.radius_m)} m` : null)
  let serie: EnteteMarche['serie'] = 'aucune'
  let valeur = '—'
  let contexte = 'comparables DVF'
  if (tServable) {
    serie = 'terrain'
    valeur = `${fmtInt(terrain!.mediane_prix_m2)} €/m²`
    contexte = `terrain nu · ${_vent(tN)}${terrain?.perimetre ? ` · ${terrain.perimetre}` : ''} · DVF`
  } else if (mbMed != null) {
    serie = 'ancien'
    valeur = `${fmtInt(Number(mbMed))} €/m²`
    contexte = `${mb?.type_prix ?? 'ancien'} · ${_vent(mbN)}${mbRayon ? ` · ${mbRayon}` : ''} · DVF`
  }
  // terrain sous le seuil : dit À PART (jamais mêlé au prix affiché en tête).
  const terrainInsuffisant = (!tServable && tN > 0)
    ? `terrain : échantillon insuffisant, ${_vent(tN)}${terrain?.perimetre ? ` (${terrain.perimetre})` : ''}`
    : null
  return { serie, valeur, contexte, terrainInsuffisant }
}
