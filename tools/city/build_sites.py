#!/usr/bin/env python3
"""Hong Kong building sites for empty lots (the 'under construction' protocol, layer L1b).

Input: tools/source/city/sites/<block>.json, the decision for each lot that find_empty_lots.py reports.
Output: assets/city/sites/<block>.glb and <block>_collision.json, picked up by assemble_city.gd.

  stage "hoarded"  cleared lot: covered walkway and hoarding on every street side and lorry gates
  stage "rising"   the same, plus a concrete frame wrapped in green netting to "height" (m); use it only when a photo or
                   the map shows the building going up

Sizes come from Buildings Department PNAP APP-23 (rev. 04/2025). Nothing stands within 0.5 m of a carriageway.
No tower cranes, even where the real site has one (owner, 2026-12-22): the lots are kept free for game content.
usage: build_sites.py block_i_j [...] [--check]"""
import argparse, json, math, struct, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
from find_empty_lots import GF, lots, pavement
OUT = ROOT / "assets/city/sites"
SRC = ROOT / "tools/source/city/sites"
CLEAR, DECK, SCREEN, BAY, PLINTH, ROAD_GAP = 2.3, 1.0, 1.1, 2.4, (1.3, 1.0, 0.25), 0.5
GATE_W, GATE_CLEAR = 7.2, 5.5
lin = lambda h: [round((int(h[k:k + 2], 16) / 255) ** 2.2, 4) for k in (1, 3, 5)] + [1.0]
STEEL, SHEET, PALE, CONC, NET, LAMP = map(lin, ("#a8675c", "#6b8378", "#b4c0c6", "#a5a39b", "#3f7a5c", "#f3f1e6"))


class Mesh:
    def __init__(self, c): self.p, self.n, self.c, self.o = [], [], [], np.array(c, float)
    def quad(self, a, b, c, d, col, both=False):
        a, b, c, d = (np.array(q, float) for q in (a, b, c, d)); n = np.cross(b - a, d - a); n /= max(np.linalg.norm(n), 1e-9)
        for q, m in (((a, b, c, a, c, d), n),) + ((((a, c, b, a, d, c), -n),) if both else ()):
            self.p += [v - self.o for v in q]; self.n += [m] * 6; self.c += [col] * 6
    def bar(self, a, b, w, h, col, up=(0, 1, 0)):
        """Box from a to b, w across and h deep."""
        a, b = np.array(a, float), np.array(b, float); d = b - a; L = np.linalg.norm(d)
        if L < 1e-6: return
        d /= L; up = np.array(up, float)
        if abs(d @ up) > 0.95: up = np.array([1.0, 0, 0])
        s = np.cross(d, up); s /= np.linalg.norm(s); u = np.cross(s, d); s, u = s * w / 2, u * h / 2
        A, B = [a - s - u, a + s - u, a + s + u, a - s + u], [b - s - u, b + s - u, b + s + u, b - s + u]
        for k in range(4): self.quad(A[k], B[k], B[(k + 1) % 4], A[(k + 1) % 4], col)
        self.quad(*A, col); self.quad(*B[::-1], col)
    def sheet(self, a, b, y0, y1, n, col, alt=None):
        """Corrugated sheet from a to b (xz), ribs 0.3 m apart; one panel in seven is a paler patch."""
        a, b, n = (np.array(q, float) for q in (a, b, n)); L = np.hypot(*(b - a)); k = max(2, round(L / 0.15)); t = np.linspace(0, 1, k + 1)
        P = [a + (b - a) * q + n * (0.02 if m % 2 else 0) for m, q in enumerate(t)]
        for m, (p, q) in enumerate(zip(P, P[1:])):
            w = alt if alt is not None and int(t[m] * L / 1.05) % 7 == 3 else col
            self.quad((p[0], y0, p[1]), (q[0], y0, q[1]), (q[0], y1, q[1]), (p[0], y1, p[1]), w, both=True)


