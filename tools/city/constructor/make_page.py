"""Write the building constructor page: outlines, ground, streets and photo sheets put into page.html.

  .venv-city/bin/python tools/city/constructor/make_page.py [--data-only]      the page, for BLOCKS
  .venv-city/bin/python tools/city/constructor/make_page.py --test             data for test.mjs: the TEST blocks, flat and steep
  .venv-city/bin/python tools/city/constructor/make_page.py --block block_-1_3  a page for one other block

Reads saved Lands Department data only; fetches nothing. The page holds real shop names in its photos, so it goes to captures/ (git-ignored).
"""
import argparse
import base64
import io
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from scipy.ndimage import distance_transform_edt
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / "tools/city"), str(ROOT / "tools/city/prototypes")]
import build_shells as B  # noqa: E402
import integrity as I  # noqa: E402
import layout as L  # noqa: E402
import streets  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402

BLOCKS = ["block_-8_-2", "block_-7_-2", "block_-6_-2"]
ROUND = [f"block_{i}_{j}" for i in range(-9, -4) for j in (-3, -1)] + ["block_-9_-2", "block_-5_-2"]
TEST = ["block_-7_-2", "block_-1_3", "block_1_3", "block_-10_-1", "block_-8_-2", "block_-6_-2"]
OUT = ROOT / "captures/constructor"
CX, CZ = -650, -150                                                             # middle of the map; all points are relative to it
X0, X1, Z0, Z1 = -900, -400, -300, 0                                           # streets shown, whole tiles
FAR = -850, -450, -250, -50                                                    # neighbours shown

BESIDE = 0.4                                                                    # m, how far outside a wall the land still counts as under the building


def one_block(block):
    """Set the map to one block and the eight round it."""
    global BLOCKS, ROUND, CX, CZ, X0, X1, Z0, Z1, FAR
    i, j = map(int, re.findall(r"-?\d+", block))
    BLOCKS, ROUND = [block], [f"block_{i + a}_{j + c}" for a in (-1, 0, 1) for c in (-1, 0, 1) if a or c]
    CX, CZ = 100 * i + 50, 100 * j + 50
    X0, X1, Z0, Z1 = CX - 150, CX + 150, CZ - 150, CZ + 150
    FAR = CX - 110, CX + 110, CZ - 110, CZ + 110


def ring(p):
    return [[round(x - CX, 2), round(z - CZ, 2)] for x, z in p.exterior.coords[:-1]]


def buildings():
    skip, rows = set(I.not_buildings()), []
    for block in BLOCKS + ROUND:
        try:
            found = B.placements.manifest(block)["buildings"]
        except (FileNotFoundError, KeyError):
            continue
        for r in found:
            p = L.outline(r)
            if r["id"] not in skip and (block in BLOCKS or FAR[0] - 40 < p.centroid.x < FAR[1] + 40 and FAR[2] - 40 < p.centroid.y < FAR[3] + 40):
                lo, hi = L.base(r)
                rows.append({"id": r["id"], "poly": p, "base": lo, "top": hi, "row": r, "block": block})
    shares, out, far, g = L.trim(rows), [], [], GroundFacts()
    specs = {}
    for q in rows:
        block, p = q["block"], shares[q["id"]]
        row = {"id": q["id"], "ring": ring(p), "height": round(q["top"] - q["base"], 2), "ground": round(q["base"], 2)}
        if block in BLOCKS:
            if block not in specs:
                f = ROOT / f"tools/source/city/parametric/{block}.json"
                specs[block] = json.loads(f.read_text())["buildings"] if f.exists() else {}
            s = specs[block].get(q["id"])
            if s:
                row["face"] = round(-s["axis_deg"] % 360, 1)
                t = max(s["tiers"], key=lambda t: t["y"][1] - t["y"][0])
                row["survey"] = {"wall": t["wall"], "trim": t.get("trim"), "accent": t.get("accent"), "glass": t.get("glass"), "ground": s["ground"]["h"], "base": s["ground"]["wall"], "fh": round(t["fh"], 2)}
            x, z = np.array(p.exterior.coords[:-1]).T
            pavement = float(np.nanmax(g.height(x, z)))
            if q["base"] < pavement + 3:
                row["posts"] = [{**c, "ring": [[round(a - CX, 2), round(b - CZ, 2)] for a, b in c["ring"]]} for c in L.posts(q["row"], p, pavement)]
            row["keep"] = L.kept(q["id"])
            out.append({**row, "block": block})
        elif FAR[0] < p.centroid.x < FAR[1] and FAR[2] < p.centroid.y < FAR[3]:
            far.append(row)
    return out, far


