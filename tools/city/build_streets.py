"""Blender, after prepare_streets.py. Non-colliding PBR street furniture and paint."""
import json
import math
import random
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'captures/street_build'
layout = json.loads((SOURCE/'layout.json').read_text())
terrain = json.loads((ROOT/'assets/map_data/district.json').read_text())['terrain']
grid = np.fromfile(ROOT/terrain['file'].removeprefix('res://'), dtype='<f4').reshape(terrain['nz'], terrain['nx'])
# Furniture sites that Street View shows are empty (see the file for evidence).
EXCLUDED_SITES = {(row['corridor'], row['site']) for row in json.loads(
    (ROOT/'tools/source/city/street_prop_exclusions.json').read_text())['sites']}
bpy.ops.wm.read_factory_settings(use_empty=True)


def height(x, z):
    u, v = [(q-o)/terrain['step'] for q,o in zip((x,z),terrain['origin'])]
    i, j = math.floor(u), math.floor(v)
    u, v = u-i, v-j
    a,b = grid[j,i:i+2]
    d,c = grid[j+1,i:i+2]
    return float(a+(b-a)*u+(c-b)*v if u>=v else a+(d-a)*v+(c-d)*u)


def material(name, colour, rough, metal=0, glow=False, texture=False):
    m = bpy.data.materials.new('Transit_'+name)
    m.use_nodes = True
    m.use_backface_culling = True
    nt = m.node_tree
    bs = nt.nodes.get('Principled BSDF')
    rgb = tuple((int(colour[i:i+2],16)/255)**2.2 for i in (0,2,4)) + (1,)
    bs.inputs['Base Color'].default_value = rgb
    bs.inputs['Roughness'].default_value = rough
    bs.inputs['Metallic'].default_value = metal
    if glow:
        bs.inputs['Emission Color'].default_value = rgb
        bs.inputs['Emission Strength'].default_value = 1
    if texture:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(str(SOURCE/('signs.png' if texture is True else texture)))
        tex.image.name = 'Transit'+name
        tex.image.pack()
        for channel in (('Base Color','Emission Color') if glow else ('Base Color',)):
            nt.links.new(tex.outputs['Color'],bs.inputs[channel])
    return m


steel = material('Steel','adbdc0',.31,.65)
graphite = material('Frame','243b49',.38,.38)
red = material('Bus','bd3039',.29,.23)
jade = material('Minibus','06846a',.29,.23)
wood = material('Seat','b87546',.62)
strip = material('Lighting','ffe4b3',.38,glow=True)
signs = material('Wayfinding','ffffff',.36,glow=True,texture=True)
yellow = material('Yellow','ffce38',.62)
white = material('White','fcf8e4',.64)
up = Vector((0,0,1))


class Batch:
    def __init__(self, name, origin):
        self.name, self.origin = name, origin
        self.vertices, self.faces, self.uv, self.indices, self.mats = [], [], [], [], []

    def quad(self, mat, verts, rect=(0,0,1,1)):
        n = len(self.vertices)
        self.vertices.extend(v-self.origin for v in verts)
        self.faces.append((n,n+1,n+2,n+3))
        if mat not in self.mats:
            self.mats.append(mat)
        self.indices.append(self.mats.index(mat))
        x,y,X,Y = rect
        self.uv.extend([(x,y),(X,y),(X,Y),(x,Y)])

    def finish(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices,[],self.faces)
        for m in self.mats:
            mesh.materials.append(m)
        mesh.polygons.foreach_set('material_index',np.array(self.indices,dtype=np.int32))
        uv = mesh.uv_layers.new()
        uv.data.foreach_set('uv',np.array(self.uv,dtype=np.float32).ravel())
        mesh.update()
        obj = bpy.data.objects.new(self.name,mesh)
        obj.location = self.origin
        bpy.context.collection.objects.link(obj)


