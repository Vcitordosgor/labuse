"""Contrôle par intersection directe des couches locales avec les plans réellement servis.

Sélection hors des deux bancs. Un test par parcelle. Les aires de référence
sont recalculées en 2975, sans utiliser le découpage du moteur.
"""
import pytest
from scripts.etude_banc import etudier
from labuse.db import session_scope
from labuse.gabarit._geom import to_metric
from labuse.implantation.regles import charger
from shapely.geometry import shape
from sqlalchemy import text
from shapely import wkb
from shapely.geometry import Polygon
from shapely.ops import unary_union

def reference(db, idu, zone):
    brute, geom = db.execute(text("select contenance_m2,ST_AsBinary(geom_2975) from parcels where idu=:idu"),{"idu":idu}).one()
    contour=wkb.loads(bytes(geom))
    rows=db.execute(text("""
        SELECT s.kind,s.subtype, s.attrs->>'libelle',s.name,
               CASE WHEN kind='ppr' THEN labuse_ppr_couleur(s.subtype,s.attrs) END,
               ST_AsBinary(ST_Intersection(p.geom_2975, ST_MakeValid(s.geom_2975)))
        FROM parcels p JOIN spatial_layers s ON ST_Intersects(p.geom_2975,s.geom_2975)
        WHERE p.idu=:idu AND s.kind IN ('plu_gpu_zone','plu_gpu_prescription','ppr','ebc','emplacement_reserve')
          AND ST_Dimension(s.geom_2975)=2
        """),{"idu":idu})
    groupes={k:[] for k in ('zone','na','ebc','er','ppr')}
    for kind,code,lib,nom,coul,bin_geom in rows:
        geom=wkb.loads(bytes(bin_geom))
        if geom.area<=1e-8:continue
        if kind=='plu_gpu_zone':
            label=(lib or nom or '').strip().split(' ')[0].strip(':').upper()
            if label==zone.upper():groupes['zone'].append(geom)
            if (code or '').upper() in ('A','N'):groupes['na'].append(geom)
        if kind=='ebc' or (kind=='plu_gpu_prescription' and code=='01'):groupes['ebc'].append(geom)
        if kind=='emplacement_reserve' or (kind=='plu_gpu_prescription' and code=='05'):groupes['er'].append(geom)
        if kind=='ppr' and coul!='bleu':groupes['ppr'].append(geom)
    couches={k:unary_union(g) if g else Polygon() for k,g in groupes.items()}
    reste=contour
    mesures={'cadastre':float(brute),'sig':contour.area}
    for cause in ('na','zone','ppr','ebc','er'):
        avant=reste.area
        reste=reste.intersection(couches[cause]) if cause=='zone' else reste.difference(couches[cause])
        mesures[cause]=avant-reste.area
    mesures['nette']=reste.area
    return reste,mesures,couches


TEMOINS = [
    ("97406000AD0327", "Ub", "ebc"),
    ("97411000BZ0958", "Uh", "ebc"),
    ("97411000BZ0969", "Uh", "ebc"),
    ("97411000DR0217", "Ui", "ebc"),
    ("97411000DR0780", "Ui", "ebc"),
    ("97401000AP1245", "Ud", "na"),
    ("97403000AS1025", "Ua", "na"),
    ("97405000AM0071", "UC", "na"),
    ("97405000AM0644", "UC", "na"),
    ("97418000AT2191", "UB", "na"),
    ("97424000AI0813", "Ub", "ppr"),
    ("97424000AI2382", "Ub", "ppr"),
    ("97424000AL0470", "Ub", "ppr"),
    ("97424000AM0839", "Ub", "ppr"),
    ("97424000AP0077", "Ub", "ppr"),
]


@pytest.mark.reel
@pytest.mark.parametrize("idu,zone,cause", TEMOINS)
def test_assiette_et_plan(idu, zone, cause):
    mesurer(idu, zone, cause)


