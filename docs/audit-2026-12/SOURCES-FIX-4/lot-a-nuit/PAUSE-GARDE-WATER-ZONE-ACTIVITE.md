# Arrêt : water et zone_activite — 6 pertes de couverture, aucune n'est une fausse attribution (06/12, 17:40)

La garde de couverture (`couverture._communes_kind_raw`) compte GÉOMÉTRIQUEMENT, pas avec la colonne
`commune` : une commune est « couverte » par un (kind, sous-type) si un objet coupe son contour réduit de
100 m. Le recalcul de la commune ne peut donc pas la déclencher. Les 6 pertes viennent de l'édition IGN du
15/09/2026 elle-même. Vérifié objet par objet dans la sauvegarde
`spatial_layers_bak_sourcesfix4_bdtopo__20261206_160940`, puis interrogé dans le WFS Géoplateforme :

| couche / sous-type | commune perdue | objet(s) qui la couvraient | dans l'édition 15/09 |
|---|---|---|---|
| water / Réservoir-bassin | Les Avirons | 2 réservoirs (55.3444 −21.2129 ; 55.3537 −21.2204), chacun 3 fois | toujours là, mais **reclassés « Retenue »** (modif. IGN 24/06/2026) ; les 5 autres réservoirs des Avirons sont à moins de 100 m de la limite, donc ignorés par la garde |
| zone_activite / Caserne | Saint-Benoît | Caserne Beaulieu, 8 rue André Duchemann | **absente** à cet endroit (seulement école, collège, SEGPA) |
| zone_activite / Hôpital | La Possession | EPSMR (La Possession), 63 rue Leconte de Lisle | **absent** (seulement « Poste de la Possession ») |
| zone_activite / Établissement hospitalier | Le Tampon | 9 rue Paul Hermann | **absent** (Maison familiale rurale, CFP du Tampon) |
| zone_activite / Parc de loisirs | La Plaine-des-Palmistes | parc sans nom | **absent** (« Aire d'accueil de Petite Plaine », aire de détente) |
| zone_activite / Abri de montagne | Sainte-Rose | abri sans nom | **absent** (0 objet) |

Chargement rejoué dans une transaction annulée : les objets présents dans le service sont bien chargés,
avec la bonne commune (5 réservoirs aux Avirons). Ce n'est donc pas un défaut d'ingestion.

État actuel : water et zone_activite gardent leur ancien contenu (doublons et communes fausses, édition
mélangée 28/06 + 05/12). Les 11 autres couches BD TOPO sont à l'édition du 15/09.
