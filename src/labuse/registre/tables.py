"""CIRCUIT-5 lot 1.1 — LA CARTE TABLE → RÉSERVOIR.

Chaque réservoir du catalogue (`data_sources`, slugs de `reservoirs.csv` /
`circuit_etats.NOM_VERS_SLUG`) déclare ICI la ou les tables qu'il sert (tables, vues,
matérialisations, tuilages — et pour `spatial_layers`, ses `kind`), et le millésime servi.
Une table qui n'appartient ni à cette carte, ni aux fabrications de la pompe
(`TABLES_FABRIQUEES`), ni aux tables d'exploitation (`TABLES_EXPLOITATION`) est ORPHELINE :
aucun moteur n'a le droit de la lire (verrou V1, `circuit_verrous.py`), et elle est listée
dans `docs/CIRCUIT/TABLES-ORPHELINES.md` pour le geste de Vic (`labuse tables purger`).

Les orphelines ne sont JAMAIS énumérées en dur : elles sont CALCULÉES (le schéma moins la
carte) — seule l'action proposée pour chacune est curée (`ACTIONS_PROPOSEES`).

Le code est LA vérité (comme donnees.py/robinets.py) ; `reservoirs.csv` (CIRCUIT-0) en fut
la source d'inventaire, les DOUTE y ont été résolus ici (voir COMPTE-RENDU-CIRCUIT-5).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ReservoirTables:
    """Ce qu'un réservoir sert physiquement en base."""
    tables: tuple[str, ...] = ()          # relations lues (tables, vues, matérialisations)
    couches: tuple[str, ...] = ()         # kind dans spatial_layers (si spatial_layers ∈ tables)
    millesime: str = ""                   # millésime servi (texte, tel qu'affiché/inventorié)
    note: str | None = None               # hors vitrine, alias, API directe… (raison lisible)
    # COUVERTURE-24 (comptage des sources, décision Vic 01/12/2026) — NATURE du réservoir :
    #   « propre »  ses propres données en base (tables/couches) — défaut ;
    #   « logique » sous-ensemble des lignes d'un AUTRE réservoir (même canal) : compté une fois, chez lui ;
    #   « hub »     catalogue/parent sans donnée propre ;
    #   « flux »    flux externe affiché en direct (raster WMTS, API à la requête) ;
    #   « code »    règle ou extrait embarqué porté par le code ;
    #   « sans_donnee » ni table ni flux (saisie manuelle non stockée, chantier).
    nature: str = "propre"
    # lecteur client DIRECT hors registre des données (fond de carte, couche raster) : chemin du
    # fichier front + clé lue. Vérifié par test (le fichier contient la clé).
    lecteur: str | None = None


Rt = ReservoirTables

