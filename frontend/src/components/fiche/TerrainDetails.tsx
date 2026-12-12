import type { Fiche } from '../../lib/types'
import type { Exposition } from '../../lib/api'
import { fmtInt, fmtDec } from '../../lib/format'
import { Case, Ligne, Repli, Tuiles } from './formes'
import { FactNote, Line } from './primitives'
import { ProfilAltimetrique } from './ProfilAltimetrique'
import { FricheRecensee, ControlesDeplaces } from './risquesDeplaces'
import { couchesTerrain } from './repartition'

export function TerrainDetails({ f, idu, exposition, chargement }: { f: Fiche; idu: string; exposition?: Exposition; chargement?: boolean }) {
  const b = f.le_bien
  const cos = b?.cosia_couverture
  const pente = f.terrain?.pente_moy_deg
  const parts = [cos?.part_vegetalisee_boisee_pct, cos?.part_impermeabilisee_pct, cos?.part_sol_nu_pct]
  const pct = (n: number | null | undefined) => n == null ? 'Non renseigné' : `${n.toLocaleString('fr-FR')} %`
  const surf = (n: number | null | undefined) => n == null ? 'Non renseignée' : `${fmtInt(n)} m²`
  return <div className="fiche-section-stack">
    <Tuiles items={[
      { label: 'Pente moyenne', valeur: pente == null ? 'Non renseignée' : `${fmtDec(pente)}°`, sous: pente == null ? undefined : `≈ ${Math.round(Math.tan(pente * Math.PI / 180) * 100)} %` },
      { label: 'Exposition du versant', valeur: exposition?.orientation ? <span className="terrain-direction">{exposition.orientation}</span> : <span className="terrain-absent">{chargement ? 'En cours…' : 'Non renseignée'}</span> },
    ]} />
    <Case titre="Surfaces">
      <Ligne label="Contenance cadastrale" valeur={surf(f.contenance_m2)} />
      <Ligne label="Surface mesurée sur plan" valeur={surf(f.surface_dessin_m2)} />
      <Ligne label="Sol libre de bâti" valeur={surf(b?.surface_libre_m2)} />
      <FactNote>Le sol libre ne correspond pas à la surface constructible.</FactNote>
    </Case>
    <Case titre="Couverture de la parcelle">
      <Ligne label="Végétalisée ou boisée" valeur={pct(parts[0])} />
      <Ligne label="Imperméabilisée" valeur={pct(parts[1])} />
      <Ligne label="Sol nu" valeur={pct(parts[2])} />
      {parts.every(n => n != null) && Math.abs(parts.reduce<number>((s, n) => s + (n ?? 0), 0) - 100) > 0.2 && <FactNote>Les catégories transmises ne couvrent pas exactement 100 % de la parcelle.</FactNote>}
      {cos?.mesure_saturee && <p className="section-reserve">Mesure saturée : couverture à vérifier.</p>}
    </Case>
    <Repli label="Relief, occupation et contrôles">
      <Ligne label="Pente maximale" valeur={f.terrain?.pente_max_deg == null ? 'Non renseignée' : `${fmtDec(f.terrain.pente_max_deg)}°`} />
      {f.terrain?.pente_bande && <Ligne label="Classe de pente" valeur={f.terrain.pente_bande} />}
      {f.terrain?.flag_terrassement_lourd && <p className="section-reserve">Terrassement lourd : signal à étudier.</p>}
      {exposition?.aspect_deg != null && <Ligne label="Azimut du versant" valeur={`${fmtDec(exposition.aspect_deg)}° · 0° = Nord`} />}
      <Ligne label="Artificialisation de l’îlot" valeur={pct(b?.ocsge?.part_artif_pct)} />
      <FactNote>Artificialisation (OCS GE, îlot) et imperméabilisation (CoSIA, parcelle) sont deux indicateurs différents.</FactNote>
      <FricheRecensee f={f} />
      <ControlesDeplaces f={f} section="terrain" />
      {f.lines.filter(l => l.onglet === 'regles' && couchesTerrain.has(l.layer)).map((l, i) => <Line key={i} line={l} hideWeight />)}
    </Repli>
    <Repli label="Profil altimétrique"><ProfilAltimetrique idu={idu} /></Repli>
    <Repli label="Sources et méthode">
      <FactNote>Cadastre : contenance administrative. Plan : mesure géométrique. Ces données ne constituent pas un bornage.</FactNote>
      <FactNote>RGE ALTI (IGN) : pente sur l’emprise ; exposition du versant autour du centroïde.</FactNote>
      {b?.ocsge && <FactNote>{b.ocsge.source} · {b.ocsge.millesime}</FactNote>}
      {cos && <FactNote>{cos.source} · {cos.millesime}</FactNote>}
    </Repli>
  </div>
}
