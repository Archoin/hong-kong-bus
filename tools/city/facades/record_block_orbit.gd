extends SceneTree
# Clean, calm, geometry-driven block review recorder (30 fps, 1280x720, Godot 4.6 Forward+):
#   - Segment 1 (Day 14:30):   Calm street-level tour of EVERY street-facing side (~14 m/s, 5-6 s/street)
#                              using natural forward-oblique framing (never jammed into a wall, never whip-panning)
#   - Segment 2 (Night 21:30): Same calm street-level tour at night (shopfronts, signboards, VoxelGI bounce)
#   - Segment 3 (Top-Down 360°): Calm, razor-sharp 360° top-down orbit (8 s Day + 6 s Night, unblurred)
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/record_block_orbit.gd -- block_0_-2
#   bash tools/city/facades/encode_orbits.sh block_0_-2

const RenderModesScript = preload("res://scripts/render_modes.gd")

const TARGET_SPEED_MPS := 14.0     # Gentle HK bus / street inspection speed (~50 km/h)
const MIN_PASS_FRAMES := 135       # >= 4.5 s per street side
const MAX_PASS_FRAMES := 210       # <= 7.0 s per street side
const DIO_DAY_FRAMES := 240        # 8.0 s full 360° Day top-down (45 deg/s)
const DIO_NIGHT_FRAMES := 180      # 6.0 s full 360° Night top-down (60 deg/s)

