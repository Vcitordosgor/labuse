"""Occupation bâtie d'une parcelle — correctif R1 « déjà bâti » (audit 2026-06).

LA BUSE classait comme « opportunités » des parcelles déjà construites (cas vitrine :
BP0571, une résidence entière présentée avec un CA indicatif de 23,5 M€). Ce module
fournit la SOURCE UNIQUE DE VÉRITÉ pour lire l'occupation bâtie d'une parcelle :

- données : couche `spatial_layers.kind='batiment'` (BD TOPO IGN, paginée — la source
  bâtiment open data la plus complète ; OSM sous-cartographie La Réunion) ;
- mesures par parcelle : ratio bâti (surface intersectée / surface parcelle), nombre de
  bâtiments, surface du plus grand bâtiment ;
- classification GRADUÉE (mission R1, phase 9 « ne pas sur-corriger ») :

    vacant                < 5 %        aucun bâti significatif détecté
    peu_bati              5–15 %       présence de bâti à vérifier (PAS de déclassement)
    partiellement_bati    15–30 %      à creuser — occupation à vérifier
    deja_bati_probable    30–50 %      faux positif probable (déclassement fort)
    deja_bati             ≥ 50 %       faux positif probable
    ensemble_bati         ≥3 bâtiments OU un grand bâtiment (≥400 m²), dès 15 % de
                          couverture → faux positif probable (résidences/équipements
                          dont le ratio reste sous 30 % à cause des espaces communs —
                          c'est exactement le cas BP0571)

L'information n'est JAMAIS supprimée : le motif est affiché (« déjà bâtie probable :
X % de la surface intersecte N bâtiments »), le score brut reste visible, et une
parcelle GRANDE et PEU bâtie est signalée « restructuration potentielle » au lieu
d'être jetée. Cœur pur + une requête batch ; aucune modification du scoring.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

# ── Seuils (mission R1 §3) — M129 P1.4 : SORTIS DU DUR (config/seuils_geometrie.yaml,
# section `bati`, valeurs héritées à l'identique ; repli sur les défauts historiques si la
# config est absente — base de test nue). Un critère, un endroit : classify() reste le juge.
def _seuils_cfg() -> dict:
    try:
        from . import config as _cfg
        return _cfg.seuils_geometrie().get("bati", {})
    except Exception:  # noqa: BLE001 — config absente → défauts historiques
        return {}


_S = _seuils_cfg()
RATIO_INFO = float(_S.get("ratio_info", 0.05))            # en deçà : vacant
RATIO_LEGER = float(_S.get("ratio_leger", 0.15))          # 5-15 % : information
RATIO_SIGNIFICATIF = float(_S.get("ratio_significatif", 0.30))   # 15-30 % : à creuser
RATIO_DEJA_BATI = float(_S.get("ratio_deja_bati", 0.50))  # ≥ 50 % : déjà bâtie
ENSEMBLE_MIN_BATIMENTS = int(_S.get("ensemble_min_batiments", 3))
GRAND_BATIMENT_M2 = float(_S.get("grand_batiment_m2", 400.0))
ENSEMBLE_MIN_RATIO = float(_S.get("ensemble_min_ratio", 0.15))
RESTRUCTURATION_MIN_M2 = float(_S.get("restructuration_min_m2", 5000.0))

SOURCE = "BD TOPO IGN (bâtiments)"
CONFIANCE = "haute"          # IGN cartographie l'exhaustif ; OSM resterait « moyenne »


def classify(ratio: float | None, count: int, max_m2: float, surface_m2: float | None) -> dict:
    """Classification graduée → {code, label, declasse, motif}.

    `declasse` : None | "a_creuser" | "faux_positif" — consommé par apply_declassement.
    `label`/`motif` : wording prudent affiché tel quel (fiche, exports, carte)."""
    r = ratio or 0.0
    pct = round(100 * r)
    if r >= RATIO_DEJA_BATI:
        return {"code": "deja_bati", "declasse": "faux_positif",
                "label": "Parcelle déjà bâtie",
                "motif": f"déjà bâtie : {count} bâtiment(s) couvrant {pct} % de la parcelle (BD TOPO)"}
    if r >= RATIO_SIGNIFICATIF:
        return {"code": "deja_bati_probable", "declasse": "faux_positif",
                "label": "Parcelle déjà bâtie probable",
                "motif": f"déjà bâtie probable : {pct} % de la surface intersecte {count} bâtiment(s) (BD TOPO)"}
    if r >= ENSEMBLE_MIN_RATIO and (count >= ENSEMBLE_MIN_BATIMENTS or max_m2 >= GRAND_BATIMENT_M2):
        what = (f"{count} bâtiments" if count >= ENSEMBLE_MIN_BATIMENTS
                else f"un grand bâtiment de {max_m2:.0f} m²")
        return {"code": "ensemble_bati", "declasse": "faux_positif",
                "label": "Ensemble bâti détecté (résidence / équipement)",
                "motif": f"ensemble bâti : {what} couvrant {pct} % de la parcelle (BD TOPO)"}
    if r >= RATIO_LEGER:
        return {"code": "partiellement_bati", "declasse": "a_creuser",
                "label": "Parcelle partiellement bâtie",
                "motif": f"bâti significatif : {pct} % de la surface intersecte des bâtiments (BD TOPO) — occupation à vérifier"}
    if r >= RATIO_INFO:
        restruct = bool(surface_m2 and surface_m2 >= RESTRUCTURATION_MIN_M2)
        return {"code": "peu_bati", "declasse": None,
                "label": ("Peu bâtie — restructuration potentielle (grande parcelle)"
                          if restruct else "Présence de bâti à vérifier"),
                "motif": None}
    return {"code": "vacant", "declasse": None,
            "label": "Aucun bâti significatif détecté", "motif": None}


def layer_available(session: Session) -> bool:
    return bool(session.execute(
        text("SELECT EXISTS(SELECT 1 FROM spatial_layers WHERE kind='batiment')")).scalar())


def stats_batch(session: Session, parcel_ids: list[int]) -> dict[int, dict]:
    """Ratio/nb/plus grand bâtiment par parcelle, EN BATCH (requête indexée geom_2975).

    Le ratio est borné à 1.0 (des bâtiments BD TOPO voisins peuvent se chevaucher en
    limite). Renvoie {} pour chaque parcelle sans bâti intersecté."""
    if not parcel_ids:
        return {}
    out: dict[int, dict] = {pid: {"bati_ratio": 0.0, "bati_count": 0, "bati_max_m2": 0.0}
                            for pid in parcel_ids}
    # ORACLE-FIX-1 (Lot D) — DÉDOUBLONNAGE du bâti. Constat ORACLE-1 (S05 : 63 bâtiments servis vs
    # 33 RNB/BD TOPO) : la couche `batiment` porte plusieurs ingestions superposées non purgées (S05 =
    # 3 ingestion_run_id × 21 géométries identiques = 63 lignes). Le `COUNT(*)` comptait les doublons,
    # et le `SUM(ST_Area)` les additionnait (ratio gonflé, clampé à 1.0 → faux `déjà_bâti`). On compte
    # désormais les GÉOMÉTRIES DISTINCTES (un bâtiment = une empreinte, quelle que soit l'ingestion) et
    # on UNIT les empreintes avant de mesurer le ratio — même principe que `emprise_bati_bdtopo_m2`, qui
    # ne double-comptait déjà plus. `nb`/`ratio` alimentent le SCORE (declassement.classify →
    # ensemble_bati si nb≥3 ET ratio≥15 %) : le run matérialisera les nouvelles valeurs. Dédup = géom
    # identique (les ré-ingestions sont byte-identiques, cf. S05 63=3×21) ; ≠ réconciliation BD TOPO↔RNB.
    rows = session.execute(text(
        """
        SELECT p.id,
               LEAST(1.0, ST_Area(ST_Union(ST_Intersection(b.geom_2975, p.geom_2975)))
                          / NULLIF(ST_Area(p.geom_2975), 0)) AS ratio,
               COUNT(DISTINCT b.geom_2975)
                     FILTER (WHERE ST_Area(ST_Intersection(b.geom_2975, p.geom_2975)) >= 10) AS nb,
               MAX(ST_Area(ST_Intersection(b.geom_2975, p.geom_2975))) AS max_m2
        FROM parcels p
        JOIN spatial_layers b ON b.kind = 'batiment' AND ST_Intersects(b.geom_2975, p.geom_2975)
        WHERE p.id = ANY(:ids)
        GROUP BY p.id
        """), {"ids": list(parcel_ids)}).all()
    for pid, ratio, nb, max_m2 in rows:
        out[pid] = {"bati_ratio": float(ratio or 0.0), "bati_count": int(nb or 0),
                    "bati_max_m2": float(max_m2 or 0.0)}
    return out


def emprise_bati_bdtopo_m2(session: Session, parcel_id: int) -> float:
    """COHERENCE-FIX-2 (lot A) — PRODUCTEUR UNIQUE de l'EMPRISE BÂTIE SERVIE au client.

    Empreinte vecteur BD TOPO CLIPPÉE à la parcelle : ST_Union AVANT ST_Area (les empreintes
    mitoyennes / faces qui se recouvrent sont fusionnées avant mesure → plus de double-compte,
    et le résultat est borné par la parcelle). CoSIA n'est JAMAIS fondu ici : il est servi À
    PART (« bâti révélé », le_bien_block). C'est la définition de la donnée `emprise_batie_m2`.

    ≠ `p_model_bati.emprise_bati_m2` (= MAX(BD TOPO, CoSIA), ENTRÉE SCORING `emprise_bati_scoring_m2`,
    cf. scoring/p_model/sql.py) et ≠ `stats_batch().bati_ratio` (ratio au sol, usage scoring/résiduel).
    Ces deux-là ne sont jamais l'emprise bâtie CLIENT. (NB : depuis ORACLE-FIX-1 `stats_batch` UNIT lui
    aussi les empreintes avant de mesurer — plus de double-compte ; le commentaire « SUM » était périmé.)"""
    v = session.execute(text(
        "SELECT COALESCE(ST_Area(ST_Union(ST_Intersection(b.geom_2975, p.geom_2975))), 0) "
        "FROM spatial_layers b JOIN parcels p ON p.id = :pid "
        "WHERE b.kind = 'batiment' AND ST_Intersects(b.geom_2975, p.geom_2975)"),
        {"pid": parcel_id}).scalar()
    return float(v or 0.0)


#: CORRECTION-3 LOT 1 — emprise BD TOPO (union, MÊME règle que `emprise_bati_bdtopo_m2`) PRÉCALCULÉE pour
#: les parcelles de la Prospection solaire (431 663) : sert le tri « toiture » sans recalcul géométrique
#: à la volée. Construite par `ensure_parcel_emprise_bdtopo` (écriture : à autoriser).
EMPRISE_TABLE = "parcel_emprise_bdtopo"
_EMPRISE_DDL = f"""CREATE TABLE IF NOT EXISTS {EMPRISE_TABLE} (
    idu VARCHAR(14) PRIMARY KEY, emprise_m2 DOUBLE PRECISION NOT NULL,
    built_at timestamptz NOT NULL DEFAULT now())"""
_EMPRISE_FILL = f"""
INSERT INTO {EMPRISE_TABLE} (idu, emprise_m2)
SELECT p.idu, COALESCE((SELECT ST_Area(ST_Union(ST_Intersection(b.geom_2975, p.geom_2975)))
                        FROM spatial_layers b
                        WHERE b.kind = 'batiment' AND ST_Intersects(b.geom_2975, p.geom_2975)), 0)
