#!/usr/bin/env python3
"""Original shop-sign atlas and street-sign placements for the physically based look.

Atlas: assets/city/materials/signs_atlas.png (RGB = sign face, A = neon/lit mask).
  Top half: 8 vertical cantilever signs (256 x 1024 cells).
  Bottom half: 32 horizontal fascia signs (512 x 128 cells, 4 x 8).
Placements: assets/map_data/signs.json, one row per sign, on surveyed facades
that face a named street. Shop names are invented combinations of common words;
text is rasterized with the locally installed macOS STHeiti font (not shipped)."""
import json, math, random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from shapely.geometry import shape, LineString, Point
from shapely.strtree import STRtree
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
FONT = '/System/Library/Fonts/STHeiti Medium.ttc'
NAMES = ['祥記', '興隆', '永發', '大昌', '合和', '福臨', '金城', '新華', '百利', '恆昌', '泰豐', '美華', '富貴', '好景', '天天', '利源', '德興', '同益', '寶來', '萬順']
TRADES = ['茶餐廳', '海味', '藥行', '金行', '眼鏡', '五金', '麵家', '粥店', '涼茶', '燒臘', '餅家', '參茸', '大押', '冰室', '酒家', '麻雀', '時裝', '找換', '腸粉', '牙科']
ENGLISH = {'茶餐廳': 'CAFE', '海味': 'DRIED SEAFOOD', '藥行': 'MEDICINE', '金行': 'GOLDSMITH', '眼鏡': 'OPTICAL', '五金': 'HARDWARE', '麵家': 'NOODLES',
           '粥店': 'CONGEE', '涼茶': 'HERBAL TEA', '燒臘': 'ROAST MEAT', '餅家': 'BAKERY', '參茸': 'GINSENG', '大押': 'PAWN', '冰室': 'ICE CAFE', '酒家': 'RESTAURANT',
           '麻雀': 'MAHJONG', '時裝': 'FASHION', '找換': 'MONEY EXCHANGE', '腸粉': 'RICE ROLLS', '牙科': 'DENTAL'}
# (background, text, border); neon styles have a dark face and bright tubes.
STYLES = [((176, 32, 30), (255, 226, 120), (255, 226, 120)), ((245, 240, 228), (190, 20, 25), (190, 20, 25)), ((20, 60, 140), (250, 250, 245), (250, 200, 60)),
          ((15, 15, 18), (255, 70, 150), (90, 220, 255)), ((15, 15, 18), (120, 255, 140), (255, 120, 40)), ((235, 200, 40), (25, 25, 25), (180, 30, 30)),
          ((15, 15, 18), (255, 240, 120), (255, 60, 60)), ((30, 110, 70), (255, 245, 210), (255, 245, 210))]
BUSY = ["Des Voeux Road", "Queen's Road", 'Hennessy Road', 'Lockhart Road', 'Jaffe Road', 'Johnston Road', 'Wing Lok Street', 'Bonham Strand', 'Jervois Street',
        'Wellington Street', 'Lyndhurst Terrace', 'Stanley Street', "D'Aguilar Street", 'Wan Chai Road', 'Fleming Road', 'Luard Road', 'Thomson Road',
        'Hollywood Road', 'Catchick Street', 'North Street', "Belcher's Street", 'Water Street', 'Queen Street', 'Centre Street', 'Wing Kut Street',
        'Hillier Street', 'Morrison Street', 'Second Street', 'Third Street', 'High Street', 'Spring Garden Lane', 'Tai Yuen Street', 'Cross Street',
        'Gilman', 'Cochrane Street', 'Gage Street', 'Graham Street', 'Peel Street', 'Hing Hon Road', 'Smithfield', 'Davis Street', 'Sai Woo Lane']


def glow(layer, radius):
    return Image.alpha_composite(layer.filter(ImageFilter.GaussianBlur(radius)), layer)


