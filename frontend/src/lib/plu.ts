// OUTIL-COMMUNES-FIX-7 LOT 3 — la case « État du PLU » du grand bandeau porte la DATE de la dernière
// pièce connue (etat_au), pas seulement le statut. Helper pur : rend la sous-ligne de la tuile.
import { fmtDateNum } from './format'

const _MOIS_FR = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin',
  'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']

export function bandeauEtatPluSous(etatAuIso?: string | null): string {
  // LOT 3 : la case « État du PLU » du grand bandeau porte la DATE de la dernière pièce connue.
  if (!etatAuIso) return 'GPU · Sudocuh'
  // FIX-9 LOT C (4) — précision MOIS honnête : « 2025-05 » → « en mai 2025 » (pas un faux 1er du mois).
  const m = /^(\d{4})-(\d{2})$/.exec(etatAuIso)
  if (m) return `en ${_MOIS_FR[Number(m[2]) - 1]} ${m[1]}`
  const y = /^(\d{4})$/.exec(etatAuIso)
  if (y) return `en ${y[1]}`
  return `au ${fmtDateNum(etatAuIso)}`
}
