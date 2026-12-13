"""Connecteur Géorisques — API REST  [✓ live, SPIKE 2026-06 ; étendu Vague B 2026-07].

    https://www.georisques.gouv.fr/api/v1/...
    Confirmés (HTTP 200) : /gaspar/risques, /gaspar/catnat, /gaspar/azi,
    /zonage_sismique. Vague B (vérifié live 05/07/2026, INSEE 97415) :
      /ssp (sites et sols pollués : casias + instructions), /cavites, /installations_classees.
    ⚠ pas d'endpoint /ppr en v1 (404). ⚠ /rga (argiles) : 500 sur code_insee, vide sur latlon
    même en métropole — écarté (N/A géologique à La Réunion, île volcanique).
    Rate-limit officiel ~1000 req/min/IP → throttle prudent (leçon INPI : on ne se fait pas brider).
    Requête par code_insee, ou par latlon+rayon pour les aléas localisés.
"""
from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

from .base import Connector

BASE = "https://www.georisques.gouv.fr/api/v1"
PAGE_SIZE = 100          # max page raisonnable ; réduit les appels (1000 req/min/IP)
THROTTLE_S = 0.15        # ~6-7 req/s, très en deçà du plafond


class GeorisquesConnector(Connector):
    name = "Géorisques"
    test_url = f"{BASE}/gaspar/catnat"
    test_params = {"code_insee": "97415", "page": 1, "page_size": 1}

    def __init__(self, timeout: float | None = None, throttle_s: float = THROTTLE_S):
        super().__init__(timeout)
        self.throttle_s = throttle_s

    def _get(self, path: str, params: dict, max_retries: int = 4) -> dict:
        last: Exception | None = None
        for attempt in range(max_retries):
            try:
                with self._client() as c:
                    r = c.get(f"{BASE}/{path.lstrip('/')}", params=params)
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
        raise RuntimeError(f"Géorisques {path} — échec après {max_retries} essais ({last})")

    def _paginate(self, path: str, code_insee: str, subkey: str | None = None,
                  throttle_s: float | None = None) -> Iterator[dict]:
        """Itère les objets d'un endpoint paginé filtré par commune. `subkey` : pour /ssp, la
        sous-collection imbriquée ('casias' | 'instructions'), chacune avec ses propres pages."""
        throttle_s = self.throttle_s if throttle_s is None else throttle_s
        page = 1
        while True:
            data = self._get(path, {"code_insee": code_insee, "page": page, "page_size": PAGE_SIZE})
            block = data.get(subkey) if subkey else data
            if not isinstance(block, dict):
                return
            items = block.get("data") or []
            for it in items:
                yield it
            total_pages = int(block.get("total_pages") or 1)
            if page >= total_pages or not items:
                return
            page += 1
            if throttle_s:
                time.sleep(throttle_s)

    # ── Vague B : couches par commune (paginées) ──

    def sites_pollues(self, code_insee: str) -> Iterator[tuple[str, dict]]:
        """Sites et sols pollués /ssp → (subtype, objet).

        PÉRIMÈTRE TRANCHÉ (M74 B) — /ssp expose QUATRE sous-collections ; LABUSE en ingère TROIS,
        celles qui décrivent le SITE lui-même (signal de vigilance foncière), et en exclut une :
        - `casias` (ex-BASIAS) : inventaire historique des sites/activités potentiellement pollués
          — le plus large, informatif → INGÉRÉ.
        - `instructions` (ex-BASOL) : sites appelant une action des pouvoirs publics (pollution
          avérée en gestion) → INGÉRÉ.
        - `conclusions_sis` (SIS, art. L.125-6 CE) : Secteurs d'Information sur les Sols, périmètres
          MultiPolygon RÉGLEMENTAIRES opposables (info acquéreur + étude de sols) → INGÉRÉ.
        - `conclusions_sup` : Servitudes d'Utilité Publique liées aux sols pollués → **EXCLU ICI** :
          une SUP n'est pas un descripteur de site mais une servitude, DÉJÀ portée par la couche
          « SUP — assiettes GPU » (data_sources id 44). L'ingérer dans sol_pollue serait un DOUBLON
          de portée SUP. La vigilance sols pollués reste site-centrée (casias+instructions+sis).
        [✓ live 974]."""
        for it in self._paginate("ssp", code_insee, subkey="casias"):
            yield "casias", it
        for it in self._paginate("ssp", code_insee, subkey="instructions"):
            yield "instruction", it
        for it in self._paginate("ssp", code_insee, subkey="conclusions_sis"):
            yield "sis", it
        # conclusions_sup : volontairement NON ingéré ici (cf. docstring — doublon couche SUP id 44).

    def cavites(self, code_insee: str) -> Iterator[dict]:
        """Cavités souterraines /cavites (naturelle, carrière, ouvrage civil…). [✓ live 974]."""
        yield from self._paginate("cavites", code_insee)

    def installations_classees(self, code_insee: str) -> Iterator[dict]:
        """ICPE /installations_classees (régime, statut Seveso, code NAF). [✓ live 974]."""
        yield from self._paginate("installations_classees", code_insee)

    def mvt(self, code_insee: str) -> Iterator[dict]:
        """Mouvements de terrain /mvt (coulée, glissement, éboulement…) avec lon/lat + fiabilité.
        [✓ live 974 : 160 objets Saint-Paul, coordonnées réelles]."""
        yield from self._paginate("mvt", code_insee)

    def risques(self, code_insee: str, page_size: int = 50) -> dict:
        """Synthèse des risques de la commune (inondation, mvt de terrain, PPR…). [✓ live]"""
        return self._get("gaspar/risques", {"code_insee": code_insee, "page": 1, "page_size": page_size})

    def catnat(self, code_insee: str) -> dict:
        """Arrêtés de catastrophe naturelle — UNE page (compat). [✓ live]"""
        return self._get("gaspar/catnat", {"code_insee": code_insee})

    def catnat_arretes(self, code_insee: str) -> Iterator[dict]:
        """CIRCUIT-3 lot 6.1 — TOUS les arrêtés CatNat d'une commune (paginé, PAGE_SIZE=100). Le
        `catnat()` mono-page tronquait à 10/commune (bug `catnat_n`) ; ici on itère toutes les pages.
        [✓ live 974 : Saint-Denis 21 arrêtés]."""
        yield from self._paginate("gaspar/catnat", code_insee)

    def azi(self, code_insee: str) -> dict:
        """Atlas des Zones Inondables (proxy aléa inondation/littoral). [✓ live]"""
        return self._get("gaspar/azi", {"code_insee": code_insee})

    def resultats_rapport_risque(self, lat: float, lon: float) -> dict[str, Any]:
        """COCORICO-3 lot 1 — ERRIAL (état des risques officiel) par lat/lon. Un seul paramètre
        `latlon` (le centroïde parcelle contourne le piège INSEE, ex. 97407 = Le Port). Renvoie
        `adresse`, `commune`, `url` (page officielle Géorisques), `risquesNaturels`,
        `risquesTechnologiques` — chaque risque avec `present` + double statut commune/adresse.
        [✓ live 974 : 3 témoins HTTP 200]."""
        return self._get("resultats_rapport_risque", {"latlon": f"{lon},{lat}"})

    def rapport_pdf(self, lat: float, lon: float, code_insee: str | None = None,
                    max_retries: int = 3) -> bytes:
        """Le PDF officiel de l'état des risques (ERRIAL), ~1,2-2,4 Mo. PEU FIABLE (404 au retry, et —
        constaté — le serveur FERME la connexion sans clore proprement le corps : httpx/requests lèvent
        alors que le PDF EST intégralement reçu, là où curl l'accepte). On STREAME, on tolère la coupure
        de fin, et on ne garde le flux QUE s'il forme un PDF complet (`%PDF`…`%%EOF`). 3 tentatives ;
        repli LIEN côté appelant en cas d'échec (jamais d'écran bloqué)."""
        params: dict[str, Any] = {"latlon": f"{lon},{lat}"}
        if code_insee:
            params["code_insee"] = code_insee
        last: Exception | None = None
        for attempt in range(max_retries):
            try:
                buf = bytearray()
                with self._client(timeout=60.0) as c:   # ~2 Mo : délai large
                    with c.stream("GET", f"{BASE}/rapport_pdf", params=params) as r:
                        if r.status_code == 429 or r.status_code >= 500:
                            ra = r.headers.get("Retry-After")
                            time.sleep(float(ra) if (ra or "").isdigit() else min(20.0, 2 ** attempt))
                            last = RuntimeError(f"HTTP {r.status_code}")
                            continue
                        if r.status_code != 200:
                            last = RuntimeError(f"HTTP {r.status_code}")
                            time.sleep(0.5 * (attempt + 1))
                            continue
                        try:
                            for chunk in r.iter_bytes():
                                buf.extend(chunk)
                        except Exception:  # coupure de fin (RemoteProtocolError) — on garde le reçu
                            pass
                # ne retourner QU'un PDF complet (corps intègre malgré le framing cassé).
                if buf[:4] == b"%PDF" and b"%%EOF" in bytes(buf[-2048:]):
                    return bytes(buf)
                last = RuntimeError("PDF incomplet ou non-PDF")
                time.sleep(0.5 * (attempt + 1))
            except Exception as exc:  # réseau / timeout → retry poli
                last = exc
                time.sleep(0.5 * (attempt + 1))
        raise RuntimeError(f"Géorisques rapport_pdf — échec après {max_retries} essais ({last})")

    def by_latlon(self, lat: float, lon: float, rayon_m: int = 1000) -> dict[str, Any]:
        """Agrège quelques risques autour d'un point (rayon en m)."""
        common = {"latlon": f"{lon},{lat}", "rayon": rayon_m}
        out: dict[str, Any] = {}
        # M-C (F6) : /rga (argiles) RETIRÉ — le docstring de la classe l'écarte déjà (500/vide sur
        # latlon, aléa géologiquement N/A à La Réunion, île volcanique ; cf. georisques_layers.py).
        # Le garder ici interrogeait un endpoint mort à chaque appel.
        for key, path in [
            ("zonage_sismique", "zonage_sismique"),
            ("cavites", "cavites"),
            ("pollution", "ssp"),
        ]:
            try:
                out[key] = self._get(path, common)
            except Exception as exc:  # une source en panne n'empêche pas le reste (§4)
                out[key] = {"error": f"{type(exc).__name__}: {exc}"}
        return out
