/**
 * M10 lot 1.2/1.3 — Permis SUR ou À PROXIMITÉ de la parcelle, cliquables.
 *
 * La PREUVE derrière le signal « permis à proximité » du faisceau de viabilisation M-VIA :
 * lit exactement `via_permits_geo` (mêmes rayons 100/200 m que le score). Chaque permis ouvre
 * sa fiche (porteur, lots, surfaces, délai d'instruction) via le tiroir partagé du radar.
 */
import { actesParParcelle } from '../../lib/permisAffichage'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { modParcellePermis } from '../../lib/api'
import type { ReferencePermis } from '../../lib/types'
import { VIOLET } from '../outils/registry'
import { PermitDrawer } from '../outils/ModulePanel'
import { FactNote } from './primitives'
import { Case } from './formes'
import { fmtDateNum } from '../../lib/format'

export function PermitsProximityBlock({ idu }: { idu: string }) {
  const [open, setOpen] = useState<ReferencePermis | null>(null)
  // FICHE-FIX-5 (Lot I) — permis repliés après 5 (« + N »).
  const [tous, setTous] = useState(false)
  const q = useQuery({ queryKey: ['parcelle-permis', idu], queryFn: () => modParcellePermis(idu) })
  const d = q.data as Record<string, any> | undefined
  const { directs, voisins, tous: items } = actesParParcelle(d)
  if (!d || items.length === 0) return null
  const visibles = tous ? items : items.slice(0, 5)
  return (
    <div data-permis-proximite>
      {/* Z1·02 / Z3 — le titre encadré (card-elev) devient un KICKER avec le compte à droite ;
          plus de boîte dans la boîte. Le tableau des permis reste (mono, distances < 100 m en vert),
          la note de méthode passe en FactNote. Données identiques. */}
      {/* FICHES-V9 (LOT D, planche Marché) — « N sur la parcelle · M à moins de 200 m » ; chaque ligne
          « date · {type lisible} · N logement(s) » avec la distance à droite ; « Voir les N autres permis ». */}
      <Case titre="Permis sur la parcelle et à proximité" right={
        <span className="text-[11px] text-txt-dim">
          <b style={{ color: VIOLET }}>{directs.length}</b> sur la parcelle · {voisins.length} à moins de 200 m
        </span>
      }>
      <FactNote>Références cadastrales Sitadel, puis autres actes géolocalisés à 200 m ou moins.</FactNote>
      <div className="mt-2 flex flex-col gap-1">
        {visibles.map((i) => {
          const nat = String(i['nature'] ?? '')
          const typeLisible = /^PC/i.test(nat) ? 'permis' : /^DP/i.test(nat) ? 'déclaration préalable'
            : /^PA/i.test(nat) ? "permis d'aménager" : /^PD/i.test(nat) ? 'permis de démolir' : nat.toLowerCase()
          const nb = i['nb_lgt'] != null ? Number(i['nb_lgt']) : null
          return (
          <button key={`${i.nature}-${i.permit_id}`} onClick={() => setOpen({ id: i.permit_id, nature: i.nature })}
            className="flex items-center gap-2 px-0 py-1.5 text-left text-[12px] border-b border-line/60 last:border-0">
            <span className="min-w-0">
              <span className="font-mono text-txt">{fmtDateNum(i['date'] as string)}</span>
              <span className="text-txt-dim"> · {typeLisible}{nb != null ? ` · ${nb} logement${nb > 1 ? 's' : ''}` : ''}</span>
            </span>
            <span className="ml-auto font-mono text-txt-dim" style={{ color: i['distance_m'] <= 100 ? VIOLET : undefined }}>
              {i.sur_parcelle ? 'sur la parcelle' : `${i.distance_m} m`}
            </span>
          </button>
          )
        })}
        {!tous && items.length > 5 && (
          <button type="button" onClick={() => setTous(true)}
            className="mt-0.5 self-start text-[12px] text-mint hover:underline">
            Voir les {items.length - 5} autres permis
          </button>
        )}
      </div>
      </Case>
      {open && <PermitDrawer permitId={open.id} nature={open.nature} onClose={() => setOpen(null)} />}
    </div>
  )
}