FROM parcels p WHERE p.idu IN (SELECT idu FROM parcel_solar)
ON CONFLICT (idu) DO UPDATE SET emprise_m2 = EXCLUDED.emprise_m2, built_at = now()
"""


def ensure_parcel_emprise_bdtopo(session: Session) -> int:
    """Construit/rafraîchit la table d'emprise BD TOPO (union) des parcelles solaires. ÉCRIT en base."""
    session.execute(text(_EMPRISE_DDL))
    session.execute(text(_EMPRISE_FILL))
    return int(session.execute(text(f"SELECT count(*) FROM {EMPRISE_TABLE}")).scalar() or 0)


def emprise_table_disponible(session: Session) -> bool:
    return bool(session.execute(text(
        f"SELECT to_regclass('{EMPRISE_TABLE}') IS NOT NULL AND EXISTS (SELECT 1 FROM {EMPRISE_TABLE})"
        if session.execute(text(f"SELECT to_regclass('{EMPRISE_TABLE}') IS NOT NULL")).scalar()
        else "SELECT false")).scalar())


def emprise_bati_bdtopo_batch(session: Session, idus: list[str]) -> dict[str, float]:
    """{idu → emprise BD TOPO (union)} — MÊME règle que `emprise_bati_bdtopo_m2`, en une requête."""
    if not idus:
        return {}
    rows = session.execute(text(
        "SELECT p.idu, COALESCE(ST_Area(ST_Union(ST_Intersection(b.geom_2975, p.geom_2975))), 0) "
        "FROM parcels p LEFT JOIN spatial_layers b ON b.kind = 'batiment' "
        "AND ST_Intersects(b.geom_2975, p.geom_2975) WHERE p.idu = ANY(:i) GROUP BY p.idu"),
        {"i": list(idus)}).all()
    return {r[0]: float(r[1] or 0.0) for r in rows}


