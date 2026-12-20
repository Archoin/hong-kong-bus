#!/usr/bin/env python3
"""Fully automatic Google Street View reference fetcher for any Hong Kong city block.

Uses GOOGLE_MAPS_API_KEY from the environment (never logs or commits the key).
1. Reads tools/source/city/blocks/<block>.json and assets/map_data/district.json.
2. Finds actual named vehicle carriageway edges bordering the block (not back alleys/stairs),
   computes exact compass headings pointing inward toward the block center.
3. Queries the free Street View Metadata API (source=outdoor) to snap onto official Google
   Street View car panoramas and deduplicate by pano_id.
4. Fetches clean Street View Static API images (no UI overlays!) matched to Godot's 16:9
   vertical FOV (default 65° vertical -> ~98° horizontal FOV in Street View Static API).
5. Writes captures/facade_review/<block>/streetview_shots.json ready for:
     /Applications/Godot.app/Contents/MacOS/Godot --path . \
       --script tools/city/facades/capture_matched_streetview.gd -- <block>

Usage:
  python3 tools/city/facades/fetch_block_streetview.py block_-1_1
  python3 tools/city/facades/fetch_block_streetview.py block_-1_1 --max-shots 4 --dry-run
  python3 tools/city/facades/fetch_block_streetview.py block_-1_1 --refresh-manifest
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CACHE_DB = ROOT / "tools/source/city/streetview_db/cache.sqlite"
META_URL = "https://maps.googleapis.com/maps/api/streetview/metadata"


def _lookup_cached_image(pano_id: str, heading: float, pitch: float, hfov: int, size: str) -> Path | None:
    if not CACHE_DB.exists() or not pano_id:
        return None
    try:
        con = sqlite3.connect(CACHE_DB)
        row = con.execute(
            "SELECT image_path FROM images WHERE pano_id=? AND ABS(heading-?)<1.0 AND ABS(pitch-?)<1.0 AND hfov=? AND size=?",
            (pano_id, heading, pitch, hfov, size),
        ).fetchone()
        con.close()
        if row and (ROOT / row[0]).exists():
            return ROOT / row[0]
    except Exception:
        pass
    return None
IMG_URL = "https://maps.googleapis.com/maps/api/streetview"
GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"


def _vertical_to_horiz_fov(vfov_deg: float, aspect: float = 16.0 / 9.0) -> int:
    hfov = math.degrees(2.0 * math.atan(math.tan(math.radians(vfov_deg * 0.5)) * aspect))
    return max(10, min(120, int(round(hfov))))


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:28] or "street"


def _http_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _http_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=25) as r:
        return r.read()


def _reverse_geocode_label(lat: float, lon: float, api_key: str) -> str:
    try:
        q = urllib.parse.urlencode({"latlng": f"{lat:.6f},{lon:.6f}", "key": api_key, "result_type": "street_address"})
        d = _http_json(f"{GEOCODE_URL}?{q}")
        if d.get("status") == "OK" and d.get("results"):
            addr = d["results"][0].get("formatted_address", "")
            return addr.split(",")[0].strip() or addr
    except Exception:
        pass
    return ""


def _pick_carriageway_candidates(block_name: str, max_shots: int, max_dist_m: float = 85.0) -> tuple[list[float], dict]:
    blk = json.loads((ROOT / "tools/source/city/blocks" / f"{block_name}.json").read_text(encoding="utf-8"))
    cx, _cy, cz = [float(v) for v in blk["center"]]
    dist_data = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    proj = dist_data["projection"]
    lon0, lat0 = float(proj["origin"][0]), float(proj["origin"][1])
    mx, mz = float(proj["x_m_per_deg"]), float(proj["z_m_per_deg"])

    def xz_to_ll(x: float, z: float) -> tuple[float, float]:
        return lat0 - z / mz, lon0 + x / mx

    by_road: dict[str, list[dict]] = {}
    for e in dist_data.get("edges", []):
        name = (e.get("name") or "").strip()
        if not name:
            continue
        w = float(e.get("width", 0.0))
        if w < 7.0:  # filter out narrow pedestrian alleys/steps
            continue
        a, b = e["a"], e["b"]
        px, pz = (float(a[0]) + float(b[0])) * 0.5, (float(a[2]) + float(b[2])) * 0.5
        d = math.hypot(px - cx, pz - cz)
        if d > max_dist_m or d < 12.0:
            continue
        lat, lon = xz_to_ll(px, pz)
        # Compass heading pointing inward toward block center (+X=East, -Z=North)
        heading = (math.degrees(math.atan2(cx - px, -(cz - pz))) + 360.0) % 360.0
        by_road.setdefault(name, []).append({
            "road": name,
            "width": w,
            "dist": d,
            "x": px,
            "z": pz,
            "lat": lat,
            "lon": lon,
            "heading": round(heading, 1),
        })

    # Choose up to 2 well-separated points per major bordering road, ordered by closeness/width
    picks: list[dict] = []
    for name, items in sorted(by_road.items(), key=lambda kv: min(i["dist"] for i in kv[1])):
        items.sort(key=lambda i: i["dist"])
        chosen_for_road: list[dict] = []
        for it in items:
            if all(math.hypot(it["x"] - c["x"], it["z"] - c["z"]) >= 32.0 for c in chosen_for_road):
                chosen_for_road.append(it)
            if len(chosen_for_road) >= 2:
                break
        picks.extend(chosen_for_road)

    picks.sort(key=lambda i: i["dist"])
    return [lat0, lon0], {"candidates": picks[: max_shots * 2], "max_shots": max_shots}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    ap.add_argument("--max-shots", type=int, default=4, help="Maximum Street View panoramas to fetch (default: 4)")
    ap.add_argument("--vfov", type=float, default=65.0, help="Target Godot vertical FOV in degrees (default: 65)")
    ap.add_argument("--size", default="640x360", help="Street View Static image size (max free-tier 640x640, default: 640x360)")
    ap.add_argument("--radius", type=int, default=20, help="Metadata snap radius in meters (default: 20)")
    ap.add_argument("--refresh-manifest", action="store_true", help="Re-fetch clean Static API images for existing streetview_shots.json")
    ap.add_argument("--dry-run", action="store_true", help="Only query free Metadata API; do not download images")
    args = ap.parse_args()

    api_key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("GOOGLE_MAPS_API_KEY is not set in the environment.")

    out_dir = ROOT / "captures/facade_review" / args.block
    refs_dir = out_dir / "street_refs"
    refs_dir.mkdir(parents=True, exist_ok=True)
    manifest_p = out_dir / "streetview_shots.json"
    hfov = _vertical_to_horiz_fov(args.vfov)

    if args.refresh_manifest and manifest_p.exists():
        manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
        origin_latlon = manifest.get("origin_latlon", [22.2858, 114.1515])
        shots = manifest["shots"]
        updated = []
        for s in shots:
            lat, lon = float(s["lat"]), float(s["lon"])
            mq = urllib.parse.urlencode({"location": f"{lat},{lon}", "source": "outdoor", "radius": args.radius, "key": api_key})
            meta = _http_json(f"{META_URL}?{mq}")
            if meta.get("status") != "OK":
                print(f"SKIP {s['id']}: metadata status={meta.get('status')}")
                updated.append(s)
                continue
            slat = float(meta["location"]["lat"])
            slon = float(meta["location"]["lng"])
            cdate = meta.get("date", s.get("capture_date", ""))
            pano_id = meta.get("pano_id", "")
            heading = float(s.get("heading", 0.0))
            pitch = float(s.get("pitch", 0.0))
            img_name = f"gsv_api_{s['id']}.jpg"
            img_p = refs_dir / img_name
            if not args.dry_run:
                cached = _lookup_cached_image(pano_id, heading, pitch, hfov, args.size)
                if cached is not None:
                    shutil.copy2(cached, img_p)
                    print(f"CACHE_HIT {s['id']} -> {img_p.relative_to(ROOT)} (from {cached.relative_to(ROOT)})")
                else:
                    iq = urllib.parse.urlencode({
                        "size": args.size,
                        "pano": pano_id,
                        "heading": heading,
                        "pitch": pitch,
                        "fov": hfov,
                        "source": "outdoor",
                        "key": api_key,
                    })
                    img_bytes = _http_bytes(f"{IMG_URL}?{iq}")
                    img_p.write_bytes(img_bytes)
                    print(f"FETCHED {s['id']} -> {img_p.relative_to(ROOT)} ({len(img_bytes)//1024} KB, date={cdate}, pano={pano_id})")
                ns = dict(s)
                ns["lat"] = round(slat, 7)
                ns["lon"] = round(slon, 7)
                ns["capture_date"] = cdate
                ns["pano_id"] = pano_id
                ns["fov"] = float(args.vfov)
                ns["ref_image"] = str(img_p.relative_to(ROOT))
                updated.append(ns)
            else:
                print(f"DRY_RUN {s['id']}: ({slat:.6f}, {slon:.6f}) date={cdate} pano={pano_id}")
                updated.append(s)
        if not args.dry_run:
            manifest_p.write_text(json.dumps({"block": args.block, "origin_latlon": origin_latlon, "shots": updated}, indent=2), encoding="utf-8")
            print(f"UPDATED_MANIFEST {manifest_p.relative_to(ROOT)} ({len(updated)} shots)")
        return 0

    origin_latlon, info = _pick_carriageway_candidates(args.block, args.max_shots)
    seen_panos: set[str] = set()
    shots_out: list[dict] = []
    for cand in info["candidates"]:
        if len(shots_out) >= args.max_shots:
            break
        mq = urllib.parse.urlencode({
            "location": f"{cand['lat']:.6f},{cand['lon']:.6f}",
            "source": "outdoor",
            "radius": args.radius,
            "key": api_key,
        })
        meta = _http_json(f"{META_URL}?{mq}")
        if meta.get("status") != "OK":
            continue
        pano_id = meta.get("pano_id", "")
        if not pano_id or pano_id in seen_panos:
            continue
        seen_panos.add(pano_id)
        slat = float(meta["location"]["lat"])
        slon = float(meta["location"]["lng"])
        cdate = meta.get("date", "")
        addr = _reverse_geocode_label(slat, slon, api_key)
        sid = f"{_slug(cand['road'])}_{len(shots_out)+1}"
        label = addr or f"{cand['road']} (carriageway #{len(shots_out)+1})"
        img_p = refs_dir / f"gsv_api_{sid}.jpg"
        if not args.dry_run:
            iq = urllib.parse.urlencode({
                "size": args.size,
                "pano": pano_id,
                "heading": cand["heading"],
                "pitch": 0,
                "fov": hfov,
                "source": "outdoor",
                "key": api_key,
            })
            img_bytes = _http_bytes(f"{IMG_URL}?{iq}")
            img_p.write_bytes(img_bytes)
            print(f"FETCHED {sid}: {label} ({len(img_bytes)//1024} KB, date={cdate}, pano={pano_id})")
        else:
            print(f"DRY_RUN {sid}: {label} ({slat:.6f}, {slon:.6f}) h={cand['heading']}° date={cdate}")
        shots_out.append({
            "id": sid,
            "label": label,
            "capture_date": cdate,
            "pano_id": pano_id,
            "lat": round(slat, 7),
            "lon": round(slon, 7),
            "heading": cand["heading"],
            "pitch": 0.0,
            "fov": float(args.vfov),
            "eye_height_m": 2.5,
            "ref_image": str(img_p.relative_to(ROOT)),
            "note": f"Auto-fetched official outdoor Street View car pano on {cand['road']}.",
        })

    manifest_p.write_text(json.dumps({"block": args.block, "origin_latlon": origin_latlon, "shots": shots_out}, indent=2), encoding="utf-8")
    print(f"WROTE_MANIFEST {manifest_p.relative_to(ROOT)} ({len(shots_out)} shots)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
