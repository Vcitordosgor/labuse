#!/usr/bin/env bash
# Charger une seule fois la livraison régionale de l'Étude dans la base choisie.
# raster2pgsql crée la table, les tuiles et l'index dans une transaction.
set -euo pipefail
fichier=${1:?Indiquer le GeoTIFF régional}
base=${2:?Indiquer la base de destination}
empreinte=$(shasum -a 256 < "$fichier")
[[ ${empreinte%% *} == 1dd8e8b9098ae028da891e3ce26c5f6813e5d3ff3fe14822be89cc6d7b90340a ]] || { echo "Livraison régionale non reconnue" >&2; exit 1; }
raster2pgsql -c -s 2975 -t 256x256 -I -Y "$fichier" public.etude_mnt_974_20230905 |
  psql -X -v ON_ERROR_STOP=1 --dbname="$base"
