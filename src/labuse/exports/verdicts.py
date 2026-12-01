"""EXPORTS-2 lot 1.4 — LE VERDICT DE SECTION : une fonction par section, DÉTERMINISTE, phrases
à trous remplies par les ids lus. AUCUN appel IA, aucune prose générée — le même jeu de Valeur
donne toujours la même phrase. Chaque fonction rend `(texte, ton, petit)` (ton : ''|'warn'|
'neutral') ou None quand la section n'a rien de concluant (le bloc omet alors le verdict).

Les verdicts des sections sont ajoutés ici au fil des lots documents (2, 5). Le lot 1 pose le
mécanisme et le verrouille par l'exemple du zonage.
"""
from __future__ import annotations

import re

from ..registre.valeur import Valeur

Verdict = tuple[str, str, str]      # (texte_html, ton, petit_html)

#: familles de zone non constructibles (drapeau warn) — la boussole « jamais un faux constructible ».
_NON_CONSTRUCTIBLE = {"A": "agricole", "N": "naturelle"}
_CONSTRUCTIBLE = {"U": "urbaine, constructible", "AU": "à urbaniser (ouverture sous conditions)"}


def _val(valeurs: dict[str, Valeur], cid: str):
    v = valeurs.get(cid)
    return v.valeur if v is not None else None


def zone_libelle(valeurs: dict[str, Valeur]) -> str | None:
    """RECETTE-8 W15 — LE libellé de zone servi à TOUS les documents : « Zone Um (famille U) », le
    CODE réel (secteur) + sa famille, jamais un « Zone U » tronqué (E3). Point unique : le Dossier
    (verdict de zonage) ET l'Apporteur lisent ce même libellé — une donnée, une réponse. None si la
    zone n'est pas déterminée. Le code exact vient de `reglement_plu_bloc.zone`, la famille de
    `zone_plu_famille` (repli : la famille seule si le code n'est pas lisible)."""
    fam = _val(valeurs, "zone_plu_famille")
    if not fam:
        return None
    fam = str(fam).upper()
    reg = _val(valeurs, "reglement_plu_bloc")
    code = (reg.get("zone") if isinstance(reg, dict) else None) or fam
    return f"Zone {code}" + (f" (famille {fam})" if str(code).strip().upper() != fam else "")


def verdict_zonage(valeurs: dict[str, Valeur]) -> Verdict | None:
    """Section 2 — la famille de la zone DOMINANTE (zone_servie) conclut : constructible ou non,
    cause dite. Rien à dire si la zone n'est pas déterminée (le bloc omet le verdict)."""
    fam = _val(valeurs, "zone_plu_famille")
    if not fam:
        return None
    fam = str(fam).upper()
    # RECETTE-7 (E3) / RECETTE-8 (W15) — le CODE DE ZONE réel (ex. « Um ») pour coller aux articles
    # cités (« Art. Um.9 »), via le libellé PARTAGÉ avec l'Apporteur (une donnée, une réponse).
    lib = zone_libelle(valeurs) or f"Zone {fam}"
    if fam in _NON_CONSTRUCTIBLE:
        # EXPORTS-FIX-1 C8 — verdict COHÉRENT avec la liste des destinations : la zone A/N liste des
        # destinations « sous conditions » (logement d'exploitant, etc.). On ne dit donc plus un
        # « potentiel nul » sec qui contredit le tableau ; on dit la restriction réelle.
        return (f"{lib} — {_NON_CONSTRUCTIBLE[fam]}, <strong>non constructible pour un projet "
                f"d'habitat courant</strong>. Seules les destinations liées à la vocation "
                f"{_NON_CONSTRUCTIBLE[fam]} sont admises, et sous conditions (voir la liste "
                f"des destinations ci-dessous).", "warn", "")
    if fam in _CONSTRUCTIBLE:
        # CHIRURGICAL-FIX-1 (LOT F, C-iii) — le §2 ne proclame plus « constructible » quand le §3 conclut
        # que CETTE parcelle n'est pas retenue (habitat interdit en UE, terrain exigu, PPR rouge… = une
        # `cause` servie par le bloc potentiel). On nomme la FAMILLE de zone et on renvoie au §3, sans
        # affirmer une constructibilité que la parcelle n'a pas (même boussole « jamais un faux
        # constructible » que le §3). La SATURATION (zone constructible, SDP consommée → `cause` absente)
        # garde « constructible » : la zone l'est, seul le résiduel manque.
        pot = _val(valeurs, "potentiel_verdict")
        if isinstance(pot, dict) and pot.get("cause"):
            famille = "urbaine" if fam == "U" else "à urbaniser (ouverture sous conditions)"
            return (f"{lib} — zone {famille}, mais <strong>cette parcelle n'est pas retenue comme "
                    f"constructible</strong> (voir le potentiel, section 3). Le document opposable du "
                    f"Géoportail de l'urbanisme fait foi.", "warn", "")
        return (f"{lib} — {_CONSTRUCTIBLE[fam]}. Le document opposable du Géoportail de "
                f"l'urbanisme fait foi ; les valeurs de règle ci-dessous sont une aide à la lecture.",
                "", "")
    return None


