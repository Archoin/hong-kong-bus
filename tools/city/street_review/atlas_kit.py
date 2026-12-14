"""Standalone street studies. Coordinates in metres, sign faces point to +Z."""
import json, math
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from shapely.geometry import LineString
import build as b
from build import box,face,lamp,tube,group,HERE,ROOT

out=ROOT/'captures/atlas_kit'
b.OUT=out
for d in ['textures','frames','pieces']:
    (out/d).mkdir(exist_ok=True,parents=True)
(out/'project.godot').write_text('config_version=5\n[display]\nwindow/size/viewport_width=1280\nwindow/size/viewport_height=880\n')
red,mint,yellow,blue,pink,cream='ff3022','0be5a6','ffb617','22bcff','ff398e','ffebbb'
dark,metal,bronze='181724','39474e','735038'
pi=math.pi
cases=[]
double_sided=False
def begin(id,title,form,ref,detail,w,h):
    global double_sided
    double_sided=(form=='Projecting')
    group(id)
    cases.append(dict(id=id,title=title,form=form,ref=ref,detail=detail,w=w,h=h))
def path(pts,c,r=.016,z=.14,power=3.1,mirror=True):
    b.batch.append(['line',[[x,y,z] for x,y in pts],c,r,power])
    if double_sided and mirror and z!=0:
        b.batch.append(['line',[[x,y,-z] for x,y in pts],c,r,power])
def plate(pts,cx,cy,c=dark,t=.08):
    b.batch.append(['plate',[[x,y] for x,y in pts],cx,cy,c,t])
def oval(x,y,w,h,n=56):
    return [(x+w/2*math.cos(2*pi*j/n),y+h/2*math.sin(2*pi*j/n)) for j in range(n+1)]
def border(x,y,w,h,c,r=.016,z=.14):
    path([(x+u*w/2,y+v*h/2) for u,v in [(-1,-1),(1,-1),(1,1),(-1,1),(-1,-1)]],c,r,z)
def board(x,y,w,h,c=dark):
    if double_sided:
        box(x,y,0,w+.05,h+.05,.21,metal)
        box(x,y,.095,w,h,.03,c)
        box(x,y,-.095,w,h,.03,c)
    else:
        box(x,y,-.015,w+.05,h+.05,.21,metal)
        box(x,y,.086,w,h,.04,c)
def frame(w,h,blade=True):
    if blade:
        left=-w/2-.53
        right=w/2-.03
        arm_w=right-left
        arm_x=(left+right)/2
        for v in [-.32,.32]:
            box(arm_x,v*h,0,arm_w,.064,.075,metal)
            box(left,v*h,0,.06,.23,.25,metal)
            for dz in [-.08,.08]:
                box(left+.04,v*h,dz,.04,.045,.045,'919698')
        for u in [-.35,.35]:
            box(u*w,0,0,.054,h*.7,.08,metal)
        path([(-w/2-.5,h*.32),(-w*.25,-h*.32)],metal,.024,0,0,mirror=False)
    else:
        for dx in [-.38,.38]:
            box(dx*w,0,-.16,.09,.8*h,.17,metal)
def mask(txt,style):
    file,index={'serif':('Supplemental/Songti.ttc',2),'sans':('STHeiti Medium.ttc',0),'en':('Helvetica.ttc',1)}[style]
    font=ImageFont.truetype('/System/Library/Fonts/'+file,156,index=index)
    l,t,r,bot=font.getbbox(txt)
    im=Image.new('L',(r-l+8,bot-t+8))
    ImageDraw.Draw(im).text((4-l,4-t),txt,255,font)
    return im.crop(im.getbbox())
def outlines(im):
    # Follow the directed boundaries of the glyph pixels, retaining counters.
    a=np.pad(np.asarray(im)>120,1)
    edges={}
    for dy,dx,x1,y1,x2,y2 in [(-1,0,0,0,1,0),(0,1,1,0,1,1),(1,0,1,1,0,1),(0,-1,0,1,0,0)]:
        yy,xx=np.nonzero(a & ~np.roll(a,(-dy,-dx),(0,1)))
        for x,y in zip(xx.tolist(),yy.tolist()):
            edges.setdefault((x+x1-1,y+y1-1),[]).append((x+x2-1,y+y2-1))
    while edges:
        pt=next(iter(edges))
        loop=[pt]
        while pt in edges:
            nxt=edges[pt].pop()
            if not edges[pt]: del edges[pt]
            loop.append(nxt)
            pt=nxt
            if pt==loop[0]:break
        if len(loop)>9:
            yield LineString(loop).simplify(1.45).coords