#: slug réservoir (reservoirs.csv / NOM_VERS_SLUG) → tables servies.
#: Les réservoirs SANS table (API interrogée en direct, règles portées par le code, saisie
#: manuelle) le déclarent avec une note — jamais un oubli silencieux.
RESERVOIR_TABLES: dict[str, ReservoirTables] = {
    # REPARATIONS-1 lot 4 — RNB : l'identité des bâtiments (id national + rattachement spatial
    # des bâtiments BD TOPO servis ; batiment_hauteur_lidar.rnb_id porte le principal par parcelle).
    "rnb": Rt(("rnb_batiments", "rnb_rattachement_bdtopo"),
              millesime="RNB — flux continu (rnb.beta.gouv.fr), ingéré par commune 13/09/2026"),
    # SOURCES-2 lot 3 — systèmes d'endiguement (DEAL Lizmap) : digues + zones protégées.
    "endiguement": Rt(("spatial_layers",), couches=("endiguement",),
                      millesime="EDD Hydrétudes déc. 2024 (attrs Source par zone) — Lizmap 03digues"),
    # SOURCES-2 lot 3 — BAN PLUS : lien adresse ↔ bâtiment ↔ parcelle (+ rnb_id résolu local).
    "ban_plus": Rt(("ban_plus_liens",),
                   millesime="BAN PLUS IGN (data.gouv maj 27/08/2026), moisson WFS 13/09/2026"),
    # REPARATIONS-1 lot 5 — OCS GE native 974 (2 millésimes + diff artificialisation officiel).
    "ocsge": Rt(("ocsge_sol", "ocsge_evolution", "parcel_ocsge"), couches=("artificialisation",),
                millesime="OCS GE 2.0 D974 — 2017 + 2022 (IGN, livraisons 2025-04) ; diff "
                          "artificialisation 2017→2022 (2025-09-16)"),
    # ── cadastre / foncier ──────────────────────────────────────────────────────────
    # RECETTE-11 D6 — millésime affiché au client : plus de note d'ingénierie « « latest » ingérée ».
    # COUCHES-REGISTRE-2 lot 3 — le cadastre alimente le repère `limites_parcelles` (contour cadastral,
    # via `parcels` → tuiles `mvt_parcels`) : déclaré ICI pour que le sens inverse (source → couches)
    # ne soit plus muet. cf. donnees limites_parcelles_couche.reservoirs = ('cadastre_api_carto',).
    "cadastre_api_carto": Rt(("parcels",), couches=("limites_parcelles",),
                             millesime="PCI Parcellaire Express (DGFiP), édition courante"),
    "cadastre_etalab_bulk": Rt(("parcels",), couches=("limites_parcelles",),
                               millesime="Etalab cadastre (DGFiP), édition courante",
                               note="DOUBLON (canal bulk du même réservoir que cadastre_api_carto)"),
    "cadastre_epoque": Rt(("cadastre_historique",),
                          millesime="PCI vecteur Etalab — corpus complet 2008 + 2017-02 + 35 éditions 2017-07→2026-06 (SOURCES-5)"),
    "dgfip_parcelles_pm": Rt(("parcelle_personne_morale", "pm_proprietaires_millesimes"),
                             millesime="millésime le plus récent servi (situation au 1ᵉʳ janvier) ; historique depuis 2019"),   # EXPORTS-FIX-4
    "fichiers_fonciers_cerema": Rt((), note="SOUS CONVENTION (SOURCES-1 lot 7) — une demande Cerema "
                                              "couvre FF + LOVAC + DV3F ; aucune table tant qu'elle "
                                              "n'est pas instruite (geste Vic : collectivité mandante)"),
    # ── urbanisme ───────────────────────────────────────────────────────────────────
    "gpu_plu_api_carto": Rt(("spatial_layers", "plu_reglement_extrait"),
                            couches=("plu_gpu_zone", "plu_gpu_prescription"),
                            millesime="GPU/PLU par commune (révisions — détail en fiche)"),
    "sup_gpu": Rt(("spatial_layers",), couches=("sup",),
                  millesime="assiettes SUP GPU (API Carto) — inventaire catégoriel 974 sondé "
                            "(9 en vigueur ; T5/PT1/PT2 restreintes ; AS1 non publiée)"),
    # ── SOURCES-1 lot 1 — droit des sols ────────────────────────────────────────────
    "gpu_prescriptions_er": Rt(("spatial_layers",), couches=("plu_gpu_prescription",), nature="logique",
                               millesime="GPU — prescriptions typepsc 05 (idurba par commune)",
                               note="réservoir LOGIQUE sur la famille ER du kind plu_gpu_prescription "
                                    "(typepsc 05 + rescue libellé — même canal que gpu_plu_api_carto)"),
    "gpu_prescriptions_ebc": Rt(("spatial_layers",), couches=("plu_gpu_prescription",), nature="logique",
                                millesime="GPU — prescriptions typepsc 01 (idurba par commune)",
                                note="réservoir LOGIQUE sur les EBC (typepsc 01) du kind "
                                     "plu_gpu_prescription — même canal que gpu_plu_api_carto"),
    # SOURCES-FIX-4 F-06 — numérisation LABUSE des pièces graphiques du PLU de Saint-André (fichier figé).
    "saint_andre_pieces_plu": Rt(("spatial_layers",), couches=("plu_lineaire_commercial", "plu_repere_er"),
                                 millesime="PLU Saint-André — annexe 6 (22/09/2023), planches 4a–4d",
                                 note="écrivain ingestion/saint_andre_pieces.py (fichier figé "
                                      "donnees/saint_andre_pieces_plu.jsonl.gz, export prod du 07/12/2026)"),
    # SOURCES-FIX-4 lot B — les trois ex-fantômes (F-01 à F-03), chacun son réservoir et sa ligne.
    "cdl_intervention": Rt(("spatial_layers",), couches=("cdl_intervention",),
                           millesime="périmètres d'intervention du Conservatoire du littoral (Géoplateforme)"),
    "gpu_zad_ens": Rt(("spatial_layers",), couches=("zad", "ens_preemption"),
                      millesime="GPU info-surf — ZAD (CNIG 05) et préemption ENS (CNIG 03)"),
    "safer_preemption_plu": Rt(("spatial_layers",), couches=("safer_preemption",),
                               millesime="dérivé du zonage PLU GPU servi (zones A et N)"),
    "dpu_perimetres": Rt(("spatial_layers",), couches=("dpu",),
                         millesime="GPU typeinf 04 — 4/24 communes publiées (06/09/2026)"),
    "peb_dgac": Rt(("spatial_layers",), couches=("peb",),
                   millesime="Roland-Garros A/B/C/D (annexes GPU) ; Pierrefonds non publié"),
    "zonage_abc_dhup": Rt(("commune_zonage_abc",),
                          millesime="arrêté 23/06/2026 en vigueur 26/06 — 24/24 (4 A, 20 B1)"),
    "zppa_culture": Rt((), note="aucune donnée — Atlas des patrimoines injoignable au 06/09/2026, "
                                "rappel sentinelle 180 j (SOURCES-1 lot 1)"),
    # ── SOURCES-1 lot 4 — le cadre régional ────────────────────────────────────────
    "sar_region": Rt(("spatial_layers",), couches=("sar",), nature="logique",
                     millesime="PROXY vocations (Potentiel foncier Région) — SAR officiel non diffusé",
                     note="réservoir LOGIQUE sur le proxy kind sar (doctrine D2 : zéro effet, "
                          "divergence en warning) — couche SIG officielle demandée à la Région "
                          "(lot 7), rappel sentinelle 180 j (SOURCES-1 lot 4)"),
    "region_dvf": Rt((), note="aucune donnée servie — échantillon producteur du filtre DVF "
                              "(filtres/echantillons/dvf.json, fenêtres 2019-2020 ; jeu Région "
                              "figé à mi-2021, SOURCES-1 lot 4)"),
    # ── SOURCES-1 lot 2 — la nature et l'eau ────────────────────────────────────────
    "deal_dpf_dpe": Rt(("spatial_layers",), couches=("dpf",),
                       millesime="DPF arrêté 06-3077 du 21/08/2006 — 275 tronçons + 6 plans",
                       note="le DPE (domaine privé de l'État) n'est pas diffusé — demande DEAL (lot 7)"),
    "deal_zones_humides": Rt(("spatial_layers",), couches=("zone_humide",),
                             millesime="inventaires DEAL 2003/2009/2011/2019 par secteurs"),
    "enp_complements_deal": Rt(("spatial_layers",), couches=("ens",),
                               millesime="Ramsar 1 · sites classés/inscrits 7 · RN 3 (Carmen 07/09/2026)",
                               note="complète le kind ens de l'INPN (subtypes ramsar/site_classe/"
                                    "site_inscrit/reserve_naturelle — purge par subtype)"),
    # ── SOURCES-1 lot 5 — la valeur ────────────────────────────────────────────────
    "arcep_fibre": Rt(("arcep_immeubles",),
                      millesime="Arcep 2026_T1 — 330 051 immeubles 974 (FttH + opérateurs)"),
    "dgfip_rei": Rt(("commune_rei",),
                    millesime="REI 2025 (impositions primitives) — 24/24 communes"),
    "anct_ort": Rt(("commune_ort",),
                   millesime="table DGALN vivante — 19 communes 974 (07/09/2026)"),
    "loyers_oll": Rt(("oll_loyers", "oll_zonage"),
                     millesime="OLL 2024 Île de La Réunion (6 zones + agglo, IRIS→zone)"),
    "loyers_dhup": Rt((), nature="code", note="extrait embarqué versionné (data/carte_loyers_reunion_2025."
                              "json, loyers.py) — repli de l'OLL, aucun réservoir en base"),
    "cout_construction_sdes": Rt(("cout_construction_ref",),
                                 millesime="EPTB 2024 (contexte) ; choix promotion servi"),
    # ── SOURCES-1 lot 6 — le foncier et les gens ────────────────────────────────────
    "dgfip_dfi": Rt(("dfi_filiation",),
                    millesime="situation 19/06/2026 — 409 623 liens 974 (1989→2025)"),
    "insee_rp_iris": Rt(("iris_rp",),
                        millesime="RP2022 — parution 16/10/2025 (géographie 01/01/2024)"),
    "georisques_azi_tri": Rt(("azi_communes", "spatial_layers"), couches=("tri_zone",),
                             millesime="GASPAR azi+tri par commune (07/09/2026) ; scénarios "
                                       "DI v2 fréquent/moyen/extrême (Lizmap 01risque, 13/09/2026)"),
    # ── SOURCES-1 lot 3 — les sols et le bruit ──────────────────────────────────────
    "georisques_sis": Rt(("spatial_layers",), couches=("sol_pollue",), nature="logique",
                         millesime="4 SIS 974 (MultiPolygon) — canal SSP, vu 07/09/2026",
                         note="réservoir LOGIQUE sur le subtype sis du kind sol_pollue "
                              "(même canal que georisques_ssp)"),
    "georisques_casias": Rt(("spatial_layers",), couches=("sol_pollue",), nature="logique",
                            millesime="453 CASIAS + 56 instructions (canal SSP, 07/09/2026)",
                            note="réservoir LOGIQUE sur les subtypes casias/instruction du kind "
                                 "sol_pollue (même canal que georisques_ssp)"),
    "deal_bruit_cartes": Rt(("spatial_layers",), couches=("bruit_carte",),
                            millesime="CBS 2022 — dépassements Lden/Ln (type c, RN/RD/VC)"),
    "sudocuh": Rt(("sudocuh_procedures",), millesime="Sudocuh — état au 31/12/2024"),
    "sitadel": Rt(("sitadel_permits", "via_permits_geo"),
                  # OUTIL-PERMIS-FIX-2 (Défaut F) — plus de date FIGÉE (« 2026-07 » périmé) : via_permits_geo
                  # suit sitadel_permits par TRIGGER ; le millésime réel = dernière autorisation intégrée.
                  millesime="SDES mensuel — via_permits_geo suivie par trigger (millésime = dernière autorisation intégrée)"),
    "qpv_2024": Rt(("spatial_layers",), couches=("qpv", "tva_primo"), millesime="génération 2024"),
    "npnru": Rt(("anru_quartiers", "spatial_layers"), couches=("anru",)),
    "sru_dhup": Rt(("commune_contexte_sru",), millesime="inventaire LLS — CSV v2 du 18/12/2025"),
    "plh_epci": Rt(("plh_epci",), millesime="extraction documentaire 07/07/2026"),
    "cinquante_pas_deal": Rt(("spatial_layers",), couches=("cinquante_pas",),
                             millesime="cadastre 1877 (géoréf. 2012/1950)"),
    "gpu_zonage_assainissement": Rt(("spatial_layers", "parcel_anc"), couches=("zonage_assainissement",),
                                    millesime="GPU — idurba par commune ; SIG 4/24 au 11/07/2026"),
    "gpu_assainissement_infosurf": Rt((), note="DOUBLON (canal info-surf de gpu_zonage_assainissement)"),
    "rtaa_dom": Rt((), nature="code", note="règles portées par le code (aucune table)"),
    "zfang": Rt(("spatial_layers", "territoire_fiscal_commune"), couches=("zfang",),
                # COUCHES-REGISTRE-2 lot 1 — `tva_primo` RETIRÉ : buffer QPV+500 m, sa source RÉELLE est
                # « QPV 2024 (ANCT) ». Rendu à `qpv_2024` (cf. donnees dispositifs_couche, qpv_2024 déjà listé).
                millesime="Décret n° 2026-421 du 29 mai 2026 (LF 2026, art. 18)"),
    "frr_ex_zrr": Rt(("spatial_layers", "territoire_fiscal_commune"), couches=("frr",),
                     millesime="ZSAR 1978 · FRR 01/07/2024 · réf. ZRR 2017"),
    "taxe_amenagement": Rt(("taxe_amenagement_taux", "taxe_amenagement_secteur"),
                           millesime="taux communaux DGFiP DELTA — 24/24 communes (part communale "
                                     "1→5 %, part départementale 2,5 %), ingérés le 08/09/2026 ; "
                                     "secteurs à taux majoré par parcelle (taxe_amenagement_secteur, "
                                     "TAXE-FIX-1 : Saint-Leu 14 %, Trois-Bassins 20 %…)",
                           note="SOURCES-CORRECTION-1 lot 3 : note « a_faire — taux à saisir » PÉRIMÉE "
                                "— la table taxe_amenagement_taux est remplie (24/24, jeu ouvert "
                                "delta_deliberation_tam, `labuse ingest-taxe-amenagement`)."),
    # ── risques / environnement ─────────────────────────────────────────────────────
    # SOURCES-FIX-2 lot A — la couche `georisque_alea` (aléa zoné inondation/mouvement de terrain)
    # est ingérée du WFS DEAL Réunion (layers_ingest.KIND_SOURCE) et ses lignes portent
    # data_source_id=30 (DEAL — PPR / aléas). Elle appartient donc au réservoir `deal_ppr` (source 30,
    # réglementaire, millésimée), PAS à `georisques_api` (source 4, catch-all sans millésime). Le
    # réservoir `georisques_api` ne porte plus aucune couche servie (hub parent Géorisques).
    "georisques_api": Rt(("spatial_layers",), couches=(), nature="hub",
                         note="hub parent Géorisques (source 4, catch-all) — aucune couche servie ne "
                              "lui est propre : l'aléa zoné vient de DEAL (deal_ppr), les cavités/ICPE/"
                              "SIS/CASIAS/MVT de leurs réservoirs Géorisques dédiés."),
    "catnat_gaspar": Rt(("catnat_arretes",), millesime="GASPAR — 426 arrêtés sur 24 communes"),
    # SOURCES-FIX-4 (F-04) — `ppr_etat` (état des PPR/PAC par commune, deal_carmen.py) déclaré ici :
    # lu par le moteur PPR, il échappait à la couverture 24 et au contrôle de fraîcheur.
    "deal_ppr": Rt(("spatial_layers",), couches=("ppr", "georisque_alea", "ppr_etat"),
                   # FICHE-ORFEVRERIE-1 (reprise, pt 19/20) — « DEAL Lizmap » (nom du portail) → « DEAL Réunion » (le producteur).
                   millesime="PPR/PPRL approuvés 2011–2026 (arrêtés, DEAL Réunion)"),
    "georisques_ssp": Rt(("spatial_layers",), couches=("sol_pollue",)),
    "georisques_cavites": Rt(("spatial_layers",), couches=("cavite",)),
    "georisques_icpe": Rt(("spatial_layers",), couches=("icpe",)),
    "georisques_mvt": Rt(("spatial_layers",), couches=("mvt",)),
    "cartofriches": Rt(("spatial_layers",), couches=("friche",)),
    "abf_merimee": Rt(("spatial_layers",), couches=("abf",),
                      millesime="Monuments historiques Mérimée (POP) — périmètres ABF"),
    "erosion_cotiere_geolittoral": Rt(("spatial_layers",), couches=("trait_de_cote",), millesime="SHP officiel Cerema 06/2018 — 13 champs (SOURCES-5)"),
    "bruit_itt_cerema": Rt(("spatial_layers",), couches=("bruit_route",), millesime="arrêtés déc. 2023"),
    "parc_national_inpn": Rt(("spatial_layers",), couches=("parc_national",), millesime="millésime 2021"),
    "forets_onf_bdtopo": Rt(("spatial_layers",), couches=("foret_publique",),
                            millesime="BD TOPO® V3 — forêt publique (IGN)"),
    "inpn_espaces_proteges": Rt(("spatial_layers",), couches=("ens",),
                                millesime="INPN/patrinat espaces protégés — passe 05/07/2026"),
    "znieff_inpn": Rt(("spatial_layers",), couches=("znieff",), millesime="INPN, mise à jour 29/08/2025"),
    "znieff_region_ods": Rt((), note="canal Région non branché (0 donnée) — canonique : znieff_inpn"),
    "geomce": Rt(("spatial_layers",), couches=("mesures_compensatoires",),
                 millesime="GéoMCE (MTE/OFB) — mesures compensatoires"),
    "scot_gpu": Rt(("spatial_layers",), couches=("scot",), millesime="GPU — périmètres SCOT (idurba CNIG)"),
    "enr_aper_ofb": Rt(("spatial_layers",), couches=("enr_exclue_hors_toiture",),
                       millesime="OFB — zones exclues aires d'accélération EnR (loi APER)"),
    # GEOPF-3 — BD NYME (lieux-dits, table dédiée) + couches RASTER WMTS (pas de table : overlay/fond).
    "bd_nyme": Rt(("lieux_dits",), millesime="BD TOPO® V3 (IGN) — toponymes / lieux-dits"),
    "enr_habitation_wmts": Rt((), nature="flux", lecteur="frontend/src/components/map/CouchesTuyau.tsx#enr_habitation", note="couche RASTER WMTS (ENR.PERIMETRE.HABITATION) — pas de table locale"),
    "scan50_1950": Rt((), nature="flux", lecteur="frontend/src/components/map/basemaps.ts#{ key: 'bm-scan50-1950'", note="couche RASTER WMTS (SCAN 50 de 1950) — carte historique, pas de table locale"),
    "fonds_ign_direct": Rt((), nature="flux", lecteur="frontend/src/components/map/basemaps.ts#'bm-ortho-now'", note="fonds RASTER WMTS IGN relayés en direct (Plan IGN v2, Ortho Express, 6 mosaïques historiques) — pas de table locale (SOURCES-FIX-4 F-10)"),
    "edugeo_1980": Rt((), nature="flux", note="couche RASTER WMTS (EduGéo Réunion 1980) — carte historique, pas de table locale ; "
                            "RETIRÉE des choix proposés (RECETTE-PROD-1, basemaps.ts) : aucun lecteur client"),
    # ── marché / valeurs ────────────────────────────────────────────────────────────
    "dvf": Rt(("dvf_mutations", "dvf_mutations_parcelle", "dvf_mutations_histo",
               "dvf_secteur_medianes", "dvf_prix_sortie_neuf", "spatial_layers",
               # SOURCES-4 lot 2 — DVF+ table latérale (adresse/pièces/Carrez/lots par mutation×parcelle),
               # jointe à la liste des ventes ; ne nourrit NI le scoring NI le marché servi.
               "dvf_mutation_detail"),
              couches=("vefa_neuf",),
              millesime="géo-DVF Etalab 2021–2025 + archives DGFiP 2014–2020"),
    "dpe_ademe": Rt(("dpe_records",)),
    "radar_pige": Rt(("pige_annonces", "pige_biens", "pige_faits", "pige_depots", "pige_captures",
                      "pige_clics", "pige_prix_historique", "pige_interets_agence", "radar_releves",
                      "pige_passes"),   # RADAR-AUTO-1 — agrégat des passes de capture (extension)
                     millesime="collecte manuelle + capture assistée — biens en vente (faits + lien)"),
    # ── entreprises / propriétaires ────────────────────────────────────────────────
    "sirene_recherche_entreprises": Rt((), nature="flux", note="API INSEE interrogée à la requête (aucune table)"),
    "sirene_etablissements": Rt(("sirene_etablissements",),
                                millesime="SIRENE géolocalisé — publication mensuelle INSEE"),
    "recherche_entreprises_dinum": Rt(("owner_denom_lookup", "owner_enrichment"),
                                      millesime="Sirene INSEE / RNE INPI (api.gouv.fr) — courant"),
    "inpi_rne": Rt(("pm_dirigeants", "pm_dirigeant_gigogne")),
    "bodacc": Rt(("bodacc_sondages", "bodacc_procedures", "bodacc_annonces_owner", "annonces",
                  "bodacc_depots")),
    # ── territoire / statistique ────────────────────────────────────────────────────
    "insee_rp_logement": Rt(("commune_insee_logement",)),
    # COHERENCE-FIX-1 lot E — populations LÉGALES INSEE en vigueur (geo.api.gouv), servies PRIMAIRES
    # sur la fiche commune (habitants_n), repli Sudocuh ; réservoir de première classe (V1c/V2a).
    "population_legale": Rt(("population_legale",),
                            millesime="Populations légales INSEE en vigueur (geo.api.gouv), millésime affiché"),
    "insee_rp2022_egoul": Rt(("anc_maille_taux", "rp_logement_commune"),
                             millesime="RP2022 — fichier détail Logements (16/10/2025) ; SOURCES-5 : toutes variables logement"),
    "filosofi_carreaux": Rt(("filosofi_carreaux_200m", "p_model_filo"), millesime="millésime 2021"),
    "mobpro": Rt(("mobpro_commune",), millesime="MOBPRO INSEE — fichier détail (millésime RP)",
                 note="RETIRÉ 06/09/2026 (CIRCUIT-5b) — abandonné par ZONE-DONNÉES ; lecteur "
                      "zone.emplois_communes sans appelant (code mort). Table conservée, plus lue."),
    "bpe_insee": Rt(("spatial_layers",), couches=("amenite_bpe",),
                    millesime="millésime 2025 (géographie au 01/01/2025)"),
    "contours_iris": Rt(("spatial_layers",), couches=("iris_insee",),
                        millesime="Contours IRIS — géographie 2024 (IGN/INSEE)"),
    "office_eau_chroniques": Rt(("anc_office_eau_commune",), millesime="Chronique n°149 — données 2023",
                                note="RETIRÉ le 2026-09-13 (SOURCES-3 lot 0.2) — l'ANC à l'échelle "
                                     "commune est porté par l'INSEE RP2022 EGOUL (anc_maille_taux) ; la "
                                     "table anc_office_eau_commune est CONSERVÉE (données non effacées), "
                                     "plus aucun lecteur du code."),
    "spanc_epci": Rt((), nature="sans_donnee", note="manuel — collectif/non collectif saisi, aucune table dédiée"),
    "annuaire_service_public": Rt(("mairies", "annuaire_services"),
                                  millesime="annuaire service-public.fr — 24 mairies + ~436 services 974 (SOURCES-5)"),
    "rnic_anah": Rt(("rnic_coproprietes",), millesime="RNIC (ANAH) — registre des copropriétés"),
    "rpls_sdes": Rt(("rpls_commune",), millesime="RPLS — millésime 01/01/2025 (SDES)"),
    "enaf_cerema": Rt(("commune_conso_enaf",),
                      millesime="conso ENAF 2021-2024 (portail artificialisation, Cerema)"),
    # ── géographie physique / imagerie ─────────────────────────────────────────────
    "bd_topo": Rt(("spatial_layers",),
                  # SOURCES-4 lot 2 — thèmes non doublon ajoutés : cimetière, constructions
                  # linéaires/surfaciques (mur soutènement/barrage), zone d'activité, bassin versant.
                  # COUCHES-REGISTRE-2 lot 1 — `axe_structurant` et `ligne_ht` (HTB) RATTACHÉS ICI :
                  # leur source RÉELLE (data_source_id) est BD TOPO IGN, pas GTFS/EDF.
                  couches=("batiment", "voirie", "water", "ravine", "cimetiere",
                           "construction_lineaire", "construction_surfacique",
                           "zone_activite", "bassin_versant", "axe_structurant", "ligne_ht",
                           # SOURCES-FIX-4 (F-05) — pylônes et postes de transformation : écrits
                           # avec data_source_id BD TOPO (pylones.py, postes_transformation.py),
                           # servis au PDF client ; désormais comptés au réservoir et à la couverture.
                           "pylone", "poste_transformation"),
                  millesime="BD TOPO® V3 (IGN)"),
    # COUCHES-REGISTRE-2 lot 1 — contours des 24 communes (repère `limites_communes`). Le seed
    # geo.api.gouv/ADMIN EXPRESS (fichier communes974.geojson, matérialisé en `mvt_communes` par
    # build-mvt) n'avait AUCUN data_source : une ligne est créée (scripts/registre2_raccord_db.py)
    # → le compteur vitrine « connecté » passe 91→92. Aucune table propre (le seed est un fichier ;
    # `mvt_communes` appartient déjà à build-mvt).
    # SOURCES-FIX-4 lot A — `communes_contours` (contours officiels geo.api.gouv, chargés une fois) et
    # son découpage indexé `communes_rattachement` : référentiel du rattachement communal par la
    # géométrie (labuse_commune_geo, trigger trg_layers_rattachement).
    "communes_ign": Rt(("communes_contours", "communes_rattachement"), couches=("limites_communes",),
                       millesime="IGN ADMIN EXPRESS (contours communaux, via geo.api.gouv — seed)"),
    "rge_alti": Rt(("rgealti_pente_5m", "rgealti_mnt_5m", "spatial_layers"),
                   couches=("pente", "altitude"), millesime="RGE ALTI® (IGN)"),   # RECETTE-7 D — MNT altitude ajouté
    "rge_alti_5m": Rt(("rgealti_pente_5m",), note="DOUBLON (même réservoir que rge_alti)"),
    "bd_carto_ocs": Rt(("spatial_layers",), couches=("ocs_ge",),
                       millesime="BD CARTO® V5 — occupation du sol (IGN, proxy)"),
    "bd_ortho": Rt(("ortho_tiles", "ortho_detections", "parcel_equipements"),
                   millesime="BD ORTHO IGN 974 — millésime 2025"),
    "bd_ortho_irc": Rt(("ortho_detections", "parcel_vegetation", "vegetation_zonal_acc")),
    "cosia": Rt(("spatial_layers", "p_model_bati_cosia", "qa_cosia_bati",
                 # SOURCES-4 lot 2 — toutes les classes de couverture CoSIA par parcelle (m²).
                 "parcel_cosia_couverture"),
                # SOURCES-4 lot 2 — couche « Piscines » (polygones détectés par l'IA, rattachés parcelle).
                couches=("batiment_cosia", "piscine_cosia"),
                millesime="CoSIA 2025 (PVA juil.-août 2025, 20 cm)"),
    # CIRCUIT-6 lot 7 (fuite n°2) — la table batiment_hauteur_lidar (faîtage/égout par parcelle,
    # batch de dalles ACHEVÉ, ~303 000 parcelles) entre à la carte : la hauteur LiDAR est
    # désormais CRÉDITÉE à sa source (potentiel._hauteur_bati_m la lit, repli BD TOPO).
    "lidar_hd_mnh": Rt(("toiture_lidar", "batiment_hauteur_lidar", "lidar_dalle_grille"),
                       millesime="LiDAR HD MNH — dalles publiées 25/06/2025 (IGN) ; "
                                 "hauteurs faîtage/égout par parcelle (batch dalles complet)"),
    "pvgis": Rt(("solar_grid", "parcel_solar"), millesime="PVGIS v5.3 · modèle SARAH3"),
    # ── occupation / potentiel ──────────────────────────────────────────────────────
    "potentiel_foncier_region": Rt(("spatial_layers",), couches=("potentiel_foncier", "sar")),
    "potentiel_foncier_ods": Rt(("spatial_layers",), couches=("potentiel_foncier",)),
    "rpg_proxy_ign": Rt(("spatial_layers",), couches=("safer",),
                        millesime="RPG (IGN), édition courante",  # RECETTE-11 D6 — note interne retirée
                        note="SOURCES-1 lot 2 : code_cultu servi (CSA canne 12 464/38 460) — "
                             "couche carte « Cultures déclarées » + cascade zone A/canne"),
    # ── adresses / réseaux / transport ─────────────────────────────────────────────
    "ban": Rt(("adresses", "adresse_parcelles")),
    "osm_overpass": Rt(("parcel_amenites", "spatial_layers"), couches=("amenite", "osm_faux_positif"),
                       millesime="extraction Overpass (base OSM vivante, ODbL)"),
    "osm_transport": Rt(("spatial_layers",), couches=("telepherique", "pole_echange"),
                        millesime="extraction Overpass (base OSM vivante, ODbL)"),
    "gtfs_pan": Rt(("spatial_layers",),
                   # COUCHES-REGISTRE-2 lot 1 — `axe_structurant` RETIRÉ : ses lignes portent la source
                   # RÉELLE « BD TOPO IGN » (data_source_id), pas GTFS. Rendu à `bd_topo` (cf. donnees axes_couche).
                   couches=("transport_arret", "transport_ligne", "pole_echange"),
                   millesime="7 jeux PAN, màj 2025-12-29 → 2026-08-17"),
    "tcsp_osm": Rt(("spatial_layers",), couches=("tcsp_troncon", "tcsp_station", "tcsp_zone"),
                   millesime="extraction Overpass (OSM, ODbL) — voies bus 974"),
    "trafic_rn": Rt(("trafic_rn",), millesime="Trafic RN Région — millésime porté par tronçon"),
    "edf_hta": Rt(("spatial_layers",), couches=("ligne_mt",),
                  # COUCHES-REGISTRE-2 lot 1 — `ligne_ht` RETIRÉ : la HTB (63/90 kV) porte la source RÉELLE
                  # « BD TOPO IGN » ; EDF ne fournit que la HTA (`ligne_mt`). Rendu à `bd_topo`.
                  millesime="EDF géométrie ~02/2020 · publié 16/10/2025"),
    "parkings_osm_aper": Rt(("parkings_aper",)),
    # ── hubs et retirées (hors vitrine — déclarées pour que rien ne soit un oubli) ──
    "region_ods_hub": Rt((), note="hub de catalogue (jamais un réservoir)"),
    "peigeo_hub": Rt((), note="hub AGORAH (jamais un réservoir)"),
    "geoplateforme_hub": Rt((), note="hub IGN (jamais un réservoir)"),
    "deal_wms_wfs": Rt((), note="canal servi par proxys — les tables sont portées par qpv_2024/npnru"),
    "edf_sei_opendata": Rt((), note="RETIRÉ — amont 410 Gone"),
    "odre_registre_installations": Rt((), note="RETIRÉ — jamais branché"),
    "bdnb": Rt((), note="amont métropole seule — 974 absent (constat mesuré)"),
    "reunion_express_cndp": Rt((), note="hypothèses de tracé au débat public — rien d'ingéré"),
    "ecln": Rt((), note="métropole seule, N/A DOM"),
    "lovac": Rt((), note="SOUS CONVENTION (SOURCES-1 lot 7) — LOVAC détail RÉSERVÉ aux collectivités "
                          "et à leurs prestataires (fiche 19) ; en attendant, vacance INSEE RP par IRIS (lot 6)"),
    "dv3f": Rt((), note="SOUS CONVENTION (SOURCES-1 lot 7) — même convention que les Fichiers fonciers ; "
                        "en attendant, DVF ouvert + échantillon producteur Région (lot 4)"),
    # ── SOURCES-1 lot 7 — chantiers en attente de demande (aucune table tant que rien n'est remis) ──
    "assainissement_sig_epci": Rt((), note="CHANTIER — zonages SIG des 20 communes hors GPU, demande aux "
                                           "5 EPCI/régies (DEMANDE-REGION-EPCI.md)"),
    "zae_epci": Rt((), note="CHANTIER — inventaires ZAE des 5 EPCI (L.318-8-2 CU), demande prête"),
    "zac_perimetres": Rt((), note="CHANTIER — périmètres de ZAC (EPCI/communes/EPFR), demande prête"),
    "opah_pig": Rt((), note="CHANTIER — périmètres OPAH/PIG (Anah/EPCI), demande prête"),
    "ort_perimetres_epci": Rt((), note="CHANTIER — périmètres ORT infra-communaux (EPCI), demande prête ; "
                                       "l'éligibilité communale est servie (anct_ort, lot 5)"),
    "ens_departement": Rt((), note="CHANTIER — ENS et préemption ENS du Département, demande prête"),
    "oll_microdonnees": Rt((), note="CHANTIER — micro-données OLL (convention ADIL/AGORAH), demande prête ; "
                                    "agrégats par zone servis (loyers_oll, lot 5)"),
}

