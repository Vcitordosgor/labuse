import { render } from '@testing-library/react'
import { expect, it } from 'vitest'
import { HauteurAVerifierPotentiel, hauteursAVerifier } from './HauteurAVerifierPotentiel'

const AP0762 = [
  'hauteur à vérifier : bande de 50 m de la liaison RN1E–Moulin Joli non cartographiée',
  'Implantation en limite séparative possible sous conditions : capacité supérieure possible, à vérifier.',
]

it('RETOURS-1216 — AP0762 : l’avertissement « hauteur à vérifier » s’affiche dans le Potentiel', () => {
  const { container } = render(<HauteurAVerifierPotentiel avertissements={AP0762} />)
  const bloc = container.querySelector('[data-hauteur-a-verifier-potentiel]')
  expect(bloc?.textContent).toContain('Hauteur à vérifier : bande de 50 m')
  expect(bloc?.textContent).not.toContain('limite séparative')
  expect(bloc?.querySelector('.f-vig')).not.toBeNull()
})

it('RETOURS-1216 — sans avertissement de hauteur : rien n’est affiché', () => {
  const { container } = render(<HauteurAVerifierPotentiel avertissements={[AP0762[1]]} />)
  expect(container.firstChild).toBeNull()
  expect(hauteursAVerifier(undefined)).toEqual([])
})
