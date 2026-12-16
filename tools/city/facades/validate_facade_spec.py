#!/usr/bin/env python3
"""Hard automated validator for Tier-1/Tier-2 v3 building facade specs.

Fails fast (exit code 1) before build/export if any guardrail is violated:
  1. Every building in the block has a valid `<BID>.json` spec with `role` and `review`.
  2. Every non-blank zone specifies a valid Tier-1 `material` preset (never None/omitted).
  3. Atlas size is hard-capped at <= 4096x4096 per block.
  4. Utility boxes, lift shafts, and low/plain structures cannot receive blanket
     `projected_heritage` UV mode or office/curtain-wall window projections.
  5. Zero real commercial trademarks (checked against `docs/brand_alternatives.csv`).
  6. Every building JSON records real Hong Kong reference paths/URLs (per AGENTS.md).
  7. Any `relief_presets` entries use only finite supported preset types.

Usage:
  .venv-city/bin/python tools/city/facades/validate_facade_spec.py block_5_2
"""
import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KIT_MANIFEST = ROOT / "assets/city/materials/facade_kit/materials.json"
BRAND_CSV = ROOT / "docs/brand_alternatives.csv"

MAX_ATLAS_DIM = 4096
VALID_ROLES = {"hero", "regular", "utility"}
VALID_UV_MODES = {"standard", "projected_heritage", "curved_glass", "market"}
VALID_RELIEF_TYPES = {"vertical_ribs", "horizontal_ledges", "podium_columns", "shopfront_frames"}
VALID_SIDES = {"N", "S", "E", "W"}
VALID_SHOP_KINDS = {
    "cafe", "cafe_shadow", "bakery", "noodle_roast",
    "pharmacy", "pharmacy_sticker", "convenience",
    "shutter_cat", "bank_lobby", "lobby",
}
WINDOW_STYLES = {
    "curtain_wall", "ribbon", "office", "punched_office",
    "residential", "punched", "tenement",
    "retail", "shopfront", "lobby", "arcade",
}

# Fields checked for real commercial trademarks (excludes `references` / `notes` / `follow_up`
# which document real HK reference photo filenames and street addresses per AGENTS.md)
VISIBLE_TEXT_KEYS = {"name", "title", "zh", "en", "label", "shop", "sign", "text"}


def load_valid_materials() -> set[str]:
    data = json.loads(KIT_MANIFEST.read_text())
    return {m["name"] for m in data["materials"]}


def load_forbidden_trademarks() -> list[str]:
    """Parse real commercial brand names (Chinese & English) from docs/brand_alternatives.csv."""
    terms: list[str] = []
    if not BRAND_CSV.exists():
        return terms
    with BRAND_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw = (row.get("原名称") or "").strip()
            if not raw:
                continue
            # Split "大家乐 (Café de Coral)" -> ["大家乐", "Café de Coral"]
            m = re.match(r"^([^\(（]+?)(?:\s*[\(（]([^\)）]+)[\)）])?$", raw)
            if m:
                zh = m.group(1).strip()
                en = (m.group(2) or "").strip()
                if len(zh) >= 2:
                    terms.append(zh)
                # Skip very short generic tokens; keep distinct commercial names/acronyms
                if len(en) >= 3:
                    terms.append(en)
            else:
                terms.append(raw)
    # Also add traditional-Chinese equivalents of common chains in HK
    extra_hk_trad = [
        "大家樂", "大快活", "美心", "翠華", "麥當勞", "肯德基", "星巴克",
        "太平洋咖啡", "譚仔三哥", "屈臣氏", "萬寧", "周大福", "周生生",
        "六福珠寶", "豐澤", "百老匯", "惠康", "百佳", "匯豐", "恒生銀行",
        "中銀香港", "渣打銀行", "東亞銀行", "時代廣場", "海港城", "朗豪坊",
        "國際金融中心", "環球貿易廣場", "太古廣場", "華懋", "Cafe de Coral",
        "ChinaChem", "Chinachem",
    ]
    for t in extra_hk_trad:
        if t not in terms:
            terms.append(t)
    return terms


