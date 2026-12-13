"""ETUDE-REPRISE-1 — invariants vérifiés sur le BANC réel (fichier hors dépôt, chiffres d'architectes).

Marqués `reel` : lecture SEULE de la base applicative (default_transaction_read_only sur la session),
terrains lus dans ~/Desktop/etude-reprise/banc.json (aucune référence de parcelle dans le dépôt). Chaque
invariant est GÉNÉRAL (vaut pour tout terrain) ; le banc ne fait que fournir des terrains réels.
"""
from __future__ import annotations

import json
import os

import pytest

pytestmark = pytest.mark.reel

BANC = os.environ.get("LABUSE_ETUDE_BANC", os.path.expanduser("~/Desktop/etude-reprise/banc.json"))


@pytest.fixture(scope="module")
def banc():
    if not os.path.exists(BANC):
        pytest.skip("banc hors dépôt absent")
    return json.load(open(BANC))


@pytest.fixture(scope="module")
def resultats(banc):
    """Rejoue chaque étude du banc une fois (lecture seule) ; {(clé, étude): payload}."""
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent")
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import NullPool

    from labuse.implantation.service import etudier_payload
    eng = create_engine(url, poolclass=NullPool,
                        connect_args={"options": "-c default_transaction_read_only=on -c timezone=Indian/Reunion"})
    out = {}
    s = sessionmaker(bind=eng, future=True)()
    try:
        for t in banc["terrains"]:
            for etude, req in t["etudes"].items():
                try:
                    out[(t["cle"], etude)] = etudier_payload(s, req)
                except ValueError as exc:
                    out[(t["cle"], etude)] = {"erreur": str(exc)}
                s.rollback()
    finally:
        s.close()
    return out


def _vp(p):
    return next((v for v in p.get("variantes") or [] if v.get("role") == "votre_programme" and not v.get("absente")), None)


def _lignes_validees(p) -> dict:
    return {l["nom"]: bool(l.get("validee")) for l in (p.get("regles") or {}).get("lignes") or []}


def test_jamais_exploitable_ni_chiffre_sans_regle_validee(resultats):
    for cle, p in resultats.items():
        if p.get("lotissement") or p.get("hors_perimetre") or "erreur" in p:
            continue
        lv = _lignes_validees(p)
        hauteur_ok = lv.get("hauteur à l'égout") or lv.get("hauteur au faîtage")
        # étape 2 — à défaut de hauteur absolue, la hauteur est bornée par un PROSPECT SUR VOIE chiffré, mesuré
        # au plan (contrôle « Prospect » portant « voie : H ≤ L + … »).
        vp = _vp(p) or {}
        prospect_ok = any(c.get("nom") == "Prospect (hauteur relative)" and str(c.get("regle", "")).startswith("voie : H ≤")
                          for c in vp.get("controles") or [])
        assert hauteur_ok or prospect_ok, (cle, "capacité chiffrée sans hauteur validée ni prospect chiffré")
        if str(p.get("statut_global", "")).startswith("exploitable"):
            for nom in ("recul sur voie", "recul sur limites séparatives"):
                assert lv.get(nom), (cle, nom)


def test_maximum_jamais_sous_la_saisie_qui_tient(resultats, banc):
    for t in banc["terrains"]:
        pm, pp = resultats.get((t["cle"], "maximum")), resultats.get((t["cle"], "programme"))
        if not pm or not pp or pm.get("lotissement") or pm.get("hors_perimetre") or "erreur" in pm:
            continue
        cap_max = (pm.get("capacite_maximale") or {}).get("logements") or 0
        # Une saisie non recalée sur la pente se compare au maximum à plat.
        # Contrôler séparément le nombre effectivement proposé pour le terrain.
        relief = pm.get("comparaison_terrain") or {}
        if relief.get("maximum_reglementaire") is not None:
            terrain = relief["capacite_terrain"]
            if terrain is None:
                assert pm.get("reserve_terrain") and pm["capacite_maximale"] is None, t["cle"]
            else:
                assert cap_max == terrain == _vp(pm)["resume"]["logements"], t["cle"]
                assert all(x["denivele_m"] <= x["seuil_m"] for x in relief["retenu"]), t["cle"]
            assert cap_max <= relief["maximum_reglementaire"], t["cle"]
            cap_max = relief["maximum_reglementaire"]
        dep = pp.get("depassement")
        if pp.get("statut_global") != "ne tient pas" and not dep:
            demande = sum(n for n in ((pp.get("programme_saisi") or {}).get("par_type") or {}).values()) \
                or ((_vp(pp) or {}).get("resume") or {}).get("logements") or 0
            assert cap_max >= demande, (t["cle"], cap_max, demande)
        # la meilleure capacité de la saisie (même répartition) n'est jamais au-dessus du maximum
        cap_saisie = (pp.get("capacite_maximale") or {}).get("logements") or 0
        assert cap_max >= cap_saisie - 1, (t["cle"], "maximum", cap_max, "< capacité saisie", cap_saisie)


