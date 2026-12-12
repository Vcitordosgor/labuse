/**
 * fiche/marche.tsx — RETOURS-11F4 (découpe de Fiche.tsx, section F7).
 * « Marché et secteur », recentrée sur le PRIX (cible F7 + doctrine F0 « un fait, une section ») :
 *  - terrain nu secteur (valeur d'en-tête), bâti secteur par type (marcheLines), neuf VEFA commune,
 *  - PRIX DE SORTIE bâti secteur (fait UNIQUE ici ; la Constructibilité y renvoie, cf. F5),
 *  - ventes < 100 m (voisinage proche) — le nombre de PERMIS en est retiré (les permis vivent dans
 *    « Autour », un seul tableau, F0),
 *  - le contexte SOCIO-ÉCO (Filosofi + parc social) et l'historique permis de la parcelle DÉMÉNAGENT
 *    vers « Autour de cette parcelle » (F0) — Marché ne porte plus que du prix.
 * Auto-suffisante : re-dérive dvfSecteur + marcheLines depuis `f` ; bilan via queryKey ['bilan',idu].
 */
import { useQuery } from '@tanstack/react-query'
import { getFaisabilite, getMonSecteur, radarClic } from '../../lib/api'
import { iduCourt, fmtInt, fmtDateNum, casseSociete } from '../../lib/format'
import { fourchette, FOURCHETTE_MENTION } from '../../lib/fourchette'   // FIX-PRIX-ET-OPPORTUNITES — fourchette ±30 %
import { enteteMarche } from '../../lib/marche'   // OUTIL-COMMUNES-FIX-11 LOT 1 — en-tête cohérent (1 série)
import { Siren } from '../shared/Siren'   // FICHE-ORFEVRERIE-1 (Lot D, pt 28) — SIREN cliquable Pappers
import type { Fiche } from '../../lib/types'
import { useApp } from '../../store/useApp'
import { IC, RefDrawer, Line, FactRow, FactNote } from './primitives'
// KELFONCIER-FIX-2 (Lot I) — maquette v3 : Verdict + Tuiles c3 (prix par type) + Réglette (secteur↔commune).
// FICHE-FIX-4 (Lot J) — prix de sortie / valeur / loyers / acquéreur PM en Ligne, méthode en « i ».
import { Repli, Tuiles, type Tuile, Reglette, Lignes, Ligne, InfoI, Case, AllerPlusLoin } from './formes'

// FICHE-RANGEMENT-2 Lot 1 — §1 Identité : la DERNIÈRE VENTE / mutation DVF de la parcelle (fait
// d'identité du bien), extraite pour la future section. C4 : une mutation multi-parcelles porte le
// prix GLOBAL, jamais celui de cette parcelle seule (dit tel quel).
export function HistoriqueParcelle({ f, idu }: { f: Fiche; idu: string }) {
  const dm = f.dvf_parcelle?.derniere_mutation as { date_mutation?: string | null; nature?: string | null; valeur?: number | null; multi_parcelles?: boolean; adresse?: string | null; nombre_pieces?: number | null; surface_carrez_m2?: number | null; nombre_lots?: number | null } | null | undefined
  const meres = f.filiation?.meres ?? []
  const filles = f.filiation?.filles ?? []
  const evenements = [
    ...meres.map(m => ({ date: m.date, titre: `${iduCourt(idu)} issue de la parcelle ${iduCourt(m.idu)}`, detail: [m.nature, 'DGFiP'].filter(Boolean).join(' · ') })),
    ...filles.map(m => ({ date: m.date, titre: `Création de la parcelle ${iduCourt(m.idu)}`, detail: [m.nature, 'DGFiP'].filter(Boolean).join(' · ') })),
  ]
  if (dm?.date_mutation) {
    const naissance = meres.flatMap(m => m.date ? [m.date] : []).sort()[0]
    const nature = dm.nature || 'Mutation'
    const libelle = naissance && dm.date_mutation < naissance ? `${nature} avant division` : nature
    const prix = dm.valeur != null ? ` · ${fmtInt(dm.valeur)} €` : ''
    const detail = [dm.adresse, dm.nombre_pieces ? `${dm.nombre_pieces} pièce(s)` : null,
      dm.surface_carrez_m2 ? `${fmtInt(dm.surface_carrez_m2)} m² Carrez` : null,
      dm.nombre_lots && dm.nombre_lots > 1 ? `${dm.nombre_lots} lots` : null, 'DVF'].filter(Boolean).join(' · ')
    evenements.push({ date: dm.date_mutation, titre: libelle + (dm.multi_parcelles ? ' groupée (plusieurs parcelles, prix global)' : '') + prix, detail })
  }
  if (!evenements.length) return null
  evenements.sort((a, b) => (a.date ?? 'z').localeCompare(b.date ?? 'z'))
  return <section className="identite-historique"><h4>Historique de la parcelle</h4>
    <ol>{evenements.map((e, i) => <li key={i}>
      {e.date && <time dateTime={e.date}>{/^\d{4}-\d{2}-\d{2}$/.test(e.date) ? new Date(e.date).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }) : fmtDateNum(e.date)}</time>}
      <strong>{e.titre}</strong><small>{e.detail}</small>
    </li>)}</ol>
  </section>
}

