"""CIRCUIT-1 lot 1.2/1.3 — LE REGISTRE DES ROBINETS : les 122 endroits qui affichent au moins
un chiffre (ids de robinets.csv, CIRCUIT-0), chacun avec sa catégorie, son parent, sa route,
son mode de rendu et LA LISTE DES CHIFFRES qu'il sert (ids de chiffres.py). Le graphe
réservoir → chiffre → robinet est DÉRIVÉ (cf. __init__.aretes), jamais saisi deux fois.

`hors_registre` (lot 1.3) : ce que le robinet montre n'est PAS un chiffre (tuiles, géométries,
classes réglementaires passe-plat, textes, coordonnées) — la raison est déclarée ici même.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Robinet:
    categorie: str      # fond · couche · outil · fiche · copilote · veille · projets · crm ·
                        # notification · pdf · page_client · admin
    nom: str            # libellé exact de l'écran
    parent: str | None
    route: str          # endpoint API, template, builder PDF, template Brevo
    mode_rendu: str     # template_serveur · json_puis_js · pdf · mail · texte_llm · tuiles
    chiffres: tuple[str, ...] = field(default_factory=tuple)
    hors_registre: str | None = None    # raison si le robinet n'affiche aucun chiffre


R = Robinet


def _r(categorie, nom, parent, route, mode_rendu, chiffres=(), hors_registre=None):
    return Robinet(categorie, nom, parent, route, mode_rendu, tuple(chiffres), hors_registre)


ROBINETS: dict[str, Robinet] = {
 "fond_plan_ign": _r("fond", "Plan IGN v2", None,
    "WMTS GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", "tuiles", chiffres=("tuiles_plan_ign",)),
 "fond_ortho_actuelle": _r("fond", "Actuelle · Ortho Express 2025", None,
    "WMTS ORTHOIMAGERY.ORTHOPHOTOS.ORTHO-EXPRESS.2025", "tuiles", chiffres=("tuiles_ortho_2025",)),
 "fond_ortho_1950": _r("fond", "1950-1965", None,
    "WMTS ORTHOIMAGERY.ORTHOPHOTOS.1950-1965", "tuiles", chiffres=("tuiles_ortho_1950_1965",)),
 "fond_ortho_2000": _r("fond", "2000-2005", None,
    "WMTS ORTHOIMAGERY.ORTHOPHOTOS2000-2005", "tuiles", chiffres=("tuiles_ortho_2000_2005",)),
 "fond_ortho_2006": _r("fond", "2006-2010", None,
    "WMTS ORTHOIMAGERY.ORTHOPHOTOS2006-2010", "tuiles", chiffres=("tuiles_ortho_2006_2010",)),
 "fond_ortho_2011": _r("fond", "2011-2015", None,
    "WMTS ORTHOIMAGERY.ORTHOPHOTOS2011-2015", "tuiles", chiffres=("tuiles_ortho_2011_2015",)),
 "fond_ortho_2016": _r("fond", "2016-2020", None,
    "WMTS ORTHOIMAGERY.ORTHOPHOTOS2016-2020", "tuiles", chiffres=("tuiles_ortho_2016_2020",)),
 "fond_ortho_2021": _r("fond", "2021-2023", None,
    "WMTS ORTHOIMAGERY.ORTHOPHOTOS2021-2023", "tuiles", chiffres=("tuiles_ortho_2021_2023",)),
 "fond_sombre": _r("fond", "Sombre", None,
    "canvas + couches", "json_puis_js", chiffres=(), hors_registre="décor : mode de rendu (canvas), aucune source externe"),
 "fond_clair": _r("fond", "Clair", None,
    "canvas + couches", "json_puis_js", chiffres=(), hors_registre="décor : mode de rendu (canvas), aucune source externe"),
 "couche_verdict": _r("couche", "Verdict · Classement servi", None,
    "tuiles MVT (run servi)", "tuiles", chiffres=("tier_opportunite", "verdict_couche",)),
 "couche_zonage_plu": _r("couche", "Zonage PLU (par type)", None,
    "/map/tiles/plu_gpu_zone/{z}/{x}/{y}.pbf", "tuiles", chiffres=("zone_plu_famille", "zonage_plu_couche",)),
 "couche_gpu_brut": _r("couche", "Limites officielles PLU (GPU brut)", None,
    "/map/tiles/plu_gpu_zone/{z}/{x}/{y}.pbf", "tuiles", chiffres=("gpu_brut_couche",)),
 "couche_cinquante_pas": _r("couche", "50 pas géométriques", None,
    "/map/tiles/cinquante_pas/{z}/{x}/{y}.pbf", "tuiles", chiffres=("cinquante_pas_couche",)),
 "couche_znieff": _r("couche", "ZNIEFF — type I & II", None,
    "/map/tiles/znieff/{z}/{x}/{y}.pbf", "tuiles", chiffres=("znieff_couche",)),
 "couche_mesures_compensatoires": _r("couche", "Mesures compensatoires (ERC)", None,
    "/map/tiles/mesures_compensatoires/{z}/{x}/{y}.pbf", "tuiles", chiffres=("mesures_compensatoires_couche",)),
 "couche_bpe": _r("couche", "Équipements (INSEE BPE)", None,
    "/map/tiles/amenite_bpe/{z}/{x}/{y}.pbf", "tuiles", chiffres=("bpe_couche",)),
 "couche_scot": _r("couche", "SCOT — périmètre", None,
    "/map/tiles/scot/{z}/{x}/{y}.pbf", "tuiles", chiffres=("scot_couche",)),
 "couche_enr_exclue_hors_toiture": _r("couche", "EnR interdites hors toiture (APER)", None,
    "/map/tiles/enr_exclue_hors_toiture/{z}/{x}/{y}.pbf", "tuiles", chiffres=("enr_exclue_hors_toiture_couche",)),
 "couche_alea_inondation": _r("couche", "Aléa inondation", None,
    "/map/tiles/georisque_alea/{z}/{x}/{y}.pbf", "tuiles", chiffres=("alea_inondation_couche",)),
 "couche_alea_mvt": _r("couche", "Aléa mouvement de terrain", None,
    "/map/tiles/georisque_alea/{z}/{x}/{y}.pbf", "tuiles", chiffres=("alea_mvt_couche",)),
 "couche_transport": _r("couche", "Transport public", None,
    "/map/tiles/transport_ligne/{z}/{x}/{y}.pbf", "tuiles", chiffres=("transport_couche",)),
 "couche_axes": _r("couche", "Axes structurants", None,
    "/map/tiles/axe_structurant/{z}/{x}/{y}.pbf", "tuiles", chiffres=("axes_couche",)),
 "couche_lignes_ht": _r("couche", "Lignes haute tension", None,
    "/map/tiles/ligne_ht/{z}/{x}/{y}.pbf", "tuiles", chiffres=("lignes_ht_couche",)),
 "couche_pylone": _r("couche", "Pylônes électriques", None,
    "/map/tiles/pylone/{z}/{x}/{y}.pbf", "tuiles", chiffres=("pylone_couche",)),
 "couche_poste_transformation": _r("couche", "Postes de transformation", None,
    "/map/tiles/poste_transformation/{z}/{x}/{y}.pbf", "tuiles", chiffres=("poste_transformation_couche",)),
 "couche_tcsp": _r("couche", "Axe de transport structurant", None,
    "/map/tiles/tcsp/{z}/{x}/{y}.pbf", "tuiles", chiffres=("tcsp_couche",)),
 "couche_dispositifs": _r("couche", "Dispositifs et périmètres", None,
    "/map/tiles/qpv/{z}/{x}/{y}.pbf", "tuiles", chiffres=("dispositifs_couche",)),
 "couche_vefa": _r("couche", "Prix du logement neuf (VEFA)", None,
    "/map/tiles/vefa_neuf/{z}/{x}/{y}.pbf", "tuiles", chiffres=("tranche_prix_vefa", "vefa_couche",)),
 "couche_densifier": _r("couche", "Densifier l'existant", None,
    "/map/renouvellement.geojson", "json_puis_js", chiffres=("classe_residuel", "densifier_couche",)),
 "couche_ppr": _r("couche", "PPR multirisque", None,
    "/map/tiles/ppr/{z}/{x}/{y}.pbf", "tuiles", chiffres=("ppr_couche",)),
 "couche_parc_national": _r("couche", "Parc national", None,
    "/map/tiles/parc_national/{z}/{x}/{y}.pbf", "tuiles", chiffres=("parc_national_couche",)),
 "couche_limites_parcelles": _r("couche", "Limites parcelles", None,
    "tuiles MVT (contours)", "tuiles", chiffres=("limites_parcelles_couche",)),
 "couche_communes": _r("couche", "Limites communes", None,
    "contours embarqués (seed)", "json_puis_js", chiffres=("communes_couche",)),
 "couche_equip_osm": _r("couche", "Équipements (OSM)", None,
    "/map/tiles/amenite/{z}/{x}/{y}.pbf", "tuiles", chiffres=("equip_osm_couche",)),
 # ── SOURCES-1 lot 1 — droit des sols : couches + bloc fiche « Dispositifs et périmètres » ──
 "couche_er": _r("couche", "Emplacements réservés", None,
    "/map/tiles/er/{z}/{x}/{y}.pbf", "tuiles", chiffres=("er_couche",)),
 "couche_ebc": _r("couche", "Espaces boisés classés", None,
    "/map/tiles/ebc/{z}/{x}/{y}.pbf", "tuiles", chiffres=("ebc_couche",)),
 "couche_dpu": _r("couche", "Droit de préemption urbain", None,
    "/map/tiles/dpu/{z}/{x}/{y}.pbf", "tuiles", chiffres=("dpu_couche",)),
 "couche_peb": _r("couche", "Plan d'exposition au bruit", None,
    "/map/tiles/peb/{z}/{x}/{y}.pbf", "tuiles", chiffres=("peb_couche",)),
 # EPF-1 — couche « Foncier EPF Réunion » (tuyau hors registre, source v_foncier_epf). Deux états
 # rendus par le sous-type statut (propriete_actuelle / ancien_portage).
 "couche_foncier_epf": _r("couche", "Foncier EPF Réunion", None,
    "/map/tiles/foncier_epf/{z}/{x}/{y}.pbf", "tuiles", chiffres=("foncier_epf_couche",)),
 "couche_sup": _r("couche", "Servitudes d'utilité publique", None,
    "/map/tiles/sup/{z}/{x}/{y}.pbf", "tuiles", chiffres=("sup_couche",)),
 "couche_sis": _r("couche", "Secteurs d'information sur les sols", None,
    "/map/tiles/sis/{z}/{x}/{y}.pbf", "tuiles", chiffres=("sis_couche",)),
 "couche_casias": _r("couche", "Anciens sites industriels (CASIAS)", None,
    "/map/tiles/casias/{z}/{x}/{y}.pbf", "tuiles", chiffres=("casias_couche",)),
 "couche_bruit": _r("couche", "Classement sonore (bruit routier)", None,
    "/map/tiles/bruit_route/{z}/{x}/{y}.pbf", "tuiles", chiffres=("bruit_couche",)),
 "couche_bruit_carte": _r("couche", "Cartes de bruit — dépassements", None,
    "/map/tiles/bruit_carte/{z}/{x}/{y}.pbf", "tuiles", chiffres=("bruit_carte_couche",)),
 # SOURCES-3 lot 1 — l'extrusion 3D du bâti (empreinte BD TOPO + hauteur) : la hauteur préfère le
 # faîtage LiDAR HD mesuré (flag `lidar` par bâtiment), repli BD TOPO. Rattache la hauteur bâtie
 # servie à la carte au registre (fuite « 303k à la carte » close).
 # TESTS-1 lot 2 — le robinet sert AUSSI la couche elle-même (batiments_3d_couche), pas
 # seulement la hauteur scalaire (patron : un robinet couche sert une donnée de type couche).
 "couche_batiments_3d": _r("couche", "Bâti 3D (extrusion, hauteur)", None,
    "/map/batiments.geojson", "json_puis_js", chiffres=("batiments_3d_couche", "hauteur_bati_m",)),
 "fiche_parcelle_sols": _r("fiche", "Sols (SIS / CASIAS)", "fiche_parcelle",
    "/parcels/{idu} (clé sols)", "json_puis_js",
    chiffres=("sis_classe", "casias_statut",)),
 "fiche_parcelle_droit_sols": _r("fiche", "Dispositifs et périmètres (droit des sols)", "fiche_parcelle",
    "/parcels/{idu} (clé dispositifs)", "json_puis_js",
    chiffres=("dispositifs_parcelle", "er_emplacement_reserve", "ebc_classe",
              "dpu_perimetre", "peb_zone", "scot_parcelle", "portage_epf_parcelle",)),
 # SOURCES-FIX-1 (A1/A2) — contraintes environnementales servies à la parcelle (mêmes couches que la carte).
 "fiche_parcelle_contraintes_env": _r("fiche", "Contraintes environnementales (APER / mesures compensatoires)",
    "fiche_parcelle", "/parcels/{idu} (clés enr_exclue_toiture, mesures_compensatoires)", "json_puis_js",
    chiffres=("enr_exclue_parcelle", "mesures_compensatoires_parcelle",)),
 # ── SOURCES-1 lot 2 — nature et eau ──
 "couche_dpf": _r("couche", "Ravines et reculs (DPF)", None,
    "/map/tiles/dpf/{z}/{x}/{y}.pbf", "tuiles", chiffres=("dpf_couche",)),
 "couche_zone_humide": _r("couche", "Zones humides", None,
    "/map/tiles/zone_humide/{z}/{x}/{y}.pbf", "tuiles", chiffres=("zone_humide_couche",)),
 "couche_artificialisation": _r("couche", "Artificialisation (OCS GE)", None,
    "/map/tiles/artificialisation/{z}/{x}/{y}.pbf", "tuiles",
    chiffres=("artificialisation_couche", "part_artificialisee_pct",)),
 "couche_enp": _r("couche", "Espaces naturels protégés", None,
    "/map/tiles/enp/{z}/{x}/{y}.pbf", "tuiles", chiffres=("enp_couche",)),
 "couche_rpg": _r("couche", "Cultures déclarées (RPG)", None,
    "/map/tiles/safer/{z}/{x}/{y}.pbf", "tuiles", chiffres=("rpg_couche",)),
 "fiche_commune_azi_tri": _r("fiche", "AZI / TRI (inondation)", "fiche_commune",
    "/communes/{commune} (bloc risques)", "json_puis_js", chiffres=("azi_tri_commune",)),
 # ── SOURCES-1 lot 6 — le foncier et les gens ──
 "fiche_parcelle_filiation": _r("fiche", "Historique cadastral (filiation DFI)", "fiche_parcelle",
    "/parcels/{idu} (clé filiation)", "json_puis_js", chiffres=("filiation_parcelle",)),
 "fiche_parcelle_quartier": _r("fiche", "Quartier INSEE (Autour)", "fiche_parcelle",
    "/parcels/{idu} (clé iris_quartier)", "json_puis_js", chiffres=("iris_quartier",)),
 "fiche_commune_quartiers": _r("fiche", "Quartiers (IRIS)", "fiche_commune",
    "/communes/{commune} (population.quartiers)", "json_puis_js",
    chiffres=("iris_commune_quartiers",)),
 "fiche_commune_zonage_abc": _r("fiche", "Zonage A/B/C (logement)", "fiche_commune",
    "/communes/{commune} (clé zonage_abc)", "json_puis_js",
    chiffres=("zonage_abc_logement",)),
 # ── SOURCES-1 lot 5 — la valeur ──
 "fiche_parcelle_fibre": _r("fiche", "Fibre (Réseaux et accès)", "fiche_parcelle",
    "/parcels/{idu} (clé fibre)", "json_puis_js", chiffres=("fibre_parcelle",)),
 "fiche_commune_fiscalite": _r("fiche", "Taxe foncière (REI)", "fiche_commune",
    "/communes/{commune} (clé fiscalite)", "json_puis_js",
    # COMMUNE-FIX-1 (D10) — + taux communal de taxe d'aménagement (même source que l'outil Taxe).
    chiffres=("tfpb_taux_pct", "tfpnb_taux_pct", "taxe_amenagement_communale_pct",)),
 "fiche_commune_ort": _r("fiche", "ACV / PVD / ORT — Denormandie", "fiche_commune",
    "/communes/{commune} (clé ort)", "json_puis_js", chiffres=("ort_statut",)),
 # COMMUNE-RANGEMENT-1 lot 4 — la carte ZFANG/FRR de la fiche commune était la seule rendue SANS robinet.
 "fiche_commune_zfang_frr": _r("fiche", "ZFANG / FRR (dispositifs fiscaux)", "fiche_commune",
    "/communes/{commune} (clé zfang_frr)", "json_puis_js", chiffres=("zfang_regime_commune", "frr_classement_commune",)),
 "bilan_cout_construction_ref": _r("outil", "Coût de construction (bilan)", None,
    "Hypotheses.charger (bilan/calculette/PDF)", "json_puis_js",
    chiffres=("cout_construction_ref_eur_m2",)),
 "outil_etudier_bien": _r("outil", "Étudier un bien", None,
    "/modules/scoreur-adresse", "json_puis_js", chiffres=("tier_opportunite", "surface_parcelle_m2",)),
 "outil_faisabilite": _r("outil", "Faisabilité", None,
    # CIRCUIT-6 lot 0 — + rtaa_exigences : le rappel RTAA DOM servi par cet écran entre au graphe.
    "/modules/faisabilite/{idu}", "json_puis_js", chiffres=("capacite_logements", "sdp_residuelle_m2", "charge_fonciere_eur", "cout_construction_saisi_eur_m2", "marge_frais_saisie_pct", "prix_demande_saisi_eur", "ecart_prix_demande_pct", "rtaa_exigences",)),
 "outil_taxe_amenagement": _r("outil", "Taxe d'aménagement", None,
    "/modules/taxe-amenagement", "json_puis_js", chiffres=("taxe_amenagement_eur",)),
 # GABARIT-1 — outil interne (flag admin : carte masquée `hidden` tant que la classification
 # des limites n'est pas certifiée). Servi sur fixtures ; réel per-parcelle = GABARIT-2.
 "outil_gabarit": _r("outil", "Gabarit réglementaire", None,
    "/outils/gabarit/{idu}", "json_puis_js",
    chiffres=("gabarit_zone_libere_m2", "gabarit_implantation_m2", "gabarit_bati_deduit_m2",
              "gabarit_emprise_plafond_m2", "gabarit_couverture_verdict", "gabarit_hauteur_m",
              "gabarit_motif_blocage", "gabarit_plan_2d",)),
 # PAGE-ACQUEREUR-1 — page client (maison/terrain/vendeur) : réutilise le gabarit (zone, hauteurs,
 # plan), la SDP résiduelle du run servi, la hauteur du bâti actuel servie au client
 # (« maison actuelle · X m » + marge de surélévation), la zone PLU et la taxe d'aménagement.
 "outil_page_acquereur": _r("outil", "Page acquéreur", None,
    "/outils/page-acquereur/{idu}", "json_puis_js",
    # la marge « Monter » est DÉRIVÉE de gabarit_hauteur_m et hauteur_bati_m (tous deux listés) :
    # pas un chiffre propre, aucun second calcul à déclarer.
    chiffres=("gabarit_implantation_m2", "gabarit_hauteur_m", "gabarit_zone_libere_m2",
              "gabarit_couverture_verdict", "gabarit_plan_2d", "sdp_residuelle_m2",
              "hauteur_bati_m", "zone_plu_famille", "taxe_amenagement_eur",)),
 # COCORICO-3 lot 1 — outil « ERP · état des risques » : passe-plat Géorisques (ERRIAL), un écran
 # + le PDF officiel + le lien de repli ; aucun chiffre LABUSE calculé (libellés servis tels quels).
 "outil_erp": _r("outil", "ERP · état des risques", None,
    "/outils/erp/{idu}", "json_puis_js", chiffres=("erp_etat_risques",)),
 "outil_pieges": _r("outil", "Pièges et risques", None,
    "/modules/risques", "json_puis_js", chiffres=("n_vigilances",)),
 "outil_plu": _r("outil", "PLU", None,
    "/modules/plu-annuaire", "json_puis_js", chiffres=("n_extraits_plu", "n_communes_rnu",)),
 "outil_plu_procedure": _r("outil", "Procédure & changement", "outil_plu",
    "/moteurs/simulplu/procedures", "json_puis_js", chiffres=("n_procedures_plu",)),
 "outil_plu_simuler": _r("outil", "Simuler un changement", "outil_plu",
    "/moteurs/simulplu/zones", "json_puis_js", chiffres=("simulplu_resultat",)),
 "outil_comparer_parcelles": _r("outil", "Comparer des parcelles", None,
    "/comparateur-communes", "json_puis_js", chiffres=("comparateur_composite", "stock_opportunites", "permis_5a_n", "deficit_sru_pts", "pression_zan_ha", "prix_neuf_vefa_acte_eur_m2", "prix_ancien_median_eur_m2",)),
 "outil_assemblage": _r("outil", "Assemblage", None,
    "/moteurs/assemblage", "json_puis_js", chiffres=("assemblage_parcelles_n", "assemblage_surface_m2",)),
 "outil_scan_patrimoine": _r("outil", "Scan patrimoine", None,
    "/modules/patrimoine", "json_puis_js",
    chiffres=("n_parcelles_pm", "dirigeant_pm_signal", "dernier_depot_comptes",)),
 "outil_scan_possede": _r("outil", "Possède", "outil_scan_patrimoine",
    "/modules/patrimoine?siren=…", "json_puis_js", chiffres=("n_parcelles_pm",)),
 "outil_scan_construit": _r("outil", "Ce qu'ils construisent", "outil_scan_patrimoine",
    "/modules/patrimoine + permis", "json_puis_js", chiffres=("n_parcelles_pm", "permis_12m_n",)),
 "outil_courrier": _r("outil", "Courrier propriétaire", None,
    "/modules/courriers", "json_puis_js", chiffres=("courrier_demandes_n",)),
 "outil_prospection_solaire": _r("outil", "Prospection solaire", None,
    "/modules/prospection-solaire", "json_puis_js", chiffres=("prod_spec_kwh_kwc", "azimut_bati_deg",)),
 "outil_solaire_toits": _r("outil", "Toits bien exposés", "outil_prospection_solaire",
    "/modules/prospection-solaire", "json_puis_js", chiffres=("prod_spec_kwh_kwc", "azimut_bati_deg",)),
 "outil_solaire_piscines": _r("outil", "Piscines", "outil_prospection_solaire",
    "/modules/prospection-piscines", "json_puis_js", chiffres=("n_piscines",)),
 "outil_communes": _r("outil", "Communes", None,
    "/communes", "json_puis_js", chiffres=("prix_ancien_median_eur_m2", "prix_neuf_vefa_acte_eur_m2", "stock_opportunites", "deficit_sru_pts",)),
 "outil_communes_comparaison": _r("outil", "Comparaison communes", "outil_communes",
    "/comparateur-communes", "json_puis_js", chiffres=("comparateur_composite", "stock_opportunites", "permis_5a_n", "deficit_sru_pts", "pression_zan_ha", "prix_neuf_vefa_acte_eur_m2", "prix_ancien_median_eur_m2",)),
 "outil_communes_evolution": _r("outil", "Évolution du marché", "outil_communes",
    "/moteurs/barometre", "json_puis_js", chiffres=("prix_ancien_median_eur_m2", "mutations_12m_n",)),
 "outil_communes_acquisitions": _r("outil", "Acquisitions récentes", "outil_communes",
    "/communes/{commune}/acquisitions-pm", "json_puis_js", chiffres=("acquisitions_pm_n",)),
 "outil_permis": _r("outil", "Permis", None,
    "/modules/permis", "json_puis_js", chiffres=("permis_12m_n",)),
 "outil_permis_radar": _r("outil", "Radar permis", "outil_permis",
    "/modules/permis", "json_puis_js", chiffres=("permis_12m_n",)),
 "outil_permis_point_mort": _r("outil", "Permis au point mort", "outil_permis",
    "/modules/promesses", "json_puis_js", chiffres=("point_mort_n",)),
 "outil_densifier": _r("outil", "Densifier l'existant", None,
    "/modules/renouvellement", "json_puis_js", chiffres=("n_densifiables", "sdp_residuelle_m2",)),
 # OUTILS-FIX-5 L6 — Successions (M28) et Blocs fonciers (M29) étaient absents du registre → invisibles
 # de /sources/rattachements. Déclarés ici : chaque chiffre affiché porte son id, leurs sources
 # (fichier PM DGFiP, RNE INPI) apparaissent dans le Circuit.
 "outil_successions": _r("outil", "Successions à venir", None,
    "/modules/successions", "json_puis_js",
    chiffres=("n_successions_veille", "sdp_residuelle_m2", "type_proprietaire", "dernier_depot_comptes",)),
 "outil_blocs_fonciers": _r("outil", "Blocs fonciers", None,
    "/modules/blocs", "json_puis_js",
    chiffres=("n_blocs_pm", "n_parcelles_bloc", "sdp_residuelle_m2", "type_proprietaire",)),
 "outil_etude_zone": _r("outil", "Étude de zone", None,
    "/modules/etude-zone", "json_puis_js", chiffres=("population_zone", "n_concurrents_zone", "emplois_fourchette", "revenu_approche_eur", "trafic_mja", "iris_quartier",)),
 "outil_remonter_temps": _r("outil", "Remonter le temps", None,
    "/ortho?an=…", "json_puis_js", chiffres=("annee_ortho",)),
 # ANNONCE-1 — « Analyser une annonce » (N1) : 2 entrées. Adresse → la fiche parcelle (GET /parcels/{idu})
 # rend l'estimation (comparateur DVF `prix_ancien_median_eur_m2`) + la SDP restante (`sdp_residuelle_m2`) ;
 # lien Leboncoin → POST /radar/annonce/analyser rend le €/m² demandé de l'annonce (`prix_demande_median_eur_m2`)
 # et son écart au repère DVF commune (`ecart_demande_acte_pct`). Aucun chiffre neuf : l'outil RÉUTILISE le
 # moteur de prix du Radar et la fiche — tous ces ids sont déjà raisonnés (NON_SONDES).
 # RECETTE-4 — libellé registre renommé « Estimer un bien » (clé verrou outil_analyser_annonce inchangée).
 "outil_analyser_annonce": _r("outil", "Estimer un bien", None,
    "/radar/annonce/analyser", "json_puis_js",
    chiffres=("prix_ancien_median_eur_m2", "prix_demande_median_eur_m2", "ecart_demande_acte_pct",
              "sdp_residuelle_m2",)),
 "outil_radar_client": _r("outil", "Radar", None,
    "/radar/biens", "json_puis_js", chiffres=("annonces_actives_n", "prix_demande_median_eur_m2",)),
 "outil_radar_marche": _r("outil", "Marché", "outil_radar_client",
    "/radar/marche", "json_puis_js", chiffres=("annonces_actives_n", "prix_demande_median_eur_m2", "delai_vente_median_j", "ecart_demande_acte_pct",)),
 # ANNONCE-1 — « Analyser une annonce » : l'entrée ADRESSE rejoue la fiche parcelle (robinets
 # `fiche_parcelle_*`) et l'entrée LIEN (POST /radar/annonce/analyser) oppose le prix demandé de
 # l'annonce au REPÈRE COMMUNE du bon type (mêmes chiffres que le Radar/`fiche_annonce` : prix
 # demandé, médiane demandée €/m², écart demandé-acté) — aucune lecture hors registre.
 # RECETTE-4 — libellé registre renommé « Estimer un bien » (clé verrou outil_analyser_annonce inchangée).
 "outil_analyser_annonce": _r("outil", "Estimer un bien", None,
    "/radar/annonce/analyser", "json_puis_js",
    chiffres=("prix_demande_eur", "prix_demande_median_eur_m2", "ecart_demande_acte_pct",)),
 # FICHE-RANGEMENT-1 Lot 3 — + exposition_versant : la tuile « Exposition » de l'en-tête sert cette
 # donnée (RGE ALTI) ; elle entre au graphe (orpheline du registre déclarée).
 "fiche_parcelle_entete": _r("fiche", "En-tête (adresse, géométrie)", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js",
    # RETOUCHES-1 (lot A) — `secteur_lieu_dit` (BD NYME) servi sous l'adresse (« Secteur : … »).
    chiffres=("adresse_ban", "parcelle_geometrie", "exposition_versant", "secteur_lieu_dit",)),
 "fiche_parcelle_urbanisme": _r("fiche", "Règlement d'urbanisme (zones + extraits)", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("reglement_plu_bloc", "zone_plu_famille", "au_ouverture_statut",)),
 "fiche_parcelle_dispositifs": _r("fiche", "Dispositifs et périmètres (QPV, ANRU, ZFANG, FRR)", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("perimetres_dispositifs_liste",)),
 "fiche_parcelle_score": _r("fiche", "Score d'opportunité (tier)", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("tier_opportunite", "rang_tier",)),
 # FICHE-RANGEMENT-1 Lot 2 — + rtaa_exigences : le rappel RTAA DOM (RtaaBlock du bilan) est SERVI
 # par le tiroir Constructibilité de la fiche, pas seulement par l'outil Faisabilité → entre au graphe.
 "fiche_parcelle_constructibilite": _r("fiche", "Constructibilité", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("capacite_logements", "sdp_residuelle_m2", "charge_fonciere_eur", "potentiel_verdict", "prix_neuf_observe_eur_m2", "mixite_clause", "mixite_seuil_m2", "mixite_quota_pct", "surface_vendable_m2", "surface_plancher_m2", "marge_surelevation_m", "taxe_amenagement_estimee_eur", "rtaa_exigences",)),
 # FICHE-RANGEMENT-1 Lot 3 — + cosia_detecte_m2 : le tiroir « Le bien » sert le bâti CoSIA hors
 # BD TOPO (orpheline du registre déclarée).
 "fiche_parcelle_le_bien": _r("fiche", "Le bien", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("emprise_batie_m2", "hauteur_bati_m", "n_batiments", "surface_libre_sol_m2", "nature_toit", "pente_toit_deg", "dpe_connu", "rnb_batiments_liste", "ban_plus_adresses_bati", "part_artificialisee_pct", "usage_sol_dominant", "cosia_detecte_m2", "part_impermeabilisee_cosia_pct", "part_vegetalisee_cosia_pct", "part_sol_nu_cosia_pct", "etablissements_parcelle_liste",)),
 # FICHE-RANGEMENT-1 Lot 3 — + endiguement_zone_protegee : la cascade risques sert le système
 # d'endiguement (orpheline du registre déclarée). EXPORTS-FIX-3 LOT 3 (#e/#6) — + tri_zone_inondable :
 # la cascade risques sert aussi la zone inondable TRI (couche tri_zone), portée au Dossier.
 "fiche_parcelle_risques": _r("fiche", "Risques et protections", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("n_vigilances", "aleas_parcelle_liste",
                                                "sar_divergence", "endiguement_zone_protegee",
                                                "tri_zone_inondable",)),
 "fiche_parcelle_marche": _r("fiche", "Marché et secteur", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("prix_terrain_secteur_eur_m2", "prix_sortie_bati_eur_m2", "ventes_100m_n", "ventes_retenues_n", "ventes_ecartees_n", "dvf_parcelle_liste", "parc_social_rpls_logements", "radar_annonces_liste",)),
 "fiche_parcelle_reseaux": _r("fiche", "Réseaux et accès", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("pente_deg", "piscine_m2", "distance_arret_m", "tcsp_stationnement_allege", "part_logements_egout_pct", "viabilisation_verdict",)),
 "fiche_parcelle_autour": _r("fiche", "Autour de cette parcelle", "fiche_parcelle",
    "/parcels/{idu} + /parcels/{idu}/zone", "json_puis_js", chiffres=("population_zone", "n_permis_proximite", "depots_secteur_n", "historique_permis_liste", "voisinage_100m_liste", "equipements_proximite_liste",)),
 # DOCS-DA-1 — les faits de l'inventaire ajoutés au Dossier (lus au robinet du payload /parcels).
 "fiche_parcelle_docs_da1": _r("fiche", "Dossier — faits de l'inventaire (DOCS-DA-1)", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=(
        "pente_max_deg", "terrassement_alerte", "hauteur_egout_mesuree_m", "acquereurs_pro_voisins",
        "permis_section_36m", "dvf_fourchette", "dvf_tendance", "comparables_proches",
        "loyer_oll_eur_m2", "filosofi_200m", "gestionnaires_reseaux", "ligne_bus_contact",
        "taux_amenagement_departemental_pct", "densite_saturation", "niveaux_max", "catnat_arretes",
        "gabarit_plan_3d",)),
 # FICHE-1 lot 8 — ordre canonique des tiroirs revu : … propriétaire, division, solaire, confiance.
 "fiche_parcelle_proprietaire": _r("fiche", "Propriétaire", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("type_proprietaire", "proprietaire_timeline_liste", "evenements_proprietaire_liste",)),
 "fiche_parcelle_division": _r("fiche", "Division (copropriétés/lots)", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("divisible_classe", "coproprietes_liste",)),
 "fiche_parcelle_solaire": _r("fiche", "Solaire (rosace, productible)", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("prod_spec_kwh_kwc",)),
 "fiche_parcelle_confiance": _r("fiche", "Confiance données", "fiche_parcelle",
    "/parcels/{idu}", "json_puis_js", chiffres=("verdict_icd",)),
 "fiche_commune_regles_urbanisme": _r("fiche", "Règles d'urbanisme", "fiche_commune",
    # COMMUNE-FIX-1 (D12) — + procédure PLU en cours (Sudocuh) sur la carte Urbanisme.
    "/communes/{c}/contexte", "json_puis_js", chiffres=("statut_plu", "plu_procedure_en_cours", "scot_nom_date",)),
 "fiche_commune_zan": _r("fiche", "Enveloppe ZAN", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("zan_reste_ha", "zan_evolution_commune",)),
 "fiche_commune_sru": _r("fiche", "Logement social — SRU", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("taux_lls_pct", "deficit_sru_pts", "lls_inventaire_n",)),
 "fiche_commune_permis": _r("fiche", "Permis & rythme", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("permis_12m_n", "point_mort_n",)),
 "fiche_commune_plh": _r("fiche", "Programme local — PLH", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("plh_objectif_logements_an",)),
 "fiche_commune_prix": _r("fiche", "Prix & tendance", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js",
    # COMMUNE-RANGEMENT-2 lot 2 — le neuf OBSERVÉ (commune) sert désormais la carte Prix aux côtés du VEFA à l'acte.
    chiffres=("prix_ancien_median_eur_m2", "prix_neuf_vefa_acte_eur_m2", "prix_neuf_observe_eur_m2", "mutations_12m_n",)),
 "fiche_commune_terrain_nu": _r("fiche", "Terrain nu", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("prix_terrain_zone_eur_m2",)),
 "fiche_commune_annonces": _r("fiche", "Annonces en cours — Radar", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("annonces_actives_n", "prix_demande_median_eur_m2", "ecart_demande_acte_pct",)),
 "fiche_commune_loyers": _r("fiche", "Loyers", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("loyer_median_eur_m2",)),
 "fiche_commune_foncier": _r("fiche", "Foncier repéré", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("n_parcelles_commune", "stock_opportunites", "n_densifiables",)),
 "fiche_commune_zonage": _r("fiche", "Zonage", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("part_zone_U_pct", "part_zone_AU_pct", "part_zone_A_pct", "part_zone_N_pct",)),
 "fiche_commune_risques": _r("fiche", "Risques", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("ppr_pct", "catnat_n", "catnat_arretes_liste",)),
 "fiche_commune_population": _r("fiche", "Population & logement", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js",
    chiffres=("habitants_n", "vacance_pct", "autres_loges_pct", "parc_social_rpls_logements",
              "parc_ancien_pct")),
 "fiche_commune_qpv": _r("fiche", "Quartiers prioritaires", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("qpv_n",)),
 "fiche_commune_mairie": _r("fiche", "Mairie & service urbanisme", "fiche_commune",
    "/communes/{c}/contexte", "json_puis_js", chiffres=("mairie_coordonnees",)),
 "fiche_annonce": _r("fiche", "Fiche bien (Radar)", None,
    "/radar/biens/{id}", "json_puis_js", chiffres=("prix_demande_eur", "prix_demande_median_eur_m2",)),
 "fiche_proprietaire": _r("fiche", "Fiche propriétaire (timeline PM)", None,
    "/parcels/{idu} (bloc) + patrimoine", "json_puis_js", chiffres=("n_parcelles_pm",)),
 "fiche_soleil": _r("fiche", "Fiche soleil (photo toit + rosace)", None,
    "/modules/prospection-solaire (détail)", "json_puis_js", chiffres=("prod_spec_kwh_kwc",)),
 "copilote_compter_parcelles": _r("copilote", "Compter des parcelles", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("copilote_compte_parcelles",)),
 "copilote_compter_permis": _r("copilote", "Nombre de permis accordés", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("permis_12m_n",)),
 "copilote_parcelles_entreprise": _r("copilote", "Parcelles détenues par une personne morale", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("n_parcelles_pm",)),
 "copilote_fiche_parcelle": _r("copilote", "Données d'une parcelle (IDU)", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("surface_parcelle_m2",)),
 "copilote_stats_commune": _r("copilote", "Contexte d'une commune (SRU, marché)", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("taux_lls_pct",)),
 # OUTIL-PERMIS-FIX-5 (Point 2) — robinet `copilote_delais_instruction` SUPPRIMÉ : l'outil Copilote
 # `delais_instruction` est retiré (délai jamais mesuré, non montré). Le chiffre velocite_delai_median_mois
 # n'est plus servi par aucun robinet → marqué `en_attente` dans donnees.py (entrée interne du composite).
 "copilote_marche": _r("copilote", "Marché immobilier d'une commune", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("prix_ancien_median_eur_m2",)),
 "copilote_compter_piscines": _r("copilote", "Compter les piscines détectées", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("n_piscines",)),
 "copilote_destination_zone": _r("copilote", "Peut-on ouvrir une activité sur cette parcelle ?", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("destination_statut",)),
 "copilote_recherche_web": _r("copilote", "Dernier recours — fait public La Réunion", "copilote",
    "/api/copilote-v2/ask", "texte_llm", chiffres=("copilote_texte_web",)),
 "veille_evaluations": _r("veille", "Veilles (critères + déclenchements)", None,
    "/copilote-v2/veilles", "json_puis_js", chiffres=("n_veilles",)),
 "projets_liste": _r("projets", "Projets (cadrage · retenues · vivier)", None,
    "/projets", "json_puis_js", chiffres=("projet_cadrage_n", "projet_retenues_n",)),
 "projets_compteur": _r("projets", "Bandeau d'analyse (compteur projet)", "projets_liste",
    "/projets/compteur", "json_puis_js", chiffres=("projet_cadrage_n",)),
 "crm_kanban": _r("crm", "Pipeline (kanban, cartes par colonne)", None,
    "/pipeline/columns", "json_puis_js", chiffres=("crm_cartes_n",)),
 "crm_retour_terrain": _r("crm", "Retour terrain (étiquettes de contact)", "crm_kanban",
    "/pipeline", "json_puis_js", chiffres=("pipeline_entrees_n",)),
 "notif_cloche": _r("notification", "Cloche (événements)", None,
    "/events", "json_puis_js", chiffres=("n_notifications",)),
 "notif_brief_matin": _r("notification", "Brief du matin", None,
    "/brief", "json_puis_js", chiffres=("n_bascules_7j",)),
 "notif_digest_quotidien": _r("notification", "Digest quotidien (mail)", None,
    "envoyer_digests (CLI digest)", "mail", chiffres=("n_biens_du_jour",)),
 "notif_radar_digest": _r("notification", "Radar — digest quotidien (Brevo ID 12)", None,
    "template Brevo 12 (PRENOM·DATE·NB_BIENS·LIEN_RADAR·CARTES)", "mail", chiffres=("n_biens_du_jour",)),
 "notif_radar_alerte": _r("notification", "Radar — alerte de veille (Brevo ID 13)", None,
    "template Brevo 13 (PRENOM·VEILLE·NB_BIENS·CRITERES·CARTES·LIEN_RADAR·LIEN_VEILLE)", "mail", chiffres=("n_biens_veille",)),
 "pdf_flash": _r("pdf", "Rapport Flash", None,
    "/flash/telecharger (builder exports EXPORTS-2, sans §9)", "pdf",
    chiffres=("tier_opportunite", "prix_terrain_secteur_eur_m2", "population_zone",)),
 # EXPORTS-2 lot 2 — le Dossier passe au builder exports ; il porte D-a (prix_achat_historique_eur,
 # en_attente levée). Les sources servies voyagent par les pieds de section (réservoirs lus) et la
 # recette golden (recette_exports1) ; la déclaration exhaustive des ids au robinet est différée
 # au lot 8 (bascule des routes) pour ne pas créer de couples sonde silencieux (V5c).
 "pdf_dossier_expert": _r("pdf", "Dossier parcelle", None,
    "/dossier/{idu}.pdf (builder exports EXPORTS-2)", "pdf",
    chiffres=("tier_opportunite", "potentiel_verdict", "sdp_residuelle_m2", "surface_vendable_m2",
              "prix_achat_historique_eur",)),
 "pdf_pre_dossier_pc": _r("pdf", "Pré-dossier PC (ZIP CERFA 13406*17)", None,
    "/pre-dossier/zip", "pdf", chiffres=("zone_plu_famille", "zonage_plu_couche",)),
 # CHIRURGICAL-FIX-1 (LOT H pt2) — l'Apporteur (pièce qui circule seule) liste TOUTES les alertes de
 # la fiche via `contraintes_parcelle_liste` (mono-robinet : vérité tenue par la fiche de règle). Ce
 # n'est PAS une ligne de fiche (catégorie pdf, pas fiche) : le détail des aléas du Dossier reste
 # aleas_parcelle_liste au §5.
 "pdf_apporteur": _r("pdf", "Apporteur d'affaire", None,
    "/apporteur/{idu} (builder exports EXPORTS-2)", "pdf",
    chiffres=("contraintes_parcelle_liste",)),
 # DOCS-1 (décision Vic) — le Dossier banquier, l'Argumentaire, la Lettre de zonage ET le document
 # builder-exports « Financier » sont SUPPRIMÉS (routes, cartes, menus, registre, tests). Le SEUL
 # document financier qui reste est le Bilan (écran Bilan, `/bilan/{idu}.pdf`, moteur api/bilan.py).
 # Les postes du bilan (que le Banquier puis le Financier servaient) RESTENT dans le Bilan : les deux
 # robinets ci-dessous sont repointés sur le Bilan. zone_plu_famille/zonage_plu_couche de la Lettre
 # restent servis par le Pré-dossier PC et le Courrier.
 "pdf_bilan": _r("pdf", "Bilan", None,
    "/bilan/{idu}.pdf (écran Bilan)", "pdf", chiffres=(
        "charge_fonciere_eur", "prix_terrain_secteur_eur_m2", "prix_neuf_observe_eur_m2",
        "mixite_clause", "bilan_ca_eur", "bilan_cout_construction_eur", "bilan_vrd_eur",
        "bilan_marge_eur", "bilan_frais_eur",
        "bilan_frais_acquisition_eur", "bilan_honoraires_techniques_eur", "bilan_stationnement_eur",
        "bilan_aleas_eur", "bilan_depollution_eur", "bilan_portage_eur", "redevance_archeologie_eur",
        "bilan_demolition_eur", "charge_fonciere_basse_eur", "charge_fonciere_haute_eur",
        "sensibilite_cout_construction", "sensibilite_prix_sortie", "seuil_rentabilite_eur",
        # FIX-ORFEVRE-1 (décision Vic 18/10/2026) — la note « capacité maximale » du programme
        # (capacite_max.MENTION) imprime les deux ratios médians mesurés : déclarés au registre, lus
        # par le Bilan (la note complète ; le Comparatif la reprend).
        "prix_revient_eur_m2", "capacite_ratio_median_sdp", "capacite_ratio_median_logements",)),
 # Les saisies financières du client vivent désormais dans l'écran Bilan (questionnaire BilanEcran).
 "ecran_bilan": _r("page_client", "Questionnaire du Bilan", None,
    "/bilan/{idu} (saisies)", "json_puis_js", chiffres=(
        "scenario_saisi", "logements_vises_saisi", "typologie_moyenne_saisi", "part_sociale_saisi_pct",
        "stationnement_type_saisi", "prix_refuse_saisi_eur", "frais_acquisition_saisi_pct",
        "commission_apporteur_saisi_eur", "honoraires_techniques_saisi_pct", "vrd_saisi_eur_m2",
        "cout_place_stationnement_saisi_eur", "aleas_saisi_pct", "taxe_amenagement_saisi_eur",
        "prix_sortie_saisi_eur_m2", "prix_vente_bailleur_saisi_eur_m2", "marge_visee_saisi_pct",
        "regime_tva_saisi", "duree_portage_saisi_mois", "apport_saisi_eur", "taux_apport_saisi_pct",
        # RECETTE-8 W13bis (C3) — les saisies du parcours « Revente en l'état »
        "prix_achat_revente_saisi_eur", "travaux_revente_saisi_eur", "prix_revente_saisi_eur",)),
 "page_accueil_chiffres": _r("page_client", "Accueil — bloc chiffres", None,
    "/accueil/chiffres (cache 1 h)", "json_puis_js", chiffres=("n_parcelles_ile", "n_sources", "run_label_servi",)),
 "page_accueil_semaine": _r("page_client", "Accueil — cette semaine", None,
    "/accueil/cette-semaine", "json_puis_js", chiffres=("n_bascules_7j",)),
 "page_sources_client": _r("page_client", "Sources de données", None,
    "/sources", "json_puis_js", chiffres=("n_sources",)),
 "page_sources_couverture": _r("page_client", "Couverture des sources", None,
    "/sources/couverture", "json_puis_js", chiffres=("couverture_commune_pct",)),
 "page_flash_publique": _r("page_client", "/flash (formulaire public)", None,
    "/flash (GET/POST) + /flash/statut", "template_serveur", chiffres=("prix_flash_eur",)),
 "admin_pilotage": _r("admin", "Pilotage (KPI à faire / à jour)", None,
    "/admin/pilotage", "json_puis_js", chiffres=("n_a_faire",)),
 "admin_catalogue_sources": _r("admin", "Données › Catalogue (sources)", "admin_donnees",
    "/admin/sources", "json_puis_js", chiffres=("n_sources",)),
 "admin_flux_circuit": _r("admin", "Données › Circuit (fourmilière + Radar + cohérence)", "admin_donnees",
    "/admin/flux + /admin/flux/runs", "json_puis_js", chiffres=("n_sources", "n_sources_surveillees", "run_label_servi",)),
 "admin_mise_a_jour": _r("admin", "Données › Mise à jour (Injecter·Calculer·Basculer)", "admin_donnees",
    "/admin/flux/run/lancer + /admin/flux/bascule", "json_puis_js", chiffres=("ecart_candidat_pct",)),
 "admin_produit": _r("admin", "Données produit (usage outils + retours)", "admin_donnees",
    "/admin/produit", "json_puis_js", chiffres=("usage_outil_n",)),
 "admin_ia": _r("admin", "IA & quotas Copilote", None,
    "/admin/ia", "json_puis_js", chiffres=("ia_cout_eur",)),
 "admin_radar": _r("admin", "Radar (dépôts à vérifier)", None,
    "/admin/radar/*", "json_puis_js", chiffres=("n_depots_a_verifier",)),
 "admin_destinations": _r("admin", "Destinations (calibration PLU)", None,
    "/admin/destinations", "json_puis_js", chiffres=("n_communes_rnu",)),
 "admin_licences": _r("admin", "Licences (comptes, essais, quotas)", None,
    "/admin/licences", "json_puis_js", chiffres=("n_comptes_actifs",)), # ── CIRCUIT-1 lot 2.1 — le sélecteur de zones du panneau de filtres (compte, jamais une part) ──
 "panel_filtres": _r("outil", "Filtres (sélecteur de zones PLU)", None,
    "/zonage/zones", "json_puis_js", chiffres=("parcelles_par_zone_n",)),
}
