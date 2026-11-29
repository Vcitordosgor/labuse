// RETOUCHES-1129 (C, n° 22) — « Évolution du marché » : le sous-titre écrivait en dur « sur 8 trimestres »
// alors que le tableau en affichait 9. Cause : la fenêtre = 8 trimestres de ventes DVF + la série des
// permis jusqu'à SON horizon (Sitadel en avance sur DVF) → 9 lignes ; seul le texte figé mentait.
// L'en-tête dit désormais le nombre RÉEL de trimestres affichés (union des trois séries).
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { render, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useApp } from '../../store/useApp'
import { EvolutionTablePanel } from './Communes'

const T = (q: string) => ({ trimestre: q, mutations: 100, ecartees: 3, median_eur_m2_bati: 2500 })
const DVF8 = ['2024T3', '2024T4', '2025T1', '2025T2', '2025T3', '2025T4', '2026T1', '2026T2'].map(T)
const PERMIS9 = [...DVF8.map((r) => r.trimestre), '2026T3'].map((trimestre) => ({ trimestre, pc: 10, logements: 40 }))

beforeEach(() => {
  global.fetch = vi.fn(async (url: string) => {
    const u = String(url)
    if (u.includes('/moteurs/barometre')) return { ok: true, json: async () => ({
      perimetre: "Toute l'île (24 communes DVF, flux Sitadel régional)", dvf_trimestres: DVF8,
      terrain_trimestres: DVF8, permis_trimestres: PERMIS9, criteres: '' }) }
    if (u.includes('/communes')) return { ok: true, json: async () => [] }
    return { ok: true, json: async () => ({}) }
  }) as unknown as typeof fetch
  useApp.setState({ module: 'communes', evolutionTableOpen: true })
})
afterEach(() => { vi.restoreAllMocks(); useApp.setState({ module: null, evolutionTableOpen: false }) })

it('8 trimestres de ventes + 1 de permis : l’en-tête dit « 9 trimestres », jamais « sur 8 trimestres »', async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const { container } = render(<QueryClientProvider client={qc}><EvolutionTablePanel /></QueryClientProvider>)
  await waitFor(() => expect(container.textContent).toContain('9 trimestres'))
  expect(container.textContent).not.toContain('sur 8 trimestres')
})
