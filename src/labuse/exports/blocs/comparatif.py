"""DOCS-1 (Lot C) — bloc « Comparatif » : 2 à 3 parcelles EN COLONNES sur les lignes de Comparer, en
page paysage. Aucun calcul : on rend les CompareRow servis par /compare (le MÊME endpoint que l'écran).
Badges Sourcé/Estimé par ligne et ligne « Classement LABUSE » comme à l'écran. CHASSE-INVARIANTS-FIX-1
(Lot 1, E-01) : le « Taux d'occupation du gabarit » passe par le rendu unique `fmt_taux_emprise`
(au-delà de 100 % → « Saturé … », jamais un % brut — c'était le 19 569 % de l'export) ; écran et PDF
rendent donc la même chaîne."""
from __future__ import annotations

import re

from ...faisabilite.residuel import fmt_taux_emprise
from ..registre_fmt import groupe
from ..rendu import chip_span, esc, section

#: DOCS-1 (décision Vic) — un seul format de décimale (virgule) imposé à la sortie du bloc, même motif
#: que le banc détecte (« \d.\d » suivi de m/€/%/m²) : couvre les chaînes SERVIES par /compare (accès &
#: réseaux, assainissement, contrainte majeure) sans dupliquer un formateur par champ.
_RX_DEC_SORTIE = re.compile(r"\b(\d+)\.(\d+)([   ]*(?:m²|m|€|%))\b")


def _virgule_sortie(html: str) -> str:
    return _RX_DEC_SORTIE.sub(lambda m: f"{m.group(1)},{m.group(2)}{m.group(3)}", html)


def _i(v):   # entier groupé (séparateur de milliers)
    return groupe(round(v)) if isinstance(v, (int, float)) else None


def _oui_non(v):
    return None if v is None else ("oui" if v else "non")


def _ref_courte(idu: str) -> str:
    return f"{idu[8:10]} {idu[10:14]}" if idu and len(idu) >= 14 else (idu or "")


def _classement(r) -> str | None:
    # BANDES-UNIFIEES (fix/logements-source-unique) — UN SEUL libellé de bande, celui de la fiche :
    # « lettre · libellé client · Signal X » (vocabulaire_client du barème = BANDE_META front,
    # NIVEAU_LABELS = SIGNAL_META front). Avant : « C · signal faible » (lettre + slug brut) au PDF
    # vs « À étudier » + « Signal faible » à l'écran — deux rendus pour la même donnée.
    bande = r.get("bande")
    if not bande:
        return None
    from ...scoring.signal_mutation import NIVEAU_LABELS
    lib = _libelle_bande(str(bande))
    # DOCS-1 (décision Vic) — une bande « lettre » (A–D) s'écrit « lettre · libellé » ; une bande NON
    # lettre (« 0 » = écartée) ne fait pas précéder son libellé d'un « 0 · » de cuisine (« 0 · Non
    # retenue ») : on affiche le seul libellé client.
    if str(bande).isdigit():
        txt = lib or str(bande)
    else:
        txt = f"{bande} · {lib}" if lib and lib != str(bande) else str(bande)
    sig = NIVEAU_LABELS.get(str(r.get("signal_niveau") or ""))
    return esc(txt + (f" · {sig}" if sig else ""))


def _libelle_bande(bande: str) -> str:
    """Libellé CLIENT d'une bande — la MÊME source que la fiche (barème `vocabulaire_client`,
    miroir de frontend/src/lib/status.ts › BANDE_META). « HC » (écartée en dur, E-10) n'est pas
    au barème (catégorie hors score) : libellé front repris ici, à garder synchrone."""
    if bande == "HC":
        return "Hors classement"
    from ...scoring.score_labuse import charger_bareme, libelle_client_bande
    try:
        bareme, _sha = charger_bareme()
        return libelle_client_bande(bande, bareme)
    except Exception:  # noqa: BLE001 — barème illisible : la lettre seule, jamais un crash de PDF
        return bande


def _m2(r, k):
    x = _i(r.get(k))
    return f"{x} m²" if x else None


