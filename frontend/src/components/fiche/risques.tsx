/** Risques et environnement (fiche parcelle v9). Aléa dominant, bassin versant, arrêtés CatNat,
 *  détails (ligne MT / EnR / mesure compensatoire), « non vérifié », « aller plus loin », sans objet.
 *  Le droit de préemption (DPU) et les règles d'usage (clause logements sociaux, OAP…) vivent désormais
 *  en §Urbanisme ; les zones humides descendent ici (« non vérifié »). Aucun recalcul : lecture des champs
 *  déjà servis par l'API. */
import type { ContraintesParcelle } from '../../lib/contraintesParcelle'
import type { Fiche } from '../../lib/types'
import { IC, RefDrawer, Line, FactNote } from './primitives'
import { Badge } from '../ui/Badge'
import { Jauge3, Lignes, Ligne, Repli, InfoI, Case, CaseHachuree, AllerPlusLoin, type OutilAPL } from './formes'
import { errialUrl } from './liensExternes'
import { fmtDateNum, fmtAlea, fmtIntensite, fmtPart } from '../../lib/format'

// niveau d'aléa (catégoriel servi) → cran 0..3 de la Jauge3 (présentation, aucun seuil inventé).
const ALEA_CRAN: Record<string, 1 | 2 | 3> = { faible: 1, modéré: 2, modere: 2, moyen: 2, fort: 3, élevé: 3, eleve: 3 }
const aleaCran = (niveau: string | null | undefined, redhibitoire: boolean): 0 | 1 | 2 | 3 =>
  redhibitoire ? 3 : (niveau ? (ALEA_CRAN[niveau.toLowerCase()] ?? 1) : 0)

// Libellés « non vérifié » en attente de sources (maquette §6) : une ligne + sa raison, JAMAIS une valeur.
// Les zones humides descendent ici depuis §Urbanisme (inventaire incomplet). Ces sujets sont des CONSTANTES
// de présentation (pas des valeurs de planche en dur) : chacun est un sujet non couvert, pas une donnée.
const NON_VERIFIE_EN_ATTENTE: { titre: string; raison: string }[] = [
  { titre: 'Zone humide', raison: 'Inventaire incomplet sur la commune, à confirmer en mairie.' },
  { titre: 'Zone de préemption des espaces naturels sensibles (ZPENS)', raison: 'Dispositif départemental.' },
  { titre: 'Canalisations de matières dangereuses', raison: 'Gaz, hydrocarbures, dont les oléoducs du Port et de Sainte-Marie.' },
  { titre: "Servitudes non publiées au Géoportail de l'urbanisme", raison: "Le certificat d'urbanisme fait foi." },
]

// LOT D — la pente « très forte » servie en couche risques porte du jargon de bilan (« majoration VRD »,
// seuils en capitales). On n'affiche QUE le % le plus raide utile au terrassement, nommé pour ce qu'il est
// (pente la plus raide par endroits — pas la pente moyenne de la parcelle, qui vit dans l'en-tête et le
// Terrain). On lit le plus grand « ~NN % » du libellé servi sans jamais réécrire le nombre.
function pentePhrase(detail: string): { pct: string | null; texte: string } {
  const pcts = [...detail.matchAll(/(\d{1,3}(?:[.,]\d+)?)\s*%/g)].map((m) => m[1])
  const pct = pcts.length ? pcts.reduce((a, b) => (parseFloat(b.replace(',', '.')) > parseFloat(a.replace(',', '.')) ? b : a)) : null
  return { pct, texte: 'terrassement et accès plus coûteux (ce n’est pas une interdiction de construire)' }
}

