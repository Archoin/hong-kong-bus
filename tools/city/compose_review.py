#!/usr/bin/env python3
"""Arrange fixed-camera captures without altering their scene content."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'captures/city_v0'
font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',24)
def sheet(files,labels,path,rows):
    result=Image.new('RGB',(1440,rows*490),'#17252a')
    draw=ImageDraw.Draw(result)
    for i,(file,label) in enumerate(zip(files,labels)):
        x=(i%2)*720;y=(i//2)*490
        draw.text((x+18,y+8),label,font=font,fill='#f3e7ce')
        im=Image.open(file).convert('RGB').resize((720,450),Image.Resampling.LANCZOS)
        result.paste(im,(x,y+40))
    result.save(path)
sheet([OUT/f'bonham_reverse_{look}_{time}.png' for time in ['day','night'] for look in ['a','b']],['A · Flat toon / day','B · Brushed / day','A · Flat toon / night','B · Brushed / night'],OUT/'look_comparison.png',2)
sheet([OUT/'compatibility/map_bonham.png',OUT/'forward_plus/map_bonham.png'],['Existing city · Compatibility','Existing city · Forward+'],OUT/'renderer_comparison.png',1)
