# SOURCES-FIX-4 — décisions de Vic du 07/12/2026 au soir (Mac uniquement, rien en prod)

Préalable de la PAUSE rempli (Vic : dump prod du 07/12 20:41, 6,99 Go, vérifié ; sauvegarde quotidienne réparée).
La PAUSE part le 08/12 sur son go, après relecture de la branche. Chaque écriture Mac : deux contrôles `ps`
à une minute d'écart sans aucun hook (ceux d'autres sessions compris), sauvegarde avant remplacement.

## 4. DPE (réponse immédiate)
1 126 DPE en base au 974 (917 existants, 179 neufs, 30 tertiaires), le plus récent le 17/11/2026.
Par année (date d'établissement) : 2021 63 · 2022 165 · 2023 138 · 2024 260 · 2025 471 · 2026 29.
2025 est gonflé par UNE copropriété de Saint-Joseph (261 DPE le 27/08/2025). ADEME en direct le 07/12 :
1 125 (filtre géocodage BAN 974) ; le +1 en base = un DPE au CP brut 97490 géocodé BAN 51573, corroboré par
une adresse locale (union voulue du chargeur). Cadence inchangée.

## 1. DPF appliqué, 50 pas en alerte
- Base Mac : 281 objets `dpf` rattachés par `labuse_commune_geo` (23 communes) — sauvegarde
  `spatial_layers_bak_sourcesfix4_dpf__20261207_195550`. 77 objets sont à cheval sur deux communes (la ravine
  est la limite) : les lecteurs de la fiche (`faisabilite/db.py`, 5 requêtes) et de l'assemblage lisent donc le
  DPF par la géométrie, sans filtre commune (sinon la rive opposée perdait le marchepied). L'ingesteur DEAL
  rattache désormais la commune à chaque chargement (`deal_carmen.rattacher_dpf`).
- 50 pas : retirés de TOUTE soustraction (fiche 5 requêtes + assemblage 1). Alerte servie avec le texte imposé
  « Dans la zone des 50 pas géométriques — statut foncier à vérifier auprès de l'État » (`etage1.TEXTE_50PAS`,
  posé au point de service `served_cascade_lines` sur les 16 153 verdicts du run servi, sans relancer de
  classement). Libellés qui disaient « 50 pas soustraits » corrigés.
- Mesure : 20 témoins 0 / 46 707 valeurs changées (`temoins-diff-dpf.txt`). Mesure complète (lecture seule,
  15 007 fiches + 1 500 assemblages, 0 erreur) : assemblage = exactement les 11 de la variante DPF de la nuit ;
  fiche = les 30 DPF + **58 parcelles hors DPF**. Les 58 ont la MÊME valeur avec le code d'avant (HEAD) sur la
  base du jour (`hors_dpf_58_codeavant.json`) → effet DONNÉE, pas code. Toutes calculées après 22:08 (positions
  ≥ 12 861), toutes à moins de 200 m du trait de côte : c'est le chargement INEC 2026 (point 2), qui remplace
  l'indicateur 2018 lu par le recul littoral. La prod sert déjà l'INEC 2026 : le Mac la rejoint.
  Effet propre du code = 30 fiches / 11 assemblages, identique à la mesure de la nuit.
- Cohérence après DPF : 89 passés, 1 erreur au TEARDOWN de `test_nombre_aleas_source_unique`
  (IdleInTransactionSessionTimeout : la connexion de la fixture reste inactive > 10 min pendant un test de 20 min
  sur machine chargée — le test lui-même passe, rejoué seul : passe, même erreur de teardown).

## 2. INEC 2026 (A + B)
B : `couverture.KINDS_LITTORAUX` (trait_de_cote, cinquante_pas, dpm) comptés contre le contour RÉEL et au niveau
du kind. Essai : garde « aucune perte » sans l'autorisation A. Appliqué 22:08 : 1 007 → 4 461 profils, 19 → 19
communes, 0 reste 2018 (`inec.json`).

## 3. Carte de bruit — Entre-Deux
CBS 2022 (data.gouv Cerema) : type C 542 + 526 (aligné sur la prod, remplace les 6 objets Carmen 2017) + type A
Lden 2 963 (5 classes 55→75 dB, sous-type `route_lden_type_a`). Communes 19 → 20 (Entre-Deux gagnée), aucune
perdue (`bruit.json`). Le type A n'alerte pas « dépassement » (seul le type C) : il informe de la classe
d'exposition.

## 5. sync-gpu
Détection seule + alerte à Vic = déjà le code : `plu-veille-nuit` détecte (idurba) et signale (ops_alertes,
John) ; aucun job n'appelle `appliquer_plu`. Libellés menteurs corrigés (`jobs.py`), verrou ajouté.

## 6. Saint-André (a + b + c)
103 lignes prod copiées en READ ONLY → fichier figé `ingestion/donnees/saint_andre_pieces_plu.jsonl.gz` ;
chargeur `ingestion/saint_andre_pieces.py` (CLI `ingest-saint-andre-pieces`) ; ligne catalogue « Ville de
Saint-André — pièces graphiques du PLU (numérisation LABUSE) » (id 164 sur le Mac). Mac : 15 linéaires + 86 + 2
repères sous la source 164. Correction du `data_source_id` prod : PAUSE E5.

## 7. RPG 2025
La campagne 2025 est publiée sous `LANDUSE.AGRICULTURE2025:parcelles_graphiques` (plus `RPG.2025`) ;
`RPG.LATEST` pointait déjà dessus : le Mac (et la prod) servaient DÉJÀ 2025, seul le libellé « 2024 » était
faux. Chargeur épinglé (`layers_ingest.RPG_TYPENAME`), plafond par commune bruyant. Rechargé 22:18 :
22 893 → 22 893, 24 → 24 communes, 0 perdue (`rpg.json`).

## Témoins après tous les chargements
78 valeurs changent sur 46 707 — TOUTES des libellés de millésime (RPG 2025, INEC 2026) ; aucun chiffre.