def letters(txt,x,y,w,h,c,style='sans',z=.15,glow=3.1,back_x=None):
    im=mask(txt,style)
    scale=min(w/im.width,h/im.height)
    r=max(.004,scale*2.7)
    bx=x if back_x is None else back_x
    for loop in outlines(im):
        path([(x+(u-im.width/2)*scale,y-(v-im.height/2)*scale) for u,v in loop],c,r,z,glow,mirror=False)
        if double_sided:
            path([(bx-(u-im.width/2)*scale,y-(v-im.height/2)*scale) for u,v in loop],c,r,-z,glow,mirror=False)
def printface(txt,x,y,w,h,c,style='en',z=.125,glow=.75):
    im=mask(txt,style)
    scale=min(w/im.width,h/im.height)
    name='cut_'+cases[-1]['id']+str(len(b.batch))
    img=Image.new('RGBA',im.size,'#'+c)
    img.putalpha(im)
    img.save(out/f'textures/{name}.png')
    face(x,y,z,im.width*scale,im.height*scale,name,glow)
    if double_sided:
        face(x,y,-z,im.width*scale,im.height*scale,name,glow,180)
def logo(name,x,y,w):
    im=Image.open(HERE/(name+'.png'))
    im.save(out/f'textures/{name}.png')
    face(x,y,.124,w,w*im.height/im.width,name,.82)
    if double_sided:
        face(x,y,-.124,w,w*im.height/im.width,name,.82,180)
def sign(num,title,form,ref,detail,w,h):
    begin('S%02d'%num,title,form,ref,detail,w,h)
    if form!='Window':
        frame(w,h,form=='Projecting')
def vertical(txt,x,y,h,w,c,style='sans'):
    for i,ch in enumerate(txt):
        letters(ch,x,y+h*(.5-(i+.5)/len(txt)),w,h/len(txt)*.82,c,style)
recipes=json.loads((HERE/'treatments.json').read_text())
def recipe(i):
    return recipes['S%02d'%i]
def identity(i):
    data=recipe(i)
    if 'chain' in data:
        return b.names[data['chain']]
    return b.shops[data['source']][data['index']]['zh']
