#!/usr/bin/env python3
"""Build a 3D terrain-draped official HK CSDI Carriageway + Footway + Kerb mesh for a block.

Reads:
  - tools/source/city/csdi/<block>/hyd_pavement_polygons.geojson (LVL == 0 ground level)
  - assets/map_data/terrain_heights.bin (surveyed 2 m LandsD DEM)
  - assets/map_data/district.json (projection)

Produces (pure Python + Shapely 2.2 constrained_delaunay_triangles, ~0.3 s runtime):
  - assets/city/csdi_roads/<block>_csdi_roads.obj
  - assets/city/csdi_roads/<block>_csdi_roads.mtl
  - assets/city/csdi_roads/<block>_csdi_roads_meta.json

Materials follow official HyD CSDI SUR_TYPE_1 & PAVER_TYPE codes:
  - cw_asphalt     : FEAT_TYPE=1 Carriageway (matte charcoal asphalt)
  - fw_clay_brick  : FEAT_TYPE=2 Footway, PAVER_TYPE='C' (warm HK red-brick pavers)
  - fw_stone_slab  : FEAT_TYPE=2 Footway, concrete/other (grey stone slab)
  - lane_concrete  : FEAT_TYPE=6 Side/Back Lane (weathered concrete)
  - kerb_granite   : Vertical 14 cm dressed-granite kerb skirt walls around footways

Usage:
  .venv-city/bin/python tools/city/build_csdi_roads.py block_-1_1
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon, shape
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[2]

MAT_DEFS = {
    "cw_asphalt":    (0.22, 0.24, 0.27),
    "fw_clay_brick": (0.61, 0.37, 0.31),
    "fw_stone_slab": (0.60, 0.59, 0.56),
    "lane_concrete": (0.47, 0.46, 0.43),
    "kerb_granite":  (0.44, 0.43, 0.41),
}


class _TerrainDEM:
    def __init__(self, meta: dict):
        self.ox = float(meta["origin"][0])
        self.oz = float(meta["origin"][1])
        self.step = float(meta["step"])
        self.nx = int(meta["nx"])
        self.nz = int(meta["nz"])
        rel = str(meta["file"]).replace("res://", "")
        self.h = np.fromfile(ROOT / rel, dtype=np.float32).reshape((self.nz, self.nx))

    def sample(self, x: float, z: float) -> float:
        fx = max(0.0, min(self.nx - 1.001, (x - self.ox) / self.step))
        fz = max(0.0, min(self.nz - 1.001, (z - self.oz) / self.step))
        ix, iz = int(fx), int(fz)
        tx, tz = fx - ix, fz - iz
        h00 = float(self.h[iz, ix])
        h10 = float(self.h[iz, ix + 1])
        h01 = float(self.h[iz + 1, ix])
        h11 = float(self.h[iz + 1, ix + 1])
        return (h00 * (1 - tx) + h10 * tx) * (1 - tz) + (h01 * (1 - tx) + h11 * tx) * tz


def _subdivide_ring(coords: list, max_seg: float = 3.5) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    n = len(coords) - 1 if len(coords) > 1 and coords[0] == coords[-1] else len(coords)
    for i in range(n):
        ax, az = float(coords[i][0]), float(coords[i][1])
        bx, bz = float(coords[(i + 1) % n][0]), float(coords[(i + 1) % n][1])
        d = math.hypot(bx - ax, bz - az)
        steps = max(1, int(math.ceil(d / max_seg)))
        for s in range(steps):
            t = s / steps
            out.append((ax + (bx - ax) * t, az + (bz - az) * t))
    return out


def _iter_polys(g):
    if g is None or g.is_empty:
        return
    if g.geom_type == "Polygon":
        yield g
    elif hasattr(g, "geoms"):
        for sub in g.geoms:
            yield from _iter_polys(sub)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    ap.add_argument("--kerb-height", type=float, default=0.14, help="Raised footway kerb height in meters (default: 0.14)")
    args = ap.parse_args()

    gj_p = ROOT / "tools/source/city/csdi" / args.block / "hyd_pavement_polygons.geojson"
    if not gj_p.exists():
        raise SystemExit(f"Missing {gj_p}")
    gj = json.loads(gj_p.read_text(encoding="utf-8"))
    dist_data = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    dem = _TerrainDEM(dist_data["terrain"])
    proj = dist_data["projection"]
    lon0, lat0 = float(proj["origin"][0]), float(proj["origin"][1])
    mx, mz = float(proj["x_m_per_deg"]), float(proj["z_m_per_deg"])

    def to_xz(lon, lat, z=None):
        return ((lon - lon0) * mx, -(lat - lat0) * mz)

    verts: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    tris_by_mat: dict[str, list[tuple[int, int, int]]] = {k: [] for k in MAT_DEFS}

    def add_v(x: float, y: float, z: float) -> int:
        verts.append((x, y, z))
        uvs.append((x * 0.25, z * 0.25))
        return len(verts)  # 1-based OBJ index

    poly_count = 0
    for f in gj.get("features", []):
        props = f.get("properties") or {}
        if int(props.get("LVL") or 0) != 0:
            continue
        ft = int(props.get("FEAT_TYPE") or 0)
        if ft not in (1, 2, 6):
            continue
        paver = str(props.get("PAVER_TYPE") or "")
        if ft == 1:
            mat, y_off = "cw_asphalt", 0.03
        elif ft == 2:
            mat = "fw_clay_brick" if paver == "C" else "fw_stone_slab"
            y_off = 0.03 + args.kerb_height
        else:
            mat, y_off = "lane_concrete", 0.08

        g = transform(to_xz, shape(f["geometry"])).buffer(0)
        for p in _iter_polys(g):
            ext = _subdivide_ring(list(p.exterior.coords), max_seg=3.5)
            if len(ext) < 3:
                continue
            holes = [_subdivide_ring(list(r.coords), max_seg=3.5) for r in p.interiors]
            holes = [h for h in holes if len(h) >= 3]
            sp = Polygon(ext, holes).buffer(0)
            if sp.is_empty:
                continue
            try:
                cdt = constrained_delaunay_triangles(sp)
            except Exception:
                continue

            poly_count += 1
            for tri in _iter_polys(cdt):
                # Keep only triangles strictly inside the original polygon (ignore hole fills)
                if not sp.covers(tri.representative_point()):
                    continue
                tc = list(tri.exterior.coords)[:3]
                if len(tc) != 3:
                    continue
                idxs = [add_v(c[0], dem.sample(c[0], c[1]) + y_off, c[1]) for c in tc]
                # Ensure upward (+Y) winding in right-handed Godot coords
                p0, p1, p2 = verts[idxs[0] - 1], verts[idxs[1] - 1], verts[idxs[2] - 1]
                ax, az = p1[0] - p0[0], p1[2] - p0[2]
                bx, bz = p2[0] - p0[0], p2[2] - p0[2]
                ny = az * bx - ax * bz
                if ny < 0:
                    idxs = [idxs[0], idxs[2], idxs[1]]
                tris_by_mat[mat].append((idxs[0], idxs[1], idxs[2]))

            # Add vertical granite kerb skirt walls around Footway perimeters
            if ft == 2:
                for ring in [ext, *holes]:
                    n = len(ring)
                    for i in range(n):
                        ax, az = ring[i]
                        bx, bz = ring[(i + 1) % n]
                        ay_top = dem.sample(ax, az) + y_off
                        by_top = dem.sample(bx, bz) + y_off
                        ay_bot = ay_top - (args.kerb_height + 0.45)
                        by_bot = by_top - (args.kerb_height + 0.45)
                        i0 = add_v(ax, ay_bot, az)
                        i1 = add_v(bx, by_bot, bz)
                        i2 = add_v(bx, by_top, bz)
                        i3 = add_v(ax, ay_top, az)
                        tris_by_mat["kerb_granite"].append((i0, i1, i2))
                        tris_by_mat["kerb_granite"].append((i0, i2, i3))

    out_dir = ROOT / "assets/city/csdi_roads"
    out_dir.mkdir(parents=True, exist_ok=True)
    mtl_p = out_dir / f"{args.block}_csdi_roads.mtl"
    obj_p = out_dir / f"{args.block}_csdi_roads.obj"
    meta_p = out_dir / f"{args.block}_csdi_roads_meta.json"

    mtl_lines = ["# Official HK CSDI Pavement Polygon materials (matte PBR)\n"]
    for name, (r, g_c, b_c) in MAT_DEFS.items():
        mtl_lines.append(f"newmtl {name}\nKd {r:.3f} {g_c:.3f} {b_c:.3f}\nKs 0.04 0.04 0.04\nNs 12.0\nd 1.0\n\n")
    mtl_p.write_text("".join(mtl_lines), encoding="utf-8")

    total_tris = 0
    with obj_p.open("w", encoding="utf-8") as fh:
        fh.write(f"mtllib {mtl_p.name}\n")
        for x, y, z in verts:
            fh.write(f"v {x:.3f} {y:.3f} {z:.3f}\n")
        for u, v in uvs:
            fh.write(f"vt {u:.4f} {v:.4f}\n")
        for name, tlist in tris_by_mat.items():
            if not tlist:
                continue
            fh.write(f"o {args.block}_{name}\nusemtl {name}\n")
            for a, b, c in tlist:
                fh.write(f"f {a}/{a} {b}/{b} {c}/{c}\n")
            total_tris += len(tlist)

    meta = {
        "block": args.block,
        "source": "hyd_rcd_1632210918434_60749 + terrain_heights.bin",
        "polygons_baked": poly_count,
        "vertices": len(verts),
        "triangles": total_tris,
        "triangles_by_material": {k: len(v) for k, v in tris_by_mat.items()},
        "kerb_height_m": args.kerb_height,
    }
    meta_p.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"BAKED {obj_p.relative_to(ROOT)}: {poly_count} polys, {len(verts)} verts, {total_tris} tris")
    for k, v in meta["triangles_by_material"].items():
        if v:
            print(f"  {k}: {v} tris")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
