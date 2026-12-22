#!/usr/bin/env python3
"""Yellow road paint for the stage 1 ground tiles, from the Transport Department's surveyed markings.

Replaces the street kit's yellow lines, which were offset from OpenStreetMap kerbs and run over the new pavements in pieces.
Input: tools/source/city/csdi/td_road_markings_city.json (fetch_road_markings.py). Output: assets/city/ground/paint/<tile>_paint.glb.

  RM1040  double yellow line, no stopping at any time      two stripes
  RM1041  single yellow line, no stopping at the times shown   one stripe
  yellow box, crossing stripes                                 as drawn
Codes read off photos, not the manual: Mapillary, kaartcam, 2017-04-11, north_01 and fwd_03, Des Voeux Road West at Wilmer
Street. Stripe and gap widths are estimates from the same photos; check them against TPDM volume 3 when we have it.

Lines are joined end to end, corners rounded where the survey has a bend, then draped on the ground every 0.5 m.
White markings and lettering are in the same file but not drawn yet: their dash lengths need the manual.
usage: build_road_paint.py <tile> [...] | --all   [--check]"""
import argparse, json, math, struct, sys
from functools import lru_cache
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import linemerge, polygonize, unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
from ground_facts import GroundFacts, tile_rect
OUT = ROOT / "assets/city/ground/paint"
STRIPE, GAP, BOX_LINE, LIFT, STEP = 0.10, 0.10, 0.15, 0.03, 0.5
YELLOW = [0.88, 0.62, 0.045, 1.0]      # linear; worn thermoplastic, not lamp yellow
GF = GroundFacts()


@lru_cache(None)
def data():
    return json.loads((ROOT / "tools/source/city/csdi/td_road_markings_city.json").read_text())


def smooth(p, closed=False):
    """Round the bends: Chaikin cuts, at most 0.6 m from a corner, only where the line turns 4 to 75 degrees."""
    p = np.asarray(p, float)
    for _ in range(4):
        if len(p) < 3:
            break
        out = [p[0]]
        for a, b, c in zip(p, p[1:], p[2:]):
            u, v = b - a, c - b
            lu, lv = np.hypot(*u), np.hypot(*v)
            t = math.degrees(abs(math.atan2(u[0] * v[1] - u[1] * v[0], u @ v))) if lu * lv else 0
            if 4 < t < 75:
                r = min(0.6, lu / 4), min(0.6, lv / 4)
                out += [b - u / lu * r[0], b + v / lv * r[1]]
            else:
                out.append(b)
        p = np.array(out + [p[-1]])
    return p


def joined(rows):
    parts = [LineString(l) for r in rows if r["level"] in (None, "") for l in r["lines"] if len(l) > 1 and LineString(l).length > 0.05]
    m = linemerge(MultiLineString([shapely.set_precision(q, 0.02) for q in parts if not shapely.set_precision(q, 0.02).is_empty])) if parts else MultiLineString()
    return [g for g in getattr(m, "geoms", [m]) if g.length > 0.05]


def stripes(line, offs, width):
    """Quads along a line at sideways offsets, mitred at the bends."""
    p = smooth(line.coords)
    g = LineString(p); n = max(1, math.ceil(g.length / STEP))
    at = np.unique(np.r_[np.linspace(0, g.length, n + 1), [g.project(shapely.Point(q)) for q in p]].round(3))
    at = at[np.r_[True, np.diff(at) > 0.02]]
    q = np.array([g.interpolate(d).coords[0] for d in at])
    if len(q) < 2:
        return []
    d = np.diff(q, axis=0); d /= np.maximum(np.hypot(*d.T)[:, None], 1e-9)
    nrm = np.c_[-d[:, 1], d[:, 0]]
    a, b = np.vstack([nrm[:1], nrm]), np.vstack([nrm, nrm[-1:]])
    m = a + b; m /= np.maximum(np.hypot(*m.T)[:, None], 1e-6)
    m /= np.clip((m * b).sum(1), 0.5, 1)[:, None]
    out = []
    for o in offs:
        L, R = q + m * (o + width / 2), q + m * (o - width / 2)
        out += [np.array([L[k], L[k + 1], R[k + 1], R[k]]) for k in range(len(q) - 1)]
    return out


