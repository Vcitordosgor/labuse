import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useApp } from '../../store/useApp'
import { BASEMAP_SOURCES, TEMPS_MILLESIMES, basemapLabel } from '../map/basemaps'
import { TimeMachine } from './TimeMachine'
import { M08 } from './ModulePanel'

// Mandat TEMPS — 1) frise des millésimes (lot 3 conditionnel : ACTIVÉ, l'inventaire IGN a trouvé
// 5 mosaïques-période servant des dalles sur le 974 EN PLUS de 1950-65) ; 2) légende zones noires ;
// 3) contour de la parcelle épinglé sur les deux fonds (canal store tempsPinIdu).

// maplibre-gl ne tourne pas sous jsdom (WebGL) — stub minimal : la LÉGENDE et les libellés ne
// dépendent que du store, pas du rendu carte, donc le stub suffit à les faire rendre.
vi.mock('maplibre-gl', () => {
  class Map {
    on() { return this } once() { return this } off() { return this }
    jumpTo() {} remove() {} resize() {}
    getCenter() { return { lng: 55.4, lat: -20.9 } } getZoom() { return 15 }
    getBearing() { return 0 } getPitch() { return 0 } isStyleLoaded() { return true }
    getLayer() { return null } getSource() { return undefined }
    addSource() {} addLayer() {} removeLayer() {} removeSource() {} setFilter() {}
  }
  // MAPLIBRE-1 — reglerWorkerMaplibre() appelle setWorkerUrl + setWorkerCount ; le stub doit les exposer.
  const setWorkerUrl = () => {}
  const setWorkerCount = () => {}
  return { default: { Map, setWorkerUrl, setWorkerCount }, Map, setWorkerUrl, setWorkerCount }
})

const qc = () => new QueryClient({ defaultOptions: { queries: { retry: false } } })

describe('TEMPS — inventaire des millésimes servant réellement des dalles', () => {
  it('la frise expose 1950-65 + AU MOINS 2 autres millésimes (condition du lot 3)', () => {
    const autres = TEMPS_MILLESIMES.filter((m) => m.key !== 'bm-ortho-1950')
    expect(autres.length).toBeGreaterThanOrEqual(2)
    // chaque millésime de la frise a une source de fond réelle + un libellé résolu (jamais la clé brute)
    for (const m of TEMPS_MILLESIMES) {
      expect(BASEMAP_SOURCES[m.key]).toBeTruthy()
      expect(basemapLabel(m.key)).not.toBe(m.key)
    }
  })
})

describe('TEMPS — la frise (M08) + l\'épingle de la parcelle', () => {
  beforeEach(() => {
    global.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ coords: [55.4, -20.9] }) })) as unknown as typeof fetch
    useApp.setState({ parcelPrefill: '97415000CW0658', cmpLeft: 'bm-ortho-1950', tempsPinIdu: null })
  })
  afterEach(() => { vi.restoreAllMocks(); useApp.setState({ parcelPrefill: null, tempsPinIdu: null }) })

  it('désigner la parcelle l\'ÉPINGLE (store) et déplie la frise chronologique complète', async () => {
    render(<QueryClientProvider client={qc()}><M08 /></QueryClientProvider>)
    // la frise apparaît une fois la parcelle désignée (via parcelPrefill)
    await waitFor(() => expect(document.querySelector('[data-temps-frise]')).toBeTruthy())
    // un bouton par millésime + les nouveaux millésimes visibles
    const boutons = document.querySelectorAll('[data-cmp-left]')
    expect(boutons.length).toBe(TEMPS_MILLESIMES.length)
    // CORRECTION-6.K — l'ANNÉE de la prise de vue, plus la plage de la série IGN
    for (const an of ['Carte SCAN 50 (1950)', '1950-1965', '2008', '2013', '2017', '2022']) expect(screen.getByText(an)).toBeTruthy()
    // RETOURS-15 C2 — millésimes en Chip ; l'« après » verrouillé = chip « Aujourd'hui » (borne de droite).
    expect(document.querySelector('[data-cmp-aujourdhui]')?.textContent).toContain('Ortho Express 2025')
    // l'épingle est posée dans le store (consommée par TimeMachine sur les deux fonds)
    expect(useApp.getState().tempsPinIdu).toBe('97415000CW0658')
    // choisir un millésime récent met à jour le fond « avant »
    ;(document.querySelector('[data-cmp-left="bm-ortho-2016"]') as HTMLElement).click()
    expect(useApp.getState().cmpLeft).toBe('bm-ortho-2016')
  })
})

// RECETTE-OUTILS-1 (point 24) — le bloc « TEMPS — légende des zones noires » est retiré : l'encart
// `data-temps-legende` a été supprimé de l'outil (demande Vic), le test de sa présence n'a plus d'objet.

describe('Contour cadastral du volet ancien', () => {
  it('retient uniquement les archives comprises dans la période visible', async () => {
    const idu = '97401000AD1375'
    const client = qc()
    client.setQueryData(['cad-epoque', idu], {
      features: ['2017-07-06', '2008-06-27'].map((millesime) => ({ properties: { millesime } })),
    })
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    const initial = useApp.getState()
    useApp.setState({ tempsPinIdu: idu, cmpLeft: 'bm-ortho-2016' })
    const view = render(<QueryClientProvider client={client}><TimeMachine /></QueryClientProvider>)
    try {
      fireEvent.click(screen.getByRole('button', { name: "Parcellaire de l'époque" }))
      expect(screen.getByText(/06\/07\/2017/)).toBeTruthy()
      expect(screen.queryByText(/27\/06\/2008/)).toBeNull()
      act(() => useApp.getState().setCmpLeft('bm-ortho-2006'))
      expect(screen.getByText(/27\/06\/2008/)).toBeTruthy()
      act(() => useApp.getState().setCmpLeft('bm-ortho-2021'))
      expect(screen.getByText(/Aucun contour d’origine archivé/)).toBeTruthy()
    } finally {
      view.unmount()
      useApp.setState({ tempsPinIdu: initial.tempsPinIdu, cmpLeft: initial.cmpLeft })
      vi.unstubAllGlobals()
      client.clear()
    }
  })
})
