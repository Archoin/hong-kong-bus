extends SceneTree
# The shop windows tried on real streets of the city. For review only: nothing is saved into the game.
# Godot --path . --disable-vsync --script tools/city/windows/town.gd -- [key of a street …]
# Reads captures/windows/town.json (town.py). Writes captures/windows/town/<street>_<view>.png; with "measure" <street>_fit.json, how each window fits; with "cost" only the frame time.
const D = preload("res://scripts/district.gd")
const Modes = preload("res://scripts/render_modes.gd")
const DIR := "res://captures/windows/"
var cam: Camera3D
var anchor: Node3D
var render: Node
var shader: Shader
var art := {}
var mats := []
var night := false
var deep := 1.8          # how deep the rooms are; read from windows.json
var old := []

func _initialize(): call_deferred("run")

var quick := false      # "measure": only the fit, without art and pictures
func pic(file: String) -> ImageTexture:
	if quick: return null
	if not art.has(file):
		var im := Image.load_from_file(ProjectSettings.globalize_path(DIR + file))
		im.convert(Image.FORMAT_RGBA8)
		im.generate_mipmaps()
		im.compress(Image.COMPRESS_S3TC)      # quicker to make than the BPTC the game uses, a little coarser
		art[file] = ImageTexture.create_from_image(im)
	return art[file]

func flat(c: Color, e := 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.roughness = .5
	return m

func panel(parent: Node3D, size: Vector2, m: Material, at: Vector3, b: Basis) -> MeshInstance3D:
	var q := QuadMesh.new()
	q.size = size
	var o := MeshInstance3D.new()
	o.mesh = q
	o.material_override = m
	o.transform = Transform3D(b, at)
	o.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(o)
	return o

func block(parent: Node3D, size: Vector3, m: Material, at: Vector3, b: Basis):
	var q := BoxMesh.new()
	q.size = size
	var o := MeshInstance3D.new()
	o.mesh = q
	o.material_override = m
	o.transform = Transform3D(b, at)
	parent.add_child(o)

func ray(a: Vector3, b: Vector3) -> Dictionary:
	return root.get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(a, b))

func dress(street: Dictionary, info: Dictionary, holder: Node3D) -> Array:
	var facts := []
	for u in street.units:
		if u.win == null: continue
		var w: Dictionary = info[u.win]
		var n := Vector3(u.n[0], 0, u.n[2]).normalized()
		var x := Vector3.UP.cross(n)
		var b := Basis(x, Vector3.UP, n)
		var o := Vector3(u.x, u.base, u.z)
		var wide: float = minf(u.w - .35, 4.4)
		var size := Vector2(wide, wide * .56)
		var high := wide * .18
		# where is the wall really? 9 rays from the street
		var hits := []
		for dx in [-.4, 0.0, .4]:
			for y in [.8, 1.7, 2.6]:
				var p: Vector3 = o + x * dx * wide + Vector3.UP * y
				var h := ray(p + n * 2.6, p - n * 2.5)
				hits.append(snappedf((h.position - p).dot(n), .01) if h else null)
		var seen := hits.filter(func(q): return q != null)
		var out: float = seen.max() if seen else 0.0
		var g := ray(o + n * .6 + Vector3.UP * 1.5, o + n * .6 - Vector3.UP * 3)
		facts.append({"socket": u.socket, "w": u.w, "win": u.win, "wide": wide, "hits": hits, "at": o + n * .4 + Vector3.UP * 1.7, "n": n, "out": out, "ground": snappedf(g.position.y - o.y, .01) if g else null, "top": u.top - u.base})
		var fact: Dictionary = facts[-1]
		# stand on the wall that is there, not on the mapped line
		var face: float = clampf(out, -2.4, 2.4) + .07
		var bottom := .42
		var m := ShaderMaterial.new()
		m.shader = shader
		for l in ["back", "mid", "front"]: m.set_shader_parameter(l + "_tex", pic("%s_%d_%s.png" % [u.win, u.v, l]))
		var k := size.x / 4.5
		m.set_shader_parameter("win", size)
		m.set_shader_parameter("depth", Vector3(w.depth[0], w.depth[1], w.depth[2]) * k * deep)
		m.set_shader_parameter("sway", Vector3(w.sway[0], w.sway[1], w.sway[2]))
		m.set_shader_parameter("side_col", Color(w.side))
		mats.append(m)
		panel(holder, size, m, o + n * face + Vector3.UP * (bottom + size.y / 2), b)
		# what can be seen of the window and the board from the road side, 4 m out
		var clear := func(ys: Array) -> int:
			var c := 0
			for dx in [-.45, -.15, .15, .45]:
				for y in ys:
					if not ray(o + n * (face + 4.0) + x * dx * wide + Vector3.UP * 1.8, o + n * (face + .15) + x * dx * wide + Vector3.UP * y): c += 1
			return c
		fact.window_seen = clear.call([bottom + .15, bottom + size.y / 2, bottom + size.y - .1]) / 12.0
		fact.board_seen = clear.call([bottom + size.y + .2, bottom + size.y + .05 + high]) / 8.0
		var fr := flat(Color("2f3438"))
		for y in [bottom - .035, bottom + size.y + .035]: block(holder, Vector3(wide + .14, .07, .1), fr, o + n * face + Vector3.UP * y, b)
		for s in [-1, 1]: block(holder, Vector3(.07, size.y, .1), fr, o + n * face + x * s * (wide / 2 + .035) + Vector3.UP * (bottom + size.y / 2), b)
		block(holder, Vector3(wide + .14, bottom + .5, .1), flat(Color(w.side).darkened(.35)), o + n * (face - .02) + Vector3.UP * (bottom - .5) / 2, b)
		var bm := StandardMaterial3D.new()
		bm.albedo_texture = pic("%s_%d_board.png" % [u.win, u.v])
		bm.emission_enabled = true
		bm.emission_texture = bm.albedo_texture
		bm.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
		bm.emission = Color.WHITE
		bm.set_meta("board", true)
		mats.append(bm)
		var y := bottom + size.y + .12 + high / 2
		block(holder, Vector3(wide + .1, high + .06, .2), flat(Color("33383c")), o + n * (face + .02) + Vector3.UP * y, b)
		panel(holder, Vector2(wide, high), bm, o + n * (face + .125) + Vector3.UP * y, b)
	return facts

