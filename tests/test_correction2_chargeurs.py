"""CORRECTION-2 LOT 1 — chargeurs (sans base) : SRU 2026, Cerema ENAF, période DVF forcée, libellés."""
from __future__ import annotations

import sys
from datetime import date

import pytest

sys.path.insert(0, "scripts")


def _csv_sru_2026(lignes: int = 24) -> str:
    import ingest_sru
    col = ingest_sru.MILLESIMES["2026"]["col"]
    entetes = ["Code_INSEE_commune", "Nom_commune", "Nom_EPCI", *col.values()]
    out = [";".join(entetes)]
    for i in range(1, lignes + 1):
        v = {c: "0" for c in entetes}
        v.update({"Code_INSEE_commune": f"974{i:02d}", "Nom_commune": f"COMMUNE {i}", "Nom_EPCI": "X",
                  col["taux"]: "14,13%", col["cible"]: "25%", col["deficitaire"]: "1",
                  col["prelevement"]: " -   €"})
        out.append(";".join(v[c] for c in entetes))
    out.append(";".join(["01004", "AMBERIEU", "Y", *["0"] * len(col)]))
    return "\n".join(out)


def test_sru_2026_lit_les_colonnes_du_millesime():
    import ingest_sru
    lignes = ingest_sru.lire_sru(_csv_sru_2026(), "2026")
    assert len(lignes) == 24
    l = lignes[0]
    assert (l["taux_lls"], l["objectif_pct"], l["statut"]) == (14.13, 25.0, "deficitaire")
    assert "01/01/2025" in l["millesime"] and l["detail"]["fichier"] == "2026"


def test_sru_colonne_absente_refuse():
    import ingest_sru
    with pytest.raises(ValueError, match="absentes"):
        ingest_sru.lire_sru(_csv_sru_2026(), "2025")   # en-têtes 2026 lus avec la carte 2025


def test_sru_pas_24_communes_refuse():
    import ingest_sru
    with pytest.raises(ValueError, match="24 communes"):
        ingest_sru.lire_sru(_csv_sru_2026(23), "2026")


def _csv_enaf(n: int = 24) -> str:
    cols = [f"naf{a:02d}art{a + 1:02d}" for a in range(11, 25)] + [f"art{a:02d}hab{a + 1:02d}" for a in range(11, 25)]
    out = [",".join(["idcom", "idcomtxt", *cols])]
    for i in range(1, n + 1):
        out.append(",".join([f"974{i:02d}", f"C{i}", *["10000.0"] * len(cols)]))
    out.append(",".join(["01001", "Z", *["1.0"] * len(cols)]))
    return "\n".join(out)


def test_enaf_periodes():
    from labuse.ingestion import conso_enaf
    l = conso_enaf.lire_conso(_csv_enaf())[0]
    # 2011-2021 = 10 années × 1 ha ; 2021-2024 = 3 années ; 2024-2025 = 1 année
    assert (l["conso_2011_2021_m2"], l["conso_2021_2024_m2"], l["conso_2024_2025_m2"]) == (100000, 30000, 10000)


def test_enaf_refuse_fichier_incomplet():
    from labuse.ingestion import conso_enaf
    with pytest.raises(ValueError):
        conso_enaf.lire_conso(_csv_enaf(20))


@pytest.mark.parametrize("brut, token", [("full-2026-s1", "2026-S1"), ("2026-S1", "2026-S1"),
                                         ("full-2024.csv.gz", "2024")])
def test_token_periode(brut, token):
    from labuse.ingestion.fraicheur import _token_periode
    assert _token_periode(brut) == token


def test_millesime_dvf_ne_dit_charge_que_si_toutes_les_tables_y_sont():
    from labuse.ingestion.fraicheur import millesime_dvf_libelle
    assert "millésime 2026-S1" in millesime_dvf_libelle("2026-S1", date(2026, 6, 30))
    lib = millesime_dvf_libelle("2026-S1", date(2025, 12, 31))
    assert "millésime 2026-S1" not in lib and "31/12/2025" in lib and "2026-S1 incomplet" in lib
    assert len(lib) <= 64   # data_sources.source_millesime varchar(64)


def test_forcer_periode_ne_grave_pas_la_version_si_echec(monkeypatch):
    """La version `dvf:res:<token>` n'est écrite qu'APRÈS un actualiser réussi."""
    from labuse.ingestion import dvf_etalab, dvf_periode, fraicheur

    ecrits = []
    monkeypatch.setattr(fraicheur, "_ensure", lambda s: None)
    monkeypatch.setattr(fraicheur, "_etat_set", lambda s, c, v: ecrits.append((c, v)))
    res = dvf_etalab.Ressource(token="2026-S1", year=2026, sem=1, url="u/full-2026-s1.csv.gz",
                               version="20261020-114825", filesize=1)
    monkeypatch.setattr(dvf_etalab, "lister_ressources", lambda http_get=None: ([res], None))
    monkeypatch.setattr(dvf_etalab, "lignes_974", lambda r, http_get=None: [])

    def boum(*a, **k):
        raise ValueError("aucune disposition")
    monkeypatch.setattr(dvf_periode, "actualiser", boum)

    class S:
        def execute(self, *a, **k):
            class R:
                def scalar(self):
                    return 0
            return R()
    with pytest.raises(ValueError):
        fraicheur.forcer_periode_dvf(S(), "full-2026-s1", commit=False, log_fn=lambda *_: None)
    assert ecrits == []
