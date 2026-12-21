#!/usr/bin/env python3
"""Low-detail backdrop beyond the surveyed sheets: hills from a coarse DEM and
extruded OSM buildings (Kowloon waterfront, Causeway Bay, Mid-Levels/Peak edge).

Writes assets/city/backdrop/backdrop.glb. Buildings carry the same per-building
UV metadata as the survey blocks (UV0 = seed, ground; UV1 = height), and sit
under nodes named block_bd_*, so the physically based look gives them lit
windows at night. The terrain node is Surface_backdrop_terrain."""
import json, math, struct, hashlib, sys
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from scipy.ndimage import distance_transform_edt, maximum_filter, minimum_filter
from scipy.interpolate import RegularGridInterpolator
from shapely.geometry import Polygon, Point
from shapely import constrained_delaunay_triangles
from shapely.prepared import prep

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'tools/map_source/backdrop'
ORIGIN = (114.1515, 22.2858)
XMET = 111320 * math.cos(math.radians(ORIGIN[1])); ZMET = 111320
MSL_TO_MPD = 1.2  # Principal Datum sits about 1.2 m below mean sea level
CELL = 40.0


def project(lon, lat): return ((lon - ORIGIN[0]) * XMET, (ORIGIN[1] - lat) * ZMET)


def load():
    district = json.loads((ROOT / 'assets/map_data/district.json').read_text())
    region = Polygon(district['region']).buffer(0)
    grid = np.load(ROOT / 'tools/source/city/terrain_grid.npz')
    import os
    dem = json.loads(Path(os.environ.get('BACKDROP_DEM', SRC / 'dem.json')).read_text())
    return district, region, grid, dem


def survey_sampler(grid):
    keys = list(grid.keys())
    h = grid['heights'] if 'heights' in keys else grid[keys[0]]
    meta = {k: grid[k] for k in keys}
    ox, oz = (meta['origin'] if 'origin' in meta else (-2910.0, -480.0))
    step = float(meta['step']) if 'step' in meta else 2.0
    def sample(x, z):
        i = int(round((x - ox) / step)); j = int(round((z - oz) / step))
        if 0 <= j < h.shape[0] and 0 <= i < h.shape[1]:
            v = h[j, i]
            return None if np.isnan(v) else float(v)
        return None
    return sample


def dem_sampler(dem):
    lats = np.array(dem['lats']); lons = np.array(dem['lons'])
    e = np.array(dem['elevation'], dtype=float).reshape(len(lats), len(lons)) + MSL_TO_MPD
    e[e < MSL_TO_MPD + 0.5] = -2.0  # sea
    ground = minimum_filter(e, size=3)  # DSM -> rough bare ground in dense blocks
    order = np.argsort(lats)
    f = RegularGridInterpolator((lats[order], lons), e[order], bounds_error=False, fill_value=-2.0)
    g = RegularGridInterpolator((lats[order], lons), ground[order], bounds_error=False, fill_value=-2.0)
    def at(x, z, fn=f):
        lon = ORIGIN[0] + x / XMET; lat = ORIGIN[1] - z / ZMET
        return float(fn([[lat, lon]])[0])
    extent = [*project(lons.min(), lats.max()), *project(lons.max(), lats.min())]
    return at, (lambda x, z: at(x, z, g)), extent


