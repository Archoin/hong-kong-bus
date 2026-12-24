extends SceneTree
# Turns the signs drawn by signs.py into meshes, and renders them.
# -- signs N01 L02 ... | -- street | -- before
# street hangs the signs of layout.json. before shows the first, evenly spaced try.
const DEPTH := .2
var cam := Camera3D.new()
var sun := DirectionalLight3D.new()
var env := Environment.new()
var glow_mats := []     # [material, sign id, side, step pictures]
var plain := {}
var signs := {}
var faces := {}         # one material per picture, shared by repeated signs
var state := "on"       # on, or dark for a sign that is switched off

func _initialize(): call_deferred("run")

func tex(name: String) -> ImageTexture:
    var im := Image.load_from_file(ProjectSettings.globalize_path("res://textures/" + name + ".png"))
    im.generate_mipmaps()
    return ImageTexture.create_from_image(im)

func flat(c: Color, rough := .75, emit := 0.0) -> StandardMaterial3D:
    var key := str(c) + str(rough) + str(emit)
    if not plain.has(key):
        var m := StandardMaterial3D.new()
        m.albedo_color = c
        m.roughness = rough
        m.cull_mode = BaseMaterial3D.CULL_DISABLED
        if emit > 0:
            m.emission_enabled = true
            m.emission = c
            m.emission_energy_multiplier = emit
        plain[key] = m
    return plain[key]

func face_mat(name: String, steps: int) -> StandardMaterial3D:
    if faces.has(name + state): return faces[name + state]
    var m := StandardMaterial3D.new()
    m.albedo_texture = tex(name + "_paint")
    m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
    m.alpha_scissor_threshold = .35
    m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
    m.roughness = .55
    m.emission_enabled = true
    m.emission = Color.BLACK
    var pics := []
    faces[name + state] = m
    if state == "dark": return m
    for i in steps: pics.append(tex(name + "_glow" + str(i)))
    m.emission_texture = pics[0]
    glow_mats.append([m, pics])
    return m

func add(parent: Node3D, mesh: Mesh, mat: Material, pos := Vector3.ZERO, yaw := 0.0) -> MeshInstance3D:
    var o := MeshInstance3D.new()
    o.mesh = mesh
    o.material_override = mat
    o.position = pos
    o.rotation_degrees.y = yaw
    parent.add_child(o)
    return o

func quad(w: float, h: float) -> QuadMesh:
    var q := QuadMesh.new()
    q.size = Vector2(w, h)
    return q

func bar(parent: Node3D, a: Vector3, b: Vector3, t := .055, c := Color("3b4247")):
    var m := BoxMesh.new()
    m.size = Vector3(t, t, a.distance_to(b))
    var o := add(parent, m, flat(c, .6))
    var d := (b - a).normalized()
    o.basis = Basis.looking_at(d, Vector3.UP if absf(d.y) < .95 else Vector3.RIGHT)
    o.position = (a + b) / 2

func sides(parent: Node3D, loops: Array, d: float, c: Color):
    if loops.is_empty(): return
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    for l in loops:
        for i in l.size() - 1:
            var a := Vector3(l[i][0], l[i][1], 0)
            var b := Vector3(l[i + 1][0], l[i + 1][1], 0)
            if a.distance_to(b) < .0001: continue
            st.set_normal((b - a).cross(Vector3.BACK).normalized())
            var z := Vector3(0, 0, d / 2)
            for v in [a + z, b + z, b - z, a + z, b - z, a - z]: st.add_vertex(v)
    add(parent, st.commit(), flat(c))

func canopy(parent: Node3D, s: Dictionary, r: float):
    # a quarter barrel: the picture is bent from the wall outward and down
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    var n := 20
    for i in n:
        var q := []
        for j in 2:
            var t: float = float(i + j) / n
            var a := t * PI / 2
            q.append([Vector3(0, r * cos(a), r * sin(a)), t, Vector3(0, cos(a), sin(a))])
        for k in [[0, 0], [1, 0], [1, 1], [0, 0], [1, 1], [0, 1]]:
            var p = q[k[1]]
            st.set_normal(p[2])
            st.set_uv(Vector2(k[0], p[1]))
            st.add_vertex(p[0] + Vector3((k[0] - .5) * s.fw, 0, 0))
    add(parent, st.commit(), face_mat(s.id + "_f", int(s.steps)))
    var arch := Node3D.new()
    parent.add_child(arch)
    arch.position = Vector3(0, .62, r + .06)
    add(arch, quad(s.arch[0], s.arch[1]), face_mat(s.id + "_arch", 1), Vector3(0, 0, .07))
    sides(arch, s.arch[2], .12, Color("40464a"))

