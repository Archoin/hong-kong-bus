#!/usr/bin/env python3
"""Generate interactive WebGL2 3D HTML viewers for Hong Kong parametric block builds.

Modeled directly on commit 53c953db (tools/city/prototypes/parts_report.py + parts_report.html)
from branch parametric-city:
  - Gzip+base64 binary mesh buffer decoded client-side via DecompressionStream('gzip')
  - WebGL2 renderer with GPU ID-buffer click-picking
  - 4 display modes: As built, By type of part, By evidence, Places for artwork
  - All 8 B.MARKS artwork slot kinds (including 'garage' and 'building name')
  - 5 hierarchical address dropdowns (Building, Front, Floor, Bay, Part)
  - 8 street/overview camera presets for block_-7_-2 (bbox fallback for other blocks)
  - Clickable parts catalog table & filterable clickable artwork slots table
  - Soundness / Fidelity / Legacy Integrity / ACOutdoorUnit vs WindowAC stats

Outputs (into gitignored captures/parametric_compare/interactive/ by default):
  - <block>_<approach>.html               (one standalone viewer per approach)
  - <block>_interactive_compare.html      (live switcher preserving exact 3D camera pose)

usage:
  .venv-city/bin/python tools/city/prototypes/interactive_block_report.py block_-7_-2 --include-baseline
"""
from __future__ import annotations

import argparse
import base64
import collections
import gzip
import html
import json
import os
import re
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/city"), str(Path(__file__).resolve().parent)]

import build_shells as B  # noqa: E402
import integrity as I  # noqa: E402
import part_kit as K  # noqa: E402

CMP_DIR = ROOT / "captures/parametric_compare"
DEFAULT_OUT = CMP_DIR / "interactive"

APPROACH_LABELS = {
    "approach1_typology": ("A1: Typology", "Typology Composer — 6 HK typologies"),
    "approach2_grammar": ("A2: Split-Grammar", "Split-Grammar Composer — part_kit.cut() rules"),
    "approach3_bay_assembly": ("A3: Structural-Bay", "Structural-Bay Composer — grid pitch & RefugeStorey"),
    "baseline": ("Commit 829fa628 Baseline", "Legacy build_parts.py (uses 1,041-line hand JSON on -7_-2)"),
}

GROUPS = [
    ("body", "Body", "#b9a88c"),
    ("openings", "Openings", "#3f7fbf"),
    ("trim", "Trim", "#e0b13a"),
    ("added by owners", "Added by owners", "#d9603b"),
    ("services", "Services", "#7a5cc0"),
    ("street", "Street", "#2f9e76"),
    ("signs", "Signs", "#d6409f"),
    ("roof", "Roof", "#7d8a97"),
    ("other", "Other", "#6f9a2e"),
]

# All 8 B.MARKS kinds (fixing 53c953db's omission of 'garage')
SC = {
    "shopfronts": "#1c86e0",
    "shop name": "#f08a1d",
    "signs": "#e667ad",
    "doors": "#56a832",
    "garage": "#a08be0",
    "awnings": "#1aa391",
    "ads": "#e8c51c",
    "building name": "#c9c9c9",
}
assert set(SC) == set(B.MARKS), f"SC mismatch vs B.MARKS: {set(SC) ^ set(B.MARKS)}"

LAND_ID_BASE = 0xF00000
LAND_KINDS = [
    ("cw_asphalt", "Carriageway", "車行道", "Mapped HyD CSDI vehicle carriageway asphalt surface.", "#464a52"),
    ("fw_stone_slab", "Pedestrian footway (stone)", "行人路石磚", "Mapped HyD CSDI stone-slab pedestrian pavement.", "#bab4a8"),
    ("fw_clay_brick", "Pedestrian footway (brick)", "行人路紅磚", "Mapped HyD CSDI clay-brick pedestrian pavement.", "#a66152"),
    ("lane_concrete", "Side & back lane", "後巷及橫巷", "Mapped HyD CSDI side or back service lane.", "#8a867e"),
    ("kerb_granite", "Granite kerb", "花崗岩路緣石", "Survey-aligned kerb edging separating footway and carriageway.", "#736f68"),
    ("retaining_concrete", "Retaining wall", "護土牆", "Hillside retaining wall supporting sloped ground tiers.", "#918d84"),
    ("survey_ground", "Hillside terrain", "山坡地形", "Lands Department TERRAIN(TB) surveyed ground mesh.", "#838c79"),
    ("YellowPaint", "Road markings (yellow)", "黃色道路標線", "Yellow kerb/no-stopping/box road markings.", "#e8be2c"),
    ("WhitePaint", "Road markings (white)", "白色道路標線", "White lane/crossing/stop road markings.", "#e2e2de"),
]
LAND_MAP = {k[0]: i for i, k in enumerate(LAND_KINDS)}
LAND_META = [[k[1], k[2], k[3], k[4]] for k in LAND_KINDS]

SRCS = ["survey", "photo model", "rule"]
KINDS = list(K.KINDS)
KI = {k: i for i, k in enumerate(KINDS)}
GROUP_KEYS = [g[0] for g in GROUPS]
KINDS_META = [[K.KINDS[k][0], K.KINDS[k][1], K.KINDS[k][3], GROUP_KEYS.index(K.KINDS[k][2])] for k in KINDS]
GROUPS_META = [[g[1], g[2]] for g in GROUPS]


def compute_cams(block: str, centre: np.ndarray, v_pts: np.ndarray) -> list:
    """Return 8 camera presets for block_-7_-2 (matching 53c953db), or bbox fallback for other blocks."""
    if block == "block_-7_-2":
        try:
            fr = {f["id"]: f for f in I.frames(block)}
            def cam(name, b, u, out, eye, tu, ty):
                f = fr[b]
                p = f["o"] + f["right"] * u + f["n"] * out
                p[1] = f["o"][1] + eye
                t = f["o"] + f["right"] * tu + np.array([0.0, ty, 0.0])
                return [name, [round(float(x), 2) for x in p - centre], [round(float(x), 2) for x in t - centre]]
            return [
                cam("Queen's Road West", "B330341642101063C0:S", 3, 15, 3, 4.5, 8),
                cam("Queen's Road West, along", "B329961645401063C0:S", -14, 9, 2.3, 8, 9),
                cam("Wilmer Street", "B329671645501063C0:N", 4, 13, 2, 4.5, 9),
                cam("Des Voeux Road West", "B330571653001063C0:N", 12, 15, 2.3, 4, 14),
                cam("Back lane", "B329821646801063C0:E", 12, 4, 1.8, 4, 9),
                cam("Soho 189 podium", "B329891649402063C0:S", 2, 17, 9, 8, 8),
                ["Roofs", [-40, 60, 95], [10, 18, 20]],
                ["Whole block", [-95, 95, 125], [-2, 42, 0]],
            ]
        except Exception:
            pass
    pts = v_pts.reshape(-1, 3)
    lo, hi = pts.min(0), pts.max(0)
    mid = (lo + hi) * 0.5
    span = float(np.max(hi - lo))
    d = max(70.0, span * 1.15)
    return [
        ["Whole block", [round(float(mid[0] - d * 0.7), 2), round(float(mid[1] + d * 0.55), 2), round(float(mid[2] + d * 0.8), 2)], [round(float(x), 2) for x in mid]],
        ["South street", [round(float(mid[0]), 2), round(float(lo[1] + 8.0), 2), round(float(hi[2] + 32.0), 2)], [round(float(mid[0]), 2), round(float(lo[1] + 14.0), 2), round(float(mid[2]), 2)]],
        ["North street", [round(float(mid[0]), 2), round(float(lo[1] + 8.0), 2), round(float(lo[2] - 32.0), 2)], [round(float(mid[0]), 2), round(float(lo[1] + 14.0), 2), round(float(mid[2]), 2)]],
        ["East side", [round(float(hi[0] + 32.0), 2), round(float(lo[1] + 12.0), 2), round(float(mid[2]), 2)], [round(float(mid[0]), 2), round(float(lo[1] + 18.0), 2), round(float(mid[2]), 2)]],
        ["West side", [round(float(lo[0] - 32.0), 2), round(float(lo[1] + 12.0), 2), round(float(mid[2]), 2)], [round(float(mid[0]), 2), round(float(lo[1] + 18.0), 2), round(float(mid[2]), 2)]],
        ["Roofs", [round(float(mid[0] - 35.0), 2), round(float(hi[1] + 45.0), 2), round(float(mid[2] + 70.0), 2)], [round(float(mid[0]), 2), round(float(hi[1] * 0.65), 2), round(float(mid[2]), 2)]],
    ]


