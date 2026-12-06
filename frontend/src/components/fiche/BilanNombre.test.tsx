import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { ChampNombre } from './BilanEcran'

it('refuse la saisie entière et accepte les nombres français', () => {
  const change = vi.fn()
  render(<ChampNombre onChange={change} />)
  const input = screen.getByRole('textbox') as HTMLInputElement
  for (const valeur of ['100abc', '12,3,4', '1 23']) {
    fireEvent.change(input, { target: { value: valeur } })
    expect(input.validity.valid).toBe(false)
    expect(change).not.toHaveBeenCalled()
  }
  fireEvent.change(input, { target: { value: '1 234,50' } })
  expect(input.validity.valid).toBe(true)
  expect(change).toHaveBeenLastCalledWith(1234.5)
  fireEvent.change(input, { target: { value: '' } })
  expect(change).toHaveBeenLastCalledWith(null)
})
