"""Comparer le périmètre réunionnais publié, jamais l'horodatage du catalogue national."""

import csv
import gzip
import hashlib
import io
import logging
import re
from contextlib import contextmanager

import httpx
from sqlalchemy import text

from .connectors.merimee import MerimeeConnector
from .ingestion.znieff import ILE_BBOX

# Projection commune aux deux côtés. Les dates de mise à jour des notices ne sont pas des versions.
REQUETES = {
    "Base Adresse Nationale": "SELECT id_ban FROM adresses",
    "ABF / Monuments historiques": "SELECT attrs->>'reference' AS ref,attrs->>'denomination' AS nom,attrs->>'nature_protection' AS nature,attrs->>'commune_source' AS commune FROM spatial_layers WHERE kind='abf'",
    "RNIC": "SELECT numero_immatriculation FROM rnic_coproprietes",
    "Population légale": "SELECT insee,pop_mun FROM population_legale",
    "ZNIEFF": "SELECT attrs->>'id_mnhn',attrs->>'modif_geo' AS geo,attrs->>'modif_adm' AS adm FROM spatial_layers WHERE kind='znieff'",
    "ACV / PVD / ORT": "SELECT insee,ort_signee,date_signature FROM commune_ort",
}
PERIODES = {
    "Fibre Arcep": "SELECT max(millesime) FROM arcep_immeubles",
    "Loyers OLL": "SELECT max(annee) FROM oll_loyers",
    "Trafic RN": "SELECT max(annee) FROM trafic_rn",
    "Sudocuh": "SELECT max(millesime_date) FROM sudocuh_procedures",
}


def cle(nom):
    return next((k for k in (*REQUETES, *PERIODES) if nom == k or nom.startswith((k + " ", k + "—"))), None)


def signature(lignes):
    valeurs = sorted("|".join(str(v or "") for v in ligne) for ligne in lignes)
    if not valeurs or any(not v.split("|")[0] for v in valeurs):
        raise ValueError("publication vide")
    return f"{len(valeurs)}:" + hashlib.sha256("\n".join(valeurs).encode()).hexdigest()


def application(db, k):
    if k in PERIODES:
        v = db.execute(text(PERIODES[k])).scalar()
        if not v:
            raise ValueError("millésime absent")
        return str(v)
    return signature(db.execute(text(REQUETES[k])))


@contextmanager
def flux(url):
    # Le RNIC national est trop gros pour être chargé en mémoire.
    with httpx.stream("GET", url, follow_redirects=True, timeout=45) as r:
        r.raise_for_status()
        yield r


def donnees(url, **params):
    r = httpx.get(url, params=params or None, timeout=45, follow_redirects=True)
    r.raise_for_status()
    return r.json()


def adresses(f):
    # Même filtre et même clé primaire que ban_adresses.ingest.
    ids = {
        row["id"]
        for row in csv.DictReader(f, delimiter=";")
        if row["lon"] and row["lat"] and (row["nom_voie"] or row["nom_ld"])
    }
    return signature((v,) for v in ids)


def publication(k, url):
    if k == "Fibre Arcep":
        fin = donnees(url)["temporal_coverage"]["end"]
        return fin[:4] + "_T" + str((int(fin[5:7]) + 2) // 3)
    if k == "Sudocuh":
        return donnees(url)["temporal_coverage"]["end"]
    if k == "Loyers OLL":
        return max(
            m[1]
            for r in donnees(url.replace("/api/2/", "/api/1/"))["resources"]
            if (m := re.search(r"Base_OP_(\d{4})_L9740\.zip$", r["url"]))
        )
    if k == "Trafic RN":
        return str(int(donnees(url.rstrip("/") + "/records", select="max(annee) as an", limit=1)["results"][0]["an"]))
    if k == "Population légale":
        rows = donnees("https://geo.api.gouv.fr/departements/974/communes", fields="code,population")
        return signature((r["code"], r["population"]) for r in rows)
    if k == "ABF / Monuments historiques":
        c = MerimeeConnector()
        return signature(
            (
                r["reference"],
                r.get("denomination_de_l_edifice"),
                r.get("nature_de_la_protection"),
                r.get("commune_forme_editoriale"),
            )
            for r in c.fetch_reunion()
            if c.coords(r)
        )
    if k == "Base Adresse Nationale":
        with flux("https://adresse.data.gouv.fr/data/ban/adresses/latest/csv/adresses-974.csv.gz") as r:
            with gzip.open(io.BytesIO(r.read()), "rt") as f:
                return adresses(f)
    if k == "RNIC":
        fichier = next(r["url"] for r in donnees(url)["resources"] if "quotidienne" in r["title"])
        if not fichier.startswith("https://static.data.gouv.fr/"):
            raise ValueError("hébergeur inattendu")
        with flux(fichier) as r:
            ids = {
                row["numero_immatriculation"]
                for row in csv.DictReader(r.iter_lines())
                if row["code_officiel_departement"] == "974"
            }
            return signature((v,) for v in ids)
    if k == "ACV / PVD / ORT":
        with flux(
            "https://grist.numerique.gouv.fr/o/dgaln/api/docs/j4i9oKD3jzFtgEUuM9sXnL/download/csv?tableId=BDD"
        ) as r:
            return signature(
                (row["Code commune"], row["Signée ?"] == "Signée", row["Si signée, date de signature"])
                for row in csv.DictReader(r.iter_lines())
                if row["Code commune"].startswith("974")
            )
    if k == "ZNIEFF":
        zones = []
        for i in (1, 2):
            d = donnees(
                "https://data.geopf.fr/wfs/ows",
                service="WFS",
                version="2.0.0",
                request="GetFeature",
                typeNames=f"patrinat_znieff{i}:znieff{i}",
                outputFormat="application/json",
                srsName="EPSG:4326",
                bbox=",".join(map(str, ILE_BBOX)) + ",EPSG:4326",
            )
            if not d["features"] or len(d["features"]) != int(d["numberMatched"]):
                raise ValueError("couche incomplète")
            for f in d["features"]:
                p = f["properties"]
                if f["geometry"] and p.get("marin") != "T" and p.get("territoire") in (None, "", "REU"):
                    zones.append((p["id_mnhn"], p.get("modif_geo"), p.get("modif_adm")))
        return signature(zones)
    raise ValueError(k)


def comparer(db, k, url, precedent, sonder):
    """Le mail relit la preuve de cette nuit et la base courante, sans appel réseau."""
    try:
        vu = publication(k, url) if sonder else precedent
        if not vu:
            raise ValueError("pas de preuve de la nuit")
        with db.begin_nested():
            app = application(db, k)
        return vu, app, vu > app if k in PERIODES else vu != app
    except Exception as exc:
        logging.getLogger(__name__).warning("Comparaison indisponible pour %s (%s)", k, type(exc).__name__)
        return None, None, None
