import { render } from '@testing-library/react'
import { expect, it } from 'vitest'
import { ReglementPluBlock } from './blocks'

const NOTE = 'Hauteur réglementaire fixée secteur par secteur au document graphique : 4 à 15 m à l’égout selon le secteur — plan des hauteurs à consulter (Art. U 4 · p.9) ; capacité non calculée.'

it('PLU-FIX-1 — Saint-Benoît Ua : la fiche dit la fourchette, le plan des hauteurs et « capacité non calculée »', () => {
  const { container } = render(<ReglementPluBlock rp={{ disclaimer: '', zone_famille: 'U', zones: [{
    zone: 'Ua', calibree: false, hauteur_a_verifier: true, note: NOTE, document: 'Règlement', articles: [], url: null,
    regles_valeurs: [{ cle: 'hauteur', libelle: 'Hauteur', valeur: '4 à 15 m à l’égout selon le secteur — plan des hauteurs à consulter',
      etat: 'a_verifier', reference: 'Art. U 4 · p.9', url: null }],
  }] } as any} />)
  const p = container.querySelector('[data-hauteur-a-verifier]')
  expect(p?.textContent).toContain('plan des hauteurs à consulter')
  expect(p?.textContent).toContain('capacité non calculée')
})

it('PLU-FIX-1 — zone à hauteur connue : aucune note de hauteur à vérifier', () => {
  const { container } = render(<ReglementPluBlock rp={{ disclaimer: '', zone_famille: 'U', zones: [{
    zone: 'Ud', calibree: true, hauteur_a_verifier: false, note: 'autre note', document: 'Règlement', articles: [], url: null,
    regles_valeurs: [{ cle: 'hauteur', libelle: 'Hauteur', valeur: '9 m à l’égout', etat: 'chiffre', reference: 'Art. Ud10 · p.40', url: null }],
  }] } as any} />)
  expect(container.querySelector('[data-hauteur-a-verifier]')).toBeNull()
})
