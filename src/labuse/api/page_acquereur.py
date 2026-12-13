"""PAGE-ACQUEREUR-1 — routeur d'AGRÉGATION de la « Page acquéreur ».

Mandat : aucun nouveau moteur. Ce routeur ORCHESTRE des briques existantes et RÉELLES :
 - gabarit réglementaire (`gabarit.engine` + `gabarit.builder`) : zone d'implantation, hauteurs,
   reculs/emprise avec référence d'article, géométries, bâti existant ;
 - surface de plancher RÉSIDUELLE du run servi (`parcel_residuel`) ;
 - règles PLU calibrées (portées par les `appliedRules` du gabarit) ;
 - risques servis (`served_cascade_lines`, déjà arbitrés/libellés) ;
 - marché (`build_marche_commune`) ;
 - taxe d'aménagement (`taxe_amenagement`, taux publics DGFiP/DELTA, valeur forfaitaire datée) ;
 - radar procédure PLU (`veille_plu`) ;
 - identité du compte connecté (`comptes.marque` + e-mail), pour le pied de page.

La logique de scénarios / seuils / mise en forme vit dans `labuse.page_acquereur` (pure, testée).
Toute donnée absente est DITE, jamais remplacée par un chiffre inventé.
"""
from __future__ import annotations

import base64
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import page_acquereur as logique
from .. import taxe_amenagement, veille_plu

log = logging.getLogger("labuse.page_acquereur")
router = APIRouter(prefix="/outils/page-acquereur", tags=["page-acquereur"])


def get_db():
    """Branché sur la session de l'app au moment de l'inclusion (même motif que les autres
    routeurs, cf. `api/gabarit.py`)."""
    from .app import get_db as _g
    yield from _g()


# ── gabarit réel (même chemin que l'outil Gabarit, sans la carte) ─────────────────────────
def _gabarit(db: Session, idu: str) -> dict | None:
    """Calcule le gabarit comme l'endpoint `/outils/gabarit/{idu}`, renvoyé en dict. None si la
    parcelle est inconnue. Le `status` ('ok'|'incomplete'|'inconstructible') est conservé."""
    from .gabarit import _bati_existant
    from ..gabarit.builder import (build_gabarit_input, deduire_bati_de_zone,
                                   renseigner_emprise_projet, rescale_zone_contenance,
                                   appliquer_note_a_cheval, appliquer_verdict_constructibilite)
    from ..gabarit.engine import compute_gabarit, INCOMPLETE_MESSAGE
    from ..gabarit.contract import GabaritResult

    build = build_gabarit_input(db, idu)
    if build is None:
        return None
    if build.blocking:
        res = GabaritResult(status="incomplete", message=INCOMPLETE_MESSAGE,
                            validationErrors=build.blocking,
                            batiExistantGeoJSON=_bati_existant(db, idu))
        appliquer_verdict_constructibilite(db, idu, res)
        return res.model_dump()
    res = compute_gabarit(build.input)
    appliquer_verdict_constructibilite(db, idu, res)
    if res.status == "inconstructible":
        res.batiExistantGeoJSON = _bati_existant(db, idu)
        return res.model_dump()
    try:
        rescale_zone_contenance(db, idu, res)
    except Exception:  # pragma: no cover — défensif, comme l'endpoint gabarit
        pass
    appliquer_note_a_cheval(db, idu, res)
    res.batiExistantGeoJSON = _bati_existant(db, idu)
    deduire_bati_de_zone(res)
    renseigner_emprise_projet(res)
    return res.model_dump()


def _bati_metrics(db: Session, idu: str) -> dict:
    """Emprise au sol (m²) et hauteur au faîtage (LiDAR, m) du bâti porté par la parcelle —
    mêmes sources que `gabarit._bati_existant`, agrégées. Valeurs None si non mesurées."""
    emprise = db.execute(text(
        "SELECT COALESCE(SUM(ST_Area(ST_CollectionExtract("
        "  ST_Intersection(s.geom_2975, p.geom_2975), 3))), 0) "
        "FROM spatial_layers s JOIN parcels p ON p.idu = :i "
        "WHERE s.kind = 'batiment' AND ST_Intersects(s.geom_2975, p.geom_2975)"),
        {"i": idu}).scalar()
    hauteur = db.execute(text(
        "SELECT labuse_hauteur_lidar_m(faitage_m) FROM batiment_hauteur_lidar WHERE idu = :i"),
        {"i": idu}).scalar()
    em = round(float(emprise), 1) if emprise else 0.0
    return {"emprise_m2": em if em > 0 else None,
            "hauteur_faitage_m": round(float(hauteur), 1) if hauteur is not None else None}


