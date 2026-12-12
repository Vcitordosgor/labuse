"""EXPORTS-2 lot 1 — LE BUILDER UNIQUE : un document = une suite de blocs du catalogue. Le
builder réunit les ids de tous les blocs, appelle la collecte UNE fois, passe les Valeur aux
blocs (purs), assemble le HTML avec le cartouche @page, rend le PDF (WeasyPrint) et archive les
Valeur lues à côté du PDF. Les cinq documents (lots 2-7) ne sont que des listes de blocs ici.

Le lot 1 câble le Dossier partiel (page de garde + section 1) pour prouver la chaîne de bout en
bout sur les quatre témoins ; les lots 2-7 ajoutent les blocs.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, date

from ..registre.valeur import Valeur
from ..tz import today_reunion   # FIX-ORFEVRE-1 pt 3 (ORF-17/D-13) — « généré le » au jour Réunion
from . import archive, numeros

# ORF-19 (FIX-ORFEVRE-1) — les best-effort du builder restent (jamais un 500 sur un document client),
# mais un échec N'EST PLUS MUET : chaque repli se dit en warning (un bug de code ne doit pas être
# indistinguable d'une vraie absence de donnée).
log = logging.getLogger("labuse.exports.builder")


def donnees_a_jour_au(db=None) -> str | None:
    """EXPORTS-DA-FIX-1 — LA date « données à jour au » (source unique : couverture du Dossier ET en-tête
    commun de tous les documents) : la plus récente entre la bascule du run servi (manifeste) et la
    dernière synchronisation d'une source (Sitadel, DVF…). Lecture seule ; None si rien n'est lisible."""
    au = _donnees_labuse_au()
    try:
        from sqlalchemy import text as _t
        if db is None:
            from ..db import session_scope
            with session_scope() as _db:
                _sync = _db.execute(_t("SELECT max(last_sync_at)::date FROM data_sources")).scalar()
        else:
            _sync = db.execute(_t("SELECT max(last_sync_at)::date FROM data_sources")).scalar()
        if _sync:
            _au_d = datetime.strptime(au, "%d/%m/%Y").date() if au and len(au) == 10 else None
            if _au_d is None or _sync > _au_d:
                au = f"{_sync:%d/%m/%Y}"
    except Exception:  # noqa: BLE001 — date best-effort, jamais un bloqueur
        if db is not None:
            getattr(db, "rollback", lambda: None)()
    return au


def _donnees_labuse_au() -> str | None:
    """CHASSE-DONNEES-FIX-1 (suite 2c, C-36) — « Données LABUSE au » = date de la DONNÉE servie (la
    dernière bascule du run servi, config/served_manifest.json `promoted_at`), PAS la date de
    génération du PDF. None si le manifeste est illisible (le builder retombe alors sur la date du
    jour, comportement historique)."""
    try:
        import json
        import pathlib
        racine = pathlib.Path(__file__).resolve().parents[3]   # src/labuse/exports/builder.py → racine
        m = json.loads((racine / "config" / "served_manifest.json").read_text())
        p = (m.get("promoted_at") or "")[:10]   # 'YYYY-MM-DD'
        if len(p) == 10:
            a, mo, d = p.split("-")
            return f"{d}/{mo}/{a}"
    except Exception as exc:  # noqa: BLE001 — jamais bloquant, mais DIT (ORF-19)
        import logging
        logging.getLogger("labuse.exports.builder").warning(
            "served_manifest.json illisible (%s) — « Données LABUSE au » retombe sur la date du jour", exc)
        return None
    return None
# EXPORTS-REBRANCHEMENT-1 lot 1 — le Dossier miroir ne consomme plus les anciens blocs de
# section ; reste le bloc-document Apporteur et la clôture (sources). DOCS-1 : le document
# builder-exports « financier » est supprimé (le seul Bilan est l'écran Bilan, api/bilan.py).
from .blocs import apporteur
from .registre_fmt import fmt_m2, groupe
from .rendu import Cartouche, esc, esc_noms, page_html, render_pdf

MODELE_VERSION = "3.0"   # EXPORTS-REBRANCHEMENT — le Dossier miroir de la fiche (v4)


class DocumentNonEtablissable(Exception):
    """RECETTE-5 (V18b) — levée quand un document ne peut PAS être établi faute d'éléments
    indispensables (ex. le Financier sans prix de sortie / régime de TVA / programme constructible).
    Le document ne se génère PAS ; la route la traduit en 422 + la liste des manques, et l'écran dit
    lesquels manquent — plutôt que d'imprimer trois pages de tableau « non chiffré »."""
    def __init__(self, manques: list[dict]):
        self.manques = manques
        super().__init__("document non établissable : " + ", ".join(m["libelle"] for m in manques))

#: libellé et sous-titre de chaque document (page de garde).
_LABEL = {
    "dossier": ("Dossier parcelle", "Ce que cette parcelle est, ce qu'elle porte, ce que le règlement y permet."),
    "flash": ("Rapport Flash", "Ce que cette parcelle est, ce qu'elle porte, ce que le règlement y permet."),
    # DOCS-1 (décision Vic) — le document builder-exports « financier » est supprimé : le seul Bilan
    # de l'app est l'écran Bilan (api/bilan.py, /bilan/{idu}.pdf), moteur/ratios/Excel propres.
    "apporteur": ("Note apporteur", ""),   # FIX-NU3-2 (M-T09) — « Note apporteur » (plus d'anglicisme « Brief »), écran==PDF
    # DOCS-1 (Lot C) — les 3 nouveaux documents (miroirs des outils Gabarit, Comparer, Étude de zone).
    "gabarit": ("Gabarit", "L'enveloppe réglementaire de la parcelle : zone d'implantation, plafond d'emprise, hauteur."),
    "comparatif": ("Comparatif", "Deux à trois parcelles côte à côte, sur les lignes de Comparer."),
    "etude-zone": ("Étude de zone", "Le territoire autour de la parcelle, dans le rayon choisi."),
    # RETOUCHES-1129 (E, n° 44) — miroir de l'outil Assemblage (mêmes chiffres que l'écran).
    "assemblage": ("Assemblage", "Des parcelles voisines réunies, lues comme une seule assiette."),
  # ANNONCE-3 — miroir de l'outil « Analyser une annonce » : une adresse (rapport parcelle) ou un lien
  # d'annonce (rapport commune). Même source que l'écran ; aucun moteur neuf. ANNONCE-3-FIX : pas de
  # sous-titre (redondant avec le wordmark+titre ; la place va au contenu pour tenir sur une page).
  # RECETTE-4 — titre PDF renommé « Estimer un bien » (clé interne analyse-annonce inchangée).
  "analyse-annonce": ("Estimer un bien", ""),
}


def titre_document(document: str) -> str:
    """RECETTE-5 (V17) — le titre humain d'un document (page de garde) — point unique, réutilisé
    pour le nom de fichier téléchargé (« Bilan — FI-….pdf »)."""
    return _LABEL.get(document, (document, ""))[0]

# NU5-FIX-1 (B-F2 / B-F4) — AVERTISSEMENT JURIDIQUE UNIQUE, servi en pied de CHAQUE document (il
# manquait sur l'Étude de zone et le Comparatif ; la formule « ni garantie de constructibilité »
# n'était écrite nulle part). Point de vérité unique concaténé à chaque pied spécifique.
# DOCS-DA-1 (V11, arbitrage Vic / maquette) — le pied tient sur UNE SEULE LIGNE, IDENTIQUE pour TOUS
# les documents : à gauche cette mention, à droite la pagination. SANS date (la date de la donnée ne
# vit qu'en COUVERTURE, « Données à jour au »), SANS « Généré via LABUSE ». Les mentions propres à un
# document (confidentialité de l'Apporteur, attribution de l'Estimer) vivent dans le CORPS, pas au pied.
from .rendu import FOOT_LIGNE as _FOOT_LIGNE
from .rendu import entete_marque
_CLAUSE_JURIDIQUE = _FOOT_LIGNE   # alias conservé (lecteurs éventuels)
_FOOT = {d: _FOOT_LIGNE for d in
         ("dossier", "flash", "apporteur", "gabarit", "comparatif", "etude-zone", "analyse-annonce", "assemblage")}

#: composition de chaque document. EXPORTS-REBRANCHEMENT-1 lot 1 : le Dossier n'est PLUS une
#: suite de blocs — il est le MIROIR des déclarations de la fiche (exports/miroir.py, 11
#: sections de declarations/fiche/sections.yaml) + la clôture Sources/limites. Le Flash EST le
#: Dossier (un nom commercial, pas un document : rendu identique, même numéro DP).
#: RECETTE-3 (T2, décision Vic) — le document Résumé est SUPPRIMÉ (route, builder, bloc, bouton).
_MIROIR = "miroir"
DOCUMENTS: dict[str, object] = {
    "dossier": _MIROIR,
    "flash": _MIROIR,
    "apporteur": [apporteur],
}

#: documents servis avec un contexte (au-delà des Valeur) : Apporteur (émetteur, dates, blocs
#: adaptatifs). Le bloc reçoit rendu(valeurs, ctx).
_AVEC_CONTEXTE = {"apporteur"}


@dataclass(frozen=True)
class ResultatDoc:
    html: str
    valeurs: dict[str, Valeur]
    numero: str
    cartouche: Cartouche
    #: RECETTE-7 lot 0 (Z5) — le contexte Financier/Apporteur (bilan dérivé, voisines, adresse)
    #: est porté ici pour que le crible de provenance rattache aussi SES nombres au registre.
    contexte: dict | None = None


#: documents « au fil » (pas de page de garde pleine) : en-tête compact.
#: L'Apporteur rend son propre en-tête (confidentiel + « Un terrain à sonder ») → aucun en-tête ici.
_COVER_COMPACTE: set[str] = set()
_COVER_AUCUNE = {"apporteur"}


def _entete_compacte(document: str, idu: str, fiche: dict, numero: str, jour: date,
                     valeurs: dict[str, Valeur]) -> str:
    """En-tête compact (Résumé / Apporteur) : marque + adresse + une ligne d'identité. Pas de
    page de garde, pas de cartouche-tableau (l'IDU entier vit dans cette ligne et au @page)."""
    label, _ = _LABEL.get(document, (document, ""))
    adresse = fiche.get("adresse") or ""
    surf = valeurs.get("surface_parcelle_m2")
    zone = valeurs.get("zone_plu_famille")
    bits = [esc(idu)]
    if surf is not None:
        bits.append(fmt_m2(surf.valeur))
    if zone is not None:
        bits.append(f"zone {esc(zone.valeur)}")
    bits += [esc(numero), f"{jour:%d/%m/%Y}"]
    # RECETTE-8 W21 — l'en-tête compact du Financier mettait l'adresse dans un h1 à 24 pt : elle
    # cassait au milieu, entre le code postal et la commune (« …97417 / Saint-Denis »). On la sert
    # dans une classe DÉDIÉE plus petite (16 pt) ET on LIE le code postal à la commune par une
    # espace insécable U+00A0 (qui s'extrait proprement en espace, contrairement à U+2011 — F2) :
    # « 97417 Saint-Denis » ne se scinde plus (E7 gardant déjà « Saint-Denis » insécable).
    import re as _re
    adr = _re.sub(r"(\b\d{5})\s+", lambda m: m.group(1) + " ", esc_noms(adresse or label))
    return (entete_marque(label) +
            f'<h1 class="addr-compacte">{adr}</h1>'
            f'<p class="idu">{" · ".join(bits)}</p>')


