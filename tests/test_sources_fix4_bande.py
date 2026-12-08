"""SOURCES-FIX-4 — décision Vic 08/12/2026 : la bande littorale d'une commune ne peut plus chuter de plus
de 30 % de surface à un chargement (l'INEC 2026, petits profils, l'avait réduite à presque rien)."""
import pytest


def test_chutes_bande_seuil_30_pourcent():
    from labuse.couverture import chutes_bande
    avant = {"Saint-Paul": 1000.0, "Saint-Leu": 1000.0, "Le Port": 1000.0, "Cilaos": 0.0}
    apres = {"Saint-Paul": 701.0, "Saint-Leu": 699.0, "Cilaos": 0.0}
    assert chutes_bande(avant, apres) == {"Saint-Leu": (1000.0, 699.0), "Le Port": (1000.0, 0.0)}


def test_bande_lue_par_la_fiche_est_celle_de_la_garde():
    """La garde surveille EXACTEMENT les sous-types que la fiche découpe comme bande."""
    import inspect
    from labuse import couverture
    from labuse.faisabilite import db
    src = inspect.getsource(db)
    assert "t.subtype IN ('bande_courte','bande_longue')" in src
    assert couverture.BANDE_LITTORALE_SUBTYPES == ("bande_courte", "bande_longue")
    assert couverture.BANDE_BAISSE_MAX == 0.30


@pytest.mark.db
def test_garde_refuse_une_bande_qui_fond():
    """Base de TEST : une grande bande remplacée par une petite → commit refusé, rien de publié ;
    l'autorisation générale de baisse de couverture NE suffit PAS (geste propre exigé)."""
    from sqlalchemy import text
    from labuse.couverture import BandeLittoraleEnBaisse
    from labuse.db import make_engine
    eng = make_engine()
    nom = "test_sf4_bande_garde"
    grand = "ST_Buffer(ST_SetSRID(ST_MakePoint(55.45, -20.88), 4326)::geography, 1500)::geometry"
    petit = "ST_Buffer(ST_SetSRID(ST_MakePoint(55.45, -20.88), 4326)::geography, 20)::geometry"
    ins = ("INSERT INTO spatial_layers (kind, subtype, name, geom, commune) "
           "VALUES ('trait_de_cote', 'bande_longue', :n, ST_Multi({g}), 'Saint-Denis')")
    with eng.connect() as c:
        if not c.execute(text("SELECT to_regclass('spatial_layers') IS NOT NULL")).scalar():
            pytest.skip("spatial_layers absente de la base de test")
        c.info["bande_baisse_autorisee"] = True
        c.execute(text("DELETE FROM spatial_layers WHERE name = :n"), {"n": nom})
        c.execute(text(ins.format(g=grand)), {"n": nom})
        c.commit()
        c.info.pop("bande_baisse_autorisee")          # info suit la connexion DBAPI du pool
    try:
        with eng.connect() as c:
            c.info["couverture_garde_forcee"] = True
            c.info["couverture_baisse_autorisee"] = True
            c.execute(text("DELETE FROM spatial_layers WHERE name = :n"), {"n": nom})
            c.execute(text(ins.format(g=petit)), {"n": nom})
            try:
                with pytest.raises(BandeLittoraleEnBaisse, match="Saint-Denis"):
                    c.commit()
                c.rollback()
            finally:
                c.info.pop("couverture_garde_forcee", None)
                c.info.pop("couverture_baisse_autorisee", None)
        with eng.connect() as c:
            a = c.execute(text("SELECT sum(ST_Area(geom_2975)) FROM spatial_layers WHERE name = :n"),
                          {"n": nom}).scalar()
            assert a > 5_000_000, "le chargement refusé n'a rien publié"
    finally:
        with eng.connect() as c:
            c.info["bande_baisse_autorisee"] = True
            c.info["couverture_baisse_autorisee"] = True
            c.execute(text("DELETE FROM spatial_layers WHERE name = :n"), {"n": nom})
            c.commit()
            c.info.pop("bande_baisse_autorisee", None)
            c.info.pop("couverture_baisse_autorisee", None)


def test_inec_ne_construit_plus_la_bande():
    """L'INEC (profils) charge des sous-types `inec_*` et ne purge que les siens : la bande 2018 survit."""
    import inspect
    from labuse.ingestion import layers_ingest as li
    src = inspect.getsource(li.ingest_trait_de_cote)
    assert li.INEC_PREFIXE == "inec_"
    assert '"sous_type": INEC_PREFIXE + _taux_subtype(taux)' in src
    assert "AND subtype LIKE 'inec\\\\_%'" in src


def test_bande_2018_figee():
    """Les 202 polygones de bande de l'indicateur 2018 (source de l'étape de PAUSE) sont figés."""
    import collections
    import gzip
    import json
    from importlib.resources import files
    f = files("labuse.ingestion") / "donnees" / "trait_de_cote_bande_2018.jsonl.gz"
    lignes = [json.loads(l) for l in gzip.open(f, "rt")]
    assert len(lignes) == 202
    assert collections.Counter(l["subtype"] for l in lignes) == {"bande_longue": 200, "bande_courte": 2}
    assert all(l["attrs"]["src"].startswith("GéoLittoral/Cerema — indicateur érosion") for l in lignes)
    assert len({l["commune"] for l in lignes}) == 17
