#!/usr/bin/env python3
"""Puts the constructor's buildings into the game's block files: assets/city/near/<block>.glb and <block>_collision.json.

  .venv-city/bin/python tools/city/constructor/to_game.py <block> [more] [--out DIR]

Afterwards, as for any block (docs/CITY_BLOCK_GUIDELINE.md, "Levels of detail"): settle_ground.py, install_near.py, import, write_collision.gd.
Blocks that touch are built together. The step each building stands back by (rule 15) is kept in steps.json, so a block made later fits those made before.

  Near   everything the constructor builds. Over HIGH m window bars show their front only and faces under TINY m2 go; if the block is still over the budget, the highest
         floors take the walls of Mid
  Mid    plain walls with the glass on them, and whatever stands out by more than a hand
  Far    plain walls, glass, coloured panels, roofs
All three come from the same rules, so a building keeps its shape at every distance. No survey triangle is used.
The shops are part of Near and Mid (rule 22, shops.py); the signs over the street too (rule 24, hang.js and hang.py). The doors of the houses are in Near and Mid (rule 25, tools/city/doors/doors.py).
"""
import argparse
import json
import pickle
import re
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / "tools/city"), str(ROOT / "tools/city/prototypes"), str(ROOT / "tools/city/doors")]
import build_near as N  # noqa: E402
import build_shells as B  # noqa: E402
import doors  # noqa: E402
import hang  # noqa: E402
import make_page as M  # noqa: E402
import shops  # noqa: E402

STEPS = HERE / "steps.json"
HIGH = 9.0                                                                      # m above the pavement
TINY = 0.012                                                                    # m2; smaller faces are left out up there: ends of sills, brackets of coolers
WALL = {"paint": 7, "mosaic": 1, "tile": 2, "stone": 3, "brick": 4, "concrete": 8, "metal": 9, "louvre": 10, "sheet": 18, "leaf": 7, "cloth": 7, "roof": 8}      # numbers in assets/city/wall_materials.json
MARK = {0: 1, 1: 2, 2: 3, 3: 4, 4: 6, 5: 8}                                            # the constructor's marked places -> the words of shell_todo.gdshader
MID_NOT = {"sign", "wall", "shop wall", "sash", "pipe", "rack", "plant", "washing", "air conditioner", "sill", "rail", "rain shelter"}
FAR = {"roof", "soffit", "inner wall", "coping", "roof house", "tank", "hut", "column", "canopy"}
LOOK = {**N.LOOK, "RoomWall": (0.5, 0.0)}                                        # fronts and frames of the shops
OUT_BY = {"Mid": 0.05, "Far": 0.08}                                              # m the glass stands in front of a plain wall


def landmarks():
    return set(re.findall(r"B\d+C\d", (ROOT / "tools/source/city/landmarks.json").read_text()))


def regions(blocks):
    """Blocks that touch, corners included, belong together."""
    left, out = {tuple(map(int, re.findall(r"-?\d+", b))) for b in blocks}, []
    while left:
        todo, one = [left.pop()], []
        while todo:
            i, j = todo.pop()
            one.append((i, j))
            near = {(i + a, j + c) for a in (-1, 0, 1) for c in (-1, 0, 1)} & left
            left -= near
            todo += near
        out.append(sorted(one))
    return sorted(out)


def region(tiles):
    """Set the map of make_page.py to these blocks and those round them, and read the place."""
    I, J = zip(*tiles)
    M.BLOCKS = [f"block_{i}_{j}" for i, j in tiles]
    M.ROUND = sorted({f"block_{i + a}_{j + c}" for i, j in tiles for a in (-1, 0, 1) for c in (-1, 0, 1)} - set(M.BLOCKS))
    M.X0, M.X1, M.Z0, M.Z1 = 100 * min(I) - 100, 100 * max(I) + 200, 100 * min(J) - 100, 100 * max(J) + 200
    M.CX, M.CZ = 50 * (min(I) + max(I) + 1), 50 * (min(J) + max(J) + 1)
    M.FAR = M.X0 + 40, M.X1 - 40, M.Z0 + 40, M.Z1 - 40
    near, far = M.buildings()
    keep = landmarks()
    if held := [b["id"] for b in near if b["id"] in keep]:
        raise SystemExit(f"landmarks keep their own models, and this script cannot carry them over yet: {', '.join(held)}")
    return near, far


