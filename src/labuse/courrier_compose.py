"""COURRIER-2 Lot 3 — COMPOSITION du courrier (recto + verso), source unique front ↔ back.

Textes EXACTS fournis par Vic (21/09) — NE PAS reformuler. Le corps est composé
déterministiquement à partir des seules données réelles de la parcelle et du compte émetteur ;
aucune affirmation de potentiel/valorisation/valeur/logements/SDP. L'ouverture (A→E) est choisie,
première applicable, selon les faits ; une donnée manquante fait retomber sur une ouverture neutre.

Le PDF (api/courrier.py) ET l'aperçu front lisent CE module — jamais deux textes.
"""
from __future__ import annotations

import re

from sqlalchemy import text

from . import courrier_adressage as ca
from . import surface as _surface

X_ANNEES_DVF = 3          # fenêtre DVF « secteur actif » (aligne marche_service : 500 m / 3 ans)
RAYON_DVF_M = 500
SEUIL_SECTEUR_ACTIF = 8   # N ≥ 8 mutations → ouverture C (même seuil que marche_service)
_RISK_LAYERS = ("risques", "ravine", "trait_de_cote")   # aléas « certains » = HARD_EXCLUDE

# ─────────────────────────── TEXTES FIXES (Vic — ne pas reformuler) ───────────────────────────
# DOCS-1 (décision Vic) — le CORPS du courrier est au nom du CLIENT (l'expéditeur) : il n'y nomme plus
# « LABUSE », qui n'apparaît qu'en mention discrète d'OUTIL dans le pied (_PIED).
_INTRO = ("{societe} suit le foncier à La Réunion et réunit, pour chaque parcelle, les informations "
          "publiques — cadastrales, réglementaires et immobilières — qui la concernent, afin d'en "
          "comprendre les caractéristiques et les règles applicables.")
_PHRASE_OCCUPANT = ("Ce courrier est destiné au propriétaire de la parcelle {reference}. Si vous n'en êtes "
                    "pas le propriétaire, nous vous remercions de bien vouloir le lui transmettre.")
_PARA_VERSO = ("Vous trouverez au dos une synthèse des principales informations dont nous disposons sur cette "
               "parcelle : ses caractéristiques cadastrales, son contexte réglementaire et quelques repères "
               "sur son environnement immobilier.")
_PARA_OFFRE = ("Si vous souhaitez aller plus loin, nous pouvons vous adresser gratuitement une analyse plus "
               "complète de votre terrain : règles d'urbanisme identifiées, contraintes connues, "
               "caractéristiques de la parcelle et données immobilières disponibles autour de celle-ci. "
               "Il vous suffit de nous en faire la demande.")
_PARA_MAJ = ("Les données foncières et réglementaires évoluent dans le temps. Vous pourrez donc demander une "
             "nouvelle analyse ultérieurement afin de disposer d'informations actualisées.")
_PIED = ("Analyse réalisée avec LABUSE, plateforme d'intelligence foncière spécialisée sur La Réunion, pour "
         "le compte de {societe}. Les informations présentées sont issues des données disponibles au moment "
         "de l'analyse et ne constituent ni une autorisation d'urbanisme, ni une offre d'achat, ni un mandat, "
         "ni un conseil juridique.")
_PIED_STOP = ("Vous ne souhaitez plus recevoir de courrier de notre part : écrivez à stop@labuse.immo en "
              "indiquant la référence cadastrale {reference}.")
# CORRECTIFS-1 D2 — droit à l'information (provenance des données + droits RGPD) en pied de courrier.
_PIED_DROITS = ("D'où viennent ces informations et quels sont vos droits : "
                "labuse.immo/confidentialite/#courriers")

# ── OUVERTURES A→E (Vic — ne pas reformuler ; [adresse] manquante → « La parcelle [référence] ») ──
_A = ("La parcelle {situee}, d'une surface cadastrale de {surface} m², est actuellement identifiée comme non "
      "bâtie dans les données disponibles. Elle se situe en zone {zone} du document d'urbanisme en vigueur.")
_B = ("La parcelle {situee} est déjà bâtie. Les données réglementaires en vigueur indiquent qu'elle mérite "
      "néanmoins une analyse complémentaire de ses possibilités d'évolution.")
_C = ("Plusieurs mutations immobilières ont été publiées récemment autour de la parcelle {situee}. Elles "
      "permettent de disposer de repères récents sur l'activité immobilière du secteur : {n} mutations "
      "publiées dans le périmètre analysé sur les {x} dernières années.")
