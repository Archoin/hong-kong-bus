extends "town.gd"
# The shops of one block of the city, as the game shows it. A block that the constructor has filled (tools/city/constructor/shops.py) shows the shops of the game itself;
# another block, or a plan like block_1_3_rooms, gets the shops of stores.py put in for the review only. Nothing is saved into the game.
# Godot --path . --disable-vsync --script tools/city/windows/block.gd -- block_1_3 each            one picture of every shop, by day and night
# Godot … -- block_1_3_rooms rooms day | rooms night      every shop with one room behind several openings (rooms.py)
# Godot … -- block_1_3 views after      the same without the pictures of the empty block
# Godot … -- block_1_3 views | cost | fit | hidden      the views in captures/windows/stores/<block>_views.json, by day and night, with and without the shops | the frame time | is anything hidden | pictures of those shops from the street
var verts := PackedVector3Array()
var norms := PackedVector3Array()
var cols := PackedColorArray()
var holder: Node3D

func plank(at: Transform3D, x0: float, y0: float, x1: float, y1: float, z0: float, z1: float, c: Color):
	# a box between two corners in the plane of the wall. All boxes of the block end up in one mesh
	var p := func(i: int) -> Vector3: return at * Vector3(x1 if i & 1 else x0, y1 if i & 2 else y0, z1 if i & 4 else z0)
	for f in [[4,5,7,6,Vector3.BACK], [1,3,7,5,Vector3.RIGHT], [0,4,6,2,Vector3.LEFT], [2,6,7,3,Vector3.UP], [0,1,5,4,Vector3.DOWN]]:
		for i in [0, 2, 1, 0, 3, 2]:
			verts.append(p.call(f[i]))
			norms.append(at.basis * f[4])
			cols.append(c)

func place(s: Dictionary) -> Transform3D:
	return Transform3D(Basis(Vector3(s.right[0], s.right[1], s.right[2]), Vector3.UP, Vector3(s.normal[0], s.normal[1], s.normal[2])), Vector3(s.corner[0], s.corner[1], s.corner[2]))

func lit(file: String) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_texture = pic(file)
	m.emission_enabled = true
	m.emission_texture = m.albedo_texture
	m.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
	m.emission = Color.WHITE
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	mats.append(m)
	return m

func fit_out(shop: Dictionary, info: Dictionary, into: Node3D):
	var w: Dictionary = info[shop.design]
	var metal := Color("2f3438").srgb_to_linear()
	var skin := Color(shop.bg).darkened(.25).srgb_to_linear()
	for s in shop.sections:
		var at := place(s)
		plank(at, 0, 0, s.w, s.h, 0, .03, skin)                          # riser, shutter box and pilasters: one plate in the colour of the shop
		for p in s.panes:
			var m := ShaderMaterial.new()
			m.shader = shader
			for l in ["back", "mid", "front"]: m.set_shader_parameter(l + "_tex", pic("%s_%s.png" % [p.pic, l]))
			m.set_shader_parameter("win", Vector2(p.room[0], p.room[1]))
			m.set_shader_parameter("part", Vector4(p.part[0], p.part[1], p.part[2], p.part[3]))
			m.set_shader_parameter("depth", Vector3(p.depth[0], p.depth[1], p.depth[2]) if p.has("depth") else Vector3(w.depth[0], w.depth[1], w.depth[2]) * deep * p.room[1] / 2.52)          # a shared room (rooms.py) brings its own depth
			m.set_shader_parameter("sway", Vector3(w.sway[0], w.sway[1], w.sway[2]))
			m.set_shader_parameter("side_col", Color(w.side))
			mats.append(m)
			panel(into, Vector2(p.w, p.h), m, at * Vector3(p.x + p.w / 2, p.y + p.h / 2, .045), at.basis)
			var f := .05
			plank(at, p.x - f, p.y - f, p.x + p.w + f, p.y, .03, .10, metal)
			plank(at, p.x - f, p.y + p.h, p.x + p.w + f, p.y + p.h + f, .03, .10, metal)
			plank(at, p.x - f, p.y, p.x, p.y + p.h, .03, .10, metal)
			plank(at, p.x + p.w, p.y, p.x + p.w + f, p.y + p.h, .03, .10, metal)
		for k in ["board", "awning"]:
			if s.has(k): panel(into, Vector2(s[k].w, s[k].h), lit(s[k].pic + ".png"), place(s[k]) * Vector3(s[k].w / 2, s[k].h / 2, .015), at.basis)