def prepare(tiles, work, signs=None):
    """Writes region.json: all that export.mjs needs. signs: one density for every street, to try it out."""
    near, far = region(tiles)
    steps = json.loads(STEPS.read_text()) if STEPS.exists() else {}
    for b in near + far:
        if b["id"] in steps:
            b["step"] = steps[b["id"]]
    grid, _ = M.ground(near + far)
    f, plain = work / "region.json", work / "places.json"
    D = {"buildings": near, "far": far, "ground": grid, "shops": {}, "streets_named": hang.streets((M.X0, M.X1, M.Z0, M.Z1), (M.CX, M.CZ), signs), "hung": hang.beside(M.BLOCKS, M.ROUND, (M.CX, M.CZ))}
    f.write_text(json.dumps(D, separators=(",", ":")))
    # first the places alone, to see which make one shop; then the walls, where each shop has one height (rule 23)
    subprocess.run(["node", str(ROOT / "tools/city/windows/slots.mjs"), str(f), str(plain)], check=True)
    slots, chosen = json.loads(plain.read_text()), {}
    for block in M.BLOCKS:
        by, chosen[block] = shops.choose(block, in_world([q for q in slots if q["block"] == block], (M.CX, M.CZ)))
        D["shops"] |= by
    f.write_text(json.dumps(D, separators=(",", ":")))
    return f, chosen


def build(tiles, work, signs=None):
    f, chosen = prepare(tiles, work, signs)
    subprocess.run(["node", str(HERE / "export.mjs"), str(f), str(work)], check=True)
    return list(M.BLOCKS), (M.CX, M.CZ), json.loads((work / "steps.json").read_text()), chosen


def linear(c):
    c = c / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


