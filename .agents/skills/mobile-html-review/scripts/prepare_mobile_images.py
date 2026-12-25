#!/usr/bin/env python3
"""Copy and optimize review images into an Antigravity artifact directory for mobile viewing."""
import argparse
from pathlib import Path
from PIL import Image


def main():
    ap = argparse.ArgumentParser(description="Optimize review images for Antigravity Mobile artifacts.")
    ap.add_argument("--src", required=True, help="Source directory containing PNG/JPG/WebP renders")
    ap.add_argument("--dst", required=True, help="Destination directory inside <artifact_dir>/img")
    ap.add_argument("--max-width", type=int, default=1200, help="Maximum output width in px (default: 1200)")
    ap.add_argument("--quality", type=int, default=86, help="JPEG quality 1-95 (default: 86)")
    ap.add_argument("--files", nargs="*", help="Optional explicit filenames to copy (default: all images in --src)")
    args = ap.parse_args()

    src = Path(args.src)
    dst = Path(args.dst)
    dst.mkdir(parents=True, exist_ok=True)

    exts = {".png", ".jpg", ".jpeg", ".webp"}
    if args.files:
        targets = [src / f for f in args.files]
    else:
        targets = sorted(p for p in src.iterdir() if p.is_file() and p.suffix.lower() in exts)

    count = 0
    for p in targets:
        if not p.is_file():
            print(f"SKIP missing: {p}")
            continue
        im = Image.open(p).convert("RGB")
        if im.width > args.max_width:
            new_h = int(round(im.height * args.max_width / im.width))
            im = im.resize((args.max_width, new_h), Image.Resampling.LANCZOS)
        out = dst / f"{p.stem}.jpg"
        im.save(out, format="JPEG", quality=args.quality, optimize=True)
        count += 1

    print(f"Prepared {count} mobile-ready images in {dst}")


if __name__ == "__main__":
    main()
