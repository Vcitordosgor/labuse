// RETOUCHES-1129 (C, n° 77) — Analyse LABUSE : pendant le calcul des effectifs (≈ 2,5 à 4,5 s à froid,
// mesuré), l'écran affichait « 0 PARCELLES ANALYSÉES », « Inclure le foncier public 0 » et « Voir les
// 0 parcelles » — des zéros FAUX : le compte n'était simplement pas encore arrivé.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AnalyseScenario } from './AnalyseScenario'

beforeEach(() => {
  // l'analyse ne répond pas encore (calcul en cours côté serveur)
  global.fetch = vi.fn(() => new Promise(() => {})) as unknown as typeof fetch
})
afterEach(() => vi.restoreAllMocks())

it('calcul en cours : aucun « 0 » affiché, l’écran dit que l’analyse tourne', async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={qc}><AnalyseScenario /></QueryClientProvider>)
  expect((await screen.findAllByText(/Analyse en cours/)).length).toBeGreaterThan(0)
  expect(screen.queryByText(/^0 parcelles analysées/)).toBeNull()
  expect(screen.queryByText(/Voir les 0 parcelles/)).toBeNull()
})