export function MarcheSection({ f, idu }: { f: Fiche; idu: string }) {
  const setCalcPrefill = useApp(s => s.setCalcPrefill)
  const setModule = useApp(s => s.setModule)
  const setRadarToOpen = useApp((s) => s.setRadarToOpen)
  const openRadar = useApp((s) => s.openRadar)
  const annonces = f.radar_annonces?.liste ?? []
  const faisa = useQuery({ queryKey: ['bilan', idu], queryFn: () => getFaisabilite(idu), enabled: !!f })
  // SECTEUR = prix du TERRAIN NU SEUL (dvf_marche `bati_m2=0`) — jamais moyenné avec le bâti (M137-G).
  const dvfSecteur = f.dvf_parcelle?.secteur?.find((s) => s.type_bien === 'terrain')
  // FICHE-RANGEMENT-3 Lot 1 — « Commerces et services à proximité » (layer amenites) et « Permis
  // SITADEL » (layer sitadel) vivent déjà en §9 Quartier (proximites_equipements, PermitsProximityBlock,
  // DepotsBlock) → retirés de §8 Marché pour qu'un fait ne vive qu'une fois.
  const marcheLines = f.lines.filter((l) => l.onglet === 'marche' && l.layer !== 'amenites' && l.layer !== 'sitadel')
  const mb = faisa.data?.marche
  const dynamiquePrix = f.prix_ancien ?? mb
  // ETUDIER-BIEN-2 Lot A — les 3 faits UNIQUES de l'outil « Étudier un bien » (supprimé, cf.
  // ETUDIER-BIEN-1) rapatriés ICI, servis par le MÊME endpoint /outils/mon-secteur (rendu, pas
  // nouveau calcul) : écart secteur ↔ commune entière, médiane par type au rayon, annonces Radar
  // dans le rayon. Le terrain nu par type reste la médiane de SECTION (`dvfSecteur`, valeur foi de
  // la fiche) — jamais le rayon (ETUDIER-BIEN-2 Lot B tranche la divergence terrain nu).
  const secteurQ = useQuery({ queryKey: ['mon-secteur', idu], queryFn: () => getMonSecteur(idu), enabled: !!idu })
  const ms = secteurQ.data
  const ec = ms?.secteur_bati?.ecart_commune
  // FRONT-CHIFFRES-2 (F10) — le seuil de suffisance (n < 5 → « — ») est appliqué au BACK (mon_secteur
  // SEUIL_N : `medianes_par_type` renvoie None sous le seuil) ; le front ne le recalcule plus, il lit
  // les médianes déjà filtrées. Le terrain nu utilise la MÉTHODE CANONIQUE `_terrain_section`
  // (ms.par_type.terrain_nu, « une seule méthode partout ») au lieu de refiltrer dvf_parcelle.secteur.
  const parTypeMaison = ms?.par_type?.maison ?? null
  const parTypeAppart = ms?.par_type?.appartement ?? null
  const parTypeTerrain = ms?.par_type?.terrain_nu ?? null
  const annoncesRayon = ms?.annonces_radar ?? []
  // COHERENCE-FIX-2 (lot B) — « secteur » ne paraît jamais seul : le périmètre (servi par le back,
  // `dvfSecteur.perimetre` = « section cadastrale ») accompagne le chiffre. Aucun libellé en dur ici.
  // FICHE-ORFEVRERIE-1 (Lot D, pt 25) — plus de « DVF · DVF » : la source (DVF) est nommée UNE fois.
  // CHASSE-APP-FIX-1 (pt 1) — l'horizon de couverture DVF (« DVF — jusqu'à déc. 2025 ») est RETIRÉ du
  // contexte client : décision Vic 18/09, aucune date ni millésime de SOURCE n'est montré au client
  // (réservé à l'admin). La donnée reste servie (fraicheur/dvf_couverture), elle n'est plus affichée.
  // OUTIL-COMMUNES-FIX-11 LOT 1 — l'en-tête tire prix + TYPE + effectif + périmètre d'UNE SEULE série.
  // Priorité au TERRAIN NU (sujet du §Marché) s'il est diffusable (≥ seuil) ; sinon repli sur l'ANCIEN
  // (bâti) AVEC SON propre effectif/rayon/type ; le terrain sous le seuil est dit À PART. Plus jamais le
  // prix du bâti présenté avec l'effectif/périmètre du terrain (défaut ASTRA-8 §1 : « 2947 €/m² · 1 vente
  // · section cadastrale » où 2947 = maisons sur 10 ventes à 500 m). `mb` (faisa.marche) = type_prix / n /
  // radius_m / commune_fallback / median de la MÊME série.
  const { valeur: enteteValeur, contexte: enteteContexte, terrainInsuffisant, methode: enteteMethode } = enteteMarche(dvfSecteur, mb)
  return (
    <RefDrawer id="marche" icon={IC.marche} name="Marché"
      context={enteteContexte}
      value={enteteValeur}
    >
      <div className="fiche-section-stack">
      {/* KELFONCIER-FIX-2 (Lot I) — Verdict + Tuiles c3 (médiane par type, servie) + Réglette
          (écart secteur ↔ commune, servi). Aucun prix recalculé. */}
      {(() => {
        // FICHE-FIX-4 (Lot J) — Tuiles UNIQUEMENT pour les types servis (rayon ajouté à la sous-ligne) ;
        // le Verdict ne cite QUE des valeurs présentes dans les tuiles (plus de « terrain nu X » sans tuile).
        const typeTuiles: Tuile[] = []
        // Valeur servie (FC-2 : `ms.par_type.terrain_nu`, méthode canonique `_terrain_section`) + périmètre
        // servi (COHERENCE-FIX-2 lot B : `dvfSecteur.perimetre` = « section cadastrale », même donnée de section).
        if (parTypeTerrain) { typeTuiles.push({ label: 'Terrain nu', valeur: fmtInt(parTypeTerrain.eur_m2), sous: `€/m² · ${parTypeTerrain.n} ventes${dvfSecteur?.perimetre ? ` · ${dvfSecteur.perimetre}` : ''}` }) }
        if (parTypeMaison) { typeTuiles.push({ label: 'Maison', valeur: fmtInt(parTypeMaison.eur_m2), sous: `€/m² · pondéré · ${parTypeMaison.n} ventes${parTypeMaison.rayon_m != null ? ` · ${fmtInt(parTypeMaison.rayon_m)} m` : ''}` }) }
        if (parTypeAppart) { typeTuiles.push({ label: 'Appartement', valeur: fmtInt(parTypeAppart.eur_m2), sous: `€/m² · pondéré · ${parTypeAppart.n} ventes${parTypeAppart.rayon_m != null ? ` · ${fmtInt(parTypeAppart.rayon_m)} m` : ''}` }) }

        return (
          <>
            {typeTuiles.length > 0 && <Tuiles cols={2} items={typeTuiles} />}
          </>
        )
      })()}
      {secteurQ.isLoading && <FactNote>Lecture des références de marché…</FactNote>}
      {secteurQ.isError && <p className="section-reserve">Références de marché indisponibles. Réessayer l’ouverture de la section.</p>}
      <FactNote>Terrain : médiane simple de la section cadastrale. Bâti : médiane pondérée des ventes proches (distance, surface et ancienneté).</FactNote>
      {faisa.data?.prix_sortie && !faisa.data.prix_sortie.non_calculable && faisa.data.prix_sortie.prix != null && (
        <Case titre="Hypothèse pour le bilan">
          <Lignes><Ligne label="Neuf" valeur={`${fmtInt(Number(faisa.data.prix_sortie.prix))} €/m²`} /></Lignes>
          {faisa.data.prix_sortie.label && <FactNote>{faisa.data.prix_sortie.label}.</FactNote>}
          <FactNote>Prix de sortie neuf estimé, utilisé pour le bilan. Ce n’est pas le prix du terrain.</FactNote>
        </Case>
      )}
      <Repli label="Ventes proches, annonces et repères complémentaires">
      {/* RECETTE-2 (A9) — « Aucun signal sur cet onglet. » retiré (rien plutôt qu'un aveu vide). */}
      {/* FICHE-ORFEVRERIE-1 (reprise, pt 22) — format français des montants DANS le libellé servi par le
          run (ex. « ~4878 €/m² » → « ~4 878 €/m² ») : on espace les milliers des entiers de 4 chiffres et
          plus collés à « € » (les valeurs déjà espacées « 4 500 » ne sont pas re-touchées). Le correctif
          amont est dans la cascade (fiche_couches4) pour les prochains runs ; ici on sert proprement le run gelé. */}
      {/* FICHE-RANGEMENT-2 Lot 1 — la DERNIÈRE VENTE (fait d'identité du bien) est relocalisée en
          §1 Identité (DerniereVenteBlock composé là) ; Marché ne porte plus que du prix de secteur. */}

      {/* PRIX-SORTIE-1 (Vic 05/10/2026) — PRIX DE L'ANCIEN (secteur) : référence de revente du bâti
          EXISTANT (sector_price/`marche.median`). Ce n'est PAS le prix de sortie du bilan (celui-ci est
          le prix NEUF servi, affiché en Simulation). Sous le seuil : dit tel quel, jamais un chiffre inventé. */}
      {/* FICHE-FIX-4 (Lot J) — prix de sortie + valeur au prix du secteur en Lignes, méthode en « i ». */}
      {/* FICHE-ORFEVRERIE-1 (Lot B, pt 15) — la ligne « Prix de l'ancien (secteur) » est RETIRÉE : elle
          répétait la tuile « Appartement » ci-dessus (même médiane de secteur). Le prix de l'ancien vit
          une fois, dans la tuile par type. On garde la « Valeur au prix du secteur » (fait distinct). */}
      {(f.dvf_parcelle?.valeur_terrain_secteur_eur != null ||
        (f.voisinage_proche && !f.voisinage_proche.indisponible && f.voisinage_proche.ventes_dvf > 0) ||
        (f.pm_voisines?.disponible && f.pm_voisines.acquereurs.length > 0)) && (
        <Case titre="Ventes proches et repères terrain"><Lignes>
          {/* MERGE FICHE-ORFEVRERIE-1 × FIX-PRIX-ET-OPPORTUNITES — la ligne « Prix de l'ancien (secteur) »
              reste RETIRÉE (pt 15 : elle répétait la tuile « Appartement ») ; la « Valeur au prix du
              secteur » est servie EN FOURCHETTE indicative ±30 % (lot 1). */}
          {f.dvf_parcelle?.valeur_terrain_secteur_eur != null && (() => {
            // NU-3-M-H05 — jamais un chiffre sec : fourchette INDICATIVE ±30 % (marge forfaitaire
            // uniforme, PAS une dispersion mesurée par bien — l'Estimer calibre, lui, par IQR).
            // Source unique lib/fourchette.ts (FOURCHETTE_MENTION, déjà « Estimation indicative »).
            const fr = fourchette(f.dvf_parcelle.valeur_terrain_secteur_eur)!
            return (
              <Ligne label={<>Valeur au prix du secteur<InfoI aria="Méthode de la valeur" tip={`Contenance × prix médian du terrain nu au m² du secteur. ${FOURCHETTE_MENTION}`} /></>}
                valeur={<>≈ {fmtInt(fr.bas)} – {fmtInt(fr.haut)} <small>€</small></>} />
            )
          })()}
          {/* Ventes < 100 m (proximité) — RETOURS-11F4 F7/F0 : le NOMBRE DE PERMIS est retiré ici (les permis
              à proximité vivent dans « Autour », un seul tableau). Marché ne garde que les VENTES. */}
      {/* FICHE-FIX-5 (Lot H) — Ventes < 100 m en deux Lignes (nombre · prix médian). */}
          {f.voisinage_proche && !f.voisinage_proche.indisponible && f.voisinage_proche.ventes_dvf > 0 && (
            <div data-voisinage-proche>
              <Lignes>
                <Ligne label={<>Ventes <small className="text-txt-dim">(&lt; 100 m · 36 mois)</small><InfoI aria="Sur les ventes proches" tip={f.voisinage_proche.honnetete} /></>}
                  valeur={<>{f.voisinage_proche.ventes_dvf} <small>vente{f.voisinage_proche.ventes_dvf > 1 ? 's' : ''}</small></>} />
                {(f.voisinage_proche.prix_median_eur || f.voisinage_proche.prix_note) && (
                  <Ligne label="Montant médian des mutations" ton={f.voisinage_proche.prix_median_eur ? undefined : 'gris'}
                    valeur={f.voisinage_proche.prix_median_eur ? `${fmtInt(f.voisinage_proche.prix_median_eur)} €` : f.voisinage_proche.prix_note} />
                )}
              </Lignes>
            </div>
          )}
          {f.pm_voisines?.disponible && f.pm_voisines.acquereurs.length > 0 && <Repli label="Sociétés acheteuses à proximité" compteur={f.pm_voisines.acquereurs.length}>
            {f.pm_voisines.acquereurs.map((a, i) => <Ligne key={i} label={casseSociete(a.denomination)} valeur={<>{a.siren && <Siren value={a.siren} />}{a.date && <> · {fmtDateNum(a.date)}</>}</>} />)}
            <FactNote>Rayon {f.pm_voisines.rayon_m} m · {f.pm_voisines.mois} mois · {f.pm_voisines.source} · {f.pm_voisines.millesime}</FactNote>
          </Repli>}
        </Lignes></Case>
      )}
      {(marcheLines.length > 0 || f.loyers_oll || f.dvf_parcelle?.neuf_vefa) && (
        /* FICHE-V8 point 3 — les faits de marché de la commune (DVF, VEFA, potentiel foncier, zones) dans une case. */
        <Case titre="Marché de la commune">
          <div className="flex flex-col gap-1">{marcheLines.map((l, i) =>
            <Line key={i} line={l.detail ? { ...l, detail: l.detail
              .replace(/\b(\d{4,})(\s*€)/g, (_, n, e) => `${Number(n).toLocaleString('fr-FR')}${e}`)
              .replace(/aplat commune/gi, 'à l’échelle de la commune') } : l} hideWeight hideDate />)}</div>
          {/* NU-3-M-H04 — la maille OLL est la ZONE (6 zones couvrent l'île), pas la commune : on le DIT. */}
          {f.loyers_oll?.disponible ? (
            <Ligne label={<>Loyers (OLL)<InfoI aria="Sur les loyers OLL" tip={`${f.loyers_oll.par_type && (f.loyers_oll.par_type.maison != null || f.loyers_oll.par_type.appartement != null) ? `Maison ${f.loyers_oll.par_type.maison ?? '—'} · appart. ${f.loyers_oll.par_type.appartement ?? '—'} €/m². ` : ''}Médiane par ZONE OLL (6 zones couvrent l'île), pas par commune. ${f.loyers_oll.source}`} /></>}
              valeur={<>{f.loyers_oll.loyer_median_eur_m2 != null ? Number(f.loyers_oll.loyer_median_eur_m2).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) : '—'} <small>€/m²/mois · zone {f.loyers_oll.zone}</small></>} />
          ) : f.loyers_oll ? (
            <Ligne label="Loyers (OLL)" ton="gris" valeur="zone non couverte" />
          ) : null}
          {/* NEUF (VEFA) commune — grandeur nommée, effectif, fenêtre ; sous le seuil : « échantillon insuffisant ». */}
          {(() => { const nv = f.dvf_parcelle?.neuf_vefa
            return nv ? (
              <div data-fiche-neuf-vefa>
                {nv.effectif_suffisant && nv.mediane_prix_m2_bati != null ? (
                  <FactRow label="Neuf (VEFA) — commune" value={<>{fmtInt(nv.mediane_prix_m2_bati)} <small>€/m² bâti</small></>}
                    src={<>{nv.n} ventes / {nv.fenetre_ans} ans</>} />
                ) : (
                  <FactRow label="Neuf (VEFA) — commune" tone="mute" value={nv.insuffisant_libelle} />
                )}
                <FactNote>{nv.grandeur} · {nv.reserve}</FactNote>
              </div>
            ) : null })()}
        </Case>
      )}
      {/* ETUDIER-BIEN-2 Lot A (2/3) — MÉDIANE PAR TYPE (secteur) : maison / appartement au RAYON
          adaptatif (médiane locale mono-type, fait unique de l'ex-outil, via /outils/mon-secteur) ;
          terrain nu = médiane de la SECTION cadastrale (`dvfSecteur`, la valeur foi de la fiche —
          jamais le rayon, cf. Lot B). Sous 5 ventes → « — ». */}
      {/* ETUDIER-BIEN-2 Lot A (2/3) — la MÉDIANE PAR TYPE (secteur) est portée par les Tuiles c3 en
          tête de section (KELFONCIER-FIX-2 Lot I). Note de méthode conservée ici. */}
      {(parTypeMaison || parTypeAppart || parTypeTerrain) && (
        <FactNote>Maisons et appartements : prix médians des ventes proches. Terrains nus : prix médian de la section cadastrale. Source : demandes de valeurs foncières.</FactNote>
      )}
      {/* FIX-11 LOT 1 — le terrain sous le seuil est dit À PART (jamais mêlé au prix affiché en tête). */}
      {terrainInsuffisant && <p data-marche-terrain-insuffisant className="text-[11px] text-txt-dim">{terrainInsuffisant}.</p>}
      {/* OUTIL-COMMUNES-FIX-13 LOT 5 — la MÉTHODE (« recherche mixte ») au DÉTAIL : l'en-tête dit le lot
          retenu (« 10 maisons »), ici on explique qu'on a cherché maisons ET appartements. */}
      {enteteMethode && <p data-marche-methode className="text-[11px] text-txt-dim">Recherche mixte (maisons et appartements cherchés) ; seul le type ci-dessus a été retenu.</p>}
            {ec?.ecart_pct != null && (
              /* FICHE-FIX-5 (Lot H) — la phrase « secteur vs commune » passe derrière le « i » de la droite. */
              <div data-secteur-ecart-commune>
                <Reglette secteurPct={Math.max(4, Math.min(96, 50 + ec.ecart_pct))}
                  gauche="commune"
                  droite={<>secteur {ec.ecart_pct > 0 ? '+' : ''}{ec.ecart_pct} %<InfoI aria="Sur l'écart secteur/commune" tip={`${ec.phrase} — le secteur est ${ec.ecart_pct < 0 ? 'sous' : 'au-dessus de'} la commune.`} /></>} />
              </div>
            )}
      {/* signal de marché condensé (DVF actes + Sitadel) — jamais un mot nu. */}
      {(() => { const sig = (f as unknown as { market_signal?: Record<string, any> }).market_signal
        return sig?.disponible ? (
          <div data-fiche-market-signal><Case titre={`Signal de marché : ${sig.label}`}>
            {(sig.composantes as Record<string, any>[]).map((c, i) => (
              <FactRow key={i} label={<>{c.sens} {c.cle}</>} value={c.valeur} />
            ))}
            <FactNote>{sig.source} · outil « Marché » pour le détail commune</FactNote>
          </Case></div>
        ) : null })()}
      {/* FICHE-1 lot 6 — ANNONCES RADAR rattachées à la parcelle : datées, prix demandé, statut,
          lien vers la fiche annonce (interne). Écart demandé/acté pour une annonce en cours + DVF. */}
      {annonces.length > 0 && (
        <div data-radar-annonces><Case titre={`Annonces Radar — cette parcelle (${annonces.length})`}>
          <div className="flex flex-col gap-1.5">
            {annonces.map((a) => (
              <div key={a.bien_id} className="text-[12px]">
                <div className="flex items-center gap-2">
                  <b className="text-txt-hi">{a.prix_demande_eur != null ? a.prix_demande_eur.toLocaleString('fr-FR') + ' €' : '—'}</b>
                  {a.type_bien && <span className="text-txt-mut">{a.type_bien}</span>}
                  <span className="rounded-full bg-surface-3 px-1.5 text-[10px] text-txt-mut">{a.statut}</span>
                  {a.date && <span className="text-[10.5px] text-txt-dim">{a.date}</span>}
                </div>
                {a.ecart_demande_acte_pct != null && (
                  <div className="text-[11px] text-txt-mut">
                    écart demandé / dernière vente : {a.ecart_demande_acte_pct > 0 ? '+' : ''}{a.ecart_demande_acte_pct} %
                  </div>
                )}
                <div className="mt-0.5 flex gap-3">
                  <button type="button" className="text-[11px] text-mint underline decoration-dotted"
                    onClick={() => { setRadarToOpen(a.bien_id); openRadar() }}>
                    Voir la fiche annonce
                  </button>
                  {a.url_sortante && (
                    <a href={a.url_sortante} target="_blank" rel="noopener noreferrer"
                      onClick={() => { radarClic(a.bien_id).catch(() => {}) }}
                      className="text-[11px] text-txt-dim underline decoration-dotted">
                      annonce sur {a.portail} ↗
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
          <FactNote>Annonces rattachées à cette parcelle (Radar). Prix demandés — jamais un prix LABUSE.</FactNote>
        </Case></div>
      )}
      {/* ETUDIER-BIEN-2 Lot A (3/3) — ANNONCES RADAR DANS LE RAYON : les annonces actives AUTOUR de
          la parcelle (rayon 1,5 km), fait unique de l'ex-outil, via /outils/mon-secteur. Libellé
          DISTINCT du bloc « cette parcelle » ci-dessus (Lot B : jamais confondre les deux portées). */}
      {annoncesRayon.length > 0 && (
        <div data-secteur-radar-rayon><Case titre="Annonces Radar — autour (rayon 1,5 km)">
          <div className="flex flex-col gap-1">
            {annoncesRayon.map((a, i) => (
              <div key={i} className="flex items-center gap-2 text-[12px]">
                <span className="min-w-0 flex-1 break-words text-txt">{a.type_bien} · {a.commune}{a.distance_m != null ? ` · ${a.distance_m} m` : ''}</span>
                <span className="whitespace-nowrap font-mono text-[11.5px] text-txt-mut">{a.prix != null ? `${fmtInt(a.prix)} €` : '—'}{a.prix_m2_affiche != null ? ` · ${fmtInt(a.prix_m2_affiche)} €/m²` : ''}</span>
                {a.ecart_pct != null && <span className={`whitespace-nowrap font-mono text-[11.5px] ${a.ecart_pct < 0 ? 'text-mint' : 'text-st-ecartee'}`}>{a.ecart_pct > 0 ? '+' : ''}{a.ecart_pct} %</span>}
              </div>
            ))}
          </div>
          <FactNote>Annonces actives dans un rayon de 1,5 km autour de la parcelle (Radar) — distinctes des annonces rattachées à cette parcelle ci-dessus. Prix demandés.</FactNote>
        </Case></div>
      )}
          </Repli>
      <Repli label="Méthode, échantillons et sources">
        {dynamiquePrix?.tendance && <Ligne label="Tendance du marché" valeur={`${dynamiquePrix.tendance}${dynamiquePrix.tendance_pct != null ? ` · ${Number(dynamiquePrix.tendance_pct).toLocaleString('fr-FR')} %` : ''}`} />}
        {dynamiquePrix?.volatilite && <Ligne label="Volatilité" valeur={`${dynamiquePrix.volatilite}${dynamiquePrix.volatilite_pct != null ? ` · ${Number(dynamiquePrix.volatilite_pct).toLocaleString('fr-FR')} %` : ''}`} />}
        {f.loyers_oll?.disponible && <Case titre="Échantillon des loyers">
          {f.loyers_oll.n_obs != null && <Ligne label="Observations" valeur={fmtInt(f.loyers_oll.n_obs)} />}
          <FactNote>{f.loyers_oll.source} · {f.loyers_oll.millesime}</FactNote>
        </Case>}
        {parTypeTerrain && <Case titre="Terrain nu"><Ligne label="Période" valeur={parTypeTerrain.millesime} /><Ligne label="Périmètre" valeur={parTypeTerrain.perimetre} /><FactNote>Médiane simple · {parTypeTerrain.n} ventes · DVF.</FactNote></Case>}
        {[['Maison', parTypeMaison], ['Appartement', parTypeAppart]] .map(([label, value]) => {
          const r = value as typeof parTypeMaison
          return r && <Case key={String(label)} titre={String(label)}><Ligne label="Prix pondéré retenu" valeur={`${fmtInt(r.eur_m2)} €/m²`} /><Ligne label="Période" valeur={r.millesime ?? 'Non renseignée'} /><Ligne label="Ventes retenues" valeur={r.n} /><Ligne label="Périmètre" valeur={r.perimetre ?? 'Non renseigné'} />
            {r.distribution?.apres && <Ligne label="Médiane simple de l’échantillon" valeur={r.distribution.apres.median == null ? 'Non renseignée' : `${fmtInt(r.distribution.apres.median)} €/m²`} />}
            {r.distribution?.apres && <>
              <Ligne label="Prix minimum / maximum" valeur={[r.distribution.apres.min, r.distribution.apres.max].map(n => n == null ? '—' : `${fmtInt(n)} €/m²`).join(' / ')} />
              <Ligne label="Quartiles de l’échantillon" valeur={[r.distribution.apres.p25, r.distribution.apres.p75].map(n => n == null ? '—' : `${fmtInt(n)} €/m²`).join(' / ')} />
            </>}
            {r.distribution && <><Ligne label="Ventes avant filtrage" valeur={r.distribution.avant.n} /><Ligne label="Ventes écartées" valeur={r.distribution.n_exclus_extremes} /></>}
            <FactNote>La distribution décrit les ventes sans pondération. Le prix retenu tient compte de leur ressemblance et peut différer de cette médiane simple.</FactNote>
          </Case>
        })}
        <FactNote>Source : DVF. Le neuf, les ventes actées et les prix demandés sont présentés séparément.</FactNote>
      </Repli>
      <AllerPlusLoin outils={[{ titre: 'Calculette foncière', sous: "Prix d'achat maximum du terrain", data: 'calculette',
        onClick: () => { setCalcPrefill(idu); setModule('calculette-fonciere') } }]} />
      {/* FICHE-FIX-5 (Lot H) — un SEUL outil : « Outil Communes » (le hub qui a absorbé Marché ·
          Comparateur · Vélocité · Rareté), ouvert sur la commune de la parcelle. Comparer et Remonter
          le temps sont retirés d'ici (même décision que Scan/Écrire au propriétaire). */}
      {f.commune && (
        <AllerPlusLoin outils={[{ titre: `Marché · ${f.commune}`, sous: 'Prix, ventes et permis de la commune', data: 'communes',
          onClick: () => { const st = useApp.getState(); st.setCommune(f.commune!); st.setModule('communes') } }]} />
      )}
      </div>
    </RefDrawer>
  )
}
