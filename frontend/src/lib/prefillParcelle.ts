// FICHE-20-FIX-1 D15 — un outil ouvert depuis un bouton de la fiche reçoit la parcelle par
// `parcelPrefill` (setModule efface selectedIdu). Idiome consommé-puis-reset : désigner la parcelle,
// vider le préremplissage. Rend l'IDU consommé (ou null).
export function consommerPrefillParcelle(
  prefill: string | null | undefined,
  designer: (idu: string) => void,
  vider: () => void,
): string | null {
  if (!prefill) return null
  designer(prefill)
  vider()
  return prefill
}
