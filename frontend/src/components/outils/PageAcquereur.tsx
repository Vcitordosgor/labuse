// PAGE-ACQUEREUR-1 — « Page acquéreur » (et sa variante « Page vendeur »).
//
// Document THÈME CLAIR, à montrer ou imprimer pour un client. Tout vient de l'endpoint
// /outils/page-acquereur/{idu}. RIEN d'inventé : une donnée absente est DITE, jamais remplacée
// par un chiffre. La page NE MONTRE JAMAIS le propriétaire, le score/classement LABUSE, ni une
// image de maison inventée (mandat §5). Le « vu du ciel » se pose sur la photo aérienne IGN de
// l'app ; à défaut, fond neutre avec voisins et rue.
import { useEffect, useMemo, useState } from 'react'
import { useApp } from '../../store/useApp'
import { j, ApiError } from '../../lib/api'
import { vuDuCiel, volume, scenarioVolume, pointsToStr, type GabaritGeo, type Shape, type Label } from '../../lib/pageAcquereurGeo'

const C = {
  ink: '#14201A', dim: '#5B6B62', line: '#DCE3DD', paper: '#FFFFFF', wash: '#F4F6F3',
  green: '#15803D', greenBg: '#DCFCE7', amber: '#B45309', amberBg: '#FEF3C7',
  warnBg: '#FFFBEB', warnLine: '#F3E3B5', okBg: '#F0FDF4', okLine: '#BBF7D0',
  dark: '#0B0F0D', darkTxt: '#E8ECEA', mint: '#4ADE80',
}
const MONO = "'JetBrains Mono', ui-monospace, monospace"
const SANS = 'Inter, system-ui, sans-serif'

interface Carte { cle: string; titre: string; valeur: string; unite: string; sous_titre: string }
interface Demarche { regime: 'dp' | 'permis'; architecte: boolean; total_m2: number | null; total_inconnu: boolean; source_regime: string; source_architecte: string }
interface Taxe { eur: number | null; formule: string | null; taux_manquant: boolean; message: string | null }
interface Scenario { cle: string; titre: string; sous_titre: string; surface_m2: number; visible: boolean; raison_masque: string | null; demarche: Demarche; taxe?: Taxe }
interface Regle { label: string; valeur: string; article: string | null }
interface AVerif { titre: string; detail: string }
interface Compte { configure: boolean; raison_sociale: string; coordonnees: string; mention: string; email: string | null; nom: string | null; telephone: string | null; courriel: string | null; has_logo: boolean; logo_data_uri: string | null }
export interface PageAcq {
  idu: string; commune: string; insee: string; zone_lib: string | null; zone_fam: string | null
  variante: 'maison' | 'terrain'
  surface_cadastre_m2: number | null; surface_mesuree_m2: number | null
  sdp_residuelle_m2: number | null; sdp_note: string | null; pct_potentiel: number | null
  sdp_existante_m2: number | null; sous_densite: boolean | null; marge_hauteur_m: number | null
  niveaux: string | null
  gabarit: GabaritGeo & { status?: string; zoneImplantationM2?: number | null }
  bati: { emprise_m2: number | null; hauteur_faitage_m: number | null }
  cartes: Carte[]; scenarios: Scenario[]; note_sol: string | null; regles_plu: Regle[]; a_verifier: AVerif[]
  etude_teaser: boolean; reglement_url: string | null
  marche_local: { type_bien: string; label: string; prix_m2: number; n: number; fenetre: string | null }[]
  taxe_meta: { annee: number; valeur_forfaitaire_m2: number; taux_communal_pct: number | null; taux_departemental_pct: number | null; url: string }
  plu_revision: { prescrit_le?: string; procedure?: string } | null
  marche: any; compte: Compte; avert_zone_non_calibree: string | null
}

const num = (n: number) => (Math.abs(n - Math.round(n)) < 0.05 ? String(Math.round(n)) : String(n).replace('.', ','))
const eur = (n: number) => Math.round(n).toLocaleString('fr-FR')
// surface « à la française » : séparateur de milliers ; en hectares au-delà de 10 000 m².
const fmtSurf = (m2: number): string => (m2 >= 10_000 ? `${(m2 / 10_000).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} ha` : `${Math.round(m2).toLocaleString('fr-FR')} m²`)
const fr = (iso?: string | null): string => {
  if (!iso) return ''
  const p = String(iso).slice(0, 10).split('-')
  return p.length === 3 ? `${p[2]}/${p[1]}/${p[0]}` : String(iso)
}
const AUJOURD = () => fr(new Date().toISOString())

