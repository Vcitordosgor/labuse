import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import * as api from '../../../lib/api'
import { Comparer } from './NegociationEtude'
import type { Solution } from './negociation'

it('oriente vers un autre dessin après un essai en surface sans plan, sans annoncer zéro logement', async () => {
  const garde = vi.fn()
  const appel = vi.spyOn(api, 'postEtude').mockResolvedValue({
    verdict: 'Aucun plan trouvé sous ces hypothèses', message: 'Aucune implantation dessinée.', variantes: [],
  } as unknown as api.EtudePayload)
  const actuel: Solution = {
    demande: { idus: ['temoin'], stationnement: 'sous_sol' }, ref: 'votre_programme',
    resultat: { revision_id: 'ER-initiale', variantes: [{
      ref: 'votre_programme', resume: { logements: 12 }, decision: { coherent: true, plan: 12 },
      stationnement: { mode: 'sous_sol', places: 12 },
    }] } as unknown as api.EtudePayload,
  }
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
  }
})