def _cover(document: str, idu: str, fiche: dict, numero: str, jour: date,
           valeurs: dict[str, Valeur]) -> str:
    if document in _COVER_AUCUNE:
        return ""      # le bloc rend son propre en-tête (Apporteur)
    if document in _COVER_COMPACTE:
        return _entete_compacte(document, idu, fiche, numero, jour, valeurs)
    label, subtitle = _LABEL.get(document, (document, ""))
    adresse = fiche.get("adresse") or ""
    commune = fiche.get("commune") or ""
    surf = valeurs.get("surface_parcelle_m2")
    contenance = fmt_m2(surf.valeur) if surf is not None else '<span class="none">non chiffré</span>'
    # NU5-FIX-1 (B-F6) — surface INCERTAINE (plan et cadastre discordants) : le qualifier est servi
    # À CÔTÉ du chiffre de tête (plus seulement enfoui p. ~13), pour qu'un lecteur qui survole ne lise
    # pas « 1 m² » comme un fait établi.
    if fiche.get("surface_incertaine"):
        contenance += (' <span class="chip e">surface incertaine</span>'
                       '<br><span class="none" style="font-size:8pt">le plan et le cadastre ne '
                       'concordent pas — chiffre à confirmer</span>')
    return (
        '<div class="cover">' +
        entete_marque(label) +
        f'<h1>{esc(label)}</h1>'
        + (f'<p class="subtitle">{esc(subtitle)}</p>' if subtitle else "")
        + (f'<p class="address">{esc_noms(adresse)}</p>' if adresse else "")   # E7 (Saint-Denis)
        + f'<p class="idu">{esc(idu)}{(" · " + esc_noms(commune)) if commune else ""}</p>'
        + '<table class="cartouche">'
        f'<tr><td>N° de rapport</td><td>{esc(numero)}</td></tr>'
        f'<tr><td>Généré le</td><td>{jour:%d/%m/%Y}</td></tr>'
        f'<tr><td>Contenance cadastrale</td><td>{contenance}</td></tr>'
        f'<tr><td>Modèle de document</td><td>{MODELE_VERSION}</td></tr>'
        '</table>'
        '<p class="notice">Chaque donnée porte sa nature : '
        '<span class="chip s">sourcé</span> vient d\'une source publique · '
        '<span class="chip e">estimé</span> est un calcul LABUSE · '
        '<span class="chip d">dérivé</span> est déduit d\'une autre donnée · '
        '<span class="chip p">projet</span> a été saisi par vous. Une donnée absente est dite '
        'absente : ce document n\'imprime jamais un zéro pour une valeur qu\'il ne connaît pas.</p>'
        '</div>'
    )


def _emetteur(db, compte_id: int | None) -> dict | None:
    """RECETTE-12 E1 — l'émetteur du brief = le compte de l'utilisateur (NON anonyme : refus Vic
    05/09). Nom (marque.raison_sociale sinon comptes.nom) + coordonnées (marque.coordonnees, qui porte
    le téléphone) + e-mail (utilisateurs). Best-effort : rien de servable → None."""
    if not compte_id:
        return None
    import json

    from sqlalchemy import text
    try:
        row = db.execute(text("SELECT nom, marque FROM comptes WHERE id = :i"),
                         {"i": compte_id}).mappings().first()
    except Exception as exc:  # noqa: BLE001 — colonne/table absente (base de test) : émetteur non servi
        log.warning("émetteur du brief non servi (compte %s) : %s — bloc émetteur omis (ORF-19)",
                    compte_id, exc)
        return None
    if not row:
        return None
    marque = row.get("marque") or {}
    if isinstance(marque, str):
        try:
            marque = json.loads(marque)
        except Exception:  # noqa: BLE001
            marque = {}
    # DOCS-1 (décision Vic) — le NOM de l'émetteur = société, à défaut prénom + nom (signataire) ;
    # JAMAIS une adresse e-mail (le nom de compte est souvent l'e-mail de connexion). L'e-mail reste
    # servi À PART, comme coordonnée de contact, jamais comme identité.
    from ..courrier_compose import _est_email
    _raison = (marque.get("raison_sociale") or "").strip()
    _sign = (marque.get("signataire") or "").strip()
    _comptenom = (row.get("nom") or "").strip()
    nom = next((x for x in (_raison, _sign, _comptenom) if x and not _est_email(x)), None)
    coord = (marque.get("coordonnees") or "").strip() or None
    email = None
    try:
        email = db.execute(text("SELECT email FROM utilisateurs WHERE compte_id = :i ORDER BY id LIMIT 1"),
                           {"i": compte_id}).scalar()
    except Exception:  # noqa: BLE001
        email = None
    if not (nom or coord or email):
        return None
    return {"nom": nom, "coordonnees": coord, "email": email}


def _ref_courte(idu: str) -> str:
    """Référence cadastrale courte lisible (« CY 0044 ») depuis l'IDU (section + numéro)."""
    return f"{idu[8:10]} {idu[10:14]}" if len(idu) >= 14 else idu


def _apporteur_voisines(db, idu: str) -> dict:
    """RECETTE-3 (T1) — parcelles voisines du MÊME propriétaire (feature Blocs fonciers) : pour la
    ligne « À côté » du coup d'œil ET l'overlay du plan de situation. Vide si la parcelle n'est
    dans aucun bloc (propriétaire non morale, parcelle isolée…)."""
    from sqlalchemy import text
    try:
        rows = db.execute(text(
            # CONTENANCE-1 (Lot B) : surface des voisines du bloc = terrain (contenance si présente,
            # sinon le dessin stocké sur le membre). Jointure parcels pour la contenance.
            """WITH b AS (SELECT bloc_id FROM parcel_bloc_membres WHERE idu = :idu LIMIT 1)
               SELECT m.idu, COALESCE(p.contenance_m2, m.surface_m2) AS surface_m2
               FROM parcel_bloc_membres m JOIN b ON b.bloc_id = m.bloc_id
               LEFT JOIN parcels p ON p.idu = m.idu
               WHERE m.idu <> :idu ORDER BY COALESCE(p.contenance_m2, m.surface_m2) DESC NULLS LAST, m.idu"""),
            {"idu": idu}).mappings().all()
    except Exception as exc:  # noqa: BLE001 — table absente / base de test : pas de voisines, jamais d'erreur
        log.warning("voisines du bloc non servies (%s) : %s — document rendu sans voisines (ORF-19)",
                    idu, exc)
        return {"n": 0, "membres": [], "surface_totale_m2": None}
    membres = [{"idu": r["idu"], "ref": _ref_courte(r["idu"]),
                "surface_m2": round(r["surface_m2"]) if r["surface_m2"] else None} for r in rows]
    total = sum(m["surface_m2"] or 0 for m in membres) or None
    return {"n": len(membres), "membres": membres, "surface_totale_m2": total}


def _plan_situation_html(db, idu: str) -> str:
    """EXPORTS-REBRANCHEMENT-2 lot 1 — le plan de situation en fragment HTML `.plan`, MÊME composant
    que l'Apporteur (ortho IGN + contour + voisines du même propriétaire). Utilisé par le §1 du
    Dossier. Best-effort : réseau/géométrie absents → cadre neutre légendé (jamais d'erreur)."""
    from .rendu import esc
    try:
        voisines = _apporteur_voisines(db, idu)
        plan = _apporteur_plan(db, idu, voisines)
    except Exception:  # noqa: BLE001 — le plan est un plus, jamais un bloqueur du Dossier
        plan = None
    if plan and plan.get("img"):
        cap = esc(plan.get("attribution") or "")
        legende = ("Plan de situation — la parcelle (contour) et ses voisines"
                   + (f" · {cap}" if cap else ""))
        return (f'<div class="plan" data-quoi="parcelle_geometrie">'
                f'<img src="{plan["img"]}" alt="Plan de situation">'
                f'<div class="cap">{legende}</div></div>')
    return ('<div class="plan" data-quoi="parcelle_geometrie"><div class="ph">'
            'Plan de situation — la parcelle et ses voisines '
            '(fond cartographique momentanément indisponible)</div></div>')


def _apporteur_plan(db, idu: str, voisines: dict) -> dict | None:
    """RECETTE-3 (T1) — plan de situation : ortho IGN + contour de la parcelle (mint) et overlay des
    voisines du même propriétaire. Réutilise `plan_ortho` (point d'appel unique des tuiles). Réseau
    indisponible / parcelle sans géométrie → None (le brief imprime un cadre neutre, jamais d'erreur)."""
    from sqlalchemy import text
    try:
        gj = db.execute(text("SELECT ST_AsGeoJSON(geom) FROM parcels WHERE idu = :idu"), {"idu": idu}).scalar()
    except Exception as exc:  # noqa: BLE001
        log.warning("géométrie de %s illisible pour le plan de situation : %s — cadre neutre (ORF-19)",
                    idu, exc)
        return None
    if not gj:
        return None
    extra = None
    ids = [m["idu"] for m in (voisines or {}).get("membres", [])]
    if ids:
        try:
            extra = db.execute(text("SELECT ST_AsGeoJSON(ST_Collect(geom)) FROM parcels WHERE idu = ANY(:ids)"),
                               {"ids": ids}).scalar()
        except Exception:  # noqa: BLE001
            extra = None
    try:
        from ..api.plan_situation import plan_ortho
        from ..flash.report import storage_dir
        # EXPORTS-FIX-1 F3 — le plan se CALE sur la parcelle : zoom auto (plus de « −1 » qui la
        # rétrécissait) et plafond relevé à 19 (max ortho IGN) pour qu'une petite parcelle (479 m²)
        # ne reste pas un point. Même appel pour le Dossier (§1) et l'Apporteur.
        res = plan_ortho(gj, cache_dir=storage_dir() / "tiles", extra_geojson=extra,
                         zoom_delta=0, zoom_max=19)
    except Exception as exc:  # noqa: BLE001 — la carte est un plus, jamais un bloqueur du document
        log.warning("plan de situation de %s non rendu : %s — cadre neutre (ORF-19)", idu, exc)
        return None
    if not res.get("ok"):
        return None
    import base64
    return {"img": "data:image/jpeg;base64," + base64.b64encode(res["jpeg"]).decode(),
            "attribution": res.get("attribution")}


