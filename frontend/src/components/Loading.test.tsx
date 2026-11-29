// CHARGEMENT-1 — VERROUS de l'indicateur unique : délai de 300 ms (pas de clignotement sur les
// actions rapides), deux variantes inline/bloc. RETOUCHES-1129 (Vic) : le dessin est l'OISEAU LABUSE
// qui bat des ailes sur place (plus les trois points), menthe par défaut.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render } from '@testing-library/react'
import { Chargement } from './Loading'

afterEach(cleanup)

describe('CHARGEMENT-1 — indicateur unique', () => {
  it('ne s\'affiche PAS avant 300 ms (action rapide = aucun clignotement)', () => {
    vi.useFakeTimers()
    try {
      const { container } = render(<Chargement variant="bloc" />)
      expect(container.querySelector('[role="status"]')).toBeNull()
      act(() => { vi.advanceTimersByTime(299) })
      expect(container.querySelector('[role="status"]')).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('s\'affiche APRÈS 300 ms : l\'oiseau menthe qui bat des ailes', () => {
    vi.useFakeTimers()
    try {
      const { container } = render(<Chargement variant="bloc" />)
      act(() => { vi.advanceTimersByTime(300) })
      const statut = container.querySelector('[role="status"]')
      expect(statut).not.toBeNull()
      expect(statut!.getAttribute('aria-busy')).toBe('true')
      expect(container.querySelectorAll('.labuse-dot').length).toBe(0)
      const oiseau = container.querySelector('[data-oiseau-chargement]')!
      expect(oiseau.getAttribute('class')).toContain('text-mint')
      // battement d'ailes : animation SMIL sur le tracé
      expect(oiseau.querySelector('animate')!.getAttribute('attributeName')).toBe('d')
    } finally {
      vi.useRealTimers()
    }
  })

  it('delai=0 affiche tout de suite (cas retour immédiat)', () => {
    const { container } = render(<Chargement variant="inline" delai={0} label="Génération…" />)
    expect(container.querySelector('[role="status"]')).not.toBeNull()
    expect(container.textContent).toContain('Génération…')
  })

  it('oiseau TOUJOURS menthe (défaut) ; accent courant (bouton plein) = couleur du texte', () => {
    const m = render(<Chargement variant="inline" delai={0} />)
    expect(m.container.querySelector('[data-oiseau-chargement]')!.getAttribute('class')).toContain('text-mint')
    cleanup()
    const c = render(<Chargement variant="inline" accent="courant" delai={0} />)
    expect(c.container.querySelector('[data-oiseau-chargement]')!.getAttribute('class')).toContain('text-current')
  })
})
