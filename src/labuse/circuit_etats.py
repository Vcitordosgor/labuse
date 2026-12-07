"""CIRCUIT-P (lot 1.4) — LA FONCTION D'ÉTAT UNIQUE, côté serveur.

Un réservoir et un robinet portent chacun UNE couleur et UN libellé court, calculés ICI et nulle
part ailleurs : le front ne recalcule rien (règle 1.4). C'est la transposition fidèle de
`tankEtat` / `tapEtat` de `docs/CIRCUIT/maquette-circuit-v8.html` (la référence visuelle validée
par Vic le 06/09/2026) sur les VRAIES données de l'endpoint `/admin/circuit`.

Cinq couleurs, une par sens (règle 6) :
  · mint  — ça coule       · ambre — à regarder
  · rouge — bloqué / fuite  · gris — vide / manuel   · mauve — agent / IA

Ce module porte aussi les DEUX regroupements d'affichage : la famille d'affichage d'un réservoir
(la colonne `category` de `data_sources` est fine — 28 valeurs ; la maquette les range en
familles lisibles) et la catégorie d'affichage d'un robinet (le champ `categorie` du registre est
un slug court). L'ORDRE est celui de la maquette.

Divergences avec la maquette, tranchées par l'option la plus sûre et écrites (règle d'autonomie) :
  · la maquette a des états qu'AUCUNE donnée live ne porte encore — `horloge qui ment`,
    `écart à la règle`, `choix LABUSE`, `agent en route`. On les GARDE dans la grammaire (couleur +
    libellé), déclenchés par un champ que le live ne remplit pas encore ; CIRCUIT-4 (règles) et un
    détecteur d'horloge les brancheront (accroche notée au compte-rendu). Live : 0 faux positif.
  · `à vérifier (cadence dépassée)` (le drapeau réel `a_verifier`) n'existe pas dans la maquette :
    on l'ajoute en ambre (« à regarder »), dans la même grammaire.
  · CIRCUIT-P2 (lot 2.1) — « hors moteur » ne désigne QUE `sql_propre` et `front` (un chiffre qui
    court-circuite le moteur : SQL brut servi ou calcul fait au front) ; ceux-là doivent être à 0
    depuis CIRCUIT-2. Un `passe_plat` (une valeur brute d'un réservoir servie telle quelle, déclarée
    au registre) est NEUTRE, pas « hors moteur ». `constante` est délibéré. Seuls `moteur` et
    `passe_plat` alimentent normalement un robinet ; `sql_propre`/`front` sont la régression à voir.
"""
from __future__ import annotations

# ── CIRCUIT-P2 (lot 2.1) — les préfixes de `calcul` qui court-circuitent le moteur (à rebrancher).
#    Un `passe_plat` (valeur brute déclarée) et une `constante` ne comptent PAS : état neutre. ──
HORS_MOTEUR_PREFIXES = ("sql_propre", "front")

def est_hors_moteur(calcul: str | None) -> bool:
    """Un chiffre est-il servi HORS moteur ? (SQL brut ou calcul au front — jamais un passe-plat.)"""
    return (calcul or "").split(":")[0] in HORS_MOTEUR_PREFIXES

# ── familles d'affichage : slug fin (data_sources.category) → famille lisible, DANS L'ORDRE ──
FAMILLES_ORDRE = [
    "Parcelles et propriété",
    "Urbanisme et règles",
    "Risques, nature, patrimoine",
    "Marché, logement, permis",
    "Énergie, réseaux, assainissement",
    "Économie, équipements, accès",
    "Terrain, sol, imagerie",
    "Hubs et catalogues",
    "Voulues, absentes",
    "LABUSE interne",
]
FAMILLE_DE_CATEGORIE = {
    "cadastre": "Parcelles et propriété", "potentiel": "Parcelles et propriété",
    "proprietaire": "Parcelles et propriété", "foncier": "Parcelles et propriété",
    "urbanisme": "Urbanisme et règles", "fiscal": "Urbanisme et règles",
    "reglementaire": "Urbanisme et règles", "reglement": "Urbanisme et règles",
    "risques": "Risques, nature, patrimoine", "environnement": "Risques, nature, patrimoine",
    "agricole": "Risques, nature, patrimoine", "patrimoine": "Risques, nature, patrimoine",
    "signal": "Risques, nature, patrimoine",
    "marche": "Marché, logement, permis", "dynamique": "Marché, logement, permis",
    "logement": "Marché, logement, permis",
    "reseaux": "Énergie, réseaux, assainissement", "energie": "Énergie, réseaux, assainissement",
    "assainissement": "Énergie, réseaux, assainissement",
    "acces": "Économie, équipements, accès", "attractivite": "Économie, équipements, accès",
    "economie": "Économie, équipements, accès",
    "topographie": "Terrain, sol, imagerie", "occupation_sol": "Terrain, sol, imagerie",
    "imagerie": "Terrain, sol, imagerie", "terrain": "Terrain, sol, imagerie",
    "hub": "Hubs et catalogues",
    "aucune": "Voulues, absentes",
    "interne": "LABUSE interne", "labuse": "LABUSE interne",
}