def _apporteur_contexte(db, idu: str, fiche: dict, jour: date, compte_id: int | None) -> dict:
    """Contexte de l'Apporteur : émetteur (compte), dates d'émission/validité (90 j), les drapeaux
    des blocs adaptatifs (bâti / personne morale / usage industriel proche), les voisines du même
    propriétaire et le plan de situation (RECETTE-3 T1)."""
    import json
    from datetime import timedelta
    lb = fiche.get("le_bien") or {}
    pm = fiche.get("proprietaire_moral")
    # RECETTE-11 D7 — l'ICPE proche vient du MÊME MOTEUR que le Dossier (la cascade `lines`), pas d'un
    # « ICPE » trouvé dans le JSON (qui fuyait le seul NOM de la source du catalogue : faux positif).
    # Signalée seulement si la cascade la RELÈVE (result ≠ PASS), avec sa description/distance.
    _icpe = next((l for l in (fiche.get("lines") or [])
                  if isinstance(l, dict) and l.get("layer") == "icpe"), None)
    industriel = bool(_icpe and _icpe.get("result") not in (None, "PASS"))
    icpe_detail = _icpe.get("detail") if industriel else None
    voisines = _apporteur_voisines(db, idu)
    # EXPORTS-REBRANCHEMENT-2 lot 3 — les DRAPEAUX D'OBSERVATION du §6 « Le terrain, vu sur place » :
    # une question n'est imprimée que si la couche TOUCHE la parcelle (même moteur que le Dossier, la
    # cascade `lines` + les aléas). L'apporteur observe ce que le foncier signale, jamais une liste vide.
    _lines = [l for l in (fiche.get("lines") or []) if isinstance(l, dict)]
    def _releve(layer: str) -> bool:
        return any(l.get("layer") == layer and l.get("result") not in (None, "PASS") for l in _lines)
    # DOCS-COHERENCE-1 (C2) — un SOFT_FLAG (ex. TRI : territoire de GESTION du risque inondation, large
    # périmètre) n'est PAS un aléa d'eau à la parcelle : il ne doit pas, à lui seul, déclencher la
    # question « Traces d'eau » (BY0083 : TRI SOFT_FLAG, aucun aléa d'eau → question retirée).
    def _releve_ferme(layer: str) -> bool:
        return any(l.get("layer") == layer and l.get("result") not in (None, "PASS", "SOFT_FLAG") for l in _lines)
    _aleas = (fiche.get("aleas") or {}).get("liste") or []
    # EXPORTS-FIX-1 E3 — on regarde la nature ET le libellé (l'ancien « nature or libelle » s'arrêtait
    # à la nature « PPR — zone bleue » et manquait « …inondation… » du libellé → P1, qui a un PPR
    # inondation, n'avait pas la question d'eau et se retrouvait identique à P2).
    obs_eau = (_releve_ferme("ravine") or _releve_ferme("zone_humide") or _releve_ferme("tri_zone")
               or _releve_ferme("dpf")
               or any(isinstance(a, dict) and any(
                      k in ((a.get("nature") or "") + " " + (a.get("libelle") or "")).lower()
                      for k in ("inond", "submers", "ravine", "humide")) for a in _aleas))
    # CHIRURGICAL-FIX-1 (LOT H pt2) — on DISTINGUE un inventaire de pollution RELEVÉ (sol pollué /
    # casias) d'une simple ICPE à proximité : sans inventaire, on ne parle pas d'« ancien site
    # industriel / sol pollué » (la fiche ne relève rien dans les inventaires) — juste « installation
    # classée à proximité ». `obs_pollution` (= pose la question d'observation) reste l'union des deux.
    pollution_inventaire = bool(_releve("sol_pollue") or _releve("casias"))
    obs_pollution = industriel or pollution_inventaire
    # DOCS-COHERENCE-1 (C2) — question « Mouvements de sol » quand un aléa de mouvement de terrain est
    # relevé (au lieu de la question d'eau, qui ne concerne que inondation/ravine/zone humide).
    obs_mouvement = (_releve("mouvement_terrain") or any(
        isinstance(a, dict) and any(k in ((a.get("nature") or "") + " " + (a.get("libelle") or "")).lower()
                                    for k in ("mouvement", "glissement", "retrait", "gonflement", "argile"))
        for a in _aleas))
    return {
        "idu": idu, "adresse": fiche.get("adresse") or "", "emetteur": _emetteur(db, compte_id),
        "emission": f"{jour:%d/%m/%Y}", "validite": f"{jour + timedelta(days=90):%d/%m/%Y}",
        "is_bati": bool(lb.get("nb_batiments") or lb.get("emprise_batie_m2")),
        "is_pm": isinstance(pm, dict) and bool(pm),
        "industriel_proche": industriel,
        # §6 — questions d'observation conditionnelles (imprimées si la couche touche). DOC-APPORTEUR-017 :
        # la ligne HTA/HTB (< 50 m) n'a AUCUNE couche fiable dans le socle → le drapeau `obs_ligne_ht`
        # (toujours False) et sa question morte ont été retirés (cf. blocs/apporteur.py §6).
        "obs_eau": obs_eau, "obs_mouvement": obs_mouvement, "obs_pollution": obs_pollution,
        "pollution_inventaire": pollution_inventaire,   # CHIRURGICAL-FIX-1 (LOT H pt2)
        "icpe_detail": icpe_detail,   # RECETTE-11 D7 — description/distance de l'ICPE relevée
        "voisines": voisines,
        "plan": _apporteur_plan(db, idu, voisines),
    }


def _signature_valeurs(valeurs: dict) -> str:
    """CHIRURGICAL-FIX-1 (LOT I pt4) — signature STABLE du contenu servi (les Valeur), pour discriminer
    deux versions d'un document le même jour. Déterministe (tri par id) ; même données → même clé."""
    return "|".join(f"{k}={getattr(valeurs[k], 'valeur', None)!r}" for k in sorted(valeurs))


import re as _re_sig  # noqa: E402


def _signature_contenu(corps: str) -> str:
    """CHIRURGICAL-FIX-1 (LOT J pt4) — signature du CONTENU RÉELLEMENT RENDU (le corps HTML, numéro mis
    à part). Deux documents dont le contenu AFFICHÉ diffère ne peuvent pas recevoir le même numéro ; une
    génération à l'identique garde le même numéro. On retire d'abord les éléments VISUELS volatils (cartes
    SVG, images encodées en base64) pour que deux rendus identiques du même contenu restent stables."""
    t = _re_sig.sub(r"<svg\b[^>]*>.*?</svg>", "", corps, flags=_re_sig.S)
    t = _re_sig.sub(r"data:image/[^\"')\s]+", "", t)
    return hashlib.sha1(t.encode("utf-8")).hexdigest()


#: jeton substitué par le vrai numéro une fois le corps rendu (sert à calculer la signature du contenu).
_NUMERO_PLACEHOLDER = "\x00§NUMERO§\x00"


def _prix_ancien_dossier(db, idu: str, fiche: dict) -> dict:
    """Pour un type identifié, reprendre la sélection locale du tiroir Marché."""
    from ..faisabilite.bilan import reference_locale
    from ..pige.signaux import SEUIL_REF_LOCAL

    ancien = fiche.get("prix_ancien") or {}
    libelle = ancien.get("type_prix") or ""
    if libelle.startswith("maison"):
        type_bien = "maison"
    elif libelle.startswith("appartement"):
        type_bien = "appartement"
    else:
        return ancien
    ref = reference_locale(db, idu, type_bien, seuil=SEUIL_REF_LOCAL, return_echantillon=True)
    if ref is None:
        return {"type_prix": type_bien, "n": ancien.get("n"), "n_exclus": ancien.get("n_exclus"),
                "commune_fallback": ancien.get("commune_fallback"), "radius_m": ancien.get("radius_m")}
    distribution = ref["distribution"]
    bornes = distribution["apres"]
    return {**ancien, "type_bien": type_bien, "type_prix": type_bien, "n": ref["n"],
            "median": round(ref["eur_m2"]), "q1": ref["q1"], "q3": ref["q3"],
            "min": bornes["min"], "max": bornes["max"], "periode": ref["periode"],
            "radius_m": ref["rayon_m"], "commune_fallback": False,
            "n_exclus": distribution["n_exclus_extremes"]}


def construire(db, idu: str, document: str = "dossier", *, fiche: dict | None = None,
               jour: date | None = None, compte_id: int | None = None) -> ResultatDoc:
    """Assemble le HTML complet d'un document et les Valeur lues (pour l'archive). Pour le Financier,
    `compte_id` sert à charger le questionnaire persisté du porteur."""
    from .robinet_fiche import EXTRACTEURS, collecte
    if document not in DOCUMENTS:
        raise ValueError(f"document inconnu : {document!r} (câblé : {sorted(DOCUMENTS)})")
    j = jour or today_reunion()
    f = fiche or {}
    # EXPORTS-REBRANCHEMENT-1 lot 1 — Flash = Dossier (nom commercial) : rendu, libellé et
    # NUMÉRO identiques (preuve : pdftotext diff vide). L'entrée « flash » reste acceptée
    # (facturation _flash_fulfill), le document rendu est LE Dossier.
    document = "dossier" if document == "flash" else document
    if DOCUMENTS[document] == _MIROIR:
        from . import miroir
        f = {**f, "prix_ancien": _prix_ancien_dossier(db, idu, f)}
        ids = sorted(ids_m for ids_m in miroir.ids_declares() | {"run_label_servi"}
                     if ids_m in EXTRACTEURS)
        valeurs = collecte(db, idu, ids, fiche=f)
        label, _st = _LABEL["dossier"]
        adresse = f.get("adresse") or ""
        au = f.get("donnees_labuse_au") or donnees_a_jour_au(db) or f"{j:%d/%m/%Y}"
        # EXPORTS-FIX-4 (E11) — « données à jour au » = la date RÉELLE de la donnée la plus récente
        # (donnees_a_jour_au : source UNIQUE, la même que l'en-tête commun des autres documents) ;
        # et la fenêtre DVF réelle (bornes des ventes chargées), plus « 2014-2025 » figé.
        try:
            from sqlalchemy import text as _t
            _b = db.execute(_t("SELECT min(date_mutation), max(date_mutation) FROM dvf_mutations_parcelle")).first()
            if _b and _b[0] and _b[1]:
                _mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
                         "octobre", "novembre", "décembre"]
                f["_fenetre_dvf"] = f"ventes publiées de {_b[0].year} à {_mois[_b[1].month - 1]} {_b[1].year}"
        except Exception:  # noqa: BLE001 — jamais bloquant
            getattr(db, "rollback", lambda: None)()
        # EXPORTS-REBRANCHEMENT-2 lot 1 — le plan de situation de §1 = le MÊME composant que
        # l'Apporteur (ortho IGN + contour + voisines du même propriétaire). Best-effort : réseau
        # indisponible / parcelle sans géométrie → cadre neutre, jamais une erreur.
        plan_html = _plan_situation_html(db, idu)
        # CAPACITE-1 (D2) — MÊME liste d'alertes que la fiche : on attache `alertes_fiche` au Dossier
        # (zone humide, bruit, SUP, DPU présent, AU fermée… lus EN DIRECT dans spatial_layers) pour que
        # le §5 les affiche TOUTES, même celles que le run de cascade manque (faute AD0887 : zone humide
        # absente du Dossier). Rendu par `miroir.rendu_sections` (section risques).
        from ..faits_parcelle import millesime_pm_servi
        f["_millesime_pm"] = millesime_pm_servi(db)
        # EXPORTS-FIX-4 (A2) — les parcelles voisines du MÊME propriétaire société (Blocs fonciers) : la
        # même lecture que l'Apporteur (`_apporteur_voisines`), désormais dite aussi au Dossier §1.
        try:
            f["_voisines_pm"] = _apporteur_voisines(db, idu)
        except Exception:  # noqa: BLE001 — complément, jamais bloquant
            getattr(db, "rollback", lambda: None)()
            f["_voisines_pm"] = None
        try:   # FICHE-20-FIX-1 B8 — LE compteur des pièges et risques (même fonction que la fiche)
            from ..api.servitudes import pieges_risques
            f["_pieges_risques"] = pieges_risques(db, idu)
        except Exception:  # noqa: BLE001 — jamais bloquant pour le Dossier
            getattr(db, "rollback", lambda: None)()
            f["_pieges_risques"] = None
        try:
            from ..api.servitudes import alertes_fiche
            f["_alertes_dormantes"] = alertes_fiche(db, idu)
        except Exception:  # noqa: BLE001 — jamais bloquant pour le Dossier
            f["_alertes_dormantes"] = []
        # DOCS-1 (décision Vic) — la carte de situation remonte sur la PAGE DE GARDE (couverture avec
        # carte + résumé) ; elle n'est plus répétée en §1 (une seule carte de situation par Dossier).
        # CHIRURGICAL-FIX-1 (LOT J pt4) — le numéro porte une clé du CONTENU RÉELLEMENT RENDU : on rend
        # d'abord le corps avec un jeton, on en tire la signature, puis on substitue le vrai numéro.
        corps = (miroir.cover_dossier(idu, f, _NUMERO_PLACEHOLDER, j, valeurs, MODELE_VERSION,
                                      plan_html=plan_html, donnees_au=au)
                 + miroir.rendu_sections(valeurs, f, plan_html=""))
        numero = numeros.numero_rapport(document, idu, j, discriminant=_signature_contenu(corps))
        corps = corps.replace(_NUMERO_PLACEHOLDER, numero)
        cart = Cartouche(
            doc_title=f"LABUSE — {label}" + (f" · {adresse}" if adresse else ""),
            doc_ref=f"{idu} · {numero}",
            doc_foot=_FOOT["dossier"].format(au=au))
        html = page_html(label, cart, corps)
        return ResultatDoc(html=html, valeurs=valeurs, numero=numero, cartouche=cart,
                           contexte={"adresse": adresse})
    blocs = DOCUMENTS[document]
    ids = sorted({cid for b in blocs for cid in b.IDS})
    valeurs = collecte(db, idu, ids, fiche=f)
    ctx = None
    if document == "apporteur":
        ctx = _apporteur_contexte(db, idu, f, j, compte_id)
    label, _ = _LABEL.get(document, (document, ""))
    adresse = f.get("adresse") or ""
    au = f.get("donnees_labuse_au") or _donnees_labuse_au() or f"{j:%d/%m/%Y}"
    # CHIRURGICAL-FIX-1 (LOT J pt4) — numéro = clé du CONTENU rendu (couverture + blocs + contexte, p.
    # ex. l'Apporteur) : on rend d'abord avec un jeton, on signe, puis on substitue le vrai numéro. Deux
    # documents au contenu affiché différent ne peuvent plus partager un numéro.
    corps = _cover(document, idu, f, _NUMERO_PLACEHOLDER, j, valeurs)
    for b in blocs:
        corps += b.rendu(valeurs, ctx) if document in _AVEC_CONTEXTE else b.rendu(valeurs)
    numero = numeros.numero_rapport(document, idu, j, discriminant=_signature_contenu(corps))
    corps = corps.replace(_NUMERO_PLACEHOLDER, numero)
    cart = Cartouche(
        doc_title=f"LABUSE — {label}" + (f" · {adresse}" if adresse else ""),
        doc_ref=f"{idu} · {numero}",
        doc_foot=_FOOT.get(document, "Document d'information LABUSE.").format(au=au),
    )
    html = page_html(label, cart, corps)
    return ResultatDoc(html=html, valeurs=valeurs, numero=numero, cartouche=cart,
                       contexte={**(ctx or {}), "adresse": adresse})


