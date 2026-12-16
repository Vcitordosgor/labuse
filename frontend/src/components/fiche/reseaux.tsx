/**
 * fiche/reseaux.tsx — FICHES-V9 §3 « Réseaux et desserte » (planche Reseaux.dc.html).
 * Reconstruit pour coller à la maquette v9, en réutilisant les primitives/couleurs existantes :
 *   B1 RACCORDEMENTS — quatre lignes d'état (icône ✓/⚠ + nom + résultat coloré à droite +
 *      description dessous) : Eau et électricité (score de viabilisation), Assainissement
 *      (zonage INSEE/ANC), Fibre (Arcep — DÉPLACÉE ici depuis les Transports), Voie publique
 *      (moteur `acces`). Les indices du faisceau de viabilisation restent dans un Repli.
 *   B2 TRANSPORTS — ligne de transport, arrêt de bus, pôle d'échange (nom + distance mono).
 *   B3 SOLAIRE · PRODUCTION ESTIMÉE — productible en kWh/kWc/an (f.viabilisation.solaire).
 *   B4 QUI CONTACTER POUR SE RACCORDER — eau potable, assainissement, électricité, compétence
 *      (f.gestionnaires / f.anc) + note DT-DICT.
 * Plus de bandeau vert de résumé en tête (règle v9), sous-titre fermé = UNE ligne courte
 * (« viabilisation probable »). Aucune valeur de planche en dur ; un bloc sans donnée est omis.
 */
import { useQuery } from '@tanstack/react-query'
import { getOrthoEquipements } from '../../lib/api'
import { fmtDist as fmtDistanceM } from '../../lib/format'
import type { Fiche } from '../../lib/types'
import { assainissementResume } from './ViabilisationBlock'
import { IC, RefDrawer, FactNote } from './primitives'
import { Lignes, Ligne, InfoI, Repli, Case } from './formes'

// RETOURS-23 — les caractéristiques du terrain (piscine) vivent SOUS un kicker « Terrain » ailleurs ;
// ce composant reste inchangé (importé par §2 Terrain). Donnée inchangée (source ortho).
export function EquipementsBadges({ idu }: { idu: string }) {
  const { data: e } = useQuery({ queryKey: ['equip', idu], queryFn: () => getOrthoEquipements(idu), retry: false })
  if (!e || !e['piscine']) return null
  return (
    <div data-terrain><Case titre="Détections">
      <Lignes>
        <Ligne label={<>Piscine<InfoI aria="Sur la détection piscine" tip={`Détection par imagerie ortho (BD ORTHO IGN)${e['source'] ? ` · ${String(e['source'])}` : ''}.`} /></>}
          valeur={<>~{e['piscine_m2']} <small>m² · confiance {String(e['piscine_confiance']).replace('.', ',')}</small></>} />
      </Lignes>
    </Case></div>
  )
}

// ── ligne d'ÉTAT de raccordement (maquette B1) ────────────────────────────────
// Icône ronde (✓ vert / ⚠ ambre pointillé), nom à gauche, résultat coloré à droite, description
// grise dessous. Couleurs = tokens de l'app (--mint / --amber / --txt / --txt-dim / --line), aucune
// couleur nouvelle. Dernière ligne sans filet (last).
type EtatTon = 'vert' | 'ambre'
const ETAT_COLOR: Record<EtatTon, string> = { vert: 'var(--mint)', ambre: 'var(--amber)' }
function EtatLigne({ ton, nom, resultat, children, last }: {
  ton: EtatTon; nom: React.ReactNode; resultat: React.ReactNode; children?: React.ReactNode; last?: boolean
}) {
  const col = ETAT_COLOR[ton]
  return (
    <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', padding: '10px 0', borderBottom: last ? undefined : '1px solid var(--line)' }}>
      <svg aria-hidden width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={col} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" style={{ flex: 'none', marginTop: 1 }}>
        {ton === 'vert'
          ? <><circle cx="12" cy="12" r="9" /><path d="M8 12l3 3 5-6" /></>
          : <><circle cx="12" cy="12" r="9" strokeDasharray="4 3" /><path d="M12 8v5M12 16.5v.01" /></>}
      </svg>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 12 }}>
          <div style={{ fontSize: 13, color: 'var(--txt)' }}>{nom}</div>
          <div style={{ fontSize: 13, fontWeight: 700, color: col, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{resultat}</div>
        </div>
        {children != null && <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>{children}</div>}
      </div>
    </div>
  )
}

