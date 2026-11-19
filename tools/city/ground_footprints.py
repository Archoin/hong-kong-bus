"""Ground-level survey occupancy, excluding upper storeys and balconies."""
from shapely.geometry import Polygon
from shapely.ops import unary_union
from landsd_to_blender import read_mesh

def ground_footprint(row):
    vertices, indices = read_mesh(row)
    base = min(p[2] for p in vertices)
    polygons = []
    for i in range(0, len(indices), 3):
        triangle = [vertices[j] for j in indices[i:i + 3]]
        if not any(.5 <= p[2] - base <= 4 for p in triangle):
            continue
        polygon = Polygon([(row['x'] + p[0] * .8, row['z'] - p[1] * .8) for p in triangle])
        if polygon.area > 1e-8:
            polygons.append(polygon)
    return unary_union(polygons).buffer(0)
