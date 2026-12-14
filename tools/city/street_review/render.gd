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
        for row in data[layer]:
            var k = row[0]
            if k == "line":
                add_line(node,row)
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
            var obj = MeshInstance3D.new()
            node.add_child(obj)
            obj.position = xyz
            obj.rotation_degrees.y = row[9]
            var mesh
            if k == "face":
                mesh = QuadMesh.new()
                mesh.size = Vector2(w,h)
            elif k == "tube":
                mesh = CylinderMesh.new()
                mesh.top_radius = w/2
                mesh.bottom_radius = w/2
                mesh.height = h
                mesh.radial_segments = 32
                obj.rotation_degrees.z = row[9]
                obj.rotation_degrees.y = 0
            else:
                mesh = BoxMesh.new()
                mesh.size = Vector3(w,h,row[6])
            obj.mesh = mesh
            var key = c+str(row[8])
            if not mats.has(key):
                var m = StandardMaterial3D.new()
                if k == "face":
                    var im = Image.load_from_file(ProjectSettings.globalize_path("res://textures/"+c+".png"))
                    if c.begins_with("cut_"):
                        m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
                        m.alpha_scissor_threshold = .34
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
            obj.material_override = mats[key]

func add_line(_node, _row):
    pass