def runs(ring, pav):
    """Straight street frontages of the lot: [(a, b, outward)] in xz, 3 m or longer."""
    p = Polygon(ring); r = np.array(p.exterior.coords); near = pav.buffer(0.7); out = []
    for a, b in zip(r, r[1:]):
        L = np.hypot(*(b - a))
        if L < 0.4: continue
        d = (b - a) / L; n = np.array([-d[1], d[0]])
        if p.contains(Point((a + b) / 2 + n * 0.05)): n = -n
        if LineString([a, b]).intersection(near).length < 0.6 * L: continue
        if out and np.hypot(*(out[-1][1] - a)) < 0.5 and out[-1][2] @ n > 0.985: out[-1] = [out[-1][0], b, out[-1][2]]
        else: out.append([a, b, n])
    if len(out) > 1 and np.hypot(*(out[-1][1] - out[0][0])) < 0.5 and out[-1][2] @ out[0][2] > 0.985: out[0][0] = out.pop()[0]
    res = []
    for a, b, n in out:
        d = (b - a) / np.hypot(*(b - a)); m = np.array([-d[1], d[0]]); m = m if m @ n > 0 else -m
        if np.hypot(*(b - a)) >= 3: res.append((a, b, m))
    return res


side = lambda n: ("E" if n[0] > 0 else "W") if abs(n[0]) > abs(n[1]) else ("S" if n[1] > 0 else "N")
hgt = lambda q: float(GF.height([q[0]], [q[1]])[0])


def road_room(a, b, n):
    """Clear distance from the hoarding line to the carriageway along the run."""
    t = np.linspace(0.02, 0.98, 25)[:, None]; s = np.arange(0.3, 8.0, 0.1)
    P = (a + (b - a) * t)[:, None] + n * s[None, :, None]; c = np.asarray(GF.cls(P[..., 0].ravel(), P[..., 1].ravel())).reshape(P.shape[:2])
    hit = np.isin(c, (1, 6)); return float(min(s[h.argmax()] if h.any() else 8.0 for h in hit))


def frontage(M, col, a, b, n, gates, name):
    L = np.hypot(*(b - a)); d = (b - a) / L; width = min(2.4, road_room(a, b, n) - ROAD_GAP - 0.15)
    walkway = width >= 1.3
    if L < GATE_W + 1: gates = min(gates, 1)
    at = [(L * (g + 1) / (gates + 1) - min(GATE_W, L - 0.6) / 2, min(GATE_W, L - 0.6)) for g in range(gates)]
    cuts = [0.0] + [v for s, w in at for v in (s, s + w)] + [L]
    q = lambda u, o=0.0: a + d * u + n * o
    top = max(hgt(q(u, 0.3)) for u in np.linspace(0, L, 12))
    y3 = lambda p, y: (p[0], y, p[1])
    wall = lambda u0, u1, o0, o1, y0, y1: col.append({"building": name, "ring": [[round(float(v), 3) for v in q(*c)] for c in ((u0, o0), (u1, o0), (u1, o1), (u0, o1))], "y0": round(y0, 3), "y1": round(y1, 3)})
    for k in range(0, len(cuts) - 1, 2):                                    # hoarding and covered walkway between the gates
        u0, u1 = cuts[k], cuts[k + 1]
        if u1 - u0 < 0.8: continue
        lo, m = min(hgt(q(u, 0.3)) for u in (u0, (u0 + u1) / 2, u1)), max(1, math.ceil((u1 - u0 - 0.2) / BAY))
        y1, y2 = top + CLEAR, top + CLEAR + DECK
        M.sheet(q(u0), q(u1), lo - 0.1, y2 - 0.1 if walkway else top + 2.4, n, SHEET, PALE); wall(u0, u1, -0.1, 0.1, lo - 0.1, y2)
        posts = np.linspace(u0 + 0.1, u1 - 0.1, m + 1)
        for u in posts:
            for o in (0.2, width) if walkway else (0.12,):
                g = hgt(q(u, o)); M.bar(y3(q(u, o), g - 0.05), y3(q(u, o), y2 if walkway else top + 2.4), 0.15, 0.15, STEEL)
            if walkway:
                for y in (y1 + 0.08, y2 - 0.08): M.bar(y3(q(u, 0.1), y), y3(q(u, width), y), 0.12, 0.16, STEEL)
        if not walkway: continue
        for u in posts:                                                     # plinths stay 1.1 m apart so people can step through
            u_ = min(max(u, u0 + PLINTH[0] / 2), u1 - PLINTH[0] / 2); g = hgt(q(u_, width))
            M.bar(y3(q(u_ - PLINTH[0] / 2, width), g + PLINTH[1] / 2 - 0.05), y3(q(u_ + PLINTH[0] / 2, width), g + PLINTH[1] / 2 - 0.05), PLINTH[2], PLINTH[1] + 0.1, CONC)
            wall(u_ - PLINTH[0] / 2, u_ + PLINTH[0] / 2, width - 0.13, width + 0.13, g - 0.05, y2)
        for y in (y1, y2): M.bar(y3(q(u0, width / 2 + 0.05), y + 0.02), y3(q(u1, width / 2 + 0.05), y + 0.02), width + 0.1, 0.05, STEEL)
        for y in (y1 + 0.08, y2 - 0.08): M.bar(y3(q(u0, width), y), y3(q(u1, width), y), 0.1, 0.18, STEEL)
        M.sheet(q(u0, width + 0.1), q(u1, width + 0.1), y2 - 0.15, y2 + SCREEN, n, STEEL)
        for u in (posts[:-1] + posts[1:]) / 2: M.bar(y3(q(u - 0.3, width / 2), y1 - 0.06), y3(q(u + 0.3, width / 2), y1 - 0.06), 0.08, 0.06, LAMP)
    for s, w in at:                                                         # lorry gate under a high gantry
        w_ = width if walkway else 0.5; y = top + GATE_CLEAR; g = min(hgt(q(s, 0.3)), hgt(q(s + w, 0.3)))
        for u in (s, s + w):
            for o in (0.2, w_):
                M.bar(y3(q(u, o), hgt(q(u, o)) - 0.05), y3(q(u, o), y), 0.2, 0.2, STEEL)
            M.bar(y3(q(u, 0.1), y - 0.1), y3(q(u, w_), y - 0.1), 0.2, 0.25, STEEL)
        M.bar(y3(q(s, w_ / 2 + 0.05), y + 0.05), y3(q(s + w, w_ / 2 + 0.05), y + 0.05), w_ + 0.2, 0.06, STEEL)
        M.sheet(q(s, w_ + 0.1), q(s + w, w_ + 0.1), y - 0.25, y + SCREEN, n, STEEL)
        leaves = max(2, round(w / 1.8))
        for i in range(leaves):
            u0, u1 = s + 0.15 + (w - 0.3) * i / leaves, s + 0.15 + (w - 0.3) * (i + 1) / leaves
            M.sheet(q(u0 + 0.03), q(u1 - 0.03), g + 0.08, g + 2.5, n, SHEET)
            for yy in (g + 0.1, g + 2.48): M.bar(y3(q(u0, 0.06), yy), y3(q(u1, 0.06), yy), 0.06, 0.08, STEEL)
        wall(s, s + w, -0.1, 0.1, g - 0.1, g + 2.6)
        for u in (s, s + w): wall(u - 0.12, u + 0.12, w_ - 0.12, w_ + 0.12, g - 0.1, y)
    return {"side": side(n), "length": round(L, 1), "walkway": round(width, 2) if walkway else 0, "gates": len(at), "road_room": round(road_room(a, b, n), 2)}


