/**
 * fiche/marche.tsx — fiche parcelle v9, section « Marché » (planche Marche.dc.html).
 *
 * La planche fait foi. Ordre des blocs reproduit à l'identique :
 *   B1  Prix médians autour de la parcelle — Terrain nu [vert] / Maison / Appartement, EN LIGNES
 *       (€/m² + n ventes + périmètre), puis une note « ventes {années} ».
 *   B2  Ce terrain, au prix du secteur — carte à bord vert, fourchette en GRAND + « estimation
 *       indicative », puis un repli « Fiabilité de l'estimation » (fermé). N'APPARAÎT QUE sur un terrain
 *       à bâtir (zone U ou AU) : une parcelle agricole ou naturelle n'a pas de valeur de terrain à bâtir.
 *   B3  Secteur face à la commune — écart %, réglette, tendance. Comparaison LIKE-FOR-LIKE (le secteur et
 *       la commune sont tous deux des prix de bâti du MÊME type) : le libellé le dit, plus de « terrain nu ».
 *   B4  Commune de {X} — EN LIGNES : ventes au dernier trimestre, logements autorisés, logement neuf
 *       (VEFA), loyers. Une ligne non servie est omise, jamais inventée.
 *   B5  Permis de construire — tableau de proximité + activité de dépôt.
 *   B6  Aller plus loin ×3 — Marché · commune / Permis de la commune / Estimer.
 *   B7  Repli « N vérifications sans objet ».
 *   Source : demandes de valeurs foncières · Sitadel · Observatoire local des loyers.
 *
 * Doctrine F0 : un fait, une seule place ; aucun bandeau vert de résumé en tête ; valeurs servies
 * seulement (jamais une valeur de planche en dur) ; sigles écrits en entier ; pas de mot en capitales
 * dans les phrases ; pas de jargon.
 */
import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getFaisabilite, getMonSecteur } from '../../lib/api'
import { fmtInt, fmtMoisAn, fmtDateSitadel } from '../../lib/format'
import { fourchette, FOURCHETTE_MENTION } from '../../lib/fourchette'
import { enteteMarche } from '../../lib/marche'   // en-tête cohérent (une seule série)
import type { Fiche } from '../../lib/types'
import { useApp } from '../../store/useApp'
import { IC, RefDrawer, Line, FactRow, FactNote } from './primitives'
import { Reglette, InfoI, Case, Repli, AllerPlusLoin, type OutilAPL } from './formes'
import { PermitsProximityBlock } from './PermitsProximityBlock'

// Ligne de la planche (B1 et B4) : titre + sous-ligne grise à gauche, valeur à droite. La valeur peut
// être grosse et mono (B1 : €/m²) ou simple (B4 : un nombre). `vert` = valeur en vert (le terrain nu, sujet
// de la section). Bordure basse comme la planche, sauf la dernière ligne (`last`).
function LigneMarche({ label, sous, valeur, unite, vert, last }: {
  label: ReactNode; sous?: ReactNode; valeur: ReactNode; unite?: ReactNode; vert?: boolean; last?: boolean
}) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: '9px 0',
      ...(last ? {} : { borderBottom: '1px solid var(--line)' }) }}>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--txt-hi)' }}>{label}</div>
        {sous != null && <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>{sous}</div>}
      </div>
      <div style={{ whiteSpace: 'nowrap', fontSize: 12, color: 'var(--txt-dim)', fontVariantNumeric: 'tabular-nums', textAlign: 'right' }}>
        <span style={{ fontWeight: vert ? 500 : 700, fontSize: unite ? 18 : 13, color: vert ? 'var(--mint)' : 'var(--txt-hi)' }}>{valeur}</span>
        {unite != null && <> {unite}</>}
      </div>
    </div>
  )
}

