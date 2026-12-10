/**
 * fiche/marche.tsx — fiche parcelle v9, section « Marché » (planche Marche).
 * Recentrée sur le PRIX + la dynamique de secteur/commune + les PERMIS de construire (rapatriés de
 * « Quartier », un seul tableau pour un fait). Doctrine F0 : un fait, une seule place ; aucun bandeau
 * vert de résumé en tête (le sous-titre de section suffit) ; valeurs servies seulement (jamais une
 * valeur de planche en dur) ; sigles écrits en entier.
 *
 * Plan de section (planche) :
 *   B1  Prix médians autour de la parcelle — Terrain nu / Maison / Appartement (€/m² + n + périmètre).
 *   B2  Ce terrain, au prix du secteur — fourchette indicative (bord vert).
 *   B3  Secteur face à la commune — écart %, réglette, tendance.
 *   B4  Commune de {X} — logement neuf (VEFA), loyers (badge « signal » si servi).
 *   B5  Permis de construire — tableau de proximité (rapatrié de Quartier) + activité de dépôt.
 *   B6  Aller plus loin ×3 — Marché · commune / Permis de la commune / Estimer · Valeur du bien.
 *   B7  Repli « N vérifications sans objet » — potentiel foncier Région + zone d'activité « hors ».
 *   Source : DVF · Sitadel · Observatoire des loyers.
 */
