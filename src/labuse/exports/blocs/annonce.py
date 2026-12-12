"""ANNONCE-5 — bloc « Analyse d'annonce », REFONTE selon la maquette validée. Deux variantes, MIROIR
EXACT de l'outil « Analyser une annonce » : aucun recalcul ici, de la mise en forme. Le builder appelle
les POINTS UNIQUES (`pige.api.rapport_parcelle` / `rapport_lien`) et passe des dicts purs ; l'écran lit
les MÊMES → le PDF et l'outil ne divergent jamais.

 · variante PARCELLE (adresse), 2 pages : en-tête (adresse · IDU · zone · surface · nature) ; deux cartes
   (ortho + cadastre/zonage/aléas) ; 6 tuiles ; « Estimation du prix » (€/m², fourchette, fiabilité,
   source) + « Valeur indicative du bien » (surface × €/m², fourchette, repère terrain nu) ; tableau des
   8 ventes les plus proches. Page 2 : « Le foncier » (règles de la zone face aux mesures de la parcelle)
   + phrase de classement ; « Risques et contraintes » ; « Le marché » (médianes + graphique 5 ans) ;
   « Ce qu'il reste à vérifier ».
 · variante LIEN (commune), 1 page : « Ce que dit l'annonce » (+ extrait si en base) ; « Prix face au
   marché » (lecture bâti + lecture foncière CHIFFRÉE) ; « La commune » (marché + PLU + aléas + permis) ;
   encart « rapport complet ».

Règle « jamais un champ vide imprimé » : une valeur absente ne s'imprime pas (ni « — » ni case vide) ;
une LIGNE sans valeur disparaît. Formats français ; aucun code brut ; aucun texte coupé."""
from __future__ import annotations

import math

from ..registre_fmt import groupe
from ..rendu import esc, esc_noms


# ── formats FR (miroir de frontend/src/lib/format.ts) ────────────────────────────────────────────
def _int(n) -> str | None:
    return groupe(round(n)) if isinstance(n, (int, float)) else None


def _m2(m2) -> str | None:
    if not isinstance(m2, (int, float)):
        return None
    return f"{groupe(m2 / 10_000, 2)} ha" if m2 >= 10_000 else f"{groupe(round(m2))} m²"


def _eur(n) -> str | None:
    return f"{groupe(round(n))} €" if isinstance(n, (int, float)) else None


def _eur_m2(n) -> str | None:
    return f"{groupe(round(n))} €/m²" if isinstance(n, (int, float)) else None


def _pct_signe(n) -> str | None:
    if not isinstance(n, (int, float)):
        return None
    s = f"{n:.1f}".replace(".", ",").rstrip("0").rstrip(",")
    return (f"+{s} %" if n > 0 else f"{s} %")


def _periode(p) -> str | None:
    if p is None or p == [] or p == "":
        return None
    if isinstance(p, (list, tuple)):
        if not p:
            return None
        a, b = p[0], p[-1]
        return str(a) if a == b else f"{a}–{b}"
    return str(p)


def _fiab_niveau(est: dict) -> tuple[str, str]:
    """(mot affiché, classe de chip). CHASSE-4-FIX (C4-001) — le MOT vient du backend (`fiabilite_mot`,
    la MÊME source que l'écran) : le PDF l'affiche tel quel, plus de retraduction qui pourrait diverger.
    Repli de compatibilité sur l'ancien mapping si le champ manque. Chip menthe (« s ») pour « Élevée »."""
    mot = est.get("fiabilite_mot")
    if not mot:
        mot = "Limitée" if est.get("commune_fallback") else \
            {"fiable": "Élevée", "limitee": "Limitée"}.get(est.get("fiabilite"), "Moyenne")
    return (mot, "s" if mot == "Élevée" else "p")


def _de(pl: str) -> str:
    """« de maisons » / « de terrain nu » mais « d'appartements » (élision) — CHASSE-4-FIX (C4-003)."""
    return ("d'" if (pl[:1].lower() in "aeiouyàâäéèêëîïôöùûü") else "de ") + pl


def _rayon_txt(rayon_m) -> str:
    """CHASSE-4-FIX (C4-005) — « à moins de 1 km » / « à moins de 500 m » depuis le rayon réel ; à défaut
    « à proximité » (aucun rayon connu)."""
    if isinstance(rayon_m, (int, float)) and rayon_m > 0:
        if rayon_m >= 1000:
            return "à moins de " + ("%g" % (rayon_m / 1000)).replace(".", ",") + " km"
        return f"à moins de {int(rayon_m)} m"
    return "à proximité"


def _idu_court(idu) -> str | None:
    """Forme courte d'un IDU (section + numéro) : « 97413000CX0800 » → « CX0800 ». None si vide."""
    if not isinstance(idu, str) or not idu:
        return None
    return idu[8:] if len(idu) >= 14 else idu


def _chip(classe: str, libelle: str) -> str:
    cls = {"s": "chip s", "p": "chip p"}.get(classe, "chip")
    return f'<span class="{cls}">{esc(libelle)}</span>'


def _kv(pairs: list[tuple[str, str | None]], *, titre: str | None = None) -> str:
    """Table clé/valeur : chaque ligne dont la valeur est None DISPARAÎT. `pairs` = [(clé, valeur_html)]."""
    rows = "".join(f'<tr><td class="k">{esc(k)}</td><td class="v">{v}</td></tr>'
                   for k, v in pairs if v is not None and v != "")
    if not rows:
        return ""
    head = f'<div class="kicker">{esc(titre)}</div>' if titre else ""
    return f'{head}<table class="akv">{rows}</table>'


