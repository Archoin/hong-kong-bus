import json
from pathlib import Path

FACADES = Path("tools/source/city/facades")

def load_sp(bid):
    return json.loads((FACADES / f"{bid}.json").read_text())

def save_sp(bid, sp):
    (FACADES / f"{bid}.json").write_text(json.dumps(sp, indent=2, ensure_ascii=False) + "\n")

# Clean, razor-aligned Connaught Rd Central (NE = +36.6) & Des Voeux Rd Central (NE = -12.3 / -35.1)
# architectural massing with unified 4.8m ground-floor canopy datum across all street neighbors!

# 1. B342201611001063C0 — Connaught Dark Glass & Silver-Fin Tower (77.83m)
sp = load_sp("B342201611001063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": 17.0, "ne1": 36.6, "nw0": 3.6, "nw1": 24.8},
    "exposed_sides": ["E", "N", "W"],
    "fin_sides": ["E", "N"],
    "fin_proj_m": 0.28,
    "parapet_h": 1.8,
    "crown_material": "anodized_metal_cassette",
    "crown_color": "#c4cacf",
    "tiers": [
        {"z0": 0.0, "z1": 74.2, "insets": {}, "core_material": "curtain_wall_spandrel", "core_color": "#2a343c"},
    ],
    "ground_floor": {
        "E": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#2c3034", "frame": "#6a727a", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.34, "canopy_color": "#343a40", "shop_kind": "cafe", "mix_shutter_cat": True},
        "N": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#2c3034", "frame": "#6a727a", "canopy": True, "canopy_depth_m": 1.25, "canopy_thick_m": 0.34, "canopy_color": "#343a40", "shop_kind": "cafe", "mix_shutter_cat": True},
    },
}
sp["signboards"] = [
    {"zh": "海風咖啡", "en": "Harbour Brew", "bg": "#243b52", "fg": "#ffe5a3", "style": "fascia", "sides": ["E", "N"], "z_bottom": 4.30, "height_m": 0.95, "width_m": 6.4, "offset_m": 0.12}
]
save_sp("B342201611001063C0", sp)

# 2. B342301609701063C0 — Connaught Terracotta Ribbon Office (51.22m)
sp = load_sp("B342301609701063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": 20.2, "ne1": 36.6, "nw0": -1.7, "nw1": 3.6},
    "exposed_sides": ["E"],
    "parapet_h": 1.4,
    "crown_material": "precast_stone",
    "crown_color": "#945842",
    "tiers": [
        {"z0": 0.0, "z1": 49.4, "insets": {}, "core_material": "precast_stone", "core_color": "#945842"},
    ],
    "ground_floor": {
        "E": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#2e2826", "frame": "#5a463c", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.34, "canopy_color": "#3a3230", "shop_kind": "bakery", "mix_shutter_cat": False},
    },
}
sp["signboards"] = [
    {"zh": "善心西餅", "en": "Maysin Bakery", "bg": "#1c1c20", "fg": "#ffffff", "style": "fascia", "sides": ["E"], "z_bottom": 4.30, "height_m": 0.95, "width_m": 4.4, "offset_m": 0.12}
]
save_sp("B342301609701063C0", sp)

# 3. B342341609101063C0 — Connaught Ribbed Stone Tower (76.85m, TamJai + flush 2F framed billboard + SE tall vertical billboard)
sp = load_sp("B342341609101063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": 18.2, "ne1": 36.6, "nw0": -15.9, "nw1": -1.7},
    "exposed_sides": ["E", "S"],
    "fin_sides": ["E"],
    "fin_proj_m": 0.22,
    "parapet_h": 1.6,
    "crown_material": "precast_stone",
    "crown_color": "#d6d0c2",
    "tiers": [
        {"z0": 0.0, "z1": 74.6, "insets": {}, "core_material": "precast_stone", "core_color": "#d6d0c2"},
    ],
    "ground_floor": {
        "E": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#32302e", "frame": "#56524c", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.34, "canopy_color": "#383634", "shop_kind": "noodle_roast", "mix_shutter_cat": True},
    },
}
sp["ad_panels"] = [
    {"side": "E", "z0": 5.8, "z1": 11.4, "u0_frac": 0.04, "u1_frac": 0.96, "offset_m": 0.10},
    {"side": "S", "z0": 38.0, "z1": 70.0, "u0_frac": 0.16, "u1_frac": 0.84, "offset_m": 0.10},
]
sp["signboards"] = [
    {"zh": "談仔四弟", "en": "TaanJai SeiDai", "bg": "#1d5c38", "fg": "#ffe066", "style": "fascia", "sides": ["E"], "z_bottom": 4.30, "height_m": 0.95, "width_m": 6.6, "offset_m": 0.12}
]
save_sp("B342341609101063C0", sp)

