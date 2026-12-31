#!/usr/bin/env python3
"""Rule 24, the part in Python: how many signs a street has, which signs there are, and their shapes and pictures. hang.js decides where they hang.

  .venv-city/bin/python tools/city/constructor/hang.py        writes sign_stock.json from the drawn signs (captures/neon_kit, made by tools/city/neon/neon.sh)

sign_density.json holds signs on 10 m of shop front for each street, with the photos it comes from (tools/city/neon/street_density.py).

  assets/city/shops/<block>_hang.png        the faces of the block's signs by day, with their outline; a sign that comes twice is there once
  assets/city/shops/<block>_hang_glow.png   what shines, at the same place. A sign whose lamps run has its steps side by side
  _hang_small, _hang_glow_small             the same at a quarter of the size, for far away
"""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT / "captures/neon_kit"
RECORD = ROOT / "tools/source/city/shops"
STOCK, DENSITY = HERE / "sign_stock.json", HERE / "sign_density.json"


def drawn():
    return {r["id"]: r for f in ("signs", "lights", "road", "more") for r in json.loads((KIT / f"{f}.json").read_text()) if r["mount"] in ("blade", "open", "low")}


def stock():
    out = []
    for r in drawn().values():
        box = "side" in r
        c = np.clip(np.array(r["light"]) * 0.8 + 0.05, 0, 1)
        out.append([r["id"], round(r["w"], 3), round(r["h"], 3), round(r["depth"], 3) if box else 0.13 if r["mount"] == "open" else 0.2, r["mount"], 0 if box else 1, "#" + "".join(f"{round(v * 255):02x}" for v in c), 1 if r["id"][0] == "R" else 0])
    return out


def streets(bounds, middle, at=None):
    """The named streets inside bounds (x0, x1, z0, z1), relative to `middle`, each with its density. at: one number for all, to try it out."""
    D = json.loads(DENSITY.read_text()) if DENSITY.exists() else {"other": 1.0, "streets": {}}
    lines = {}
    for e in json.loads((ROOT / "assets/map_data/district.json").read_text())["edges"]:
        (x, _, z), (u, _, w) = e["a"], e["b"]
        if e["name"] and not e.get("underpass") and max(x, u) > bounds[0] and min(x, u) < bounds[1] and max(z, w) > bounds[2] and min(z, w) < bounds[3]:
            lines.setdefault(e["name"], []).append([[round(x - middle[0], 2), round(z - middle[1], 2)], [round(u - middle[0], 2), round(w - middle[1], 2)]])
    return [dict(name=n, density=D["streets"].get(n, {}).get("signs", D["other"]) if at is None else at, line=l) for n, L in sorted(lines.items()) for l in L]


DOTS, WIDTH, GUTTER = 110, 4096, 8                                              # dots in a metre of sign, width of the sheet, empty dots round a picture
TUBES, PLASTIC = 2.5, 1.55                                                      # light of neon and of a lightbox at night, as in tools/city/neon/neon.gd


def same(a, b):
    return hashlib.sha1(a.read_bytes()).digest() == hashlib.sha1(b.read_bytes()).digest()


