"""Build modular review layers. Run with the project's .venv-city Python."""
from pathlib import Path
import csv, json, re, math, random
from PIL import Image, ImageDraw, ImageFont

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'captures/atlas_kit'
for d in ['textures','frames']:
    (OUT/d).mkdir(parents=True,exist_ok=True)
cfg=json.loads((HERE/'catalog.json').read_text())
table=str.maketrans('猫铁轨丰车轮时满鲜万宁妆禄邹兴宝泽电器汇东亚银长维标达乐欢饼华韵厅麦当劳汉鸡谭谈广场钟货国际环贸云澜渡','貓鐵軌豐車輪時滿鮮萬寧妝祿鄒興寶澤電器匯東亞銀長維標達樂歡餅華韻廳麥當勞漢雞譚談廣場鐘貨國際環貿雲瀾渡')
def key(s):
    return re.sub(r'[\W_]+','',s.translate(table).casefold())
names={}
aliases={}
with (ROOT/'docs/brand_alternatives.csv').open() as f:
    for row in list(csv.reader(f))[1:]:
        _,src,zh,en,*_=row
        names[en]=zh.translate(table).replace("鐘表","鐘錶")
        for label in [src,*re.split(r' [（(]|[)）]',src)]:
            if key(label):
                assert aliases.setdefault(key(label),en)==en
aliases[key('Tsui Wah')]='Tsui Wan'
def resolve_chain(observed):
    """Authoring only. Missing chains require a reviewed mapping."""
    en=aliases[key(observed)]
    return names[en],en
assert resolve_chain('翠華餐廳')==('翠韻餐廳','Tsui Wan')
assert resolve_chain('7 Eleven')==('廿五時便利','Hour25 Mart')
assert resolve_chain('Watsons')==('威臣氏','Wexsons')
shops=json.loads((ROOT/'tools/source/city/facades/hk_brands.json').read_text())
for row in shops['hollywood_displays']:
    names[row['en']]=row['zh']

def label(d,txt,x,y,w,h,color='fff6df',latin=False):
    font=ImageFont.truetype('/System/Library/Fonts/'+('Helvetica.ttc' if latin else 'STHeiti Medium.ttc'),180,index=int(latin))
    l,t,r,b=font.getbbox(txt)
    size=min(w/(r-l),h/(b-t))
    font=font.font_variant(size=max(1,int(180*size)))
    l,t,r,b=font.getbbox(txt)
    d.text((x-(l+r)/2,y-(t+b)/2),txt,'#'+color,font)
def poster(i):
    en,m,bg,a,desc=cfg['bays'][i]
    zh=names[en]
    im=Image.new('RGB',(512,768),'#'+bg)
    d=ImageDraw.Draw(im)
    label(d,desc,256,104,420,75)
    for j,text in enumerate([['精選','雅器'],['奶茶','多士'],['會員','優惠'],['新鮮','到店']][i]):
        label(d,' '.join(text),256,257+165*j,390,136,a)
    label(d,zh,256,620,414,70)
    label(d,en.upper(),256,700,415,36,a,True)
    if i:
        im.paste(Image.open(HERE/f'{m}.png').resize((512,219)),(0,549))
    name=f'{m}_poster'
    im.save(OUT/f'textures/{name}.png')
    return name

layers={}
def group(name):
    global batch
    batch=layers.setdefault(name,[])
def box(x,y,z,w,h,t,c,e=0,rot=0,kind='box'):
    batch.append([kind,x,y,z,w,h,t,c,e,rot])
def face(x,y,z,w,h,tex,e=0,rot=0):
    box(x,y,z,w,h,.001,tex,e,rot,'face')
def tube(x,y,z,w,h,c,e=0,rot=0):
    box(x,y,z,w,h,w,c,e,rot,'tube')
def lamp(x,y,z,c,r=3):
    box(x,y,z,r,0,0,c,0,0,'lamp')