def _polygon_area(geom: dict) -> float:
    def ring_area(ring):
        if len(ring) < 3:
            return 0.0
        s = 0.0
        for a, b in zip(ring, ring[1:]):
            s += a[0] * b[1] - b[0] * a[1]
        return abs(s) * 0.5

    gtype = geom.get("type")
    if gtype == "Polygon":
        coords = geom.get("coordinates", [])
        return ring_area(coords[0]) if coords else 0.0
    if gtype == "MultiPolygon":
        return sum(ring_area(p[0]) for p in geom.get("coordinates", []) if p)
    return 0.0


def _scan_trademarks(obj, path: str, forbidden: list[str], errors: list[str]):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("references", "notes", "follow_up", "approval_evidence"):
                continue
            if k in VISIBLE_TEXT_KEYS and isinstance(v, str):
                low = v.lower()
                for term in forbidden:
                    if term.lower() in low:
                        errors.append(f"{path}.{k}: forbidden commercial trademark {term!r} found in {v!r}")
            else:
                _scan_trademarks(v, f"{path}.{k}", forbidden, errors)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _scan_trademarks(item, f"{path}[{idx}]", forbidden, errors)


def validate_block(block_name: str) -> tuple[bool, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    manifest_path = ROOT / "tools/source/city/blocks" / f"{block_name}.json"
    if not manifest_path.exists():
        return False, [f"Block manifest not found: {manifest_path}"], warnings

    manifest = json.loads(manifest_path.read_text())
    valid_mats = load_valid_materials()
    forbidden = load_forbidden_trademarks()

    est_total_area_px = 0

    for row in manifest["buildings"]:
        bid = row["id"]
        spec_path = ROOT / "tools/source/city/facades" / f"{bid}.json"
        if not spec_path.exists():
            errors.append(f"{bid}: missing spec file {spec_path.relative_to(ROOT)}")
            continue

        try:
            spec = json.loads(spec_path.read_text())
        except Exception as exc:
            errors.append(f"{bid}: invalid JSON ({exc})")
            continue

        height_m = float(row["height"])
        fp_area = max(
            _polygon_area(row.get("ground_geometry", {})),
            _polygon_area(row.get("footprint_geometry", {})),
        )

        # 1. Role & review metadata
        role = spec.get("role")
        if role not in VALID_ROLES:
            errors.append(f"{bid}: missing/invalid `role` {role!r} (must be one of {sorted(VALID_ROLES)})")

        review = spec.get("review")
        if not isinstance(review, dict) or not review.get("street") or not review.get("status"):
            errors.append(f"{bid}: missing required `review` object with `street` and `status`")

        # 2. Real Hong Kong references (AGENTS.md)
        refs = spec.get("references")
        if not isinstance(refs, list) or len(refs) == 0:
            errors.append(f"{bid}: missing `references` list (AGENTS.md requires real HK photo/LandsD references)")
        else:
            for ri, ref in enumerate(refs):
                if isinstance(ref, str):
                    src = ref
                elif isinstance(ref, dict):
                    src = ref.get("source") or ref.get("url") or ref.get("path") or ""
                else:
                    src = ""
                if not src:
                    errors.append(f"{bid}.references[{ri}]: empty reference source")
                elif not (src.startswith("http://") or src.startswith("https://")):
                    if not (ROOT / src).exists():
                        errors.append(f"{bid}.references[{ri}]: local reference path does not exist: {src}")

        # 3. Utility / lift shaft / party wall protection
        uv_mode = spec.get("uv_mode", "standard")
        if uv_mode not in VALID_UV_MODES:
            errors.append(f"{bid}: invalid `uv_mode` {uv_mode!r}")

        is_utility_like = (role == "utility") or (height_m < 6.0) or (fp_area < 45.0 and not spec.get("allow_windows", False))
        if is_utility_like and uv_mode == "projected_heritage":
            errors.append(f"{bid}: utility/small structure (role={role}, h={height_m:.1f}m, area={fp_area:.1f}m2) cannot use uv_mode='projected_heritage'")
        if role == "regular" and uv_mode == "projected_heritage":
            errors.append(f"{bid}: regular building must use uv_mode='standard' (projected_heritage is restricted to hero landmarks)")

        # 4. Default material & per-zone material presets
        def_mat = spec.get("default_material")
        if def_mat not in valid_mats:
            errors.append(f"{bid}: missing/invalid `default_material` {def_mat!r} (valid: {sorted(valid_mats)})")

        for sw_k, sw_m in spec.get("swatch_materials", {}).items():
            if sw_m not in valid_mats:
                errors.append(f"{bid}.swatch_materials.{sw_k}: invalid material {sw_m!r}")

        dims = spec.get("elevation_axes", {}).get("dimensions_m", [20.0, 20.0])
        for sk in ("N", "S", "E", "W"):
            sdef = spec.get("sides", {}).get(sk)
            if not isinstance(sdef, dict):
                errors.append(f"{bid}.sides.{sk}: missing side definition")
                continue
            if sdef.get("blank_swatch"):
                continue

            wm = float(dims[0] if sk in ("N", "S") else dims[1])
            est_total_area_px += int(round(wm * 10.0)) * int(round(height_m * 10.0))

            s_mat = sdef.get("material", def_mat)
            if s_mat not in valid_mats:
                errors.append(f"{bid}.sides.{sk}: invalid side `material` {s_mat!r}")

            zones = sdef.get("zones", [])
            if not zones:
                errors.append(f"{bid}.sides.{sk}: non-blank side must define at least one zone")
            for zi, z in enumerate(zones):
                style = z.get("style", "blank")
                z_mat = z.get("material")
                if style != "blank" and z_mat not in valid_mats:
                    errors.append(f"{bid}.sides.{sk}.zones[{zi}]: non-blank zone missing valid `material` (got {z_mat!r})")
                elif z_mat is not None and z_mat not in valid_mats:
                    errors.append(f"{bid}.sides.{sk}.zones[{zi}]: invalid `material` {z_mat!r}")

                if is_utility_like and style in WINDOW_STYLES and not spec.get("allow_windows", False):
                    errors.append(f"{bid}.sides.{sk}.zones[{zi}]: utility/lift shaft cannot have windowed style {style!r}")

        # 5. Relief presets validation
        for pi, preset in enumerate(spec.get("relief_presets", [])):
            pt = preset.get("type")
            if pt not in VALID_RELIEF_TYPES:
                errors.append(f"{bid}.relief_presets[{pi}]: unsupported relief type {pt!r} (valid: {sorted(VALID_RELIEF_TYPES)})")

        # 5b. Clean parametric 3D architecture (`arch_v4`) guardrails
        arch = spec.get("arch_v4")
        if arch is not None:
            if not isinstance(arch, dict):
                errors.append(f"{bid}.arch_v4: must be a JSON object")
            else:
                for sk in arch.get("exposed_sides", []):
                    if sk not in VALID_SIDES:
                        errors.append(f"{bid}.arch_v4.exposed_sides: invalid side {sk!r}")
                for ti, tier in enumerate(arch.get("tiers", [])):
                    tz0 = float(tier.get("z0", 0.0))
                    tz1 = float(tier.get("z1", 0.0))
                    if tz1 <= tz0 + 0.1:
                        errors.append(f"{bid}.arch_v4.tiers[{ti}]: z1 ({tz1}) must be > z0 ({tz0})")
                    for ik in tier.get("insets", {}).keys():
                        if ik not in VALID_SIDES:
                            errors.append(f"{bid}.arch_v4.tiers[{ti}].insets: invalid side {ik!r}")
                    for sbi, sbx in enumerate(tier.get("boxes", [])):
                        for ik in sbx.get("insets", {}).keys():
                            if ik not in VALID_SIDES:
                                errors.append(f"{bid}.arch_v4.tiers[{ti}].boxes[{sbi}].insets: invalid side {ik!r}")
                        for sk in sbx.get("exposed_sides", []):
                            if sk not in VALID_SIDES:
                                errors.append(f"{bid}.arch_v4.tiers[{ti}].boxes[{sbi}].exposed_sides: invalid side {sk!r}")
                    drums = tier.get("corner_drums")
                    if drums is not None:
                        if float(drums.get("radius_m", 0.0)) <= 0.2:
                            errors.append(f"{bid}.arch_v4.tiers[{ti}].corner_drums: radius_m must be > 0.2")
                        for ck in drums.get("corners", []):
                            if ck not in ("NE", "NW", "SE", "SW"):
                                errors.append(f"{bid}.arch_v4.tiers[{ti}].corner_drums: invalid corner {ck!r}")
                for gsk, gcfg in arch.get("ground_floor", {}).items():
                    if gsk not in VALID_SIDES:
                        errors.append(f"{bid}.arch_v4.ground_floor: invalid side {gsk!r}")
                        continue
                    g_h = float(gcfg.get("height_m", 4.8))
                    if not (2.4 <= g_h <= 7.5):
                        errors.append(f"{bid}.arch_v4.ground_floor.{gsk}: height_m={g_h} outside [2.4, 7.5]")
                    c_thick = float(gcfg.get("canopy_thick_m", 0.34))
                    if c_thick > 0.55:
                        errors.append(f"{bid}.arch_v4.ground_floor.{gsk}: canopy_thick_m={c_thick} > 0.55m (avoid chunky 2F cuboids!)")
                    skind = gcfg.get("shop_kind", "bank_lobby")
                    if skind not in VALID_SHOP_KINDS:
                        errors.append(f"{bid}.arch_v4.ground_floor.{gsk}: invalid shop_kind {skind!r}")
                    g_mat = gcfg.get("material", "granite_ashlar")
                    if g_mat not in valid_mats:
                        errors.append(f"{bid}.arch_v4.ground_floor.{gsk}: invalid material {g_mat!r}")

        # 5c. Explicit billboard (`ad_panels`) guardrails
        for ai, ap in enumerate(spec.get("ad_panels", [])):
            az0 = float(ap.get("z0", 0.0))
            az1 = float(ap.get("z1", 0.0))
            if az1 <= az0 + 1.0:
                errors.append(f"{bid}.ad_panels[{ai}]: z1 ({az1}) must be > z0 ({az0}) + 1.0m")
            u0f = float(ap.get("u0_frac", 0.04))
            u1f = float(ap.get("u1_frac", 0.96))
            if not (0.0 <= u0f < u1f <= 1.0):
                errors.append(f"{bid}.ad_panels[{ai}]: invalid u_frac range [{u0f}, {u1f}]")

        # 6. Trademark safety scan
        _scan_trademarks(spec, bid, forbidden, errors)

    # 7. Atlas cap check (post-build if atlas exists, plus pre-build sanity)
    atlas_p = ROOT / "assets/city/facades" / f"{block_name}_atlas.json"
    if atlas_p.exists():
        layout = json.loads(atlas_p.read_text())
        aw, ah = int(layout.get("width", 0)), int(layout.get("height", 0))
        if aw > MAX_ATLAS_DIM or ah > MAX_ATLAS_DIM:
            errors.append(f"{block_name}_atlas.json: atlas {aw}x{ah} exceeds hard cap {MAX_ATLAS_DIM}x{MAX_ATLAS_DIM}")
        if layout.get("workflow_version") != 3:
            warnings.append(f"{block_name}_atlas.json: existing atlas is not workflow_version=3 (will be rebuilt by v3 build)")

    if est_total_area_px > MAX_ATLAS_DIM * MAX_ATLAS_DIM:
        warnings.append(f"{block_name}: estimated 10 px/m area ({est_total_area_px/1e6:.1f}M px) will auto-step ppm to fit <= 4096x4096")

    return len(errors) == 0, errors, warnings


def main():
    ap = argparse.ArgumentParser(description="Validate v3 facade specs for a city block")
    ap.add_argument("block", help="Block name (e.g. block_5_2)")
    args = ap.parse_args()

    ok, errors, warnings = validate_block(args.block)
    for w in warnings:
        print(f"WARN: {w}")
    for e in errors:
        print(f"ERROR: {e}")

    if ok:
        print(f"PASS: {args.block} passed all v3 facade guardrails (0 errors, {len(warnings)} warnings)")
        sys.exit(0)
    else:
        print(f"FAIL: {args.block} failed validation with {len(errors)} error(s)")
        sys.exit(1)


if __name__ == "__main__":
    main()
