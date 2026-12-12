/**
 * M125-2 — Contexte socio-économique du secteur (Filosofi 200 m au centroïde + parc social RPLS
 * de la commune). Contexte informatif, HORS scoring. Rendu seulement si au moins une source est
 * présente. CHASSE-APP-FIX-1 (pt 1) : le millésime de source n'est plus affiché au client (décision
 * Vic 18/09, réservé à l'admin) ; seules l'échelle et la provenance restent.
 */
import type { MarcheSecteur } from '../../lib/types'
import { FactRow, FactNote } from './primitives'
import { Case } from './formes'

function eur(n: number | null): string {
  return n == null ? '—' : `${Math.round(n).toLocaleString('fr-FR')} €`
}

export function MarcheSecteurBlock({ ms }: { ms: MarcheSecteur }) {
  const f = ms.filosofi_200m
  const r = ms.rpls_commune
  if (!f && !r) return null
  // FRONT-CHIFFRES-2 (F58) — part de propriétaires SERVIE ; le front ne recalcule plus
  // 100 × men_prop / men (même formule vit au back pour le scoring → source unique, pas de divergence).
  const partProp = f?.part_proprietaires_pct ?? null
  // RETOURS-20 Z1·02/Z3 — plus de card-elev : le titre devient un KICKER, chaque chiffre une
  // FactRow (valeur mono à droite, source datée dessous). Données/libellés/millésimes inchangés.
  return (
    <div data-marche-secteur>
      <Case titre={f ? "Revenus du secteur · carreau INSEE 200 m" : "Parc social"}>
        {f && <>
          <FactRow label="Niveau de vie moyen" value={eur(f.nivvie_moyen_eur)}
            src={<span className="b s">sourcé</span>} />
          {partProp != null && (
            <FactRow label="Propriétaires" value={<>{partProp} <small>%</small></>} />
          )}
          {f.taux_pauvrete_pct != null && (
            <FactRow label="Pauvreté" value={<>{f.taux_pauvrete_pct} <small>%</small></>} />
          )}
        </>}
        {r && <FactRow label="Parc social (commune entière)" value={<>{r.nb_logements.toLocaleString('fr-FR')} <small>logements</small></>} />}
        {r && <FactRow label="Année médiane de construction du parc social" value={r.construct_median ?? 'Non renseignée'} />}
      </Case>
      <FactNote>Contexte informatif. Revenus et pauvreté au carreau 200 m ; parc social à la commune. {f?.millesime} · {r?.millesime}</FactNote>
    </div>
  )
}
