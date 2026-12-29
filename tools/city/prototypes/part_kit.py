#!/usr/bin/env python3
"""The parts a Hong Kong building is put together from, and the ledger that knows which triangle belongs to which part.

Nothing can be drawn without a name: Ledger refuses a triangle outside a part. Every part has a kind (KINDS: name, Chinese name, what it is),
a building and a source:
  survey       measured in the Lands Department survey model (read_parts.py, fit_parametric.py)
  photo model  seen on the Lands Department model with photos and written down (tools/source/city/parametric, parts, marks)
  rule         follows from another part or from how such buildings are built; not seen on this building
build_parts.py puts the parts on the buildings.
"""
import math
from contextlib import contextmanager

import numpy as np
import shapely
from shapely.geometry import LineString

import build_v4_lod_pilot as P
import fit_parametric as F

UP = P.Y_AXIS
rgb = P.hex_to_rgb_lin

# kind: (name, Chinese, group, what it is and why it is there)
KINDS = {
    "wall": ("Outer wall", "外牆", "body", "The plain wall between openings, on the outline cut from the survey."),
    "street wall": ("Street-storey wall", "地舖牆身", "body", "The wall of the shop storey, straight on the surveyed outline, down into the pavement."),
    "column": ("Column", "柱", "body", "A free-standing column that carries the floors above the pavement, a terrace or an arcade."),
    "overhang": ("Overhanging floor", "懸挑樓層", "body", "Floors that stand out over the pavement above the shops."),
    "soffit": ("Underside", "樓底", "body", "The underside of an overhanging floor, seen from the street."),
    "ledge top": ("Ledge top", "平台面", "body", "The top of a storey that is wider than the one above it."),
    "floor line": ("Floor line", "樓層線", "body", "A thin line or slab edge that shows a floor on a plain wall."),
    "sloping front": ("Sloping front", "斜立面", "body", "Upper floors leaning back, from the old rule that kept daylight in the street."),
    "fin": ("Fin", "豎向遮板", "body", "An upright fin or narrow pier standing out from the wall."),
    "bay window": ("Bay window", "窗台", "body", "A window built out from the wall, with its own sides, top and underside."),
    "balcony": ("Balcony", "露台", "body", "A slab standing out from the wall with a railing or parapet."),
    "window": ("Window", "窗", "openings", "An opening in the wall with its reveal, frame, bars and glass."),
    "curtain wall": ("Glazed front", "玻璃幕牆", "openings", "A whole storey of glass between floor bands."),
    "balcony door": ("Balcony opening", "露台門", "openings", "Glazed doors set back behind a balcony."),
    "open casement": ("Open casement", "打開的窗扇", "openings", "One sash of a window standing open."),
    "roof door": ("Roof door", "天台門", "openings", "The door from the stair house to the roof."),
    "ribbed cladding": ("Ribbed metal cladding", "條紋金屬板", "trim", "Upright metal ribs over a wall that needs no windows: car park, plant or stairs behind."),
    "louvre": ("Louvres", "百葉", "trim", "Slats that let air into plant rooms and shops and keep rain out."),
    "grooved cladding": ("Grooved cladding", "橫紋飾面板", "trim", "Panels with level grooves, on the edge of the deep slab that carries a tower or on the wall below it."),
    "sill": ("Window sill", "窗台板", "trim", "The small slab under a window that throws rain off the wall."),
    "hood": ("Window hood", "窗簷", "trim", "A thin concrete slab over a row of windows, against rain and sun."),
    "spandrel": ("Spandrel panel", "窗間牆板", "trim", "A coloured panel between the windows of two storeys."),
    "air conditioner": ("Window air conditioner", "窗口式冷氣機", "added by owners", "A box unit in or under a window, on two steel arms."),
    "condenser": ("Split-unit condenser", "分體式冷氣機室外機", "added by owners", "The outdoor half of a split air conditioner on a steel frame."),
    "sheet awning": ("Metal rain awning", "鐵皮簷篷", "added by owners", "A sloping metal sheet over a window or shop, on steel arms: the usual rain shelter."),
    "rack": ("Drying and flower rack", "花架", "added by owners", "A steel cage outside a window for plants and drying."),
    "ledge": ("Floor ledge", "窗台飾線", "trim", "A thin line of concrete along the front, under or over a row of windows."),
    "flower pot": ("Plant in a pot", "盆栽", "added by owners", "A potted plant, with or without flowers, standing in a rack."),
    "washing": ("Washing", "晾曬衣物", "added by owners", "Clothes on poles outside a window."),
    "drain pipe": ("Drain pipe", "渠管", "services", "A soil, waste or rain pipe down the wall, with a collar at every floor."),
    "canopy": ("Concrete canopy", "混凝土簷篷", "street", "A slab standing out over the pavement above the shops; shelters people from rain."),
    "canvas awning": ("Shop awning", "帳篷", "street", "The cloth awning of a shop with a front flap (its flap is a place for a name)."),
    "shop pier": ("Shop pier", "舖位柱", "street", "The strip of wall between two shops, standing out a little."),
    "door surround": ("Stair door surround", "樓梯口門框", "street", "The frame round the street door to the stairs of the flats."),
    "sign box": ("Signboard box", "招牌箱", "signs", "The flat box behind a name or sign, with a slot for the game's own artwork on its face."),
    "sign frame": ("Steel sign frame", "招牌鋼架", "signs", "Open steelwork on the front that carries, or once carried, a big sign."),
    "hanging sign": ("Hanging sign", "懸臂招牌", "signs", "A sign standing out over the street, with its steel arms."),
    "slot": ("Slot for artwork", "招牌／店面位置", "signs", "The measured place of a shop front, name, sign, ad, door or awning flap; replaced by the game's fictional ones."),
    "roof": ("Roof", "天台", "roof", "A flat roof."),
    "terrace": ("Terrace", "平台", "roof", "The roof of a lower part, beside the floors above it."),
    "parapet": ("Parapet", "女兒牆", "roof", "The low wall round a roof."),
    "coping": ("Coping", "壓頂", "roof", "The stone strip on top of a parapet."),
    "railing": ("Roof railing", "欄杆", "roof", "A steel railing round a roof."),
    "roof house": ("Stair house or roof hut", "梯屋／天台屋", "roof", "What stands on the roof: the head of the stairs, lift machine rooms, huts."),
    "sheet roof": ("Sheet roof", "鐵皮屋頂", "roof", "A sloping metal sheet over part of a roof."),
    "water tank": ("Water tank", "水箱", "roof", "A tank for flushing or drinking water."),
    "solar panel": ("Solar panel", "太陽能板", "roof", "Photovoltaic panels on a tilted steel frame on a flat roof."),
    "satellite dish": ("Satellite dish", "碟形天線", "roof", "A dish aerial on its stand."),
    "planting": ("Planting on a terrace edge", "平台綠化", "other", "Shrubs in a trough along the edge of a terrace or a planted opening."),
    "pergola": ("Pergola and planting", "花棚", "other", "A garden shelter with climbing plants."),
    "paving": ("Pavement at the front", "行人路", "other", "Paving in front of a shop front that was straightened."),
}
WHITE, BRONZE, ALU, STEEL, DARK = (rgb(c) for c in ("#d2d4d2", "#5a5048", "#a3a6a7", "#8d9092", "#34383c"))
PVC, IRON, GREY = (rgb(c) for c in ("#a9aaa5", "#6f6a63", "#8f918e"))
CLOTH = [rgb(c) for c in ("#d8d5cc", "#3f5f86", "#9a3f3f", "#c9b27a", "#5d7f6a", "#2f3338", "#b98aa0", "#e2e0da")]


WALLS = ("wall", "roof house", "sloping front")
SIDES = {"N": "North", "E": "East", "S": "South", "W": "West"}


SHOP = ("shopfronts", "doors", "garage", "shop name", "awnings")               # slots that belong to a shop, however high they reach


