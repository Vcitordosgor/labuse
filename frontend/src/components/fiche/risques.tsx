import { couchesRisquesUrbanisme, couchesRisquesTerrain, ContraintesDeSection, destinationContrainte } from './risquesDeplaces'
import { couchesEnvironnement } from './repartition'
/** Risques réglementaires du diagnostic, puis détail des couches environnementales de la fiche. */
import type { ContraintesParcelle } from '../../lib/contraintesParcelle'
import type { Fiche } from '../../lib/types'
import { IC, RefDrawer, Line, FactNote } from './primitives'
import { Badge } from '../ui/Badge'
// KELFONCIER-FIX-2 (Lot H) — maquette v3 : Verdict en tête + aléas en Jauge3 (3 crans + % servi).
// FICHE-FIX-4 (Lot G) — CASIAS/EnR/mesures en Ligne de vigilance, CatNat en Repli, Pièges en bouton.
// FICHE-V8 (décision A) — « Pièges et risques (n) » = servitudes.pieges_risques ; « À savoir aussi »
// = le reste (préemption, mixité, OAP…), listé sans être compté. CaseHachuree = non vérifié/non couvert.
import { Lignes, Ligne, Repli, InfoI, Case } from './formes'
import { fmtDateNum, fmtAlea, fmtIntensite, fmtDec, fmtPart } from '../../lib/format'

