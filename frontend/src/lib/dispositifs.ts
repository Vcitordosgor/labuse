// FICHE-20-FIX-1 A1 — France Ruralités (FRR) : le dispositif n'est affiché que si la commune y est
// classée (`classement` = 'totalite' | 'partie'). Une commune « hors » (Le Port) n'affiche rien.
export interface FrrPayload { classement?: string | null; libelle?: string | null }

export function frrClasse(frr: FrrPayload | null | undefined): 'totalite' | 'partie' | null {
  const c = frr?.classement
  return c === 'totalite' || c === 'partie' ? c : null
}

export function frrVerdict(frr: FrrPayload | null | undefined): string | null {
  const c = frrClasse(frr)
  if (!c) return null
  return c === 'partie' ? 'France Ruralités (FRR, commune classée en partie)' : 'France Ruralités (FRR)'
}

// FICHE-20-FIX-1 A3 — l'emplacement réservé a UNE lecture (dispositifs.er, seuil 0,1 % de la parcelle,
// la même que le Dossier et les pièges) : la ligne de cascade figée « Emplacement réservé : … » n'est
// plus répétée en « Situation » (elle pouvait citer un ER qui ne fait que toucher le bord).
export function estLigneErCascade(l: { layer?: string | null; detail?: string | null }): boolean {
  return l.layer === 'prescription_plu' && /^Emplacement réservé[ :—-]/.test(l.detail ?? '')
}
