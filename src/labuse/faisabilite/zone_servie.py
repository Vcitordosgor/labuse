"""ZONE-1 — LA résolution de zone PLU d'une parcelle, et la garde de lecture du résiduel.

Deux moteurs divergeaient (audit EXPORTS, docs/audit-2026-09/EXPORTS/DONNEES-RAPPORT.md,
chapitre A3/transverse) : l'écran lit la zone DOMINANTE PAR SURFACE (`parcel_zone_plu`,
bâtie par api/tiles.build_parcel_zone_plu) quand la faisabilité prenait la zone CONTENANT
LE CENTROÏDE (`_CTX` de faisabilite/db.py) — verdicts en miroir sur toute parcelle à
cheval (97416000DY0106 servie « 27-31 logements » en zone N ; 97411000AV0110 « rien à
construire » en dominante Uh).

Ici : UNE fonction, `zone_dominante`, la dominante par surface — la même que l'écran
(lecture de `parcel_zone_plu` quand la table existe, calcul identique sinon) — avec le
drapeau `a_cheval` (aucune zone n'atteint 90 % de la surface) et la liste des parts.
Point d'appel : `faisabilite.db.parcel_context` ; tout autre lecteur de zone passe par
`parcel_zone_plu` (même source) ou par cette fonction.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

#: en deçà de cette part, la zone dominante ne « résume » plus la parcelle → drapeau.
SEUIL_A_CHEVAL_PCT = 90.0
FAMILLES_CONSTRUCTIBLES = ("U", "AU")


@dataclass(frozen=True)
class ZoneServie:
    zone: str | None                 # code court dominant (« U1a », « Uh », « N ») — celui de l'écran
    zone_fam: str | None             # U / AU / A / N / autre
    a_cheval: bool                   # aucune zone ≥ SEUIL_A_CHEVAL_PCT
    parts: list = field(default_factory=list)   # [{zone, fam, pct}] tri pct DESC (vide si non calculé)
    pct_constructible: float | None = None      # somme des parts U/AU (None si parts non calculées)
    source: str = "aucune"           # 'parcel_zone_plu' | 'calcul' | 'aucune'


# ═══════════════════════════════════════════════════════════════════════════════════════════════
# PLU-FIX-1 (D2 + D3) — LA règle de zone servie, écrite UNE fois, ici.
#
#   1. Seules comptent les zones d'un document d'urbanisme de LA commune de la parcelle : le code
#      INSEE en tête de `attrs->>'idurba'` (« 97412_PLU_20251210 ») doit être celui de l'IDU
#      (« 97412… »). Une commune au RNU (Saint-Philippe) n'a donc AUCUNE zone, même au contact d'une
#      zone voisine (audit PLU-CONTROLE-1 D3 : 97417000BE0017 recevait « Nli » de Saint-Joseph pour 5 m²).
#   2. Les surfaces sont SOMMÉES PAR CODE de zone (deux polygones « Uc » = une zone « Uc »), jamais
#      « le plus grand polygone » (D2 : 148 parcelles où carte/Gabarit et fiche/Dossier divergeaient).
#   3. Un recouvrement minuscule ne donne pas de zone : une zone ne compte que si elle couvre
#      ≥ SEUIL_PART_MIN_PCT de la parcelle ET (≥ SEUIL_PART_MIN_M2 OU ≥ SEUIL_PART_MAJORITAIRE_PCT) (règle « à cheval » de l'audit).
#   4. La zone servie = la zone qualifiée de plus grande surface cumulée (égalité → ordre du code).
#
# Matérialisée dans `parcel_zone_plu` (api/tiles.build_parcel_zone_plu : carte, filtres, Gabarit,
# Copilote, scoring) et calculée au vol par `parts_zones` / `zone_dominante` (fiche, Dossier,
# faisabilité). Verrou : tests/test_plu_fix1_zone_unique.py échoue si un lecteur recalcule la zone
# d'une parcelle ailleurs qu'ici.
# ═══════════════════════════════════════════════════════════════════════════════════════════════
SEUIL_PART_MIN_PCT = 5.0
SEUIL_PART_MIN_M2 = 10.0
#: … OU cette part de la parcelle (décision Vic 06/12) : une micro-parcelle (< 10 m², 5 110 cas) entièrement
#: dans une zone garde sa zone ; un recouvrement minuscule d'une grande parcelle reste exclu.
SEUIL_PART_MAJORITAIRE_PCT = 50.0
#: entre dans la signature de `parcel_zone_plu` : changer la règle rend la table PÉRIMÉE.
REGLE_ZONE_VERSION = "plu-fix-1:somme-par-code|meme-commune|5pct-et-(10m2-ou-50pct)"

# Famille via la SOURCE SQL UNIQUE (models.labuse_zone_famille sur le typezone GPU `subtype`).
_FAM = "labuse_zone_famille(z.subtype)"
_NAME_TOK = "rtrim(split_part(btrim(z.name), ' ', 1), ':')"
# Code court : 1er token de attrs->>'libelle' (source fiable) ; repli = l'heuristique historique de
# build_parcel_zone_plu sur `name` (nom sans espace, sinon 1er token s'il ressemble à la famille,
# sinon la famille) — la valeur de la carte reste la même là où libelle suffit.
_TOK = (
    "CAST(COALESCE(NULLIF(rtrim(split_part(btrim(z.attrs->>'libelle'), ' ', 1), ':'), ''), "
    "CASE WHEN z.name NOT LIKE '% %' THEN z.name "
    f"WHEN length({_NAME_TOK}) BETWEEN 1 AND 10 AND ("
    f"({_FAM} = 'AU' AND {_NAME_TOK} ~* '^[0-9]{{0,2}}AU') "
    f"OR ({_FAM} = 'U' AND {_NAME_TOK} ~* '^[0-9]{{0,2}}U') "
    f"OR ({_FAM} = 'A' AND {_NAME_TOK} ~* '^A') "
    f"OR ({_FAM} = 'N' AND {_NAME_TOK} ~* '^N')) THEN {_NAME_TOK} "
    f"ELSE {_FAM} END) AS varchar)"
)
#: zone `z` d'un document de la commune de la parcelle `s` (idu/commune). Repli sur le nom de
#: commune seulement si la zone n'a pas d'idurba (aucune aujourd'hui, garde défensive).
def meme_commune_sql(z: str = "z", p: str = "s") -> str:
    """Prédicat SQL : la zone `z` (spatial_layers) vient d'un document de la commune de la parcelle `p`."""
    return (f"(left({z}.attrs->>'idurba', 5) = left({p}.idu, 5) "
            f"OR ({z}.attrs->>'idurba' IS NULL AND {z}.commune = {p}.commune))")


