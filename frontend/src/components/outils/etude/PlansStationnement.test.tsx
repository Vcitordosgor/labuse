import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { PlansStationnement } from './PlansStationnement'

it('sépare le deuxième sous-sol et la solution plus légère', () => {
  const etage = { places: 'M1,1 3,1 3,5 1,5Z', allees: '', dalle: '' }
  const plan = { terrain: '', bati: '', cadre: '0 0 15 15',
    niveaux: [{ ...etage, nombre: 2, niveau: -1 }, { ...etage, nombre: 1, niveau: -2 }] }
  render(<PlansStationnement plan={plan} secteur="S2" alternative="Sans R−2, 2 logements et 2 places." />)
  fireEvent.click(screen.getByText(/Voir les places par niveau/))
  expect(screen.getByRole('img', {name:'S2 · R−1 · 2 places'})).toBeVisible()
  expect(screen.getByRole('img', {name:'S2 · R−2 · 1 place'})).toBeVisible()
  expect(screen.getByText(/Sans R−2/)).toBeVisible()
  expect(screen.getByText(/Liaison au second niveau non démontrée/)).toBeVisible()
})
