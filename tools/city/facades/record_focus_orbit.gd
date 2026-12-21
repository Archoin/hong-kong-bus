extends SceneTree
# Focused Orbit Recorder for 22.284737, 114.150269 retaining wall + staircase + plaza.
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . \
#     --script tools/city/facades/record_focus_orbit.gd -- block_-1_1 [--out <frames dir name>] [--hide-block block_-2_1]
#     [--ground-radius N]  ground tiles around the focus tile, in tiles (default 2 = 5 x 5)
#     [--legacy-ground]    old per-block csdi_roads OBJs instead of assets/city/ground/

const D = preload("res://scripts/district.gd")
const RenderModesScript = preload("res://scripts/render_modes.gd")
const TerrainOverrideHelper = preload("res://tools/city/facades/terrain_override_helper.gd")

func _initialize():
	call_deferred("run_record")

func run_record():
	if DisplayServer.get_name() == "headless":
		push_error("record_focus_orbit.gd requires rendering (do not pass --headless)")
		quit(1)
		return

	var block_name := "block_-1_1"
	var out_name := "focus_22_284737_frames"
	var extra_hidden: Array[String] = []
	var ground_radius := 2
	var legacy_ground := false
	var ua := OS.get_cmdline_user_args()
	var ai := 0
	while ai < ua.size():
		if ua[ai] == "--out" and ai + 1 < ua.size():
			out_name = ua[ai + 1]
			ai += 2
		elif ua[ai] == "--hide-block" and ai + 1 < ua.size():
			extra_hidden.append(ua[ai + 1])
			ai += 2
		elif ua[ai] == "--ground-radius" and ai + 1 < ua.size():
			ground_radius = maxi(0, int(ua[ai + 1]))
			ai += 2
		elif ua[ai] == "--legacy-ground":
			legacy_ground = true
			ai += 1
		else:
			if ua[ai].begins_with("block_"):
				block_name = ua[ai]
			ai += 1

	var root_win := root
	root_win.size = Vector2i(1280, 720)

	var frames_dir := ProjectSettings.globalize_path("res://captures/render_experiment/%s/%s" % [block_name, out_name])
	DirAccess.make_dir_recursive_absolute(frames_dir)

	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)

	if legacy_ground:
		var csdi_p := "res://assets/city/csdi_roads/%s_csdi_roads.obj" % block_name
		var mesh_res = load(csdi_p)
		if mesh_res == null:
			push_error("Missing CSDI road mesh: %s" % csdi_p)
			quit(1)
			return
		var mi_csdi := MeshInstance3D.new()
		mi_csdi.name = "CSDI_Roads_Overlay"
		mi_csdi.mesh = mesh_res
		world.add_child(mi_csdi)

	root_win.add_child(world)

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

	# Mute DEM terrain to cool-grey clay & hide legacy surface/retaining polygons
	var terrain_clay := StandardMaterial3D.new()
	terrain_clay.albedo_color = Color(0.26, 0.28, 0.32, 1.0)
	terrain_clay.roughness = 0.96
	terrain_clay.metallic = 0.0
	for mi in world.find_children("*", "MeshInstance3D", true, false):
		var nm := str(mi.name)
		var nml := nm.to_lower()
		if "terrain" in nml or "ground" in nml or "hill" in nml:
			(mi as MeshInstance3D).material_override = terrain_clay
		elif nm.begins_with("Surface_") or nm.begins_with("RetainingWalls") or nm.begins_with("Detail_"):
			if mi.name != "CSDI_Roads_Overlay":
				mi.visible = false
	for mmi in world.find_children("*", "MultiMeshInstance3D", true, false):
		var mnm := str(mmi.name)
		if mnm.begins_with("Detail_") or mnm.begins_with("Surface_"):
			mmi.visible = false
	var rw := world.get_node_or_null("RetainingWalls")
	if rw != null:
		rw.visible = false
	if legacy_ground:
		TerrainOverrideHelper.apply_survey_ground(world, block_name)
	else:
		TerrainOverrideHelper.apply_survey_ground_tiles(world, block_name, ground_radius)

	# Hide target block buildings; mute neighboring blocks
	var ghost_mat := StandardMaterial3D.new()
	ghost_mat.albedo_color = Color(0.32, 0.36, 0.44, 1.0)
	ghost_mat.roughness = 0.96
	ghost_mat.metallic = 0.0
	for child in blocks.get_children():
		if child.name == block_name or str(child.name) in extra_hidden:
			child.visible = false
		elif child.name.begins_with("block_"):
			for mi in child.find_children("*", "MeshInstance3D", true, false):
				(mi as MeshInstance3D).material_override = ghost_mat

	var anchor := Node3D.new()
	anchor.position = Vector3(-107.3, 9.2, 131.1)
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.near = 0.2
	cam.far = 1600.0
	world.add_child(cam)
	cam.current = true

	for _f in 16:
		await process_frame

	# Center of the retaining wall / staircase at 22.284737
	var target := Vector3(-107.3, 9.2, 131.1)
	var sv_pos := Vector3(-126.80, 10.06, 118.33)
	var sv_look := Vector3(-107.3, 10.06, 127.0)
	var fidx := 0

	# Segment 1 (150 frames / 5 s): Start at exact Street View pose, then sweep across the front
	# of the retaining wall & staircase at street level.
	var n1 := 150
	for k in n1:
		var t := float(k) / float(n1 - 1)
		var u := clampf((t - 0.10) / 0.90, 0.0, 1.0)
		var ease_u := u * u * (3.0 - 2.0 * u)
		var ang: float = lerpf(atan2(sv_pos.z - target.z, sv_pos.x - target.x), -0.95, ease_u)
		var rad: float = lerpf(sv_pos.distance_to(Vector3(target.x, sv_pos.y, target.z)), 22.0, ease_u)
		var cx: float = target.x + cos(ang) * rad
		var cz: float = target.z + sin(ang) * rad
		var cy: float = lerpf(sv_pos.y, 10.5, ease_u)
		var look: Vector3 = sv_look.lerp(target, ease_u)
		cam.fov = lerpf(65.0, 56.0, ease_u)
		cam.position = Vector3(cx, cy, cz)
		cam.look_at(look, Vector3.UP)
		await process_frame
		RenderingServer.force_draw(false)
		root_win.get_texture().get_image().save_jpg("%s/frame_%04d.jpg" % [frames_dir, fidx], 0.90)
		fidx += 1

	# Segment 2 (120 frames / 4 s): Close-up glide along the staircase face & base intersection
	var n2 := 120
	for k in n2:
		var t := float(k) / float(n2 - 1)
		var e := t * t * (3.0 - 2.0 * t)
		var cx: float = lerpf(-94.0, -118.0, e)
		var cz: float = lerpf(115.0, 117.5, e)
		var cy: float = lerpf(8.8, 12.8, e)
		var look := Vector3(lerpf(-99.0, -114.0, e), lerpf(8.4, 9.8, e), 131.1)
		cam.fov = 52.0
		cam.position = Vector3(cx, cy, cz)
		cam.look_at(look, Vector3.UP)
		await process_frame
		RenderingServer.force_draw(false)
		root_win.get_texture().get_image().save_jpg("%s/frame_%04d.jpg" % [frames_dir, fidx], 0.90)
		fidx += 1

	# Segment 3 (90 frames / 3 s): Elevated 3/4 oblique pass showing retaining wall + upper terrace + DEM seam
	var n3 := 90
	for k in n3:
		var t := float(k) / float(n3 - 1)
		var ang: float = lerpf(-1.15, -2.55, t)
		var rad := 34.0
		var cx := target.x + cos(ang) * rad
		var cz := target.z + sin(ang) * rad
		cam.fov = 52.0
		cam.position = Vector3(cx, 28.0, cz)
		cam.look_at(Vector3(target.x, 8.8, target.z + 2.0), Vector3.UP)
		await process_frame
		RenderingServer.force_draw(false)
		root_win.get_texture().get_image().save_jpg("%s/frame_%04d.jpg" % [frames_dir, fidx], 0.90)
		fidx += 1

	print("FOCUS_ORBIT_COMPLETE block=%s frames=%d dir=%s" % [block_name, fidx, frames_dir])
	quit()
