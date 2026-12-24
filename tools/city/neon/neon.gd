extends SceneTree
# Turns the signs drawn by signs.py into meshes, and renders them.
# -- signs N01 L02 ... | -- before | -- street portland | -- street nathan | -- measure portland
# street hangs the signs of layout_<name>.json. measure times four ways to light them.
# before shows the first, evenly spaced try.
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
    glow_mats.append([m, pics, signs[name.left(name.rfind("_"))].has("side")])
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

func side_mat(s: Dictionary) -> Material:
    # plastic sides, lit from inside like the face
    if not s.has("side_light") or state == "dark": return flat(Color("f4f2ea") if s.has("side_light") else Color(s.get("side", "4b5257")))
    var key: String = s.id + "_side"
    if faces.has(key): return faces[key]
    var m := StandardMaterial3D.new()
    m.albedo_color = Color("f4f2ea")
    m.roughness = .55
    m.cull_mode = BaseMaterial3D.CULL_DISABLED
    m.emission_enabled = true
    m.emission = Color.BLACK
    var im := Image.create(1, 1, false, Image.FORMAT_RGB8)
    im.set_pixel(0, 0, Color(s.side_light[0], s.side_light[1], s.side_light[2]))
    m.emission_texture = ImageTexture.create_from_image(im)
    faces[key] = m
    glow_mats.append([m, [m.emission_texture], true])
    return m

func sides(parent: Node3D, loops: Array, d: float, mat: Material):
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
    add(parent, st.commit(), mat)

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
    sides(arch, s.arch[2], .12, flat(Color("40464a")))

func make(id: String, arms := true, gap := .75, deep := 0.0) -> Node3D:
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
    if s.has("side"): d = deep if deep > 0 else float(s.depth)     # lightbox.py works out the depth from the size
    add(top, quad(s.fw, s.fh), face_mat(id + "_f", int(s.steps)), Vector3(0, 0, d / 2 + .004))
    if s.two: add(top, quad(s.fw, s.fh), face_mat(id + "_b", int(s.steps)), Vector3(0, 0, -d / 2 - .004), 180)
    sides(top, s.sides, d, side_mat(s))
    sides(top, s.letters, d, flat(Color("7c2a20")))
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
    # drawn without showing it: macOS slows down windows that are hidden behind others
    RenderingServer.render_loop_enabled = false
    await process_frame
    for i in 3: RenderingServer.force_draw(false)
    root.get_texture().get_image().save_jpg("res://frames/" + name + ".jpg", .93)

func light(night: bool):
    sun.light_energy = .1 if night else 1.1
    sun.light_color = Color("9fbfff") if night else Color("fff0d8")
    env.background_color = Color("0b1020") if night else Color("b9c6cc")
    env.ambient_light_color = Color("7f93c4") if night else Color("dfe9f2")
    env.ambient_light_energy = .22 if night else .6
    for g in glow_mats: g[0].emission_energy_multiplier = (1.55 if lay.is_empty() or g[2] else 2.5) if night else 0.0   # tubes go well above white so that bloom finds them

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

func do_before():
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
    # density.py uses the same numbers for its views
    cam.fov = 42
    var n: bool = not lay.is_empty() and lay.street == "nathan"
    cam.position = Vector3(-2.6, 2.4, 14 + dz) if n else Vector3(-.9, 1.7, 8 + dz)
    cam.look_at(Vector3(-1.6, 8.2, -13 + dz) if n else Vector3(.2, 5.9, -13 + dz))

var lay := {}

func frame_posts(parent: Node3D, group: Array, z: float):
    # one steel frame on the wall carries everything between two shops: posts, cross bars and braces
    var side: float = group[0].side
    var half: float = lay.half
    var lo := 99.0
    var hi := 0.0
    var reach := 0.0
    for g in group:
        lo = minf(lo, g.y - g.h / 2)
        hi = maxf(hi, g.y + g.h / 2)
        reach = maxf(reach, g.gap)
        # arms behind each sign, all the way to the wall
        for y in [g.y - g.h * .42, g.y + g.h * .42]: bar(parent, Vector3(side * half, y, g.z - .17), Vector3(g.x - side * g.w * .3, y, g.z - .17), .05, Color("2e3336"))
    var x0 := side * (half - .05)
    var x1 := side * (half - minf(reach, 1.8))
    var c := Color("2e3336")
    bar(parent, Vector3(x0, lo - .1, z), Vector3(x0, hi + .9, z), .09, c)
    bar(parent, Vector3(x1, lo - .1, z), Vector3(x1, hi + .3, z), .06, c)
    var y := lo
    var flip := false
    while y < hi:
        bar(parent, Vector3(x0, y, z), Vector3(x1, y, z), .05, c)
        bar(parent, Vector3(x0 if flip else x1, y, z), Vector3(x1 if flip else x0, minf(y + 1.3, hi + .01), z), .035, c)
        flip = not flip
        y += 1.3
    bar(parent, Vector3(x0, hi + 1.6, z), Vector3(side * (half - reach - 1.5), hi - .1, z), .02, c)

