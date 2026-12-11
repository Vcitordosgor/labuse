/**
 * fiche/autour.tsx — fiche parcelle v9, section « Quartier » (planche Quartier).
 * Le CONTEXTE de voisinage, sans aucun calcul déclenché par la fiche. Doctrine F0 : un fait, une
 * seule place ; aucun bandeau vert de résumé en tête ; valeurs servies seulement.
 *
 * Plan de section (planche) :
 *   B1  À proximité · à vol d'oiseau — 3 cartes (distance + Santé / Commerces / École).
 *   B2  Autour de la parcelle · carreau de 200 m — 3 cartes (niveau de vie, propriétaires, pauvreté).
 *   B3  Parc social de la commune — N logements.
 *   B4  Repli « Statistiques du quartier · {nom} » (IRIS).
 *   B5  Aller plus loin ×2 — Étude de zone / Fiche commune.
 *   Source : Insee — Filosofi, équipements (BPE).
 *
 * CRITIQUE : le bloc « dans un rayon de X km » (AutourZoneBlock, appel etudeZone par rayon) est
 * RETIRÉ — la fiche ne déclenche plus ce calcul. Seul le lien « Aller plus loin → Étude de zone »
 * subsiste. Les PERMIS ont déménagé vers « Marché ».
 */
import type { Fiche } from '../../lib/types'
import { fmtInt } from '../../lib/format'
import { useApp } from '../../store/useApp'
import { IC, RefDrawer, GroupLabel, FactNote } from './primitives'
import { Repli, AllerPlusLoin, type OutilAPL, Tuiles, type Tuile, Ligne, Lignes } from './formes'

// §1 Identité : l'historique des permis DE la parcelle (fait d'identité du bien), composé là.
import { BlocIndisponible } from './BlocIndisponible'
import { fmtDateNum } from '../../lib/format'

