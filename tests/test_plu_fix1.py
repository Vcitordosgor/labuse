"""PLU-FIX-1 — filets SANS BASE des trois défauts graves de PLU-CONTROLE-1.

D1 — une hauteur générique ne sort plus jamais comme un chiffre : zone sans hauteur résolue pour la
     parcelle = hauteur « à vérifier au règlement », zone NON CALIBRÉE (capacité non calculée,
     Gabarit « PLU non calibré »). Cas : Saint-Benoît (hauteur par secteur graphique 4/7/10/13/15 m),
     La Possession (UAv/AUAv/AUBm), Saint-Denis (Udo/Uma).
D2 — UNE règle de zone servie (faisabilite.zone_servie) : verrou — tout fichier qui lit la couche
     `plu_gpu_zone` doit figurer dans la liste ci-dessous avec sa raison ; un nouveau lecteur qui
     calcule la zone d'une parcelle autrement fait échouer ce test.
D3 — la zone ne vient que d'un document de LA commune (idurba), seuil 5 % ET 10 m².

Les cas par PARCELLE (une par secteur de Saint-Benoît, Le Tampon BW1541, Saint-Philippe BE0017) sont
des tests `reel` (base) : tests/test_plu_fix1_reel.py.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "labuse"


# ── D1 ────────────────────────────────────────────────────────────────────────────────────────────
_SANS_HAUTEUR = [
    ("Saint-Benoît", "Ua"), ("Saint-Benoît", "Ub"), ("Saint-Benoît", "Ue"),
    ("Saint-Benoît", "Up"), ("Saint-Benoît", "Ut"),
    ("La Possession", "UAv"), ("La Possession", "AUAv"), ("La Possession", "AUBm"),
    ("Saint-Denis", "Udo"), ("Saint-Denis", "Uma"),
]


@pytest.mark.parametrize("commune,zone", _SANS_HAUTEUR)
def test_d1_aucune_hauteur_generique(commune, zone):
    from labuse.faisabilite.engine import HE_DEFAUT_GENERIQUE_M
    from labuse.faisabilite.zonage import _has_usable_height, resolve_zone
    r = resolve_zone(zone, commune)
    assert r is not None
    assert not isinstance(r.he_m, (int, float)), f"{commune} {zone} : hauteur chiffrée {r.he_m}"
    assert r.he_m != HE_DEFAUT_GENERIQUE_M and r.hf_m != HE_DEFAUT_GENERIQUE_M
    assert r.hauteur_estimee is False
    assert r.calibree is False and r.hauteur_a_verifier is True
    assert not _has_usable_height(r)


def test_d1_saint_benoit_le_reglement_fixe_la_plage_par_secteur():
    """La table du règlement reste 4/7/10/13/15 m (Art. U 4) — 9 m n'en fait pas partie."""
    from labuse.plu import destinations as D
    eg = D.regles_zone("97410", "Ub")["hauteur"]["egout"]
    assert eg.get("plage") and sorted(eg["plage_m"]) == [4, 7, 10, 13, 15]


@pytest.mark.parametrize("commune,zone", [("Saint-Benoît", "Ub"), ("La Possession", "UAv"),
                                          ("Saint-Denis", "Uma")])
def test_d1_moteur_capacite_non_calculee(commune, zone):
    from labuse.faisabilite.engine import estimate_capacity
    from labuse.faisabilite.zonage import resolve_zone
    f = estimate_capacity(resolve_zone(zone, commune), 1000.0)
    assert f.calibree is False
    assert f.cause == "hauteur_indispo", f.verdict
    assert f.fourchette.get("logements_au_sol") == (0, 0)


@pytest.mark.parametrize("commune,zone", [("Saint-Benoît", "Ub"), ("La Possession", "UAv")])
def test_d1_fiche_hauteur_a_verifier_au_reglement(commune, zone):
    from labuse.plu_reglement import resolve_reglement
    ref = resolve_reglement(commune, zone)
    assert ref["calibree"] is False and ref["hauteur_a_verifier"] is True
    h = next(v for v in ref["regles_valeurs"] if v["cle"] == "hauteur")
    assert h["etat"] == "a_verifier" and h["valeur"] == "à vérifier au règlement"
    assert "à vérifier au règlement" in ref["note"]


def test_d1_constante_generique_plus_lue_par_le_resolveur():
    txt = (SRC / "faisabilite" / "zonage.py").read_text(encoding="utf-8")
    assert "HE_DEFAUT_GENERIQUE_M" not in re.sub(r"#.*", "", txt)


# ── D2 / D3 : la règle ────────────────────────────────────────────────────────────────────────────
def test_d2_d3_regle_unique():
    from labuse.faisabilite import zone_servie as zs
    sql = zs.sql_parts_zones("SELECT 1")
    assert "left(z.attrs->>'idurba', 5) = left(s.idu, 5)" in sql          # D3 : même commune
    assert f"m2 >= {zs.SEUIL_PART_MIN_M2}" in sql                          # D3 : ≥ 10 m²
    assert f"100 * m2 >= {zs.SEUIL_PART_MIN_PCT} * a" in sql               # D3 : ≥ 5 %
    assert "sum(m2)" in sql and "GROUP BY idu, zone, fam" in sql           # D2 : somme par code
    assert (zs.SEUIL_PART_MIN_PCT, zs.SEUIL_PART_MIN_M2) == (5.0, 10.0)
    assert "ORDER BY idu, m2 DESC, zone" in zs.sql_zone_servie("SELECT 1")


