// RETOUCHES-1129 (C, n° 37) — « Opérations déposées depuis … » → 0 opération : quand le filtre de date
// écarte des permis IMPOSSIBLES À DATER, l'écran le dit (compte servi par l'API), au lieu d'un 0 muet.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fireEvent, render, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useApp } from '../../store/useApp'
import { VeillePromoteurs } from './VeillePromoteurs'

const BASE = { n_servi: 0, tronquee: false, plafond: 200, n_logements_dp: 0, n_logements_annules: 0,
  n_operations_ambigues: 0, par_promoteur: [], categories: [], millesime: '2026-09-30',
  regle: { contiguite_m: 150, periode_mois: 24, phrase: 'règle' }, operations: [], note: '' }
const urls: string[] = []
beforeEach(() => {
  urls.length = 0
  global.fetch = vi.fn(async (url: string) => {
    const u = String(url); urls.push(u)
    if (u.includes('/outils/veille-promoteurs')) {
      return { ok: true, json: async () => (u.includes('depuis=')
        ? { ...BASE, n_total: 0, n_logements_total: 0, n_permis_depot_inconnu: 3237 }
        : { ...BASE, n_total: 3237, n_logements_total: 18076, n_permis_depot_inconnu: null }) }
    }
    return { ok: true, json: async () => ({}) }
  }) as unknown as typeof fetch
  useApp.setState({ commune: '', veilleFocusSiren: null })
})
afterEach(() => vi.restoreAllMocks())

it('filtre de date : les permis impossibles à dater sont DITS, l’année part au 1er janvier', async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const { container } = render(<QueryClientProvider client={qc}><VeillePromoteurs /></QueryClientProvider>)
  const annee = await waitFor(() => { const s = container.querySelector('select[data-vp-depuis]'); expect(s).toBeTruthy(); return s! })
  expect(container.querySelector('[data-vp-depot-inconnu]')).toBeNull()
  fireEvent.change(annee, { target: { value: '2020' } })
  await waitFor(() => expect(container.querySelector('[data-vp-depot-inconnu]')?.textContent).toMatch(/3\s?237 permis sans date de dépôt connue/))
  expect(urls.some((u) => u.includes('depuis=2020-01-01'))).toBe(true)
})
