/**
 * fiche/autour.tsx — RETOURS-11F4 (découpe de Fiche.tsx, section F9).
 * « Autour de cette parcelle » = LA section de contexte de voisinage (doctrine F0 « un fait, une
 * section »). Elle rassemble ce qui était éparpillé :
 *   - équipements du quotidien (UN moteur BPE+OSM dédoublonné, distance) — école/commerces/santé/bus ;
 *   - QUI VIT là : socio-éco secteur (Filosofi carreau INSEE = Sourcé, + parc social RPLS) rapatrié
 *     de Marché, et la zone atteignable (isochrone IGN) ;
 *   - PERMIS à proximité : UN tableau cliquable (rapatrié de Réseaux) + l'historique permis DE la
 *     parcelle (rapatrié de Marché) + l'activité de dépôt du secteur.
 * Auto-suffisante ; cycle-free.
 */
import type { Fiche } from '../../lib/types'
import { fmtInt, fmtDateNum } from '../../lib/format'
import { BlocIndisponible } from './BlocIndisponible'
import { MarcheSecteurBlock } from './MarcheSecteurBlock'
import { PermitsProximityBlock } from './PermitsProximityBlock'
import { DepotsBlock } from './DepotsBlock'
import { AutourZoneBlock } from './AutourZoneBlock'
import { useApp } from '../../store/useApp'
import { IC, RefDrawer, GroupLabel, FactNote } from './primitives'
// KELFONCIER-FIX-2 (Lot I) — maquette v3 : Verdict + OutilsSection (Permis commune · Fiche commune).
// FICHE-FIX-4 (Lot K) — Proximité en 3 tuiles, quartier INSEE en tuiles 2 colonnes.
import { Verdict, Repli, AllerPlusLoin, type OutilAPL, Tuiles, type Tuile } from './formes'

// FICHE-RANGEMENT-2 Lot 1 — §1 Identité : l'historique des permis DE la parcelle (fait d'identité
// du bien), extrait pour la future section.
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
    </div>
  )
}

