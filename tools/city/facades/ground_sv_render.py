#!/usr/bin/env python3
"""Render game poses for captures/ground_checks/streetview/<block>/shots.json twice:
with buildings (renders in with_buildings/) and with the block + 24 neighbours hidden (no_buildings/).
usage: ground_sv_render.py block_i_j [more blocks]"""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
GODOT = "/Applications/Godot.app/Contents/MacOS/Godot"
for bn in sys.argv[1:]:
    i, j = (int(v) for v in bn.split("_")[1:])
    (ROOT / "captures/facade_review" / bn).mkdir(parents=True, exist_ok=True)  # script writes via this path, ../.. must resolve
    man = f"captures/ground_checks/streetview/{bn}/shots.json"
    for mode, extra in (("with_buildings", []), ("no_buildings", ["--hide-target-block"] + [a for di in range(-2, 3) for dj in range(-2, 3) if (di or dj) for a in ("--hide-block", f"block_{i+di}_{j+dj}")])):
        out = f"../../ground_checks/streetview/{bn}/{mode}"
        cmd = [GODOT, "--path", str(ROOT), "--script", "tools/city/facades/capture_matched_streetview.gd", "--", bn, "--manifest", man,
               "--out", out, "--survey-streets", "--no-mute", "--ground-radius", "2"] + extra
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        ok = r.stdout.count("MATCHED_SV_SAVED")
        print(bn, mode, "saved", ok, "rc", r.returncode, flush=True)
        if r.returncode or not ok: print(r.stdout[-800:], r.stderr[-800:])