_D = ("La parcelle {situee}, à {commune}, fait partie des biens que nous analysons dans votre secteur. Elle "
      "se situe en zone {zone} du document d'urbanisme en vigueur.")
_E = ("La parcelle {situee}, à {commune}, fait partie des biens que nous analysons dans votre secteur. Nous "
      "avons regroupé plusieurs informations cadastrales, réglementaires et immobilières disponibles à son sujet.")


def _situee(d: dict) -> str:
    """« située [adresse] » si l'adresse existe, sinon « [référence] » (Vic : « La parcelle [référence] »)."""
    return f"située {d['adresse']}" if d.get("adresse") else d["reference"]


def _sql_pm_proprietaire(db, alias: str) -> str:
    """CORRECTION-1 — `pm` = un PROPRIÉTAIRE personne morale (point unique `proprietaire_servi`)."""
    from .proprietaire_servi import sql_pm_proprietaire
    return sql_pm_proprietaire(db, alias)


def _synthese(db, idu: str) -> dict:
    """Faits réels de la parcelle pour l'ouverture + le verso. Défensif : une source absente dégrade
    (zone None, n_mutations 0, risques []) — jamais une exception, jamais une valeur inventée."""
    row = db.execute(text("""
        SELECT p.id, p.idu, p.section, p.numero, p.commune, p.surface_m2, p.contenance_m2,
               (fb.idu IS NOT NULL) AS batie, (pm.idu IS NOT NULL) AS pm
        FROM parcels p
        LEFT JOIN parcel_filtre_bati fb ON fb.idu = p.idu
        LEFT JOIN parcelle_personne_morale pm ON pm.idu = p.idu AND """ + _sql_pm_proprietaire(db, "pm") + """
        WHERE p.idu = :i"""), {"i": idu}).mappings().first()
    reference = idu
    d = {"idu": idu, "reference": idu, "commune": None, "surface": None, "surface_source": None,
         "surface_dessin_m2": None, "contenance_m2": None, "surface_incertaine": False, "batie": False,
         "pm": False, "adresse": None, "zone": None, "zone_document": None, "zone_calibree": False,
         "n_mutations": 0, "x_annees": X_ANNEES_DVF, "risques": []}
    if row:
        # CHASSE-APP-FIX-2 (point 4 R) — la référence cadastrale est dérivée de l'IDU (section +
        # numéro sur 4 chiffres), comme la fiche et le Dossier PDF (« EY 0109 »), plus de
        # `section + numero` bruts qui perdaient les zéros de tête (« EY 109 »). Un propriétaire
        # citait une référence qui n'était pas la sienne (objet, corps, synthèse, opposition RGPD).
        reference = (f"{idu[8:10]} {idu[10:14]}" if len(idu) >= 14
                     else " ".join(x for x in (row["section"], row["numero"]) if x) or idu)
        # CHASSE-DONNEES-FIX-1 (Lot 1) — « surface cadastrale » = la CONTENANCE de l'acte
        # (surface_terrain), plus le dessin brut : le propriétaire lit son acte, pas le ST_Area.
        st = _surface.surface_terrain(row["surface_m2"], row["contenance_m2"])
        d.update(reference=reference, commune=row["commune"], surface=st.valeur,
                 surface_source=st.source, surface_dessin_m2=st.dessin_m2,
                 contenance_m2=st.contenance_m2,
                 surface_incertaine=_surface.surface_incertaine(row["surface_m2"], row["contenance_m2"]),
                 batie=bool(row["batie"]), pm=bool(row["pm"]))
    d["adresse"] = ca.courrier.adresse_ban_parcelle(db, idu)
    # zone PLU + calibration. OPS-3 (B) — la zone est lue par LE lecteur de la fiche
    # (`zone_servie.zone_dominante`, dominante par surface), JAMAIS en direct dans
    # `parcel_zone_plu` : le Courrier doit servir EXACTEMENT la zone de l'écran et des autres
    # documents (gabarit, flash, bilan…). L'écart « courrier-zone-bizone » venait de cette
    # lecture directe, qui divergeait de la dominante sur les parcelles à cheval / nées après
    # la dernière bascule de `parcel_zone_plu`. Le libellé n'est qu'une décoration APPARIÉE à la
    # zone servie (pas une seconde vérité de zone).
    if row:
        try:
            from .faisabilite.zone_servie import zone_dominante
            zs = zone_dominante(db, int(row["id"]))
            if zs.zone:
                d["zone"] = zs.zone
                d["zone_document"] = db.execute(
                    text("SELECT zone_libelle FROM parcel_zone_plu WHERE idu = :i AND zone_lib = :z"),
                    {"i": idu, "z": zs.zone}).scalar()
                from .plu_reglement import resolve_reglement
                rg = resolve_reglement(d["commune"], zs.zone)
                d["zone_calibree"] = bool(rg and rg.get("calibree"))
        except Exception:  # noqa: BLE001 — zone optionnelle
            pass
    # DVF : mutations dans le périmètre sur X ans (secteur actif)
    if row:
        try:
            # CHASSE-FIX-1 (C03) — mutations DISTINCTES (même règle que le bloc voisinage C01),
            # jamais les lignes brutes (1 ligne par parcelle × lot × nature_culture).
            # CHASSE-APP-FIX-2 (point 4 T) — on relève aussi les années MIN/MAX des mutations comptées :
            # la synthèse écrit la PÉRIODE réelle (« sur 2023-2025 ») plutôt que « sur les 3 dernières
            # années » — les ventes DVF s'arrêtent à 2025, « 3 dernières années » laisserait croire 2026.
            _mr = db.execute(text(f"""
                SELECT count(DISTINCT m.id_mutation) AS n,
                       extract(year FROM min(m.date_mutation))::int AS y0,
                       extract(year FROM max(m.date_mutation))::int AS y1
                FROM dvf_mutations_parcelle m
                JOIN parcels pp ON pp.idu = m.id_parcelle
                WHERE ST_DWithin(pp.geom_2975, (SELECT geom_2975 FROM parcels WHERE idu = :i), :r)
                  AND m.date_mutation >= current_date - make_interval(years => :x)"""),
                {"i": idu, "r": RAYON_DVF_M, "x": X_ANNEES_DVF}).mappings().first()
            d["n_mutations"] = int(_mr["n"] or 0)
            if _mr["y0"] and _mr["y1"]:
                d["periode_dvf"] = str(_mr["y0"]) if _mr["y0"] == _mr["y1"] else f"{_mr['y0']}-{_mr['y1']}"
        except Exception:  # noqa: BLE001 — DVF optionnel
            d["n_mutations"] = 0
        # risques CERTAINS (HARD_EXCLUDE des couches d'aléas)
        # CHASSE-DONNEES-FIX-1 (Lot 3, C-07) — la cascade SERVIE (dryrun_cascade_results au run
        # cascade résolu), plus la table legacy `cascade_results` (figée au 2026-06-29) : le courrier
        # affirmait « PPR zone rouge (inconstructible) » alors que la fiche q_v18 ne sert aucun
        # rédhibitoire (PPR-PARTIEL-A recalculé). Même source que la fiche écran.
        try:
            from .bascule_flux import resoudre_cascade_run
            from . import runs as _runs
            _casc = resoudre_cascade_run(db, _runs.current())[0] or _runs.current()
            rows = db.execute(text(
                "SELECT DISTINCT layer_name, detail FROM dryrun_cascade_results "
                "WHERE parcel_id = :pid AND run_label = :run "
                "AND result = 'HARD_EXCLUDE' AND layer_name = ANY(:ls)"),
                {"pid": row["id"], "run": _casc, "ls": list(_RISK_LAYERS)}).mappings().all()
            d["risques"] = [re.sub(r"^(Exclue?|Exclu)\s*:\s*", "", (r["detail"] or r["layer_name"]).strip())
                            for r in rows if (r["detail"] or r["layer_name"])]
        except Exception:  # noqa: BLE001 — risques optionnels
            d["risques"] = []
    return d