class Shape:
    """The triangles of one block, three rows a triangle, with the kind of part and the building of each."""

    def __init__(self, f, shift):
        self.js = js = json.loads(f.with_suffix(".json").read_text())
        raw, n, at = f.with_suffix(".bin").read_bytes(), js["n"], 0
        got = []
        for t, w in (("<f4", 3), ("i1", 4), ("u1", 4), ("<f4", 2), ("<u4", 1)):
            size = n * w * np.dtype(t).itemsize
            got.append(np.frombuffer(raw[at:at + size], t).reshape(n, w))
            at += size
        P, normal, C, T, I = got
        self.P = P.astype(float) + shift
        self.N = normal[:, :3] / np.maximum(np.linalg.norm(normal[:, :3], axis=1, keepdims=True), 1e-9)
        self.C, self.mat, self.T = linear(C[:, :3].astype(float)), C[::3, 3].astype(int), T.astype(float)
        parts = np.array(js["parts"]).reshape(-1, 2)
        self.part = I[::3, 0].astype(int)
        self.kind = np.array(js["kinds"])[parts[self.part, 0]]
        self.b = parts[self.part, 1]
        self.name = {v: k for k, v in js["materials"].items()}
        self.seed = np.array([B.seed_of(q["id"]) % 97 / 97 + 0.004 for q in js["buildings"]])

    def surfaces(self, on, move=None):
        """The game's surfaces of the triangles marked in `on`."""
        out = {}
        P = self.P if move is None else self.P + np.repeat(move, 3, 0)
        mats = {k: v for v, k in self.name.items()}
        group = np.full(len(on), "ShellWall", dtype=object)
        group[self.mat == mats["glass"]] = "V4Glass"
        group[np.isin(self.mat, (mats["bar"], mats["rail"]))] = "V4Frame"
        group[self.kind == "sign steel"] = "RoomWall"
        group[self.mat == mats["mark"]] = "TodoMark"
        for g in ("ShellWall", "V4Glass", "V4Frame", "RoomWall", "TodoMark"):
            t = np.flatnonzero(on & (group == g))
            if not len(t):
                continue
            v = (t[:, None] * 3 + np.arange(3)).ravel()
            p, n, c = P[v], self.N[v], self.C[v]
            uv, uv2, a = np.zeros((len(v), 2)), np.zeros((len(v), 2)), np.ones(len(v))
            if g == "ShellWall":
                number = np.array([WALL.get(self.name.get(m), 7) for m in range(max(self.name) + 1)])[self.mat[t]]
                uv, uv2[:, 0] = self.T[v], np.repeat(number * 32, 3)
                q = p.reshape(-1, 3, 3)
                flat = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
                flat /= np.maximum(np.linalg.norm(flat, axis=1, keepdims=True), 1e-12)
                bent = (np.einsum("ijk,ik->ij", n.reshape(-1, 3, 3), flat) < 0.9995).any(1)      # a round wall: the pattern runs along the mesh
                a = np.where(np.repeat(bent, 3), 1.0, np.minimum(np.repeat(self.seed[self.b[t]], 3), 0.97))
            elif g == "TodoMark":
                assert len(t) % 2 == 0 and (t[1::2] == t[::2] + 1).all()
                q = p.reshape(-1, 6, 3)                                         # corners 0 1 2, 0 2 3 from the lower left
                w, h = np.linalg.norm(q[:, 1] - q[:, 0], axis=1), np.linalg.norm(q[:, 2] - q[:, 1], axis=1)
                row = np.floor(self.T[v].reshape(-1, 6, 2)[..., 1].min(1)).astype(int)
                x = np.array([0, 1, 1, 0, 1, 0])[None] * w[:, None]
                y = np.array([0, 0, 1, 0, 1, 1])[None] * h[:, None]
                uv = np.stack([x, y], -1).reshape(-1, 2)
                uv2 = np.repeat(np.c_[32 * np.array([MARK[r] for r in row]) + w, h], 6, 0)
                a = np.repeat(self.seed[self.b[t]], 3)
            out[g] = (p, n, np.c_[c, a], uv, uv2)
        return out

    def walls(self):
        """Every volume of every building as plain walls, in the colour and material its walls have most of."""
        T = self.P.reshape(-1, 3, 3)
        area = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
        mid, solid = T[..., 1].mean(1), np.isin(self.kind, ("wall", "shop wall"))
        P, normal, C, uv, uv2, self.edges = [], [], [], [], [], [[] for _ in self.js["buildings"]]
        for k, q in enumerate(self.js["buildings"]):
            mine = solid & (self.b == k) & (np.abs(self.N[::3, 1]) < 0.3)
            for v in q["volumes"]:
                y0, y1 = v["y0"] + self.shift_y, v["y1"] + self.shift_y
                on = np.flatnonzero(mine & (mid > y0) & (mid < y1))
                if not len(on):
                    on = np.flatnonzero(mine)
                if not len(on):
                    continue
                key, back = np.unique(np.c_[np.round(self.C[on * 3], 4), self.mat[on]], axis=0, return_inverse=True)
                best = key[np.argmax(np.bincount(back.ravel(), area[on]))]
                ring = np.array(v["ring"]) + self.shift_xz
                if np.sum(ring[:, 0] * np.roll(ring[:, 1], -1) - np.roll(ring[:, 0], -1) * ring[:, 1]) > 0:
                    ring = ring[::-1]                                          # so that (-dz, dx) looks outward, as in builder.js
                u = 0.0
                for a, b in zip(ring, np.roll(ring, -1, 0)):
                    d = b - a
                    l = float(np.hypot(*d))
                    if l < 1e-3:
                        continue
                    n = np.array([-d[1], d[0]]) / l
                    self.edges[k].append((a, b, n, y0, y1))
                    quad = [[a[0], y0, a[1]], [b[0], y0, b[1]], [b[0], y1, b[1]], [a[0], y1, a[1]]]
                    t = [[u, y0], [u + l, y0], [u + l, y1], [u, y1]]
                    order = [0, 1, 2, 0, 2, 3]
                    P += [quad[i] for i in order]
                    uv += [t[i] for i in order]
                    normal += [[n[0], 0, n[1]]] * 6
                    C += [[*best[:3], min(self.seed[k], 0.97)]] * 6
                    uv2 += [[32 * WALL.get(self.name[int(best[3])], 7), 0]] * 6
                    u += l
        return tuple(np.array(x, float) for x in (P, normal, C, uv, uv2))

    def onto_walls(self, on, by):
        """How far each triangle in `on` must move to lie `by` in front of its plain wall; those that belong to no wall are dropped."""
        move, ok = np.zeros((len(on), 3)), np.zeros(len(on), bool)
        c, n = self.P.reshape(-1, 3, 3).mean(1), self.N[::3]
        for k, E in enumerate(self.edges):
            t = np.flatnonzero(on & (self.b == k))
            if not len(t) or not E:
                continue
            A, Bb, no, y0, y1 = (np.array(x, float) for x in zip(*E))
            d = Bb - A
            l = np.hypot(*d.T)
            rel = c[t][:, None, [0, 2]] - A[None]
            out = np.einsum("tek,ek->te", rel, no)                               # distance in front of the wall
            along = np.einsum("tek,ek->te", rel, d) / l
            face = n[t][:, [0, 2]] @ no.T
            y = c[t][:, None, 1]
            fits = (face > 0.96) & (along > -0.1) & (along < l + 0.1) & (y > y0 - 0.1) & (y < y1 + 0.1) & (np.abs(out) < 2.2)
            cost = np.where(fits, np.abs(out), np.inf)
            e = cost.argmin(1)
            good = np.isfinite(cost[np.arange(len(t)), e])
            step = by - out[np.arange(len(t)), e]
            move[t[good]] = (no[e] * step[:, None])[good][:, [0, 0, 1]] * [1, 0, 1]
            ok[t[good]] = True
        return move, ok


