#!/usr/bin/env python3
"""Surveyed terrain and orthophoto from the Lands Department TERRAIN(TB) meshes.

Each sheet ships one terrain TIN (~1.1M vertices, HK1980 grid metres) and a
~10 cm/px orthophoto. This script:
  * bins terrain vertices into a 2 m height grid in game coordinates
    (tools/source/city/terrain_grid.npz; NaN where a sheet has no ground, e.g. sea),
  * writes per-sheet orthophoto textures (assets/city/ortho/<sheet>.jpg, downscaled)
    plus their game-space rectangles (assets/city/ortho/ortho_index.json).

Usage: .venv-city/bin/python tools/city/landsd_terrain.py [--ortho-size 4096]
Data (c) Lands Department, HKSAR Government, via DATA.GOV.HK.
"""
import argparse, glob, json, math, os, struct, sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
from landsd_index import SHEETS, hk80_to_wgs84, to_game, ensure_extracted

ROOT = Path(__file__).resolve().parents[2]
Image.MAX_IMAGE_PIXELS = None
STEP = 2.0


def sheet_tile(sheet):
    """HK1980 rectangle of a 1:1000 sheet such as 11-SW-8A (quadrant 11-SW, 5x5 cells, A-D quarters)."""
    assert sheet.startswith('11-SW-'), sheet
    code = sheet[6:]; num = int(code[:-1]); letter = code[-1]
    row, col = (num - 1) // 5, (num - 1) % 5
    e = 830000 + col * 1500 + (750 if letter in 'BD' else 0)
    top = 818000 - row * 1200 - (600 if letter in 'CD' else 0)
    return (e, top - 600, e + 750, top)


def projection():
    data = json.loads((ROOT / 'assets/map_data/district.json').read_text())
    return data['projection']


def _terms(e, n):
    u = (np.asarray(e) - 833500.0) / 4000.0; v = (np.asarray(n) - 816000.0) / 4000.0
    return np.stack([np.ones_like(u), u, v, u * u, u * v, v * v, u ** 3, u * u * v, u * v * v, v ** 3], -1)


class Projector:
    """Cubic least-squares fit HK1980 (E,N) -> game (x,z); checked to < 5 cm."""
    def __init__(self, proj):
        es, ns, dst = [], [], []
        for e in np.linspace(829500, 837500, 17):
            for n in np.linspace(813500, 818000, 11):
                lat, lon = hk80_to_wgs84(e, n)
                dst.append(to_game(lat, lon, proj)); es.append(e); ns.append(n)
        self.m, *_ = np.linalg.lstsq(_terms(es, ns), np.array(dst), rcond=None)
        err = np.abs(_terms(es, ns) @ self.m - np.array(dst)).max()
        assert err < 0.05, err

    def __call__(self, e, n):
        return _terms(e, n) @ self.m


def affine(proj):
    return Projector(proj)


def read_accessor(g, binary, index):
    acc = g['accessors'][index]; view = g['bufferViews'][acc['bufferView']]
    count = acc['count']; comps = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[acc['type']]
    dtype = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[acc['componentType']]
    offset = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
    return np.frombuffer(binary, dtype=dtype, count=count * comps, offset=offset).reshape(count, comps)