def famille_affichage(categorie: str | None) -> str:
    """La famille lisible d'un réservoir depuis sa `category` fine ; défaut : « Autres »."""
    return FAMILLE_DE_CATEGORIE.get((categorie or "aucune"), "Autres")


# ── catégories d'affichage des robinets : slug registre → libellé lisible, DANS L'ORDRE ──
CATEGORIES_ORDRE = [
    ("fond", "Fonds de carte"), ("couche", "Couches"), ("outil", "Outils"),
    ("fiche", "Fiches"), ("copilote", "Copilote"), ("veille", "Veille"),
    ("projets", "Projets"), ("crm", "CRM"), ("notification", "Notifications"),
    ("pdf", "PDF"), ("page_client", "Pages client"), ("admin", "Admin"),
]
CATEGORIE_LIBELLE = dict(CATEGORIES_ORDRE)

def categorie_affichage(slug: str | None) -> str:
    return CATEGORIE_LIBELLE.get(slug or "", (slug or "?").capitalize())


# ── pont nom → slug de réservoir (reservoirs.csv, inventaire validé) : relie une ligne
#    data_sources (id numérique + nom) au slug du registre, pour allumer réservoir → catégories.
#    Un réservoir absent de ce pont s'allume seul (comportement d'avant CIRCUIT-P), sans erreur. ──
NOM_VERS_SLUG = {
    # GEOPF-3 — les 7 nouvelles sources (couches ingérées) → leur réservoir (RESERVOIR_TABLES).
    'GéoMCE — mesures compensatoires': 'geomce',
    'SCOT (GPU)': 'scot_gpu',
    'Zones exclues EnR sauf toiture (OFB/APER)': 'enr_aper_ofb',
    'Contraintes EnR près des habitations (Géoplateforme)': 'enr_habitation_wmts',
    'BD NYME — lieux-dits (IGN)': 'bd_nyme',
    'SCAN 50 historique 1950 (IGN)': 'scan50_1950',
    'EduGéo Réunion 1980 (IGN)': 'edugeo_1980',
    'Fonds de carte IGN en direct (Plan IGN v2, Ortho Express, orthos historiques)': 'fonds_ign_direct',   # SOURCES-FIX-4 F-10
    'Ville de Saint-André — pièces graphiques du PLU (numérisation LABUSE)': 'saint_andre_pieces_plu',   # SOURCES-FIX-4 F-06
    # COUCHES-REGISTRE-2 lot 1 — seed des contours communaux (réservoir communes_ign, repère limites_communes).
    'Communes La Réunion — contours (IGN ADMIN EXPRESS via geo.api.gouv, seed)': 'communes_ign',
    # SOURCES-FIX-4 lot B — ex-fantômes F-01/F-02/F-03 (lignes data_sources 158-160).
    "Conservatoire du littoral — périmètres d'intervention": 'cdl_intervention',
    'GPU — ZAD et préemption ENS (info-surf)': 'gpu_zad_ens',
    'Préemption SAFER — zones A et N du PLU (règle LABUSE)': 'safer_preemption_plu',
    'RNB — Référentiel National des Bâtiments': 'rnb',
    'OCS GE (IGN) — occupation du sol et artificialisation': 'ocsge',
    'Cadastre (API Carto PCI)': 'cadastre_api_carto',
    'Cadastre Etalab (bulk DGFiP/Etalab)': 'cadastre_etalab_bulk',
    'Urbanisme PLU/GPU (API Carto)': 'gpu_plu_api_carto',
    'Géorisques': 'georisques_api',
    'DVF / valeurs foncières': 'dvf',
    'RGE ALTI (altimétrie)': 'rge_alti',
    'Parc National de La Réunion (INPN)': 'parc_national_inpn',
    'Forêts publiques (ONF)': 'forets_onf_bdtopo',
    'Potentiel foncier Région (Région ODS)': 'potentiel_foncier_region',
    'RPG — déclarations agricoles (IGN/ASP)': 'rpg_proxy_ign',
    'Région Réunion Open Data (Opendatasoft)': 'region_ods_hub',
    'PEIGEO (hub régional)': 'peigeo_hub',
    'DEAL Réunion (WMS/WFS)': 'deal_wms_wfs',
    'Géoplateforme IGN': 'geoplateforme_hub',
    'data.regionreunion.com — Potentiel foncier': 'potentiel_foncier_ods',
    "SITADEL (autorisations d'urbanisme)": 'sitadel',
    'BD TOPO IGN': 'bd_topo',
    'Base Adresse Nationale': 'ban',
    'OpenStreetMap / Overpass': 'osm_overpass',
    'BPE INSEE': 'bpe_insee',
    'SIRENE': 'sirene_recherche_entreprises',
    'IGN BD CARTO V5 — occupation du sol': 'bd_carto_ocs',
    'ABF / Monuments historiques': 'abf_merimee',
    'INPN / patrinat — espaces protégés': 'inpn_espaces_proteges',
    'VRD / assainissement (SPANC)': 'spanc_epci',
    'Fichiers fonciers (Cerema)': 'fichiers_fonciers_cerema',
    "Cerema / GéoLittoral — indicateur d'érosion côtière": 'erosion_cotiere_geolittoral',
    'BODACC (procédures collectives)': 'bodacc',
    'DEAL Réunion — PPR / aléas': 'deal_ppr',
    'INPI RNE (dirigeants)': 'inpi_rne',
    'Géorisques — sites et sols pollués': 'georisques_ssp',
    'Géorisques — cavités souterraines': 'georisques_cavites',
    'Géorisques — ICPE': 'georisques_icpe',
    'Cartofriches (Cerema)': 'cartofriches',
    'Géorisques — mouvements de terrain': 'georisques_mvt',
    "Systèmes d'endiguement et zones protégées (DEAL Lizmap)": 'endiguement',
    'BAN PLUS — lien adresse ↔ bâtiment (IGN)': 'ban_plus',
    'DPE ADEME (logements existants)': 'dpe_ademe',
    'QPV 2024 (ANCT)': 'qpv_2024',
    'Inventaire SRU (DHUP)': 'sru_dhup',
    'NPNRU (DEAL Réunion / ANCT)': 'npnru',
    'INSEE RP Logement 2023': 'insee_rp_logement',
    'Population légale (INSEE via geo.api.gouv)': 'population_legale',   # COHERENCE-FIX-1 lot E
    'PLH des 5 EPCI (extraction documentaire)': 'plh_epci',
    'RTAA DOM (textes réglementaires)': 'rtaa_dom',
    'SUP — assiettes GPU (API Carto)': 'sup_gpu',
    "Recherche d'entreprises (DINUM)": 'recherche_entreprises_dinum',
    'Classement sonore ITT (Cerema)': 'bruit_itt_cerema',
    '50 pas géométriques — limite haute (DEAL)': 'cinquante_pas_deal',
    'PVGIS (Commission européenne)': 'pvgis',
    'EDF SEI Réunion — open data': 'edf_sei_opendata',
    'Registre national des installations (ODRÉ)': 'odre_registre_installations',
    'Parkings OSM (loi APER)': 'parkings_osm_aper',
    'Filosofi INSEE (carreaux 200 m)': 'filosofi_carreaux',
    'BD ORTHO 20 cm (IGN)': 'bd_ortho',
    "Sudocuh (procédures d'urbanisme)": 'sudocuh',
    "GPU — zonages d'assainissement": 'gpu_zonage_assainissement',
    'Contours IRIS (IGN/INSEE)': 'contours_iris',
    'RGE ALTI 5 m (IGN)': 'rge_alti_5m',
    'INSEE RP2022 — fichier détail Logements (EGOUL)': 'insee_rp2022_egoul',
    "GPU — zonages d'assainissement (info-surf typeinf 19)": 'gpu_assainissement_infosurf',
    "Office de l'eau Réunion — Chroniques de l'eau": 'office_eau_chroniques',
    'BD ORTHO IRC (IGN)': 'bd_ortho_irc',
    'LiDAR HD — MNH 50 cm (IGN)': 'lidar_hd_mnh',
    'DGFiP — parcelles des personnes morales': 'dgfip_parcelles_pm',
    "ZFANG — zone franche d'activité nouvelle génération (Légifrance)": 'zfang',
    "FRR ex-ZRR — zone spéciale d'action rurale (Légifrance)": 'frr_ex_zrr',
    'Transport public — GTFS (PAN, 7 réseaux)': 'gtfs_pan',
    "OSM — transport (pôles d'échange & téléphérique)": 'osm_transport',
    'ZNIEFF (INPN/MNHN)': 'znieff_inpn',
    'ZNIEFF (INPN / Région)': 'znieff_region_ods',
    'CoSIA (couverture du sol IA, IGN)': 'cosia',
    "Radar (pige d'annonces)": 'radar_pige',
    'SIRENE établissements géolocalisés': 'sirene_etablissements',
    'MOBPRO (mobilités domicile-travail, INSEE)': 'mobpro',
    'Trafic RN (Région Réunion — SIR)': 'trafic_rn',
    'BDNB': 'bdnb',
    'EDF Réunion — lignes moyenne tension HTA (open data)': 'edf_hta',
    'TCSP — voies bus en site propre (OSM)': 'tcsp_osm',
    'Réunion Express — hypothèses de tracé (débat public CNDP)': 'reunion_express_cndp',
    'ECLN (commercialisation des logements neufs, SDES)': 'ecln',
    'LOVAC (logements vacants)': 'lovac',
    # CIRCUIT-5 lot 2 — le pont était incomplet (sources arrivées après CIRCUIT-P) :
    "Cadastre d'époque (Etalab / PCI vecteur DGFiP)": 'cadastre_epoque',
    'CatNat (arrêtés GASPAR / Géorisques)': 'catnat_gaspar',
    "Taxe d'aménagement — taux communaux (délibérations)": 'taxe_amenagement',
    # CIRCUIT-5b lot 1 — les quatre « à rattacher » entrent au catalogue :
    "Annuaire de l'administration (service-public.fr / DILA)": 'annuaire_service_public',
    'RNIC — registre national des copropriétés (Anah)': 'rnic_anah',
    'RPLS — répertoire des logements locatifs sociaux (SDES)': 'rpls_sdes',
    "Consommation d'espaces NAF (Cerema — portail de l'artificialisation)": 'enaf_cerema',
    # SOURCES-1 lot 1 — droit des sols :
    'GPU — emplacements réservés (prescriptions CNIG)': 'gpu_prescriptions_er',
    'GPU — espaces boisés classés (prescriptions CNIG)': 'gpu_prescriptions_ebc',
    'GPU — droit de préemption urbain (info-surf)': 'dpu_perimetres',
    "PEB — plans d'exposition au bruit (DGAC via annexes GPU)": 'peb_dgac',
    'Zonage ABC des communes (DHUP)': 'zonage_abc_dhup',
    'ZPPA — zones de présomption de prescription archéologique (Atlas des patrimoines)': 'zppa_culture',
    # SOURCES-1 lot 5 — la valeur :
    'Fibre Arcep — Ma connexion internet (immeuble)': 'arcep_fibre',
    'Taux de taxe foncière — fichier REI (DGFiP)': 'dgfip_rei',
    'ACV / PVD / ORT (DGALN — liste des communes)': 'anct_ort',
    'Loyers OLL — ADIL Réunion / AGORAH (réseau des observatoires)': 'loyers_oll',
    'Loyers DHUP — carte des loyers (annonces)': 'loyers_dhup',
    'Coût de construction (EPTB SDES + choix LABUSE)': 'cout_construction_sdes',
    # SOURCES-1 lot 6 — le foncier et les gens :
    'DFI — documents de filiation informatisés (DGFiP)': 'dgfip_dfi',
    'INSEE RP2022 — bases IRIS (logement, population)': 'insee_rp_iris',
    # SOURCES-1 lot 4 — cadre régional :
    "SAR — schéma d'aménagement régional (Région/DEAL)": 'sar_region',
    'DVF Réunion (Région, data.regionreunion.com)': 'region_dvf',
    # SOURCES-1 lot 3 — sols et bruit :
    "Géorisques — secteurs d'information sur les sols (SIS)": 'georisques_sis',
    'Géorisques — CASIAS (anciens sites industriels)': 'georisques_casias',
    'DEAL — cartes de bruit stratégiques (CBS)': 'deal_bruit_cartes',
    # SOURCES-1 lot 2 — nature et eau :
    'Ravines — domaine public fluvial (DEAL Carmen)': 'deal_dpf_dpe',
    'Zones humides — inventaires DEAL (Carmen)': 'deal_zones_humides',
    'Espaces protégés complémentaires — Ramsar, sites classés/inscrits (DEAL Carmen)': 'enp_complements_deal',
    'AZI / TRI — inondation (Géorisques GASPAR)': 'georisques_azi_tri',
    # SOURCES-1 lot 7 — chantiers (en attente de demande) + Cerema (convention) :
    "Zonages d'assainissement SIG complets (EPCI / régies)": 'assainissement_sig_epci',
    'Inventaires ZAE (EPCI — loi Climat et résilience)': 'zae_epci',
    'Périmètres de ZAC (EPCI / communes / EPF Réunion)': 'zac_perimetres',
    'OPAH / PIG (Anah / EPCI)': 'opah_pig',
    'Périmètres ORT infra-communaux (EPCI)': 'ort_perimetres_epci',
    'ENS du Département (Conseil départemental)': 'ens_departement',
    'Micro-données OLL (ADIL / AGORAH)': 'oll_microdonnees',
    'DV3F (Cerema)': 'dv3f',
}