def join(*S):
    return {k: tuple(np.concatenate(x) for x in zip(*[s[k] for s in S if k in s])) for k in sorted({k for s in S for k in s})}


def write(path, levels):
    """A binary glTF file, one mesh a level. Normals take 4 bytes and colours 8 (KHR_mesh_quantization, as in the ground tiles)."""
    js = {"asset": {"version": "2.0", "generator": "constructor/to_game.py"}, "extensionsUsed": ["KHR_mesh_quantization"],      # not "required": Godot reads it but refuses a file that demands it
          "scene": 0, "scenes": [{"nodes": list(range(len(levels)))}], "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": []}
    blob, mats = bytearray(), {}

    def put(a, kind, code, **more):
        blob.extend(b"\0" * (-len(blob) % 4))
        js["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes, "target": 34963 if kind == "SCALAR" else 34962, **({} if kind == "SCALAR" else {"byteStride": a.strides[0]})})
        blob.extend(a.tobytes())
        js["accessors"].append({"bufferView": len(js["bufferViews"]) - 1, "componentType": code, "count": len(a), "type": kind, **more})
        return len(js["accessors"]) - 1
    for level, S in levels.items():
        prims = []
        for name, (P, normal, C, uv, uv2) in sorted(S.items()):
            shaded = name not in LOOK                                         # these have a shader that reads the texture coordinates
            p, n, c = P.astype("<f4"), np.zeros((len(P), 4), "i1"), np.rint(C * 65535).astype("<u2")
            n[:, :3] = np.rint(normal * 127)
            row = np.concatenate([np.rint(P * 1000), n, c] + ([np.rint(uv * 1e4), np.rint(uv2 * 1e4)] if shaded else []), axis=1).astype(np.int64)
            _, first, back = np.unique(row, axis=0, return_index=True, return_inverse=True)
            at = {"POSITION": put(p[first], "VEC3", 5126, min=p[first].min(0).tolist(), max=p[first].max(0).tolist()),
                  "NORMAL": put(n[first], "VEC3", 5120, normalized=True), "COLOR_0": put(c[first], "VEC4", 5123, normalized=True)}
            if shaded:
                at |= {"TEXCOORD_0": put(uv[first].astype("<f4"), "VEC2", 5126), "TEXCOORD_1": put(uv2[first].astype("<f4"), "VEC2", 5126)}
            if name not in mats:
                rough, metal = LOOK.get(name, (0.9, 0.0))
                mats[name] = len(js["materials"])
                js["materials"].append({"name": name, "pbrMetallicRoughness": {"roughnessFactor": rough, "metallicFactor": metal}})
            i = back.ravel()
            prims.append({"attributes": at, "indices": put(i.astype("<u2" if len(first) < 65535 else "<u4"), "SCALAR", 5123 if len(first) < 65535 else 5125), "material": mats[name]})
        js["nodes"].append({"name": level, "mesh": len(js["meshes"])})
        js["meshes"].append({"name": level, "primitives": prims})
    blob.extend(b"\0" * (-len(blob) % 4))
    js["buffers"] = [{"byteLength": len(blob)}]
    t = json.dumps(js, separators=(",", ":")).encode()
    t += b" " * (-len(t) % 4)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(t) + len(blob)) + struct.pack("<II", len(t), 0x4E4F534A) + t + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def pieces(shape, shift):
    """Convex pieces of every volume and column, in world metres."""
    out = []
    for q in shape.js["buildings"]:
        for v in q["volumes"]:
            p = shapely.Polygon(np.array(v["ring"]) + shift).buffer(0)
            for c in B.convex_pieces(p):
                out.append({"building": q["id"], "y0": round(v["y0"], 2), "y1": round(v["y1"], 2), "ring": np.round(np.array(c.exterior.coords)[:-1], 2).tolist()})
    k = np.flatnonzero(shape.kind == "column")
    T = shape.P.reshape(-1, 3, 3)
    for part in np.unique(shape.part[k]):
        t = k[shape.part[k] == part]
        q = T[t].reshape(-1, 3) + shape.centre
        h = shapely.MultiPoint(q[:, [0, 2]]).convex_hull
        if h.geom_type == "Polygon" and h.area > 0.02:
            out.append({"building": shape.js["buildings"][shape.b[t[0]]]["id"], "y0": round(q[:, 1].min(), 2), "y1": round(q[:, 1].max(), 2), "ring": np.round(np.array(h.exterior.coords)[:-1], 2).tolist()})
    return out


