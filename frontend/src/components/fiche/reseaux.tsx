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
import { IC, RefDrawer } from './primitives'
// KELFONCIER-FIX-2 (Lot H) — maquette v3 : Verdict + CasesEtat (glance eau·élec / fibre / bus /
// assainissement), le détail (accès, gestionnaires, viabilisation…) reste rendu en dessous.
import { Verdict, CasesEtat, type CaseEtat, Lignes, Ligne, InfoI, Case } from './formes'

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

export function ReseauxSection({ f }: { f: Fiche; idu: string }) {
  // FICHE-FIX-2 P1 — deux faits distincts dans l'en-tête :
  //   ① le badge = viabilisation EAU/ÉLEC (le score, rattaché à ce qu'il teste) ;
  //   ② le sous-titre = ASSAINISSEMENT (zonage SIG sourcé, hors score).
  // FRONT-CHIFFRES-2 (F23) — mot + ton du badge SERVIS (viabilisation.py BANDE_DA) ; le front ne
  // mappe plus band→libellé/ton en dur. Repli neutre « à confirmer » si non servi.
  const viabMot = f.viabilisation ? { mot: f.viabilisation.mot ?? 'à confirmer', ton: f.viabilisation.ton ?? 'neutre' } : null
  const raccordementConfirme = viabMot?.ton === 'vert' && viabMot.mot !== 'à confirmer'
  const assain = assainissementResume(f.anc)
  // FICHE-ORFEVRERIE-1 (Lot B pt 13 + Lot D pt 25) — l'assainissement vit à DEUX endroits voulus : la
  // VALEUR d'en-tête (valeur clé, comme les autres sections) et la « case » Réseaux (CasesEtat). On
  // RETIRE les doublons : le sous-titre « Assainissement : collectif » et le contexte du Verdict.
  const assainAvailable = !!(f.gestionnaires || f.viabilisation || f.anc)
  const viabContext = viabMot ? `viabilisation ${viabMot.mot}` : null
  // ① ACCÈS — le VERDICT vient du moteur `acces` (source unique). Plus de phrase codée en dur.
  const accesLignes = f.lines.filter((l) => l.layer === 'acces')
  const trans = f.proximites
  // KELFONCIER-FIX-2 (Lot H) — glance CasesEtat, dérivé de faits DÉJÀ servis (aucun calcul de score).
  const cases: CaseEtat[] = []
  if (viabMot) cases.push({ etat: raccordementConfirme ? 'ok' : 'q', label: 'Eau/élec', valeur: viabMot.mot })
  if (assain.ton !== 'neutre') cases.push({ etat: assain.ton === 'vert' ? 'ok' : 'q', label: 'Assainissement', valeur: assain.court })
  if (f.fibre?.etat === 'servi') cases.push({ etat: f.fibre.ftth ? 'ok' : 'ko', label: 'Fibre',
    valeur: f.fibre.ftth ? 'Fibre jusqu’au bâtiment' : (f.fibre.distance_m != null ? `${f.fibre.distance_m} m` : 'Sans fibre jusqu’au bâtiment') })
  if (accesLignes[0]?.detail) cases.push({ etat: accesLignes[0].result === 'PASS' ? 'ok' : 'q', label: 'Voie publique', valeur: accesLignes[0].detail.match(/(?:moins de |environ |~)?[\d\u202f ]+ m\b/i)?.[0].trim() ?? accesLignes[0].detail.split(' — ')[0] })
  // RECETTE-PROD-1 (A1) — « une seule vérité » : l'assainissement ne s'affiche en case que s'il porte
  // un verdict réel (collectif / non collectif, ton ≠ neutre). Le cas « non renseigné » (anc INSEE
  // secteur indicatif) contredisait le détail servi (gestionnaire DSP confirmé) → on ne l'affiche plus
  // ici ; la vérité du gestionnaire reste dans le détail déplié (GestionnairesBlock).
  return (
    // RECETTE-2 (A7b) — « Viabilisation eau/élec … » était dans le BANDEAU (badge) ET en ligne (Verdict)
    // plus bas : on garde la LIGNE, on retire le badge du bandeau (plus de doublon). Le contexte
    // assainissement reste le résumé replié.
    <RefDrawer id="reseaux" icon={IC.viab} name="Réseaux et desserte" context={viabContext}
      value={assainAvailable && assain.ton !== 'neutre' ? `assainissement ${assain.court}` : undefined}>
      <div className="flex flex-col gap-3">
        {/* KELFONCIER-FIX-2 (Lot H) — Verdict (viabilisation servie) + CasesEtat en glance. Le détail
            (accès, transport, gestionnaires, viabilisation, axes…) reste rendu en dessous, inchangé. */}
        <Verdict ton={raccordementConfirme ? 'vert' : 'ambre'}
          reponse={viabMot ? `Viabilisation eau/élec ${viabMot.mot}` : (f.gestionnaires ? 'Réseaux renseignés' : 'Réseaux non renseignés')} />
        {cases.length > 0 && <CasesEtat cases={cases} />}
        {/* FICHE-RANGEMENT-2 Lot 1 — les caractéristiques du terrain (piscine, EquipementsBadges) sont
            relocalisées en §2 Terrain ; §6 Réseaux et desserte ne porte plus que réseaux/accès/desserte. */}

        {/* FICHE-FIX-4 (Lot H) — toute la desserte en Lignes : fibre, arrêt/ligne/pôle, TCSP, trafic.
            Les paragraphes (détail Arcep, discordance de pôle, plafond L151-36, sources) passent
            derrière le « i ». Aucune donnée retirée. */}
        <Case titre="Transports et desserte"><Lignes>
          {f.fibre?.etat === 'servi' && (
            <Ligne ton={f.fibre.etat === 'servi' ? (f.fibre.ftth ? undefined : 'gris') : 'gris'}
              label={<>Fibre (Arcep)<InfoI aria="Sur la fibre" tip={`${f.fibre.etat === 'servi' ? `Immeuble Arcep le plus proche à ~${f.fibre.distance_m} m.${f.fibre.operateurs?.length ? ` Opérateurs : ${f.fibre.operateurs.join(', ')}.` : ''}` : (f.fibre.detail ?? '')} Arcep, Ma connexion internet.`} /></>}
              valeur={f.fibre.etat === 'servi'
                ? f.fibre.phrase ? <>{f.fibre.phrase.courte.replace(/FttH/ig, 'Fibre jusqu’au bâtiment')}</> : <>{f.fibre.ftth ? 'Fibre jusqu’au bâtiment' : 'Bâtiment non raccordé'}{f.fibre.distance_m != null ? <small> · {f.fibre.distance_m === 0 ? 'sur la parcelle' : `${f.fibre.distance_m} m`}</small> : null}{f.fibre.ftth && f.fibre.operateurs?.length ? <small> · {f.fibre.operateurs.length} opérateur{f.fibre.operateurs.length > 1 ? 's' : ''}</small> : null}</>
                : 'non renseignée'} />
          )}
          {trans?.arret && <Ligne label="Arrêt de bus" title={trans.arret.nom} valeur={<>{trans.arret.nom}<small> · {fmtDistanceM(trans.arret.distance_m)}</small></>} />}
          {trans?.transport_ligne && <Ligne label="Ligne de transport" valeur={<>{trans.transport_ligne.reseau ?? 'ligne'}<small> · {fmtDistanceM(trans.transport_ligne.distance_m)}</small></>} />}
          {trans?.pole && (
            <Ligne title={trans.pole.nom}
              label={<>Pôle d’échange{(trans.pole.concordance === 'osm_seul' || trans.pole.concordance === 'gtfs_seul') ? <InfoI aria="Sur le pôle" tip={trans.pole.concordance === 'osm_seul' ? 'La desserte GTFS ne confirme pas ce pôle (sources discordantes).' : 'Aucune station OSM à proximité (sources discordantes).'} /> : null}</>}
              valeur={<>{trans.pole.nom}<small> · {fmtDistanceM(trans.pole.distance_m)}</small></>} />
          )}
          {trans?.telepherique && <Ligne label="Téléphérique Papang" valeur={<>{trans.telepherique.station}<small> · {fmtDistanceM(trans.telepherique.distance_m)}</small></>} />}
          {trans?.tcsp && (
            <Ligne ton={trans.tcsp.sous_800m ? 'vert' : undefined} title={trans.tcsp.station}
              label={<>Stationnement allégé (TCSP)<InfoI aria="Sur le TCSP" tip={`${trans.tcsp.libelle} ${trans.tcsp.source}`} /></>}
              valeur={<>{trans.tcsp.sous_800m ? 'rayon 800 m' : 'hors rayon'}<small> · {trans.tcsp.distance_m} m</small></>} />
          )}
          {f.trafic_rn?.disponible && (
            <Ligne label={<>Trafic {f.trafic_rn.route}<InfoI aria="Sur le trafic" tip={f.trafic_rn.source} /></>}
              valeur={<>{f.trafic_rn.tmja?.toLocaleString('fr-FR')} <small>véh./j{f.trafic_rn.poids_lourds != null ? ` · ${f.trafic_rn.poids_lourds.toLocaleString('fr-FR')} PL` : ''}</small></>} />
          )}
        </Lignes></Case>

        {/* FICHE-FIX-5 (Lot G) — ACCÈS (moteur `acces`) en Lignes : libellé avant « — », détail après,
            source derrière le « i ». */}
        {(accesLignes.length > 0 || trans?.indisponible) && (
          <div data-bloc-acces><Case titre="Accès">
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

        {/* ② RÉSEAUX — gestionnaires eau · assainissement · élec (contact admin, DT-DICT). */}
        {f.gestionnaires && <GestionnairesBlock g={f.gestionnaires} />}

        {/* ③ VIABILISATION — indicateur + faisceau de preuves (accordéon) + ANC. */}
        {f.viabilisation && <ViabilisationBlock via={f.viabilisation} anc={f.anc} />}

        {/* FICHE-FIX-4 (Lot H) — axe structurant + raccordement électrique en Lignes (source en « i »). */}
        {(f.proximites?.axe || f.proximites?.poste_transformation) && (
          <Case titre="Électricité et axes"><Lignes>
            {f.proximites?.axe && (
              <Ligne title={f.proximites.axe.libelle}
                label={<>Axe structurant<InfoI aria="Sur l'axe" tip={`${f.proximites.axe.libelle}. ${f.proximites.axe.source}`} /></>}
                valeur={f.proximites.axe.libelle.split(' — ')[0]} />
            )}
            {f.proximites?.poste_transformation && (
              <Ligne title={f.proximites.poste_transformation.libelle}
                label={<>Raccordement élec.<InfoI aria="Sur le raccordement" tip={f.proximites.poste_transformation.source} /></>}
                valeur={f.proximites.poste_transformation.libelle} />
            )}
          </Lignes></Case>
        )}
      </div>
    </RefDrawer>
  )
}