# ── DOCS-1 (Lot C) — les 3 nouveaux documents : miroirs des outils, même builder/couverture/pied. ──
# CHIRURGICAL-FIX-1 (E107) — marqueur du cas « gabarit non calculable » (limite non qualifiée),
# DISTINCT d'un verdict de non-constructibilité. Pas de deux-points en fin : le rendu l'enrobe.
_GABARIT_INCALCULABLE = "Gabarit non calculable sur cette parcelle (une limite n'est pas qualifiée)"


def _entete_doc(document: str, ref_ligne: str, numero: str, jour: date) -> str:
    """En-tête compact commun aux 3 nouveaux documents (même marque/typo que l'en-tête Financier) :
    marque + titre + sous-titre + ligne d'identité (référence · n° de rapport · date)."""
    label, sous = _LABEL.get(document, (document, ""))
    return (entete_marque(label) +
            f'<h1>{esc(label)}</h1>'
            + (f'<p class="subtitle">{esc(sous)}</p>' if sous else "")
            + f'<p class="idu">{esc(ref_ligne)} · {esc(numero)} · {jour:%d/%m/%Y}</p>')


def _cart(document: str, titre_suffixe: str, idu_ref: str, numero: str, jour: date) -> Cartouche:
    label, _ = _LABEL.get(document, (document, ""))
    # CHASSE-DONNEES-FIX-1 (suite 2c, C-36) — « Données au » = date de la DONNÉE servie (run servi),
    # plus la date de GÉNÉRATION du PDF (gabarit/comparatif/étude-zone).
    au = _donnees_labuse_au() or f"{jour:%d/%m/%Y}"
    return Cartouche(
        doc_title=f"LABUSE — {label}" + (f" · {titre_suffixe}" if titre_suffixe else ""),
        doc_ref=f"{idu_ref} · {numero}",
        doc_foot=_FOOT.get(document, "Document d'information LABUSE.").format(au=au))


def construire_gabarit(db, idu: str, *, jour: date | None = None, sommets=None) -> ResultatDoc:
    """Le Gabarit, miroir de l'outil /outils/gabarit : plan 2D + zone d'implantation + plafond
    d'emprise + hauteur + règles appliquées / non intégrées. ABSENT si « Calcul incomplet » :
    on lève DocumentNonEtablissable (la route rend 422 + le message, la porte le dit avant génération).
    On lit le MÊME moteur que l'écran (build_gabarit_input + compute_gabarit)."""
    from ..gabarit.builder import build_gabarit_input
    from ..gabarit.engine import compute_gabarit
    from .blocs import gabarit as bloc_gabarit
    from .robinet_fiche import collecte
    j = jour or today_reunion()
    build = build_gabarit_input(db, idu)
    if build is None or build.blocking:
        raise DocumentNonEtablissable([{"libelle": _GABARIT_INCALCULABLE}])
    gr = compute_gabarit(build.input)
    if gr.status != "ok":
        raise DocumentNonEtablissable([{"libelle": _GABARIT_INCALCULABLE}])
    # FAISA-REGLES-1 (D-026) — on attache le raccordement (zone, à-cheval) comme le fait l'endpoint outil,
    # pour que la mise en garde « parcelle à cheval » soit disponible au PDF (appliquer_note_a_cheval).
    gr.raccordement = build.raccordement
    # NU5-FIX-1 (A-O1/O2) — garde de constructibilité (via potentiel_batir, même robinet que la
    # fiche), appliquée AVANT de composer : une parcelle inconstructible (habitat interdit en Uem,
    # zone fermée A/N, AU non ouverte, terrain exigu, PPR rédhibitoire) ne compose PAS d'enveloppe
    # réglementaire dans le PDF — refus honnête 422 + motif, comme pour « Calcul incomplet ».
    from ..gabarit.builder import appliquer_verdict_constructibilite
    appliquer_verdict_constructibilite(db, idu, gr)
    if gr.status == "inconstructible":
        raise DocumentNonEtablissable([{"libelle": gr.message or "Parcelle inconstructible"}])
    # RECETTE-OUTILS-2 (R16) — le bâti EXISTANT n'est peuplé que par l'endpoint outil ; on l'attache
    # ici aussi (best-effort) pour que la vue 3D du PDF montre le MÊME contexte bâti que l'écran.
    bati_lu = False
    try:
        from ..api.gabarit import _bati_existant
        if gr.batiExistantGeoJSON is None:
            gr.batiExistantGeoJSON = _bati_existant(db, idu)
        bati_lu = True
    except Exception:  # noqa: BLE001 — le bâti de contexte n'est jamais un bloqueur du document
        pass
    # RECETTE-OUTILS-3 (S7/S10) — MÊME déduction/découpe que l'app : la zone d'implantation du PDF (p1
    # schéma, p3 3D) déduit le bâti et le bâti est découpé au contour. Référence géométrique UNIQUE.
    try:
        from ..gabarit.builder import appliquer_note_a_cheval, deduire_bati_de_zone, rescale_zone_contenance
        rescale_zone_contenance(db, idu, gr)   # U4 — même aire AVANT que l'endpoint (contenance), sinon déduit 46≠40
        appliquer_note_a_cheval(db, idu, gr)   # FAISA-REGLES-1 (D-026) — même mise en garde à-cheval qu'à l'écran
        deduire_bati_de_zone(gr)
        if bati_lu:
            from ..gabarit.builder import renseigner_emprise_projet
            renseigner_emprise_projet(gr)
    except Exception:  # noqa: BLE001
        pass
    # DOCS-1 (décision Vic) — le Gabarit LIT LES SERVITUDES D'UTILITÉ PUBLIQUE DE LA FICHE
    # (dispositifs.sup), comme le Dossier : le moteur du gabarit ne « déduisait » la SUP que de la
    # géométrie modélisée et écrivait « Aucune SUP » là où la fiche sert « 1 servitude PM1 » (PPR).
    # On sert au bloc la même liste SUP que la fiche (producteur unique `_dispositifs_block`).
    try:
        from ..api.app import _dispositifs_block
        fiche_sup = {"dispositifs": _dispositifs_block(db, idu) or {}}
    except Exception:  # noqa: BLE001 — jamais un 500 sur un PDF : à défaut, le bloc retombe sur le moteur
        fiche_sup = {}
    valeurs = collecte(db, idu, sorted(bloc_gabarit.IDS), fiche=fiche_sup)
    # Le plan imprimé conserve le contour cadastral entier, y compris à cheval sur deux zones.
    from dataclasses import replace
    from ..gabarit.plan_svg import gabarit_svg
    if "gabarit_plan_2d" in valeurs:
        valeurs["gabarit_plan_2d"] = replace(valeurs["gabarit_plan_2d"], valeur=gabarit_svg(gr))
    numero = numeros.numero_rapport("gabarit", idu, j)
    cart = _cart("gabarit", idu, idu, numero, j)
    from ..gabarit.scene import scene_pour_gabarit
    try:
        terrain = scene_pour_gabarit(db, idu, gr).to_dict()
    except Exception:
        log.warning("Gabarit %s : terrain indisponible pour le PDF", idu, exc_info=True)
        terrain = {}
    contexte = {"gabarit": gr.model_dump()}
    mesures = {"scene_id": terrain.get("scene_id"), "maille_m": (terrain.get("meta") or {}).get("maille_m")}
    cotes = (terrain.get("terrain") or {}).get("cotes_3d")
    if cotes:
        bas, haut = cotes["bas"][2], cotes["haut"][2]
        mesures.update(bas_m=bas, haut_m=haut, denivele_m=round(haut - bas, 2))
    coupe = next((c for c in terrain.get("coupes", []) if c["label"] == "A" and c["cotes"]["disponible"]), None)
    if coupe and terrain["disponible"]:
        from ..gabarit.coupe_svg import mesures_apercu
        mesures["coupe"] = mesures_apercu(coupe)
    contexte["relief"] = mesures
    page_projet = ""
    if sommets is not None:
        from ..gabarit.plan_projet import plan_metrique, _mesurer_implantation, plan_cote_html
        plan = plan_metrique(gr)
        bilan = _mesurer_implantation(sommets, plan)
        page_projet = '<section style="break-before:page">' + plan_cote_html(idu, plan, sommets, bilan) + '</section>'
    corps = _entete_doc("gabarit", idu, numero, j) + bloc_gabarit.rendu(
        valeurs, {"gabarit": gr, "terrain_pdf": terrain, "sommets": sommets, "cotes_pdf": mesures if cotes else None}) + page_projet
    html = page_html(_LABEL["gabarit"][0], cart, corps)
    return ResultatDoc(html=html, valeurs=valeurs, numero=numero, cartouche=cart, contexte=contexte)