export function HistoriqueSiteBlock({ f }: { f: Fiche }) {
  const h = f.historique_site
  if (!h) return null
  if (h.indisponible) return <div className="mt-2"><BlocIndisponible titre="Sur cette parcelle (historique)" /></div>
  if (!(h.permis.length > 0 || h.caducite)) return null
  return (
    <div data-historique-site>
      <GroupLabel>🏗️ {h.titre}</GroupLabel>
      <ul className="mt-1 list-disc pl-4 text-[11px] leading-snug text-txt-mut">
        {h.permis.slice(0, 6).map((pm, i) => {
          const note = pm.note_incoherence ?? null
          return (
            <li key={i}>{pm.type_label ?? pm.type ?? 'permis'} {pm.permit_id}{pm.date_depot ? ` — déposé ${fmtDateNum(pm.date_depot)}` : ''}{pm.date_autorisation ? `${pm.date_depot ? ',' : ' —'} autorisé ${fmtDateNum(pm.date_autorisation)}` : ''}
              {pm.annule ? <span className="font-medium text-st-ecartee"> · annulé</span>
                : pm.etat_libelle && pm.etat_libelle !== 'autorisé' && <span className="text-txt-dim"> · {pm.etat_libelle}</span>}
              {note && <span className="text-st-ecartee"> · {note}</span>}
            </li>
          )
        })}
        {h.caducite && (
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
    </div>
  )
}

export function AutourSection({ f, idu }: { f: Fiche; idu: string }) {
  const eq = f.proximites_equipements
  // Bus vit dans Réseaux ; ici les équipements du quotidien, les plus proches d'abord (planche).
  const eqItems0 = (eq?.items ?? [])
    .filter((e) => !/^bus$|transport/i.test(e.cat))
    .slice()
    .sort((a, b) => a.distance_m - b.distance_m)
  const fmtDist = (m: number) => m >= 1000 ? `${(m / 1000).toFixed(1).replace('.', ',')} km` : `${fmtInt(m)} m`
  const filo = f.marche_secteur?.filosofi_200m
  const rpls = f.marche_secteur?.rpls_commune
  const iris = f.iris_quartier

  // B5 — Aller plus loin : Étude de zone (LIEN SEUL, aucun calcul déclenché ici) + Fiche commune.
  const zPref = { idu, commune: f.commune ?? null, zone: null }
  const outils: OutilAPL[] = [
    { titre: 'Étude de zone', sous: 'Population et commerces sur un rayon choisi', data: 'etude-zone',
      onClick: () => { const st = useApp.getState(); st.setEtudeZonePrefill({ ...zPref, sous_destination: '' }); st.setModule('etude-zone') } },
  ]
  if (f.commune) {
    outils.push({ titre: 'Fiche commune', sous: `${f.commune} en chiffres`, data: 'fiche-commune',
      onClick: () => { const st = useApp.getState(); st.setCommune(f.commune!); st.setContexteCommune(f.commune!) } })
  }

  // sous-titre de section : le secteur (ou le quartier IRIS), une ligne courte.
  const sousTitre = f.secteur ? `secteur ${f.secteur}` : (iris?.nom ? `quartier ${iris.nom}` : undefined)

  return (
    <RefDrawer id="quartier" icon={IC.contexte} name="Quartier" context={sousTitre}>
      {/* B1 — À PROXIMITÉ · à vol d'oiseau : 3 cartes (distance + libellé de l'équipement). */}
      {eqItems0.length > 0 && (
        <div data-proximites-equip>
          {/* distance à VOL D'OISEAU (KNN), pas un temps de marche : 300 m à vol d'oiseau peuvent
              faire 600+ m à pied (ravines, pentes). On ne revendique pas « à pied ». */}
          <GroupLabel>À proximité · à vol d’oiseau</GroupLabel>
          <Tuiles cols={eqItems0.length >= 3 ? 3 : 2}
            items={eqItems0.slice(0, 3).map((e): Tuile => ({ label: e.cat, valeur: fmtDist(e.distance_m) }))} />
        </div>
      )}

      {/* B2 — AUTOUR DE LA PARCELLE · carreau de 200 m : niveau de vie, propriétaires, pauvreté. */}
      {filo && (() => {
        const t: Tuile[] = []
        if (filo.nivvie_moyen_eur != null) t.push({ label: 'Niveau de vie moyen', valeur: <>{fmtInt(Number(filo.nivvie_moyen_eur))} <small>€</small></> })
        if (filo.part_proprietaires_pct != null) t.push({ label: 'Propriétaires', valeur: <>{filo.part_proprietaires_pct} <small>%</small></> })
        if (filo.taux_pauvrete_pct != null) t.push({ label: 'Sous le seuil de pauvreté', valeur: <>{filo.taux_pauvrete_pct} <small>%</small></> })
        if (t.length === 0) return null
        return (
          <div data-carreau-200>
            <GroupLabel>Autour de la parcelle · carreau de 200 m</GroupLabel>
            <Tuiles cols={t.length >= 3 ? 3 : 2} items={t} />
          </div>
        )
      })()}

      {/* B3 — PARC SOCIAL DE LA COMMUNE : N logements. */}
      {rpls?.nb_logements != null && (
        <Lignes>
          <Ligne label="Parc social de la commune" valeur={<>{rpls.nb_logements.toLocaleString('fr-FR')} <small>logements</small></>} />
        </Lignes>
      )}

      {/* B4 — repli « Statistiques du quartier · {nom} » (IRIS). */}
      {iris && (() => {
        const t: Tuile[] = []
        if (iris.logements != null) t.push({ label: 'Logements', valeur: fmtInt(iris.logements) })
        if (iris.vacance_pct != null) t.push({ label: 'Vacance', valeur: <>{String(iris.vacance_pct).replace('.', ',')} <small>%</small></> })
        if (iris.part_bati_avant_1990_pct != null) t.push({ label: 'Bâti avant 1990', valeur: <>{String(iris.part_bati_avant_1990_pct).replace('.', ',')} <small>%</small></> })
        if (iris.taille_menages != null) t.push({ label: 'Pers./ménage', valeur: String(iris.taille_menages).replace('.', ',') })
        if (iris.part_60_plus_pct != null) t.push({ label: '60 ans et +', valeur: <>{String(iris.part_60_plus_pct).replace('.', ',')} <small>%</small></> })
        else if (iris.part_65_plus_pct != null) t.push({ label: '65 ans et +', valeur: <>{String(iris.part_65_plus_pct).replace('.', ',')} <small>%</small></> })
        if (iris.part_hlm_pct != null) t.push({ label: 'HLM', valeur: <>{String(iris.part_hlm_pct).replace('.', ',')} <small>%</small></> })
        if (t.length === 0) return null
        return (
          <div data-iris-quartier>
            <Repli label={`Statistiques du quartier${iris.nom ? ` · ${iris.nom}` : ''}`}>
              <Tuiles cols={2} items={t} />
              <FactNote>{iris.source} — {iris.millesime}. Statistiques à l’échelle du quartier (IRIS).</FactNote>
            </Repli>
          </div>
        )
      })()}

      {/* B5 — ALLER PLUS LOIN ×2 (Étude de zone en LIEN SEUL ; aucun calcul par rayon n'est déclenché). */}
      {outils.length > 0 && <AllerPlusLoin outils={outils} />}

      {/* Source — une seule ligne discrète. */}
      <FactNote>Sources : Insee — Filosofi · équipements (base permanente des équipements, BPE).</FactNote>
    </RefDrawer>
  )
}