def verdict_potentiel(valeurs: dict[str, Valeur]) -> Verdict | None:
    """Section 3 — conclut sur le potentiel à partir du bloc potentiel (moteur). Boussole :
    jamais un faux constructible ; une cause de non-constructibilité prime sur la saturation."""
    p = _val(valeurs, "potentiel_verdict")
    if not isinstance(p, dict):
        return None
    cause, libelle = p.get("cause"), p.get("libelle")
    sdp, pct, niveau = p.get("sdp_residuelle_m2"), p.get("pct_consomme"), p.get("niveau")
    if cause:
        # la cause de non-constructibilité PRIME sur toute sous-densité mesurée (jamais un faux
        # constructible) — on n'imprime pas le libellé brut du modèle qui dirait « fort potentiel ».
        # CHASSE-FIX-2 (D04) — on NOMME la vraie raison : le libellé du bloc potentiel la porte déjà
        # (terrain exigu/PPR rouge/ER/EBC/zone fermée…). L'ancien « nul par la règle de zonage »
        # MENTAIT pour un terrain_exigu GÉOMÉTRIQUE (jamais un zonage). Repli générique si absent.
        # CI-1 (arbitrage faux-constructible) — EXCEPTION pour le ZONAGE PUR (A/N) : là, le `libelle`
        # du bloc potentiel reste le POTENTIEL du modèle (« fort potentiel sous-densité ») — le servir
        # trahirait justement un faux constructible. Pour cette cause, on sert TOUJOURS le message de
        # zonage, jamais le libelle. Les autres causes (géométriques/réglementaires) gardent le leur.
        cause_base = cause.partition(":")[0]
        fam = _val(valeurs, "zone_plu_famille")
        famU = str(fam).upper() if fam else None
        # EXPORTS-FIX-3 LOT 2 — ORDRE DES MOTIFS (« un seul verdict, partout ») : une zone non
        # constructible (famille A/N) PRIME sur toute cause géométrique servie (terrain_exigu,
        # reculs…). Sur 97408000BI0351 (2,8 ha de zone N), le run servi porte cause=terrain_exigu →
        # l'ancien code imprimait « terrain trop étroit » ici (ECARTS A2/B2). Désormais le §3 dit la
        # même raison que la fiche (potentiel_batir) et le §2 (verdict_zonage) : « zone naturelle ».
        if famU in ("A", "N"):
            nat = {"A": "agricole", "N": "naturelle"}[famU]
            return (f"Terrain non constructible — zone {nat} (zone {fam}) : le potentiel de "
                    f"construction est nul par la règle de zonage.", "warn", "")
        _be = p.get("bande_etroite") if isinstance(p, dict) else None
        if _be is not None and cause_base != "zone_non_constructible":
            # EXPORTS-FIX-4 (E5) — on dit CE QU'EST la parcelle : une bande étroite (voirie ou délaissé).
            _m = re.search(r"largeur\s+(\d+(?:[.,]\d+)?)\s*m", _be)
            _larg = f" de {_m.group(1).replace('.', ',')} m de large" if _m else ""
            return (f"Non constructible en l'état — bande étroite{_larg}, voirie ou délaissé probable : "
                    "pas de projet de construction possible sur cette seule parcelle.", "warn", "")
        if libelle and cause_base != "zone_non_constructible":
            # EXPORTS-FIX-4 (§4) — « Non retenue » est le vocabulaire du classement, pas un verdict client.
            lib = re.sub(r"^Non retenue\s*[—–-]\s*", "", str(libelle)).strip()
            lib = lib[:1].upper() + lib[1:] if lib else lib
            return (f"Non constructible en l'état — {lib}" if lib else str(libelle), "warn", "")
        z = f" (zone {fam})" if fam else ""
        return (f"Terrain non constructible{z} : le potentiel de construction est nul par la règle "
                f"de zonage.", "warn", "")
    cap = p.get("capacite")
    if isinstance(cap, dict) and cap.get("a_verifier") and cap.get("lecture"):
        # EXPORTS-FIX-5 LOT 2 — réserve d'ouverture AU : MÊME texte que le Bilan et le Comparatif (garde
        # partagée). Il dit le plancher (hypothèse) ET la condition — jamais un « constructible » sec.
        return (str(cap["lecture"]), "warn", "")
    if niveau == "nul" or (sdp is not None and float(sdp) <= 0):
        # COHERENCE-FIX-1 (lot B) — même règle d'affichage que la fiche : > 300 → « > 300 % ».
        from ..faisabilite.residuel import fmt_pct_consomme
        pct_aff = fmt_pct_consomme(pct)
        pct_txt = f" ({pct_aff} %)" if pct_aff and pct_aff != "0" else ""
        return (f"Parcelle bâtie et saturée : la surface de plancher autorisée est déjà "
                f"consommée{pct_txt}. La valeur est dans la réhabilitation du bâti ou dans sa "
                f"reconstruction.", "warn", "")
    nue = bool(p.get("parcelle_nue")) if isinstance(p, dict) else False
    sar0 = p.get("surface_a_retenir") if isinstance(p, dict) else None
    if libelle and nue and isinstance(sar0, dict) and sar0.get("phrase"):
        # EXPORTS-FIX-4 (F4/E9 + §4 « forte sous-densité ») — terrain NU : pas de « sous-densité » ni de
        # « bâti conservé » ; UN seul plancher, la surface à retenir (même règle que Comparatif/Étude).
        return (f"Potentiel de construction : terrain nu constructible. {sar0['phrase']}", "", "")
    if libelle:
        # EXPORTS-FIX-1 B1 — la « SDP restante » de la page de garde (sdp_residuelle_m2) est aussi
        # dite au §10, MÊME valeur, avec ce qu'elle mesure : une surface de PLANCHER résiduelle
        # (droits à bâtir non consommés), distincte de la « surface de plancher créée (table rase) ».
        extra = ""
        if sdp is not None and float(sdp) > 0:
            from .registre_fmt import fmt_m2
            n = fmt_m2(float(sdp))
            # DOCS-COHERENCE-1 (B8) — ne pas RÉPÉTER « surface de plancher constructible restante
            # (bâti conservé) » quand le libellé du potentiel le dit déjà : on n'ajoute que la mesure.
            if "constructible restante" in (libelle or "").lower():
                extra = f" ≈ {n}"
            else:
                extra = f" — surface de plancher constructible restante (bâti conservé) ≈ {n}"
            # EXPORTS-FIX-3 LOT 3 (#6) — la SDP est une surface de plancher ESTIMÉE : elle ne compte
            # ni le stationnement ni la pleine terre (qui réduisent le bâtissable net). On le DIT.
            extra += " (surface de plancher estimée, hors stationnement et pleine terre)"
        # CAPACITE-1 (LOT C) — la RÈGLE UNIQUE « surface à retenir » (même fonction que l'Étude) clôt
        # le §3 : elle dit laquelle des deux grandeurs retenir et pourquoi. Jamais deux documents avec
        # deux surfaces à retenir différentes (garde-fou). Portée par le verdict `p` (producteur
        # db-aware `robinet_fiche._c_potentiel`), sans nouvelle donnée de registre. Absente si non calculée.
        sar = p.get("surface_a_retenir") if isinstance(p, dict) else None
        sar_txt = f" {sar['phrase']}" if isinstance(sar, dict) and sar.get("phrase") else ""
        return (f"Potentiel de construction : {libelle}{extra}.{sar_txt}", "", "")
    return None


