extends SceneTree

var groups = {}
var mats = {}
var lights = []
var cam = Camera3D.new()
var sun = DirectionalLight3D.new()
var env = Environment.new()

func _initialize():
    call_deferred("run")

func make(data, offset):
    for layer in data:
        var node = Node3D.new()
        root.add_child(node)
        node.position.x = offset
        if not groups.has(layer):
            groups[layer] = []
        groups[layer].append(node)
        var buckets = {}
        for row in data[layer]:
            var k = row[0]
            if k == "line":
                add_line(node,row)
                continue
            if k == "plate":
                add_plate(buckets,row)
                continue
            var xyz = Vector3(row[1],row[2],row[3])
            var w = row[4]
            var h = row[5]
            var c = row[7]
            if k == "lamp":
                var l = OmniLight3D.new()
                node.add_child(l)
                l.position = xyz
                l.light_color = Color(c)
                l.omni_range = w
                l.omni_attenuation = 1.4
                lights.append(l)
                continue
            var mesh
            var basis = Basis()
            if k == "face":
                mesh = QuadMesh.new()
                mesh.size = Vector2(w,h)
                basis = Basis(Vector3.UP, deg_to_rad(row[9]))
            elif k == "tube":
                mesh = CylinderMesh.new()
                mesh.top_radius = w/2
                mesh.bottom_radius = w/2
                mesh.height = h
                mesh.radial_segments = 32
                basis = Basis(Vector3.BACK, deg_to_rad(row[9]))
            else:
                mesh = BoxMesh.new()
                mesh.size = Vector3(w,h,row[6])
                basis = Basis(Vector3.UP, deg_to_rad(row[9]))
            var key = c+str(row[8])
            if not mats.has(key):
                var m = StandardMaterial3D.new()
                if k == "face":
                    var im = Image.load_from_file(ProjectSettings.globalize_path("res://textures/"+c+".png"))
                    if c.begins_with("cut_"):
                        m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
                        m.alpha_scissor_threshold = .34
                    elif c.begins_with("neon"):
                        m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
                        m.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
                        if c.begins_with("neon2_"):
                            m.cull_mode = BaseMaterial3D.CULL_DISABLED
                    im.generate_mipmaps()
                    m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
                    m.albedo_texture = ImageTexture.create_from_image(im)
                elif c == "glass":
                    m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
                    m.albedo_color = Color(.34,.56,.68,.21)
                    m.roughness = .15
                else:
                    m.albedo_color = Color(c)
                if row[8]>0:
                    m.emission_enabled = true
                    m.emission_texture = m.albedo_texture
                    m.emission = Color.BLACK if k == "face" else m.albedo_color
                    m.emission_energy_multiplier = row[8]
                mats[key] = m
            if not buckets.has(key):
                var st = SurfaceTool.new()
                st.begin(Mesh.PRIMITIVE_TRIANGLES)
                buckets[key] = [st, mats[key]]
            buckets[key][0].append_from(mesh, 0, Transform3D(basis, xyz))
        if not buckets.is_empty():
            var combined = ArrayMesh.new()
            for bucket in buckets.values():
                var s_idx = combined.get_surface_count()
                bucket[0].commit(combined)
                combined.surface_set_material(s_idx, bucket[1])
            var obj = MeshInstance3D.new()
            obj.name = "Mesh"
            obj.mesh = combined
            node.add_child(obj)

func add_plate(buckets, row):
    var pts = row[1]
    var cx = float(row[2])
    var cy = float(row[3])
    var c = row[4]
    var hz = float(row[5]) * 0.5
    var key = c + "0"
    if not mats.has(key):
        var m = StandardMaterial3D.new()
        m.albedo_color = Color(c)
        mats[key] = m
    if not buckets.has(key):
        var st = SurfaceTool.new()
        st.begin(Mesh.PRIMITIVE_TRIANGLES)
        buckets[key] = [st, mats[key]]
    var st: SurfaceTool = buckets[key][0]
    var n = pts.size()
    # Ensure consistent winding using signed area
    var area = 0.0
    for i in n:
        var p0 = pts[i]
        var p1 = pts[(i + 1) % n]
        area += p0[0] * p1[1] - p1[0] * p0[1]
    var ccw = area >= 0.0
    for i in n:
        var a = pts[i]
        var b = pts[(i + 1) % n]
        if not ccw:
            var tmp = a
            a = b
            b = tmp
        var pa_f = Vector3(a[0], a[1], hz)
        var pb_f = Vector3(b[0], b[1], hz)
        var pc_f = Vector3(cx, cy, hz)
        var pa_b = Vector3(a[0], a[1], -hz)
        var pb_b = Vector3(b[0], b[1], -hz)
        var pc_b = Vector3(cx, cy, -hz)
        # Front face (+Z)
        st.set_normal(Vector3.BACK)
        st.add_vertex(pc_f); st.add_vertex(pb_f); st.add_vertex(pa_f)
        # Back face (-Z)
        st.set_normal(Vector3.FORWARD)
        st.add_vertex(pc_b); st.add_vertex(pa_b); st.add_vertex(pb_b)
        # Side rim
        var side_n = (pb_f - pa_f).cross(Vector3.FORWARD).normalized()
        st.set_normal(side_n)
        st.add_vertex(pa_f); st.add_vertex(pb_f); st.add_vertex(pb_b)
        st.add_vertex(pa_f); st.add_vertex(pb_b); st.add_vertex(pa_b)

func add_line(_node, _row):
    pass