def shelter(stop):
    x,z,w,d = stop['site']
    a,b = stop['tangent']
    t, out = Vector((a,-b,0)), Vector((b,a,0))
    origin = Vector((x,-z,height(x,z)))
    batch = Batch('Bay_%02d'%stop['id'],origin)
    accent = jade if stop['mini'] else red

    def point(u,v,h):
        return origin+t*u+out*v+up*h

    def beam(mat,u,v,h,width,depth,thick):
        p = [point(u+i*width/2,v+j*depth/2,h+k*thick/2) for k in (-1,1)
             for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]
        for face in [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]:
            batch.quad(mat,[p[i] for i in face])

    def upright(u,v,top):
        base = point(u,v,0)
        h = height(base.x,-base.y)-origin.z-.12
        beam(steel,u,v,(top+h)/2,.095,.095,top-h)
        beam(graphite,u,v,h+.24,.14,.14,.48)

    def board(u,v,h,width,thick,region,back=False):
        x0, y0 = stop['id']%2*1024, stop['id']//2*192
        l,r,top,bot = region
        uv = ((x0+l)/2048,1-(y0+bot)/4096,(x0+r)/2048,1-(y0+top)/4096)
        side = -1 if back else 1
        batch.quad(signs,[point(u+i*width*side/2,v,h+j*thick/2)
                          for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))],uv)

    if d>=1:
        # Cantilevered folded metal roof, fascia, light diffusers, rear guard and slatted seat.
        beam(graphite,0,0,2.91,w,d,.12)
        beam(steel,0,0,2.99,w-.05,d-.07,.06)
        for u in (-w*.41,w*.41):
            upright(u,d*.36,2.88)
            beam(steel,u,0,2.79,.095,d-.07,.13)
        for s in (-1,1):
            beam(accent,0,s*(d/2-.07),2.79,w,.14,.37)
            beam(strip,0,s*d*.26,2.837,w*.76,.06,.028)
            board(0,s*(d/2+.007),2.79,min(w*.84,3.55),.32,(4,1019,4,105),s>0)
        beam(steel,0,d*.36,.92,w*.82,.07,.07)
        if w>=4:
            for j in range(3):
                beam(wood,0,d*.34-j*.13,.62,w*.64,.115,.075)
            for u in (-w*.25,w*.25):
                upright(u,d*.34-.13,.59)
                beam(graphite,u,d*.34-.13,.54,.09,.44,.09)
    # Separate public street plate, route enamel and timetable case.
    u = w*.45 if d>=1 else 0
    v = -.19*d if d>=1 else 0
    upright(u,v,2.55)
    for j,region in enumerate(((11,505,113,183),(523,1013,113,183))):
        width = min(w,1.38)
        c = u-width*.46 if d>=1 else 0
        h = 2.36-j*.28
        beam(graphite,c,v,h,width,.119,.266)
        for s in (-1,1):
            board(c,v+s*.063,h,width-.026,.229,region,s>0)
    beam(steel,u,v,1.46,.33,.10,.79)
    beam(accent,u,v-.056,1.77,.30,.03,.12)
    for j in range(6):
        beam(graphite,u,v-.053,1.62-.08*j,.245,.016,.017)
    batch.finish()


for stop in layout['stops']:
    if stop['site']:
        shelter(stop)

# Split each stroke at the terrain grid boundaries and its NW-SE diagonals.
# Small tile-local meshes keep half-precision position compression off the paint.
tiles = {}
for lines,width,mat,lift in [(layout['markings'],.145,yellow,.091),(layout['arrows'],.21,white,.094),
                             (layout['market']['crossings'],.26,yellow,.099)]:
    for line in lines:
        for (x,z),(X,Z) in zip(line,line[1:]):
            dx,dz = X-x,Z-z
            length = math.hypot(dx,dz)
            if length<.001:
                continue
            tx,tz = -dz/length*width*.5,dx/length*width*.5
            splits = {0.,1.}
            for q,r in ((x,X),(z,Z),(x-z,X-Z)):
                for i in range(math.floor(min(q,r)/2)+1,math.ceil(max(q,r)/2)):
                    splits.add((2*i-q)/(r-q))
            tile = math.floor(x/160), math.floor(z/160)
            if tile not in tiles:
                tiles[tile] = Batch('Paint_%s_%s'%tile, Vector((tile[0]*160,-tile[1]*160,0)))
            cuts = sorted(splits)
            for a,b in zip(cuts,cuts[1:]):
                if (b-a)*length<.002:
                    continue
                pts = []
                for f,s in [(a,1),(b,1),(b,-1),(a,-1)]:
                    px,pz = x+dx*f+tx*s,z+dz*f+tz*s
                    pts.append(Vector((px,-pz,height(px,pz)+lift)))
                tiles[tile].quad(mat,pts)