def mesurer(idu, zone, cause):
    with session_scope() as db:
        nette,m,groupes=reference(db,idu,zone)
        db.rollback()
    assert m["cadastre"] > 0
    assert m[cause]/m['sig'] > .10
    assert groupes['zone'].area > 0
    demande=dict(idus=[idu],type_projet='collectif',objectif='plus_logements',stationnement='aerien',
                 programme=dict(mode='maximum',parts={'T2':30,'T3':40,'T4':30}))
    p=etudier(demande)
    v=next((v for v in p.get('variantes',[]) if v.get('role')=='votre_programme' and not v.get('absente')),None)
    assert v, p.get('message')
    assert p['entrees']['zone'].upper()==zone.upper()
    t=p['terrain']
    assert abs(m['nette']-t['aire_nette_m2'])<=.06,(m['nette'],t['aire_nette_m2'])
    reg=charger(idu[:5],zone)
    m['ces']=reg.emprise_ces.valeur
    m['perm']=reg.pleine_terre.valeur
    assert m['ces'] and m['perm']
    assert not p.get('reserve_sol')
    assert abs(m['ebc']-t['ebc_hors_rouge_m2']) < 0.06
    assert abs(m['er']-t['reserve_hors_rouge_ebc_m2']) < 0.06
    assert abs(m['ppr']-t['ppr_rouge_m2']) < 0.06
    assert abs(m['sig'] - t['aire_union_m2']) < 0.06
    assert abs(m['sig']-m['na']-m['zone']-t['aire_dessin_m2']) < 0.06
    m['emprise']=v['emprise_sol_m2']
    m['terre']=v['pleine_terre_m2']
    m['logements']=v['resume']['logements']
    assert m['logements']>0 and m['emprise']<=m['nette']*m['ces']/100+.06
    assert m['terre']>=m['nette']*m['perm']/100-.06
    def lire(*kinds):
        return unary_union([to_metric(shape(f['geometry'])) for f in v['geojson']['features'] if f['properties']['kind'] in kinds])
    bati=lire('batiment_emprise')
    implant=lire('zone')
    parking=lire('place','allee','acces','rampe','sous_sol_emprise')
    assert bati.area>0 and implant.area>0 and parking.area>0
    m['zone_implantation']=implant.area
    m['debord_bati']=bati.difference(nette).area
    m['debord_zone']=implant.difference(nette).area
    m['debord_parking']=parking.difference(nette).area
    m['debord_reculs']=bati.difference(implant).area
    for cle in ('debord_zone','debord_bati','debord_parking','debord_reculs'):
        assert m[cle]<.01,(cle,m[cle])
    verifier_relief(p, v)
    return m


def verifier_relief(payload, plan):
    comparaison = payload["comparaison_terrain"]
    assert comparaison["rouge_m2"] == (payload["terrain"]["ppr_rouge_m2"] or 0)
    assert comparaison["maximum_reglementaire"] >= plan["resume"]["logements"]
    if comparaison["capacite_terrain"] is None:
        assert payload["reserve_terrain"] and payload["capacite_maximale"] is None
        return
    assert comparaison["capacite_terrain"] == plan["resume"]["logements"]
    assert comparaison["retenu"]
    plateformes = plan["modele_niveaux"]["plateformes"]
    assert set(plateformes) == {c["ref"] for c in comparaison["retenu"]}
    for c in comparaison["retenu"]:
        z = plateformes[c["ref"]]
        assert z["max_m"] - z["rdc_m"] <= c["limite_m"] + 1e-6
        assert z["rdc_m"] - z["min_m"] <= min(c["limite_remblai_m"], c["marge_m"]) + 1e-6
        assert z["max_m"] - z["min_m"] == pytest.approx(c["denivele_m"])
        assert c["denivele_m"] <= c["seuil_m"]
        assert c["hauteurs"] and c["cellules"] > 0
        assert all(h["hauteur_aval_m"] <= h["plafond_m"] for h in c["hauteurs"])
        assert z["rdc_m"] == c["rdc_m"]
    assert [c["resultat"] for c in plan["controles"] if c["nom"] == "Hauteur"] == ["Réussi"]
    assert not any(c["nom"] == "Implantation étagée à vérifier" for c in plan["controles"])


