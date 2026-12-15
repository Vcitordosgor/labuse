import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { defauts, Enveloppe, Reglages, valide } from './Enveloppe'

it('modifie une hypothèse sans altérer les valeurs initiales', () => {
  const changer = vi.fn()
  render(<Reglages valeur={defauts} changer={changer}/>)
  fireEvent.change(screen.getByLabelText('Emprise prudente (%)'), {target:{value:'45'}})
  expect(changer).toHaveBeenCalledWith({...defauts, prudent:45})
  expect(valide({...defauts, prudent:86})).toBe(false)
  expect(valide({...defauts, surface:NaN})).toBe(false)
  expect(defauts.prudent).toBe(60)
})

it('annonce les deux écarts et distingue une donnée absente', () => {
  const prudent = { logements:10, limite:'hauteur', niveaux:2, comble_pct:0, utilisable_m2:500,
    bati_m2:300, plancher_m2:600, habitable_m2:480, places:10, ouvrage:10, rdc:0, surface:0, niveaux_parking:1 }
  const e = { prudent, haut:{...prudent,logements:15}, hypotheses:defauts, source:'PLU', surfaces:'catalogue',
    moyenne_m2:48, sol_reserve_m2:140, etage_m:2.8, note:'à confirmer' }
  const {rerender}=render(<Enveloppe estimation={e} plan={8}/>)
  expect(screen.getByText(/architecte peut loger davantage/)).toBeTruthy()
  rerender(<Enveloppe estimation={e} plan={16}/>)
  expect(screen.getByRole('alert').textContent).toContain('Incohérence')
  rerender(<Enveloppe estimation={{motif:'Relief indisponible'}} />)
  expect(screen.queryByText(/à 15 logements/)).toBeNull()
})
