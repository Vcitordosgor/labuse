"""FICHE-20-FIX-1 — filets des corrections de données de la fiche parcelle (audit FICHE-20)."""
from types import SimpleNamespace

from labuse.exports import miroir


def _val(v):
    return SimpleNamespace(valeur=v)


# A1 — France Ruralités : une commune « hors » (Le Port) ne compte pas comme dispositif au Dossier.
def test_a1_frr_hors_pas_compte_au_dossier():
    tf = {"zfang": {"libelle": "Régime standard"},
          "frr": {"classement": "hors", "libelle": "Commune hors zone (non classée)."},
          "dispositifs_dom": [{"libelle": "Zone B1"}], "perimetres": []}
    t, _, _ = miroir._verdict_factuel("fiscalite", {"perimetres_dispositifs_liste": _val(tf)})
    assert "1 dispositif territorial" in t


def test_a1_frr_partie_compte():
    tf = {"zfang": {"libelle": "Régime standard"},
          "frr": {"classement": "partie", "libelle": "Commune classée FRR en partie"},
          "dispositifs_dom": [{"libelle": "Zone B1"}], "perimetres": []}
    t, _, _ = miroir._verdict_factuel("fiscalite", {"perimetres_dispositifs_liste": _val(tf)})
    assert "2 dispositifs territoriaux" in t


# A2 — Date du PLU : la date d'APPROBATION (Sudocuh), jamais la date de couverture/mise en ligne ;
# même valeur fiche (plu_fraicheur.document_servi) et Dossier (approbation_sudocuh).
class _FakeDb:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, *_a, **_k):
        rows = self.rows

        class R:
            def mappings(self):
                return self

            def first(self):
                return rows

        return R()

    def rollback(self):
        pass


def test_a2_approbation_plu_sudocuh():
    import datetime as dt

    from labuse import plu_dates
    plu_dates._CACHE.clear()
    db = _FakeDb({"approbation_opp": dt.date(2013, 10, 26), "executoire_du_vigueur": dt.date(2013, 11, 29)})
    assert plu_dates.approbation_plu(db, "97411") == dt.date(2013, 10, 26)


def test_a2_fiche_affiche_approbation_pas_couverture(monkeypatch):
    import datetime as dt

    from labuse import plu_dates
    from labuse.api import app as A
    monkeypatch.setattr(plu_dates, "approbation_plu", lambda db, insee: dt.date(2013, 10, 26))
    pf = A._plu_fraicheur("97411000BD0821", db=object())
    assert "26/10/2013" in pf["document_servi"]
    assert "02/2024" not in pf["document_servi"]
    assert "couverture" not in pf["document_servi"].lower()
    assert pf["approbation_sudocuh"] == "2013-10-26"


# A3 — Emplacement réservé : une seule lecture (seuil 0,1 % de la parcelle, celle de _dispositifs_block)
# pour la fiche, les pièges et le Dossier. BD0821 : l'ER ne fait que toucher le bord (0,0 %).
def _db():
    import pytest
    from labuse.db import make_engine
    from sqlalchemy.orm import Session
    try:
        s = Session(make_engine("postgresql+psycopg://openclaw@localhost:5432/labuse"))
        s.execute(__import__("sqlalchemy").text("SELECT 1 FROM parcels LIMIT 1"))
    except Exception:  # noqa: BLE001 — base réelle absente (CI) : test sauté
        pytest.skip("base labuse indisponible")
    s.execute(__import__("sqlalchemy").text("SET TRANSACTION READ ONLY"))
    return s


def test_a3_er_contact_de_bord_pas_dans_les_pieges():
    from labuse.api.servitudes import contraintes_parcelle
    with _db() as db:
        items = contraintes_parcelle(db, "97411000BD0821")
    assert not any("Emplacement réservé" in (i.get("effet") or "") for i in items)


def test_a3_er_reel_reste_dans_les_pieges():
    from labuse.api.servitudes import contraintes_parcelle
    with _db() as db:
        items = contraintes_parcelle(db, "97407000BM0010")
    assert any("ER 3" in (i.get("effet") or "") or "Emplacement réservé" in (i.get("effet") or "")
               for i in items)


def test_a3_er_commune_sans_plu_sans_objet():
    from labuse.exports.robinet_fiche import _c_er
    f = {"dispositifs": {"er": None}, "plu_fraicheur": {"statut": "rnu"}}
    v = _c_er(None, "97417000BH0102", f)
    assert v and "sans objet" in str(v).lower()


def test_a3_er_prescriptions_non_verifiables():
    from labuse.exports.robinet_fiche import _c_er
    f = {"dispositifs": {"er": None}, "plu_fraicheur": {"statut": "a_jour"}, "prescriptions_verifiables": False}
    v = _c_er(None, "97405000AE0248", f)
    assert v and "non vérifiable" in str(v).lower()


