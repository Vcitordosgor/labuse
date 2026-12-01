"""Pack « pré-dossier PC » (mandat wave-adresses, Lot 5) — préparatoire, PAS un dossier.

Contenu du ZIP pour UNE parcelle :
 1. CERFA n° 13406*17 (millésime vérifié le 21/08/2026, service-public.gouv.fr fiche R11637,
    vendorisé data/cerfa/) — PDF REMPLISSABLE pré-rempli des SEULS champs TERRAIN du cadre 2
    (adresse BAN du terrain + références cadastrales préfixe/section/numéro + commune) ; la
    SUPERFICIE et TOUS les champs projet/identité sont laissés VIDES (M129 §1).
 2. Plan de situation auto (fond OSM + contour de la parcelle + cadastre en libellés).
 3. Fiche des règles du zonage (PLU calibré) + liste des pièces PCMI exigées +
    servitudes connues (ABF, ENS, QPV…).

LIBELLÉ IMPÉRATIF sur CHAQUE page de chaque document (mandat §5.2). Réservé au plan
Intégral (gating stubbé Phase 0).
"""
from __future__ import annotations

import html
import io
import logging
import math
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import plans

log = logging.getLogger("labuse.pre_dossier")
router = APIRouter(prefix="/pre-dossier", tags=["pre-dossier"])

# M129 §2 : millésime vérifié le 21/08/2026 sur service-public.gouv.fr (fiche R11637). CETTE date
# est LA source unique — le LISEZMOI l'affiche à l'identique (jamais deux dates qui divergent).
# Doctrine gravée : ne JAMAIS servir un CERFA dont le millésime n'est pas confirmé (dégrader la
# pièce en INDISPONIBLE explicite, cf. pre_dossier_zip). Contrôle réseau automatique ÉCARTÉ (Vic).
CERFA_VERSION = "13406*17"
CERFA_VERIFIE_LE = "21/08/2026"     # date de vérification service-public.gouv.fr — affichée au LISEZMOI
_CERFA_DIR = Path(__file__).resolve().parents[3] / "data" / "cerfa"
_CERFA_PATH = _CERFA_DIR / "cerfa_13406-17.pdf"
# EXPORTS-REBRANCHEMENT-2 lot 4 — le CERFA par scénario : maison individuelle → 13406, collectif
# (≥ 3 logements) → 13409 (téléchargé et vendorisé à côté du 13406, mêmes champs T2* de terrain).
# `numCerfa` sert le contrôle de millésime en ligne (service-public.gouv.fr, fiche signalétique).
_CERFA_FICHIERS = {
    "13406": {"fichier": _CERFA_DIR / "cerfa_13406-17.pdf", "version": "13406*17", "num": "13406"},
    "13409": {"fichier": _CERFA_DIR / "cerfa_13409-17.pdf", "version": "13409*17", "num": "13409"},
}
_FONTS = Path(__file__).resolve().parent / "fonts"


def cerfa_millesime_perime(num_cerfa: str, version_locale: str) -> tuple[bool, str | None]:
    """EXPORTS-REBRANCHEMENT-2 lot 4 — lit le millésime COURANT du CERFA sur la fiche signalétique
    service-public.gouv.fr et le compare à notre fichier vendorisé. Rend (perime, millesime_courant).

    Doctrine : un millésime PÉRIMÉ (le courant est plus récent que le nôtre) BLOQUE la pièce (le pack
    la dégrade en INDISPONIBLE et le dit) plutôt que de servir un formulaire refusé en téléprocédure.
    MAIS le contrôle est BEST-EFFORT et NON FATAL : réseau indisponible / page illisible → (False, None)
    (on ne bloque JAMAIS sur notre incapacité à vérifier ; on sert le fichier vérifié, cf. CERFA_VERIFIE_LE).
    L'ancien « contrôle réseau écarté » (Vic) est rouvert ICI, borné à ce garde-fou non bloquant."""
    import re as _re
    import urllib.request
    url = ("https://www.formulaires.service-public.gouv.fr/gf/"
           f"showFormulaireSignaletiqueConsulter.do?numCerfa={num_cerfa}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LABUSE/1.0 (+predossier)"})
        with urllib.request.urlopen(req, timeout=6) as r:  # noqa: S310 — URL constante, https
            page = r.read(200_000).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 — réseau/timeout : on ne bloque pas sur notre incapacité à vérifier
        return (False, None)
    # le millésime apparaît « 13409*17 » (ou 13409-17) sur la fiche. On prend le PLUS ÉLEVÉ vu.
    hits = _re.findall(rf"{num_cerfa}\s*[\*x-]\s*0?(\d{{1,2}})", page)
    if not hits:
        return (False, None)
    courant = max(int(h) for h in hits)
    local = 0
    ml = _re.search(r"[\*x-]\s*0?(\d{1,2})", version_locale)
    if ml:
        local = int(ml.group(1))
    millesime_courant = f"{num_cerfa}*{courant:02d}"
    return (courant > local, millesime_courant)


_MILLESIME_CACHE: dict[str, tuple[bool, str | None]] = {}


def _millesime_perime_cache(num_cerfa: str, version_locale: str) -> tuple[bool, str | None]:
    """Cache PAR PROCESS du contrôle de millésime (une lecture réseau au plus par CERFA) — évite le
    clignotement d'une génération à l'autre. La fonction pure `cerfa_millesime_perime` reste testable."""
    key = f"{num_cerfa}:{version_locale}"
    if key not in _MILLESIME_CACHE:
        _MILLESIME_CACHE[key] = cerfa_millesime_perime(num_cerfa, version_locale)
    return _MILLESIME_CACHE[key]

LIBELLE = ("Document préparatoire établi à partir de données publiques — ne constitue "
           "pas un dossier de demande de permis. À compléter et vérifier par le "
           "pétitionnaire ou son architecte.")

#: pièces PCMI (bordereau CERFA 13406) — état RÉEL de ce que le pack fournit (M129 E.2/E.3).
#: (code, libellé, état) — l'état dit fournie / partielle / à produire, et déposable ou indicative.
PIECES_PCMI = [
    ("PCMI1", "Plan de situation du terrain",
     "FOURNIE (indicative) — 2 vues (ensemble + rapprochée), Nord + échelle ; format/échelle exacte à confirmer par le porteur."),
    ("PCMI2", "Plan de masse",
     "PARTIELLE (indicative) — état EXISTANT coté fourni ; le PROJET (implantation, cotes de la construction) reste à dessiner par le porteur."),
    ("PCMI3", "Plan en coupe du terrain et de la construction",
     "À PRODUIRE par le porteur (dépend du projet)."),
    ("PCMI4", "Notice décrivant le terrain et le projet",
     "PARTIELLE — partie TERRAIN pré-rédigée (sourcée) ; partie PROJET à compléter par le porteur."),
    ("PCMI5", "Plan des façades et des toitures", "À PRODUIRE par le porteur (dépend du projet)."),
    ("PCMI6", "Document graphique d'insertion", "À PRODUIRE par le porteur (dépend du projet)."),
    ("PCMI7", "Photographie — environnement proche",
     "PARTIELLE — carte des prises de vue RECOMMANDÉES fournie ; la photo reste à réaliser par le porteur."),
    ("PCMI8", "Photographie — paysage lointain",
     "PARTIELLE — carte des prises de vue RECOMMANDÉES fournie ; la photo reste à réaliser par le porteur."),
]


def _scenario(db: Session, idu: str) -> dict:
    """P1 — le CERFA et la liste de pièces suivent le SCÉNARIO du potentiel : un collectif (≥ 3
    logements estimés) relève du CERFA 13409 (pièces PC1-PC8), une maison individuelle du CERFA
    13406 (pièces PCMI). À défaut de scénario chiffré : maison individuelle, ANNONCÉE. Le fichier
    13409 n'est pas vendorisé — pour un collectif, le pack l'annonce et renvoie à service-public."""
    cap = None
    try:
        # session SÉPARÉE : la fiche peut lever (bug pré-existant round(double precision)) ; on ne
        # laisse jamais son erreur avorter la transaction du pré-dossier.
        from ..db import session_scope
        from .app import parcel_fiche
        with session_scope() as s2:
            pot = (parcel_fiche(idu, db=s2) or {}).get("potentiel_transformation") or {}
        c = pot.get("capacite_estimee")
        if c and not isinstance(c, bool):
            cap = int(c)
    except Exception:  # noqa: BLE001 — pas de potentiel → repli maison individuelle
        pass
    collectif = cap is not None and cap >= 3
    return {"collectif": collectif, "logements": cap,
            "cerfa": "13409" if collectif else "13406",
            "type": "collectif" if collectif else "maison individuelle"}


def _commune_de(commune: str) -> str:
    """M129-2 H.1 — « commune de X » avec l'article contracté : Le Tampon → du Tampon, Les Avirons →
    des Avirons ; La/L' (féminin, élidé) → « de La… » / « de L'… » sans contraction."""
    c = (commune or "").strip()
    if c.startswith("Le "):
        return "du " + c[3:]
    if c.startswith("Les "):
        return "des " + c[4:]
    return "de " + c


def get_db():
    from .app import get_db as _g
    yield from _g()


def _tampon_libelle() -> bytes:
    """Une page A4 transparente portant le libellé préparatoire (bandeau bas de page)."""
    from fpdf import FPDF
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_font("inter", fname=str(_FONTS / "Inter-Regular.ttf"))
    pdf.add_page()
    pdf.set_fill_color(255, 244, 214)
    pdf.rect(6, 285, 198, 8, style="F")
    pdf.set_font("inter", size=6.8)
    pdf.set_text_color(120, 90, 20)
    pdf.set_xy(8, 286.6)
    pdf.multi_cell(194, 2.6, LIBELLE, align="C")
    return bytes(pdf.output())


def _cerfa_prerempli(parcelle: dict, adresse: dict | None, cerfa_num: str = "13406") -> bytes:
    """Pré-remplit les SEULS champs TERRAIN du cadre 2 : adresse du terrain (BAN, rattachement
    automatique à vérifier) et références cadastrales (préfixe, section, numéro) + la commune.
    La SUPERFICIE n'est PAS remplie (M129 §1 : contenance à relever par le déposant). Aucun champ
    d'identité du demandeur, aucune donnée de projet. Chaque page est tamponnée du libellé
    préparatoire.

    EXPORTS-REBRANCHEMENT-2 lot 4 — `cerfa_num` ∈ {13406 (maison), 13409 (collectif)} : le 13409
    partage les mêmes champs T2* de terrain. La pièce est dégradée en INDISPONIBLE (None) si le
    fichier manque OU si son millésime est PÉRIMÉ (le courant en ligne est plus récent) — jamais un
    formulaire refusé en téléprocédure servi en silence."""
    from pypdf import PdfReader, PdfWriter
    meta = _CERFA_FICHIERS.get(cerfa_num) or _CERFA_FICHIERS["13406"]
    chemin = meta["fichier"]
    if not chemin.exists():
        # fichier absent (13409 non encore vendorisé, p. ex.) → INDISPONIBLE explicite, pack sans
        # formulaire ; jamais un CERFA douteux servi en silence, jamais tout le pack cassé.
        return None
    # millésime périmé (contrôle en ligne, best-effort, non fatal) → INDISPONIBLE + dit au LISEZMOI.
    # Le résultat est MIS EN CACHE par process (une lecture au plus par numéro de CERFA) : le contrôle
    # ne peut plus « clignoter » d'une génération à l'autre au gré du réseau (crainte de l'ancien
    # « contrôle écarté » de Vic) ; il reste non fatal (réseau coupé → servi).
    perime, _courant = _millesime_perime_cache(meta["num"], meta["version"])
    if perime:
        return None
    reader = PdfReader(str(chemin))
    writer = PdfWriter(clone_from=reader)
    idu = parcelle["idu"]
    # CHIRURGICAL-FIX-1 (LOT K 3g) — le numéro de voie garde son INDICE de répétition (bis/ter/… = champ
    # `rep`) : « 18 ter » ne perd plus son « ter » (on ne remplissait que `numero`).
    _num_voie = " ".join(x for x in ((adresse or {}).get("numero"), (adresse or {}).get("rep")) if x)
    champs = {
        # adresse du terrain (BAN si connue)
        "T2Q_numero": _num_voie,
        "T2V_voie": (adresse or {}).get("voie") or "",
        "T2W_lieudit": "",
        "T2L_localite": parcelle["commune"],
        "T2C_code": (adresse or {}).get("code_postal") or "",
        # références cadastrales — parcelle 1 (préfixe = caractères 6-8 de l'IDU)
        "T2F_prefixe": idu[5:8],
        "T2S_section": parcelle["section"] or "",
        "T2N_numero": parcelle["numero"] or "",
        # M129 §1 (arbitrage Vic) : la SUPERFICIE (T2T_superficie, D5T_total) n'est PLUS remplie.
        # Le CERFA fait CERTIFIER la superficie par le déposant ; `ST_Area(geom)` n'est pas la
        # contenance cadastrale officielle — un champ faux est pire qu'un champ vide. La contenance
        # doit être relevée par le pétitionnaire (relevé de propriété / cadastre.gouv.fr) ; cf.
        # LISEZMOI. Dette : persister le champ `contenance` de la source Etalab (cadastre_bulk.py:54)
        # relève d'un mandat ingestion + migration séparé (consigné qa/m129/).
    }
    for page in writer.pages:
        writer.update_page_form_field_values(page, champs)
    # NeedAppearances : les valeurs restent visibles dans tous les lecteurs PDF
    try:
        writer.set_need_appearances_writer(True)
    except Exception:  # noqa: BLE001 — selon version pypdf
        pass
    tampon = PdfReader(io.BytesIO(_tampon_libelle())).pages[0]
    for page in writer.pages:
        page.merge_page(tampon)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