for batch in tiles.values():
    batch.finish()
# Continuous beams use local tangent and up axes so sloping runs meet at
# exactly the same datum. Site the deck above the highest road grade.
def bar(batch, mat, p, q, width, depth=None):
    d = (q-p).normalized()
    side = up.cross(d)
    if side.length_squared < .00001:
        side = Vector((1,0,0))
    side.normalize()
    normal = d.cross(side)
    v = [r+side*i*width/2+normal*j*(depth or width)/2 for r in [p,q]
         for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    for face in [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]:
        batch.quad(mat,[v[i] for i in face])


def base(p):
    return Vector((p[0],-p[1],height(*p)))


def group(p):
    key = math.floor(p.x/140), math.floor(p.y/140)
    if key not in tiles:
        tiles[key] = Batch('Quay_%s_%s'%key,Vector((key[0]*140,key[1]*140,0)))
    return tiles[key]


tiles = {}
teal = material('Canopy','498485',.32,.39)
porcelain = material('Porcelain','e2e1d4',.49)
for site in layout['gantries']:
    origin = base(site['foot'])
    batch = group(origin)
    a,b = site['t']
    forward = Vector((a,-b,0))
    right = forward.cross(up)
    top = max(base((origin.x+right.x*i,-origin.y-right.y*i)).z for i in range(10)) + 7.15
    joint = Vector((origin.x,origin.y,top))
    bar(batch,graphite,origin-up*.35,origin+up*.55,.66)
    bar(batch,steel,origin,joint+up*.55,.36)
    for z in (-.48,.48):
        bar(batch,steel,joint+up*z,joint+up*z+right*8.78,.14)
    for i in range(9):
        x = joint + right*(i*.97)
        bar(batch,steel,x-up*.48,x+up*.48,.095)
        bar(batch,steel,x-up*.48,x+up*.48+right*.97,.09)
    for i,idx in enumerate(site['boards']):
        c = joint + right*(2.85+i*3.94) - forward*.21
        bar(batch,graphite,c-right*1.96,c+right*1.96,.22,1.99)
        corners = [c+right*u*1.93+up*v*.97-forward*.12
                   for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))]
        batch.quad(signs,corners,((idx*512+2)/2048,.0005,((idx+1)*512-2)/2048,.062))
        bar(batch,steel,c+up*1.04,c+up*1.04-forward*.66,.07)
        bar(batch,strip,c+up-forward*.64-right*.51,c+up-forward*.64+right*.51,.1)

for span in layout['walks']:
    a,b = base(span['a']),base(span['b'])
    batch = group(a)
    w = span['w']
    top = {32511520:12.7,907227670:11.6,913004386:11.6,1047369147:10.35,174870805:8.72}[span['way']]
    t = Vector((b.x-a.x,b.y-a.y,0)).normalized()
    side = up.cross(t)
    p = Vector((a.x,a.y,top))
    q = Vector((b.x,b.y,top))
    if span['bridge']:
        bar(batch,porcelain,p-t*.06,q+t*.06,w,.51)
        bar(batch,graphite,p-up*.42,q-up*.42,w*.62,.5)
        if span['support']:
            bar(batch,porcelain,a-up*.25,p-up*.46,.87)
        for s in (-1,1):
            u,v = [r+side*(w*.5-.09)*s for r in (p,q)]
            for j in (0.53,.9,1.35):
                bar(batch,steel,u+up*j,v+up*j,.065)
            for j in range(4):
                r = u.lerp(v,j/4)
                bar(batch,steel,r,r+up*1.38,.068)
        continue
    # Twin roof slopes, deep fascia, exposed rafters and warm fluorescent strips.
    for s in (-1,1):
        u,v = [r+side*w*.48*s for r in (p,q)]
        bar(batch,porcelain,u-t*.05,v+t*.05,.16,.32)
        bar(batch,teal,u+up*.12,v+up*.12,.18,.10)
        roof = [p+up*.47-t*.05,q+up*.47+t*.05,v+t*.05+up*.14,u-t*.05+up*.14]
        if s<0:
            roof.reverse()
        batch.quad(teal,roof)
        batch.quad(porcelain,[v-up*.06 for v in reversed(roof)])
        bar(batch,steel,p+up*.3,u,.12)
        bar(batch,strip,u.lerp(p,.18)+t*.9,v.lerp(q,.18)-t*.9,.068)
        if w > 4:
            # Paired Y supports and a louvred fascia on the pier concourse.
            for j in range(3):
                edge = up*(.06+j*.145)
                bar(batch,teal,u+edge,v+edge,.11,.086)
            leg = u.lerp(p,.1)
            bar(batch,porcelain,base((leg.x,-leg.y))-up*.28,leg,.26)
            bar(batch,porcelain,leg-up*1.3,leg-side*s*1.52,.16)
            bar(batch,teal,leg-up*1.35,leg-up*1.08,.31)
            bar(batch,strip,u-up*.22+t*.28,v-up*.22-t*.28,.071)
    if w<4:
        bar(batch,steel,a-up*.18,p+up*.28,.17)
        for s in (-1,1):
            bar(batch,steel,p-up*.85,p+side*s*w*.43,.092)
    bar(batch,porcelain,p+up*.48,q+up*.48,.16,.1)