func finish(into: Node3D):
	var a := []
	a.resize(Mesh.ARRAY_MAX)
	a[Mesh.ARRAY_VERTEX] = verts
	a[Mesh.ARRAY_NORMAL] = norms
	a[Mesh.ARRAY_COLOR] = cols
	var me := ArrayMesh.new()
	me.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a)
	var m := StandardMaterial3D.new()
	m.vertex_color_use_as_albedo = true
	m.roughness = .5
	var o := MeshInstance3D.new()
	o.mesh = me
	o.material_override = m
	into.add_child(o)

func front(shop: Dictionary) -> Array:
	# straight in front of the shop, as far back as the street allows
	var lo := Vector3.INF
	var hi := -Vector3.INF
	var n := Vector3.ZERO
	var top := -INF          # of the name board: it is in the picture too
	for s in shop.sections:
		var t := place(s)
		n += t.basis.z * s.w
		if s.has("board"): top = maxf(top, s.board.corner[1] + s.board.h)
		for q in [t * Vector3.ZERO, t * Vector3(s.w, s.h, 0)]:
			lo = lo.min(q)
			hi = hi.max(q)
	n = n.normalized()
	var mid := (lo + hi) / 2
	var far := 9.0
	for y in [-.6, .3, 1.2]:
		var h := ray(mid + n * .8 + Vector3.UP * y, mid + n * 9.4 + Vector3.UP * y)
		if h: far = minf(far, (h.position - mid).dot(n) - .3)
	var wide := Vector2(hi.x - lo.x, hi.z - lo.z).length()
	far = maxf(far, 1.2)
	top = maxf(top, hi.y) + .35 - mid.y - .1                   # from the camera, which stays at the height of the glass
	var low := lo.y - .35 - mid.y - .1
	var aim := (atan(top / far) + atan(low / far)) / 2
	return [mid + n * far + Vector3.UP * .1, mid + Vector3.UP * (.1 + tan(aim) * far), clampf(rad_to_deg(maxf(atan(top / far) - atan(low / far), 2 * atan((wide * .62 * .56 + .2) / far))), 24, 100)]

func set_up(block_name: String) -> Dictionary:
	# the city as the game shows it, with the shops of one block put in
	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	world.add_child(load("res://scenes/city/district_blocks.tscn").instantiate())
	root.add_child(world)
	render = Modes.new()
	world.add_child(render)
	render.setup([world] as Array[Node], world.find_children("*", "WorldEnvironment", true, false)[0], world.find_children("*", "DirectionalLight3D", true, false)[0])
	render.set_mode("pbr")
	render._camera_attributes.auto_exposure_speed = 40.0          # the eye settles at once, or a picture taken after a jump is too dark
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
	var made: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(DIR + "windows.json"))
	deep = made.deep
	var info := {}
	for w in made.windows: info[w.id] = w
	if ShopRooms.exists(block_name):
		var own: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tools/source/city/shops/" + block_name + ".json"))
		ShopRooms.at_once = true                                   # single pictures: no fading in
		holder = world.find_children("ShopRooms", "", true, false).filter(func(q): return q._block == block_name)[0]
		for i in 10: await physics_frame
		print("GAME_SHOPS ", own.stores.size())
		return own
	var plan: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(DIR + "stores/" + block_name + ".json"))
	assert(not ShopRooms.exists(plan.block), "this block has its shops in the game")
	holder = Node3D.new()
	world.add_child(holder)
	for shop in plan.stores: fit_out(shop, info, holder)
	finish(holder)
	for i in 10: await physics_frame
	print("SHOPS ", plan.stores.size(), " panes ", mats.filter(func(m): return m is ShaderMaterial).size(), " pictures ", art.size())
	return plan

