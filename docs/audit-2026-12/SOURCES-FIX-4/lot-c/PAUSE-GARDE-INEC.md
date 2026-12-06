# Lot C — trait de côte INEC 2026 : la garde de couverture refuse le chargement (décision Vic)

**État : rien d'écrit.** La base du Mac garde l'indicateur 2018 (1 007 objets) ; la transaction a été annulée
au commit par `couverture._au_commit` (CouvertureEnBaisse), sauvegarde comprise.

**Ce qui serait chargé** : INEC 2026 (GéoLittoral/Cerema, profils P0, régression WLS), 4 461 profils sur les
19 communes littorales = la prod (4 464, dont 3 doublons stricts). Classes : stable 2 221, indéterminé 1 430,
bande longue 808, bande courte 2. Essai annulé : lot-c/inec-essai.json.

**Pourquoi la garde refuse** (message complet : lot-c/garde-inec.txt) : elle compte la couverture par
(kind, sous-type) contre le contour communal **rétréci de 100 m** (`couverture._POLY`). Les profils INEC
sont des transects de ~34 m posés sur le rivage :
- 132 / 4 461 touchent le contour rétréci (3 134 touchent le contour réel) ;
- l'indicateur 2018 (grandes formes) : 800 / 1 007 touchent le contour rétréci.
La « perte » (ex. « stable perd Saint-Paul ») est donc un **artefact de mesure sur une couche côtière**,
pas une disparition de donnée : le kind entier reste sur les 19 mêmes communes.

**Décision demandée** :
- **A (proposé)** : autoriser ce chargement (`conn.info['couverture_baisse_autorisee'] = True` pour cette
  seule transaction, comme pour water/zone_activite) — le Mac rejoint la prod (INEC 2026) ;
- **B** : en plus, corriger la garde pour les couches côtières (compter contre le contour réel, ou exempter
  les kinds littoraux `trait_de_cote`, `cinquante_pas`, `dpm`) — sinon tout futur rechargement INEC bute ;
- **C** : laisser le Mac en 2018 (la prod sert déjà l'INEC 2026 : rien à pousser).