def choisir_ouverture(d: dict) -> tuple[str, str]:
    """Une seule ouverture, première applicable dans l'ordre A→E (règles Vic)."""
    situee, commune, zone = _situee(d), d.get("commune") or "votre commune", d.get("zone")
    # FIX-1 (Lot 1) : l'ouverture A affirme une « surface cadastrale de {surface} m² » — on ne la
    # choisit QUE si la surface de terrain est connue ET fiable (sinon le propriétaire lirait une
    # valeur incertaine seule : DV0285 1 m²/117 505 m²). Incertaine → ouverture neutre (B→E).
    if (d.get("pm") and not d.get("batie") and zone
            and d.get("surface") is not None and not d.get("surface_incertaine")):  # A — terrain non bâti (PM)
        return "A", _A.format(situee=situee, surface=d["surface"], zone=zone)
    if d.get("batie") and d.get("zone_calibree"):                          # B — bâtie, zone calibrée
        return "B", _B.format(situee=situee)
    if (d.get("n_mutations") or 0) >= SEUIL_SECTEUR_ACTIF:                  # C — secteur actif
        return "C", _C.format(situee=situee, n=d["n_mutations"], x=d.get("x_annees", X_ANNEES_DVF))
    if zone:                                                               # D — neutre avec zone
        return "D", _D.format(situee=situee, commune=commune, zone=zone)
    return "E", _E.format(situee=situee, commune=commune)                  # E — neutre sans zone


