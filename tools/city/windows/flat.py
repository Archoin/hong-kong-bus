"""A quick look at every window seen straight on: python flat.py out.jpg [versions] [kinds…]"""
import sys; from PIL import Image; from windows import WIN, OUT, VERSIONS, count
n = int(sys.argv[2]) if len(sys.argv) > 2 else VERSIONS; K = sys.argv[3:] or list(WIN); w = 1900//min(n, 4) if len(K) < 4 else 1900//n; h = w*56//100; per = 1900//w; rows = -(-n//per)
s = Image.new('RGB', (1900, h*rows*len(K)))
for r, k in enumerate(K):
    for v in range(min(n, count(k)) if n <= 22 else n):
        im = Image.open(OUT/f'{k}_{v}_back.png').convert('RGBA')
        for l in ('mid','front'): im.alpha_composite(Image.open(OUT/f'{k}_{v}_{l}.png'))
        s.paste(im.convert('RGB').resize((w-5, h-5), Image.LANCZOS), (v%per*w, (r*rows+v//per)*h))
s.save(sys.argv[1], quality=90)