def rising(M, p, g, height):
    core = p.buffer(-1.2, join_style=2); core = max(getattr(core, "geoms", [core]), key=lambda q: q.area); r = np.array(core.simplify(0.4).exterior.coords)
    if Polygon(r).exterior.is_ccw: r = r[::-1]
    for y in np.arange(0, height - 1.5, 3.2):
        for a, b in zip(r, r[1:]): M.quad((a[0], g + y + 3.0, a[1]), (b[0], g + y + 3.0, b[1]), (b[0], g + y + 3.2, b[1]), (a[0], g + y + 3.2, a[1]), CONC, both=True)
    s = Polygon(r).buffer(0.8, join_style=2); s = np.array(s.exterior.coords)
    for a, b in zip(s, s[1:]):
        if np.hypot(*(b - a)) > 0.3:
            n = np.array([-(b - a)[1], (b - a)[0]]) / np.hypot(*(b - a)); M.sheet(a, b, g + 4.8, g + height + 1.1, n, NET)


def build(block, write=True):
    spec = json.loads((SRC / f"{block}.json").read_text()); found = {r["lot"]: r for r in lots(block)}
    centre = json.loads((ROOT / f"assets/city/frontage/{block}_shells.json").read_text())["center"]
    M, col, rep = Mesh(centre), [], []; g_, t_ = pavement()
    for s in spec["lots"]:
        if s["lot"] not in found: sys.exit(f'{block} {s["lot"]}: find_empty_lots.py no longer reports this lot')
        if s["decision"] != "construction": continue
        p = Polygon(found[s["lot"]]["ring"]); pav = unary_union([g_[k] for k in t_.query(p.buffer(5))]); used = {}
        R = sorted(runs(p.exterior.coords, pav), key=lambda r: -np.hypot(*(r[1] - r[0])))
        for a, b, n in R:
            k = side(n); gates = s.get("gates", {}).get(k, 0) if k not in used else 0; used[k] = 1
            rep.append({"lot": s["lot"]} | frontage(M, col, a, b, n, gates, s["lot"]))
        c = p.representative_point(); g = hgt((c.x, c.y))
        if s["stage"] == "rising": rising(M, p, g, s["height"])
    P, N, C = (np.array(v, np.float32) for v in (M.p, M.n, M.c))
    if write:
        OUT.mkdir(parents=True, exist_ok=True); glb(OUT / f"{block}.glb", P, N, C)
        (OUT / f"{block}_collision.json").write_text(json.dumps({"block": block, "pieces": col}) + "\n")
    return rep, P, N, col, centre


