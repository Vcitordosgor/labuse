"""PAGE-ACQUEREUR-1 — logique PURE de la « Page acquéreur ».

Doctrine du mandat : AUCUN nouveau moteur, RIEN d'inventé. Ce module n'invente aucune
donnée : il ORCHESTRE des quantités déjà calculées ailleurs (gabarit réglementaire,
surface de plancher résiduelle du run servi, règles PLU calibrées, risques servis) et des
constantes LÉGALES citées (Code de l'urbanisme, loi sur l'architecture). Toute surface
affichée trace à une sortie moteur ou à une règle de droit nommée ; là où une donnée manque,
l'appelant AFFICHE le manque, jamais un chiffre.

Pas d'accès base ni de moteur de taxe ici (le routeur les branche) → testable isolément.
"""
from __future__ import annotations

from typing import Literal, Optional

# ── Constantes LÉGALES (statutaires), citées — jamais un seuil « maison » inventé ──────────
# Déclaration préalable vs permis de construire pour une EXTENSION en zone urbaine couverte
# par un PLU : une extension qui crée une surface de plancher (ou une emprise au sol) ≤ 40 m²
# relève de la simple déclaration préalable ; au-delà, permis de construire.
#   Code de l'urbanisme, art. R.421-14 et R.421-17 (seuil porté à 40 m² en zone U d'un PLU).
SEUIL_DP_EXTENSION_M2 = 40.0
SOURCE_DP = "Code de l'urbanisme, art. R.421-14 et R.421-17"

# Recours à un architecte OBLIGATOIRE pour une personne physique qui construit pour elle-même,
# dès que la surface de plancher TOTALE (existant + projet) dépasse 150 m².
#   Loi n° 77-2 du 3 janvier 1977, art. 4 ; décret n° 2016-1738 du 14 décembre 2016.
SEUIL_ARCHITECTE_M2 = 150.0
SOURCE_ARCHITECTE = "Loi n° 77-2 du 3 janvier 1977, art. 4 (décret n° 2016-1738)"

# Hauteur libre minimale pour qu'un niveau supplémentaire « tienne » dans la marge de hauteur.
# Repère d'habitabilité usuel (hauteur sous plafond + plancher) — sert UNIQUEMENT à MASQUER un
# scénario de surélévation qui ne passe pas ; aucune capacité n'en est tirée.
HAUTEUR_NIVEAU_M = 2.8

# En deçà, une « pièce en plus » n'a pas de sens à présenter.
SURFACE_MIN_SCENARIO_M2 = 8.0


def variante(*, sous_densite: Optional[bool], bati_present: bool,
             pct_potentiel: Optional[float]) -> Literal["maison", "terrain"]:
    """Deux variantes AUTOMATIQUES (mandat §1) : « maison » (parcelle bâtie à agrandir) ou
    « terrain » (parcelle à bâtir). On s'appuie sur des signaux déjà calculés : une parcelle
    SANS bâti, ou marquée « sous-densité » (fortement sous-bâtie au regard de son potentiel,
    drapeau du run servi), raconte un terrain à construire ; sinon, une maison à agrandir."""
    if not bati_present:
        return "terrain"
    if sous_densite:
        return "terrain"
    if pct_potentiel is not None and pct_potentiel < 15:
        # bâti anecdotique au regard du potentiel → terrain, même sans le drapeau.
        return "terrain"
    return "maison"


def sdp_existante_et_max(residuelle_m2: Optional[float],
                         pct_potentiel: Optional[float]) -> tuple[Optional[float], Optional[float]]:
    """Dérive, par simple arithmétique, la SDP EXISTANTE et la SDP MAX à partir des DEUX sorties
    du moteur résiduel (run servi) : `sdp_residuelle = max(0, SDP_max − SDP_existante)` et
    `pct_potentiel = 100·SDP_existante/SDP_max` (définitions de faisabilite/residuel.py). D'où
    SDP_existante = résiduelle·pct/(100−pct). Renvoie (None, None) si indéterminé (pct hors
    ]0;100[ ou résiduelle absente) — l'appelant NE prétend alors RIEN sur l'existant."""
    if residuelle_m2 is None or pct_potentiel is None:
        return None, None
    p = float(pct_potentiel)
    r = float(residuelle_m2)
    if p <= 0 or p >= 100 or r <= 0:
        return None, None
    existante = r * p / (100.0 - p)
    maxi = existante + r
    return round(existante, 1), round(maxi, 1)


