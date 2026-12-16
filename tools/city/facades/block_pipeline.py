#!/usr/bin/env python3
"""Tier-2 Canonical 5-Gate Per-Block Facade Pipeline CLI (v3).

Enforces the strict 5-gate workflow (v4 clean parametric 3D architecture + tiered parallel execution):
  Gate 1: refs <block>       - Extract LandsD 4-side sheets + classify Hero/Regular/Utility
  Gate 1b: scaffold <block>  - Auto-scaffold clean arch_v4 specs + complexity escalation triage
  Gate 2: validate <block>   - Hard spec validation (0 errors required)
  Gate 3: build <block>      - Validate -> compact atlas/signboards -> Blender arch_v4 GLB -> Godot import + VoxelGI
  Gate 4: qa <block>         - Render 6 fixed Godot QA shots + 25s orbit MP4 + side-by-side HTML report
  Gate 5: approve <block>    - Mark block approved in progress.json (only after human sign-off)
  Batch:  integrate <blocks> - Serialize Godot import, assemble_city, and VoxelGI bake after parallel block merges

Usage:
  .venv-city/bin/python tools/city/facades/block_pipeline.py refs block_5_2
  .venv-city/bin/python tools/city/facades/block_pipeline.py validate block_5_2
  .venv-city/bin/python tools/city/facades/block_pipeline.py build block_5_2
  .venv-city/bin/python tools/city/facades/block_pipeline.py qa block_5_2
  .venv-city/bin/python tools/city/facades/block_pipeline.py approve block_5_2 --area "Central (Connaught Rd / Pottinger St)"
"""
import argparse
import html
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PY = str(ROOT / ".venv-city/bin/python")
BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
GODOT = "/Applications/Godot.app/Contents/MacOS/Godot"
PROGRESS_PATH = ROOT / "tools/source/city/facades/progress.json"


def _run(cmd: list[str], label: str):
    print(f"\n==> [{label}] {' '.join(cmd)}", flush=True)
    res = subprocess.run(cmd, cwd=ROOT)
    if res.returncode != 0:
        print(f"ERROR: [{label}] failed with exit code {res.returncode}", file=sys.stderr)
        sys.exit(res.returncode)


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
        c = geom.get("coordinates", [])
        return ring_area(c[0]) if c else 0.0
    if gtype == "MultiPolygon":
        return sum(ring_area(p[0]) for p in geom.get("coordinates", []) if p)
    return 0.0


def gate_refs(block: str, force: bool = False):
    manifest_p = ROOT / "tools/source/city/blocks" / f"{block}.json"
    if not manifest_p.exists():
        print(f"ERROR: Block manifest missing: {manifest_p}", file=sys.stderr)
        sys.exit(1)

    ref_dir = ROOT / "captures/facade_review" / block
    manifest = json.loads(manifest_p.read_text())
    existing_sheets = list(ref_dir.glob("ref_sheet_*.png")) if ref_dir.exists() else []
    if force or len(existing_sheets) < len(manifest["buildings"]):
        _run([PY, "tools/city/facades/extract_block_refs.py", block], "Gate 1: extract LandsD refs")
        _run([
            BLENDER, "--background", "--python-exit-code", "1",
            "--python", "tools/city/facades/render_ref_sheets.py", "--", block,
        ], "Gate 1: render 4-side elevation sheets")
        _run([PY, "tools/city/facades/compose_ref_sheets.py", block], "Gate 1: compose ref sheets")
    else:
        print(f"[Gate 1] Reusing {len(existing_sheets)} cached LandsD ref sheets in {ref_dir.relative_to(ROOT)}")

    print(f"\n=== Gate 1 Classification Summary: {block} ({len(manifest['buildings'])} buildings) ===")
    print(f"{'Building ID':22s} {'Height':>7s} {'Area':>7s} {'Suggested Role':16s} {'Ref Sheet'}")
    for row in manifest["buildings"]:
        bid = row["id"]
        h = float(row["height"])
        area = max(
            _polygon_area(row.get("ground_geometry", {})),
            _polygon_area(row.get("footprint_geometry", {})),
        )
        if h < 6.0 or area < 45.0:
            role = "utility"
        elif h >= 85.0:
            role = "hero (P0)"
        else:
            role = "regular (P1/P2)"
        sheet = ref_dir / f"ref_sheet_{bid}.png"
        sheet_s = str(sheet.relative_to(ROOT)) if sheet.exists() else "MISSING"
        print(f"{bid:22s} {h:6.1f}m {area:6.0f}m2 {role:16s} {sheet_s}")