# ═══════════════════════════════════════ EN-TÊTE COMMUN ══════════════════════════════════════════
def entete(titre_html: str, sous_html: str, ref_droite: str, *, sous_bar: str | None = None) -> str:
    """Bandeau haut (LABUSE · Analyse d'annonce … n° · date) + titre + sous-titre, façon maquette."""
    # RECETTE-4 — bandeau PDF renommé « Estimer un bien ».
    # EXPORTS-DA-FIX-1 (décision 3) — l'en-tête COMMUN du gabarit (plus la barre « abar » propre) ;
    # la référence du document passe sur la ligne d'identité, sous le titre.
    from ..rendu import entete_marque
    return (entete_marque("Estimer un bien" + ((" · " + sous_bar) if sous_bar else ""))
            + f'<h1 class="atitre">{esc_noms(titre_html)}</h1>'
            + (f'<p class="asub">{sous_html}</p>' if sous_html else "")
            + f'<p class="idu">{esc(ref_droite)}</p>')


# ═══════════════════════════════════════ VARIANTE PARCELLE ═══════════════════════════════════════
def rendu_parcelle(rapport: dict, *, plan_ortho_html: str = "", plan_zonage_html: str = "") -> str:
    r = rapport or {}
    est = r.get("estimation") or {}
    # ── sous-titre : IDU · Zone · Surface · Nature ──
    sous_bits = [b for b in (
        r.get("idu"),
        f"Zone {r['zone']}" if r.get("zone") else None,
        _m2(r.get("surface_m2")),
        r.get("nature_label"),
    ) if b]
    sous = " · ".join(esc(x) for x in sous_bits)
    # ANNONCE-5-FIX — titre sans adresse : « Parcelle CX0800 · Saint-Leu » (jamais la commune seule).
    if r.get("adresse"):
        titre = r["adresse"]
    else:
        ic = _idu_court(r.get("idu"))
        titre = (f"Parcelle {ic} · {r['commune']}" if r.get("commune") and ic
                 else (r.get("commune") or ic or "Parcelle"))
    ref_d = r.get("_ref_droite") or ""
    corps = entete(titre, sous, ref_d)
    corps += _estimation(est)
    if r.get("lot"):
        corps += '<p><b>Lot estimé (déclaré)</b> · ' + esc(r["lot"]) + '</p>'
    if r.get("surface_documentee"):
        provenance = r.get("source_surface") or "Source à confirmer"
        corps += (f'<p><b>Surface saisie · {esc(_m2(r["surface_documentee"]))}</b> · '
                  f'{esc(provenance)}</p>')
    if est.get("comparaison_vente"):
        corps += '<p>' + esc(est["comparaison_vente"]) + '</p>'
    corps += f'<div class="amaps">{plan_ortho_html}{plan_zonage_html}</div>'
    corps += _tuiles(r, est)
    if est.get("lecture_surfaces"):
        corps += '<p class="anote">' + esc(est["lecture_surfaces"]) + '</p>'
    if est.get("explication"):
        corps += "<h3>Comment ce prix est calculé</h3>"
        corps += "".join(f'<p class="anote">{esc(phrase)}</p>' for phrase in est["explication"])
    # ── tableau des comparables ──
    corps += _ventes_ecran(est) if "ventes_ecran" in est else _comparables(est)
    corps += _prix_demandes(est.get("radar"))
    # ── page 2 ──
    corps += '<div class="apage2">'
    corps += _foncier(r)
    risques = r.get("risques") or []
    corps += _risques([x for x in risques if not x.get("autre")])
    corps += _risques([x for x in risques if x.get("autre")], autres=True)
    corps += _marche(r.get("marche") or {}, titre_lieu=r.get("commune"))
    corps += _a_verifier(r.get("a_verifier") or [])
    corps += "</div>"
    if est.get("miroir") is not None:
        corps += _miroirs(est["miroir"])
    if r.get("constat"):
        corps += "<h2>Déclaration sur le bien étudié</h2><p>" + esc(r["constat"]) + "</p>"
    return corps


