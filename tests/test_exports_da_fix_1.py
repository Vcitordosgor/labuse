"""EXPORTS-DA-FIX-1 — correction des écarts de EXPORTS-DA-AUDIT-1 (mise en page seulement).

Tests SANS base : la feuille commune, les en-têtes et pieds rendus par WeasyPrint, le format unique des
références d'article. La preuve sur documents réels (3 parcelles + l'Étude AW 8) vit hors dépôt
(~/Desktop/exports-audit-6/DA-FIX/), rejouée par la grille de l'audit.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

fitz = pytest.importorskip("fitz", reason="PyMuPDF (fitz) indisponible")

_THEME = Path(__file__).resolve().parents[1] / "src" / "labuse" / "exports" / "theme.css"


def _lum(rgb) -> float:
    r, g, b = rgb[:3]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _hex_lum(h: str) -> float:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return _lum([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def _aplats_sombres(pdf: bytes) -> list:
    """Aplats vectoriels sombres (luminance < 0,35) de plus de 1 500 pt² — un filet n'en est pas un."""
    out = []
    for p in fitz.open(stream=pdf):
        for d in p.get_drawings():
            f = d.get("fill")
            r = d["rect"]
            if f is not None and _lum(f) < 0.35 and r.width * r.height > 1500 and min(r.width, r.height) > 4:
                out.append((p.number + 1, tuple(round(v) for v in r)))
    return out


def _rendu(corps: str, pied: str = "pied") -> bytes:
    from labuse.exports.rendu import Cartouche, page_html, render_pdf
    return render_pdf(page_html("t", Cartouche("t", "r", pied), corps))


# ── Décision 1 — plus de bandeau noir : fond blanc, logo et titre en noir, filet vert dessous ──────

def test_d1_la_feuille_ne_porte_aucun_fond_sombre():
    css = _THEME.read_text()
    variables = dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{3,6})", css))
    sombres = []
    for sel, bloc in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for m in re.finditer(r"background(?:-color)?\s*:\s*([^;]+)", bloc):
            v = m.group(1).strip()
            h = re.search(r"#[0-9A-Fa-f]{3,6}\b", v)
            var = re.search(r"var\(--([\w-]+)\)", v)
            couleur = h.group(0) if h else (variables.get(var.group(1)) if var else None)
            # les marques de données (points, barres d'un graphique) ne sont pas des aplats de page
            if couleur and _hex_lum(couleur) < 0.35 and re.search(r"banner|brand|cover|body|html|page|kicker|h1",
                                                                     sel.split("*/")[-1]):
                sombres.append((sel.split("*/")[-1].strip(), v))
    assert not sombres, f"fonds sombres dans theme.css : {sombres}"


def test_d1_entete_commun_rendu_sans_aplat_et_avec_filet_vert():
    from labuse.exports.builder import _entete_doc
    pdf = _rendu(_entete_doc("gabarit", "97411000BD0821", "GA-1", date(2026, 12, 1)) + "<p>corps</p>")
    assert not _aplats_sombres(pdf)
    p = fitz.open(stream=pdf)[0]
    verts = [d for d in p.get_drawings() for c in (d.get("fill"), d.get("color"))
             if c and c[1] > c[0] + 0.15 and c[1] > c[2] + 0.1 and d["rect"].width > 300 and d["rect"].y0 < 140]
    assert verts, "pas de filet vert LABUSE sous l'en-tête"
    # logo et titre en noir (encre), pas en blanc
    spans = [s for b in p.get_text("dict")["blocks"] if b["type"] == 0 for l in b["lines"] for s in l["spans"]]
    logo = next(s for s in spans if "LABUSE" in s["text"])
    assert logo["color"] != 0xFFFFFF and _lum([((logo["color"] >> k) & 255) / 255 for k in (16, 8, 0)]) < 0.35


def test_d1_plan_masse_de_l_etude_sans_aplat_sombre():
    from labuse.exports.etude_faisabilite import _COUL
    # « sombre » = quasi-noir (luminance < 0,25) ; le rouge du PPR (#DC2626, 0,30) est une couleur de sens.
    sombres = {k: f for k, (f, _t) in _COUL.items() if f and _hex_lum(f) < 0.25}
    assert not sombres, f"remplissages sombres sur le plan de l'Étude : {sombres}"


