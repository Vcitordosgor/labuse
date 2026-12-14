"""EXPORTS-REBRANCHEMENT-1 lot 1 — LE MIROIR : le Dossier EST la fiche parcelle.

Le Dossier ne compose plus ses propres sections : il rend les DÉCLARATIONS de la fiche
(`declarations/fiche/` — sections.yaml pour l'ordre et les noms, chaque surface pour ses
lignes). Mêmes 11 sections, mêmes noms, même ordre, mêmes lignes que l'écran ; chaque valeur
vient du robinet unique (`robinet_fiche`, le payload `/parcels/{idu}`) et porte sa nature du
registre. Une ligne qui n'est pas déclarée n'existe pas au PDF (verrou V5d étendu) ; chaque
ligne rendue porte `data-quoi="<id>"` — c'est la preuve mécanique que le verrou lit.

Les lignes déclarées SANS valeur sur la parcelle sont dites sous « Vérifié, sans objet »
(en petit — le PDF n'a pas de clic pour déplier) avec leur phrase d'absence DÉCLARÉE.
Les lignes déclarées sans extracteur câblé sont OMISES et listées par `non_cables()` —
jamais un silence : le test de couverture les compte.

Cas particuliers assumés :
  · `simulation` (§11) = un encart de renvoi au document Financier, rien d'autre (lot 2) ;
  · la clôture « Sources, limites et mentions » suit les 11 sections (noms de sources seuls,
    aucun millésime — doctrine PAGE-SOURCES-1 du 18/09, lot 2).
"""
from __future__ import annotations

from typing import Any

from ..pente_fmt import pente_courte
from ..registre import declarations as DEC
from ..registre.valeur import Valeur
from .nature import chip
from .pieds import sources_lues
from .registre_fmt import fmt_eur, fmt_eur_m2, fmt_m, fmt_m2, fmt_pct, groupe
from .rendu import aside, esc, esc_noms, note, section, tuiles, verdict
from .verdicts import rendu_verdict, verdict_potentiel, verdict_reseaux, verdict_zonage

# ── EXPORTS-FIX-1 : normalisations d'affichage (lot A) ───────────────────────────────────────
import re as _re

#: EXPORTS-FIX-1 A7 — toute date ISO servie (AAAA-MM-JJ) s'imprime JJ/MM/AAAA. On ne touche PAS la
#: valeur du registre : on la met en forme au rendu (les codes type « 97408_PLU_20251217 » n'ont
#: pas de tiret et ne sont donc jamais capturés).
def _fr_dates(s: str) -> str:
    return _re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: f"{m.group(3)}/{m.group(2)}/{m.group(1)}", str(s))


def _mill_client(s) -> str:
    """DOCS-1 — un millésime affiché au client : date en jj/mm/aaaa (jamais ISO), et « ingéré le »
    (mot de cuisine interne) devient « au » (producteur unique `millesime_source.libelle_date_source`
    corrigé à la source ; ceci nettoie aussi un libellé déjà composé et servi par un cache de fiche)."""
    return _fr_dates(str(s)).replace("ingéré le ", "au ").replace("ingérée le ", "au ")


#: EXPORTS-FIX-1-BIS point 1 — nomenclature d'USAGE du sol OCS GE (dimension US, IGN v2.0), reprise
#: CODE PAR CODE de la nomenclature officielle (portail de l'artificialisation / IGN ; cf.
#: src/labuse/ingestion/ocsge.py). L'ancienne table inversait US1.1 (agriculture, pas résidentiel) et
#: US5 (résidentiel, pas « sans usage »). Repli : le code seul si la classe n'est pas au catalogue.
_OCS_GE_US = {
    "US1.1": "Agriculture",
    "US1.2": "Sylviculture",
    "US1.3": "Activités d'extraction",
    "US1.4": "Pêche et aquaculture",
    "US1.5": "Production de sel",
    "US2": "Production secondaire (industrie)",
    "US3": "Production tertiaire",
    "US235": "Production et usage résidentiel (secondaire, tertiaire, résidentiel)",
    "US4.1.1": "Réseau routier",
    "US4.1.2": "Réseau ferré",
    "US4.1.3": "Transport aérien",
    # COUVERTURE-24 (01/12/2026) — Dossier rejoué à l'écran : « US6.3 » servi en code brut (59 028 parcelles).
    # Libellés du descriptif de contenu OCS GE de l'IGN (DC_OCS_GE_1-1, data.geopf.fr) ; US4.2 et US4.3 étaient
    # INVERSÉS ici (4.2 = logistique et stockage, 4.3 = réseaux d'utilité publique).
    "US4.1.4": "Réseaux de transport fluvial et maritime",
    "US4.2": "Services de logistique et de stockage",
    "US4.3": "Réseaux d'utilité publique",
    "US5": "Usage résidentiel",
    "US6.1": "Zones en transition",
    "US6.2": "Zones abandonnées",
    "US6.3": "Sans usage",
}


def _ocs_ge_libelle(code: str) -> str:
    c = str(code).strip()
    # jamais un code brut seul au client : un code hors catalogue est dit comme tel
    return _OCS_GE_US.get(c) or f"usage non libellé dans la nomenclature OCS GE (code {c})"


#: EXPORTS-FIX-1 A5 — libellés des catégories de servitudes d'utilité publique (code CNIG → clair).
_SUP_CAT = {
    "PM1": "plan de prévention des risques naturels (PPR)",
    "PM2": "plan de prévention des risques technologiques (PPRT)",
    "PM3": "plan de prévention des risques miniers",
    "AC1": "abords de monuments historiques", "AC2": "sites classés ou inscrits",
    "AC4": "aire de mise en valeur de l'architecture et du patrimoine",
    "AS1": "protection des eaux (captage)", "EL3": "halage et marchepied",
    "EL7": "alignement des voies", "I4": "lignes électriques", "T1": "voies ferrées",
    "PT1": "protection des centres de réception radioélectriques",
    "PT2": "protection contre les obstacles (radioélectrique)", "PT3": "communications téléphoniques",
    "A1": "forêts de protection", "A4": "cours d'eau non domaniaux",
}


def _sup_libelle(cat: str) -> str:
    lib = _SUP_CAT.get(str(cat).strip().upper())
    return f"{cat} — {lib}" if lib else str(cat)


def _frr_libelle(frr: dict) -> str:
    """EXPORTS-FIX-1 C2 — FRR à La Réunion, dit juste. La FAQ FRR de la DGCL (MAJ juillet 2025) est
    explicite : seules les communes de la ZONE SPÉCIALE D'ACTION RURALE (les Hauts, décret n° 78-690
    du 23/06/1978) sont classées FRR, et elles n'ouvrent QUE les mesures NON FISCALES — l'exonération
    de l'art. 44 quindecies A CGI ne s'applique PAS dans les DOM. Sans test géométrique à la parcelle
    (classement « partie » = commune classée en partie), on ne dit pas « Parcelle DANS »."""
    partie = frr.get("classement") == "partie"
    tete = ("Commune classée FRR en partie — zone spéciale d'action rurale des Hauts (décret 1978) ; "
            "position de cette parcelle dans le périmètre non vérifiée géométriquement"
            if partie else "Parcelle en zone FRR — zone spéciale d'action rurale des Hauts")
    return (tete + ". À La Réunion, ce classement n'ouvre que les mesures NON FISCALES "
            "(FAQ FRR DGCL, juillet 2025) : l'exonération d'impôt de l'art. 44 quindecies A CGI "
            "ne s'y applique pas — à confirmer par un fiscaliste.")


def _norm_ebc(lib: str) -> str:
    """EXPORTS-FIX-1 A1 — « EBC Espace Boisé Classé » → « Espace boisé classé »."""
    l = str(lib).strip()
    if l.upper().startswith("EBC "):
        l = l[4:].strip()
    if l.lower().startswith("espace bois"):
        return "Espace boisé classé"
    return l


#: EXPORTS-FIX-1 A4 — natures d'aléa servies avec un code technique (« mouvement_terrain »).
def _nature_alea(nat: str) -> str:
    return _re.sub(r"mouvement_terrain", "mouvement de terrain", str(nat)).replace("_", " ")


#: EXPORTS-FIX-1 A8 — phrases d'absence servies en jargon interne, dites en clair au rendu (le
#: fait est conservé ; seul le vocabulaire client change — la valeur du registre n'est pas modifiée).
_ABSENCE_CLAIR = {
    "cosia_detecte_m2": "Bâti détecté par IA (CoSIA) : cohérent avec la cartographie IGN, rien à signaler.",
    # EXPORTS-FIX-1 B5 — `dispositifs_parcelle` = les SERVITUDES d'utilité publique (SUP) seules ;
    # ER/EBC/DPU/PEB sont des lignes distinctes avec leur propre absence. La phrase ne doit donc
    # PAS revendiquer « aucune prescription (ER/EBC/DPU/PEB) » quand un DPU, lui, est présent.
    # CHASSE-FIX-1 (C23) — l'absence est conditionnée aux assiettes PUBLIÉES (couverture
    # partielle par construction) ; le « non couvert commune » voyage par sup_etat/cascade.
    "dispositifs_parcelle": ("Aucune servitude d'utilité publique (SUP) intersectant la parcelle, "
                             "sur les assiettes publiées pour la commune (GPU)."),
    # EXPORTS-FIX-1 C4 — la RTAA DOM s'applique à TOUT logement neuf : jamais « aucune exigence ».
    "rtaa_exigences": ("RTAA DOM : conception réglementée pour tout logement neuf (aération "
                       "traversante, protection solaire, eau chaude solaire) — à intégrer au projet."),
    # EXPORTS-FIX-1-BIS point 3 — la ligne « insuffisant » du terrain nu nomme SON périmètre (rayon
    # 500 m, le même que l'ancien bâti secteur), pas un « secteur » ambigu avec le « secteur cadastral »
    # des médianes par type.
    # CHASSE-FIX-1 (C12) — le périmètre RÉEL est la section cadastrale (repli commune),
    # jamais un rayon : dvf_secteur_medianes est clé left(idu,10) (registre/lectures.py).
    "prix_terrain_secteur_eur_m2": ("Terrain nu — section cadastrale : échantillon DVF "
                                    "insuffisant pour une médiane fiable."),
}

#: EXPORTS-FIX-4 (E9) — lignes qui ne parlent QUE d'un bâti : omises sur une parcelle non bâtie.
_LIGNES_BATI_SEUL = {"hauteur_bati_m", "hauteur_egout_mesuree_m", "cosia_detecte_m2", "pente_toit_deg",
                     "nature_toit", "marge_surelevation_m", "rnb_batiments_liste", "ban_plus_adresses_bati",
                     "gabarit_implantation_m2", "dpe_connu"}

#: EXPORTS-FIX-1 C3 — le SAR n'est pas en base : la ligne « Aucune divergence SAR indiquée » ne
#: doit pas s'imprimer (elle affirme un contrôle qui n'a pas eu lieu). Absence purement masquée.
# DOCS-COHERENCE-1 (B4) — la mixité sociale tient en UNE ligne (la clause) : le seuil en m² et le
# quota en % sont des DÉTAILS de cette clause (ils s'affichent quand ils sont servis), jamais une
# 2ᵉ/3ᵉ ligne « non renseigné » qui répète l'absence de la clause.
_ABSENCE_MASQUEE = {"sar_divergence", "mixite_seuil_m2", "mixite_quota_pct"}

#: DOCS-DA-1 (arbitrage Vic, inventaire-dossier-1) — RETRAITS CÔTÉ DOSSIER (l'écran garde ses lignes ;
#: le Dossier épure). Ces faits sont techniques ou non pertinents pour l'opérateur foncier : on ne les
#: imprime NI en valeur NI en absence dans le Dossier.
_RETIRES_DOSSIER = {
    "rnb_batiments_liste",            # identifiants RNB (référence technique sans valeur client)
    "ban_plus_adresses_bati",         # adresses BAN PLUS (doublon de l'adresse principale)
    "enr_exclue_parcelle",            # APER (hors sujet pour cette parcelle)
    "mesures_compensatoires_parcelle",  # GéoMCE (donnée nationale rare, sur-détaillée)
    "tcsp_stationnement_allege",      # « hors rayon TCSP » (absence peu signifiante)
}
#: Faits à GARDER quand ils sont servis, mais dont on N'IMPRIME PAS l'ABSENCE dans le Dossier (une
#: absence non informative : échantillon insuffisant, aucun millésime connu).
_RETIRES_ABSENCE_DOSSIER = {
    "prix_neuf_vefa_acte_eur_m2",     # VEFA : retiré quand l'échantillon est insuffisant (absent)
    "proprietaire_timeline_liste",    # historique de détention : retiré pour un particulier (nul)
}

#: EXPORTS-FIX-1 C6 — marqueurs d'une donnée NON DISPONIBLE (non calculée/déterminée), à distinguer
#: d'un « vérifié : rien » (contrôle fait, rien trouvé). Deux encadrés distincts au rendu.
_MARQUEURS_NON_DISPO = ("non calcul", "non détermin", "non estim", "non relev", "non renseign",
                        "non évalu", "non dispon", "rien d'évalu", "non chiffr")


def _est_non_dispo(phrase: str) -> bool:
    p = str(phrase).lower()
    return any(m in p for m in _MARQUEURS_NON_DISPO)


def _raison_marge_surelevation(fiche: dict, valeurs) -> str | None:
    """CHIRURGICAL-FIX-1 (LOT K 3c) — raison CONCRÈTE de l'absence de marge de surélévation, avec les
    chiffres : hauteur mesurée à l'égout vs limites réglementaires (égout ET faîtage). IS0448 : 4,1 m
    mesurés à l'égout, limite 4,5 m à l'égout mais 7 m au faîtage — la surélévation se juge au faîtage,
    repère différent de la mesure, d'où pas de marge unique. None si on n'a pas les chiffres."""
    eg = _v(valeurs, "hauteur_egout_mesuree_m")
    if not isinstance(eg, (int, float)):
        return None
    he = hf = None
    try:
        from ..faisabilite.zonage import resolve_zone
        _zc = next((z.get("zone") for z in ((fiche.get("reglement_plu") or {}).get("zones") or [])), None)
        zr = resolve_zone(_zc, fiche.get("commune")) if _zc else None
        he, hf = getattr(zr, "he_m", None), getattr(zr, "hf_m", None)
    except Exception:  # noqa: BLE001
        pass
    if not (isinstance(he, (int, float)) and isinstance(hf, (int, float))):
        return None
    _f = lambda x: f"{x:g}".replace(".", ",")   # noqa: E731
    return (f"Marge de surélévation non calculable : la hauteur est mesurée à l'égout ({_f(eg)} m, sous "
            f"la limite d'égout de {_f(he)} m), mais la surélévation est plafonnée au faîtage ({_f(hf)} m) "
            "— un repère différent de la mesure, d'où pas de marge au même niveau.")


def _absence_une_raison(phrase: str, zone, *, gabarit_bloque: bool = False,
                        bati_connu: bool = False, hauteur_mesuree: bool = False) -> str:
    # EXPORTS-FIX-1 C6 / BIS point 11 — jamais « A ou B » : on tranche selon le contexte réel.
    #  · « (zone non constructible ou X) » → selon la zone (A/N → non constructible) ;
    #  · « (hauteur de règle ou bâti non déterminés) » → si le gabarit est bloqué, c'est la hauteur de
    #    règle ; CHIRURGICAL-FIX-1 (LOT I 3b) : si l'EMPRISE BÂTIE est connue (le Dossier donne p. ex.
    #    128 m² bâtis sur IS0448), le bâti N'EST PAS « non déterminé » ;
    #    CHIRURGICAL-FIX-1 (LOT J pt3d) : si en plus la HAUTEUR du bâti est MESURÉE (IS0448 : 4,1 m à
    #    l'égout, le Dossier l'affiche), on ne dit pas « hauteur du bâti non mesurée » (faux) — la marge
    #    manque parce que la règle de hauteur de la zone n'est pas comparable à cette mesure (référence
    #    ou valeur non résolue). Sinon seulement : « hauteur du bâti non mesurée » / « bâti non déterminé ».
    non_constructible = str(zone or "").upper() in ("A", "N")
    p = _re.sub(r"\(zone non constructible ou ([^)]+)\)",
                lambda m: "(zone non constructible)" if non_constructible else f"({m.group(1)})",
                str(phrase))
    if gabarit_bloque:
        _bati = "hauteur de règle non déterminée"
    elif hauteur_mesuree:
        _bati = "hauteur de la zone non comparable à la hauteur mesurée du bâti"
    elif bati_connu:
        _bati = "hauteur du bâti non mesurée"
    else:
        _bati = "bâti non déterminé"
    p = _re.sub(r"\(hauteur de règle ou bâti non déterminés\)", f"({_bati})", p)
    return p


