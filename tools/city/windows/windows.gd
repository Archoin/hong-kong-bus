extends "../neon/neon.gd"
# The layered shop windows on the test street, lit as the game is now. For review only.
# Godot --path captures/neon_kit --disable-vsync --script $PWD/tools/city/windows/windows.gd -- street portland stills | ride | measure | mirror

var mats := []
var art := {}
var panels: Node3D

func art_dir() -> String: return ProjectSettings.globalize_path("res://").path_join("../windows/")
func pic(file: String) -> ImageTexture:
    if art.has(file): return art[file]
    var im := Image.load_from_file(art_dir() + file)
    im.convert(Image.FORMAT_RGBA8)
    im.generate_mipmaps()
    im.compress(Image.COMPRESS_S3TC if OS.get_cmdline_user_args().has("quick") else Image.COMPRESS_BPTC)
    art[file] = ImageTexture.create_from_image(im)
    return art[file]

func window_mat(w: Dictionary, v: int, size: Vector2) -> ShaderMaterial:
    var m := ShaderMaterial.new()
    m.shader = shader
    var k := size.x / 4.5
    for l in ["back", "mid", "front"]: m.set_shader_parameter(l + "_tex", pic("%s_%d_%s.png" % [w.id, v, l]))
    m.set_shader_parameter("win", size)
    m.set_shader_parameter("depth", Vector3(w.depth[0], w.depth[1], w.depth[2]) * k * deep)
    m.set_shader_parameter("sway", Vector3(w.sway[0], w.sway[1], w.sway[2]))
    m.set_shader_parameter("side_col", Color(w.side))
    mats.append(m)
    return m

var shader: Shader
var deep := 1.8          # read from windows.json
func houses(st: Node3D, rng: RandomNumberGenerator):
    super.houses(st, rng)
    lay.signs = lay.signs.filter(func(q): return q.mount != "wall")
    shader = Shader.new()
    shader.code = FileAccess.get_file_as_string(get_script().resource_path.get_base_dir().path_join("../windows/window_stack.gdshader"))
    var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(art_dir() + "windows.json"))
    deep = d.deep
    panels = Node3D.new()
    st.add_child(panels)
    var n := {-1: 0, 1: int(d.windows.size() / 2)}
    if OS.get_cmdline_user_args().has("other"): n = {-1: int(d.windows.size() / 2), 1: 0}   # the camera looks at one side only: this swaps the sides
    for s in lay.shops:
        # each shop in turn, so that neighbours never match and the next version comes round later
        var i: int = n[int(s.side)]
        n[int(s.side)] += 1
        var w: Dictionary = d.windows[i % d.windows.size()]
        var v := int(i / d.windows.size()) % int(d.versions[w.id])
        var wide: float = minf(s.z0 - s.z1 - .16, 4.5)
        var size := Vector2(wide, wide * .56)
        var x: float = s.side * (lay.half - .17)
        var zc: float = (s.z0 + s.z1) / 2
        var top := 2.72
        var q := add(panels, quad(size.x, size.y), window_mat(w, v, size), Vector3(x, top - size.y / 2, zc), -90 * s.side)
        q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        var fr := flat(Color("2f3438"), .4)
        for y in [top + .03, top - size.y - .03]: box(st, Vector3(x, y, zc), Vector3(.1, .07, wide + .14), fr)
        for z in [-1, 1]: box(st, Vector3(x, top - size.y / 2, zc + z * (wide / 2 + .035)), Vector3(.1, size.y, .07), fr)
        box(st, Vector3(x + s.side * .02, (top - size.y) / 2, zc), Vector3(.1, top - size.y, wide + .14), flat(Color(w.side).darkened(.35), .5))
        var b := StandardMaterial3D.new()
        b.albedo_texture = pic("%s_%d_board.png" % [w.id, v])
        b.emission_enabled = true
        b.emission = Color.BLACK
        b.emission_texture = b.albedo_texture
        glow_mats.append([b, [b.albedo_texture], true])
        box(st, Vector3(x - s.side * .02, top + .48, zc), Vector3(.22, .82, wide + .1), flat(Color("33383c"), .5))
        add(st, quad(wide, .74), b, Vector3(x - s.side * .14, top + .48, zc), -90 * s.side)

