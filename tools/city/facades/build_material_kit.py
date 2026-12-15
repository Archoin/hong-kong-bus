#!/usr/bin/env python3
"""Generate the shared Tier-1 Hong Kong Architectural PBR Material Kit.

Produces 8 seamless, dirt-free, high-resolution (512x512) architectural detail
material presets in `assets/city/materials/facade_kit/`:
  0. granite_ashlar          - Honed/polished ashlar granite blocks (Central podiums, Wing On House)
  1. precast_stone           - Architectural precast stone/limestone panels with crisp joints
  2. anodized_metal_cassette - Brushed anodized metal cladding panels with shadow reveals (Chinachem)
  3. hk_mosaic_tile          - Classic HK ceramic mosaic tiles with crisp grout & glaze variation
  4. painted_concrete        - Clean painted concrete/render with fine stipple & formwork seams
  5. plaster                 - Smooth architectural plaster with subtle micro-variation
  6. curtain_wall_spandrel   - Sleek metallic/fritted spandrel panels with transom shadow joints
  7. red_brick               - Heritage red-brick stretcher bond with crisp mortar joints

Each preset outputs:
  - <name>_albedo.png : Neutral luminance multiplier (centered ~0.92-1.0) for tinting in shader
  - <name>_rough.png  : Grayscale roughness map (0..255 -> 0.0..1.0)
  - <name>_normal.png : Seamless tangent-space normal map (OpenGL +Y up)

Plus `materials.json` recording preset IDs, default PBR constants, and metric tile scale.
"""
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "assets/city/materials/facade_kit"
SIZE = 512

MATERIAL_LIBRARY = [
    {
        "id": 0,
        "name": "granite_ashlar",
        "tile_scale_m": 2.4,
        "default_rough": 0.24,
        "default_metal": 0.06,
        "normal_strength": 1.15,
        "description": "Honed/polished ashlar granite cladding with crisp recessed joints",
    },
    {
        "id": 1,
        "name": "precast_stone",
        "tile_scale_m": 2.8,
        "default_rough": 0.56,
        "default_metal": 0.0,
        "normal_strength": 1.10,
        "description": "Matte-satin architectural precast stone/limestone panels",
    },
    {
        "id": 2,
        "name": "anodized_metal_cassette",
        "tile_scale_m": 2.4,
        "default_rough": 0.26,
        "default_metal": 0.84,
        "normal_strength": 1.25,
        "description": "Brushed anodized bronze/aluminum cladding cassettes with shadow reveals",
    },
    {
        "id": 3,
        "name": "hk_mosaic_tile",
        "tile_scale_m": 1.2,
        "default_rough": 0.40,
        "default_metal": 0.0,
        "normal_strength": 1.35,
        "description": "Classic Hong Kong ceramic mosaic tiles with crisp grout lines",
    },
    {
        "id": 4,
        "name": "painted_concrete",
        "tile_scale_m": 3.2,
        "default_rough": 0.84,
        "default_metal": 0.0,
        "normal_strength": 0.85,
        "description": "Clean painted concrete/render with fine micro-stipple and formwork seams",
    },
    {
        "id": 5,
        "name": "plaster",
        "tile_scale_m": 2.5,
        "default_rough": 0.80,
        "default_metal": 0.0,
        "normal_strength": 0.65,
        "description": "Smooth architectural plaster/stucco with subtle trowel variation",
    },
    {
        "id": 6,
        "name": "curtain_wall_spandrel",
        "tile_scale_m": 2.4,
        "default_rough": 0.18,
        "default_metal": 0.52,
        "normal_strength": 1.05,
        "description": "Metallic/fritted curtain-wall spandrel bands with crisp transom joints",
    },
    {
        "id": 7,
        "name": "red_brick",
        "tile_scale_m": 1.6,
        "default_rough": 0.74,
        "default_metal": 0.0,
        "normal_strength": 1.45,
        "description": "Clean heritage brick stretcher bond with crisp recessed mortar",
    },
]


