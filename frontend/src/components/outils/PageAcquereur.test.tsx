import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, waitFor, fireEvent } from '@testing-library/react'
import { useApp } from '../../store/useApp'
import PageAcquereur, { type PageAcq } from './PageAcquereur'

// PAGE-ACQUEREUR-1 — la page claire client. On gèle : le rendu des blocs réels (cartes, scénarios
// avec taxe sourcée, règles PLU, à vérifier, pied de page du compte), l'invariant « ne montre
// JAMAIS le propriétaire ni le score/classement LABUSE », et la bascule Acquéreur ↔ Vendeur.

const carre = (cx: number, cy: number, d: number): number[][] => {
  const k = d / 2 / 111_320
  return [[cx - k, cy - k], [cx + k, cy - k], [cx + k, cy + k], [cx - k, cy + k], [cx - k, cy - k]]
}
const MAISON: PageAcq = {
  idu: '97415000CP1578', commune: 'Saint-Paul', insee: '97415', zone_lib: 'U3c', zone_fam: 'U',
  variante: 'maison', surface_cadastre_m2: 378, surface_mesuree_m2: 426,
  sdp_residuelle_m2: 141, sdp_note: null, pct_potentiel: 45, sdp_existante_m2: 115, sous_densite: false, marge_hauteur_m: 6.7,
  niveaux: 'rez-de-chaussée et deux étages', note_sol: null, etude_teaser: false, reglement_url: null,
  gabarit: {
    status: 'ok', zoneImplantationM2: 113,
    contourGeoJSON: { type: 'Polygon', coordinates: [carre(55.29, -21.01, 20)] },
    zoneImplantationGeoJSON: { type: 'Polygon', coordinates: [carre(55.29, -21.01, 12)] },
    retraitsGeoJSON: { type: 'FeatureCollection', features: [] },
    exclusionsGeoJSON: { type: 'FeatureCollection', features: [] },
    batiExistantGeoJSON: { type: 'FeatureCollection', features: [{ geometry: { type: 'Polygon', coordinates: [carre(55.29, -21.01, 10)] }, properties: { hauteur_m: 5.3 } }] },
    hauteurReglementaireM: 12, hauteurEgoutM: 9, bati: { hauteur_faitage_m: 5.3 },
  } as any,
  bati: { emprise_m2: 136, hauteur_faitage_m: 5.3 },
  cartes: [
    { cle: 'agrandir', titre: 'Agrandir', valeur: '141', unite: 'm²', sous_titre: 'de surface de plancher encore autorisée. La maison en utilise 45 %.' },
    { cle: 'monter', titre: 'Monter', valeur: '+ 6,7', unite: 'm', sous_titre: 'de marge en hauteur, sous les 12 m au faîtage autorisés.' },
    { cle: 'ou', titre: 'Où construire', valeur: '113', unite: 'm²', sous_titre: 'de zone d’implantation, à 4 m de la rue et 3 m des voisins.' },
  ],
  scenarios: [
    { cle: 'etage', titre: 'Un étage', sous_titre: 'Une surélévation sur la maison actuelle.', surface_m2: 137, visible: true, raison_masque: null,
      demarche: { regime: 'permis', architecte: true, total_m2: 252, total_inconnu: false, source_regime: 'Code de l’urbanisme, art. R.421-14 et R.421-17', source_architecte: 'Loi n° 77-2 du 3 janvier 1977, art. 4' },
      taxe: { eur: 9165, formule: '137 m² × 892 €/m² (valeur 2026) × 7,5 %', taux_manquant: false, message: null } },
    { cle: 'maximum', titre: 'Le maximum', sous_titre: 'Tout ce que le règlement autorise encore.', surface_m2: 141, visible: true, raison_masque: null,
      demarche: { regime: 'permis', architecte: true, total_m2: 256, total_inconnu: false, source_regime: 'Code de l’urbanisme, art. R.421-14 et R.421-17', source_architecte: 'Loi n° 77-2 du 3 janvier 1977, art. 4' },
      taxe: { eur: 9433, formule: '141 m² × 892 €/m² (valeur 2026) × 7,5 %', taux_manquant: false, message: null } },
  ],
  regles_plu: [
    { label: 'Hauteur maximale', valeur: '12 m au faîtage · 9 m à l’égout', article: null },
    { label: 'Limites séparatives', valeur: '3 m', article: 'Art. 7.2 · p.112' },
  ],
  a_verifier: [
    { titre: 'Le PLU est en révision', detail: 'Un certificat d’urbanisme fige les règles 18 mois.' },
    { titre: 'Surface à confirmer', detail: '378 m² au cadastre, 426 m² mesurés sur le plan. Seul un bornage fait foi.' },
  ],
  taxe_meta: { annee: 2026, valeur_forfaitaire_m2: 892, taux_communal_pct: 5, taux_departemental_pct: 2.5, url: 'x' },
  plu_revision: { prescrit_le: '2021-12-16', procedure: 'révision générale du PLU' },
  marche: null,
  marche_local: [{ type_bien: 'maison', label: 'Maisons vendues dans le secteur', prix_m2: 3611, n: 44, fenetre: '2021-2025' }, { type_bien: 'terrain', label: 'Terrains vendus dans le secteur', prix_m2: 287, n: 17, fenetre: '2021-2025' }],
  compte: { configure: true, raison_sociale: 'Agence Horizon', coordonnees: '0262 00 00 00 · contact@horizon.re', mention: '', email: 'contact@horizon.re', nom: 'Horizon', telephone: '0262 00 00 00', courriel: 'contact@horizon.re', has_logo: false, logo_data_uri: null },
  avert_zone_non_calibree: null,
}

