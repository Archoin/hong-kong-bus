#!/usr/bin/env python3
"""Rule 22: the constructor fills the shop fronts, street windows, name boards and awnings it keeps. to_game.py calls furnish() for every block.

Which shop goes where: tools/city/windows/stores.py (and store_picks.json, a person's own choices). What it looks like: windows.py, panels.py, rooms.py.
A shop with several openings has one room behind all of them, and round a corner that room faces the main street: corner.py (owner, 2026-12-30). Doors and hanging signs stay marked places.

  assets/city/shops/<block>.json          what scripts/shop_rooms.gd needs to show the deep rooms close to the camera
  assets/city/shops/<block>_signs.png     every name board and awning edge, and a flat picture of every window; _small: the same at a quarter of the size, for far away
  assets/city/shops/rooms/                the rooms of shops with several openings, three pictures each
  assets/city/shops/windows/              the pictures of shops with one window. Blocks share them
  tools/source/city/shops/<block>.json    the shops: places, names, designs
A picture is drawn again only if its drawing has changed, so building a block twice changes no file.
"""
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent / "windows")]
import corner  # noqa: E402
import panels  # noqa: E402
import rooms  # noqa: E402
import stores  # noqa: E402
import windows as W  # noqa: E402

ART, RECORD, MADE = ROOT / "assets/city/shops", ROOT / "tools/source/city/shops", ROOT / "tools/source/city/shops/made.json"
LAYERS = ("back", "mid", "front")
SIGN, FLAT, WIDTH, GUTTER = 160, 40, 2048, 8                                     # dots in a metre of name board and of flat window; width of the sheet; empty dots round a picture, for the smaller copies
FRAME, METAL = 0.05, "#2f3438"
FACES = (((4, 5, 7, 6), (0, 0, 1)), ((1, 3, 7, 5), (1, 0, 0)), ((0, 4, 6, 2), (-1, 0, 0)), ((2, 6, 7, 3), (0, 1, 0)), ((0, 1, 5, 4), (0, -1, 0)))
FILLED = {0, 1, 4, 5}                                                           # rows of MARK in to_game.py: shop front, shop name, awning, street window


def linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def paint(c, dark=0.0):
    return linear([int(c[i:i + 2], 16) / 255 * (1 - dark) for i in (1, 3, 5)])


def light(im):
    """How light a picture is, 0 to 1. At night a mostly white room or board would glow over its own drawing, so the shaders turn it down."""
    c = linear(np.asarray(im.convert("RGB").resize((64, 32), Image.BOX), float) / 255)
    return max(float((c @ [0.2126, 0.7152, 0.0722]).mean()), 0.01)


