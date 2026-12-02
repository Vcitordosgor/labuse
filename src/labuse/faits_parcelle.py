"""EXPORTS-FIX-4 — UN fait = UNE lecture, pour tous les documents (Dossier, Comparatif, Assemblage,
Apporteur, Bilan, Étude) et l'écran.

Chaque fonction lit la FICHE SERVIE (payload `/parcels/{idu}`, ou la ligne `_q_v2_fiche` qui la porte) et
rend la valeur à imprimer. Aucun calcul nouveau : on choisit la source et on la nomme une fois.
"""
from __future__ import annotations

import re as _re_mod
_re_note = _re_mod.compile(r" \((?!p\. ?\d)")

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
    # EXPORTS-FIX-4 (E14) — on coupe la note « (PLU, calibrage validé) », pas « (p. 33) » d'un renvoi d'annexe.
    r = _re_note.split(str(ref).split(" : ")[0])[0].strip()
    from .exports.rendu import normaliser_refs   # EXPORTS-DA-FIX-1 (décision 5) — format unique
    return normaliser_refs(r.replace(" · p.", ", p. "))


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


def n_categories_contraintes(db, idu: str) -> int | None:
    """F3 — LE nombre de contraintes relevées, partout : les CATÉGORIES de l'outil Pièges et risques
    (`servitudes.contraintes_parcelle`, chaque catégorie comptée une fois) — le compte de la pastille de
    la fiche. None si la lecture échoue."""
    try:
        # FICHE-20-FIX-1 B8 — le compteur UNIQUE des pièges et risques (fiche = Dossier = Comparatif).
        from .api.servitudes import pieges_risques
        return pieges_risques(db, idu)["n"]
    except Exception:  # noqa: BLE001 — lecture annexe, jamais bloquante
        getattr(db, "rollback", lambda: None)()
        return None


#: E15 — mots qui désignent un ÉTABLISSEMENT (forme juridique, enseigne, service public) : un libellé qui en
#: porte un garde son nom. Sans aucun de ces mots, un libellé de 2 à 6 mots alphabétiques est lu comme le
#: nom d'une PERSONNE PHYSIQUE (entrepreneur individuel, professionnel de santé de la BPE) : on ne l'imprime pas.
_MOTS_ETABLISSEMENT = {
    "SARL", "SAS", "SASU", "SA", "EURL", "SCI", "SNC", "SELARL", "SELAS", "SELAFA", "SCM", "SCP", "SEM", "GIE",
    "SOCIETE", "STE", "STÉ", "GROUPE", "ETS", "ETABLISSEMENTS", "ÉTABLISSEMENTS", "ASSOCIATION", "ASS", "ASSO",
    "COMMUNE", "MAIRIE", "ECOLE", "ÉCOLE", "COLLEGE", "COLLÈGE", "LYCEE", "LYCÉE", "CRECHE", "CRÈCHE", "UNIVERSITE",
    "PHARMACIE", "CABINET", "CENTRE", "CLINIQUE", "LABORATOIRE", "HOPITAL", "HÔPITAL", "EHPAD", "MAISON",
    "BOULANGERIE", "PATISSERIE", "PÂTISSERIE", "BOUCHERIE", "EPICERIE", "ÉPICERIE", "SUPERETTE", "SUPÉRETTE",
    "SUPERMARCHE", "SUPERMARCHÉ", "HYPERMARCHE", "MARCHE", "MARCHÉ", "LEADER", "CARREFOUR", "PRICE", "SHOP",
    "GARAGE", "AUTO", "AUTOS", "STATION", "HOTEL", "HÔTEL", "RESTAURANT", "SNACK", "BAR", "CAFE", "CAFÉ",
    "BANQUE", "CREDIT", "CRÉDIT", "CAISSE", "POSTE", "AGENCE", "BOUTIQUE", "MAGASIN", "DISTRIBUTION",
    "SERVICES", "SERVICE", "COIFFURE", "SALON", "INSTITUT", "LIBRAIRIE", "PRESSING", "OPTIQUE", "TABAC",
    "PRESSE", "QUINCAILLERIE", "BRICOLAGE", "JARDINERIE", "FLEURS", "IMMOBILIER", "ASSURANCES", "ASSURANCE",
    "TRANSPORTS", "TRANSPORT", "TAXI", "AMBULANCES", "AMBULANCE", "POMPES", "FUNEBRES", "FUNÈBRES", "STUDIO",
    "CLUB", "STADE", "GYMNASE", "PISCINE", "COMPLEXE", "SALLE", "ESPACE", "BIBLIOTHEQUE", "MEDIATHEQUE",
    "DE", "DU", "DES", "LA", "LE", "LES", "L", "D", "AU", "AUX", "&", "AND", "CO",
}


