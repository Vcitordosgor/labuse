"""Lien vers le règlement PLU par zone — M9 lot 2.

Chaque zone affichée en fiche renvoie vers la page/section exacte du règlement PLU.
La traçabilité article/page vit dans les YAML calibrés (`config/plu_<commune>.yaml`,
clés `*_src` + bloc `source`) ; ce module la relaie SANS rien inventer :

  - commune OUTILLÉE (YAML présent) → document + URL + citations article/page ;
    quand la page imprimée est connue, on construit un lien profond `…pdf#page=N`
    (N = page imprimée + `offset_pdf_vs_imprimee`).
  - commune NON OUTILLÉE → repli propre : référence GPU (idurba) + note explicite,
    jamais une page inventée.
"""

from __future__ import annotations

import re

# PRE-DEPLOY-1 (lot B) — on référence les fonctions VIA le module `zonage`, jamais par des noms
# copiés (`from …zonage import resolve_zone`). Un `from x import y` fige une COPIE de la fonction à
# l'import : si un test monkeypatche `zonage.resolve_zone` PUIS déclenche le 1ᵉʳ import de ce module,
# la copie capturée reste le stub (monkeypatch ne restaure que `zonage.*`, pas la copie) → fuite
# inter-fichiers (test_faisabilite3 empoisonnait test_retours11f3::f4). Via le module, tout patch et
# toute restauration de `zonage.*` sont vus ici. A_VERIFIER est une constante (copie sans risque).
from .faisabilite import zonage as _zonage
from .faisabilite.zonage import A_VERIFIER

_GPU_CONSULT = "https://www.geoportail-urbanisme.gouv.fr/"


def _page_imprimee(reference: str) -> int | None:
    """Première page imprimée citée dans une référence (« Art. 10.2, p.20-21 » → 20).

    Le « p » de la pagination doit être un MOT (précédé d'un non-lettre) : sinon le « p » du NOM
    d'article le capte à tort (« Art. Up3.4 · p.147 » renvoyait 3, le « p3 » de « Up3 », au lieu de
    147 — l'ancre `#page=3` pointait le préambule au lieu de l'article d'emprise). Le lookbehind
    `(?<![A-Za-z])` ignore les « p » collés à une lettre (Up, AUp, UCp…) ; `p+` gère « pp. »."""
    m = re.search(r"(?<![A-Za-z])p+\.?\s*(\d+)", reference or "")
    return int(m.group(1)) if m else None


def _fmt_valeur(v, unite: str) -> tuple[str | None, str]:
    """RETOURS-11F3 F4 — formate une valeur de règle PLU + son état. Jamais une valeur inventée :
    None = « non réglementé » (le PLU dit « il n'est pas fixé de règle »), a_verifier = « à vérifier »
    (présent mais ambigu, on ne comble pas). Retourne (texte | None si à masquer, etat)."""
    if v is None:
        return "non réglementé", "absent"
    if v == A_VERIFIER:
        return "à vérifier au règlement", "a_verifier"
    if isinstance(v, (int, float)):
        n = int(v) if float(v).is_integer() else v
        return f"{n} {unite}".strip(), "chiffre"
    return str(v), "texte"   # ex. stationnement « 1 place / logement »


def _article_court(source: str | None) -> str | None:
    """« Art. Ud12.2 · p.67 (…) » → « Ud 12.2 » : un renvoi d'article lisible pour le client."""
    if not source:
        return None
    m = re.search(r"Art\.?\s*([A-Za-z]+)\s*(\d+(?:\.\d+)?)", source)
    return f"{m.group(1)} {m.group(2)}" if m else None


