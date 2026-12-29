#!/usr/bin/env python3
"""The HTML report on the block built from named parts (block_-7_-2): this script fills in the template parts_report.html beside it.

It reads the build and its checks from captures/parametric/parts_-7_-2, which git ignores:
  new/, integrity_old.json, integrity_new.json, shots_old/, shots_new/    the build (build_parts.py), its damage scores (integrity.py), pictures from the game
  report/                                                                 close-ups before and after, crops of the photo models, the two neighbouring blocks
and the reference photographs from captures/parametric/refs_*. Those hold real shop names: they and the report stay out of git.

usage: .venv-city/bin/python tools/city/prototypes/parts_report.py [output.html]     (default captures/parametric/parts_report.html)"""
import json,gzip,base64,io,html,collections,sys
import numpy as np
from pathlib import Path
from PIL import Image
import os
HERE=Path(__file__).resolve().parent; ARG=Path(sys.argv[1]).absolute() if len(sys.argv)>1 else None; os.chdir(HERE.parents[2])
sys.path[:0]=['tools/city','tools/city/prototypes']
import integrity as I, part_kit as K
R=Path('captures/parametric'); N=R/'parts_-7_-2'; S=N/'report'; OUT=ARG or R.absolute()/'parts_report.html'
d=json.load(open(N/'new/block_-7_-2_parts.json')); slots=json.load(open(N/'new/block_-7_-2_slots.json')); L=slots['slots']
v=np.load(N/'new/block_-7_-2_view.npz'); c=np.array(d['center'],float); parts=d['parts']
io_,in_=[json.load(open(N/f'integrity_{k}.json')) for k in('old','new')]
e=html.escape
def b64(b,m): return f'data:{m};base64,'+base64.b64encode(b).decode()
def png(p,w=960):
    i=Image.open(p).convert('RGB'); i=i.resize((w,round(i.height*w/i.width)),Image.LANCZOS) if i.width>w else i
    i=i.quantize(200,dither=Image.Dither.FLOYDSTEINBERG); o=io.BytesIO(); i.save(o,'PNG',optimize=True); return b64(o.getvalue(),'image/png')
def photo(p,w=760):                                                            # other people's photographs stay the JPEGs they are
    i=Image.open(p).convert('RGB'); i.thumbnail((w,620)); o=io.BytesIO(); i.save(o,'JPEG',quality=80); return b64(o.getvalue(),'image/jpeg')
# ---- viewer data
q=np.round(v['V']*100).astype('<i2').reshape(-1,9); col=np.clip(v['C'].mean(1),0,1); col=(np.clip(col,0,1)**(1/2.2)*255).astype('u1'); O=v['O'].astype('<i4')
dq=np.concatenate([q.T.ravel().view('u1'),col.T.ravel(),O.view('u1')]).tobytes()
data=base64.b64encode(gzip.compress(dq,9)).decode()
kinds=list(K.KINDS); ki={k:i for i,k in enumerate(kinds)}; srcs=['survey','photo model','rule']; bids=sorted({p['building'] for p in parts}); bi={b:i for i,b in enumerate(bids)}
P=[[ki[p['kind']],srcs.index(p['source']),bi[p['building']],[round(float(b-a),2) for a,b in zip(*p['box'])],[round(float((a+b)/2-m),2) for a,b,m in zip(*p['box'],c)],p.get('w'),p.get('h'),p.get('d'),p.get('side',''),str(p.get('floor','')),p.get('bay',0),p.get('of',-1)] for p in parts]
sp=[(i,(np.array(p['box'][0])+p['box'][1])/2) for i,p in enumerate(parts) if p['kind']=='slot']
A=np.array([x[1] for x in sp])
assert all(parts[s['part']]['kind']=='slot' and parts[s['part']]['artwork']==s['kind'] for s in L)
assert len({s['part'] for s in L})==len(L), 'two slots share one part'
SK={s['part']:s['kind'] for s in L}
fr={f['id']:f for f in I.frames('block_-7_-2')}
def cam(name,b,u,out,eye,tu,ty):
    f=fr[b]; p=f['o']+f['right']*u+f['n']*out; p[1]=f['o'][1]+eye; t=f['o']+f['right']*tu+np.array([0,ty,0]); return [name,[round(float(x),2) for x in p-c],[round(float(x),2) for x in t-c]]