def _residuel(db: Session, idu: str) -> dict | None:
    """SDP résiduelle du run servi, LUE telle quelle de `parcel_residuel` (le point de vérité
    joint par `verdict_servi`). None si la parcelle n'y est pas."""
    row = db.execute(text(
        "SELECT rr.sdp_residuelle_m2, rr.pct_potentiel, rr.sous_densite, rr.taux_emprise_pct, "
        "       rr.cause, rr.capacite_estimee, rr.surface_terrain_m2 "
        "FROM parcels p JOIN parcel_residuel rr ON rr.parcel_id = p.id WHERE p.idu = :i"),
        {"i": idu}).mappings().first()
    return dict(row) if row else None


def _parcelle(db: Session, idu: str) -> dict | None:
    row = db.execute(text(
        "SELECT p.commune, p.surface_m2, p.contenance_m2 FROM parcels p WHERE p.idu = :i"),
        {"i": idu}).mappings().first()
    if not row:
        return None
    zp = db.execute(text(
        "SELECT zone_lib, zone_fam FROM parcel_zone_plu WHERE idu = :i"), {"i": idu}).mappings().first()
    out = dict(row)
    out["zone_lib"] = zp["zone_lib"] if zp else None
    out["zone_fam"] = zp["zone_fam"] if zp else None
    return out


def _phrase_reculs(regles: list[dict]) -> str:
    """« à 4 m de la rue et 3 m des voisins » à partir des reculs CALIBRÉS (règles affichées)."""
    rue = _regle_de(regles, "Distance à la rue")
    vois = _regle_de(regles, "Distance aux voisins")
    bouts = []
    if rue is not None:
        bouts.append(f"à {logique._m(rue)} m de la rue")
    if vois is not None:
        bouts.append(f"{logique._m(vois)} m des voisins")
    if not bouts:
        return "zone où l'on peut implanter la construction."
    return "de zone d'implantation, " + " et ".join(bouts) + "."


# ── taxe : contexte + calcul par scénario ─────────────────────────────────────────────────
def _taxe_contexte(db: Session, idu: str, insee: str) -> dict:
    cfg = taxe_amenagement.config(idu)
    vf = float(cfg["valeur_forfaitaire_m2"]["hors_idf"])
    taux_dep = cfg["taux"].get("part_departementale_defaut")
    taux = taxe_amenagement.taux_parcelle(db, idu) or taxe_amenagement.taux_communal_public(db, insee)
    taux_com = taux.get("part_communale_pct") if taux else None
    return {"annee": cfg["meta"]["annee"], "source": cfg["meta"]["source"], "url": cfg["meta"]["url"],
            "valeur_forfaitaire_m2": vf, "taux_communal_pct": taux_com,
            "taux_departemental_pct": taux_dep,
            "taux_communal_millesime": (taux or {}).get("millesime"),
            "insee": insee, "idu": idu}


def _taxe_scenario(db: Session, surface_m2: float, *, variante: str,
                   sdp_existante_m2, ctx: dict) -> dict:
    """Taxe d'aménagement d'un scénario, via le moteur EXISTANT (`taxe_amenagement.calculer`).
    Formule LISIBLE dessous (mandat §4). Montant None si le taux communal n'est pas renseigné."""
    taux = taxe_amenagement.taux_parcelle(db, ctx["idu"]) or {}
    res = taxe_amenagement.calculer(
        surface_taxable_m2=float(surface_m2),
        residence_principale=(variante == "maison"),
        surface_existante_m2=float(sdp_existante_m2) if sdp_existante_m2 is not None else 0.0,
        nb_logements=1,
        commune_projet=ctx["insee"],
        idu_projet=ctx["idu"],
        taux_communal_public_pct=ctx["taux_communal_pct"],
        taux_communal_public_source=taux.get("source"),
        taux_communal_public_millesime=ctx.get("taux_communal_millesime"),
        taux_departemental_pct=None,
    )
    tc = res["taux_communal_pct"]
    td = res["taux_departemental_pct"]
    formule = None
    if tc is not None and td is not None:
        total_pct = logique._m(tc + td)
        formule = (f"{logique._m(surface_m2)} m² × {logique._m(ctx['valeur_forfaitaire_m2'])} €/m² "
                   f"(valeur {ctx['annee']}) × {total_pct} % "
                   f"(commune {logique._m(tc)} %, département {logique._m(td)} %)")
    return {"eur": res["total_eur"], "formule": formule,
            "taux_communal_pct": tc, "taux_departemental_pct": td,
            "taux_manquant": res["taux_communal_manquant"],
            "message": res.get("message_taux_communal")}


