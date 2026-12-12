import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { EtudeFaisabilite } from './EtudeFaisabilite'

afterEach(() => vi.unstubAllGlobals())

it('affiche la position du serveur dès Analyser, puis quitte la file quand le calcul démarre', async () => {
  let lectures = 0
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.endsWith('/etude/parcelles')) return Response.json({ parcelles: [], union: {}, contiguite: { ok: true } })
    if (url.endsWith('/etude/async')) return Response.json({ study_id: 'EF-test', etat: 'en_attente', position: 3 })
    if (url.includes('/etude/job/')) {
      lectures++
      return Response.json(lectures === 1 ? { etat: 'en_cours' }
        : { etat: 'echec', message: 'Échec témoin après admission.' })
    }
    return Response.json({})
  }))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={client}><EtudeFaisabilite initialIdus={['97404000AW0008']} /></QueryClientProvider>)
  const continuer = () => screen.getByRole('button', { name: 'Continuer' })
  await waitFor(() => expect(continuer()).toBeEnabled())
  fireEvent.click(continuer())
  fireEvent.click(screen.getByRole('button', { name: /Lotissement/ }))
  fireEvent.click(continuer())
  fireEvent.click(screen.getByRole('button', { name: 'Analyser' }))
  const texte = 'Une autre étude est en cours de calcul, la vôtre démarre dans quelques instants. Position dans la file : 3.'
  expect(await screen.findByText(texte)).toBeVisible()
  await waitFor(() => expect(screen.queryByText(texte)).toBeNull(), { timeout: 3500 })
  expect(screen.getByText(/En attente du résultat depuis/)).toBeVisible()
  await waitFor(() => expect(lectures).toBe(2), { timeout: 3500 })
}, 10000)
