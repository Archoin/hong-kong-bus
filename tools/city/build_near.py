#!/usr/bin/env python3
"""The detailed meshes of a block for the game, in three levels (docs/CITY_BLOCK_GUIDELINE.md, "Levels of detail").

  Near   the full parameterized building (prototypes/fit_parametric.py --street)
  Mid    the same without window bars, pipes, coolers and other thin parts
  Far    the block's shell from build_shells.py with its lit windows, in the wall colours of the detailed building

The game picks one by distance (scripts/city_lod.gd). Shops and signs of build_frontage.py stay at every level, so a "TODO: ..." panel is
kept only where the game has no shop yet. Windows get what the glass shader (arch_glass_v4) needs to light them at night.

usage: .venv-city/bin/python tools/city/build_near.py <block> [--from DIR] [--out DIR]
  --from   use a finished build of fit_parametric.py instead of making one
Writes <out>/<block>.glb and <block>_collision.json (default out: assets/city/near).
"""
import argparse
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "prototypes")]
import build_shells as B  # noqa: E402
import integrity  # noqa: E402

ROOT = B.ROOT
BUDGET = {"Near": 250_000, "Mid": 90_000}      # triangles per block and level; tests/test_city_blocks.gd holds the same numbers
MERGE = {"V4Accent": "V4Trim", "V4AC": "V4Trim", "V4Awning": "V4Trim", "V4Fascia": "V4Trim", "V4Ground": "V4Trim", "V4Pipe": "V4Frame", "V4Grille": "V4Frame", "V4GlassGold": "V4Glass"}
LOOK = {"V4Wall": (0.84, 0.02), "V4Trim": (0.68, 0.05), "V4Roof": (0.88, 0.0), "V4Frame": (0.4, 0.55)}      # roughness, metallic
THIN, SMALL, FACE = 0.3, 0.9, 0.18              # Mid leaves out loose parts with a second side under 0.3 m or a longest under 0.9 m, and flat faces under 0.18 m2 (under 2 pixels where it starts)