def signs():
    V={k:identity(i) for k,i in enumerate([1,8,9,2,11,7,14,5,6])}
    H={0:identity(9),3:identity(7),5:identity(14)}
    sign(1,V[0],'Projecting','05 · Wan Chai','Bat crest and coin. Broken jade borders echo the segments in the night photograph.',2.04,3.04)
    crest=[(-.99,1.09),(-.91,.52),(-.71,.25),(-.32,.04),(0,-.04),(.32,.04),(.71,.25),(.91,.52),(.99,1.09),(.58,.91),(.32,1.04),(0,1.41),(-.32,1.04),(-.58,.91),(-.99,1.09)]
    plate([(x*.94,(y-.65)*.94+.65) for x,y in crest[:-1]],0,.59)
    plate(oval(0,-.72,1.32,1.32)[:-1],0,-.72)
    for scale in [1,.94]:
        path([(x*scale,(y-.65)*scale+.65) for x,y in crest],mint,.014)
    for i in range(16):
        path(oval(0,-.72,1.43,1.43,128)[i*8:i*8+8],mint,.023)
    path(oval(0,-.72,1.32,1.32),mint)
    path(oval(0,1.48,.14,.14),yellow,.016,0,mirror=False)
    letters(recipe(1)['crest'],0,.59,1.38,.62,red,'serif')
    letters(recipe(1)['coin'],0,-.72,.85,.87,red,'serif')
    sign(2,V[3],'Projecting','01 · Herbal tea blade','Stacked outlined characters, twin edge rails and a stepped gold cap.',1.03,3.68)
    board(0,0,1,3.42,'092e27')
    border(0,0,.92,3.32,yellow)
    vertical(V[3],0,0,3.12,.73,recipe(2)['ink'],recipe(2)['font'])
    for s in [-1,1]:
        path([(-.49,1.69*s),(-.26,1.69*s),(-.26,1.81*s),(.26,1.81*s),(.26,1.69*s),(.49,1.69*s)],yellow)
    sign(3,b.names['Tsui Wan'],'Projecting','02 · Crown and pedestal','Cup crown derived from the supplied tea shop mark, with bilingual foot panel.',1.34,3.63)
    board(0,.02,1,2.53,'123628')
    vertical(b.names['Tsui Wan'],0,0,2.43,.55,cream)
    border(0,.02,.93,2.44,mint)
    board(0,-1.52,1.32,.52,'15412e')
    logo('cup',0,-1.52,1.17)
    path([(-.26,1.62),(-.26,1.34),(.24,1.34),(.24,1.62),(-.26,1.62)],cream,.027,0,mirror=False)
    path([(.25,1.57),(.36,1.57),(.36,1.42),(.25,1.42)],cream,.016,0,mirror=False)
    for x in [-.14,0,.14]:path([(x,1.67),(x,1.81)],yellow,.021,0,mirror=False)
    sign(4,b.names['Wexsons'],'Projecting','03 · Pharmacy banner','A wide Chinese panel with a separate dropped tab for the supplied bilingual mark.',3.25,1.55)
    board(0,.28,3.2,.97,'063745')
    border(0,.28,3.09,.86,blue)
    letters(' '.join(identity(4)),0,.28,2.88,.66,mint)
    board(0,-.5,1.3,.56,'006b72')
    logo('cross',0,-.5,1.21)
    sign(5,V[7],'Projecting','06 · Trade silhouette','An open spectacle frame. The dark gap between lenses remains visible from below.',3.54,1.48)
    for x,ch in [(-.81,V[7][0]),(.81,V[7][1])]:
        plate(oval(x,.15,1.29,1.29*.79)[:-1],x,.15)
        for width in [1.4,1.29]:path(oval(x,.15,width,width*.79),blue,.018)
        letters(ch,x,.16,.73,.67,pink,'serif',back_x=-x)
    path([(-.17,.28),(0,.4),(.17,.28)],blue,.034,0,mirror=False)
    for s in (-1,1):path([(1.46*s,.32),(1.72*s,.51)],blue,.036,0,mirror=False)
    board(0,-.61,1.65,.38)
    printface('眼 鏡',0,-.61,1.42,.29,cream,'sans',glow=2)
    sign(6,V[8],'Projecting','07 · Directional blade','An asymmetric arrow points toward the entrance. Verify its direction for each site.',1.22,3.2)
    board(-.24,.26,.8,2.55,'381125')
    vertical(V[8],-.24,.26,2.43,.58,recipe(6)['ink'],recipe(6)['font'])
    path([(-.71,1.58),(-.71,-1.35),(.12,-1.35),(.12,-1.6),(.62,-1.17),(.12,-.76),(.12,-1.07),(-.53,-1.07)],mint,.028,0,mirror=False)
    for y in [.95,.55,.15,-.25]:path([(.28,y),(.41,y-.15),(.54,y)],yellow,.016,0,mirror=False)
    sign(7,H[3],'Projecting','04 · Picture over banner','A fish outline identifies the trade above a striped restaurant panel.',4.33,2.06)
    board(0,-.31,4.3,1.33,'231729')
    for n in range(31):
        x=(n-15)*.134
        path([(x,-.86),(x,.23)],'28637e',.008,.117,.66)
    border(0,-.31,4.18,1.22,blue)
    letters(H[3],0,-.19,3.97,.55,pink)
    printface(recipe(7)['english'],0,-.69,3.5,.145,cream,glow=1.8)
    path([(-.94,.68),(-.53,.96),(-.16,1.04),(.23,.96),(.59,.78),(.92,1.02),(.88,.67),(.92,.41),(.59,.58),(.25,.42),(-.17,.38),(-.64,.48),(-.94,.68)],yellow,.024,0,mirror=False)
    path(oval(-.6,.72,.083,.083),red,.026,0,mirror=False)
    path([(-.34,.96),(-.23,.68),(-.34,.41)],yellow,.016,0,mirror=False)
    sign(8,V[1],'Projecting','01 · Vertical blade','A compact two-colour exchange marker with an outlined currency medallion.',.9,2.98)
    board(0,-.35,.84,2.2,'291b22')
    vertical(V[1],0,-.35,2.09,.58,recipe(8)['ink'],recipe(8)['font'])
    border(0,-.35,.74,2.12,yellow)
    plate(oval(0,1.12,.74,.74)[:-1],0,1.12,'291b22')
    path(oval(0,1.12,.74,.74),yellow)
    letters('$',0,1.12,.45,.48,yellow,'en')
    sign(9,H[0],'Frontage','14 · Des Voeux Road West','Raised gold lettering, non-luminous stone face and a separate threshold strip.',4.8,.99)
    board(0,0,4.77,.95,'a29788')
    for i,ch in enumerate(H[0]):
        x=(i-(len(H[0])-1)/2)*4.44/len(H[0])
        for j in range(5):
            printface(ch,x+.008*(4-j),-.008*(4-j),min(.61,4.1/len(H[0])),.6,'d89432' if j==4 else '654532',recipe(9)['font'],.114+.009*j,0)
    box(0,-.47,.18,4.42,.035,.035,cream,1.8)
    sign(10,identity(10),'Frontage','13 · Hollywood Road','Three scales share one ivory lintel. The only light comes from the shop.',4.8,.97)
    board(0,0,4.78,.94,'e6dec9')
    printface(identity(10)[:2],-1.52,.05,1.48,.71,dark,'serif',glow=0)
    printface(identity(10)[2:],-.38,-.065,.75,.39,dark,'sans',glow=0)
    printface(b.shops['hollywood_displays'][recipe(10)['index']]['en'],1.14,-.06,2.02,.21,dark,glow=0)
    box(1.14,-.21,.12,2.04,.035,.02,'a22a24')
    sign(11,V[4],'Frontage','15 · Temple Street','Right-to-left Chinese over an English line, with a deep canopy and stamped side fins.',4.84,1.05)
    board(0,0,4.74,1,'21454c')
    box(0,.55,.2,4.9,.08,.68,'677c70')
    letters(' '.join(V[4][::-1]),0,.11,3.6,.54,cream,'serif')
    printface(recipe(11)['english'],0,-.32,3.29,.127,mint)
    for s in [-1,1]:
        for n in range(3):box(s*2.13,(n-1)*.14,.14,.33,.045,.05,yellow,1.3)
    sign(12,b.names['Hour25 Mart'],'Frontage','08 · Building band','One branch uses a long green fascia with the supplied clock lockup and orange pinstripe.',4.82,1)
    board(0,0,4.79,.96,'196344')
    logo('clock',-1.21,0,2.12)
    printface(b.names['Hour25 Mart'],1.05,0,2.12,.43,cream,'sans',glow=1.16)
    box(1.11,-.37,.128,2.36,.047,.02,'ff941c',1)
    sign(13,'翠韻餐廳 · 奶茶','Window','16 · Interior neon','Steam, saucer and cup behind the glazing. A smaller companion to the blade.',2.28,1.24)
    for x in [-.82,.82]:box(x,.44,-.14,.021,1.19,.03,metal)
    path([(-1,.24),(-.93,-.31),(-.45,-.31),(-.38,.24),(-1,.24)],cream,.022)
    path([(-.4,.14),(-.24,.14),(-.24,-.13),(-.41,-.13)],cream,.02)
    for x in [-.86,-.69,-.52]:path([(x,.31),(x+.04,.43),(x,.57)],yellow,.021)
    path([(-1.1,-.42),(-.27,-.42)],yellow,.024)
    letters('奶茶',.47,.03,1.19,.55,mint)
    printface('MILK TEA',.47,-.4,1.08,.14,cream,glow=2)
    sign(14,H[5],'Building','11 · Façade coverage','A stepped jewellery installation across two bays. Individual edge circuits frame the name.',7.6,3.27)
    board(0,0,7.47,2.07,'331c27')
    for i,c in enumerate([pink,yellow,red]):
        w=3.71-i*.105
        y=.99-i*.095
        for s in [-1,1]:
            path([(-w,0),(-w,s*y),(-2.5,s*y),(-2.5,s*(y+.2)),(-1.5,s*(y+.2)),(-1.5,s*(y+.38)),(1.5,s*(y+.38)),(1.5,s*(y+.2)),(2.5,s*(y+.2)),(2.5,s*y),(w,s*y),(w,0)],c,.026)
    letters(H[5],0,.13,6.67,.85,yellow,'serif')
    printface(recipe(14)['english'],0,-.54,5,.2,cream,glow=2)
    path([(-.58,1.37),(-.34,1.69),(.34,1.69),(.58,1.37),(0,.99),(-.58,1.37)],blue,.032)

    sign(15,identity(15)+' · 橫牌','Frontage','08 · Fascia','Companion to the cup blade. Unlit gold lettering leaves the blade dominant.',4.81,1)
    board(0,0,4.76,.94,'114330')
    printface(' '.join(identity(15)),0,.11,3.88,.49,'ffdc8b','serif',glow=0)
    printface('T S U I    W A N',0,-.3,1.56,.12,cream,glow=.26)
    for s in [-1,1]:
        box(s*1.51,-.3,.128,1.17,.02,.03,'ca9742')
        box(s*2.29,0,.128,.03,.81,.03,'ca9742')
    sign(16,identity(16)+' · 橫牌','Frontage','13 · Lintel','A slim bilingual pharmacy band with a separate edge light and cross.',4.83,.93)
    board(0,0,4.8,.9,'008b8b')
    logo('cross',-1.43,0,1.8)
    printface('健康 • 護理',.92,.055,2.29,.36,'eafff4','sans',glow=.72)
    box(.92,-.29,.125,2.67,.034,.023,mint,1.8)
    for case in cases:
        case['recipe']=recipes[case['id']]
        assert identity(int(case['id'][1:])) in case['title']