func box(st: Node3D, pos: Vector3, size: Vector3, mat: Material) -> MeshInstance3D:
    var m := BoxMesh.new()
    m.size = size
    return add(st, m, mat, pos)

func traffic(st: Node3D):
    # stand-in vehicles, only to judge the signs over a road in use. Traffic keeps left
    var doc := GLTFDocument.new()
    var gs := GLTFState.new()
    if doc.append_from_file(ProjectSettings.globalize_path("res://").path_join("../../assets/models/minibus.glb"), gs) != OK: return
    var wide: bool = lay.street == "nathan"
    var cars := [[-1.9, -9.0, 0], [-2.1, -17.5, 0], [2.0, -14.0, 0], [-1.9, -31.0, 0], [2.1, -27.0, 0], [2.0, -43.0, 0], [-2.1, -47.0, 0], [2.1, -61.0, 0]]
    if wide: cars = [[-8.7, -9.0, 1], [-5.3, -20.0, 0], [-8.7, -24.0, 1], [-8.7, -38.0, 1], [-5.3, -34.0, 0], [-2.2, -48.0, 0], [5.3, -16.0, 1], [8.7, -27.0, 1], [5.3, -36.0, 0], [8.7, -50.0, 1], [2.2, -26.0, 0], [-8.7, -66.0, 1], [5.3, -64.0, 1]]
    for p in cars:
        var away: bool = p[0] < 0
        var ahead: bool = away and (not wide or p[0] > -4)
        var car: Node3D
        if p[2] == 0: car = doc.generate_scene(gs)
        else:
            car = Node3D.new()
            var body := Color("c9b48a") if int(p[1]) % 2 == 0 else Color("b8bcc0")
            box(car, Vector3(0, 2.35, 0), Vector3(2.5, 4.0, 10.8), flat(body, .45))
            box(car, Vector3(0, .95, 0), Vector3(2.53, .5, 10.83), flat(Color("8f2430"), .45))
            for y in [1.75, 3.45]:
                box(car, Vector3(0, y, 0), Vector3(2.54, .85, 10.2), flat(Color("ffe6b4"), .3, .22))
                for i in 8: box(car, Vector3(0, y, -4.4 + i * 1.26), Vector3(2.57, .9, .12), flat(body, .45))
            for z in [-5.41, 5.41]:
                box(car, Vector3(0, 3.4, z), Vector3(2.2, 1.0, .05), flat(Color("ffe6b4"), .3, .3))
                box(car, Vector3(0, 1.7, z), Vector3(2.2, 1.2, .05), flat(Color("1b2530"), .2))
            box(car, Vector3(0, .25, 0), Vector3(2.3, .5, 9.6), flat(Color("15171a")))
        st.add_child(car)
        car.position = Vector3(p[0], 0, p[1])
        car.rotation_degrees.y = 0 if away else 180
        if ahead: car.add_to_group("ahead")
        car.add_to_group("cars")
        if p[0] == -8.7: car.add_to_group("kerb")
        if wide and p[0] == -5.3: car.add_to_group("ride")
        for x in [-.8, .8]:
            var l := box(st, Vector3(p[0] + x, .85, p[1] + (3.45 if p[2] == 0 else 5.45)), Vector3(.22, .14, .06), flat(Color("ff2a18") if away else Color("fff0cc"), .4, 3.0))
            if ahead: l.add_to_group("ahead")
            l.add_to_group("cars")
            if p[0] == -8.7: l.add_to_group("kerb")
            if wide and p[0] == -5.3: l.add_to_group("ride")