_CAUSE_COURT = {
    "terrain_exigu": "terrain exigu", "hors_plu": "hors PLU", "redhibitoire": "rédhibitoire",
    "capacite_nulle": "capacité nulle", "bati_non_ingere": "bâti non estimé",
    "assiette_a_verifier": "assiette à vérifier",   # EXIGU-FIX-1 — ignorance, jamais « trop étroit »
    "capacite_a_verifier": "capacité à vérifier",   # MOTEUR-VERITE-FIX-3 LOT 3 — SDP ∅, pas un zéro
    "habitat_interdit": "habitat interdit",
}


def _cause_court(c):
    # RECETTE-PROD-1 (12) — tag COURT de la cause (même règle qu'à l'écran ComparePanel).
    if not c:
        return None
    if c.startswith("zone_non_resolue"):
        return "zonage à vérifier"
    if c.startswith("zone_non_constructible"):
        return "zone non constructible"
    # CHIRURGICAL-FIX-1 (E112a) — cause « code:ZONE » (« habitat_interdit:UE ») écrite EN CLAIR,
    # zone entre parenthèses, au lieu du brut « habitat interdit:UE ».
    head, _, zone = c.partition(":")
    if head == "hors_classement" and zone:
        return zone
    libelle = _CAUSE_COURT.get(head, head.replace("_", " "))
    return f"{libelle} (zone {zone})" if zone else libelle


def _sdp_residuelle_cause(r):
    # RECETTE-PROD-1 (12) — potentiel résiduel + CAUSE COURTE quand il n'y en a pas (0/None) :
    # « 0 m² · terrain exigu » / « — · zone non constructible » plutôt qu'un « 0 » muet.
    x = _i(r.get("sdp_residuelle_m2"))
    if x and r.get("sdp_residuelle_m2") != 0:
        return f"{x} m²"
    base = "0 m²" if r.get("sdp_residuelle_m2") == 0 else "—"
    sc = _cause_court(r.get("cause"))
    return esc(f"{base} · {sc}") if sc else (base if base != "—" else None)


def _eur_m2(r, k):
    x = _i(r.get(k))
    return f"{x} €/m²" if x else None


def _mixite_txt(r):
    """OUTIL-ASSEMBLAGE-FIX-3 (LOT 1) — obligation de mixité à côté de la charge, MÊME source que
    l'écran (`r["mixite"]`, issu de `compute_bilan_servi`). N'apparaît que si la charge est présentable
    (bilan avec hypothèses). Dit le quota, l'article/la page, et la réserve « borne haute » le cas échéant."""
    if not (r.get("charge_fonciere_m2") is not None and r.get("bilan_hypotheses")):
        # PLU-FIX-1 (décision Vic 07/12) — capacité non calculée (hauteur à vérifier au règlement) : pas de
        # charge, mais l'obligation de mixité de la ZONE est citée (jamais un tiret muet) — sans
        # l'évaluer, faute de nombre de logements automatique.
        rg = r.get("mixite_regle")
        if not isinstance(rg, dict) or rg.get("quota_pct") is None:
            return None
        q = float(rg["quota_pct"])
        q = str(int(q)) if q.is_integer() else str(q).replace(".", ",")
        seuil = (f" dès {int(rg['seuil_logements'])} logements" if rg.get("seuil_logements")
                 else f" dès {int(rg['seuil_m2'])} m² de SDP" if rg.get("seuil_m2") else "")
        prod = rg.get("produits")
        prod = ", ".join(prod) if isinstance(prod, list) else (prod or "logements aidés")
        cite = " · ".join(x for x in (rg.get("article"), rg.get("page")) if x)
        return esc(f"Obligation de mixité du règlement de zone : {q} % {prod}{seuil}"
                   + (f" ({cite})" if cite else "")
                   + " — capacité non calculée (hauteur à vérifier au règlement), clause non évaluée")
    m = r.get("mixite")
    if not isinstance(m, dict) or not m.get("servitude"):
        return None
    cite = " · ".join(x for x in (m.get("article"), m.get("page")) if x)
    # OUTIL-ASSEMBLAGE-FIX-3 (relecture-2) — règle de ZONE (Saint-Denis) vs secteur SMS (Saint-Paul).
    _amont = "Obligation de mixité du règlement de zone" if m.get("origine") == "zone_reglement" \
        else "Secteur de mixité sociale"
    if not m.get("declenchee"):
        # OUTIL-ASSEMBLAGE-FIX-6 (LOT 2) — quand la clause ne s'applique pas PARCE QUE la ZAC a son propre
        # programme (Savane des Tamarins), on porte CETTE précision (le detail du moteur), pas un simple
        # « non déclenchée » qui perdrait l'information essentielle (programme aidé à l'échelle de la ZAC).
        _detail = m.get("detail") or ""
        if "ZAC" in _detail:
            return esc(_detail)
        return esc(f"{_amont} — clause non déclenchée sur ce programme" + (f" ({cite})" if cite else ""))
    quota = m.get("quota_pct")
    base = f"Obligation : {int(quota)} % " if quota else "Obligation : "
    base += esc(m.get("produits") or "logements aidés")
    if cite:
        base += f" ({cite})"
    # OUTIL-ASSEMBLAGE-FIX-8 (LOT 2 / « mieux » 1) — dénominateur Saint-Paul (secteur SMS) : 30 % de la
    # SDP affectée aux logements, arrondi supérieur en nombre de logements (Art. 2 p. 106).
    if m.get("origine") == "secteur_sms" and quota:
        base += (f" — dénominateur : {int(quota)} % de la SDP affectée aux logements, arrondi supérieur en "
                 "nombre de logements (Art. 2 p. 106)")
    if m.get("borne_haute"):
        # OUTIL-ASSEMBLAGE-FIX-6 (LOT 3) — « part aidée », pas « accession sociale » (faux pour Saint-Denis).
        base += " — charge = <strong>borne haute</strong> (CA au prix libre, part aidée non chiffrée)"
    # OUTIL-ASSEMBLAGE-FIX-8 (LOT 2) — l'avertissement d'exclusion ZAC (Marie Caze / Sans Souci) voyage
    # jusqu'au comparatif (audit bloquant 2 : il était omis du comparatif d'AH0022).
    for a in (m.get("avertissements") or []):
        base += f" <em>{esc(a)}</em>"
    return base