func cameras(facts: Array, o: Vector3, n: Vector3, ax: Vector3, road: float) -> Dictionary:
	# the spot on the road that sees the most shops, not a spot chosen by eye
	var spots := []
	for i in range(-14, 15):
		for off in [road, road + 1.6]:
			var p: Vector3 = o + ax * i * 3.0 + n * off
			var g := ray(p + Vector3.UP * 6, p - Vector3.UP * 14)
			if not g or absf(g.position.y - o.y) > 5: continue
			p = g.position + Vector3.UP * 2.5
			if ray(o + n * road + Vector3.UP * 2.5, p) or facts.any(func(f): return f.at.distance_to(p) < 2.8): continue
			spots.append(p)
	var best := {}
	for v in [["bus", 14.0, .30], ["along", 34.0, .04]]:
		var top := -1.0
		for p in spots:
			for d in [ax, -ax]:
				for side in [n, -n]:
					if v[0] == "along" and side == -n: continue
					var dir: Vector3 = (d - side * v[2] * 2).normalized()
					var score := 0.0
					for f in facts:
						var to: Vector3 = f.at - p
						var far := to.length()
						if far > v[1] or to.normalized().dot(dir) < .84 or f.n.dot(-to.normalized()) < .2: continue
						if not ray(p, f.at + f.n * (.6 + maxf(0, f.out))): score += f.n.dot(-to.normalized()) + .3
					if score > top:
						top = score
						best[v[0]] = [p, p + dir * 10 + Vector3.UP * (-.4 if v[0] == "bus" else .2), 60.0]
	var near := 99.0
	for f in facts:
		var t: Vector3 = f.n.cross(Vector3.UP)
		var p: Vector3 = f.at + f.n * 4.0 + t * 2.4
		if f.wide > 3.6 and f.at.distance_to(o) < near and not ray(p, f.at + f.n * (.6 + maxf(0, f.out))):
			near = f.at.distance_to(o)
			best["pave"] = [p, f.at + Vector3.UP * .1, 58.0]
	return best

func show(holder: Node3D, on: bool):
	# two blocks have an older storefront layer: the trial takes its place
	holder.visible = on
	for o in old: o.visible = not on

func light_of(m: Material) -> float:
	# how light the drawing is, 0 to 1. At night a mostly white room or sign would glow over its own drawing and wash it out, so clock() turns it down
	if not m.has_meta("light"):
		var im: Image = (m.get_shader_parameter("back_tex") if m is ShaderMaterial else m.albedo_texture).get_image()
		if im.is_compressed(): im.decompress()
		im.convert(Image.FORMAT_RGBA8)
		var sum := 0.0
		for i in 32:
			for j in 16: sum += im.get_pixel(int((i + .5) * im.get_width() / 32), int((j + .5) * im.get_height() / 16)).srgb_to_linear().get_luminance()
		m.set_meta("light", maxf(sum / 512, .01))
	return m.get_meta("light")

