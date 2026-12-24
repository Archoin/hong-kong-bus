"""Look at one building straight on, in the metres that its rules use (tools/source/city/shells/<block>.json).

usage: python -I tools/city/elevation.py view   <building id> <n|s|e|w> <out.png> [--axis DEG] [--box a0,a1,z0,z1] [--ppm N]
       python -I tools/city/elevation.py colour <building id> <n|s|e|w> a0,a1,z0,z1 [--axis DEG] [--white a0,a1,z0,z1]
       python -I tools/city/elevation.py storey <building id> <n|s|e|w> a0,a1,z0,z1 <out.png> [--axis DEG]
       python    tools/city/elevation.py pieces <block> <building id> [n|s|e|w] [--axis DEG] [--min-area M2]

view    draws a side of the Lands Department model with photos, with a metre scale: along the wall (x for n and s, y for e and w) and up
        from the model's base.
colour  gives the middle colour of a patch of that side, and a starting value for the rules: the game shows colours stronger than typed,
        so the saturation comes down by a quarter. --white names a patch known to be white or pale grey and takes the photo's cast out.
storey  finds the storey height of the plain upper floors in the box, lays all storeys over each other and saves the middle picture: air
        conditioners, washing and shadows drop out, the windows stay. Read the windows' edges, sill and head off it for "measured" in the
        rules; the heights on the picture are those of the middle storey.
pieces  lists the wall pieces of the survey mesh that the game is built from: depth, extent, area. A zone's box must hold the middle
        of the piece it is meant for.

The models with photos are for looking only, never a texture. They are files from outside: run view, colour and storey with -I."""
import argparse
import colorsys
import glob
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def models():
    common = subprocess.run(["git", "-C", str(HERE), "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True, check=True)
    return Path(common.stdout.strip()).parent / "tools/map_source/landsd/ref_textured/extracted"


def primitives(path):
    """Triangles, their picture coordinates and their picture, for every part of a glTF file."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    g, folder, pictures = json.loads(path.read_text()), path.parent.resolve(), {}

    def inside(uri):
        p = (folder / uri).resolve()
        if folder not in p.parents:
            raise SystemExit(f"{path.name} points outside its own folder")
        return p
    data = [inside(b["uri"]).read_bytes() for b in g["buffers"]]

    def values(i):
        a = g["accessors"][i]
        v = g["bufferViews"][a["bufferView"]]
        t = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}[a["componentType"]]
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        size = n * np.dtype(t).itemsize
        rows = v.get("byteOffset", 0) + a.get("byteOffset", 0) + np.arange(a["count"])[:, None] * (v.get("byteStride") or size)
        return np.frombuffer(data[v["buffer"]], np.uint8)[rows + np.arange(size)[None]].copy().view(t).reshape(a["count"], n)
    for mesh in g["meshes"]:
        for q in mesh["primitives"]:
            at = q["attributes"]
            p = values(at["POSITION"]).astype(float)
            i = values(q["indices"]).ravel().astype(int).reshape(-1, 3) if "indices" in q else np.arange(len(p)).reshape(-1, 3)
            uv = values(at["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in at else np.zeros((len(p), 2))
            tex = g["materials"][q["material"]].get("pbrMetallicRoughness", {}).get("baseColorTexture") if "material" in q else None
            if tex:
                uri = g["images"][g["textures"][tex["index"]]["source"]]["uri"]
                if uri not in pictures:
                    pictures[uri] = np.asarray(Image.open(inside(uri)).convert("RGB"))
            yield p[i], uv[i], pictures[uri] if tex else None


def draw(bid, axis, face, window=None, ppm=None):
    """The side as an array; window and the returned one are (along0, along1, up0, up1), along running left to right on the picture."""
    found = glob.glob(str(models() / f"*/BUILDING/{bid[:-3]}3?0/*.gltf")) or glob.glob(str(models() / f"*/BUILDING/{bid[:-5]}*/*.gltf"))
    if not found:
        raise SystemExit(f"no model with photos on disk for {bid}")
    parts = list(primitives(Path(found[0])))
    base = min(t[..., 2].min() for t, _, _ in parts)
    c, s = math.cos(math.radians(axis)), math.sin(math.radians(axis))
    flip, out = {"n": (-1, 1), "s": (1, -1), "e": (1, 1), "w": (-1, -1)}[face]

    def turn(p):
        x, y = c * p[..., 0] + s * p[..., 1], -s * p[..., 0] + c * p[..., 1]
        along, depth = (x, y) if face in "ns" else (y, x)
        return np.stack([flip * along, p[..., 2] - base, out * depth], -1)
    parts = [(turn(t), uv, im) for t, uv, im in parts]
    every = np.concatenate([t.reshape(-1, 3) for t, _, _ in parts])
    if window:
        a = sorted(flip * v for v in window[:2])
        w = (a[0], a[1], window[2], window[3])
    else:
        w = (every[:, 0].min(), every[:, 0].max(), 0.0, every[:, 1].max())
    ppm = ppm or min(40.0, 1800 / max(w[1] - w[0], w[3] - w[2]))
    W, H = int((w[1] - w[0]) * ppm) + 1, int((w[3] - w[2]) * ppm) + 1
    img, near = np.full((H, W, 3), 235, np.uint8), np.full((H, W), -np.inf)
    for tris, uvs, im in parts:
        for t, uv in zip(tris, uvs):
            x, y = (t[:, 0] - w[0]) * ppm, (w[3] - t[:, 1]) * ppm
            area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
            x0, x1, y0, y1 = max(0, int(x.min())), min(W - 1, int(x.max()) + 1), max(0, int(y.min())), min(H - 1, int(y.max()) + 1)
            if abs(area) < 1e-6 or x0 > x1 or y0 > y1:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            b = ((X - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (Y - y[0])) / area
            c_ = ((x[1] - x[0]) * (Y - y[0]) - (X - x[0]) * (y[1] - y[0])) / area
            a = 1 - b - c_
            z = a * t[0, 2] + b * t[1, 2] + c_ * t[2, 2]
            cut = np.s_[y0:y1 + 1, x0:x1 + 1]
            k = (a >= -1e-6) & (b >= -1e-6) & (c_ >= -1e-6) & (z > near[cut])
            if not k.any():
                continue
            near[cut][k] = z[k]
            if im is None:
                img[cut][k] = 150
            else:
                p = (a[..., None] * uv[0] + b[..., None] * uv[1] + c_[..., None] * uv[2])[k] % 1.0
                img[cut][k] = im[np.minimum((p[:, 1] * im.shape[0]).astype(int), im.shape[0] - 1), np.minimum((p[:, 0] * im.shape[1]).astype(int), im.shape[1] - 1)]
    return img, near, w, ppm, flip


def view(a):
    from PIL import Image, ImageDraw
    img, _, w, ppm, flip = draw(a.id, a.axis, a.face, a.box, a.ppm)
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    step = next(s for s in (1, 2, 5, 10, 20, 50) if s * ppm >= 22)
    for m in range(math.ceil(w[0] / step), int(w[1] // step) + 1):
        x = (m * step - w[0]) * ppm
        d.line([(x, im.height - 8), (x, im.height)], fill="blue")
        d.text((x + 2, im.height - 13), str(flip * m * step), fill="blue")
    for m in range(math.ceil(w[2] / step), int(w[3] // step) + 1):
        y = (w[3] - m * step) * ppm
        d.line([(0, y), (8, y)], fill="blue")
        d.text((10, y - 6), str(m * step), fill="blue")
    im.save(a.out)
    print(f"{a.out}: {im.width} x {im.height}, {ppm:.1f} px per metre")


def colour(a):
    def middle(box):
        img, near, *_ = draw(a.id, a.axis, a.face, box, 40.0)
        seen = img[np.isfinite(near)]
        if not len(seen):
            raise SystemExit("nothing there")
        return np.median(seen, axis=0) / 255
    text = lambda v: "#" + "".join(f"{round(float(q) * 255):02x}" for q in np.clip(v, 0, 1))
    v = middle(a.patch)
    print("patch", text(v))
    if a.white:
        white = middle(a.white)
        v = np.clip(v * white.mean() / white, 0, 1)
        print("white patch", text(white), "-> without the cast", text(v))
    h, s, b = colorsys.rgb_to_hsv(*v)
    print("start the rules with", text(np.array(colorsys.hsv_to_rgb(h, s * 0.75, b))), "- then compare in the game with a dated photo")


def storey(a):
    from PIL import Image, ImageDraw
    ppm = 40.0
    img, near, w, _, flip = draw(a.id, a.axis, a.face, a.box, ppm)
    g = img.astype(float).mean(2)
    g[~np.isfinite(near)] = np.nan
    g = g[:, np.isfinite(g).mean(0) > 0.7]
    g = g - np.nanmean(g, 0)
    # A sunny and a shaded part, or dirt further down, must not count: only what changes within a storey or so.
    k = int(5 * ppm)
    pad = np.pad(np.nan_to_num(g), ((k // 2, k // 2), (0, 0)), "edge").cumsum(0)
    g = np.nan_to_num(g) - ((pad[k:] - pad[:-k]) / k)[: len(g)]
    fit = {}
    for lag in range(int(2.3 * ppm), min(int(5.6 * ppm), len(g) // 2)):
        u, v = g[:-lag], g[lag:]
        fit[lag] = float((u * v).sum() / math.sqrt((u * u).sum() * (v * v).sum() + 1e-9))
    if not fit:
        raise SystemExit("the box is too low: it must hold at least three storeys")
    peaks = [p for p in fit if fit[p] >= max(fit.get(p - 1, -1), fit.get(p + 1, -1))] or list(fit)
    best = max(fit[p] for p in peaks)
    lag = min(p for p in peaks if fit[p] >= best - 0.15 * abs(best))
    # Over many storeys the height is known to about a centimetre.
    n = len(g) // lag
    fine = {}
    for h in np.arange(lag - 4, lag + 4.01, 0.1):
        t = int(round(h * (n - 1)))
        if 0 < t < len(g) - lag // 2:
            u, v = g[:-t], g[t:]
            fine[h] = float((u * v).sum() / math.sqrt((u * u).sum() * (v * v).sum() + 1e-9))
    h = max(fine, key=fine.get) if n > 3 else float(lag)
    rows, count = int(round(h)), int(len(g) / h)
    stack = np.stack([img[(np.round(len(img) - 1 - j * h - np.arange(rows)).astype(int)).clip(0)] for j in range(count)]).astype(float)
    middle = np.median(stack, axis=0)[::-1].astype(np.uint8)
    start = w[2] + count // 2 * h / ppm                            # the middle storey: an error in the height does least harm there
    im = Image.fromarray(np.concatenate([middle, middle]))         # two storeys, so that a window across the join is seen whole
    d = ImageDraw.Draw(im)
    for m in range(math.ceil(w[0]), int(w[1]) + 1):
        x = (m - w[0]) * ppm
        d.line([(x, 0), (x, im.height if m % 5 == 0 else 6)], fill="red")
        d.text((x + 2, 0), str(flip * m), fill="red")
    for q in range(int(2 * h / ppm / 0.5) + 1):
        y = im.height - q * 0.5 * ppm
        d.line([(0, y), (8, y)], fill="red")
        d.text((10, y - 6), f"{start + q * 0.5:.1f}", fill="red")
    im.save(a.out)
    print(f"{a.id} {a.face}: storey {h / ppm:.3f} m, match {best:.2f} (above 0.5 is safe), {count} storeys from {w[2]:.2f} m up; next candidates",
          [f"{p / ppm:.2f} ({fit[p]:.2f})" for p in sorted(peaks, key=lambda p: -fit[p])[:4]])


def pieces(a):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE))
    import build_shells as shells
    import placements
    row = next(r for r in placements.manifest(a.block)["buildings"] if r["id"] == a.id)
    tris, base = shells.load(row)
    walls, _ = shells.facets(tris, None, None, True)
    zones, rows = shells.Zones(row, {"axis_deg": a.axis}, base), []
    for poly, pl in shells.outward(walls, tris):
        u, m, d, s = pl[:4]
        n = zones.turn(np.asarray(m, float))
        side = ("e" if n[0] > 0 else "w") if abs(n[0]) > abs(n[1]) else ("n" if n[1] > 0 else "s")
        if poly.area < a.min_area or a.face and side != a.face:
            continue
        q = np.array(poly.exterior.coords)
        q = zones.turn(q[:, :1] * u + np.c_[np.zeros(len(q)), q[:, 1], np.zeros(len(q))] + (d + s * q[:, 1:]) * m - zones.o)
        along, depth = (1, 0) if side in "ew" else (0, 1)
        rows.append((side, q[:, depth].mean(), q[:, along].min(), q[:, along].max(), q[:, 2].min(), q[:, 2].max(), poly.area, math.degrees(math.atan2(n[0], n[1])) % 360))
    for r in sorted(rows):
        print("%s  depth %7.2f  along %7.2f .. %7.2f  up %7.2f .. %7.2f  %8.1f m2  faces %3.0f deg" % r)
    print(len(rows), "pieces")


if __name__ == "__main__":
    numbers = lambda t: [float(v) for v in t.split(",")]
    # a box may start with a minus sign, which argparse would take for an option
    sys.argv = [" " + v if v.startswith("-") and not v.startswith("--") and "," in v else v for v in sys.argv]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("view")
    p.add_argument("id"), p.add_argument("face", choices=list("nsew")), p.add_argument("out")
    p.add_argument("--box", type=numbers), p.add_argument("--ppm", type=float)
    p = sub.add_parser("colour")
    p.add_argument("id"), p.add_argument("face", choices=list("nsew")), p.add_argument("patch", type=numbers), p.add_argument("--white", type=numbers)
    p = sub.add_parser("storey")
    p.add_argument("id"), p.add_argument("face", choices=list("nsew")), p.add_argument("box", type=numbers), p.add_argument("out")
    p = sub.add_parser("pieces")
    p.add_argument("block"), p.add_argument("id"), p.add_argument("face", nargs="?", choices=list("nsew")), p.add_argument("--min-area", type=float, default=0.5)
    for p in sub.choices.values():
        p.add_argument("--axis", type=float, default=0.0)
    args = ap.parse_args()
    {"view": view, "colour": colour, "storey": storey, "pieces": pieces}[args.what](args)
