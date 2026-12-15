"""Calcul de pré-faisabilité : enveloppe constructible + fourchette de capacité.

Principe (Saint-Paul : emprise au sol le plus souvent NON réglementée) → la capacité
est bornée par les RECULS (enveloppe au sol — calculée sur la GÉOMÉTRIE RÉELLE quand
disponible), la HAUTEUR hé (niveaux) et la PLEINE TERRE imposée, puis MODULÉE par les
contraintes réunionnaises (pente/PPR/littoral/SAR).

Deux scénarios de stationnement sont présentés (au sol / sous-sol-silo). Tout est tracé
à sa règle source ; tout résultat est une FOURCHETTE ; toute hypothèse est signalée.
On n'invente jamais d'emprise.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace

from .zonage import A_VERIFIER, EXEMPT, NON_MODELISABLE, ZoneRules

SEUIL_EXIGU_M2 = 5.0  # en deçà, le contour inseté est considéré vidé → "trop exigu"

# hé prudent (~R+2) des zones U/AU des communes NON outillées (config/plu_<commune>.yaml absent).
# SOURCE UNIQUE du défaut générique (M-N P1-13) : partagée par le champ de dataclass ci-dessous ET
# par zonage._zone_generique, pour que l'estimation d'une commune sans YAML ne LISE JAMAIS le
# YAML Saint-Paul (emprunt à la commune la mieux calibrée = faux « générique »).
HE_DEFAUT_GENERIQUE_M = 9.0

# RECETTE-6 (E2, BLOQUANT) → TESTS-1 lot 1 : les BORNES DE VRAISEMBLANCE des champs saisis « à
# l'unité » (€/m²) vivent ICI, dans la source unique auditée des valeurs de coût/marché — pas dans
# un module d'export (le littéral MAX_COUT_CONSTRUCTION_M2 posé dans financier_bilan.py re-créait
# le motif du bug 2100 que test_hypotheses_source_unique interdit). Au-delà de ces bornes, la
# valeur saisie n'est PAS un prix au m² (probable prix TOTAL) : le document ne publie aucun
# verdict, il nomme le champ. Bornes larges — on attrape l'ordre de grandeur, pas le marché.
MAX_PRIX_SORTIE_M2 = 20_000.0               # €/m² habitable — aucun prix de sortie ne dépasse cet ordre
MAX_COUT_CONSTRUCTION_M2 = 8_000.0          # €/m² plancher — aucun coût de construction ne le dépasse
MAX_PRIX_BAILLEUR_M2 = 12_000.0             # €/m² — prix de vente au bailleur social

# SOURCES-1 lot 5 — cache module de la fourchette de coût SOURCÉE (cout_construction_ref).
# None = pas encore lu ; (None,) = lu, table absente/vide (repli constantes du dataclass).
_COUTS_REF_CACHE: tuple | None = None


def _couts_construction_reference() -> tuple[float, float, str] | None:
    """(bas, haut, millésime) de la ligne SERVIE de `cout_construction_ref`, lue UNE fois par
    process (la table ne bouge qu'à l'ingestion). Toute erreur (pas de base, table absente)
    → None : les défauts du dataclass restent le repli — jamais un bilan cassé."""
    global _COUTS_REF_CACHE  # noqa: PLW0603 — cache module assumé (une lecture par process)
    if _COUTS_REF_CACHE is not None:
        return _COUTS_REF_CACHE[0] if _COUTS_REF_CACHE else None
    try:
        from ..db import session_scope
        from ..ingestion.cout_construction import couts_servis
        with session_scope() as s:
            ref = couts_servis(s)
    except Exception:  # noqa: BLE001 — environnement sans base : repli constantes
        ref = None
    _COUTS_REF_CACHE = (ref,) if ref is not None else ()
    return ref


@dataclass
class Hypotheses:
    etage_m: float = 3.0
    coef_occupation: float = 0.45        # emprise constructible → emprise réellement bâtie au sol
    coef_rendement: float = 0.80         # surface de plancher BRUTE → surface HABITABLE vendable
    logement_m2_bas: float = 65.0
    logement_m2_haut: float = 80.0
    place_m2: float = 25.0
    densite_logts_ha_par_niveau: float = 30.0   # plafond densité = ce taux × niveaux (logts/ha)
    recul_voirie_defaut_m: float = 5.0
    recul_limites_defaut_m: float = 3.0
    # --- Bilan promoteur (PARTIE 1) ---
    # Coûts de construction PRUDENTS pour La Réunion (audit O2) : collectif en contexte
    # insulaire — matériaux importés, normes para-cycloniques/sismiques — les 1 800-2 200 €/m²
    # « métropole » sous-estimaient le coût et SUR-estimaient donc la charge foncière.
    # Le défaut doit être prudent, pas optimiste ; tunable via hypotheses_faisabilite (YAML).
    cout_construction_m2_bas: float = 2300.0    # coût au m² de SURFACE DE PLANCHER (borne basse)
    cout_construction_m2_haut: float = 2800.0   # idem (borne haute)
    # Le coût se rapporte à la surface de PLANCHER, pas à l'habitable vendu (audit O2) :
    # plancher ≈ habitable × 1.15 (circulations, gaines, murs).
    coef_plancher_habitable: float = 1.15
    marge_promoteur_pct: float = 0.09           # marge promoteur (% du CA) — 8–10 %, à affiner
    frais_annexes_pct: float = 0.12             # honoraires, commercialisation, financier, aléas (% du CA)
    # VRD / viabilisation de base (€/m² de terrain) — hypothèse par défaut DITE de la calculette
    # (source unique YAML, comme le coût/la marge), jamais un 0 silencieux. La fiche servie garde SA
    # VRD calibrée par secteur (registre bilan_params) ; cette valeur-ci ne pilote QUE les défauts
    # de la calculette/Banquier/Argumentaire (générique, « estimée, à confirmer par devis local »).
    cout_vrd_base_m2: float = 90.0
    dvf_radius_m: float = 1500.0                # rayon de recherche des ventes DVF comparables
    dvf_min_ventes: int = 8                     # en deçà, prix DVF jugé non fiable
    # --- Potentiel résiduel (Lot B) — PLACEHOLDERS ---
    niveaux_bati_existant_defaut: float = 1.0   # niveaux supposés du bâti existant (aucune hauteur — ni LiDAR ni BD TOPO)
    sous_densite_seuil_pct: float = 40.0        # seuil du taux d'emprise sous lequel = « sous-densité »
    # DONNEES-FIX-1 lot C — l'emprise BD TOPO est l'emprise du TOIT (débords ~5 %) ; on la ramène à
    # l'emprise de PLANCHER pour rester sur la MÊME convention de surface de plancher que le plafond
    # `surface_plancher_m2` (= emprise de plancher × niveaux, sans coefficient par niveau). Volontairement
    # proche de 1 : un coefficient plus agressif sur l'existant SEUL surestimerait le résiduel (asymétrie
    # avec le plafond) — le biais même que ce lot corrige.
    coef_sdp_existante: float = 0.95
    he_defaut_generique_m: float = HE_DEFAUT_GENERIQUE_M   # hé prudent des zones U/AU NON outillées (≈ R+2)
    # --- Prescriptions GPU (Décisions 3.b / 3.c) ---
    pct_lls: float = 0.0              # % de logements aidés (validé Vic : 30 % — Art. 2 règlement PLU)
    prix_m2_lls: float = 0.0          # prix de sortie €/m² des logements aidés (PLACEHOLDER, 0 = non calibré)
    majoration_vrd_pluvial: float = 0.0  # % de majoration du coût (VRD) en zonage eaux pluviales (PLACEHOLDER)
    # Seuils de DÉCLENCHEMENT de la clause de mixité (Art. 2 règlement PLU — SOURCÉS, non placeholder).
    # Clause déclenchée si SDP ≥ seuil OU logements ≥ seuil OU terrain > seuil (logique OU du texte).
    mixite_sdp_seuil_m2: float = 1500.0       # « SDP ≥ 1 500 m² » (bornes 1500/1800 du texte)
    mixite_logements_seuil: float = 20.0      # « programme de 20 logements ou plus »
    mixite_terrain_seuil_m2: float = 6000.0   # « terrain d'habitation de plus de 6 000 m² »
    # OUTIL-ASSEMBLAGE-FIX-1 (LOT 3) — seuil HAUT du régime À BANDES : quand la commune le DÉCLARE
    # (Saint-Paul : 1 800 m², Art. 2 règlement PLU pp. 106-107), la clause se déclenche sur le PROGRAMME
    # chiffré (pas le gabarit) et distingue le plein régime (≥ seuil haut → quota LLS) de la bande
    # intermédiaire (seuil bas–seuil haut → accession sociale, quota au nombre de logements). 0 = pas de
    # régime à bandes → déclenchement HISTORIQUE sur le gabarit (autres communes, inchangées).
    mixite_sdp_seuil_haut_m2: float = 0.0
    # --- Provenance D'AFFICHAGE (M-N P1-13, n'altère AUCUN calcul) ---
    # commune servie (traçabilité) et RÉFÉRENCE SOURCÉE des seuils de mixité : renseignée UNIQUEMENT
    # si le YAML de la commune la DÉCLARE explicitement (`mixite_source_ref`, ex. « Art. 2 règlement
    # PLU »). La seule présence des NOMBRES (souvent recopiés de Saint-Paul dans les YAML communaux)
    # ne suffit pas à en faire un Sourcé : None → étiquette « Estimé — seuils par défaut », JAMAIS
    # l'Art. 2 d'une autre commune (un Estimé emprunté présenté en Sourcé est interdit — boussole).
    commune: str | None = None
    mixite_source_ref: str | None = None
    # OUTIL-ASSEMBLAGE-FIX-2 (LOT 1/2) — citation AFFICHÉE de la clause (article + page du règlement),
    # pour que l'écran Assemblage porte l'obligation comme la fiche. Renseignés UNIQUEMENT si le YAML
    # de la commune les DÉCLARE (jamais empruntés à une autre commune).
    mixite_article: str | None = None
    mixite_page: str | None = None
    # M94 — source de la conversion place→m² : renseignée UNIQUEMENT si le YAML de la commune la
    # DÉCLARE au règlement (ex. Cilaos « 1 place = 25 m² »). Sinon place_m2 (=25) est de la MODÉLISATION
    # (Estimé), jamais une norme locale déguisée. Voyage avec la valeur (marquage M-PLU-REF-B).
    place_m2_source_ref: str | None = None

    @classmethod
    def charger(cls, commune: str | None = None) -> "Hypotheses":
        """Hypothèses depuis la section `hypotheses_faisabilite` du YAML PLU de la COMMUNE (config
        éditable sans toucher au code).

        M-N P1-13 — `commune` est propagée par les appelants (paramètre optionnel, back-compat) :
          - `commune=None` → Saint-Paul (comportement historique : pilote & tests) ;
          - commune OUTILLÉE (config/plu_<slug>.yaml) → SA section `hypotheses_faisabilite` ;
          - commune SANS YAML → DÉFAUTS DU DATACLASS, JAMAIS Saint-Paul (plus d'emprunt silencieux
            des seuils/coûts de la commune la mieux calibrée).
        On mémorise la provenance des seuils de mixité (`mixite_source`) pour l'affichage."""
        from .zonage import hypotheses_faisabilite, _hypotheses_ile
        h = hypotheses_faisabilite(commune)
        out = cls()
        out.commune = commune
        # M-PLU-REF — BASE île-générique (source neutre `hypotheses_ile.yaml`), PUIS override commune
        # (commune-spécifique + toute valeur calibrée par la commune). Valeurs identiques aux défauts →
        # AUCUN calcul ne bouge (correction de chemin, golden = baseline).
        # SOURCES-1 lot 5 — la fourchette de coût de construction SORT du code : lue de la
        # table sourcée `cout_construction_ref` (ligne servie « labuse_promotion », valeurs
        # identiques 2300/2800 → aucun calcul ne bouge), REPLI silencieux sur les défauts du
        # dataclass si la table est absente/vide (tests sans base, environnements neufs) ;
        # un YAML de commune qui calibre ces coûts garde la main (appliqué APRÈS).
        ref = _couts_construction_reference()
        if ref is not None:
            out.cout_construction_m2_bas, out.cout_construction_m2_haut = ref[0], ref[1]
        for k, v in {**_hypotheses_ile(), **h}.items():
            if hasattr(out, k) and isinstance(v, (int, float)):
                setattr(out, k, float(v))
        # Source AFFICHÉE des seuils de mixité : « Art. 2 » SEULEMENT si le YAML de la commune la
        # DÉCLARE (mixite_source_ref) — des nombres recopiés de Saint-Paul ne sont pas un Sourcé.
        _ref = h.get("mixite_source_ref")
        out.mixite_source_ref = _ref.strip() if isinstance(_ref, str) and _ref.strip() else None
        # OUTIL-ASSEMBLAGE-FIX-2 — citation (article + page), déclarée par la commune seule.
        for _k in ("mixite_article", "mixite_page"):
            _v = h.get(_k)
            if isinstance(_v, str) and _v.strip():
                setattr(out, _k, _v.strip())
        # M94 — idem pour la conversion place→m² : Sourcé SEULEMENT si le règlement de la commune le dit.
        _pref = h.get("place_m2_source_ref")
        out.place_m2_source_ref = _pref.strip() if isinstance(_pref, str) and _pref.strip() else None
        return out


