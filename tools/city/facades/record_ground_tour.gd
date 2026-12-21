extends SceneTree
# Stage 1 ground review recorder: one tile, a high orbit then an overhead turn, 30 fps, 1280x720.
# The camera stays above the tallest existing building so both modes share one path.
# Loads the per-tile ground (assets/city/ground) around the tile, as the previews do.
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/record_ground_tour.gd -- \
#     block_17_12 --y 12.5 [--buildings] [--out <frames dir name>] [--ground-radius N]
#   --y          ground height at the tile centre (camera target), from the ground facts
#   --buildings  keep the existing building blocks (assets/city/blocks, built before stage 1);
#                without it every building block is hidden, so only the ground shows
# Frames: captures/ground_checks/tours/<out>/frame_%04d.jpg

const RenderModesScript = preload("res://scripts/render_modes.gd")
const TerrainOverrideHelper = preload("res://tools/city/facades/terrain_override_helper.gd")

func _initialize():
	call_deferred("run_record")

func run_record():
	if DisplayServer.get_name() == "headless":
		push_error("record_ground_tour.gd requires rendering (do not pass --headless)")
		quit(1)
		return
	var tile := ""
	var cy := 0.0
	var buildings := false
	var out_name := ""
	var ground_radius := 1
	var ua := OS.get_cmdline_user_args()
	var ai := 0
	while ai < ua.size():
		var a: String = ua[ai]
		if a == "--y" and ai + 1 < ua.size():
			cy = float(ua[ai + 1]); ai += 2
		elif a == "--out" and ai + 1 < ua.size():
			out_name = ua[ai + 1]; ai += 2
		elif a == "--ground-radius" and ai + 1 < ua.size():
			ground_radius = maxi(0, int(ua[ai + 1])); ai += 2
		elif a == "--buildings":
			buildings = true; ai += 1
		else:
			if a.begins_with("block_"):
				tile = a
			ai += 1
	if tile == "":
		push_error("give a tile name, e.g. block_17_12")
		quit(1)
		return
	if out_name == "":
		out_name = "%s_%s" % [tile, "buildings" if buildings else "ground"]
	var ij := TerrainOverrideHelper.tile_ij(tile)
	var centre := Vector3(ij.x * 100.0 + 50.0, cy, ij.y * 100.0 + 50.0)

	root.size = Vector2i(1280, 720)
	var frames_dir := ProjectSettings.globalize_path("res://captures/ground_checks/tours/%s" % out_name)
	DirAccess.make_dir_recursive_absolute(frames_dir)

	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)
	root.add_child(world)

	var env_node: WorldEnvironment = world.find_children("*", "WorldEnvironment", true, false)[0]
	var sun: DirectionalLight3D = world.find_children("*", "DirectionalLight3D", true, false)[0]
	var render = RenderModesScript.new()
	render.name = "RenderModes"
	world.add_child(render)
	render.setup([world] as Array[Node], env_node, sun)
	render.set_mode("pbr")
	render.hour = 14.5
	render._update_time()
	render._update_lamps()

	# Legacy terrain muted to clay and legacy surfaces hidden, as in the other previews.
	var terrain_clay := StandardMaterial3D.new()
	terrain_clay.albedo_color = Color(0.26, 0.28, 0.32, 1.0)
	terrain_clay.roughness = 0.96
	for mi in world.find_children("*", "MeshInstance3D", true, false):
		var nm := str(mi.name)
		var nml := nm.to_lower()
		if "terrain" in nml or "ground" in nml or "hill" in nml:
			(mi as MeshInstance3D).material_override = terrain_clay
		elif nm.begins_with("Surface_") or nm.begins_with("RetainingWalls") or nm.begins_with("Detail_"):
			mi.visible = false
	for mmi in world.find_children("*", "MultiMeshInstance3D", true, false):
		var mnm := str(mmi.name)
		if mnm.begins_with("Detail_") or mnm.begins_with("Surface_"):
			mmi.visible = false
	var rw := world.get_node_or_null("RetainingWalls")
	if rw != null:
		rw.visible = false
	TerrainOverrideHelper.apply_survey_ground_tiles(world, tile, ground_radius)

	# Camera clearance: the tallest existing building in the 3 x 3 tiles (measured in both modes, so the
	# ground-only and with-buildings videos use the same camera path).
	var top := cy
	for child in blocks.get_children():
		var bij := TerrainOverrideHelper.tile_ij(str(child.name)) if str(child.name).begins_with("block_") else Vector2i(1 << 20, 0)
		if absi(bij.x - ij.x) <= 1 and absi(bij.y - ij.y) <= 1:
			for mi in child.find_children("*", "MeshInstance3D", true, false):
				var bb: AABB = (mi as MeshInstance3D).global_transform * (mi as MeshInstance3D).get_aabb()
				top = maxf(top, bb.end.y)
	var high_y := maxf(cy + 70.0, top + 35.0)
	var over_y := maxf(cy + 90.0, top + 20.0)
	print("GROUND_TOUR tile=%s ground_y=%.1f building_top=%.1f high_y=%.1f over_y=%.1f" % [tile, cy, top, high_y, over_y])

	if not buildings:
		for child in blocks.get_children():
			if str(child.name).begins_with("block_"):
				child.visible = false

	var anchor := Node3D.new()
	anchor.position = centre
	world.add_child(anchor)
	render.player_anchor = anchor
	var cam := Camera3D.new()
	cam.near = 0.2
	cam.far = 2000.0
	cam.fov = 60.0
	world.add_child(cam)
	cam.current = true
	for _f in 20:
		await process_frame

	var fidx := 0
	# High orbit: the tile and its neighbours' edges, 8 s, one full turn, above the tallest building.
	var rad := maxf(110.0, (high_y - cy) * 1.1)
	for f in 240:
		var ang := TAU * float(f) / 240.0 + 0.6
		cam.position = Vector3(centre.x + cos(ang) * rad, high_y, centre.z + sin(ang) * rad)
		cam.look_at(centre, Vector3.UP)
		await process_frame
		await process_frame
		root.get_texture().get_image().save_jpg("%s/frame_%04d.jpg" % [frames_dir, fidx], 0.9)
		fidx += 1
	# Overhead: looking almost straight down on the tile, turning a quarter, 6 s.
	for f in 180:
		var ang := 0.5 * PI * float(f) / 180.0
		var fwd := Vector3(cos(ang), 0.0, sin(ang))
		cam.position = Vector3(centre.x, over_y, centre.z) - fwd * ((over_y - cy) * 0.25)
		cam.look_at(centre, fwd)
		await process_frame
		await process_frame
		root.get_texture().get_image().save_jpg("%s/frame_%04d.jpg" % [frames_dir, fidx], 0.9)
		fidx += 1
	print("GROUND_TOUR_COMPLETE tile=%s buildings=%s frames=%d dir=%s" % [tile, buildings, fidx, frames_dir])
	quit(0)
