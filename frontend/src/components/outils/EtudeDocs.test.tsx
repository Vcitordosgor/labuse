import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useApp } from '../../store/useApp'
import { MODULES } from './registry'
import { EtudeEcran } from './EtudeEcran'
import { DocumentsView } from '../documents/DocumentsView'

// IMPLANTATION-4 (LOT A) — l'Étude de faisabilité a QUITTÉ les Outils et vit dans Docs : overlay plein
// écran piloté par le store (`etudeIdus`), ouvert par la 9e carte Docs / la tuile fiche / le pont
// Assemblage / les anciens liens #m=programme. On vérifie : (1) `programme` n'est plus une carte du menu
// (verrou du nombre d'outils) ; (2) ouvrir/fermer l'overlay et sa fermeture à TOUTE navigation ;
// (3) l'overlay rend l'écran d'étude complet (même composant M22, en embedded).

const qc = () => new QueryClient({ defaultOptions: { queries: { retry: false } } })
const renderEtude = () => render(<QueryClientProvider client={qc()}><EtudeEcran /></QueryClientProvider>)

describe('LOT A — l\'Étude quitte les Outils', () => {
  it('« programme » est au registre mais HORS menu (hidden) — 16 tuiles visibles', () => {
    const prog = MODULES.find((m) => m.key === 'programme')
    expect(prog).toBeTruthy()                 // la clé reste valide (COMPONENTS, rétro-compat liens)
    expect(prog!.hidden).toBe(true)           // mais plus de carte au Rail
    const visibles = MODULES.filter((m) => !m.hidden)
    expect(visibles.some((m) => m.key === 'programme')).toBe(false)
    // OUTILS-ETUDES-1 (planche N-Outils) — les études (Étude de faisabilité, Estimer un bien, Page
    // acquéreur) vivent sur la page Études (hidden). GABARIT-OUTIL-1 (mandat Vic) : le « Gabarit
    // réglementaire » RETROUVE sa carte au menu Outils → 15 outils visibles (gabarit VISIBLE).
    // RETOUCHES-1216 (2) : « ERP · état des risques » rejoint le menu Outils → 16 (il reste aussi dans Études).
    expect(visibles.length).toBe(16)
    expect(visibles.some((m) => m.key === 'erp')).toBe(true)
    expect(visibles.some((m) => m.key === 'gabarit')).toBe(true)
    expect(visibles.some((m) => m.key === 'analyser-annonce')).toBe(false)
    expect(visibles.some((m) => m.key === 'page-acquereur')).toBe(false)
  })
})

