#!/usr/bin/env python3
"""Finds storefronts, signs, ads, awnings, goods and "TODO: ..." panels that run into something or are hidden behind something.
The generators place them in free space (free_space.py); this tests the finished files.

usage: .venv-city/bin/python tools/city/overlaps.py <block> [--frontage DIR] [--near FILE] [--list]
Exit code 1 if anything is found.
It also lists the small things that still stand out from the walls of the shop storey and are no sign or ad (street_level.small_things); those are for
looking at, they do not change the exit code.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "prototypes")]
import build_frontage as F  # noqa: E402
import build_near as N  # noqa: E402
import free_space as S  # noqa: E402
import integrity  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

ROOT = S.ROOT
HIDDEN = 0.1                                       # of its face


def model(path, todo=False):
    """Triangles of the nearest level of a model; with todo: only its panels."""
    raw = Path(path).read_bytes()
    k = struct.unpack("<I", raw[12:16])[0]
    js = json.loads(raw[20:20 + k])
    names = [m["name"] for m in js["meshes"]]
    return names, {m: s[0].reshape(-1, 3, 3) for m, s in level(path).items() if (m == "TodoMark") == todo}


def level(path):
    """{material: surface} of the mesh "Near", or of all meshes when there is no such level."""
    raw = Path(path).read_bytes()
    k = struct.unpack("<I", raw[12:16])[0]
    js, blob = json.loads(raw[20:20 + k]), raw[28 + k:]
    ms = [m for m in js["meshes"] if m.get("name") == "Near"] or js["meshes"]
    out = {}
    for q in (q for m in ms for q in m["primitives"]):
        name = js["materials"][q["material"]]["name"]
        x = []
        for i, w, in ((q["attributes"]["POSITION"], 3), (q["indices"], 1)):
            a = js["accessors"][i]
            v = js["bufferViews"][a["bufferView"]]
            x.append(np.frombuffer(blob, {5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]], a["count"] * w, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, w))
        out.setdefault(name, []).append((x[0][x[1].ravel()].astype(float),))
    return {m: (np.concatenate([p[0] for p in v]),) for m, v in out.items()}


def walls(path):
    T = [s[0].reshape(-1, 3, 3) for m, s in level(path).items() if m != "TodoMark"]
    return np.concatenate(T)


def things(block, frontage, near):
    """Every separate piece: [{kind, owner, T, right, n, faces: [(corner, right, n, w, h)]}], in the block's frame."""
    record = frontage / f"{block}_frontage.json"            # a block without finished shops has only its panels
    man = json.loads(record.read_text()) if record.exists() else {"center": N.B.placements.manifest(block)["center"], "bays": []}
    centre = np.array(man["center"], float)
    socks = {s["socket_id"]: s for s in json.loads((F.FRONT / f"{block}_sockets.json").read_text())["sockets"]}
    out = []
    bay = {n: (b, k) for b in man["bays"] for k, n in b["nodes"].items()}
    for path in ("shops", "signs") if record.exists() else ():
        for p in F.read_glb(frontage / f"{block}_{path}.glb"):
            b, k = bay[p["node"]]
            s = socks[b["side"]]
            n = np.array(s["normal"], float)
            r = np.cross(-n, S.UP)
            T = p["pos"][p["idx"]].reshape(-1, 3, 3)
            lab = N.parts(T.reshape(-1, 3))
            for g in np.unique(lab):
                X = T[lab == g]
                kind = {"sign": "board", "survey": "cover", "goods": "goods"}.get(k, "front" if p["material"] == "ShopFront" else "frame")
                L = X @ r
                if kind == "board" and np.ptp(L) < 0.3:
                    kind = "bracket" if np.ptp(X[..., 1]) < 0.2 else "hanging sign"
                if kind == "frame" and np.ptp(X @ n) > 0.25 and X[..., 1].min() > b["ground"] - centre[1] + 1.8:
                    kind = "awning"
                out.append({"kind": kind, "owner": b["id"], "T": X, "right": r, "n": n})
    todo = level(near).get("TodoMark") if near.exists() else None
    if todo is not None:
        kinds = integrity.placeholders(near, np.zeros(3)) if len(todo[0]) else []
        seen = set()
        for i, (kind, c, n) in enumerate(kinds):
            key = tuple(np.round(c.ravel(), 2))
            if key in seen:                             # the same panel in another level
                continue
            seen.add(key)
            out.append({"kind": "TODO " + kind, "owner": f"panel {len(seen):03d}", "T": c.reshape(2, 3, 3), "right": np.cross(-n, S.UP), "n": n})
    sides = [(np.array(s["origin"], float) - centre, np.array(s["axis"], float), np.array(s["normal"], float), s["width"]) for s in socks.values()]
    for t in out:
        t["faces"] = faces(t)
        # A hanging sign stands across the wall it is on: seen along the street, so only what is close to it hides it.
        m = t["T"].reshape(-1, 3).mean(0)
        t["hangs"] = t["kind"] == "hanging sign" or t["kind"] == "TODO signs" and any(-0.5 < (m - o) @ a < w + 0.5 and -1 < (m - o) @ n < 2.5 and abs(t["n"] @ n) < 0.3 for o, a, n, w in sides)
    return out, centre