#: Tables FABRIQUÉES par la pompe (cascade, scoring, builders) : produits du calcul dérivés
#: des réservoirs, changés au run/à la bascule — pas des réservoirs, pas de l'exploitation.
#: valeur = qui les fabrique (lisible).
TABLES_FABRIQUEES: dict[str, str] = {
    # SOURCES-FIX-4 (F-08) — tables fabriquées que SOURCES-AUDIT-4 a trouvées hors registre : chacune
    # déclarée avec son écrivain (fichier) ; plus aucune table « dont on ne sait pas d'où elle vient ».
    "parcel_bati_emprise": "emprise bâtie par parcelle (faisabilite/viabilisation_build.py)",
    "parcel_bati_emprise_meta": "emprise bâtie — métadonnée de construction (faisabilite/viabilisation_build.py)",
    "parcel_emprise_bdtopo": "emprise BD TOPO précalculée, Prospection solaire (bati.ensure_parcel_emprise_bdtopo)",
    "parcel_viabilisation_meta": "viabilisation — métadonnée de construction (faisabilite/viabilisation_build.py)",
    "parcelle_pm_droit": "droits des personnes morales par parcelle (ingestion/pm_droits.py)",
    "plu_couverture": "couverture PLU par commune (registre/moteurs/commune.py)",
    "plu_layer_archive": "archive réversible des couches PLU remplacées (controle_plu.py)",
    "plu_recalibrage": "recalibrage PLU des scénarios (controle_plu.py)",
    "parcel_scenario_v2_runs": "scénarios V2 par run (scoring/scenarios_v2_persist.py ; purgé par run_label, purge-runs)",
    "estimer3_precision": "banc de précision Estimer v3 (pige/banc_estimer.py)",
    "estimer_precision_calibration": "calibration de précision Estimer (pige/banc_estimer.py)",
    "commune_exposition_cache": "cache d'exposition par commune (api/exposition_commune.py)",
    "etude_revisions": "révisions d'étude de capacité (implantation/revisions.py)",
    "cascade_results": "cascade (run complet)",
    "dryrun_cascade_results": "cascade (dryrun candidat)",
    "dryrun_parcel_evaluations": "évaluation (dryrun candidat)",
    "parcel_evaluations": "évaluation (run servi)",
    "parcel_p_score_v2": "scoring P v2",
    "p_score_v2_runs": "scoring P v2 (registre des runs)",
    # SCORING-6 lot E — la combinaison V3 (Score LABUSE + Signal + reclassification cascade v2)
    # écrite dans UNE table versionnée par run_label (score_labuse_combine.py) + la métadonnée
    # de run : produits du calcul, changés au run, comme dryrun_cascade_results / parcel_residuel_runs.
    "score_labuse": "score LABUSE combiné V3 (scoring/score_labuse_combine.py)",
    "score_labuse_runs": "score LABUSE combiné V3 (registre des runs)",
    "parcel_flags": "build-mvt (drapeaux servis)",
    "score_e": "score É (ingestion/score_e.py)",
    "score_snapshot_parcelles": "score V (photos)",
    "score_snapshots": "score V (photos)",
    "parcel_v_score": "score V",
    "parcel_residuel": "vue résiduel (faisabilite)",
    "parcel_residuel_bati": "résiduel bâti (builder)",
    "parcel_residuel_runs": "résiduel (registre des runs)",
    "parcel_residuel_base_legacy": "LEGACY — lecteur faisabilite/residuel_runs.py (à rattacher ou purger, CIRCUIT-0)",
    "residuel_runs": "résiduel (manifeste)",
    "mvt_parcels": "build-mvt (tuiles parcelles)",
    "mvt_meta": "build-mvt (pointeurs)",
    # CARTE-VITESSE-2 lot A (réconcilié RETOUCHES-1 lot A) — cache persistant des tuiles MVT z9-z11 de
    # l'île, pré-généré par `labuse tiles-warm` et servi par /map/tiles (perf carte). Artefact de build.
    "mvt_tile_cache": "cache tuiles MVT pré-générées z9-z11 (labuse tiles-warm, CARTE-VITESSE-2)",
    # COUCHES-TUYAU-1 / COUCHES-RECETTE-1 : tables dérivées du TUYAU vectoriel (fabriquées par les
    # build_* de api/couches_tuyau.py, reconstruites au run — pas des réservoirs). Enregistrées ici
    # pour qu'elles appartiennent à la carte (V1c) et ne soient plus des orphelines.
    "tuyau_subdivise": "tuyau (build_tuyau_subdivise — méga-polygones en morceaux ST_Subdivide, dédup SUP)",
    # COUVERTURE-24 — clé de fraîcheur de tuyau_subdivise (spatial_layers au moment du build), lue par
    # `labuse rebuild` : la fiche lit ses aléas dans tuyau_subdivise, une couche rechargée doit l'y retrouver.
    "tuyau_subdivise_meta": "clé de fraîcheur de tuyau_subdivise (build_tuyau_subdivise, COUVERTURE-24)",
    "mvt_communes": "tuyau (build_mvt_communes — contours IGN des 24 communes)",
    "tuyau_piscines": "tuyau (build_tuyau_piscines — piscines dédoublonnées + niveau de confiance)",
    # PISCINES-2 — source UNIQUE fusionnée FLAIR ∪ CoSIA (dédoublonnées à 5 m, statut selon la
    # précision mesurée par classe), fabriquée par `labuse piscines-build`. Lue par l'outil Piscines,
    # la carte et la fiche (remplace la lecture de parcel_equipements/tuyau_piscines par l'outil).
    "piscines": "source unique piscines (piscines-build — FLAIR ∪ CoSIA dédoublonnées, statut servie/à confirmer/écartée)",
    "tuyau_telepherique": "tuyau (build_tuyau_telepherique — Papang servi + ligne Payanké projet)",
    "tuyau_sup": "tuyau (build_tuyau_sup — SUP dissoute par famille, opacité uniforme au zoom)",
    # RECETTE-1 C5 (décision Vic) — polygones ICPE rattachés à la parcelle (ST_Contains, agrégés,
    # subdivisés ≤ 256 sommets), fabriqués par api/couches_tuyau.py (DROP/CREATE AS, reconstruits au
    # run) : artefact du tuyau vectoriel, comme tuyau_subdivise/tuyau_sup — pas un réservoir (V1c).
    "tuyau_icpe": "tuyau (couches_tuyau — ICPE polygones rattachés parcelle, miroir carte/fiche)",
    "p_model_bati": "modèle P (features bâti) — emprise_bati_m2 = emprise_bati_scoring_m2 "
                    "(MAX(BD TOPO, CoSIA), COHERENCE-FIX-2) : entrée scoring, JAMAIS l'emprise bâtie client",
    "p_model_candidates": "modèle P (candidats)",
    "p_model_dataset": "modèle P (dataset v1)",
    "p_model_dataset_v2": "modèle P (dataset v2)",
    "p_model_dataset_v2bis": "modèle P (dataset v2bis)",
    "p_model_ext_copro": "modèle P ext (copropriétés)",
    "p_model_ext_dataset": "modèle P ext (dataset)",
    "p_model_ext_dvf": "modèle P ext (DVF)",
    "p_model_ext_mut_all": "modèle P ext (mutations)",
    "p_model_ext_mut_l2": "modèle P ext (mutations L2)",
    "p_model_frame": "modèle P (trame)",
    "p_model_geo": "modèle P (géo)",
    "p_model_layers_sub": "modèle P (couches sous-échantillonnées)",
    "p_model_mut_all": "modèle P (mutations)",
    "p_model_mut_l2": "modèle P (mutations L2)",
    "p_model_permits": "modèle P (permis)",
    "p_model_static": "modèle P (statique)",
    "module_division": "module division",
    "division_or_candidates": "division (candidats or)",
    "division_or_revue_snapshot": "division (photo de revue)",
    # SOURCES-1 (merge origin/main) : la feature « Blocs fonciers » (OUTILS-MUSCLER-3) est
    # désormais mergée — ses deux tables, calculées par le batch `blocs-build`
    # (blocs.build_blocs : composantes connexes par SIREN sur le cadastre PM), sont un
    # artefact fabriqué (comme division_or_candidates), plus un « résidu » de branche.
    "parcel_blocs": "blocs fonciers (blocs-build)",
    "parcel_bloc_membres": "blocs fonciers — membres (blocs-build)",
    "parcel_au_statut": "statut AU (builder)",
    # KELFONCIER-FIX-1 (Lot H) — rattachement établissement→parcelle par l'adresse BAN (build
    # etablissement_parcelle, rejoué au job mensuel SIRENE) : artefact fabriqué, lu par la fiche §3.
    "etablissement_parcelle": "rattachement établissement→parcelle par la BAN (build-etablissement-parcelle)",
    "parcel_zone_plu": "zonage parcelle (builder GPU)",
    "parcel_couche_intersection": "intersections parcelle × couche précalculées (VITESSE-FIX-1 : fiche servitudes + Gabarit zone)",
    "parcel_couche_intersection_meta": "version des sources de parcel_couche_intersection (fraîcheur)",
    "parcel_terrain": "terrain (pente/ortho builders)",
    "parcel_vue_mer": "vue mer (viewshed RGE ALTI — RECETTE-7 lot D)",
    "parcel_geometrie": "géométrie parcelle (builder)",
    "parcel_bati_revele": "bâti révélé (builder)",
    "parcel_constructibilite": "constructibilité (builder)",
    "parcel_filtre_bati": "filtre bâti (scoring)",
    "parcel_acquerabilite": "lignée/tête (scoring)",
    "parcel_entree_tete": "lignée/tête (scoring)",
    "parcel_adresse": "rattachement adresses (builder BAN)",
    "parcel_enrichment": "enrichissement fiche (builder)",
    "parcel_signals": "signaux parcelle (builder)",
    "parcel_signaux_vie": "signaux de vie (builder)",
    "parcel_veille_succession": "veille succession (score V)",
    "parcel_renouvellement": "renouvellement (builder)",
    "parcel_viabilisation": "viabilisation (builder)",
    "parcel_pau": "PAU — parties actuellement urbanisées (rnu.py)",
    "commune_pau": "PAU commune (rnu.py)",
    "parcel_source_results": "résultats par source (cascade)",
    "spatial_layers_sub": "couches sous-échantillonnées (cascade)",
    "m10_permit_delais": "délais permis (builder Sitadel)",
    "pc_caducs": "PC caducs (builder)",
    "defisc_fenetres": "fenêtres défisc (builder)",
    "surface_d_events": "surface D (événements)",
    "grid_capacity": "capacité réseau (viabilisation)",
    "matching_review_queue": "file de revue matching (score V)",
    "entonnoir_motifs": "entonnoir des motifs (scoring)",
    "zone_isochrone_cache": "cache isochrones (étude de zone)",
    "commune_contexte_cache": "cache fiche commune",
    # VITESSE-2 (Lots 1 & 7, V1c) — caches PARTAGÉS en base lus par TOUS les workers, écrits par le
    # job `fiche-commune-cache` / `labuse rebuild` / le réchauffage de déploiement, invalidés par la clé
    # de fraîcheur du run servi. Artefacts de build (comme mvt_tile_cache / commune_contexte_cache) :
    # les déclarer les fait appartenir à la carte (V1c) au lieu d'être des orphelines. Vus en prod
    # depuis DEPLOY-1028b (auto-créées au 1ᵉʳ écrivain).
    "comparateur_raw_cache": "cache partagé des indicateurs comparateur des 24 communes (VITESSE-2 Lot 1)",
    "fiche_cache": "cache partagé des fiches parcelle PUBLIQUES multi-worker (VITESSE-2 Lot 7)",
    "v_foncier_propension_vendre": "vue (score V)",
    "v_foncier_sous_pression": "vue (score V)",
    "v_parcel_dvf_last": "vue (DVF dernier passage)",
    "v_parcelle_contact_compte": "vue (CRM)",
    "v_passoire_thermique": "vue (DPE)",
    "v_pm_propension_vendre": "vue (score V)",
}