def _telephone(coordonnees: str | None) -> str | None:
    if not coordonnees:
        return None
    m = re.search(r"(0\d[\s.\-]?(?:\d{2}[\s.\-]?){4})", coordonnees)
    return m.group(1).strip() if m else None


#: DOCS-1 (décision Vic) — message de REFUS quand le compte n'a ni société ni nom de signataire : le
#: courrier ne se compose pas « au nom de » rien (et JAMAIS d'une adresse e-mail en guise de nom).
MSG_SANS_NOM = "Renseignez le nom de votre société dans Compte"


class ExpediteurSansNom(ValueError):
    """Le compte n'a aucun nom exploitable (ni raison sociale, ni signataire) — le document refuse."""


def _est_email(s: str | None) -> bool:
    s = (s or "").strip()
    return "@" in s and "." in s.rsplit("@", 1)[-1]


def expediteur_du_compte(marque: dict | None, commune: str | None) -> dict:
    """Signataire du courrier depuis la marque blanche du compte (jamais inventé).

    DOCS-1 (décision Vic) — le courrier est au nom du CLIENT, jamais « LABUSE ». JAMAIS une adresse
    e-mail en guise de nom (le nom de compte est souvent l'e-mail de connexion). On prend la raison
    sociale ; à défaut, le prénom + nom du signataire ; à défaut des deux, le document REFUSE de se
    composer (`ExpediteurSansNom`), avec le message qui dit quoi renseigner."""
    marque = marque or {}
    raison = (marque.get("raison_sociale") or "").strip()
    signataire = (marque.get("signataire") or "").strip()
    if _est_email(raison):
        raison = ""
    if _est_email(signataire):
        signataire = ""
    societe = raison or signataire        # société si renseignée, sinon prénom + nom
    if not societe:
        raise ExpediteurSansNom(MSG_SANS_NOM)
    return {"signataire": signataire or None,
            "societe": societe,
            "raison_sociale": raison or None,
            "commune": commune or None,
            "telephone": _telephone(marque.get("coordonnees"))}


def bloc_signature(exp: dict) -> list[str]:
    """DOCS-1 (décision Vic) — l'identité sous « Cordialement, » : prénom + nom, puis la société
    (jamais deux fois la même ligne quand seul l'un des deux existe)."""
    out: list[str] = []
    if exp.get("signataire"):
        out.append(exp["signataire"])
    if exp.get("raison_sociale") and exp["raison_sociale"] != exp.get("signataire"):
        out.append(exp["raison_sociale"])
    elif not exp.get("signataire"):
        out.append(exp["societe"])
    return out


def _signature(exp: dict) -> str:
    """« Cette étude vous est offerte par [Prénom Nom], [société], qui intervient à [commune]. Il est
    joignable au [téléphone]… » — clauses absentes retirées proprement (jamais un [champ] vide)."""
    # RECETTE-OUTILS-1 (point 46) — « Cette étude … » → « Cette synthèse … » (le courrier EST la
    # synthèse ; l'Étude de faisabilité, elle, est proposée gratuitement par ailleurs) + virgule avant
    # « qui intervient … ».
    par = f"{exp['signataire']}, {exp['societe']}" if exp.get("signataire") else exp["societe"]
    ou = f", qui intervient à {exp['commune']}" if exp.get("commune") else ""
    s = f"Cette synthèse vous est offerte par {par}{ou}."
    if exp.get("telephone"):
        s += f" Il est joignable au {exp['telephone']} si vous souhaitez échanger au sujet de votre bien."
    s += " Cette démarche ne vous engage à rien."
    return s