def gate_scaffold(block: str, street: str, angle: float | None = None, overwrite: bool = False, triage_only: bool = False):
    cmd = [PY, "tools/city/facades/scaffold_block_v4.py", block, "--street", street]
    if angle is not None:
        cmd.extend(["--angle", str(angle)])
    if overwrite:
        cmd.append("--overwrite")
    if triage_only:
        cmd.append("--triage-only")
    _run(cmd, f"Gate 1b: scaffold/triage arch_v4 ({block})")


def gate_integrate(blocks: list[str], skip_gi: bool = False):
    for b in blocks:
        gate_validate(b)
    _run([GODOT, "--headless", "--import", "--path", "."], "Integrate: Godot resource import")
    _run([GODOT, "--path", ".", "--script", "tools/city/assemble_city.gd"], "Integrate: assemble city scene")
    if not skip_gi:
        for b in blocks:
            _run([GODOT, "--path", ".", "--script", "tools/city/facades/bake_block_gi.gd", "--", b], f"Integrate: bake VoxelGI ({b})")
    print(f"[Integrate] Completed shared city integration for {', '.join(blocks)}.")
    print("[Integrate] Reminder: restore untouched collision scenes with `git checkout -- assets/city/collision/` if hulls did not change, then run `./tests/run_checks.sh`.")


def gate_validate(block: str):
    _run([PY, "tools/city/facades/validate_facade_spec.py", block], "Gate 2: validate v3 specs")


def gate_build(block: str, ppm: float = 10.0, skip_gi: bool = False):
    # Hard gate: never build if validation fails
    gate_validate(block)
    _run([PY, "tools/city/facades/build_facade_atlas_v3.py", block, "--ppm", str(ppm)], "Gate 3: build compact v3 atlas")
    _run([PY, "tools/city/facades/build_v3_signboards.py", block], "Gate 3: build crisp high-res signboards")
    _run([
        BLENDER, "--background", "--python-exit-code", "1",
        "--python", "tools/city/build_blocks.py", "--", "--block", block, "--force",
    ], "Gate 3: Blender UV + 3D relief + GLB export")
    _run([GODOT, "--headless", "--import", "--path", "."], "Gate 3: Godot resource import")
    _run([GODOT, "--path", ".", "--script", "tools/city/assemble_city.gd"], "Gate 3: assemble city scene")
    if not skip_gi:
        _run([GODOT, "--path", ".", "--script", "tools/city/facades/bake_block_gi.gd", "--", block], "Gate 3: bake Day/Night VoxelGI")
    # Re-validate post-build to confirm atlas cap
    gate_validate(block)


