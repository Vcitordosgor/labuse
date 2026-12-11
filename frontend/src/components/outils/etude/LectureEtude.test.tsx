import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { EtudeControle, EtudeVariante } from '../../../lib/api'
import { AlertesPlan, ControleLigne } from './LectureEtude'

const decision: EtudeVariante['decision'] = {
  demande: 48, plan: 43, manque: 5, coherent: true, verdict: 'À compléter', statut: null, controles: {},
  lignes: [{ type: 'T4', demande: 9, plan: 4, manque: 5 }],
  lecture: {
    morceaux: [], implantation: null, objectif: '48 logements non démontrés. UC 10.2 p. 40.',
    acces_isole: 'Le PPR rouge sépare les accès. Traversée à justifier.',
  },
}

const controle: EtudeControle = {
  nom: 'Perméabilité (pleine terre)', mesure: 'surface disponible 564 m²', resultat: 'À confirmer',
  citation: 'PLU art. UA 2.6 · p. 21 — « Extrait »', regle: '≥ 370 m²', detail: 'Plantation à vérifier.',
}

describe('Lecture du plan', () => {
  it('garde le manque par type et la coupure visibles, avec deux replis indépendants', () => {
    const voir = vi.fn()
    render(<AlertesPlan decision={decision} liaison={null} voirCoupure={voir} />)
    expect(screen.getByText('Il manque 5 T4 pour atteindre les 48 logements demandés.')).toBeVisible()
    expect(screen.getByText('Le PPR rouge sépare les accès.')).toBeVisible()
    const objectif = screen.getByText(/UC 10\.2/)
    expect(objectif).not.toBeVisible()
    const [programme, acces] = screen.getAllByText('Voir le détail')
    fireEvent.click(programme)
    expect(objectif).toBeVisible()
    expect(screen.getByText('Traversée à justifier.')).not.toBeVisible()
    fireEvent.click(acces)
    fireEvent.click(screen.getByRole('button', { name: 'Voir la coupure' }))
    expect(voir).toHaveBeenCalledOnce()
  })

  it('ne donne aucun décompte quand le plan est incohérent', () => {
    render(<AlertesPlan decision={{ ...decision, coherent: false }} liaison={null} voirCoupure={vi.fn()} />)
    expect(screen.queryByText(/Il manque/)).toBeNull()
    expect(screen.getByText(/reste à démontrer/)).toBeVisible()
  })

  it('ne convertit ni un accès inconnu en zéro ni une liaison dessinée en validation', () => {
    const props = { decision: undefined, voirCoupure: vi.fn() }
    const { rerender } = render(<AlertesPlan {...props} liaison={{ reliees: null, total: 22, motif: 'Tracé non retenu.' }} />)
    expect(screen.getByText(/n’est pas démontré/)).toBeVisible()
    expect(screen.queryByText(/0\/22/)).toBeNull()
    fireEvent.click(screen.getByText('Voir le détail'))
    expect(screen.getByText(/Tracé non retenu. Le sol disponible ne déduit pas de rampe./)).toBeVisible()
    rerender(<AlertesPlan key="autre" {...props} liaison={{ reliees: 22, total: 22, motif: 'Voirie de 5 m (UA 3.1.2 · p. 23).' }} />)
    expect(screen.getByText(/reste à valider .*22\/22/)).toBeVisible()
    expect(screen.getByText(/UA 3\.1\.2/)).not.toBeVisible()
    fireEvent.click(screen.getByText('Voir le détail'))
    expect(screen.getByText(/UA 3\.1\.2 · p. 23/)).toBeVisible()
  })

  it('réunit mesure, réserve, référence et action sans changer le résultat', () => {
    const voir = vi.fn()
    render(<ControleLigne c={controle} voir={voir} />)
    expect(screen.getByText('À confirmer')).toBeVisible()
    expect(screen.getByText('Surface disponible 564 m²')).toBeVisible()
    const ref = screen.getByText('UA 2.6 · p. 21')
    expect(ref).not.toBeVisible()
    expect(screen.getByText('Plantation à vérifier.')).not.toBeVisible()
    fireEvent.click(screen.getByText(controle.nom))
    expect(ref).toBeVisible()
    expect(screen.getByText('Plantation à vérifier.')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Isoler sur le plan' }))
    expect(voir).toHaveBeenCalledOnce()
    fireEvent.click(screen.getByText(controle.nom))
    expect(ref).not.toBeVisible()
  })

  it('déplace aussi les articles du titre et conserve les décimales de la référence', () => {
    render(<ControleLigne c={{ ...controle, nom: 'Part perméable (UC 13.1)', citation: null, detail: null }} />)
    const ref = screen.getByText('UC 13.1')
    expect(ref).not.toBeVisible()
    fireEvent.click(screen.getByText('Part perméable'))
    expect(ref).toBeVisible()
  })

  it('distingue les zones de risque et conserve le texte long sans exposer la liste technique', () => {
    render(<ControleLigne c={{ ...controle, nom: 'PPR — instruction par zone', mesure: 'lots : 0.00 m²',
      regle: 'PPR B3 (2026-04-16)', citation: null, detail: 'source incohérente — Voir le §7.1.' }} />)
    expect(screen.queryByText(/lots/)).toBeNull()
    expect(screen.getByText('Sources contradictoires')).toBeVisible()
    fireEvent.click(screen.getByText('PPR · zone B3'))
    expect(screen.getByText(/Voir le §7\.1/)).toBeVisible()
    expect(screen.getByText('PPR B3 (2026-04-16)')).toBeVisible()
  })
})
