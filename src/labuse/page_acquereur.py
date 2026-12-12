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

import math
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


# deux scénarios dont les surfaces sont à moins de 10 % l'un de l'autre « se valent » : on n'en
# montre qu'un (décision Vic — pas deux cartes jumelles).
_ECART_DOUBLON = 0.10


def message_place_au_sol() -> str:
    """Phrase CLIENT quand il ne reste plus de place au sol (la maison couvre déjà la zone
    constructible) : on le dit en clair, on ne masque pas en silence."""
    return ("Au sol, la maison occupe déjà toute la zone constructible : "
            "on agrandit en montant.")


def scenarios_maison(*, residuelle_m2: Optional[float], emprise_bati_m2: Optional[float],
                     zone_implantation_m2: Optional[float], marge_hauteur_m: Optional[float],
                     sdp_existante_m2: Optional[float]) -> dict:
    """Les façons d'agrandir une maison, dérivées de la géométrie RÉELLE. Chaque scénario n'est
    RETENU (`visible`) que s'il tient dans le gabarit ET dans la surface restante (mandat §4).
    Les surfaces sont TOUTES en surface de plancher (unité homogène) :

    - « Une pièce en plus » : extension de plain-pied, bornée au seuil de déclaration préalable
      (40 m²), à la surface restante, et à la place au sol libre (zone d'implantation − emprise).
    - « Un étage » : surélévation d'UN niveau → surface de plancher ≈ celle d'un niveau existant
      (SDP existante, unité HOMOGÈNE — pas l'emprise au sol, qui compte les murs et diffère),
      bornée à la surface restante ; retenue si la marge de hauteur laisse passer un niveau.
    - « Le maximum » : toute la surface de plancher encore autorisée (sortie directe du moteur).

    Renvoie {scenarios: [...], note_sol: str|None}. `note_sol` est servie quand « une pièce » est
    impossible faute de place au sol (phrase client), pour ne jamais masquer en silence."""
    if residuelle_m2 is None or residuelle_m2 <= 0:
        return {"scenarios": [], "note_sol": None}
    R = float(residuelle_m2)
    out: list[dict] = []
    note_sol = None

    # 1) une pièce en plus — plain-pied, dans la place au sol libre
    zone_libre = None
    if zone_implantation_m2 is not None and emprise_bati_m2 is not None:
        zone_libre = max(0.0, float(zone_implantation_m2) - float(emprise_bati_m2))
    if zone_libre is not None and zone_libre < SURFACE_MIN_SCENARIO_M2:
        # plus de place au sol : pas de carte « une pièce », mais une phrase claire.
        note_sol = message_place_au_sol()
    else:
        s1 = min([R, SEUIL_DP_EXTENSION_M2] + ([zone_libre] if zone_libre is not None else []))
        out.append(_scenario(
            cle="piece", titre="Une pièce en plus",
            sous_titre="Une extension de plain-pied à l'arrière, par exemple une chambre et une salle d'eau.",
            surface=s1, residuelle=R, sdp_existante=sdp_existante_m2))

    # 2) un étage — surélévation d'un niveau. SDP ajoutée ≈ SDP d'un niveau existant (unité
    #    homogène) ; repli sur l'emprise seulement si la SDP existante est inconnue.
    niveau = sdp_existante_m2 if sdp_existante_m2 is not None else emprise_bati_m2
    if niveau and niveau > 0:
        marge_ok = marge_hauteur_m is None or marge_hauteur_m >= HAUTEUR_NIVEAU_M
        if marge_ok:
            out.append(_scenario(
                cle="etage", titre="Un étage",
                sous_titre="Une surélévation d'un niveau sur la maison actuelle.",
                surface=min(R, float(niveau)), residuelle=R, sdp_existante=sdp_existante_m2))

    # 3) le maximum — toute la surface restante. La phrase s'ACCORDE à la place au sol : si l'on ne
    #    peut plus s'étendre (note_sol), on ne dit pas « en s'étendant ».
    maxi_sous = ("Tout ce que le règlement autorise encore, en montant."
                 if note_sol else "Tout ce que le règlement autorise encore, en montant et en s'étendant.")
    out.append(_scenario(cle="maximum", titre="Le maximum", sous_titre=maxi_sous,
                         surface=R, residuelle=R, sdp_existante=sdp_existante_m2))

    _dedoublonner(out)
    return {"scenarios": out, "note_sol": note_sol}