#: EXPORTS-FIX-5 (finition, AFFICHAGE SEULEMENT) — zones où la hauteur du règlement n'est pas une valeur
#: chiffrée en base : on écrit LA RÈGLE telle que le règlement la pose, avec article et page, au lieu de
#: « non réglementé » (faux) ou d'une valeur sans base (« 9 m estimés » en Udo). Le calcul (moteur, Gabarit,
#: bilans) ne lit pas ce texte. Textes relus au règlement (`plu_reglement_extrait`, mesure Lot 6).
_HAUTEUR_REGLE_ECRITE: dict[tuple[str, str], tuple[str, str]] = {
    ("97411", "Ud"): ("hauteur limitée à la distance jusqu'à l'alignement opposé (prospect L ≥ H ; ligne à "
                      "10 m de l'alignement si la voie fait moins de 10 m), sans hauteur absolue",
                      "Art. Ud.10 · p.44"),
    ("97411", "Udo"): ("50 m au plus en bordure de la grande place publique, rue Maréchal Leclerc et "
                       "boulevard Nehru ; pas d'autre hauteur fixée par l'article", "Art. Ud.10 · p.44"),
    ("97411", "Uu"): ("pas de hauteur maximale fixée ; hauteur limitée par le prospect de l'article Uu.6 "
                      "(p. 48) : distance jusqu'à l'alignement opposé (L ≥ H ; ligne à 10 m de l'alignement si "
                      "la voie fait moins de 10 m)", "Art. Uu.10 · p.49"),
    ("97407", "1AUmut"): ("18 m", "Art. 1AUindicée 8 · p.146"),
    ("97405", "UF"): ("hauteur fixée selon le terrain naturel avant travaux (schéma du règlement)",
                      "Art. UF.10 · p.70"),
    ("97405", "UFcim"): ("hauteur fixée selon le terrain naturel avant travaux (schéma du règlement)",
                         "Art. UF.10 · p.70"),
    ("97405", "AUF"): ("hauteur fixée selon le terrain naturel avant travaux (schéma du règlement)",
                       "Art. AUF.10 · p.120"),
}


#: EXPORTS-FIX-5 (finition 2, AFFICHAGE SEULEMENT) — quand la hauteur que le calcul de capacité RETIENT
#: diffère de la règle écrite, on le dit sous la règle. Valeurs MESURÉES sur le moteur (étape « Niveaux
#: constructibles » de `parcel_faisabilite`, toutes les parcelles Uu/Udo, 41 Ud) et sur la largeur de voie
#: (`_facade_largeur`, toutes les parcelles Ud/Uu) — jamais recalculées ici, le calcul ne lit pas ce texte.
_HAUTEUR_RETENUE_CALCUL: dict[tuple[str, str], str] = {
    ("97411", "Ud"): ("Hauteur retenue pour le calcul : 10 m (jusqu'à 12 m selon la largeur de la voie) "
                      "(hypothèse prudente LABUSE, le règlement ne fixe pas de hauteur absolue)"),
    ("97411", "Uu"): ("Hauteur retenue pour le calcul : 10 m (davantage si la voie est plus large) "
                      "(hypothèse prudente LABUSE, le règlement ne fixe pas de hauteur absolue)"),
    ("97411", "Udo"): ("Hauteur retenue pour le calcul : aucune — la capacité n'est pas chiffrée en Udo "
                       "(hauteur non réductible à un nombre par parcelle)"),
}


def _hauteur_regle_ecrite(commune: str | None, zone: str | None) -> tuple[str, str] | None:
    if not zone:
        return None
    try:
        from .faisabilite.zonage import _insee
        insee = _insee(commune) if commune and not str(commune).isdigit() else commune
    except Exception:  # noqa: BLE001 — commune non résolue : pas de texte particulier
        return None
    cle = (str(insee or ""), str(zone))
    regle = _HAUTEUR_REGLE_ECRITE.get(cle)
    if regle and cle in _HAUTEUR_RETENUE_CALCUL:
        return f"{regle[0]}. {_HAUTEUR_RETENUE_CALCUL[cle]}", regle[1]
    return regle


def _hauteur_fourchette(commune: str | None, zone: str | None) -> tuple[str, str] | None:
    """PLU-FIX-1 (D1, décision Vic 06/12) — hauteur fixée SECTEUR PAR SECTEUR au document graphique,
    secteur de la parcelle non cartographié : la fiche montre la FOURCHETTE écrite au règlement
    (« 4 à 15 m à l'égout selon le secteur — plan des hauteurs à consulter ») avec son article et sa
    page. Affichage seul : aucune capacité n'en est tirée (la zone reste non calibrée). None si le
    règlement ne donne pas de table de valeurs pour la zone (→ « hauteur à vérifier au règlement »)."""
    if not zone:
        return None
    try:
        from .faisabilite.zonage import _insee
        from .plu import destinations as _D
        insee = _insee(commune) if commune and not str(commune).isdigit() else commune
        h = (_D.regles_zone(str(insee or ""), str(zone)) or {}).get("hauteur") or {}
    except Exception:  # noqa: BLE001 — commune/zone non calibrée : pas de fourchette
        return None
    for cle, lieu in (("egout", "à l'égout"), ("faitage", "au faîtage")):
        f = h.get(cle)
        if not (isinstance(f, dict) and f.get("plage")):
            continue
        pm = f.get("plage_m")
        vals = sorted(float(v) for v in (pm.values() if isinstance(pm, dict) else pm or [])
                      if isinstance(v, (int, float)))
        if len(vals) < 2:
            continue
        fmt = lambda v: str(int(v)) if v.is_integer() else str(v).replace(".", ",")  # noqa: E731
        ref = " · ".join(x for x in (f"Art. {f['article']}" if f.get("article") else None,
                                      f"p.{f['page_pdf']}" if f.get("page_pdf") else None) if x)
        return (f"{fmt(vals[0])} à {fmt(vals[-1])} m {lieu} selon le secteur — "
                "plan des hauteurs à consulter", ref or None)
    return None