def family(parts, floors):
    """Every part's place in its building: building / front / floor / bay / part / part of that part. Each part gets "in" (the branch it hangs on) or "of"
    (the part it belongs to), and "path". Returns the branches [{id, kind, name, parent}].
    A front is one of the four sides. Floors are the storeys the fronts were cut into: the street storey, then 1, 2, 3 ... Bays are the columns of openings
    of a front, counted from the left as one stands before it; in the street storey they are the shops. What runs over several floors hangs on its front."""
    nodes, columns, done, busy = {}, {}, set(), set()

    def node(path, kind, name, parent):
        nodes.setdefault(path, {"id": path, "kind": kind, "name": name, "parent": parent})
        return path

    def floor_of(p):
        y0, y1 = p["box"][0][1], p["box"][1][1]
        st = next((f for f in floors.get(p["building"], []) if f[0] <= (y0 + y1) / 2 < f[1]), None)
        if KINDS[p["kind"]][2] == "roof":
            return "roof"
        if p["kind"] in WALLS or st is None:
            return None
        if p.get("artwork") in SHOP:
            return "street"
        return st[2] if y0 > st[0] - 0.3 and y1 < st[1] + 0.3 or y1 - y0 < 1.5 * min(st[1] - st[0], 4) else None

    row = lambda p: (p["building"], p.get("side"), p.get("floor") == "street")
    for p in parts:
        if "of" not in p and (f := floor_of(p)) is not None:
            p["floor"] = f
        opening = p.get("artwork") in ("shopfronts", "doors", "garage") if p.get("floor") == "street" else KINDS[p["kind"]][2] == "openings" or p["kind"] in ("balcony", "bay window")
        if "of" not in p and "at" in p and p.get("floor") != "roof" and opening:
            columns.setdefault(row(p), []).append(sum(p["at"]) / 2)
    for k, v in columns.items():
        out = [[]]
        for x in sorted(v):
            if out[-1] and x - np.mean(out[-1]) > 0.7:
                out.append([])
            out[-1].append(x)
        columns[k] = np.array([np.mean(q) for q in out])

    def place(i):
        p = parts[i]
        if i in done:
            return
        assert i not in busy, f"part {i} belongs to itself"
        busy.add(i)
        at = node(p["building"], "building", p["building"], None)
        if "of" in p:
            place(p["of"])
            q = parts[p["of"]]
            assert q["building"] == p["building"], "a part of another building"
            for k in ("side", "floor", "bay"):
                p.pop(k, None)
                if k in q:
                    p[k] = q[k]
            p["path"] = f"{q['path']}/{p['kind']}"
        else:
            if p.get("floor") == "roof":
                p.pop("side", None)
            if "side" in p:
                at = node(f"{at}/{p['side']}", "front", f"{SIDES[p['side']]} front", at)
            if "floor" in p:
                f = p["floor"]
                at = node(f"{at}/{f}", "floor", {"street": "Street floor", "roof": "Roofs and terraces"}.get(f, f"Floor {f}"), at)
                c = columns.get(row(p), np.zeros(0)) if "at" in p and f != "roof" else np.zeros(0)
                off = np.abs(c - sum(p["at"]) / 2) if len(c) else c
                if len(c) and off.min() < 1.2 and ((c > p["at"][0]) & (c < p["at"][1])).sum() < 2:      # what runs over several bays hangs on its floor
                    p["bay"] = int(off.argmin()) + 1
                    at = node(f"{at}/{p['bay']}", "bay", f"{'Shop place' if f == 'street' else 'Bay'} {p['bay']}", at)
            p["in"], p["path"] = at, f"{at}/{p['kind']}"
        done.add(i)
    for i in range(len(parts)):
        place(i)
    for p in parts:
        p.pop("at", None)
    return list(nodes.values())


def pick(parts, what, building=None):
    """The parts at an address: front / floor / bay / part [/ part of that part], * for any. "*/3/*/window" = every third-floor window."""
    want, out = what.split("/"), []
    for p in parts:
        above = [k for k in ("side", "floor", "bay") if k in p]
        have = [p.get("side"), p.get("floor"), p.get("bay"), *p["path"].split("/")[1 + len(above):]]
        if (building is None or p["building"] == building) and len(have) == len(want) and all(w == "*" or str(h) == w for w, h in zip(want, have)):
            out.append(p)
    return out


class Ledger(P.MeshBuilder):
    def __init__(self, mats):
        super().__init__(mats)
        self.parts, self.stack, self.own = [], [], {m: [] for m in self.mat_names}
        self.side, self.floors, self.rulers = None, {}, {}                      # the front being built; {building: [(y0, y1, "street", 1, 2, ... or "roof")]}; {building: ({side: direction}, {side: zero})}

    def new(self, kind, building, source, **more):
        """A new part. It is the child of the part that is being made (an air conditioner of its window), or stands on that wall."""
        assert kind in KINDS, kind
        assert source in ("survey", "photo model", "rule"), source
        up = self.stack[-1] if self.stack and self.parts[self.stack[-1]]["building"] == building else None
        tie = {} if up is None else {"wall" if self.parts[up]["kind"] in WALLS else "of": up}
        side = self.side or (self.parts[up].get("side") if up is not None else None)
        self.parts.append({"kind": kind, "building": building, "source": source, **({"side": side} if side else {}), **tie, **more})
        return len(self.parts) - 1

    def span(self, building, side, *points):
        """From where to where these points reach along a front, in metres from its left end; the same ruler as Wall.left."""
        right, zero = self.rulers[building]
        u = [float(np.asarray(q, float)[[0, -1]] @ right[side] - zero[side]) for q in points]
        return min(u), max(u)

    @contextmanager
    def within(self, k):
        self.stack.append(k)
        try:
            yield k
        finally:
            self.stack.pop()

    def part(self, kind, source, building=None, **more):
        return self.within(self.new(kind, building or self.parts[self.stack[-1]]["building"], source, **more))

    def _count(self, mat, before):
        n = (len(self.prims[mat]["idx"]) - before) // 3
        if n:
            assert self.stack, f"a triangle of {mat} without a name"
            self.own[mat] += [self.stack[-1]] * n

    def add_tri(self, mat, *a, **k):
        n = len(self.prims[mat]["idx"])
        super().add_tri(mat, *a, **k)
        self._count(mat, n)

    def add_quad(self, mat, p0, p1, p2, p3, c, normal=None):
        """c: one colour, or four, one for each corner."""
        pr = self.prims[mat]
        n, m = len(pr["idx"]), len(pr["pos"])
        four = np.ndim(c) == 2
        super().add_quad(mat, p0, p1, p2, p3, c[0] if four else c, normal)
        if four and len(pr["pos"]) > m:
            turned = not np.allclose(pr["pos"][m + 1], np.asarray(p1, np.float32))
            for i, q in enumerate((c[0], c[3], c[2], c[1]) if turned else c):
                pr["col"][m + i] = (*map(float, q), 1.0)
        self._count(mat, n)

    def sheet(self, mat, p0, p1, p2, p3, c, under=None):
        """A thin sheet seen from both sides. Its two faces are 8 mm apart: in one and the same place they would flicker through each other."""
        n = np.cross(np.subtract(p1, p0), np.subtract(p2, p0))
        e = n / max(np.linalg.norm(n), 1e-9) * 0.008
        self.add_quad(mat, p0, p1, p2, p3, c, n)
        self.add_quad(mat, *(np.asarray(p, float) - e for p in (p0, p1, p2, p3)), under if under is not None else P.tint(c, 0.75), -n)

    def bar(self, mat, p, q, t, c):
        """A bar from p to q: square, or three-sided with its flat side up where it is thinner than 6 cm and nobody can tell."""
        p, q = np.asarray(p, float), np.asarray(q, float)
        d = q - p
        d = d / max(np.linalg.norm(d), 1e-9)
        s = np.cross(d, UP if abs(d[1]) < 0.9 else (1, 0, 0))
        s = s / np.linalg.norm(s) * t / 2
        v = np.cross(s, d)
        k = [s + v, s - v, -s - v, -s + v] if t >= 0.06 else [s + v, -v, v - s]
        for i in range(len(k)):
            a, b = k[i], k[(i + 1) % len(k)]
            self.add_quad(mat, p + a, p + b, q + b, q + a, c, a + b)

    def tube(self, mat, p, q, r, c, seg=6):
        p, q = np.asarray(p, float), np.asarray(q, float)
        d = (q - p) / max(np.linalg.norm(q - p), 1e-9)
        s = np.cross(d, UP if abs(d[1]) < 0.9 else (1, 0, 0))
        s = s / np.linalg.norm(s)
        v = np.cross(d, s)
        k = [s * math.cos(a) + v * math.sin(a) for a in np.arange(seg) * 2 * math.pi / seg]
        for i in range(seg):
            a, b = k[i], k[(i + 1) % seg]
            self.add_quad(mat, p + a * r, p + b * r, q + b * r, q + a * r, c, a + b)
        for i in range(1, seg - 1):
            self.add_tri(mat, q + k[0] * r, q + k[i] * r, q + k[i + 1] * r, c, d)


# ---------------------------------------------------------------- things on walls: at(u, y, d) gives a point from a place along the wall, a height, a depth
def bracket(mb, at, u, y, d0, d1, drop, t=0.03, c=STEEL):
    """A triangle of steel: an arm out from the wall at height y, and a strut from near its end back down to the wall."""
    mb.bar("V4Frame", at(u, y, d0), at(u, y, d1), t, c)
    mb.bar("V4Frame", at(u, y - drop, d0), at(u, y - t * 0.6, d0 + 0.85 * (d1 - d0)), t, c)


def corrugated(mb, at, u0, u1, y0, y1, d0, d1, c, arms=True, wall=0.0, hood=None):
    """A wavy sheet from (y1, d0) at the wall to (y0, d1) at its front edge, on triangular brackets under it (Commons 09.jpg: a front in Hong Kong, 2013).
    hood: the depth of the window hood it is fixed on; the brackets then hang from the hood."""
    n = max(2, round((u1 - u0) / 0.24))
    m = np.cross(at(u1, y0, d1) - at(u0, y0, d1), at(u1, y1, d0) - at(u0, y0, d1))
    m = m / np.linalg.norm(m) * np.sign(m[1] or 1)
    wave, back = m * 0.028, m * -0.014
    edge = [(at(u0 + (u1 - u0) * i / (2 * n), y0, d1) + wave * (i % 2), at(u0 + (u1 - u0) * i / (2 * n), y1, d0) + wave * (i % 2)) for i in range(2 * n + 1)]
    for i, ((a, b), (e, f)) in enumerate(zip(edge, edge[1:])):
        k = np.cross(e - a, b - a)
        mb.add_quad("V4Awning", a, e, f, b, P.tint(c, 1.04 if i % 2 else 0.86), k * np.sign(k @ m))
    q = [at(u0, y0, d1) + back, at(u1, y0, d1) + back, at(u1, y1, d0) + back, at(u0, y1, d0) + back]
    mb.add_quad("V4Awning", *q, P.tint(c, 0.6), -m)
    out = at(0, 0, 1) - at(0, 0, 0)
    for i in range(0, 2 * n, 2):                                               # the wavy front edge
        mb.add_tri("V4Awning", edge[i][0], edge[i + 1][0], edge[i + 2][0], P.tint(c, 0.7), out)
    mb.add_quad("V4Awning", q[0], q[1], edge[-1][0], edge[0][0], P.tint(c, 0.7), out)
    side = at(1, 0, 0) - at(0, 0, 0)
    mb.add_quad("V4Awning", q[0], q[3], edge[0][1], edge[0][0], P.tint(c, 0.7), -side)
    mb.add_quad("V4Awning", q[1], q[2], edge[-1][1], edge[-1][0], P.tint(c, 0.7), side)
    if arms:
        k = max(2, round((u1 - u0) / 1.6) + 1)
        for i in range(k):
            u = u0 + 0.08 + (u1 - u0 - 0.16) * i / (k - 1)
            if hood:                                                           # a bar bolted to the front of the hood, under the sheet
                mb.bar("V4Frame", at(u, y1 - 0.11, hood + 0.002), at(u, y0 - 0.04, d1 - 0.05), 0.03, STEEL)
            else:
                p, q_ = at(u, y1 - 0.045, max(d0, wall)), at(u, y0 - 0.035, d1 - 0.03)
                mb.bar("V4Frame", p, q_, 0.03, STEEL)
                mb.bar("V4Frame", at(u, y0 - min(0.3, 0.6 * (d1 - wall)), wall), p + (q_ - p) * 0.8 - UP * 0.015, 0.03, STEEL)