for span in layout['rails']:
    a,b = map(base,span)
    if min(a.z,b.z)<2.7 or abs(a.z-b.z)>.45:
        continue
    batch = group(a)
    for p in (a,b):
        bar(batch,graphite,p-up*.11,p+up*1.16,.08)
    for j in (.24,.53,.82,1.15):
        bar(batch,steel if j==1.15 else graphite,a+up*j,b+up*j,.06 if j==1.15 else .036)
    bar(batch,porcelain,a,b,.23,.26)

# Clustered, irregular tree crowns with a lower shaded skirt and sunlit new growth.
rng = random.Random(701)
bark = material('Bark','726044',.88)
leaves = [material('Leaves'+str(i),c,.83) for i,c in enumerate(('315d45','4f7951','63934e','799e53'))]
def crown(batch,centre,radius,phase):
    rings = []
    for z,r in [(-.94,.26),(-.42,.9),(.28,1),(.82,.59),(1,.035)]:
        ring = []
        for i in range(8):
            t = phase+i*math.tau/8+z*.35
            l = radius*r*rng.uniform(.84,1.12)
            ring.append(centre+Vector((l*math.cos(t),l*math.sin(t),radius*z*.76)))
        rings.append(ring)
    for j,(a,b) in enumerate(zip(rings,rings[1:])):
        for i in range(8):
            batch.quad(leaves[min(3,max(0,j+rng.choice([-1,0,0])))],[a[i-1],a[i],b[i],b[i-1]])
    for i in (1,3,5):
        for a in (list(reversed(rings[0])),rings[-1]):
            batch.quad(leaves[1],[a[0],a[i],a[i+1],a[i+2]])

count = 0
for pt in layout['trees']:
    p = base(pt)
    if p.z<2.7:
        continue
    batch = group(p)
    h = rng.uniform(4.1,6.3)
    bar(batch,bark,p-up*.32,p+up*h,.32)
    for j in range(4):
        t = j*2.1+rng.random()*.45
        loc = p+up*(h+j*.29)+Vector((math.cos(t),math.sin(t),0))*(1.35 if j<3 else .15)
        bar(batch,bark,p+up*(h-1.65),loc,.16)
        crown(batch,loc,rng.uniform(1.42,2.06),t)
    count += 1
print('TREES',count)
for batch in tiles.values():
    batch.finish()