_MEME_COMMUNE = meme_commune_sql()


_FILTRE_SEUIL = (f"100 * m2 >= {SEUIL_PART_MIN_PCT} * a\n"
                 f"      AND (m2 >= {SEUIL_PART_MIN_M2} OR 100 * m2 >= {SEUIL_PART_MAJORITAIRE_PCT} * a)")


def sql_parts_zones(source_sql: str, seuil: bool = True) -> str:
    """SQL des parts de zone QUALIFIÉES pour les parcelles de `source_sql`, qui doit rendre les
    colonnes `idu`, `commune`, `g` (géométrie 2975) et `a` (aire de g). Colonnes rendues :
    idu, zone, fam, libelle (libellé complet du plus grand morceau), idurba, m2, pct.

    `seuil=False` : TOUTES les parts de la commune (somme par code, aire > 0), sans le seuil
    5 %/10 m² — réservé à la composition fine de la faisabilité (`zone_dominante().parts`), qui juge
    elle-même un éclat U/AU par son aire réelle (garde 50 m² + érosion 3 m). La zone SERVIE, elle,
    est toujours la 1re part qualifiée (seuil)."""
    return f"""
    WITH s AS ({source_sql}),
    z0 AS (
        SELECT s.idu, s.a, {_TOK} AS zone, {_FAM} AS fam,
               NULLIF(btrim(z.attrs->>'libelle'), '') AS libelle, z.attrs->>'idurba' AS idurba,
               ST_Area(ST_Intersection(ST_MakeValid(z.geom_2975), s.g)) AS m2
        FROM s JOIN spatial_layers z
          ON z.kind = 'plu_gpu_zone' AND z.geom_2975 && s.g AND ST_Intersects(z.geom_2975, s.g)
         AND {_MEME_COMMUNE}
    ),
    agg AS (
        SELECT idu, zone, fam, (array_agg(libelle ORDER BY m2 DESC))[1] AS libelle,
               max(idurba) AS idurba, sum(m2) AS m2, max(a) AS a
        FROM z0 GROUP BY idu, zone, fam
    )
    SELECT idu, zone, fam, libelle, idurba, m2,
           round((100 * m2 / NULLIF(a, 0))::numeric, 1) AS pct{
           "" if seuil else f", ({_FILTRE_SEUIL}) AS qualifiee"}
    FROM agg
    WHERE {_FILTRE_SEUIL if seuil else "m2 > 0"}
    """