export function RisquesSection({ f, contraintes, etat }: {
  f: Fiche
  contraintes?: ContraintesParcelle
  etat: string
}) {
  const n = contraintes?.pieges_risques?.n
  const resume = n == null ? etat : `${n} risque${n > 1 ? 's' : ''} relevé${n > 1 ? 's' : ''}`

  const lignes = f.lines.filter((l) => l.onglet === 'risques' && !couchesRisquesUrbanisme.has(l.layer) && !couchesRisquesTerrain.has(l.layer))
  // Le bassin versant est présenté à part comme contexte hydrographique.
  const vigilancesAll = lignes.filter((l) => l.result === 'SOFT_FLAG' || l.result === 'HARD_EXCLUDE')
  const bassinVersant = vigilancesAll.find((l) => l.layer === 'bassin_versant') ?? null
  const vigilances = vigilancesAll.filter((l) => l.layer !== 'bassin_versant')
  const inconnues = lignes.filter((l) => l.result === 'UNKNOWN')
  const sansObjet = lignes.filter((l) => l.result === 'PASS')
  // FICHE-1 lot 3 — les ALÉAS en détail (f.aleas) remplacent les lignes brutes « risques » (layer
  // 'risques') : nature, niveau, part, référence PPR. Les AUTRES vigilances (accès, sol, SUP…)
  // restent affichées telles quelles.
  const aleas = f.aleas?.liste ?? []
  // NU-3-J#4 / NU-G-014 — le COMPTE d'aléas affiché = familles DISTINCTES (`n_hazards`), le MÊME
  // compteur que l'outil « Estimer » et le PDF ; la liste détaillée garde ses lignes par niveau.
  const nHazards = f.aleas?.n_hazards
  const sols = f.sols
  // FICHE-ORFEVRERIE-1 (Lot B, pt 14) — les SERVITUDES d'utilité publique (SUP, layer 'sup') vivent
  // UNE fois, en §Urbanisme (« Dispositifs et périmètres ») : ici on ne les répète pas, on RENVOIE.
  const autresVig = vigilances.filter((l) => l.layer !== 'risques' && l.layer !== 'sup')
  const aUneSup = vigilances.some((l) => l.layer === 'sup')
  return (
    <RefDrawer id="risques" icon={IC.risques} name="Risques et environnement"

      value={<Badge ton={n ? 'ambre' : 'neutre'}>{resume}</Badge>}>
      <div className="fiche-section-stack">
        {/* FICHE-FIX-4 (Lot G) — Verdict LISIBLE : l'aléa dominant (nature + niveau + part) puis le
            fait marquant (ancien site industriel CASIAS). Réagence des faits servis, aucun recalcul. */}
        {/* FICHE-V8 (décision A) — la liste à puces de TOUTES les catégories (DPU + mixité + risque)
            est retirée : les risques sont détaillés plus bas (Aléas, Sols…) et le reste est rangé sous
            « À savoir aussi ». « Lecture indisponible » (lecture échouée, transitoire) reste en note ;
            « couverture inconnue » et « non couvert » descendent dans la case hachurée (point 4). */}
        {!!contraintes?.lecture_indisponible?.length && <FactNote>Lecture indisponible · {contraintes.lecture_indisponible.join(', ')}</FactNote>}
        {/* FICHE-1 lot 3 — ALÉAS : nature · niveau (3 crans) · part de la parcelle · réf PPR.
            Les aléas sans niveau (PPR — zone bleue) portent une pastille au lieu des crans. Références
            PPR + sources consolidées en note (aucune donnée perdue). */}
        {(aleas.length > 0 || bassinVersant) && (
          <div data-aleas-detail><Case titre={`Aléas naturels${nHazards != null ? ` (${nHazards})` : ''}`}>
            {aleas.map((a, i) => <div key={i} className="risque-alea">
              <div className="risque-alea-entete"><strong>{fmtAlea(a.nature.replace(/^Aléa\s+/i, ''))}</strong><span>{a.redhibitoire ? 'Rédhibitoire' : a.niveau ? `Niveau ${fmtIntensite(a.niveau)}` : 'Niveau non renseigné'}</span></div>
              {a.part_pct != null && <p>{fmtPart(a.part_pct)} % de la parcelle</p>}
              <FactNote>{a.source}</FactNote>
              <details><summary>Source et portée du résultat</summary>
                <FactNote>{a.libelle}</FactNote>
                {a.ppr?.map((d,j) => <FactNote key={j}>{d.document}{d.approbation ? ` · approuvé le ${fmtDateNum(d.approbation)}` : ''}</FactNote>)}
                {contraintes?.verifie?.includes('Zonage PPR réglementaire') && <FactNote>Contrôle distinct du zonage réglementaire PPR · aucune intersection relevée.</FactNote>}
                {f.aleas?.ppr_commune_autres?.map((d,j) => <FactNote key={`commune-${j}`}>Document à l’échelle communale · {d.document}{d.approbation ? ` · approuvé le ${fmtDateNum(d.approbation)}` : ''}</FactNote>)}
              </details>
            </div>)}

            <FactNote>
              {[...new Set(aleas.flatMap((a) => (a.ppr ?? []).map((p) => `${p.document}${p.approbation ? ` (approuvé le ${fmtDateNum(p.approbation)})` : ''}`)))].join(' · ')}
              {aleas.some((a) => a.ppr && a.ppr.length) ? ' — ' : ''}
              {/* FICHE-V8 point C — millésime de source retiré ; l'approbation du PPR (date de document) reste. */}
              {[...new Set(aleas.map((a) => a.source))].join(' · ')}
            </FactNote>
          </Case></div>
        )}
        {f.lines.filter(l => l.onglet === 'regles' && couchesEnvironnement.has(l.layer) && l.result !== 'PASS').map((l,i) =>
          <div className="risque-verification" key={i}><strong>À vérifier</strong><Line line={l} hideWeight hideDate /></div>)}
        {/* SOURCES-1 lot 3 — SOLS (SIS / CASIAS) : live, mêmes règles que la cascade sol_pollue.
            SIS = obligations DITES (L556-2, L125-7). CASIAS = inventaire, pas une pollution avérée. */}
        {sols && (sols.sis || sols.casias) && (
          <div data-sols><Case titre="Sols (SIS / CASIAS)">
            <Lignes>
              {sols.sis && (
                <Ligne ton="ambre"
                  label={<>Secteur d’information sur les sols (SIS)<InfoI aria="Sur le SIS" tip="Étude de sols obligatoire au changement d’usage (L556-2) · information écrite de l’acheteur/locataire obligatoire à la vente ou location (L125-7)." /></>}
                  valeur={<>{sols.sis.nom ? `${sols.sis.nom} · ` : ''}{fmtPart(sols.sis.part_pct)} <small>% de la parcelle</small></>} />
              )}
              {sols.casias && (
                <Ligne ton="gris"
                  label={<>Ancien site industriel (CASIAS)<InfoI aria="Sur le CASIAS" tip="Inventaire historique — pas une pollution avérée ; étude de sol à prévoir pour un projet sensible." /></>}
                  valeur={<>{sols.casias.nom ? `${sols.casias.nom} · ` : ''}{sols.casias.sur_place ? 'sur la parcelle' : `à ${sols.casias.distance_m} m`}</>} />
              )}
            </Lignes>
          </Case></div>
        )}
        {/* FICHE-V8 point 3 — EnR au sol + mesures compensatoires regroupées dans une case « Environnement ». */}
        {(f.mesures_compensatoires || aUneSup) && (
        <Repli label="Mesures et protections environnementales">
        {/* RETOUCHES-1 lot C.9 — CARTOFRICHES : la parcelle recoupe-t-elle une friche recensée ? */}
        {/* SOURCES-FIX-1 A2 — mesures compensatoires (GéoMCE). FICHE-FIX-4 (Lot G) : en Ligne. */}
        {f.mesures_compensatoires && (
          <div data-mesures-compensatoires><Lignes>
            {f.mesures_compensatoires.disponible
              ? f.mesures_compensatoires.mesures.map((m, i) => (
                <Ligne key={i} ton="ambre"
                  label={<>Mesure compensatoire (GéoMCE)<InfoI aria="Sur la mesure compensatoire" tip={f.mesures_compensatoires!.source} /></>}
                  valeur={<>{m.type_mesure ?? 'mesure'}{m.projet ? <small> · {m.projet}</small> : null}{m.date_decision ? <small> · {fmtDateNum(m.date_decision)}</small> : null}</>} />
              ))
              : <Ligne ton="gris"
                  label={<>Mesure compensatoire (GéoMCE)<InfoI aria="Sur la mesure compensatoire" tip="Base GéoMCE." /></>}
                  valeur={contraintes?.verifie?.includes("Mesure compensatoire biodiversité (ERC)") ? "aucune intersection relevée" : "aucune mesure retournée · couverture à vérifier"} />}
          </Lignes></div>
        )}
              {/* FICHE-ORFEVRERIE-1 (Lot B, pt 14) — RENVOI : la SUP est détaillée en §Urbanisme (plus de
                  doublon), on signale seulement sa présence ici. */}
              {aUneSup && (
                <Ligne label={<span className="text-amber">Servitude d'utilité publique</span>}
                  valeur={<small className="text-txt-dim">détail en « Urbanisme »</small>} />
              )}
        </Repli>
        )}
        {bassinVersant && <Repli label="Contexte hydrographique">            {bassinVersant && (() => {
              const det = (bassinVersant.detail || '') as string
              const propre = det.replace(/\s*\(code hydro[^)]*\)/i, '')
              return (
                <div data-bassin-versant-info><h4 className="ct">Bassin versant</h4>
                  <p className="text-[11.5px] leading-snug text-txt-mut" title={det}>
                    {propre}{bassinVersant.source ? <InfoI aria="Source du bassin versant" tip={String(bassinVersant.source)} /> : null}
                  </p>
                </div>
              )
            })()}
</Repli>}
        {/* RETOUCHES-1 lot C.12 — CatNat. FICHE-FIX-4 (Lot G) : replié « N arrêtés · dernier JJ/MM/AAAA ». */}
        {f.catnat?.disponible && f.catnat.arretes.length > 0 ? (
          <div data-catnat>
            <Repli compteur={f.catnat.total}
              label={<>arrêtés CatNat (commune){f.catnat.arretes[0]?.date_arrete ? ` · dernier ${fmtDateNum(f.catnat.arretes[0].date_arrete)}` : ''}</>}>
              <FactNote>{f.catnat.arretes.length} entrées fournies sur {f.catnat.total} arrêtés recensés dans la commune.</FactNote>
              <Lignes>
                {f.catnat.arretes.map((a, i) => (
                  <Ligne key={i} label={a.peril} valeur={<>{a.date_arrete ? fmtDateNum(a.date_arrete) : '—'}{a.debut && <small> · événement du {fmtDateNum(a.debut)}{a.fin ? ` au ${fmtDateNum(a.fin)}` : ''}</small>}</>} ton={a.date_arrete ? undefined : 'gris'} />
                ))}
              </Lignes>
              <FactNote>{f.catnat.total} arrêté{f.catnat.total > 1 ? 's' : ''} au total (commune) · {f.catnat.source}</FactNote>
            </Repli>
          </div>
        ) : f.catnat?.disponible ? (
          /* CHASSE-DONNEES-FIX-1 (Lot 4, E-82) — source DISPONIBLE, 0 arrêté : « aucun arrêté »
             est un vrai 0 mesuré. */
          <div data-catnat><Lignes><Ligne label="Catastrophes naturelles (commune)" valeur="aucun arrêté" ton="gris" /></Lignes></div>
        ) : f.catnat ? (
          /* source INDISPONIBLE (table absente / panne d'ingestion) : « non renseigné », JAMAIS
             « aucun arrêté » (à La Réunion aucune commune n'a zéro arrêté CatNat). */
          <div data-catnat><Lignes><Ligne label="Catastrophes naturelles (commune)" valeur="non renseigné" ton="gris" /></Lignes></div>
        ) : null}
        {/* AUTRES VIGILANCES (hors aléas structurés) — chaque ligne marquée d'une puce ambre.
            RETOURS-20 Z1·02 — le titre encadré (font-mono caps) devient un KICKER partagé (GroupLabel). */}
        {/* FICHE-FIX-5 (Lot F) — VIGILANCES en Lignes AMBRE (plus de puce ▲ ni d'encadré) : le libellé
            avant « — », le détail après, la source derrière le « i ». Les lignes HT/HTA (ex-Rappel
            encadré) rejoignent la même liste. Aucune donnée retirée. */}
        {(autresVig.length > 0) && (
          <div><Case titre="Autres risques et nuisances">
            <Lignes>
              {/* RECETTE-2 (A6, affichage sans run) — la vigilance PENTE est servie par le run épinglé avec
                  un « ~56 % tres_fort » (max des cellules de la grille) qui CONTREDIT la pente unique de la
                  fiche. Côté affichage, on réécrit cette ligne à partir de la SEULE pente servie à la fiche
                  (terrain.pente_moy_deg + pente_bande), identique à la tuile Pente et à §2 Terrain. Aucun
                  run, aucun recalcul : simple lecture de la valeur déjà servie. */}
              {autresVig.map((l, i) => {
                let det = (l.detail || '') as string
                if (l.layer === 'pente' && f.terrain?.pente_moy_deg != null) {
                  const deg = f.terrain.pente_moy_deg
                  const pct = Math.tan((deg * Math.PI) / 180) * 100
                  const bande = f.terrain.pente_bande ?? 'calculée'
                  det = `Pente ${bande} (${fmtDec(deg)}° · ${fmtDec(pct)} %) — terrassement et accès renchéris (majoration VRD du bilan), pas une exclusion.`
                }
                const dash = det.indexOf('—')
                const label = dash >= 0 ? det.slice(0, dash).trim() : det
                const val = dash >= 0 ? det.slice(dash + 1).trim() : ''
                const src = l.source ? String(l.source) : ''
                return (
                  /* FICHE-ORFEVRERIE-1 (reprise, pt 21) — bruit routier & co. en valeur-longue (plus d'ellipse). */
                  <Ligne long key={`v-${i}`} ton="ambre" title={det}
                    label={<><span className="text-amber">{label}</span>{src ? <InfoI aria="Source de la vigilance" tip={src} /> : null}</>}
                    valeur={val} />
                )
              })}
            </Lignes>
          </Case></div>
        )}
        {/* FICHE-ORFEVRERIE-1 (Lot D, pt 29 · Lot C, pt 20/21) — BASSIN VERSANT : ligne d'INFORMATION
            (contexte hydrographique), hors vigilances. Le « code hydro » brut est retiré de l'affichage
            (il reste au survol via le titre complet) ; le libellé n'est pas tronqué. */}
        {/* FICHE-V8 (décision A) — « À SAVOIR AUSSI » : droit de préemption, clause de logements
            sociaux, OAP, linéaire commercial, classement sonore, ANC, ZNIEFF… — ce que
            servitudes.pieges_risques NE compte PAS. Rien ne disparaît, on range : listé ici,
            hors du compteur de pièges et risques. */}
        <ContraintesDeSection contraintes={contraintes} section="risques" />
        {f.lines.some(l => l.onglet === 'regles' && couchesEnvironnement.has(l.layer) && l.result === 'PASS') && <Repli label="Protections et inventaires environnementaux">
          {f.lines.filter(l => l.onglet === 'regles' && couchesEnvironnement.has(l.layer) && l.result === 'PASS').map((l,i) => <Line key={i} line={l} hideWeight hideDate />)}
        </Repli>}
        {!!contraintes?.verifie?.filter(c => destinationContrainte(c) === 'risques').length && <Repli label="Couverture des contrôles complémentaires">
          {contraintes.verifie.filter(c => destinationContrainte(c) === 'risques').map(c => <FactNote key={c}>{c} · aucune intersection relevée dans les sources consultées.</FactNote>)}
        </Repli>}
        {sols && !sols.sis && !sols.casias && <Repli label="Contrôles des sols">
          <FactNote>SIS · {sols.sis_classe === 'hors' ? 'hors secteur recensé' : 'détail indisponible'}.</FactNote>
          <FactNote>CASIAS · {sols.casias_statut === 'hors' ? 'aucun site recensé à proximité selon le contrôle disponible' : 'détail indisponible'}.</FactNote>
        </Repli>}
        {/* FICHE-V8 point 4 — CASE HACHURÉE « non vérifié / non couvert ». COUVERTURE-24 : aléas dont
            la carte n'est pas en base pour cette commune, familles à couverture inconnue, et familles
            non contrôlées — dits, jamais tus, rangés à part de ce qui est établi. */}
        {(() => {
          const nonVerifie: string[] = []
          if (f.aleas?.non_verifie?.length) nonVerifie.push(
            `${f.aleas.non_verifie.map((v) => v === 'mouvement_terrain' ? 'aléa mouvement de terrain'
              : v === 'inondation' ? 'aléa inondation' : 'zonage du PPR').join(', ')}${f.aleas.non_verifie_phrase ? ` (${f.aleas.non_verifie_phrase})` : ''}`)
          if (contraintes?.couverture_inconnue?.length) nonVerifie.push(...contraintes.couverture_inconnue)
          const nonCouvert = contraintes?.non_couvert ?? []
          if (!nonVerifie.length && !nonCouvert.length) return null
          return (
            <Repli label="Limites de la vérification">
              {nonVerifie.length > 0 && <p style={{ margin: 0 }}>{nonVerifie.join(' · ')}.</p>}
              {nonCouvert.length > 0 && <p style={{ margin: nonVerifie.length ? '6px 0 0' : 0 }}>Non couvert : {nonCouvert.map((item, index) => <span className="block" key={index}>{item}</span>)}</p>}
            </Repli>
          )
        })()}
        {/* lignes non évaluées (donnée absente) — dites, jamais masquées. */}
        {inconnues.length > 0 && (
          <div className="flex flex-col gap-1">
            {inconnues.map((l, i) => <Line key={i} line={l} hideWeight hideDate />)}
          </div>
        )}
        {/* « rien à signaler » REPLIÉ — ne noie plus les vraies alertes. */}
        {sansObjet.length > 0 && (
          <details data-risques-sans-objet>
            <summary className="cursor-pointer text-[12px] font-semibold text-txt-mut" style={{ listStyle: 'none' }}>
              <span className="text-mint">✓</span> {sansObjet.length} contrôle{sansObjet.length > 1 ? 's' : ''} sans signalement
            </summary>
            <div className="mt-1.5 flex flex-col gap-1">
              {sansObjet.map((l, i) => <Line key={i} line={l} hideWeight hideDate />)}
            </div>
          </details>
        )}
      </div>
    </RefDrawer>
  )
}
