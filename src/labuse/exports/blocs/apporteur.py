"""Bloc « Apporteur » (document « Apporteur », gabarit maquette-apporteur-v3.html — version validée
Vic, RECETTE-3 T1). Un brief confidentiel : la parcelle en un coup d'œil (volontairement pauvre en
analyse) avec son PLAN DE SITUATION (parcelle + voisines du même propriétaire) et sa DERNIÈRE VENTE
datée, puis les questions à poser sur le terrain — en champs REMPLISSABLES (WeasyPrint pdf_forms=True).

RECETTE-3 (T1) : un SEUL bandeau (confidentiel + non-mandat fusionnés) ; plan de situation ; ligne
« À côté » (Blocs fonciers) ; « Dernière vente » datée+chiffrée, omise si inconnue (règle S8) ; le
questionnaire garde son fond, avec le CONTACT en première question, trois questions marquées
« l'essentiel », les photos envoyées par message en citant la référence, et une phrase courte sous
chaque section qui dit pourquoi on la pose. Questionnaire adaptatif (bâti / personne morale / usage
industriel proche). Émetteur = compte de l'utilisateur, non modifiable."""
from __future__ import annotations

import re

from ..lignes import a, val
from ..registre_fmt import fmt_eur, fmt_m2
from ..rendu import esc, ligne_kv, note, table_kv

# RECETTE-12 E1 — la spec FERMÉE (docs/audit-2026-09/EXPORTS/APPORTEUR-SPEC.md) : la page 1 ne porte
# QUE surface, zone, « sur place » (bâtiments + emprise), « ce qui gêne », accès, dernière vente,
# voisines, plan. RETIRÉS de RECETTE-2/11 (répétés au propriétaire ou devenus l'ancre du vendeur) :
# la CAPACITÉ CONSTRUCTIBLE (sdp/capacité), le PRIX DE SECTEUR, la HAUTEUR LiDAR (inutile à sa mission).
IDS = ("surface_parcelle_m2", "zone_plu_famille", "reglement_plu_bloc", "statut_plu",
       "emprise_batie_m2", "n_batiments", "cosia_detecte_m2", "type_proprietaire", "prix_achat_historique_eur",
       "distance_arret_m", "aleas_parcelle_liste", "contraintes_parcelle_liste",  # LOT H pt2
       "er_emplacement_reserve", "ebc_classe", "dpu_perimetre", "peb_zone")

# `appearance:auto` : les <input>/<textarea> deviennent des CHAMPS REMPLISSABLES avec
# render_pdf(forms=True) sur les builds WeasyPrint qui émettent les widgets AcroForm ; sinon ils
# s'impriment comme des lignes/champs à remplir à la main (le style border-bottom reste visible).
# EXPORTS-FIX-1 E1 — chaque champ porte un NOM UNIQUE (sinon taper dans un champ remplit tout,
# cocher coche tout). Un compteur par document (_Noms) génère q1, q2… et g1, g2… (groupes radio).


class _Noms:
    """Générateur de noms de champ uniques pour UN brief (remis à zéro par appel de `rendu`)."""
    def __init__(self) -> None:
        self.q = 0
        self.g = 0

    def champ(self) -> str:
        self.q += 1
        return f"q{self.q}"

    def groupe(self) -> str:
        self.g += 1
        return f"g{self.g}"


def _input(nm: _Noms) -> str:
    return (f'<input type="text" name="{nm.champ()}" style="appearance:auto;width:100%;'
            'box-sizing:border-box;border:none;border-bottom:1px solid #1C2320;height:14pt;font:inherit">')


def _area(nm: _Noms, *, hauteur: int = 28) -> str:
    # EXPORTS-FIX-1 E2 — la hauteur de la zone suit la question (une impression « en trois lignes »
    # ne tient pas dans 14 pt) : les zones ouvertes ont ≥ 28 pt, les longues 44 pt.
    return (f'<textarea name="{nm.champ()}" style="appearance:auto;width:100%;box-sizing:border-box;'
            f'border:1px solid #D8DED9;height:{hauteur}pt;font:inherit"></textarea>')

_MOIS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
         "septembre", "octobre", "novembre", "décembre"]

# RECETTE-5 (V20d) — le langage de plomberie GPU à retirer de la ligne « Zone » de l'apporteur.
# EXPORTS-REBRANCHEMENT-1 lot 4 — la phrase de fraîcheur du PLU a changé au lot 0 (« Document
# opposable — il fait foi à ce jour ») : l'abréviation de l'Apporteur suit (il garde le fait
# « PLU approuvé le … », la mention d'opposabilité reste aux autres documents).
_RE_GPU_PLOMBERIE = re.compile(r"\s*—?\s*Document (à jour du GPU|opposable).*$", re.IGNORECASE)


