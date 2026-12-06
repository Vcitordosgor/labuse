// CORRECTION-1 — note du runbook (BASCULE-PROD § Classement servi) : « propriétaires 2026 ; classement
// sur la photo 2025 ». Le TEXTE vient du serveur (point unique `proprietaire_servi`) ; la fiche et la
// liste classée l'affichent tel quel, et n'affichent rien quand la note est absente (après recalcul).
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { NoteClassement } from '../../lib/types'

const NOTE: NoteClassement = {
  texte: 'Propriétaires à jour (2026) ; classement encore sur la photo 2025, recalcul à venir.',
  proprietaires_millesime: 2026, classement_millesime: 2025, run: 'q_v20',
}

vi.mock('../../lib/api', async (orig) => ({
  ...(await orig<typeof import('../../lib/api')>()),
  getNoteClassement: vi.fn(async () => ({ note: NOTE })),
}))

describe('note « propriétaires 2026 ; classement sur la photo 2025 »', { timeout: 15_000 }, () => {
  it('fiche : la ligne explique le millésime du classement', async () => {
    const { NoteClassementLigne } = await import('./Fiche')
    const { container } = render(<NoteClassementLigne note={NOTE} />)
    expect(container.querySelector('[data-note-classement]')?.textContent).toBe('Propriétaires à jour (2026) ; classement fondé sur les données de 2025. Mise à jour à venir.')
  })

  it('fiche : rien quand la note est absente (classement recalculé)', async () => {
    const { NoteClassementLigne } = await import('./Fiche')
    const { container } = render(<NoteClassementLigne note={null} />)
    expect(container.querySelector('[data-note-classement]')).toBeNull()
  })

  it('liste classée : la note servie par /proprietaires/note-classement', async () => {
    const { NoteClassementListe } = await import('../panel/ResultsSection')
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={qc}><NoteClassementListe /></QueryClientProvider>)
    expect((await screen.findByText(NOTE.texte)).hasAttribute('data-note-classement')).toBe(true)
  })
})