def _tileable_noise(size: int, freq: int, seed: int) -> np.ndarray:
    """Periodic value noise on [0, 1] with exact wrap-around continuity."""
    rng = np.random.default_rng(seed)
    grid = rng.random((freq, freq), dtype=np.float32)
    ys = np.linspace(0.0, freq, size, endpoint=False, dtype=np.float32)
    xs = np.linspace(0.0, freq, size, endpoint=False, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32) % freq
    x0 = np.floor(xs).astype(np.int32) % freq
    y1 = (y0 + 1) % freq
    x1 = (x0 + 1) % freq
    fy = ys - np.floor(ys)
    fx = xs - np.floor(xs)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fx = fx * fx * (3.0 - 2.0 * fx)

    v00 = grid[np.ix_(y0, x0)]
    v10 = grid[np.ix_(y0, x1)]
    v01 = grid[np.ix_(y1, x0)]
    v11 = grid[np.ix_(y1, x1)]
    top = v00 * (1.0 - fx[None, :]) + v10 * fx[None, :]
    bot = v01 * (1.0 - fx[None, :]) + v11 * fx[None, :]
    return top * (1.0 - fy[:, None]) + bot * fy[:, None]


def _fbm(size: int, base_freq: int, octaves: int, seed: int) -> np.ndarray:
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    for o in range(octaves):
        out += amp * _tileable_noise(size, base_freq * (1 << o), seed + o * 97)
        tot += amp
        amp *= 0.5
    return out / max(tot, 1e-6)


