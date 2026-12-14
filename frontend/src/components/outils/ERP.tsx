// COCORICO-3 lot 1 — outil « ERP · état des risques » (Géorisques / ERRIAL).
//
// Le client entre une parcelle et repart avec l'état des risques officiel de Géorisques, sans aller
// sur le site. Les libellés et statuts sont ceux de Géorisques, SERVIS TELS QUELS : aucun risque
// ajouté, aucun verdict déduit. Le PDF officiel se télécharge en tâche de fond (indicateur de
// chargement de l'app, 3 tentatives côté serveur) ; en cas d'échec, le bouton devient le LIEN
// « Ouvrir l'ERP sur Géorisques » (jamais d'écran bloqué). DA de l'app (composants ui/).
import { useEffect, useState } from 'react'
import { useApp } from '../../store/useApp'
import { j, ApiError } from '../../lib/api'
import { ParcelInput } from '../ParcelInput'
import { consommerPrefillParcelle } from '../../lib/prefillParcelle'
import { useOuvrirDocument } from '../../lib/ouvrirDocument'
import { Bouton } from '../ui/Bouton'
import { Badge } from '../ui/Badge'
import { Chargement } from '../Loading'
import { iduCourt } from '../../lib/format'

interface Risque {
  cle: string; present: boolean; libelle: string
  statut_commune: string | null; statut_adresse: string | null
}
interface ErpData {
  idu: string; insee: string; disponible: boolean; url: string
  adresse: string | null; commune: string | null; code_postal?: string | null
  naturels: Risque[]; technologiques: Risque[]
}

// mention fixe sous le bouton — texte EXACT du mandat.
const MENTION = 'Document édité par Géorisques. Le vendeur ou le bailleur doit le compléter et le '
  + 'dater : il est valable 6 mois.'

function LigneRisque({ r }: { r: Risque }) {
  // statut à l'adresse en premier (le plus précis), statut commune en repli — libellés Géorisques.
  const statut = r.statut_adresse || r.statut_commune
  return (
    <div data-erp-risque data-present={r.present ? '1' : '0'}
      className="flex items-start justify-between gap-2 rounded-lg border border-line-2 bg-surface-3 px-3 py-2">
      <div className="min-w-0 flex-1">
        <div className="text-[11.5px] leading-snug text-txt">{r.libelle}</div>
        {r.present && statut && <div className="mt-0.5 text-[10.5px] leading-snug text-txt-mut">{statut}</div>}
      </div>
      <Badge ton={r.present ? 'ambre' : 'neutre'}>{r.present ? 'présent' : 'absent'}</Badge>
    </div>
  )
}

function Section({ titre, risques }: { titre: string; risques: Risque[] }) {
  if (!risques.length) return null
  const nPresents = risques.filter((r) => r.present).length
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between">
        <h3 className="text-[11px] font-medium uppercase tracking-wide text-txt-mut">{titre}</h3>
        <span className="text-[10.5px] text-txt-dim">{nPresents} présent{nPresents > 1 ? 's' : ''} · {risques.length}</span>
      </div>
      {risques.map((r) => <LigneRisque key={r.cle} r={r} />)}
    </div>
  )
}

