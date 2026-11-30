"""EXPORTS-FIX-4 — UN fait = UNE lecture, pour tous les documents (Dossier, Comparatif, Assemblage,
Apporteur, Bilan, Étude) et l'écran.

Chaque fonction lit la FICHE SERVIE (payload `/parcels/{idu}`, ou la ligne `_q_v2_fiche` qui la porte) et
rend la valeur à imprimer. Aucun calcul nouveau : on choisit la source et on la nomme une fois.
"""
from __future__ import annotations

from typing import Any


def etat_bati(fiche: dict[str, Any] | None) -> str:
    """État du bâti de la parcelle — « nu », « bati », « a_verifier » ou « indetermine ».

    Source unique : le bloc `le_bien` de la fiche (BD TOPO + détection aérienne CoSIA).
      • ≥ 1 bâtiment BD TOPO → « bati » ;
      • aucun bâtiment BD TOPO mais une emprise détectée par CoSIA → « a_verifier » ;
      • aucun des deux → « nu » ;
    Repli (bloc absent) : `etat_bien` de la fiche (« nu »/« bati »), sinon « indetermine ».
    `etat_bien = non_mesure` (emprise jamais calculée par le moteur de capacité) n'est PAS une détection
    de bâti : c'était la faute F1 (Comparatif « bâti détecté, à vérifier » sur une bande de voirie que
    le Dossier disait, à raison, non bâtie)."""
    f = fiche or {}
    lb = f.get("le_bien") or {}
    if lb.get("disponible"):
        n = lb.get("nb_batiments") or 0
        if n > 0 or (lb.get("emprise_batie_m2") or 0) > 0:
            return "bati"
        if (lb.get("cosia_detecte_m2") or 0) > 0:
            return "a_verifier"
        return "nu"
    eb = f.get("etat_bien")
    if eb in ("nu", "bati"):
        return eb
    return "indetermine"


def nom_proprietaire_societe(fiche: dict[str, Any] | None) -> str | None:
    """F10 — le nom de la personne morale propriétaire, tel que la fiche le sert (jamais un particulier :
    `proprietaire_moral` ne porte que des personnes morales identifiées par SIREN)."""
    pm = (fiche or {}).get("proprietaire_moral") or {}
    nom = (pm.get("denomination") or "").strip()
    return nom or None


def _ref_courte(ref: str | None) -> str:
    """« Art. 10.2 · p.74 (PLU, calibrage validé) » → « Art. 10.2, p. 74 » (sans note interne)."""
    if not ref:
        return ""
    r = str(ref).split(" : ")[0].split(" (")[0].strip()
    return r.replace(" · p.", ", p. ")


def texte_regle(r: dict | None) -> str | None:
    """Une règle de `regles_valeurs` telle qu'imprimée PARTOUT (Dossier, Comparatif, écrans).
    F11 — « non réglementé » n'est affirmé que si un article le dit (référence présente) ; sans
    référence, la règle n'a pas été trouvée : « Règle non renseignée »."""
    if not r:
        return None
    valeur = r.get("valeur")
    etat = r.get("etat") or ""
    ref = _ref_courte(r.get("reference"))
    if etat == "absent" and not ref:
        return "Règle non renseignée"
    if valeur in (None, ""):
        return None
    import re as _re
    v = _re.sub(r"(?<=\d)\.(?=\d)", ",", str(valeur))
    return f"{v} ({ref})" if ref else v


def regle_fiche(fiche: dict[str, Any] | None, cle: str) -> dict | None:
    """La règle `cle` (hauteur, emprise, recul_voirie, recul_limites…) de la zone DOMINANTE de la fiche,
    telle que la fiche la sert (`reglement_plu.zones[].regles_valeurs`). Une seule lecture pour tous."""
    zones = ((fiche or {}).get("reglement_plu") or {}).get("zones") or []
    if not zones:
        return None
    dom = max(zones, key=lambda z: z.get("part") if isinstance(z.get("part"), (int, float)) else -1)
    for r in dom.get("regles_valeurs") or []:
        if r.get("cle") == cle:
            return r
    return None


def prix_terrain_nu_section(db, idu: str) -> dict | None:
    """F6 — LE prix du terrain nu d'une parcelle, partout : médiane DVF des terrains de sa SECTION
    cadastrale (fonction unique `dvf_secteur.prix_sections`, seuil de diffusion appliqué), la section la
    plus fournie en ventes — exactement la sélection du Dossier §8 et du Comparatif. Rend
    {"prix_m2", "n", "fenetre"} ; `prix_m2` None sous le seuil (l'effectif reste dit)."""
    from .dvf_mediane import SEUIL_N
    from .dvf_secteur import prix_sections
    terr = [s for s in prix_sections(db, (idu or "")[:10])
            if (s.get("type_bien") or "").lower() in ("terrain", "terrain à bâtir") and (s.get("n_ventes") or 0) > 0]
    if not terr:
        return None
    sel = max(terr, key=lambda s: s.get("n_ventes") or 0)
    prix, n = sel.get("mediane_prix_m2"), sel.get("n_ventes")
    if prix is not None and n is not None and int(n) < SEUIL_N:
        prix = None
    return {"prix_m2": prix, "n": n, "fenetre": sel.get("fenetre")}


_THEMES = [
    ("dpu", r"préemption"),
    ("ppr_rouge", r"PPR.*\brouge\b|\brouge\b.*PPR"),
    ("ppr_bleue", r"PPR.*\bbleue\b|\bbleue\b.*PPR"),
    ("alea_mvt", r"^Aléa mouvement de terrain"),
    ("alea_inondation", r"^Aléa inondation"),
    ("bruit", r"bruit routier|[Cc]lassement sonore"),
    ("mixite", r"logements aidés|mixité sociale"),
]


def dedup_contraintes(liste: list[str]) -> list[str]:
    """§4 — UNE mention par contrainte : deux phrases du même thème (DPU « peut préempter » / « peut se
    substituer », aléa « niveau faible » / « niveau faible sur 100 % », PPR bleue ×3) n'en font qu'une — la
    plus précise (la plus longue), à la place de la première. Les autres phrases sont gardées telles quelles."""
    import re as _re
    out: list[str] = []
    place: dict[str, int] = {}
    for c in liste or []:
        if not c:
            continue
        th = next((k for k, rx in _THEMES if _re.search(rx, c)), None)
        if th in ("alea_mvt", "alea_inondation"):
            # deux NIVEAUX d'un même aléa (moyen sur 1 %, faible sur 99 %) sont deux faits distincts.
            _niv = _re.search(r"niveau\s+(très fort|très élevé|fort|élevé|moyen|faible)", c)
            th = f"{th}:{_niv.group(1) if _niv else ''}"
        if th is None:
            if c not in out:
                out.append(c)
            continue
        if th in place:
            i = place[th]
            if len(c) > len(out[i]):
                out[i] = c
        else:
            place[th] = len(out)
            out.append(c)
    return out
