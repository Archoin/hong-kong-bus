extends SceneTree
# Tier-2 Gate 4 QA Shot Renderer (6 fixed Godot 4.6 Forward+ PBR shots per block):
#   1. day_street_1.png     (14:30 Day street view 1)
#   2. day_street_2.png     (14:30 Day street view 2)
#   3. night_street_1.png   (21:30 Night street view 1)
#   4. night_street_2.png   (21:30 Night street view 2)
#   5. closeup_material.png (14:30 Close-up window/material crop)
#   6. oblique_overview.png (14:30 Oblique overview of the block)
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . \
#     --script tools/city/facades/qa_block_shots.gd -- block_5_2 [--out qa_v3]

const D = preload("res://scripts/district.gd")
const RenderModesScript = preload("res://scripts/render_modes.gd")

# Fixed QA camera presets per block (verified clear of buildings in street air).
# Each entry: { "street_1": [pos, target, fov], "street_2": ..., "closeup": ..., "oblique": ... }
const BLOCK_QA_SHOTS := {
	"block_5_2": {
		"anchor": Vector3(555.0, 5.5, 250.0),
		"street_1": [Vector3(525.8, 5.6, 255.6), Vector3(556.0, 20.0, 260.0), 54.0],
		"street_2": [Vector3(603.0, 5.4, 235.0), Vector3(574.0, 20.0, 242.0), 56.0],
		"closeup":  [Vector3(530.0, 11.0, 250.0), Vector3(548.0, 13.0, 244.0), 34.0],
		"oblique":  [Vector3(492.0, 62.0, 212.0), Vector3(552.0, 26.0, 260.0), 48.0],
	},
	"block_5_1": {
		"anchor": Vector3(549.0, 6.0, 149.0),
		"street_1": [Vector3(525.0, 6.0, 145.0), Vector3(555.0, 24.0, 152.0), 54.0],
		"street_2": [Vector3(570.0, 6.0, 178.0), Vector3(548.0, 22.0, 146.0), 54.0],
		"closeup":  [Vector3(542.0, 16.0, 164.0), Vector3(554.0, 18.0, 148.0), 34.0],
		"oblique":  [Vector3(495.0, 65.0, 110.0), Vector3(550.0, 28.0, 150.0), 48.0],
	},
}

func _initialize():
	call_deferred("run_qa")

func _default_shots_for(block_name: String) -> Dictionary:
	var parts := block_name.split("_")
	var bx := float(parts[1]) * 100.0 + 50.0 if parts.size() >= 3 else 0.0
	var bz := float(parts[2]) * 100.0 + 50.0 if parts.size() >= 3 else 0.0
	var c := Vector3(bx, 22.0, bz)
	var r1 := D.nearest_road(Vector3(bx - 38.0, 0.0, bz - 22.0)) + Vector3(0.0, 5.2, 0.0)
	var r2 := D.nearest_road(Vector3(bx + 36.0, 0.0, bz + 26.0)) + Vector3(0.0, 5.2, 0.0)
	return {
		"anchor": r1,
		"street_1": [r1, c, 54.0],
		"street_2": [r2, c, 54.0],
		"closeup":  [r1 + Vector3(0.0, 10.0, 0.0), c + Vector3(0.0, -4.0, 0.0), 34.0],
		"oblique":  [Vector3(bx - 62.0, 64.0, bz - 62.0), c, 48.0],
	}

func run_qa():
	if DisplayServer.get_name() == "headless":
		push_error("qa_block_shots.gd requires rendering (do not pass --headless)")
		quit(1)
		return

	var block_name := "block_5_2"
	var out_sub := "qa_v3"
	var args := OS.get_cmdline_user_args()
	var i := 0
	while i < args.size():
		if args[i] == "--out" and i + 1 < args.size():
			out_sub = args[i + 1]
			i += 2
		elif args[i].begins_with("block_"):
			block_name = args[i]
			i += 1
		else:
			i += 1

	var root_win := root
	root_win.size = Vector2i(1280, 720)

	var out_dir := ProjectSettings.globalize_path("res://captures/facade_review/%s/%s" % [block_name, out_sub])
	DirAccess.make_dir_recursive_absolute(out_dir)

	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)
	root_win.add_child(world)

	var env_node: WorldEnvironment = world.find_children("*", "WorldEnvironment", true, false)[0]
	var sun: DirectionalLight3D = world.find_children("*", "DirectionalLight3D", true, false)[0]

	var render = RenderModesScript.new()
	render.name = "RenderModes"
	world.add_child(render)
	render.setup([world] as Array[Node], env_node, sun)
	render.set_mode("pbr")

	# Visually isolate the target block: mute all neighboring block_* nodes to matte cool-slate clay
	var ghost_mat := StandardMaterial3D.new()
	ghost_mat.albedo_color = Color(0.32, 0.36, 0.44, 1.0)
	ghost_mat.roughness = 0.96
	ghost_mat.metallic = 0.0
	for child in blocks.get_children():
		if child.name.begins_with("block_") and child.name != block_name:
			for mi in child.find_children("*", "MeshInstance3D", true, false):
				(mi as MeshInstance3D).material_override = ghost_mat

	var preset: Dictionary = BLOCK_QA_SHOTS.get(block_name, _default_shots_for(block_name))
	var anchor := Node3D.new()
	anchor.position = preset["anchor"]
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.near = 0.25
	cam.far = 2200.0
	world.add_child(cam)
	cam.current = true

	var schedule := [
		["day_street_1",     14.5, preset["street_1"]],
		["day_street_2",     14.5, preset["street_2"]],
		["closeup_material", 14.5, preset["closeup"]],
		["oblique_overview", 14.5, preset["oblique"]],
		["night_street_1",   21.5, preset["street_1"]],
		["night_street_2",   21.5, preset["street_2"]],
	]

	var last_hour := -1.0
	for item in schedule:
		var shot_name: String = item[0]
		var hr: float = float(item[1])
		var pose: Array = item[2]
		if absf(hr - last_hour) > 0.01:
			render.hour = hr
			render._update_time()
			render._update_lamps()
			last_hour = hr
			for _f in 20:
				await process_frame

		cam.fov = float(pose[2])
		cam.position = pose[0]
		cam.look_at(pose[1], Vector3.UP)
		for _w in 12:
			await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		var out_p := "%s/%s.png" % [out_dir, shot_name]
		img.save_png(out_p)
		print("QA_SHOT_SAVED ", out_p)

	print("QA_COMPLETE ", block_name, " -> ", out_dir)
	quit()
