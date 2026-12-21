#!/usr/bin/env python3
"""Remove excluded street-kit furniture from the committed roam_streets.glb.

build_streets.py skips the sites listed in
tools/source/city/street_prop_exclusions.json, but a full Blender rebuild also
re-samples every kerb against the current terrain grid and rewrites the whole
kit. This tool removes only the listed props from the existing GLB: each of
their triangles collapses to a single point (zero area), so no buffer offsets
change and nothing else in the file moves. Running it again does nothing.

A prop is the set of non-granite boxes (bar() in build_streets.py) of the
site's corridor verge mesh that lie within the site's footprint and rise more
than 0.15 m above the lowest point of that footprint (plus the buried
undersides of their legs). Kerbstones are granite and drain grates sit in the
carriageway, so both are left alone.

Usage: .venv-city/bin/python tools/city/patch_street_props.py [--dry-run]
"""
import argparse
import json
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
GLB = ROOT / 'assets/city/roads/roam_streets.glb'
EXCLUSIONS = ROOT / 'tools/source/city/street_prop_exclusions.json'
LAYOUT = ROOT / 'captures/street_build/layout.json'
# Half-width of the footprint around the site's kerb-parallel segment: a bench
# reaches 0.92 m along and 0.32 m across from its centre, a bollard 0.07 m.
REACH = {'bench': 1.2, 'bollards': 0.3, 'planter': 1.2, 'plaque': 0.4}


def read_glb(path):
    data = bytearray(path.read_bytes())
    magic, _version, _length = struct.unpack_from('<III', data, 0)
    assert magic == 0x46546C67, 'not a GLB'
    json_len, json_type = struct.unpack_from('<II', data, 12)
    assert json_type == 0x4E4F534A
    doc = json.loads(data[20:20 + json_len])
    bin_off = 20 + json_len
    bin_len, bin_type = struct.unpack_from('<II', data, bin_off)
    assert bin_type == 0x004E4942
    return data, doc, bin_off + 8


def accessor(data, doc, base, index):
    acc = doc['accessors'][index]
    view = doc['bufferViews'][acc['bufferView']]
    width = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[acc['type']]
    dtype = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16,
             5125: np.uint32, 5126: np.float32}[acc['componentType']]
    assert view.get('byteStride', 0) in (0, width * np.dtype(dtype).itemsize)
    start = base + view.get('byteOffset', 0) + acc.get('byteOffset', 0)
    count = acc['count'] * width
    arr = np.frombuffer(data, dtype=dtype, count=count, offset=start)
    return arr.reshape(acc['count'], width) if width > 1 else arr, start


def segment_distance(points, a, b):
    ab = b - a
    t = np.clip(((points - a) @ ab) / max(ab @ ab, 1e-9), 0.0, 1.0)
    return np.linalg.norm(points - (a + t[:, None] * ab), axis=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    layout = json.loads(LAYOUT.read_text())
    sites = json.loads(EXCLUSIONS.read_text())['sites']
    data, doc, base = read_glb(GLB)
    report = []
    for row in sites:
        a, b = (np.array(p, float) for p in layout['corridors'][row['corridor']]['sites'][row['site']])
        centre = (a + b) / 2
        if np.linalg.norm(centre - np.array(row['centre_xz'])) > 0.5:
            raise SystemExit(f"{row['corridor']} site {row['site']} moved in layout.json; check the exclusion")
        node = next(n for n in doc['nodes'] if n.get('name') == row['corridor'] + '_Verge')
        assert 'rotation' not in node and 'scale' not in node and 'matrix' not in node
        offset = np.array(node.get('translation', [0, 0, 0]), float)
        reach = REACH[row['kind']]
        prims = []
        for prim in doc['meshes'][node['mesh']]['primitives']:
            if prim.get('mode', 4) != 4:
                continue
            pos, _ = accessor(data, doc, base, prim['attributes']['POSITION'])
            idx, start = accessor(data, doc, base, prim['indices'])
            tris = idx.reshape(-1, 3).astype(np.int64)
            world = pos.astype(float) + offset
            inside = (segment_distance(world[:, [0, 2]], a, b) < reach)[tris].all(axis=1)
            prims.append((doc['materials'][prim['material']]['name'], idx, start, tris, world, inside))
        # Ground at the site: the lowest point of anything in its footprint
        # (bollard and bench legs are sunk 0.18 m below the kerb-side grade).
        floor = min(w[t[i]][:, :, 1].min() for _, _, _, t, w, i in prims if i.any())
        removed = {}
        for mat, idx, start, tris, world, inside in prims:
            if mat == 'Transit_Granite':
                continue
            top = world[tris][:, :, 1].max(axis=1)
            # Above the kerb-side grade, or the buried underside of a leg.
            tall = (top > floor + 0.15) | (top < floor + 0.02)
            drop = inside & tall & (tris[:, 0] != tris[:, 1])
            if not drop.any():
                continue
            removed[mat] = int(drop.sum())
            if not args.dry_run:
                patched = tris.copy()
                patched[drop] = patched[drop][:, :1]
                np.copyto(np.ndarray(idx.shape, idx.dtype, data, start), patched.reshape(-1).astype(idx.dtype))
        report.append({'corridor': row['corridor'], 'site': row['site'], 'kind': row['kind'], 'triangles_removed': removed})
    if not args.dry_run:
        GLB.write_bytes(bytes(data))
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
