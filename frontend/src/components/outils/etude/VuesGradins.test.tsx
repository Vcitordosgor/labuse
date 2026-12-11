import { fireEvent, render, screen } from '@testing-library/react'
import type { Feature, FeatureCollection } from 'geojson'
import { describe, expect, it, vi } from 'vitest'
import type { EtudeVariante } from '../../../lib/api'
import { VuesGradins } from './VuesGradins'

vi.mock('../PlanMasseSvg', () => ({
  PlanMasseSvg: ({ fc, svg }: { fc?: FeatureCollection; svg?: string }) =>
    <output aria-label="Dessin">{svg ?? fc?.features.map(f => f.id).join(',')}</output>,
}))
vi.mock('./Maquette3DVue', () => ({
  Maquette3D: ({ geojson, axeCoupe }: { geojson: FeatureCollection; axeCoupe: string }) =>
    <output aria-label="Volumes">{axeCoupe} {geojson.features.map(f => f.id).join(',')}</output>,
}))

function objet(id: string, kind: string, ref?: string, niveau = 0): Feature {
  return { type: 'Feature', id, properties: { kind, ref, niveau, z_relatif_m: niveau * 3, type_logement: 'T2' },
    geometry: { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] } }
}
const contexte: FeatureCollection = { type: 'FeatureCollection', features: [
  objet('terrain', 'assiette'), objet('parking-initial', 'place_ss'), objet('logement-initial', 'module', 'B'),
] }
const p = { min_m: 12, max_m: 13, rdc_m: 12, egout_aval_m: 6 }
const g: NonNullable<EtudeVariante['gradins']> = {
  logements: 3, par_type: { T2: 3 }, egout_aval_m: 6, plafond_m: 9, depassement_initial_m: 1,
  coupe_svg: 'coupe archivée', plateformes: { 'B.1': p, 'B.2': { ...p, rdc_m: 15 } },
  modele: { hauteur_etage_m: 3, niveau_zero_estime_m: 12, profil_m: [], profil_complet: false,
    objets: [objet('A', 'module', 'B.1', 0), objet('B', 'module', 'B.1', 1), objet('C', 'module', 'B.2', 0)] },
}

describe('Lecture du modèle en gradins', () => {
  it('réunit les planchers à la même altitude et isole les volumes de l’esquisse', () => {
    render(<VuesGradins gradins={g} contexte={contexte} />)
    fireEvent.click(screen.getByRole('button', { name: 'Plan par altitude' }))
    const select = screen.getByRole('combobox', { name: 'Altitude du plancher' })
    expect(screen.getByLabelText('Dessin')).toHaveTextContent(/^terrain,A$/)
    fireEvent.change(select, { target: { value: '15' } })
    expect(screen.getByLabelText('Dessin')).toHaveTextContent(/^terrain,B,C$/)
    fireEvent.click(screen.getByRole('button', { name: 'Maquette en gradins' }))
    expect(screen.getByLabelText('Volumes')).toHaveTextContent(/^B–B′ terrain,A,B,C$/)
  })

  it('rouvre une ancienne coupe dont le modèle est absent', () => {
    render(<VuesGradins gradins={{ ...g, modele: undefined }} contexte={contexte} />)
    expect(screen.getByLabelText('Dessin')).toHaveTextContent('coupe archivée')
    expect(screen.queryByRole('button', { name: 'Maquette en gradins' })).toBeNull()
  })
})