def _terrain_prix_ventes(r):
    """DOCS-COHERENCE-1 (recette Vic) — MÊME règle et MÊME seuil que le Dossier §8 : sous le seuil
    d'échantillon, « — (N ventes, échantillon insuffisant) » et le chiffre €/m² DISPARAÎT ; au-dessus,
    le prix + ses ventes."""
    from ...dvf_mediane import SEUIL_N
    n = r.get("prix_terrain_n")
    if n is not None and int(n) < SEUIL_N:
        return f"— ({_i(n)} ventes, échantillon insuffisant)"
    x = _i(r.get("terrain_zone_eur_m2"))
    if not x:
        return None
    return f"{x} €/m² — {_i(n)} ventes" if n else f"{x} €/m²"


def _eur_m2_ventes(r, k, n_key, rayon_key=None):
    """DOCS-COHERENCE-1 (A8) — prix au m² SUIVI du nombre de ventes qui le fonde (« n ventes à moins
    de R m »), jamais un prix nu. Sans ventes servies, le prix reste seul (pas de « 0 vente » inventé)."""
    x = _i(r.get(k))
    if not x:
        return None
    n = r.get(n_key)
    if n:
        rayon = r.get(rayon_key) if rayon_key else None
        ou = f" à moins de {_i(rayon)} m" if rayon else ""
        return f"{x} €/m² — {_i(n)} vente{'s' if int(n) > 1 else ''}{ou}"
    return f"{x} €/m²"


def _pct(r, k, suffixe="%"):
    x = _i(r.get(k))
    return f"{x} {suffixe}" if x is not None else None