export function AutourSection({ f, idu }: { f: Fiche; idu: string }) {
  const eq = f.proximites_equipements
  // FICHE-FIX-4 (Lot K) — Verdict utile (secteur + niveau de vie + pauvreté + commerces) + tuiles.
  const eqItems0 = (eq?.items ?? []).filter((e) => !/^bus$|transport/i.test(e.cat))
  const fmtDist = (m: number) => m >= 1000 ? `${(m / 1000).toFixed(1).replace('.', ',')} km` : `${fmtInt(m)} m`
  const commerce = eqItems0.find((e) => /commerce/i.test(e.cat))
  const filo = f.marche_secteur?.filosofi_200m
  const iris = f.iris_quartier
  const verdictCtx = [
    filo?.nivvie_moyen_eur != null ? `niveau de vie moyen ${fmtInt(filo.nivvie_moyen_eur)} € (carreau 200 m)` : null,   // FICHE-20-FIX-1 B11
    filo?.taux_pauvrete_pct != null ? `${filo.taux_pauvrete_pct} % sous le seuil de pauvreté` : null,
    commerce ? `commerces à ${fmtDist(commerce.distance_m)}` : null,
  ].filter(Boolean).join('. ') || undefined
  // FICHE-FIX-5 (Lot I) — outils alignés sur l'outil ÉTUDE DE ZONE (ouvert SUR LA PARCELLE, ses deux
  // portes) + Permis / Fiche commune.
  const zPref = { idu, commune: f.commune ?? null, zone: null }
  // RECETTE-2 (A10/D8) — chemin UNIQUE : un seul bouton « Étude de zone » (les sous-destinations
  // Chalandise/Particulier fusionnent dans l'outil).
  // FICHE-V8 point 5 — les outils de Quartier en liste « Aller plus loin » (nom + description + flèche).
  const outils: OutilAPL[] = [
    { titre: 'Étude de zone', sous: 'Population et commerces sur un rayon choisi', data: 'etude-zone',
      onClick: () => { const st = useApp.getState(); st.setEtudeZonePrefill({ ...zPref, sous_destination: '' }); st.setModule('etude-zone') } },
  ]
  if (f.commune) {
    outils.push({ titre: 'Permis de la commune', sous: `Tous les permis · ${f.commune}`, data: 'permis',
      onClick: () => { const st = useApp.getState(); st.setCommune(f.commune!); st.setCommunesFilter([f.commune!]); st.setModule('permis') } })
    outils.push({ titre: 'Fiche commune', sous: `${f.commune} en chiffres`, data: 'fiche-commune',
      onClick: () => { const st = useApp.getState(); st.setCommune(f.commune!); st.setContexteCommune(f.commune!) } })
  }
  // FICHE-ORFEVRERIE-1 (Lot D, pt 25) — valeur d'en-tête = une valeur clé de même nature que les autres
  // sections (distance d'un équipement du quotidien), plus le badge « isochrone » (une mesure, pas une valeur).
  return (
    <RefDrawer id="quartier" icon={IC.contexte} name="Quartier"
      context="Équipements, population et permis du voisinage"
      value={commerce ? `commerces ${fmtDist(commerce.distance_m)}` : undefined}>
      {/* FICHE-FIX-4 (Lot K) — Verdict utile : secteur + niveau de vie + pauvreté + commerces (servis). */}
      <Verdict ton="vert"
        reponse={f.secteur ? `Secteur ${f.secteur}` : (iris?.nom ? `Quartier ${iris.nom}` : 'Voisinage')}
        contexte={verdictCtx} />
      {/* FICHE-FIX-4 (Lot K) — Proximité en 3 tuiles (École · Commerces · Santé). Bus vit dans Réseaux. */}
      {eqItems0.length > 0 && (
        <div data-proximites-equip>
          {/* CHASSE-DONNEES-FIX-1 (Lot 7, E-74) — distance à VOL D'OISEAU (KNN), pas un temps de marche :
              300 m à vol d'oiseau peuvent faire 600+ m à pied (ravines, pentes). Le payload source dit
              « vol d'oiseau » ; on ne revendique plus « à pied ». */}
          <GroupLabel>À proximité (à vol d'oiseau)</GroupLabel>
          <Tuiles cols={eqItems0.length >= 3 ? 3 : 2}
            items={eqItems0.slice(0, 3).map((e): Tuile => ({ label: e.cat, valeur: fmtDist(e.distance_m) }))} />
        </div>
      )}

      {/* QUI VIT LÀ — socio-éco secteur (Filosofi Sourcé + parc social) rapatrié de Marché, + isochrone. */}
      {f.marche_secteur && <MarcheSecteurBlock ms={f.marche_secteur} />}

      <AutourZoneBlock idu={idu} />
      {/* FICHE-FIX-4 (Lot K) — le QUARTIER INSEE (IRIS) en tuiles 2 colonnes ; source en note. */}
      {iris && (() => {
        const t: Tuile[] = []
        if (iris.logements != null) t.push({ label: 'Logements', valeur: fmtInt(iris.logements) })
        if (iris.vacance_pct != null) t.push({ label: 'Vacance', valeur: <>{String(iris.vacance_pct).replace('.', ',')} <small>%</small></> })
        if (iris.part_bati_avant_1990_pct != null) t.push({ label: 'Bâti avant 1990', valeur: <>{String(iris.part_bati_avant_1990_pct).replace('.', ',')} <small>%</small></> })
        if (iris.taille_menages != null) t.push({ label: 'Pers./ménage', valeur: String(iris.taille_menages).replace('.', ',') })
        if (iris.part_60_plus_pct != null) t.push({ label: '60 ans et +', valeur: <>{String(iris.part_60_plus_pct).replace('.', ',')} <small>%</small></> })
        else if (iris.part_65_plus_pct != null) t.push({ label: '65 ans et +', valeur: <>{String(iris.part_65_plus_pct).replace('.', ',')} <small>%</small></> })
        if (iris.part_hlm_pct != null) t.push({ label: 'HLM', valeur: <>{String(iris.part_hlm_pct).replace('.', ',')} <small>%</small></> })
        return (
          <div data-iris-quartier>
            <Repli label={`Statistiques du quartier${iris.nom ? ` · ${iris.nom}` : ''}`}>
            {t.length > 0 && <Tuiles cols={2} items={t} />}
            <FactNote>{iris.source} — {iris.millesime}. Statistiques à l’échelle du quartier (IRIS).</FactNote>
            </Repli>
          </div>
        )
      })()}

      {/* PERMIS À PROXIMITÉ — UN tableau cliquable (rapatrié de Réseaux, F0). */}
      <PermitsProximityBlock idu={idu} />

      {/* FICHE-RANGEMENT-2 Lot 1 — l'historique permis DE la parcelle (fait d'identité) est relocalisé
          en §1 Identité (HistoriqueSiteBlock composé là) ; §9 Quartier ne garde que le voisinage. */}

      {/* Activité de dépôt du secteur (Sitadel) — rapatrié de Réseaux. */}
      {f.depots && <DepotsBlock d={f.depots} />}
      {/* KELFONCIER-FIX-2 (Lot I) — outils de section en pied (maquette v3) : Permis de la commune
          (M03, principal) + Fiche commune (contexte commune). */}
      {outils.length > 0 && <AllerPlusLoin outils={outils} />}
    </RefDrawer>
  )
}
