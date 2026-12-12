"""Bilan promoteur (PARTIE 1) — potentiel économique d'une parcelle.

Prix de sortie = ventes DVF réelles, avec une méthode FIABILISÉE (mission « prix honnête ») :
  - PRIORITÉ PAR TYPE : appartements (comparable d'un collectif neuf) ; repli « appart+maison »
    seulement si trop peu d'appartements, signalé. (VEFA exclue : DVF 974 sans surface bâtie.)
  - RAYON ADAPTATIF : 500 m → 1000 m → 1500 m → commune, on prend le plus serré qui a assez de ventes.
  - ABERRANTS exclus (Tukey IQR + bornes de bon sens), nombre et raison retournés.
  - RÉCENCE : si les ventes sont anciennes → prix « fragile » (jamais « fiable »).
  - INDICE DE FIABILITÉ : fiable / fragile / insuffisant (n, récence, dispersion, type, rayon).
  - DÉDOUBLONNAGE des mutations multi-parcelles.

CA = surface vendable × prix ; charge foncière à rebours = CA−construction−marge−frais.
Si le prix est « fragile » → simulation prudente, montants arrondis, avertissement visible.
Si « insuffisant » → pas de bilan chiffré (on n'invente pas de prix). Cascade/scoring intacts.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .engine import Hypotheses, Step

_BANDEAU = ("Estimation économique indicative (DVF public + hypothèses) — "
            "ne remplace pas un bilan promoteur professionnel.")


def annee_ref() -> int:
    """FIX-ORFEVRE-1 pt 3 (D-06) — l'année de référence du bilan, calculée À L'APPEL (jour Réunion).
    Avant : `ANNEE_REF = date.today().year` figée à l'IMPORT du module → un worker API démarré en
    décembre et toujours vivant en janvier calculait âges et fenêtres secteur sur l'année N−1
    jusqu'au redémarrage (defisc.py et fiche_blocs3.py recalculaient déjà à l'appel, eux)."""
    from ..tz import today_reunion
    return today_reunion().year

# COMPARER-2 §2 — la VRD s'applique à l'emprise réellement AMÉNAGÉE du scénario, pas au terrain brut :
# emprise_aménagée = (empreinte au sol du programme + stationnement) × (1 + voirie interne), plafonnée
# au terrain. Sur une grande parcelle sous-densifiée, on ne viabilise plus les m² que le programme ne
# touche pas (c'est ce qui rendait la charge foncière abusivement négative — COMPARER-1/ASSEMBLAGE-1).
VRD_VOIRIE_INTERNE_PCT = 40.0   # voirie/réseaux internes au-delà du bâti + stationnement (hypothèse, Estimé)
VRD_PLACES_PAR_LOGT_DEFAUT = 2.0   # repli quand la zone ne fixe pas de norme de stationnement


@dataclass
class Bilan:
    fiable: bool
    fiabilite: str                 # "fiable" | "fragile" | "insuffisant"
    verdict: str
    prix_dvf: dict | None
    ca: dict | None
    charge_fonciere: dict | None
    steps: list[Step] = field(default_factory=list)
    hypotheses: list[str] = field(default_factory=list)
    avertissements: list[str] = field(default_factory=list)
    bandeau: str = _BANDEAU
    # Paramètres bruts pour le recalcul instantané côté fiche (mixité sociale, Décision 3.b).
    calc: dict | None = None
    # OUTIL-ASSEMBLAGE-FIX-2 (LOT 1) — obligation de mixité STRUCTURÉE (règle, régime, quota, article,
    # page, produits, borne_haute) pour que l'Assemblage PORTE l'obligation comme la fiche. None quand
    # la clause ne s'applique pas / bilan non calculable.
    mixite: dict | None = None


def _eur(x: float) -> str:
    # M128-A1 : format STRICTEMENT identique à api.briques_pdf.eur (M€ à 2 décimales, virgule
    # française) — le bilan (texte des étapes) et le document (bandeau, fourchettes) affichent
    # la MÊME valeur à l'identique ; jamais « 4.5 M€» ici et « 4,47 M€ » là.
    ax = abs(x)
    if ax >= 1_000_000:
        return f"{x / 1_000_000:.2f} M€".replace(".", ",")
    if ax >= 1_000:
        return f"{x / 1_000:.0f} k€"
    return f"{x:.0f} €"


def _plage_txt(bas: float, cen: float, haut: float) -> str:
    """M128-A3 — une fourchette DÉGÉNÉRÉE (bornes égales après arrondi) s'affiche en UNE
    valeur, jamais « 954 k€ – 954 k€ (médiane 954 k€) ». Sinon : bas – haut (médiane cen)."""
    if bas == haut:
        return _eur(cen)
    return f"{_eur(bas)} – {_eur(haut)} (médiane {_eur(cen)})"


def _quartiles(xs: list[float]) -> tuple[float, float, float]:
    xs = sorted(xs)
    if len(xs) >= 4:
        q1, _m, q3 = statistics.quantiles(xs, n=4)
        return q1, statistics.median(xs), q3
    return (xs[0], statistics.median(xs), xs[-1]) if xs else (0.0, 0.0, 0.0)


def _marche_dynamique(kept: list[dict], q1: float, med: float, q3: float, min_n: int) -> dict:
    """Raffinements marché (DVF) : VOLATILITÉ (dispersion interquartile relative au prix médian)
    + TENDANCE prudente (médiane des ventes récentes vs anciennes). Indicatif, jamais certain :
    la tendance n'est calculée que si l'échantillon le permet, sinon « indéterminée »."""
    vol = round(100 * (q3 - q1) / med) if med else None
    out = {
        "volatilite_pct": vol,
        "volatilite": (None if vol is None else "stable" if vol < 25 else "modérée" if vol <= 50 else "volatile"),
        "tendance_pct": None,
        "tendance": "indéterminée",
    }
    annees = sorted({s["annee"] for s in kept})
    if len(annees) >= 2 and len(kept) >= min_n:
        pivot = statistics.median([s["annee"] for s in kept])
        recent = [s["prix"] for s in kept if s["annee"] >= pivot]
        ancien = [s["prix"] for s in kept if s["annee"] < pivot]
        if len(recent) >= 2 and len(ancien) >= 2:
            mr, ma = statistics.median(recent), statistics.median(ancien)
            if ma:
                tr = round(100 * (mr - ma) / ma)
                out["tendance_pct"] = tr
                # M144 Lot 5.1 — seuil ±2 % (aligné marche_commune) : le mot ne contredit plus le signe.
                out["tendance"] = "hausse" if tr >= 2 else "baisse" if tr <= -2 else "stable"
    return out


# ─── SECTEUR-2 (T1) — méthode DVF secteur « état de l'art », PARTAGÉE (fiche, Mon secteur, Radar) ───
# UN SEUL moteur : `sector_price` (bâti, ici) et `_ref_local` (référence Radar, pige/signaux) tirent
# la MÊME robustification. Trois principes : (1) exclusion des 5 % extrêmes ; (2) segments homogènes
# type × période (années récentes préférées) ; (3) rayon adaptatif jusqu'à n minimum (constante), le
# rayon effectif AFFICHÉ. La distribution avant/après est rendue (transparence de la méthode).
MIN_N_SECTEUR = 8                 # n minimum que le rayon adaptatif cherche à atteindre (= dvf_min_ventes)
RAYONS_SECTEUR_M = (500.0, 1000.0, 1500.0)
PERIODE_SECTEUR_ANS = 5           # segment de période homogène (années récentes) ; élargi si n insuffisant
TRIM_EXTREMES_FRAC = 0.05         # 5 % extrêmes exclus (2,5 % de chaque queue)


def trim_extremes_5pct(prices: list[float]) -> tuple[list[float], float | None, float | None]:
    """Exclut les 5 % de valeurs les plus extrêmes (2,5 % à chaque queue) — robustification d'une
    médiane sectorielle. Sous ~20 ventes, floor(n·2,5 %) = 0 → rien n'est retiré (on ne trime pas
    un petit échantillon). Retourne (gardées, borne_basse, borne_haute) ; bornes None si n trop
    petit pour trimer."""
    xs = sorted(prices)
    n = len(xs)
    k = int(n * (TRIM_EXTREMES_FRAC / 2))
    if k == 0:
        return xs, None, None
    lo, hi = xs[k], xs[n - 1 - k]
    return [x for x in xs if lo <= x <= hi], lo, hi


def distribution_secteur(prices: list[float]) -> dict:
    """Distribution compacte (n + 5 repères) pour rendre l'AVANT / APRÈS d'un échantillon secteur."""
    if not prices:
        return {"n": 0, "min": None, "p25": None, "median": None, "p75": None, "max": None}
    q1, med, q3 = _quartiles(prices)
    return {"n": len(prices), "min": round(min(prices)), "p25": round(q1),
            "median": round(med), "p75": round(q3), "max": round(max(prices))}


def _trim_aberrants(sales: list[dict]) -> tuple[list[dict], list[dict]]:
    """Garde-fou de domaine [1000 ; 12000] €/m² (bon sens réunionnais — sous 1 000 €/m² bâti, c'est
    quasi toujours un artefact DVF : lot annexe, vente familiale) PUIS exclusion des 5 % extrêmes
    (SECTEUR-2 T1). EXPORTS-1 (2.1) : délégué au filtre UNIQUE `marche_service.filtre_ventes`
    (mêmes bornes, même trim — aucun chiffre changé, une implémentation pour les trois chemins).
    Retourne (gardées, écartées AVEC motif — 2.5 : le nuage de l'argumentaire les dessine grisées).

    P2-48 — ÉCART ASSUMÉ avec le Baromètre (`api/moteurs._BAROMETRE_RETENUE`) : là, le €/m² est borné
    [100 ; 12000] (garde-fou anti-ratio-aberrant seulement). Ici on construit un ÉCHANTILLON DE
    COMPARABLES robuste (plancher €/m² serré à 1000). Les deux planchers sont voulus."""
    from .. import marche_service
    return marche_service.filtre_ventes(sales, cle_prix="prix",
                                        bornes=(1000.0, 12000.0), trim_pct=0.05)


def _fiabilite(kept: list[dict], type_label: str, commune_fallback: bool, min_n: int) -> tuple[str, list[str]]:
    n = len(kept)
    if n < min_n:
        return "insuffisant", [f"seulement {n} vente(s) comparable(s) (< {min_n})"]
    annee_max = max(s["annee"] for s in kept)
    q1, _m, q3 = _quartiles([s["prix"] for s in kept])
    raisons: list[str] = []
    niveau = "fiable"
    age = annee_ref() - annee_max
    if age > 3:
        niveau = "fragile"
        raisons.append(f"ventes anciennes (la plus récente : {annee_max}, il y a {age} ans)")
    disp = (q3 / q1) if q1 else 99.0
    if disp > 2.0:
        niveau = "fragile"
        raisons.append(f"forte dispersion des prix (Q3/Q1 = {disp:.1f})")
    if "mixte" in type_label:
        niveau = "fragile"
        raisons.append("appartements insuffisants → repli appartements + maisons (comparable imparfait)")
    if commune_fallback:
        niveau = "fragile"
        raisons.append("rayon élargi à la commune (peu de ventes proches) → prix lissé")
    return niveau, raisons


def _comparables(kept: list[dict], min_n: int, fiabilite: str) -> dict:
    """Décompose le comparable RETENU en neuf (VEFA) vs ancien — pure transparence, sans
    toucher au prix retenu. N'invente aucun écart : une médiane n'est donnée que si son
    sous-échantillon atteint min_n ventes, et l'écart n'est « exploitable » que si les DEUX
    sous-échantillons l'atteignent. Schéma stable (clés toujours présentes) pour API/exports."""
    vefa = [s["prix"] for s in kept if s.get("vefa")]
    ancien = [s["prix"] for s in kept if not s.get("vefa")]
    med_v = round(statistics.median(vefa)) if len(vefa) >= min_n else None
    med_a = round(statistics.median(ancien)) if len(ancien) >= min_n else None
    ecart = round(100 * (med_v / med_a - 1)) if (med_v and med_a) else None
    if not vefa:
        note = "aucune vente VEFA dans le comparable retenu (prix = ancien)"
    elif len(vefa) < min_n:
        note = f"VEFA insuffisant pour comparaison fiable ({len(vefa)} vente(s) < {min_n})"
    elif len(ancien) < min_n:
        note = f"ancien insuffisant pour comparaison fiable ({len(ancien)} vente(s) < {min_n})"
    else:
        note = None
    return {"n_ancien": len(ancien), "mediane_ancien": med_a,
            "n_vefa": len(vefa), "mediane_vefa": med_v,
            "ecart_vefa_ancien_pct": ecart, "exploitable": ecart is not None,
            "note": note, "fiabilite_prix": fiabilite}


# ── FICHE-FIX-2 P2 : échantillon bâti DVF UNIQUE + sélection adaptative COMMUNE ────────────────
# Le « prix de sortie » (sector_price) et la « médiane par type » (reference_locale) construisaient
# leur échantillon différemment (dédoublonnage vs pas, fenêtre récente vs 2021-2025) → 2 365 vs 2 403
# pour le MÊME appartement (§1.4). Les deux tirent désormais du même échantillon et de la même
# sélection — une fonction, une fenêtre, un dédoublonnage (comme ETUDIER-BIEN-2 pour le terrain nu).
def _ventes_bati_dedup(db: Session, parcel_id: int) -> tuple[list[dict], int]:
    """Ventes bâti DVF (appartement/maison, surf ≥ 20 m², valeur > 20 000 €, nature vente) de la
    commune de la parcelle, DÉDOUBLONNÉES par MUTATION RÉELLE (id_mutation géo-DVF : une mutation =
    une vente ; on ne fusionne pas deux ventes distinctes au même prix, fréquent en VEFA). Retourne
    (ventes, n_doublons). Source d'échantillon UNIQUE des chemins prix bâti."""
    rows = db.execute(text(
        "SELECT d.mutation_id AS mid, d.valeur_fonciere AS val, d.surface_reelle_bati AS surf, "
        "  d.valeur_fonciere / d.surface_reelle_bati AS prix, "
        "  CASE WHEN d.type_local ILIKE '%APPARTEMENT%' THEN 'appartement' ELSE 'maison' END AS cat, "
        "  (d.nature_mutation ILIKE '%futur%') AS vefa, "
        "  extract(year FROM d.date_mutation)::int AS annee, "
        "  COALESCE(d.surface_terrain, 0) AS terr, "
        "  round(ST_Distance(d.geom::geography, p.centroid::geography)) AS dist "
        "FROM dvf_mutations d, parcels p "
        "WHERE p.id = :pid AND d.commune = p.commune AND d.surface_reelle_bati >= 20 "
        # MARCHE-UNIQUE-1 (NU-E-035) — on ne retient que la vente de gré à gré et la VEFA (gardée pour
        # la ventilation neuf/ancien de `_comparables`). Avant, `ILIKE '%vente%'` laissait aussi entrer
        # « Vente terrain à bâtir » portant du bâti (31 mutations) ; adjudication / échange /
        # expropriation étaient déjà hors (pas de « vente » dans le libellé) mais on les nomme ici.
        "  AND d.valeur_fonciere > 20000 "
        "  AND d.nature_mutation IN ('Vente', 'Vente en l''état futur d''achèvement') "
        "  AND d.type_local ILIKE ANY(ARRAY['%APPARTEMENT%','%MAISON%'])"),
        {"pid": parcel_id}).mappings().all()
    seen: dict = {}
    sales: list[dict] = []
    for r in rows:
        key = r["mid"] if r["mid"] else (float(r["val"]), float(r["surf"]), int(r["annee"]))
        if key in seen:
            seen[key]["dist"] = min(seen[key]["dist"], float(r["dist"]))
            continue
        d = {"prix": float(r["prix"]), "cat": r["cat"], "annee": int(r["annee"]),
             "dist": float(r["dist"]), "vefa": bool(r["vefa"]),
             "surf": float(r["surf"] or 0), "terr": float(r["terr"] or 0)}
        seen[key] = d
        sales.append(d)
    return sales, len(rows) - len(sales)


def _selection_secteur(sales: list[dict], base_plans: list[tuple], min_n: int) -> tuple | None:
    """Sélection adaptative COMMUNE (SECTEUR-2 T1) : période RÉCENTE (5 ans) préférée puis élargie ;
    au sein d'une période, le premier plan (type × rayon) qui atteint `min_n` après trim des aberrants.
    Retourne (label, kept, ecartees, radius, commune, sub, periode_seg) ou None si aucun plan ne tient."""
    an_recent = annee_ref() - PERIODE_SECTEUR_ANS + 1
    for periode_label, an_min in (("récente", an_recent), ("élargie", 0)):
        for label, cats, r, commune in base_plans:
            sub = [s for s in sales if s["cat"] in cats and s["annee"] >= an_min and (commune or s["dist"] <= r)]
            kept, ecartees = _trim_aberrants(sub)
            if len(kept) >= min_n:
                return (label, kept, ecartees, r, commune, sub, periode_label)
    return None


# ─── ESTIMER-2 (fix/estimer-2, D-2) — LA MÉDIANE PONDÉRÉE, lecteur UNIQUE servi partout ──────────────
# L'audit ESTIMER-AUDIT-1 §4-e a montré que la médiane PONDÉRÉE par la ressemblance (ESTIMER-PRECISION-1)
# était calculée PUIS JETÉE : `comparateur_bien` la remplaçait par la médiane SIMPLE de `reference_locale`
# pour le chiffre servi. Le banc permanent (pige.banc_estimer) a VÉRIFIÉ hors échantillon (sans fuite)
# que la pondérée TIENT son gain (maison 24,7 %→23,0 %, appartement 14,4 %→13,7 % d'écart médian ; part
# à ±20 % en hausse pour les deux, jamais pire). On SERT donc la pondérée, et par UN SEUL calcul :
# `_mediane_ponderee` est appelée par `sector_price` (fiche/Dossier/bilan) ET `reference_locale`
# (Estimer/Radar) sur le MÊME échantillon `kept` → une seule valeur, documents cohérents (0 écart banc).
# Poids = RESSEMBLANCE (distance au centroïde, écart de surface au bien sujet, ancienneté) ; AUCUN
# ré-indexage de dérive (on repondère les prix observés, on n'en invente pas) ; la surface du SUJET est
# INTRINSÈQUE à la parcelle (sa dernière surface bâtie DVF), jamais une saisie utilisateur → le €/m²
# servi ne dépend pas de ce que tape l'utilisateur, fiche == Estimer == PDF.
_POIDS_SERVIS = {
    "appartement": {"h_dist": 500.0, "h_surf": 160.0, "halflife": 2.0, "h_terr": None},
    "maison":      {"h_dist": 900.0, "h_surf": 120.0, "halflife": 4.0, "h_terr": 1500.0},
}
_POIDS_SERVIS_DEFAUT = {"h_dist": 900.0, "h_surf": 120.0, "halflife": 4.0, "h_terr": None}


def _mediane_ponderee(kept: list[dict], subj_surf: float | None, subj_terr: float | None,
                      type_bien: str | None) -> tuple[float, float, float]:
    """(q1, médiane, q3) PONDÉRÉS par la RESSEMBLANCE sur l'échantillon `kept` (sales à prix/dist/annee/
    surf/terr). Poids = distance (noyau gaussien) × écart de surface au sujet × écart de terrain (maison)
    × ancienneté (demi-vie). None de sujet → ce facteur vaut 1. Quantile pondéré = valeur où le poids
    cumulé franchit 25/50/75 %. `kept` est supposé non vide."""
    import math as _m
    par = _POIDS_SERVIS.get(type_bien or "", _POIDS_SERVIS_DEFAUT)
    ref_an = max((s["annee"] for s in kept), default=0)
    is_maison = (type_bien == "maison")
    vw: list[tuple[float, float]] = []
    for s in kept:
        w = 1.0
        hd = par.get("h_dist")
        if hd and isinstance(s.get("dist"), (int, float)):
            w *= _m.exp(-((float(s["dist"]) / hd) ** 2))
        hs = par.get("h_surf")
        if hs and subj_surf and subj_surf > 0 and s.get("surf"):
            w *= _m.exp(-abs(float(s["surf"]) - float(subj_surf)) / hs)
        ht = par.get("h_terr")
        if ht and is_maison and subj_terr and subj_terr > 0 and (s.get("terr") or 0) > 0:
            w *= _m.exp(-abs(float(s["terr"]) - float(subj_terr)) / ht)
        hl = par.get("halflife")
        if hl:
            w *= 0.5 ** (max(0, ref_an - s["annee"]) / hl)
        if not (w > 0) or not _m.isfinite(w):
            w = 1e-12
        vw.append((float(s["prix"]), w))
    vw.sort(key=lambda t: t[0])
    total = sum(w for _, w in vw)
    qs: dict[float, float] = {}
    cum = 0.0
    for v, w in vw:
        cum += w
        for c in (0.25, 0.5, 0.75):
            if c not in qs and cum >= total * c:
                qs[c] = v
    for c in (0.25, 0.5, 0.75):
        qs.setdefault(c, vw[-1][0])
    return qs[0.25], qs[0.5], qs[0.75]


def _surface_terrain_sujet(db: Session, parcel_id: int) -> tuple[float | None, float | None]:
    """Attributs INTRINSÈQUES du bien sujet pour pondérer la ressemblance : sa dernière surface bâtie
    DVF (m²) et sa surface de terrain (contenance/dessin). Déterministes par parcelle → fiche et Estimer
    pondèrent à l'identique. (None, None) si rien."""
    # CHIRURGICAL-FIX-1 (LOT J, complément dvf) — `dvf_mutations_parcelle` republie la MÊME ligne de
    # vente sur plusieurs millésimes (et la duplique) : jusqu'à 327 lignes pour un couple (mutation,
    # parcelle). Un `sum(surface_reelle_bati)` BRUT comptait chaque bâti autant de fois qu'il est répété
    # (mesuré : 1431/16929 parcelles faussées, jusqu'à ×209). On somme donc sur les lignes DÉDOUBLONNÉES
    # (contenu distinct : un lot physique compte une fois, ses copies ne comptent plus).
    row = db.execute(text(
        "SELECT (SELECT sum(sb) FROM ("
        "          SELECT DISTINCT id_mutation, type_local, surface_reelle_bati AS sb, surface_terrain, valeur_fonciere "
        "            FROM dvf_mutations_parcelle "
        "           WHERE id_parcelle = p.idu AND type_local IN ('Maison','Appartement') "
        "             AND date_mutation = (SELECT max(date_mutation) FROM dvf_mutations_parcelle "
        "               WHERE id_parcelle = p.idu AND nature_mutation IN ('Vente','Vente terrain à bâtir'))) d) AS surf, "
        "  COALESCE(p.contenance_m2, p.surface_m2) AS terr "
        "FROM parcels p WHERE p.id = :pid"), {"pid": parcel_id}).mappings().first()
    if not row:
        return None, None
    return (float(row["surf"]) if row["surf"] else None,
            float(row["terr"]) if row["terr"] else None)


def sector_price(db: Session, parcel_id: int, hyp: Hypotheses,
                 type_prioritaire: str | None = None) -> dict:
    """Prix de sortie €/m² HABITABLE, fiabilisé (type prioritaire, rayon adaptatif, aberrants
    exclus, récence, indice de fiabilité).

    FIX-FINAL-1 (NU-A-002 / NU-D-010) — `type_prioritaire` (nature réelle du bien, lue sur la
    dernière mutation DVF comme « Estimer un bien ») force la médiane du BON type :
      · "maison"      → médiane MAISONS seules (secteur puis commune entière), JAMAIS d'appartements
                        empruntés → plus de prix d'appartement imprimé en tête d'un dossier de maison ;
      · "appartement" → médiane appartements seuls (secteur puis commune) ;
      · None          → comportement « prix de sortie » promoteur historique inchangé (appartement,
                        comparable d'un collectif neuf → repli mixte appart+maison → commune).
    Quand le type demandé manque d'effectif jusqu'à la commune, on sert « insuffisant » (honnête),
    on n'emprunte pas l'autre type. Appelé sans `type_prioritaire` par le bilan promoteur et « Mon
    secteur » (inchangés) ; avec, par la tête de fiche / le Dossier (point d'appel `marche_dvf`)."""
    sales, n_dup = _ventes_bati_dedup(db, parcel_id)
    min_n = MIN_N_SECTEUR   # n minimum visé (constante SECTEUR-2 T1 ; = hyp.dvf_min_ventes = 8)

    # SECTEUR-2 (T1) — segments HOMOGÈNES période × type, rayon adaptatif jusqu'à n min.
    tp = type_prioritaire if type_prioritaire in ("maison", "appartement") else None
    if tp:
        # type RÉEL du bien : ce type SEUL, du plus proche à la commune entière (jamais l'autre type).
        base_plans = [(tp, {tp}, r, False) for r in RAYONS_SECTEUR_M] + [(tp, {tp}, 1500.0, True)]
    else:
        # Type : appartement (comparable d'un collectif neuf) → mixte appart+maison → commune entière.
        base_plans = ([("appartement", {"appartement"}, r, False) for r in RAYONS_SECTEUR_M]
                      + [("mixte (appart+maison)", {"appartement", "maison"}, r, False) for r in RAYONS_SECTEUR_M]
                      + [("appartement", {"appartement"}, 1500.0, True),
                         ("mixte (appart+maison)", {"appartement", "maison"}, 1500.0, True)])
    chosen = _selection_secteur(sales, base_plans, min_n)
    if chosen is None:
        # repli du dernier ressort : pour un type demandé, on reste sur CE type (jamais de mélange) ;
        # sinon le mixte historique. Sous le seuil → `fiable: False` plus bas (honnête).
        sub = [s for s in sales if s["cat"] == tp] if tp else sales
        kept, ecartees = _trim_aberrants(sub)
        chosen = (tp or "mixte (appart+maison)", kept, ecartees, 1500.0, True, sub, "élargie")

    label, kept, ecartees, radius, commune, sub, periode_seg = chosen
    # MARCHE-UNIQUE-1 (NU-A-012 / NU-E-030) — la médiane SERVIE (lue comme « Prix ancien médian » par
    # `phrase_prix_ancien`) ne mêle JAMAIS la VEFA (neuf). On retient l'ANCIEN pour toutes les
    # statistiques de tête ; `_comparables` garde l'échantillon COMPLET pour ventiler neuf vs ancien.
    kept_all = kept
    kept = [s for s in kept if not s.get("vefa")]
    nex = len(ecartees)
    niveau, raisons = _fiabilite(kept, label, commune, min_n)
    # Distribution AVANT / APRÈS l'exclusion des 5 % extrêmes (transparence de la méthode T1).
    distribution = {"avant": distribution_secteur([s["prix"] for s in sub]),
                    "apres": distribution_secteur([s["prix"] for s in kept]),
                    "n_exclus_extremes": nex, "n_min_vise": min_n,
                    "periode_segment": periode_seg}
    base = {"type_prix": label, "n": len(kept), "n_exclus": nex, "n_doublons": n_dup,
            "radius_m": radius, "commune_fallback": commune,
            "fiabilite": niveau, "fiabilite_raisons": raisons, "distribution": distribution}
    if not kept:
        return {**base, "fiable": False, "fiabilite": "insuffisant"}
    prices = [s["prix"] for s in kept]
    annees = [s["annee"] for s in kept]
    n_appt = sum(1 for s in kept if s["cat"] == "appartement")
    n_mais = sum(1 for s in kept if s["cat"] == "maison")
    pct_appt = round(100 * n_appt / len(kept))
    # OUTIL-COMMUNES-FIX-12 LOT 4 (ASTRA-9) — « mixte » SEULEMENT si l'échantillon RETENU contient
    # vraiment des maisons ET des appartements. La recherche « mixte (appart+maison) » peut ne réunir
    # que des maisons (Saint-Louis CT0691 : 10 maisons) → on nomme ce qui est retenu, sans mentir sur
    # la composition. On garde la trace que le mixte a été CHERCHÉ (« recherche mixte »).
    type_prix_servi = label
    if label.startswith("mixte"):
        if n_appt > 0 and n_mais > 0:
            type_prix_servi = label                       # vraiment mixte (ex. Saint-Paul CD : 8 m + 4 a)
        elif n_mais > 0 and n_appt == 0:
            type_prix_servi = "maisons (recherche mixte)"
        elif n_appt > 0 and n_mais == 0:
            type_prix_servi = "appartements (recherche mixte)"
    # ESTIMER-2 (D-2) — médiane/quartiles PONDÉRÉS par la ressemblance (lecteur unique `_mediane_ponderee`,
    # même calcul que `reference_locale`), surface/terrain du sujet INTRINSÈQUES → fiche == Estimer == PDF.
    _ssurf, _sterr = _surface_terrain_sujet(db, parcel_id)
    # Le type retenu, pas seulement le type demandé, détermine les poids.
    # Sans type prioritaire, le plan appartement utilisait auparavant les poids génériques.
    type_pondere = "appartement" if n_appt and not n_mais else "maison" if n_mais and not n_appt else None
    q1, med, q3 = _mediane_ponderee(kept, _ssurf, _sterr, type_pondere)
    distribution["methode"] = "quantiles simples non pondérés"
    distribution["prix_retenu"] = {"methode": "médiane pondérée", "q1": round(q1), "median": round(med), "q3": round(q3)}
    return {**base, "type_prix": type_prix_servi, "fiable": niveau != "insuffisant", "pct_appartement": pct_appt,
            "periode": [min(annees), max(annees)],
            "q1": round(q1), "median": round(med), "q3": round(q3),
            "min": round(min(prices)), "max": round(max(prices)),
            # M22-F C9 (additif) : les prix RETENUS, un par vente — la bande de points de
            # l'argumentaire les dessine tels quels (aucune agrégation nouvelle).
            "prix_points": sorted(round(p) for p in prices)[:120],
            # EXPORTS-1 (2.5) : les prix ÉCARTÉS voyagent aussi — le nuage les montre grisés
            # (retenues ET écartées), jamais une disparition muette.
            "prix_points_ecartes": sorted(round(float(e["prix"])) for e in ecartees)[:120],
            **_marche_dynamique(kept, q1, med, q3, min_n),
            "comparables": _comparables(kept_all, min_n, niveau)}


def reference_locale(db: Session, idu: str | None, type_bien: str | None,
                     seuil: int = MIN_N_SECTEUR, return_echantillon: bool = False) -> dict | None:
    """RETOURS-11F M3 — MÉDIANE LOCALE €/m² d'un SEUL type autour de la parcelle. C'est L'AUTRE face
    du moteur de secteur (`sector_price` sert le bâti multi-type du bilan ; celle-ci sert la référence
    mono-type du Radar / de Mon secteur). Les DEUX vivent désormais DANS CE MODULE et partagent la
    MÊME robustification (trim des 5 % extrêmes, rayon adaptatif 500→1500 m jusqu'à `seuil`, MÊMES
    constantes RAYONS_SECTEUR_M / MIN_N_SECTEUR, distribution avant/après). Avant, `pige.signaux.
    _ref_local` réimplémentait la boucle et la requête → deux chemins pour un même chiffre. Ce point
    de calcul est UNIQUE : `_ref_local` n'est plus qu'un délégué. None si pas d'idu, type non bâti,
    ou n < seuil au plus grand rayon (l'appelant replie alors sur la commune)."""
    tl = {"maison": "maison", "appartement": "appartement", "immeuble": "maison"}.get(type_bien or "")
    if not idu or not tl:
        return None
    # FICHE-FIX-2 P2 — MÊME échantillon (requête + dédoublonnage par mutation) + MÊME sélection
    # (fenêtre récente préférée, rayon adaptatif, trim des aberrants) que `sector_price`. Avant, cette
    # médiane lisait dvf_mutations SANS dédoublonnage et sur 2021-2025 non borné → 2 403 (43 ventes)
    # là où le prix de sortie servait 2 365 (34) pour le MÊME appartement. Désormais, pour un type
    # donné, « médiane par type » == « prix de sortie » (§1.4). Pas de repli commune ici : None au
    # bout du rayon → l'appelant (pige/Radar) replie sur la médiane commune, contrat inchangé.
    pid = db.execute(text("SELECT id FROM parcels WHERE idu = :idu"), {"idu": idu}).scalar()
    if pid is None:
        return None
    n_min = max(int(seuil), MIN_N_SECTEUR)
    sales, _n_dup = _ventes_bati_dedup(db, int(pid))
    mono_plans = [(tl, {tl}, r, False) for r in RAYONS_SECTEUR_M]
    chosen = _selection_secteur(sales, mono_plans, n_min)
    if chosen is None:
        return None
    _label, kept, _ecartees, radius, _commune, sub, _periode = chosen
    # MARCHE-UNIQUE-1 (NU-A-012 / NU-E-030) — référence ANCIEN de secteur : la VEFA (neuf) sort de la
    # médiane servie (le neuf a son point unique, `mediane_neuf_commune`). None si plus rien sous le seuil.
    kept = [s for s in kept if not s.get("vefa")]
    if len(kept) < n_min:
        return None
    prices = [s["prix"] for s in kept]
    annees = [s["annee"] for s in kept]
    # CHASSE-DONNEES-FIX-1 (suite 2, E-73) — la médiane locale porte la PÉRIODE réelle (min–max),
    # plus la seule année la plus récente : la médiane est calculée sur ~5 ans (2021–2025), afficher
    # « 2025 » laissait croire à une médiane d'une seule année (comme signaux.py _periode_annees).
    _mill = (f"{min(annees)}–{max(annees)}" if annees and min(annees) != max(annees)
             else (str(max(annees)) if annees else None))
    # ESTIMER-2 (D-2) — médiane/quartiles PONDÉRÉS par la ressemblance (lecteur UNIQUE `_mediane_ponderee`,
    # le MÊME calcul que `sector_price`), sur l'échantillon mono-type `kept`. La pondérée est désormais
    # SERVIE (plus calculée-puis-jetée) : l'Estimer (via comparateur_bien → reference_locale) et la carte
    # Marché de la fiche lisent cette valeur unique. Surface/terrain du sujet intrinsèques (déterministes).
    _ssurf, _sterr = _surface_terrain_sujet(db, int(pid))
    _q1w, _medw, _q3w = _mediane_ponderee(kept, _ssurf, _sterr, tl)
    out = {"eur_m2": float(_medw), "n": len(kept), "methode": "médiane pondérée",
            "millesime": _mill,
            "perimetre": f"{'maisons' if tl == 'maison' else 'appartements'} · {int(radius)} m autour de la parcelle",
            "meme_type": True, "locale": True, "rayon_m": int(radius),
            "distribution": {"methode": "quantiles simples non pondérés",
                             "prix_retenu": {"methode": "médiane pondérée", "q1": round(_q1w), "median": round(_medw), "q3": round(_q3w)},
                             "avant": distribution_secteur([s["prix"] for s in sub]),
                             "apres": distribution_secteur(prices),
                             "n_exclus_extremes": len(sub) - len(kept), "n_min_vise": n_min}}
    if return_echantillon:
        # CHASSE-FIX-1 (B-3 / MARCHE-UNIQUE) — expose les quartiles (pondérés, MÊME calcul) et la période ;
        # l'Estimer sert EXACTEMENT la médiane/quartiles de ce point de calcul unique.
        out["q1"] = round(_q1w)
        out["q3"] = round(_q3w)
        out["periode"] = [min(annees), max(annees)] if annees else None
    return out


# ── POINT DE RÉSOLUTION PARTAGÉ du prix de sortie neuf (mandat prix sortie consommateurs) ──────
def resolve_prix_sortie_servi(session: Session, parcel_id: int, secteur: str | None = None) -> dict:
    """UN SEUL chemin pour le prix de sortie NEUF servi — cœur (fiche) ET les 6 consommateurs
    (Copilote, Rapport de potentiel, Explication IA, Banquier, Argumentaire, calculette). Décision
    Vic 28/07/2026 : plus jamais de `sector_price` (prix de l'EXISTANT) comme prix de sortie d'un
    bilan NEUF. Préséance dans `resolve_prix_neuf_marche` (override bassin DVF-sourcé > dvf secteur
    local > dvf commune local > repli île > non calculable social-dominant).

    Renvoie {prix, niveau, n, label, motif, non_calculable, repli_ile}. Si `motif` (commune
    social-dominante) : la parcelle est SERVIE avec la mention, jamais écartée (comportement M26-A).
    `secteur` (bassin PLU) peut être fourni si l'appelant l'a déjà résolu (évite une requête)."""
    from . import bilan_params as bpmod
    from ..ingestion.dvf_prix_neuf import resolve_prix_neuf_marche, niveau_prix_label
    if secteur is None:
        from .db import parcel_context
        from .zonage import resolve_zone
        ctx = parcel_context(session, parcel_id)
        rules = resolve_zone(ctx.zone, ctx.commune) if ctx and ctx.zone else None
        secteur = (rules.bassin if rules else None) or "Saint-Paul"
    prix, niveau, n, motif = resolve_prix_neuf_marche(
        session, parcel_id, bpmod.resolve(session, secteur).get("prix_m2_neuf"))
    return {"prix": prix, "niveau": niveau, "n": n, "motif": motif,
            "non_calculable": motif is not None,
            "repli_ile": niveau in ("ile_validee", "ile_sans_operation"),
            "label": None if motif is not None else niveau_prix_label(niveau, n)}


def contexte_bilan_servi(session: Session, parcel_id: int, fz=None) -> dict | None:
    """OUT-COMPARER-009 — le CONTEXTE calibré du bilan SERVI de Comparer (secteur, prix de sortie neuf,
    hypothèses calibrées `base_params`, contexte éco mixité/pluvial/VRD, `hyp` commune). Centralise ICI
    (lecteur autorisé des champs `logements_au_sol`/`logements_sous_sol`) la construction du contexte,
    pour que la Calculette parte EXACTEMENT des mêmes hypothèses que Comparer sans lire ces champs
    ailleurs. Renvoie None si la parcelle n'est pas constructible."""
    from .db import parcel_faisabilite
    from .zonage import resolve_zone
    from .engine import Hypotheses
    from . import bilan_params as bpmod
    fz = fz or parcel_faisabilite(session, parcel_id)
    if not fz or not fz[1].constructible:
        return None
    ctx, f = fz
    fr = f.fourchette or {}
    rules = resolve_zone(ctx.zone, ctx.commune) if ctx.zone else None
    secteur = (rules.bassin if rules else None) or "Saint-Paul"
    hyp = Hypotheses.charger(ctx.commune)
    ps = resolve_prix_sortie_servi(session, parcel_id, secteur)
    logements_est = max((fr.get("logements_au_sol") or (0, 0))[1],
                        (fr.get("logements_sous_sol") or (0, 0))[1])
    eco = dict(ctx.prescriptions_eco)
    eco.update({"sdp_max_m2": fr.get("surface_plancher_m2"), "logements_estimes": logements_est,
                "terrain_m2": ctx.surface_m2, "pente_pct": ctx.contraintes.pente_pct,
                "niveaux_max": fr.get("niveaux_max"),
                "zone_mixite": _zone_mixite_regle(ctx.commune, ctx.zone, rules),
                # OUTIL-ASSEMBLAGE-FIX-4 (LOT 3) commune servie (source affichée) ; (LOT 2) exemption ZAC
                # Savane des Tamarins sur la géographie = zone AU3st (et elle seule).
                "commune": ctx.commune,
                "zac_mixite_exclue": _zac_savane_tamarins(ctx.commune, ctx.zone),
                # OUTIL-ASSEMBLAGE-FIX-5 (LOT 1) — zones U4a/U4b/U4c : exclusion ZAC Marie Caze / Sans Souci
                # NON exemptable (pas de périmètre dans le zonage) → avertissement sur les déclenchées.
                "zac_avert_u4": _zac_marie_caze_sans_souci(ctx.commune, ctx.zone),
                "places_par_logt": (rules.places_par_logement() if rules else None)})
    # OUTIL-ASSEMBLAGE-FIX-5 (LOT 2) — Usdu : page de mixité du LIVRET rattaché par la géographie
    # (la zone n'a pas de numéro de livret dans son nom) ; aucune page si rattachement à cheval.
    if (ctx.commune or "").strip().lower().startswith("saint-paul") and (ctx.zone or "").strip() == "Usdu":
        eco["zone_mixite"] = {"article": None, "page": _usdu_livret_page(session, parcel_id),
                              "page_pdf": None, "seuil_logements": None, "quota_pct": None,
                              "produits": None, "citation": None}
    bp = {k: r["value"] for k, r in bpmod.resolve(session, secteur).items()}
    bp["prix_m2_neuf"] = ps["prix"]
    return {"secteur": secteur, "hyp": hyp, "ps": ps, "eco": eco, "base_params": bp}


def compute_bilan_servi(session: Session, parcel_id: int, fz=None) -> tuple["Bilan | None", dict | None]:
    """LE bilan promoteur SERVI pour une parcelle — SOURCE UNIQUE partagée par le cœur (fiche), le
    Banquier, l'Argumentaire et le Rapport de potentiel. Garantit une charge COHÉRENTE À L'EURO entre
    tous les écrans (mandat prix sortie consommateurs, Vic 28/07/2026) : même capacité, mêmes
    hypothèses résolues par secteur (VRD, honoraires, marge), même prix de sortie neuf, même
    contexte éco (mixité/pluvial). Renvoie (Bilan | None, info_prix_sortie). Non calculable
    (commune social-dominante) → Bilan(fiable=False) SERVI avec la mention, jamais None écarté."""
    from .db import parcel_faisabilite
    from .zonage import resolve_zone
    from .engine import Hypotheses
    from . import bilan_params as bpmod
    fz = fz or parcel_faisabilite(session, parcel_id)
    if not fz or not fz[1].constructible:
        return None, None
    ctx, f = fz
    fr = f.fourchette or {}
    shab = fr.get("shab_vendable_m2")
    if not shab:
        return None, None
    hyp = Hypotheses.charger(ctx.commune)   # M-N P1-13 : hypothèses de la COMMUNE servie (mixité, coûts)
    rules = resolve_zone(ctx.zone, ctx.commune) if ctx.zone else None
    secteur = (rules.bassin if rules else None) or "Saint-Paul"
    ps = resolve_prix_sortie_servi(session, parcel_id, secteur)
    if ps["non_calculable"]:
        return Bilan(False, "non_calculable", ps["motif"], None, None, None,
                     avertissements=[ps["motif"]], bandeau=ps["motif"]), ps
    logements_est = max((fr.get("logements_au_sol") or (0, 0))[1],
                        (fr.get("logements_sous_sol") or (0, 0))[1])
    eco = dict(ctx.prescriptions_eco)
    eco.update({"sdp_max_m2": fr.get("surface_plancher_m2"), "logements_estimes": logements_est,
                "terrain_m2": ctx.surface_m2, "pente_pct": ctx.contraintes.pente_pct,
                # COMPARER-2 §2 — pour l'emprise aménagée de la VRD (empreinte au sol + stationnement)
                "niveaux_max": fr.get("niveaux_max"),
                # OUTIL-ASSEMBLAGE-FIX-3 — règle de mixité de la ZONE (page par livret + obligation de
                # zone type Saint-Denis Uavap). Source unique lue par `_clause_mixite`.
                "zone_mixite": _zone_mixite_regle(ctx.commune, ctx.zone, rules),
                # OUTIL-ASSEMBLAGE-FIX-4 (LOT 3) commune servie (source affichée) ; (LOT 2) exemption ZAC
                # Savane des Tamarins sur la géographie = zone AU3st (et elle seule).
                "commune": ctx.commune,
                "zac_mixite_exclue": _zac_savane_tamarins(ctx.commune, ctx.zone),
                # OUTIL-ASSEMBLAGE-FIX-5 (LOT 1) — zones U4a/U4b/U4c : exclusion ZAC Marie Caze / Sans Souci
                # NON exemptable (pas de périmètre dans le zonage) → avertissement sur les déclenchées.
                "zac_avert_u4": _zac_marie_caze_sans_souci(ctx.commune, ctx.zone),
                "places_par_logt": (rules.places_par_logement() if rules else None)})
    # OUTIL-ASSEMBLAGE-FIX-5 (LOT 2) — Usdu : page de mixité du LIVRET rattaché par la géographie
    # (la zone n'a pas de numéro de livret dans son nom) ; aucune page si rattachement à cheval.
    if (ctx.commune or "").strip().lower().startswith("saint-paul") and (ctx.zone or "").strip() == "Usdu":
        eco["zone_mixite"] = {"article": None, "page": _usdu_livret_page(session, parcel_id),
                              "page_pdf": None, "seuil_logements": None, "quota_pct": None,
                              "produits": None, "citation": None}
    bp = {k: r["value"] for k, r in bpmod.resolve(session, secteur).items()}
    bp["prix_m2_neuf"] = ps["prix"]
    b = compute_bilan(float(shab), float(ctx.surface_m2 or 0),
                      sector_price(session, parcel_id, hyp), hyp, contexte_eco=eco,
                      bilan_params=bp, prix_neuf=ps)   # M-N P2-47 : fiabilité/dispo du bilan = prix NEUF
    return b, ps


def _zone_mixite_regle(commune: str | None, zone: str | None, rules) -> dict | None:
    """OUTIL-ASSEMBLAGE-FIX-3 (LOT 2/3) — la clause de mixité de la ZONE de la parcelle, lue du YAML
    calibré (transcrit du PDF officiel), pour (a) citer la PAGE de SA zone, pas une page commune-wide
    (le règlement de Saint-Paul répète l'Art. 2 par livret de bassin : U1 p. 14, U3/AU3 p. 106…), et
    (b) armer l'obligation de ZONE là où il n'y a pas de secteur SMS (Saint-Denis Uavap.2, p. 27 :
    « 30 logements collectif et plus → 15 % social »).

    Priorité au leaf `mixite:` calibré (`rules.mixite`) ; repli sur la sous-destination `logement` (où
    vit la clause pour les zones sans leaf, ex. AU3c p. 106). Renvoie {article, page, page_pdf,
    seuil_logements, quota_pct, produits, citation} ou None."""
    import re as _re

    def _page(citation, page_pdf):
        m = _re.search(r"pp?\.\s*\d+(?:\s*[-–]\s*\d+)?", str(citation or ""))
        if m:
            return m.group(0)
        return f"p. {int(page_pdf)}" if isinstance(page_pdf, (int, float)) and page_pdf else None

    def _ok(leaf):
        return isinstance(leaf, dict) and (leaf.get("page_pdf") or leaf.get("article")) \
            and leaf.get("statut", "valide") != "propose"

    leaf = None
    # 1) leaf `mixite:` de resolve_zone (plu_zonage) — forme Saint-Paul (seuil_m2), page par livret.
    m = getattr(rules, "mixite", None)
    if _ok(m):
        leaf = m
    # 2) leaf `regles.mixite` des destinations (plu_destinations) — forme Saint-Denis (seuil_logements,
    #    quota), ABSENTE de plu_zonage. On la préfère si elle porte un seuil_logements (obligation de
    #    zone au nombre de logements) ou s'il n'y a pas de leaf plu_zonage.
    if commune and zone:
        try:
            from ..plu import destinations as D
            doc = D._doc(commune)
            if doc:
                _, entry = D._zone_entry(doc, zone)
                dm = ((entry or {}).get("regles") or {}).get("mixite")
                if _ok(dm) and (dm.get("seuil_logements") or not leaf):
                    leaf = dm
                if not leaf:   # 3) repli : la clause vit dans la sous-destination logement (ex. AU3c p.106)
                    log = ((entry or {}).get("sous_destinations") or {}).get("logement") or {}
                    if (log.get("article") or log.get("page_pdf")) \
                            and "mixit" in (str(log.get("condition")) + str(log.get("citation"))).lower():
                        leaf = log
        except Exception:  # noqa: BLE001 — l'absence de transcription ne casse pas le bilan
            pass
    # OUTIL-ASSEMBLAGE-FIX-4 (LOT 1) — à Saint-Paul, l'Art. 2 de mixité est RÉPÉTÉ à l'identique dans
    # chaque livret de bassin de vie, à une page connue (vérifiée au PDF 97415). La page AFFICHÉE vient
    # donc du LIVRET de la zone (chiffre après U/AU : 1→pp.14-15, 2→p.67, 3→pp.106-107, 4→p.168, 5→p.214,
    # 6→p.274), MÊME pour les zones « sans leaf » (armées par un secteur SMS) — fin du repli commune-wide
    # « pp. 14-15 ». Si la zone n'appartient à aucun des 6 livrets (N/A/Usdu…), aucune page n'est citée.
    _sp = bool(commune) and (commune or "").strip().lower().startswith("saint-paul")
    sp_page = _saint_paul_mixite_page(zone) if _sp else None
    if not _ok(leaf) and not sp_page:
        return None
    if _ok(leaf):
        # Saint-Paul : la page du livret FAIT AUTORITÉ (page de l'Art. 2, pas celle d'une sous-destination) ;
        # ailleurs (Saint-Denis…) : la page du leaf (ex. Uavap.2 p. 27).
        page = sp_page if _sp else _page(leaf.get("citation"), leaf.get("page_pdf"))
        return {"article": leaf.get("article"), "page": page,
                "page_pdf": leaf.get("page_pdf"), "seuil_logements": leaf.get("seuil_logements"),
                "quota_pct": leaf.get("quota_pct"), "produits": leaf.get("produits"),
                "citation": leaf.get("citation")}
    # Saint-Paul sans leaf (zone armée par un secteur SMS) : page du livret seule ; l'article reste
    # l'Art. 2 commune-wide (repli `hyp.mixite_article`), ce qui est le règlement de Saint-Paul.
    return {"article": None, "page": sp_page, "page_pdf": None, "seuil_logements": None,
            "quota_pct": None, "produits": None, "citation": None}


#: OUTIL-ASSEMBLAGE-FIX-4 (LOT 1) — page de l'Art. 2 de mixité par LIVRET de bassin de vie de Saint-Paul,
#: VÉRIFIÉE dans le PDF officiel 97415_reglement_20251217 : livret 1 (Saint-Paul centre) la clause couvre
#: pp. 14-15 ; livret 2 (Saint-Gilles) p. 67 ; livret 3 (Plateau Caillou) pp. 106-107 ; livret 4 (La
#: Plaine – Bois de Nèfles) p. 168 ; livret 5 (La Saline) p. 214 ; livret 6 (Guillaume) p. 274.
_SP_LIVRET_PAGE = {1: "pp. 14-15", 2: "p. 67", 3: "pp. 106-107", 4: "p. 168", 5: "p. 214", 6: "p. 274"}


def _saint_paul_mixite_page(zone: str | None) -> str | None:
    """Page de l'Art. 2 de mixité du LIVRET de la zone de Saint-Paul (le chiffre après U/AU donne le
    bassin de vie). None si la zone n'est dans aucun des 6 livrets (N/A/Usdu…) → aucune page citée."""
    import re as _re
    m = _re.match(r"^A?U([1-6])", (zone or "").strip())
    return _SP_LIVRET_PAGE.get(int(m.group(1))) if m else None


def _zac_savane_tamarins(commune: str | None, zone: str | None) -> bool:
    """OUTIL-ASSEMBLAGE-FIX-9 (LOT 3) — exemption automatique RETIRÉE (décision Vic). Aucun périmètre
    officiel de la ZAC Savane des Tamarins n'existe en base (spatial_layers : que des POI « Tamarins »,
    aucune géométrie de ZAC). Assimiler le LIBELLÉ `AU3st` au périmètre de la ZAC n'est pas prouvé ; de
    plus AU3st est une zone à urbaniser FERMÉE (règlement 97415 p. 158 : « ouverture conditionnée à une
    modification du PLU ») — sans capacité, donc sans clause de mixité à exempter. L'exemption ne s'arme
    plus (`False` partout) ; si un périmètre officiel est un jour publié, l'exempter sur CETTE géométrie."""
    return False


#: OUTIL-ASSEMBLAGE-FIX-5 (LOT 1) — zones du livret 4 (La Plaine – Bois de Nèfles, Art. 2 PDF pp.168-169)
#: dont le texte exclut la clause dans « la ZAC Marie Caze et la ZAC Sans Souci … calculé à l'échelle de
#: l'opération ». Contrairement à Savane des Tamarins (= zone AU3st), AUCUNE de ces deux ZAC n'a de zone
#: ni de secteur dédié dans le zonage : Marie Caze n'existe que comme OAP 4.2 (orientation, pas une zone),
#: Sans Souci n'a aucun périmètre. On ne peut donc pas exempter sur la géographie → les parcelles
#: DÉCLENCHÉES de ces zones portent un avertissement nommé (décision Vic, zonage strict).
_SP_ZAC_AVERT_ZONES = {"U4a", "U4b", "U4c"}


def _zac_marie_caze_sans_souci(commune: str | None, zone: str | None) -> bool:
    return (bool(commune) and (commune or "").strip().lower().startswith("saint-paul")
            and (zone or "").strip() in _SP_ZAC_AVERT_ZONES)


#: OUTIL-ASSEMBLAGE-FIX-6 (LOT 4) — texte UNIQUE de l'avertissement d'exclusion ZAC Marie Caze / Sans
#: Souci, partagé par `compute_bilan` (liste d'avertissements du bilan) et `mixite_pour_programme`, et
#: embarqué dans le dict `mixite` (`avertissements`) pour voyager jusqu'à l'Assemblage (assemblage.py:433).
_AVERT_ZAC_MARIE_CAZE = (
    "Exclusion ZAC possible — le règlement de la zone (Art. 2, p. 168-169) exclut cette "
    "obligation dans la ZAC Marie Caze et la ZAC Sans Souci (programme de logements aidés "
    "calculé à l'échelle de l'opération). Le périmètre de ces ZAC n'est pas disponible dans le "
    "zonage (Marie Caze n'existe que comme OAP 4.2, Sans Souci n'a aucun périmètre publié) : si "
    "cette parcelle est incluse dans l'une d'elles, l'obligation ne s'applique pas — à vérifier "
    "auprès de la commune.")


#: OUTIL-ASSEMBLAGE-FIX-5 (LOT 2) — marge de rattachement d'une parcelle Usdu à un livret : si une 2e zone
#: d'un AUTRE livret est à moins de cette distance de la plus proche, la parcelle est à cheval entre deux
#: bassins → rattachement écarté (aucune page citée).
_USDU_MARGE_M = 50.0


def _usdu_livret_page(session, parcel_id: int) -> str | None:
    """OUTIL-ASSEMBLAGE-FIX-5 (LOT 2) — la zone « Usdu » de Saint-Paul est répétée dans plusieurs livrets
    de bassin (articles Usdu relevés pp. 139/200/246/306) et son nom ne porte pas de numéro de livret. On
    rattache la parcelle à son bassin via la zone à livret (U1-6/AU1-6) la PLUS PROCHE (polygones
    plu_gpu_zone) et on cite la page de mixité de CE livret. Rattachement ÉCARTÉ (→ aucune page) si la
    parcelle est à cheval entre deux livrets (2e livret distinct à moins de `_USDU_MARGE_M`)."""
    from sqlalchemy import text as _t
    rows = session.execute(_t(
        """
        WITH liv AS (
          SELECT geom_2975 g, substring(attrs->>'libelle' from '^A?U([1-6])')::int AS livret
          FROM spatial_layers
          WHERE kind='plu_gpu_zone' AND commune='Saint-Paul' AND attrs->>'libelle' ~ '^A?U[1-6]'
        ), p AS (SELECT geom_2975 g FROM parcels WHERE id = :pid)
        SELECT liv.livret, min(ST_Distance(p.g, liv.g)) AS d
        FROM liv, p GROUP BY liv.livret ORDER BY d
        """), {"pid": parcel_id}).all()
    if not rows or rows[0].livret is None:
        return None
    if len(rows) >= 2 and (rows[1].d - rows[0].d) < _USDU_MARGE_M:   # à cheval entre deux livrets
        return None
    return _SP_LIVRET_PAGE.get(rows[0].livret)


def _clause_mixite(eco: dict, hyp: Hypotheses) -> dict:
    """Déclenchement de la clause de mixité (Art. 2 règlement PLU) selon le PROGRAMME estimé.

    OUTIL-ASSEMBLAGE-FIX-1 (LOT 3) — deux régimes selon que la commune DÉCLARE un seuil HAUT
    (`mixite_sdp_seuil_haut_m2` ; Saint-Paul : 1 800 m²) :

    · commune à RÉGIME À BANDES (seuil haut présent) — le déclenchement porte sur le PROGRAMME
      RÉELLEMENT CHIFFRÉ (`sdp_programme_m2` = surface vendable ÷ rendement), JAMAIS le gabarit
      théorique. `regime = "plein"` si programme ≥ seuil haut (ou logements/terrain au-dessus de leur
      seuil) → quota LLS pondéré ; `regime = "intermediaire"` si seuil bas ≤ programme < seuil haut →
      accession sociale admise, quota au nombre de logements (NON chiffré, faute de calibrage : on ne
      fabrique pas de prix) ; sinon non déclenchée.
    · autre commune (pas de seuil haut) — comportement HISTORIQUE INCHANGÉ : déclenchement sur le
      gabarit (`sdp_max_m2`), régime `plein`, logique OU du texte (SDP OU logements OU terrain).
    """
    sdp_gabarit = float(eco.get("sdp_max_m2") or 0.0)
    sdp_prog = float(eco.get("sdp_programme_m2") or 0.0)
    # OUTIL-ASSEMBLAGE-FIX-6 (LOT 2) — pour le SEUIL de mixité (20/30 logts), le nombre de logements est
    # celui du programme ENTIER (somme des portions, canal `logements_mixite` posé par l'assemblage) ;
    # à défaut, l'estimé de la parcelle. Ce canal NE touche PAS le stationnement/VRD (qui lit
    # `logements_estimes`) : la correction du seuil reste sans effet sur le coût (euro-neutre hors régime).
    logements = float(eco.get("logements_mixite") or eco.get("logements_estimes") or 0.0)
    terrain = float(eco.get("terrain_m2") or 0.0)
    s_sdp = float(hyp.mixite_sdp_seuil_m2)
    s_log = float(hyp.mixite_logements_seuil)
    s_ter = float(hyp.mixite_terrain_seuil_m2)
    s_haut = float(getattr(hyp, "mixite_sdp_seuil_haut_m2", 0.0) or 0.0)
    # OUTIL-ASSEMBLAGE-FIX-3/4 (LOT 2/1) — la citation AFFICHÉE (article + page) vient de la ZONE de la
    # parcelle (`eco["zone_mixite"]`, page du LIVRET à Saint-Paul, vérifiée au PDF). FIX-4 LOT 1 : PLUS de
    # repli `hyp.mixite_page` (« pp. 14-15 » commune-wide) — si la zone n'a pas de page connue, on n'en
    # cite AUCUNE plutôt qu'une fausse. L'article garde le repli commune (Art. 2 de la commune servie).
    _zm = eco.get("zone_mixite") or {}
    _commune = eco.get("commune")
    _art = _zm.get("article") or getattr(hyp, "mixite_article", None)
    _page = _zm.get("page")   # FIX-4 LOT 1 — aucune page inventée (fin du repli commune-wide « pp. 14-15 »)
    _quota = float(hyp.pct_lls) if hyp.pct_lls else None
    # OUTIL-ASSEMBLAGE-FIX-4 (LOT 3) — la source AFFICHÉE cite le règlement de SA commune. Une obligation
    # de ZONE (Saint-Denis : `seuil_logements` + article) cite « Règlement du PLU de {commune} — {article} »,
    # jamais le barème « par défaut (Saint-Paul) » d'une autre commune.
    if _zm.get("seuil_logements") and _zm.get("article"):
        _src = (f"Règlement du PLU de {_commune} — {_zm['article']}" if _commune
                else f"Règlement du PLU — {_zm['article']}")
    else:
        _src = hyp.mixite_source_ref

    def _rc(declenchee, regime, critere, detail, produits=None, quota=None):
        """Construit le verdict + la citation AFFICHÉE (article/page/quota/produits/source)."""
        return {"declenchee": declenchee, "regime": regime, "critere": critere, "detail": detail,
                "quota_pct": ((quota if quota is not None else _quota) if declenchee else None),
                "produits": (produits if declenchee else None),
                "article": _art, "page": _page, "source": _src}

    # OUTIL-ASSEMBLAGE-FIX-3 (LOT 3) — obligation de mixité portée par la ZONE (pas par un secteur SMS),
    # forme « nombre de logements » : Saint-Denis Uavap.2 (p. 27) « 30 logements collectif et plus →
    # 15 % de logements sociaux et/ou intermédiaires », + 6 zones sœurs. Déclenchée sur le PROGRAMME
    # chiffré (`logements_estimes`). Prix social non calibré pour ces communes → résultat en BORNE HAUTE
    # (CA au prix marché, obligation non chiffrée), traité comme « intermediaire » au cœur du bilan.
    if _zm.get("seuil_logements"):
        s_log_zone = float(_zm["seuil_logements"])
        q_zone = _zm.get("quota_pct")
        prod_zone = "logements sociaux et/ou intermédiaires"
        if logements >= s_log_zone:
            return _rc(True, "intermediaire",
                       f"{logements:.0f} logements ≥ {s_log_zone:.0f} (habitat collectif)",
                       f"opération d'habitat collectif de ~{logements:.0f} logements ≥ {s_log_zone:.0f} : "
                       f"{q_zone:.0f} % de logements sociaux et/ou intermédiaires imposés" if q_zone else
                       f"opération d'habitat collectif de ~{logements:.0f} logements ≥ {s_log_zone:.0f}",
                       produits=prod_zone, quota=(float(q_zone) if q_zone else None))
        return _rc(False, None, None,
                   f"programme de ~{logements:.0f} logements < seuil {s_log_zone:.0f} (habitat collectif)")

    if s_haut > 0:   # régime À BANDES (Saint-Paul) — déclenchement sur le PROGRAMME chiffré
        # OUTIL-ASSEMBLAGE-FIX-4 (LOT 2) — exemption ZAC Savane des Tamarins (Art. 2, PDF p. 107 : « Ces
        # dispositions ne s'appliquent pas dans la ZAC Savane des Tamarins où le programme de logements
        # aidés est calculé à l'échelle de l'opération »). Armée pour la zone AU3st (périmètre de la ZAC,
        # 156 parcelles) par les context builders — et elle seule. La citation (article/page) suit le livret.
        if eco.get("zac_mixite_exclue"):
            _cite = ", ".join(x for x in (_art, _page) if x)
            # OUTIL-ASSEMBLAGE-FIX-5 (LOT 3) — le règlement (p. 107) pose que la ZAC a son PROPRE programme
            # de logements aidés, calculé à l'échelle de l'opération ; aucun pourcentage propre n'est fixé
            # dans les pièces disponibles (pas de dossier ZAC ni d'OAP « Savane ») → non chiffré ici.
            return _rc(False, None, None,
                       f"ZAC Savane des Tamarins — clause générale non applicable"
                       f"{(' (' + _cite + ')') if _cite else ''} : la ZAC a son PROPRE programme de "
                       "logements aidés, calculé à l'échelle de l'opération — non chiffré ici.")
        # OUTIL-ASSEMBLAGE-FIX-6 (LOT 2) — l'Art. 2 (PDF Saint-Paul pp. 106-107) code TROIS déclencheurs,
        # dans cet ORDRE de priorité (le plus exigeant d'abord) :
        #   · SDP du programme de logements ≥ 1 800 m² → « un minimum de 30 % … affecté à des logements
        #     aidés de type logements locatifs sociaux (LLTS, LLS, PLS) … du total de la SDP affecté aux
        #     logements ». C'est du LOCATIF SOCIAL (pas d'accession) — l'exigence la plus forte. La
        #     disposition « terrain > 6 000 m² » ne la RETIRE pas (audit bloquant 3) : on la teste AVANT.
        #   · terrain d'habitation > 6 000 m² (SDP < 1 800) → « 30 % du nombre de logements … soit LLTS/
        #     LLS/PLS, soit logements collectifs en accession sociale (PTZ/PSLA) ».
        #   · SDP ∈ [1 500 ; 1 800[ OU programme ≥ 20 logements → « 30 % du nombre de logements … soit
        #     logements aidés (LLTS/LLS/PLS), soit accession sociale (PTZ/PSLA) ».
        # Les deux premiers restent en régime PLEIN (décote conservée — l'audit la valide) ; seul le
        # LIBELLÉ change (il reprend les termes du texte). Le 3ᵉ reste INTERMÉDIAIRE (quota non chiffré).
        if sdp_prog >= s_haut:
            return _rc(True, "plein", f"programme {sdp_prog:.0f} m² ≥ {s_haut:.0f} m²",
                       f"programme de logements chiffré ~{sdp_prog:.0f} m² ≥ {s_haut:.0f} m² : minimum "
                       f"30 % de la SDP logements en logements locatifs sociaux (LLTS, LLS, PLS)",
                       produits="logements locatifs sociaux (LLTS, LLS, PLS)")
        if terrain > s_ter:
            return _rc(True, "plein", f"terrain {terrain:.0f} m² > {s_ter:.0f} m²",
                       f"terrain d'habitation ~{terrain:.0f} m² > {s_ter:.0f} m² : 30 % du nombre de "
                       f"logements en logements locatifs sociaux (LLTS, LLS, PLS) ou accession sociale "
                       f"collective (PTZ, PSLA)",
                       produits="logements locatifs sociaux (LLTS, LLS, PLS) ou accession sociale "
                                "collective (PTZ, PSLA)")
        if sdp_prog >= s_sdp:
            return _rc(True, "intermediaire",
                       f"programme {sdp_prog:.0f} m² dans la bande {s_sdp:.0f}–{s_haut:.0f} m²",
                       f"programme chiffré ~{sdp_prog:.0f} m² dans la bande {s_sdp:.0f}–{s_haut:.0f} m² : "
                       "accession sociale admise, quota au nombre de logements",
                       produits="logements aidés (LLTS, LLS, PLS) ou accession sociale (PTZ, PSLA)")
        if logements >= s_log:
            return _rc(True, "intermediaire",
                       f"{logements:.0f} logements ≥ {s_log:.0f} (SDP < {s_haut:.0f} m²)",
                       f"programme de ~{logements:.0f} logements ≥ {s_log:.0f} (programme {sdp_prog:.0f} m² "
                       f"< {s_haut:.0f} m²) : accession sociale admise, quota au nombre de logements",
                       produits="logements aidés (LLTS, LLS, PLS) ou accession sociale (PTZ, PSLA)")
        return _rc(False, None, None,
                   f"programme chiffré ~{sdp_prog:.0f} m² < seuil bas {s_sdp:.0f} m² "
                   f"({logements:.0f} < {s_log:.0f} logts, terrain {terrain:.0f} ≤ {s_ter:.0f} m²)")

    # autres communes : déclenchement HISTORIQUE sur le gabarit (régime plein), logique OU du texte.
    if sdp_gabarit >= s_sdp:
        return _rc(True, "plein", f"SDP {sdp_gabarit:.0f} m² ≥ {s_sdp:.0f} m²",
                   f"programme SDP ~{sdp_gabarit:.0f} m² ≥ seuil {s_sdp:.0f} m²")
    if logements >= s_log:
        return _rc(True, "plein", f"{logements:.0f} logements ≥ {s_log:.0f}",
                   f"programme ~{logements:.0f} logements ≥ seuil {s_log:.0f}")
    if terrain > s_ter:
        return _rc(True, "plein", f"terrain {terrain:.0f} m² > {s_ter:.0f} m²",
                   f"terrain ~{terrain:.0f} m² > seuil {s_ter:.0f} m²")
    return _rc(False, None, None,
               f"programme sous les seuils (SDP {sdp_gabarit:.0f} < {s_sdp:.0f} m², "
               f"{logements:.0f} < {s_log:.0f} logts, terrain {terrain:.0f} ≤ {s_ter:.0f} m²)")


def _mixite_obl_dict(mixite: bool, clause: dict | None, declenchee: bool, regime: str | None,
                     zone_oblig: bool, intermediaire: bool, exclure_lls: bool, eco: dict,
                     mixite_src: str | None, mixite_averts: list[str]) -> dict | None:
    """OUTIL-ASSEMBLAGE-FIX-6 (LOT 1) — SOURCE UNIQUE du dict `mixite` servi à tous les écrans (fiche,
    Bilan PDF/Excel, comparatif, Assemblage). Construit à l'identique par `compute_bilan` (scénario
    servi) ET par `mixite_pour_programme` (programme SAISI du Bilan) — un seul format, un seul libellé."""
    if not (mixite and clause):
        return None
    return {
        "servitude": True, "declenchee": declenchee, "regime": regime,
        # l'ORIGINE : règle de ZONE du règlement (Saint-Denis) vs secteur SMS (Saint-Paul).
        "origine": ("zone_reglement" if zone_oblig else "secteur_sms"),
        "critere": clause.get("critere"), "detail": clause.get("detail"),
        "quota_pct": clause.get("quota_pct"), "produits": clause.get("produits"),
        "article": clause.get("article"), "page": clause.get("page"),
        "source": clause.get("source") or mixite_src,
        "libelle": (eco.get("mixite_libelle") or "logements aidés"),
        # OUTIL-ASSEMBLAGE-FIX-8 (LOT 2) — nombre de logements qui a servi au seuil, pour que les écrans
        # puissent afficher le DÉNOMINATEUR (30 % de N logements, arrondi supérieur) à Saint-Paul.
        "logements": float(eco.get("logements_mixite") or eco.get("logements_estimes") or 0.0),
        "borne_haute": bool(declenchee and (intermediaire or exclure_lls)),
        # OUTIL-ASSEMBLAGE-FIX-6 (LOT 4) — avertissements propres à la mixité (Marie Caze / Sans Souci),
        # transmis par le canal `mixite` → l'Assemblage les PORTE comme la fiche (assemblage.py:433).
        "avertissements": list(mixite_averts or []),
    }


def mixite_pour_programme(session: Session, parcel_id: int, logements: float,
                          sdp_programme_m2: float) -> dict | None:
    """OUTIL-ASSEMBLAGE-FIX-6 (LOT 1) — obligation de mixité évaluée pour le PROGRAMME RÉELLEMENT SAISI
    (nombre de logements + SDP du programme), avec le MÊME moteur (`_clause_mixite`) et le MÊME contexte
    calibré que le bilan servi, mais sur les grandeurs ENTRÉES par l'utilisateur — jamais le scénario
    automatique de la parcelle. C'est ce qui corrige le Bilan PDF/Excel (audit bloquant 1) : un Bilan de
    24 logts sur une zone à 30 n'hérite plus du « 15 % » du scénario auto à 39. Renvoie le dict `mixite`
    (même forme que `Bilan.mixite`) ou None (zone sans obligation / parcelle non constructible)."""
    ctx = contexte_bilan_servi(session, parcel_id)
    if not ctx:
        return None
    hyp = ctx["hyp"]
    eco = dict(ctx["eco"])
    bp = ctx.get("base_params") or {}
    eco["logements_estimes"] = float(logements or 0.0)
    eco["sdp_max_m2"] = float(sdp_programme_m2 or 0.0)   # communes historiques : gabarit = programme saisi
    zone_oblig = bool((eco.get("zone_mixite") or {}).get("seuil_logements"))
    mixite = bool(eco.get("mixite")) or zone_oblig
    if not mixite:
        return None
    clause = _clause_mixite({**eco, "sdp_programme_m2": float(sdp_programme_m2 or 0.0)}, hyp)
    declenchee = bool(clause.get("declenchee"))
    regime = clause.get("regime")
    p_lls = min(1.0, max(0.0, float(hyp.pct_lls) / 100.0))
    prix_lls = float(bp.get("prix_m2_lls") or hyp.prix_m2_lls or 0.0)
    intermediaire = declenchee and regime == "intermediaire"
    exclure_lls = declenchee and regime == "plein" and p_lls > 0 and not (prix_lls > 0)
    averts: list[str] = []
    if declenchee and eco.get("zac_avert_u4") and not eco.get("zac_mixite_exclue"):
        averts.append(_AVERT_ZAC_MARIE_CAZE)
    _commune_srv = (eco.get("commune") or "").strip()
    mixite_src = hyp.mixite_source_ref or (
        f"Estimé — seuils de mixité non calibrés pour {_commune_srv}" if _commune_srv
        else "Estimé — seuils de mixité non calibrés pour cette commune")
    return _mixite_obl_dict(mixite, clause, declenchee, regime, zone_oblig,
                            intermediaire, exclure_lls, eco, mixite_src, averts)


def _fiabilite_prix_neuf(niveau: str | None) -> tuple[str, list[str]]:
    """M-N P2-47 — fiabilité du bilan DÉRIVÉE du prix de sortie NEUF résolu (jamais de la dispersion
    de l'ancien). Local observé (secteur/commune) ou bassin sourcé → « fiable » ; repli ÎLE → « fragile »
    (montants arrondis + avertissement). Renvoie (niveau, raisons).
    FIX-PRIX-ET-OPPORTUNITES (lot 1) : l'ancien « ± 12 % » n'était fondé sur aucune mesure → remplacé par
    l'écart médian réellement mesuré au backtest (VERITE-TERRAIN-2 vol. E, ~27 %), en le disant."""
    if niveau in ("override_bassin", "secteur", "commune"):
        return "fiable", []
    if niveau == "ile_validee":
        return "fragile", ["prix de sortie neuf estimé par repli à l'échelle de l'île — écart médian "
                           "mesuré ~27 % (backtest DVF) ; montants arrondis"]
    if niveau == "ile_sans_operation":
        return "fragile", ["prix de sortie neuf estimé par repli île — aucune opération de marché "
                           "observée sur cette commune ; ordre de grandeur"]
    return "fragile", ["prix de sortie neuf estimé — fiabilité prudente"]


def compute_bilan(shab_vendable_m2: float, surface_terrain_m2: float,
                  prix: dict, hyp: Hypotheses, contexte_eco: dict | None = None,
                  bilan_params: dict | None = None, prix_neuf: dict | None = None) -> Bilan:
    """Cœur pur (testable). Protège le bilan selon la fiabilité du prix.

    `bilan_params` (1.C) = paramètres résolus par SECTEUR (prix neuf override, coût construction,
    VRD base + majorations pente/assainissement, honoraires, frais financiers, marge). Quand fourni,
    ils PILOTENT le bilan ; absents → repli sur les hypothèses YAML (compat tests). `calc` les
    expose pour l'édition + recalcul instantané ; les critiques non calibrés lèvent un bandeau.


    `contexte_eco` (Décisions 3.b/3.c) : {"mixite": bool, "mixite_libelle", "pluvial": bool,
    "pluvial_libelle"}. En secteur de mixité sociale, si `pct_lls` ET `prix_m2_lls` sont
    calibrés (> 0), le CA est PONDÉRÉ : CA = SDP_vendable × [(1−pct_lls)×prix_DVF +
    pct_lls×prix_m2_lls] ; sinon avertissement PLACEHOLDER, CA inchangé. En zonage eaux
    pluviales, `majoration_vrd_pluvial` (%) majore le coût de construction (0 = neutre)."""
    # 1.C — paramètres effectifs (secteur si fourni, sinon hypothèses YAML).
    bp = bilan_params or {}

    def _p(key: str, fallback: float) -> float:
        v = bp.get(key)
        return float(v) if v is not None else float(fallback)

    prix_neuf_override = _p("prix_m2_neuf", 0.0)
    # M-N P2-47 — quand le prix de sortie NEUF est résolu (override présent), c'est LUI qui gouverne
    # la FIABILITÉ et la DISPONIBILITÉ du bilan ; sector_price (prix de l'EXISTANT) redevient
    # purement documentaire (bloc comparables / prix_dvf, plus bas). Avant, un prix neuf parfaitement
    # résolu pouvait se voir refuser son bilan — ou l'étiqueter « fragile » — sur la seule dispersion
    # de l'ancien. Repli EXPLICITE : sans prix neuf (prix_neuf None ou override 0), le comportement
    # historique (fiabilité de sector_price) s'applique inchangé — on ne crée aucun bilan silencieux.
    neuf_actif = prix_neuf is not None and prix_neuf_override > 0
    if neuf_actif:
        niveau, raisons = _fiabilite_prix_neuf(prix_neuf.get("niveau"))
    else:
        niveau = prix.get("fiabilite", "insuffisant")
        raisons = prix.get("fiabilite_raisons", [])

    if not neuf_actif and (niveau == "insuffisant" or not prix.get("fiable")):
        return Bilan(False, "insuffisant",
                     f"Prix de sortie indisponible — échantillon DVF insuffisant "
                     f"({prix.get('n', 0)} vente(s) comparable(s)) : pas de bilan chiffré "
                     "(on n'invente pas de prix).",
                     prix, None, None, avertissements=raisons)
    if shab_vendable_m2 <= 0:
        return Bilan(False, "insuffisant", "Surface vendable nulle — pas de bilan.", prix, None, None)

    fragile = niveau == "fragile"
    # q1/med/q3 portés par l'ancien DVF quand il est exploitable ; en repli (neuf actif + ancien
    # insuffisant) ils sont écrasés juste après par le prix neuf → .get défensif, car sector_price
    # « insuffisant » n'expose ni médiane ni quartiles (sinon KeyError sur un cas désormais servi).
    q1 = prix.get("q1", prix_neuf_override)
    med = prix.get("median", prix_neuf_override)
    q3 = prix.get("q3", prix_neuf_override)
    surf = shab_vendable_m2

    cout_m2 = _p("cout_construction_m2_sdp", 0.0)            # 0 → fourchette YAML bas/haut
    vrd_base = _p("cout_vrd_base", 0.0)
    maj_pente = _p("majoration_vrd_pente_pct", 0.0)
    maj_assain = _p("majoration_vrd_assainissement_pct", 0.0)
    honoraires_pct = _p("honoraires_pct", hyp.frais_annexes_pct * 100.0)
    frais_fin_pct = _p("frais_financiers_pct", 0.0)
    marge_pct = _p("marge_cible_pct", hyp.marge_promoteur_pct * 100.0)
    prix_lls = _p("prix_m2_lls", hyp.prix_m2_lls)
    if prix_neuf_override > 0:                                # override du prix de sortie neuf
        q1 = med = q3 = prix_neuf_override
    lieu = "commune entière" if prix.get("commune_fallback") else f"{prix.get('radius_m', 0):.0f} m"
    steps: list[Step] = []
    hypotheses: list[str] = []
    avert: list[str] = []
    # OUTIL-ASSEMBLAGE-FIX-6 (LOT 4) — avertissements PROPRES À LA MIXITÉ (ex. exclusion ZAC Marie Caze /
    # Sans Souci) : rangés à part pour VOYAGER avec `mixite` (fiche, comparatif, Assemblage lisent tous
    # `mixite`), car l'Assemblage ne transmettait que `mixite` et perdait ces réserves (audit, finding 4).
    mixite_averts: list[str] = []

    steps.append(Step("Surface habitable vendable",
                      "issue de la faisabilité (post-rendement, plafond, modulation)",
                      f"~{surf:.0f} m²", "faisabilité", prov="derive"))
    if neuf_actif:
        # Prix de SORTIE NEUF servi (mandat 28/07) — q1=med=q3=neuf. Sa fiabilité EST celle du
        # bilan ; l'ancien DVF n'est ici que comparable documentaire (jamais le juge), et peut
        # manquer sans que le bilan disparaisse (M-N P2-47).
        ancien_dispo = prix.get("median") is not None and prix.get("periode")
        note_anc = (f" · comparables ancien : {prix.get('n', 0)} ventes "
                    f"({prix['periode'][0]}-{prix['periode'][1]})" if ancien_dispo
                    else " · comparables ancien indisponibles (échantillon insuffisant)")
        # M128-2-G : le prix de sortie NEUF est une projection DÉRIVÉE (médiane locale ou repli
        # île) → ESTIMÉ. Seul le prix de bassin d'observatoire (override_bassin) est vraiment SOURCÉ.
        _prov_neuf = "sourcee" if prix_neuf.get("niveau") == "override_bassin" else "estimee"
        steps.append(Step("Prix de sortie neuf (marché)",
                          (prix_neuf.get("label") or "prix de sortie neuf") + note_anc,
                          f"{med:g} €/m² (habitable, neuf)",
                          f"prix de sortie neuf · {prix_neuf.get('niveau')}", prov=_prov_neuf))
    else:
        detail = (f"{prix['type_prix']} · {prix['n']} ventes ({prix['periode'][0]}-{prix['periode'][1]}) "
                  f"dans {lieu}"
                  # M144 Lot 5.4 — la règle d'exclusion se DIT (méthode + seuil), pas une boîte noire.
                  + (f" · {prix['n_exclus']} vente(s) aberrante(s) écartée(s) (méthode de Tukey : "
                     f"hors [Q1−1,5×IQR ; Q3+1,5×IQR], bornée 100–12 000 €/m²)" if prix["n_exclus"] else "")
                  + (f" · {prix['n_doublons']} doublon(s) écarté(s)" if prix.get("n_doublons") else ""))
        steps.append(Step("Prix de vente (DVF secteur)", detail,
                          f"{q1}–{q3} €/m² (médiane {med} ; min {prix['min']} / max {prix['max']})",
                          f"DVF Région ODS · fiabilité {niveau}", prov="sourcee"))

    eco = contexte_eco or {}
    # OUTIL-ASSEMBLAGE-FIX-3 (LOT 3) — la clause s'arme soit par un secteur SMS (`eco["mixite"]`, cas
    # Saint-Paul), soit par une OBLIGATION DE ZONE au nombre de logements (`eco["zone_mixite"]` avec
    # `seuil_logements`, cas Saint-Denis Uavap). Avant, seul le SMS armait → l'obligation de zone de
    # Saint-Denis était ignorée du bilan (relecture-2, finding 4).
    _zone_oblig = bool((eco.get("zone_mixite") or {}).get("seuil_logements"))
    mixite, pluvial = bool(eco.get("mixite")) or _zone_oblig, bool(eco.get("pluvial"))
    p_lls = min(1.0, max(0.0, float(hyp.pct_lls) / 100.0))
    # M-N P1-13 — source AFFICHÉE des seuils de mixité : la référence Sourcée SEULEMENT si le YAML
    # de la commune servie la DÉCLARE (mixite_source_ref) ; sinon défaut.
    # OUTIL-ASSEMBLAGE-FIX-4 (LOT 3) — le défaut ne nomme PLUS « (Saint-Paul) » quand il est servi hors de
    # Saint-Paul (c'était trompeur sur un document d'une autre commune) : il dit que les seuils sont estimés
    # et non calibrés pour LA commune servie. Les obligations de zone (Saint-Denis) portent, elles, leur
    # propre source « Règlement du PLU de {commune} » posée dans `_clause_mixite` (clause.source).
    _commune_srv = (eco.get("commune") or "").strip()
    mixite_src = hyp.mixite_source_ref or (
        f"Estimé — seuils de mixité non calibrés pour {_commune_srv}" if _commune_srv
        else "Estimé — seuils de mixité non calibrés pour cette commune")
    # Clause de mixité : déclenchée seulement si le PROGRAMME franchit un seuil de l'Art. 2.
    # OUTIL-ASSEMBLAGE-FIX-1 (LOT 3) — pour la commune à régime à bandes, le déclenchement porte sur le
    # PROGRAMME CHIFFRÉ (surface vendable ÷ rendement), pas le gabarit théorique. On l'injecte ici (le
    # cœur dispose de `surf` = surface vendable et du rendement) ; les autres communes l'ignorent.
    _eco_clause = {**eco, "sdp_programme_m2": (surf / hyp.coef_rendement if hyp.coef_rendement else surf)}
    clause = _clause_mixite(_eco_clause, hyp) if mixite else None
    declenchee = bool(clause and clause["declenchee"])
    regime = (clause or {}).get("regime")
    intermediaire = declenchee and regime == "intermediaire"   # bande 1500–1800 : quota non chiffré
    # Pondération du CA = clause déclenchée en PLEIN régime ET 30 % posé ET prix LLS calibré (jamais de
    # prix fictif). La bande intermédiaire (accession sociale, quota au nombre de logements) n'est PAS
    # chiffrée faute de calibrage — CA au prix marché, dit à l'écran (on ne fabrique pas de pondération).
    pondere = declenchee and regime == "plein" and p_lls > 0 and prix_lls > 0
    # COMPARER-2 §2 — clause PLEINE déclenchée MAIS prix LLS non calibré : on n'invente pas un prix LLS
    # et on ne valorise pas la part aidée au plein prix marché. On l'EXCLUT du CA (LLS non chiffré).
    exclure_lls = declenchee and regime == "plein" and p_lls > 0 and not (prix_lls > 0)
    if pondere:
        _px = lambda x: (1.0 - p_lls) * float(x) + p_lls * prix_lls  # noqa: E731
    elif exclure_lls:
        _px = lambda x: (1.0 - p_lls) * float(x)                     # noqa: E731 — part LLS retirée du CA
    else:
        _px = lambda x: float(x)                                      # noqa: E731 — bande interm. / non déclenchée
    ca_bas, ca_cen, ca_haut = surf * _px(q1), surf * _px(med), surf * _px(q3)
    if mixite:
        lib_sms = eco.get("mixite_libelle") or "logements aidés"
        # OUTIL-ASSEMBLAGE-FIX-3 (LOT 3, relecture-2) — DISTINGUER l'origine : une obligation de ZONE du
        # règlement (Saint-Denis Uavap, `zone_mixite.seuil_logements`) n'est PAS une servitude SMS. Le
        # libellé le dit, au lieu de « servitude au zonage » (qui vaut pour un secteur SMS, cas Saint-Paul).
        _mx_titre = ("Obligation de mixité — règlement de zone" if _zone_oblig
                     else "Secteur de mixité sociale — servitude au zonage")
        # EXPORTS-1 lot 5 (5.1) : bloc unique DEUX lignes — (1) l'obligation, présente au zonage ;
        # (2) son DÉCLENCHEMENT, seuils du règlement vs programme estimé. Les deux lisent LA même
        # clause (_clause_mixite) — fin du « quota imposé » (fiche) vs « non déclenchée » (banquier)
        # sans explication (audit A5).
        steps.append(Step(_mx_titre,
                          lib_sms, "OUI — quota conditionné au programme (ligne suivante)",
                          mixite_src, prov="derive"))
        if not declenchee:
            steps.append(Step("Clause de mixité sociale — non déclenchée",
                              clause["detail"], "pas de quota LLS sur ce programme",
                              mixite_src, prov="derive"))
        elif intermediaire and _zone_oblig:
            # OUTIL-ASSEMBLAGE-FIX-8 (LOT 2) — OBLIGATION DE ZONE (Saint-Denis Uavap & sœurs) traitée en
            # régime intermédiaire au cœur du bilan (quota non chiffré, CA au prix marché), MAIS la part
            # visée est « logements sociaux et/ou intermédiaires » — JAMAIS « accession sociale » (faux pour
            # Saint-Denis : audit bloquant 2). Le libellé reprend donc les produits réels de la clause.
            _prod = clause.get("produits") or "logements sociaux et/ou intermédiaires"
            _qz = clause.get("quota_pct")
            _qtxt = f"{int(_qz)} % de " if _qz else ""
            steps.append(Step("Clause de mixité — obligation de zone (part aidée non chiffrée)",
                              f"{clause['detail']} — quota au nombre de logements, non chiffré (prix de la "
                              "part aidée non calibré pour cette commune)",
                              "CA au prix marché (part aidée non chiffrée)",
                              mixite_src, prov="estimee"))
            avert.append(
                f"Clause de mixité DÉCLENCHÉE ({clause['critere']}) : le règlement impose {_qtxt}{_prod}, "
                "au nombre de logements. Prix de la part aidée non calibré → impact non chiffré, "
                f"CA présenté au prix marché (borne haute). Source : {mixite_src}.")
        elif intermediaire:
            # OUTIL-ASSEMBLAGE-FIX-1 (LOT 3) — bande intermédiaire (Saint-Paul, 1500–1800 m²) : le
            # règlement admet l'accession sociale et raisonne au nombre de logements ; le quota n'est
            # PAS le 30 % LLS du plein régime et n'est pas calibré → on ne fabrique pas de pondération,
            # le CA reste au prix marché et on le DIT (réserve). C'est ce qui réconcilie le trio CV :
            # son programme chiffré (~1 583 m²) tombe dans cette bande, pas dans le plein régime.
            steps.append(Step("Clause de mixité — bande intermédiaire (accession sociale)",
                              f"{clause['detail']} — quota en accession sociale / au nombre de logements, "
                              "non chiffré (hors 30 % LLS du plein régime)",
                              "CA au prix marché (part aidée non chiffrée)",
                              mixite_src, prov="estimee"))
            avert.append(
                f"Clause de mixité DÉCLENCHÉE en bande intermédiaire ({clause['critere']}) : le règlement "
                "y admet l'accession sociale et raisonne au nombre de logements (pas le 30 % LLS du plein "
                f"régime ≥ {hyp.mixite_sdp_seuil_haut_m2:.0f} m²). Quota non calibré → impact non chiffré, "
                f"CA présenté au prix marché. Source : {mixite_src}.")
        elif pondere:
            # COMPARER-2 §2 — le prix LLS AFFICHÉ est celui RÉELLEMENT utilisé (prix_lls résolu par
            # secteur), plus jamais `hyp.prix_m2_lls` (le placeholder 0 brut, qui faisait lire « ×0 »).
            # OUTIL-ASSEMBLAGE-FIX-1 (LOT 3) — on AFFICHE les trois prix et leurs parts : libre, aidé,
            # pondéré (le relecteur voyait 4 730 à l'écran mais le calcul utilisait 4 181 sans le dire).
            steps.append(Step("CA pondéré — clause de mixité DÉCLENCHÉE (plein régime)",
                              f"{clause['detail']} · prix libre {med:g} €/m² × {1 - p_lls:.0%} + prix aidé "
                              f"{prix_lls:.0f} €/m² (LLS) × {p_lls:.0%}",
                              f"{_px(med):.0f} €/m² pondéré (libre {med:g} · aidé {prix_lls:.0f} · part aidée {p_lls:.0%})",
                              f"{mixite_src} · pct_lls / prix_m2_lls", prov="estimee"))
        elif exclure_lls:  # COMPARER-2 §2 — prix LLS non calibré → part LLS EXCLUE du CA, dit clairement
            steps.append(Step("CA — part LLS exclue (non chiffrée)",
                              f"{clause['detail']} · {p_lls:.0%} de logements aidés imposés, prix LLS "
                              f"non calibré → CA sur les {1 - p_lls:.0%} au prix marché seulement",
                              f"{_px(med):.0f} €/m² (LLS retiré)",
                              f"{mixite_src} · pct_lls", prov="estimee"))
            avert.append(
                f"Clause de mixité sociale DÉCLENCHÉE ({clause['critere']}) — {p_lls:.0%} de "
                f"logements aidés imposés ({lib_sms}). Prix LLS non calibré : cette part est EXCLUE "
                "du CA (LLS non chiffré) — saisir le prix LLS dans le panneau pour la valoriser.")
        else:  # M-N P1-13 : taux de logements aidés NON calibré pour cette commune (seuils estimés)
            avert.append(
                f"Secteur de mixité sociale ({lib_sms}) — programme au-dessus des seuils estimés "
                f"({clause['critere']}). Taux de logements aidés non calibré pour cette commune "
                f"(seuils : {mixite_src}) → impact non chiffré.")
        # OUTIL-ASSEMBLAGE-FIX-4 (LOT 2) — l'avertissement « exclusion ZAC non vérifiable » est RETIRÉ : le
        # périmètre de la ZAC Savane des Tamarins EST connu (= la zone PLU AU3st, 156 parcelles en base,
        # Art. 2 PDF p. 107). L'exemption est désormais posée SUR LA GÉOGRAPHIE (`eco["zac_mixite_exclue"]`
        # armé pour AU3st par les context builders, qui déclenche la branche d'exemption de `_clause_mixite`)
        # et ne contamine donc plus les parcelles U3/AU3c hors ZAC.
        # OUTIL-ASSEMBLAGE-FIX-5 (LOT 1) — zones U4a/U4b/U4c (livret 4) : le règlement (Art. 2, PDF
        # pp. 168-169) exclut la clause dans la ZAC Marie Caze et la ZAC Sans Souci, mais AUCUNE des deux
        # n'a de zone/secteur dédié dans le zonage (Marie Caze n'existe que comme OAP 4.2, Sans Souci n'a
        # aucun périmètre) : on NE PEUT PAS exempter sur la géographie. La clause s'applique donc (pas de
        # décote retirée, aucun euro bougé), mais on DIT la réserve — sur ces zones seulement, et seulement
        # quand elle est déclenchée.
        if declenchee and eco.get("zac_avert_u4") and not eco.get("zac_mixite_exclue"):
            avert.append(_AVERT_ZAC_MARIE_CAZE)
            mixite_averts.append(_AVERT_ZAC_MARIE_CAZE)   # OUTIL-ASSEMBLAGE-FIX-6 (LOT 4) — voyage avec `mixite`
    # Coût de construction rapporté à la SURFACE DE PLANCHER. Coût au m² piloté par secteur
    # (cout_construction_m2_sdp) si calibré ; sinon fourchette YAML bas/haut.
    # M128-3-§1 : la SDP RETENUE au bilan = vendable retenu ÷ rendement (coef_rendement, SOURCE UNIQUE
    # partagée avec la faisabilité, config/hypotheses_ile.yaml). On coûte le plancher qui produit le
    # vendable EFFECTIVEMENT valorisé (post plafond de densité), pas le gabarit brut footprint × niveaux
    # (qui surcoûte quand le plafond écrête). Aucun 1,15 / 1,25 en dur ; coef_rendement ∈ ]0,1].
    sdp = surf / hyp.coef_rendement if hyp.coef_rendement else surf
    maj_vrd_pluvial = float(hyp.majoration_vrd_pluvial) if pluvial else 0.0
    cm_bas = cout_m2 if cout_m2 > 0 else hyp.cout_construction_m2_bas
    cm_haut = cout_m2 if cout_m2 > 0 else hyp.cout_construction_m2_haut
    cc_bas = sdp * cm_bas * (1.0 + maj_vrd_pluvial / 100.0)
    cc_haut = sdp * cm_haut * (1.0 + maj_vrd_pluvial / 100.0)
    # VRD / viabilisation (1.C + 2.A) : base €/m² terrain, majorée si pente forte (≥ 15 %, seuil
    # faisabilité) et/ou assainissement autonome. La pente ALIMENTE la majoration (2.A).
    pente_pct = float(eco.get("pente_pct") or 0.0)
    maj_pente_eff = maj_pente if pente_pct >= 15.0 else 0.0
    maj_vrd_terrain = maj_pente_eff + maj_assain
    # COMPARER-2 §2 — emprise réellement AMÉNAGÉE (≠ terrain brut) : empreinte au sol du scénario
    # chiffré (SDP retenue ÷ niveaux) + stationnement (logements × places/logt × m²/place) + voirie
    # interne, plafonnée au terrain. Une petite parcelle dense sature déjà son terrain (plafond = terrain,
    # inchangée) ; une grande parcelle sous-densifiée ne fait plus payer la VRD des m² qu'elle n'aménage pas.
    niveaux_prog = float(eco.get("niveaux_max") or 1) or 1.0
    footprint_prog = sdp / niveaux_prog
    _ppl_raw = eco.get("places_par_logt")
    ppl = float(_ppl_raw) if isinstance(_ppl_raw, (int, float)) and _ppl_raw > 0 else VRD_PLACES_PAR_LOGT_DEFAUT
    n_logts = float(eco.get("logements_estimes") or 0.0)
    parking_m2 = n_logts * ppl * float(getattr(hyp, "place_m2", 25.0))
    emprise_amenagee = (footprint_prog + parking_m2) * (1.0 + VRD_VOIRIE_INTERNE_PCT / 100.0)
    if surface_terrain_m2:
        emprise_amenagee = min(float(surface_terrain_m2), emprise_amenagee)
    cout_vrd = vrd_base * (1.0 + maj_vrd_terrain / 100.0) * emprise_amenagee
    if vrd_base > 0:
        bits = []
        if maj_pente_eff:
            bits.append(f"pente {pente_pct:.0f} %")
        if maj_assain:
            bits.append("assainissement autonome")
        _plafonnee = surface_terrain_m2 and emprise_amenagee >= float(surface_terrain_m2) - 0.5
        _base_lbl = (f"terrain {surface_terrain_m2:.0f} m² (aménagement plafonné)" if _plafonnee
                     else f"emprise aménagée ~{emprise_amenagee:.0f} m² (bâti + stationnement + voirie, "
                          f"sur terrain {surface_terrain_m2:.0f} m²)")
        steps.append(Step("VRD / viabilisation",
                          f"{vrd_base:.0f} €/m² × {_base_lbl}"
                          + (f" × (1 + {maj_vrd_terrain:g} % : {', '.join(bits)})" if maj_vrd_terrain else ""),
                          f"~{_eur(cout_vrd)}", "param cout_vrd_base", prov="estimee"))
    if pluvial:
        lib_pl = eco.get("pluvial_libelle") or "zonage eaux pluviales"
        if maj_vrd_pluvial > 0:
            steps.append(Step("Majoration VRD — eaux pluviales",
                              f"coût construction × (1 + {maj_vrd_pluvial:g} %) — {lib_pl}",
                              "appliquée", "zonage pluvial · param majoration_vrd_pluvial", prov="estimee"))
        else:
            hypotheses.append(
                f"Zonage eaux pluviales ({lib_pl}) : majoration VRD paramétrable "
                "(majoration_vrd_pluvial = 0, PLACEHOLDER) → coût inchangé tant que non calibrée.")
    coef = 1.0 - (marge_pct + honoraires_pct + frais_fin_pct) / 100.0
    cf_bas = ca_bas * coef - cc_haut - cout_vrd
    cf_cen = ca_cen * coef - (cc_bas + cc_haut) / 2 - cout_vrd
    cf_haut = ca_haut * coef - cc_bas - cout_vrd
    # M128-A1 : le prix fragile est ARRONDI (pas de fausse précision), mais au k€ — jamais aux
    # 100 k€ qui écrasaient une charge de ~40 k€ à « 0 € » (le bandeau disait 0, le texte 40).
    # On calcule les valeurs arrondies UNE fois et on les sert PARTOUT (bandeau, fourchette,
    # texte, Score É) : une seule voix. `_eur` bucketise déjà au k€/M€ à l'affichage.
    rnd = (lambda x: round(x / 1_000) * 1_000) if fragile else (lambda x: round(x))
    ca_bas_r, ca_cen_r, ca_haut_r = rnd(ca_bas), rnd(ca_cen), rnd(ca_haut)
    cf_bas_r, cf_cen_r, cf_haut_r = rnd(cf_bas), rnd(cf_cen), rnd(cf_haut)
    cf_bas_aff = cf_bas_r   # M128-2-D2(a) : borne basse RÉELLE (négative), plus d'écrêtage muet à 0
    par_m2 = round(cf_cen_r / surface_terrain_m2) if surface_terrain_m2 else 0

    ca_formule = (f"{surf:.0f} m² × {_px(q1):.0f}–{_px(q3):.0f} €/m² (prix mixés LLS)"
                  if pondere else f"{surf:.0f} m² × {q1}–{q3} €/m²")
    steps.append(Step("Chiffre d'affaires potentiel", ca_formule,
                      "~" + _plage_txt(ca_bas_r, ca_cen_r, ca_haut_r), "dérivé", prov="derive"))
    cout_lbl = (f"× {cout_m2:.0f} €/m² (secteur)" if cout_m2 > 0
                else f"× {hyp.cout_construction_m2_bas:.0f}–{hyp.cout_construction_m2_haut:.0f} €/m²")
    # M144 Lot 5.2 — fourchette à bornes égales = valeur unique (pas « X – X »).
    _cc_txt = f"~{_eur(cc_bas)}" if round(cc_bas) == round(cc_haut) else f"~{_eur(cc_bas)} – {_eur(cc_haut)}"
    steps.append(Step("Coût de construction",
                      f"{sdp:.0f} m² de plancher (vendable {surf:.0f} ÷ rendement {hyp.coef_rendement:.0%}) {cout_lbl}",
                      _cc_txt,
                      "param cout_construction_m2_sdp" if cout_m2 > 0 else "hypothèse coût (prudente, Réunion)",
                      prov="estimee"))
    steps.append(Step("Marge + frais (déduits du CA)",
                      f"marge {marge_pct:g} % + honoraires {honoraires_pct:g} % + frais financiers {frais_fin_pct:g} %",
                      f"{(1 - coef) * 100:.0f} % du CA", "params marge/honoraires/frais", prov="estimee"))
    # M128-2-D1 : la fourchette n'apparaît qu'UNE fois (le sous-tableau BASSE/MÉDIANE/HAUTE du
    # document) — ici, seule la médiane, chiffre de référence. M128-2-E : terme unique « charge
    # foncière supportable ».
    steps.append(Step("Charge foncière supportable (bilan à rebours)",
                      f"CA×{coef:.2f} − coût construction" + (" − VRD" if vrd_base > 0 else ""),
                      f"médiane {_eur(cf_cen_r)} ≈ {par_m2:.0f} €/m² terrain",
                      "dérivé", prov="derive"))

    if neuf_actif:
        prix_desc = (f"Prix de sortie = médiane du NEUF de marché "
                     f"({prix_neuf.get('label') or prix_neuf.get('niveau')}) ≈ {med:g} €/m² habitable ; "
                     "l'ancien DVF ne sert que de comparable documentaire.")
    else:
        prix_desc = (f"Prix = ventes DVF {prix['type_prix']} ({prix.get('pct_appartement', '?')}% "
                     f"d'appartements), {prix['periode'][0]}-{prix['periode'][1]}, {lieu}.")
    hypotheses += [
        f"Coût de construction supposé {hyp.cout_construction_m2_bas:.0f}–{hyp.cout_construction_m2_haut:.0f} €/m² "
        f"de surface de plancher (habitable × {hyp.coef_plancher_habitable:.2f}) — hypothèse prudente Réunion.",
        f"Marge promoteur supposée {hyp.marge_promoteur_pct:.0%} du CA ; frais annexes {hyp.frais_annexes_pct:.0%}.",
        prix_desc,
        "Le prix de sortie est une donnée de MARCHÉ (DVF) ; le bilan complet reste INDICATIF. "
        "À valider par un professionnel : coût travaux, marge, frais, TVA, VRD, stationnement et aléas.",
    ]
    if fragile:
        avert.insert(0, "Prix de sortie FRAGILE (" + " ; ".join(raisons) + ") — "
                     "simulation à utiliser comme ORDRE DE GRANDEUR uniquement, pas comme bilan ferme.")
    if cf_bas < 0:
        avert.append("Charge foncière NÉGATIVE en bas de fourchette : aux prix bas / coûts hauts, "
                     "l'opération ne dégage pas de valeur pour le terrain.")

    # Le BILAN reste une « simulation indicative » dans tous les cas (il dépend d'hypothèses) ;
    # seule la fiabilité du PRIX DE SORTIE varie (fiable / fragile). M128-A1 : mêmes valeurs
    # arrondies que le bandeau/la fourchette/le Score É — une seule voix, fourchette dégénérée pliée.
    ca_txt = _eur(ca_bas_r) if ca_bas_r == ca_haut_r else f"{_eur(ca_bas_r)}–{_eur(ca_haut_r)}"
    cf_txt = _eur(cf_cen_r) if cf_bas_aff == cf_haut_r else f"{_eur(cf_cen_r)} (fourchette {_eur(cf_bas_aff)}–{_eur(cf_haut_r)})"
    if fragile:
        verdict = (f"Simulation indicative (prix de sortie fragile) — CA ≈ {ca_txt}, "
                   f"charge foncière médiane ≈ {cf_txt} (ordre de grandeur)")
    else:
        verdict = (f"Simulation indicative (prix de sortie fiable) — CA ~{ca_txt} · "
                   f"charge foncière médiane ~{cf_txt}")

    calc = {"surf": round(surf), "terrain_m2": round(surface_terrain_m2 or 0),
            "q1": q1, "median": med, "q3": q3, "coef": round(coef, 4),
            "sdp": round(sdp),                       # M128-2-F2 : SDP unique (= faisabilité)
            "cm_bas": round(cm_bas), "cm_haut": round(cm_haut),   # M128-2-F1 : fourchette de coût réelle
            "cc_bas": round(cc_bas), "cc_haut": round(cc_haut), "cout_vrd": round(cout_vrd),
            "mixite": mixite, "pluvial": pluvial, "pondere": pondere,
            "pct_lls": float(hyp.pct_lls), "prix_m2_lls": prix_lls,
            "majoration_vrd_pluvial": maj_vrd_pluvial,
            # État de la clause de mixité (info de pilotage promoteur).
            "clause_declenchee": declenchee,
            "clause_critere": (clause or {}).get("critere"),
            "clause_detail": (clause or {}).get("detail")}
    # OUTIL-ASSEMBLAGE-FIX-2 (LOT 1) — obligation de mixité STRUCTURÉE, servie à tous les écrans (fiche,
    # Bilan, Assemblage) : règle, régime, quota, article/page, produits. `borne_haute` = le résultat est
    # une BORNE HAUTE au prix libre (régime intermédiaire NON chiffré, ou part aidée exclue faute de prix
    # calibré), PAS le chiffre réglementaire.
    mixite_obl = _mixite_obl_dict(mixite, clause, declenchee, regime, _zone_oblig,
                                  intermediaire, exclure_lls, eco, mixite_src, mixite_averts)
    return Bilan(True, niveau, verdict, prix,
                 {"bas": ca_bas_r, "central": ca_cen_r, "haut": ca_haut_r},
                 # bas borné à 0 pour l'AFFICHAGE (audit O3) ; l'avertissement « charge
                 # foncière négative en bas de fourchette » reste émis quand c'est le cas.
                 {"bas": cf_bas_aff, "central": cf_cen_r, "haut": cf_haut_r,
                  "par_m2_terrain": par_m2},
                 steps, hypotheses, avert, calc=calc, mixite=mixite_obl)


# ── CALCULETTE DE CHARGE FONCIÈRE (mandat bilan-calculette) ────────────────────────────────
#: hypothèses métier PAR DÉFAUT, explicitement marquées « à ajuster » côté fiche — LABUSE ne
#: prétend pas les connaître (elles relèvent du jugement du promoteur). DÉRIVÉES de la source
#: unique (`hypotheses_faisabilite` du YAML, mandat hypothèses bilan — décision Vic
#: 28/07/2026) : coût = milieu de la fourchette auditée (2300–2800 → 2550) ; marge & frais =
#: marge promoteur (9 %) + frais annexes (12 %). Plus jamais de constante autonome ici.


def _defauts_calculette() -> tuple[float, float]:
    h = Hypotheses.charger()
    cout = round((h.cout_construction_m2_bas + h.cout_construction_m2_haut) / 2)
    marge_frais = round((h.marge_promoteur_pct + h.frais_annexes_pct) * 100)
    return float(cout), float(marge_frais)


CALCULETTE_COUT_DEFAUT_M2, CALCULETTE_MARGE_FRAIS_DEFAUT_PCT = _defauts_calculette()

# VRD / viabilisation — hypothèse par défaut DITE (jamais un 0 silencieux qui ment par omission),
# DÉRIVÉE de la source unique (`hypotheses_ile.yaml` → cout_vrd_base_m2, comme le coût/la marge) :
# plus de constante autonome ici. Ajustable dans la calculette comme le coût et la marge ; la fiche
# servie garde SA VRD calibrée par secteur (registre bilan_params), c'est le même partage que le coût.
CALCULETTE_VRD_DEFAUT_M2 = float(Hypotheses.charger().cout_vrd_base_m2)


def bilan_params_defaut() -> dict:
    """M22-F C1 — LA source d'hypothèses par défaut, UNIQUE pour tous les documents
    (calculette, Dossier banquier, Argumentaire). Injectée comme `bilan_params` dans
    `compute_bilan` : coût = milieu de la fourchette auditée du YAML (2550 €/m² SDP),
    marge & frais agrégés 21 % du CA (honoraires et frais financiers neutralisés car
    agrégés). Deux documents générés avec ces défauts sur la même parcelle DOIVENT
    porter les mêmes totaux (test l'atteste)."""
    return {
        "cout_construction_m2_sdp": CALCULETTE_COUT_DEFAUT_M2,
        "marge_cible_pct": CALCULETTE_MARGE_FRAIS_DEFAUT_PCT,
        "honoraires_pct": 0.0,
        "frais_financiers_pct": 0.0,
        # VRD / viabilisation : hypothèse par défaut DITE, jamais un 0 silencieux qui ment par
        # omission. La même valeur alimente calculette, Dossier banquier et Argumentaire (source
        # unique) ; la calculette la laisse saisir. Sans cette clé, compute_bilan retombait sur 0.
        "cout_vrd_base": CALCULETTE_VRD_DEFAUT_M2,
    }


def compute_calculette(shab_vendable_m2: float, surface_terrain_m2: float, prix: dict,
                       cout_construction_m2: float, marge_frais_pct: float,
                       prix_demande_eur: float | None = None, mode: str = "charge",
                       vrd_m2: float | None = None, *,
                       base_params: dict | None = None, contexte_eco: dict | None = None,
                       prix_neuf: dict | None = None, hyp: "Hypotheses | None" = None) -> dict:
    """Charge foncière supportable — PURE, testable en isolation (aucun accès DB : `prix` est
    fourni). LIGNE ROUGE : les valeurs SOURCÉES (SDP vendable, prix de sortie DVF) viennent du
    moteur ; le coût de construction et la marge sont les HYPOTHÈSES SAISIES par le promoteur —
    jamais estimées par LABUSE. Réutilise `compute_bilan` (pas de ré-écriture de l'arithmétique) :
    on injecte les saisies comme `bilan_params` (coût au m² de plancher, marge+frais en % du CA,
    honoraires/frais financiers neutralisés car agrégés dans « marge & frais »). Le résultat est
    présenté « selon vos hypothèses ». Si `prix_demande_eur` est fourni : verdict d'achat
    (supportable si la charge foncière médiane ≥ prix demandé).

    M22-A — `mode="achat_max"` : la MÊME équation lue à l'envers, « à quel prix MAXIMUM puis-je
    acheter ce terrain pour que l'opération tienne ? ». Le prix d'achat max admissible EST la
    charge foncière supportable (identité arithmétique, AUCUN recalcul) — le mode ne change que
    la PRÉSENTATION : la dérivation ligne à ligne (prix de sortie DVF → CA → − marge & frais →
    − construction → − VRD → = foncier max) est exposée dans `steps`, la fourchette est
    réétiquetée `prix_achat_max` (les trois scénarios de prix de sortie DVF), et l'écart au prix
    demandé est rendu dans le sens de la négociation (demandé − max : + = surcoût, − = marge)."""
    # C1 — même squelette d'hypothèses que tous les documents (source unique), les saisies
    # de l'utilisateur remplacent les deux valeurs par défaut.
    # VRD/aménagements : hypothèse SAISIE (défaut DIT CALCULETTE_VRD_DEFAUT_M2), jamais un 0 muet.
    vrd = CALCULETTE_VRD_DEFAUT_M2 if vrd_m2 is None else float(vrd_m2)
    # OUT-COMPARER-009 (décision Vic) — la méthode canonique est le BILAN CALIBRÉ de Comparer. La
    # Calculette part des MÊMES hypothèses de base (secteur : honoraires, frais financiers, majorations
    # VRD, mixité/pluvial via `contexte_eco`, prix de sortie NEUF) que `compute_bilan_servi`, et ne laisse
    # l'utilisateur surcharger QUE coût / marge & frais / VRD. Ainsi, saisir les hypothèses de Comparer
    # redonne EXACTEMENT la charge foncière de Comparer (même équation, même contexte). À défaut de
    # contexte calibré (appel pur/legacy), on retombe sur les défauts agrégés historiques.
    bp = {**(base_params if base_params is not None else bilan_params_defaut()),
          "cout_construction_m2_sdp": float(cout_construction_m2),
          "marge_cible_pct": float(marge_frais_pct),
          "cout_vrd_base": vrd}
    b = compute_bilan(float(shab_vendable_m2), float(surface_terrain_m2 or 0), prix,
                      hyp or Hypotheses.charger(), contexte_eco=contexte_eco,
                      bilan_params=bp, prix_neuf=prix_neuf)
    # RETOUCHES-1 (lot B.8) — la source ET la fenêtre du prix DVF (n ventes, rayon effectif, période,
    # type) accompagnent la médiane : le bilan affiche « Estimé » + sous-ligne sourcée, jamais un €/m² nu.
    marche = {"median": prix.get("median"), "fiabilite": prix.get("fiabilite"), "n": prix.get("n"),
              "rayon_m": prix.get("radius_m"), "periode": prix.get("periode"),
              "type_prix": prix.get("type_prix")}
    if not b.charge_fonciere:
        # prix insuffisant / surface nulle → on ne fabrique pas de chiffre creux (doctrine)
        return {"calculable": False, "fiabilite": b.fiabilite, "raison": b.verdict, "marche": marche}
    cf = b.charge_fonciere
    out: dict = {
        "calculable": True,
        "fiabilite": b.fiabilite,               # le résultat HÉRITE de la fiabilité du prix (fiable/fragile)
        "inputs": {
            "cout_construction_m2": round(float(cout_construction_m2)),
            "marge_frais_pct": round(float(marge_frais_pct), 1),
            "prix_demande_eur": round(float(prix_demande_eur)) if prix_demande_eur else None,
        },
        "shab_vendable_m2": round(float(shab_vendable_m2)),
        # DIRE LE COÛT-PLANCHER : le coût porte sur la SDP de PLANCHER (= vendable ÷ rendement),
        # pas sur la surface vendable affichée → l'écran l'explique (sinon calcul de tête faux).
        "sdp_plancher_m2": b.calc.get("sdp"),
        "coef_rendement": float(Hypotheses.charger().coef_rendement),
        "terrain_m2": round(float(surface_terrain_m2 or 0)),
        "prix_sortie_median": prix.get("median"),
        "ca": b.ca,
        # VRD/aménagements servis (hypothèse DITE) : base €/m² + total, jamais un 0 masqué.
        "vrd_m2": round(vrd), "vrd_total_eur": b.calc.get("cout_vrd"),
        "charge_fonciere": cf,                  # {bas, central, haut, par_m2_terrain}
        "verdict": b.verdict,
        "avertissements": b.avertissements,
        # OUTIL-ASSEMBLAGE-FIX-3 (LOT 1) — obligation de mixité (règle/article/page/régime/borne haute),
        # pour que le PDF premium porte la MÊME mention que la fiche (plus de chiffre sans sa réserve).
        "mixite": b.mixite,
        "marche": marche,
        # M22-F C9 (additif) : termes bruts du bilan (cc_bas/cc_haut, cout_vrd, coef) — le
        # diagramme en cascade de l'argumentaire les dessine sans RIEN recalculer.
        "calc": b.calc,
    }
    if prix_demande_eur:
        pd = float(prix_demande_eur)
        supportable = cf["central"] >= pd
        ecart = cf["central"] - pd
        out["achat"] = {
            "prix_demande_eur": round(pd),
            "supportable": supportable,
            "ecart_eur": round(ecart),                                  # + = marge, − = surcoût
            "ecart_pct": round(100 * ecart / pd) if pd else None,
        }
    if mode == "achat_max":
        out["mode"] = "achat_max"
        # Identité arithmétique EXPOSÉE (jamais deux moteurs) : prix d'achat max = charge foncière.
        out["prix_achat_max"] = dict(cf)
        # Dérivation ligne à ligne, dans le sens de la lecture inverse (prix de sortie → foncier).
        steps = [{"label": st.label, "formule": st.formule, "valeur": st.valeur,
                  "source": st.source, "prov": st.prov} for st in (b.steps or [])]
        steps.append({
            "label": "Prix d'achat maximal admissible",
            "formule": "= la charge foncière supportable, lue comme un prix d'achat "
                       "(même équation : CA × (1 − marge & frais) − construction − VRD)",
            "valeur": f"médiane {_eur(cf['central'])} "
                      f"(fourchette {_eur(cf['bas'])} – {_eur(cf['haut'])})",
            "source": "dérivé", "prov": "derive"})
        out["steps"] = steps
        if prix_demande_eur:
            pd = float(prix_demande_eur)
            surcout = pd - cf["central"]                                # demandé − max admissible
            out["ecart_negociation"] = {
                "prix_demande_eur": round(pd),
                "prix_achat_max_eur": cf["central"],
                "demande_moins_max_eur": round(surcout),                # + = surcoût, − = marge
                "demande_moins_max_pct": round(100 * surcout / pd) if pd else None,
                "sens": "surcout" if surcout > 0 else "marge",
            }
    return out


# ═══════════════════ M33 — MODE B : RÉHABILITATION DU BÂTI EXISTANT ═══════════════════
# Lecture de fiche sur la POPULATION mode B (les 2 tiers déclassés bâti : saturé + révélé,
# arbitrage Vic 06/08 — 33 958 parcelles) : « ce bâti existant vaut au plus X à l'achat pour
# une opération de réhabilitation-revente ». MÊME sortie que le mode A (un prix d'achat max),
# mêmes conventions (coef CA = 1 − marge − frais, préséance prix secteur → commune), AUCUN
# tier touché, rien de persisté. Le coût travaux est un PARAMÈTRE CLIENT (aucune source
# Réunion fiable — le produit ne prétend pas le savoir) : le résultat est TOUJOURS Estimé
# (héritage strict : un bilan contenant un Estimé est Estimé — assumé au libellé).

#: paramètre client travaux (€/m² SHAB) — défaut arbitré Vic 06/08, TOUJOURS Estimé.
MODE_B_TRAVAUX_M2_DEFAUT = 1500.0
MODE_B_TRAVAUX_M2_MIN = 500.0
MODE_B_TRAVAUX_M2_MAX = 4000.0
#: tiers de la population mode B (arbitrage Vic 06/08) — zone PLU INFORMATIVE, jamais ABSENT.
MODE_B_TIERS = ("declasse_bati_sature", "declasse_bati_revele")
#: M59-P1 (Q4) — seuil de pertinence : sous cette SHAB, une thèse de réhabilitation n'a pas
#: de sens (bilan travaux/revente sur trop peu de surface). La section ne montre PAS le calcul,
#: elle DIT « bâti trop petit » (mesure P0 : 1 851 parcelles / 5,5 % sous ce seuil).
MODE_B_SHAB_MIN = 50.0


def _prix_bati_local(session: Session, idu: str) -> dict | None:
    """Prix de sortie BÂTI local (€/m² habitable) — médianes DVF maison/appartement,
    préséance SECTEUR → repli COMMUNE (même logique de préséance que le mode A ;
    le niveau retenu est tracé et étiqueté). Seuil d'effectif LU de la config
    (M103 P1 — seuils_effectif.mode_b_prix_local, plus jamais en dur). None si aucun prix."""
    # FIX-7 LOT 1 — lecture via la fonction UNIQUE `prix_section` / `medianes_sections_commune` (plus de
    # SELECT direct). Le Bilan mode B garde SON seuil de fiabilité (`mode_b_prix_local` = 3) : il le passe
    # en paramètre — le seuil GRAND PUBLIC (8) ne s'applique pas au mode B. Comportement inchangé.
    import statistics

    from ..dvf_secteur import medianes_sections_commune, prix_section
    from ..marche_service import seuil_effectif_local
    n_min = seuil_effectif_local("mode_b_prix_local", 3)
    # FIX-8 (2) — on expose l'EFFECTIF RÉEL (nb de ventes utilisées), pas seulement le seuil « n ≥ 3 » :
    # le prix de section à 3-7 ventes doit porter son effectif à côté de l'étiquette « Estimé ».
    cands = [(g["prix_m2"], g["n"]) for g in
             (prix_section(session, idu[:10], t, seuil=n_min) for t in ("maison", "appartement"))
             if g["prix_m2"] is not None]
    if cands:
        prix, n = max(cands)   # le type le plus cher du secteur (comportement inchangé)
        return {"prix_m2": float(prix), "n": n, "niveau": "secteur",
                "libelle": f"médiane DVF maison/appartement du secteur — {n} vente{'s' if n > 1 else ''}"}
    meds = medianes_sections_commune(session, idu[:5], ("maison", "appartement"), seuil=n_min)
    if meds:
        return {"prix_m2": float(statistics.median(meds)), "n": len(meds), "niveau": "commune",
                "libelle": f"médiane DVF maison/appartement de la commune — {len(meds)} sections "
                           "(repli : pas assez de ventes au secteur)"}
    return None


def _prix_terrain_local(session: Session, idu: str) -> dict | None:
    """M59-P1 (Q1) — prix du TERRAIN NU (€/m²) du secteur, MÊME logique de préséance que le bâti
    (secteur → repli commune) mais type_bien='terrain'. Seuil d'effectif LU de la config (M103
    P1). Sert UNIQUEMENT la comparaison « terrain nu au prix du secteur » (jamais le calcul
    réhab, qui reste sur la SHAB). None si aucune médiane terrain locale."""
    # FIX-7 LOT 1 — même fonction UNIQUE que le bâti, type 'terrain', seuil mode B (3) conservé.
    import statistics

    from ..dvf_secteur import medianes_sections_commune, prix_section
    from ..marche_service import seuil_effectif_local
    n_min = seuil_effectif_local("mode_b_prix_local", 3)
    p = prix_section(session, idu[:10], "terrain", seuil=n_min)
    if p["prix_m2"] is not None:
        # FIX-8 (2) — EFFECTIF RÉEL dans le libellé (ex. « — 7 ventes »), pas le seuil « n ≥ 3 ».
        return {"prix_m2": float(p["prix_m2"]), "n": p["n"], "niveau": "secteur",
                "libelle": f"médiane DVF terrain du secteur — {p['n']} vente{'s' if p['n'] > 1 else ''}"}
    meds = medianes_sections_commune(session, idu[:5], ("terrain",), seuil=n_min)
    if meds:
        return {"prix_m2": float(statistics.median(meds)), "n": len(meds), "niveau": "commune",
                "libelle": f"médiane DVF terrain de la commune — {len(meds)} sections (repli)"}
    return None


def _porte_mode_b(session: Session, idu: str, tier: str) -> str | None:
    """M101 A2 (arbitrage Vic) — la PORTE réelle du mode B, expliquée en français lisible,
    calée mot à mot sur la règle mesurée (AUDIT_M101 §A1.1), jamais au-delà. POINT UNIQUE :
    la fiche, les 4 documents (rehab_bloc) et l'export lisent cette phrase d'ici. Les caches
    (parcel_bati_revele / parcel_filtre_bati) restent la preuve brute, non réécrite."""
    if tier == "declasse_bati_revele":
        # garde-source M90 : table absente (base de test, install partielle) = pas de phrase
        # inventée, jamais un crash — le garde le DIT par l'absence, au point unique.
        if not session.execute(text("SELECT to_regclass('parcel_bati_revele') IS NOT NULL")).scalar():
            return None
        emprise = session.execute(text(
            "SELECT emprise_cosia_m2 FROM parcel_bati_revele WHERE idu = :i"), {"i": idu}).scalar()
        m2 = f" (~{round(float(emprise))} m²)" if emprise else ""
        return (f"L'image aérienne 2025 montre un bâtiment{m2} que les bases cartographiques "
                "n'ont pas encore enregistré — le terrain n'est pas nu.")
    if tier == "declasse_bati_sature":
        if not session.execute(text("SELECT to_regclass('parcel_filtre_bati') IS NOT NULL")).scalar():
            return None                        # garde-source M90 (cf. ci-dessus)
        row = session.execute(text(
            "SELECT ratio_pct, motif FROM parcel_filtre_bati WHERE idu = :i"),
            {"i": idu}).mappings().first()
        if row is None:
            return None                        # cache absent : pas de phrase inventée
        if (row["motif"] or "").startswith("SDP saturée"):
            return ("La surface constructible autorisée par le PLU est déjà consommée "
                    "par le bâti existant.")
        ratio = round(float(row["ratio_pct"] or 0))
        if ratio > 40:
            return (f"Le bâti existant occupe {ratio} % du terrain (mesuré sur BD TOPO et "
                    "image aérienne 2025) — il ne reste pas d'assiette pour construire.")
        return (f"Le terrain est bâti ({ratio} % d'emprise) d'un bâti récent ou d'année "
                "inconnue, et n'est pas divisible — pas d'assiette exploitable.")
    return None


def compute_mode_b(session: Session, idu: str, *,
                   travaux_m2: float | None = None,
                   run: str | None = None,
                   regime_locatif: str | None = None,
                   loyer_marche_m2: float | None = None,
                   rendement_cible_pct: float | None = None) -> dict:
    """Bilan MODE B d'une parcelle — dict de fiche, jamais persisté.

    `disponible=False` + motif hors population ou données manquantes (ABSENT explicite).
    Bilan négatif au paramètre courant : DIT honnêtement (`negatif=True`, message), jamais
    un prix négatif servi comme actionnable, jamais un masquage silencieux."""
    from .. import runs
    run = run or runs.current()
    tier = session.execute(text(
        "SELECT tier FROM parcel_p_score_v2 WHERE run_id = :r AND parcelle_id = :i"),
        {"r": run, "i": idu}).scalar()
    if tier not in MODE_B_TIERS:
        return {"disponible": False,
                "motif": "hors population mode B (réservé aux parcelles déclassées pour "
                         "cause de bâti : saturé ou révélé)"}
    porte = _porte_mode_b(session, idu, tier)   # M101 A2 — la porte réelle, en français lisible
    # COHERENCE-FIX-2 (lot A) — emprise SERVIE (BD TOPO clippé ST_Union, producteur unique
    # bati.emprise_bati_bdtopo_m2) COMPLÉTÉE par le CoSIA pour la population « révélée » (bâti
    # que BD TOPO rate) : c'est la notion NOMMÉE « emprise bâtie révélée (BD TOPO ∪ CoSIA) »,
    # explicitée au libellé (source_emprise). On NE lit plus la colonne scoring
    # p_model_bati.emprise_bati_m2 (stale/double-compte SUM ; interdite d'export, verrou V6b).
    from ..bati import emprise_bati_bdtopo_m2
    pid = session.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    emprise_bd = emprise_bati_bdtopo_m2(session, pid) if pid else 0.0
    cosia = session.execute(text(
        "SELECT emprise_cosia_m2 FROM parcel_bati_revele WHERE idu = :i"), {"i": idu}).scalar()
    emprise = max(emprise_bd, float(cosia or 0.0))
    if not emprise or float(emprise) < 20:
        return {"disponible": False, "porte": porte,
                "motif": "Absent — emprise bâtie non mesurable (< 20 m²) : pas de bilan inventé"}
    px = _prix_bati_local(session, idu)
    if px is None:
        return {"disponible": False, "porte": porte,
                "motif": "Absent — aucun prix de sortie bâti local (DVF) : pas de bilan inventé"}

    hyp = Hypotheses.charger()
    from .residuel import _niveaux_existants   # POINT UNIQUE du calcul de niveaux (M33)
    niveaux, niveaux_reels, _hsrc = _niveaux_existants(session, pid, hyp.niveaux_bati_existant_defaut)

    travaux_est_defaut = travaux_m2 is None
    travaux = float(travaux_m2) if travaux_m2 is not None else MODE_B_TRAVAUX_M2_DEFAUT
    travaux = min(max(travaux, MODE_B_TRAVAUX_M2_MIN), MODE_B_TRAVAUX_M2_MAX)
    coef_ca = round(1.0 - (hyp.marge_promoteur_pct + hyp.frais_annexes_pct), 4)

    emprise = float(emprise)
    sdp_exist = emprise * niveaux
    shab = sdp_exist / hyp.coef_plancher_habitable

    # M59-P1 (Q4) — seuil de pertinence : sous MODE_B_SHAB_MIN, on NE sert PAS le calcul
    # (thèse de réhabilitation non pertinente) mais on le DIT (jamais un tiroir muet).
    if shab < MODE_B_SHAB_MIN:
        return {"disponible": True, "trop_petit": True, "porte": porte,
                "shab_rehabilitable_m2": round(shab),
                "motif": f"Bâti trop petit (SHAB ~{round(shab)} m²) pour une thèse de réhabilitation."}

    ca = shab * px["prix_m2"] * coef_ca
    cout_travaux = shab * travaux
    achat_max = ca - cout_travaux

    # M59-P1 (Q1) — COMPARAISON terrain nu (calcul existant : DVF terrain secteur × surface,
    # Estimé). N'entre PAS dans achat_max (la formule réhab reste sur la SHAB) : c'est un
    # repère affiché. `porte_par_terrain` = le foncier vaut plus que ce que le bâti justifie.
    surface_parcelle = session.execute(text(
        "SELECT surface_m2 FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    px_terrain = _prix_terrain_local(session, idu)
    terrain_nu = None
    if px_terrain and surface_parcelle:
        valeur_terrain = round(float(surface_parcelle) * px_terrain["prix_m2"])
        # FIX-PRIX-ET-OPPORTUNITES (lot 1) + ESTIMER-2 (D-5) — une valeur de parcelle estimée ne
        # s'affiche jamais en chiffre sec : fourchette d'incertitude MESURÉE par le banc de nuit
        # (écart Q3 du rétro-test terrain, par commune) quand elle existe, sinon ±30 % historique.
        from ..estimation_prix import fourchette as _fourchette
        _dl = _em = None
        try:
            from ..pige.banc_estimer import charge_calibration as _cc
            _cal = _cc(session, "terrain", idu[:5])
            if _cal:
                _dl, _em = _cal.get("ecart_q3"), _cal.get("ecart_median")
        except Exception:  # noqa: BLE001 — calibration absente → ±30 % historique
            _dl = _em = None
        _fr = _fourchette(valeur_terrain, demi_largeur_pct=_dl,
                          ecart_median=(round(_em) if _em else None))
        terrain_nu = {
            "valeur_eur": valeur_terrain, "valeur_libelle": _eur(valeur_terrain),
            "valeur_bas_eur": _fr["bas"], "valeur_haut_eur": _fr["haut"],
            "valeur_fourchette_libelle": f"{_eur(_fr['bas'])} – {_eur(_fr['haut'])}",
            "incertitude": _fr["mention"],
            "prix_m2": round(px_terrain["prix_m2"]), "surface_m2": round(float(surface_parcelle)),
            "niveau": px_terrain["niveau"], "libelle": px_terrain["libelle"],
            "effectif": px_terrain.get("n"),   # FIX-8 (2) — nb de ventes utilisées, à côté de « Estimé »
            # FIX-9 LOT C (3) — UNITÉ de l'effectif : « ventes » au secteur (actes), « sections » au
            # repli communal (comptage de sections) ; jamais « ventes » pour des sections.
            "effectif_unite": "ventes" if px_terrain["niveau"] == "secteur" else "sections",
            "etiquette": "Estimé",
        }
    porte_par_terrain = bool(terrain_nu and terrain_nu["valeur_eur"] > achat_max)

    # M44 — SORTIE LOCATIVE, côte à côte avec la revente, JAMAIS fusionnée (point de calcul unique
    # labuse.faisabilite.defisc). Bilan au plafond réglementaire Sourcé (défaut) ou loyer marché Estimé.
    try:
        from . import defisc
        sortie_locative = defisc.sortie_locative(
            shab, cout_travaux, regime=regime_locatif,
            loyer_marche_m2=loyer_marche_m2, rendement_cible_pct=rendement_cible_pct)
    except Exception:  # noqa: BLE001 — le locatif ne casse jamais le mode B
        sortie_locative = None

    # FIX-9 LOT C (3) — EXPLIQUER pourquoi le Bilan affiche un prix que Comparer masque : il sert une
    # médiane de SECTION dès `mode_b_prix_local` (3) ventes, alors que l'affichage public exige
    # `seuil_section()` (8). On le DIT en clair, calculé depuis l'effectif réel d'un prix SECTORIEL
    # (niveau 'secteur') sous le seuil public. None si aucun prix fin (repli communal, ou ≥ 8 ventes).
    from ..dvf_secteur import seuil_section as _seuil_section
    _seuil_public = _seuil_section()
    _ns = [p["n"] for p in (px_terrain, px)
           if p and p.get("niveau") == "secteur" and p.get("n") is not None and p["n"] < _seuil_public]
    note_seuil = (f"Hypothèse de Bilan fondée sur {min(_ns)} ventes. "
                  f"Un prix de marché est publié à partir de {_seuil_public} ventes." if _ns else None)
    return {
        "disponible": True,
        "trop_petit": False,
        "population_tier": tier,
        "note_seuil": note_seuil,   # FIX-9 LOT C (3) — phrase d'explication du seuil (ou None)
        "porte": porte,           # M101 A2 — la porte réelle du mode B, en français lisible
        # M59-P1 (Q1) — surface du foncier (toujours servie, pour la ligne « hors valeur du
        # terrain »), repère « terrain nu au prix du secteur » (Estimé) + drapeau « valeur portée
        # par le terrain » (le foncier vaut plus que ce que le bâti justifie).
        "surface_parcelle_m2": round(float(surface_parcelle)) if surface_parcelle else None,
        "terrain_nu": terrain_nu,
        "porte_par_terrain": porte_par_terrain,
        # M44 — sortie LOCATIVE (plafond Sourcé / marché Estimé). None si indisponible. La revente
        # reste au niveau ci-dessous (achat_max_eur) : les deux sorties côte à côte, jamais fusionnées.
        "sortie_locative": sortie_locative,
        # HÉRITAGE STRICT (arbitrage Vic) : le paramètre travaux est TOUJOURS Estimé →
        # le prix d'achat max réhab n'est JAMAIS Sourcé — assumé au libellé.
        "etiquette": "Estimé",
        "achat_max_eur": round(achat_max),
        # M37 Lot 0.1 — POINT DE FORMATAGE UNIQUE du montant mode B : au k€ (un Estimé à
        # l'euro près contredit son étiquette). Toutes les surfaces lisent ce libellé.
        "achat_max_libelle": _eur(achat_max),
        "negatif": achat_max <= 0,
        "message_negatif": ((("bilan négatif au paramètre par défaut — ajuster le coût "
                              "travaux selon l'état constaté") if travaux_est_defaut else
                             (f"bilan négatif à {round(travaux)} €/m² de travaux — le marché "
                              "local n'absorbe pas cette hypothèse"))
                            if achat_max <= 0 else None),
        "composantes": {
            "surface": {
                "emprise_bati_m2": round(emprise),
                "niveaux": round(niveaux, 1),
                "niveaux_reels": niveaux_reels,
                "niveaux_etiquette": ("Sourcé — étages/hauteur BD TOPO"
                                      if niveaux_reels else
                                      "Estimé — 1 niveau supposé (hauteur non mesurée)"),
                "sdp_existante_m2": round(sdp_exist),
                "shab_rehabilitable_m2": round(shab),
                "source_emprise": "emprise révélée = max(BD TOPO clippé éd. 2026-06-15, CoSIA PVA 2025)",
                "etiquette_emprise": "Sourcé",
            },
            "prix_sortie": {
                "prix_m2": round(px["prix_m2"]),
                "niveau": px["niveau"], "libelle": px["libelle"],
                "effectif": px.get("n"),   # FIX-8 (2) — nb de ventes utilisées (le libellé le porte déjà)
                "effectif_unite": "ventes" if px["niveau"] == "secteur" else "sections",   # FIX-9 LOT C (3)
                "etiquette": "Sourcé (DVF)",
                # M59-P1 (Q3) — périmètre DIT (pas d'harmonisation des moteurs, juste l'honnêteté) :
                # le mode B lit des médianes sectorielles pré-agrégées, SANS rayon adaptatif (≠ le
                # tiroir Marché qui, lui, élargit 500→1500 m).
                "perimetre": "médiane secteur→commune, sans rayon adaptatif",
            },
            "travaux": {
                "hypothese_m2": round(travaux),
                "defaut_m2": round(MODE_B_TRAVAUX_M2_DEFAUT),
                "bornes": [round(MODE_B_TRAVAUX_M2_MIN), round(MODE_B_TRAVAUX_M2_MAX)],
                "etiquette": "ESTIMÉ",
                "libelle": (f"coût travaux : hypothèse ~{round(travaux)} €/m² (ESTIMÉ) — "
                            "à ajuster selon l'état constaté du bâti"),
            },
            "frais_marge": {
                "coef_ca": coef_ca,
                "libelle": f"marge {hyp.marge_promoteur_pct:.0%} + frais {hyp.frais_annexes_pct:.0%} "
                           "du CA (mêmes conventions que le mode A)",
                "etiquette": "Estimé (conventions de bilan)",
            },
        },
        "formule": ("prix d'achat max réhab = SHAB × prix de sortie × coef CA − SHAB × travaux "
                    f"= {round(shab)} × {round(px['prix_m2'])} × {coef_ca} − "
                    f"{round(shab)} × {round(travaux)}"),
        "avertissement": ("Estimé — ni un prix ni une promesse ; sans donnée d'état du bâti, "
                          "l'incertitude est portée par le paramètre travaux. Sortie = revente "
                          "(homogène mode A)."),
    }
