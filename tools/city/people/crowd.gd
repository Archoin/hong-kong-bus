extends "people.gd"
# All kinds of people, with skin picked from skin_tones.json and hair from hair_sets.json, on the test street. For review only.
# Godot --path captures/neon_kit --disable-vsync --script $PWD/tools/city/people/crowd.gd -- street portland sheet|school|hair|stills|walk|count [quick]
var kinds := {}
var tones := []
var skin: ShaderMaterial
var lift := 0.0
var hair := {}
var sets := {}

func load_people():
    var here: String = get_script().resource_path.get_base_dir()
    kinds = JSON.parse_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://").path_join("../people/kinds.json")))
    var table: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(here.path_join("skin_tones.json")))
    tones = table.tables.route
    lift = table.lift
    sets = JSON.parse_string(FileAccess.get_file_as_string(here.path_join("hair_sets.json")))
    var h: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://").path_join("../people/hair.json")))
    for s in h:
        hair[s] = [mesh_of(h[s].full), mesh_of(h[s].hat)]
        # the shader lifts the hair onto the head, so tell the engine where it really is, or it hides the hair at the edge of the view
        for m in hair[s]: m.custom_aabb = AABB(Vector3(-1, 0, -1), Vector3(2, 2.4, 2))
    for who in kinds.kinds: bodies[who] = mesh_of(kinds.kinds[who])
    var sh := Shader.new()
    sh.code = "shader_type spatial;\nuniform float now;\nuniform vec4 u_look;\nuniform vec2 u_look2;\ninstance uniform vec3 u_body;\ninstance uniform vec3 u_skin;\ninstance uniform vec3 u_hair;\ninstance uniform float phase;\ninstance uniform float walking;\n" + FileAccess.get_file_as_string(here.path_join("walk.glsl")) + FileAccess.get_file_as_string(here.path_join("cone.glsl")) + """
vec3 lin(vec3 c) { return mix(c / 12.92, pow((c + .055) / 1.055, vec3(2.4)), step(.04045, c)); }
varying flat vec3 paint;
void vertex() {
	float k = floor(COLOR.a * 255.0 + .5), mark = floor(k / 8.0), part = k - mark * 8.0;
	vec3 p = VERTEX, n = NORMAL;
	if (mark > 3.5) p *= u_body.z;
	if (mark < 2.5 || mark > 3.5) {
		reshape(p, n, part, UV.x, u_body, u_look, u_look2);
		move_person(p, n, part, UV.x, now + phase, walking, 0.0);
	}
	VERTEX = p; NORMAL = n;
	paint = mark > .5 && mark < 1.5 ? u_skin : mark > 1.5 && mark < 2.5 ? mix(u_skin, vec3(.87, .36, .30), .34) : mark > 3.5 && mark < 4.5 ? u_hair * COLOR.rgb : COLOR.rgb;
}
void fragment() { ALBEDO = lin(paint); ROUGHNESS = .42; SPECULAR = .5; }
"""
    skin = ShaderMaterial.new()
    skin.shader = sh
    var l: Array = kinds.look
    skin.set_shader_parameter("u_look", Vector4(l[0], l[1], l[2], l[3]))
    skin.set_shader_parameter("u_look2", Vector2(l[4], l[5]))

func pick(rng: RandomNumberGenerator) -> Color:
    # one row by its share, then one of its three colours
    var r := rng.randf()
    var row: Dictionary = tones[-1]
    for t in tones:
        r -= t.share
        if r <= 0:
            row = t
            break
    return Color(row.hex[rng.randi() % 3])

func weighted(rng: RandomNumberGenerator, d: Dictionary) -> String:
    var r := rng.randf() * 100
    for k in d:
        r -= d[k]
        if r <= 0: return k
    return d.keys()[-1]

