# Chargeurs qui réécrivent encore tout le catalogue `data_sources` (seed_sources.seed)

Constat du 14/12/2026 : à 01:00, le cron `injection-nuit` a relancé l'ingestion « Zones exclues EnR
sauf toiture » (`labuse enr-exclue-toiture-build`). Cette commande appelle `seed_sources.seed`, qui
réécrit **toutes** les lignes du catalogue d'après le code servi à ce moment-là :
- le Radar a été remis en `depot_manuel`/3 au lieu de `auto_quotidien`/1 ;
- la ligne EPF a été créée avant que la table existe ;
- l'`updated_at` de 12 autres lignes a été réécrit à l'identique.

Détail : `~/Desktop/deploiement-1213b/catalogue-nuit/COMPARAISON.md`.

Ce document **propose** seulement. Aucun des 17 n'est modifié ici.

## Les 17 appels dans `src/labuse/cli.py` (état 4ba7acb82)

| ligne | commande | lancée automatiquement en prod ? |
|---|---|---|
| 212 | `seed-sources` | non (commande dédiée au catalogue : c'est son rôle) |
| 428 | `znieff-build` | oui, bouton « Injecter » / injection de nuit (`config/sources_ingestion.yaml`) |
| 448 | `pylones-build` | non |
| 465 | `postes-transformation-build` | non |
| 498 | `mesures-compensatoires-build` | non |
| 514 | `scot-build` | non |
| 531 | `enr-exclue-toiture-build` | **oui, injection de nuit 01:00** (cause du 14/12) |
| 546 | `bd-nyme-build` | non |
| 562 | `bpe-build` | oui, bouton / injection de nuit |
| 575 | `ingest-trafic-rn` | oui, bouton / injection de nuit |
| 596 | `ingest-sirene-etab` | **oui, job planifié** (`jobs_impl.py:1757`) + bouton |
| 614 | `ingest-mobpro` | non |
| 643 | `backfill-sources` | non (rattrapage manuel) |
| 710 | `seed-demo` | non (base de démo) |
| 750 | `ingest-real` | non (ingestion initiale d'une commune) |
| 817 | `ingest-island` | non (ingestion initiale de l'île) |
| 3023 | `rebuild-demo` | non (base de démo) |

Hors `cli.py` : `src/labuse/controle_plu.py:722`, qui est appelé par la ré-ingestion PLU d'une commune,
et `src/labuse/ingestion/demo_saint_paul.py:101` (démo).

## Proposition

1. **Une seule commande réécrit le catalogue entier : `labuse seed-sources`.** Elle reste un geste
   explicite, lancé à la main et jamais par un cron. Les commandes de démo (`seed-demo`,
   `rebuild-demo`, `demo_saint_paul`) gardent leur seed : elles visent une base de démo, jamais la prod.
2. **Chaque chargeur ne déclare que sa propre ligne.** Il s'agit de généraliser ce que fait déjà
   `epf_reunion.declarer_source` dans une fonction unique, `seed_sources.declarer(session, *noms)` :
   - insérer la ligne du catalogue du code si elle est absente ;
   - poser son mode et sa cadence (`MODE_ET_CADENCE`) ;
   - ne toucher à aucune autre ligne.
   Les 12 chargeurs « de source » (`znieff`, `pylones`, `postes-transformation`,
   `mesures-compensatoires`, `scot`, `enr-exclue-toiture`, `bd-nyme`, `bpe`, `trafic-rn`,
   `sirene-etab`, `mobpro`, `controle_plu`) remplacent `seed_sources.seed(s)` par
   `seed_sources.declarer(s, NOM_SOURCE)` (ou les deux à trois noms qu'ils alimentent).
3. **Les ingestions initiales (`ingest-real`, `ingest-island`, `backfill-sources`)** gardent le seed,
   mais derrière une option explicite `--catalogue`, désactivée par défaut. Une base neuve se prépare
   avec `labuse seed-sources` d'abord.
4. **Un verrou de test** lit `cli.py` et échoue si une commande hors de la liste blanche
   (`seed-sources`, `seed-demo`, `rebuild-demo`, et `ingest-*` derrière `--catalogue`) appelle
   `seed_sources.seed(`. C'est le même principe que le test qui interdit déjà le seed dans le chargeur EPF.
5. **Effet attendu :** l'injection de nuit ne réécrit plus que la ligne de la source qu'elle charge.
   Une valeur posée par un chargeur (comme le Radar par `pige/api.py`) ou par une décision n'est plus
   écrasée la nuit par un état du code qui n'est pas encore déployé.

Ordre conseillé : le point 2 sur les cinq commandes lancées automatiquement d'abord (`enr-exclue-toiture`,
`znieff`, `bpe`, `trafic-rn`, `sirene-etab`), puis le reste, puis le verrou (point 4).
