import type { Fiche } from '../../lib/types'
import { fmtDateNum } from '../../lib/format'
import { BlocIndisponible } from './BlocIndisponible'
import { GroupLabel, FactNote } from './primitives'

export function HistoriqueSiteBlock({ h }: { h: Fiche['historique_site'] }) {
  if (!h) return null
  if (h.indisponible) return <div className="mt-2"><BlocIndisponible titre="Sur cette parcelle (historique)" /></div>
  if (!(h.permis.length > 0 || h.caducite)) return null
  return (
    <div data-historique-site>
      <GroupLabel>🏗️ {h.titre}</GroupLabel>
      <ul className="mt-1 list-disc pl-4 text-[11px] leading-snug text-txt-mut">
        {h.permis.map((pm, i) => {
          // DONNEES-6/7 — JAMAIS réordonner les dates : si l'autorisation précède le dépôt (incohérence
          // du producteur SDES/Dido), on montre les deux dates telles quelles et on qualifie l'écart
          // (au-delà d'1 mois = modificatif/transféré probable ; sous 1 mois = incohérence). Voir permis.ts.
          const note = pm.note_incoherence ?? null   // FRONT-CHIFFRES-2 (F32) — servie (source unique miroir)
          return (
            // KELFONCIER-FIX-1 (Lot C) — le TYPE libellé (Permis d'aménager / Déclaration préalable…) et
            // l'ÉTAT sont servis ; un permis ANNULÉ le DIT (rouge), plus jamais confondu avec une autorisation.
            // OUTIL-PERMIS-FIX-8 (LOT 1) — le dépôt vient déjà filtré par le serveur (fonction unique) :
            // s'il est absent, on NE RECOPIE PLUS l'autorisation sous « déposé » (contre-audit ASTRA-4) —
            // on dit alors seulement « autorisé … ».
            <li key={i}>{pm.type_label ?? pm.type ?? 'permis'} {pm.permit_id}{pm.date_depot ? ` — déposé ${fmtDateNum(pm.date_depot)}` : ''}{pm.date_autorisation ? `${pm.date_depot ? ',' : ' —'} autorisé ${fmtDateNum(pm.date_autorisation)}` : ''}
              {pm.annule ? <span className="font-medium text-st-ecartee"> · annulé</span>
                : pm.etat_libelle && pm.etat_libelle !== 'autorisé' && <span className="text-txt-dim"> · {pm.etat_libelle}</span>}
              {note && <span className="text-st-ecartee"> · {note}</span>}
            </li>
          )
        })}
        {h.caducite && (
          // OUTIL-PERMIS-FIX-16 (LOT 1) — la PREUVE au même endroit que le signal : numéro(s) du PC +
          // date d'autorisation + échéance estimée (dans libelle_court) ; base légale + réserve Sitadel
          // en note. « aucun commencement déclaré » (servi par pc_caducs), plus « jamais commencé ».
          <li className="text-st-ecartee">
            {h.caducite.pc_numeros?.length ? `PC ${h.caducite.pc_numeros.join(', ')} · ` : ''}
            {h.caducite.date_autorisation && h.caducite.echeance
              ? `Autorisé le ${fmtDateNum(h.caducite.date_autorisation)} · aucun commencement déclaré · échéance estimée au ${fmtDateNum(h.caducite.echeance)} · caducité probable`
              : h.caducite.libelle_court}
            {(h.caducite.base_legale || h.caducite.reserve) && (
              <span className="block text-txt-dim">{[h.caducite.base_legale, h.caducite.reserve].filter(Boolean).join(' · ')}</span>
            )}
          </li>
        )}
      </ul>
      <FactNote>{h.honnetete}</FactNote>
      {h.source && <FactNote>{h.source}</FactNote>}
    </div>
  )
}