func make(id: String, arms := true, gap := .75) -> Node3D:
    var s: Dictionary = signs[id]
    var top := Node3D.new()
    top.name = id
    root.add_child(top)
    if s.mount == "canopy":
        canopy(top, s, 1.25)
        return top
    var open: bool = s.mount == "open"
    var d: float = .13 if open else DEPTH
    if s.mount == "wall": d = .14
    if id[0] == "L": d = .26
    add(top, quad(s.fw, s.fh), face_mat(id + "_f", int(s.steps)), Vector3(0, 0, d / 2 + .004))
    if s.two: add(top, quad(s.fw, s.fh), face_mat(id + "_b", int(s.steps)), Vector3(0, 0, -d / 2 - .004), 180)
    sides(top, s.sides, d, Color(s.get("side", "4b5257")))
    sides(top, s.letters, d, Color("7c2a20"))
    var w: float = s.w / 2
    var h: float = s.h / 2
    if arms and s.mount in ["blade", "low"]:
        # steel arms run back to the wall, with braces and hanging rods
        var ys := [-h * .62, h * .62] if s.h > s.w else [-h - .04, h + .04]
        for y in ys:
            for z in [-d / 2 - .05, d / 2 + .05]:
                var reach: float = -w * .15 if s.h > s.w else w
                if s.h > s.w: bar(top, Vector3(-w - gap, y, z * .4), Vector3(-w + .1, y, z * .4))
                else: bar(top, Vector3(-w - gap, y, z), Vector3(reach, y, z))
        bar(top, Vector3(-w - gap, h + .9, 0), Vector3(0 if s.w > s.h else -w + .1, h * (.62 if s.h > s.w else 1.0), 0), .025)
        bar(top, Vector3(-w - gap, ys[0], 0), Vector3(-w, ys[1], 0), .035)
    if open:
        var rails := [-h * .82, -h * .5, h * .2, h * .75] if s.w > s.h else [h * .8, h * .38, -.02, -h * .42]
        for y in rails:
            var x0: float = -w - gap
            if s.w > s.h and y > -h * .4: x0 = w * .3
            bar(top, Vector3(x0, y, 0), Vector3(w, y, 0), .045)
        if s.w > s.h:
            for x in [w * .36, w * .98]: bar(top, Vector3(x, -h * .85, 0), Vector3(x, h * .9, 0), .045)
            bar(top, Vector3(-w - gap, h * .9, 0), Vector3(w * .36, h * .2, 0), .035)
        else:
            for x in [-w * .82, w * .82]: bar(top, Vector3(x, -h * .8, 0), Vector3(x, h * .95, 0), .04)
    return top

func shot(name: String):
    for i in 2:
        await process_frame
    await RenderingServer.frame_post_draw
    root.get_texture().get_image().save_jpg("res://frames/" + name + ".jpg", .93)

func light(night: bool):
    sun.light_energy = .1 if night else 1.1
    sun.light_color = Color("9fbfff") if night else Color("fff0d8")
    env.background_color = Color("0b1020") if night else Color("b9c6cc")
    env.ambient_light_color = Color("7f93c4") if night else Color("dfe9f2")
    env.ambient_light_energy = .22 if night else .6
    for g in glow_mats: g[0].emission_energy_multiplier = 1.55 if night else 0.0

func step(i: int):
    for g in glow_mats: g[0].emission_texture = g[1][i % g[1].size()]

func wall(parent: Node3D, s: Dictionary):
    var c := Color("77736c")
    var m := BoxMesh.new()
    if s.mount in ["wall", "canopy"]:
        m.size = Vector3(s.w + 5, s.h + 6, .3)
        add(parent, m, flat(c), Vector3(0, 0, -.24 if s.mount == "wall" else -.2))
    else:
        m.size = Vector3(.3, s.h + 8, 6)
        add(parent, m, flat(c), Vector3(-s.w / 2 - .9, 0, 0))