#: EXPORTS-FIX-1-BIS point 8 — sources citées au §5 (ABF, ICPE, cavités) qui n'avaient AUCUNE ligne :
#: quand la cascade les a LUES (result PASS), on imprime leur « vérifié : rien » ; sinon elles sortent
#: des listes (elles n'apparaissent alors ni au pied ni au §12, faute d'avoir été servies).
_SOURCES_VERIFIE_RIEN = {
    "abf": "ABF / Monuments historiques : hors périmètre de protection.",
    "icpe": "ICPE : aucune installation classée relevée à proximité.",
    "cavite": "Cavités souterraines : aucune recensée à proximité.",
    "cavites": "Cavités souterraines : aucune recensée à proximité.",
}


def _lignes_verifie_rien(fiche: dict) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    vus: set[str] = set()
    for l in (fiche.get("lines") or []):
        if not isinstance(l, dict):
            continue
        lay = l.get("layer")
        if lay in _SOURCES_VERIFIE_RIEN and l.get("result") == "PASS" and lay not in vus:
            vus.add(lay)
            out.append((lay, _SOURCES_VERIFIE_RIEN[lay]))
    return out


def _n_aleas(valeurs: dict) -> int | None:
    """EXPORTS-FIX-1-BIS point 6 — le nombre d'aléas IMPRIMÉS au §5 (aleas_parcelle_liste), qui doit
    valoir le chiffre de la garde et du §5 (au lieu de n_vigilances, un compteur de couches interne)."""
    v = valeurs.get("aleas_parcelle_liste")
    aleas = v.valeur if v is not None else None
    return len(aleas) if isinstance(aleas, list) else None


def _absence_clair(quoi: str, phrase: str) -> str:
    return _ABSENCE_CLAIR.get(quoi, phrase)


#: EXPORTS-FIX-1 B2 — une piscine détectée (FLAIR + CoSIA) n'est ni un dispositif fiscal ni un
#: périmètre : elle est un élément du terrain (§2), jamais compté au §7. On la repère et la retire.
def _is_piscine(per: dict) -> bool:
    return isinstance(per, dict) and "piscine" in (per.get("libelle") or "").lower()


def _perimetres_hors_piscine(v: dict) -> list:
    return [p for p in (v.get("perimetres") or []) if not _is_piscine(p)]


def _piscine_dispositif(v: dict) -> dict | None:
    for p in (v.get("perimetres") or []):
        if _is_piscine(p):
            return p
    return None


# ── la structure : sections + lignes, depuis les déclarations ────────────────────────────────


def structure() -> list[dict]:
    """Les sections de la fiche (ordre de sections.yaml), chacune avec ses lignes déclarées.
    Ordre des lignes dans une section : en_tete avant replie, puis (surface, rang)."""
    surfaces = [s for s in DEC.charger()[0] if s.categorie == "fiche"]
    par_section: dict[str, list] = {}
    for s in surfaces:
        for l in s.donnees:
            cle = l.fiche_section or s.fiche_section
            if cle:
                par_section.setdefault(cle, []).append((s, l))
    out = []
    for sec in DEC.sections_fiche():
        # DOCS-1 (décision Vic) — le §11 « Simulation » du Dossier DISPARAÎT (il renvoyait au Financier,
        # supprimé). On le retire de LA structure unique → sommaire ET corps le perdent ensemble, et la
        # numérotation des sections suivantes (Limites et sources) remonte d'un cran, sans décalage.
        if sec["id"] == "simulation":
            continue
        lignes = sorted(par_section.get(sec["id"], []),
                        key=lambda t: (t[1].etat != "en_tete", t[0].surface, t[1].rang))
        out.append({**sec, "lignes": lignes})
    return out


def ids_declares() -> set[str]:
    return {l.quoi for s in DEC.charger()[0] if s.categorie == "fiche" for l in s.donnees}


def non_cables() -> list[str]:
    """Les ids déclarés sur la fiche SANS extracteur au robinet — omis du rendu, comptés ici."""
    from .robinet_fiche import EXTRACTEURS
    return sorted(cid for cid in ids_declares() if cid not in EXTRACTEURS)


# ── formats scalaires (comment.format du FORMAT.md) ──────────────────────────────────────────

def _fmt_scalaire(fmt: str | None, v: Any) -> str:
    try:
        # EXPORTS-FIX-4 (§4) — « m2 » / « pct » (déclarations de la mixité) : l'unité est imprimée
        # (« 1 800 m² », « 30 % »), plus jamais un nombre nu.
        if fmt in ("entier_m2", "m2"):
            return fmt_m2(v)
        if fmt == "pct":
            return fmt_pct(v)
        if fmt == "euro":
            return fmt_eur(v)
        if fmt == "euro_m2":
            return fmt_eur_m2(v)
        if fmt == "pourcent":
            return fmt_pct(v)
        if fmt == "metre":
            return fmt_m(v)
        if fmt == "degre":
            return f"{str(v).replace('.', ',')}°"
        if fmt == "entier":
            return groupe(round(float(v)))
    except (TypeError, ValueError):
        pass
    return esc(v)


# ── rendeurs par id (valeurs structurées) — la phrase de l'écran, jamais un dump ─────────────

def _r_prix_achat(v):
    from ..faits_parcelle import phrase_vente_groupee   # FICHE-20-FIX-1 B10 — comme l'écran
    if (g := phrase_vente_groupee(v)):
        return esc(g)
    d = f"{fmt_eur(v['valeur'])}" if v.get("valeur") else ""
    quand = (v.get("date_mutation") or "")[:4]
    nat = v.get("nature") or ""
    bits = [b for b in (d, nat.lower() if nat else "", quand) if b]
    txt = " — ".join(bits[:1] + [", ".join(bits[1:])] if len(bits) > 1 else bits)
    # EXPORTS-FIX-4 (Lot 4) — prix au m² de la vente, à côté du terrain nu du secteur.
    if v.get("prix_m2_parcelle"):
        txt += f" · soit {groupe(v['prix_m2_parcelle'])} €/m² de terrain"
        if v.get("prix_m2_secteur"):
            txt += (f" (terrain nu du secteur : {groupe(v['prix_m2_secteur'])} €/m²"
                    + (f", {groupe(v['n_secteur'])} ventes" if v.get("n_secteur") else "") + ")")
    return txt


def _r_copros(v):
    n = len(v) if isinstance(v, list) else 1
    return f"{n} copropriété{'s' if n > 1 else ''} enregistrée{'s' if n > 1 else ''} (RNIC)"


def _segments_timeline(v: list) -> list[tuple[str, int, int]]:
    """CORRECTION-1 — la frise par SEGMENTS (millésimes consécutifs du même titulaire), comme l'écran :
    [(libellé, début, fin)]. Un titulaire NON propriétaire (droit connu) est nommé par son rôle
    (« Emphytéote : X »), jamais comme propriétaire. Avant : le 1er nom couvrait toute la période."""
    segs: list[list] = []
    for x in v:
        if not x.get("millesime"):
            continue
        nom = (x.get("role_titulaire") if x.get("est_proprietaire") is False and x.get("role_titulaire")
               else (x.get("denomination") or "PM non identifiable"))
        cle = (x.get("siren"), nom)
        if segs and segs[-1][0] == cle:
            segs[-1][3] = int(x["millesime"])
        else:
            segs.append([cle, nom, int(x["millesime"]), int(x["millesime"])])
    return [(nom, a, b) for _cle, nom, a, b in segs]


def _r_timeline(v):
    if not isinstance(v, list) or not v:
        return ""
    return esc(" · ".join(f"{nom} ({a}–{b})" if a != b else f"{nom} ({a})"
                          for nom, a, b in _segments_timeline(v)))


def permis_incoherence_note(dep, aut) -> str:
    """DONNEES-6/7 — dépôt enregistré APRÈS l'autorisation (incohérence du producteur SDES/Dido).
    On ne réordonne JAMAIS les dates ; on qualifie l'écart : au-delà d'1 MOIS, c'est le plus souvent
    un permis modificatif ou transféré (nouveau dépôt postérieur sur l'autorisation d'origine — le
    flux open data ne porte pas le n° de modificatif, on le DIT comme tendance) ; sous 1 mois, on ne
    présume rien (« dates incohérentes chez le producteur »). Rend "" si les dates sont cohérentes."""
    from datetime import date as _date
    if not (dep and aut) or str(aut) >= str(dep):
        return ""
    try:
        gap = (_date.fromisoformat(str(dep)[:10]) - _date.fromisoformat(str(aut)[:10])).days
    except (ValueError, TypeError):
        gap = 0          # dates non parsables mais aut<dep : on reste sur la mention prudente
    if gap > 31:
        return "Dépôt enregistré après l'autorisation — souvent un permis modificatif ou transféré"
    return "dates incohérentes chez le producteur"


def _date_permis(iso, *, depot=False):
    """CHASSE-DOCS-FIX-1 (E-13) — Sitadel ne publie que l'ANNÉE de dépôt (jour fabriqué « -01-01 ») :
    rendu « en 2024 », jamais une date ISO ni un faux jour. Les autres dates passent en FR JJ/MM/AAAA."""
    if not iso:
        return None
    m = _re.match(r"(\d{4})-(\d{2})-(\d{2})", str(iso))
    if not m:
        return str(iso)
    y, mo, da = m.groups()
    if depot and mo == "01" and da == "01":
        return f"en {y}"
    return f"{da}/{mo}/{y}"


def _r_permis_liste(v):
    # DONNEES-5 — la MÊME liste que l'écran (HistoriqueSiteBlock) : chaque permis daté (type,
    # dépôt, autorisation), 6 max comme la fiche, plus le reste compté. Même source (historique_site).
    if not isinstance(v, list) or not v:
        return ""
    lignes = []
    for pm in v[:6]:
        t = esc(pm.get("type") or "permis")
        dep = pm.get("date_depot")
        aut = pm.get("date_autorisation")
        # OUTIL-PERMIS-FIX-8 (LOT 1) — le dépôt vient déjà filtré par la fonction unique (NULL si écarté).
        # Quand il est absent, on NE RECOPIE PLUS l'autorisation sous « déposé » (contre-audit ASTRA-4,
        # point 1) : rien n'est écrit à sa place. On dit alors seulement « autorisé … ».
        dep_txt = _date_permis(dep, depot=True) if dep else None
        morceaux = []
        if dep_txt:
            morceaux.append(f"déposé {esc(dep_txt)}")
        if aut:
            morceaux.append(f"autorisé {esc(_date_permis(aut))}")
        note = permis_incoherence_note(dep, aut)   # littéral de confiance (2 valeurs fixes) — pas d'esc
        ligne = t + (" — " + ", ".join(morceaux) if morceaux else "") + (f" · {note}" if note else "")
        lignes.append(ligne)
    reste = f" (+{len(v) - 6} autres)" if len(v) > 6 else ""
    return f"{len(v)} permis sur la parcelle (Sitadel) — " + " ; ".join(lignes) + reste


def _r_er_ebc(v):
    # EXPORTS-FIX-1 A1 — la valeur servie peut être un dict OU une liste de dicts : dans les deux
    # cas on rend une phrase (« Espace boisé classé — 89,6 % de la parcelle »), jamais le dict brut.
    item = v[0] if isinstance(v, list) and v else v
    if isinstance(item, dict):
        lib = _norm_ebc(item.get("libelle") or item.get("detail") or "parcelle concernée")
        part = item.get("part_pct")
        return esc(f"{lib} — {groupe(part, 1)} % de la parcelle" if part else lib)
    return esc(item)


def _r_dpu(v):
    # EXPORTS-FIX-3 LOT 3 (#1) — commune sans périmètre DPU ingéré : le fait est « non vérifié »,
    # jamais « hors périmètre / rien à signaler » (qui affirmerait un contrôle qui n'a pas eu lieu).
    if isinstance(v, dict) and v.get("etat") == "non_ingere":
        # COUVERTURE-24 lot 1 — la phrase standard du registre de couverture.
        from .. import couverture as _cv
        return esc(f"Droit de préemption urbain : {_cv.PHRASE_NON_VERIFIE} (périmètre du DPU simple non "
                   "publié au Géoportail de l'urbanisme).")
    # EXPORTS-FIX-1 A6 — la valeur dit le FAIT, jamais le sigle nu (« DPU : DPU »).
    base = v.get("base") if isinstance(v, dict) else None     # COUVERTURE-24 — périmètre d'après un texte
    if isinstance(v, dict) and v.get("statut") == "renforce":
        # 02/12 — seul le périmètre RENFORCÉ couvre la parcelle (Le Port AH1072) : le dire, comme la fiche,
        # plutôt qu'une phrase qui se lit comme un DPU simple à côté de l'alerte « DPU renforcé ».
        return esc("Parcelle dans le périmètre du droit de préemption urbain renforcé : la commune peut "
                   "préempter à la vente, y compris les biens que le DPU simple exclut (lots de "
                   "copropriété, immeubles achevés depuis moins de 10 ans — art. L211-4 du code de "
                   "l'urbanisme)" + (f" — {base}" if base else ""))
    return esc("Parcelle dans le périmètre du droit de préemption urbain (DPU) : "
               "la commune peut préempter à la vente" + (f" — {base}" if base else ""))


def _r_peb(v):
    z = v.get("zone")
    return esc(f"Zone {z} du plan d'exposition au bruit" + (f" — {v['detail']}" if v.get("detail") else ""))


def _r_sup(v):
    # EXPORTS-FIX-1 A5 — dédoublonnage par catégorie CNIG (deux assiettes PM1 = UNE servitude PM1)
    # et libellé clair de chaque catégorie, jamais le code d'assiette technique répété.
    if isinstance(v, list):
        cats: list[str] = []
        mills: list[str] = []      # RETOUCHES-1 point 7 — millésime(s) des SUP intersectées
        for x in v:
            if not x:
                continue
            cat = str((x.get("categorie") if isinstance(x, dict) else None) or x)
            if cat not in cats:
                cats.append(cat)
            m = x.get("millesime") if isinstance(x, dict) else None
            if m and m not in mills:
                mills.append(m)
        libs = [_sup_libelle(c) for c in cats[:6]]
        s = f"{len(cats)} servitude{'s' if len(cats) > 1 else ''} — " + " · ".join(libs)
        if mills:   # libellé daté déjà nommé — DOCS-1 : jj/mm/aaaa, jamais « ingéré le »
            s += " · " + " · ".join(_mill_client(m) for m in mills[:3])
        return esc(s)
    return esc(v)


def _r_statut_plu(v):
    # EXPORTS-FIX-1 C1 — date d'APPROBATION du PLU (Sudocuh) + dernière évolution ; la date GPU
    # (« horizon », 2025-12-17) est dite comme une PUBLICATION, jamais comme une approbation.
    #  · La Possession : approuvé le 12/06/2019 ; Saint-Paul : le 27/09/2012 (recette).
    appro = v.get("approbation_sudocuh")
    evol = v.get("evolution_sudocuh")
    gpu = v.get("horizon")
    if appro:
        # CHIRURGICAL-FIX-1 (LOT J pt3g) — UNE SEULE date porte « version servie » (l'approbation de la
        # version que LABUSE sert, ci-dessous) : les autres dates (évolution engagée, approbation
        # enregistrée au GPU) sont des REPÈRES, jamais une seconde « version servie » (ambiguïté levée).
        s = f"PLU approuvé le {_fr_dates(appro)}"   # EXPORTS-FIX-4 (A5/§4) — plus de « version servie »
        if evol and evol != appro:
            s += f" — dernière évolution engagée le {_fr_dates(evol)}"
        if gpu and str(gpu) != str(appro):
            # `horizon` = date_mairie = date d'approbation enregistrée au GPU (app._q_v2_fiche), citée ici
            # comme repère (pas « version servie »).
            s += f" — approbation enregistrée au GPU le {_fr_dates(gpu)}"
        s += " (une évolution publiée depuis au GPU n'est pas confrontée ici)"
        return esc(s + ".")
    if gpu:   # à défaut (pas d'approbation Sudocuh) : la date GPU est une APPROBATION (date_mairie).
        return esc(f"PLU — version servie par LABUSE, approuvée le {_fr_dates(gpu)} "
                   f"(une évolution publiée depuis au GPU n'est pas confrontée ici).")
    # EXPORTS-FIX-1 A7 — repli : dates ISO servies → JJ/MM/AAAA.
    return esc(_fr_dates(v.get("libelle") or ""))


def _r_scot(v):
    # EXPORTS-FIX-1 A6/A7 — la valeur ne répète pas le libellé « SCOT » de la ligne (« SCOT SCOT
    # TCO »), et sa date d'approbation s'imprime JJ/MM/AAAA.
    s = _fr_dates(v if isinstance(v, str) else (v.get("libelle") if isinstance(v, dict) else str(v)))
    s = _re.sub(r"^\s*SCOT\s+", "", s)
    return esc(s)


def _r_usage_sol(v):
    # EXPORTS-FIX-1 A4 — code d'usage OCS GE → libellé français (nomenclature IGN).
    return esc(_ocs_ge_libelle(v))


