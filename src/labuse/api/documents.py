"""EXPORTS-2 lot 8 — LES ROUTES DES DOCUMENTS servis par le BUILDER UNIQUE (src/labuse/exports) :
Dossier · Financier · Apporteur (le Pré-dossier PC garde sa route ZIP). DOCS-1 (décision Vic) :
le Dossier banquier, l'Argumentaire et la Lettre de zonage sont supprimés — leurs routes
n'existent plus, le Financier/Bilan est le seul document financier et le Courrier le seul courrier.
La page publique Flash est inchangée côté paiement ; c'est sa LIVRAISON qui bascule sur le Dossier
sans la section 9 (cf. facturation._flash_fulfill)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

log = logging.getLogger("labuse.documents")
router = APIRouter(tags=["documents"])


def get_db():
    from .app import get_db as _g
    yield from _g()


def _mention_marque(html: str) -> str:
    """DOCS-DA-1 (V11, arbitrage Vic) — « Généré via LABUSE » RETIRÉ du pied : le pied tient sur UNE
    ligne (mention légale uniforme à gauche, pagination à droite). Plus d'attribution en bas de page.
    (Fonction conservée — point d'appel inchangé — mais elle ne modifie plus le document.)"""
    return html


def rendre_document(db, idu: str, request: Request, document: str, *,
                    forms: bool = False, marque: bool = True) -> Response:
    """Assemble un document par le builder unique et le rend en PDF. `forms=True` : champs
    remplissables (Apporteur). `marque=True` : mention d'attribution du compte."""
    from ..exports import builder
    from ..exports.rendu import render_pdf
    from ..quota import porte_export
    from .. import cadastre_disparue as _cd
    from .app import parcel_fiche
    from .tenant import current_compte
    porte_export(request, db)
    # NU5-FIX-1 (B-F1) — LA garde unique « parcelle disparue » : tout document passant par le builder
    # unique (Apporteur, Financier…) REFUSE une parcelle sortie du cadastre, comme le font déjà le
    # Dossier, le Gabarit et le Comparatif. L'Apporteur composait un brief complet sur une disparue.
    _disp = _cd.info_disparue(db, idu)
    if _disp:
        raise HTTPException(status_code=422, detail={
            "erreur": "parcelle_disparue", "message": _cd.phrase_disparue(_disp)})
    try:
        fiche = parcel_fiche(idu, db=db, request=request)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    try:
        res = builder.construire(db, idu, document, fiche=fiche, compte_id=current_compte(request))
    except builder.DocumentNonEtablissable as exc:
        # RECETTE-5 (V18b) — le document ne se génère pas ; on rend 422 + la liste des manques,
        # que l'écran affiche (« il manque : … ») au lieu de télécharger des pages vides.
        raise HTTPException(status_code=422, detail={
            "erreur": "document_non_etablissable",
            "message": "Ce document ne peut pas être établi : il manque des éléments indispensables.",
            "manques": exc.manques,
        })
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        # RECETTE-7 (C1) — un ÉCHEC TECHNIQUE n'est PAS une donnée manquante : on LOGUE la trace
        # (pour lire la cause) et on rend une erreur DISTINCTE (500, sans « manques ») — l'écran la
        # dit comme telle, jamais sous le bandeau « il manque : ».
        log.exception("document %s %s : échec technique de génération", document, idu)
        raise HTTPException(status_code=500, detail={
            "erreur": "erreur_technique",
            "message": "Le document n'a pas pu être généré (erreur technique).",
        })
    html = _mention_marque(res.html) if marque else res.html
    try:
        pdf = render_pdf(html, forms=forms)
    except Exception as exc:  # noqa: BLE001 — le rendu PDF (WeasyPrint) peut échouer : dit comme technique.
        log.exception("document %s %s : échec du rendu PDF", document, idu)
        raise HTTPException(status_code=500, detail={
            "erreur": "erreur_technique",
            "message": "Le document n'a pas pu être rendu (erreur technique).",
        })
    log.info("document %s %s généré (%s)", document, idu, res.numero)
    # RECETTE-5 (V17) — nom de fichier HUMAIN (« Dossier financier — FI-….pdf ») : le titre du document
    # (point unique builder.titre_document) + le numéro. Fallback ASCII (`filename=`) sur le numéro seul,
    # nom accentué en `filename*` (RFC 5987) pour les navigateurs.
    from urllib.parse import quote
    nom = f"{builder.titre_document(document)} — {res.numero}.pdf"
    dispo = f'inline; filename="{res.numero}.pdf"; filename*=UTF-8\'\'{quote(nom)}'
    # RECETTE-8 W19 — 🔴 l'URL du document est STABLE (/dossier/{idu}.pdf, sans jeton) : le
    # navigateur (et tout proxy) mettait la PREMIÈRE réponse en cache et la resservait telle quelle
    # aux téléchargements suivants → une saisie modifiée ne changeait pas le PDF (le back, lui, relit
    # le questionnaire et régénère à chaque appel — prouvé, deux prix ⇒ deux HTML). `no-store`
    # interdit toute mise en cache : chaque téléchargement reflète la dernière saisie.
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": dispo,
                             "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                             "Pragma": "no-cache"})


# DOCS-1 (décision Vic) — le document builder-exports « financier » est SUPPRIMÉ : il n'était plus
# accessible depuis l'app (seul l'écran Bilan, /bilan/{idu}.pdf, rend un document financier). Route,
# questionnaire, modules, robinet et tests retirés ; les postes restent servis par le Bilan.
@router.get("/apporteur/{idu}.pdf")
def apporteur_pdf(idu: str, request: Request, db: Session = Depends(get_db)) -> Response:
    # DOCS-1 (décision Vic) — l'Apporteur est signé du CLIENT : sans nom exploitable (ni société, ni
    # prénom + nom ; jamais l'e-mail), le document REFUSE de générer et dit quoi renseigner.
    # CORRECTION-4 (B-F1, test NU5) — la parcelle d'abord : une disparue est refusée AVANT la question du
    # nom du compte (le refus « Renseignez le nom de votre société » masquait celui de la parcelle).
    from .. import cadastre_disparue as _cd
    _disp = _cd.info_disparue(db, idu)
    if _disp:
        raise HTTPException(status_code=422, detail={
            "erreur": "parcelle_disparue", "message": _cd.phrase_disparue(_disp)})
    _exiger_nom_du_compte(db, request)
    return rendre_document(db, idu, request, "apporteur", forms=True, marque=False)


def _exiger_nom_du_compte(db: Session, request: Request) -> None:
    """CHIRURGICAL-FIX-1 (E2) — Apporteur signé du CLIENT : sans nom exploitable sur le compte, on
    REFUSE PROPREMENT (HTTP 422 + message accentué), jamais un « PDF d'erreur » livré en 200 (un
    document « réussi » qui est en fait une erreur, avec un libellé ASCII « Document non genere »)."""
    from ..courrier_compose import MSG_SANS_NOM, expediteur_du_compte, ExpediteurSansNom
    from .courrier import _marque_du_compte
    try:
        expediteur_du_compte(_marque_du_compte(db, request), None)
    except ExpediteurSansNom:
        raise HTTPException(status_code=422, detail=MSG_SANS_NOM)


# ── DOCS-1 (Lot C) — les 3 nouveaux documents : miroirs des outils Gabarit, Comparer, Étude de zone. ──
def _pdf_response(res, document: str, *, marque: bool = True) -> Response:
    """Rend un ResultatDoc en PDF (WeasyPrint) avec la même enveloppe que les 4 documents existants :
    mention d'attribution, nom de fichier humain, no-store."""
    from ..exports import builder
    from ..exports.rendu import render_pdf
    from urllib.parse import quote
    html = _mention_marque(res.html) if marque else res.html
    try:
        pdf = render_pdf(html)
    except Exception:  # noqa: BLE001
        log.exception("document %s : échec du rendu PDF", document)
        raise HTTPException(status_code=500, detail={"erreur": "erreur_technique",
                            "message": "Le document n'a pas pu être rendu (erreur technique)."})
    nom = f"{builder.titre_document(document)} — {res.numero}.pdf"
    dispo = f'inline; filename="{res.numero}.pdf"; filename*=UTF-8\'\'{quote(nom)}'
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": dispo,
                             "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                             "Pragma": "no-cache"})


@router.get("/gabarit/{idu}.pdf")
def gabarit_pdf(idu: str, request: Request, db: Session = Depends(get_db)) -> Response:
    return _rapport_gabarit(idu, request, db)


@router.post("/gabarit/{idu}.pdf")
def gabarit_pdf_projet(idu: str, sommets: list[tuple[float, float]], request: Request, db: Session = Depends(get_db)) -> Response:
    return _rapport_gabarit(idu, request, db, sommets)


def _rapport_gabarit(idu, request, db, sommets=None):
    """Le Gabarit, sortie seule de l'enveloppe réglementaire. 422 + message si « Calcul incomplet »."""
    from ..exports import builder
    from ..quota import porte_export
    from .. import cadastre_disparue as _cd
    porte_export(request, db)
    # CHASSE-DONNEES-FIX-1 (Lot 2) — parcelle disparue du cadastre : le Gabarit REFUSE (jamais une
    # enveloppe réglementaire sur une parcelle sortie du cadastre).
    _disp = _cd.info_disparue(db, idu)
    if _disp:
        raise HTTPException(status_code=422, detail={
            "erreur": "parcelle_disparue", "message": _cd.phrase_disparue(_disp)})
    try:
        res = builder.construire_gabarit(db, idu, sommets=sommets) if sommets is not None else builder.construire_gabarit(db, idu)
    except builder.DocumentNonEtablissable as exc:
        # DOCS-1 (décision Vic) — sur une parcelle inconstructible (zone N/A fermée, habitat interdit,
        # zone rouge de PPR), le Gabarit rend un DOCUMENT de refus propre (comme l'Étude), JAMAIS un 422
        # qui laisse l'utilisateur devant une erreur : il n'y a pas d'enveloppe à dessiner, on le dit.
        return _gabarit_refus_pdf(db, idu, exc.manques)
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        log.exception("gabarit %s : échec technique", idu)
        raise HTTPException(status_code=500, detail={"erreur": "erreur_technique",
                            "message": "Le document n'a pas pu être généré (erreur technique)."})
    return _pdf_response(res, "gabarit")


def _gabarit_refus_pdf(db: Session, idu: str, manques: list) -> Response:
    """DOCS-1 (décision Vic) — document de REFUS du Gabarit : parcelle inconstructible, aucune
    enveloppe à dessiner. Rendu propre (même habillage que les documents servis), jamais un 422.
    Le motif est la VRAIE raison (« Zone non constructible (N) », « Zone rouge du PPR »…) lue au
    producteur commun (`potentiel_batir`), jamais un « donnée manquante » générique quand la cause
    réelle est connue."""
    from ..exports.rendu import FOOT_LIGNE, Cartouche, esc, page_html, render_pdf
    motif = (manques[0].get("libelle") if manques else None)
    # CHIRURGICAL-FIX-1 (E107) — deux cas BIEN DISTINCTS : (1) la parcelle est VRAIMENT non
    # constructible (verdict potentiel_batir : zone N/A, habitat interdit, zone rouge) → on le dit ;
    # (2) la parcelle reste constructible mais le GABARIT n'est pas calculable (limite non qualifiée)
    # → on ne doit JAMAIS écrire « ne porte pas d'enveloppe constructible » (faux), et on renvoie à la
    # capacité estimée de la fiche. Avant, le cas (2) empruntait le texte du cas (1) (AD0887 : 719 m²
    # de SDP, pourtant « ne porte pas d'enveloppe constructible : … : … »).
    verdict_inconstructible = False
    try:
        from ..faisabilite.potentiel_batir import POTENTIEL_ABSENT, potentiel_batir
        pb = potentiel_batir(db, idu)
        if pb is not POTENTIEL_ABSENT and pb.get("constructible") is False and pb.get("motif"):
            motif = pb["motif"]                      # « Zone non constructible (N) », etc.
            verdict_inconstructible = True
    except Exception:  # noqa: BLE001 — la raison précise n'est jamais un bloqueur du document de refus
        pass
    cart = Cartouche(
        doc_title=f"LABUSE — Gabarit · {idu}",
        doc_ref=idu,
        doc_foot=FOOT_LIGNE)   # EXPORTS-DA-FIX-1 (décision 4) — pied unique
    if verdict_inconstructible:
        corps = (
            '<section><h2>Enveloppe constructible</h2>'
            f'<div class="verdict">Cette parcelle ne porte pas d\'enveloppe constructible : {esc(motif)}.</div>'
            '<p class="note">Le Gabarit dessine l\'enveloppe réglementaire d\'une parcelle constructible. '
            'Sur une parcelle inconstructible (zone naturelle N, zone agricole fermée, habitat interdit, '
            'ou zone rouge d\'un plan de prévention des risques), il n\'y a pas de volume à dessiner : le '
            'document le dit, il ne fabrique pas une enveloppe qui n\'existe pas. Les contraintes et le '
            'zonage détaillés figurent au Dossier de la parcelle.</p></section>')
    else:
        raison = esc(motif or "une limite de la parcelle n'est pas qualifiée")
        corps = (
            '<section><h2>Enveloppe constructible</h2>'
            f'<div class="verdict">{raison}.</div>'
            '<p class="note">Le gabarit ne peut pas être dessiné ici (une limite de la parcelle — bord '
            'de ravine, littoral ou domaine public — n\'est pas qualifiée, donc le recul ne peut être '
            'posé). <b>Cela ne préjuge pas de la constructibilité</b> : la capacité estimée de la '
            'parcelle reste indiquée dans sa fiche (Dossier). Le calcul reprendra dès que la limite '
            'sera renseignée.</p></section>')
    # EXPORTS-DA-FIX-1 (décision 3) — l'en-tête commun + titre + ligne d'identité, comme le Gabarit calculé.
    from ..exports.rendu import entete_marque
    corps = entete_marque("Gabarit") + '<h1>Gabarit</h1>' + f'<p class="idu">{esc(idu)}</p>' + corps
    pdf = render_pdf(page_html("Gabarit", cart, corps))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="gabarit-{idu}.pdf"',
                             "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                             "Pragma": "no-cache"})


@router.get("/comparatif.pdf")
def comparatif_pdf(idus: str, request: Request, db: Session = Depends(get_db)) -> Response:
    """Le Comparatif, miroir de /compare : 2-3 parcelles en colonnes (page paysage). `idus` = IDU
    séparés par des virgules (2 obligatoires)."""
    from ..exports import builder
    from ..quota import porte_export
    from .. import cadastre_disparue as _cd
    _tous = [x.strip() for x in (idus or "").split(",") if x.strip()]
    ids = _tous[:3]
    if len(ids) < 2:
        raise HTTPException(422, "au moins deux parcelles sont requises")
    # NU5-FIX-1 (B-F3) — le Comparatif plafonne à 3 parcelles : il l'ANNONCE (note imprimée) au lieu
    # d'abandonner les surnuméraires en silence (30 demandées → 3 affichées sans un mot).
    _tronques = _tous[3:]
    _note_limite = (f"{len(_tous)} parcelles demandées — le comparatif en affiche au maximum 3. "
                    f"{len(_tronques)} non affichée(s) : {', '.join(_tronques)}."
                    if _tronques else None)
    porte_export(request, db)
    # CHASSE-DONNEES-FIX-1 (Lot 2) — le Comparatif REFUSE de composer si l'une des parcelles est
    # disparue du cadastre (il la présentait comme vivante, ou servait sa remplaçante en silence).
    _disparues = [i for i in ids if _cd.info_disparue(db, i)]
    if _disparues:
        raise HTTPException(status_code=422, detail={
            "erreur": "parcelle_disparue",
            "message": "Parcelle(s) disparue(s) du cadastre : " + ", ".join(_disparues)
                       + " — le comparatif ne peut pas être composé."})
    try:
        from .app import compare as _compare_fn
        data = _compare_fn(idus=",".join(ids), db=db)
        lignes = data.get("parcels") or []
        lectures = data.get("capacites_sans_fiche") or {}
        presents = {r["idu"] for r in lignes} | set(lectures)
        ids = list(dict.fromkeys(i for i in ids if i in presents))
        ecartes = (data.get("ignores") or []) + [i for i in data.get("echecs") or [] if i not in lectures] + (data.get("doublons") or [])
        if len(ids) < 2:
            raise HTTPException(422, "Deux parcelles distinctes et comparables sont requises. "
                                + "Parcelles écartées : " + ", ".join(ecartes))
        if ecartes:
            _note_limite = " ".join(filter(None, (_note_limite, "Parcelles écartées : " + ", ".join(ecartes))))
        # DOCS-1 — carte de situation de la parcelle de tête sur la couverture du Comparatif.
        _map = builder._plan_situation_html(db, ids[0]) if ids else ""
        res = builder.construire_comparatif(ids, lignes,
                                            capacites_sans_fiche=lectures,
                                            note_limite=_note_limite, map_html=_map)
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        log.exception("comparatif %s : échec technique", ids)
        raise HTTPException(status_code=500, detail={"erreur": "erreur_technique",
                            "message": "Le document n'a pas pu être généré (erreur technique)."})
    return _pdf_response(res, "comparatif")


@router.get("/assemblage.pdf")
def assemblage_pdf(idus: str, request: Request, db: Session = Depends(get_db)) -> Response:
    """RETOUCHES-1129 (E, n° 44) — l'Assemblage, miroir de l'outil : les MÊMES chiffres que l'écran
    (réponse de /moteurs/assemblage, aucun recalcul), mis en page comme le Comparatif. `idus` = IDU
    séparés par des virgules (2 au moins)."""
    from ..exports import builder
    from ..quota import porte_export
    from .. import cadastre_disparue as _cd
    ids = list(dict.fromkeys(x.strip().upper() for x in (idus or "").split(",") if x.strip()))
    if len(ids) < 2:
        raise HTTPException(422, "au moins deux parcelles sont requises")
    porte_export(request, db)
    _disparues = [i for i in ids if _cd.info_disparue(db, i)]
    if _disparues:
        raise HTTPException(status_code=422, detail={
            "erreur": "parcelle_disparue",
            "message": "Parcelle(s) disparue(s) du cadastre : " + ", ".join(_disparues)
                       + " — l'assemblage ne peut pas être composé."})
    try:
        from .moteurs import AssemblageIn, assemblage as _assemblage_fn
        data = _assemblage_fn(AssemblageIn(idus=ids), db=db)
        res = builder.construire_assemblage(ids, data, map_html=_assemblage_map_html(db, data))
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        log.exception("assemblage %s : échec technique", ids)
        raise HTTPException(status_code=500, detail={"erreur": "erreur_technique",
                            "message": "Le document n'a pas pu être généré (erreur technique)."})
    return _pdf_response(res, "assemblage")


def _assemblage_map_html(db, data: dict) -> str:
    """Carte de situation de l'ASSIETTE (union des parcelles), MÊME composant que l'Étude de zone
    (plan_ortho). Best-effort : réseau/géométrie absents → cadre neutre légendé."""
    import json
    from sqlalchemy import text
    ids = [i.get("idu") for i in (data or {}).get("items") or [] if i.get("idu")]
    try:
        geom = db.execute(text("SELECT ST_AsGeoJSON(ST_Transform(ST_Union(geom_2975), 4326))::json "
                               "FROM parcels WHERE idu = ANY(:i)"), {"i": ids}).scalar()
        if geom:
            from .plan_situation import plan_ortho
            from ..flash.report import storage_dir
            res = plan_ortho(json.dumps(geom), cache_dir=storage_dir() / "tiles", zoom_delta=0, zoom_max=18)
            if res.get("ok"):
                import base64
                img = "data:image/jpeg;base64," + base64.b64encode(res["jpeg"]).decode()
                cap = res.get("attribution") or ""
                return (f'<img class="zone-map" src="{img}" alt="Plan de situation de l\'assiette">'
                        + (f'<div class="zone-echelle">Assiette réunie · {cap}</div>' if cap else ""))
    except Exception:  # noqa: BLE001 — la carte est un plus, jamais un bloqueur du document
        db.rollback()
    return '<div class="zone-map-ph">Plan de situation de l\'assiette (fond cartographique momentanément indisponible)</div>'


@router.get("/etude-zone.pdf")
def etude_zone_pdf(idu: str, request: Request, rayon_km: float = 2.0,
                   sous_destination: str | None = None,
                   db: Session = Depends(get_db)) -> Response:
    """L'Étude de zone, miroir de /outils/etude-zone en mode rayon : carte du périmètre + 7 sections.
    RECETTE-OUTILS-3 (S3) — `sous_destination` (activité choisie dans la fenêtre Docs) : le PDF affiche
    l'activité et son verdict par zone PLU (autorisé / sous condition / interdit / en calibration),
    exactement comme l'outil — le menu « Activité » MODIFIE la lecture de la zone."""
    from ..exports import builder
    from ..quota import porte_export
    from .. import cadastre_disparue as _cd
    porte_export(request, db)
    # NU5-FIX-1 (B-F1) — Étude de zone centrée sur une parcelle disparue : REFUS (elle composait
    # 9 pages centrées sur une parcelle sortie du cadastre). La garde manquait sur cette route.
    _disp = _cd.info_disparue(db, idu)
    if _disp:
        raise HTTPException(status_code=422, detail={
            "erreur": "parcelle_disparue", "message": _cd.phrase_disparue(_disp)})
    try:
        from .app import EtudeZoneIn, etude_zone as _etude_zone_fn
        # OUTILS-P0-2 (P3) — le PDF présente le MÊME périmètre que l'écran : le « Prix médian du bâti »
        # décrit le CERCLE dessiné (porté par `marche`), et le prix du secteur de la fiche est servi à
        # part par l'endpoint (`prix_secteur_fiche`). Plus d'injection `prix_ancien` qui imprimait le
        # secteur à la place du cercle — mêmes chiffres, même périmètre, écran == document.
        zone = _etude_zone_fn(EtudeZoneIn(idu=idu, rayon_km=rayon_km,
                                          sous_destination=(sous_destination or None)), db)
        res = builder.construire_etude_zone(idu, rayon_km, zone, _zone_map_html(db, zone))
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        log.exception("etude-zone %s : échec technique", idu)
        raise HTTPException(status_code=500, detail={"erreur": "erreur_technique",
                            "message": "Le document n'a pas pu être généré (erreur technique)."})
    return _pdf_response(res, "etude-zone")


def _zone_map_html(db, zone: dict) -> str:
    """Carte du périmètre (page 1) : ortho IGN + géométrie de la zone, MÊME composant que l'Apporteur
    (plan_ortho). Best-effort : réseau/géométrie absents → cadre neutre légendé (jamais d'erreur)."""
    import json
    geom = (zone or {}).get("geom")
    if geom:
        try:
            from .plan_situation import plan_ortho
            from ..flash.report import storage_dir
            res = plan_ortho(json.dumps(geom), cache_dir=storage_dir() / "tiles", zoom_delta=0, zoom_max=17)
            if res.get("ok"):
                import base64
                img = "data:image/jpeg;base64," + base64.b64encode(res["jpeg"]).decode()
                cap = res.get("attribution") or ""
                return (f'<img class="zone-map" src="{img}" alt="Carte du périmètre">'
                        + (f'<div class="zone-echelle">{cap}</div>' if cap else ""))
        except Exception:  # noqa: BLE001 — la carte est un plus, jamais un bloqueur du document
            pass
    return '<div class="zone-map-ph">Carte du périmètre (fond cartographique momentanément indisponible)</div>'


# ── ANNONCE-3 — « Analyse d'annonce » : deux entrées (adresse → parcelle, lien → commune), MÊMES
#    chemins que l'outil « Analyser une annonce ». Le PDF sorti de l'outil et celui sorti de Docs sont
#    identiques (mêmes routes, mêmes endpoints, mêmes chiffres que l'écran).
class ScenarioEstimationPDF(BaseModel):
    scenario: str = Field(min_length=1, max_length=4_000_000)
    honoraires: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    toutes_ventes: bool = False
    constat: str = Field(default="", max_length=600)
    lot: str = Field(default="", max_length=100)
    source_surface: str = Field(default="", max_length=160)


@router.post("/analyse-annonce/{idu}.pdf")
def estimation_figee_pdf(idu: str, body: ScenarioEstimationPDF, request: Request,
                         db: Session = Depends(get_db)) -> Response:
    from ..pige.api import ouvrir_estimation
    try:
        fige = ouvrir_estimation(body.scenario, idu)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    valeur = (fige.get("estimation") or {}).get("valeur_eur")
    if body.honoraires is not None and (valeur is None or body.honoraires > valeur):
        raise HTTPException(422, "Vérifiez les honoraires du mandat.")
    return _pdf_parcelle(idu, request, db, fige=fige, honoraires=body.honoraires,
                         toutes_ventes=body.toutes_ventes, constat=body.constat,
                         lot=body.lot, source_surface=body.source_surface)


@router.get("/analyse-annonce/{idu}.pdf")
def analyse_annonce_parcelle_pdf(idu: str, request: Request,
                                 surface_hab: float | None = Query(None, gt=0, le=100000),
                                 pieces: int | None = Query(None, gt=0, le=50),
                                 ecartees: list[str] = Query(default=[]),
                                 constat: str = Query(default="", max_length=600),
                                 db: Session = Depends(get_db)) -> Response:
    """Variante PARCELLE (entrée adresse) : rapport parcelle (tuiles + estimation + foncier + plan de
    situation). Lit les MÊMES endpoints que l'écran (fiche, exposition, classement du run servi).
    OUTILS-P0-2 (P1) — le PDF reprend EXACTEMENT le scénario affiché : `surface_hab` (surface saisie),
    `pieces` (pièces saisies), `ecartees` (ventes décochées) → même méthode, même montant, mêmes
    fourchettes, mêmes ventes retenues qu'à l'écran. Avant, seule la surface voyageait (pièces et
    décochages perdus → le document divergeait du scénario à l'écran)."""
    return _pdf_parcelle(idu, request, db, surface_hab=surface_hab, pieces=pieces,
                         ecartees=list(ecartees or []), constat=constat if isinstance(constat, str) else "")


def _pdf_parcelle(idu, request, db, **scenario):
    from ..exports import builder
    from ..quota import porte_export
    from .. import cadastre_disparue as _cd
    porte_export(request, db)
    # NU5-FIX-1 (B-F1) — Analyser une annonce (variante parcelle) : REFUS d'une parcelle disparue
    # (elle composait carte + zone PLU inventée + prix estimé 2 917 €/m² sur une parcelle inexistante).
    _disp = _cd.info_disparue(db, idu)
    if _disp:
        raise HTTPException(status_code=422, detail={
            "erreur": "parcelle_disparue", "message": _cd.phrase_disparue(_disp)})
    try:
        res = builder.construire_analyse_annonce_parc(db, idu, request=request, **scenario)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        log.exception("analyse-annonce parcelle %s : échec technique", idu)
        raise HTTPException(status_code=500, detail={"erreur": "erreur_technique",
                            "message": "Le document n'a pas pu être généré (erreur technique)."})
    return _pdf_response(res, "analyse-annonce")


#: ANNONCE-3 — message d'échec IDENTIQUE à l'outil (AnalyserAnnonce.tsx `messageErreur`) : la lecture du
#: lien passe par la MÊME voie (Radar d'abord, sinon fetch) ; en cas d'échec le PDF ne se génère pas et
#: l'écran affiche cette phrase (via le hook useOuvrirDocument → detail.message), jamais un code HTTP.
_ANNONCE_ECHEC = {
    "url_bloquee": "Cette annonce n'a pas encore été relevée par LABUSE et Leboncoin bloque sa lecture "
                   "automatique. Entrez l'adresse du bien pour l'analyser.",
    "url_illisible": "Cette page n'est pas une annonce exploitable. Entrez l'adresse du bien pour l'analyser.",
    "url_invalide": "Collez un lien d'annonce Leboncoin, ou entrez l'adresse du bien pour l'analyser.",
}


@router.get("/analyse-annonce.pdf")
def analyse_annonce_lien_pdf(url: str, request: Request, db: Session = Depends(get_db)) -> Response:
    """Variante COMMUNE (entrée lien) : rapport commune (ce que dit l'annonce + prix face au marché +
    la commune). MÊME chemin que l'outil : Radar D'ABORD, sinon fetch one-shot, sinon le MÊME message
    d'échec (422 + phrase, pas de code HTTP à l'écran)."""
    from ..exports import builder
    from ..quota import porte_export
    from ..pige.api import AnnonceAnalyseIn, radar_annonce_analyser
    porte_export(request, db)
    res_annonce = radar_annonce_analyser(AnnonceAnalyseIn(url=url))
    if not res_annonce.get("ok") or not res_annonce.get("annonce"):
        erreur = res_annonce.get("erreur")
        raise HTTPException(status_code=422, detail={
            "erreur": erreur or "url_illisible",
            "message": _ANNONCE_ECHEC.get(erreur, "La lecture de l'annonce a échoué. "
                       "Entrez l'adresse du bien pour l'analyser.")})
    # ANNONCE-5 — `radar_annonce_analyser` renvoie désormais le RAPPORT ENRICHI (annonce normalisée +
    # lectures bâti/foncière + bloc commune complet, PLU/aléas inclus). Le builder le rend tel quel : le
    # PDF (outil ET Docs) == l'écran, même point de données, plus aucun appel commune_contexte ici.
    try:
        res = builder.construire_analyse_annonce_lien(res_annonce)
    except Exception:  # noqa: BLE001
        log.exception("analyse-annonce lien : échec technique")
        raise HTTPException(status_code=500, detail={"erreur": "erreur_technique",
                            "message": "Le document n'a pas pu être généré (erreur technique)."})
    return _pdf_response(res, "analyse-annonce")


# RECETTE-3 (T2, décision Vic) — le document Résumé est SUPPRIMÉ : sa route /resume/{idu}.pdf
# n'existe plus (aucun autre document ne l'appelait ; l'ex-redirection export.pdf pointe désormais
# vers le Dossier). Reste Dossier · Financier · Apporteur (+ Flash via facturation, Pré-dossier ZIP).


# DOCS-1 (décision Vic) — le Dossier banquier et l'Argumentaire sont SUPPRIMÉS : leurs routes de
# redirection vers /financier n'existent plus (aucun document ne les appelle ; le Financier/Bilan
# reste le seul document financier). Le Courrier garde son unique point d'entrée (api/courrier.py).