# 4. B342121604701063C0 — Central White Stepped Bank Tower (CMB Wing Lung Bank, 95.75m)
sp = load_sp("B342121604701063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": -12.3, "ne1": 36.6, "nw0": -33.7, "nw1": -15.9},
    "exposed_sides": ["E", "W", "N", "S"],
    "parapet_h": 1.8,
    "crown_material": "precast_stone",
    "crown_color": "#eceae4",
    "tiers": [
        {"z0": 0.0, "z1": 16.4, "insets": {}, "core_material": "precast_stone", "core_color": "#e8e6e0"},
        {"z0": 16.4, "z1": 93.4, "insets": {"E": 9.5, "W": 4.2}, "core_material": "precast_stone", "core_color": "#eceae4"},
    ],
    "ground_floor": {
        "E": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#4c4a46", "frame": "#6e6860", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.36, "canopy_color": "#dcd9d2", "shop_kind": "bank_lobby", "mix_shutter_cat": False},
        "W": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#4c4a46", "frame": "#6e6860", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.36, "canopy_color": "#dcd9d2", "shop_kind": "bank_lobby", "mix_shutter_cat": False},
    },
}
sp["ad_panels"] = [
    {"side": "E", "z0": 6.0, "z1": 15.4, "u0_frac": 0.04, "u1_frac": 0.96, "offset_m": 0.12},
    {"side": "W", "z0": 6.0, "z1": 15.4, "u0_frac": 0.04, "u1_frac": 0.96, "offset_m": 0.12},
]
sp["signboards"] = [
    {"zh": "維港銀行", "en": "VHBK CENTRAL", "bg": "#b81c22", "fg": "#ffffff", "style": "fascia", "sides": ["E", "W"], "z_bottom": 4.30, "height_m": 1.05, "width_m": 11.6, "offset_m": 0.12}
]
save_sp("B342121604701063C0", sp)

# 5. B342541606501063C0 — Stepped Ivory Institutional Office (CGCC, 43.37m)
sp = load_sp("B342541606501063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": 11.0, "ne1": 36.6, "nw0": -49.4, "nw1": -33.7},
    "exposed_sides": ["E", "S", "W"],
    "parapet_h": 1.2,
    "crown_material": "precast_stone",
    "crown_color": "#e2ddd0",
    "tiers": [
        {"z0": 0.0, "z1": 25.5, "insets": {}, "core_material": "precast_stone", "core_color": "#e4dfd2"},
        {"z0": 25.5, "z1": 33.5, "insets": {"E": 2.2, "S": 1.8}, "core_material": "precast_stone", "core_color": "#e4dfd2"},
        {"z0": 33.5, "z1": 41.8, "insets": {"E": 4.4, "S": 3.6}, "core_material": "precast_stone", "core_color": "#e2ddd0"},
    ],
    "ground_floor": {
        "E": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#343230", "frame": "#5a544c", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.34, "canopy_color": "#d8d3c6", "shop_kind": "cafe", "mix_shutter_cat": True},
        "S": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#343230", "frame": "#5a544c", "canopy": True, "canopy_depth_m": 1.25, "canopy_thick_m": 0.34, "canopy_color": "#d8d3c6", "shop_kind": "cafe", "mix_shutter_cat": True},
    },
}
sp["signboards"] = [
    {"zh": "大快意", "en": "Gladwood", "bg": "#c4541c", "fg": "#fff2cc", "style": "fascia", "sides": ["E", "S"], "z_bottom": 4.30, "height_m": 0.95, "width_m": 5.8, "offset_m": 0.12}
]
save_sp("B342541606501063C0", sp)