def slug_reservoir(nom: str | None) -> str | None:
    return NOM_VERS_SLUG.get(nom or "")


# ── CIRCUIT-P6 (tâche 2) — LES SOURCES SANS MILLÉSIME PAR NATURE ─────────────────────────────
# Trois réservoirs n'ont AUCUN millésime amont à comparer : leur fraîcheur est vraie « par
# construction », pas parce qu'une sonde vient de passer. Les laisser en « jamais vérifiée » (gris)
# était un contresens — il n'y a rien à vérifier. Le mode `sans_millesime` (posé sur data_sources,
# cf. seed_sources.MODE_ET_CADENCE) les sort de ce gris et etat_reservoir les rend « à jour ». La
# RAISON, écrite, est portée par la vanne du réservoir (« à jour par construction — … »).
RAISON_SANS_MILLESIME: dict[str, str] = {
    'osm_overpass': "flux continu (planet hebdomadaire + diffs) : aucune version datée à comparer",
    'inpi_rne': "API RNE v3.0 sans extrait daté chez le producteur : pas de millésime publié "
                "(règle anti-invention 6.2)",
    'cout_construction_sdes': "donnée interne (choix LABUSE) : pas de producteur amont ni de millésime",
}
DEFAUT_SANS_MILLESIME = "sans millésime par nature : rien à comparer chez le producteur"