func do_signs(ids: Array):
    for id in ids:
        glow_mats.clear()
        faces.clear()
        var s: Dictionary = signs[id]
        var top := make(id)
        var packed := PackedScene.new()
        for c in top.get_children(): own(c, top)
        assert(packed.pack(top) == OK)
        assert(ResourceSaver.save(packed, "res://pieces/" + id + ".scn", ResourceSaver.FLAG_COMPRESS) == OK)
        wall(top, s)
        var dist: float = maxf(s.h * 1.55, s.w * 1.12) + (.8 if s.mount == "canopy" else .3)
        cam.fov = 42
        for night in [true, false]:
            light(night)
            cam.position = Vector3(.0, 1.0 if s.mount == "canopy" else .02, 1) * Vector3(1, 1, dist)
            cam.look_at(Vector3(0, .6 if s.mount == "canopy" else 0.0, 0))
            await shot(id + ("n" if night else "d") + "0")
        light(true)
        lamp(top, s, Vector3(0, 0, 1.2), 2.6)
        # from the pavement, looking up along the street
        cam.position = Vector3(.55, -.38, .86) * dist * 1.08
        cam.look_at(Vector3(-.1, 0, 0))
        await shot(id + "n1")
        if s.steps > 1:
            cam.position = Vector3(0, 1.0 if s.mount == "canopy" else .02, dist)
            cam.look_at(Vector3(0, .6 if s.mount == "canopy" else 0.0, 0))
            for i in int(s.steps):
                step(i)
                await shot(id + "s" + str(i))
        root.remove_child(top)
        top.free()

func own(n: Node, top: Node):
    n.owner = top
    for c in n.get_children(): own(c, top)

func block(x: float, z0: float, z1: float, h: float, c: Color, side: float, rng: RandomNumberGenerator):
    var m := BoxMesh.new()
    m.size = Vector3(8, h, z0 - z1 - .06)
    add(root.get_node("street"), m, flat(c), Vector3(x + side * 4, h / 2, (z0 + z1) / 2))
    var bays := int((z0 - z1) / 2.4)
    for f in range(1, int(h / 3.1)):
        for i in bays:
            var q := BoxMesh.new()
            q.size = Vector3(.08, 1.35, 1.6)
            var lit := rng.randf() < .3
            var col := Color("ffd9a0") if rng.randf() < .7 else Color("9fc4ff")
            add(root.get_node("street"), q, flat(col, .5, .4) if lit else flat(Color("1a222c"), .2), Vector3(x - side * .02, f * 3.1 + 1.6, z0 - (i + .5) * (z0 - z1) / bays))
    # open shops at street level
    for i in bays:
        var q := BoxMesh.new()
        q.size = Vector3(.1, 2.5, 2.0)
        add(root.get_node("street"), q, flat([Color("ffe6b8"), Color("e8f4ff"), Color("ffd08a")][rng.randi() % 3], .5, .2), Vector3(x - side * .03, 1.4, z0 - (i + .5) * (z0 - z1) / bays))

func lamp(parent: Node3D, s: Dictionary, pos: Vector3, power: float):
    # the colour the tubes throw on nearby walls. For review pictures only: too costly per sign in the game
    var l := OmniLight3D.new()
    var c := Color(s.light[0], s.light[1], s.light[2])
    c.s = minf(1.0, c.s * 1.35)
    l.light_color = c
    l.omni_range = 9
    l.omni_attenuation = 1.2
    l.light_energy = power
    l.position = pos
    parent.add_child(l)

func do_street(first := false):
    glow_mats.clear()
    var st := Node3D.new()
    st.name = "street"
    root.add_child(st)
    var rng := RandomNumberGenerator.new()
    rng.seed = 12
    var road := BoxMesh.new()
    road.size = Vector3(10.4, .1, 130)
    var wet := flat(Color("15171b"), .27)
    add(st, road, wet, Vector3(0, -.05, -50))
    for sx in [-1, 1]:
        var pave := BoxMesh.new()
        pave.size = Vector3(2.6, .16, 130)
        add(st, pave, flat(Color("56504e"), .8), Vector3(sx * 5.4, .06, -50))
        var z := 8.0
        while z > -100:
            var l := rng.randf_range(9, 14)
            block(sx * 6.6, z, z - l, rng.randf_range(20, 38), [Color("8d867b"), Color("6f7a7c"), Color("93806f"), Color("7b7f88")][rng.randi() % 4], sx, rng)
            z -= l
    for i in 30:
        var dash := BoxMesh.new()
        dash.size = Vector3(.12, .02, 2)
        add(st, dash, flat(Color("c9c6bb")), Vector3(0, .01, 6 - i * 4.5))
    env.ssr_enabled = true
    env.ssr_max_steps = 96
    if not first:
        await crowded(st, rng)
        return
    # The first try: alternate sides and heights so signs overlap down the street. The lowest edge stays 5.8 m or more above the road.
    var order := ["N02","N07","N15","N09","N14","N23","N04","N24","N08","N22","N05","N13","N19","N12","N06","N10","N01","N11","N21","N03"]
    var levels := [[7.4, 11.6, 9.3, 14.2], [8.6, 12.8, 7.6, 10.6]]
    var seen := [0, 0]
    for k in 44:
        var s: Dictionary = signs[order[k % order.size()]]
        var side: int = -1 if k % 2 == 0 else 1
        var row: int = (side + 1) / 2
        var lane: int = seen[row] % 4
        seen[row] += 1
        var z: float = -3.0 - k * 2.05
        var y: float = maxf(levels[row][lane], 5.8 + s.h / 2)
        var top := make(s.id)
        root.remove_child(top)
        st.add_child(top)
        top.position = Vector3(side * (6.6 - s.w / 2 - .75), y, z)
        # signs hang from the wall at their left end, so on the right side of the street they turn round
        if side > 0: top.rotation_degrees.y = 180
        lamp(st, s, top.position + Vector3(0, -.4, 1.0), 1.5)
    light(true)
    photo_view(0)
    await shot("before_photo")
    cam.fov = 46
    cam.position = Vector3(-.9, 4.1, 8)
    cam.look_at(Vector3(.2, 7.0, -14))
    await shot("before_upper")