def in_world(slots, middle):
    return [{**q, "corner": [round(q["corner"][0] + middle[0], 3), q["corner"][1], round(q["corner"][2] + middle[1], 3)]} for q in slots]


def furnish(block, work, middle, chosen):
    """Fills the marked places of a block with shops and hangs its signs, in the block's own frame."""
    slots = in_world([{"id": b["id"], "block": block, "i": i, **q} for b in json.loads((work / f"{block}.json").read_text())["buildings"] for i, q in enumerate(b["slots"])], middle)
    centre = np.array(B.placements.manifest(block)["center"], float)
    out = shops.furnish(block, slots, centre, chosen)
    for level, x in hang.dress(block, [q for q in slots if q["kind"] == "signs"], centre, shops.ART).items():
        out.setdefault(level, {})["HangSign"] = x
    for level, x in doors.dress(block, slots, centre, shops.ART, doors.RECORD).items():
        out.setdefault(level, {}).update(x)
    return out


def one(block, work, out, middle):
    centre = np.array(B.placements.manifest(block)["center"], float)
    shift = np.array([middle[0], 0, middle[1]]) - centre
    s = Shape(work / block, shift)
    s.centre, s.shift_y, s.shift_xz = centre, shift[1], shift[[0, 2]]
    plain = {"ShellWall": s.walls()}
    room = pickle.loads((work / f"{block}.shops").read_bytes())
    row = np.floor(s.T.reshape(-1, 3, 2)[..., 1].min(1)).astype(int)
    kept = (s.kind != "sign") & ~((s.mat == s.js["materials"]["mark"]) & np.isin(row, list(shops.FILLED | {3}) if room else []))      # places that have a shop or a door now need no mark
    glass, big = s.mat == s.js["materials"]["glass"], ~np.isin(s.mat, (s.js["materials"]["bar"], s.js["materials"]["rail"]))
    T = s.P.reshape(-1, 3, 3)
    foot = np.array([q["base"] - centre[1] for q in s.js["buildings"]])[s.b]
    # Near: a window bar far above the street shows its front only
    face = np.zeros((s.part.max() + 1, 3))
    np.add.at(face, s.part[glass], s.N[::3][glass])
    face /= np.maximum(np.linalg.norm(face, axis=1, keepdims=True), 1e-9)
    front, up = np.einsum("ij,ij->i", s.N[::3], face[s.part]) > 0.7, T[..., 1].mean(1) > foot + HIGH
    area = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
    near = kept & ~(up & (np.isin(s.kind, ("window", "bay window", "glass wall")) & (s.mat == s.js["materials"]["bar"]) & ~front | (area < TINY) & ~np.isin(s.kind, ("rail", "sash", "washing", "rack", "sign steel"))))
    # Mid and Far: glass and panels lie on plain walls
    boxes = np.isin(s.kind, ("bay window", "balcony", "roof house", "hut"))
    flat = {}
    for level, on in (("Mid", (glass & ~boxes) | np.isin(s.kind, ("panel",)) & big), ("Far", glass | np.isin(s.kind, ("panel", "bay window")) & big & (s.kind == "panel"))):
        move, ok = s.onto_walls(on, OUT_BY[level])
        move[s.kind == "panel"] *= 0.8                                          # behind the glass, in front of the wall
        flat[level] = s.surfaces(ok, move)
    stands = ~np.isin(s.kind, list(MID_NOT | {"panel", "window", "glass wall"})) & big & kept & ~(glass & ~boxes)
    size = lambda X: sum(len(x[0]) for x in X.values()) // 3
    for least in (0.02, 0.04, 0.08, 0.15, 0.25):                                # m2; at 180 m a face of 0.1 m2 is one or two dots
        mid = join(plain, flat["Mid"], s.surfaces(stands & (area > least)), room.get("Mid", {}))
        if size(mid) <= N.BUDGET["Mid"]:
            break
    far = join(plain, flat["Far"], s.surfaces(np.isin(s.kind, list(FAR)) & big & ~glass), room.get("Far", {}))
    levels = {"Near": join(s.surfaces(near), room.get("Near", {})), "Mid": mid, "Far": far}
    high = None
    if size(levels["Near"]) > N.BUDGET["Near"]:
        cut = lambda X, y, up: {k: tuple(v[m] for v in x) for k, x in X.items() for m in [np.repeat((x[0].reshape(-1, 3, 3)[..., 1].mean(1) > y) == up, 3)] if m.any()}
        hung = {k: levels["Near"].pop(k) for k in ["HangSign"] if k in levels["Near"]}      # a sign is never cut in two
        mid_ = {k: v for k, v in mid.items() if k != "HangSign"}
        for high in (*range(120, 20, -5), None):
            if high is None or size(join(cut(levels["Near"], high, False), slab(mid_, high), hung)) <= N.BUDGET["Near"]:
                break
        high = next(y for y in range((high or 20) + 4, 0, -1) if size(join(cut(levels["Near"], y, False), slab(mid_, y), hung)) <= N.BUDGET["Near"])
        low, tall = cut(levels["Near"], high, False), slab(mid_, high)
        levels["Near"] = join(low, tall, hung)
    for x in levels.values():
        x["ArchGlassV4"] = N.glass(x.pop("V4Glass"), centre)
    n = {k: size(v) for k, v in levels.items()}
    for k in N.BUDGET:
        if n[k] > N.BUDGET[k]:
            raise SystemExit(f"{block} {k}: {n[k]:,} triangles, budget {N.BUDGET[k]:,}")
    out.mkdir(parents=True, exist_ok=True)
    write(out / f"{block}.glb", levels)
    solid = pieces(s, np.array(middle))
    (out / f"{block}_collision.json").write_text(json.dumps({"block": block, "pieces": solid}, separators=(",", ":")) + "\n")
    return (f"{block}: {len(s.js['buildings'])} buildings | " + ", ".join(f"{k} {v:,}" for k, v in n.items()) + f" triangles | {(out / f'{block}.glb').stat().st_size / 1e6:.1f} MB | {len(solid)} collision pieces"
            + (f" | plain windows over {high} m" if high else ""))