// ───────────────────────────────────────────────────────────────────────────────────────────
export default function PageAcquereur() {
  const prefill = useApp((s) => s.parcelPrefill)
  const setPrefill = useApp((s) => s.setParcelPrefill)
  const setModule = useApp((s) => s.setModule)
  const [idu, setIdu] = useState('')
  const [saisie, setSaisie] = useState('')
  const [data, setData] = useState<PageAcq | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [charge, setCharge] = useState(false)
  const [mode, setMode] = useState<'acquereur' | 'vendeur'>('acquereur')
  const [tel, setTel] = useState(false)

  useEffect(() => { if (prefill) { setIdu(prefill); setSaisie(prefill); setPrefill(null) } }, [prefill, setPrefill])

  useEffect(() => {
    if (!idu) { setData(null); return }
    let vivant = true
    setCharge(true); setErr(null)
    j<PageAcq>(`/outils/page-acquereur/${encodeURIComponent(idu)}`, { cache: 'no-store' })
      .then((d) => { if (vivant) { setData(d); setCharge(false) } })
      .catch((e) => {
        if (!vivant) return
        setCharge(false)
        setErr(e instanceof ApiError && e.status === 404 ? `Parcelle inconnue : ${idu}` : 'Chargement impossible.')
      })
    return () => { vivant = false }
  }, [idu])

  const lancer = () => { const v = saisie.trim().toUpperCase(); if (v) setIdu(v) }
  const imprimer = () => {
    const el = document.querySelector('[data-print-root]') as HTMLElement | null
    if (!el) { window.print(); return }
    const w = window.open('', '_blank', 'width=900,height=1200')
    if (!w) { window.print(); return }
    w.document.write(
      `<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Page acquéreur — ${idu}</title>`
      + '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">'
      + '<style>body{margin:0;background:#fff;font-family:Inter,system-ui,sans-serif}@page{margin:10mm}'
      + '[data-no-print]{display:none!important}</style></head><body>'
      + el.outerHTML + '</body></html>')
    w.document.close(); w.focus()
    setTimeout(() => { try { w.print() } catch { /* fenêtre fermée */ } }, 450)
  }

  return (
    <div data-outil="page-acquereur" style={{ position: 'absolute', inset: 0, background: '#E9ECE8', overflow: 'auto', fontFamily: SANS }}>
      <style>{PRINT_CSS}</style>
      <BarreOutils {...{ mode, setMode, tel, setTel, data, setModule, saisie, setSaisie, lancer, imprimer }} />
      <div style={{ padding: '16px 16px 48px' }}>
        {err && <Bandeau texte={err} />}
        {charge && <Bandeau texte="Chargement…" />}
        {!idu && !charge && <Invite />}
        {data && !charge && (
          <div data-print-root style={{ maxWidth: tel ? 390 : 820, margin: '0 auto', background: C.paper, color: C.ink, fontSize: 14, lineHeight: 1.45, boxSizing: 'border-box', boxShadow: '0 1px 3px rgba(0,0,0,0.08)' }}>
            {mode === 'acquereur' ? <Acquereur d={data} tel={tel} /> : <Vendeur d={data} />}
          </div>
        )}
      </div>
    </div>
  )
}