_PAGE_CSS = """
@page {{ size: A4; margin: 16mm;
  @bottom-center {{ content: "{libelle}";
    font-family: sans-serif; font-size: 10.5px; color: #78551477; }} }}
body {{ font-family: sans-serif; color: #28322D; font-size: 10pt; }}
h1 {{ font-size: 15pt; color: #111814; border-bottom: 1.4pt solid #1E9E58;
     padding-bottom: 2mm; }}
h1, h2 {{ page-break-after: avoid; }}   /* P6 — keep-with-next : jamais un titre orphelin */
h2 {{ font-size: 11.5pt; color: #111814; }}
table {{ width: 100%; border-collapse: collapse; }}
tr {{ page-break-inside: avoid; }}      /* P6 — une ligne ne se coupe plus sur deux pages */
td, th {{ border-bottom: 0.5pt solid #D8E2DC; padding: 1.6mm 2mm 1.6mm 0;
         text-align: left; font-size: 9pt; vertical-align: top; }}
th {{ color: #5F6C65; text-transform: uppercase; font-size: 10.5px;
     border-bottom: 0.8pt solid #1E9E58; }}
.note {{ font-size: 8pt; color: #5F6C65; }}
.bandeau {{ background: #FFF4D6; border-radius: 2mm; padding: 3mm 4mm;
           font-size: 8.5pt; color: #785514; }}
"""


#: tableaux des pièces WeasyPrint dans la feuille commune (tailles de l'échelle : 11 px / 12,5 px).
_PIECE_CSS = ("table { width: 100%; border-collapse: collapse; } tr { page-break-inside: avoid; } "
              "td, th { border-bottom: 1px solid var(--line); padding: 4pt 6pt 4pt 0; text-align: left; "
              "font-size: var(--fs-sm); vertical-align: top; } "
              "th { color: var(--muted); text-transform: uppercase; font-size: var(--fs-xs); "
              "border-bottom: 1.5px solid var(--ink); } "
              "h1, h2 { page-break-after: avoid; }")


def _html_pdf(html_body: str, titre: str) -> bytes:
    from weasyprint import HTML
    from ..faits_parcelle import citer_annexes
    html_body = citer_annexes(html_body)   # EXPORTS-FIX-4 (E14) — article qui renvoie à une annexe
    # EXPORTS-DA-FIX-1 (décisions 3, 4, 6) — la feuille COMMUNE du gabarit (theme.css : Inter embarquée,
    # échelle unique, pied d'une ligne) et l'en-tête commun ; le libellé préparatoire reste, en note.
    from ..exports.rendu import FOOT_LIGNE, Cartouche, entete_marque, page_html, render_pdf
    corps = (entete_marque("Pré-dossier de permis") + f"<h1>{titre}</h1>"
             + f"<p class='note'>{LIBELLE}</p>" + html_body)
    css = _PIECE_CSS
    return render_pdf(page_html(titre, Cartouche(titre, "", FOOT_LIGNE), corps, page_extra_css=css))