def _mois_an(iso) -> str:
    """« 2019-03-15 » → « mars 2019 ». Chaîne vide si non parsable (la date est alors omise)."""
    try:
        y, m = str(iso).split("T")[0].split("-")[:2]
        return f"{_MOIS[int(m)]} {y}"
    except Exception:  # noqa: BLE001
        return ""


def _q(nm: _Noms, label: str, hint: str = "", *, zone: bool = False, cle: str = "",
       hauteur: int = 28) -> str:
    badge = f'<span class="cle">{esc(cle)}</span>' if cle else ""
    petit = f' <small>{esc(hint)}</small>' if hint else ""
    champ = _area(nm, hauteur=hauteur) if zone else _input(nm)
    return f'<div class="q"><div class="l">{badge}{esc(label)}{petit}</div>{champ}</div>'


def _duo(nm: _Noms, label: str, *, cle: str = "", hint: str = "") -> str:
    """Une question à DEUX champs côte à côte (contact nom+coordonnées, prix attendu+refusé)."""
    badge = f'<span class="cle">{esc(cle)}</span>' if cle else ""
    petit = f' <small>{esc(hint)}</small>' if hint else ""
    return (f'<div class="q"><div class="l">{badge}{esc(label)}{petit}</div>'
            f'<div class="duo">{_input(nm)}{_input(nm)}</div></div>')


def _boxes(nm: _Noms, label: str, options: list[str]) -> str:
    # EXPORTS-FIX-1 E1/E2 — choix UNIQUE = groupe RADIO (même nom pour le groupe, valeur distincte par
    # option) : cocher une case n'en coche qu'une. Cases ≥ 4 mm, SUR la ligne des libellés.
    # EXPORTS-FIX-1-BIS point 10 — `display:inline-block` sur l'<input> : sans lui, WeasyPrint pose le
    # rond AU-DESSUS de son libellé et empile les options ; avec, on obtient « ◯ Non ◯ Oui ◯ Ne sait
    # pas » sur UNE ligne, le rond à côté de son libellé. Cases ≥ 4 mm.
    grp = nm.groupe()
    cases = "".join(
        f'<label style="margin-right:16pt;font-size:9pt;white-space:nowrap">'
        f'<input type="radio" name="{grp}" value="{esc(o)}" '
        f'style="appearance:auto;display:inline-block;width:4mm;height:4mm;vertical-align:middle"> {esc(o)}</label>'
        for o in options)
    return f'<div class="q boxes-q"><span class="l">{esc(label)}</span> <span class="boxes">{cases}</span></div>'


def _aide(texte: str) -> str:
    """La phrase courte SOUS un titre de section : pourquoi on pose ces questions."""
    return f'<p class="aide">{esc(texte)}</p>'


def _sur_place(valeurs) -> str:
    # RECETTE-12 E1 — « sur place » = nombre de bâtiments + emprise au sol SEULEMENT. La HAUTEUR
    # LiDAR (ajoutée à tort en RECETTE-11) est retirée : inutile à la mission de l'apporteur.
    bits = []
    _n = int(val(valeurs, 'n_batiments') or 0) if a(valeurs, "n_batiments") else 0
    _emp = val(valeurs, 'emprise_batie_m2') if a(valeurs, "emprise_batie_m2") else None
    if _n:
        bits.append(f"{_n} bâtiment{'s' if _n > 1 else ''}")   # EXPORTS-FIX-1 E7 — accord (« 1 bâtiment »)
    if _emp:
        bits.append(f"{fmt_m2(_emp)} au sol")
    # EXPORTS-FIX-5 LOT 5 — même état du bâti que le Dossier : aucun bâtiment BD TOPO mais une emprise vue
    # par détection aérienne (CoSIA) = « bâti détecté, à vérifier », jamais « 0 bâtiment · 0 m² au sol »
    # (Sainte-Rose AN0340 : 78 m² CoSIA). Un 0 n'est pas imprimé comme une mesure.
    _cos = val(valeurs, 'cosia_detecte_m2') if a(valeurs, "cosia_detecte_m2") else None
    if not bits and _cos:
        return f"bâti détecté, à vérifier — {fmt_m2(_cos)} repérés par détection aérienne (CoSIA)"
    return " · ".join(bits) or "terrain a priori nu"


# CHIRURGICAL-FIX-1 (LOT H pt2) — une alerte reprise dans un document porte la MÊME nature, la MÊME
# gravité et la MÊME part que sur la fiche (« scénario extreme, 85 % de la parcelle » sur BW2635 ;
# « vigilance forte, 34 % » en zone rouge ; « 100 % de la parcelle » pour la zone humide). On garde
# donc nature + gravité + part, en ne jetant QUE l'explication longue (phrase après « : » ou après
# « — » quand ce n'est pas une gravité/part).
_GRAVITE = ("niveau", "scénario", "scenario", "extreme", "extrême", "fort", "faible", "moyen",
            "vigilance", "prescription", "%")