# All street polylines are traced directly from contiguous `assets/map_data/district.json` road graph edges
# at true street level (road_y + 2.8 m). Camera aims forward-obliquely into `block_center` so every pass
# naturally frames sidewalk + ground-floor storefronts + upper facades with zero whip-panning.
const BLOCK_ORBIT_PRESETS := {
	"block_0_-2": {
		"block_center": Vector3(46.0, 24.0, -123.0),
		"dio_r": 92.0,
		"dio_h": 245.0,
		"passes": [
			{
				"label": "Connaught Rd Central (N)",
				"look_up": 9.5, "fwd": 26.0, "inward": 22.0,
				"pts": [
					Vector3(-12.0, 6.6, -184.0), Vector3(6.0, 6.8, -173.0),
					Vector3(28.0, 6.9, -165.0), Vector3(52.0, 6.8, -158.0),
					Vector3(76.0, 6.7, -152.0), Vector3(98.0, 6.8, -148.0),
				],
			},
			{
				"label": "Des Voeux Rd Central (S)",
				"look_up": 8.5, "fwd": 26.0, "inward": 20.0,
				"pts": [
					Vector3(108.0, 6.5, -66.0), Vector3(84.0, 6.6, -75.0),
					Vector3(58.0, 6.4, -81.0), Vector3(32.0, 6.4, -90.0),
					Vector3(6.0, 6.3, -97.0), Vector3(-16.0, 6.3, -102.0),
				],
			},
			{
				"label": "Cleverly St (W)",
				"look_up": 9.0, "fwd": 24.0, "inward": 18.0,
				"pts": [
					Vector3(-27.3, 6.0, -74.5), Vector3(-22.4, 6.3, -93.6),
					Vector3(-15.9, 6.4, -112.1), Vector3(-10.9, 6.5, -131.2),
					Vector3(-5.7, 6.8, -150.3), Vector3(-0.2, 6.9, -169.3),
				],
			},
		],
	},
	"block_-2_-3": {
		"block_center": Vector3(-173.0, 22.0, -234.0),
		"dio_r": 78.0,
		"dio_h": 235.0,
		"passes": [
			{
				"label": "Connaught Rd West (N street level, clear of flyover)",
				"look_up": 10.0, "fwd": 22.0, "inward": 22.0,
				"pts": [
					Vector3(-232.0, 6.3, -258.0), Vector3(-213.0, 5.6, -256.0),
					Vector3(-189.0, 5.1, -252.0), Vector3(-164.2, 5.9, -248.0),
					Vector3(-139.1, 6.4, -244.0),
				],
			},
			{
				"label": "Harbour / Chung King Rd (N/W street level)",
				"look_up": 7.5, "fwd": 20.0, "inward": 24.0,
				"pts": [
					Vector3(-126.0, 6.5, -276.0), Vector3(-152.0, 6.5, -288.0),
					Vector3(-184.0, 6.5, -282.0), Vector3(-211.7, 6.2, -270.3),
					Vector3(-202.7, 5.5, -254.1),
				],
			},
			{
				"label": "New Market St (S street level)",
				"look_up": 10.0, "fwd": 20.0, "inward": 20.0,
				"pts": [
					Vector3(-162.1, 6.2, -168.1), Vector3(-175.8, 6.1, -173.3),
					Vector3(-189.5, 6.0, -178.5), Vector3(-206.0, 6.0, -184.0),
				],
			},
		],
	},
	"block_-2_2": {
		"block_center": Vector3(-144.0, 52.0, 238.0),
		"dio_r": 90.0,
		"dio_h": 255.0,
		"passes": [
			{
				"label": "Bridges St (S/W street level)",
				"look_up": 8.0, "fwd": 26.0, "inward": 16.0,
				"pts": [
					Vector3(-231.5, 42.2, 195.5), Vector3(-216.0, 42.6, 211.0),
					Vector3(-202.0, 43.6, 224.0), Vector3(-198.0, 44.2, 242.0),
					Vector3(-173.0, 45.2, 246.5), Vector3(-148.0, 46.0, 246.8),
					Vector3(-120.5, 46.5, 246.8), Vector3(-96.0, 47.4, 249.0),
				],
			},
			{
				"label": "Hollywood Rd (N street level looking uphill)",
				"look_up": 12.0, "fwd": 24.0, "inward": 24.0,
				"pts": [
					Vector3(-156.9, 25.5, 173.1), Vector3(-141.7, 26.0, 180.3),
					Vector3(-122.7, 26.8, 190.9), Vector3(-97.3, 28.2, 202.1),
					Vector3(-76.0, 29.5, 203.9),
				],
			},
		],
	},
	"block_5_1": {
		"block_center": Vector3(552.0, 32.0, 173.0),
		"dio_r": 95.0,
		"dio_h": 255.0,
		"passes": [
			{
				"label": "Connaught Rd Central (E/NE street level)",
				"look_up": 12.0, "fwd": 28.0, "inward": 22.0,
				"pts": [
					Vector3(508.4, 6.6, 99.8), Vector3(525.8, 6.7, 119.9),
					Vector3(539.6, 6.6, 142.8), Vector3(556.2, 6.6, 163.8),
					Vector3(571.1, 6.6, 185.9), Vector3(588.7, 6.6, 205.7),
				],
			},
			{
				"label": "Des Voeux Rd Central (W/SW street level)",
				"look_up": 10.5, "fwd": 28.0, "inward": 18.0,
				"pts": [
					Vector3(448.1, 6.2, 151.4), Vector3(462.8, 6.3, 170.7),
					Vector3(476.9, 6.3, 189.5), Vector3(491.4, 6.2, 209.0),
					Vector3(505.9, 6.2, 228.5), Vector3(519.5, 6.2, 246.9),
				],
			},
			{
				"label": "Pottinger St (S street level)",
				"look_up": 11.0, "fwd": 26.0, "inward": 20.0,
				"pts": [
					Vector3(505.7, 6.3, 245.6), Vector3(519.6, 6.2, 234.4),
					Vector3(533.7, 6.2, 223.2), Vector3(547.9, 6.2, 212.2),
					Vector3(561.9, 6.4, 201.1), Vector3(569.3, 6.5, 184.8),
				],
			},
		],
	},
	"block_-1_-3": {
		"block_center": Vector3(-56.0, 56.0, -252.0),
		"dio_r": 115.0,
		"dio_h": 260.0,
		"passes": [
			{
				"label": "Connaught Rd Central (S street level)",
				"look_up": 15.0, "fwd": 24.0, "inward": 26.0,
				"pts": [
					Vector3(5.8, 6.5, -195.1), Vector3(-13.7, 6.7, -201.4),
					Vector3(-33.0, 6.9, -208.2), Vector3(-50.8, 6.8, -218.3),
					Vector3(-69.9, 6.7, -225.3), Vector3(-89.9, 6.6, -229.3),
				],
			},
			{
				"label": "Chung Kong Rd / Harbourfront (N/W street level)",
				"look_up": 15.0, "fwd": 22.0, "inward": 28.0,
				"pts": [
					Vector3(-115.5, 6.7, -310.0), Vector3(-103.0, 6.6, -293.5),
					Vector3(-83.8, 6.7, -286.3), Vector3(-56.0, 6.7, -292.0),
					Vector3(-24.0, 6.7, -292.0),
				],
			},
		],
	},
	"block_-1_1": {
		"block_center": Vector3(-50.0, 36.0, 151.0),
		"dio_r": 95.0,
		"dio_h": 255.0,
		"passes": [
			{
				"label": "Queen's Rd Central (N street level)",
				"look_up": 9.5, "fwd": 26.0, "inward": 18.0,
				"pts": [
					Vector3(-125.2, 8.8, 75.8), Vector3(-104.4, 8.4, 106.0),
					Vector3(-73.5, 7.9, 125.9), Vector3(-42.2, 8.8, 144.9),
					Vector3(-9.4, 9.7, 130.7), Vector3(24.4, 10.7, 117.1),
				],
			},
			{
				"label": "Hollywood Rd (S street level)",
				"look_up": 10.5, "fwd": 26.0, "inward": 18.0,
				"pts": [
					Vector3(35.7, 37.6, 221.2), Vector3(2.6, 34.3, 205.5),
					Vector3(-34.6, 32.4, 206.1), Vector3(-71.8, 30.1, 203.9),
					Vector3(-108.2, 27.8, 197.7), Vector3(-141.0, 26.3, 179.9),
				],
			},
			{
				"label": "Shing Wong St (E street level)",
				"look_up": 9.0, "fwd": 24.0, "inward": 18.0,
				"pts": [
					Vector3(7.8, 34.4, 207.5), Vector3(10.5, 30.7, 187.3),
					Vector3(14.5, 28.0, 173.6), Vector3(18.7, 26.0, 160.0),
					Vector3(28.8, 25.0, 153.4),
				],
			},
		],
	},
	"block_6_1": {
		"block_center": Vector3(698.0, 22.0, 106.0),
		"dio_r": 125.0,
		"dio_h": 265.0,
		"passes": [
			{
				"label": "Harbour View St (S/W street level)",
				"look_up": 10.0, "fwd": 26.0, "inward": 22.0,
				"pts": [
					Vector3(641.2, 6.9, 136.7), Vector3(669.6, 6.7, 153.3),
					Vector3(697.5, 6.7, 170.8), Vector3(724.2, 6.7, 190.1),
					Vector3(750.2, 6.7, 210.1), Vector3(780.2, 6.8, 222.2),
				],
			},
			{
				"label": "Man Cheung St (N Harbourfront street level)",
				"look_up": 9.5, "fwd": 28.0, "inward": 24.0,
				"pts": [
					Vector3(796.2, 9.5, 134.4), Vector3(760.5, 9.9, 109.2),
					Vector3(725.0, 10.0, 83.7), Vector3(687.8, 10.0, 60.4),
					Vector3(648.9, 9.6, 41.5), Vector3(608.2, 8.8, 25.6),
				],
			},
			{
				"label": "Man Yiu St (E street level)",
				"look_up": 9.5, "fwd": 26.0, "inward": 22.0,
				"pts": [
					Vector3(774.6, 6.7, 221.3), Vector3(792.1, 7.5, 197.5),
					Vector3(806.5, 8.6, 171.7), Vector3(819.4, 9.3, 145.1),
					Vector3(834.9, 9.1, 119.8), Vector3(850.1, 8.6, 94.3),
				],
			},
		],
	},
	"block_5_2": {
		"block_center": Vector3(555.0, 26.0, 252.0),
		"dio_r": 100.0,
		"dio_h": 240.0,
		"passes": [
			{
				"label": "Connaught Rd Central (NE street level)",
				"look_up": 10.0, "fwd": 26.0, "inward": 20.0,
				"pts": [
					Vector3(574.0, 6.2, 198.0), Vector3(587.0, 6.2, 216.0),
					Vector3(599.0, 6.2, 233.0), Vector3(611.0, 6.2, 249.0),
					Vector3(622.0, 6.2, 265.0),
				],
			},
			{
				"label": "Des Voeux Rd Central (SW street level)",
				"look_up": 9.0, "fwd": 26.0, "inward": 18.0,
				"pts": [
					Vector3(509.1, 5.8, 232.8), Vector3(525.8, 5.8, 255.6),
					Vector3(543.0, 5.8, 279.2), Vector3(559.6, 5.8, 302.0),
					Vector3(568.0, 5.8, 314.0),
				],
			},
		],
	},
}

