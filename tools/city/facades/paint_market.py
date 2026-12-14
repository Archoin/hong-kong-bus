"""Original brick, ashlar, bronze and shop glass in survey space."""
import math

from market_bays import openings


def paint(cv, side, ppm, rng, label, draw_text, shops):
    # LandsD local origin is not quite at the centre of the rotated bounds.
    left = dict(S=-13.673, N=-13.702, E=-24.884, W=-25.333)[side]

    def point(u, z):
        return round((u-left)*ppm), cv.h-round(z*ppm)

    def rect(l, b, r, t, colour, relief=155):
        cv.rect(*point(l,t), *point(r,b), colour, .69, .04, 0, (0,0,0), relief)

    stone, shade = (218,198,167), (146,122,104)
    frame = (39,37,33)
    # Headers alternate with stretchers. Dampen brickwork below ledges.
    for row in range(math.ceil(cv.h/ppm/.09)):
        h = .09*row
        u = left - (row % 2)*.183
        for i in range(int(cv.w/ppm/.12)+3):
            w = .12 if i%2 else .245
            level = rng.uniform(.87,1.08)
            if min(abs(h-z) for z in (2.18, 6.72, 13.06, 17.14)) < .21:
                level *= .85
            x,y = point(u,h+.09)
            a,b = point(u+w,h)
            cv.da.rectangle((x,y,a-1,b-1), tuple(int(level*c) for c in (146,63,49)))
            cv.dh.rectangle((x,y,a-1,b-1), int(144*level))
            cv.da.line([(x,b-1),(x,y),(a-1,y)], (168,115,90))
            cv.dh.line([(x,b-1),(x,y),(a-1,y)], 119)
            u += w
            if u > left + cv.w/ppm:
                break
    for j in range(5):
        for i in range(-24,24):
            x = i*1.18+j%2*.59
            v = rng.uniform(.91,1)
            rect(x,j*.47,x+1.16,j*.47+.45,tuple(int(v*c) for c in stone))
    end = side in 'SN'
    for h in [13.06, 17.1] if end else [13.06]:
        rect(-26,h-.09,26,h,shade)
        rect(-26,h,26,h+.31,stone)
    if end:
        for x in [-12.82,-4.18,4.18,12.82]:
            for i in range(5):
                rect(x-.72,13.49+i*1.1,x+.72,14.01+i*1.1,stone)
        rect(-3.71,6.81,3.71,13.22,stone)
        rect(-3.71,6.81,3.71,7.02,shade)
        draw_text(cv,*point(-3.48,8.12),*point(3.48,7.04),label['zh'],label['en'],
                  (84,40,28),bg_rgb=stone,style='metallic_3d')
    else:
        rect(-14.89,6.78,14.89,7.25,stone)
        if side == 'E':
            for i in range(6):
                x = -14.86+5.95*i
                for j in range(4):
                    rect(max(-14.86,x-1.04),.75+j*.94,min(14.98,x+1.04),1.2+j*.94,stone)
        for x in (-23.95,-15.36,15.44,24.0):
            for i in range(5):
                rect(x-.58,13.49+i*1.1,x+.58,14.01+i*1.1,stone)

    for b in openings(side):
        x,base,h,r,rise,_,kind = b
        shop = kind in ('door','shop','portal')
        glow = rng.uniform(.53,.91) if shop else rng.choice((.04,.16,.37,.58))
        light = tuple(round(c*glow) for c in (255,192,115))
        rect(x-r-.025,base,x+r+.025,h+.02,frame)
        cv.glass_pane(*point(x-r+.07,h-.05), *point(x+r-.07,base+.08),
                      (49,64,71),.15,.24,glow,light,rng,is_shop=shop,shop_kind='cafe')
        def arch(inset):
            return [point(x+(r-inset)*math.cos(a*math.pi/24),h+(rise-inset)*math.sin(a*math.pi/24))
                    for a in range(25)]
        for draw,outer,inner in [(cv.da,frame,(64,77,80)),(cv.de,(0,0,0),light),
                                 (cv.dp,(111,90,0),(48,52,int(glow*255))),(cv.dh,122,65)]:
            draw.polygon(arch(0),outer)
            draw.polygon(arch(.085),inner)
        for i in range(1,6):
            a = i*math.pi/6
            line = [point(x,h),point(x+math.cos(a)*r,h+math.sin(a)*rise)]
            cv.da.line(line,frame,max(1,round(.046*ppm)))
            cv.de.line(line,(0,0,0),max(1,round(.05*ppm)))
        for i in range(1,4):
            u = x+r*(i/2-1)
            rect(u-.022,base,u+.022,h,frame)
        rect(x-r,h-.052,x+r,h+.052,frame)
        if not shop:
            rect(x-r,(base+h)*.5,x+r,(base+h)*.5+.05,frame)
        else:
            rect(x-r,base,x+r,base+.24,frame)

        if kind == 'shop':
            # Different trades behind the ironwork. Reuse only approved
            # Traditional Chinese fiction, never the labels on reference photos.
            i = round((x+11.9)/5.95)
            trade = ('美香老餅家','永發洋服公司','旺記冰室','寶信金行珠寶','明珠眼鏡中心')[i]
            shop = next(s for s in shops if s['zh'] == trade)
            bg = [(118,51,37),(29,71,62),(134,68,32),(91,39,36),(45,61,78)][i]
            rect(x-r,2.97,x+r,3.57,frame)
            draw_text(cv,*point(x-r+.1,3.51),*point(x+r-.1,3.02),trade,shop['en'],
                      (252,227,168),bg_rgb=bg,emit_glow=True,style='fascia')
            for sign in (-1,1):
                centre = x+sign*1.41
                for row in range(3):
                    y = 1.02+row*.44
                    rect(centre-.432,y,centre+.432,y+.052,frame)
                    for col in range(5):
                        u = centre-.39+.155*col
                        high = rng.uniform(.23,.41) if i==1 else rng.uniform(.10,.22)
                        colour = rng.choice([(164,73,39),(198,164,100),(202,191,161),(76,126,125)])
                        cv.rect(*point(u,y+high),*point(u+.128,y+.06),colour,.46,.08,.42,
                                tuple(int(v*.58) for v in colour),90)
                cv.rect(*point(centre-.36,2.73),*point(centre+.36,2.68),
                        (251,228,179),.39,.1,.91,(245,199,129),100)