def _desc_alerte(libelle: str) -> str:
    """Nature + gravité + part d'une alerte, sans son explication longue (fidèle à la fiche)."""
    s = (libelle or "").strip()
    # 1) explication introduite par « : » — jetée, SAUF si la part (N %) y figure (ex. zone humide :
    #    « … : La Grande Ferme (100 % de la parcelle) »), auquel cas on garde jusqu'à la part.
    if " : " in s:
        head, tail = s.split(" : ", 1)
        if re.search(r"\d+\s*%", head):
            s = head
        else:
            m = re.search(r"\([^)]*\d+\s*%[^)]*\)|\d+\s*%", tail)
            s = f"{head} : {tail[:m.end()]}" if m else head
    # 2) après « — » : on garde une gravité/part (courte, ou portant un mot de gravité / un %), on jette
    #    une explication longue (DPU, bruit…). Une gravité suivie d'une note (« ; … ») est coupée au « ; ».
    if " — " in s:
        head, tail = s.split(" — ", 1)
        tail = tail.rstrip(" .")
        if len(tail) <= 45 or any(k in tail.lower() for k in _GRAVITE):
            s = f"{head} — {tail.split(' ; ')[0].strip()}"
        else:
            s = head
    return s.strip()


def _contraintes(valeurs) -> str:
    """Une ligne « Ce qui gêne » : aléas + prescriptions (ER/EBC/DPU) + zone de bruit (PEB). Vide → ''."""
    bits: list[str] = []
    # CHIRURGICAL-FIX-1 (LOT H pt2) — MÊME liste que la fiche/Comparatif (toutes les alertes SOFT/HARD),
    # pas seulement les aléas : l'Apporteur n'omet plus la zone humide (AD0887) ni l'inondation extrême
    # (BW2635). Repli sur les seuls aléas si le champ complet manque (vieille réponse en cache).
    full = val(valeurs, "contraintes_parcelle_liste")
    liste = full or val(valeurs, "aleas_parcelle_liste") or []
    # RECETTE-11 D7 / CHIRURGICAL-FIX-1 pt2 — la description porte nature + GRAVITÉ + PART (via
    # `_desc_alerte`), pas seulement la nature : « Zone inondable TRI — scénario extreme (85 % de la
    # parcelle) », pas « Zone inondable TRI » ; « PPR zone rouge sur 34 % — vigilance forte ».
    natures = [(_desc_alerte(x.get("libelle") or "") or x.get("nature"))
               for x in liste if isinstance(x, dict) and (x.get("nature") or x.get("libelle"))]
    # EXPORTS-FIX-4 (A4) — libellés courts dits en clair (« Accès voirie », « Emprise linéaire » étaient
    # obscurs pour un apporteur).
    _clair = {"Accès voirie": "accès à la voie à vérifier (pas de voie au droit de la parcelle)",
              "Emprise linéaire": "bande étroite (voirie ou délaissé probable)"}
    natures = [_clair.get(n, n) for n in natures]
    bits += list(dict.fromkeys(n for n in natures if n))
    # CHIRURGICAL-FIX-1 (LOT H pt2) — ces prescriptions (DPU/ER/EBC/PEB) ne sont ajoutées QUE sur le
    # REPLI aléas : la liste complète les porte déjà (dpu, prescription_plu EBC, sup, peb…) — sinon doublon.
    if not full:
        if a(valeurs, "dpu_perimetre"):
            bits.append("préemption (DPU)")
        if a(valeurs, "er_emplacement_reserve"):
            bits.append("emplacement réservé")
        if a(valeurs, "ebc_classe"):
            bits.append("espace boisé classé")
        peb = val(valeurs, "peb_zone")
        if peb:
            bits.append(f"bruit d'aéroport (PEB {esc(str(peb))})" if not isinstance(peb, dict)
                        else f"bruit d'aéroport (PEB {esc(str(peb.get('zone') or peb.get('libelle') or ''))})")
    return " · ".join(b for b in bits if b)


def _a_cote(voisines: dict | None) -> str:
    """RECETTE-3 (T1) — « À côté » : parcelles voisines du même propriétaire (Blocs fonciers). '' si aucune."""
    v = voisines or {}
    n = v.get("n") or 0
    if not n:
        return ""
    # CHASSE-DOCS-FIX-1 (E-16) — jamais une liste de données coupée par « … » : au-delà de 4 voisines,
    # on renvoie vers l'outil Assemblage (liste complète) plutôt que de tronquer silencieusement.
    refs = ", ".join(m["ref"] for m in v.get("membres", [])[:4] if m.get("ref"))
    if n > 4:
        liste = " (voir Assemblage)"
    elif refs:
        liste = f" ({refs})"
    else:
        liste = ""
    txt = (f"{n} parcelle{'s' if n > 1 else ''} voisine{'s' if n > 1 else ''} au même propriétaire"
           + liste)
    tot = v.get("surface_totale_m2")
    if tot:
        txt += f" — {fmt_m2(tot)} de plus"
    return txt