def read(path):
    """{material: (P, N, C, UV, UV2)}, six numbers a triangle corner, not indexed."""
    raw = Path(path).read_bytes()
    k = struct.unpack("<I", raw[12:16])[0]
    js, blob, out = json.loads(raw[20:20 + k]), raw[28 + k:], {}
    kinds = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}

    def get(i):
        a, w = js["accessors"][i], {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[js["accessors"][i]["type"]]
        v = js["bufferViews"][a["bufferView"]]
        x = np.frombuffer(blob, kinds[a["componentType"]], a["count"] * w, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, w)
        return x / np.iinfo(x.dtype).max if a.get("normalized") else x
    for q in (q for m in js["meshes"] for q in m["primitives"]):
        name = js["materials"][q["material"]]["name"]
        at, i = q["attributes"], get(q["indices"]).ravel()
        c = get(at["COLOR_0"])[i].astype(float)
        c = c if c.shape[1] == 4 else np.c_[c, np.ones(len(c))]
        uv = [get(at[t])[i].astype(float) if t in at else np.zeros((len(i), 2)) for t in ("TEXCOORD_0", "TEXCOORD_1")]
        out.setdefault(MERGE.get(name, name), []).append((get(at["POSITION"])[i].astype(float), get(at["NORMAL"])[i].astype(float), c, *uv))
    return {k: tuple(np.concatenate(x) for x in zip(*v)) for k, v in out.items()}


def parts(P, flat=None):
    """The connected part each triangle belongs to (corners closer than 1 mm join; with flat: only triangles that face the same way)."""
    key = np.rint(P * 1000).astype(np.int64)
    if flat is not None:
        key = np.c_[key, np.rint(flat * 50).astype(np.int64)]
    _, v = np.unique(key, axis=0, return_inverse=True)
    v = v.reshape(-1, 3)
    n = v.max() + 1
    _, lab = connected_components(coo_matrix((np.ones(2 * len(v)), (v[:, [0, 1]].ravel(), v[:, [1, 2]].ravel())), (n, n)), directed=False)
    return lab[v[:, 0]]


def glass(surface, centre):
    """Gives every pane its own cell: UV = whole numbers for the window, 0 to 1 inside it; alpha = the building's seed."""
    P, N, C, _, _ = surface
    lab = np.repeat(parts(P, N), 3)
    uv, C = np.zeros((len(P), 2)), C.copy()
    order = np.argsort(lab, kind="stable")
    for ix in np.split(order, np.flatnonzero(np.diff(lab[order])) + 1):
        n = N[ix].mean(0)
        r = np.array([n[2], 0.0, -n[0]])
        r = r / np.linalg.norm(r) if np.linalg.norm(r) > 0.1 else np.array([1.0, 0, 0])
        u, y = P[ix] @ r, P[ix, 1]
        w, h = max(np.ptp(u), 1e-3), max(np.ptp(y), 1e-3)
        many = np.array([max(1, round(w / 1.6)) if w > 3 else 1, max(1, round(h / 3.0))])      # a large sheet of glass covers several rooms
        cell = np.floor([(u.min() + 500) / 1.6, (y.min() + centre[1] + 50) / 3.0])
        uv[ix] = cell + 0.002 + (many - 0.004) * np.c_[(u - u.min()) / w, (y - y.min()) / h]
        C[ix, 3] = (np.floor((P[ix, 0].mean() + 500) / 25) * 7 + np.floor((P[ix, 2].mean() + 500) / 25) * 13) % 97 / 97 + 0.004
    return P, N, C, uv, np.zeros_like(uv)


def middle(S, budget=1e9):
    """The middle level: no bars and pipes, no thin or small loose parts. The bars' colour goes into the glass, so a window keeps its tone.
    Over the budget the limit for "small" rises, up to 2.5 times."""
    for k in (1, 1.25, 1.5, 2, 2.5):
        out = _middle(S, k)
        if sum(len(s[0]) for s in out.values()) // 3 <= budget:
            break
    return out


def _middle(S, k):
    out = {}
    bars = S["V4Frame"][2][:, :3].mean(0) if "V4Frame" in S else None
    for name, s in S.items():
        if name == "V4Frame":
            continue
        if name in ("V4Trim", "V4Wall"):
            lab = parts(s[0])
            T = s[0].reshape(-1, 3, 3)
            lo, hi = np.full((lab.max() + 1, 3), np.inf), np.full((lab.max() + 1, 3), -np.inf)
            np.minimum.at(lo, lab, T.min(1)), np.maximum.at(hi, lab, T.max(1))
            d = np.sort(hi - lo, axis=1)
            face = parts(*s[:2])
            area = np.bincount(face, np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2)
            keep = np.repeat(((d[:, 1] >= THIN * k) & (d[:, 2] >= SMALL * k))[lab] & (area[face] >= FACE * k * k), 3)
            s = tuple(x[keep] for x in s)
        if name == "ArchGlassV4" and bars is not None:
            c = s[2].copy()
            c[:, :3] = 0.8 * c[:, :3] + 0.2 * bars
            s = (*s[:2], c, *s[3:])
        if len(s[0]):
            out[name] = s
    return out


def lighter(S, budget):
    """Very tall blocks: over a height the near level takes the middle level's walls, as low as it must to stay in the budget."""
    size = lambda X: sum(len(s[0]) for s in X.values()) // 3
    M, high = middle(S), None
    over = lambda X, y, up: {k: tuple(x[m] for x in s) for k, s in X.items() for m in [np.repeat((s[0].reshape(-1, 3, 3)[..., 1].mean(1) > y) == up, 3)] if m.any()}
    N = S
    while size(N) > budget and (high is None or high > 25):
        high = 120 if high is None else high - 10                              # m over the middle of the block's ground
        low, top = over(S, high, False), over(M, high, True)
        N = {k: tuple(np.concatenate(x) for x in zip(*[X[k] for X in (low, top) if k in X])) for k in {**low, **top}}
    return N, high


def far(block, S, centre):
    """The shell in the colours of the detailed walls: each corner takes the colour of the nearest wall of the same height."""
    F = read(ROOT / f"assets/city/blocks/{block}.glb")
    P, C = (np.concatenate([S[k][i] for k in ("V4Wall", "V4Trim") if k in S]) for i in (0, 2))
    T = P.reshape(-1, 3, 3)
    area = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
    big = area > 0.8                                                           # walls, not sills and hoods
    tree = cKDTree(T[big].mean(1) * [1, 0.5, 1])
    colour = C.reshape(-1, 3, 4)[big, 0, :3]
    out = {}
    for name, s in F.items():
        if name == "ShellWall" or name.startswith("ShellWindow"):
            _, i = tree.query(s[0].reshape(-1, 3, 3).mean(1) * [1, 0.5, 1], k=9)
            c = s[2].copy()
            c[:, :3] = np.repeat(np.median(colour[i], axis=1), 3, axis=0)
            s = (*s[:2], c, *s[3:])
        out[name] = s
    out.pop("TodoMark", None)                                                  # too far away to read; the shell's stand where the old walls were
    return out


def own_panels(block, surface, centre):
    """The panels at places where the game has no shop: not those on a shop of the frontage record, up to its name board."""
    P = surface[0].reshape(-1, 6, 3) + centre
    keep = np.ones(len(P), bool)
    for f in integrity.frames(block):
        for i, q in enumerate(P):
            n = np.cross(q[1] - q[0], q[2] - q[0])
            n /= np.linalg.norm(n) or 1
            u, y, z = (q - f["o"]) @ f["right"], q[:, 1] - f["o"][1], (q - f["o"]) @ f["n"]
            if not -1.0 < z.min() < 3.5 or not 0 < u.mean() < f["w"]:
                continue
            if n @ f["n"] > 0.9 and y.min() > 4.0 and z.min() > 1.2:      # the board on the front of an arcade: the shop is far behind it and has its own
                continue
            for u0, u1, foot, _ in f["shops"] + f["gates"]:
                if n @ f["n"] > 0.9:
                    hit = min(u.max(), u1) - max(u.min(), u0) > 0.3 * np.ptp(u) and y.min() < foot + 4.2
                else:
                    hit = abs(n @ f["n"]) < 0.5 and u0 - 0.3 < u.mean() < u1 + 0.3 and y.min() < foot + 4.2
                keep[i] &= not hit
    k = np.repeat(keep, 6)
    return tuple(x[k] for x in surface), int(keep.sum()), len(keep)


def write(path, levels):
    js = {"asset": {"version": "2.0", "generator": "build_near.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(levels)))}], "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": []}
    blob, mats = bytearray(), {}

    def acc(a, typ, comp, **more):
        blob.extend(b"\0" * (-len(blob) % 4))
        js["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes, "target": 34963 if typ == "SCALAR" else 34962})
        blob.extend(a.tobytes())
        js["accessors"].append({"bufferView": len(js["bufferViews"]) - 1, "componentType": comp, "count": len(a), "type": typ, **more})
        return len(js["accessors"]) - 1
    for level, S in levels.items():
        prims = []
        for name, (P, N, C, uv, uv2) in sorted(S.items()):
            shaded = name not in LOOK                     # these have a shader that reads the texture coordinates
            row = np.concatenate([np.rint(P * 1000), np.rint(N * 1000), np.rint(C * 65535)] + ([np.rint(uv * 1e4), np.rint(uv2 * 1e4)] if shaded else []), axis=1)
            _, first, back = np.unique(row, axis=0, return_index=True, return_inverse=True)
            p = P[first].astype(np.float32)
            at = {"POSITION": acc(p, "VEC3", 5126, min=p.min(0).tolist(), max=p.max(0).tolist()), "NORMAL": acc(N[first].astype(np.float32), "VEC3", 5126),
                  "COLOR_0": acc(np.rint(C[first] * 65535).astype(np.uint16), "VEC4", 5123, normalized=True)}
            if shaded:
                at |= {"TEXCOORD_0": acc(uv[first].astype(np.float32), "VEC2", 5126), "TEXCOORD_1": acc(uv2[first].astype(np.float32), "VEC2", 5126)}
            if name not in mats:
                rough, metal = LOOK.get(name, (0.9, 0.0))
                mats[name] = len(js["materials"])
                js["materials"].append({"name": name, "pbrMetallicRoughness": {"roughnessFactor": rough, "metallicFactor": metal}})
            prims.append({"attributes": at, "indices": acc(back.ravel().astype(np.uint32), "SCALAR", 5125), "material": mats[name]})
        js["nodes"].append({"name": level, "mesh": len(js["meshes"])})
        js["meshes"].append({"name": level, "primitives": prims})
    blob.extend(b"\0" * (-len(blob) % 4))
    js["buffers"] = [{"byteLength": len(blob)}]
    t = json.dumps(js, separators=(",", ":")).encode()
    t += b" " * (-len(t) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(t) + len(blob)) + struct.pack("<II", len(t), 0x4E4F534A) + t + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def half(poly, p, n):
    """The part of a polygon on the side of p that n points to."""
    r = np.array([-n[1], n[0]])
    return poly.intersection(shapely.Polygon([p - 200 * r, p + 200 * r, p + 200 * r + 200 * n, p - 200 * r + 200 * n]))


def solid(block, T):
    """The shell's collision, without what the detailed street storey no longer has in front of a shop, and with its flat fronts closed."""
    pieces = json.loads((ROOT / f"assets/city/blocks/{block}_collision.json").read_text())["pieces"]
    cut = 0
    for f in integrity.frames(block):
        spans = [(m[1], m[2]) for m in f["marks"] if m[0] in ("shopfronts", "doors") and m[3] < 1]
        if not spans:
            continue
        near = T[np.linalg.norm(T.mean(1) - (f["o"] + f["right"] * f["w"] / 2), axis=1) < f["w"] / 2 + 15]
        r, n, o = f["right"][[0, 2]], f["n"][[0, 2]], f["o"][[0, 2]]
        for u0, u1 in spans:
            D = integrity.depth_map(near, f["o"], f["right"], f["n"], (u0, u1), (0.6, 2.4), near=5, back=-3)
            if not np.isfinite(D).any():
                continue
            z = float(np.median(D[np.isfinite(D)]))
            if (D > z + 0.45).mean() > 0.02:                      # a pillar still stands there: leave its collision alone
                continue
            a, e, top = o + r * u0, o + r * u1, f["o"][1] + 2.6
            room = shapely.Polygon([a + n * (z + 0.05), e + n * (z + 0.05), e + n * (z + 3.5), a + n * (z + 3.5)])
            new = []
            for q in pieces:
                g = shapely.Polygon(q["ring"])
                if q["y1"] < f["o"][1] + 0.4 or q["y0"] > top or not g.is_valid or g.intersection(room).area < 0.02:
                    new.append(q)
                    continue
                cut += 1
                if q["y1"] > top + 0.1:
                    new.append(q | {"y0": round(top, 2)})
                low = q | {"y1": round(min(q["y1"], top), 2)}
                mid = half(half(g, a, r), e, -r)
                for part in (half(g, a, -r), half(g, e, r), half(mid, a + n * z, -n)):
                    if part.geom_type == "Polygon" and part.area > 0.01:
                        new.append(low | {"ring": np.round(np.array(part.exterior.coords)[:-1], 2).tolist()})
            back = [a + n * z, e + n * z, e + n * (z - 0.4), a + n * (z - 0.4)]
            new.append({"building": f["building"], "y0": round(f["o"][1] - 0.5, 2), "y1": round(top, 2), "ring": np.round(back, 2).tolist()})
            pieces = new
    return pieces, cut


def main(block, source, out):
    centre = np.array(B.placements.manifest(block)["center"], float)
    S = read(source / f"{block}.glb")
    S["ArchGlassV4"] = glass(S.pop("V4Glass"), centre)
    shown = total = 0
    if "TodoMark" in S:
        S["TodoMark"], shown, total = own_panels(block, S["TodoMark"], centre)
        if not shown:
            del S["TodoMark"]
    near, high = lighter(S, BUDGET["Near"])
    if high:
        print(f"{block}: no window bars and pipes over {high} m")
    levels = {"Near": near, "Mid": middle(S, BUDGET["Mid"]), "Far": far(block, S, centre)}
    n = {k: sum(len(s[0]) for s in v.values()) // 3 for k, v in levels.items()}
    for k in n:
        if n[k] > BUDGET.get(k, 1e9):
            raise SystemExit(f"{block} {k}: {n[k]:,} triangles, budget {BUDGET[k]:,}")
    write(out / f"{block}.glb", levels)
    pieces, cut = solid(block, np.concatenate([v[0].reshape(-1, 3, 3) for k, v in S.items() if k != "TodoMark"]) + centre)
    (out / f"{block}_collision.json").write_text(json.dumps({"block": block, "pieces": pieces}, separators=(",", ":")) + "\n")
    print(f"{block}: " + ", ".join(f"{k} {v:,} triangles in {len(levels[k])} surfaces" for k, v in n.items()),
          f"| {(out / f'{block}.glb').stat().st_size / 1e6:.1f} MB | {shown} of {total} panels (the others have a shop in the game) | collision {len(pieces)} pieces, {cut} cut back")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block")
    ap.add_argument("--from", dest="source", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "assets/city/near")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as t:
        if a.source is None:
            subprocess.run([sys.executable, str(Path(__file__).parent / "prototypes/fit_parametric.py"), a.block, "--out", t, "--street"], check=True, stdout=subprocess.DEVNULL)
        main(a.block, a.source or Path(t), a.out)
    if a.out == ROOT / "assets/city/near":                    # the shops and signs take their places on the new walls
        import build_frontage
        if (build_frontage.FRONT / f"{a.block}_frontage.json").exists():      # a block without finished shops keeps its panels
            build_frontage.build(a.block, build_frontage.FRONT)