def _r_gabarit_motif(v):
    # EXPORTS-FIX-1 A8 — motif interne « PLU non calibré pour la zone A (estimation générique) »
    # dit en clair, sans jargon de calibration.
    s = str(v or "")
    m = _re.match(r"PLU non calibré pour la zone (\S+)", s)
    if m:
        return esc(f"Règles de la zone {m.group(1)} non détaillées dans LABUSE — gabarit non chiffré ici.")
    return esc(s)


def _r_aleas(v, val: Valeur):
    rows = []
    for a in v:
        nat = esc(_nature_alea(a.get("nature") or "Aléa"))   # EXPORTS-FIX-1 A4 — jamais « mouvement_terrain »
        lib = esc(a.get("libelle") or "")
        niv = a.get("niveau")
        if niv:
            lib += esc(f" — aléa de niveau {niv}") if "niveau" not in (a.get("libelle") or "") else ""
        # RETOUCHES-1 point 7 — le libellé daté de la source (déjà nommé par servitudes.aleas_parcelle :
        # « millésime <X> » si publié amont, sinon « ingéré le JJ/MM/AAAA ») s'imprime sur la ligne.
        # DOCS-DA-1 (V10) — pour un PPR : UNE SEULE date, celle de l'APPROBATION du PPR de la COMMUNE
        # (a.ppr[].approbation), JAMAIS la date d'édition de la couche DEAL (île entière, « 16/04/2026 »).
        # CHIRURGICAL-FIX-1 (LOT I 3e) — CHAQUE plan de prévention cité porte SON nom et SA date : une
        # parcelle peut relever de plusieurs PPR (AM0838 : PPR mouvement/inondation approuvé le 26/01/2016
        # ET PPR littoral — PPRL — approuvé le 16/03/2017). On les nomme tous, au lieu du seul premier.
        _ppr = a.get("ppr")
        _noms = {"PPRL": "PPR littoral", "PPRN": "PPR naturels", "PPRM": "PPR miniers"}
        _parts = []
        for _p in (_ppr if isinstance(_ppr, list) else []):
            _ap = (_p or {}).get("approbation")
            if _ap and len(str(_ap)) >= 10:
                _a = str(_ap)
                _nom = _noms.get((_p or {}).get("document") or "PPR", (_p or {}).get("document") or "PPR")
                _parts.append(f"{_nom} approuvé le {_a[8:10]}/{_a[5:7]}/{_a[0:4]}")
        mill = a.get("millesime") or ""
        _est_edition_deal = ("édition DEAL" in mill) or ("millésime PPR" in mill)
        if _parts:
            # CHIRURGICAL-FIX-1 (LOT J pt3f) — ce(s) plan(s) COUVRENT la parcelle (leur zonage l'intersecte).
            lib += esc(" · " + " · ".join(dict.fromkeys(_parts)) + " (couvre la parcelle)")
            # … les autres plans de prévention de la commune, qui NE la couvrent PAS, sont cités à part.
            _autres = []
            for _p in (a.get("ppr_commune_autres") or []):
                _ap = str((_p or {}).get("approbation") or "")
                if len(_ap) >= 10:
                    _nom = _noms.get((_p or {}).get("document") or "PPR", (_p or {}).get("document") or "PPR")
                    _autres.append(f"{_nom} approuvé le {_ap[8:10]}/{_ap[5:7]}/{_ap[0:4]}")
            if _autres:
                lib += esc(" · Autres plans dans la commune (ne couvrent pas la parcelle) : "
                           + " · ".join(dict.fromkeys(_autres)) + ".")
        elif mill and not _est_edition_deal and _mill_client(mill) not in lib:
            # la date d'ÉDITION de la couche DEAL (île entière) n'est JAMAIS « la date du PPR » → omise ;
            # les autres millésimes de source restent (jj/mm/aaaa, jamais « ingéré le »).
            lib += esc(f" · {_mill_client(mill)}")
        rows.append(f'<tr data-quoi="aleas_parcelle_liste"><td class="k">{nat}</td>'
                    f'<td>{lib}</td><td class="n">{chip(val)}</td></tr>')
    return '<table class="kv">' + "".join(rows) + "</table>"


def _phrase_site_sol(d: dict, prefixe: str) -> str:
    """CHASSE-DOCS-FIX-1 (E-02) — une entrée sols (SIS/CASIAS) est un dict {nom, statut, distance_m,
    sur_place, …} : on en fait une PHRASE, jamais un `str(dict)` servi au client. Ex. :
    « Ancien site industriel (CASIAS) Sucrerie Casernes, en arrêt, à 44 m »."""
    morceaux = [prefixe]
    if d.get("nom"):
        morceaux.append(str(d["nom"]))
    suffixes = []
    if d.get("statut"):
        suffixes.append(str(d["statut"]).lower())
    if d.get("sur_place"):
        suffixes.append("sur la parcelle")
    elif d.get("distance_m") is not None:
        suffixes.append(f"à {groupe(d['distance_m'])} m")
    phrase = " ".join(morceaux)
    return phrase + (", " + ", ".join(suffixes) if suffixes else "")


def _r_sols(v):
    bits = []
    sis = v.get("sis")
    if isinstance(sis, dict):
        bits.append("SIS : " + _phrase_site_sol(sis, "Secteur d'information sur les sols"))
    elif sis or v.get("sis_classe"):
        bits.append(f"SIS : {sis or v.get('sis_classe')}")
    cas = v.get("casias")
    if isinstance(cas, dict):
        bits.append("CASIAS : " + _phrase_site_sol(cas, "Ancien site industriel (CASIAS)"))
    elif cas or v.get("casias_statut"):
        bits.append(f"CASIAS : {cas or v.get('casias_statut')}")
    return esc(" · ".join(bits))


def _r_viab(v):
    # EXPORTS-FIX-1 A8 / BIS point 11 — la viabilisation est un score (étiqueté « estimé ») : le mot
    # suit l'étiquette → « probable », jamais « confirmée ».
    lib = ((v.get("libelle") or v.get("verdict") or "")
           .replace(" confirmée par les faits", " probable").replace(" confirmée", " probable"))
    ind = v.get("indices") or []
    if ind:
        lib += " — indices : " + " · ".join(str(i) for i in ind[:4])
    return esc(lib)


def _r_proximites(v):
    bits = []
    a = v.get("arret")
    if isinstance(a, dict) and a.get("distance_m") is not None:
        res = f" ({a['reseau']})" if a.get("reseau") else ""
        bits.append(f"Arrêt {a.get('nom', '')}{res} à {groupe(a['distance_m'])} m")
    p = v.get("pole")
    if isinstance(p, dict) and p.get("distance_m") is not None:
        bits.append(f"{p.get('nom', 'Pôle')} à {groupe(p['distance_m'])} m")
    ax = v.get("axe")
    if isinstance(ax, dict) and ax.get("distance_m") is not None:
        bits.append(f"{ax.get('nom', 'Axe')} à {groupe(ax['distance_m'])} m")
    return esc(" · ".join(bits))


def _r_tcsp(v):
    d = v.get("distance_m")
    lib = "Station de transport en site propre"
    if d is not None:
        lib += f" à {groupe(d)} m"
    # EXPORTS-FIX-1 B8 — le seuil L151-36 est 800 m : au-delà, on le DIT (« hors rayon »), jamais
    # « stationnement allégé » ; la distance imprimée est bien celle du test (à vol d'oiseau).
    if v.get("sous_800m"):
        lib += " — stationnement allégé possible (L151-36, < 800 m)"
    elif d is not None:
        lib += " — hors rayon de 800 m (pas d'allègement L151-36)"
    return esc(lib)


def _r_anc(v):
    return esc(v.get("phrase") or v.get("libelle") or "")


def _r_fibre(v):
    # DOC-DOSSIER-063 — plus d'enum technique brut (« aucun_immeuble ») servi au client : on sert le
    # libellé, sinon le `detail` lisible (« aucun immeuble Arcep à moins de 100 m »), jamais `str(etat)`.
    e = v.get("etat")
    # FICHE-20-FIX-1 B9 — la phrase est celle de l'écran (arcep_fibre.fibre_phrase) : même lieu (sur la
    # parcelle / à N m), même nombre d'opérateurs, avec la nuance « pas un raccordement établi ».
    if e == "servi":
        from ..ingestion.arcep_fibre import fibre_phrase
        return esc((v.get("phrase") or fibre_phrase(v))["longue"])
    # EXPORTS-FIX-3 LOT 3 (#7) — l'éligibilité Arcep est relevée sur un IMMEUBLE À PROXIMITÉ (≤ 100 m),
    # pas sur la parcelle elle-même : on ne l'attribue donc pas à la parcelle (« à proximité »).
    return esc({"servi": "Immeuble raccordable à la fibre à proximité (Arcep — immeuble à ≤ 100 m, "
                "pas un raccordement établi sur la parcelle)"}.get(e)
               or v.get("libelle") or v.get("detail")
               or (str(e).replace("_", " ").capitalize() if e else "—"))


def _rayon_ventes(d: dict) -> str:
    """ORACLE-FIX-1 (Lot E1) — libellé du PÉRIMÈTRE RÉELLEMENT servi pour un compte de ventes DVF.
    Le rayon servi (`prix_ancien.radius_m`) vaut 500 / 1 000 / 1 500 m, ou la commune entière quand
    `commune_fallback`. L'ancien libellé affirmait « à moins de 500 m » dans TOUS les cas (ORACLE-1 :
    0 vente réellement ≤ 500 m sur presque tous les témoins) — on dit désormais le vrai rayon, et on
    n'invente aucun chiffre si le rayon est inconnu."""
    if not isinstance(d, dict):
        return "à proximité"
    if d.get("commune_fallback"):
        return "sur la commune"
    r = d.get("radius_m")
    return f"à moins de {groupe(round(r))} m" if r else "à proximité"


def _r_prix_ancien(v):
    lib = fmt_eur_m2(v["median"])
    n = v.get("n")
    typ = v.get("type_bien") or "ancien"
    if n:
        lib += f" — {typ}, {groupe(n)} ventes {_rayon_ventes(v)}"
    return esc(lib)


def _r_vefa_prix(v):
    # EXPORTS-FIX-4 (F8) — le prix de sortie neuf servi (même valeur que les bilans), avec son assise.
    if not isinstance(v, dict) or v.get("prix_m2") is None:
        return esc(v)
    niveau = v.get("niveau") or ""
    perim = ("médiane locale du neuf" if niveau in ("secteur", "commune") else
             "médiane du neuf de l'île (repli, pas de vente neuve locale)" if niveau.startswith("ile") else
             "prix du neuf retenu")
    det = fmt_eur_m2(v["prix_m2"]) + f" — {perim}"
    if v.get("n"):
        det += f", {groupe(v['n'])} ventes"
    det += " ; prix de sortie retenu par les bilans"
    return esc(det)


def _r_terrain_nu(v):
    # DOCS-COHERENCE-1 (recette Vic) — échantillon sous le seuil : la ligne le DIT (« — (N ventes,
    # échantillon insuffisant) ») et aucun chiffre €/m² n'est affiché ; sinon la médiane + ses ventes.
    if isinstance(v, dict) and v.get("insuffisant"):
        return esc(f"— ({groupe(v.get('n') or 0)} ventes, échantillon insuffisant)")
    lib = fmt_eur_m2(v["prix_m2"])
    if v.get("n"):
        lib += f" — terrain nu, {groupe(v['n'])} ventes"
    _ctx = " · ".join(x for x in (v.get("perimetre"), v.get("fenetre")) if x)
    if _ctx:
        lib += f" · {_ctx}"
    return esc(lib)


def _r_n(v):
    return esc(groupe(v["n"])) if isinstance(v, dict) and v.get("n") is not None else esc(v)


def _r_permis_proximite(v):
    # EXPORTS-FIX-1 B7 — le compte de permis « à proximité » dit son rayon ET sa fenêtre (définition
    # client 500 m · 24 mois, arbitrage Q7 du 05/09), jamais un « 15 » nu.
    # OUTIL-PERMIS-FIX-6 (Point 3) — on RESTITUE le total de LOGEMENTS déclarés (plus seulement le compte)
    # ET on DIT les permis sans nombre de logements. Le zéro n'est plus masqué (0 permis, 0 logement) :
    # « aucun permis » se distingue d'une donnée indisponible.
    # OUTIL-PERMIS-FIX-7 puis FIX-8 (LOT 4) — les permis ANNULÉS sont SORTIS du compte (n) et DITS À
    # PART. Libellé revu (contre-audit ASTRA-4, Petite-Île) : « N permis retenus · M autres permis
    # annulés, exclus » — plus « dont M annulés, non comptés » (qui invitait à soustraire deux fois).
    if not isinstance(v, dict) or v.get("n") is None:
        return _r_n(v)
    n, r, fen = v.get("n"), v.get("rayon_m"), v.get("fenetre_mois")
    lg, sans, annules = v.get("logements"), v.get("sans_logements"), v.get("annules")
    suff = f" (< {groupe(r)} m, {fen} mois)" if r and fen else ""
    # « retenus » n'apparaît que lorsqu'il y a des annulés à exclure (sinon « N permis » suffit).
    retenu = (" retenu" + ("s" if (n or 0) >= 2 else "")) if annules else ""
    txt = f"{groupe(n)} permis{retenu}{suff}"
    if lg is not None:
        mot = "logement" if lg < 2 else "logements"
        if sans:
            txt += (f", {groupe(lg)} {mot} déclaré{'s' if lg >= 2 else ''} "
                    f"({groupe(sans)} permis sans nombre de logements)")
        else:
            txt += f", {groupe(lg)} {mot}"
    if annules:
        txt += (f" · {groupe(annules)} autre{'s' if annules >= 2 else ''} permis "
                f"annulé{'s' if annules >= 2 else ''}, exclu{'s' if annules >= 2 else ''}")
    return esc(txt)


def _r_dvf_liste(v, val: Valeur, zone=None):
    from ..dvf_mediane import SEUIL_N     # EXPORTS-FIX-1 B6 — LE seuil d'échantillon déjà en place (5)
    agricole = str(zone or "").upper() in ("A", "N")
    rows = []
    for r in v[:6]:
        n = r.get("n_ventes")
        # EXPORTS-FIX-1 B6 — MÊME seuil pour tous les types (terrain, maison, appartement…) : sous 5
        # ventes, pas de médiane servie (l'appartement à 2 ventes est omis, comme le terrain nu l'était).
        if n is not None and n < SEUIL_N:
            continue
        typ = str(r.get("type_bien") or "")
        # RETOUCHES-1 point 4 — « autre » est le fourre-tout DVF (dépendances, locaux, biens mixtes) :
        # une médiane en PRIX TOTAL (pas de €/m², `mediane_prix_m2` absente), sans surface comparable
        # aux lignes maison/appartement/terrain. La fiche ne l'affiche jamais (marche.tsx ne rend que
        # terrain/maison/appartement) ; on le retire du Dossier pour la même raison — cohérence fiche == Dossier.
        if typ.lower() == "autre":
            continue
        # DOCS-COHERENCE-1 (recette Vic) — le TERRAIN a sa ligne dédiée « Terrain » (prix + seuil
        # d'échantillon) : on ne le répète pas ici (plus de double ligne terrain au §8).
        if typ.lower() == "terrain":
            continue
        tb = esc(typ.capitalize())
        px = fmt_eur_m2(r["mediane_prix_m2"]) if r.get("mediane_prix_m2") else \
            (fmt_eur(r["mediane_valeur"]) if r.get("mediane_valeur") else "")
        # EXPORTS-FIX-1 B6 — chaque prix dit son PÉRIMÈTRE (secteur cadastral) ET sa fenêtre.
        det = f"{px} — {groupe(n)} ventes" if n else px
        det += " · secteur cadastral" + (f", {r['fenetre']}" if r.get("fenetre") else "")
        # EXPORTS-FIX-1 C8 — en zone A/N, la médiane « Terrain » est un prix de terrain À BÂTIR :
        # on le DIT, elle ne vaut pas pour une parcelle agricole ou naturelle.
        if agricole and typ.lower() == "terrain":
            det += " — terrain à bâtir, ne vaut pas pour une parcelle agricole ou naturelle"
        rows.append(f'<tr data-quoi="dvf_parcelle_liste"><td class="k">{tb}</td>'
                    f'<td>{esc(det)}</td><td class="n">{chip(val)}</td></tr>')
    return ('<table class="kv">' + "".join(rows) + "</table>") if rows else ""


def _r_radar(v):
    n = len(v) if isinstance(v, list) else 0
    return f"{n} annonce{'s' if n > 1 else ''} active{'s' if n > 1 else ''} repérée{'s' if n > 1 else ''}" if n else ""


