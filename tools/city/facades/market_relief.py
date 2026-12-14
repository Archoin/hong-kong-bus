"""Masonry, fanlights, cast iron, lanterns and station louvres, in survey space."""
import math
from collections import defaultdict

import bpy
from mathutils import Vector

from market_bays import openings


def build(panels, specs, make_mat, box, strut):
    buckets = defaultdict(lambda: ([], []))
    up = Vector((0,0,1))
    stone, brick, iron, brass, lamp = 'Limestone', 'Oxide', 'Iron', 'Brass', 'Lantern'
    palette = {
        stone: ((.70,.57,.40,1),.74,.01), brick: ((.28,.046,.029,1),.71,.02),
        iron: ((.028,.043,.042,1),.39,.57), brass: ((.49,.256,.072,1),.37,.64),
        lamp: ((.92,.67,.35,1),.29,.05),
    }

    def point(x, d, z):
        return origin + tangent*x + normal*d + up*z

    def bar(mat, x, d, z, w, depth, height):
        box(*buckets[mat],point(x,d,z),tangent,normal,w,depth,height)

    def ring(x, d, h, rx, rz, thickness, depth, mat, segments=16, full=False, striped=False):
        # Offset two elliptical arcs and join the front and return faces.
        verts, faces = buckets[mat]
        for i in range(segments):
            if striped and i%2:
                continue
            index = len(verts)
            for j in (i,i+1):
                a = (2 if full else 1)*math.pi*j/segments
                for r,v in [(0,0),(thickness,0),(thickness,depth),(0,depth)]:
                    verts.append(tuple(point(x+(rx+r)*math.cos(a),d+v,h+(rz+r)*math.sin(a))))
            for f in [(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(0,3,2,1),(4,5,6,7)]:
                faces.append(tuple(index+k for k in reversed(f)))

    def lantern(x,d,h):
        bar(iron,x,d+.23,h+.36,.085,.59,.085)
        strut(*buckets[iron],point(x,d,h+.69),point(x,d+.41,h+.36),.026)
        bar(brass,x,d+.44,h+.27,.085,.085,.19)
        bar(lamp,x,d+.44,h,.22,.22,.39)
        for z,w in [(-.23,.28),(.22,.35),(.29,.22)]:
            bar(iron,x,d+.44,h+z,w,w,.068)
        for s in (-1,1):
            for t in (-1,1):
                bar(iron,x+.112*s,d+.44+.112*t,h,.024,.024,.43)

    for bid, info in panels.items():
        cfg = specs[bid].get('relief',{})
        if not (cfg.get('market') or cfg.get('ventilation')):
            continue
        l,r,b,t,z,_ = info['bounds']
        origin = Vector(((l+r)/2,(b+t)/2,z))
        for side,offset in zip('SENW', (0,90,180,270)):
            angle = math.radians(offset - (15 if cfg.get('market') else 14.4))
            tangent = Vector((math.cos(angle),math.sin(angle),0))
            normal = tangent.cross(up)
            if cfg.get('ventilation'):
                if side not in 'SN':
                    continue
                x,d,h = (1.60,3.613,5.48) if side == 'S' else (-3.52,1.79,5.57)
                ring(x,d-.08,h,1.97,1.97,.23,.21,stone,40,True)
                ring(x,d+.09,h,1.94,1.94,.055,.06,brass,40,True)
                for j in range(-16,17):
                    y = j*.116
                    w = 2*math.sqrt(1.97**2-y*y)
                    bar(iron,x,d,h+y,w,.095,.121)
                    bar(stone,x,d+.058,h+y+.04,w,.07,.017)
                continue

            end = side in 'SN'
            wall = dict(S=24.36,N=24.54,E=11.61,W=11.50)[side]
            for bay in openings(side):
                x,bottom,h,r,rise,d,kind = bay
                is_shop = kind == 'shop'
                portal = kind == 'portal'
                face = 13.31 if side == 'E' and abs(x)>15 else wall
                if not end and kind == 'sash':
                    face = 11.17 if side == 'E' else 11.49
                if kind == 'lancet':
                    face -= .38
                if bottom > 14:
                    face -= .15
                ring(x,face-.12,h,r,rise,.26 if portal else .135,.21,stone if end else brick)
                if is_shop and side == 'E':
                    ring(x,face-.055,h,r+.1,rise+.1,.53,.19,stone,17,striped=True)
                    ring(x,face-.02,h,r+.63,rise+.63,.07,.19,stone)
                if kind in ('lancet','portal','shop') or bottom>9:
                    bar(stone,x,face+.09,h+rise+.17,.30,.18,.4)
                # Operable casements and the radial bars of the fixed fanlight.
                bar(iron,x,d+.06,h,r*2,.105,.093)
                for i in (-2,-1,0,1,2):
                    bar(iron,x+i*(r-.04)/2,d+.054,(bottom+h)/2,.061,.093,h-bottom)
                for i in range(1,6):
                    a = i*math.pi/6
                    strut(*buckets[iron],point(x,d+.075,h),
                          point(x+r*math.cos(a),d+.075,h+rise*math.sin(a)),.023)
                if kind in ('sash','lancet'):
                    bar(stone,x,face-.04,bottom-.06,2*r+.36,.38,.14)
                    bar(iron,x,d+.06,(bottom+h)/2,2*r,.10,.065)
                else:
                    for s in (-1,1):
                        bar(brass,x+.14*s,d+.17,1.68,.044,.06,.58)
                        for level in (1.4,1.96):
                            bar(brass,x+.14*s,d+.11,level,.044,.15,.046)
                if is_shop:
                    for level in (2.97,3.57):
                        bar(brass,x,wall-.16,level,r*2,.11,.069)
                    for sign in (-1,1):
                        for level in (1.03,1.47,1.91):
                            bar(iron,x+1.41*sign,d+.08,level,.86,.18,.044)
                        bar(lamp,x+1.41*sign,d+.13,2.73,.69,.11,.045)
                if portal:
                    for s in (-1,1):
                        lantern(s*4.49,wall,3.71)
                        bar(stone,x+s*3.71,wall-.06,1.71,.22,.31,2.52)
                    ring(x,wall+.05,h,r+.32,rise+.32,.105,.13,stone,28)
                    for i in (-1,0,1):
                        bar(brass,x+i*2.42,wall-.50,9.97,.09,.14,3.18)

            if end:
                for s in (-1,1):
                    bar(stone,s*8.5,wall+.02,13.13,9.67,.58,.22)
                    for a in (4.1,12.71):
                        for j in range(4):
                            bar(stone,s*a,wall,13.75+j*1.10,1.09,.23,.49)
                    for x in (8.44,12.31):
                        bar(iron,s*x,wall+.085,6.82,.085,.13,12.53)
                        for h in range(1,13,2):
                            bar(brass,s*x,wall+.085,h,.133,.18,.07)
            else:
                for x in (-14.41,-8.94,-2.96,3.05,8.97,14.48):
                    lantern(x,wall,3.29)
                for x in (-14.63,14.69):
                    bar(iron,x,wall+.14,6.83,.13,.14,12.62)
                bar(stone,0,wall+.035,6.98,29.68,.38,.16)
    objects = []
    for key,(v,f) in buckets.items():
        name = 'Market_' + key
        mat = make_mat(name,*palette[key])
        if key == lamp:
            shader = mat.node_tree.nodes.get('Principled BSDF')
            shader.inputs['Emission Color'].default_value = (1,.52,.19,1)
            shader.inputs['Emission Strength'].default_value = 1
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(v,[],f)
        mesh.materials.append(mat)
        mesh.update()
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        objects.append(obj)
    return objects
