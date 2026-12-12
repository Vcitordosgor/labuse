import { useState, type ReactNode } from 'react'
import { PlanMasseSvg } from '../PlanMasseSvg'
import type { EtudeControle, EtudeVariante } from '../../../lib/api'
import { fmtDec, fmtInt } from '../../../lib/format'

// Référence courte d'un contrôle/règle : « UA 2.4 · p. 18 » extraite de la citation serveur (sinon null).
function refArticle(c: { citation?: string | null; regle?: string }): string | null {
  const src = c.citation || c.regle || ''
  const m = src.match(/art\.?\s*([^·—]+?)\s*(?:·\s*p\.?\s*(\d+))?\s*(?:—|$|«)/i)
  if (m) return `${m[1].trim()}${m[2] ? ` · p. ${m[2]}` : ''}`
  const p = src.match(/approuvé[^»]*|PPR[^»]*|Document graphique[^»]*|Code de l'urbanisme[^»]*/i)
  return p ? p[0].trim().replace(/\s*«.*$/, '') : null
}

// Développe les sigles d'urbanisme en toutes lettres (le mandat : « sans sigles ni noms techniques »).
function sansSigles(s: string): string {
  return s
    .replace(/\bemplacement_reserve\b/gi, 'emplacement réservé')
    .replace(/\bEBC\b/g, 'espace boisé classé').replace(/\bebc\b/g, 'espace boisé classé')
    .replace(/\bSUP\b/g, 'servitude d\'utilité publique').replace(/\bsup\b/g, 'servitude d\'utilité publique')
    .replace(/\bER\b/g, 'emplacement réservé')
}
// Format français des nombres : m² arrondi à l'entier, autres décimaux en virgule.
function nombresFr(s: string): string {
  return s.replace(/(\d+)\.(\d+)\s*m²/g, (_m, a, b) => `${fmtInt(Math.round(parseFloat(`${a}.${b}`)))} m²`)
          .replace(/(\d+)\.(\d+)(?=\s*(?:m\b|%|places?\b))/g, (_m, a, b) => `${a},${b}`)
}
const estDumpTechnique = (t: string) =>
  /\b(lots|batiment|sous_sol|ebc|sup)\b\s*[:,]/i.test(t) || /^(ebc|sup|lots|batiment|sous_sol)(\s*,\s*(ebc|sup|lots|batiment|sous_sol))*$/i.test(t)

// Nom du contrôle SANS sigle (le reste des noms moteur est déjà en clair ; PPR reste, utilisé par la maquette).
export function nomControle(nom: string): string {
  if (/ER \/ EBC \/ SUP/i.test(nom)) return 'Espace boisé et servitudes'
  return nom
}
const cap1 = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
// Reformule « touche : X, Y[, Z] » en phrase simple « Le X et le Y sont concernés. »
function reformuler(s: string): string {
  const m = /^touche\s*:\s*(.+)$/i.exec(s.trim())
  if (m) {
    const items = m[1].split(',').map((x) => x.trim()).filter(Boolean)
    const art = (x: string) => (/^[aeiouéèêh]/i.test(x) ? `l'${x}` : `le ${x}`)
    const liste = items.map(art)
    const phrase = liste.length > 1 ? `${liste.slice(0, -1).join(', ')} et ${liste[liste.length - 1]}` : liste[0]
    return cap1(`${phrase} ${items.length > 1 ? 'sont' : 'est'} concerné${items.length > 1 ? 's' : ''}.`)
  }
  return s
}
function texte(s?: string | null) {
  const t = s?.trim()
  if (!t || /^[-—]$/.test(t)) return ''
  if (estDumpTechnique(t) && !t.split(',').every(x => /^(?:emplacement_reserve|ebc|sup|servitude)$/i.test(x.trim()))) return ''
  return reformuler(sansSigles(nombresFr(t)).replace(/\s*Source\s*:\s*https?:\/\/\S+/i, '').trim())
}

// Ne jamais déduire une conformité d'une mesure. Le texte complet reste accessible au clic.
function resumeControle(s: string) {
  const hauteur = s.match(/^(.+?) · hauteur aval estimée .*? · (dépassement potentiel [\d,]+ m)\./)
  if (hauteur) return `${hauteur[1]} · ${hauteur[2]}`
  if (s.startsWith('aucun raccord hors zone rouge trouvé')) return 'Aucun raccord trouvé hors zone rouge'
  if (s.startsWith('servitude(s) présente(s) non interprétée(s)')) return 'Servitudes non interprétées'
  if (s.includes('autres servitudes non interprétées')) return 'Autres servitudes à vérifier'
  if (s.startsWith('à vérifier au règlement (local vélos)')) return 'Local vélos non modélisé'
  if (s.startsWith("rampe d'accès au sous-sol de ")) return s.replace("rampe d'accès au sous-sol de ", 'Rampe de ')
  if (s.startsWith("prescriptions identifiées — Qualifier l'aléa inondation")) return 'Risque d’inondation à qualifier'
  if (s.startsWith('article localisé, application à instruire')) return 'Application de la règle à instruire'
  if (s.startsWith('source incohérente —')) return 'Sources contradictoires'
  return cap1(s.split(/(?<=[.!?])\s+(?=[A-ZÀ-Ý])/)[0])
}

export function ControleLigne({ c, voir }: { c: EtudeControle; voir?: () => void }) {
  const ton = c.resultat === 'Échoué' ? 'text-coral' : c.resultat === 'À confirmer' ? 'text-amber' : c.resultat === 'Réussi' ? 'text-mint' : 'text-txt-mut'
  const nom = nomControle(c.nom)
  const article = nom.match(/ \((U[A-Z0-9]+ \d+(?:\.\d+)*)\)$/)
  const ref = refArticle(c)
  const sources = [article?.[1] && !ref?.startsWith(article[1]) ? article[1] : null, ref].filter(Boolean)
  const zone = nom === 'PPR — instruction par zone' && ref?.match(/^PPR ([A-Z]+[0-9][A-Z0-9]*)\s/)
  const titre = zone ? `PPR · zone ${zone[1]}` : article ? nom.slice(0, article.index) : nom
  const mesure = texte(c.mesure)
  const detail = texte(c.detail)
  const principal = mesure || detail || texte(c.regle)
  const court = resumeControle(principal)
  const suite = detail && detail !== principal ? detail : ''
  const depliable = !!(sources.length || voir || suite || court !== cap1(principal) || principal.length > 34)
  const entete = <>
    <span className="flex items-start justify-between gap-1.5">
      <span className="min-w-0 font-medium text-txt-hi">{titre}</span>
      <span className={`mt-0.5 shrink-0 text-[11px] ${ton}`}>{c.resultat}</span>
    </span>
    <span className="flex min-w-0 items-center gap-1 text-xs text-txt-mut">
      <span className={depliable ? 'min-w-0 flex-1 break-words group-open:hidden' : ''}>{court}</span>
      {depliable && <>
        <span className="sr-only group-open:hidden">Voir le détail</span>
        <span className="hidden flex-1 text-mint group-open:block">Réduire</span>
        <span aria-hidden="true" className="text-mint group-open:rotate-180">⌄</span>
      </>}
    </span>
  </>
  return <div data-controle-etude className="border-t border-line py-1.5 text-sm">
    {depliable ? <details className="group">
      <summary className="cursor-pointer list-none rounded-sm hover:bg-surface-3 [&::-webkit-details-marker]:hidden">{entete}</summary>
      <div className="mt-1 space-y-1 break-words text-xs leading-5 text-txt-mut">
        {zone && <p>{nom}</p>}
        {principal && <p>{principal}</p>}
        {suite && <p>{suite}</p>}
        {sources.map(r => <p key={r} className="text-txt">{r}</p>)}
        {voir && <button type="button" onClick={voir} className="text-mint underline underline-offset-2">Isoler sur le plan</button>}
      </div>
    </details> : entete}
  </div>
}

function Alerte({ phrase, children }: { phrase: string; children: ReactNode }) {
  return <div data-alerte-etude className="rounded-md border border-amber/40 px-3 py-2 text-[13px] leading-5">
    <details className="group">
      <summary className="flex cursor-pointer list-none flex-wrap items-baseline justify-between gap-x-3 text-amber [&::-webkit-details-marker]:hidden">
        <span>{phrase}</span>
        <span className="text-xs text-mint group-open:hidden">Voir le détail</span>
        <span className="hidden text-xs text-mint group-open:inline">Réduire</span>
      </summary>
      <div className="mt-2 space-y-1 border-t border-amber/20 pt-2 text-xs leading-5 text-txt">{children}</div>
    </details>
  </div>
}

type Liaison = EtudeVariante['stationnement']['liaison']

type TracesPlaces = { schema_svg: string; numeros: number[]; changements_de_sens?: number[] }

function PlanDeGiration({ traces, total }: { traces: TracesPlaces; total: number }) {
  const [choix, choisir] = useState(traces.numeros[0] ?? 1)
  const numero = choix <= total ? choix : traces.numeros[0] ?? 1
  const indice = traces.numeros.indexOf(numero)
  const reprises = traces.changements_de_sens?.[indice]
  return <>
    <label className="my-2 flex items-center gap-2">Place à examiner
      <select value={numero} onChange={(e) => choisir(Number(e.target.value))} className="rounded border border-line-2 bg-surface-1 px-2 py-1 text-txt-hi">
        {Array.from({ length: total }, (_, i) => <option key={i+1} value={i+1}>Place {i+1}</option>)}
      </select>
    </label>
    <p>{indice < 0 ? 'Aucun trajet trouvé pour cette place.' : reprises === 0 ? 'Trajet sans changement de sens.'
      : reprises === 1 ? 'Un changement de sens.' : reprises == null ? 'Nombre de changements de sens inconnu.' : `${reprises} changements de sens.`}</p>
    <div onPointerUp={e => {
      const cible = e.target instanceof Element ? e.target.closest('[data-place-essai]') : null
      const place = Number(cible?.getAttribute('data-place-essai'))
      if (Number.isInteger(place) && place >= 1 && place <= total) choisir(place)
    }}>
      <PlanMasseSvg svg={traces.schema_svg} groupesCaches={Array.from({ length: total }, (_, i) => i+1)
        .filter(n => n !== numero).flatMap(n => [`g-place-${n}`, `g-trajet-${n}`])} />
    </div>
  </>
}

export function AlertesPlan({ decision, liaison, voirCoupure }: {
  decision: EtudeVariante['decision']; liaison: Liaison; voirCoupure: () => void
}) {
  const lecture = decision?.lecture
  const manquants = decision?.lignes.filter(l => l.manque != null && l.manque > 0)
    .map(l => `${l.manque} ${l.type}`).join(', ')
  const [coupure, ...justification] = lecture?.acces_isole?.split(/(?<=\.)\s+/) ?? []
  // Certaines révisions donnent seulement l’emprise en m². Le décompte des logements
  // tient dans une phrase distincte, produite après recoupement de tous les modules.
  const compteArchive = Number(justification[justification.length - 1]?.match(/^(\d+) logements? dessinés? se (?:trouve|trouvent) dans ce secteur\.$/)?.[1])
  const nombreIsole = decision?.coherent && decision.plan != null && compteArchive > 0 && compteArchive <= decision.plan ? compteArchive : null
  const decisionAcces = nombreIsole === 1 ? 'Faites vérifier la desserte du logement isolé par le PPR.'
    : nombreIsole ? `Faites vérifier la desserte des ${nombreIsole} logements isolés par le PPR.` : coupure
  const manoeuvre = liaison?.manoeuvre
  const ancienneProjection = manoeuvre && liaison?.raccord && !manoeuvre.virages_a_plat
  const essaiPalier = liaison?.autre_palier
  const approche = liaison?.approche_voie
  return <>
    {lecture?.objectif && <Alerte phrase={lecture.objectif_court ?? (decision?.demande != null && decision.coherent && manquants
      ? `Il manque ${manquants} pour atteindre les ${decision.demande} logements demandés.`
      : 'Le programme demandé reste à démontrer.')}>
      <p>{lecture.objectif}</p>
    </Alerte>}
    {decisionAcces && <Alerte phrase={decisionAcces}>
      {nombreIsole ? <p>{lecture?.acces_isole}</p> : justification.length > 0 && <p>{justification.join(' ')}</p>}
      <button type="button" className="text-mint underline" onClick={voirCoupure}>Voir la coupure</button>
    </Alerte>}
    {liaison && <Alerte phrase={ancienneProjection ? `${manoeuvre.places_avec_trajectoire} places atteintes en plan, avec des virages sur la pente à vérifier.` : liaison.avis?.split(/(?<=\.)\s+/)[0] ?? (liaison.reliees == null
      ? 'L’accès au sous-sol n’est pas démontré sur ce plan.'
      : `L’accès au sous-sol reste à valider (${liaison.reliees}/${liaison.total} ${liaison.total === 1 ? 'place reliée' : 'places reliées'} en plan au niveau −1).`)}>
      {liaison.avis && <p>{liaison.avis}</p>}
      <p>{liaison.motif}{liaison.reliees == null && ' Le sol disponible ne déduit pas de rampe.'}</p>
      {manoeuvre?.virages_a_plat && <p>Le véhicule descend dans l’axe du raccord. L’essai autorise un virage lorsque toute la carrosserie est sur le plancher du sous-sol.</p>}
      {ancienneProjection && <p>Cette révision a testé séparément la giration en plan et le profil dans l’axe de la rampe.</p>}
      {approche && <details><summary className="cursor-pointer text-mint">Du seuil à la rue</summary>
        <p>{approche.lecture ?? `Recherche sur ${approche.portee_m} m dans l’axe de la rampe · ${approche.etat}.`}</p>
        {approche.largeur_m != null && <p>Largeur de chaussée renseignée sur le tronçon · {approche.largeur_m.toLocaleString('fr-FR')} m.</p>}
        <p>{[approche.edition, approche.source_relief].filter(Boolean).join(' · ')}</p>
        {approche.virage && <>
          {approche.virage.essais.length === 0 && <p>Aucun virage direct trouvé sur le tronçon disponible avec le véhicule testé.</p>}
          {approche.virage.essais.map((essai, i) => <details key={i}>
            <summary className="cursor-pointer text-mint">Emprise à relever · arrivée {essai.depuis} · {fmtDec(essai.hors_m2, 1)} m² environ</summary>
            <div className="[&_svg]:max-h-64"><PlanMasseSvg svg={essai.schema_svg} /></div>
            <p>En orange, la partie du balayage hors de la chaussée modélisée et de la rampe. Le trait bleu suit l’essieu arrière. Nord en haut.</p>
            {essai.dans_assiette_hors_rampe_m2 >= 0.01 && <p>Ce trajet passe aussi dans l’assiette en dehors du dessin de la rampe.</p>}
          </details>)}
          <p>Essai en marche avant avec la Clio. La largeur IGN est répartie de part et d’autre de l’axe. Vérifier le sens de circulation et la largeur libre réelle.</p>
        </>}
        <p>Bordure, trottoir, obstacles et droit d’accès restent à vérifier au droit de l’entrée.</p>
      </details>}
      {essaiPalier && <details><summary className="cursor-pointer text-mint">Essai avec un palier de {essaiPalier.profondeur_m.toLocaleString('fr-FR')} m</summary>
        <p>Ce dessin distinct contient {essaiPalier.places_au_plan} places pour {liaison.total} recherchées. Le véhicule en atteint {essaiPalier.atteintes} après la descente droite.</p>
        <PlanDeGiration traces={essaiPalier} total={essaiPalier.places_au_plan} />
      </details>}
      {liaison.manoeuvre && <p>Manœuvres en marche avant et en marche arrière avec une {liaison.manoeuvre.vehicule.nom}, rétroviseurs compris ({liaison.manoeuvre.vehicule.largeur_m.toLocaleString('fr-FR')} m). Rayon d’essai à l’essieu arrière {liaison.manoeuvre.vehicule.rayon_essai_m.toLocaleString('fr-FR')} m. Les places voisines restent occupées. Les autres manœuvres restent à étudier. <a className="text-mint underline" href={liaison.manoeuvre.vehicule.source}>Cotes du véhicule</a> · <a className="text-mint underline" href={liaison.manoeuvre.vehicule.source_largeur}>Largeur avec rétroviseurs</a>.</p>}
      {liaison.manoeuvre?.schema_svg && <details><summary className="cursor-pointer text-mint">Voir les places testées</summary>
        {liaison.manoeuvre.virages_a_plat
          ? <PlanDeGiration traces={{ ...liaison.manoeuvre, schema_svg: liaison.manoeuvre.schema_svg }} total={liaison.manoeuvre.places_testees} />
          : <PlanMasseSvg svg={liaison.manoeuvre.schema_svg} />}
        <p>{liaison.manoeuvre.changements_de_sens ? 'En vert, trois changements de sens au plus. En beige, davantage. En gris, trajet inconnu. Trois est un repère de lecture du dessin.' : 'En vert, les places atteintes. En beige, celles dont la desserte reste à démontrer.'}
          {liaison.manoeuvre.virages_a_plat ? ' Choisissez une place sur le dessin ou dans la liste. Le trait bleu suit l’essieu arrière.' : liaison.manoeuvre.ligne_lonlat && ' Le trait bleu suit l’essieu arrière sur un trajet testé.'}</p>
      </details>}
      {liaison.raccord && <p>Deux raccords progressifs de {liaison.raccord.raccord_m.toLocaleString('fr-FR')} m. Pente maximale {liaison.raccord.pente_pct.toLocaleString('fr-FR')} %. Marge sous le gabarit simplifié d’au moins {liaison.raccord.garde_residuelle_mm} mm.</p>}
      {liaison.profil_m && liaison.plancher_m != null && liaison.longueur_m != null &&
        <details><summary className="cursor-pointer text-mint">Profil de la rampe</summary>
          <ProfilRampe points={liaison.profil_m} fond={liaison.plancher_m} longueur={liaison.longueur_m} raccord={liaison.raccord} />
        </details>}
    </Alerte>}
  </>
}


function ProfilRampe({ points, fond, longueur, raccord }: { raccord?: NonNullable<Liaison>['raccord']; points: [number, number][]; fond: number; longueur: number }) {
  if (points.length < 2) return null
  const distance = points[points.length - 1][0], voie = points[0][1]
  const bas = Math.min(fond, ...points.map(p => p[1]))
  const haut = Math.max(fond, ...points.map(p => p[1]))
  if (distance <= 0 || haut <= bas) return null
  const pt = (d: number, z: number) => `${20 + 480 * d/distance},${112 - 91 * (z-bas)/(haut-bas)}`
  return <div className="pt-2 text-txt-mut">
    <svg role="img" aria-label="Profil de la rampe et du terrain depuis la voie" viewBox="0 0 520 132" className="w-full">
      <polyline points={points.map(([d,z]) => pt(d,z)).join(' ')} stroke="#ff876e" fill="none" strokeWidth="2" />
      <polyline points={(raccord ? [pt(0,voie), ...raccord.profil.map(([d,z]) => pt(distance-longueur+d,voie+z))] : [pt(0,voie), pt(distance-longueur,voie), pt(distance,fond)]).join(' ')}
        fill="none" stroke="#52e795" strokeWidth="3" />
    </svg>
    <p>Voie à gauche · <span className="text-coral">terrain IGN</span> · <span className="text-mint">seuil et pente projetés</span> · axe de {distance.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} m. Échelles distinctes.</p>
  </div>
}