def glb(path, P, N, C):
    A, inv = np.unique(np.hstack([P, N, C]).round(4), axis=0, return_inverse=True); p, n, c = (np.ascontiguousarray(a.astype(np.float32)) for a in np.split(A, [3, 6], 1)); i = inv.reshape(-1).astype(np.uint32)
    blobs = [p.tobytes(), n.tobytes(), c.tobytes(), i.tobytes()]; v, off = [], 0
    for b in blobs: v.append({"buffer": 0, "byteOffset": off, "byteLength": len(b)}); off += len(b)
    ac = lambda k, t, m, ct=5126, **e: {"bufferView": k, "componentType": ct, "count": m, "type": t} | e
    doc = {"asset": {"version": "2.0", "generator": "tools/city/build_sites.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "Site", "mesh": 0}],
           "meshes": [{"name": "Site", "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2}, "indices": 3, "material": 0}]}],
           "materials": [{"name": "SitePaint", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.8}}],
           "accessors": [ac(0, "VEC3", len(p), min=p.min(0).tolist(), max=p.max(0).tolist()), ac(1, "VEC3", len(p)), ac(2, "VEC4", len(p)), ac(3, "SCALAR", len(i), 5125)], "bufferViews": v, "buffers": [{"byteLength": off}]}
    js = json.dumps(doc, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + off) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", off, 0x004E4942) + b"".join(blobs))


def check(block):
    rep, P, N, col, c = build(block, False); W = P + np.array(c); ok = True
    T = P.reshape(-1, 3, 3); n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); bad = int(((n * N.reshape(-1, 3, 3)[:, 0]).sum(1) < 0).sum())
    h, cl, kd = (np.asarray(f(W[:, 0], W[:, 2])) for f in (GF.height, GF.cls, lambda x, z: GF._lookup(x, z, "kerb_dist", nearest=False)))
    low = (W[:, 1] - h) < 5.0; over = int((low & np.isin(cl, (1, 6))).sum()); near = float(np.nanmin(kd[low])) if low.any() else 9
    pc = np.array([q for r in col for q in r["ring"]]); cc = int(np.isin(np.asarray(GF.cls(pc[:, 0], pc[:, 1])), (1, 6)).sum())
    lost = [r["lot"] for r in lots(block) if r["kind"] != "open_space" and r["kind"] != "street" and r["lot"] not in {s["lot"] for s in json.loads((SRC / f"{block}.json").read_text())["lots"]}]
    for t, good, d in (("every empty lot has a decision", not lost, lost or "all decided"), ("triangles face the way their normals say", bad == 0, f"{bad} wrong"),
                       ("nothing below 5 m stands over a road", over == 0, f"{over} points; nearest {near:.2f} m from the kerb"), ("0.5 m clear of the carriageway", near >= 0.45, f"{near:.2f} m"),
                       ("collision stays off the road", cc == 0, f"{len(col)} pieces"), ("budget 15,000 triangles", len(T) <= 15000, f"{len(T)} triangles")):
        ok &= good; print("PASS" if good else "FAIL", f" {t}: {d}")
    print(f"{block}: " + ("all checks passed" if ok else "CHECKS FAILED")); return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("blocks", nargs="+"); ap.add_argument("--check", action="store_true"); a = ap.parse_args(); good = True
    for b in a.blocks:
        for r in build(b)[0]: print(b, r)
        if a.check: good &= check(b)
    sys.exit(0 if good else 1)