def market_streets(plan):
    """Use local origins so small plate lettering and tactile studs survive glTF."""
    batch = Batch('Market_Streets', Vector((-110,140,0)))
    enamel = material('Enamel','ffffff',.28,.09,texture='market_plates.png')
    paving = material('Tactile','e3ab45',.84)
    black = material('Signal','172329',.44,.31)
    amber = material('Button','ffb631',.5)
    stop = material('Pedestrian','fa3124',.35,glow=True)

    def direction(t):
        return Vector((t[0],-t[1],0)).normalized()

    def pole(p,h,r):
        for i in range(10):
            a,b = [p+Vector((math.cos(k*math.tau/10),math.sin(k*math.tau/10),0))*r for k in (i,i+1)]
            batch.quad(steel,[a-up*.18,b-up*.18,b+up*h,a+up*h])
            batch.quad(graphite,[a+up*h,b+up*h,p+up*(h+.02),p+up*h])
        bar(batch,graphite,p-up*.1,p+up*.36,r*2.6)

    for coords,t in plan['tactile']:
        along = direction(t)
        n = along.cross(up)
        p = base(coords)+up*.107
        for i in range(-2,3):
            a = p+along*(i*.33)
            bar(batch,paving,a-along*.16,a+along*.16,.52,.054)
            for j in range(-2,3):
                for k in (-1,0,1):
                    stud = a+n*(j*.1)+along*(k*.1)+up*.028
                    bar(batch,yellow,stud,stud+up*.019,.045)
    for p,q in plan['rails']:
        a,b = base(p),base(q)
        for loc in (a,b):
            bar(batch,steel,loc-up*.15,loc+up*1.12,.057)
        for h in (.28,1.07):
            bar(batch,steel,a+up*h,b+up*h,.065)
        for i in range(1,12):
            loc = a.lerp(b,i/12)
            bar(batch,steel,loc+up*.28,loc+up*1.07,.027)
    for coords,t,i in plan['plates']:
        p = base(coords)
        pole(p,3.17,.058)
        for j in (-1,1):
            x = direction(t)*j
            n = x.cross(up)
            c = p+up*2.84+n*.104
            bar(batch,graphite,c-x*1.06,c+x*1.06,.084,.55)
            corners = [c+x*u*1.04+up*v*.26+n*.045 for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))]
            batch.quad(enamel,corners,(.002,1-(i+1)*.25+.002,.998,1-i*.25-.002))
    for coords,t in plan['posts']:
        p,n = base(coords),direction(t)
        x = up.cross(n)
        pole(p,3.02,.063)
        c = p+up*2.56+n*.17
        bar(batch,black,c-x*.18,c+x*.18,.20,.74)
        for z in (-.01,.36):
            a = c+up*z+n*.15
            bar(batch,black,a-x*.18,a+x*.18,.20,.035)
        for z in (.17,-.17):
            a = c+up*z+n*.104
            bar(batch,graphite,a-x*.124,a+x*.124,.02,.25)
        a = c+up*.18+n*.12
        bar(batch,stop,a-up*.048,a+up*.045,.06)
        bar(batch,stop,a+up*.069,a+up*.106,.045)
        for s in (-1,1):
            bar(batch,stop,a+x*.021*s-up*.03,a+x*.021*s-up*.105,.025)
            bar(batch,stop,a+up*.031,a+x*.068*s-up*.033,.024)
        bar(batch,amber,p+up*.95,p+up*1.2,.20)
        bar(batch,black,p+up*1.07+n*.09,p+up*1.07+n*.14,.083)
    wires = [[Vector((x,-z,h)) for x,h,z in line] for line in plan['wires']]
    for line in wires:
        for a,b in zip(line,line[1:]):
            # Small overlap at the bevel prevents sub-pixel gaps at sharp bends.
            pad = (b-a).normalized()*.014
            bar(batch,black,a-pad,b+pad,.034)
    for coords,(x,z,h),t in plan['spans']:
        p = base(coords)
        n = direction(t)
        joint = Vector((p.x,p.y,h+6.5))
        pole(p,joint.z-p.z+.46,.092)
        target = Vector((x,-z,h+6.2))+n*2.075
        wire = min((q for path in wires for q in path),key=lambda q:(q-target).length)
        if (wire-target).length > 1:
            raise ValueError("Tram wire support lost its contact line")
        wire = wire + up*.30
        bar(batch,graphite,joint,wire,.044)
        bar(batch,graphite,joint+up*.39,joint-n*1.25,.043)
        bar(batch,black,wire,wire-up*.31,.055)
        for y in (.09,.15,.21):
            bar(batch,porcelain,wire-up*y,wire-up*(y+.035),.112)
    batch.finish()


market_streets(layout['market'])

plates = material('District','ffffff',.35,glow=True,texture='district_plates.png')
stone = material('Granite','aea79c',.79)
bronze = material('Bronze','a7804e',.34,.55)