func houses(st: Node3D, rng: RandomNumberGenerator):
    var half: float = lay.half
    var end: float = -lay.length
    for side in [-1, 1]:
        var z := 14.0
        while z > end - 6:
            var l := rng.randf_range(9, 15)
            var h := rng.randf_range(20, 40) if half < 10 else rng.randf_range(30, 52)
            var c: Color = [Color("8d867b"), Color("6f7a7c"), Color("93806f"), Color("7b7f88")][rng.randi() % 4]
            box(st, Vector3(side * (half + 4), h / 2, z - l / 2), Vector3(8, h, l - .06), flat(c))
            var bays := int(l / 2.4)
            for f in range(1, int(h / 3.1)):
                for i in bays:
                    var lit := rng.randf() < .3
                    var m := flat(Color("ffd9a0") if rng.randf() < .7 else Color("9fc4ff"), .5, .4) if lit else flat(Color("1a222c"), .2)
                    box(st, Vector3(side * (half - .02), f * 3.1 + 2.3, z - (i + .5) * l / bays), Vector3(.08, 1.35, 1.6), m)
            z -= l
    for s in lay.shops:
        # an open shop: lit glass, a darker counter line and a ceiling light
        var w: float = s.z0 - s.z1
        var zc: float = (s.z0 + s.z1) / 2
        var x: float = s.side * (half - .03)
        var col: Color = [Color("ffe2ae"), Color("e6f0fa"), Color("ffcf8e"), Color("f3ead6")][rng.randi() % 4]
        box(st, Vector3(x, 1.6, zc), Vector3(.1, 2.5, w), flat(col, .5, .2))
        box(st, Vector3(x - s.side * .02, .75, zc), Vector3(.12, .8, w), flat(col.darkened(.55), .6, .08))
        for i in range(1, int(w / 1.3)): box(st, Vector3(x - s.side * .05, 1.6, s.z0 - i * w / int(w / 1.3)), Vector3(.06, 2.5, .07), flat(Color("2b2f33")))
    for q in lay.slots:
        # between two shops: a pillar, or the dark stairs to the flats
        if q.stairs:
            box(st, Vector3(q.side * (half - .02), 1.4, q.z), Vector3(.1, 2.7, 1.0), flat(Color("14171a")))
            box(st, Vector3(q.side * (half - .06), 2.55, q.z), Vector3(.1, .12, .8), flat(Color("dff0e0"), .5, .9))

func ground(st: Node3D):
    var half: float = lay.half
    var pave: float = lay.pave
    var L: float = lay.length + 30
    var mid := 12 - L / 2
    box(st, Vector3(0, -.05, mid), Vector3((half - pave) * 2, .1, L), flat(Color("15171b"), .27))
    for side in [-1, 1]: box(st, Vector3(side * (half - pave / 2), .06, mid), Vector3(pave, .16, L), flat(Color("56504e"), .8))
    var lines := [0.0]
    if lay.street == "nathan":
        lines = [-3.75, -7.0, 3.75, 7.0]
        # the middle: a kerb, a railing and lamp posts with two arms, as in the 2007 and 2009 photos
        box(st, Vector3(0, .08, mid), Vector3(1.1, .2, L), flat(Color("6a6764"), .8))
        for y in [.45, 1.15]: bar(st, Vector3(0, y, 12), Vector3(0, y, 12 - L), .05, Color("33413a"))
        for i in int(L / 1.6): bar(st, Vector3(0, .15, 12 - i * 1.6), Vector3(0, 1.15, 12 - i * 1.6), .035, Color("33413a"))
        for i in int(L / 27):
            var z := 2.0 - i * 27
            bar(st, Vector3(0, 0, z), Vector3(0, 9.6, z), .16, Color("3c4240"))
            bar(st, Vector3(-1.3, 9.5, z), Vector3(1.3, 9.5, z), .07, Color("3c4240"))
            for x in [-1.3, 1.3]:
                box(st, Vector3(x, 9.3, z), Vector3(.42, .3, .42), flat(Color("ffb75a"), .4, 2.6))
                var o := OmniLight3D.new()
                o.light_color = Color("ffb870")
                o.omni_range = 22
                o.light_energy = 2.2
                o.position = Vector3(x, 8.9, z)
                o.add_to_group("streetlamps")
                st.add_child(o)
    for x in lines:
        for i in int(L / 5): box(st, Vector3(x, .012, 8 - i * 5.0), Vector3(.12, .02, 2), flat(Color("c9c6bb")))
    # the street runs on: a far building closes the view
    var e: float = -lay.length - 14
    box(st, Vector3(0, 20, e), Vector3(60, 40, 6), flat(Color("5d6068")))
    for i in 240:
        box(st, Vector3(-19 + (i % 20) * 2, 5 + int(i / 20) * 3, e + 3.05), Vector3(1.3, 1.2, .1), flat(Color("ffd9a0"), .5, .4) if (i * 7) % 5 < 2 else flat(Color("1a222c"), .2))

