"""Ground-level survey occupancy, excluding upper storeys and balconies."""
from shapely import set_precision
from shapely.geometry import LineString, MultiLineString, Polygon
from shapely.ops import polygonize, unary_union
from landsd_to_blender import read_mesh

def ground_footprint(row):
    vertices, indices = read_mesh(row)
    base = min(p[2] for p in vertices)
    polygons = []
    all_segs = []
    for offset in (0.5, 1.5, 2.5, 3.5):
        z = base + offset
        segs = []
        for i in range(0, len(indices), 3):
            tri = [vertices[j] for j in indices[i:i + 3]]
            pts = []
            for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
                za, zb = a[2] - z, b[2] - z
                if (za < 0 and zb >= 0) or (zb < 0 and za >= 0):
                    t = -za / (zb - za)
                    pts.append((row['x'] + a[0] + t * (b[0] - a[0]), row['z'] - (a[1] + t * (b[1] - a[1]))))
            if len(pts) == 2 and (abs(pts[0][0] - pts[1][0]) > 1e-6 or abs(pts[0][1] - pts[1][1]) > 1e-6):
                segs.append(LineString(pts))
        if segs:
            all_segs.extend(segs)
            closed = unary_union(list(polygonize(set_precision(unary_union(segs), 1e-3))))
            if not closed.is_empty:
                polygons.append(closed)
    for i in range(0, len(indices), 3):
        triangle = [vertices[j] for j in indices[i:i + 3]]
        if not any(.5 <= p[2] - base <= 4 for p in triangle):
            continue
        polygon = Polygon([(row['x'] + p[0], row['z'] - p[1]) for p in triangle])
        if polygon.area > 1e-8:
            polygons.append(polygon)
    result = unary_union(polygons).buffer(0) if polygons else Polygon()
    if not result.is_empty:
        return result
    # Open-shell survey meshes may miss one ground wall face so slice loops do not close.
    full = unary_union([
        p for p in (
            Polygon([(row['x'] + vertices[j][0], row['z'] - vertices[j][1]) for j in indices[i:i + 3]])
            for i in range(0, len(indices), 3)
        ) if p.area > 1e-6
    ]).buffer(0)
    if all_segs and not full.is_empty:
        clipped = full.intersection(MultiLineString(all_segs).convex_hull.buffer(0.05)).buffer(0)
        if not clipped.is_empty:
            return clipped
    return full
