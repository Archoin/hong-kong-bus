#!/usr/bin/env python3
"""Original flat and brushed facade/sign atlases. No photographic inputs."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import random
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'assets/city/materials'; OUT.mkdir(parents=True,exist_ok=True)
SHOPS=[('晨光茶舍','DAWN TEA'),('暖巷麵家','WARM LANE NOODLES'),('晴日海味','SUNNY DRIED SEAFOOD'),('青瓦雜貨','JADE TILE STORE'),('金葉藥材','GOLD LEAF HERBS'),('小街餅屋','LITTLE STREET BAKERY')]
FONT='/System/Library/Fonts/STHeiti Medium.ttc'
for look in ['a','b']:
    im=Image.new('RGB',(2048,2048),(225,218,199)); d=ImageDraw.Draw(im)
    # Bottom half in glTF UV space: repeated original plaster/tile window bay.
    d.rectangle((0,1024,2047,2047),fill=(220,217,205))
    for x in range(0,2048,128): d.line((x,1024,x,2048),fill=(197,196,185),width=3)
    for y in range(1024,2048,128): d.line((0,y,2048,y),fill=(197,196,185),width=3)
    d.rectangle((250,1230,1780,1840),fill=(73,107,113))
    for x in [270,1000,1750]: d.rectangle((x,1230,x+35,1840),fill=(192,198,184))
    d.rectangle((250,1570,1780,1600),fill=(195,198,185))
    if look=='b':
        rng=random.Random(493)
        for _ in range(85000):
            x=rng.randrange(2048);y=rng.randrange(1024,2048)
            c=im.getpixel((x,y));v=rng.randint(-23,14)
            d.line((x,y,x+rng.randrange(1,9),y),fill=tuple(max(0,min(255,k+v)) for k in c))
        for _ in range(3500):
            x=rng.randrange(2048);y=rng.randrange(1024,2048)
            c=im.getpixel((x,y));v=rng.randint(-30,20)
            d.rectangle((x,y,min(2047,x+rng.randrange(12,70)),min(2047,y+rng.randrange(4,25))),fill=tuple(max(0,min(255,k+v)) for k in c))
    accents=['#783e35','#356557','#b08138','#304f67','#6b4b50','#54726b']
    for i,(zh,en) in enumerate(SHOPS):
        x=(i%3)*682;y=(i//3)*512
        d.rectangle((x,y,x+681,y+511),fill=accents[i])
        d.rounded_rectangle((x+18,y+25,x+664,y+486),radius=12,outline='#e5cf97',width=9)
        d.text((x+341,y+180),zh,font=ImageFont.truetype(FONT,103),fill='#fff0c5',anchor='mm')
        d.text((x+341,y+345),en,font=ImageFont.truetype(FONT,34),fill='#fff0c5',anchor='mm')
    im.save(OUT/f'atlas_{look}.png')
print('original atlases written')