func glass(name: String, night := true):
    # amount of the real effect, an even layer on top, brightness
    var g: Vector3 = {"none": Vector3(0, 0, 1), "real": Vector3(1, .02, 1.3), "strong": Vector3(1.8, .17, 2.6)}[name]
    if not night: g *= Vector3(1, .9, .55)
    for m in mats:
        m.set_shader_parameter("glass", g)
        m.set_shader_parameter("energy", .8 if night else .84)

func mirror(night: bool):
    # one picture of the other side of the street, for the glass to show. 40 x 15 m, seen at an angle so that signs show their faces
    light(night)
    way("game")
    for o in get_nodes_in_group("cars"): o.visible = false
    var was := root.size
    root.size = Vector2i(1024, 384)
    cam.projection = Camera3D.PROJECTION_ORTHOGONAL
    cam.size = 15
    cam.position = Vector3(-4, 6.0, -14)
    cam.look_at(Vector3(lay.half, 6.0, -24))
    var f := "mirror_" + ("night" if night else "day")
    await shot(f)
    var im := root.get_texture().get_image()
    im.convert(Image.FORMAT_RGB8)
    im.save_png(art_dir() + f + ".png")      # the constructor takes it into the game from there
    cam.projection = Camera3D.PROJECTION_PERSPECTIVE
    root.size = was
    im.generate_mipmaps()
    var t := ImageTexture.create_from_image(im)
    for m in mats: m.set_shader_parameter("street_tex", t)

func view(name: String):
    cam.fov = 50
    match name:
        "pave":
            cam.position = Vector3(.6, 1.65, -10.6)
            cam.look_at(Vector3(-lay.half, 1.75, -18.4))
        "bus":
            cam.position = Vector3(-1.6, 2.35, -31.2)
            cam.look_at(Vector3(-lay.half, 2.0, -34.2))

func ms() -> float:
    var t: Array[float] = []
    for i in 24:
        var a := Time.get_ticks_usec()
        RenderingServer.force_draw(false)
        root.get_texture().get_image()
        if i > 7: t.append((Time.get_ticks_usec() - a) / 1000.0)
    t.sort()
    return t[8]

func shots():
    var what: String = OS.get_cmdline_user_args()[2]
    if what == "mirror":
        for night in [true, false]: await mirror(night)
    if what == "stills":
        for night in [true, false]:
            await mirror(night)
            for v in ["pave", "bus"]:
                view(v)
                for g in ["none", "real", "strong"]:
                    glass(g, night)
                    await shot("win_%s_%s_%s" % [v, "night" if night else "day", g])
    if what == "ride":
        await mirror(true)
        glass("real")
        RenderingServer.environment_set_ssr_half_size(false)
        root.size = Vector2i(960, 540)
        cam.fov = 52
        # looking out of the bus at the shops, 18 km/h, 24 pictures a second. The clock in the shader follows the pictures
        for i in (250 if OS.get_cmdline_user_args().has("other") else 192):
            var z := 1.0 - i * .21
            cam.position = Vector3(.2, 2.35, z)
            cam.look_at(Vector3(-lay.half, 2.15, z - 3.6))
            await shot("ride_windows/%03d" % i)
    if what == "measure":
        await mirror(true)
        glass("real")
        # windows fill the whole picture here: the worst case. Several sizes, because a frame-rate cap would show as one flat number
        cam.position = Vector3(-lay.half + 1.9, 1.7, -31.6)
        cam.look_at(Vector3(-lay.half, 1.85, -32.6))
        cam.fov = 60
        var plain_mat := flat(Color("ffe2ae"), .5, .2)
        var keep := []
        for c in panels.get_children(): keep.append(c.material_override)
        for size: Vector2i in [Vector2i(1280, 720), Vector2i(3840, 2160), Vector2i(7680, 4320)]:
          root.size = size
          await process_frame
          for round in 3:
              var on := ms()
              for c in panels.get_children(): c.material_override = plain_mat
              var off := ms()
              for i in keep.size(): panels.get_child(i).material_override = keep[i]
              print("ROUND ", size, " windows %.2f ms, plain panels %.2f ms, difference %.2f" % [on, off, on - off])