def _height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    """Seamless periodic Sobel normal map (OpenGL +Y up)."""
    h = height.astype(np.float32)
    # Periodic wrap via np.roll
    tl = np.roll(np.roll(h, 1, axis=0), 1, axis=1)
    tc = np.roll(h, 1, axis=0)
    tr = np.roll(np.roll(h, 1, axis=0), -1, axis=1)
    ml = np.roll(h, 1, axis=1)
    mr = np.roll(h, -1, axis=1)
    bl = np.roll(np.roll(h, -1, axis=0), 1, axis=1)
    bc = np.roll(h, -1, axis=0)
    br = np.roll(np.roll(h, -1, axis=0), -1, axis=1)

    dx = (tr + 2.0 * mr + br) - (tl + 2.0 * ml + bl)
    dy = (bl + 2.0 * bc + br) - (tl + 2.0 * tc + tr)

    nx = -dx * strength
    ny = dy * strength
    nz = np.ones_like(h)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len

    rgb = np.stack([(nx * 0.5 + 0.5), (ny * 0.5 + 0.5), (nz * 0.5 + 0.5)], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def _grid_joints(size: int, cols: int, rows: int, joint_px: int, stagger: bool = False):
    """Return (joint_mask [0..1], bevel_height [0..1], cell_id_y, cell_id_x)."""
    yy, xx = np.mgrid[0:size, 0:size]
    row_h = size / rows
    col_w = size / cols

    ry = np.floor(yy / row_h).astype(np.int32)
    x_shift = ((ry % 2) * (col_w * 0.5)) if stagger else 0.0
    xs = (xx + x_shift) % size
    cx = np.floor(xs / col_w).astype(np.int32)

    dy = np.minimum(yy % row_h, row_h - (yy % row_h))
    dx = np.minimum(xs % col_w, col_w - (xs % col_w))
    d = np.minimum(dx, dy)

    joint = np.clip(1.0 - (d - joint_px * 0.5) / max(1.0, joint_px * 0.5), 0.0, 1.0)
    bevel = np.clip((d - joint_px * 0.6) / max(2.0, joint_px * 1.6), 0.0, 1.0)
    return joint.astype(np.float32), bevel.astype(np.float32), ry, cx


def _gen_granite_ashlar(size: int):
    joint, bevel, ry, cx = _grid_joints(size, cols=2, rows=4, joint_px=3, stagger=True)
    rng = np.random.default_rng(101)
    block_var = rng.uniform(0.93, 1.03, size=(4, 2)).astype(np.float32)
    bvar = block_var[ry % 4, cx % 2]
    speck = _fbm(size, 32, 4, seed=102)
    fine = _tileable_noise(size, 128, seed=103)

    alb = bvar * (0.94 + 0.09 * speck + 0.04 * (fine - 0.5))
    alb = alb * (1.0 - 0.24 * joint)
    rough = 0.20 + 0.08 * speck + 0.45 * joint
    height = bevel * (0.88 + 0.08 * speck + 0.04 * fine)
    return alb, rough, _height_to_normal(height, 2.4)


def _gen_precast_stone(size: int):
    joint, bevel, ry, cx = _grid_joints(size, cols=2, rows=4, joint_px=4, stagger=False)
    rng = np.random.default_rng(201)
    block_var = rng.uniform(0.95, 1.02, size=(4, 2)).astype(np.float32)
    bvar = block_var[ry % 4, cx % 2]
    grain = _fbm(size, 16, 4, seed=202)
    pore = _tileable_noise(size, 128, seed=203)

    alb = bvar * (0.94 + 0.08 * grain - 0.03 * pore) * (1.0 - 0.22 * joint)
    rough = 0.50 + 0.14 * grain + 0.28 * joint
    height = bevel * (0.86 + 0.10 * grain - 0.04 * pore)
    return alb, rough, _height_to_normal(height, 2.2)


def _gen_anodized_metal_cassette(size: int):
    joint, bevel, ry, cx = _grid_joints(size, cols=2, rows=3, joint_px=4, stagger=False)
    rng = np.random.default_rng(301)
    panel_var = rng.uniform(0.94, 1.04, size=(3, 2)).astype(np.float32)
    pvar = panel_var[ry % 3, cx % 2]
    # Fine horizontal brushed metal grain (anisotropic)
    brush_y = _tileable_noise(size, 128, seed=302)
    brush_x = _tileable_noise(size, 8, seed=303)
    brush = 0.65 * brush_y + 0.35 * brush_x
    broad = _fbm(size, 4, 2, seed=304)

    alb = pvar * (0.94 + 0.06 * brush + 0.04 * (broad - 0.5)) * (1.0 - 0.42 * joint)
    rough = 0.22 + 0.09 * brush + 0.45 * joint
    height = bevel * (0.94 + 0.03 * brush)
    return alb, rough, _height_to_normal(height, 2.8)


def _gen_hk_mosaic_tile(size: int):
    joint, bevel, ry, cx = _grid_joints(size, cols=16, rows=16, joint_px=2, stagger=False)
    rng = np.random.default_rng(401)
    tile_var = rng.uniform(0.90, 1.06, size=(16, 16)).astype(np.float32)
    tvar = tile_var[ry % 16, cx % 16]
    glaze = _fbm(size, 16, 3, seed=402)

    # Crisp slightly lighter/cooler grout vs glazed ceramic tile
    alb = tvar * (0.95 + 0.06 * glaze) * (1.0 - 0.16 * joint)
    rough = 0.30 + 0.14 * (1.0 - tvar * 0.5) + 0.52 * joint
    height = bevel * (0.92 + 0.05 * glaze)
    return alb, rough, _height_to_normal(height, 2.6)


def _gen_painted_concrete(size: int):
    # Subtle horizontal formwork lifts every 1/2 tile
    joint, bevel, _, _ = _grid_joints(size, cols=1, rows=2, joint_px=2, stagger=False)
    broad = _fbm(size, 8, 4, seed=501)
    stipple = _tileable_noise(size, 128, seed=502)

    alb = (0.93 + 0.08 * broad + 0.03 * (stipple - 0.5)) * (1.0 - 0.08 * joint)
    rough = 0.78 + 0.12 * broad + 0.06 * stipple
    height = (0.85 + 0.10 * broad + 0.05 * stipple) * (0.92 + 0.08 * bevel)
    return alb, rough, _height_to_normal(height, 1.4)


def _gen_plaster(size: int):
    trowel = _fbm(size, 6, 4, seed=601)
    fine = _tileable_noise(size, 96, seed=602)

    alb = 0.95 + 0.06 * trowel + 0.02 * (fine - 0.5)
    rough = 0.74 + 0.12 * trowel + 0.04 * fine
    height = 0.88 + 0.09 * trowel + 0.03 * fine
    return alb, rough, _height_to_normal(height, 1.1)


def _gen_curtain_wall_spandrel(size: int):
    # Horizontal spandrel bands with crisp transom shadow joints & vertical mullion lines
    joint, bevel, ry, cx = _grid_joints(size, cols=3, rows=2, joint_px=4, stagger=False)
    rng = np.random.default_rng(701)
    pvar = rng.uniform(0.95, 1.03, size=(2, 3)).astype(np.float32)[ry % 2, cx % 3]
    micro = _fbm(size, 16, 3, seed=702)

    alb = pvar * (0.96 + 0.04 * micro) * (1.0 - 0.45 * joint)
    rough = 0.14 + 0.08 * micro + 0.55 * joint
    height = bevel * (0.96 + 0.02 * micro)
    return alb, rough, _height_to_normal(height, 2.5)


def _gen_red_brick(size: int):
    joint, bevel, ry, cx = _grid_joints(size, cols=4, rows=12, joint_px=3, stagger=True)
    rng = np.random.default_rng(801)
    brick_var = rng.uniform(0.84, 1.08, size=(12, 4)).astype(np.float32)
    bvar = brick_var[ry % 12, cx % 4]
    clay = _fbm(size, 24, 3, seed=802)

    # Mortar is pale neutral relative to brick face so tinting still looks natural
    alb_brick = bvar * (0.92 + 0.10 * clay)
    alb = alb_brick * (1.0 - joint) + 0.78 * joint
    rough = 0.68 + 0.14 * clay + 0.22 * joint
    height = bevel * (0.86 + 0.12 * clay)
    return alb, rough, _height_to_normal(height, 3.0)


GENERATORS = {
    "granite_ashlar": _gen_granite_ashlar,
    "precast_stone": _gen_precast_stone,
    "anodized_metal_cassette": _gen_anodized_metal_cassette,
    "hk_mosaic_tile": _gen_hk_mosaic_tile,
    "painted_concrete": _gen_painted_concrete,
    "plaster": _gen_plaster,
    "curtain_wall_spandrel": _gen_curtain_wall_spandrel,
    "red_brick": _gen_red_brick,
}


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {"version": 3, "size": SIZE, "materials": []}
    for spec in MATERIAL_LIBRARY:
        name = spec["name"]
        alb, rough, nrm = GENERATORS[name](SIZE)
        alb_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
        rough_u8 = np.clip(np.round(rough * 255.0), 0, 255).astype(np.uint8)

        alb_rgb = np.stack([alb_u8, alb_u8, alb_u8], axis=-1)
        rough_rgb = np.stack([rough_u8, rough_u8, rough_u8], axis=-1)

        Image.fromarray(alb_rgb, mode="RGB").save(OUT_DIR / f"{name}_albedo.png")
        Image.fromarray(rough_rgb, mode="RGB").save(OUT_DIR / f"{name}_rough.png")
        Image.fromarray(nrm, mode="RGB").save(OUT_DIR / f"{name}_normal.png")

        entry = dict(spec)
        entry["albedo"] = f"assets/city/materials/facade_kit/{name}_albedo.png"
        entry["rough"] = f"assets/city/materials/facade_kit/{name}_rough.png"
        entry["normal"] = f"assets/city/materials/facade_kit/{name}_normal.png"
        manifest["materials"].append(entry)
        print(f"  [kit] {spec['id']}: {name} ({SIZE}x{SIZE}, tile={spec['tile_scale_m']}m)")

    (OUT_DIR / "materials.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Wrote {len(MATERIAL_LIBRARY)} Tier-1 PBR presets to {OUT_DIR}")


if __name__ == "__main__":
    main()
