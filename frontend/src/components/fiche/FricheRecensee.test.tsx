import { render, screen, cleanup } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import type { Fiche } from '../../lib/types'
import { FricheRecensee } from './risquesDeplaces'
afterEach(cleanup)
it('montre les trois descendantes et distingue le point de l’emprise', () => {
 const ids=['97415000BP0978','97415000BP0979','97415000BP0980']
 const f={cartofriches:{disponible:true,source:'Cerema',millesime:'2026',friches:[{
  nom:'Site',statut:'friche avec projet',type:null,etat:'dégradé',surface_m2:45148,rattachement:'filiation_confirmee',
  references_cadastrales:['97415000BP0235'],point_sur_parcelles:[ids[1]],source_filiation:'DGFiP',
  filiation:ids.map(idu=>({idu,ancienne_idu:'97415000BP0235',etapes:[{mere:'97415000BP0235',fille:idu,date:'2026-02-16',document:'0015310',nature:'document d’arpentage numérique'}]}))
 }]}} as Fiche
 render(<FricheRecensee f={f}/> )
 for(const id of ids)expect(screen.getByRole('link',{name:id.slice(8)}).getAttribute('href')).toBe(`#idu=${id}`)
 expect(screen.getByText('Filiation cadastrale confirmée')).toBeTruthy()
 expect(screen.getByText('Point Cartofriches situé sur BP0979.')).toBeTruthy()
 expect(screen.getByText(/Ce point ne limite pas la friche/)).toBeTruthy()
 expect(screen.getByText(/16\/02\/2026/)).toBeTruthy()
 expect(screen.queryByText(/rattachement cadastral à confirmer/)).toBeNull()
})