def _contraintes_liste(r):
    """EXPORTS-FIX-3 LOT 2 (#1) — liste des contraintes de la colonne. Sur une parcelle NON
    CONSTRUCTIBLE, on NE MONTRE PAS la clause rassurante « (pas d'exclusion automatique) » du PPR
    partiel : elle rassurerait à tort alors que le verdict est « non constructible ».
    CORRECTION (relecture 3) — on RETIRE SEULEMENT cette clause, pas toute la contrainte : la « zone
    rouge sur X % » et sa « vigilance forte » DOIVENT rester affichées (sinon la zone rouge disparaît
    de la colonne — c'était le bug). On ne touche PAS au message partagé de la cascade ; on l'ajuste
    seulement à l'affichage, et seulement dans ce cas (il reste entier sur une parcelle constructible)."""
    cs = list(r.get("contraintes") or [])
    # CAPACITE-1 (B5) — UNE SEULE formule d'affichage, partagée avec les exports texte (Markdown/HTML)
    # via `risques_arbitrage.ajuster_clause_affichage` : marché du neuf (VEFA) servi « 5 ans » (jamais
    # « 36 mois » pour les mêmes ventes), et sur une parcelle NON CONSTRUCTIBLE la clause rassurante
    # « (pas d'exclusion automatique) » du PPR partiel retirée (zone rouge X % + vigilance conservées).
    from ...api.risques_arbitrage import ajuster_clause_affichage
    _nc = _est_non_constructible(r)
    cs = [x for x in (ajuster_clause_affichage(c, _nc) for c in cs) if x]
    # CHIRURGICAL-FIX-1 (E112b) — DÉDOUBLONNAGE (en gardant l'ordre) : jamais deux fois la même
    # contrainte dans la colonne (cohérent avec les puces dédoublonnées de l'écran Comparer).
    _vus, _uniq = set(), []
    for c in cs:
        if c not in _vus:
            _vus.add(c)
            _uniq.append(c)
    return _uniq


def _contraintes_txt(r):
    return " · ".join(esc(c) for c in _contraintes_liste(r)) or "aucune relevée"


def _bati_existant(r):
    """EXPORTS-FIX-3 LOT 3 (#5) — UNE valeur de bâti, celle de la fiche (etat_bien). Non mesuré
    (trace aérienne seule) → « bâti détecté, à vérifier » (jamais « 1 % » là où la fiche ne mesure
    aucun bâtiment, faute B1). Terrain nu → « aucun ». Mesuré → part du terrain."""
    etat = r.get("bati_etat")
    if etat == "non_mesure":
        return "bâti détecté, à vérifier"
    if etat == "nu":
        return "aucun"
    pct = r.get("bati_existant_pct")
    if pct is None:
        return None
    return "aucun" if pct <= 0 else f"{_i(pct)} % du terrain"


# Les lignes de Comparer, DANS L'ORDRE de l'écran : (label, prov, fn(row)->str|None). prov=None → ligne
# « Classement LABUSE » (aucun badge, comme à l'écran).
# RETOURS-29 (Comparatif v2, maquette 15) — le PDF suit le MÊME CONTENU que l'écran : mêmes lignes (dans
# le même ordre), mêmes badges sourcé/estimé. Plus de classement LABUSE, de prix de marché, de logements.
_PROPRIO = {"morale": "personne morale", "public": "public", "particulier": "particulier",
            "succession": "succession", "indivision": "indivision",
            "non_determine": "non déterminé"}   # CHIRURGICAL-FIX-1 (LOT H pt4) — comme le Dossier
_SANS_OBJET_NU = "sans objet (terrain nu)"


def _compte_contraintes(r):
    """F3 — « N contraintes relevées » = catégories de Pièges et risques (pastille de la fiche)."""
    n = r.get("n_categories_contraintes")
    if n is None:
        # EXPORTS-FIX-5 — lecture des catégories en échec : on n'imprime PAS un autre nombre (la longueur de
        # la liste mesure autre chose : 7 lignes contre 2 catégories au Dossier, Saint-André BE0496).
        return "voir le détail ci-dessous" if _contraintes_liste(r) else "aucune relevée"
    if not n:
        return "aucune relevée"
    return f"{n} contrainte{'s' if n > 1 else ''} relevée{'s' if n > 1 else ''} · détail ci-dessous"


def _nu(r) -> bool:
    """EXPORTS-FIX-4 — parcelle non bâtie selon la lecture unique (`faits_parcelle.etat_bati`)."""
    return r.get("bati_etat") == "nu"


def _proprietaire(r):
    """F10 — « Personne morale — NOM » (ou « Propriétaire public — NOM ») : même libellé que le Dossier."""
    nom = r.get("proprietaire_nom")
    if nom and r.get("proprietaire") == "morale":
        return esc(f"Personne morale — {nom}")
    if nom and r.get("proprietaire") == "public":
        return esc(f"Propriétaire public — {nom}")
    return _PROPRIO.get(r.get("proprietaire"))


