extends "people.gd"
# The variations of the ball and cone on the test street. For review only.
# Godot --path captures/neon_kit --disable-vsync --script $PWD/tools/city/people/cones.gd -- street portland sheet|stills|walk [v11] [quick]
var info := {}

func load_people():
    super.load_people()
    info = JSON.parse_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://").path_join("../people/cones.json")))
    var sh := Shader.new()
    var c: String = skins["cone"].shader.code
    var here: String = get_script().resource_path.get_base_dir()
    c = c.replace("uniform float gait;", "uniform float gait;\nuniform vec4 u_look;\nuniform vec2 u_look2;\ninstance uniform vec3 u_body;\n" + FileAccess.get_file_as_string(here.path_join("cone.glsl")))
    c = c.replace("\tmove_person(p, n,", "\treshape(p, n, floor(COLOR.a * 255.0 + .5), UV.x, u_body, u_look, u_look2);\n\tmove_person(p, n,")
    sh.code = c
    skins = {}
    for v in info.looks:
        var m := ShaderMaterial.new()
        var l: Array = info.looks[v]
        m.shader = sh
        m.set_shader_parameter("gait", 0.0 if info.hops.has(v) else 1.0)
        m.set_shader_parameter("rough", .42)
        m.set_shader_parameter("u_look", Vector4(l[0], l[1], l[2], l[3]))
        m.set_shader_parameter("u_look2", Vector2(l[4], l[5]))
        skins[v] = m
        for who in WHO: bodies[v + who] = bodies["cone" + who]

func person(style: String, who: String, pos: Vector3, yaw: float, go := 0.0, phase := 0.0) -> MeshInstance3D:
    var o := super.person(style, who, pos, yaw, go, phase)
    var b: Array = info.body[who]
    o.set_instance_shader_parameter("u_body", Vector3(b[0], b[1], b[2]))
    return o

func at_time(t: float):
    for s in skins: skins[s].set_shader_parameter("now", t * (2.2 if info.hops.has(s) else 1.7))
    for w in walkers: w[0].position.z = w[1].z + w[2] * t

func styles() -> Array: return info.looks.keys()