def _regles_et_pieces(db: Session, idu: str, scen: dict | None = None) -> bytes:
    """Fiche des règles du zonage (PLU calibré) + servitudes connues + pièces PCMI. La fiche gagne
    les destinations autorisées, la taxe d'aménagement et la redevance d'archéologie (ce que le
    pétitionnaire découvre après le dépôt)."""
    from ..flash.data import collect_report_data
    scen = scen or {"cerfa": CERFA_VERSION, "type": "maison individuelle", "collectif": False}
    data = collect_report_data(db, idu)
    ident, pat, risq = data["identite"], data["patrimoine"], data["risques"]
    zones = "".join(f"<tr><td>{z['libelle'] or z['classe']}</td><td>{z['pct']} %</td>"
                    f"<td>{z['idurba'] or '—'}</td></tr>" for z in ident["zones"]) or \
            "<tr><td colspan='3'>Zonage non résolu</td></tr>"
    regles = ""
    if ident["regles"]:
        r = ident["regles"]
        # EXPORTS-REBRANCHEMENT-1 lot 0 — `emprise_max_m2` retiré : plus AUCUN producteur ne le
        # remplit (lecture parcel_residuel_bati supprimée en EXPORTS-1 lot 3) — la ligne était morte.
        # M129-2 A/A.3 : hauteur du PLU CALIBRÉ (source unique collect_report_data → resolve_zone),
        # égout et faîtage nommés distinctement ; plus de « hauteur max » générique (9 m). D : plus de
        # « Confiance du calibrage » (indice interne) sur un exportable.
        if r.get("hauteur_egout_m"):
            regles += f"<tr><td>Hauteur d'égout (PLU calibré)</td><td>{r['hauteur_egout_m']:g} m</td></tr>"
        if r.get("hauteur_faitage_m"):
            regles += f"<tr><td>Hauteur au faîtage (PLU calibré)</td><td>{r['hauteur_faitage_m']:g} m</td></tr>"
        # PLU-EXCEPTIONS-1 — exceptions au règlement sous la règle, en note (verbatim + article/page).
        # Aide à la lecture : n'entre dans aucun calcul (Lot C).
        import html as _html
        for e in (r.get("exceptions") or []):
            from ..exports.rendu import ref_article   # EXPORTS-DA-FIX-1 (décision 5) — format unique
            _ref = ref_article(e.get("article"), e.get("page_pdf")) if e.get("article") else ""
            regles += (f"<tr><td>Exception au règlement</td><td><em>« "
                       f"{_html.escape(e.get('texte') or '')} »</em>"
                       + (f"<br><small>{_html.escape(_ref)}</small>" if _ref else "") + "</td></tr>")
    presc = "".join(f"<li>{p['libelle']}</li>" for p in ident["prescriptions"])
    servitudes = []
    if pat and pat.get("abf"):
        servitudes.append("Abords de Monument historique (~500 m) — avis ABF probable : "
                          + ", ".join(m["name"] or "monument" for m in pat["abf"]))
    for it in (pat or {}).get("couches", []):
        servitudes.append(f"{it['label']} : {it['detail'] or 'parcelle concernée'}")
    for it in (risq or {}).get("couches", []):
        servitudes.append(f"{it['label']} : {it['detail'] or 'parcelle concernée'}")
    # SOURCES-1 lot 1 — les dispositifs du droit des sols (ER/EBC/DPU/PEB) entrent au pré-dossier
    # PC : MÊME bloc que la fiche écran (_dispositifs_block, import au call-time — le routeur est
    # monté par app, pas l'inverse). Chaque absence typée est dite, jamais un zéro.
    try:
        from .app import _dispositifs_block
        dispo = _dispositifs_block(db, idu)
    except Exception:   # noqa: BLE001 — un bloc indisponible ne casse pas le pré-dossier
        dispo = None
    if dispo:
        for e in (dispo.get("er") or []):
            servitudes.append(f"Emplacement réservé : {e.get('libelle') or 'ER'} — "
                              f"{str(e.get('part_pct')).removesuffix('.0').replace('.', ',')} % de la parcelle (surface déduite de "
                              "l'emprise constructible)")
        for e in (dispo.get("ebc") or []):
            servitudes.append(f"Espace boisé classé : {e.get('libelle') or 'EBC'} — "
                              f"{str(e.get('part_pct')).removesuffix('.0').replace('.', ',')} % de la parcelle (construction interdite "
                              "sur l'emprise boisée classée, art. L113-1 et L113-2 CU)")
        dpu = dispo.get("dpu") or {}
        if dpu.get("etat") == "servi":
            servitudes.append(("Droit de préemption urbain renforcé" if dpu.get("statut") == "renforce"
                               else "Droit de préemption urbain")
                              + " — la commune peut préempter à la vente (DIA, ~2 mois)")
        elif dpu.get("etat") == "non_determinee":
            servitudes.append(f"DPU : non déterminé — {dpu.get('detail')}")
        peb = dispo.get("peb") or {}
        if peb.get("zone") in ("A", "B", "C", "D"):
            effet = ("constructions d'habitation interdites" if peb["zone"] in ("A", "B")
                     else "isolement acoustique renforcé obligatoire" if peb["zone"] == "C"
                     else "zone d'information sur le bruit")
            servitudes.append(f"Plan d'exposition au bruit — zone {peb['zone']} : {effet} "
                              "(art. L112-10 CU)")
    # CAPACITE-1 (E1) — complétude : toute alerte DORMANTE de la fiche (`alertes_fiche`, lue en direct)
    # absente des servitudes est ajoutée (zone humide, etc.) — la fiche « Règles du zonage » porte la
    # MÊME liste que la fiche parcelle (faute AD0887 : zone humide absente de cette pièce).
    try:
        from .servitudes import alertes_fiche as _alertes_fiche
        _nt = lambda s: "".join((s or "").lower().split())[:40]
        _vus = {_nt(s) for s in servitudes}
        for _a in _alertes_fiche(db, idu):
            _cat = str(_a.get("categorie") or "")
            if _cat.startswith("Risque naturel") or _cat.startswith("PPR"):
                continue
            _eff = str(_a.get("effet") or "")
            if _eff and not any(_nt(_eff)[:30] in v for v in _vus):
                servitudes.append(f"{_eff} (contrainte dormante relevée, comme la fiche)")
                _vus.add(_nt(_eff))
    except Exception:  # noqa: BLE001
        pass
    # EXPORTS-FIX-4 (§4) — une mention par contrainte (PPR, aléa, DPU jamais répétés).
    from ..faits_parcelle import dedup_contraintes as _dedup4
    servitudes = _dedup4(servitudes)
    serv_html = "".join(f"<li>{s}</li>" for s in servitudes) or \
                "<li>Aucune servitude connue dans les couches analysées.</li>"
    # destinations autorisées + fiscalité (TA, redevance d'archéologie) — depuis la fiche parcelle.
    extra = ""
    try:
        from ..db import session_scope
        from .app import parcel_fiche
        with session_scope() as s2:      # session séparée (bug pré-existant round dans la fiche)
            f = parcel_fiche(idu, db=s2) or {}
        z0 = ((f.get("reglement_plu") or {}).get("zones") or [{}])[0]
        d = z0.get("destinations") or {}
        if d.get("autorisees"):
            extra += f"<h2>Destinations autorisées</h2><p>{' · '.join(d['autorisees'][:8])}."
            if d.get("interdites"):
                extra += f" Interdites : {' · '.join(d['interdites'])}."
            cdac = d.get("commerce_cdac") or {}
            if cdac.get("seuil_m2"):
                extra += f" CDAC au-delà de {cdac['seuil_m2']} m² de surface de vente."
            extra += "</p>"
        # RECETTE-8 W2 — le pré-dossier est PRÉPARATOIRE : aucun projet chiffré n'est saisi, la taxe
        # d'aménagement et la redevance d'archéologie (toutes deux assises sur la surface CRÉÉE)
        # ne sont donc PAS chiffrées ici. On donne le taux communal et sur quoi elles se calculeront ;
        # le montant est établi au Bilan, sur la SDP du projet.
        ta = f.get("taxe_amenagement") or {}
        if ta.get("taux_communal_pct") is not None or ta.get("taux_communal_manquant"):
            if ta.get("taux_communal_manquant"):
                ta_txt = "taux communal non renseigné pour cette commune"
            else:
                ta_txt = f"taux communal {ta['taux_communal_pct']:g} %".replace(".", ",")  # EXPORTS-FIX-5 LOT 5 — virgule décimale
            # EXPORTS-FIX-3 LOT 3f — l'assiette de la taxe d'aménagement est la SURFACE TAXABLE (somme
            # des surfaces closes et couvertes > 1,80 m de hauteur, CU art. L331-10 / L331-12),
            # DISTINCTE de la surface de plancher (le moteur taxe_amenagement le dit déjà). On ne la
            # décrit donc plus « sur la surface de plancher créée ».
            extra += (f"<h2>Fiscalité de l'opération</h2><table>"
                      f"<tr><td>Taxe d'aménagement</td><td>{ta_txt} — se calcule sur la surface "
                      f"taxable du projet (surfaces closes et couvertes de plus de 1,80 m de hauteur, "
                      f"distincte de la surface de plancher ; chiffrée au Bilan)</td></tr>"
                      f"<tr><td>Redevance d'archéologie préventive</td><td>0,40 % de l'assiette de "
                      f"la taxe d'aménagement (la surface TAXABLE, distincte de la surface de plancher) "
                      f"pour les travaux soumis à permis (CGI, gestion DGFiP depuis l'ordonnance "
                      f"2022-883) — chiffrée au Bilan</td></tr></table>")
    except Exception:  # noqa: BLE001 — enrichissement optionnel, ne casse pas la fiche
        pass
    # FAISABILITE-3 (Lot C) — le pré-dossier PC lit LE MÊME appel de faisabilité (faisabilite_scenario)
    # avec le scénario TERRAIN LIBÉRÉ par défaut, et l'écrit EN TOUTES LETTRES (le scénario, la SDP, la
    # surface à démolir). Aucun calcul propre : le moteur (parcel_faisabilite) fait tout.
    capa = ""
    try:
        from ..faisabilite.scenarios import faisabilite_scenario
        pid = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        pan = faisabilite_scenario(db, pid, "terrain_libere") if pid else None
        if pan and pan.get("constructible"):
            lg = pan.get("logements") or [0, 0]
            lg_txt = (f" · {lg[0]}" + ("" if lg[0] == lg[1] else f"–{lg[1]}") + " logement(s)") if max(lg) > 0 else ""
            demo = pan.get("surface_a_demolir_m2")
            # CAPACITE-1 (LOT C) — la capacité du pré-dossier est LA « surface à retenir » (RÈGLE UNIQUE,
            # même fonction que le Dossier/Comparatif/Étude) : estimation rapide, ou scénario d'implantation
            # quand le stationnement est déduit — jamais le plus grand chiffre nu. B1 : « estimation », pas
            # « maximale réglementaire » ni « jusqu'à » (l'occupation du gabarit est une hypothèse).
            from ..faisabilite.surface_retenue import estimation_rapide_m2, surface_a_retenir
            from ..exports.etude_faisabilite import scenario_etude_persiste
            _est = estimation_rapide_m2(db, idu)
            _scn = scenario_etude_persiste(db, idu)
            _sar = surface_a_retenir(_est, _scn) if (_est not in (None, "") or _scn is not None) else None
            _demo_txt = f" Surface à démolir estimée : ~{demo:g} m² (à chiffrer)." if demo else ""
            _sar_html = (f" <b>{_sar['phrase']}</b>"
                         if isinstance(_sar, dict) and _sar.get("phrase") else "")
            capa = (f"<h2>Capacité constructible — scénario « terrain libéré »</h2>"
                    f"<p>Scénario retenu : <b>terrain libéré</b> (l'enveloppe du terrain, bâti existant "
                    f"compté à 0). Surface de plancher estimée <b>~{pan['sdp_possible_m2']:g} m²</b>{lg_txt}."
                    f"{_demo_txt}{_sar_html} "
                    "Pré-faisabilité sur règlement public (estimation, pas un certificat d'urbanisme).</p>")
        elif pan and not pan.get("logement_autorise"):
            capa = ("<h2>Capacité constructible</h2><p>Logement non autorisé dans cette zone "
                    "(habitat interdit au règlement).</p>")
    except Exception:  # noqa: BLE001 — la capacité est un enrichissement, ne casse pas le pré-dossier
        capa = ""
    # EXPORTS-FIX-5 LOT 2 — réserve d'ouverture AU : le pré-dossier imprime le MÊME verdict de capacité que
    # le Dossier, le Bilan et le Comparatif (`garde_fou_bilan`, source unique) — le plancher y est une
    # hypothèse, la condition d'ouverture est dite. Jamais une « surface de plancher estimée » sèche.
    try:
        from ..bilan.reperes import garde_fou_bilan
        with db.begin_nested():
            _g = garde_fou_bilan(db, idu)
        if _g.get("reserves_au"):
            capa = (f"<h2>Capacité constructible — à vérifier</h2><p><b>{html.escape(_g['lecture_capacite'])}</b> "
                    "Pré-faisabilité sur règlement public (estimation, pas un certificat d'urbanisme).</p>")
    except Exception:  # noqa: BLE001 — garde indisponible : on garde la capacité du moteur
        pass
    pieces = "".join(f"<tr><td>{c}</td><td>{lib}</td><td>{etat}</td></tr>"
                     for c, lib, etat in PIECES_PCMI)
    body = (f"<h2>Zonage du document d'urbanisme</h2>"
            f"<table><tr><th>Zone</th><th>Part</th><th>Document</th></tr>{zones}</table>"
            + (f"<h2>Règles calibrées LABUSE</h2><table>{regles}</table>"
               f"<p class='note'>Les règles complètes du règlement (retraits, prospects, "
               f"servitudes) peuvent modifier ces valeurs.</p>" if regles else "")
            + (f"<h2>Prescriptions graphiques</h2><ul>{presc}</ul>" if presc else "")
            + f"<h2>Servitudes et périmètres connus</h2><ul>{serv_html}</ul>"
            + capa
            + extra
            + f"<h2>Pièces à joindre (CERFA {scen['cerfa']}, {scen['type']})</h2>"
            + (f"<p class='note'>Scénario retenu : collectif → dépôt sur CERFA 13409 (pièces PC1 à "
               f"PC8), à récupérer sur service-public.gouv.fr. Le bordereau ci-dessous est celui de "
               f"la maison individuelle (13406).</p>" if scen.get("collectif") else "")
            + f"<table><tr><th>Code</th><th>Pièce</th><th>État</th></tr>{pieces}</table>")
    return _html_pdf(body, f"Règles du zonage — parcelle {idu}")


def _enveloppe_reglementaire(db: Session, idu: str) -> bytes | None:
    """GABARIT-5 lot D — page « Enveloppe réglementaire selon les règles intégrées » : le MÊME plan 2D
    (SVG) que la fiche + les 4 chiffres + les règles appliquées / non intégrées + les sources. AIDE À
    LA LECTURE du règlement, PAS un plan de masse (le titre et la phrase le disent). Si le gabarit est
    bloqué (calcul incomplet), la page N'EST PAS produite → None (et le sommaire ne la cite pas)."""
    from ..gabarit.builder import build_gabarit_input, deduire_bati_de_zone, rescale_zone_contenance
    from ..gabarit.engine import compute_gabarit
    from ..gabarit.plan_svg import gabarit_svg

    build = build_gabarit_input(db, idu)
    if build is None or build.blocking:
        return None
    res = compute_gabarit(build.input)
    if res.status != "ok":
        return None
    # DOCS-COHERENCE-1 (A3, arbitrage) — le CERFA LIT la valeur du Gabarit (un seul calcul) : même
    # pipeline que le document Gabarit (zone recalée à la contenance, puis bâti existant déduit).
    try:
        rescale_zone_contenance(db, idu, res)
        deduire_bati_de_zone(res)
    except Exception:  # noqa: BLE001 — jamais un 500 ; repli sur la zone brute
        pass
    svg = gabarit_svg(res, width=460, height=340) or ""

    def _m2(v):
        # DOCS-COHERENCE-1 (formats) — milliers en espace insécable FR : « 2 458 m² », jamais « 2458 ».
        return "Non réglementé" if v is None else f"{round(v):,} m²".replace(",", " ")
    plafond = "Non réglementé" if res.plafondEmpriseStatus == "absent" else _m2(res.plafondEmpriseM2)
    # A7 (arbitrage) — le CERFA affiche les DEUX hauteurs, « 9 m au faîtage · 6 m à l'égout ».
    if res.hauteurStatus == "not_integrated":
        hauteur = "Non chiffrée (prospect L ≥ H)"
    else:
        _h = []
        if res.hauteurReglementaireM is not None:
            _h.append(f"{res.hauteurReglementaireM:g} m au faîtage")
        if getattr(res, "hauteurEgoutM", None) is not None:
            _h.append(f"{res.hauteurEgoutM:g} m à l'égout")
        hauteur = " · ".join(_h) or "—"
    # A3 — zone d'implantation « terrain libéré » (X = zone + bâti retranché) + « bâti existant déduit » (Y).
    _zy = res.zoneImplantationM2
    _zbd = getattr(res, "batiDeduitM2", None)
    _zx = (_zy or 0) + (_zbd or 0)
    _zone_rows = f"<tr><td>Zone d'implantation, terrain libéré</td><td>{_m2(_zx)}</td></tr>"
    if _zbd:
        _zone_rows += f"<tr><td>Zone d'implantation, bâti existant déduit</td><td>{_m2(_zy)}</td></tr>"
    chiffres = (
        f"<tr><td>Surface de la parcelle</td><td>{_m2(res.surfaceParcelleM2)}</td></tr>"
        f"{_zone_rows}"
        f"<tr><td>Plafond d'emprise au sol</td><td>{plafond}</td></tr>"
        f"<tr><td>Hauteur réglementaire</td><td>{hauteur}</td></tr>")
    # DOCS-COHERENCE-1 (D1) — UNE SEULE ligne « Recul voie » à l'affichage : le moteur garde deux règles
    # (voie cadastrée + emprise publique) car elles portent des arêtes/setbacks distincts, mais pour le
    # lecteur c'est le MÊME recul ; on fusionne les « Recul voie… » en une seule ligne (la plus complète).
    _reculs = [r for r in res.appliedRules if str(getattr(r, "label", "") or "").startswith("Recul voie")]
    _recul_det = None
    if _reculs:
        _exact = next((r for r in _reculs if r.label == "Recul voie"), _reculs[0])
        _recul_det = getattr(_exact, "detail", None)
    _appl_rules, _vu_recul = [], False
    for r in res.appliedRules:
        if not getattr(r, "label", None):
            continue
        if str(r.label).startswith("Recul voie"):
            if _vu_recul:
                continue
            _vu_recul = True
            _appl_rules.append(("Recul voie", _recul_det))
        else:
            _appl_rules.append((r.label, getattr(r, "detail", None)))
    appl = "".join(f"<li>{lbl}{(' — ' + det) if det else ''}</li>" for lbl, det in _appl_rules)
    non_int = "".join(f"<li>{r.label}</li>" for r in (res.nonIntegratedRules or []) if r.label)
    # les sources vivent sur chaque règle servie (le contrat de SORTIE n'a pas de catalogue global)
    seen, src_items = set(), []
    for r in list(res.appliedRules) + list(res.nonIntegratedRules or []):
        s = getattr(r, "source", None)
        if s and s.document and s.document not in seen:
            seen.add(s.document)
            src_items.append(f"<li>{s.document}{(' — ' + s.provider) if s.provider else ''}</li>")
    srcs = "".join(src_items)
    body = (
        "<p class='note'>Aide à la lecture du règlement — <strong>ce n'est pas un plan de masse</strong>. "
        "La « zone d'implantation » est l'enveloppe où une construction pourrait prendre place selon les "
        "seules règles intégrées ci-dessous (reculs, exclusions) ; elle ne préjuge d'aucun projet.</p>"
        f"<div style='text-align:center;margin:8px 0'>{svg}</div>"
        f"<h2>Chiffres du gabarit</h2><table>{chiffres}</table>"
        + (f"<h2>Règles appliquées</h2><ul>{appl}</ul>" if appl else "")
        + (f"<h2>Règles connues, non intégrées</h2><ul>{non_int}</ul>" if non_int else "")
        + (f"<h2>Sources</h2><ul>{srcs}</ul>" if srcs else ""))
    return _html_pdf(body, f"Enveloppe réglementaire selon les règles intégrées — parcelle {idu}")