# ── Décision 3 — un en-tête commun (une seule source) sur tous les documents, Courrier excepté ────────

def test_d3_en_tete_commun_une_seule_source():
    src = Path(__file__).resolve().parents[1] / "src" / "labuse"
    hors = [str(f.relative_to(src)) for f in src.rglob("*.py")
            if 'class="brand"' in f.read_text() and f.name != "rendu.py"]
    assert not hors, f"en-têtes de marque écrits à la main : {hors}"


@pytest.mark.parametrize("fichier, appel", [
    ("exports/blocs/annonce.py", "entete_marque("),         # Estimation
    ("api/gabarit.py", "entete_marque("),                   # Coupes
    ("api/documents.py", "entete_marque("),                 # Gabarit sans enveloppe
    ("api/pre_dossier.py", "entete_marque("),               # pièces WeasyPrint du pré-dossier
    ("exports/etude_faisabilite.py", "entete_marque("),     # Étude de faisabilité
])
def test_d3_documents_sans_en_tete_le_recoivent(fichier, appel):
    src = Path(__file__).resolve().parents[1] / "src" / "labuse" / fichier
    assert appel in src.read_text()


def test_d3_estimation_rend_l_en_tete_commun():
    from labuse.exports.blocs.annonce import entete
    h = entete("12 Avenue Leconte de Lisle", "", "AA-1 · 01/12/2026")
    assert 'class="brand"' in h and "abar" not in h and "AA-1 · 01/12/2026" in h


# ── Décision 4 — pied d'une seule ligne, sans date, texte d'avertissement partout ; plus de bande jaune ─

@pytest.mark.parametrize("fichier", ["api/gabarit.py", "api/documents.py", "api/pre_dossier.py"])
def test_d4_pied_unique(fichier):
    s = (Path(__file__).resolve().parents[1] / "src" / "labuse" / fichier).read_text()
    assert "LABUSE · Gabarit\")" not in s and "pré-analyse, non contractuel.\")" not in s
    assert "Cartouche(titre, \"\", LIBELLE)" not in s
    assert "FOOT_LIGNE" in s


def test_d4_pre_dossier_fpdf_sans_bande_jaune():
    from labuse.api import pre_dossier as pd
    pdf = pd._pdf_a4()
    pdf.add_page()
    pdf.set_font("inter", size=9)
    pdf.cell(0, 5, "x")
    out = bytes(pdf.output())
    p = fitz.open(stream=out)[0]
    jaunes = [d for d in p.get_drawings() if d.get("fill") and d["fill"][0] > .95 and d["fill"][2] < .9]
    assert not jaunes
    from labuse.exports.rendu import FOOT_LIGNE
    texte = p.get_text()
    assert FOOT_LIGNE in texte.replace("\n", " ")
    bas = sorted({round(b[3]) for b in p.get_text("blocks") if b[1] > p.rect.height - 40})
    assert len(bas) == 1, f"pied sur plusieurs lignes : {bas}"


def test_d4_pre_dossier_fpdf_garde_le_libelle_preparatoire():
    from labuse.api import pre_dossier as pd
    pdf = pd._pdf_a4()
    pdf.add_page()
    texte = fitz.open(stream=bytes(pdf.output()))[0].get_text().replace("\n", " ")
    assert pd.LIBELLE[:60] in texte


# ── Décision 5 — un seul format de référence d'article, « Art. Ud.10, p. 44 », une seule fonction ────

@pytest.mark.parametrize("article, page, attendu", [
    ("Ud.10", 44, "Art. Ud.10, p. 44"),
    ("Article Ud.2", 39, "Art. Ud.2, p. 39"),
    ("art. UA 2.1", "17", "Art. UA 2.1, p. 17"),
    ("UC.9", 38, "Art. UC.9, p. 38"),
    ("Ud.10", None, "Art. Ud.10"),
])
def test_d5_ref_article(article, page, attendu):
    from labuse.exports.rendu import ref_article
    assert ref_article(article, page) == attendu


