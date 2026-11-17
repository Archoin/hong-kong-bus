# Bonham Strand vertical slice — review candidate

The project now uses Forward+ on Godot 4.6.1. One Bonham/Wing Lok block contains 11 Lands Department building meshes, without decimation. Other blocks retain their legacy geometry. The default is look A/day pending the owner's choice; changing materials does not rebuild geometry. The raw sheet was already local and was not downloaded again.

## Rebuild

Blender 5.2.2 LTS and Godot 4.6.1 are the guide's installed binaries. Create a Python virtualenv, install `tools/city/requirements.txt`, then run:

```sh
CITY_PYTHON=/path/to/venv/bin/python tools/city/build.sh
/Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/capture_city_compare.gd -- --city-output=/absolute/path/to/captures/city_v0
```

`build_atlas.py` uses macOS's STHeiti Medium font for raster lettering; no font file is redistributed. It creates both 2048px original atlases. `kit.blend` contains the reproducibly assembled block and authored detail meshes. `bonham.json` records selected source files, road cuts, nudges and matches. `height_grid.json` samples the unchanged Godot terrain function at 2m. `city_index.json` records measured mesh heights and footprint collision data. `district_blocks.tscn` instances the GLB and stores footprint-prism collision, rather than inline visual meshes.

The transitional `city_district.gd` adapter removes matched legacy facade/roof triangles, nearby old details and their convex collision prisms when loading the original scene. It then adds the new block. Terrain, roads, rails, routing, stop data and the original 41MB scene remain unchanged. This adapter should disappear once all blocks can replace the legacy building pass. It is not a general streaming system.

The inherited LandsD indexer incorrectly multiplied `projection.scale` a second time even though the stored metres-per-degree values already include 0.8. This is corrected in `landsd_index.py`, without changing roads, stops or the intended projection. `tests/test_city_projection.py` guards this regression. The corrected Western Market mesh (B335321647401063C0) overlaps 97.79% of its named OSM footprint; centroid offset is 2.39m, consistent with the gameplay-adjusted OSM boundary rather than an exact cadastral assertion. The originally selected draft block and its two nudges were discarded. The final 11-building block needs no nudges.

Open survey shells require road-boundary bisects rather than volume booleans. Height assertions prevent an export that loses roof height. Foundation skirts extend 3.5m below the sampled base.

## Review

`captures/city_v0/` contains the same-camera Compatibility and Forward+ legacy shots, plus A/B × day/night for Bonham, its reverse-facing view and the block overview. Other fixed views cover Western Market, Seafood Street, Man Mo, Hollywood uphill, the tram spine and district overview.

- **A:** flat three-band lighting with clean original tile/plaster atlas.
- **B:** the same geometry with brushed surface variation and smoother lighting bands.
- **Night:** deterministic lit-window variation and independent emissive signs. No glow, SSAO, SSIL, SDFGI, TAA or volumetric fog has been enabled without separate evidence.

Standalone review mode (does not load or save garage progress):

```sh
'builds/Hong Kong Bus.app/Contents/MacOS/Hong Kong Bus' -- --city-review --city-output=/absolute/path/to/captures/city_v0
# Same fixed shots of the legacy city for the Forward+ timing baseline:
'builds/Hong Kong Bus.app/Contents/MacOS/Hong Kong Bus' -- --city-review --city-legacy --city-output=/absolute/path/to/captures/city_v0/legacy_baseline
```

The guide's Bonham reference page returned **HTTP 429** in both the web tool and browser on 2026-11-16; the web-tool retry on 2026-11-17 remained inaccessible. No photo was downloaded, copied into the repo or used as a texture. A fresh photograph-to-capture assessment is therefore outstanding; see the linked reference set in `CITY_RESEARCH.md`.

This is a pipeline/art review candidate, not a claim that every Phase 0 aesthetic target is finished. Remaining polish includes more distinctive blade signs, stronger facade variation, per-prop visibility/lighting nodes, block occluders and further painterly art polish. The height/clearance checks and baseline measurements do not establish those art goals. Expansion to another block is held at the guide's owner-review gate.

Generate the labelled review boards after captures with `python tools/city/compose_review.py` (using the same virtualenv). Screenshots and frame-time JSON stay under the git-ignored `captures/city_v0/`; the durable validation summary is in `docs/VALIDATION.md`.
