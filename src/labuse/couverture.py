"""COUVERTURE-24 — LE registre de couverture des sources, commune par commune.

Constat (audit COUVERTURE-24, phase 1) : la présence d'une couche était testée à l'échelle de l'île
(`kind_present`) ou dans la commune pour une AUTRE famille de la même couche (aléa inondation présent ⇒
aléas « couverts » ; DPU renforcé présent ⇒ DPU « couvert »). Une commune vide recevait alors « hors… »,
« aucun… », « rien à signaler » — un faux négatif.

Ici, un seul registre dit, pour chaque FAMILLE de données :
  · la couverture ATTENDUE (déclarée : toute l'île, communes à PLU, certaines communes) et sa justification ;
  · le MODE de preuve :
      - ``par_commune`` : la commune n'est couverte que si la base contient AU MOINS UN objet de la famille
        sur son territoire (contour communal rétréci de 100 m, pour ne pas compter un voisin qui frôle
        la limite) — CALCULÉ depuis la base, jamais écrit à la main ;
      - ``ile`` : la source est un inventaire ou un zonage publié d'un seul tenant pour toute l'île
        (absence = fait) — couverte partout dès qu'elle est en base ;
      - ``secteurs`` : la source ne couvre qu'une partie du territoire, sans emprise connue (zones
        humides) — l'absence n'est JAMAIS affirmée ;
  · le libellé client.

Toute phrase d'absence servie au client passe par ici : hors couverture, il lit
« non vérifié pour cette commune — à confirmer en mairie » (``PHRASE_NON_VERIFIE``), à l'écran, dans le
Dossier et les autres exports, au Copilote et dans les filtres d'exclusion. Le test structurel
``tests/test_couverture24_structure.py`` verrouille les quatre portes (couches de la cascade, absences
déclarées, familles de Pièges et risques, filtres).

La grille complète (``grille``) sert la commande ``labuse couverture`` (contrôle automatique, lot 2).
"""
from __future__ import annotations

import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import text

PHRASE_NON_VERIFIE = "non vérifié pour cette commune — à confirmer en mairie"

ILE, A_PLU, CERTAINES = "ile", "communes_a_plu", "certaines"


@dataclass(frozen=True)
class Famille:
    cle: str
    libelle: str                 # ce que le client lit devant la phrase « non vérifié… »
    sql: str | None              # prédicat sur ``spatial_layers s`` (None : famille hors spatial_layers)
    mode: str                    # par_commune | ile | secteurs
    attendu: str                 # ile | communes_a_plu | certaines
    justification: str
    exceptions: dict = field(default_factory=dict)   # commune -> raison (attendue mais vide, légitime)
    source_id: int | None = None                      # data_sources.id
    faibles_justifies: dict = field(default_factory=dict)   # commune -> preuve (peu d'objets mais complet)


def _F(cle, libelle, sql, mode, attendu, justification, exceptions=None, source_id=None,
       faibles_justifies=None) -> Famille:
    return Famille(cle, libelle, sql, mode, attendu, justification, exceptions or {}, source_id,
                   faibles_justifies or {})


_LITTORAL_ABSENT = {c: "commune sans façade maritime" for c in
                    ("Cilaos", "Entre-Deux", "La Plaine-des-Palmistes", "Salazie", "Le Tampon")}