func town(name: String):
    lay = JSON.parse_string(FileAccess.get_file_as_string("res://layout_" + name + ".json"))
    glow_mats.clear()
    faces.clear()
    env.ssr_enabled = true
    env.ssr_max_steps = 72
    # bloom as in scripts/render_modes.gd, so this street shows what the game would show
    env.glow_normalized = true
    for level in 7: env.set_glow_level(level, [0.0, 0.3, 0.6, 1.0, 0.8, 0.5, 0.3][level])
    env.glow_intensity = .9
    env.glow_strength = 1.0
    env.glow_bloom = .03
    env.glow_hdr_threshold = 1.0
    env.glow_hdr_scale = 2.0
    env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
    var st := Node3D.new()
    st.name = "street"
    root.add_child(st)
    var rng := RandomNumberGenerator.new()
    rng.seed = 12
    ground(st)
    houses(st, rng)
    traffic(st)
    var groups := {}
    var glows := []
    for q in lay.signs:
        var s: Dictionary = signs[q.id]
        if q.state == "empty":
            for y in [-q.h / 2, 0.0, q.h / 2]: bar(st, Vector3(q.x - q.w / 2, q.y + y, q.z), Vector3(q.x + q.w / 2, q.y + y, q.z), .05)
            for x in [-q.w / 2, 0.0, q.w / 2]: bar(st, Vector3(q.x + x, q.y - q.h / 2, q.z), Vector3(q.x + x, q.y + q.h / 2, q.z), .05)
        else:
            state = q.state
            var top := make(q.id, false, .75, q.get("d", 0.0))
            state = "on"
            root.remove_child(top)
            st.add_child(top)
            top.position = Vector3(q.x, q.y, q.z)
            top.scale = Vector3(q.k, q.k, 1)
            if q.mount == "wall": top.rotation_degrees.y = -90 * q.side
            elif q.side > 0: top.rotation_degrees.y = 180
            if q.mount == "stand":
                for x in [-q.w * .4, q.w * .4]: bar(top, Vector3(x, -q.h / 2 - .3, 0), Vector3(x, -q.h / 2, 0), .05)
            if q.state == "on":
                var pos := top.position + (Vector3(-q.side * 1.0, 0, 0) if q.mount == "wall" else Vector3(0, -.4, 1.0))
                var flatw: bool = q.mount in ["wall", "stand"]
                lamp(st, s, pos, (.6 if flatw else 1.0) * clampf(q.w * q.h / 6.0, .35, 1.8))
                var o: Node3D = st.get_child(-1)
                o.add_to_group("lamps")
                if not flatw: glows.append([q, o.light_color])
        if not q.mount in ["wall", "stand"]:
            var best := 0
            for i in lay.slots.size():
                if lay.slots[i].side == q.side and absf(lay.slots[i].z - q.z) < absf(lay.slots[best].z - q.z) + (999.0 if lay.slots[best].side != q.side else 0.0): best = i
            if not groups.has(best): groups[best] = []
            groups[best].append(q)
    for i in groups: frame_posts(st, groups[i], lay.slots[i].z)
    if lay.street == "portland":
        for i in 26:
            # stay wires and cables that cross the narrow street
            var z := 3.0 - i * 3.7 + rng.randf_range(-1.2, 1.2)
            var a := Vector3(-lay.half, rng.randf_range(8, 17), z)
            var b := Vector3(lay.half, rng.randf_range(8, 17), z + rng.randf_range(-2.5, 2.5))
            var m := (a + b) / 2 - Vector3(0, rng.randf_range(.1, .5), 0)
            bar(st, a, m, .018, Color("1c1f22"))
            bar(st, m, b, .018, Color("1c1f22"))
    painted_light(st, glows)
    light(true)

