"""ANNONCE-5 — le document « Analyse d'annonce » REFONDU (miroir de l'outil Analyser une annonce).

Famille UNITAIRE (aucun marqueur db/local/reel/network → tourne dans le filet pre-push) : on teste
l'ASSEMBLAGE HTML (pur, sans base) des deux variantes à partir du RAPPORT (le point unique écran == PDF),
les garde-fous du mandat, et les helpers PURS du rapport. Le bout-en-bout (rapport_parcelle /
rapport_lien → base + WeasyPrint) est joué à la recette.

Garde-fous vérifiés ici :
  · « jamais un champ vide imprimé » — une valeur absente ne produit NI « — » NI case vide ;
  · le PDF outil == PDF Docs — même route, même builder, donc HTML DÉTERMINISTE à entrées égales ;
  · variante parcelle = 2 pages (saut `.apage2`) ; estimation + valeur indicative + comparables ;
  · variante lien = deux lectures CHIFFRÉES (bâti % + foncière €) + bloc commune complet + encart ;
  · le message d'échec du lien est IDENTIQUE à celui de l'outil (frontend messageErreur).
"""
from __future__ import annotations

from datetime import date

from labuse.exports import builder, numeros
from labuse.exports.blocs import annonce as bloc
from labuse.pige.api import (_a_verifier, _classement_phrase, _regles_zone, _risques_rows,
                             _valeur_indicative)

J = date(2026, 10, 27)

_RAPPORT_BATI = {
    "idu": "97411000AB0123", "adresse": "12 rue des Camélias", "commune": "Saint-Denis",
    "zone": "UA", "surface_m2": 504.3, "nature_label": "Parcelle bâtie, maison", "exposition": "Sud-Ouest",
    "_ref_droite": "AA-20261027-0123 · 27/10/2026",
    "estimation": {
        "type_comparateur": "bati", "type_bien": "maison", "type_label_pluriel": "maisons",
        "median": 3602, "q1": 3000, "q3": 4200, "n": 42, "radius_m": 500, "periode": [2022, 2025],
        "fiabilite": "limitee", "precision_pct": 32, "commune_fallback": False,
        "comparables": [{"date": "08/2025", "type": "Maison", "surface_m2": 120, "prix_eur": 450000,
                         "prix_m2": 3750, "distance_m": 103}],
        "n_total": 42, "emprise_bati_m2": 197,
        # ESTIMER-2 (D-009, E-021) — la valeur indicative porte la SURFACE servie (ici bâtie de la
        # dernière vente DVF) + son libellé/note, servis à l'identique à l'écran et au PDF.
        "valeur_indicative": {"surface_m2": 150, "eur_m2": 3602, "valeur_eur": 540000,
                              "valeur_basse": 367000, "valeur_haute": 713000,
                              "surface_source": "dvf_vente",
                              "ligne": "Surface bâtie de la dernière vente DVF (2023, 150 m²)",
                              "note": ("Surface bâtie de la dernière vente DVF de la parcelle. "
                                       "Ordre de grandeur, pas un calcul exact.")},
        "lecture_fonciere": {"surface_m2": 504, "eur_m2": 369, "valeur_eur": 186000,
                             "perimetre": "secteur", "pct_du_bati": 26},
        "repere_terrain_nu": {"eur_m2": 369, "n": 15, "perimetre": "secteur", "periode": "2021–2025"},
    },
    "classement": {"bande": "D", "libelle": "Faible",
                   "phrase": ("Classement D · Faible : la hauteur limite : le bâti existant atteint un "
                              "faîtage mesuré de 10,3 m pour 7 m autorisés — pas de marge en surélévation.")},
    "foncier": {"zone": "UA", "commune": "Saint-Denis",
                "regles": [{"cle": "Hauteur maximale", "valeur": "7 m"},
                           {"cle": "Stationnement", "valeur": "1 place / logement"}],
                "parcelle": [{"cle": "Assiette constructible, aléa déduit", "valeur": "1 625 m²"},
                             {"cle": "SDP restante estimée", "valeur": "26 m²"}]},
    "risques": [{"alea": "Inondation", "niveau": "Modéré", "zone_part": "Zone bleue · 100 %",
                 "implique": "Zone bleue du PPR Saint-Denis (2012) — constructible sous prescriptions."},
                {"alea": "Mouvement de terrain", "niveau": "Modéré", "zone_part": "Zone bleue · 100 %",
                 "implique": "Zone bleue du PPR Saint-Denis (2012) — constructible sous prescriptions."}],
    "marche": {"ventes_maison_12m": 289, "median_maison_eur_m2": 3235, "median_appartement_eur_m2": 2600,
               "median_terrain_eur_m2": 459, "evolution_maison_12m_pct": -3.3,
               "serie_maison_5a": [{"annee": 2021, "median": 3031, "n": 5},
                                   {"annee": 2024, "median": 3345, "n": 7},
                                   {"annee": 2025, "median": 3235, "n": 8}]},
    "a_verifier": ["L'état du bâti et les travaux récents, non connus du modèle.",
                   "La conformité du bâti existant avant tout projet d'extension."],
}

