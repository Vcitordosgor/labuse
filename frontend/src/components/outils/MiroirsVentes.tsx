import { useState } from 'react'
import { fmtDate, fmtEur, fmtInt } from '../../lib/format'
import { surfaceActe } from './RendezVousVendeur'
import { useQuery } from '@tanstack/react-query'
import { getImplantationMiroir, type Miroir } from '../../lib/api'

const nombre = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 })
const val = (v: string | number | null) => v == null ? 'Inconnu' : typeof v === 'number' ? nombre.format(v) : v
const dateFR = (d: string) => d.split('-').reverse().join('/')

function Implantation({ idu }: { idu: string }) {
  const [ouvert, ouvrir] = useState(false)
  const q = useQuery({ queryKey: ['miroir-implantation', idu], queryFn: () => getImplantationMiroir(idu), enabled: ouvert })
  const r = q.data
  return <div className="mt-2">
    <button className="text-mint underline" onClick={() => ouvrir(!ouvert)} aria-expanded={ouvert}>
      {ouvert ? 'Masquer la mesure' : 'Examiner l’implantation et le passage'} · {idu.slice(-6)}
    </button>
    {ouvert && (q.isError ? <p>Mesure indisponible.</p> : !r ? <p>Calcul de l’enveloppe et du relief…</p> :
      r.motif ? <p>{r.motif}</p> : <div className="mt-1 leading-relaxed">
        <p>Enveloppe réglementaire d’un seul tenant · {val(r.tenant ?? null)} m²</p>
        <p>Replat contigu dans l’enveloppe · {val(r.replat ?? null)} m²</p>
        <p>Distance du replat au bord côté voie · {val(r.distance ?? null)} m</p>
        <p>Passage géométrique de 3 m · {r.passage_3m == null ? 'À confirmer' : r.passage_3m ? 'Possible dans le contour' : 'Non trouvé'}</p>
        <p>Passage géométrique de 5 m · {r.passage_5m == null ? 'À confirmer' : r.passage_5m ? 'Possible dans le contour' : 'Non trouvé'}</p>
        <p className="text-txt-mut">Pente ≤ 12° · maille du relief {val(r.maille ?? null)} m. Portail, obstacles et droit de passage à confirmer.</p>
      </div>)}
    {ouvert && r && <div className="mt-1 leading-relaxed">
      {r.ppr_date && <p>PPR communal approuvé le {dateFR(r.ppr_date)} · {val(r.ppr_interdit_pct ?? null)} % du terrain en zone interdite ou non classée, {val(r.ppr_bleu_pct ?? null)} % en zone bleue.</p>}
      {r.bruit && <p>Secteur de bruit routier cartographié · {r.bruit}.</p>}
      {r.filiation?.meres?.map(v=><p key={v.idu}>Parcelle mère documentée par la DGFiP · {v.idu} {v.date && ' · '+dateFR(v.date)}</p>)}
      {r.filiation?.filles?.map(v=><p key={v.idu}>Parcelle fille documentée par la DGFiP · {v.idu} {v.date && ' · '+dateFR(v.date)}</p>)}
      <p className="text-txt-mut">Possibilité de division future à documenter.</p>
    </div>}
  </div>
}