def _coup_d_oeil(valeurs, ctx) -> str:
    lignes = []
    if a(valeurs, "surface_parcelle_m2"):
        lignes.append(ligne_kv("Surface", fmt_m2(val(valeurs, "surface_parcelle_m2")), ""))
    if a(valeurs, "zone_plu_famille"):
        plu = val(valeurs, "statut_plu")
        libelle = None
        if isinstance(plu, dict):
            # CHIRURGICAL-FIX-1 (LOT F, E7) — la date d'approbation est celle de la FICHE : le DOCUMENT
            # OPPOSABLE servi (`plu_fraicheur.horizon`, ex. 2023-08-11 pour 97422_PLU_20230811), et non
            # l'approbation d'ORIGINE Sudocuh (`approbation_opp`), qui précède une révision et affichait
            # une date périmée (08/12/2018) divergente de la fiche. Sudocuh ne reste qu'en repli ultime.
            horizon = plu.get("horizon")
            appro = plu.get("approbation_sudocuh")
            # EXPORTS-FIX-4 (A1/A5) — la date d'APPROBATION du PLU (Sudocuh), comme le Dossier ; la date
            # du Géoportail (`horizon`) n'est qu'une date d'enregistrement, dite comme telle en repli.
            if appro:
                y, m, d = (appro.split("T")[0].split("-") + ["", "", ""])[:3]
                libelle = f"PLU approuvé le {d}/{m}/{y}"
            elif horizon:
                y, m, d = (horizon.split("T")[0].split("-") + ["", "", ""])[:3]
                libelle = f"PLU enregistré au Géoportail de l'urbanisme le {d}/{m}/{y}"
            else:
                libelle = plu.get("libelle")
                if libelle:
                    # RECETTE-5 (V20d) — on RETIRE le langage de plomberie GPU (l'apporteur n'a que
                    # faire de la traçabilité) ; A7 — les dates ISO résiduelles passent en JJ/MM/AAAA.
                    libelle = _RE_GPU_PLOMBERIE.sub("", libelle).rstrip(" —·").strip()
                    libelle = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", r"\3/\2/\1", libelle)
        # RECETTE-8 W15 — le CODE de zone réel (« Zone Um (famille U) »), le MÊME libellé partagé
        # que le Dossier (verdicts.zone_libelle) : plus de « Zone U » tronqué ici pendant que le
        # Dossier dit « Zone Um » — une donnée, une réponse dans les deux documents.
        from ..verdicts import zone_libelle
        z = zone_libelle(valeurs) or f"Zone {val(valeurs, 'zone_plu_famille')}"
        # RECETTE-9 T4 — le libellé partagé commence par « Zone … » (juste pour les phrases du
        # Dossier : « Zone Um (famille U) — … »). Ici la CLÉ de la ligne est déjà « Zone » → on
        # retire le préfixe redondant, sinon « Zone : Zone Um (famille U) » (le doublon W15).
        z_valeur = re.sub(r"^Zone\s+", "", z)
        # EXPORTS-FIX-1 E7 — la ligne Zone nomme la FAMILLE en clair : « A (agricole) », « U5b
        # (urbaine) » ; plus de « (famille U) » technique. Le libellé PLU suit en complément.
        _fam = str(val(valeurs, "zone_plu_famille")).upper()
        _fam_desc = {"A": "agricole", "N": "naturelle", "U": "urbaine", "AU": "à urbaniser"}.get(_fam, "")
        _code = re.sub(r"\s*\(famille [^)]+\)", "", z_valeur).strip()
        z_aff = f"{_code} ({_fam_desc})" if _fam_desc else _code
        suite = (" — " + esc(libelle)) if libelle else ""
        lignes.append(ligne_kv("Zone", esc(z_aff) + suite, ""))
    lignes.append(ligne_kv("Sur place", esc(_sur_place(valeurs)), ""))
    # RECETTE-12 E1 — RETIRÉ « Ce qu'on peut y bâtir » (capacité constructible) : la spec du 05/09
    # l'exclut, l'apporteur la répéterait au propriétaire. RETIRÉ « Prix du secteur » : un prix dans
    # la main d'un apporteur devient l'ancre du vendeur (absent de la spec).
    # RECETTE-2 (S7) — contraintes en une ligne (jamais un vide : ligne omise si rien).
    contr = _contraintes(valeurs)
    if contr:
        lignes.append(ligne_kv("Ce qui gêne", contr, ""))
    # RECETTE-3 (T1) — DERNIÈRE VENTE datée + chiffrée (DVF). Règle S8 : si inconnue, la ligne
    # ne s'imprime PAS (jamais un « — » ni un vide).
    if a(valeurs, "prix_achat_historique_eur"):
        pa = val(valeurs, "prix_achat_historique_eur")
        montant = pa["valeur"] if isinstance(pa, dict) else pa
        mois = _mois_an(pa.get("date_mutation")) if isinstance(pa, dict) else ""
        valeur_html = (f"{esc(mois)} — {fmt_eur(montant)}" if mois else fmt_eur(montant))
        from ...faits_parcelle import phrase_vente_groupee   # FICHE-20-FIX-1 B10 — comme l'écran
        if isinstance(pa, dict) and (g := phrase_vente_groupee(pa)):
            valeur_html = esc(g)
        lignes.append(ligne_kv("Dernière vente", valeur_html, ""))
    if a(valeurs, "type_proprietaire"):
        lignes.append(ligne_kv("Propriétaire", esc(str(val(valeurs, "type_proprietaire")).split(" (SIREN")[0]), ""))
    # RECETTE-3 (T1) — « À côté » : voisines du même propriétaire (Blocs fonciers). Omise si aucune.
    a_cote = _a_cote((ctx or {}).get("voisines"))
    if a_cote:
        lignes.append(ligne_kv("À côté", esc(a_cote), ""))
    prox = val(valeurs, "distance_arret_m")
    if isinstance(prox, dict) and isinstance(prox.get("arret"), dict) and prox["arret"].get("distance_m") is not None:
        # EXPORTS-FIX-1 E7 — libellé « Arrêt de bus » (capitale), jamais « arrêt de bus » en valeur d'« Accès ».
        # EXPORTS-FIX-4 (A4) — ce n'est pas l'accès au terrain : c'est la desserte en transport.
        lignes.append(ligne_kv("Desserte en bus", esc(f"Arrêt de bus à {prox['arret']['distance_m']} m"), ""))
    return table_kv(lignes)