func style(rng: RandomNumberGenerator, who: String) -> Array:
    # which set, which hairstyle of the set, which colour
    var s: Array = kinds.hair[who]
    var g: String = s[0] if s.size() == 1 or rng.randf() * 100 < sets.men else s[1]
    return [weighted(rng, sets.sets[g]), Color(sets.colours[weighted(rng, sets.dyes[sets.age[g]])]), g]

var last := []
func kind(rng: RandomNumberGenerator) -> String:
    # by share, but never the same kind as one of the four people before
    while true:
        var r := rng.randf() * 100
        for k in kinds.shares:
            r -= kinds.shares[k]
            if r <= 0:
                if k in last: break
                last = (last + [k]).slice(-4)
                return k
    return ""

func brighter(c: Color) -> Color:
    # the same step for everybody, in the way eyes see lightness
    var g := func(v): return v / 12.92 if v <= .04045 else pow((v + .055) / 1.055, 2.4)
    var r: float = g.call(c.r)
    var y: float = .2126 * r + .7152 * g.call(c.g) + .0722 * g.call(c.b)
    var l := 116 * pow(y, 1.0 / 3) - 16
    var k := pow((l + lift + 16) / 116, 3) / y
    return Color(r * k, g.call(c.g) * k, g.call(c.b) * k).linear_to_srgb()

func one(who: String, tone: Color, cut: Array, pos: Vector3, yaw: float, go := 0.0, phase := 0.0) -> MeshInstance3D:
    var o := add(crowd, bodies[who], skin, pos, yaw)
    var b: Array = kinds.body[who]
    var c := brighter(tone) if lift > 0 else tone
    var top := add(o, hair[cut[0]][1 if who in kinds.hats else 0], skin, Vector3.ZERO, 0)
    top.set_instance_shader_parameter("u_hair", Vector3(cut[1].r, cut[1].g, cut[1].b))
    for q in [o, top]:
        q.set_instance_shader_parameter("u_body", Vector3(b[0], b[1], b[2]))
        q.set_instance_shader_parameter("u_skin", Vector3(c.r, c.g, c.b))
        q.set_instance_shader_parameter("phase", phase)
        q.set_instance_shader_parameter("walking", go)
    return o

func fill(_style: String):
    clear()
    walkers.clear()
    var rng := RandomNumberGenerator.new()
    rng.seed = 8
    last = []
    for i in 9:
        var w := kind(rng)
        one(w, pick(rng), style(rng, w), Vector3(-5.45 + rng.randf_range(-.08, .08), .14, -13.2 - i * .86), rng.randf_range(-35, 25) + (90 if i % 4 == 1 else 0))
    for i in 30:
        var way_z := 1 if i % 2 == 0 else -1
        var w := kind(rng)
        var o := one(w, pick(rng), style(rng, w), Vector3(-6.45 - .62 * (i % 3), .14, -2.0 - i * 1.45 + rng.randf_range(-.3, .3)), 0 if way_z > 0 else 180, 1, rng.randf())
        walkers.append([o, o.position, way_z * rng.randf_range(1.0, 1.45)])

func at_time(t: float):
    skin.set_shader_parameter("now", t * 2.2)
    for w in walkers: w[0].position.z = w[1].z + w[2] * t

func stage(w: int, h: int, tall: float, far: float):
    clear()
    root.size = Vector2i(w, h)
    add(crowd, quad(60, 60), flat(Color("b9bdbf"), .9), Vector3.ZERO).rotation_degrees.x = -90
    cam.fov = 24
    cam.position = Vector3(0, 1.75, far)
    cam.look_at(Vector3(0, tall, 0))

