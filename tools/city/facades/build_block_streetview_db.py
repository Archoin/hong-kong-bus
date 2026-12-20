#!/usr/bin/env python3
"""Build a local, quota-aware Google Street View (+ optional Places/Geocoding) DB for a city block.

Design goals:
  - Target 100-200 carriageway images per block (default: 120) around named vehicle roads
    in assets/map_data/district.json (filtering out narrow alleys/steps).
  - Shared local SQLite cache at tools/source/city/streetview_db/cache.sqlite so neighboring
    blocks NEVER re-download the same (pano_id, heading, pitch, hfov, size) image.
  - Monthly download quota tracking (default cap: 10,000 / month) inside cache.sqlite.
  - Full metadata persisted per image (coordinates, Godot XZ, heading, pitch, vfov/hfov,
    capture_date, pano_id, road_name, eye_height_m, optional address & place categories).
  - Reference-only: all real commercial marks/names remain in local cache only and MUST be
    replaced with fictionalized brands (docs/BRAND_ALTERNATIVES.md) when rebuilding.

Usage:
  # Preview pano count, cache hits, and monthly quota usage (FREE Metadata API only):
  python3 tools/city/facades/build_block_streetview_db.py block_-1_1 --dry-run

  # Download ~120 images and auto-export matched comparison manifest:
  python3 tools/city/facades/build_block_streetview_db.py block_-1_1 --target-images 120 --export-shots-json

  # Enrich with optional Geocoding + Places API (New) categories (reference only):
  python3 tools/city/facades/build_block_streetview_db.py block_-1_1 --target-images 120 --with-geocode --with-places
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DB_ROOT = ROOT / "tools/source/city/streetview_db"
CACHE_DB = DB_ROOT / "cache.sqlite"

META_URL = "https://maps.googleapis.com/maps/api/streetview/metadata"
IMG_URL = "https://maps.googleapis.com/maps/api/streetview"
GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
PLACES_NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"


def _vertical_to_horiz_fov(vfov_deg: float, aspect: float = 16.0 / 9.0) -> int:
    hfov = math.degrees(2.0 * math.atan(math.tan(math.radians(vfov_deg * 0.5)) * aspect))
    return max(10, min(120, int(round(hfov))))


def _norm_deg(d: float) -> float:
    return round((d + 360.0) % 360.0, 1)


def _month_key() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")


def _open_cache() -> sqlite3.Connection:
    DB_ROOT.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(CACHE_DB)
    con.execute("""
        CREATE TABLE IF NOT EXISTS panos (
            pano_id TEXT PRIMARY KEY,
            lat REAL NOT NULL,
            lon REAL NOT NULL,
            capture_date TEXT,
            source TEXT,
            address TEXT,
            updated_at TEXT NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS images (
            pano_id TEXT NOT NULL,
            heading REAL NOT NULL,
            pitch REAL NOT NULL,
            hfov INTEGER NOT NULL,
            size TEXT NOT NULL,
            vfov REAL NOT NULL,
            image_path TEXT NOT NULL,
            bytes INTEGER NOT NULL,
            downloaded_at TEXT NOT NULL,
            PRIMARY KEY (pano_id, heading, pitch, hfov, size)
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS quota_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month TEXT NOT NULL,
            api TEXT NOT NULL,
            detail TEXT,
            created_at TEXT NOT NULL
        )
    """)
    con.commit()
    return con


def _quota_used(con: sqlite3.Connection, month: str, api: str = "streetview_static") -> int:
    row = con.execute("SELECT COUNT(*) FROM quota_log WHERE month = ? AND api = ?", (month, api)).fetchone()
    return int(row[0]) if row else 0


def _log_quota(con: sqlite3.Connection, api: str, detail: str) -> None:
    con.execute(
        "INSERT INTO quota_log (month, api, detail, created_at) VALUES (?, ?, ?, ?)",
        (_month_key(), api, detail, dt.datetime.now(dt.timezone.utc).isoformat()),
    )


def _http_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _http_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=25) as r:
        return r.read()


def _reverse_geocode(lat: float, lon: float, api_key: str) -> str:
    try:
        q = urllib.parse.urlencode({"latlng": f"{lat:.6f},{lon:.6f}", "result_type": "street_address", "key": api_key})
        d = _http_json(f"{GEOCODE_URL}?{q}")
        if d.get("status") == "OK" and d.get("results"):
            return d["results"][0].get("formatted_address", "").split(",")[0].strip()
    except Exception:
        pass
    return ""


def _fetch_nearby_places(lat: float, lon: float, radius_m: float, api_key: str) -> list[dict]:
    """Fetch nearby shop/trade categories via Places API (New) — reference only, never ship real names."""
    body = json.dumps({
        "maxResultCount": 20,
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat, "longitude": lon},
                "radius": float(min(150.0, max(20.0, radius_m))),
            }
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        PLACES_NEARBY_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": "places.displayName,places.primaryType,places.types,places.location,places.formattedAddress",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
        out = []
        for p in data.get("places", []):
            loc = p.get("location", {})
            out.append({
                "ref_name_do_not_ship": (p.get("displayName") or {}).get("text", ""),
                "primary_type": p.get("primaryType", ""),
                "types": p.get("types", []),
                "address": p.get("formattedAddress", ""),
                "lat": loc.get("latitude"),
                "lon": loc.get("longitude"),
            })
        return out
    except urllib.error.HTTPError as e:
        print(f"WARN Places API skipped (HTTP {e.code}): enable Places API (New) if desired.")
    except Exception as e:
        print(f"WARN Places API skipped ({e})")
    return []


def _sample_carriageway_points(block_name: str, radius_m: float, spacing_m: float) -> tuple[list[float], list[dict], dict]:
    blk = json.loads((ROOT / "tools/source/city/blocks" / f"{block_name}.json").read_text(encoding="utf-8"))
    cx, _cy, cz = [float(v) for v in blk["center"]]
    dist_data = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
    proj = dist_data["projection"]
    lon0, lat0 = float(proj["origin"][0]), float(proj["origin"][1])
    mx, mz = float(proj["x_m_per_deg"]), float(proj["z_m_per_deg"])

    def xz_to_ll(x: float, z: float) -> tuple[float, float]:
        return lat0 - z / mz, lon0 + x / mx

    def ll_to_xz(lat: float, lon: float) -> tuple[float, float]:
        return (lon - lon0) * mx, -(lat - lat0) * mz

    samples: list[dict] = []
    for e in dist_data.get("edges", []):
        name = (e.get("name") or "").strip()
        w = float(e.get("width", 0.0))
        if not name or w < 7.0:
            continue
        ax, az = float(e["a"][0]), float(e["a"][2])
        bx, bz = float(e["b"][0]), float(e["b"][2])
        seg_len = math.hypot(bx - ax, bz - az)
        n_steps = max(1, int(round(seg_len / spacing_m)))
        edge_hdg = (math.degrees(math.atan2(bx - ax, -(bz - az))) + 360.0) % 360.0
        for i in range(n_steps + 1):
            t = i / n_steps
            px, pz = ax + (bx - ax) * t, az + (bz - az) * t
            d = math.hypot(px - cx, pz - cz)
            if d > radius_m or d < 10.0:
                continue
            if any(math.hypot(px - s["x"], pz - s["z"]) < spacing_m * 0.72 for s in samples):
                continue
            lat, lon = xz_to_ll(px, pz)
            inward_hdg = (math.degrees(math.atan2(cx - px, -(cz - pz))) + 360.0) % 360.0
            samples.append({
                "road_name": name,
                "road_width_m": round(w, 2),
                "dist_m": round(d, 1),
                "x": px,
                "z": pz,
                "lat": lat,
                "lon": lon,
                "inward_heading": _norm_deg(inward_hdg),
                "along_fwd_heading": _norm_deg(edge_hdg),
                "along_rev_heading": _norm_deg(edge_hdg + 180.0),
            })

    samples.sort(key=lambda s: s["dist_m"])
    return [lat0, lon0], samples, {"cx": cx, "cz": cz, "ll_to_xz": ll_to_xz}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("block", help="Block name, e.g. block_-1_1")
    ap.add_argument("--target-images", type=int, default=120, help="Target image count per block (default: 120, typical 100-200)")
    ap.add_argument("--radius-m", type=float, default=95.0, help="Search radius from block center in meters (default: 95)")
    ap.add_argument("--spacing-m", type=float, default=11.0, help="Road sample spacing in meters (default: 11)")
    ap.add_argument("--vfov", type=float, default=65.0, help="Target Godot vertical FOV in degrees (default: 65)")
    ap.add_argument("--size", default="640x360", help="Street View Static size (default: 640x360)")
    ap.add_argument("--monthly-budget", type=int, default=10000, help="Monthly download budget guard (default: 10000)")
    ap.add_argument("--views-per-pano", type=int, default=3, choices=[1, 2, 3, 4],
                    help="Headings per pano: 1=inward, 2=inward+along, 3=inward+both along, 4=inward+both along+outward (default: 3)")
    ap.add_argument("--with-geocode", action="store_true", help="Call Geocoding API for street address labels")
    ap.add_argument("--with-places", action="store_true", help="Call Places API (New) for nearby shop/trade categories (ref only)")
    ap.add_argument("--export-shots-json", type=int, nargs="?", const=6, default=0,
                    help="Also export N representative carriageway views to captures/facade_review/<block>/streetview_shots.json")
    ap.add_argument("--dry-run", action="store_true", help="Metadata API only; preview counts & quota without downloading images")
    ap.add_argument("--force", action="store_true", help="Ignore monthly budget guard")
    args = ap.parse_args()

    api_key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("GOOGLE_MAPS_API_KEY is not set in the environment.")

    hfov = _vertical_to_horiz_fov(args.vfov)
    origin_latlon, samples, geo = _sample_carriageway_points(args.block, args.radius_m, args.spacing_m)
    ll_to_xz = geo["ll_to_xz"]

    block_dir = DB_ROOT / args.block
    img_dir = block_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    con = _open_cache()
    month = _month_key()
    used_before = _quota_used(con, month, "streetview_static")

    # 1) Snap samples to unique official outdoor Street View panos (free Metadata API)
    unique_panos: dict[str, dict] = {}
    for s in samples:
        if len(unique_panos) * args.views_per_pano >= args.target_images:
            break
        mq = urllib.parse.urlencode({
            "location": f"{s['lat']:.6f},{s['lon']:.6f}",
            "source": "outdoor",
            "radius": 18,
            "key": api_key,
        })
        meta = _http_json(f"{META_URL}?{mq}")
        if meta.get("status") != "OK":
            continue
        pid = meta.get("pano_id", "")
        if not pid or pid in unique_panos:
            continue
        slat = float(meta["location"]["lat"])
        slon = float(meta["location"]["lng"])
        cdate = meta.get("date", "")
        gx, gz = ll_to_xz(slat, slon)

        address = ""
        row = con.execute("SELECT address FROM panos WHERE pano_id = ?", (pid,)).fetchone()
        if row and row[0]:
            address = row[0]
        elif args.with_geocode and not args.dry_run:
            address = _reverse_geocode(slat, slon, api_key)
            _log_quota(con, "geocoding", f"{args.block}:{pid}")

        con.execute(
            "INSERT OR REPLACE INTO panos (pano_id, lat, lon, capture_date, source, address, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (pid, slat, slon, cdate, "outdoor", address, dt.datetime.now(dt.timezone.utc).isoformat()),
        )
        unique_panos[pid] = {
            "pano_id": pid,
            "lat": round(slat, 7),
            "lon": round(slon, 7),
            "godot_x": round(gx, 2),
            "godot_z": round(gz, 2),
            "capture_date": cdate,
            "road_name": s["road_name"],
            "road_width_m": s["road_width_m"],
            "address": address,
            "inward_heading": s["inward_heading"],
            "along_fwd_heading": s["along_fwd_heading"],
            "along_rev_heading": s["along_rev_heading"],
        }
    con.commit()

    # 2) Build planned view list
    planned: list[dict] = []
    for p in unique_panos.values():
        hdgs = [p["inward_heading"]]
        if args.views_per_pano >= 2:
            hdgs.append(p["along_fwd_heading"])
        if args.views_per_pano >= 3:
            hdgs.append(p["along_rev_heading"])
        if args.views_per_pano >= 4:
            hdgs.append(_norm_deg(p["inward_heading"] + 180.0))
        # Deduplicate near-identical headings within 18 deg
        kept: list[float] = []
        for h in hdgs:
            if all(min(abs(h - k), 360.0 - abs(h - k)) >= 18.0 for k in kept):
                kept.append(h)
        for h in kept:
            if len(planned) >= args.target_images:
                break
            planned.append({"pano": p, "heading": h, "pitch": 0.0})
        if len(planned) >= args.target_images:
            break

    # 3) Check cache hits vs downloads needed
    cache_hits = 0
    to_download = 0
    for item in planned:
        pid = item["pano"]["pano_id"]
        h = item["heading"]
        row = con.execute(
            "SELECT image_path FROM images WHERE pano_id=? AND heading=? AND pitch=? AND hfov=? AND size=?",
            (pid, h, 0.0, hfov, args.size),
        ).fetchone()
        if row and (ROOT / row[0]).exists():
            item["cached_path"] = row[0]
            cache_hits += 1
        else:
            item["cached_path"] = None
            to_download += 1

    print(f"[{args.block}] samples={len(samples)} unique_panos={len(unique_panos)} planned_images={len(planned)} "
          f"cache_hits={cache_hits} to_download={to_download} monthly_quota={used_before}/{args.monthly_budget} ({month})")

    if args.dry_run:
        return 0

    if not args.force and (used_before + to_download) > args.monthly_budget:
        raise SystemExit(
            f"Budget guard triggered: {used_before} used + {to_download} needed > {args.monthly_budget}. "
            f"Re-run with smaller --target-images or --force."
        )

    # 4) Download missing images (never re-downloads cached images!)
    records: list[dict] = []
    downloaded = 0
    for item in planned:
        p = item["pano"]
        pid = p["pano_id"]
        h = item["heading"]
        if item["cached_path"]:
            rel_path = item["cached_path"]
        else:
            fname = f"{pid}_h{int(round(h)):03d}_p0.jpg"
            dst = img_dir / fname
            iq = urllib.parse.urlencode({
                "size": args.size,
                "pano": pid,
                "heading": h,
                "pitch": 0,
                "fov": hfov,
                "source": "outdoor",
                "key": api_key,
            })
            data = _http_bytes(f"{IMG_URL}?{iq}")
            dst.write_bytes(data)
            rel_path = str(dst.relative_to(ROOT))
            now = dt.datetime.now(dt.timezone.utc).isoformat()
            con.execute(
                "INSERT OR REPLACE INTO images (pano_id, heading, pitch, hfov, size, vfov, image_path, bytes, downloaded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pid, h, 0.0, hfov, args.size, float(args.vfov), rel_path, len(data), now),
            )
            _log_quota(con, "streetview_static", f"{args.block}:{pid}:{h}")
            con.commit()
            downloaded += 1
            if downloaded % 20 == 0 or downloaded == to_download:
                print(f"  downloaded {downloaded}/{to_download} ...")

        records.append({
            "image_id": f"{pid}_h{int(round(h)):03d}",
            "image_path": rel_path,
            "pano_id": pid,
            "lat": p["lat"],
            "lon": p["lon"],
            "godot_x": p["godot_x"],
            "godot_z": p["godot_z"],
            "heading": h,
            "pitch": 0.0,
            "vfov": float(args.vfov),
            "hfov": hfov,
            "size": args.size,
            "eye_height_m": 2.5,
            "capture_date": p["capture_date"],
            "road_name": p["road_name"],
            "road_width_m": p["road_width_m"],
            "address": p["address"],
            "source": "outdoor",
        })

    # 5) Optional Places API (New) reference lookup
    places: list[dict] = []
    if args.with_places:
        blk = json.loads((ROOT / "tools/source/city/blocks" / f"{args.block}.json").read_text(encoding="utf-8"))
        dist_data = json.loads((ROOT / "assets/map_data/district.json").read_text(encoding="utf-8"))
        proj = dist_data["projection"]
        clat = float(proj["origin"][1]) - float(blk["center"][2]) / float(proj["z_m_per_deg"])
        clon = float(proj["origin"][0]) + float(blk["center"][0]) / float(proj["x_m_per_deg"])
        places = _fetch_nearby_places(clat, clon, args.radius_m, api_key)
        _log_quota(con, "places_nearby", args.block)
        con.commit()
        (block_dir / "places_ref.json").write_text(json.dumps({"block": args.block, "reference_only": True, "places": places}, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"WROTE places_ref.json ({len(places)} nearby places, reference only)")

    used_after = _quota_used(con, month, "streetview_static")
    manifest = {
        "block": args.block,
        "origin_latlon": origin_latlon,
        "radius_m": args.radius_m,
        "spacing_m": args.spacing_m,
        "vfov": float(args.vfov),
        "hfov": hfov,
        "size": args.size,
        "monthly_quota": {"month": month, "used": used_after, "budget": args.monthly_budget},
        "counts": {"unique_panos": len(unique_panos), "images": len(records), "downloaded_this_run": downloaded, "cache_hits": cache_hits},
        "images": records,
    }
    manifest_p = block_dir / "manifest.json"
    manifest_p.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"WROTE {manifest_p.relative_to(ROOT)} ({len(records)} images, quota={used_after}/{args.monthly_budget})")

    if args.export_shots_json > 0 and records:
        n = min(args.export_shots_json, len(records))
        # Pick evenly spaced inward-looking views across roads
        step = max(1, len(records) // n)
        picked = [records[i] for i in range(0, len(records), step)][:n]
        shots = []
        for idx, rec in enumerate(picked, 1):
            shots.append({
                "id": f"db_{idx}_{rec['pano_id'][:6]}",
                "label": rec["address"] or f"{rec['road_name']} (h={rec['heading']:.0f}°)",
                "capture_date": rec["capture_date"],
                "pano_id": rec["pano_id"],
                "lat": rec["lat"],
                "lon": rec["lon"],
                "heading": rec["heading"],
                "pitch": rec["pitch"],
                "fov": rec["vfov"],
                "eye_height_m": rec["eye_height_m"],
                "ref_image": rec["image_path"],
                "note": f"Auto-exported from local Street View DB ({rec['road_name']}).",
            })
        shots_p = ROOT / "captures/facade_review" / args.block / "streetview_shots.json"
        shots_p.parent.mkdir(parents=True, exist_ok=True)
        shots_p.write_text(json.dumps({"block": args.block, "origin_latlon": origin_latlon, "shots": shots}, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"EXPORTED {shots_p.relative_to(ROOT)} ({len(shots)} shots)")

    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
