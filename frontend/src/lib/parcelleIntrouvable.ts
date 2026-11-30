// CORRECTION-4 — « Parcelle introuvable » : UN SEUL test côté front, sur le CODE machine servi par
// `parcelle_existe.exiger_parcelle` (404 `parcelle_inconnue`, 422 `reference_mal_formee`). Jamais sur le
// texte. `ErrorState` (« indisponible … Réessayer ») reste réservé aux vraies pannes (5xx, réseau).
import { ApiError, j } from './api'

export const CODES_INTROUVABLE = ['parcelle_inconnue', 'reference_mal_formee'] as const

/** Même texte que le serveur (`parcelle_existe.MESSAGE_INCONNUE`). */
export const MESSAGE_PARCELLE_INTROUVABLE = 'Parcelle introuvable au cadastre : vérifiez la référence.'

export function codeErreur(err: unknown): string | null {
  if (!(err instanceof ApiError)) return null
  const d = err.detailObj as { code?: unknown } | null | undefined
  return d && typeof d === 'object' && typeof d.code === 'string' ? d.code : null
}

export function estParcelleIntrouvable(err: unknown): boolean {
  const c = codeErreur(err)
  return c !== null && (CODES_INTROUVABLE as readonly string[]).includes(c)
}

/** Le message à afficher (celui du serveur s'il est servi, sinon le texte unique). */
export function messageParcelleIntrouvable(err: unknown): string {
  if (err instanceof ApiError) {
    const d = err.detailObj as { message?: unknown } | null | undefined
    if (d && typeof d === 'object' && typeof d.message === 'string') return d.message
  }
  return MESSAGE_PARCELLE_INTROUVABLE
}

/** Contrôle d'existence à la SAISIE (puces) : `null` si la parcelle existe, sinon le message à afficher
 *  en rouge (comme le Courrier). Une panne réseau ne refuse pas la puce (le contrôle serveur suivra). */
export async function refusParcelle(idu: string): Promise<string | null> {
  try {
    await j<{ etat: string }>(`/parcelle-etat/${encodeURIComponent(idu)}`)
    return null
  } catch (e) {
    return estParcelleIntrouvable(e) ? messageParcelleIntrouvable(e) : null
  }
}