def _r_voisinage(v):
    bits = []
    if v.get("ventes_dvf") is not None:
        bits.append(f"{groupe(v['ventes_dvf'])} vente{'s' if v['ventes_dvf'] > 1 else ''} DVF")
    # EXPORTS-FIX-1 B6 — la médiane « à 100 m » mélange TOUS les types (terrain, maison, appart) sur
    # un très petit échantillon (« 15 000 € ») : trompeuse. On la retire (une médiane par type vit
    # déjà au §8, avec sa fenêtre) ; la ligne à 100 m ne garde que le compte de ventes et de permis.
    if v.get("permis") is not None:
        bits.append(f"{groupe(v['permis'])} permis")
    r, fen = v.get("rayon_m"), v.get("fenetre_mois")
    suff = f" (< {r} m, {fen} mois)" if r and fen else ""
    return esc(" · ".join(bits) + suff)


def _r_iris(v, val: Valeur):
    # COHERENCE-FIX-1 (lot D) — ménages absents → la mention SAUTE (jamais « 0 ménages »).
    t = tuiles([(groupe(v["habitants"]),
                 "habitants" + (f", {groupe(v['menages'])} ménages" if v.get("menages") is not None else "")),
                (fmt_pct(v["part_60_plus_pct"]), "de 60 ans et plus")
                if v.get("part_60_plus_pct") is not None else (fmt_pct(v["part_65_plus_pct"]), "de 65 ans et plus") if v.get("part_65_plus_pct") is not None else ("", ""),
                (fmt_pct(v["part_locataires_pct"]), "de locataires")
                if v.get("part_locataires_pct") is not None else ("", "")])
    lignes = ""
    if v.get("logements") is not None:
        det = f"{groupe(v['logements'])} logements"
        if v.get("vacance_pct") is not None:
            det += f", {fmt_pct(v['vacance_pct'])} de vacance"
        lignes = (f'<table class="kv"><tr data-quoi="iris_quartier">'
                  f'<td class="k">Parc de logements du quartier</td><td>{esc(det)}</td>'
                  f'<td class="n">{chip(val)}</td></tr></table>')
    return f'<div data-quoi="iris_quartier">{t}</div>' + lignes


#: EXPORTS-FIX-1 D4/E7 — libellé client de la famille d'équipement (« Bus » → « Arrêt de bus »).
_CAT_EQUIP = {"Bus": "Arrêt de bus"}


def _r_equipements(v):
    # EXPORTS-FIX-1 D4 — MÊMES données que la fiche (Étude de zone) : le plus proche de chaque famille
    # avec son NOM et sa distance, jamais un compte « 1 école, 1 commerce » identique d'une parcelle à
    # l'autre (P1 et P2 avaient le même « 1 … » alors que les équipements diffèrent).
    bits = []
    for it in (v or []):
        if not isinstance(it, dict):
            continue
        cat = _CAT_EQUIP.get(it.get("cat") or "", it.get("cat") or "")
        nom = it.get("nom")
        d = it.get("distance_m")
        # CHASSE-DOCS-FIX-1 (E-11) — distance 0 = équipement non géocodé (une distance nulle n'existe
        # pas) : on le DIT, jamais « (0 m) ».
        dist_txt = f" ({groupe(d)} m)" if d else (" (distance non géocodée)" if d == 0 else "")
        # EXPORTS-FIX-4 (E15) — une personne physique n'est JAMAIS nommée : catégorie et distance seules.
        from ..faits_parcelle import est_personne_physique
        if est_personne_physique(nom):
            nom = None
        s = cat + (f" : {nom}" if nom else "") + dist_txt
        if s:
            bits.append(s)
    return esc(" · ".join(bits))


def _r_potentiel(v):
    # ZONE-1 — sous une CAUSE (zone non constructible…), le libellé brut de sous-densité ne
    # s'imprime JAMAIS (faux constructible) : le bandeau verdict_potentiel dit déjà la cause.
    if v.get("cause"):
        return ""
    niv = v.get("libelle") or v.get("niveau") or ""
    return esc(niv)


def _r_capacite(v):
    # A-05-1 → IMPLANTATION-3 → LOGEMENTS-SOURCE-UNIQUE — la donnée ne porte plus de nombre : le
    # renvoi « voir l'Étude de faisabilité » (l'extracteur renvoie {renvoi, texte}, plus jamais
    # {min, max}). Le Dossier passe par le cas spécial (plus bas) ; ce rendeur, s'il est appelé,
    # imprime le même renvoi — aucun chemin ne peut réimprimer la fourchette de l'ancien calcul.
    txt = (v.get("renvoi") or v.get("texte")) if isinstance(v, dict) else str(v or "")
    return esc(txt) if txt else ""


def _r_dpe(v):
    et, an = v.get("etiquette"), v.get("annee")
    return esc(f"DPE {et}" + (f" ({an})" if an else "")) if et else esc(v.get("libelle") or "")


def _r_rnb(v):
    n = len(v) if isinstance(v, list) else 0
    return f"{n} identifiant{'s' if n > 1 else ''} RNB" if n else ""


def _r_tfpb(v):
    # RETOUCHES-1 point 2 — MÊME ligne que la fiche et le Copilote : « part communale X % · hors part
    # départementale, TEOM et taxes spéciales ». Producteur unique (fiscalite_libelle). On n'énumère
    # plus « EPCI 0,00 % · TEOM 16,00 % » (le lecteur croyait lire la taxe entière). L'intitulé de la
    # ligne devient « Taxe foncière (bâti) » (sections_restantes.yaml).
    from ..fiscalite_libelle import lignes_taxe_fonciere
    lignes = lignes_taxe_fonciere(v)
    return esc(lignes[0]["detail"]) if lignes else ""


def _r_taxe(v):
    taux = v.get("taux_communal_pct")
    if taux is None:
        return ""
    lib = f"Taux communal {fmt_pct(taux)}"
    if v.get("taux_communal_millesime"):
        lib += f" — {v['taux_communal_millesime']}"
    lib += (". Se calcule sur la surface TAXABLE du projet (surfaces closes et couvertes de plus de "
            "1,80 m de hauteur, distincte de la surface de plancher) — "
            # DOCS-FIX-1 (P2, arbitrage Vic) — « Financier » → « Bilan » côté client.
            # EXPORTS-FIX-3 LOT 3f — assiette = surface taxable, pas « surface de plancher créée ».
            "montant chiffré dans le document Bilan.")   # EXPORTS-FIX-1 A8
    return esc(lib)


def _r_territoire(v, val: Valeur):
    rows = []

    def _row(cle, lib):
        # EXPORTS-FIX-1 A7 — les dates de ces libellés (ORT « signée le … ») s'impriment JJ/MM/AAAA.
        rows.append(f'<tr data-quoi="perimetres_dispositifs_liste"><td class="k">{esc(cle)}</td>'
                    f'<td>{esc(_fr_dates(lib))}</td><td class="n">{chip(val)}</td></tr>')

    def _cle_dom(dom: dict, i: int) -> str:
        # EXPORTS-FIX-1 A9 — chaque dispositif de commune est NOMMÉ (jamais « Dispositif de commune »).
        lib = (dom.get("libelle") or "").lower()
        if i == 0:
            return "Zonage du logement"
        if "tva" in lib:
            return "TVA outre-mer"
        if "revitalisation" in lib or "ort" in lib:
            return "Opération de revitalisation (ORT)"
        if "action cœur de ville" in lib or "acv" in lib:
            return "Action Cœur de Ville (ACV)"
        if "petites villes" in lib:
            return "Petites Villes de Demain (PVD)"
        return "Dispositif de commune"
    # KELFONCIER-FIX-1 (Lot F) — le Dossier miroir rend TOUS les dispositifs de commune (zonage A/B/C,
    # TVA DOM, et Petites Villes de Demain/ACV/ORT), plus seulement le premier.
    for i, dom in enumerate(v.get("dispositifs_dom") or []):
        if dom.get("libelle"):
            _row(_cle_dom(dom, i), dom["libelle"])
    if (v.get("zfang") or {}).get("libelle"):
        _row("ZFANG", v["zfang"]["libelle"])
    # DOCS-DA-1 (arbitrage Vic, inventaire) — FRR (ex-ZRR) RETIRÉE du Dossier : à La Réunion elle
    # n'ouvre que des mesures NON fiscales (FAQ FRR DGCL) — non applicable fiscalement, elle brouille
    # le §Dispositifs. (`_frr_libelle` reste pour l'écran/usages éventuels.)
    for per in _perimetres_hors_piscine(v):   # EXPORTS-FIX-1 B2 — la piscine sort du §7 (elle est au §2)
        if per.get("libelle"):
            # EXPORTS-FIX-1 A9 — la bande QPV est nommée, jamais « Périmètre » nu.
            lib = (per.get("libelle") or "").lower()
            cle = per.get("cle") or per.get("type")
            if not cle:
                if "quartier prioritaire" in lib or "qpv" in lib:
                    cle = "Quartier prioritaire (QPV)"
                elif "npnru" in lib or "renouvellement urbain" in lib:
                    cle = "Renouvellement urbain (NPNRU)"
                else:
                    cle = "Périmètre"
            _row(cle, per["libelle"])
    return '<table class="kv">' + "".join(rows) + "</table>" if rows else ""


def _r_rang(v):
    if v.get("total"):
        return esc(f"{groupe(v['rang'])} sur {groupe(v['total'])}")
    return esc(groupe(v["rang"]))


def _r_filiation(v):
    # RETOUCHES-1 point 5 — on rend la filiation ELLE-MÊME (parcelles mères « Issue de » / filles
    # « A donné », avec date et nature), comme la fiche (FiliationBlock, FICHE-FIX-4), au lieu de
    # l'annonce vide « Filiation cadastrale disponible ». `v` = passe-plat de dfi.filiation_parcelle().
    if isinstance(v, list):   # compat d'un ancien format (liste d'événements)
        return esc(f"{len(v)} événement{'s' if len(v) > 1 else ''} cadastral(aux) (DFI)")
    if not isinstance(v, dict):
        return ""

    def _un(r):
        det = r.get("code_amont") or r.get("nature")
        qual = ", ".join(x for x in (det, r.get("date")) if x)
        return (r.get("idu") or "") + (f" ({qual})" if qual else "")

    bits = []
    if v.get("meres"):
        bits.append("Issue de " + " · ".join(_un(m) for m in v["meres"][:6]))
    if v.get("filles"):
        bits.append("A donné " + " · ".join(_un(x) for x in v["filles"][:6]))
    # aucune mère ni fille exploitable → "" : la ligne bascule en « Non disponible ici » (absence déclarée).
    return esc(_fr_dates(" — ".join(bits)))


def _r_artif_ocsge(v):
    # DOCS-COHERENCE-1 (B2) — « artificialisé » au sens OCS GE = bâti, cours ET jardins (donnée
    # d'îlot) : on le DIT avec la valeur pour qu'un « 100 % » ne se lise pas « 100 % bâti/scellé ».
    # FICHE-20-FIX-1 C13 — la maille ET le millésime : « îlot, 2022 » (à côté de « parcelle, 2025 »).
    pct, mill = (v.get("pct"), v.get("millesime")) if isinstance(v, dict) else (v, None)
    return esc(f"{fmt_pct(pct)} — OCS GE, îlot{', ' + str(mill) if mill else ''} (bâti, cours et jardins compris)")


def _r_cosia_pct(v):
    """FICHE-20-FIX-1 C13 — part imperméabilisée CoSIA : « parcelle, 2025 » (mesure à 20 cm)."""
    pct, mill = (v.get("pct"), v.get("millesime")) if isinstance(v, dict) else (v, None)
    return esc(f"{fmt_pct(pct)} — CoSIA, parcelle{', ' + str(mill) if mill else ''} (mesure à 20 cm)")


#: id → rendeur. `bloc` = fragment pleine largeur (tableau propre) ; sinon cellule valeur.
# ══ DOCS-DA-1 — rendeurs des faits de l'inventaire (lus au même robinet que la fiche) ═════════════
def _da_date(s):
    try:
        a, m, j = str(s)[:10].split("-")
        return f"{j}/{m}/{a}"
    except Exception:  # noqa: BLE001
        return esc(s)


def _da_eurm2(x):
    try:
        return f"{groupe(round(float(x)))} €/m²"
    except (TypeError, ValueError):
        return esc(x)


def _r_acquereurs_pro(v):
    acq = (v or {}).get("acquereurs") or []
    if not acq:
        return ""
    items = " · ".join(f"{esc(a.get('denomination') or '')} ({_da_date(a.get('date'))})" for a in acq[:6])
    r, mois = (v or {}).get("rayon_m"), (v or {}).get("mois")
    return items + (f" — à moins de {int(r)} m, {int(mois)} mois" if r and mois else "")


def _r_permis_section(v):
    n = v.get("count")
    if not n:
        return ""
    d = f", dernier {_da_date(v.get('dernier'))}" if v.get("dernier") else ""
    return esc(f"{groupe(n)} permis sur la section cadastrale (36 mois{d})")


def _r_dvf_fourchette(v):
    def g(k):
        return groupe(round(v[k])) if v.get(k) is not None else "—"
    return esc(f"Q1 {g('q1')} · médiane {g('median')} · Q3 {g('q3')} €/m² "
               f"(min {g('min')} · max {g('max')})")


def _r_dvf_tendance(v):
    t, p = (v or {}).get("tendance"), (v or {}).get("pct")
    lib = {"baisse": "Baisse", "hausse": "Hausse", "stable": "Stable"}.get(str(t), str(t))
    if p is not None:
        signe = "−" if p < 0 else ("+" if p > 0 else "")
        return esc(f"{lib} ({signe}{abs(int(p))} %)")
    return esc(lib)


def _r_oll(v):
    loyer, zone = v.get("loyer_median_eur_m2"), v.get("zone")
    s = str(loyer).replace(".", ",") if loyer is not None else "—"
    return esc(f"{s} €/m²" + (f" — zone {zone}" if zone is not None else ""))


def _r_filosofi(v):
    try:
        niv = groupe(int(str(v.get("nivvie_moyen_eur")).replace(" ", "")))
    except Exception:  # noqa: BLE001
        niv = esc(v.get("nivvie_moyen_eur"))
    bits = [f"Niveau de vie moyen {niv} €"]   # FICHE-20-FIX-1 B11 — moyenne dite
    if v.get("taux_pauvrete_pct") is not None:
        bits.append(f"{int(v['taux_pauvrete_pct'])} % sous le seuil de pauvreté")
    if v.get("part_proprietaires_pct") is not None:
        bits.append(f"{int(v['part_proprietaires_pct'])} % propriétaires")
    return esc(" · ".join(bits) + " (carreau 200 m)")


def _r_gestionnaires(v):
    parts = []
    eau = (v.get("eau") or {}).get("operateur")
    ass = (v.get("assainissement") or {}).get("operateur")
    elec = (v.get("electricite") or {}).get("gestionnaire")
    spanc = v.get("spanc")
    if eau:
        parts.append(f"Eau : {esc(eau)}")
    if ass:
        parts.append(f"Assainissement : {esc(ass)}")
    if elec:
        parts.append(f"Électricité : {esc(elec)}")
    if spanc:
        parts.append(f"SPANC : {esc(spanc)}")
    return " · ".join(parts)


def _r_bus_contact(v):
    nom = (str(v.get("nom") or "").split("—")[0]).strip() or "ligne"
    res = f" ({esc(v.get('reseau'))})" if v.get("reseau") else ""
    d = f" — à {int(v['distance_m'])} m" if v.get("distance_m") is not None else ""
    return esc(f"Ligne {nom}") + res + " au contact" + d


def _r_solaire(v):
    # DOCS-DA-1 (V10) — « 1 548 kWh/kWc — très favorable » (même lecture que la fiche). Accepte aussi
    # une valeur nue (repli) → « N kWh/kWc ».
    if isinstance(v, dict):
        kwh, qual = v.get("kwh"), v.get("qualite")
    else:
        kwh, qual = v, None
    if kwh is None:
        return ""
    return esc(f"{groupe(round(float(kwh)))} kWh/kWc" + (f" — {qual}" if qual else ""))


def _r_saturation(v):
    bits = []
    if v.get("consomme") is not None:
        bits.append(f"{int(v['consomme'])} % consommé")
    if v.get("residuel") is not None:
        bits.append(f"{int(v['residuel'])} % résiduel")
    return esc(" · ".join(bits))


def _r_catnat(v):
    total = v.get("total")
    perils = []
    for a in v.get("arretes") or []:
        p = a.get("peril")
        if p and p not in perils:
            perils.append(p)
    tail = (" — " + ", ".join(perils[:4]) + ("…" if len(perils) > 4 else "")) if perils else ""
    return esc(f"{groupe(total)} arrêtés CatNat (commune){tail}")