export function RisquesSection({ f, contraintes, etat }: {
  f: Fiche
  contraintes?: ContraintesParcelle
  etat: string
}) {
  // Compteur de la pastille d'en-tête (orange si > 0) — même règle que la tuile « Pièges et risques ».
  const pr = contraintes?.pieges_risques
  const n = pr?.n ?? contraintes?.groupes?.length
  const resume = n == null ? etat : `${n} contrainte${n > 1 ? 's relevées' : ' relevée'}`

  const lignes = f.lines.filter((l) => l.onglet === 'risques')
  // Le bassin versant est présenté à part comme contexte hydrographique (ligne d'information, hors aléas).
  const bassinVersant = lignes.find((l) => l.layer === 'bassin_versant') ?? null
  // Aléas détaillés (nature · niveau · part · réf PPR). L'aléa dominant est le premier avec un niveau.
  const aleas = f.aleas?.liste ?? []
  const nHazards = f.aleas?.n_hazards
  const sols = f.sols

  // Pente la plus raide (couche « pente ») : rendue à part, nettoyée de son jargon de bilan.
  const penteRaide = lignes.find((l) => l.layer === 'pente' && (l.result === 'SOFT_FLAG' || l.result === 'HARD_EXCLUDE')) ?? null
  // Autres vigilances brutes (hors aléas structurés, bassin versant, pente, et SUP qui vit en §Urbanisme).
  const autresVig = lignes.filter((l) => (l.result === 'SOFT_FLAG' || l.result === 'HARD_EXCLUDE')
    && l.layer !== 'bassin_versant' && l.layer !== 'risques' && l.layer !== 'sup' && l.layer !== 'pente')
  const aUneSup = lignes.some((l) => (l.result === 'SOFT_FLAG' || l.result === 'HARD_EXCLUDE') && l.layer === 'sup')
  const inconnues = lignes.filter((l) => l.result === 'UNKNOWN')
  const sansObjet = lignes.filter((l) => l.result === 'PASS')

  // Détails (ligne MT / EnR / mesure compensatoire) : chaque sujet n'apparaît que si l'API le sert.
  const ligneMt = f.proximites?.ligne_mt
  const enr = f.enr_exclue_toiture
  const mco = f.mesures_compensatoires
  const aDetails = !!ligneMt || !!enr || !!mco || !!f.proximites?.ligne_ht || !!penteRaide || autresVig.length > 0 || aUneSup

  // « Aller plus loin » : État des risques (ERP) → Errial (téléservice IAL, pré-rempli adresse/commune).
  const er = errialUrl(f.adresse, f.commune)
  const apl: OutilAPL[] = []
  if (er.url) apl.push({
    titre: 'État des risques (ERP)', sous: 'Le document officiel de la parcelle', data: 'erp-errial',
    onClick: () => window.open(er.url!, '_blank', 'noopener,noreferrer'),
  })

  return (
    <RefDrawer id="risques" icon={IC.risques} name="Risques et environnement"
      /* FICHES-V9 — sous-titre = la seule pastille « N contrainte(s) relevée(s) » (planche
         Sections-fermees) ; « Pièges et risques » retiré (redondant avec le titre). */
      value={<Badge ton={n ? 'ambre' : 'neutre'}>{resume}</Badge>}>
      <div className="flex flex-col gap-3">
        {/* Lecture / donnée indisponible (transitoire ou couche absente) — dit, jamais tu. */}
        {!!contraintes?.lecture_indisponible?.length && <FactNote>Lecture indisponible · {contraintes.lecture_indisponible.join(', ')}</FactNote>}
        {!!contraintes?.donnee_indisponible?.length && <FactNote>Donnée indisponible · {contraintes.donnee_indisponible.join(', ')}</FactNote>}

        {/* B1 — ALÉA NATUREL : nature · niveau (Jauge3, 3 crans) · part de la parcelle. Les aléas sans
            niveau (PPR — zone rouge/bleue) portent une pastille au lieu des crans. Réf PPR en note. */}
        {aleas.length > 0 && (
          <div data-aleas-detail><Case titre={`Aléa naturel${nHazards != null && nHazards > 1 ? `s (${nHazards})` : ''}`}>
            {aleas.map((a, i) => a.niveau != null || a.redhibitoire ? (
              <Jauge3 key={i} niveau={aleaCran(a.niveau, a.redhibitoire)}
                label={<>{fmtAlea(a.nature)}{a.niveau ? <small className="ml-1 text-txt-mut"> niveau {fmtIntensite(a.niveau)}</small> : null}{a.redhibitoire && <Badge ton="ambre" className="ml-1.5">rédhibitoire</Badge>}</>}
                pct={a.part_pct != null ? `${fmtPart(a.part_pct)} %` : undefined} />
            ) : (
              <div key={i} data-aleas-ligne className="border-b border-line py-[6px] text-[12.5px]">
                <div className="flex items-start justify-between gap-2">
                  <span className="min-w-0 flex-1">{a.libelle || fmtAlea(a.nature)}</span>
                  <span className="flex flex-none items-center gap-2">
                    <Badge ton="ambre">zone</Badge>
                    {a.part_pct != null && <span className="font-mono text-[11px] text-txt-dim" title="Part de la parcelle mesurée (intersection géométrique parcelle × zonage PPR)">{fmtPart(a.part_pct)} %</span>}
                  </span>
                </div>
              </div>
            ))}
            <FactNote>
              {[...new Set(aleas.flatMap((a) => (a.ppr ?? []).map((p) => `${p.document}${p.approbation ? ` (approuvé le ${fmtDateNum(p.approbation)})` : ''}`)))].join(' · ')}
              {aleas.some((a) => a.ppr && a.ppr.length) ? ' — ' : ''}
              {[...new Set(aleas.map((a) => a.source).filter(Boolean))].join(' · ')}
            </FactNote>
          </Case></div>
        )}

        {/* B2 — BASSIN VERSANT : ligne d'INFORMATION (contexte hydrographique), hors vigilances. Le libellé
            porte « X % de la parcelle » + la note ruissellement ; le « code hydro » brut reste au survol. */}
        {bassinVersant && (() => {
          const det = (bassinVersant.detail || '') as string
          const propre = det.replace(/\s*\(code hydro[^)]*\)/i, '')
          return (
            <div data-bassin-versant-info><Case titre="Bassin versant">
              <p className="text-[12px] leading-snug text-txt-mut" title={det}>
                {propre}{bassinVersant.source ? <InfoI aria="Source du bassin versant" tip={String(bassinVersant.source)} /> : null}
              </p>
            </Case></div>
          )
        })()}

        {/* B3 — ARRÊTÉS CATNAT (commune) : replié « N arrêtés · dernier JJ/MM/AAAA ». */}
        {f.catnat?.disponible && f.catnat.arretes.length > 0 ? (
          <div data-catnat>
            <Repli compteur={f.catnat.total}
              label={<>arrêtés de catastrophe naturelle sur la commune{f.catnat.arretes[0]?.date_arrete ? ` · dernier le ${fmtDateNum(f.catnat.arretes[0].date_arrete)}` : ''}</>}>
              <Lignes>
                {f.catnat.arretes.map((a, i) => (
                  <Ligne key={i} label={a.peril} valeur={a.date_arrete ? fmtDateNum(a.date_arrete) : '—'} ton={a.date_arrete ? undefined : 'gris'} />
                ))}
              </Lignes>
              <FactNote>{f.catnat.total} arrêté{f.catnat.total > 1 ? 's' : ''} au total (commune) · {f.catnat.source}</FactNote>
            </Repli>
          </div>
        ) : f.catnat?.disponible ? (
          <div data-catnat><Lignes><Ligne label="Catastrophes naturelles (commune)" valeur="aucun arrêté" ton="gris" /></Lignes></div>
        ) : f.catnat ? (
          /* source INDISPONIBLE : « non renseigné », JAMAIS « aucun arrêté ». */
          <div data-catnat><Lignes><Ligne label="Catastrophes naturelles (commune)" valeur="non renseigné" ton="gris" /></Lignes></div>
        ) : null}

        {/* B4 — DÉTAILS : ligne moyenne tension (orange si proche), EnR au sol, mesure compensatoire,
            + autres vigilances physiques/réseaux servies. Les SIS/CASIAS (sols) restent ici en détail. */}
        {(aDetails || (sols && (sols.sis || sols.casias))) && (
          <Case titre="Détails">
            <Lignes>
              {ligneMt && (
                <Ligne ton="ambre" title={ligneMt.libelle}
                  label={<><span className="text-amber">Ligne moyenne tension</span><InfoI aria="Sur la ligne HTA (moyenne tension)" tip={`${ligneMt.libelle} — ${ligneMt.source}`} /></>}
                  valeur={ligneMt.distance_m != null ? (ligneMt.distance_m === 0 ? 'au contact' : <>à ≈ {ligneMt.distance_m} <small>m</small></>) : 'à proximité'} />
              )}
              {f.proximites?.ligne_ht && (
                <Ligne ton="ambre" title={f.proximites.ligne_ht.libelle}
                  label={<><span className="text-amber">Ligne haute tension</span><InfoI aria="Sur la ligne haute tension" tip={`${f.proximites.ligne_ht.libelle} — ${f.proximites.ligne_ht.source}`} /></>}
                  valeur="au contact" />
              )}
              {penteRaide && (() => {
                const { pct, texte } = pentePhrase(String(penteRaide.detail || ''))
                return (
                  <Ligne long ton="ambre" title={texte}
                    label={<><span className="text-amber">Pente forte</span>{pct ? <> — jusqu’à ≈ {pct} % par endroits</> : null}</>}
                    valeur={<span className="text-txt-mut">{texte}</span>} />
                )
              })()}
              {enr && (enr.disponible && enr.zones.length > 0
                ? enr.zones.filter((zone, index, zones) => zones.findIndex((o) => o.libelle === zone.libelle && o.gestionnaire === zone.gestionnaire) === index).map((zn, i) => (
                  <Ligne key={`enr-${i}`} ton="ambre"
                    label={<>Énergies renouvelables au sol interdites<InfoI aria="Sur l'exclusion des énergies renouvelables au sol" tip={`Photovoltaïque/ombrière au sol exclu ; en toiture non concerné. ${enr.source}`} /></>}
                    valeur={<>{zn.libelle ?? 'zone exclue'}{zn.gestionnaire ? <small> · {zn.gestionnaire}</small> : null}</>} />
                ))
                : <Ligne key="enr-hors"
                    label={<>Énergies renouvelables au sol<InfoI aria="Sur l'exclusion des énergies renouvelables au sol" tip="Zone d'exclusion des énergies renouvelables au sol — sauf toiture." /></>}
                    valeur={<span className="text-txt-mut">hors zone d'exclusion</span>} />)}
              {mco && (mco.disponible && mco.mesures.length > 0
                ? mco.mesures.map((m, i) => (
                  <Ligne key={`mco-${i}`} ton="ambre"
                    label={<>Mesure compensatoire<InfoI aria="Sur la mesure compensatoire" tip={mco.source} /></>}
                    valeur={<>{m.type_mesure ?? 'mesure'}{m.projet ? <small> · {m.projet}</small> : null}{m.date_decision ? <small> · {fmtDateNum(m.date_decision)}</small> : null}</>} />
                ))
                : <Ligne key="mco-aucune"
                    label={<>Mesure compensatoire<InfoI aria="Sur la mesure compensatoire" tip="Base GéoMCE (mesures environnementales de compensation)." /></>}
                    valeur={<span className="text-txt-mut">aucune sur la parcelle</span>} />)}
              {sols?.sis && (
                <Ligne ton="ambre"
                  label={<>Secteur d'information sur les sols (SIS)<InfoI aria="Sur le SIS" tip="Étude de sols obligatoire au changement d'usage (L556-2) · information écrite de l'acheteur ou du locataire obligatoire à la vente ou à la location (L125-7)." /></>}
                  valeur={<>{sols.sis.nom ? `${sols.sis.nom} · ` : ''}{fmtPart(sols.sis.part_pct)} <small>% de la parcelle</small></>} />
              )}
              {sols?.casias && (
                <Ligne ton="gris"
                  label={<>Ancien site industriel (CASIAS)<InfoI aria="Sur le CASIAS" tip="Inventaire historique — pas une pollution avérée ; étude de sol à prévoir pour un projet sensible." /></>}
                  valeur={<>{sols.casias.nom ? `${sols.casias.nom} · ` : ''}{sols.casias.sur_place ? 'sur la parcelle' : `à ${sols.casias.distance_m} m`}</>} />
              )}
              {autresVig.map((l, i) => {
                const det = (l.detail || '') as string
                const dash = det.indexOf('—')
                const label = dash >= 0 ? det.slice(0, dash).trim() : det
                const val = dash >= 0 ? det.slice(dash + 1).trim() : ''
                const src = l.source ? String(l.source) : ''
                return (
                  <Ligne long key={`v-${i}`} ton="ambre" title={det}
                    label={<><span className="text-amber">{label}</span>{src ? <InfoI aria="Source de la vigilance" tip={src} /> : null}</>}
                    valeur={val} />
                )
              })}
              {/* La servitude d'utilité publique (SUP) est détaillée en §Urbanisme : on RENVOIE, sans doublon. */}
              {aUneSup && (
                <Ligne label={<span className="text-amber">Servitude d'utilité publique</span>}
                  valeur={<small className="text-txt-dim">détail en « Urbanisme »</small>} />
              )}
            </Lignes>
          </Case>
        )}

        {/* B5 — NON VÉRIFIÉ (case hachurée orange) : sujets en attente de vérification des sources
            (maquette §6) + couches dont la carte n'est pas en base. Une ligne + raison, JAMAIS une valeur.
            Zone humide descend ici depuis §Urbanisme (inventaire incomplet). */}
        {(() => {
          const sujets: { titre: string; raison: string }[] = []
          // Familles d'aléas non couvertes sur la commune (registre de couverture).
          if (f.aleas?.non_verifie?.length) {
            const fams = f.aleas.non_verifie.map((v) => v === 'mouvement_terrain' ? 'Aléa mouvement de terrain'
              : v === 'inondation' ? 'Aléa inondation' : 'Zonage du PPR')
            fams.forEach((titre) => sujets.push({ titre, raison: f.aleas?.non_verifie_phrase ?? 'Non vérifié pour cette commune — à confirmer en mairie.' }))
          }
          // Sujets structurellement en attente de sources (maquette §6).
          sujets.push(...NON_VERIFIE_EN_ATTENTE)
          // FICHES-V9 — on NE répète PAS un sujet déjà listé ci-dessus : les couches « couverture inconnue »
          // du diagnostic recoupent souvent zone humide / préemption ENS / canalisations MD / servitudes non
          // publiées. On ne garde du diagnostic que les sujets NON couverts par la liste maquette.
          const DEJA_LISTE = ['humide', 'préemption', 'espaces naturels', 'canalisation', 'servitude']
          const estDejaListe = (t: string) => DEJA_LISTE.some((k) => t.toLowerCase().includes(k))
          if (contraintes?.couverture_inconnue?.length) sujets.push(...contraintes.couverture_inconnue.filter((t) => !estDejaListe(t)).map((titre) => ({ titre, raison: 'Couverture inconnue sur cette commune.' })))
          if (contraintes?.non_couvert?.length) sujets.push(...contraintes.non_couvert.filter((t) => !estDejaListe(t)).map((titre) => ({ titre, raison: 'Couche non contrôlée pour cette parcelle.' })))
          if (!sujets.length) return null
          return (
            <CaseHachuree titre="Non vérifié pour cette parcelle">
              {sujets.map((s, i) => (
                <div key={i} className="flex items-start gap-2.5" style={{ marginTop: i ? 10 : 0 }}>
                  <span aria-hidden className="mt-[7px] h-1.5 w-1.5 flex-none rounded-full bg-amber" />
                  <div>
                    <div className="text-[12.5px] font-semibold text-txt-hi">{s.titre}</div>
                    <div className="text-[11.5px] text-txt-mut">{s.raison}</div>
                  </div>
                </div>
              ))}
            </CaseHachuree>
          )
        })()}

        {/* B6 — ALLER PLUS LOIN : État des risques (ERP) — document officiel de la parcelle. */}
        {apl.length > 0 && <AllerPlusLoin outils={apl} />}

        {/* lignes non évaluées (donnée absente) — dites, jamais masquées. */}
        {inconnues.length > 0 && (
          <div className="flex flex-col gap-1">
            {inconnues.map((l, i) => <Line key={i} line={l} hideWeight hideDate />)}
          </div>
        )}

        {/* B7 — « N vérifications sans objet » REPLIÉ (friche recensée sans objet comprise). */}
        {(sansObjet.length > 0 || f.cartofriches?.disponible === false) && (
          <Repli compteur={sansObjet.length + (f.cartofriches?.disponible === false ? 1 : 0)}
            label={<>vérification{(sansObjet.length + (f.cartofriches?.disponible === false ? 1 : 0)) > 1 ? 's' : ''} sans objet</>}>
            <div className="flex flex-col gap-1">
              {sansObjet.map((l, i) => <Line key={i} line={l} hideWeight hideDate />)}
              {f.cartofriches?.disponible === false && (
                <div className="text-[12px] text-txt-dim"><span className="text-mint">✓</span> Friche recensée — parcelle non recensée comme friche.</div>
              )}
            </div>
          </Repli>
        )}

        {/* Source : UNE seule ligne discrète en bas de section. */}
        <div className="text-[11px] leading-snug text-txt-dim">Sources : DEAL Réunion — plans de prévention des risques (PPR) et aléas.</div>
      </div>
    </RefDrawer>
  )
}