def demarche(*, surface_projet_m2: float, sdp_existante_m2: Optional[float]
             ) -> dict:
    """Régime d'autorisation d'un projet d'agrandissement, aux seuils LÉGAUX cités.

    - permis de construire si l'extension dépasse 40 m² OU si le total passe au-dessus de 150 m² ;
      déclaration préalable sinon.
    - architecte obligatoire dès que le total (existant + projet) dépasse 150 m².

    `sdp_existante_m2` None → on ne peut pas statuer sur le total : on ne teste QUE le seuil
    d'extension (40 m²) et on DIT que le seuil des 150 m² n'a pas pu être vérifié."""
    total = None if sdp_existante_m2 is None else float(sdp_existante_m2) + float(surface_projet_m2)
    depasse_total = bool(total is not None and total > SEUIL_ARCHITECTE_M2)
    permis = surface_projet_m2 > SEUIL_DP_EXTENSION_M2 or depasse_total
    architecte = depasse_total
    regime = "permis" if permis else "dp"
    return {
        "regime": regime,                       # 'dp' | 'permis'
        "architecte": architecte,
        "total_m2": round(total, 1) if total is not None else None,
        "total_inconnu": sdp_existante_m2 is None,
        "source_regime": SOURCE_DP,
        "source_architecte": SOURCE_ARCHITECTE,
        "seuil_dp_m2": SEUIL_DP_EXTENSION_M2,
        "seuil_architecte_m2": SEUIL_ARCHITECTE_M2,
    }


def scenarios_maison(*, residuelle_m2: Optional[float], emprise_bati_m2: Optional[float],
                     zone_implantation_m2: Optional[float], marge_hauteur_m: Optional[float],
                     sdp_existante_m2: Optional[float]) -> list[dict]:
    """Les TROIS façons d'agrandir une maison, dérivées de la géométrie RÉELLE (décision Vic :
    « dériver de la géométrie réelle »). Chaque scénario n'est RETENU (`visible`) que s'il tient
    dans le gabarit ET dans la surface de plancher restante (mandat §4).

    - « Une pièce en plus » : extension de plain-pied, bornée au seuil de déclaration préalable
      (40 m²), à la surface restante, et à la place au sol libre (zone d'implantation − emprise
      du bâti). Reste ainsi la démarche la plus légère.
    - « Un étage » : surélévation d'UN niveau → surface ≈ emprise du bâti existant, bornée à la
      surface restante ; retenue seulement si la marge de hauteur laisse passer un niveau.
    - « Le maximum » : toute la surface de plancher encore autorisée (sortie directe du moteur).

    Renvoie une liste de dicts {cle, titre, sous_titre, surface_m2, visible, raison_masque,
    demarche:{…}} — le détail taxe est ajouté par le routeur (moteur de taxe)."""
    if residuelle_m2 is None or residuelle_m2 <= 0:
        return []
    R = float(residuelle_m2)
    out: list[dict] = []

    # 1) une pièce en plus — plain-pied
    zone_libre = None
    if zone_implantation_m2 is not None and emprise_bati_m2 is not None:
        zone_libre = max(0.0, float(zone_implantation_m2) - float(emprise_bati_m2))
    bornes = [R, SEUIL_DP_EXTENSION_M2]
    if zone_libre is not None:
        bornes.append(zone_libre)
    s1 = min(bornes)
    out.append(_scenario(
        cle="piece", titre="Une pièce en plus",
        sous_titre="Une extension de plain-pied à l'arrière (par exemple une chambre et une salle d'eau).",
        surface=s1, residuelle=R, sdp_existante=sdp_existante_m2,
        raison_min="pas de place au sol libre après les reculs" if (zone_libre is not None and zone_libre < SURFACE_MIN_SCENARIO_M2) else None))

    # 2) un étage — surélévation d'un niveau
    if emprise_bati_m2 and emprise_bati_m2 > 0:
        s2 = min(R, float(emprise_bati_m2))
        marge_ok = marge_hauteur_m is None or marge_hauteur_m >= HAUTEUR_NIVEAU_M
        raison = None
        if not marge_ok:
            raison = "la hauteur autorisée ne laisse pas passer un niveau de plus"
        out.append(_scenario(
            cle="etage", titre="Un étage",
            sous_titre="Une surélévation sur la maison actuelle.",
            surface=s2, residuelle=R, sdp_existante=sdp_existante_m2,
            raison_min=raison, force_masque=(not marge_ok)))

    # 3) le maximum — toute la surface restante
    out.append(_scenario(
        cle="maximum", titre="Le maximum",
        sous_titre="L'étage et l'extension : tout ce que le règlement autorise encore.",
        surface=R, residuelle=R, sdp_existante=sdp_existante_m2, raison_min=None))

    # Dé-doublonnage honnête : si « un étage » ou « une pièce » atteint déjà le maximum, la carte
    # « maximum » ferait doublon — on la garde seulement si elle apporte une surface supérieure.
    _dedup_maximum(out)
    return out


def _scenario(*, cle, titre, sous_titre, surface, residuelle, sdp_existante,
              raison_min, force_masque=False) -> dict:
    surface = round(float(surface), 0)
    visible = (surface >= SURFACE_MIN_SCENARIO_M2 and surface <= residuelle + 0.5
               and not force_masque)
    raison = None
    if not visible:
        raison = raison_min or (
            "ne tient pas dans la surface encore autorisée" if surface > residuelle
            else "surface trop faible pour être présentée")
    d = demarche(surface_projet_m2=surface, sdp_existante_m2=sdp_existante)
    return {"cle": cle, "titre": titre, "sous_titre": sous_titre,
            "surface_m2": surface, "visible": bool(visible),
            "raison_masque": raison, "demarche": d}