def _r_comparables(v, val=None):
    rows = ""
    for c in (v or [])[:8]:
        surf = c.get("surface_m2")
        rows += (f'<tr><td>{esc(c.get("date"))}</td><td>{esc(c.get("type"))}</td>'
                 f'<td class="num">{esc(surf)} m²</td>'
                 f'<td class="num">{_da_eurm2(c.get("prix_m2"))}</td>'
                 f'<td class="num">{esc(c.get("distance_m"))} m</td></tr>')
    if not rows:
        return ""
    # CHIRURGICAL-FIX-1 (LOT J pt3e) — ce tableau est classé par RESSEMBLANCE (le poids d'Estimer), pas par
    # distance (une vente à 321 m plus ressemblante passe devant une à 297 m) : on le NOMME ainsi. Et comme
    # Estimer, on dit qu'il n'est PAS l'échantillon du prix médian (calculé, lui, sur tout le secteur).
    note = ('<p class="note">Ces 8 ventes sont les plus ressemblantes (classées par ressemblance, pas par '
            'distance) ; le prix médian indiqué plus haut est calculé sur tout le secteur, pas sur ce seul '
            'tableau.</p>')
    return ('<div data-quoi="comparables_proches" class="keep"><h3>Les 8 comparables les plus ressemblants '
            '(comme Estimer)</h3><table class="kv">'
            '<tr><th>Vente</th><th>Type</th><th class="num">Surface</th>'
            '<th class="num">Prix</th><th class="num">Distance</th></tr>' + rows + '</table>' + note + '</div>')


def _r_gabarit_plan_3d(brute, val=None):
    """La vue 3D du gabarit — à côté du schéma 2D (§Potentiel). `brute` = SVG déjà sûr (serveur)."""
    if isinstance(brute, dict) and brute.get("raison"):
        # EXPORTS-DA-FIX-1 (décision 7) — la vue manque : on dit pourquoi, à sa place.
        return (f'<p class="note" data-quoi="gabarit_plan_3d">Vue 3D du gabarit : non dessinée — '
                f'{esc(brute["raison"])}.</p>')
    svg = brute if isinstance(brute, str) else ""
    return (f'<div class="gabarit-plan" data-quoi="gabarit_plan_3d" '
            f'style="margin:6px 0;text-align:center">{svg}</div>')


_RENDEURS: dict[str, Any] = {
    "part_artificialisee_pct": _r_artif_ocsge, "part_impermeabilisee_cosia_pct": _r_cosia_pct,
    # DOCS-DA-1 — les faits de l'inventaire
    "acquereurs_pro_voisins": _r_acquereurs_pro, "permis_section_36m": _r_permis_section,
    "dvf_fourchette": _r_dvf_fourchette, "dvf_tendance": _r_dvf_tendance,
    "loyer_oll_eur_m2": _r_oll, "filosofi_200m": _r_filosofi,
    "gestionnaires_reseaux": _r_gestionnaires, "ligne_bus_contact": _r_bus_contact,
    "densite_saturation": _r_saturation, "catnat_arretes": _r_catnat,
    "prod_spec_kwh_kwc": _r_solaire,
    "prix_achat_historique_eur": _r_prix_achat, "coproprietes_liste": _r_copros,
    "proprietaire_timeline_liste": _r_timeline, "historique_permis_liste": _r_permis_liste,
    "er_emplacement_reserve": _r_er_ebc, "ebc_classe": _r_er_ebc, "dpu_perimetre": _r_dpu,
    "peb_zone": _r_peb, "dispositifs_parcelle": _r_sup, "statut_plu": _r_statut_plu,
    "viabilisation_verdict": _r_viab, "distance_arret_m": _r_proximites,
    "tcsp_stationnement_allege": _r_tcsp, "part_logements_egout_pct": _r_anc,
    "fibre_parcelle": _r_fibre, "prix_sortie_bati_eur_m2": _r_prix_ancien,
    "prix_neuf_vefa_acte_eur_m2": _r_vefa_prix,   # EXPORTS-FIX-1 C5
    "prix_terrain_secteur_eur_m2": _r_terrain_nu, "ventes_retenues_n": _r_n,
    "ventes_ecartees_n": _r_n, "n_permis_proximite": _r_permis_proximite, "radar_annonces_liste": _r_radar,
    "ventes_100m_n": _r_voisinage, "voisinage_100m_liste": _r_voisinage,
    "equipements_proximite_liste": _r_equipements, "potentiel_verdict": _r_potentiel,
    "capacite_logements": _r_capacite,   # A-05-1 — fourchette de logements, jamais le drapeau
    "dpe_connu": _r_dpe, "rnb_batiments_liste": _r_rnb, "tfpb_taux_pct": _r_tfpb,
    "taxe_amenagement_estimee_eur": _r_taxe, "rang_tier": _r_rang,
    "filiation_parcelle": _r_filiation,
    # EXPORTS-FIX-1 A4/A6/A7/A8/B3
    "scot_parcelle": _r_scot, "usage_sol_dominant": _r_usage_sol,
    "gabarit_motif_blocage": _r_gabarit_motif,
    # EXPORTS-FIX-1-BIS point 6 — n_vigilances est rendu spécialement (nombre d'aléas imprimés),
    # plus de rendeur « couches … cascade ».
}
def _r_gabarit_plan(brute, val=None):
    """Le plan 2D du gabarit (SVG) — fragment pleine largeur, figure de la ligne « zone
    d'implantation ». `brute` est le SVG déjà sûr (généré serveur, mêmes couleurs que l'écran)."""
    svg = brute if isinstance(brute, str) else ""
    return (f'<div class="gabarit-plan" data-quoi="gabarit_plan_2d" '
            f'style="margin:6px 0;text-align:center">{svg}</div>')


_RENDEURS_BLOC: dict[str, Any] = {
    "aleas_parcelle_liste": _r_aleas, "dvf_parcelle_liste": _r_dvf_liste,
    "iris_quartier": _r_iris, "perimetres_dispositifs_liste": _r_territoire,
    "gabarit_plan_2d": _r_gabarit_plan,
    # DOCS-DA-1 — table des 8 comparables (comme Estimer) + vue 3D du gabarit (à côté du 2D).
    "comparables_proches": _r_comparables, "gabarit_plan_3d": _r_gabarit_plan_3d,
}
#: EXPORTS-FIX-1 A8 — intitulés de groupe internes, masqués au rendu (lignes conservées).
_GROUPES_MASQUES = {"Bilan indicatif"}

#: le règlement PLU (extraits) garde son rendu de bloc historique (blocs/zonage._regles) — réutilisé.
#: `simulation` : lignes remplacées par l'encart de renvoi (lot 2) — dit dans le rendu.
_IGNORES_SIMULATION = True


def _valeur_html(cid: str, l, brute, val: Valeur) -> str:
    r = _RENDEURS.get(cid)
    if r is not None:
        return r(brute)
    return _fmt_scalaire((l.comment or {}).get("format"), brute)


# ── le rendu ─────────────────────────────────────────────────────────────────────────────────

def _pied_noms(vals: list[Valeur]) -> str:
    """Le pied de section : les NOMS des sources lues — aucun millésime, aucune date
    (doctrine PAGE-SOURCES-1 du 18/09)."""
    noms = [nom for nom, _mill in sources_lues(vals)]
    return note("Sources : " + " · ".join(noms)) if noms else ""


#: EXPORTS-FIX-1 B9 — l'étiquette de nature d'un fait, corrigée au rendu (présentation, jamais la
#: valeur du registre) : un même fait porte la MÊME étiquette partout.
#:  · sol libre = une soustraction (parcelle − bâti − …) → dérivé (et non sourcé) ;
#:  · viabilisation = un faisceau d'indices (un score) → jamais sourcé → estimé ;
#:  · taxe d'aménagement (taux) = lue au barème public DELTA → sourcé (la ligne n'existe que si lu).
_IDS_DERIVE = {"surface_libre_sol_m2"}
_IDS_ESTIME = {"viabilisation_verdict"}
_IDS_SOURCE = {"taxe_amenagement_estimee_eur"}


def _chip_fixe(nat: str) -> str:
    from .nature import CLASSE, LIBELLE
    return f'<span class="chip {CLASSE[nat]}">{LIBELLE[nat]}</span>'


def _chip_de(quoi: str, v: Valeur) -> str:
    if quoi in _IDS_DERIVE:
        return chip(v, derive=True)
    if quoi in _IDS_ESTIME:
        return _chip_fixe("estime")
    if quoi in _IDS_SOURCE:
        return _chip_fixe("source")
    # EXPORTS-FIX-1 B9 — « emprise non réglementé » : MÊME étiquette qu'au §4 (blocs/zonage._chip_regle
    # rend « estimé » pour une absence de règle non référencée). Un plafond chiffré reste sourcé.
    if quoi == "gabarit_emprise_plafond_m2" and str(v.valeur).strip().lower().startswith("non"):
        return _chip_fixe("estime")
    return chip(v)


def libelle_marge_surelevation(pt: dict | None) -> str:
    """CHIRURGICAL-FIX-1 (LOT H pt6) — libellé de la marge de surélévation NOMMÉ d'après la contrainte
    qui mord (`hauteur_contrainte`, la MÊME source que la fiche et le bloc Potentiel), jamais « au
    faîtage » en dur. AD0887 : 3,9 m à l'égout (et 6,3 m au faîtage) — plus d'inversion. Source unique."""
    pt = pt or {}
    ct = pt.get("hauteur_contrainte")
    base = str(pt.get("hauteur_base") or "")
    ref = ("à l'égout" if ct == "égout"
           else "au faîtage" if (ct == "faîtage" or base.startswith("faîtage")) else None)
    return f"Marge de surélévation {ref}" if ref else "Marge de surélévation sous la règle de hauteur"


def _ligne_tr(cid: str, cle: str, valeur_html: str, chip_html: str) -> str:
    return (f'<tr data-quoi="{esc(cid)}"><td class="k">{esc(cle)}</td><td>{valeur_html}</td>'
            f'<td class="n">{chip_html}</td></tr>')


#: valeur COURTE d'une tuile pour les ids structurés de l'en-tête (jamais un dict imprimé).
_TUILE_FMT = {
    "tfpb_taux_pct": lambda v: fmt_pct(v["tfpb_commune_pct"], 2) if isinstance(v, dict) else fmt_pct(v, 2),
    "rang_tier": lambda v: f"{groupe(v['rang'])} / {groupe(v['total'])}" if v.get("total") else groupe(v["rang"]),
}


def _entete_tuiles(sec: dict, valeurs: dict[str, Valeur]) -> str:
    items, quois = [], []
    for s, l in sec["lignes"]:
        v = valeurs.get(l.quoi)
        if v is None:
            continue
        f = _TUILE_FMT.get(l.quoi)
        if f is not None:
            try:
                court = f(v.valeur)
            except (KeyError, TypeError, ValueError):
                continue
        elif isinstance(v.valeur, (dict, list)):
            continue                                # pas de forme courte : la tuile n'invente pas
        else:
            court = _fmt_scalaire((l.comment or {}).get("format"), v.valeur)
        items.append((court, (l.comment or {}).get("libelle") or l.quoi))
        quois.append(l.quoi)
    if not items:
        return ""
    cells = "".join(f'<div class="tile" data-quoi="{esc(q)}"><div class="v">{v}</div>'
                    f'<div class="l">{esc(lb)}</div></div>' for q, (v, lb) in zip(quois, items))
    return f'<div class="tiles">{cells}</div>'


def _v(valeurs, cid):
    x = valeurs.get(cid)
    return x.valeur if x else None


def _verdict_factuel(sec_id: str, valeurs: dict[str, Valeur]) -> tuple[str, str, str] | None:
    """EXPORTS-REBRANCHEMENT-2 lot 1 — le verdict-phrase FACTUEL des sections « gris » (le maquette
    v4 en veut un en tête de CHAQUE section). Assemblé DÉTERMINISTIQUEMENT de valeurs servies —
    jamais une prose inventée : chaque nombre est ancré au registre (crible de provenance). Rend
    (texte, ton, chiffre_id_tampon) ou None si rien de servi (pas de bandeau vide)."""
    if sec_id == "identite":
        pm = _v(valeurs, "type_proprietaire")
        tl = _v(valeurs, "proprietaire_timeline_liste")
        if not pm:
            return None
        bout = ""
        # CORRECTION-1 — « propriétaire depuis au moins N » = début de la série CONTINUE du titulaire
        # ACTUEL (pas le 1er millésime de la frise, qui pouvait être un autre titulaire), et JAMAIS pour
        # un titulaire non propriétaire (« Propriétaire non identifié (Emphytéote : X) »).
        non_proprio = str(pm).startswith("Propriétaire non identifié")
        segs = _segments_timeline(tl) if isinstance(tl, list) and tl else []
        if segs and not non_proprio:
            # EXPORTS-FIX-1 A8 — « au fichier 2019–2025 » (interne) → « propriétaire depuis au moins … ».
            bout = f" — propriétaire depuis au moins {segs[-1][1]}"
        return (esc(str(pm).split(" (SIREN")[0]) + esc(bout) + ".", "neutral", "type_proprietaire")
    if sec_id == "terrain":
        p = _v(valeurs, "pente_deg")
        libre = _v(valeurs, "surface_libre_sol_m2")
        bits = []
        if p is not None:
            bits.append(f"pente {pente_courte(float(p))}")
        if libre is not None:
            bits.append(f"{fmt_m2(libre)} de sol libre")
        return (esc(" · ".join(bits).capitalize()) + ".", "neutral", "pente_deg") if bits else None
    if sec_id == "bati":
        n = _v(valeurs, "n_batiments")
        emp = _v(valeurs, "emprise_batie_m2")
        if not n:
            # EXPORTS-FIX-3 LOT 3 (#4) — une détection aérienne (CoSIA) hors BD TOPO n'est PAS « non
            # bâtie » : même formule que l'Analyse/le Comparatif → « bâti détecté, à vérifier » (fin de
            # la contradiction « parcelle non bâtie » à côté de « 323 m² CoSIA » sur BI0351).
            cosia = _v(valeurs, "cosia_detecte_m2")
            if isinstance(cosia, (int, float)) and cosia > 0:
                return (f"Bâti détecté, à vérifier — {fmt_m2(cosia)} repérés par détection aérienne "
                        "(CoSIA) hors empreinte BD TOPO, à confirmer sur place.", "neutral", "n_batiments")
            return ("Parcelle non bâtie (aucun bâtiment cartographié).", "neutral", "n_batiments")
        t = f"{groupe(n)} bâtiment{'s' if n > 1 else ''}"
        if emp is not None:
            t += f", {fmt_m2(emp)} au sol"
        return (esc(t) + ".", "neutral", "n_batiments")
    if sec_id == "fiscalite":
        tf = _v(valeurs, "perimetres_dispositifs_liste")
        if isinstance(tf, dict):
            _doms = tf.get("dispositifs_dom") or [{}]
            dom = _doms[0]
            z = dom.get("libelle") or ""
            # KELFONCIER-FIX-1 (Lot F) — le résumé compte AUSSI les dispositifs de commune au-delà du
            # zonage (TVA DOM, Petites Villes de Demain/ACV/ORT), plus seulement zfang/frr/périmètres.
            # EXPORTS-FIX-1 B2 — la piscine n'est pas un dispositif : hors du compte des dispositifs.
            # FICHE-20-FIX-1 A1 — FRR compté SEULEMENT si la commune y est classée (Le Port : « hors »).
            n_disp = sum(1 for k in ("zfang", "frr") if (tf.get(k) or {}).get("libelle")
                         and (tf.get(k) or {}).get("classement") != "hors") \
                + len(_perimetres_hors_piscine(tf)) + max(0, len(_doms) - 1)
            t = esc(z) if z else "Régime fiscal de droit commun"
            if n_disp:
                t += f" · {n_disp} dispositif{'s' if n_disp > 1 else ''} territ{'oriaux' if n_disp > 1 else 'orial'}"
            return (t + ".", "neutral", "perimetres_dispositifs_liste")
        return None
    if sec_id == "marche":
        pa = _v(valeurs, "prix_sortie_bati_eur_m2")
        if isinstance(pa, dict) and pa.get("median") is not None:
            t = f"Prix ancien médian {fmt_eur_m2(pa['median'])}"
            # NU-G-005 — le TYPE du prix (maison / appartement / mixte) voyage avec le chiffre, comme
            # la phrase de la fiche (`phrase_prix_ancien`), plus jamais un médian « mixte » muet en tête.
            if pa.get("type_prix"):
                t += f" — {pa['type_prix']}"
            if pa.get("n"):
                # DOCS-1 (décision Vic) — le prix EN TITRE porte sa définition en UNE LIGNE :
                # type de bien, nombre de ventes, rayon ET période (les autres indicateurs de marché
                # — terrain nu, médianes par type, neuf — restent en annexe « Marché » du §8).
                _per = pa.get("periode")
                if isinstance(_per, (list, tuple)) and len(_per) == 2:
                    _per = f"{_per[0]}–{_per[1]}"
                t += f" ({groupe(pa['n'])} ventes {_rayon_ventes(pa)}" + (f", {_per}" if _per else "") + ")"
            # NU-G-005 / NU-3-J#2 — jamais un prix FRAGILE en tête sans le dire : le qualificatif de
            # fiabilité (déjà calculé par `sector_price`) accompagne le chiffre, comme à l'écran.
            if pa.get("fiabilite") in ("fragile", "insuffisant"):
                t += f" — fiabilité {pa['fiabilite']}"
            return (esc(t) + ".", "neutral", "prix_sortie_bati_eur_m2")
        return None
    if sec_id == "quartier":
        iq = _v(valeurs, "iris_quartier")
        if isinstance(iq, dict) and iq.get("habitants") is not None:
            nom = iq.get("nom") or "le quartier IRIS"
            # COHERENCE-FIX-1 (lot E) — le millésime du recensement accompagne le chiffre (« vrai
            # hier, faux aujourd'hui, sans date pour le dire » — plus jamais).
            # DOCS-1 (décision Vic) — un millésime qui porte déjà des parenthèses (« RP2022 (parution
            # …) ») n'est PAS remis entre parenthèses (sinon « )) ») : on l'introduit par un tiret.
            _m = str(iq.get("millesime") or "")
            mil = (f" — {_m}" if "(" in _m else f" ({_m})") if _m else ""
            return (esc(f"{nom} — {groupe(iq['habitants'])} habitants{mil}") + ".", "neutral", "iris_quartier")
        return None
    return None


