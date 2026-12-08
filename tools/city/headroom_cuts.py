#!/usr/bin/env python3
"""Headroom cut: survey geometry over the carriageway must clear road + 5.1 m.

Each building is placed at one base height on gameplay terrain, so on slopes
parts of a building that are several storeys up in reality can end up inside
the road (overhangs, decks, podium edges). This removes only the survey
surface inside the volume  carriageway x (below road + HEADROOM)  and closes
the cut with a fascia along the kerb line and a soffit under whatever remains
above. Triangles that do not touch the volume keep their original data.

Writes tools/source/city/cuts/<id>.npz (removed source triangle indices and
added triangles in survey-local coordinates) and records `headroom_cut` in
the block manifests. Run after export_blocks.py, before build_blocks.py.
"""
import json, math
import numpy as np
from pathlib import Path
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon, LineString, Point, shape, box
from shapely.ops import unary_union
from landsd_to_blender import read_mesh

ROOT = Path(__file__).resolve().parents[2]
HEADROOM = 5.1  # m, Hong Kong standard minimum headroom over carriageways
EPS = 1e-6

district = json.loads((ROOT / 'assets/map_data/district.json').read_text())
_t = district['terrain']; H = np.fromfile(ROOT / 'assets/map_data/terrain_heights.bin', dtype='<f4').reshape(_t['nz'], _t['nx']); X0, Z0 = _t['origin']

def road_h(x, z):
    u = min(max((x - X0) / 2, 0), H.shape[1] - 1.00001); v = min(max((z - Z0) / 2, 0), H.shape[0] - 1.00001)
    i, j = int(u), int(v); fu, fv = u - i, v - j
    return (H[j, i] * (1 - fu) + H[j, i + 1] * fu) * (1 - fv) + (H[j + 1, i] * (1 - fu) + H[j + 1, i + 1] * fu) * fv

def polys(g):
    if g.is_empty: return []
    if g.geom_type == 'Polygon': return [g]
    return [p for c in getattr(g, 'geoms', []) for p in polys(c)]

def clip_plane(pts, top):
    """Split a 3D convex polygon by Y = top -> (below, above) vertex lists."""
    below, above = [], []
    n = len(pts)
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        da, db = a[1] - top, b[1] - top
        if da <= 0: below.append(a)
        if da >= 0: above.append(a)
        if (da < 0 < db) or (db < 0 < da):
            t = da / (da - db); p = a + (b - a) * t
            below.append(p); above.append(p)
    return below, above

def triangulate(poly):
    return [list(t.exterior.coords)[:3] for t in polys(constrained_delaunay_triangles(poly)) if t.area > EPS]

def oriented(tri, normal):
    a, b, c = tri
    if np.dot(np.cross(b - a, c - a), normal) < 0: return [a, c, b]
    return [a, b, c]

def cut_top(P):
    """Highest road surface over P (bilinear: max on P's vertices or grid nodes inside) + HEADROOM."""
    pts = list(P.exterior.coords)
    minx, minz, maxx, maxz = P.bounds
    for gx in np.arange(math.ceil((minx - X0) / 2) * 2 + X0, maxx + 1e-9, 2.0):
        for gz in np.arange(math.ceil((minz - Z0) / 2) * 2 + Z0, maxz + 1e-9, 2.0):
            if P.buffer(1e-6).contains(Point(gx, gz)): pts.append((gx, gz))
    return max(road_h(x, z) for x, z in pts) + HEADROOM

