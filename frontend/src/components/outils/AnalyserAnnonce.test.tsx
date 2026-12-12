import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AnalyserAnnonce } from './AnalyserAnnonce'
import { useApp } from '../../store/useApp'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it.each([true, false])('dirige le lien collé vers le Radar et permet de confirmer par adresse (connue=%s)', async (connue) => {
  const reponse = connue
    ? { ok: true, annonce: { type: 'maison', prix: 329000, commune: 'Saint-Denis', releve_le: '2026-10-29' } }
    : { ok: false, erreur: 'url_bloquee' }
  const fetcher = vi.fn(async () => new Response(JSON.stringify(reponse)))
  vi.stubGlobal('fetch', fetcher)
  useApp.setState({ selectedIdu: null, annonceParcellePrefill: null })
  render(<QueryClientProvider client={new QueryClient()}><AnalyserAnnonce /></QueryClientProvider>)
  const url = 'https://www.leboncoin.fr/ad/ventes_immobilieres/3236529413'
  fireEvent.paste(screen.getByRole('combobox'), { clipboardData: { getData: () => url } })
  expect(await screen.findByText(connue ? /Confirmez la parcelle/ : /absente du Radar/)).toBeTruthy()
  expect(screen.getByRole('combobox')).toBeTruthy()
  expect(fetcher.mock.calls).toHaveLength(1)
  expect(fetcher).toHaveBeenCalledWith('/radar/annonce/analyser', expect.objectContaining({
    method: 'POST', body: JSON.stringify({ url, faits_seuls: true }),
  }))
})
