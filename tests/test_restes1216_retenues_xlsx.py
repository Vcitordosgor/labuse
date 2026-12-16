"""RESTES-1216 (b) — export Excel des Retenues : plus de colonne vide.

COCORICO-1 (pt 10) écrivait `zone_plu`, `sdp_restante_m2` et `proprietaire_pm` à None dans
`projet_retenues_xlsx` : 3 colonnes vides dans le fichier client. Elles sont remplies par les mêmes
sources que l'export de la liste ; un particulier n'est jamais nommé."""
from __future__ import annotations

import io

from openpyxl import load_workbook

from labuse.api import projets


class _Res:
    def __init__(self, rows, first=None):
        self._rows, self._first = rows, first

    def mappings(self):
        return self._rows

    def first(self):
        return self._first


class _DbFactice:
    def __init__(self):
        self.sql = []

    def execute(self, stmt, params=None):
        q = str(stmt)
        self.sql.append((q, params))
        if "FROM projets" in q:
            return _Res([], first=("Projet test",))
        assert "parcel_zone_plu" in q and "score_labuse" in q
        return _Res([
            {"idu": "974110000A0001", "zone_fam": "U", "zone_lib": "Ub", "sdp_residuelle_m2": 420},
            {"idu": "974110000A0002", "zone_fam": None, "zone_lib": "AUc", "sdp_residuelle_m2": None},
        ])


def test_retenues_xlsx_trois_colonnes_remplies(monkeypatch):
    retenues = [
        {"idu": "974110000A0001", "adresse": "1 rue A", "commune": "Saint-Denis", "surface_m2": 512.4,
         "etat_bien": "nu", "proprietaire_public": {"type": "personne_morale", "denomination": "SCI TEST"}},
        {"idu": "974110000A0002", "adresse": "2 rue B", "commune": "Saint-Denis", "surface_m2": 300,
         "etat_bien": "bati", "proprietaire_public": {"type": "particulier"}},
    ]
    monkeypatch.setattr(projets, "projet_parcelles", lambda pid, request, db, offset=0, limit=200:
                        {"retenues": retenues})
    import labuse.api.app as app_mod
    monkeypatch.setattr(app_mod, "_score_labuse_run", lambda: "q_v20")
    db = _DbFactice()
    r = projets.projet_retenues_xlsx(1, request=None, db=db)
    ws = load_workbook(io.BytesIO(r.body)).active
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    entete = next(i for i, row in enumerate(rows) if "974110000A0001" in row) - 1
    titres = [str(v or "").lower() for v in rows[entete]]
    a, b = rows[entete + 1], rows[entete + 2]

    def col(mot):
        return next(i for i, t in enumerate(titres) if mot in t)
    i_zone, i_sdp, i_pm = col("zone"), col("sdp"), col("propri")
    assert (a[i_zone], a[i_sdp], a[i_pm]) == ("U", 420, "SCI TEST")
    assert b[i_zone] == "AUc"
    assert b[i_pm] in (None, "", "—")          # particulier : jamais nommé
    # le run servi est bien celui passé à la requête
    assert any(p and p.get("sl_run") == "q_v20" for _, p in db.sql)
