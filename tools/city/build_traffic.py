"""Build the small supporting cast for the PBR trailer. +Y faces down the road."""
from pathlib import Path
import math

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
bpy.ops.wm.read_factory_settings(use_empty=True)
work = ROOT / 'captures/street_build'
work.mkdir(exist_ok=True, parents=True)


def paint(name, hexcolour, rough=.29, metal=.26, emit=0.):
    m = bpy.data.materials.new('Fleet_'+name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(hexcolour[k:k+2],16)/255)**2.2 for k in (0,2,4)) + (1,)
    bs.inputs['Base Color'].default_value = rgba
    bs.inputs['Metallic'].default_value = metal
    bs.inputs['Roughness'].default_value = rough
    if emit:
        bs.inputs['Emission Color'].default_value = rgba
        bs.inputs['Emission Strength'].default_value = emit
    return m


rubber = paint('Tyre','181922',.84,0)
trim = paint('Rail','27323e',.37,.4)
silver = paint('Alloy','cfdbdd',.22,.68)
glass = paint('Smoke','214153',.15,.52)
red = paint('Carmine','d62736')
ivory = paint('Pearl','e8ece5')
sea = paint('Ocean','008b92')
gold = paint('Ochre','f3ae37')
head = paint('Head','f9f6dc',emit=2.6)
tail = paint('Tail','f42c19',emit=1.5)
led = paint('LED','ffbc57',emit=2.1)
parts = []


def part(m, bevel=0):
    o = bpy.context.object
    o.data.materials.append(m)
    if bevel:
        mod = o.modifiers.new('Fold','BEVEL')
        mod.width, mod.segments = bevel, 2
        bpy.ops.object.modifier_apply(modifier=mod.name)
    parts.append(o)


def box(m,x,y,z,w,d,h,r=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(x,y,z))
    bpy.context.object.dimensions = (w,d,h)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    part(m,r)