def fiche_block(session: Session, parcel_id: int, surface_m2: float | None) -> dict:
    """Bloc « Occupation actuelle / bâti détecté » de la fiche (et des exports).

    Toujours présent : si la couche bâtiments n'est pas ingérée, on le DIT
    (« non vérifiée ») au lieu d'afficher un faux « vacant »."""
    if not layer_available(session):
        return {"disponible": False, "source": SOURCE, "confiance": "indisponible",
                "label": "Couche bâtiments non ingérée — occupation non vérifiée",
                "code": "inconnu", "ratio_pct": None, "nb_batiments": None,
                "plus_grand_m2": None}
    st = stats_batch(session, [parcel_id]).get(parcel_id, {})
    ratio = st.get("bati_ratio", 0.0)
    count = st.get("bati_count", 0)
    max_m2 = st.get("bati_max_m2", 0.0)
    cls = classify(ratio, count, max_m2, surface_m2)
    return {"disponible": True, "source": SOURCE, "confiance": CONFIANCE,
            "code": cls["code"], "label": cls["label"],
            "ratio_pct": round(100 * ratio), "nb_batiments": count,
            "plus_grand_m2": round(max_m2) if max_m2 else 0}


# DONNEES-2 — les 15 classes CoSIA (IGN 20 cm) regroupées en 3 parts pour la fiche §2 Terrain.
# Imperméabilisé = surfaces qui SCELLENT le sol (bâti, revêtement imperméable, piscine, serre) ;
# végétalisé/boisé = végétation vivante (feuillu/conifère boisés + broussaille/pelouse/culture/vigne) ;
# sol nu = terre nue. Hors des 3 (ni imperméable, ni végétal, ni terre) : « Zone perméable » (minéral
# perméable), « Surface eau », « Neige » — les trois parts ne somment donc pas 100 % (résidu dit honnête).
_COSIA_IMPERMEABLE = frozenset({"Bâtiment", "Zone imperméable", "Piscine", "Serre"})
_COSIA_VEGETAL = frozenset({"Feuillu", "Conifère", "Broussaille", "Pelouse", "Culture", "Vigne"})
_COSIA_SOL_NU = frozenset({"Sol nu", "Terre labourée"})