FAMILLES: dict[str, Famille] = {f.cle: f for f in (
    # ── familles prouvées commune par commune (la source n'est pas publiée partout) ──────────────
    _F("prescriptions_plu", "Emplacements réservés, espaces boisés classés et autres prescriptions du PLU",
       "s.kind = 'plu_gpu_prescription' AND s.subtype = '05'", "par_commune", A_PLU,
       "Tout PLU comporte des emplacements réservés ; une commune sans aucun ER au Géoportail de "
       "l'urbanisme n'a pas publié ses prescriptions (dépublication, ou PLU téléversé sans elles).",
       source_id=105),
    _F("dpu", "Droit de préemption urbain",
       "s.kind = 'dpu' AND (s.subtype = 'dpu' OR s.attrs->>'origine' = 'deliberation')", "par_commune", A_PLU,
       "Le DPU simple n'est connu que là où la commune a téléversé son périmètre au GPU (code CNIG 04) "
       "ou là où une délibération le définit par zones du PLU ; un périmètre RENFORCÉ seul ne prouve "
       "pas le périmètre simple.", source_id=107),
    _F("zad", "Zones d'aménagement différé", "s.kind = 'zad'", "par_commune", CERTAINES,
       "ZAD publiées au GPU (information CNIG 05) : seulement là où l'État ou la commune en a créé.",
       source_id=159),
    _F("ens_preemption", "Zones de préemption des espaces naturels sensibles (Département)",
       "s.kind = 'ens_preemption'", "par_commune", CERTAINES,
       "Information CNIG 03 publiée au GPU par les communes qui l'ont annexée ; le reste est à demander "
       "au Département.", source_id=159),
    _F("cdl_intervention", "Périmètres d'intervention du Conservatoire du littoral",
       "s.kind = 'cdl_intervention'", "ile", CERTAINES,
       "Conservatoire du littoral (Géoplateforme) : 27 périmètres à La Réunion, communes littorales.",
       source_id=158),
    _F("safer_preemption", "Préemption SAFER (zones A et N du PLU)", "s.kind = 'safer_preemption'",
       "par_commune", A_PLU,
       "Décret n° 2017-1127 du 30 juin 2017 (JO du 2 juillet 2017), art. 1 ; article L. 143-1 du code rural "
       "— règle LABUSE sur le zonage A/N du PLU (commune sans PLU : non vérifié).",
       source_id=160),
    _F("ppr", "Zonage réglementaire du PPR", "s.kind = 'ppr'", "par_commune", ILE,
       "Les 24 communes ont un PPR approuvé (DEAL, état des PPR).", source_id=30),
    _F("alea_inondation", "Aléa inondation",
       "s.kind = 'georisque_alea' AND s.subtype = 'inondation'", "par_commune", ILE,
       "Cartes d'aléa des PPR et porter-à-connaissance DEAL : 24 communes.", source_id=30),
    _F("alea_mvt", "Aléa mouvement de terrain",
       "s.kind = 'georisque_alea' AND s.subtype = 'mouvement_terrain'", "par_commune", ILE,
       "Cartes d'aléa des PPR inondation + mouvement de terrain et PAC DEAL : 24 communes.", source_id=30,
       faibles_justifies={"Saint-Benoît": "4 multipolygones = toute la publication DEAL (PPR 2017), vérifié "
                                          "en ligne le 30/11/2026 (COUVERTURE-24 lot 4)"}),
    _F("sup", "Servitudes d'utilité publique", "s.kind = 'sup'", "par_commune", ILE,
       "Assiettes SUP publiées au GPU ; chaque commune a au moins la servitude PM1 de son PPR.",
       source_id=44),
    _F("zonage_assainissement", "Zonage d'assainissement", "s.kind = 'zonage_assainissement'",
       "par_commune", A_PLU, "Obligatoire dans chaque commune (art. L2224-10 CGCT), publié au GPU par 4.",
       source_id=63),
    _F("sol_pollue", "Sites et sols pollués (CASIAS, SIS)", "s.kind = 'sol_pollue'", "par_commune",
       CERTAINES, "Inventaires Géorisques : seulement là où des sites sont recensés.", source_id=32),
    _F("casias", "Anciens sites industriels (CASIAS)", "s.kind = 'sol_pollue' AND s.subtype = 'casias'",
       "par_commune", CERTAINES, "Inventaire CASIAS (Géorisques).", source_id=116),
    _F("sis", "Secteurs d'information sur les sols (SIS)", "s.kind = 'sol_pollue' AND s.subtype = 'sis'",
       "ile", CERTAINES, "Recensement officiel complet (Géorisques) : 4 SIS à La Réunion — « ce faible nombre "
       "reflète le recensement officiel, pas une donnée manquante » (note de la source 115).", source_id=115),
    _F("ssp_instruction", "Sites pollués en instruction",
       "s.kind = 'sol_pollue' AND s.subtype = 'instruction'", "par_commune", CERTAINES,
       "Sites en instruction (Géorisques).", source_id=32),
    _F("friche", "Friches recensées", "s.kind = 'friche'", "par_commune", CERTAINES,
       "Cartofriches : inventaire déclaratif.", source_id=35),
    _F("ens", "Espaces naturels protégés", "s.kind = 'ens'", "par_commune", CERTAINES,
       "Espaces protégés là où ils existent (INPN, DEAL).", source_id=25),
    _F("zonage_plu", "Zonage du PLU", "s.kind = 'plu_gpu_zone'", "par_commune", A_PLU,
       "Zonage GPU des communes à PLU.", source_id=3),
    _F("ravine_bdtopo", "Ravines (tronçons BD TOPO)", "s.kind = 'ravine'", "par_commune", ILE,
       "BD TOPO : toutes les communes ont des ravines.", source_id=17),
    # ── inventaires / zonages publiés d'un seul tenant pour toute l'île (absence = fait) ─────────
    _F("dpf", "Ravines du domaine public fluvial", "s.kind = 'dpf'", "ile", ILE,
       "Domaine public fluvial (DEAL, arrêté 06-3077 du 21/08/2006), toute l'île.", source_id=111),
    _F("peb", "Plans d'exposition au bruit", "s.kind = 'peb'", "ile", CERTAINES,
       "PEB de Roland-Garros et de Pierrefonds (arrêté du 29/03/2017), les deux en base.", source_id=108),
    _F("abf", "Périmètres des monuments historiques", "s.kind = 'abf'", "ile", CERTAINES,
       "Base Mérimée : périmètres autour des monuments historiques.", source_id=24),
    _F("icpe", "Installations classées (ICPE)", "s.kind = 'icpe'", "ile", CERTAINES,
       "Inventaire Géorisques des installations classées.", source_id=34),
    _F("cavite", "Cavités souterraines", "s.kind = 'cavite'", "ile", CERTAINES,
       "Inventaire BRGM.", source_id=33),
    _F("mvt_brgm", "Mouvements de terrain recensés", "s.kind = 'mvt'", "ile", CERTAINES,
       "Inventaire BRGM des événements.", source_id=36),
    _F("znieff", "ZNIEFF", "s.kind = 'znieff'", "ile", CERTAINES, "INPN, toute l'île.", source_id=76),
    _F("cinquante_pas", "50 pas géométriques", "s.kind = 'cinquante_pas'", "ile", CERTAINES,
       "Communes littorales.", _LITTORAL_ABSENT, source_id=47),
    _F("trait_de_cote", "Recul du trait de côte", "s.kind = 'trait_de_cote'", "ile", CERTAINES,
       "Communes littorales (Cerema).", _LITTORAL_ABSENT, source_id=28),
    _F("bruit_route", "Classement sonore des voies", "s.kind = 'bruit_route'", "ile", CERTAINES,
       "Arrêtés préfectoraux de classement (déc. 2023) : voies > 5 000 véh./j.", source_id=46),
    _F("bruit_carte", "Cartes de bruit stratégiques", "s.kind = 'bruit_carte'", "ile", CERTAINES,
       "Zones de dépassement le long des grands axes (DEAL 2022).", source_id=117),
    _F("tri_zone", "Territoires à risque important d'inondation", "s.kind = 'tri_zone'", "ile",
       CERTAINES, "TRI (GASPAR).", source_id=114),
    _F("endiguement", "Systèmes d'endiguement", "s.kind = 'endiguement'", "ile", CERTAINES,
       "Ouvrages déclarés (DEAL).", source_id=145),
    _F("bassin_versant", "Bassins versants", "s.kind = 'bassin_versant'", "ile", ILE, "BD TOPO.",
       source_id=17),
    _F("zone_activite", "Zones d'activité", "s.kind = 'zone_activite'", "ile", ILE, "BD TOPO.",
       source_id=17),
    _F("cimetiere", "Cimetières", "s.kind = 'cimetiere'", "ile", ILE, "BD TOPO.", source_id=17),
    _F("hydro", "Hydrographie", "s.kind = 'water'", "ile", ILE, "BD TOPO.", source_id=17),
    _F("voirie", "Voirie", "s.kind = 'voirie'", "ile", ILE, "BD TOPO.", source_id=17),
    _F("batiment", "Bâti", "s.kind = 'batiment'", "ile", ILE, "BD TOPO.", source_id=17),
    _F("pente", "Pente", "s.kind = 'pente'", "ile", ILE, "RGE ALTI.", source_id=6),
    _F("parc_national", "Parc national", "s.kind = 'parc_national'", "ile", CERTAINES, "INPN.",
       source_id=7),
    _F("foret_publique", "Forêts publiques", "s.kind = 'foret_publique'", "ile", CERTAINES,
       "BD TOPO / ONF.", source_id=8),
    _F("potentiel_foncier", "Potentiel foncier Région", "s.kind IN ('potentiel_foncier', 'sar')",
       "ile", ILE, "Région Réunion, toute l'île.", source_id=15),
    _F("rpg", "Parcelles agricoles déclarées (RPG)", "s.kind = 'safer'", "ile", CERTAINES,
       "RPG : déclarations PAC.", source_id=10),
    _F("ocsge", "Occupation du sol (OCS GE)", "s.kind = 'artificialisation'", "ile", ILE,
       "OCS GE IGN 974, couverture continue.", source_id=144),
    _F("vefa", "Prix du neuf (VEFA)", "s.kind = 'vefa_neuf'", "ile", ILE, "DVF.", source_id=5),
    _F("osm", "Commerces et services (OSM)", "s.kind = 'amenite'", "ile", ILE, "OpenStreetMap.",
       source_id=19),
    _F("mesures_compensatoires", "Mesures compensatoires", "s.kind = 'mesures_compensatoires'", "ile",
       CERTAINES, "GéoMCE.", source_id=150),
    _F("enr_exclusion", "Zones d'exclusion des EnR au sol", "s.kind = 'enr_exclue_hors_toiture'", "ile",
       CERTAINES, "OFB / loi APER.", source_id=152),
    _F("scot", "Schéma de cohérence territoriale", "s.kind = 'scot'", "ile", CERTAINES,
       "SCoT TCO, CINOR, Grand Sud ; la CIREST n'a plus de SCoT en vigueur (2004 caduc).", source_id=151),
    _F("transport", "Arrêts de transport en commun", "s.kind = 'transport_arret'", "ile", ILE,
       "7 réseaux GTFS (PAN), toutes les communes desservies.", source_id=74),
    _F("dispositifs", "Dispositifs territoriaux (QPV, NPNRU, ZFANG, FRR)",
       "s.kind IN ('qpv', 'anru', 'zfang', 'frr', 'tva_primo')", "ile", CERTAINES,
       "Zonages nationaux publiés pour toute l'île.", source_id=38),
    # ── sources par SECTEURS : l'absence n'est jamais affirmée ─────────────────────────────────
    _F("zone_humide", "Zone humide (inventaires DEAL par secteurs : l'île n'est pas entièrement "
       "inventoriée)", "s.kind = 'zone_humide'", "secteurs", CERTAINES,
       "Inventaires 2003/2009/2011/2019 réalisés par secteurs (note de la source 112).", source_id=112),
)}