_LIGNES = [
    # TERRAIN
    ("Surface", "s", lambda r: _m2(r, "surface_m2")),
    ("Bâti existant", "s", lambda r: _bati_existant(r)),
    # EXPORTS-FIX-4 (F10) — la société est NOMMÉE comme au Dossier et à l'Assemblage (jamais un particulier).
    ("Propriétaire", "s", lambda r: _proprietaire(r)),
    # URBANISME
    ("Hauteur autorisée", "s", lambda r: esc(r.get("hauteur_reglement") or "Règle à vérifier")),
    # OUTILS-P1-1 (pt 3) — même règle qu'à l'écran : « PLU sans plafond d'emprise » seulement si une
    # règle est identifiée (silence prouvé), sinon « Règle non renseignée ».
    ("Emprise au sol maximale", "s", lambda r: (esc(r["emprise_ces_detail"]) if r.get("emprise_ces_detail") else _pct(r, "emprise_ces_pct")
        or ("PLU sans plafond d'emprise" if r.get("emprise_ces_etat") == "sans_plafond"
            else "Règle non renseignée"))),
    # POTENTIEL CONSTRUCTIBLE
    # EXPORTS-FIX-4 (F4/F9/E9) — terrain NU : ni « bâti conservé » ni « reconstruction » (aucun bâti) ;
    # le seul plancher mis en avant est la « Surface à retenir ».
    ("Plancher possible · bâti conservé", "e", lambda r: _SANS_OBJET_NU if _nu(r) else _sdp_residuelle_cause(r)),
    ("Plancher possible · reconstruction", "e", lambda r: _SANS_OBJET_NU if _nu(r) else _m2(r, "sdp_max_m2")),
    # CAPACITE-1 (LOT C) — « surface à retenir » (RÈGLE UNIQUE) : le Comparatif ne présente jamais le
    # plancher reconstruction (estimation rapide) comme capacité sans dire laquelle des deux grandeurs
    # retenir. Même fonction `surface_a_retenir` que le Dossier et l'Étude.
    ("Surface à retenir", "e", lambda r: _surface_a_retenir_txt(r)),
    ("Part de l'emprise au sol déjà occupée", "e", lambda r: _SANS_OBJET_NU if _nu(r) else esc(fmt_taux_emprise(r.get("taux_emprise_pct")))),
    # CHASSE-DOCS-FIX-1 (Lot 5) — charge foncière NÉGATIVE : chiffre + explication, jamais un « -59 €/m² » nu.
    # EXPORTS-FIX-3 LOT 2 (#7) — la charge foncière DIT sa surface de référence (« par m² de terrain ») ;
    # ses hypothèses sont données en note sous le tableau (sinon on ne l'affiche pas).
    ("Charge foncière", "e", lambda r: ((f"{_i(r.get('charge_fonciere_m2'))} €/m² de terrain"
        + (" — capacité à vérifier" if r.get("capacite_a_verifier") else "")
        + (" — bilan déficitaire : à ces hypothèses, le foncier ne se paie pas"
           if (r.get("charge_fonciere_m2") or 0) < 0 else ""))
        if (r.get("charge_fonciere_m2") is not None and r.get("bilan_hypotheses")) else None)),
    # OUTIL-ASSEMBLAGE-FIX-3 (LOT 1) — l'obligation de mixité portée à CÔTÉ de la charge (même source que
    # l'écran) : plus jamais un chiffre de charge sans sa réserve (« borne haute » quand l'accession
    # sociale n'est pas chiffrée). Affichée seulement quand la charge l'est (bilan présentable).
    ("Mixité sociale", "s", lambda r: _mixite_txt(r)),
    # RISQUES ET CONTRAINTES
    # OUTILS-P1-1 (pt 3) — statistique de SECTEUR préfixée « Secteur : » (comme à l'écran).
    ("Assainissement", "s", lambda r: (f"Secteur : {esc(r.get('assainissement'))}"
                                       if r.get("assainissement") else None)),
    # EXPORTS-FIX-4 (F3) — même compte que la pastille de la fiche (catégories de Pièges et risques).
    ("Contraintes relevées", "s", lambda r: _compte_contraintes(r)),
]

