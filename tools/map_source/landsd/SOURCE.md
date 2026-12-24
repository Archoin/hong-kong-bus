# Lands Department 3D Visualisation Map (non-textured models) — provenance

Data © Lands Department, HKSAR Government, via DATA.GOV.HK / CSDI Portal.
Terms: https://data.gov.hk/en/terms-and-conditions and the CSDI portal terms of use
(free commercial and non-commercial use; identify the Government and the website as the source; no
removal of attribution; the terms include an indemnity clause; fair-usage policy on API calls).

Dataset: https://data.gov.hk/en-data/dataset/hk-landsd-openmap-3d-visualisation-map-non-textured-models

## What was downloaded (2026-11-16)

| Item | Value |
|---|---|
| Sheet | `11-SW-8A` (1:1000 sheet covering the western half of the game map: game x ≈ −418…64, z ≈ −300…80; includes Western Market, Bonham Strand, Dried Seafood St) |
| URL pattern | `https://download.map.gov.hk/api/3d-zip/GLTF0/<SHEETNO>.zip?key=<public key from LandsD's own sheet index>` (FBX0 / MAX0 are the other formats; `GLTF` without `0` is the individualised/textured product) |
| Sheet index | LandsD's index (sheet polygons + these URLs) as mirrored in https://github.com/Dorian1729/3D-Visualisation-Map (third party; 3,456 sheets) |
| Size | 52,863,180 bytes (zip), 103 MB extracted; 2,326 files |
| SHA-256 | `da64c7abae5f8e6d5cca776d88a109f7da9e23876dc55663577a14007f10420a` |
| Revision | server `Last-Modified: Tue, 07 Jul 2026`; index REVISIONDATE 20260717 |
| Requests made | 1 HEAD + 1 GET (interrupted by client timeout at 22 MB) + 1 resumed GET using HTTP Range. Server speed was ~70 KB/s. No other requests to the data servers. |

The raw zip is **tracked in the repository with Git LFS** (`tools/map_source/landsd/raw/11-SW-8A_GLTF0.zip`; run
`git lfs pull` after cloning). The extracted copy (`tools/map_source/landsd/extracted/`) is git-ignored and is
re-created from the zip by `python3 -I tools/city/landsd_index.py 11-SW-8A`. Further sheets follow the same
pattern: download once, add the zip under `raw/`. To fetch a new sheet, use with a resumable client (`curl -C -`), a descriptive User-Agent and no
parallel requests. Do not re-download if the zip exists and its SHA-256 matches.

## Contents of the sheet

762 `BUILDING/<id>/<id>.gltf` (+`.bin`) — one glTF per building, 11 `INFRASTRUCTURE`, 1 `TERRAIN(TB)`.
Each building glTF has a root node whose matrix places it in **HK1980 Grid** metres:
translation = (Easting, ground height, −Northing); local mesh axes are x east, y north, z up (the node matrix
rotates z-up into glTF y-up). One material, vertex colours, 16-bit/8-bit indices, no textures.

`tools/city/landsd_index.py` converts those positions to the game projection and writes
`assets/map_data/landsd_11-SW-8A_index.json` (derived; safe to commit).

## Projection correction (2026-11-16)

The first indexer applied the 0.8 horizontal scale twice to building roots: `district.json` already stores scaled metres-per-degree. The corrected indexer uses those values directly, while local mesh horizontal coordinates still receive 0.8 exactly once. The raw ZIP is unchanged. Earlier approximate game-coordinate coverage and preview placement should not be treated as validated anchors. Western Market B335321647401063C0 now has root (−94.03, −134.13), and its projected surveyed footprint overlaps 97.79% of the named gameplay-adjusted OSM footprint.

## Additional sheets (2026-11-17)

Fetched with `tools/city/fetch_landsd.sh` (sequential, resumable `curl -C -`, descriptive User-Agent, 20 s pause between sheets; one GET per sheet, no retries needed). All zips pass `unzip -t`. Together with 11-SW-8A they cover the whole playable map plus a west margin (see `docs/CITY_GEOMETRY_GUIDE.md` section 2).