FLOWERS = [rgb(c) for c in ("#d8345f", "#e8892b", "#f0c83a", "#f2eee6", "#b14aa8")]
POTS = [rgb(c) for c in ("#a8593a", "#9c4f34", "#b8694a", "#7d4632")]


def pot(mb, c, r, h, tall, chance):
    """A plant in a pot: a round pot, wider at its rim, a leafy crown, and on most of them some flowers. c: the middle of its foot."""
    k = 5
    ring = lambda y, q, t=0.0: [c + UP * y + np.array([math.cos(a), 0, math.sin(a)]) * q for a in (np.arange(k) + t) * 2 * math.pi / k]
    clay = POTS[int(chance("clay") * 3.99)]
    lo, hi = ring(0, r * 0.68), ring(h, r)
    for i in range(k):
        mb.add_quad("V4Trim", lo[i], lo[(i + 1) % k], hi[(i + 1) % k], hi[i], clay, (lo[i] + lo[(i + 1) % k]) / 2 - c)
    foot, w = c + UP * (h - 0.015), min(0.13, r * (1.1 + 0.35 * chance("wide")))
    if chance("sort") < 0.4:                                                   # long leaves in a tuft
        n, spots = 7, []
        for i in range(n):
            a = (i + 0.6 * chance("turn", i)) * 2 * math.pi / n
            out, across = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)]) * 0.022
            up = tall * (1.0 - 0.35 * (i % 3) / 2)
            knee, tip = foot + UP * up * 0.75 + out * w * 0.45, foot + UP * up * (1.0 - 0.25 * chance("bend", i)) + out * w
            if i % 3 == 0:
                spots.append(tip)                                              # a flower at the end of every third leaf
            leaf = tuple(np.array(LEAF[int(chance("leaf", i) * 3.99)]) * (0.9 + 0.35 * chance("light", i)))
            for f in (1, -1):
                m = np.cross(across, knee - foot) * f
                mb.add_quad("V4Trim", foot - across, foot + across, knee + across, knee - across, leaf, m)
                mb.add_tri("V4Trim", knee - across, knee + across, tip, leaf, m)
    else:                                                                      # a round shrub of uneven tufts
        crown = c + UP * (h + tall * 0.5)
        rings = [[crown + np.array([math.cos(a) * w * q * (0.8 + 0.45 * chance("r", l, i)), tall * (e + 0.16 * (chance("y", l, i) - 0.5)), math.sin(a) * w * q * (0.8 + 0.45 * chance("q", l, i))])
                  for i, a in enumerate((np.arange(6) + 0.5 * l) * math.pi / 3)] for l, (e, q) in enumerate(((-0.28, 0.85), (0.06, 1.0), (0.34, 0.66)))]
        top = crown + UP * tall * 0.5
        def leafy(a, b, e, k):
            t = np.array(LEAF[int(chance("leaf", k) * 3.99)]) * (0.75 + 0.55 * chance("light", k))
            mb.add_tri("V4Trim", a, b, e, tuple(t), (a + b + e) / 3 - crown)
        for i in range(6):
            q = (i + 1) % 6
            leafy(foot, rings[0][i], rings[0][q], i)
            for l in (0, 1):
                leafy(rings[l][i], rings[l][q], rings[l + 1][i], 10 + 12 * l + i)
                leafy(rings[l][q], rings[l + 1][i], rings[l + 1][q], 40 + 12 * l + i)
            leafy(rings[2][i], rings[2][q], top, 70 + i)
        spots = [(rings[l][i] - crown) * 1.0 + crown for l, i in ((1, 0), (2, 2), (1, 3), (2, 5), (1, 5), (2, 0))]
    if chance("bloom") < 0.7:
        tone = FLOWERS[int(chance("tone") * 4.99)]
        for i, p in enumerate(spots):                                          # each a small pyramid with its point outwards
            o = p - (c + UP * (h + tall * 0.4))
            o = o / np.linalg.norm(o)
            x = np.cross(o, UP if abs(o[1]) < 0.95 else np.array([1.0, 0, 0]))
            x = x / np.linalg.norm(x)
            y = np.cross(x, o)
            f = [p + (x * math.cos(t + i) + y * math.sin(t + i)) * 0.034 for t in np.arange(4) * math.pi / 2]
            for j in range(4):
                mb.add_tri("V4Trim", f[j], f[(j + 1) % 4], p + o * 0.03, tuple(np.array(tone) * (1.0 if j % 2 else 0.82)), (f[j] + f[(j + 1) % 4]) / 2 - p + o * 0.02)


def wall_unit(w, u, y, wide=0.62, high=0.42, d=0.36, d0=0.0, brackets=True):
    """A window air conditioner: the box, its dark grille, and two triangular brackets under it (Commons 00, 09.jpg)."""
    w.mb.add_ac_unit(w.o, w.u, w.n, w.up, u, y, d0, w=wide, h=high, d=d, bracket=False, lod=0)
    if brackets:
        for q in (u + 0.1, u + wide - 0.1):
            bracket(w.mb, w.at, q, y - 0.015, 0.0, d * 0.95, 0.26)


def rack(mb, at, u0, u1, y, d, c, high=0.42):
    """A steel cage: rails, uprights and a slatted bottom."""
    for h in (0.0, high * 0.55, high):
        mb.bar("V4Frame", at(u0, y + h, d), at(u1, y + h, d), 0.022, c)
        for u in (u0, u1):
            mb.bar("V4Frame", at(u, y + h, 0), at(u, y + h, d), 0.022, c)
    n = max(2, round((u1 - u0) / 0.2))
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / n
        mb.bar("V4Frame", at(u, y, d), at(u, y + high, d), 0.016, c)
    for k in (0.33, 0.66):
        mb.bar("V4Frame", at(u0, y, d * k), at(u1, y, d * k), 0.022, c)


def washing(mb, at, u0, u1, y, d, chance):
    """A pole on two arms with clothes on it."""
    for u in (u0 + 0.05, u1 - 0.05):
        mb.bar("V4Frame", at(u, y - 0.58, 0), at(u, y, d), 0.022, STEEL)       # from under the sill
    mb.bar("V4Frame", at(u0 - 0.1, y, d), at(u1 + 0.1, y, d), 0.026, STEEL)
    u, k = u0 + 0.05, 0
    while u < u1 - 0.3:
        w, h = 0.3 + 0.28 * chance("w", k), 0.42 + 0.4 * chance("h", k)
        if chance("gap", k) > 0.2:
            c = CLOTH[int(chance("c", k) * 7.99)]
            mb.sheet("V4Awning", at(u, y - h, d + 0.02), at(u + w, y - h, d + 0.02), at(u + w, y - 0.01, d), at(u, y - 0.01, d), c)
        u, k = u + w + 0.06, k + 1


def condenser(mb, o, u, n, u0, y0, w=0.82, h=0.6, d=0.3):
    """The outdoor unit of a split air conditioner on two brackets, with its fan."""
    box = lambda *a: mb.add_box(a[0], o, u, n, UP, *a[1:])
    box("V4AC", u0, u0 + w, y0, y0 + h, 0.1, 0.1 + d, rgb("#dcdad2"))
    for k in (0.12, w - 0.16):
        bracket(mb, lambda q, y, e: o + u * q + UP * y + n * e, u0 + k + 0.02, y0 - 0.02, 0.0, 0.14 + d, 0.32, 0.035)
    c, r = o + u * (u0 + w * 0.4) + UP * (y0 + h / 2) + n * (0.11 + d), 0.23
    ring = [c + (u * math.cos(a) + UP * math.sin(a)) * r for a in np.arange(10) * math.pi / 5]
    for i in range(1, 9):
        mb.add_tri("V4Frame", ring[0], ring[i], ring[i + 1], DARK, n)
    mb.bar("V4Frame", c + n * 0.012 - u * r, c + n * 0.012 + u * r, 0.02, ALU)
    mb.bar("V4Frame", c + n * 0.012 - UP * r, c + n * 0.012 + UP * r, 0.02, ALU)