export function MiroirsVentes({ m, idu, type, ecartees, toggle }: {
  m: Miroir; idu: string; type: string; ecartees: Set<string>; toggle: (mid: string) => void
}) {
  const terrain = type === 'terrain'
  return <section className="rounded-lg border border-line-2 bg-surface-2 p-3 text-xs text-txt-dim">
    <h3 className="text-sm font-semibold text-txt-hi">Ventes miroir</h3>
    <p className="mt-1">{m.top.length} présentée{m.top.length > 1 ? 's' : ''} sur {m.actives} vente{m.actives > 1 ? 's' : ''} examinée{m.actives > 1 ? 's' : ''} après exclusions · prix signés DVF.</p>
    {terrain && <>
      <p className="mt-1">Terrains à bâtir identifiés dans DVF · même commune, à moins de 3 km · {m.debut && dateFR(m.debut)} au {m.fin && dateFR(m.fin ?? '')}.</p>
      <p className="mt-2"><strong>{m.proches} vente(s) de profil proche</strong> · même quartier INSEE et même zonage actuel, surface de 80 à 125 % de la vôtre et pente à 3° près. {m.incomplets} profil(s) incomplet(s).</p>
      <Implantation idu={idu} />
    </>}
    {m.top.map((v, index) => {
      const ecart = v.criteres.find(c => c.nom === v.difference)
      const communs = v.criteres.filter(c => c.points != null && c.points > 0 && c.poids > 0 && c.sujet != null && c.vente != null && !['date', 'distance'].includes(c.cle))
        .sort((a,b) => (b.points!/b.poids) - (a.points!/a.poids)).slice(0,2)
      const surface = surfaceActe(v)
      return <details key={v.mid} open={index === 0} className="mt-2 rounded-md border border-line-2 bg-surface-3 px-2.5 py-2">
      <summary className="cursor-pointer">
        <strong className="mr-2 text-base text-txt-hi">{fmtEur(v.prix)}</strong>
        <span className="font-semibold text-mint">{fmtInt(v.score)}/100</span> de ressemblance
        <span className="mt-1 block text-txt-dim">{fmtDate(v.jour)} · {v.idu.slice(-6, -4)} {v.idu.slice(-4)} · {fmtInt(v.distance)} m{v.lieu && ' · ' + v.lieu}</span>
      </summary>
      <p className="mt-2 font-medium text-mint">{index === 0 ? 'Miroir principal · meilleur score de ressemblance documentée' : 'Autre vente ressemblante'}</p>
      {surface != null && <p className="mt-1">{fmtInt(v.prix / surface)} €/m² {terrain ? 'de terrain' : 'habitable'} à la vente · {fmtInt(surface)} m²</p>}
      {communs.length > 0 && <p>Ce qui rapproche les deux biens · {communs.map(c => c.nom+' · '+val(c.sujet)+' / '+val(c.vente)).join(' ; ')}</p>}
      {ecart && <p>Principale différence · {ecart.nom} · votre bien {val(ecart.sujet)}, vente {val(ecart.vente)}</p>}
      <details className="mt-2"><summary className="cursor-pointer text-txt-hi">Détail des critères et de l’acte</summary>
      <p className="mt-2 text-txt-mut">Les critères inconnus restent à confirmer. Ce classement décrit la ressemblance sur les informations disponibles.</p>
      <p className="mt-2">Acte DVF {v.mid} · parcelle {v.idu}</p>

      <table className="mt-2 w-full text-left text-[11px]"><thead><tr><th>Critère</th><th>Votre bien</th><th>Vente</th><th>Points</th></tr></thead>
        <tbody>{v.criteres.map(c => <tr key={c.cle} className="border-t border-line-2">
          <td className="py-1 pr-1">{c.nom}</td><td>{val(c.sujet)}</td><td>{val(c.vente)}</td><td>{val(c.points)} / {c.poids}</td>
        </tr>)}</tbody></table>
      <p className="mt-1">{v.documente} points documentables sur 100. Une donnée inconnue n’apporte aucun point. Pondérations descriptives proposées.</p>
      {terrain && <><p className="mt-1">Cadastre, PLU et relief actuels · pente du replat ≤ 12° · maille {val(v.maille ?? null)} m. Configuration à la date de l’acte à vérifier.</p><Implantation idu={v.idu}/></>}
      </details>
      <button className="mt-2 underline" onClick={() => toggle(v.mid)}>Écarter cet acte</button>
    </details>})}
    {terrain && m.prix_scenario != null && <p className="mt-3">Simulation sur les {m.references_scenario?.length} terrains sélectionnés par surface, distance et date · <strong>{nombre.format(m.prix_scenario)} €</strong>. Sa précision reste à valider.</p>}
    {terrain && m.references_scenario?.length ? <details className="mt-1"><summary className="cursor-pointer">Actes du calcul simulé</summary>
      {m.references_scenario.map(mid => <button key={mid} className="block underline" onClick={()=>toggle(mid)}>{mid} · écarter</button>)}</details> : null}
    {ecartees.size > 0 && <div className="mt-2"><strong>Actes écartés</strong>{[...ecartees].map(mid=><button key={mid} className="ml-2 underline" onClick={()=>toggle(mid)}>{mid} · réintégrer</button>)}</div>}
    <a className="mt-2 inline-block text-mint underline" href="https://explore.data.gouv.fr/fr/immobilier" target="_blank" rel="noreferrer">Consulter les ventes DVF</a>
  </section>
}
