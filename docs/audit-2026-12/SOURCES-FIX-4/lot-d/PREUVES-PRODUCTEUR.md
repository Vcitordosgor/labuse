# Lot D — communes à 0 : preuves chez le producteur (lues le 06/12/2026, lecture seule)

Familles en mode `ile` (le client lit « rien à signaler » là où il n'y a aucun objet) : chaque zéro est
confronté au producteur officiel. Familles `par_commune` / `secteurs` : le client lit déjà « non vérifié »
(lot-d/verdicts-client.txt), aucune preuve producteur requise.

| Famille | Communes à 0 | Verdict | Compte producteur | Source lue |
|---|---|---|---|---|
| cavite | Bras-Panon, Petite-Île, Le Port, La Possession, Saint-André, Saint-Louis, Saint-Pierre, Sainte-Marie, Sainte-Suzanne | ZÉRO PROUVÉ | 0 chacune ; somme des 24 communes = 151 = notre total île | georisques.gouv.fr/api/v1/cavites?code_insee=… (24 appels) |
| icpe | Entre-Deux | ZÉRO PROUVÉ | 0 (974 : 1 308) | georisques.gouv.fr/api/v1/installations_classees?code_insee=97403 |
| abf | L'Étang-Salé, La Plaine-des-Palmistes, Les Trois-Bassins | ZÉRO PROUVÉ (MH) | 0 MH sur 206 ; MH le plus proche à 590 m / 966 m / 6 km de la limite | Mérimée CSV data.gouv (màj 03/12/2026) |
| tri_zone | 14 communes listées | ZÉRO PROUVÉ | 0 ; 10 communes en TRI (SA, SS, SB, SD, SM, SJ, SP, SPi, LT) | georisques.gouv.fr/api/v1/gaspar/tri?code_insee=… |
| bruit_route | Cilaos | ZÉRO PROUVÉ | 0 voie ; 23 arrêtés des 14-15/12/2023, aucun pour Cilaos | DEAL Réunion, rapport de synthèse du classement 2023 + page des arrêtés |
| bruit_carte | Saint-Philippe, Sainte-Rose, Salazie, Cilaos | ZÉRO PROUVÉ (rendu WMS ~25 m/px) | 0 pixel sur les 4 couches | Lizmap DEAL « cartesbruitstrategiques », arrêté 2023-610 |
| bruit_carte | Entre-Deux | **TROU PROBABLE** | couche Lden type A jusqu'à ~350 m dans la commune (La Pointe, RD au Bras de la Plaine) | même source ; nos 6 objets (rd/rn/vc × lden/ln) n'y touchent pas |
| endiguement | 14 communes listées | ZÉRO PROUVÉ | 48 zones / 69 lignes, toutes dans nos 9 communes | Lizmap DEAL « 03digues » (même source que l'ingestion) |
| foret_publique | Le Port | ZÉRO PROUVÉ | 0 sur 65 (même avec 200 m de marge) | WFS Géoplateforme ONF.FORETS_PUBLIQUES et BDTOPO_V3:foret_publique |
| scot | Bras-Panon | ZÉRO PROUVÉ | CIREST sans SCoT (SCoT 2004 caduc, nouveau en élaboration) | délibération CIREST 2025_C_181 ; GPU grid scot_249740093 vide |
| mesures_compensatoires | Bras-Panon, Plaine-des-Palmistes, Le Port, Saint-Benoît, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Cilaos | ZÉRO PROUVÉ | 0 | WFS Géoplateforme MESURES_COMPENSATOIRES (4 couches) |
| mesures_compensatoires | Saint-Philippe | **ÉCART D'ATTRIBUTION** | 4 mesures (ids 1074-1077) attribuées « ST PHILIPPE » par le producteur, dessinées 11-51 m à l'intérieur de Saint-Joseph | idem ; en base : 4 objets, attrs « PHILIPPE », géométrie hors Saint-Philippe → aucune parcelle de Saint-Philippe concernée |
| peb | 20 communes | ZÉRO PROUVÉ | 2 PEB à La Réunion : FMEE Roland-Garros (01/02/1996), FMEP Saint-Pierre (29/03/2017) — les deux en base | WFS Géoplateforme dgac_peb_arrete_wfs |
| qpv / tva_primo | 11 / 8 communes | ZÉRO PROUVÉ | 57 QPV dans 13 communes (= notre base 57/13) ; la TVA primo suit les QPV | ANCT data.gouv, liste QPV 2024 (màj 21/07/2026) |
| sis | Entre-Deux | ZÉRO PROUVÉ | recensement officiel complet : 4 SIS à La Réunion | note de la source 115, couverture.py |
