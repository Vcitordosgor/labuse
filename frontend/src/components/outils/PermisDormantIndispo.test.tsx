// RETOUCHES-1129 (C, n° 15) — « Permis dormants : 0 » : là où la mesure du bâti manque, le serveur ne
// peut prouver « aucun bâtiment détecté » et sert désormais `dormant: null` + un motif. L'écran affiche
// « — » (jamais « 0 ») et le motif, dans le « i » de la ligne et au pied de la liste dormante.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fireEvent, render, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useApp } from '../../store/useApp'
import { M03 } from './ModulePanel'

const MOTIF = 'Mesure du bâti absente sur ce serveur : impossible de dire quels permis sont dormants (aucun bâtiment détecté ne peut être prouvé).'
const ETATS = {
  total: 51062, geocodes: 50367, donnees_jusqu_au: '2026-09-30', coupure_recent: '2024-09-30', sans_date: 1,
  etats: { recent: 5246, dormant: null, acheve: 21157, autre: 24659 }, dormant_indisponible: MOTIF,
}

beforeEach(() => {
  global.fetch = vi.fn(async (url: string) => {
    const u = String(url)
    if (u.includes('etats=true')) return { ok: true, json: async () => ETATS }
    if (u.includes('/modules/promesses') && u.includes('count_only')) return { ok: true, json: async () => ({ total: null, indisponible: MOTIF }) }
    if (u.includes('/modules/promesses')) return { ok: true, json: async () => ({ total: null, items: [], has_more: false, indisponible: MOTIF }) }
    if (u.includes('/modules/permis-communes')) return { ok: true, json: async () => [] }
    if (u.includes('/modules/permis')) return { ok: true, json: async () => ({ total: 5246, items: [], carte: [], has_more: false }) }
    if (u.includes('/communes')) return { ok: true, json: async () => [] }
    return { ok: true, json: async () => ({}) }
  }) as unknown as typeof fetch
  useApp.setState({ module: 'permis', commune: null, zone: null, permitHover: null, permitToOpen: null })
})
afterEach(() => { vi.restoreAllMocks(); useApp.setState({ module: null }) })

it('mesure du bâti absente : « — » et jamais « 0 » sur la ligne Permis dormants, motif dans le « i »', async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={qc}><M03 /></QueryClientProvider>)
  await waitFor(() => expect(document.querySelector('[data-permis-seg="cours"]')?.textContent).toContain('246'))
  const n = document.querySelector('[data-permis-seg-n="mort"]')!
  expect(n.textContent?.trim()).toBe('—')
  // le segment dormant ouvert : le pied de liste DIT le motif (pas « 0 permis dormants sur la carte »)
  fireEvent.click(document.querySelector('[data-permis-seg="mort"]')!)
  fireEvent.click(document.querySelector('[data-permis-bloc-toggle="liste"]')!)   // la liste vit dans un accordéon replié
  await waitFor(() => expect(document.querySelector('[data-permis-dormant-indispo]')?.textContent).toContain('Mesure du bâti absente'))
  expect(document.body.textContent).not.toContain('0 permis dormants sur la carte')
})
