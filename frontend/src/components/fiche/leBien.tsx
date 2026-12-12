/**
 * fiche/leBien.tsx — FICHE-1 lot 1, tiroir « Le bien ».
 * Le bâtiment EXISTANT de la parcelle : emprise bâtie au sol (BD TOPO), nombre de bâtiments,
 * hauteur du bâti, surface au sol libre restante, et nature/pente du toit (LiDAR HD, cache seul).
 * Trois états jamais confondus (RETOURS-15 U5) : servie · « non déterminée » · « non calculée » —
 * portés par le back (le_bien.toit.verdict/libelle). Le tiroir s'OMET si rien n'est évaluable
 * (couche bâtiments non ingérée → le_bien=null). Auto-suffisant, n'importe que des primitives.
 *
 * FICHE-RANGEMENT-2 Lot 1 (étape 3) — le contenu est découpé en BLOCS FEUILLES exportés, pour que
 * les nouvelles sections par nature les composent : BatiBlock → §3 Bâti, TerrainDuBienBlock → §2
 * Terrain (surface libre + OCS GE), FiliationBlock → §1 Identité. LeBienSection les compose encore
 * (transition non-breaking ; le tiroir « Le bien » sera dissous à l'étape 4).
 */
import type { Fiche } from '../../lib/types'
import { fmtInt, fmtDec, fmtDateNum } from '../../lib/format'
import { IC, RefDrawer, FactRow, FactNote } from './primitives'
import { Badge } from '../ui/Badge'
// KELFONCIER-FIX-2 (Partie B, Lot F) — les blocs Bâti/Terrain composent désormais les FORMES de la
// maquette v3 (Verdict · Tuiles · Lignes · Repli). Aucune donnée recalculée : les valeurs, hauteurs,
// verdicts « terrain nu » viennent servis par le back et sont réagencés tels quels.
import { Verdict, Tuiles, type Tuile, Lignes, Ligne, Repli, Case } from './formes'
import { useApp } from '../../store/useApp'

type Etab = NonNullable<Fiche['etablissements']>['liste'][number]
/** Une ligne Établissement (SIRENE) — nom masqué en italique, NAF · effectif · état · régime collectif. */
function EtabLigne({ e }: { e: Etab }) {
  return (
    <Ligne
      label={<span className={e.nom_masque ? 'italic opacity-70' : ''}>{e.nom}</span>}
      valeur={<>{e.naf_label ?? e.naf ?? '—'}
        {e.tranche_effectif ? <> <small>· {e.tranche_effectif}</small></> : null}
        {!e.actif ? <> <small className="text-txt-dim">· fermé</small></> : null}
        {e.regime_collectif ? <> <small className="text-st-ecartee">· {e.regime_collectif.libelle}</small></> : null}</>} />
  )
}

// verdicts de forme réellement SERVIS (les autres = états « non déterminée » / « non calculée »).
const TOIT_SERVI = new Set(['plat', 'monopente', 'double_pente', 'croupe_complexe'])

/** hauteur MESURÉE (LiDAR HD) en phrase courte pour le résumé replié (RECETTE-12 C2). */
export function hauteurBienMesuree(b: NonNullable<Fiche['le_bien']>): string | null {
  return b.hauteur_nature === 'sourcé' && b.hauteur_faitage_m != null
    ? `faîtage ${b.hauteur_faitage_m} m mesuré (LiDAR HD${b.hauteur_survol ? `, survol ${b.hauteur_survol}` : ''})`
    : null
}

/** §3 Bâti — le bâti existant : emprise, CoSIA, nb, hauteur, DPE, toit, RNB, établissements.
 *  KELFONCIER-FIX-2 (Lot F) — mis en formes maquette v3 : Verdict + Tuiles d'en-tête, puis Lignes de
 *  détail (aucune donnée perdue), Repli au-delà de 3 établissements. Terrain nu = Verdict + ligne
 *  « aucun établissement ». Les valeurs et le verdict « terrain nu » sont servis par le back. */