import { useQuery } from '@tanstack/react-query'
import { getFaisabilite, getMonSecteur } from '../../lib/api'
import { fmtInt, fmtMoisAn } from '../../lib/format'
import { fourchette, FOURCHETTE_MENTION } from '../../lib/fourchette'
import { enteteMarche } from '../../lib/marche'   // en-tête cohérent (une seule série)
import type { Fiche } from '../../lib/types'
import { useApp } from '../../store/useApp'
import { IC, RefDrawer, Line, FactRow, FactNote } from './primitives'
import { Verdict, Tuiles, type Tuile, Reglette, Ligne, InfoI, Case, Repli, AllerPlusLoin, type OutilAPL } from './formes'
import { PermitsProximityBlock } from './PermitsProximityBlock'
import { DepotsBlock } from './DepotsBlock'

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
  // SECTEUR = prix du TERRAIN NU SEUL (dvf_marche `bati_m2=0`) — jamais moyenné avec le bâti.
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

  // B4 « Commune de {X} » — les faits de marché de la COMMUNE servis par les `lines` de l'onglet.
  // On range à part (B7, repli « sans objet ») les deux lignes « hors » : potentiel foncier Région et
  // zone d'activité. Le reste (VEFA, terrain nu commune…) vit dans la case « Commune de {X} ».
  const SANS_OBJET = new Set(['potentiel_foncier_region', 'zone_activite'])
  // FICHES-V9 — la ligne `dvf` (prix médian du terrain nu du secteur) répète B1 « Prix médians autour »
  // (même valeur, même périmètre) : on l'exclut de « Commune de {X} » (une seule place).
  const communeLines = f.lines.filter((l) => l.onglet === 'marche' && l.layer !== 'amenites' && l.layer !== 'sitadel' && l.layer !== 'dvf' && !SANS_OBJET.has(l.layer ?? ''))
  const sansObjetLines = f.lines.filter((l) => l.onglet === 'marche' && SANS_OBJET.has(l.layer ?? ''))
  const nv = f.dvf_parcelle?.neuf_vefa
  const sig = (f as unknown as { market_signal?: Record<string, unknown> }).market_signal as { disponible?: boolean; label?: string } | undefined

  const outils: OutilAPL[] = []
  if (f.commune) {
    outils.push({ titre: `Marché · ${f.commune}`, sous: 'Prix, ventes et permis de la commune', data: 'communes',
      onClick: () => { const st = useApp.getState(); st.setCommune(f.commune!); st.setModule('communes') } })
    outils.push({ titre: 'Permis de la commune', sous: `Tous les permis · ${f.commune}`, data: 'permis',
      onClick: () => { const st = useApp.getState(); st.setCommune(f.commune!); st.setCommunesFilter([f.commune!]); st.setModule('permis') } })
  }
  outils.push({ titre: 'Estimer', sous: 'Valeur du bien', data: 'estimer',
    onClick: () => { const st = useApp.getState(); st.setAnnonceParcellePrefill(idu); st.setModule('analyser-annonce') } })

  return (
    <RefDrawer id="marche" icon={IC.marche} name="Marché"
      /* FICHES-V9 — sous-titre de section fermée COURT : « terrain nu · N ventes » (on retire le
         périmètre « section cadastrale » et la source « DVF », qui vivent dans la section ouverte). */
      context={enteteContexte.split(' · ').slice(0, 2).join(' · ')}
      value={enteteValeur}
    >
      {/* B1 — PRIX MÉDIANS AUTOUR DE LA PARCELLE : Terrain nu / Maison / Appartement. */}
      {(() => {
        const typeTuiles: Tuile[] = []
        // Terrain nu : vert (sujet du §Marché), périmètre = section cadastrale (servi par dvfSecteur).
        if (parTypeTerrain) typeTuiles.push({ label: 'Terrain nu', ton: 'vert', valeur: <>{fmtInt(parTypeTerrain.eur_m2)} <small>€/m²</small></>, sous: `${parTypeTerrain.n ?? 0} ventes${dvfSecteur?.perimetre ? ` · ${dvfSecteur.perimetre}` : ''}` })
        if (parTypeMaison) typeTuiles.push({ label: 'Maison', valeur: <>{fmtInt(parTypeMaison.eur_m2)} <small>€/m²</small></>, sous: `${parTypeMaison.n ?? 0} ventes${parTypeMaison.rayon_m != null ? ` · à moins de ${fmtInt(parTypeMaison.rayon_m)} m` : ''}` })
        if (parTypeAppart) typeTuiles.push({ label: 'Appartement', valeur: <>{fmtInt(parTypeAppart.eur_m2)} <small>€/m²</small></>, sous: `${parTypeAppart.n ?? 0} ventes${parTypeAppart.rayon_m != null ? ` · à moins de ${fmtInt(parTypeAppart.rayon_m)} m` : ''}` })
        if (typeTuiles.length === 0) return null
        // note « années » — fenêtre servie par le secteur terrain nu (ex. « 2021-2025 »).
        const fenetre = dvfSecteur?.fenetre ?? null
        return (
          <Case titre="Prix médians autour de la parcelle">
            <Tuiles cols={typeTuiles.length >= 3 ? 3 : 2} items={typeTuiles} />
            <FactNote>
              Maisons et appartements : prix médians des ventes proches. Terrains nus : prix médian de la section cadastrale.
              {fenetre ? ` Ventes ${fenetre}.` : ''}
            </FactNote>
            {terrainInsuffisant && <p data-marche-terrain-insuffisant className="text-[11px] text-txt-dim">{terrainInsuffisant}.</p>}
          </Case>
        )
      })()}

      {/* B2 — CE TERRAIN, AU PRIX DU SECTEUR : fourchette indicative (bord vert). */}
      {f.dvf_parcelle?.valeur_terrain_secteur_eur != null && (() => {
        const fr = fourchette(f.dvf_parcelle.valeur_terrain_secteur_eur)!
        return (
          <>
            {/* FICHES-V9 (retouche) — UNE seule ligne visible ; la fourchette ±30 % et le backtest
                descendent dans un repli « Fiabilité de l'estimation » (fermé par défaut), même texte. */}
            <Verdict ton="vert"
              reponse={<>Ce terrain, au prix du secteur ≈ {fmtInt(fr.bas)} – {fmtInt(fr.haut)} € · estimation indicative</>} />
            <Repli label="Fiabilité de l'estimation">
              <FactNote>Contenance × prix médian du terrain nu au m² du secteur. {FOURCHETTE_MENTION}</FactNote>
            </Repli>
          </>
        )
      })()}

      {/* B3 — SECTEUR FACE À LA COMMUNE : écart %, réglette, tendance. */}
      {ec?.ecart_pct != null && (
        <Case titre="Secteur face à la commune" right={<span className="text-[13px] font-semibold text-txt-hi">{ec.ecart_pct > 0 ? '+' : ''}{ec.ecart_pct} %</span>}>
          <div data-secteur-ecart-commune>
            <Reglette secteurPct={Math.max(4, Math.min(96, 50 + ec.ecart_pct))}
              gauche="commune"
              droite={<>secteur {ec.ecart_pct > 0 ? '+' : ''}{ec.ecart_pct} %</>} />
          </div>
          <FactNote>Prix du terrain nu. {ec.phrase}{mb?.tendance ? ` — tendance du secteur : ${mb.tendance}.` : '.'}</FactNote>
        </Case>
      )}

      {/* B4 — COMMUNE DE {X} : logement neuf (VEFA), loyers ; badge « signal » si servi (bord orange). */}
      {(communeLines.length > 0 || nv || f.loyers_oll) && (
        <Case titre={f.commune ? `Commune de ${f.commune}` : 'Marché de la commune'}
          right={sig?.disponible && sig.label ? <span className="rounded-full border border-amber px-2 py-0.5 text-[11px] font-semibold text-amber">Signal : {sig.label}</span> : undefined}>
          {communeLines.length > 0 && (
            <div className="flex flex-col gap-1">{communeLines.map((l, i) =>
              <Line key={i} line={l.detail ? { ...l, detail: l.detail
                .replace(/\b(\d{4,})(\s*€)/g, (_, n, e) => `${Number(n).toLocaleString('fr-FR')}${e}`)
                .replace(/aplat commune/gi, 'à l’échelle de la commune') } : l} hideWeight hideDate />)}</div>
          )}
          {/* NEUF (VEFA) commune — grandeur nommée, effectif, fenêtre ; sous le seuil : dit tel quel. */}
          {nv && (
            <div data-fiche-neuf-vefa>
              {nv.effectif_suffisant && nv.mediane_prix_m2_bati != null ? (
                <FactRow label="Logement neuf (VEFA)" value={<>≈ {fmtInt(nv.mediane_prix_m2_bati)} <small>€/m² bâti</small></>}
                  src={<>{nv.n} ventes / {nv.fenetre_ans} ans</>} />
              ) : (
                <FactRow label="Logement neuf (VEFA)" tone="mute" value={nv.insuffisant_libelle} />
              )}
              <FactNote>{nv.grandeur} · {nv.reserve}</FactNote>
            </div>
          )}
          {/* Loyers — la maille de l'Observatoire local des loyers (OLL) est la ZONE, pas la commune. */}
          {f.loyers_oll?.disponible ? (
            <Ligne label={<>Loyers<InfoI aria="Sur les loyers" tip={`${f.loyers_oll.par_type && (f.loyers_oll.par_type.maison != null || f.loyers_oll.par_type.appartement != null) ? `Maison ${f.loyers_oll.par_type.maison ?? '—'} · appartement ${f.loyers_oll.par_type.appartement ?? '—'} €/m². ` : ''}Médiane par zone de l'Observatoire local des loyers (6 zones couvrent l'île), pas par commune. ${f.loyers_oll.source}`} /></>}
              valeur={<>{f.loyers_oll.loyer_median_eur_m2 != null ? Number(f.loyers_oll.loyer_median_eur_m2).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) : '—'} <small>€/m²/mois · zone {f.loyers_oll.zone}</small></>} />
          ) : f.loyers_oll ? (
            <Ligne label="Loyers" ton="gris" valeur="zone non couverte" />
          ) : null}
        </Case>
      )}

      {/* B5 — PERMIS DE CONSTRUIRE (rapatrié de Quartier) : tableau de proximité + activité de dépôt. */}
      <PermitsProximityBlock idu={idu} />
      {f.depots && <DepotsBlock d={f.depots} />}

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