_RAPPORT_NUE = {
    "idu": "97413000CX0800", "adresse": None, "commune": "Saint-Leu", "zone": "UD",
    "surface_m2": 1819.0, "nature_label": "Parcelle nue", "exposition": "Ouest",
    "estimation": {"type_comparateur": "terrain_nu", "type_bien": "terrain", "median": 495,
                   "n": 78, "periode": "2021–2025", "perimetre": "secteur", "fiabilite": "moyen",
                   "precision_pct": 19, "commune_fallback": False,
                   "comparables": [{"date": "06/2024", "type": "Terrain", "surface_m2": 850,
                                    "prix_eur": 300000, "prix_m2": 353, "distance_m": 120}],
                   "n_total": 24, "comparables_periode": [2021, 2025],
                   "valeur_indicative": {"surface_m2": 1819, "eur_m2": 495, "valeur_eur": 900000,
                                         "valeur_basse": 729000, "valeur_haute": 1071000},
                   "repere_terrain_nu": {"eur_m2": 495, "n": 78, "perimetre": "secteur"}},
    "classement": {"bande": "C", "libelle": "À étudier",
                   "phrase": "Classement C · À étudier : aucune règle réglementaire ne mord nettement."},
    "foncier": {"zone": "UD", "commune": "Saint-Leu", "regles": [], "parcelle": []},
    "risques": [], "marche": None, "a_verifier": ["La desserte et la viabilisation du terrain."],
}

# CHASSE-4-FIX (C4-003) — une COPROPRIÉTÉ : nature « Copropriété », comparateur APPARTEMENTS, PAS
# d'ordre de grandeur sur l'emprise totale du bâti (`valeur_indicative` absente), la lecture foncière
# reste. Le MOT de fiabilité vient du backend (`fiabilite_mot`), affiché tel quel.
_RAPPORT_COPRO = {
    "idu": "97422000BV2257", "adresse": None, "commune": "Le Tampon", "zone": "Uav",
    "surface_m2": 78.0, "nature_label": "Copropriété", "exposition": "Sud-Ouest",
    "estimation": {
        "nature": "copropriete", "type_comparateur": "bati", "type_bien": "appartement",
        "type_label_pluriel": "appartements", "median": 2558, "q1": 2086, "q3": 2871, "n": 51,
        "radius_m": 500, "periode": [2021, 2025], "fiabilite": "moyen", "precision_pct": 17,
        "commune_fallback": False, "fiabilite_mot": "Moyenne",
        "comparables": [{"date": "08/2025", "type": "Appartement", "surface_m2": 60,
                         "prix_eur": 150000, "prix_m2": 2500, "distance_m": 80}],
        "n_total": 51, "emprise_bati_m2": None, "valeur_indicative": None,
        "lecture_fonciere": {"surface_m2": 78, "eur_m2": 210, "valeur_eur": 16000, "perimetre": "secteur"},
    },
    "classement": {"bande": "0", "libelle": "Non retenue", "phrase": "Classement 0 · Non retenue."},
    "foncier": {"zone": "Uav", "commune": "Le Tampon", "regles": [], "parcelle": []},
    "risques": [{"alea": "Inondation", "niveau": "Modéré", "zone_part": "Zone bleue · 100 %",
                 "implique": "Zone bleue du PPR."}],
    "marche": None, "a_verifier": ["Le règlement de copropriété et les charges."],
}