def _miroirs(m: dict) -> str:
    top = m.get("top") or []
    html = ['<div class="miroir-ventes"><h2>Les ventes qui ressemblent au bien</h2>']
    html.append(f'<p>{len(top)} ventes présentées sur {esc(m.get("actives"))} après exclusions.</p>')
    if m.get("debut"):
        html.append(f'<p>Terrains à bâtir identifiés dans DVF, même commune, à moins de 3 km · '
                    f'{esc(m["debut"])} au {esc(m["fin"])}. {esc(m["proches"])} profils proches '
                    f'(même quartier INSEE et zonage actuel, surface de 80 à 125 %, pente à 3° près). '
                    f'{esc(m["incomplets"])} profils incomplets.</p>')
    for v in top:
        html.append(f'<p><b>{esc(v["idu"])} · {esc(_eur(v["prix"]))} signés</b> · {esc(v["jour"])} '
                    f'· acte {esc(v["mid"])} · {esc(v["score"])}/100. '
                    f'Écart principal documenté · {esc(v.get("difference") or "aucun écart chiffrable")}.</p>')
    if top:
        html.append('<table><thead><tr><th>Critère</th><th>Bien étudié</th>')
        for v in top:
            html.append(f'<th>{esc(v["idu"][-6:])}</th>')
        html.append('</tr></thead><tbody>')
        absents = []
        for i,c in enumerate(top[0]["criteres"]):
            if c["sujet"] is None and all(v["criteres"][i]["vente"] is None for v in top):
                absents.append(f'{esc(c["nom"])} ({esc(c["poids"])} pts)')
                continue
            def valeur(v):
                if v is None:
                    return "Inconnu"
                return esc(f"{v:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",") if isinstance(v,(int,float)) else v)
            html.append(f'<tr><td>{esc(c["nom"])} · {esc(c["poids"])} pts</td><td>{valeur(c["sujet"])}</td>')
            for v in top:
                html.append(f'<td>{valeur(v["criteres"][i]["vente"])}</td>')
            html.append('</tr>')
        html.append('</tbody></table><p>Le score décrit la ressemblance. Un critère inconnu apporte zéro point. '
                    'Le détail des points figure dans l’outil.</p>')
        if absents:
            html.append('<p>Inconnus pour tous les biens · ' + ', '.join(absents) + '.</p>')
    if m.get("debut"):
        html.append('<p>Géométrie cadastrale, PLU et relief actuels. Replat mesuré à une pente ≤ 12°. '
                    'Portail, droits de passage, viabilisation et division à documenter.</p>')
    controles = m.get("implantations") or []
    if controles:
        html.append('<h3>Implantation et accès côté voie</h3><table><thead><tr><th>Mesure actuelle</th>'
                    '<th>Bien étudié</th>')
        html.extend(f'<th>{esc(v["idu"][-6:])}</th>' for v in top)
        html.append('</tr></thead><tbody>')
        absents = []
        for cle, nom in (("tenant", "Enveloppe d’un seul tenant (m²)"),
                         ("replat", "Replat dans l’enveloppe (m²)"), ("distance", "Distance du replat au bord (m)"),
                         ("passage_3m", "Passage géométrique de 3 m"), ("passage_5m", "Passage géométrique de 5 m")):
            if all(p.get(cle) is None for p in controles):
                absents.append(nom)
                continue
            html.append(f'<tr><td>{nom}</td>')
            for profil in controles:
                valeur = profil.get(cle)
                lib = "Inconnu" if valeur is None else ("Possible" if valeur is True else
                      "Non trouvé" if valeur is False else str(valeur).replace(".", ","))
                html.append(f'<td>{esc(lib)}</td>')
            html.append('</tr>')
        html.append('</tbody></table>')
        if absents:
            html.append('<p>Inconnus pour tous les biens · ' + ', '.join(absents) + '.</p>')
        html.append('<p>Le passage teste la largeur du contour entre le bord côté voie et le replat. '
                    'Une visite et les titres renseignent l’accès réel.</p>')
    if m.get("prix_scenario") is not None:
        html.append(f'<p>Simulation par surface, distance et date · {esc(_eur(m["prix_scenario"]))}. '
                    'Précision à valider. Actes utilisés · '
                    + esc(", ".join(m["references_scenario"])) + '.</p>')
    html.append('</div>')
    return "".join(html)


def _tuiles(r: dict, est: dict) -> str:
    # RECETTE-4 — la tuile « Classement LABUSE » est remplacée par « Dernière vente » (date + prix DVF de
    # la parcelle, sinon « aucune depuis 2014 »), même source que l'écran.
    dv = r.get("derniere_vente") or {}
    if dv.get("date"):
        d = str(dv["date"])
        mmaaaa = f"{d[5:7]}/{d[0:4]}" if len(d) >= 7 and d[4] == "-" else d
        val = dv.get("valeur")
        derniere_vente = f"{mmaaaa} · {_int(val)} €" if isinstance(val, (int, float)) else mmaaaa
    else:
        derniere_vente = "aucune depuis 2014"
    nombre = (r.get("pieges_risques") or {}).get("n")
    expo = r.get("exposition")
    tuiles = [
        (_m2(r.get("surface_m2")), "Surface"),
        (esc(r["zone"]) if r.get("zone") else None, "Zone PLU"),
        (_sdp_tuile(r), "SDP restante"),
        (esc(derniere_vente), "Dernière vente"),
        (str(nombre) if nombre is not None else "Non renseigné", "Pièges et risques"),
        (esc(expo) if expo else None, "Exposition"),
    ]
    cells = "".join(f'<div class="tile"><div class="v">{v}</div><div class="l">{esc(l)}</div></div>'
                    for v, l in tuiles if v)
    return f'<div class="atiles">{cells}</div>'


def _sdp_tuile(r: dict) -> str | None:
    for row in ((r.get("foncier") or {}).get("parcelle") or []):
        if row.get("cle", "").startswith("SDP restante"):
            return esc(row.get("valeur"))
    return None


def _estimation(est: dict) -> str:
    median = est.get("median")
    terrain = est.get("type_comparateur") == "terrain_nu"
    if not isinstance(median, (int, float)):
        motif = est.get("note") or "Estimation indisponible — échantillon de ventes insuffisant."
        return ('<h2>Estimation du prix</h2>'
                f'<p class="anote">{esc(motif)}</p>')
    niv, chip_cls = _fiab_niveau(est)
    q1, q3 = est.get("q1"), est.get("q3")
    fourch = (f"de {_int(q1)} à {_int(q3)} €/m²" if isinstance(q1, (int, float)) and isinstance(q3, (int, float))
              else None)
    # source : N ventes · rayon/secteur · période
    src_bits = []
    n = est.get("n")
    if isinstance(n, (int, float)):
        src_bits.append(f"{_int(n)} vente" + ("s" if n != 1 else ""))
    if terrain:
        if est.get("perimetre"):
            # EXPORTS-FIX-3 LOT 3 (#6) — le comparateur de terrain de l'Analyse agrège les ventes du
            # VOISINAGE (secteur élargi), PAS la seule section cadastrale de la fiche : deux notions
            # avaient la même étiquette « secteur cadastral » (Analyse 392 €/34 ventes vs fiche 354 €/
            # 3 ventes sur HT0538). On nomme ici le vrai périmètre de l'Analyse, distinct de la fiche.
            src_bits.append("secteur élargi (voisinage)" if est["perimetre"] == "secteur" else "commune")
    else:
        if isinstance(est.get("radius_m"), (int, float)):
            src_bits.append(f"rayon {_int(est['radius_m'])} m")
        elif est.get("commune_fallback"):
            src_bits.append("commune")
    per = _periode(est.get("periode"))
    if per:
        src_bits.append(per)
    source = " · ".join(src_bits)
    # note : comparateur + PRÉCISION MESURÉE du segment (ESTIMATION-BANC-1).
    prec = est.get("precision_pct")
    prec_txt = (f" Précision mesurée sur les ventes 2025 : ±{_int(prec)} %." if isinstance(prec, (int, float)) else "")
    if terrain:
        note = "Terrain nu — comparé aux ventes de terrain nu du secteur (repère €/m² de terrain)." + prec_txt
        # OUTILS-P0-2 (P2) — hors gamme / non constructible : pas de total, la raison est dite (écran == PDF).
        sans_total = est.get("terrain_sans_total_raison")
        if sans_total:
            note += " " + sans_total
    elif est.get("nature") == "copropriete":   # CHASSE-4-FIX (C4-003)
        pl = est.get("type_label_pluriel") or "appartements"
        note = (f"Copropriété — comparée aux ventes d'<b>{esc(pl)}</b> de la commune (repère €/m²). "
                "Le lot exact (étage, surface) n'est pas connu du modèle." + prec_txt)
    else:
        pl = est.get("type_label_pluriel") or "biens bâtis anciens"
        # CHIRURGICAL-FIX-1 (E8) — ce chiffre est l'ESTIMATION du prix de CE bien (ESTIMER-3, pondérée par
        # la ressemblance), NOMMÉE comme telle : jamais « le prix du secteur » (qui, lui, est servi
        # ci-dessous par la fiche). On le dit explicitement pour qu'un lecteur ne confonde pas les deux.
        note = (f"{(est.get('type_bien') or 'Bâti').capitalize()} <b>estimation du prix de ce bien</b> "
                f"d'après les ventes de <b>{esc(pl)}</b> semblables (méthode LABUSE pondérée par la "
                "ressemblance) ; ce n'est pas le prix médian du secteur. État et prestations du bien non "
                "connus du modèle." + prec_txt)
    if not terrain and est.get("methode_prix") == "secteur":
        note = "Médiane des prix au mètre carré des logements retenus dans le secteur." + prec_txt
    if est.get("methode_prix") == "maison-quartier-2025-v1":
        prec_txt = f" Erreur médiane sur 684 maisons du premier semestre 2026 · {_int(prec)} %."
        note = "Modèle du prix total de la maison avec correction de quartier. État intérieur et vue à confirmer." + prec_txt
    # FIX-P-1 (P-04) — le prix au m² d'Estimer est une ESTIMATION pondérée (comparables de précision),
    # JAMAIS une médiane : il porte son propre libellé « Prix estimé au m² ». La « médiane » de marché
    # reste exclusivement le module unique marche_dvf_commune (bloc « La commune », « Prix médian … »).
    # CHIRURGICAL-FIX-1 (E8) — le PRIX DE SECTEUR affiché est celui de la FICHE (prix_ancien), pour que
    # les deux documents (fiche/Dossier et Estimer) ne montrent jamais deux « prix de secteur » différents.
    sect = est.get("secteur_fiche") if isinstance(est.get("secteur_fiche"), dict) else None
    sect_html = ""
    if sect and isinstance(sect.get("median"), (int, float)):
        _bits = []
        if isinstance(sect.get("n"), (int, float)):
            _bits.append(f"{_int(sect['n'])} vente" + ("s" if sect["n"] != 1 else ""))
        if isinstance(sect.get("radius_m"), (int, float)):
            _bits.append(f"rayon {_int(sect['radius_m'])} m")
        _per = _periode(sect.get("periode"))
        if _per:
            _bits.append(_per)
        _src = (" · ".join(_bits))
        # CORRECTION-3 LOT 1 (n° 12) — les deux prix côte à côte NOMMENT leur méthode : l'estimation
        # retient les comparables RESSEMBLANTS (surface, terrain) ; la médiane de secteur prend TOUTES les
        # ventes du rayon. Si les périodes diffèrent, la phrase le dit au lieu de laisser deviner.
        _per_est = _periode(est.get("periode")) if est.get("periode") else None
        _diff = (f" Périodes différentes : {esc(_per_est)} pour l'estimation, {esc(_per)} pour le secteur."
                 if (_per_est and _per and _per_est != _per) else "")
        sect_html = (f'<div class="estsecteur"><span class="muted">Prix médian du secteur · {esc(sect.get("type_prix") or "bien")} : </span>'
                     f'<b>{_int(sect["median"])} €/m²</b>'
                     + (f' <span class="muted">{esc(_src)}</span>' if _src else "") + "</div>"
                     + (f'<div class="estsecteur muted">Référence de marché de la fiche parcelle.{_diff}</div>'))
    if est.get("total_masque") and not terrain:
        note = ("Surface habitable à confirmer pour obtenir une valeur totale et ses deux fourchettes. "
                "Sans elle, la fourchette serait trop large pour un montant fiable.")
    gauche = ('<div class="estkicker">Prix estimé au m² — ce bien</div>'
              + f'<div class="estbig">{_int(median)} €/m²'
              + (f' <span class="estrange">{esc(fourch)}</span>' if fourch else "") + "</div>"
              + f'<div class="estmeta">{_chip(chip_cls, "Fiabilité " + niv)}'
              + (f' <span class="muted">{esc(source)}</span>' if source else "") + "</div>"
              + sect_html
              + f'<p class="anote">{note}</p>')
    valeur = _valeur_indicative(est)
    droite = valeur + ("" if terrain else _lecture_fonciere_box(est))
    prix_unitaire = f'<div class="estleft">{gauche}</div>'
    montant = f'<div class="estright">{droite}</div>' if droite else ""
    colonnes = montant + prix_unitaire if valeur else prix_unitaire + montant
    return f'<h2>Estimation du prix</h2><div class="estgrid">{colonnes}</div>'


def _valeur_indicative(est: dict) -> str:
    """ESTIMER-2 — ORDRE DE GRANDEUR (jamais un calcul exact). Bâti : SURFACE (bâtie de la dernière vente
    DVF, sinon emprise au sol × ratio médian de la commune — jamais l'emprise brute) × €/m² habitable.
    Le LIBELLÉ de la surface servie et la NOTE viennent du back (`valeur_indicative.ligne`/`note`) → écran
    == PDF, mot pour mot. Montants arrondis au millier."""
    vi = est.get("valeur_indicative") or {}
    terrain = est.get("type_comparateur") == "terrain_nu"
    surf = vi.get("surface_m2")
    val = vi.get("valeur_eur")
    if not (isinstance(surf, (int, float)) and isinstance(val, (int, float))):
        return ""
    rows = []
    if terrain:
        titre = "Ordre de grandeur du terrain"
        ligne = f"Terrain {_m2(surf)} × {_eur_m2(vi.get('eur_m2'))}"
    else:
        titre = "Ordre de grandeur du bien"
        base = vi.get("ligne") or f"Surface ({_m2(surf)})"   # ESTIMER-2 — dit QUELLE surface a servi
        ligne = f"{base} × {_eur_m2(vi.get('eur_m2'))}"
    titre = est.get("libelle_valeur") or titre

    vb, vh = vi.get("valeur_basse"), vi.get("valeur_haute")
    if est.get("fourchettes"):
        for bande in est["fourchettes"]:
            rows.append((bande["nom"], f"{_int(bande['basse'])} – {_int(bande['haute'])} €"))
    elif isinstance(vb, (int, float)) and isinstance(vh, (int, float)):
        rows.append(("Fourchette", f"{_int(vb)} – {_int(vh)} €"))
    frais = est.get("honoraires")
    if frais is not None:
        def montant(n):
            return f"{n:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",") + " €"
        rows.extend([("Honoraires à la charge du vendeur", montant(frais)),
                     ("Net vendeur estimé", montant(val - frais))])
    body = "".join(f'<tr><td class="k">{esc(k)}</td><td class="v">{v}</td></tr>' for k, v in rows)
    note_txt = vi.get("note")
    note = (f'<p class="anote">{esc(note_txt)}</p>' if (note_txt and not terrain) else "")
    return (f'<div class="vibox"><div class="kicker">{esc(titre)}</div>'
            f'<div class="estbig">{_eur(val)}</div><p class="formule">{esc(ligne)}</p>'
            f'<table class="akv vikv">{body}</table>{note}</div>')


def _lecture_fonciere_box(est: dict) -> str:
    """Lecture FONCIÈRE d'une parcelle bâtie (à côté de la lecture bâti, comme la variante lien) : surface
    × repère terrain nu = valeur foncière + la part qu'elle représente de l'ordre de grandeur bâti."""
    lf = est.get("lecture_fonciere") or {}
    val = lf.get("valeur_eur")
    if not isinstance(val, (int, float)):
        return ""
    sub = (f"{_m2(lf.get('surface_m2'))} × {_eur_m2(lf.get('eur_m2'))} de terrain nu"
           + (f" · {lf.get('perimetre')}" if lf.get("perimetre") else ""))
    pct = lf.get("pct_du_bati")
    # DOCS-1 (décision Vic) — quand la valeur du terrain nu DÉPASSE l'ordre de grandeur du bâti
    # (pct > 100 %), on l'EXPLIQUE en une phrase (sinon un « 140 % » nu intrigue sans éclairer).
    if isinstance(pct, (int, float)) and pct > 100:
        concl = (f'<p class="anote">La valeur du terrain nu dépasse l\'ordre de grandeur du bâti '
                 f'({_int(pct)} %) : sur cette parcelle, le foncier porte l\'essentiel de la valeur — '
                 'le bâti existant pèse peu (ancien, à rénover ou destiné à être démoli).</p>')
    elif isinstance(pct, (int, float)):
        concl = f'<p class="anote">soit {_int(pct)} % de l\'ordre de grandeur bâti.</p>'
    else:
        concl = ""
    return (f'<div class="lcard"><div class="kicker">Lecture foncière · valeur du terrain</div>'
            f'<div class="estbig pos">{esc(_eur(val))}</div>'
            f'<div class="lcsub">{esc(sub)}</div>{concl}</div>')


#: EXPORTS-FIX-3 LOT 3 (#7) — le titre dit « les 8 ventes les plus proches » : on borne donc la table
#: aux 8 PLUS PROCHES (tri par distance croissante, inconnus en dernier) — avant, le titre annonçait 8
#: mais la table en affichait jusqu'à 12.
_MAX_COMPARABLES = 8


def _ventes_ecran(est: dict) -> str:
    """Même ordre stable que la liste interactive, y compris les distances inconnues."""
    uniques = {}
    for vente in est["ventes_ecran"]:
        uniques.setdefault(vente["id"], vente)
    ventes = sorted(uniques.values(), key=lambda v: v["distance_m"] if v.get("distance_m") is not None else math.inf)
    visibles = ventes if est.get("toutes_ventes") else ventes[:8]
    ecartees = [v for v in ventes[len(visibles):] if v.get("ecartee")]
    if not visibles:
        return ""
    def tableau(lignes):
        rows = []
        for v in lignes:
            surface = _m2(v.get("surface_m2")) or "—"
            if est.get("type_bien") == "maison" and v.get("terrain_m2"):
                surface += " / " + _m2(v["terrain_m2"]) + " de terrain"
            vals = (v["id"], v.get("date") or "—", surface, _eur(v.get("prix_eur")) or "—",
                    f"{_int(v['distance_m'])} m" if v.get("distance_m") is not None else "—",
                    "Écartée" if v.get("ecartee") else "Retenue")
            rows.append("<tr>" + "".join(f"<td>{esc(x)}</td>" for x in vals) + "</tr>")
        return ('<table class="acomp"><thead><tr><th>Acte</th><th>Date</th><th>Surface</th>'
                '<th>Prix signé</th><th>Distance</th><th>Choix</th></tr></thead>' + "".join(rows) + "</table>")
    html = "<h2>Les ventes retenues</h2>" + tableau(visibles)
    if ecartees:
        html += "<h3>Autres ventes écartées</h3>" + tableau(ecartees)
    return html


def _prix_demandes(radar) -> str:
    biens = (radar or {}).get("biens") or []
    if not biens:
        return ("<h2>Prix demandés</h2><p>Aucune annonce comparable relevée dans le Radar.</p>"
                if radar is not None else "")
    rows = []
    for b in biens:
        infos = [b.get("type"), f"{b['pieces']} p." if b.get("pieces") is not None else None,
                 _m2(b.get("terrain_m2") if b.get("type") == "Terrain" else b.get("surface_m2")),
                 b.get("commune"), _eur(b.get("prix_affiche_eur"))]
        if b.get("distance_m") is not None:
            m = b["distance_m"]
            infos.append(f"{m / 1000:.1f} km".replace(".", ",") if m >= 1000 else f"{m} m")
        if b.get("observation"):
            infos.append("Relevé le " + str(b["observation"]))
        rows.append('<p class="anote">' + " · ".join(esc(x) for x in infos if x) + "</p>")
    return "<h2>Prix demandés</h2>" + "".join(rows)


def _comparables(est: dict) -> str:
    comps = est.get("comparables") or []
    if not comps:
        return ""
    # CHIRURGICAL-FIX-1 (LOT J pt3e) — les comparables sont classés par RESSEMBLANCE (le poids d'Estimer :
    # type, surface, période…), PAS par distance. On ne les re-trie donc pas par distance (sinon une vente
    # plus proche mais moins ressemblante passait devant) : on garde l'ordre de ressemblance servi, et le
    # titre le dit. La colonne « Distance » reste, informative, mais n'est pas la clé de tri.
    comps = list(comps)[:_MAX_COMPARABLES]
    head = ('<tr><th>Date</th><th>Type</th><th class="r">Surface</th><th class="r">Prix</th>'
            '<th class="r">€/m²</th><th class="r">Distance</th></tr>')
    rows = ""
    for c in comps:
        rows += ('<tr>'
                 f'<td>{esc(c.get("date") or "")}</td>'
                 f'<td>{esc(c.get("type") or "")}</td>'
                 f'<td class="r">{esc(_m2(c.get("surface_m2")) or "")}</td>'
                 f'<td class="r">{esc(_eur(c.get("prix_eur")) or "")}</td>'
                 f'<td class="r">{esc(_int(c.get("prix_m2")) or "")}</td>'
                 f'<td class="r">{esc((_int(c.get("distance_m")) + " m") if isinstance(c.get("distance_m"), (int, float)) else "")}</td>'
                 '</tr>')
    terrain = est.get("type_comparateur") == "terrain_nu"
    n_total = est.get("n_total") or len(comps)
    autres = max(0, int(n_total) - len(comps))
    pl = "terrain nu" if terrain else (est.get("type_label_pluriel") or "biens")
    per = _periode(est.get("comparables_periode") if terrain else est.get("periode"))
    # CHASSE-4-FIX (C4-005) — le périmètre des comparables est DIT, avec le rayon réel (« à moins de
    # 1 km »), pour qu'il ne soit plus confondu avec le « secteur cadastral » du repère €/m² de l'estimation.
    rayon_m = est.get("comparables_radius_m") if terrain else est.get("radius_m")
    peri = _rayon_txt(rayon_m)
    foot = ""
    if autres > 0:
        foot = (f"{_int(autres)} autre" + ("s" if autres > 1 else "") + " vente"
                + ("s" if autres > 1 else "") + " " + _de(esc(pl)) + f" {esc(peri)}. ")
    foot += f"Source : DVF, ventes {_de(esc(pl))}" + (f", {esc(per)}" if per else "") + "."
    # CHIRURGICAL-FIX-1 (LOT I 3d / LOT J pt3e) — ces 8 ventes sont les plus RESSEMBLANTES (par le poids
    # d'Estimer), pas l'échantillon du prix médian de tête (calculé, lui, sur l'ensemble du secteur) : on
    # le dit, pour ne pas laisser croire que la médiane affichée se lit sur ce tableau.
    if terrain or est.get("methode_prix") == "maison-quartier-2025-v1":
        # terrain (repère de secteur) ou modèle maison (voisines de la correction de quartier).
        foot += " Le tableau présente une sélection des actes du calcul."
        titre = "Ventes de terrain nu du secteur" if terrain else "Ventes de logements retenues"
    else:
        # ESTIMATEUR-FIX-1 — ventes semblables (méthode de main) : libellé de main inchangé.
        foot += (" Ces 8 ventes sont les plus ressemblantes (classées par ressemblance, pas par distance) ; "
                 "le prix médian indiqué plus haut est calculé sur tout le secteur, pas sur ce seul tableau.")
        titre = "Les 8 ventes les plus ressemblantes retenues"
    return (f'<h2>{titre}</h2>'
            f'<table class="acomp">{head}{rows}</table>'
            f'<p class="anote">{foot}</p>')


def _foncier(r: dict) -> str:
    f = r.get("foncier") or {}
    regles = f.get("regles") or []
    parcelle = f.get("parcelle") or []
    if not regles and not parcelle:
        return ""
    zone, commune = f.get("zone"), f.get("commune")
    t_reg = "Règles de la zone" + (f" {zone}" if zone else "") + (f" · PLU de {commune}" if commune else "")
    gauche = _kv([(x["cle"], esc(x["valeur"])) for x in regles], titre=t_reg)
    droite = _kv([(x["cle"], esc(x["valeur"])) for x in parcelle], titre="Sur cette parcelle")
    # DOCS-1 (décision Vic) — la phrase de classement est servie « Classement <bande> · <signal> :
    # <motif> » ; « Classement D » et « 0 · Non retenue » sont des mots de cuisine interne (le classement
    # d'opportunité LABUSE n'a pas sa place dans un document d'ESTIMATION). On garde le MOTIF factuel
    # (la contrainte réelle, après le premier « : ») et on retire le préfixe de classement interne.
    phrase = (r.get("classement") or {}).get("phrase")
    if phrase and str(phrase).strip().startswith("Classement"):
        tail = str(phrase).split(" : ", 1)
        phrase = tail[1] if len(tail) == 2 and tail[1] else ""
    note = f'<p class="anote">{esc(phrase)}</p>' if phrase else ""
    return ('<h2>Le foncier</h2>'
            f'<div class="fongrid"><div>{gauche}</div><div>{droite}</div></div>{note}')


def _risques(rows: list[dict], autres: bool = False) -> str:
    """ANNONCE-5-FIX — une ligne PAR ALÉA (sans doublon DEAL/PPR) : aléa · niveau · zone PPR + part ·
    implication."""
    if not rows:
        return ""
    head = (f'<tr><th>{"Contrainte" if autres else "Aléa"}</th><th>Niveau</th><th>Zone PPR · part</th>'
            '<th>Ce que ça implique</th></tr>')
    body = ""
    for x in rows:
        body += ('<tr>'
                 f'<td>{esc(x.get("alea") or "")}</td>'
                 f'<td>{esc(x.get("niveau") or "")}</td>'
                 f'<td>{esc(x.get("zone_part") or "")}</td>'
                 f'<td>{esc_noms(x.get("implique") or "")}</td>'
                 '</tr>')
    return (f'<h2>{"À savoir aussi" if autres else "Aléas naturels"}</h2>'
            f'<table class="arisq">{head}{body}</table>')


def _marche(m: dict, *, titre_lieu: str | None = None) -> str:
    if not m:
        return ""
    # POST-DEPLOY-1 — variante PARCELLE : le repère foncier de CETTE parcelle est le terrain nu DU
    # SECTEUR (« Lecture foncière · valeur du terrain », = écran + Dossier). On ne surcharge plus « Le
    # marché » d'une médiane terrain COMMUNALE (notion plus large, absente de l'écran parcelle) qui
    # affichait deux prix de terrain pour une seule parcelle — c'était la divergence docs_coherence
    # « prix terrain ». La médiane terrain communale reste dans la variante LIEN (`_la_commune`), où
    # l'écran la montre. Les médianes BÂTIES (maison/appartement) restent : contexte marché, sans collision.
    lignes = [
        ("Ventes de maisons, 12 mois", _int(m.get("ventes_maison_12m"))),
        ("Prix médian maison", _eur_m2(m.get("median_maison_eur_m2"))),
        ("Prix médian appartement", _eur_m2(m.get("median_appartement_eur_m2"))),
        ("Évolution maisons sur 12 mois", _pct_signe(m.get("evolution_maison_12m_pct"))),
    ]
    gauche = _kv(lignes)
    droite = _bar_chart(m.get("serie_maison_5a") or [])
    if not gauche and not droite:
        return ""
    titre = "Le marché" + (f" · {titre_lieu}" if titre_lieu else "")
    return (f'<h2>{esc(titre)}</h2>'
            f'<div class="mkgrid"><div>{gauche}</div><div>{droite}</div></div>')


def _bar_chart(serie: list[dict]) -> str:
    """Graphique 5 ans (médiane maison) en TABLE (hauteurs en mm) — fiable sous WeasyPrint, contrairement
    à un flex en pourcentage. Dernière barre en menthe foncée. Omis si moins de 2 points."""
    pts = [(s.get("annee"), s.get("median")) for s in serie if isinstance(s.get("median"), (int, float))]
    if len(pts) < 2:
        return ""
    vmax = max(v for _, v in pts)
    vmin = min(v for _, v in pts)
    span = max(1, vmax - vmin)
    vals = "".join(f'<td class="bv">{esc(_int(v))}</td>' for _, v in pts)
    bars = ""
    for i, (an, v) in enumerate(pts):
        h = 6 + round((v - vmin) / span * 20)   # 6 → 26 mm (lisible même valeurs proches)
        last = " last" if i == len(pts) - 1 else ""
        bars += f'<td><div class="bb{last}" style="height:{h}mm"></div></td>'
    years = "".join(f'<td class="bl">{esc(str(an))}</td>' for an, _ in pts)
    return (f'<div class="chart"><div class="kicker">Prix médian maison, €/m²</div>'
            f'<table class="barchart"><tr class="rvals">{vals}</tr>'
            f'<tr class="rbars">{bars}</tr><tr class="ryears">{years}</tr></table></div>')


def _a_verifier(points: list[str]) -> str:
    pts = [p for p in points if p][:3]
    if not pts:
        return ""
    items = "".join(f"<li>{esc(p)}</li>" for p in pts)
    return f'<h2>Ce qu\'il reste à vérifier</h2><ul class="averif">{items}</ul>'


# ═══════════════════════════════════════ VARIANTE LIEN ═══════════════════════════════════════════
_NP = "non précisé dans l'annonce"


def rendu_lien(rapport: dict, *, plan_commune_html: str = "", releve_html: str = "") -> str:
    r = rapport or {}
    a = r.get("annonce") or {}
    typ = a.get("type")
    pieces = a.get("pieces")
    commune = a.get("commune")
    titre = (typ[0].upper() + typ[1:]) if typ else "Annonce"
    if isinstance(pieces, int) and typ in ("maison", "appartement"):
        titre += f" {pieces} pièces"
    if commune:
        titre += f" · {commune}"
    corps = entete(titre, releve_html, r.get("_ref_droite") or "")
    # ── ligne 1 : ce que dit l'annonce (gauche) + carte commune (droite) ──
    corps += (f'<div class="liengrid"><div>{_ce_que_dit(a)}</div>'
              f'<div class="lienmap">{plan_commune_html}</div></div>')
    # ── prix face au marché : deux lectures ──
    corps += _prix_face_marche(r.get("lectures") or {}, a)
    # ── la commune ──
    corps += _la_commune(r.get("commune") or {}, commune)
    # ── encart ──
    corps += _encart()
    return corps


def _ce_que_dit(a: dict) -> str:
    typ = a.get("type")
    prix = a.get("prix")
    prix_m2 = a.get("prix_m2")
    suff = f" · {_eur_m2(prix_m2)}" if isinstance(prix_m2, (int, float)) else ""
    rows = [
        ("Prix demandé", _eur(prix) or _NP),
        ("Type", esc(typ[0].upper() + typ[1:]) if typ else _NP),
    ]
    st, sh, pieces = a.get("surface_terrain"), a.get("surface_hab"), a.get("pieces")
    if typ == "terrain":
        rows.append(("Surface du terrain", (f"{_m2(st)}{suff}") if isinstance(st, (int, float)) else _NP))
    elif typ in ("maison", "appartement"):
        rows.append(("Surface habitable", (f"{_m2(sh)}{suff}") if isinstance(sh, (int, float)) else _NP))
        rows.append(("Pièces", esc(str(pieces)) if isinstance(pieces, int) else _NP))
        if typ == "maison":
            rows.append(("Terrain", _m2(st) if isinstance(st, (int, float)) else _NP))
    else:
        if isinstance(sh, (int, float)):
            rows.append(("Surface habitable", f"{_m2(sh)}{suff}"))
        if isinstance(st, (int, float)):
            rows.append(("Terrain", _m2(st)))
    vendeur = a.get("vendeur")
    if vendeur:
        rows.append(("Vendeur", esc(vendeur)))
    body = "".join(f'<tr><td class="k">{esc(k)}</td><td class="v">{v}</td></tr>' for k, v in rows)
    desc = a.get("description")
    extrait = ""
    if isinstance(desc, str) and desc.strip():
        court = desc.strip().replace("\n", " ")
        if len(court) > 150:
            court = court[:148].rstrip() + "…"
        extrait = (f'<p class="lienextr">« {esc(court)} » '
                   '<span class="muted">— extrait, texte complet sur l\'annonce</span></p>')
    lien = ""
    url = a.get("url")
    return (f'<div class="kicker">Ce que dit l\'annonce</div>'
            f'<table class="akv">{body}</table>{extrait}{lien}')


def _prix_face_marche(lectures: dict, a: dict) -> str:
    bati = lectures.get("bati") or {}
    fonc = lectures.get("fonciere") or {}
    cartes = ""
    if bati.get("calculable") and isinstance(bati.get("ecart_pct"), (int, float)):
        ec = bati["ecart_pct"]
        gros = (f"+{ec} %" if ec > 0 else f"{ec} %")
        ref = bati.get("referentiel_eur_m2")
        sub = (f"face aux {esc(bati.get('type_label_pluriel') or 'biens')} de la commune"
               + (f" : {_eur_m2(ref)}" if isinstance(ref, (int, float)) else ""))
        src = ""
        if isinstance(bati.get("n"), (int, float)):
            src = (f'<p class="anote">{_int(bati["n"])} ventes · {esc(bati.get("type_label_pluriel") or "")}'
                   + '</p>')
        cartes += ('<div class="lcard"><div class="kicker">Lecture bâti · au m² habitable</div>'
                   f'<div class="estbig neg">{esc(gros)}</div><div class="lcsub">{sub}</div>{src}</div>')
    if isinstance(fonc.get("valeur_eur"), (int, float)):
        tm, te = fonc.get("terrain_m2"), fonc.get("terrain_eur_m2")
        sub = (f"{_m2(tm)} × {_eur_m2(te)} de terrain nu" if isinstance(tm, (int, float))
               and isinstance(te, (int, float)) else "")
        concl = fonc.get("conclusion")
        cartes += ('<div class="lcard"><div class="kicker">Repère communal · surface de terrain déclarée</div>'
                   f'<div class="estbig">{esc(_eur(fonc["valeur_eur"]))}</div>'
                   f'<div class="lcsub">{esc(sub)}</div>'
                   + (f'<p class="anote">{esc(concl)}</p>' if concl else "") + "</div>")
    if not cartes:
        return ('<h2>Prix face au marché</h2>'
                '<p class="anote">Comparaison au marché indisponible : le prix, la surface ou le repère '
                'communal manquent pour cette annonce.</p>')
    fiab = (f'<div class="estmeta">{_chip("p", "Fiabilité Limitée")} '
            '<span class="muted">repère communal, sans adresse précise · les deux lectures sont '
            'indicatives</span></div>')
    return (f'<h2>Prix face au marché</h2><div class="lgrid">{cartes}</div>{fiab}')


def _la_commune(c: dict, commune: str | None) -> str:
    if not c:
        return ""
    gauche = _kv([
        ("Ventes de maisons, 12 mois", _int(c.get("ventes_maison_12m"))),
        ("Prix médian maison", _eur_m2(c.get("median_maison_eur_m2"))),
        ("Terrain nu, médiane", _eur_m2(c.get("median_terrain_eur_m2"))),
        ("Évolution maisons sur 12 mois", _pct_signe(c.get("evolution_maison_12m_pct"))),
    ])
    aleas = c.get("aleas") or []
    droite = _kv([
        ("PLU", esc(c["plu_statut"]) if c.get("plu_statut") else None),
        ("Aléas principaux", esc(", ".join(aleas)) if aleas else None),
        ("Parc national", "partie du territoire en cœur de parc" if c.get("parc_national") else None),
        ("Permis déposés, 12 mois", _int(c.get("permis_12m"))),
    ])
    if not gauche and not droite:
        return ""
    titre = "La commune" + (f" · {commune}" if commune else "")
    return (f'<h2>{esc(titre)}</h2><div class="mkgrid"><div>{gauche}</div><div>{droite}</div></div>')


def _encart() -> str:
    return ('<div class="encart"><div class="encl">'
            '<div class="enct">Pour le rapport complet sur 2 pages</div>'
            '<div class="encd">Localisez la parcelle dans LABUSE : zonage, SDP restante, ventes '
            'comparables à moins d\'un kilomètre, risques, LiDAR.</div></div>'
            '<div class="encr">Estimer un bien → C\'est cette parcelle</div></div>')