def _bandeau(sec_id: str, valeurs: dict[str, Valeur], fiche: dict | None = None) -> str:
    """Le verdict-phrase de tête de section. Moteurs réels quand ils existent (urbanisme, potentiel,
    réseaux, risques) ; sinon une synthèse FACTUELLE déterministe (identité, terrain, bâti, fiscalité,
    marché, quartier). Rien pour §10 si la fiche ne sert pas de potentiel (pas de bandeau vide)."""
    if sec_id == "urbanisme":
        v = verdict_zonage(valeurs)
        return f'<div data-quoi="zone_plu_famille">{rendu_verdict(v)}</div>' if v else ""
    if sec_id == "potentiel":
        v = verdict_potentiel(valeurs)
        return f'<div data-quoi="potentiel_verdict">{rendu_verdict(v)}</div>' if v else ""
    if sec_id == "reseaux":
        v = verdict_reseaux(valeurs)
        return f'<div data-quoi="viabilisation_verdict">{rendu_verdict(v)}</div>' if v else ""
    if sec_id == "risques":
        av = valeurs.get("aleas_parcelle_liste")
        rouges = [a for a in ((av.valeur if av else None) or [])
                  if isinstance(a, dict) and a.get("redhibitoire")]
        if rouges:
            return (f'<div data-quoi="aleas_parcelle_liste">'
                    f'{verdict(esc(rouges[0].get("libelle") or ""), ton="warn")}</div>')
        # CHIRURGICAL-FIX-1 (LOT K 3d / LOT L 5) — une ZONE HUMIDE (souvent 100 % de la parcelle) est une
        # contrainte MAJEURE même si elle n'est pas « rédhibitoire » au sens aléa : on la NOMME, AVEC SA
        # PART, au lieu d'un « aucun rédhibitoire » sec qui l'écrase (AD0887 : La Grande Ferme, 100 %). On
        # la lit sur `contraintes_parcelle_liste` si collecté, sinon sur les LIGNES de la fiche (le bloc
        # contraintes n'est pas toujours servi au verdict).
        cv = valeurs.get("contraintes_parcelle_liste")
        _lib_h = None
        humide = next((c for c in ((cv.valeur if cv else None) or [])
                       if isinstance(c, dict)
                       and "humide" in str((c.get("nature") or "") + (c.get("libelle") or "")).lower()), None)
        if humide:
            _lib_h = humide.get("libelle")
        elif fiche:
            for l in (fiche.get("lines") or []):
                if (isinstance(l, dict) and l.get("result") in ("HARD_EXCLUDE", "SOFT_FLAG")
                        and "humide" in str((l.get("layer") or "") + (l.get("libelle") or "")).lower()):
                    _lib_h = l.get("libelle") or l.get("detail")
                    break
        if _lib_h:
            return (f'<div data-quoi="contraintes_parcelle_liste">'
                    f'{verdict(esc(_lib_h), ton="warn")}</div>')
        if av is not None:
            return f'<div data-quoi="aleas_parcelle_liste">{verdict("Aléas relevés — aucun rédhibitoire.", ton="neutral")}</div>'
        return ""
    fx = _verdict_factuel(sec_id, valeurs)
    if fx:
        texte, ton, cid = fx
        return f'<div data-quoi="{esc(cid)}">{verdict(texte, ton=ton)}</div>'
    return ""


def _renvoi_financier() -> str:
    return aside(
        '<div class="t">Renseignez votre opération pour obtenir le bilan</div>'
        "<p>Le bilan dépend de chiffres que vous seul connaissez : prix demandé par le vendeur, "
        "coût de construction, marge visée. LABUSE ne les suppose pas à votre place. "
        # DOCS-FIX-1 (P2, arbitrage Vic) — « Financier » → « Bilan » côté client.
        "Le document <strong>Bilan</strong> les recueille et imprime le chiffre d'affaires, "
        "la charge foncière supportable, l'écart au prix demandé et la sensibilité au coût de "
        "construction.</p>", variante="projet")


def _bloc_procedure_plu(fiche: dict | None) -> str:
    """OUTIL-COMMUNES-FIX-14 LOT 2 — restitue dans le Dossier la PROCÉDURE PLU en cours (stade, débat
    PADD, sursis), lue du MÊME champ que la fiche parcelle (`fiche['radar_procedure']`, point de calcul
    unique `veille_plu`). Avant ce correctif, la date du débat ne suivait pas jusqu'au PDF remis au
    client. Rien si la commune n'est pas en procédure servie (radar_procedure absent). Jamais l'issue."""
    rp = (fiche or {}).get("radar_procedure")
    if not isinstance(rp, dict):
        return ""
    syn = rp.get("synthese") or {}
    etat = syn.get("etat")
    if not etat:
        return ""
    lignes = [f"<strong>Procédure PLU en cours</strong> — {esc(_fr_dates(str(etat)))}"]
    sursis = rp.get("sursis")
    sa = syn.get("sursis_autorise")
    tenu = syn.get("debat_padd_tenu")
    cherche = syn.get("debat_recherche_le")
    if isinstance(sursis, dict) and sursis.get("texte"):
        lignes.append(f"Sursis à statuer — {esc(_fr_dates(str(sursis['texte'])))}")
    elif tenu and isinstance(sa, dict):
        _d = sa.get("date_fr") or _fr_dates(str(sa.get("date") or ""))
        lignes.append(f"Débat PADD tenu le {esc(_fr_dates(str(tenu)))}. Le conseil a autorisé le maire "
                      f"à surseoir à statuer (délibération du {esc(str(_d))}, {esc(str(sa.get('article') or 'art. 2'))}) "
                      "— aucune décision de sursis connue pour cette parcelle.")
    elif tenu:
        lignes.append(f"Débat PADD tenu le {esc(_fr_dates(str(tenu)))} — le maire peut opposer un sursis à statuer "
                      "(décision au cas par cas, aucune connue ici).")
    elif cherche:
        lignes.append(f"Pièce du débat PADD non retrouvée lors de la recherche du "
                      f"{esc(_fr_dates(str(cherche)))} — aucun sursis à statuer connu.")
    if rp.get("veille_au"):
        lignes.append(f"Veille AU — {esc(_fr_dates(str(rp['veille_au'])))}")
    body = "".join(f'<p style="margin:2pt 0">{l}</p>' for l in lignes)
    return aside(body, "")


def _bloc_reglement(valeurs: dict[str, Valeur], fiche: dict | None = None) -> str:
    """Les extraits du règlement (règles calibrées + destinations + drapeau Q12 + renvoi GPU) —
    le rendu historique du bloc zonage, réutilisé tel quel (mêmes gardes de mots interdits).
    FIX-14 LOT 2 — suivi de la PROCÉDURE PLU (stade / débat PADD / sursis) quand la commune est en
    révision (même champ que la fiche)."""
    from .blocs.zonage import _destinations, _regles
    v = valeurs.get("reglement_plu_bloc")
    z = (v.valeur if v else None) or {}
    # EXPORTS-FIX-3 LOT 3 (#2) — passe la famille de zone pour qualifier « Logement » sous conditions en A/N.
    corps = _regles(z) + _destinations(z, _v(valeurs, "zone_plu_famille"))
    if isinstance(z, dict) and z.get("_prescriptions_verifiables") is False:
        motif = z.get("_prescriptions_motif") or "aucun document de prescriptions publié pour cette commune"
        corps += aside(f"<strong>Prescriptions non vérifiables sur cette commune</strong> — {esc(motif)}. "
                       "Un emplacement réservé ou une servitude peut exister sans être publié : "
                       "à vérifier en mairie.", "rose")
    if z.get("idurba"):
        horizon = (fiche.get("plu_fraicheur") or {}).get("horizon")
        date_document = f" du {_fr_dates(horizon)}" if horizon else ""
        corps += note(f"Règlement complet du PLU{date_document} sur le Géoportail de l'urbanisme. "
                      "Les valeurs ci-dessus sont une aide à la lecture ; le règlement fait foi.")
    corps += _bloc_procedure_plu(fiche)
    return corps


def _tuile_pieges(v: dict) -> str:
    """FICHE-20-FIX-1 B8 — « 3 · le plus grave : PPR inondation, zone rouge » (même règle que l'écran)."""
    n = int(v.get("n") or 0)
    pg = v.get("plus_grave")
    if not n or not pg:
        return "aucun relevé"
    lib = str(pg.get("libelle") or "").split(" — ")[0].split(" (")[0]
    zone = " · zone rouge" if "zone rouge" in str(pg.get("libelle")) else (
        " · zone bleue" if "zone bleue" in str(pg.get("libelle")) else "")
    m = _re.search(r"niveau (fort|moyen|faible)", str(pg.get("libelle") or ""), _re.I)
    return f"{n} · le plus grave : {lib}{zone}{' · ' + m.group(1) if m else ''}"


#: EXPORTS-REBRANCHEMENT-2 lot 1 — les SIX chiffres du bandeau de garde (maquette v4), dans
#: l'ordre : Surface · Zone · Pente · Exposition · Risques · SDP restante. Le SCORE n'y est pas.
_COVER_TUILES = [
    ("surface_parcelle_m2", "Surface", lambda v: fmt_m2(v)),
    ("zone_plu_famille", "Zone", lambda v: esc(v)),
    ("pente_deg", "Pente", lambda v: esc(pente_courte(float(v)))),
    ("exposition_versant", "Exposition", lambda v: esc(v)),
    # FIX-P-1 (P-02 / J#4) — la tuile « Risques » compte les ALÉAS DISTINCTS (`aleas.n_hazards`,
    # fonction unique `distinct_hazards`), le MÊME compteur et le MÊME mot (« aléa ») que la fiche
    # écran, l'outil « Estimer » et son PDF — plus jamais « 5 vigilances » au Dossier et « 2 aléas »
    # à l'Estimer sur la même parcelle. Les « vigilances » (notion plus large : servitudes, sols, SUP…)
    # gardent leur propre libellé en §5 (ligne « Vigilances », n_vigilances) et ne s'affichent jamais
    # sous « Risques ». Rendu spécialement dans la boucle (valeur lue sur la fiche, pas via `valeurs`).
    # FICHE-20-FIX-1 B8 — la tuile « Pièges et risques » lit LE compteur unique (servitudes.pieges_risques,
    # attaché par le builder sous `_pieges_risques`) : même nombre et même « plus grave » que la fiche.
    ("pieges_risques", "Pièges et risques", lambda v: esc(_tuile_pieges(v))),
    ("sdp_residuelle_m2", "SDP restante (bâti conservé)", lambda v: fmt_m2(v)),
]


def _risque_principal_cover(fiche: dict, valeurs: dict[str, Valeur]) -> str | None:
    """CHIRURGICAL-FIX-1 (LOT K 3f) — le RISQUE PRINCIPAL nommé sur la couverture (pas qu'un compteur
    d'aléas) : un aléa rédhibitoire d'abord ; sinon une contrainte majeure (inondation TRI, zone humide,
    littoral), avec sa part telle que le libellé la porte (BW2635 : inondation TRI extrême, 85 %)."""
    _al = (fiche.get("aleas") or {}).get("liste") or []
    red = next((a for a in _al if isinstance(a, dict) and a.get("redhibitoire")), None)
    if red:
        return red.get("libelle")
    # contraintes majeures lues sur les LIGNES de la fiche (inondation TRI, zone humide, littoral) :
    # le bloc `contraintes_parcelle_liste` n'est pas collecté pour la couverture.
    _kw = ("inond", "tri ", " tri", "humide", "littoral", "submersion")
    _hors = {"bassin_versant", "vefa_neuf", "declassement", "bati", "residuel_socle"}
    for l in (fiche.get("lines") or []):
        if not isinstance(l, dict) or l.get("result") not in ("HARD_EXCLUDE", "SOFT_FLAG"):
            continue
        if l.get("layer") in _hors:
            continue
        _t = str((l.get("libelle") or "") + " " + (l.get("detail") or "") + " " + (l.get("layer") or "")).lower()
        if any(k in _t for k in _kw):
            return l.get("libelle") or l.get("detail")
    return _al[0].get("libelle") if _al else None


def _sous_titre_cover(fiche: dict, valeurs: dict[str, Valeur]) -> str:
    """DOCS-DA-1 (maquette) — le sous-titre de la garde : lieu · type de bien · zone.
    « La Montagne · parcelle bâtie, maison · zone Uh ». Composé des seules valeurs servies."""
    bits: list[str] = []
    lieu = (fiche.get("lieu_dit") or fiche.get("quartier") or fiche.get("commune") or "").strip()
    if lieu:
        bits.append(esc_noms(lieu))
    nb = (fiche.get("bati") or {}).get("n_batiments")
    etat = None
    if isinstance(nb, (int, float)):
        etat = "parcelle bâtie" if nb and nb > 0 else "parcelle nue"
    type_bien = (fiche.get("marche") or {}).get("type_prioritaire") or fiche.get("type_bien")
    if etat and type_bien and str(type_bien) not in etat:
        bits.append(f"{etat}, {esc(type_bien)}")
    elif etat:
        bits.append(etat)
    # EXPORTS-FIX-4 (E5) — bande étroite de type voirie : dite dès le sous-titre de la garde.
    if any(isinstance(l, dict) and l.get("layer") == "emprise_lineaire"
           and l.get("result") in ("HARD_EXCLUDE", "SOFT_FLAG") for l in (fiche.get("lines") or [])):
        bits.append("bande étroite, voirie ou délaissé probable")
    _reg = valeurs.get("reglement_plu_bloc")
    _zcode = (_reg.valeur.get("zone") if _reg is not None and isinstance(_reg.valeur, dict) else None)
    _zfam = valeurs.get("zone_plu_famille")
    zone = _zcode or (_zfam.valeur if _zfam is not None else None)
    if zone:
        bits.append(f"zone {esc(zone)}")
    return " · ".join(b for b in bits if b)


