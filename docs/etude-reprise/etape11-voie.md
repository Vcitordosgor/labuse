# ETUDE-REPRISE-4 — étape 11 : voie d'accès

## DH 232 (Saint-Denis Bellepierre) — cause mesurée

- L'allée qui dessert la parcelle est une parcelle cadastrée (DH 17, 3 879 m², 840 m de périmètre), traversée par
  tous les axes de voirie BD TOPO du secteur. Elle n'était pas reconnue comme « parcelle de voirie » parce qu'un
  bâtiment riverain la TOUCHE d'un bord : recouvrement mesuré 0,0 m².
- Faute de voie, la classification rendait tout le contour comme une seule limite (175,7 m), que l'Étude promouvait
  en « voie supposée » : recul de voie partout, AUCUNE limite séparative, donc aucun prospect séparatif (Ui.7) —
  lecture fausse, plus favorable que le règlement.

## Règles générales

1. **Parcelle de voirie** : un bâtiment ne la disqualifie que s'il est DANS la parcelle (recouvrement > 1 m²), pas
   s'il la touche. Option de la fonction partagée `classify_parcel_limits(bati_contact_tolere=True)`, servie à
   l'Étude seule ; défaut inchangé (Gabarit/Bilan identiques).
2. **Sans voie classée** : le contour est découpé en côtés (segments consécutifs alignés bordant le même voisin) ;
   l'accès est supposé sur UN côté — le plus proche d'un axe de voirie (≤ 40 m), à défaut le plus long ; les autres
   côtés gardent leurs reculs séparatifs.
3. **Le client est averti** (écran + PDF, phrase unique) : « Aucune limite n'a pu être classée « voie » — accès supposé
   sur … » et ce que cela ferme (implantations en limite non essayées, largeur de voie non mesurée, prospect sur voie
   non vérifiable, accès et rampe sur le côté supposé, verdict au mieux « à compléter »).
4. **Implantation d'une limite à l'autre** : la paire de limites face à face la plus écartée est aussi essayée
   (chaque limite ≥ profondeur du bâtiment) ; la barre « d'une limite à l'autre » doit TOUCHER les deux limites, et non
   plus couvrir la boîte englobante de la zone.

## Effet

DH 232 : 32 → 25 logements (R+4). Le 32 reposait sur la lecture fausse (prospect séparatif jamais appliqué). Avec la
voie classée, la barre ouest-est de l'architecte (posée sur les limites ouest et est) est essayée, mais son bout est
longe le segment de 19,9 m (DH 245) dans le prolongement de la limite DH 215 : avec « un voisin, une limite »
(MOTEUR-VERITE-FIX-4), le prospect h/2 dû à DH 215 ne laisse que 10 m de bande pour 13 m de profondeur. L'architecte
lit le côté est comme UNE limite : question de lecture, à trancher.