def clip_triangle(pts, normal, P, top):
    """Pieces of triangle `pts` outside the volume P x (y <= top), or None if it misses the volume.
    Returns (kept triangles, removed plan-area polygon or None, removed kerb segments)."""
    below, above = clip_plane(pts, top)
    if len(below) < 3: return None
    nl = np.linalg.norm(normal)
    if abs(normal[1]) / nl > .01:
        b2 = Polygon([(p[0], p[2]) for p in below]).buffer(0)
        hit = b2.intersection(P)
        if hit.area < 1e-4: return None
        A = np.array([[1, p[0], p[2]] for p in pts]); coef = np.linalg.solve(A, [p[1] for p in pts])
        lift = lambda x, z: np.array([x, coef[0] + coef[1] * x + coef[2] * z, z])
        kept = [[lift(x, z) for x, z in t] for poly in polys(b2.difference(P)) for t in triangulate(poly)]
        hit_area, segs = hit, []
    else:
        horiz = np.array([normal[2], 0, -normal[0]]); horiz /= np.linalg.norm(horiz)
        origin = pts[0]
        s = lambda p: float(np.dot(p - origin, horiz))
        span = (min(s(p) for p in pts) - .01, max(s(p) for p in pts) + .01)
        inside = LineString([(origin[0] + horiz[0] * u, origin[2] + horiz[2] * u) for u in span]).intersection(P)
        segs = [g for g in ([inside] if inside.geom_type == 'LineString' else getattr(inside, 'geoms', [])) if g.geom_type == 'LineString' and g.length > 1e-4]
        if not segs: return None
        ymin = min(p[1] for p in below) - 1
        boxes = []
        for g in segs:
            us = [float(np.dot(np.array([x - origin[0], 0, z - origin[2]]), horiz)) for x, z in g.coords]
            boxes.append(box(min(us), ymin, max(us), top))
        cutbox = unary_union(boxes)
        b2 = Polygon([(s(p), p[1]) for p in below]).buffer(0)
        if b2.intersection(cutbox).area < 1e-4: return None
        lift = lambda u, y: np.array([origin[0] + horiz[0] * u, y, origin[2] + horiz[2] * u])
        kept = [[lift(u, y) for u, y in t] for poly in polys(b2.difference(cutbox)) for t in triangulate(poly)]
        hit_area = None
    if len(above) >= 3:
        kept += [[above[0], above[i], above[i + 1]] for i in range(1, len(above) - 1)]
    return [oriented(t, normal) for t in kept], hit_area, segs