def gate_qa(block: str, out_sub: str = "qa_v3", baseline_sub: str | None = None, skip_orbit: bool = False):
    _run([
        GODOT, "--path", ".", "--script", "tools/city/facades/qa_block_shots.gd",
        "--", block, "--out", out_sub,
    ], f"Gate 4: render 6 fixed Godot QA shots ({out_sub})")

    if not skip_orbit:
        _run([
            GODOT, "--path", ".", "--script", "tools/city/facades/record_block_orbit.gd",
            "--", block,
        ], f"Gate 4: record 25s 360-deg Godot orbit frames ({block})")
        _run(["bash", "tools/city/facades/encode_orbits.sh", block], f"Gate 4: encode orbit MP4 ({block})")

    # Build a clean HTML QA report comparing the 6 shots + optional baseline + ref sheets
    review_dir = ROOT / "captures/facade_review" / block
    qa_dir = review_dir / out_sub
    shots = [
        ("day_street_1.png", "Day Street 1 (14:30)"),
        ("day_street_2.png", "Day Street 2 (14:30)"),
        ("night_street_1.png", "Night Street 1 (21:30)"),
        ("night_street_2.png", "Night Street 2 (21:30)"),
        ("closeup_material.png", "Close-Up Window & Material"),
        ("oblique_overview.png", "Oblique Overview"),
    ]

    cards = []
    for fname, title in shots:
        v3_rel = f"{out_sub}/{fname}"
        if baseline_sub and (review_dir / baseline_sub / fname).exists():
            base_rel = f"{baseline_sub}/{fname}"
            cards.append(
                f"<div class='pair'><h3>{html.escape(title)}</h3>"
                f"<div class='grid2'>"
                f"<figure><img src='{base_rel}'><figcaption>Baseline ({html.escape(baseline_sub)})</figcaption></figure>"
                f"<figure><img src='{v3_rel}'><figcaption>v3 Output ({html.escape(out_sub)})</figcaption></figure>"
                f"</div></div>"
            )
        else:
            cards.append(
                f"<div class='card'><h3>{html.escape(title)}</h3>"
                f"<img src='{v3_rel}'></div>"
            )

    street_ref_dir = review_dir / "street_refs"
    street_imgs = sorted(
        p for p in (street_ref_dir.glob("*") if street_ref_dir.exists() else [])
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    )
    street_ref_html = "".join(
        f"<figure><img src='street_refs/{html.escape(p.name)}'><figcaption>{html.escape(p.stem)}</figcaption></figure>"
        for p in street_imgs
    )

    ref_imgs = sorted(review_dir.glob("ref_sheet_*.png"))
    ref_html = "".join(
        f"<figure><img src='{p.name}'><figcaption>{html.escape(p.stem)}</figcaption></figure>"
        for p in ref_imgs
    )

    orbit_mp4 = ROOT / "captures/render_experiment" / block / f"{block}_orbit_review.mp4"
    orbit_html = (
        f"<h2>360° Godot Orbit Review Video (25s Day / Night / Diorama)</h2>"
        f"<video controls loop muted playsinline style='width:100%;max-width:960px;border-radius:8px;background:#000'>"
        f"<source src='../../render_experiment/{html.escape(block)}/{html.escape(block)}_orbit_review.mp4' type='video/mp4'>"
        f"</video>"
        if orbit_mp4.exists() else ""
    )

    report_html = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>v4 QA Report — {html.escape(block)}</title>