def _dedup_maximum(scenarios: list[dict]) -> None:
    visibles = [s for s in scenarios if s["visible"]]
    maxi = next((s for s in scenarios if s["cle"] == "maximum"), None)
    if maxi is None or not maxi["visible"]:
        return
    autres = [s for s in visibles if s["cle"] != "maximum"]
    if autres and max(s["surface_m2"] for s in autres) >= maxi["surface_m2"] - 0.5:
        maxi["visible"] = False
        maxi["raison_masque"] = "identique au scénario le plus ambitieux déjà montré"


def regles_depuis_gabarit(gabarit: dict) -> list[dict]:
    """Les règles du PLU à afficher, LUES des `appliedRules` du gabarit (chacune porte déjà sa
    valeur, son unité et sa référence d'article/page). On n'ajoute aucune règle ; on reformule
    juste pour l'affichage. La hauteur est servie à part par le gabarit (faîtage/égout)."""
    out: list[dict] = []
    seen = set()
    # Hauteur : phrase « X m au faîtage · Y m à l'égout » si les deux sont connus.
    hf = gabarit.get("hauteurReglementaireM")
    he = gabarit.get("hauteurEgoutM")
    if hf is not None or he is not None:
        parts = []
        if hf is not None:
            parts.append(f"{_m(hf)} m au faîtage")
        if he is not None:
            parts.append(f"{_m(he)} m à l'égout")
        art = _article_de(gabarit, ("Hauteur maximale", "Hauteur"))
        out.append({"label": "Hauteur maximale", "valeur": " · ".join(parts),
                    "article": art})
        seen.add("hauteur")
    for r in gabarit.get("appliedRules") or []:
        label = r.get("label") or ""
        if label.lower().startswith("hauteur"):
            continue  # déjà servie ci-dessus
        val = r.get("value")
        unit = r.get("unit")
        if val is None:
            continue  # règle sans valeur chiffrée → pas de ligne muette
        key = label.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({"label": label, "valeur": f"{_m(val)} {unit}".strip(),
                    "article": _article_source(r.get("source"))})
    return out


def a_verifier(*, risques: list[dict], plu_en_revision: bool,
               surface_cadastre_m2: Optional[float], surface_mesuree_m2: Optional[float]
               ) -> list[dict]:
    """Le bloc « À vérifier avant d'acheter » : révision du PLU (si connue), aléas/risques servis
    (déjà arbitrés et libellés en clair par `risques_arbitrage`), et écart cadastre/mesure. On ne
    fabrique aucun risque : on relaie ce que la cascade servie porte."""
    out: list[dict] = []
    if plu_en_revision:
        out.append({"titre": "Le PLU est en révision",
                    "detail": "Les règles peuvent changer. Un certificat d'urbanisme les fige "
                              "pendant 18 mois : demandez-le avant de signer."})
    for ligne in risques:
        titre = (ligne.get("detail") or "").strip()
        if not titre:
            continue
        out.append({"titre": titre, "detail": "", "source": ligne.get("source")})
    # Écart de surface cadastre ↔ mesure géométrique (seuil 3 % pour éviter le bruit d'arrondi).
    if surface_cadastre_m2 and surface_mesuree_m2:
        c = float(surface_cadastre_m2)
        g = float(surface_mesuree_m2)
        if c > 0 and abs(g - c) / c > 0.03:
            out.append({
                "titre": "Surface à confirmer",
                "detail": f"{_m(c)} m² au cadastre, {_m(g)} m² mesurés sur le plan. "
                          "Seul un bornage fait foi."})
    return out


# ── petits utilitaires d'affichage ───────────────────────────────────────────────────────
def _m(x) -> str:
    """Nombre « à la française » : entier sans décimale, sinon une décimale avec virgule."""
    try:
        f = float(x)
    except (TypeError, ValueError):
        return str(x)
    if abs(f - round(f)) < 0.05:
        return f"{int(round(f))}"
    return f"{f:.1f}".replace(".", ",")


def _m_date(iso: Optional[str]) -> Optional[str]:
    """Date ISO (AAAA-MM-JJ) → JJ/MM/AAAA. Renvoie l'entrée telle quelle si illisible."""
    if not iso:
        return None
    s = str(iso)[:10]
    parts = s.split("-")
    if len(parts) == 3 and all(parts):
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    return str(iso)


def _article_source(source) -> Optional[str]:
    if not isinstance(source, dict):
        return None
    art = source.get("article")
    return str(art) if art else None


def _article_de(gabarit: dict, labels) -> Optional[str]:
    for r in gabarit.get("appliedRules") or []:
        if (r.get("label") or "") in labels:
            return _article_source(r.get("source"))
    return None