# ═══════════════════════════════════════ VARIANTE PARCELLE ═══════════════════════════════════════
def test_parcelle_structure_maquette():
    html = bloc.rendu_parcelle(_RAPPORT_BATI, plan_ortho_html="<i>O</i>", plan_zonage_html="<i>Z</i>").replace("\u00a0", " ")
    # en-tête : titre = adresse, sous-titre IDU · zone · surface · nature
    assert "12 rue des Camélias" in html and "97411000AB0123" in html
    assert "Zone UA" in html and "Parcelle bâtie, maison" in html
    # les deux cartes posées dans la grille
    assert '<div class="amaps">' in html and "<i>O</i>" in html and "<i>Z</i>" in html
    # 6 tuiles + estimation + fiabilité RECALIBRÉE sur le segment (maison 32 % → Limitée) + précision.
    # DOCS-1 (décision Vic) — l'Estimer ne porte plus le classement d'opportunité interne (« Classement
    # D · Faible ») : on garde le MOTIF factuel (la contrainte réelle), sans le préfixe de classement.
    assert "Sud-Ouest" in html
    assert "Classement D" not in html and "hauteur limite" in html
    assert "3 602 €/m²" in html and "Fiabilité Limitée" in html
    assert "Précision mesurée sur les ventes 2025 : ±32 %" in html
    # ESTIMER-2 — ORDRE DE GRANDEUR : la SURFACE servie est dite (ici bâtie de la dernière vente DVF),
    # montants arrondis au millier, fourchette élargie. Le libellé vient du back (`ligne`), identique au PDF.
    assert "Ordre de grandeur du bien" in html and "540 000 €" in html
    assert "Surface bâtie de la dernière vente DVF (2023, 150 m²)" in html and "× 3 602 €/m²" in html
    assert "367 000 – 713 000 €" in html
    # la mention d'incertitude (note servie par le back) est imprimée
    assert "Ordre de grandeur, pas un calcul exact" in html
    # lecture FONCIÈRE à côté de la lecture bâti (comme la variante lien)
    assert "Lecture foncière" in html and "186 000 €" in html and "26 % de l" in html
    # tableau des comparables + total
    assert "Les 8 ventes les plus ressemblantes retenues" in html and "08/2025" in html and "103 m" in html
    # CHASSE-4-FIX (C4-005) — le périmètre des comparables est DIT avec le rayon réel (radius_m = 500 m).
    assert "41 autres ventes de maisons à moins de 500 m" in html and "Source : DVF, ventes de maisons" in html
    # page 2 : foncier + classement DÉRIVÉ DES RÈGLES + risques UNE LIGNE PAR ALÉA + marché + à vérifier
    assert '<div class="apage2">' in html
    assert "Le foncier" in html and "Hauteur maximale" in html and "Assiette constructible, aléa déduit" in html
    assert "la hauteur limite" in html and "10,3 m pour 7 m autorisés" in html   # nomme la règle qui limite
    assert "Aléas naturels" in html and "Inondation" in html and "Mouvement de terrain" in html
    assert "Zone bleue · 100 %" in html and "constructible sous prescriptions" in html
    assert "Le marché · Saint-Denis" in html and "3 235 €/m²" in html
    assert "Prix médian maison" in html and 'class="barchart"' in html     # graphique 5 ans
    assert "reste à vérifier" in html and "état du bâti" in html  # items esc(apostrophe → &#x27;)