def est_personne_physique(nom: str | None) -> bool:
    """E15 — vrai si le libellé est (selon toute vraisemblance) le nom d'une personne physique."""
    import re as _re
    if not nom:
        return False
    mots = [m for m in _re.split(r"[\s'’\-]+", str(nom).upper().strip()) if m]
    if not 2 <= len(mots) <= 6:
        return False
    if any(m in _MOTS_ETABLISSEMENT for m in mots):
        return False
    return all(_re.fullmatch(r"[A-ZÀ-ÖØ-Ý]+", m) for m in mots)


SOURCE_PM_NOM = "DGFiP — parcelles des personnes morales"


def millesime_pm_servi(db) -> str | None:
    """Le millésime RÉELLEMENT servi des propriétaires personnes morales (table servie
    `parcelle_personne_morale`), dit comme les autres sources datées : « millésime 2026 (situation au
    1ᵉʳ janvier) » — le panel 2019→2025 n'est que l'historique de détention."""
    try:
        from sqlalchemy import text
        m = db.execute(text("SELECT max(millesime) FROM parcelle_personne_morale")).scalar()
    except Exception:  # noqa: BLE001 — table absente (base de test) : pas d'override
        getattr(db, "rollback", lambda: None)()
        return None
    if not m:
        return None
    m = str(m).strip()[:4]
    return f"millésime {m} (situation au 1ᵉʳ janvier {m}) ; historique de détention depuis 2019"


_ANNEXES_CACHE: list | None = None