def composer(db, idu: str, *, resolution: dict, marque: dict | None = None) -> dict:
    """Compose le courrier COMPLET (recto + verso) pour une parcelle et un compte émetteur.

    Retourne {recto, verso, ouverture, reference, situee, expediteur, synthese}. Le recto est le
    texte prêt à imprimer (objet + phrase d'entrée éventuelle + corps + signature) ; `verso` est la
    liste de lignes de la synthèse. Aucun placeholder {…} ne subsiste (garde de dépôt Lot 3)."""
    # CHASSE-DONNEES-FIX-1 (Lot 2) — parcelle disparue du cadastre : refus de composer (point unique
    # qui protège l'aperçu /composer ET le PDF /pdf). Jamais une donnée servie sur une disparue.
    from . import cadastre_disparue as _cd
    _disp = _cd.info_disparue(db, idu)
    if _disp:
        _ph = _cd.phrase_disparue(_disp)
        return {"recto": _ph, "verso": [_ph], "ouverture": None, "reference": idu,
                "situee": idu, "expediteur": expediteur_du_compte(marque, _disp.get("commune")),
                "synthese": {"idu": idu, "disparue": True}}
    d = _synthese(db, idu)
    # DOCS-1 (décision Vic) — sans nom exploitable (ni société ni signataire ; jamais l'e-mail),
    # le courrier REFUSE de se composer et dit quoi renseigner — jamais un « au nom de l'expéditeur ».
    try:
        exp = expediteur_du_compte(marque, d.get("commune"))
    except ExpediteurSansNom as _e:
        return {"recto": str(_e), "verso": [str(_e)], "ouverture": None,
                "reference": d["reference"], "situee": idu,
                "expediteur": {"societe": "", "signataire": None, "commune": d.get("commune"),
                               "telephone": None},
                "synthese": {"idu": idu, "sans_nom": True}}
    ref, commune = d["reference"], d.get("commune") or ""
    _code, ouv = choisir_ouverture(d)

    lignes = [f"Objet : Votre parcelle {ref}, à {commune}", ""]
    if resolution.get("type") == "occupant":     # phrase d'entrée UNIQUEMENT pour les plis « à l'occupant »
        lignes += [_PHRASE_OCCUPANT.format(reference=ref), ""]
    lignes += ["Madame, Monsieur,", "", _INTRO.format(societe=exp["societe"]), "", ouv, "",
               _PARA_VERSO, "", _PARA_OFFRE, "", _PARA_MAJ, "", _signature(exp), "",
               # DOCS-1 (décision Vic) — l'identité (prénom, nom, société) vient SOUS « Cordialement, ».
               "Cordialement,", "", *bloc_signature(exp)]
    recto = "\n".join(lignes)

    verso = composer_verso(d)
    return {"recto": recto, "verso": verso, "ouverture": _code, "reference": ref,
            "expediteur": exp, "synthese": d}


def composer_verso(d: dict) -> list[str]:
    """Synthèse verso — faits seulement, JAMAIS une valeur du terrain (Vic)."""
    lignes: list[str] = ["Synthèse de la parcelle"]
    id_lignes = [("Référence cadastrale", d.get("reference")),
                 ("Commune", d.get("commune")),
                 ("Adresse", d.get("adresse"))]
    lignes += [f"{k} : {v}" for k, v in id_lignes if v]
    # FIX-1 (Lot 1) — « Surface cadastrale » UNIQUEMENT si c'est la contenance ; incertaine → les deux
    # chiffres + réserve, jamais une surface seule (source unique _surface.phrase_surface).
    if d.get("surface") is not None or d.get("surface_dessin_m2") is not None:
        lignes.append(_surface.phrase_surface(d.get("surface_dessin_m2"), d.get("contenance_m2")))
    if d.get("zone"):
        doc = d.get("zone_document")
        doc_txt = f" — {doc}" if doc and doc.strip() and doc.strip() != d["zone"] else ""
        # DOCS-1 (décision Vic) — « règles calibrées » est un mot de cuisine interne : le courrier
        # cite la zone et son document, jamais l'état du calibrage LABUSE.
        lignes.append(f"Zone d'urbanisme : {d['zone']}{doc_txt}")
    if d.get("risques"):
        lignes.append("Contraintes connues : " + " ; ".join(d["risques"][:4]))
    if (d.get("n_mutations") or 0) > 0:
        # CHASSE-APP-FIX-2 (point 4 T) — période RÉELLE des ventes (« sur 2023-2025 ») ; repli sur
        # « les X dernières années » si on n'a pas les bornes (cas sans mutation géo-datée).
        periode = (f"sur {d['periode_dvf']}" if d.get("periode_dvf")
                   else f"sur les {d.get('x_annees', X_ANNEES_DVF)} dernières années")
        # RECETTE-OUTILS-1 (point 46) — accord réel : « 1 mutation publiée » / « 9 mutations publiées »
        # (plus de « mutation(s) publiée(s) »).
        _nm = d['n_mutations']
        _mot = "mutation publiée" if _nm == 1 else "mutations publiées"
        lignes.append(f"Environnement immobilier : {_nm} {_mot} "
                      f"dans le périmètre analysé {periode}.")
    return lignes
