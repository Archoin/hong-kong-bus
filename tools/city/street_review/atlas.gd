extends "res://base.gd"

var pipes = {}
var geo
var directory
var base_power = {}
var scene_root
func add_line(node,row):
    var color = row[2]
    var power = row[4]
    var key = color+str(power)
    if not pipes.has(key):
        var mat = StandardMaterial3D.new()
        mat.albedo_color = Color(color)
        mat.cull_mode = BaseMaterial3D.CULL_DISABLED
        if power>0:
            mat.emission_enabled = true
            mat.emission = Color(color)
            mat.emission_energy_multiplier = power
        pipes[key] = [PackedVector3Array(),PackedVector3Array(),PackedInt32Array(),mat,node]
    var buf = pipes[key]
    var prev
    for point in row[1]:
        var pos = Vector3(point[0],point[1],point[2])
        if prev != null and pos.distance_to(prev)>.00001:
            var axis = (pos-prev).normalized()
            var a = axis.cross(Vector3.BACK if abs(axis.z)<.95 else Vector3.UP).normalized()
            var b = axis.cross(a)
            var count = buf[0].size()
            for j in 6:
                var t = TAU*j/6
                var dir = cos(t)*a+sin(t)*b
                var offset = row[3]*dir
                buf[0].append(prev+offset-axis*row[3]*.31)
                buf[0].append(pos+offset+axis*row[3]*.31)
                buf[1].append(dir)
                buf[1].append(dir)
                var u = count+j*2
                var v = count+((j+1)%6)*2
                buf[2].append_array(PackedInt32Array([u,v,u+1,v,v+1,u+1]))
        prev = pos

func spawn(id,pos,yaw=0):
    pipes.clear()
    make({id:geo[id]},0)
    var top = groups[id].back()
    top.reparent(scene_root,false)
    top.position = pos
    top.rotation_degrees.y = yaw
    if not pipes.is_empty():
        var obj = top.get_node_or_null("Mesh")
        var combined: ArrayMesh
        if obj == null:
            combined = ArrayMesh.new()
            obj = MeshInstance3D.new()
            obj.name = "Mesh"
            obj.mesh = combined
            top.add_child(obj)
        else:
            combined = obj.mesh
        for buf in pipes.values():
            var ar = []
            ar.resize(Mesh.ARRAY_MAX)
            ar[Mesh.ARRAY_VERTEX] = buf[0]
            ar[Mesh.ARRAY_NORMAL] = buf[1]
            ar[Mesh.ARRAY_INDEX] = buf[2]
            var s_idx = combined.get_surface_count()
            combined.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,ar)
            combined.surface_set_material(s_idx,buf[3])
    for obj in top.get_children():
        if obj is MeshInstance3D and obj.mesh != null:
            for s in obj.mesh.get_surface_count():
                var mat = obj.mesh.surface_get_material(s)
                if mat and mat.emission_enabled and not base_power.has(mat):
                    base_power[mat] = mat.emission_energy_multiplier
    return top

func street():
    spawn("street",Vector3.ZERO)
    for i in 4:
        spawn("shop"+str(i),Vector3(i*5-7.5,0,0))
    for i in 4:
        spawn(["S10","S15","S16","S12"][i],Vector3(i*5-7.5,3.15,.49))
    spawn("S03",Vector3(-4.48,4.72,1.22),-90)
    spawn("S04",Vector3(4.55,4.4,2.16),-90)
    spawn("S13",Vector3(-1.22,1.65,.26))
func run():
    geo = JSON.parse_string(FileAccess.get_file_as_string("res://geometry.json"))
    directory = JSON.parse_string(FileAccess.get_file_as_string("res://catalog.json"))
    directory.append({"id":"Street","form":"Street","w":20,"h":6})
    root.msaa_3d = Viewport.MSAA_4X
    root.add_child(cam)
    root.add_child(sun)
    sun.rotation_degrees = Vector3(-43,-32,0)
    sun.shadow_enabled = true
    cam.environment = env
    env.background_mode = Environment.BG_COLOR
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
    env.glow_enabled = true
    env.glow_intensity = .71
    env.glow_hdr_threshold = .88
    env.ssao_enabled = true
    env.ssao_radius = .49
    for item in directory:
        var id = item.id
        var w = item.w
        var h = item.h
        scene_root = Node3D.new()
        root.add_child(scene_root)
        var road = id=="Street"
        if road:
            street()
        else:
            var generated = spawn(id,Vector3.ZERO)
            generated.name = id
            var mesh_count = 0
            for child in generated.get_children():
                child.owner = generated
                assert(not (child is OmniLight3D))
                if child is MeshInstance3D: mesh_count += 1
            assert(mesh_count == 1)
            var packed = PackedScene.new()
            assert(packed.pack(generated)==OK)
            var path = "res://pieces/"+id+".scn"
            assert(ResourceSaver.save(packed,path,ResourceSaver.FLAG_COMPRESS)==OK)
            var loaded = load(path).instantiate()
            assert(loaded.get_child_count()==generated.get_child_count())
            loaded.free()
        for night in [true,false]:
            sun.light_energy = .11 if night else .95
            env.background_color = Color("0e1728") if night else Color("b6c6cf")
            sun.light_color = Color("9fbfff") if night else Color("ffeacc")
            env.ambient_light_color = Color("9cb3df") if night else Color("dfedff")
            env.ambient_light_energy = .31 if night else .58
            for l in lights:
                l.light_energy = (.94 if road else .11) if night else .05
            for m in base_power:
                m.emission_energy_multiplier = base_power[m]*(1.0 if night else .08)
            for angle in 2:
                var dist = max(h*1.6,w*1.15)
                cam.fov = 42
                if road:
                    cam.position = Vector3(-11.6,2.5,8.35) if angle==0 else Vector3(1,3,16)
                    cam.look_at(Vector3(-1.7,3.55,0) if angle==0 else Vector3(0,3,0))
                    cam.fov = 48
                else:
                    var second = Vector3(-.57,-.24,-.88) if item.form=="Projecting" else Vector3(.57,-.29,.88)
                    cam.position = (Vector3(.065,.025,1) if angle==0 else second)*dist
                    cam.look_at(Vector3.ZERO)
                await process_frame
                await RenderingServer.frame_post_draw
                root.get_texture().get_image().save_jpg("res://frames/"+id+("n" if night else "d")+str(angle)+".jpg",.95)
        scene_root.queue_free()
        base_power.clear()
        groups.clear()
        lights.clear()
        mats.clear()
        await process_frame
    quit()