def plaque(batch, centre, front, width, h, row):
    along = up.cross(front)
    bar(batch,graphite,centre-along*width*.51,centre+along*width*.51,.084,h+.05)
    verts = [centre+front*.046+along*u*width/2+up*v*h/2
             for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))]
    batch.quad(plates,verts,(.002,1-(row+1)*.25+.002,.998,1-row*.25-.002))


def streets(name, plan, row):
    # Individual kerbstones follow the grade. Recessed inlets sit inside
    # the carriageway alongside the original yellow lines.
    batch = Batch(name+'_Verge', base(plan['curb'][0][0]))
    for p,q in plan['curb']:
        a,b = base(p),base(q)
        pad = (b-a).normalized()*.009
        bar(batch,stone,a+pad+up*.056,b-pad+up*.056,.19,.17)
    for p,q in plan['drains']:
        a,b = base(p),base(q)
        t = (b-a).normalized()
        c = (a+b)*.5+up*.087
        bar(batch,graphite,c-t*.33,c+t*.33,.34,.023)
        for j in range(-4,5):
            v = c+t*(j*.071)+up*.014
            n = t.cross(up).normalized()
            bar(batch,steel,v-n*.15,v+n*.15,.025,.013)

    for i,(a,b) in enumerate(plan['sites']):
        p,q = base(a),base(b)
        if min(p.z,q.z)<2.7 or abs(p.z-q.z)>.28 or (name,i) in EXCLUDED_SITES:
            continue
        c = (p+q)*.5
        t = Vector((q.x-p.x,q.y-p.y,0)).normalized()
        n = up.cross(t)  # towards the road
        if i%8 == 0:
            bar(batch,graphite,c-up*.2,c+up*3.34,.12)
            bar(batch,bronze,c+up*.19,c+up*.44,.16)
            for side in (-1,1):
                plaque(batch,c+up*3+n*.11*side,n*side,2.06,.52,row)
        elif i%3 == 1:
            # Low granite planter with a stepped lip and clipped shrubs.
            for h,w,d,mat in ((.19,.71,.63,graphite),(.43,.78,.27,stone),(.58,.86,.08,porcelain)):
                bar(batch,mat,c-t*.97+up*h,c+t*.97+up*h,w,d)
            for j in (-1,0,1):
                crown(batch,c+t*(j*.57)+up*.81,.42,j)
        elif i%3 == 2:
            for j in (-1,1):
                v = c+t*j*.58
                bar(batch,graphite,v-up*.18,v+up*.49,.13,.48)
                bar(batch,graphite,v-n*.23,v-n*.32+up*.99,.065)
            for j in range(7):
                v = c+(n*(.24-.118*j)+up*.52 if j<5 else up*(.72+.15*(j-5))-n*.26)
                bar(batch,wood,v-t*.92,v+t*.92,.107 if j<5 else .055,.058 if j<5 else .13)
        else:
            for v in (p,q):
                bar(batch,graphite,v-up*.18,v+up*.89,.13)
                bar(batch,yellow,v+up*.69,v+up*.79,.135)
                bar(batch,steel,v+up*.89,v+up*.94,.14)
    batch.finish()