func run():
	var a := OS.get_cmdline_user_args()
	var block_name := a[0]
	var out := "stores/shots/"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR + out))
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	var each := a.has("each")
	root.size = Vector2i(960, 540) if each else Vector2i(1200, 675) if a.has("rooms") else Vector2i(1600, 900)
	var plan := await set_up(block_name)
	if each:
		for t in [14.0, 20.5]:
			await clock(t)
			for i in plan.stores.size():
				var v := front(plan.stores[i])
				await look(v[0], v[1], v[2])
				shoot(out + "%s_%d_%s" % [block_name, i, "night" if night else "day"])
	elif a.has("rooms"):
		var t := "day" if a.has("day") else "night"
		await clock(14.0 if t == "day" else 20.5)
		for shop in plan.stores.filter(func(q): return q.has("room")):
			var v := front(shop)
			await look(v[0], v[1], v[2])
			shoot(out + "%s_%s" % [shop.id, t])
	elif a.has("fit"): fits(plan)
	elif a.has("hidden"):
		# the shops with something in front, as a person sees them from the street, and what is hidden in numbers
		var hid := fits(plan)
		var f := FileAccess.open(DIR + out + block_name + "_hidden.json", FileAccess.WRITE)
		f.store_string(JSON.stringify(hid))
		f.close()
		await clock(14.0)
		for i in plan.stores.size():
			if not hid.has(plan.stores[i].id): continue
			var v := front(plan.stores[i])
			var n: Vector3 = place(plan.stores[i].sections[0]).basis.z
			var side := n.cross(Vector3.UP)
			var best := [-1.0, v[0]]
			for d in [6.5, 5.0, 3.5]:
				for t in [0.0, 2.5, -2.5]:
					var foot := ray(v[1] + n * d + side * t + Vector3.UP * 3, v[1] + n * d + side * t + Vector3.DOWN * 6)
					if not foot: continue
					var eye: Vector3 = foot.position + Vector3.UP * 1.6
					if not ray(eye, v[1] + Vector3.UP * .8 + n * .3) and d > best[0]: best = [d, eye]
			await look(best[1], v[1], 62)
			shoot(out + "%s_%d_street" % [block_name, i])
			print("STREET ", i, " ", best)
	elif a.has("cost"):
		await clock(20.5)
		for v in views_of(block_name).slice(0, 2):
			await look(v[0], v[1], v[2])
			var c := []
			for i in 3:
				holder.visible = true
				var on: float = await ms()
				holder.visible = false
				c.append([on, await ms()])
			print("COST ", v[3], " ", c)
	else:
		for t in [14.0, 20.5]:
			await clock(t)
			for v in views_of(block_name):
				await look(v[0], v[1], v[2])
				for on in ([true] if a.has("after") else [true, false]):
					holder.visible = on
					for i in 3: await process_frame
					shoot(out + "%s_%s_%s%s" % [block_name, v[3], "night" if night else "day", "" if on else "_before"])
				holder.visible = true
	quit()

func fits(plan: Dictionary) -> Dictionary:
	# from 2.5 m out in the street, does anything stand in front of the glass or the name board?
	var bad := 0
	var shops := {}
	var n := 0
	for shop in plan.stores:
		for s in shop.sections:
			var at := place(s)
			var list: Array = s.panes.map(func(p): return ["glass", at, p.x, p.y, p.w, p.h])
			for k in ["board", "awning"]:
				if s.has(k): list.append([k, place(s[k]), 0.0, 0.0, s[k].w, s[k].h])
			for q in list:
				var hid := 0
				for i in [.08, .5, .92]:
					for j in [.06, .5, .94]:
						var p: Vector3 = q[1] * Vector3(q[2] + q[4] * i, q[3] + q[5] * j, .06)
						var h := ray(p + at.basis.z * (2.5 if q[0] == "glass" else 1.2) + Vector3.UP * (.0 if j < .9 else -.4), p)
						if h and (h.position - p).dot(at.basis.z) > .2: hid += 1          # nearer than that it is the wall itself: the glass stands back in its opening
				n += 1
				if hid:
					bad += 1
					shops[shop.id] = shops.get(shop.id, []) + [[q[0], hid]]
					print("HIDDEN ", shop.id, " ", shop.design, " ", s.id, " ", q[0], " ", hid, " of 9")
	print("FIT ", n, " panes, boards and awnings, ", bad, " partly hidden")
	return shops

func views_of(b: String) -> Array:
	var o := []
	for v in JSON.parse_string(FileAccess.get_file_as_string(DIR + "stores/" + b + "_views.json")):
		o.append([Vector3(v.from[0], v.from[1], v.from[2]), Vector3(v.to[0], v.to[1], v.to[2]), v.fov, v.name])
	return o

func shoot(name: String):
	RenderingServer.force_draw(false)
	root.get_texture().get_image().save_png(ProjectSettings.globalize_path(DIR + name + ".png"))