def sql_zone_servie(source_sql: str) -> str:
    """SQL de LA zone servie (une ligne par idu qualifié) — base de `parcel_zone_plu`."""
    return (f"SELECT DISTINCT ON (idu) idu, zone, fam, libelle, idurba, m2, pct "
            f"FROM ({sql_parts_zones(source_sql)}) q ORDER BY idu, m2 DESC, zone")


_SRC_IDUS = ("SELECT idu, commune, geom_2975 AS g, ST_Area(geom_2975) AS a "
             "FROM parcels WHERE idu = ANY(:idus)")
_PARTS_IDUS = text(f"SELECT * FROM ({sql_parts_zones(_SRC_IDUS)}) q ORDER BY idu, m2 DESC, zone")
#: toutes les parts de LA commune, sans seuil (composition fine de la faisabilité), même tri.
_PARTS_IDUS_TOUTES = text(
    f"SELECT * FROM ({sql_parts_zones(_SRC_IDUS, seuil=False)}) q ORDER BY idu, m2 DESC, zone")

# Sonde bon marché (index gist, pas d'aire) : combien de zones distinctes DE LA COMMUNE touchent la
# parcelle, et la parcelle est-elle entièrement couverte par l'une d'elles ? 1 zone qui couvre tout →
# pas d'aire à calculer (cas courant, y compris pendant les runs batch).
_SONDE = text(f"""
SELECT count(DISTINCT ({_TOK}, {_FAM})) AS n, min({_TOK}) AS zone, min({_FAM}) AS fam,
       bool_or(ST_Covers(z.geom_2975, s.g)) AS couvre
FROM spatial_layers z,
     (SELECT idu, commune, geom_2975 AS g FROM parcels WHERE id = :pid) s
WHERE z.kind = 'plu_gpu_zone' AND z.geom_2975 && s.g AND ST_Intersects(z.geom_2975, s.g)
  AND {_MEME_COMMUNE}
""")

#: nom historique de la sonde (garde statique CALCULS-FIX-1 : comptage par (token, famille)).
_N_ZONES = _SONDE

_IDU = text("SELECT idu FROM parcels WHERE id = :pid")

_TABLE_ECRAN = text("""
SELECT zp.zone_lib, zp.zone_fam FROM parcel_zone_plu zp
JOIN parcels p ON p.idu = zp.idu WHERE p.id = :pid
""")


def _table_ecran_existe(session: Session) -> bool:
    return bool(session.execute(text(
        "SELECT to_regclass('parcel_zone_plu') IS NOT NULL")).scalar())