def man_mo(site):
    """Main hall and forecourt. Local +v runs from the street up the hill."""
    x,z = site['axis']
    along = Vector((x,-z,0))
    back = along.cross(up)
    w = site['width']
    origin = base(site['origin'])+along*w*.5
    batch = Batch('ManMo_Hall',origin)
    lacquer = material('Vermilion','ab3328',.37)
    tiles = material('Glaze','236052',.24)
    ridges = material('Jade','41806b',.28)
    shutter = material('Timber','542e2c',.53)

    def point(u,v,h):
        return origin+along*u+back*v+up*h

    def lintel(mat,u,v,h,length,depth,thickness):
        bar(batch,mat,point(u-length/2,v,h),point(u+length/2,v,h),depth,thickness)

    def roof(v,h,span,run,rise,count):
        # Folded slopes with upturned corners, glazed cover tiles and ridge caps.
        def tile(i,j):
            a = 2*i/count-1
            return point(a*span/2,v+j*run,h+rise*(1-abs(j))**1.7+.48*abs(a)**6)
        for i in range(count):
            for j in range(-3,3):
                a,b = j/3,(j+1)/3
                panel = [tile(i,a),tile(i,b),tile(i+1,b),tile(i+1,a)]
                batch.quad(tiles,panel)
                batch.quad(shutter,[p-up*.07 for p in reversed(panel)])
                bar(batch,ridges,panel[0],panel[1],.072)
            for j in (-1,0,1):
                bar(batch,bronze if j==0 else tiles,tile(i,j),tile(i+1,j),.17,.23)
        for s in (-1,1):
            end = tile(count if s>0 else 0,0)
            bar(batch,tiles,end,end+up*.49+along*s*.32,.21)
            for j in range(-3,3):
                bar(batch,ridges,tile(count,j/3),tile(count,(j+1)/3),.09)

    # Twin pitched roofs separated by a narrow courtyard.
    lintel(stone,0,10,.03,w,26.7,1.06)
    for v in (4.6,18.15):
        lintel(porcelain,0,v,2.84,w-.22,8.6,4.68)
        lintel(stone,0,v,.78,w,8.72,.54)
        lintel(lacquer,0,v,5.12,w+.32,8.94,.34)
        roof(v,5.38,w+1.24,5.07,2.22,52)
        for i in range(-2,3):
            u = i*2.42
            lintel(shutter,u,v-4.35,2.61,2.16,.15,3.96)
            for j in range(-4,5):
                lintel(lacquer,u+j*.22,v-4.46,3.19,.065,.08,2.21)
            for j in (2.1,3.62,4.27):
                lintel(bronze,u,v-4.46,j,2.13,.09,.058)
        for i in range(6):
            u = (i-2.5)*2.42
            lintel(lacquer,u,v-4.63,2.88,.31,.36,4.68)
            lintel(stone,u,v-4.63,.86,.49,.53,.65)
            lintel(bronze,u,v-4.63,4.82,.48,.55,.22)
    plaque(batch,point(0,-.36,4.73),-back,3.12,.79,0)
    for s in (-1,1):
        bar(batch,porcelain,point(s*5.9,8.9,2.1),point(s*5.9,13.9,2.1),.4,3.4)
        lintel(porcelain,s*4.48,-3,1.29,5.1,.42,3.55)
        lintel(stone,s*4.48,-3,.42,5.17,.49,1.22)
        lintel(porcelain,s*2.02,-3,1.9,.62,.65,4.66)
        lintel(lacquer,s*2.02,-3.34,2.34,.31,.04,2.83)
        lintel(tiles,s*2.02,-3,4.19,.83,.85,.23)
        for i in range(14):
            lintel(ridges,s*(2.5+i*.31),-3,3.28,.094,.88,.096)
        for i in range(3):
            u = s*(3.12+i*1.28)
            lintel(tiles,u,-3.222,2.21,.92,.05,.74)
            for j in (-1,0,1):
                lintel(porcelain,u+.22*j,-3.26,2.21,.06,.055,.74)
                lintel(porcelain,u,-3.26,2.21+.18*j,.92,.055,.046)
        lintel(tiles,s*4.52,-3,3.16,5.02,.81,.24)
        lintel(ridges,s*4.52,-3,3.35,5.1,.21,.2)
        for j in range(4):
            u = s*(2.34+j*1.12)
            lintel(bronze,u,-.43,4.62,.04,.04,.81)
            for h,r,mat in ((4.24,.28,bronze),(4.01,.46,strip),(3.8,.29,bronze),(3.62,.065,lacquer)):
                lintel(mat,u,-.43,h,r,r,.38 if mat==strip else .12)
    for u in (-5.6,5.6):
        trunk = point(u,11.3,.42)
        bar(batch,bark,trunk,trunk+up*7.8,.36)
        for i in range(5):
            angle = i*math.tau/5
            c = trunk+up*(7.7+.34*i)+Vector((1.55*math.cos(angle),1.55*math.sin(angle),0))
            bar(batch,bark,trunk+up*5.6,c,.14)
            crown(batch,c,2.25,angle)
    for i in range(4):
        lintel(stone,0,-3.62+i*.32,.04+i*.126,3.4,.33,.36)
    batch.finish()


for row,name in enumerate(('Hollywood','DesVoeux','Piers'),1):
    streets(name,layout['corridors'][name],row)
man_mo(layout['temple'])

