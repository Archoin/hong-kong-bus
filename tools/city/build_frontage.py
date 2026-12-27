#!/usr/bin/env python3
"""Shopfront and sign layers for one block (docs/SHOPFRONT_LAYER_SPEC.md).

usage: .venv-city/bin/python tools/city/build_frontage.py <block> [--out DIR]

Reads   tools/source/city/frontage/<block>.json   (the census: bays along each socket's axis, never changed here)
        assets/city/frontage/<block>_sockets.json (where each street side is in the world)
        assets/city/blocks/<block>.glb            (the shell: how far each wall really stands out, and the signs the survey found)
        assets/city/near/<block>.glb              (the walls the game shows from close by, where the block has them: used in place of the shell)
Writes  <block>_shops.glb  fronts, awnings, doors, goods; one node per census bay (goods in their own node)
        <block>_signs.glb  fascia boards and blade signs
        <block>_shops_sheet.png / _shops_deep.png / _signs_sheet.png   texture sheets, beside the GLBs
        <block>_frontage.json   what was built and why (read by check_frontage.py)
Every front, board, awning, hanging sign and heap of goods goes where there is room for it (settle, free_space.py): it cuts through nothing and nothing
hides it. What fits nowhere is left out, with a note. overlaps.py tests the result.
and adds "shops" and "signs" to the block's entry in assets/city/city_index.json.
Same input, same output, byte for byte.

Layout of the shop sheet (ShopFront material, assets/shaders/shopfront.gdshader)
  sheet (base colour)  RGB = look, A = night glow. Each shop owns one row slot: the OPEN look, then the CLOSED look
                       (roller shutter) to its right. Vertex COLOR = (open hour / 24, close hour / 24, 0, 1),
                       UV2 = offset from the open look to the closed look.
  deep (emission map)  only for paper-theatre shops, rows at the top of the same layout, a shorter picture: the open
                       slot holds the back wall (A = where the glass is), the closed slot the cut-out layer (A = shape).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/city"))
import free_space as FS  # noqa: E402
import frontage_paint as P  # noqa: E402

CENSUS = ROOT / "tools/source/city/frontage"
FRONT = ROOT / "assets/city/frontage"
BLOCKS = ROOT / "assets/city/blocks"

PANEL = 0.045      # front panel stands this far in front of the wall, m (spec: 3 to 6 cm)
PIER = 0.07
PLINTH = 0.30
FASCIA_DEPTH = 0.25
SHEET_W = 4096
GOODS_CLEAR = 1.2
KERB_GAP = 0.3
MAX_PROJ = 1.0

MATS_SHOPS = ("ShopFront", "ShopProp")


def lin(h):
    c = np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def rgba(h, a=1.0):
    return np.r_[lin(h), a]


def hsh(*parts) -> int:
    return P.seed_of(*parts)


# --- geometry ------------------------------------------------------------------------------------------
class Mesh:
    def __init__(self):
        self.p, self.n, self.uv, self.uv2, self.c = [], [], [], [], []

    def add_tri(self, a, b, c, uv, uv2, col):
        n = np.cross(b - a, c - a)
        ln = np.linalg.norm(n)
        if ln < 1e-12:
            return
        n = n / ln
        for q, t in zip((a, b, c), uv):
            self.p.append(q); self.n.append(n); self.uv.append(t); self.uv2.append(uv2); self.c.append(col)

    def tris(self):
        return len(self.p) // 3


class Frame:
    """Local frame of a street side: u along the axis, v up from the pavement, w out of the wall."""

    def __init__(self, origin, axis, normal, y0):
        self.o, self.a, self.n, self.y0 = np.array(origin, float), np.array(axis, float), np.array(normal, float), y0
        self.up = np.array([0.0, 1.0, 0.0])

    def p(self, u, v, w):
        q = self.o + u * self.a + w * self.n
        q[1] = self.y0 + v
        return q


def quad(m, pts, uvs, uv2, col):
    m.add_tri(pts[0], pts[1], pts[2], (uvs[0], uvs[1], uvs[2]), uv2, col)
    m.add_tri(pts[0], pts[2], pts[3], (uvs[0], uvs[2], uvs[3]), uv2, col)


FACES = ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (3, 2, 6, 7), (0, 3, 7, 4), (1, 5, 6, 2))


def box_corners(c, ax, ay, az, h):
    out = []
    for sx, sy, sz in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)):
        out.append(c + ax * h[0] * sx + ay * h[1] * sy + az * h[2] * sz)
    return out


def obox(m, fr, c, ax, ay, az, h, col, skip_back=True, skip_bottom=True):
    """A box from centre, three axes and half sizes; faces against the wall or the ground are left out."""
    K = box_corners(c, ax, ay, az, h)
    for f in FACES:
        pts = [K[i] for i in f]
        nrm = np.cross(pts[1] - pts[0], pts[2] - pts[0])
        nrm /= np.linalg.norm(nrm) + 1e-12
        if np.dot(nrm, np.mean(pts, 0) - c) < 0:
            pts = pts[::-1]
            nrm = -nrm
        if skip_back and np.dot(nrm, -fr.n) > 0.95:
            continue
        if skip_bottom and nrm[1] < -0.95:
            continue
        quad(m, pts, [(0, 0)] * 4, (0, 0), col)


def abox(m, fr, u0, u1, v0, v1, w0, w1, col, **kw):
    c = fr.p((u0 + u1) / 2, (v0 + v1) / 2, (w0 + w1) / 2)
    obox(m, fr, c, fr.a, fr.up, fr.n, ((u1 - u0) / 2, (v1 - v0) / 2, (w1 - w0) / 2), col, **kw)


def line_box(m, fr, u0, u1, w_a, v_a, w_b, v_b, t, col):
    """A bar leaning in the (w, v) plane from (w_a, v_a) to (w_b, v_b), thickness t, spanning u0..u1."""
    d = fr.n * (w_b - w_a) + fr.up * (v_b - v_a)
    ln = np.linalg.norm(d)
    d = d / ln
    perp = np.cross(fr.a, d)
    c = fr.p((u0 + u1) / 2, (v_a + v_b) / 2, (w_a + w_b) / 2)
    obox(m, fr, c, fr.a, d, perp, ((u1 - u0) / 2, ln / 2, t / 2), col, skip_back=False, skip_bottom=False)


def prism8(m, fr, cu, w, v0, v1, r, col):
    ring = [(cu + r * math.cos(k * math.pi / 4 + .39), w + r * math.sin(k * math.pi / 4 + .39)) for k in range(8)]
    for k in range(8):
        a, b = ring[k], ring[(k + 1) % 8]
        # seen from outside, a to b runs counter-clockwise in (u, w): outward normal is (dw, -du)... build then orient
        pts = [fr.p(a[0], v0, a[1]), fr.p(b[0], v0, b[1]), fr.p(b[0], v1, b[1]), fr.p(a[0], v1, a[1])]
        nrm = np.cross(pts[1] - pts[0], pts[3] - pts[0])
        mid = fr.p((a[0] + b[0]) / 2, (v0 + v1) / 2, (a[1] + b[1]) / 2) - fr.p(cu, (v0 + v1) / 2, w)
        if np.dot(nrm, mid) < 0:
            pts = pts[::-1]
        quad(m, pts, [(0, 0)] * 4, (0, 0), col)
    top = fr.p(cu, v1, w)
    for k in range(8):
        a, b = ring[k], ring[(k + 1) % 8]
        pa, pb = fr.p(a[0], v1, a[1]), fr.p(b[0], v1, b[1])
        if np.cross(pa - top, pb - top)[1] < 0:
            pa, pb = pb, pa
        m.add_tri(top, pa, pb, [(0, 0)] * 3, (0, 0), col)


# --- GLB in and out ------------------------------------------------------------------------------------
def read_glb(path):
    """One entry per bay part and material; merged meshes are split again with the "parts" list write_glb leaves in the node."""
    b = Path(path).read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    doc = json.loads(b[20:20 + n])
    off = 20 + n + 8
    bin_ = b[off:]
    out = []
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            def acc(i):
                a = doc["accessors"][i]
                bv = doc["bufferViews"][a["bufferView"]]
                dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
                k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
                v = np.frombuffer(bin_, dt, a["count"] * k, bv["byteOffset"] + a.get("byteOffset", 0)).reshape(a["count"], k)
                return v / 65535 if a.get("normalized") else v
            pos = acc(prim["attributes"]["POSITION"]).astype(float)
            idx = acc(prim["indices"]).reshape(-1)
            whole = {"node": node.get("name", ""), "material": doc["materials"][prim["material"]]["name"], "pos": pos, "idx": idx,
                     "extras": node.get("extras", {}), "uv": acc(prim["attributes"]["TEXCOORD_0"]).astype(float),
                     "color": acc(prim["attributes"]["COLOR_0"]).astype(float), "uv2": acc(prim["attributes"]["TEXCOORD_1"]).astype(float)}
            parts = whole["extras"].get("parts", {}).get(whole["material"])
            for name, v0, v1, i0, i1 in parts or [(whole["node"], 0, len(pos), 0, len(idx))]:
                out.append(whole | {"node": name, "idx": idx[i0:i1] - v0} | {k: whole[k][v0:v1] for k in ("pos", "uv", "color", "uv2")})
    return out


def shell_triangles(block, base=BLOCKS):
    f = base / f"{block}.glb"
    if not f.exists():
        return np.zeros((0, 3, 3))
    T = [p["pos"][p["idx"]].reshape(-1, 3, 3) for p in read_glb(f)]
    return np.concatenate(T) if T else np.zeros((0, 3, 3))


def ray_hits(tris, origins, d):
    """Distance along d from each origin to the first triangle it meets (inf if none). Moeller-Trumbore."""
    if len(tris) and len(origins):                         # nothing further off than 8 m matters to any caller
        o = np.array(origins, float)
        lo, hi = np.minimum(o.min(0), (o + 8 * np.asarray(d)).min(0)), np.maximum(o.max(0), (o + 8 * np.asarray(d)).max(0))
        tris = tris[np.all((tris.min(1) <= hi) & (tris.max(1) >= lo), axis=1)]
    if not len(tris):
        return np.full(len(origins), np.inf)
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    e1, e2 = v1 - v0, v2 - v0
    pv = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, pv)
    ok = np.abs(det) > 1e-9
    out = np.full(len(origins), np.inf)
    for k, o in enumerate(origins):
        t = o - v0
        u = np.einsum("ij,ij->i", t, pv) / np.where(ok, det, 1)
        q = np.cross(t, e1)
        v = (q @ d) / np.where(ok, det, 1)
        s = np.einsum("ij,ij->i", e2, q) / np.where(ok, det, 1)
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (s > 1e-6)
        if hit.any():
            out[k] = s[hit].min()
    return out


def write_glb(path: Path, groups, mats, images, generator="tools/city/build_frontage.py"):
    """groups: {node name: [(part name, {material name: Mesh}, extras)]}. A group becomes one mesh with one surface per material, so a
    block costs a handful of draw calls; the node's "parts" list says which vertices and indices belong to which bay. mats: {name: {"base": image index or None, "emissive": idx or None, "double": bool}}."""
    chunks, views, accs, meshes, gnodes, size = [], [], [], [], [], 0
    mat_names = sorted(mats)

    def acc(a, typ, comp=5126, bounds=False):
        nonlocal size
        b = a.tobytes()
        b += b"\0" * (-len(b) % 4)
        views.append({"buffer": 0, "byteOffset": size, "byteLength": len(b), "target": 34963 if typ == "SCALAR" else 34962})
        chunks.append(b)
        size += len(b)
        e = {"bufferView": len(views) - 1, "componentType": comp, "count": len(a), "type": typ}
        if bounds:
            e |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
        accs.append(e)
        return len(accs) - 1

    for name, nodes in groups.items():
        prims, where = [], {}
        for mn in mat_names:
            As, invs, nv, ni = [], [], 0, 0
            for part, meshes_, _ in nodes:
                m = meshes_.get(mn)
                if m is None or not m.p:
                    continue
                A = np.hstack([np.array(c, np.float32).reshape(len(c), -1) for c in (m.p, m.n, m.uv, m.uv2, m.c)]).round(5)
                A, inv = np.unique(A, axis=0, return_inverse=True)
                inv = inv.reshape(-1)
                where.setdefault(mn, []).append([part, nv, nv + len(A), ni, ni + len(inv)])
                As.append(A)
                invs.append(inv + nv)
                nv, ni = nv + len(A), ni + len(inv)
            if not As:
                continue
            A, inv = np.vstack(As), np.concatenate(invs)
            p, n, uv, uv2, c = (np.ascontiguousarray(x.astype(np.float32)) for x in np.split(A, [3, 6, 8, 10], 1))
            n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
            prims.append({"attributes": {"POSITION": acc(p, "VEC3", bounds=True), "NORMAL": acc(n, "VEC3"), "TEXCOORD_0": acc(uv, "VEC2"),
                                         "TEXCOORD_1": acc(uv2, "VEC2"), "COLOR_0": acc(c, "VEC4")},
                          "indices": acc(inv.reshape(-1).astype(np.uint32), "SCALAR", 5125), "material": mat_names.index(mn)})
        if not prims:
            continue
        meshes.append({"name": name, "primitives": prims})
        gnodes.append({"name": name, "mesh": len(meshes) - 1, "extras": {"parts": where}})
    gmats, textures = [], []
    for mn in mat_names:
        d = mats[mn]
        pbr = {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.9}
        gm = {"name": mn, "pbrMetallicRoughness": pbr, "alphaMode": "OPAQUE", "doubleSided": bool(d.get("double"))}
        if d.get("base") is not None:
            pbr["baseColorTexture"] = {"index": d["base"]}
        if d.get("emissive") is not None:
            gm["emissiveTexture"] = {"index": d["emissive"]}
            gm["emissiveFactor"] = [1, 1, 1]
        gmats.append(gm)
    root = {"name": "Frontage", "children": list(range(1, len(gnodes) + 1))}
    doc = {"asset": {"version": "2.0", "generator": generator}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [root] + gnodes,
           "meshes": meshes, "materials": gmats, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": size}]}
    if images:
        doc["images"] = [{"uri": u} for u in images]
        doc["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
        doc["textures"] = [{"source": i, "sampler": 0} for i in range(len(images))]
    js = json.dumps(doc, separators=(",", ":"), sort_keys=True).encode()
    js += b" " * (-len(js) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + size) + struct.pack("<II", len(js), 0x4E4F534A) + js
                     + struct.pack("<II", size, 0x004E4942) + b"".join(chunks))


def glow_store(im):
    """Glow is kept as 16 + 239 * glow so that no pixel is fully transparent (importers may rewrite those)."""
    a = np.asarray(im).copy()
    a[..., 3] = (16 + a[..., 3].astype(np.uint32) * 239 // 255).astype(np.uint8)
    return Image.fromarray(a, "RGBA")


# --- sheets --------------------------------------------------------------------------------------------
def pad_edge(im: Image.Image, pad: int, transparent=False):
    a = np.asarray(im)
    if transparent:
        out = np.zeros((a.shape[0] + 2 * pad, a.shape[1] + 2 * pad, 4), np.uint8)
        out[pad:-pad, pad:-pad] = a
        return Image.fromarray(out, "RGBA")
    return Image.fromarray(np.pad(a, ((pad, pad), (pad, pad), (0, 0)), mode="edge"), "RGBA")


def pack(items, width, gap=0):
    """Shelf packing, tallest first (keeping the given order inside equal heights). items: {key: (w, h)} including margins.
    Returns {key: (x, y)}, sheet height."""
    order = sorted(items, key=lambda k: (-items[k][1], str(k)))
    x = y = rowh = 0
    pos = {}
    for k in order:
        w, h = items[k]
        if x + w > width:
            x, y, rowh = 0, y + rowh + gap, 0
        pos[k] = (x, y)
        x += w + gap
        rowh = max(rowh, h)
    return pos, y + rowh


# --- planning ------------------------------------------------------------------------------------------
def column_info(sock, u0, u1):
    b = sock["bays"]
    cols = [i for i in range(len(b) - 1) if min(u1, b[i + 1]) - max(u0, b[i]) > 0.05] or [min(len(b) - 2, max(0, int(np.searchsorted(b, (u0 + u1) / 2) - 1)))]
    return min(sock["z_base"][i] for i in cols), min(sock["kerb_dist"][i] for i in cols)


def assign_styles(shops):
    counts = {s: 0 for s in P.STYLES}
    prev = {}
    for sh in shops:
        allowed = P.TRADES[sh["trade"]]["styles"]
        forbid = prev.get(sh["side_key"])
        cands = [s for s in allowed if s != forbid] or list(allowed)
        mn = min(counts.values())
        ok = [s for s in cands if counts[s] <= mn + 1]
        pick = ok[0] if ok else min(cands, key=lambda s: counts[s])
        sh["style"] = pick
        counts[pick] += 1
        prev[sh["side_key"]] = pick
    return counts


# --- survey boxes -------------------------------------------------------------------------------------------
STEP = 0.05                  # ray grid, m
BLADE_MAX_W, BLADE_MIN_H, BLADE_MAX_H, BLADE_MIN_D = 0.45, 0.3, 2.0, 0.3
AC_MIN_W, AC_MAX_W, AC_MIN_H, AC_MAX_H = 0.3, 1.6, 0.2, 0.85
FRONT_MIN, FRONT_MAX = 0.15, 2.0


def side_arrays(tris, sock, centre, w_cap):
    """Shell triangles of one street side in its own frame: u along the axis, w out of the wall, y world height (block-local)."""
    o = np.array(sock["origin"], float) - centre
    a, n = np.array(sock["axis"], float), np.array(sock["normal"], float)
    P_ = tris - np.array([o[0], 0, o[2]])
    return (P_[..., 0] * a[0] + P_[..., 2] * a[2], P_[..., 0] * n[0] + P_[..., 2] * n[2], P_[..., 1])


def depth_map(U, W, Y, u_lo, u_hi, y_lo, y_hi, w_cap):
    """For each 5 cm cell of the street side, the w of the first surface met by a ray travelling from the street towards the wall
    (the largest w below w_cap). -9 where nothing is met. Triangles are rasterised in the (u, y) plane."""
    keep = (U.max(1) > u_lo - 0.1) & (U.min(1) < u_hi + 0.1) & (W.min(1) < w_cap) & (W.max(1) > -1.5) & (Y.max(1) > y_lo) & (Y.min(1) < y_hi)
    U, W, Y = U[keep], W[keep], Y[keep]
    nu, ny = int(np.ceil((u_hi - u_lo) / STEP)), int(np.ceil((y_hi - y_lo) / STEP))
    D = np.full((nu, ny), -9.0)
    uc, yc = u_lo + (np.arange(nu) + .5) * STEP, y_lo + (np.arange(ny) + .5) * STEP
    for k in range(len(U)):
        u, w, y = U[k], W[k], Y[k]
        den = (y[1] - y[2]) * (u[0] - u[2]) + (u[2] - u[1]) * (y[0] - y[2])
        if abs(den) < 1e-9:
            continue
        i0, i1 = max(0, int((u.min() - u_lo) / STEP)), min(nu, int((u.max() - u_lo) / STEP) + 2)
        j0, j1 = max(0, int((y.min() - y_lo) / STEP)), min(ny, int((y.max() - y_lo) / STEP) + 2)
        if i1 <= i0 or j1 <= j0:
            continue
        gu, gy = np.meshgrid(uc[i0:i1], yc[j0:j1], indexing="ij")
        l1 = ((y[1] - y[2]) * (gu - u[2]) + (u[2] - u[1]) * (gy - y[2])) / den
        l2 = ((y[2] - y[0]) * (gu - u[2]) + (u[0] - u[2]) * (gy - y[2])) / den
        l3 = 1 - l1 - l2
        ww = l1 * w[0] + l2 * w[1] + l3 * w[2]
        m = (l1 >= 0) & (l2 >= 0) & (l3 >= 0) & (ww <= w_cap)
        if m.any():
            D[i0:i1, j0:j1] = np.where(m, np.maximum(D[i0:i1, j0:j1], ww), D[i0:i1, j0:j1])
    return uc, yc, D


def survey_boxes(tris, sock, centre, bays):
    """Regions 0.15 to 2 m in front of the wall, from 2.2 m over the pavement up to the ledge above, found with a 5 cm grid of rays from
    the street. Each is split by shape: 'blade' (thin, upright: a projecting sign), 'ac' (a small block: an air conditioner) or
    'large' (neither: left alone and listed). Extents are refined from the triangles that make the region. Returns dicts in the side frame
    (u along the axis, v above that bay's pavement, w from the socket plane)."""
    bs = bays
    u_lo, u_hi = bs[0]["from"], bs[-1]["to"]
    nu = int(np.ceil((u_hi - u_lo) / STEP))
    uc = u_lo + (np.arange(nu) + .5) * STEP
    cols = lambda key: np.array([next((b[key] for b in bs if b["from"] <= u < b["to"]), bs[-1][key]) for u in uc])
    wp_u, g_u, h_u = cols("wp"), cols("y0") - centre[1], cols("H")
    U, W, Y = side_arrays(tris, sock, centre, None)
    y_lo, y_hi = float((g_u + 2.2).min()) - 0.1, float((g_u + h_u).max() + 0.7)
    wcap = float(wp_u.max()) + FRONT_MAX + 0.2
    _, yc, D = depth_map(U, W, Y, u_lo, u_hi, y_lo, y_hi, wcap)
    rel = D - wp_u[:, None]
    v = yc[None, :] - g_u[:, None]
    mask = (rel >= FRONT_MIN) & (rel <= FRONT_MAX) & (v >= 2.2) & (v <= h_u[:, None] + 0.6)
    lab = np.full(D.shape, -1)
    comps = []
    for i in range(D.shape[0]):
        for j in range(D.shape[1]):
            if mask[i, j] and lab[i, j] < 0:
                c, st, cells = len(comps), [(i, j)], []
                lab[i, j] = c
                while st:
                    p_, q_ = st.pop()
                    cells.append((p_, q_))
                    for dp, dq in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        r_, s_ = p_ + dp, q_ + dq
                        if 0 <= r_ < D.shape[0] and 0 <= s_ < D.shape[1] and mask[r_, s_] and lab[r_, s_] < 0 and abs(D[r_, s_] - D[p_, q_]) < 0.12:
                            lab[r_, s_] = c
                            st.append((r_, s_))
                comps.append(cells)
    out = []
    for cells in comps:
        if len(cells) < 8:
            continue
        ii, jj = np.array([c[0] for c in cells]), np.array([c[1] for c in cells])
        cu0, cu1 = u_lo + ii.min() * STEP, u_lo + (ii.max() + 1) * STEP
        cy0, cy1 = yc[jj.min()] - STEP / 2, yc[jj.max()] + STEP / 2
        wmin, wmax = float(D[ii, jj].min()), float(D[ii, jj].max())
        # the real extents: triangles lying inside the region's window whose front reaches the region
        sel = (U.min(1) >= cu0 - 0.06) & (U.max(1) <= cu1 + 0.06) & (Y.min(1) >= cy0 - 0.06) & (Y.max(1) <= cy1 + 0.06) & (W.max(1) >= wmin - 0.03) & (W.max(1) <= wmax + 0.03)
        if sel.sum() >= 2:
            cu0, cu1 = max(cu0 - 0.06, float(U[sel].min())), min(cu1 + 0.06, float(U[sel].max()))
            cy0, cy1 = max(cy0 - 0.06, float(Y[sel].min())), min(cy1 + 0.06, float(Y[sel].max()))
        mid = (cu0 + cu1) / 2
        bay = next((b for b in bs if b["from"] <= mid < b["to"]), bs[-1])
        g = bay["y0"] - centre[1]
        wp = bay["wp"]
        wu, hh, dd = cu1 - cu0, cy1 - cy0, wmax - wp
        reason = ""
        if wmax - wmin > 0.15 and wu < 0.6 and 0.5 <= hh <= 1.3:
            kind, reason = "large", "curved front (%.2f m of depth change): a round part, not a box" % (wmax - wmin)
        elif wu < BLADE_MAX_W and BLADE_MIN_H <= hh <= BLADE_MAX_H and dd >= BLADE_MIN_D:
            kind = "blade"
        elif AC_MIN_W <= wu <= AC_MAX_W and AC_MIN_H <= hh <= AC_MAX_H and FRONT_MIN <= dd <= 0.9:
            kind = "ac"
        else:
            kind = "large"
            reason = ("wider than a sign or an air conditioner" if wu > AC_MAX_W else "taller than a sign" if hh > BLADE_MAX_H else
                      "shallow ledge or canopy slab" if dd < BLADE_MIN_D else "not a sign or an air conditioner by shape")
        out.append({"kind": kind, "bay": bay["id"], "bay_kind": bay["kind"], "u": [round(cu0, 3), round(cu1, 3)], "v": [round(cy0 - g, 3), round(cy1 - g, 3)],
                    "w": [round(wp, 3), round(wmax, 3)], "size_m": [round(wu, 2), round(hh, 2), round(dd, 2)], "cells": len(cells), "reason": reason})
    return out


DEFAULT_SIGN = {
    "dried_seafood": [("#b3282c", "#f4ead2"), ("#7d2226", "#d8b04a"), ("#e6e4e0", "#b3282c"), ("#24382f", "#d8b04a")],
    "herbs": [("#5d4034", "#c9a24a"), ("#0b6e4f", "#fff3c4"), ("#e6e4e0", "#8a2a2a")],
    "exchange": [("#151c28", "#ffd84d"), ("#c81e24", "#ffe57a")],
    "tea": [("#3a2a22", "#d8b04a"), ("#79312a", "#f0e0b8")],
    "grocery": [("#e8b318", "#a81818"), ("#e6e4e0", "#1c5c9a")],
    "fruit": [("#2f7a3a", "#fff2c0"), ("#e8b318", "#a81818")],
    "bank": [("#8e8f9c", "#e8d9a0")],
}


def load_census(block, socks):
    """The census with its bays in metres from today's socket origins. Each side keeps the plan point it was measured from
    ("origin"), so a rebuilt shell whose socket starts elsewhere does not slide the shops along the wall."""
    census = json.loads((CENSUS / f"{block}.json").read_text())
    for key, side in census["sides"].items():
        s = socks[key]
        dx, dz = side["origin"][0] - s["origin"][0], side["origin"][1] - s["origin"][2]
        shift = round(dx * s["axis"][0] + dz * s["axis"][2], 2)
        assert abs(dx * s["normal"][0] + dz * s["normal"][2]) < 3 and abs(shift) < 5, f"{key}: the socket moved too far from where the census was measured"
        if abs(shift) >= 0.05:
            for b in side["bays"]:
                b["from"], b["to"] = round(b["from"] + shift, 2), round(b["to"] + shift, 2)
    return census


def plan(block):
    socks = {s["socket_id"]: s for s in json.loads((FRONT / f"{block}_sockets.json").read_text())["sockets"]}
    census = load_census(block, socks)
    shells = json.loads((FRONT / f"{block}_shells.json").read_text())
    centre = np.array(shells["center"], float)
    shell, near = shell_triangles(block), (ROOT / f"assets/city/near/{block}.glb")
    tris = near_walls(near) if near.exists() else shell
    bays, used = [], {}
    for side_key in sorted(census["sides"]):
        side = census["sides"][side_key]
        sock = socks[side_key]
        o = np.array(sock["origin"], float) - centre
        a, n = np.array(sock["axis"], float), np.array(sock["normal"], float)
        for i, b in enumerate(side["bays"]):
            u0, u1 = b["from"], b["to"]
            y0, kerb = column_info(sock, u0, u1)
            fr = Frame([o[0], 0, o[2]], a, n, y0 - centre[1])
            H = sock["shop_top"] - y0
            bay = {"side_key": side_key, "idx": i, "kind": b["kind"], "from": u0, "to": u1, "census": b, "y0": y0, "kerb": kerb, "H": H,
                   "fr": fr, "sock": sock, "trade": b.get("trade"), "confidence": side.get("confidence"),
                   "id": f"{side_key.replace(':', '_')}_{i:02d}", "notes": []}
            # how far the real wall stands from the socket plane, from rays into the shell over the bay
            wp, found = 0.0, False
            if len(tris):
                us = np.linspace(u0 + 0.15, u1 - 0.15, 5)
                vs = (0.4, 0.9, 1.4)   # low: a ledge or canopy above is not the wall
                org = [fr.p(u, v, 1.2) for u in us for v in vs]
                dist = ray_hits(tris, org, -n)
                ws = 1.2 - dist[np.isfinite(dist)]
                ws = ws[(ws > -0.8) & (ws < 1.0)]
                if len(ws):
                    wp, found = float(ws.max()), True
            bay["wp"], bay["wall_found"] = round(wp, 3), found
            bay["canopy"] = None
            if b["kind"] == "shop" and len(tris):
                # a surveyed canopy or ledge in front of the sign band (shell geometry the fascia would sit inside)
                us = np.linspace(u0 + 0.2, u1 - 0.2, 5)
                vs = np.arange(1.9, 4.3, 0.12)
                org = [fr.p(u, v, wp + 0.01) for u in us for v in vs]
                dist = ray_hits(tris, org, n)
                hit = np.isfinite(dist) & (dist < 1.6)
                low = (ray_hits(tris, [fr.p(u, 0.8, wp + 0.01) for u in us], n) < 1.6).repeat(len(vs))   # a wall step reaches the ground
                hit &= ~low
                if hit.mean() >= 0.12:
                    hv = np.array([v for u in us for v in vs])[hit]
                    bay["canopy"] = {"v0": round(float(hv.min() - 0.06), 3), "v1": round(float(hv.max() + 0.06), 3),
                                     "w": round(wp + 0.01 + float(dist[hit].max()), 3)}
            if not found:
                bay["notes"].append("no shell wall found behind the bay: front stands on the socket plane")
            bays.append(bay)
    sides = {}
    for b in bays:
        sides.setdefault(b["side_key"], []).append(b)
    for b in bays:
        b["beam"] = beam_in_front(b, tris) if b["kind"] == "shop" and len(tris) else None
    survey = []
    for sk, bs in sides.items():
        if len(tris):
            survey += [dict(s, side=sk) for s in survey_boxes(shell, socks[sk], centre, bs)]
    for b in bays:
        b["survey"] = [s for s in survey if s["bay"] == b["id"]]
        b["ac"] = [s for s in b["survey"] if s["kind"] == "ac"]
    # a survey blade in a bay that is not a shop belongs to the nearest shop on that side
    shops_by_side = {sk: [b for b in bs if b["kind"] == "shop"] for sk, bs in sides.items()}
    for s in survey:
        bb = next(b for b in bays if b["id"] == s["bay"])
        own = None
        if bb["kind"] == "shop":
            own = bb
        elif shops_by_side[s["side"]]:
            mid = sum(s["u"]) / 2
            own = min(shops_by_side[s["side"]], key=lambda q: abs((q["from"] + q["to"]) / 2 - mid))
        s["owner"] = own["id"] if own else None
    for b in bays:
        b["svb"] = [s for s in survey if s["owner"] == b["id"] and s["kind"] == "blade"]
    shops = [b for b in bays if b["kind"] == "shop"]
    counts = assign_styles(shops)
    pool = P.names_for(block)
    for sh in shops:
        t = sh["trade"]
        zh, en = pool[t].pop(0)
        sh["name"] = (zh, en)
        sh["same_as"] = sh["census"].get("same_as")
        base_o, base_c = P.TRADES[t]["hours"]
        off = (-1.0, -0.5, 0.0, 0.25, 0.5)[hsh(sh["id"], "hours") % 5]
        sh["hours"] = [round(base_o + off * 0.5, 2), round(base_c + off, 2)]
        c = sh["census"]
        sg = c.get("sign")
        if sg:
            sh["sign"] = {"board": sg["board"], "text": sg["text"], "height": sg["height"], "invented": False}
        else:
            pal = DEFAULT_SIGN.get(t, DEFAULT_SIGN["dried_seafood"])
            bd, tx = pal[hsh(sh["id"], "sign") % len(pal)]
            sh["sign"] = {"board": bd, "text": tx, "height": 1.0, "invented": True}
            sh["notes"].append("census has no sign: fascia colours invented")
        gag = hsh(sh["id"], "gag")
        sh["gag"] = gag % 4 if (c.get("shutter") or gag % 5 == 0) else None
        sh["grille"] = t in ("bank", "exchange")
    # One shop with fronts in several bays (round a corner, or a wide bank): one name and one set of hours.
    ref = {f"{s['side_key']}/{s['idx']}": s for s in shops}
    for sh in shops:
        if sh["same_as"]:
            sh["name"], sh["hours"] = ref[sh["same_as"]]["name"], ref[sh["same_as"]]["hours"]
    settle(block, bays, tris, centre, near.exists())
    return census, bays, shops, counts, centre


def near_walls(path):
    import overlaps
    return overlaps.walls(path)


def signs_of_survey(b, bays):
    """The projecting signs the survey found that belong to shop b, in b's own heights: [(from, to, bottom, top, out from, out to)].
    The survey cuts one thick sign into slices; a block over 0.7 m thick is no sign but the end of a canopy or board."""
    groups = []
    for q in bays:
        dy = q["y0"] - b["y0"]
        for sv in sorted((s for s in q["survey"] if s["kind"] == "blade" and s["owner"] == b["id"]), key=lambda s: s["u"][0]):
            c = [*sv["u"], sv["v"][0] + dy, sv["v"][1] + dy, *sv["w"]]
            g = next((g for g in groups if c[0] - g[1] < 0.06 and abs(g[2] - c[2]) < 0.05 and abs(g[3] - c[3]) < 0.05), None)
            if g:
                g[1], g[5] = max(g[1], c[1]), max(g[5], c[5])
            else:
                groups.append(c)
    return [g for g in groups if g[1] - g[0] <= 0.7 and g[3] - g[2] >= 0.5]


def settle(block, bays, tris, centre, detailed):
    """Finds each piece its place, the most important first: fronts and name boards, then hanging signs, awnings, goods. Every place that is tried is
    tested against the building, the next blocks and all that is placed already (free_space.Space). Leaves in every bay
      lay    from, to, w (the front's plane), dims, board (from, to, back, face), signs, awning, goods
    detailed: the walls are those of assets/city/near, without the survey's boxes for signs; else a sign is art around such a box."""
    own, others = FS.surroundings(block, lambda f: near_walls(f), centre)
    todo = todo_triangles(block)
    sp = FS.Space(np.concatenate([tris, others, todo]), np.r_[np.full(len(tris), -2), np.full(len(others), -1), np.full(len(todo), -3)])
    boxed = [-4]                                            # what a front may cut through if there is no other way (see below)
    if not detailed:                                        # art goes round the survey's boxes for signs and air conditioners: nothing else may stand there
        for q in bays:
            for sv in q["survey"]:
                if sv["kind"] == "ac" or sv["kind"] == "blade" and sv["owner"]:
                    sp.add(FS.box(q["fr"].p(0, 0, 0), q["fr"].a, q["fr"].n, (sv["u"][0] - 0.02, sv["u"][1] + 0.02), (sv["v"][0] - 0.02, sv["v"][1] + 0.02), (q["wp"] - 0.01, sv["w"][1] + 0.02)), -4)
        lo, hi = (np.array([f(t.reshape(-1, 3), 0) for t in sp.new]).reshape(-1, 3) for f in (np.min, np.max))
        k = np.zeros(len(sp.T), bool)
        for a_, b_ in zip(lo, hi):                          # the box itself is under the art
            k |= np.all((sp.T.min(1) > a_ - 0.03) & (sp.T.max(1) < b_ + 0.03), axis=1)
        sp.tags = np.where(k, -4, sp.tags)

    def fits(fr, parts, faces, own_tag, foot=None, hide=0.03, but=()):
        """parts: boxes; faces: (from, to, bottom, top, out) that must be seen."""
        for q in parts:
            if len(sp.crosses(q, fr.a, fr.n, skip=(own_tag, *but), foot=foot)):
                return False
        return all(sp.hidden(fr.p(u0, v0, w), fr.a, fr.n, u1 - u0, v1 - v0, skip=(own_tag, GOODS_TAG, *but))[0] <= hide for u0, u1, v0, v1, w in faces)

    def solid(fr, u0, u1, v0, v1, w0, w1):
        return FS.box(fr.p(0, 0, 0), fr.a, fr.n, (u0, u1), (v0, v1), (w0, w1))
    order = sorted(range(len(bays)), key=lambda i: (bays[i]["kind"] != "shop", i))
    for i in order:
        b, tag = bays[i], i + 1
        fr, d, k = b["fr"], dims(b), b["kind"]
        b["lay"] = lay = {"from": b["from"], "to": b["to"], "w": b["wp"], "dims": d, "lift": 0.0, "signs": [], "awning": None, "goods": None, "how": []}
        det = b["census"].get("detail") if k == "wall" else None
        if k == "wall" and not det:
            continue
        # Where the pavement lies higher than the record says, the front starts there and not under it.
        low, _ = sp.view(fr.p(b["from"], 0.0, b["wp"] + 0.08), fr.a, fr.n, b["to"] - b["from"], 0.75, skip=())
        rows = low.mean(0) > 0.5
        lift = lay["lift"] = round(0.75 * (0.04 + 0.92 * (int(np.argmin(rows)) - 0.5) / (len(rows) - 1)), 2) if rows[:2].any() and not rows.all() and rows[1] else 0.0
        lift = lay["lift"] = lift if lift > 0.05 else 0.0
        if lift:
            d = {k_: v_ + lift if k_ in ("ft", "fb", "hd") else v_ for k_, v_ in d.items()}
            lay["dims"] = d
            lay["how"].append(f"starts {lift:.2f} m higher, on the pavement")
        foot = fr.y0 + lift
        top = d["fb"] if k == "shop" else d["hd"] + 0.3 if "hd" in d else 2.2
        # Between two pillars, or up to the wall of the house next door: the longest stretch that can be seen.
        W = b["to"] - b["from"]
        run = sp.open_run(fr.p(b["from"], 0.4, b["wp"] + 0.08), fr.a, fr.n, W, max(top, 2.2) - 0.5)
        spans = [(b["from"], b["to"])]
        if run and run[1] - run[0] < W - 0.05 and run[1] - run[0] >= min(1.0, 0.6 * W):
            spans.append((b["from"] + run[0], b["from"] + run[1]))
        least = min(0.9 if k != "shop" else 1.2, 0.5 * W)
        best = None
        for but, (s0, s1) in [((), x) for x in spans[::-1]] + ([(boxed, x) for x in spans[::-1]] if not detailed else []):
            if but and best:
                break
            for cut in ((0, 0), (0.05, 0.05), (0.15, 0), (0, 0.15), (0.15, 0.15), (0.3, 0), (0, 0.3), (0.3, 0.3), (0.5, 0), (0, 0.5), (0.5, 0.5), (0.8, 0), (0, 0.8), (1.2, 0), (0, 1.2)):
                u0, u1 = s0 + cut[0], s1 - cut[1]
                if u1 - u0 < least:
                    continue
                for out in (0, 0.04, 0.08, 0.12, 0.18, 0.25, 0.35, 0.5, 0.7):
                    w = b["wp"] + out
                    if b["kerb"] - w < 0.6 and out > 0.12:
                        break
                    got = try_front(b, d, fr, u0, u1, w, solid, lambda *x, but=but: fits(*x, but=but), tag, foot)
                    if got and but:
                        got["over"] = True
                    if got:
                        # what it costs: width that is lost, distance from the wall, height of the board that is lost, a board that hangs lower
                        cost = (W - (u1 - u0)) + 1.5 * out + 2 * got["lost"]
                        if best is None or cost < best[0] - 1e-9:
                            best = (cost, u0, u1, w, got)
                        break
                if best and best[0] <= cut[0] + cut[1] + W - (s1 - s0) + 1e-9:
                    break
        if best is None:
            lay["left_out"] = True
            lay["how"].append("left out: no place where it neither cuts through something nor is hidden")
            continue
        _, u0, u1, w, got = best
        lay.update({"from": round(u0, 3), "to": round(u1, 3), "w": round(w, 3), "dims": got["dims"], "board": got["board"]})
        if got.get("over"):
            lay["how"].append("a sign the survey found is part of the wall here and stands in the shop: it goes when the block gets detailed walls (build_near.py)")
        if u0 > b["from"] + 0.01 or u1 < b["to"] - 0.01:
            lay["how"].append(f"{u1 - u0:.2f} m of the bay's {W:.2f} m wide: something stands before or in the rest")
        if w > b["wp"] + 0.01:
            lay["how"].append(f"stands {w - b['wp']:.2f} m out, in front of what the wall has there")
        for q in got["parts"]:
            sp.add(q, tag)
    shown = []                                              # the faces of the hanging signs: what comes later may not hide them
    for i in order:                                         # hanging signs, once all fronts and boards have their place
        b, tag = bays[i], i + 1
        if b["kind"] != "shop" or b["lay"].get("left_out"):
            continue
        fr, lay = b["fr"], b["lay"]
        d, bd = lay["dims"], lay["board"]
        want = [(q, True) for q in signs_of_survey(b, bays)] if detailed else []
        bl = b["census"].get("blade")
        if bl and not b["svb"]:
            top = max(min(b["H"] - 0.05, 4.2), 3.65)
            want.append(((bl["at"] - 0.06, bl["at"] + 0.06, top - 1.25, top, b["wp"] + 0.3, b["wp"] + 0.9), False))
        for (p, q, v0, v1, w0, w1), surveyed in want:
            t, h, reach = min(max(q - p, 0.1), 0.3) / 2, min(v1 - v0, 2.0), min(max(w1 - w0, 0.45), 1.0)
            at, found = (p + q) / 2, None
            edge = [lay["from"] - t - 0.03, lay["to"] + t + 0.03, lay["from"] + t + 0.02, lay["to"] - t - 0.02]
            v0 = max(v0, 2.35)                              # over people's heads
            spots = [(at, v0)] if not lay["from"] + 0.35 < at < lay["to"] - 0.35 or v0 > d["ft"] else []      # not in the middle of a shop
            spots += [(u, v) for v in dict.fromkeys((v0, d["ft"] + 0.05, d["ft"] + 0.3, d["ft"] + 0.7)) if v >= 2.4 for u in sorted(edge, key=lambda e: abs(e - at))]
            spots += [(at, d["ft"] + 0.05), (at, d["ft"] + 0.3)]
            for u, v, h, reach in [(*q, h * k_, max(0.4, reach * k_)) for k_ in (1.0, 0.7, 0.5) for q in spots if abs(q[0] - at) < 3 and h * k_ >= 0.5]:
                hit = ray_hits(tris, [fr.p(u, v + f * h, 3.0) for f in (0.1, 0.5, 0.9)], -np.array(fr.n))
                wall = 3.0 - hit.min() if np.isfinite(hit).any() else None
                if wall is None or wall > 1.6:
                    continue
                for a in (wall + 0.1, max(wall, bd["face"]) + 0.08):
                    e = min(a + reach, b["kerb"] - KERB_GAP)
                    if e - a < 0.4:
                        continue
                    body = solid(fr, u - t, u + t, v, v + h, a, e)
                    if len(sp.crosses(body, fr.a, fr.n)):
                        continue
                    both = [(fr.p(u + s * t, v, a if np.cross(-(s * fr.a), FS.UP) @ fr.n > 0 else e), np.cross(-(s * fr.a), FS.UP), s * fr.a, e - a, h) for s in (1, -1)]
                    if any(sp.hidden(o_ - r_ * 0.04 - n_ * 0.015, r_, n_, w_ + 0.08, h_, ahead=0.65)[0] > 0.03 for o_, r_, n_, w_, h_ in both):      # and 4 cm round it; a wall flush with it counts
                        continue
                    n0 = len(sp.new)
                    sp.add(body, 1000 + tag)
                    if any(sp.hidden(fr.p(x["lay"]["board"]["from"], x["lay"]["dims"]["fb"], x["lay"]["board"]["face"]), x["fr"].a, x["fr"].n, x["lay"]["board"]["to"] - x["lay"]["board"]["from"], x["lay"]["dims"]["h"], skip=GOODS_TAG)[0] > 0.05
                           for x in bays if x["kind"] == "shop" and x["side_key"] == b["side_key"] and not x["lay"].get("left_out") and x["lay"]["from"] - 0.3 < u < x["lay"]["to"] + 0.3):
                        del sp.new[n0:], sp.new_tags[n0:]
                        continue
                    found = {"at": round(u, 3), "thick": round(2 * t, 3), "v": [round(v, 3), round(v + h, 3)], "w": [round(a, 3), round(e, 3)], "wall": round(wall, 3), "surveyed": surveyed}
                    break
                if found:
                    break
            if found:
                if abs(found["at"] - at) > 0.05 or abs(found["v"][0] - v0) > 0.05:
                    lay["how"].append(f"hanging sign moved {found['at'] - at:+.2f} m along and {found['v'][0] - v0:+.2f} m up, to where there is room")
                lay["signs"].append(found)
                shown += both
            else:
                lay["how"].append("hanging sign left out: no room for it")
    for i in order:
        b, tag = bays[i], i + 1
        aw = b["census"].get("awning")
        if b["kind"] != "shop" or b["lay"].get("left_out") or not aw:
            continue
        fr, lay = b["fr"], b["lay"]
        d, base = lay["dims"], lay["board"]["back"] if b["canopy"] else lay["w"]
        room = b["kerb"] - base - KERB_GAP
        for depth in (1.0, 0.8, 0.6, 0.45, 0.3):
            depth = min(aw["depth"], MAX_PROJ if not b["canopy"] else MAX_PROJ + 0.5, room) * depth
            if depth < 0.3:
                break
            for up in (0.0, 0.1, 0.2, 0.35):
                for rise in (0.35, 0.22):
                    for cut in (0.0, 0.05, 0.2):
                        lo = d["ft"] + 0.25 + up                        # its valance hangs 0.22 m and ends above the board
                        u0, u1 = lay["from"] + cut, lay["to"] - cut
                        m = Mesh()
                        build_awning(m, fr, u0, u1, base, depth, lo + rise, lo, aw["colour"], None)
                        if lay["awning"] or len(sp.crosses(np.array(m.p).reshape(-1, 3, 3), fr.a, fr.n)):
                            continue
                        n0 = len(sp.new)
                        sp.add(np.array(m.p).reshape(-1, 3, 3), 2000 + tag)
                        if any(sp.hidden(*face, ahead=0.6)[0] > 0.05 for face in shown):
                            del sp.new[n0:], sp.new_tags[n0:]
                            continue
                        lay["awning"] = {"from": u0, "to": u1, "w": base, "depth": depth, "hi": lo + rise, "lo": lo}
        if not lay["awning"]:
            lay["how"].append("awning left out: no room for it")
    for i in order:
        b, tag = bays[i], i + 1
        if b["kind"] == "shop" and not b["lay"].get("left_out") and b["census"].get("goods"):
            fr, lay = b["fr"], b["lay"]
            wa = lay["w"] + 0.14
            for depth in (0.75, 0.6, 0.5, 0.4):
                if depth <= b["kerb"] - GOODS_CLEAR - wa and not len(sp.crosses(solid(fr, lay["from"] + 0.05, lay["to"] - 0.05, 0.05, 1.2, wa, wa + depth), fr.a, fr.n, foot=fr.y0)):
                    lay["goods"] = depth
                    sp.add(solid(fr, lay["from"] + 0.05, lay["to"] - 0.05, 0.05, 1.2, wa, wa + depth), GOODS_TAG)
                    break


GOODS_TAG = 9000


def todo_triangles(block):
    """The "TODO: ..." panels the block's detailed walls carry: they hold their place."""
    import overlaps
    f = ROOT / f"assets/city/near/{block}.glb"
    T = overlaps.level(f).get("TodoMark") if f.exists() else None
    return T[0].reshape(-1, 3, 3) if T is not None else np.zeros((0, 3, 3))


def try_front(b, d, fr, u0, u1, w, solid, fits, tag, foot):
    """A front (and a shop's name board over it) between u0 and u1 on the plane w: {parts, dims, board, lost}, or None if it does not fit there."""
    k, z = b["kind"], b["lay"]["lift"]
    if k != "shop":
        W = u1 - u0
        if k == "wall":
            pw, v0, h = detail_size(b, W)
            p = u0 + (W - pw) / 2
            parts, face, foot = [solid(fr, p - 0.08, p + pw + 0.08, v0 - 0.08, v0 + h + 0.08, w, w + PANEL)], (p, p + pw, v0, v0 + h, w + PANEL + 0.005), None
        else:
            parts, face = [solid(fr, u0, u1, z, d["hd"] + 0.3, w, w + 0.1)], (u0 + PIER, u1 - PIER, z + 0.12, d["hd"], w + 0.102)
        return {"parts": parts, "dims": d, "board": None, "lost": 0.0} if fits(fr, parts, [face], tag, foot) else None
    cn, kerb = b["canopy"], b["kerb"]
    for drop, cut in ((0, 1), (0.1, 1), (0, 0.85), (0.2, 1), (0.1, 0.85), (0.3, 0.85), (0, 0.7), (0.2, 0.7), (0.4, 0.7), (0.6, 0.7), (0.3, 0.55), (0.6, 0.55), (0.9, 0.55)):
        h = max(0.45, d["h"] * cut)
        ft = d["ft"] - drop
        fb = ft - h
        if fb < z + 2.1:
            continue
        depth = min(FASCIA_DEPTH, max(0.06, kerb - w - (0.5 if fb < 2.3 else KERB_GAP)))
        ways = [(w, max(w + depth, d.get("front", 0)))]
        if cn and cn["w"] > w:
            ways.insert(0, (cn["w"], cn["w"] + 0.05))
        ways += [(w, w + x) for x in (0.12, 0.35, 0.5, 0.7) if x < kerb - w - KERB_GAP]
        front = solid(fr, u0, u1, z, fb, w, w + PANEL + 0.03)
        for back, face in ways:
            if fb < 2.3 and face - w > MAX_PROJ:                            # nothing at head height stands out over a metre
                continue
            parts = [front, solid(fr, u0, u1, fb, ft, back, face)]
            if fits(fr, parts, [(u0 + PIER, u1 - PIER, z + PLINTH, fb, w + PANEL + 0.032), (u0, u1, fb, ft, face)], tag, foot):
                return {"parts": parts, "dims": {**d, "ft": round(ft, 3), "fb": round(fb, 3), "h": round(h, 3)}, "board": {"from": u0, "to": u1, "back": round(back, 3), "face": round(face, 3)}, "lost": (d["h"] - h) + 0.3 * drop}
    return None


def detail_size(b, W):
    """(width, foot, height) of what hangs on a plain wall."""
    det = b["census"]["detail"]
    if det == "cash_machine":
        return min(0.8, W - 0.3), 0.25, 1.65
    if det == "stone_plaque":
        return min(1.4, W - 0.4), 1.25, 0.9
    return W - 0.4, 0.5, min(2.4, max(1.2, b["H"] - 1.4))


def beam_in_front(b, tris):
    """The underside, in metres above the pavement, of the lowest beam, ledge or overhang that crosses the shop within 4 m in
    front of its board (an arcade's lintel, a floor above): a board behind it cannot be read. None if the view is open.
    Columns, which also stand there lower down, don't count."""
    fr, w = b["fr"], (b["canopy"]["w"] if b["canopy"] else b["wp"]) + 0.2
    us, vs = np.linspace(b["from"] + 0.2, b["to"] - 0.2, 9), np.arange(1.0, min(b["H"], 4.4), 0.05)
    hit = (ray_hits(tris, [fr.p(u, v, w) for u in us for v in vs], np.array(fr.n)) < 4.0).reshape(len(us), len(vs))
    hit &= ~hit[:, vs < 2.0].any(1)[:, None]
    k = np.nonzero((vs >= 2.1) & (hit.mean(0) > 0.1))[0]
    return round(float(vs[k[0]]) - 0.05, 2) if len(k) else None


def board_free(b, d, W):
    """(from, to) in metres along the board: the longest stretch with no surveyed blade sign standing out over 0.3 m in front of it."""
    cuts = [0.0, W]
    for s in b["survey"]:
        if s["kind"] == "blade" and s["w"][1] > 0.3 and s["v"][0] < d["ft"] and s["v"][1] > d["fb"]:
            cuts += [s["u"][0] - b["from"] - 0.05, s["u"][1] - b["from"] + 0.05]
    cuts = sorted(min(max(c, 0.0), W) for c in cuts)
    return max(zip(cuts[::2], cuts[1::2]), key=lambda c: c[1] - c[0])


def dims(b):
    """Vertical layout of a bay, in metres above its pavement."""
    c, H = b["census"], b["H"]
    if b["kind"] == "shop":
        h = b["sign"]["height"]
        aw = c.get("awning")
        top = min(H - 0.55, 3.6) if aw else min(H - 0.1, 3.8)
        top = max(top, 2.1 + h)
        cn = b.get("canopy")
        if cn:   # the board rides on the canopy's front face
            h = max(0.6, min(h, cn["v1"] - cn["v0"] - 0.04))
            d = {"ft": cn["v0"] + h + 0.02, "fb": cn["v0"] + 0.02, "h": h}
        else:
            d = {"ft": top, "fb": top - h, "h": h}
        beam = b.get("beam")
        if beam and beam < d["ft"] + 0.03 and beam - 0.04 - 2.15 >= 0.45:   # the board hangs just under the beam
            ft = beam - 0.04
            h = min(d["h"], ft - 2.15)
            d = {"ft": ft, "fb": ft - h, "h": h, "moved": "under the beam in front"}
        # a surveyed air conditioner must not hide the name: the board goes under it, or in front of it when there is no room under
        for ac in b.get("ac", []):
            if ac["v"][1] > d["fb"] and ac["v"][0] < d["ft"]:
                ft2 = ac["v"][0] - 0.03
                h2 = min(d["h"], ft2 - 2.15)
                if ac["v"][0] > d["fb"] and h2 >= 0.6:
                    d = {"ft": ft2, "fb": ft2 - h2, "h": h2, "moved": "under"}
                else:
                    d["front"] = max(d.get("front", 0), ac["w"][1] + 0.05)
                    d["moved"] = "in front"
        return d
    if b["kind"] == "stair":
        return {"hd": min(2.55, H - 0.4)}
    if b["kind"] == "lobby":
        return {"hd": min(3.1, H - 0.5)}
    if b["kind"] == "garage":
        return {"hd": min(2.7, H - 0.4)}
    return {}


# --- building ------------------------------------------------------------------------------------------
STONE = ("#8f8a80", "#9a948a", "#7e7a72")
FRAME = ("#4a4e52", "#5a4a40", "#3f4a44")


def sack_mesh(m, fr, cu, cw, ru, rw, h, lean_u, lean_w, seed):
    """A low-poly sack standing on the pavement: 6 sides, 4 bands and a top cap (54 triangles)."""
    rings = [(0.82, 0.0, 0.0), (1.0, 0.3, 0.0), (0.94, 0.62, 0.0), (0.5, 0.86, 0.0), (0.64, 1.0, 0.0)]
    cols = [rgba("#ecebe4"), rgba("#e4e2d8"), rgba("#d9d6c8"), rgba("#cfc8aa")]
    n = 6
    ph = (seed % 60) * math.pi / 180
    pts = []
    for rr, hh, _ in rings:
        s_ = hh ** 1.5
        ring = []
        for k in range(n):
            a_ = ph + 2 * math.pi * k / n
            ring.append(fr.p(cu + lean_u * s_ + ru * rr * math.cos(a_), 0.02 + h * hh, cw + lean_w * s_ + rw * rr * math.sin(a_)))
        pts.append(ring)
    for i in range(4):
        for k in range(n):
            j = (k + 1) % n
            col = cols[i] * np.array([0.95 + 0.05 * ((k + seed) % 2)] * 3 + [1.0])
            a, b, c, d = pts[i][k], pts[i][j], pts[i + 1][j], pts[i + 1][k]
            m.add_tri(a, b, c, ((0, 0),) * 3, (0, 0), col)
            m.add_tri(a, c, d, ((0, 0),) * 3, (0, 0), col)
    top = np.mean(pts[-1], 0) + np.array([0, 0.015, 0])
    for k in range(n):
        m.add_tri(pts[-1][k], pts[-1][(k + 1) % n], top, ((0, 0),) * 3, (0, 0), cols[3])


def goods_for(m, fr, kind, ua, ub, wa, depth, ground_col, max_sacks=3):
    """One kind of low goods inside the strip u in [ua, ub], w in [wa, wa + depth]. Returns nothing; adds to m."""
    sw = ub - ua
    cu = (ua + ub) / 2
    if kind == "cartons":
        bw, bd = min(0.5, sw * 0.46), min(0.42, depth)
        for k, (cx, n_) in enumerate(((ua + bw / 2 + 0.02, 3), (ub - bw / 2 - 0.02, 2))):
            for j in range(n_):
                col = rgba(("#b88a56", "#a87b48", "#c89a64")[(k + j) % 3])
                abox(m, fr, cx - bw / 2, cx + bw / 2, 0.02 + j * 0.30, 0.02 + (j + 1) * 0.30 - 0.01, wa, wa + bd, col)
    elif kind == "sacks":
        # a stacked rice sack: six sides, a belly, shoulders, a gathered and tied neck and a flared top; each leans a little
        n_sack = 0
        for r in range(2 if depth >= 0.55 else 1):
            for c_ in range(2 if sw >= 0.9 else 1):
                if n_sack >= max_sacks:
                    break
                n_sack += 1
                ru = min(0.3, (sw / (2 if sw >= 0.9 else 1)) / 2 - 0.02)
                rw = min(0.22, depth / (2 if depth >= 0.55 else 1) / 2 - 0.01)
                cu_s = ua + (sw / (2 if sw >= 0.9 else 1)) * (c_ + 0.5)
                cw_s = wa + rw + 0.02 + r * (depth / 2)
                sack_mesh(m, fr, cu_s, cw_s, ru, rw, 0.62 - 0.05 * r, (-1) ** (c_ + r) * 0.09, (0.05 if r else -0.03), hsh("sack", n_sack, round(cu_s, 2)))
    elif kind == "jars":
        tw, td = min(1.2, sw - 0.04), min(0.5, depth)
        tu0 = cu - tw / 2
        abox(m, fr, tu0, tu0 + tw, 0.72, 0.76, wa, wa + td, rgba("#7a5a3a"))
        abox(m, fr, tu0 + 0.03, tu0 + 0.06, 0.0, 0.72, wa + 0.03, wa + td - 0.03, rgba("#5a4028"))
        abox(m, fr, tu0 + tw - 0.06, tu0 + tw - 0.03, 0.0, 0.72, wa + 0.03, wa + td - 0.03, rgba("#5a4028"))
        nj = 4 if tw >= 1.0 else 3
        for k in range(nj):
            prism8(m, fr, tu0 + tw * (k + .5) / nj, wa + td / 2, 0.76, 1.08, min(0.1, tw / nj * 0.42), rgba(("#c9a46a", "#a9632f", "#d8c28a", "#8a5a34")[k % 4], 1))
    elif kind == "ladders":
        lw = min(0.45, sw / 2 - 0.05)
        for k in range(2):
            u0 = ua + 0.1 + k * (lw + 0.12)
            wb = wa + 0.55
            col = rgba("#c79a5a")
            for ru in (u0, u0 + lw - 0.05):
                line_box(m, fr, ru, ru + 0.05, wb, 0.02, wa + 0.05, 2.0, 0.04, col)
            for j in range(4):
                t = (j + 1) / 5
                wj = wb + (wa + 0.05 - wb) * t
                line_box(m, fr, u0, u0 + lw, wj, 0.02 + 1.98 * t, wj, 0.02 + 1.98 * t + 0.001, 0.035, col)
    elif kind == "trolley":
        tl, tw = min(0.95, sw - 0.06), min(0.55, depth)
        u0 = cu - tl / 2
        col = rgba("#3fae52")
        abox(m, fr, u0, u0 + tl, 0.17, 0.21, wa, wa + tw, col, skip_bottom=False)
        for wu in (u0 + 0.06, u0 + tl - 0.1):
            for ww in (wa + 0.04, wa + tw - 0.1):
                abox(m, fr, wu, wu + 0.05, 0.02, 0.17, ww, ww + 0.05, rgba("#202226"))
        line_box(m, fr, u0, u0 + 0.03, wa + tw * 0.5, 0.21, wa + tw * 0.5, 0.95, 0.03, col)
        line_box(m, fr, u0 + tl - 0.03, u0 + tl, wa + tw * 0.5, 0.21, wa + tw * 0.5, 0.95, 0.03, col)
        abox(m, fr, u0, u0 + tl, 0.92, 0.96, wa + tw * 0.5 - 0.02, wa + tw * 0.5 + 0.02, col, skip_bottom=False)


def cover_survey(m, fr, sv, wp, uvs, solid, ac=False):
    """Sign art over a surveyed box, 2 cm larger all round. Blade: art on both faces (the +u and -u sides), solid colour on the edge.
    Air conditioner: art on the front, solid casing colour on the rest. uvs = (ua, va, ub, vb) of the art tile in the sign sheet."""
    u0, u1 = sv["u"][0] - 0.02, sv["u"][1] + 0.02
    v0, v1 = sv["v"][0] - 0.02, sv["v"][1] + 0.02
    wa, wb = wp - 0.01, sv["w"][1] + 0.02
    ua, va, ub, vb = uvs
    sol = [solid] * 4
    one = np.ones(4)
    if ac:
        quad(m, [fr.p(u0, v0, wb), fr.p(u1, v0, wb), fr.p(u1, v1, wb), fr.p(u0, v1, wb)], [(ua, vb), (ub, vb), (ub, va), (ua, va)], (0, 0), one)
        quad(m, [fr.p(u0, v1, wb), fr.p(u1, v1, wb), fr.p(u1, v1, wa), fr.p(u0, v1, wa)], sol, (0, 0), one)
        quad(m, [fr.p(u0, v0, wa), fr.p(u1, v0, wa), fr.p(u1, v0, wb), fr.p(u0, v0, wb)], sol, (0, 0), one)
        quad(m, [fr.p(u1, v0, wb), fr.p(u1, v0, wa), fr.p(u1, v1, wa), fr.p(u1, v1, wb)], sol, (0, 0), one)
        quad(m, [fr.p(u0, v0, wa), fr.p(u0, v0, wb), fr.p(u0, v1, wb), fr.p(u0, v1, wa)], sol, (0, 0), one)
        return
    quad(m, [fr.p(u1, v0, wb), fr.p(u1, v0, wa), fr.p(u1, v1, wa), fr.p(u1, v1, wb)], [(ua, vb), (ub, vb), (ub, va), (ua, va)], (0, 0), one)
    quad(m, [fr.p(u0, v0, wa), fr.p(u0, v0, wb), fr.p(u0, v1, wb), fr.p(u0, v1, wa)], [(ua, vb), (ub, vb), (ub, va), (ua, va)], (0, 0), one)
    quad(m, [fr.p(u0, v1, wb), fr.p(u1, v1, wb), fr.p(u1, v1, wa), fr.p(u0, v1, wa)], sol, (0, 0), one)
    quad(m, [fr.p(u0, v0, wa), fr.p(u1, v0, wa), fr.p(u1, v0, wb), fr.p(u0, v0, wb)], sol, (0, 0), one)
    quad(m, [fr.p(u1, v0, wb), fr.p(u0, v0, wb), fr.p(u0, v1, wb), fr.p(u1, v1, wb)], sol, (0, 0), one)


def build_awning(m, fr, u0, u1, wp, depth, v0, v1, colour, stripe):
    n = max(1, int(round((u1 - u0) / 0.22))) if stripe else 1
    edges = np.linspace(u0, u1, n + 1)
    for k in range(n):
        col = rgba(stripe if (stripe and k % 2) else colour)
        a, b = edges[k], edges[k + 1]
        P_ = [fr.p(a, v0, wp), fr.p(b, v0, wp), fr.p(b, v1, wp + depth), fr.p(a, v1, wp + depth)]
        quad(m, P_ if np.cross(P_[1] - P_[0], P_[3] - P_[0])[1] > 0 else P_[::-1], [(0, 0)] * 4, (0, 0), col)
        V = [fr.p(a, v1 - 0.22, wp + depth), fr.p(b, v1 - 0.22, wp + depth), fr.p(b, v1, wp + depth), fr.p(a, v1, wp + depth)]
        quad(m, V, [(0, 0)] * 4, (0, 0), col)
    for e in (u0, u1):   # closed ends, so the canvas reads as one body fixed to the wall and not as a floating strip
        m.add_tri(fr.p(e, v0, wp), fr.p(e, v1, wp + depth), fr.p(e, v1, wp), ((0, 0),) * 3, (0, 0), rgba(colour))
        quad(m, [fr.p(e, v1 - 0.22, wp + depth - 0.02), fr.p(e, v1 - 0.22, wp + depth), fr.p(e, v1, wp + depth), fr.p(e, v1, wp + depth - 0.02)], [(0, 0)] * 4, (0, 0), rgba(colour))


def build(block: str, out_dir: Path):
    census, bays, shops, style_counts, centre = plan(block)
    detailed = (ROOT / f"assets/city/near/{block}.glb").exists()
    # --- decide dimensions and paint every tile -------------------------------------------------------------
    tiles_f = {}     # key -> dict(open, closed, back, mid, w, h, pad)
    tiles_s = {}
    for b in bays:
        lay = b["lay"]
        d = b["dims"] = lay["dims"]
        k = b["kind"]
        c = b["census"]
        W = lay["to"] - lay["from"]
        if lay.get("left_out"):
            continue
        if k == "shop":
            Wp, Hp = W - 2 * PIER, d["fb"] - PLINTH - lay["lift"]
            o, back, mid = P.paint_open(b["trade"], b["style"], Wp, Hp, hsh(b["id"], "open"))
            cl = P.paint_closed(b["trade"], Wp, Hp, hsh(b["id"], "closed"), gag=b["gag"], grille=b["grille"])
            tiles_f[b["id"]] = {"open": o, "closed": cl, "back": back, "mid": mid, "pw": Wp, "ph": Hp}
            sg = b["sign"]
            zh, en = b["name"]
            font = P.FONT_FOR.get(b["trade"], "heiti")
            tag = P.TRADES[b["trade"]]["tag"]
            tiles_s[b["id"] + "_fascia"] = {"im": P.paint_fascia(zh, en, sg["board"], sg["text"], W, d["h"], font, tag, free=board_free(b, d, W)), "kind": "fascia"}
            bl = c.get("blade") or sg
            for j, q in enumerate(lay["signs"]):
                tiles_s[f"{b['id']}_blade{j}"] = {"im": P.paint_blade(zh, bl["board"], bl["text"], q["w"][1] - q["w"][0], q["v"][1] - q["v"][0], font if q["surveyed"] else "heiti"), "kind": "blade", "board": bl["board"]}
        elif k in ("stair", "lobby", "garage"):
            Wp, Hp = W - 2 * PIER, d["hd"] - 0.12 - lay["lift"]
            tiles_f[b["id"]] = {"open": P.paint_gate(k, Wp, Hp, hsh(b["id"], k)), "closed": None, "back": None, "mid": None, "pw": Wp, "ph": Hp}
        elif k == "wall" and c.get("detail"):
            det = c["detail"]
            Wp, _, Hp = detail_size(b, W)
            board = (c.get("sign") or {}).get("board")
            tiles_f[b["id"]] = {"open": P.paint_detail(det, Wp, Hp, hsh(b["id"], det), board, c.get("name")), "closed": None, "back": None, "mid": None, "pw": Wp, "ph": Hp}
    by_id = {b["id"]: b for b in bays}
    for b in bays:
        for j, sv in enumerate(b["survey"]):
            wd, hd = sv["w"][1] - sv["w"][0] + 0.02, sv["size_m"][1] + 0.04
            if detailed:                                                       # no such boxes on these walls: settle has given the signs their place
                continue
            if sv["kind"] == "blade" and sv["owner"]:
                ow = by_id[sv["owner"]]
                bl = ow["census"].get("blade")
                board, text = (bl["board"], bl["text"]) if bl else (ow["sign"]["board"], ow["sign"]["text"])
                tiles_s[f"{b['id']}_sb{j}"] = {"im": P.paint_blade(ow["name"][0], board, text, wd, hd, P.FONT_FOR.get(ow["trade"], "heiti")), "kind": "blade", "board": board}
            elif sv["kind"] == "ac":
                tiles_s[f"{b['id']}_sb{j}"] = {"im": P.paint_ac(sv["size_m"][0] + 0.04, hd), "kind": "ac"}
    # --- shop sheet layout --------------------------------------------------------------------------------
    items = {}
    for key, t in tiles_f.items():
        par = t["back"] is not None
        pad = 34 if par else 3
        w, h = t["open"].size
        t["pad"] = pad
        cw = t["closed"].size[0] if t["closed"] is not None else 0
        t["slot_w"] = w + (2 * pad + cw if cw else 0) + 2 * pad
        items[key] = (t["slot_w"], h + 2 * pad)
    # parallax rows first (tallest-first inside each group) so the deep sheet only needs the top rows
    par_keys = [k for k in items if tiles_f[k]["back"] is not None]
    other = {k: v for k, v in items.items() if k not in par_keys}
    pos1, h1 = pack({k: items[k] for k in par_keys}, SHEET_W) if par_keys else ({}, 0)
    pos2, h2 = pack(other, SHEET_W)
    SH = h1 + h2
    SH += -SH % 4
    A = Image.new("RGBA", (SHEET_W, SH), (0, 0, 0, 255))
    Bh = h1 + (-h1 % 4)
    B = Image.new("RGBA", (SHEET_W, max(4, Bh)), (0, 0, 0, 0))
    place = {}
    for key, (x, y) in list(pos1.items()) + [(k, (x, y + h1)) for k, (x, y) in pos2.items()]:
        t = tiles_f[key]
        pad = t["pad"]
        ox, oy = x + pad, y + pad
        A.paste(pad_edge(t["open"], pad), (ox - pad, oy - pad))
        cx = ox
        if t["closed"] is not None:
            cx = ox + t["open"].width + 2 * pad
            A.paste(pad_edge(t["closed"], pad), (cx - pad, oy - pad))
        if t["back"] is not None:
            bk = t["back"]       # already padded by 32 px on every side
            B.paste(bk, (ox - 32, oy - 32))
            B.paste(t["mid"], (cx - 32, oy - 32))
        place[key] = (ox, oy, cx)
    # --- sign sheet ---------------------------------------------------------------------------------------
    sitems = {}
    solid_cols = sorted({(b["sign"]["board"]) for b in shops} | {b["census"]["blade"]["board"] for b in shops if b["census"].get("blade")}
                        | {t_["board"] for t_ in tiles_s.values() if t_.get("board")})
    for k, t in tiles_s.items():
        sitems[k] = (t["im"].width + 8, t["im"].height + 8)
    for c_ in solid_cols:
        sitems["solid" + c_] = (16, 16)
    sitems["solidAC"] = (16, 16)
    spos, SSH = pack(sitems, SHEET_W)
    SSH += -SSH % 4
    S = Image.new("RGBA", (SHEET_W, SSH), (0, 0, 0, 255))
    splace = {}
    for k, (x, y) in spos.items():
        if k == "solidAC":   # pale grey casing, never lit
            S.paste(Image.new("RGBA", (16, 16), (206, 208, 206, 0)), (x, y))
            splace[k] = (x + 8, y + 8, 0, 0)
        elif k.startswith("solid"):
            S.paste(Image.new("RGBA", (16, 16), P.rgb(k[5:])[:3] + (110 if P.lum(P.rgb(k[5:])) > .45 else 36,)), (x, y))
            splace[k] = (x + 8, y + 8, 0, 0)
        else:
            t = tiles_s[k]
            S.paste(pad_edge(t["im"], 4), (x, y))
            splace[k] = (x + 4, y + 4, t["im"].width, t["im"].height)
    # trim the shop sheet to what is used
    out_dir.mkdir(parents=True, exist_ok=True)
    A, S = glow_store(A), glow_store(S)
    for n in ("shops_sheet", "shops_deep", "signs_sheet"):
        # Lettering needs mipmaps, and 4096 px sheets need VRAM compression. Godot completes the rest of the file.
        imp = out_dir / f"{block}_{n}.png.import"
        if not imp.exists():
            imp.write_text('[remap]\n\nimporter="texture"\ntype="CompressedTexture2D"\n\n[params]\n\ncompress/mode=2\ncompress/high_quality=true\n'
                           'mipmaps/generate=true\n')
    A.save(out_dir / f"{block}_shops_sheet.png", compress_level=6, optimize=False)
    B.save(out_dir / f"{block}_shops_deep.png", compress_level=6, optimize=False)
    S.save(out_dir / f"{block}_signs_sheet.png", compress_level=6, optimize=False)

    # --- geometry -----------------------------------------------------------------------------------------
    nodes_s, nodes_g, nodes_f = [], [], []
    records = []
    for b in bays:
        fr, k, c, d = b["fr"], b["kind"], b["census"], b["dims"]
        lay = b["lay"]
        u0, u1, wp = lay["from"], lay["to"], lay["w"]
        W = u1 - u0
        rec = {"id": b["id"], "side": b["side_key"], "index": b["idx"], "kind": k, "from": b["from"], "to": b["to"], "wall_offset": wp, "ground": round(b["y0"], 3),
               "kerb": b["kerb"], "notes": list(b["notes"]) + lay["how"], "nodes": {}}
        if lay.get("left_out"):
            rec["left_out"] = True
        if lay["lift"]:
            rec["lift"] = lay["lift"]
        if (u0, u1) != (b["from"], b["to"]):
            rec["built"] = [u0, u1]
        stone = rgba(STONE[hsh(b["id"], "stone") % 3])
        frame_col = rgba(FRAME[hsh(b["id"], "frame") % 3])
        shop_mesh, goods_mesh, sign_mesh = {}, {}, {}
        sm = shop_mesh.setdefault("ShopProp", Mesh())
        kerb_room = b["kerb"] - wp
        if not lay.get("left_out") and (k in ("shop", "stair", "lobby", "garage") or (k == "wall" and c.get("detail"))):
            t = tiles_f[b["id"]]
            ox, oy, cx = place[b["id"]]
            pw, ph = t["pw"], t["ph"]
            tw, th = t["open"].size
            if k == "shop":
                v0, v1 = lay["lift"] + PLINTH, d["fb"]
                abox(sm, fr, u0, u1, lay["lift"] - 0.12, v0, wp, wp + PANEL + 0.03, frame_col)
                for pu in ((u0, u0 + PIER), (u1 - PIER, u1)):
                    abox(sm, fr, pu[0], pu[1], v0, d["fb"], wp, wp + PANEL + 0.03, frame_col, skip_bottom=False)
                pu0, pu1 = u0 + PIER, u1 - PIER
                rec.update({"trade": b["trade"], "style": b["style"], "same_as": b["same_as"], "name_zh": b["name"][0], "name_en": b["name"][1], "hours": b["hours"],
                            "gag": b["gag"], "shutter_census": bool(c.get("shutter")), "sign_invented": b["sign"]["invented"]})
            elif k == "wall":
                v0 = {"cash_machine": 0.25, "stone_plaque": 1.25}.get(c["detail"], 0.5)
                v1 = v0 + ph
                pu0 = u0 + (W - pw) / 2
                pu1 = pu0 + pw
                if c["detail"] == "cash_machine":
                    abox(sm, fr, pu0 - 0.08, pu1 + 0.08, v0 - 0.08, v1 + 0.08, wp, wp + 0.03, stone)
                else:
                    abox(sm, fr, pu0 - 0.04, pu1 + 0.04, v0 - 0.04, v1 + 0.04, wp, wp + 0.03, frame_col if c["detail"] == "poster" else stone)
                rec["detail"] = c["detail"]
            else:
                v0, v1 = lay["lift"] + 0.12, d["hd"]
                step = min(0.25, max(0.04, kerb_room - 0.5))
                abox(sm, fr, u0, u1, v0 - 0.12, v0, wp, wp + step, stone)                        # a step
                for pu in ((u0, u0 + PIER), (u1 - PIER, u1)):
                    abox(sm, fr, pu[0], pu[1], v0, v1 + 0.3, wp, wp + 0.1, stone)
                abox(sm, fr, u0 + PIER, u1 - PIER, v1, v1 + 0.3, wp, wp + 0.1, stone)    # lintel
                pu0, pu1 = u0 + PIER, u1 - PIER
            if k != "wall":
                pu0, pu1 = u0 + PIER, u1 - PIER
            fm = shop_mesh.setdefault("ShopFront", Mesh())
            wf = wp + PANEL
            ua, va = ox / SHEET_W, oy / SH
            ub, vb = (ox + tw) / SHEET_W, (oy + th) / SH
            uv2 = ((cx - ox) / SHEET_W, 0.0) if t["closed"] is not None else (0.0, 0.0)
            if k == "shop":
                colr = np.array([b["hours"][0] / 24, b["hours"][1] / 24, 0.0, 1.0])
            else:
                colr = np.array([0.0, 1.0, 0.0, 1.0])
            pts = [fr.p(pu0, v0, wf), fr.p(pu1, v0, wf), fr.p(pu1, v1, wf), fr.p(pu0, v1, wf)]
            quad(fm, pts, [(ua, vb), (ub, vb), (ub, va), (ua, va)], uv2, colr)
            rec["panel"] = {"u": [round(pu0, 3), round(pu1, 3)], "v": [round(v0, 3), round(v1, 3)], "w": round(wf, 3), "tile_px": [tw, th],
                            "px_per_m": round(tw / (pu1 - pu0), 1), "sheet_xy": [ox, oy]}
            if k == "garage":   # barrier arm across the opening
                col = ("#d8342e", "#f2f2ee")
                bw_ = 0.3 * 0.9
                n_seg = max(2, int((W - 1.0) / 0.6))
                for j in range(n_seg):
                    abox(sm, fr, u0 + 0.5 + j * 0.6, u0 + 0.5 + (j + 1) * 0.6, 1.0, 1.09, wp + 0.35, wp + 0.43, rgba(col[j % 2]), skip_back=False, skip_bottom=False)
                abox(sm, fr, u0 + 0.35, u0 + 0.5, 0.0, 1.15, wp + 0.33, wp + 0.45, rgba("#3a3e44"))
                rec["notes"].append("barrier arm drawn lowered")
            # awning
            aw = lay["awning"]
            if aw:
                build_awning(sm, fr, aw["from"], aw["to"], aw["w"], aw["depth"], aw["hi"], aw["lo"], c["awning"]["colour"], c["awning"].get("stripe"))
                rec["awning_depth"] = round(aw["depth"], 3)
            nodes_f.append((f"{b['id']}_{k}", shop_mesh, {"bay": b["id"], "kind": k}))
            rec["nodes"]["front"] = f"{b['id']}_{k}"
        # sign layer
        if k == "shop" and not lay.get("left_out"):
            sg = b["sign"]
            sm2 = sign_mesh.setdefault("ShopSign", Mesh())
            x, y, tw_, th_ = splace[b["id"] + "_fascia"]
            fa, fb_ = d["fb"], d["ft"]
            ua, va = x / SHEET_W, y / SSH
            ub, vb = (x + tw_) / SHEET_W, (y + th_) / SSH
            sx, sy = splace["solid" + sg["board"]][:2]
            su, sv = sx / SHEET_W, sy / SSH
            wb, wf = lay["board"]["back"], lay["board"]["face"]
            rec["fascia_depth"] = round(wf - wp, 3)
            if b["canopy"]:
                rec["canopy"] = b["canopy"]
                if wb > wp + 0.01:
                    rec["notes"].append(f"name board on the canopy's front, {wb - wp:.2f} m from the wall")
            quad(sm2, [fr.p(u0, fa, wf), fr.p(u1, fa, wf), fr.p(u1, fb_, wf), fr.p(u0, fb_, wf)], [(ua, vb), (ub, vb), (ub, va), (ua, va)], (0, 0), np.ones(4))
            solid = [(su, sv)] * 4
            quad(sm2, [fr.p(u0, fb_, wf), fr.p(u1, fb_, wf), fr.p(u1, fb_, wb), fr.p(u0, fb_, wb)], solid, (0, 0), np.ones(4))
            quad(sm2, [fr.p(u0, fa, wb), fr.p(u1, fa, wb), fr.p(u1, fa, wf), fr.p(u0, fa, wf)], solid, (0, 0), np.ones(4))
            quad(sm2, [fr.p(u0, fa, wb), fr.p(u0, fa, wf), fr.p(u0, fb_, wf), fr.p(u0, fb_, wb)], solid, (0, 0), np.ones(4))
            quad(sm2, [fr.p(u1, fa, wf), fr.p(u1, fa, wb), fr.p(u1, fb_, wb), fr.p(u1, fb_, wf)], solid, (0, 0), np.ones(4))
            rec["fascia"] = {"u": [u0, u1], "v": [round(fa, 3), round(fb_, 3)], "w": round(wf, 3), "back": round(wb, 3), "tile_px": [tw_, th_], "px_per_m": round(tw_ / W, 1),
                             "board": sg["board"], "text": sg["text"]}
            rec["blades"] = []
            for j, q in enumerate(lay["signs"]):
                if True:
                    x, y, tw2, th2 = splace[f"{b['id']}_blade{j}"]
                    (bot, top), (wa_, wb_), at, th_ = q["v"], q["w"], q["at"], q["thick"] / 2
                    ua, va = x / SHEET_W, y / SSH
                    ub, vb = (x + tw2) / SHEET_W, (y + th2) / SSH
                    sx, sy = splace["solid" + tiles_s[f"{b['id']}_blade{j}"]["board"]][:2]
                    solid = [(sx / SHEET_W, sy / SSH)] * 4
                    # the face whose normal is +axis reads with u toward the wall; the other with u away from it
                    quad(sm2, [fr.p(at + th_, bot, wb_), fr.p(at + th_, bot, wa_), fr.p(at + th_, top, wa_), fr.p(at + th_, top, wb_)],
                         [(ua, vb), (ub, vb), (ub, va), (ua, va)], (0, 0), np.ones(4))
                    quad(sm2, [fr.p(at - th_, bot, wa_), fr.p(at - th_, bot, wb_), fr.p(at - th_, top, wb_), fr.p(at - th_, top, wa_)],
                         [(ua, vb), (ub, vb), (ub, va), (ua, va)], (0, 0), np.ones(4))
                    quad(sm2, [fr.p(at - th_, top, wb_), fr.p(at + th_, top, wb_), fr.p(at + th_, top, wa_), fr.p(at - th_, top, wa_)], solid, (0, 0), np.ones(4))
                    quad(sm2, [fr.p(at - th_, bot, wa_), fr.p(at + th_, bot, wa_), fr.p(at + th_, bot, wb_), fr.p(at - th_, bot, wb_)], solid, (0, 0), np.ones(4))
                    quad(sm2, [fr.p(at + th_, bot, wb_), fr.p(at - th_, bot, wb_), fr.p(at - th_, top, wb_), fr.p(at + th_, top, wb_)], solid, (0, 0), np.ones(4))
                    quad(sm2, [fr.p(at - th_, bot, wa_), fr.p(at + th_, bot, wa_), fr.p(at + th_, top, wa_), fr.p(at - th_, top, wa_)], solid, (0, 0), np.ones(4))
                    br = sm2   # bracket: a thin bar from the wall to the board, same solid colour
                    quad(br, [fr.p(at - 0.015, top - 0.08, q["wall"]), fr.p(at + 0.015, top - 0.08, q["wall"]), fr.p(at + 0.015, top - 0.08, wa_), fr.p(at - 0.015, top - 0.08, wa_)], solid, (0, 0), np.ones(4))
                    quad(br, [fr.p(at - 0.015, top - 0.05, wa_), fr.p(at + 0.015, top - 0.05, wa_), fr.p(at + 0.015, top - 0.05, q["wall"]), fr.p(at - 0.015, top - 0.05, q["wall"])], solid, (0, 0), np.ones(4))
                    rec["blades"].append({"at": at, "thick": q["thick"], "wall": q["wall"], "v": [round(bot, 3), round(top, 3)], "w": [round(wa_, 3), round(wb_, 3)], "tile_px": [tw2, th2]})
            nodes_s.append((f"{b['id']}_sign", sign_mesh, {"bay": b["id"]}))
            rec["nodes"]["sign"] = f"{b['id']}_sign"
        # surveyed boxes in this bay: sign art over blades, casings over air conditioners
        svrec = []
        survey_mesh = {}
        for j, sv in enumerate(b["survey"]):
            key = f"{b['id']}_sb{j}"
            r_ = dict(sv)
            if key in tiles_s:
                x, y, tw2, th2 = splace[key]
                uvs = (x / SHEET_W, y / SSH, (x + tw2) / SHEET_W, (y + th2) / SSH)
                scol = "solidAC" if sv["kind"] == "ac" else "solid" + tiles_s[key]["board"]
                sx, sy = splace[scol][:2]
                cm = survey_mesh.setdefault("ShopSign", Mesh())
                n0 = cm.tris()
                cover_survey(cm, fr, sv, wp, uvs, (sx / SHEET_W, sy / SSH), ac=sv["kind"] == "ac")
                r_["cover_tris"] = cm.tris() - n0
                r_["cover_box"] = {"u": [round(sv["u"][0] - 0.02, 3), round(sv["u"][1] + 0.02, 3)], "v": [round(sv["v"][0] - 0.02, 3), round(sv["v"][1] + 0.02, 3)],
                                   "w": [round(wp - 0.01, 3), round(sv["w"][1] + 0.02, 3)]}
            elif sv["kind"] != "large":
                r_["note"] = "no shop on this side owns it: left as surveyed"
            svrec.append(r_)
        if svrec:
            rec["survey"] = svrec
        if survey_mesh:
            nodes_s.append((f"{b['id']}_survey", survey_mesh, {"bay": b["id"]}))
            rec["nodes"]["survey"] = f"{b['id']}_survey"
        # goods
        goods = c.get("goods") or []
        if k == "shop" and goods and not lay.get("left_out"):
            wa = wp + 0.14
            depth = lay["goods"]
            if depth is None:
                rec["notes"].append(f"goods {goods} left out: no room, or the pavement would be under {GOODS_CLEAR} m wide ({b['kerb']:.2f} m to the kerb)")
            else:
                slot = (W - 0.1) / len(goods)
                budget = 260 - sum(mm.tris() for mm in shop_mesh.values()) - sum(mm.tris() for mm in sign_mesh.values()) - sum(mm.tris() for mm in survey_mesh.values())
                for cap in (3, 2, 1, 0):   # sacks are the dearest goods: take fewer until the bay fits its 260 triangles
                    gm = Mesh()
                    for j, g in enumerate(goods):
                        goods_for(gm, fr, g, u0 + 0.05 + j * slot + 0.03, u0 + 0.05 + (j + 1) * slot - 0.03, wa, depth, None, max_sacks=cap)
                    if gm.tris() <= budget:
                        break
                if cap < 3 and "sacks" in goods:
                    rec["notes"].append(f"sacks cut to {cap} per slot to keep the bay within 260 triangles")
                if gm.p:
                    nodes_g.append((f"{b['id']}_goods", {"ShopProp": gm}, {"bay": b["id"], "kind": "goods"}))
                    rec["nodes"]["goods"] = f"{b['id']}_goods"
                    rec["goods"] = list(goods)
                    rec["goods_depth"] = round(depth, 3)
        rec["tris"] = {"front": sum(m.tris() for m in shop_mesh.values()), "sign": sum(m.tris() for m in sign_mesh.values()) + sum(m.tris() for m in survey_mesh.values()),
                       "goods": next((sum(m.tris() for m in nm[1].values()) for nm in nodes_g if nm[0] == f"{b['id']}_goods"), 0)}
        records.append(rec)

    # --- write --------------------------------------------------------------------------------------------
    write_glb(out_dir / f"{block}_shops.glb", {"Fronts": nodes_f, "Goods": nodes_g},
              {"ShopFront": {"base": 0, "emissive": 1}, "ShopProp": {"base": None, "double": True}},
              [f"{block}_shops_sheet.png", f"{block}_shops_deep.png"])
    write_glb(out_dir / f"{block}_signs.glb", {"Signs": nodes_s}, {"ShopSign": {"base": 0}}, [f"{block}_signs_sheet.png"])
    shop_tris = sum(m.tris() for n in nodes_f + nodes_g for m in n[1].values())
    sign_tris = sum(m.tris() for n in nodes_s for m in n[1].values())
    sv_all = [dict(s, id=f"{s['side']}#{j}") for j, s in enumerate(s_ for b in bays for s_ in b["survey"])]
    man = {"block": block, "center": [float(v) for v in centre], "survey": {
        "blades": [s for s in sv_all if s["kind"] == "blade"], "air_conditioners": [s for s in sv_all if s["kind"] == "ac"],
        "listed_not_covered": [s for s in sv_all if s["kind"] == "large"]}, "shops_glb": f"{block}_shops.glb", "signs_glb": f"{block}_signs.glb",
           "sheets": {"shops": [SHEET_W, SH], "deep": [SHEET_W, B.height], "signs": [SHEET_W, SSH]},
           "triangles": {"shops": shop_tris, "signs": sign_tris}, "style_counts": style_counts, "bays": records}
    (out_dir / f"{block}_frontage.json").write_text(json.dumps(man, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    if out_dir == FRONT:
        update_index(block)
    nb = sum(1 for r in records if r["nodes"])
    print(f"{block}: {len(records)} census bays, {nb} with geometry, shops {shop_tris} tris, signs {sign_tris} tris, "
          f"sheets shops {SHEET_W}x{SH}, deep {SHEET_W}x{B.height}, signs {SHEET_W}x{SSH}; styles {style_counts}")


def update_index(block):
    f = ROOT / "assets/city/city_index.json"
    idx = json.loads(f.read_text())
    for e in idx["blocks"]:
        if e["name"] == block:
            e["shops"] = f"res://assets/city/frontage/{block}_shops.glb"
            e["signs"] = f"res://assets/city/frontage/{block}_signs.glb"
    f.write_text(json.dumps(idx, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block")
    ap.add_argument("--out", type=Path, default=FRONT)
    a = ap.parse_args()
    build(a.block, a.out)