export function BatiBlock({ f, variant }: { f: Fiche; variant?: 'detail' }) {
  // FICHES-V9 (LOT D) — variant 'detail' : la fiche v9 rend elle-même la COUPE du bâti (faîtage/
  // égout + emprise, planche Terrain) et le RECENSEMENT en une phrase. On n'émet donc PAS le bandeau
  // vert de synthèse, les trois tuiles d'en-tête, ni la Case « Bâtiments recensés » (doublons) — on
  // ne garde que le DÉTAIL (hauteur BD TOPO, toit, DPE, RNB, établissements, discordances).
  const detailOnly = variant === 'detail'
  const b = f.le_bien
  if (!b || !b.disponible) return null
  const dpe = f.dpe_connu
  const emprise = b.emprise_batie_m2
  const nb = b.nb_batiments
  const toit = b.toit
  const toitServi = !!toit && TOIT_SERVI.has(toit.verdict)
  const bati = (nb != null && nb > 0) || emprise > 0
  const faitageSourced = b.hauteur_nature === 'sourcé' && b.hauteur_faitage_m != null
  const etab = f.etablissements
  const etabList = etab?.liste ?? []

  // ── Tuiles d'en-tête (bâti présent) : emprise · hauteur. Le NB et la NATURE DU TOIT quittent les
  // tuiles (Lot E) : le nb passe dans la ligne de comptes, le toit dans le repli « détail du bâti ».
  const nbRnb = b.rnb?.length ?? 0
  const nbBan = b.adresses_bati?.adresses ?? 0
  const egoutTon = b.hauteur_discordante && b.hauteur_discordance_motif === 'égout ↔ BD TOPO' ? ('ambre' as const) : undefined
  // FICHE-ORFEVRERIE-1 (reprise, pt 4) — quand le LiDAR a mesuré, on affiche FAÎTAGE **et** ÉGOUT côte à
  // côte (l'égout commande la surélévation), avec la date de survol et, si un permis a été autorisé
  // APRÈS le survol, la mention « possiblement périmée ». La mesure porte sur le bâtiment PRINCIPAL (le
  // plus grand de la parcelle, cf. hauteur_parcelle_lidar) — dit dans le verdict.
  const survol = b.hauteur_survol ?? null
  const permisPost = f.potentiel_transformation?.hauteur_permis_posterieur ?? null
  const tuiles: Tuile[] = []
  if (bati) {
    tuiles.push({ label: 'Emprise bâtie au sol',
      valeur: emprise > 0 ? <>{fmtInt(emprise)} <small>m²</small></> : '—',
      ton: emprise > 0 ? undefined : 'gris', sous: b.emprise_source })
    if (faitageSourced) {
      tuiles.push({ label: 'Faîtage (LiDAR)', valeur: <>{fmtDec(b.hauteur_faitage_m)} <small>m</small></>,
        sous: survol ? `survol ${survol}` : 'haut de toit',
        ton: b.hauteur_discordante && b.hauteur_discordance_motif === 'faîtage aberrant' ? 'ambre' : undefined })
      if (b.hauteur_egout_m != null) tuiles.push({ label: 'Égout (LiDAR)',
        valeur: <>{fmtDec(b.hauteur_egout_m)} <small>m</small></>, sous: 'bord de toit · commande la surélévation',
        ton: egoutTon })
    } else {
      tuiles.push({ label: 'Hauteur du bâti',
        valeur: b.hauteur_bati_m != null ? <>{fmtDec(b.hauteur_bati_m)} <small>m</small></> : 'non déterminée',
        ton: b.hauteur_bati_m != null ? undefined : 'gris', sous: b.hauteur_bati_m != null ? 'BD TOPO' : undefined })
    }
  }

  return (
    <div className="flex flex-col gap-3" data-le-bien>
      {/* Verdict — restitution de faits servis (occupation, emprise, hauteur), aucun recalcul. */}
      {!detailOnly && (bati ? (
        /* FICHE-ORFEVRERIE-1 (Lot A, pt 6) — plus de « Présence de bâti à vérifier » vague : on tranche.
           BD TOPO et RNB s'accordent (N = M ≥ 1, ou RNB absent) → « N bâtiments » ; ils DIVERGENT → on le
           DIT (« Sources discordantes : N BD TOPO · M RNB »), c'est un fait, pas un doute ; emprise sans
           compte clair → « Bâti présent ». Le faîtage mesuré est celui du bâtiment principal (le plus grand). */
        <Verdict ton="vert" reponse={(nb != null && nb >= 1)
          ? `${nb} bâtiment${nb > 1 ? 's' : ''}`
          : 'Bâti présent'}
          contexte={[emprise > 0 ? `emprise ${fmtInt(emprise)} m²` : null,
            faitageSourced
              ? `faîtage ${fmtDec(b.hauteur_faitage_m)} m${b.hauteur_egout_m != null ? ` / égout ${fmtDec(b.hauteur_egout_m)} m` : ''} mesurés (LiDAR, bâtiment principal${survol ? `, survol ${survol}` : ''})`
              : null].filter(Boolean).join(' · ') || undefined} />
      ) : (
        <Verdict ton="vert" reponse="Terrain nu"
          contexte={`aucun bâtiment BD TOPO, aucune hauteur LiDAR${etabList.length ? '' : ', aucun établissement rattaché'}`} />
      ))}

      {!detailOnly && bati && nb != null && nb >= 1 && nbRnb > 0 && nb !== nbRnb && (
        <Verdict ton="ambre" reponse="Les sources comptent des bâtiments différents"
          contexte={`${nb} selon l’IGN · ${nbRnb} au Référentiel national des bâtiments`} />
      )}
      {!detailOnly && bati && <Tuiles cols={3} items={tuiles} />}
      {/* FICHE-ORFEVRERIE-1 (reprise, pt 4) — permis autorisé APRÈS le survol LiDAR : la hauteur mesurée
          peut être dépassée (bâti modifié depuis). On le DIT, sans recalculer. */}
      {bati && faitageSourced && permisPost && (
        <div data-hauteur-perimee>
          <Badge ton="ambre">Mesure possiblement périmée</Badge>
          <p className="mt-0.5 text-[11px] leading-snug text-amber">Un permis autorisé le {permisPost} est postérieur au survol LiDAR{survol ? ` (${survol})` : ''} — le bâti a pu changer depuis la mesure.</p>
        </div>
      )}

      {/* FICHE-FIX-4 (Lot E) — UNE ligne de comptes cohérente : bâtiments BD TOPO · RNB · adresses BAN
          (les identifiants RNB liés vivent dans le repli « détail du bâti » ci-dessous). */}
      {!detailOnly && bati && (
        <Case titre="Bâtiments recensés"><Lignes>
          <Ligne label="Bâtiments selon l’IGN" valeur={nb ?? 'Non comptés'} />
          <Ligne label="Référentiel national des bâtiments" valeur={nbRnb} />
          <Ligne label="Adresses recensées" valeur={nbBan} />
        </Lignes></Case>
      )}

      {b.hauteur_discordante && (
        <div data-hauteur-discordante>
          <Badge ton="ambre">Sources discordantes</Badge>
          <p className="mt-0.5 text-[11px] leading-snug text-amber">
            {b.hauteur_discordance_motif === 'faîtage aberrant'
              ? <>Faîtage mesuré {fmtDec(b.hauteur_faitage_m)} m — valeur physiquement impossible, mesure à écarter.</>
              : b.hauteur_discordance_motif === 'faîtage sous la hauteur BD TOPO'
              ? <>Faîtage LiDAR {fmtDec(b.hauteur_faitage_m)} m sous la hauteur BD TOPO {fmtDec(b.hauteur_bdtopo_m)} m — un faîtage ne peut pas être sous l'égout : mesure LiDAR à vérifier sur photo aérienne.</>
              : <>Égout LiDAR {fmtDec(b.hauteur_egout_m)} m · BD TOPO {fmtDec(b.hauteur_bdtopo_m)} m — écart{b.ecart_egout_bdtopo_m != null ? ` de ${fmtDec(Math.abs(b.ecart_egout_bdtopo_m))} m` : ''} sur la même grandeur, à vérifier sur photo aérienne.</>}
          </p>
        </div>
      )}

      {/* FICHE-FIX-4 (Lot E) — le DÉTAIL du bâti dans un Repli : égout LiDAR, hauteur BD TOPO, nature
          du toit (grise « non disponible » quand non relevée), pente, CoSIA détecté, DPE, BAN PLUS,
          et les RNB liés (plus de tuile « nature du toit — non disponible » dans le flux). */}
      {bati && (
        <Repli label="détail du bâti">
          <Lignes>
            {/* FICHE-ORFEVRERIE-1 (reprise, pt 4) — l'égout mesuré est désormais une TUILE d'en-tête
                (à côté du faîtage) ; le repli ne garde que la comparaison BD TOPO et le reste du détail. */}
            {faitageSourced && b.hauteur_bdtopo_m != null && (
              <Ligne label="Hauteur BD TOPO (≈ égout)" valeur={<>{fmtDec(b.hauteur_bdtopo_m)} <small>m</small></>} ton={egoutTon} />
            )}
            <Ligne label="Nature du toit" valeur={toit ? toit.libelle : 'non disponible'} ton={toitServi ? undefined : 'gris'} />
            {toitServi && toit?.pente_mediane_deg != null && (
              <Ligne label="Pente du toit" valeur={<>{Math.round(toit.pente_mediane_deg)}<small>°</small></>} />
            )}
            {b.cosia_detecte_m2 != null && (
              <Ligne label="Bâti détecté (CoSIA)" ton="gris" valeur={<>~{fmtInt(b.cosia_detecte_m2)} <small>m² — non cartographié BD TOPO</small></>} />
            )}
            {dpe && (
              <Ligne label="DPE du bâtiment"
                valeur={<>{dpe.etiquette}{dpe.etiquette_ges ? <> / GES {dpe.etiquette_ges}</> : null}{dpe.annee ? <> <small>({dpe.annee})</small></> : null}</>} />
            )}
            {b.adresses_bati && nbBan > 0 && (
              <Ligne label="Adresses BAN PLUS"
                valeur={<>{b.adresses_bati.adresses} <small>adr. · {b.adresses_bati.batiments} bât.</small></>} />
            )}
            {(b.rnb ?? []).map((r) => (
              <Ligne key={r.rnb_id} label="RNB"
                valeur={<a href={r.lien} target="_blank" rel="noreferrer" className="font-mono text-[12px] text-mint hover:underline">{r.rnb_id} ↗</a>} />
            ))}
          </Lignes>
          {toitServi && toit?.methode && <FactNote>{toit.methode}</FactNote>}
        </Repli>
      )}

      {/* KELFONCIER-FIX-1 (Lot H) — ÉTABLISSEMENTS (SIRENE, rattachés par l'adresse BAN). Les 3
          premiers visibles, le reste derrière un Repli (aucune donnée cachée). */}
      {etab && etab.n > 0 ? (
        <div data-etablissements><Case titre={`Établissements sur la parcelle${etab.n > etab.affiches ? ` (${etab.affiches} sur ${etab.n})` : ` (${etab.n})`}`}>
          <Lignes>{etabList.slice(0, 3).map((e) => <EtabLigne key={e.siret} e={e} />)}</Lignes>
          {etabList.length > 3 && (
            <Repli compteur={etabList.length - 3} label="autres établissements">
              <Lignes>{etabList.slice(3).map((e) => <EtabLigne key={e.siret} e={e} />)}</Lignes>
            </Repli>
          )}
          <FactNote>{etab.note}</FactNote>
        </Case></div>
      ) : (!bati && (
        <Lignes><Ligne label="Établissements sur la parcelle" valeur={<>aucun <small>Répertoire des entreprises, adresse exacte</small></>} ton="gris" /></Lignes>
      ))}

      <FactNote>Bâti existant — {b.source_bati}.</FactNote>
    </div>
  )
}

