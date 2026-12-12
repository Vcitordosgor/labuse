import { fireEvent, render, screen, cleanup } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import type { Fiche } from '../../lib/types'
import { SourcesDetails } from './SourcesDetails'

afterEach(cleanup)

it('sépare la date de la donnée et celle de son import, sans inventer une édition', () => {
  const f = { data_sources: [
    { nom: 'Région', categorie: null, fournisseur: 'Région', millesime: 'Données du 03/07/2023', fiabilite: null, date_import: '2026-12-05T06:00:00Z' },
    { nom: 'Cavités', categorie: null, fournisseur: null, millesime: null, fiabilite: null, date_import: '2026-12-05T06:00:00Z' },
  ] } as Fiche
  render(<SourcesDetails f={f} />)
  fireEvent.click(screen.getByRole('button', { name: /Catalogue des sources/ }))
  expect(screen.getByText('Données du 03/07/2023')).toBeTruthy()
  expect(screen.getAllByText('05/12/2026')).toHaveLength(2)
  expect(screen.getAllByText('Dernier import')).toHaveLength(2)
  expect(screen.getByText('Date de la donnée non établie')).toBeTruthy()
})
