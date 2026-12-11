"""O5 — SERVITUDES INVISIBLES : la synthèse des couches dormantes qui grèvent une parcelle.

Ce qui ne « crie » pas sur la fiche mais peut tout bloquer : servitudes d'utilité publique (SUP),
50 pas géométriques, classement sonore routier, secteurs d'information sur les sols (SIS/CASIAS),
recul du trait de côte, zonage d'assainissement (ANC obligatoire)…

100 % LECTURE (couche `spatial_layers` déjà ingérée) — zéro donnée nouvelle. Chaque ligne porte sa
**source** (`data_sources`) et sa **date** (dernier sync). Honnêteté : ce que la base n'ingère PAS
(PEB bruit aérien, procédures PLU, canalisations de transport, SUP hors GPU) est listé
comme **non couvert**, jamais faussement « RAS » — un couvert-vide (couche déclarée mais sans donnée)
serait lui aussi un faux RAS, on n'en déclare aucune.
"""
from __future__ import annotations

import logging
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..parcelle_existe import detail_inconnue as _detail_parcelle_inconnue  # CORRECTION-4
from ..config import load_yaml_config
from ..millesime_source import libelle_date_source as _date_source  # RETOUCHES-1 point 7 (repli nommé)

log = logging.getLogger("labuse.servitudes")
router = APIRouter(prefix="/servitudes-invisibles", tags=["servitudes-invisibles"])

# Couches « servitude dormante » lues (kind spatial_layers) → libellé.
# RECETTE-3 (T5, décision Vic) — on ne déclare QUE des couches réellement peuplées (règle
# anti-« couvert-vide »/faux RAS). Vérifié en base au 09/2026 : les six kinds rajoutés ici ont
# tous des lignes intersectables (dpu 202 · dpf 281 · zone_humide 3122 · ens 84 ·
# plu_gpu_prescription 10490 dont ER/EBC · peb 4). Le PEB — retiré à M137-T quand la couche
# était vide — est REMIS : l'ingestion des annexes GPU l'a peuplé depuis (aéroport Roland Garros,
# zones A/B/C/D). Il quitte donc aussi la liste NON_COUVERT.
_KINDS = {
    "sup": "Servitude d'Utilité Publique",
    "cinquante_pas": "50 pas géométriques (bande littorale)",
    "bruit_route": "Classement sonore des voies (isolement acoustique)",
    "sol_pollue": "Secteur d'information sur les sols",
    "trait_de_cote": "Recul du trait de côte",
    # audit-risques — SEUL le NON-COLLECTIF (ANC) est une vigilance (dispositif individuel coûteux). Le
    # COLLECTIF (raccordé au tout-à-l'égout) est le cas FAVORABLE → jamais listé (faux positif filtré au
    # rendu). L'état d'assainissement complet vit déjà dans le bloc `anc` de la fiche (M86-B).
    "zonage_assainissement": "Assainissement non collectif (ANC)",
    # M137-U — ZNIEFF (inventaire du patrimoine naturel) : contrainte dormante, subtype = type I/II.
    "znieff": "ZNIEFF — zone naturelle d'intérêt écologique",
    # RECETTE-3 (T5) — les six couches rajoutées.
    "dpu": "Droit de préemption (DPU)",
    "dpf": "Ravines et reculs (domaine public fluvial)",
    "zone_humide": "Zone humide",
    "ens": "Espace naturel protégé",
    # plu_gpu_prescription porte TOUTES les prescriptions du GPU (~20 typepsc CNIG) — on surface celles
    # qui TOUCHENT LA CONSTRUCTIBILITÉ (filtre au rendu ; PIEGES-RISQUES-2 Lot B en a élargi la liste).
    "plu_gpu_prescription": "Prescription du PLU (constructibilité)",
    "peb": "Plan d'exposition au bruit (PEB, aérodrome)",
    # GEOPF-3 — mesures compensatoires ERC (GéoMCE) : obligation écologique dormante sur la parcelle.
    "mesures_compensatoires": "Mesure compensatoire biodiversité (ERC)",
    # COUVERTURE-24 — les AUTRES droits de préemption (chargés le 01/12/2026). Listés quand ils touchent la
    # parcelle. PROD-URGENT-1206 — ils sont désormais CONTRÔLÉS comme les autres familles : l'absence n'est
    # affirmée que là où le registre de couverture la prouve (publication partielle → « couverture
    # inconnue » ailleurs) ; couche VIDE en base → « donnée indisponible » (jamais « hors périmètre »).
    "zad": "Zone d'aménagement différé (ZAD)",
    "ens_preemption": "Zone de préemption ENS (Département)",
    "cdl_intervention": "Périmètre d'intervention du Conservatoire du littoral",
    "safer_preemption": "Préemption SAFER",
    # SOURCES-FIX-4 (décision Vic 11/12/2026) — tampons de 500 m autour des monuments Mérimée (couche
    # `abf`) : SIGNALEMENT, jamais une exclusion. Le tampon part du POINT du monument (pas de son emprise) :
    # le libellé dit « probables » et renvoie à l'ABF. Masqué quand un vrai périmètre délimité des abords
    # (SUP AC1) contient le monument : c'est alors la ligne AC1 qui s'affiche (cf. contraintes_parcelle).
    "abf": "Abords probables d'un monument historique",
}
#: Libellé client des abords probables (texte arrêté par Vic le 11/12/2026).
ABF_ABORDS_PROBABLES = ("Abords probables d'un monument historique (500 m autour du monument, périmètre "
                        "exact à confirmer auprès de l'architecte des Bâtiments de France)")
#: COUVERTURE-24 — familles listées SANS contrôle d'absence. PROD-URGENT-1206 : VIDE. Les quatre
#: préemptions (zad, ens_preemption, cdl_intervention, safer_preemption) y figuraient : en prod, couches à
#: 0 ligne, la fiche ne signalait rien — un silence lu « hors périmètre ». Elles passent par le contrôle.
_SANS_CONTROLE_ABSENCE: tuple[str, ...] = ()

# typepsc CNIG surfacés = ceux qui GRÈVENT LA CONSTRUCTIBILITÉ. PIEGES-RISQUES-2 (Lot B, É3) élargit
# {01 EBC, 05 ER} — chaque ajout justifié en une ligne dans `_PRESCRIPTION_LABEL` ci-dessous.
# LAISSÉS informatifs (ne bornent pas la constructibilité nouvelle, ou déjà servis ailleurs) :
#   07 patrimoine identifié (touche la démolition/modification, pas la constructibilité neuve ; volume
#   élevé) · 16 changement de destination AUTORISÉ (permission, pas contrainte) · 02 secteur d'aléa
#   inondation (déjà servi par la couche risques, Lot B) · 31 ZNIEFF (servi par le kind `znieff`) ·
#   04 zone tendue (fiscal) · 37 non réglementé · 99 renvois du règlement graphique · 24 sentier ·
#   03/45/48 régimes ponctuels (permis de démolir, ZAC, eaux pluviales).
#: FICHE-20-FIX-1 A3 — seuil UNIQUE de retenue d'une prescription surfacique (ER/EBC), en % de la
#: parcelle : le même que _dispositifs_block (api/app.py).
SEUIL_ER_PART_PCT = 0.1
_PRESCRIPTION_PIEGE = {"01", "05", "08", "15", "17", "18", "19", "22"}
def _information_mixite(db, idu: str, name, attrs) -> dict:
    """Décision C6-D3 (30/11/2026) — la prescription 37 chiffrée (Le Port : « 100% logements libres et
    intermédiaires ») n'est PAS une contrainte pour un promoteur privé : INFORMATION neutre, avec l'article
    du règlement qui la porte (article 3 de la zone de la parcelle ; repli : premier article qui la cite)."""
    import re as _re
    a = attrs or {}
    lib = " ".join(str(x) for x in (a.get("libelle") or name,) if x).strip()
    lib = _re.sub(r"(\d+)\s*%", r"\1 %", lib)
    texte = f"Mixité sociale : {lib}"
    if _re.search(r"\b100\s*%\s*logements? libres", lib, _re.I):
        texte += " (pas de logement social à prévoir)"
    art = None
    try:
        with db.begin_nested():
            zone = db.execute(text("SELECT zone_lib FROM parcel_zone_plu WHERE idu = :i"), {"i": idu}).scalar()
            rows = db.execute(text(
                "SELECT zone, article_ref, page_pdf, document FROM plu_reglement_extrait "
                "WHERE insee = :insee AND texte_verbatim ILIKE '%logements libres et interm%' "
                "AND article_ref ~* '^article [a-z0-9]+ 3$' ORDER BY page_pdf"), {"insee": idu[:5]}).all()
        art = next((r for r in rows if zone and (r[0] or "").lower() == zone.lower()), rows[0] if rows else None)
    except Exception:  # noqa: BLE001 — la référence d'article ne bloque jamais l'outil
        art = None
    return {"categorie": "Mixité sociale", "texte": texte,
            "article": art[1] if art else None, "page": art[2] if art else None,
            "document": art[3] if art else None}


def _programme_impose(name, attrs) -> bool:
    """CORRECTION-6.G (G2) — la prescription porte-t-elle un programme de logements imposé ?"""
    import re as _re
    a = attrs or {}
    txt = " ".join(str(x) for x in (name, a.get("libelle"), a.get("txt"), a.get("libelong")) if x)
    return bool(_re.search(r"\blogements?\b", txt, _re.I) and _re.search(r"\d+\s*%", txt))


