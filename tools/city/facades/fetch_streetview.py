#!/usr/bin/env python3
"""Fetch temporary outdoor Google Street View stills for a block's perimeter cameras
using the Google Maps Platform Street View Static API.

Reads:
  assets/map_data/district.json
  tools/source/city/blocks/<block>.json
  captures/facade_review/<block>/cameras.json

Requires environment variable:
  GOOGLE_MAPS_API_KEY   (Google Cloud API key with Street View Static API enabled)
Optional:
  GOOGLE_MAPS_SIGNING_SECRET  (URL signing secret if required by your key configuration)

Saves short-lived, git-ignored reference stills under:
  captures/facade_review/<block>/gsv_ref/

Compliance note: Images are fetched solely for temporary local visual inspection
and must NOT be committed, redistributed, shipped as game textures, cached long-term,
or used for AI/ML model training.
"""
import argparse
import base64
import hashlib
import hmac
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE_URL = "https://maps.googleapis.com/maps/api/streetview"
SOLUTION_ID = "gmp_git_agentskills_v1"


def game_to_latlon(gx: float, gz: float, proj: dict) -> tuple[float, float]:
    lon = proj["origin"][0] + gx / proj["x_m_per_deg"]
    lat = proj["origin"][1] - gz / proj["z_m_per_deg"]
    return lat, lon


def sign_url(url: str, secret: str) -> str:
    parsed = urllib.parse.urlparse(url)
    url_to_sign = f"{parsed.path}?{parsed.query}"
    decoded_key = base64.urlsafe_b64decode(secret)
    sig = hmac.new(decoded_key, url_to_sign.encode("utf-8"), hashlib.sha1).digest()
    encoded_sig = base64.urlsafe_b64encode(sig).decode("ascii")
    return f"{url}&signature={encoded_sig}"


def build_streetview_url(
    lat: float,
    lon: float,
    heading: float,
    pitch: float,
    fov: float,
    size: str,
    api_key: str,
    signing_secret: str | None = None,
) -> str:
    heading = heading % 360.0
    pitch = max(-90.0, min(90.0, pitch))
    fov = max(10.0, min(120.0, fov))
    params = urllib.parse.urlencode({
        "size": size,
        "location": f"{lat:.6f},{lon:.6f}",
        "heading": f"{heading:.1f}",
        "pitch": f"{pitch:.1f}",
        "fov": f"{fov:.0f}",
        "source": "outdoor",
        "return_error_code": "true",
        "key": api_key,
        "solution_id": SOLUTION_ID,
    })
    url = f"{BASE_URL}?{params}"
    if signing_secret:
        url = sign_url(url, signing_secret)
    return url


def load_dotenv(path: Path) -> None:
    """Load KEY=VALUE pairs from a local git-ignored .env file without overriding os.environ."""
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().removeprefix("export ").strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("block", help="Block name, e.g. block_-1_-2")
    parser.add_argument("--size", default="640x640", help="Image size WxH (max 640x640 standard)")
    parser.add_argument("--pitch", type=float, default=18.0, help="Camera upward tilt in degrees")
    parser.add_argument("--fov", type=float, default=85.0, help="Horizontal FOV in degrees (10..120)")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT / ".env.local")

    api_key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key:
        sys.exit(
            "GOOGLE_MAPS_API_KEY is not set.\n"
            "Export a Google Cloud API key with Street View Static API enabled, then re-run:\n"
            f"  GOOGLE_MAPS_API_KEY=... .venv-city/bin/python tools/city/facades/fetch_streetview.py {args.block}"
        )
    signing_secret = os.environ.get("GOOGLE_MAPS_SIGNING_SECRET", "").strip() or None

    district = json.loads((ROOT / "assets/map_data/district.json").read_text())
    proj = district["projection"]
    manifest = json.loads((ROOT / "tools/source/city/blocks" / f"{args.block}.json").read_text())
    cx, _, cz = manifest["center"]

    review_dir = ROOT / "captures/facade_review" / args.block
    cams_path = review_dir / "cameras.json"
    if not cams_path.exists():
        sys.exit(f"Missing {cams_path}; run render_ref_sheets.py {args.block} first.")
    cameras = json.loads(cams_path.read_text())

    out_dir = review_dir / "gsv_ref"
    out_dir.mkdir(parents=True, exist_ok=True)

    fetched = 0
    for cname, spec in cameras.items():
        if "oblique" in cname:
            continue
        gx, gz = cx + spec["pos"][0], cz - spec["pos"][1]
        tx, tz = cx + spec["target"][0], cz - spec["target"][1]
        lat, lon = game_to_latlon(gx, gz, proj)
        dx, dz = tx - gx, tz - gz
        heading = math.degrees(math.atan2(dx, -dz)) % 360.0

        url = build_streetview_url(lat, lon, heading, args.pitch, args.fov, args.size, api_key, signing_secret)
        out_jpg = out_dir / f"gsv_{cname}.jpg"
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                if resp.status != 200:
                    print(f"SKIP {cname}: HTTP {resp.status}", flush=True)
                    continue
                out_jpg.write_bytes(resp.read())
                fetched += 1
                print(f"FETCHED {cname} ({lat:.5f},{lon:.5f} hdg={heading:.0f}) -> {out_jpg.relative_to(ROOT)}", flush=True)
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace").strip().splitlines()[0][:200] if err.fp else ""
            print(f"ERROR {cname}: HTTP {err.code} {err.reason}" + (f" — {body}" if body else ""), flush=True)

    print(f"GSV_COMPLETE {args.block}: {fetched} stills saved under {out_dir.relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
