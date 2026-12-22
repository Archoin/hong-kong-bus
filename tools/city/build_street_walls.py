#!/usr/bin/env python3
"""Rough stone walls that hold up a street (layer L1c).

The ground tiles face a level drop with a plain slab; where a photo shows a wall standing above the road, it is built here.
Input: tools/source/city/walls/<block>.json. "from" and "to" are two points near the wall; "side" points from the road to the wall.
The wall follows the surveyed carriageway edge between them, stands THICK behind it, rises "parapet" m above the road and goes
down to the lower of the road and the ground behind it. Its line and foot are measured; the photo answers only "is there one?".
Output: assets/city/walls/<block>.glb and <block>_collision.json, picked up by assemble_city.gd.
usage: build_street_walls.py block_i_j [...] [--out DIR] [--check]"""
import argparse, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
from build_sites import glb
from ground_facts import GroundFacts
from placements import manifest
SRC, OUT = ROOT / "tools/source/city/walls", ROOT / "assets/city/walls"
THICK, STEP, GAP, ROUGH = 0.45, 0.25, 0.05, 0.07
STONE = np.array([[0.150, 0.122, 0.090], [0.180, 0.148, 0.110], [0.125, 0.102, 0.077], [0.205, 0.172, 0.132], [0.118, 0.112, 0.078]])
GF = GroundFacts()