def raison_sans_millesime(nom: str | None) -> str:
    """La raison ÉCRITE du « à jour par construction » d'un réservoir sans millésime, par son nom."""
    return RAISON_SANS_MILLESIME.get(NOM_VERS_SLUG.get(nom or "", ""), DEFAUT_SANS_MILLESIME)


# ── L'ÉTAT D'UN RÉSERVOIR — CIRCUIT-P4 (lot 1) : TROIS états + un signal technique ──────────
# La maquette v9 (Sources) ne connaît qu'une palette : À jour · Nouvelle version · Échue
# (manuelle) · Jamais vérifiée · Sonde en panne. « À regarder » DISPARAÎT. Chaque source servie
# tombe dans EXACTEMENT une de ces cinq cases (invariant testé : la somme = la vitrine).
#
# Ce qui a été RETIRÉ par rapport à CIRCUIT-6, et pourquoi (arbitrages, cf. RAPPORT-CIRCUIT-P4) :
#   · « producteur injoignable » (ambre) : un échec de sonde n'est PAS un état de la source. La
#     source garde son dernier état confirmé ; l'échec ne devient visible qu'en « sonde en panne »
#     après 3 nuits d'échec NON-SSL (le lot 0 a supprimé les faux échecs SSL locaux). C'est la
#     règle 10 que le mandat vise : elle produisait 80 des 87 « à regarder ».
#   · « à vérifier » (cadence dépassée) : la sonde tourne chaque nuit ; une cadence un peu en retard
#     n'est pas un problème de la source. Replié sur « à jour » (le dernier contrôle vaut toujours).
#   · « INVISIBLE » / « en quarantaine » / « filtre avec des KO » / « agent en route » : ce ne sont
#     pas des états de FRAÎCHEUR de la source (la question de l'onglet Sources). La mesure de
#     remplissage et le verdict de filtre restent portés par le réservoir (page de détail) ; ils ne
#     colorent plus la pastille. Le vocabulaire de la page se limite aux cinq mots ci-dessus.
def etat_reservoir(r: dict) -> tuple[str, str]:
    veille = r.get("veille") or {}
    mode = r.get("mode") or "one_shot"
    statut = veille.get("statut")
    passage = veille.get("passage")
    echecs = int(veille.get("echecs_consecutifs") or 0)
    message = veille.get("dernier_message") or ""

    # (0) SANS MILLÉSIME PAR NATURE — CIRCUIT-P6 (tâche 2). Aucun millésime amont à comparer
    #     (OSM en flux continu, INPI RNE sans extrait daté, Coût de construction interne) : la
    #     source est « à jour par construction ». Mint, JAMAIS « jamais vérifiée » (il n'y a rien
    #     à vérifier). La raison écrite est portée par la vanne (raison_sans_millesime).
    if mode == "sans_millesime":
        return ("mint", "à jour")

    # (1) NOUVELLE VERSION — le producteur a publié plus récent que le servi → action « Injecter ».
    if statut == "nouvelle_version":
        return ("ambre", "nouvelle version")

    # (2) MANUELLE — pas de producteur à sonder : échéance dépassée ⇒ « Échue » (→ Déposer),
    #     dans l'échéance ⇒ « à jour », jamais alimentée ⇒ « jamais vérifiée ».
    if mode == "depot_manuel":
        # SILENCE-1 (point 7) — une manuelle JAMAIS alimentée (aucun contrôle) est « jamais vérifiée »
        # (gris, benin) = EN ATTENTE DE FICHIER : pas « échue », donc AUCUNE carte « Déposer » ni mail
        # tant qu'aucun fichier n'existe. C'est garanti en amont par `a_verifier` (dashboard) qui n'est
        # vrai QUE si un dépôt a déjà eu lieu ET que la cadence est dépassée ; la sous-ligne de la page
        # Sources dit explicitement « en attente de fichier ». Un rappel TRIMESTRIEL (cadence 91 j)
        # suffit une fois qu'un premier fichier aura été posé.
        if r.get("a_verifier"):
            return ("ambre", "échue")
        if not r.get("dernier_controle"):
            return ("gris", "jamais vérifiée")
        return ("mint", "à jour")

    # (3) SONDE EN PANNE — signal TECHNIQUE (rouge), 3 échecs NON-SSL consécutifs. Pas un état de
    #     la source : une panne de sonde n'a jamais rendu la donnée fausse. Un échec SSL (env local
    #     non branché sur un faisceau de CA) n'y entre pas — le lot 0 le rend impossible en prod.
    #
    #     TABLEAU-1 (point 3) — on SÉPARE les deux causes d'échec amont :
    #       · « illisible » = l'amont répond mais le FORMAT/URL a changé → c'est NOTRE lecteur qui est
    #         cassé : « en panne » dès 3 échecs (il faut recâbler la sonde).
    #       · « injoignable » = réseau/502/timeout → l'amont est SIMPLEMENT EN PANNE (ex. Overpass public
    #         saturé) : on ne crie pas tant que la panne a MOINS DE 7 JOURS. Le veilleur passe ~1×/jour
    #         (cadence_heures), donc l'âge de la panne ≈ echecs × cadence. Sous 7 j → on garde le dernier
    #         état confirmé (« à jour »), sans carte ni rouge. Au-delà → « en panne » (persistant).
    if (statut in ("injoignable", "illisible") and echecs >= 3
            and "CERTIFICATE_VERIFY_FAILED" not in message):
        cadence_h = int(veille.get("cadence_heures") or 24)
        panne_jours = echecs * cadence_h / 24.0
        if statut == "injoignable" and panne_jours < 7:
            return ("mint", "à jour")
        return ("rouge", "sonde en panne")

    # (4) JAMAIS VÉRIFIÉE — une source SURVEILLÉE (vraie sonde amont câblée et active) dont aucun
    #     contrôle n'a encore rien constaté (aucun statut). GRIS, jamais jaune : c'est un trou de
    #     vérification, pas une action attendue.
    #     DASHBOARD-FIX-1 (point 6) — MÊME moteur que /admin/sources (etats_sources) : le prédicat
    #     `est_surveillee` + « statut vide » est désormais partagé. Une source NON surveillée (aucune
    #     sonde amont câblée) n'« attend » aucun agent — elle est « à jour » par construction, comme
    #     les sources sans millésime (0). Fini le « 11 » du circuit ≠ « 4 » de /admin/sources : un
    #     seul moteur, un seul nombre.
    # (3bis) À VÉRIFIER (échéance de revue dépassée) — VERIF-FIX-1 (Q2). Une couche carte dont la
    #     donnée RÉELLE (millésime, pas la synchro) a dépassé sa fenêtre de revue : une nouvelle édition
    #     amont existe peut-être (DPF 2006, trait de côte 2018, HTA 2020, parc national 2021, bruit 2022…).
    #     Ambre (à regarder), PAS rouge : la donnée servie reste valable, c'est un rappel de vérification.
    #     Passe APRÈS « nouvelle version » (plus actionnable) et « sonde en panne » (signal technique).
    if r.get("echeance_depassee"):
        return ("ambre", "à vérifier")

    from .etats_sources import est_surveillee
    if est_surveillee(veille.get("methode"), veille.get("actif")) and statut in (None, ""):
        return ("gris", "jamais vérifiée")

    # (5) À JOUR — un contrôle a confirmé la source, OU la source n'est pas surveillée (rien à
    #     vérifier chez un producteur sans sonde amont). Un échec transitoire (<3) garde ce dernier
    #     état confirmé (la source ne « clignote » pas à la première nuit ratée).
    return ("mint", "à jour")