function BarreOutils({ mode, setMode, tel, setTel, data, setModule, saisie, setSaisie, lancer, imprimer }: any) {
  return (
    <div data-no-print style={{ position: 'sticky', top: 0, zIndex: 5, display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center', padding: '10px 16px', background: '#0A0C0B', borderBottom: '1px solid #1b241f' }}>
      <button onClick={() => setModule(null)} style={btn(false)}>← Outils</button>
      <input value={saisie} onChange={(e) => setSaisie(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && lancer()}
        placeholder="Référence cadastrale (IDU)" style={{ flex: '0 1 240px', height: 30, padding: '0 10px', borderRadius: 6, border: '1px solid #2a332e', background: 'transparent', color: '#E8ECEA', fontFamily: MONO, fontSize: 12 }} />
      <button onClick={lancer} style={btn(true)}>Charger</button>
      <div style={{ flex: '1 1 auto' }} />
      <Seg a="Acquéreur" b="Vendeur" v={mode === 'acquereur' ? 'a' : 'b'} on={(x: string) => setMode(x === 'a' ? 'acquereur' : 'vendeur')} />
      <Seg a="Ordinateur" b="Téléphone" v={tel ? 'b' : 'a'} on={(x: string) => setTel(x === 'b')} />
      <button onClick={imprimer} disabled={!data} style={btn(true, !data)}>Imprimer / PDF</button>
    </div>
  )
}
const btn = (fill: boolean, dis = false) => ({ height: 30, padding: '0 12px', borderRadius: 6, border: '1px solid ' + (fill ? '#15803D' : '#2a332e'), background: fill ? '#15803D' : 'transparent', color: fill ? '#fff' : '#C3CBC7', fontSize: 12, fontWeight: 600, cursor: dis ? 'default' : 'pointer', opacity: dis ? 0.5 : 1 } as const)
function Seg({ a, b, v, on }: any) {
  return (
    <div style={{ display: 'flex', border: '1px solid #2a332e', borderRadius: 6, overflow: 'hidden' }}>
      {[['a', a], ['b', b]].map(([k, lbl]) => (
        <button key={k} onClick={() => on(k)} style={{ height: 30, padding: '0 10px', border: 'none', background: v === k ? '#15803D' : 'transparent', color: v === k ? '#fff' : '#9AA6A0', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>{lbl}</button>
      ))}
    </div>
  )
}
function Bandeau({ texte }: { texte: string }) {
  return <div style={{ maxWidth: 820, margin: '0 auto 12px', padding: '10px 14px', background: C.paper, border: `1px solid ${C.line}`, borderRadius: 6, color: C.dim, fontSize: 13 }}>{texte}</div>
}
function Invite() {
  return (
    <div style={{ maxWidth: 560, margin: '48px auto', padding: 24, background: C.paper, border: `1px solid ${C.line}`, borderRadius: 8, textAlign: 'center' }}>
      <div style={{ fontWeight: 700, fontSize: 18, color: C.ink }}>Page acquéreur</div>
      <p style={{ color: C.dim, fontSize: 14, marginTop: 8 }}>Collez la référence cadastrale (IDU) de la parcelle choisie dans la barre ci-dessus, puis « Charger ». La page se remplit seule à partir des données LABUSE.</p>
    </div>
  )
}

// ── briques communes ─────────────────────────────────────────────────────────────────────
function EnTete({ d, titre }: { d: PageAcq; titre: string }) {
  return (
    <div style={{ background: C.dark, color: C.darkTxt, padding: '14px 32px', display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
      <div style={{ fontWeight: 700, letterSpacing: '0.04em' }}>LA<span style={{ color: C.mint }}>BUSE</span></div>
      <div style={{ flex: '1 1 auto', fontSize: 12, color: '#9AA6A0', letterSpacing: '0.08em', textTransform: 'uppercase' }}>{titre}</div>
      <div style={{ fontFamily: MONO, fontSize: 12, color: '#C3CBC7' }}>{d.idu}</div>
    </div>
  )
}
function SousTitreZone({ d }: { d: PageAcq }) {
  const surf = d.surface_cadastre_m2 != null ? `${fmtSurf(d.surface_cadastre_m2)} au cadastre` : ''
  const zone = d.zone_lib ? `zone ${d.zone_lib}` : ''
  return <div style={{ fontSize: 13, color: C.dim }}>{[d.commune, surf, zone].filter(Boolean).join(' · ')}</div>
}
function Cartes({ cartes }: { cartes: Carte[] }) {
  if (!cartes.length) return null
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14 }}>
      {cartes.map((c) => (
        <div key={c.cle} style={{ flex: '1 1 220px', minWidth: 0, border: `1px solid ${C.line}`, borderTop: `3px solid ${C.green}`, borderRadius: 6, padding: 16, background: C.paper, display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: C.green }}>{c.titre}</div>
          <div style={{ fontFamily: MONO, fontSize: 30, fontWeight: 500, color: C.ink, lineHeight: 1.15 }}>{c.valeur}<span style={{ fontSize: 15, color: C.dim }}> {c.unite}</span></div>
          <div style={{ fontSize: 13, color: C.dim }}>{c.sous_titre}</div>
        </div>
      ))}
    </div>
  )
}
function Section({ sur, titre, children }: { sur: string; titre?: string; children: any }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: C.dim }}>{sur}</div>
      {titre && <div style={{ fontSize: 20, fontWeight: 600, color: C.ink }}>{titre}</div>}
      {children}
    </div>
  )
}
function Legende({ items }: { items: [string, string][] }) {
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px 16px', paddingTop: 8 }}>
      {items.map(([col, lbl]) => (
        <span key={lbl} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: C.dim }}>
          <span style={{ width: 12, height: 12, borderRadius: 2, background: col }} />{lbl}
        </span>
      ))}
    </div>
  )
}
function Formes({ shapes, labels }: { shapes: Shape[]; labels?: Label[] }) {
  return (
    <>
      {shapes.map((s, i) => s.line
        ? <polyline key={i} points={pointsToStr(s.points)} fill="none" stroke={s.stroke} strokeWidth={s.width ?? 2} strokeOpacity={s.opacity ?? 1} strokeLinejoin="round" strokeLinecap="round" />
        : <polygon key={i} points={pointsToStr(s.points)} fill={s.fill} fillOpacity={s.opacity ?? 1} stroke={s.stroke} strokeWidth={s.width ?? (s.kind === 'parcelle' ? 2.5 : (s.kind === 'bati' ? 1.6 : 1))} strokeDasharray={s.dash} strokeLinejoin="round" />)}
      {(labels || []).map((l, i) => {
        const sz = l.size ?? 11
        if (l.pill) {
          const pw = l.text.length * sz * 0.62 + 12, ph = sz + 9
          return (
            <g key={'l' + i} transform={`translate(${l.x} ${l.y})${l.rotate ? ` rotate(${l.rotate})` : ''}`}>
              <rect x={-pw / 2} y={-ph / 2} width={pw} height={ph} rx={ph / 2} fill="#0B0F0D" fillOpacity={0.82} />
              <text x={0} y={0} fontSize={sz} fontWeight={600} fill="#FFFFFF" fontFamily={MONO} textAnchor="middle" dominantBaseline="central">{l.text}</text>
            </g>
          )
        }
        return (
          <text key={'l' + i} x={l.x} y={l.y} fontSize={sz} fontWeight={600} fill={l.color || '#14201A'} fontFamily={MONO} textAnchor={(l.anchor as any) || 'middle'}
            transform={l.rotate ? `rotate(${l.rotate} ${l.x} ${l.y})` : undefined}
            style={{ paintOrder: 'stroke', stroke: l.color === '#FFFFFF' ? '#0B0F0D' : '#FFFFFF', strokeWidth: 3 }}>{l.text}</text>
        )
      })}
    </>
  )
}
function reculRue(d: PageAcq): number | null {
  const r = d.regles_plu.find((x) => x.label === 'Distance à la rue')
  if (!r) return null
  const m = /(\d+(?:[.,]\d+)?)/.exec(r.valeur)
  return m ? parseFloat(m[1].replace(',', '.')) : null
}
function VuDuCiel({ d }: { d: PageAcq }) {
  const [sansPhoto, setSansPhoto] = useState(false)
  const { shapes, labels, w, h } = useMemo(() => vuDuCiel({ ...(d.gabarit as GabaritGeo), reculRueM: reculRue(d) }), [d])
  if (!shapes.length) return null
  const fond = `/outils/page-acquereur/${encodeURIComponent(d.idu)}/fond.jpg`
  return (
    <Section sur="Vu du ciel">
      <div style={{ border: `1px solid ${C.line}`, borderRadius: 6, overflow: 'hidden', background: '#E7ECE5' }}>
        <svg viewBox={`0 0 ${w} ${h}`} width="100%" style={{ display: 'block' }} role="img">
          {!sansPhoto && <image href={fond} x={0} y={0} width={w} height={h} preserveAspectRatio="xMidYMid slice" onError={() => setSansPhoto(true)} />}
          {sansPhoto && <rect width={w} height={h} fill="#E7ECE5" />}
          <Formes shapes={shapes} labels={labels} />
        </svg>
      </div>
      <Legende items={[['#4ADE80', 'Zone où l’on peut construire'], ['#F5D547', 'Bandes à laisser libres'], ['#C2BCAE', 'Bâtiments voisins']]} />
      <div style={{ fontSize: 12, color: C.dim }}>Le contour blanc est la limite du terrain, posée sur la photo aérienne de l’IGN et les reculs du PLU.</div>
    </Section>
  )
}
// le gabarit géométrique + la hauteur du bâti (servie à la RACINE, pas dans `gabarit`) : les
// projections volume/vignette en ont besoin pour extruder la maison actuelle.
function geoAvecBati(d: PageAcq): GabaritGeo {
  return { ...(d.gabarit as GabaritGeo), bati: { hauteur_faitage_m: d.bati?.hauteur_faitage_m ?? null } }
}
function Volume({ d, note, sur = 'Dans la rue, en volume' }: { d: PageAcq; note: string; sur?: string }) {
  const { shapes, labels, w, h } = useMemo(() => volume(geoAvecBati(d)), [d])
  if (!shapes.length) return null
  return (
    <Section sur={sur}>
      <div style={{ border: `1px solid ${C.line}`, borderRadius: 6, overflow: 'hidden', background: C.wash }}>
        <svg viewBox={`0 0 ${w} ${h}`} width="100%" style={{ display: 'block' }} role="img"><Formes shapes={shapes} labels={labels} /></svg>
      </div>
      <Legende items={[['#4ADE80', 'Volume autorisé par le PLU'], ['#A7AFA9', 'Maison actuelle'], ['#CDD3CE', 'Bâtiments voisins'], ['#FDF3B4', 'Le terrain']]} />
      <div style={{ fontSize: 12, color: C.dim }}>{note}</div>
    </Section>
  )
}
function ReglesPlu({ d, compact = false }: { d: PageAcq; compact?: boolean }) {
  if (!d.regles_plu.length) return null
  return (
    <div>
      <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: C.dim, paddingBottom: 8 }}>
        Les règles du PLU de {d.commune}{d.zone_lib ? `, zone ${d.zone_lib}` : ''}
      </div>
      {d.regles_plu.map((r, i) => (
        // compact (téléphone) : l'article passe À LA LIGNE pour ne jamais être coupé à droite.
        <div key={i} style={{ display: 'flex', flexWrap: compact ? 'wrap' : 'nowrap', alignItems: 'baseline', gap: compact ? '2px 10px' : 12, padding: '10px 0', borderTop: `1px solid ${C.line}` }}>
          <div style={{ flex: '1 1 auto', fontSize: 14, color: C.ink }}>{r.label}</div>
          <div style={{ fontFamily: MONO, fontSize: 14, color: C.ink, whiteSpace: 'nowrap' }}>{r.valeur}</div>
          {r.article && <div style={{ flex: compact ? '1 1 100%' : '0 0 140px', fontSize: 12, color: C.dim, textAlign: 'right' }}>{r.article}</div>}
        </div>
      ))}
      <div style={{ borderTop: `1px solid ${C.line}` }} />
    </div>
  )
}
function AVerifier({ items, titre = 'À vérifier avant d’acheter' }: { items: AVerif[]; titre?: string }) {
  if (!items.length) return null
  return (
    <div style={{ background: C.warnBg, border: `1px solid ${C.warnLine}`, borderRadius: 6, padding: '14px 16px 6px' }}>
      <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: C.amber, paddingBottom: 8 }}>{titre}</div>
      {items.map((a, i) => (
        <div key={i} style={{ display: 'flex', gap: 10, padding: '10px 0', borderTop: `1px solid ${C.warnLine}` }}>
          <span style={{ flex: '0 0 8px', height: 8, marginTop: 6, borderRadius: 999, background: C.amber }} />
          <div><div style={{ fontSize: 14, fontWeight: 600, color: C.ink }}>{a.titre}</div>{a.detail && <div style={{ fontSize: 13, color: C.dim }}>{a.detail}</div>}</div>
        </div>
      ))}
    </div>
  )
}
function LienReglement({ d }: { d: PageAcq }) {
  if (!d.reglement_url) return null
  return <a href={d.reglement_url} target="_blank" rel="noreferrer" style={{ fontSize: 13, fontWeight: 600, color: C.green, textDecoration: 'none' }}>Voir le règlement du PLU →</a>
}
function MarcheBloc({ d }: { d: PageAcq }) {
  const lignes = marcheLignes(d)
  if (!lignes.length) return null
  return (
    <div>
      <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: C.dim, paddingBottom: 8 }}>Le marché autour</div>
      {lignes.slice(0, 5).map((l, i) => (
        <div key={i} style={{ display: 'flex', alignItems: 'baseline', gap: 12, padding: '10px 0', borderTop: `1px solid ${C.line}` }}>
          <div style={{ flex: '1 1 auto' }}><div style={{ fontSize: 14, color: C.ink }}>{l.label}</div>{l.sous && <div style={{ fontSize: 12, color: C.dim }}>{l.sous}</div>}</div>
          {l.valeur && <div style={{ fontFamily: MONO, fontSize: 15, color: C.ink, whiteSpace: 'nowrap' }}>{l.valeur}</div>}
        </div>
      ))}
      <div style={{ borderTop: `1px solid ${C.line}` }} />
    </div>
  )
}
function marcheLignes(d: PageAcq): { label: string; sous: string; valeur: string }[] {
  // Prix médians DVF AUTOUR de la parcelle (secteur cadastral), par type de bien. Pour une maison,
  // la maison vient d'abord ; pour un terrain, le terrain d'abord. Rien si la donnée manque.
  const ordre = d.variante === 'maison' ? ['maison', 'appartement', 'terrain'] : ['terrain', 'maison', 'appartement']
  const rows = [...(d.marche_local || [])].sort((a, b) => ordre.indexOf(a.type_bien) - ordre.indexOf(b.type_bien))
  return rows.map((r) => ({
    label: r.label,
    sous: `prix médian · ${r.n} vente${r.n > 1 ? 's' : ''}${r.fenetre ? ` · ${r.fenetre}` : ''}`,
    valeur: `${eur(r.prix_m2)} €/m²`,
  }))
}
function TeaserEtude({ d }: { d: PageAcq }) {
  if (!d.etude_teaser) return null
  return (
    <div style={{ border: `1px solid ${C.okLine}`, background: C.okBg, borderRadius: 6, padding: '14px 16px', display: 'flex', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
      <div style={{ flex: '1 1 300px' }}>
        <div style={{ fontSize: 14, fontWeight: 600, color: C.ink }}>Une étude de faisabilité LABUSE est disponible sur demande</div>
        <div style={{ fontSize: 13, color: C.dim }}>Plan masse et nombre de logements possibles sur ce terrain, dessinés et contrôlés.</div>
      </div>
      <LienReglement d={d} />
    </div>
  )
}
function PiedDePage({ d, mention }: { d: PageAcq; mention: string }) {
  const c = d.compte
  const nom = c.raison_sociale || c.nom || ''
  const coord = c.coordonnees || c.email || ''
  return (
    <div style={{ display: 'flex', gap: 16, alignItems: 'center', borderTop: `1px solid ${C.line}`, paddingTop: 16, flexWrap: 'wrap' }}>
      {c.logo_data_uri
        ? <img src={c.logo_data_uri} alt="" style={{ width: 44, height: 44, borderRadius: 999, objectFit: 'cover' }} />
        : <div style={{ width: 44, height: 44, borderRadius: 999, border: '1px dashed #AEB7B0', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, color: C.dim }}>logo</div>}
      <div style={{ flex: '1 1 220px' }}>
        {nom ? <>
          <div style={{ fontSize: 14, fontWeight: 600 }}>{nom}</div>
          <div style={{ fontSize: 13, color: C.dim }}>{[coord, c.mention].filter(Boolean).join(' · ')}</div>
        </> : <div style={{ fontSize: 13, color: C.dim }}>Renseignez votre marque (nom, agence, téléphone, courriel, logo) dans « Mon compte » : elle s’imprimera ici.</div>}
      </div>
      <div style={{ fontSize: 12, color: C.dim, maxWidth: 330 }}>{mention}</div>
    </div>
  )
}
const MENTION_ACQ = `Document d’information établi le ${AUJOURD()} à partir du PLU en vigueur et de données publiques. Ce n’est ni une autorisation de construire, ni un projet d’architecte.`
const MENTION_VEND = `Document d’information établi le ${AUJOURD()} à partir du PLU en vigueur et de données publiques. Ce n’est ni une estimation, ni une autorisation de construire.`

function badge(txt: string, fort: boolean) {
  return <span style={{ display: 'inline-flex', alignItems: 'center', height: 24, padding: '0 10px', borderRadius: 999, fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap', background: fort ? C.amberBg : C.greenBg, color: fort ? C.amber : C.green }}>{txt}</span>
}
function Vignette({ d, cle }: { d: PageAcq; cle: string }) {
  const { shapes, w, h } = useMemo(() => scenarioVolume(geoAvecBati(d), cle), [d, cle])
  if (!shapes.length) return null
  return (
    <div style={{ background: C.wash, borderBottom: `1px solid ${C.line}`, borderRadius: '6px 6px 0 0', padding: 8 }}>
      <svg viewBox={`0 0 ${w} ${h}`} width="100%" style={{ display: 'block', maxWidth: 230, margin: '0 auto' }} role="img"><Formes shapes={shapes} /></svg>
    </div>
  )
}
function Scenarios({ d }: { d: PageAcq }) {
  const vis = d.scenarios.filter((s) => s.visible)
  const vf = d.taxe_meta.valeur_forfaitaire_m2, tc = d.taxe_meta.taux_communal_pct, td = d.taxe_meta.taux_departemental_pct
  if (!vis.length && !d.note_sol) return null
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <Section sur="Façons d’agrandir" titre="Ce que ça donne, et ce qu’il faut prévoir"><span /></Section>
      {d.note_sol && <div style={{ fontSize: 13, color: C.dim, background: C.wash, border: `1px solid ${C.line}`, borderRadius: 6, padding: '10px 14px' }}>{d.note_sol}</div>}
      {vis.length > 0 && <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14 }}>
        {vis.map((s) => {
          const permis = s.demarche.regime === 'permis'
          return (
            <div key={s.cle} style={{ flex: '1 1 220px', minWidth: 0, border: `1px solid ${C.line}`, borderRadius: 6, background: C.paper, display: 'flex', flexDirection: 'column' }}>
              <Vignette d={d} cle={s.cle} />
              <div style={{ display: 'flex', flexDirection: 'column', padding: '14px 16px 16px', gap: 8 }}>
              <div style={{ fontSize: 15, fontWeight: 600, color: C.ink }}>{s.titre}</div>
              <div style={{ fontFamily: MONO, fontSize: 24, fontWeight: 500, color: C.ink, lineHeight: 1.1 }}>+ {Math.round(s.surface_m2)}<span style={{ fontSize: 14, color: C.dim }}> m²</span></div>
              <div style={{ fontSize: 13, color: C.dim }}>{s.sous_titre}</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {permis ? badge('Permis de construire', true) : badge('Déclaration préalable', false)}
                {s.demarche.architecte ? badge('Architecte obligatoire', true) : (!permis && badge('Sans architecte', false))}
              </div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, borderTop: `1px solid ${C.line}`, paddingTop: 8 }}>
                <div style={{ flex: '1 1 auto', fontSize: 13, color: C.dim }}>Taxe d’aménagement</div>
                <div style={{ fontFamily: MONO, fontSize: 15, color: C.ink, whiteSpace: 'nowrap' }}>{s.taxe?.eur != null ? `≈ ${eur(s.taxe.eur)} €` : '—'}</div>
              </div>
              {s.taxe?.eur == null && s.taxe?.message && <div style={{ fontSize: 12, color: C.amber }}>{s.taxe.message}</div>}
              </div>
            </div>
          )
        })}
      </div>}
      {vis.length > 0 && <div style={{ fontSize: 12, color: C.dim }}>
        En vert : le volume ajouté, sans façade ni toiture dessinées. Seuils : déclaration préalable jusqu’à 40 m² d’extension, sinon permis ({vis[0].demarche.source_regime}) ; architecte obligatoire au-delà de 150 m² de surface de plancher totale ({vis[0].demarche.source_architecte}).
        {tc != null && td != null && <> Taxe : surface × {num(vf)} €/m² (valeur {d.taxe_meta.annee}) × {num(tc + td)} % (commune {num(tc)} %, département {num(td)} %), hors abattements.</>}
      </div>}
    </div>
  )
}