def drain(mb, at, u, y0, y1, floors, r, c, arm=0.0):
    """A pipe with a collar at every floor, and a short branch to the window beside it (arm: how far, to which side)."""
    d = r + 0.05
    mb.tube("V4Pipe", at(u, y0, d), at(u, y1, d), r, c)
    for y in floors:
        if y0 + 0.4 < y < y1 - 0.4:
            mb.tube("V4Pipe", at(u, y - 0.07, d), at(u, y + 0.07, d), r * 1.4, P.tint(c, 0.85))
            mb.add_quad("V4Pipe", at(u - r, y - 0.02, 0), at(u + r, y - 0.02, 0), at(u + r, y - 0.02, d), at(u - r, y - 0.02, d), P.tint(c, 0.7), -UP)
            if arm:
                mb.tube("V4Pipe", at(u + arm, y + 0.62, d * 0.8), at(u, y + 0.3, d), r * 0.6, c, 5)


def slab(mb, corners, y0, y1, c, tilt=0.0, mat="V4Trim"):
    """A slab over the four corners (wall left, wall right, front right, front left; x, z), with a drip edge along its front; tilt: how much lower its front is."""
    a, b, e, f = (np.array([q[0], 0.0, q[1]]) for q in corners)
    n = (e + f - a - b) / 2
    n = n / np.linalg.norm(n)
    u = (b - a) / np.linalg.norm(b - a)
    lo, hi = UP * y0, UP * y1
    t = UP * tilt
    mb.add_quad(mat, a + hi, b + hi, e + hi - t, f + hi - t, P.tint(c, 0.92), UP)
    mb.add_quad(mat, a + lo, b + lo, e + lo - t, f + lo - t, P.tint(c, 0.55), -UP)
    mb.add_quad(mat, f + lo - t, e + lo - t, e + hi - t, f + hi - t, c, n)
    mb.add_quad(mat, b + lo, e + lo - t, e + hi - t, b + hi, c, u)
    mb.add_quad(mat, a + lo, f + lo - t, f + hi - t, a + hi, c, -u)
    if np.linalg.norm(e - b) > 0.6:                                            # the drip edge under the front
        g = [f - n * 0.1 + lo - t, e - n * 0.1 + lo - t, e + lo - t, f + lo - t]
        k = UP * 0.06
        mb.add_quad(mat, g[3] - k, g[2] - k, g[2], g[3], c, n)
        mb.add_quad(mat, g[0] - k, g[1] - k, g[1], g[0], P.tint(c, 0.6), -n)
        mb.add_quad(mat, g[0] - k, g[1] - k, g[2] - k, g[3] - k, P.tint(c, 0.6), -UP)


def rail(mb, a, c, y0, y1, colour, step=0.16, posts=1.4, mat="V4Frame"):
    """An upright steel railing from a to c (x, z)."""
    a, c = np.array([a[0], 0.0, a[1]]), np.array([c[0], 0.0, c[1]])
    L = np.linalg.norm(c - a)
    if L < 0.1:
        return
    mb.bar(mat, a + UP * (y1 - 0.02), c + UP * (y1 - 0.02), 0.05, colour)
    mb.bar(mat, a + UP * (y0 + 0.1), c + UP * (y0 + 0.1), 0.03, colour)
    m = max(1, round(L / posts))
    for i in range(m + 1):
        p = a + (c - a) * i / m
        mb.bar(mat, p + UP * y0, p + UP * y1, 0.045, colour)
    n = max(1, round(L / step))
    s = (c - a) / L * 0.009
    f = np.cross(UP, c - a)
    for i in range(1, n):
        p = a + (c - a) * i / n
        q = [p - s + UP * (y0 + 0.1), p + s + UP * (y0 + 0.1), p + s + UP * (y1 - 0.03), p - s + UP * (y1 - 0.03)]
        mb.add_quad(mat, *q, colour, f)
        mb.add_quad(mat, *q, colour, -f)