func photo_view(dz: float):
    # where the 2008 photographer stood. density.py uses the same numbers
    cam.fov = 42
    cam.position = Vector3(-.9, 1.7, 8 + dz)
    cam.look_at(Vector3(.2, 5.9, -13 + dz))

func frame_posts(parent: Node3D, group: Array):
    # one steel frame on the wall carries a whole clump: two posts, cross bars and braces
    var side: float = group[0].side
    var z: float = group[0].z
    var lo := 99.0
    var hi := 0.0
    var reach := 0.0
    for g in group:
        lo = minf(lo, g.y - g.h / 2)
        hi = maxf(hi, g.y + g.h / 2)
        reach = maxf(reach, g.gap)
    var x0 := side * 6.55
    var x1 := side * (6.6 - minf(reach, 1.5))
    var c := Color("2e3336")
    bar(parent, Vector3(x0, lo - .3, z), Vector3(x0, hi + .9, z), .09, c)
    bar(parent, Vector3(x1, lo - .1, z - .4), Vector3(x1, hi + .3, z - .4), .06, c)
    var y := lo
    var flip := false
    while y < hi:
        bar(parent, Vector3(x0, y, z - .4), Vector3(x1, y, z - .4), .05, c)
        bar(parent, Vector3(x0 if flip else x1, y, z - .4), Vector3(x1 if flip else x0, minf(y + 1.3, hi + .01), z - .4), .035, c)
        flip = not flip
        y += 1.3
    bar(parent, Vector3(x0, hi + 1.6, z), Vector3(side * 1.6, hi - .1, z), .02, c)

func traffic(st: Node3D):
    # our own minibus, only to judge the signs with a road that is in use
    var doc := GLTFDocument.new()
    var gs := GLTFState.new()
    if doc.append_from_file(ProjectSettings.globalize_path("res://").path_join("../../assets/models/minibus.glb"), gs) != OK: return
    for p in [[-1.9, -9.0], [-2.1, -17.5], [1.8, -14.0], [-1.8, -31.0], [2.0, -27.0], [1.9, -43.0], [-2.0, -47.0], [2.0, -61.0]]:
        var car: Node3D = doc.generate_scene(gs)
        st.add_child(car)
        if p[0] < 0: car.add_to_group("ahead")
        car.position = Vector3(p[0], 0, p[1])
        car.rotation_degrees.y = 0 if p[0] < 0 else 180
        for x in [-.75, .75]:
            var l := MeshInstance3D.new()
            var q := SphereMesh.new()
            q.radius = .09
            q.height = .18
            l.mesh = q
            l.material_override = flat(Color("ff2a18") if p[0] < 0 else Color("fff0cc"), .4, 3.0)
            l.position = Vector3(p[0] + x, .85, p[1] + 3.45)
            st.add_child(l)
            if p[0] < 0: l.add_to_group("ahead")

func block_end(st: Node3D):
    var m := BoxMesh.new()
    m.size = Vector3(40, 34, 6)
    add(st, m, flat(Color("5d6068")), Vector3(0, 17, -108))
    for i in 150:
        var q := BoxMesh.new()
        q.size = Vector3(1.3, 1.2, .1)
        add(st, q, flat(Color("ffd9a0"), .5, .5) if (i * 7) % 5 < 2 else flat(Color("1a222c"), .2), Vector3(-14 + (i % 15) * 2, 5 + int(i / 15) * 3, -104.9))