# Effet client des typepsc élargis (justif. constructibilité). 01/05 gardent leur libellé dédié.
_PRESCRIPTION_LABEL = {
    "08": "Terrain cultivé/planté à protéger (art. L151-23) — préservation imposée, constructibilité très restreinte",
    "15": "Règle d'implantation / bande de recul portée au règlement graphique — recul à respecter",
    "17": "Clause de logements aidés (mixité sociale, art. L151-15) — part de logements sociaux imposée au programme",
    "18": "Secteur d'orientations d'aménagement (OAP) — le projet doit être compatible avec l'OAP (à consulter)",
    "19": "Secteur protégé (richesse du sol/sous-sol) — constructibilité restreinte",
    "22": "Linéaire commercial/services obligatoire — rez-de-chaussée affecté (usage imposé)",
}

# Codes SUP normalisés (Géoportail de l'urbanisme) → effet concret.
# audit-risques : ac3/el10/pm2 sortaient bruts (« SUP xxx ») → mappés ici. Sens confirmé sur la donnée
# et le code d'ingestion : el10 = Parc national de La Réunion (sup_gpu.py/etage1.py) ; pm2 = installations
# classées / stockage de déchets ICPE (noms « Stockage_dechets… », layers_ingest.py:316) ; ac3 = réserves
# naturelles (Marine de La Réunion, Étang de Saint-Paul). Vérifié : plus AUCUN sous-type présent en base
# (ac1/ac2/ac3/ac4/el10/pm1/pm2/pm3) ne manque au mapping.
_SUP = {
    "pm1": "Risques naturels (PPR) — prescriptions constructives", "pm3": "Risques technologiques (PPRT)",
    "pm2": "Installation classée / stockage de déchets (ICPE) — périmètre de servitude",
    "ac1": "Abords de Monument historique — avis ABF", "ac2": "Site classé/inscrit — autorisation spéciale",
    "ac3": "Réserve naturelle — protection réglementaire (autorisation spéciale)",
    "ac4": "ZPPAUP/AVAP — prescriptions patrimoniales",
    "el10": "Parc national — réglementation (cœur / aire d'adhésion)",
    "i4": "Ligne électrique — surplomb/ancrage", "i3": "Canalisation de gaz — bande de servitude",
    "i1": "Canalisation d'hydrocarbures", "as1": "Captage d'eau potable — périmètre de protection",
    "el3": "Halage / marchepied (cours d'eau)", "el7": "Alignement de voirie",
    "t1": "Voie ferrée — servitude ferroviaire", "pt1": "Télécoms — protection réception",
    "pt2": "Télécoms — protection contre obstacles", "pt3": "Télécoms — réseaux",
    "int1": "Cimetière — périmètre", "a4": "Cours d'eau non domanial — entretien",
}

_SOL_POLLUE = {"sis": "Secteur d'Information sur les Sols (SIS) — étude de sols obligatoire",
               "casias": "Ancien site industriel (CASIAS)", "instruction": "Site en cours d'instruction"}

# Contraintes attendues mais NON ingérées / partiellement couvertes — À DIRE, jamais un « RAS »
# silencieux (M137-T : liste étendue à tout ce que l'audit a trouvé). Bloc servi à l'entrée
# « une parcelle » ET reporté sur l'entrée « un lot » (outil Risques) — c'est le point critique.
# LOT3 (OUTILS-FINALE) — vérité passée au crible :
#  · RNIC RETIRÉ de la liste : le registre EST ingéré (rnic_coproprietes, 2 220 copropriétés) ET
#    surfacé en fiche (CoproprietesBlock, M125-2). L'annoncer « non couvert » était FAUX (péremption).
#  · SUP : chiffre honnête — 417 SUP ingérées, 8 familles réellement présentes (pm1/pm2/pm3/ac1/ac2/
#    ac3/ac4/el10, toutes décodées). L'ancien « ~17 familles » ne correspondait ni au mapping ni à la base.
NON_COUVERT = [
    # RECETTE-3 (T5) — le PEB était ici (couche vide à M137-T) ; il est désormais INGÉRÉ et
    # surfacé comme servitude (kind `peb`), donc retiré des « non couverts ».
    # RETOUCHES-1129 (D n° 50) — mêmes trois manques, dits sans jargon interne (« ingérée », « GPU »,
    # décompte des SUP) : c'est la seule liste « Non couvert » de l'écran Pièges et risques.
    "Procédures PLU en cours (révision, élaboration) : voir l'outil PLU, non reprises ici",
    "Canalisations de transport de matières dangereuses (gaz, hydrocarbures, dont les oléoducs du Port et "
    "de Sainte-Marie) : non contrôlées",
    "Servitudes d'utilité publique non publiées au Géoportail de l'urbanisme : non vues, le certificat "
    "d'urbanisme fait foi",
]
_NON_COUVERT = NON_COUVERT   # rétro-compat (tests + anciens imports)

# OUTILS-P0-1 (#2) — FAMILLES & ÉTATS. Chaque famille de contraintes prend UN état parmi QUATRE, et
# jamais un « vérifié » sans preuve de couverture :
#   • CONTRAINTE  — une contrainte de la famille intersecte la parcelle (remontée dans `items`) ;
#   • CLAIR       — « Aucune intersection détectée » : la famille a été interrogée ET sa source COUVRE
#                   de façon DÉMONTRÉE la zone de la parcelle (au moins une couche de la famille est
#                   ingérée pour la COMMUNE de la parcelle — métadonnée `spatial_layers.commune`) ;
#   • INCONNU     — « Couverture inconnue » : rien ne remonte mais on ne peut pas démontrer que la
#                   source couvre cette zone (zone blanche / couche non ingérée sur cette commune) ;
#   • INDISPONIBLE— « Lecture indisponible » : la lecture de la famille a échoué (ex. radar PLU en panne).
# Avant, une famille était « vérifiée » dès qu'AUCUNE contrainte ne la nommait — si bien que
# `familles_verifiees([])` déclarait les DIX familles « vérifiées » sur une parcelle où RIEN n'avait été
# prouvé couvert. Désormais, sans preuve de couverture, une famille muette est « Couverture inconnue ».
ETAT_CONTRAINTE = "contrainte"
ETAT_CLAIR = "aucune_intersection"
ETAT_INCONNU = "couverture_inconnue"
ETAT_INDISPONIBLE = "lecture_indisponible"
#: PROD-URGENT-1206 — la couche de la famille est VIDE en base (0 ligne) : « Donnée indisponible ».
#: Prime sur « aucune intersection » ET sur « couverture inconnue » : une table vide ne prouve rien.
ETAT_DONNEE_INDISPONIBLE = "donnee_indisponible"

# Une entrée par couche réellement interrogée. CASIAS et SIS ont le même kind
# mais documentent des inventaires différents.
_CONTROLES = {
    **_KINDS,
    "bruit_route": "Bruit routier", "peb": "Bruit aéroportuaire",
    "dpu": "Préemption", "ppr": "Zonage PPR réglementaire", "georisque_alea": "Aléas naturels",
    "sol_pollue:casias": "Anciens sites industriels (CASIAS)",
    "sol_pollue:sis": "Secteurs d’information sur les sols (SIS)",
    "sol_pollue:instruction": "Sites pollués en instruction",
}
_CONTROLES.pop("sol_pollue")
for _k in _SANS_CONTROLE_ABSENCE:
    _CONTROLES.pop(_k, None)


def _controle(kind: str, subtype: str | None) -> str:
    return f"{kind}:{subtype}" if kind == "sol_pollue" else kind


def etats_familles(items: list[dict], couvertes: set[str] | None = None,
                   indisponibles: tuple[str, ...] | set[str] = (),
                   kinds_vides: tuple[str, ...] | set[str] = ()) -> list[dict]:
    """État (un parmi quatre) de chaque famille examinée sur la parcelle. PUR — pas de DB.

    `couvertes` : familles dont la source couvre DÉMONTRÉMENT la commune (cf. `couverture_familles`).
    `indisponibles` : familles dont la lecture a échoué. Priorité : indisponible > contrainte > clair >
    inconnu. Sans preuve de couverture (`couvertes` vide), une famille muette est « Couverture inconnue ».
    `kinds_vides` (PROD-URGENT-1206) : kinds `spatial_layers` à 0 ligne → « Donnée indisponible »."""
    couvertes = couvertes or set()
    indispo = set(indisponibles)
    vides = set(kinds_vides)
    detectes = {i.get("controle") for i in items}
    out: list[dict] = []
    for cle, fam in _CONTROLES.items():
        if fam in indispo:
            etat = ETAT_INDISPONIBLE
        elif cle.split(":")[0] in vides:
            etat = ETAT_DONNEE_INDISPONIBLE
        elif cle in detectes:
            etat = ETAT_CONTRAINTE
        elif fam in couvertes:
            etat = ETAT_CLAIR
        else:
            etat = ETAT_INCONNU
        out.append({"famille": fam, "etat": etat})
    return out


#: COUVERTURE-24 lot 1 — la couverture d'une famille sur la commune est lue au REGISTRE de couverture
#: (`labuse.couverture`, calculé depuis la base : objets présents sur le territoire de la commune, ou
#: inventaire publié d'un seul tenant pour l'île). Fin de la liste « île entière » écrite à la main
#: (RETOUCHES-1129) : elle déclarait les ZONES HUMIDES couvertes partout alors que les inventaires DEAL
#: sont faits PAR SECTEURS (l'île n'est pas entièrement inventoriée) — une parcelle hors inventaire
#: recevait « aucune intersection détectée ». Elle est désormais « couverture inconnue ».


