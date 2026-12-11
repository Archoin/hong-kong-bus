#!/usr/bin/env python3
"""Selectively fetch & extract LandsD Individualised textured GLTF buildings for a block.

Uses local tools/map_source/landsd/ref_textured/raw/<SHEET>_GLTF.zip when present,
otherwise reads the remote ZIP Central Directory via HTTP Range (206) and downloads
only the exact BUILDING/<BID>/* entries needed for the requested block.

Reference-only cache (git-ignored). Never ships raw LandsD textures.
Data (c) Lands Department, HKSAR Government, via DATA.GOV.HK.
"""
import argparse
import io
import json
import os
import struct
import sys
import time
import urllib.request
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REF_ROOT = ROOT / "tools/map_source/landsd/ref_textured"
KEY = "ad5940a63bd344c48b0351ef1c7a905e"  # public key from LandsD sheet index
UA = "hong-kong-bus-game/0.1 (hobby game project; selective block range fetch)"


def sheet_url(sheet: str) -> str:
    return f"https://download.map.gov.hk/api/3d-zip/GLTF/{sheet}.zip?key={KEY}"


def http_range(url: str, start: int, end: int, retries: int = 4) -> bytes:
    for attempt in range(retries):
        req = urllib.request.Request(
            url,
            headers={"User-Agent": UA, "Range": f"bytes={start}-{end}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                if resp.status not in (200, 206):
                    raise RuntimeError(f"HTTP {resp.status}")
                return resp.read()
        except Exception as exc:
            if attempt + 1 == retries:
                raise
            print(f"  retry range {start}-{end} ({exc})", flush=True)
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("unreachable")


def http_size(url: str) -> int:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return int(resp.headers["Content-Length"])


def load_or_fetch_cd(sheet: str) -> dict:
    """Return cached ZIP central directory mapping filename -> entry metadata."""
    idx_dir = REF_ROOT / "index"
    idx_dir.mkdir(parents=True, exist_ok=True)
    idx_path = idx_dir / f"{sheet}_cd.json"
    if idx_path.exists():
        return json.loads(idx_path.read_text())

    url = sheet_url(sheet)
    total_size = http_size(url)
    print(f"Fetching ZIP Central Directory for {sheet} (archive {total_size / 1e6:.1f} MB)...", flush=True)

    # Read tail for EOCD (+ possible ZIP64 locator/record)
    tail_len = min(65557, total_size)
    tail_start = total_size - tail_len
    tail = http_range(url, tail_start, total_size - 1)

    eocd_pos = tail.rfind(b"PK\x05\x06")
    if eocd_pos < 0:
        raise RuntimeError(f"EOCD not found in {sheet}")
    _, _, _, _, total_entries, cd_size, cd_offset = struct.unpack_from("<4sHHHHII", tail, eocd_pos)

    # Handle ZIP64 if needed
    if cd_offset == 0xFFFFFFFF or cd_size == 0xFFFFFFFF or total_entries == 0xFFFF:
        loc_pos = tail.rfind(b"PK\x06\x07", 0, eocd_pos)
        if loc_pos < 0:
            raise RuntimeError(f"ZIP64 locator not found in {sheet}")
        _, _, z64_offset, _ = struct.unpack_from("<4sIQI", tail, loc_pos)
        z64 = http_range(url, z64_offset, z64_offset + 55)
        if z64[:4] != b"PK\x06\x06":
            raise RuntimeError("Invalid ZIP64 EOCD")
        _, _, _, _, _, _, _, total_entries, cd_size, cd_offset = struct.unpack_from("<4sQHHIIQQQQ", z64, 0)

    print(f"  Central directory: {total_entries} entries, {cd_size / 1e6:.2f} MB at offset {cd_offset}", flush=True)
    cd_bytes = http_range(url, cd_offset, cd_offset + cd_size - 1)

    entries = {}
    pos = 0
    while pos < len(cd_bytes):
        if cd_bytes[pos:pos + 4] != b"PK\x01\x02":
            break
        (
            _, _, _, _, compress_type, _, _, crc, comp_size, uncomp_size,
            name_len, extra_len, comment_len, _, _, _, local_offset
        ) = struct.unpack_from("<4sHHHHHHIIIHHHHHII", cd_bytes, pos)
        name_start = pos + 46
        name = cd_bytes[name_start:name_start + name_len].decode("utf-8", errors="replace")
        extra = cd_bytes[name_start + name_len:name_start + name_len + extra_len]
        # Parse ZIP64 extra field if any size/offset is 0xFFFFFFFF
        if comp_size == 0xFFFFFFFF or uncomp_size == 0xFFFFFFFF or local_offset == 0xFFFFFFFF:
            ep = 0
            while ep + 4 <= len(extra):
                hdr_id, data_sz = struct.unpack_from("<HH", extra, ep)
                ep += 4
                if hdr_id == 0x0001:
                    fp = ep
                    if uncomp_size == 0xFFFFFFFF:
                        uncomp_size, = struct.unpack_from("<Q", extra, fp); fp += 8
                    if comp_size == 0xFFFFFFFF:
                        comp_size, = struct.unpack_from("<Q", extra, fp); fp += 8
                    if local_offset == 0xFFFFFFFF:
                        local_offset, = struct.unpack_from("<Q", extra, fp); fp += 8
                    break
                ep += data_sz
        if not name.endswith("/"):
            entries[name] = {
                "offset": local_offset,
                "comp_size": comp_size,
                "size": uncomp_size,
                "method": compress_type,
            }
        pos = name_start + name_len + extra_len + comment_len

    payload = {"sheet": sheet, "archive_size": total_size, "entries": entries}
    idx_path.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"  Cached {len(entries)} file entries -> {idx_path.relative_to(ROOT)}", flush=True)
    return payload


def bid_stem(bid: str) -> str:
    """LandsD GLTF0 uses texture code 'C' (e.g. ...063C0), textured GLTF uses 'A' (...063A0)."""
    return bid[:-2] if len(bid) >= 18 else bid


def extract_from_remote(sheet: str, building_ids: list[str], force: bool = False) -> dict[str, str]:
    cd = load_or_fetch_cd(sheet)
    entries = cd["entries"]
    url = sheet_url(sheet)
    out_root = REF_ROOT / "extracted" / sheet
    out_root.mkdir(parents=True, exist_ok=True)

    # Group entries by building id (matching 16-char stem before texture suffix C0/A0)
    stem_to_bid = {bid_stem(bid): bid for bid in building_ids}
    by_bid: dict[str, list[tuple[str, dict]]] = {bid: [] for bid in building_ids}
    for name, meta in entries.items():
        parts = name.replace("\\", "/").split("/")
        if len(parts) >= 3 and parts[0].upper() == "BUILDING":
            folder = parts[1]
            bid = stem_to_bid.get(bid_stem(folder))
            if bid is not None:
                by_bid[bid].append((name, meta))

    ref_gltfs: dict[str, str] = {}
    for bid in building_ids:
        files = sorted(by_bid[bid], key=lambda item: item[1]["offset"])
        if not files:
            print(f"  WARNING: {bid} (stem {bid_stem(bid)}) not found in {sheet} textured GLTF archive!", flush=True)
            continue
        for name, _ in files:
            if name.lower().endswith(".gltf"):
                ref_gltfs[bid] = str((out_root / name).relative_to(ROOT))
        if not force and all((out_root / name).exists() for name, _ in files):
            print(f"  have {sheet}/{bid} ({len(files)} files)", flush=True)
            continue

        # Merge contiguous or near-contiguous ranges (gap < 64 KB) to minimize HTTP requests
        spans: list[list[tuple[str, dict]]] = []
        for item in files:
            est_end = item[1]["offset"] + 30 + len(item[0].encode("utf-8")) + 256 + item[1]["comp_size"]
            if spans:
                prev_name, prev_meta = spans[-1][-1]
                prev_end = prev_meta["offset"] + 30 + len(prev_name.encode("utf-8")) + 256 + prev_meta["comp_size"]
                if item[1]["offset"] - prev_end < 65536 and (est_end - spans[-1][0][1]["offset"]) < 24 * 1024 * 1024:
                    spans[-1].append(item)
                    continue
            spans.append([item])

        total_bytes = 0
        for span in spans:
            span_start = span[0][1]["offset"]
            last_name, last_meta = span[-1]
            span_end = min(
                cd["archive_size"] - 1,
                last_meta["offset"] + 30 + len(last_name.encode("utf-8")) + 512 + last_meta["comp_size"],
            )
            buf = http_range(url, span_start, span_end)
            total_bytes += len(buf)
            for name, meta in span:
                rel = meta["offset"] - span_start
                if buf[rel:rel + 4] != b"PK\x03\x04":
                    raise RuntimeError(f"Bad local header for {name}")
                _, _, _, method, _, _, _, _, _, fname_len, extra_len = struct.unpack_from("<4sHHHHHIIIHH", buf, rel)
                data_start = rel + 30 + fname_len + extra_len
                comp_data = buf[data_start:data_start + meta["comp_size"]]
                if method == 0:
                    raw = comp_data
                elif method == 8:
                    raw = zlib.decompress(comp_data, -15)
                else:
                    raise RuntimeError(f"Unsupported compression method {method} for {name}")
                dest = out_root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
        print(f"  fetched {sheet}/{bid}: {len(files)} files ({total_bytes / 1e6:.2f} MB in {len(spans)} req)", flush=True)
        time.sleep(0.5)
    return ref_gltfs


def extract_from_local(zip_path: Path, sheet: str, building_ids: list[str], force: bool = False) -> dict[str, str]:
    out_root = REF_ROOT / "extracted" / sheet
    out_root.mkdir(parents=True, exist_ok=True)
    stem_to_bid = {bid_stem(bid): bid for bid in building_ids}
    ref_gltfs: dict[str, str] = {}
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = info.filename.replace("\\", "/").split("/")
            if len(parts) >= 3 and parts[0].upper() == "BUILDING":
                bid = stem_to_bid.get(bid_stem(parts[1]))
                if bid is not None:
                    dest = out_root / info.filename
                    if info.filename.lower().endswith(".gltf"):
                        ref_gltfs[bid] = str(dest.relative_to(ROOT))
                    if dest.exists() and not force:
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(info))
    print(f"  extracted from local {zip_path.name} -> {out_root.relative_to(ROOT)}", flush=True)
    return ref_gltfs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("block", help="Block name, e.g. block_-1_-2")
    parser.add_argument("--force", action="store_true", help="Re-extract even if files already exist")
    args = parser.parse_args()

    manifest_path = ROOT / "tools/source/city/blocks" / f"{args.block}.json"
    if not manifest_path.exists():
        sys.exit(f"Missing block manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text())

    by_sheet: dict[str, list[str]] = {}
    for b in manifest["buildings"]:
        by_sheet.setdefault(b["sheet"], []).append(b["id"])

    print(f"Block {args.block}: {len(manifest['buildings'])} buildings across {list(by_sheet.keys())}", flush=True)
    ref_map: dict[str, str] = {}
    for sheet, bids in sorted(by_sheet.items()):
        local_zip = REF_ROOT / "raw" / f"{sheet}_GLTF.zip"
        if local_zip.exists() and local_zip.stat().st_size > 10000:
            ref_map.update(extract_from_local(local_zip, sheet, bids, force=args.force))
        else:
            ref_map.update(extract_from_remote(sheet, bids, force=args.force))

    map_dir = REF_ROOT / "blocks"
    map_dir.mkdir(parents=True, exist_ok=True)
    map_path = map_dir / f"{args.block}.json"
    map_path.write_text(json.dumps({"block": args.block, "refs": ref_map}, indent=2) + "\n")
    print(f"Wrote reference map ({len(ref_map)}/{len(manifest['buildings'])} matched) -> {map_path.relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