func _initialize():
	call_deferred("run_record")

func _path_length(pts: Array) -> float:
	var tot := 0.0
	for i in range(pts.size() - 1):
		tot += (pts[i + 1] as Vector3).distance_to(pts[i] as Vector3)
	return tot

func _sample_polyline(pts: Array, u: float) -> Vector3:
	# Arc-length parameterized linear/Catmull-Rom smooth sampling so speed is 100% constant
	var n := pts.size()
	if n == 0:
		return Vector3.ZERO
	if n == 1:
		return pts[0]
	var cum: Array[float] = [0.0]
	for i in range(n - 1):
		cum.append(cum[i] + (pts[i + 1] as Vector3).distance_to(pts[i] as Vector3))
	var total := cum[n - 1]
	if total < 0.01:
		return pts[0]
	var dist := clampf(u, 0.0, 1.0) * total
	var seg := 0
	for i in range(n - 1):
		if dist <= cum[i + 1] + 0.0001:
			seg = i
			break
	var seg_len := maxf(0.0001, cum[seg + 1] - cum[seg])
	var t := clampf((dist - cum[seg]) / seg_len, 0.0, 1.0)
	# Pure linear interpolation strictly along the verified carriageway centerline (zero Catmull-Rom overshoot into walls)
	return (pts[seg] as Vector3).lerp(pts[seg + 1] as Vector3, t)

