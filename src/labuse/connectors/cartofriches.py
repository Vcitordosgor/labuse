"""Cartofriches — export public data.gouv.fr courant, enrichi par l'API Cerema.

L'API de préproduction est partielle (9 sites Saint-Paul contre 10 dans
l'export du 07/10/2026). Le catalogue public sélectionne l'édition à importer ;
l'API apporte les géométries et détails complémentaires, conservés avec leur origine.
"""
from __future__ import annotations

import time
import csv
import io
from shapely import wkt
from shapely.geometry import mapping
from collections.abc import Iterator

from .base import Connector

BASE = "https://apidf-preprod.cerema.fr"
THROTTLE_S = 0.15
DATASET_URL = "https://www.data.gouv.fr/api/1/datasets/sites-references-dans-cartofriches/"

# Champs de détail CLEAN à conserver (on écarte proprio_nom/proprio_type : chaînes JSON cassées
# côté API, sérialisées en tableau de caractères). Vérifié sur 97415_10812.
DETAIL_FIELDS = (
    "site_vocadomi", "site_reconv_type", "site_reconv_annee", "site_occupation",
    "sol_pollution_existe", "sol_pollution_origine", "site_numero_basol", "site_numero_basias",
    "urba_zone_lib", "urba_doc_type", "urba_datappro", "bati_nombre", "bati_etat",
    "taux_artif_ff", "zonage_enviro", "zone_activites", "date_creation", "date_mutation",
    "p_residentiel", "p_industriel", "p_tertiaire", "p_equipement", "p_culturel",
    "p_renaturation", "p_pv", "site_url", "source_url", "source_producteur",
)


class CartofrichesConnector(Connector):
    name = "Cartofriches (Cerema)"
    test_url = f"{BASE}/cartofriches/friches/"
    test_params = {"code_insee": "97415", "page": 1}

    def __init__(self, timeout: float | None = None, throttle_s: float = THROTTLE_S):
        super().__init__(timeout)
        self.throttle_s = throttle_s

    def _get(self, url: str, params: dict | None, max_retries: int = 4) -> dict:
        last: Exception | None = None
        for attempt in range(max_retries):
            try:
                with self._client() as c:
                    r = c.get(url, params=params or {})
                if r.status_code == 429 or r.status_code >= 500:  # transitoire → backoff patient
                    ra = r.headers.get("Retry-After")
                    time.sleep(float(ra) if (ra or "").isdigit() else min(20.0, 2 ** attempt))
                    last = RuntimeError(f"HTTP {r.status_code}")
                    continue
                r.raise_for_status()
                return r.json()
            except Exception as exc:  # réseau / timeout → retry poli
                last = exc
                time.sleep(0.5 * (attempt + 1))
        raise RuntimeError(f"Cartofriches {url} — échec après {max_retries} essais ({last})")

    def _api_geofriches(self, code_insee: str) -> Iterator[dict]:
        """Itère les friches (GeoJSON Features : géométrie + propriétés résumé) d'une commune,
        en suivant la pagination `next`."""
        url = f"{BASE}/cartofriches/geofriches/"
        params: dict | None = {"code_insee": code_insee}
        while url:
            data = self._get(url, params)
            for feat in data.get("features") or []:
                yield feat
            url = data.get("next")            # URL absolue de la page suivante (ou None)
            params = None
            if url and self.throttle_s:
                time.sleep(self.throttle_s)

    def geofriches(self, code_insee: str) -> Iterator[dict]:
        """Export public courant en référence ; API en complément géométrique.

        La préproduction peut omettre des sites : elle ne définit plus l'inventaire.
        Une panne de l'export fait échouer l'import, sans repli silencieux sur l'API.
        """
        dataset = self._get(DATASET_URL, None)
        candidates = [r for r in dataset.get("resources", [])
                      if r.get("title") == "friches-standard.csv" and r.get("last_modified")]
        if not candidates:
            raise RuntimeError("Export Cartofriches daté introuvable")
        resource = max(candidates, key=lambda r: r["last_modified"])
        with self._client(timeout=max(self.timeout, 120)) as client:
            response = client.get(resource["url"])
            response.raise_for_status()
        content = response.content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(content),
                                dialect=csv.Sniffer().sniff(content[:20000], delimiters=",;\t"))
        required = {"site_id", "comm_insee", "geompoint", "unite_fonciere_refcad"}
        if not required.issubset(reader.fieldnames or []):
            raise RuntimeError("Schéma de l'export Cartofriches inattendu")
        rows = [r for r in reader if r.get("comm_insee") == code_insee]
        if len({r["site_id"] for r in rows}) != len(rows):
            raise RuntimeError("Identifiants Cartofriches dupliqués dans l'export")
        try:
            api = {str(f["id"]): f for f in self._api_geofriches(code_insee)}
            api_error = None
        except RuntimeError as exc:
            api, api_error = {}, str(exc)
        self.export_metadata = {"url": resource["url"], "resource_id": resource["id"],
                                "published_at": resource["last_modified"],
                                "api_error": api_error}
        for raw in rows:
            clean = {k: v.strip() for k, v in raw.items()
                     if isinstance(v, str) and v.strip() not in ("", "NA", "N/A", "NULL")}
            previous = api.get(raw["site_id"], {})
            props = {**(previous.get("properties") or {}), **clean}
            geom = previous.get("geometry")
            geom_source = "API Cerema (complément non daté)" if geom else "Export public : point"
            if clean.get("geomsurf"):
                geom = mapping(wkt.loads(clean["geomsurf"]))
                geom_source = "Export public : surface"
            elif not geom and clean.get("geompoint"):
                geom = mapping(wkt.loads(clean["geompoint"]))
            if not geom:
                raise RuntimeError(f"Géométrie absente : {raw['site_id']}")
            yield {"id": raw["site_id"], "type": "Feature", "geometry": geom,
                   "properties": props, "export_record": raw,
                   "export_detail": clean, "api_feature": previous or None,
                   "provenance": {**self.export_metadata, "geometry_source": geom_source}}

    def detail(self, site_id: str) -> dict | None:
        """Détail 78 champs d'une friche. None si absent/inexploitable (on garde alors le résumé)."""
        try:
            return self._get(f"{BASE}/cartofriches/friches/{site_id}/", None)
        except Exception:
            return None
