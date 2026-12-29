"""Write the building constructor page: outlines, ground, streets and photo sheets put into page.html.

  .venv-city/bin/python tools/city/constructor/make_page.py [--data-only]

Reads saved Lands Department data only; fetches nothing. The page holds real shop names in its photos, so it goes to captures/ (git-ignored).
"""
import base64
import io
import json
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "tools/city"), str(ROOT / "tools/city/prototypes")]
import build_shells as B  # noqa: E402
import integrity as I  # noqa: E402
from ground_facts import GroundFacts  # noqa: E402
from shapely.geometry import shape  # noqa: E402

BLOCKS = ["block_-8_-2", "block_-7_-2", "block_-6_-2"]
ROUND = [f"block_{i}_{j}" for i in range(-9, -4) for j in (-3, -1)] + ["block_-9_-2", "block_-5_-2"]
OUT = ROOT / "captures/constructor"
CX, CZ = -650, -150                                                             # middle of the map; all points are relative to it
X0, X1, Z0, Z1 = -840, -460, -285, -15                                         # ground shown
FAR = -850, -450, -250, -50                                                    # neighbours shown


def largest(geometry):
    p = shape(geometry).buffer(0)
    return max(p.geoms, key=lambda q: q.area) if hasattr(p, "geoms") else p


def ring(p):
    return [[round(x - CX, 2), round(z - CZ, 2)] for x, z in p.exterior.coords[:-1]]


def buildings():
    skip, out, far = set(I.not_buildings()), [], []
    for block in BLOCKS + ROUND:
        try:
            rows = B.placements.manifest(block)["buildings"]
        except (FileNotFoundError, KeyError):
            continue
        spec_file = ROOT / f"tools/source/city/parametric/{block}.json"
        spec = json.loads(spec_file.read_text())["buildings"] if spec_file.exists() else {}
        for r in rows:
            if r["id"] in skip:
                continue
            p, s = largest(r["footprint_geometry"]), spec.get(r["id"])
            row = {"id": r["id"], "ring": ring(p), "height": round(r["height"], 2), "ground": round(s["base_hkpd"] if s else r["ground"], 2)}
            if block in BLOCKS:
                if s:
                    row["face"] = round(-s["axis_deg"] % 360, 1)
                    t = max(s["tiers"], key=lambda t: t["y"][1] - t["y"][0])
                    row["survey"] = {"wall": t["wall"], "trim": t.get("trim"), "accent": t.get("accent"), "glass": t.get("glass"), "ground": s["ground"]["h"], "base": s["ground"]["wall"], "fh": round(t["fh"], 2)}
                out.append({**row, "block": block})
            elif FAR[0] < p.centroid.x < FAR[1] and FAR[2] < p.centroid.y < FAR[3]:
                far.append(row)
    return out, far


def ground():
    g = GroundFacts()
    x, z = np.meshgrid(np.arange(X0, X1 + 1.0), np.arange(Z0, Z1 + 1.0))
    h = np.asarray(g.height(x.ravel(), z.ravel()), float).reshape(x.shape)
    c = np.asarray(g.cls(x.ravel(), z.ravel())).reshape(x.shape).astype(np.uint8)
    h = np.where(np.isfinite(h), h, np.nanmedian(h))
    pack = lambda a: base64.b64encode(zlib.compress(a.tobytes(), 9)).decode()
    return {"x0": X0 - CX, "z0": Z0 - CZ, "nx": x.shape[1], "nz": x.shape[0], "h": pack(np.round(np.clip(h, 0, 650) * 100).astype("<u2")), "c": pack(c)}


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
    f.write_text(json.dumps({"stamp": stamp, "made": made}, ensure_ascii=False))
    return made


def main():
    near, far = buildings()
    data = {"buildings": near, "far": far, "ground": ground()}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "data.json").write_text(json.dumps(data, separators=(",", ":")))
    print(len(near), "buildings,", len(far), "neighbours round them,", round((OUT / "data.json").stat().st_size / 1024), "kB")
    if "--data-only" in sys.argv:
        return
    tuned = HERE / "tuned.json"
    data["tuned"] = json.loads(tuned.read_text()) if tuned.exists() else {}
    page = (HERE / "page.html").read_text()
    for mark, text in (("/*BUILDER*/", (HERE / "builder.js").read_text()), ("/*SITE*/", (HERE / "site.js").read_text()), ('"DATA"', json.dumps(data, separators=(",", ":"))),
                       ('"SHEETS"', json.dumps(kept("sheets.json", lambda: sheets([b["id"] for b in near]), sorted((ROOT / "captures/parametric/refs_-7_-2").glob("*.png"))))), ('"REFS"', json.dumps(kept("references.json", references, [Path(__file__)]), ensure_ascii=False))):
        assert page.count(mark) == 1, mark
        page = page.replace(mark, text)
    (OUT / "index.html").write_text(page)
    print("page", round((OUT / "index.html").stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