func _build_fallback_preset(block_name: String) -> Dictionary:
	var parts := block_name.split("_")
	var bx := float(parts[1]) * 100.0 + 50.0 if parts.size() >= 3 else 0.0
	var bz := float(parts[2]) * 100.0 + 50.0 if parts.size() >= 3 else 0.0
	var c := Vector3(bx, 24.0, bz)
	return {
		"block_center": c,
		"dio_r": 100.0,
		"dio_h": 240.0,
		"passes": [
			{
				"label": "North pass", "look_up": 10.0, "fwd": 24.0, "inward": 20.0,
				"pts": [Vector3(bx - 55, 6.5, bz - 55), Vector3(bx, 6.5, bz - 55), Vector3(bx + 55, 6.5, bz - 55)],
			},
			{
				"label": "South pass", "look_up": 10.0, "fwd": 24.0, "inward": 20.0,
				"pts": [Vector3(bx + 55, 6.5, bz + 55), Vector3(bx, 6.5, bz + 55), Vector3(bx - 55, 6.5, bz + 55)],
			},
		],
	}

func run_record():
	if DisplayServer.get_name() == "headless":
		push_error("record_block_orbit.gd requires rendering (do not pass --headless)")
		quit(1)
		return

	var root_win := root
	root_win.size = Vector2i(1280, 720)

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

	var anchor := Node3D.new()
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	cam.near = 0.3
	cam.far = 2600.0
	world.add_child(cam)
	cam.current = true

	var requested: Array[String] = []
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("block_"):
			requested.append(arg)
	if requested.is_empty():
		requested.append("block_0_-2")

	# Visually isolate the active review block: mute neighboring block_* nodes to matte cool-slate clay
	var target_block := requested[0]
	var ghost_mat := StandardMaterial3D.new()
	ghost_mat.albedo_color = Color(0.32, 0.36, 0.44, 1.0)
	ghost_mat.roughness = 0.96
	ghost_mat.metallic = 0.0
	for child in blocks.get_children():
		if child.name.begins_with("block_") and child.name != target_block:
			for mi in child.find_children("*", "MeshInstance3D", true, false):
				(mi as MeshInstance3D).material_override = ghost_mat

	for block_name in requested:
		await record_one(block_name, cam, render, anchor)
	quit()

func _clear_old_frames(frames_dir: String):
	var da := DirAccess.open(frames_dir)
	if da == null:
		return
	da.list_dir_begin()
	var fname := da.get_next()
	while fname != "":
		if fname.begins_with("frame_") and fname.ends_with(".jpg"):
			da.remove(fname)
		fname = da.get_next()
	da.list_dir_end()