def _resume_comparatif(rows: list[dict]) -> str:
    """DOCS-1 (décision Vic) — le RÉSUMÉ de couverture du Comparatif : combien de parcelles, où, et le
    différenciateur en une ligne (la plus grande, la seule qui garde du potentiel résiduel)."""
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    if not rows:
        return ""
    communes = sorted({str(r.get("commune")) for r in rows if r.get("commune")})
    ou = communes[0] if len(communes) == 1 else (", ".join(communes) if communes else "")
    bits = [f"{len(rows)} parcelles comparées" + (f" · {esc(ou)}" if ou else "")]
    plus_grande = max(rows, key=lambda r: r.get("surface_m2") or 0)
    if plus_grande.get("surface_m2"):
        bits.append(f"la plus grande : {_ref_court(plus_grande.get('idu', ''))} "
                    f"({fmt_m2(plus_grande['surface_m2'])})")
    eligibles = [r for r in rows if r.get("constructible") is not False and not (r.get("au_ouverture") or {}).get("bloquant")]
    avec_pot = [r for r in eligibles if (r.get("sdp_residuelle_m2") or 0) > 0]
    incomplet = any(r.get("sdp_residuelle_m2") is None for r in eligibles)
    if incomplet:
        bits.append("potentiel résiduel non chiffré pour une partie de la sélection")
    elif len(avec_pot) == 1:
        bits.append(f"seule à garder du potentiel résiduel : {_ref_court(avec_pot[0].get('idu', ''))}")
    elif eligibles and not avec_pot:
        bits.append("aucune surface de plancher supplémentaire estimée en conservant le bâti")
    return f'<p class="cover-resume">{" · ".join(bits)}.</p>'


def _ref_court(idu: str) -> str:
    return f"{idu[8:10]} {idu[10:14]}" if idu and len(idu) >= 14 else (idu or "")


def construire_comparatif(idus: list[str], rows: list[dict], *, jour: date | None = None,
                          capacites_sans_fiche: dict[str, str] | None = None,
                          note_limite: str | None = None, map_html: str = "") -> ResultatDoc:
    """Le Comparatif, miroir de l'outil Comparer (/compare) : 2-3 parcelles en colonnes sur les lignes
    de Comparer, EN PAGE PAYSAGE. `rows` sont les CompareRow servis (aucun recalcul ici).
    NU5-FIX-1 (B-F3) : `note_limite` annonce le plafond de 3 parcelles quand plus ont été demandées.
    DOCS-1 : la couverture porte une carte de situation (map_html, parcelle de tête) + un résumé."""
    from .blocs import comparatif as bloc_comparatif
    j = jour or today_reunion()
    ids = [i.strip() for i in idus if i and i.strip()][:3]
    ref0 = ids[0] if ids else ""
    lectures = capacites_sans_fiche or {}
    suffixe = f"{len(rows)} parcelles" if not lectures else f"{len(ids)} parcelles demandées"
    partielles = "".join(f"<p><b>{esc(i)}</b> · Fiche de classement indisponible. {esc(lecture)}</p>"
                         for i, lecture in lectures.items())
    _note_html = (f'<p class="notice" style="color:#b06a2c">{esc(note_limite)}</p>'
                  if note_limite else "")
    # CHIRURGICAL-FIX-1 (LOT L 5 / LOT M mineur) — couverture COMPACTE EN DEUX COLONNES (résumé à
    # gauche, carte à droite) : plus de couverture presque vide suivie d'une carte seule sur sa propre
    # page. Le tableau enchaîne juste après.
    _cover = (f'<div class="cmp-cover">'
              f'<div class="cmp-resume">{_resume_comparatif(rows)}</div>'
              f'<div class="cmp-carte">{(esc(ref0) + map_html) if map_html else ""}</div></div>')
    # CHIRURGICAL-FIX-1 (LOT I pt4 / LOT K 3g) — le numéro du Comparatif tient compte de TOUTES ses
    # parcelles ET de TOUT son contenu rendu : deux comparatifs au contenu affiché différent diffèrent.
    corps = (_entete_doc("comparatif", suffixe, _NUMERO_PLACEHOLDER, j)
             + _cover + _note_html + partielles + (bloc_comparatif.rendu(rows) if rows or not lectures else ""))
    numero = numeros.numero_rapport("comparatif", ref0, j,
                                    discriminant="|".join(sorted(ids)) + "|" + _signature_contenu(corps))
    corps = corps.replace(_NUMERO_PLACEHOLDER, numero)
    cart = _cart("comparatif", suffixe, " · ".join(ids), numero, j)
    _cmp_css = (
        ".cmp-cover{display:table;width:100%;margin:2pt 0 6pt}"
        ".cmp-resume,.cmp-carte{display:table-cell;vertical-align:top}"
        ".cmp-carte{width:36%;font-size:10px}.cmp-carte .plan{margin:2pt 0 0}"
        ".cmp-carte .plan img{width:100%;height:30mm;object-fit:contain}"
        ".cmp-carte .plan .ph{height:30mm}"
        ".cmp-bloc{break-inside:auto;page-break-inside:auto}"
        "table.cmp{table-layout:fixed}table.cmp th .sub{font-weight:400;font-size:11px}"
    )
    html = page_html(_LABEL["comparatif"][0], cart, corps, paysage=True, page_extra_css=_cmp_css)
    return ResultatDoc(html=html, valeurs={}, numero=numero, cartouche=cart,
                       contexte={"comparatif": rows})


def construire_etude_zone(idu: str, rayon_km, zone: dict, map_html: str, *,
                          jour: date | None = None) -> ResultatDoc:
    """L'Étude de zone, miroir de l'outil /outils/etude-zone en mode rayon : page 1 carte du périmètre
    + « Rayon N km autour de <IDU> », puis les 7 sections. `zone` est le résultat servi (aucun recalcul)."""
    from .blocs import etude_zone as bloc_zone
    j = jour or today_reunion()
    numero = numeros.numero_rapport("etude-zone", idu, j)
    # CHASSE-DONNEES-FIX-1 (Lot 7, E-69) — le titre dit le périmètre RÉELLEMENT calculé (lu de `zone`),
    # plus le rayon DEMANDÉ (un rayon hors whitelist retombe sur l'isochrone).
    from .blocs import etude_zone as bloc_zone
    suffixe = bloc_zone._echelle_label(zone or {}, idu, rayon_km)
    cart = _cart("etude-zone", suffixe, idu, numero, j)
    corps = (_entete_doc("etude-zone", suffixe, numero, j)
             + bloc_zone.rendu(zone, map_html=map_html, idu=idu, rayon_km=rayon_km))
    css = """
    section table.kv td { padding-top: 4.5pt; padding-bottom: 4.5pt; }
    section > .note:last-child { break-before: avoid; }
    """
    html = page_html(_LABEL["etude-zone"][0], cart, corps, page_extra_css=css)
    return ResultatDoc(html=html, valeurs={}, numero=numero, cartouche=cart,
                       contexte={"zone": zone})


def _pct_fr(x) -> str:
    """EXPORTS-FIX-4 (§4) — « 30 » et non « 30.0 » ; décimale à la virgule."""
    try:
        f = float(x)
    except (TypeError, ValueError):
        return str(x)
    return (f"{f:g}").replace(".", ",")