# FAISABILITE-1 (lot D) — HYPOTHÈSES MODIFIABLES par l'utilisateur (« et si… »). Ce sont les seules
# lignes ESTIMÉES du calcul (jamais un Sourcé). Chaque entrée : clé d'affichage, libellé, champ(s)
# Hypotheses ciblé(s), unité, bornes de vraisemblance (hors bornes = ignoré, jamais un calcul détourné),
# et `pct` (valeur stockée en fraction 0-1, affichée/saisie en %). L'override N'EST JAMAIS persisté en
# base : il vit dans le projet (doctrine 09/09), ne resservira pas sur une autre parcelle.
# RETOURS-15 C3 (P17) — SEULES trois VRAIES hypothèses de modélisation restent éditables : occupation
# du gabarit, rendement SDP → habitable, surface moyenne par logement. Les valeurs FIXÉES PAR LE PLU
# (hauteur d'un niveau, densité logts/ha/niveau, surface d'une place de stationnement) ne sont JAMAIS
# des hypothèses (décision Vic) — elles sont retirées des champs modifiables (elles restent servies par
# le moteur, non éditables). Un override sur une clé retirée est ignoré (clé blanche seulement).
HYP_EDITABLES = [
    {"key": "coef_occupation", "label": "Occupation du gabarit", "champs": ["coef_occupation"],
     "unite": "%", "pct": True, "min": 10.0, "max": 100.0},
    {"key": "coef_rendement", "label": "Rendement SDP → habitable", "champs": ["coef_rendement"],
     "unite": "%", "pct": True, "min": 50.0, "max": 100.0},
    {"key": "logement_m2", "label": "Surface moyenne / logement", "champs": ["logement_m2_bas", "logement_m2_haut"],
     "unite": "m²", "pct": False, "min": 20.0, "max": 200.0},
]
_HYP_EDIT_BY_KEY = {e["key"]: e for e in HYP_EDITABLES}


def appliquer_overrides_hypotheses(hyp: "Hypotheses", overrides: dict) -> dict:
    """Applique les surcharges éditables sur `hyp` (bornées, clés blanches SEULEMENT). Renvoie les
    surcharges RETENUES (clé → valeur en unité d'affichage), pour tracer ce qui a bougé. Toute clé
    inconnue ou hors bornes est IGNORÉE (jamais une valeur inventée ni un calcul détourné)."""
    retenues: dict = {}
    for key, raw in (overrides or {}).items():
        spec = _HYP_EDIT_BY_KEY.get(key)
        if spec is None or not isinstance(raw, (int, float)):
            continue
        val = float(raw)
        if val < spec["min"] or val > spec["max"]:
            continue
        interne = val / 100.0 if spec["pct"] else val   # % affiché → fraction stockée
        for champ in spec["champs"]:
            setattr(hyp, champ, interne)
        retenues[key] = val
    return retenues


def hypotheses_modifiables(hyp: "Hypotheses") -> list[dict]:
    """État courant des hypothèses éditables (valeur en unité d'affichage) — sert le front (champs
    éditables + bouton « revenir aux hypothèses LABUSE »)."""
    out = []
    for e in HYP_EDITABLES:
        champ0 = e["champs"][0]
        if e["key"] == "logement_m2":
            brut = (float(getattr(hyp, "logement_m2_bas")) + float(getattr(hyp, "logement_m2_haut"))) / 2.0
        else:
            brut = float(getattr(hyp, champ0))
        val = round(brut * 100.0, 1) if e["pct"] else round(brut, 1)
        out.append({"key": e["key"], "label": e["label"], "valeur": val,
                    "unite": e["unite"], "min": e["min"], "max": e["max"]})
    return out


@dataclass
class Contraintes:
    pente_pct: float | None = None
    alea_ppr: str | None = None
    bande_littorale: bool = False
    # PPR-UNIQUE-1 (E-006) — part (0..1) de la parcelle réellement DANS la bande littorale.
    littoral_pct: float = 0.0
    agricole_sar: bool = False
    libelles: list[str] = field(default_factory=list)


@dataclass
class Step:
    label: str
    formule: str
    valeur: str
    source: str
    # Provenance d'AFFICHAGE de la ligne (transparence, n'altère AUCUN calcul) :
    # "sourcee" = donnée réelle (ex. prix DVF) · "estimee" = hypothèse/param calibrable
    # (coût construction, VRD, marge) · "derive" = résultat calculé à partir des lignes ci-dessus
    # · "" = non qualifié (étapes de faisabilité). Sérialisé tel quel pour la fiche.
    prov: str = ""


@dataclass
class Faisabilite:
    zone: str
    zone_resolue: str | None
    constructible: bool
    verdict: str
    steps: list[Step]
    hypotheses: list[str]
    avertissements: list[str]
    modulation: list[str]
    fourchette: dict
    bandeau: str
    calibree: bool = True                       # False ⇒ capacité issue de l'estimation générique
    # Cause STRUCTURÉE de non-constructibilité (None si constructible). Deux familles :
    #   A « zone fermée au règlement » : {"zone_transition", "habitat_interdit"} — réversible
    #     (une 2AU peut être ouverte par modification du PLU).
    #   B « parcelle inconstructible » : {"terrain_exigu", "redhibitoire", "hauteur_indispo"} —
    #     contrainte physique/donnée, pas un interdit de zone.
    cause: str | None = None
    # RECETTE-1 A1 — quand cause == "terrain_exigu", POURQUOI l'assiette est vide (le message
    # « compte tenu des reculs » était servi à tort sur de grandes parcelles vidées par un PPR
    # rouge, un emplacement réservé ou une portion U/AU réduite — jamais par les reculs). Renseigné
    # par parcel_faisabilite depuis la base ; None ⇒ repli « reculs » (tests purs, assemblage).
    #   'reculs' | 'ppr_rouge' | 'emplacement_reserve' | 'ebc' | 'contraintes' | 'portion_reduite'
    #   | 'hors_rouge_trop_petit' | 'hors_rouge_sans_acces' | 'hors_rouge_invalide'  (PPR-PARTIEL-A lot 2)
    exigu_raison: str | None = None


_BANDEAU = (
    "Pré-faisabilité indicative sur règlement PLU public — ne remplace pas une "
    "étude de faisabilité réglementaire par un professionnel."
)


def _is_num(x) -> bool:
    return isinstance(x, (int, float))


def _rng(lo: float, hi: float) -> tuple[int, int]:
    return max(0, math.floor(lo)), max(0, math.ceil(hi))


# RECETTE-1 A1 — verdict d'assiette vide, par RAISON réelle (plus de « compte tenu des reculs »
# générique). Même fourchette (0) dans tous les cas : ce qui change, c'est QUI vide l'assiette.
_ASSIETTE_VIDE_LIB = {
    # MOTEUR-VERITE-FIX-1 (LOT 3, V6) — cette raison n'est posée QUE si le rouge est DOMINANT
    # (≥ 50 % mesuré, cf. db.py) : seule la part rouge est retirée, le message le dit — plus
    # jamais « couverte par le PPR » sur une touche de 9 % (le % mesuré est ajouté au verdict).
    "ppr_rouge": ("Majoritairement en zone rouge du PPR — la part rouge est retirée de l'assiette "
                  "et le reste ne porte aucune emprise exploitable. Non constructible en l'état.",
                  "0 m² (part rouge du PPR retirée)"),
    # MOTEUR-VERITE-FIX-8 LOT 2 — le libellé dit ce qui est MESURÉ : l'emplacement réservé ÉPUISE
    # l'assiette APRÈS RECULS (il n'est pas affirmé qu'il couvre toute la parcelle — BO0312).
    "emplacement_reserve": ("Emplacement réservé : l'emprise constructible résiduelle APRÈS RECULS "
                            "est épuisée par l'emplacement réservé (terrain réservé à un projet public).",
                            "0 m² (emplacement réservé)"),
    "ebc": ("Espace boisé classé couvrant la parcelle — inconstructible (Art. L113-1 CU).",
            "0 m² (espace boisé classé)"),
    "contraintes": ("Contraintes géométriques certaines (PPR rouge, PEB A/B, marchepied DPF, "
                    "ravine, 50 pas géométriques) couvrant la parcelle — aucune emprise résiduelle.",
                    "0 m² (contraintes certaines)"),
    "portion_reduite": ("Portion constructible U/AU trop réduite sur cette parcelle à cheval — "
                        "l'assiette constructible se vide une fois les reculs appliqués.",
                        "≈ 0 m² (portion U/AU réduite)"),
    # PPR-PARTIEL-A lot 2 — garde-fous de la partie hors zone rouge (motif explicite, jamais un 0 muet).
    "hors_rouge_trop_petit": ("Parcelle touchée par une zone rouge PPR — la partie hors zone rouge "
                              "d'un seul tenant est inférieure à 200 m², trop exiguë pour un projet.",
                              "0 m² (partie hors zone rouge < 200 m²)"),
    "hors_rouge_sans_acces": ("Parcelle touchée par une zone rouge PPR — la partie hors zone rouge, "
                              "enclavée derrière le rouge, n'a pas d'accès à la voie.",
                              "0 m² (partie hors zone rouge sans accès à la voie)"),
    "hors_rouge_invalide": ("Parcelle touchée par une zone rouge PPR — la partie hors zone rouge n'a "
                            "pas pu être découpée de façon fiable (géométrie invalide), servie à 0.",
                            "0 m² (découpage hors zone rouge indisponible)"),
}