#: CIRCUIT-P4 (lot 1) — les libellés d'état, dans l'ordre d'affichage des pastilles (Sources).
#: VERIF-FIX-1 (Q2) — « à vérifier » (échéance de revue dépassée) s'ajoute aux cinq historiques.
ETATS_SOURCE: tuple[str, ...] = (
    "à jour", "nouvelle version", "à vérifier", "échue", "jamais vérifiée", "sonde en panne")
#: couleur canonique de chaque libellé (pour l'onglet Sources et ses pastilles).
COULEUR_ETAT: dict[str, str] = {
    "à jour": "mint", "nouvelle version": "ambre", "à vérifier": "ambre", "échue": "ambre",
    "jamais vérifiée": "gris", "sonde en panne": "rouge"}


def compter_etats(reservoirs: list[dict]) -> dict:
    """CIRCUIT-P4 (lot 1) — le compte par état, sur la liste passée (la VITRINE au bouton). Chaque
    réservoir a un `etat` déjà posé ([couleur, libellé]) ; on regroupe par libellé. Invariant :
    la somme des cinq = le nombre de réservoirs (chaque source tombe dans une seule case)."""
    from collections import Counter
    c = Counter((r.get("etat") or ["", ""])[1] for r in reservoirs)
    compte = {lib: c.get(lib, 0) for lib in ETATS_SOURCE}
    compte["total"] = len(reservoirs)
    return compte