/** §2 Terrain — ce qui touche le sol : surface au sol libre + artificialisation (OCS GE). */
export function TerrainDuBienBlock({ f }: { f: Fiche }) {
  const b = f.le_bien
  if (!b || !b.disponible) return null
  return (
    <div data-le-bien-terrain>
      <FactRow label="Sol libre"
        value={b.surface_libre_m2 != null ? <>{fmtInt(b.surface_libre_m2)} <small>m²</small></> : 'non déterminée'}
        tone={b.surface_libre_m2 != null ? undefined : 'mute'} />
      {/* REPARATIONS-1 lot 5 — artificialisation OFFICIELLE (OCS GE, donnée d'îlot), aucun effet score. */}
      {/* FICHE-V8 point C — millésime OCS GE retiré (date de mise à jour de la donnée). */}
      {b.ocsge?.part_artif_pct != null && (
        <FactRow label="Sol artificialisé" value={<>{b.ocsge.part_artif_pct.toLocaleString('fr-FR')}<small> % — OCS GE, îlot</small></>}
          src={b.ocsge.source} />
      )}
      {/* DONNEES-2 — CoSIA COMPLÈTE OCS GE : couverture du sol de la parcelle à 20 cm, 3 parts en
          complément (ni doublon ni remplacement : imperméabilisé ≠ artificialisé, maille = parcelle). */}
      {b.cosia_couverture && (
        <>
          {b.cosia_couverture.part_impermeabilisee_pct != null && (
            <FactRow label="Part imperméabilisée" value={<>{b.cosia_couverture.part_impermeabilisee_pct.toLocaleString('fr-FR')}<small> %</small></>}
              src={b.cosia_couverture.source} />
          )}
          {b.cosia_couverture.part_vegetalisee_boisee_pct != null && (
            <FactRow label="Part végétalisée / boisée" value={<>{b.cosia_couverture.part_vegetalisee_boisee_pct.toLocaleString('fr-FR')}<small> %</small></>}
              src={b.cosia_couverture.source} />
          )}
          {b.cosia_couverture.part_sol_nu_pct != null && (
            <FactRow label="Part sol nu" value={<>{b.cosia_couverture.part_sol_nu_pct.toLocaleString('fr-FR')}<small> %</small></>}
              src={b.cosia_couverture.source} />
          )}
        </>
      )}
    </div>
  )
}

