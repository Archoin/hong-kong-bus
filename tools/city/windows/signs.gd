extends "block.gd"
# The signs over the street of one block, as the game shows them (tools/city/constructor/hang.py, rule 24). Pictures only; nothing is saved into the game.
# Godot --path . --disable-vsync --script tools/city/windows/signs.gd -- <block> day|night [close] [cost] [tag=…]
#   the views in docs/research/sign_layout/views.json; "close" adds one picture of every sign; "cost" prints the time of a frame with and without the signs
func run():
	var a := OS.get_cmdline_user_args()
	var block_name := a[0]
	var tag := ""
	for q in a: if q.begins_with("tag="): tag = q.trim_prefix("tag=") + "_"
	var out := "signs/"
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR + out))
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(1600, 900)
	await set_up(block_name)
	await clock(14.0 if a.has("day") else 20.5)
	var t := "night" if night else "day"
	for v in JSON.parse_string(FileAccess.get_file_as_string("res://docs/research/sign_layout/views.json"))[block_name]:
		var p := Vector3(v.from[0], 60, v.from[1])
		var g := ray(p + Vector3.UP * 200, p + Vector3.DOWN * 100)
		p.y = (g.position.y if g else 0.0) + v.high
		await look(p, p + Vector3(v.to[0] - p.x, v.get("up", 0.0), v.to[1] - p.z), v.fov)
		shoot(out + "%s_%s%s_%s" % [block_name, tag, v.name, t])
		print("VIEW ", v.name, " from ", p)
		if a.has("cost"):
			var level: MeshInstance3D = holder.get_parent().find_child("Near", true, false)
			var c := []
			for i in 3:
				var pair := []
				for on in [true, false]:
					for s in level.mesh.get_surface_count():
						if level.mesh.surface_get_material(s).resource_name == "HangSign": level.set_surface_override_material(s, holder._hang if on else _none())
					pair.append(await ms())
				c.append(pair)
			root.size = Vector2i(1600, 900)
			for s in level.mesh.get_surface_count():
				if level.mesh.surface_get_material(s).resource_name == "HangSign": level.set_surface_override_material(s, holder._hang)
			print("COST ", v.name, " with, without: ", c)
	if a.has("close"):
		root.size = Vector2i(800, 600)
		var own: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tools/source/city/shops/" + block_name + ".json"))
		for i in own.signs.size():
			var s: Dictionary = own.signs[i]
			var at := Transform3D(Basis(Vector3(s.right[0], s.right[1], s.right[2]), Vector3.UP, Vector3(s.normal[0], s.normal[1], s.normal[2])), Vector3(s.corner[0], s.corner[1], s.corner[2]))
			var mid := at * Vector3(s.w / 2, s.h / 2, 0)
			var far: float = maxf(s.w, s.h) * 1.1 + 1.5
			await look(mid + at.basis.z * far * (1 if i % 2 == 0 else -1) * .9 + at.basis.x * far * .55 - Vector3.UP * minf(far * .25, 2.0), mid, 58)
			shoot(out + "%s_%s%02d_%s" % [block_name, "close_", i, t])
	quit()

func _none() -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
	m.albedo_color = Color(0, 0, 0, 0)
	return m
