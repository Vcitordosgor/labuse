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
import { fmtInt } from '../../lib/format'
import { MarcheSecteurBlock } from './MarcheSecteurBlock'
import { PermitsProximityBlock } from './PermitsProximityBlock'
import { DepotsBlock } from './DepotsBlock'
import { AutourZoneBlock } from './AutourZoneBlock'
import { useApp } from '../../store/useApp'
import { IC, RefDrawer, FactNote, Line } from './primitives'
// KELFONCIER-FIX-2 (Lot I) — maquette v3 : Verdict + OutilsSection (Permis commune · Fiche commune).
// FICHE-FIX-4 (Lot K) — Proximité en 3 tuiles, quartier INSEE en tuiles 2 colonnes.
import { Case, Ligne, Repli, AllerPlusLoin, type OutilAPL, Tuiles, type Tuile } from './formes'

// FICHE-RANGEMENT-2 Lot 1 — §1 Identité : l'historique des permis DE la parcelle (fait d'identité
// du bien), extrait pour la future section.

export function AutourSection({ f, idu }: { f: Fiche; idu: string }) {
  const eq = f.proximites_equipements
  // FICHE-FIX-4 (Lot K) — Verdict utile (secteur + niveau de vie + pauvreté + commerces) + tuiles.
  const eqItems0 = (eq?.items ?? []).filter((e) => !/^bus$|transport/i.test(e.cat))
  const fmtDist = (m: number) => m >= 1000 ? `${(m / 1000).toFixed(1).replace('.', ',')} km` : `${fmtInt(m)} m`
  const commerce = eqItems0.find((e) => /commerce/i.test(e.cat))
  const iris = f.iris_quartier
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
      <div className="fiche-section-stack">
      <Case titre="Équipements à proximité">
        {eqItems0.map((e, i) => <Ligne key={i} label={e.cat} valeur={fmtDist(e.distance_m)} />)}
        {!eqItems0.length && <FactNote>Équipements non renseignés.</FactNote>}
        <FactNote>{eq?.source ?? 'Distances à vol d’oiseau.'}</FactNote>
      </Case>
      {eqItems0.length > 0 && <Repli label="Noms des équipements">{eqItems0.map((e, i) => <Ligne key={i} label={e.cat} valeur={e.nom ?? 'Nom non renseigné'} />)}</Repli>}
      {iris && <Case titre="Population et logements"><FactNote>IRIS {iris.nom}</FactNote>
        <Ligne label="Habitants" valeur={iris.habitants == null ? 'Non renseigné' : fmtInt(iris.habitants)} />
        <Ligne label="Logements" valeur={iris.logements == null ? 'Non renseigné' : fmtInt(iris.logements)} />
        <Ligne label="Logements vacants" valeur={iris.vacance_pct == null ? 'Non renseigné' : `${iris.vacance_pct.toLocaleString('fr-FR')} %`} />
      </Case>}
      <Repli label="Statistiques par périmètre">
      {f.secteur_opportunites && <Case titre="Classement dans la section cadastrale">
        <Ligne label="Parcelles prioritaires ou à suivre" valeur={fmtInt(f.secteur_opportunites.n)} />
        <FactNote>Section {f.secteur_opportunites.section} · classement LABUSE, pas une disponibilité à la vente.</FactNote>
      </Case>}
      {/* QUI VIT LÀ — socio-éco secteur (Filosofi Sourcé + parc social) rapatrié de Marché, + isochrone. */}
      {f.marche_secteur && <MarcheSecteurBlock ms={f.marche_secteur} />}


      {/* FICHE-FIX-4 (Lot K) — le QUARTIER INSEE (IRIS) en tuiles 2 colonnes ; source en note. */}
      {iris && (() => {
        const t: Tuile[] = []
        if (iris.part_bati_avant_1990_pct != null) t.push({ label: 'Bâti avant 1990', valeur: <>{String(iris.part_bati_avant_1990_pct).replace('.', ',')} <small>%</small></> })
        if (iris.taille_menages != null) t.push({ label: 'Pers./ménage', valeur: String(iris.taille_menages).replace('.', ',') })
        if (iris.part_60_plus_pct != null) t.push({ label: '60 ans et +', valeur: <>{String(iris.part_60_plus_pct).replace('.', ',')} <small>%</small></> })
        else if (iris.part_65_plus_pct != null) t.push({ label: '65 ans et +', valeur: <>{String(iris.part_65_plus_pct).replace('.', ',')} <small>%</small></> })
        if (iris.part_hlm_pct != null) t.push({ label: 'HLM', valeur: <>{String(iris.part_hlm_pct).replace('.', ',')} <small>%</small></> })
        return (
          <div data-iris-quartier>
            <Case titre={`Quartier IRIS${iris.nom ? ` · ${iris.nom}` : ''}`}>
              <Ligne label="Ménages" valeur={iris.menages ?? 'Non renseigné'} />
              <Ligne label="Locataires" valeur={iris.part_locataires_pct == null ? 'Non renseigné' : `${iris.part_locataires_pct} %`} />
              <Ligne label="Logements vacants (nombre)" valeur={iris.vacants ?? 'Non renseigné'} />
            {t.length > 0 && <Tuiles cols={2} items={t} />}
            <FactNote>{iris.source} — {iris.millesime}. Statistiques à l’échelle du quartier (IRIS).</FactNote>
            </Case>
          </div>
        )
      })()}

      </Repli>
      <Repli label="Étudier un rayon autour de la parcelle"><AutourZoneBlock idu={idu} /></Repli>
      <Repli label="Permis et projets du voisinage">
      {f.lines.filter(l => l.onglet === 'marche' && l.layer === 'sitadel').map((l, i) => <Line key={i} line={l} hideWeight />)}
      {/* PERMIS À PROXIMITÉ — UN tableau cliquable (rapatrié de Réseaux, F0). */}
      <PermitsProximityBlock idu={idu} scope="voisinage" />

      {/* FICHE-RANGEMENT-2 Lot 1 — l'historique permis DE la parcelle (fait d'identité) est relocalisé
          en §1 Identité (HistoriqueSiteBlock composé là) ; §9 Quartier ne garde que le voisinage. */}

      {/* Activité de dépôt du secteur (Sitadel) — rapatrié de Réseaux. */}
      {f.depots && <DepotsBlock d={f.depots} />}
      </Repli>
      {/* KELFONCIER-FIX-2 (Lot I) — outils de section en pied (maquette v3) : Permis de la commune
          (M03, principal) + Fiche commune (contexte commune). */}
      {outils.length > 0 && <AllerPlusLoin outils={outils} />}
      </div>
    </RefDrawer>
  )
}
