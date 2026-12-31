extends "corners.gd"
# Pictures of the shop titles as the game shows them. Nothing is laid over the block: tools/city/constructor builds the boards.
# Godot --path . --disable-vsync --script tools/city/windows/titles.gd -- block_1_3 [day|night] [view or shop number, <nr>_near …]        writes captures/windows/stores/titles/shots/<view>_<day|night>_built.png
func run():
	var a := OS.get_cmdline_user_args()
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(1280, 720)
	var plan := await set_up(a[0])
	var out := "stores/titles/shots/"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR + out))
	var want := Array(a).slice(1).filter(func(q): return q != "day" and q != "night" and not q.begins_with("h="))
	var L := views_of(a[0])
	for i in plan.stores.size():
		if plan.stores[i].sections.filter(func(s): return s.has("board")).size() < (1 if want.has(str(i + 1)) else 2): continue
		var v := front(plan.stores[i])
		L.append([v[0], v[1], minf(v[2] + 6, 100), str(i + 1)])
	for c in corners:
		for k in {"_corner": .5, "_side": 1.0}: L.append(stand(c, {"_corner": .5, "_side": 1.0}[k]) + [str(c.nr) + k])
	if FileAccess.file_exists(DIR + "stores/titles_views.json"):
		for v in JSON.parse_string(FileAccess.get_file_as_string(DIR + "stores/titles_views.json")): L.append([_v(v.from), _v(v.to), v.fov, v.name])
	for t in range(plan.stores.size()):          # "<nr>_near": close to the title, a little from below and from the side
		if not want.has("%d_near" % (t + 1)): continue
		var f: Dictionary = plan.stores[t].title.faces.filter(func(f): return f.what == "title")[0]
		var at := place(f)
		var to: Vector3 = at * Vector3(f.w / 2, f.h / 2, 0)
		L.append([to + at.basis * Vector3(-f.w * .22, -.75, 1.0 + minf(f.w, 5.0) * .62), to, 50, "%d_near" % (t + 1)])
	var day := 14.0
	for q in a:
		if q.begins_with("h="): day = float(q.substr(2))
	for h in [day, 20.5]:
		if a.has("day") and h > 19 or a.has("night") and h < 19: continue
		await clock(h)
		for v in L:
			if want and not want.has(v[3]): continue
			await look(v[0], v[1], v[2])
			shoot(out + "%s_%s_built" % [v[3], "night" if night else "day"])
	quit()

func _v(p: Array) -> Vector3: return Vector3(p[0], p[1], p[2])