# ---------------------------------------------------------------- walls with windows
class KitWall(F.Wall):
    """A wall whose openings are parts of their own. NOW holds what is known about the building (tools/source/city/parts), set by build_parts.py."""
    NOW = {}

    def holes(self, wins, depth=0.14, reveal=None, kind="window"):
        """The wall with true openings: wins = [(u0, u1, y0, y1)] on a grid; glass set back by depth. Returns the number of the part of each opening.
        The wall is a little darker right under an opening, where dirty water runs down."""
        m, rows, ids = self.mb, {}, {}
        for i, w in enumerate(wins):
            rows.setdefault((round(w[2], 3), round(w[3], 3)), []).append((w, i))
        y, end, wall = max(self.y0, m.y0), min(self.y1, m.y1), self.c["wall"]
        dirt = P.tint(wall, 0.8)
        for (a, b), ws in sorted(rows.items()):
            self.dirty(ws, y, a, wall, dirt)
            u = 0.0
            for (u0, u1, *_), i in sorted(ws):
                self.rect("V4Wall", u, u0, a, b, 0, wall)
                u = u1
                rv = reveal or P.tint(wall, 0.86)
                self.NOW["openings"].append((*sorted((float(self.left - u0), float(self.left - u1))), float(a), float(b)))
                with m.part(kind, "photo model", w=round(float(u1 - u0), 2), h=round(float(b - a), 2), at=(float(self.left - u1), float(self.left - u0))) as ids[i]:
                    for p, q, r, s, nn in ((self.at(u0, a), self.at(u0, a, -depth), self.at(u0, b, -depth), self.at(u0, b), self.u),
                                           (self.at(u1, a), self.at(u1, a, -depth), self.at(u1, b, -depth), self.at(u1, b), -self.u),
                                           (self.at(u0, a), self.at(u1, a), self.at(u1, a, -depth), self.at(u0, a, -depth), UP),
                                           (self.at(u0, b), self.at(u1, b), self.at(u1, b, -depth), self.at(u0, b, -depth), -UP)):
                        m.add_quad("V4Wall", p, q, r, s, rv, nn)
                    self.rect("V4Glass", u0, u1, a, b, -depth, self.c["glass"])
            self.rect("V4Wall", u, self.w, a, b, 0, wall)
            y = b
        self.rect("V4Wall", 0, self.w, y, end, 0, wall)
        return [ids[i] for i in range(len(wins))]

    def clear(self, rows):
        """As in fit_parametric.py, but a window that has to start higher, above a canopy, keeps its height where its storey has room for it. A lip across the
        upper half of a row is the hood of that row: the windows go right under it."""
        moved = []
        for r in rows:
            floor = self.y0 + math.floor((r[2] - self.y0) / self.fh + 0.01) * self.fh
            for p0, p1, g in self.mb.adds:
                if p1 - p0 < 0.6 and (r[2] + r[3]) / 2 - 0.35 < p0 < r[3] + 0.14 and p1 > r[2] and LineString([(self.o + self.u * u + self.n * 0.25)[[0, 2]] for u in r[:2]]).intersects(g):
                    top = p0 - 0.15
                    r = (*r[:2], max(floor + 0.45, top - (r[3] - r[2])), top, *r[4:])
            moved.append(r)
        rows = moved
        want = {(round(r[0], 3), r[4] if len(r) > 4 else i): r for i, r in enumerate(rows)}
        out = []
        for i, r in enumerate(super().clear(rows)):
            o = want.get((round(r[0], 3), r[4] if len(r) > 4 else i))
            if o and r[2] > o[2] + 0.05:
                top = self.y0 + (math.floor((o[2] - self.y0) / self.fh) + 1) * self.fh - 0.25
                r = (*r[:3], max(r[3], min(top, self.mb.y1 - 0.12, r[2] + o[3] - o[2])), *r[4:])
            if any(abs(p1 - r[2]) < 0.05 and LineString([(self.o + self.u * u + self.n * 0.25)[[0, 2]] for u in r[:2]]).intersects(g) for _, p1, g in self.mb.adds):
                r = (*r[:2], r[2] + 0.08, *r[3:])                              # a window does not begin in the plane of the slab in front of it
            for y, g in self.NOW.get("balconies", []):                         # a window that gives on to a balcony starts above its floor, one below it ends under it
                if r[2] < y + 0.24 and r[3] > y - 0.1 and LineString([(self.o + self.u * u + self.n * 0.25)[[0, 2]] for u in r[:2]]).intersects(g):
                    r = (*r[:2], y + 0.24, *r[3:]) if r[3] - y > 1.0 else (*r[:3], y - 0.12, *r[4:])
            for y, g in self.NOW.get("balconies", []):                         # the railing of a balcony round the corner meets this wall: the window starts above it, or beside it
                if r[2] < y + 1.28 and r[3] > y:
                    line = LineString([(self.o + self.u * u + self.n * 0.1)[[0, 2]] for u in r[:2]])
                    ends = [line.project(q) for q in shapely.get_parts(line.intersection(g.boundary)) if q.geom_type == "Point"]
                    ends = [r[0] + e for e in ends if -0.01 < e < r[1] - r[0] + 0.01]
                    if ends and len(ends) < 2:
                        lo, hi = (r[0], ends[0] - 0.12), (ends[0] + 0.12, r[1])
                        p, q = max(lo, hi, key=lambda k: k[1] - k[0])
                        r = (*r[:2], y + 1.42, *r[3:]) if r[3] - y > 1.98 else (p, q, *r[2:]) if q - p > 0.5 else (*r[:3], r[2], *r[4:])
            if r[3] - r[2] >= 0.45:
                out.append(r)
        return self.in_the_open(out)

    def in_the_open(self, rows, least=0.6):
        """Every opening asks what stands right in front of it (NOW["near"]: other volumes of this building and its neighbours, as the occlusion queries of
        CityEngine do) and keeps the free part of its width; an opening with less than `least` of itself in the open is wall."""
        near = self.NOW.get("near") or []
        if not near:
            return rows
        out = []
        for r in rows:
            hits = [g for y0, y1, g in near if y0 < r[3] - 0.05 and y1 > r[2] + 0.05]
            if hits:
                us = np.arange(r[0] + 0.05, r[1], 0.1)
                ps = np.array([(self.o + self.u * u + self.n * d)[[0, 2]] for d in (0.06, 0.3) for u in us])
                free = ~np.any([shapely.contains_xy(g, ps[:, 0], ps[:, 1]) for g in hits], axis=0).reshape(2, -1).any(0)
                if not free.all():
                    best, i = (0, 0, 0), 0
                    while i < len(free):
                        j = i
                        while j < len(free) and free[j]:
                            j += 1
                        best, i = max(best, (j - i, i, j)), j + 1
                    k, i, j = best
                    if k < least * len(free) or k < 5:
                        continue
                    r = (r[0] + 0.1 * i + (0.12 if i else 0), r[0] + 0.1 * j - (0.12 if j < len(free) else 0) if j < len(free) else r[1], *r[2:])
            out.append(r)
        return out

    def dirty(self, ws, y0, y1, wall, dirt):
        """The strip of wall below a row of openings, down to y0."""
        h = min(0.55, (y1 - y0) * 0.6)
        if y1 - y0 < 0.25:
            return self.rect("V4Wall", 0, self.w, y0, y1, 0, wall)
        self.rect("V4Wall", 0, self.w, y0, y1 - h, 0, wall)
        u = 0.0
        for (a, b, *_), _ in sorted(ws):
            self.rect("V4Wall", u, a, y1 - h, y1, 0, wall)
            self.mb.add_quad("V4Wall", self.at(a, y1 - h), self.at(b, y1 - h), self.at(b, y1), self.at(a, y1), [wall, wall, dirt, dirt], self.n)
            u = b
        self.rect("V4Wall", u, self.w, y1 - h, y1, 0, wall)

    def sash(self, k, u0, u1, a, b, d, c, panes, transom=None, t=0.05):
        """Frame, bars and transom of opening k."""
        with self.mb.within(k):
            f = d + 0.04
            for p, q, r, s in ((u0, u0 + t, a, b), (u1 - t, u1, a, b), (u0, u1, a, a + t), (u0, u1, b - t, b)):
                self.rect("V4Frame", p, q, r, s, f, c)
            for i in range(1, panes):
                m = u0 + (u1 - u0) * i / panes
                self.rect("V4Frame", m - 0.023, m + 0.023, a + t, b - t, f, c)
            if transom:
                m = a + (b - a) * transom
                self.rect("V4Frame", u0 + t, u1 - t, m - 0.023, m + 0.023, f + 0.002, c)

    def casement(self, k, u0, u1, a, b, out):
        """A sash of window k that stands open, hinged at u0, turned out by `out` (0 to 1)."""
        e = (u1 - u0) * 0.96
        s = self.u * math.cos(out) * e + self.n * abs(math.sin(out)) * e
        h, lo = self.at(u0, a + 0.03, 0.02), self.up * 0.0
        top = self.up * (b - a - 0.06)
        n = np.cross(s, top)
        n = n / np.linalg.norm(n)
        with self.mb.within(k), self.mb.part("open casement", "photo model"):
            c = KitWall.NOW["frame"]
            for side in (1, -1):
                o = n * 0.012 * side
                self.mb.add_quad("V4Glass", *(h + o + s * i + top * j for i, j in ((0.08, 0.05), (0.92, 0.05), (0.92, 0.95), (0.08, 0.95))), P.tint(self.c["glass"], 1.5), n * side)
                for (i0, i1, j0, j1) in ((0, 0.08, 0, 1), (0.92, 1, 0, 1), (0.08, 0.92, 0, 0.05), (0.08, 0.92, 0.95, 1)):
                    self.mb.add_quad("V4Frame", *(h + o + s * i + top * j for i, j in ((i0, j0), (i1, j0), (i1, j1), (i0, j1))), c, n * side)

    def free(self, u0, u1, y0, y1, d):
        """Is there room for something d deep here: on this wall, above people's heads, clear of what the survey shows?"""
        m = self.mb
        if any(p < u1 and q > u0 and a < y1 and b > y0 for p, q, a, b in self.NOW.setdefault("kept", [])):
            return False                                                       # somebody's thing is there already
        for p, q, g in self.NOW.get("off", []):                                # or a sign or shop awning will be
            if y0 < q and y1 > p and LineString([(self.o + self.u * u + self.n * d)[[0, 2]] for u, d in ((u0, 0.05), (u1, 0.05), (u1, 0.4), (u0, 0.4))]).intersects(g):
                return False
        return (y0 > m.ground + 2.3 and u0 > (0 if m.out[0] else 0.05) and u1 < self.w - (0 if m.out[1] else 0.05) and y0 > m.y0 - 0.4 and y1 < m.y1 + 0.3
                and not m.taken(self.o, self.u, self.n, self.up, u0, u1, y0, y1, d) and self.clear_of_corner(u0, u1, d))

    def keep(self, u0, u1, y0, y1):
        """This place on the wall is taken from now on."""
        self.NOW.setdefault("kept", []).append((u0, u1, y0, y1))
        self.NOW.setdefault("fixed", []).append((self.left - u1, self.left - u0, y0, y1))      # the same, measured along the whole side

    def clear_of_corner(self, u0, u1, d):
        """Nothing deep right in an inner corner, where the next wall comes forward."""
        L, k = self.NOW.get("L"), self.NOW.get("left", 0.0) - self.left        # this wall may be a stretch of a longer one
        if L is None:
            return (self.mb.out[0] or u0 > d + 0.05) and (self.mb.out[1] or u1 < self.w - d - 0.05)
        return (self.NOW["ends"][0] or u0 + k > d + 0.05) and (self.NOW["ends"][1] or u1 + k < L - d - 0.05)

    def owner_things(self, k, u0, u1, a, b, panes, strip, *seed):
        """What the people behind one window have put up, at the rates seen on this building: air conditioner, awning, rack, washing, open sash."""
        N, m, wide = self.NOW, self.mb, (u1 - u0) / panes
        ch = lambda *q: self.chance(*seed, *q)
        few = 1.0 if N["front"] else 0.25                                      # the rates were read off the street fronts; rear and lane walls have fewer awnings, racks and poles
        put = lambda kind, **q: m.within(m.new(kind, m.parts[k]["building"], "photo model", of=k, **q))      # they belong to this window
        busy = set()                                                           # panes with something under or in them
        if strip:                                                              # units stand in the strip, one pane wide
            for q in range(panes):
                if panes > 1 and wide > 0.5 and ch("ac", q) < N["ac"] / max(1, panes / 3) and self.free(u0 + q * wide, u0 + (q + 1) * wide, a, a + 0.45, 0.36):
                    w = min(0.62, wide - 0.06)
                    with put("air conditioner"):
                        wall_unit(self, u0 + (q + 0.5) * wide - w / 2, a + 0.02, w, d=0.42, d0=-0.06, brackets=False)
                        self.rect("V4Frame", u0 + q * wide + 0.03, u0 + (q + 1) * wide - 0.03, a + 0.44, a + 0.5, -0.05, KitWall.NOW["frame"])      # the bar of the frame over it
                    busy.add(q)
        elif ch("ac") < N["ac"]:
            u = (u0 + u1) / 2 - 0.31
            y = a - 0.58
            if self.free(u, u + 0.62, y - 0.3, y + 0.42, 0.36):
                with put("air conditioner"):
                    wall_unit(self, u, y)
                self.keep(u, u + 0.62, y - 0.3, y + 0.42)
                busy = set(range(panes))
        runs, q = [], 0                                                        # the longest run of free panes
        while q < panes:
            e = q
            while e < panes and e not in busy:
                e += 1
            runs.append((e - q, q, e))
            q = e + 1
        n, q, e = max(runs)
        p0, p1 = u0 + q * wide, u0 + e * wide
        sheet = False
        if ch("awning") < N["awning"] * few and u1 - u0 > 0.7:
            p, q = u0 - 0.1, u1 + 0.1
            hood = N.get("hooded", {}).get((round(self.left, 2), round(b, 3)))                        # only where the hood of this row was really built
            d = (hood or 0.0) + (0.3 if hood else 0.5) + (0.2 if hood else 0.3) * ch("deep")
            cs = N["awning_colours"]
            c = rgb(cs[int(ch("tone") * (len(cs) - 0.01))])
            # on a hood it starts on the front edge of the hood; on a plain wall above the window, where its brackets find wall (Commons 09.jpg)
            y0, y1 = (b + 0.045, b + 0.175) if hood else (b + 0.2, b + 0.38)
            if self.free(p, q, b + (0.14 if hood else 0.02), b + 0.45, d if not hood else 0.05):
                sheet = True
                with put("sheet awning", over="window"):
                    corrugated(m, self.at, p, q, y0, y1, hood - 0.05 if hood else 0.0, d, c, hood=hood)
                self.keep(p, q, b + 0.02, b + 0.45)
        got = wet = False
        if ch("rack") < N["racks"] * few and p1 - p0 > 0.7:
            q = min(p1 - 0.03, p0 + 1.9)
            if self.free(p0, q, a - 0.52, a - 0.08, 0.4):
                got = True
                with put("rack"):
                    rack(m, self.at, p0 + 0.03, q, a - 0.5, 0.38, rgb(N["rack_colour"]))
                    u, i = p0 + 0.2, 0
                    while u < q - 0.14:                                        # what the rack is for: pots with plants, with a gap here and there
                        if ch("gap", i) > 0.22:
                            r = 0.1 + 0.035 * ch("r", i)
                            with put("flower pot"):
                                pot(m, self.at(u, a - 0.493, 0.25), r, 0.17 + 0.06 * ch("h", i), 0.24 + 0.22 * ch("tall", i), lambda *z: ch("pot", i, *z))
                        u, i = u + 0.34 + 0.12 * ch("step", i), i + 1
                self.keep(p0, q, a - 0.52, a)
        if not got and ch("wash") < N["laundry"] * few and p1 - p0 > 1.0:
            p, q = p0 + 0.05, min(p1 - 0.05, p0 + 2.1)
            if self.free(p, q, a - 0.35, a + 0.35, 0.55):
                wet = True
                with put("washing"):
                    washing(m, self.at, p, q, a + 0.35, 0.55, ch)
                self.keep(p, q, a - 0.35, a - 0.1)
        if not (got or wet or sheet) and ch("open") < N.get("open", 0) and wide < 1.0 and b - a > 0.6 and n:
            if self.free(p0, p0 + wide, a, b, 0.6):
                self.casement(k, p0, p0 + wide, a, b if not strip else a + 0.7 * (b - a), 0.8 + 0.4 * ch("angle"))

    def frame_colour(self, *seed):
        """Each flat has its own windows: most white, some bare aluminium, some brown (a rule, from photographs of such streets); an old building with one kind keeps it."""
        c = self.NOW.get("one_frame")
        r = self.chance("frame", *seed)
        self.NOW["frame"] = c if c is not None else WHITE if r < 0.55 else ALU if r < 0.8 else BRONZE
        return self.NOW["frame"]