cams=[cam("Queen's Road West",'B330341642101063C0:S',3,15,3,4.5,8),cam("Queen's Road West, along",'B329961645401063C0:S',-14,9,2.3,8,9),cam('Wilmer Street','B329671645501063C0:N',4,13,2,4.5,9),cam('Des Voeux Road West','B330571653001063C0:N',12,15,2.3,4,14),cam('Back lane','B329821646801063C0:E',12,4,1.8,4,9),
 cam('Soho 189 podium','B329891649402063C0:S',2,17,9,8,8),['Roofs',[-40,60,95],[10,18,20]],['Whole block',[-95,95,125],[-2,42,0]]]
cnt=collections.Counter(p['kind'] for p in parts); tr=collections.Counter(parts[o]['kind'] for o in O.tolist()); src=collections.defaultdict(collections.Counter)
for p in parts: src[p['kind']][p['source']]+=1
ts=collections.Counter(p['source'] for p in parts)
G={'body':('Body','#b9a88c'),'openings':('Openings','#3f7fbf'),'trim':('Trim','#e0b13a'),'added by owners':('Added by owners','#d9603b'),'services':('Services','#7a5cc0'),'street':('Street','#2f9e76'),'signs':('Signs','#d6409f'),'roof':('Roof','#7d8a97'),'other':('Other','#6f9a2e')}
SC={'shopfronts':'#1c86e0','shop name':'#f08a1d','signs':'#e667ad','doors':'#56a832','awnings':'#1aa391','ads':'#e8c51c','building name':'#c9c9c9'}
cat=''
for g,(gn,gc) in G.items():
    ks=[k for k in kinds if K.KINDS[k][2]==g and cnt[k]]
    if not ks: continue
    cat+=f'<tr class="g"><th colspan="6"><i style="background:{gc}"></i>{gn}</th></tr>'
    for k in ks:
        n=src[k]; t=sum(n.values()); bar=''.join(f'<b class="s{i}" style="width:{100*n[s]/t:.1f}%" title="{s}: {n[s]}"></b>' for i,s in enumerate(srcs) if n[s])
        cat+=f'<tr><td><button class="lk" data-k="{ki[k]}">{K.KINDS[k][0]}</button></td><td lang="zh-Hant">{K.KINDS[k][1]}</td><td>{e(K.KINDS[k][3])}</td><td class="n">{cnt[k]:,}</td><td class="n">{tr[k]:,}</td><td><span class="bar">{bar}</span></td></tr>'
st=''.join(f'<tr data-kind="{s["kind"]}"><td><button class="lk" data-p="{s["part"]}">{s["id"]}</button></td><td><i style="background:{SC[s["kind"]]}"></i>{s["kind"]}</td><td>{s["mount"]}</td><td class="n">{s["w"]:.2f} × {s["h"]:.2f}</td><td class="n">{s["above_pavement"]:.2f}</td><td class="n">{", ".join(f"{x:.2f}" for x in s["corner"])}</td><td>{s["source"]}</td></tr>' for s in sorted(L,key=lambda s:(list(SC).index(s['kind']),s['id'])))
sc=collections.Counter(s['kind'] for s in L)
old={r['id']:r for r in io_['buildings']}; T=lambda r,k:r['totals'][k]
o_,n_=io_['totals'],in_['totals']
def why(r):
    names=dict(windows_cut='windows cut by a wall edge',windows_blank='blank stretch of upper wall',poking='an end pokes past a corner',shape='outline differs from the survey',windows_jump='window rows jump',crumpled='small uneven faces',height='height differs from the survey',pavement='pavement partly blocked',flicker='two faces too close',floating='floating piece')
    x=[(p,k) for k,p in r['penalties'].items() if p>=.8]; return ', '.join(names.get(k,k) for p,k in sorted(x,reverse=True)[:3]) or 'small losses only'