<style>
body {{ font-family: -apple-system, sans-serif; background: #14161a; color: #eceef2; margin: 24px; }}
h1, h2, h3 {{ margin: 12px 0 8px; }}
.grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
.refs {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 12px; }}
figure {{ margin: 0; background: #1e222a; padding: 8px; border-radius: 8px; }}
img {{ width: 100%; border-radius: 6px; display: block; }}
figcaption {{ font-size: 12px; color: #a7b0be; margin-top: 6px; }}
.pair, .card {{ margin-bottom: 22px; }}
</style></head><body>
<h1>Facade Workflow v4 QA — {html.escape(block)}</h1>
<p>Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} · 6 Fixed Godot Forward+ Shots + 25s Orbit Video + Real HK Street References</p>
{orbit_html}
<h2>Real Hong Kong Street Reference Photographs</h2>
<div class="refs">{street_ref_html or '<p>No street photos in street_refs/ yet.</p>'}</div>
<h2>Godot 4.6 Forward+ QA Captures</h2>
{''.join(cards)}
<h2>LandsD 4-Side Reference Sheets</h2>
<div class="refs">{ref_html}</div>
</body></html>
"""
    report_p = review_dir / "qa_v3_report.html"
    report_p.write_text(report_html)
    print(f"[Gate 4] QA report written to {report_p.relative_to(ROOT)}")


def gate_approve(block: str, area: str, notes: str):
    # Must pass validation before approval can be recorded
    gate_validate(block)
    manifest = json.loads((ROOT / "tools/source/city/blocks" / f"{block}.json").read_text())
    atlas = json.loads((ROOT / "assets/city/facades" / f"{block}_atlas.json").read_text())
    uses_v4 = any(
        json.loads((ROOT / "tools/source/city/facades" / f"{r['id']}.json").read_text()).get("arch_v4")
        for r in manifest["buildings"]
    )
    prog = json.loads(PROGRESS_PATH.read_text()) if PROGRESS_PATH.exists() else {}
    prog[block] = {
        "area": area,
        "status": "approved",
        "workflow_version": 4 if uses_v4 else 3,
        "building_count": len(manifest["buildings"]),
        "atlas_size": f"{atlas['width']}x{atlas['height']}",
        "atlas_ppm": atlas["ppm"],
        "qa_report": f"captures/facade_review/{block}/qa_v3_report.html",
        "approved_at": datetime.now().strftime("%Y-%m-%d"),
        "notes": notes,
    }
    PROGRESS_PATH.write_text(json.dumps(prog, indent=2) + "\n")
    print(f"[Gate 5] Marked {block} as APPROVED in {PROGRESS_PATH.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description="Tier-2 5-Gate Facade Workflow v3 CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_refs = sub.add_parser("refs", help="Gate 1: Extract LandsD refs & classify buildings")
    p_refs.add_argument("block")
    p_refs.add_argument("--force", action="store_true")

    p_scaf = sub.add_parser("scaffold", help="Gate 1b: Auto-scaffold clean arch_v4 specs & triage complexity")
    p_scaf.add_argument("block")
    p_scaf.add_argument("--street", default="Central / Sheung Wan")
    p_scaf.add_argument("--angle", type=float, default=None)
    p_scaf.add_argument("--overwrite", action="store_true")
    p_scaf.add_argument("--triage-only", action="store_true")

    p_int = sub.add_parser("integrate", help="Batch: Import, assemble city scene, and bake VoxelGI after parallel block merges")
    p_int.add_argument("blocks", nargs="+")
    p_int.add_argument("--skip-gi", action="store_true")

    p_val = sub.add_parser("validate", help="Gate 2: Validate all building specs")
    p_val.add_argument("block")

    p_bld = sub.add_parser("build", help="Gate 3: Validate -> v3 atlas -> Blender GLB -> Godot import & GI")
    p_bld.add_argument("block")
    p_bld.add_argument("--ppm", type=float, default=10.0)
    p_bld.add_argument("--skip-gi", action="store_true")

    p_qa = sub.add_parser("qa", help="Gate 4: Render 6 fixed Godot QA shots, 25s orbit MP4 & HTML comparison")
    p_qa.add_argument("block")
    p_qa.add_argument("--out", default="qa_v3")
    p_qa.add_argument("--baseline", default=None, help="Optional baseline capture subdir (e.g. qa_pv_eight_blocks)")
    p_qa.add_argument("--skip-orbit", action="store_true", help="Skip 25s orbit MP4 recording")

    p_app = sub.add_parser("approve", help="Gate 5: Record human visual sign-off in progress.json")
    p_app.add_argument("block")
    p_app.add_argument("--area", required=True)
    p_app.add_argument("--notes", default="Approved via v3 5-gate pipeline")

    args = ap.parse_args()
    if args.cmd == "refs":
        gate_refs(args.block, force=args.force)
    elif args.cmd == "scaffold":
        gate_scaffold(args.block, street=args.street, angle=args.angle, overwrite=args.overwrite, triage_only=args.triage_only)
    elif args.cmd == "integrate":
        gate_integrate(args.blocks, skip_gi=args.skip_gi)
    elif args.cmd == "validate":
        gate_validate(args.block)
    elif args.cmd == "build":
        gate_build(args.block, ppm=args.ppm, skip_gi=args.skip_gi)
    elif args.cmd == "qa":
        gate_qa(args.block, out_sub=args.out, baseline_sub=args.baseline, skip_orbit=args.skip_orbit)
    elif args.cmd == "approve":
        gate_approve(args.block, area=args.area, notes=args.notes)


if __name__ == "__main__":
    main()