def couverture_familles(db: Session, commune: str | None) -> set[str]:
    """Familles de l'outil dont la source couvre DÉMONTRÉMENT la commune (registre de couverture)."""
    from .. import couverture
    if not commune:
        return set()
    try:
        with db.begin_nested():
            return {fam for fam in set(_CONTROLES.values())
                    if (cle := couverture.CONTROLE_FAMILLE.get(fam)) and couverture.couvre(db, cle, commune)}
    except SQLAlchemyError:
        log.warning("Couverture des sources indisponible pour %s", commune, exc_info=True)
        return set()


def familles_verifiees(items: list[dict], couvertes: set[str] | None = None) -> list[str]:
    """RÉTRO-COMPAT — familles « Aucune intersection détectée » : examinées ET dont la source couvre la
    commune de façon démontrée. Sans preuve de couverture (`couvertes` vide/omis), AUCUNE famille n'est
    « vérifiée » → `familles_verifiees([])` ne renvoie plus les dix familles (OUTILS-P0-1 #2)."""
    return [e["famille"] for e in etats_familles(items, couvertes) if e["etat"] == ETAT_CLAIR]


def kinds_vides(db: Session) -> set[str]:
    """PROD-URGENT-1206 — kinds de `_KINDS` sans AUCUNE ligne dans `spatial_layers` (couche jamais
    chargée sur ce serveur). Lecture en échec → ensemble vide (les autres garde-fous s'appliquent)."""
    kinds = sorted(_KINDS)
    try:
        with db.begin_nested():
            presents = {r[0] for r in db.execute(text(
                "SELECT k FROM unnest(CAST(:k AS text[])) AS k "
                "WHERE EXISTS (SELECT 1 FROM spatial_layers s WHERE s.kind = k)"), {"k": kinds})}
    except SQLAlchemyError:
        log.warning("comptage des couches vides impossible", exc_info=True)
        return set()
    return set(kinds) - presents


def get_db():
    from .app import get_db as _g
    yield from _g()


def _nom_monument(name: str | None, attrs: dict | None) -> str:
    """Nom du monument tel que la base Mérimée le donne (dénomination de l'édifice), avec sa commune, sa
    protection et sa référence : « église (Sainte-Marie, inscrit MH, réf. Mérimée PA97400117) ». La
    dénomination seule (« maison ») ne suffit pas à distinguer deux monuments d'une même commune."""
    a = attrs or {}
    nom = (a.get("denomination") or name or "monument historique").strip()
    precisions = [x for x in (a.get("commune_source"), a.get("protection"),
                              f"réf. Mérimée {a['reference']}" if a.get("reference") else None) if x]
    return f"{nom} ({', '.join(precisions)})" if precisions else nom


#: Au-delà de ce nombre, les monuments suivants sont comptés (« et 9 autres ») et non nommés.
ABF_MONUMENTS_NOMMES = 3


def effet_abords_probables(monuments: list[tuple[str | None, dict | None]]) -> str:
    """UNE ligne pour tous les tampons de 500 m qui touchent la parcelle, monuments du plus proche au plus
    loin (l'appelant trie). PUR — testable sans base. `monuments` : [(name, attrs)] de la couche `abf`."""
    noms = [_nom_monument(n, a) for n, a in monuments]
    if len(noms) == 1:
        return f"{ABF_ABORDS_PROBABLES} — {noms[0]}"
    cites = " ; ".join(noms[:ABF_MONUMENTS_NOMMES])
    reste = len(noms) - ABF_MONUMENTS_NOMMES
    suite = f" et {reste} autre{'s' if reste > 1 else ''}" if reste > 0 else ""
    return f"{ABF_ABORDS_PROBABLES} — {len(noms)} monuments : {cites}{suite}"


def _detail(kind: str, subtype: str | None, name: str | None, attrs: dict | None) -> str:
    st = (subtype or "").lower()
    if kind == "sup":
        base = _SUP.get(st, f"SUP {subtype or '?'}")
        typeass = (attrs or {}).get("typeass")
        return f"{base}" + (f" — {typeass}" if typeass else "")
    if kind == "sol_pollue":
        return _SOL_POLLUE.get(st, name or "site répertorié")
    if kind == "abf":
        return f"{ABF_ABORDS_PROBABLES} — {_nom_monument(name, attrs)}"
    if kind == "zonage_assainissement":   # (déjà filtré au non-collectif en amont)
        return "Dispositif individuel à prévoir (coût à anticiper au budget)"
    if kind == "bruit_route":
        # EXPORTS-FIX-4 (§4) — jamais « catégorie 2 » seul : on dit ce que c'est.
        return (f"Classement sonore des voies — catégorie {st.removeprefix('cat')} (isolement acoustique renforcé)"
                if st else (name or "voie classée (bruit)"))
    if kind == "znieff":
        # distingue type I / type II : ils ne pèsent pas pareil en instruction.
        t = subtype or "ZNIEFF"
        return (f"{t} — {name} : contrainte environnementale (études d'impact renforcées, risque de "
                f"recours) ; n'interdit pas de construire" if name else t)
    # COUVERTURE-24 — autres droits de préemption (libellés SAFER : décision Vic 01/12/2026, module unique).
    if kind == "safer_preemption":
        from .. import preemption_safer as _S
        return f"{_S.LIBELLE} — {_S.RESERVE} ({_S.BASE_LEGALE})"
    if kind == "zad":
        return ("Zone d'aménagement différé" + (f" — {name}" if name and "ZAD" not in name.upper() else "")
                + " : le titulaire peut préempter à la vente (DIA)")
    if kind == "ens_preemption":
        return ("Zone de préemption des espaces naturels sensibles (Département) : préemption possible à la "
                "vente" + (f" — {name}" if name else ""))
    if kind == "cdl_intervention":
        return ("Périmètre d'intervention du Conservatoire du littoral" + (f" — {name}" if name else "")
                + " : le Conservatoire peut y acquérir des terrains (amiable, préemption déléguée ou expropriation)")
    # RECETTE-3 (T5) — les six couches rajoutées.
    if kind == "dpu":
        renforce = "renforcé" in st or st == "dpu_renforce"
        return ("Droit de préemption urbain renforcé — la commune peut se substituer à l'acquéreur (bien "
                "et fonds de commerce)" if renforce else
                "Droit de préemption urbain — la commune peut se substituer à l'acquéreur à la vente")
    if kind == "dpf":
        return (f"Domaine public fluvial — {name} : marge de recul imposée le long du cours d'eau/plan d'eau"
                if name else "Domaine public fluvial — marge de recul imposée (ravine / cours d'eau)")
    if kind == "zone_humide":
        return (f"Zone humide — {name} : remblai, drainage et construction fortement encadrés (loi sur l'eau)"
                if name else "Zone humide — remblai, drainage et construction fortement encadrés")
    if kind == "ens":
        return (f"Espace naturel protégé — {name} : réglementation spécifique (autorisation requise)"
                if name else "Espace naturel protégé — réglementation spécifique")
    if kind == "plu_gpu_prescription":
        lib = (attrs or {}).get("libelle") or name
        if st == "01":
            return "Espace boisé classé (EBC) — inconstructible, coupe et abattage soumis à autorisation"
        if st == "05":
            # COCORICO-3 lot 2 — numéro (attrs->txt) + libellé composé, même lecture que la fiche
            # et le Dossier. Objet manquant DIT (jamais de bénéficiaire inventé).
            from ..emplacement_reserve import afficher as _er_afficher, est_er as _est_er
            if _est_er(lib, (attrs or {}).get("txt")):
                vue = _er_afficher(lib, (attrs or {}).get("txt"))
                return (f"{vue['libelle']} (terrain grevé au bénéfice d'un tiers public — "
                        "préemption/expropriation)") if vue["objet_absent"] else vue["libelle"]
        if st in _PRESCRIPTION_LABEL:
            base = _PRESCRIPTION_LABEL[st]
            return f"{base} — « {lib} »" if lib and lib.lower() not in base.lower() else base
        return lib or "Prescription PLU"
    if kind == "mesures_compensatoires":
        a = attrs or {}
        projet = a.get("projet") or name
        mesure = a.get("type_mesure") or a.get("classe")
        base = ("Mesure compensatoire biodiversité (séquence ERC) — gestion écologique imposée à un "
                "maître d'ouvrage ; encadre fortement l'usage du sol")
        det = " · ".join([x for x in (projet, mesure) if x])
        return f"{base} — {det}" if det else base
    if kind == "peb":
        z = ((attrs or {}).get("zone") or subtype or "").upper()
        return (f"Zone {z} du plan d'exposition au bruit (aéroport) — isolation acoustique obligatoire, "
                "constructibilité restreinte" if z else
                "Plan d'exposition au bruit (aéroport) — constructibilité restreinte")
    return name or subtype or "parcelle concernée"


AVERTISSEMENT = ("Lecture des couches déjà ingérées — sourcée et datée. L'absence d'une servitude ici "
                 "ne vaut pas absence réelle (couches non exhaustives) ; vérifiez le certificat d'urbanisme.")

# PIEGES-RISQUES-2 (Lot B, É2) — RISQUE GRADUÉ lu EN DIRECT : zonage PPR DEAL (rouge INTERDICTION /
# bleu PRESCRIPTION) + aléas Géorisques par niveau. Jusqu'ici le mode « une parcelle » ne voyait le
# PPR que par l'ASSIETTE SUP `pm1` (périmètre, sans zonage interne) — la carte et la fiche §Pièges &
# risques, elles, montrent le zonage rouge/bleu et le niveau d'aléa. On lit donc les mêmes couches
# (`ppr`, `georisque_alea`) avec le % de la parcelle touché (ST_Union), la source DEAL et le millésime.
# Miroir des seuils/libellés de la cascade `risques` (RisquesLayer + arbitrage M73), mais 100 % lecture.
_CAT_RISQUE = "Risque naturel (PPR / aléa)"
_NIVEAU_RANK = {"negligeable": 0, "tres_eleve": 6, "faible": 1, "moyen": 3, "modere": 3, "modéré": 3, "eleve": 4, "élevé": 4,
                "fort": 5, "tres_fort": 6, "très fort": 6}