bt=''.join(f'<tr><td>{r["id"]}</td><td class="n">{old[r["id"]]["integrity"]:.1f}</td><td class="n">{r["integrity"]:.1f}</td><td class="n {"dn" if r["integrity"]<old[r["id"]]["integrity"]-1 else ""}">{r["integrity"]-old[r["id"]]["integrity"]:+.1f}</td><td>{why(r)}</td></tr>' for r in sorted(in_['buildings'],key=lambda r:r['integrity']) if r['integrity']<97 or abs(r['integrity']-old[r['id']]['integrity'])>1)
ut=''.join(f'<tr><td>{u["building"]}</td><td>{u["read as"]}</td><td class="n">{u["w"]:.1f} × {u["h"]:.1f}</td><td class="n">{u["out"]:.1f}</td><td class="n">{u["above street"]:.1f}</td></tr>' for u in sorted(d['unnamed'],key=lambda u:-u['w']*u['h']))
def ba(n,t,x): return f'<figure class="ba"><figcaption><strong>{t}</strong> {x}</figcaption><div><span><img loading="lazy" src="{png(N/"shots_old"/(n+"_game.png"))}" alt="{t}, old build"><em>Before</em></span><span><img loading="lazy" src="{png(N/"shots_new"/(n+"_game.png"))}" alt="{t}, new build"><em>Now</em></span></div></figure>'
bas=''.join(ba(*x) for x in [('podium',"Soho 189, Queen's Road West.",'The podium had one strip of glass over a blank wall. Now: shop places, dark louvres, a thin canopy, blue glass, white ribs and planting, as in the 2020 photos below.'),
 ('podium_ne','Soho 189, north-east corner.','Compare the 2014 photo below: dark glass box, louvres, ribbed edge, round columns under a grooved slab.'),
 ('balconies','Tower balconies.','The survey has a real balcony on every floor. They now have a slab, a railing and a full-height door.'),
 ('qrw_close',"Queen's Road West, shops and flats.",'The green block over the shops is now a sheet rain awning on arms, with the windows visible behind it. Racks, washing and window units follow the photo notes.'),
 ('roof_a','Roofs from above.','Flat steps have become sheet roofs, stair houses with doors, railings and copings.'),('qrw_b',"Queen's Road West, looking along the street.",'Drain pipes with collars, sheet awnings over windows, piers between shops.'),
 ('lane_e','Back lane.','Pipes, window units and awnings. The lower walls are still bare, because no evidence shows what is on them.'),('dvrw_corner','Des Voeux Road West corner.','Green panel bands between the windows, and a hanging sign on its own arms.')])
C=json.load(open(R/'refs_commons/sources.json')); use={0:"Queen's Road West tenements: a window unit in almost every bay, a thin slab over the shops, sheet awnings, washing.",7:"131 Queen's Road West: coloured panel bands, strip windows, shop awnings.",8:"Queen's Road West at Eastern Street: small tiles, concrete lips, units in pairs.",6:'Second Street: condensers on brackets, cables along the wall.',9:'Hong Kong facade (exact street not given): sheet awnings, washing on poles, open casements.',5:'Des Voeux Road West: the street front as it stood in August 2026.'}
cr=lambda r:e(r.get('by') or 'author not given')
refs=''.join(f'<figure><img loading="lazy" src="{photo(R/"refs_commons"/C[i]["file"])}" alt="{e(t)}"><figcaption>{e(t)}<small>Photo: {cr(C[i])}, {str(C[i]["date"])[:10]}, <a href="{e(C[i]["url"])}">{C[i]["lic"]}</a>. Resized.</small></figcaption></figure>' for i,t in use.items())
C2={c['file']:c for c in json.load(open(R/'refs_soho189/sources.json'))}
soho=lambda f,t:f'<figure><img loading="lazy" src="{photo(R/"refs_soho189"/f)}" alt="{e(t)}"><figcaption>{e(t)}<small>Photo: {cr(C2[f])}, {str(C2[f]["date"])[:10]}, <a href="{e(C2[f]["url"])}">{C2[f]["lic"]}</a>. Resized.</small></figcaption></figure>'
refs=soho('s6.jpg',"Soho 189 on Queen's Road West: shop glass, dark louvres, thin canopy, grey louvres, blue glass, white ribs, planting.")+soho('s5.jpg','Soho 189, corner of Wilmer Street: tall white ribs, sign bands, black louvres.')+soho('s1.jpg','Soho 189, north-east corner: dark glass box, round column, grooved slab, green glass wall.')+refs
def sheet(b,t): return f'<figure class="wide"><img loading="lazy" src="{photo(R/"refs_-7_-2"/(b+"063C0.png"),1500)}" alt="Photo model of {b}"><figcaption><strong>{b}063C0.</strong> {t}</figcaption></figure>'
sheets=sheet('B329891649402','Read from this: the bands of the podium front and their heights, the glass wall, the planting, the round columns and the slab.')+sheet('B330341642101','Read from this: red hoods over the windows, the green sheet awning 7–9 m above the pavement, the striped shop awning, the blue sheet roof and the hanging sign.')+sheet('B330281642701','Read from this: racks and washing, window units, the slab over the shops, the roof railings and the small sheet roof.')+sheet('B330571653001','Read from this: red sheet awnings on almost every floor, the sloping top floors, open casements and the hanging sign on Des Voeux Road West.')
gen=[]
for b in('block_-6_-2','block_-8_-2'):
    x=json.load(open(S/f'gen_{b}/{b}_parts.json')); y=json.load(open(S/f'gen_{b}/i.json'))['totals']; z=len(json.load(open(S/f'gen_{b}/{b}_slots.json'))['slots'])
    gen.append(f'<tr><td>{b}</td><td class="n">{y["buildings"]}</td><td class="n">{len(x["parts"]):,}</td><td class="n">{z}</td><td class="n">{x["triangles"]:,}</td><td class="n">{y["integrity_mean"]}</td><td class="n">{y["broken"]}</td><td class="n">{len(x["unnamed"])}</td></tr>')
