"""How well does each trial window sit on the wall that the player sees? Run from the repository root after town.gd -- measure.

The game's collision walls differ from the visible ones, so this casts rays at the visible walls. Writes <street>_fit2.json.
"""
import json,struct,numpy as np,collections,glob
T=json.load(open('captures/windows/town.json')); DT={5121:np.uint8,5123:np.uint16,5125:np.uint32,5126:np.float32}
def tris(b):
    d=open(f'assets/city/blocks/{b}.glb','rb').read();n=struct.unpack('<I',d[12:16])[0];j=json.loads(d[20:20+n]);B=d[28+n:];o=[]
    def acc(i):
        a=j['accessors'][i];v=j['bufferViews'][a['bufferView']];c={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']];t=DT[a['componentType']];s=v.get('byteOffset',0)+a.get('byteOffset',0);assert not v.get('byteStride') or v['byteStride']==c*np.dtype(t).itemsize
        return np.frombuffer(B,t,a['count']*c,s).reshape(-1,c)
    for m in j['meshes']:
        for p in m['primitives']: o.append(acc(p['attributes']['POSITION'])[acc(p['indices']).ravel()].reshape(-1,3,3))
    return np.concatenate(o).astype(float)+np.array(json.load(open(f'assets/city/frontage/{b}_shells.json'))['center'])
sock={s['socket_id']:(f.split('/')[-1][:-13]) for f in glob.glob('assets/city/frontage/*_sockets.json') for s in json.load(open(f))['sockets']}
C={}
def cast(tr,o,d):
    e1=tr[:,1]-tr[:,0];e2=tr[:,2]-tr[:,0];h=np.cross(d,e2);a=(e1*h).sum(1);ok=abs(a)>1e-9;a=np.where(ok,a,1);s=o-tr[:,0];u=(s*h).sum(1)/a;q=np.cross(s,e1);v=(q@d)/a;t=(e2*q).sum(1)/a
    g=ok&(u>=0)&(v>=0)&(u+v<=1)&(t>0);return t[g].min() if g.any() else None
tot=collections.Counter()
for t in T:
    F=json.load(open(f"captures/windows/town/{t['key']}_fit.json"));U=[u for u in t['units'] if u['win']];c=collections.Counter()
    bs=sorted({sock[u['socket']] for u in U})
    for b in bs: C.setdefault(b,tris(b))
    tr=np.concatenate([C[b] for b in bs])
    for u,f in zip(U,F):
        assert u['socket']==f['socket'];n=np.array(u['n'],float);x=np.cross([0,1,0],n);o=np.array([u['x'],u['base'],u['z']]);near=tr[(abs(tr.mean(1)-o).max(1)<60)]
        h=[y for y in f['hits'] if y is not None];face=min(2.4,max(-2.4,max(h)))+.07 if h else .07;w=f['wide'];size=w*.56
        def bur(ys):
            k=[]
            for dx in(-.42,-.14,.14,.42):
                for y in ys:
                    r=cast(near,o+x*dx*w+np.array([0,y,0])+n*(face+3),-n);k.append(r is not None and r < 3)
            return sum(k)/len(k)
        f['win_buried']=bur([.42+.15,.42+size/2,.42+size-.1]);f['board_buried']=bur([.42+size+.2,.42+size+.05+w*.18]);   # share of points where the visible wall is in front
        sp=(max(h)-min(h)) if len(h)==9 else 9
        g=f['ground'] is not None and abs(f['ground'])<=.15
        k=[]
        if sp>.2:k.append('uneven wall')
        if f['win_buried']>.2:k.append('window behind wall')
        if f['board_buried']>.2:k.append('sign behind wall')
        if not g:k.append('ground')
        f['bad']=k;c.update(k);c['good']+=not k;c['n']+=1
    json.dump(F,open(f"captures/windows/town/{t['key']}_fit2.json",'w'));tot.update(c);print(t['name'],dict(c))
print(dict(tot))