@pytest.mark.parametrize("brut, attendu", [
    ("Hauteur — Art. Ud.10 · p.44", "Hauteur — Art. Ud.10, p. 44"),
    ("(Art. Ud.10, p. 44)", "(Art. Ud.10, p. 44)"),
    ("(Article Ud.2 · p. 39)", "(Art. Ud.2, p. 39)"),
    ("PLU · art. UA 2.5.2 · p. 19", "PLU · Art. UA 2.5.2, p. 19"),
    ("Art. 1AUindicée 8 · p.146", "Art. 1AUindicée 8, p. 146"),
    ("prospect de l'article Uu.6 (p. 48)", "prospect de l'article Uu.6 (p. 48)"),   # prose : intacte
])
def test_d5_normaliser_refs(brut, attendu):
    from labuse.exports.rendu import normaliser_refs
    assert normaliser_refs(brut) == attendu


def test_d5_page_html_imprime_le_format_unique():
    from labuse.exports.rendu import Cartouche, page_html
    h = page_html("t", Cartouche("t", "r", "p"), "<p>Art. Ud.10 · p.44 et (Article Ud.2 · p. 39)</p>")
    assert "Art. Ud.10, p. 44" in h and "Art. Ud.2, p. 39" in h and "· p." not in h


# ── Décision 6 — une police, une échelle, aucun texte sous 7 points (figures comprises) ───────────────

def test_d6_svg_lisible_releve_les_petits_textes():
    from labuse.exports.rendu import svg_lisible
    svg = '<svg viewBox="0 0 340 250"><text font-size="10">5 m</text><text font-size="40">T</text></svg>'
    out = svg_lisible(svg, boite_pt=(252, 130.4))      # cadre du Dossier : échelle 0,52
    tailles = [float(x) for x in re.findall(r'font-size="([\d.]+)"', out)]
    assert tailles[0] * min(252 / 340, 130.4 / 250) >= 7.87 and tailles[1] == 40


def test_d6_figures_du_dossier_imprimees_au_dessus_du_plancher():
    """Le schéma 2D du Dossier (cadre 46 mm) : « 5 m » et « ↑ Nord » au-dessus de 7 pt une fois rendus."""
    from labuse.exports import robinet_fiche as rf
    src = Path(rf.__file__).read_text()
    assert "svg_lisible(gabarit_svg(res)" in src and "svg_lisible(gabarit_svg_3d(res)" in src


def _tailles_litterales(css: str) -> list:
    return re.findall(r"font-size:\s*[\d.]+(?:pt|px)", css)


def test_d6_estimation_et_etude_sur_l_echelle_unique():
    from labuse.exports import builder, etude_faisabilite
    assert not _tailles_litterales(builder._ANNONCE_PAGE_CSS)
    assert not _tailles_litterales(etude_faisabilite._STYLE)


def test_d6_pre_dossier_plus_de_verdana_et_aucun_texte_sous_le_plancher():
    s = (Path(__file__).resolve().parents[1] / "src" / "labuse" / "api" / "pre_dossier.py").read_text()
    assert "_PAGE_CSS.format" not in s            # pièces WeasyPrint : feuille commune (Inter embarquée)
    tailles = [float(x) for x in re.findall(r"size=([\d.]+)", s)]
    sous = [t for t in tailles if t < 7.875 and t != 6.8]    # 6,8 = tampon des CERFA, non touchés
    assert not sous, sous


def test_d6_plus_de_glyphe_hors_inter_dans_le_dossier():
    s = (Path(__file__).resolve().parents[1] / "src" / "labuse" / "exports" / "miroir.py").read_text()
    assert "∪" not in s


# ── Décision 7 — Vue 3D du Dossier : quand elle ne peut pas être dessinée, une phrase dit pourquoi ──────