# ── L'ÉTAT D'UN ROBINET (couleur, libellé) — ordre de la maquette (tapEtat) ──────────────────
def hors_moteur_de(robinet: dict, chiffres: dict) -> int:
    """Combien de chiffres de ce robinet court-circuitent le moteur (`sql_propre`/`front`).
    CIRCUIT-P2 (lot 2.1) : un `passe_plat` ne compte plus — c'est un état neutre, pas « hors moteur »."""
    n = 0
    for cid in robinet.get("chiffres") or []:
        if est_hors_moteur((chiffres.get(cid) or {}).get("calcul")):
            n += 1
    return n

def etat_robinet(robinet: dict, ctx: dict) -> tuple[str, str]:
    rid = robinet.get("id")
    if rid in ctx.get("fuite_robinets", ()):
        return ("rouge", "fuite mesurée")
    if rid in ctx.get("eau_ancienne_robinets", ()):
        return ("ambre", "eau ancienne")
    if rid in ctx.get("ecart_regle_robinets", ()):   # CIRCUIT-4 (accroche), 0 live
        return ("rouge", "écart à la règle")
    hm = hors_moteur_de(robinet, ctx.get("chiffres", {}))
    if hm:
        return ("ambre", f"{hm} hors moteur")
    if rid in ctx.get("choix_robinets", ()):         # CIRCUIT-4 (accroche), 0 live
        return ("gris", "choix à confirmer")
    if not (robinet.get("chiffres") or []):
        return ("gris", "aucun chiffre")
    return ("mint", "cohérent")