def construire_assemblage(idus: list[str], data: dict, *, jour: date | None = None,
                          map_html: str = "") -> ResultatDoc:
    """RETOUCHES-1129 (E, n° 44) — l'Assemblage, miroir de l'outil : `data` est la réponse SERVIE par
    /moteurs/assemblage (aucun recalcul ici). Une page : en-tête, quatre tuiles (assiette, plancher
    possible, existant, charge foncière), carte de situation de l'assiette, contiguïté, bilan, tableau des
    parcelles, réserves « À vérifier ». Même DA que le Comparatif et l'Étude de zone."""
    from .rendu import note as _note, section as _section, tuiles as _tuiles
    j = jour or today_reunion()
    d = data or {}
    items = [i for i in (d.get("items") or []) if isinstance(i, dict)]
    ids = [i.get("idu") for i in items if i.get("idu")] or list(idus)
    ref0 = ids[0] if ids else ""
    suffixe = f"{len(ids)} parcelles"

    def m2(v):
        return fmt_m2(v) if isinstance(v, (int, float)) else "—"

    def eur(v):
        if not isinstance(v, (int, float)):
            return "—"
        a = abs(v)
        txt = (f"{a / 1_000_000:.2f}".replace(".", ",") + " M€") if a >= 1_000_000 else (f"{round(a / 1000):d} k€" if a >= 1000 else f"{round(a):d} €")
        return ("−" if v < 0 else "") + txt

    sans_pot = bool(d.get("sans_potentiel"))
    # tuiles — chaque surface une seule fois (comme l'écran)
    t = [(m2(d.get("surface_totale_m2")), "Assiette")]
    if not sans_pot:
        t.append((m2(d.get("sdp_terrain_libere_m2")) if d.get("sdp_terrain_libere_m2") is not None else "non calculé",
                  "Plancher possible · après démolition (estimé)"))
        ex = d.get("sdp_existante_totale_m2")
        # EXPORTS-FIX-4 (E3) — l'existant est une ESTIMATION (emprise × niveaux supposés), dite comme telle.
        t.append((m2(ex) if ex is not None else "non mesuré",
                  "Existant (estimé)" + (f" (partiel · {d.get('existant_mesurees')} sur {d.get('n')})" if d.get("existant_partiel") else "")))
        cf = (d.get("charge_fonciere") or {}).get("central")
        if cf is not None:
            t.append((eur(cf), "Charge foncière de l'assiette réunie (estimée)"))   # EXPORTS-FIX-4 (F7)
    tiles_html = _tuiles(t[:3]) + (_tuiles(t[3:]) if len(t) > 3 else "")

    # contiguïté
    liens = []
    for ln in d.get("liens") or []:
        a, b = _ref_court(ln.get("a", "")), _ref_court(ln.get("b", ""))
        typ = ln.get("type")
        if typ == "bord":
            lb = ln.get("longueur_bord_m")
            liens.append(f"{a} – {b} : bord commun {groupe(lb, 1) if isinstance(lb, (int, float)) else '—'} m")
        elif typ == "bord_court":
            liens.append(f"{a} – {b} : bord commun très court ({ln.get('longueur_bord_m')} m), à vérifier")
        elif typ == "point":
            liens.append(f"{a} – {b} : contact par un point (aucun bord commun)")
        else:
            liens.append(f"{a} – {b} : petit vide cadastral")
    if d.get("tenant_unique"):
        tete = f"{d.get('n', len(ids))} parcelles contiguës (d'un seul tenant)."
    elif d.get("relie"):
        tete = f"{d.get('n', len(ids))} parcelles reliées, pas d'un seul tenant."
    else:
        tete = "Ces parcelles ne se touchent pas : pas d'assemblage possible."
    contig = (f'<p>{esc(tete)}</p>'
              # EXPORTS-FIX-4 (E4) — ce que réunir les parcelles change, en clair (gain nul compris).
              + (f'<p>{esc(d["phrase_gain"])}</p>' if d.get("phrase_gain") else "")
              + ("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in liens) + "</ul>" if liens else "")
              + (f'<p class="notice">{esc(d.get("tenant_avertissement"))}</p>' if d.get("tenant_avertissement") else ""))

    # bilan
    bil = []
    if not sans_pot and d.get("charge_fonciere"):
        cfd = d["charge_fonciere"]
        bil.append(f"<tr><td class=\"k\">Charge foncière de l'assiette réunie (estimée)</td><td>{esc(eur(cfd.get('central')))} · {esc(str(cfd.get('par_m2_terrain', '—')))} €/m² de l'assiette (pas d'une parcelle seule)</td><td class=\"n\"></td></tr>")
    if d.get("prix_sortie_eur_m2") is not None:
        bil.append(f"<tr><td class=\"k\">Prix de sortie</td><td>{esc(groupe(round(d['prix_sortie_eur_m2'])))} €/m²</td><td class=\"n\"></td></tr>")
    if d.get("terrain_zone_eur_m2") is not None:
        per = (f"section cadastrale de {_ref_court(d['terrain_secteur_idu'])}" if d.get("terrain_secteur_idu")
               else f"zones {d.get('terrain_zone_famille')} de {d.get('terrain_zone_commune')}" if d.get("terrain_zone_famille")
               else f"zone {d.get('terrain_zone_zone') or '—'}")
        _fia = f", fiabilité {d.get('terrain_zone_fiabilite')}" if d.get("terrain_zone_fiabilite") else ""
        bil.append(f"<tr><td class=\"k\">Terrain nu · {esc(per)}</td><td>{esc(groupe(round(d['terrain_zone_eur_m2'])))} €/m² · DVF{esc(_fia)}"
                   + (f" · {esc(groupe(round(d['terrain_zone_n'])))} ventes" if d.get("terrain_zone_n") is not None else "") + "</td><td class=\"n\"></td></tr>")
    bilan_html = ""
    if sans_pot:
        bilan_html = _section("Bilan", (f"<p>{esc(d.get('lecture_capacite'))}</p>" if d.get("lecture_capacite") else "")
                              + "<p>Aucun bilan financier retenu pour cet assemblage.</p>")
    elif bil:
        bilan_html = _section("Bilan à rebours (estimé)", f'<table class="kv">{"".join(bil)}</table>'
                              + _note("Bilan à rebours, estimé — pas une valeur de marché. Prix de sortie estimé "
                                      "(écart médian mesuré ~27 % sur les ventes passées) et hypothèses de coût."))

    # mixité qui pèse
    m = d.get("mixite") or {}
    mix_html = ""
    if m.get("servitude") and (m.get("declenchee") or m.get("borne_haute")):
        cite = " · ".join(x for x in (m.get("article"), m.get("page")) if x)
        corps_m = (f"Programme soumis : {_pct_fr(m.get('quota_pct'))} % {m.get('produits') or ''} ({m.get('critere') or ''})."
                   if m.get("declenchee") else f"Clause non déclenchée ({m.get('detail')}).")
        if m.get("borne_haute"):
            corps_m += " Charge foncière = borne haute : la part aidée n'est pas chiffrée."
        mix_html = f'<p class="notice">Obligation de mixité sociale{(" · " + esc(cite)) if cite else ""} — {esc(corps_m)}</p>'
        if d.get("phrase_programme"):
            mix_html += f'<p class="note">{esc(d["phrase_programme"])}</p>'

    # parcelles
    rows = []
    for i in items:
        pr = i.get("proprio") or {}
        proprio = (esc(pr.get("denomination") or "personne morale") + (f" · SIREN {esc(pr.get('siren'))}" if pr.get("siren") else "")
                   if pr.get("type") == "personne_morale" else "non déterminé")
        # EXPORTS-FIX-4 (F9/E9) — « Bâti conservé » = SDP SERVIE par la fiche (même valeur que le Dossier et
        # le Comparatif), jamais le résiduel recalculé ; parcelle nue → « sans objet (terrain nu) ».
        _sdp_c = i.get("sdp_residuelle_fiche_m2", i.get("sdp_residuelle_m2"))
        if i.get("bati_etat") == "nu":
            cons = "sans objet (terrain nu)"
        else:
            cons = m2(_sdp_c) if _sdp_c is not None else "non estimé"
        rec = "non calculée" if (i.get("capacite_absente") or i.get("sdp_m2") is None) else m2(i.get("sdp_m2"))
        rows.append(f"<tr><td>{esc(_ref_court(i.get('idu', '')))}</td><td>{esc(m2(i.get('surface_m2')))}</td>"
                    f"<td>{esc(cons)}</td><td>{esc(rec)}</td><td>{proprio}</td></tr>")
    parc_html = _section("Les parcelles", '<table class="asm-parc"><thead><tr><th>Parcelle</th><th>Terrain</th>'
                         '<th>Bâti conservé</th><th>Reconstruction</th><th>Propriétaire</th></tr></thead>'
                         f'<tbody>{"".join(rows)}</tbody></table>'
                         + _note("Les particuliers ne sont jamais nommés (« non déterminé »)."))

    # à vérifier (mêmes réserves que l'écran)
    res = [f"Maîtrise foncière : le chiffrage suppose l'acquisition des {d.get('n', len(ids))} parcelles et la "
           "disparition des limites internes. Propriétaires, accords et faisabilité restent à vérifier."]
    if d.get("existant_partiel"):
        res.append(f"Existant mesuré sur {d.get('existant_mesurees')} parcelle(s) sur {d.get('n')} : l'ajout en "
                   "conservant le bâti n'est pas déterminé.")
    zc = [z for z in (d.get("zones_detail") or []) if z.get("constructible")]
    if zc:
        res.append("Recul sur voie non déduit (la façade sur rue n'est pas identifiable au cadastre) : capacité à "
                   "minorer d'autant sur la rue.")
    if m.get("servitude") and not (m.get("declenchee") or m.get("borne_haute")):
        cite = " · ".join(x for x in (m.get("article"), m.get("page")) if x)
        res.append(f"Mixité sociale{(' (' + cite + ')') if cite else ''} : clause non déclenchée ({m.get('detail')}).")
    rt = d.get("retranchements") or {}
    if rt.get("hors_zone_m2"):
        res.append(f"Hors zone constructible : {fmt_m2(rt['hors_zone_m2'])}, retranché du total.")
    if rt.get("ppr_rouge_m2"):
        res.append(f"Zone rouge du PPR : {fmt_m2(rt['ppr_rouge_m2'])} au sol.")
    if rt.get("emplacement_reserve_m2"):
        res.append(f"Emplacement réservé : {fmt_m2(rt['emplacement_reserve_m2'])} au sol.")
    if d.get("introuvables"):
        res.append("Identifiant(s) introuvable(s), écarté(s) du calcul : " + ", ".join(d["introuvables"]) + ".")
    verif_html = _section("À vérifier", "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in res) + "</ul>")

    cover = (f'<div class="asm-cover"><div class="asm-tiles">{tiles_html}</div>'
             f'<div class="asm-carte">{map_html}</div></div>')
    corps = (_entete_doc("assemblage", suffixe + " · " + " · ".join(_ref_court(i) for i in ids), _NUMERO_PLACEHOLDER, j)
             + cover + mix_html + _section("Contiguïté", contig) + bilan_html + parc_html + verif_html)
    numero = numeros.numero_rapport("assemblage", ref0, j,
                                    discriminant="|".join(sorted(ids)) + "|" + _signature_contenu(corps))
    corps = corps.replace(_NUMERO_PLACEHOLDER, numero)
    cart = _cart("assemblage", suffixe, " · ".join(ids), numero, j)
    css = (".asm-cover{display:table;width:100%;margin:2pt 0 6pt}"
           ".asm-tiles,.asm-carte{display:table-cell;vertical-align:top}"
           ".asm-carte{width:40%;padding-left:8pt;font-size:10.5px}"
           ".asm-carte img{width:100%;height:46mm;object-fit:cover;border:1px solid var(--line);border-radius:3pt}"
           ".asm-carte .zone-map-ph{height:46mm;border:1px solid var(--line);border-radius:3pt;padding:6pt;color:var(--muted)}"
           ".asm-tiles .tiles{margin:0 0 6pt}"
           "table.asm-parc{width:100%;border-collapse:collapse;font-size:11px}"
           "table.asm-parc th{text-align:left;font-size:10.5px;text-transform:uppercase;letter-spacing:.04em;"
           "color:var(--muted);border-bottom:1.5px solid var(--ink);padding:3pt 6pt 3pt 0}"
           "table.asm-parc td{border-bottom:1px solid var(--line);padding:3pt 6pt 3pt 0;vertical-align:top}")
    html = page_html(_LABEL["assemblage"][0], cart, corps, page_extra_css=css)
    return ResultatDoc(html=html, valeurs={}, numero=numero, cartouche=cart, contexte={"assemblage": d})


# ── ANNONCE-5 — « Analyse d'annonce », REFONTE maquette : deux variantes, miroir de l'outil. ──
#: CSS SCOPÉ au seul document « Analyse d'annonce » (page_extra_css → les 8 autres documents servis sont
#: INCHANGÉS). Variante parcelle = 2 pages (saut forcé `.apage2`), variante lien = 1 page.
_ANNONCE_PAGE_CSS = """
@page { @bottom-right { white-space: nowrap; } }
.abar { display:flex; align-items:baseline; gap:8pt; border-bottom:1.5px solid var(--ink);
  padding-bottom:5pt; margin-bottom:9pt; }
.abar .abrand { font-weight:700; color:var(--mint-ink); font-size:var(--fs-xl); letter-spacing:.02em; }
.abar .akind { color:var(--muted); font-size:var(--fs-md); }
.abar .aref { margin-left:auto; color:var(--muted); font-size:var(--fs-sm);
  font-family:"JetBrains Mono","DejaVu Sans Mono",monospace; }
.atitre { font-size:var(--fs-xl); font-weight:700; margin:0 0 2pt; letter-spacing:-.01em; line-height:1.12; }
.asub { font-size:var(--fs-lg); color:var(--muted); margin:0 0 8pt; }
.amaps { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:7pt; margin:2pt 0 5pt; }
.mapcell { position:relative; border:1px solid var(--line); border-radius:3pt; overflow:hidden; }
.mapcell img { display:block; width:100%; height:37mm; object-fit:cover; }
.mcap { font-size:var(--fs-xs); color:var(--muted); padding:2pt 6pt; background:#fff; border-top:1px solid var(--line); }
.zlabel { position:absolute; left:5pt; top:5pt; background:rgba(255,255,255,.9);
  border:1px solid var(--line); border-radius:2pt; padding:1pt 5pt; font-size:var(--fs-sm); font-weight:700; color:var(--ink); }
.zalea { display:block; background:rgba(255,255,255,.86);
  border-radius:2pt; padding:1pt 5pt; font-size:var(--fs-xs); color:var(--amber); }
.atiles { display:grid; grid-template-columns:repeat(6,1fr); gap:5pt; margin:5pt 0; }
.atiles .tile { border:1px solid var(--line); border-radius:3pt; padding:4pt 6pt; }
.atiles .tile .v { font-size:var(--fs-lg); font-weight:700; line-height:1.05; }
.atiles .tile .l { font-size:var(--fs-xs); color:var(--muted); margin-top:1pt; text-transform:uppercase; letter-spacing:.03em; }
h2 { font-size:var(--fs-xl); margin:8pt 0 4pt; }
.anote { font-size:var(--fs-xs); color:var(--muted); margin:3pt 0 2pt; line-height:1.3; }
.muted { color:var(--muted); }
.kicker { font-size:var(--fs-xs); letter-spacing:.1em; text-transform:uppercase; color:var(--muted); font-weight:600; margin-bottom:3pt; }
.estgrid { display:grid; grid-template-columns:minmax(0,1.1fr) minmax(0,1fr); gap:9pt; align-items:start; page-break-inside:avoid; }
.estleft { background:var(--mint-bg); border-radius:4pt; padding:8pt 11pt; }
.estkicker { font-size:var(--fs-xs); font-weight:600; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); margin-bottom:2pt; }
.estbig { font-size:var(--fs-xl); font-weight:700; color:var(--mint-ink); line-height:1; }
.estbig .estrange { font-size:var(--fs-md); font-weight:400; color:var(--muted); margin-left:5pt; }
.estmeta { margin:5pt 0 3pt; font-size:var(--fs-sm); }
.estmeta .chip { margin-right:5pt; }
.estright { display:flex; flex-direction:column; gap:6pt; }
.estright .lcard { padding:7pt 10pt; }
.estright .lcard .estbig { font-size:var(--fs-xl); }
.estright .lcard .lcsub { margin-top:2pt; }
.estright .anote { margin:3pt 0 0; }
.vibox { border:1px solid var(--line); border-radius:4pt; padding:7pt 10pt; }
.akv { width:100%; border-collapse:collapse; font-size:var(--fs-md); }
.akv td { padding:3pt 0; border-bottom:1px solid var(--line); vertical-align:top; }
.akv td.k { color:var(--muted); padding-right:8pt; }
.akv td.v { text-align:right; font-weight:600; white-space:nowrap; }
.akv tr:last-child td { border-bottom:none; }
.vibox .estbig { margin:4pt 0; }
.vibox .formule { margin:3pt 0; }
.vikv td.k { font-weight:400; color:var(--ink); }
.acomp { width:100%; border-collapse:collapse; font-size:var(--fs-md); margin:1pt 0; }
.acomp th { text-align:left; font-size:var(--fs-xs); text-transform:uppercase; letter-spacing:.04em;
  color:var(--muted); border-bottom:1.5px solid var(--ink); padding:4pt 8pt 4pt 0; }
.acomp td { padding:2.7pt 8pt 2.7pt 0; border-bottom:1px solid var(--line); }
.acomp th.r, .acomp td.r { text-align:right; padding-right:0; }
.acomp tr { page-break-inside:avoid; }
.apage2 { page-break-before:auto; }   /* EXPORTS-DA-FIX-1 (décision 8) — plus de page presque vide */
.miroir-ventes { font-size:var(--fs-md); line-height:1.2; }
.miroir-ventes p { margin:3pt 0; }
.miroir-ventes table { border-collapse:collapse; width:100%; table-layout:fixed; }
.miroir-ventes td, .miroir-ventes th { text-align:left; vertical-align:top; padding:2pt 3pt;
  border-bottom:0.5pt solid var(--line); }
.miroir-ventes th:first-child { width:32%; }
.miroir-ventes tr { break-inside:avoid; }
.fongrid .akv td.v { white-space:normal; }
.fongrid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:18pt; page-break-inside:avoid; }
.arisq { width:100%; border-collapse:collapse; font-size:var(--fs-md); }
.arisq th { text-align:left; font-size:var(--fs-xs); text-transform:uppercase; letter-spacing:.04em;
  color:var(--muted); border-bottom:1.5px solid var(--ink); padding:4pt 8pt 4pt 0; }
.arisq td { padding:4pt 8pt 4pt 0; border-bottom:1px solid var(--line); vertical-align:top; }
.arisq th:last-child, .arisq td:last-child { width:45%; padding-right:0; }
.mkgrid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:18pt; align-items:start; page-break-inside:avoid; }
.chart { border:1px solid var(--line); border-radius:4pt; padding:8pt 11pt; }
.barchart { width:100%; border-collapse:collapse; margin-top:7pt; table-layout:fixed; }
.barchart td { text-align:center; padding:0; }
.barchart .bv { font-size:var(--fs-xs); color:var(--muted); padding-bottom:2pt; }
.barchart tr.rbars td { vertical-align:bottom; height:27mm; }
.barchart .bb { width:62%; margin:0 auto; background:#CFE8D8; border-radius:2pt 2pt 0 0; }
.barchart .bb.last { background:var(--mint-ink); }
.barchart .bl { font-size:var(--fs-xs); color:var(--muted); padding-top:3pt; }
.averif { margin:3pt 0; padding-left:15pt; font-size:var(--fs-md); }
.averif li { margin:2.5pt 0; }
.liengrid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:10pt; align-items:start; margin-bottom:4pt; }
.lienmap { position:relative; border:1px solid var(--line); border-radius:3pt; height:52mm;
  background:var(--mint-bg); overflow:hidden; }
.lienmap .mcap { position:absolute; left:0; right:0; bottom:0; }
.lienmap .zlabel { }
.lienextr { font-size:var(--fs-xs); color:var(--ink); font-style:italic; margin:6pt 0 0;
  border-left:2px solid var(--line); padding-left:8pt; line-height:1.4; }
.lgrid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:10pt; page-break-inside:avoid; }
.lcard { border:1px solid var(--line); border-radius:4pt; padding:9pt 12pt; }
.lcard .estbig { color:var(--ink); }
.lcard .estbig.pos { color:var(--mint-ink); }
.lcsub { font-size:var(--fs-sm); color:var(--muted); margin-top:4pt; line-height:1.35; }
.encart { display:flex; gap:12pt; align-items:center; border:1px solid var(--mint);
  background:var(--mint-bg); border-radius:4pt; padding:10pt 13pt; margin-top:12pt; page-break-inside:avoid; }
.enct { font-weight:700; font-size:var(--fs-lg); color:var(--ink); }
.encd { font-size:var(--fs-sm); color:var(--muted); margin-top:2pt; line-height:1.35; }
.encr { margin-left:auto; font-size:var(--fs-md); color:var(--mint-ink); font-weight:600; white-space:nowrap; }
.chip.p { border-color:var(--amber); color:var(--amber); background:var(--amber-bg); }
"""


# ANNONCE-3-FIX-3 — le cadre est LARGE (pleine largeur, ~48 mm → aspect ~3,6) ; `build_situation_map`
# rend une fenêtre FIXE (720×450). Pour une parcelle HAUTE, le recadrage à cet aspect borné à la
# fenêtre rognait le contour en haut/bas. Règle : la parcelle ENTIÈRE est toujours visible, quelle que
# soit sa forme — pour une parcelle haute, l'emprise HORIZONTALE s'élargit (plus de contexte) afin que
# TOUTE la hauteur (marge comprise) tienne. On y parvient en reculant le zoom : la parcelle occupe une
# fraction plus petite de la fenêtre, le recadrage large la contient enfin.
_PLAN_ASPECT = 3.6
_PLAN_ZOOMS = (0, -1, -2, -3)   # du plus serré au plus large


def _parcelle_dans_cadre(parcel_px, width, height, marge_px: float = 0.0) -> bool:
    """La parcelle ENTIÈRE tient-elle dans le cadre, insérée d'au moins `marge_px` ? `parcel_px` = liste
    d'anneaux [(x, y), …] en pixels de l'image RENDUE (recadrée). Un contour qui touche/déborde un bord
    (coord < marge ou > dim − marge) = parcelle rognée → False."""
    pts = [p for ring in (parcel_px or []) for p in ring]
    if not pts:
        return False
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs) >= marge_px and max(xs) <= width - marge_px
            and min(ys) >= marge_px and max(ys) <= height - marge_px)


