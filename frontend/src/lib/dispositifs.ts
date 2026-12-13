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

// COCORICO-3 lot 2 — numéro + libellé d'un emplacement réservé pour la POPUP de la carte (miroir TS
// du module back `labuse.emplacement_reserve`, pour que la popup dise la même chose que la fiche).
// Le numéro est dans attrs->txt (parfois préfixé « ER », parfois porté par le libellé) ; aucun
// bénéficiaire n'est inventé (il n'existe pas en base).
export function erCorrigerTypo(t: string | null | undefined): string {
  return (t ?? '').replace(/Empalcement/g, 'Emplacement').replace(/empalcement/g, 'emplacement')
}
export function erNumero(libelle: string | null | undefined, txt: string | null | undefined): string | null {
  const t = (txt ?? '').trim()
  if (t) {
    const m = t.match(/^ER\s*(.+)$/i)        // « ER282 »→282, « ER 22 »→22, « ER »→''
    const cand = (m ? m[1].trim() : t)
    if (cand && cand.toLowerCase() !== 'er') return cand
  }
  const lib = erCorrigerTypo(libelle).trim()
  const m = lib.match(/^ER\s*(\S+)\s*[-–—:]/i)
  if (m && !['-', '–', '—', ':'].includes(m[1])) return m[1]
  if (/^\d+$/.test(lib)) return lib
  return null
}
export function erEst(libelle: string | null | undefined, txt: string | null | undefined): boolean {
  const lib = erCorrigerTypo(libelle).trim()
  if (/\bemplacements?\s+r[ée]serv/i.test(lib) || /^ER\b/i.test(lib)) return true
  if (/^\d+$/.test(lib) && (txt ?? '').trim().toLowerCase() === 'er') return true
  return false
}
export function erObjet(libelle: string | null | undefined): string | null {
  const lib = erCorrigerTypo(libelle).trim()
  let o = lib.replace(/^ER\s*\S*\s*[-–—:]\s*/i, '')
  if (o === lib) o = lib.replace(/^emplacements?\s+r[ée]serv[ée]s?\b\s*(pour|aux?|à|de la|de l['’]|des|du|d['’])?\s*/i, '')
  o = o.replace(/^[\s\-–—:]+|[\s\-–—:]+$/g, '').trim()
  if (!o) return null
  if (/^emplacements?\s+r[ée]serv[ée]s?$/i.test(o)) return null
  if (/^\d+$/.test(o)) return null
  return o
}

// FICHE-20-FIX-1 B8 — sous-titre de la tuile « Pièges et risques » : le risque LE PLUS GRAVE, en clair.
export function libellePlusGrave(pg: { libelle: string; gravite: number } | null | undefined): string {
  if (!pg) return 'aucun relevé'
  const court = pg.libelle.split(' — ')[0].split(' (')[0]
  const zone = /zone rouge/i.test(pg.libelle) ? ' · zone rouge' : /zone bleue/i.test(pg.libelle) ? ' · zone bleue' : ''
  const niv = pg.libelle.match(/niveau (fort|moyen|faible)/i)?.[1]
  return `le plus grave : ${court}${zone}${niv ? ` · ${niv}` : ''}`
}
