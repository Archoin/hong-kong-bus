extends "../windows/block.gd"
# Pictures of the street doors of doors.py, in captures/doors/shots. Nothing is saved into the game.
# Godot --path . --disable-vsync --script tools/city/doors/doors.gd -- row day|night                      every type on a plain wall (doors.py row first)
# Godot … -- block_1_3 day|night [close] [views] [swap]      the doors as the game shows them: each one, the views of docs/research/sign_layout/views.json, the change to the flat picture
const FROM := "res://captures/doors/"
var skin := ShaderMaterial.new()

func fetch(tag: String) -> Dictionary:
	var info: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(FROM + tag + ".json"))
	var raw := FileAccess.get_file_as_bytes(FROM + tag + ".bin").to_float32_array()
	skin.shader = Shader.new()
	skin.shader.code = FileAccess.get_file_as_string("res://assets/shaders/street_door.gdshader")
	for k in ["paint", "relief"]:
		var im := Image.load_from_file(ProjectSettings.globalize_path(FROM + tag + "_" + k + ".png"))
		im.generate_mipmaps()
		skin.set_shader_parameter(k, ImageTexture.create_from_image(im))
	var clear := ShaderMaterial.new()
	clear.shader = Shader.new()
	clear.shader.code = FileAccess.get_file_as_string("res://assets/shaders/street_door_glass.gdshader")
	var me := ArrayMesh.new()
	var at := 0
	for n: int in [int(info.solid), int(info.glass)]:
		if n == 0: continue
		var a := []
		a.resize(Mesh.ARRAY_MAX)
		var v := PackedVector3Array(); var m := PackedVector3Array(); var c := PackedColorArray(); var t := PackedVector2Array(); var u := PackedVector2Array()
		for i in n:
			var o := (at + i) * 14
			v.append(Vector3(raw[o], raw[o+1], raw[o+2])); m.append(Vector3(raw[o+3], raw[o+4], raw[o+5])); c.append(Color(raw[o+6], raw[o+7], raw[o+8], raw[o+9])); t.append(Vector2(raw[o+10], raw[o+11])); u.append(Vector2(raw[o+12], raw[o+13]))
		a[Mesh.ARRAY_VERTEX] = v; a[Mesh.ARRAY_NORMAL] = m; a[Mesh.ARRAY_COLOR] = c; a[Mesh.ARRAY_TEX_UV] = t; a[Mesh.ARRAY_TEX_UV2] = u
		me.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a)
		me.surface_set_material(me.get_surface_count() - 1, skin if at == 0 else clear)
		at += n
	var o := MeshInstance3D.new()
	o.mesh = me
	anchor.get_parent().add_child(o)
	info.node = o
	return info

func night_doors(): skin.set_shader_parameter("night", 1.0 if night else 0.0)

func run():
	var a := OS.get_cmdline_user_args()
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(FROM + "shots"))
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(1600, 900)
	if a[0] == "row": await in_a_row(a)
	else: await in_a_block(a)
	quit()

func snap(name: String): root.get_texture().get_image().save_png(FROM + "shots/" + name + ".png")