func record_one(block_name: String, cam: Camera3D, render, anchor: Node3D):
	var root_win := root
	var preset: Dictionary = BLOCK_ORBIT_PRESETS.get(block_name, _build_fallback_preset(block_name))
	var block_center: Vector3 = preset["block_center"]
	var dio_r: float = float(preset["dio_r"])
	var dio_h: float = float(preset["dio_h"])
	var passes: Array = preset["passes"]

	var frames_dir := ProjectSettings.globalize_path("res://captures/render_experiment/%s/orbit_frames" % block_name)
	DirAccess.make_dir_recursive_absolute(frames_dir)
	_clear_old_frames(frames_dir)

	anchor.position = passes[0]["pts"][0]
	for probe in render._probes:
		probe.visible = probe.position.distance_to(block_center) < 240.0

	var frame_idx := 0
	var t_start := Time.get_ticks_msec()

	var settle_time := func(h: float):
		render.hour = h
		render._update_time()
		render._update_lamps()
		for _w in 20:
			await process_frame

	var record_street_passes := func(start_idx: int, look_y_override: float = INF) -> int:
		var idx := start_idx
		for sp in passes:
			var pts: Array = sp["pts"]
			var length_m := _path_length(pts)
			var n_frames := clampi(int(round(length_m / TARGET_SPEED_MPS * 30.0)), MIN_PASS_FRAMES, MAX_PASS_FRAMES)
			var look_up: float = minf(4.2, float(sp.get("look_up", 3.5)))
			if block_name == "block_-1_-3":
				look_up = 6.5
			if look_y_override < INF:
				look_up = look_y_override
			var fwd_dist: float = float(sp.get("fwd", 26.0))
			var inward_dist: float = float(sp.get("inward", 20.0))

			# Compute a stable horizontal "toward block" unit vector for this entire street side
			var mid_pos := _sample_polyline(pts, 0.5)
			var to_block := block_center - mid_pos
			to_block.y = 0.0
			var inward_dir := to_block.normalized() if to_block.length() > 0.1 else Vector3.FORWARD

			var smooth_look := Vector3.ZERO
			for i in n_frames:
				var u := float(i) / float(max(1, n_frames - 1))
				var pos := _sample_polyline(pts, u)

				# Face the block of interest directly from street level (no forward-of-road offset)
				var to_blk := block_center - pos
				to_blk.y = 0.0
				var face_dir := to_blk.normalized() if to_blk.length() > 0.1 else inward_dir
				var raw_target := pos + face_dir * inward_dist + Vector3(0.0, look_up, 0.0)
				if i == 0:
					smooth_look = raw_target
				else:
					smooth_look = smooth_look.lerp(raw_target, 0.15)

				cam.position = pos
				cam.look_at(smooth_look, Vector3.UP)
				if i == 0 or (i % 15) == 0:
					anchor.position = pos
					render._update_lamps()
				await process_frame
				RenderingServer.force_draw(false)
				var img := root_win.get_texture().get_image()
				img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, idx], 0.92)
				idx += 1
		return idx

	# --- Segment 1: Daytime Street-Level Review (All Street-Facing Sides, calm ~14 m/s) ---
	render.set_tilt_shift(false)
	render.clear_optics_override()
	cam.fov = 64.0
	await settle_time.call(14.5)
	frame_idx = await record_street_passes.call(frame_idx, INF)
	print("SEG1_DONE day_street block=", block_name, " frames=", frame_idx, " elapsed_ms=", Time.get_ticks_msec() - t_start)

	# --- Segment 1b: Daytime Street-Level Ground/Kerb Seam Pass (camera tilted downward) ---
	frame_idx = await record_street_passes.call(frame_idx, -2.2)
	print("SEG1B_DONE day_street_low block=", block_name, " frames=", frame_idx, " elapsed_ms=", Time.get_ticks_msec() - t_start)

	# --- Segment 2: Nighttime Street-Level Review (All Street-Facing Sides, calm ~14 m/s) ---
	await settle_time.call(21.5)
	frame_idx = await record_street_passes.call(frame_idx, INF)
	print("SEG2_DONE night_street block=", block_name, " frames=", frame_idx, " elapsed_ms=", Time.get_ticks_msec() - t_start)

	# --- Segment 3: Calm, Crisp Top-Down 360° Orbit (8 s Day + 6 s Night, unblurred) ---
	render.set_tilt_shift(false)
	cam.fov = 42.0
	await settle_time.call(14.5)
	for i in DIO_DAY_FRAMES:
		var ang := deg_to_rad(lerpf(-45.0, 315.0, float(i) / float(DIO_DAY_FRAMES)))
		cam.position = Vector3(block_center.x + cos(ang) * dio_r, dio_h, block_center.z + sin(ang) * dio_r)
		cam.look_at(block_center, Vector3.UP)
		await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, frame_idx], 0.92)
		frame_idx += 1

	await settle_time.call(21.5)
	for i in DIO_NIGHT_FRAMES:
		var ang := deg_to_rad(lerpf(-45.0, 315.0, float(i) / float(DIO_NIGHT_FRAMES)))
		cam.position = Vector3(block_center.x + cos(ang) * dio_r, dio_h, block_center.z + sin(ang) * dio_r)
		cam.look_at(block_center, Vector3.UP)
		await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, frame_idx], 0.92)
		frame_idx += 1

	print("ORBIT_RECORD_COMPLETE block=", block_name, " frames=", frame_idx, " total_ms=", Time.get_ticks_msec() - t_start)