def cover_dossier(idu: str, fiche: dict, numero: str, jour, valeurs: dict[str, Valeur],
                  modele: str, *, plan_html: str = "", donnees_au: str = "") -> str:
    """La page de garde du Dossier (DOCS-DA-1, maquette validée par Vic) : bandeau noir LABUSE + nom du
    document, référence en mono, adresse en 34 px, sous-titre (type de bien, zone), plan de situation,
    six tuiles-chiffres, sommaire paginé, puis le cartouche du bas (n° de rapport · généré le
    sans date de mise à jour des données) et un disclaimer sur une ligne SANS date. Pas de légende des badges.
    Chaque tuile porte data-quoi (verrou V5d) ; une valeur absente est OMISE (jamais un zéro inventé)."""
    adresse = fiche.get("adresse") or ""
    commune = fiche.get("commune") or ""
    tuiles_html = []
    _zone = valeurs.get("zone_plu_famille")
    _zone_v = str(_zone.valeur).upper() if _zone is not None and _zone.valeur is not None else ""
    # EXPORTS-FIX-1 F2 — le CODE COMPLET de zone (« U5b »), comme au §4, jamais la famille tronquée « U ».
    _reg = valeurs.get("reglement_plu_bloc")
    _zone_code = (_reg.valeur.get("zone") if _reg is not None and isinstance(_reg.valeur, dict) else None)
    for cid, lib, fmt in _COVER_TUILES:
        # FIX-P-1 (P-02) — la tuile « Risques » lit les aléas DISTINCTS directement sur la fiche
        # (`aleas.n_hazards`), pas via `valeurs` : même compteur `distinct_hazards` que l'écran/Estimer.
        # None (aucun bloc aléas servi) → tuile omise ; 0 → « aucun aléa » (valeur honnête, jamais « — »).
        if cid == "pieges_risques":
            nh = fiche.get("_pieges_risques")
            aff = fmt(nh) if isinstance(nh, dict) else None
            if aff is None:
                continue
            tuiles_html.append(f'<div class="tile" data-quoi="{esc(cid)}"><div class="v">{aff}</div>'
                               f'<div class="l">{esc(lib)}</div></div>')
            continue
        v = valeurs.get(cid)
        try:
            aff = fmt(v.valeur) if v is not None and v.valeur is not None else None
        except (TypeError, ValueError, KeyError):
            aff = None
        if cid == "zone_plu_famille" and _zone_code:
            aff = esc(_zone_code)
        # EXPORTS-FIX-1 C7 — SDP en zone A/N : « 0 m² — zone A » (arbitrage Q6), jamais « — ».
        # CHIRURGICAL-FIX-1 (LOT K 3f) — un « 0 m² » de SDP s'accompagne de SON MOTIF (AM0838 :
        # « habitat interdit en zone UE ») quand la parcelle est exclue — que la valeur soit None OU 0.
        # FICHE-20-FIX-2 (3) — zone à urbaniser fermée : la VRAIE cause, la même qu'à l'écran (lecture
        # unique potentiel_a_batir), avant tout « bâti existant saturé » (BM0010, 1AUmut).
        from ..faits_parcelle import motif_tuile_sdp as _motif_sdp
        _cause_au = _motif_sdp(fiche) if cid == "sdp_residuelle_m2" else None
        if _cause_au:
            aff = esc(_cause_au)
        elif cid == "sdp_residuelle_m2" and (aff is None or (v is not None and v.valeur in (0, 0.0))):
            if _zone_v in ("A", "N"):
                aff = f'0 m² — zone {esc(_zone_v)}'
            else:
                _pv = valeurs.get("potentiel_verdict")
                _pvv = _pv.valeur if (_pv is not None and isinstance(_pv.valeur, dict)) else {}
                if _pvv.get("cause") or _pvv.get("niveau") == "exclu":
                    _mot = _re.sub(r"^Non retenue\s*[—–-]\s*", "", str(_pvv.get("libelle") or "")).strip(" .")
                    if _mot:
                        aff = f'0 m² — {esc(_mot)}'
                # CHIRURGICAL-FIX-1 (LOT L 5) — parcelle CONSTRUCTIBLE mais SDP résiduelle nulle : ce n'est
                # pas « 0 m² » tout court, c'est le BÂTI EXISTANT qui sature l'enveloppe (IS0448). On le dit ;
                # le potentiel réel passe par le « terrain libéré » (démolition), au §Potentiel.
                elif _v(valeurs, "emprise_batie_m2"):
                    aff = '0 m² — bâti existant saturé (potentiel en terrain libéré)'
        # EXPORTS-FIX-4 (F4/E9) — parcelle NON BÂTIE : la tuile ne parle pas de « bâti conservé » ; elle
        # porte LE plancher mis en avant partout (surface à retenir), sinon le motif du 0 m².
        if cid == "sdp_residuelle_m2":
            from ..faits_parcelle import etat_bati as _etat_bati
            if _etat_bati(fiche) == "nu":
                lib = "Plancher possible"
                _pv = valeurs.get("potentiel_verdict")
                _sar = ((_pv.valeur or {}).get("surface_a_retenir") if _pv is not None
                        and isinstance(_pv.valeur, dict) else None)
                if isinstance(_sar, dict) and _sar.get("valeur_m2") is not None:
                    aff = fmt_m2(_sar["valeur_m2"])
        # EXPORTS-FIX-5 LOT 2 — réserve d'ouverture AU (garde partagée Bilan/Comparatif) : le plancher de la
        # tuile est une HYPOTHÈSE, on le dit sur la tuile même (« pas constructible seule » / « à vérifier »).
        if cid == "sdp_residuelle_m2" and aff is not None and " — " not in str(aff):
            _pv = valeurs.get("potentiel_verdict")
            _cap = ((_pv.valeur or {}).get("capacite") if _pv is not None
                    and isinstance(_pv.valeur, dict) else None)
            if isinstance(_cap, dict) and _cap.get("ferme"):
                aff = "non calculé — zone à urbaniser fermée"
            elif isinstance(_cap, dict) and _cap.get("a_verifier"):
                aff = f"{aff} — " + ("à vérifier" if _cap.get("seule", True) else "pas constructible seule")
        # EXPORTS-FIX-1 C7 — aucun champ vide imprimé : une tuile sans valeur est OMISE (pas de « — »).
        if aff is None:
            continue
        tuiles_html.append(f'<div class="tile" data-quoi="{esc(cid)}"><div class="v">{aff}</div>'
                           f'<div class="l">{esc(lib)}</div></div>')
    toc = []
    n = 0
    for sec in structure():
        if sec["id"] == "entete":
            continue
        n += 1
        # EXPORTS-FIX-1 A3 — plus de clé technique (« fiche identite ») en colonne droite du sommaire.
        toc.append(f'<li>{n}. {esc(sec["titre"])}</li>')
    toc.append(f'<li>{n + 1}. Limites et sources</li>')
    sous_titre = _sous_titre_cover(fiche, valeurs)
    _risque_pr = _risque_principal_cover(fiche, valeurs)
    return (
        '<div class="cover">'
        # Le bandeau noir — le SEUL aplat sombre : marque LABUSE + nom du document à gauche, devise à droite.
        '<div class="cover-banner">'
        '<div><span class="wordmark">LA<em>BUSE</em></span>'
        '<span class="kind">Dossier parcelle</span></div>'
        '<span class="tag">Le trésor est sous vos pieds</span>'
        '</div>'
        # Référence cadastrale en MONO (chiffre 0 pointé, distinct du O), puis adresse 34 px, sous-titre.
        f'<p class="idu-ref">{esc(idu)}</p>'
        + (f'<p class="address">{esc_noms(adresse)}</p>' if adresse else "")
        + (f'<p class="subtitle">{sous_titre}</p>' if sous_titre else "")
        # Le plan de situation (fragment `.plan` auto-stylé : image + légende).
        + (plan_html or "")
        # Les six chiffres de la fiche (le résumé).
        + f'<div class="cover-tiles">{"".join(tuiles_html)}</div>'
        # CHIRURGICAL-FIX-1 (LOT K 3f) — le risque principal NOMMÉ (pas seulement compté dans la tuile).
        + (f'<p class="cover-risk" style="margin:5px 0;color:#7c2d12;font-weight:600">'
           f'Risque principal : {esc(_risque_pr)}</p>' if _risque_pr else "")
        # Le sommaire paginé.
        + f'<ul class="toc">{"".join(toc)}</ul>'
        # Le cartouche du bas : n° de rapport · généré le (aucune date de mise à jour des données, 02/12).
        '<div class="cover-cartouche">'
        f'<div class="mono"><b>{esc(numero)}</b>n° de rapport</div>'
        f'<div><b>{jour:%d/%m/%Y}</b>généré le</div>'
        '</div>'
        # Le disclaimer — une ligne, SANS date (la date de donnée vit dans le cartouche ci-dessus).
        '<p class="notice">Document d\'information sur données publiques — ne remplace ni un certificat '
        'd\'urbanisme, ni une étude réglementaire, ni un conseil juridique.</p>'
        '</div>')


