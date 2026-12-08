/**
 * fiche/blocks.tsx — FICHE-RANGEMENT-2 Lot 1 (étape 2).
 *
 * Blocs de contenu EXTRAITS de Fiche.tsx pour casser le cycle d'import : les futures sections
 * (`sections/*.tsx`) doivent pouvoir composer ces blocs SANS importer Fiche.tsx (qui les importe
 * en retour). Aucun changement de comportement — pur déplacement (mêmes composants, mêmes rendus).
 * N'importe QUE des primitives + blocs feuilles (cycle-free, comme les autres sous-composants).
 */
import { useState } from 'react'
import { Trace } from '../../lib/trace'
import { fmtInt } from '../../lib/format'
import type { FicheZoneDestinations, ReglementPlu, PluException } from '../../lib/types'
import { BlocIndisponible } from './BlocIndisponible'
import { DestinationBadge } from '../outils/DestinationSelect'   // DESTINATIONS-1 (X4.2) — pastille contour partagée
import { GroupLabel, FactNote } from './primitives'
// KELFONCIER-FIX-2 (Lot G) — les règles-valeurs de la zone passent en Tuiles de la maquette v3.
import { Tuiles, type Tuile, InfoI } from './formes'
// PLU-EXCEPTIONS-1 — l'exception au règlement, affichée sous le « i » de la tuile de règle.
import { ExceptionTip } from './PluExceptionTip'

// RECETTE-2 (A5b) — les 6 tuiles « non calibré » pour les zones A/N sont retirées (décision Vic 05/10) :
// une zone non indexée affiche désormais le seul paragraphe servi (z.note), pas 6 tuiles vides.

