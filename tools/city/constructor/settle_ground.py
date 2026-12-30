#!/usr/bin/env python3
"""Smooths the land under the constructor's buildings in the game's ground tiles (rule 18), so that it does not come out through their walls.

  .venv-city/bin/python tools/city/constructor/settle_ground.py <block> [more]

Changes only the heights of land and street-wall skirts under these buildings, in assets/city/ground/<tile>.glb. Pavements, roads, stairs and the
collision stay. In ground_mix.png it takes away planting beside them that is narrower than 3 m. Running it twice gives the same files.
build_ground.py --force and surface_map.py write them anew, so run this again after those.
"""
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy.ndimage import binary_opening, gaussian_filter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_page as M  # noqa: E402
import streets as S  # noqa: E402
import to_game as G  # noqa: E402


def tile(path, land, ox, oz):
    """Rewrite the corners that moved, in place."""
    raw = bytearray(path.read_bytes())
    n = struct.unpack("<I", raw[12:16])[0]
    g, start, moved = json.loads(raw[20:20 + n]), 28 + n, 0
    for m in g["meshes"]:
        for q in m["primitives"]:
            name = g["materials"][q["material"]]["name"]
            views = []
            for key in ("POSITION", "NORMAL"):
                a = g["accessors"][q["attributes"][key]]
                v, (t, size) = g["bufferViews"][a["bufferView"]], S.KIND[S.CODE[a["componentType"]]]
                views.append((a, np.ndarray((a["count"], 3), t, raw, start + v.get("byteOffset", 0) + a.get("byteOffset", 0), (v.get("byteStride") or 3 * size, size))))
            (a, P), (b, N) = views
            p, k = P.astype(float) - [ox, 0, oz], np.iinfo(N.dtype).max if b.get("normalized") else 1
            old, normal = p[:, 1].copy(), N.astype(float) / k
            u = S.settle(name, p, normal, land, M.X0 - ox, M.Z0 - oz)
            if not len(u):
                continue
            moved += int((np.abs(p[u, 1] - old[u]) > 0.01).sum())
            P[u, 1] = p[u, 1]
            N[u] = np.rint(normal[u] * k) if k > 1 else normal[u]
            a["min"], a["max"] = P.min(0).tolist(), P.max(0).tolist()
            del P, N, views
    t = json.dumps(g, separators=(",", ":")).encode()
    t += b" " * (-len(t) % 4)
    body = bytes(raw[start:])
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(t) + len(body)) + struct.pack("<II", len(t), 0x4E4F534A) + t + struct.pack("<II", len(body), 0x004E4942) + body)
    return moved


def strips(land):
    """No strip of green between a pavement and a wall. One dot of the picture is a metre."""
    f = S.GROUND / "ground_mix.png"
    text = (M.ROOT / "assets/shaders/pbr_surface.gdshader").read_text()
    ox, oz = (round(float(v)) for v in re.search(r"map_origin = vec2\(([-\d.]+), ([-\d.]+)\)", text).groups())
    Image.MAX_IMAGE_PIXELS = None
    mix = np.array(Image.open(f))
    cut = np.s_[M.Z0 - oz:M.Z1 - oz, M.X0 - ox:M.X1 - ox]
    red, x, z = mix[cut][..., 0], *np.meshgrid(np.arange(M.X0, M.X1) + .5 - M.CX, np.arange(M.Z0, M.Z1) + .5 - M.CZ)
    free = (red > 127) & ~shapely.contains_xy(land["all"], x, z) & (land["c"][1::2, 1::2] == 0)
    left = gaussian_filter(binary_opening(free, np.ones((3, 3))).astype(float), .5) * 255
    beside = shapely.contains_xy(land["built"].buffer(5), x, z)
    new = np.where(beside, np.minimum(red, np.rint(left)), red).astype("u1")
    print(f"{int(((red > 127) & (new <= 127)).sum())} m2 of narrow planting taken away")
    mix[cut][..., 0] = new
    Image.fromarray(mix).save(f, optimize=True)


def main(blocks):
    for tiles in G.regions(blocks):
        near, far = G.region(tiles)
        _, land = M.ground(near + far)
        land["all"] = land["built"]
        land["built"] = shapely.union_all([shapely.Polygon(b["ring"]).buffer(M.BESIDE, join_style="mitre") for b in near])      # the others still stand as they did
        shapely.prepare(land["built"])
        strips(land)
        for i in range(M.X0 // 100, M.X1 // 100):
            for j in range(M.Z0 // 100, M.Z1 // 100):
                f = S.GROUND / f"block_{i}_{j}.glb"
                if f.exists() and land["built"].intersects(shapely.box(100 * i - M.CX, 100 * j - M.CZ, 100 * i + 100 - M.CX, 100 * j + 100 - M.CZ)):
                    print(f"{f.stem}: {tile(f, land, M.CX, M.CZ)} corners moved")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(sys.argv[1:])
