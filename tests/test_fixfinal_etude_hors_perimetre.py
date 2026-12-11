"""FIX-FINAL-1 — VERROU de la régression NU-E-055 / NU-D-001.

Une parcelle au RNU ou en zone rouge renvoie le refus « hors périmètre ». Le correctif de refus
servait `terrain = None` ; les enrichissements aval (`_attach_contraintes_signalees`,
`_attach_zone_gabarit`) faisaient `payload.setdefault("terrain", {})[...] = …` → comme `terrain`
EXISTE et vaut None, `setdefault` renvoie None et `None[...] = …` lève `TypeError` ressorti en
HTTP 500 — à l'écran ET au PDF — dès qu'une parcelle hors périmètre portait AU MOINS un aléa / DPU
(le cas des parcelles RNU/PPR, les plus consultées).

Ces tests reproduisent EXACTEMENT ce chemin (terrain=None + un aléa présent) SANS base : le refus
doit traverser l'enrichissement sans planter, et le PDF de refus doit se rendre (jamais un 500).
"""
from __future__ import annotations

import labuse.api.servitudes as servitudes
import labuse.api.modules as modules
from labuse.exports import etude_faisabilite as ef


def _payload_refus() -> dict:
    """Forme réelle du payload servi par `service._payload_hors_perimetre` pour un refus RNU."""
    return {
        "moteur": {"livrable": "IMPLANTATION-2"},
        "entrees": {"idus": ["97417000BI0076"], "commune": "Saint-Philippe",
                    "insee": "97417", "zone": None, "type_projet": "collectif", "objectif": "equilibre"},
        "regles": {"zone": None, "insee": "97417", "commune": "Saint-Philippe", "lignes": []},
        "terrain": None,            # ← le piège : terrain présent ET None (cas réel du refus d'avant le fix)
        "study_id": "EF-DEADBEEF",
        "statut_global": "hors périmètre",
        "verdict": "Étude hors périmètre",
        "message": "Commune au règlement national d'urbanisme — aucune zone PLU opposable.",
        "hors_perimetre": True,
        "motif_hors_perimetre": "rnu",
        "scenarios": [], "variantes": [], "capacite_maximale": None,
        "facteurs_limitants": [], "facteur_limitant": None,
    }


class _FakeResult:
    def __init__(self, scalar=None, first=None, allrows=None):
        self._s, self._f, self._a = scalar, first, allrows or []

    def scalar(self):
        return self._s

    def first(self):
        return self._f

    def mappings(self):
        return self

    def all(self):
        return self._a


class _FakeDb:
    """DB minimale : commune inconnue → DPU « non ingéré », aucune zone TRI/endiguement. Permet de
    traverser les requêtes de `_attach_contraintes_signalees` sans vraie base (le piège testé reste
    `terrain=None`, pas la présence d'une base)."""

    def execute(self, q, params=None):
        s = str(q)
        if "SELECT commune" in s:
            return _FakeResult(scalar=None)      # commune inconnue → dpu_ing False → « non ingéré »
        if "tri_zone" in s:
            return _FakeResult(allrows=[])
        if "endiguement" in s:
            return _FakeResult(first=None)
        return _FakeResult()


def _mock_aleas(monkeypatch):
    """Au moins un aléa + un DPU ⇒ `items` non vide ⇒ déclencheur exact du 500 d'origine."""
    monkeypatch.setattr(servitudes, "aleas_parcelle", lambda db, idu: [
        {"nature": "inondation", "niveau": "fort"},
        {"nature": "mouvement_terrain", "niveau": "fort"},
    ])


def test_contraintes_signalees_ne_plante_pas_sur_terrain_none(monkeypatch):
    _mock_aleas(monkeypatch)
    payload = _payload_refus()
    idus = payload["entrees"]["idus"]
    # Avant le fix : TypeError 'NoneType' object does not support item assignment → 500.
    modules._attach_contraintes_signalees(db=_FakeDb(), payload=payload, idus=idus)
    t = payload["terrain"]
    assert isinstance(t, dict)                      # terrain get-or-créé, jamais None
    contr = t.get("contraintes_signalees") or []
    assert any("inondation" in c for c in contr)    # les contraintes sont bien portées
    # EXPORTS-FIX-3 LOT 3 (#4, relecture) — DPU d'une commune sans périmètre : jamais « signalé ».
    # Décision Vic (EXPORTS-FIX-4 / COUVERTURE-24) : « non vérifié » remplace « non ingéré ».
    assert any("Droit de préemption" in c and "non vérifié" in c for c in contr)
    # le refus reste un refus : aucune étude n'est née de l'enrichissement
    assert payload["hors_perimetre"] is True and payload["verdict"] == "Étude hors périmètre"


def test_zone_gabarit_ne_plante_pas_sur_terrain_none(monkeypatch):
    # _attach_zone_gabarit s'appuie sur le Gabarit (collecte) ; indisponible → ne doit jamais planter,
    # et surtout ne jamais faire `None[...] = …`. On passe un payload terrain=None mono-parcelle.
    payload = _payload_refus()
    modules._attach_zone_gabarit(db=None, payload=payload, idus=payload["entrees"]["idus"])
    # pas d'exception ; terrain reste exploitable (dict ou None toléré, jamais un crash)
    assert payload["hors_perimetre"] is True


def test_pdf_refus_hors_perimetre_se_rend(monkeypatch):
    _mock_aleas(monkeypatch)
    payload = _payload_refus()
    modules._attach_contraintes_signalees(db=None, payload=payload, idus=payload["entrees"]["idus"])
    rendu = ef.rendu_hors_perimetre(payload, genere_le="01/11/2026")
    html = rendu["html"]
    assert rendu["retenu_ref"] == "hors_perimetre"
    assert "Étude hors périmètre" in html
    assert "Saint-Philippe" in html
    assert "glement national" in html   # « règlement national d'urbanisme » (apostrophe échappée par esc)
    # les contraintes signalées figurent dans le document de refus
    assert "inondation" in html
    # le refus ne chiffre AUCUN programme : pas de capacité/logements fabriqués
    assert "logement" not in html.lower()
    # les seuls nombres du corps (hors pied « Données LABUSE au » et n° de doc, structurels dans les 8
    # documents) sortent du payload : aucune capacité inventée. On vérifie le libellé de refus, pas le
    # pied structurel (couvert par le verrou nombres_hors_payload sur les PDF réels de la suite).
    assert "Aucun programme" in html


def test_lecture_indisponible_identifie_la_parcelle_et_conserve_les_autres_alertes(monkeypatch):
    idus = ['97409000AX0255', '97409000AX0256']

    def aleas(db, idu):
        if idu == idus[1]:
            raise RuntimeError('source indisponible')
        return [dict(nature='inondation', niveau='fort')]

    monkeypatch.setattr(servitudes, 'aleas_parcelle', aleas)
    monkeypatch.setattr(servitudes, 'contraintes_parcelle', lambda db, idu: [])
    p = {}
    modules._attach_contraintes_signalees(_FakeDb(), p, idus)
    elements = p['terrain']['contraintes_signalees']
    assert 'inondation — niveau fort' in elements
    assert f'Aléas naturels — vérification indisponible sur {idus[1]}.' in elements
    assert not any(idus[0] in s for s in elements)
