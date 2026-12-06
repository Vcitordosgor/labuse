# F-10 — fonds de carte IGN servis en direct (défaut 154) — contrôle du 07/12/2026 ~00:30

Capacités WMTS Géoplateforme (`https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetCapabilities`, 3,1 Mo) :
les 8 couches relayées existent, titre IGN = libellé servi.

| couche servie | titre IGN | libellé LABUSE |
|---|---|---|
| GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2 | Plan IGN | Plan IGN v2 |
| ORTHOIMAGERY.ORTHOPHOTOS.ORTHO-EXPRESS.2025 | Ortho-express RVB 2025 | Actuelle · Ortho Express 2025 |
| ORTHOIMAGERY.ORTHOPHOTOS.1950-1965 | Photographies aériennes 1950-1965 | 1950-1965 |
| ORTHOIMAGERY.ORTHOPHOTOS2000-2005 … 2021-2023 | Photographies aériennes 2000-2005 … 2021-2023 | 2003 / 2008 / 2013 / 2017 / 2022 (année de la prise de vue unique au 974, CORRECTION-6.K) |

**Plus récent ?** `ORTHOIMAGERY.ORTHOPHOTOS.RVB-EXPRESS.2026` est publiée mais **ne couvre pas La Réunion** :
GetTile réel z15 et z17 à Saint-Denis, Saint-Paul, Saint-Pierre → **404** (6/6) ; `ORTHO-EXPRESS.2025` → **200**
image (6/6). « Ortho Express 2025 » est donc bien la plus récente au 974 ce jour.

Correction : ligne catalogue « Fonds de carte IGN en direct (Plan IGN v2, Ortho Express, orthos historiques) »
(seed, mode `en_direct`), liste `FONDS_IGN_COUCHES` ; verrou `test_fonds_de_carte_servis_sont_au_catalogue`
(toute couche relayée par `ortho_proxy._COUCHES` ou `basemaps.ts` doit y figurer).