// §1 Identité : la DERNIÈRE VENTE / mutation DVF de la parcelle (fait d'identité du bien), composée là.
// C4 : une mutation multi-parcelles porte le prix GLOBAL, jamais celui de cette parcelle seule.
export function DerniereVenteBlock({ f }: { f: Fiche }) {
  const dm = f.dvf_parcelle?.derniere_mutation as { date_mutation?: string | null; nature?: string | null; valeur?: number | null; multi_parcelles?: boolean; adresse?: string | null; nombre_pieces?: number | null; surface_carrez_m2?: number | null; nombre_lots?: number | null } | null | undefined
  if (!dm?.date_mutation) return null
  const d = new Date(dm.date_mutation)
  const dateFmt = isNaN(d.getTime()) ? String(dm.date_mutation) : fmtMoisAn(dm.date_mutation)
  const detail = [dm.adresse, dm.nombre_pieces ? `${dm.nombre_pieces} pièce${dm.nombre_pieces > 1 ? 's' : ''}` : null,
                  dm.surface_carrez_m2 ? `${fmtInt(dm.surface_carrez_m2)} m² Carrez` : null,
                  dm.nombre_lots && dm.nombre_lots > 1 ? `${dm.nombre_lots} lots` : null].filter(Boolean).join(' · ')
  return (
    <div data-derniere-vente>
      {dm.multi_parcelles
        ? (<>
            <FactRow label="Dernière vente" tone="mute" value={dateFmt} />
            <FactNote>Vente groupée (plusieurs parcelles) — le prix global de la mutation{dm.valeur ? ` (${fmtInt(dm.valeur)} €)` : ''} n'est pas attribuable à cette seule parcelle.</FactNote>
          </>)
        : (<>
            <FactRow label="Dernière vente" value={<>{dateFmt}{dm.valeur ? <> — {fmtInt(dm.valeur)} <small>€</small></> : null}</>} />
            <FactNote>Mutation DVF de la parcelle{dm.nature ? ` — ${dm.nature.toLowerCase()}` : ''}{detail ? ` · ${detail}` : ''}.</FactNote>
          </>)}
    </div>
  )
}

