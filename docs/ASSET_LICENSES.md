# Third-party assets and data

| Item | Source | Licence / terms | Date checked | Use in repo | Attribution |
|---|---|---|---|---|---|
| OpenStreetMap extract, `tools/map_source/sheung_wan.osm`, `assets/map_data/district.json` | https://www.openstreetmap.org | ODbL 1.0 | 2026-11-13 | Street/footprint source | README "Geographic attribution" |
| Copernicus DEM via Open-Meteo, `tools/map_source/elevation.json` | https://open-meteo.com/en/docs/elevation-api | See provider terms | 2026-11-13 | Terrain | README |
| Lands Department 3D Visualisation Map, non-textured models, sheets 11-SW-8A, 8B, 8C, 8D, 7B, 7D (raw ZIPs in Git LFS; extracted copies ignored) and derived `assets/map_data/landsd_11-SW-8A_index.json` | https://data.gov.hk/en-data/dataset/hk-landsd-openmap-3d-visualisation-map-non-textured-models | data.gov.hk Terms and Conditions of Use: free commercial/non-commercial use with attribution; indemnity clause; fair-usage policy. Owner reviewed and cleared use on 2026-11-16 | 2026-11-16 | 11 surveyed meshes in the Bonham block; unchanged topology except documented road-clearance bisects, horizontal projection and terrain placement; no decimation | "3D building data: © Lands Department, HKSAR Government, via DATA.GOV.HK" in README and the in-game menu |
| Transport Department routes and fares of public transport (GeoJSON), trimmed to in-bounds stops in `tools/map_source/td_stops/stops_in_bounds.json` | https://data.gov.hk/en-data/dataset/hk-td-tis_23-routes-fares-geojson | data.gov.hk Terms and Conditions of Use: free commercial/non-commercial use with attribution; indemnity clause | 2026-12-03 | Positions, names and route lists of the 12 game stops | "Bus stop data: © Transport Department, HKSAR Government, via DATA.GOV.HK" in README |

City atlases and detail geometry are original procedural artwork from `tools/city/build_atlas.py` and `build_blocks.py`. Text is rasterized with the locally installed macOS STHeiti font; the font itself is not redistributed. No third-party textures, photographs or logos are included.

## Free roam / physically based look (2026-12-08)

- `assets/city/ortho/*.jpg`: Lands Department orthophotos shipped inside the 3D Visualisation Map sheets, downscaled to 4096 px. © Lands Department, HKSAR Government, via DATA.GOV.HK (same terms as the building data).
- Terrain heights (`assets/map_data/terrain_heights.bin`) come from the same sheets' `TERRAIN(TB)` meshes.
- `assets/city/backdrop/backdrop.glb` (built by `tools/backdrop/build_backdrop.py`): building footprints and heights © OpenStreetMap contributors (ODbL 1.0), fetched from overpass-api.de 2026-12-08; hills from Copernicus DEM GLO-90 (© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA) via the Open-Meteo elevation API. Inside the surveyed sheets the backdrop terrain is snapped below the Lands Department survey so the two never cross.
- `assets/city/materials/ground_{albedo,normal,roughness}.jpg`: eight scanned material sets from Poly Haven (https://polyhaven.com), CC0 1.0 public domain, downloaded 2026-12-08 at 1K and stacked into 8-layer texture arrays in this order: `asphalt_04`, `rectangular_paving`, `japanese_stone_wall`, `concrete_wall_008`, `grey_plaster_03`, `leafy_grass`, `mossy_rock`, `concrete_floor_02`. No attribution required; credited here as courtesy.
