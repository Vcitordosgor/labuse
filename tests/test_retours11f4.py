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
    # FICHES-V9 (maquette Marche.dc.html) : le fait « prix du bâti secteur » est rendu dans Marché via le
    # bloc « Secteur face à la commune » (prix médian du bâti du secteur `secteur_eur_m2`, servi par
    # /outils/mon-secteur) ; la Constructibilité y renvoie (asserts ci-dessus). Le fait vit bien dans Marché.
    m = _read("marche.tsx")
    assert "Secteur face à la commune" in m and "secteur_eur_m2" in m


# ── F6 Risques : vigilances d'abord + « sans objet » repliés ─────────────────────────────────────
def test_f6_vigilances_dabord_sans_objet_replies():
    import re

    # Le job Python de CI n’installe pas le front. Il garde le contrat du repli
    # natif, son contenu, la priorité des vigilances et le libellé de la commande.
    r = _read("risques.tsx")
    assert "l.onglet === 'risques'" in r
    assert "l.result === 'PASS'" in r                       # « sans objet » = les vérifications PASS
    # FICHES-V9 : les vérifications « sans objet » sont repliées dans un <Repli> natif dont le label se
    # termine « … sans objet », rendu APRÈS les vigilances réelles (autresVig). Rien n'est caché : le
    # contenu (sansObjet.map) est RENDU À L'INTÉRIEUR de ce repli précis (pas un autre <Repli> de la carte).
    lbl = r.index("sans objet</>")              # le label du repli (la docstring, elle, écrit « sans objet. »)
    open_repli = r.rfind("<Repli", 0, lbl)      # le <Repli> qui porte ce label
    close_repli = r.index("</Repli>", lbl)      # sa fermeture
    assert open_repli != -1 and "sansObjet.map" in r
    assert open_repli < r.index("sansObjet.map") < close_repli   # sansObjet rendu DANS le repli « sans objet »
    assert r.index("autresVig.map") < open_repli                 # vigilances réelles d'abord, repli ensuite
    frontend = ROOT / "frontend"
    css = (frontend / "src/styles/index.css").read_text()
    assert re.search(r"""details\s*>\s*summary::after\s*\{[^}]*content:\s*['"]Déplier['"]""", css)


# ── F7 Marché : socio-éco parti (plus de MarcheSecteurBlock ici) ─────────────────────────────────
def test_f7_marche_ne_porte_plus_le_socio_eco():
    m = _read("marche.tsx")
    # TESTS-0 : on vérifie l'absence de RENDU (JSX) et d'IMPORT, pas le simple mot.
    def ni_rendu_ni_importe(nom: str, src: str) -> bool:
        rendu = f"<{nom}" in src
        importe = any(nom in l and l.lstrip().startswith("import") for l in src.splitlines())
        return not rendu and not importe
    assert ni_rendu_ni_importe("MarcheSecteurBlock", m)   # socio-éco déménagé vers Quartier (Autour)
    # FICHES-V9 (maquette Marche.dc.html) : les PERMIS sont REVENUS dans Marché (bloc B5 « Permis de
    # construire » de la planche), déménagés DEPUIS Quartier. Le fait vit ici, à une seule place.
    assert "<PermitsProximityBlock" in m and "data-permis-marche" in m


# ── F8 Réseaux : 4 blocs, permis partis, un verdict d'accès ───────────────────────────────────────
def test_f8_reseaux_quatre_blocs_sans_permis():
    r = _read("reseaux.tsx")
    assert "PermitsProximityBlock" not in r        # permis → Marché (planche Marche B5)
    # FICHES-V9 (maquette Reseaux.dc.html) : quatre blocs-état — Eau et électricité, Assainissement,
    # Fibre, Voie publique — dont le VERDICT D'ACCÈS (moteur `acces`). Le bloc « Axes et nuisances » n'est
    # pas repris par la planche v9 ; on vérifie les quatre blocs et le verdict d'accès servi.
    for bloc in ("'Eau et électricité'", "'Assainissement'", "'Fibre'", "'Voie publique'"):
        assert bloc in r, f"bloc réseau manquant : {bloc}"
    assert "l.layer === 'acces'" in r              # verdict d'accès via le moteur `acces` (Voie publique)


# ── F9 Autour : permis + socio-éco réunis ici (un moteur, un tableau) ─────────────────────────────
def test_f9_autour_reunit_equipements_permis_socioeco():
    a = _read("autour.tsx")
    # FICHES-V9 (maquette Quartier.dc.html) : la section « Quartier » réunit les ÉQUIPEMENTS de proximité
    # (santé / commerces / école) et le SOCIO-ÉCO du carreau de 200 m (niveau de vie, propriétaires,
    # pauvreté), rendus inline. Les PERMIS ont déménagé vers Marché (planche Marche B5) — plus ici.
    assert "PermitsProximityBlock" not in a
    assert "data-proximites-equip" in a                  # équipements de proximité (B1)
    assert "data-carreau-200" in a                       # socio-éco du carreau de 200 m (B2)
    for lbl in ("'Niveau de vie moyen'", "'Propriétaires'", "'Sous le seuil de pauvreté'"):
        assert lbl in a, f"carte socio-éco manquante : {lbl}"
    # Socio-éco SERVI et sourcé Filosofi (carreau INSEE), jamais « estimé » pour ces faits.
    assert "Filosofi" in a
