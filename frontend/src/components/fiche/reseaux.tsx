import { LignesElectriques, ContraintesDeSection } from './risquesDeplaces'
import type { ContraintesParcelle } from '../../lib/contraintesParcelle'
/**
 * fiche/reseaux.tsx — RETOURS-11F4 (découpe de Fiche.tsx, section F8).
 * « Réseaux et accès » restructurée en QUATRE blocs courts (cible F8) :
 *   ① ACCÈS — UN verdict (moteur `acces`, source unique — plus de phrase codée en dur qui
 *      contredisait le faisceau de viabilisation) + transport public le plus proche ;
 *   ② RÉSEAUX — gestionnaires eau · assainissement · élec (contact admin, DT-DICT) ;
 *   ③ VIABILISATION — indicateur + faisceau de preuves (accordéon), + ANC ;
 *   ④ AXES ET NUISANCES — l'axe structurant le plus proche (les deux faces).
 * L'ENSOLEILLEMENT ne vit plus ici (détection PV abandonnée, SOLAIRE M2) ; les PERMIS à proximité
 * et l'activité de dépôt DÉMÉNAGENT vers « Autour » (un seul tableau, F0). Piscine/pente restent en
 * tête (caractéristiques du terrain). Auto-suffisante ; cycle-free.
 */
import { useQuery } from '@tanstack/react-query'
import { getOrthoEquipements } from '../../lib/api'
import { fmtDist as fmtDistanceM } from '../../lib/format'
import type { Fiche } from '../../lib/types'
import { BlocIndisponible } from './BlocIndisponible'
import { ViabilisationBlock, assainissementResume } from './ViabilisationBlock'
import { GestionnairesBlock } from './GestionnairesBlock'
import { IC, RefDrawer, FactNote } from './primitives'
// KELFONCIER-FIX-2 (Lot H) — maquette v3 : Verdict + CasesEtat (glance eau·élec / fibre / bus /
// assainissement), le détail (accès, gestionnaires, viabilisation…) reste rendu en dessous.
import { Repli, Lignes, Ligne, InfoI, Case } from './formes'

// RETOURS-23 — les caractéristiques du terrain (piscine / pente) vivent SOUS un kicker « Terrain »
// comme les autres faits : valeur chiffrée à droite en mono, source sous la ligne (pente en ambre
// quand terrassement lourd probable). Donnée inchangée (mêmes chiffres, même source ortho).
export function EquipementsBadges({ idu }: { idu: string }) {
  const { data: e } = useQuery({ queryKey: ['equip', idu], queryFn: () => getOrthoEquipements(idu), retry: false })
  if (!e || !e['piscine']) return null
  // FICHE-FIX-5 (Lot D) — sous-bloc « Détections » : la piscine en une Ligne « Piscine ~N m² ·
  // confiance X », la méthode (BD ORTHO) derrière le « i ». La pente vit dans la tuile d'en-tête.
  return (
    <div data-terrain><Case titre="Détections">
      <Lignes>
        <Ligne label={<>Piscine<InfoI aria="Sur la détection piscine" tip={`Détection par imagerie ortho (BD ORTHO IGN)${e['source'] ? ` · ${String(e['source'])}` : ''}.`} /></>}
          valeur={<>~{e['piscine_m2']} <small>m² · confiance {String(e['piscine_confiance']).replace('.', ',')}</small></>} />
      </Lignes>
    </Case></div>
  )
}

// FICHE-FIX-2 P1 — le badge d'en-tête ne couvre QUE ce que le score de viabilisation teste :
// eau/élec (permis proches + voie + bâti + zone PLU). L'assainissement N'ENTRE PAS dans le score
// (viabilisation.py compute_score) ; il vit à part, sourcé du zonage SIG (anc). Deux faits distincts.
// FRONT-CHIFFRES-2 (F23) — le mot + ton du badge de viabilisation sont SERVIS (viabilisation.py
// BANDE_DA) ; l'ancienne table VIAB_MOT (band→mot/ton) est retirée.