_BADGE = {"s": ("s", "sourcé"), "e": ("e", "estimé")}

# EXPORTS-FIX-3 LOT 2 — lignes de CAPACITÉ / BILAN : sur une parcelle NON CONSTRUCTIBLE (verdict de
# la fiche), elles ne s'affichent pas (« — »). Le mandat : « sans surface de plancher, hauteur, bilan
# ni charge foncière ». La ligne « Emprise au sol maximale » reste (c'est une RÈGLE de zonage, pas une
# capacité). Un verdict « Non constructible — <motif> » est affiché à part (voir `rendu`).
# EXPORTS-FIX-4 (F12) — « Hauteur autorisée » est une RÈGLE de zone (comme l'emprise) : elle reste
# affichée, avec la même valeur que le Dossier, même quand la capacité n'est pas calculée.
_LIGNES_CAPACITE = {"Plancher possible · bâti conservé",
                    "Plancher possible · reconstruction", "Surface à retenir",
                    "Part de l'emprise au sol déjà occupée", "Charge foncière"}
# OUTIL-ASSEMBLAGE-FIX-8 (LOT 5 / « mieux » 2) — sous-ensemble des lignes de SURFACE/PLANCHER : sur une
# parcelle non constructible, elles disent « capacité non calculée » (donnée absente ≠ zéro calculé) ;
# les autres lignes de capacité (hauteur, charge foncière, taux d'occupation) gardent le tiret.
_LIGNES_CAPACITE_SDP = {"Plancher possible · bâti conservé", "Plancher possible · reconstruction",
                        "Surface à retenir"}


def _surface_a_retenir_txt(r):
    """CAPACITE-1 (LOT C) — cellule « surface à retenir » du Comparatif : valeur retenue + grandeur
    (estimation rapide / scénario d'implantation), via la fonction unique `surface_a_retenir`
    (dict posé par `compare()`). Jamais le plancher reconstruction nu comme capacité."""
    sar = r.get("surface_a_retenir")
    if not isinstance(sar, dict) or sar.get("valeur_m2") is None:
        return "—"
    return esc(sar.get("phrase") or f"{sar['valeur_m2']:g} m² ({sar['source']})")


def _est_non_constructible(r) -> bool:
    """EXPORTS-FIX-3 LOT 2 — la parcelle est-elle non constructible AU SENS DE LA FICHE ?
    `constructible is False` = verdict ferme de `potentiel_batir` ; None (indéterminé) ne masque rien."""
    return r.get("constructible") is False


def _sans_prefixe(texte: str, *prefixes: str) -> str:
    t = (texte or "").strip()
    for pref in prefixes:
        if t.lower().startswith(pref.lower()):
            t = t[len(pref):].strip()
    return t.rstrip(".").strip()