# 6. B341851608301063C0 — Central Bronze Corner Tower (Chinachem Tower, 72.68m)
sp = load_sp("B341851608301063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": -12.3, "ne1": 16.8, "nw0": 4.6, "nw1": 26.0},
    "exposed_sides": ["W", "N", "S"],
    "fin_sides": ["W", "N"],
    "fin_proj_m": 0.24,
    "parapet_h": 1.6,
    "crown_material": "anodized_metal_cassette",
    "crown_color": "#4e3f32",
    "tiers": [
        {"z0": 0.0, "z1": 11.2, "insets": {}, "core_material": "precast_stone", "core_color": "#dcd8ce"},
        {"z0": 11.2, "z1": 70.8, "insets": {"W": 2.2, "N": 1.6}, "core_material": "anodized_metal_cassette", "core_color": "#524336"},
    ],
    "ground_floor": {
        "W": {"height_m": 4.8, "material": "anodized_metal_cassette", "wall": "#4e3c2c", "frame": "#665240", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.36, "canopy_color": "#d4d0c6", "shop_kind": "cafe", "mix_shutter_cat": True},
        "N": {"height_m": 4.8, "material": "anodized_metal_cassette", "wall": "#4e3c2c", "frame": "#665240", "canopy": True, "canopy_depth_m": 1.25, "canopy_thick_m": 0.36, "canopy_color": "#d4d0c6", "shop_kind": "cafe", "mix_shutter_cat": True},
    },
}
sp["signboards"] = [
    {"zh": "大家歡", "en": "Café de Pearl", "bg": "#861e2a", "fg": "#ffde6a", "style": "pill", "sides": ["W", "N"], "z_bottom": 4.30, "height_m": 1.00, "width_m": 4.8, "offset_m": 0.12}
]
save_sp("B341851608301063C0", sp)

# 7. B341941607101063C0 — Pottinger Mid-Rise Commercial (47.01m, narrow office between Chinachem & Hip Shing Hong)
sp = load_sp("B341941607101063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": -12.3, "ne1": 11.7, "nw0": -1.9, "nw1": 4.6},
    "exposed_sides": ["W"],
    "parapet_h": 1.2,
    "crown_material": "hk_mosaic_tile",
    "crown_color": "#d4cec2",
    "tiers": [
        {"z0": 0.0, "z1": 45.4, "insets": {}, "core_material": "hk_mosaic_tile", "core_color": "#dbd5c8"},
    ],
    "ground_floor": {
        "W": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#3c3834", "frame": "#5c544c", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.34, "canopy_color": "#d4cec2", "shop_kind": "pharmacy", "mix_shutter_cat": False},
    },
}
# Make upper windows start right above 5.2m (aligned with harmonious 4.8m canopy!)
for sk in ("N", "S", "E", "W"):
    sp["sides"][sk]["zones"] = [
        {"z0": 0.0, "z1": 4.8, "style": "shopfront", "material": "granite_ashlar", "wall": "#3c3834", "bay_m": 3.25, "floor_h_m": 4.8},
        {"z0": 4.8, "z1": 5.4, "style": "blank", "material": "precast_stone", "wall": "#dbd5c8"},
        {"z0": 5.4, "z1": 44.0, "style": "punched_office", "material": "hk_mosaic_tile", "wall": "#dbd5c8", "glass": "#222e36", "frame": "#52585e", "bay_m": 2.2, "floor_h_m": 3.3, "win_y0": 0.22, "win_y1": 0.78, "win_x_margin": 0.16, "lit_prob": 0.56},
        {"z0": 44.0, "z1": 47.01, "style": "blank", "material": "hk_mosaic_tile", "wall": "#d4cec2"},
    ]
sp["signboards"] = [
    {"zh": "仁濟大藥房", "en": "Yan Chai Dispensary", "bg": "#185e42", "fg": "#ffe596", "style": "fascia", "sides": ["W"], "z_bottom": 4.30, "height_m": 0.95, "width_m": 5.4, "offset_m": 0.12}
]
save_sp("B341941607101063C0", sp)

# 8. B342111606801063C0 — Central Granite-Podium Glass Tower (Hip Shing Hong Centre, 126.0m)
sp = load_sp("B342111606801063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": -12.3, "ne1": 12.2, "nw0": -15.9, "nw1": -1.9},
    "exposed_sides": ["W", "E", "N", "S"],
    "fin_sides": ["W", "E"],
    "fin_proj_m": 0.18,
    "parapet_h": 2.0,
    "crown_material": "anodized_metal_cassette",
    "crown_color": "#aeb4ba",
    "classical_portico": {"side": "W", "height_m": 15.6, "radius_m": 0.54, "color": "#24302e"},
    "tiers": [
        {"z0": 0.0, "z1": 123.5, "insets": {}, "core_material": "anodized_metal_cassette", "core_color": "#7c848c"},
    ],
    "ground_floor": {
        "W": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#263230", "frame": "#7a8288", "canopy": True, "canopy_depth_m": 1.45, "canopy_thick_m": 0.28, "canopy_color": "#343e3c", "shop_kind": "bank_lobby", "mix_shutter_cat": False},
    },
}
sp["ad_panels"] = [
    {"side": "W", "z0": 6.2, "z1": 11.2, "u0_frac": 0.22, "u1_frac": 0.78, "offset_m": 0.10}
]
sp["signboards"] = [
    {"zh": "協成中心", "en": "Central Wealth Plaza", "bg": "#24302e", "fg": "#f2d688", "style": "fascia", "sides": ["W"], "z_bottom": 12.0, "height_m": 1.45, "width_m": 7.6, "offset_m": 0.16}
]
save_sp("B342111606801063C0", sp)