def _verdict_assiette_vide(raison: str | None, recul_used: float) -> tuple[str, str]:
    lib = _ASSIETTE_VIDE_LIB.get(raison or "")
    if lib:
        return lib
    # 'reculs' (défaut) — parcelle réellement étroite : le contour inseté se vide par les reculs.
    return (f"Terrain trop exigu compte tenu des reculs ({recul_used:g} m) — non constructible "
            "en l'état (le contour inseté se vide).", "≈ 0 m² (contour vidé)")


# CHASSE-FIX-2 (D04) — la RAISON fine du terrain exigu (RECETTE-1 A1), formulée « Non retenue — … »
# pour le client. Le mot « exigu » / « terrain trop » est TOUJOURS présent (invariant du mandat :
# avant, « exigu » n'apparaissait 0 fois dans le payload servi — 71 252 parcelles muettes).
_EXIGU_LIB = {
    "ppr_rouge": "terrain trop étroit une fois retirée la zone rouge du PPR",
    "emplacement_reserve": "terrain trop étroit une fois retiré l'emplacement réservé",
    "ebc": "terrain trop étroit une fois retiré l'espace boisé classé",
    "contraintes": "terrain trop étroit une fois retirées les contraintes géométriques certaines",
    "portion_reduite": "portion constructible U/AU trop réduite sur cette parcelle à cheval (terrain exigu)",
    "reculs": "terrain trop étroit une fois appliqués les reculs réglementaires",
    # PPR-PARTIEL-A lot 2 — la partie hors zone rouge existe mais n'est pas exploitable.
    "hors_rouge_trop_petit": "partie hors zone rouge d'un seul tenant inférieure à 200 m² (terrain exigu)",
    "hors_rouge_sans_acces": "partie hors zone rouge sans accès à la voie (enclavée derrière le rouge)",
    "hors_rouge_invalide": "partie hors zone rouge non découpable de façon fiable (géométrie invalide)",
}


# CHASSE-FIX-2 (D03, arbitrage Vic) — DEUX familles de cause, deux discours :
#  · CERTAINE (verdict ferme « pas de potentiel ») → « Non retenue — … », SDP 0 NOMMÉE servie ;
#  · IGNORANCE (on ne SAIT pas) → « Analyse incomplète — … », SDP ∅ (jamais un 0), cohérent avec
#    C26 (NULL ≠ 0) et la bande NC. `capacite_nulle` = 0 calculé fermement → certaine.
_CAUSES_CERTAINES = {"zone_non_constructible", "terrain_exigu", "habitat_interdit",
                     "redhibitoire", "capacite_nulle"}


def cause_certaine(cause: str | None) -> bool:
    """True si la cause est un VERDICT ferme (pas de potentiel) → SDP 0 nommée ; False pour une
    cause d'IGNORANCE (zone_non_resolue/hors_plu/regle_plu_non_validee/hauteur_indispo/indetermine)
    → SDP ∅ + « Analyse incomplète ». None (parcelle calculée) → False."""
    return bool(cause) and cause.partition(":")[0] in _CAUSES_CERTAINES


def cause_libelle(cause: str | None, exigu_raison: str | None = None) -> str | None:
    """CHASSE-FIX-2 (D04) — traduit la cause STRUCTURÉE d'un résiduel (parcel_residuel.cause) en
    libellé CLIENT, servi et affiché PARTOUT (fiche, liste, Dossier PDF, Copilote). Avant, la
    cause du run n'était traduite par AUCUN lecteur. None ⇒ parcelle calculée (pas de cause).

    Préfixe selon la famille (cause_certaine) : « Non retenue — » (verdict ferme) vs « Analyse
    incomplète — » (ignorance, cohérent NC/C26). `exigu_raison` (fine, RECETTE-1 A1) affine le
    message terrain_exigu ; absent, on nomme quand même « terrain trop étroit »."""
    if not cause:
        return None
    head, _, zone = cause.partition(":")
    # CHASSE-INVARIANTS-FIX-1 Lot 3 (E-10) — parcelle « Hors classement » : écartée en dur par la
    # cascade (route, DPF, forêt publique…). La raison est portée APRÈS les « : » par le scoring.
    if head == "hors_classement":
        return f"Exclue : {zone}." if zone else "Exclue : hors classement (écartée par la cascade)."
    # ── causes CERTAINES (« Non retenue ») ──
    if cause == "terrain_exigu":
        return "Non retenue — " + _EXIGU_LIB.get(exigu_raison or "reculs", _EXIGU_LIB["reculs"]) + "."
    if head == "zone_non_constructible":
        return f"Non retenue — zone {zone} inconstructible au PLU." if zone else \
            "Non retenue — zone inconstructible au PLU."
    if head == "habitat_interdit":
        return f"Non retenue — habitat interdit en zone {zone}." if zone else \
            "Non retenue — habitat interdit par le règlement."
    if head == "redhibitoire":
        return "Non retenue — contrainte rédhibitoire couvrant toute la parcelle."
    if head == "capacite_nulle":
        return "Non retenue — capacité constructible nulle au règlement."
    # ── causes d'IGNORANCE (« Analyse incomplète ») ──
    # MOTEUR-VERITE-FIX-3 LOT 3 — verdict constructible mais capacité NON chiffrable (SDP ∅ :
    # site protégé AC2, plafond d'habitat A/N, hauteur propre par rue, littoral prospectif) :
    # l'inconnu RESTE inconnu à travers le résiduel et le score, jamais un 0.
    if head == "capacite_a_verifier":
        return ("Analyse incomplète — capacité à vérifier (constructible, aucune capacité "
                "chiffrée sans instruction).")
    if head == "regle_plu_non_validee":
        secteur = f" pour la zone {zone}" if zone else ""
        return f"Analyse incomplète — la surface constructible ne peut pas être chiffrée par Labuse{secteur}."
    if head == "zone_non_resolue":
        return f"Analyse incomplète — zone {zone} hors du PLU outillé." if zone else \
            "Analyse incomplète — zone hors du PLU outillé."
    if head == "hors_plu":
        return "Analyse incomplète — parcelle hors du PLU outillé."
    if head == "hauteur_indispo":
        return "Analyse incomplète — hauteur de référence indisponible."
    # EXIGU-FIX-1 — le ré-examen géométrique n'a pas pu établir une assiette nette fiable (contraintes
    # superposées, portion U/AU incohérente, géométrie non réparable) : IGNORANCE, jamais « trop étroit ».
    if head == "assiette_a_verifier":
        return ("Analyse incomplète — assiette constructible à vérifier (géométrie : contraintes "
                "superposées, portion U/AU ou reculs à confirmer).")
    if head == "bati_non_ingere":
        return "Analyse incomplète — couche bâtiments non ingérée."
    if head == "surface_incertaine":
        return "Analyse incomplète — surface incertaine : le plan et le cadastre ne concordent pas."
    return "Analyse incomplète — potentiel non calculable."