func painted_light(st: Node3D, glows: Array):
    # The cheap version of a lamp per sign: a soft patch of the sign's colour painted on the wall beside it and
    # on the road below. One mesh and one draw call for the whole street, nothing to work out while driving.
    var g := Gradient.new()
    g.set_color(0, Color.WHITE)
    g.set_color(1, Color.BLACK)
    g.add_point(.35, Color(.42, .42, .42))
    g.add_point(.7, Color(.07, .07, .07))
    var t := GradientTexture2D.new()
    t.gradient = g
    t.fill = GradientTexture2D.FILL_RADIAL
    t.fill_from = Vector2(.5, .5)
    t.fill_to = Vector2(1, .5)
    t.width = 128
    t.height = 128
    var m := StandardMaterial3D.new()
    m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
    m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    m.albedo_texture = t
    m.vertex_color_use_as_albedo = true
    m.cull_mode = BaseMaterial3D.CULL_DISABLED
    var q := QuadMesh.new()
    q.material = m
    var mm := MultiMesh.new()
    mm.transform_format = MultiMesh.TRANSFORM_3D
    mm.use_colors = true
    mm.mesh = q
    mm.instance_count = glows.size() * 2
    for i in glows.size():
        var s: Dictionary = glows[i][0]
        var c: Color = glows[i][1]
        c = Color.from_hsv(c.h, minf(1.0, c.s * 1.7), 1.0)      # keep the colour of the sign: overlapping patches fade to white
        var crowd := 0.0                                        # signs stacked on one frame share the wall, so each paints less
        for other in glows:
            if other[0].side == s.side: crowd += maxf(0, 1 - Vector2(other[0].z - s.z, other[0].y - s.y).length() / 6.0)
        var size: float = clampf(sqrt(s.w * s.h) * 1.1 + 4.5, 5, 13)
        var near := clampf(1.25 - s.gap * .16, .25, 1.0) / crowd * 1.3
        mm.set_instance_transform(i * 2, Transform3D(Basis(Vector3.UP, -PI / 2 * s.side).scaled_local(Vector3(size, size, 1)), Vector3(s.side * (lay.half - .13 - i * .0004), s.y, s.z)))
        mm.set_instance_color(i * 2, c * .52 * near)
        var low := clampf(7.0 / s.y, .2, 1.0) / crowd * 1.8
        mm.set_instance_transform(i * 2 + 1, Transform3D(Basis(Vector3.RIGHT, -PI / 2).scaled_local(Vector3(size * 1.1, size * 1.4, 1)), Vector3(clampf(s.x, -lay.half + 1, lay.half - 1), .15 + i * .0002, s.z + 1)))
        mm.set_instance_color(i * 2 + 1, c * .15 * low)
    var o := MultiMeshInstance3D.new()
    o.multimesh = mm
    o.add_to_group("painted")
    st.add_child(o)

const WAYS := ["lamps", "none", "bloom", "game", "painted"]
func way(name: String):
    # lamps: one real lamp per sign, plus bloom. none: the signs just glow. bloom: bloom only.
    # game: bloom plus screen-space bounce light (SSIL), as scripts/render_modes.gd has it today.
    # painted, strong: what the game has, plus painted light and the 8 lamps nearest the camera, which also colour the bus
    var paint := name in ["painted", "strong"]
    env.glow_enabled = name != "none"
    env.ssil_enabled = name == "game" or paint
    env.ssil_radius = 6.0
    env.ssil_intensity = .9
    for o in get_nodes_in_group("painted"):
        o.visible = paint
        o.multimesh.mesh.material.albedo_color = Color.WHITE * (1.8 if name == "strong" else 1.0)
    var all := get_nodes_in_group("lamps")
    all.sort_custom(func(a, b): return a.global_position.distance_squared_to(cam.position + Vector3(0, 0, -9)) < b.global_position.distance_squared_to(cam.position + Vector3(0, 0, -9)))
    for i in all.size(): all[i].visible = name == "lamps" or (paint and i < 8)

func measure():
    # Godot cannot read GPU time on a Mac, and the screen caps the frame rate. So this draws without
    # showing the frame, then reads one picture back, which waits until the graphics chip is done.
    # Reading back costs the same for every method. Large is 3840 x 2160, four times the pixels.
    root.size = Vector2i(1920, 1080)
    var out := {"signs": lay.signs.size(), "chip": RenderingServer.get_video_adapter_name(), "lamp_count": get_nodes_in_group("lamps").size(), "ms": {}}
    photo_view(0)
    for scale in [1.0, 2.0]:
        root.scaling_3d_scale = scale
        var res := {}
        for w in WAYS: res[w] = []
        for turn in 5:                  # five rounds, so a slow moment does not favour one way
            for w in WAYS:
                way(w)
                await process_frame
                var t := []
                for i in 24:
                    var t0 := Time.get_ticks_usec()
                    RenderingServer.force_draw(false)
                    root.get_texture().get_image()
                    if i > 5: t.append((Time.get_ticks_usec() - t0) / 1000.0)
                t.sort()
                res[w].append(t[t.size() / 2])
        out.ms["1080p" if scale == 1.0 else "4k"] = res
    var f := FileAccess.open("res://measure_" + lay.street + ".json", FileAccess.WRITE)
    f.store_string(JSON.stringify(out, " "))
    print(JSON.stringify(out))

