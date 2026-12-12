import { useState } from 'react'
import type { Estimer3Rapport, VenteMiroir } from '../../lib/api'
import type { Fiche } from '../../lib/types'
import { fmtDec, fmtEur, fmtInt, fmtM2, fmtMoisAn } from '../../lib/format'

type TypeBien = Estimer3Rapport['type_bien']

export function surfaceActe(vente: VenteMiroir) {
  const surface = vente.criteres.find(c => c.cle === 'surface')?.vente
  return typeof surface === 'number' && surface > 0 ? surface : null
}

function ecartSurfaces(v: VenteMiroir, type: TypeBien) {
  const phrases: string[] = []
  for (const cle of type === 'maison' ? ['surface', 'terrain'] : ['surface']) {
    const critere = v.criteres.find(c => c.cle === cle)
    if (!critere || typeof critere.sujet !== 'number' || typeof critere.vente !== 'number') continue
    const ecart = critere.vente - critere.sujet
    const libelle = cle === 'terrain' || type === 'terrain' ? 'de terrain' : 'habitables'
    phrases.push(ecart === 0
      ? `${fmtM2(critere.vente)} ${libelle} pour les deux biens`
      : `${fmtM2(Math.abs(ecart))} ${libelle} de ${ecart < 0 ? 'moins' : 'plus'} pour le bien vendu`)
  }
  return phrases.join(', ')
}

function questionVisite(r: Estimer3Rapport) {
  if (r.type_bien === 'terrain') return 'Où se situent l’accès, les réseaux et les éventuelles servitudes sur le plan ?'
  if (r.estimation.multi_logement || r.type_bien === 'appartement') return 'Quels sont le lot, sa surface privative, son étage et ses annexes ?'
  const dv = r.derniere_vente
  const mois = dv?.date?.match(/^(0[1-9]|1[0-2])\/(\d{4})$/)
  if (dv?.nature === 'maison' && mois && (dv.prix_eur ?? 0) >= 100) {
    return `Quels travaux avez-vous réalisés depuis la vente enregistrée sur la parcelle en ${fmtMoisAn(mois[2] + '-' + mois[1] + '-01')} ?`
  }
  return 'Quelle est la surface habitable mesurée et quels travaux pouvez-vous dater ?'
}

function lectureUrbanisme(r: Estimer3Rapport, fiche?: Fiche) {
  const zones = fiche?.reglement_plu?.zones ?? []
  if (zones.length > 1) return 'Le terrain relève de plusieurs zones du PLU · ' + zones.map(z =>
    z.zone + (z.part != null ? ' (' + fmtDec(z.part * 100, 1) + ' %)' : '')).join(', ') + '.'
  const restant = fiche?.potentiel_a_batir?.sdp_restante_m2
  if (r.type_bien === 'maison' && restant != null) {
    return restant === 0 ? 'Le scénario qui conserve le bâti ne dégage aucune surface de plancher supplémentaire.'
      : `Avec le bâti conservé, la fiche estime à ${fmtM2(restant)} le plancher supplémentaire. L’implantation reste à vérifier.`
  }
  return null
}

export function RendezVousVendeur({ rapport, fiche }: { rapport: Estimer3Rapport; fiche?: Fiche }) {
  const [premiere, seconde] = rapport.miroir?.top ?? []
  const urbanisme = lectureUrbanisme(rapport, fiche)
  const description = premiere && ecartSurfaces(premiere, rapport.type_bien)
  return <section className="rounded-lg border border-mint/30 border-l-2 border-l-mint bg-mint/[0.07] p-4">
    <p className="text-[10px] font-semibold uppercase tracking-wide text-mint">Préparer le rendez-vous</p>
    <h3 className="mt-1 text-base font-semibold text-txt-hi">Ce que vous pouvez dire au vendeur</h3>
    <p className="mt-2 text-sm leading-relaxed text-txt">
      {premiere ? <>La vente la mieux classée a été signée à <strong>{fmtEur(premiere.prix)}</strong>, à {fmtInt(premiere.distance)} m, en {fmtMoisAn(premiere.jour)}.
        {description && <> On relève {description}.</>}
        {seconde && <> La deuxième référence s’est vendue à <strong>{fmtEur(seconde.prix)}</strong>.</>}</>
        : 'Aucune vente miroir disponible pour les critères retenus. Le dossier permet de présenter les mesures de la parcelle.'}
    </p>
    {urbanisme && <p className="mt-2 text-sm leading-relaxed text-txt">{urbanisme}</p>}
    <p className="mt-3 border-t border-mint/20 pt-2 text-xs leading-relaxed text-txt-dim"><strong className="mr-2 text-mint">À demander en visite</strong>{questionVisite(rapport)}</p>
  </section>
}

export function SimulationVente({ vente }: { vente: VenteMiroir }) {
  const [taux, choisir] = useState('')
  return <details className="rounded-lg border border-line-2 bg-surface-2 p-3 text-xs text-txt-dim">
    <summary className="cursor-pointer font-semibold text-txt-hi">Que donnerait la vente de {vente.jour.slice(0, 4)} au marché actuel ?</summary>
    <p className="mt-2 leading-relaxed">L’évolution locale depuis {fmtMoisAn(vente.jour)} reste à établir. Pour simuler son effet sur les {fmtEur(vente.prix)} signés, choisissez une hypothèse.</p>
    <label className="mt-2 flex items-center gap-2">Évolution simulée
      <select value={taux} onChange={e => choisir(e.target.value)} className="rounded border border-line-2 bg-surface-3 p-1.5 text-txt-hi">
        <option value="">Choisir</option><option value="-5">−5 %</option><option value="0">0 %</option><option value="5">+5 %</option>
      </select>
    </label>
    {taux !== '' && <output className="mt-2 block text-txt-hi">Montant simulé, arrondi au millier d’euros · <strong>{fmtEur(Math.round(vente.prix * (1 + Number(taux) / 100) / 1000) * 1000)}</strong></output>}
  </details>
}