def sheets(ids, rows):
    """The two sheets, and the place of every face and side colour: (left, top, width of one step, height), from 0 to 1."""
    T, want = KIT / "textures", {}
    for i in sorted(ids):
        r = rows[i]
        size = max(8, round(r["fw"] * DOTS)), max(8, round(r["fh"] * DOTS))
        for side in "fb" if r["two"] and not same(T / f"{i}_f_paint.png", T / f"{i}_b_paint.png") else "f":
            want[i, side] = size, int(r["steps"])
    x, y, tall, at = 40, 0, 40, {}                                              # the first corner holds the plain colours of the sides
    for k, ((w, h), n) in sorted(want.items(), key=lambda q: (-q[1][0][1], q[0])):
        need = w * n + 2 * GUTTER
        assert need <= WIDTH, k
        if x + need > WIDTH:
            x, y, tall = 0, y + tall, 0
        at[k] = x + GUTTER, y + GUTTER, w, h, n
        x, tall = x + need, max(tall, h + 2 * GUTTER)
    high = -(-(y + tall) // 16) * 16
    paint, glow = Image.new("RGBA", (WIDTH, high)), Image.new("RGB", (WIDTH, high))
    paint.paste((244, 242, 234, 255), (0, 0, 40, 40))

    def put(k):
        X, Y, w, h, n = at[k]
        name = "%s_%s" % k
        im = Image.open(T / f"{name}_paint.png").convert("RGBA")
        a = np.asarray(im, float)
        full = np.asarray(Image.fromarray(np.uint8(np.where(a[..., 3:] > 90, a[..., :3], a[..., :3][a[..., 3] > 90].mean(0)))).resize((w, h), Image.LANCZOS))      # colour goes on past the outline, or it gets a dark rim
        alpha = np.asarray(im.getchannel("A").resize((w, h), Image.LANCZOS))
        paint.paste(Image.fromarray(np.dstack([full, alpha])), (X, Y))
        for i in range(n):
            glow.paste(Image.open(T / f"{name}_glow{i}.png").convert("RGB").resize((w, h), Image.LANCZOS), (X + i * w, Y))
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(put, at))
    tint, sides = {}, {}
    for i in sorted(ids):                                                       # 5 x 5 dots for each colour of side: dark metal, or plastic lit from inside
        r = rows[i]
        c = ("f4f2ea", tuple(round(v * 255) for v in r["side_light"])) if "side_light" in r else (r.get("side", "4b5257"), (0, 0, 0))
        if c not in tint:
            n = len(tint)
            assert n < 64
            tint[c] = X, Y = n % 8 * 5, n // 8 * 5
            paint.paste(tuple(int(c[0][j:j + 2], 16) for j in (0, 2, 4)) + (255,), (X, Y, X + 5, Y + 5))
            glow.paste(c[1], (X, Y, X + 5, Y + 5))
        sides[i] = (tint[c][0] + 2.5) / WIDTH, (tint[c][1] + 2.5) / high
    red = 7 * 5, 7 * 5
    paint.paste((0x7C, 0x2A, 0x20, 255), (*red, 40, 40))
    return paint, glow, {k: (X / WIDTH, Y / high, w / WIDTH, h / high, n) for k, (X, Y, w, h, n) in at.items()}, sides, ((red[0] + 2.5) / WIDTH, (red[1] + 2.5) / high)