#: Tables d'EXPLOITATION : la machine elle-même (comptes, journal, registre, filtres,
#: événements, sessions, IA, CRM, paiement…). valeur = rôle (lisible).
TABLES_EXPLOITATION: dict[str, str] = {
    # SOURCES-FIX-4 (F-08/F-09) — journaux d'exploitation trouvés hors registre.
    "plu_veille_etat": "état de la veille PLU nocturne (controle_plu.py, job plu-veille-nuit)",
    "fraicheur_controle_nuit": "journal du contrôle de millésime nocturne (controle_millesime.py, job fraicheur-nuit)",
    "data_sources": "catalogue des sources",
    "communes_referentiel": "référentiel des 24 communes (cible des clés étrangères, CIRCUIT-5 lot 4)",
    "ingestion_runs": "journal d'ingestion",
    # SCORING-6 lot F — journal append-only des deltas d'ingestion (source, date, parcelles
    # touchées) : trace de la VANNE pour préparer un recalcul ciblé (scoring/ingestion_journal.py).
    "ingestion_delta": "journal des deltas d'ingestion (la vanne)",
    "mnt_tiles": "tuilage + point de reprise de l'ingestion RGE ALTI MNT (RECETTE-7 lot D)",
    "source_veille": "sentinelle des sources",
    # CHASSE-FIX-3 (C3-06/C3-07, V1c) — état clé-valeur de la CHAÎNE DE FRAÎCHEUR (DVF lastmod,
    # réveil DPE, et désormais la version de règle des tables dérivées : `derive:<table>:rule_version`).
    # Écrite par ingestion/fraicheur.py + fraicheur_caches.marquer_regle_derivee, lue par fraicheur_caches.
    # Table d'EXPLOITATION active (jamais une orpheline) : avant CHASSE-FIX-3 elle n'était matérialisée
    # que lorsque la chaîne tournait ; la stamper au rebuild la rend permanente → la déclarer éteint V1c
    # sans rien désactiver (même raison que coherence_runs ci-dessous).
    "fraicheur_etat": "état de la chaîne de fraîcheur (lastmod, réveils, versions de règle des dérivés)",
    "source_checks": "contrôles de sources",
    "source_radar": "radar de sources",
    # CIRCUIT-1 lot 6 — rapports des agents de source (verdict + preuve datée par passage) ;
    # l'agent n'écrit QUE cette table (+ source_veille sur `nouvelle`) — exploitation (agent_source.py).
    "source_agent_rapports": "rapports des agents de source",
    "registre_chiffres": "miroir du registre (données)",
    "registre_robinets": "miroir du registre (robinets)",
    "registre_aretes": "miroir du registre (arêtes)",
    "circuit_journal": "journal du circuit",
    # CHASSE-FIX-2 (Étape 0, V1c) — journal des passages du banc de cohérence (COHERENCE-FIX-1,
    # écrit par coherence_journal.py / jobs.py, lu par l'onglet « Cohérence » de la page Données).
    # Table d'EXPLOITATION active (jamais une orpheline à purger) : la déclarer éteint V1c sans
    # rien désactiver — elle a un écriveur et un lecteur dans le code servi.
    "coherence_runs": "journal des passages du banc de cohérence",
    # REMISE-1 (Lot B, V1c) — journal des passages du banc de CHASSE (chasse_journal.py : CREATE TABLE
    # IF NOT EXISTS chasse_runs ; écrit par `labuse chasse`, lu par chasse_journal + la page Données).
    # Table d'EXPLOITATION active (jamais une orpheline à purger) — même raison que coherence_runs :
    # matérialisée en prod dès que le banc tourne, elle a un écriveur ET un lecteur dans le code servi.
    "chasse_runs": "journal des passages du banc de chasse (chasse_journal.py)",
    # AUTONOMIE-2 (V1c) — instantanés du Signal marché (signal_instantane.py : CREATE TABLE IF NOT
    # EXISTS signal_instantanes ; écrit par le job de snapshot, lu par l'app). Même catégorie que
    # coherence_runs/chasse_runs : table d'EXPLOITATION active (écriveur + lecteur dans le code servi),
    # matérialisée en prod dès que le Signal tourne → la déclarer éteint V1c sans rien désactiver
    # (elle sortait en orpheline « sans action » au 1ᵉʳ passage des verrous post-DEPLOY-AUTONOMIE).
    "signal_instantanes": "instantanés du Signal marché (signal_instantane.py)",
    "circuit_candidat_assume": "candidat assumé (V3a — déclaration journalisée, réversible)",
    "circuit_ecarts": "sonde — fuites",
    "circuit_eau_ancienne": "sonde — eau ancienne",
    "circuit_controles": "sonde — passages",
    "filtre_resultats": "filtres — résultats",
    "filtre_versions": "filtres — versions",
    "run_bascule_journal": "journal des bascules",
    "served_run_exceptions": "exceptions du run servi",
    "comptes": "comptes clients",
    "utilisateurs": "utilisateurs",
    "sessions_auth": "sessions",
    "totp_2fa": "2FA",
    "totp_secours": "2FA (codes de secours)",
    "api_keys": "clés API partenaires",
    "acces_gels": "gels d'accès",
    "abuse_scores": "protection anti-abus",
    "admin_alertes": "alertes admin",
    "consultation_log": "journal des consultations",
    "export_fingerprints": "empreintes d'export",
    "evenements_compte": "événements de compte",
    "event_log": "journal d'événements",
    "event_seen": "événements vus",
    "usage_events": "usage (événements)",
    "usage_compteurs": "usage (compteurs)",
    "alertes": "alertes clients",
    "veilles": "veilles",
    "veille_reprise": "reprise de veille",
    "watch_zones": "zones surveillées",
    "watch_zone_zonage_snap": "photos zonage des zones surveillées",
    "watch_snapshots": "photos de veille",
    "watched_parcels": "parcelles suivies",
    "saved_filters": "filtres enregistrés",
    "saved_searches": "recherches enregistrées",
    "notif_canaux": "canaux de notification",
    "notif_prefs": "préférences de notification",
    "suggestions": "suggestions",
    "retours": "retours utilisateurs",
    "signalements": "signalements",
    "parcel_feedback": "retours parcelle",
    "pipeline_entries": "CRM — pipeline",
    "crm_columns": "CRM — colonnes",
    "contact_etiquette_log": "CRM — étiquettes",
    "commune_contacts": "contacts communes",
    "projets": "projets clients",
    "projet_parcelles": "projets — parcelles",
    "programmes": "programmes (promo)",
    "match_profiles": "profils de matching partenaires",
    "share_links": "liens de partage",
    # DOCS-1 lot B — bibliothèque « Mes documents » : la RECETTE d'un document généré (jamais le PDF),
    # cloisonnée par compte (api/tenant SCOPED_TABLES) — exploitation, pas une donnée servie (V1c).
    "documents_generes": "bibliothèque « Mes documents » (recette d'un document, cloisonnée par compte)",
    "courrier_demandes": "courrier — demandes",
    "courrier_envois": "courrier — envois",
    "courrier_opposition": "courrier — registre d'opposition (stop@labuse.immo)",
    "courrier_config": "courrier — paramètre coût prestataire (daté)",
    "flash_commandes": "commandes Flash",
    "stripe_events": "paiement Stripe",
    "licence_mails": "licences (mails)",
    "copilote_conversations": "Copilote — conversations",
    "copilote_messages": "Copilote — messages",
    "copilote_faits": "Copilote — faits",
    "copilote_telemetrie": "Copilote — télémétrie",
    # COPILOTE-2 lot 4 — les tables agent_runs/agent_events/agent_run_parcels (moteur v1) sont retirées.
    "ia_log": "IA — grand livre",
    "ia_cache": "IA — cache",
    "ia_ask_quota": "IA — quotas",
    "nl_query_log": "IA — requêtes NL",
    "app_reglages": "réglages applicatifs",
    # CIRCUIT-6 (merge main) — trois tables applicatives de RECETTE-10/11/12 classées (V1c) :
    "mail_queue": "file d'envoi de mails (exploitation)",
    # TESTS-FIX-1 — filigrane d'état du digest Radar (dernier dépôt vu par nom), créé au vol par
    # pige/digests.py : état d'exploitation, pas une donnée servie ni une orpheline à purger (V1c).
    "pige_watermark": "filigrane du dernier dépôt vu par le digest Radar (exploitation)",
    "prefs_carte": "préférences de carte par utilisateur",
    "questionnaire_financier": "questionnaire du Financier (saisies client)",
    "bilan_params": "paramètres de bilan",
    "entite_acronyme": "référentiel des acronymes",
    "lettre_zonage_refs": "références lettre de zonage",
    "piscine_corrections": "curation humaine (piscines)",
    # ROUGES-RESTANTS (V1c) — cinq tables créées par le code servi mais jamais déclarées à la
    # carte (même recette que coherence_runs/fraicheur_etat : table d'EXPLOITATION active, un
    # écriveur + un lecteur dans le code servi, jamais une orpheline à purger) :
    "job_runs": "journal des passages de jobs (jobs_journal.py, SOLIDITE-1)",
    "ops_incidents": "incidents d'exploitation (ops_alertes.py)",
    "bilan_ratios": "ratios de bilan maison par compte (models.ensure_bilan_ratios, BILAN-1)",
    "parcel_zone_plu_version": "cache — signature de version du zonage PLU des tuiles (api/tiles.py)",
    "parcel_couche_intersection_build": "cache — build des intersections parcelle×couche (api/tiles.py)",
    # ROUGES-7 (V1c) — deux tables du code servi, absentes de la carte (même recette : écriveur +
    # lecteur dans le code servi, jamais une orpheline à purger). `parcel_cadastre_remplacement` est
    # LUE par la garde « parcelle disparue » (cadastre_disparue.py, FAISA-REGLES-1 D-028) — présente
    # en prod (3007 lignes), importée sur le Mac par COHERENCE-HOOK-1. `verite_sources_runs` est le
    # rapport ÉCRIT+LU par le banc vérité-sources (verite_sources.py).
    "parcel_cadastre_remplacement": "cadastre — parcelles de remplacement (lues par la garde « parcelle disparue »)",
    "verite_sources_runs": "rapport du banc vérité-sources (verite_sources.py)",
    # OPS-URGENCE-3 (V1c) — HUIT tables créées par le code servi mais jamais déclarées à la carte
    # (révélées orphelines au passage des verrous du 06/11). Même recette que job_runs/ops_incidents :
    # tables d'EXPLOITATION actives (un écriveur + un lecteur dans le code servi), jamais des
    # orphelines à purger. Sept portent la mémoire de JOHN (second de bord, feat/john-taylor-2),
    # la huitième est l'ancre de vigie des jobs (OPS-NUIT-2). Les déclarer les fait appartenir à la
    # carte → V1c vert (le trou venait d'avoir ajouté les tables sans les déclarer au registre).
    "job_premiere_vue": "ancre du 1ᵉʳ passage vu de chaque job (jobs_journal.py, vigie « jamais réussi » OPS-NUIT-2)",
    "john_carnet": "carnet de bord de John — décisions/notes (john/carnet.py)",
    "john_conversations": "fils de conversation de John (john/chat.py)",
    "john_ecarts_acceptes": "écarts de cohérence acceptés par John (john/actions.py)",
    "john_journal": "journal des gestes de John (john/journal.py)",
    "john_messages": "messages des conversations de John (john/chat.py)",
    "john_resume": "résumés du matin écrits par John (john/resume.py)",
    "john_veille": "résultats de la veille de John (john/veille.py)",
    # CIRCUIT-5b lot 1 — rpls_commune (→ rpls_sdes) et commune_conso_enaf (→ enaf_cerema) sont
    # désormais des RÉSERVOIRS de première classe (voir RESERVOIR_TABLES), plus des tables
    # d'exploitation « servies sans réservoir » : une source = une ligne data_sources.
}

