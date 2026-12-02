/**
 * ÉTUDE DE ZONE · Z4 + ZONE-RECETTE — l'outil de chalandise (maquette, écran 2).
 *
 * RECETTE-1 H8 — fusion : UNE seule entrée (une parcelle + un rayon km réglable par + / −). Les deux
 * ex-chemins (point/temps de trajet ET polygone dessiné) sont RETIRÉS ; au départ, un choix
 * « Zone seule » / « Zone + chalandise » (ce dernier AJOUTE le sélecteur d'activité + les concurrents).
 *
 * ÉTAPES LISIBLES À L'ÉCRAN :
 *  · Étape 1 « Définir la zone » — ParcelInput (SOCLE : adresse OU IDU) + rayon km (+ / −).
 *  · Étape 2 « Lire la zone » — la lecture brute du périmètre : habitants, ménages, revenus, emplois,
 *      toutes les entreprises, marché, permis, trafic, PLU, zone de demain. S'ouvre d'elle-même après
 *      « Lire la zone » (le bouton disparaît alors — H8.5). Aucune activité requise en mode « Zone seule ».
 *  · (Mode « Zone + chalandise ») — une LENTILLE qui S'AJOUTE à la lecture : concurrents / chalandise
 *      d'une activité choisie. Ce n'est pas un autre mode ; elle ne remplace pas l'étape 2.
 *
 * L'en-tête de résultat DÉSIGNE le périmètre réellement mesuré (rayon en km autour de la parcelle).
 * Concurrents / actifs : trois états honnêtes (servie+0 / non couvert / indisponible), jamais un faux zéro.
 * Faits sourcés et datés — AUCUNE prévision de chiffre d'affaires.
 */