def _scenario(*, cle, titre, sous_titre, surface, residuelle, sdp_existante) -> dict:
    surface = round(float(surface), 0)
    visible = SURFACE_MIN_SCENARIO_M2 <= surface <= residuelle + 0.5
    d = demarche(surface_projet_m2=surface, sdp_existante_m2=sdp_existante)
    return {"cle": cle, "titre": titre, "sous_titre": sous_titre,
            "surface_m2": surface, "visible": bool(visible),
            "raison_masque": None if visible else "surface hors du cadre autorisé",
            "demarche": d}


def _dedoublonner(scenarios: list[dict]) -> None:
    """Masque les cartes jumelles : parmi deux scénarios visibles à moins de 10 % d'écart, on
    garde le plus ambitieux (surface la plus grande) et on retire l'autre."""
    vis = [s for s in scenarios if s["visible"]]
    vis.sort(key=lambda s: s["surface_m2"], reverse=True)
    for i, grand in enumerate(vis):
        if not grand["visible"]:
            continue
        for petit in vis[i + 1:]:
            if not petit["visible"]:
                continue
            if grand["surface_m2"] - petit["surface_m2"] <= _ECART_DOUBLON * grand["surface_m2"]:
                petit["visible"] = False
                petit["raison_masque"] = "trop proche d'un autre scénario pour être montré à part"


# ── niveaux déduits de la hauteur ─────────────────────────────────────────────────────────
NIVEAU_COMPTE_M = 3.0  # un niveau bâti ≈ 3 m (plancher compris) — pour COMPTER les niveaux


def niveaux(hauteur_egout_m: Optional[float]) -> Optional[str]:
    """« rez-de-chaussée et trois étages » déduit de la hauteur à l'égout (≈ 3 m par niveau).
    None si la hauteur est inconnue. Reste prudent : c'est un ordre de grandeur, pas une règle."""
    if hauteur_egout_m is None:
        return None
    n = max(1, round(float(hauteur_egout_m) / NIVEAU_COMPTE_M))
    etages = n - 1
    if etages <= 0:
        return "rez-de-chaussée"
    return f"rez-de-chaussée et {_lettres_etage(etages)} étage" + ("s" if etages > 1 else "")


def _lettres_etage(n: int) -> str:
    return {1: "un", 2: "deux", 3: "trois", 4: "quatre", 5: "cinq"}.get(n, str(n))


# ── règles PLU calibrées (lues de regles_zone, valeur sous clé propre à chaque rubrique) ────
def regles_depuis_calibrage(reg: dict) -> list[dict]:
    """Les règles du PLU à afficher, lues du calibrage `regles_zone(commune, zone)`. Chaque
    rubrique porte sa valeur sous une clé propre (hauteur→`m`, retraits→`min_m`, emprise→`pct`,
    pleine_terre→`pct`, stationnement→`places`, mixité→`quota_pct`) + article + page. Une valeur
    absente ou non validée ⇒ ligne NON affichée (jamais de ligne muette)."""
    out: list[dict] = []
    # Hauteur : « X m au faîtage · Y m à l'égout »
    hf, haf = _val(reg, ("hauteur", "faitage"), "m")
    he, hae = _val(reg, ("hauteur", "egout"), "m")
    if hf is not None or he is not None:
        parts = []
        if hf is not None:
            parts.append(f"{_m(hf)} m au faîtage")
        if he is not None:
            parts.append(f"{_m(he)} m à l'égout")
        out.append({"label": "Hauteur maximale", "valeur": " · ".join(parts), "article": haf or hae})
    v, a = _val(reg, ("retraits", "voie"), "min_m")
    if v is not None:
        out.append({"label": "Distance à la rue", "valeur": f"{_m(v)} m", "article": a})
    v, a = _val(reg, ("retraits", "limites_separatives"), "min_m")
    if v is not None:
        out.append({"label": "Distance aux voisins", "valeur": f"{_m(v)} m", "article": a})
    v, a = _val(reg, ("emprise_sol", "ces"), "pct")
    if v is not None:
        out.append({"label": "Emprise au sol maximale", "valeur": f"{_m(v)} % du terrain", "article": a})
    v, a = _val(reg, ("pleine_terre", "pct"), "pct")
    if v is not None:
        out.append({"label": "Surface à laisser perméable", "valeur": f"{_m(v)} % du terrain", "article": a})
    v, a = _val(reg, ("stationnement", "par_logement"), "places")
    if v is not None:
        n = float(v)
        out.append({"label": "Stationnement",
                    "valeur": f"{_m(n)} place" + ("s" if n >= 2 else "") + " par logement", "article": a})
    # Mixité / logements sociaux : feuille à la RACINE (pas de sous-feuille), clé `quota_pct`.
    mix = reg.get("mixite") if isinstance(reg, dict) else None
    if isinstance(mix, dict) and mix.get("statut") == "valide" and mix.get("quota_pct") is not None:
        out.append({"label": "Logements sociaux",
                    "valeur": f"{_m(mix['quota_pct'])} % du programme",
                    "article": _article(mix.get("article"), mix.get("page_pdf"))})
    return out