#: couche de la cascade (nom de ligne servie) → famille(s) du registre.
LIGNE_FAMILLE: dict[str, str | tuple[str, ...]] = {
    "abf": "abf", "bassin_versant": "bassin_versant", "bruit_carte": "bruit_carte",
    "bruit_route": "bruit_route", "cavite": "cavite", "cimetiere": "cimetiere",
    "cinquante_pas": "cinquante_pas", "dpf": "dpf", "dpu": "dpu", "eau": "hydro",
    "endiguement": "endiguement", "ens": "ens", "foret_publique": "foret_publique", "friche": "friche",
    "icpe": "icpe", "mvt": "mvt_brgm", "ocs_ge": "ocsge", "parc_national": "parc_national",
    "peb": "peb", "potentiel_foncier_region": "potentiel_foncier", "sar": "potentiel_foncier",
    "prescription_plu": "prescriptions_plu", "ravine": "dpf",
    "risques": ("ppr", "alea_inondation", "alea_mvt"), "safer": "rpg", "sol_pollue": "sol_pollue",
    "sup": "sup", "trait_de_cote": "trait_de_cote", "tri_zone": "tri_zone", "vefa_neuf": "vefa",
    "znieff": "znieff", "zone_activite": "zone_activite", "zone_humide": "zone_humide",
    "zonage_plu_gpu": "zonage_plu", "acces": "voirie", "bati": "batiment", "pente": "pente",
    "amenites": "osm",
}

#: couches dont la phrase n'est PAS une absence de source géographique — motif explicite.
LIGNE_EXEMPTEE: dict[str, str] = {
    "age_dirigeant": "phrase sur le dirigeant de la société propriétaire (RNE), pas une couche géographique",
    "bodacc": "sondage BODACC du propriétaire, daté sur la ligne, pas une couche géographique",
    "proprietaire": "fichier DGFiP des personnes morales, île entière ; la ligne dit déjà « non renseigné »",
    "foncier_public": "nature du propriétaire (fichier DGFiP), pas une couche géographique",
    "emprise_lineaire": "calcul géométrique sur la parcelle elle-même",
    "emprise_routiere": "calcul géométrique sur la parcelle elle-même",
    "surface": "calcul géométrique sur la parcelle elle-même",
    "residuel_socle": "calcul de SDP résiduelle sur la parcelle elle-même",
    "osm_faux_positif": "contrôle technique de géométrie OSM, sans phrase d'absence de risque",
    "dvf": "déjà gardée par commune (EvalContext.table_has_commune) et datée sur la ligne",
    "sitadel": "déjà gardée par commune (EvalContext.table_has_commune) et datée sur la ligne",
}

#: donnée déclarée (``quoi`` des déclarations, extracteurs du Dossier) → famille(s) du registre.
DONNEE_FAMILLE: dict[str, str | tuple[str, ...]] = {
    "er_emplacement_reserve": "prescriptions_plu", "ebc_classe": "prescriptions_plu",
    "dpu_perimetre": "dpu", "peb_zone": "peb", "dispositifs_parcelle": "sup",
    "aleas_parcelle_liste": ("ppr", "alea_inondation", "alea_mvt"),
    "sis_classe": "sis", "casias_statut": "casias",
    "endiguement_zone_protegee": "endiguement", "enr_exclue_parcelle": "enr_exclusion",
    "mesures_compensatoires_parcelle": "mesures_compensatoires", "scot_parcelle": "scot",
    "tri_zone_inondable": "tri_zone", "distance_arret_m": "transport", "ligne_bus_contact": "transport",
    "perimetres_dispositifs_liste": "dispositifs", "emprise_batie_m2": "batiment",
    "n_batiments": "batiment", "part_artificialisee_pct": "ocsge", "usage_sol_dominant": "ocsge",
}
_DVF = "DVF : publication nationale exhaustive des mutations, chargée pour les 24 communes (grille COUVERTURE-24)"
_SITADEL = "Sitadel : autorisations des 24 communes (grille COUVERTURE-24) ; la phrase dit « recensé »"
#: absences déclarées qui ne disent pas « la source n'a rien trouvé faute de couverture » — motif explicite.
DONNEE_EXEMPTEE: dict[str, str] = {
    "acquereurs_pro_voisins": _DVF, "comparables_proches": _DVF, "dvf_parcelle_liste": _DVF,
    "prix_achat_historique_eur": _DVF, "ventes_100m_n": _DVF, "ventes_ecartees_n": _DVF,
    "ventes_retenues_n": _DVF, "voisinage_100m_liste": _DVF,
    "historique_permis_liste": _SITADEL, "n_permis_proximite": _SITADEL, "permis_section_36m": _SITADEL,
    "coproprietes_liste": "RNIC : registre national (immatriculation obligatoire), 24 communes",
    "fibre_parcelle": "Arcep : tous les immeubles de l'île ; la phrase dit « aucune information »",
    "dpe_connu": "la phrase dit « aucun diagnostic ENREGISTRÉ (ADEME) », pas « aucun DPE »",
    "filiation_parcelle": "DFI DGFiP : 24 communes ; la phrase dit « aucune filiation connue »",
    "proprietaire_timeline_liste": "fichier DGFiP des personnes morales, île entière",
    "iris_quartier": "découpage IRIS INSEE de l'île entière",
    "ban_plus_adresses_bati": "retiré du Dossier (_RETIRES_DOSSIER) — identifiant technique",
    "rnb_batiments_liste": "retiré du Dossier (_RETIRES_DOSSIER) — identifiant technique",
    "tcsp_stationnement_allege": "retiré du Dossier (_RETIRES_DOSSIER)",
    "sar_divergence": "absence masquée au Dossier (_ABSENCE_MASQUEE) — SAR officiel non diffusé",
    "mixite_seuil_m2": "absence masquée au Dossier (_ABSENCE_MASQUEE) — détail de la clause",
    "cosia_detecte_m2": "comparaison CoSIA / BD TOPO sur la parcelle elle-même (deux couches île entière)",
    "part_impermeabilisee_cosia_pct": "CoSIA île entière ; la phrase dit « hors couverture »",
    "part_sol_nu_cosia_pct": "CoSIA île entière ; la phrase dit « hors couverture »",
    "part_vegetalisee_cosia_pct": "CoSIA île entière ; la phrase dit « hors couverture »",
    "piscine_m2": "détection orthophoto île entière ; la phrase dit « repérée »",
    "radar_annonces_liste": "Radar : saisie manuelle ; la phrase dit « repérée dans le secteur »",
    "rtaa_exigences": "règle nationale portée par le code (RTAA DOM), pas une source géographique",
    "gabarit_motif_blocage": "résultat de calcul (gabarit), pas une source géographique",
}