def ko_reservoir(couleur: str, _libelle: str = "") -> bool:
    """« à regarder » : tout sauf mint et gris (comme koTank de la maquette)."""
    return couleur not in ("mint", "gris")

def ko_robinet(couleur: str, libelle: str = "") -> bool:
    """comme koTap : tout sauf mint/gris, PLUS « choix à confirmer » (gris mais à trancher)."""
    return couleur not in ("mint", "gris") or libelle == "choix à confirmer"


# ── CIRCUIT-P2 (lot 2.2) — LES COMPTEURS, calculés UNE seule fois, côté serveur ──────────────
def partition_reservoirs(reservoirs: list[dict]) -> dict:
    """La partition CANONIQUE des réservoirs par état (un réservoir dans une seule case) :
      · à jour et vérifiés (mint)  · à regarder (ambre/rouge/mauve)  · vides ou manuels (gris)
    Invariant garanti et testé : a_jour + a_regarder + vides = réservoirs (règle 2.2).
    « À jour et vérifiés » (règle 2.3) = version producteur == version réservoir, contrôle plus
    récent que la cadence, filtre passé sans bloquant — soit exactement l'état mint d'etat_reservoir
    (un réservoir sous sentinelle mais jamais contrôlé sort ambre « à vérifier », pas mint)."""
    a_jour = a_regarder = vides = 0
    for r in reservoirs:
        couleur = (r.get("etat") or ["", ""])[0]
        if couleur == "mint":
            a_jour += 1
        elif couleur == "gris":
            vides += 1
        else:
            a_regarder += 1
    return {"reservoirs": len(reservoirs), "a_jour": a_jour,
            "a_regarder": a_regarder, "vides": vides}