def terrain_mesh(sheet):
    ensure_extracted(sheet)
    paths = glob.glob(str(ROOT / f'tools/map_source/landsd/extracted/{sheet}/TERRAIN(TB)/*/*.gltf'))
    if not paths: return None
    path = Path(paths[0]); g = json.loads(path.read_text())
    binary = (path.parent / g['buffers'][0]['uri']).read_bytes()
    prim = g['meshes'][0]['primitives'][0]
    pos = read_accessor(g, binary, prim['attributes']['POSITION']).astype(np.float64)
    uv = read_accessor(g, binary, prim['attributes']['TEXCOORD_0']).astype(np.float64) if 'TEXCOORD_0' in prim['attributes'] else None
    # Apply the full node matrix: one sheet (8A) is authored in inches (scale 0.0254).
    M = np.array(g['nodes'][0]['matrix'], dtype=np.float64).reshape(4, 4).T
    world = pos @ M[:3, :3].T + M[:3, 3]
    image = path.parent / g['images'][0]['uri'] if g.get('images') else None
    return {'E': world[:, 0], 'N': -world[:, 2], 'H': world[:, 1], 'uv': uv, 'image': image}


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--ortho-size', type=int, default=4096)
    parser.add_argument('--bounds', type=float, nargs=4, default=[-2910, -480, 2350, 1330])
    args = parser.parse_args()
    proj = projection(); A = affine(proj)
    x0, z0, x1, z1 = args.bounds
    nx = int(round((x1 - x0) / STEP)) + 1; nz = int(round((z1 - z0) / STEP)) + 1
    total = np.zeros((nz, nx)); count = np.zeros((nz, nx))
    ortho_dir = ROOT / 'assets/city/ortho'; ortho_dir.mkdir(parents=True, exist_ok=True)
    ortho_index = []
    for sheet in SHEETS:
        mesh = terrain_mesh(sheet)
        if mesh is None:
            print('NO TERRAIN', sheet); continue
        xz = A(mesh['E'], mesh['N'])
        # Survey spikes (one 2.8 km vertex in 8A) are removed before interpolation.
        good = (mesh['H'] > -10) & (mesh['H'] < 600)
        # Each sheet is a 750 x 600 m HK1980 tile; stray vertices outside it
        # would stretch the triangulation across neighbouring sheets.
        tile = sheet_tile(sheet)
        good &= (mesh['E'] >= tile[0] - 5) & (mesh['E'] <= tile[2] + 5) & (mesh['N'] >= tile[1] - 5) & (mesh['N'] <= tile[3] + 5)
        from scipy.interpolate import LinearNDInterpolator
        interp = LinearNDInterpolator(xz[good], mesh['H'][good])
        lo = np.floor((xz[good].min(0) - [x0, z0]) / STEP).astype(int); hi = np.ceil((xz[good].max(0) - [x0, z0]) / STEP).astype(int)
        lo = np.maximum(lo, 0); hi = np.minimum(hi, [nx - 1, nz - 1])
        gi, gj = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        values = interp(x0 + gi * STEP, z0 + gj * STEP)
        corners = A(np.array([tile[0], tile[2], tile[0]]), np.array([tile[3], tile[3], tile[1]]))
        ux = corners[1] - corners[0]; vz = corners[2] - corners[0]
        rel = np.stack([x0 + gi * STEP - corners[0][0], z0 + gj * STEP - corners[0][1]], -1)
        su = (rel @ ux) / (ux @ ux); sv = (rel @ vz) / (vz @ vz)
        ok = np.isfinite(values) & (su >= -0.002) & (su <= 1.002) & (sv >= -0.002) & (sv <= 1.002)
        np.add.at(total, (gj[ok], gi[ok]), values[ok]); np.add.at(count, (gj[ok], gi[ok]), 1)
        # Orthophoto: UV (0,0) is the image's top-left in glTF; fit the game
        # rectangle from the mesh's own UV/position pairs.
        if mesh['image'] is not None and mesh['uv'] is not None:
            uv = mesh['uv']
            M = np.stack([uv[:, 0], uv[:, 1], np.ones(len(uv))], 1)
            coef, *_ = np.linalg.lstsq(M, xz, rcond=None)  # game = [u v 1] @ coef
            corners = np.array([[0, 0, 1], [1, 0, 1], [0, 1, 1], [1, 1, 1]]) @ coef
            out = ortho_dir / f'{sheet}.jpg'
            if not out.exists():
                im = Image.open(mesh['image']); im.thumbnail((args.ortho_size, args.ortho_size), Image.LANCZOS)
                im.save(out, quality=88)
            ortho_index.append({'sheet': sheet, 'texture': f'res://assets/city/ortho/{sheet}.jpg',
                                'origin': corners[0].round(3).tolist(), 'u_axis': (corners[1] - corners[0]).round(3).tolist(),
                                'v_axis': (corners[2] - corners[0]).round(3).tolist()})
        print('TERRAIN', sheet, tile, len(mesh['H']), 'vertices; height', round(float(mesh['H'].min()), 2), '-', round(float(mesh['H'].max()), 2))
    heights = np.where(count > 0, total / np.maximum(count, 1), np.nan)
    out = ROOT / 'tools/source/city/terrain_grid.npz'; out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, heights=heights.astype(np.float32), origin=np.array([x0, z0]), step=STEP)
    (ortho_dir / 'ortho_index.json').write_text(json.dumps({'source': '© Lands Department, HKSAR Government, via DATA.GOV.HK', 'sheets': ortho_index}, indent=1) + '\n')
    print('GRID', heights.shape, 'filled', round(float(np.isfinite(heights).mean()) * 100, 1), '%')


if __name__ == '__main__':
    main()