def smooth(v, m):
    k = min(m, (len(v) - 1) // 2) or 1
    return np.convolve(np.pad(v, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), "valid")


def line(w):
    """Road-side face of the wall every STEP m: xz points, unit normals away from the road, top and foot heights."""
    a, b, n = (np.array(w[k], float) for k in ("from", "to", "side"))
    L = np.hypot(*(b - a)); t = (b - a) / L; m = np.array([-t[1], t[0]]); m = m if m @ n > 0 else -m
    s = np.arange(0, L + STEP / 2, STEP); o = np.arange(-6, 6.01, 0.1)
    G = a + s[:, None, None] * t + o[None, :, None] * m
    road = np.asarray(GF.cls(G[..., 0].ravel(), G[..., 1].ravel())).reshape(G.shape[:2]) == 1
    if not road.any(1).all(): sys.exit(f"{w['id']}: no carriageway within 6 m of part of the line")
    edge = np.array([o[np.flatnonzero(r)[-1]] for r in road])
    e = smooth(edge, 8); e += max(0.0, (edge - e).max()) + GAP                    # smooth, and nowhere inside the road
    P = a + s[:, None] * t + e[:, None] * m
    d = np.gradient(P, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]; N = np.stack([-d[:, 1], d[:, 0]], 1); N *= np.sign(N @ m)[:, None]
    h = lambda q: np.asarray(GF.height(q[:, 0], q[:, 1]), float)
    ry = smooth(h(P - N * 0.6), 8); back = h(P + N * (THICK + 0.6))
    return P, N, ry + w["parapet"], np.minimum(ry, back) - 0.3, ry


def build(block, out):
    spec = json.loads((SRC / f"{block}.json").read_text())
    c = np.array(manifest(block)["center"], float); V, NN, CC, col, rep = [], [], [], [], []
    for w in spec["walls"]:
        P, N, top, foot, ry = line(w); rng = np.random.default_rng(7)
        rows = int(np.ceil((top - foot).max() / STEP)); n = len(P)
        f = np.linspace(0, 1, rows + 1)
        jag = smooth(rng.uniform(-0.09, 0.09, n), 1)                               # an uneven top, as rough masonry has
        def face(off, sign):
            Y = foot[:, None] + f[None] * (top + jag - foot)[:, None]
            D = off + sign * rng.uniform(0, ROUGH, Y.shape)                         # stones stand back from the face, never out over the road
            return np.stack([P[:, None, 0] + N[:, None, 0] * D, Y, P[:, None, 1] + N[:, None, 1] * D], -1)
        front, rear = face(0.0, 1), face(THICK, -1)
        def grid(A, want, stone):
            for k in range(A.shape[0] - 1):
                for r in range(A.shape[1] - 1):
                    q = [A[k, r], A[k + 1, r], A[k + 1, r + 1], A[k, r + 1]]
                    tone = STONE[int(stone[k // 2, (r + (k // 2) % 2) // 2])] * rng.uniform(0.85, 1.15)
                    for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                        m = np.cross(tri[1] - tri[0], tri[2] - tri[0])
                        if m @ want[k] < 0: tri, m = tri[::-1], -m
                        V.extend(p - c for p in tri); NN.extend([m / np.linalg.norm(m)] * 3); CC.extend([[*tone, 1.0]] * 3)
        pick = lambda k, r: rng.choice(5, (k + 2, r + 2), p=[0.34, 0.28, 0.18, 0.12, 0.08])
        N3 = np.stack([N[:, 0], np.zeros(n), N[:, 1]], 1)
        grid(front, -N3, pick(n, rows)); grid(rear, N3, pick(n, rows))
        grid(np.stack([front[:, -1], rear[:, -1]], 1), np.tile([0, 1.0, 0], (n, 1)), pick(n, 2))
        for e, sg in ((0, -1), (-1, 1)):
            t = P[1] - P[0]; t = np.array([t[0], 0, t[1]]) * sg
            grid(np.stack([front[e], rear[e]], 0), t[None], pick(2, rows))
        for k in range(0, n - 1, 8):
            q = min(k + 8, n - 1); ring = [P[k], P[q], P[q] + N[q] * THICK, P[k] + N[k] * THICK]
            col.append({"building": w["id"], "ring": [[round(float(v), 3) for v in p] for p in ring], "y0": round(float(foot[k:q + 1].min()), 3), "y1": round(float(top[k:q + 1].max()), 3)})
        rep.append((w["id"], P, N, top, foot, ry))
    out.mkdir(parents=True, exist_ok=True); glb(out / f"{block}.glb", *(np.array(v, np.float32) for v in (V, NN, CC)))
    (out / f"{block}_collision.json").write_text(json.dumps({"block": block, "center": c.tolist(), "pieces": col}) + "\n")
    return rep, np.array(V) + c, col


def check(block, rep, V, col):
    from shapely.geometry import Polygon, shape
    ok = True
    def say(t, good, d):
        nonlocal ok; ok &= bool(good); print("PASS" if good else "FAIL", f" {t}: {d}")
    say("no part of a wall stands over the carriageway", (over := int((np.asarray(GF.cls(V[:, 0], V[:, 2])) == 1).sum())) == 0, f"{over} of {len(V)} corners")
    fp = [(r["id"], shape(r["footprint_geometry"]).buffer(0)) for r in manifest(block)["buildings"] if r.get("footprint_geometry")]
    for wid, P, N, top, foot, ry in rep:
        poly = Polygon([*P, *(P + N * THICK)[::-1]]); gap = np.asarray(GF.kerb_dist(P[:, 0], P[:, 1]), float)
        say(f"{wid} follows the road edge within 1 m", np.nanmax(gap) < 1.0, f"{np.nanmin(gap):.2f} to {np.nanmax(gap):.2f} m from it over {len(P) * STEP:.0f} m")
        say(f"{wid} stands clear of the buildings", (hit := sum(poly.intersection(g).area for _, g in fp)) < 0.5, f"{hit:.2f} m2 shared")
        say(f"{wid} foot is in the ground on both sides", (foot < ry).all(), f"wall {float((top - foot).min()):.1f} to {float((top - foot).max()):.1f} m high, {float((top - ry).mean()):.2f} m above the road")
    say("collision pieces", col, len(col)); print(f"{block}: " + ("all checks passed" if ok else "CHECKS FAILED")); return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blocks", nargs="+"); ap.add_argument("--out", type=Path, default=OUT); ap.add_argument("--check", action="store_true"); a = ap.parse_args(); good = True
    for b in a.blocks:
        r = build(b, a.out); print(f"{b}: {len(r[1]) // 3} triangles")
        if a.check: good &= check(b, *r)
    sys.exit(0 if good else 1)