def test_parcelle_nue_titre_et_comparables_terrain():
    """Parcelle NUE : titre « Parcelle CX0800 · Saint-Leu » + tableau des ventes de TERRAIN NU (via
    dvf_mutations_parcelle), ordre de grandeur arrondi, pas de lecture foncière séparée."""
    html = bloc.rendu_parcelle(_RAPPORT_NUE, plan_ortho_html="", plan_zonage_html="").replace("\u00a0", " ")
    assert "Parcelle CX0800" in html and "Saint-Leu" in html  # titre sans adresse (esc_noms span nb)
    assert "495 €/m²" in html and "Ordre de grandeur du terrain" in html and "900 000 €" in html
    assert "Ventes de terrain nu du secteur" in html and "06/2024" in html and "Terrain" in html
    assert "Source : DVF, ventes de terrain nu" in html
    assert "Lecture foncière" not in html                    # la nue EST foncière (pas de double lecture)


def test_parcelle_copropriete():
    """CHASSE-4-FIX (C4-003) — une copropriété : nature « Copropriété », comparée aux APPARTEMENTS, PAS
    d'ordre de grandeur sur l'emprise totale (aucun bien unique), la LECTURE FONCIÈRE reste."""
    html = bloc.rendu_parcelle(_RAPPORT_COPRO, plan_ortho_html="", plan_zonage_html="").replace(" ", " ")
    assert "Copropriété" in html                                   # nature (sous-titre)
    assert "comparée aux ventes d'<b>appartements</b>" in html     # comparateur appartements, élision
    assert "Ordre de grandeur du bien" not in html                 # pas de bien unique à valoriser
    assert "Lecture foncière" in html and "16 000 €" in html       # la lecture foncière reste
    assert "Fiabilité Moyenne" in html                             # mot servi par le backend


def test_fiabilite_mot_est_servi_tel_quel():
    """CHASSE-4-FIX (C4-001) — le PDF AFFICHE `fiabilite_mot` du backend tel quel, sans retraduire : même
    si l'ancien champ `fiabilite` dit autre chose, c'est le mot servi qui s'affiche (source unique)."""
    r = {**_RAPPORT_BATI, "estimation": {**_RAPPORT_BATI["estimation"],
                                          "fiabilite": "fiable", "fiabilite_mot": "Limitée"}}
    html = bloc.rendu_parcelle(r, plan_ortho_html="", plan_zonage_html="").replace(" ", " ")
    assert "Fiabilité Limitée" in html and "Fiabilité Élevée" not in html


def test_parcelle_jamais_un_champ_vide():
    """Tuiles/lignes sans valeur OMISES ; jamais une case de tuile vide ni un « — » imprimé."""
    r = {**_RAPPORT_BATI, "exposition": None,
         "classement": {"bande": None, "libelle": None, "phrase": None},
         "foncier": {"zone": "UA", "commune": "Saint-Denis", "regles": [], "parcelle": []},
         "marche": None, "risques": []}
    html = bloc.rendu_parcelle(r, plan_ortho_html="", plan_zonage_html="").replace("\u00a0", " ")
    assert "Exposition" not in html                       # tuile absente
    assert '<div class="v"></div>' not in html            # jamais une case de tuile vide
    assert "Le foncier" not in html                       # section vide → disparaît
    assert "Aléas naturels" not in html and "À savoir aussi" not in html and "Le marché" not in html


def test_parcelle_estimation_absente_est_sourcee():
    r = {**_RAPPORT_BATI, "estimation": {"type_comparateur": "bati", "median": None,
                                          "note": "Pas assez de ventes comparables dans le secteur."}}
    html = bloc.rendu_parcelle(r, plan_ortho_html="", plan_zonage_html="").replace("\u00a0", " ")
    assert "Estimation du prix" in html and "Pas assez de ventes comparables" in html
    assert "€/m²" not in html.split("Estimation du prix")[1].split("apage2")[0]