| Sheet | Bytes | Buildings | Index REVISIONDATE | SHA-256 |
|---|---|---|---|---|
| 11-SW-7B | 56,848,775 | 809 | 20260717 | `b71f4368ee0f4ff2eb61dfcff21a265cd37632d828656fcd99d71619af0f2196` |
| 11-SW-7D | 57,064,825 | 301 | 20260424 | `4bbd9805e3c174a5eadfa6eeef18932b0bee22feb5584070c270d7a3be0fdead` |
| 11-SW-8B | 40,595,331 | 168 | 20251222 | `5054d4d5ae3997a3155b6182fc90d26487e987353ca04905fe88e1f863eedc4e` |
| 11-SW-8C | 60,452,456 | 710 | 20260424 | `18b6bb372937f9c6097578f76db9cc03db0ae07b4b460cc776846dfbc9b33cbd` |
| 11-SW-8D | 62,820,813 | 776 | 20260828 | `790818dbabd98e1681aadf7e3a54eee8f8fb79ccb898192a36dd4840eb0eb949` |

Six sheets in total: 3,526 building glTFs (762 in 8A). Do not re-download; the zips are tracked with Git LFS.

## Kennedy Town → Wan Chai sheets (2026-12-08)

Owner approved expanding free roam to Kennedy Town → Wan Chai. Fetched with `tools/city/fetch_landsd.sh`
(retries capped at 5). Three source glTFs inside the Lands Department zips are zero-filled and unreadable;
`landsd_index.py` skips them with a message (7A `B317931643301063C0`, `B317931646001063C0`; 7C `B317931602601063C0`).
Each sheet's `TERRAIN(TB)` mesh and orthophoto are also used now (`tools/city/landsd_terrain.py`):
bare-earth heights on a 2 m grid (`terrain_heights.bin`) and 4096 px orthophotos in `assets/city/ortho/`.

| Sheet | Bytes | Buildings | SHA-256 |
|---|---|---|---|
| 11-SW-6D | 55,519,348 | 321 | `f84050539975abd9e55619713ba0e916425c762ba43cc5aed6eaefa51b1c445c` |
| 11-SW-7A | 40,286,881 | 292 | `39ae5c05cb5c1a64f46b88d5aeb0ed023773c26976cc62eb01369b956f7f4076` |
| 11-SW-7C | 64,712,109 | 188 | `af461bd84316e34af3241336cd15fa0e04a1180c727edbc8a1f3244f23163660` |
| 11-SW-9A | 25,099,816 | 15 | `70381e84589c337b32761a34cb1665d40ff3023002b3caf1dc8e90f92d7ff166` |
| 11-SW-9C | 46,583,229 | 70 | `7c119f0274c2273432399cebab701e8d0f7980377999f3ec4b5cca9c2050ec74` |
| 11-SW-9D | 40,964,810 | 57 | `40d989c9476358a9a178be4036e55893cd42f287ca6b3aafc773327a0c5a19b0` |
| 11-SW-13B | 56,690,289 | 342 | `ccfb5c33f76cdc8a46e3c16097e623c937122fad48b9e066b16c2b814370a465` |
| 11-SW-14A | 57,213,855 | 204 | `7d0e35d9e634b02c7eee6f8568b16a18c44b2c5411974d32f268d43bce58abff` |
| 11-SW-14B | 52,125,127 | 725 | `e20ce87818d3d76dcd9cc09fca34241823f0aea35b4d431dcca186fe45f95a0b` |

Fifteen sheets in total: 5,740 indexed buildings, 5,738 built into 513 blocks.

## Sheet north of the park (2026-12-24)

The owner approved this download to build the Sun Yat Sen Memorial Park Sports Centre. One GET, no retries. The server's
`Last-Modified` is 17 Nov 2026.

| Sheet | Bytes | Buildings | SHA-256 |
|---|---|---|---|
| 11-SW-2D | 18,748,358 | 2 | `7748c61a014971a739898919ae683f07a5bc31c492c0857b325d7312002a56c1` |

Used from it: building `B328281680801063C0` (`block_-9_-5`) and the ground north of z −479. Sixteen sheets in total.