import { useEffect, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'

// MINI-CORRECTIONS-1 (pt 3) — l'étape « Définir la zone » affiche la parcelle choisie avec LE composant
// de référence des autres outils (EntreeParcelle : adresse entière + « IDU · zone · surface » + ✕),
// au lieu du champ ParcelInput brut qui ne montrait que le libellé de la suggestion (« BZ 1065 — Saint-Denis »).
// EntreeParcelle encapsule lui-même ParcelInput (SOCLE) pour la saisie adresse/IDU/référence.
import { EntreeParcelle, type SourceParcelle } from './EntreeParcelle'
import { ListPaginationFooter, usePagination } from '../ListPagination'
import { ApiError, docEtudeZoneUrl, etudeZone, etudeZoneEntreprises, getMoteursConfig, parcelAt, type EtudeZoneInput } from '../../lib/api'
import { useOuvrirDocument } from '../../lib/ouvrirDocument'
import type { EtudeZoneResult, ZoneAgeStructure, ZoneEntreprises, ZoneFamille } from '../../lib/types'
import { iduCourt } from '../../lib/format'
import { useApp } from '../../store/useApp'
import { Squelette } from '../Loading'
import { ErrorState } from '../States'
// RECETTE-4 — DestinationSelect/DestinationBadge retirés de l'Étude de zone (menu Activité supprimé).
import { Bouton } from '../ui/Bouton'
import { Chevron } from '../ui/Chevron'

// RECETTE-1 H8.2/H8.3 — UNE seule entrée (depuis une parcelle) + un rayon en km. CHASSE-DONNEES-FIX-1
// (E-77) : les rayons offerts sont SERVIS par /moteurs/config (plus de bornes en dur divergentes).
// minutes/mode restent requis par le type EtudeZoneInput mais sont IGNORÉS par le back dès que rayon_km
// est fourni (cercle exact) — on envoie des constantes neutres, plus aucune UI de temps de trajet.
const MINUTES_NEUTRE = 10, MODE_NEUTRE = 'voiture' as const

function nb(n: number | null | undefined): string {
  return n == null ? '—' : n.toLocaleString('fr-FR')
}
// OUTILS-P0-2 (recette) — le libellé du secteur de la fiche DIT ce qu'il mesure : « Secteur de la fiche,
// maisons, 2021–2025 » (type de bien + fenêtre réelle en années). Jamais un « 24 mois » que ce prix ne
// mesure pas (le prix de secteur agrège un segment de 5 ans, pas 24 mois).
function secteurLibelle(pa: { type_prix?: string | null; periode?: [number, number] | null }): string {
  const t = pa.type_prix
  const type = t === 'maison' ? 'maisons' : t === 'appartement' ? 'appartements'
    : (t && t.startsWith('mixte')) ? 'maisons et appartements' : null
  const p = pa.periode
  const annees = p && p.length === 2 ? (p[1] !== p[0] ? `${p[0]}–${p[1]}` : `${p[0]}`) : null
  return ['Secteur de la fiche', type, annees].filter(Boolean).join(', ')
}
// F2 (OUTILS-4) — date de dernier traitement SIRENE (YYYY-MM-DD) → « MM/YYYY » lisible.
const majFr = (d: string | null | undefined): string | null => (d && d.length >= 7 ? `${d.slice(5, 7)}/${d.slice(0, 4)}` : null)

// RECETTE-OUTILS-1 (point 26) — `tempsTxt` ne servait que la liste des concurrents (section 3 retirée).

export function EtudeZone() {
  const setModuleMap = useApp((s) => s.setModuleMap)
  const setTool = useApp((s) => s.setTool)          // RECETTE-1 H8.2 — gardé pour purger tout dessin résiduel
  const setZone = useApp((s) => s.setZone)          // (le chemin polygone est retiré ; reset/cleanup l'effacent)
  const setFlyTo = useApp((s) => s.setFlyTo)
  // MINI-CORRECTIONS-1 (pt 3) — EntreeParcelle pilote l'état (source/picked) comme dans les autres outils ;
  // le clic carte (selectedIdu) est adopté ici, et la ✕ réinitialise la zone (même geste que Gabarit/Pièges).
  const selectedIdu = useApp((s) => s.selectedIdu)
  const select = useApp((s) => s.select)
  const focusParcelle = useApp((s) => s.focusParcelle)

  // RETOURS-12 O13.1 — DEUX PORTES à l'ouverture (le MOTEUR reste unique — seules l'entrée et la sortie
  // changent) : « chalandise » (implantation d'une activité : l'activité NAF + la sous-destination PLU
  // sont au premier plan) · « particulière » (contexte foncier autour d'une parcelle, sans hypothèse
  // d'activité : la lentille activité est masquée). Le bloc « Autour de cette parcelle » de la fiche
  // reste branché sur le même moteur (endpoint /outils/etude-zone), hors de ces portes.
  // RECETTE-1 H8.2 — les deux portes deviennent le choix « Zone seule » (particuliere) /
  // « Zone + chalandise » (chalandise) : même moteur, la chalandise AJOUTE le sélecteur d'activité +
  // le bloc concurrents. Plus d'entrée point/polygone ni temps de trajet : UNE parcelle + un rayon km.
  // RECETTE-2 (D8) — CHEMIN UNIQUE : plus de choix « Zone seule » / « Zone + chalandise » à l'entrée.
  // On part toujours du superset (le sélecteur d'activité et le bloc concurrents, OPTIONNELS, restent
  // disponibles ; sans activité choisie, c'est la lecture « zone seule »).
  const [cible, setCible] = useState<{ idu: string; label: string } | null>(null)
  // MINI-CORRECTIONS-1 (pt 3) — quelle entrée a désigné la parcelle (adresse/IDU OU clic carte) : grise l'autre.
  const [source, setSource] = useState<SourceParcelle>(null)
  const [rayonKm, setRayonKm] = useState(1)
  // RECETTE-OUTILS-1 (point 29 / T6) — « Exporter en PDF » : MÊME document que la carte Docs « Étude de
  // zone » (même générateur /etude-zone.pdf), via useOuvrirDocument (blob + erreurs FR + état d'attente).
  const { ouvrir, enCours } = useOuvrirDocument()
  // CHASSE-DONNEES-FIX-1 (suite 2, E-77) — rayons SERVIS (config/moteurs.yaml), plus une liste en dur
  // divergente du back : on n'offre QUE les rayons que le back calcule en cercle (sinon il retombe sur
  // l'isochrone — un rayon affiché « 3 km » donnerait un périmètre ≠ cercle, cf. E-69).
  const cfgMot = useQuery({ queryKey: ['moteurs-config'], queryFn: getMoteursConfig, staleTime: 3600_000 })
  // MINI-CORRECTIONS-2 (pt 28) — « 5 km » retiré du sélecteur (demande Vic) : on ne garde que 0,5 / 1 /
  // 2 km. On filtre les rayons servis (plutôt que de seulement changer le repli) pour que 5 disparaisse
  // même quand le back le sert encore. Le back sait toujours le calculer, l'UI ne le propose plus.
  const rayonsServis = (cfgMot.data?.rayons_etude_zone ?? [0.5, 1, 2, 5]).filter((r) => r <= 2)
  // RECETTE-4 — l'état sous-destination (menu Activité) est retiré.

  // DESTINATIONS-1 (X4.4) — porte Copilote « Étude de zone » préremplie (parcelle + sous-destination).
  // Même idiome consommé-puis-reset que parcelPrefill : lu AU MONTAGE, remis à null aussitôt.
  const etudeZonePrefill = useApp((s) => s.etudeZonePrefill)
  const setEtudeZonePrefill = useApp((s) => s.setEtudeZonePrefill)
  useEffect(() => {
    if (!etudeZonePrefill) return
    if (etudeZonePrefill.idu) { setCible({ idu: etudeZonePrefill.idu, label: iduCourt(etudeZonePrefill.idu) }) }
    // RECETTE-4 — le prefill ne porte plus de sous-destination (menu Activité retiré).
    setEtudeZonePrefill(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // MINI-CORRECTIONS-1 (pt 3) — adoption du CLIC CARTE : une parcelle désignée sur la carte (selectedIdu)
  // devient la cible de la zone (source 'carte', grise le champ) ; refermer sa fiche vide la zone. Même
  // idiome partagé que Gabarit/Pièges (EntreeParcelle) — plus de champ ParcelInput brut au libellé nu.
  useEffect(() => {
    if (selectedIdu && selectedIdu !== cible?.idu) { setCible({ idu: selectedIdu, label: iduCourt(selectedIdu) }); setSource('carte') }
    else if (selectedIdu == null && source === 'carte') { setCible(null); setSource(null) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIdu])
  const resetCible = () => { if (selectedIdu) select(null); setCible(null); setSource(null) }

  // RECETTE-OUTILS-1 (point 26) — l'état NAF (recherche d'activité + parcours par familles) servait
  // uniquement la section 3 « Une activité (facultatif) », retirée : il est supprimé.

  const mut = useMutation<EtudeZoneResult, Error, void>({
    mutationFn: () => {
      // RECETTE-1 H8.2 — UNE entrée : parcelle (cible) + rayon km. minutes/mode = constantes neutres
      // (ignorées par le back dès que rayon_km est fourni). Plus de branche polygone/temps.
      // RECETTE-OUTILS-1 (point 26) — plus de `naf` envoyé : la lentille concurrents/chalandise est retirée.
      // RECETTE-4 — plus de `sous_destination` envoyé : le menu Activité (destination) est retiré.
      const body: EtudeZoneInput = { minutes: MINUTES_NEUTRE, mode: MODE_NEUTRE }
      if (cible) { body.idu = cible.idu; body.titre = cible.label; body.rayon_km = rayonKm }
      return etudeZone(body)
    },
  })
  const res = mut.data

  // F3 (OUTILS-4) — « Toutes les entreprises de la zone » : ouvert à la demande, MÊME emprise que
  // l'étude (sans NAF). Chargé une fois par zone ; réinitialisé quand l'entrée change.
  const [entOpen, setEntOpen] = useState(false)
  const entBody = (): EtudeZoneInput => {
    const b: EtudeZoneInput = { minutes: MINUTES_NEUTRE, mode: MODE_NEUTRE }
    if (cible) { b.idu = cible.idu; b.rayon_km = rayonKm }
    return b
  }
  const entQ = useQuery({
    queryKey: ['zone-entreprises', cible?.idu, rayonKm],
    queryFn: () => etudeZoneEntreprises(entBody()), enabled: entOpen && !!res?.zone_disponible,
  })

  // RELANCER — toute modification de la ZONE (étape 1) réarme « Analyser » : on efface le résultat périmé.
  // O19 : l'ACTIVITÉ (étape 3) N'EST PAS dans ces dépendances — changer d'activité n'efface pas la
  // lecture de zone ; elle est appliquée par le bouton dédié de l'étape 3 (lentille additive).
  useEffect(() => { mut.reset(); setEntOpen(false) /* eslint-disable-next-line react-hooks/exhaustive-deps */ },
    // RECETTE-4 — sousDest retiré des deps (menu Activité supprimé).
    [cible, rayonKm])

  // pousse la zone sur la carte : anneaux d'isochrone + point d'origine + concurrents (ambre). Nettoie en sortie.
  useEffect(() => {
    if (!res?.zone_disponible) {
      setModuleMap({ idus: [], extra: null })
      return
    }
    const feats: unknown[] = []
    for (const b of res.bandes ?? []) feats.push({ type: 'Feature', geometry: b.geom, properties: { kind: 'zone-iso' } })
    if ((!res.bandes || res.bandes.length === 0) && res.geom) feats.push({ type: 'Feature', geometry: res.geom, properties: { kind: 'zone-iso' } })
    if (res.origine && res.entree !== 'polygone') feats.push({ type: 'Feature', geometry: { type: 'Point', coordinates: [res.origine.lon, res.origine.lat] }, properties: { kind: 'zone-origin' } })
    // F8 (OUTILS-3) — la pastille concurrent porte de quoi se rendre CLIQUABLE (popup : nom, activité,
    // date de création, lien parcelle). L'activité lisible (naf_label) est portée par le bloc concurrents.
    for (const c of res.concurrents?.items ?? []) feats.push({ type: 'Feature', geometry: { type: 'Point', coordinates: [c.lon, c.lat] },
      properties: { kind: 'zone-concurrent', siret: c.siret, nom: c.nom, annee: c.annee_creation ?? '', activite: res.concurrents?.naf_label ?? res.concurrents?.naf ?? '', lon: c.lon, lat: c.lat } })
    // F3 — quand « Toutes les entreprises » est ouvert, ses établissements deviennent des pastilles
    // cliquables (même popup que les concurrents). Comptes exacts en liste, pastilles plafonnées.
    if (entOpen && entQ.data) {
      for (const f of entQ.data.familles) for (const e of f.etablissements) feats.push({ type: 'Feature',
        geometry: { type: 'Point', coordinates: [e.lon, e.lat] },
        properties: { kind: 'zone-concurrent', siret: e.siret, nom: e.nom, annee: e.annee_creation ?? '', activite: e.naf_label ?? e.naf ?? '', lon: e.lon, lat: e.lat } })
    }
    setModuleMap({ idus: [], extra: { type: 'FeatureCollection', features: feats } })
  }, [res, entOpen, entQ.data, setModuleMap])
  useEffect(() => {
    if (res?.zone_disponible && res.origine) setFlyTo({ center: [res.origine.lon, res.origine.lat], zoom: 13 })
  }, [res, setFlyTo])
  // LOT F — au DÉMONTAGE de l'outil (← Outils, changement d'outil, de catégorie ou de route), on efface
  // l'emprise de travail : la carte redevient nette, le pointillé ne survit pas. Couvre TOUTES les
  // sorties (toggleOutils comme setModule). Les veilles enregistrées (serveur) ne sont pas touchées.
  useEffect(() => () => { setModuleMap({ idus: [], extra: null }); setZone(null); setTool(null) },
    [setModuleMap, setZone, setTool])

  const pretA = !!cible   // RECETTE-1 H8.2 — prêt dès qu'une parcelle est désignée (entrée unique)

  // ETUDE-ZONE-2 Lot A — le résultat est organisé en 7 sections repliables (accordéons). Le chevron
  // suit l'idiome de l'outil (fermé ▸ pointe à droite, ouvert ▾).
  // RECETTE-OUTILS-1 (point 30) — TOUS les accordéons de lecture sont fermés par défaut (plus
  // d'ouverture d'office de Population/Économie).
  // MINI-CORRECTIONS-2 (pt 29) — les SEPT sections de l'accordéon sont FERMÉES par défaut (demande Vic) :
  // plus d'ouverture d'office d'« Immobilier ».
  const [openSecs, setOpenSecs] = useState<Set<string>>(() => new Set())

  // RECETTE-OUTILS-1 T5 — le « Réinitialiser » du haut (et son handler `resetEtude`) sont retirés :
  // l'outil garde son reset de zone via « Changer la zone » / Retour.

  // RETOURS-25 (pt 5) — l'en-tête « Zone de N km autour de … » est retiré (le rayon choisi et le résultat
  // se lisent déjà dans les chips de rayon et les sections ci-dessous).

  return (
    <div data-etude-zone className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pr-1">
      {/* RECETTE-OUTILS-1 T5 — le « Réinitialiser » du haut est RETIRÉ : l'outil garde son propre
          reset de zone via le flux « Changer la zone » / Retour. */}
      {/* ÉTAPE 1 — DÉFINIR LA ZONE : RECETTE-1 H8.2/H8.3 — UNE entrée (parcelle) + un rayon km réglable
          (+ / −). Plus de segmenté point/polygone, plus de « temps de trajet ». */}
      {/* RETOURS-25 (pt 5) — sous-titre « une parcelle + un rayon en km » et la ligne « Parcelle : … » retirés. */}
      <StepHead n={1} titre="Définir la zone" />
      {/* MINI-CORRECTIONS-1 (pt 3) — MÊME affichage de la parcelle sélectionnée que les autres outils :
          EntreeParcelle (adresse entière + « IDU · zone · surface » + ✕). Le clic carte est capté par
          l'effet selectedIdu ci-dessus (d'où withCarte géré par le même idiome que Gabarit/Pièges). */}
      <EntreeParcelle source={source} picked={cible?.idu ?? null} onChanger={resetCible}
        onPick={(idu, src) => { setSource(src); setCible({ idu, label: iduCourt(idu) }); focusParcelle(idu) }} />
      {/* RECETTE-1 H8.3 — AMPLEUR : rayon en km réglable par + / − (cercle exact tracé sur la carte). */}
      {/* CHASSE-DONNEES-FIX-1 (E-77) — rayons SERVIS (discrets), plus un stepper 0,5-10 proposant des
          rayons que le back ne calcule pas en cercle. */}
      {/* MINI-CORRECTIONS-2 (pt 28) — marges refaites : la rangée tient dans son cadre sans rien couper.
          Les boutons se répartissent (flex-1, largeur égale) et peuvent passer à la ligne (flex-wrap)
          au lieu de déborder ; plus aucun défilement horizontal possible (cf. pt 13). */}
      <div data-zone-rayons className="flex flex-wrap items-center gap-2 rounded-lg border border-line-2 bg-surface-2 px-3 py-2">
        <span className="shrink-0 text-[11px] text-txt-mut">Rayon</span>
        <div className="flex min-w-0 flex-1 items-center gap-1.5">
          {rayonsServis.map((r) => (
            <button key={r} data-zone-rayon={r} aria-pressed={rayonKm === r} onClick={() => setRayonKm(r)}
              className={`h-7 min-w-0 flex-1 whitespace-nowrap rounded-md border px-2 font-mono text-[12px] transition-colors duration-quick ${rayonKm === r ? 'border-mint text-mint' : 'border-line-2 text-txt-hi hover:border-mint hover:text-mint'}`}>
              {String(r).replace('.', ',')} km</button>
          ))}
        </div>
      </div>

      {/* RECETTE-4 — le menu « Activité (destination) » est RETIRÉ de l'Étude de zone (décision Vic) :
          plus de sélecteur, plus de verdict par destination (ni à l'écran, ni dans Docs/PDF). Le
          composant DestinationSelect reste au dépôt (toujours utilisé par la Faisabilité). */}

      {/* RETOURS-13 R28 — bouton d'ACTION PRINCIPALE vert opaque. RECETTE-1 H8.5 — une fois la zone lue,
          le bouton DISPARAÎT (l'étape 2 s'ouvre d'elle-même) ; il revient si l'on relance (mut.reset).
          MINI-CORRECTIONS-2 (pt 12, 2ᵉ passe) — chargement via la prop `loading` du Bouton : vert PLEIN
          + « Calcul de la zone… » sombre + points, non cliquable ; plus l'atténuation `disabled` qui
          cassait le contraste. `disabled` ne garde QUE l'état « pas encore prêt ». */}
      {!res?.zone_disponible && (
        <Bouton niveau="primaire" ton="vert" onClick={() => mut.mutate()} disabled={!pretA}
          loading={mut.isPending} loadingLabel="Calcul de la zone…">
          Lire la zone
        </Bouton>
      )}

      {mut.isError && <ErrorState message={mut.error instanceof ApiError && mut.error.detail
        ? mut.error.detail : 'Impossible de calculer la zone. Relancez la lecture.'} />}
      {res && !res.zone_disponible && (
        <div data-zone-indisponible className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-[11px] leading-snug text-txt-mut">
          {res.detail ?? 'Le périmètre de cette zone est indisponible.'}
        </div>
      )}

      {res?.zone_disponible && (
        <div className="flex flex-col gap-2">
          {/* ÉTAPE 2 — LIRE LA ZONE, en 7 sections repliables (ETUDE-ZONE-2 Lot A). Chaque section
              porte sa ligne de source · millésime en bas ; Population + Économie ouvertes par défaut. */}
          {/* RETOURS-25 (pt 5) — sous-titre « population · économie · … · dynamique » et le titre
              « Zone de N km autour de … » retirés. */}
          <StepHead n={2} titre="Lire la zone" />

          {/* 1 · POPULATION */}
          <Section id="population" titre="Population" openSecs={openSecs} setOpenSecs={setOpenSecs}
            source={[res.population?.millesime, res.age && res.age.tranches.length > 0 ? [res.age.millesime, res.age.evolution_indisponible].filter(Boolean).join(' — ') : null].filter(Boolean).join(' · ')}>
            {res.population?.inhabitee ? (
              <p className="text-[11px] text-txt-mut">Zone peu ou pas habitée (aucun carreau INSEE peuplé).</p>
            ) : (
              /* RETOUCHES-1129 (E, n° 52) — trois chiffres sur UNE rangée égale (plus de tuile orpheline) ; le
                 nombre de personnes par ménage (habitants ÷ ménages, deux valeurs servies) aide à lire la zone. */
              <div className="grid grid-cols-3 gap-2">
                <Stat v={nb(res.population?.habitants)} k="habitants" />
                <Stat v={nb(res.population?.menages)} k="ménages"
                  sous={res.population?.habitants && res.population?.menages ? `${(res.population.habitants / res.population.menages).toLocaleString('fr-FR', { maximumFractionDigits: 1, minimumFractionDigits: 1 })} pers. / ménage` : undefined} />
                {/* O19(c) — revenu médian = carreau Filosofi (INSEE), donnée SOURCÉE, pas une estimation.
                    Le badge « imputé » ne s'affiche que si le backend a comblé la MAJORITÉ des carreaux. */}
                {/* CHASSE-DONNEES-FIX-1 (Lot 7, E-71) — sum(ind_snv)/sum(ind) = niveau de vie MOYEN par
                    individu, ni un revenu ni une médiane (l'alias SQL revenu_median_eur est trompeur). */}
                <Stat v={res.population?.revenu_median_eur != null ? `${nb(res.population.revenu_median_eur)} €` : '—'}
                  k={`niveau de vie moyen / an${res.rayon_km ? ` · rayon ${String(res.rayon_km).replace('.', ',')} km` : ''}`}
                  sous={res.population?.revenu_majorite_imputee
                    ? `${nb(res.population.revenu_impute_n)}/${nb(res.population.revenu_carreaux_n)} carreaux`
                    : 'Filosofi (INSEE)'}
                  variante={res.population?.revenu_median_eur == null ? undefined : res.population.revenu_majorite_imputee ? 'approche' : 'source'} />
              </div>
            )}
            {/* B1 — structure d'âge (IRIS RP2022, pondérée par la part de surface d'IRIS dans la zone) */}
            {res.age && res.age.tranches.length > 0 && <StructureAge age={res.age} sourceEnPied />}
          </Section>

          {/* 2 · ÉCONOMIE */}
          <Section id="economie" titre="Économie" openSecs={openSecs} setOpenSecs={setOpenSecs}
            source="Établissements actifs — SIRENE (INSEE), publication mensuelle">
            <div className="grid grid-cols-1 gap-2"><ActifsStat res={res} /></div>
            {/* F3 (OUTILS-4) — TOUTES les entreprises de la zone, groupées par famille (à la demande). */}
            {res.emplois_couverture === 'servie' && (res.emplois?.n_etablissements ?? 0) > 0 && (
              <ToutesEntreprises total={res.emplois!.n_etablissements} open={entOpen} setOpen={setEntOpen}
                data={entQ.data} loading={entQ.isFetching} error={entQ.isError} />
            )}
          </Section>

          {/* 3 · IMMOBILIER */}
          <Section id="immobilier" titre="Immobilier" openSecs={openSecs} setOpenSecs={setOpenSecs}
            source="DVF (DGFiP/Etalab, ventes 12–36 mois) · Sitadel (SDES) · annonces suivies par LABUSE (couverture partielle)">
            {res.marche && (
              <>
                {/* OUTILS-P0-2 (P3) — le PRIX DU CERCLE en tête : « Prix médian du bâti dans le cercle ·
                    N ventes · période », calculé dans le périmètre dessiné. Au-dessus, le périmètre réel. */}
                <div data-zone-prix-cercle className="rounded-lg border border-line-2 bg-surface-2 px-3 py-2.5">
                  {/* OUTILS-P0-2 (recette) — « 0,5 km » avec une virgule (jamais « 0.5 »). */}
                  <div className="text-[10px] uppercase tracking-wide text-txt-mut">Dans un rayon de {String(rayonKm).replace('.', ',')} km à vol d’oiseau</div>
                  {res.marche.prix_m2_median_bati != null ? (
                    <>
                      <div className="mt-0.5 text-[20px] font-semibold leading-none text-txt-hi">{nb(res.marche.prix_m2_median_bati)} €/m²</div>
                      {/* OUTILS-P0-2 (recette) — la PÉRIODE du cercle est la FENÊTRE DEMANDÉE (36 mois),
                          pas les dates extrêmes des ventes. */}
                      <div className="mt-1 text-[11px] text-txt-dim">
                        Prix médian du bâti dans le cercle
                        {res.marche.prix_m2_median_n ? ` · ${nb(res.marche.prix_m2_median_n)} vente${res.marche.prix_m2_median_n > 1 ? 's' : ''}` : ''}
                        {res.marche.prix_m2_median_fenetre_mois ? ` · ${nb(res.marche.prix_m2_median_fenetre_mois)} mois` : ''}
                      </div>
                    </>
                  ) : (
                    <div className="mt-1 text-[11px] text-txt-dim">Prix médian du bâti dans le cercle — pas assez de ventes dans ce périmètre.</div>
                  )}
                  {/* OUTILS-P0-2 (recette) — le SECTEUR de la fiche DIT ce qu'il mesure : type + fenêtre
                      (années) + effectif ; autre périmètre (rayon réel), affiché à part. */}
                  {res.marche.prix_secteur_fiche?.median != null && (
                    <div className="mt-2 border-t border-line-2 pt-2 text-[11px] text-txt-dim">
                      {secteurLibelle(res.marche.prix_secteur_fiche)} : <span className="font-medium text-txt-hi">{nb(res.marche.prix_secteur_fiche.median)} €/m²</span>
                      {res.marche.prix_secteur_fiche.n ? ` · ${nb(res.marche.prix_secteur_fiche.n)} ventes` : ''}
                      {res.marche.prix_secteur_fiche.commune_fallback
                        ? ' (commune entière)'
                        : (res.marche.prix_secteur_fiche.radius_m ? ` à moins de ${nb(res.marche.prix_secteur_fiche.radius_m)} m` : '')}
                    </div>
                  )}
                </div>
                <div className="grid grid-cols-3 gap-2">
                  <Stat v={nb(res.marche.ventes_12m)} k="ventes / 12 mois" />
                  <Stat v={nb(res.marche.permis_36m)} k="permis / 36 mois" />
                  <Stat v={nb(res.marche.annonces_actives)} k="annonces suivies par LABUSE" />
                </div>
              </>
            )}
            {/* B3 — prix médian €/m² par type (maison / appartement / terrain nu), 36 mois, via le
                point de calcul du bloc Marché de la fiche. « — » sous 5 ventes (échantillon insuffisant). */}
            {res.prix_par_type && res.prix_par_type.types.some((t) => t.n > 0) && (
              <div>
                <SectionTitle>Prix par type (36 mois)</SectionTitle>
                <div className="mt-1 flex flex-col gap-1">
                  {res.prix_par_type.types.map((t) => (
                    <div key={t.type} className="flex items-center justify-between gap-2 text-[11.5px]">
                      <span className="text-txt">{t.label} <span className="text-txt-dim">· {nb(t.n)} vente{t.n > 1 ? 's' : ''}</span></span>
                      {t.median_eur_m2 != null
                        ? <span className="shrink-0 font-mono text-[11px] text-txt-hi">{nb(t.median_eur_m2)} €/m² {t.base}</span>
                        : <span className="shrink-0 text-[10px] text-txt-dim">— {t.n > 0 ? `sous ${res.prix_par_type!.seuil} ventes` : 'aucune vente'}</span>}
                    </div>
                  ))}
                </div>
              </div>
            )}
            {/* B3 — permis autorisés par type (Sitadel famille : logements / locaux d'activité), 36 mois */}
            {res.permis_par_type && res.permis_par_type.types.some((t) => t.n > 0) && (
              <div>
                <SectionTitle>Permis par type (36 mois)</SectionTitle>
                <div className="mt-1 flex flex-col gap-1">
                  {res.permis_par_type.types.map((t) => (
                    <div key={t.type} className="flex items-center justify-between gap-2 text-[11.5px]">
                      <span className="text-txt">{t.label}{t.detail ? <span className="text-txt-dim"> · {t.detail}</span> : null}</span>
                      <span className="shrink-0 font-mono text-[11px] text-txt-hi">{nb(t.n)}</span>
                    </div>
                  ))}
                </div>
                {res.permis_par_type.note && <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.permis_par_type.note}</p>}
              </div>
            )}
            {/* LOT 8 — La zone de demain : signal DATÉ (logements autorisés 36 mois + zones AU), jamais une projection */}
            {res.zone_demain && ((res.zone_demain.logements_autorises_36m ?? 0) > 0 || (res.zone_demain.au_zones_n ?? 0) > 0) && (
              <div>
                <SectionTitle>La zone de demain</SectionTitle>
                <div className="mt-1 grid grid-cols-2 gap-2">
                  <Stat v={nb(res.zone_demain.logements_autorises_36m)} k="logements autorisés / 36 mois" />
                  {/* OUTILS-P0-2 (recette L2, point 8) — « 2 · 17 ha » → « 2 zones AU · 17 ha » (lisible seul). */}
                  <Stat v={res.zone_demain.au_zones_n ? `${nb(res.zone_demain.au_zones_n)} zone${res.zone_demain.au_zones_n > 1 ? 's' : ''} AU · ${nb(res.zone_demain.au_zones_ha)} ha` : '—'} k="à urbaniser (PLU)" />
                </div>
                <p className="mt-1 text-[9.5px] leading-snug text-txt-dim">Signal daté (Sitadel · PLU) — une urbanisation programmée, jamais une projection de population.</p>
              </div>
            )}
          </Section>

          {/* 4 · FONCIER — B4 : top 5 propriétaires personnes morales par surface (Scan patrimoine). */}
          {res.proprietaires_pm && res.proprietaires_pm.proprietaires.length > 0 && (
            <Section id="foncier" titre="Foncier" openSecs={openSecs} setOpenSecs={setOpenSecs}
              source={res.proprietaires_pm.millesime}>
              <SectionTitle>Principaux propriétaires (personnes morales)</SectionTitle>
              <div className="mt-1 flex flex-col gap-1">
                {res.proprietaires_pm.proprietaires.map((o, i) => (
                  <div key={o.siren} className="flex items-center justify-between gap-2 text-[11.5px]">
                    <span className="min-w-0 flex-1 truncate text-txt">{i + 1}. {o.denomination ?? o.siren}
                      <span className="ml-1 font-mono text-[9px] text-txt-dim">{o.siren}</span></span>
                    <span className="shrink-0 font-mono text-[11px] text-txt-hi">{(o.surface_m2 / 10000).toFixed(1)} ha
                      <span className="text-txt-dim"> · {nb(o.n_parcelles)} parc.</span></span>
                  </div>
                ))}
              </div>
              <p className="mt-1 text-[9px] leading-snug text-txt-dim">Surface cumulée des parcelles dont le centroïde est dans la zone. Les particuliers ne sont jamais nommés.</p>
            </Section>
          )}

          {/* 5 · CONTRAINTES */}
          {((res.contraintes_plu && res.contraintes_plu.zones.length > 0)
            || (res.risques && (res.risques.ppr.length > 0 || res.risques.aleas.length > 0))
            || res.assainissement?.couvert || (res.espaces_zonages && res.espaces_zonages.items.length > 0)) && (
            <Section id="contraintes" titre="Contraintes" openSecs={openSecs} setOpenSecs={setOpenSecs}
              source="PLU/GPU (IGN API Carto) · destinations calibrées · DEAL (PPR/aléas, assainissement) · INPN/ANCT (espaces, QPV)">
              {/* LOT 7 — les zones PLU recouvertes (ZONE / PART), tri par part de surface */}
              {res.contraintes_plu && res.contraintes_plu.zones.length > 0 && (
                <div>
                  <SectionTitle>Zones PLU de la zone</SectionTitle>
                  <div className="mt-1 flex flex-col gap-1">
                    {res.contraintes_plu.zones.slice(0, 6).map((z, i) => (
                      <div key={i} className="flex items-center justify-between gap-2 text-[11.5px]">
                        <span className="truncate text-txt">{z.zone} <span className="text-txt-mut">· {z.commune ?? ''}</span></span>
                        <span className="shrink-0 font-mono text-[11px] text-txt-hi">{z.part_pct} %</span>
                      </div>
                    ))}
                  </div>
                  {res.contraintes_plu.cdac_vigilance && <p className="mt-1 text-[9.5px] leading-snug text-txt-dim">{res.contraintes_plu.cdac_vigilance}</p>}
                </div>
              )}
              {/* RECETTE-4 — verdict par destination retiré (menu Activité supprimé). */}
              {/* B5 — PPR (rouge/bleu) + aléas par niveau, % de la zone (couches DEAL, comme Pièges & risques) */}
              {res.risques && (res.risques.ppr.length > 0 || res.risques.aleas.length > 0) && (
                <div>
                  <SectionTitle>Risques (PPR &amp; aléas)</SectionTitle>
                  <div className="mt-1 flex flex-col gap-1">
                    {res.risques.ppr.map((r, i) => (
                      <div key={`ppr${i}`} className="flex items-center justify-between gap-2 text-[11.5px]">
                        <span className="text-txt">{r.label}</span>
                        <span className="shrink-0 font-mono text-[11px] text-txt-hi">{r.pct} % de la zone</span>
                      </div>
                    ))}
                    {res.risques.aleas.map((a, i) => (
                      <div key={`al${i}`} className="flex items-center justify-between gap-2 text-[11.5px]">
                        <span className="text-txt">{a.label} <span className="text-txt-dim">· aléa {a.niveau}</span></span>
                        <span className="shrink-0 font-mono text-[11px] text-txt-hi">{a.pct} % de la zone</span>
                      </div>
                    ))}
                  </div>
                  <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.risques.source}</p>
                </div>
              )}
              {/* B5 — assainissement collectif vs ANC (% de la zone, zonage GPU) */}
              {res.assainissement?.couvert && (
                <div>
                  <SectionTitle>Assainissement</SectionTitle>
                  <div className="mt-1 flex flex-col gap-1 text-[11.5px]">
                    <div className="flex items-center justify-between gap-2"><span className="text-txt">Zonage collectif</span>
                      <span className="shrink-0 font-mono text-[11px] text-txt-hi">{res.assainissement.collectif_pct} % de la zone</span></div>
                    <div className="flex items-center justify-between gap-2"><span className="text-txt">Assainissement non collectif (ANC)</span>
                      <span className="shrink-0 font-mono text-[11px] text-txt-hi">{res.assainissement.anc_pct} % de la zone</span></div>
                  </div>
                  {res.assainissement.millesime && <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.assainissement.millesime}</p>}
                </div>
              )}
              {/* B5 — espaces protégés (ZNIEFF/ENS/Parc) + zonages fiscaux/prioritaires (ZFANG/FRR/QPV), % recouvrement */}
              {res.espaces_zonages && res.espaces_zonages.items.length > 0 && (
                <div>
                  <SectionTitle>Espaces protégés &amp; zonages</SectionTitle>
                  <div className="mt-1 flex flex-col gap-1">
                    {res.espaces_zonages.items.map((e) => (
                      <div key={e.kind} className="flex items-center justify-between gap-2 text-[11.5px]">
                        <span className="truncate text-txt">{e.label}</span>
                        <span className="shrink-0 font-mono text-[11px] text-txt-hi">{e.pct} % de la zone</span>
                      </div>
                    ))}
                  </div>
                  {res.espaces_zonages.source && <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.espaces_zonages.source}</p>}
                </div>
              )}
            </Section>
          )}

          {/* 6 · ÉQUIPEMENTS */}
          {((res.bpe && res.bpe.domaines.length > 0) || (res.generateurs_flux && res.generateurs_flux.length > 0) || res.trafic?.couverte) && (
            <Section id="equipements" titre="Équipements" openSecs={openSecs} setOpenSecs={setOpenSecs}
              source="BPE (INSEE) · GTFS/OSM (transports) · Trafic RN (Région Réunion, ODS)">
              {/* RECETTE-OUTILS-3 (S2) — BPE par domaine A→G : le COMPTE + la LISTE COMPLÈTE (nom · type)
                  de la zone, plus seulement le plus proche. Noms NON tronqués (ils passent à la ligne). */}
              {res.bpe && res.bpe.domaines.length > 0 && (
                <div>
                  <SectionTitle>Équipements par domaine (BPE)</SectionTitle>
                  <div className="mt-1 flex flex-col gap-2">
                    {res.bpe.domaines.map((d) => (
                      <div key={d.domaine}>
                        <div className="flex items-baseline justify-between gap-2 text-[11.5px]">
                          <span className="min-w-0 break-words font-medium text-txt">{d.label}</span>
                          <span className="shrink-0 font-mono text-[11px] text-txt-hi">{nb(d.n)} établissement{d.n > 1 ? 's' : ''}</span>
                        </div>
                        <ul className="mt-0.5 flex flex-col gap-0.5 text-[9.5px] leading-snug">
                          {d.liste.map((x, i) => (
                            <li key={i} className="break-words text-txt-mut">
                              {(x as { personne_physique?: boolean }).personne_physique
                                ? <>{x.type}{(x as { distance_m?: number | null }).distance_m != null && <span className="text-txt-dim"> · {(x as { distance_m?: number | null }).distance_m} m</span>}</>   /* EXPORTS-FIX-4 (E15) — jamais le nom d'une personne */
                                : <>{x.nom ?? 'Établissement (nom non renseigné)'}<span className="text-txt-dim"> · {x.type}</span></>}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                  <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.bpe.millesime} — nombre et liste complète par catégorie dans la zone.</p>
                </div>
              )}
              {res.generateurs_flux && res.generateurs_flux.length > 0 && (
                <div>
                  <SectionTitle>Générateurs de flux</SectionTitle>
                  <div className="mt-1 flex flex-col gap-1">
                    {res.generateurs_flux.map((g, i) => (
                      <div key={i} className="flex items-center justify-between gap-2 text-[11.5px]">
                        <span className="truncate text-txt">{g.label}</span><span className="shrink-0 font-mono text-[10px] text-txt-dim">{g.source}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {/* LOT 5 — trafic RN traversant/bordant la zone (véhicules/jour, dernier comptage par route) */}
              {res.trafic?.couverte && (
                <div>
                  <SectionTitle>Trafic routes nationales</SectionTitle>
                  {res.trafic.axes.length === 0 ? (
                    <p className="mt-1 text-[11px] text-txt-mut">Aucun axe national dans la zone.</p>
                  ) : (
                    <div className="mt-1 flex flex-col gap-1">
                      {res.trafic.axes.slice(0, 5).map((a, i) => (
                        <div key={i} className="flex items-center justify-between gap-2 text-[11.5px]">
                          <span className="text-txt">{a.route} <span className="text-txt-dim">· {a.annee}</span></span>
                          <span className="shrink-0 font-mono text-[11px] text-txt-hi">{nb(a.tmja)} véh./j</span>
                        </div>
                      ))}
                      {/* RETOURS-12 O13.3 — millésime affiché par axe ; le dernier comptage RN OUVERT servi
                          au 974 est celui de la Région Réunion (ODS). 2011 assumé vaut mieux que 2011 caché. */}
                      <span className="text-[9.5px] leading-snug text-txt-dim">Trafic véhicules/jour sur routes nationales — dernier millésime ouvert servi (indiqué par axe). Pas un flux piéton.</span>
                    </div>
                  )}
                </div>
              )}
            </Section>
          )}

          {/* 7 · DYNAMIQUE — B7 : acquisitions PM récentes (signal daté) + loyer (commune) + fibre (zone) */}
          {((res.acquisitions_pm && res.acquisitions_pm.n_parcelles > 0) || res.commune_contexte?.loyer_median_eur_m2 != null || res.commune_contexte?.dispositif_ort || res.fibre) && (
            <Section id="dynamique" titre="Dynamique" openSecs={openSecs} setOpenSecs={setOpenSecs}
              source="DGFiP (acquisitions PM) · OLL 2024 (loyers, commune) · DGALN/ANCT (dispositifs) · Arcep (fibre, zone)">
              {res.acquisitions_pm && res.acquisitions_pm.n_parcelles > 0 && (
                <div>
                  {/* OUTIL-COMMUNES-FIX-1 (à corriger 7) — on nomme le CHANGEMENT de propriétaire entre
                      deux millésimes (ce que la source établit), jamais un « achat » prouvé. */}
                  <SectionTitle>Changements de propriétaires (personnes morales)</SectionTitle>
                  <p className="mt-0.5 text-[11px] text-txt-mut">{nb(res.acquisitions_pm.n_parcelles)} parcelle{res.acquisitions_pm.n_parcelles > 1 ? 's' : ''} dont le propriétaire moral a changé entre {res.acquisitions_pm.millesime_precedent} et {res.acquisitions_pm.millesime_courant} (changement de millésime DGFiP, pas un achat prouvé).</p>
                  <div className="mt-1 flex flex-col gap-1">
                    {res.acquisitions_pm.acquereurs.map((a) => (
                      <div key={a.siren} className="flex items-center justify-between gap-2 text-[11.5px]">
                        <span className="min-w-0 flex-1 truncate text-txt">{a.denomination ?? a.siren}
                          <span className="ml-1 font-mono text-[9px] text-txt-dim">{a.siren}</span></span>
                        <span className="shrink-0 font-mono text-[11px] text-txt-hi">{nb(a.n_parcelles)} parc.</span>
                      </div>
                    ))}
                  </div>
                  {res.acquisitions_pm.source && <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.acquisitions_pm.source}</p>}
                </div>
              )}
              {res.commune_contexte?.loyer_median_eur_m2 != null && (
                <div>
                  <SectionTitle>Loyer — à l’échelle de la commune</SectionTitle>
                  <div className="mt-1 flex items-center justify-between gap-2 text-[11.5px]">
                    <span className="text-txt">Loyer médian · {res.commune_contexte.commune}</span>
                    <span className="shrink-0 font-mono text-[11px] text-txt-hi">{res.commune_contexte.loyer_median_eur_m2} €/m²</span>
                  </div>
                  {res.commune_contexte.millesime && <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.commune_contexte.millesime}</p>}
                </div>
              )}
              {/* KELFONCIER-FIX-1 (Lot F) — dispositif de commune (Petites Villes de Demain / ACV / ORT),
                  à l'échelle de la commune, même source que la fiche §7 et la fiche commune (DGALN/ANCT). */}
              {res.commune_contexte?.dispositif_ort && (
                <div data-zone-dispositif-commune>
                  <SectionTitle>Dispositif de la commune</SectionTitle>
                  <div className="mt-1 flex items-center justify-between gap-2 text-[11.5px]">
                    <span className="text-txt">{res.commune_contexte.dispositif_ort.libelle}{res.commune_contexte.dispositif_ort.ort_signee ? ' · ORT signée' : ''}</span>
                    {res.commune_contexte.dispositif_ort.date_signature && (
                      <span className="shrink-0 font-mono text-[10px] text-txt-dim">{res.commune_contexte.dispositif_ort.date_signature}</span>
                    )}
                  </div>
                  <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.commune_contexte.dispositif_ort.source}</p>
                </div>
              )}
              {res.fibre && (
                <div>
                  <SectionTitle>Fibre (FttH)</SectionTitle>
                  <div className="mt-1 flex items-center justify-between gap-2 text-[11.5px]">
                    <span className="text-txt">Immeubles raccordables FttH</span>
                    <span className="shrink-0 font-mono text-[11px] text-txt-hi">{res.fibre.pct_ftth} % <span className="text-txt-dim">({nb(res.fibre.ftth)}/{nb(res.fibre.immeubles)})</span></span>
                  </div>
                  <p className="mt-1 text-[9px] leading-snug text-txt-dim">{res.fibre.source} — sur la zone.</p>
                </div>
              )}
            </Section>
          )}

          {/* RECETTE-OUTILS-1 (point 26) — section 3 « Une activité (facultatif) » RETIRÉE :
              plus de champ NAF, plus de parcours par familles, plus de lentille concurrents/chalandise. */}

          {/* RECETTE-OUTILS-2 (R9) — « Exporter en PDF » APRÈS le dernier accordéon (Dynamique), aligné
              à droite, sur UNE seule ligne (whitespace-nowrap), même générateur que la carte Docs
              « Étude de zone » (docEtudeZoneUrl = /etude-zone.pdf, run servi). */}
          {cible && (
            <div className="flex justify-end">
              <Bouton niveau="secondaire" ton="vert" data-etude-export className="shrink-0 whitespace-nowrap"
                disabled={enCours != null || !cible}
                onClick={() => ouvrir(docEtudeZoneUrl(cible.idu, rayonKm), 'etude-zone')}>
                Exporter en PDF
              </Bouton>
            </div>
          )}
          {/* RECETTE-OUTILS-3 (S5) — la ligne des sources (« INSEE Filosofi 2021 · SIRENE · … — temps hors
              trafic. Des faits sourcés, aucune prévision… ») est RETIRÉE de l'outil. Elle RESTE dans le PDF
              (bloc etude_zone : « Sources : … », lit z['note'] directement). */}
        </div>
      )}
    </div>
  )
}

// LOT 2 — « postes salariés déclarés dans la zone » : FOURCHETTE (tranches d'effectif SIRENE), jamais
// un point ni « actifs y travaillent » (qui décrit autre chose). Les établissements sans tranche
// renseignée sont dits à part. Non couvert (SIRENE vide) dit tel quel, jamais un « — » muet.
function ActifsStat({ res }: { res: EtudeZoneResult }) {
  if (res.emplois_couverture === 'non_couverte') {
    return (
      <div className="rounded-lg border border-line-2 bg-surface-2 px-2.5 py-2">
        <div className="text-[11px] font-medium text-txt-mut">non couvert</div>
        <div className="mt-0.5 text-[10px] text-txt-mut">postes salariés <span className="text-txt-dim">· pas encore servi sur LABUSE</span></div>
      </div>
    )
  }
  const e = res.emplois
  let fourchette = 'Effectif inconnu'
  if (e && (e.n_avec_tranche > 0 || e.n_etablissements === 0)) {
    if (e.postes_max_ouvert) fourchette = `Au moins ${nb(e.postes_min)}`
    else if (e.postes_min === e.postes_max) fourchette = nb(e.postes_min)
    else fourchette = `${nb(e.postes_min)}–${nb(e.postes_max)}`
  }
  return (
    <div className="rounded-lg border border-line-2 bg-surface-2 px-2.5 py-2">
      <div className="text-[13px] font-semibold text-txt-hi">{fourchette}</div>
      <div className="mt-0.5 text-[10px] text-txt-mut">postes salariés estimés (tranches SIRENE)
        {e && e.n_sans_tranche > 0 && <span className="text-txt-dim"> · {nb(e.n_sans_tranche)} étab. sans effectif renseigné</span>}</div>
    </div>
  )
}

// RECETTE-OUTILS-1 (point 26) — le composant `Concurrents` (lentille d'activité, section 3 retirée)
// est supprimé avec elle.

// F3 (OUTILS-4) — « Toutes les entreprises de la zone » : structure économique lisible d'un coup d'œil
// (familles + comptes exacts), dépliable pour creuser. Familles/comptes servis par le backend (source
// unique naf_nomenclature) — rien en dur ici.
function ToutesEntreprises({ total, open, setOpen, data, loading, error }: {
  total: number; open: boolean; setOpen: (v: boolean) => void
  data?: ZoneEntreprises; loading: boolean; error: boolean
}) {
  const { setView, select } = useApp()
  const [ouvertes, setOuvertes] = useState<Set<string>>(new Set())
  const ouvrirParcelle = async (lon: number, lat: number) => {
    try { const { idu } = await parcelAt(lon, lat); if (idu) { setView('cartes'); select(idu) } } catch { /* rien */ }
  }
  const toggleFam = (s: string) => setOuvertes((prev) => { const n = new Set(prev); if (n.has(s)) n.delete(s); else n.add(s); return n })
  return (
    <div>
      <button data-zone-entreprises-toggle aria-expanded={open} onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between gap-2 rounded-lg border border-line-2 bg-surface-2 px-3 py-2 text-left text-[12px] transition-colors duration-quick hover:border-mint/40">
        <span className="text-txt">Toutes les entreprises de la zone <b className="text-txt-hi">({nb(total)})</b></span>
        <Chevron open={open} />
      </button>
      {open && (
        <div className="mt-1.5 flex flex-col gap-1">
          {loading && <Squelette lignes={4} />}
          {error && <ErrorState message="Indisponible — réessayez." />}
          {data?.familles.map((f) => (
            <div key={f.section} className="overflow-hidden rounded-md border border-line-2 bg-surface-1">
              <button data-zone-famille={f.section} aria-expanded={ouvertes.has(f.section)} onClick={() => toggleFam(f.section)}
                className="flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left text-[11.5px] hover:bg-surface-2">
                <span className="min-w-0 truncate text-txt">{f.nom}</span>
                <span className="shrink-0 inline-flex items-center gap-1 font-mono text-[11px] text-txt-hi">{nb(f.n)} <Chevron open={ouvertes.has(f.section)} /></span>
              </button>
              {ouvertes.has(f.section) && <FamilleEtabs f={f} ouvrirParcelle={ouvrirParcelle} />}
            </div>
          ))}
          {data && <p className="mt-0.5 text-[9.5px] leading-snug text-txt-dim">Établissements actifs au registre · Source {data.millesime ?? 'SIRENE (INSEE)'} · pastilles cliquables sur la carte.</p>}
        </div>
      )}
    </div>
  )
}

// O19(d) — la liste des établissements d'une famille se PAGINE PAR 200 (ListPaginationFooter partagé) :
// les 200 premiers, puis « Voir N de plus », compteur exact toujours visible. Le plafond serveur (f.charges)
// est dit honnêtement en pied quand le backend n'a pas tout renvoyé.
function FamilleEtabs({ f, ouvrirParcelle }: { f: ZoneFamille; ouvrirParcelle: (lon: number, lat: number) => void }) {
  const pg = usePagination(f.etablissements.length)
  const reste = f.n > f.charges ? f.n - f.charges : 0
  return (
    <div className="flex flex-col gap-0.5 border-t border-line-2 px-2 py-1">
      {f.etablissements.slice(0, pg.shown).map((e) => (
        <button key={e.siret} onClick={() => ouvrirParcelle(e.lon, e.lat)}
          className="flex items-start rounded px-1 py-0.5 text-left text-[11px] transition-colors duration-quick hover:bg-surface-3">
          <span className="min-w-0 flex-1">
            <span className="block truncate text-txt">{e.nom}{e.annee_creation != null && <span className="text-txt-dim"> · depuis {e.annee_creation}</span>}</span>
            <span className="block truncate text-[9px] text-txt-dim">{e.naf_label ?? e.naf}{majFr(e.date_maj) ? ` · maj ${majFr(e.date_maj)}` : ''}</span>
          </span>
        </button>
      ))}
      {f.etablissements.length > 0 && (
        <ListPaginationFooter shown={pg.shown} total={f.etablissements.length} onMore={pg.more}
          className="mt-0.5 flex flex-wrap items-center gap-3 border-t border-line-2 pt-1 text-[9.5px] text-txt-mut" />
      )}
      {reste > 0 && <p className="px-1 text-[9.5px] text-txt-dim">+ {nb(reste)} autres — aperçu plafonné</p>}
    </div>
  )
}

// RECETTE-4 — le bloc « Destinations » (verdict par zone PLU) est retiré avec le menu Activité.

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <div className="font-mono text-[9.5px] uppercase tracking-[0.18em] text-txt-dim">{children}</div>
}

// ETUDE-ZONE-2 Lot A — section repliable du résultat (accordéon). Chevron ▸ fermé / ▾ ouvert
// (idiome de l'outil : fermé pointe à droite). Une ligne « Source · … » en bas quand `source` est
// fourni. L'état ouvert/fermé est porté par le parent (Set d'ids), pas de state local par section.
function Section({ id, titre, source, openSecs, setOpenSecs, children }: {
  id: string; titre: string; source?: React.ReactNode
  openSecs: Set<string>; setOpenSecs: React.Dispatch<React.SetStateAction<Set<string>>>
  children: React.ReactNode
}) {
  const open = openSecs.has(id)
  const toggle = () => setOpenSecs((prev) => { const n = new Set(prev); if (n.has(id)) n.delete(id); else n.add(id); return n })
  return (
    <div data-zone-section={id} className="overflow-hidden rounded-lg border border-line-2 bg-surface-1">
      {/* RECETTE-OUTILS-2 (R11) — MÊME en-tête d'accordéon que Gabarit (« Voir les règles appliquées »)
          et Scan patrimoine (« Chiffres clés ») : le chevron de la charte (../ui/Chevron) À GAUCHE, avant
          le titre, sur une barre `.hover-fill` ; fermé → pointe à droite (▶), ouvert → vers le bas (▼). */}
      <button data-zone-section-toggle={id} onClick={toggle} aria-expanded={open}
        className="hover-fill group flex w-full items-center gap-1.5 rounded-lg px-3 py-2 text-left text-[12px] font-semibold text-txt-hi transition-colors duration-quick">
        <Chevron open={open} />
        <span>{titre}</span>
      </button>
      {open && (
        <div className="flex flex-col gap-2 border-t border-line-2 px-3 py-2.5">
          {children}
          {source && <p className="mt-0.5 text-[9px] leading-snug text-txt-dim">Source · {source}</p>}
        </div>
      )}
    </div>
  )
}

// O19(a) — en-tête d'ÉTAPE : donne à l'écran la structure « 1 · 2 · 3 » de l'outil. L'étape 3 porte un
// badge « facultatif » pour dire qu'elle s'AJOUTE (lentille), sans jamais être obligatoire.
function StepHead({ n, titre, sous, facultatif }: { n: number; titre: string; sous?: string; facultatif?: boolean }) {
  return (
    <div className="flex items-start gap-2">
      <span className="mt-px flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-mint/15 font-mono text-[9px] font-semibold text-mint">{n}</span>
      <div className="min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="text-[11.5px] font-semibold text-txt-hi">{titre}</span>
          {facultatif && <span className="rounded bg-surface-3 px-1 py-px font-mono text-[8px] uppercase tracking-wide text-txt-dim">facultatif</span>}
        </div>
        {sous && <div className="text-[10px] leading-snug text-txt-mut">{sous}</div>}
      </div>
    </div>
  )
}

// RECETTE-OUTILS-1 (point 26) — le composant `ActiviteLens` (champ NAF + parcours par familles +
// bouton « Ajouter cette activité à la lecture ») est supprimé avec la section 3.

// O19(c) — le badge dit la NATURE de la donnée, sans jamais mentir : « sourcé » (carreau Filosofi INSEE),
// « approché » (majorité de carreaux imputés côté backend). Plus de badge « estimé » : le revenu médian
// est une donnée SOURCÉE, pas une estimation LABUSE.
function Stat({ v, k, variante, sous }: { v: string; k: string; variante?: 'source' | 'approche'; sous?: string }) {
  // RETOUCHES-1129 (E, n° 52) — tuile égale : le chiffre seul sur sa ligne (ne passe plus à la ligne), le
  // libellé dessous, puis le badge de nature et la précision (« approchée… ») sur une petite ligne à part.
  return (
    <div data-zone-stat className="flex min-w-0 flex-col rounded-lg border border-line-2 bg-surface-2 px-2.5 py-2">
      <div className="whitespace-nowrap text-[15px] font-semibold leading-tight text-txt-hi tnum">{v}</div>
      <div className="mt-0.5 text-[10px] leading-snug text-txt-mut">{k}</div>
      {(variante || sous) && (
        <div className="mt-1 flex flex-wrap items-center gap-1 text-[9.5px] leading-snug text-txt-dim">
          {variante === 'source' && <span className="rounded bg-mint/12 px-1 py-px font-mono text-[8px] uppercase tracking-wide text-mint">sourcé</span>}
          {variante === 'approche' && <span className="rounded bg-cp-amber/15 px-1 py-px font-mono text-[8px] uppercase tracking-wide text-cp-amber">approché</span>}
          {sous && <span>{sous}</span>}
        </div>
      )}
    </div>
  )
}

// RETOUCHES-1129 (C, n° 53) — la structure d'âge (IRIS RP) en composant : une tranche non renseignée
// s'affiche « — » (jamais « 0 % »), une tranche partielle porte « * », et la note d'incomplétude est dite.
export function StructureAge({ age, sourceEnPied = false }: { age: ZoneAgeStructure; sourceEnPied?: boolean }) {
  // RETOUCHES-1129 (E, n° 52) — barres plus épaisses sur une piste, à l'échelle de la PLUS GRANDE tranche
  // (lisible même quand toutes valent 15-20 %) ; libellé, barre et pourcentage alignés en grille.
  // `sourceEnPied` : la source est dite UNE fois, dans le pied de la section (plus de deuxième ligne collée).
  const max = Math.max(1, ...age.tranches.map((t) => t.pct ?? 0))
  return (
    <div>
      <SectionTitle>Structure d’âge</SectionTitle>
      <div className="mt-1.5 grid grid-cols-[5.5rem_minmax(0,1fr)_3rem] items-center gap-x-2 gap-y-1.5">
        {age.tranches.map((t, i) => (
          <div key={i} data-age-tranche={t.label} className="contents text-[11px]">
            <span className="text-txt-mut">{t.label}</span>
            <span className="h-2.5 overflow-hidden rounded-sm bg-surface-3">
              {t.pct != null && <span className="block h-full rounded-sm bg-mint/55" style={{ width: `${Math.max(3, (t.pct / max) * 100)}%` }} />}
            </span>
            <span className="text-right font-mono text-[10.5px] text-txt">{t.pct != null ? `${t.pct} %${t.partielle ? ' *' : ''}` : '—'}</span>
          </div>
        ))}
      </div>
      {age.note && <p data-age-incomplete className="mt-1 text-[9.5px] leading-snug text-amber">{age.note}</p>}
      {!sourceEnPied && <p className="mt-1 text-[9px] leading-snug text-txt-dim">{age.millesime}{age.evolution_indisponible ? ` — ${age.evolution_indisponible}` : ''}</p>}
    </div>
  )
}