// ── variante ACQUÉREUR ─────────────────────────────────────────────────────────────────────
function Acquereur({ d, tel }: { d: PageAcq; tel: boolean }) {
  if (tel) return <Mobile d={d} />
  const maison = d.variante === 'maison'
  const dessinable = d.cartes.length > 0 && (d.gabarit.status === 'ok')
  const h1 = d.avert_zone_non_calibree ? 'Cette parcelle en bref'
    : (maison ? 'Ce que vous pouvez faire de cette maison' : 'Ce que vous pouvez construire sur ce terrain')
  const sub = maison
    ? 'La maison actuelle n’utilise pas tout ce que le plan local d’urbanisme autorise. Voici ce qui reste possible, sur ce terrain précis.'
    : 'Ce que le plan local d’urbanisme autorise ici, dessiné sur le terrain réel et au milieu des bâtiments voisins.'
  const noteVol = 'Le volume vert est le maximum permis par le règlement, pas un projet. Bâti actuel et voisins : emprise au cadastre, hauteur mesurée par l’IGN.'
  return (
    <>
      <EnTete d={d} titre="Page acquéreur" />
      <div style={{ padding: '28px 32px 32px', display: 'flex', flexDirection: 'column', gap: 26 }}>
        <div>
          <SousTitreZone d={d} />
          <h1 style={{ margin: '4px 0 0', fontSize: 30, lineHeight: 1.15, fontWeight: 700, letterSpacing: '-0.01em' }}>{h1}</h1>
          {!d.avert_zone_non_calibree && <div style={{ fontSize: 15, color: C.dim, paddingTop: 6, maxWidth: 640 }}>{sub}</div>}
        </div>
        {d.avert_zone_non_calibree && (
          <div style={{ background: C.amberBg, border: `1px solid ${C.warnLine}`, borderRadius: 6, padding: '12px 16px', fontSize: 14, color: C.ink }}>{d.avert_zone_non_calibree}</div>
        )}
        {dessinable && <>
          <Cartes cartes={d.cartes} />
          {d.sdp_note && <div style={{ fontSize: 13, color: C.amber }}>{d.sdp_note}</div>}
          <VuDuCiel d={d} />
          <Volume d={d} note={noteVol} />
          {maison && <Scenarios d={d} />}
          {!maison && <TeaserEtude d={d} />}
        </>}
        {!dessinable && <TeaserEtude d={d} />}
        <ReglesPlu d={d} />
        <AVerifier items={d.a_verifier} />
        {!dessinable && <MarcheBloc d={d} />}
        {!d.reglement_url ? null : (!dessinable && <LienReglement d={d} />)}
        <PiedDePage d={d} mention={MENTION_ACQ} />
      </div>
    </>
  )
}