def parts_zones(session: Session, idus: list[str]) -> dict[str, list[dict]]:
    """{idu: [{zone, fam, libelle, idurba, m2, pct}] tri surface DESC} — parts QUALIFIÉES (même
    commune, ≥ 5 % et (≥ 10 m² ou ≥ 50 %)), la 1re est LA zone servie. Une parcelle sans zone qualifiée est
    absente du dict. Seul lecteur autorisé des parts de zone d'une parcelle (fiche, Dossier, listes)."""
    out: dict[str, list[dict]] = {}
    if not idus:
        return out
    for r in session.execute(_PARTS_IDUS, {"idus": list(idus)}).mappings():
        out.setdefault(r["idu"], []).append({
            "zone": r["zone"], "fam": r["fam"], "libelle": r["libelle"], "idurba": r["idurba"],
            "m2": float(r["m2"]), "pct": float(r["pct"])})
    return out


def zone_dominante(session: Session, parcel_id: int) -> ZoneServie:
    """LA zone PLU de la parcelle — règle PLU-FIX-1 (somme par code, même commune, seuil 5 % et (10 m² ou 50 %)),
    LA MÊME que l'écran.

    Lit `parcel_zone_plu` (matérialisation de la même règle : écran/tuiles/filtres) quand la table
    existe ; sinon calcule. Le drapeau `a_cheval` est posé quand aucune zone n'atteint
    SEUIL_A_CHEVAL_PCT de la surface (parts calculées seulement si la parcelle n'est pas entièrement
    couverte par une seule zone)."""
    ecran = (session.execute(_TABLE_ECRAN, {"pid": parcel_id}).one_or_none()
             if _table_ecran_existe(session) else None)

    probe = session.execute(_SONDE, {"pid": parcel_id}).one_or_none()
    n = int(probe.n or 0) if probe else 0
    if n == 0 and not (ecran and ecran.zone_lib):
        return ZoneServie(None, None, False, [], None, "aucune")
    if n == 0 or (n == 1 and probe.couvre):
        # n == 0 avec une ligne écran : la table matérialisée fait foi (jamais deux vérités).
        zone = (ecran.zone_lib if ecran else None) or probe.zone
        fam = (ecran.zone_fam if ecran else None) or probe.fam
        return ZoneServie(zone, fam, False,
                          [{"zone": zone, "fam": fam, "pct": 100.0}],
                          100.0 if fam in FAMILLES_CONSTRUCTIBLES else 0.0,
                          "parcel_zone_plu" if ecran else "calcul")

    idu = session.execute(_IDU, {"pid": parcel_id}).scalar()
    # Composition fine : TOUTES les parts de la commune (un éclat U/AU < 5 % reste visible de la
    # faisabilité, qui le juge par son aire réelle) ; la zone SERVIE = 1re part QUALIFIÉE (seuil).
    rows = session.execute(_PARTS_IDUS_TOUTES, {"idus": [idu]}).mappings().all()
    parts = [{"zone": r["zone"], "fam": r["fam"],
              "pct": float(r["pct"]) if r["pct"] is not None else None} for r in rows]
    qualifiee = next((r for r in rows if r["qualifiee"]), None)   # même prédicat SQL que l'écran
    if not parts or (qualifiee is None and not (ecran and ecran.zone_lib)):
        return ZoneServie(None, None, False, [], None, "aucune")
    # La dominante SERVIE reste celle de l'écran quand la table est là (jamais deux vérités) ;
    # le calcul ne prime que si la table est absente (test, parcelle née après la bascule).
    if ecran and ecran.zone_lib:
        zone, fam = ecran.zone_lib, ecran.zone_fam
        source = "parcel_zone_plu"
    else:
        zone, fam, source = qualifiee["zone"], qualifiee["fam"], "calcul"
    dominante_pct = next((p["pct"] for p in parts if p["zone"] == zone), parts[0]["pct"])
    pct_constructible = round(sum(p["pct"] for p in parts
                                  if p["fam"] in FAMILLES_CONSTRUCTIBLES), 1)
    return ZoneServie(zone, fam, dominante_pct < SEUIL_A_CHEVAL_PCT,
                      parts, pct_constructible, source)


