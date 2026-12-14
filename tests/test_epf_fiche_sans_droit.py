"""EPF-1 — ligne « Foncier EPF » de la fiche sur une base SANS `droit_code` (cas de la prod au 14/12/2026).

Sans le droit du titulaire, `proprietaire_parcelle` rend « droit inconnu » (aucun propriétaire établi).
Avant le correctif, `_epf_fiche` en concluait que l'EPF n'était plus propriétaire et servait
« Ancien portage EPF » pour une parcelle encore détenue par l'EPF. Base simulée : pas de table
`parcelle_pm_droit`, pas de colonne `droit_code`, une ligne `parcelle_personne_morale`, une fiche EPF.
"""
from __future__ import annotations

from labuse.api.app import _epf_fiche

EPF = "444704977"


class _Res:
    def __init__(self, scalar=None, row=None):
        self._scalar, self._row = scalar, row

    def scalar(self):
        return self._scalar

    def mappings(self):
        return self

    def first(self):
        return self._row

    def all(self):
        return [self._row] if self._row else []


class _BaseSansDroit:
    """Répond aux seules requêtes de `_epf_fiche` / `proprietaire_parcelle`, comme la prod."""

    def __init__(self, siren_titulaire: str | None, statut_fiche: str = "en_portage"):
        self.siren = siren_titulaire
        self.statut_fiche = statut_fiche
        self.sql: list[str] = []

    def execute(self, stmt, params=None):
        q = str(stmt)
        self.sql.append(q)
        if "to_regclass('epf_portages')" in q:
            return _Res(scalar="epf_portages")
        if "to_regclass(:t)" in q:   # parcelle_pm_droit : absente en prod
            return _Res(scalar=False)
        if "information_schema.columns" in q:   # droit_code : absente en prod
            return _Res(scalar=False)
        if "FROM parcelle_personne_morale WHERE idu" in q:
            row = None if self.siren is None else {
                "siren": self.siren, "denomination": "TITULAIRE", "forme_juridique": None,
                "groupe": None, "groupe_label": None, "droit_code": None, "droit_label": None}
            return _Res(row=row)
        if "max(millesime) FROM parcelle_personne_morale" in q:
            return _Res(scalar=2026)
        if "FROM epf_portages WHERE idu" in q:
            return _Res(row={"statut_fiche": self.statut_fiche, "annee_acquisition": 2021,
                             "annee_retrocession": None, "destination": "Logements",
                             "programme": None, "repreneur": None, "avancement": None})
        raise AssertionError(f"requête inattendue : {q}")


def test_epf_titulaire_principal_sans_droit_est_propriete_epf():
    out = _epf_fiche(_BaseSansDroit(EPF), "97424000AE1149")
    assert out["cas"] == "A"
    assert out["statut"] == "Propriété de l'EPF Réunion"
    assert out["fiche_epf"] is True and out["annee_acquisition"] == 2021


def test_autre_titulaire_sans_droit_reste_ancien_portage_sans_proprietaire_affirme():
    out = _epf_fiche(_BaseSansDroit("123456789"), "97424000AE1149")
    assert out["cas"] == "B"
    assert out["statut"] == "Ancien portage EPF"
    assert out["proprietaire_actuel"] is None   # droit inconnu : aucun propriétaire affirmé


def test_retrocede_mais_epf_titulaire_sans_droit_reste_anomalie_sans_ligne():
    assert _epf_fiche(_BaseSansDroit(EPF, statut_fiche="retrocede"), "97406000AK0079") is None