def cabin(m, low, high):
    verts = [(s*w/2,y,z) for z,w,rear,front in [low,high]
             for s,y in [(-1,rear),(1,rear),(1,front),(-1,front)]]
    mesh = bpy.data.meshes.new('Taper')
    mesh.from_pydata(verts,[],[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
    o = bpy.data.objects.new('Cabin',mesh)
    bpy.context.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    part(m,.042)


def rod(m,a,b,width):
    a,b = Vector(a),Vector(b)
    box(m,*((a+b)/2),width,width,(b-a).length)
    bpy.context.object.rotation_euler = (b-a).to_track_quat('Z','Y').to_euler()


def letters(value,y,z,height,m):
    bpy.ops.object.text_add(location=(0,y,z),rotation=(math.pi/2,0,math.pi))
    data = bpy.context.object.data
    data.align_x = data.align_y = 'CENTER'
    data.body, data.size, data.space_character = value,height,1.12
    bpy.ops.object.convert(target='MESH')
    part(m)


def lower(w,length,axles,radius):
    box(rubber,0,0,.26,w*.78,length-.52,.20,.04)
    for s in (-1,1):
        for y in axles:
            for r,dep,x,m in [(1,.29,-.12,rubber),(.61,.06,.036,silver),(.35,.066,.044,trim),(.17,.07,.05,silver)]:
                bpy.ops.mesh.primitive_cylinder_add(vertices=18,radius=radius*r,depth=dep,
                    location=(s*(w/2+x),y,radius),rotation=(0,math.pi/2,0))
                part(m,.016)
        box(trim,0,s*length/2,.35,w-.06,.13,.13,.032)
        box(ivory if s>0 else gold,0,s*(length/2+.048),.51,.5,.04,.135)
        for t in (-1,1):
            box(head if s>0 else tail,t*(w/2-.255),s*(length/2+.012),.68,.36,.077,.16,.023)
            box(gold,t*(w/2-.098),s*(length/2+.054),.66,.069,.02,.135)


def finish(name,x):
    bpy.ops.object.select_all(action='DESELECT')
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    obj = bpy.context.object
    bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
    obj.name = obj.data.name = name
    obj.location.x = x
    parts.clear()


box(red,0,0,.62,1.76,4.66,.72,.092)
cabin(glass,(.91,1.71,-1.76,1.48),(1.53,1.44,-1.11,.86))
box(silver,0,-.124,1.53,1.5,2.1,.104,.046)
box(head,0,-.04,1.668,.61,.25,.18,.025)
letters('TAXI',.09,1.67,.155,trim)
for s in (-1,1):
    for y,ty in [(-1.7,-1.1),(-.25,-.31),(1.41,.84)]:
        rod(silver if y< -1 else trim,(s*.85,y,.96),(s*.72,ty,1.52),.069)
    box(silver,s*.888,0,.84,.025,4.47,.045)
    for y in (-1.21,.04):
        box(trim,s*.89,y,.9,.038,.18,.043)
    box(red,.965*s,1.14,1.04,.23,.16,.125,.036)
box(trim,0,2.335,.72,.89,.048,.16)
for i in range(7):
    box(silver,(i-3)*.107,2.36,.72,.022,.017,.143)
lower(1.76,4.66,[-1.4,1.39],.331)
finish('Taxi',-4)

box(ivory,0,-.11,1.19,1.92,4.83,1.89,.105)
box(ivory,0,2.25,.7,1.89,.56,.84,.07)
cabin(glass,(1.06,1.89,2.21,2.48),(2.04,1.86,1.69,1.79))
for s in (-1,1):
    box(glass,.96*s,1.26,1.585,.026,1.21,.86,.022)
    box(trim,.97*s,-.57,1.24,.024,2.06,.04)
    box(sea,.963*s,-.1,.72,.024,4.49,.22)
    box(trim,.98*s,.44,1.02,.038,.19,.055)
    box(trim,1.05*s,1.84,1.44,.17,.18,.31,.035)
    box(glass,.45*s,-2.528,1.6,.79,.03,.76)
box(trim,0,-2.536,1.18,.028,.025,1.71)
lower(1.92,5.06,[-1.56,1.51],.365)
finish('Van',0)

box(sea,0,0,2.29,2.46,11.4,4.08,.13)
box(ivory,0,0,4.313,2.42,11.27,.155,.071)
box(silver,0,-2.7,4.44,1.84,3.2,.14,.053)
for z,h in [(1.55,1.15),(3.36,1.31)]:
    box(glass,0,.06,z,2.49,11.36,h,.079)
    for s in (-1,1):
        for j in range(9):
            box(trim,1.248*s,-5.42+j*1.35,z,.024,.095,h)
        box(trim,0,5.737*s,z,.064,.028,h-.07)
        box(ivory,1.236*s,0,z-h/2-.055,.028,11.18,.11)
for y in (4.39,.33):
    box(trim,-1.245,y,1.27,.06,1.35,2.06)
    for d in (-.31,.31):
        box(glass,-1.284,y+d,1.31,.026,.56,1.87)
        box(gold,-1.305,y+d,1.36,.025,.51,.056)
box(trim,0,5.72,2.41,2.23,.076,.48)
letters('7   CENTRAL',5.765,2.41,.34,led)
for s in (-1,1):
    box(gold,s*1.233,0,2.46,.02,11.16,.14)
    box(trim,s*1.31,5.45,2.33,.41,.095,.08)
    box(trim,s*1.48,5.45,2.08,.12,.28,.51,.044)
for i in range(8):
    box(trim,0,-5.718,.95+i*.098,2,.05,.053)
lower(2.46,11.4,[-3.98,-2.71,3.36],.513)
finish('Deck',4)

bpy.ops.wm.save_as_mainfile(filepath=str(work/'fleet.blend'))
bpy.ops.export_scene.gltf(filepath=str(ROOT/'assets/city/roads/traffic.glb'),export_format='GLB')
