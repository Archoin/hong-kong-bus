#!/usr/bin/env python3
"""Build the stage 1 ground tiles (docs/CITY_GROUND_STAGE1.md) in parallel.

For each tile, build_csdi_roads.build_tile writes assets/city/ground/<tile>.glb and <tile>_meta.json and
tools/cache/ground_facts/<tile>.npz. A tile whose stored inputs_sha256 (in its meta and its facts file)
matches the current inputs is skipped unless --force is given.

Usage:
  .venv-city/bin/python tools/city/build_ground.py --tiles all --jobs 4
  .venv-city/bin/python tools/city/build_ground.py --tiles block_-1_1 block_0_1 --force
"all" is every tile in tools/source/city/ground_tiles.json. Exits 1 if any tile failed to build; the
failures (no survey, raster over 400 m, ...) are listed at the end and are for the reviewer.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_csdi_roads as B  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TILES_JSON = ROOT / "tools/source/city/ground_tiles.json"


def all_tiles() -> list[str]:
    if not TILES_JSON.exists():
        raise SystemExit(f"{TILES_JSON.relative_to(ROOT)} does not exist; run tools/city/ground_tiles.py")
    return [t["name"] for t in json.loads(TILES_JSON.read_text())["tiles"]]


def up_to_date(tile: str, digest: str) -> bool:
    meta_p = B.GROUND_DIR / f"{tile}_meta.json"
    glb_p = B.GROUND_DIR / f"{tile}.glb"
    facts_p = B.FACTS_DIR / f"{tile}.npz"
    if not (meta_p.exists() and glb_p.exists() and facts_p.exists()):
        return False
    try:
        if json.loads(meta_p.read_text()).get("inputs_sha256") != digest:
            return False
        with np.load(facts_p) as f:
            return str(f["inputs_sha256"]) == digest
    except Exception:
        return False


def _fresh(tile: str) -> bool:
    return up_to_date(tile, B.inputs_hash(tile))


def _job(tile: str):
    t0 = time.time()
    try:
        meta = B.build_tile(tile)
        return tile, "built", time.time() - t0, {k: meta[k] for k in ("total_triangles", "glb_bytes")}, None
    except BaseException as e:  # SystemExit from the survey code too
        return tile, "failed", time.time() - t0, None, "".join(traceback.format_exception_only(type(e), e)).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tiles", nargs="+", default=["all"], help="'all' or tile names")
    ap.add_argument("--jobs", type=int, default=2, help="parallel processes (each needs about 1 GB)")
    ap.add_argument("--force", action="store_true", help="rebuild tiles whose inputs are unchanged")
    args = ap.parse_args()
    tiles = all_tiles() if args.tiles == ["all"] else args.tiles

    todo, skipped = [], []
    if args.force:
        todo = list(tiles)
    else:                                                   # about 1.4 s a tile, so shared between the processes
        with ProcessPoolExecutor(max(1, args.jobs)) as ex:
            for t, fresh in zip(tiles, ex.map(_fresh, tiles, chunksize=4)):
                (skipped if fresh else todo).append(t)
    print(f"{len(tiles)} tiles: {len(skipped)} up to date, {len(todo)} to build", flush=True)
    results = []
    t_all = time.time()
    if args.jobs > 1 and len(todo) > 1:
        with ProcessPoolExecutor(args.jobs) as ex:
            for r in ex.map(_job, todo):
                results.append(r)
                print(f"  {r[0]}: {r[1]} in {r[2]:.1f} s", flush=True)
    else:
        for t in todo:
            r = _job(t)
            results.append(r)
            print(f"  {r[0]}: {r[1]} in {r[2]:.1f} s", flush=True)
    failed = [r for r in results if r[1] == "failed"]
    built = [r for r in results if r[1] == "built"]
    if built:
        secs = [r[2] for r in built]
        tris = [r[3]["total_triangles"] for r in built]
        size = [r[3]["glb_bytes"] for r in built]
        print(f"built {len(built)} tiles in {time.time() - t_all:.0f} s (per tile mean {np.mean(secs):.1f} s, max {max(secs):.1f} s); "
              f"triangles mean {np.mean(tris):.0f} max {max(tris)}; GLB mean {np.mean(size) / 1e6:.2f} MB max {max(size) / 1e6:.2f} MB; "
              f"over budget (80,000 tris or 3 MB): {sum(1 for a, b in zip(tris, size) if a > 80_000 or b > 3_000_000)}")
    if failed:
        print(f"{len(failed)} tiles FAILED:")
        for r in failed:
            print(f"  {r[0]}: {r[4]}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