# A4 — Dirigeant : la requête ne plante plus (ORDER BY sur une colonne absente de la sous-requête) et
# une erreur n'est plus avalée en silence.
def test_a4_dirigeant_servi():
    from labuse.api.app import _pm_dirigeant
    with _db() as db:
        d = _pm_dirigeant(db, "310836309")   # société avec un dirigeant personne physique daté
    assert d and d["nom"] and "age" not in d   # FICHE-20-FIX-2 (4) — âge masqué


def test_a4_erreur_dirigeant_journalisee(caplog):
    from labuse.api.app import _pm_dirigeant

    class Casse:
        def begin_nested(self):
            raise RuntimeError("panne")

    with caplog.at_level("WARNING"):
        assert _pm_dirigeant(Casse(), "444764096") is None
    assert any("dirigeant" in r.getMessage().lower() for r in caplog.records)


# A6 — Pôle d'échange : seuls les vrais pôles (un point de taxi 4x4 n'en est pas un).
def test_a6_pas_de_taxi_4x4_comme_pole():
    from labuse.api.app import _proximites_block
    with _db() as db:
        p = _proximites_block(db, "97415000AV0342") or {}
    pole = p.get("pole") or {}
    assert "4X4" not in (pole.get("nom") or "")


def test_a6_vrai_pole_garde():
    from labuse.api.app import _proximites_block
    with _db() as db:
        p = _proximites_block(db, "97411000BD0821") or {}
    assert "Chaudron" in ((p.get("pole") or {}).get("nom") or "")


# A7 — SDP consommée : l'emprise bâtie retranchée est l'empreinte BD TOPO MESURÉE (AV0342 : 172 m²,
# comme le bloc Bâti), plus le ratio sur l'aire du plan × la contenance (179 m²). Niveaux : égout
# 4,7 m → 2 niveaux, cohérent avec BD TOPO (2 étages) — non modifié.
def test_a7_emprise_batie_mesuree():
    from sqlalchemy import text

    from labuse.faisabilite.residuel import compute_residuel
    with _db() as db:
        pid = db.execute(text("SELECT id FROM parcels WHERE idu='97415000AV0342'")).scalar()
        r = compute_residuel(db, pid)
    assert r["emprise_batie_m2"] == 172


# B8 — Compteur « Pièges et risques » : UNE fonction (servitudes.pieges_risques) pour la fiche et le
# Dossier ; compte risques naturels, installations classées (et sols pollués), servitudes qui limitent
# la construction ; jamais le DPU ni la clause de logements sociaux ; donne le risque le plus grave.
def _pr(idu):
    from labuse.api.servitudes import pieges_risques
    with _db() as db:
        return pieges_risques(db, idu)


def test_b8_av0342_sans_dpu_ni_mixite():
    r = _pr("97415000AV0342")
    libs = " ".join(e["libelle"] for e in r["elements"]).lower()
    assert "préemption" not in libs and "logements aidés" not in libs
    assert r["n"] == len(r["elements"]) >= 1
    assert r["plus_grave"]["famille"] == "Risque naturel"


def test_b8_bm0010_compte_l_installation_classee():
    r = _pr("97407000BM0010")
    assert any(e["famille"] == "Installation classée ou sol pollué" and "DISTRI MASCAREIGNES" in e["libelle"]
               for e in r["elements"])
    assert not any("préemption" in e["libelle"].lower() for e in r["elements"])


def test_b8_bh0102_plus_grave_zone_rouge():
    r = _pr("97417000BH0102")
    assert r["plus_grave"]["gravite"] == 5 and "rouge" in r["plus_grave"]["libelle"].lower()


def test_b8_meme_compte_au_dossier():
    from labuse.faits_parcelle import n_categories_contraintes
    with _db() as db:
        assert n_categories_contraintes(db, "97407000BM0010") == _pr("97407000BM0010")["n"]


def test_b8_tuile_dossier():
    t = miroir._tuile_pieges({"n": 3, "plus_grave": {"libelle": "PPR inondation — zone rouge sur plus de 99 % de la parcelle", "gravite": 5}})
    assert t == "3 · le plus grave : PPR inondation · zone rouge"
    assert miroir._tuile_pieges({"n": 0, "plus_grave": None}) == "aucun relevé"


def test_b8_c12_copilote_meme_compteur_et_contenance():
    from labuse.copilote_v2.outils import fiche_parcelle
    with _db() as db:
        r = fiche_parcelle(db, idu="97415000AV0342")
    assert r.data["surface_m2"] == 653
    assert r.data["pieges_et_risques"]["n"] == _pr("97415000AV0342")["n"]


