"""RETOURS-11F4 — gardes de la session F4 : découpe de Fiche.tsx en modules par section,
doublons F0 soldés (accès/école/permis/prix de sortie), fonds ortho « Actuelle » = Ortho Express 2025.

Gardes « marqueur dans le source » (pattern test_front_reliquats) + garde backend sur le routage
d'onglet (served_cascade._ONGLET), source unique écran + PDF.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FICHE_DIR = ROOT / "frontend/src/components/fiche"


def _read(name: str) -> str:
    return (FICHE_DIR / name).read_text(encoding="utf-8")


# ── Backend : routage d'onglet (doctrine F0 « un fait, une section ») ───────────────────────────
def test_onglet_acces_quitte_marche_pour_reseaux():
    from labuse.api.served_cascade import _ONGLET, _LAYER_ONGLET
    # accès : UN verdict, dans Réseaux — plus jamais dans Marché (doublon F0).
    assert "acces" not in _ONGLET["marche"]
    assert _LAYER_ONGLET["acces"] == "reseaux"


def test_onglet_sup_rejoint_risques():
    from labuse.api.served_cascade import _LAYER_ONGLET
    # SUP (PM1/AC1/I4/EL7…) rapatriées d'Urbanisme (défaut « regles ») vers Risques (F6).
    assert _LAYER_ONGLET["sup"] == "risques"


def test_onglet_friche_et_occupation_rapatriees_urbanisme():
    from labuse.api.served_cascade import _LAYER_ONGLET
    # occupation du sol / ZAN / friche quittent Marché → Urbanisme (F4/F7).
    assert _LAYER_ONGLET["friche"] == "regles"
    assert _LAYER_ONGLET["ocs_ge"] == "regles"
    # Marché ne porte plus que du prix (dvf/sitadel/amenites/potentiel_foncier_region).
    from labuse.api.served_cascade import _ONGLET
    assert "friche" not in _ONGLET["marche"] and "ocs_ge" not in _ONGLET["marche"]


# ── Fonds : « Actuelle » = Ortho Express RVB 2025 (millésime réel le plus récent au 974) ──────────
def test_fond_actuelle_est_ortho_express_2025():
    bm = (ROOT / "frontend/src/components/map/basemaps.ts").read_text(encoding="utf-8")
    # RETOURS-16 V1 — TOUS les fonds ortho passent par le proxy (api/ortho_proxy.py) : l'ID de
    # couche IGN vit là-bas, basemaps.ts pointe /map/tiles/ortho/express/. L'intention
    # (Actuelle = Express 2025, pas BD ORTHO 2022) est INCHANGÉE.
    proxy = (ROOT / "src/labuse/api/ortho_proxy.py").read_text(encoding="utf-8")
    assert "ORTHOIMAGERY.ORTHOPHOTOS.ORTHO-EXPRESS.2025" in proxy
    assert "ORTHO_PROXY('express')" in bm
    assert "Actuelle · Ortho Express 2025" in bm
    # le libellé « BD ORTHO 2022 » nu ne subsiste plus comme « Actuelle ».
    assert "Actuelle · BD ORTHO 2022" not in bm


def test_solaire_libelle_ortho_2025_corrige():
    sol = (ROOT / "frontend/src/components/outils/ProspectionSolaire.tsx").read_text(encoding="utf-8")
    assert "Ortho Express RVB 20 cm 2025" in sol


# ── Découpe : un module par section + le shell les rend ──────────────────────────────────────────
def test_decoupe_un_module_par_section():
    for f in ("primitives.tsx", "constructibilite.tsx", "risques.tsx", "marche.tsx", "reseaux.tsx", "autour.tsx"):
        assert (FICHE_DIR / f).exists(), f
    fiche = _read("Fiche.tsx")
    # TESTS-0 : FICHE-RANGEMENT-2 Lot 1 (355ac3ff) — LE BASCULEMENT en 11 sections PAR NATURE a
    # DISSOUS les sections « fourre-tout » ConstructibiliteSection / LeBienSection (leurs blocs sont
    # recomposés inline). Restent les 4 sections mono-nature réutilisées : Risques/Marché/Réseaux/Quartier.
    for comp in ("RisquesSection", "MarcheSection", "ReseauxSection", "AutourSection"):
        assert f"<{comp} " in fiche, comp
    # Fiche ré-exporte les 2 symboles publics (EtudierBien / M22Programme / test les importent).
    assert "export { Calculette, FaisabiliteTab } from './constructibilite'" in fiche


# ── F5 Constructibilité : prix de sortie → Marché (renvoi) ────────────────────────────────────────
def test_f5_prix_de_sortie_renvoie_vers_marche():
    c = _read("constructibilite.tsx")
    assert "Prix de sortie retenu (bilan)" in c
    assert "« Marché et secteur »" in c
    # CI-1 : le fait « prix du bâti secteur » est rendu dans Marché sous le libellé « Prix de l'ancien
    # (secteur) » (FICHE-FIX-4 Lot J) ; la Constructibilité y renvoie (asserts ci-dessus). Le fait vit bien dans Marché.
    assert "Prix de l'ancien (secteur)" in _read("marche.tsx")


# ── F6 Risques : vigilances d'abord + « sans objet » repliés ─────────────────────────────────────
def test_f6_vigilances_dabord_sans_objet_replies():
    import re
    import subprocess

    # Le job Python de CI n’installe pas le front. Il garde le contrat du repli
    # natif, son contenu, la priorité des vigilances et le libellé de la commande.
    r = _read("risques.tsx")
    assert "l.onglet === 'risques'" in r
    assert "l.result === 'PASS'" in r
    summary = re.search(r"<details data-risques-sans-objet>\s*<summary\b[^>]*>(.*?)</summary>(.*?)</details>", r, re.S)
    assert summary and "sans objet" in summary[1] and "sansObjet.map" in summary[2]
    assert r.index("autresVig.map") < summary.start()
    frontend = ROOT / "frontend"
    css = (frontend / "src/styles/index.css").read_text()
    assert re.search(r"""details\s*>\s*summary::after\s*\{[^}]*content:\s*['"]Déplier['"]""", css)

    if not (frontend / "node_modules/playwright").is_dir():
        return

    # Rendu réel du composant, puis activation du <summary> natif dans Chromium.
    subprocess.run(["node", "--input-type=module", "-e", r"""
        import assert from 'node:assert/strict'
        import { existsSync } from 'node:fs'
        import { createElement as h } from 'react'
        import { renderToStaticMarkup } from 'react-dom/server'
        import { createServer } from 'vite'
        import { chromium } from 'playwright'

        const vite = await createServer({ server: { middlewareMode: true, hmr: false } })
        try {
            const { RisquesSection } = await vite.ssrLoadModule('/src/components/fiche/risques.tsx')
            const { FicheAccordionCtx } = await vite.ssrLoadModule('/src/components/fiche/primitives.tsx')
            const browser = await chromium.launch(existsSync(chromium.executablePath())
                ? { executablePath: chromium.executablePath() } : { channel: 'chrome' })
            try {
                const page = await browser.newPage()
                const line = { onglet: 'risques', result: 'PASS', layer: 'risques', detail: 'Contrôle témoin' }
                const f = { lines: [line, { ...line, onglet: 'marche', detail: 'Hors section' }] }
                const section = h(RisquesSection, { f, etat: 'Rien à signaler' })
                const html = renderToStaticMarkup(h(FicheAccordionCtx.Provider, { value: { openId: 'risques' } }, section))
                await page.setContent('<main class="fiche-v6">' + html + '</main>')
                await page.addStyleTag({ path: 'src/styles/index.css' })
                const risques = page.locator('[data-drawer="risques"]')
                const commande = risques.locator('summary').filter({ hasText: /1 vérification sans objet/i })
                const detail = risques.getByText('Contrôle témoin', { exact: true })
                const libelle = () => commande.evaluate(el => getComputedStyle(el, '::after').content)
                assert.equal(await commande.isVisible(), true)
                assert.equal(await libelle(), '"Déplier"')
                assert.equal(await detail.isVisible(), false)
                await commande.click()
                assert.equal(await detail.isVisible(), true)
                assert.equal(await risques.getByText('Hors section').count(), 0)
                assert.equal(await libelle(), '"Replier"')
                await commande.click()
                assert.equal(await detail.isVisible(), false)
            } finally { await browser.close() }
        } finally { await vite.close() }
    """], cwd=frontend, check=True, timeout=60)