# ═══════════════════════════════════════ VARIANTE LIEN ═══════════════════════════════════════════
_RAPPORT_LIEN = {
    "annonce": {"type": "maison", "prix": 360000, "surface_hab": 134.0, "surface_terrain": 625.0,
                "pieces": 6, "prix_m2": 2687, "commune": "La Possession", "releve_le": "2026-10-28",
                "url": "https://www.leboncoin.fr/ad/ventes_immobilieres/1234567890",
                "description": "Maison F6 sur terrain plat de 625 m², 3 chambres à l'étage, garage double."},
    "lectures": {
        "bati": {"calculable": True, "ecart_pct": -28, "referentiel_eur_m2": 3728, "n": 114,
                 "type_label_pluriel": "maisons", "periode": 2021},
        "fonciere": {"terrain_m2": 625, "terrain_eur_m2": 474, "valeur_eur": 296250, "pct_du_prix": 82,
                     "conclusion": "Le terrain seul vaut 82 % du prix demandé : bien à valeur surtout foncière."},
    },
    "commune": {"commune": "La Possession", "ventes_maison_12m": 114, "median_maison_eur_m2": 3728,
                "median_terrain_eur_m2": 474, "evolution_maison_12m_pct": 2.2, "permis_12m": 31,
                "plu_statut": "à jour", "aleas": ["inondation", "mouvement de terrain"], "parc_national": True},
    "_ref_droite": "AA-20261027-1234567890 · 27/10/2026",
}


def test_lien_deux_lectures_chiffrees():
    html = bloc.rendu_lien(_RAPPORT_LIEN, plan_commune_html="<b>carte</b>", releve_html="Annonce Leboncoin").replace("\u00a0", " ")
    assert "Maison 6 pièces · La Possession" in html
    # ce que dit l'annonce + extrait en base (2 lignes max)
    assert "Prix demandé" in html and "360 000 €" in html and "6" in html
    assert "Maison F6 sur terrain plat" in html and "extrait, texte complet sur l'annonce" in html
    # DEUX lectures CHIFFRÉES
    assert "Lecture bâti" in html and "-28 %" in html and "face aux maisons de la commune" in html
    assert "Repère communal · surface de terrain déclarée" in html and "296 250 €" in html
    assert "625 m² × 474 €/m² de terrain nu" in html
    assert "Le terrain seul vaut 82 % du prix demandé : bien à valeur surtout foncière." in html
    assert "Fiabilité Limitée" in html
    # bloc commune COMPLET : ventes, médianes, évolution, PLU, aléas, permis
    assert "La commune · La Possession" in html
    assert "3 728 €/m²" in html and "474 €/m²" in html and "+2,2 %" in html
    assert "à jour" in html and "inondation, mouvement de terrain" in html
    assert "cœur de parc" in html and "Permis déposés, 12 mois" in html and "31" in html
    # encart vers le rapport complet
    assert "Pour le rapport complet sur 2 pages" in html and "C'est cette parcelle" in html
    assert "carte" in html                      # la carte commune insérée dans .lienmap


def test_construire_lien_document_deterministe():
    res1 = builder.construire_analyse_annonce_lien(_RAPPORT_LIEN, jour=J)
    res2 = builder.construire_analyse_annonce_lien(_RAPPORT_LIEN, jour=J)
    assert res1.html == res2.html                    # même entrée → même HTML (PDF outil == PDF Docs)
    assert "Estimer un bien" in res1.cartouche.doc_title   # RECETTE-4 — titre PDF renommé
    assert res1.numero == "AA-20261027-1234567890"   # E4 — identifiant ENTIER du list_id (cohérent avec _ref_droite)
    assert "Voir l'annonce" in res1.html and "leboncoin.fr/ad" in res1.html
    # DOCS-DA-1 (V11) — pied UNIFORME, une ligne, pour tous les documents (l'attribution « DVF · Radar »
    # et la mention « avis de valeur » vivent dans le CORPS de l'Estimer, plus au pied).
    assert "Document d'information" in res1.cartouche.doc_foot
    assert "conseil juridique" in res1.cartouche.doc_foot
    assert "Généré via LABUSE" not in res1.html


