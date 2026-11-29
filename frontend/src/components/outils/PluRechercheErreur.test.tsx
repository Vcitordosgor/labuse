// RETOUCHES-1129 (C, n° 11) — « Erreur de recherche. » : l'écran masquait la RAISON du refus. Un 503
// passager (connexions saturées : « Service momentanément chargé, réessayez dans un instant. ») ou un
// serveur injoignable s'affichait comme une panne muette de la recherche. L'écran dit désormais ce que
// le serveur répond, et « Réessayer » relance la même recherche.
import { fireEvent, render, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, expect, it, vi } from 'vitest'
import { PluAnnuaire } from './PluAnnuaire'
import { useApp } from '../../store/useApp'

const appels: string[] = []
let mode: 'charge' | 'reseau' | 'ok' = 'charge'
vi.mock('../../lib/api', async () => {
  const vrai = await vi.importActual<typeof import('../../lib/api')>('../../lib/api')
  return {
    ...vrai,
    pluAnnuaireCommunes: async () => ({ communes: [{ insee: '97404', commune: "L'Étang-Salé", statut: 'servable' }] }),
    pluAnnuairePack: async () => ({ disponible: false }),
    pluAnnuaireSearch: async (q: string) => {
      appels.push(q)
      if (mode === 'charge') throw new vrai.ApiError('/modules/plu-annuaire/search', 503, 'Service momentanément chargé, réessayez dans un instant.')
      if (mode === 'reseau') throw new TypeError('Failed to fetch')
      return { n: 0, n_total: 0, resultats: [], message: 'Aucun extrait indexé ne correspond à « cloture ».' }
    },
  }
})

beforeEach(() => { appels.length = 0 })

async function chercher(mot: string) {
  useApp.setState({ pluPrefill: { insee: '97404', zone: null } })
  const page = render(<QueryClientProvider client={new QueryClient()}><PluAnnuaire /></QueryClientProvider>)
  const q = await waitFor(() => {
    const input = page.container.querySelector('input[data-plu-q]')
    expect(input).toBeTruthy()
    return input!
  })
  fireEvent.change(q, { target: { value: mot } })
  fireEvent.keyDown(q, { key: 'Enter' })
  return page
}

it('503 passager : l’écran dit la raison du serveur, pas « Erreur de recherche. »', async () => {
  mode = 'charge'
  const page = await chercher('cloture')
  await page.findByText(/Service momentanément chargé, réessayez dans un instant\./)
  expect(page.queryByText('Erreur de recherche.')).toBeNull()
})

it('serveur injoignable : message explicite, et « Réessayer » relance la même recherche', async () => {
  mode = 'reseau'
  const page = await chercher('cloture')
  await page.findByText(/serveur ne répond pas/i)
  mode = 'ok'
  fireEvent.click(page.getByRole('button', { name: /Réessayer/ }))
  await waitFor(() => expect(appels).toEqual(['cloture', 'cloture']))
  await waitFor(() => expect(page.queryByText(/serveur ne répond pas/i)).toBeNull())
})