# ── cartes du haut (maison / terrain) ─────────────────────────────────────────────────────
def _cartes(variante: str, gab: dict, resid: dict | None, marge_hauteur, regles: list[dict]) -> list[dict]:
    zone_impl = gab.get("zoneImplantationM2")
    he = gab.get("hauteurEgoutM")
    hf = gab.get("hauteurReglementaireM")
    niv = logique.niveaux(he)
    cartes: list[dict] = []
    if variante == "maison":
        r = (resid or {}).get("sdp_residuelle_m2")
        pct = (resid or {}).get("pct_potentiel")
        if r is not None:
            sous = ("de surface de plancher encore autorisée."
                    + (f" La maison en utilise {logique._m(pct)} %." if pct is not None else ""))
            cartes.append({"cle": "agrandir", "titre": "Agrandir", "valeur": logique._m(r),
                           "unite": "m²", "sous_titre": sous})
        if marge_hauteur is not None and hf is not None:
            cartes.append({"cle": "monter", "titre": "Monter", "valeur": "+ " + logique._m(marge_hauteur),
                           "unite": "m", "sous_titre": f"de marge sous les {logique._m(hf)} m au faîtage autorisés"
                           + (f", soit {niv}." if niv else ".")})
        if zone_impl:
            cartes.append({"cle": "ou", "titre": "Où construire", "valeur": logique._m(zone_impl),
                           "unite": "m²", "sous_titre": _phrase_reculs(regles)})
    else:  # terrain
        if zone_impl:
            cartes.append({"cle": "ou", "titre": "Où construire", "valeur": logique._m(zone_impl),
                           "unite": "m²", "sous_titre": "de zone constructible, une fois les distances à la rue et aux voisins retirées."})
        if he is not None or hf is not None:
            val = logique._m(he if he is not None else hf)
            sous = "à l'égout du toit" + (f", {logique._m(hf)} m au faîtage" if hf is not None else "")
            sous += f" : {niv}." if niv else "."
            cartes.append({"cle": "monter", "titre": "Jusqu'où monter", "valeur": val, "unite": "m", "sous_titre": sous})
        # 3e carte : pleine terre si calibrée, sinon emprise au sol (depuis les règles calibrées).
        pleine = _regle_de(regles, "Surface à laisser perméable")
        emprise = _regle_de(regles, "Emprise au sol maximale")
        if pleine is not None:
            cartes.append({"cle": "jardin", "titre": "À laisser en jardin", "valeur": logique._m(pleine),
                           "unite": "%", "sous_titre": "du terrain en pleine terre."})
        elif emprise is not None:
            cartes.append({"cle": "emprise", "titre": "Emprise au sol", "valeur": logique._m(emprise),
                           "unite": "%", "sous_titre": "maximum du terrain bâti au sol."})
    return cartes


def _regle_de(regles: list[dict], label: str) -> float | None:
    """La valeur numérique d'une règle calibrée déjà formatée (par label), pour les cartes du haut."""
    import re
    for r in regles:
        if r["label"] == label:
            m = re.search(r"(\d+(?:[.,]\d+)?)", r["valeur"])
            return float(m.group(1).replace(",", ".")) if m else None
    return None


# ── radar PLU (procédure en cours) ────────────────────────────────────────────────────────
def _plu_revision(insee: str) -> dict | None:
    """L'entrée RADAR de la commune si une procédure PLU est ACTIVE (source `veille_plu`,
    SOURCE-only). Renvoie {actif, prescrit_le, procedure} ou None. Aucune inférence."""
    e = veille_plu.entry(insee)
    if not e or not veille_plu.procedure_active(e):
        return None
    label = veille_plu._TYPE_LABEL.get(e.get("procedure"), "procédure d'urbanisme")
    return {"actif": True, "procedure": label, "prescrit_le": e.get("date_acte")}


