"""SOURCES-FIX-4 lot A/F — le rattachement communal par la géométrie, prouvé sur la base réelle.

Tout se passe dans UNE transaction annulée : référentiel, fonctions et trigger sont posés dedans, puis
on rejoue le scénario du bug (ingestion par rectangle) et on vérifie que la base le refuse.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

from labuse.ingestion import rattachement_commune as rc

pytestmark = [pytest.mark.verrous, pytest.mark.db]

# Un carré de 10 m en plein Entre-Deux, et un rectangle à cheval Saint-Pierre / Le Tampon.
CARRE_ENTRE_DEUX = "POLYGON((55.4720 -21.2370,55.4721 -21.2370,55.4721 -21.2369,55.4720 -21.2369,55.4720 -21.2370))"


@pytest.fixture()
def tx(engine):
    """Base de TEST (jamais la base applicative) : la pose charge les contours depuis le fichier embarqué,
    tout se passe dans une transaction annulée."""
    with engine.connect() as c:
        c.rollback()
        t = c.begin()
        c.execute(text("SET LOCAL statement_timeout = '120s'"))
        c.execute(text("SET LOCAL labuse.rattachement = 'on'"))   # la suite le neutralise (conftest)
        rc.poser(c)
        try:
            yield c
        finally:
            t.rollback()

def _inserer(c, commune):
    return c.execute(text("""
        INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, commune)
        VALUES ('batiment', 'test_sf4', 'témoin', ST_SetSRID(ST_GeomFromText(:g), 4326),
                '{"n": 1}'::jsonb, :c)"""), {"g": CARRE_ENTRE_DEUX, "c": commune}).rowcount


def test_commune_fausse_corrigee_par_la_geometrie(tx):
    """Le bug : ingéré dans le rectangle de Saint-Pierre, l'objet d'Entre-Deux reçoit « Saint-Pierre »."""
    _inserer(tx, "Saint-Pierre")
    assert tx.execute(text("SELECT commune FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() \
        == "Entre-Deux"


def test_doublon_strict_refuse(tx):
    """La commune voisine réinsère le même objet : la base ne crée pas de seconde ligne."""
    assert _inserer(tx, "Entre-Deux") == 1
    assert _inserer(tx, "Saint-Pierre") == 0
    assert tx.execute(text("SELECT count(*) FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() == 1


def test_ligne_ile_reste_sans_commune(tx):
    tx.execute(text("""INSERT INTO spatial_layers (kind, subtype, geom, commune)
        VALUES ('sar', 'test_sf4', ST_SetSRID(ST_GeomFromText(:g), 4326), NULL)"""), {"g": CARRE_ENTRE_DEUX})
    assert tx.execute(text("SELECT commune FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() is None


def test_plus_grande_part_pour_un_objet_a_cheval(tx):
    """Objet à cheval : ~un demi-disque de 100 m côté Le Tampon, ~un disque de 10 m côté Saint-Pierre.
    Il va au Tampon (plus grande part), même inséré « dans le rectangle » de Saint-Pierre."""
    obj = """
        WITH t AS (SELECT ST_Union(g) AS g FROM communes_rattachement WHERE nom = 'Le Tampon'),
             s AS (SELECT ST_Union(g) AS g FROM communes_rattachement WHERE nom = 'Saint-Pierre'),
             p AS (SELECT ST_PointOnSurface(ST_Intersection(ST_Boundary(t.g), s.g)) AS pt FROM t, s)
        SELECT ST_Union(ST_Intersection(ST_Buffer(p.pt, 100), t.g), ST_Buffer(p.pt, 10)) FROM p, t"""
    g = tx.execute(text(obj)).scalar()
    assert tx.execute(text("SELECT labuse_commune_geo(CAST(:g AS geometry))"), {"g": g}).scalar() == "Le Tampon"


def test_contours_crees_et_remplis_avant_le_trigger(tx):
    """Base sans `communes_contours` (cas de la prod au 06/12/2026) : la pose crée la table depuis le
    fichier embarqué, construit le référentiel officiel, PUIS pose le trigger."""
    tx.execute(text("DROP TRIGGER IF EXISTS trg_layers_rattachement ON spatial_layers"))
    tx.execute(text("DROP TABLE IF EXISTS communes_rattachement"))
    tx.execute(text("DROP TABLE IF EXISTS communes_contours"))
    assert rc.poser(tx) == "communes_contours"
    e = rc.etat(tx)
    assert e["contours_officiels"] and e["trigger"] and e["origine_referentiel"] == "communes_contours"
    assert tx.execute(text("SELECT count(*) FROM communes_contours")).scalar() == 24
    _inserer(tx, "Saint-Pierre")
    assert tx.execute(text("SELECT commune FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() \
        == "Entre-Deux"


def test_referentiel_absent_ne_bloque_aucune_ecriture(tx):
    tx.execute(text("DROP TABLE communes_rattachement"))
    assert _inserer(tx, "Saint-Pierre") == 1
    assert tx.execute(text("SELECT commune FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() \
        == "Saint-Pierre"


def test_referentiel_vide_ne_bloque_aucune_ecriture(tx):
    tx.execute(text("TRUNCATE communes_rattachement"))
    assert _inserer(tx, "Saint-Pierre") == 1
    assert tx.execute(text("SELECT commune FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() \
        == "Saint-Pierre"


def test_ensure_ne_leve_jamais():
    """Base injoignable : `ensure_schema` continue, rien n'est levé."""
    from labuse.db import make_engine
    eng = make_engine(url="postgresql+psycopg://personne@127.0.0.1:1/aucune")
    assert rc.ensure_rattachement_commune(eng) is False