# ─────────────────────────── pièces graphiques fpdf2 (Nord + échelle) ───────────────────────────
# Réutilisent le générateur de plan du premium (plan_ortho → ortho IGN + contour) et son tracé
# Nord + échelle (repris de pdf_premium._bloc_plan) — jamais réécrit, jamais un fournisseur de tuiles
# appelé en direct. Chaque page porte le libellé préparatoire (footer).
_ENCRE = (40, 50, 45)


def _pdf_a4():
    from fpdf import FPDF

    class _Doc(FPDF):
        def header(self):
            # EXPORTS-DA-FIX-1 (décision 3) — l'en-tête commun du gabarit : « LABUSE » + nom du document à
            # l'encre, filet vert LABUSE dessous (mêmes couleurs que theme.css .brand).
            self.set_xy(self.l_margin, 8)
            self.set_text_color(28, 35, 32)
            self.set_font("display", size=10.125)
            self.cell(self.get_string_width("LABUSE") + 3.5, 4.5, "LABUSE")
            self.set_font("inter", size=8.25)
            self.cell(90, 4.5, "PRÉ-DOSSIER DE PERMIS")
            try:   # la date de la donnée servie, comme l'en-tête commun (rendu.entete_marque)
                from ..exports.builder import _donnees_labuse_au
                _au = _donnees_labuse_au()
            except Exception:  # noqa: BLE001
                _au = None
            if _au:
                self.set_font("inter", size=7.875)
                self.set_text_color(107, 116, 110)
                self.cell(0, 4.5, f"données à jour au {_au}", align="R")
            self.set_draw_color(74, 222, 128)
            self.set_line_width(0.7)
            self.line(self.l_margin, 14, self.w - self.r_margin, 14)
            # le libellé préparatoire (autrefois sur la bande jaune du pied), sous l'en-tête, texte inchangé
            self.set_xy(self.l_margin, 15.5)
            self.set_font("inter", size=7.875)
            self.set_text_color(107, 116, 110)
            self.multi_cell(self.w - self.l_margin - self.r_margin, 3.4, LIBELLE)
            self.set_y(self.get_y() + 2)

        def footer(self):
            # EXPORTS-DA-FIX-1 (décision 4) — le pied UNIQUE du gabarit : la mention d'une ligne à gauche,
            # la pagination à droite, 10,5 px gris (plus de bande jaune) ; le libellé préparatoire est
            # imprimé sous le titre de chaque pièce.
            from ..exports.rendu import FOOT_LIGNE
            self.set_y(-12)
            self.set_font("inter", size=7.875)
            self.set_text_color(107, 116, 110)
            self.set_x(self.l_margin)
            self.cell(self.w - self.l_margin - self.r_margin - 14, 4, FOOT_LIGNE)
            self.cell(14, 4, f"{self.page_no()} / {{nb}}", align="R")

    pdf = _Doc(format="A4")
    pdf.alias_nb_pages()
    pdf.set_margins(16, 10, 16)   # EXPORTS-DA-FIX-1 — marges du gabarit (45 pt)
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_font("inter", fname=str(_FONTS / "Inter-Regular.ttf"))
    pdf.add_font("mono", fname=str(_FONTS / "JetBrainsMono-Regular.ttf"))
    # DOCS-DA-1 — une seule famille d'affichage : Inter (gras). Plus de Space Grotesk.
    pdf.add_font("display", fname=str(_FONTS / "Inter-Bold.ttf"))
    return pdf


