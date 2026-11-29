// RETOUCHES-1129 (C, n° 53) — « 20 % puis 0 % partout » : une tranche absente du recensement chargé
// s'affiche « — » (jamais « 0 % ») et la structure est dite incomplète ; données complètes : inchangé.
import { expect, it } from 'vitest'
import { render } from '@testing-library/react'
import { StructureAge } from './EtudeZone'

const L = ['0–14 ans', '15–29 ans', '30–44 ans', '45–59 ans', '60–74 ans', '75 ans et +']
const base = { n_iris: 4, pop_iris: 3214, millesime: 'RP 2022', evolution_indisponible: '' }

it('tranches non renseignées : « — », jamais « 0 % », et la note le dit', () => {
  const { container } = render(<StructureAge age={{ ...base, complete: false,
    note: "Structure d'âge incomplète — 15–29 ans, … : non renseignées dans le recensement chargé.",
    tranches: L.map((label, i) => ({ label, n: i === 0 ? 643 : null, pct: i === 0 ? 20 : null })) }} />)
  const valeurs = [...container.querySelectorAll('[data-age-tranche]')].map((e) => e.lastElementChild!.textContent)
  expect(valeurs).toEqual(['20 %', '—', '—', '—', '—', '—'])
  expect(container.textContent).not.toMatch(/\b0 %/)
  expect(container.querySelector('[data-age-incomplete]')?.textContent).toContain('incomplète')
})

it('données complètes : les six pourcentages, aucune note', () => {
  const pct = [22, 17, 22, 21, 13, 5]
  const { container } = render(<StructureAge age={{ ...base, complete: true, note: null,
    tranches: L.map((label, i) => ({ label, n: 100, pct: pct[i] })) }} />)
  expect([...container.querySelectorAll('[data-age-tranche]')].map((e) => e.lastElementChild!.textContent))
    .toEqual(pct.map((p) => `${p} %`))
  expect(container.querySelector('[data-age-incomplete]')).toBeNull()
})