# ── risques servis → « à vérifier » ───────────────────────────────────────────────────────
# prescriptions/zonage à rattacher aux risques « à vérifier » (EBC, part non constructible d'une zone
# mixte) : hors onglet `risques` mais ce sont de vraies contraintes d'achat. On écarte les lignes
# « Prescription PLU : Aléa … » qui DOUBLONNENT les aléas déjà servis dans l'onglet risques.
_RISQUE_EXTRA_LAYERS = ("prescription_plu", "zonage_plu_gpu")
# contexte sans enjeu d'achat : on ne le remonte pas en « à vérifier » (bruit de fond).
_RISQUE_CONTEXTE = ("bassin_versant",)


def _risques(db: Session, idu: str) -> list[dict]:
    """Lignes de RISQUE servies pour « à vérifier avant d'acheter ». Le signal unique de contrainte
    est le VERDICT `result` (HARD_EXCLUDE = bloquant, SOFT_FLAG = vigilance) — PAS la `severity`
    (« fort/moyen/faible », niveau d'aléa, qui n'est pas un verdict). Les lignes sont déjà arbitrées
    (un seul niveau par aléa, M73) et libellées en clair par `risques_arbitrage`. On N'INCLUT JAMAIS
    le propriétaire : l'onglet `risques` l'exclut par construction (mandat §5)."""
    from .served_cascade import served_cascade_lines, served_group
    try:
        lignes = served_cascade_lines(db, idu)
    except Exception:  # pragma: no cover — parcelle hors run servi
        return []
    garde = ("HARD_EXCLUDE", "SOFT_FLAG")
    out: list[dict] = []
    vus: set = set()
    for l in served_group(lignes, "risques"):
        if l.get("result") not in garde or l["layer_name"] in _RISQUE_CONTEXTE:
            continue
        d = (l.get("detail") or "").strip()
        if not d or d in vus:
            continue
        vus.add(d)
        out.append({"layer_name": l["layer_name"], "detail": d, "source": l.get("source")})
    for l in lignes:
        if l["layer_name"] not in _RISQUE_EXTRA_LAYERS or l.get("result") not in garde:
            continue
        d = (l.get("detail") or "").strip()
        if not d or d in vus or d.startswith("Prescription PLU : Aléa"):
            continue
        vus.add(d)
        out.append({"layer_name": l["layer_name"], "detail": d, "source": l.get("source")})
    return out


# ── voisins, voie, cotes du terrain (pour le dessin « comme la planche ») ───────────────────
def _voisins(db: Session, idu: str, buffer_m: int = 30) -> dict | None:
    """Bâtiments VOISINS (BD TOPO) à moins de 30 m de la parcelle, HORS bâti de la parcelle, avec
    leur hauteur BD TOPO. Sert à poser la construction dans son contexte (vue en volume). Fait
    contextuel : aucun calcul réglementaire n'en dépend."""
    rows = db.execute(text(
        "SELECT ST_AsGeoJSON(ST_Transform(s.geom_2975, 4326)) AS gj, (s.attrs->>'hauteur')::float AS h "
        "FROM spatial_layers s, parcels p "
        "WHERE p.idu = :i AND s.kind = 'batiment' "
        "AND ST_DWithin(s.geom_2975, p.geom_2975, :b) "
        "AND NOT ST_Intersects(s.geom_2975, p.geom_2975) "
        "LIMIT 60"), {"i": idu, "b": buffer_m}).mappings().all()
    feats = []
    for r in rows:
        if not r["gj"]:
            continue
        h = r["h"]
        feats.append({"type": "Feature",
                      "properties": {"hauteur_m": round(float(h), 1) if h is not None else None},
                      "geometry": json.loads(r["gj"])})
    return {"type": "FeatureCollection", "features": feats} if feats else None