def verdict_constructibilite(r) -> tuple[str, str, str] | None:
    """EXPORTS — verdict du Comparatif (décisions du 02/12), SOURCE UNIQUE de la ligne
    « Constructibilité » (texte complet) ET de la carte en tête de colonne (une ligne). Rend
    (cas, html_ligne, html_carte) :

    - « inconstructible » : zone A ou N, zone rouge du PPR, autre exclusion (cause CERTAINE) →
      « <strong>Non constructible</strong> — {motif} » ;
    - « au_fermee » : zone à urbaniser pas encore ouverte →
      « <strong>Non constructible en l'état</strong> — {motif} » ; aucun chiffre de projet ;
    - « au_sous_condition » : zone à urbaniser ouverte sous condition →
      « <strong>Constructible sous condition</strong> — {condition exacte} » ; chiffres servis ;
    - « non_calculee » : capacité simplement non calculée →
      « Capacité non calculée — {motif} ».
    None : rien à dire (parcelle constructible, capacité estimée)."""
    from ...faisabilite.engine import cause_certaine
    au = r.get("au_ouverture") or {}
    if au and au.get("bloquant"):
        titre = "<strong>Non constructible en l'état</strong>"
        motif = au.get("motif") or au.get("statut") or "zone à urbaniser fermée"
        return "au_fermee", f"{titre} — {esc(motif)}", f"{titre} — zone à urbaniser fermée"
    if au:
        titre = "<strong>Constructible sous condition</strong>"
        cond = au.get("condition") or _sans_prefixe(au.get("motif") or "", "Zone à urbaniser —") \
            or au.get("statut") or "condition à confirmer"
        return "au_sous_condition", f"{titre} — {esc(cond)}", f"{titre} — zone à urbaniser"
    if r.get("constructible") is not False:
        return None
    cause = r.get("cause") or ""
    vm = (r.get("verdict_motif") or "").strip()
    if vm == "Zone non constructible — agricole" and r.get("zone"):
        h = f"Construction neuve non autorisée en {esc(r['zone'])}"
        return "inconstructible", h, h
    if not cause_certaine(cause) and vm.lower().startswith("capacité non calculée"):
        # le motif dit déjà « Capacité non calculée » : jamais « Non constructible — Capacité non calculée »
        h = esc(vm)
        return "non_calculee", h, h
    if cause_certaine(cause) or not cause:
        motif = _sans_prefixe(r.get("verdict_motif") or r.get("cause_libelle") or "zone non constructible",
                              "Zone non constructible —", "Non constructible —")
        if (r.get("verdict_motif") or "").startswith("Zone non constructible —"):
            motif = f"zone {motif}" + (f" ({r['zone']})" if r.get("zone") else "")
        h = f"<strong>Non constructible</strong> — {esc(motif)}"
        return "inconstructible", h, h
    motif = _sans_prefixe(r.get("cause_libelle") or r.get("verdict_motif") or "", "Analyse incomplète —",
                          "Capacité non calculée —")
    h = "Capacité non calculée" + (f" — {esc(motif)}" if motif else "")
    return "non_calculee", h, h


def _sans_chiffre_de_projet(r) -> bool:
    """Aucune capacité ni bilan : verdict ferme de la fiche ou zone à urbaniser pas encore ouverte
    (même règle qu'avant e3f8a9d72 : une AU ouverte sous condition garde ses chiffres)."""
    return _est_non_constructible(r) or bool((r.get("au_ouverture") or {}).get("bloquant"))


def _ligne_verdict(rows) -> str:
    """Lecture de la capacité pour chacune des parcelles comparées."""
    if not any(verdict_constructibilite(r) or r.get("mention_portion") or r.get("lecture_capacite") for r in rows):
        return ""
    cells = ""
    for r in rows:
        v = verdict_constructibilite(r)
        if v is not None:
            cells += f"<td>{v[1]}</td>"
        elif r.get("lecture_capacite"):
            cells += f'<td>{esc(r["lecture_capacite"])}</td>'
        elif r.get("mention_portion"):
            cells += f'<td>{esc(r["mention_portion"])}</td>'
        elif r.get("constructible") is True:
            cells += "<td>Capacité estimée</td>"
        else:
            cells += "<td>—</td>"
    return f'<tr><td class="lbl">Constructibilité</td>{cells}</tr>'