def _regles_valeurs(rules, base_url: str | None, offset: int, commune: str | None = None,
                    zone: str | None = None) -> list[dict]:
    """Le TABLEAU des règles clés de la zone AVEC leurs VALEURS (F4) — pas seulement des références
    d'articles. Chaque ligne : libellé · valeur formatée · état · source (article/page) + lien profond.
    Une hauteur combine faîtage (hf) et égout (he) quand les deux sont chiffrés."""
    def _url(ref):
        pi = _page_imprimee(ref or "")
        return f"{base_url}#page={pi + offset}" if base_url and pi else base_url

    src = rules.sources or {}
    exc_all = getattr(rules, "exceptions", None) or {}

    def _exc(cle: str) -> list[dict]:
        # PLU-EXCEPTIONS-1 — les exceptions de la règle, servies AVEC elle (id `<cle>.exception`),
        # relayées telles quelles (texte verbatim + article + page + porte). Jamais recomposé.
        return [{"id": f"{cle}.exception", **e} for e in (exc_all.get(cle) or [])]

    out: list[dict] = []
    # Hauteur — faîtage prioritaire, égout en complément (le règlement raisonne au faîtage par défaut).
    htxt, hetat = None, "absent"
    if isinstance(rules.hf_m, (int, float)) or isinstance(rules.he_m, (int, float)):
        parts = []
        if isinstance(rules.hf_m, (int, float)):
            parts.append(f"{int(rules.hf_m) if float(rules.hf_m).is_integer() else rules.hf_m} m au faîtage")
        if isinstance(rules.he_m, (int, float)):
            parts.append(f"{int(rules.he_m) if float(rules.he_m).is_integer() else rules.he_m} m à l'égout")
        htxt, hetat = " · ".join(parts), "chiffre"
    elif rules.hf_m == A_VERIFIER or rules.he_m == A_VERIFIER:
        htxt, hetat = "à vérifier au règlement", "a_verifier"
    else:
        htxt, hetat = "non réglementé", "absent"
    ref_h = src.get("hauteur")
    _fourchette = _hauteur_fourchette(commune, zone) if hetat == "a_verifier" else None
    if _fourchette:
        # PLU-FIX-1 — fourchette du règlement (secteur non cartographié) : texte + article/page ;
        # l'état reste « a_verifier » (badge « À vérifier », jamais « chiffre » ni « Sourcé ») — la
        # capacité reste non calculée.
        htxt, ref_h = _fourchette[0], (_fourchette[1] or ref_h)
    _ecrite = _hauteur_regle_ecrite(commune, zone)
    if _ecrite:
        htxt, ref_h = _ecrite
        hetat = "texte"
    out.append({"cle": "hauteur", "libelle": "Hauteur max", "valeur": htxt, "etat": hetat,
                "reference": ref_h, "url": _url(ref_h), "exceptions": _exc("hauteur")})
    # CHIRURGICAL-FIX-1 (LOT H pt8) — la règle d'« espaces libres » (art. 2.6) garde SON nom : surface
    # perméable, pleine terre, biotope ou espaces verts selon sa citation (jamais « pleine terre » pour
    # une règle de perméabilité — AM0838/UE L'Étang-Salé : « 25 % … perméable »).
    from .faisabilite.zonage import libelle_espaces_libres
    _pt_lib = libelle_espaces_libres(getattr(rules, "pleine_terre_nature", None)) + " min"
    for cle, libelle, val, unite, skey in (
        ("emprise", "Emprise au sol max", rules.emprise_sol_pct, "%", "emprise"),
        ("recul_voirie", "Recul sur voie", rules.recul_voirie_m, "m", "recul_voirie"),
        ("recul_limites", "Recul limites séparatives", rules.recul_limites_sep_m, "m", "recul_limites"),
        ("pleine_terre", _pt_lib, rules.pleine_terre_pct, "%", "pleine_terre"),
        ("stationnement", "Stationnement", rules.stat_logement, "", "stationnement"),
    ):
        txt, etat = _fmt_valeur(val, unite)
        # CHASSE-DONNEES-FIX-1 (Lot 6, D-50) — quand le recul limites sépar. porte une FORMULE
        # (H/2…), on la montre AVEC le plancher : « H/2, minimum 3 m » plutôt que le seul « 3 m ».
        if cle == "recul_limites" and getattr(rules, "recul_limites_formule", None):
            formule = str(rules.recul_limites_formule)
            txt = formule if etat != "chiffre" else f"{formule} (plancher {txt})"
            etat = "formule"
        # CHIRURGICAL-FIX-1 (LOT H pt9) — en zone où l'HABITAT est interdit, l'absence de norme PAR
        # LOGEMENT ne veut pas dire « stationnement non réglementé » : il n'y a pas de logement, et le
        # règlement fixe des normes pour les AUTRES destinations (commerces, activités…). On le dit.
        if cle == "stationnement" and etat == "absent" and getattr(rules, "habitat", None) == "interdit":
            txt = ("sans objet pour le logement — habitat interdit dans la zone "
                   "(voir le règlement pour les autres destinations)")
            etat = "texte"
        # CHIRURGICAL-FIX-1 (LOT J pt3a) — barème de stationnement à PLUSIEURS paliers (type de logement,
        # taille de l'opération) : LABUSE n'en sert pas tout le détail. On ne montre donc PAS un nombre
        # partiel (« 1 place / logement »), qui est le seul palier de base : la ligne RENVOIE à l'article.
        # La capacité, elle, lit toujours le ratio de base via places_par_logement() — donnée inchangée.
        if cle == "stationnement" and etat in ("texte", "chiffre") and ";" in (rules.stat_logement or ""):
            _art = _article_court(src.get("stationnement"))
            txt = ("barème selon le type de logement et la taille de l'opération"
                   + (f" — voir l'article {_art}" if _art else " — voir le règlement de la zone"))
            etat = "texte"
        # CHIRURGICAL-FIX-1 (LOT J pt3c) — UNE seule phrase de sol : « X % de surface perméable, dont au
        # moins Y % en pleine terre » (l'enveloppe perméable ET son noyau de pleine terre), au lieu de
        # deux lignes séparées qui laissaient croire à deux obligations indépendantes.
        _perm = getattr(rules, "permeabilite_pct", None)
        if cle == "pleine_terre" and etat == "chiffre" and isinstance(_perm, (int, float)):
            _permtxt, _ = _fmt_valeur(_perm, "%")
            # LOT K 3b — « X % de LA PARCELLE … et Y % de LA PARCELLE … » (pas « dont », qui se lit
            # « Y % de X % ») : les deux taux portent sur la parcelle, pas l'un sur l'autre.
            txt = f"{_permtxt} de l'unité foncière en surface perméable et {txt} de l'unité foncière en pleine terre"
            libelle = "Surface perméable et pleine terre"
            etat = "texte"
        ref = src.get(skey)
        entry = {"cle": cle, "libelle": libelle, "valeur": txt, "etat": etat,
                 "reference": ref, "url": _url(ref), "exceptions": _exc(cle)}
        # OUTIL-PLU-FIX-10 (LOT 4) — barème de stationnement sur la fiche parcelle : on SERT les CONDITIONS
        # du tableau (logement social, part publique, lotissement individuel…), l'ARTICLE et la PAGE, avec
        # un lien profond — même quand la source d'article n'est pas portée par `sources` (barème par m² de
        # SDP : Saint-Pierre Ud6 p.93). Source UNIQUE = le même `BaremeStationnement` que l'Étude applique.
        if cle == "stationnement":
            try:
                from .faisabilite.zonage import _insee as _insee_de
                from .implantation.regles import charger as _charger_bareme
                insee = _insee_de(rules.bassin)
                _b = _charger_bareme(insee, rules.code).stationnement
                conds = []
                # OUTIL-PLU-FIX-11 (LOT 3) — les lignes TYPÉES du tableau (logement social, locatif aidé,
                # hébergement, étudiant…) sont des CONDITIONS à part entière, pas seulement le ratio de base.
                # L'audit les citait explicitement (SL « logements sociaux → 1 place/logt », SP « 1 place
                # pour les logements locatifs sociaux ») ; on les restitue depuis le barème servi.
                for lg in (getattr(_b, "lignes", None) or ()):
                    dest = getattr(lg, "destination", None)
                    if dest not in ("social", "locatif_aide", "senior", "etudiant", "hebergement"):
                        continue
                    lib = (getattr(lg, "libelle", None) or dest).strip()
                    p = getattr(lg, "places", None)
                    # logement (locatif) social : ratio CANONIQUE « N place / logement » (on retire le
                    # parenthétique redondant « (1/logt) ») pour une ligne lisible et vérifiable.
                    if dest in ("social", "locatif_aide") and p is not None:
                        base = re.sub(r"\s*\([^)]*\)\s*$", "", lib).strip()
                        n = int(p) if float(p).is_integer() else p
                        if re.search(r"\bmax(?:imum)?\b", lib, re.I):
                            plafond = "une place" if n == 1 else f"{n} places"
                            conds.append({"texte": f"{base} : {plafond} au maximum par logement"})
                        else:
                            conds.append({"texte": f"{base} : {n} place / logement"})
                    else:
                        conds.append({"texte": lib})
                if insee == "97403" and _b.visiteurs and _b.visiteurs_social:
                    # U12.2 p. 27 : le lot est une unité de tranche uniquement pour les autres logements.
                    for libelle, ligne, lots in (
                        ("Logement locatif aidé", _b.visiteurs_social, False),
                        ("Autres logements", _b.visiteurs, True),
                    ):
                        tranche = f"{ligne.par_logements} logements"
                        if lots:
                            tranche += f" ou {ligne.par_logements} lots"
                        conds.append({"texte": f"{libelle} : {ligne.places:g} place visiteur par tranche de {tranche}"})
                conds += [{"texte": c} for c in (getattr(_b, "conditions", None) or ())]
                _vus: set[str] = set()                # dédoublonne (ex. 2 lignes « hébergement » identiques)
                entry["conditions"] = [c for c in conds if not (c["texte"] in _vus or _vus.add(c["texte"]))]
                if not ref and getattr(_b, "article", None):
                    ref = f"Art. {_b.article}" + (f" · p.{_b.page_pdf}" if _b.page_pdf is not None else "")
                    entry["reference"] = ref
                    entry["url"] = _url(ref)              # lien profond (#page) via la même logique d'offset
            except Exception:  # noqa: BLE001 — enrichissement d'affichage, jamais bloquant
                entry.setdefault("conditions", [])
        out.append(entry)
    return out