@pytest.mark.parametrize("gab, fiche, attendu", [
    ({"served": True, "svg3d": None}, {}, "hauteur"),
    ({"served": False, "motif": "Limite de ravine non qualifiée"}, {}, "Limite de ravine non qualifiée"),
    ({"served": False, "motif": None}, {"potentiel_a_batir": {"motif": "Zone à urbaniser fermée (1AUmut)"}},
     "Zone à urbaniser fermée (1AUmut)"),
])
def test_d7_vue_3d_absente_dit_pourquoi(monkeypatch, gab, fiche, attendu):
    from labuse.exports import miroir, robinet_fiche as rf
    monkeypatch.setattr(rf, "_gabarit", lambda db, idu: gab)
    v = rf._c_gab_plan_3d(None, "97411000BD0821", fiche)
    assert v, "la vue 3D absente ne doit plus disparaître en silence"
    html = miroir._r_gabarit_plan_3d(v)
    assert "Vue 3D" in html and attendu in html and "<svg" not in html


def test_d7_vue_3d_dessinee_inchangee(monkeypatch):
    from labuse.exports import miroir, robinet_fiche as rf
    monkeypatch.setattr(rf, "_gabarit", lambda db, idu: {"served": True, "svg3d": "<svg>v</svg>"})
    assert "<svg>v</svg>" in miroir._r_gabarit_plan_3d(rf._c_gab_plan_3d(None, "x", {}))


# ── Décision 9 — « sur_place » remplacé par son libellé client ; colonne coupée de l'Estimation ───────

@pytest.mark.parametrize("code, libelle", [("sur_place", "site recensé sur la parcelle"),
                                          ("proche_100m", "site recensé à moins de 100 m")])
def test_d9_casias_libelle_client(code, libelle):
    from labuse.exports import robinet_fiche as rf
    v = rf._c_casias(None, "x", {"sols": {"casias_statut": code}})
    assert v == libelle and "_" not in v


def test_d9_grilles_de_l_estimation_ne_debordent_pas():
    """Une colonne de grille « 1fr » s'élargit à son contenu le plus long et sort de la page (colonne
    « Sur cette parcelle » coupée) : les colonnes sont bornées (minmax(0, 1fr))."""
    from labuse.exports.builder import _ANNONCE_PAGE_CSS
    for g in ("fongrid", "mkgrid", "estgrid", "lgrid", "liengrid", "amaps"):
        regle = re.search(r"\." + g + r"\s*\{([^}]*)\}", _ANNONCE_PAGE_CSS).group(1)
        assert "minmax(0" in regle, g


def test_d9_aucun_identifiant_de_reservoir_dans_les_sources():
    from labuse.exports.blocs.sources import _SOURCE_ALIAS
    assert _SOURCE_ALIAS.get("cadastre_epoque", "cadastre_epoque") != "cadastre_epoque"


# ── Décision 8 — pages presque vides : le contenu remonte sur la page précédente ───────────────────────

def test_d8_plus_de_saut_force_qui_laisse_une_page_presque_vide():
    from labuse.exports import builder, etude_faisabilite
    src = Path(__file__).resolve().parents[1] / "src" / "labuse"
    assert "page-break-before:always" not in builder._ANNONCE_PAGE_CSS            # Estimation
    assert ".cover { page-break-after: auto; }" in etude_faisabilite._STYLE        # Étude p. 2
    assert 'class="vue3d" style="break-before:page"' not in (src / "exports/blocs/gabarit.py").read_text()
    assert ".coupes3d:first-of-type" in (src / "api/gabarit.py").read_text()       # Coupes p. 1





def test_dpu_renforce_dit_renforce_au_droit_des_sols():
    """Le Port AH1072 (02/12) : seul le périmètre RENFORCÉ couvre la parcelle (statut servi « renforce ») ;
    la ligne DPU du Dossier le dit, comme la fiche — plus une phrase qui se lit comme un DPU simple."""
    from labuse.exports.miroir import _r_dpu
    base = "d'après les annexes du PLU approuvé le 02/10/2018"
    h = _r_dpu({"etat": "servi", "statut": "renforce", "base": base}).replace("&#x27;", "'")
    assert "droit de préemption urbain renforcé" in h
    h2 = _r_dpu({"etat": "servi", "statut": "simple", "base": base}).replace("&#x27;", "'")
    assert "renforcé" not in h2 and "droit de préemption urbain (DPU)" in h2
