#!/usr/bin/env python3
"""Pictures for reviewing one block's shells: camera spots, day / night / aerial renders, comparison sheets.

usage (from the repository root, .venv-city/bin/python tools/city/block_review.py ...):
  shots  <block> [--max N]   pick street cameras facing the block's sockets, fetch one Street View check photo
                             for each (needs GOOGLE_MAPS_API_KEY; kept photos are reused), write the shot lists
  render <block> [modes]     modes: day night aerial (default all three, side by side in three Godot processes)
  sheets <block>             captures/block_review/<block>/{day,night}_N.jpg (photo | game) and aerial.jpg

Street View photos are for looking at, temporarily: they stay in the ignored streetview_db folder. Never commit
them, measure them, trace them or sample colours from them (docs/CITY_BLOCK_GUIDELINE.md, section 3).
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/city"), str(ROOT / "tools/city/facades")]
from ground_facts import GroundFacts  # noqa: E402

GODOT = "/Applications/Godot.app/Contents/MacOS/Godot"
LAT0, LON0, MX, MZ = 22.2858, 114.1515, 103004.81, 111320.0
OUT = ROOT / "captures/block_review"
SV = ROOT / "tools/source/city/streetview_db/ground_review"


def latlon(x, z):
    return LAT0 - z / MZ, LON0 + x / MX


def heading(v):
    return math.degrees(math.atan2(v[0], -v[1])) % 360


def shots(block, most):
    import ground_sv_build as fetcher
    import ground_sv_probe as probe
    gf = GroundFacts()
    socks = json.loads((ROOT / f"assets/city/frontage/{block}_sockets.json").read_text())["sockets"]
    top = max(b["top"] for b in json.loads((ROOT / f"assets/city/frontage/{block}_shells.json").read_text())["buildings"])
    out, used = [], []
    for s in sorted(socks, key=lambda s: -s["width"]):
        if len(out) >= most:
            break
        o, a, n = (np.array(s[k])[[0, 2]] for k in ("origin", "axis", "normal"))
        mid = o + a * s["width"] / 2
        # Stand on the road in front, 6 to 14 m out, preferring the middle of that range.
        spots = [mid + n * r for r in (9, 8, 10, 7, 11, 6, 12, 14)]
        spot = next((p for p in spots if gf.cls(*p)[0] == 1), None)
        if spot is None:
            continue
        m = probe.meta(*latlon(*spot), radius=15)
        if m.get("status") != "OK":
            continue
        la, lo = m["location"]["lat"], m["location"]["lng"]
        p = np.array(probe.xz(la, lo))
        v = mid - p
        dist = np.linalg.norm(v)
        if dist < 3 or v @ n > 0:            # the photo was taken behind this wall, or on top of it
            continue
        h = heading(v)
        if any(np.linalg.norm(p - q) < 8 and abs((h - k + 180) % 360 - 180) < 40 for q, k in used):
            continue                         # this view is covered already
        used.append((p, h))
        name = f"{s['socket_id'][1:11]}_{s['socket_id'].split(':')[1]}"
        views = [(name, h, 18)] + ([(name + "_along", heading(a if len(out) % 2 else -a), 6)] if len(out) in (0, 3, 6) else [])
        for i, hd, pitch in views:
            img = SV / block / f"{i}.jpg"
            if not img.exists():
                fetcher.fetch(la, lo, hd, pitch, 90, img)
            out.append({"id": i, "label": i, "capture_date": m.get("date", ""), "lat": la, "lon": lo, "heading": round(hd, 1),
                        "pitch": pitch, "fov": 90, "eye_height_m": 2.5, "ground_y": round(float(gf.height(*p)[0]), 2),
                        "ref_image": str(img.relative_to(ROOT)), "kind": "shell review", "hour": 14.5})
    _, i, j = block.split("_")
    cx, cz, gy = int(i) * 100 + 50, int(j) * 100 + 50, float(gf.height(int(i) * 100 + 50, int(j) * 100 + 50)[0])
    r, up = max(120, top * 0.9), max(60, top * 0.9)
    aerial = []
    for k, (dx, dz) in {"ne": (1, -1), "se": (1, 1), "sw": (-1, 1), "nw": (-1, -1)}.items():
        la, lo = latlon(cx + dx * r * 0.7, cz + dz * r * 0.7)
        aerial.append({"id": f"aerial_{k}", "label": f"aerial_{k}", "lat": la, "lon": lo, "heading": round(heading((-dx, -dz)), 1),
                       "pitch": round(-math.degrees(math.atan2(up - top * 0.4, r)), 1), "fov": 60, "eye_height_m": 2.5,
                       "extra_height_m": round(up, 1), "ground_y": round(gy, 2), "ref_image": "", "kind": "aerial", "hour": 14.5})
    d = OUT / block
    d.mkdir(parents=True, exist_ok=True)
    for mode, rows in {"day": out, "night": [s | {"hour": 20.5} for s in out], "aerial": aerial}.items():
        (d / f"shots_{mode}.json").write_text(json.dumps({"block": block, "origin_latlon": [LAT0, LON0], "shots": rows}, indent=1))
    print(f"{block}: {len(out)} street shots, {len(aerial)} aerial -> {d.relative_to(ROOT)}")


def render(block, modes):
    (ROOT / "captures/facade_review" / block).mkdir(parents=True, exist_ok=True)   # the capture script writes relative to this
    jobs = []
    for mode in modes:
        man = f"captures/block_review/{block}/shots_{mode}.json"
        cmd = [GODOT, "--path", str(ROOT), "--script", "tools/city/facades/capture_matched_streetview.gd", "--", block, "--manifest", man,
               "--out", f"../../block_review/{block}/{mode}", "--survey-streets", "--no-mute", "--ground-radius", "2"]
        log = open(OUT / block / f"render_{mode}.log", "w+")
        jobs.append((mode, len(json.loads((ROOT / man).read_text())["shots"]), log, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)))
    bad = 0
    for mode, want, log, p in jobs:
        p.wait(timeout=600)
        log.seek(0)
        text = log.read()
        got = text.count("MATCHED_SV_SAVED")
        err = [ln for ln in text.splitlines() if "SCRIPT ERROR" in ln or "SHADER ERROR" in ln]
        bad += got != want or p.returncode != 0 or bool(err)
        print(f"{block} {mode}: {got} of {want} shots, exit {p.returncode}", *err[:3], sep="\n  " if err else " ")
    return bad


def sheets(block):
    d = OUT / block
    for mode in ("day", "night"):
        rows = json.loads((d / f"shots_{mode}.json").read_text())["shots"]
        for k in range(0, len(rows), 4):
            im = Image.new("RGB", (1100, 400 * len(rows[k:k + 4])))
            for y, s in enumerate(rows[k:k + 4]):
                im.paste(Image.open(ROOT / s["ref_image"]).convert("RGB").resize((396, 396)), (0, y * 400))
                im.paste(Image.open(d / mode / f"{s['id']}_game.png").convert("RGB").resize((704, 396)), (398, y * 400))
                ImageDraw.Draw(im).text((404, y * 400 + 6), s["id"], fill=(255, 255, 0))
            im.save(d / f"{mode}_{k // 4 + 1}.jpg", quality=88)
            print((d / f"{mode}_{k // 4 + 1}.jpg").relative_to(ROOT))
    im = Image.new("RGB", (1600, 900))
    for k, s in enumerate(json.loads((d / "shots_aerial.json").read_text())["shots"]):
        im.paste(Image.open(d / "aerial" / f"{s['id']}_game.png").convert("RGB").resize((800, 450)), (k % 2 * 800, k // 2 * 450))
    im.save(d / "aerial.jpg", quality=88)
    print((d / "aerial.jpg").relative_to(ROOT))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("shots", "render", "sheets"))
    ap.add_argument("block")
    ap.add_argument("modes", nargs="*", default=[])
    ap.add_argument("--max", type=int, default=10, help="most street shots (each new one is a paid Street View request)")
    a = ap.parse_args()
    if a.step == "shots":
        shots(a.block, a.max)
    elif a.step == "render":
        sys.exit(1 if render(a.block, a.modes or ["day", "night", "aerial"]) else 0)
    else:
        sheets(a.block)