class Glb:
    def __init__(self):
        self.buf = bytearray(); self.views = []; self.accessors = []; self.meshes = []; self.nodes = []; self.materials = []

    def _view(self, data, target=None):
        while len(self.buf) % 4: self.buf.append(0)
        self.views.append({'buffer': 0, 'byteOffset': len(self.buf), 'byteLength': len(data), **({'target': target} if target else {})})
        self.buf += data
        return len(self.views) - 1

    def _acc(self, arr, kind, comp, target, minmax=False):
        v = self._view(arr.tobytes(), target)
        a = {'bufferView': v, 'componentType': comp, 'count': len(arr), 'type': kind}
        if minmax: a['min'] = arr.min(0).tolist(); a['max'] = arr.max(0).tolist()
        self.accessors.append(a); return len(self.accessors) - 1

    def material(self, name, color, rough):
        self.materials.append({'name': name, 'pbrMetallicRoughness': {'baseColorFactor': color, 'metallicFactor': 0.0, 'roughnessFactor': rough}})
        return len(self.materials) - 1

    def mesh(self, pos, nrm, idx, mat, uv0=None, uv1=None, col=None):
        attrs = {'POSITION': self._acc(np.asarray(pos, np.float32), 'VEC3', 5126, 34962, True),
                 'NORMAL': self._acc(np.asarray(nrm, np.float32), 'VEC3', 5126, 34962)}
        if uv0 is not None: attrs['TEXCOORD_0'] = self._acc(np.asarray(uv0, np.float32), 'VEC2', 5126, 34962)
        if uv1 is not None: attrs['TEXCOORD_1'] = self._acc(np.asarray(uv1, np.float32), 'VEC2', 5126, 34962)
        if col is not None: attrs['COLOR_0'] = self._acc(np.asarray(col, np.float32), 'VEC3', 5126, 34962)
        ind = self._acc(np.asarray(idx, np.uint32), 'SCALAR', 5125, 34963)
        self.meshes.append({'primitives': [{'attributes': attrs, 'indices': ind, 'material': mat}]})
        return len(self.meshes) - 1

    def node(self, name, mesh=None, children=None, translation=None):
        n = {'name': name}
        if mesh is not None: n['mesh'] = mesh
        if children: n['children'] = children
        if translation: n['translation'] = translation
        self.nodes.append(n); return len(self.nodes) - 1

    def write(self, path, root):
        gltf = {'asset': {'version': '2.0', 'generator': 'hong-kong-bus build_backdrop.py'}, 'scene': 0, 'scenes': [{'nodes': [root]}],
                'nodes': self.nodes, 'meshes': self.meshes, 'materials': self.materials, 'accessors': self.accessors,
                'bufferViews': self.views, 'buffers': [{'byteLength': len(self.buf)}]}
        js = json.dumps(gltf, separators=(',', ':')).encode()
        js += b' ' * (-len(js) % 4); self.buf += b'\0' * (-len(self.buf) % 4)
        out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(self.buf))
        out += struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(self.buf), 0x004E4942) + bytes(self.buf)
        path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(out)