/** §1 Identité — historique cadastral officiel (filiation DFI).
 *  FICHES-V9 (planche Identite-connu) — DEUX lignes étiquetées : « Issue de la parcelle » → IDU parent
 *  cliquable (ouvre sa fiche) ; « Division » → date · nature. Plus de source interne ici : la ligne
 *  DGFiP unique vit en pied de la section Identité (on ne la duplique pas). */
export function FiliationBlock({ f }: { f: Fiche }) {
  if (!f.filiation) return null
  const fi = f.filiation
  const focusParcelle = useApp((s) => s.focusParcelle)
  return (
    <div data-le-bien-filiation><Case titre="Filiation cadastrale">
      <Lignes>
        {fi.meres?.map((m) => (
          <Ligne key={`m-${m.idu}-${m.date}`} label="Issue de la parcelle"
            valeur={<button type="button" data-filiation-parent={m.idu} onClick={() => focusParcelle(m.idu, { fiche: true })}
              className="font-mono text-mint underline hover:no-underline">{m.idu}</button>} />
        ))}
        {fi.meres?.map((m) => ((m.date || m.nature) && (
          <Ligne key={`d-${m.idu}-${m.date}`} label="Division"
            valeur={<>{m.date ? <span className="font-mono">{fmtDateNum(m.date)}</span> : null}{m.date && m.nature ? ' · ' : ''}{m.nature ?? null}</>} />
        )))}
        {fi.filles?.map((x) => (
          <Ligne key={`f-${x.idu}-${x.date}`} label="A donné"
            valeur={<><button type="button" data-filiation-fille={x.idu} onClick={() => focusParcelle(x.idu, { fiche: true })}
              className="font-mono text-mint underline hover:no-underline">{x.idu}</button>{x.date ? <small> · {fmtDateNum(x.date)}</small> : null}{x.nature ? <small> · {x.nature}</small> : null}</>} />
        ))}
      </Lignes>
    </Case></div>
  )
}

export function LeBienSection({ f }: { f: Fiche; idu: string }) {
  const b = f.le_bien
  if (!b || !b.disponible) return null   // rien d'évaluable → pas de bloc creux
  const nb = b.nb_batiments
  const hauteurMesuree = hauteurBienMesuree(b)
  const contexteBien = hauteurMesuree
    ? `${b.occupation_label || 'bâti existant'} · ${hauteurMesuree}`
    : (b.occupation_label || 'bâti existant')
  return (
    <RefDrawer id="le_bien" icon={IC.faisa} name="Le bien"
      context={contexteBien}
      value={nb != null && nb > 0
        ? <Badge ton="vert">{nb} bâtiment{nb > 1 ? 's' : ''}</Badge>
        : <Badge ton="vert">terrain nu</Badge>}>
      <div className="flex flex-col gap-3">
        <BatiBlock f={f} />
        <TerrainDuBienBlock f={f} />
        <FiliationBlock f={f} />
      </div>
    </RefDrawer>
  )
}
