extends "../windows/windows.gd"
# The styles of people on the test street. For review only.
# Godot --path captures/neon_kit --disable-vsync --script $PWD/tools/city/people/people.gd -- street portland sheet | stills | walk | measure

const MOVE := {"now": 0.0, "cone": 1.0, "chess": 0.0, "peg": 1.0, "cutout": 2.0, "bean": 3.0, "toy": 4.0, "tile": 3.0}
const SHINE := {"now": .8, "cone": .42, "chess": .28, "peg": .38, "cutout": .7, "bean": .62, "toy": .45, "tile": .2}
const WHO := ["office", "aunt", "student", "builder", "hiker", "shopper"]
var bodies := {}
var skins := {}
var crowd: Node3D

func load_people():
    var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://").path_join("../people/people.json")))
    var here: String = get_script().resource_path.get_base_dir()
    var sh := Shader.new()
    sh.code = "shader_type spatial;\nuniform float now;\nuniform float gait;\nuniform float rough;\ninstance uniform float phase;\ninstance uniform float walking;\n" + FileAccess.get_file_as_string(here.path_join("walk.glsl")) + """
void vertex() {
	vec3 p = VERTEX, n = NORMAL;
	move_person(p, n, floor(COLOR.a * 255.0 + .5), UV.x, now + phase, walking, gait);
	VERTEX = p; NORMAL = n;
}
vec3 lin(vec3 c) { return mix(c / 12.92, pow((c + .055) / 1.055, vec3(2.4)), step(.04045, c)); }
void fragment() { ALBEDO = lin(COLOR.rgb); ROUGHNESS = rough; SPECULAR = .5; }
"""
    for s in d:
        var m := ShaderMaterial.new()
        m.shader = sh
        m.set_shader_parameter("gait", MOVE[s])
        m.set_shader_parameter("rough", SHINE[s])
        skins[s] = m
        for who in d[s]:
            var b := Marshalls.base64_to_raw(d[s][who].v)
            var ix := Marshalls.base64_to_raw(d[s][who].i)
            var v := PackedVector3Array()
            var n := PackedVector3Array()
            var c := PackedColorArray()
            var u := PackedVector2Array()
            for i in int(d[s][who].n):
                var o := i * 16
                v.append(Vector3(b.decode_s16(o), b.decode_s16(o + 2), b.decode_s16(o + 4)) / 8192.0)
                u.append(Vector2(b.decode_s16(o + 6) / 8192.0, 0))
                n.append(Vector3(b.decode_s8(o + 8), b.decode_s8(o + 9), b.decode_s8(o + 10)).normalized())
                c.append(Color8(b[o + 12], b[o + 13], b[o + 14], b[o + 15]))
            var t := PackedInt32Array()
            # Godot draws the other winding
            for i in range(0, ix.size(), 6): t.append_array([ix.decode_u16(i), ix.decode_u16(i + 4), ix.decode_u16(i + 2)])
            var a := []
            a.resize(Mesh.ARRAY_MAX)
            a[Mesh.ARRAY_VERTEX] = v
            a[Mesh.ARRAY_NORMAL] = n
            a[Mesh.ARRAY_COLOR] = c
            a[Mesh.ARRAY_TEX_UV] = u
            a[Mesh.ARRAY_INDEX] = t
            var mesh := ArrayMesh.new()
            mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a)
            bodies[s + who] = mesh

func person(style: String, who: String, pos: Vector3, yaw: float, go := 0.0, phase := 0.0) -> MeshInstance3D:
    var o := add(crowd, bodies[style + who], skins[style], pos, yaw)
    o.set_instance_shader_parameter("phase", phase)
    o.set_instance_shader_parameter("walking", go)
    return o

func clear():
    if crowd: crowd.free()
    crowd = Node3D.new()
    root.add_child(crowd)

func styles() -> Array: return MOVE.keys()