def _val(reg: dict, chemin: tuple, cle: str):
    """(valeur, article) d'une feuille calibrée VALIDE, ou (None, None). La valeur est sous `cle`
    (propre à la rubrique) ; l'article est « Art. X · p.N »."""
    noeud = reg if isinstance(reg, dict) else {}
    for p in chemin:
        noeud = noeud.get(p) if isinstance(noeud, dict) else None
        if noeud is None:
            return None, None
    if not isinstance(noeud, dict) or noeud.get("statut") not in (None, "valide"):
        return None, None
    val = noeud.get(cle)
    if val is None:
        return None, None
    return val, _article(noeud.get("article"), noeud.get("page_pdf"))


def _article(art, page) -> Optional[str]:
    if not art:
        return None
    a = str(art).strip()
    a = a if a.lower().startswith(("art", "ua", "u ")) or " " in a else f"Art. {a}"
    return f"{a} · p.{page}" if page else a


# ── « à vérifier » : révision PLU + risques (langage client) + écart de surface ─────────────
def a_verifier(*, risques_raw: list[dict], plu_en_revision: bool, plu_procedure: Optional[str],
               plu_prescrit_le: Optional[str],
               surface_cadastre_m2: Optional[float], surface_mesuree_m2: Optional[float]
               ) -> list[dict]:
    """Le bloc « À vérifier avant d'acheter », en LANGAGE CLIENT. Révision du PLU (si connue),
    risques TRADUITS (`risques_client`, zéro jargon moteur, familles regroupées), écart cadastre/
    mesure. On ne fabrique aucun risque : on relaie, reformulé, ce que la cascade servie porte."""
    out: list[dict] = []
    if plu_en_revision:
        intro = ""
        if plu_prescrit_le:
            intro = f"Une {plu_procedure or 'révision du PLU'} est en cours (prescrite le {_m_date(plu_prescrit_le)}). "
        out.append({"titre": "Le PLU est en révision",
                    "detail": intro + "Les règles peuvent changer. Un certificat d'urbanisme les "
                              "fige pendant 18 mois : demandez-le avant de signer."})
    for r in risques_client(risques_raw):
        out.append({"titre": r["titre"], "detail": r["phrase"]})
    if surface_cadastre_m2 and surface_mesuree_m2:
        c, g = float(surface_cadastre_m2), float(surface_mesuree_m2)
        if c > 0 and abs(g - c) / c > 0.03:
            out.append({"titre": "Surface à confirmer",
                        "detail": f"{_m(c)} m² au cadastre, {_m(g)} m² mesurés sur le plan. "
                                  "Seul un bornage fait foi."})
    return out


# mots du moteur interdits côté client (garde + test) : jamais servis sur la page.
MOTS_INTERDITS = ("anti-double-compte", "clippée", "clippé", "pré-faisabilité", "bloc potentiel",
                  "m73", "soft_flag", "hard_exclude", "recouvrement", "socle", "residuel",
                  "layer", "dryrun", "~", " pt ")
# acronymes en capitales à proscrire côté client (on écrit les termes en toutes lettres).
ACRONYMES_INTERDITS = ("PPR", "EBC", "ICPE", "SUP", "ZNIEFF", "ENS", "APB", "TRI", "CASIAS",
                       "AC1", "AC2", "PM1", "I4", "EL7", "DPU", "PPRL", "PPRI")