func crowded(st: Node3D, rng: RandomNumberGenerator):
    var lay: Array = JSON.parse_string(FileAccess.get_file_as_string("res://layout.json")).signs
    var groups := {}
    for q in lay:
        var s: Dictionary = signs[q.id]
        if q.state == "empty":
            for y in [-q.h / 2, 0.0, q.h / 2]: bar(st, Vector3(q.x - q.w / 2, q.y + y, q.z), Vector3(q.x + q.w / 2, q.y + y, q.z), .05)
            for x in [-q.w / 2, 0.0, q.w / 2]: bar(st, Vector3(q.x + x, q.y - q.h / 2, q.z), Vector3(q.x + x, q.y + q.h / 2, q.z), .05)
        else:
            state = q.state
            var top := make(q.id, not q.mount in ["wall", "stand"], q.gap)
            state = "on"
            root.remove_child(top)
            st.add_child(top)
            top.position = Vector3(q.x, q.y, q.z)
            if q.mount == "wall": top.rotation_degrees.y = -90 * q.side
            elif q.side > 0: top.rotation_degrees.y = 180
            if q.mount == "stand":
                for x in [-q.w * .4, q.w * .4]: bar(top, Vector3(x, -q.h / 2 - .3, 0), Vector3(x, -q.h / 2, 0), .05)
            if q.state == "on":
                var pos := top.position + (Vector3(-q.side * 1.0, 0, 0) if q.mount == "wall" else Vector3(0, -.4, 1.0))
                lamp(st, s, pos, (.6 if q.mount in ["wall", "stand"] else 1.0) * clampf(q.w * q.h / 6.0, .35, 1.4))
        if not q.mount in ["wall", "stand"]:
            var key := str(q.side) + "/" + str(int(q.z / 1.2))
            if not groups.has(key): groups[key] = []
            groups[key].append(q)
    for g in groups.values(): frame_posts(st, g)
    traffic(st)
    block_end(st)
    for i in 26:
        # stay wires and cables that cross the street
        var z := 3.0 - i * 3.7 + rng.randf_range(-1.2, 1.2)
        var a := Vector3(-6.6, rng.randf_range(8, 17), z)
        var b := Vector3(6.6, rng.randf_range(8, 17), z + rng.randf_range(-2.5, 2.5))
        var m := (a + b) / 2 - Vector3(0, rng.randf_range(.1, .5), 0)
        bar(st, a, m, .018, Color("1c1f22"))
        bar(st, m, b, .018, Color("1c1f22"))
    light(true)
    photo_view(0)
    await shot("street_photo")
    cam.fov = 60
    cam.position = Vector3(-4.6, 1.7, -8)
    cam.look_at(Vector3(.6, 7.4, -24))
    await shot("street_low")
    light(false)
    photo_view(0)
    await shot("street_day")
    light(true)
    # from the upper deck the bus in front would fill the picture, so our lane is clear
    for n in get_nodes_in_group("ahead"): n.visible = false
    cam.fov = 46
    cam.position = Vector3(-.9, 4.1, 8)
    cam.look_at(Vector3(.2, 7.0, -14))
    await shot("street_upper")
    # the ride: 72 m at 32 km/h, 24 pictures a second
    cam.fov = 55
    root.size = Vector2i(960, 720)
    for i in 192:
        var z := 6.0 - i * .375
        cam.position = Vector3(-1.4, 3.7 + .02 * sin(i * .4), z)
        cam.look_at(Vector3(-.3, 6.0, z - 22))
        step(int(i / 4.0))
        await shot("ride/%03d" % i)

func run():
    for f in ["signs", "lights", "more"]:
        for s in JSON.parse_string(FileAccess.get_file_as_string("res://" + f + ".json")): signs[s.id] = s
    root.msaa_3d = Viewport.MSAA_4X
    root.add_child(cam)
    root.add_child(sun)
    sun.rotation_degrees = Vector3(-40, 28, 0)
    sun.shadow_enabled = true
    cam.environment = env
    env.background_mode = Environment.BG_COLOR
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
    env.tonemap_white = 1.6
    env.glow_enabled = true
    env.glow_intensity = .8
    env.glow_bloom = .04
    env.glow_hdr_threshold = .8
    var args := OS.get_cmdline_user_args()
    if args.is_empty() or args[0] == "signs":
        await do_signs(signs.keys() if args.size() < 2 else Array(args.slice(1)))
    if args.is_empty() or args[0] == "street": await do_street()
    if not args.is_empty() and args[0] == "before": await do_street(true)
    quit()
