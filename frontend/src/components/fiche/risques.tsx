/** Risques réglementaires du diagnostic, puis détail des couches environnementales de la fiche. */
import type { Alerte, ContraintesParcelle } from '../../lib/contraintesParcelle'
import type { Fiche } from '../../lib/types'
import { IC, RefDrawer, Line, FactNote } from './primitives'
import { Badge } from '../ui/Badge'
// KELFONCIER-FIX-2 (Lot H) — maquette v3 : Verdict en tête + aléas en Jauge3 (3 crans + % servi).
// FICHE-FIX-4 (Lot G) — CASIAS/EnR/mesures en Ligne de vigilance, CatNat en Repli, Pièges en bouton.
// FICHE-V8 (décision A) — « Pièges et risques (n) » = servitudes.pieges_risques ; « À savoir aussi »
// = le reste (préemption, mixité, OAP…), listé sans être compté. CaseHachuree = non vérifié/non couvert.
import { Verdict, Jauge3, Lignes, Ligne, Repli, InfoI, Case, CaseHachuree } from './formes'
import { fmtDateNum, fmtAlea, fmtIntensite, fmtDec, fmtPart } from '../../lib/format'

// niveau d'aléa (catégoriel servi) → cran 0..3 de la Jauge3 (présentation, aucun seuil inventé).
const ALEA_CRAN: Record<string, 1 | 2 | 3> = { faible: 1, modéré: 2, modere: 2, moyen: 2, fort: 3, élevé: 3, eleve: 3 }
const aleaCran = (niveau: string | null | undefined, redhibitoire: boolean): 0 | 1 | 2 | 3 =>
  redhibitoire ? 3 : (niveau ? (ALEA_CRAN[niveau.toLowerCase()] ?? 1) : 0)

