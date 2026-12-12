import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import * as api from '../../../lib/api'
import { Comparer } from './NegociationEtude'
import type { Solution } from './negociation'

const actuel: Solution = {
  demande: { idus: ['temoin'], stationnement: 'sous_sol' }, ref: 'votre_programme',
  resultat: { revision_id: 'ER-initiale', variantes: [{
    ref: 'votre_programme', resume: { logements: 12 }, decision: { coherent: true, plan: 12, lignes: [] },
    stationnement: { mode: 'sous_sol', places: 12 },
  }] } as unknown as api.EtudePayload,
}

it('oriente vers un autre dessin après un essai en surface sans plan, sans annoncer zéro logement', async () => {
  const garde = vi.fn()
  const archive = vi.spyOn(api, 'getEtudeRevisionParConfig').mockRejectedValue(new api.ApiError('archive', 404))
  const appel = vi.spyOn(api, 'postEtude').mockResolvedValue({
    verdict: 'Aucun plan trouvé sous ces hypothèses', message: 'Aucune implantation dessinée.', variantes: [],
  } as unknown as api.EtudePayload)
  try {
    render(<QueryClientProvider client={new QueryClient()}>
      <Comparer actuel={actuel} garder={garde} choisir={vi.fn()} />
    </QueryClientProvider>)
    fireEvent.click(screen.getByRole('button', { name: 'Tester le stationnement en surface' }))
    expect(await screen.findByText(/Faute de plan en surface/)).toBeVisible()
    expect(screen.queryByText(/Nombre de logements en surface à calculer|0 logement/)).toBeNull()
    expect(garde).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('Voir le détail de l’essai'))
    expect(screen.getByText('Aucune implantation dessinée.')).toBeVisible()
  } finally {
    appel.mockRestore()
    archive.mockRestore()
  }
})

it('rouvre une solution en surface déjà chiffrée, sans relancer le moteur', async () => {
  const resultat = { revision_id: 'ER-surface', variantes: [{
    role: 'votre_programme', ref: 'votre_programme', resume: { logements: 8 },
    decision: { coherent: true, plan: 8, lignes: [], statut: 'À revoir' },
    stationnement: { mode: 'aerien', places: 8, places_imposees: 8 },
  }] } as unknown as api.EtudePayload
  const archive = vi.spyOn(api, 'getEtudeRevisionParConfig').mockResolvedValue(resultat)
  const calcul = vi.spyOn(api, 'postEtude')
  const choisir = vi.fn()
  try {
    render(<QueryClientProvider client={new QueryClient()}>
      <Comparer actuel={actuel} garder={vi.fn()} choisir={choisir} />
    </QueryClientProvider>)
    const ouvrir = await screen.findByRole('button', { name: 'Voir le plan en surface' })
    expect(screen.getByRole('status')).toHaveTextContent('8 logements dessinés contre 12')
    expect(screen.getByRole('status')).toHaveTextContent('À revoir')
    fireEvent.click(ouvrir)
    expect(archive).toHaveBeenCalledWith({ idus: ['temoin'], stationnement: 'aerien' })
    expect(choisir).toHaveBeenCalledWith({ demande: { idus: ['temoin'], stationnement: 'aerien' }, resultat, ref: 'votre_programme' })
    expect(calcul).not.toHaveBeenCalled()
  } finally {
    archive.mockRestore()
    calcul.mockRestore()
  }
})