def terrain_mesh(glb, region, survey, dem_at, ground_at, extent, built=()):
    x0, z0, x1, z1 = extent
    xs = np.arange(math.ceil(x0 / CELL) * CELL, x1, CELL); zs = np.arange(math.ceil(z0 / CELL) * CELL, z1, CELL)
    # Low flat DEM with no OSM building near it is mostly blurred coast (typhoon shelters, piers): leave it to the sea.
    occupied = np.zeros((len(zs), len(xs)), bool)
    for bx, bz in built:
        i = int((bx - xs[0]) // CELL); j = int((bz - zs[0]) // CELL)
        if 0 <= i < len(xs) and 0 <= j < len(zs): occupied[j, i] = True
    occupied = maximum_filter(occupied, size=5)
    inner = prep(region.buffer(-CELL * 1.5)); sheets = prep(region.buffer(2))
    H = np.zeros((len(zs), len(xs))); surveyed = np.zeros(H.shape, bool)
    for j, z in enumerate(zs):
        for i, x in enumerate(xs):
            s = survey(x, z)
            if s is not None and s > 1.4: H[j, i] = s - 1.2; surveyed[j, i] = True  # tuck under the survey ground
            elif sheets.contains(Point(x, z)): H[j, i] = -2.0  # the survey says sea; the 90 m DEM blurs the coast
            else: H[j, i] = dem_at(x, z)
    # The DEM is a surface model: over unsurveyed town it reads rooftops (about 30 m
    # in flat Wan Chai, real ground about 4 m). Built-up cells take the eroded ground
    # estimate and ramp to it from the surveyed edge, so streets never end at a cliff.
    if surveyed.any():
        dist, (jj, ii) = distance_transform_edt(~surveyed, return_indices=True)
        for j, z in enumerate(zs):
            for i, x in enumerate(xs):
                if surveyed[j, i] or not occupied[j, i] or H[j, i] <= -2.0: continue
                t = min(1.0, dist[j, i] * CELL / 350.0); t = t * t * (3 - 2 * t)
                edge = H[jj[j, i], ii[j, i]]
                H[j, i] = edge + (min(H[j, i], ground_at(x, z)) - edge) * t
    pos, col, idx, index = [], [], [], {}
    def vid(i, j):
        if (i, j) not in index:
            index[(i, j)] = len(pos); h = H[j, i]; pos.append((xs[i], h, zs[j]))
            t = min(1.0, max(0.0, (h - 5) / 300.0))  # low: urban grey-green; high: woodland
            col.append((0.30 - 0.12 * t, 0.36 - 0.06 * t, 0.26 - 0.10 * t))
        return index[(i, j)]
    for j in range(len(zs) - 1):
        for i in range(len(xs) - 1):
            corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            hs = [H[b, a] for a, b in corners]
            if max(hs) < 1.6: continue  # harbour
            if max(hs) < 6.0 and not any(surveyed[b, a] for a, b in corners) and not occupied[j, i]: continue
            if all(surveyed[b, a] for a, b in corners) and inner.contains(Point(xs[i] + CELL / 2, zs[j] + CELL / 2)): continue
            a, b, c, d = (vid(*k) for k in corners)
            idx += [a, c, b, a, d, c]
    pos = np.array(pos); nrm = np.zeros_like(pos)
    tri = np.array(idx).reshape(-1, 3)
    fn = np.cross(pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]])
    for k in range(3): np.add.at(nrm, tri[:, k], fn)
    nrm /= np.maximum(1e-9, np.linalg.norm(nrm, axis=1))[:, None]
    nrm[nrm[:, 1] < 0] *= -1
    mat = glb.material('backdrop_terrain', [1, 1, 1, 1], 0.95)
    print('terrain', len(tri), 'triangles')
    field = RegularGridInterpolator((zs, xs), H, bounds_error=False, fill_value=None)
    return glb.node('Surface_backdrop_terrain', glb.mesh(pos, nrm, idx, mat, col=col)), lambda x, z: float(field([[z, x]])[0])


def parse_height(tags):
    for key in ('height', 'building:height'):
        v = tags.get(key)
        if v:
            try: return float(v.replace('m', '').strip().split(';')[0])
            except ValueError: pass
    lv = tags.get('building:levels')
    if lv:
        try: return float(lv.split(';')[0]) * 3.2 + 2
        except ValueError: pass
    return None