export function RisquesSection({ f, contraintes, etat }: {
  f: Fiche
  contraintes?: ContraintesParcelle
  etat: string
}) {
  const groupes = contraintes?.groupes
  // FICHE-V8 (décision A) — LE compteur est servitudes.pieges_risques (= tuile de tête, outil Pièges
  // et risques, Dossier), pas le nombre de catégories : DPU, clause de mixité, OAP… ne sont pas des
  // pièges/risques. `estCompte` = même règle que l'outil (blocB) : une catégorie est comptée si l'un
  // de ses effets est un élément de pieges_risques. Le reste va dans « À savoir aussi » (sans compteur).
  // Repli de sûreté sur le nombre de catégories si la charge utile ne porte pas (encore) pieges_risques.
  const pr = contraintes?.pieges_risques
  const elements = pr?.elements ?? []
  const estCompte = (a: Alerte) => elements.some((e) => !!e.libelle && a.effet.startsWith(e.libelle))
  const aSavoir = (groupes ?? []).filter((g) => !g.some(estCompte))
  const n = pr?.n ?? groupes?.length
  const resume = n == null ? etat : `${n} contrainte${n > 1 ? 's relevées' : ' relevée'}`

  const lignes = f.lines.filter((l) => l.onglet === 'risques')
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
      context="Pièges et risques"
      value={<Badge ton={n ? 'ambre' : 'neutre'}>{resume}</Badge>}>
      <div className="flex flex-col gap-3">
        {/* FICHE-FIX-4 (Lot G) — Verdict LISIBLE : l'aléa dominant (nature + niveau + part) puis le
            fait marquant (ancien site industriel CASIAS). Réagence des faits servis, aucun recalcul. */}
        {(() => {
          const dom = aleas.find((a) => a.niveau) ?? aleas[0]
          const cs = sols?.casias
          const ctx = [
            f.aleas?.synthese === 'redhibitoire' ? 'Aléa rédhibitoire' : f.aleas?.synthese === 'fort' ? 'Aléa fort' : null,
            dom ? `${fmtAlea(dom.nature)}${dom.niveau ? ' ' + fmtIntensite(dom.niveau) : ''}${dom.part_pct != null ? ' sur ' + fmtPart(dom.part_pct) + ' %' : ''}` : null,
            cs ? `ancien site industriel ${cs.sur_place ? 'sur la parcelle' : `à ${cs.distance_m} m`}` : null,
            nHazards != null && nHazards > 1 ? `${nHazards} aléas au total` : null,
          ].filter(Boolean).join(' · ') || undefined
          return <Verdict ton={n ? 'ambre' : 'gris'} reponse={`Pièges et risques · ${resume}`} contexte={ctx} />
        })()}
        {/* FICHE-V8 (décision A) — la liste à puces de TOUTES les catégories (DPU + mixité + risque)
            est retirée : les risques sont détaillés plus bas (Aléas, Sols…) et le reste est rangé sous
            « À savoir aussi ». « Lecture indisponible » (lecture échouée, transitoire) reste en note ;
            « couverture inconnue » et « non couvert » descendent dans la case hachurée (point 4). */}
        {!!contraintes?.lecture_indisponible?.length && <FactNote>Lecture indisponible · {contraintes.lecture_indisponible.join(', ')}</FactNote>}
        {/* PROD-URGENT-1206 — couche vide en base : dit, jamais tu (un silence vaudrait « hors périmètre »). */}
        {!!contraintes?.donnee_indisponible?.length && <FactNote>Donnée indisponible · {contraintes.donnee_indisponible.join(', ')}</FactNote>}
        {/* FICHE-1 lot 3 — ALÉAS : nature · niveau (Jauge3, 3 crans) · part de la parcelle · réf PPR.
            Les aléas sans niveau (PPR — zone bleue) portent une pastille au lieu des crans. Références
            PPR + sources consolidées en note (aucune donnée perdue). */}
        {(aleas.length > 0 || bassinVersant) && (
          <div data-aleas-detail><Case titre={`Aléas naturels${nHazards != null ? ` (${nHazards})` : ''}`}>
            {aleas.map((a, i) => a.niveau != null || a.redhibitoire ? (
              <Jauge3 key={i} niveau={aleaCran(a.niveau, a.redhibitoire)}
                label={<>{fmtAlea(a.nature)}{a.niveau ? <small className="ml-1 text-txt-mut"> niveau {fmtIntensite(a.niveau)}</small> : null}{a.redhibitoire && <Badge ton="ambre" className="ml-1.5">rédhibitoire</Badge>}</>}
                pct={a.part_pct != null ? `${fmtPart(a.part_pct)} %` : undefined} />
            ) : (
              /* FICHE-ORFEVRERIE-1 (Lot A, pts 8 & 9) — plus de « PPR — zone bleue » nu : on sert la
                 ligne COMPLÈTE (aléa + zone + prescription), c.-à-d. le libellé servi, et la part « % »
                 porte sa nature MESURÉE (intersection géométrique parcelle × zonage) au survol. */
              <div key={i} data-aleas-ligne className="border-b border-line py-[6px] text-[12.5px]">
                <div className="flex items-start justify-between gap-2">
                  <span className="min-w-0 flex-1">{a.libelle || fmtAlea(a.nature)}</span>
                  <span className="flex flex-none items-center gap-2">
                    <Badge ton="ambre">zone bleue</Badge>
                    {a.part_pct != null && <span className="font-mono text-[11px] text-txt-dim" title="Part de la parcelle mesurée (intersection géométrique parcelle × zonage PPR)">{fmtPart(a.part_pct)} %</span>}
                  </span>
                </div>
              </div>
            ))}
            {bassinVersant && (() => {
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

            <FactNote>
              {[...new Set(aleas.flatMap((a) => (a.ppr ?? []).map((p) => `${p.document}${p.approbation ? ` (approuvé le ${fmtDateNum(p.approbation)})` : ''}`)))].join(' · ')}
              {aleas.some((a) => a.ppr && a.ppr.length) ? ' — ' : ''}
              {/* FICHE-V8 point C — millésime de source retiré ; l'approbation du PPR (date de document) reste. */}
              {[...new Set(aleas.map((a) => a.source))].join(' · ')}
            </FactNote>
          </Case></div>
        )}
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
        {(f.enr_exclue_toiture || f.mesures_compensatoires || f.cartofriches || aUneSup) && (
        <Case titre="Environnement">
        {/* RETOUCHES-1 lot C.9 — CARTOFRICHES : la parcelle recoupe-t-elle une friche recensée ? */}
        {f.cartofriches && (
          <div data-cartofriches><h4 className="ct">Friche recensée</h4>
            {f.cartofriches.disponible ? (
              <div className="flex flex-col gap-1 text-[12.5px]">
                {f.cartofriches.friches.map((fr, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <span aria-hidden className="mt-1.5 shrink-0 text-st-creuser">▲</span>
                    <div className="min-w-0 flex-1">
                      <span className="font-semibold">{fr.nom ?? 'Friche'}</span>
                      {fr.statut && <span className="text-txt-mut"> — {fr.statut}</span>}
                      {fr.surface_m2 != null && <span className="text-txt-mut"> · {fr.surface_m2.toLocaleString('fr-FR')} m²</span>}
                      {fr.etat && <div className="text-[11.5px] text-txt-mut">{fr.etat}</div>}
                    </div>
                  </div>
                ))}
                <div className="text-[11px] text-txt-dim">{f.cartofriches.source}</div>
              </div>
            ) : (
              <div className="text-[12px] text-txt-dim"><span className="text-mint">✓</span> Sans objet — parcelle non recensée comme friche.</div>
            )}
          </div>
        )}
        {f.enr_exclue_toiture && (
          <div data-enr-exclue><Lignes>
            {f.enr_exclue_toiture.disponible
              ? f.enr_exclue_toiture.zones.filter((zone, index, zones) => zones.findIndex(other => other.libelle === zone.libelle && other.gestionnaire === zone.gestionnaire) === index).map((zn, i) => (
                <Ligne key={i} ton="ambre"
                  label={<>EnR au sol interdites (APER)<InfoI aria="Sur l'exclusion EnR" tip={`Photovoltaïque/ombrière au sol exclu ; en toiture non concerné. ${f.enr_exclue_toiture!.source}`} /></>}
                  valeur={<>{zn.libelle ?? 'zone exclue'}{zn.gestionnaire ? <small> · {zn.gestionnaire}</small> : null}</>} />
              ))
              : <Ligne ton="gris"
                  label={<>EnR au sol (APER)<InfoI aria="Sur l'exclusion EnR" tip="Zone d'exclusion des EnR au sol — sauf toiture." /></>}
                  valeur="hors zone d'exclusion" />}
          </Lignes></div>
        )}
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
                  valeur="aucune sur la parcelle" />}
          </Lignes></div>
        )}
              {/* FICHE-ORFEVRERIE-1 (Lot B, pt 14) — RENVOI : la SUP est détaillée en §Urbanisme (plus de
                  doublon), on signale seulement sa présence ici. */}
              {aUneSup && (
                <Ligne label={<span className="text-amber">Servitude d'utilité publique</span>}
                  valeur={<small className="text-txt-dim">détail en « Urbanisme »</small>} />
              )}
        </Case>
        )}
        {/* RETOUCHES-1 lot C.12 — CatNat. FICHE-FIX-4 (Lot G) : replié « N arrêtés · dernier JJ/MM/AAAA ». */}
        {f.catnat?.disponible && f.catnat.arretes.length > 0 ? (
          <div data-catnat>
            <Repli compteur={f.catnat.total}
              label={<>arrêtés CatNat (commune){f.catnat.arretes[0]?.date_arrete ? ` · dernier ${fmtDateNum(f.catnat.arretes[0].date_arrete)}` : ''}</>}>
              <Lignes>
                {f.catnat.arretes.map((a, i) => (
                  <Ligne key={i} label={a.peril} valeur={a.date_arrete ? fmtDateNum(a.date_arrete) : '—'} ton={a.date_arrete ? undefined : 'gris'} />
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
        {(autresVig.length > 0 || f.proximites?.ligne_ht || f.proximites?.ligne_mt) && (
          <div><Case titre="Contraintes physiques et réseaux">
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
              {f.proximites?.ligne_ht && (
                <Ligne ton="ambre" title={f.proximites.ligne_ht.libelle}
                  label={<><span className="text-amber">Ligne haute tension</span><InfoI aria="Sur la ligne HT" tip={`${f.proximites.ligne_ht.libelle} — ${f.proximites.ligne_ht.source}`} /></>}
                  valeur="au contact" />
              )}
              {f.proximites?.ligne_mt && (
                /* FICHE-ORFEVRERIE-1 (Lot A, pt 24) — la distance en mètres, pas un « à proximité » muet. */
                <Ligne ton="ambre" title={f.proximites.ligne_mt.libelle}
                  label={<><span className="text-amber">Ligne moyenne tension</span><InfoI aria="Sur la ligne HTA" tip={`${f.proximites.ligne_mt.libelle} — ${f.proximites.ligne_mt.source}`} /></>}
                  valeur={f.proximites.ligne_mt.distance_m != null ? <>~{f.proximites.ligne_mt.distance_m} <small>m</small></> : 'à proximité'} />
              )}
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
        {aSavoir.length > 0 && (
          <div data-a-savoir-aussi><Case titre="Règles d’usage du terrain">
            <Lignes>
              {aSavoir.map((g) => {
                const s = g[0]
                const expl = s.effet.split(' — ').slice(1).join(' — ') || s.effet
                return <Ligne long key={s.categorie} label={s.categorie} valeur={<span className="text-txt-mut">{expl.split(/\s+\(/)[0]}{expl.includes(' (') && <InfoI aria="Texte et références" tip={expl} />}</span>} />
              })}
            </Lignes>
            <FactNote>Règles de programme ou d'usage — elles encadrent le projet, elles ne sont pas des pièges ni des risques.</FactNote>
          </Case></div>
        )}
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
            <CaseHachuree titre="Non vérifié pour cette parcelle">
              {nonVerifie.length > 0 && <p style={{ margin: 0 }}>{nonVerifie.join(' · ')}.</p>}
              {nonCouvert.length > 0 && <p style={{ margin: nonVerifie.length ? '6px 0 0' : 0 }}>Non couvert : {nonCouvert.map((item, index) => <span className="block" key={index}>{item}</span>)}</p>}
            </CaseHachuree>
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
              <span className="text-mint">✓</span> {sansObjet.length} vérification{sansObjet.length > 1 ? 's' : ''} sans objet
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
