# Transport Department public transport stops — provenance

Data © Transport Department, HKSAR Government, via DATA.GOV.HK.
Terms: https://data.gov.hk/en/terms-and-conditions (free commercial and non-commercial use;
identify the Government and the website as the source; indemnity clause).

Dataset: https://data.gov.hk/en-data/dataset/hk-td-tis_23-routes-fares-geojson

## What was downloaded (2026-12-03)

| File | URL | Bytes | SHA-256 | Last-Modified |
|---|---|---:|---|---|
| `JSON_BUS.json` | https://static.data.gov.hk/td/routes-fares-geojson/JSON_BUS.json | 78,573,758 | `a7a91c8b78bd6044bf9673436baadd709733221091777730e1f04588e74c6f2c` | — |
| `JSON_GMB.json` | https://static.data.gov.hk/td/routes-fares-geojson/JSON_GMB.json | 20,509,092 | `477df618c740e36f9478af06347470cf79d7e35fbe002db37320c74381125d70` | 2026-11-18 |

Each feature is one stop of one route direction (WGS84 point, stop ID, bilingual stop name, route).
The raw files are not committed. `stops_in_bounds.json` keeps one record per stop ID whose point
falls inside the game bounds (−700…700 × −412…412 m, origin 114.1515 E 22.2858 N, 1:1), merging the
routes that serve it: 71 franchised-bus stops and 30 green-minibus stops. Names have the
`ROUTE-STYLE/<br>` prefix removed.

`tools/import_map.py` picks the 12 game stops from this file by stop ID; see the `sites` table there.
Red minibuses have no fixed stops, so the game uses real franchised-bus and green-minibus stop points
as boarding bays. Stop points are kerb-side positions; the importer snaps them to the fitted game
carriageway on the named road and keeps the side of the road the real stop is on.

## Refresh for the expanded map (2026-12-08)

Re-downloaded both files (`JSON_BUS.json` SHA-256 prefix `6ed40fb0`, `JSON_GMB.json` prefix `2a620f6d`) and
re-filtered with `filter_stops.py` to the Kennedy Town → Wan Chai bounds (−2906…2344 × −475…1325 m):
459 stops (244 franchised bus, 215 green minibus). All 12 race stop IDs are still present. The importer
picks 40 free-roam stops from these (at least 320 m apart, ranked by routes served).
