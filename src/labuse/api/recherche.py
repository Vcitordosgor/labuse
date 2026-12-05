"""Suggestion unifiée des barres de recherche — RETOURS-16 V5.

Demande Vic : « sur toutes les barres de recherche de l'app, il faut qu'il y ait comme pour une
adresse une recherche qui devine la fin ». UN endpoint (``GET /api/recherche/suggest``), appelé
au fil de la frappe par LE composant de barre partagé (front ``AddressAutocomplete``) — aucune
barre ne garde son autocomplétion maison.

Six grammaires, chacune typée dans la réponse (le type s'affiche en libellé discret) :
``adresse`` (table BAN interne, même requête que /adresses/autocomplete) · ``cadastre`` (IDU
complet/partiel + référence courte « BZ1065 » / « BZ 65 » — si plusieurs communes, elles
apparaissent TOUTES) · ``proprietaire`` (dénomination PM réelle en base) · ``siren`` (préfixe) ·
``commune`` (les 24) · ``projet`` (les projets du COMPTE de la session, jamais ceux d'un autre).

L'aiguillage suit la FORME de la saisie (la grammaire T1, miroir de lib/format.ts — LOI-3 côté
serveur : ce module est le seul endroit) : chiffres → SIREN + IDU ; section+numéro → cadastre ;
texte → adresse/commune/propriétaire/projet. 8 propositions maximum au total. Le serveur ne
devine JAMAIS à la place de l'utilisateur : il propose, la barre ne substitue qu'au clic/Entrée.

Perf (mandat : < 150 ms) : chaque grammaire = une requête indexée LIMIT n ; l'index
``ix_parcels_section_numero`` (posé au heal du boot) rend la référence courte instantanée
(equality + préfixe varchar_pattern_ops ; mesuré : 799 ms seq-scan → < 5 ms). La réponse porte
``ms`` (temps serveur mesuré, honnêteté).
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/recherche", tags=["recherche"])
log = logging.getLogger("labuse")

MAX_TOTAL = 8   # propositions maximum, tous types confondus (mandat V5.3)
# RECHERCHE-2 Lot 3 (b) — millésime des fichiers fonciers PM servis (parcelle_personne_morale,
# situation DGFiP) : porté par la note « SIREN inconnu » pour être honnête sur la fraîcheur.
MAJIC_MILLESIME = "2025"

_RE_SECTION_NUMERO = re.compile(r"^([A-Za-z]{1,2})[\s-]?(\d{1,4})$")   # miroir estSectionNumero
_RE_IDU_PARTIEL = re.compile(r"^\d{5}[0-9A-Za-z]{0,9}$")               # IDU en cours de frappe


def ensure_index(engine) -> None:
    """Index du suggest (mandat V5 : réponse < 150 ms, index sur les colonnes interrogées).

    · (section, numéro) : la référence courte se résout en equality/préfixe (799 ms seq-scan
      mesuré sur 431k parcelles → < 5 ms) ; varchar_pattern_ops → « BZ 10 » (préfixe) indexé.
    · GIN trigram sur l'adresse PLIÉE (expression LITTÉRALE, la même que la requête — un bind
      casserait le match du planneur) : le LIKE '%…%' plié passait par un seq-scan de 340k
      adresses (~290 ms mesurés SUR CHAQUE frappe texte) → indexé.
    · PERMIS-CHECK-1 P3 — index ÉTENDU sur numéro+rep+voie+CP+commune NORMALISÉ (sql_plie_lit_suggest,
      la même expression que `_sugg_adresse`) pour qu'une adresse collée depuis une fiche
      (« 1 bis … , 97417 Saint-Denis ») retrouve sa parcelle sans repasser en seq-scan."""
    from ..constants import ADRESSE_SUGGEST_EXPR, sql_plie_lit_suggest
    expr_full = sql_plie_lit_suggest(ADRESSE_SUGGEST_EXPR)

    def _idx_absent(c, nom: str) -> bool:
        # BOOT-VERROU-1 — lecture pure du catalogue (aucun verrou de table) : vrai si l'index manque.
        return c.execute(text("SELECT to_regclass(:n) IS NULL"), {"n": nom}).scalar() is True

    with engine.begin() as c:
        # BOOT-VERROU-1 — garde-catalogue (recette LIENS-1 lot 0, commit 9de46f6b). Un `CREATE INDEX
        # IF NOT EXISTS` no-op prend un verrou SHARE sur `parcels` (≈431 k lignes, la table la plus
        # lue) et `adresses` (≈340 k) ; derrière un run de cascade ou une ré-ingestion BAN (writers)
        # il se met en FILE et gèle le boot. On ne crée l'index QUE s'il manque : chemin nominal =
        # aucun verrou pris. (CREATE EXTENSION reste inconditionnel — il ne verrouille pas de table.)
        if _idx_absent(c, "ix_parcels_section_numero"):
            c.execute(text("CREATE INDEX ix_parcels_section_numero "
                           "ON parcels (section, numero varchar_pattern_ops)"))
        c.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        if _idx_absent(c, "ix_adresses_suggest_full_trgm"):
            c.execute(text(f"CREATE INDEX ix_adresses_suggest_full_trgm ON adresses "
                           f"USING gin (({expr_full}) gin_trgm_ops) "
                           f"WHERE idu IS NOT NULL AND geom IS NOT NULL"))
        # VITESSE-3 (NU-B-004) — « rue »/« saint » (jetons très fréquents) mettaient 2,6 s : l'index
        # trigram trouve les ~138 k candidats en 5 ms, mais le Bitmap Heap Scan RÉ-ÉVALUE l'expression
        # de normalisation (translate/replace/regexp imbriqués) sur CHAQUE ligne au recheck + au tri
        # (2 242 ms mesurés). On MATÉRIALISE la valeur normalisée en colonne GÉNÉRÉE STORED : sa valeur
        # est, par construction, EXACTEMENT l'expression → recheck/tri la LISENT (plus de recalcul).
        # Résultat IDENTIQUE à l'octet (même filtre, même ordre), 2 288 ms → 53 ms mesuré (×43).
        # ⚠ ALTER … ADD COLUMN GENERATED STORED réécrit la table (~30 s sur 340 k lignes, une fois) :
        # posé ICI, au heal (AVANT que le worker serve) et SEULEMENT si la colonne manque (existence
        # vérifiée) — jamais un verrou ACCESS EXCLUSIVE pris sous trafic. Repli sûr : tant que la
        # colonne n'existe pas, `_sugg_adresse` retombe sur l'expression (lent mais correct).
        a_colonne = c.execute(text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name='adresses' AND column_name='suggest_norm'")).first()
        if not a_colonne:
            # Le moteur de heal pose lock_timeout=5s sur chaque connexion (REMISE-1) : trop court
            # pour ACQUÉRIR l'ACCESS EXCLUSIVE quand les connexions du worker précédent drainent
            # encore. On tolère 20 s pour CE verrou (SET LOCAL, le temps de la transaction), couplé
            # au retry du heal : un drain transitoire se résorbe, un vrai writer fait échouer
            # proprement → repli sur l'expression. (La RÉÉCRITURE elle-même, une fois le verrou pris,
            # n'est pas bornée par lock_timeout.)
            c.execute(text("SET LOCAL lock_timeout = '20s'"))
            c.execute(text(f"ALTER TABLE adresses ADD COLUMN suggest_norm text "
                           f"GENERATED ALWAYS AS ({expr_full}) STORED"))
        if _idx_absent(c, "ix_adresses_suggest_norm_trgm"):
            c.execute(text("CREATE INDEX ix_adresses_suggest_norm_trgm ON adresses "
                           "USING gin (suggest_norm gin_trgm_ops) "
                           "WHERE idu IS NOT NULL AND geom IS NOT NULL"))


def get_db():   # branché sur la session app au moment de l'inclusion (cf. app.py, patron tiles)
    from .app import get_db as _g
    yield from _g()


# ── communes : 24 noms + centre (communes974.geojson, le même fichier que la carte) ──
_communes_cache: list[dict] | None = None


def _communes() -> list[dict]:
    global _communes_cache
    if _communes_cache is not None:
        return _communes_cache
    try:
        from shapely.geometry import shape
        racine = Path(__file__).resolve().parents[3] / "frontend"
        src = next(p for p in (racine / "dist" / "communes974.geojson",
                               racine / "public" / "communes974.geojson") if p.exists())
        out = []
        for f in json.loads(src.read_text(encoding="utf-8"))["features"]:
            pt = shape(f["geometry"]).representative_point()
            out.append({"nom": f["properties"]["nom"], "insee": f["properties"]["code"],
                        "lon": round(pt.x, 5), "lat": round(pt.y, 5)})
        _communes_cache = sorted(out, key=lambda c: c["nom"])
    except Exception as e:  # noqa: BLE001 — fichier absent : les 5 autres grammaires servent
        log.error("recherche/suggest : communes974.geojson illisible (%s)", e)
        _communes_cache = []
    return _communes_cache


def _plie(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


# ── une fonction par grammaire — chacune UNE requête bornée, jamais de cascade ──

def _sugg_cadastre(db: Session, q: str, n: int) -> list[dict]:
    dg = q.upper().replace(" ", "").replace("-", "")
    items: list[tuple] = []
    m = _RE_SECTION_NUMERO.match(q.strip())
    if m:
        sec, num = m.group(1).upper(), m.group(2).lstrip("0") or "0"
        # exactes d'abord (toutes les communes apparaissent), puis les préfixes pour compléter
        items = db.execute(text(
            # CHIRURGICAL-FIX-1 (E1) — surface du menu = surface de la FICHE : le cadastre (contenance)
            # quand il existe, sinon le dessin. L'autocomplétion montrait le dessin (1 699) là où la
            # fiche affiche le cadastre (1 703) — deux surfaces pour un même fait.
            """SELECT idu, commune, COALESCE(contenance_m2, surface_m2) AS surface_m2,
                      ST_X(ST_Centroid(geom)) lon, ST_Y(ST_Centroid(geom)) lat
               FROM parcels WHERE section = :s AND (numero = :n OR numero LIKE :np)
               ORDER BY (numero = :n) DESC, length(numero), numero, commune LIMIT :lim"""),
            {"s": sec, "n": num, "np": f"{num}%", "lim": n}).all()
    elif _RE_IDU_PARTIEL.match(dg):
        items = db.execute(text(
            """SELECT idu, commune, COALESCE(contenance_m2, surface_m2) AS surface_m2,
                      ST_X(ST_Centroid(geom)) lon, ST_Y(ST_Centroid(geom)) lat
               FROM parcels WHERE idu LIKE :p ORDER BY idu LIMIT :lim"""),
            {"p": f"{dg}%", "lim": n}).all()
    out = []
    for idu, commune, surf, lon, lat in items:
        ref = f"{idu[8:10].lstrip('0') or idu[8:10]} {idu[10:].lstrip('0') or '0'}"
        out.append({"label": f"{ref} — {commune}", "sub": f"{round(surf):,} m²".replace(",", " ") if surf else "",
                    "idu": idu, "lon": lon, "lat": lat})
    return out


# VITESSE-3 (NU-B-004) — présence de la colonne `suggest_norm` mémorisée par PROCESS : vérifiée une
# seule fois (le heal l'a posée AVANT que ce worker serve) ; jamais une requête catalogue par frappe.
_SUGGEST_NORM_COL: bool | None = None


def _colonne_suggest_norm(db: Session) -> bool:
    global _SUGGEST_NORM_COL
    if _SUGGEST_NORM_COL is None:
        try:
            _SUGGEST_NORM_COL = db.execute(text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name='adresses' AND column_name='suggest_norm'")).first() is not None
        except Exception:  # noqa: BLE001 — au moindre doute, repli sur l'expression (correct, plus lent)
            return False
    return _SUGGEST_NORM_COL


def _sugg_adresse(db: Session, q: str, n: int, *, parcelle_exacte: bool = False) -> list[dict]:
    # PERMIS-CHECK-1 P3 — texte cherché ÉTENDU (numéro+rep+voie+CP+commune) et NORMALISÉ (séparateurs
    # réduits) : une adresse recopiée depuis une fiche (« 1 bis Chemin de la Citerne, 97417 Saint-Denis »)
    # retrouve sa parcelle — avant, le rep (bis/ter) et le suffixe CP+commune la faisaient échouer.
    # Expression LITTÉRALE côté colonne (celle de l'index GIN trigram ÉTENDU, ensure_index) + aiguille
    # normalisée en Python (plie_suggest) : même dessin des deux côtés (doctrine M99-B).
    # PERMIS-CHECK-2 pt 3 — le LIBELLÉ affiché PORTE le rep (bis/ter/quater), comme la fiche
    # (`_ban_adresse` : concat_ws numéro+rep+voie). Avant, il valait `numéro + voie` SEUL : « 1 bis »
    # et « 1 » (deux PARCELLES distinctes, BZ1288 vs BZ1287) s'affichaient tous deux « 1 Chemin de la
    # Citerne », et le pick recopiait ce libellé rep-less dans la barre → « 1 bis corrigé en 1 » (constat
    # Vic). La RÉSOLUTION était déjà juste (idu par ligne) ; c'est l'AFFICHAGE qui perdait le rep.
    from ..constants import ADRESSE_SUGGEST_EXPR, plie_suggest, sql_plie_lit_suggest
    # VITESSE-3 (NU-B-004) — si la colonne générée STORED `suggest_norm` existe (posée au heal), on
    # la LIT (recheck/tri sans recalcul de l'expression, ×43) ; sinon repli sur l'expression littérale.
    # La colonne vaut, par construction (GENERATED ALWAYS AS <expr>), EXACTEMENT l'expression → le
    # filtre et l'ordre sont les MÊMES, la réponse est identique à l'octet.
    col = "suggest_norm" if _colonne_suggest_norm(db) else sql_plie_lit_suggest(ADRESSE_SUGGEST_EXPR)
    # RECHERCHE-2 Lot 3 (a) — MATCH PAR JETONS EN ET. Avant, un `col LIKE '%saisie%'` en sous-chaîne
    # CONTIGUË ratait « n° + voie + commune » SANS code postal : la colonne stocke numéro+rep+voie+CP+
    # commune, donc « 27 chemin vidot saint denis » n'est PAS un sous-texte de « 27 chemin vidot 97490
    # saint denis » (le CP 97490 est intercalé) → 0 (constat Vic). Désormais chaque MOT de la saisie
    # doit apparaître dans la colonne (ordre libre) : l'adresse « n°+voie+commune » ressort. L'index GIN
    # trigram sert chaque jeton ; le classement garde en tête le cas idéal (préfixe contigu).
    plied = plie_suggest(q)
    tokens = [t for t in plied.split(" ") if t]
    if not tokens:
        return []
    # PARCOURS-EXPERT-19-10 (A) — le numéro de voie est comparé comme un NOMBRE, pas comme du texte :
    # avant, « numero » (colonne texte) triait « 112 » < « 12 » < « 2 » → en cherchant « 2 Chemin
    # Dubuisson » le client voyait 112, 12, 120… et jamais le 2 (ni le plus proche). On extrait le
    # numéro de tête de la saisie (1er jeton numérique) et on classe : préfixe contigu (cas idéal) →
    # numéro EXACT → PROXIMITÉ numérique (|numero − saisi|) → voie. `numero_num` = chiffres de `numero`
    # castés en entier (NULL si la voie n'a pas de numéro → relégué en fin, NULLS LAST).
    num_tete = int(tokens[0]) if tokens[0].isdigit() else None
    num_expr = "nullif(regexp_replace(numero, '[^0-9]', '', 'g'), '')::int"
    # Le numéro de tête PILOTE le tri, il ne FILTRE pas : quand une voie est aussi tapée, on ne l'exige
    # plus comme sous-chaîne (sinon « 3 Rue X » ne renvoyait rien si aucun « 3 » n'existe — impossible
    # d'afficher « les plus proches »). On filtre sur le reste (voie/commune) et on ordonne par le numéro.
    filtre = tokens[1:] if (num_tete is not None and len(tokens) > 1) else tokens
    conds = " AND ".join(f"{col} LIKE '%' || :t{i} || '%'" for i in range(len(filtre)))
    params = {f"t{i}": t for i, t in enumerate(filtre)}
    params["qp"] = plied
    params["lim"] = n
    # VITESSE-3 (NU-B-004) — `idu` en ULTIME départage : l'ordre devient TOTAL. Avant, des lignes aux
    # clés de tri IDENTIQUES (p. ex. plusieurs « 2 Chemin Go » n° 2, ou « 1 Rue Moka » dans deux
    # communes) sortaient dans un ordre ARBITRAIRE dépendant du plan (bitmap heap scan, parallélisme,
    # tri non stable) — non garanti et instable d'un plan à l'autre. Avec `idu`, le chemin colonne et
    # le chemin expression donnent EXACTEMENT la même réponse (octet pour octet, prouvé), et
    # l'autocomplétion est stable d'un appel à l'autre.
    if num_tete is not None:
        params["num"] = num_tete
        ordre = (f"({col} LIKE :qp || '%') DESC, ({num_expr} = :num) DESC, "
                 f"abs({num_expr} - :num) NULLS LAST, length(voie), voie, {num_expr}, idu")
    else:
        ordre = f"({col} LIKE :qp || '%') DESC, length(voie), voie, {num_expr} NULLS LAST, numero, idu"
    if parcelle_exacte:
        # L'index inverse conserve aussi les parcelles secondaires déclarées par la BAN.
        # Chaque proposition identifie une parcelle. Un rattachement par proximité
        # ou par bâtiment partagé est insuffisant pour proposer un prix à cette adresse.
        if num_tete is not None:
            conds += f" AND {num_expr} = :num"
        candidats = db.execute(text(f"""
            SELECT trim(concat_ws(' ', nullif(numero,''), nullif(rep,''), voie)) AS label,
                   code_postal, commune, correspondance.parcelle, ST_X(geom) lon, ST_Y(geom) lat
            FROM adresses a
            JOIN LATERAL (
                SELECT a.idu AS parcelle WHERE a.rattachement IN ('parcelle','ban_cad')
                UNION
                SELECT ap.idu FROM adresse_parcelles ap
                WHERE ap.id_ban = a.id_ban AND ap.source = 'ban_cad'
            ) correspondance ON correspondance.parcelle IS NOT NULL
            WHERE geom IS NOT NULL AND {conds}
            ORDER BY {ordre}, correspondance.parcelle LIMIT :lim
        """), params).mappings()
        return [dict(label=r["label"], sub=f"{r['code_postal'] or ''} {r['commune']} · {r['parcelle']}",
                     idu=r["parcelle"], lon=r["lon"], lat=r["lat"]) for r in candidats]
    rows = db.execute(text(
        f"""SELECT trim(concat_ws(' ', nullif(numero,''), nullif(rep,''), voie)) AS label,
                   commune, code_postal, idu, {num_expr} AS numero_num,
                   ST_X(geom) lon, ST_Y(geom) lat
            FROM adresses
            WHERE idu IS NOT NULL AND geom IS NOT NULL AND {conds}
            ORDER BY {ordre}
            LIMIT :lim"""), params).mappings().all()
    out = [{"label": r["label"], "sub": f"{r['code_postal'] or ''} {r['commune'] or ''}".strip(),
            "idu": r["idu"], "lon": r["lon"], "lat": r["lat"]} for r in rows]
    # PARCOURS-EXPERT-19-10 (A) — « à défaut, les plus proches avec un message qui le dit » : si un
    # numéro a été saisi mais qu'aucune adresse exacte ne sort, une ligne-note (non cliquable, même
    # mécanisme `note` que le SIREN inconnu) ouvre le groupe pour dire que ce sont les voisins.
    if num_tete is not None and out and not any(r["numero_num"] == num_tete for r in rows):
        out.insert(0, {"label": f"N° {num_tete} introuvable — voici les plus proches", "note": True})
    return out


def _sugg_proprietaire(db: Session, q: str, n: int) -> list[dict]:
    from ..proprietaire_facettes import autocomplete
    return [{"label": s["denomination"], "sub": f"{s['n']} parcelle{'s' if s['n'] > 1 else ''}",
             "siren": s["siren"]} for s in autocomplete(db, q, limit=n)]


def _sugg_siren(db: Session, q: str, n: int) -> list[dict]:
    dg = re.sub(r"\D", "", q)[:9]
    if len(dg) < 3:
        return []
    rows = db.execute(text(
        """SELECT denomination, siren, count(*) n FROM parcelle_personne_morale
           WHERE siren LIKE :p GROUP BY 1, 2 ORDER BY n DESC LIMIT :lim"""),
        {"p": f"{dg}%", "lim": n}).all()
    if rows:
        return [{"label": d, "sub": f"SIREN {s}", "siren": s} for d, s, _n in rows]
    # RECHERCHE-2 Lot 3 (b) — un SIREN BIEN FORMÉ (9 chiffres) mais ABSENT des fichiers fonciers ne
    # doit plus tomber dans le « 0 muet » générique (« format accepté ? ») : c'est le bon format, la
    # société n'a simplement aucun foncier PM à La Réunion. On rend une note HONNÊTE, non cliquable
    # (pas de `siren` → rien à ouvrir). Heuristique : on n'émet pas la note quand les chiffres
    # ressemblent à un IDU réunionnais en cours de frappe (préfixe INSEE 974…) — le cadastre répond.
    if len(dg) == 9 and not dg.startswith("974"):
        return [{"label": f"SIREN {dg} inconnu des fichiers fonciers {MAJIC_MILLESIME}",
                 "sub": "aucun foncier détenu à La Réunion", "note": True}]
    return []


def _sugg_commune(q: str, n: int) -> list[dict]:
    plie = _plie(q)
    hits = [c for c in _communes() if _plie(c["nom"]).startswith(plie)] or \
           [c for c in _communes() if plie in _plie(c["nom"])]
    return [{"label": c["nom"], "sub": "commune", "commune": c["nom"], "insee": c["insee"],
             "lon": c["lon"], "lat": c["lat"]} for c in hits[:n]]


def _sugg_lieu_dit(db: Session, q: str, n: int) -> list[dict]:
    """GEOPF-3 — lieux-dits BD NYME (table lieux_dits) : « Lieu-dit · Le Guillaume, Saint-Paul ».
    Match par JETONS (chaque mot du toregexp doit figurer dans le toponyme) ; préfixe d'abord, puis
    lieux-dits HABITÉS avant les non habités. Renvoie label + commune + lon/lat (zoom au secteur)."""
    if db.execute(text("SELECT to_regclass('lieux_dits')")).scalar() is None:
        return []
    plied = _plie(q)
    tokens = [t for t in plied.split(" ") if t]
    if not tokens:
        return []
    conds = " AND ".join(f"unaccent(lower(toponyme)) LIKE '%' || :t{i} || '%'" for i in range(len(tokens)))
    params: dict = {f"t{i}": t for i, t in enumerate(tokens)}
    params["qp"] = plied
    params["lim"] = n
    try:
        rows = db.execute(text(
            f"""SELECT toponyme, commune, nature, ST_X(geom) AS lon, ST_Y(geom) AS lat
                FROM lieux_dits WHERE {conds}
                ORDER BY (unaccent(lower(toponyme)) LIKE :qp || '%') DESC, habite DESC,
                         length(toponyme), toponyme
                LIMIT :lim"""), params).mappings().all()
    except Exception:
        # repli sans unaccent (extension absente) : lower() simple.
        conds2 = " AND ".join(f"lower(toponyme) LIKE '%' || :t{i} || '%'" for i in range(len(tokens)))
        rows = db.execute(text(
            f"""SELECT toponyme, commune, nature, ST_X(geom) AS lon, ST_Y(geom) AS lat
                FROM lieux_dits WHERE {conds2}
                ORDER BY habite DESC, length(toponyme), toponyme LIMIT :lim"""), params).mappings().all()
    return [{"label": r["toponyme"], "sub": (f"{r['commune']} — lieu-dit" if r["commune"] else "lieu-dit"),
             "commune": r["commune"], "lon": r["lon"], "lat": r["lat"]} for r in rows]


def _sugg_projet(db: Session, request: Request, q: str, n: int) -> list[dict]:
    from .. import models
    from .tenant import current_compte
    cid = current_compte(request)
    query = db.query(models.Projet).filter(models.Projet.nom.ilike(f"%{q}%"))
    query = query.filter(models.Projet.compte_id.is_(None) if cid is None
                         else models.Projet.compte_id == cid)   # SEC-IDOR : jamais un autre compte
    return [{"label": p.nom, "sub": "projet", "projet_id": p.id}
            for p in query.order_by(models.Projet.updated_at.desc()).limit(n).all()]


TYPES = ("cadastre", "adresse", "commune", "proprietaire", "siren", "projet", "lieu_dit")
FORMATS = "adresse, IDU, référence courte (BZ1065), SIREN, nom de propriétaire, commune, lieu-dit, projet"


@router.get("/suggest")
def suggest(request: Request, q: str = Query(..., min_length=1),
            types: str | None = None, db: Session = Depends(get_db), parcelle_exacte: bool = False) -> dict:
    """Suggestions groupées par type. `types` (csv) restreint aux grammaires que la barre
    appelante sait consommer (une barre parcelle ne propose pas un projet). Déclenché à
    2 caractères côté client (anti-rebond ~200 ms + annulation)."""
    t0 = time.monotonic()
    q = q.strip()
    voulus = [t for t in (types.split(",") if types else TYPES) if t in TYPES]
    if len(q) < 2 or not voulus:
        return {"q": q, "groupes": [], "total": 0, "ms": 0, "formats": FORMATS}

    # aiguillage par FORME (grammaire T1) : ne lancer QUE les grammaires plausibles, dans
    # l'ordre de pertinence — le budget de 8 se remplit type par type.
    chiffres = re.sub(r"\D", "", q)
    ordre: list[str]
    if len(chiffres) >= 3 and chiffres == q.replace(" ", ""):
        # chiffres PURS : SIREN d'abord (un IDU partiel « 97411… » est AUSSI des chiffres —
        # le cadastre suit ; sans cet ordre, « 428173 » matchait la regex IDU et SIREN ne
        # tournait jamais — mesuré 0 proposition sur un SIREN réel).
        ordre = ["siren", "cadastre"]
    elif _RE_SECTION_NUMERO.match(q) or _RE_IDU_PARTIEL.match(q.upper().replace(" ", "")):
        ordre = ["cadastre", "proprietaire"]      # « BZ1065 » peut aussi être un début de nom
    else:
        ordre = ["adresse", "commune", "lieu_dit", "proprietaire", "projet"]
    ordre = [t for t in ordre if t in voulus]

    groupes: list[dict] = []
    total = 0
    for t in ordre:
        reste = MAX_TOTAL - total
        if reste <= 0:
            break
        n = min(reste, 5 if len(ordre) == 1 else 4 if t == ordre[0] else 3)
        try:
            items = ({"cadastre": lambda: _sugg_cadastre(db, q, n),
                      "adresse": lambda: _sugg_adresse(db, q, n, parcelle_exacte=True) if parcelle_exacte else _sugg_adresse(db, q, n),
                      "proprietaire": lambda: _sugg_proprietaire(db, q, n),
                      "siren": lambda: _sugg_siren(db, q, n),
                      "commune": lambda: _sugg_commune(q, n),
                      "lieu_dit": lambda: _sugg_lieu_dit(db, q, n),
                      "projet": lambda: _sugg_projet(db, request, q, n)}[t])()
        except Exception as e:  # noqa: BLE001 — une grammaire qui casse ne mange pas les autres
            log.error("recherche/suggest : grammaire « %s » en échec (%s)", t, e)
            items = []
        if items:
            groupes.append({"type": t, "items": items})
            total += len(items)
    return {"q": q, "groupes": groupes, "total": total,
            "ms": round((time.monotonic() - t0) * 1000, 1), "formats": FORMATS}