describe('LOT A — overlay Étude dans Docs', () => {
  // ETUDE-V6 (Lot A) — l'overlay monte désormais le parcours 3 étapes (EtudeV6). L'étape 1 valide
  // l'assiette par POST /modules/etude/parcelles → on sert une réponse valide à ce mock.
  const PARCELLES_OUT = {
    parcelles: [{ idu: '97404000AW0099', commune: "L'Étang-Salé", section: 'AW', numero: '99', reference: 'AW 99',
      contenance_cadastrale_m2: 501, surface_reelle_m2: 504.3, ecart_m2: 3.3, zone_plu: 'UA', zone_famille: 'U',
      qualite_geometrique: 'régulière', polsby_popper: 0.77, largeur_inscriptible_m: 20, disparue_le: null }],
    union: { surface_reelle_m2: 504.3, perimetre_m: 90, aire_cadastrale_m2: 501, ecart_m2: 3.3, nb_parcelles: 1 },
    contiguite: { ok: true, composantes: [['97404000AW0099']], aretes: [], tolerance_m: 0.5, message: null },
    signaux: { communes_differentes: null, zones_differentes: null, ravine_traversante: null, proprietaires_presumes: null, proprietaires_statut: 'non vérifié' },
    sources: { cadastre: { source: 'Cadastre (API Carto PCI)', millesime: 'PCI', derniere_synchro: '2026-10-11' } },
  }
  beforeEach(() => { useApp.setState({ etudeIdus: null }); global.fetch = vi.fn(async (u: string) =>
    (String(u).includes('/modules/etude/parcelles')
      ? { ok: true, json: async () => PARCELLES_OUT }
      : { ok: true, json: async () => ({}) }) as never) as unknown as typeof fetch })
  afterEach(() => { vi.restoreAllMocks(); useApp.setState({ etudeIdus: null }) })

  it('ouvrirEtude pose l\'assiette, fermerEtude la retire', () => {
    useApp.getState().ouvrirEtude(['97404000AW0099'])
    expect(useApp.getState().etudeIdus).toEqual(['97404000AW0099'])
    useApp.getState().fermerEtude()
    expect(useApp.getState().etudeIdus).toBeNull()
  })

  it('TOUTE navigation ferme l\'overlay (CLOSE_OVERLAYS)', () => {
    useApp.getState().ouvrirEtude(['97404000AW0099'])
    useApp.getState().setView('documents')
    expect(useApp.getState().etudeIdus).toBeNull()        // fermé par le cleanup centralisé
    useApp.getState().ouvrirEtude(['97404000AW0099'])
    useApp.getState().setModule('assemblage')
    expect(useApp.getState().etudeIdus).toBeNull()
  })

  it('fermé → ne rend rien ; ouvert → le parcours 3 étapes (titre + étape 1 + assiette)', async () => {
    const { container, rerender } = renderEtude()
    expect(container.querySelector('[data-etude-ecran]')).toBeNull()   // etudeIdus null → rien
    useApp.getState().ouvrirEtude(['97404000AW0099'])
    rerender(<QueryClientProvider client={qc()}><EtudeEcran /></QueryClientProvider>)
    await waitFor(() => expect(container.querySelector('[data-etude-ecran]')).toBeTruthy())
    expect(container.textContent).toContain('Étude de faisabilité')
    expect(container.textContent).toContain('Choisissez votre terrain')          // étape 1
    // l'assiette (initialIdus) amorce la validation → la référence de la parcelle apparaît
    await waitFor(() => expect(container.textContent).toContain('AW 99'))
  })

  it('« ← Fermer » referme l\'overlay', async () => {
    useApp.getState().ouvrirEtude(['97404000AW0099'])
    const { container, getByText } = renderEtude()
    await waitFor(() => expect(container.querySelector('[data-etude-ecran]')).toBeTruthy())
    fireEvent.click(getByText('← Fermer'))
    expect(useApp.getState().etudeIdus).toBeNull()
  })
})

// IMPLANTATION-4 (parcelles multiples) — dans Docs, la carte « Étude de faisabilité » ouvre DIRECTEMENT
// l'écran d'étude (état 1, assiette VIDE à composer), SANS la fenêtre « Sur quelle parcelle ? ».
describe('parcelles multiples — la carte Docs ouvre l\'état 1 (pas de picker)', () => {
  beforeEach(() => { useApp.setState({ etudeIdus: null }); global.fetch = vi.fn(async (u: string) =>
    ({ ok: true, json: async () => (String(u).includes('/documents') ? { documents: [], total: 0 } : {}) }) as never) as unknown as typeof fetch })
  afterEach(() => { vi.restoreAllMocks(); useApp.setState({ etudeIdus: null }) })

  it('clic sur la carte Étude → ouvrirEtude([]) et AUCUNE fenêtre « Sur quelle parcelle ? »', async () => {
    // RETOURS-18 (pt 19) — ancien flux rétabli : la CARTE ENTIÈRE est cliquable (plus de bouton « Générer »).
    // L'Étude de faisabilité ouvre directement l'écran-assiette (vide, à composer), sans fenêtre de choix.
    render(<QueryClientProvider client={qc()}><DocumentsView /></QueryClientProvider>)
    const carte = await waitFor(() => {
      const b = [...document.querySelectorAll('button')].find((x) => /Étude de faisabilité/.test(x.textContent ?? ''))
      if (!b) throw new Error('carte Étude introuvable')
      return b as HTMLElement
    })
    fireEvent.click(carte)
    expect(useApp.getState().etudeIdus).toEqual([])          // overlay demandé, assiette vide
    expect(screen.queryByText('Sur quelle parcelle ?')).toBeNull()   // pas de fenêtre de choix
  })
})