def hoods(w, rows, ids):
    """The slab hood over each row of windows: whole across the front, or one over each window."""
    h = w.NOW.get("hood")
    if not h:
        return
    c = rgb(h["colour"]) if h.get("colour") else w.c["accent"] if h.get("whole") is False else w.c["trim"]
    d = min(h.get("d") or 0.3, 0.6)
    if h.get("whole", True):
        for b in sorted({round(r[3], 3) for r in rows}):
            if w.free(0.1, w.w - 0.1, b + 0.03, b + 0.13, 0.05):
                with w.mb.part("hood", "photo model", w=round(float(w.w), 2)):
                    w.box("V4Trim", 0.0, w.w, b + 0.03, b + 0.13, d, c)
                w.NOW.setdefault("hooded", {})[round(w.left, 2), b] = d
    else:
        for k, (u0, u1, a, b, *_) in zip(ids, rows):
            with w.mb.within(k), w.mb.part("hood", "photo model", w=round(float(u1 - u0), 2)):
                w.box("V4Accent", u0 - 0.1, u1 + 0.1, b + 0.03, b + 0.13, d, c)
            w.NOW.setdefault("hooded", {})[round(w.left, 2), round(b, 3)] = d


def sills(w, rows, ids, d=0.08):
    for k, (u0, u1, a, b, *_) in zip(ids, rows):
        with w.mb.within(k), w.mb.part("sill", "rule"):
            w.box("V4Trim", u0 - 0.06, u1 + 0.06, a - 0.07, a, d, w.c["trim"])


def plain_punched_wall(w):
    """Separate windows in a plain wall. A street front with a storey note is drawn from the note."""
    if w.NOW.get("note") and w.NOW["front"] and w.w > 2.5:
        return noted_storeys(w, w.NOW["note"])
    if not w.win.get("w"):
        w.holes([])
        return
    rows = F.window_rows(w, w.t.get("bw") or 2.8, w.win["w"], w.win["h"], w.win["sill"])
    ids = w.holes([r[:4] for r in rows])
    sills(w, rows, ids)
    if w.t.get("use") != "plain_punched_wall" or w.NOW["front"]:
        hoods(w, rows, ids)
    for k, (u0, u1, a, b, f, c) in zip(ids, rows):
        n = max(1, round((u1 - u0) / 0.75))
        w.sash(k, u0, u1, a, b, -0.14, w.frame_colour(f, round(c / 6)), n)
        w.owner_things(k, u0, u1, a, b, n, False, f, round(c, 1))


def noted_storeys(w, name):
    """Every storey of the wall w cut as the storey note `name` says (tools/source/city/parts/cuts.json, "storeys"). Windows keep clear of signs, canopies and
    balconies as in every other template, and get what their owners put up; a panel or ledge gives way to a window that had to move."""
    parts = [(f, *q) for f in range(w.k) for q in cut(STOREYS[name]["cut"], 0.0, w.w, w.y0 + f * w.fh, w.y0 + (f + 1) * w.fh)]
    rows = w.clear([(a, b, c, d, f, (a + b) / 2) for f, a, b, c, d, k in parts if k == "flat window" and b - a > 0.45 and d - c > 0.4])
    ids = w.holes([r[:4] for r in rows], 0.1)
    under = lambda u0, u1, y: any(k == "ledge" and a < u1 and b > u0 and abs(d - y) < 0.02 for _, a, b, c, d, k in parts)
    plain = [i for i, r in enumerate(rows) if not under(*r[:3])]
    sills(w, [rows[i] for i in plain], [ids[i] for i in plain])
    for f, a, b, c, d, k in parts:
        if k == "flat window":
            continue
        for r in rows:                                                         # nothing across the glass
            if r[0] < b and r[1] > a and r[2] < d - 0.001 and r[3] > c + 0.001:
                c, d = (c, r[2]) if r[2] - c > d - r[3] else (r[3], d)
        if d - c < 0.04 or b - a < 0.2:
            continue
        size = {"w": round(float(b - a), 2), "h": round(float(d - c), 2)}
        if k == "panel":
            with w.mb.part("spandrel", "photo model", **size):
                w.box("V4Accent", a, b, c, d, 0.03, w.c["accent"])
        elif k == "ledge":
            with w.mb.part("ledge", "photo model", **size):
                w.box("V4Trim", a, b, c, d, 0.12, w.c["trim"])
        elif k == "hood":
            h = w.NOW.get("hood") or {}
            deep = min(h.get("d") or 0.35, 0.6)
            if w.free(max(a, 0.1), min(b, w.w - 0.1), c, d, 0.05):
                with w.mb.part("hood", "photo model", **size):
                    w.box("V4Trim", a, b, c, d, deep, rgb(h["colour"]) if h.get("colour") else w.c["trim"])
                for r in rows:
                    if r[0] >= a - 0.05 and r[1] <= b + 0.05 and abs(c - r[3] - 0.03) < 0.02:
                        w.NOW.setdefault("hooded", {})[round(w.left, 2), round(r[3], 3)] = deep
        else:
            raise ValueError(f"no piece called {k} in a storey note")
    pane = min(1.0, max(0.55, w.t.get("bw") or 0.75))
    for k, (u0, u1, a, b, f, c) in zip(ids, rows):
        p = max(1, round((u1 - u0) / pane))
        w.sash(k, u0, u1, a, b, -0.1, w.frame_colour(f, round(c, 1)), p, 0.7 if b - a > 0.8 else None)
        w.owner_things(k, u0, u1, a, b, p, True, f, round(c, 1))


def tenement_strip_window(w):
    """One wide strip of casements to each flat and storey: the usual tenement street front. Where a note says how the storeys of this side look, that is drawn."""
    if w.NOW.get("note") and w.w > 1.7:
        return noted_storeys(w, w.NOW["note"])
    ww, wh, sill = w.win.get("w") or 3.0, w.win.get("h") or 1.2, w.win.get("sill") or 1.0
    n = max(1, round((w.w - 0.2) / (ww + 0.5)))
    rows = F.window_rows(w, (w.w - 0.5) / n, max(ww, (w.w - 0.5) / n - 0.7), wh, sill, 0.25) if w.w > 1.7 else []
    ids = w.holes([r[:4] for r in rows], 0.1)
    sills(w, rows, ids)
    hoods(w, rows, ids)
    pane = min(1.0, max(0.55, w.t.get("bw") or 0.75))
    for k, (u0, u1, a, b, f, c) in zip(ids, rows):
        p = max(1, round((u1 - u0) / pane))
        w.sash(k, u0, u1, a, b, -0.1, w.frame_colour(f, round(c, 1)), p, 0.7 if b - a > 0.8 else None)
        if w.NOW.get("panel") and a - w.mb.y0 > 0.7:
            with w.mb.within(k), w.mb.part("spandrel", "photo model"):
                w.box("V4Accent", u0, u1, max(a - 0.85, w.mb.y0 + 0.05), a - 0.08, 0.03, w.c["accent"])
        w.owner_things(k, u0, u1, a, b, p, True, f, round(c, 1))