# 9. B342201603601063C0 — Des Voeux Mosaic Commercial Tower (DBS / StarSea corner, 54.53m)
sp = load_sp("B342201603601063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": -12.3, "ne1": 7.8, "nw0": -49.6, "nw1": -33.7},
    "exposed_sides": ["W", "S"],
    "parapet_h": 1.4,
    "crown_material": "anodized_metal_cassette",
    "crown_color": "#3c424a",
    "tiers": [
        {"z0": 0.0, "z1": 38.0, "insets": {}, "core_material": "curtain_wall_spandrel", "core_color": "#3c424a"},
        {"z0": 38.0, "z1": 52.8, "insets": {"S": 2.4}, "core_material": "curtain_wall_spandrel", "core_color": "#3c424a"},
    ],
    "ground_floor": {
        "W": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#2c2e32", "frame": "#666c74", "canopy": True, "canopy_depth_m": 1.35, "canopy_thick_m": 0.34, "canopy_color": "#34383e", "shop_kind": "bank_lobby", "mix_shutter_cat": False},
        "S": {"height_m": 4.8, "material": "granite_ashlar", "wall": "#2c2e32", "frame": "#666c74", "canopy": True, "canopy_depth_m": 1.25, "canopy_thick_m": 0.34, "canopy_color": "#34383e", "shop_kind": "bank_lobby", "mix_shutter_cat": False},
    },
}
for sk in ("N", "S", "E", "W"):
    sp["sides"][sk]["zones"] = [
        {"z0": 0.0, "z1": 4.8, "style": "lobby", "material": "granite_ashlar", "wall": "#2c2e32", "bay_m": 3.8, "floor_h_m": 4.8},
        {"z0": 4.8, "z1": 16.0, "style": "blank", "material": "anodized_metal_cassette", "wall": "#3c424a"} if sk == "W" else {"z0": 4.8, "z1": 16.0, "style": "ribbon", "material": "curtain_wall_spandrel", "wall": "#40464e", "glass": "#1e2c36", "frame": "#6a727a", "bay_m": 2.6, "floor_h_m": 3.4, "win_y0": 0.20, "win_y1": 0.82, "lit_prob": 0.56},
        {"z0": 16.0, "z1": 51.2, "style": "ribbon", "material": "curtain_wall_spandrel", "wall": "#40464e", "glass": "#1e2c36", "frame": "#6a727a", "bay_m": 2.6, "floor_h_m": 3.4, "win_y0": 0.20, "win_y1": 0.82, "lit_prob": 0.56},
        {"z0": 51.2, "z1": 54.53, "style": "blank", "material": "anodized_metal_cassette", "wall": "#3c424a"},
    ]
sp["ad_panels"] = [
    {"side": "W", "z0": 6.0, "z1": 15.2, "u0_frac": 0.06, "u1_frac": 0.94, "offset_m": 0.12}
]
sp["signboards"] = [
    {"zh": "星海銀行", "en": "StarSea Bank", "bg": "#1c2026", "fg": "#f04444", "style": "fascia", "sides": ["W", "S"], "z_bottom": 4.30, "height_m": 0.95, "width_m": 6.6, "offset_m": 0.12}
]
save_sp("B342201603601063C0", sp)

# 10. B342351603201063C0 — Des Voeux Street Pavilion (4.04m)
sp = load_sp("B342351603201063C0")
sp["arch_v4"] = {
    "obb_override": {"ne0": -11.5, "ne1": 5.5, "nw0": -55.8, "nw1": -51.4},
    "exposed_sides": ["W", "S", "E"],
    "parapet_h": 0.45,
    "crown_material": "anodized_metal_cassette",
    "crown_color": "#384e4a",
    "tiers": [
        {"z0": 0.0, "z1": 3.55, "insets": {}, "core_material": "granite_ashlar", "core_color": "#384e4a"},
    ],
    "ground_floor": {
        "W": {"height_m": 3.55, "material": "granite_ashlar", "wall": "#384e4a", "frame": "#667874", "canopy": True, "canopy_depth_m": 0.85, "canopy_thick_m": 0.26, "canopy_color": "#2f4440", "shop_kind": "convenience", "mix_shutter_cat": False},
        "S": {"height_m": 3.55, "material": "granite_ashlar", "wall": "#384e4a", "frame": "#667874", "canopy": True, "canopy_depth_m": 0.85, "canopy_thick_m": 0.26, "canopy_color": "#2f4440", "shop_kind": "convenience", "mix_shutter_cat": False},
    },
}
sp["signboards"] = [
    {"zh": "廿五時便利", "en": "Hour25 Mart", "bg": "#1d5c38", "fg": "#ffe066", "style": "fascia", "sides": ["W", "S"], "z_bottom": 3.15, "height_m": 0.72, "width_m": 3.8, "offset_m": 0.10}
]
save_sp("B342351603201063C0", sp)