func clock(h: float):
	night = h > 19 or h < 6
	render.hour = h
	render._update_time()
	render._update_lamps()
	var sky: Sky = render._pbr_env.sky
	var usual := sky.process_mode
	sky.process_mode = Sky.PROCESS_MODE_REALTIME
	for i in 20: await process_frame
	sky.process_mode = usual
	for m in mats:
		if m is ShaderMaterial:
			m.set_shader_parameter("glass", Vector3(1, .02, 1.3) * (Vector3.ONE if night else Vector3(1, .9, .55)))
			m.set_shader_parameter("energy", .8 * minf(1.0, pow(.24 / light_of(m), .6)) if night else .84)
			m.set_shader_parameter("street_tex", pic("mirror_night.png" if night else "mirror_day.png"))
		else: m.emission_energy_multiplier = .9 * minf(1.0, pow(.3 / light_of(m), .6)) if night else 0.0

func look(from: Vector3, to: Vector3, fov: float):
	anchor.position = from
	cam.fov = fov
	cam.position = from
	cam.look_at(to)
	cam.reset_physics_interpolation()
	anchor.reset_physics_interpolation()
	render._update_lamps()
	for i in 4: await physics_frame
	for i in 10: await process_frame

func ms() -> float:
	root.size = Vector2i(3840, 2160)
	await process_frame
	var t: Array[float] = []
	for i in 30:
		var a := Time.get_ticks_usec()
		RenderingServer.force_draw(false)
		root.get_texture().get_image()
		if i > 9: t.append((Time.get_ticks_usec() - a) / 1000.0)
	t.sort()
	root.size = Vector2i(1280, 720)
	return t[10]

func shot(name: String):
	RenderingServer.force_draw(false)
	root.get_texture().get_image().save_png(ProjectSettings.globalize_path(DIR + "town/" + name + ".png"))

func run():
	var only := Array(OS.get_cmdline_user_args())
	quick = only.has("measure")
	var cost_only := only.has("cost")
	only = only.filter(func(q): return q not in ["measure", "cost"])
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR + "town"))
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(1280, 720)
	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	world.add_child(load("res://scenes/city/district_blocks.tscn").instantiate())
	root.add_child(world)
	render = Modes.new()
	world.add_child(render)
	render.setup([world] as Array[Node], world.find_children("*", "WorldEnvironment", true, false)[0], world.find_children("*", "DirectionalLight3D", true, false)[0])
	render.set_mode("pbr")
	anchor = Node3D.new()
	world.add_child(anchor)
	render.player_anchor = anchor
	cam = Camera3D.new()
	cam.near = .1
	cam.far = 2200
	world.add_child(cam)
	cam.current = true
	shader = Shader.new()
	shader.code = FileAccess.get_file_as_string("res://tools/city/windows/window_stack.gdshader")
	old = world.find_children("*", "Node3D", true, false).filter(func(q): return (str(q.scene_file_path).contains("_shops.glb") or str(q.scene_file_path).contains("_signs.glb")))
	print("OLD_LAYERS ", old.size())
	var info := {}
	var made: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(DIR + "windows.json"))
	deep = made.deep
	for w in made.windows: info[w.id] = w
	for i in 10: await physics_frame
	for st in JSON.parse_string(FileAccess.get_file_as_string(DIR + "town.json")):
		if only.size() and not only.has(st.key): continue
		mats.clear()
		art.clear()
		var a: Dictionary = st.anchor
		var n := Vector3(a.n[0], 0, a.n[2]).normalized()
		var ax := Vector3(a.a[0], 0, a.a[2]).normalized()
		var o := Vector3(a.x, a.base, a.z)
		var holder := Node3D.new()
		var facts := dress(st, info, holder)
		if quick:
			var out_ := FileAccess.open(DIR + "town/" + st.key + "_fit.json", FileAccess.WRITE)
			out_.store_string(JSON.stringify(facts))
			out_.close()
			holder.free()
			continue
		var views := cameras(facts, o, n, ax, a.kerb + 1.9)
		root.add_child(holder)
		show(holder, true)
		if cost_only: await clock(20.5)
		for t in ([] if cost_only else [14.0, 20.5]):
			await clock(t)
			for v in views:
				await look(views[v][0], views[v][1], views[v][2])
				shot("%s_%s_%s" % [st.key, v, "night" if night else "day"])
				if v == "bus" or v == "along":
					show(holder, false)
					for i in 3: await process_frame
					shot("%s_%s_%s_empty" % [st.key, v, "night" if night else "day"])
					show(holder, true)
		if not cost_only:
			holder.free()
			print("TOWN ", st.key)
			continue
		var cost := []
		await look(views.along[0], views.along[1], 62)
		for i in 3:
			var on: float = await ms()
			show(holder, false)
			var off: float = await ms()
			show(holder, true)
			cost.append([on, off])
		print("COST ", st.key, " ", facts.size(), " windows ", cost)
		holder.free()
	quit()