def _voie(db: Session, idu: str) -> dict | None:
    """L'axe de la VOIE carrossable la plus proche (BD TOPO), pour dessiner la rue. None si aucune."""
    row = db.execute(text(
        "SELECT ST_AsGeoJSON(ST_Transform(v.geom_2975, 4326)) AS gj, (v.attrs->>'largeur')::float AS largeur "
        "FROM spatial_layers v, parcels p "
        "WHERE p.idu = :i AND v.kind = 'voirie' AND COALESCE(v.subtype,'') NOT IN ('Sentier','Escalier') "
        "AND ST_DWithin(v.geom_2975, p.geom_2975, 18) "
        "ORDER BY ST_Distance(v.geom_2975, p.geom_2975) LIMIT 1"), {"i": idu}).mappings().first()
    if not row or not row["gj"]:
        return None
    return {"geometry": json.loads(row["gj"]), "largeur_m": row["largeur"]}


def _ring_ext(gj: str) -> list | None:
    """Anneau extérieur d'un (Multi)Polygon GeoJSON (le plus grand pour un MultiPolygon)."""
    o = json.loads(gj)
    if o.get("type") == "Polygon":
        return o["coordinates"][0]
    if o.get("type") == "MultiPolygon":
        return max(o["coordinates"], key=lambda p: len(p[0]))[0]
    return None


def _cotes(db: Session, idu: str) -> dict | None:
    """Les deux plus grands CÔTÉS du terrain, cotés à leur longueur RÉELLE (mètres planaires sur la
    géométrie cadastrale, EPSG 2975) — PLUS l'enveloppe englobante. On renvoie, pour chaque côté, sa
    longueur et ses deux extrémités (en lon/lat, pour le dessin) : la 1re = le plus long côté
    (longueur), la 2nde = le plus long côté NON parallèle au premier (largeur)."""
    row = db.execute(text(
        "SELECT ST_AsGeoJSON(ST_Transform(geom_2975, 4326)) g4, ST_AsGeoJSON(geom_2975) g2, "
        "       ST_Area(geom_2975) a FROM parcels WHERE idu = :i"), {"i": idu}).first()
    if not row or not row[0] or not row[1]:
        return None
    # longueurs en 2975 (mètres planaires exacts), dessin en lon/lat — même anneau, même ordre ;
    # surface 2975 pour le garde-fou « plus grand côté² ≥ surface/2 ».
    return logique.cotes_depuis_anneaux(_ring_ext(row[1]), _ring_ext(row[0]),
                                        float(row[2]) if row[2] else None)


def _reglement_url(commune: str, zone: str | None) -> str | None:
    """L'URL du règlement PLU (Géoportail de l'urbanisme), pour le lien « voir le règlement »."""
    try:
        from ..plu.destinations import reglement_meta
        meta = reglement_meta(commune, zone)
        return (meta or {}).get("url")
    except Exception:  # pragma: no cover
        return None


# ── marché (local à la parcelle, pour la page vendeur) ─────────────────────────────────────
_TYPE_LABEL_BIEN = {"maison": "Maisons vendues dans le secteur",
                    "appartement": "Appartements vendus dans le secteur",
                    "terrain": "Terrains vendus dans le secteur"}


def _marche_local(db: Session, idu: str) -> list[dict]:
    """Les prix médians DVF AUTOUR de la parcelle (secteur cadastral = idu[:10]), par type de bien,
    seulement quand l'effectif est suffisant (`dvf_secteur.prix_sections`, gate d'honnêteté). Rien
    si la donnée manque — on n'affiche jamais un prix non fiable."""
    try:
        from ..dvf_secteur import prix_sections
        rows = prix_sections(db, idu[:10])
    except Exception:  # pragma: no cover
        return []
    out = []
    for r in rows:
        if r.get("assez") and r.get("mediane_prix_m2"):
            out.append({"type_bien": r["type_bien"], "label": _TYPE_LABEL_BIEN.get(r["type_bien"], r["type_bien"]),
                        "prix_m2": int(r["mediane_prix_m2"]), "n": r.get("n_ventes") or r.get("n"),
                        "fenetre": r.get("fenetre")})
    return out


def _marche(db: Session, commune: str) -> dict | None:
    from ..faisabilite.marche_commune import build_marche_commune
    try:
        m = build_marche_commune(db, commune)
    except Exception:  # pragma: no cover
        return None
    return m if isinstance(m, dict) else None


