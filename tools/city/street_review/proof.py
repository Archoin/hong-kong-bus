from atlas_kit import out, json, math, Image, ImageDraw
items = json.loads((out/'catalog.json').read_text())
col, w = 4, 320
h=int(w*880/1280)
img=Image.new('RGB',(w*col,(h+22)*math.ceil(len(items)/col)),'#111923')
draw=ImageDraw.Draw(img)
for i,r in enumerate(items):
    id=r['id']
    slot='n0' if id[0]=='S' and id not in ['S09','S10'] else 'd0'
    x=i%col*w
    y=i//col*(h+22)
    src=out/f'frames/{id}{slot}.jpg'
    if src.exists():img.paste(Image.open(src).resize((w,h)),(x,y))
    draw.text((x+12,y+h+2),id,fill='#92f4df')
img.save(out/'signs.jpg',quality=92)
