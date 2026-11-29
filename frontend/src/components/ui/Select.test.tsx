// RETOUCHES-1129 (chantier listes) — la liste déroulante LABUSE : volet de l'app (plus de liste
// système), même API que l'ancien <select>, clavier et lecteur d'écran conservés.
import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { Select } from './Select'

function Demo({ onPick }: { onPick: (v: string) => void }) {
  const [v, setV] = useState('')
  return (
    <label>Commune
      <Select data-demo value={v} onChange={(e) => { setV(e.target.value); onPick(e.target.value) }}>
        <option value="">Toute l'île</option>
        <option value="Saint-Denis">Saint-Denis</option>
        <option value="Saint-Paul">Saint-Paul</option>
        <option value="Le Port" disabled>Le Port</option>
        <option value="Salazie">Salazie</option>
      </Select>
    </label>
  )
}

describe('Select LABUSE', () => {
  it('déclencheur = combobox nommé par son <label>, valeur affichée, aucune liste système visible', () => {
    render(<Demo onPick={() => {}} />)
    const cb = screen.getByRole('combobox', { name: /Commune/ })
    expect(cb).toHaveTextContent("Toute l'île")
    expect(cb).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('listbox')).toBeNull()
  })

  it('clic : ouvre le volet de l’app (listbox/option), choisit, renvoie e.target.value, referme', () => {
    const pick = vi.fn()
    render(<Demo onPick={pick} />)
    const cb = screen.getByRole('combobox')
    fireEvent.click(cb)
    expect(cb).toHaveAttribute('aria-expanded', 'true')
    const lb = screen.getByRole('listbox')
    expect(cb).toHaveAttribute('aria-controls', lb.id)
    expect(screen.getAllByRole('option')).toHaveLength(5)
    expect(screen.getByRole('option', { name: "Toute l'île" })).toHaveAttribute('aria-selected', 'true')
    fireEvent.click(screen.getByRole('option', { name: 'Saint-Paul' }))
    expect(pick).toHaveBeenCalledWith('Saint-Paul')
    expect(screen.queryByRole('listbox')).toBeNull()
    expect(cb).toHaveTextContent('Saint-Paul')
  })

  it('clavier : ↓ ouvre, ↓ déplace (saute les options désactivées), Entrée choisit, Échap ferme', () => {
    const pick = vi.fn()
    render(<Demo onPick={pick} />)
    const cb = screen.getByRole('combobox')
    fireEvent.keyDown(cb, { key: 'ArrowDown' })
    expect(screen.getByRole('listbox')).toBeInTheDocument()
    fireEvent.keyDown(cb, { key: 'ArrowDown' })
    fireEvent.keyDown(cb, { key: 'ArrowDown' })
    fireEvent.keyDown(cb, { key: 'ArrowDown' })   // Le Port (désactivé) sauté → Salazie
    const actif = cb.getAttribute('aria-activedescendant')
    expect(document.getElementById(actif!)).toHaveTextContent('Salazie')
    fireEvent.keyDown(cb, { key: 'Enter' })
    expect(pick).toHaveBeenLastCalledWith('Salazie')
    fireEvent.keyDown(cb, { key: 'ArrowDown' })
    fireEvent.keyDown(cb, { key: 'Escape' })
    expect(screen.queryByRole('listbox')).toBeNull()
    expect(pick).toHaveBeenCalledTimes(1)
  })

  it('frappe de lettres fermé : choisit la première option qui commence par la saisie', () => {
    const pick = vi.fn()
    render(<Demo onPick={pick} />)
    fireEvent.keyDown(screen.getByRole('combobox'), { key: 's' })
    expect(pick).toHaveBeenLastCalledWith('Saint-Denis')
  })

  it('le <select> caché garde data-*, valeur et change (tests et scripts existants)', () => {
    const pick = vi.fn()
    const { container } = render(<Demo onPick={pick} />)
    const natif = container.querySelector('select[data-demo]') as HTMLSelectElement
    expect(natif).toHaveAttribute('aria-hidden', 'true')
    expect(natif.tabIndex).toBe(-1)
    fireEvent.change(natif, { target: { value: 'Salazie' } })
    expect(pick).toHaveBeenCalledWith('Salazie')
    expect(screen.getByRole('combobox')).toHaveTextContent('Salazie')
  })

  it('<optgroup> : en-tête de groupe non sélectionnable', () => {
    render(
      <Select aria-label="Activité" value="" onChange={() => {}}>
        <option value="">— toutes —</option>
        <optgroup label="Commerce"><option value="boulangerie">Boulangerie</option></optgroup>
      </Select>,
    )
    fireEvent.click(screen.getByRole('combobox', { name: 'Activité' }))
    expect(screen.getAllByRole('option')).toHaveLength(2)
    expect(screen.getByText('Commerce')).toHaveAttribute('role', 'presentation')
  })
})
