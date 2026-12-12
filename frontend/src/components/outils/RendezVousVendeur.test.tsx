import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { Estimer3Rapport, VenteMiroir } from '../../lib/api'
import { fmtEur, fmtM2 } from '../../lib/format'
import { RendezVousVendeur, SimulationVente, surfaceActe } from './RendezVousVendeur'

const acte: VenteMiroir = {
  mid: '2023-1321583', idu: '97411000EN0708', jour: '2023-12-28',
  prix: 415300, score: 88.22, documente: 100, distance: 46,
  criteres: [
    { cle: 'surface', nom: 'Surface habitable (m²)', vente: 140, sujet: 140, poids: 40, points: 40 },
    { cle: 'terrain', nom: 'Terrain (m²)', vente: 462, sujet: 638, poids: 25, points: 18.1 },
  ],
}
const rapport = {
  type_bien: 'maison', estimation: {}, miroir: { top: [acte] },
  derniere_vente: { date: '01/2025', prix_eur: 422000, nature: 'maison' },
} as Estimer3Rapport

it('explique la distance, le prix signé, le sens de l’écart de terrain et le mois de la visite', () => {
  render(<RendezVousVendeur rapport={rapport} />)
  const texte = document.body.textContent ?? ''
  for (const fragment of [fmtEur(415300), '46 m', 'décembre 2023', fmtM2(176) + ' de terrain de moins', 'janvier 2025']) expect(texte).toContain(fragment)
  expect(surfaceActe(acte)).toBe(140)
})

it('avec zéro miroir sur un appartement, demande le lot et garde sa vente distincte', () => {
  render(<RendezVousVendeur rapport={{ ...rapport, type_bien: 'appartement', miroir: undefined }} />)
  expect(screen.getByText(/Aucune vente miroir/)).toBeTruthy()
  expect(screen.getByText(/sa surface privative/)).toBeTruthy()
  expect(document.body.textContent).not.toContain('depuis la vente')
})

it('attend une hypothèse explicite et permet de la retirer', () => {
  render(<SimulationVente vente={acte} />)
  fireEvent.click(screen.getByText(/Que donnerait la vente/))
  expect(screen.queryByRole('status')).toBeNull()
  const taux = screen.getByLabelText('Évolution simulée')
  fireEvent.change(taux, { target: { value: '5' } })
  expect(screen.getByRole('status').textContent).toContain(fmtEur(436000))
  fireEvent.change(taux, { target: { value: '' } })
  expect(screen.queryByRole('status')).toBeNull()
})
