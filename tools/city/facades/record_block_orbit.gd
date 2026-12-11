extends SceneTree
# Records a smooth 30 fps 1280x720 360-degree showcase video around block_-1_-2
# in live Godot 4.6 Forward+ (Prebaked VoxelGI + ReflectionProbes + Direction C Tilt-Shift):
#   - 0:00–0:09 (270f): Daytime 360° street-canyon perimeter orbit (all 4 streets)
#   - 0:09–0:18 (270f): Nighttime 360° street-canyon perimeter orbit (neon + VoxelGI bounce)
#   - 0:18–0:25 (210f): Elevated 28° telephoto Tilt-Shift miniature diorama sweep (Day -> Night)
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/record_block_orbit.gd -- block_-1_-2

const RenderModesScript = preload("res://scripts/render_modes.gd")

func _initialize():
	call_deferred("run_record")

func _catmull_rom(p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3, t: float) -> Vector3:
	var t2 := t * t
	var t3 := t2 * t
	return 0.5 * (
		(2.0 * p1)
		+ (-p0 + p2) * t
		+ (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
		+ (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
	)

func _sample_closed_loop(pts: Array[Vector3], u: float) -> Vector3:
	var n := pts.size()
	var s := fposmod(u, 1.0) * float(n)
	var i1 := int(floorf(s)) % n
	var t := s - floorf(s)
	var i0 := (i1 - 1 + n) % n
	var i2 := (i1 + 1) % n
	var i3 := (i1 + 2) % n
	return _catmull_rom(pts[i0], pts[i1], pts[i2], pts[i3], t)

func _smooth_target(cam_pos: Vector3) -> Vector3:
	# Aim slightly inside the nearest outer facade of block_-1_-2 so the whole facade stays framed
	var center := Vector3(-54.0, 17.0, -152.0)
	var toward := (center - cam_pos)
	toward.y = 0.0
	var d := toward.length()
	var dir := toward.normalized() if d > 0.1 else Vector3.FORWARD
	var look_pt := cam_pos + dir * minf(d, 34.0)
	look_pt.y = 17.5
	return look_pt

func run_record():
	if DisplayServer.get_name() == "headless":
		push_error("Video recording requires GPU rendering (do not pass --headless)")
		quit(1)
		return

	var block_name := "block_-1_-2"
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("block_"):
			block_name = arg

	var root_win := root
	root_win.size = Vector2i(1280, 720)

	var frames_dir := ProjectSettings.globalize_path("res://captures/render_experiment/%s/orbit_frames" % block_name)
	DirAccess.make_dir_recursive_absolute(frames_dir)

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
	render.set_tilt_shift(true)
	render.set_mode("pbr")

	var anchor := Node3D.new()
	anchor.position = Vector3(-52, 4, -150)
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.near = 0.25
	cam.far = 2200.0
	cam.fov = 58.0
	world.add_child(cam)
	cam.current = true
	render.attach_camera(cam)

	# Verified clear street-corridor loop around all 4 perimeter streets of block_-1_-2
	# (y = 7.8m glides cleanly at double-decker bus top deck height under the Connaught Rd flyover)
	var street_loop: Array[Vector3] = [
		Vector3(-103.5, 7.8, -130.0), # SW corner (Morrison / Des Voeux)
		Vector3(-74.0,  7.8, -121.0), # Des Voeux Rd Central W
		Vector3(-44.0,  7.8, -112.0), # Des Voeux Rd Central E (Victoria Harbour Tower)
		Vector3(-14.5,  7.8, -106.0), # SE corner (Des Voeux / Cleverly)
		Vector3(-12.0,  7.8, -126.0), # Cleverly St S
		Vector3(-8.0,   7.8, -142.0), # Cleverly St Mid
		Vector3(-3.5,   7.8, -158.0), # Cleverly St N
		Vector3(1.5,    7.8, -178.0), # NE corner approach
		Vector3(-16.0,  7.8, -193.0), # Connaught Rd Central E
		Vector3(-54.0,  7.8, -197.0), # Connaught Rd Central Mid
		Vector3(-93.0,  7.8, -193.0), # NW corner (Connaught / Morrison)
		Vector3(-97.5,  7.8, -172.0), # Morrison St N
		Vector3(-102.0, 7.8, -152.0), # Morrison St Mid
	]

	var frame_idx := 0
	var t_start := Time.get_ticks_msec()

	# Helper to settle lighting & probes when jumping between Day and Night
	var settle_time := func(h: float):
		render.hour = h
		render._update_time()
		render._update_lamps()
		for _w in 24:
			await process_frame

	# --- Segment 1: Daytime 360° Street-Canyon Orbit (270 frames = 9.0 s @ 30fps) ---
	cam.fov = 58.0
	await settle_time.call(14.5)
	var n_street := 270
	for i in n_street:
		var u := float(i) / float(n_street)
		var pos := _sample_closed_loop(street_loop, u)
		var tgt := _smooth_target(pos)
		cam.position = pos
		cam.look_at(tgt, Vector3.UP)
		render.update_tilt_shift(pos.distance_to(tgt), false)
		await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, frame_idx], 0.94)
		frame_idx += 1
	print("SEG1_DONE day_street frames=", frame_idx, " elapsed_ms=", Time.get_ticks_msec() - t_start)

	# --- Segment 2: Nighttime 360° Street-Canyon Orbit (270 frames = 9.0 s @ 30fps) ---
	await settle_time.call(21.5)
	for i in n_street:
		var u := float(i) / float(n_street)
		var pos := _sample_closed_loop(street_loop, u)
		var tgt := _smooth_target(pos)
		cam.position = pos
		cam.look_at(tgt, Vector3.UP)
		render.update_tilt_shift(pos.distance_to(tgt), false)
		await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, frame_idx], 0.94)
		frame_idx += 1
	print("SEG2_DONE night_street frames=", frame_idx, " elapsed_ms=", Time.get_ticks_msec() - t_start)

	# --- Segment 3: Elevated Telephoto Miniature Diorama Sweep (210 frames = 7.0 s @ 30fps) ---
	# Sweeps smoothly 140° across the open northern waterfront arc (NE -> N -> NW), Day then Night
	cam.fov = 28.0
	var dio_center := Vector3(-56.0, 18.0, -148.0)
	var dio_r := 146.0
	var n_dio := 105

	# 3A: Daytime Diorama Sweep (NE -> NW)
	await settle_time.call(14.5)
	for i in n_dio:
		var frac := float(i) / float(n_dio - 1)
		var ang := deg_to_rad(lerpf(-42.0, -138.0, frac))
		var pos := Vector3(dio_center.x + cos(ang) * dio_r, lerpf(100.0, 84.0, frac), dio_center.z + sin(ang) * dio_r)
		cam.position = pos
		cam.look_at(dio_center, Vector3.UP)
		render.update_tilt_shift(pos.distance_to(dio_center), true)
		await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, frame_idx], 0.94)
		frame_idx += 1

	# 3B: Nighttime Diorama Sweep (NW -> NE return)
	await settle_time.call(21.5)
	for i in n_dio:
		var frac := float(i) / float(n_dio - 1)
		var ang := deg_to_rad(lerpf(-138.0, -42.0, frac))
		var pos := Vector3(dio_center.x + cos(ang) * dio_r, lerpf(84.0, 100.0, frac), dio_center.z + sin(ang) * dio_r)
		cam.position = pos
		cam.look_at(dio_center, Vector3.UP)
		render.update_tilt_shift(pos.distance_to(dio_center), true)
		await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, frame_idx], 0.94)
		frame_idx += 1

	print("ORBIT_RECORD_COMPLETE frames=", frame_idx, " total_ms=", Time.get_ticks_msec() - t_start)
	quit()