def _risque_seuils(db_unused=None) -> tuple[float, float, float]:
    """Seuils PPR rouge (marginal / exclusion / couverture minimale bleue) LUS DE LA CONFIG partagée
    `cascade_rules.yaml` (couche `risques`) — mêmes valeurs que le moteur, jamais réécrites en dur."""
    try:
        from ..config import cascade_rules
        for l in (cascade_rules().get("layers") or []):
            if l.get("name") == "risques":
                p = l.get("params") or {}
                return (float(p.get("ppr_red_marginal_pct", 2)), float(p.get("ppr_red_exclude_pct", 50)),
                        float(p.get("min_coverage_pct", 10)))
    except Exception:  # noqa: BLE001 — config absente (tests) → valeurs de doctrine
        pass
    return (2.0, 50.0, 10.0)


def _risque_fr(s: str | None) -> str:
    """Nom FR d'un (ou plusieurs) risque(s) PPR agrégé(s) — passe-plat des libellés DEAL techniques."""
    if not s:
        return "risque naturel"
    d = (s.replace("INONDATION_MOUVEMENT_DE_TERRAIN", "inondation et mouvement de terrain")
          .replace("INONDATION+MOUVEMENTS_DE_TERRAIN", "inondation et mouvements de terrain")
          .replace("MOUVEMENT_DE_TERRAIN", "mouvement de terrain")
          .replace("_", " ").lower())
    return d


def _clean_risque(detail: str) -> str:
    """Nettoyage client des libellés techniques (miroir de risques_arbitrage.libelle_client_detail)."""
    try:
        from .risques_arbitrage import libelle_client_detail
        return libelle_client_detail(detail) or detail
    except Exception:  # noqa: BLE001
        return detail


def _part_affichee(pct: float) -> str:
    """Part de parcelle affichée : UNE décimale au plus, virgule (décision Vic 01/12/2026 : « 17,8 % », plus
    jamais « 17.7907176966909 % » ni un entier qui cache 0,4 %). Bords : jamais « 0 » pour une présence,
    jamais « 100 » pour une parcelle qui n'est pas entièrement couverte."""
    pct = float(pct or 0)
    if 0 < pct < 0.05:
        return "moins de 0,1"
    if 99.95 <= pct < 100:
        return "plus de 99,9"
    return part_fr(pct)


def part_fr(pct: float | None) -> str:
    """17.79 → « 17,8 » ; 100.0 → « 100 » (une décimale au plus, virgule française)."""
    if pct is None:
        return "—"
    s = f"{round(float(pct), 1):.1f}".replace(".", ",")
    return s[:-2] if s.endswith(",0") else s


def _ppr_ligne(couleur: str, risques: str, pct: float, *, entiere: bool | None = None) -> dict:
    """Ligne d'affichage d'une zone PPR à partir de sa couleur (`labuse_ppr_couleur` : rouge/bleu/autre),
    du risque et du % de la parcelle touché. PUR (pas de DB) → testable.

    OUTILS-P0-1 (#2) — un code PPR NON RECONNU (couleur 'autre') ne s'affiche PLUS « partie
    inconstructible » : il devient « Zonage PPR non classé, à vérifier ». L'HYPOTHÈSE PRUDENTE du calcul
    (la part non classée est retranchée de l'assiette, comme le rouge — cf. ppr.est_interdit) RESTE, mais
    elle est DITE comme une hypothèse, pas assénée comme un fait. Le rouge RÉGLEMENTAIRE (INTERDICTION)
    garde « partie INCONSTRUCTIBLE » (fait opposable, C. env. L562-1)."""
    total = pct == 100 if entiere is None else entiere
    part = _part_affichee(pct)
    if total:
        part = "100"
    elif pct >= 100:
        part = "plus de 99"
    if couleur == "bleu":
        lib = (f"PPR {risques} — zone bleue sur {part} % de la parcelle : constructible SOUS "
               f"PRESCRIPTIONS, à confirmer au règlement du PPR.")
        return {"nature": "PPR — zone bleue", "niveau": "bleu", "statut": "prescription", "libelle": lib, "redhibitoire": False}
    if couleur == "autre":
        lib = (f"Zonage PPR non classé, à vérifier — zone au code PPR non reconnu sur {part} % de la "
               f"parcelle (risque : {risques}). Par prudence, le calcul la retranche de l'assiette "
               f"constructible (hypothèse) ; classement à confirmer au règlement du PPR / en mairie.")
        return {"nature": "PPR — zonage non classé", "niveau": "autre", "statut": "a_verifier", "libelle": lib, "redhibitoire": True}
    # rouge RÉGLEMENTAIRE (INTERDICTION)
    hors = max(0, 100 - pct)
    # OUTILS-LOT-4 bis (pt 2) — 100 % rouge : « parcelle ENTIÈREMENT INCONSTRUCTIBLE » (il n'y a pas de
    # « partie » constructible) ; en dessous de 100 %, « partie INCONSTRUCTIBLE » (inchangé).
    inconstructible = "parcelle entièrement INCONSTRUCTIBLE" if total else "partie INCONSTRUCTIBLE"
    # OUTILS-LOT-4 bis (pt 3) — trait d'union INSÉCABLE (U+2011) dans le numéro d'article : « L562‑1 »
    # ne se coupe jamais en « L562- / 1 » en fin de ligne.
    lib = (f"PPR {risques} — zone rouge sur {part} % de la parcelle : {inconstructible} "
           f"(interdiction, C. env. L562‑1), quelle que soit la surface.")
    # OUTILS-LOT-4 (pt 4) — quand TOUTE la parcelle est en zone rouge (pct = 100 → hors = 0), on ne
    # colle pas « Partie hors zone rouge (0 %) : constructible » : il n'y a pas de partie hors rouge.
    if not total:
        # EXPORTS-FIX-3 LOT 3 (#3) — ne pas DIRE « constructible » : la partie hors zone rouge reste
        # SOUMISE AUX RÈGLES DE SA ZONE — en zone A/N, elle n'est pas constructible pour autant (le PPR
        # retire une interdiction, il n'ajoute pas un droit à bâtir). Faute : BI0351 (zone N) laissait
        # entendre que les 69 % hors rouge étaient constructibles.
        lib += (f" Partie hors zone rouge ({_part_affichee(hors) if hors > 0 else 'moins de 1'} %) : soumise aux règles d'urbanisme de sa zone "
                f"(le PPR n'y ajoute pas de droit à bâtir ; en zone A/N elle reste non constructible), "
                f"à confirmer au règlement du PPR et au PLU.")
    return {"nature": "PPR — zone rouge", "niveau": "rouge", "statut": "rouge_total" if total else "rouge_partiel",
            "libelle": lib, "redhibitoire": True}