def buildings(glb, region, survey, ground_at):
    trees = [ET.parse(f).getroot() for f in sorted(SRC.glob('buildings_*.osm'))]
    nodes = {n.attrib['id']: project(float(n.attrib['lon']), float(n.attrib['lat'])) for t in trees for n in t.findall('node')}
    ways = {w.attrib['id']: w for t in trees for w in t.findall('way')}
    # Inside the driveable region the survey owns every building; beyond it, OSM fills
    # whatever the LandsD sheets did not cover (e.g. the survey ground apron past Wan Chai).
    inside = prep(region.buffer(10))
    from shapely.geometry import shape
    from shapely.ops import unary_union
    feet = []
    for f in sorted((ROOT / 'tools/source/city/blocks').glob('block_*.json')):
        for bld in json.loads(f.read_text()).get('buildings', []):
            g = bld.get('ground_geometry')
            if isinstance(g, dict): feet.append(shape(g).buffer(0))
    landsd = prep(unary_union(feet).buffer(6)) if feet else prep(Polygon())
    tiles = {}; count = 0; built = []
    for w in ways.values():
        tags = {t.attrib['k']: t.attrib['v'] for t in w.findall('tag')}
        if tags.get('building') in ('roof', 'canopy', 'bridge', 'construction', 'ruins', 'no'): continue
        pts = [nodes[n.attrib['ref']] for n in w.findall('nd') if n.attrib['ref'] in nodes]
        if len(pts) < 4: continue
        poly = Polygon(pts).buffer(0)
        if poly.geom_type != 'Polygon' or poly.area < 25 or inside.contains(poly.centroid): continue
        if landsd.intersects(poly) and landsd.contains(poly.representative_point()): continue
        c = poly.centroid
        seed = int(hashlib.md5(w.attrib['id'].encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        height = parse_height(tags)
        if height is None: height = 18 + 34 * seed if poly.area > 150 else 9 + 8 * seed
        key = (math.floor(c.x / 500), math.floor(c.y / 500))
        tiles.setdefault(key, []).append((poly, (c.x, c.y), height, seed)); count += 1; built.append((c.x, c.y))
    print('buildings', count, 'in', len(tiles), 'tiles')
    return tiles, built


def building_meshes(glb, tiles, survey, ground_at):
    mat = glb.material('backdrop_building', [0.62, 0.6, 0.56, 1], 0.8)
    children = []
    for (tx, tz), rows in sorted(tiles.items()):
        cx, cz = tx * 500 + 250, tz * 500 + 250
        pos, nrm, uv0, uv1, idx = [], [], [], [], []
        def add(p, n, g, h, s):
            pos.append((p[0] - cx, p[1], p[2] - cz)); nrm.append(n); uv0.append((s, g)); uv1.append((h, 0.0)); return len(pos) - 1
        for poly, (px, pz), h, s in rows:
            g = survey(px, pz)
            if g is None: g = ground_at(px, pz)  # the backdrop terrain surface, so nothing floats
            if g < 1.6: g = 3.0
            top = g + h; ring = list(poly.exterior.coords)[:-1]
            if Polygon(ring).exterior.is_ccw: ring = ring[::-1]
            for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1]):
                dx, dz = bx - ax, bz - az; L = math.hypot(dx, dz)
                if L < 0.05: continue
                n = (dz / L, 0.0, -dx / L)
                a = add((ax, g - 3, az), n, g, h, s); b = add((bx, g - 3, bz), n, g, h, s)
                c2 = add((bx, top, bz), n, g, h, s); d = add((ax, top, az), n, g, h, s)
                idx += [a, b, c2, a, c2, d]
            for t in constrained_delaunay_triangles(poly).geoms:
                q = list(t.exterior.coords)[:3]
                if Polygon(q).exterior.is_ccw: q = q[::-1]
                ids = [add((x, top, z), (0.0, 1.0, 0.0), g, h, s) for x, z in q]
                idx += ids
        pos = np.array(pos, np.float32)
        tri = np.array(idx).reshape(-1, 3)
        # glTF front faces are counter-clockwise: the right-hand normal must agree
        # with the stored normal, otherwise flip the triangle.
        fn = np.cross(pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]])
        flip = (fn * np.array(nrm, np.float32)[tri[:, 0]]).sum(1) < 0
        tri[flip] = tri[flip][:, [0, 2, 1]]
        m = glb.mesh(pos, nrm, tri.ravel(), mat, uv0, uv1)
        children.append(glb.node(f'block_bd_{tx}_{tz}', children=[glb.node(f'bd_{tx}_{tz}', mesh=m)], translation=[cx, 0.0, cz]))
    return children


def main():
    district, region, grid, dem = load()
    survey = survey_sampler(grid)
    dem_at, ground_at, extent = dem_sampler(dem)
    glb = Glb()
    tiles, built = buildings(glb, region, survey, ground_at) if list(SRC.glob('buildings_*.osm')) else ({}, [])
    land, surface = terrain_mesh(glb, region, survey, dem_at, ground_at, extent, built)
    kids = [land] + building_meshes(glb, tiles, survey, surface)
    root = glb.node('Backdrop', children=kids)
    out = ROOT / 'assets/city/backdrop/backdrop.glb'
    glb.write(out, root); print(out, out.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()
