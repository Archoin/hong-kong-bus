#!/usr/bin/env python3
"""Build a clean, untextured matte 3D terrain-draped official HK CSDI Carriageway + Footway mesh.

Reads:
  - tools/source/city/csdi/<block>/hyd_pavement_polygons.geojson (LVL == 0 ground level)
  - assets/map_data/terrain_heights.bin (surveyed 2 m LandsD DEM)
  - assets/map_data/district.json (projection)

Uses clean, untextured matte architectural clay colors (NO noisy procedural textures)
so road width, kerb height, sidewalk continuity, and slope/stair geometry can be judged clearly.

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

MAT_COLORS = {
    "cw_asphalt":     (0.22, 0.24, 0.27),  # matte charcoal asphalt
    "fw_clay_brick":  (0.58, 0.37, 0.32),  # matte muted terracotta
    "fw_stone_slab":  (0.64, 0.63, 0.60),  # matte light grey stone
    "lane_concrete":  (0.48, 0.47, 0.45),  # matte mid grey concrete
    "kerb_granite":   (0.38, 0.37, 0.35),  # matte dark granite kerb
    "stairs_granite": (0.56, 0.54, 0.51),  # matte warm concrete (steep stairs)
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

    def slope_vec(self, x: float, z: float) -> tuple[float, float, float]:
        dhx = (self.sample(x + 1.5, z) - self.sample(x - 1.5, z)) / 3.0
        dhz = (self.sample(x, z + 1.5) - self.sample(x, z - 1.5)) / 3.0
        return dhx, dhz, math.hypot(dhx, dhz)


def _subdivide_ring(coords: list, max_seg: float = 3.0) -> list[tuple[float, float]]:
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
    ap.add_argument("--kerb-height", type=float, default=0.15, help="Raised footway kerb height in meters (default: 0.15)")
    ap.add_argument("--stair-grade", type=float, default=0.16, help="Min slope (rise/run) for stepped granite stairs (default: 0.16)")
    args = ap.parse_args()

    out_dir = ROOT / "assets/city/csdi_roads"
    out_dir.mkdir(parents=True, exist_ok=True)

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
    tris_by_mat: dict[str, list[tuple[int, int, int]]] = {k: [] for k in MAT_COLORS}

    def add_v(x: float, y: float, z: float) -> int:
        verts.append((x, y, z))
        return len(verts)

    poly_count = 0
    stair_polys = 0
    slope_polys = 0

    for f in gj.get("features", []):
        props = f.get("properties") or {}
        if int(props.get("LVL") or 0) != 0:
            continue
        ft = int(props.get("FEAT_TYPE") or 0)
        if ft not in (1, 2, 6):
            continue
        paver = str(props.get("PAVER_TYPE") or "")

        g = transform(to_xz, shape(f["geometry"])).buffer(0)
        for p in _iter_polys(g):
            ext = _subdivide_ring(list(p.exterior.coords), max_seg=3.0)
            if len(ext) < 3:
                continue
            holes = [_subdivide_ring(list(r.coords), max_seg=3.0) for r in p.interiors]
            holes = [h for h in holes if len(h) >= 3]
            sp = Polygon(ext, holes).buffer(0)
            if sp.is_empty:
                continue
            try:
                cdt = constrained_delaunay_triangles(sp)
            except Exception:
                continue

            rp = sp.representative_point()
            _dhx, _dhz, grade = dem.slope_vec(rp.x, rp.y)
            is_stair = (ft in (2, 6)) and (grade >= args.stair_grade)

            if ft == 1:
                mat, y_off = "cw_asphalt", 0.10
            elif ft == 2:
                if is_stair:
                    mat, y_off = "stairs_granite", 0.10 + args.kerb_height
                    stair_polys += 1
                else:
                    mat = "fw_clay_brick" if paver == "C" else "fw_stone_slab"
                    y_off = 0.10 + args.kerb_height
                    slope_polys += 1
            else:
                if is_stair:
                    mat, y_off = "stairs_granite", 0.14
                    stair_polys += 1
                else:
                    mat, y_off = "lane_concrete", 0.12
                    slope_polys += 1

            poly_count += 1
            for tri in _iter_polys(cdt):
                if not sp.covers(tri.representative_point()):
                    continue
                tc = list(tri.exterior.coords)[:3]
                if len(tc) != 3:
                    continue
                idxs = [add_v(float(c[0]), dem.sample(float(c[0]), float(c[1])) + y_off, float(c[1])) for c in tc]
                p0, p1, p2 = verts[idxs[0] - 1], verts[idxs[1] - 1], verts[idxs[2] - 1]
                ax, az = p1[0] - p0[0], p1[2] - p0[2]
                bx, bz = p2[0] - p0[0], p2[2] - p0[2]
                if (az * bx - ax * bz) < 0:
                    idxs = [idxs[0], idxs[2], idxs[1]]
                tris_by_mat[mat].append((idxs[0], idxs[1], idxs[2]))

            # Vertical granite kerb skirt walls around Footway perimeters
            if ft == 2:
                for ring in [ext, *holes]:
                    n = len(ring)
                    for i in range(n):
                        ax, az = ring[i]
                        bx, bz = ring[(i + 1) % n]
                        ay_top = dem.sample(ax, az) + y_off
                        by_top = dem.sample(bx, bz) + y_off
                        ay_bot = ay_top - (args.kerb_height + 0.50)
                        by_bot = by_top - (args.kerb_height + 0.50)
                        i0 = add_v(ax, ay_bot, az)
                        i1 = add_v(bx, by_bot, bz)
                        i2 = add_v(bx, by_top, bz)
                        i3 = add_v(ax, ay_top, az)
                        tris_by_mat["kerb_granite"].append((i0, i1, i2))
                        tris_by_mat["kerb_granite"].append((i0, i2, i3))

    mtl_p = out_dir / f"{args.block}_csdi_roads.mtl"
    obj_p = out_dir / f"{args.block}_csdi_roads.obj"
    meta_p = out_dir / f"{args.block}_csdi_roads_meta.json"

    mtl_lines = ["# Clean untextured matte architectural CSDI Pavement Polygon materials\n"]
    for name, (r, g_c, b_c) in MAT_COLORS.items():
        mtl_lines.append(f"newmtl {name}\nKd {r:.3f} {g_c:.3f} {b_c:.3f}\nKs 0.02 0.02 0.02\nNs 6.0\nd 1.0\n\n")
    mtl_p.write_text("".join(mtl_lines), encoding="utf-8")

    total_tris = 0
    with obj_p.open("w", encoding="utf-8") as fh:
        fh.write(f"mtllib {mtl_p.name}\n")
        for x, y, z in verts:
            fh.write(f"v {x:.3f} {y:.3f} {z:.3f}\n")
        for name, tlist in tris_by_mat.items():
            if not tlist:
                continue
            fh.write(f"o {args.block}_{name}\nusemtl {name}\n")
            for a, b, c in tlist:
                fh.write(f"f {a} {b} {c}\n")
            total_tris += len(tlist)

    meta = {
        "block": args.block,
        "source": "hyd_rcd_1632210918434_60749 + terrain_heights.bin",
        "textured": False,
        "polygons_baked": poly_count,
        "pedestrian_slope_polys": slope_polys,
        "pedestrian_stair_polys": stair_polys,
        "stair_grade_threshold": args.stair_grade,
        "kerb_height_m": args.kerb_height,
        "vertices": len(verts),
        "triangles": total_tris,
        "triangles_by_material": {k: len(v) for k, v in tris_by_mat.items()},
    }
    meta_p.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"BAKED {obj_p.relative_to(ROOT)}: {poly_count} polys ({slope_polys} sloped, {stair_polys} stepped stairs), {total_tris} tris (clean matte, zero textures)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