def _nord_echelle(pdf, y0: float, disp_w: float, disp_h: float, plan: dict, x_img: float = 16) -> None:
    """Barre d'échelle (bas-gauche, valeur ronde) + flèche Nord (haut-droite) — repris de premium.
    `x_img` : bord gauche de l'image (l'image peut être recentrée si recadrée « portrait »)."""
    mm_par_srcpx = disp_w / plan["width"]
    mpp = plan.get("metres_par_px")
    if mpp:
        m_par_mm = mpp / mm_par_srcpx
        cible_m = 28 * m_par_mm
        p = 10 ** math.floor(math.log10(cible_m)) if cible_m > 0 else 1
        nice = next((f * p for f in (5, 2, 1) if f * p <= cible_m), p)
        bar_mm = nice / m_par_mm
        bx, by = x_img + 4, y0 + disp_h - 6
        pdf.set_fill_color(255, 255, 255)
        pdf.rect(bx - 2, by - 3.4, bar_mm + 4, 6.4, style="F")
        pdf.set_draw_color(*_ENCRE)
        pdf.set_line_width(0.5)
        pdf.line(bx, by, bx + bar_mm, by)
        pdf.line(bx, by - 1.2, bx, by + 1.2)
        pdf.line(bx + bar_mm, by - 1.2, bx + bar_mm, by + 1.2)
        pdf.set_font("mono", size=7.875)
        pdf.set_text_color(*_ENCRE)
        pdf.set_xy(bx, by - 3.4)
        pdf.cell(bar_mm, 2.2, f"{round(nice)} m", align="C")
        pdf.set_line_width(0.2)
    nx = x_img + disp_w - 8
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(nx, y0 + 2, 6, 8, style="F")
    pdf.set_font("mono", size=7.875)
    pdf.set_text_color(*_ENCRE)
    pdf.set_xy(nx, y0 + 2.2)
    pdf.cell(6, 3.4, "N", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_xy(nx, y0 + 5.4)
    pdf.cell(6, 3.4, "^", align="C")


def _nord_echelle_mm(pdf, ox: float, oy: float, draw_w: float, draw_h: float, mm_par_m: float) -> None:
    """Barre d'échelle + Nord pour un DESSIN VECTORIEL (échelle mm/m connue) — plan de masse PCMI2."""
    cible_m = 28 / mm_par_m
    p = 10 ** math.floor(math.log10(cible_m)) if cible_m > 0 else 1
    nice = next((f * p for f in (5, 2, 1) if f * p <= cible_m), p)
    bar_mm = nice * mm_par_m
    bx, by = ox, oy + draw_h + 10
    pdf.set_draw_color(*_ENCRE)
    pdf.set_line_width(0.5)
    pdf.line(bx, by, bx + bar_mm, by)
    pdf.line(bx, by - 1.2, bx, by + 1.2)
    pdf.line(bx + bar_mm, by - 1.2, bx + bar_mm, by + 1.2)
    pdf.set_font("mono", size=7.875)
    pdf.set_text_color(*_ENCRE)
    pdf.set_xy(bx, by - 3.6)
    pdf.cell(bar_mm, 2.4, f"{round(nice)} m", align="C")
    pdf.set_line_width(0.2)
    pdf.set_font("mono", size=8.25)
    pdf.set_xy(ox + draw_w - 4, oy - 1)
    pdf.cell(6, 3.4, "N", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_xy(ox + draw_w - 4, oy + 2.2)
    pdf.cell(6, 3.4, "^", align="C")


def _carte_page(pdf, titre: str, sous_titre: str, plan: dict, note: str,
                cotes=None) -> None:
    """Une page : titre + sous-titre + carte (ortho + contour) + Nord + échelle + note de source.
    `cotes(pdf, x0, y0, scale)` : rappel optionnel pour tracer des cotes sur la carte (PCMI2)."""
    pdf.add_page()
    pdf.set_font("display", size=15)
    pdf.set_text_color(17, 24, 20)
    pdf.set_x(16)
    pdf.cell(0, 7, titre, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("inter", size=9.375)
    pdf.set_text_color(95, 108, 101)
    pdf.set_x(16)
    pdf.multi_cell(pdf.w - 32, 4, sous_titre, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    disp_w = pdf.w - 32
    if plan.get("ok"):
        y0 = pdf.get_y()
        disp_h = disp_w * (plan["height"] / plan["width"])
        x_img = 16
        # M129-3 : borner par la HAUTEUR dispo (image recadrée parfois « portrait ») pour que Nord,
        # échelle et note restent sur LA MÊME page — jamais de pages vides poussées par un débordement.
        avail_h = pdf.h - y0 - 40
        if disp_h > avail_h:
            disp_h = avail_h
            disp_w = disp_h * (plan["width"] / plan["height"])
            x_img = (pdf.w - disp_w) / 2
        pdf.image(io.BytesIO(plan["jpeg"]), x=x_img, y=y0, w=disp_w, h=disp_h)
        if cotes:
            cotes(pdf, x_img, y0, disp_w / plan["width"])
        _nord_echelle(pdf, y0, disp_w, disp_h, plan, x_img=x_img)
        pdf.set_y(y0 + disp_h + 1.5)
        pdf.set_font("inter", size=7.875)
        pdf.set_text_color(120, 130, 124)
        pdf.set_x(16)
        pdf.multi_cell(pdf.w - 32, 3.2,
                       f"Fond : {plan.get('attribution') or 'IGN — BD ORTHO'}. {note}",
                       new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.set_font("inter", size=8.25)
        pdf.set_text_color(150, 90, 40)
        pdf.set_x(16)
        pdf.multi_cell(pdf.w - 32, 4,
                       f"Carte indisponible — {plan.get('echec', 'raison inconnue')}. "
                       "Le pétitionnaire fournira cette vue.", new_x="LMARGIN", new_y="NEXT")


def _tiles_dir():
    from ..flash.report import storage_dir
    return storage_dir() / "tiles"


def _bati_geojson(db: Session, idu: str) -> str | None:
    """Emprise du bâti existant (BD TOPO, spatial_layers kind='batiment') intersectant la parcelle,
    en GeoJSON WGS84 — pour le plan de masse de l'existant (PCMI2)."""
    row = db.execute(text(
        """SELECT ST_AsGeoJSON(ST_Transform(ST_Union(sl.geom_2975), 4326), 7) AS gj
           FROM spatial_layers sl JOIN parcels p ON ST_Intersects(sl.geom_2975, p.geom_2975)
           WHERE sl.kind = 'batiment' AND p.idu = :idu"""), {"idu": idu}).scalar()
    return row


def _terrain_dims(db: Session, idu: str, fiche: dict | None = None) -> dict:
    """Enveloppe rectangulaire du terrain (bbox, mètres vrais 2975) + surface et emprise bâtie.
    EXPORTS-REBRANCHEMENT-1 lot 3 — surface et emprise viennent de LA FICHE (`surface_m2`,
    `le_bien.emprise_batie_m2` : les mêmes robinets que l'écran et le Dossier — plus de
    recalcul propre au pré-dossier) ; la bbox reste géométrique (une COTE de dessin, pas une
    donnée du registre). Repli SQL historique si la fiche n'est pas fournie (M129-2 E :
    emprise clippée à la parcelle)."""
    r = db.execute(text(
        """SELECT round((ST_XMax(geom_2975) - ST_XMin(geom_2975))::numeric) AS larg,
                  round((ST_YMax(geom_2975) - ST_YMin(geom_2975))::numeric) AS prof,
                  round(ST_Area(geom_2975)::numeric) AS surface
           FROM parcels WHERE idu = :idu"""), {"idu": idu}).mappings().first() or {}
    _int = lambda v: int(v) if v is not None else None    # noqa: E731 — cast Decimal → int
    if fiche:
        surf = fiche.get("surface_m2")
        emp = (fiche.get("le_bien") or {}).get("emprise_batie_m2")
        return {"largeur_m": _int(r.get("larg")), "profondeur_m": _int(r.get("prof")),
                "surface_m2": _int(round(float(surf))) if surf is not None else _int(r.get("surface")),
                "emprise_batie_m2": _int(emp)}
    emp = db.execute(text(
        # CORRECTION-2 LOT 1 — même règle que bati.emprise_bati_bdtopo_m2 (union : la BD TOPO est
        # chargée en double/triple par commune, le sum comptait 2 à 3 fois le bâti).
        """SELECT round(coalesce(ST_Area(ST_Union(ST_Intersection(sl.geom_2975, p.geom_2975))), 0)) AS emprise
           FROM spatial_layers sl JOIN parcels p ON ST_Intersects(sl.geom_2975, p.geom_2975)
           WHERE sl.kind = 'batiment' AND p.idu = :idu"""), {"idu": idu}).scalar()
    return {"largeur_m": _int(r.get("larg")), "profondeur_m": _int(r.get("prof")),
            "surface_m2": _int(r.get("surface")), "emprise_batie_m2": _int(emp)}


def _pcmi1(parcelle: dict) -> bytes:
    """A (PCMI1) — plan de situation aux normes : DEUX vues (ensemble + rapprochée), Nord + échelle."""
    from .plan_situation import plan_ortho
    cd = _tiles_dir()
    gj = parcelle["geojson"]
    ens = plan_ortho(gj, cd, zoom_delta=-3)
    rap = plan_ortho(gj, cd, zoom_delta=0)
    pdf = _pdf_a4()
    ref = f"{parcelle['commune']} · section {parcelle['section']} n° {parcelle['numero']}"
    _carte_page(pdf, "PCMI1 — Plan de situation du terrain",
                f"Vue d'ensemble — situer la parcelle dans la commune. {ref}.", ens,
                "Contour parcellaire (cadastre) sur orthophotographie. Vue indicative — "
                "l'échelle graphique fait foi, à confirmer par le pétitionnaire.")
    _carte_page(pdf, "PCMI1 — Plan de situation du terrain",
                f"Vue rapprochée — situer la parcelle dans le quartier. {ref}.", rap,
                "Contour parcellaire (cadastre) sur orthophotographie. Échelle graphique et Nord "
                "présents ; à confirmer par le pétitionnaire.")
    return bytes(pdf.output())


def _rings_2975(gj_str: str | None) -> list[list[tuple[float, float]]]:
    """Anneaux extérieurs (x, y en mètres 2975) d'un GeoJSON Polygon/MultiPolygon."""
    if not gj_str:
        return []
    import json
    g = json.loads(gj_str)
    t = g.get("type")
    coords = g.get("coordinates") or []
    if t == "Polygon":
        return [[(float(x), float(y)) for x, y in coords[0]]] if coords else []
    if t == "MultiPolygon":
        return [[(float(x), float(y)) for x, y in poly[0]] for poly in coords if poly]
    return []


def _pcmi2(db: Session, parcelle: dict, fiche: dict | None = None) -> bytes:
    """B (PCMI2) — plan de masse de l'ÉTAT EXISTANT, coté. M129-2 C : DESSIN VECTORIEL (contour
    cadastral + bâti) à une ÉCHELLE du domaine plan de masse (1/200–1/500), qui remplit la feuille —
    l'ortho plafonne à z18 (flou au recadrage serré). Cotes lisibles, Nord + barre d'échelle. La
    partie PROJET reste vide : c'est au pétitionnaire de la dessiner."""
    idu = parcelle["idu"]
    dims = _terrain_dims(db, idu, fiche)
    pgj = db.execute(text("SELECT ST_AsGeoJSON(geom_2975, 2) FROM parcels WHERE idu = :i"),
                     {"i": idu}).scalar()
    # P4 — les bâtiments RESTENT DISTINCTS (ST_Collect, pas ST_Union) : la fiche dit 2 bâtiments,
    # le plan de masse en montre 2 (CollectionExtract=3 ne garde que les polygones).
    bgj = db.execute(text(
        """SELECT ST_AsGeoJSON(ST_CollectionExtract(
                    ST_Collect(ST_Intersection(sl.geom_2975, p.geom_2975)), 3), 2)
           FROM spatial_layers sl JOIN parcels p ON ST_Intersects(sl.geom_2975, p.geom_2975)
           WHERE sl.kind = 'batiment' AND p.idu = :i"""), {"i": idu}).scalar()
    pr = _rings_2975(pgj)
    br = _rings_2975(bgj)
    pdf = _pdf_a4()
    pdf.add_page()
    pdf.set_font("display", size=15)
    pdf.set_text_color(17, 24, 20)
    pdf.set_x(16)
    pdf.cell(0, 7, "PCMI2 — Plan de masse (état existant, indicatif)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("inter", size=9.375)
    pdf.set_text_color(95, 108, 101)
    pdf.set_x(16)
    pdf.multi_cell(pdf.w - 32, 4, f"État EXISTANT : contour cadastral + bâti existant (BD TOPO). "
                   f"Commune {_commune_de(parcelle['commune'])} · section {parcelle['section']} "
                   f"n° {parcelle['numero']}.", new_x="LMARGIN", new_y="NEXT")
    if pr:
        pts = [q for r in pr for q in r]
        minx, maxx = min(x for x, _ in pts), max(x for x, _ in pts)
        miny, maxy = min(y for _, y in pts), max(y for _, y in pts)
        w_m, h_m = max(1.0, maxx - minx), max(1.0, maxy - miny)
        y_top = pdf.get_y() + 3
        avail_w, avail_h = pdf.w - 40, pdf.h - y_top - 60      # marge pour cotes + bloc texte
        # échelle : mm/m au plus proche palier normalisé (1/500=2, 1/250=4, 1/200=5, 1/100=10 mm/m)
        fit = min(avail_w / w_m, avail_h / h_m) * 0.92
        mm_par_m = next((s for s in (10, 5, 4, 2, 1) if s <= fit), 1)
        denom = round(1000 / mm_par_m)
        draw_w, draw_h = w_m * mm_par_m, h_m * mm_par_m
        ox = 20 + max(0, (avail_w - draw_w) / 2)
        oy = y_top + 4

        def _P(x, y):                                          # mètres 2975 → mm page (Nord en haut)
            return ox + (x - minx) * mm_par_m, oy + (maxy - y) * mm_par_m
        # bâti (aplat gris) SOUS le contour
        pdf.set_fill_color(150, 158, 152)
        pdf.set_draw_color(90, 98, 92)
        pdf.set_line_width(0.2)
        for r in br:
            pdf.polygon([_P(x, y) for x, y in r], style="DF")
        # contour parcellaire (mint épais)
        pdf.set_draw_color(74, 222, 128)
        pdf.set_line_width(0.8)
        for r in pr:
            pts_mm = [_P(x, y) for x, y in r]
            pdf.polygon(pts_mm, style="D")
        # cotes hors-tout (largeur sous, profondeur à gauche) — lisibles, hors du bâti
        pdf.set_draw_color(*_ENCRE)
        pdf.set_line_width(0.3)
        x1, x2 = ox, ox + draw_w
        yb = oy + draw_h
        pdf.line(x1, yb + 3, x2, yb + 3)
        pdf.line(x1 - 3, oy, x1 - 3, yb)
        pdf.set_font("mono", size=7.875)
        pdf.set_text_color(*_ENCRE)
        pdf.set_xy(x1, yb + 3.4)
        pdf.cell(draw_w, 3, f"{int(round(w_m))} m", align="C")             # cote largeur (horizontale)
        # M129-3 §2 : la cote VERTICALE (profondeur) est LIBELLÉE, même style — à gauche du trait.
        pdf.set_xy(x1 - 16, oy + draw_h / 2 - 1.5)
        pdf.cell(11, 3, f"{int(round(h_m))} m", align="R")
        # barre d'échelle + Nord + mention d'échelle (sous la barre, sans chevauchement)
        _nord_echelle_mm(pdf, ox, oy, draw_w, draw_h, mm_par_m)
        pdf.set_xy(20, oy + draw_h + 16)
        pdf.set_font("inter", size=7.875)
        pdf.set_text_color(95, 108, 101)
        pdf.cell(0, 4, f"Échelle ~1/{denom} — contour cadastral (IGN), bâti existant en gris (BD TOPO). "
                 f"Emprise du terrain {int(round(w_m))} × {int(round(h_m))} m.",
                 new_x="LMARGIN", new_y="NEXT")
        pdf.set_y(oy + draw_h + 22)
    else:
        pdf.set_font("inter", size=8.25)
        pdf.set_text_color(150, 90, 40)
        pdf.set_x(16)
        pdf.multi_cell(pdf.w - 32, 4, "Contour cadastral indisponible — plan de masse non traçable.",
                       new_x="LMARGIN", new_y="NEXT")
    # ce que la pièce EST / n'est PAS
    pdf.ln(2)
    pdf.set_font("inter", size=8.25)
    pdf.set_text_color(40, 50, 45)
    pdf.set_x(16)
    d = dims
    # M129-2 F : la bbox est une ENVELOPPE rectangulaire — dite comme telle, avec la surface RÉELLE
    # du terrain (non rectangulaire). M129-2 E : emprise bâtie CLIPPÉE à la parcelle.
    faits = (f"Enveloppe rectangulaire du terrain (le terrain n'est pas rectangulaire) : "
             f"~{int(d['largeur_m'])} × ~{int(d['profondeur_m'])} m"
             + (f" ; surface réelle ~{int(d['surface_m2'])} m². " if d.get("surface_m2") else ". ")
             if d.get("largeur_m") and d.get("profondeur_m") else "")
    emp = (f"Emprise bâtie existante DANS la parcelle : ~{int(d['emprise_batie_m2'])} m² (BD TOPO). "
           if d.get("emprise_batie_m2") else "")
    pdf.multi_cell(pdf.w - 32, 4.2,
                   f"{faits}{emp}\n\nCE QUE CETTE PIÈCE EST : l'état EXISTANT du terrain (contour "
                   "cadastral et bâti relevé). CE QU'ELLE N'EST PAS : le plan de masse du PROJET "
                   "(implantation, cotes de la construction projetée, reculs, réseaux raccordés) — "
                   "à dessiner par le pétitionnaire ou son architecte.", new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def _pcmi4(db: Session, idu: str, parcelle: dict, adr: dict | None = None,
           fiche: dict | None = None) -> bytes:
    """C (PCMI4) — notice décrivant le TERRAIN, pré-rédigée (partie projet laissée vide).
    Chaque affirmation porte sa source ; aucun verdict, aucune appréciation (doctrine). P3 : la
    notice reprend l'adresse, le PPR (zone bleue), le bruit, les servitudes (SUP/PM1), l'ABF —
    ce que l'instructeur vérifie — avec des sources publiques nommées (DEAL, Cerema, Mérimée)."""
    from ..flash.data import collect_report_data
    data = collect_report_data(db, idu)
    ident = data.get("identite") or {}
    terr = data.get("terrain") or {}
    lignes = []
    zone = (ident.get("zones") or [{}])[0]
    if zone.get("libelle") or zone.get("classe"):
        lignes.append(("Situation et zonage",
                       f"Parcelle {idu}, commune {_commune_de(parcelle['commune'])}, section "
                       f"{parcelle['section']} n° {parcelle['numero']}. Zone du document d'urbanisme : "
                       f"{zone.get('libelle') or zone.get('classe')}.", "cadastre · PLU (GPU)"))
    pente = terr.get("pente") or {}
    if pente.get("moy_deg") is not None:
        lignes.append(("Topographie",
                       f"Pente moyenne du terrain d'environ {pente.get('moy_pct', '?')} % "
                       f"({pente['moy_deg']}°).", "RGE ALTI 5 m (IGN)"))
    if terr.get("canopee") and terr["canopee"].get("ombrage_pct") is not None:
        lignes.append(("Végétation",
                       f"Couvert arboré estimé à ~{terr['canopee']['ombrage_pct']} % de la parcelle.",
                       "détection canopée (ortho)"))
    dims = _terrain_dims(db, idu, fiche)
    if dims.get("emprise_batie_m2"):
        lignes.append(("Bâti existant",
                       f"Emprise bâtie existante estimée à ~{int(dims['emprise_batie_m2'])} m² (au sol).",
                       "BD TOPO (IGN)"))
    via = terr.get("viabilisation") or {}
    if via.get("libelle"):
        preuves = " ; ".join(pr["libelle"] for pr in (via.get("preuves") or [])[:3])
        lignes.append(("Accès et réseaux",
                       f"{via['libelle']}." + (f" Indices : {preuves}." if preuves else ""),
                       "viabilisation LABUSE (voirie, bâti, permis, assainissement)"))
    anc = terr.get("anc") or {}
    if anc.get("libelle"):
        # M129-2 B : la SOURCE réellement interrogée (souvent INSEE RP2022 EGOUL par IRIS, le zonage
        # assainissement étant NON DISPONIBLE sur ces communes), et la PHRASE qui porte le garde-fou
        # « taux de SECTEUR, pas la parcelle — à vérifier auprès du SPANC » (jamais un constat parcelle).
        lignes.append(("Assainissement",
                       anc.get("phrase") or f"{anc['libelle']}.",
                       anc.get("source") or "assainissement (LABUSE)"))
    # P3 — adresse, PPR, bruit, ABF, servitudes : ce que l'instructeur attend, sources nommées.
    if adr:
        voie = " ".join(str(x) for x in (adr.get("numero"), adr.get("rep"), adr.get("voie")) if x)
        cp = adr.get("code_postal")
        lignes.insert(1, ("Adresse du terrain",
                          f"{voie}{f', {cp}' if cp else ''} (rattachement automatique BAN, à vérifier "
                          "par le pétitionnaire).", "Base Adresse Nationale"))
    _couches = (data.get("risques") or {}).get("couches", [])
    # CHIRURGICAL-FIX-1 (LOT H pt3) — MÊME clause que le Dossier : on retire « (pas d'exclusion
    # automatique) » du PPR partiel quand LABUSE n'a rien à construire (zone rouge exclue, SDP nulle).
    # IS0448 (34 % rouge, SDP 0) l'affichait à tort alors que le Dossier/Gabarit excluent la zone rouge.
    from .risques_arbitrage import ajuster_clause_affichage
    _pab = (fiche or {}).get("potentiel_a_batir") or {}
    _nc_clause = bool(_pab.get("rien_a_batir")) or _pab.get("constructible") is False \
        or _pab.get("sdp_restante_m2") == 0

    def _det(it):
        return ajuster_clause_affichage(it.get("detail"), _nc_clause) or "parcelle concernée"
    # CHIRURGICAL-FIX-1 (LOT H pt3) — « aucune prescription PPR opposable » se décide au niveau de la
    # PARCELLE, pas couche par couche : IS0448 (34 % zone rouge + 66 % zone bleue) écrivait « aucune
    # prescription opposable » sur l'aléa fort alors que le Dossier et le Gabarit excluent la zone
    # rouge. Si UNE couche place la parcelle en zone PPR (rouge/bleue), les prescriptions PPR
    # s'appliquent — l'aléa ne peut plus se dire « hors zonage PPR ». On regarde aussi la cascade servie.
    def _txt(x):
        return ((x.get("label") or "") + " " + (x.get("detail") or "")).lower()
    _parcelle_en_ppr = any(k in _txt(c) for c in _couches for k in ("zone rouge", "zone bleue")) or any(
        isinstance(l, dict) and l.get("layer") == "risques"
        and any(k in ((l.get("libelle") or "") + " " + (l.get("detail") or "")).lower()
                for k in ("zone rouge", "zone bleue", "ppr"))
        for l in ((fiche or {}).get("lines") or []))
    for it in _couches:
        lab = (it.get("label") or "").lower()
        det = (it.get("detail") or "").lower()
        # EXPORTS-FIX-3 LOT 3 (#6) — ne parler de PRESCRIPTIONS PPR que si la parcelle est en ZONE PPR
        # (rouge/bleue). Un aléa Géorisques nu (ex. HT0538 : mvt de terrain faible, HORS zonage PPR) ne
        # déclenche aucune prescription PPR opposable — c'est ce que dit l'Analyse ; la notice doit
        # l'écrire pareil (faute : « prescriptions PPR » sur un aléa hors zonage).
        est_ppr_zone = any(k in det or k in lab for k in ("zone rouge", "zone bleue", "zone rouge ppr"))
        if est_ppr_zone:
            # CHIRURGICAL-FIX-1 (LOT I pt2) — on distingue le ROUGE du BLEU : la partie en zone rouge
            # est INCONSTRUCTIBLE (exclue de l'implantation, son libellé le dit déjà) et ne porte PAS de
            # prescription ; seule la zone bleue appelle les prescriptions du règlement à intégrer.
            if "zone rouge" in det or "zone rouge" in lab:
                lignes.append(("Risque naturel (PPR — zone rouge)",
                               f"{it['label']} : {_det(it)}", "DEAL Réunion — PPR (Géorisques)"))
            else:
                lignes.append(("Risque naturel (PPR — zone bleue)",
                               f"{it['label']} : {_det(it)}. Les prescriptions du règlement PPR "
                               "(niveau de plancher, fondations) sont à intégrer au projet.",
                               "DEAL Réunion — PPR (Géorisques)"))
        elif any(k in lab or k in det for k in ("inond", "mouvement", "aléa", "alea")) and _parcelle_en_ppr:
            # CHIRURGICAL-FIX-1 (LOT H pt3) — la parcelle EST en zone PPR : l'aléa relève du règlement
            # PPR, on n'écrit JAMAIS « aucune prescription opposable ».
            lignes.append(("Aléa naturel (dans le périmètre PPR)",
                           f"{it['label']} : {_det(it)}. La parcelle "
                           "étant en zone de PPR, les prescriptions du règlement PPR s'appliquent au "
                           "projet (niveau de plancher, fondations) ; une étude géotechnique reste "
                           "recommandée.", "DEAL Réunion — PPR (Géorisques)"))
        elif any(k in lab or k in det for k in ("inond", "mouvement", "aléa", "alea")):
            lignes.append(("Aléa naturel (Géorisques)",
                           f"{it['label']} : {_det(it)}. Aléa "
                           "cartographié HORS zonage PPR réglementaire sur la parcelle — aucune "
                           "prescription PPR opposable ; une étude géotechnique reste recommandée.",
                           "Géorisques — cartographie des aléas (DEAL)"))
        elif any(k in lab for k in ("bruit", "sonore")):
            lignes.append(("Bruit",
                           f"{it['label']} : {it.get('detail') or ''} Isolement acoustique minimal "
                           "réglementaire obligatoire pour tout bâtiment situé dans un secteur affecté "
                           "par le bruit (art. R.571-43 du Code de l'environnement et arrêté du 30 mai "
                           "1996) ; le niveau requis dépend de la catégorie de classement de l'infrastructure.",
                           "Cerema — classement sonore des infrastructures"))
    # EXPORTS-FIX-3 LOT 3 (#e) — la zone inondable TRI (directive inondation) et le système
    # d'endiguement sont portés par la CASCADE (fiche.lines), absents de risques.couches : la notice
    # PCMI4 les cite (un risque présent sur la fiche figure dans tout document qui parle des risques —
    # faute k : inondation extrême / endiguement absents du pré-dossier HT0538).
    for l in ((fiche or {}).get("lines") or []):
        if l.get("result") not in ("HARD_EXCLUDE", "SOFT_FLAG"):
            continue
        dd = l.get("detail") or ""
        ddl = dd.lower()
        if "zone inondable tri" in ddl or ("tri" in ddl and "inond" in ddl):
            lignes.append(("Zone inondable (TRI)",
                           f"{dd} Cartographie de la directive inondation (submersion modélisée), "
                           "complémentaire du PPR — à intégrer au projet.",
                           "DEAL Réunion — TRI (directive inondation)"))
        elif "endigu" in ddl:
            lignes.append(("Système d'endiguement",
                           f"{dd} Inondation RÉSIDUELLE en cas de défaillance ou de dépassement du "
                           "niveau de protection.", "DEAL Réunion — systèmes d'endiguement"))
    if (data.get("patrimoine") or {}).get("abf"):
        noms = ", ".join(m.get("name") or "monument" for m in data["patrimoine"]["abf"])
        lignes.append(("Abords de monument historique",
                       f"Parcelle dans les abords de : {noms}. Avis de l'architecte des Bâtiments de "
                       "France probable, délai d'instruction majoré.", "Mérimée (Ministère de la Culture)"))
    try:
        from .app import _dispositifs_block
        for e in ((_dispositifs_block(db, idu) or {}).get("sup") or []):
            lignes.append(("Servitude d'utilité publique",
                           f"{e.get('categorie') or 'SUP'} — {e.get('libelle') or 'servitude'} "
                           f"({str(e.get('part_pct')).removesuffix('.0').replace('.', ',')} % de la parcelle).", "Servitudes d'utilité publique (GPU)"))
    except Exception:  # noqa: BLE001
        pass
    # CAPACITE-1 (D2) — complétude : toute alerte de la fiche (`alertes_fiche`, lue EN DIRECT) absente de
    # la notice est ajoutée (zone humide, etc.) — la notice PCMI4 porte la MÊME liste que la fiche (faute
    # AD0887 : zone humide absente du pré-dossier). Aléas gradués/PPR déjà traités ci-dessus.
    try:
        from .servitudes import alertes_fiche as _alertes_fiche
        _nt = lambda s: "".join((s or "").lower().split())[:40]
        _vus = {_nt(t[1]) for t in lignes}
        for _a in _alertes_fiche(db, idu):
            _cat = str(_a.get("categorie") or "")
            if _cat.startswith("Risque naturel") or _cat.startswith("PPR"):
                continue
            _eff = str(_a.get("effet") or "")
            if _eff and not any(_nt(_eff)[:30] in v for v in _vus):
                lignes.append((_cat or "Contrainte signalée",
                               f"{_eff} Contrainte dormante relevée — à intégrer au projet.",
                               "LABUSE — contraintes dormantes (comme la fiche)"))
                _vus.add(_nt(_eff))
    except Exception:  # noqa: BLE001
        pass
    # CHIRURGICAL-FIX-1 (LOT I pt5) — pas de DOUBLES POINTS (« .. ») dans la notice : un détail qui finit
    # déjà par un point, suivi d'une phrase « . … », en produisait (« (règlement DEAL).. Les prescriptions »,
    # « niveau fort.. La parcelle »). On replie toute suite de points en un seul.
    import re as _re
    lignes = [(titre, _re.sub(r"\.(\s*\.)+", ".", txt), src) for titre, txt, src in lignes]
    rows = "".join(
        f"<tr><td style='width:26%'><b>{titre}</b></td><td>{txt}<div class='src'>Source : {src}</div></td></tr>"
        for titre, txt, src in lignes) or "<tr><td colspan='2'>Données terrain non disponibles.</td></tr>"
    projet = "".join(f"<tr><td><b>{t}</b></td><td class='vide'>À compléter par le pétitionnaire.</td></tr>"
                     for t in ("Présentation du projet", "Matériaux et couleurs des façades",
                               "Traitement des toitures", "Clôtures et abords",
                               "Insertion paysagère", "Stationnement"))
    css_add = " .src{color:#8A9691;font-size:var(--fs-xs);margin-top:1mm} .vide{color:#9AA89E;font-style:italic}"
    body = (f"<style>{css_add}</style>"
            f"<h2>1 — Le terrain (pré-rédigé à partir de données publiques)</h2>"
            f"<table>{rows}</table>"
            f"<h2>2 — Le projet (à compléter par le pétitionnaire)</h2>"
            f"<table>{projet}</table>"
            f"<p class='note'>Partie terrain établie à partir de données publiques, chaque ligne "
            f"sourcée ; à vérifier sur place. La partie projet relève exclusivement du pétitionnaire "
            f"et de son architecte.</p>")
    return _html_pdf(body, "PCMI4 — Notice décrivant le terrain")


#: nombre de positions de prise de vue VISÉES (avant filtrage accessibilité)
_PDV_VISE = 4
# M129-4 §3.2 : format ~portrait de la boîte-image d'une page A4 (largeur utile / hauteur dispo),
# pour caler le recadrage ortho dessus et remplir la feuille au lieu d'une demi-page blanche.
_PAGE_ASPECT = 0.84
# M129-4 §2.4 : libellé EXACT et modeste (le rapport §2 démontre que « voirie publique » est faux —
# axe BD TOPO, 53 % chemins/sentiers, aucun attribut public/privé). On dit ce qui est réellement fait.
_PDV_SOURCE = ("Positions RECOMMANDÉES (pas une prescription), calées sur l'axe de la voie la plus "
               "proche (BD TOPO IGN) — chemin ou route selon le lieu, à confirmer accessible et à "
               "ajuster sur le terrain.")


def _points_de_vue(db: Session, idu: str, rayon_m: float = 70.0, n_max: int = _PDV_VISE) -> list[tuple]:
    """M129-2 G — positions de prise de vue proches : points calés sur l'AXE de la voie la plus proche
    (spatial_layers kind='voirie', BD TOPO), donc jamais sur du bâti. M129-3 : dédupliquées sur une
    grille 10 m (tronçons contigus d'une même rue). Renvoie [(lon, lat), …] triées par proximité ;
    vide si aucune voirie dans le rayon."""
    rows = db.execute(text(
        """WITH p AS (SELECT geom_2975 g, ST_Centroid(geom_2975) c FROM parcels WHERE idu = :idu),
                cand AS (SELECT ST_ClosestPoint(sl.geom_2975, (SELECT c FROM p)) AS pt,
                                ST_Distance(sl.geom_2975, (SELECT c FROM p)) AS d
                         FROM spatial_layers sl, p
                         WHERE sl.kind = 'voirie' AND ST_DWithin(sl.geom_2975, p.g, :r)),
                dedup AS (SELECT DISTINCT ON (ST_SnapToGrid(pt, 10)) pt, d FROM cand
                          ORDER BY ST_SnapToGrid(pt, 10), d)
           SELECT ST_X(ST_Transform(pt, 4326)) AS lon, ST_Y(ST_Transform(pt, 4326)) AS lat
           FROM dedup ORDER BY d LIMIT :n"""),
        {"idu": idu, "r": rayon_m, "n": n_max}).mappings().all()
    return [(r["lon"], r["lat"]) for r in rows]


def _points_lointains(db: Session, idu: str, rmin_m: float = 120.0, rmax_m: float = 500.0,
                      n_max: int = _PDV_VISE) -> list[tuple]:
    """M129-4 §1.1 — positions de prise de vue LOINTAINES (paysage) PROPRES à PCMI8 : points sur l'axe
    de voie dans un anneau [rmin, rmax] autour de la parcelle, UN par secteur angulaire (quadrant) pour
    ENTOURER le terrain et éviter tout chevauchement de pastilles (§1.3). Réutiliser les points de
    PCMI7 (~10 m) affichés à l'échelle lointaine produirait une tache illisible — d'où des positions
    dédiées. Renvoie [(lon, lat), …] triées par proximité ; vide si l'anneau ne contient aucune voie."""
    rows = db.execute(text(
        """WITH p AS (SELECT geom_2975 g, ST_Centroid(geom_2975) c FROM parcels WHERE idu = :idu),
                cand AS (SELECT ST_ClosestPoint(sl.geom_2975, (SELECT c FROM p)) AS pt,
                                ST_Distance(sl.geom_2975, (SELECT c FROM p)) AS d
                         FROM spatial_layers sl, p
                         WHERE sl.kind = 'voirie'
                           AND ST_DWithin(sl.geom_2975, (SELECT c FROM p), :rmax)
                           AND NOT ST_DWithin(sl.geom_2975, (SELECT c FROM p), :rmin)),
                sect AS (SELECT pt, d,
                                width_bucket(degrees(ST_Azimuth((SELECT c FROM p), pt)), 0, 360, 4) AS b
                         FROM cand),
                pick AS (SELECT DISTINCT ON (b) pt, d FROM sect ORDER BY b, d)
           SELECT ST_X(ST_Transform(pt, 4326)) AS lon, ST_Y(ST_Transform(pt, 4326)) AS lat
           FROM pick ORDER BY d LIMIT :n"""),
        {"idu": idu, "rmin": rmin_m, "rmax": rmax_m, "n": n_max}).mappings().all()
    return [(r["lon"], r["lat"]) for r in rows]


def _pdv_libelles(n: int, portee: str) -> tuple[str, str]:
    """Sous-titre + note dégradée pour une planche de prises de vue (M129-3 §1.2/§1.4, M129-4 §1.4).
    `portee` : « proche » (PCMI7) ou « lointaine » (PCMI8) — numérotation PROPRE à chaque planche."""
    if n == 0:
        sous = f"Aucune position {portee} exploitable : pas de voie relevée à la bonne distance."
        deg = (f" Aucune position {portee} n'a pu être placée — le pétitionnaire choisit ses prises de "
               "vue depuis la voie.")
        return sous, deg
    sous = (f"Point 1 sur l'axe de la voie {portee}, orienté vers la parcelle." if n == 1
            else f"Points 1 à {n} sur l'axe des voies {portee}s, orientés vers la parcelle.")
    deg = ("" if n >= _PDV_VISE else
           f" {n} position(s) retenue(s) sur {_PDV_VISE} visées : les autres écartées "
           "(aucune voie exploitable dans le secteur correspondant).")
    return sous, deg


def _draw_pdv(pdf, x0, y0, scale, plan) -> None:
    """Trace le repère parcelle (§1.2) + les pastilles numérotées 1..N et leurs visées (§1.1/§1.3).
    Repère parcelle = losange sombre « Terrain » au centroïde, DISTINCT des pastilles vertes rondes."""
    rings = plan.get("parcel_px") or []
    fpx = plan.get("focus_px") or []
    if not rings:
        return
    xs = [px for r in rings for px, _ in r]
    ys = [py for r in rings for _, py in r]
    cx, cy = (min(xs) + max(xs)) / 2 * scale + x0, (min(ys) + max(ys)) / 2 * scale + y0
    if not fpx:                                              # §1.5 : aucun point → le dire, ne rien tracer
        pdf.set_font("inter", size=8.25)
        pdf.set_text_color(150, 90, 40)
        pdf.set_xy(x0 + 4, y0 + 4)
        pdf.multi_cell(90, 4, "Aucune position exploitable identifiée.")
        return
    for i, (px0, py0) in enumerate(fpx, 1):                  # §1.1 : 1..N continu, MÊME repère (focus_px)
        px, py = px0 * scale + x0, py0 * scale + y0
        pdf.set_draw_color(*_ENCRE)
        pdf.set_line_width(0.4)
        pdf.line(px, py, cx, cy)                             # visée vers la parcelle
        pdf.set_fill_color(74, 222, 128)
        pdf.ellipse(px - 3.4, py - 3.4, 6.8, 6.8, style="DF")
        pdf.set_font("display", size=8.25)
        pdf.set_text_color(17, 24, 20)
        pdf.set_xy(px - 3.4, py - 2.4)
        pdf.cell(6.8, 4, str(i), align="C")                 # §1.1 numéro lisible dans la pastille
    # §1.2 : repère PARCELLE distinct — losange sombre + halo blanc + libellé « Terrain » au centroïde,
    # pour situer le sujet à l'échelle lointaine où le contour est trop petit pour être identifié seul.
    pdf.set_draw_color(220, 38, 38)
    pdf.set_fill_color(255, 255, 255)
    pdf.set_line_width(0.8)
    r = 3.2
    for (ax, ay, bx, by) in ((0, -r, r, 0), (r, 0, 0, r), (0, r, -r, 0), (-r, 0, 0, -r)):
        pdf.line(cx + ax, cy + ay, cx + bx, cy + by)
    pdf.set_line_width(0.2)
    pdf.set_font("display", size=7.875)
    pdf.set_text_color(220, 38, 38)
    pdf.set_xy(cx - 12, cy + r + 0.4)
    pdf.cell(24, 3, "Terrain", align="C")


def _pcmi78(db: Session, parcelle: dict) -> bytes:
    """D (PCMI7/8) — cartes des prises de vue RECOMMANDÉES. M129-4 §1 : PCMI8 a ses PROPRES points
    LOINTAINS (anneau 120–500 m, un par quadrant), la parcelle est repérée (losange « Terrain »),
    pastilles anti-chevauchement, numérotation et note « N sur X » PROPRES à chaque planche, cas
    dégradés explicites. §3.2/§3.3 : recadrage au format page (remplit la feuille) et résolution native
    bornée (pas de sur-agrandissement pixelisé)."""
    from .plan_situation import plan_ortho
    cd = _tiles_dir()
    gj = parcelle["geojson"]
    idu = parcelle["idu"]
    vp = _points_de_vue(db, idu)          # PCMI7 : proche (~≤70 m)
    vl = _points_lointains(db, idu)       # PCMI8 : lointain (120–500 m), positions PROPRES
    sous_p, deg_p = _pdv_libelles(len(vp), "proche")
    sous_l, deg_l = _pdv_libelles(len(vl), "lointaine")

    # §1.3 + §3.2/§3.3 : le recadrage CONTIENT la parcelle ET tous les points, au format page, en
    # résolution native (min_px) pour ne pas pixeliser une petite emprise ni laisser de demi-page blanche.
    prox = plan_ortho(gj, cd, zoom_delta=0, crop_margin_m=25.0, focus_points=vp or None,
                      target_aspect=_PAGE_ASPECT, min_px=320)
    loin = plan_ortho(gj, cd, zoom_delta=-2, crop_margin_m=45.0, focus_points=vl or None,
                      target_aspect=_PAGE_ASPECT, min_px=340)
    pdf = _pdf_a4()
    _carte_page(pdf, "PCMI7 — Prises de vue recommandées (environnement proche)", sous_p, prox,
                _PDV_SOURCE + deg_p, cotes=lambda p, x, y, s: _draw_pdv(p, x, y, s, prox))
    _carte_page(pdf, "PCMI8 — Prises de vue recommandées (paysage lointain)", sous_l, loin,
                _PDV_SOURCE + deg_l, cotes=lambda p, x, y, s: _draw_pdv(p, x, y, s, loin))
    return bytes(pdf.output())


@router.get("/{idu}.zip")
def pre_dossier_zip(idu: str, request: Request, db: Session = Depends(get_db)) -> Response:
    """Pack pré-dossier PC — réservé Intégral (mandat §5.3, gating stubbé Phase 0)."""
    if not plans.acces("pre_dossier_pc"):
        raise HTTPException(403, detail=plans.refus("pre_dossier_pc"))
    p = db.execute(text(
        """SELECT idu, commune, section, numero, round(surface_m2) AS surface_m2,
                  ST_AsGeoJSON(geom, 7) AS geojson
           FROM parcels WHERE idu = :idu"""), {"idu": idu}).mappings().first()
    if not p:
        raise HTTPException(404, f"Parcelle {idu} inconnue.")
    # EXPORTS-FIX-3 LOT 2 — VERDICT UNIQUE : une parcelle non constructible (verdict de la fiche,
    # règle unique `potentiel_batir`) ne donne AUCUN pré-dossier de permis — ni ZIP, ni CERFA. On
    # REFUSE avec le motif de la fiche (jamais un CERFA « maison individuelle » sur une zone N, faute
    # a/f de l'audit). Le refus précède la porte de quota (aucun quota consommé sur un refus).
    try:
        from ..faisabilite.potentiel_batir import potentiel_batir
        _pot = potentiel_batir(db, idu)
    except Exception:  # noqa: BLE001 — un verdict en échec ne bloque pas (on sert le pack, comme avant)
        _pot = {}
    if _pot.get("constructible") is False:
        _motif = _pot.get("motif") or "parcelle non constructible"
        raise HTTPException(status_code=422, detail={
            "erreur": "non_constructible",
            "message": (f"Parcelle non constructible — {_motif}. Aucun pré-dossier de permis "
                        "(ni formulaire CERFA) n'est généré : il n'y a pas de projet constructible "
                        "à instruire sur cette parcelle.")})
    # EXPORTS-FIX-5 LOT 2 — PAS CONSTRUCTIBLE SEULE (zone à urbaniser, opération d'ensemble minimale non
    # atteinte) : même verdict que le Bilan/Comparatif/Dossier (`garde_fou_bilan`). Un permis sur cette
    # seule parcelle n'est pas instruisible — on refuse avec la raison, sans consommer de quota.
    try:
        from ..bilan.reperes import garde_fou_bilan
        with db.begin_nested():
            _g = garde_fou_bilan(db, idu)
    except Exception:  # noqa: BLE001 — garde en échec : on ne bloque pas (comme le verdict ci-dessus)
        _g = {}
    if _g.get("pas_constructible_seule"):
        _raison = " ".join(_g.get("reserves_au", {}).values()).strip()
        raise HTTPException(status_code=422, detail={
            "erreur": "non_constructible_seule",
            "message": ("Parcelle pas constructible seule — " + (_raison or "opération d'ensemble requise.")
                        + " Aucun pré-dossier de permis n'est généré pour cette seule parcelle : le projet "
                        "passe par un assemblage (outil Assemblage).")})
    # CHIRURGICAL-FIX-1 (LOT J pt2) — UNE parcelle, UNE adresse : le CERFA (PCMI4) choisit EXACTEMENT
    # la même ligne BAN que la fiche/le Dossier/l'Apporteur. Avant, l'ORDER BY différait (il manquait le
    # départage par numéro de voie) → AM0838 : « 14 Rue de la Boulangerie » au CERFA vs « 4 Impasse Henri
    # Madore » sur la fiche. On reprend l'ordre canonique de la fiche (`_BAN_ORDER`, source unique).
    from .app import _BAN_ORDER
    adresse = db.execute(text(
        f"""SELECT a.numero, a.rep, a.voie, a.code_postal FROM adresse_parcelles ap
           JOIN adresses a ON a.id_ban = ap.id_ban WHERE ap.idu = :idu
           ORDER BY {_BAN_ORDER} LIMIT 1"""),
        {"idu": idu}).mappings().first() if db.execute(text(
            "SELECT to_regclass('adresse_parcelles') IS NOT NULL")).scalar() else None

    # M-K : porte de quota M23-E — le pré-dossier ZIP est l'export le PLUS lourd (weasyprint +
    # CERFA + plans ortho). Il manquait la porte que dossier.pdf a déjà ; on la pose par cohérence,
    # APRÈS le 404 (jamais de quota consommé pour une parcelle inconnue).
    from ..quota import porte_export
    porte_export(request, db)

    parcelle = dict(p)
    adr = dict(adresse) if adresse else None
    # EXPORTS-REBRANCHEMENT-1 lot 3 — LA FICHE est lue UNE fois : les chiffres des pièces
    # (surface, emprise bâtie…) viennent des mêmes robinets que l'écran et le Dossier.
    try:
        from .app import parcel_fiche
        fiche = parcel_fiche(idu, db=db, request=request)
    except Exception:  # noqa: BLE001 — une fiche en échec ne bloque pas le pack (repli SQL dit)
        fiche = None
    scen = _scenario(db, idu)          # P1 — maison individuelle / collectif
    # M129 E — nommage aligné sur la doctrine {IDU}-labuse (pack multi-pièces : préfixe commun +
    # suffixe de pièce explicite). Le ZIP lui-même : {IDU}-labuse-predossier-pc.zip.
    pfx = f"{idu}-labuse"
    # EXPORTS-REBRANCHEMENT-2 lot 4 — le CERFA suit le SCÉNARIO : 13406 (maison) ou 13409 (collectif,
    # ≥ 3 logements). None si le fichier manque OU si son millésime est périmé (pack sans formulaire,
    # dit au LISEZMOI). Le nom de fichier porte le VRAI numéro/millésime servi.
    cerfa_meta = _CERFA_FICHIERS.get(scen.get("cerfa", "13406")) or _CERFA_FICHIERS["13406"]
    cerfa = _cerfa_prerempli(parcelle, adr, scen.get("cerfa", "13406"))   # None si INDISPONIBLE
    # GABARIT-5 lot D — la page « Enveloppe réglementaire » n'est produite QUE si le gabarit est
    # calculable ; bloqué → None (la pièce et sa ligne du LISEZMOI sont omises).
    try:
        enveloppe = _enveloppe_reglementaire(db, idu)
    except Exception as exc:  # noqa: BLE001 — une pièce en échec ne casse jamais le pack
        enveloppe = None
        log.warning("pré-dossier %s : enveloppe réglementaire en échec (%s)", idu, exc)
    buf = io.BytesIO()
    # FIX-NU3-2 (I-TPS-02) — TOUTES les pièces du ZIP portent la MÊME date, en heure de La Réunion.
    # Avant : `writestr(str, …)` horodatait à `time.localtime()` (CET machine) et le LISEZMOI, écrit
    # via `ZipInfo` sans `date_time`, tombait au 01/01/1980 → un livrable aux dates incohérentes. On
    # fabrique chaque entrée via un `ZipInfo` daté `now_reunion()` (source unique du module).
    from ..tz import now_reunion
    _zdt = now_reunion().timetuple()[:6]

    def _zi(nom: str, compress: int = zipfile.ZIP_DEFLATED) -> zipfile.ZipInfo:
        zi = zipfile.ZipInfo(nom, date_time=_zdt)
        zi.compress_type = compress
        return zi

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        if cerfa is not None:
            z.writestr(_zi(f"{pfx}-CERFA-{cerfa_meta['version'].replace('*', '-')}-prerempli.pdf"), cerfa)
        pieces_gen = [
            (f"{pfx}-PCMI1-plan-situation.pdf", lambda: _pcmi1(parcelle)),
            (f"{pfx}-PCMI2-plan-masse-existant.pdf", lambda: _pcmi2(db, parcelle, fiche)),
            (f"{pfx}-PCMI4-notice-terrain.pdf", lambda: _pcmi4(db, idu, parcelle, adr, fiche)),
            (f"{pfx}-PCMI7-8-prises-de-vue.pdf", lambda: _pcmi78(db, parcelle)),
            (f"{pfx}-regles-zonage.pdf", lambda: _regles_et_pieces(db, idu, scen)),
        ]
        if enveloppe is not None:
            pieces_gen.append((f"{pfx}-enveloppe-reglementaire.pdf", lambda: enveloppe))
        for nom, gen in pieces_gen:
            try:
                z.writestr(_zi(nom), gen())
            except Exception as exc:  # noqa: BLE001 — une pièce en échec ne casse jamais le pack
                log.warning("pré-dossier %s : pièce %s en échec (%s)", idu, nom, exc)
        z.writestr(_zi(f"{pfx}-LISEZMOI.txt", zipfile.ZIP_STORED),   # non compressé : libellé vérifiable tel quel
                   _lisezmoi(idu, parcelle["commune"], adresse is not None, cerfa is not None, scen,
                            enveloppe is not None))
    log.info("pré-dossier PC %s généré", idu)
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{pfx}-predossier-pc.zip"'})


def _lisezmoi(idu: str, commune: str, adresse_ok: bool, cerfa_ok: bool, scen: dict | None = None,
              enveloppe_ok: bool = False) -> str:
    """M129 E — LISEZMOI fusionné : libellé préparatoire, millésime CERFA daté (§2), superficie non
    servie (§1), qualification adresse BAN (§3), checklist PCMI cohérente avec le pack réel, nommage."""
    cerfa_ligne = (f"CERFA {CERFA_VERSION} — version vérifiée le {CERFA_VERIFIE_LE} sur "
                   "service-public.gouv.fr (fiche R11637). Seuls les champs TERRAIN du cadre 2 sont "
                   "pré-remplis (adresse du terrain + références cadastrales préfixe/section/numéro + "
                   "commune)."
                   if cerfa_ok else
                   f"CERFA {CERFA_VERSION} — INDISPONIBLE dans ce pack (formulaire non confirmable). "
                   "À télécharger sur service-public.gouv.fr (fiche R11637).")
    adr = ("L'adresse du terrain provient d'un rattachement automatique (BAN) — à VÉRIFIER par le "
           "porteur, en particulier sur une parcelle nue (elle peut désigner une adresse voisine)."
           if adresse_ok else "Aucune adresse BAN rattachée — à renseigner par le porteur.")
    check = "\n".join(f"  [{('X' if e.startswith(('FOURNIE', 'PARTIELLE')) else ' ')}] {c} — {lib} : {e}"
                      for c, lib, e in PIECES_PCMI)
    scen = scen or {"type": "maison individuelle", "collectif": False}
    collectif_ligne = ""
    if scen.get("collectif"):
        n = scen.get("logements")
        collectif_ligne = (
            f"\nSCÉNARIO RETENU : COLLECTIF{f' (~{n} logements)' if n else ''}. Un collectif relève du "
            f"CERFA 13409 (pièces PC1 à PC8), à récupérer sur service-public.gouv.fr. Le CERFA 13406 "
            f"fourni ci-dessus NE VAUT QUE pour une maison individuelle : il est joint à titre "
            f"préparatoire, il ne remplace pas le 13409.\n")
    return (
        f"PRÉ-DOSSIER PERMIS DE CONSTRUIRE ({scen['type']}) — parcelle {idu} ({commune})\n"
        f"{'=' * 78}\n\n"
        f"{LIBELLE}\n\n"
        f"CERFA\n-----\n{cerfa_ligne}\n{collectif_ligne}"
        f"Doctrine : LABUSE ne sert jamais un CERFA dont le millésime n'est pas confirmé.\n\n"
        f"SUPERFICIE (non servie — arbitrage)\n-----------------------------------\n"
        f"La superficie du terrain n'est PAS pré-remplie : le CERFA fait CERTIFIER cette valeur par le\n"
        f"déposant, et l'aire géométrique calculée par LABUSE n'est pas la contenance cadastrale\n"
        f"officielle. Relevez la contenance sur votre relevé de propriété ou sur cadastre.gouv.fr.\n\n"
        f"ADRESSE DU TERRAIN\n------------------\n{adr}\n\n"
        f"CHECKLIST DES PIÈCES (PCMI1 à PCMI8) — état RÉEL de ce pack\n"
        f"{'-' * 58}\n{check}\n\n"
        f"[X] = fournie ou partielle dans ce pack · [ ] = à produire par le porteur.\n"
        f"Les pièces fournies sont INDICATIVES (à confirmer par le porteur ou son architecte) ; "
        f"aucune n'est garantie déposable en l'état.\n\n"
        f"PIÈCE D'INFORMATION (hors bordereau PCMI)\n----------------------------------------\n"
        f"  [X] Règles du zonage — fiche récapitulative (zonage, hauteurs PLU calibrées, servitudes "
        f"connues) : {idu}-labuse-regles-zonage.pdf. Aide à la préparation, pas une pièce du dossier.\n"
        + (f"  [X] Enveloppe réglementaire selon les règles intégrées — plan 2D + chiffres du gabarit : "
           f"{idu}-labuse-enveloppe-reglementaire.pdf. Aide à la lecture du règlement, PAS un plan de "
           f"masse.\n" if enveloppe_ok else "")
        + f"\nNOMMAGE\n-------\nToutes les pièces suivent la doctrine {{IDU}}-labuse : « {idu}-labuse-<pièce>.pdf ».\n")