def _cosia_couverture(session: Session, idu: str, surface: float | None) -> dict | None:
    """DONNEES-2 — couverture du sol CoSIA agrégée par parcelle : part imperméabilisée / végétalisée-
    boisée / sol nu = Σ(surface de classe CoSIA) / max(surface cadastrale, Σ CoSIA — cf. ORF-05 dans
    le corps : le raster peut déborder le dessin). COMPLÈTE OCS GE (donnée
    d'îlot, part artificialisée) sans la recouper : CoSIA mesure la parcelle elle-même à 20 cm, et
    « imperméabilisé » n'est pas « artificialisé ». Table absente ou parcelle hors couverture → None."""
    if not surface or surface <= 0:
        return None
    try:
        if not session.execute(text("SELECT to_regclass('parcel_cosia_couverture')")).scalar():
            return None
        rows = session.execute(text(
            "SELECT classe, m2 FROM parcel_cosia_couverture WHERE idu = :i"), {"i": idu}).mappings().all()
    except Exception:  # noqa: BLE001 — CoSIA ne casse jamais le tiroir « Le bien »
        session.rollback()
        return None
    if not rows:
        return None
    imper = veg = nu = 0.0
    total_cosia = 0.0
    for r in rows:
        c, m2 = r["classe"], float(r["m2"] or 0.0)
        total_cosia += m2
        if c in _COSIA_IMPERMEABLE:
            imper += m2
        elif c in _COSIA_VEGETAL:
            veg += m2
        elif c in _COSIA_SOL_NU:
            nu += m2
    # ORF-05 (FIX-ORFEVRE-1) — le raster CoSIA (20 cm) DÉBORDE le dessin cadastral (bordures,
    # sur-détection) : Σ m² CoSIA > surface sur 2,6 % du parc → « Part imperméabilisée : 199,3 % »
    # servie au client (une part > 100 % est une impossibilité logique). Le dénominateur devient
    # max(surface cadastrale, Σ classes CoSIA) : les parts redeviennent des PARTS (≤ 100, somme ≤ 100),
    # et le débordement est DIT (`mesure_saturee` + source annotée), jamais masqué en silence.
    # La table n'est PAS réécrite (borne au service, doctrine FIX-1 « borner à la lecture »).
    denom = max(surface, total_cosia)
    saturee = total_cosia > surface
    src = "CoSIA (IGN, détection par IA, 20 cm)"
    if saturee:
        src += " — mesure CoSIA > surface cadastrale : parts rapportées à la mesure (saturé)"
    return {
        "part_impermeabilisee_pct": round(100.0 * imper / denom, 1),
        "part_vegetalisee_boisee_pct": round(100.0 * veg / denom, 1),
        "part_sol_nu_pct": round(100.0 * nu / denom, 1),
        "mesure_saturee": saturee,
        "source": src,
        "maille": "parcelle", "millesime": COSIA_MILLESIME,   # FICHE-20-FIX-1 C13
    }


