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
if __name__=='__main__':
    import argparse, math
    parser=argparse.ArgumentParser();parser.add_argument('--city-clay',action='store_true');parser.add_argument('--city-backface',action='store_true');args=parser.parse_args()
    if args.city_backface:
        OUT=ROOT/'captures/city_geometry'
        files=sorted(OUT.glob('stop_*_backface_day.png'))
        if files:sheet(files,[p.stem for p in files],OUT/'backface_stops.png',math.ceil(len(files)/2))
        files=[OUT/(n+'_backface_day.png') for n in ['block','aerial_hollywood','aerial_central']]
        if all(p.exists() for p in files):sheet(files,[p.stem for p in files],OUT/'backface_aerials.png',2)
    elif args.city_clay:
        OUT=ROOT/'captures/city_geometry'
        for name,pattern in [('street_board','stop_*_clay_day.png'),('sheet_board','sheet_*_clay_day.png'),('overlay_board','overlay_*.png')]:
            files=sorted(OUT.glob(pattern))
            if files:sheet(files,[p.stem for p in files],OUT/(name+'.png'),math.ceil(len(files)/2))
        files=[OUT/(n+'_clay_day.png') for n in ['harbour','hill','bonham_reverse','hollywood','tram','overview']]
        sheet(files,[p.stem for p in files],OUT/'overview_board.png',3)
        sheet([OUT/'roads_before.png',OUT/'roads_after.png'],['Original widths','Measured widths'],OUT/'road_width_board.png',1)
        import json
        reasons={r['id']: ', '.join(r['reasons']) for r in json.loads((ROOT/'assets/city/review_flags.json').read_text())}
        files=sorted((OUT/'flags').glob('flag_*_clay_day.png'))
        for start in range(0,len(files),12):
            group=files[start:start+12]
            labels=[p.stem.removeprefix('flag_').removesuffix('_clay_day') for p in group]
            labels=[label+' · '+reasons.get(label,'') for label in labels]
            sheet(group,labels,OUT/'flags'/('board_%02d.png'%(start//12+1)),math.ceil(len(group)/2))

    else:
        sheet([OUT/f'bonham_reverse_{look}_{time}.png' for time in ['day','night'] for look in ['a','b']],['A · Flat toon / day','B · Brushed / day','A · Flat toon / night','B · Brushed / night'],OUT/'look_comparison.png',2)