# ── F7 Marché : socio-éco parti (plus de MarcheSecteurBlock ici) ─────────────────────────────────
def test_f7_marche_ne_porte_plus_le_socio_eco():
    m = _read("marche.tsx")
    # TESTS-0 : on vérifie l'absence de RENDU (JSX) et d'IMPORT, pas le simple mot — FICHE-RANGEMENT-3
    # Lot 1 (647eef6c) a ajouté un COMMENTAIRE citant PermitsProximityBlock/DepotsBlock pour dire qu'ils
    # vivent en §9 Quartier (retirés du §8 Marché). Le composant n'y est ni rendu ni importé.
    def ni_rendu_ni_importe(nom: str, src: str) -> bool:
        rendu = f"<{nom}" in src
        importe = any(nom in l and l.lstrip().startswith("import") for l in src.splitlines())
        return not rendu and not importe
    assert ni_rendu_ni_importe("MarcheSecteurBlock", m)   # déménagé vers Autour
    assert ni_rendu_ni_importe("PermitsProximityBlock", m)  # permis rendus en §9 Quartier (Autour)


# ── F8 Réseaux : 4 blocs, permis partis, un verdict d'accès ───────────────────────────────────────
def test_f8_reseaux_quatre_blocs_sans_permis():
    r = _read("reseaux.tsx")
    assert "PermitsProximityBlock" not in r        # permis → Autour
    assert "data-bloc-acces" in r                  # bloc Accès
    # FICHE-FIX-4 Lot H (c47fdcd3) — le 4e bloc « Axes et nuisances » est restructuré « tout en Ligne
    # sous les cases-état » : plus de GroupLabel dédié (le titre ne survit qu'en commentaire d'en-tête),
    # l'axe structurant et le trafic RN sont désormais des Lignes. On vérifie ces faits, pas le titre.
    assert "Axe structurant" in r and "Trafic " in r


# ── F9 Autour : permis + socio-éco réunis ici (un moteur, un tableau) ─────────────────────────────
def test_f9_autour_reunit_equipements_permis_socioeco():
    a = _read("autour.tsx")
    assert "PermitsProximityBlock" in a
    assert "MarcheSecteurBlock" in a
    # Filosofi = Sourcé (carreau INSEE), pas « estimé ».
    assert "sourcé" in _read("MarcheSecteurBlock.tsx").lower()
