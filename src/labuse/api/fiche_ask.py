"""M11 · SURFACE A — Recherche IA par fiche (barre conversationnelle).

Le client pose une question LIBRE sur LA parcelle affichée ; l'IA répond en langage clair, SOURCÉ,
à partir des SEULES données autorisées de cette fiche. Tout passe par le socle `labuse.ai.core` :
liste blanche en entrée, validation de sortie (sources + chiffres) en sortie. Aucune invention.

Décisions Vic (CADRE-M11 §1) appliquées ici :
 - Fiche source = PREMIUM (`_q_v2_fiche`) + agrégation FAISABILITÉ (legacy) — catalogue `_ask_context`.
 - Quota = 20 questions / fiche / jour / sujet (hit cache ne décompte pas).
 - Modèle = haiku par défaut, sonnet UNIQUEMENT pour les questions de faisabilité/montage.
 - Validation = celle du socle (hybride 1+3), jamais réimplémentée.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..ai import core
from ..faisabilite.residuel import fmt_pct_consomme as _fmt_pct
from .. import runs

router = APIRouter(tags=["ia"])

QUOTA_JOUR = 20  # questions / fiche / jour / sujet (plafond souple ; usage normal ≪ 20)

# Mots-clés → routage sonnet (raisonnement faisabilité/montage). UN SEUL point de décision.
_FAISA_KEYWORDS = re.compile(
    r"combien|construi|constructi|sdp|surface de plancher|faisabilit|rentab|charge fonci|"
    r"logement|densit|gabarit|r\+\d|bilan|marge|prix de sortie|monter|op[ée]ration",
    re.I)


def get_db():
    from .app import get_db as _g
    yield from _g()


def _choose_model(question: str) -> str:
    """haiku (restitution factuelle) par défaut ; sonnet SEULEMENT pour la faisabilité/montage."""
    return core.MODEL_REASONING if _FAISA_KEYWORDS.search(question or "") else core.MODEL_FACTUAL


# ───────────────────── Catalogue liste blanche (fiche premium + faisabilité) ─────────────────────
def _F(value, prov="SOURCE"):
    """Fabrique un Fact ; None → provenance ABSENT (l'IA dira « non disponible »)."""
    return core.Fact(value, "ABSENT" if value in (None, "", [], {}) else prov)


def _ask_context(db: Session, idu: str) -> tuple[dict, dict]:
    """Construit le CONTEXTE AUTORISÉ (Facts étiquetés) + les deep-links. Base premium + faisabilité.

    Retourne (facts, deeplinks). Défensif : un bloc manquant devient ABSENT, jamais une erreur."""
    from .app import _q_v2_fiche
    from ..verdict_servi import verdict_servi
    f = _q_v2_fiche(db, idu)  # fiche PREMIUM (ce que le client voit)
    # M48 (F1) : le classement SERVI au client, PAS le champ mort `statut` (matrice v1 éteinte M37).
    # verdict_servi traduit parcel_p_score_v2.tier — point de vérité unique (M34). L'IA doit dire
    # ce que la fiche affiche (« Brûlante »), jamais l'inverse.
    vs = verdict_servi(db, idu)

    regl = f.get("reglement_plu") or {}
    via = f.get("viabilisation") or {}
    pot = f.get("potentiel_transformation") or {}
    icd = f.get("icd") or {}
    dvf = f.get("dvf_parcelle") or {}
    # risques + motif d'exclusion : extraits des lignes de cascade tracées
    risques = [ln.get("detail") for ln in (f.get("lines") or [])
               if (ln.get("layer_name") or "") in ("risques", "georisque_alea")
               and ln.get("detail")]
    motifs_exclusion = [ln.get("detail") for ln in (f.get("lines") or [])
                        if ln.get("result") == "HARD_EXCLUDE" and ln.get("detail")]

    # Agrégation FAISABILITÉ (legacy) — pour « combien je peux construire »
    faisa = None
    try:
        pid = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        if pid is not None:
            from ..faisabilite.db import fiche_payload
            fp = fiche_payload(db, pid) or {}
            bil = fp.get("bilan") or {}
            # CHASSE-DONNEES-FIX-1 (Lot 3, C-23) — UN SEUL moteur de capacité dans le contexte IA :
            # le RÉSIDUEL servi (`potentiel_*`/`sdp_residuelle_m2` ci-dessous, bâti conservé, plafonné
            # par la cause). La fourchette faisabilité legacy (bâti RASÉ, ignore la cause) SORT du
            # contexte : le Copilote citait 0 (résiduel) ET 430 m² (fourchette) sur la même parcelle.
            # On ne garde ici que le hors-capacité (zone de calcul, charge foncière, fiabilité bilan).
            faisa = {
                "zone_resolue": fp.get("zone_resolue") or fp.get("zone"),
                "charge_fonciere_centrale": (bil.get("charge_fonciere") or {}).get("central")
                if isinstance(bil.get("charge_fonciere"), dict) else None,
                "bilan_fiable": bil.get("fiable"),
            }
    except Exception:  # noqa: BLE001 — la faisabilité ne casse jamais la fiche
        faisa = None

    # ── ÉQUIPEMENTS À PROXIMITÉ (parcel_amenites, distances OSM au plus proche, en mètres) ──
    amenites = None
    try:
        am = db.execute(text(
            "SELECT round(a.dist_ecole_m) AS ecole_m, round(a.dist_sante_m) AS sante_m, "
            "       round(a.dist_commerce_m) AS commerce_m, round(a.dist_tcsp_m) AS transport_commun_m "
            "FROM parcel_amenites a JOIN parcels p ON p.id = a.parcel_id WHERE p.idu = :i"),
            {"i": idu}).mappings().first()
        if am and any(v is not None for v in am.values()):
            amenites = {k: (int(v) if v is not None else None) for k, v in am.items()}
    except Exception:  # noqa: BLE001 — les aménités ne cassent jamais la fiche
        amenites = None

    # ── ZONAGE PLU : le bloc premium = {"zones": [{"zone","articles":[{regle,reference,url}], "url"...}]}.
    # MULTI-ZONES : on JOINT toutes les zones (une parcelle bizone affiche « U4b + UD », jamais une seule
    # présentée comme certaine). DEEP-LINK : 1re URL RÉELLEMENT présente (article puis document), sinon aucun.
    zones = regl.get("zones") or []
    zone_labels = [z.get("zone") for z in zones if z.get("zone")]
    zone_str = " + ".join(dict.fromkeys(zone_labels)) or None   # dédup en gardant l'ordre
    regles_zones = [{"zone": z.get("zone"), "regle": a.get("regle"), "reference": a.get("reference")}
                    for z in zones for a in (z.get("articles") or [])
                    if a.get("regle") or a.get("reference")] or None
    # PLU-EXCEPTIONS-1 — les exceptions au règlement (verbatim + article/page), par zone et par règle.
    # Servies au copilote pour qu'il CITE l'exception quand il cite la règle correspondante.
    reglement_exceptions = [
        {"zone": z.get("zone"), "regle": rv.get("libelle") or rv.get("cle"),
         "texte": e.get("texte"),
         "reference": " · ".join(x for x in [e.get("article"),
                                             (f"p.{e.get('page_pdf')}" if e.get("page_pdf") else None)] if x)}
        for z in zones for rv in (z.get("regles_valeurs") or []) for e in (rv.get("exceptions") or [])
        if (e.get("texte") or "").strip()] or None
    reglement_url = None
    for z in zones:                                            # deep-link VÉRIFIÉ mécaniquement, jamais mort
        for a in (z.get("articles") or []):
            if a.get("url"):
                reglement_url = a["url"]
                break
        if reglement_url:
            break
    if not reglement_url:
        reglement_url = next((z.get("url") for z in zones if z.get("url")), None)

    # ── M49 (Lot B) : l'IA doit TOUT montrer, pas que la sélection LABUSE. Version conversationnelle
    # du « Pourquoi pas ? » : motif exact d'écartement/déclassement/registre + vigilances + segment
    # Renouvellement + mode B. Les motifs STRUCTURELS (le tier EST le motif) sont explicités ici pour
    # que l'IA ne réponde jamais « non disponible » sur une déclassée dont la cause est le zonage.
    _MOTIF_STRUCTUREL = {
        "declasse_zone_fermee": "zone fermée à l'urbanisation (N/A au zonage, ou AU non ouverte)",
        "declasse_au_fermee": "zone AU fermée — urbanisation non encore ouverte",
        "declasse_au_statut_inconnu": "zone AU au statut d'ouverture indéterminé",
        "declasse_non_constructible": "géométrie inconstructible (assiette trop petite ou trop étroite)",
        "declasse_bati_revele": "bâti révélé — occupation détectée à l'orthophoto",
    }
    motif_classement = vs.get("motif") or _MOTIF_STRUCTUREL.get(vs.get("tier"))
    # vigilances informatives (SOFT_FLAG) — HORS couches personne physique (RGPD, M45) et techniques.
    _VIG_EXCLURE = {"age_dirigeant", "proprietaire", "residuel_socle", "ocs_ge", "zonage_plu_gpu"}
    vigilances = [ln.get("detail") for ln in (f.get("lines") or [])
                  if ln.get("result") == "SOFT_FLAG" and (ln.get("layer") or "") not in _VIG_EXCLURE
                  and ln.get("detail")] or None
    # segment Renouvellement (parcelle occupée à potentiel) — fait public si présent.
    _rn = f.get("renouvellement") or {}
    renouv_txt = (f"{_rn.get('libelle')} — rang {_rn.get('rang_segment')}/{_rn.get('total_segment')} "
                  f"(score {_rn.get('renouv_score')}/100)") if _rn else None
    # mode B (réhabilitation locative/défisc) quand applicable — sortie locative estimée.
    _mb = f.get("mode_b") or {}
    _loyer = (_mb.get("sortie_locative") or {}).get("loyer") or {}
    modeb_txt = (f"réhabilitation locative possible (population {_mb.get('population_tier')})"
                 + (f", loyer estimé {_loyer.get('mensuel_eur')} €/mois" if _loyer.get("mensuel_eur") else "")
                 ) if _mb.get("disponible") else None

    # COUVERTURE-24 — rejoué à l'écran le 01/12/2026 : sur Saint-André BI0229, le Copilote répondait « le
    # contexte ne contient aucune donnée sur les ER, EBC ou le DPU ». Il reçoit désormais les MÊMES faits que
    # la fiche : ce qui n'est pas vérifiable dans la commune (phrase du registre) et les droits de préemption
    # servis (DPU + ZAD/ENS/Conservatoire/SAFER avec base et réserve).
    from .. import couverture as _cv
    _disp = f.get("dispositifs") or {}
    non_verif = [ln.get("detail") for ln in (f.get("lines") or [])
                 if ln.get("result") == "UNKNOWN" and _cv.PHRASE_NON_VERIFIE in (ln.get("detail") or "")]
    _pres = _disp.get("prescriptions") or {}
    if _pres.get("etat") == "non_verifie" and _pres.get("detail"):
        non_verif.append(_pres["detail"])
    for _x in (_disp.get("preemption_autres") or []):
        if _x.get("etat") == "non_verifie" and _x.get("detail"):
            non_verif.append(_x["detail"])
    _al = f.get("aleas") or {}
    if _al.get("non_verifie"):
        non_verif.append(f"{', '.join(_al['non_verifie'])} : {_al.get('non_verifie_phrase') or _cv.PHRASE_NON_VERIFIE}")
    # structuré PAR FAMILLE (« zone humide » → constat) : rejoué à l'écran, une liste à plat faisait lire au
    # modèle l'inventaire des zones humides comme « un droit de préemption non vérifié ».
    _nv: dict[str, str] = {}
    for x in dict.fromkeys(x for x in non_verif if x):
        fam, _, reste = x.partition(" : ")
        _nv[(fam if reste else "donnée").strip()] = (reste or x).strip()
    non_verif = _nv or None
    _dpu = _disp.get("dpu") or {}
    preemption: list[str] = []
    if _dpu.get("etat") == "servi":
        preemption.append(("DPU renforcé" if _dpu.get("statut") == "renforce" else "DPU simple")
                          + (f" — {_dpu['base']}" if _dpu.get("base") else ""))
    elif _dpu.get("etat") == "hors":
        preemption.append("DPU : hors périmètre publié")
    elif _dpu:
        preemption.append(f"DPU : non déterminé — {_dpu.get('detail') or _cv.PHRASE_NON_VERIFIE}")
    from .servitudes import part_fr as _part_fr
    for _x in (_disp.get("preemption_autres") or []):
        if _x.get("etat") == "non_verifie":
            continue
        _t = _x.get("libelle") or ""
        if _x.get("part_pct") is not None:
            _t += f" ({_part_fr(_x['part_pct'])} % de la parcelle)"
        if _x.get("reserve"):
            _t += f", {_x['reserve']}"
        if _x.get("detail"):
            _t += f" — {_x['detail']}"
        preemption.append(_t)

    facts: dict[str, core.Fact] = {
        # ── COUVERTURE-24 — non vérifié dans la commune + droits de préemption (SOURCÉ) ──
        "donnees_non_verifiees_dans_la_commune": _F(non_verif),   # {famille: constat}
        "droits_de_preemption": _F(preemption or None),
        # ── identité / zonage (SOURCÉ) ──
        "idu": _F(f.get("idu")),
        "commune": _F(f.get("commune")),
        # CHASSE-DONNEES-FIX-1 (Lot 1) — le Copilote énonce la surface de TERRAIN servie à l'écran
        # (contenance|dessin), plus le dessin brut : il citait 117 505 m² quand la fiche sert 1 m².
        "surface_m2": _F(f.get("surface_terrain_m2") if f.get("surface_terrain_m2") is not None
                         else f.get("surface_m2")),
        "statut_tier": _F(vs.get("label")),   # M48 (F1) : verdict SERVI (« Brûlante »…), pas la matrice morte
        "rang_classement": _F(vs.get("rang")),
        "zone_plu": _F(zone_str),                     # toutes les zones jointes (« U4b + UD » si bizone)
        "reglement_regles": _F(regles_zones),         # règles + références par zone
        "reglement_exceptions": _F(reglement_exceptions),  # PLU-EXCEPTIONS-1 — exceptions verbatim par règle
        # ── viabilisation M-VIA (SOURCÉ) ──
        "viabilisation_indice": _F(via.get("band") or via.get("score")),
        "viabilisation_eau": _F((via.get("contributions") or {}).get("eau") if isinstance(via.get("contributions"), dict) else None),
        "viabilisation_assainissement": _F(via.get("assainissement_zonage") or (via.get("contributions") or {}).get("assainissement") if isinstance(via.get("contributions"), dict) else via.get("assainissement_zonage")),
        "viabilisation_elec": _F((via.get("contributions") or {}).get("elec") if isinstance(via.get("contributions"), dict) else None),
        "viabilisation_cout_raccordement": _F(via.get("cout_raccordement")),
        # ── risques (SOURCÉ) ──
        "risques": _F(risques or None),
        # ── potentiel de transformation (ESTIMÉ) ──
        "potentiel_niveau": _F(pot.get("niveau"), "ESTIME"),
        # CHASSE-FIX-1 (C06) — zone AU non ouverte : le Copilote dit « différé », jamais
        # « disponible » (même libellé servi que la fiche §Potentiel, règle au_differe).
        "capacite_differee": _F(pot.get("libelle") if pot.get("capacite_differee") else None,
                                "ESTIME"),
        # CHASSE-FIX-2 (D04) — la parcelle PORTE une cause de non-retenue (terrain exigu/PPR rouge/
        # zone fermée…) : le Copilote la NOMME (même libellé que la fiche §Potentiel + Dossier),
        # jamais un « non disponible » muet ni un faux potentiel sur une bande 0.
        "potentiel_non_retenue": _F(pot.get("libelle") if pot.get("cause") else None, "ESTIME"),
        "sdp_residuelle_m2": _F(pot.get("sdp_residuelle_m2") or pot.get("sdp_residuelle"), "ESTIME"),
        # COHERENCE-FIX-1 (lot B) — le Copilote cite ce que le client VOIT : > 300 → « > 300 »
        # (même règle que fiche/Dossier), jamais le 999 historique ni un exact trompeur.
        "pct_consomme": _F(_fmt_pct(pot.get("pct_consomme")), "ESTIME"),
        "sous_densite": _F(pot.get("sous_densite"), "ESTIME"),
        # ── ICD / score P (SOURCÉ, lecture seule) ──
        "icd_bande": _F(icd.get("bande") or icd.get("libelle")),
        "icd_manquants": _F(icd.get("manquants")),
        # ── DVF (SOURCÉ) ──
        "dvf_prix_m2_bati": _F(dvf.get("prix_m2_bati")),
        "dvf_derniere_mutation": _F(dvf.get("date")),
        # ── équipements à proximité (SOURCÉ — distances OSM au plus proche, en mètres) ──
        "amenites": _F(amenites),
        # ── motif d'exclusion (SOURCÉ) ──
        "motif_exclusion": _F(motifs_exclusion or None),
        # ── M49 (Lot B) : « l'IA doit tout montrer » — pourquoi cette parcelle est écartée/déclassée ──
        "motif_classement": _F(motif_classement),   # motif EXACT (registre / bâti saturé / structurel)
        "classement_registre": _F("classement ajusté après vérification manuelle (registre)"
                                  if vs.get("exception_registre") else None),
        "vigilances": _F(vigilances),                # signaux informatifs (accès, bruit, pente, risques…)
        "segment_renouvellement": _F(renouv_txt),    # parcelle occupée à potentiel de renouvellement urbain
        "mode_b_rehabilitation": _F(modeb_txt, "ESTIME"),
        # ── faisabilité (ESTIMÉ) ──
        "faisabilite": _F(faisa, "ESTIME"),
    }
    deeplinks = {}
    if reglement_url:   # SEULEMENT si une URL existe réellement — jamais de lien mort côté client.
        # rattaché aux clés que le modèle cite pour le PLU (zone / règles) → étiquette « Sourcé · … ↗ »
        deeplinks["zone_plu"] = reglement_url
        deeplinks["reglement_regles"] = reglement_url
    return facts, deeplinks


_ALLOWED = None


def _allowed_fields(facts: dict) -> set[str]:
    return set(facts)  # la liste blanche EST le catalogue construit ci-dessus (rien d'autre n'existe)


_SYSTEM = (
    "Tu es l'assistant foncier de LA BUSE. Le client pose une question sur UNE parcelle précise. "
    "Tu réponds en français, court, clair, ton d'expert prudent, à partir UNIQUEMENT du JSON de contexte "
    "fourni (données déjà calculées de cette parcelle).\n"
    "RÈGLES ABSOLUES :\n"
    "- N'utilise QUE les valeurs du contexte. N'invente AUCUN chiffre, règle, risque, prix ou donnée absente.\n"
    "- Chaque affirmation factuelle DOIT être suivie de sa source au format ⟨src:cle⟩ où `cle` est la clé "
    "exacte du champ du contexte (ex. « Zone 1AUb ⟨src:zone_plu⟩ »). Un chiffre DOIT venir d'un champ du contexte.\n"
    "- Un champ de provenance ABSENT (valeur nulle) = donnée NON disponible : réponds explicitement « cette "
    "information n'est pas disponible pour cette parcelle », ne DÉDUIS jamais une valeur.\n"
    "- Distingue SOURCÉ (donnée réelle) et ESTIMÉ (capacité/SDP/bilan — dis « estimé »).\n"
    "- EXCEPTIONS AU RÈGLEMENT : si tu cites une règle chiffrée (hauteur, emprise, recul, pleine terre, "
    "stationnement) qui figure dans `reglement_exceptions`, tu DOIS mentionner l'exception correspondante "
    "(la règle générale reste la règle ; l'exception se lit à côté), avec sa source ⟨src:reglement_exceptions⟩.\n"
    "- Si la question sort du périmètre de la fiche (ex. amiante, diagnostic non couvert), dis-le franchement : "
    "« cette information n'est pas disponible pour cette parcelle ».\n"
    "- FORME : réponds en phrases simples, SANS titres (##), SANS listes (-), SANS citations (>). "
    "Gras (**…**) au besoin uniquement, pour un chiffre ou un terme clé. Pas d'autre Markdown.\n"
    "Réponse : 1 à 4 phrases maximum."
)


class AskIn(BaseModel):
    question: str


def _sujet(request: Request) -> str:
    try:
        from .protection import sujet_quota
        return sujet_quota(request)          # M-K (P2-38) : quota IA/fiche épinglé au compte
    except Exception:  # noqa: BLE001
        return (request.client.host if request.client else "anon")[:64]


def _quota_used(db: Session, sujet: str, idu: str) -> int:
    db.execute(text("CREATE TABLE IF NOT EXISTS ia_ask_quota ("
                    " sujet varchar(64), idu varchar(14), jour date DEFAULT current_date, n integer DEFAULT 0,"
                    " PRIMARY KEY (sujet, idu, jour))"))
    return db.execute(text("SELECT n FROM ia_ask_quota WHERE sujet=:s AND idu=:i AND jour=current_date"),
                      {"s": sujet, "i": idu}).scalar() or 0


def _quota_inc(db: Session, sujet: str, idu: str) -> None:
    db.execute(text("INSERT INTO ia_ask_quota (sujet, idu, jour, n) VALUES (:s,:i,current_date,1) "
                    "ON CONFLICT (sujet, idu, jour) DO UPDATE SET n = ia_ask_quota.n + 1"),
               {"s": sujet, "i": idu})


@router.post("/parcels/{idu}/ask")
def parcel_ask(idu: str, body: AskIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Barre de fiche : question libre → réponse sourcée, groundée sur la fiche de CETTE parcelle."""
    question = (body.question or "").strip()
    if not question:
        return {"error": "question vide"}

    # 1. CACHE (ne décompte pas le quota) — clé (idu, run servi + EMPREINTE DE FRAÎCHEUR, question
    # normalisée). COHERENCE-FIX-1 (lot A) : l'empreinte (résiduel servi, millésimes sources, code)
    # entre dans la clé → une bascule/un millésime/un déploiement orpheline les réponses d'avant
    # (jamais resservies), au lieu de resservir un chiffre calculé sur l'état d'hier.
    from ..fraicheur_caches import empreinte_courte
    cle_run = f"{runs.current()}+{empreinte_courte(db)}"
    hit = core.cache_get(db, idu, cle_run, question)
    if hit is not None:
        return {**hit, "cached": True}

    # 2. QUOTA — 20 / fiche / jour / sujet ; seuls les VRAIS appels comptent
    sujet = _sujet(request)
    if _quota_used(db, sujet, idu) >= QUOTA_JOUR:
        return {"quota_atteint": True,
                "texte": "Vous avez atteint la limite de questions pour cette parcelle aujourd'hui.",
                "sources": []}

    # M44 — DISPOSITIF NON COUVERT : question d'éligibilité fiscale (Girardin/Pinel/Denormandie/LLI/
    # Loc'Avantages…) → réponse DÉTERMINISTE « non couvert à ce jour » (l'absence est dite, pas tue ;
    # jamais une affirmation d'éligibilité, jamais un silence, jamais un appel modèle qui inventerait).
    import re as _re
    if _re.search(r"girardin|pinel|denormandie|loc.?avantages|\blli\b|défisc|defisc|éligib|eligib",
                  question, _re.IGNORECASE):
        from ..faisabilite import defisc as _dfc
        return {"texte": (_dfc.message_non_couvert() + " Les dispositifs non couverts à ce jour : "
                          + " ; ".join(_dfc.dispositifs_non_couverts()) + ". "
                          + _dfc.mention_fiscale()),
                "sources": ["config/calibrage/defisc_2026.yaml (dispositifs couverts)"],
                "non_couvert": True}

    # 3bis. PLAFOND IA EN EUROS (COMPTE-2 Lot 5) — la barre de fiche coûte de l'IA et doit RESPECTER
    # le budget 2 €/jour/compte comme /ask et les missions (sinon un compte au plafond continuerait à
    # dépenser ici). Point unique `dashboard.depassement_budget_eur` (jour Réunion, éditable au
    # dashboard, relu à chaque question). dev_mode / pilote (compte None) : pas de blocage euros ici,
    # la garde par fiche (20/jour) reste. Aucun appel modèle si dépassé → aucune dépense de plus.
    from .. import config as _config
    if not _config.get_settings().dev_mode:
        from .dashboard import depassement_budget_eur
        from .tenant import current_compte
        d = depassement_budget_eur(current_compte(request))
        if d:
            return {"budget_atteint": True, "texte": d["detail"], "sources": [],
                    "budget_eur": d.get("budget_eur"), "depense_eur": d.get("depense_eur")}

    # 3. CONTEXTE AUTORISÉ (liste blanche) — rien hors catalogue n'est envoyé au modèle
    facts, deeplinks = _ask_context(db, idu)
    ctx = core.build_context(facts, allowed_fields=_allowed_fields(facts))

    # 4. ROUTAGE modèle + appel socle avec VALIDATION DE SORTIE (sources + chiffres)
    model = _choose_model(question)
    res = core.complete(
        db, kind="fiche_ask", model=model, max_tokens=400,
        system=_SYSTEM,
        context={"question": question, "parcelle": ctx},
        validate=True, require_sources=True)

    if res.degraded:
        return {"degraded": True, "texte": "Assistant IA momentanément indisponible — réessayez.",
                "sources": [], "reason": res.reason}

    _quota_inc(db, sujet, idu)  # un vrai appel a eu lieu → décompte (rejeté compris)

    if res.rejected:
        # sortie non sourçable (question hors-données type « amiante », ou chiffre non ancré) :
        # on N'AFFICHE PAS l'affirmation douteuse — message honnête « non disponible ».
        out = {"texte": "Cette information n'est pas disponible de façon sourcée pour cette parcelle.",
               "sources": [], "deeplinks": {}, "provenance": {}, "absent": True,
               "model": res.model, "rejected": True, "cached": False}
    else:
        # sources valides (⟨src:...⟩) → étiquettes + deep-links pour l'UI
        liens = {s: deeplinks[s] for s in res.sources if s in deeplinks}
        out = {"texte": res.text, "sources": res.sources, "deeplinks": liens,
               "provenance": {k: facts[k].provenance for k in res.sources if k in facts},
               "model": res.model, "rejected": False, "cached": False}

    # cache déterministe (temp 0) : validé OU rejeté → une question répétée ne rappelle plus le modèle
    core.cache_put(db, idu, cle_run, question, out, kind="fiche_ask")
    return out
