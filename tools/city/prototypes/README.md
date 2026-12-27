# City Building Prototypes

Standalone experimental scripts kept separate from the live [`build_shells.py`](../build_shells.py) city pipeline.

## `build_v4_lod_pilot.py`

Non-destructive **v4 stacked-tier modular & 3-tier LOD** prototype tested on all 20 buildings of `block_-7_-3`.

- Supports arbitrary vertical tier stacking (`tiers` with `z` fractions, `inset_m` setbacks + watertight terrace caps, and cardinal `side_overrides`).
- Implements 16 distinct Hong Kong middle-floor window/facade assemblies (+ `recessed_utility_stack` fallback) and preserves raw LandsD crowns/spires above `keep_crown_m`.
- Emits synchronized `LOD0` (`117,873` tris), `LOD1` (`11,385` tris, −90.3%), and `LOD2` (`2,937` tris, −97.5%) GLBs plus `v4_metrics.json`.

### Usage

```sh
.venv-city/bin/python tools/city/prototypes/build_v4_lod_pilot.py --out-dir /tmp/v4_pilot --all-lods
```

See [`docs/BLOCK_-7_-3_V4_LOD_PILOT.md`](../../../docs/BLOCK_-7_-3_V4_LOD_PILOT.md) for full metrics, reference evidence log, and the integration blueprint.