def rendu(rows) -> str:
    rows = list(rows or [])[:3]
    if not rows:
        return section("Comparatif", "<p>Aucune parcelle comparable.</p>")
    # RETOURS-29 (maquette 15) — en-tête : IDU · adresse (aperçu parcelle) · zone + surface, comme l'écran.
    def _col(r):
        idu = esc(r.get("idu", ""))
        adr = esc(r.get("adresse")) if r.get("adresse") else (esc(r.get("commune")) if r.get("commune") else "")
        zs = " · ".join(x for x in [esc(r.get("zone")) if r.get("zone") else None,
                                    (f'{_i(r.get("surface_m2"))} m²' if r.get("surface_m2") is not None else None)] if x)
        sub = (f'<div class="sub">{adr}</div>' if adr else "") + (f'<div class="sub">{zs}</div>' if zs else "")
        if r.get("zonage_detail"):
            sub += f'<div class="sub">Répartition du terrain · {esc(r["zonage_detail"])}. Règles affichées pour la zone dominante.</div>'
        au = r.get("au_ouverture") or {}
        if (r.get("cause") or "").startswith("hors_classement:") and r.get("cause_libelle"):
            sub += f'<div class="sub">{esc(r["cause_libelle"])}</div>'
        if au:   # même phrase que la ligne « Constructibilité » (verdict_constructibilite)
            sub += f'<div class="sub">{verdict_constructibilite(r)[2]}</div>'
        return f"<th>{idu}{sub}</th>"
    thead = "<tr><th></th>" + "".join(_col(r) for r in rows) + "</tr>"
    # EXPORTS-FIX-3 LOT 2 — verdict de constructibilité en tête du corps (avant l'urbanisme) : la même
    # raison que la fiche, sans jamais un plancher/bilan flatteur sur une parcelle non constructible.
    body = _ligne_verdict(rows)
    for label, prov, fn in _LIGNES:
        badge = ""
        if prov in _BADGE:
            cls, lib = _BADGE[prov]
            badge = chip_span(cls, lib)
        cells = ""
        for r in rows:
            # EXPORTS-FIX-3 LOT 2 — parcelle non constructible : aucune capacité/bilan dans sa colonne.
            # OUTIL-ASSEMBLAGE-FIX-8 (LOT 5 / « mieux » 2) — pour les lignes de PLANCHER/SURFACE, on écrit
            # « capacité non calculée » (et non un tiret muet) : le lecteur distingue une donnée ABSENTE
            # d'une capacité calculée à zéro (DH0120, CV1504 affichaient « — » quand l'Assemblage disait
            # bien « reconstruction non calculée »).
            if label in _LIGNES_CAPACITE and _sans_chiffre_de_projet(r):
                cells += ("<td>capacité non calculée</td>" if label in _LIGNES_CAPACITE_SDP
                          else "<td>—</td>")
                continue
            v = fn(r)
            cells += f"<td>{v if v is not None else '—'}</td>"
        body += f'<tr><td class="lbl">{esc(label)}{badge}</td>{cells}</tr>'
    # RECETTE-OUTILS-2 (R18) — la note de bas de page « Maximum réglementaire (gabarit) … (0,46 en
    # surface, 0,40 en logements) » est RETIRÉE du Comparatif PDF, pour être identique à l'outil où elle
    # a déjà été retirée (décision Vic). Le plafond réglementaire reste dit par la fiche / l'Étude.
    # DOCS-1 (décision Vic) — titre + tableau forment UN bloc qui ne se coupe pas : s'il ne tient pas
    # sous la carte en page 1, l'ensemble (jamais le titre seul) passe en page 2 (`.cmp-bloc`).
    corps = f'<table class="cmp"><thead>{thead}</thead><tbody>{body}</tbody></table>'
    # EXPORTS-FIX-3 LOT 2 (#7) — si au moins une charge foncière est affichée, on DONNE ses hypothèses
    # et sa surface de référence (sinon le chiffre ne serait pas interprétable) : note sous le tableau.
    note_bilan = ""
    _avec_charge = [r for r in rows if r.get("charge_fonciere_m2") is not None and r.get("bilan_hypotheses")
                    and not _sans_chiffre_de_projet(r)]
    if _avec_charge:
        # EXPORTS-FIX-3 LOT 2 (#5/#7) — CHAQUE bilan affiché donne SES hypothèses (une par colonne,
        # étiquetée par l'IDU), jamais celles de la seule première parcelle.
        blocs_h = ""
        for r in _avec_charge:
            hyps = r.get("bilan_hypotheses") or []
            lis = "".join(f"<li>{esc(str(h))}</li>" for h in hyps)
            blocs_h += (f'<p class="anote"><strong>{esc(r.get("idu",""))}</strong> — '
                        f'charge foncière {_i(r.get("charge_fonciere_m2"))} €/m² de terrain. '
                        f'Hypothèses :</p><ul class="anote">{lis}</ul>')
        note_bilan = ('<p class="anote"><strong>Charge foncière</strong> = résultat du bilan promoteur '
                      'rapporté au m² de terrain (indicatif).</p>' + blocs_h)
    details = ""
    for r in rows:
        contraintes = _contraintes_liste(r)
        if contraintes:
            items = "".join(f"<li>{esc(c)}</li>" for c in contraintes)
            details += f'<h3>{esc(r.get("idu") or "")} · {esc(r.get("commune") or "")}</h3><ul>{items}</ul>'
    if details:
        details = "<h2>Détail des contraintes</h2>" + details
    bloc = f'<section class="cmp-bloc"><h2>Comparatif</h2>{corps}{note_bilan}{details}</section>'
    return _virgule_sortie(bloc)