export function MarcheSection({ f, idu }: { f: Fiche; idu: string }) {
  const faisa = useQuery({ queryKey: ['bilan', idu], queryFn: () => getFaisabilite(idu), enabled: !!f })
  // SECTEUR = prix du TERRAIN NU SEUL (dvf_marche `type_bien='terrain'`) — jamais moyenné avec le bâti.
  const dvfSecteur = f.dvf_parcelle?.secteur?.find((s) => s.type_bien === 'terrain')
  // B1 : médianes par type servies par /outils/mon-secteur (rendu, pas nouveau calcul). Terrain nu =
  // médiane de SECTION (valeur foi de la fiche) ; maison/appartement au rayon adaptatif.
  const secteurQ = useQuery({ queryKey: ['mon-secteur', idu], queryFn: () => getMonSecteur(idu), enabled: !!idu })
  const ms = secteurQ.data
  const ec = ms?.secteur_bati?.ecart_commune
  const mb = faisa.data?.marche
  const parTypeMaison = ms?.par_type?.maison ?? null
  const parTypeAppart = ms?.par_type?.appartement ?? null
  const parTypeTerrain = ms?.par_type?.terrain_nu ?? null
  // en-tête cohérent (prix + type + effectif + périmètre d'UNE seule série).
  const { valeur: enteteValeur, contexte: enteteContexte, terrainInsuffisant } = enteteMarche(dvfSecteur, mb)

  // B2 — « ce terrain, au prix du secteur » : seulement sur un terrain À BÂTIR. Une parcelle agricole (A)
  // ou naturelle (N) n'a pas de valeur de terrain à bâtir : multiplier sa contenance par un prix de terrain
  // du secteur (surtout tiré de ventes U) fabriquerait un montant faux. On la montre pour les zones U/AU.
  const famille = f.reglement_plu?.zone_famille
  const terrainABatir = famille === 'U' || famille === 'AU'

  // B4 « Commune de {X} » — faits de marché de la COMMUNE, UNE LIGNE PAR FAIT (un label + une valeur,
  // jamais deux fois le même). Lignes de la planche : ventes au dernier trimestre, logements autorisés,
  // logement neuf (VEFA), loyers. On range à part (B7) les lignes « hors » : potentiel foncier Région et
  // zone d'activité. On exclut `dvf` (= B1, une seule place), `sitadel` (= le signal), `amenites`, et
  // `vefa_neuf` (rendu en ligne propre « Logement neuf (VEFA) » — plus de doublon avec la prose).
  const SANS_OBJET = new Set(['potentiel_foncier_region', 'zone_activite'])
  const EXCLUS = new Set(['amenites', 'sitadel', 'dvf', 'vefa_neuf'])
  const communeLines = f.lines.filter((l) => l.onglet === 'marche' && !EXCLUS.has(l.layer ?? '') && !SANS_OBJET.has(l.layer ?? ''))
  const sansObjetLines = f.lines.filter((l) => l.onglet === 'marche' && SANS_OBJET.has(l.layer ?? ''))
  const nv = f.dvf_parcelle?.neuf_vefa
  // Logement neuf (VEFA) servi en prose (ligne `vefa_neuf`) quand l'objet structuré `neuf_vefa` manque :
  // on en extrait le prix médian (valeur à droite) et la fourchette + l'effectif (sous-ligne). Si le
  // texte ne se laisse pas lire, la ligne retombe dans la prose de `communeLines` (filet).
  const vefaLine = f.lines.find((l) => l.onglet === 'marche' && l.layer === 'vefa_neuf')
  const vefaParse = (() => {
    if (nv || !vefaLine?.detail) return null
    const t = vefaLine.detail
    const med = /médian[^0-9]*~?\s*([\d\s]+)\s*€\/m²/i.exec(t)
    const bande = /:\s*([\d\s–-]+€\/m²)\s*\(([^)]+)\)/.exec(t)
    if (!med) return null
    return { median: med[1].replace(/\s+/g, ' ').trim(), sous: bande ? `${bande[1].trim()} · ${bande[2].trim()}` : undefined }
  })()
  const sig = (f as unknown as { market_signal?: { disponible?: boolean; label?: string; composantes?: { cle?: string; valeur?: string }[] } }).market_signal
  // Ventes au dernier trimestre + logements autorisés : servis par les composantes du signal (valeur en
  // texte, ex. « 77 ventes au dernier trimestre (-43 % vs an−1) » / « 581 logements autorisés / 12 mois »).
  const comp = (cle: string) => sig?.composantes?.find((c) => (c.cle ?? '').toLowerCase().includes(cle))?.valeur ?? null
  const compVentes = comp('liquidité')
  const compOffre = comp('offre')
  // FICHES-V9 (LOT D) — libellés courts : « (-43 % vs an−1) » → « −43 % sur un an » ; « / 12 mois » → « sur 12 mois ».
  const sansMot = (txt: string) => txt
    .replace(/\(?\s*(-?\d+(?:[.,]\d+)?\s*%)\s*vs\s*an\s*[−-]\s*1\s*\)?/gi, (_m, p: string) => `${p.replace(/^-/, '−')} sur un an`)
    .replace(/\/\s*12\s*mois/gi, 'sur 12 mois')
    .replace(/\bvs\b/gi, 'par rapport à').replace(/an\s*[−-]\s*1/gi, 'l’an dernier')

  const outils: OutilAPL[] = []
  if (f.commune) {
    outils.push({ titre: `Marché · ${f.commune}`, sous: 'Prix, ventes et permis de la commune', data: 'communes',
      onClick: () => { const st = useApp.getState(); st.setCommune(f.commune!); st.setModule('communes') } })
    outils.push({ titre: 'Permis de la commune', sous: `Tous les permis · ${f.commune}`, data: 'permis',
      onClick: () => { const st = useApp.getState(); st.setCommune(f.commune!); st.setCommunesFilter([f.commune!]); st.setModule('permis') } })
  }
  outils.push({ titre: 'Estimer', sous: 'Valeur du bien', data: 'estimer',
    onClick: () => { const st = useApp.getState(); st.setAnnonceParcellePrefill(idu); st.setModule('analyser-annonce') } })

  // B3 — libellé du type comparé (le secteur et la commune sont des prix de bâti du même type). On nomme
  // le type en clair (« maisons » / « appartements ») ; « mixte » sinon. Pas de capitales, pas de jargon.
  const typeCompareLabel = (() => {
    const tp = (ms?.secteur_bati?.type_prix ?? '').toLowerCase()
    if (tp.startsWith('maison')) return 'maisons'
    if (tp.startsWith('appartement')) return 'appartements'
    return 'logements'
  })()

  return (
    <RefDrawer id="marche" icon={IC.marche} name="Marché"
      /* sous-titre de section fermée COURT : « terrain nu · N ventes » (le périmètre et la source vivent
         dans la section ouverte). */
      context={enteteContexte.split(' · ').slice(0, 2).join(' · ')}
      value={enteteValeur}
    >
      {/* B1 — PRIX MÉDIANS AUTOUR DE LA PARCELLE : Terrain nu / Maison / Appartement, EN LIGNES. */}
      {(() => {
        type L = { key: string; vert?: boolean; label: string; sous: string; eur_m2: number | null }
        const items: L[] = []
        if (parTypeTerrain) {
          // FICHES-V9 (LOT D) — le périmètre ne doit pas répéter « terrain nu » (déjà le libellé).
          const perimTerrain = (parTypeTerrain.perimetre ?? dvfSecteur?.perimetre ?? '').replace(/terrain\s+nu\s*·?\s*/i, '').trim()
          items.push({ key: 'terrain', vert: true, label: 'Terrain nu', eur_m2: parTypeTerrain.eur_m2,
            sous: `${parTypeTerrain.n ?? 0} ventes${perimTerrain ? ` · ${perimTerrain}` : ''}` })
        }
        if (parTypeMaison) items.push({ key: 'maison', label: 'Maison', eur_m2: parTypeMaison.eur_m2,
          sous: `${parTypeMaison.n ?? 0} ventes${parTypeMaison.rayon_m != null ? ` · à moins de ${fmtInt(parTypeMaison.rayon_m)} m` : ''}` })
        if (parTypeAppart) items.push({ key: 'appart', label: 'Appartement', eur_m2: parTypeAppart.eur_m2,
          sous: `${parTypeAppart.n ?? 0} ventes${parTypeAppart.rayon_m != null ? ` · à moins de ${fmtInt(parTypeAppart.rayon_m)} m` : ''}` })
        if (items.length === 0) return null
        const fenetre = dvfSecteur?.fenetre ?? parTypeTerrain?.millesime ?? null
        return (
          <Case titre="Prix médians autour de la parcelle">
            {items.map((it, i) => (
              <LigneMarche key={it.key} vert={it.vert} label={it.label} sous={it.sous}
                valeur={fmtInt(it.eur_m2)} unite="€/m²" last={i === items.length - 1} />
            ))}
            <FactNote>
              Maisons et appartements : prix médians des ventes proches. Terrains nus : prix médian de la section cadastrale.
              {fenetre ? ` Ventes ${fenetre}.` : ''}
            </FactNote>
            {terrainInsuffisant && <p data-marche-terrain-insuffisant className="text-[11px] text-txt-dim">{terrainInsuffisant}.</p>}
          </Case>
        )
      })()}

      {/* B2 — CE TERRAIN, AU PRIX DU SECTEUR : carte à BORD VERT (planche), kicker + fourchette en GRAND
          (mono), « · estimation indicative », puis un repli « Fiabilité de l'estimation » (fermé par
          défaut). N'apparaît QUE sur un terrain à bâtir (zone U ou AU). */}
      {terrainABatir && f.dvf_parcelle?.valeur_terrain_secteur_eur != null && (() => {
        const fr = fourchette(f.dvf_parcelle.valeur_terrain_secteur_eur)!
        return (
          <div data-marche-valeur-terrain
            style={{ background: 'var(--mint-bg)', border: '1px solid var(--mint-sub)', borderRadius: 6, padding: 14, display: 'flex', flexDirection: 'column', gap: 4 }}>
            <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--txt-dim)' }}>Ce terrain, au prix du secteur</div>
            {/* FICHES-V9 (LOT D) — fourchette en GRAND, « estimation indicative » proprement DESSOUS. */}
            <div style={{ fontSize: 22, fontWeight: 700, lineHeight: 1.25, color: 'var(--txt-hi)' }}>
              ≈ <span style={{ fontVariantNumeric: 'tabular-nums', fontWeight: 500 }}>{fmtInt(fr.bas)} – {fmtInt(fr.haut)}</span> €
            </div>
            <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>estimation indicative</div>
            <Repli label="Fiabilité de l'estimation">
              <FactNote>Contenance × prix médian du terrain nu au m² du secteur. {FOURCHETTE_MENTION}</FactNote>
            </Repli>
          </div>
        )
      })()}

      {/* B3 — SECTEUR FACE À LA COMMUNE : écart %, réglette, tendance. Comparaison like-for-like (bâti du
          même type des deux côtés) ; le libellé nomme ce qui est comparé, plus de « terrain nu ». */}
      {ec?.ecart_pct != null && (
        <Case titre="Secteur face à la commune" right={<span className="text-[13px] font-semibold text-txt-hi">{ec.ecart_pct > 0 ? '+' : ''}{ec.ecart_pct} %</span>}>
          <div data-secteur-ecart-commune>
            <Reglette secteurPct={Math.max(4, Math.min(96, 50 + ec.ecart_pct))}
              gauche="commune"
              droite={<>secteur {ec.ecart_pct > 0 ? '+' : ''}{ec.ecart_pct} %</>} />
          </div>
          <FactNote>
            Prix médian des {typeCompareLabel} vendus, dans le secteur ({fmtInt(ec.secteur_eur_m2)} €/m²) face à la commune entière ({fmtInt(ec.commune_eur_m2)} €/m²).
            {mb?.tendance ? ` Tendance du secteur : ${mb.tendance}.` : ''}
          </FactNote>
        </Case>
      )}

      {/* B4 — COMMUNE DE {X}, EN LIGNES (planche) : CHAQUE fait = UNE ligne (un label à gauche, avec au
          besoin une sous-ligne grise, une valeur à droite). Lignes : ventes au dernier trimestre,
          logements autorisés, logement neuf (VEFA), loyers. Aucun label ni aucune valeur répétés ; une
          ligne non servie est omise (jamais inventée). Badge « signal » à droite du titre si servi. */}
      {(() => {
        type Row = { key: string; label: ReactNode; sous?: ReactNode; valeur: ReactNode; unite?: ReactNode }
        const rows: Row[] = []
        // « 77 ventes au dernier trimestre (-43 % vs an−1) » → nombre à droite, reste en sous-ligne grise.
        if (compVentes) {
          const m = /^(\d[\d\s]*)\s+(.*)$/.exec(compVentes.trim())
          rows.push({ key: 'ventes', label: 'Ventes au dernier trimestre', sous: sansMot((m ? m[2] : compVentes).replace(/^ventes? au dernier trimestre\s*/i, '')), valeur: m ? m[1].trim() : '' })
        }
        if (compOffre) {
          const m = /^(\d[\d\s]*)\s+(.*)$/.exec(compOffre.trim())
          rows.push({ key: 'offre', label: 'Logements autorisés', sous: sansMot((m ? m[2] : compOffre).replace(/^logements? autoris[eé]s\s*/i, '')), valeur: m ? m[1].trim() : '' })
        }
        // Logement neuf (VEFA) : objet structuré s'il est servi, sinon la ligne de prose lue plus haut.
        if (nv) {
          rows.push(nv.effectif_suffisant && nv.mediane_prix_m2_bati != null
            ? { key: 'vefa', label: 'Logement neuf (VEFA)', sous: `${nv.n} ventes / ${nv.fenetre_ans} ans`, valeur: <>≈ {fmtInt(nv.mediane_prix_m2_bati)}</>, unite: '€/m² bâti' }
            : { key: 'vefa', label: 'Logement neuf (VEFA)', sous: nv.insuffisant_libelle, valeur: '—' })
        } else if (vefaParse) {
          rows.push({ key: 'vefa', label: 'Logement neuf (VEFA)', sous: vefaParse.sous, valeur: <>≈ {vefaParse.median}</>, unite: '€/m²' })
        }
        // Loyers — maille de l'Observatoire local des loyers = la ZONE, pas la commune (sous-ligne).
        if (f.loyers_oll?.disponible) {
          rows.push({ key: 'loyers',
            label: <>Loyers<InfoI aria="Sur les loyers" tip={`${f.loyers_oll.par_type && (f.loyers_oll.par_type.maison != null || f.loyers_oll.par_type.appartement != null) ? `Maison ${f.loyers_oll.par_type.maison ?? '—'} · appartement ${f.loyers_oll.par_type.appartement ?? '—'} €/m². ` : ''}Médiane par zone de l'Observatoire local des loyers (6 zones couvrent l'île), pas par commune. ${f.loyers_oll.source}`} /></>,
            sous: `zone ${f.loyers_oll.zone}`,
            valeur: f.loyers_oll.loyer_median_eur_m2 != null ? Number(f.loyers_oll.loyer_median_eur_m2).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) : '—', unite: '€/m²/mois' })
        } else if (f.loyers_oll) {
          rows.push({ key: 'loyers', label: 'Loyers', valeur: 'zone non couverte' })
        }
        if (rows.length === 0 && communeLines.length === 0) return null
        return (
          <Case titre={f.commune ? `Commune de ${f.commune}` : 'Marché de la commune'}
            right={sig?.disponible && sig.label ? <span className="rounded-full border border-amber px-2 py-0.5 text-[11px] font-semibold text-amber">Signal : {sig.label}</span> : undefined}>
            {rows.map((r, i) => (
              <LigneMarche key={r.key} label={r.label} sous={r.sous} valeur={r.valeur} unite={r.unite}
                last={i === rows.length - 1 && communeLines.length === 0} />
            ))}
            {/* Repli de sécurité : tout repère de marché de la commune non ramené à une ligne reste rendu. */}
            {communeLines.length > 0 && (
              <div className="mt-1 flex flex-col gap-1">{communeLines.map((l, i) =>
                <Line key={i} line={l.detail ? { ...l, detail: l.detail
                  .replace(/\b(\d{4,})(\s*€)/g, (_, n, e) => `${Number(n).toLocaleString('fr-FR')}${e}`)
                  .replace(/aplat commune/gi, 'à l’échelle de la commune') } : l} hideWeight hideDate />)}</div>
            )}
          </Case>
        )
      })()}

      {/* B5 — PERMIS DE CONSTRUIRE (planche) : en-tête (N sur la parcelle · M à proximité), rangées
          « date · permis · N logement(s) » avec la distance à droite, lien « Voir les N autres permis »,
          PUIS — dans le MÊME bloc — la phrase « Section cadastrale : … dépôts … » (activité de dépôt
          repliée au bas du bloc, plus de carte séparée). */}
      <div data-permis-marche>
        <PermitsProximityBlock idu={idu} />
        {f.depots && (f.depots.parcelle || f.depots.secteur) && (
          <FactNote>
            {(() => {
              const dp = f.depots
              const parts: ReactNode[] = []
              if (dp.parcelle) parts.push(<>Sur cette parcelle : <b className="text-txt-hi">{dp.parcelle.count} dépôt{dp.parcelle.count > 1 ? 's' : ''}</b> en {dp.fenetre_mois} mois{dp.parcelle.dernier ? <>, dernier le <span className="font-mono">{fmtDateSitadel(dp.parcelle.dernier)}</span></> : null}.</>)
              if (dp.secteur) parts.push(<>{dp.secteur.maille === 'section cadastrale' ? 'Section cadastrale' : (dp.secteur.maille ?? 'Secteur')} : <b className="text-txt-hi">{dp.secteur.count} dépôt{dp.secteur.count > 1 ? 's' : ''}</b> en {dp.fenetre_mois} mois{dp.secteur.dernier ? <>, dernier le <span className="font-mono">{fmtDateSitadel(dp.secteur.dernier)}</span></> : null}.</>)
              return <>{parts.map((p, i) => <span key={i}>{i ? ' ' : ''}{p}</span>)} Seuls les permis accordés sont publiés.</>
            })()}
          </FactNote>
        )}
      </div>

      {/* B6 — ALLER PLUS LOIN ×3. */}
      {outils.length > 0 && <AllerPlusLoin outils={outils} />}

      {/* B7 — repli « N vérifications sans objet » : potentiel foncier Région + zone d'activité « hors ». */}
      {sansObjetLines.length > 0 && (
        <Repli compteur={sansObjetLines.length} label={`vérification${sansObjetLines.length > 1 ? 's' : ''} sans objet`}>
          <div className="flex flex-col gap-1">{sansObjetLines.map((l, i) =>
            <Line key={i} line={l} hideWeight hideDate />)}</div>
        </Repli>
      )}

      {/* Source — une seule ligne discrète. */}
      <FactNote>Sources : demandes de valeurs foncières (ventes) · Sitadel (autorisations d'urbanisme) · Observatoire local des loyers.</FactNote>
    </RefDrawer>
  )
}