def test_optimisation_jamais_plus_petite(resultats):
    for cle, p in resultats.items():
        vs = {v.get("role"): v for v in p.get("variantes") or [] if not v.get("absente")}
        if "optimisation" in vs and "votre_programme" in vs:
            assert vs["optimisation"]["resume"]["logements"] > vs["votre_programme"]["resume"]["logements"], cle


def test_message_ne_tient_pas_jamais_tronque(resultats):
    for cle, p in resultats.items():
        assert ": ." not in str(p.get("message") or ""), cle


def test_deficit_de_places_est_un_echec(resultats):
    for cle, p in resultats.items():
        for v in p.get("variantes") or []:
            if v.get("absente"):
                continue
            st = v.get("stationnement") or {}
            if st.get("places_imposees") and (st.get("places") or 0) < st["places_imposees"]:
                c = next((c for c in v.get("controles") or [] if c.get("nom") == "Stationnement"), None)
                assert c is not None and c.get("resultat") == "Échoué", (cle, v.get("role"), c)


def test_emplacements_reserves_lus_ou_signales(resultats):
    """Un emplacement réservé en base sur l'assiette est retiré de l'implantation et cité ; une commune dont
    les prescriptions ne sont pas chargées le dit."""
    for cle, p in resultats.items():
        t = p.get("terrain") or {}
        c = t.get("contraintes") or {}
        if not isinstance(c, dict) or p.get("lotissement") or p.get("hors_perimetre"):
            continue
        assert "prescriptions_non_chargees" in c, cle
        if c.get("emplacement_reserve"):
            assert (t.get("prescriptions_retirees_m2") or 0) > 0, cle


def test_ppr_decoupe_a_l_assiette(resultats):
    """Parcours 12 — la surface PPR citée ne dépasse jamais le terrain."""
    for cle, p in resultats.items():
        t = p.get("terrain") or {}
        assi = t.get("aire_dessin_m2") or t.get("contenance_totale_m2")
        if assi and isinstance(t.get("ppr_rouge_m2"), (int, float)):
            assert t["ppr_rouge_m2"] <= assi + 1.0, cle
        lot = p.get("lotissement")
        if lot:
            assert lot["bilan_surfacique"]["clos"], (cle, lot["bilan_surfacique"])


def test_lotissement_jamais_de_raison_absurde(resultats):
    """Parcours 9 — plus de « il reste X m² sur X m² — insuffisant » quand aucune voirie n'a été tracée."""
    for cle, p in resultats.items():
        lot = p.get("lotissement") or {}
        r = lot.get("raison") or ""
        if "il reste" in r:
            assert (lot.get("voirie_m2") or 0) > 0, (cle, r)


def test_desserte_nomme_la_rampe_en_sous_sol(resultats):
    """Parcours 5 — un plan en sous-sol avec rampe ne dit jamais « aucun accès dessiné »."""
    for cle, p in resultats.items():
        for v in p.get("variantes") or []:
            if v.get("absente") or (v.get("stationnement") or {}).get("mode") != "sous_sol":
                continue
            for c in v.get("controles") or []:
                if c.get("nom") == "Largeur de desserte":
                    assert "aucun accès" not in str(c.get("mesure")), (cle, c)