def _choisir_cadre_plan(rendre, marge_px: float, zooms=_PLAN_ZOOMS):
    """Essaie les zooms du plus serré au plus large (`rendre(zoom_delta)` → dict plan_ortho) ; retient le
    PREMIER rendu où la parcelle entière tient dans le cadre (marge comprise). À défaut (parcelle très
    haute), le plus large essayé — la plus petite emprise, la meilleure chance d'être entière."""
    dernier = None
    for zd in zooms:
        res = rendre(zd)
        if not res or not res.get("ok"):
            continue
        dernier = res
        if _parcelle_dans_cadre(res.get("parcel_px"), res.get("width"), res.get("height"), marge_px):
            return res
    return dernier


def _img_data_uri(jpeg: bytes) -> str:
    import base64
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()


def _parcel_geojson(db, idu: str) -> str | None:
    from sqlalchemy import text
    try:
        return db.execute(text("SELECT ST_AsGeoJSON(geom) FROM parcels WHERE idu = :idu"), {"idu": idu}).scalar()
    except Exception as exc:  # noqa: BLE001
        log.warning("carte annonce %s : géométrie illisible (%s)", idu, exc)
        return None


def _carte_ortho_html(db, idu: str) -> str:
    """ANNONCE-5 — la carte ORTHO (contour parcelle entier, centré, marge). Cellule de la grille `.amaps`.
    Best-effort : réseau/géométrie absents → cellule neutre légendée (jamais d'erreur)."""
    from .rendu import esc
    gj = _parcel_geojson(db, idu)
    if gj:
        try:
            from ..api.plan_situation import plan_ortho
            from ..flash.report import storage_dir
            cd = storage_dir() / "tiles"
            res = _choisir_cadre_plan(
                lambda zd: plan_ortho(gj, cache_dir=cd, crop_margin_m=18.0, target_aspect=1.55,
                                      min_px=720, zoom_delta=zd, zoom_max=19),
                marge_px=3.0)
            if res and res.get("ok"):
                cap = esc(res.get("attribution") or "IGN BD ORTHO")
                return (f'<div class="mapcell"><img src="{_img_data_uri(res["jpeg"])}" alt="Orthophoto">'
                        f'<div class="mcap">Orthophoto · la parcelle (contour) et ses voisines · {cap}</div></div>')
        except Exception as exc:  # noqa: BLE001
            log.warning("carte ortho %s non rendue : %s (ORF-19)", idu, exc)
    return ('<div class="mapcell"><div class="mcap">Orthophoto — fond cartographique '
            'momentanément indisponible</div></div>')