#: Relations système PostGIS — jamais orphelines, jamais purgées.
POSTGIS: frozenset[str] = frozenset({
    "spatial_ref_sys", "geometry_columns", "geography_columns", "raster_columns", "raster_overviews",
})

#: Tables SERVIES par un écran mais sans ligne `data_sources` (ou sans slug réservoir) — la
#: question est pour Vic : créer la ligne au catalogue, ou rattacher à une ligne existante.
#: Elles apparaissent au Résumé sous « à décider » (lot 1.4) — PAS des orphelines.
#: CIRCUIT-5b lot 1 — les quatre « à rattacher » de CIRCUIT-5 sont TRANCHÉS : ce sont des
#: sources, entrées au catalogue (data_sources), au pont (NOM_VERS_SLUG) et à la carte
#: (RESERVOIR_TABLES : annuaire_service_public, rnic_anah, rpls_sdes, enaf_cerema). Plus aucun
#: rattachement en attente — le dict reste (le Résumé le lit) mais vide.
RATTACHEMENTS_A_DECIDER: dict[str, str] = {}

#: Action proposée pour les orphelines CONNUES (curation CIRCUIT-5 — la purge reste le geste
#: de Vic, `labuse tables purger --apply`). Une orpheline hors de ce dict = « à décider ».
ACTIONS_PROPOSEES: dict[str, str] = {
    # (SOURCES-1 : parcel_blocs / parcel_bloc_membres étaient ici en « résidu de branche non
    # mergée » ; OUTILS-MUSCLER-3 étant désormais mergée, elles sont classées en TABLES_FABRIQUEES
    # — ce ne sont plus des orphelines.)
    # COPILOTE-2 lot 4 — le moteur de missions lourdes v1 est retiré : ses 3 tables (agent_runs /
    # agent_events / agent_run_parcels) ne sont plus créées ni au registre. Elles deviennent orphelines
    # dans la base existante, en attente du geste de Vic (purge → schéma poubelle, jamais un DROP).
    "agent_runs": "purger (moteur Copilote v1 retiré — COPILOTE-2)",
    "agent_events": "purger (moteur Copilote v1 retiré — COPILOTE-2)",
    "agent_run_parcels": "purger (moteur Copilote v1 retiré — COPILOTE-2)",
    # AUTONOMIE-2 (V1c) — orphelines de PROD révélées au 1ᵉʳ passage des verrous post-DEPLOY-AUTONOMIE.
    "mvt_overlays": "purger (overlay MVT V1 zonage/PPR île RETIRÉ — COUCHES-RETRAIT-1 lot 3, plus aucun lecteur)",
    "_cad_sm1_disparues": "archiver (table de travail — audit intersections cadastre SM1, scripts/audit/intersections)",
    "_cad_sm1_geommodif": "archiver (table de travail — audit intersections cadastre SM1, scripts/audit/intersections)",
    "_cad_sm1_nouvelles": "archiver (table de travail — audit intersections cadastre SM1, scripts/audit/intersections)",
    "_lota_grave_parcels": "purger (photo de travail LOT A)",
    "algo2_prop_features": "purger (features d'essai algo2)",
    "backup_sp_ppr_avant_littoral": "purger (backup PPR avant littoral — Saint-Pierre)",
    "backup_spaul_ppr_avant_littoral": "purger (backup PPR avant littoral — Saint-Paul)",
    "cascade_ext_avant": "purger (photo avant cascade ext — plus aucun lecteur)",
    "conso_baseline_commune": "archiver (baseline conso — plus aucun lecteur)",
    "m50_marker": "purger (marqueur de migration M50)",
    "m6_a02_backup_plu_dup": "purger (backup M6 doublons PLU)",
    "m6_p103_backup_dvf_surfaces": "purger (backup M6 surfaces DVF)",
    "m6_snapshot_mvt_post2a": "purger (photo M6 tuiles)",
    "m6_snapshot_mvt_post2b": "purger (photo M6 tuiles)",
    "mv_toitures_tertiaires": "archiver (matérialisation toitures tertiaires — plus aucun lecteur)",
    "ortho_verdicts_quarantaine": "archiver (quarantaine ortho historique)",
    "p_model_bati_features": "purger (features d'essai modèle P)",
    "p_model_scores_2026": "archiver (scores modèle P 2026 — photo)",
    "p_model_static_pre_v8": "archiver (photo pré-v8 — débranchée de bascule_gardes, CIRCUIT-5b lot 4 ; orpheline ordinaire, purge au geste de Vic)",
    "parcel_adjacence": "archiver (adjacence — plus aucun lecteur)",
    "parcel_au_statut_pre_m32": "purger (photo pré-M32, CIRCUIT-0)",
    "parcel_au_statut_prebascule": "purger (photo pré-bascule)",
    "parcel_residuel_pre_v8": "archiver (photo pré-v8 — débranchée de bascule_gardes, CIRCUIT-5b lot 4 ; orpheline ordinaire, purge au geste de Vic)",
    "parcel_residuel_rerun": "purger (rerun d'essai)",
    "parcel_vue_mer": "archiver (vue mer — plus aucun lecteur)",
    "parcel_zone_plu_prebascule": "purger (photo pré-bascule)",
    "pv_registry": "archiver (registre PV — plus aucun lecteur)",
    "qa_cadastre_bati": "archiver (QA bâti cadastre — passe historique)",
    "repli_pcov": "purger (repli de migration)",
    "repli_sp_residuel": "purger (repli de migration)",
    "segment_presets": "archiver (presets de segments — plus aucun lecteur)",
    "segment_preset_counts": "archiver (compteurs de presets — plus aucun lecteur)",
    "solar_api_cache": "purger (cache API solaire mort)",
    "tdl_faisa": "purger (table de travail faisa)",
    "zone_cat_p": "archiver (catégories de zone P — plus aucun lecteur)",
}


def tables_reservoirs() -> set[str]:
    """Toutes les relations déclarées servies par un réservoir."""
    return {t for rt in RESERVOIR_TABLES.values() for t in rt.tables}


def tables_carte() -> set[str]:
    """La carte complète : tout ce qu'un moteur a le droit de lire."""
    return tables_reservoirs() | set(TABLES_FABRIQUEES) | set(TABLES_EXPLOITATION) | set(POSTGIS)


def reservoirs_de(table: str) -> tuple[str, ...]:
    """Les réservoirs qui servent cette table (une table peut être partagée : ortho/IRC…)."""
    return tuple(sorted(slug for slug, rt in RESERVOIR_TABLES.items() if table in rt.tables))


def orphelines(relations: set[str]) -> set[str]:
    """Les orphelines : relations du schéma hors carte. CALCULÉ, jamais énuméré en dur."""
    return set(relations) - tables_carte()