# ── identité du compte (pied de page) ─────────────────────────────────────────────────────
def _extraire_tel(texte: str) -> str | None:
    """Un numéro de téléphone lisible dans la marque (coordonnées libres), pour le bouton Appeler."""
    import re
    m = re.search(r"(?:\+?\d[\d .]{7,}\d)", texte or "")
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group(0)).strip()


def _extraire_courriel(texte: str) -> str | None:
    import re
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", texte or "")
    return m.group(0) if m else None


def _compte(request: Request, db: Session) -> dict:
    """Marque (raison sociale / coordonnées / mention) + logo + e-mail du compte CONNECTÉ, pour
    le pied de page. Mode local (pas de session) → bloc vide signalé : la page invite à configurer
    la marque plutôt que d'inventer un nom."""
    from .auth import COOKIE
    tok = request.cookies.get(COOKIE) or ""
    vide = {"configure": False, "raison_sociale": "", "coordonnees": "", "mention": "",
            "email": None, "nom": None, "telephone": None, "courriel": None,
            "has_logo": False, "logo_data_uri": None}
    if not tok.startswith("u."):
        return vide
    try:
        from ..comptes import session_utilisateur
        u = session_utilisateur(db, tok[2:])
        if not u:
            return vide
        row = db.execute(text(
            "SELECT u.email, c.nom, c.logo, c.logo_mime, c.marque FROM utilisateurs u "
            "JOIN comptes c ON c.id = u.compte_id WHERE u.id = :i"),
            {"i": u["utilisateur_id"]}).mappings().first()
        if not row:
            return vide
        m = row["marque"] or {}
        coord = m.get("coordonnees") or ""
        out = {"configure": True,
               "raison_sociale": m.get("raison_sociale") or "",
               "coordonnees": coord,
               "mention": m.get("mention") or "",
               "email": row["email"], "nom": row["nom"],
               "telephone": _extraire_tel(coord), "courriel": _extraire_courriel(coord) or row["email"],
               "has_logo": bool(row["logo"]), "logo_data_uri": None}
        if row["logo"]:
            out["logo_data_uri"] = (f"data:{row['logo_mime']};base64,"
                                    + base64.b64encode(row["logo"]).decode())
        return out
    except Exception:  # pragma: no cover — jamais faire échouer la page sur l'identité
        return vide


def _fond_bbox(db: Session, idu: str) -> list[float] | None:
    """La bbox CARRÉE (EPSG:3857) du « vu du ciel » : extent de la parcelle + marge de contexte.
    POINT UNIQUE partagé par l'image ortho ET la projection du dessin (sinon ils ne s'alignent pas)."""
    row = db.execute(text(
        "SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM "
        "(SELECT ST_Extent(ST_Transform(geom, 3857)) e FROM parcels WHERE idu = :i) q"),
        {"i": idu}).first()
    if not row or row[0] is None:
        return None
    minx, miny, maxx, maxy = (float(v) for v in row)
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    demi = max(maxx - minx, maxy - miny) * 0.7 + 25  # marge de contexte, cadrage carré
    return [cx - demi, cy - demi, cx + demi, cy + demi]