def draw(jobs, made):
    """jobs: (path under assets/city/shops without .png, drawing, size). Draws those that are new or have changed."""
    todo = {}
    for name, svg, size in jobs:
        key = hashlib.sha1(f"{size}{svg}".encode()).hexdigest()[:16]
        if made.get(name) != key or not (ART / f"{name}.png").exists():
            todo.setdefault(size, {})[name] = svg, key
    for size, these in todo.items():
        W.draw_all([("game_" + n.replace("/", "_"), svg) for n, (svg, _) in these.items()], size, max(1, min(12, 12000 // size[1])))
    for these in todo.values():
        for n, (_, key) in these.items():
            f = W.OUT / f"game_{n.replace('/', '_')}.png"
            (ART / n).parent.mkdir(parents=True, exist_ok=True)
            Image.open(f).save(ART / f"{n}.png", optimize=True)
            f.unlink()
            made[n] = key
    return sum(map(len, todo.values()))


def picture(pic):
    """The drawings of a window picture that blocks share: <shop>_<version> or, for a tall panel, <shop>_<version>_p<joke>."""
    if "_p" in pic:
        k, g = pic.rsplit("_p", 1)
        k, v = k.rsplit("_", 1)
        return [(f"windows/{n}", x, (800, 896)) for n, x in panels.tall_jobs([(k, int(v))], (int(g),))]
    k, v = pic.rsplit("_", 1)
    return [(f"windows/{n}", x if x.startswith("<svg") else W.svg(W.defs() + x), (1600, 896)) for n, x in W.layers(k, int(v), W.make(k, int(v))[0])]


def look_in(pic, part, size):
    """The window from straight ahead, as one flat picture."""
    L = [Image.open(ART / f"{pic}_{l}.png").convert("RGBA") for l in LAYERS]
    im = L[0]
    for x in L[1:]:
        im = Image.alpha_composite(im, x.resize(im.size) if x.size != im.size else x)
    w, h = im.size
    return im.convert("RGB").resize(size, Image.LANCZOS, box=(part[0] * w, part[1] * h, min(w, (part[0] + part[2]) * w), min(h, (part[1] + part[3]) * h)))


def sheet(pictures):
    """Lays pictures on one sheet, in rows, the highest first. Returns it and the place of each: left, top, width, height, from 0 to 1."""
    x = y = high = 0
    at = {}
    for k in sorted(pictures, key=lambda k: (-pictures[k].size[1], k)):
        w, h = (n + 2 * GUTTER for n in pictures[k].size)
        if x + w > WIDTH:
            x, y, high = 0, y + high, 0
        at[k] = x, y
        x, high = x + w, max(high, h)
    tall = -(-(y + high) // 16) * 16
    out = Image.new("RGB", (WIDTH, tall))
    for k, (x, y) in at.items():
        im = np.pad(np.asarray(pictures[k]), ((GUTTER, GUTTER), (GUTTER, GUTTER), (0, 0)), "edge")      # the edge goes on into the gutter
        out.paste(Image.fromarray(im), (x, y))
    return out, {k: [(x + GUTTER) / WIDTH, (y + GUTTER) / tall, pictures[k].size[0] / WIDTH, pictures[k].size[1] / tall] for k, (x, y) in at.items()}


class Body:
    """Triangles for one surface of the block, as to_game.py writes them."""

    def __init__(self):
        self.rows = []

    def quad(self, corners, normal, colour, uv=((0, 0),) * 4):
        self.rows += [[*corners[i], *normal, *colour, *uv[i], 0, 0] for i in (0, 1, 2, 0, 2, 3)]

    def done(self):
        a = np.array(self.rows, float).reshape(-1, 14)
        return a[:, :3], a[:, 3:6], a[:, 6:10], a[:, 10:12], a[:, 12:]


class Place:
    """A flat piece of wall: x along it, y up, z out into the street."""

    def __init__(self, s, centre):
        self.o, self.B = np.array(s["corner"]) - centre, np.array([s["right"], [0, 1, 0], s["normal"]], float)

    def at(self, x, y, z):
        return self.o + np.array([x, y, z]) @ self.B

    def plank(self, body, x0, y0, x1, y1, z0, z1, c, faces=FACES):
        P = [self.at(x1 if i & 1 else x0, y1 if i & 2 else y0, z1 if i & 4 else z0) for i in range(8)]
        for f, n in faces:
            body.quad([P[i] for i in f], np.array(n, float) @ self.B, [*c, 1])

    def picture(self, body, x, y, w, h, z, colour, uv):
        u, v, a, b = uv
        body.quad([self.at(x, y, z), self.at(x + w, y, z), self.at(x + w, y + h, z), self.at(x, y + h, z)], self.B[2], colour, [(u, v + b), (u + a, v + b), (u + a, v), (u, v)])


def standing(c, centre):
    """The room of a corner shop for scripts/shop_rooms.gd: where it stands in the block, where its boards end, its outer walls and the openings in them, measured down from the ceiling."""
    X, Y, w, h = c["box"]
    o = np.array(c["o"]) - centre + [0, Y, 0]
    wall = lambda q: [*q["a"], *q["b"], *([q["hole"][0], q["hole"][1], Y - q["hole"][3], Y - q["hole"][2]] if q["hole"] else [-1 if q["back"] else 0, 0, -1, 0])]
    return dict(o=np.round(o, 3).tolist(), right=c["right"], normal=c["normal"], left=round(X, 3), ends=np.round(c["ends"], 3).tolist(), walls=[np.round(wall(q), 3).tolist() for q in c["walls"]])


def furnish(block, slots, centre):
    """slots: the places the constructor kept in this block, in world metres. Returns the surfaces of the levels Near and Mid."""
    ART.mkdir(parents=True, exist_ok=True)
    RECORD.mkdir(parents=True, exist_ok=True)
    made = json.loads(MADE.read_text()) if MADE.exists() else {}
    if not any(q["kind"] in ("shopfronts", "street windows") for q in slots):
        return {}
    plan = stores.plan(block, slots)
    jobs, depth = [], {}
    for shop in plan["stores"]:
        W_ = W.WIN[shop["design"]]
        if rooms.several(shop):
            name = f"rooms/{block}_{shop['sections'][0]['n']}"
            jobs += [(n, x, tuple(shop["size"])) for n, x in (corner.furnish_corner if corner.is_corner(shop) else rooms.furnish)(shop, name)]
        else:
            for p in (p for s in shop["sections"] for p in s["panes"]):
                jobs += picture(p["pic"])
                p["pic"] = "windows/" + p["pic"]
                p["depth"] = [round(d * W.DEEP * p["room"][1] / 2.52, 3) for d in W_["depth"]]
    n = draw(jobs, made)
    wide, edges = stores.board_jobs(plan)
    boards = {k: (x, s) for J, s in ((wide, (1024, 256)), (edges, (2048, 160))) for k, x in J}
    hung = {kind: sum(q["kind"] == kind for q in slots) for kind in ("shop name", "awnings")}
    assert hung == {"shop name": len(wide), "awnings": len(edges)}, f"{block}: a name board or awning belongs to no shop: {hung}, {len(wide)}, {len(edges)}"

    # the sheet of boards and flat windows
    key = hashlib.sha1(json.dumps([SIGN, FLAT, GUTTER, boards, plan["stores"], {n: made[n] for n, *_ in jobs}], sort_keys=True).encode()).hexdigest()[:16]
    sizes = {s[k]["pic"]: (s[k]["w"], s[k]["h"]) for t in plan["stores"] for s in t["sections"] for k in ("board", "awning") if k in s}
    old = json.loads((ART / f"{block}.json").read_text()) if (ART / f"{block}.json").exists() else {}
    if old.get("key") != key or not all((ART / f"{block}_{x}.png").exists() for x in ("signs", "small")):
        for size in ((1024, 256), (2048, 160)):
            W.draw_all([(k, x) for k, (x, s) in boards.items() if s == size], size, 12)
        dots = lambda m, d: max(4, round(m * d))
        P = {k: Image.open(W.OUT / f"{k}.png").convert("RGB").resize((dots(w, SIGN), dots(h, SIGN)), Image.LANCZOS) for k, (w, h) in sizes.items()}
        glow = {k: light(im) for k, im in P.items()}
        with ThreadPoolExecutor(6) as pool:
            panes = [(f"{s['n']}.{i}", p, s, t.get("corner")) for t in plan["stores"] for s in t["sections"] for i, p in enumerate(s["panes"])]

            def flat(x):
                _, p, s, c = x
                size = dots(p["w"], FLAT), dots(p["h"], FLAT)
                return corner.from_afar(c, s, size, ART) if c else look_in(p["pic"], p["part"], size)
            P |= dict(zip((x[0] for x in panes), pool.map(flat, panes)))
        im, at = sheet(P)
        im.save(ART / f"{block}_signs.png", optimize=True)
        im.resize((im.width // 4, im.height // 4), Image.BOX).save(ART / f"{block}_small.png", optimize=True)
    else:
        at, glow = old["at"], old["glow"]

    # the shapes: a plate in the colour of the shop, a frame round every pane, the boards
    metal, near, mid, sign, show = paint(METAL), Body(), Body(), Body(), []
    for t in plan["stores"]:
        skin, look = paint(t["bg"], 0.25), W.WIN[t["design"]]
        first = t["sections"][0]["panes"][0]
        dim = 0.8 * min(1, (0.24 / light(Image.open(ART / f"{first['pic']}_back.png"))) ** 0.6)
        by = {}
        for s in t["sections"]:
            q = Place(s, centre)
            q.plank(near, 0, 0, s["w"], s["h"], 0, 0.03, skin)
            q.plank(mid, 0, 0, s["w"], s["h"], 0, 0.03, skin, FACES[:1])
            for i, p in enumerate(s["panes"]):
                x, y, w, h = p["x"], p["y"], p["w"], p["h"]
                for a in ((x - FRAME, y - FRAME, x + w + FRAME, y), (x - FRAME, y + h, x + w + FRAME, y + h + FRAME), (x - FRAME, y, x, y + h), (x + w, y, x + w + FRAME, y + h)):
                    q.plank(near, *a, 0.03, 0.10, metal)
                uv = at[f"{s['n']}.{i}"]
                q.picture(sign, x, y, w, h, 0.045, [dim, 1, 0, 1], uv)
                by.setdefault(p["pic"], (p, []))[1].append(dict(at=np.round(q.at(x, y, 0.05), 3).tolist(), right=s["right"], w=round(w, 3), h=round(h, 3), part=np.round(p["part"], 5).tolist(), flat=np.round(uv, 6).tolist()))
            for k in ("board", "awning"):
                if k in s:
                    f = s[k]["pic"]
                    Place(s[k], centre).picture(sign, 0, 0, s[k]["w"], s[k]["h"], 0, [0.9 * min(1, (0.3 / glow[f]) ** 0.6), 0, 0, 1], at[f])
        show += [dict(pic=pic, win=np.round(p["room"], 3).tolist(), depth=p["depth"], sway=list(look["sway"]), side=look["side"], dim=round(dim, 3), panes=P_, **({"corner": standing(t["corner"], centre)} if "corner" in t else {})) for pic, (p, P_) in by.items()]
    (ART / f"{block}.json").write_text(json.dumps(dict(block=block, key=key, rooms=show, at=at, glow=glow), separators=(",", ":")) + "\n")
    for t in plan["stores"]:                                                        # where a board was drawn is no fact about the shop
        for s in t["sections"]:
            for k in ("board", "awning"):
                s.get(k, {}).pop("pic", None)
    (RECORD / f"{block}.json").write_text(json.dumps(plan, ensure_ascii=False, separators=(",", ":")) + "\n")
    # rooms of shops that are gone
    keep = {n for n, *_ in jobs}
    for f in ART.glob(f"rooms/{block}_*.png"):
        if f"rooms/{f.stem}" not in keep and f.stem[len(block) + 1:].split("_")[0].isdigit():
            f.unlink()
            f.with_name(f.name + ".import").unlink(missing_ok=True)
            made.pop(f"rooms/{f.stem}", None)
    for x in ("day", "night"):
        a, b = W.OUT / f"mirror_{x}.png", ART / f"mirror_{x}.png"                       # the other side of the street, for the glass: windows.gd, mirror
        if a.exists() and (not b.exists() or a.read_bytes() != b.read_bytes()):
            b.write_bytes(a.read_bytes())
    MADE.write_text(json.dumps(dict(sorted(made.items())), indent=0) + "\n")
    print(f"{block}: {len(plan['stores'])} shops in {sum(len(t['sections']) for t in plan['stores'])} places, {sum('room' in t for t in plan['stores'])} with a room of their own, {n} pictures drawn", flush=True)
    return {"Near": {"RoomWall": near.done(), "RoomSign": sign.done()}, "Mid": {"RoomWall": mid.done(), "RoomSign": sign.done()}}