def _plan_situation(ctx) -> str:
    """RECETTE-3 (T1) — le plan de situation : image ortho (parcelle + voisines) si disponible,
    sinon un cadre neutre légendé (jamais d'erreur, jamais un cadre muet)."""
    plan = (ctx or {}).get("plan")
    if plan and plan.get("img"):
        cap = esc(plan.get("attribution") or "")
        return (f'<div class="plan"><img src="{plan["img"]}" alt="Plan de situation">'
                + (f'<div class="cap">Plan de situation — la parcelle (contour) et ses voisines · {cap}</div>'
                   if cap else '<div class="cap">Plan de situation — la parcelle (contour) et ses voisines</div>')
                + '</div>')
    return ('<div class="plan"><div class="ph">Plan de situation — la parcelle et ses voisines '
            '(fond cartographique momentanément indisponible)</div></div>')


def rendu(valeurs, ctx=None) -> str:
    ctx = ctx or {}
    idu = ctx.get("idu", "")
    adresse = ctx.get("adresse", "")
    is_bati = ctx.get("is_bati", False)
    is_pm = ctx.get("is_pm", False)
    industriel = ctx.get("industriel_proche", False)
    voisines = ctx.get("voisines") or {}

    # RECETTE-2 (S7) — la date d'émission / validité (90 j) passe en TÊTE, discrète : c'est une
    # métadonnée du brief, pas de l'identité de l'émetteur.
    emis = ""
    if ctx.get("emission"):
        emis = (f'<p class="emis">Émis le {esc(ctx["emission"])}'
                + (f" — valable 90 jours (jusqu'au {esc(ctx['validite'])})" if ctx.get("validite") else "")
                + '</p>')
    # RECETTE-6 (F1) — le titre SUIT le contenu : un terrain nu se « sonde », un bien déjà bâti aussi
    # mais on ne l'appelle pas « terrain ». Le brief adaptait déjà ses questions (bâti / PM / industriel)
    # mais gardait un titre « terrain » démenti par la ligne « 2 bâtiments · 151 m² au sol ».
    # RETOUCHES-1 point 3 — le titre suit AUSSI la nature de la parcelle : une zone agricole (A) ou
    # naturelle (N) n'est jamais « un bien bâti » (même bâtie, la constructibilité y est le fait
    # dominant), et un terrain sans bâti reste « un terrain ». Jamais « bâti » sans bâti. La famille
    # de zone est lue comme dans _coup_d_oeil (val zone_plu_famille : « A », « N », « U », « AU »).
    _fam = str(val(valeurs, "zone_plu_famille") or "").upper()
    if _fam == "A":
        titre = "Une parcelle agricole à sonder"
    elif _fam == "N":
        titre = "Une parcelle naturelle à sonder"
    elif is_bati:
        titre = "Un bien bâti à sonder"
    else:
        titre = "Un terrain à sonder"
    h = ('<div class="brand"><span class="wordmark">LABUSE</span>'
         '<span class="kind">Brief apporteur</span></div>'
         + f'<h1>{esc(titre)}</h1>'
         + (f'<p class="address">{esc(adresse)}</p>' if adresse else "")
         + f'<p class="idu">{esc(idu)}</p>'
         + emis)
    # RECETTE-3 (T1) — UN SEUL bandeau : confidentiel + non-mandat fusionnés (avant : deux blocs).
    h += ('<div class="confidential">Confidentiel, et sans mandat. Ne transmettez ce document ni au '
          'propriétaire ni à des tiers. Vous n\'êtes pas habilité à négocier, à faire une offre, ni à '
          'engager qui que ce soit.</div>')
    # RECETTE-12 E1 — L'ÉMETTEUR nommé (nom + téléphone) : c'est à lui que l'apporteur renvoie ses
    # réponses et ses photos (Vic a refusé l'anonymat de l'émetteur le 05/09). Retiré à tort en RECETTE-2.
    em = ctx.get("emetteur") or {}
    if em.get("nom") or em.get("coordonnees") or em.get("email"):
        contact = " · ".join(x for x in (em.get("coordonnees"), em.get("email")) if x)
        h += ('<div class="emetteur">Émetteur : <b>' + esc(em.get("nom") or "") + '</b>'
              + (" — " + esc(contact) if contact else "")
              + '<br><small>C\'est à cet émetteur que vous renvoyez vos réponses et vos photos.</small></div>')
    # ── §1 — La parcelle en un coup d'œil (coup d'œil + plan) ──
    # EXPORTS-FIX-1 E5 — la note « Absents volontairement… L'apporteur n'a pas à connaître… » est
    # RETIRÉE du document (elle expliquait un choix interne, elle n'a rien à faire sous les yeux de
    # l'apporteur).
    h += '<h3>1. La parcelle en un coup d\'œil</h3>' + _coup_d_oeil(valeurs, ctx)
    h += _plan_situation(ctx)   # RECETTE-3 (T1) — ortho IGN + contour + voisines du même propriétaire

    # EXPORTS-FIX-1 E1 — noms de champ uniques (compteur par brief).
    nm = _Noms()
    # EXPORTS-FIX-1-BIS point 9 — si le compte n'a pas d'émetteur (aucun bloc en tête), on ne renvoie
    # pas « à l'émetteur (en tête) » (qui n'existe pas) mais « à la personne qui vous a remis ce document ».
    dest = esc(em.get("nom")) if em.get("nom") else "la personne qui vous a remis ce document"

    # ── §2 — Vous (l'apporteur d'abord — à qui renvoyer, quand, comment il connaît le vendeur) ──
    # EXPORTS-FIX-1 E8 — plus de saut de page FORCÉ entre sections (`<div class="pb">`) : les sections
    # s'enchaînent, le moteur coupe où il faut (fini la p.3 presque vide).
    q = '<h3>2. Vous</h3>'
    q += _duo(nm, "Votre nom, téléphone, e-mail", cle="EN PREMIER")
    q += _q(nm, "Date de la visite ou du contact")
    q += _q(nm, "Comment vous connaissez le propriétaire", "Voisin, famille, hasard, démarche…", zone=True)

    # ── §3 — Qui décide (DOCS-COHERENCE-1 C1 : 3 variantes selon le type — succession/indivision,
    #        société, ou particulier ; le type suit le classifieur unique A1 lu sur type_proprietaire) ──
    _tp = str(val(valeurs, "type_proprietaire") or "")
    is_succession = _tp.startswith("Succession") or _tp.startswith("Indivision")
    q += "<h3>3. Qui décide</h3>"
    if is_succession:
        _mot = "succession" if _tp.startswith("Succession") else "indivision"
        q += _aide(f"Une {_mot} ne vend que si TOUS les héritiers signent — c'est la première chose "
                   "qui fait échouer une vente.")
        q += _q(nm, "Combien d'héritiers, et lesquels sont joignables ?",
                "Nombre, noms connus, coordonnées.", zone=True)
        q += _boxes(nm, "Sont-ils d'accord pour vendre ?", ["Oui", "Non", "Ne sait pas"])
        q += _q(nm, "Quel notaire est chargé de la succession ?", "Nom de l'étude.", zone=True)
        q += _boxes(nm, "Un partage ou une licitation sont-ils en cours ?", ["Non", "Oui", "Ne sait pas"])
    elif is_pm:
        # EXPORTS-FIX-1 E4 — VERSION PERSONNE MORALE : dirigeant, organe qui décide, signataires —
        # jamais l'âge / la santé / l'indivision / la succession / les époux (questions de personne
        # physique, hors sujet pour une société).
        q += _aide("Une société ne « décède » pas et ne se partage pas en indivision : ce qui bloque "
                   "une vente, c'est l'organe qui doit l'autoriser et le nombre de signatures.")
        q += _q(nm, "La parcelle est détenue par une société : qui la dirige (gérant, président) ?",
                "Nom du dirigeant, forme (SCI, SARL, SAS…).", zone=True)
        q += _q(nm, "Quel organe autorise la vente, et combien de signataires ?",
                "Gérant seul, assemblée des associés, conseil — quorum et signatures.", zone=True)
        q += _q(nm, "La société est-elle en procédure (liquidation, redressement) ou en cours de cession ?",
                zone=True)
    else:
        q += _aide("Une parcelle en indivision, ce sont autant de signatures que d'héritiers — la "
                   "première chose qui fait échouer une vente.")
        q += _q(nm, "Qui détient réellement la parcelle, et qui décide de vendre ?",
                "Propriétaire, mandataire, tuteur — nom du décideur réel.", zone=True)
        q += _boxes(nm, "Plusieurs propriétaires ? (indivision, succession en cours, époux)",
                    ["Non", "Oui", "Ne sait pas"])
        q += _q(nm, "Âge approximatif du décideur, situation", "Retraite, éloignement, santé…", zone=True)
    q += _q(nm, "Le bien est-il déjà confié à un agent ou un notaire ? Lequel ?")

    # ── §4 — La vente (l'essentiel : prix ; + voisines déplacées ici ; + dation/échange) ──
    q += "<h3>4. La vente</h3>"
    q += _aide("Le prix déjà refusé vaut plus qu'un prix annoncé : il dit le plancher réel.")
    q += _boxes(nm, "Envisage-t-il de vendre ? Dans quel délai ?", ["Oui", "Non", "Peut-être", "Ne sait pas"])
    q += _duo(nm, "Prix attendu, ou ordre d'idée · prix déjà refusé", cle="L'ESSENTIEL")
    if voisines.get("n"):
        refs = ", ".join(m["ref"] for m in voisines.get("membres", [])[:4] if m.get("ref"))
        q += _q(nm, (f"Vendrait-il aussi {refs} ? (voisines du même propriétaire, listées en §1) "
                 "D'autres voisines à vendre ?") if refs
                else "Vendrait-il aussi les parcelles voisines du même propriétaire ? D'autres à vendre ?",
                zone=True)
    else:
        q += _q(nm, "Les parcelles voisines sont-elles à vendre ? Du même propriétaire ?", zone=True)
    q += _q(nm, "Préfère-t-il vendre le terrain, ou participer à l'opération ?", "Dation, échange…", zone=True)

    # ── §5 — Le bâti et son occupation (si bâti ; + activité sur place) ──
    if is_bati:
        q += '<h3>5. Le bâti et son occupation</h3>'
        q += _aide("Un bail commercial en cours peut geler l'opération plusieurs années.")
        q += _boxes(nm, "Occupé ? Par qui ?", ["Vide", "Le propriétaire", "Des locataires", "Une activité"])
        q += _q(nm, "Si loué : sous quel bail ?", "Fin de bail, loyers perçus.", zone=True, cle="L'ESSENTIEL")
        q += _q(nm, "État apparent du bâti ; diagnostics disponibles (amiante, plomb) ?",
                "Entretenu, dégradé, ruine, travaux récents.", zone=True)
        q += _q(nm, "Activité sur place ?", "Commerce, atelier, élevage, dépôt…", zone=True)

    # ── §6 — Le terrain, vu sur place (questions d'observation, conditionnelles aux couches) ──
    q += '<h3>6. Le terrain, vu sur place</h3>'
    q += _aide("Questions générées depuis les couches de la parcelle : seules celles qui s'appliquent "
               "sont imprimées.")
    q += _q(nm, "Accès : depuis quelle voie, largeur, portail, servitude de passage visible ?", zone=True)
    q += _q(nm, "Pente, talus, murs de soutènement ?", zone=True)
    if ctx.get("obs_eau"):
        q += _q(nm, "Traces d'eau : inondation, ravine, zone humide, drainage ?",
                "La parcelle est concernée par un aléa d'eau (inondation / ravine / zone humide).", zone=True)
    if ctx.get("obs_mouvement"):
        # DOCS-COHERENCE-1 (C2) — aléa de mouvement de terrain relevé : on pose la question qui va avec.
        q += _q(nm, "Mouvements de sol : fissures, glissements, murs qui penchent ?",
                "La parcelle est concernée par un aléa de mouvement de terrain.", zone=True)
    # DOC-APPORTEUR-017 — la question « Ligne électrique, pylône, transformateur » était gardée par
    # `obs_ligne_ht`, drapeau HARDCODÉ False au builder (aucune couche HTA/HTB fiable dans le socle) :
    # la question ne pouvait JAMAIS s'imprimer (0/6 PDF). On retire la branche morte plutôt que de
    # porter un embranchement perpétuellement faux ; à rebrancher le jour où une couche ligne HT existe.
    if ctx.get("obs_pollution"):
        # DOC-APPORTEUR-018 (RECETTE-11 D7) — quand la cascade RELÈVE une ICPE, on imprime sa
        # description/distance (« …SCI MILHAC, régime Enregistrement, 93 m »), plus seulement la
        # phrase générique ; l'`icpe_detail` était calculé par le builder mais jamais consommé ici.
        # CHIRURGICAL-FIX-1 (LOT H pt2) — on ne DIT « ancien site industriel / sol pollué » que si un
        # INVENTAIRE de pollution est relevé (sol pollué / casias). Sur la seule proximité d'une ICPE,
        # on dit le FAIT constaté (« installation classée à proximité »), sans inférer la pollution.
        if ctx.get("pollution_inventaire"):
            _aide_poll = "Un ancien site industriel ou un sol pollué est signalé à proximité (analyse de risques)."
        else:
            _aide_poll = "Une installation classée pour la protection de l'environnement (ICPE) est signalée à proximité."
        _icpe = ctx.get("icpe_detail")
        if _icpe:
            _aide_poll += f" {_icpe}"
        q += _q(nm, "Remblais, déchets, cuves, dépôt, odeur ?", _aide_poll, zone=True)
    q += _q(nm, "Arbres remarquables, boisement, clôtures, limites incertaines ?", zone=True)

    # ── §7 — À demander au propriétaire (renommé de « Ce que les papiers diraient ») ──
    q += "<h3>7. À demander au propriétaire</h3>"
    q += _aide("L'apporteur ne lit pas les actes : il pose la question.")
    q += _q(nm, "Servitudes privées connues ?", "Passage, vue, canalisation.", zone=True)
    q += _q(nm, "Hypothèque, prêt en cours, litige, procédure ?", zone=True)
    q += _q(nm, "Projet déjà tenté ?", "Permis, promoteur passé, refus de la mairie.", zone=True)
    q += _q(nm, "A-t-il un notaire attitré ?")

    # ── §8 — Le voisinage et la mairie (allégé : les voisines sont passées au §4) ──
    q += '<h3>8. Le voisinage et la mairie</h3>'
    q += _q(nm, "Voisins : opposants probables, projets en cours, nuisances ?", zone=True)
    q += _q(nm, "Ce que la mairie en dit, si vous l'avez approchée ?", zone=True)

    # ── §9 — Les photos (par message, en citant la référence — jamais collées) ──
    # EXPORTS-FIX-1 E6 — les CINQ points de vue NUMÉROTÉS (1→5), sans jargon « PCMI7-8 » ni « cinq
    # vues » sans dire où : on dit exactement quelle vue prendre.
    q += "<h3>9. Les photos</h3>"
    _vues = ["depuis la rue, la parcelle en entier",
             "l'accès (portail, entrée, largeur de la voie)",
             "le fond de parcelle depuis l'entrée",
             "le bâti s'il existe (façade et état)",
             "tout élément qui gêne (eau, dépôt, pente, ligne électrique)"]
    q += ('<p class="aide">Cinq vues numérotées, à prendre sur place :</p><ol class="vues">'
          + "".join(f"<li>{esc(v)}</li>" for v in _vues) + "</ol>"
          # CHASSE-DOCS-FIX-1 (E-15) — l'IDU en FIN de phrase, suivi de « — » : en justification, l'espace
          # après un IDU en gras se collait au mot suivant (« …AV0110et le numéro »). Plus aucun mot ne
          # suit l'IDU (le tiret cadratin le sépare quoi qu'il arrive).
          + f'<p class="aide">Envoyez-les à {dest} par message, en citant le numéro de vue et la '
          f'référence <b>{esc(idu)}</b> — pas collées ici.</p>')

    # ── §10 — Votre retour (impression, prochaine étape, chance d'aboutir) ──
    q += "<h3>10. Votre retour</h3>"
    q += _q(nm, "Votre impression", "En trois lignes.", zone=True, hauteur=44)   # E2 — zone haute
    q += _q(nm, "Prochaine étape convenue avec le propriétaire", "Rappel, visite, rien…", zone=True)
    q += _boxes(nm, "Chance que ça aboutisse, selon vous", ["Forte", "Moyenne", "Faible"])
    # EXPORTS-FIX-4 (A3) — numérotation CONTINUE : la section « bâti » est omise sur un terrain nu, la
    # suite ne saute plus de §4 à §6.
    _n = iter(range(1, 100))
    return re.sub(r"<h3>\d+\. ", lambda _m: f"<h3>{next(_n)}. ", h + q)