def test_fichier_contours_embarque_complet():
    import gzip
    import json
    with gzip.open(rc.CONTOURS_FICHIER, "rt") as f:
        fc = json.load(f)
    assert {x["properties"]["code"] for x in fc["features"]} == rc.CODES_974


def test_reglage_de_session_des_tests_neutralise(tx):
    """Seul `labuse.rattachement = off` (posé par la suite de tests) neutralise le trigger : la ligne
    fictive garde sa commune et le doublon voulu est accepté. Sans le réglage, il s'applique."""
    tx.execute(text("SET LOCAL labuse.rattachement = 'off'"))
    assert _inserer(tx, "TESTVILLE") == 1
    assert _inserer(tx, "TESTVILLE") == 1
    assert tx.execute(text("SELECT count(*) FROM spatial_layers WHERE subtype = 'test_sf4' "
                           "AND commune = 'TESTVILLE'")).scalar() == 2
    tx.execute(text("SET LOCAL labuse.rattachement = 'on'"))
    assert _inserer(tx, "TESTVILLE") == 0          # même ligne : refusée hors réglage de test


def test_aucun_ecrivain_applicatif_ne_pose_le_reglage():
    from pathlib import Path
    import labuse
    src = Path(labuse.__file__).resolve().parent
    poseurs = [str(p.relative_to(src)) for p in src.rglob("*.py")
               if ("labuse.rattachement" in p.read_text(encoding="utf-8")
                   or "LABUSE_RATTACHEMENT_SANS_POSE" in p.read_text(encoding="utf-8"))
               and p.name not in ("rattachement_commune.py", "commune_geometrie.py")]
    assert not poseurs, poseurs

def test_trigger_desactive_compte_comme_absent(tx):
    tx.execute(text("ALTER TABLE spatial_layers DISABLE TRIGGER trg_layers_rattachement"))
    assert rc.etat(tx)["trigger"] is False


def test_base_de_test_partagee_jamais_laissee_avec_le_trigger(monkeypatch):
    """`labuse_test` sert aussi au hook des autres branches : ensure_schema n'y laisse jamais le trigger."""
    monkeypatch.setenv(rc.SANS_POSE_ENV, "1")
    from labuse.ingestion import commune_geometrie as cg
    from labuse.db import make_engine
    eng = make_engine()
    assert rc.ensure_rattachement_commune(eng) is False
    assert cg.ensure_commune_geometrie(eng) == []


def test_moteur_applicatif_transmet_le_reglage_de_la_suite():
    """`make_engine` passe des options explicites : elles ne doivent pas écraser PGOPTIONS (sinon le
    trigger s'appliquerait aux lignes fictives de la suite)."""
    from labuse.db import make_engine
    with make_engine().connect() as c:
        assert c.execute(text("SELECT current_setting('labuse.rattachement', true)")).scalar() == "off"
        assert c.execute(text("SHOW timezone")).scalar() == "Indian/Reunion"


def test_commune_du_producteur_gardee_ecart_dans_commune_geometrie(tx):
    """v4.5 (PAUSE-2) : prescription du PLU de Saint-Pierre dessinée en Entre-Deux → la commune du
    document fait foi, la commune de la géométrie va dans `commune_geometrie`."""
    tx.execute(text("""INSERT INTO spatial_layers (kind, subtype, geom, attrs, commune)
        VALUES ('plu_gpu_prescription', 'test_sf4', ST_SetSRID(ST_GeomFromText(:g), 4326),
                '{"partition": "DU_97416"}'::jsonb, 'Saint-Pierre')"""), {"g": CARRE_ENTRE_DEUX})
    assert tx.execute(text("SELECT commune, commune_geometrie FROM spatial_layers "
                           "WHERE subtype = 'test_sf4'")).one() == ("Saint-Pierre", "Entre-Deux")


def test_couche_physique_toujours_recalculee_par_la_geometrie(tx):
    _inserer(tx, "Saint-Pierre")
    assert tx.execute(text("SELECT commune, commune_geometrie FROM spatial_layers "
                           "WHERE subtype = 'test_sf4'")).one() == ("Entre-Deux", None)


def test_liste_producteur_contient_les_couches_georisques_et_urbanisme():
    assert {"cavite", "mvt", "sol_pollue", "plu_gpu_zone", "plu_gpu_prescription", "dpu", "sup"} \
        <= set(rc.KINDS_COMMUNE_PRODUCTEUR)