def resolve_reglement(commune: str | None, zone_code: str | None,
                      idurba: str | None = None) -> dict | None:
    """Référence règlement d'UNE zone. None si code de zone vide."""
    if not zone_code:
        return None
    if not _zonage.est_outillee(commune):
        # Commune non outillée : repli propre (pas de deep link fiable).
        return {
            "zone": zone_code,
            "calibree": False,
            "document": None,
            "url": _GPU_CONSULT,
            "idurba": idurba,
            "articles": [],
            "annuaire": {"insee": (idurba or "")[:5] or None, "zone": zone_code},   # M51 — O13 deep-link
            "note": "Règlement PLU non outillé pour cette commune — consultez le "
                    "Géoportail de l'Urbanisme (recherche par commune)."
                    + (f" Réf. document : {idurba}." if idurba else ""),
        }

    src = _zonage.reglement_source(commune, zone_code) or {}
    base_url = src.get("url")
    offset = int(src.get("offset") or 0)      # regles portent page_pdf (page PDF réelle) → 0
    rules = _zonage.resolve_zone(zone_code, commune)

    # PLU-FIX-1 (D1) — zone dont SEULE la hauteur n'est pas résolue pour la parcelle (table graphique par
    # secteur) : non calibrée pour la capacité, mais ses valeurs lues au règlement (emprise, reculs…) restent
    # servies à la fiche, la hauteur y étant « à vérifier au règlement » — jamais un chiffre générique.
    h_a_verifier = bool(rules and getattr(rules, "hauteur_a_verifier", False)
                        and (rules.sources or {}).get("zone") != "estimation générique")
    lisible = bool(rules and (rules.calibree or h_a_verifier))
    _fourchette_h = _hauteur_fourchette(commune, zone_code) if h_a_verifier else None
    articles = []
    if lisible and rules.sources:
        from .api.export_commun import purger_marqueurs_internes
        for regle, reference in rules.sources.items():
            pi = _page_imprimee(reference)
            url_page = (f"{base_url}#page={pi + offset}" if base_url and pi else base_url)
            # EXPORTS-1 lot 6 : les marqueurs de curation interne des YAML (« (page corrigée) »,
            # « (doctrine a) »…) ne sortent pas dans un document client.
            articles.append({"regle": regle, "reference": purger_marqueurs_internes(reference),
                             "page_imprimee": pi, "url": url_page})
        articles.sort(key=lambda a: (a["page_imprimee"] is None, a["page_imprimee"] or 0))

    # Lien « primaire » = première page citée (sinon document nu).
    deep = articles[0]["url"] if articles else base_url
    calibree = bool(rules and rules.calibree and articles)
    # RETOURS-11F3 F4 — le TABLEAU des règles de la zone AVEC leurs VALEURS (hauteur, emprise, reculs,
    # pleine terre, stationnement), pas seulement des références d'articles. Servi quand la zone est
    # calibrée (valeurs lues du YAML PLU, jamais inventées).
    regles_valeurs = (_regles_valeurs(rules, base_url, offset, commune=commune, zone=zone_code)
                      if lisible else [])
    return {
        "zone": zone_code,
        "calibree": calibree,
        "document": src.get("document"),
        "url": deep,
        "url_document": base_url,
        "approbation": src.get("approbation"),
        "edition": src.get("edition"),
        "idurba": idurba,
        "articles": articles,
        "regles_valeurs": regles_valeurs,   # F4 — les valeurs chiffrées de la zone
        # M51 — lien contextuel vers l'annuaire PLU (O13) : le verbatim de la zone servie.
        "annuaire": {"insee": (idurba or "")[:5] or None, "zone": zone_code},
        # M57-P1 (Q3) : le repli est LÉGITIME (calibration par TYPE de zone ; A/N n'ont pas
        # d'articles indexés dans le corpus M51). Condition INCHANGÉE ; seul le libellé est
        # reformulé — il ne doit pas laisser croire à un manque de couverture de la commune.
        "hauteur_a_verifier": h_a_verifier,
        "note": ((f"Hauteur réglementaire fixée secteur par secteur au document graphique : "
                  f"{_fourchette_h[0]} ({_fourchette_h[1]}) ; capacité non calculée."
                  if _fourchette_h else
                  "Hauteur réglementaire non déterminée pour la parcelle — hauteur à vérifier au "
                  "règlement ; capacité non calculée.")
                 if h_a_verifier else
                 src.get("note_locale") if calibree else
                 "Le règlement des zones agricoles et naturelles n'est pas indexé article "
                 "par article dans LABUSE. Consultez le document complet."),
    }


def reglement_block(zones: list[dict], commune: str | None) -> dict | None:
    """Bloc fiche : une référence règlement par zone distincte de la parcelle.

    `zones` : lignes {zone, libelle, idurba} (croisement plu_gpu_zone). Dédoublonne
    par code de zone. None si aucune zone."""
    if not zones:
        return None
    seen: dict[str, dict] = {}
    for z in zones:
        code = z.get("libelle") or z.get("zone")
        if not code or code in seen:
            continue
        ref = resolve_reglement(commune, code, z.get("idurba"))
        if ref:
            # COUCHES-1 lot 3 (item 12 / B4) — propager la PART de surface (aire intersection / aire
            # parcelle) à la fiche : elle sert l'affichage « à cheval » (plusieurs zones + leur surface
            # respective). `zones` est trié part DESC → le premier code vu porte sa part réelle.
            if z.get("part") is not None:
                ref["part"] = z.get("part")
            seen[code] = ref
    if not seen:
        return None
    return {
        "zones": list(seen.values()),
        "disclaimer": "Le règlement PLU fait foi ; les valeurs affichées sont une "
                      "aide à la lecture, non un certificat d'urbanisme.",
    }