# ═══════════════════════════════════════ HELPERS PURS ═══════════════════════════════════════════
def test_valeur_indicative_ordre_de_grandeur_arrondi():
    """ANNONCE-5-FIX — ORDRE DE GRANDEUR : montants arrondis au millier, fourchette élargie par l'écart
    mesuré du segment (ecart_pct), jamais surface × Q1/Q3."""
    vi = _valeur_indicative(197, 3528, 32)   # 197 × 3528 = 694 ... → 695 000 ; ±32 %
    assert vi["valeur_eur"] == 695000 and vi["valeur_eur"] % 1000 == 0
    assert vi["valeur_basse"] % 1000 == 0 and vi["valeur_haute"] % 1000 == 0
    assert vi["valeur_basse"] < vi["valeur_eur"] < vi["valeur_haute"]
    assert _valeur_indicative(None, 3528, 32) is None          # pas de surface → pas de ligne
    assert _valeur_indicative(197, None, 32) is None            # pas de médiane → pas de ligne
    assert "valeur_basse" not in _valeur_indicative(1819, 495, None)  # sans écart : pas de fourchette


def test_classement_phrase_nomme_la_regle_qui_limite():
    """ANNONCE-5-FIX — la phrase DÉRIVE DES RÈGLES : elle nomme la contrainte chiffrée, ou dit qu'aucune
    ne mord (jamais une phrase qui contredit le tableau)."""
    d = _classement_phrase("D", "Faible", {"regle": "hauteur", "detail": "la hauteur limite : 10 m pour 7 m."})
    assert d == "Classement D · Faible : la hauteur limite : 10 m pour 7 m."
    aucune = _classement_phrase("D", "Faible", {})
    assert "aucune règle" in aucune and "contredit" not in aucune   # pas de contradiction, dit « aucune »
    assert _classement_phrase(None, None, {}) is None
    assert "analyse incomplète" in _classement_phrase("NC", "Analyse incomplète", {}).lower()


def test_risques_rows_une_ligne_par_alea_sans_doublon():
    """ANNONCE-5-FIX — les entrées Géorisques « Aléa X » et les entrées « PPR — zone » du MÊME aléa
    fusionnent en UNE ligne par aléa (plus de doublon DEAL/PPR), avec zone PPR + part + implication."""
    fiche = {"aleas": {"n": 4, "liste": [
        {"nature": "Aléa inondation", "niveau": "fort", "part_pct": 23, "source": "DEAL"},
        {"nature": "Aléa mouvement_terrain", "niveau": "fort", "part_pct": 23, "source": "DEAL"},
        {"nature": "PPR — zone rouge", "part_pct": 23, "ppr": [{"document": "PPR", "approbation": "2015-11-23"}]},
        {"nature": "PPR — zone bleue", "part_pct": 8, "ppr": [{"document": "PPR", "approbation": "2015-11-23"}]},
    ]}}
    rows = _risques_rows(fiche, "Saint-Leu")
    assert len(rows) == 2                                        # 4 entrées → 2 aléas (plus de doublon)
    noms = {r["alea"] for r in rows}
    assert noms == {"Inondation", "Mouvement de terrain"}
    assert all(r["niveau"].startswith("Fort") for r in rows)    # intensité Géorisques (+ part, C5)
    # EXPORTS-FIX-3 LOT 3 (#3) — la zone PPR (rouge, 23 % de la PARCELLE) est UNE : dite UNE SEULE fois
    # (sur le 1ᵉʳ aléa), pas répétée « 23 % par aléa ».
    assert rows[0]["zone_part"] == "Zone rouge · 23 %"
    assert rows[1]["zone_part"] is None
    # EXPORTS-FIX-3 LOT 3 (#1, relecture 6) — SEULE la ligne qui PORTE la zone rouge (celle qui affiche
    # `zone_part`) mentionne la zone rouge ; l'aléa SUIVANT, hors zone rouge sur la parcelle (sur BI0351
    # l'aléa faible couvre les 69 % complémentaires, 0 m² dans le rouge), ne la mentionne PAS.
    assert "Zone rouge du PPR Saint-Leu (2015)" in rows[0]["implique"]
    assert "zone rouge" not in rows[1]["implique"].lower()
    assert "hors zonage PPR" in rows[1]["implique"]
    assert _risques_rows({"aleas": {"n": 0, "liste": []}}, "X") == []