def balcony_band_rail(w, metal=False):
    """Balconies set into the tower between piers: a slab band, an open rail and glazed doors behind."""
    out = [(y0, g) for y0, g in w.NOW.get("balconies", []) if g.intersects(LineString([w.at(0.3, 0, 0.3)[[0, 2]], w.at(w.w - 0.3, 0, 0.3)[[0, 2]]]))]
    if len(out) > 0.6 * w.k or len(out) > 2:                                   # the survey has the balconies themselves: a door on each, at its floor (build_parts.py has filled in the floors it left out)
        ys = sorted({round(y, 2) for y, _ in out})
        ys = [y for i, y in enumerate(ys) if not i or y - ys[i - 1] > 1.5]
        rows = []
        for i, y in enumerate(ys):
            top = min(y + 2.35, (ys[i + 1] if i + 1 < len(ys) else y + w.fh) - 0.3, min(w.y1, w.mb.y1) - 0.12)
            us = np.array([(np.array([x, 0, z]) - w.o) @ w.u for g in ([g for q, g in out if abs(q - y) < 0.05] or [out[0][1]]) for x, z in g.exterior.coords])
            u0, u1 = max(0.12, us.min() + 0.2), min(w.w - 0.12, us.max() - 0.2)
            if y + 0.16 > max(w.y0, w.mb.y0) + 0.02 and top - y > 1.8 and u1 - u0 > 0.7:
                rows.append((u0, u1, y + 0.16, top))
        rows = w.in_the_open(rows)
        for k, (u0, u1, a, b) in zip(w.holes(rows, 0.12, None, "balcony door"), rows):
            w.sash(k, u0, u1, a, b, -0.12, w.frame_colour(round(a), round(u0)), max(2, round((u1 - u0) / 0.9)))
        return
    slab_ = min(0.5, 0.2 * w.fh)
    room = [(c - b / 2 + 0.2, c + b / 2 - 0.2) for c, b in w.bays(min(w.w - 0.3, max(2.4, w.t.get("bw") or 3.0)), 0.12)]
    back = min(0.9, w.deep)
    rows = [(u0, u1, w.y0 + f * w.fh + slab_ / 2, w.y0 + (f + 1) * w.fh - slab_ / 2) for f in range(w.k) for u0, u1 in room if u1 - u0 > 0.7]
    rows = [r for r in w.clear(rows) if r[3] - r[2] > 1.7]                     # nobody can walk through less
    ids = w.holes(rows, back, P.tint(w.c["wall"], 0.8), "balcony door")
    for k, (u0, u1, a, b) in zip(ids, rows):
        w.sash(k, u0, u1, a, b, -back, w.frame_colour(round(a), round(u0)), 2)
        with w.mb.within(k), w.mb.part("balcony", "photo model", set_in=True):
            w.box("V4Trim", u0 - 0.06, u1 + 0.06, a - slab_ + 0.02, a, 0.05, w.c["trim"])
            w.box("V4Frame", u0, u1, a + 1.02, a + 1.08, 0.03, WHITE, -0.03)
            if metal:
                n = round((u1 - u0) / 0.2)
                for i in range(1, n):
                    m = u0 + (u1 - u0) * i / n
                    w.rect("V4Frame", m - 0.02, m + 0.02, a + 0.02, a + 1.02, 0.0, STEEL)
            else:
                w.rect("V4Glass", u0, u1, a + 0.1, a + 1.02, 0.0, P.tint(w.c["glass"], 1.7))
        if back > 0.6 and w.chance("cond", round(a), round(u0, 1)) < w.NOW["ac"]:
            with w.mb.within(k), w.mb.part("condenser", "photo model"):
                condenser(w.mb.mb, w.o - w.n * (back - 0.04), w.u, w.n, u0 + 0.1, a + 0.35, d=0.26)


def bay_window(w):
    """A projecting bay window to each storey."""
    w.holes([])
    d = min(0.5, w.w * 0.4)
    wh, sill = w.win.get("h") or 1.5, w.win.get("sill") or 0.8
    for f in range(w.k):
        y = w.y0 + f * w.fh
        for c, b in w.bays(min(w.w, 3.6), 0.05):
            u0, u1 = c - b / 2 + 0.1, c + b / 2 - 0.1
            lo, a, z = y + 0.12, y + sill, y + min(sill + wh, w.fh - 0.25)
            if u1 - u0 < 0.6 or lo < w.mb.y0 - 0.01 or z + 0.12 > w.mb.y1 + 0.01:
                continue
            with w.mb.part("bay window", "photo model", w=round(float(u1 - u0), 2), at=(float(w.left - u1), float(w.left - u0))):
                w.box("V4Trim", u0, u1, lo, a, d, w.c["trim"])
                w.box("V4Glass", u0 + 0.03, u1 - 0.03, a, z, d - 0.03, w.c["glass"])
                w.box("V4Trim", u0, u1, z, z + 0.12, d, w.c["trim"])
                k = max(2, round((u1 - u0) / 0.95))
                w.frame(u0 + 0.03, u1 - 0.03, a, z, d - 0.03, WHITE, bars=[i / k for i in range(k + 1)][1:-1])


def curtain(w):
    """Glass from side to side with floor bands and upright bars."""
    rows = w.clear([(0.06, w.w - 0.06, w.y0 + f * w.fh + 0.35, w.y0 + (f + 1) * w.fh - 0.05) for f in range(w.k)])
    rows = [r for r in rows if r[3] - r[2] > 1.4 and r[1] - r[0] > 1.0]        # what a ledge leaves of a storey may be too little for glass
    ids = w.holes(rows, 0.08, kind="curtain wall")
    k = max(1, round(w.w / max(1.5, w.t.get("bw") or 2.4)))
    for i, (u0, u1, a, b) in zip(ids, rows):
        w.sash(i, u0, u1, a, b, -0.08, DARK, k, 0.72)


# ---------------------------------------------------------------- a front written down as named pieces
GLASS = {"glass": None, "dark glass": rgb("#23292b"), "strip glass": rgb("#5f7482")}
LEAF = [rgb(c) for c in ("#4f7a2c", "#5f8f33", "#3f6a2a", "#4a7331")]


def hedge(mb, path, n, h, deep, rnd, wall=False):
    """Shrubs as one lumpy body along a line of points (0.4 m apart); n: outwards. wall: they stand in front of a wall and cover it to the height h."""
    m = 7
    k = np.convolve(rnd.uniform(-1, 1, len(path) + 4), np.ones(3) / 1.6, "same")[2:-2]
    rings = []
    for i, c in enumerate(path):
        tall = h * (1 + 0.22 * k[i]) if not wall else h
        half = deep * (1 + 0.18 * k[i - 1])
        ring = []
        for q in np.linspace(0, 1, m):
            t = math.pi * q
            r = 1 + (rnd.uniform(-0.16, 0.16) if 0 < q < 1 else 0)
            ring.append(c + (n * half * math.sin(t) * r + UP * h * q if wall else n * half * math.cos(t) * r + UP * max(0.0, tall * math.sin(t) * r)))
        rings.append(ring)
    def tri(a, b, c, mid):
        col = np.array(LEAF[rnd.integers(len(LEAF))]) * rnd.uniform(0.8, 1.15)
        mb.add_tri("V4Trim", a, b, c, tuple(col), (a + b + c) / 3 - mid)
    for r0, r1 in zip(rings, rings[1:]):
        mid = (sum(r0) + sum(r1)) / (2 * m) - (n * deep if wall else UP * 0.3)
        for a in range(m - 1):
            tri(r0[a], r1[a], r1[a + 1], mid)
            tri(r0[a], r1[a + 1], r0[a + 1], mid)
    for r, o in ((rings[0], rings[1]), (rings[-1], rings[-2])):
        c = sum(r) / m
        for a in range(m - 1):
            tri(c, r[a], r[a + 1], sum(o) / m)


STOREYS = {}                                                                   # how one storey of a tenement front is put together, from photographs: the same file
CUTS = {}                                                                      # named cuts that any building may use: tools/source/city/parts/cuts.json, set by build_parts.py


def shares(sizes, room):
    """Lengths for a row of sizes that together fill the room. A number is metres and stays so. "~" stretches; "~3" takes three times the share of "~1".
    Where the fixed ones alone need more than there is, they shrink alike and nothing is left to stretch."""
    fixed = [None if isinstance(q, str) else float(q) for q in sizes]
    weight = [float(q[1:] or 1) if isinstance(q, str) else 0.0 for q in sizes]
    need = sum(q for q in fixed if q is not None)
    left = max(0.0, room - need) if sum(weight) else 0.0
    k = room / need if need > room or need and not sum(weight) else 1.0
    return [q * k if q is not None else left * w / sum(weight) for q, w in zip(fixed, weight)]


def cut(node, x0, x1, y0, y1):
    """A rectangle cut into named pieces [(x0, x1, y0, y1, name)], step by step as in split grammars (CityEngine's split, ~ and *).
    node: the name of a piece ("wall" for plain wall); "@name", a cut from cuts.json;
          {"x": [[size, node], ...]} from left to right or {"y": [[size, node], ...]} from bottom to top, sizes as in shares();
          with "repeat": metres, the row is set side by side as often as fits best, and each copy stretches a little so that they fill the room;
          "between": [size, node] goes between two copies."""
    if isinstance(node, str):
        if node.startswith("@"):
            return cut(CUTS[node[1:]]["cut"], x0, x1, y0, y1)
        return [] if node == "wall" else [(x0, x1, y0, y1, node)]
    axis = "x" if "x" in node else "y"
    lo, hi = (x0, x1) if axis == "x" else (y0, y1)
    n = max(1, round((hi - lo) / node["repeat"])) if "repeat" in node else 1
    gap, joint = node.get("between", (0.0, "wall"))
    gap = min(float(gap), 0.5 * (hi - lo) / n)
    one = (hi - lo - gap * (n - 1)) / n
    out = []

    def put(child, a, b):
        if b - a > 1e-6:
            out.extend(cut(child, a, b, y0, y1) if axis == "x" else cut(child, x0, x1, a, b))
    for i in range(n):
        at = lo + (one + gap) * i
        for size, (_, child) in zip(shares([q[0] for q in node[axis]], one), node[axis]):
            put(child, at, at + size)
            at += size
        if i < n - 1:
            put(joint, at, at + gap)
    return out