# B9 — Fibre : UNE phrase (arcep_fibre.fibre_phrase) pour l'écran et le Dossier.
def test_b9_fibre_meme_phrase():
    from labuse.ingestion.arcep_fibre import fibre_phrase
    v = {"etat": "servi", "ftth": True, "operateurs": ["MILK", "SRR"], "distance_m": 0, "adresse": "16 CHEMIN TANG KWOR"}
    p = fibre_phrase(v)
    assert p["courte"] == "FttH · immeuble sur la parcelle · 2 opérateurs"
    assert "16 CHEMIN TANG KWOR" in p["longue"] and "pas un raccordement établi" in p["longue"]
    import html
    assert html.unescape(miroir._r_fibre({**v, **{"phrase": p}})) == p["longue"]
    v9 = {**v, "distance_m": 9, "operateurs": ["A", "B", "C", "D", "E"]}
    assert fibre_phrase(v9)["courte"] == "FttH · immeuble à 9 m · 5 opérateurs"


# B9 — PEB : « hors zone » d'un côté = « aucune intersection » de l'autre (les deux PEB de l'île servis).
def test_b9_peb_couvert_partout_si_couche_presente():
    from labuse.api.servitudes import couverture_familles
    with _db() as db:
        assert "Bruit aéroportuaire" in couverture_familles(db, "Saint-Paul")


# B9 — Viabilisation : en-tête (mot) = détail et Dossier (libelle), une seule valeur.
def test_b9_viabilisation_meme_valeur():
    from labuse.faisabilite.viabilisation import BANDE_DA, BANDES
    import labuse.faisabilite.viabilisation as V
    for _seuil, code, _lib in BANDES:
        mot = BANDE_DA[code]["mot"]
        assert "confirmée" not in mot
        assert V.libelle_bande(code) == f"Viabilisation {mot}"


# B10 — Dernière vente : le Dossier précise, comme l'écran, quand le prix couvre plusieurs parcelles.
def test_b10_vente_groupee_au_dossier():
    import html

    from labuse.exports.blocs import identite
    m = {"valeur": 400000, "date_mutation": "2020-09-22", "nature": "Vente", "multi_parcelles": True, "n_parcelles": 4}
    for txt in (miroir._r_prix_achat(m), identite._achat(m)):
        t = html.unescape(txt)
        assert "Vente groupée" in t and "4 parcelles" in t and "n'est pas attribuable à cette seule parcelle" in t


# B11 — Niveau de vie : une moyenne s'appelle moyenne, le périmètre est dit.
def test_b11_dossier_niveau_de_vie_moyen_carreau():
    t = miroir._r_filosofi({"nivvie_moyen_eur": 28087, "taux_pauvrete_pct": 13})
    assert "Niveau de vie moyen 28" in t and "carreau 200 m" in t


def test_b11_flash_plus_de_revenu_median():
    from pathlib import Path
    tpl = Path("src/labuse/flash/templates/rapport.html.j2").read_text(encoding="utf-8")
    assert "Revenu médian / an" not in tpl and "Niveau de vie moyen / an" in tpl


def test_b11_etude_zone_dit_le_rayon():
    from labuse.exports.blocs import etude_zone
    assert etude_zone.libelle_niveau_vie(1.0) == "Niveau de vie moyen / an · rayon 1 km"
    assert etude_zone.libelle_niveau_vie(0.5) == "Niveau de vie moyen / an · rayon 0,5 km"



# E16 — l'ouverture d'une fiche ne lance aucun CREATE TABLE ni ALTER TABLE.
class _Enregistreur:
    def __init__(self, existe=True):
        self.sql, self.existe = [], existe

    def execute(self, stmt, *a, **k):
        q = str(stmt)
        self.sql.append(q)
        existe = self.existe

        class R:
            def scalar(self):
                return "plu_veille_etat" if existe else None

            def mappings(self):
                return self

            def first(self):
                return None

        return R()

    def begin_nested(self):
        import contextlib
        return contextlib.nullcontext()

    def rollback(self):
        pass

    def commit(self):
        pass

    def close(self):
        pass


def _ddl(sql):
    return [q for q in sql if q.lstrip().upper().startswith(("CREATE ", "ALTER ", "DROP "))]


def test_e16_lire_etat_sans_ddl():
    from labuse import controle_plu
    db = _Enregistreur()
    controle_plu.lire_etat(db, "97415")
    assert _ddl(db.sql) == []


def test_e16_cache_fiche_sans_ddl(monkeypatch):
    from labuse import db as dbmod
    from labuse.api import app as A
    rec = _Enregistreur()
    monkeypatch.setattr(dbmod, "session_factory", lambda: (lambda: rec))
    A._fiche_cache_db_put("97415000AV0342", "k", {"x": 1})
    assert _ddl(rec.sql) == []