def smooth(h, open_):
    """Fill the open points so that each is the mean of its four neighbours."""
    n, k = int(open_.sum()), np.full(h.shape, -1)
    k[open_] = np.arange(n)
    j, i = np.nonzero(open_)
    count, b, rows, cols = np.zeros(n), np.zeros(n), [], []
    for dj, di in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        a, c = j + dj, i + di
        ok = (a >= 0) & (c >= 0) & (a < h.shape[0]) & (c < h.shape[1])
        me, a, c = np.arange(n)[ok], a[ok], c[ok]
        count[me] += 1
        free = open_[a, c]
        rows.append(me[free])
        cols.append(k[a, c][free])
        np.add.at(b, me[~free], h[a, c][~free])
    r, c = np.concatenate(rows), np.concatenate(cols)
    out = h.copy()
    out[open_] = spsolve((diags(count) - coo_matrix((np.ones(len(r)), (r, c)), (n, n))).tocsc(), b)
    return out


def ground(shown):
    """Heights and surface classes every half metre, as the streets were built, for the rules and the map; and the land under the buildings shown.

    The survey guesses the land under a building, and where the building is cut into a slope that guess comes out through its walls. So under a
    building the land runs smoothly between the places beside it: never higher than the highest of them. Pavements and roads stay as they are."""
    g = GroundFacts()
    x, z = np.meshgrid(np.arange(X0, X1 + .5, .5), np.arange(Z0, Z1 + .5, .5))
    h = np.asarray(g.height(x.ravel(), z.ravel()), float).reshape(x.shape)
    h = np.where(np.isfinite(h), h, np.nanmedian(h))
    c = np.asarray(g.cls(x.ravel(), z.ravel())).reshape(x.shape).astype(np.uint8)
    tiles = [(i, j) for i in range(X0 // 100, X1 // 100) for j in range(Z0 // 100, Z1 // 100)]
    inside = shapely.contains_xy(shapely.union_all([shapely.Polygon(b["ring"]) for b in shown]), x - CX, z - CZ)
    walk = np.isin(c, (2, 6, 7))
    look = walk | (c == 0)
    y, kind = np.zeros(h.shape), np.zeros(h.shape, np.uint8)
    y[look], kind[look] = streets.paved(tiles, x[look], z[look])                # as drawn: landings.py made it level (rule 21), aprons.py ran it on to the walls (rule 20)
    drawn = kind > 0
    h = np.where(drawn, y, h)
    c = np.where(drawn & ~walk & ~inside, kind, c)                              # what lies under a building is no public pavement
    built = shapely.union_all([shapely.Polygon(b["ring"]).buffer(BESIDE, join_style="mitre") for b in shown])
    shapely.prepare(built)
    under = shapely.contains_xy(built, x - CX, z - CZ)
    h = smooth(h, under & ~np.isin(c, (1, 2, 6, 7, 8)))
    away, at = distance_transform_edt(~np.isin(c, (1, 2, 6, 7, 8)), sampling=.5, return_indices=True)
    side, edge = h[at[0], at[1]], away                                          # the nearest pavement or road: its height and how far it is
    low = side + np.maximum(edge - np.where(inside, 8, 1.5), 0) * 1.5           # behind a front on the pavement the land stays level, then climbs. Nobody sees it
    h = np.where(under & (edge > 0), np.minimum(h, low), h)                     # inside, and its big triangles would otherwise lift a hill through the shops
    h = np.where(drawn, y, h)                                                   # but a front that stands back stands on the paving in front of it
    return {"x0": X0 - CX, "z0": Z0 - CZ, "step": .5, "nx": x.shape[1], "nz": x.shape[0], "h": streets.pack(np.round(np.clip(h, 0, 650) * 100).astype("<u2")), "c": streets.pack(c),
            "flights": streets.flights(tiles, CX, CZ) + streets.ledges(tiles, CX, CZ, {"h": h, "built": built}, X0 - CX, Z0 - CZ)}, {"h": h, "c": c, "under": under, "built": built, "side": side, "edge": edge}


def surface(land):
    """The streets as the game draws them, whole tiles."""
    tiles = [(i, j) for i in range(X0 // 100, X1 // 100) for j in range(Z0 // 100, Z1 // 100)]
    return {**streets.streets(tiles, CX, CZ, X0 - CX, Z0 - CZ, land), "paving": streets.paving(X0, Z0, X1, Z1, CX, CZ, land)}


def test_data(block):
    one_block(block)
    near, far = buildings()
    f = OUT / "test" / f"{block}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"buildings": near, "far": far, "ground": ground(near + far)[0]}, separators=(",", ":")))
    return f"{block}: {len(near)} buildings, {len(far)} neighbours, {sum(len(b['posts']) for b in near if 'posts' in b)} columns in the survey"


def sheets(ids):
    """The Lands Department model of each building, seen from its sides, as saved earlier."""
    from PIL import Image
    out = {}
    for i in ids:
        f = ROOT / f"captures/parametric/refs_-7_-2/{i}.png"
        if f.exists():
            im = Image.open(f).convert("RGB")
            im.thumbnail((1300, 1300))
            b = io.BytesIO()
            im.quantize(96, dither=Image.Dither.FLOYDSTEINBERG).save(b, "PNG", optimize=True)
            out[i] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    return out


# style, file, box to show (left, top, right, bottom as shares), what it shows
PHOTOS = [
    ("Strip tenement", "refs_commons/07.jpg", (0, 0, 1, 1), "Window strips over pink panels, pale floor lines, awnings."),
    ("Ribbed and paired tenements", "refs_commons/01.jpg", (0, 0, 1, 1), "Crimson panels between grey ribs. Beside it, three-pane windows in pairs."),
    ("Box-front tenement", "refs_commons/00.jpg", (0, 0, 1, 1), "Upper floors stand out over the shops. Blue and white boxes, washing."),
    ("Corner house", "refs_soho189/s3.jpg", (.55, 0, 1, 1), "White wall, cut-off corner, a teal hood over each window, a canopy over the shops."),
    ("Banded slab block", "refs_commons/05.jpg", (0, 0, 1, 1), "Long white block with a grey band under each row of windows."),
    ("Balcony tower", "refs_soho189/s1.jpg", (0, 0, 1, 1), "Pale piers, balconies, a podium with shops."),
    ("Dark tower", "refs_soho189/s7.jpg", (0, 0, 1, 1), "Black metal ribs, dark glass strips."),
    ("Podiums", "refs_soho189/s6.jpg", (0, 0, 1, 1), "Shop glass, a louvre band, blue glass, planting on the edge."),
    ("Sheet shelters and washing", "refs_commons/09.jpg", (0, 0, 1, 1), "What owners add to their windows."),
    ("Condensers on brackets", "refs_commons/06.jpg", (0, 0, 1, 1), "Triangular brackets, pipes on the wall."),
]


def references():
    from PIL import Image
    credit = {}
    for folder in ("refs_commons", "refs_soho189"):
        for r in json.loads((ROOT / f"captures/parametric/{folder}/sources.json").read_text()):
            credit[f"{folder}/{r['file']}"] = r
    out = []
    for title, name, box, what in PHOTOS:
        im = Image.open(ROOT / "captures/parametric" / name).convert("RGB")
        im = im.crop([round(v * (im.width, im.height)[i % 2]) for i, v in enumerate(box)])
        im.thumbnail((520, 520))
        b = io.BytesIO()
        im.quantize(128, dither=Image.Dither.FLOYDSTEINBERG).save(b, "PNG", optimize=True)
        r = credit[name]
        out.append({"t": title, "what": what, "url": r["url"], "by": f"{r['by']}, {r['date'][:10]}, {r['lic']}", "img": "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()})
    b = "Lands Department 3D Visualisation Map, saved survey model"
    for title, i, what in (("Composite block", "B330571653001063C0", "Brown wall with red-brown hoods on every floor."), ("Bay-window tower", "B330341649301063C0", "Green glass, cream tiled piers, small bathroom windows in columns.")):
        out.append({"t": title, "what": what, "url": "", "by": b, "img": sheets([i])[i]})
    return out


def kept(name, make, sources):
    """Pictures take most of the time: made once, and again only when their sources change."""
    f, stamp = OUT / name, [[str(p.name), p.stat().st_mtime] for p in sources]
    if f.exists():
        old = json.loads(f.read_text())
        if old["stamp"] == stamp:
            return old["made"]
    made = make()
    new = f.with_name(f"{f.name}.{os.getpid()}")                                # pages are made side by side: never leave a half-written file for another one to read
    new.write_text(json.dumps({"stamp": stamp, "made": made}, ensure_ascii=False))
    new.replace(f)
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-only", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--block")
    a = ap.parse_args()
    if a.test:
        with ProcessPoolExecutor(len(TEST)) as pool:
            print(*pool.map(test_data, TEST), sep="\n")
        return
    if a.block:
        one_block(a.block)
    name = f"_{a.block}" if a.block else ""
    near, far = buildings()
    grid, land = ground(near + far)
    import hang
    data = {"buildings": near, "far": far, "ground": grid, "streets_named": hang.streets((X0, X1, Z0, Z1), (CX, CZ))}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"data{name}.json").write_text(json.dumps(data, separators=(",", ":")))
    print(len(near), "buildings,", len(far), "neighbours round them,", round((OUT / f"data{name}.json").stat().st_size / 1024), "kB")
    if a.data_only:
        return
    tuned = HERE / "tuned.json"
    data["streets"] = surface(land)
    data["tuned"] = json.loads(tuned.read_text()) if tuned.exists() else {}
    page = (HERE / "page.html").read_text()
    for mark, text in (("/*BUILDER*/", (HERE / "builder.js").read_text()), ("/*SITE*/", (HERE / "site.js").read_text()), ("/*HANG*/", (HERE / "hang.js").read_text()), ('"STOCK"', (HERE / "sign_stock.json").read_text()), ('"DATA"', json.dumps(data, separators=(",", ":"))),
                       ('"SHEETS"', json.dumps(kept(f"sheets{name}.json", lambda: sheets([b["id"] for b in near]), sorted((ROOT / "captures/parametric/refs_-7_-2").glob("*.png"))))), ('"REFS"', json.dumps(kept("references.json", references, [Path(__file__)]), ensure_ascii=False))):
        assert page.count(mark) == 1, mark
        page = page.replace(mark, text)
    (OUT / f"index{name}.html").write_text(page)
    print("page", round((OUT / f"index{name}.html").stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
