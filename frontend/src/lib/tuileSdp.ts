// FICHE-20-FIX-2 (3) — cause de la tuile SDP quand la capacité n'est pas calculée : la même que le
// Dossier (faits_parcelle.motif_tuile_sdp), lue sur la lecture unique potentiel_a_batir.
export function motifTuileSdp(pab: { fermeture_au?: boolean | null; zone_lib?: string | null } | null | undefined)
  : { v: string; s: string } | null {
  if (!pab?.fermeture_au) return null
  return { v: 'non calculé', s: `zone à urbaniser fermée${pab.zone_lib ? ` (${pab.zone_lib})` : ''}` }
}
