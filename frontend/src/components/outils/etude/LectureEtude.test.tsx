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

  it('rend le nombre de logements isolés visible lorsque la révision les a comptés', () => {
    const texte = 'Le PPR rouge sépare 437 m² des accès. Desserte à justifier. 15 logements dessinés se trouvent dans ce secteur.'
    render(<AlertesPlan decision={{ ...decision!, lecture: { morceaux: [], implantation: null, acces_isole: texte } }}
      liaison={null} voirCoupure={vi.fn()} />)
    const alerte = screen.getByText('Faites vérifier la desserte des 15 logements isolés par le PPR.')
    expect(alerte).toBeVisible()
    expect(screen.getByText(texte)).not.toBeVisible()
    fireEvent.click(alerte)
    expect(screen.getByText(texte)).toBeVisible()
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
  it('affiche la trajectoire de la place choisie et conserve un trou dans la recherche', () => {
    const vehicule = { nom: 'Voiture témoin', largeur_m: 2, rayon_essai_m: 5, source: '#vehicule', source_largeur: '#largeur' }
    const svg = '<svg><g data-place-essai="2"><path /></g><g id="g-place-2"><path /></g><g id="g-trajet-1"><path /></g><g id="g-trajet-3"><path /></g></svg>'
    const liaison = { motif: 'Tracé évalué.', reliees: 3, total: 3, manoeuvre: { vehicule, virages_a_plat: true,
      places_testees: 3, places_avec_trajectoire: 2, numeros: [1, 3], changements_de_sens: [0, 4], schema_svg: svg },
      approche_voie: { etat: 'axe recoupé', lecture: 'Axe cartographié à 6 m.', largeur_m: 5 } }
    const { container } = render(<AlertesPlan decision={undefined} liaison={liaison} voirCoupure={vi.fn()} />)
    fireEvent.click(screen.getByText('Voir le détail'))
    fireEvent.click(screen.getByText('Voir les places testées'))
    const choix = screen.getByLabelText('Place à examiner')
    expect(screen.getByText('Trajet sans changement de sens.')).toBeVisible()
    fireEvent.change(choix, { target: { value: '3' } })
    expect(screen.getByText('4 changements de sens.')).toBeVisible()
    expect(container.querySelector('#g-trajet-3')).toBeVisible()
    expect(container.querySelector('#g-trajet-1')).not.toBeVisible()
    fireEvent.pointerUp(container.querySelector('[data-place-essai="2"] path')!)
    expect(container.querySelector('#g-place-2')).toBeVisible()
    expect(screen.getByText('Aucun trajet trouvé pour cette place.')).toBeVisible()
    expect(container.querySelector('#g-trajet-3')).not.toBeVisible()
    fireEvent.click(screen.getByText('Du seuil à la rue'))
    expect(screen.getByText('Axe cartographié à 6 m.')).toBeVisible()
    expect(screen.getByText(/droit d’accès restent à vérifier/)).toBeVisible()
  })

})

it('affiche en entier les servitudes d’une ancienne révision avant de déplier', () => {
  render(<ControleLigne c={{ nom: 'ER / EBC / SUP / servitudes', mesure: 'emplacement_reserve, sup',
    resultat: 'À confirmer', regle: 'présente(s)', citation: null, detail: 'Règlement à consulter.' }} />)
  expect(screen.getByText("Emplacement réservé, servitude d'utilité publique")).toBeVisible()
  expect(screen.queryByText(/emplacement_reserve/i)).toBeNull()
})