def verdict_reseaux(valeurs: dict[str, Valeur]) -> Verdict | None:
    """Section 6 — la viabilisation (faisceau d'indices). Confirmée/probable → bonne nouvelle."""
    v = _val(valeurs, "viabilisation_verdict")
    if not isinstance(v, dict) or not v.get("libelle"):
        return None
    # RECETTE-7 (E5) — plus de phrase qui s'affirme et se dément (« viabilisation confirmée —
    # aucun tracé n'est relevé »). On sépare le CONSTAT (le verdict), ce qui n'est PAS constaté
    # (le tracé/capacité exacts) et l'ACTION (DT-DICT).
    confirmee = v.get("band") in ("confirmee", "probable")
    ton = "" if confirmee else "neutral"
    suite = ("le tracé et la capacité exacts des réseaux ne sont pas relevés à cette échelle : à "
             "confirmer auprès des gestionnaires par une DT-DICT" if confirmee else
             "aucun raccordement n'est établi par les indices : réseaux à vérifier auprès des "
             "gestionnaires par une DT-DICT")
    # EXPORTS-FIX-1 A8 / BIS point 11 — la viabilisation est un FAISCEAU d'indices (un score, étiqueté
    # « estimé ») : le mot suit l'étiquette → « probable », jamais « confirmée » (un score ne confirme
    # rien). On retire aussi le langage interne « par les faits ».
    lib = (str(v['libelle']).replace(" confirmée par les faits", " probable")
           .replace(" confirmée", " probable"))
    return (f"{lib} — {suite}.", ton, "")


def rendu_verdict(v: Verdict | None) -> str:
    """Le fragment HTML d'un verdict, ou '' si la section n'a rien à conclure."""
    if v is None:
        return ""
    from .rendu import verdict as _box
    texte, ton, petit = v
    return _box(texte, ton, petit)