func shots():
    var what: String = OS.get_cmdline_user_args()[2]
    load_people()
    if what == "count":
        # the picker in the engine must give the shares of the table
        var g := RandomNumberGenerator.new()
        var n := {}
        for i in 200000:
            var h := "#" + pick(g).to_html(false)
            n[h] = n.get(h, 0) + 1
        var f := FileAccess.open(ProjectSettings.globalize_path("res://").path_join("../people/picks.json"), FileAccess.WRITE)
        var q := {}
        for w in kinds.hair:
            q[w] = {}
            for i in 40000:
                var s := style(g, w)
                for k in [s[2] + "/" + s[0], s[2] + "/#" + s[1].to_html(false)]: q[w][k] = q[w].get(k, 0) + 1
        f.store_string(JSON.stringify({"skin": n, "hair": q}))
        f.close()
        return
    if what != "sheet": await mirror(true)
    glass("real")
    way("game")
    for o in get_nodes_in_group("cars"): o.visible = false
    if what == "sheet":
        light(false)
        env.background_color = Color("c9cdd0")
        env.ssr_enabled = false
        root.get_node("street").visible = false
        var rng := RandomNumberGenerator.new()
        rng.seed = 3
        for part in ceili(kinds.new.size() / 6.0):
            stage(1600, 560, .8, 6.4)
            var row: Array = kinds.new.slice(part * 6, part * 6 + 6)
            for i in row.size(): one(row[i], pick(rng), style(rng, row[i]), Vector3((i - (row.size() - 1) / 2.0) * 1.12, 0, 0), 28)
            at_time(0)
            await shot("kinds_sheet_%d" % part)
        return
    if what == "school":
        light(false)
        env.background_color = Color("c9cdd0")
        env.ssr_enabled = false
        root.get_node("street").visible = false
        var g := RandomNumberGenerator.new()
        g.seed = 4
        for turn in [12, 200]:
            stage(1600, 620, .82, 5.6)
            var row := ["schoolboy", "schoolgirl", "schoolgirl_blue", "blazerboy", "blazergirl"]
            for i in 5: one(row[i], pick(g), style(g, row[i]), Vector3((i - 2) * 1.02, 0, 0), turn)
            at_time(0)
            await shot("school_%d" % turn)
        return
    if what == "hair":
        # every hairstyle, from the front, the side and the back
        light(false)
        env.background_color = Color("c9cdd0")
        env.ssr_enabled = false
        root.get_node("street").visible = false
        var all := hair.keys()
        for hat in [false, true]:
            for turn in [20, 90, 200]:
                for part in 2:
                    var row: Array = all.slice(part * 9, part * 9 + 9)
                    stage(1800, 330, 1.22, 5.0)
                    cam.fov = 13
                    cam.position.y = 1.75
                    cam.look_at(Vector3(0, 1.32, 0))
                    for i in row.size(): one("grandpa" if hat else "office", Color(tones[10].hex[1]), [row[i], Color(sets.colours.soft_black)], Vector3((i - (row.size() - 1) / 2.0) * .66, 0, 0), turn)
                    at_time(0)
                    await shot("hair_%s_%d_%d" % ["hat" if hat else "full", turn, part])
        return
    shop_light()
    for night in [true, false]:
        light(night)
        for m in mats: m.set_shader_parameter("energy", .8 if night else .84)
        for o in get_nodes_in_group("shoplight"): o.visible = night
        if true:
            root.size = Vector2i(1280, 720)
            fill("")
            at_time(1.3)
            var n := "night" if night else "day"
            if what == "stills":
                cam.fov = 46
                cam.position = Vector3(-1.7, 2.35, -9.0)
                cam.look_at(Vector3(-6.4, 1.15, -16.2))
                await shot("kinds_bus_" + n)
                cam.position = Vector3(-6.0, 1.65, -8.6)
                cam.look_at(Vector3(-6.2, 1.1, -18))
                for w in walkers: w[0].visible = w[0].position.z < -11 or w[0].position.z > -8
                await shot("kinds_pave_" + n)
            elif night:
                RenderingServer.environment_set_ssr_half_size(false)
                root.size = Vector2i(960, 540)
                cam.fov = 48
                for i in 96:
                    at_time(i / 24.0)
                    var z := -4.5 - i * .125
                    cam.position = Vector3(-1.7, 2.35, z)
                    cam.look_at(Vector3(-6.4, 1.2, z - 6.2))
                    await shot("people_walk/kinds_%03d" % i)