def cut_building(row, region, kerb):
    """Return (removed source indices, added world triangles, stats) or None."""
    v, idx = read_mesh(row); v = np.array(v, float); low = v[:, 2].min()
    W = np.column_stack([row['x'] + v[:, 0], row['ground'] + v[:, 2] - low, row['z'] - v[:, 1]])  # X, Y(up), Z
    tris = np.array(idx).reshape(-1, 3)
    full = shape(row['footprint_geometry'])
    # Working set: source triangle index -> current pieces (with the source normal).
    pieces = {}
    normals = {}
    removed_proj, caps = [], []
    for P in polys(region.intersection(full.buffer(.3))):
        if P.area < .05: continue
        top = cut_top(P)
        minx, minz, maxx, maxz = P.bounds
        T = W[tris]
        near = (T[:, :, 0].max(1) >= minx - EPS) & (T[:, :, 0].min(1) <= maxx + EPS) & (T[:, :, 2].max(1) >= minz - EPS) & (T[:, :, 2].min(1) <= maxz + EPS) & (T[:, :, 1].min(1) <= top)
        lines, above_proj, min_y, area_here = [], [], math.inf, []
        for k in np.nonzero(near)[0]:
            k = int(k)
            if k not in normals:
                pts = [W[i] for i in tris[k]]
                n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
                if np.linalg.norm(n) < EPS: continue
                normals[k] = n
            current = pieces.get(k, [[W[i] for i in tris[k]]])
            out, changed = [], False
            for tri in current:
                r = clip_triangle(tri, normals[k], P, top)
                if r is None: out.append(tri); continue
                kept, hit, segs = r; out += kept; changed = True
                min_y = min(min_y, min(p[1] for p in tri))
                if hit is not None: area_here.append(hit)
                lines += segs
            if changed: pieces[k] = out
        if not area_here and not lines: continue
        removed_proj += area_here
        hole = unary_union(area_here + [l.buffer(.05) for l in lines])
        # Soffit under building surface that continues above the cut plane over P.
        for k in np.nonzero(near | (W[tris][:, :, 1].max(1) > top))[0]:
            for tri in pieces.get(int(k), [[W[i] for i in tris[k]]]):
                if max(p[1] for p in tri) <= top: continue
                _, above = clip_plane(tri, top)
                if len(above) >= 3:
                    a2 = Polygon([(p[0], p[2]) for p in above]).buffer(0)
                    if a2.area > 1e-4: above_proj.append(a2)
        if above_proj:
            for poly in polys(P.intersection(unary_union(above_proj)).intersection(hole.buffer(1.0))):
                for t in triangulate(poly):
                    down = oriented([np.array([x, top, z]) for x, z in t], np.array([0, -1.0, 0]))
                    caps += [down, [down[0], down[2], down[1]]]  # two-sided: survives build_blocks' winding flip
        # Fascia on the kerb line where material was removed, two-sided. Only where
        # P's outline is the carriageway edge: where the footprint outline crosses
        # the street a wall would block the road.
        edge = P.exterior.intersection(kerb.buffer(.05)).intersection(hole.buffer(.3))
        for g in ([edge] if edge.geom_type == 'LineString' else getattr(edge, 'geoms', [])):
            if g.geom_type != 'LineString': continue
            c = list(g.coords)
            for (ax, az), (bx, bz) in zip(c, c[1:]):
                if math.hypot(bx - ax, bz - az) < 1e-3: continue
                ba = max(road_h(ax, az) - .3, min_y); bb = max(road_h(bx, bz) - .3, min_y)
                if ba >= top and bb >= top: continue
                q = [np.array([ax, ba, az]), np.array([bx, bb, bz]), np.array([bx, top, bz]), np.array([ax, top, az])]
                caps += [[q[0], q[1], q[2]], [q[0], q[2], q[3]], [q[0], q[2], q[1]], [q[0], q[3], q[2]]]
    if not pieces: return None
    added = [t for k in sorted(pieces) for t in pieces[k]] + caps
    to_local = lambda p: [p[0] - row['x'], row['z'] - p[2], p[1] - row['ground'] + low]
    local = np.array([[to_local(p) for p in t] for t in added], np.float64).reshape(-1, 3, 3)
    return sorted(pieces), local, {'removed_triangles': len(pieces), 'added_triangles': len(added), 'removed_area_m2': round(unary_union(removed_proj).area, 2) if removed_proj else 0.0}

def main():
    carriageway = shape(district['carriageway']); kerb = carriageway.boundary
    out = ROOT / 'tools/source/city/cuts'; out.mkdir(parents=True, exist_ok=True)
    seen = set(); report = []
    for path in sorted((ROOT / 'tools/source/city/blocks').glob('block_*.json')):
        manifest = json.loads(path.read_text()); changed = False
        for row in manifest['buildings']:
            row.pop('headroom_cut', None)
            full = shape(row['footprint_geometry'])
            if not full.intersects(carriageway): continue
            result = cut_building(row, carriageway.intersection(full.buffer(1)), kerb)
            if result is None: continue
            removed, local, stats = result
            target = out / f"{row['id']}.npz"
            np.savez_compressed(target, removed=np.array(removed, np.int64), added=local)
            row['headroom_cut'] = {'file': str(target.relative_to(ROOT)), 'headroom_m': HEADROOM, **stats}
            seen.add(target.name); changed = True
            report.append({'id': row['id'], 'block': manifest['name'], **stats})
        path.write_text(json.dumps(manifest, separators=(',', ':')) + '\n')
    for old in out.glob('*.npz'):
        if old.name not in seen: old.unlink()
    report.sort(key=lambda r: -r['removed_area_m2'])
    (ROOT / 'docs/city_headroom_cuts.json').write_text(json.dumps({'headroom_m': HEADROOM, 'buildings': len(report), 'removed_triangles': sum(r['removed_triangles'] for r in report), 'added_triangles': sum(r['added_triangles'] for r in report), 'cuts': report}, indent=2) + '\n')
    print('HEADROOM_CUTS', len(report), 'buildings', sum(r['removed_triangles'] for r in report), 'removed', sum(r['added_triangles'] for r in report), 'added')

if __name__ == '__main__': main()