def garde_sdp_residuelle(sdp: float | None, zone_fam: str | None,
                         zone: str | None = None) -> tuple[float | None, str | None]:
    """ZONE-1 pt2 — garde DE LECTURE : en zone dominante A ou N, la SDP résiduelle servie
    vaut 0 PAR RÈGLE, avec la cause `zone_non_constructible:<zone>`. Le run n'est pas
    recalculé (le chiffre stocké suivra à la prochaine bascule) ; la garde s'applique à
    l'écran comme aux exports. Renvoie (valeur_servie, cause | None)."""
    if sdp is None:
        return None, None
    if zone_fam in ("A", "N"):
        return 0.0, f"zone_non_constructible:{zone or zone_fam}"
    return float(sdp), None


#: EXPORTS-1 (6.5, arbitrage Q12 — sondes GPU de l'audit LOT C, 05/09/2026) : communes dont les
#: prescriptions (ER, EBC, mixité…) sont INVÉRIFIABLES en donnée ouverte — silence ≠ absence.
def prescriptions_verifiables(commune: str | None, db=None) -> tuple[bool, str | None]:
    """(vérifiables, motif) — LE point de vérité du drapeau Q12, lu par tous les documents.
    Non vérifiable ≠ « aucune prescription » : une parcelle grevée d'un emplacement réservé y
    sortirait « constructible » quoi qu'on fasse côté GPU (audit C1) — on le DIT.

    COUVERTURE-24 lot 1 — CALCULÉ par le registre de couverture (`labuse.couverture`) depuis la base,
    plus une liste écrite à la main : une commune est vérifiable si elle a des prescriptions publiées
    au GPU ; une commune au RNU n'a pas de PLU (sans objet, donc « vérifiable »)."""
    from .. import couverture
    if db is None:
        from ..db import session_scope
        with session_scope() as s:
            e = couverture.etat_prescriptions(s, (commune or "").strip())
    else:
        e = couverture.etat_prescriptions(db, (commune or "").strip())
    return (e["etat"] != "non_verifie", e["detail"] if e["etat"] == "non_verifie" else None)


def zone_fam_ecran(session: Session, idu: str) -> tuple[str | None, str | None]:
    """(zone_fam, zone_lib) de l'ÉCRAN (`parcel_zone_plu`) pour un IDU — lecture bon marché
    pour la garde pt2 aux points de service. (None, None) si table absente ou parcelle inconnue."""
    if not _table_ecran_existe(session):
        return None, None
    r = session.execute(text(
        "SELECT zone_fam, zone_lib FROM parcel_zone_plu WHERE idu = :idu"),
        {"idu": idu}).one_or_none()
    return (r.zone_fam, r.zone_lib) if r else (None, None)


def ligne_residuel_gardee(line: dict, zone_fam: str | None, zone: str | None) -> dict:
    """Réécriture DE LECTURE de la ligne servie `residuel_socle` quand la zone dominante est
    A/N : le chiffre du run (calculé sous l'ancienne zone du centroïde) ne doit plus sortir.
    Copie modifiée ; la ligne d'origine (dryrun) n'est pas touchée."""
    _, cause = garde_sdp_residuelle(1.0, zone_fam, zone)   # 1.0 : sonde — seul `cause` compte
    if cause is None:
        return line
    out = dict(line)
    out["result"] = "SOFT_FLAG"
    out["severity"] = "INFO"
    out["weight_applied"] = 0.0
    out["detail"] = (f"SDP résiduelle servie : 0 m² — {cause} (zone dominante « {zone} » non "
                     "constructible ; le chiffre du run sera recalculé à la prochaine bascule).")
    return out


def libelle_a_cheval(parts: list) -> str:
    """Phrase servie (fiche, bilan, exports) quand la parcelle est à cheval."""
    detail = " + ".join(f"« {p['zone']} » {p['pct']:g} %" for p in parts)
    pct_c = round(sum(p["pct"] for p in parts if p["fam"] in FAMILLES_CONSTRUCTIBLES), 1)
    return (f"Parcelle à cheval sur plusieurs zones PLU ({detail}) — capacité calculée "
            f"sur la seule portion constructible (~{pct_c:g} % de la surface).")