def faces(t):
    """The upright faces of a piece that carry its picture, and which must be seen: at least 0.3 m high and wide."""
    if t["kind"] in ("frame", "goods", "bracket", "awning"):
        return []
    T, out = t["T"], []
    N_ = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    N_ /= np.maximum(np.linalg.norm(N_, axis=1, keepdims=True), 1e-9)
    want = [t["n"]] if t["kind"] != "hanging sign" else [t["right"], -t["right"]]
    for n in want:
        X = T[N_ @ n > 0.98]
        if not len(X):
            continue
        r = np.cross(-n, S.UP)
        z = (X @ n).mean(1)
        for q in np.unique(np.round(z, 2)):
            Y = X[np.abs(z - q) < 0.011]
            u, y = Y @ r, Y[..., 1]
            if np.ptp(u) > 0.3 and np.ptp(y) > 0.3:
                out.append((r * u.min() + S.UP * y.min() + n * float((Y @ n).max()), r, n, float(np.ptp(u)), float(np.ptp(y))))
    return out


def standing(t, centre, gf):
    """The height a front stands at: its foot, or the pavement at the upper end where the street climbs along it (the foot runs into the paving there)."""
    m = t["T"].reshape(-1, 3)
    u = m @ t["right"]
    e = np.array([m[u.argmin()] + t["right"] * np.ptp(u) * k + t["n"] * 0.4 for k in np.linspace(0, 1, 9)]) + centre
    h = np.asarray(gf.height(e[:, 0], e[:, 2]), float) - centre[1]
    foot = float(m[:, 1].min())
    return max([foot, *(x for x in h if np.isfinite(x) and foot < x < foot + 0.25 * np.ptp(u) + 0.3)])           # no street is steeper than 1 in 4


def check(block, frontage=F.FRONT, near=None):
    near = near or ROOT / f"assets/city/near/{block}.glb"
    L, centre = things(block, frontage, near)
    own, others = S.surroundings(block, walls, centre)
    if near.exists():
        own = walls(near)
    T = [own, others] + [t["T"] for t in L]
    tags = np.concatenate([np.full(len(x), k - 2) for k, x in enumerate(T)])       # -2: this block, -1: next block, 0...: the things
    sp = S.Space(np.concatenate(T), tags)
    name = lambda g: "building" if g == -2 else "next block" if g == -1 else f"{L[g]['kind']} {L[g]['owner']}"
    out, gf = [], GroundFacts()
    for i, t in enumerate(L):
        if t["kind"] == "bracket":                                               # it joins a sign and its wall
            continue
        stands = t["kind"] in ("front", "frame", "goods", "TODO shopfronts", "TODO doors")
        mates = [g for g, x in enumerate(L) if x["owner"] == t["owner"] and {x["kind"], t["kind"]} in ({"front", "frame"}, {"goods"}, {"frame"})]      # a window in its frame, goods in a heap
        c = [g for g in sp.crosses(t["T"], t["right"], t["n"], skip=i, foot=standing(t, centre, gf) if stands else None) if g not in mates and (g < 0 or L[g]["kind"] != "bracket")]
        mates += [i] + [g for g, x in enumerate(L) if x["kind"] in ("bracket", "goods")]                                                             # goods stand before a shop
        h, who = max([sp.hidden(*f, ahead=0.6 if t["hangs"] else S.AHEAD, skip=mates) for f in t["faces"]] or [(0.0, [])], key=lambda x: x[0])
        if c or h > HIDDEN:
            m = {}
            for g, k in who:
                m[g] = m.get(g, 0) + k
            out.append({"kind": t["kind"], "owner": t["owner"], "crosses": [name(g) for g in c], "hidden": round(h, 2) if h > HIDDEN else 0.0,
                        "by": name(max(m, key=m.get)) if m and h > HIDDEN else "", "at": (t["T"].reshape(-1, 3).mean(0) + centre).round(1).tolist()})
    return out, L


def small(block, near, high=5.5):
    """What still stands out from the walls of the shop storey: (side, from, to, bottom, top, how far). At a joint it may be the house next door."""
    import street_level
    c = np.array(street_level.B.placements.manifest(block)["center"], float)
    T, out = walls(near) + c, []
    for f in integrity.frames(block):
        X = T[np.linalg.norm(T.mean(1) - (f["o"] + f["right"] * f["w"] / 2), axis=1) < f["w"] / 2 + 25]
        for s, m, base, Z, u0, u1, y0, y1 in street_level.small_things(X, f, high):
            if y1 > high - 0.1:                                            # it goes on above: the floors over the shops
                continue
            out.append((f["id"], *(round(float(v), 2) for v in (u0, u1, y0, y1, np.median((Z[s] - base[s])[m])))))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block")
    ap.add_argument("--frontage", type=Path, default=F.FRONT)
    ap.add_argument("--near", type=Path)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    bad, L = check(a.block, a.frontage, a.near)
    kinds = sorted({t["kind"] for t in L})
    print(f"{a.block}: {len(L)} pieces, {sum(bool(b['crosses']) for b in bad)} cut through something, {sum(b['hidden'] > 0 for b in bad)} hidden")
    for k in kinds:
        m = [b for b in bad if b["kind"] == k]
        print(f"  {k:18} {sum(t['kind'] == k for t in L):4} pieces  {sum(bool(b['crosses']) for b in m):3} cross  {sum(b['hidden'] > 0 for b in m):3} hidden")
    if a.list:
        for b in bad:
            print(f"  {b['kind']} {b['owner']} at {b['at']}: " + "; ".join(([f"cuts {', '.join(b['crosses'][:4])}"] if b["crosses"] else []) + ([f"{b['hidden']:.0%} hidden by {b['by']}"] if b["hidden"] else [])))
    near = a.near or ROOT / f"assets/city/near/{a.block}.glb"
    if near.exists():
        rest = small(a.block, near)
        print(f"  {len(rest)} small things stand out from the shop storey and are no sign or ad")
        if a.list:
            print(*(f"    {r[0]} {r[1]}-{r[2]} m along, {r[3]}-{r[4]} m up, {r[5]} m out" for r in rest), sep="\n")
    sys.exit(bool(bad))