def hillside_bases(sites):
    batch = Batch('Hollywood_Shops',Vector((-170,-165,25)))
    granite = material('Facing','656966',.5)
    display = material('Display','ffffff',.42,.09,glow=True,texture='hill_shops.png')
    light = material('Transom','eab368',.4,glow=True)

    def panel(p,q,lower,upper,i):
        x,y = (i%4)*.25, .75-(i//4)*.25
        batch.quad(display,[p+up*lower,q+up*lower,q+up*upper,p+up*upper],
                   (x+.002,y+.002,x+.248,y+.248))

    storefront = 0
    for index,site in enumerate(sites):
        for a,b in zip(site['ring'],site['ring'][1:]):
            p,q = base(a),base(b)
            top = site['top']+.15
            low = min(p.z,q.z,top)-.55
            p.z = q.z = top
            t = (q-p).normalized()
            n = t.cross(up)
            width = (q-p).length
            batch.quad(granite,[p-up*(top-low),q-up*(top-low),q,p])
            # Back the cut-away openings up to the underside of the intact
            # upper storey. The recess leaves the surveyed fascia visible.
            inset = n*.043
            units = max(1,round(width/4.3))
            for i in range(units):
                panel(p.lerp(q,i/units)-inset,p.lerp(q,(i+1)/units)-inset,
                      -.03,3.3,12+index%4)
            if width < 1.65:
                continue
            bar(batch,stone,p+n*.035,q+n*.035,.12,.26)
            bar(batch,bronze,p+n*.04-up*.22,q+n*.04-up*.22,.10,.06)
            count = max(1,round(width/4.4))
            for i in range(count):
                c = p.lerp(q,(i+.5)/count)
                drop = top-height(c.x,-c.y)
                if drop<1.55:
                    continue
                w = width/count-.41
                def beam(mat,depth,at,h):
                    mid = c+n*depth-up*at
                    bar(batch,mat,mid-t*w/2,mid+t*w/2,.035,h)
                mid = c+n*.041
                panel(mid-t*w/2,mid+t*w/2,-drop+.16,-.24,storefront%12)
                storefront += 1
                beam(light,.065,.23,.038)
                beam(stone,.062,drop-.26,.19)
                for j in (-1,1):
                    v = c+n*.065+t*j*w*.5
                    bar(batch,bronze,v-up*.39,v-up*(drop-.25),.06)
    batch.finish()


hillside_bases(layout['bases'])


def covered_walk(spans):
    batch = Batch('DesVoeux_Canopy',Vector((-70,132,4)))
    for wall,outer in spans:
        a,b = map(base,outer)
        x,y = map(base,wall)
        top = max(a.z,b.z,x.z,y.z)+3.22
        for p in (a,b,x,y):
            p.z = top
        t = (b-a).normalized()
        n = (a-x).normalized()
        count = round((b-a).length/2.4)
        batch.quad(steel,[a,b,y,x])
        batch.quad(porcelain,[v-up*.1 for v in (x,y,b,a)])
        bar(batch,teal,a,b,.19,.43)
        bar(batch,yellow,a+up*.18,b+up*.18,.20,.065)
        bar(batch,graphite,a-up*.22,b-up*.22,.20,.07)
        for i in range(count+1):
            p = a.lerp(b,i/count)
            q = x.lerp(y,i/count)
            foot = base((p.x,-p.y))
            bar(batch,steel,foot-up*.18,p,.103)
            bar(batch,graphite,p,q,.09,.28)
            bar(batch,steel,p-up*.77,p-n*.69,.072)
            for j in range(6):
                v = foot+up*(j*.165)
                bar(batch,yellow if j%2 else graphite,v,v+up*.165,.135)
            if i<count:
                start = p.lerp(q,.45)-up*.17
                bar(batch,strip,start+t*.26,start+(b-a)/count-t*.26,.092,.065)
                c = p+(b-a)/count*.5+n*.11
                bar(batch,strip,c-t*.26,c+t*.26,.047,.086)
    if spans:
        batch.finish()


covered_walk(layout['covers'])

bpy.ops.wm.save_as_mainfile(filepath=str(SOURCE/'street_review.blend'))
bpy.ops.export_scene.gltf(filepath=str(ROOT/'assets/city/roads/roam_streets.glb'), export_format='GLB')