#: FICHE-20-FIX-1 C13 — millésime CoSIA servi avec la mesure (même source que l'ingestion).
COSIA_MILLESIME = "2025"


def le_bien_block(session: Session, idu: str) -> dict | None:
    """FICHE-1 lot 1 — bloc « Le bien » : le bâtiment EXISTANT de la parcelle, une fois pour la
    fiche (le tiroir consomme ce producteur unique, aucun calcul au front).

    Sert : emprise bâtie au sol (BD TOPO au sol + CoSIA — l'emprise détectée l'emporte), nombre
    de bâtiments (BD TOPO), hauteur du bâti (potentiel._hauteur_bati_m), surface au sol libre
    restante (surface parcelle − emprise), et la nature/pente du toit (LiDAR HD, cache seul).

    Trois états, jamais confondus : servie · « non déterminée » (la couche ne dit pas) · « non
    calculée » (chaîne en échec). Renvoie None si RIEN n'est évaluable (couche bâtiments non
    ingérée) → le front OMET le tiroir (jamais un bloc creux)."""
    head = session.execute(text(
        "SELECT id, round(surface_m2) AS surface_m2, contenance_m2 FROM parcels WHERE idu = :i"),
        {"i": idu}).mappings().first()
    if head is None:
        return None
    # Couche bâtiments absente → on ne peut RIEN affirmer sur le bâti : tiroir omis (pas un faux « nu »).
    if not layer_available(session):
        return None
    pid = head["id"]
    # FICHE-ORFEVRERIE-1 (Lot A, pts 1 & 2) — LA surface du terrain, c'est la CONTENANCE cadastrale
    # (acte, CONTENANCE-1), jamais l'aire du dessin (ST_Area). « Surface au sol libre » = contenance −
    # emprise bâtie (1 024 − 151 = 873, plus 1 026 − 151 = 875) ; « surface parcelle » servie = contenance.
    # CoSIA et la classification d'occupation rapportent leurs parts à la MÊME surface (contenance),
    # comme le dit déjà le docstring de `_cosia_couverture`.
    from .surface import surface_terrain
    _st = surface_terrain(head["surface_m2"], head.get("contenance_m2"))
    surface = float(_st.valeur) if _st.valeur is not None else None
    bloc = fiche_block(session, pid, surface)
    nb = bloc.get("nb_batiments")
    # Emprise au sol du bâti = empreinte VECTEUR BD TOPO (SUM des intersections) — cohérente avec
    # le nombre de bâtiments. CoSIA (raster) sur-détecte à la maille parcelle (surfaces
    # imperméables non bâties) : on ne l'utilise PAS comme emprise, on le SERT à part comme
    # « détecté, non cartographié » quand BD TOPO ne voit rien mais que CoSIA en signale (le
    # front le dit honnêtement, jamais mélangé à l'emprise).
    # RECETTE-5 (V21) — GARDE contre l'emprise impossible (ex. 302 m² sur une parcelle de 273 m²).
    # La cause n'était PAS un débord sur la voisine : c'était le SUM des intersections qui DOUBLE-COMPTE
    # la zone où deux polygones bâtiment de la BD TOPO se CHEVAUCHENT (mur mitoyen, bâtiment scindé en
    # plusieurs faces qui se recouvrent). Mesuré sur 97418000AD0191 : SUM = 301,7 m² alors que l'UNION
    # réelle des empreintes = 150,8 m² (chevauchement de 150,8 m²), bien dans les 272,7 m² de la parcelle.
    # ST_Union fusionne les empreintes AVANT de mesurer l'aire : plus de double-compte, et le résultat est
    # naturellement borné par la géométrie de la parcelle (une intersection ne sort jamais de la parcelle).
    emprise = emprise_bati_bdtopo_m2(session, pid)   # producteur unique (COHERENCE-FIX-2 lot A)
    emprise_m2 = round(emprise) if emprise > 0 else 0
    emprise_cosia = session.execute(text(
        "SELECT emprise_cosia_m2 FROM parcel_bati_revele WHERE idu = :i"), {"i": idu}).scalar()
    # CoSIA « détecté non cartographié » : seulement s'il dépasse nettement BD TOPO (≥ 50 m² de plus).
    cosia_m2 = round(float(emprise_cosia)) if emprise_cosia and float(emprise_cosia) > emprise + 50 else None
    from .faisabilite.potentiel import _hauteur_bati_m
    hauteur = _hauteur_bati_m(session, pid)
    # FIX-FINAL-1 (NU-A-010) — « surface libre » = contenance − emprise IMPERMÉABILISÉE réelle, soit le
    # max(BD TOPO, CoSIA détecté). Avant, on ne retirait QUE l'emprise BD TOPO ; une parcelle que CoSIA
    # voit couverte mais que BD TOPO ignore (AM0893 : CoSIA 143 m², BD TOPO ~0) affichait « 465 m² libres
    # (100 %) » sous 30 % d'imperméabilisation. `cosia_m2` (gardé ≥ 50 m² au-delà de BD TOPO) fait foi
    # quand il existe — même valeur que le bloc `cosia_couverture` servi à côté.
    emprise_impermeable = cosia_m2 if cosia_m2 else emprise
    # NU-3-J#5 (NU-A-010) — la part en PPR zone ROUGE (interdiction, légalement INCONSTRUCTIBLE,
    # C. env. L562-1) n'est pas « libre » : on la retranche comme l'emprise imperméabilisée. Avant,
    # 97402000AO0010 (100 % rouge, emprise 0) affichait « 696 563 m² libres (100 %) » — le mot « libre »
    # disait « disponible » sur une emprise interdite. Union des zones interdites (pas de double-compte) ;
    # requête gardée (jamais une 500 : échec → 0 retranché, comportement historique).
    interdit_m2 = 0.0
    try:
        from .ppr import interdit_sql
        interdit_m2 = float(session.execute(text(
            "SELECT COALESCE(ST_Area(ST_Union(ST_Intersection(p.geom_2975, sl.geom_2975))), 0) "
            "FROM parcels p JOIN spatial_layers sl ON sl.kind = 'ppr' AND "
            + interdit_sql("sl") + " AND ST_Intersects(p.geom_2975, sl.geom_2975) "
            "WHERE p.id = :pid"), {"pid": pid}).scalar() or 0.0)
    except Exception:  # noqa: BLE001 — la part PPR est un bonus de prudence, jamais un échec de fiche
        interdit_m2 = 0.0
    surface_libre = (max(0, round(surface - emprise_impermeable - interdit_m2))
                     if surface is not None else None)
    from . import solaire_toiture
    toit = solaire_toiture.toiture_depuis_cache(session, idu)
    # RECETTE-9 T9 — POINT UNIQUE de la hauteur : quand le LiDAR HD a été mesuré sur cette parcelle,
    # la hauteur passe d'`estimé` (BD TOPO déclaré) à `sourcé` (faîtage ET égout MESURÉS). Sinon repli
    # BD TOPO. L'égout (bord de toit) — que BD TOPO ne donne pas — est servi à part (décide la surélévation).
    from .faisabilite.hauteur_lidar import hauteur_lidar_servie, discordance_hauteur
    lid = hauteur_lidar_servie(session, idu)
    _disc = discordance_hauteur(lid)   # DONNEES-FIX-1 lot A — règle unique du badge (égout ↔ BD TOPO)
    hauteur_bati = (lid["faitage_m"] if lid else (round(float(hauteur), 1) if hauteur is not None else None))
    # REPARATIONS-1 lot 4 — L'IDENTITÉ des bâtiments : le RNB ID de chaque bâtiment de la
    # parcelle (RNB actifs dont l'emprise recoupe la parcelle, du plus grand recouvrement au
    # plus petit), avec le lien officiel. Table absente (base sans RNB) → liste vide, jamais
    # un tiroir cassé. C'est la pièce qui relie BD TOPO, LiDAR et RNB au MÊME bâtiment.
    rnb: list[dict] = []
    try:
        if session.execute(text("SELECT to_regclass('rnb_batiments')")).scalar():
            rnb = [{"rnb_id": r["rnb_id"], "statut": r["statut"],
                    "lien": f"https://rnb.beta.gouv.fr/batiments/{r['rnb_id']}"}
                   for r in session.execute(text(
                       "SELECT r.rnb_id, r.statut FROM rnb_batiments r "
                       "JOIN parcels p ON p.id = :pid "
                       "WHERE r.is_active AND r.shape_2975 && p.geom_2975 "
                       "  AND ST_Intersects(r.shape_2975, p.geom_2975) "
                       "ORDER BY ST_Area(ST_Intersection(r.shape_2975, p.geom_2975)) DESC "
                       "LIMIT 12"), {"pid": pid}).mappings()]
    except Exception:  # noqa: BLE001 — le RNB ne casse jamais le tiroir « Le bien »
        session.rollback()
        rnb = []
    # SOURCES-2 lot 3 — BAN PLUS : le lien adresse ↔ bâtiment ↔ parcelle (IGN). Dit combien
    # d'adresses officielles desservent le bâti de la parcelle (clé de jointure ID-RNB en base).
    # Table absente → None, jamais un tiroir cassé.
    adresses_bati = None
    try:
        if session.execute(text("SELECT to_regclass('ban_plus_liens')")).scalar():
            row = session.execute(text(
                "SELECT count(*) AS liens, count(DISTINCT id_adr) AS adresses, "
                "count(DISTINCT id_bat) AS batiments "
                "FROM ban_plus_liens WHERE idu = :i"), {"i": idu}).mappings().first()
            if row and row["liens"]:
                adresses_bati = {"liens": int(row["liens"]), "adresses": int(row["adresses"]),
                                 "batiments": int(row["batiments"]),
                                 "source": "BAN PLUS (IGN) — lien adresse ↔ bâtiment"}
    except Exception:  # noqa: BLE001 — BAN PLUS ne casse jamais le tiroir « Le bien »
        session.rollback()
        adresses_bati = None
    # REPARATIONS-1 lot 5 — l'usage du sol et l'artificialisation OFFICIELS (OCS GE, précalcul
    # parcel_ocsge). Donnée d'ÎLOT : la fiche dit « d'après OCS GE », jamais la précision
    # cadastrale. Aucun effet score. Table absente → None, jamais un tiroir cassé.
    ocsge = None
    try:
        if session.execute(text("SELECT to_regclass('parcel_ocsge')")).scalar():
            row = session.execute(text(
                "SELECT part_artif_pct, cs_dominant, us_dominant, millesime "
                "FROM parcel_ocsge WHERE idu = :i"), {"i": idu}).mappings().first()
            if row:
                ocsge = {"part_artif_pct": (round(float(row["part_artif_pct"]), 1)
                                            if row["part_artif_pct"] is not None else None),
                         "cs_dominant": row["cs_dominant"], "us_dominant": row["us_dominant"],
                         "millesime": row["millesime"], "maille": "îlot",   # FICHE-20-FIX-1 C13
                         "source": "OCS GE (IGN) — donnée d'îlot, matrice du décret 2023-1096"}
    except Exception:  # noqa: BLE001
        session.rollback()
        ocsge = None
    # DONNEES-2 — CoSIA COMPLÈTE OCS GE : la couverture du sol de la PARCELLE mesurée à 20 cm
    # (parcel_cosia_couverture), agrégée en 3 parts — imperméabilisée / végétalisée-boisée / sol nu.
    # Ni remplacement ni doublon d'OCS GE (donnée d'ÎLOT, part ARTIFICIALISÉE) : imperméabilisé n'est
    # pas artificialisé, et la maille est la parcelle elle-même. Table absente → None.
    cosia_couverture = _cosia_couverture(session, idu, surface)
    # FAISA-REGLES-1 (A-005) — ne JAMAIS servir une hauteur « mesurée / sourcée » là où la fiche déclare
    # nb_batiments = 0 : `hauteur_parcelle_lidar`/`_hauteur_bati_m` prennent le plus grand bâtiment
    # intersectant SANS seuil de surface, alors que `nb_batiments` ne compte que les polygones ≥ 10 m².
    # Un bâti sous le seuil (bruit de sol, débord voisin) ne doit pas produire une hauteur affichée comme
    # une mesure là où le produit déclare « aucun bâtiment ». On gate la hauteur sur un bâti SIGNIFICATIF.
    _bati_significatif = bool(nb and nb > 0)
    _hauteur_note = None
    if hauteur_bati is not None and not _bati_significatif:
        _hauteur_note = ("Bâti non significatif (aucun bâtiment ≥ 10 m² sur la parcelle) : hauteur non "
                         "servie — micro-emprise (bruit de sol ou débord d'un voisin), pas une mesure du bien.")
        hauteur_bati = None
    _lid_signif = lid if _bati_significatif else None
    return {
        "disponible": True,
        "code": bloc.get("code"), "occupation_label": bloc.get("label"),
        "emprise_batie_m2": emprise_m2, "emprise_source": "BD TOPO IGN",
        "cosia_detecte_m2": cosia_m2,   # None sauf sur-détection CoSIA hors BD TOPO (dit à part)
        "nb_batiments": nb,
        "hauteur_bati_m": hauteur_bati,
        "hauteur_note": _hauteur_note,   # FAISA-REGLES-1 (A-005) — dit pourquoi aucune hauteur n'est servie
        # RECETTE-9 T9 — faîtage/égout MESURÉS + nature (« sourcé » LiDAR / « estimé » BD TOPO).
        "hauteur_faitage_m": (_lid_signif["faitage_m"] if _lid_signif else None),
        "hauteur_egout_m": (_lid_signif["egout_m"] if _lid_signif else None),
        "hauteur_nature": ("sourcé" if _lid_signif else ("estimé" if (hauteur is not None and _bati_significatif) else None)),
        "adresses_bati": adresses_bati,   # SOURCES-2 lot 3 — BAN PLUS (None si table absente)
        # RECETTE-11 A3 — la date de survol servie avec la mesure (jamais une mesure sans date).
        "hauteur_survol": (_lid_signif.get("survol") if _lid_signif else None),
        "hauteur_source": (_lid_signif["source"] if _lid_signif else ("BD TOPO® (hauteur déclarée)" if (hauteur is not None and _bati_significatif) else None)),
        # DONNEES-FIX-1 lot A + FAISA-REGLES-1 (A-004) — le badge « Sources discordantes » compare des
        # hauteurs de MÊME NATURE : BD TOPO (haut du bâtiment ≈ faîtage) confronté à l'enveloppe mesurée
        # [égout, faîtage] LiDAR (cf. discordance_hauteur). Gaté sur un bâti significatif (A-005).
        "hauteur_bdtopo_m": (_lid_signif.get("hauteur_bdtopo_m") if _lid_signif else None),
        "ecart_faitage_bdtopo_m": (_disc["ecart_faitage_bdtopo_m"] if _bati_significatif else None),
        "ecart_egout_bdtopo_m": (_disc["ecart_egout_bdtopo_m"] if _bati_significatif else None),
        "hauteur_discordante": (_disc["discordante"] if _bati_significatif else False),
        "hauteur_discordance_motif": (_disc["motif"] if _bati_significatif else None),
        "surface_libre_m2": surface_libre,
        "surface_parcelle_m2": round(surface) if surface is not None else None,
        "toit": toit,          # None = toit non encore relevé (LiDAR non chauffé), sinon 3 états U5
        # REPARATIONS-1 lot 4 — identifiants RNB des bâtiments de la parcelle (lien officiel).
        "rnb": rnb,
        # REPARATIONS-1 lot 5 — occupation du sol / artificialisation d'après OCS GE (îlot).
        "ocsge": ocsge,
        # DONNEES-2 — couverture du sol CoSIA 20 cm (imperméabilisée / végétalisée-boisée / sol nu), en
        # complément d'OCS GE ; None si table absente ou parcelle hors couverture CoSIA.
        "cosia_couverture": cosia_couverture,
        "source_bati": "BD TOPO® V3 (IGN) + CoSIA 2025",
    }