def quads():
    """Every yellow quad in the city once, [4 x 2 arrays]."""
    D, out = data(), []
    for code, offs in (("RM1040", ((STRIPE + GAP) / 2, -(STRIPE + GAP) / 2)), ("RM1041", (0.0,))):
        for g in joined([r for r in D["restriction"] if r["code"] == code]):
            out += stripes(g, offs if g.length > 1.2 else (0.0,), STRIPE)      # the short ticks that close a line are single
    for r in D["yellow_box"]:
        if r["level"] in (None, ""):
            for l in r["lines"]:
                if len(l) > 1 and LineString(l).length > 0.05:
                    g = LineString(l); p = np.array(g.coords)
                    for a, b in zip(p, p[1:]):
                        n = max(1, math.ceil(np.hypot(*(b - a)) / STEP)); s = np.linspace(a, b, n + 1); u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
                        w = np.array([-u[1], u[0]]) * BOX_LINE / 2
                        out += [np.array([s[k] + w, s[k + 1] + w, s[k + 1] - w, s[k] - w]) for k in range(n)]
    bars = unary_union([LineString(l) for r in D["crossing"] if r["level"] in (None, "") for l in r["lines"] if len(l) > 1])
    for poly in polygonize(shapely.set_precision(bars, 0.02)):
        q = poly.minimum_rotated_rectangle
        if q.geom_type != "Polygon" or not 0.3 < poly.area < 8 or poly.area < 0.85 * q.area:
            continue
        c = np.array(q.exterior.coords[:4])
        if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])):
            c = np.roll(c, -1, 0)
        if np.hypot(*(c[2] - c[1])) > 1.0:                                      # the gap between two bars, or a refuge
            continue
        s = np.array([(1 - u) * ((1 - v) * c[0] + v * c[3]) + u * ((1 - v) * c[1] + v * c[2]) for u in (0.05, 0.35, 0.65, 0.95) for v in (0.1, 0.5, 0.9)])
        if not np.isin(GF.cls(s[:, 0], s[:, 1]), (1, 6)).mean() > 0.75:         # our kerb stands where this bar was painted
            continue
        n = max(1, math.ceil(np.hypot(*(c[1] - c[0])) / STEP)); A, B = np.linspace(c[0], c[1], n + 1), np.linspace(c[3], c[2], n + 1)
        out += [np.array([A[k], A[k + 1], B[k + 1], B[k]]) for k in range(n)]
    return out


@lru_cache(None)
def by_tile():
    q = np.array(quads()); m = q.mean(1); t = {}
    for k, (i, j) in enumerate(np.floor(m / 100).astype(int)):
        t.setdefault(f"block_{i}_{j}", []).append(k)
    return q, t