def bake_neon(sid,rows):
    kept=[]
    planes={'f':[],'b':[],'c':[]}
    for row in rows:
        if row[0]=='line' and row[4]>0:
            z=row[1][0][2]
            planes['f' if z>.001 else ('b' if z<-.001 else 'c')].append(row)
        else:
            kept.append(row)
    for tag,lines in planes.items():
        if not lines:continue
        lines.sort(key=lambda r:r[4])
        max_p=max(r[4] for r in lines)
        max_r=max(r[3] for r in lines)
        xs=[p[0] for r in lines for p in r[1]]
        ys=[p[1] for r in lines for p in r[1]]
        pad=max_r+.04
        x0,x1=min(xs)-pad,max(xs)+pad
        y0,y1=min(ys)-pad,max(ys)+pad
        bw,bh=x1-x0,y1-y0
        ppm=min(280.0,1024.0/max(bw,bh))
        w_px,h_px=max(16,int(round(bw*ppm))),max(16,int(round(bh*ppm)))
        ss=2
        im=Image.new('RGBA',(w_px*ss,h_px*ss),(0,0,0,0))
        dr=ImageDraw.Draw(im)
        for _,pts,hex_c,rad,power in lines:
            scale=power/max_p
            rgb=tuple(min(255,int(round(int(hex_c[i:i+2],16)*scale))) for i in (0,2,4))
            core=tuple(min(255,int(round(ch+(255-ch)*.32))) for ch in rgb)
            px_pts=[(((x1-p[0]) if tag=='b' else (p[0]-x0))*ppm*ss,(y1-p[1])*ppm*ss) for p in pts]
            w_out=max(2,int(round(2*rad*ppm*ss)))
            r_out=w_out/2
            if len(px_pts)>=2:
                dr.line(px_pts,fill=rgb+(255,),width=w_out,joint='curve')
                for x,y in px_pts:
                    dr.ellipse((x-r_out,y-r_out,x+r_out,y+r_out),fill=rgb+(255,))
                if power>=1.5:
                    w_in=max(1,int(round(.72*rad*ppm*ss)))
                    dr.line(px_pts,fill=core+(255,),width=w_in,joint='curve')
        im=im.resize((w_px,h_px),Image.LANCZOS)
        prefix='neon2_' if tag=='c' else 'neon_'
        name=f'{prefix}{sid}_{tag}'
        im.save(out/f'textures/{name}.png')
        z_out=.145 if tag=='f' else (-.145 if tag=='b' else 0.0)
        rot=180 if tag=='b' else 0
        kept.append(['face',(x0+x1)/2,(y0+y1)/2,z_out,bw,bh,.001,name,max_p,rot])
    return kept

def export():
    signs()
    assets={sid:bake_neon(sid,rows) for sid,rows in b.layers.items()}
    b.layers.clear()
    b.block()
    assets['street']=b.layers['fixed']
    for i in range(4):
        b.layers.clear()
        parts=b.bay(i)
        assets['shop'+str(i)]=parts['fixed']+parts['shopC']
    (out/'catalog.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2))
    (out/'geometry.json').write_text(json.dumps(assets))
if __name__=='__main__':export()