export function ReseauxSection({ f, contraintes }: { f: Fiche; idu: string; contraintes?: ContraintesParcelle }) {
  // FICHE-FIX-2 P1 — deux faits distincts dans l'en-tête :
  //   ① le badge = viabilisation EAU/ÉLEC (le score, rattaché à ce qu'il teste) ;
  //   ② le sous-titre = ASSAINISSEMENT (zonage SIG sourcé, hors score).
  // FRONT-CHIFFRES-2 (F23) — mot + ton du badge SERVIS (viabilisation.py BANDE_DA) ; le front ne
  // mappe plus band→libellé/ton en dur. Repli neutre « à confirmer » si non servi.
  const viabMot = f.viabilisation ? { mot: f.viabilisation.mot ?? 'à confirmer', ton: f.viabilisation.ton ?? 'neutre' } : null
  const assain = assainissementResume(f.anc)
  const accesLignes = f.lines.filter(l => l.layer === 'acces')
  const trans = f.proximites
  return (
    // RECETTE-2 (A7b) — « Viabilisation eau/élec … » était dans le BANDEAU (badge) ET en ligne (Verdict)
    // plus bas : on garde la LIGNE, on retire le badge du bandeau (plus de doublon). Le contexte
    // assainissement reste le résumé replié.
    <RefDrawer id="reseaux" icon={IC.viab} name="Réseaux et desserte" context="Raccordements, accès et transports">
      <div className="fiche-section-stack">
        <div className="section-reserve" data-viabilisation-statut>
          <strong>Viabilisation à confirmer</strong>
          <p>{f.viabilisation?.perimee ? 'Indicateur périmé : les indices doivent être actualisés.' : viabMot ? `Indices : ${viabMot.mot}. Le raccordement réel reste à vérifier.` : 'Données insuffisantes pour établir les raccordements.'}</p>
        </div>
        <Case titre="Réseaux"><Lignes>
          <Ligne label="Eau et électricité" valeur="Raccordement à confirmer" />
          <Ligne label="Assainissement" valeur={assain.ton === 'neutre' ? 'État de la parcelle inconnu' : `Zonage ${assain.court}`} />
          <Ligne label="Fibre" valeur={f.fibre?.etat === 'servi'
            ? (f.fibre.phrase?.courte?.replace(/FttH/i, 'Fibre') ?? `${f.fibre.ftth ? 'Immeuble raccordable' : 'Immeuble non raccordable'}${f.fibre.distance_m != null ? ` à ${f.fibre.distance_m} m` : ''}`)
            : 'Non renseignée'} />
        </Lignes><FactNote>La proximité de réseaux ou d’un immeuble raccordable ne prouve pas le raccordement de ce terrain.</FactNote></Case>
        <Case titre="Accès et transports"><Lignes>
          {accesLignes.map((l, i) => <Ligne key={i} label="Voie publique" valeur={l.detail?.match(/(?:moins de |environ |~)?[\d\u202f ]+ m\b/i)?.[0].trim() ?? 'Voir le détail de l’accès'} />)}
          {trans?.arret && <Ligne label="Arrêt de bus" title={trans.arret.nom} valeur={<>{trans.arret.nom}<small> · {fmtDistanceM(trans.arret.distance_m)}</small></>} />}
          {trans?.transport_ligne && <Ligne label="Ligne de transport" valeur={<>{trans.transport_ligne.nom ?? trans.transport_ligne.reseau ?? 'ligne'}<small> · {fmtDistanceM(trans.transport_ligne.distance_m)}</small></>} />}
          {trans?.pole && (
            <Ligne title={trans.pole.nom}
              label={<>Pôle d’échange{(trans.pole.concordance === 'osm_seul' || trans.pole.concordance === 'gtfs_seul') ? <InfoI aria="Sur le pôle" tip={trans.pole.concordance === 'osm_seul' ? 'La desserte GTFS ne confirme pas ce pôle (sources discordantes).' : 'Aucune station OSM à proximité (sources discordantes).'} /> : null}</>}
              valeur={<>{trans.pole.nom}<small> · {fmtDistanceM(trans.pole.distance_m)}</small></>} />
          )}
          {trans?.telepherique && <Ligne label="Téléphérique Papang" valeur={<>{trans.telepherique.station}<small> · {fmtDistanceM(trans.telepherique.distance_m)}</small></>} />}
          {trans?.tcsp && <Ligne label="Station de transport collectif" valeur={`${trans.tcsp.station} · ${trans.tcsp.distance_m} m`} />}
          {f.trafic_rn?.disponible && (
            <Ligne label={<>Trafic {f.trafic_rn.route}<InfoI aria="Sur le trafic" tip={f.trafic_rn.source} /></>}
              valeur={<>{f.trafic_rn.tmja?.toLocaleString('fr-FR')} <small>véh./j{f.trafic_rn.poids_lourds != null ? ` · ${f.trafic_rn.poids_lourds.toLocaleString('fr-FR')} PL` : ''}</small></>} />
          )}
        </Lignes><FactNote>Distances géographiques. L’accès effectif et le droit de passage restent à vérifier.</FactNote></Case>

        {/* FICHE-FIX-5 (Lot G) — ACCÈS (moteur `acces`) en Lignes : libellé avant « — », détail après,
            source derrière le « i ». */}
        {/* ② RÉSEAUX — gestionnaires eau · assainissement · élec (contact admin, DT-DICT). */}
        {f.gestionnaires && <Repli label="Gestionnaires à contacter"><GestionnairesBlock g={f.gestionnaires} /></Repli>}

        {/* ③ VIABILISATION — indicateur + faisceau de preuves (accordéon) + ANC. */}
        <Repli label="Indices, sources et réserves">
          {f.viabilisation && <ViabilisationBlock via={f.viabilisation} anc={f.anc} />}
          {f.anc && <FactNote>{f.anc.phrase} · {f.anc.source}</FactNote>}
          {f.fibre?.etat === 'servi' && <><FactNote>{f.fibre.phrase?.longue ?? f.fibre.phrase?.courte} · ARCEP · {f.fibre.millesime}</FactNote><FactNote>{f.fibre.adresse} · {(f.fibre.operateurs ?? []).join(', ')}</FactNote></>}
        {(accesLignes.length > 0 || trans?.indisponible) && (
          <div data-bloc-acces><Case titre="Accès"><FactNote>La proximité d’une voie ne garantit ni l’accès effectif ni un droit de passage.</FactNote>
            {accesLignes.length > 0 && (
              <Lignes>
                {accesLignes.map((l, i) => {
                  const det = (l.detail || '') as string
                  const dash = det.indexOf('—')
                  const src = l.source ? String(l.source) : ''
                  return (
                    /* FICHE-ORFEVRERIE-1 (reprise, pt 21/23) — valeur-longue (plus de paragraphe gris ni d'ellipse). */
                    <Ligne long key={i} title={det}
                      label={<>{dash >= 0 ? det.slice(0, dash).trim() : 'Accès voirie'}{src ? <InfoI aria="Source de l'accès" tip={src} /> : null}</>}
                      valeur={dash >= 0 ? det.slice(dash + 1).trim() : det} />
                  )
                })}
              </Lignes>
            )}
            {trans?.indisponible && <div className="mt-1"><BlocIndisponible titre="Proximités (transport)" /></div>}
          </Case></div>
        )}

          <LignesElectriques f={f} />
          <ContraintesDeSection contraintes={contraintes} section="reseaux" />
        </Repli>

        {/* FICHE-FIX-4 (Lot H) — axe structurant + raccordement électrique en Lignes (source en « i »). */}
        {(f.proximites?.axe || f.proximites?.poste_transformation) && (
          <Repli label="Électricité et axes"><Case titre="Proximités cartographiées"><Lignes>
            {f.proximites?.axe && (
              <Ligne title={f.proximites.axe.libelle}
                label={<>Axe structurant<InfoI aria="Sur l'axe" tip={`${f.proximites.axe.libelle}. ${f.proximites.axe.source}`} /></>}
                valeur={f.proximites.axe.libelle.split(' — ')[0]} />
            )}
            {f.proximites?.poste_transformation && (
              <Ligne title={f.proximites.poste_transformation.libelle}
                label={<>Poste électrique à proximité<InfoI aria="Sur le raccordement" tip={f.proximites.poste_transformation.source} /></>}
                valeur={f.proximites.poste_transformation.libelle} />
            )}
          </Lignes></Case></Repli>
        )}
      </div>
    </RefDrawer>
  )
}
