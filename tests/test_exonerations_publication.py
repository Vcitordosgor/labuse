"""Recette isolée d'une publication, d'un retrait et d'une panne fournisseur."""
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from labuse.ingestion import exonerations_delta as sync
from labuse.taxe_amenagement import calculer, config


class PublicationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "exonerations.json"
        self.day = date(2026, 11, 26)
        self.version = "A"
        row = dict(departement="974", zone_application="Communale", date_effet="2022-01-01",
                   date_fin=None, parcelle=None, section=None, prefixe=None, def_prov="DEFINITIF")
        row.update(dict.fromkeys(sync.CHAMPS))
        self.rows = [dict(row, commune=f"{n:02d}") for n in range(1, 25)]
        self.rows.append(dict(row, commune=None, zone_application="Départementale"))
        self.compte = len(self.rows)
        self.exports = 0

    def source(self, client, suffix="", **params):
        if suffix == "/records":
            return {"total_count": self.compte}
        if suffix == "/exports/json":
            self.exports += 1
            return self.rows
        return {"metas": {"default": {"data_processed": self.version, "modified": "date",
                                      "records_count": self.compte}}}

    def run_sync(self):
        with patch.object(sync, "_json", self.source):
            return sync.synchroniser(None, self.path, self.day, 2026)

    def test_publication_retrait_et_calcul_sans_redemarrage(self):
        self.run_sync()
        self.run_sync()
        self.assertEqual(self.exports, 1)
        self.version = "B"
        self.rows[2]["locaux_habitation"] = 60
        self.rows[-1]["locaux_habitation"] = 20
        self.rows.append(dict(self.rows[2], section="AR", parcelle="1066", locaux_habitation=80))
        self.compte += 1
        self.run_sync()
        with patch.object(sync, "FICHIER", self.path):
            projet = dict(surface_taxable_m2=80, logement_aide=True, taux_communal_pct=5,
                          commune_projet="97403", idu_projet="97403000AR1066")
            self.assertEqual(config(projet["idu_projet"])["exonerations_locales"]["communes"]["97403"]["social"], 80)
            r = calculer(**projet)
            self.assertEqual(r["part_communale_eur"], 356.8)
            self.assertEqual(r["part_departementale_eur"], 713.6)
            self.rows[-1]["locaux_habitation"] = None
            self.version = "C"
            self.run_sync()
            self.assertEqual(calculer(**projet)["part_communale_eur"], 1784)

    def test_export_incomplet_et_echec_reseau(self):
        self.run_sync()
        avant = self.path.read_bytes()
        self.version = "B"
        self.compte += 1
        with self.assertRaises(ValueError):
            self.run_sync()
        with patch.object(sync, "_json", side_effect=OSError("Source indisponible")), self.assertRaises(OSError):
            sync.synchroniser(None, self.path, self.day, 2026)
        self.assertEqual(self.path.read_bytes(), avant)

    def test_date_effet_sans_republication(self):
        self.rows.append(dict(self.rows[2], date_effet="2026-11-27", immeubles_classes=75))
        self.compte += 1
        self.run_sync()
        self.assertFalse(sync.releve(self.path)["communes"])
        self.day = date(2026, 11, 27)
        self.run_sync()
        self.assertEqual(sync.releve(self.path)["communes"]["97403"]["monument"], 75)


if __name__ == "__main__":
    unittest.main()