import check_parts as CP
XN={}
for b in('block_-6_-2','block_-8_-2'):
    P_,X_,D_=CP.check(b,S/f'gen_{b}'); XN[b]=(len(X_),sum('balcony' in (P_[i]['kind'],P_[j]['kind']) for i,j,_ in X_),sum(D_.values()))
gen=[(lambda a,z:f'{a}<td class="n">{XN[b][0]}</td><td class="n">{z}')(*g.rsplit('<td class="n">',1)) for g,b in zip(gen,XN)]
def tile(name,i,w=960,h=540): im=Image.open(S/name).convert('RGB'); return im.crop((i%2*w,i//2*h,i%2*w+w,i//2*h+h))
def small(im,w=760):
    im=im.resize((w,round(im.height*w/im.width)),Image.LANCZOS); o=io.BytesIO(); im.save(o,'PNG',optimize=True); return b64(o.getvalue(),'image/png')
def pair(o,n,i,t): return f'<figure class="ba"><figcaption>{t}</figcaption><div><span><img loading="lazy" src="{small(tile(o,i))}" alt="{e(t)} Earlier build."><em>Last time</em></span><span><img loading="lazy" src="{small(tile(n,i))}" alt="{e(t)} New build."><em>Now</em></span></div></figure>'
FIX1=pair('p_old.png','p_new.png',0,"Des Voeux Road West corner house, seventh floor. The hoods are now red-brown, as in its photo.")
FIX2=pair('p_old.png','p_new.png',2,"Rack under a flat window, Queen's Road West.")
FIX3=pair('u_old.png','u_new.png',4,'Air conditioner on its brackets.')
CJ=json.load(open('tools/source/city/parts/cuts.json'))['storeys']; BN=json.load(open('tools/source/city/parts/block_-7_-2.json'))['buildings']
R8=Image.open(S/'r8.png').convert('RGB')
SPOT={'strip over panel':(0,(2,38,104,412)),'hood and ledge':(1,(540,85,672,470)),'windows under one hood':(2,(1504,596,1698,925)),'hood over each pair':(3,(1504,98,1666,380)),'strip under a lip':(4,(4,570,90,890)),'two flats, four windows':(5,(1006,84,1180,384))}
NOTES=''
for k,(i,box) in SPOT.items():
    who=[f'{b[:-5]} ({ {"N":"north","E":"east","S":"south","W":"west"}[s] })' for b,x in BN.items() for s,z in x.get('storeys',{}).items() if z==k]
    ref=R8.crop(box); o=io.BytesIO(); ref=ref.resize((round(ref.width*360/ref.height),360),Image.LANCZOS); ref.save(o,'JPEG',quality=85)
    src_=''.join(f'<li>{e(x["where"])}: {e(x["shows"])}</li>' for x in CJ[k]['sources'])
    NOTES+=f'<figure class="nt"><figcaption><strong>{k[0].upper()+k[1:]}.</strong> {e(CJ[k]["what"])}.<small>Used by {", ".join(who)}</small></figcaption><div><img loading="lazy" src="{small(tile("fr.png",i),640)}" alt="Model: {k}"><img loading="lazy" src="{b64(o.getvalue(),"image/jpeg")}" alt="Photo evidence: {k}"></div><details><summary>Sources</summary><ul>{src_}</ul></details></figure>'
K.CUTS.update(json.load(open('tools/source/city/parts/cuts.json'))['cuts'])
TONE={'glass':'#8fb4a8','dark glass':'#23292b','strip glass':'#5f7482','dark louvre':'#3a3d3f','louvre':'#a9aba8','band':'#d9d0ba','planting':'#5f8f33','ribs':'#d6d5ce'}
def draw(node,w,h,t,k=11):
    p=''.join(f'<rect x="{a*k:.1f}" y="{(h-y1)*k:.1f}" width="{(b-a)*k:.1f}" height="{(y1-y0)*k:.1f}" fill="{TONE[n]}" stroke="#777" stroke-width=".6"><title>{n}, {b-a:.2f} × {y1-y0:.2f} m</title></rect>' for a,b,y0,y1,n in K.cut(node,0,w,0,h))
    return f'<figure><svg width="{w*k:.0f}" height="{h*k:.0f}" role="img" aria-label="{t}"><rect width="100%" height="100%" fill="#e9e6df"/>{p}</svg><figcaption>{t}<small>{w:g} m wide, {h:g} m high</small></figcaption></figure>'
note=json.load(open('tools/source/city/parts/block_-7_-2.json'))['buildings']['B329891649402063C0']['split']
FIT=draw('@planted glass front',3.6,19.6,'Real: Soho 189, east side')+draw('@planted glass front',7.3,13.1,'Real: Soho 189, east side, over the entrance')+draw('@planted glass front',10,26,'Test size only, no real building')
FIT2=draw(note['S'][0]['cut'],13.4,5.51,"Real: Soho 189, front on Queen's Road West",18)+draw(note['S'][0]['cut'],8,7.2,'Test size only, no real building',18)
nt=collections.Counter(x['kind'] for x in d['tree'])
kpb=[len({p['kind'] for p in parts if p['building']==b}) for b in bids if b in {r['id'] for r in in_['buildings']}]
tpl=open(HERE/'parts_report.html').read()
rep=dict(FIX1=FIX1,FIX2=FIX2,FIX3=FIX3,NOTES=NOTES,POTN=str(cnt['flower pot']),X6=str(XN['block_-6_-2'][0]),X6B=str(XN['block_-6_-2'][1]),D8=f"{XN['block_-8_-2'][2]:.1f}",FIT=FIT,FIT2=FIT2,NF=f"{nt['floor']:,}",NY=f"{nt['bay']:,}",NO=f"{sum('of' in p for p in parts):,}",N3=str(len(K.pick(parts,'*/3/*/window'))),DATA=data,META=json.dumps(dict(n=len(q),kinds=[[K.KINDS[k][0],K.KINDS[k][1],K.KINDS[k][3],list(G).index(K.KINDS[k][2])] for k in kinds],groups=list(G.values()),srcs=srcs,bids=bids,P=P,SK=SK,SC=SC,cams=cams),ensure_ascii=False,separators=(',',':')),
 POD=str(round(next(r for r in in_['buildings'] if r['id']=='B329891649402063C0')['integrity'],1)),PODO=str(round(old['B329891649402063C0']['integrity'],1)),CAT=cat,SLOTS=st,BUILD=bt,UNNAMED=ut,BA=bas,REFS=refs,SHEETS=sheets,GEN=''.join(gen),NP=f'{len(parts):,}',NT=f'{len(q):,}',NS=str(len(L)),NU=str(len(d['unnamed'])),NK=str(len(cnt)),NB=str(len(in_['buildings'])),
 IO=str(o_['integrity_mean']),IN=str(n_['integrity_mean']),AO=str(o_['integrity_by_visible_area']),AN=str(n_['integrity_by_visible_area']),KMIN=str(min(kpb)),KMED=f'{np.median(kpb):.0f}',KMAX=str(max(kpb)),
 PS=f"{100*ts['survey']/len(parts):.0f}",PP=f"{100*ts['photo model']/len(parts):.0f}",PR=f"{100*ts['rule']/len(parts):.0f}",SCOUNT=', '.join(f'{n} {k}' for k,n in sc.most_common()),SAMPLE=e(json.dumps({k:x for k,x in L[0].items() if k!='part'},indent=1)),
 SBTN=''.join(f'<button data-f="{k}"><i style="background:{SC[k]}"></i>{k} {sc[k]}</button>' for k in SC))
for k,x in rep.items(): tpl=tpl.replace('{{'+k+'}}',x)
assert '{{' not in tpl.split('<script')[0]
OUT.write_text(tpl); print(len(tpl)/1e6,'MB', o_['broken'],n_['broken'],ts,sc)