def _carte_zonage_html(db, idu: str, *, zone_label: str | None = None, alea_label: str | None = None) -> str:
    """ANNONCE-5 — la carte CADASTRALE (zonage PLU + aléas), 100 % vectorielle depuis les couches servies
    (spatial_layers, hors réseau). Étiquettes zone (haut-gauche) et aléa (bas) posées EN HTML (nettes).
    Best-effort : géométrie absente → cellule neutre légendée."""
    from sqlalchemy import text
    from .rendu import esc
    gj = _parcel_geojson(db, idu)
    if gj:
        try:
            from ..api.plan_situation import plan_zonage
            nb = [r[0] for r in db.execute(text(
                "SELECT ST_AsGeoJSON(n.geom) FROM parcels n JOIN parcels p ON p.idu=:i "
                "WHERE n.idu<>:i AND ST_DWithin(n.geom_2975,p.geom_2975,80) LIMIT 80"), {"i": idu})]
            dom = db.execute(text(
                "SELECT split_part(btrim(COALESCE(sl.attrs->>'libelle',sl.name)),' ',1) "
                "FROM spatial_layers sl JOIN parcels p ON p.idu=:i "
                "WHERE sl.kind='plu_gpu_zone' AND ST_Intersects(sl.geom_2975,p.geom_2975) "
                "ORDER BY ST_Area(ST_Intersection(sl.geom_2975,p.geom_2975)) DESC LIMIT 1"), {"i": idu}).scalar()
            zones = [{"gj": r[0], "dominant": (r[1] == dom)} for r in db.execute(text(
                "SELECT ST_AsGeoJSON(ST_Intersection(sl.geom, ST_Expand(p.geom,0.004))), "
                "       split_part(btrim(COALESCE(sl.attrs->>'libelle',sl.name)),' ',1) "
                "FROM spatial_layers sl JOIN parcels p ON p.idu=:i "
                "WHERE sl.kind='plu_gpu_zone' AND ST_DWithin(sl.geom_2975,p.geom_2975,150)"), {"i": idu})]
            aleas = [r[0] for r in db.execute(text(
                "SELECT ST_AsGeoJSON(ST_Intersection(sl.geom, ST_Expand(p.geom,0.004))) "
                "FROM spatial_layers sl JOIN parcels p ON p.idu=:i "
                "WHERE sl.kind IN ('ppr','georisque_alea') AND ST_DWithin(sl.geom_2975,p.geom_2975,120) LIMIT 40"),
                {"i": idu})]
            res = plan_zonage(gj, neighbors=nb, zones=zones, aleas=aleas,
                              crop_margin_m=18.0, target_aspect=1.55, min_px=720)
            if res and res.get("ok"):
                zl = (f'<div class="zlabel">{esc(zone_label or dom)}</div>' if (zone_label or dom) else "")
                al = f'<div class="zalea">{esc(alea_label)}</div>' if alea_label else ""
                return (f'<div class="mapcell">{zl}<img src="{_img_data_uri(res["jpeg"])}" alt="Cadastre, zonage et aléas">{al}'
                        f'<div class="mcap">Cadastre, zonage PLU et aléas · DGFiP, commune, Géorisques</div></div>')
        except Exception as exc:  # noqa: BLE001
            log.warning("carte zonage %s non rendue : %s (ORF-19)", idu, exc)
    return ('<div class="mapcell"><div class="mcap">Cadastre & zonage — fond '
            'momentanément indisponible</div></div>')


def _alea_label_carte(risques: list[dict]) -> str | None:
    """Étiquette d'aléa pour la carte zonage (le 1ᵉʳ aléa de la fiche : nom + niveau), ou None."""
    if not risques:
        return None
    r0 = risques[0]
    nom, niv = r0.get("alea"), r0.get("niveau")
    if nom and niv:
        return f"{nom} · {niv}"
    return nom or None


def construire_analyse_annonce_parc(db, idu: str, *, request=None, surface_hab: float | None = None,
                                    pieces: int | None = None, ecartees=None, constat: str = "",
                                    jour: date | None = None, fige=None, honoraires=None, toutes_ventes=False,
                                    lot: str = "", source_surface: str = "") -> ResultatDoc:
    """Variante PARCELLE (entrée adresse), 2 PAGES selon la maquette. Un SEUL point de données :
    `pige.api.rapport_parcelle` (lu AUSSI par l'écran → PDF == outil). Deux cartes (ortho + cadastre /
    zonage / aléas), 6 tuiles, estimation + valeur indicative + comparables ; page 2 : foncier + risques
    + marché + à vérifier. Aucun recalcul ici. OUTILS-P0-2 (P1) — `surface_hab`, `pieces` et `ecartees`
    reprennent le scénario EXACT de l'écran (surface + pièces saisies, ventes décochées) → même méthode,
    même montant, mêmes fourchettes, mêmes ventes retenues (écran == PDF == Doc)."""
    from .blocs import annonce as bloc_annonce
    from ..api.app import parcel_fiche
    from ..pige.api import rapport_parcelle
    j = jour or today_reunion()
    fiche = parcel_fiche(idu, db=db, request=request)
    rapport = rapport_parcelle(db, idu, fiche, surface_hab=surface_hab,
                               pieces=pieces, ecartees=ecartees, **({"fige": fige} if fige is not None else {}))
    if fige is not None:
        estimation = fige.get("estimation") or {}
        if fige.get("type_bien") == "appartement":
            rapport["lot"] = lot.strip()
        if estimation.get("surface_source") == "saisie" and estimation.get("surface_utilisee_m2"):
            rapport["surface_documentee"] = estimation["surface_utilisee_m2"]
            rapport["source_surface"] = source_surface.strip()
        dv = fige.get("derniere_vente") or {}
        rapport["derniere_vente"] = {"date": dv.get("date"), "valeur": dv.get("prix_eur")}
        rapport["estimation"]["toutes_ventes"] = toutes_ventes
        rapport["estimation"]["honoraires"] = honoraires
    # CHIRURGICAL-FIX-1 (LOT K 3g) — le numéro d'Estimer change quand SON CONTENU change (surface, pièces,
    # ventes retenues…) : on rend avec un jeton, on signe le corps, puis on substitue le vrai numéro.
    miroir = (rapport.get("estimation") or {}).get("miroir") or {}
    if miroir.get("debut"):
        from ..pige.miroir import implantation
        miroir["implantations"] = [implantation(db, ref) for ref in
                                   [idu, *(v["idu"] for v in miroir["top"])]]
    rapport["constat"] = constat.strip()
    rapport["_ref_droite"] = f"{_NUMERO_PLACEHOLDER} · {j:%d/%m/%Y}"
    adresse = rapport.get("adresse") or ""
    lieu = adresse or rapport.get("commune") or idu
    carte_ortho = _carte_ortho_html(db, idu)
    carte_zon = _carte_zonage_html(db, idu, zone_label=rapport.get("zone"),
                                   alea_label=_alea_label_carte(rapport.get("risques")))
    corps = bloc_annonce.rendu_parcelle(rapport, plan_ortho_html=carte_ortho, plan_zonage_html=carte_zon)
    numero = numeros.numero_rapport("analyse-annonce", idu, j, discriminant=_signature_contenu(corps))
    corps = corps.replace(_NUMERO_PLACEHOLDER, numero)
    cart = _cart("analyse-annonce", lieu, idu, numero, j)
    html = page_html(_LABEL["analyse-annonce"][0], cart, corps, page_extra_css=_ANNONCE_PAGE_CSS)
    return ResultatDoc(html=html, valeurs={}, numero=numero, cartouche=cart,
                       contexte={"idu": idu, "adresse": adresse})


def _carte_commune_inner(commune: str | None) -> str:
    """Contenu de la carte à l'ÉCHELLE DE LA COMMUNE (variante lien : pas d'adresse → pas de parcelle).
    Repère neutre légendé (le mandat écarte le rattachement parcellaire de l'entrée lien)."""
    from .rendu import esc as _esc
    zl = f'<div class="zlabel">{_esc(commune)}</div>' if commune else ""
    return (zl + '<div class="mcap">L\'annonce ne donne pas d\'adresse : repère à l\'échelle de la commune</div>')


def construire_analyse_annonce_lien(rapport: dict, *, jour: date | None = None) -> ResultatDoc:
    """Variante LIEN (commune), 1 PAGE selon la maquette. `rapport` = la sortie ENRICHIE de
    `radar_annonce_analyser` (annonce normalisée + lectures bâti/foncière + bloc commune) — même point que
    l'écran. « Ce que dit l'annonce » + carte commune + deux lectures + « La commune » + encart."""
    from .blocs import annonce as bloc_annonce
    from .rendu import esc as _esc
    j = jour or today_reunion()
    a = (rapport or {}).get("annonce") or {}
    commune = a.get("commune") or ""
    import re as _re
    _ids = _re.findall(r"\d{6,}", a.get("url") or "")
    numero = numeros.numero_rapport("analyse-annonce", _ids[-1] if _ids else "annonce", j)
    rapport = dict(rapport or {})
    rapport["_ref_droite"] = f"{numero} · {j:%d/%m/%Y}"
    # sous-titre : « Annonce Leboncoin · relevée par le Radar LABUSE le JJ/MM/AAAA · Voir l'annonce → »
    releve = a.get("releve_le")
    releve_fr = "/".join(reversed(releve.split("-"))) if isinstance(releve, str) and "-" in releve else None
    url = a.get("url")
    lien = (f' · <a href="{_esc(url)}">Voir l\'annonce →</a>' if url else "")
    sous = ("Annonce Leboncoin"
            + (f" · relevée par le Radar LABUSE le {_esc(releve_fr)}" if releve_fr else "") + lien)
    corps = bloc_annonce.rendu_lien(rapport, plan_commune_html=_carte_commune_inner(commune), releve_html=sous)
    cart = _cart("analyse-annonce", (a.get("type") or "Annonce"), commune or "annonce", numero, j)
    html = page_html(_LABEL["analyse-annonce"][0], cart, corps, page_extra_css=_ANNONCE_PAGE_CSS)
    return ResultatDoc(html=html, valeurs={}, numero=numero, cartouche=cart,
                       contexte={"annonce": a})


def generer_pdf(db, idu: str, document: str = "dossier", *, fiche: dict | None = None,
                jour: date | None = None, chemin_pdf=None, compte_id: int | None = None):
    """Rend le PDF d'un document et, si `chemin_pdf` est donné, écrit le PDF + son archive JSON
    (reproductibilité — lot 1.6). Rend (bytes_pdf, ResultatDoc)."""
    res = construire(db, idu, document, fiche=fiche, jour=jour, compte_id=compte_id)
    pdf = render_pdf(res.html, forms=(document == "apporteur"))
    if chemin_pdf is not None:
        from pathlib import Path
        Path(chemin_pdf).write_bytes(pdf)
        j = (jour or today_reunion()).isoformat()
        archive.ecrire_archive(chemin_pdf, archive.payload_archive(
            document, idu, res.numero, res.valeurs, genere_le=j))
    return pdf, res