// ── format TÉLÉPHONE (A-Mobile) ────────────────────────────────────────────────────────────
function Mobile({ d }: { d: PageAcq }) {
  const maison = d.variante === 'maison'
  const dessinable = d.cartes.length > 0 && d.gabarit.status === 'ok'
  const vis = d.scenarios.filter((s) => s.visible)
  const c = d.compte
  return (
    <>
      <div style={{ background: C.dark, padding: '12px 16px', display: 'flex', alignItems: 'center', gap: 10 }}>
        <div style={{ fontWeight: 700, letterSpacing: '0.04em', color: C.darkTxt }}>LA<span style={{ color: C.mint }}>BUSE</span></div>
        <div style={{ flex: '1 1 auto', fontSize: 11, color: '#9AA6A0', letterSpacing: '0.08em', textTransform: 'uppercase' }}>Page acquéreur</div>
      </div>
      <div style={{ padding: '18px 16px 20px', display: 'flex', flexDirection: 'column', gap: 18 }}>
        <div>
          <SousTitreZone d={d} />
          <h1 style={{ margin: '4px 0 0', fontSize: 23, lineHeight: 1.15, fontWeight: 700 }}>{maison ? 'Ce que vous pouvez faire de cette maison' : 'Ce que vous pouvez construire sur ce terrain'}</h1>
        </div>
        {d.avert_zone_non_calibree && <div style={{ background: C.amberBg, border: `1px solid ${C.warnLine}`, borderRadius: 6, padding: '10px 12px', fontSize: 13 }}>{d.avert_zone_non_calibree}</div>}
        {dessinable && <Volume d={d} note="Faites tourner la vue au doigt. En vert : le volume autorisé par le PLU." />}
        {dessinable && <div>
          {d.cartes.map((ca, i) => (
            <div key={ca.cle} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '12px 0', borderTop: i === 0 ? 'none' : `1px solid ${C.line}` }}>
              <div style={{ flex: '0 0 104px', fontFamily: MONO, fontSize: 23, color: C.ink, whiteSpace: 'nowrap' }}>{ca.valeur}<span style={{ fontSize: 13, color: C.dim }}> {ca.unite}</span></div>
              <div style={{ minWidth: 0 }}><div style={{ fontSize: 14, fontWeight: 600, color: C.green }}>{ca.titre}</div><div style={{ fontSize: 13, color: C.dim }}>{ca.sous_titre}</div></div>
            </div>
          ))}
        </div>}
        {maison && (vis.length > 0 || d.note_sol) && <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: C.dim }}>Façons d’agrandir</div>
          {d.note_sol && <div style={{ fontSize: 13, color: C.dim }}>{d.note_sol}</div>}
          {vis.map((s) => (
            <div key={s.cle} style={{ border: `1px solid ${C.line}`, borderRadius: 6, padding: 10, background: C.paper, display: 'flex', flexDirection: 'column', gap: 4 }}>
              <div style={{ fontSize: 15, fontWeight: 600 }}>{s.titre} · <span style={{ fontFamily: MONO, fontWeight: 500 }}>+ {Math.round(s.surface_m2)} m²</span></div>
              <div>{s.demarche.regime === 'permis' ? badge(s.demarche.architecte ? 'Permis · architecte' : 'Permis de construire', true) : badge('Déclaration préalable', false)}</div>
              {s.taxe?.eur != null && <div style={{ fontSize: 13, color: C.dim }}>Taxe d’aménagement ≈ {eur(s.taxe.eur)} €</div>}
            </div>
          ))}
        </div>}
        <AVerifier items={d.a_verifier} />
        {!dessinable && <MarcheBloc d={d} />}
        <ReglesPlu d={d} compact />
        <div style={{ borderTop: `1px solid ${C.line}`, paddingTop: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
            {c.logo_data_uri ? <img src={c.logo_data_uri} alt="" style={{ width: 40, height: 40, borderRadius: 999, objectFit: 'cover' }} /> : <div style={{ width: 40, height: 40, borderRadius: 999, border: '1px dashed #AEB7B0', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, color: C.dim }}>logo</div>}
            <div><div style={{ fontSize: 14, fontWeight: 600 }}>{c.raison_sociale || c.nom || 'Votre agence'}</div>{c.mention && <div style={{ fontSize: 13, color: C.dim }}>{c.mention}</div>}</div>
          </div>
          {c.telephone && c.courriel && (
            <div style={{ display: 'flex', gap: 8 }}>
              <a href={`tel:${c.telephone.replace(/\s/g, '')}`} style={{ flex: 1, height: 44, borderRadius: 6, background: C.green, color: '#fff', fontWeight: 600, display: 'flex', alignItems: 'center', justifyContent: 'center', textDecoration: 'none' }}>Appeler</a>
              <a href={`mailto:${c.courriel}`} style={{ flex: 1, height: 44, borderRadius: 6, border: `1px solid ${C.green}`, color: C.green, fontWeight: 600, display: 'flex', alignItems: 'center', justifyContent: 'center', textDecoration: 'none' }}>Écrire</a>
            </div>
          )}
          <div style={{ fontSize: 11, color: C.dim }}>{MENTION_ACQ}</div>
        </div>
      </div>
    </>
  )
}