def dress(block, signs, centre, art):
    """The surface HangSign of the levels Near, Mid and Far. signs: the places hang.js gave, in world metres.
    COLOR: r how much of its light a sign gives, over 2.5; g a number of its own, for the rhythm of running lamps. UV2: width of one step on the sheet, number of steps."""
    signs = [s for s in signs if s["state"] != "empty"]
    files = [art / f"{block}_hang{g}{q}.png" for g in ("", "_glow") for q in ("", "_small")]
    if not signs:
        for f in files:
            f.unlink(missing_ok=True)
            f.with_name(f.name + ".import").unlink(missing_ok=True)
        return {}
    rows = drawn()
    paint, glow, at, sides, red = sheets({s["sign"] for s in signs}, rows)
    shine = {}                                                                  # mean light of a face
    for i in {s["sign"] for s in signs}:
        u, v, w, h, _ = at[i, "f"]
        a = np.asarray(glow.crop((round(u * glow.width), round(v * glow.height), round((u + w) * glow.width), round((v + h) * glow.height))), float) / 255
        shine[i] = max(1e-3, float((a ** 2.2 @ [0.2126, 0.7152, 0.0722]).mean()))
    small = lambda im: im.resize((im.width // 4, im.height // 4), Image.BOX)
    for f, im in zip(files, (paint, small(paint), glow, small(glow))):
        im.save(f, optimize=True)
        g = f.with_name(f.name + ".import")
        if not g.exists():
            g.write_text('[remap]\n\nimporter="texture"\ntype="CompressedTexture2D"\n\n[deps]\n\n[params]\n\ncompress/mode=2\nmipmaps/generate=true\ndetect_3d/compress_to=0\n')
    out = {"Near": [], "Mid": [], "Far": []}
    for n, s in enumerate(signs):
        r, k = rows[s["sign"]], s["k"]
        o, X, Z = np.array(s["corner"]) - centre, np.array(s["right"]), np.array(s["normal"])
        mid = o + X * s["w"] / 2 + [0, s["h"] / 2, 0]
        light = 0 if s["state"] == "dark" else PLASTIC / 2.5 if "side" in r else TUBES / 2.5 * min(1, 0.1 / shine[s["sign"]])      # a sign full of white tubes would drown its own letters
        colour, d = [light, (n * 0.618) % 1, 0, 1], s["d"]

        def tri(level, P, normal, uv, uv2=(0, 1)):
            out[level] += [[*p, *normal, *colour, *t, *uv2] for p, t in zip(P, uv)]

        def quad(level, w, h, z, x, normal, place):                            # x: to the right as one looks at this face
            u, v, a, b, steps = place
            c = [mid + x * (i * w / 2) + np.array([0, j * h / 2, 0]) + Z * z for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            t = [(u, v + b), (u + a, v + b), (u + a, v), (u, v)]
            tri(level, [c[i] for i in (0, 1, 2, 0, 2, 3)], normal, [t[i] for i in (0, 1, 2, 0, 2, 3)], (a, steps))
        front = at[s["sign"], "f"]
        for level in out:
            quad(level, r["fw"] * k, r["fh"] * k, d / 2 + 0.004, X, Z, front)
            quad(level, r["fw"] * k, r["fh"] * k, -d / 2 - 0.004, -X, -Z, at.get((s["sign"], "b"), front))

        def rim(level, loops, spot, least):
            for l in loops:
                p = shapely.Polygon(l)
                if len(l) < 4 or p.area < 0.002:
                    continue
                q = np.array(p.simplify(least).exterior.coords) * k
                if p.exterior.is_ccw is False:
                    q = q[::-1]
                for a, b in zip(q, q[1:]):
                    t = b - a
                    m = (X * t[1] - np.array([0, t[0], 0])) / np.hypot(*t)
                    A, C = mid + X * a[0] + [0, a[1], 0], mid + X * b[0] + [0, b[1], 0]
                    e = Z * d / 2
                    tri(level, [A + e, A - e, C - e, A + e, C - e, C + e], m, [spot] * 6)
        solid = [l for l in r["sides"]]
        rim("Near", solid, sides[s["sign"]], 0.012)
        rim("Near", r["letters"], red, 0.02)
        rim("Mid", solid, sides[s["sign"]], 0.08)
    done = {}
    for level, L in out.items():
        a = np.array(L, float)
        T = a[:, :3].reshape(-1, 3, 3)
        assert (np.einsum("ij,ij->i", np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), a[::3, 3:6]) > -1e-9).all(), f"{block}: a face of a sign looks the wrong way"
        done[level] = a[:, :3], a[:, 3:6], a[:, 6:10], a[:, 10:12], a[:, 12:]
    return done


def beside(blocks, round_, middle):
    """The signs that hang already in the blocks beside these: their plans, relative to `middle`. A block made later keeps clear of them."""
    out = []
    for block in set(round_) - set(blocks):
        f = RECORD / f"{block}.json"
        for s in json.loads(f.read_text()).get("signs", []) if f.exists() else []:
            c, r, n = (np.array(s[k])[[0, 2]] for k in ("corner", "right", "normal"))
            t = n * (s["d"] / 2 + 0.03)
            out.append(dict(id=s["sign"], y0=s["corner"][1] - 0.1, y1=s["corner"][1] + s["h"] + 0.1, q=[np.round(p - middle, 3).tolist() for p in (c - t, c + t, c + r * s["w"] + t, c + r * s["w"] - t)]))
    return out


if __name__ == "__main__":
    rows = stock()
    STOCK.write_text("[\n" + ",\n".join(json.dumps(r) for r in rows) + "\n]\n")
    print(len(rows), "signs to hang:", sum(r[5] for r in rows), "neon,", sum(1 - r[5] for r in rows), "lightboxes")