function mockFetch(payload: PageAcq) {
  global.fetch = vi.fn(async () => ({ ok: true, status: 200, json: async () => payload }) as never) as unknown as typeof fetch
}

describe('PageAcquereur', () => {
  beforeEach(() => { useApp.setState({ parcelPrefill: '97415000CP1578' }) })
  afterEach(() => { vi.restoreAllMocks(); useApp.setState({ parcelPrefill: null, module: null }) })

  it('variante maison : titre, cartes, scénarios avec taxe sourcée, règles, à vérifier, pied de page', async () => {
    mockFetch(MAISON)
    const { container } = render(<PageAcquereur />)
    await waitFor(() => expect(container.textContent).toContain('Ce que vous pouvez faire de cette maison'))
    const t = (container.textContent || '').replace(/\s/g, ' ') // normalise les espaces insécables (fr)
    expect(t).toContain('Agrandir'); expect(t).toContain('141')
    expect(t).toContain('Un étage'); expect(t).toContain('Le maximum')
    expect(t).toContain('9 433 €') // taxe du maximum, montant sourcé
    expect(t).toContain('Permis de construire'); expect(t).toContain('Architecte obligatoire')
    expect(t).toContain('Les règles du PLU de Saint-Paul, zone U3c')
    expect(t).toContain('Art. 7.2 · p.112')
    expect(t).toContain('Le PLU est en révision'); expect(t).toContain('Surface à confirmer')
    expect(t).toContain('Agence Horizon') // pied de page = marque du compte connecté
  })

  it('ne montre JAMAIS le propriétaire ni le score/classement LABUSE (mandat §5)', async () => {
    mockFetch(MAISON)
    const { container } = render(<PageAcquereur />)
    await waitFor(() => expect(container.textContent).toContain('Ce que vous pouvez faire de cette maison'))
    const t = (container.textContent || '').toLowerCase()
    expect(t).not.toContain('propriétaire')
    expect(t).not.toContain('classement')
    expect(t).not.toMatch(/score/)
  })

  it('bascule Vendeur : phrases prêtes à copier bâties sur les faits', async () => {
    mockFetch(MAISON)
    const { container, getByText } = render(<PageAcquereur />)
    await waitFor(() => expect(container.textContent).toContain('Ce que vous pouvez faire de cette maison'))
    fireEvent.click(getByText('Vendeur'))
    await waitFor(() => expect(container.textContent).toContain('Phrases prêtes pour l’annonce'))
    const t = (container.textContent || '').replace(/\s/g, ' ')
    expect(t).toContain('141 m² de surface de plancher encore constructibles')
    expect(t).toContain('Le marché autour')
    expect(t).toContain('287 €/m²')
  })

  it('aucun jargon moteur ni acronyme en capitales sur la page (mandat retour §3)', async () => {
    // page terrain avec des risques TELS QUE servis par le backend (déjà traduits en clair).
    const terrain: PageAcq = { ...MAISON, variante: 'terrain', idu: '97404000AW0008', commune: "L'Étang-Salé", zone_lib: 'UA',
      cartes: [{ cle: 'ou', titre: 'Où construire', valeur: '716', unite: 'm²', sous_titre: 'de zone constructible.' }],
      scenarios: [], etude_teaser: true,
      a_verifier: [
        { titre: 'Plan de prévention des risques', detail: 'Ce terrain est concerné par un risque naturel (inondation). À confirmer au règlement du plan de prévention des risques.' },
        { titre: 'Espace boisé classé', detail: 'Une partie du terrain (environ 31 %) est classée espace boisé : on ne peut pas y construire.' },
        { titre: 'Servitude d’utilité publique', detail: 'Une servitude s’applique sur le terrain : à vérifier avant de construire.' },
      ] }
    mockFetch(terrain)
    const { container } = render(<PageAcquereur />)
    await waitFor(() => expect(container.textContent).toContain('Plan de prévention des risques'))
    const txt = container.textContent || ''
    for (const mot of ['anti-double-compte', 'clippée', 'pré-faisabilité', 'bloc potentiel', 'M73', 'SOFT_FLAG', 'HARD_EXCLUDE', 'recouvrement', '~']) {
      expect(txt).not.toContain(mot)
    }
    for (const acr of ['PPR', 'EBC', 'ICPE', 'SUP', 'ZNIEFF']) {
      expect(txt).not.toContain(acr)
    }
  })

  it('téléphone : boutons Appeler / Écrire quand le compte a tél + courriel', async () => {
    mockFetch(MAISON)
    useApp.setState({ parcelPrefill: '97415000CP1578' })
    const { container, getByText } = render(<PageAcquereur />)
    await waitFor(() => expect(container.textContent).toContain('Ce que vous pouvez faire de cette maison'))
    fireEvent.click(getByText('Téléphone'))
    await waitFor(() => expect(getByText('Appeler')).toBeTruthy())
    const appeler = getByText('Appeler') as HTMLAnchorElement
    expect(appeler.getAttribute('href')).toBe('tel:0262000000')
    expect((getByText('Écrire') as HTMLAnchorElement).getAttribute('href')).toBe('mailto:contact@horizon.re')
  })

  it('zone non calibrée : affiche l’avertissement, pas de chiffre inventé', async () => {
    const nonCalibree: PageAcq = { ...MAISON, variante: 'terrain', cartes: [], scenarios: [], regles_plu: [],
      avert_zone_non_calibree: 'Zone sans règle calibrée : les chiffres du gabarit ne sont pas affichés ici.',
      gabarit: { ...MAISON.gabarit, status: 'incomplete' } }
    mockFetch(nonCalibree)
    const { container } = render(<PageAcquereur />)
    await waitFor(() => expect(container.textContent).toContain('Zone sans règle calibrée'))
  })
})