def test_risques_rows_ppr_multirisque_rattache_tous_les_aleas_nommes():
    """CAPACITE-1 (B2) — un PPR MULTI-RISQUE (INONDATION_MOUVEMENT_DE_TERRAIN, cas BI0351) rattache sa
    zone rouge à inondation ET à mouvement de terrain (les aléas que son libellé NOMME), jamais à la
    seule « Inondation » par défaut. La part (31 %) est dite une seule fois ; le niveau affiché par aléa
    est le plus FORT, pas « faible »."""
    fiche = {"aleas": {"n": 4, "liste": [
        {"nature": "PPR — zone rouge", "part_pct": 31,
         "libelle": ("PPR inondation et mouvement de terrain — zone rouge sur 31 % de la parcelle : "
                     "partie INCONSTRUCTIBLE (interdiction, C. env. L562-1)."),
         "ppr": [{"document": "PPR", "approbation": "2018-07-13"}]},
        {"nature": "Aléa mouvement de terrain", "niveau": "fort", "part_pct": 4, "source": "DEAL"},
        {"nature": "Aléa mouvement de terrain", "niveau": "faible", "part_pct": 69, "source": "DEAL"},
        {"nature": "Aléa inondation", "niveau": "fort", "part_pct": 7, "source": "DEAL"},
    ]}}
    rows = _risques_rows(fiche, "La Possession")
    by = {r["alea"]: r for r in rows}
    assert {"Inondation", "Mouvement de terrain"} <= set(by)
    # les DEUX aléas que la zone rouge nomme la portent (jamais « mouvement de terrain hors zonage PPR »)
    assert "rouge" in (by["Inondation"]["zone_part"] or "").lower()
    assert "rouge" in (by["Mouvement de terrain"]["zone_part"] or "").lower()
    assert "Zone rouge du PPR" in by["Inondation"]["implique"]
    assert "Zone rouge du PPR" in by["Mouvement de terrain"]["implique"]
    assert "hors zonage PPR" not in by["Mouvement de terrain"]["implique"]
    # la part 31 % est dite UNE fois (pas de cumul 31 % + 31 %)
    parts = [r["zone_part"] for r in rows if r["zone_part"] and "%" in r["zone_part"]]
    assert len(parts) == 1 and "31" in parts[0]
    # CAPACITE-1 (C5) — le mouvement de terrain affiche TOUS ses niveaux avec leur part, fort d'abord
    _mvt = by["Mouvement de terrain"]["niveau"]
    assert _mvt.startswith("Fort 4 %") and "Faible 69 %" in _mvt
    # CAPACITE-1 (D5) — la zone rouge (31 %) recouvre le FORT (4 %), pas le FAIBLE (69 %, hors zone rouge)
    assert "Fort 4 % (zone rouge)" in _mvt and "Faible 69 % (hors zone rouge)" in _mvt


def test_risques_rows_zone_rouge_par_recouvrement_mesure():
    """CAPACITE-1 (E3) — « en zone »/« hors zone » vient du RECOUVREMENT MESURÉ (part_rouge_pct), pas du
    cumul de pourcentages. Cas où les deux divergent : un niveau TRÈS étendu mais HORS du rouge
    (fort 50 %, recouvrement 0) reste « hors zone » ; un niveau PETIT entièrement dans le rouge
    (moyen 10 %, recouvrement 10) est « en zone » — le cumul fort→faible aurait mis les deux hors."""
    fiche = {"aleas": {"n": 3, "liste": [
        {"nature": "PPR — zone rouge", "part_pct": 40,
         "libelle": "PPR mouvement de terrain — zone rouge sur 40 % de la parcelle : partie INCONSTRUCTIBLE.",
         "ppr": [{"document": "PPR", "approbation": "2018-07-13"}]},
        {"nature": "Aléa mouvement de terrain", "niveau": "fort", "part_pct": 50,
         "part_rouge_pct": 0, "source": "DEAL"},
        {"nature": "Aléa mouvement de terrain", "niveau": "moyen", "part_pct": 10,
         "part_rouge_pct": 10, "source": "DEAL"},
    ]}}
    _mvt = {r["alea"]: r for r in _risques_rows(fiche, "X")}["Mouvement de terrain"]["niveau"]
    assert "Fort 50 % (hors zone rouge)" in _mvt   # grand mais hors du rouge (mesuré 0)
    assert "Moyen 10 % (zone rouge)" in _mvt        # petit mais dans le rouge (mesuré 10)


