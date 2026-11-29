// RETOUCHES-1129 (C, n° 66) — Blocs : « certaines parcelles ne sont pas cochables ». Les cases n'existaient
// que pour un bloc de PLUS de 8 parcelles ; un bloc plus petit ne s'assemblait qu'en entier. Désormais
// chaque parcelle est cochable partout ; un petit bloc part tout coché (on décoche ce qu'on laisse).
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { useApp } from '../../store/useApp'
import { Blocs } from './Blocs'

afterEach(() => { vi.unstubAllGlobals(); useApp.setState({ module: null, mselPrefill: null, outilRetour: [] }) })

it('bloc de 3 parcelles (≤ 8) : 3 cases cochées d’office, on peut en retirer une', async () => {
  const bloc = { bloc_id: 9, denomination: 'Petit bloc', siren: '123456789', communes: ['Saint-Paul'],
    n_parcelles: 3, surface_totale_m2: 1200, sdp_couverture: 3, sdp_residuelle_m2: 900, zonages: [] }
  const membres = ['A', 'B', 'C'].map((idu) => ({ idu, surface_m2: 400, sdp_residuelle_m2: 300 }))
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.includes('/modules/blocs?')) return Response.json({ total: 1, items: [bloc] })
    if (url.includes('/modules/blocs/9')) return Response.json({ ...bloc, membres })
    if (url.includes('/moteurs/config')) return Response.json({ assemblage_max_ecran: 8 })
    return Response.json([])
  }))
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={qc}><Blocs /></QueryClientProvider>)
  fireEvent.click(await screen.findByRole('button', { name: 'Petit bloc' }))
  const cases = await screen.findAllByRole('checkbox', { name: /dans l’assemblage/ })
  expect(cases).toHaveLength(3)
  expect(cases.every((c) => (c as HTMLInputElement).checked)).toBe(true)
  const carte = screen.getByRole('button', { name: 'Petit bloc' }).closest('[data-bloc-row]') as HTMLElement
  expect(within(carte).getByRole('button', { name: /Assembler ce bloc/ })).toBeTruthy()
  fireEvent.click(cases[1])   // on laisse B hors de l'assemblage
  fireEvent.click(within(carte).getByRole('button', { name: /Assembler la sélection \(2\)/ }))
  expect(useApp.getState().mselPrefill).toEqual(['A', 'C'])
})