def _renvois_annexe() -> list:
    """E14 — les articles qui RENVOIENT à une annexe, lus du calibrage (`annexe` + `page_article`) :
    [(article, page_article, libellé de l'annexe, page de l'annexe)]."""
    global _ANNEXES_CACHE
    if _ANNEXES_CACHE is not None:
        return _ANNEXES_CACHE
    import yaml
    from .plu.destinations import _DEST_DIR
    vus: set = set()

    def _parcourir(o):
        if isinstance(o, dict):
            if o.get("annexe") and o.get("page_article") and o.get("article") and o.get("page_pdf"):
                vus.add((str(o["article"]).strip(), int(o["page_article"]), str(o["annexe"]), int(o["page_pdf"])))
            for v in o.values():
                _parcourir(v)
        elif isinstance(o, list):
            for v in o:
                _parcourir(v)
    try:
        for f in sorted(_DEST_DIR.glob("*.yaml")):
            _parcourir(yaml.safe_load(f.read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001 — sans calibrage lisible, rien n'est réécrit
        pass
    _ANNEXES_CACHE = sorted(vus)
    return _ANNEXES_CACHE


def citer_annexes(texte: str) -> str:
    """E14 — « art. Ub 12.2 · p. 103 » (page de l'ANNEXE donnée comme page de l'article) devient
    « art. Ub 12.2 (p. 33), annexe stationnement p. 103 », partout où un texte déjà composé le cite."""
    import re as _re
    if not texte:
        return texte
    for art, p_art, lib, p_ann in _renvois_annexe():
        texte = _re.sub(rf"{_re.escape(art)}(?:\s*\(renvoi annexe\))?\s*·\s*p\.\s?{p_ann}\b",
                        f"{art} (p. {p_art}), {lib} p. {p_ann}", texte)
    return texte


def texte_ligne_cascade(ligne: dict[str, Any], fiche: dict[str, Any] | None) -> str:
    """EXPORTS-FIX-5 LOT 3 — UNE pente par parcelle dans tous les documents.

    La ligne de cascade `pente` imprime le MAXIMUM des mailles de pente qui touchent la parcelle
    (« Pente très forte (~92% > seuil 30%) », `cascade/layers/phase1.py`), sans le dire — alors que le
    Dossier, l'Étude et le Gabarit impriment la pente MOYENNE RGE ALTI de `parcel_terrain` (« 14,8°
    (26 %) »). Au rendu (la cascade et le classement ne bougent pas), la ligne `pente` est réécrite sur
    la mesure de la fiche : moyenne au format unique `pente_courte`, maximum NOMMÉ « au maximum ».
    Autres lignes : texte inchangé (`detail`, sinon `libelle`)."""
    texte = str(ligne.get("detail") or ligne.get("libelle") or "")
    # FICHE-20-FIX-1 C12 — la ligne `surface` disait « Surface utile 626 m² » (aire du PLAN, mot faux) :
    # réécrite au rendu (cascade et classement inchangés) avec les DEUX mesures nommées.
    if ligne.get("layer") == "surface":
        return texte_surface(fiche) or texte
    # La ligne de DÉCLASSEMENT du scoring porte elle aussi le maximum des mailles (« pente 67 % —
    # aménagement difficile », `scoring/declassement.py`) : même réécriture, même texte que la ligne
    # pente (le dédoublonnage du Comparatif n'en garde alors qu'une).
    est_pente = ligne.get("layer") == "pente" or (
        ligne.get("layer") == "declassement" and texte.lower().startswith("pente "))
    if not est_pente:
        return texte
    t = (fiche or {}).get("terrain") or {}
    moy, mx = t.get("pente_moy_deg"), t.get("pente_max_deg")
    if moy is None:
        return texte
    from .pente_fmt import pente_courte
    base = f"Pente {pente_courte(float(moy))} en moyenne"
    if mx is not None and float(mx) > float(moy):
        base += f", {str(round(float(mx), 1)).replace('.', ',')}° au maximum"
    if ligne.get("result") in ("SOFT_FLAG", "HARD_EXCLUDE") or ligne.get("layer") == "declassement":
        return base + " — forte pente par endroits : terrassement et accès renchéris (majoration VRD du bilan), pas une exclusion."
    return base + " — calculée, non éliminatoire."



def phrase_vente_groupee(m: dict) -> str | None:
    """FICHE-20-FIX-1 B10 — la mention « vente groupée » de l'écran (marche.tsx), la même au Dossier, à
    l'Identité et à l'Apporteur : le prix d'une mutation multi-parcelles n'est pas celui de CETTE parcelle.
    None si la vente porte sur la seule parcelle."""
    if not (isinstance(m, dict) and m.get("multi_parcelles")):
        return None
    n = m.get("n_parcelles")
    combien = f"{n} parcelles" if n else "plusieurs parcelles"
    from .exports.registre_fmt import fmt_eur
    prix = f" ({fmt_eur(m['valeur'])})" if m.get("valeur") else ""
    an = str(m.get("date_mutation") or m.get("date") or "")[:4]
    return (f"Vente groupée ({combien}{', ' + an if an else ''}) — le prix global de la mutation{prix} "
            "n'est pas attribuable à cette seule parcelle")



def texte_surface(fiche: dict[str, Any] | None) -> str | None:
    """FICHE-20-FIX-1 C12 — « Contenance cadastrale 653 m² · surface mesurée sur plan 626 m². » : la
    contenance (acte, tuile de la fiche) et l'aire du contour du plan, NOMMÉES. Plus de « surface utile »."""
    f = fiche or {}
    cont = f.get("contenance_m2")
    plan = f.get("surface_m2")
    from .exports.registre_fmt import fmt_m2
    bouts = []
    if cont:
        bouts.append(f"Contenance cadastrale {fmt_m2(round(float(cont)))}")
    if plan:
        bouts.append(("surface mesurée sur plan " if bouts else "Surface mesurée sur plan ")
                     + fmt_m2(round(float(plan))))
    return (" · ".join(bouts) + ".") if bouts else None



def motif_tuile_sdp(fiche: dict[str, Any] | None) -> str | None:
    """FICHE-20-FIX-2 (3) — la CAUSE de la tuile SDP quand la capacité n'est pas calculée, lue sur la
    lecture unique `potentiel_a_batir` (la même que l'écran) : zone à urbaniser fermée. None sinon."""
    pab = (fiche or {}).get("potentiel_a_batir") or {}
    if pab.get("fermeture_au"):
        z = pab.get("zone_lib")
        return "non calculé — zone à urbaniser fermée" + (f" ({z})" if z else "")
    return None