@pytest.mark.reel
@pytest.mark.parametrize("champ", ["emprise_ces", "pleine_terre"])
def test_maximum_sans_seuil_ne_devient_pas_un_prix(monkeypatch, champ):
    """Simuler une lacune du lecteur sur un terrain dont le plan est démontré."""
    from dataclasses import replace
    from labuse.implantation import regles
    from labuse.implantation.economie_etude import chiffrer

    def lecture_incomplete(*args, **kwargs):
        r = charger(*args, **kwargs)
        return replace(r, espaces_libres=None, **{champ: regles.Regle(champ, None, "%", False)})

    monkeypatch.setattr(regles, "charger", lecture_incomplete)
    p = etudier(dict(idus=[TEMOINS[0][0]], type_projet="collectif", objectif="plus_logements",
                     stationnement="aerien", programme=dict(mode="maximum", parts={"T2": 30, "T3": 40, "T4": 30})))
    assert p["reserve_sol"]["manque"]
    assert p["capacite_maximale"] is None
    v = next(v for v in p["variantes"] if not v.get("absente"))
    assert v["conditions_sol"]["ces_min_pct"] > 0
    assert 0 <= v["conditions_sol"]["permeabilite_max_pct"] < 100
    with pytest.raises(ValueError, match="base de prix"):
        chiffrer(p, v, {})


PENTES = [
    "97405000AM0071", "97411000BZ0958", "97411000DW0121", "97411000DW0224",
    "97411000DW0282", "97418000AT2191", "97424000AI2382", "97424000AL0470",
    "97424000AM0839", "97424000AP0077",
]


@pytest.mark.reel
@pytest.mark.parametrize("idu", PENTES)
def test_hauteurs_aval_sur_parcelle_en_pente(idu):
    p = etudier(dict(idus=[idu], type_projet="collectif", objectif="plus_logements",
                     stationnement="aerien", programme=dict(mode="maximum", parts={"T2": 30, "T3": 40, "T4": 30})))
    verifier_aval(p)


def verifier_aval(p):
    v = next(v for v in p["variantes"] if v["role"] == "votre_programme")
    verifier_relief(p, v)
    assert v["coupe_svg"] and v["planche_svg"]
    b = p["comparaison_terrain"]
    assert b["capacite_terrain"] and b["retenu"]
    assert max(x["denivele_m"] for x in b["initial"]) >= 2
    regles = charger(p["entrees"]["insee"], p["entrees"]["zone"])
    for ligne in b["retenu"]:
        sol = v["modele_niveaux"]["plateformes"][ligne["ref"]]
        assert ligne["source"] and ligne["definition"]
        mesures = {h["point"]: h for h in ligne["hauteurs"]}
        for point, regle in (("égout", regles.hauteur_egout), ("sommet", regles.hauteur_faitage)):
            h = mesures[point]
            assert h["article"] == regle.article and h["plafond_m"] == regle.valeur
            if point == "sommet" and "toit_origine_m" in ligne:
                assert h["origine_m"] == ligne["toit_origine_m"]
                assert h["hauteur_bati_m"] <= ligne["faitage_m"] + .0001
                assert 30 <= ligne["pente_toit_pct"] <= 100
            else:
                assert h["origine_m"] <= ligne["facade_min_m"]
            from math import ceil
            hauteur = sol["rdc_m"] + h["hauteur_bati_m"] - h["origine_m"]
            assert h["hauteur_aval_m"] == ceil(hauteur * 100 - 1e-7) / 100
            assert h["conforme"] and h["hauteur_aval_m"] <= regle.valeur