def robinets_touches(fuites: list[dict], eau_ancienne: list[dict],
                     chiffres_par_robinet: dict) -> tuple[set, set]:
    """CIRCUIT-P3 (lot 2.1) — les ids de robinets REGISTRE touchés par une fuite / une eau ancienne.
    Les colonnes `robinet_a`/`robinet_b` de circuit_ecarts et `robinet` de circuit_eau_ancienne sont
    des LIBELLÉS d'affichage (« attrs.degre (DEAL brut) », « fiche parcelle / filtres »), pas des ids
    de robinet — les compter tels quels donnait au Résumé des robinets que le Circuit ne connaissait
    pas (« 2 fuites, 2 robinets » à gauche, « 0 à regarder » à droite). Le vrai lien passe par le
    `chiffre_id` : un robinet est touché s'il SERT un chiffre qui a une fuite / une eau ouverte.
    `chiffres_par_robinet` = {id_robinet: [chiffres servis]}."""
    fuite_chiffres = {f.get("chiffre_id") for f in fuites if f.get("chiffre_id")}
    eau_chiffres = {e.get("chiffre_id") for e in eau_ancienne
                    if e.get("statut") == "ouvert" and e.get("chiffre_id")}
    fuite_rob, eau_rob = set(), set()
    for rid, chiffres in chiffres_par_robinet.items():
        cs = set(chiffres or [])
        if cs & fuite_chiffres:
            fuite_rob.add(rid)
        if cs & eau_chiffres:
            eau_rob.add(rid)
    return fuite_rob, eau_rob


def compteurs(reservoirs: list[dict], robinets: list[dict]) -> dict:
    """Le SEUL point de vérité des nombres de la page (règle 2.2). Le Résumé, l'en-tête de colonne
    du Circuit, la ligne de fin et l'en-tête « Robinets » lisent CECI, jamais un calcul refait.
    Les clés fuites/eau/chiffres sont ajoutées par l'appelant (données hors état de base)."""
    part = partition_reservoirs(reservoirs)
    rob_ko = sum(1 for rb in robinets if ko_robinet(*(rb.get("etat") or ["mint", ""])))
    return {**part,
            "robinets": len(robinets), "robinets_a_regarder": rob_ko,
            "robinets_coherents": len(robinets) - rob_ko}
