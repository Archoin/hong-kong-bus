extends SceneTree
# Streets-Only CSDI Orbit Video & Steep-Slope Diagnostic Shot Recorder
#
# Renders block_-1_1's official CSDI Carriageway + Footway + Kerb mesh with:
#   - ALL buildings inside block_-1_1 HIDDEN
#   - Neighboring blocks muted to matte cool-slate clay
#   - Base greenland Terrain overridden with clean matte cool-grey clay (NO grass!)
#   - Zero noisy pavement textures
#
# Outputs:
#   - captures/facade_review/<block>/streets_only_preview/steep_*.png (4 high-risk shots)
#   - captures/render_experiment/<block>/streets_orbit_frames/frame_*.jpg
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . \
#     --script tools/city/facades/record_csdi_streets_orbit.gd -- block_-1_1

const D = preload("res://scripts/district.gd")
const RenderModesScript = preload("res://scripts/render_modes.gd")

func _initialize():
	call_deferred("run_record")

func run_record():
	if DisplayServer.get_name() == "headless":
		push_error("record_csdi_streets_orbit.gd requires rendering (do not pass --headless)")
		quit(1)
		return

	var block_name := "block_-1_1"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("block_"):
			block_name = a

	var root_win := root
	root_win.size = Vector2i(1280, 720)

	var shots_dir := ProjectSettings.globalize_path("res://captures/facade_review/%s/streets_only_preview" % block_name)
	var frames_dir := ProjectSettings.globalize_path("res://captures/render_experiment/%s/streets_orbit_frames" % block_name)
	DirAccess.make_dir_recursive_absolute(shots_dir)
	DirAccess.make_dir_recursive_absolute(frames_dir)

	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)

	var csdi_p := "res://assets/city/csdi_roads/%s_csdi_roads.obj" % block_name
	var mesh_res = load(csdi_p)
	if mesh_res != null:
		var mi := MeshInstance3D.new()
		mi.name = "CSDI_Roads_Overlay"
		mi.mesh = mesh_res
		world.add_child(mi)
		print("LOADED_CSDI_ROADS ", csdi_p)
	else:
		push_error("Missing CSDI road mesh: %s" % csdi_p)
		quit(1)
		return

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

	# Override ugly greenland Terrain with clean matte cool-grey clay
	var terrain_clay := StandardMaterial3D.new()
	terrain_clay.albedo_color = Color(0.26, 0.28, 0.32, 1.0)
	terrain_clay.roughness = 0.96
	terrain_clay.metallic = 0.0
	for mi in world.find_children("*", "MeshInstance3D", true, false):
		var nm := str(mi.name).to_lower()
		if "terrain" in nm or "ground" in nm or "hill" in nm:
			(mi as MeshInstance3D).material_override = terrain_clay

	# Hide target block buildings; mute neighbor blocks
	var ghost_mat := StandardMaterial3D.new()
	ghost_mat.albedo_color = Color(0.32, 0.36, 0.44, 1.0)
	ghost_mat.roughness = 0.96
	ghost_mat.metallic = 0.0
	for child in blocks.get_children():
		if child.name == block_name:
			child.visible = false
		elif child.name.begins_with("block_"):
			for mi in child.find_children("*", "MeshInstance3D", true, false):
				(mi as MeshInstance3D).material_override = ghost_mat

	var anchor := Node3D.new()
	anchor.position = Vector3(-50.0, 20.0, 150.0)
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.near = 0.25
	cam.far = 2200.0
	world.add_child(cam)
	cam.current = true

	for _f in 16:
		await process_frame

	# 1) 4 Steep-slope / high-risk diagnostic screenshots
	var diag := [
		["steep_shing_wong_slope", Vector3(22.0, 0.0, 185.0), 3.0, Vector3(-12.0, 18.0, 138.0), 62.0],
		["steep_hollywood_crest",  Vector3(-92.0, 0.0, 205.0), 3.5, Vector3(0.0, 32.0, 206.0), 60.0],
		["curve_seam_low",         Vector3(-25.0, 0.0, 138.0), 2.2, Vector3(-62.0, 5.2, 130.0), 60.0],
		["oblique_streets_overview", Vector3(-115.0, 0.0, 245.0), 68.0, Vector3(-48.0, 16.0, 152.0), 54.0],
	]
	for d in diag:
		var p_xz: Vector3 = d[1]
		var gy := float(D.drive_height(p_xz))
		cam.fov = float(d[4])
		cam.position = Vector3(p_xz.x, gy + float(d[2]), p_xz.z)
		cam.look_at(d[3], Vector3.UP)
		for _w in 8:
			await process_frame
		RenderingServer.force_draw(false)
		var out_p := "%s/%s.png" % [shots_dir, d[0]]
		root_win.get_texture().get_image().save_png(out_p)
		print("STEEP_SHOT_SAVED ", out_p)

	# 2) Smooth orbit MP4 frames (30 fps: 360 low street/hillside orbit + 180 elevated overview = 540 frames / 18 s)
	var cx := -50.0
	var cz := 152.0
	var fidx := 0

	var n_low := 360
	for k in n_low:
		var t := float(k) / float(n_low)
		var ang := t * TAU
		var r := 76.0
		var x := cx + cos(ang) * r
		var z := cz + sin(ang) * r
		var gy := float(D.drive_height(Vector3(x, 0.0, z)))
		cam.fov = 58.0
		cam.position = Vector3(x, gy + 16.0, z)
		cam.look_at(Vector3(cx, 18.0, cz), Vector3.UP)
		await process_frame
		RenderingServer.force_draw(false)
		root_win.get_texture().get_image().save_jpg("%s/frame_%04d.jpg" % [frames_dir, fidx], 0.88)
		fidx += 1

	var n_top := 180
	for k in n_top:
		var t := float(k) / float(n_top)
		var ang := t * TAU
		var r := 98.0
		var x := cx + cos(ang) * r
		var z := cz + sin(ang) * r
		cam.fov = 52.0
		cam.position = Vector3(x, 118.0, z)
		cam.look_at(Vector3(cx, 16.0, cz), Vector3.UP)
		await process_frame
		RenderingServer.force_draw(false)
		root_win.get_texture().get_image().save_jpg("%s/frame_%04d.jpg" % [frames_dir, fidx], 0.88)
		fidx += 1

	print("STREETS_ORBIT_COMPLETE block=%s frames=%d" % [block_name, fidx])
	quit()