_SIMPLE_RISQUES = {
    "pente": ("Terrain en pente", "Le relief est marqué : un bâtiment en gradins peut être à prévoir."),
    "ravine": ("Proximité d'une ravine", "Une ravine passe près du terrain : un recul peut s'appliquer."),
    "icpe": ("Installation classée à proximité", "Une activité classée est proche : des nuisances sont possibles, à vérifier."),
    "sol_pollue": ("Ancien site industriel à proximité", "Un ancien site industriel est recensé : un diagnostic de sol peut être utile."),
    "cavite": ("Cavité souterraine à proximité", "Une cavité est recensée près du terrain : une étude de sol est conseillée."),
    "bruit_route": ("Bruit routier", "Le terrain borde une voie bruyante : une isolation renforcée est à prévoir."),
    "cinquante_pas": ("Bande des cinquante pas géométriques", "Le terrain touche la bande des cinquante pas : un régime foncier particulier s'applique, à vérifier."),
    "trait_de_cote": ("Recul du littoral", "Le terrain est dans une zone de recul du littoral."),
    "sup": ("Servitude d'utilité publique", "Une servitude s'applique sur le terrain (monument, réseau ou eau) : à vérifier avant de construire."),
    "eau": ("Présence d'eau", "De l'eau traverse ou borde le terrain : à prendre en compte."),
    "endiguement": ("Zone protégée par une digue", "Le terrain est protégé par une digue : des règles particulières peuvent s'appliquer."),
    "ens": ("Espace naturel protégé", "Le terrain touche un espace naturel protégé : les constructions y sont encadrées."),
    "znieff": ("Espace naturel protégé", "Le terrain touche un espace naturel d'intérêt écologique : les constructions y sont encadrées."),
    "cimetiere": ("Proximité d'un cimetière", "Un cimetière est proche : un recul de salubrité peut s'appliquer."),
}


def risques_client(raw: list[dict]) -> list[dict]:
    """Traduit les lignes de risque servies en points CLIENT {titre, phrase}, SANS aucun jargon
    moteur ni acronyme en capitales, en REGROUPANT les familles : un seul point « Plan de
    prévention des risques » pour zone rouge/bleue + aléas. `raw` = [{layer_name, detail}].
    On ne recopie JAMAIS la phrase du moteur : on détecte des mots-clés et on réécrit."""
    import re
    textes = [((l.get("layer_name") or ""), (l.get("detail") or "").lower()) for l in raw]
    blob = " ".join(d for _, d in textes)

    def present(*mots):
        return any(m in blob for m in mots)

    out: list[dict] = []
    vus: set = set()

    def add(cle, titre, phrase):
        if cle not in vus:
            vus.add(cle)
            out.append({"titre": titre, "phrase": phrase})

    # 1) risque naturel (plan de prévention des risques) — UN seul point, aléas + zonage réunis.
    hazard_layers = {"risques", "mvt", "submersion_marine", "tri_zone"}
    if any(ln in hazard_layers for ln, _ in textes) or present("aléa", "zone rouge", "zone bleue", "inondation", "submersion"):
        aleas = []
        if present("mouvement de terrain", "mouvement_terrain"):
            aleas.append("mouvement de terrain")
        if present("inondation"):
            aleas.append("inondation")
        if present("submersion"):
            aleas.append("submersion marine")
        p = "Ce terrain est concerné par un risque naturel"
        if aleas:
            p += " (" + ", ".join(aleas) + ")"
        p += ". "
        if present("zone rouge", "inconstructible", "exclue"):
            p += "Une partie peut être inconstructible"
            p += " ; le reste reste constructible sous conditions. " if present("zone bleue") else ". "
        elif present("zone bleue", "sous condition"):
            p += "Il est constructible sous conditions. "
        p += "À confirmer au règlement du plan de prévention des risques."
        add("risque_naturel", "Plan de prévention des risques", p)

    # 2) espace boisé classé
    if present("espace boisé", "boisé classé", "espaces boisés"):
        pct = _pct_dans(textes, "boisé")
        q = f" (environ {pct} %)" if pct else ""
        add("ebc", "Espace boisé classé", f"Une partie du terrain{q} est classée espace boisé : on ne peut pas y construire.")

    # 3) corridor écologique
    if present("corridor"):
        add("corridor", "Corridor écologique", "Le terrain touche un corridor écologique à préserver : les constructions y sont encadrées.")

    # 4) partie non constructible (zonage mixte agricole/naturel)
    for ln, d in textes:
        if ln == "zonage_plu_gpu" and "inconstructible" in d:
            if "100" in d:
                add("zonage", "Terrain non constructible", "D'après le plan local d'urbanisme, ce terrain est en zone agricole ou naturelle : il n'est pas constructible.")
            else:
                add("zonage", "Partie du terrain non constructible", "Une partie du terrain est en zone agricole ou naturelle : seule la part urbaine peut être bâtie.")
            break

    # 5) familles simples (un titre + une phrase, déjà sans jargon)
    for ln, _ in textes:
        if ln in _SIMPLE_RISQUES:
            t, p = _SIMPLE_RISQUES[ln]
            add(ln, t, p)
    return out