// ── contact de la grille « Qui contacter » (maquette B4) ───────────────────────
function Contact({ label, nom, sous, confirme, last }: {
  label: React.ReactNode; nom: React.ReactNode; sous?: React.ReactNode; confirme?: boolean; last?: boolean
}) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '104px minmax(0, 1fr)', gap: 12, padding: '9px 0', borderBottom: last ? undefined : '1px solid var(--line)', alignItems: 'baseline' }}>
      <div style={{ fontSize: 13, color: 'var(--txt-dim)' }}>{label}</div>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 13, color: 'var(--txt-hi)', overflowWrap: 'anywhere' }}>{nom}{confirme && <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--mint)' }}> · confirmé</span>}</div>
        {sous != null && <div style={{ fontSize: 12, color: 'var(--txt-dim)', overflowWrap: 'anywhere' }}>{sous}</div>}
      </div>
    </div>
  )
}

// en-tête de bloc (kicker majuscule gris, maquette)
const Kicker = ({ children }: { children: React.ReactNode }) => (
  <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--txt-dim)' }}>{children}</div>
)

// Règle v9 : aucun mot crié dans les phrases. Les libellés amont mettent certains mots français en
// capitales pour insister (« SIMPLE », « À ÉTUDIER », « SECTEUR », « SANS »…). On les remet en
// minuscules — SANS toucher aux sigles légitimes (INSEE, SPANC, EDF, TCO, DAACT, HTA, SARAH3, ANC…),
// qui sont conservés tels quels.
const MOTS_CRIES: Record<string, string> = {
  SIMPLE: 'simple', MODÉRÉ: 'modéré', MODERE: 'modéré', LOURD: 'lourd', LOURDE: 'lourde',
  ÉTUDIER: 'étudier', ETUDIER: 'étudier', SECTEUR: 'secteur', SANS: 'sans', AVEC: 'avec',
  PROBABLE: 'probable', CONFIRMÉ: 'confirmé', CONFIRME: 'confirmé',
}
const decrier = (s: string): string =>
  s.replace(/\p{Lu}[\p{Lu}'’]+/gu, (m) => MOTS_CRIES[m] ?? m)

export function ReseauxSection({ f }: { f: Fiche; idu: string }) {
  // Le sous-titre de section fermée reste UNE ligne courte, servie : « viabilisation <mot> ».
  const viabMot = f.viabilisation ? { mot: f.viabilisation.mot ?? 'à confirmer', ton: f.viabilisation.ton ?? 'neutre' } : null
  // FICHES-V9 — sous-titre COURT : on retire la parenthèse explicative (« (indices forts au
  // voisinage) »), qui vit dans le bloc Raccordements ouvert.
  const viabContext = viabMot ? `viabilisation ${String(viabMot.mot).replace(/\s*\(.*\)\s*$/, '')}` : null

  // B1 — raccordements. Chaque ligne n'est posée que si sa donnée est servie.
  type Racc = { ton: EtatTon; nom: React.ReactNode; resultat: React.ReactNode; desc: React.ReactNode }
  const racc: Racc[] = []

  // (1) Eau et électricité — score de viabilisation (eau/élec). Vert si ton servi = vert, sinon ambre.
  if (viabMot) {
    const vert = viabMot.ton === 'vert'
    racc.push({
      ton: vert ? 'vert' : 'ambre',
      nom: 'Eau et électricité',
      // le mot de synthèse peut traîner une parenthèse explicative : on garde le mot nu.
      resultat: String(viabMot.mot).replace(/\s*\(.*\)\s*$/, ''),
      desc: f.viabilisation!.cout_raccordement?.niveau
        ? decrier(f.viabilisation!.cout_raccordement.niveau)
        : null,
    })
  }

  // (2) Assainissement — zonage SIG / taux INSEE (anc). Ton selon le résumé partagé.
  const assain = assainissementResume(f.anc)
  if (f.anc && assain.ton !== 'neutre') {
    racc.push({
      ton: assain.ton === 'vert' ? 'vert' : 'ambre',
      nom: 'Assainissement',
      resultat: assain.court,
      desc: decrier(f.anc.phrase),
    })
  } else if (f.anc) {
    // taux de secteur indicatif (source_secteur) : pas un verdict parcellaire → ligne ambre « à confirmer ».
    racc.push({
      ton: 'ambre',
      nom: 'Assainissement',
      resultat: 'à confirmer',
      desc: decrier(f.anc.phrase),
    })
  }

  // (3) Fibre — Arcep (déplacée depuis les Transports). Vert si raccordable jusqu'au bâtiment.
  // Description = localisation de l'immeuble · nombre d'opérateurs · Arcep (planche). Le résultat
  // coloré porte déjà « jusqu'au bâtiment » — on ne le répète pas dans la description.
  if (f.fibre?.etat === 'servi') {
    const ftth = !!f.fibre.ftth
    const dist = f.fibre.distance_m
    const nbOp = f.fibre.operateurs?.length ?? 0
    const descParts = [
      dist === 0 ? 'immeuble sur la parcelle' : dist != null ? `immeuble à ${dist} m` : null,
      nbOp > 0 ? `${nbOp} opérateur${nbOp > 1 ? 's' : ''}` : null,
      'Arcep',
    ].filter(Boolean)
    racc.push({
      ton: ftth ? 'vert' : 'ambre',
      nom: 'Fibre',
      resultat: ftth ? (dist === 0 ? 'Sur la parcelle' : 'Jusqu’au bâtiment') : 'Non raccordé',
      desc: descParts.join(' · '),
    })
  }

  // (4) Voie publique — moteur `acces` (ligne de faisceau). Résultat = portion « — » de distance.
  const acces = f.lines.find((l) => l.layer === 'acces')
  if (acces?.detail) {
    const det = acces.detail
    const dist = det.match(/(?:à\s+)?(?:moins de |environ |~)?[\d   ]+\s?m\b/i)?.[0].replace(/^à\s+/i, '').trim()
    racc.push({
      ton: acces.result === 'PASS' ? 'vert' : 'ambre',
      nom: 'Voie publique',
      resultat: dist ? dist.charAt(0).toUpperCase() + dist.slice(1) : (det.split(' — ')[0] || 'Accès voirie'),
      // DONNEES-1216 : le NOM de la voie de desserte (BD TOPO) quand la donnée le donne.
      desc: (f.voie_desserte?.nom ? `${f.voie_desserte.nom} · ` : '') + det.replace(/\s*:.*$/, '') + '.',
    })
  }

  // B2 — transports (fibre N'EST PLUS ici).
  const trans = f.proximites
  const hasTransport = !!(trans?.transport_ligne || trans?.arret || trans?.pole)
  const transItems = [
    trans?.transport_ligne && { label: 'Ligne de transport', nom: trans.transport_ligne.reseau ?? 'Ligne', dist: trans.transport_ligne.distance_m },
    trans?.arret && { label: 'Arrêt de bus', nom: trans.arret.nom, dist: trans.arret.distance_m },
    trans?.pole && { label: 'Pôle d’échange', nom: trans.pole.nom, dist: trans.pole.distance_m },
  ].filter(Boolean) as { label: string; nom: string; dist: number }[]

  // B3 — solaire.
  const solaire = f.viabilisation?.solaire

  // B4 — qui contacter.
  const g = f.gestionnaires
  const spanc = f.anc?.statut !== 'absent' && g?.spanc ? g.spanc : null

  // ligne de source UNIQUE (discrète, bas de section). On agrège les producteurs servis.
  const sources: string[] = []
  if (f.viabilisation) sources.push('indices de viabilisation (permis voisins, bâti, voirie, zonage)')
  if (f.fibre?.etat === 'servi') sources.push('éligibilité fibre Arcep')
  if (hasTransport) sources.push('réseaux de transport public (OpenStreetMap / GTFS)')
  if (solaire) sources.push('ensoleillement (modèle SARAH3)')

  return (
    <RefDrawer id="reseaux" icon={IC.viab} name="Réseaux et desserte" context={viabContext}>
      <div className="flex flex-col gap-3">
        {/* B1 — RACCORDEMENTS */}
        {racc.length > 0 && (
          <Case>
            <Kicker>Raccordements</Kicker>
            <div>
              {racc.map((r, i) => (
                <EtatLigne key={i} ton={r.ton} nom={r.nom} resultat={r.resultat} last={i === racc.length - 1}>{r.desc}</EtatLigne>
              ))}
            </div>
            {/* Indices du faisceau de viabilisation — rangés dans un repli (aucune donnée perdue). */}
            {f.viabilisation && f.viabilisation.contributions.length > 0 && (
              <Repli compteur={f.viabilisation.contributions.length} label="indices de viabilisation">
                <Lignes>
                  {f.viabilisation.contributions.map((c, i) => (
                    <Ligne long key={i} title={c.detail} label={c.libelle} valeur={c.detail} />
                  ))}
                </Lignes>
              </Repli>
            )}
          </Case>
        )}

        {/* B2 — TRANSPORTS (fibre déplacée en B1) */}
        {transItems.length > 0 && (
          <Case>
            <Kicker>Transports</Kicker>
            <div style={{ marginTop: 2 }}>
              {transItems.map((t, i) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: '9px 0', borderBottom: i === transItems.length - 1 ? undefined : '1px solid var(--line)' }}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: 12, color: 'var(--txt-dim)' }}>{t.label}</div>
                    <div style={{ fontSize: 13, color: 'var(--txt-hi)', overflowWrap: 'anywhere' }}>{t.nom}</div>
                  </div>
                  <div style={{ fontVariantNumeric: 'tabular-nums', fontSize: 13, whiteSpace: 'nowrap', color: 'var(--txt-hi)' }}>{fmtDistanceM(t.dist)}</div>
                </div>
              ))}
            </div>
          </Case>
        )}

        {/* B3 — SOLAIRE · PRODUCTION ESTIMÉE */}
        {solaire && (
          <div className="cs" style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 12 }}>
            <div style={{ fontSize: 11, fontWeight: 600, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--txt-dim)', display: 'flex', alignItems: 'baseline', gap: 4 }}>
              Solaire · production estimée<InfoI aria="Sur le solaire" tip={solaire.note} />
            </div>
            <div style={{ fontSize: 13, whiteSpace: 'nowrap', color: 'var(--txt-hi)' }}>
              <span style={{ fontVariantNumeric: 'tabular-nums', fontSize: 15, fontWeight: 500 }}>{solaire.prod_kwh_kwc.toLocaleString('fr-FR')}</span> kWh/kWc/an
            </div>
          </div>
        )}

        {/* B4 — QUI CONTACTER POUR SE RACCORDER */}
        {g && (
          <Case>
            <Kicker>Qui contacter pour se raccorder</Kicker>
            <div style={{ marginTop: 2 }}>
              {g.eau && <Contact label="Eau potable" nom={g.eau.operateur} confirme={g.eau.confidence === 'high'} sous={g.epci?.nom ? `Compétence : ${g.epci.nom}` : undefined} />}
              {g.assainissement && <Contact label="Assainissement" nom={g.assainissement.operateur} confirme={g.assainissement.confidence === 'high'} sous={spanc ? `Individuel (SPANC) : ${spanc}` : undefined} />}
              {g.electricite && <Contact label="Électricité" nom={g.electricite.gestionnaire} sous={g.electricite.raccordement?.replace(/^.*?—\s*/, '') ?? g.electricite.detail} />}
              {g.epci?.nom && <Contact label="Compétence" nom={g.epci.nom} sous={g.epci.contact} last={!g.note} />}
              {g.note && (
                <div style={{ fontSize: 12, color: 'var(--txt-dim)', borderTop: '1px solid var(--line)', paddingTop: 10, marginTop: 4 }}>
                  {g.note} Ce sont des contacts administratifs : le tracé des réseaux se demande par DT-DICT (reseaux-et-canalisations.gouv.fr).
                </div>
              )}
            </div>
          </Case>
        )}

        {/* Source — UNE ligne discrète en bas de section (règle v9). */}
        {sources.length > 0 && <FactNote>Sources : {sources.join(' · ')}.</FactNote>}
      </div>
    </RefDrawer>
  )
}