func compare():
    # the same three views, lit in each way, for the slider on the page
    var n: String = lay.street
    var wide := n == "nathan"
    for o in get_nodes_in_group("ahead"): o.visible = wide
    if wide:
        for o in get_nodes_in_group("kerb"): o.visible = false
    var at := {
        "drive": [Vector3(-2.6, 3.2, -12), Vector3(3.2, 5.2, -30), 58],
        "wall": [Vector3(-5.0, 3.0, -18), Vector3(8.0, 8.5, -31), 62],
        "road": [Vector3(-1.4, 4.6, -10), Vector3(1.6, .2, -22), 46]}
    if wide: at = {
        "drive": [Vector3(-5.3, 3.7, -12), Vector3(-1.5, 8.4, -36), 58],
        "wall": [Vector3(2.0, 3.0, -20), Vector3(15.0, 11.0, -36), 66],
        "road": [Vector3(-3.2, 4.8, -8), Vector3(-6.4, .2, -22), 48]}
    for v in at:
        if wide:
            for o in get_nodes_in_group("cars"): o.visible = v != "wall" and not o.is_in_group("kerb") and (v == "road" or not o.is_in_group("ride"))
        cam.position = at[v][0]
        cam.look_at(at[v][1])
        cam.fov = at[v][2]
        for w in WAYS + ["strong"]:
            way(w)
            await shot("way/%s_%s_%s" % [n, v, w])

func shots():
    # lit as the game is now. Decided 24 December 2026; painted light is only in compare()
    var n: String = lay.street
    way("game")
    photo_view(0)
    await shot(n + "_photo")
    # the shop rule: across the road, looking square at the shops
    for o in get_nodes_in_group("cars"): o.visible = false
    cam.fov = 62
    cam.position = Vector3(-minf(lay.half - 1.0, 9.0), 3.0, -24)
    cam.look_at(Vector3(lay.half, 4.6, -27))
    way("game")
    await shot(n + "_shops")
    for o in get_nodes_in_group("cars"): o.visible = not o.is_in_group("kerb")
    cam.fov = 60
    cam.position = Vector3(-lay.half + 1.9, 1.7, -8)
    cam.look_at(Vector3(.6, 7.4, -26))
    way("game")
    await shot(n + "_low")
    for o in get_nodes_in_group("cars"): o.visible = true
    light(false)
    for o in get_nodes_in_group("lamps") + get_nodes_in_group("streetlamps") + get_nodes_in_group("painted"): o.visible = false
    photo_view(0)
    await shot(n + "_day")
    light(true)
    for o in get_nodes_in_group("streetlamps"): o.visible = true
    # the ride, from the upper deck: 32 km/h on the narrow street, 45 on the wide one, 24 pictures a second
    for o in get_nodes_in_group("ahead"): o.visible = false
    # No camera bob, and reflections at full size: at half size (the engine's default, which the game
    # also uses) the reflections of far windows jump between pixels and the road looks shaky.
    RenderingServer.environment_set_ssr_half_size(false)
    cam.fov = 55
    root.size = Vector2i(960, 720)
    var x := -5.3 if n == "nathan" else -1.7
    for o in get_nodes_in_group("ride"): o.visible = false
    for i in 192:
        var z := 6.0 - i * (.52 if n == "nathan" else .375)
        cam.position = Vector3(x, 3.7, z)
        cam.look_at(Vector3(x + 1.4, 6.3, z - 22))
        step(int(i / 4.0))
        way("game")
        await shot("ride_" + n + "/%03d" % i)

func run():
    for f in ["signs", "lights", "road", "more"]:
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
    if args.is_empty() or args[0] == "before": await do_before()
    for name in ["portland", "nathan"]:
        if args.size() > 1 and args[1] == name:
            town(name)
            if args[0] == "street": await shots()
            if args[0] == "measure": await measure()
            if args[0] == "compare": await compare()
    quit()