// ── variante VENDEUR ───────────────────────────────────────────────────────────────────────
function phrasesVendeur(d: PageAcq): string[] {
  const out: string[] = []
  const zone = d.zone_lib ? `, zone ${d.zone_lib}` : ''
  if (d.sdp_residuelle_m2 != null)
    out.push(`Possibilité d’extension : ${d.sdp_residuelle_m2} m² de surface de plancher encore constructibles (PLU de ${d.commune}${zone}).`)
  const hf = d.gabarit.hauteurReglementaireM, hb = d.bati.hauteur_faitage_m
  if (hf != null && hb != null)
    out.push(`Surélévation possible : hauteur autorisée de ${num(hf)} m au faîtage, la construction actuelle en fait ${num(hb)}.`)
  const piece = d.scenarios.find((s) => s.cle === 'piece' && s.visible)
  if (piece) out.push(`Extension jusqu’à ${Math.round(piece.surface_m2)} m² réalisable sur simple déclaration préalable.`)
  return out
}
function QuiCelaInteresse() {
  const items = [
    ['Une famille qui s’agrandit', 'Elle achète la maison d’aujourd’hui et sait qu’elle pourra ajouter une chambre ou un étage.'],
    ['Un investisseur', 'Il regarde les mètres carrés qu’il peut créer, pas seulement ceux qui existent.'],
    ['Un acheteur hésitant', 'Le potentiel écrit noir sur blanc répond à « est-ce que je pourrai agrandir ? ».'],
  ]
  return (
    <div>
      <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: C.dim, paddingBottom: 8 }}>Qui cela intéresse</div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14 }}>
        {items.map(([t, p]) => (
          <div key={t} style={{ flex: '1 1 200px', boxSizing: 'border-box', border: `1px solid ${C.line}`, borderRadius: 6, padding: 14, background: C.paper }}>
            <div style={{ fontSize: 15, fontWeight: 600, color: C.ink }}>{t}</div>
            <div style={{ fontSize: 13, color: C.dim, paddingTop: 4 }}>{p}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
function Vendeur({ d }: { d: PageAcq }) {
  const [copie, setCopie] = useState<number | null>(null)
  const phrases = phrasesVendeur(d)
  const r = d.sdp_residuelle_m2
  const copier = (t: string, i: number) => { navigator.clipboard?.writeText(t); setCopie(i); setTimeout(() => setCopie(null), 1500) }
  const cartes: Carte[] = []
  if (r != null) cartes.push({ cle: 'a', titre: 'À agrandir', valeur: String(r), unite: 'm²', sous_titre: 'de surface de plancher encore autorisée par le PLU.' })
  if (d.marge_hauteur_m != null) cartes.push({ cle: 'b', titre: 'À surélever', valeur: '+ ' + num(d.marge_hauteur_m), unite: 'm', sous_titre: 'de marge sous la hauteur autorisée au faîtage.' })
  if (d.pct_potentiel != null) cartes.push({ cle: 'c', titre: 'Déjà utilisé', valeur: String(d.pct_potentiel), unite: '%', sous_titre: 'des droits à construire du terrain. Le reste se vend avec.' })
  return (
    <>
      <EnTete d={d} titre="Page vendeur · prise de mandat" />
      <div style={{ padding: '28px 32px 32px', display: 'flex', flexDirection: 'column', gap: 26 }}>
        <div>
          <SousTitreZone d={d} />
          <h1 style={{ margin: '4px 0 0', fontSize: 30, lineHeight: 1.15, fontWeight: 700, letterSpacing: '-0.01em' }}>
            {r != null ? `Votre bien peut encore grandir de ${r} m²` : 'Le potentiel constructible de ce bien'}
          </h1>
          <div style={{ fontSize: 15, color: C.dim, paddingTop: 6, maxWidth: 640 }}>C’est un argument de vente que peu d’annonces donnent. Voici d’où il vient et comment le présenter.</div>
        </div>
        <Cartes cartes={cartes} />
        {d.cartes.length > 0 && d.gabarit.status === 'ok' &&
          <Volume d={d} sur="Ce que l’acheteur verra" note="La même vue que sur la page acquéreur : le volume autorisé au-dessus et autour de la construction actuelle." />}
        <QuiCelaInteresse />
        {phrases.length > 0 && (
          <div>
            <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: C.dim, paddingBottom: 8 }}>Phrases prêtes pour l’annonce</div>
            {phrases.map((p, i) => (
              <div key={i} style={{ display: 'flex', gap: 10, alignItems: 'flex-start', padding: '10px 0', borderTop: `1px solid ${C.line}` }}>
                <div style={{ flex: '1 1 auto', fontSize: 14, color: C.ink }}>{p}</div>
                <button data-no-print onClick={() => copier(p, i)} style={{ flex: '0 0 auto', border: 'none', background: 'none', fontSize: 12, fontWeight: 600, color: C.green, cursor: 'pointer' }}>{copie === i ? 'Copié ✓' : 'Copier'}</button>
              </div>
            ))}
            <div style={{ borderTop: `1px solid ${C.line}` }} />
          </div>
        )}
        <MarcheBloc d={d} />
        <AVerifier items={d.a_verifier} titre="À dire aussi au vendeur" />
        <PiedDePage d={d} mention={MENTION_VEND} />
      </div>
    </>
  )
}

const PRINT_CSS = `
@media print {
  [data-no-print] { display: none !important; }
  [data-outil="page-acquereur"] { position: static !important; overflow: visible !important; background: #fff !important; }
  [data-print-root] { box-shadow: none !important; max-width: 100% !important; }
  @page { margin: 12mm; }
}
`