#: famille de l'outil Pièges et risques (libellé ``servitudes._CONTROLES``) → famille du registre.
CONTROLE_FAMILLE: dict[str, str | tuple[str, ...]] = {
    "Servitude d'Utilité Publique": "sup",
    "50 pas géométriques (bande littorale)": "cinquante_pas",
    "Classement sonore des voies (isolement acoustique)": "bruit_route",
    "Bruit routier": "bruit_route",
    "Recul du trait de côte": "trait_de_cote",
    "Assainissement non collectif (ANC)": "zonage_assainissement",
    "ZNIEFF — zone naturelle d'intérêt écologique": "znieff",
    "Droit de préemption (DPU)": "dpu", "Préemption": "dpu",
    "Ravines et reculs (domaine public fluvial)": "dpf",
    "Zone humide": "zone_humide",
    "Espace naturel protégé": "ens",
    "Prescription du PLU (constructibilité)": "prescriptions_plu",
    "Plan d'exposition au bruit (PEB, aérodrome)": "peb", "Bruit aéroportuaire": "peb",
    "Mesure compensatoire biodiversité (ERC)": "mesures_compensatoires",
    "Zonage PPR réglementaire": "ppr",
    "Aléas naturels": ("alea_inondation", "alea_mvt"),
    "Anciens sites industriels (CASIAS)": "casias",
    "Secteurs d’information sur les sols (SIS)": "sis",
    "Sites pollués en instruction": "ssp_instruction",
    # PROD-URGENT-1206 — les quatre autres préemptions passent par le contrôle (servitudes.py).
    "Zone d'aménagement différé (ZAD)": "zad",
    "Zone de préemption ENS (Département)": "ens_preemption",
    "Périmètre d'intervention du Conservatoire du littoral": "cdl_intervention",
    "Préemption SAFER": "safer_preemption",
    # SOURCES-FIX-4 (11/12/2026) — abords probables des monuments historiques (tampons Mérimée).
    "Abords probables d'un monument historique": "abf",
}

#: flag de la carte / du Copilote utilisable en EXCLUSION → famille(s) qui le prouvent.
FLAG_FAMILLE: dict[str, tuple[str, ...]] = {
    "risques": ("ppr", "alea_inondation", "alea_mvt"),
    "prescription_plu": ("prescriptions_plu",),
    "abf": ("abf",), "icpe": ("icpe",), "sol_pollue": ("sol_pollue",),
}

# ── calcul depuis la base ─────────────────────────────────────────────────────────────────────

_TTL_S = 600.0
_memo: dict[tuple, tuple[float, object]] = {}


def vider_cache() -> None:
    _memo.clear()


import threading as _threading

_tl = _threading.local()
_rafraichissement = {"actif": False}


def _cache(cle: tuple, fn):
    """Mémo du registre. PÉRIMÉ (TTL) : la DERNIÈRE valeur est servie et le recalcul part en arrière-plan
    (constaté le 01/12/2026 : à froid, une fiche payait jusqu'à ~1 min de calcul du registre, à chaque
    expiration — plus jamais une requête bloquée après le premier calcul). `rafraichir()` force le recalcul."""
    import os
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("LABUSE_COUVERTURE_CACHE_TESTS"):
        return fn()                  # tests : bases transactionnelles qui changent d'un test à l'autre
    hit = _memo.get(cle)
    now = time.monotonic()
    if not getattr(_tl, "force", False):
        if hit and now - hit[0] < _TTL_S:
            return hit[1]
        if hit:
            rafraichir_en_fond()
            return hit[1]
    v = fn()
    _memo[cle] = (now, v)
    return v


def rafraichir(db) -> int:
    """Recalcule TOUT le registre (communes, RNU, chaque famille) dans la session donnée et remplit le mémo.
    Appelé au réchauffage de l'API (thread démon) et en arrière-plan à l'expiration. Rend le nb de familles."""
    _tl.force = True
    n = 0
    try:
        communes(db)
        communes_rnu()
        for k, f in FAMILLES.items():
            if not f.sql:
                continue
            try:
                if f.mode == "par_commune":
                    comptes_par_commune(db, k)
                elif f.mode == "ile":
                    _present(db, k)
                n += 1
            except Exception:  # noqa: BLE001 — une famille illisible n'arrête pas les autres
                _rollback(db)
    finally:
        _tl.force = False
    return n


def rafraichir_en_fond() -> None:
    """Un seul recalcul à la fois, dans une session courte dédiée (jamais la session d'une requête)."""
    if _rafraichissement["actif"]:
        return
    _rafraichissement["actif"] = True

    def _run():
        try:
            from .db import session_scope
            with session_scope() as s:
                rafraichir(s)
        except Exception:  # noqa: BLE001 — l'ancienne valeur reste servie
            pass
        finally:
            _rafraichissement["actif"] = False
    _threading.Thread(target=_run, name="couverture-rafraichir", daemon=True).start()


def _norm(s: str | None) -> str:
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().upper()
    return "".join(ch if ch.isalpha() else "-" for ch in s).strip("-").replace("--", "-")