def split_front(w, cells):
    """The wall w with the given pieces [(u0, u1, y0, y1, name)] from cut(), each a part with its name; the rest is plain wall."""
    m, wall, up = w.mb, w.c["wall"], []
    for u0, u1, y0, y1, name in sorted(cells, key=lambda q: (q[2], q[0])):
        u0, u1, y0, y1 = max(u0, 0.0), min(u1, w.w), max(y0, w.y0), min(y1, w.y1)
        q = (u0, u1, y0, y1)
        if "glass" in name or name in ("window", "louvre", "dark louvre", "band"):
            free = w.in_the_open([q], 0.3)
            if not free or free[0][1] - free[0][0] < 0.8 and name != "window":
                continue
            q = free[0]
        if q[1] - q[0] < 0.4 or q[3] - q[2] < 0.35 or any(q[0] < b - 1e-6 and q[1] > a + 1e-6 and q[2] < d - 1e-6 and q[3] > c + 1e-6 for a, b, c, d, _ in up):
            continue
        up.append((*q, name))
    ys = sorted({w.y0, w.y1, *(y for q in up for y in q[2:4])})
    for a, b in zip(ys, ys[1:]):
        u = 0.0
        for q in sorted(q for q in up if q[2] < (a + b) / 2 < q[3]):
            w.rect("V4Wall", u, q[0], a, b, 0, wall)
            u = q[1]
        w.rect("V4Wall", u, w.w, a, b, 0, wall)
    for u0, u1, a, b, name in up:
        size = {"w": round(float(u1 - u0), 2), "h": round(float(b - a), 2), "at": (float(w.left - u1), float(w.left - u0))}
        if "glass" in name or "louvre" in name or name == "window":
            d = 0.14
            kind = "window" if name == "window" else "louvre" if "louvre" in name else "curtain wall"
            with m.part(kind, "photo model", **size) as k:
                for p, q, r, s, nn in ((w.at(u0, a), w.at(u0, a, -d), w.at(u0, b, -d), w.at(u0, b), w.u), (w.at(u1, a), w.at(u1, a, -d), w.at(u1, b, -d), w.at(u1, b), -w.u),
                                       (w.at(u0, a), w.at(u1, a), w.at(u1, a, -d), w.at(u0, a, -d), UP), (w.at(u0, b), w.at(u1, b), w.at(u1, b, -d), w.at(u0, b, -d), -UP)):
                    m.add_quad("V4Wall", p, q, r, s, P.tint(wall, 0.8), nn)
                if kind == "louvre":
                    c = rgb("#2b2d2e") if "dark" in name else rgb("#a9aba8")
                    w.rect("V4Trim", u0, u1, a, b, -d, P.tint(c, 0.35))
                    n = max(2, round((b - a) / 0.2))
                    for i in range(n):
                        y, h = a + (b - a) * i / n, (b - a) / n
                        m.add_quad("V4Trim", w.at(u0, y + 0.1 * h, -0.01), w.at(u1, y + 0.1 * h, -0.01), w.at(u1, y + 0.85 * h, -0.11), w.at(u0, y + 0.85 * h, -0.11), c, w.n + UP)
                else:
                    w.rect("V4Glass", u0, u1, a, b, -d, GLASS.get(name) or w.c["glass"])
            if kind != "louvre":
                c = WHITE if name in ("glass", "window") else DARK
                w.sash(k, u0, u1, a, b, -d, c, max(1, round((u1 - u0) / (0.75 if name == "window" else 1.5))))
        elif name == "band":
            with m.part("spandrel", "photo model", **size):
                w.rect("V4Trim", u0, u1, a, b, 0.0, P.tint(w.c["accent"], 0.95))
        elif name == "ribs":
            with m.part("ribbed cladding", "photo model", **size):
                c = rgb("#d6d5ce")
                w.rect("V4Trim", u0, u1, a, b, 0.0, P.tint(c, 0.62))
                n = max(1, round((u1 - u0) / 0.32))
                for i in range(n):
                    x = u0 + (u1 - u0) * i / n
                    w.box("V4Trim", x, x + 0.6 * (u1 - u0) / n, a, b, 0.07, c)
        elif name == "fascia":
            with m.part("grooved cladding", "photo model", **size):
                w.rect("V4Trim", u0, u1, a, b, 0.0, P.tint(w.c["trim"], 0.6))
                n = max(2, round((b - a) / 0.6))
                for i in range(n):
                    y = a + (b - a) * i / n
                    w.box("V4Trim", u0, u1, y + 0.03, y + (b - a) / n - 0.05, 0.08, w.c["trim"])
        elif name == "planting":
            with m.part("planting", "photo model", **size):
                w.rect("V4Trim", u0, u1, a, b, 0.0, P.tint(LEAF[2], 0.55))
                rnd = np.random.default_rng(int(w.chance("leaf", round(a, 1), round(u0, 1)) * 1e9))
                hedge(m, [w.at(u, a + 0.05, 0.02) for u in np.linspace(u0 + 0.1, u1 - 0.1, max(3, round((u1 - u0) / 0.4)))], w.n, b - a - 0.1, 0.38, rnd, True)
        else:
            raise ValueError(f"no piece called {name}")


def install():
    """Put the kit in the place of fit_parametric.py's own templates."""
    F.Wall = KitWall
    for f in (plain_punched_wall, tenement_strip_window, balcony_band_rail, bay_window):
        F.NEW[f.__name__] = f
        if hasattr(F, f.__name__):
            setattr(F, f.__name__, f)
    F.NEW["curtain"] = F.curtain = curtain
    lines = F.joints

    def joints(tm, *a):
        with tm.part("floor line", "photo model"):
            lines(tm, *a)
    F.joints = joints


if __name__ == "__main__":                                                     # does the cutting hold for walls of any size?
    def area(q):
        return sum((b - a) * (d - c) for a, b, c, d, _ in q)
    assert shares([1, "~", 1], 5) == [1, 3, 1] and shares(["~1", "~3"], 8) == [2, 6] and np.allclose(shares([2, "~", 2], 2), [1, 0, 1]) and np.allclose(shares([1, 1], 4), [2, 2])
    import json
    from pathlib import Path
    notes = json.loads((Path(__file__).resolve().parents[3] / "tools/source/city/parts/cuts.json").read_text())["storeys"]
    for name, note in notes.items():                                           # every storey note, on fronts of 2 to 20 m and storeys of 2.6 to 3.8 m
        for wide in np.arange(2.0, 20, 0.31):
            for high in (2.6, 2.8, 3.0, 3.4, 3.8):
                q = cut(note["cut"], 0, wide, 0, high)
                win = [k for k in q if k[4] == "flat window"]
                assert win and all(b - a > 0.6 and 0.9 < d - c < 1.7 and c > 0.5 for a, b, c, d, _ in win), (name, wide, high, win)
                assert all(a >= -1e-6 and b <= wide + 1e-6 and c >= -1e-6 and d <= high + 1e-6 for a, b, c, d, _ in q)
                assert not any(p[0] < r[1] - 1e-6 and p[1] > r[0] + 1e-6 and p[2] < r[3] - 1e-6 and p[3] > r[2] + 1e-6 for i, p in enumerate(q) for r in q[:i]), name
    row = {"repeat": 3.0, "x": [[0.5, "pier"], ["~", "glass"], [0.5, "pier"]]}
    for wide in np.arange(1.0, 40, 0.37):
        q = cut(row, 0, wide, 0, 3)
        assert abs(area(q) - 3 * wide) < 1e-6 and all(abs(a[1] - b[0]) < 1e-6 for a, b in zip(q, q[1:]))
        assert wide < 2 or all(abs(b - a - 0.5) < 1e-6 for a, b, *_, k in q if k == "pier")
    q = cut({"repeat": 3.6, "between": [0.6, "band"], "y": [["~", "glass"]]}, 0, 2, 0, 16.9)
    assert [k for *_, k in q] == ["glass", "band"] * 4 + ["glass"] and abs(area(q) - 33.8) < 1e-6 and all(abs(d - c - 0.6) < 1e-6 for *_, c, d, k in q if k == "band")
    rows = {"y": [[1.0, "shop"], ["~", {"repeat": 3.2, "y": [["~", "glass"], [0.6, "band"]]}], [0.4, "wall"]]}
    for high in np.arange(5, 60, 0.83):
        q = cut(rows, 0, 2, 0, high)
        assert abs(area(q) - 2 * (high - 0.4)) < 1e-6 and abs(q[-1][3] - high + 0.4) < 1e-6
    print("cutting: every wall is filled, fixed sizes stay, nothing overlaps")
    box = lambda a, b: [[0, a, 0], [1, b, 1]]
    toy = [{"kind": "wall", "building": "A", "side": "S", "box": box(4, 13)}, {"kind": "window", "building": "A", "side": "S", "at": (1, 2), "box": box(8, 9)}, {"kind": "sill", "building": "A", "of": 1, "box": box(7.9, 8)},
           {"kind": "window", "building": "A", "side": "S", "at": (4, 5), "box": box(8, 9)}, {"kind": "slot", "artwork": "shop name", "building": "A", "of": 5, "box": box(4, 5)}, {"kind": "sign box", "building": "A", "side": "S", "box": box(3, 4)},
           {"kind": "roof", "building": "A", "box": box(13, 13)}]
    tree = {q["id"] for q in family(toy, {"A": [(-1e9, 4, "street"), (4, 7, 1), (7, 10, 2), (10, 13, 3), (13, 1e9, "roof")]})}
    assert [q["path"] for q in toy] == ["A/S/wall", "A/S/2/1/window", "A/S/2/1/window/sill", "A/S/2/2/window", "A/S/street/sign box/slot", "A/S/street/sign box", "A/roof/roof"] and "A/S/2/1" in tree
    assert len(pick(toy, "*/2/*/window")) == 2 and len(pick(toy, "S/2/1/window/sill")) == 1 and not pick(toy, "*/3/*/window")
    print("family tree: every part finds its place, and can be found by it")