def _table_aleas(db: Session) -> str:
    """VITESSE-PROD-1 — la source des requêtes d'intersection d'`aleas_parcelle` : `tuyau_subdivise`
    (morceaux ≤ 256 sommets, index GiST) quand elle existe AVEC `data_source_id` (build postérieur à
    VITESSE-PROD-1), sinon `spatial_layers` (chemin historique). Pourquoi : les PPR DEAL sont des
    méga-polygones (millions de sommets) → `ST_Intersection` exacte = 1,75 s PAR requête, deux fois
    par fiche (mesuré, 66 % du temps de la fiche). La subdivision est une PARTITION de la même
    géométrie (dédoublonnée en amont par le build, union identique) : l'union des intersections par
    morceau = l'intersection d'origine → MÊMES %, mêmes groupes, mêmes millésimes (égalité vérifiée
    sur échantillon au rapport VITESSE-PROD-1), en ~30 ms."""
    try:
        if db.execute(text("SELECT to_regclass('tuyau_subdivise')")).scalar() is None:
            return "spatial_layers"
        ok = db.execute(text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'tuyau_subdivise' AND column_name = 'data_source_id'")).scalar()
        return "tuyau_subdivise" if ok else "spatial_layers"
    except Exception:  # noqa: BLE001 — jamais une 500 pour un choix de table
        db.rollback()
        return "spatial_layers"


def aleas_parcelle(db: Session, idu: str, *, carte: bool = False) -> list[dict]:
    """PIEGES-RISQUES-2 (Lot B/C) — PPR zoné (rouge/bleu) + aléas par niveau, EN DIRECT, avec le % de la
    parcelle touché. Point de vérité partagé : `contraintes_parcelle` en fait des lignes plates (outil)
    et la fiche §Pièges & risques en fait son bloc « aléas ». L'assiette SUP PM1 du PPR reste servie à
    part (catégorie SUP). Retourne `[{nature, niveau, part_pct, libelle, redhibitoire, source, millesime}]`.

    VITESSE-PROD-1 — mémo PAR SESSION (db.info) : la fiche appelle cette fonction DEUX fois par requête
    (_aleas_block §risques + contraintes_parcelle §pièges) → le second appel resservait les mêmes 1,75 s.
    Portée = la session de LA requête (jamais partagé, jamais périmé)."""
    memo = db.info.setdefault("_aleas_parcelle_memo", {})
    if (idu, carte) in memo:
        return memo[idu, carte]
    srctable = _table_aleas(db)
    out: list[dict] = []
    intersection = "ST_Union(ST_Intersection(sl.geom_2975, p.g))"
    carte_sql = (f"ST_AsGeoJSON(ST_Transform({intersection},4326),9)::json AS geometry,"
                 " array_remove(array_agg(DISTINCT sl.attrs->>'urlreg'),NULL) AS urls,"
                 if carte else "")
    plans_sql = ("""array_agg(DISTINCT concat_ws('|', sl.attrs->>'code_insee',
                      sl.attrs->>'document', sl.attrs->>'approbation'))
                      FILTER (WHERE ST_Area(ST_Intersection(sl.geom_2975,p.g)) > 0) AS plans,"""
                 if carte else "")
    # ── PPR zoné — CLASSIFICATION UNIQUE PPR-UNIQUE-1 (`labuse_ppr_couleur`) ───────────────────────
    # TROIS groupes DISTINCTS (OUTILS-P0-1 #2) : rouge (INTERDICTION), bleu (PRESCRIPTION), autre (code
    # non reconnu — p.ex. le `subtype='i'` de Saint-Philippe). L'« autre » n'est PLUS fondu dans le
    # rouge : il reste retranché de l'assiette par prudence (`ppr.est_interdit` : rouge ∪ autre), mais il
    # s'AFFICHE « Zonage PPR non classé, à vérifier » — l'hypothèse prudente du calcul, dite comme telle,
    # au lieu d'un « partie inconstructible » asséné. % = union sur la parcelle, une ligne par couleur.
    for r in db.execute(text(
        f"""WITH p AS (SELECT geom_2975 g, ST_Area(geom_2975) a FROM parcels WHERE idu = :idu)
           SELECT labuse_ppr_couleur(sl.subtype, sl.attrs) AS couleur,
                  ST_Covers({intersection}, (SELECT g FROM p)) AS entiere,
                  string_agg(DISTINCT sl.attrs->>'risque', ', ') AS risques,
                  100 * ST_Area({intersection}) / NULLIF(min(p.a), 0) AS pct,
                  {carte_sql} {plans_sql}
                  max(ds.name) AS source,
                  max(ds.source_millesime) AS source_millesime, max(ds.source_horizon_at) AS source_horizon_at,
                  max(COALESCE(ds.last_sync_at, ds.updated_at)::date)::text AS ingere_le
           FROM {srctable} sl CROSS JOIN p LEFT JOIN data_sources ds ON ds.id = sl.data_source_id
           WHERE sl.kind = 'ppr' AND sl.geom_2975 IS NOT NULL AND ST_Intersects(sl.geom_2975, p.g)
           GROUP BY labuse_ppr_couleur(sl.subtype, sl.attrs) ORDER BY 1 DESC"""), {"idu": idu}).mappings().all():
        pct = r["pct"] or 0
        if pct <= 0:   # contact de bord, sans surface commune
            continue
        # RETOUCHES-1 point 7 — libellé daté nommé selon sa provenance : « millésime <X> » si publié
        # en amont (source_millesime), sinon « au JJ/MM/AAAA » (repli d'ingestion, DOCS-1 : jamais « ingéré le »).
        mill = _date_source(r["source_millesime"], source_horizon_at=r["source_horizon_at"], ingere_le=r["ingere_le"])
        lig = _ppr_ligne(r["couleur"], _risque_fr(r["risques"]), pct, entiere=r["entiere"])
        actions = {}
        if carte:
            catalogue = load_yaml_config("reglements_ppr")
            urls = [*(r["urls"] or []), *(catalogue.get(plan) for plan in r["plans"] or [])]
            actions = {"geometry": r["geometry"], "urls": _documents(urls)}
        out.append({"nature": lig["nature"], "niveau": lig["niveau"], "part_pct": round(float(pct), 1),
                    "statut": lig["statut"],
                    **actions,
                    "libelle": _clean_risque(lig["libelle"]), "redhibitoire": lig["redhibitoire"],
                    "source": r["source"] or "DEAL Réunion", "millesime": mill})
    # ── Aléas Géorisques : TOUS les niveaux par type, chacun avec sa part (PPR-UNIQUE-1, A-007/D-033 :
    #    plus de « meilleur niveau seul » — « fort ~3 % » masquait une exposition totale). Triés par
    #    type puis par niveau décroissant.
    aleas_par_type: dict[str, list[dict]] = {}
    # CAPACITE-1 (E3) — pour CHAQUE niveau d'aléa, on MESURE son recouvrement géométrique avec la zone
    # rouge/bleue du PPR (intersection sur la parcelle), pas un simple cumul de pourcentages : « en
    # zone »/« hors zone » se déduit de `pct_rouge`/`pct_bleue` (BI0351 : fort+moyen dans le rouge,
    # faible 0 %). Les CTE `rouge`/`bleue` unionnent la zone PPR de la couleur ∩ parcelle.
    for a in db.execute(text(
        f"""WITH p AS (SELECT geom_2975 g, ST_Area(geom_2975) a FROM parcels WHERE idu = :idu),
                rouge AS (SELECT ST_Union(ST_Intersection(z.geom_2975, p.g)) gr
                          FROM {srctable} z CROSS JOIN p
                          WHERE z.kind='ppr' AND z.geom_2975 IS NOT NULL
                            AND labuse_ppr_couleur(z.subtype, z.attrs)='rouge'
                            AND ST_Intersects(z.geom_2975, p.g)),
                bleue AS (SELECT ST_Union(ST_Intersection(z.geom_2975, p.g)) gb
                          FROM {srctable} z CROSS JOIN p
                          WHERE z.kind='ppr' AND z.geom_2975 IS NOT NULL
                            AND labuse_ppr_couleur(z.subtype, z.attrs)='bleu'
                            AND ST_Intersects(z.geom_2975, p.g))
           SELECT COALESCE(sl.attrs->>'type', sl.subtype) AS type, lower(sl.attrs->>'niveau') AS niveau,
                  array_remove(array_agg(DISTINCT NULLIF(sl.attrs->>'document','')),NULL) AS documents,
                  array_remove(array_agg(DISTINCT NULLIF(sl.attrs->>'date_pac','')),NULL) AS dates_pac,
                  100 * ST_Area({intersection}) / NULLIF(min(p.a), 0) AS pct,
                  {carte_sql}
                  round((100 * ST_Area(ST_Union(ST_Intersection(ST_Intersection(sl.geom_2975, p.g), (SELECT gr FROM rouge)))) / NULLIF(min(p.a), 0))::numeric)::int AS pct_rouge,
                  round((100 * ST_Area(ST_Union(ST_Intersection(ST_Intersection(sl.geom_2975, p.g), (SELECT gb FROM bleue)))) / NULLIF(min(p.a), 0))::numeric)::int AS pct_bleue,
                  max(ds.name) AS source,
                  max(ds.source_millesime) AS source_millesime, max(ds.source_horizon_at) AS source_horizon_at,
                  max(COALESCE(ds.last_sync_at, ds.updated_at)::date)::text AS ingere_le
           FROM {srctable} sl CROSS JOIN p LEFT JOIN data_sources ds ON ds.id = sl.data_source_id
           WHERE sl.kind = 'georisque_alea' AND sl.geom_2975 IS NOT NULL AND ST_Intersects(sl.geom_2975, p.g)
           GROUP BY 1, 2"""),
            {"idu": idu}).mappings().all():
        if (a["pct"] or 0) <= 0:   # intersection au bord → bruit
            continue
        typ = (a["type"] or "aléa").replace("submersion_marine_cc", "submersion marine (horizon 2100)")
        aleas_par_type.setdefault(typ, []).append(dict(a))
    for typ, niveaux in aleas_par_type.items():
        niveaux.sort(key=lambda a: _NIVEAU_RANK.get(a["niveau"] or "moyen", 3), reverse=True)
        total = sum(a["pct"] or 0 for a in niveaux if a["niveau"] != "negligeable")
        for a in niveaux:
            niveau = a["niveau"] or "moyen"
            pct = a["pct"] or 0
            mill = _date_source(a["source_millesime"], source_horizon_at=a["source_horizon_at"], ingere_le=a["ingere_le"])
            # exposition cumulée du type notée sur la ligne du niveau le plus fort (≥ 2 niveaux).
            cumul = f" — exposition totale au risque {typ} : {_part_affichee(min(total, 100))} % de la parcelle" \
                if (a is niveaux[0] and len(niveaux) > 1 and total > 0) else ""
            documents = " / ".join(sorted(d for d in (a.get("documents") or []) if d != "PAC"))
            # COUVERTURE-24 — la carte d'aléa est nommée POUR CE QU'ELLE EST : un porter-à-connaissance daté
            # (Saint-Denis : PAC DEAL du 26/11/2026), pas « PPR approuvés » (millésime de la source entière).
            dates = ", ".join(f"{d[8:10]}/{d[5:7]}/{d[0:4]}" if len(d) >= 10 and d[4] == "-" else d
                              for d in sorted(a.get("dates_pac") or []))
            provenance = "Carte d’aléa" + (f" (document {documents})" if documents else "")
            if dates:
                provenance += f" · porter à connaissance du {dates}"
                mill = f"porter à connaissance du {dates} (DEAL Réunion)"
            out.append({"nature": f"Aléa {typ}", "provenance_alea": provenance, "niveau": niveau,
                        "part_pct": round(float(pct), 1),
                        # CAPACITE-1 (E3) — recouvrement MESURÉ de ce niveau avec la zone rouge/bleue du PPR.
                        **({"geometry": a["geometry"], "urls": a["urls"]} if carte else {}),
                        "part_rouge_pct": a.get("pct_rouge"), "part_bleue_pct": a.get("pct_bleue"),
                        "libelle": _clean_risque(f"Aléa {typ} — niveau {niveau} sur {_part_affichee(pct)} % de la parcelle{cumul}. {provenance}."),
                        "redhibitoire": False,
                        "source": a["source"] or "DEAL Réunion / Géorisques", "millesime": mill})
    memo[idu, carte] = out
    return out


def _documents(urls) -> list[str]:
    documents = set()
    for url in urls:
        if not isinstance(url, str):
            continue
        try:
            parsed = urlsplit(url.strip())
            if parsed.scheme in ("http", "https") and parsed.hostname:
                documents.add(url.strip())
        except ValueError:
            continue
    return sorted(documents)


def contraintes_parcelle(db: Session, idu: str, *, carte: bool = False,
                         informations: list | None = None) -> list[dict]:
    """PIEGES-RISQUES-2 (Lot A) — FONCTION PARTAGÉE, point de vérité unique des contraintes dormantes
    d'UNE parcelle, lues EN DIRECT dans `spatial_layers`. Utilisée par les trois surfaces :
    l'endpoint « une parcelle » (`servitudes_invisibles`), l'outil « un lot » (`/modules/duediligence`,
    qui en fait l'UNION) et la fiche parcelle §Pièges & risques. Même source, même filtrage
    (assainissement → ANC seul ; prescriptions GPU → pièges fonciers seuls), mêmes libellés (`_detail`),
    même millésime par contrainte. Retourne `[{categorie, effet, source, date}]` trié par catégorie
    (`[]` si aucune). Ne vérifie PAS l'existence de la parcelle — l'appelant s'en charge."""
    geometrie = ("ST_AsGeoJSON(ST_Transform(ST_Intersection(sl.geom_2975, p.geom_2975),4326),9)::json AS geometry,"
                 if carte else "")
    rows = db.execute(text(
        f"""WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)
           SELECT sl.kind, sl.subtype, sl.name, sl.attrs, {geometrie}
                  CASE WHEN sl.kind = 'plu_gpu_prescription' THEN
                       ST_Area(ST_Intersection(sl.geom_2975, p.geom_2975)) / NULLIF(ST_Area(p.geom_2975), 0)
                  END AS part_parcelle,
                  CASE WHEN sl.kind = 'abf' THEN EXISTS (
                       SELECT 1 FROM spatial_layers pda
                       WHERE pda.kind = 'sup' AND lower(pda.subtype) = 'ac1' AND pda.geom_2975 IS NOT NULL
                         AND ST_Intersects(pda.geom_2975, ST_Centroid(sl.geom_2975)))
                  END AS abf_pda,
                  CASE WHEN sl.kind = 'abf' THEN EXISTS (
                       SELECT 1 FROM spatial_layers spr
                       WHERE spr.kind = 'sup' AND lower(spr.subtype) = 'ac4' AND spr.geom_2975 IS NOT NULL
                         AND ST_Intersects(spr.geom_2975, ST_PointOnSurface(p.geom_2975)))
                  END AS abf_spr,
                  CASE WHEN sl.kind = 'abf' THEN ST_Distance(ST_Centroid(sl.geom_2975), p.geom_2975)
                  END AS abf_distance_m,
                  ds.name AS source, ds.source_millesime, ds.source_horizon_at,
                  COALESCE(ds.last_sync_at, ds.updated_at)::date AS date_source
           FROM spatial_layers sl LEFT JOIN data_sources ds ON ds.id = sl.data_source_id, p
           WHERE sl.kind = ANY(:kinds) AND sl.geom_2975 IS NOT NULL
             AND ST_Intersects(sl.geom_2975, p.geom_2975)"""),
        {"idu": idu, "kinds": list(_KINDS)}).mappings().all()

    # PPR-UNIQUE-1 (D-036) — le PPR zoné live (rouge/bleu, via aleas_parcelle) remplace l'assiette SUP
    # `pm1` (« enveloppe des zonages PPR », périmètre sans couleur) : servi en plus, le même PPR
    # comptait deux fois (SUP + zonage). On lit les aléas D'ABORD ; si le PPR zoné est servi, on masque
    # la ligne SUP `pm1` redondante (les autres SUP — ac*/el10/pm2/pm3 — restent des contraintes réelles).
    aleas = aleas_parcelle(db, idu, carte=carte)
    ppr_zonal = any((a.get("nature") or "").startswith("PPR") for a in aleas)

    # dédup (kind, detail) — une SUP répétée (enveloppes gen1/gen2) = une ligne
    cache_plu: dict[str, list[str]] = {}

    def reglements_plu(idurba: str | None) -> list[str]:
        if not idurba:
            return []
        if idurba not in cache_plu:
            # Le catalogue documentaire est optionnel sur les bases partielles.
            if not db.scalar(text("SELECT to_regclass('plu_reglement_extrait')")):
                return []
            colonne_pdf = db.scalar(text("""
                SELECT EXISTS (SELECT 1 FROM pg_attribute
                    WHERE attrelid=to_regclass('plu_reglement_extrait') AND attname='pdf_url' AND NOT attisdropped)
            """))
            champ = "pdf_url" if colonne_pdf else "NULL::text"
            pieces = db.execute(text(f"""
                SELECT DISTINCT document, {champ} AS pdf, source_url
                FROM plu_reglement_extrait
                WHERE insee = :insee AND lower(idurba) = lower(:doc) AND document ILIKE '%reglement%'
            """), {"insee": idu[:5], "doc": idurba})
            urls = []
            for document, pdf, source in pieces:
                if not pdf:
                    if source and urlsplit(source).path.lower().endswith(".pdf"):
                        pdf = source
                    else:
                        catalogue = load_yaml_config("reglements_plu_par_document")
                        pdf = catalogue.get(f"{idurba.lower()}|{document}")
                urls.append(pdf)
            cache_plu[idurba] = _documents(urls)
        return cache_plu[idurba]

    seen, items = {}, []
    abf_rows: list = []   # abords probables : UNE ligne par parcelle, regroupée après la boucle
    informations = informations if informations is not None else []   # C6-D3 : rempli pour l'appelant
    for r in rows:
        if r["kind"] == "sup" and (r["subtype"] or "").lower() == "pm1" and ppr_zonal:
            continue
        # SOURCES-FIX-4 (11/12/2026) — un monument dont le vrai périmètre délimité des abords (SUP AC1)
        # est publié n'a plus d'abords « à 500 m » : le tampon approximatif cède la place à l'AC1 (servie
        # par le kind `sup` quand elle touche la parcelle ; hors PDA, la parcelle n'est pas aux abords).
        # Dans un site patrimonial remarquable (SUP AC4), le régime des abords ne s'applique pas (C. patr.
        # L621-30) : la ligne SPR suffit, le tampon serait un doublon trompeur.
        if r["kind"] == "abf":
            if not (r.get("abf_pda") or r.get("abf_spr")):
                abf_rows.append(r)
            continue
        # audit-risques — zonage d'assainissement : SEUL le non-collectif (ANC) est une vigilance ; le
        # collectif (raccordé) est le cas FAVORABLE et n'est JAMAIS une servitude (faux positif sur
        # 67 208 parcelles avant ce filtre). L'assainissement complet vit dans le bloc `anc` de la fiche.
        if r["kind"] == "zonage_assainissement" and (r["subtype"] or "").lower() != "anc":
            continue
        # RECETTE-3 (T5) — plu_gpu_prescription : seuls les typepsc « pièges fonciers » sont surfacés.
        if r["kind"] == "plu_gpu_prescription" and (r["subtype"] or "") not in _PRESCRIPTION_PIEGE:
            # CORRECTION-6.G (G2) puis décision C6-D3 (30/11/2026) — une prescription 37 chiffrée (Le Port
            # 97407000AS0029 : « 100% logements libres et intermédiaires ») est servie comme INFORMATION
            # neutre (`informations`), jamais comme contrainte ni « programme imposé ».
            if (r["subtype"] or "") == "37" and _programme_impose(r["name"], r["attrs"]):
                info = _information_mixite(db, idu, r["name"], r["attrs"])
                if all(i["texte"] != info["texte"] for i in informations):
                    informations.append(info)
            continue
        # FICHE-20-FIX-1 A3 — emplacement réservé : MÊME lecture que _dispositifs_block (fiche, Dossier) —
        # un ER qui ne fait que toucher le bord de la parcelle (< 0,1 % de sa surface) n'est pas retenu.
        if (r["kind"] == "plu_gpu_prescription" and (r["subtype"] or "") == "05"
                and float(r["part_parcelle"] or 0.0) * 100 < SEUIL_ER_PART_PCT):
            continue
        detail = _detail(r["kind"], r["subtype"], r["name"], r["attrs"])
        key = (r["kind"], detail)
        attrs = r["attrs"] or {}
        urls = _documents([attrs.get("urlreg"), attrs.get("arrete_pdf")])
        if carte and r["kind"] == "plu_gpu_prescription":
            urls = sorted(set(urls + reglements_plu(attrs.get("idurba"))))
        if key in seen:
            if carte:
                seen[key]["geometries"].append(r["geometry"])
                seen[key]["reglements"] = sorted(set(seen[key]["reglements"]) | set(urls))
            continue
        # RETOUCHES-1 point 7 — libellé daté nommé : « millésime <X> » si publié en amont
        # (data_sources.source_millesime), sinon « au JJ/MM/AAAA » (repli d'ingestion, DOCS-1 : jamais « ingéré le »).
        mill = _date_source(r["source_millesime"], source_horizon_at=r["source_horizon_at"],
                            ingere_le=r["date_source"])
        items.append({"categorie": _KINDS.get(r["kind"], r["kind"]), "effet": detail,
                      "source": r["source"] or "spatial_layers", "date": mill,
                      "controle": _controle(r["kind"], r["subtype"]),
                      "kind": r["kind"], "code": r["subtype"],   # FICHE-20-FIX-1 B8 — tri des pièges
                      **({"geometries": [r["geometry"]], "reglements": urls} if carte else {})})
        seen[key] = items[-1]

    if abf_rows:
        abf_rows.sort(key=lambda x: float(x.get("abf_distance_m") or 0.0))
        r0 = abf_rows[0]
        items.append({"categorie": _KINDS["abf"],
                      "effet": effet_abords_probables([(x["name"], x["attrs"]) for x in abf_rows]),
                      "source": r0["source"] or "spatial_layers",
                      "date": _date_source(r0["source_millesime"], source_horizon_at=r0["source_horizon_at"],
                                           ingere_le=r0["date_source"]),
                      "controle": "abf", "kind": "abf", "code": None,
                      **({"geometries": [x["geometry"] for x in abf_rows], "reglements": []} if carte else {})})

    # PIEGES-RISQUES-2 (Lot B) — RISQUE GRADUÉ (PPR zoné rouge/bleu + aléas par niveau) ajouté aux DEUX
    # modes : la même donnée que la couche carte et que la fiche §Pièges & risques (le mode parcelle ne
    # voyait le PPR que par l'assiette SUP, sans le zonage ni le niveau).
    for al in aleas:
        if al.get("niveau") == "negligeable":
            continue
        # PPR-UNIQUE-1 (D-035) — le drapeau `redhibitoire` atteint l'écran (zone rouge = interdiction,
        # puce rouge/tri en tête côté blocB) au lieu d'une note grise indistincte.
        items.append({"categorie": _CAT_RISQUE, "effet": al["libelle"],
                      "source": al["source"], "date": al["millesime"],
                      "controle": "ppr" if al.get("statut") else "georisque_alea",
                      "statut": al.get("statut"), "redhibitoire": bool(al.get("redhibitoire")),
                      **({"geometries": [al["geometry"]], "reglements": _documents(al["urls"] or [])} if carte else {})})
    # KELFONCIER-FIX-1 (Lot A) — une zone AU FERMÉE (ou au statut d'ouverture non déterminé) est une
    # contrainte foncière DORMANTE : la parcelle n'est pas constructible tant que le PLU n'a pas ouvert la
    # zone. Ajoutée au crible partagé → visible en mode « une parcelle », en mode « un lot » (N/M) ET en
    # fiche §Pièges & risques. Source unique : parcel_au_statut (moteur d'ouverture AU).
    if db.execute(text("SELECT to_regclass('parcel_au_statut')")).scalar() is not None:
        au = db.execute(text("SELECT classe, zone_lib FROM parcel_au_statut WHERE idu = :i"),
                        {"i": idu}).mappings().first()
        if au and au["classe"] in ("declasse_au_fermee", "declasse_au_statut_inconnu", "générique"):
            ferme = au["classe"] == "declasse_au_fermee"
            zl = f" {au['zone_lib']}" if au["zone_lib"] else ""
            items.append({
                "categorie": "Zone à urbaniser (AU)",
                "effet": (f"Zone AU{zl} FERMÉE — une modification du PLU est requise pour ouvrir la zone "
                          "à l'urbanisation (non constructible en l'état)." if ferme else
                          f"Zone AU{zl} au statut d'ouverture NON DÉTERMINÉ — constructibilité à confirmer "
                          "auprès de la commune (phasage 2AU → 1AU)."),
                "source": "LABUSE — moteur d'ouverture AU (règlement PLU calibré)", "date": None})
            if carte:
                zones = db.execute(text("""
                    SELECT sl.attrs->>'idurba' AS doc,
                           ST_AsGeoJSON(ST_Transform(ST_Intersection(sl.geom_2975,p.geom_2975),4326),9)::json AS geometry
                    FROM parcels p JOIN spatial_layers sl ON ST_Intersects(sl.geom_2975,p.geom_2975)
                    WHERE p.idu=:idu AND sl.kind='plu_gpu_zone' AND upper(sl.attrs->>'libelle')=upper(:zone)
                """), {"idu": idu, "zone": au["zone_lib"]}).mappings().all()
                items[-1].update(geometries=[z["geometry"] for z in zones],
                                 reglements=sorted({url for z in zones for url in reglements_plu(z["doc"])}))
                if not zones:
                    items[-1]["portee"] = "parcelle"
    items.sort(key=lambda x: x["categorie"])
    return items


def alertes_fiche(db: Session, idu: str) -> list[dict]:
    """CAPACITE-1 (D2) — LA liste d'alertes de la fiche, lue par TOUS les documents (Dossier, Étude,
    Comparatif, pré-dossier) : chaque alerte DOIT y figurer, avec un seul statut. C'est exactement
    `contraintes_parcelle` (aléas gradués + contraintes dormantes : zone humide, bruit, SUP, DPU
    présent, AU fermée…), lue EN DIRECT dans `spatial_layers` — jamais le run de cascade (qui peut être
    partiel et faisait manquer la zone humide d'une parcelle au Dossier/Étude/pré-dossier). Renvoie
    `[{categorie, effet, redhibitoire}]`. Le garde-fou `test_alertes_fiche_dans_tous_les_documents`
    échoue si une de ces alertes manque dans un document qui a une rubrique contraintes/risques."""
    return [{"categorie": c.get("categorie"), "effet": c.get("effet"),
             "redhibitoire": bool(c.get("redhibitoire"))}
            for c in contraintes_parcelle(db, idu) if c.get("effet")]


def _parts_parcelle(db: Session, idu: str, items: list[dict]) -> None:
    """RETOUCHES-1129 (D n° 51) — part de la parcelle couverte par la zone de chaque carte (« Voir la zone
    sur la carte »). Les géométries servies sont déjà coupées à la parcelle : on mesure leur union rapportée
    à la parcelle. ≥ 95 % → l'écran écrit « toute la parcelle » au lieu d'un bouton qui rallume la parcelle
    elle-même (18 cartes de préemption sur 19). Lecture seule ; n'altère aucun chiffre existant."""
    import json as _json
    for it in items:
        geoms = [g for g in (it.get("geometries") or []) if g]
        if not geoms:
            continue
        try:
            pct = db.execute(text(
                """WITH p AS (SELECT geom_2975 g FROM parcels WHERE idu = :idu),
                        z AS (SELECT ST_Union(ST_MakeValid(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(x), 4326), 2975))) g
                              FROM unnest(CAST(:geoms AS text[])) x)
                   SELECT round((100 * ST_Area(ST_Intersection(z.g, p.g)) / NULLIF(ST_Area(p.g), 0))::numeric)::int
                   FROM p, z"""), {"idu": idu, "geoms": [_json.dumps(g) for g in geoms]}).scalar()
        except Exception:  # noqa: BLE001 — une mesure ratée garde simplement le bouton
            log.warning("part de parcelle non mesurée pour %s", idu, exc_info=True)
            db.rollback()
            continue
        if pct is not None:
            it["part_parcelle_pct"] = min(int(pct), 100)


@router.get("/{idu}")
def servitudes_invisibles(idu: str, db: Session = Depends(get_db)) -> dict:
    """IDU → synthèse des servitudes/contraintes dormantes intersectant la parcelle, chacune sourcée + datée."""
    if db.execute(text("SELECT to_regclass('spatial_layers')")).scalar() is None:
        raise HTTPException(503, "Couche spatial_layers absente.")
    exists = db.execute(text("SELECT 1 FROM parcels WHERE idu = :i"), {"i": idu}).first()
    if not exists:
        raise HTTPException(404, _detail_parcelle_inconnue())
    informations: list[dict] = []
    items = contraintes_parcelle(db, idu, carte=True, informations=informations)
    _parts_parcelle(db, idu, items)
    commune = db.execute(text("SELECT commune FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    # RETOURS-27 (pt 2) — PROCÉDURE PLU EN COURS : lue du radar PLU (labuse.veille_plu, MÊME point de
    # calcul que l'outil « Vérif procédure »), par commune. Si une procédure lourde est ACTIVE (SOURCE,
    # révision/élaboration/modification non dormante), on la sert comme une carte dédiée — et ce point
    # QUITTE « Non couvert » (il n'est plus une lacune : on l'indique).
    # OUTILS-P0-1 (#2) — on DISTINGUE désormais « radar lu, aucune procédure » (famille claire) d'un
    # ÉCHEC de lecture du radar (`plu_radar_ok=False`) : une panne n'est JAMAIS présentée « rien à signaler ».
    procedure_plu = None
    plu_radar_ok = True
    try:
        from .. import veille_plu as _V
        _e = _V.entry((idu or "")[:5])
        if _e and _V.procedure_active(_e):
            _lib = _V._TYPE_LABEL.get(_e.get("procedure"), _e.get("procedure") or "procédure PLU")
            # CORRECTION-6.G (G3) — la carte cite la source PROPRE (plu_statut.source_citation, même champ
            # que la Vérif procédure et la carte commune), jamais la note de registre (« FIX-13 LOT 2 … »).
            _cit = None
            try:
                from .fiche_commune import plu_statut as _plu_statut
                _cit = _plu_statut(db, (idu or "")[:5], commune).get("source_citation")
            except Exception:  # noqa: BLE001 — citation optionnelle, jamais un 500
                _cit = None
            procedure_plu = {
                "libelle": _V._cap(_lib), "stade": _e.get("stade"),
                "source": _cit or _V._cap(_lib), "source_url": _e.get("source_url"),
                "date": _e.get("date_acte"), "date_constat": _e.get("date_constat"),
            }
    except Exception:  # noqa: BLE001 — l'outil ne doit jamais 500 sur le radar PLU
        log.warning("radar PLU indisponible pour %s", idu, exc_info=True)
        plu_radar_ok = False
        procedure_plu = None
    # OUTILS-P0-1 (#2) — ÉTAT DES FAMILLES : contrainte / aucune intersection (couverture démontrée) /
    # couverture inconnue / lecture indisponible. Source UNIQUE de ce verdict (parité : seul l'outil
    # « Pièges et risques — une parcelle » le lit ; la fiche §Risques et les PDF ont leur propre moteur
    # cascade, ils ne REPRENNENT pas `verifie`).
    couvertes = couverture_familles(db, commune)
    etats = etats_familles(items, couvertes, kinds_vides=kinds_vides(db))
    # Procédure PLU = une famille de plus, pilotée par le radar : panne → indisponible ; radar lu sans
    # procédure active → claire ; procédure active → servie en carte dédiée (pas de puce).
    if not plu_radar_ok:
        etats.append({"famille": "Procédure PLU", "etat": ETAT_INDISPONIBLE})
    elif procedure_plu is None:
        etats.append({"famille": "Procédure PLU", "etat": ETAT_CLAIR})
    else:
        etats.append({"famille": "Procédure PLU", "etat": ETAT_CONTRAINTE})
    verifie = [e["famille"] for e in etats if e["etat"] == ETAT_CLAIR]
    couverture_inconnue = [e["famille"] for e in etats if e["etat"] == ETAT_INCONNU]
    lecture_indisponible = [e["famille"] for e in etats if e["etat"] == ETAT_INDISPONIBLE]
    donnee_indisponible = [e["famille"] for e in etats if e["etat"] == ETAT_DONNEE_INDISPONIBLE]
    # RETOURS-28 (Pièges) — les procédures PLU ne figurent PLUS JAMAIS dans « Non couvert » : une
    # procédure active est servie en carte dédiée (procedure_plu) ; son absence devient une puce
    # « Procédure PLU » dans « Aucune intersection détectée » (côté front). On la retire donc toujours.
    non_couvert = [s for s in _NON_COUVERT if "Procédures PLU en cours" not in s]
    return {"idu": idu, "n": len(items), "servitudes": items,
            # FICHE-20-FIX-1 B8 — LE compteur « Pièges et risques » (même fonction que le Dossier).
            "pieges_risques": pieges_risques(db, idu),
            # CORRECTION-6.G (G5) — nombre de CARTES de contrainte affichées (servitudes + procédure PLU)
            "n_contraintes": len(items) + (1 if procedure_plu else 0),
            "synthese": (f"{len(items)} servitude(s)/contrainte(s) dormante(s) intersecte(nt) cette parcelle."
                         if items else "Aucune servitude dormante détectée dans les couches ingérées."),
            # OUTILS-P0-1 (#2) — état par famille + les trois listes dérivées (l'écran les rend telles quelles).
            "familles": etats,
            "verifie": verifie,                          # « Aucune intersection détectée » (couverture démontrée)
            "couverture_inconnue": couverture_inconnue,  # « Couverture inconnue »
            "lecture_indisponible": lecture_indisponible,  # « Lecture indisponible » (ex. radar PLU en panne)
            "donnee_indisponible": donnee_indisponible,    # « Donnée indisponible » (couche vide en base)
            "plu_radar_ok": plu_radar_ok,
            # RETOURS-27 (pt 2) — procédure PLU en cours (carte dédiée) ; null si aucune n'est servie.
            "procedure_plu": procedure_plu,
            # Décision C6-D3 — informations neutres (mixité sociale du Port) : ni contrainte, ni compteur.
            "informations": informations,
            "non_couvert": non_couvert,
            "avertissement": AVERTISSEMENT}



# ── FICHE-20-FIX-1 B8 — LE compteur « Pièges et risques » (fiche, Dossier, Comparatif) ─────────────────
#: Familles de servitudes qui LIMITENT LA CONSTRUCTION (comptées). Exclues : DPU (droit de la commune à la
#: vente, pas un risque), classement sonore (obligation d'isolation), ANC, ZNIEFF (inventaire).
_PIEGE_SERVITUDE_KINDS = {"sup", "cinquante_pas", "trait_de_cote", "dpf", "zone_humide", "ens", "peb",
                          "mesures_compensatoires"}
#: Prescriptions du PLU qui limitent la construction (EBC, ER, terrain cultivé, recul, secteur protégé).
#: Exclues : 17 clause de logements sociaux, 18 OAP (compatibilité), 22 linéaire commercial (usage).
_PIEGE_PRESCRIPTIONS = {"01", "05", "08", "15", "19"}
_GRAVITE_ICPE = {"seuil haut": 4, "seuil bas": 4, "autorisation": 3, "enregistrement": 2, "déclaration": 2}


def _gravite_alea(a: dict) -> int:
    niv = str(a.get("niveau") or "").lower()
    if a.get("redhibitoire") or str(a.get("statut") or "").startswith("rouge") or niv == "rouge":
        return 5
    if niv in ("fort", "très fort", "tres_fort", "élevé", "eleve"):
        return 4
    if niv in ("moyen", "bleu") or a.get("statut") == "prescription":
        return 3
    return 2


def pieges_risques(db: Session, idu: str) -> dict:
    """Compte les PIÈGES ET RISQUES d'une parcelle et nomme le plus grave. Point de vérité UNIQUE de la
    tuile de la fiche, de la tuile et du §Risques du Dossier, du Comparatif.

    Comptés : risques naturels (un élément par nature d'aléa / PPR, au niveau le plus grave ; le niveau
    « négligeable » n'est pas un risque), installations classées sur la parcelle et sols pollués,
    servitudes qui limitent la construction. Jamais le droit de préemption ni la clause de logements
    sociaux. Gravité : 5 zone rouge / rédhibitoire · 4 aléa fort, Seveso · 3 aléa moyen, PPR bleu,
    ICPE à autorisation, servitude · 2 aléa faible, autre."""
    elements: list[dict] = []
    # 1) risques naturels — par nature, niveau le plus grave
    par_nature: dict[str, dict] = {}
    for a in aleas_parcelle(db, idu):
        if a.get("niveau") == "negligeable":
            continue
        g = _gravite_alea(a)
        nat = a.get("nature") or "Risque naturel"
        if nat not in par_nature or g > par_nature[nat]["gravite"]:
            lib = a.get("libelle") or nat
            lib = lib.split(". ")[0].split(" — exposition totale")[0].split(" : ")[0]
            par_nature[nat] = {"famille": "Risque naturel", "libelle": lib, "gravite": g}
    elements += par_nature.values()
    # 2) installations classées SUR la parcelle (points ICPE) + sols pollués (SIS / CASIAS)
    try:
        with db.begin_nested():
            icpe = db.execute(text(
                "SELECT sl.name, sl.attrs->>'regime' AS regime, sl.attrs->>'statut_seveso' AS seveso "
                "FROM spatial_layers sl JOIN parcels p ON p.idu = :idu "
                "WHERE sl.kind = 'icpe' AND sl.geom_2975 IS NOT NULL "
                "AND ST_Intersects(sl.geom_2975, p.geom_2975)"), {"idu": idu}).mappings().all()
    except Exception:  # noqa: BLE001 — couche absente : rien compté, jamais un 500
        icpe = []
    for r in icpe:
        sev = str(r["seveso"] or "").lower()
        reg = str(r["regime"] or "").lower()
        g = 4 if "seuil" in sev else _GRAVITE_ICPE.get(reg, 2)
        quoi = f"Seveso {sev}" if "seuil" in sev else (r["regime"] or "régime non précisé")
        elements.append({"famille": "Installation classée ou sol pollué",
                         "libelle": f"Installation classée {r['name'] or ''} ({quoi})".replace("  ", " "),
                         "gravite": g})
    # 3) servitudes et prescriptions qui limitent la construction (+ sols pollués)
    vus: set[str] = set()
    for c in contraintes_parcelle(db, idu):
        k, code, eff = c.get("kind"), str(c.get("code") or ""), c.get("effet") or ""
        if k == "sol_pollue":
            fam, g = "Installation classée ou sol pollué", 2
        elif k in _PIEGE_SERVITUDE_KINDS:
            fam, g = "Servitude qui limite la construction", 3
        elif k == "abf":
            # SOURCES-FIX-4 (11/12/2026) — abords PROBABLES (tampon 500 m) : signalement, gravité la plus
            # basse (« autre ») ; le vrai périmètre AC1, quand il existe, compte comme servitude (3).
            fam, g = "Monument historique (abords probables)", 2
        elif k == "plu_gpu_prescription" and code in _PIEGE_PRESCRIPTIONS:
            fam, g = "Servitude qui limite la construction", 3
        else:
            continue
        if eff in vus:
            continue
        vus.add(eff)
        elements.append({"famille": fam, "libelle": eff, "gravite": g})
    elements.sort(key=lambda e: -e["gravite"])
    return {"n": len(elements), "elements": elements, "plus_grave": elements[0] if elements else None}