def rendu_sections(valeurs: dict[str, Valeur], fiche: dict, *, plan_html: str = "") -> str:
    """Le corps du Dossier : les 11 sections de la fiche, depuis les déclarations. L'en-tête de
    tuiles vit désormais dans la page de garde (cover_dossier) ; la clôture §12 (limites + sources)
    est ajoutée ici. `plan_html` : le plan de situation injecté en §1 (même composant que l'Apporteur)."""
    corps = []
    numero = 0
    for sec in structure():
        if sec["id"] == "entete":
            continue                                   # rendu dans la page de garde (cover_dossier)
        # DOCS-1 (décision Vic) — le §11 « Simulation » du Dossier DISPARAÎT : c'était un encart de
        # renvoi vers le document Financier, lui-même supprimé. On ne le numérote ni ne le rend plus.
        if sec["id"] == "simulation":
            continue
        numero += 1
        titre = f"{numero}. {sec['titre']}" if sec.get("numerote", True) else sec["titre"]
        frags: list[str] = []
        frags.append(_bandeau(sec["id"], valeurs, fiche=fiche))
        if sec["id"] == "identite" and fiche.get("_voisines_pm"):
            # EXPORTS-FIX-4 (A2) — information de premier plan : la société détient aussi les voisines.
            from .blocs.apporteur import _a_cote
            _ac = _a_cote(fiche.get("_voisines_pm"))
            if _ac:
                frags.append(note("À côté : " + esc(_ac) + "."))
        # PPR-PARTIEL-FIX-1 (étape B) — sur une parcelle partiellement rouge servie 0 par prudence, le
        # §risques dit AUSSI qu'il reste du foncier hors zone rouge (MÊME chiffre que le §potentiel et la
        # fiche : source unique db.surface_hors_ppr_rouge, portée par potentiel_verdict.hors_ppr_rouge).
        if sec["id"] == "risques":
            _pv = valeurs.get("potentiel_verdict")
            _hr = _pv.valeur.get("hors_ppr_rouge") if (_pv and isinstance(_pv.valeur, dict)) else None
            if _hr:
                from ..faisabilite.db import phrase_hors_ppr_rouge
                frags.append(note(phrase_hors_ppr_rouge(_hr)
                             + " Surface brute, reculs non appliqués ; accès et unité du terrain à "
                               "vérifier. Ce n'est pas un certificat de constructibilité."))
        blocs_pleins: list[str] = []
        groupes: dict[str, list[str]] = {}           # libellé de groupe → lignes kv (ordre 1re vue)
        absents: list[tuple[str, str]] = []          # (quoi, phrase d'absence déclarée)
        vals_lus: list[Valeur] = []
        from .robinet_fiche import EXTRACTEURS
        # EXPORTS-FIX-1 B2 — la piscine détectée (FLAIR + CoSIA, confirmée sur l'orthophoto) est
        # servie côté fiche dans les périmètres ; au Dossier elle est UN ÉLÉMENT DU TERRAIN (§2),
        # jamais un dispositif fiscal. On la présente ici quand la mesure BD ORTHO (piscine_m2) manque.
        _pdl = valeurs.get("perimetres_dispositifs_liste")
        _pisc = _piscine_dispositif((_pdl.valeur if _pdl else {}) or {}) if _pdl else None
        # EXPORTS-FIX-4 (E9) — parcelle NON BÂTIE (lecture unique `etat_bati`) : aucune ligne qui parle
        # d'un bâti (hauteur du bâti, toit, surélévation, détection IA, zone « bâti existant déduit »).
        from ..faits_parcelle import etat_bati as _etat_bati_u
        _nue = _etat_bati_u(fiche) == "nu"
        # EXPORTS-FIX-4 (§4) — pas de « Rappel RTAA DOM » (logement neuf) sur une parcelle où l'on ne
        # peut pas construire de logement (zone A/N, AU fermée).
        _zfam = _v(valeurs, "zone_plu_famille")
        _non_constr = (str(_zfam or "").upper() in ("A", "N")
                       or bool((fiche.get("au_ouverture") or {}).get("bloquant")))
        for s, l in sec["lignes"]:
            if _nue and l.quoi in _LIGNES_BATI_SEUL:
                continue
            if _non_constr and l.quoi == "rtaa_exigences":
                continue
            # EXPORTS-FIX-1 B6 — la ligne « à 100 m » ne s'imprime qu'UNE fois, au §8 (ventes_100m_n) ;
            # le doublon du §9 (voisinage_100m_liste) est omis.
            if l.quoi == "voisinage_100m_liste":
                continue
            # DOCS-DA-1 (arbitrage Vic) — retraits CÔTÉ DOSSIER (l'écran garde ses lignes).
            if l.quoi in _RETIRES_DOSSIER:
                continue
            # Piscine : retirée du Dossier quand elle est ABSENTE (non pertinente pour l'investisseur) ;
            # conservée au §Terrain quand elle est détectée (_pisc, rendue plus bas).
            if l.quoi == "piscine_m2" and not _pisc:
                continue
            v = valeurs.get(l.quoi)
            # Part de sol nu à 0,0 % : un zéro n'apprend rien ici — ligne omise (l'inventaire la retire).
            if l.quoi == "part_sol_nu_cosia_pct" and v is not None and not v.valeur:
                continue
            if v is None:
                if l.quoi == "prix_sortie_bati_eur_m2" and (fiche.get("prix_ancien") or {}).get("median") is not None:
                    continue  # Le terrain nu masque le prix en tête, la distribution reste disponible.
                # Faits dont l'ABSENCE n'est pas imprimée dans le Dossier (échantillon insuffisant,
                # aucun millésime connu) : ni valeur, ni phrase d'absence.
                if l.quoi in _RETIRES_ABSENCE_DOSSIER:
                    continue
                if l.quoi == "rtaa_exigences":
                    # EXPORTS-FIX-1-BIS point 4 — la RTAA DOM est une RÈGLE APPLICABLE (tout logement
                    # neuf), pas une absence : ligne normale du §4, hors de l'encadré « Vérifié : rien ».
                    _grp = l.section if (l.section and l.section != sec["titre"]) else ""
                    groupes.setdefault(_grp, []).append(_ligne_tr(
                        "rtaa_exigences", (l.comment or {}).get("libelle") or "Rappel RTAA DOM",
                        esc("Conception réglementée pour tout logement neuf (aération traversante, "
                            "protection solaire, eau chaude solaire) — à intégrer au projet."),
                        _chip_fixe("source")))
                    continue
                if l.quoi == "piscine_m2" and _pisc:
                    # la valeur ne répète pas le libellé « Piscine détectée » de la ligne (cf. A6).
                    _pv = _re.sub(r"^\s*Piscine détectée\s*[—-]\s*", "",
                                  _pisc.get("libelle") or "1 bassin")
                    val_txt = (esc(_pv) + " — détection FLAIR + CoSIA (orthophoto 20 cm), "
                               "à confirmer sur place")
                    groupes.setdefault("", []).append(
                        _ligne_tr("piscine_m2", "Piscine détectée", val_txt, chip(_pdl, derive=True)))
                    continue
                # DONNEES-1 lot 2 — `masquer_si_absent` : la ligne disparaît, aucune phrase d'absence.
                # EXPORTS-FIX-1 C3 — `_ABSENCE_MASQUEE` : idem pour une absence qui affirmerait un
                # contrôle non tenu (SAR hors base).
                if (l.quoi in EXTRACTEURS and l.absence and not l.masquer_si_absent
                        and l.quoi not in _ABSENCE_MASQUEE):
                    _abs = l.absence
                    if l.quoi == "prix_sortie_bati_eur_m2":
                        ancien = fiche.get("prix_ancien") or {}
                        n = ancien.get("n")
                        if n is not None:
                            _abs = (f"Ancien bâti — secteur : échantillon DVF insuffisant pour une médiane "
                                    f"fiable ({groupe(n)} vente{'s' if n != 1 else ''} {_rayon_ventes(ancien)}).")
                    # EXPORTS-FIX-4 (E11) — la fenêtre DVF dite est celle des ventes RÉELLEMENT chargées.
                    if fiche.get("_fenetre_dvf"):
                        _abs = _re.sub(r"\(fenêtre \d{4}-\d{4}\)", f"({fiche['_fenetre_dvf']})", _abs)
                    absents.append((l.quoi, _abs))
                continue                              # sans extracteur : omis (non_cables le compte)
            # EXPORTS-FIX-1-BIS point 11 — un gabarit NON CHIFFRÉ (motif de blocage servi) est un
            # non-calcul : il va dans « Non disponible ici » SANS étiquette, jamais une ligne « sourcé ».
            if l.quoi == "gabarit_motif_blocage":
                _s = str(v.valeur or "")
                _m = _re.match(r"PLU non calibré pour la zone (\S+)", _s)
                _ph = (f"Gabarit réglementaire : règles de la zone {_m.group(1)} non détaillées dans "
                       "LABUSE — non chiffré ici.") if _m else f"Gabarit réglementaire : {_s} — non chiffré ici."
                absents.append(("gabarit_motif_blocage", _ph))
                continue
            vals_lus.append(v)
            if l.quoi == "capacite_logements":
                # IMPLANTATION-3 LOT B — le Dossier (et donc le Flash) ne CHIFFRE plus la capacité : le
                # NOMBRE de logements vit désormais dans le document « Étude de faisabilité » (moteur dédié
                # src/labuse/implantation). On imprime un RENVOI, jamais un nombre tiré de l'ancien moteur
                # de faisabilité (qui, au départ, imprimait le drapeau « 1 »). La partie réglementaire
                # (SDP résiduelle, surélévation) reste INCHANGÉE — ce sont d'autres lignes du §Potentiel.
                groupes.setdefault("", []).append(_ligne_tr(
                    "capacite_logements", "Nombre de logements",
                    esc("voir l'Étude de faisabilité"), ""))
                continue
            if l.quoi == "reglement_plu_bloc":
                blocs_pleins.append(f'<div data-quoi="reglement_plu_bloc">{_bloc_reglement(valeurs, fiche)}</div>')
                continue
            if l.quoi in _RENDEURS_BLOC:
                if l.quoi == "dvf_parcelle_liste":   # EXPORTS-FIX-1 C8 — caveat Terrain en zone A/N
                    blocs_pleins.append(_r_dvf_liste(v.valeur, v, zone=_v(valeurs, "zone_plu_famille")))
                else:
                    blocs_pleins.append(_RENDEURS_BLOC[l.quoi](v.valeur, v))
                continue
            if l.quoi == "n_vigilances":
                # PPR-UNIQUE-1 (A-011) — compteur de risques UNIQUE (= tuile d'en-tête == badge §5),
                # servi par `n_vigilances` (bassin versant exclu, robinet_fiche._c_vigilances).
                _vv = valeurs.get("n_vigilances")
                na = _vv.valeur if _vv is not None else None
                html = esc(groupe(na)) if na is not None else ""
            else:
                html = _valeur_html(l.quoi, l, v.valeur, v)
            if not html:
                continue
            if l.quoi == "surface_plancher_m2":
                # CAPACITE-1 (B1) — la SDP « terrain libéré » est une ESTIMATION, pas un maximum
                # réglementaire : on ÉCRIT ses facteurs sous la valeur (emprise × occupation × niveaux).
                # L'occupation est l'inverse exact de la formule du moteur (sdp = emprise × occupation ×
                # niveaux) : lue des valeurs DÉJÀ servies, aucune donnée nouvelle, aucun run. L'occupation
                # est l'unique maillon non réglementaire (hypothèse de modélisation), c'est dit.
                _pt = (fiche.get("potentiel_transformation") or {})
                _cal = (_pt.get("calcul") or {})
                _emp = _pt.get("emprise_constructible_m2") or _cal.get("emprise_constructible_m2")
                _niv = _pt.get("niveaux_max") or _cal.get("niveaux_max")
                try:
                    _occ = (round(100 * float(v.valeur) / (float(_emp) * float(_niv)))
                            if (_emp and _niv) else None)
                except (TypeError, ValueError, ZeroDivisionError):
                    _occ = None
                if _emp and _niv and _occ:
                    html += ('<span class="note" style="display:block">estimation : '
                             f'~{round(float(_emp))} m² d\'emprise × {_occ} % d\'occupation '
                             f'(hypothèse, pas une règle du PLU) × {int(_niv)} niveaux — '
                             'hors stationnement et pleine terre</span>')
            lib = (l.comment or {}).get("libelle") or l.quoi
            if l.quoi == "marge_surelevation_m":
                lib = libelle_marge_surelevation(fiche.get("potentiel_transformation"))
            grp = l.section if (l.section and l.section != sec["titre"]) else ""
            groupes.setdefault(grp, []).append(_ligne_tr(l.quoi, lib, html, _chip_de(l.quoi, v)))  # B9
        # EXPORTS-FIX-1-BIS point 8 — §5 : ABF / ICPE / cavités, citées en source mais sans ligne,
        # impriment leur « vérifié : rien » quand la cascade les a lues (sinon elles ne sont pas
        # servies et ne figurent ni au pied ni au §12).
        if sec["id"] == "risques":
            absents += _lignes_verifie_rien(fiche)
        rows: list[str] = []
        # EXPORTS-FIX-3 LOT 2 — sur une parcelle NON CONSTRUCTIBLE (le bloc potentiel porte une cause),
        # RIEN n'est rangé sous l'en-tête « Ce qu'il reste à bâtir » : la surface au sol libre reste une
        # mesure physique, mais son en-tête ne doit plus promettre du constructible (faute « d » de
        # l'audit : « 19 186 m² sous Ce qu'il reste à bâtir » sur 97408000BI0351 non constructible).
        _pv_nc = _v(valeurs, "potentiel_verdict")
        _grp_masques = (_GROUPES_MASQUES | {"Ce qu'il reste à bâtir"}
                        if (isinstance(_pv_nc, dict) and _pv_nc.get("cause")) else _GROUPES_MASQUES)
        for grp, lignes_grp in groupes.items():      # un en-tête de groupe UNE fois, jamais vide
            # EXPORTS-FIX-1 A8 — « Bilan indicatif » est un intitulé interne : ses lignes se rangent
            # dans la section sans cet en-tête (retiré, pas renommé — le libellé fiche fait foi).
            if grp and grp not in _grp_masques:
                rows.append(f'<tr class="grp"><td colspan="3"><strong>{esc(grp)}</strong></td></tr>')
            rows += lignes_grp
        if rows:
            frags.append('<table class="kv">' + "".join(rows) + "</table>")
        frags += blocs_pleins
        # §1 — le plan de situation (ortho IGN, contour, voisines du même propriétaire), le MÊME
        # composant que l'Apporteur, injecté par le builder (qui a la base).
        if sec["id"] == "identite" and plan_html:
            frags.append(plan_html)
        # CAPACITE-1 (D2) — §5 : complétude vs la fiche. Toute alerte d'`alertes_fiche` (lue EN DIRECT,
        # attachée par le builder sous `_alertes_dormantes`) ABSENTE du §5 est listée ici — le Dossier
        # porte alors la MÊME liste que la fiche (le run de cascade pouvait en manquer, ex. zone humide
        # AD0887). Les aléas gradués/PPR ont déjà leurs lignes ci-dessus ; bloc NEUTRE (aucun second statut).
        if sec["id"] == "risques":
            _nt = lambda s: _re.sub(r"[^a-z0-9]", "", (s or "").lower())
            _rendu = _nt("".join(rows) + "".join(blocs_pleins))
            _manq = []
            for _a in (fiche.get("_alertes_dormantes") or []):
                _cat = str(_a.get("categorie") or "")
                if _cat.startswith("Risque naturel") or _cat.startswith("PPR"):
                    continue
                _eff = str(_a.get("effet") or "")
                if _eff and _nt(_eff)[:40] not in _rendu:
                    _manq.append(f"<li>{esc(_eff)}</li>")
            if _manq:
                frags.append('<div class="sansobjet"><div class="t">Contraintes dormantes relevées '
                             '(mêmes alertes que la fiche)</div><ul>' + "".join(_manq) + "</ul></div>")
        if absents:
            # EXPORTS-FIX-1 C6 — deux encadrés distincts : « Vérifié : rien » (contrôle tenu, rien
            # trouvé) et « Non disponible ici » (donnée non calculée/déterminée), avec LA raison —
            # jamais « A ou B » (résolu selon la zone).
            _zone = _v(valeurs, "zone_plu_famille")
            _gab_bloque = valeurs.get("gabarit_motif_blocage") is not None
            _bati_connu = bool(_v(valeurs, "emprise_batie_m2"))   # LOT I 3b — bâti mesuré ≠ « non déterminé »
            # LOT J pt3d — hauteur du bâti RÉELLEMENT mesurée (LiDAR HD à l'égout) : l'absence de marge
            # ne vient pas d'une mesure manquante mais d'une règle non comparable.
            _haut_mesuree = _v(valeurs, "hauteur_egout_mesuree_m") is not None
            # EXPORTS-FIX-1-BIS point 2 — quand une SDP RÉSIDUELLE est servie (droits à bâtir non
            # consommés), aucune ligne ne doit la contredire : on retire « surface de plancher non
            # calculable (capacité nulle) » et on dit la vraie raison de la capacité (pas « capacité nulle »).
            _sdp = _v(valeurs, "sdp_residuelle_m2")
            _has_sdp = isinstance(_sdp, (int, float)) and not isinstance(_sdp, bool) and _sdp > 0
            # CHASSE-DOCS-FIX-1 (E-05) — parcelle À CHEVAL avec une portion CONSTRUCTIBLE (famille U/AU) :
            # la portion constructible fait foi. On ne dit JAMAIS « zone non constructible » (Comparer et
            # l'Étude servent une capacité) ; on renvoie à l'Étude, comme pour la capacité en logements.
            from ..faisabilite.zone_norm import est_famille
            _rp = fiche.get("reglement_plu") or {}
            _acheval_const = bool(_rp.get("a_cheval")) and any(
                est_famille(z.get("zone"), ("U", "AU")) for z in (_rp.get("zones") or []))
            # DOCS-1 (décision Vic) — PPR-PARTIEL : sur une parcelle constructible hors zone rouge, AUCUNE
            # ligne de capacité ne dit « non calculable (capacité nulle) » : la capacité (découpée du rouge)
            # est celle de l'Étude de faisabilité. On renvoie, comme pour la parcelle à cheval.
            _ppr_partiel = bool((fiche.get("potentiel_transformation") or {}).get("ppr_partiel"))
            verifie: list[str] = []
            nondispo: list[str] = []
            nonverif: list[str] = []
            _nv_vus: set[str] = set()
            # COUVERTURE-24 lot 1 — une absence n'est « vérifiée » que si la source couvre la commune
            # (registre de couverture, état porté par la fiche) ; sinon elle passe dans l'encadré
            # « Non vérifié pour cette commune ». Commune au RNU : aucune phrase sur l'ER / l'EBC.
            from .. import couverture as _cv
            _rnu = bool((fiche.get("couverture") or {}).get("rnu"))
            for q, ph in absents:
                _fam = _cv.DONNEE_FAMILLE.get(q) or _cv.LIGNE_FAMILLE.get(q)
                if _rnu and q in ("er_emplacement_reserve", "ebc_classe"):
                    continue
                if _fam:
                    _nc = _cv.non_couvertes_fiche(fiche, _fam)
                    if _nc:
                        for _k in _nc:
                            if _k in _nv_vus:          # ER et EBC partagent la même famille : une ligne
                                continue
                            _nv_vus.add(_k)
                            nonverif.append(f'<li data-quoi="{esc(q)}">{esc(_cv.phrase(_k))}</li>')
                        continue
                if _has_sdp and q == "surface_plancher_m2":
                    continue
                if _ppr_partiel and q in ("surface_plancher_m2", "surface_vendable_m2"):
                    _lbl = ("Surface de plancher maximale" if q == "surface_plancher_m2"
                            else "Surface vendable")
                    ph = (f"{_lbl} : non chiffrée ici — la zone rouge du PPR est retirée, la capacité "
                          "de la partie hors rouge relève de l'Étude de faisabilité.")
                if _acheval_const and q == "surface_plancher_m2":
                    ph = ("Surface de plancher : non chiffrée ici — la portion constructible de cette "
                          "parcelle à cheval relève de l'Étude de faisabilité.")
                if _has_sdp and q == "capacite_logements":
                    # EXPORTS-FIX-3 LOT 3 (#6) — la SDP est une SURFACE DE PLANCHER ESTIMÉE, pas un
                    # « droit à bâtir » net : elle ne compte NI le stationnement NI la pleine terre.
                    ph = ("Capacité en logements : non chiffrée ici — le potentiel relève de la "
                          "surface de plancher estimée (la SDP ci-dessus, hors stationnement et pleine "
                          "terre), pas d'un programme de logements.")
                # EXPORTS-FIX-3 LOT 3 (#d/#j) — HT0538 : « 614 m² de plancher » et « capacité nulle »
                # ne cohabitent plus sans explication. Quand une SDP résiduelle est servie, la surface
                # VENDABLE n'est pas « capacité nulle » : c'est une autre mesure (logements vendables),
                # non chiffrée ici — chaque chiffre dit ce qu'il mesure.
                if _has_sdp and q == "surface_vendable_m2":
                    ph = ("Surface vendable : non chiffrée ici — elle mesure la surface de logements "
                          "revendables, distincte de la surface de plancher ESTIMÉE (la SDP ci-dessus, "
                          "hors stationnement et pleine terre). Le programme relève de l'Étude de "
                          "faisabilité.")
                # LOT K 3c — marge de surélévation : raison CONCRÈTE avec les chiffres (mesuré à l'égout
                # vs limites égout/faîtage), au lieu du « non comparable » générique.
                if q == "marge_surelevation_m" and _haut_mesuree:
                    _r_ms = _raison_marge_surelevation(fiche, valeurs)
                    if _r_ms:
                        ph = _r_ms
                phc = _absence_une_raison(_absence_clair(q, ph), _zone, gabarit_bloque=_gab_bloque,
                                          bati_connu=_bati_connu, hauteur_mesuree=_haut_mesuree)
                li = f'<li data-quoi="{esc(q)}">{esc(phc)}</li>'
                (nondispo if _est_non_dispo(phc) else verifie).append(li)
            if verifie:
                frags.append('<div class="sansobjet"><div class="t">Vérifié : rien à signaler</div>'
                             f'<ul>{"".join(verifie)}</ul></div>')
            if nondispo:
                frags.append('<div class="sansobjet"><div class="t">Non disponible ici</div>'
                             f'<ul>{"".join(nondispo)}</ul></div>')
            if nonverif:
                frags.append('<div class="sansobjet"><div class="t">Non vérifié pour cette commune — '
                             f'à confirmer en mairie</div><ul>{"".join(nonverif)}</ul></div>')
        # DOCS-DA-1 (arbitrage Vic) — les sources ne figurent plus SOUS chaque section : elles sont
        # rassemblées au §11 « Limites et sources » (bloc_sources), une seule fois. On NE rend plus le
        # pied de noms par section (vals_lus reste collecté pour le verrou de provenance, non imprimé).
        corps.append(section(titre, "".join(x for x in frags if x)))
    # §12 — ce que ce document ne peut pas dire + les NOMS des sources (bloc dédié, sans millésime).
    from .blocs import sources as bloc_sources
    corps.append(section(f"{numero + 1}. Limites et sources", bloc_sources.corps_sources(valeurs, millesime_pm=fiche.get("_millesime_pm"))))
    return "".join(corps)


def erp_page(db, idu: str) -> str:
    """COCORICO-3 lot 1 — page « État des risques (Géorisques) » du Dossier : la MÊME liste que l'outil
    ERP (risques naturels/technologiques, présent/absent + statut, libellés tels quels). Si Géorisques
    ne répond pas au moment de l'édition, la page le DIT avec le lien officiel — le Dossier sort quand
    même (jamais d'exception vers l'appelant)."""
    try:
        from ..api.erp import erp_donnees
        d = erp_donnees(db, idu)
    except Exception:  # noqa: BLE001 — le Dossier sort TOUJOURS, même Géorisques muet.
        d = None
    idu = (idu or "").strip().upper()
    _URL_DEFAUT = "https://www.georisques.gouv.fr/mes-risques/connaitre-les-risques-pres-de-chez-moi"
    # ligne de localisation (parcelle + adresse/commune) — commune aux deux cas.
    _adr = (d or {}).get("adresse")
    _com = (d or {}).get("commune")
    _loc_bits = [b for b in (_adr, _com if (_com and _com not in (_adr or "")) else None) if b]
    loc = (f'<p class="idu">{esc(idu)}'
           + (f' — {esc(" · ".join(_loc_bits))}' if _loc_bits else "") + '</p>')
    # lien officiel (toujours affiché) — « le lien vers l'ERP officiel sur Géorisques ».
    url = (d or {}).get("url") or _URL_DEFAUT
    lien = ('<p class="note">État des risques officiel sur Géorisques : '
            f'<a href="{esc(url)}">{esc(url)}</a>.</p>')

    if not d or not d.get("disponible"):
        corps = (loc + '<p class="note">Géorisques indisponible au moment de l\'édition. Consultez '
                 f'l\'état des risques officiel sur <a href="{esc(url)}">{esc(url)}</a>.</p>')
        return section("État des risques officiel (Géorisques)", corps)

    def _tbl(titre: str, risques: list[dict]) -> str:
        if not risques:
            return ""
        rows = []
        for r in risques:
            etat = "présent" if r.get("present") else "absent"
            statut = (r.get("statut_adresse") or r.get("statut_commune") or "") if r.get("present") else ""
            rows.append(f'<tr><td class="k">{esc(r.get("libelle") or r.get("cle"))}</td>'
                        f'<td>{esc(etat)}</td><td>{esc(statut)}</td></tr>')
        return f'<h3>{esc(titre)}</h3><table class="kv">{"".join(rows)}</table>'

    corps = (loc
             + _tbl("Risques naturels", d.get("naturels") or [])
             + _tbl("Risques technologiques", d.get("technologiques") or [])
             + '<p class="note">Document édité par Géorisques. Le vendeur ou le bailleur doit le '
               'compléter et le dater : il est valable 6 mois.</p>'
             + lien)
    return section("État des risques officiel (Géorisques)", corps)