def cell(w, h, chars, english, style, vertical, rng):
    bg, fg, border = style
    neon = sum(bg) < 100
    face = Image.new('RGBA', (w, h), bg + (60 if neon else 150,))
    tubes = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(tubes)
    m = 14
    d.rounded_rectangle((m, m, w - m, h - m), radius=18, outline=border + (255,), width=8 if neon else 10)
    if vertical:
        size = min(int((h - 120) / len(chars)), w - 70)
        top = (h - size * len(chars)) // 2 - (20 if english else 0)
        f = ImageFont.truetype(FONT, size)
        for k, ch in enumerate(chars): d.text((w // 2, top + size * k + size // 2), ch, font=f, fill=fg + (255,), anchor='mm')
        if english: d.text((w // 2, h - 60), english[:9], font=ImageFont.truetype(FONT, 26), fill=fg + (255,), anchor='mm')
    else:
        size = min(h - 62, int((w - 70) / len(chars)))
        f = ImageFont.truetype(FONT, size)
        d.text((w // 2, h // 2 - (12 if english else 0)), chars, font=f, fill=fg + (255,), anchor='mm')
        if english: d.text((w // 2, h - 36), english, font=ImageFont.truetype(FONT, 17), fill=fg + (255,), anchor='mm')
    lit = glow(tubes, 7 if neon else 2)
    out = Image.alpha_composite(face, lit)
    if rng.random() < 0.5:  # faint rain streaks, blended over the face (alpha kept)
        dirt = Image.new('RGBA', (w, h), (0, 0, 0, 0)); streak = ImageDraw.Draw(dirt)
        for _ in range(18):
            x = rng.randrange(w); y = rng.randrange(h // 2, h); streak.line((x, y, x, min(h, y + rng.randrange(20, h // 3))), fill=(40, 35, 30, 255), width=rng.randrange(2, 6))
        dirt = dirt.filter(ImageFilter.GaussianBlur(2))
        rgb = Image.blend(out.convert('RGB'), Image.composite(dirt.convert('RGB'), out.convert('RGB'), dirt.getchannel('A')), 0.18)
        rgb.putalpha(out.getchannel('A')); out = rgb
    return out


def atlas():
    rng = random.Random(1842)
    im = Image.new('RGBA', (2048, 2048), (0, 0, 0, 0))
    for k in range(8):
        name = rng.choice(NAMES); trade = rng.choice(TRADES)
        chars = name + trade if len(name + trade) <= 5 else name + trade[:2]
        im.paste(cell(256, 1024, chars, ENGLISH[trade] if rng.random() < .4 else '', STYLES[k % len(STYLES)], True, rng), ((k % 8) * 256, (k // 8) * 1024))
    for k in range(32):
        name = rng.choice(NAMES); trade = rng.choice(TRADES)
        im.paste(cell(512, 128, name + trade, ENGLISH[trade], STYLES[(k * 3 + 1) % len(STYLES)], False, rng), ((k % 4) * 512, 1024 + (k // 4) * 128))
    out = ROOT / 'assets/city/materials/signs_atlas.png'
    im.save(out); print('atlas', out)


def placements():
    rng = random.Random(77)
    district = json.loads((ROOT / 'assets/map_data/district.json').read_text())
    rows = [b for p in sorted((ROOT / 'tools/source/city/blocks').glob('block_*.json')) for b in json.loads(p.read_text())['buildings']]
    polys = [shape(b['clipped_geometry']) for b in rows]
    # Clipped footprints can be collections; keep their polygon parts only.
    polys = [p if p.geom_type in ('Polygon', 'MultiPolygon') else unary_union([g for g in getattr(p, 'geoms', []) if g.geom_type in ('Polygon', 'MultiPolygon')]) for p in polys]
    keep = [i for i, p in enumerate(polys) if not p.is_empty]
    tree = STRtree([polys[i] for i in keep])
    signs = []; taken = []
    for e in district['edges']:
        name = e.get('name') or ''
        if not name or e['width'] < 6.5: continue
        busy = any(s in name for s in BUSY)
        if not busy and rng.random() > 0.3: continue
        a = (e['a'][0], e['a'][2]); b = (e['b'][0], e['b'][2]); L = math.dist(a, b)
        if L < 4: continue
        tx, tz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        step = 7.5 if busy else 13.0
        s = rng.uniform(0, step)
        while s < L:
            for side in (-1, 1):
                if rng.random() > (0.8 if busy else 0.45): continue
                nx, nz = -tz * side, tx * side
                px, pz = a[0] + tx * s, a[1] + tz * s
                start = (px + nx * e['width'] * .5, pz + nz * e['width'] * .5)
                ray = LineString([start, (start[0] + nx * 9, start[1] + nz * 9)])
                best = None
                for j in tree.query(ray):
                    i = keep[int(j)]; hit = ray.intersection(polys[i].boundary)
                    if hit is None or hit.is_empty: continue
                    pts = [hit] if hit.geom_type == 'Point' else [g for g in getattr(hit, 'geoms', []) if g.geom_type == 'Point']
                    for q in pts:
                        d = Point(start).distance(q)
                        if best is None or d < best[0]: best = (d, i, q)
                if best is None: continue
                d, i, q = best
                row = rows[i]; height = row['height']
                if height < 9 or any(math.dist((q.x, q.y), t) < 3.2 for t in taken): continue
                taken.append((q.x, q.y))
                yaw = math.atan2(-nx, -nz)  # quad +Z faces back toward the street
                ground = row['ground']
                if height < 85 and rng.random() < (0.6 if busy else 0.35):
                    # Cantilever: perpendicular to the facade, out over the pavement.
                    hgt = rng.choice([3.2, 4.2, 5.4, 6.6]); width = hgt / 4
                    bottom = ground + rng.uniform(4.5, max(4.6, min(height - hgt - .5, 16)))
                    if bottom + hgt > ground + height: continue
                    out = min(d - .3, width * .5 + rng.uniform(.4, 1.4))
                    signs.append({'k': 0, 'cell': rng.randrange(8), 'p': [round(q.x - nx * out, 2), round(bottom + hgt / 2, 2), round(q.y - nz * out, 2)],
                                  'yaw': round(yaw + math.pi / 2, 4), 'w': round(width, 2), 'h': hgt, 'lit': rng.random() < .85})
                else:
                    width = rng.uniform(3.5, 7.0)
                    signs.append({'k': 1, 'cell': rng.randrange(32), 'p': [round(q.x - nx * .18, 2), round(ground + rng.uniform(3.4, 4.4), 2), round(q.y - nz * .18, 2)],
                                  'yaw': round(yaw, 4), 'w': round(width, 2), 'h': round(width / 4, 2), 'lit': rng.random() < .7})
            s += step * rng.uniform(.7, 1.3)
    (ROOT / 'assets/map_data/signs.json').write_text(json.dumps({'atlas': 'res://assets/city/materials/signs_atlas.png', 'signs': signs}, separators=(',', ':')))
    print('signs', len(signs), 'vertical', sum(s['k'] == 0 for s in signs))


if __name__ == '__main__':
    atlas(); placements()