# 11-16. SW side of Des Voeux Rd Central (razor-aligned along NE = -35.1!)
sw_configs = [
    ("B341531606601063C0", {"ne0": -56.0, "ne1": -35.1, "nw0": 12.0, "nw1": 25.4}, ["E", "N", "W"], "cafe", True),
    ("B341681606001063C0", {"ne0": -56.0, "ne1": -35.1, "nw0": -2.0, "nw1": 12.0}, ["E", "S", "W"], "cafe", True),
    ("B341791604501063C0", {"ne0": -51.3, "ne1": -35.1, "nw0": -16.5, "nw1": -2.0}, ["E", "W"], "pharmacy", True),
    ("B341851603801063C0", {"ne0": -49.8, "ne1": -35.1, "nw0": -28.9, "nw1": -16.5}, ["E", "S", "W"], "convenience", True),
    ("B341631603201063C0", {"ne0": -60.6, "ne1": -49.8, "nw0": -23.8, "nw1": -6.8}, ["W", "S", "N"], "pharmacy", False),
    ("B341551602801063C0", {"ne0": -65.2, "ne1": -60.6, "nw0": -20.5, "nw1": -6.5}, ["W", "S", "N"], "bakery", False),
]
for bid, obb, exp, skind, mix_cat in sw_configs:
    sp = load_sp(bid)
    h_tot = max(float(z.get("z1", 30.0)) for z in sp["sides"]["E"].get("zones", [{"z1": 30.0}]))
    gf = {}
    if "E" in exp:
        gf["E"] = {"height_m": 4.8, "material": "granite_ashlar", "wall": "#383634", "frame": "#5a5652", "canopy": True, "canopy_depth_m": 1.30, "canopy_thick_m": 0.34, "canopy_color": "#484642", "shop_kind": skind, "mix_shutter_cat": mix_cat}
    if "W" in exp and bid in ("B341551602801063C0",):
        gf["W"] = {"height_m": 4.5, "material": "granite_ashlar", "wall": "#383634", "frame": "#5a5652", "canopy": True, "canopy_depth_m": 1.0, "canopy_thick_m": 0.30, "canopy_color": "#484642", "shop_kind": skind, "mix_shutter_cat": False}
    sp["arch_v4"] = {
        "obb_override": obb,
        "exposed_sides": exp,
        "parapet_h": 1.2,
        "crown_material": sp.get("default_material", "precast_stone"),
        "crown_color": sp.get("swatches", {}).get("blank", "#c6c2ba"),
        "tiers": [
            {"z0": 0.0, "z1": max(4.0, h_tot - 1.5), "insets": {}, "core_material": sp.get("default_material", "precast_stone"), "core_color": sp.get("swatches", {}).get("blank", "#c6c2ba")},
        ],
        "ground_floor": gf,
    }
    # Align upper zones cleanly to start at 5.2m (above harmonious 4.8m canopy!)
    for sk in ("N", "S", "E", "W"):
        zs = sp["sides"][sk].get("zones", [])
        for z in zs:
            if z.get("style") == "shopfront":
                z["z1"] = 4.8
            elif z.get("style") == "blank" and float(z.get("z0", 0)) < 12.0 and float(z.get("z1", 0)) < 15.0:
                z["z0"] = 4.8
                z["z1"] = 5.4
            elif z.get("style") in ("ribbon", "punched_office", "curtain_wall", "punched") and float(z.get("z0", 0)) < 12.0:
                z["z0"] = 5.4
    if bid == "B341681606001063C0":
        sp["signboards"] = [
            {"zh": "金記冰室", "en": "Kam Kee Cafe", "bg": "#1e5c4a", "fg": "#ffe596", "style": "fascia", "sides": ["E"], "z_bottom": 4.30, "height_m": 0.95, "width_m": 5.6, "offset_m": 0.12}
        ]
    save_sp(bid, sp)

print("Configured clean parametric arch_v4 for all 16 active block_5_2 buildings!")