func in_a_block(a: PackedStringArray):
	var tag := a[0]
	await set_up(tag)
	await clock(14.0 if a.has("day") else 20.5)
	var t: String = "night" if night else "day"
	if a.has("views"):
		root.size = Vector2i(1600, 900)
		for v in JSON.parse_string(FileAccess.get_file_as_string("res://docs/research/sign_layout/views.json"))[tag]:
			var p := Vector3(v.from[0], 60, v.from[1])
			var g := ray(p + Vector3.UP * 200, p + Vector3.DOWN * 100)
			p.y = (g.position.y if g else 0.0) + v.high
			await look(p, p + Vector3(v.to[0] - p.x, v.get("up", 0.0), v.to[1] - p.z), v.fov)
			snap("%s_%s_%s" % [tag, v.name, t])
	var doors: Array = JSON.parse_string(FileAccess.get_file_as_string("res://tools/source/city/doors/%s.json" % tag)).doors
	if a.has("swap"):      # one door from 38, 44 and 50 m: real shapes, both, the flat picture. Seen through a long lens
		root.size = Vector2i(900, 900)
		for i in doors.size():
			var at := place(doors[i])
			var mid := at * Vector3(doors[i].w / 2, 1.4, 0)
			for way in [.0, .5, -.5, .9, -.9, 1.15, -1.15]:
				var d: Vector3 = at.basis.z.rotated(Vector3.UP, way)
				if ray(mid + d * .6, mid + d * 51 + Vector3.UP * 3): continue
				for far in [38.0, 44.0, 50.0]:
					await look(mid + d * far + Vector3.UP * 3 * far / 51.0, mid, 5.5)
					snap("%s_swap%02d_%d_%s" % [tag, i, far, t])
				break
	if not a.has("close"): return
	root.size = Vector2i(900, 900)
	for i in doors.size():
		var at := place(doors[i])
		var mid := at * Vector3(doors[i].w / 2, 1.35, 0)
		var far := 4.2
		for y in [-.4, .3, 1.0]:
			var h := ray(mid + at.basis.z * .5 + Vector3.UP * y, mid + at.basis.z * 4.4 + Vector3.UP * y)
			if h: far = minf(far, (h.position - mid).dot(at.basis.z) - .3)
		far = maxf(far, 1.6)
		await look(mid + at.basis.z * far + at.basis.x * far * (.3 if i % 2 else -.3) + Vector3.UP * .2, mid, clampf(rad_to_deg(2 * atan(2.0 / far)), 40, 100))
		snap("%s_%02d_%s" % [tag, i, t])

func in_a_row(which: PackedStringArray):
	await set_up("block_1_3")
	var info := fetch("row")
	var base := Vector3(0, 60, -4000)
	info.node.position = base
	# a wall with a hole at every door, and a pavement
	for r in 3:
		var g := base + Vector3(0, 0, -30.0 * r)
		var at := Transform3D(Basis(), g)
		var D: Array = info.doors.slice(r * 8, mini(r * 8 + 8, info.doors.size()))
		var h: float = D[0].h
		var c := Color("b9b2a4").srgb_to_linear()
		var x := -1.2
		for d in D:
			plank(at, x, 0, d.corner[0], h, -.3, 0, c)
			x = d.corner[0] + d.w
		plank(at, x, 0, x + 1.2, h, -.3, 0, c)
		plank(at, -1.2, h, x + 1.2, 4.6, -.3, 0, c)
		plank(at, -1.2, 0, x + 1.2, 4.6, -3.4, -3.2, c)
		plank(at, -1.2, h, x + 1.2, h + .1, -3.4, -.3, c)
		plank(at, -3, -.2, x + 3, 0, -.02, 9, Color("8d8a86").srgb_to_linear())
	finish(anchor.get_parent())
	for t in ([14.0] if which.has("day") else [20.5]):
		await clock(t)
		night_doors()
		var n: String = "night" if night else "day"
		for r in 2:
			for half in 2:
				var m := base + Vector3(3.67 + half * 8.4, 1.55, -30.0 * r)
				await look(m + Vector3(0, .15, 5.6), m, 42)
				snap("row_%d_%d_%s" % [r, half, n])
		await look(base + Vector3(6.3, 1.9, -51.8), base + Vector3(6.3, 1.75, -60), 46)
		snap("wide_" + n)
		root.size = Vector2i(900, 1200)
		for i in 8:
			var d: Dictionary = info.doors[i]
			var m := base + Vector3(d.corner[0] + .52, 1.45, 0)
			await look(m + Vector3(1.15 if i % 2 else -1.15, .15, 2.5), m, 62)
			snap("close_%s_%s" % [d.kind, n])
		root.size = Vector2i(1600, 900)
