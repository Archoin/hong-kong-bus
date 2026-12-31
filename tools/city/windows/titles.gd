extends "corners.gd"
# The proposed shop titles (titles.py) laid over the boards of the block in the game's own street. For pictures only: nothing is saved into the game.
# Godot --path . --disable-vsync --script tools/city/windows/titles.gd -- block_1_3 [day|night] [view or shop number …]
var over: Node3D
var skins := []          # [material, picture, has a night picture]
var board_shader: Shader

func flat_map(file: String) -> ImageTexture:          # not compressed: the slopes would get blocky
	var im := Image.load_from_file(ProjectSettings.globalize_path(DIR + file))
	im.generate_mipmaps()
	return ImageTexture.create_from_image(im)

func skin(f: Dictionary, t: Dictionary, bumpy: bool) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = board_shader
	if bumpy: m.set_shader_parameter("bump", flat_map(f.pic + "_bump.png"))
	for k in ["glow", "lamp", "metal"]: m.set_shader_parameter(k, t[k])
	skins.append([m, f.pic, f.get("night", false)])
	return m

func dress_night():
	for s in skins:
		s[0].set_shader_parameter("picture", pic("%s_%s.png" % [s[1], "night" if night and s[2] else "day"]))
		s[0].set_shader_parameter("night", 1.0 if night else 0.0)

func lay(plan: Dictionary):
	var P: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(DIR + "stores/titles_block_1_3.json"))
	over = Node3D.new()
	root.get_child(root.get_child_count() - 1).add_child(over)
	board_shader = Shader.new()
	board_shader.code = FileAccess.get_file_as_string("res://tools/city/windows/titles.gdshader")
	for t in P.titles:
		for f in t.faces:
			var at := place(f)
			var back := Color(plan.stores[int(t.n) - 1].bg).darkened(.35).srgb_to_linear()
			plank(at, 0, 0, f.w, f.h, -.30, .014, back)          # the board has a thickness, back to the wall
			panel(over, Vector2(f.w, f.h), skin(f, t, true), at * Vector3(f.w / 2, f.h / 2, .018), at.basis)
		for f in t.awnings:
			var at := place(f)
			panel(over, Vector2(f.w, f.h), skin(f, {"glow": .4, "lamp": 0.0, "metal": 0.0}, false), at * Vector3(f.w / 2, f.h / 2, .012), at.basis)
	finish(over)

func run():
	var a := OS.get_cmdline_user_args()
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(1280, 720)
	var plan := await set_up(a[0])
	lay(plan)
	var out := "stores/titles/shots/"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR + out))
	var want := Array(a).slice(1).filter(func(q): return q != "day" and q != "night" and q != "new" and q != "nobump" and not q.begins_with("h="))
	var L := views_of(a[0])
	for i in plan.stores.size():
		if plan.stores[i].sections.filter(func(s): return s.has("board")).size() < (1 if want.has(str(i + 1)) else 2): continue
		var v := front(plan.stores[i])
		L.append([v[0], v[1], minf(v[2] + 6, 100), str(i + 1)])
	for c in corners:
		for k in {"_corner": .5, "_side": 1.0}: L.append(stand(c, {"_corner": .5, "_side": 1.0}[k]) + [str(c.nr) + k])
	if FileAccess.file_exists(DIR + "stores/titles_views.json"):
		for v in JSON.parse_string(FileAccess.get_file_as_string(DIR + "stores/titles_views.json")): L.append([_v(v.from), _v(v.to), v.fov, v.name])
	for t in JSON.parse_string(FileAccess.get_file_as_string(DIR + "stores/titles_block_1_3.json")).titles:          # "<nr>_near": close to the title, a little from below and from the side
		if not want.has("%d_near" % t.n): continue
		var f: Dictionary = t.faces.filter(func(f): return f.what == "title")[0]
		var at := place(f)
		var to: Vector3 = at * Vector3(f.w / 2, f.h / 2, 0)
		L.append([to + at.basis * Vector3(-f.w * .22, -.75, 1.0 + minf(f.w, 5.0) * .62), to, 50, "%d_near" % t.n])
	var day := 14.0
	for q in a:
		if q.begins_with("h="): day = float(q.substr(2))
	for h in [day, 20.5]:
		if a.has("day") and h > 19 or a.has("night") and h < 19: continue
		await clock(h)
		dress_night()
		for v in L:
			if want and not want.has(v[3]): continue
			await look(v[0], v[1], v[2])
			if a.has("nobump"):
				for s in skins: s[0].set_shader_parameter("depth", 0.0)
			for on in ([true] if a.has("new") else [true, false]):
				over.visible = on
				for i in 3: await process_frame
				shoot(out + "%s_%s_%s" % [v[3], "night" if night else "day", ("flat" if a.has("nobump") else "new") if on else "old"])
	quit()

func _v(p: Array) -> Vector3: return Vector3(p[0], p[1], p[2])
