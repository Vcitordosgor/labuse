// RETOUCHES-1129 (C, n° 41) — Scan patrimoine : après une recherche, « ← Retour » puis « Un propriétaire »
// → le champ est vide mais les EXEMPLES ont disparu. Cause : le Retour (sous-retour de l'outil) remettait
// les portes sans oublier la dernière recherche (`q`) — l'outil croyait une saisie en cours.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { act, fireEvent, render, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ScanPatrimoine } from './ScanPatrimoine'
import { useApp } from '../../store/useApp'

beforeEach(() => {
  global.fetch = vi.fn(async (url: string) => {
    const u = String(url)
    if (u.includes('/patrimoine/search')) return { ok: true, json: async () => ({
      resultats: [{ siren: '452038805', nom: 'CBO TERRITORIA', n: 1941, siren_reel: true }], total: 1, affiches: 1, masques: 0, plafond: 12 }) }
    if (u.includes('/patrimoine')) return { ok: true, json: async () => ({ siren: '452038805', nom: 'CBO TERRITORIA', n_parcelles: 1, total: 1, items: [] }) }
    return { ok: true, json: async () => ({ features: [] }) }
  }) as unknown as typeof fetch
  useApp.setState({ m02Prefill: null, veilleFocusSiren: null })
})
afterEach(() => vi.restoreAllMocks())

it('Retour après une recherche : en revenant sur « Un propriétaire », les exemples sont là', async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const { container } = render(<QueryClientProvider client={qc}><ScanPatrimoine /></QueryClientProvider>)
  fireEvent.click(container.querySelector('[data-scan-porte="proprietaire"]')!)
  fireEvent.click(await waitFor(() => { const b = container.querySelector('[data-scan-exemple="nom"]'); expect(b).toBeTruthy(); return b! }))
  await waitFor(() => expect(container.querySelector('[data-scan-exemple]')).toBeNull())   // propriétaire retenu
  // « ← Retour » de l'en-tête = le sous-retour posé par l'outil (retour aux deux portes)
  act(() => { useApp.getState().outilSousRetour?.() })
  fireEvent.click(await waitFor(() => { const p = container.querySelector('[data-scan-porte="proprietaire"]'); expect(p).toBeTruthy(); return p! }))
  await waitFor(() => expect(container.querySelectorAll('[data-scan-exemple]').length).toBe(4))
})
