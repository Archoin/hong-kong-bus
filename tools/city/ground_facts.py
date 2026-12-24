"""Read the stage 1 ground facts: height, surface class and kerb distance at any world point.

Contract (docs/CITY_GROUND_STAGE1.md): one file per 100 m tile,
tools/cache/ground_facts/<tile>.npz, with nodes at x0 + res*i, z0 + res*j covering
the tile square edges inclusive, and arrays
  height    float32  top walkable surface, metres above Principal Datum
  cls       uint8    0 ground, 1 carriageway, 2 footway, 6 lane or ramp,
                     7 stair flight, 8 site feature, 255 no survey
  kerb_dist float32  signed distance (m) to the nearest level-0 carriageway edge,
                     negative inside the carriageway
plus scalars x0, z0, res and the string inputs_sha256.

Only numpy is used, so Blender's Python can import this module.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "tools/cache/ground_facts"
TILE = 100.0
CLS = {"ground": 0, "carriageway": 1, "footway": 2, "lane": 6, "stair": 7, "site": 8, "none": 255}


def tile_name(i: int, j: int) -> str:
    return f"block_{i}_{j}"


def tile_of(x: float, z: float) -> tuple[int, int]:
    return math.floor(x / TILE), math.floor(z / TILE)


def tile_rect(name: str) -> tuple[float, float, float, float]:
    _, i, j = name.split("_")
    i, j = int(i), int(j)
    return i * TILE, j * TILE, (i + 1) * TILE, (j + 1) * TILE


class GroundFacts:
    """Lazy reader over the cached tiles. Points outside every cached tile give NaN / 255."""

    def __init__(self, cache_dir: Path = CACHE):
        self.cache_dir = Path(cache_dir)
        self._tiles: dict[tuple[int, int], dict | None] = {}
        self._smooth: dict[tuple[int, int, str], np.ndarray] = {}      # the interpolated layers as float64, converted once per tile

    def tile(self, i: int, j: int) -> dict | None:
        key = (i, j)
        if key not in self._tiles:
            p = self.cache_dir / f"{tile_name(i, j)}.npz"
            if p.exists():
                with np.load(p) as f:
                    self._tiles[key] = {k: f[k] for k in f.files}
            else:
                self._tiles[key] = None
        return self._tiles[key]

    def _lookup(self, x, z, key: str, nearest: bool):
        x = np.atleast_1d(np.asarray(x, dtype=np.float64))
        z = np.atleast_1d(np.asarray(z, dtype=np.float64))
        if x.size == 1 and z.size == 1 and math.isfinite(x.item()) and math.isfinite(z.item()):
            return self._one(x.item(), z.item(), key, nearest).reshape(x.shape)
        out = np.full(x.shape, 255 if key == "cls" else np.nan,
                      dtype=np.uint8 if key == "cls" else np.float64)
        ti = np.floor(x / TILE).astype(np.int64)
        tj = np.floor(z / TILE).astype(np.int64)
        for i, j in set(zip(ti.tolist(), tj.tolist())):
            t = self.tile(i, j)
            if t is None:
                continue
            sel = (ti == i) & (tj == j)
            res = float(t["res"])
            grid = t[key]
            u = (x[sel] - float(t["x0"])) / res
            v = (z[sel] - float(t["z0"])) / res
            if nearest:
                ii = np.clip(np.rint(u).astype(np.int64), 0, grid.shape[1] - 1)
                jj = np.clip(np.rint(v).astype(np.int64), 0, grid.shape[0] - 1)
                out[sel] = grid[jj, ii]
            else:
                u = np.clip(u, 0, grid.shape[1] - 1.000001)
                v = np.clip(v, 0, grid.shape[0] - 1.000001)
                i0, j0 = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
                fu, fv = u - i0, v - j0
                g = self._smooth.get((i, j, key))
                if g is None:
                    g = self._smooth[i, j, key] = grid.astype(np.float64)
                out[sel] = (g[j0, i0] * (1 - fu) * (1 - fv) + g[j0, i0 + 1] * fu * (1 - fv)
                            + g[j0 + 1, i0] * (1 - fu) * fv + g[j0 + 1, i0 + 1] * fu * fv)
        return out

    def _one(self, x, z, key, nearest):
        """_lookup for a single point: the same sums without the array overhead, for the many callers that ask point by point."""
        i, j = math.floor(x / TILE), math.floor(z / TILE)
        t = self.tile(i, j)
        if t is None:
            return np.full(1, 255 if key == "cls" else np.nan, dtype=np.uint8 if key == "cls" else np.float64)
        res, grid = float(t["res"]), t[key]
        u, v = (x - float(t["x0"])) / res, (z - float(t["z0"])) / res
        if nearest:
            return np.array([grid[min(max(round(v), 0), grid.shape[0] - 1), min(max(round(u), 0), grid.shape[1] - 1)]], dtype=np.uint8 if key == "cls" else np.float64)
        u, v = min(max(u, 0.0), grid.shape[1] - 1.000001), min(max(v, 0.0), grid.shape[0] - 1.000001)
        i0, j0 = math.floor(u), math.floor(v)
        fu, fv = u - i0, v - j0
        (a, b), (c, d) = grid[j0:j0 + 2, i0:i0 + 2].tolist()
        return np.array([a * (1 - fu) * (1 - fv) + b * fu * (1 - fv) + c * (1 - fu) * fv + d * fu * fv])

    def height(self, x, z):
        """Top walkable surface (m). Bilinear between 0.5 m nodes, so it smooths kerbs and risers."""
        return self._lookup(x, z, "height", nearest=False)

    def cls(self, x, z):
        """Surface class at the nearest node (see CLS)."""
        return self._lookup(x, z, "cls", nearest=True)

    def kerb_dist(self, x, z):
        """Signed distance (m) to the nearest carriageway edge, negative inside the carriageway."""
        return self._lookup(x, z, "kerb_dist", nearest=False)
