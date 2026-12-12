import type { Fiche } from '../../lib/types'
import type { ContraintesParcelle } from '../../lib/contraintesParcelle'
import { Line, FactNote } from './primitives'
import { Lignes, Ligne, InfoI, Repli } from './formes'

export const couchesRisquesUrbanisme = new Set(['abf', 'cinquante_pas', 'sup', 'peb'])
export const couchesRisquesTerrain = new Set(['pente', 'friche'])
export function destinationContrainte(categorie: string) {
  if (/assainissement|canalisation|électri|electri|ligne.*tension/i.test(categorie)) return 'reseaux'
  if (/préemption|preemption|prescription.*plu|mixité|mixite|logements|OAP|commercial|servitude|50 pas|aéroport|ABF|EnR/i.test(categorie)) return 'urbanisme'
  return 'risques'
}
export function ContraintesDeSection({ contraintes, section }: { contraintes?: ContraintesParcelle; section: string }) {
  const alertes = contraintes?.groupes.flat().filter(a => destinationContrainte(a.categorie) === section) ?? []
  if (!alertes.length) return null
  return <Repli label="Prescriptions et sources complémentaires">
    {alertes.map((a, i) => <div key={i}><strong className="text-[12px]">{a.categorie}</strong>
      <FactNote>{a.effet}</FactNote><FactNote>{a.source}{a.date ? ` · ${a.date}` : ''}{a.part_parcelle_pct != null ? ` · ${a.part_parcelle_pct} % de la parcelle` : ''}</FactNote>
      {a.reglements?.map(url => <a key={url} href={url} target="_blank" rel="noreferrer" className="block text-[12px] text-mint">Consulter le document source ↗</a>)}
    </div>)}
  </Repli>
}
export function ControlesDeplaces({ f, section }: { f: Fiche; section: 'terrain' | 'urbanisme' }) {
  const couches = section === 'terrain' ? couchesRisquesTerrain : couchesRisquesUrbanisme
  const lignes = f.lines.filter(l => l.onglet === 'risques' && couches.has(l.layer))
  return lignes.length ? <Repli label="Contrôles et références complémentaires">{lignes.map((l,i) => <Line key={i} line={l} hideWeight hideDate />)}</Repli> : null
}

export function FricheRecensee({ f }: { f: Fiche }) { return <>        {f.cartofriches && (
          <div data-cartofriches><h4 className="ct">Friche recensée</h4>
            {f.cartofriches.disponible ? (
              <div className="flex flex-col gap-1 text-[12.5px]">
                {f.cartofriches.friches.map((fr, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <span aria-hidden className="mt-1.5 shrink-0 text-st-creuser">▲</span>
                    <div className="min-w-0 flex-1">
                      <span className="font-semibold">{fr.nom ?? 'Friche'}</span>
                      {fr.statut && <span className="text-txt-mut"> — {fr.statut}</span>}
                      {fr.surface_m2 != null && <span className="text-txt-mut"> · {fr.surface_m2.toLocaleString('fr-FR')} m² dans la source</span>}
                      {fr.rattachement === 'point_indicatif' && <div className="text-[11.5px] text-st-creuser">Localisation indicative · rattachement cadastral à confirmer</div>}
                      {!!fr.filiation?.length && <div className="mt-2 space-y-1 text-[11.5px] text-txt-mut" data-friche-filiation>
                        <div className="text-mint">Filiation cadastrale confirmée</div>
                        <div>Référence Cartofriches d’origine : {(fr.references_cadastrales ?? []).map(id => id.slice(8)).join(', ')}</div>
                        <div>Parcelles actuelles : {Array.from(new Set(fr.filiation.map(x => x.idu))).map((id, index) => <span key={id}>{index > 0 && ', '}<a className="text-mint hover:underline" href={`#idu=${id}`} title={id}>{id.slice(8)}</a></span>)}</div>
                        <div>{Array.from(new Set(fr.filiation.flatMap(x => x.etapes.map(e => e.date).filter((d): d is string => !!d)))).map(d => new Date(`${d}T12:00:00`).toLocaleDateString('fr-FR')).join(' · ')} · {fr.source_filiation}</div>
                        {!!fr.point_sur_parcelles?.length && <div>Point Cartofriches situé sur {fr.point_sur_parcelles.map(id => id.slice(8)).join(', ')}.</div>}
                        <div>Ce point ne limite pas la friche à cette parcelle. Son emprise actuelle reste à préciser.</div>
                        <details><summary className="cursor-pointer text-txt-dim">Documents de filiation</summary>{fr.filiation.map((x, j) => <div key={j}>{x.etapes.map((e, k) => <div key={k}>{e.mere} → {e.fille} · {e.nature} · n° {e.document}</div>)}</div>)}</details>
                      </div>}
                      {fr.etat && <div className="text-[11.5px] text-txt-mut">{fr.etat}</div>}
                    </div>
                  </div>
                ))}
                <div className="text-[11px] text-txt-dim">{f.cartofriches.source}</div>
              </div>
            ) : (
              <div className="text-[12px] text-txt-dim"><span className="text-mint">✓</span> Aucune friche retournée par la source.</div>
            )}
          </div>
        )}
</> }

export function ExclusionsEnr({ f }: { f: Fiche }) { return <>        {f.enr_exclue_toiture && (
          <div data-enr-exclue><Lignes>
            {f.enr_exclue_toiture.disponible
              ? f.enr_exclue_toiture.zones.filter((zone, index, zones) => zones.findIndex(other => other.libelle === zone.libelle && other.gestionnaire === zone.gestionnaire) === index).map((zn, i) => (
                <Ligne key={i} ton="ambre"
                  label={<>EnR au sol interdites (APER)<InfoI aria="Sur l'exclusion EnR" tip={`Photovoltaïque/ombrière au sol exclu ; en toiture non concerné. ${f.enr_exclue_toiture!.source}`} /></>}
                  valeur={<>{zn.libelle ?? 'zone exclue'}{zn.gestionnaire ? <small> · {zn.gestionnaire}</small> : null}</>} />
              ))
              : <Ligne ton="gris"
                  label={<>EnR au sol (APER)<InfoI aria="Sur l'exclusion EnR" tip="Zone d'exclusion des EnR au sol — sauf toiture." /></>}
                  valeur="aucune zone retournée · couverture à vérifier" />}
          </Lignes></div>
        )}
</> }

export function LignesElectriques({ f }: { f: Fiche }) { return <><Lignes>              {f.proximites?.ligne_ht && (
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
</Lignes></> }