def test_a_verifier_derive_des_donnees_max_3():
    batie = _a_verifier({"aleas": {"n": 1}}, "bati_max", "Uh")
    assert len(batie) <= 3 and any("bâti" in p for p in batie) and any("PPR" in p for p in batie)
    nue = _a_verifier({"aleas": {"n": 0}}, "nu", "UD")
    assert len(nue) <= 3 and any("viabilisation" in p or "desserte" in p for p in nue)


def test_regles_zone_omet_les_non_calibrees():
    """Les règles viennent du calibrage (resolve_zone, config, sans base) ; une zone inconnue → []."""
    assert _regles_zone(None, "Saint-Denis") == []
    assert _regles_zone("ZONE_INEXISTANTE_XYZ", "Saint-Denis") == []


# ═══════════════════════════════════ CADRE / NUMÉRO / MESSAGES ═══════════════════════════════════
def test_parcelle_dans_cadre_detecte_debordement():
    assert not builder._parcelle_dans_cadre([[(100, -5), (200, -5), (200, 210)]], 720, 200, 3.0)
    assert not builder._parcelle_dans_cadre([[(-5, 50), (730, 50), (730, 150)]], 720, 200, 3.0)
    assert builder._parcelle_dans_cadre([[(50, 20), (300, 20), (300, 180), (50, 180)]], 720, 200, 3.0)
    assert not builder._parcelle_dans_cadre([], 720, 200, 3.0)


def test_plan_cadre_parcelle_allongee_verticalement():
    W, H = 720, 200
    def rendre(zd):
        if zd == 0:
            return {"ok": True, "width": W, "height": H,
                    "parcel_px": [[(350, -30), (370, -30), (370, H + 30), (350, H + 30)]]}
        return {"ok": True, "width": W, "height": H,
                "parcel_px": [[(345, 40), (375, 40), (375, H - 40), (345, H - 40)]]}
    res = builder._choisir_cadre_plan(rendre, marge_px=3.0)
    assert builder._parcelle_dans_cadre(res["parcel_px"], W, H, 3.0)
    assert res["parcel_px"][0][0] == (345, 40)


def test_numero_prefixe_analyse_annonce():
    assert numeros.numero_rapport("analyse-annonce", "97411000AB0123", J) == "AA-20261027-97411000AB0123"


def test_message_echec_lien_identique_a_l_outil():
    from labuse.api.documents import _ANNONCE_ECHEC
    assert _ANNONCE_ECHEC["url_bloquee"] == (
        "Cette annonce n'a pas encore été relevée par LABUSE et Leboncoin bloque sa lecture "
        "automatique. Entrez l'adresse du bien pour l'analyser.")
    assert "pas une annonce exploitable" in _ANNONCE_ECHEC["url_illisible"]
    assert "Collez un lien" in _ANNONCE_ECHEC["url_invalide"]

def test_preemption_reste_hors_du_compteur_des_pieges():
    rapport = {**_RAPPORT_BATI, "pieges_risques": {"n": 0},
               "risques": [{"alea": "Préemption", "autre": True, "implique": "DPU"}]}
    html = bloc.rendu_parcelle(rapport)
    assert '<div class="v">0</div><div class="l">Pièges et risques</div>' in html
    assert "Aléas naturels" not in html
    assert "Préemption" in html.split("À savoir aussi")[1]


def test_estimation_separe_type_et_methode():
    import re
    from labuse.exports.rendu import sans_date_maj
    html = sans_date_maj(bloc.rendu_parcelle(_RAPPORT_BATI))
    assert re.search(r"Maison\s+estimation du prix de ce bien", re.sub("<[^>]+>", "", html))