@router.get("/{idu}/fond.jpg", include_in_schema=False)
def page_acquereur_fond(idu: str, db: Session = Depends(get_db)):
    """Photo aérienne IGN (ortho) cadrée sur la parcelle, proxifiée côté serveur (pas de CORS).
    Fond du « vu du ciel ». Toute défaillance → 404 : le front retombe sur un fond neutre."""
    from fastapi.responses import Response
    idu = idu.strip().upper()
    bb = _fond_bbox(db, idu)
    if bb is None:
        raise HTTPException(404, f"Parcelle inconnue : {idu}")   # motif gabarit (jamais de 404 texte libre figé)
    bbox = f"{bb[0]},{bb[1]},{bb[2]},{bb[3]}"
    url = ("https://data.geopf.fr/wms-r/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap"
           "&LAYERS=HR.ORTHOIMAGERY.ORTHOPHOTOS&STYLES=&FORMAT=image/jpeg&CRS=EPSG:3857"
           f"&WIDTH=760&HEIGHT=760&BBOX={bbox}")
    try:
        import requests as _rq  # même client que `ortho_proxy` (gère l'environnement/CA)
        r = _rq.get(url, headers={"User-Agent": "labuse/1.0"}, timeout=12)
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/") or len(r.content) < 500:
            raise ValueError("ortho indisponible")
        return Response(content=r.content, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400"})
    except Exception:
        raise HTTPException(404, "Ortho indisponible")


@router.get("/{idu}", include_in_schema=False)
def page_acquereur(idu: str, request: Request, db: Session = Depends(get_db)) -> dict:
    """Agrège tout ce dont la « Page acquéreur » a besoin, pour UNE parcelle."""
    idu = idu.strip().upper()
    par = _parcelle(db, idu)
    if par is None:
        raise HTTPException(404, f"Parcelle inconnue : {idu}")
    insee = idu[:5]
    gab = _gabarit(db, idu) or {"status": "incomplete", "message": "Gabarit indisponible"}
    resid = _residuel(db, idu)
    bati = _bati_metrics(db, idu)

    # SDP résiduelle « sûre » : seulement si le run la donne SANS cause d'incertitude.
    resid_sure = None
    resid_note = None
    if resid is not None:
        if resid.get("cause") is None and resid.get("sdp_residuelle_m2") is not None:
            resid_sure = resid["sdp_residuelle_m2"]
        else:
            resid_note = "Capacité à vérifier : le calcul du run servi porte une réserve sur cette parcelle."

    bati_present = bool(bati["emprise_m2"])
    var = logique.variante(sous_densite=(resid or {}).get("sous_densite"),
                           bati_present=bati_present,
                           pct_potentiel=(resid or {}).get("pct_potentiel"))

    # marge de hauteur (surélévation) = hauteur AUTORISÉE AU FAÎTAGE − hauteur actuelle au faîtage
    # (comparaison faîtage ↔ faîtage : le bâti LiDAR n'est mesuré qu'au faîtage, jamais à l'égout).
    hf = gab.get("hauteurReglementaireM")
    marge = None
    if hf is not None and bati["hauteur_faitage_m"] is not None:
        marge = round(max(0.0, float(hf) - bati["hauteur_faitage_m"]), 1)

    sdp_existante, sdp_max = logique.sdp_existante_et_max(resid_sure, (resid or {}).get("pct_potentiel"))

    # règles PLU CALIBRÉES (lues de regles_zone : hauteur, reculs, emprise, pleine terre,
    # stationnement, logements sociaux — valeur sous clé propre à chaque rubrique).
    try:
        from ..plu.destinations import regles_zone
        reg = regles_zone(par["commune"], par.get("zone_lib") or "") or {}
    except Exception:  # pragma: no cover
        reg = {}
    regles = logique.regles_depuis_calibrage(reg)

    cartes = _cartes(var, gab, resid, marge, regles)

    # scénarios (maison seulement) + taxe par scénario.
    ctx = _taxe_contexte(db, idu, insee)
    scenarios: list[dict] = []
    note_sol = None
    if var == "maison" and resid_sure is not None:
        res_sc = logique.scenarios_maison(
            residuelle_m2=resid_sure, emprise_bati_m2=bati["emprise_m2"],
            zone_implantation_m2=gab.get("zoneImplantationM2"), marge_hauteur_m=marge,
            sdp_existante_m2=sdp_existante)
        note_sol = res_sc["note_sol"]
        for s in res_sc["scenarios"]:
            if s["visible"]:
                s["taxe"] = _taxe_scenario(db, s["surface_m2"], variante=var,
                                           sdp_existante_m2=sdp_existante, ctx=ctx)
            scenarios.append(s)

    revision = _plu_revision(insee)
    av = logique.a_verifier(
        risques_raw=_risques(db, idu), plu_en_revision=bool(revision),
        plu_procedure=(revision or {}).get("procedure"), plu_prescrit_le=(revision or {}).get("prescrit_le"),
        surface_cadastre_m2=par.get("contenance_m2"), surface_mesuree_m2=par.get("surface_m2"))

    # Absence de dessin : (a) zone agricole/naturelle (A/N) → en principe non constructible ;
    # (b) zone non calibrée (aucune règle chiffrée dans LABUSE) ; (c) zone calibrée mais plan non
    # calculable sur CETTE parcelle. Jamais de page vide : on sert zone, risques, marché, règlement.
    # La phrase NE PROMET QUE ce qui est réellement affiché dessous.
    gabarit_ok = gab.get("status") == "ok"
    marche_local = _marche_local(db, idu)
    reglement_url = _reglement_url(par["commune"], par.get("zone_lib"))
    zf = par.get("zone_fam")
    dispo = ["les risques"]
    if marche_local:
        dispo.append("le marché autour")
    if reglement_url:
        dispo.append("le lien vers le règlement")
    suite = " Voici ce que l'on sait tout de même : " + ", ".join(dispo) + "." if (not gabarit_ok or not regles) else ""
    avert_zone = None
    if not regles and zf in ("A", "N"):
        nat = "agricole" if zf == "A" else "naturelle"
        avert_zone = (f"D'après le plan local d'urbanisme, ce terrain est en zone {nat} : "
                      "en principe non constructible." + suite)
    elif not regles:
        avert_zone = ("Les règles chiffrées de cette zone ne sont pas encore dans LABUSE." + suite)
    elif gab.get("status") == "inconstructible" and gab.get("message"):
        # MOTIF-INCONSTRUCTIBLE-1 — le gabarit a CONCLU (verdict de constructibilité unique, celui de
        # la fiche) : on dit POURQUOI il n'y a pas de plan, au lieu de « n'a pas pu être dessiné »
        # qui laisse croire à une panne (CH0041 : zone rouge du PPR sur 100 % de la parcelle).
        motif = str(gab["message"]).strip().rstrip(".")
        avert_zone = (f"Pas de plan d'implantation : {motif[:1].lower() + motif[1:]}. "
                      "Les règles du PLU restent affichées ci-dessous." + suite)
    elif not gabarit_ok:
        avert_zone = ("Le plan d'implantation n'a pas pu être dessiné sur cette parcelle ; "
                      "les règles du PLU restent affichées ci-dessous." + suite)

    return {
        "idu": idu, "commune": par["commune"], "insee": insee,
        "zone_lib": par.get("zone_lib"), "zone_fam": par.get("zone_fam"),
        "variante": var,
        "surface_cadastre_m2": par.get("contenance_m2"),
        "surface_mesuree_m2": round(float(par["surface_m2"]), 0) if par.get("surface_m2") else None,
        "sdp_residuelle_m2": resid_sure,
        "sdp_note": resid_note,
        "pct_potentiel": (resid or {}).get("pct_potentiel"),
        "sdp_existante_m2": sdp_existante,
        "sous_densite": (resid or {}).get("sous_densite"),
        "gabarit": {
            "status": gab.get("status"),
            "zoneImplantationM2": gab.get("zoneImplantationM2"),
            "hauteurReglementaireM": gab.get("hauteurReglementaireM"),
            "hauteurEgoutM": gab.get("hauteurEgoutM"),
            "contourGeoJSON": gab.get("contourGeoJSON"),
            "zoneImplantationGeoJSON": gab.get("zoneImplantationGeoJSON"),
            "retraitsGeoJSON": gab.get("retraitsGeoJSON"),
            "exclusionsGeoJSON": gab.get("exclusionsGeoJSON"),
            "batiExistantGeoJSON": gab.get("batiExistantGeoJSON"),
            "voisinsGeoJSON": _voisins(db, idu),
            "voie": _voie(db, idu),
            "cotes": _cotes(db, idu),
            "fondBbox3857": _fond_bbox(db, idu),
        },
        "bati": bati,
        "marge_hauteur_m": marge,
        "niveaux": logique.niveaux(gab.get("hauteurEgoutM")),
        "cartes": cartes,
        "scenarios": scenarios,
        "note_sol": note_sol,
        "regles_plu": regles,
        "a_verifier": av,
        # terrain : renvoi SANS chiffre vers l'étude de faisabilité (décision Vic §8).
        "etude_teaser": (var == "terrain"),
        "reglement_url": reglement_url,
        "marche_local": marche_local,
        "taxe_meta": {k: ctx[k] for k in ("annee", "source", "url", "valeur_forfaitaire_m2",
                                          "taux_communal_pct", "taux_departemental_pct",
                                          "taux_communal_millesime")},
        "plu_revision": revision,
        "marche": _marche(db, par["commune"]),
        "compte": _compte(request, db),
        "avert_zone_non_calibree": avert_zone,
    }