def build(tile, write=True):
    q, t = by_tile()
    if tile not in t:
        return None
    v = q[t[tile]]
    x, z = v[..., 0].ravel(), v[..., 1].ravel()
    y, c = np.asarray(GF.height(x, z)).reshape(-1, 4), np.asarray(GF.cls(x, z)).reshape(-1, 4)
    road = np.isin(c, (1, 6)).sum(1) >= 2                                       # paint belongs on a road: never up a kerb or on a lawn
    ok = road & np.isfinite(y).all(1) & (np.ptp(y, axis=1) < 0.25)
    # a corner standing on the kerb would lift the stripe: use the road side's height
    yy = np.where(np.isin(c, (1, 6)), y, np.nan)[ok]
    fill = np.nanmin(yy, axis=1, keepdims=True)
    yy = np.where(np.isfinite(yy), yy, fill)
    n = int(ok.sum())
    if not n:
        return None
    p = np.stack([v[ok][..., 0], yy + LIFT, v[ok][..., 1]], -1).astype(np.float32).reshape(-1, 3)
    i = (np.arange(n)[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).astype(np.uint32)
    a, b, d = (p[i[:, k]] for k in range(3))
    flip = np.cross(b - a, d - a)[:, 1] < 0
    i[flip] = i[flip][:, [0, 2, 1, 0, 3, 2]]
    if write:
        glb(OUT / f"{tile}_paint.glb", p, i.ravel())
    return {"tile": tile, "quads": n, "dropped": int((~ok).sum()), "off_road": int((~road).sum())}


def glb(path, p, idx):
    nrm = np.tile(np.float32([0, 1, 0]), (len(p), 1)); blobs = [p.tobytes(), nrm.tobytes(), idx.tobytes()]; views, off = [], 0
    for b in blobs:
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(b)}); off += len(b)
    doc = {"asset": {"version": "2.0", "generator": "tools/city/build_road_paint.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "RoadPaint", "mesh": 0}],
           "meshes": [{"name": "RoadPaint", "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": 0}]}],
           "materials": [{"name": "YellowPaint", "pbrMetallicRoughness": {"baseColorFactor": YELLOW, "metallicFactor": 0, "roughnessFactor": 0.75}}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(p), "type": "VEC3", "min": p.min(0).tolist(), "max": p.max(0).tolist()},
                         {"bufferView": 1, "componentType": 5126, "count": len(p), "type": "VEC3"}, {"bufferView": 2, "componentType": 5125, "count": len(idx), "type": "SCALAR"}],
           "bufferViews": views, "buffers": [{"byteLength": off}]}
    js = json.dumps(doc, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + off) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", off, 0x004E4942) + b"".join(blobs))


def check():
    """The whole city: joined lines bend smoothly, and paint stays on the road."""
    worst, sharp, n = 0, 0, 0
    for code in ("RM1040", "RM1041"):
        for g in joined([r for r in data()["restriction"] if r["code"] == code]):
            p = smooth(g.coords); d = np.diff(p, axis=0); d = d[np.hypot(*d.T) > 1e-6]
            t = np.degrees(np.abs(np.arctan2(d[:-1, 0] * d[1:, 1] - d[:-1, 1] * d[1:, 0], (d[:-1] * d[1:]).sum(1))))
            n += len(t); sharp += int(((t > 20) & (t < 75)).sum()); worst = max(worst, float(t[t < 75].max()) if (t < 75).any() else 0)
    print(f"bends: {n} joints, {sharp} sharper than 20 degrees after rounding (worst {worst:.0f}; square ends are drawn that way in the survey)")
    r = [q for q in (build(t, False) for t in by_tile()[1] if (GF.tile(*map(int, t.split('_')[1:])) is not None)) if q]
    tot, off = sum(q["quads"] + q["dropped"] for q in r), sum(q["off_road"] for q in r)
    print(f"city: {len(r)} tiles, {tot} pieces, {off} ({off / tot:.1%}) fall off our roads and are left out")
    for q in sorted(r, key=lambda q: -q["off_road"])[:8]:
        print("  ", q)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tiles", nargs="*"); ap.add_argument("--all", action="store_true"); ap.add_argument("--check", action="store_true")
    a = ap.parse_args(); made = {}
    for t in (by_tile()[1] if a.all else a.tiles):
        r = build(t); print(r or f"{t}: no yellow paint"); made[t] = r["quads"] if r else 0
    if made:                                                                   # a tile listed with 0 has no yellow lines
        f = OUT / "index.json"; old = json.loads(f.read_text())["tiles"] if f.exists() else {}
        OUT.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps({"tiles": dict(sorted((old | made).items()))}, indent=1) + "\n")
    if a.check:
        check()