def _pct_dans(textes, mot) -> Optional[int]:
    import re
    for _, d in textes:
        if mot in d:
            m = re.search(r"(\d+)\s*%", d)
            if m:
                return int(m.group(1))
    return None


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


# seuil de rupture entre deux segments pour marquer un VRAI coin du terrain : au-delà de 10° de
# changement de direction, on est sur un nouveau côté ; en deçà, c'est le même côté (le cadastre
# découpe souvent un côté droit par des points intermédiaires presque alignés).
_COIN_DEG = 10.0


def cotes_depuis_anneaux(ring2975: list | None, ring4326: list | None,
                         area_m2: Optional[float] = None) -> Optional[dict]:
    """Les DEUX plus grands CÔTÉS du terrain, cotés à leur longueur RÉELLE (mètres planaires, EPSG
    2975). Un CÔTÉ = une suite de segments consécutifs presque alignés (rupture de direction < 10°
    = même côté) ; sa longueur est la SOMME des segments, son étiquette se pose au milieu du côté.
    `ring2975` donne les longueurs, `ring4326` le même anneau (même ordre) en lon/lat (dessin).
    Garde-fou : si le plus grand côté au carré est inférieur à la moitié de la surface, on ne sert
    AUCUNE cote (mesure douteuse) plutôt qu'un chiffre faux. None si anneau inexploitable."""
    if not ring2975 or not ring4326 or len(ring2975) < 4 or len(ring2975) != len(ring4326):
        return None
    n = len(ring2975) - 1  # nombre d'arêtes (l'anneau est fermé : ring[n] == ring[0])
    if n < 3:
        return None
    aretes = []
    for i in range(n):
        (ax, ay), (bx, by) = ring2975[i], ring2975[i + 1]
        length = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
        aretes.append((length, ((bx - ax) / length, (by - ay) / length) if length > 0 else (0.0, 0.0)))
    seuil = math.cos(math.radians(_COIN_DEG))
    # COINS = sommets où la direction tourne de ≥ 10° (entre l'arête entrante et la sortante).
    coins = []
    for i in range(n):
        d_in, d_out = aretes[(i - 1) % n][1], aretes[i][1]
        if (d_in[0] * d_out[0] + d_in[1] * d_out[1]) < seuil:
            coins.append(i)
    if len(coins) < 2:
        return None
    # CÔTÉS = suites d'arêtes entre deux coins consécutifs (cyclique).
    cotes = []
    for k in range(len(coins)):
        debut, fin = coins[k], coins[(k + 1) % len(coins)]
        idxs, longueur, i = [], 0.0, debut
        while True:
            longueur += aretes[i][0]
            idxs.append(i)
            i = (i + 1) % n
            if i == fin:
                break
        cotes.append({"longueur": longueur, "aretes": idxs})
    cotes.sort(key=lambda c: c["longueur"], reverse=True)
    if area_m2 and cotes[0]["longueur"] ** 2 < float(area_m2) / 2.0:
        return None  # mesure douteuse (ex. on aurait mesuré un segment, pas le côté entier)
    return {"cotes": [{"length_m": round(c["longueur"], 1), "mid": _milieu_cote(c, aretes, ring4326, n)}
                      for c in cotes[:2]]}


def _milieu_cote(cote: dict, aretes: list, ring4326: list, n: int) -> list:
    """Le point (lon/lat) au MILIEU du côté (à mi-longueur cumulée le long de ses segments)."""
    cible = cote["longueur"] / 2.0
    acc = 0.0
    for i in cote["aretes"]:
        length = aretes[i][0]
        if length > 0 and acc + length >= cible:
            frac = (cible - acc) / length
            a, b = ring4326[i], ring4326[i + 1]
            return [a[0] + (b[0] - a[0]) * frac, a[1] + (b[1] - a[1]) * frac]
        acc += length
    dernier = cote["aretes"][-1]
    return ring4326[dernier + 1]


def _m_date(iso: Optional[str]) -> Optional[str]:
    """Date ISO (AAAA-MM-JJ) → JJ/MM/AAAA. Renvoie l'entrée telle quelle si illisible."""
    if not iso:
        return None
    s = str(iso)[:10]
    parts = s.split("-")
    if len(parts) == 3 and all(parts):
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    return str(iso)