steel='34434a'
silver='acb9be'
warm='ffdfa3'
ink='192329'
def bay(i):
    en,m,bg,a,_=cfg['bays'][i]
    group('fixed')
    box(0,1.65,-3.5,5,3.3,.1,'d8b991')
    box(0,.01,-1.7,5,.04,3.6,'c2bba7')
    box(-2.44,1.65,-1.6,.14,3.3,3.6,'b3a895')
    box(0,3.3,-1.5,5,.2,3.9,'e6dfc9')
    lamp(0,2,-1.3,'ffddac',4)
    # Back counter and stock visible through the door.
    box(0,.49,-2.52,2.05,.98,.6,bg)
    box(0,1,-2.52,2.12,.08,.69,'d2ac79')
    box(.43,1.18,-2.52,.47,.32,.18,ink)
    box(.43,1.19,-2.41,.41,.23,.02,'93c7be',.35)
    for row in range(3):
        y=1.38+row*.44
        box(0,y,-3.18,2.25,.07,.38,steel)
        for n in range(8):
            box(-.92+n*.26,y+.17,-3.13,.21,.27,.21,[a,'cb7656','fff2cb',bg][(n+row)%4])
    for j in [-1,0,1]:
        box(j*1.5,3.15,-1.2,1,.06,.2,'ffebbf',2)
    group('shopC')
    frame=bg
    width=.135
    for x in (-2.32,-1.53,-.75,.75,1.53,2.32):
        box(x,1.3,.14,width,2.65,.13,frame)
    for side in [-1,1]:
        x=side*1.55
        box(x,.23,.13,1.56,.44,.18,bg)
        box(x,1.48,.1,1.49,2.01,.025,'glass')
        box(x,2.22,.17,1.59,width,.13,frame)
        box(x,.47,.19,1.62,.08,.24,a)
        box(.74*side,1.3,-.27,width,2.6,.89,frame)
        box(.35*side,1.24,-.68,.69,2.48,.04,'glass')
        box(.04*side,1.24,-.63,width,2.45,.09,frame)
        tube(.17*side,1.17,-.55,.042,.58,silver)
        for y in (0.08,2.39):
            box(.35*side,y,-.64,.72,.13,.09,frame)
        box(x,2.14,-.41,.9,.32,.28,warm,1)
        tube(x,2.59,-.41,.035,.7,steel)
    for k in range(17):
        x=(k-8)*.282
        c=bg if k%2==0 else 'ffe7b5'
        box(x,2.57,.54,.282,.102,1,c)
        box(x,2.46,1,.282,.22,.08,c)
    face(-1.91,1.6,.135,.61,.915,poster(i),.28)
    for side in [-1,1]:
        x=side*1.5
        if i==1:
            box(x,.77,-.87,1.3,.092,.72,'dfaf75')
            tube(x,.41,-.87,.1,.8,steel)
            for p in [-.45,.45]:
                tube(x+p,.91,-.84,.13,.22,'fff4cc')
                tube(x+p,.27,-.35,.37,.48,bg)
                tube(x+p,.53,-.35,.39,.09,'d77848')
            box(x,.54,-1.72,1.32,1.08,.44,'983c28')
            tube(x,2.5,-1.2,.04,1.2,ink)
            tube(x,1.91,-1.2,.5,.23,warm,1.6)
            continue
        for row in range(3):
            height=.55+row*(.51)
            box(x,height,-.39,1.41,.06,.51,'a57955')
            n=3
            for k in range(n):
                u=x+(k-(n-1)/2)*1.34/n
                c=['e2b458','cc5841','f4e6c8','65acaa','5986ad'][(k+row+side)%5]
                if i==0:
                    tube(u,height+.17,-.32,.24,.27,c)
                    tube(u,height+.34,-.32,.14,.12,c)
                    tube(u,height+.39,-.32,.18,.04,a)
                else:
                    h=(.32)+.03*(k%3)
                    box(u,height+.03+h/2,-.29,.93/n,h,.19,c)
                    box(u,height+.13,-.19,.88/n,.05,.02,'ffefdb')
    return layers.copy()

def block():
    group('fixed')
    box(0,-.17,2,80,.32,4.1,'847f78')
    box(0,-.27,10,80,.24,12,'42454a')
    for k in range(-30,31):
        box(k,-.077,4,.989,.154,.26,'c4bfb0')
        for r in range(5):
            box(k+r%2*.5,-.019,.45+r*.76,.99,.038,.75,['aba599','aca89f','b2afa6'][(r+k)%3])
        if k%5==0:
            for t in range(9):
                box(k+t*.062,-.147,4.28,.042,.01,.26,ink)
            box(k,-.146,7.8,2,.01,.13,'eeeecc')
    for z in [4.58,4.79]:
        box(0,-.15,z,80,.012,.1,'f5bf37')
    rng=random.Random(44)
    for k in range(-5,5):
        x=k*5+2.5
        c=['c6b298','dca18a','94b5ac','bcbfc0'][k%4]
        box(x,10,-2,5,13,4,c)
        if abs(x)>10:
            box(x,1.8,-1,5,3.6,2,steel)
            for n in range(24):
                box(x,n*.13,.1,4.7,.042,.1,silver)
        tube(x+2.39,8,.15,.12,16,'7d8277')
        for j in range(4):
            y=4.87+3*j
            box(x,y+1.09,.28,5,.14,.67,'dbd4c4')
            box(x,y-.93,.17,4.53,.13,.49,'d7d1bf')
            for p in range(6):
                u=x-1.85+p*.74
                lit=rng.random()<.19
                box(u,y,.06,.71,1.72,.17,'d6ae7a' if lit else rng.choice(['284251','355264','263444']),.53 if lit else 0)
                box(u,y+.36,.17,.72,.04,.05,silver)
                box(u+.35,y,.17,.04,1.72,.05,silver)
            box(x+.96,y-.82,.45,.91,.56,.53,'e0daca')
            for v in range(9):
                box(x+.85,y-1+v*.045,.727,.57,.028,.02,steel)
