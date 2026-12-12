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
import type { Fiche, ReferencePermis } from '../../lib/types'
import { HistoriqueSiteBlock } from './HistoriqueSiteBlock'
import { PermitDrawer } from '../outils/ModulePanel'
import { FactNote } from './primitives'
import { Case } from './formes'
import { fmtDateNum } from '../../lib/format'

export function PermitsProximityBlock({ idu, scope = 'voisinage', historique }: { idu: string; scope?: 'parcelle' | 'voisinage'; historique?: Fiche['historique_site'] }) {
  const [open, setOpen] = useState<ReferencePermis | null>(null)
  // FICHE-FIX-5 (Lot I) — permis repliés après 5 (« + N »).
  const [tous, setTous] = useState(false)
  const q = useQuery({ queryKey: ['parcelle-permis', idu], queryFn: () => modParcellePermis(idu) })
  const d = q.data as Record<string, any> | undefined
  const { directs, voisins } = actesParParcelle(d)
  const items = scope === 'parcelle' ? directs : voisins
  const history = <HistoriqueSiteBlock h={historique} />
  if (q.isLoading) return <>{history}<FactNote>Lecture des autorisations…</FactNote></>
  if (q.isError) return <>{history}<FactNote>Autorisations détaillées indisponibles.</FactNote></>
  if ((!d || items.length === 0) && historique?.permis.length) return history
  if ((!d || items.length === 0) && historique?.caducite) return history
  if (!d || items.length === 0) return <>{history}<FactNote>Aucune autorisation recensée {scope === 'parcelle' ? 'sur la parcelle' : 'dans le voisinage'}.</FactNote></>
  const visibles = tous ? items : items.slice(0, 5)
  return (
    <div data-permis-proximite>
      {/* Z1·02 / Z3 — le titre encadré (card-elev) devient un KICKER avec le compte à droite ;
          plus de boîte dans la boîte. Le tableau des permis reste (mono, distances < 100 m en vert),
          la note de méthode passe en FactNote. Données identiques. */}
      <Case titre={scope === 'parcelle' ? 'Autorisations sur la parcelle' : 'Permis du voisinage'} right={
        <span className="text-[11px] text-txt-dim">
          <b style={{ color: 'var(--txt-hi)' }}>{items.length}</b> {scope === 'parcelle' ? 'sur la parcelle' : 'dans le voisinage'}
        </span>
      }>
      <FactNote>Références cadastrales Sitadel, puis autres actes géolocalisés à 200 m ou moins.</FactNote>
      <div className="mt-2 flex flex-col gap-1">
        {visibles.map((i, index) => (
          <div key={`${i.nature}-${i.permit_id}`}>
          <button key={`${i.nature}-${i.permit_id}`} onClick={() => setOpen({ id: i.permit_id, nature: i.nature })}
            className="flex w-full flex-wrap items-center gap-2 px-0 py-1.5 text-left text-[11px] border-b border-line/60 last:border-0">
            <span className="font-mono text-txt">{i['nature'] as string}</span>
            <span className="text-txt-mut">{fmtDateNum(i['date'] as string)}</span>
            {i['nb_lgt'] != null && <span className="text-txt-dim">{String(i['nb_lgt'])} lgt</span>}
            <span className="ml-auto font-mono" style={{ color: i['distance_m'] <= 100 ? 'var(--mint)' : undefined }}>
              {i.sur_parcelle ? 'Sur la parcelle' : `${i.distance_m} m`}
            </span>
          </button>
          {historique && items.findIndex(item => item.permit_id === i.permit_id) === index &&
            historique.permis.filter(pm => pm.permit_id === i.permit_id).map((pm, hIndex) => (
              <div key={hIndex} className="text-[12px] text-txt-mut pb-2">
                {pm.type_label ?? pm.type ?? 'Permis'} · {pm.permit_id}
                {pm.date_depot && <span> · déposé le {fmtDateNum(pm.date_depot)}</span>}
                {pm.date_autorisation && <span> · autorisé le {fmtDateNum(pm.date_autorisation)}</span>}
                {pm.annule ? <span className="text-st-ecartee"> · annulé</span> : pm.etat_libelle && <span> · {pm.etat_libelle}</span>}
                {pm.note_incoherence && <FactNote>{pm.note_incoherence}</FactNote>}
              </div>
            ))}
          </div>
        ))}
        {!tous && items.length > 5 && (
          <button type="button" onClick={() => setTous(true)}
            className="mt-0.5 self-start text-[11px] text-mint hover:underline">
            ◀ + {items.length - 5} autres permis
          </button>
        )}
      </div>
      </Case>
      {historique && <HistoriqueSiteBlock h={{ ...historique,
        permis: historique.permis.filter(pm => !items.some(i => i.permit_id === pm.permit_id)),
        titre: 'Compléments sur les autorisations',
      }} />}
      {historique?.honnetete && !historique.caducite && historique.permis.every(pm => items.some(i => i.permit_id === pm.permit_id)) && <FactNote>{historique.honnetete}</FactNote>}
      {historique?.source && !historique.caducite && historique.permis.every(pm => items.some(i => i.permit_id === pm.permit_id)) && <FactNote>{historique.source}</FactNote>}
      {open && <PermitDrawer permitId={open.id} nature={open.nature} onClose={() => setOpen(null)} />}
    </div>
  )
}
