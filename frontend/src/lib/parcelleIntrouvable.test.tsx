import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ApiError } from './api'
import { estParcelleIntrouvable, MESSAGE_PARCELLE_INTROUVABLE, refusParcelle } from './parcelleIntrouvable'
import { ParcelleIntrouvable } from '../components/States'
import { useApp } from '../store/useApp'
import { O5Servitudes } from '../components/outils/blocB'

// CORRECTION-4 — LOT 0 (front) : une référence absente du cadastre (404 `parcelle_inconnue`) n'est
// JAMAIS une panne : même texte partout, sans « Réessayer » ; une vraie panne (5xx) garde ErrorState.
const IDU = '97411000ZZ9999'
const DETAIL = { code: 'parcelle_inconnue', message: MESSAGE_PARCELLE_INTROUVABLE, idu: IDU }

function fetch404() {
  global.fetch = vi.fn(async () => ({ ok: false, status: 404, json: async () => ({ detail: DETAIL }) })) as unknown as typeof fetch
}

describe('CORRECTION-4 — parcelle introuvable', () => {
  afterEach(() => { vi.restoreAllMocks(); useApp.setState({ selectedIdu: null }) })

  it('le helper lit le CODE, pas le texte', () => {
    expect(estParcelleIntrouvable(new ApiError('/x', 404, DETAIL.message, DETAIL))).toBe(true)
    expect(estParcelleIntrouvable(new ApiError('/x', 422, 'm', { code: 'reference_mal_formee' }))).toBe(true)
    expect(estParcelleIntrouvable(new ApiError('/x', 404, 'Parcelle inconnue'))).toBe(false)   // texte libre : non
    expect(estParcelleIntrouvable(new ApiError('/x', 503, 'service chargé'))).toBe(false)
  })

  it('le composant unique : même texte, aucun bouton « Réessayer »', () => {
    render(<ParcelleIntrouvable idu={IDU} />)
    expect(document.body.textContent).toContain('Parcelle introuvable au cadastre : vérifiez la référence.')
    expect(document.body.textContent).not.toContain('Réessayer')
  })

  it('n° 13 — saisie (Assemblage / Comparer) : la référence inconnue est refusée avec le message', async () => {
    fetch404()
    expect(await refusParcelle(IDU)).toBe(MESSAGE_PARCELLE_INTROUVABLE)
    global.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ etat: 'existe' }) })) as unknown as typeof fetch
    expect(await refusParcelle('97413000DE2314')).toBeNull()
  })

  describe('n° 8 — Pièges et risques (blocB)', () => {
    beforeEach(() => { useApp.setState({ selectedIdu: IDU }) })
    it('affiche ParcelleIntrouvable, pas « Servitudes indisponibles »', async () => {
      fetch404()
      const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
      render(<QueryClientProvider client={qc}><O5Servitudes /></QueryClientProvider>)
      await waitFor(() => expect(document.querySelector('[data-parcelle-introuvable]')).toBeTruthy())
      expect(document.body.textContent).not.toContain('Servitudes indisponibles')
      expect(document.body.textContent).not.toContain('Réessayer')
    })
  })
})