// FICHE-FIX-5 (Lot E) — libellé de règle en forme COURTE (la tuile ne tronque plus).
function shortReglLabel(l: string): string {
  const s = l.toLowerCase()
  if (/hauteur/.test(s)) return 'Hauteur'
  if (/emprise/.test(s)) return 'Emprise'
  if (/recul/.test(s) && /voie/.test(s)) return 'Recul voie'
  if (/recul/.test(s) && /(limite|s[ée]par)/.test(s)) return 'Recul limites'
  if (/pleine.?terre|espace.?vert|v[ée]g[ée]tal/.test(s)) return 'Pleine terre'
  if (/stationnement|parking/.test(s)) return 'Stationnement'
  return l
}
// Valeur COURTE : « 18 m au faîtage » → « 18 m » ; « 1 place / logement » → « 1 / logt ».
function shortReglValeur(v: string): string {
  // FICHE-ORFEVRERIE-1 (Lot A, pt 3) — un recul CALCULÉ (formule) est une règle à part entière : on en
  // garde la contrainte dimensionnante (« sur limite · ou L ≥ h/2 »), pas la phrase entière du PLU
  // (qui reste lisible via « voir l'article »). Sans ça la tuile tombait sur un « — » muet.
  if (/limite\s+s[ée]par|h\s*\/\s*2|\bL\s*≥|retrait/i.test(v)) {
    const parts: string[] = []
    if (/sur\s+(?:1|une|2|deux|la|les)\s+limite/i.test(v)) parts.push('sur limite')
    const h2 = /h\s*\/\s*2/i.test(v)
    const plancher = v.match(/plancher\s+(\d[\d.,]*)\s*m/i) || v.match(/(\d[\d.,]*)\s*m\b/i)
    if (h2) parts.push(`${parts.length ? 'ou ' : ''}L ≥ h/2`)
    else if (plancher) parts.push(`${parts.length ? 'ou ' : ''}L ≥ ${plancher[1].replace('.', ',')} m`)
    if (parts.length) return parts.join(' ')
  }
  // « 18 m au faîtage » → « 18 m » (l'unité est déjà là) ; « R+2 au faîtage » → « R+2 ».
  const s = v.trim().replace(/\s+au\s+fa[iî]t\w*.*/i, '').replace(/\s+à\s+l['’]égout.*/i, '')
  const place = s.match(/(\d[\d.,]*)\s*place/i)
  if (place && /logement|logt|lgt/i.test(s)) return `${place[1].replace('.', ',')} / logt`
  return s.replace(/\.(\d)/, ',$1')
}

// ── M9 lot 4 — ligne « Destinations » de la zone (résumé + dépliable) ──
export function ZoneDestinationsLigne({ d }: { d: FicheZoneDestinations }) {
  const [open, setOpen] = useState(false)
  // phrase seule (non calibrée / zone non lue) — dite telle quelle, rien à déplier
  if (d.phrase && !d.lignes?.length) {
    return <p data-fiche-destinations className="mt-1 text-[10.5px] text-txt-mut">Destinations · {d.phrase}</p>
  }
  const resume = [
    d.autorisees?.length ? `${d.autorisees.length} autorisée${d.autorisees.length > 1 ? 's' : ''}` : null,
    d.interdites?.length ? `${d.interdites.length} interdite${d.interdites.length > 1 ? 's' : ''}` : null,
    d.sous_conditions?.length ? `${d.sous_conditions.length} sous condition` : null,
    d.seuil_commerce_m2 != null
      ? `commerce ≤ ${fmtInt(d.seuil_commerce_m2)} m²${d.seuil_commerce_type === 'emprise_sol' ? ' (emprise au sol)' : ''}` : null,
  ].filter(Boolean).join(' · ')
  return (
    <div data-fiche-destinations className="mt-1">
      <button type="button" aria-expanded={open} className="fd" onClick={() => setOpen(v => !v)}>
        <span><b>Destinations</b>{resume ? ` · ${resume}` : ''}</span>
        <span className="fd-act">{open ? 'Replier' : 'Déplier'}</span>
      </button>
      {open && (
        <div className="mt-1 flex flex-col gap-1 border-l border-line-2 pl-2.5">
          {d.lignes!.map((l) => (
            <div key={l.sous_destination} className="flex items-start gap-2">
              <DestinationBadge etat={l.statut_effectif} />
              {/* la phrase SERVIE, telle quelle (libellé + verdict + article/page/millésime + CDAC) */}
              <span className="min-w-0 flex-1 text-[10.5px] leading-snug text-txt-mut">{l.phrase}</span>
            </div>
          ))}
          {(d.millesime || d.referentiel) && (
            <p className="text-[9.5px] leading-snug text-txt-dim">
              {d.millesime ? `PLU millésime ${d.millesime}` : ''}
              {d.millesime && d.referentiel ? ' · ' : ''}
              {d.referentiel ? `référentiel : ${d.referentiel}` : ''}
            </p>
          )}
        </div>
      )}
    </div>
  )
}

// ── M9 lot 2 — Règlement PLU par zone (règles + valeurs, destinations, à-cheval) ──
// FICHE-ORFEVRERIE-1 (Lot A pt 10 · reprise pt 9) — `tcsp` : une station de GARE / transport public
// GUIDÉ (téléphérique, tram) OU en site propre sous 800 m. L151-36 (loi 2025-1129) couvre les trois :
// le plafond s'impose au PLU (≤ 1 place/logement) → la tuile Stationnement le DIT, avec le MODE.
export function ReglementPluBlock({ rp, tcsp }: { rp: ReglementPlu; tcsp?: { station: string; distance_m: number; sous_800m: boolean; mode?: string } | null }) {
  if (rp.indisponible) return <BlocIndisponible titre="Règlement PLU" />   // M125 — panne ≠ absence
  const tcspPlafond = !!tcsp?.sous_800m
  // M62-P1 (j) / RECETTE-PROD-1 (A1) : la note (phrase A/N non indexée) est rendue UNE SEULE FOIS, par
  // zone, dans la branche non-indexée ci-dessous (gardée sur la famille A/N). Le rendu commun dédoublé a
  // été retiré (il la ré-affichait sous les lignes).
  // COUCHES-1 lot 3 (item 12 / B4) — parcelle À CHEVAL sur plusieurs zones du PLU : la fiche dit la
  // vérité (toutes les zones et leur SURFACE respective), là où la couche « par parcelle » ne montre
  // que la zone dominante.
  const partsConnues = rp.zones.filter((z) => typeof z.part === 'number')
  // FRONT-CHIFFRES-2 (F21) — « à cheval » servi par la cascade (seuil SEUIL_A_CHEVAL_PCT au back) ;
  // le front ne recalcule plus `part[0] < 0,9`. Repli sur l'ancien calcul si le drapeau n'est pas servi.
  const aCheval = rp.a_cheval ?? (partsConnues.length >= 2 && (partsConnues[0].part ?? 1) < 0.9)
  const pct = (p?: number | null) => (typeof p === 'number' ? `${Math.round(p * 100)} %` : null)
  return (
    <div data-reglement-plu>
      {aCheval && (
        <div data-plu-a-cheval className="mb-2 rounded-md border border-amber/40 bg-amber/10 px-2.5 py-1.5 text-[11px] text-txt">
          <b>Parcelle à cheval sur {partsConnues.length} zones du PLU.</b> La colorisation « par parcelle »
          n’affiche que la zone dominante — voici la surface réelle de chacune :
          <span className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5">
            {partsConnues.map((z, i) => (
              <span key={i} className="tabular-nums">{z.zone} <span className="text-txt-hi">{pct(z.part)}</span></span>
            ))}
          </span>
          <span className="mt-1 block text-txt-dim">Tracé officiel : couche « Limites officielles du PLU » (sous-option du zonage sur la carte).</span>
        </div>
      )}
      {rp.zones.map((z, i) => (
        <div key={i}>
          <GroupLabel right={z.url
            ? <a data-plu-link className="f-ref" href={z.url} target="_blank" rel="noreferrer">{z.calibree ? 'voir l’article' : 'voir le règlement'}</a>
            : undefined}>
            Règlement — zone <Trace id="zone_plu_famille"><span>{z.zone}</span></Trace>{aCheval && pct(z.part) ? <span className="text-txt-dim"> · {pct(z.part)} de la parcelle</span> : null}
          </GroupLabel>
          {z.regles_valeurs && z.regles_valeurs.length > 0 ? (
            // FICHE-FIX-5 (Lot E) — tuiles SANS troncature : libellé court (Hauteur · Emprise · Recul
            // voie · Recul limites · Pleine terre · Stationnement), valeur courte (« 10 m », « 50 % »,
            // « 1 / logt »), l'article en sous-ligne. Aucune donnée perdue (valeur pleine en `title`).
            <Tuiles cols={z.regles_valeurs.length >= 5 ? 3 : 2}
              items={z.regles_valeurs.map((rv): Tuile => {
                const exc = (rv.exceptions ?? []) as PluException[]
                // OUTIL-PLU-FIX-10 (LOT 4) — conditions du barème (logement social, part publique, lotissement) :
                // on les porte dans l'infobulle de la tuile, à côté des exceptions.
                const conds = (rv.conditions ?? []) as { texte: string }[]
                // FICHE-ORFEVRERIE-1 (Lot A, pt 3) — jamais un « — » muet. Une règle SERVIE (chiffre /
                // texte / formule calculée) se montre (abrégée). « non réglementé » (état 'absent', mais
                // la zone EST calibrée → l'article a été lu) se DIT en toutes lettres (gris) et se
                // distingue de « non calibré » (règle non lue, valeur vide). « — » ne reste que si la
                // règle n'a strictement aucune valeur ET aucun état exploitable.
                const hasVal = !!(rv.valeur && String(rv.valeur).trim())
                const reglee = (rv.etat === 'chiffre' || rv.etat === 'texte' || rv.etat === 'formule') && hasVal
                const valeur = reglee ? shortReglValeur(String(rv.valeur))
                  // EXPORTS-FIX-4 (F11) — « non réglementé » sans article cité = règle non trouvée : même mot
                  // que le Dossier et le Comparatif.
                  // FICHE-V8 point 8 — distinguer les deux cas, sans rien affirmer de faux :
                  //  · article cité mais aucune valeur → le règlement NE RÉGLEMENTE PAS (« Non réglementée ») ;
                  //  · aucun article trouvé pour cette zone → valeur NON LOCALISÉE (« non précisée au règlement »),
                  //    jamais présentée comme « non réglementée » (ce qui serait une affirmation non prouvée).
                  : rv.etat === 'absent' ? (!rv.reference ? 'non précisée au règlement' : hasVal ? shortReglValeur(String(rv.valeur)) : 'Non réglementée')
                  : hasVal ? shortReglValeur(String(rv.valeur)) : 'non calibré'
                // FICHE-ORFEVRERIE-1 (Lot A, pt 10) — Stationnement + TCSP sous 800 m : on étiquette le
                // plafond légal qui s'impose au PLU (L151-36, loi 2025-1129 — au plus 1 place/logement).
                const estStationnement = shortReglLabel(rv.libelle) === 'Stationnement'
                const tcspSous = estStationnement && tcspPlafond
                const reference = rv.reference?.replace(/\s*\((PLU|GPU)[^)]*\)/i, '').replace(/^Zone \S+ /, '').replace(/\bp\.(\d)/g, 'p. $1').trim()
                return {
                  label: shortReglLabel(rv.libelle),
                  valeur,
                  // FICHE-ORFEVRERIE-1 (Lot C, pts 21 & 22) — plus de « (PLU » tronqué : on retire le
                  // parenthétique « (PLU, calibrage validé) » proprement (au lieu de couper au 1ᵉʳ virgule),
                  // et on normalise « p.68 » → « p. 68 » (espace).
                  sous: estStationnement && rv.url && reference
                    ? <>{tcspSous && <span>plafond TCSP ≤ 800 m ({tcsp!.distance_m} m) · </span>}
                        <a className="f-ref" href={rv.url} target="_blank" rel="noreferrer">{reference}</a></>
                    : tcspSous ? `plafond TCSP ≤ 800 m (${tcsp!.distance_m} m)` : reference,
                  ton: reglee ? undefined : 'gris',
                  // PLU-EXCEPTIONS-1 — la tuile porte un point d'exception + un « i » qui ouvre le
                  // texte (verbatim), l'article et la page. Une règle sans exception n'affiche rien.
                  marque: exc.length > 0 || conds.length > 0 || undefined,
                  info: exc.length > 0
                    ? <InfoI aria={`Exception au règlement — ${rv.libelle}`} tip={<ExceptionTip regle={rv.libelle} exceptions={exc} />} />
                    : conds.length > 0
                    ? <InfoI aria={`Conditions du barème — ${rv.libelle}`} tip={<div className="flex flex-col gap-1">{rv.reference && <div className="text-txt-mut">{rv.reference.replace(/\s*\((PLU|GPU)[^)]*\)/i, '').trim()}</div>}{conds.map((c, k) => <div key={k}>· {c.texte}</div>)}</div>} />
                    : tcspSous
                    ? <InfoI aria="Plafond TCSP" tip={`Station de ${tcsp!.mode ?? 'transport collectif en site propre'} « ${tcsp!.station} » à ${tcsp!.distance_m} m : à moins de 800 m d'une gare ou d'une station de transport public guidé / en site propre, le PLU ne peut pas exiger plus d'une place de stationnement par logement (0,5 pour le logement social) — art. L151-34 à L151-36 du code de l'urbanisme (loi n° 2025-1129). Reste à instruire la qualité de la desserte.`} />
                    : undefined,
                }
              })} />
          ) : (
            // RECETTE-2 (A5b, décision Vic 05/10) — pour une zone NON indexée (A/N), on ne montre plus
            // 6 tuiles « non calibré » vides (FICHE-FIX-4 Lot F) mais le SEUL paragraphe servi
            // (z.note = « Le règlement des zones agricoles et naturelles n'est pas indexé… »). Le
            // règlement écrit reste lié (en-tête « voir le règlement »), les articles listés dessous.
            <>
              {/* RECETTE-PROD-1 (A1) — la note « zones agricoles et naturelles non indexées » ne doit
                  s'afficher QU'EN zone A/N (elle apparaissait sur Ub, zone U). Garde sur la famille servie. */}
              {z.note && !rp.zones.slice(0, i).some(previous => previous.note === z.note) && (rp.zone_famille === 'A' || rp.zone_famille === 'N') && <p className="text-[12px] leading-snug text-txt-mut">{z.note}</p>}
              {z.articles.length > 0 && (
                <ul className="mt-1 flex flex-col gap-0.5">
                  {z.articles.slice(0, 6).map((a, j) => (
                    <li key={j} className="text-[11.5px]">
                      <a className="f-ref" href={a.url ?? z.url ?? '#'} target="_blank" rel="noreferrer">{a.reference}</a>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
          {/* PLU-FIX-1 (D1) — hauteur non déterminée pour la parcelle : la tuile ne montre que la fourchette
              abrégée (« 4 à 15 m ») ; la note servie dit la phrase entière (« selon le secteur — plan des
              hauteurs à consulter », article et page) et que la capacité n'est pas calculée. */}
          {z.hauteur_a_verifier && z.note && z.regles_valeurs && z.regles_valeurs.length > 0 && (
            <p data-hauteur-a-verifier className="mt-1 text-[12px] leading-snug text-amber">{z.note}</p>
          )}
          {/* DESTINATIONS-1 (X4.2) — la ligne « Destinations » de la zone (résumé + dépliable). */}
          {z.destinations && <ZoneDestinationsLigne d={z.destinations} />}
          {/* RECETTE-2 (A5b) — z.note (phrase zone A/N non indexée) est désormais rendu DANS la branche
              non-indexée ci-dessus (plus de doublon ici). */}
        </div>
      ))}
      {/* RECETTE-PROD-1 (A1) — le rendu commun de la note (doublon résiduel : elle est déjà rendue par
          zone ci-dessus, cf. commentaire RECETTE-2 A5b) est retiré → la note ne s'affiche plus deux fois. */}
      <FactNote>{rp.disclaimer}</FactNote>
    </div>
  )
}

// FINITIONS-1 (P13) — le bloc « Demander à l'IA de traduire le PLU » (composant TraducteurBloc) est
// SUPPRIMÉ. La règle de zone reste servie par ReglementPluBlock (règlement écrit opposable).
