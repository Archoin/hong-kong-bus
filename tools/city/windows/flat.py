"""A quick look at every window seen straight on, all versions on one sheet: python flat.py out.jpg"""
import sys; from PIL import Image; from windows import WIN, OUT
s = Image.new('RGB', (4*620, 4*350)); i = 0
for k in WIN:
    for v in (0,1):
        im = Image.open(OUT/f'{k}_{v}_back.png').convert('RGBA')
        for l in ('mid','front'): im.alpha_composite(Image.open(OUT/f'{k}_{v}_{l}.png'))
        s.paste(im.convert('RGB').resize((615,345)), (i%4*620, i//4*350)); i += 1
s.save(sys.argv[1])
