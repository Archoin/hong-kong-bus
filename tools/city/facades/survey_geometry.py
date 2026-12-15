"""Identical indexed survey triangles for the atlas compiler and Blender export."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/city"))
from landsd_to_blender import read_mesh


def polygon_parts(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]] if geom["coordinates"] else []
    if geom["type"] == "MultiPolygon":
        return [c for c in geom["coordinates"] if c]
    if geom["type"] == "GeometryCollection":
        return [p for g in geom["geometries"] for p in polygon_parts(g)]
    return []


def build_building_geometry(row, cx, cy, cz, marine=False, audit=None):
    """Return (coords, faces, face_is_skirt, local_bounds, base_z) in block-local Blender coords."""
    raw, indices = read_mesh(row)
    g0 = json.loads((ROOT / row["file"]).read_text())
    m13 = float(g0["nodes"][0]["matrix"][13])
    ground = float(row["ground"])
    # Preserve surveyed podium-mounted tower elevation when LandsD m[13] sits well above ground
    # A pier starts at the water datum. Snapping its piles to land lifts the passenger deck.
    base = m13 if marine or (m13 - ground) > 1.5 else ground
    low = min(p[2] for p in raw)
    bx, bz = float(row["x"]), float(row["z"])

    coords = [(bx + x - cx, -bz + y + cz, base + z - low - cy) for x, y, z in raw]

    # Signed volume check (same as build_blocks.py)
    volume = 0.0
    for i in range(0, len(indices), 3):
        a, b, c = (raw[j] for j in indices[i:i + 3])
        volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0

    source_faces = [tuple(indices[i:i + 3]) for i in range(0, len(indices), 3)]
    if volume < 0:
        source_faces = [tuple(reversed(f)) for f in source_faces]

    if audit is not None:
        audit.update(signed_volume=volume, reoriented_faces=len(source_faces) if volume < 0 else 0, visual_base=base)

    cut_faces = []
    if "headroom_cut" in row and (ROOT / row["headroom_cut"]["file"]).exists():
        cut = np.load(ROOT / row["headroom_cut"]["file"])
        removed = set(int(k) for k in cut["removed"])
        source_faces = [f for k, f in enumerate(source_faces) if k not in removed]
        for tri in cut["added"]:
            tcoords = [(bx + x - cx, -bz + y + cz, base + z - low - cy) for x, y, z in tri]
            order = tuple(reversed(range(3))) if volume < 0 else (0, 1, 2)
            cut_faces.append((tcoords, order))

    verts = list(coords)
    faces = list(source_faces)
    is_skirt = [False] * len(faces)

    for tri, order in cut_faces:
        off = len(verts)
        verts.extend(tri)
        faces.append(tuple(off + i for i in order))
        is_skirt.append(False)

    # Local bounds of the building proper (excluding foundation skirt)
    xs = [p[0] for p in coords]
    ys = [p[1] for p in coords]
    zs = [p[2] for p in coords]
    bounds = (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))

    # Foundation skirt (only for ground-anchored buildings, not podium-mounted towers)
    if (m13 - ground) <= 1.5:
        for part in polygon_parts(row["clipped_geometry"]):
            for ring in part:
                ccw = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) > 0
                for a, b in zip(ring, ring[1:]):
                    off = len(verts)
                    verts.extend([
                        (x - cx, -z + cz, y - cy)
                        for x, z, y in [
                            (a[0], a[1], row["skirt_bottom"]),
                            (b[0], b[1], row["skirt_bottom"]),
                            (b[0], b[1], base),
                            (a[0], a[1], base),
                        ]
                    ])
                    f = (off, off + 3, off + 2, off + 1) if ccw else (off, off + 1, off + 2, off + 3)
                    faces.append(f)
                    is_skirt.append(True)

    return verts, faces, is_skirt, bounds, base - cy
