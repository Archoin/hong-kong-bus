# Third-party assets and data

| Item | Source | Licence / terms | Date checked | Use in repo | Attribution |
|---|---|---|---|---|---|
| OpenStreetMap extract, `tools/map_source/sheung_wan.osm`, `assets/map_data/district.json` | https://www.openstreetmap.org | ODbL 1.0 | 2026-11-13 | Street/footprint source | README "Geographic attribution" |
| Copernicus DEM via Open-Meteo, `tools/map_source/elevation.json` | https://open-meteo.com/en/docs/elevation-api | See provider terms | 2026-11-13 | Terrain | README |
| Lands Department 3D Visualisation Map, non-textured models, sheets 11-SW-8A, 8B, 8C, 8D, 7B, 7D (raw ZIPs in Git LFS; extracted copies ignored) and derived `assets/map_data/landsd_11-SW-8A_index.json` | https://data.gov.hk/en-data/dataset/hk-landsd-openmap-3d-visualisation-map-non-textured-models | data.gov.hk Terms and Conditions of Use: free commercial/non-commercial use with attribution; indemnity clause; fair-usage policy. Owner reviewed and cleared use on 2026-11-16 | 2026-11-16 | 11 surveyed meshes in the Bonham block; unchanged topology except documented road-clearance bisects, horizontal projection and terrain placement; no decimation | "3D building data: © Lands Department, HKSAR Government, via DATA.GOV.HK" in README and the in-game menu |

City atlases and detail geometry are original procedural artwork from `tools/city/build_atlas.py` and `build_blocks.py`. Text is rasterized with the locally installed macOS STHeiti font; the font itself is not redistributed. No third-party textures, photographs or logos are included.
