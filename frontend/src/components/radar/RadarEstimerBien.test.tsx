// ESTIMATEUR-FIX-1 — panneau Radar « Ce bien » : le bouton « Estimer ce bien → » ouvre « Estimer un bien »
// sur la PARCELLE rattachée à l'annonce ; sans parcelle rattachée, il n'apparaît pas.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fireEvent, render, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useApp } from '../../store/useApp'
import { RadarMarcheColonne } from './RadarMarcheColonne'

const CMP = { median: null, n: 0, ecart_pct: null, niveau: 'insuffisant', sous_seuil: true }
const bien = (idu: string | null) => ({
  bien_id: 7, commune: 'Saint-Paul', type_bien: 'maison', prix: 350000, eur_m2: 3500,
  demande: CMP, acte: CMP, anciennete_j: null, anciennete_mediane_j: null, anciennete_n: 0,
  anciennete_sous_seuil: true, historique_prix: [], url_sortante: 'https://www.leboncoin.fr/ad/ventes_immobilieres/1',
  portail: 'leboncoin', seuil_n: 30, idu,
})

let reponse: ReturnType<typeof bien>
beforeEach(() => {
  global.fetch = vi.fn(async (url: string) => {
    const u = String(url)
    if (u.includes('/vs-marche')) return { ok: true, json: async () => reponse }
    // le tableau de marché n'est pas l'objet du test : il tombe en état d'erreur
    return { ok: false, status: 500, json: async () => ({}) }
  }) as unknown as typeof fetch
  useApp.setState({ module: null, annonceParcellePrefill: null })
})
afterEach(() => { vi.restoreAllMocks(); useApp.setState({ module: null, annonceParcellePrefill: null }) })

const rendre = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}><RadarMarcheColonne commune={null} bienId={7} /></QueryClientProvider>)
}

it('parcelle rattachée : « Estimer ce bien → » ouvre Estimer un bien sur cette parcelle', async () => {
  reponse = bien('97415000AB0123')
  rendre()
  await waitFor(() => expect(document.querySelector('[data-ce-bien-estimer]')).not.toBeNull())
  fireEvent.click(document.querySelector('[data-ce-bien-estimer]')!)
  expect(useApp.getState().annonceParcellePrefill).toBe('97415000AB0123')
  expect(useApp.getState().module).toBe('analyser-annonce')
})

it('annonce sans parcelle rattachée : pas de bouton', async () => {
  reponse = bien(null)
  rendre()
  await waitFor(() => expect(document.querySelector('[data-ce-bien-portail]')).not.toBeNull())
  expect(document.querySelector('[data-ce-bien-estimer]')).toBeNull()
})