var walkers := []
func fill(style: String):
    # a bus queue along the kerb, and people walking both ways behind it. The same places for every style
    clear()
    walkers.clear()
    var rng := RandomNumberGenerator.new()
    rng.seed = 5
    for i in 9: person(style, WHO[(i * 5 + i / 6) % 6], Vector3(-5.45 + rng.randf_range(-.08, .08), .14, -13.2 - i * .78), rng.randf_range(-35, 25) + (90 if i % 4 == 1 else 0), 0, 0)
    for i in 26:
        var way_z := 1 if i % 2 == 0 else -1
        var o := person(style, WHO[(i * 7 + i / 6) % 6], Vector3(-6.4 - .55 * (i % 3), .14, -2.0 - i * 1.6 + rng.randf_range(-.4, .4)), 0 if way_z > 0 else 180, 1, rng.randf())
        walkers.append([o, o.position, way_z * rng.randf_range(1.0, 1.45)])

func at_time(t: float):
    for s in skins: skins[s].set_shader_parameter("now", t * (1.7 if MOVE[s] > 0 else 2.2))
    for w in walkers: w[0].position.z = w[1].z + w[2] * t

func shop_light():
    # light falling out of the shops onto the pavement. A few real lamps, only so that we can judge the people
    for i in 9:
        var l := OmniLight3D.new()
        l.light_color = Color("ffe0b4")
        l.omni_range = 5.5
        l.light_energy = 1.1
        l.position = Vector3(-lay.half + .5, 2.5, -3.0 - i * 4.2)
        l.add_to_group("shoplight")
        root.get_node("street").add_child(l)

func shots():
    var what: String = OS.get_cmdline_user_args()[2]
    var args := OS.get_cmdline_user_args()
    load_people()
    if what != "sheet": await mirror(true)
    glass("real")
    way("game")
    for o in get_nodes_in_group("cars"): o.visible = false
    if what == "sheet":
        # a plain stage in daylight, away from the street
        light(false)
        env.background_color = Color("c9cdd0")
        env.ssr_enabled = false
        root.get_node("street").visible = false
        root.size = Vector2i(1500, 640)
        cam.fov = 24
        for s in styles():
            clear()
            add(crowd, quad(40, 40), flat(Color("b9bdbf"), .9), Vector3.ZERO).rotation_degrees.x = -90
            for i in 6: person(s, WHO[i], Vector3((i - 2.5) * .92, 0, 0), 22)
            at_time(0)
            cam.position = Vector3(0, 1.7, 6.2)
            cam.look_at(Vector3(0, .82, 0))
            await shot("people_sheet_" + s)
        return
    shop_light()
    root.size = Vector2i(1280, 720)
    for night in [true, false]:
        light(night)
        for m in mats: m.set_shader_parameter("energy", .8 if night else .84)
        for o in get_nodes_in_group("shoplight"): o.visible = night
        for s in styles():
            if args.size() > 3 and not s in args[3].split(","): continue
            fill(s)
            at_time(1.3)
            if what == "stills":
                var n := "night" if night else "day"
                cam.fov = 46
                cam.position = Vector3(-1.7, 2.35, -9.0)
                cam.look_at(Vector3(-6.4, 1.15, -16.2))
                await shot("people_bus_%s_%s" % [n, s])
                if night:
                    cam.position = Vector3(-6.0, 1.65, -8.6)
                    cam.look_at(Vector3(-6.2, 1.1, -18))
                    for w in walkers: w[0].visible = w[0].position.z < -11 or w[0].position.z > -8
                    await shot("people_pave_%s_%s" % [n, s])
                    for w in walkers: w[0].visible = true
                    cam.fov = 40
                    cam.position = Vector3(4.0, 5.0, 4.0)
                    cam.look_at(Vector3(-5.6, 1.0, -17))
                    await shot("people_far_%s_%s" % [n, s])
            if what == "walk" and night and s != "now":
                RenderingServer.environment_set_ssr_half_size(false)
                root.size = Vector2i(960, 540)
                cam.fov = 48
                for i in 96:
                    at_time(i / 24.0)
                    var z := -4.5 - i * .125
                    cam.position = Vector3(-1.7, 2.35, z)
                    cam.look_at(Vector3(-6.4, 1.2, z - 6.2))
                    await shot("people_walk/%s_%03d" % [s, i])