def _gltf_acc(gltf: dict, bin_bytes: bytes, idx: int) -> np.ndarray:
    acc = gltf["accessors"][idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    offset = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    count = int(acc["count"])
    ctype_map = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    comp_map = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    dt = np.dtype(ctype_map[acc["componentType"]])
    nc = comp_map[acc["type"]]
    stride = int(bv.get("byteStride", 0))
    if stride and stride != dt.itemsize * nc:
        raw = np.frombuffer(bin_bytes, dtype=np.uint8, count=count * stride, offset=offset).reshape(count, stride)
        return np.ascontiguousarray(raw[:, : dt.itemsize * nc]).view(dt).reshape(count, nc)
    arr = np.frombuffer(bin_bytes, dtype=dt, count=count * nc, offset=offset)
    return arr.reshape(count, nc) if nc > 1 else arr


def _read_glb_prims(path: Path) -> list[tuple[str, np.ndarray]]:
    """Minimal stdlib+numpy glTF 2.0 binary reader returning [(material_name, tris_Nx3x3)]."""
    raw = path.read_bytes()
    if raw[:4] != b"glTF":
        return []
    pos = 12
    gltf, bin_bytes = None, b""
    while pos < len(raw):
        clen, ctype = struct.unpack("<II", raw[pos : pos + 8])
        chunk = raw[pos + 8 : pos + 8 + clen]
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk)
        elif ctype == 0x004E4942:
            bin_bytes = chunk
        pos += 8 + clen
    if not gltf or not bin_bytes:
        return []
    mats = gltf.get("materials", [])
    out: list[tuple[str, np.ndarray]] = []
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            if "POSITION" not in prim.get("attributes", {}):
                continue
            mat_i = prim.get("material")
            mname = mats[mat_i].get("name", "") if (mat_i is not None and mat_i < len(mats)) else ""
            verts = _gltf_acc(gltf, bin_bytes, prim["attributes"]["POSITION"]).astype(np.float64)
            if "indices" in prim:
                idx = _gltf_acc(gltf, bin_bytes, prim["indices"]).astype(np.int64).reshape(-1, 3)
            else:
                idx = np.arange(len(verts) // 3 * 3, dtype=np.int64).reshape(-1, 3)
            if len(idx):
                out.append((mname, verts[idx]))
    return out


def pack_land(
    block: str,
    centre: np.ndarray,
    world_xz_bounds: tuple[float, float, float, float],
    pad: float = 24.0,
    qscale: float = 100.0,
) -> tuple[dict | None, str]:
    """Crop & compress surrounding 3x3 surveyed ground + paint GLBs into one shared binary buffer."""
    m = re.match(r"^block_(-?\d+)_(-?\d+)$", block)
    if not m:
        return None, ""
    bx0, bz0 = int(m.group(1)), int(m.group(2))
    xmin, xmax, zmin, zmax = world_xz_bounds
    cx0, cx1, cz0, cz1 = xmin - pad, xmax + pad, zmin - pad, zmax + pad

    tris_list: list[np.ndarray] = []
    cls_list: list[np.ndarray] = []
    counts = collections.Counter()
    ground_root = ROOT / "assets/city/ground"
    paint_root = ground_root / "paint"

    for bx in (bx0 - 1, bx0, bx0 + 1):
        for bz in (bz0 - 1, bz0, bz0 + 1):
            for fp, is_paint in (
                (ground_root / f"block_{bx}_{bz}.glb", False),
                (paint_root / f"block_{bx}_{bz}_paint.glb", True),
            ):
                if not fp.is_file():
                    continue
                for mname, tris in _read_glb_prims(fp):
                    ci = LAND_MAP.get(mname)
                    if ci is None:
                        continue
                    xs = tris[:, :, 0]
                    zs = tris[:, :, 2]
                    keep = (xs.max(axis=1) >= cx0) & (xs.min(axis=1) <= cx1) & (zs.max(axis=1) >= cz0) & (zs.min(axis=1) <= cz1)
                    if not keep.any():
                        continue
                    tk = tris[keep].copy()
                    if is_paint:
                        tk[:, :, 1] += 0.015  # lift road markings slightly above asphalt to avoid Z-fighting
                    tris_list.append(tk)
                    cls_list.append(np.full(len(tk), ci, dtype=np.uint8))
                    counts[mname] += len(tk)

    if not tris_list:
        return None, ""
    T = np.concatenate(tris_list, axis=0) - centre
    C_idx = np.concatenate(cls_list, axis=0)
    max_abs = float(np.abs(T).max())
    lscale = qscale if max_abs * qscale < 32700.0 else (32000.0 / max(max_abs, 1e-6))
    q = np.round(T * lscale).astype("<i2").reshape(-1, 9)
    dq = np.concatenate([q.T.ravel().view("u1"), C_idx.ravel()]).tobytes()
    data_b64 = base64.b64encode(gzip.compress(dq, 9)).decode()
    meta = {
        "n": int(len(q)),
        "qscale": float(lscale),
        "counts": {k[0]: int(counts[k[0]]) for k in LAND_KINDS if counts[k[0]]},
    }
    return meta, data_b64


def pack_approach(block: str, app_id: str, bench_runs: dict, cams_override=None) -> tuple[dict, str, dict, tuple[float, float, float, float], np.ndarray]:
    """Read <block>_parts.json, _slots.json, _view.npz and return (meta_dict, gzip_b64_data, summary_dict)."""
    folder = CMP_DIR / block / app_id
    parts_p = folder / f"{block}_parts.json"
    slots_p = folder / f"{block}_slots.json"
    view_p = folder / f"{block}_view.npz"
    if not (parts_p.exists() and slots_p.exists() and view_p.exists()):
        raise FileNotFoundError(f"Missing build artifacts for {block}/{app_id} in {folder}")

    d = json.loads(parts_p.read_text())
    slots_doc = json.loads(slots_p.read_text())
    L = slots_doc["slots"]
    v = np.load(view_p)
    V = v["V"]
    C = v["C"]
    O = v["O"].astype("<i4")
    centre = np.array(d["center"], float)
    parts = d["parts"]

    # Validate 1:1 slot part mapping
    assert all(parts[s["part"]]["kind"] == "slot" and parts[s["part"]]["artwork"] == s["kind"] for s in L), (
        f"Slot part mismatch on {block}/{app_id}"
    )
    assert len({s["part"] for s in L}) == len(L), f"Two slots share one part on {block}/{app_id}"
    assert np.isfinite(V).all(), f"NaN/Inf in vertices of {block}/{app_id}"

    # Quantize positions cleanly to int16 (1 cm default, fallback scale if > 327 m)
    max_abs = float(np.abs(V).max())
    qscale = 100.0 if max_abs < 327.0 else 32000.0 / max_abs
    q = np.round(V * qscale).astype("<i2").reshape(-1, 9)
    col = np.clip(C.mean(1), 0.0, 1.0)
    col = np.clip(np.where(col <= 0.0031308, 12.92 * col, 1.055 * (np.maximum(col, 0.0) ** (1.0 / 2.4)) - 0.055) * 255.0, 0, 255).astype("u1")
    dq = np.concatenate([q.T.ravel().view("u1"), col.T.ravel(), O.view("u1")]).tobytes()
    data_b64 = base64.b64encode(gzip.compress(dq, 9)).decode()

    bids = sorted({p["building"] for p in parts})
    bi = {b: i for i, b in enumerate(bids)}
    P_rows = [
        [
            KI[p["kind"]],
            SRCS.index(p["source"]),
            bi[p["building"]],
            [round(float(b - a), 2) for a, b in zip(*p["box"])],
            [round(float((a + b) / 2.0 - m), 2) for a, b, m in zip(*p["box"], centre)],
            p.get("w"),
            p.get("h"),
            p.get("d"),
            p.get("side", ""),
            str(p.get("floor", "")),
            int(p.get("bay", 0) or 0),
            int(p.get("of", -1)),
        ]
        for p in parts
    ]
    SK = {int(s["part"]): s["kind"] for s in L}

    cnt = collections.Counter(p["kind"] for p in parts)
    tr = collections.Counter(parts[int(o)]["kind"] for o in O.tolist())
    src_by_kind: dict[str, dict[str, int]] = collections.defaultdict(lambda: collections.Counter())
    for p in parts:
        src_by_kind[p["kind"]][p["source"]] += 1
    ts = collections.Counter(p["source"] for p in parts)
    sc = collections.Counter(s["kind"] for s in L)

    bench = bench_runs.get(f"{block}/{app_id}", {})
    t = bench.get("totals", {})
    cat_rows = []
    for g_key, g_name, g_col in GROUPS:
        ks = [k for k in KINDS if K.KINDS[k][2] == g_key and cnt[k]]
        if not ks:
            continue
        cat_rows.append({"g": True, "name": g_name, "col": g_col})
        for k in ks:
            n_src = src_by_kind[k]
            tot = max(1, sum(n_src.values()))
            cat_rows.append({
                "g": False,
                "ki": KI[k],
                "name": K.KINDS[k][0],
                "zh": K.KINDS[k][1],
                "why": K.KINDS[k][3],
                "count": int(cnt[k]),
                "tris": int(tr[k]),
                "src": [int(n_src[s]) for s in SRCS],
                "pct": [round(100.0 * n_src[s] / tot, 1) for s in SRCS],
            })

    slot_rows = [
        {
            "id": s["id"],
            "part": int(s["part"]),
            "kind": s["kind"],
            "mount": s.get("mount", "flat on the front"),
            "w": float(s["w"]),
            "h": float(s["h"]),
            "above": float(s["above_pavement"]),
            "corner": [round(float(x), 2) for x in s["corner"]],
            "source": s.get("source", "rule"),
            "floor": str(s.get("floor", "")),
            "bay": int(s.get("bay") or 0),
        }
        for s in sorted(L, key=lambda s: (list(SC).index(s["kind"]), s["id"]))
    ]

    cams = cams_override if cams_override is not None else compute_cams(block, centre, V)
    short_label, long_desc = APPROACH_LABELS.get(app_id, (app_id, app_id))
    stats = {
        "soundness": t.get("soundness_mean"),
        "soundness_min": t.get("soundness_min"),
        "broken": t.get("broken"),
        "buildings": t.get("buildings", len(bids)),
        "crossing": t.get("crossing"),
        "doubled_m2": t.get("doubled_m2"),
        "fidelity": t.get("fidelity_mean"),
        "legacy_integrity": t.get("legacy_integrity_mean"),
        "condenser": int(cnt.get("condenser", 0)),
        "window_ac": int(cnt.get("air conditioner", 0)),
        "parts": len(parts),
        "kinds": len(cnt),
        "tris": len(q),
        "slots": len(L),
        "slot_counts": {k: int(sc[k]) for k in SC if sc[k]},
        "src_pct": [round(100.0 * ts[s] / max(1, len(parts)), 1) for s in SRCS],
        "floor_nodes": sum(1 for x in d.get("tree", []) if x["kind"] == "floor"),
        "bay_nodes": sum(1 for x in d.get("tree", []) if x["kind"] == "bay"),
        "of_count": sum(1 for p in parts if "of" in p),
        "unnamed": len(d.get("unnamed", [])),
        "wall_lum_bad": t.get("wall_lum_bad"),
    }

    meta = {
        "id": app_id,
        "label": short_label,
        "desc": long_desc,
        "n": len(q),
        "qscale": qscale,
        "bids": bids,
        "P": P_rows,
        "SK": SK,
        "stats": stats,
        "cat": cat_rows,
        "slots": slot_rows,
        "cams": cams,
    }
    world_v = V.reshape(-1, 3) + centre
    wb = (float(world_v[:, 0].min()), float(world_v[:, 0].max()), float(world_v[:, 2].min()), float(world_v[:, 2].max()))
    return meta, data_b64, stats, wb, centre


HTML_TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{TITLE}}</title>
<style>
:root{--bg:#f6f4ef;--ink:#23211d;--mut:#6b655b;--line:#d9d3c7;--card:#fff;--acc:#a5391f;--ok:#2f7d4d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,"Segoe UI","PingFang HK",sans-serif}
main{max-width:1240px;margin:auto;padding:28px 20px 72px}
h1{font-size:30px;line-height:1.15;margin:0 0 8px}h2{font-size:21px;margin:38px 0 8px}
p{max-width:82ch;margin:6px 0 12px}a{color:var(--acc)}.mut,small{color:var(--mut)}small{display:block;font-size:12px}
.nav{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0 14px;font-size:13.5px}
.nav a{padding:3px 8px;border:1px solid var(--line);background:var(--card);text-decoration:none;color:var(--ink)}
.nav a.cur{background:var(--ink);color:#fff;border-color:var(--ink)}
.switcher{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0 6px}
.switcher button{font-weight:600;padding:8px 14px;border:1px solid var(--ink);background:var(--card);color:var(--ink);cursor:pointer}
.switcher button.on{background:var(--ink);color:#fff}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(132px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);margin:14px 0 20px}
.stats div{background:var(--card);padding:10px 12px}.stats b{display:block;font-size:22px;font-variant-numeric:tabular-nums}.stats span{font-size:12.5px;color:var(--mut)}
.stats b.good{color:var(--ok)}.stats b.warn{color:var(--acc)}
table{border-collapse:collapse;width:100%;font-size:13.5px;background:var(--card)}td,th{border-bottom:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}thead th{position:sticky;top:0;background:#ece7dc}.g th{background:#f3efe6;padding-top:10px}
.scroll{overflow:auto;max-height:460px;border:1px solid var(--line)}
i{display:inline-block;width:11px;height:11px;margin-right:6px;vertical-align:-1px;border-radius:1px}
.bar{display:flex;width:100px;height:9px;margin-top:5px;background:#eee}.bar b{display:block;height:100%}.s0{background:#4d6f8f}.s1{background:#c98a2b}.s2{background:#b9b3a8}
button{font:inherit;font-size:13.5px;border:1px solid var(--line);background:var(--card);padding:5px 10px;cursor:pointer;color:var(--ink)}button:focus-visible{outline:2px solid var(--acc)}button.on{background:var(--ink);color:#fff}
.lk{border:0;background:none;padding:0;text-decoration:underline;text-underline-offset:3px;text-align:left;color:var(--ink);cursor:pointer}
.bt{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
#v{position:relative;height:640px;background:#cfdbe4;border:1px solid var(--line)}#v canvas{width:100%;height:100%;display:block;touch-action:none;cursor:grab}
#info{position:absolute;left:12px;top:12px;width:300px;background:#fffffff2;padding:11px 13px;border:1px solid var(--line);font-size:13.5px;max-height:55%;overflow:auto}#info h4{margin:0 0 4px;font-size:16px}#info dl{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;margin:6px 0 0}#info dt{color:var(--mut)}#info dd{margin:0;overflow-wrap:anywhere}
#leg{position:absolute;right:12px;top:12px;background:#fffffff2;border:1px solid var(--line);padding:8px 11px;font-size:12.5px}#leg:empty{display:none}
#ad{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin:10px 0}#ad label{font-size:12.5px;display:grid;gap:3px}#ad select{font:inherit;font-size:13.5px;padding:4px 6px;max-width:210px}#adn{font-size:13.5px}
#info .ch button{all:unset;cursor:pointer;text-decoration:underline;text-underline-offset:2px}
#loadov{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:#cfdbe4cc;font-weight:600;font-size:15px}
@media(max-width:760px){#v{height:500px}#info{width:auto;right:12px;top:auto;bottom:12px;max-height:42%}#leg{display:none}}
</style></head><body><main>
<h1>{{HEADING}}</h1>
<p class="mut">{{SUBTITLE}}</p>
<div class="nav">{{NAV_LINKS}}</div>
{{SWITCHER_HTML}}
<div class="stats" id="stats"></div>

<div class="bt" id="modes">
  <button data-m="0" class="on">As built</button>
  <button data-m="1">By type of part</button>
  <button data-m="2">By evidence</button>
  <button data-m="3">Places for artwork</button>
  <button id="land-tog" class="on" style="margin-left:auto">Land: ON</button>
</div>
<div id="v"><canvas aria-label="Interactive 3D view of block"></canvas><div id="info"><h4>Loading block…</h4></div><div id="leg"></div><div id="loadov">Decompressing geometry…</div></div>
<div class="bt" id="cams"></div>
<div id="ad">
  <label>Building<select id="ab"></select></label>
  <label>Front<select id="af"></select></label>
  <label>Floor<select id="al"></select></label>
  <label>Bay<select id="ay"></select></label>
  <label>Part<select id="ak"></select></label>
  <span id="adn" aria-live="polite"></span>
</div>
<p class="mut">Drag to orbit · Scroll / pinch to zoom · Shift-drag or right-drag to pan · Click any part to inspect its name, evidence, size, and address. Switching approaches keeps the exact 3D camera position and angle.</p>

<h2>Every kind of part</h2>
<p id="src-summary" class="mut"></p>
<div class="scroll" style="max-height:540px"><table><thead><tr><th>Part</th><th>Chinese</th><th>What it is</th><th class="n">Count</th><th class="n">Triangles</th><th>Evidence</th></tr></thead><tbody id="cat-body"></tbody></table></div>

<h2>Marked places for shops, signs, titles and doors</h2>
<p id="slot-summary" class="mut"></p>
<div class="bt" id="sf"></div>
<div class="scroll"><table id="st"><thead><tr><th>Slot ID (click to fly)</th><th>Kind</th><th>Fixed to</th><th>Floor / Bay</th><th class="n">W × H (m)</th><th class="n">Above pvt (m)</th><th class="n">Corner x, y, z</th><th>Evidence</th></tr></thead><tbody id="slot-body"></tbody></table></div>
</main>

{{DATA_SCRIPTS}}
<script>
const GLOBAL = {{GLOBAL_META}};
const APPS = {{APPS_META}};
(async () => {
const $ = s => document.querySelector(s);
const info = $('#info'), cv = $('#v canvas'), ov = $('#loadov'), gl = cv.getContext('webgl2', {antialias:true});
if (!gl || !window.DecompressionStream) {
  ov.style.display = 'none';
  info.innerHTML = '<h4>This browser cannot show the 3D view.</h4>Please use a current version of Chrome, Safari, or Firefox.';
  return;
}

const hex = h => [1,3,5].map(i => parseInt(h.substr(i,2), 16));
const gc = GLOBAL.groups.map(g => hex(g[1]));
const sc = ['#4d6f8f','#c98a2b','#b9b3a8'].map(hex);
const EV = ['Survey: shape from Lands Department model','Photo model: seen in photos','Rule: constructed semantic HK rule'];
const SD = {N:'North front', E:'East front', S:'South front', W:'West front'};
const FL = f => f == 'street' ? 'Street floor' : f == 'roof' ? 'Roofs and terraces' : 'Floor ' + f;

// Shader setup
const sh = (t, s) => { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); return x; };
const pr = gl.createProgram();
gl.attachShader(pr, sh(gl.VERTEX_SHADER, `#version 300 es
in vec3 p;in vec3 m;in vec3 c;in float i;uniform mat4 u;out vec3 C;flat out float F;out vec3 Nr;void main(){gl_Position=u*vec4(p,1.);C=c;F=i;Nr=m;}`));
gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, `#version 300 es
precision highp float;in vec3 C;in vec3 Nr;flat in float F;uniform float pk;out vec4 O;void main(){if(pk>.5){float i=F+1.;O=vec4(mod(i,256.),mod(floor(i/256.),256.),floor(i/65536.),255.)/255.;}else{vec3 N=normalize(Nr);float l=.62+.38*max(dot(N,normalize(vec3(-.45,.75,.6))),0.)+.1*N.y;O=vec4(C*l,1.);}}`));
gl.linkProgram(pr); gl.useProgram(pr);

const makeBuf = (nm, s, ty, nz) => {
  const b = gl.createBuffer(), l = gl.getAttribLocation(pr, nm);
  gl.bindBuffer(gl.ARRAY_BUFFER, b);
  gl.enableVertexAttribArray(l);
  gl.vertexAttribPointer(l, s == 4 ? 3 : s, ty, nz, s == 4 ? 4 : 0, 0);
  return {b, l, s, ty, nz};
};
const bP = makeBuf('p', 3, gl.FLOAT, false);
const bN = makeBuf('m', 4, gl.BYTE, true);
const bI = makeBuf('i', 1, gl.FLOAT, false);
const bC = makeBuf('c', 4, gl.UNSIGNED_BYTE, true);
const U = gl.getUniformLocation(pr, 'u'), PK = gl.getUniformLocation(pr, 'pk');
gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE);

// State
const cache = new Map();
let cur = null, land = null, showLand = true, mode = 0, sel = -1, selLand = -1, hk = -1, hs = null, slotFilter = '';
let T = [0,30,0], yaw = 0, pit = .4, D = 200;
const LAND_ID_BASE = 0xF00000;
const landCols = (GLOBAL.landKinds || []).map(k => hex(k[3]));
const bLP = makeBuf('p', 3, gl.FLOAT, false);
const bLN = makeBuf('m', 4, gl.BYTE, true);
const bLI = makeBuf('i', 1, gl.FLOAT, false);
const bLC = makeBuf('c', 4, gl.UNSIGNED_BYTE, true);
function rebindMain() {
  for (const b of [bP, bN, bI, bC]) {
    gl.bindBuffer(gl.ARRAY_BUFFER, b.b);
    gl.vertexAttribPointer(b.l, b.s == 4 ? 3 : b.s, b.ty, b.nz, b.s == 4 ? 4 : 0, 0);
  }
}
function rebindLand() {
  for (const b of [bLP, bLN, bLI, bLC]) {
    gl.bindBuffer(gl.ARRAY_BUFFER, b.b);
    gl.vertexAttribPointer(b.l, b.s == 4 ? 3 : b.s, b.ty, b.nz, b.s == 4 ? 4 : 0, 0);
  }
}

async function decodeLand() {
  const el = document.getElementById('d_land');
  if (!el || !GLOBAL.land) return null;
  const LM = GLOBAL.land, n = LM.n, qs = LM.qscale;
  const raw = Uint8Array.from(atob(el.textContent), c => c.charCodeAt(0));
  const buf = await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const q = new Int16Array(buf, 0, n * 9), ci = new Uint8Array(buf, n * 18, n);
  const V = new Float32Array(n * 9), Nn = new Int8Array(n * 12), C = new Uint8Array(n * 12), I = new Float32Array(n * 3);
  for (let t = 0; t < n; t++) {
    for (let k = 0; k < 9; k++) V[t*9+k] = q[k*n+t] / qs;
    const a = t * 9;
    const ux = V[a+3]-V[a], uy = V[a+4]-V[a+1], uz = V[a+5]-V[a+2];
    const vx = V[a+6]-V[a], vy = V[a+7]-V[a+1], vz = V[a+8]-V[a+2];
    let x = uy*vz - uz*vy, y = uz*vx - ux*vz, z = ux*vy - uy*vx;
    const l = Math.hypot(x, y, z) || 1;
    if (y < 0 && Math.abs(y) > 0.5 * l) { x = -x; y = -y; z = -z; }
    const pid = LAND_ID_BASE + ci[t];
    for (let k = 0; k < 3; k++) { Nn.set([x/l*127, y/l*127, z/l*127, 0], (t*3+k)*4); I[t*3+k] = pid; }
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, bLP.b); gl.bufferData(gl.ARRAY_BUFFER, V, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bLN.b); gl.bufferData(gl.ARRAY_BUFFER, Nn, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bLI.b); gl.bufferData(gl.ARRAY_BUFFER, I, gl.STATIC_DRAW);
  return {LM, n, ci, C};
}
function paintLand() {
  if (!land) return;
  const {n, ci, C} = land;
  for (let t = 0; t < n; t++) {
    const k = ci[t];
    let c = mode == 3 ? [216, 214, 210] : landCols[k];
    if (selLand == k) c = [255, 60, 40];
    else if (hk >= 0 || hs) c = c.map(x => x * .55 + 95);
    for (let j = 0; j < 3; j++) C.set([c[0], c[1], c[2], 255], (t*3+j)*4);
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, bLC.b); gl.bufferData(gl.ARRAY_BUFFER, C, gl.DYNAMIC_DRAW);
}
function updateLegend() {
  const row = c => `<div><i style="background:${c[1]}"></i>${c[0]}</div>`;
  if (mode == 1) $('#leg').innerHTML = GLOBAL.groups.map(row).join('');
  else if (mode == 2) $('#leg').innerHTML = [['Survey shape','#4d6f8f'],['Photo model','#c98a2b'],['General rule','#b9b3a8']].map(row).join('');
  else if (mode == 3) $('#leg').innerHTML = Object.entries(GLOBAL.SC).map(row).join('');
  else if (land && showLand) $('#leg').innerHTML = '<div style="font-weight:600;margin-bottom:2px">Land surfaces</div>' + GLOBAL.landKinds.map(k => row([k[0], k[3]])).join('');
  else $('#leg').innerHTML = '';
}

async function decodeApp(appIdx) {
  if (cache.has(appIdx)) return cache.get(appIdx);
  const M = APPS[appIdx];
  const el = document.getElementById('d_' + appIdx);
  const raw = Uint8Array.from(atob(el.textContent), c => c.charCodeAt(0));
  const buf = await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const n = M.n, qs = M.qscale;
  const q = new Int16Array(buf, 0, n * 9), co = new Uint8Array(buf, n * 18, n * 3), o = new Int32Array(buf.slice(n * 21));
  const V = new Float32Array(n * 9), Nn = new Int8Array(n * 12), C = new Uint8Array(n * 12), I = new Float32Array(n * 3);
  for (let t = 0; t < n; t++) {
    for (let k = 0; k < 9; k++) V[t*9+k] = q[k*n+t] / qs;
    const a = t * 9;
    const ux = V[a+3]-V[a], uy = V[a+4]-V[a+1], uz = V[a+5]-V[a+2];
    const vx = V[a+6]-V[a], vy = V[a+7]-V[a+1], vz = V[a+8]-V[a+2];
    const x = uy*vz - uz*vy, y = uz*vx - ux*vz, z = ux*vy - uy*vx;
    const l = Math.hypot(x, y, z) || 1;
    for (let k = 0; k < 3; k++) { Nn.set([x/l*127, y/l*127, z/l*127, 0], (t*3+k)*4); I[t*3+k] = o[t]; }
  }
  const obj = {M, n, co, o, V, Nn, C, I};
  cache.set(appIdx, obj);
  return obj;
}

const eye = () => [T[0]+D*Math.cos(pit)*Math.sin(yaw), T[1]+D*Math.sin(pit), T[2]+D*Math.cos(pit)*Math.cos(yaw)];
const cross = (a,b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const nrm = a => { const l = Math.hypot(...a) || 1; return a.map(x => x/l); };
const axes = () => { const z = nrm(eye().map((x,i) => x - T[i])), x = nrm(cross([0,1,0], z)); return [x, cross(z,x), z]; };
function mat() {
  const [x,y,z] = axes(), e = eye(), f = 1/Math.tan(.5), as = cv.width / Math.max(1, cv.height);
  const N = .3, F = 900, A = (F+N)/(N-F), B = 2*F*N/(N-F);
  return new Float32Array([f/as*x[0],f*y[0],A*z[0],-z[0], f/as*x[1],f*y[1],A*z[1],-z[1], f/as*x[2],f*y[2],A*z[2],-z[2], -f/as*dot(x,e),-f*dot(y,e),-A*dot(z,e)+B,dot(z,e)]);
}
let q_ = 0;
function render(p) {
  if (!cur) return;
  gl.viewport(0, 0, cv.width, cv.height);
  gl.clearColor(...(p ? [0,0,0,0] : [.81,.86,.9,1]));
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.uniformMatrix4fv(U, false, mat());
  gl.uniform1f(PK, p ? 1 : 0);
  if (land && showLand) {
    gl.disable(gl.CULL_FACE);
    gl.enable(gl.POLYGON_OFFSET_FILL);
    gl.polygonOffset(1, 1);
    rebindLand();
    gl.drawArrays(gl.TRIANGLES, 0, land.n * 3);
    gl.disable(gl.POLYGON_OFFSET_FILL);
    gl.enable(gl.CULL_FACE);
  }
  rebindMain();
  gl.drawArrays(gl.TRIANGLES, 0, cur.n * 3);
}
function draw() {
  if (q_) return; q_ = 1;
  requestAnimationFrame(() => {
    q_ = 0;
    const r = Math.min(devicePixelRatio || 1, 2), w = cv.clientWidth * r | 0, h = cv.clientHeight * r | 0;
    if (cv.width != w || cv.height != h) { cv.width = w; cv.height = h; }
    render(0);
  });
}
function look(e, t) {
  T = [...t];
  const d = e.map((x,i) => x - t[i]);
  D = Math.max(2, Math.hypot(...d));
  pit = Math.max(-.6, Math.min(1.5, Math.asin(Math.max(-1, Math.min(1, d[1] / D)))));
  yaw = Math.atan2(d[0], d[2]);
  draw();
}

function paint() {
  if (!cur) return;
  const {M, n, co, o, C} = cur;
  for (let t = 0; t < n; t++) {
    const pid = o[t], p = M.P[pid], s = M.SK[pid];
    let c;
    if (mode == 1) c = gc[GLOBAL.kinds[p[0]][3]];
    else if (mode == 2) c = sc[p[1]];
    else if (s) c = hex(GLOBAL.SC[s]);
    else if (mode == 3) c = [205,203,198];
    else c = [co[t], co[n+t], co[2*n+t]];
    if (sel == pid || hk == p[0] || (hs && hs[pid])) c = [255,40,30];
    else if (hk >= 0 || hs) c = c.map(x => x * .35 + 140);
    for (let k = 0; k < 3; k++) C.set([c[0], c[1], c[2], 255], (t*3+k)*4);
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, bC.b);
  gl.bufferData(gl.ARRAY_BUFFER, C, gl.DYNAMIC_DRAW);
  paintLand();
  draw();
}

const fb = gl.createFramebuffer(), tx = gl.createTexture(), rb = gl.createRenderbuffer();
function pick(x, y) {
  const w = cv.width, h = cv.height;
  gl.bindTexture(gl.TEXTURE_2D, tx);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.bindRenderbuffer(gl.RENDERBUFFER, rb);
  gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, w, h);
  gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tx, 0);
  gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb);
  render(1);
  const a = new Uint8Array(4), r = cv.getBoundingClientRect();
  gl.readPixels((x - r.left) / r.width * w | 0, h - 1 - ((y - r.top) / r.height * h | 0), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, a);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  return a[0] + a[1]*256 + a[2]*65536 - 1;
}

const ok = (p, q) => (q.b == null || p[2] == q.b) && (!q.f || p[8] == q.f) && (!q.l || p[9] == q.l) && (!q.y || p[10] == q.y) && (q.k == null || p[0] == q.k);
function chain(i) {
  const M = cur.M, p = M.P[i], c = [[M.bids[p[2]], {b:p[2]}]], q = {b:p[2]};
  if (p[8]) { q.f = p[8]; c.push([SD[p[8]] || p[8], {...q}]); }
  if (p[9]) { q.l = p[9]; c.push([FL(p[9]), {...q}]); }
  if (p[10]) { q.y = p[10]; c.push([(p[9] == 'street' ? 'Shop place ' : 'Bay ') + p[10], {...q}]); }
  const up = [];
  for (let j = p[11]; j >= 0; j = M.P[j][11]) up.unshift([GLOBAL.kinds[M.P[j][0]][0], {i:j}]);
  return c.concat(up);
}
function mark(q) {
  sel = -1; hk = -1;
  hs = Uint8Array.from(cur.M.P, p => ok(p, q) ? 1 : 0);
  paint();
  return hs.reduce((a, x) => a + x, 0);
}
function show(i) {
  sel = -1; selLand = -1; hk = -1; hs = null;
  if (!cur) return;
  const M = cur.M;
  if (i >= LAND_ID_BASE && land) {
    const li = i - LAND_ID_BASE;
    const lk = GLOBAL.landKinds[li];
    if (lk) {
      selLand = li;
      info.innerHTML = `<h4>${lk[0]} <span lang="zh-Hant">${lk[1]}</span></h4>${lk[2]}<dl><dt>Source</dt><dd>HyD CSDI pavement polygons + LandsD TERRAIN(TB)</dd></dl>`;
      paint();
      return;
    }
  }
  sel = i;
  if (i < 0 || i >= M.P.length) {
    info.innerHTML = '<h4>' + M.label + '</h4>Click any building part or ground surface (carriageway, footway, kerb, lane, terrain) to inspect it.';
  } else {
    const p = M.P[i], k = GLOBAL.kinds[p[0]], s = M.SK[i];
    const sz = p[5] != null || p[6] != null ? [p[5], p[6], p[7]].map((x,j) => x != null ? ['wide ','high ','deep '][j] + x + ' m' : '').filter(Boolean).join(', ') : 'about ' + p[3].map(x => x.toFixed(1)).join(' × ') + ' m';
    info.innerHTML = `<h4>${s ? 'Artwork slot: ' + s : k[0]} <span lang="zh-Hant">${k[1]}</span></h4>${k[2]}<dl><dt>Evidence</dt><dd>${EV[p[1]]}</dd><dt>Size</dt><dd>${sz}</dd><dt>Address</dt><dd class="ch">${chain(i).map((c,j) => `<button data-j="${j}">${c[0]}</button>`).join(' › ')}</dd></dl>`;
    info.querySelectorAll('.ch button').forEach(b => b.onclick = () => { const c = chain(i)[+b.dataset.j]; c[1].i != null ? show(c[1].i) : fill(c[1]); });
  }
  paint();
}
function allKind(k) {
  sel = -1; hk = k; hs = null;
  const c = GLOBAL.kinds[k], m = cur.M.P.filter(p => p[0] == k).length;
  info.innerHTML = `<h4>${c[0]} <span lang="zh-Hant">${c[1]}</span></h4>${c[2]}<dl><dt>In ${cur.M.label}</dt><dd>${m.toLocaleString()} parts shown in red</dd></dl>`;
  paint();
}
function slotDir(i) {
  const {n, o, Nn} = cur;
  for (let t = 0; t < n; t++) if (o[t] == i) return Math.atan2(Nn[t*12], Nn[t*12+2]);
  return 0;
}

const AD = {b:$('#ab'), f:$('#af'), l:$('#al'), y:$('#ay'), k:$('#ak')}, key = {b:2, f:8, l:9, y:10, k:0};
function lists(q) {
  const M = cur.M;
  for (const a in AD) {
    const r = {...q}; delete r[a];
    const v = [...new Set(M.P.filter(p => ok(p, r)).map(p => p[key[a]]))].filter(x => x !== '' && !(a == 'y' && !x));
    const num = x => x == 'street' ? -1 : x == 'roof' ? 999 : +x;
    v.sort((x,y) => a == 'k' ? GLOBAL.kinds[x][0].localeCompare(GLOBAL.kinds[y][0]) : a == 'f' ? 'NESW'.indexOf(x) - 'NESW'.indexOf(y) : num(x) - num(y));
    AD[a].innerHTML = '<option value="">Any</option>' + v.map(x => `<option value="${x}">${a == 'b' ? M.bids[x] : a == 'f' ? (SD[x] || x) : a == 'l' ? FL(x) : a == 'k' ? GLOBAL.kinds[x][0] : x}</option>`).join('');
    AD[a].value = q[a] ?? '';
  }
}
function fill(q) {
  lists(q);
  if (!Object.keys(q).length) { $('#adn').textContent = ''; return show(-1); }
  const m = mark(q);
  $('#adn').textContent = m.toLocaleString() + (m == 1 ? ' part' : ' parts') + ' in red';
  info.innerHTML = `<h4>Found by address</h4>${m.toLocaleString()} parts shown in red.`;
}
for (const a in AD) AD[a].onchange = () => {
  const q = {};
  for (const b in AD) if (AD[b].value !== '') q[b] = (b == 'b' || b == 'y' || b == 'k') ? +AD[b].value : AD[b].value;
  fill(q);
};

function renderTablesAndStats(M) {
  const s = M.stats;
  const fmt = (v, suf='') => v == null ? '—' : v + suf;
  const acRatio = s.window_ac ? (s.condenser / s.window_ac).toFixed(2) + '×' : (s.condenser ? '∞' : '—');
  const brkCls = s.broken === 0 ? 'good' : (s.broken != null && s.broken > 0 ? 'warn' : '');
  const crsCls = s.crossing === 0 ? 'good' : (s.crossing != null && s.crossing > 0 ? 'warn' : '');
  $('#stats').innerHTML = `
    <div><b class="${s.soundness >= 95 ? 'good' : ''}">${fmt(s.soundness)}</b><span>Soundness / 100 (min ${fmt(s.soundness_min)})</span></div>
    <div><b class="${brkCls}">${s.broken == null ? '—' : s.broken + ' of ' + s.buildings}</b><span>Buildings broken</span></div>
    <div><b class="${crsCls}">${fmt(s.crossing)}</b><span>Crossing pairs (dbl ${fmt(s.doubled_m2, ' m²')})</span></div>
    <div><b>${s.condenser.toLocaleString()} / ${s.window_ac.toLocaleString()}</b><span>ACOutdoorUnit / WindowAC (${acRatio})</span></div>
    <div><b>${fmt(s.fidelity)}</b><span>Fidelity / 100 (info only)</span></div>
    <div><b>${fmt(s.legacy_integrity)}</b><span>Legacy integrity / 100</span></div>
    <div><b>${s.parts.toLocaleString()}</b><span>Named parts (${s.kinds} kinds)</span></div>
    <div><b>${s.slots.toLocaleString()}</b><span>Artwork slots (${s.floor_nodes} floors, ${s.bay_nodes} bays)</span></div>
    <div><b>${s.tris.toLocaleString()}</b><span>Triangles (limit 250k)</span></div>
  `;
  $('#src-summary').textContent = `${M.label}: survey ${s.src_pct[0]}%, photo model ${s.src_pct[1]}%, general rule ${s.src_pct[2]}%. ${s.of_count.toLocaleString()} parts belong to a parent part; ${s.unnamed} unnamed survey shapes.`;
  $('#cat-body').innerHTML = M.cat.map(r => {
    if (r.g) return `<tr class="g"><th colspan="6"><i style="background:${r.col}"></i>${r.name}</th></tr>`;
    const bar = r.pct.map((p,i) => p ? `<b class="s${i}" style="width:${p}%" title="${GLOBAL.srcs[i]}: ${r.src[i]}"></b>` : '').join('');
    return `<tr><td><button class="lk" data-k="${r.ki}">${r.name}</button></td><td lang="zh-Hant">${r.zh}</td><td>${r.why}</td><td class="n">${r.count.toLocaleString()}</td><td class="n">${r.tris.toLocaleString()}</td><td><span class="bar">${bar}</span></td></tr>`;
  }).join('');

  const slotTxt = Object.entries(s.slot_counts).map(([k,v]) => `${v} ${k}`).join(', ') || 'none';
  $('#slot-summary').textContent = `${s.slots} artwork places: ${slotTxt}. Click any row ID to fly directly to that slot face.`;
  slotFilter = '';
  const btns = `<button data-f="" class="on">All ${s.slots}</button>` + Object.entries(GLOBAL.SC).filter(([k]) => s.slot_counts[k]).map(([k,col]) => `<button data-f="${k}"><i style="background:${col}"></i>${k} ${s.slot_counts[k]}</button>`).join('');
  $('#sf').innerHTML = btns;
  $('#slot-body').innerHTML = M.slots.map(sl => `<tr data-kind="${sl.kind}"><td><button class="lk" data-p="${sl.part}">${sl.id}</button></td><td><i style="background:${GLOBAL.SC[sl.kind]}"></i>${sl.kind}</td><td>${sl.mount}</td><td>${sl.floor || '—'}${sl.bay ? ' / ' + sl.bay : ''}</td><td class="n">${sl.w.toFixed(2)} × ${sl.h.toFixed(2)}</td><td class="n">${sl.above.toFixed(2)}</td><td class="n">${sl.corner.join(', ')}</td><td>${sl.source}</td></tr>`).join('');

  $('#sf').querySelectorAll('button').forEach(b => b.onclick = () => {
    slotFilter = b.dataset.f;
    $('#sf').querySelectorAll('button').forEach(x => x.classList.toggle('on', x == b));
    document.querySelectorAll('#slot-body tr').forEach(tr => tr.hidden = slotFilter && tr.dataset.kind != slotFilter);
  });
  document.querySelectorAll('.lk').forEach(b => b.onclick = () => {
    $('#v').scrollIntoView({block:'center'});
    if (b.dataset.k != null) return allKind(+b.dataset.k);
    const i = +b.dataset.p, p = M.P[i];
    T = [...p[4]];
    const d = p[3];
    yaw = slotDir(i); pit = .06;
    D = Math.max(7, Math.max(...d) * 2.2);
    show(i);
  });
}

async function activate(appIdx, resetCam) {
  ov.style.display = 'flex';
  ov.textContent = 'Loading ' + APPS[appIdx].label + '…';
  await new Promise(r => setTimeout(r, 10));
  cur = await decodeApp(appIdx);
  gl.bindBuffer(gl.ARRAY_BUFFER, bP.b); gl.bufferData(gl.ARRAY_BUFFER, cur.V, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bN.b); gl.bufferData(gl.ARRAY_BUFFER, cur.Nn, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER, bI.b); gl.bufferData(gl.ARRAY_BUFFER, cur.I, gl.STATIC_DRAW);
  sel = -1; hk = -1; hs = null;
  document.querySelectorAll('#sw button').forEach((b, i) => b.classList.toggle('on', i == appIdx));
  renderTablesAndStats(cur.M);
  lists({});
  $('#adn').textContent = '';
  const camsBox = $('#cams');
  if (!camsBox.children.length) {
    cur.M.cams.forEach(c => {
      const b = document.createElement('button');
      b.textContent = c[0];
      b.onclick = () => look(c[1], c[2]);
      camsBox.appendChild(b);
    });
  }
  if (resetCam) look(cur.M.cams[0][1], cur.M.cams[0][2]);
  show(-1);
  ov.style.display = 'none';
}

// Controls
const pt = new Map(); let mv = 0, pd = 0;
cv.onpointerdown = e => { cv.setPointerCapture(e.pointerId); pt.set(e.pointerId, [e.clientX, e.clientY]); mv = 0; pd = 0; };
cv.onpointermove = e => {
  const a = pt.get(e.pointerId); if (!a) return;
  const dx = e.clientX - a[0], dy = e.clientY - a[1];
  mv += Math.abs(dx) + Math.abs(dy);
  pt.set(e.pointerId, [e.clientX, e.clientY]);
  if (pt.size == 2) {
    const [b, c] = [...pt.values()], l = Math.hypot(b[0]-c[0], b[1]-c[1]);
    if (pd) D = Math.max(2, Math.min(500, D * pd / l));
    pd = l;
  } else if (e.shiftKey || e.buttons == 2) {
    const [x, y] = axes(), s = D / Math.max(1, cv.clientHeight);
    T = T.map((t, i) => t - x[i]*dx*s + y[i]*dy*s);
  } else {
    yaw -= dx * .005;
    pit = Math.max(-.6, Math.min(1.5, pit + dy * .005));
  }
  draw();
};
cv.onpointerup = e => { pt.delete(e.pointerId); if (mv < 5) show(pick(e.clientX, e.clientY)); };
cv.onpointercancel = e => pt.delete(e.pointerId);
cv.oncontextmenu = e => e.preventDefault();
cv.addEventListener('wheel', e => { e.preventDefault(); D = Math.max(2, Math.min(500, D * Math.exp(e.deltaY * .001))); draw(); }, {passive:false});
addEventListener('resize', draw);

document.querySelectorAll('#modes button[data-m]').forEach(b => b.onclick = () => {
  mode = +b.dataset.m; hk = -1; selLand = -1;
  document.querySelectorAll('#modes button[data-m]').forEach(x => x.classList.toggle('on', x == b));
  updateLegend();
  paint();
});
const ltBtn = $('#land-tog');
if (ltBtn) {
  if (!GLOBAL.land) ltBtn.style.display = 'none';
  ltBtn.onclick = () => {
    showLand = !showLand;
    ltBtn.textContent = showLand ? 'Land: ON' : 'Land: OFF';
    ltBtn.classList.toggle('on', showLand);
    updateLegend();
    draw();
  };
}

document.querySelectorAll('#sw button').forEach(b => b.onclick = () => activate(+b.dataset.idx, false));
land = await decodeLand();
updateLegend();
await activate(0, true);
window.V_ = {pick, show, allKind, look, activate, fill, chain, APPS, getState: () => ({cur: cur?.M.id, T, yaw, pit, D, mode, sel, selLand, showLand, landTris: land?.n || 0})};
})();
</script></body></html>
"""


def write_html(
    out_path: Path,
    title: str,
    heading: str,
    subtitle: str,
    nav_links: str,
    apps_meta: list[dict],
    apps_data: list[str],
    is_switcher: bool,
    land_meta: dict | None = None,
    land_data: str = "",
) -> float:
    switcher_html = ""
    if is_switcher:
        btns = "".join(
            f'<button data-idx="{i}" class="{"on" if i == 0 else ""}">{html.escape(m["label"])}</button>'
            for i, m in enumerate(apps_meta)
        )
        switcher_html = f'<div class="switcher" id="sw">{btns}</div>'
    data_scripts = "\n".join(
        [f'<script id="d_{i}" type="text/plain">{d}</script>' for i, d in enumerate(apps_data)]
        + ([f'<script id="d_land" type="text/plain">{land_data}</script>'] if (land_meta and land_data) else [])
    )
    global_meta = json.dumps(
        {
            "kinds": KINDS_META,
            "groups": GROUPS_META,
            "srcs": SRCS,
            "SC": SC,
            "land": land_meta,
            "landKinds": LAND_META if land_meta else [],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    apps_json = json.dumps(apps_meta, ensure_ascii=False, separators=(",", ":"))
    doc = (
        HTML_TEMPLATE
        .replace("{{TITLE}}", html.escape(title))
        .replace("{{HEADING}}", html.escape(heading))
        .replace("{{SUBTITLE}}", html.escape(subtitle))
        .replace("{{NAV_LINKS}}", nav_links)
        .replace("{{SWITCHER_HTML}}", switcher_html)
        .replace("{{DATA_SCRIPTS}}", data_scripts)
        .replace("{{GLOBAL_META}}", global_meta)
        .replace("{{APPS_META}}", apps_json)
    )
    assert "{{" not in doc.split("<script")[0], "Unresolved template token!"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc)
    return len(doc) / 1e6


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("block", default="block_-7_-2", nargs="?")
    ap.add_argument("--approaches", nargs="+", default=["approach1_typology", "approach2_grammar", "approach3_bay_assembly"])
    ap.add_argument("--include-baseline", action="store_true")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--commit-copy", type=Path, default=None, help="Also write a self-contained switcher copy without sibling nav links")
    a = ap.parse_args()

    bench_p = CMP_DIR / "benchmark_v2.json"
    bench_runs = json.loads(bench_p.read_text()).get("runs", {}) if bench_p.exists() else {}

    app_ids = list(a.approaches)
    if a.include_baseline and "baseline" not in app_ids:
        app_ids.append("baseline")

    packed: list[tuple[str, dict, str, dict]] = []
    shared_cams = None
    wbounds = None
    centre_ref = None
    for app_id in app_ids:
        meta, data_b64, stats, wb, ctr = pack_approach(a.block, app_id, bench_runs, cams_override=shared_cams)
        if shared_cams is None:
            shared_cams = meta["cams"]
        if centre_ref is None:
            centre_ref = ctr
        wbounds = wb if wbounds is None else (min(wbounds[0], wb[0]), max(wbounds[1], wb[1]), min(wbounds[2], wb[2]), max(wbounds[3], wb[3]))
        packed.append((app_id, meta, data_b64, stats))
        print(f"  packed {a.block}/{app_id}: {stats['parts']:,} parts, {stats['slots']} slots {stats['slot_counts']}, {stats['tris']:,} tris, b64={len(data_b64)/1e6:.2f} MB")

    land_meta, land_b64 = (pack_land(a.block, centre_ref, wbounds) if (centre_ref is not None and wbounds is not None) else (None, ""))
    if land_meta:
        print(f"  packed {a.block}/land: {land_meta['n']:,} tris {land_meta['counts']}, b64={len(land_b64)/1e6:.2f} MB")

    # Build nav links shared across all files
    switcher_name = f"{a.block}_interactive_compare.html"
    def make_nav(cur_name: str) -> str:
        items = [f'<a href="{switcher_name}" class="{"cur" if cur_name == switcher_name else ""}">Live Switcher</a>']
        for app_id, meta, _, _ in packed:
            if app_id == "baseline":
                continue
            fn = f"{a.block}_{app_id}.html"
            items.append(f'<a href="{fn}" class="{"cur" if cur_name == fn else ""}">{html.escape(meta["label"])}</a>')
        return "".join(items)

    written = []
    # 1. Standalone viewer per parametric approach
    for app_id, meta, data_b64, stats in packed:
        if app_id == "baseline":
            continue
        fn = f"{a.block}_{app_id}.html"
        mb = write_html(
            a.out_dir / fn,
            title=f"{a.block} — {meta['label']} (interactive 3D)",
            heading=f"{a.block} — {meta['label']}",
            subtitle=f"{meta['desc']} · Zero hand-authored parts/*.json · Interactive WebGL2 viewer modeled on commit 53c953db.",
            nav_links=make_nav(fn),
            apps_meta=[meta],
            apps_data=[data_b64],
            is_switcher=False,
            land_meta=land_meta,
            land_data=land_b64,
        )
        written.append((fn, mb))
        print(f"  wrote {a.out_dir / fn} ({mb:.2f} MB)")

    # 2. Combined live switcher (auto-drop baseline if total HTML > 18 MB)
    sw_items = list(packed)
    est_bytes = sum(len(d) for _, _, d, _ in sw_items)
    if est_bytes > 18_000_000 and any(x[0] == "baseline" for x in sw_items):
        print(f"  switcher est {est_bytes/1e6:.1f} MB > 18 MB; dropping baseline from switcher (standalone A1/A2/A3 kept).")
        sw_items = [x for x in sw_items if x[0] != "baseline"]

    sw_mb = write_html(
        a.out_dir / switcher_name,
        title=f"{a.block} — Interactive Comparison ({len(sw_items)}-way)",
        heading=f"{a.block} — Interactive Parametric Comparison",
        subtitle=f"Switch live between {', '.join(m['label'] for _, m, _, _ in sw_items)} while preserving the exact 3D camera pose · Modeled on commit 53c953db.",
        nav_links=make_nav(switcher_name),
        apps_meta=[m for _, m, _, _ in sw_items],
        apps_data=[d for _, _, d, _ in sw_items],
        is_switcher=True,
        land_meta=land_meta,
        land_data=land_b64,
    )
    written.append((switcher_name, sw_mb))
    print(f"  wrote {a.out_dir / switcher_name} ({sw_mb:.2f} MB)")

    if a.commit_copy is not None:
        cc_mb = write_html(
            a.commit_copy,
            title=f"{a.block} — Interactive Comparison ({len(sw_items)}-way)",
            heading=f"{a.block} — Interactive Parametric Comparison",
            subtitle=f"Self-contained {len(sw_items)}-way viewer: {', '.join(m['label'] for _, m, _, _ in sw_items)} · Modeled on commit 53c953db · Zero Street View images.",
            nav_links="",
            apps_meta=[m for _, m, _, _ in sw_items],
            apps_data=[d for _, _, d, _ in sw_items],
            is_switcher=True,
            land_meta=land_meta,
            land_data=land_b64,
        )
        print(f"  wrote commit copy {a.commit_copy} ({cc_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