def slab(X, y):
    """The part of the surfaces above a level; a plain wall that crosses it is cut there."""
    out = {}
    for k, x in X.items():
        q = x[0].reshape(-1, 3, 3)
        up = q[..., 1].min(1) >= y - 0.02
        cross = ~up & (q[..., 1].max(1) > y + 0.02) & (np.abs(x[1][::3, 1]) < 0.3)
        keep = np.repeat(up | cross, 3)
        got = [v[keep].copy() for v in x]
        c = np.repeat(cross, 3)[keep]
        low = c & (got[0][:, 1] < y)
        got[0][low, 1] = y                                                      # wall quads are upright rectangles, so lowering a corner keeps them whole
        if k == "ShellWall":
            got[3][low, 1] = y
        if len(got[0]):
            out[k] = tuple(got)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blocks", nargs="+")
    ap.add_argument("--out", type=Path, default=ROOT / "assets/city/near")
    ap.add_argument("--signs", type=float, help="signs on 10 m of front for every street, to try a density out; without it sign_density.json counts (rule 24)")
    a = ap.parse_args()
    if a.out != ROOT / "assets/city/near":                                       # a try-out changes nothing in the game
        shops.ART, shops.RECORD, shops.MADE = a.out / "shops", a.out / "shops/record", a.out / "shops/made.json"
        doors.RECORD = a.out / "doors"
    with tempfile.TemporaryDirectory() as t, ProcessPoolExecutor(5) as pool:
        for i, tiles in enumerate(regions(a.blocks)):
            work = Path(t) / str(i)
            work.mkdir()
            blocks, middle, steps, chosen = build(tiles, work, a.signs)
            for block in blocks:
                (work / f"{block}.shops").write_bytes(pickle.dumps(furnish(block, work, middle, chosen[block])))
            for line in pool.map(one, blocks, [work] * len(blocks), [a.out] * len(blocks), [middle] * len(blocks)):
                print(line, flush=True)
            if a.out == ROOT / "assets/city/near":
                old = json.loads(STEPS.read_text()) if STEPS.exists() else {}
                STEPS.write_text(json.dumps(dict(sorted({**old, **steps}.items())), indent=0) + "\n")


if __name__ == "__main__":
    main()