def _a_table(db, t: str) -> bool:
    return bool(db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": t}).scalar())


def communes(db) -> list[str]:
    """Les 24 communes (référentiel)."""
    def _f():
        if _a_table(db, "communes_referentiel"):
            r = [n for (n,) in db.execute(text("SELECT nom FROM communes_referentiel ORDER BY insee"))]
            if r:
                return r
        return [n for (n,) in db.execute(text("SELECT DISTINCT commune FROM parcels ORDER BY 1"))]
    return list(_cache(("communes",), _f))


def communes_rnu() -> frozenset[str]:
    """Communes au RNU (config/rnu_communes.yaml — statut juridique vérifié, pas une donnée calculée)."""
    def _f():
        import yaml
        p = Path(__file__).resolve().parents[2] / "config" / "rnu_communes.yaml"
        if not p.exists():
            return frozenset()
        d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        return frozenset(str(c.get("commune") or c.get("nom") or "") for c in (d.get("communes") or [])
                         if isinstance(c, dict)) - {""}
    return _cache(("rnu",), _f)


_POLY = ("WITH c AS (SELECT commune, ST_Buffer(ST_Transform(ST_BuildArea(geom_3857), 2975), -100) AS g "
         "FROM mvt_communes)")


def comptes_par_commune(db, cle: str) -> dict[str, int]:
    """Nombre d'objets de la famille sur le territoire de chaque commune (contour rétréci de 100 m ;
    repli : colonne ``commune`` normalisée si les contours ne sont pas en base)."""
    fam = FAMILLES[cle]
    if not fam.sql:
        return {}

    def _f():
        noms = communes(db)
        if _a_table(db, "mvt_communes"):
            rows = db.execute(text(
                f"{_POLY} SELECT c.commune, (SELECT count(*) FROM spatial_layers s WHERE {fam.sql} "
                f"AND ST_Intersects(s.geom_2975, c.g)) FROM c")).all()
            out = {n: 0 for n in noms}
            out.update({c: int(n) for c, n in rows})
            return out
        par_norm = {_norm(n): n for n in noms}
        out = {n: 0 for n in noms}
        for c, n in db.execute(text(f"SELECT s.commune, count(*) FROM spatial_layers s WHERE {fam.sql} "
                                    "AND s.commune IS NOT NULL GROUP BY 1")).all():
            nom = par_norm.get(_norm(c), c)          # hors référentiel (base de test) : nom tel quel
            out[nom] = out.get(nom, 0) + int(n)
        return out
    return dict(_cache(("comptes", cle), _f))


def _present(db, cle: str) -> bool:
    fam = FAMILLES[cle]
    return bool(_cache(("present", cle), lambda: db.execute(text(
        f"SELECT EXISTS (SELECT 1 FROM spatial_layers s WHERE {fam.sql})")).scalar()))


def communes_couvertes(db, cle: str) -> frozenset[str]:
    """Les communes où la famille est RÉELLEMENT vérifiable, calculées depuis la base."""
    fam = FAMILLES[cle]
    if fam.mode == "secteurs":
        return frozenset()
    if fam.mode == "ile":
        return frozenset(communes(db)) if _present(db, cle) else frozenset()
    out = frozenset(c for c, n in comptes_par_commune(db, cle).items() if n > 0)
    if fam.attendu == A_PLU:
        # une famille définie PAR LE PLU DE LA COMMUNE (prescriptions, DPU, zonage, SAFER sur A/N) ne couvre
        # jamais une commune sans PLU : une zone d'une commune voisine qui déborde dans son contour ne la rend
        # pas vérifiable (cas réel 01/12/2026 : zones A/N voisines dans le contour de Saint-Philippe).
        out = out - frozenset(communes_rnu())
    return out


def _cles(fam: str | tuple[str, ...]) -> tuple[str, ...]:
    return fam if isinstance(fam, tuple) else (fam,)


def couvre(db, cle: str | tuple[str, ...], commune: str | None) -> bool:
    """La (ou les) famille(s) couvre(nt)-elle(s) cette commune ? Sans commune : non."""
    if not commune:
        return False
    try:
        return all(commune in communes_couvertes(db, k) for k in _cles(cle))
    except Exception:  # noqa: BLE001 — registre illisible : on ne conclut JAMAIS à l'absence
        _rollback(db)
        return False


def non_couvertes(db, cle: str | tuple[str, ...], commune: str | None) -> list[str]:
    """Les familles (parmi ``cle``) qui ne couvrent pas la commune."""
    return [k for k in _cles(cle) if not couvre(db, k, commune)]


def _rollback(db) -> None:
    try:
        db.rollback()
    except Exception:  # noqa: BLE001
        pass


def phrase(cle: str) -> str:
    return f"{FAMILLES[cle].libelle} : {PHRASE_NON_VERIFIE}"


#: famille d'aléa → nom servi dans ``fiche.aleas.non_verifie``.
NOM_ALEA = {"ppr": "ppr", "alea_inondation": "inondation", "alea_mvt": "mouvement_terrain"}


def etat_fiche(db, commune: str | None) -> dict:
    """État de couverture de la commune, porté par la fiche (le Dossier et le Copilote le lisent sans
    base) : familles NON couvertes (prouvées commune par commune, ou par secteurs) → libellé client."""
    out = {"commune": commune, "rnu": commune in communes_rnu(), "phrase": PHRASE_NON_VERIFIE,
           "non_couvertes": {}}
    for cle, fam in FAMILLES.items():
        if fam.mode == "ile":
            continue
        if not couvre(db, cle, commune):
            out["non_couvertes"][cle] = fam.libelle
    return out


def non_couvertes_fiche(fiche: dict, cle: str | tuple[str, ...]) -> list[str]:
    """Familles (parmi ``cle``) non couvertes d'après l'état porté par la fiche (sans base)."""
    nc = ((fiche or {}).get("couverture") or {}).get("non_couvertes") or {}
    return [k for k in _cles(cle) if k in nc]


# ── prescriptions du PLU (drapeau Q12, ex-liste écrite à la main) ─────────────────────────────

def etat_prescriptions(db, commune: str | None) -> dict:
    """``{"etat": "verifie" | "non_verifie" | "rnu", "detail": …}`` — calculé depuis la base."""
    if commune in communes_rnu():
        return {"etat": "rnu", "detail": "commune au règlement national d'urbanisme : pas de PLU, donc "
                                         "pas de prescription d'urbanisme locale"}
    if couvre(db, "prescriptions_plu", commune):
        return {"etat": "verifie", "detail": None}
    return {"etat": "non_verifie",
            "detail": ("aucune prescription du PLU (emplacements réservés, espaces boisés classés…) "
                       f"publiée au Géoportail de l'urbanisme pour cette commune — {PHRASE_NON_VERIFIE}")}


# ── lignes de la fiche (point de service unique, au moment de servir) ─────────────────────────

def _ligne_ocsge(db, idu: str, base: dict) -> dict:
    r = None
    if _a_table(db, "parcel_ocsge"):
        r = db.execute(text("SELECT part_artif_pct, cs_dominant, us_dominant, millesime "
                            "FROM parcel_ocsge WHERE idu = :i"), {"i": idu}).mappings().first()
    out = dict(base)
    out["source"] = "OCS GE (IGN) — occupation du sol à grande échelle"
    out["millesime_amont"] = "OCS GE 2.0 D974 (IGN)"
    if not r or r["part_artif_pct"] is None:
        out.update(result="UNKNOWN", detail="Occupation du sol (OCS GE) : non disponible pour cette parcelle.")
        return out
    m = f" {r['millesime']}" if r["millesime"] else ""
    out.update(result="PASS", detail=(f"Occupation du sol (OCS GE{m}, à la parcelle) : "
                                      f"{round(float(r['part_artif_pct']))} % artificialisé."))
    return out


def _ligne_ravine_dpf(db, idu: str, base: dict) -> dict:
    out = dict(base)
    out["source"] = "DEAL Réunion — domaine public fluvial (arrêté 06-3077 du 21/08/2006)"
    out["millesime_amont"] = "DPF arrêté 06-3077 du 21/08/2006"
    if not _present(db, "dpf"):
        out.update(result="UNKNOWN", detail=phrase("dpf"))
        return out
    d = db.execute(text(
        "SELECT min(ST_Distance(p.geom_2975, s.geom_2975)) FROM parcels p JOIN spatial_layers s "
        "ON s.kind = 'dpf' AND ST_DWithin(p.geom_2975, s.geom_2975, 10) WHERE p.idu = :i"),
        {"i": idu}).scalar()
    if d is None:
        out.update(result="PASS", severity=None,
                   detail="Hors voisinage immédiat (10 m) d'une ravine du domaine public fluvial.")
    else:
        out.update(result="SOFT_FLAG", severity="MOYEN",
                   detail=(f"Ravine du domaine public fluvial à {round(float(d))} m — recul de berge et "
                           "servitude de marchepied à vérifier."))
    return out


def _aleas_vivants(db, idu: str) -> str | None:
    """Aléas / PPR qui touchent la parcelle dans les couches ACTUELLES (même lecteur que le bloc aléas de la
    fiche), en une phrase ; None s'il n'y a rien ou si la lecture échoue (la ligne d'origine reste)."""
    try:
        from .api.servitudes import aleas_parcelle
        al = [a for a in aleas_parcelle(db, idu) if (a.get("part_pct") or 0) > 0]
    except Exception:  # noqa: BLE001
        _rollback(db)
        return None
    if not al:
        return None
    morceaux = []
    for a in sorted(al, key=lambda a: -(a.get("part_pct") or 0)):
        lib = (a.get("libelle") or "").split(". ")[0].split(" — exposition")[0].split(" : ")[0].strip()
        if not lib:
            pct = f"{round(float(a['part_pct']), 1)}".replace(".", ",")
            lib = f"{a['nature']} ({pct} % de la parcelle)"
        morceaux.append(lib)
    return ("Relevé dans les couches DEAL actuelles : " + " ; ".join(morceaux)
            + " (détail dans Pièges et risques).")


def filtrer_lignes(db, lines: list[dict], commune: str | None, idu: str) -> list[dict]:
    """Applique le registre aux lignes servies par la fiche (issues du run servi, figé) :
      · une ligne PASS dont la famille ne couvre pas la commune devient UNKNOWN « … non vérifié pour
        cette commune — à confirmer en mairie » ;
      · « risques » : chaque famille d'aléa/PPR non couverte est DITE (ligne UNKNOWN), même quand
        d'autres aléas sont relevés ;
      · occupation du sol : UNE réponse, l'OCS GE à la parcelle (fin de la ligne BD CARTO) ;
      · ravines : le domaine public fluvial de la DEAL (24 communes), plus les seuls tronçons BD TOPO ;
      · commune au RNU : aucune phrase sur l'ER / l'EBC « du PLU »."""
    out: list[dict] = []
    rnu = commune in communes_rnu()
    for l in lines:
        layer = l.get("layer")
        if layer == "ocs_ge":
            out.append(_ligne_ocsge(db, idu, l))
            continue
        if layer == "ravine":
            out.append(_ligne_ravine_dpf(db, idu, l))
            continue
        if layer == "prescription_plu" and rnu:
            if l.get("result") == "PASS":
                out.append({**l, "detail": "Commune au règlement national d'urbanisme : pas de "
                                           "prescription d'urbanisme locale."})
            else:
                out.append(l)
            continue
        fam = LIGNE_FAMILLE.get(layer)
        if layer == "risques":
            manquent = non_couvertes(db, fam, commune)
            if l.get("result") == "PASS" and manquent:
                continue                     # remplacée par les lignes « non vérifié » ci-dessous
            if l.get("result") == "PASS":
                # le run servi est FIGÉ : son « aucun aléa » peut précéder un chargement (Saint-Denis,
                # aléa MVT chargé le 01/12/2026 : AI0197 disait « Aucun risque PPR/aléa intersecté » à côté
                # d'un aléa fort à 17,8 %). Revérifié EN DIRECT ; s'il y a quelque chose, on le nomme.
                vivant = _aleas_vivants(db, idu)
                if vivant:
                    out.append({**l, "result": "SOFT_FLAG", "severity": "moyen", "detail": vivant})
                    continue
            out.append(l)
            continue
        if fam and l.get("result") == "PASS" and non_couvertes(db, fam, commune):
            cle = non_couvertes(db, fam, commune)[0]
            out.append({**l, "result": "UNKNOWN", "detail": phrase(cle)})
            continue
        out.append(l)
    # risques : chaque famille non couverte est dite, une ligne par famille
    gabarit = next((l for l in lines if l.get("layer") == "risques"), None)
    for cle in non_couvertes(db, LIGNE_FAMILLE["risques"], commune):
        out.append({**(gabarit or {"axis": "q", "onglet": "risques", "weight": None,
                                   "source_table": None, "source_id": None, "date": None,
                                   "millesime_amont": None}),
                    "layer": "risques", "result": "UNKNOWN", "severity": None,
                    "detail": phrase(cle), "source": "DEAL Réunion — PPR / aléas"})
    return out


# ── filtres d'exclusion (carte, Copilote) ─────────────────────────────────────────────────────

def communes_non_couvertes_pour_flags(db, flags: list[str]) -> list[str]:
    """Communes où l'EXCLUSION d'un flag ne peut pas être affirmée (familles non couvertes) : un
    filtre « sans X » les écarte au lieu d'y présenter des parcelles comme « sans X »."""
    noms = communes(db)
    out: set[str] = set()
    for fl in flags:
        for cle in FLAG_FAMILLE.get(fl, ()):
            cov = communes_couvertes(db, cle)
            out |= {c for c in noms if c not in cov}
    return sorted(out)


# ── grille (lot 2 — commande ``labuse couverture``) ───────────────────────────────────────────

def _surfaces_parcelles(db) -> tuple[dict[str, float], dict[str, int]]:
    def _f():
        a: dict[str, float] = {}
        if _a_table(db, "mvt_communes"):
            a = {c: float(s) for c, s in db.execute(text(
                "SELECT commune, ST_Area(ST_Transform(ST_BuildArea(geom_3857), 2975)) FROM mvt_communes"))}
        p = {c: int(n) for c, n in db.execute(text("SELECT commune, count(*) FROM parcels GROUP BY 1"))}
        return a, p
    return _cache(("surf",), _f)


SEUIL_FAIBLE = 0.1   # part attendue (parcelles ET surface) en deçà de laquelle une commune est « anormalement faible »


def grille(db) -> list[dict]:
    """Une ligne par famille : comptes par commune, communes couvertes, attendues, manquantes, faibles,
    et ``echec`` (famille attendue sur toute l'île avec une commune vide ou anormalement faible, hors
    exceptions justifiées)."""
    noms = communes(db)
    rnu = communes_rnu()
    surf, parc = _surfaces_parcelles(db)
    S, P = sum(surf.values()) or 1.0, sum(parc.values()) or 1
    lignes: list[dict] = []
    for cle, fam in FAMILLES.items():
        comptes = comptes_par_commune(db, cle)
        tot = sum(comptes.values())
        if fam.attendu == ILE:
            attendues = [c for c in noms if c not in fam.exceptions]
        elif fam.attendu == A_PLU:
            attendues = [c for c in noms if c not in rnu]
        else:
            attendues = []
        vides = [c for c in attendues if comptes.get(c, 0) == 0]
        faibles = []
        if tot and fam.attendu == ILE:
            for c in attendues:
                n = comptes.get(c, 0)
                if c in fam.faibles_justifies:
                    continue
                if n and (n / tot) / (parc.get(c, 0) / P or 1) < SEUIL_FAIBLE \
                        and (n / tot) / ((surf.get(c, 0) / S) or 1) < SEUIL_FAIBLE:
                    faibles.append(c)
        lignes.append({
            "famille": cle, "libelle": fam.libelle, "source_id": fam.source_id, "mode": fam.mode,
            "attendu": fam.attendu, "justification": fam.justification, "total": tot,
            "par_commune": comptes,
            "couvertes": sorted(communes_couvertes(db, cle)),
            "vides": vides, "faibles": faibles,
            "echec": bool(fam.attendu == ILE and (vides or faibles)),
            "lacune_amont": bool(fam.attendu == A_PLU and vides),
        })
    return lignes


# ── page Données (admin) : couverture par source, à côté de la fraîcheur ─────────────────────

def communes_presentes(db, cle: str) -> frozenset[str]:
    """Communes où la famille a AU MOINS UN objet (EXISTS par commune — léger, pour l'affichage)."""
    fam = FAMILLES[cle]
    if not fam.sql:
        return frozenset()

    def _f():
        if _a_table(db, "mvt_communes"):
            return frozenset(c for (c,) in db.execute(text(
                f"{_POLY} SELECT c.commune FROM c WHERE EXISTS (SELECT 1 FROM spatial_layers s "
                f"WHERE {fam.sql} AND ST_Intersects(s.geom_2975, c.g))")).all())
        return frozenset(c for c, n in comptes_par_commune(db, cle).items() if n > 0)
    return _cache(("presentes", cle), _f)


def attendues(db, cle: str) -> list[str]:
    fam = FAMILLES[cle]
    noms = communes(db)
    if fam.attendu == ILE:
        return [c for c in noms if c not in fam.exceptions]
    if fam.attendu == A_PLU:
        return [c for c in noms if c not in communes_rnu()]
    return []


def resume_par_source(db) -> dict[int, dict]:
    """data_sources.id → couverture réelle : communes présentes / attendues, état, communes manquantes.
    État : ``complete`` · ``lacune_amont`` (communes à PLU non publiées par le producteur) · ``echec``
    (source attendue sur toute l'île avec une commune vide) · ``selon_objet`` (présente là où l'objet
    existe). Mémorisé (TTL)."""
    def _f():
        out: dict[int, dict] = {}
        for cle, fam in FAMILLES.items():
            if fam.source_id is None:
                continue
            try:
                pres = communes_presentes(db, cle)
            except Exception:  # noqa: BLE001
                _rollback(db)
                continue
            att = attendues(db, cle)
            manq = [c for c in att if c not in pres]
            etat = ("echec" if fam.attendu == ILE and manq else
                    "lacune_amont" if fam.attendu == A_PLU and manq else
                    "complete" if att else "selon_objet")
            item = {"famille": cle, "presentes": len(pres), "attendues": len(att) or None,
                    "manquantes": manq, "etat": etat}
            prec = out.get(fam.source_id)
            rang = {"echec": 0, "lacune_amont": 1, "selon_objet": 2, "complete": 3}
            if prec is None or rang[etat] < rang[prec["etat"]]:
                out[fam.source_id] = {**item, "familles": (prec or {}).get("familles", []) + [cle]}
            else:
                prec["familles"].append(cle)
        return out
    return dict(_cache(("resume_sources",), _f))


_calcul_en_cours = {"actif": False}


def resume_par_source_si_pret() -> dict[int, dict] | None:
    """Pour un écran : le résumé s'il est en mémoire, sinon None et un calcul lancé en arrière-plan
    (session courte dédiée) — la page ne bloque jamais sur les 30 s du calcul à froid."""
    hit = _memo.get(("resume_sources",))
    if hit and time.monotonic() - hit[0] < _TTL_S:
        return dict(hit[1])
    if not _calcul_en_cours["actif"]:
        import threading

        def _run():
            _calcul_en_cours["actif"] = True
            try:
                from .db import session_scope
                with session_scope() as s:
                    resume_par_source(s)
            except Exception:  # noqa: BLE001 — l'écran dira « calcul en cours », jamais un crash
                pass
            finally:
                _calcul_en_cours["actif"] = False
        threading.Thread(target=_run, name="couverture-resume", daemon=True).start()
    return None


def controler(db) -> dict:
    """Commande ``labuse couverture`` et job de nuit : recalcule la grille, rend le verdict.
    ``ok`` est faux si une famille attendue sur toute l'île a une commune vide ou anormalement faible."""
    g = grille(db)
    echecs = [l for l in g if l["echec"]]
    lacunes = [l for l in g if l["lacune_amont"]]
    return {"ok": not echecs, "grille": g, "echecs": echecs, "lacunes_amont": lacunes}


# ── garde de chargement (lot 2) : jamais moins de communes qu'avant ──────────────────────────

class CouvertureEnBaisse(RuntimeError):
    """Un chargement de ``spatial_layers`` allait publier une couche couvrant MOINS de communes."""


_RE_DELETE = None


#: SOURCES-FIX-4 (décision Vic 07/12/2026, INEC option B) — couches posées SUR le rivage : le contour
#: rétréci de 100 m les manque presque toutes (profils INEC de ~34 m : 132/4 461 le touchent, 3 134 le
#: contour réel). Pour elles la garde compte contre le contour RÉEL et au niveau du kind entier (une
#: classe d'évolution — stable/indéterminé/bande — change légitimement de commune d'un millésime à l'autre).
KINDS_LITTORAUX: frozenset[str] = frozenset({"trait_de_cote", "cinquante_pas", "dpm"})
_POLY_REEL = ("WITH c AS (SELECT commune, ST_Transform(ST_BuildArea(geom_3857), 2975) AS g "
              "FROM mvt_communes)")


def _communes_kind_raw(cur, kind: str, subtype: str | None) -> set[str]:
    """Communes couvertes par un couple (``kind``, ``subtype``) — curseur DBAPI brut, dans la
    transaction en cours. Le sous-type compte : recharger les aléas d'une commune ne doit pas lui faire
    perdre l'INONDATION parce que le mouvement de terrain, lui, est revenu. Couches littorales
    (``KINDS_LITTORAUX``) : contour réel, kind entier."""
    littoral = kind in KINDS_LITTORAUX
    st = "TRUE" if littoral else "s.subtype IS NOT DISTINCT FROM %(st)s"
    cur.execute("SELECT to_regclass('mvt_communes') IS NOT NULL")
    if cur.fetchone()[0]:
        cur.execute((_POLY_REEL if littoral else _POLY)
                    + " SELECT c.commune FROM c WHERE EXISTS (SELECT 1 FROM spatial_layers s "
                    f"WHERE s.kind = %(k)s AND {st} AND ST_Intersects(s.geom_2975, c.g))",
                    {"k": kind, "st": subtype})
    else:
        cur.execute(f"SELECT DISTINCT s.commune FROM spatial_layers s WHERE s.kind = %(k)s AND {st} "
                    "AND s.commune IS NOT NULL", {"k": kind, "st": subtype})
    return {r[0] for r in cur.fetchall()}


#: Décision Vic 08/12/2026 — la bande littorale (lue par la fiche : `trait_de_cote`, sous-types
#: ci-dessous) ne doit plus pouvoir fondre sans bruit : l'INEC 2026 (petits profils de ~700 m²) l'avait
#: réduite à presque rien dans les classes de la bande. Après un chargement, si la surface de bande d'UNE
#: commune chute de plus de 30 %, le chargement est refusé (aucune dérogation par
#: `couverture_baisse_autorisee` : il faut un geste propre, `bande_baisse_autorisee`).
BANDE_LITTORALE_SUBTYPES: tuple[str, ...] = ("bande_courte", "bande_longue")
BANDE_BAISSE_MAX = 0.30


class BandeLittoraleEnBaisse(CouvertureEnBaisse):
    """Un chargement allait réduire de plus de 30 % la surface de bande littorale d'une commune."""


def surfaces_bande_par_commune(cur) -> dict[str, float]:
    """Surface (m², EPSG:2975) de la bande littorale par commune — curseur DBAPI brut, transaction en
    cours. Union des polygones de bande ∩ contour communal réel ; sans contours : colonne commune."""
    st = ", ".join(f"'{x}'" for x in BANDE_LITTORALE_SUBTYPES)
    cur.execute("SELECT to_regclass('mvt_communes') IS NOT NULL")
    if cur.fetchone()[0]:
        cur.execute(_POLY_REEL + ", b AS (SELECT ST_Union(ST_MakeValid(geom_2975)) AS g FROM spatial_layers "
                    f"WHERE kind = 'trait_de_cote' AND subtype IN ({st})) "
                    "SELECT c.commune, ST_Area(ST_Intersection(c.g, b.g)) FROM c, b "
                    "WHERE b.g IS NOT NULL AND ST_Intersects(c.g, b.g)")
    else:
        cur.execute("SELECT commune, sum(ST_Area(geom_2975)) FROM spatial_layers "
                    f"WHERE kind = 'trait_de_cote' AND subtype IN ({st}) AND commune IS NOT NULL GROUP BY 1")
    return {r[0]: float(r[1] or 0) for r in cur.fetchall()}


def chutes_bande(avant: dict[str, float], apres: dict[str, float],
                 seuil: float = BANDE_BAISSE_MAX) -> dict[str, tuple[float, float]]:
    """Communes dont la bande perd plus de ``seuil`` (fraction) : {commune: (avant, après)}."""
    return {c: (a, apres.get(c, 0.0)) for c, a in sorted(avant.items())
            if a > 0 and apres.get(c, 0.0) < a * (1 - seuil)}


def _garde_bande_active(conn) -> bool:
    import os
    if conn.info.get("bande_baisse_autorisee"):
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") and not conn.info.get("couverture_garde_forcee"):
        return False
    return True


def _garde_active(conn) -> bool:
    import os
    if conn.info.get("couverture_baisse_autorisee") or os.environ.get("LABUSE_COUVERTURE_BAISSE_AUTORISEE") == "1":
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") and not conn.info.get("couverture_garde_forcee"):
        return False
    return True


def installer_garde_spatial(engine) -> None:
    """Pose, sur un moteur, la garde « jamais moins de communes qu'avant » pour TOUS les chargeurs de
    ``spatial_layers`` (ils purgent une couche par ``DELETE FROM spatial_layers WHERE …`` puis la
    rechargent) : avant la première purge d'un ``kind`` dans une transaction, ses communes couvertes
    sont photographiées ; au COMMIT, elles sont recomptées — une commune perdue lève
    ``CouvertureEnBaisse`` et la transaction est annulée (rien n'est publié). Une suppression VOULUE
    passe par ``conn.info['couverture_baisse_autorisee'] = True`` ou l'environnement
    ``LABUSE_COUVERTURE_BAISSE_AUTORISEE=1`` (geste explicite, jamais par défaut)."""
    import re
    from sqlalchemy import event

    global _RE_DELETE
    _RE_DELETE = re.compile(r"^\s*DELETE\s+FROM\s+spatial_layers\b(.*)$", re.I | re.S)

    @event.listens_for(engine, "before_cursor_execute")
    def _avant_purge(conn, cursor, statement, parameters, context, executemany):
        m = _RE_DELETE.match(statement or "")
        if not m or executemany:
            return
        communes_on, bande_on = _garde_active(conn), _garde_bande_active(conn)
        if not (communes_on or bande_on):
            return
        cur = conn.connection.dbapi_connection.cursor()
        try:
            cur.execute("SELECT DISTINCT kind, subtype FROM spatial_layers " + m.group(1), parameters)
            couples = cur.fetchall()
            if communes_on:
                snap = conn.info.setdefault("couverture_avant", {})
                for k, st in couples:
                    if (k, st) not in snap:
                        snap[(k, st)] = _communes_kind_raw(cur, k, st)
            if (bande_on and "bande_avant" not in conn.info
                    and any(k == "trait_de_cote" for k, _ in couples)):
                conn.info["bande_avant"] = surfaces_bande_par_commune(cur)
        finally:
            cur.close()

    @event.listens_for(engine, "commit")
    def _au_commit(conn):
        bande = conn.info.pop("bande_avant", None)
        if bande and _garde_bande_active(conn):
            cur = conn.connection.dbapi_connection.cursor()
            try:
                chutes = chutes_bande(bande, surfaces_bande_par_commune(cur))
            finally:
                cur.close()
            if chutes:
                conn.info.pop("couverture_avant", None)
                raise BandeLittoraleEnBaisse(
                    "chargement refusé : la bande littorale perdrait plus de 30 % de sa surface — "
                    + " ; ".join(f"{c} {a:,.0f} → {b:,.0f} m²".replace(",", " ")
                                 for c, (a, b) in chutes.items()))
        snap = conn.info.pop("couverture_avant", None)
        if not snap or not _garde_active(conn):
            return
        cur = conn.connection.dbapi_connection.cursor()
        try:
            pertes = {}
            for (k, st), avant in snap.items():
                apres = _communes_kind_raw(cur, k, st)
                if avant - apres:
                    pertes[f"{k}/{st}" if st else k] = sorted(avant - apres)
        finally:
            cur.close()
        if pertes:
            raise CouvertureEnBaisse(
                "chargement refusé : la couche couvrirait moins de communes qu'avant — "
                + " ; ".join(f"{k} perd {', '.join(v)}" for k, v in pertes.items()))

    @event.listens_for(engine, "rollback")
    def _au_rollback(conn):
        # connexion invalidée (coupure réseau, serveur redémarré) : `conn.info` lève PendingRollbackError ;
        # le hook de rollback ne doit jamais masquer l'erreur d'origine (vu en prod le 08/12 en mesure).
        try:
            info = conn.info
        except Exception:  # noqa: BLE001
            return
        info.pop("couverture_avant", None)
        info.pop("bande_avant", None)