def faisabilite_surface_incertaine(zone: str | None) -> "Faisabilite":
    """CONTENANCE-1 (garde-fou) — contenance < moitié du dessin : la surface est INDÉTERMINÉE, on ne
    calcule NI sur la contenance NI sur le dessin. Renvoie une faisabilité « Analyse incomplète » :
    SDP ∅ (fourchette sans surface_plancher_m2), aucune capacité. Cause d'IGNORANCE (pas certaine)
    → bande NC au scoring. Les deux chiffres restent affichés par la fiche (payload)."""
    return Faisabilite(zone or "?", zone, False, cause_libelle("surface_incertaine"),
                       [], [], [], [], {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                       _BANDEAU, calibree=True, cause="surface_incertaine")


def faisabilite_ppr_rouge_secteur(zone: str | None, pct: int) -> "Faisabilite":
    """MOTEUR-VERITE-FIX-4 LOT 4 — secteur d'habitat A/N sous PPR ROUGE dominant SANS reste
    exploitable : le contrôle du plan de prévention s'applique TOUJOURS, le plafond d'habitat
    du secteur ne rouvre rien dans la zone rouge (AL0165, 100 % R2, relecture FIX-4)."""
    return Faisabilite(zone or "?", None, False,
                       f"Non constructible — PPR zone rouge (inconstructible, L562-1) sur "
                       f"~{pct} % de la parcelle ; le plafond d'habitat du secteur ne "
                       "s'applique pas dans la zone rouge.",
                       [], [], [], [], {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                       _BANDEAU, calibree=True, cause="redhibitoire")


def faisabilite_secteur_habitat(zone: str | None, zone_fam: str | None, sect: dict,
                                surface_m2: float | None = None,
                                avert_ppr: str | None = None) -> "Faisabilite":
    """MOTEUR-VERITE-FIX-1 LOT 4 / FIX-2 LOT B — SECTEUR D'HABITAT d'une zone agricole/naturelle
    (Aba, Arh, Nrh, Nba…) : le règlement ADMET l'habitat NEUF plafonné (règle calibrée, citée).

    FIX-2 LOT B (relecture indépendante) — le plafond est un PLAFOND, pas une capacité : aucune
    enveloppe (reculs, hauteur) n'est calibrée sur ces secteurs, la capacité ne peut donc pas
    être ÉTABLIE → le verdict reste « constructible sous conditions, plafonné à X m² » mais la
    fourchette ne porte AUCUN chiffre (SDP ∅, « capacité à vérifier »). Le plafond est servi à
    part (`plafond_secteur_m2`, informatif) : « par unité foncière » quand le texte dit « limite
    totale » (un permis multi-parcelles n'additionne rien — SDP ∅ ne se somme pas) ; à
    Saint-Louis (Arh), « 50 m² PAR TRANCHE de 600 m² de terrain » → plafond = 50 × tranches
    COMPLÈTES, et « tranche incomplète : à vérifier » si le terrain n'atteint pas 600 m²."""
    z = zone or (zone_fam or "?")
    plafond = float(sect["seuil_m2"])
    src = f"{sect.get('article') or 'règlement de zone'}" + (
        f" (p. {sect['page_pdf']})" if sect.get("page_pdf") else "")
    cit = str(sect.get("citation") or "")
    par_tranche = re.search(r"par\s+tranche\s+de\s+(\d+(?:[.,]\d+)?)\s*m", cit, re.I)
    plafond_txt = f"{plafond:g} m² de surface de plancher"
    plafond_servi: float | None = plafond
    if par_tranche:
        tranche = float(par_tranche.group(1).replace(",", "."))
        plafond_txt = f"{plafond:g} m² par tranche de {tranche:g} m² de terrain"
        if surface_m2 and surface_m2 >= tranche:
            n_tr = int(surface_m2 // tranche)
            plafond_servi = plafond * n_tr
            plafond_txt += f" ({n_tr} tranche(s) complète(s) → plafond {plafond_servi:g} m²)"
        else:
            plafond_servi = None
            plafond_txt += " — tranche incomplète : à vérifier"
    elif re.search(r"limite\s+totale", cit, re.I):
        plafond_txt += " (limite TOTALE — par unité foncière, jamais sommée entre parcelles)"
    steps = [Step("Habitat admis — plafond du secteur",
                  f"construction d'habitation admise sous conditions, {plafond_txt}",
                  (f"plafond {plafond_servi:g} m²" if plafond_servi else "à vérifier"),
                  src, prov="sourcee"),
             Step("Capacité", "aucune enveloppe calibrée sur ce secteur (reculs/hauteur) — la "
                  "capacité ne peut pas être établie ici", "à vérifier", src, prov="estimee")]
    hypo = []
    if cit:
        hypo.append(f"Règle du secteur ({src}) : {cit[:300]}")
    avert = ["Conditions du règlement non modélisées (intégration au site, desserte, sols "
             "naturels…) et enveloppe non calibrée : capacité à vérifier — le plafond du "
             "règlement n'est PAS une capacité."]
    if avert_ppr:
        avert.append(avert_ppr)   # MOTEUR-VERITE-FIX-4 LOT 4 — PPR rouge partiel : prescriptions
    fourch = {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0),
              # FIX-2 LOT B — PLAFOND informatif, jamais une SDP (clé distincte, non sommable).
              "plafond_secteur_m2": plafond_servi}
    return Faisabilite(
        z, None, True,
        f"Constructible sous conditions — habitat admis en secteur {z}, plafonné à "
        f"{plafond_txt} ({src}) — capacité à vérifier.",
        steps, hypo, avert, [], fourch, _BANDEAU, calibree=True, cause=None)


def faisabilite_capacite_a_verifier(zone: str | None, verdict: str, avert: str) -> "Faisabilite":
    """MOTEUR-VERITE-FIX-2 — verdict CONSTRUCTIBLE sans capacité chiffrée (« capacité à
    vérifier ») : SUP AC2 (site inscrit/classé non distingué par la donnée), etc."""
    return Faisabilite(zone or "?", None, True, verdict, [], [], [avert], [],
                       {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                       _BANDEAU, calibree=True, cause=None)


def faisabilite_zone_non_constructible(zone: str | None, zone_fam: str | None) -> "Faisabilite":
    """EXPORTS-FIX-3 LOT 1 — zone dominante de famille A/N dont le CODE n'est pas calibré au PLU de la
    commune (`resolve_zone` → None) ET dont la seule portion U/AU est infime (écartée par la garde
    d'aire réelle). La parcelle n'est PAS « hors PLU » (None, qui masquerait la zone) : elle est en
    zone non constructible. On sert un verdict FERME « zone non constructible », jamais une capacité
    fantôme. Cause CERTAINE `zone_non_constructible:<zone>` (même famille que la garde zone_servie)."""
    z = zone or (zone_fam or "?")
    return Faisabilite(z, None, False,
                       f"Construction neuve non autorisée en zone {z}.",
                       [], [], [], [], {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                       _BANDEAU, calibree=True, cause=f"zone_non_constructible:{z}")


def faisabilite_refus_reglementaire(rules: ZoneRules) -> "Faisabilite | None":
    """MOTEUR-VERITE-FIX-6 LOT 1 — un refus réglementaire ÉTABLI (zone fermée à l'urbanisation,
    habitat interdit) ne doit JAMAIS être effacé par une garde de taille ou « capacité à vérifier ».
    Ce helper rend le verdict ferme SI la zone est un refus — à appeler AVANT les gardes micro-
    parcelle / façade (il était jusqu'ici noyé en fin d'`estimate_capacity`, donc atteint trop tard :
    AC1634 Sainte-Marie UEm 20 m² « habitat interdit » devenait « constructible, capacité à vérifier »).
    None si la zone n'est pas un refus (le calcul continue normalement)."""
    if not rules.constructible_neuf:
        return Faisabilite(rules.code, rules.via_renvoi, False,
                           f"Construction neuve non autorisée en zone {rules.code}.",
                           [], [], [], [], {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                           _BANDEAU, calibree=rules.calibree, cause="zone_transition")
    if rules.habitat == "interdit":
        return Faisabilite(rules.code, rules.via_renvoi, False,
                           "Habitat interdit au règlement — zone à vocation économique/activités "
                           "(seules exceptions : gardiennage/logement de fonction). Aucune capacité "
                           "logement calculée.",
                           [], [], [], [], {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                           _BANDEAU, calibree=rules.calibree, cause="habitat_interdit")
    return None


def estimate_capacity(rules: ZoneRules, surface_m2: float,
                      contraintes: Contraintes | None = None,
                      hyp: Hypotheses | None = None,
                      emprise_geo: tuple[float, float] | None = None,
                      extras: dict | None = None) -> Faisabilite:
    """emprise_geo = (aire_insetée_m2, recul_utilisé_m) issue de la géométrie réelle ;
    None ⇒ modèle parcelle carrée (repli, tests purs).

    FAISABILITE-1 (lot D) — `extras` (renseigné par parcel_faisabilite depuis la base) ajoute
    deux LIGNES manquantes, sans changer aucun calcul : `{er_m2, ebc_m2, greve_m2}` → une ligne
    « Espaces inconstructibles déduits » (ER/EBC/boisés déjà soustraits de l'emprise, sourcés) ;
    `mixite=True` → une ligne « Mixité sociale (LLS) » = « non modélisée » (jamais un 0 muet,
    calibrage bloqué). Ces lignes sont informatives (aucune modifie la fourchette)."""
    extras = extras or {}
    hyp = hyp or Hypotheses()
    c = contraintes or Contraintes()
    steps: list[Step] = []
    hypotheses: list[str] = []
    avert: list[str] = []
    modul: list[str] = []

    if rules.reserve_hauteur:
        avert.append(rules.reserve_hauteur)

    if not rules.calibree and getattr(rules, "hauteur_a_verifier", False):
        # PLU-FIX-1 (D1) — hauteur réglementaire non résolue : AUCUNE hauteur par défaut, capacité non calculée.
        avert.append("Zone non calibrée : hauteur réglementaire à vérifier au règlement — "
                     "capacité non calculée (aucune hauteur par défaut).")
    elif not rules.calibree:
        # M73 C2 : ne plus affirmer « commune non outillée » (la calibration couvre 23/24 communes) —
        # ici c'est la ZONE qui n'est pas calibrée finement. Aucun chemin de config côté client.
        avert.append("Capacité ESTIMÉE — zone non calibrée finement : hypothèses génériques "
                     "prudentes (reculs et hauteurs par défaut).")

    def fini(constructible, verdict, fourchette, cause=None, exigu_raison=None):
        return Faisabilite(rules.code, rules.via_renvoi, constructible, verdict,
                           steps, hypotheses, avert, modul, fourchette, _BANDEAU,
                           calibree=rules.calibree, cause=cause, exigu_raison=exigu_raison)

    # MOTEUR-VERITE-FIX-3 LOT 2 — la zone a une RÈGLE PROPRE validée non réductible à un nombre
    # (ex. Saint-Denis Udo : prospect général écarté, plafonds de hauteur par rue) : le repli ne
    # sert JAMAIS une valeur générique à sa place. Verdict constructible, capacité à vérifier
    # (SDP ∅ — aucune clé `surface_plancher_m2`, le chiffre ne peut pas être établi).
    if rules.capacite_a_verifier:
        avert.append(f"Capacité à vérifier : {rules.capacite_a_verifier}")
        return fini(True, f"Constructible — capacité à vérifier : {rules.capacite_a_verifier}",
                    {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)})

    # PLU-CALIBRAGE-6 — GARDE : une règle SDP encore `propose` (non validée) rend la capacité NON
    # CALCULABLE, jamais une valeur par défaut. On sort AVANT tout calcul (donc avant les reculs
    # `hypothèse prudente`, la hauteur générique, etc.) : aucun chiffre non sourcé n'entre dans la SDP.
    if rules.regle_non_validee:
        return fini(False, f"Capacité non calculable — règle(s) PLU non validée(s) en zone "
                    f"{rules.code} : {rules.regle_non_validee} (feuille « propose », sans citation "
                    "retenue au règlement). Aucune valeur par défaut appliquée.",
                    {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                    cause="regle_plu_non_validee")

    if rules.via_renvoi:
        steps.append(Step("Zone (renvoi AU→U)", rules.via_renvoi, rules.code, "Règlement, caractère de zone"))

    if not rules.constructible_neuf:
        # M58-P1 (Q2) : NE PLUS hardcoder « secteur de transition (AU*st), H max 4 m » pour TOUT
        # cas non constructible — c'était un faux positif (affiché même en zone A/N). Le verdict
        # cite la ZONE RÉELLE lue sur la parcelle (rules.code), sans inventer de code de secteur
        # ni de hauteur. Une valeur servie ne s'invente pas.
        return fini(False, f"Construction neuve non autorisée en zone {rules.code}.",
                    {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                    cause="zone_transition")

    # M6 2b (A-03) : zone à vocation économique — l'habitat y est interdit au règlement
    # (exceptions résiduelles type logement de gardiennage/fonction, hors cible produit).
    if rules.habitat == "interdit":
        return fini(False, "Habitat interdit au règlement — zone à vocation économique/"
                    "activités (seules exceptions : gardiennage/logement de fonction). "
                    "Aucune capacité logement calculée.",
                    {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                    cause="habitat_interdit")

    # EXPORTS-1 lot 6 — les références des YAML calibrés portent des marqueurs internes
    # (« (doctrine a) »…) : purgés AU SERVICE, jamais dans les données de calibration.
    _marqueurs_internes = re.compile(r"\s*\((?:doctrine|deja_bati|reglt)[^)]*\)")
    rules = replace(rules, sources={k: _marqueurs_internes.sub("", v) if isinstance(v, str) else v
                                    for k, v in (rules.sources or {}).items()})

    # reculs (avec hypothèse prudente si non calibrés) — EXPORTS-1 (3.4) : reculs NOMMÉS,
    # plus jamais le jargon interne « à_vérifier » dans un texte servi.
    # PLU-CALIBRAGE-7 forme 1 : « à l'alignement » (recul 0 EXPLICITE, sourcé) — prime sur le défaut.
    if rules.recul_voirie_alignement:
        recul_v, rv_src = 0.0, rules.sources.get("recul_voirie", "Art. 6")
        hypotheses.append(f"Recul sur voie : implantation à l'alignement (recul 0 m, sourcé) — {rv_src}.")
    elif _is_num(rules.recul_voirie_m):
        recul_v, rv_src = float(rules.recul_voirie_m), rules.sources.get("recul_voirie", "Art. 6")
    else:
        recul_v, rv_src = hyp.recul_voirie_defaut_m, "Art. 6 (non calibré → hypothèse prudente)"
        avert.append(f"Recul voirie non calibré pour la zone {rules.code} → "
                     f"hypothèse prudente {recul_v:g} m.")
    if rules.recul_limites_alignement:
        recul_l, rl_src = 0.0, rules.sources.get("recul_limites", "Art. 7")
        hypotheses.append(f"Recul limites séparatives : implantation en limite (recul 0 m, sourcé) — {rl_src}.")
    elif _is_num(rules.recul_limites_sep_m):
        recul_l, rl_src = float(rules.recul_limites_sep_m), rules.sources.get("recul_limites", "Art. 7")
    else:
        recul_l, rl_src = hyp.recul_limites_defaut_m, "Art. 7 (non calibré → hypothèse prudente)"
        avert.append(f"Recul limites séparatives non calibré pour la zone {rules.code} → "
                     f"hypothèse prudente {recul_l:g} m.")

    # FAISABILITE-1 (lot D) — provenance d'AFFICHAGE des reculs : Sourcé si lu au règlement,
    # Estimé si repli « hypothèse prudente » (n'altère aucun calcul, guide le badge + l'éditable).
    _prov_recul = "estimee" if "non calibré" in (rl_src or "") else "sourcee"

    # ---- Emprise constructible au sol ----
    # GEOMETRIE-1 lot B — quand l'assiette vient du MOTEUR GABARIT (reculs par côté, PPR rouge
    # découpé), l'étape le DIT et sa source est le gabarit réglementaire — même fonction, même
    # chiffre que l'outil Gabarit et le tiroir de fiche.
    _asrc = (extras or {}).get("assiette_source")
    if emprise_geo is not None:
        emprise, recul_used = emprise_geo
        if _asrc == "gabarit":
            _step1_label = "Emprise au sol — zone d'implantation réglementaire"
            _step1_formule = ("zone d'implantation réglementaire — reculs par côté "
                              "(voie/limites séparatives), PPR zone rouge déduit")
            _step1_source = "Moteur gabarit — reculs par côté sourcés PLU"
            _step1_prov = "sourcee"
        else:
            _step1_label = "Emprise au sol — reculs (géométrie réelle)"
            _step1_formule = (f"contour cadastral réel inseté du recul limites "
                              f"séparatives ({recul_used:g} m)")
            _step1_source = f"{rl_src} (séparatif) ; recul voirie en sus"
            _step1_prov = _prov_recul
        if emprise < SEUIL_EXIGU_M2:
            # RECETTE-1 A1 — l'assiette est vide, mais PAS toujours « à cause des reculs ». La raison
            # réelle est mesurée par parcel_faisabilite (extras['assiette_vide']) : un PPR zone rouge
            # ou un emplacement réservé couvrant la parcelle, une portion U/AU réduite à cheval, ou
            # bien les reculs sur une parcelle réellement étroite. Le message le DIT (plus jamais
            # « compte tenu des reculs (4 m) » sur une parcelle de 1 625 m² vidée par un PPR rouge).
            raison = (extras or {}).get("assiette_vide") or "reculs"
            # EXIGU-FIX-1 — le ré-examen géométrique amont (db.parcel_faisabilite) a conclu que
            # l'assiette nette n'a PAS pu être établie de façon fiable (parcelle large mais contraintes
            # superposées / portion U/AU incohérente / géométrie non réparable). On NE dit PLUS « terrain
            # trop étroit » (cause CERTAINE) sur un cas douteux : cause d'IGNORANCE « assiette à vérifier »
            # → bande NC / « À vérifier » (jamais un verdict ferme sans preuve géométrique).
            # MOTEUR-VERITE-FIX-1 (LOT 2) — l'assiette avec RETRAIT se vide, mais le règlement admet
            # l'implantation EN LIMITE sous des conditions non modélisées : le verdict est
            # « constructible, capacité à vérifier », JAMAIS « terrain trop exigu » (le vrai gabarit
            # en limite peut être substantiel — permis réels à l'appui, VERITE-TERRAIN-3 V1).
            if raison == "limite_conditions":
                steps.append(Step(_step1_label, _step1_formule,
                                  "0 m² avec retrait — implantation en limite à étudier",
                                  _step1_source if _asrc == "gabarit" else f"{rl_src}",
                                  prov=_step1_prov))
                avert.append("Implantation en limite séparative possible sous conditions du "
                             "règlement (non modélisées) : capacité supérieure possible, à vérifier.")
                return fini(True,
                            "Constructible — capacité à vérifier : le règlement admet l'implantation "
                            "en limite séparative sous conditions ; avec le retrait appliqué, "
                            "l'assiette se vide. La capacité ne peut pas être affirmée sans étude "
                            "de l'implantation en limite.",
                            {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)})
            if raison == "a_verifier":
                steps.append(Step(_step1_label, _step1_formule, "à vérifier (assiette non établie)",
                                  _step1_source if _asrc == "gabarit" else f"{rl_src}",
                                  prov=_step1_prov))
                return fini(False,
                            "Assiette constructible à vérifier — la géométrie (contraintes superposées, "
                            "portion constructible U/AU, reculs) n'a pas permis d'établir une emprise nette "
                            "fiable. Capacité non affirmée ; aucun verdict ferme sans preuve géométrique.",
                            {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                            cause="assiette_a_verifier")
            verdict, step_val = _verdict_assiette_vide(raison, recul_used)
            # LOT 3 (V6) — le % rouge MESURÉ entre dans le verdict quand le rouge est la raison.
            if raison == "ppr_rouge" and extras.get("ppr_rouge_pct"):
                verdict = (f"En zone rouge du PPR sur ~{extras['ppr_rouge_pct']} % de la parcelle — "
                           "la part rouge est retirée de l'assiette et le reste ne porte aucune "
                           "emprise exploitable. Non constructible en l'état.")
            steps.append(Step(_step1_label, _step1_formule, step_val,
                              _step1_source if _asrc == "gabarit" else f"{rl_src}",
                              prov=_step1_prov))
            return fini(False, verdict,
                        {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                        cause="terrain_exigu", exigu_raison=raison)
        steps.append(Step(_step1_label, _step1_formule,
                          f"~{emprise:.0f} m²", _step1_source, prov=_step1_prov))
        # MOTEUR-VERITE-FIX-1 (LOT 2) — le règlement admet l'implantation en limite sous des
        # conditions NON modélisées : la capacité servie (avec retrait) est une borne basse — dit.
        for _m in (extras.get("implantation_mentions") or []):
            avert.append(f"Implantation en limite séparative possible sous conditions "
                         f"(« {_m[:160]} ») : capacité supérieure possible, à vérifier.")
        # FAISABILITE-1 (lot D) — ligne « Espaces inconstructibles déduits » (ER/EBC/greve certaine
        # déjà soustraits de l'emprise en amont, cf. db.py) : dit CE QUI a été retiré, sourcé PLU.
        _dedu = round(float(extras.get("total_deduit_m2", 0)))
        if _dedu > 0:
            _parts = []
            if extras.get("er_m2"): _parts.append(f"ER {round(extras['er_m2'])} m²")
            if extras.get("ebc_m2"): _parts.append(f"EBC {round(extras['ebc_m2'])} m²")
            if extras.get("greve_certaine_m2"): _parts.append(f"contraintes certaines {round(extras['greve_certaine_m2'])} m²")
            steps.append(Step("Espaces inconstructibles déduits",
                              (" · ".join(_parts) + " retirés de l'assiette avant plafonds") if _parts
                              else "retirés de l'assiette avant plafonds",
                              f"−{_dedu:.0f} m²",
                              ("Emplacements réservés / EBC (L113-1 CU) / PEB-DPF-ravine-50 pas — "
                               "PPR rouge déjà découpé de l'assiette (moteur gabarit)")
                              if _asrc == "gabarit" else
                              "Emplacements réservés / EBC (L113-1 CU) / PPR-PEB — sourcés PLU",
                              prov="sourcee"))
        if _asrc == "gabarit":
            # reculs par côté : le recul voirie est appliqué GÉOMÉTRIQUEMENT sur la façade sur
            # rue — l'avertissement « en sus » du chemin inseté serait un mensonge ici.
            hypotheses.append("Emprise = zone d'implantation du gabarit réglementaire (reculs par "
                              "côté voie/limites, PPR zone rouge découpé, projection métrique).")
        else:
            hypotheses.append("Emprise = contour cadastral réel inseté du recul limites séparatives "
                              "(géométrie réelle, projection métrique).")
            if _is_num(rules.recul_voirie_m) and rules.recul_voirie_m > recul_used:
                avert.append(f"Recul voirie {rules.recul_voirie_m:g} m s'applique en sus sur la façade sur "
                             "rue (bord rue non identifiable au cadastre → non déduit géométriquement).")
    else:
        cote = math.sqrt(max(0.0, surface_m2))
        larg = max(0.0, cote - recul_v - recul_l)
        prof = max(0.0, cote - 2 * recul_l)
        emprise = larg * prof
        hypotheses.append(f"Parcelle modélisée carrée ({cote:.0f}×{cote:.0f} m), 1 façade sur voie (modèle simplifié).")
        steps.append(Step("Emprise au sol — reculs (modèle carré)",
                          f"(√{surface_m2:.0f}−{recul_v:g}−{recul_l:g})×(√{surface_m2:.0f}−2×{recul_l:g})",
                          f"~{emprise:.0f} m²", f"{rv_src} ; {rl_src}", prov=_prov_recul))

    # FAISABILITE-3 (Vic 27/09) — la ZONE D'IMPLANTATION (assiette après reculs, AVANT le plafond
    # d'emprise au sol) : c'est l'étape 1 de la maquette (« Zone d'implantation après reculs »),
    # distincte de l'étape 2 (« Emprise au sol max »). Snapshot AVANT la réassignation par le CES /
    # la pleine terre — n'altère aucun calcul (lecture seule pour l'affichage du panneau).
    _zone_impl_m2 = emprise

    # emprise % réglementée (ex. Usdu)
    if _is_num(rules.emprise_sol_pct):
        cap = surface_m2 * float(rules.emprise_sol_pct) / 100
        emprise = min(emprise, cap)
        steps.append(Step("Emprise au sol — % réglementé",
                          f"min(reculs, {surface_m2:.0f}×{rules.emprise_sol_pct:g}%)",
                          f"~{emprise:.0f} m²", rules.sources.get("emprise", "Art. 9"), prov="sourcee"))
    elif rules.emprise_plage:
        # PLU-CALIBRAGE-2 lot 2 : l'emprise varie par secteur (base) — on AFFICHE la plage et on
        # reste ESTIMÉ (secteur non déterminé), bornée par les reculs. Jamais simplifié en silence.
        pl = rules.emprise_plage.get("plage_pct") or {}
        sec = " ; ".join(f"{k} {v} %" for k, v in (rules.emprise_plage.get("secteurs_pct") or {}).items())
        steps.append(Step("Emprise au sol — % réglementé",
                          f"varie par secteur ({pl.get('min')}–{pl.get('max')} % : {sec}) — "
                          "secteur non déterminé → bornée par les reculs",
                          "—", rules.emprise_plage.get("source", rules.sources.get("emprise", "Art. 9")),
                          prov="estimee"))
    else:
        steps.append(Step("Emprise au sol — % réglementé",
                          "non réglementée (Art. 9 « il n'est pas fixé de règle ») → bornée par les reculs",
                          "—", rules.sources.get("emprise", "Art. 9")))

    # pleine terre
    pt_area = 0.0
    if _is_num(rules.pleine_terre_pct):
        pt = float(rules.pleine_terre_pct)
        pt_area = surface_m2 * pt / 100
        cap_pt = surface_m2 * (1 - pt / 100)
        if cap_pt < emprise:
            emprise = cap_pt
        # PLU-CALIBRAGE-7 forme 2 : pleine terre COMPOSÉE — l'étape montre les 2 chiffres sourcés.
        if rules.pleine_terre_compose:
            ev = rules.pleine_terre_compose["espaces_verts_pct"]
            part = rules.pleine_terre_compose["part_pct"]
            _formule = (f"espaces verts {ev:g} % dont {part:g} % de pleine terre = {pt:g} % ; "
                        f"emprise ≤ {surface_m2:.0f}×(1−{pt:g}%) = {cap_pt:.0f} m²")
        else:
            _formule = f"emprise ≤ {surface_m2:.0f}×(1−{pt:g}%) = {cap_pt:.0f} m²"
        steps.append(Step("Contrainte pleine terre", _formule,
                          f"~{emprise:.0f} m² retenu", rules.sources.get("pleine_terre", "Art. 13"), prov="sourcee"))
    else:
        avert.append(f"% pleine terre non calibré pour la zone {rules.code} → non appliqué (Art. 13).")
    emprise = max(0.0, emprise)

    # ---- Niveaux (hé prioritaire) ----
    he_src = rules.sources.get("hauteur", "Art. 10")
    _n_retenu = extras.get("niveaux_retenus")
    if (getattr(rules, "hauteur_a_verifier", False) and not rules.calibree
            and not rules.hauteur_plage and rules.niveaux_max is None
            and not _is_num(rules.he_m) and not _is_num(rules.hf_m)):
        # (une PLAGE validée par secteur — Saint-Denis Up 11–16 m — reste affichée par sa branche dédiée.)
        # PLU-FIX-1 (D1) — hauteur réglementaire NON RÉSOLUE pour la parcelle : aucun nombre de niveaux,
        # même SUPPOSÉ par le scénario de recul séparatif (« repli R+0 » de faisabilite.db servait ~5 m²
        # en La Possession UAv, 97408000BO0312). Capacité non calculée, jamais un chiffre.
        return fini(False, "Hauteur réglementaire à vérifier au règlement — capacité non calculée.",
                    {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                    cause="hauteur_indispo")
    if _n_retenu:
        # MOTEUR-VERITE-FIX-1 (LOT 1) — recul séparatif en formule H/n : le moteur gabarit a évalué
        # chaque nombre de niveaux admis (H = égout du bâtiment envisagé) et retenu le scénario au
        # plancher maximal. L'assiette transmise est CELLE de ce scénario : la capacité compte les
        # MÊMES niveaux (jamais les niveaux pleins de la zone sur une assiette insétée pour moins
        # haut). `niveauxMax` du scénario est dérivé de la même échelle que ci-dessous — jamais plus.
        niveaux = int(_n_retenu)
        steps.append(Step("Niveaux constructibles",
                          (extras.get("recul_sep_scenario")
                           or "recul séparatif lié à la hauteur (formule du règlement)"),
                          f"R+{max(0, niveaux - 1)}", he_src, prov="sourcee"))
        hypotheses.append("Recul séparatif en formule (H/n) : scénario niveaux×recul retenu au "
                          "plancher maximal, H = égout du bâtiment envisagé.")
    elif rules.niveaux_max is not None:
        # PLU-CALIBRAGE-2 : R+n LU au règlement (feuille `niveaux` validée) — la valeur est
        # utilisée telle quelle, jamais dérivée d'une hauteur (l'étape passe SOURCÉ).
        niveaux = int(rules.niveaux_max) + 1
        steps.append(Step("Niveaux constructibles",
                          f"R+{int(rules.niveaux_max)} lu au règlement = {niveaux} niveaux",
                          f"R+{int(rules.niveaux_max)}", he_src, prov="sourcee"))
    elif rules.hauteur_plage:
        # PLU-CALIBRAGE-2 lot 2 : la hauteur varie par secteur (base) — on AFFICHE la plage et on
        # reste ESTIMÉ (secteur non déterminé). Valeur retenue = borne BASSE (prudent).
        pl = rules.hauteur_plage.get("plage_m") or {}
        sec = " ; ".join(f"{k} {v} m" for k, v in (rules.hauteur_plage.get("secteurs_m") or {}).items())
        h_bas = float(pl.get("min") or hyp.etage_m)
        niveaux = max(1, int(h_bas // hyp.etage_m))
        steps.append(Step("Niveaux constructibles",
                          f"hauteur par secteur {pl.get('min')}–{pl.get('max')} m ({sec}) — secteur non "
                          f"déterminé → borne basse {pl.get('min')} m ÷ {hyp.etage_m:g} = {niveaux} (estimé)",
                          f"R+{max(0, niveaux - 1)}",
                          rules.hauteur_plage.get("source", he_src), prov="estimee"))
    elif _is_num(rules.he_m):
        niveaux = int(float(rules.he_m) // hyp.etage_m)
        steps.append(Step("Niveaux constructibles",
                          f"hauteur d'égout retenue {rules.he_m:g} m ÷ {hyp.etage_m:g} m/niveau = {niveaux} niveaux",
                          f"R+{max(0, niveaux - 1)}", he_src, prov="sourcee"))
    elif _is_num(rules.hf_m):
        niveaux = max(1, int((float(rules.hf_m) - hyp.etage_m) // hyp.etage_m))
        avert.append(f"Hauteur égout (hé) non précisée pour {rules.code} : niveaux estimés "
                     f"depuis hf {rules.hf_m:g} m (prudent).")
        steps.append(Step("Niveaux constructibles",
                          f"hauteur d'égout non précisée → (hauteur faîtage {rules.hf_m:g}−{hyp.etage_m:g}) ÷ {hyp.etage_m:g} = {niveaux}",
                          f"R+{max(0, niveaux - 1)}", he_src, prov="estimee"))
    else:
        return fini(False, "Hauteur de zone non calibrée — capacité non calculable.",
                    {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)},
                    cause="hauteur_indispo")
    niveaux_bornes = rules.borner_niveaux(niveaux)
    if niveaux_bornes < niveaux:
        niveaux = niveaux_bornes
        steps.append(Step("Niveaux retenus en pré-faisabilité", rules.reserve_hauteur or "",
                          f"R+{niveaux - 1}", "hypothèse prudente", prov="estimee"))
    hypotheses.append(f"Hauteur d'étage supposée {hyp.etage_m:g} m ; niveaux comptés sur hé (égout), pas hf.")

    # ---- Emprise BÂTIE (on ne remplit pas toute l'enveloppe) ----
    footprint = emprise * hyp.coef_occupation
    steps.append(Step("Emprise bâtie (occupation du gabarit)",
                      f"{emprise:.0f} m² × {hyp.coef_occupation:.0%} (espaces entre bâtiments, accès…)",
                      f"~{footprint:.0f} m²", "hypothèse occupation", prov="estimee"))
    hypotheses.append(f"Coefficient d'occupation du gabarit supposé {hyp.coef_occupation:.0%} "
                      "(on ne bâtit pas 100 % de l'emprise constructible).")
    # M-PLU-REF-B — MARQUAGE ZONE-AWARE et VRAI (mesuré AUDIT_PLU_REF_B : emprise chiffrée 64 %, non
    # réglementée 35 %, densité réglementée NULLE PART). `coef_occupation` est un facteur de MODÉLISATION
    # (occupation du gabarit), PAS l'emprise réglementaire (`rules.emprise_sol_pct`, consommée l.255 si
    # chiffrée). On dit donc le SILENCE du règlement quand l'emprise n'est pas chiffrée, jamais une dette
    # « non calibrée » (le marquage commune-uniforme M-PLU-REF sonnait à tort même sur une zone chiffrée).
    if not _is_num(rules.emprise_sol_pct):
        _com = hyp.commune or "cette commune"
        hypotheses.append(f"Emprise au sol non réglementée par le PLU de {_com} (silence du règlement) : "
                          f"occupation du gabarit ~{hyp.coef_occupation:.0%} posée par hypothèse de "
                          "modélisation ; la capacité est bornée par les reculs, la hauteur et la pleine terre.")

    # ---- Surface de plancher BRUTE puis HABITABLE (rendement) ----
    sdp = footprint * niveaux
    steps.append(Step("Surface de plancher brute", f"{footprint:.0f} m² × {niveaux} niveaux",
                      f"~{sdp:.0f} m²", "dérivé occupation×hauteur", prov="derive"))
    shab = sdp * hyp.coef_rendement
    steps.append(Step("Surface habitable (rendement)",
                      f"{sdp:.0f} m² × {hyp.coef_rendement:.0%} (murs, communs, circulations, locaux techniques déduits)",
                      f"~{shab:.0f} m²", "hypothèse rendement", prov="estimee"))
    hypotheses.append(f"Coefficient de rendement SDP→habitable supposé {hyp.coef_rendement:.0%}.")

    # M128-5-§1 : le VENDABLE suit un chemin CENTRAL unique (habitable ÷ taille MOYENNE de logement),
    # jamais la moyenne de la fourchette de COMPTES (shab/haut … shab/bas), qui surestimait le vendable
    # de ~1 % par inégalité arithmético-harmonique — l'aller-retour compte↔surface ne se compensait pas.
    # La fourchette 65–80 m²/logt reste AFFICHÉE (étapes ci-dessous) mais ne pilote plus le vendable :
    # sans plafond, vendable = habitable PAR CONSTRUCTION (aucun min() contre le gabarit nécessaire).
    logt_moyen = (hyp.logement_m2_bas + hyp.logement_m2_haut) / 2.0
    floor_central = shab / logt_moyen
    floor_lo, floor_hi = shab / hyp.logement_m2_haut, shab / hyp.logement_m2_bas
    # EXPORTS-1 (3.3) : l'étape « avant plafond ~8 à 10 » n'est PLUS imprimée comme fourchette —
    # elle se lisait comme LE résultat à côté du « 7 à 9 » retenu (audit A3). Seule la fourchette
    # APRÈS plafond de densité et stationnement sort ; l'hypothèse de surface reste dite.
    hypotheses.append(f"Surface moyenne par logement supposée {hyp.logement_m2_bas:g}–{hyp.logement_m2_haut:g} m².")

    # ---- Plafond de DENSITÉ (filet de sécurité, remplace le COS) ----
    # M58-P1 (Q1) : CALCUL INCHANGÉ (le cap = min(fourchette, densite_cap), assigné plus bas). Seul
    # l'AFFICHAGE change : l'étape « après plafond » cite la fourchette RETENUE (capée), pas seulement
    # le seuil « ≤ N » — pour lever l'apparente contradiction avant/après plafond.
    surface_ha = surface_m2 / 10000.0
    cap_logts_ha = hyp.densite_logts_ha_par_niveau * niveaux
    densite_cap = surface_ha * cap_logts_ha
    capped_lo, capped_hi = min(floor_lo, densite_cap), min(floor_hi, densite_cap)
    capped_central = min(floor_central, densite_cap)     # M128-5-§1 : le central subit le MÊME plafond
    steps.append(Step(f"Logements — après plafond de densité (≤ {densite_cap:.0f} logts)",
                      f"{surface_ha:.2f} ha × {cap_logts_ha:.0f} logts/ha "
                      f"({hyp.densite_logts_ha_par_niveau:g}/niveau × {niveaux})",
                      f"~{capped_lo:.0f} à {capped_hi:.0f}", "hypothèse densité (ex-COS)", prov="estimee"))
    hypotheses.append(f"Plafond de densité {hyp.densite_logts_ha_par_niveau:g} logts/ha par niveau : "
                      "filet de MODÉLISATION (ex-COS) — le PLU ne fixe aucune densité (mesuré : aucune "
                      "commune, aucune zone), la capacité reste bornée par reculs, hauteur et pleine terre.")
    if densite_cap < floor_hi:
        # M144 Lot 5.3 — séparateur unifié « à » (comme §3 « Ce que le terrain permet ») : l'écart
        # 121/122 n'est pas une divergence d'arrondi mais le PLAFOND (pré-cap → borné), dit explicitement.
        modul.append(f"Plafond de densité {cap_logts_ha:.0f} logts/ha appliqué : le calcul détaillé "
                     f"donnait ~{math.floor(floor_lo)} à {math.ceil(floor_hi)} → borné à "
                     f"~{round(densite_cap)} logts (enveloppe théorique trop optimiste).")
    floor_lo, floor_hi = capped_lo, capped_hi
    floor_central = capped_central

    # ---- Stationnement : 2 scénarios ----
    ppl = rules.places_par_logement()
    sous_lo, sous_hi = floor_lo, floor_hi          # sous-sol/silo : non mangé au sol
    sous_central = floor_central
    sol_lo, sol_hi = floor_lo, floor_hi
    sol_central = floor_central                    # M144 Lot 1 — le central du scénario RETENU (au sol)
    if _is_num(ppl) and ppl > 0:
        regime = "borne"
        sol_dispo = max(0.0, surface_m2 - footprint - pt_area)
        log_max_park = sol_dispo / (ppl * hyp.place_m2)
        steps.append(Step("Stationnement — scénario au sol",
                          f"sol restant = terrain {surface_m2:.0f} − emprise bâtie {footprint:.0f} "
                          f"− pleine terre {pt_area:.0f} = {sol_dispo:.0f} m² ; "
                          f"{ppl:g} pl./logt × {hyp.place_m2:g} m² → ≤ {log_max_park:.0f} logts",
                          "plafond au sol", rules.sources.get("stationnement", "Art. 12"), prov="sourcee"))
        steps.append(Step("Stationnement — scénario sous-sol/silo",
                          "parking enterré/silo : le sol n'est plus consommé → borné par le plancher",
                          f"~{floor_lo:.0f}–{floor_hi:.0f} logts", rules.sources.get("stationnement", "Art. 12"), prov="derive"))
        sol_lo, sol_hi = min(floor_lo, log_max_park), min(floor_hi, log_max_park)
        sol_central = min(floor_central, log_max_park)   # M144 Lot 1 — le central plafonné au sol
        if hyp.place_m2_source_ref:
            hypotheses.append(f"1 place de stationnement = {hyp.place_m2:g} m² (Sourcé — {hyp.place_m2_source_ref}).")
        else:
            hypotheses.append(f"1 place de stationnement supposée {hyp.place_m2:g} m² au sol (Estimé — "
                              "modélisation, non réglementée pour cette commune).")
    elif ppl == EXEMPT:
        regime = "exempt"
        avert.append(f"Stationnement non réglementé pour {rules.code} (exemptée, Art. 12) → "
                     "capacité non bornée par le stationnement.")
    else:
        regime = "non_applique"
        if ppl == A_VERIFIER:
            # CAPACITE-1 (C4) — la règle de stationnement EXISTE au PLU ; elle n'est pas ingérée par
            # LABUSE (jamais « non réglementé »). Le garde-fou n'est donc pas appliqué, à vérifier.
            avert.append(f"Stationnement : règle existante au PLU, non ingérée par LABUSE pour la zone "
                         f"{rules.code} → garde-fou non appliqué, à vérifier au règlement (Art. 12).")
        elif ppl == NON_MODELISABLE:
            # M94 — norme PRÉSENTE mais pas par logement (par m² SDP / chambre / %SHON) : on le DIT,
            # jamais un défaut déguisé en local. Distinct de « absente » ci-dessous.
            avert.append(f"Norme de stationnement présente mais NON MODÉLISABLE pour {rules.code} "
                         "(exprimée par m² de plancher, par chambre ou en %, pas par logement — Art. 12) : "
                         "capacité au sol non bornée, aucune valeur inventée.")
        else:  # ppl is None → norme non extraite / absente pour cette zone
            # M94 — ne plus rester SILENCIEUX : la norme est absente de l'extraction, on le signale.
            avert.append(f"Norme de stationnement non renseignée pour {rules.code} "
                         "(absente du règlement extrait) → garde-fou au sol non appliqué (Art. 12).")

    # ---- Modulation réunionnaise ----
    facteur = 1.0
    _litt_hors_bande = 1.0   # MOTEUR-VERITE-FIX-7 LOT 3 — part hors bande littorale appliquée AUSSI à la SDP
    if c.agricole_sar:
        # FIX-OPPORTUNITES (correction C — rédhibitoire en zone U) — le RPG (registre parcellaire
        # graphique) est une déclaration d'usage agricole INDICATIVE : en zone CONSTRUCTIBLE (U/AU) il
        # n'emporte PAS d'interdiction de construire (le code le disait déjà : « n'emporte pas
        # d'interdiction automatique ») — c'est le ZONAGE PLU qui gouverne. On n'y pose donc PLUS
        # facteur=0, on garde la seule note informative. Confirmé par les permis logements réellement
        # accordés sur ces parcelles U/AU cultivées (VERITE-TERRAIN-2 volet D).
        # En zone A/N en revanche, le RPG RESTE l'exclusion de fait (comportement INCHANGÉ : la
        # correction C est bornée à la zone U — sans ce garde, des parcelles agricoles zonées A
        # deviendraient constructibles à tort, cf. vérification du contrôle zone A).
        _famz = (rules.code or "").lstrip("0123456789").upper()
        if _famz.startswith("U") or _famz.startswith("AU"):
            modul.append("Parcelle déclarée agricole (RPG) — usage agricole indicatif ; n'emporte pas "
                         "d'interdiction de construire (le zonage PLU U/AU gouverne la constructibilité).")
        else:
            facteur = 0.0
            modul.append("Parcelle déclarée agricole (RPG) — usage agricole à confirmer au PLU "
                         "(indicatif, n'emporte pas d'interdiction automatique).")
    if c.alea_ppr == "fort":
        facteur = 0.0
        modul.append("Aléa FORT (PPR) → quasi inconstructible : étude/refus spécifique requis.")
    elif c.alea_ppr in ("moyen", "faible"):
        f = 0.6 if c.alea_ppr == "moyen" else 0.85
        facteur = min(facteur, f)
        modul.append(f"Aléa {c.alea_ppr} (PPR) → prescriptions, capacité réduite (~×{f:g}).")
    if c.littoral_pct and c.littoral_pct > 0.005:
        # MOTEUR-VERITE-FIX-2 LOT C puis FIX-6 LOT 5 — la couche `trait_de_cote` est une PROJECTION
        # d'érosion (ni une interdiction — BX0750 maison achevée — ni une donnée qui autorise une
        # hausse). Une GARDE DE DOUTE retire le chiffre SEULEMENT quand aucune assiette ne peut
        # être établie : ici, quand TOUTE l'assiette est dans la bande. Sinon, le chiffre est
        # calculé sur la PART HORS BANDE (facteur = 1 − littoral_pct) avec la réserve.
        pct = round(c.littoral_pct * 100)
        hors_bande = max(0.0, 1.0 - float(c.littoral_pct))
        if hors_bande < 0.02:   # assiette entièrement (≥ 98 %) dans la bande → aucune assiette nette
            avert.append(f"Recul prospectif du trait de côte sur ~{pct} % de la parcelle — projection "
                         "d'érosion (bande courte/longue), pas une interdiction réglementaire : "
                         "constructibilité à vérifier auprès des services de l'État.")
            return fini(True,
                        f"Constructible — capacité à vérifier : recul prospectif du trait de côte sur "
                        f"~{pct} % de la parcelle (toute l'assiette est dans la bande). Aucune "
                        "capacité chiffrée tant que la limite n'est pas qualifiée.",
                        {"logements_au_sol": (0, 0), "logements_sous_sol": (0, 0)})
        facteur = min(facteur, hors_bande)
        _litt_hors_bande = hors_bande     # FIX-7 LOT 3 — réduit AUSSI la SDP (assiette hors bande)
        avert.append(f"Recul prospectif du trait de côte sur ~{pct} % de la parcelle — projection "
                     "d'érosion (bande courte/longue), pas une interdiction : surface de plancher "
                     f"calculée sur l'assiette HORS bande (~{round(hors_bande * 100)} %), limite à "
                     "vérifier auprès des services de l'État.")
    if c.pente_pct is not None:
        if c.pente_pct >= 30:
            facteur = min(facteur, 0.4)
            modul.append(f"Pente forte {c.pente_pct:.0f}% → terrassement lourd, accès difficile (~×0,4).")
        elif c.pente_pct >= 15:
            facteur = min(facteur, 0.7)
            modul.append(f"Pente {c.pente_pct:.0f}% → surcoût, capacité réduite (~×0,7).")
    modul.extend(c.libelles)

    # MOTEUR-VERITE-FIX-7 LOT 3 — la part HORS BANDE littorale réduit AUSSI la SURFACE DE PLANCHER
    # (c'est une assiette réduite), pas seulement le vendable / les logements. Avant, la SDP restait
    # identique avec ou sans la bande (BL0308 : 716 m² pour ~155 m² hors bande, soit 622 m² au plus
    # sur 4 niveaux) — le chiffre ne correspondait pas à l'assiette annoncée. La SDP est désormais
    # calculée sur l'assiette hors bande ; le seuil de mixité (SDP) et le verdict en découlent.
    if _litt_hors_bande < 1.0:
        sdp = sdp * _litt_hors_bande

    sol_lo, sol_hi = sol_lo * facteur, sol_hi * facteur
    sol_central = sol_central * facteur            # M144 Lot 1 — le central retenu subit la MÊME modulation
    sous_lo, sous_hi = sous_lo * facteur, sous_hi * facteur
    sous_central = sous_central * facteur          # M128-5-§1 : le central subit la MÊME modulation

    # M128-2-I1 : ligne FINALE de logements = EXACTEMENT la fourchette portée au bandeau et au bilan
    # (plafond de densité ∩ stationnement au sol, puis modulation, arrondie plancher/plafond comme
    # `_rng`). Sans elle, le bandeau « 2 à 4 » ne se déduisait d'aucune ligne (le tableau montrait ~3,
    # arrondi au plus proche — deux conventions d'arrondi pour un même nombre).
    _fin_lo, _fin_hi = _rng(sol_lo, sol_hi)
    _mod_note = " (après modulation réunionnaise)" if facteur < 1.0 else ""
    steps.append(Step("Logements retenus au sol",
                      f"plafond de densité ∩ stationnement au sol{_mod_note}",
                      f"~{_fin_lo} à {_fin_hi}", "dérivé", prov="derive"))
    # FICHE-FIX-2 P4 / PLU-CALIBRAGE-9 — 11e étape : clause de mixité sociale (LLS), branchée sur la
    # règle VALIDÉE de la zone (`rules.mixite`, lue des regles calibrées). Deux formes de seuil, lues
    # au même endroit : `seuil_m2` (SDP, forme majoritaire 974 : « programme > N m² SDP → X % aidé »)
    # OU `seuil_logements` (nb de logements, Saint-Denis). La ligne s'affiche TOUJOURS : validée au-delà
    # du seuil → la RÈGLE « X % du programme en logements aidés » (Sourcé — jamais un nombre de
    # logements dérivé, décision Vic ROUGES-RESTANTS item 9) ; validée sous le seuil → « non imposé » ;
    # `propose` → « non modélisée » ; absente → « sans objet » (jamais un 0 muet, jamais « non renseigné »).
    _mx = rules.mixite if isinstance(rules.mixite, dict) else None
    if _mx and _mx.get("statut") == "valide" and _mx.get("quota_pct"):
        _mx_quota = float(_mx["quota_pct"])
        _mx_seuil_m2 = _mx.get("seuil_m2")
        _mx_seuil_log = _mx.get("seuil_logements")
        _mx_src = (_mx.get("article") or "règlement PLU") + " (clause de mixité sociale)"
        _prod = _mx.get("produits")
        _prod_txt = (" (" + ", ".join(str(p) for p in _prod) + ")"
                     if isinstance(_prod, (list, tuple)) and _prod else "")
        # Déclenchement : seuil en m² de SDP prioritaire (sdp = plancher brut calculé plus haut),
        # sinon seuil en logements (sur la fourchette finale), sinon clause sans seuil (toujours due).
        if _mx_seuil_m2 is not None:
            _declenchee = sdp >= float(_mx_seuil_m2)
            _seuil_desc = f"dès {int(_mx_seuil_m2)} m² SDP"
            _seuil_non = f"SDP projetée ~{sdp:.0f} m² < {int(_mx_seuil_m2)} m²"
        elif _mx_seuil_log is not None:
            _declenchee = _fin_hi >= float(_mx_seuil_log)
            _seuil_desc = f"dès {int(_mx_seuil_log)} logts"
            # ROUGES-RESTANTS (item 9) — le seuil déclencheur (règle) se dit ; la fourchette de
            # logements estimée du programme, jamais (la mixité s'affiche en règle, pas en nombres).
            _seuil_non = f"programme sous le seuil de {int(_mx_seuil_log)} logts"
        else:
            _declenchee, _seuil_desc, _seuil_non = True, "sans seuil", ""
        if not _declenchee:
            steps.append(Step("Logements sociaux imposés (LLS)",
                              f"clause « {_mx_quota:.0f} % {_seuil_desc} »{_prod_txt} — {_seuil_non} : seuil non atteint",
                              "non imposé", _mx_src, prov="sourcee"))
        else:
            # ROUGES-RESTANTS (item 9, décision Vic) — la mixité s'affiche en RÈGLE (quota % et
            # seuil déclencheur), JAMAIS en nombre de logements : plus de « sur ~a-b logts » ni de
            # « ~x-y logements aidés imposés » dérivés d'une fourchette estimée.
            steps.append(Step("Logements sociaux imposés (LLS)",
                              f"clause « {_mx_quota:.0f} % {_seuil_desc} »{_prod_txt} — seuil atteint",
                              f"{_mx_quota:.0f} % du programme en logements aidés", _mx_src, prov="sourcee"))
    elif _mx and _mx.get("statut") == "propose":
        steps.append(Step("Logements sociaux imposés (LLS)",
                          "clause détectée au règlement mais non validée (feuille « propose »)",
                          "non modélisée pour cette zone", "règlement PLU (clause non validée)", prov="estimee"))
    else:
        steps.append(Step("Logements sociaux imposés (LLS)",
                          "aucune clause de mixité validée pour cette zone",
                          "sans objet", "règlement PLU", prov="absent"))

    rp = f"R+{max(0, niveaux - 1)}"     # logt_moyen défini plus haut (chemin central du vendable, §1)
    # RETOURS-28 (Comparatif, pt 11) — COMBLES AMÉNAGEABLES : quand le faîtage domine l'égout d'au moins
    # 1,80 m (hauteur habitable sous rampant), le gabarit porte un niveau de combles EN PLUS des niveaux
    # pleins comptés à l'égout. Sinon « R+0 » (égout 4,5 m ÷ 3 = 1 niveau) masque ce potentiel. Indicateur
    # d'affichage SEUL (aucun calcul de SDP n'en dépend ; display « R+N + combles »).
    combles = bool(_is_num(rules.hf_m) and _is_num(rules.he_m)
                   and (float(rules.hf_m) - float(rules.he_m)) >= 1.8)
    fourch = {"niveaux": rp, "niveaux_max": niveaux, "combles": combles,
              # 3.D — hauteur du gabarit (niveaux × hauteur d'étage), pour l'extrusion 3D.
              "hauteur_m": round(niveaux * hyp.etage_m, 1),
              "hauteur_etage_m": hyp.etage_m,
              # FAISABILITE-3 — étape 1 (zone d'implantation après reculs, avant plafond CES) et
              # étape 2 (emprise au sol MAX réglementée = surface × CES % ; None si non réglementée →
              # le panneau dit « bornée par les reculs »). Affichage seul — aucun calcul n'en dépend.
              "zone_implantation_m2": round(_zone_impl_m2),
              "emprise_sol_max_m2": (round(surface_m2 * float(rules.emprise_sol_pct) / 100)
                                     if _is_num(rules.emprise_sol_pct) else None),
              # Potentiel résiduel (Lot B) : emprise constructible au sol et emprise bâtie MAX
              # (post-occupation), pour croiser avec le bâti existant.
              "emprise_constructible_m2": round(emprise),
              "emprise_batie_max_m2": round(footprint),
              "surface_plancher_m2": round(sdp),
              # surface habitable VENDABLE — base du CA du bilan promoteur. M144 Lot 1 : le vendable
              # est celui du scénario RETENU (au sol, `sol_central` = plafond densité ∩ stationnement au
              # sol, modulé) — le MÊME scénario que « Logements retenus au sol ». Le bilan ne chiffre plus
              # le silo optimiste (`sous_central`) sans en payer le parking enterré : une seule source de
              # scénario, faisabilité et bilan alignés (corrige le mélange encaissé sans son coût).
              "shab_vendable_m2": round(sol_central * logt_moyen),
              # vendable du scénario SILO (parking en ouvrage) — sert la MENTION de prose du bilan
              # (« porterait la surface vendable à ~X m² »), jamais chiffré sans son coût (doctrine).
              "shab_vendable_silo_m2": round(sous_central * logt_moyen),
              "logements_au_sol": _rng(sol_lo, sol_hi),
              "logements_sous_sol": _rng(sous_lo, sous_hi),
              "stationnement_regime": regime,
              # GEOMETRIE-1 lot B — provenance de l'assiette ('gabarit' / 'residuel_legacy' ;
              # None hors parcel_faisabilite, ex. tests purs sur modèle carré).
              "assiette_source": _asrc}
    if rules.recul_voirie_alignement and _asrc == "gabarit" and sdp > 0:
        fourch["reserve_alignement"] = "Implantation à l’alignement : alignement physique à confirmer."

    if facteur == 0.0:
        return fini(False, f"Non constructible en l'état malgré le zonage ({rp} théorique) — "
                    "contrainte rédhibitoire (voir modulation).", fourch,
                    cause="redhibitoire")

    # LOGEMENTS-SOURCE-UNIQUE — le verdict du moteur ne cite PLUS de fourchette de logements
    # (SDP ÷ logement moyen) : cette phrase est servie telle quelle (capacité /modules/faisabilite,
    # faits Copilote) et seul le moteur d'implantation de l'Étude de faisabilité compte des
    # logements. Le verdict dit le gabarit + la SDP ESTIMÉE ; les champs
    # `logements_au_sol`/`logements_sous_sol` restent dans la fourchette pour les CALCULS internes
    # (bilan, mixité, scénarios) — plus aucun affichage ne les imprime.
    # CAPACITE-1 (B1) — la SDP n'est NI « maximale réglementaire » NI « jusqu'à » : l'occupation du
    # gabarit est une HYPOTHÈSE de modélisation (prov=estimée), pas une règle du PLU. On la nomme
    # « estimation » partout (ici le verdict servi aux faits Copilote et au bandeau).
    suffix = " — stationnement non réglementé, capacité non bornée" if regime == "exempt" else ""
    verdict = f"{rp} · estimation ~{round(sdp)} m² de plancher{suffix}"
    return fini(True, verdict, fourch)