export default function ERP() {
  const prefill = useApp((s) => s.parcelPrefill)
  const setPrefill = useApp((s) => s.setParcelPrefill)
  const focus = useApp((s) => s.focusParcelle)
  const [idu, setIdu] = useState('')
  const [data, setData] = useState<ErpData | null>(null)
  const [charge, setCharge] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [pdfEchec, setPdfEchec] = useState(false)
  const { ouvrir, enCours } = useOuvrirDocument()

  // ouvert depuis la fiche (bouton ERP de la section Risques) : s'ouvre sur SA parcelle.
  useEffect(() => {
    consommerPrefillParcelle(prefill, (i) => { setIdu(i); focus(i); }, () => setPrefill(null))
  }, [prefill])  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!idu) { setData(null); return }
    let vivant = true
    setCharge(true); setErr(null); setPdfEchec(false)
    j<ErpData>(`/outils/erp/${encodeURIComponent(idu)}`, { cache: 'no-store' })
      .then((d) => { if (vivant) { setData(d); setCharge(false) } })
      .catch((e) => {
        if (!vivant) return
        setCharge(false)
        setErr(e instanceof ApiError && e.status === 404 ? `Parcelle inconnue : ${idu}` : 'Chargement impossible.')
      })
    return () => { vivant = false }
  }, [idu])

  const telecharger = async () => {
    if (!data) return
    const base = `/outils/erp/${encodeURIComponent(data.idu)}`
    // 1er geste : le PDF OFFICIEL de Géorisques (3 essais serveur). Succès → téléchargé.
    if (!pdfEchec) {
      const ok = await ouvrir(`${base}/pdf`, 'erp-pdf', undefined, `ERP — ${data.idu}.pdf`)
      if (ok) return
      setPdfEchec(true)   // 3 essais épuisés : on bascule sur le PDF LABUSE + on affiche le lien officiel.
    }
    // Échec officiel → PDF LABUSE d'UNE page (même liste + parcelle/adresse/mention + lien), OUVERT.
    // Le lien direct « Ouvrir l'ERP sur Géorisques » reste affiché à côté (pdfEchec).
    await ouvrir(`${base}/pdf-labuse`, 'erp-pdf-labuse')
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto">
      {/* même saisie de parcelle que les autres outils */}
      <ParcelInput onPick={(i) => { setIdu(i); focus(i) }} placeholder="Adresse, parcelle (IDU) ou référence"
        withCarte grammaires={['adresse', 'cadastre']} />

      {!idu && !charge && (
        <p className="text-[11px] leading-snug text-txt-dim">
          Choisissez une parcelle : LABUSE récupère l'état des risques officiel de Géorisques à son adresse.
        </p>
      )}
      {charge && <Chargement variant="bloc" label="Lecture de Géorisques…" />}
      {err && <div className="rounded-lg border border-st-creuser/40 bg-st-creuser/10 px-3 py-2 text-[11px] leading-snug text-st-creuser">{err}</div>}

      {data && !charge && (
        <>
          <div className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2">
            <div className="font-mono text-xs text-txt-hi">{iduCourt(data.idu)}</div>
            {(data.adresse || data.commune) && (
              <div className="mt-0.5 text-[10.5px] leading-snug text-txt-mut">
                {[data.adresse, data.commune && !data.adresse?.includes(data.commune) ? data.commune : null].filter(Boolean).join(' · ')}
              </div>
            )}
          </div>

          {!data.disponible ? (
            <div data-erp-indispo className="rounded-lg border border-st-ecartee/40 bg-st-ecartee/10 px-3 py-2 text-[11px] leading-snug text-st-ecartee">
              Géorisques est indisponible pour le moment. Vous pouvez consulter l'état des risques
              directement sur le site officiel.
            </div>
          ) : (
            <>
              <Section titre="Risques naturels" risques={data.naturels} />
              <Section titre="Risques technologiques" risques={data.technologiques} />
            </>
          )}

          {/* Bouton PDF (tâche de fond, indicateur de l'app) : d'abord l'officiel ; après 3 échecs,
              le même bouton produit le PDF LABUSE d'une page, et le lien direct Géorisques s'affiche
              à côté. Jamais d'écran bloqué. */}
          <div className="flex flex-col gap-1.5">
            <Bouton niveau="primaire" ton="vert" data-erp-pdf onClick={telecharger}
              disabled={enCours === 'erp-pdf' || enCours === 'erp-pdf-labuse'} className="min-h-9 w-full">
              {enCours === 'erp-pdf'
                ? <Chargement variant="inline" label="Récupération du PDF officiel…" />
                : enCours === 'erp-pdf-labuse'
                  ? <Chargement variant="inline" label="Édition du PDF LABUSE…" />
                  : pdfEchec
                    ? 'Télécharger l’état des risques (PDF LABUSE)'
                    : 'Télécharger l’ERP officiel (PDF)'}
            </Bouton>
            {pdfEchec && (
              <a data-erp-lien-georisques href={data.url} target="_blank" rel="noreferrer noopener"
                className="flex min-h-8 w-full items-center justify-center rounded-lg border border-mint/50 bg-mint/[0.06] px-3 text-[11.5px] font-medium text-mint transition-colors duration-quick hover:bg-mint/10">
                Ouvrir l'ERP sur Géorisques ↗
              </a>
            )}
            <p className="text-[10px] leading-snug text-txt-dim">{MENTION}</p>
          </div>
        </>
      )}
    </div>
  )
}
