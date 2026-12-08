# Backdrop sources — provenance

Fetched 2026-12-08 with `tools/backdrop/fetch_backdrop.py` (owner approved the low-detail Kowloon / harbour / Peak backdrop).

- `buildings_0.osm` Kowloon waterfront to Mong Kok (22.2930–22.3260 N, 114.1450–114.1950 E),
  `buildings_1.osm` Causeway Bay / North Point (22.2700–22.2950 N, 114.1800–114.2050 E),
  `buildings_2.osm` Mid-Levels to the Peak (22.2550–22.2780 N, 114.1150–114.1800 E):
  `way["building"]` with nodes from overpass-api.de. © OpenStreetMap contributors, ODbL 1.0.
- `dem.json`: Copernicus DEM GLO-90 via https://api.open-meteo.com/v1/elevation, 0.002° grid over
  22.235–22.345 N, 114.095–114.235 E. Heights are above mean sea level; the builder adds 1.2 m for Principal Datum.

Open-Meteo rate-limits by location count and two Overpass mirrors returned database errors, so the fetcher
caches DEM chunks and splits the building query.