def test_d2_table_ecran_batie_par_la_regle_unique():
    src = (SRC / "api" / "tiles.py").read_text(encoding="utf-8")
    body = src[src.index("def build_parcel_zone_plu"):src.index("def build_parcel_adresse")]
    assert "sql_zone_servie(" in body
    assert "ORDER BY p.idu, ST_Area" not in body
    sig = src[src.index("def _parcel_zone_plu_signature"):src.index("def parcel_zone_plu_perimee")]
    assert "REGLE_ZONE_VERSION" in sig            # changer la règle rend la table périmée


def test_d2_fiche_dossier_lisent_la_regle_unique():
    app = (SRC / "api" / "app.py").read_text(encoding="utf-8")
    body = app[app.index("def _reglement_plu_block"):app.index("def _potentiel_a_batir")]
    assert "parts_zones(" in body and "plu_gpu_zone" not in body.replace("plu_gpu_zone au", "")


# ── D2 : VERROU des lecteurs de la couche de zonage ───────────────────────────────────────────────
#: Seuls fichiers autorisés à lire `spatial_layers.kind = 'plu_gpu_zone'`, avec leur raison. Un
#: nouveau fichier = échec : il doit lire la zone servie (`parcel_zone_plu`, `zone_servie.zone_dominante`
#: ou `zone_servie.parts_zones`) au lieu de la recalculer.
LECTEURS_AUTORISES = {
    "faisabilite/zone_servie.py": "LA règle de zone servie",
    "api/tiles.py": "matérialise la règle (parcel_zone_plu) + signature d'entrées",
    "gabarit/builder.py": "découpe GÉOMÉTRIQUE des morceaux à cheval (même commune, ≥ 5 %/10 m²)",
    "faisabilite/db.py": "union géométrique U/AU de la commune (hors rouge), pas d'identité de zone",
    "pige/api.py": "union géométrique U/AU de la commune (assiette aléa déduit)",
    "faisabilite/potentiel_batir.py": "liste des codes U/AU de la commune (référentiel)",
    "faisabilite/bilan.py": "rattachement d'un livret Saint-Paul à une zone de livret (géographie)",
    "implantation/terrain.py": "clip géométrique de l'assiette d'implantation",
    "zone.py": "composition d'une zone dessinée (zone, commune, document affichés)",
    "api/servitudes.py": "géométrie de la zone AU servie (la zone vient de zone_servie)",
    "exports/builder.py": "fond de carte du Dossier (zones voisines dessinées) ; dominante = zone servie",
    "couche_intersection.py": "précalcul géométrique parcelle × couche",
    "api/moteurs.py": "comptages par commune",
    "bascule_gardes.py": "gardes de bascule (idurba ingéré, couverture)",
    "controle_plu.py": "veille PLU (idurba ingéré)",
    "couverture.py": "registre de couverture des sources",
    "circuit_verrous.py": "verrou de circuit (partition du témoin)",
    "verite_terrain.py": "tirage de strates de contrôle (bizone)",
    "filtres/cadre.py": "documentation du cadre de filtres",
    "filtres/sources.py": "filtre universel sur les zones (référentiel des lettres)",
    "models.py": "index partiel par kind (DDL)",
    "ingestion/agorah_plu.py": "ingestion",
    "ingestion/layers_ingest.py": "ingestion",
    "ingestion/anc.py": "proximité d'une zone U (bonus ANC), pas de zone de parcelle",
    "ingestion/division_or.py": "zone d'un LOT détaché (sous-partie), même commune",
    "ingestion/signals.py": "veille « changement de zone » (état comparé dans le temps) — à basculer "
                            "sur parcel_zone_plu avec un recalage de l'état (sinon faux signaux)",
}

_RE_LECTURE = re.compile(r"kind\s*=\s*'plu_gpu_zone'|kind\s+IN\s*\([^)]*'plu_gpu_zone'")
_RE_DOMINANTE = re.compile(r"ORDER BY[^\"']{0,80}ST_Area\(ST_Intersection", re.S)


def _lecteurs():
    out = {}
    for f in SRC.rglob("*.py"):
        txt = f.read_text(encoding="utf-8")
        if _RE_LECTURE.search(txt):
            out[str(f.relative_to(SRC))] = txt
    return out


def test_d2_verrou_aucun_nouveau_lecteur_de_zone():
    nouveaux = sorted(set(_lecteurs()) - set(LECTEURS_AUTORISES))
    assert not nouveaux, (
        "Nouveau lecteur de la couche de zonage : " + ", ".join(nouveaux) + ". La zone d'une parcelle "
        "se lit par parcel_zone_plu / zone_servie.zone_dominante / zone_servie.parts_zones (PLU-FIX-1).")


def test_d2_verrou_plus_de_plus_grand_polygone():
    """« le plus grand polygone » (ORDER BY ST_Area(ST_Intersection…)) sur la couche de zonage n'est
    toléré que pour un objet qui n'est PAS la parcelle (lot détaché) ou la veille historisée."""
    tolere = {"ingestion/division_or.py", "ingestion/signals.py"}
    fautifs = [f for f, txt in _lecteurs().items()
               if f not in tolere and _RE_DOMINANTE.search(txt)
               and "plu_gpu_zone" in txt[max(0, _RE_DOMINANTE.search(txt).start() - 900):
                                         _RE_DOMINANTE.search(txt).end()]]
    assert not fautifs, f"zone recalculée « plus grand polygone » dans : {fautifs}"


def test_d2_verrou_pas_de_zone_au_centroide():
    fautifs = [f for f, txt in _lecteurs().items()
               if f not in {"circuit_verrous.py"}
               and re.search(r"plu_gpu_zone'[^;]{0,200}(ST_Centroid|centroid\))", txt)]
    assert not fautifs, f"zone lue au centroïde dans : {fautifs}"
