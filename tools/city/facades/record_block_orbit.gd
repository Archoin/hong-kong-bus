extends SceneTree
# Records a smooth 30 fps 1280x720 360-degree / perimeter showcase video around any polished city block
# in live Godot 4.6 Forward+ (Prebaked VoxelGI + ReflectionProbes + Direction C Tilt-Shift):
#   - 0:00–0:09 (270f): Daytime street-canyon perimeter sweep (gliding along verified open streets)
#   - 0:09–0:18 (270f): Nighttime street-canyon perimeter sweep (neon + VoxelGI bounce)
#   - 0:18–0:25 (210f): Elevated 28° telephoto Tilt-Shift miniature diorama sweep (Day -> Night)
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/record_block_orbit.gd -- block_-2_-2
#   /opt/homebrew/bin/ffmpeg -y -framerate 30 -i captures/render_experiment/block_-2_-2/orbit_frames/frame_%04d.jpg \
#     -c:v libx264 -pix_fmt yuv420p -crf 18 -movflags +faststart \
#     captures/render_experiment/block_-2_-2/block_-2_-2_orbit_review.mp4

const RenderModesScript = preload("res://scripts/render_modes.gd")

const BLOCK_ORBIT_PRESETS := {
	"block_5_1": {
		"center": Vector3(510, 14, 177),
		"end_target": Vector3(529, 14, 201),
		"dio_center": Vector3(550, 40, 150),
		"dio_r": 63.0,
		"dio_h_start": 305.0,
		"dio_h_end": 267.0,
		"closed": false,
		"street_pts": [
			Vector3(528.91, 6.03, 113.75), Vector3(542.25, 5.97, 137.18),
			Vector3(556.0, 5.91, 161.33), Vector3(569.34, 5.85, 184.76),
		],
	},
	"block_5_2": {
		"center": Vector3(555.0, 22.0, 250.0),
		"end_target": Vector3(568.0, 20.0, 265.0),
		"dio_center": Vector3(555.0, 34.0, 252.0),
		"dio_r": 115.0,
		"dio_h_start": 168.0,
		"dio_h_end": 152.0,
		"dio_full_360": true,
		"closed": false,
		# All drivable street corridors bordering block_5_2 (verified clear of buildings):
		# Pass 1: Connaught Road Central (NE boulevard, starts directly facing block_5_2)
		# Pass 2: Des Voeux Road Central (SW tram/bus corridor, NW -> SE)
		"street_passes": [
			{
				"start_target": Vector3(564.0, 18.0, 222.0),
				"end_target": Vector3(592.0, 18.0, 266.0),
				"pts": [
					Vector3(574.0, 5.0, 198.0),
					Vector3(587.0, 5.0, 216.0),
					Vector3(599.0, 5.0, 233.0),
					Vector3(611.0, 5.0, 249.0),
					Vector3(622.0, 5.0, 265.0),
				],
			},
			{
				"start_target": Vector3(536.0, 16.0, 246.0),
				"end_target": Vector3(574.0, 16.0, 286.0),
				"pts": [
					Vector3(509.1, 4.6, 232.8),
					Vector3(525.8, 4.6, 255.6),
					Vector3(543.0, 4.6, 279.2),
					Vector3(559.6, 4.6, 302.0),
					Vector3(568.0, 4.6, 314.0),
				],
			},
		],
		"street_pts": [
			Vector3(576.0, 4.8, 190.0),
			Vector3(592.0, 4.8, 212.0),
			Vector3(608.0, 4.8, 234.0),
			Vector3(624.0, 4.8, 256.0),
			Vector3(636.0, 4.8, 272.0),
		],
	},
	"block_6_1": {
		"center": Vector3(636, 23, 172),
		"end_target": Vector3(642, 23, 172),
		"dio_center": Vector3(650, 40, 150),
		"dio_r": 63.0,
		"dio_h_start": 305.0,
		"dio_h_end": 267.0,
		"closed": false,
		"street_pts": [
			Vector3(600, 33, 240), Vector3(616, 32, 240),
			Vector3(632, 31, 240), Vector3(648, 30, 240),
		],
	},
	"block_0_-2": {
		"center": Vector3(8, 14, -150),
		"end_target": Vector3(93, 14, -126),
		"dio_center": Vector3(50, 40, -150),
		"dio_r": 63.0,
		"dio_h_start": 305.0,
		"dio_h_end": 267.0,
		"closed": false,
		"street_pts": [
			Vector3(2.19, 5.8, -183.43), Vector3(29.93, 5.85, -176.17),
			Vector3(58.51, 5.9, -168.68), Vector3(86.26, 5.95, -161.42),
		],
	},
	"block_-1_-3": {
		"center": Vector3(-46, 54, -252),
		"end_target": Vector3(-46, 54, -252),
		"dio_center": Vector3(-50, 40, -250),
		"dio_r": 63.0,
		"dio_h_start": 305.0,
		"dio_h_end": 267.0,
		"closed": false,
		"street_pts": [
			Vector3(-77.0, 36, -213.01), Vector3(-54.85, 32, -203.84),
			Vector3(-32.03, 28, -194.39), Vector3(-9.88, 24, -185.22),
		],
	},
	"block_-2_-3": {
		"center": Vector3(-197, 34, -205),
		"end_target": Vector3(-187, 28, -207),
		"dio_center": Vector3(-150, 39, -250),
		"dio_r": 63.0,
		"dio_h_start": 305.0,
		"dio_h_end": 267.0,
		"closed": false,
		"street_pts": [
			Vector3(-204.56, 22, -248.94), Vector3(-178.76, 23, -239.93),
			Vector3(-152.18, 24, -230.64), Vector3(-126.38, 25, -221.63),
		],
	},
	"block_-1_1": {
		"center": Vector3(-76, 11, 126),
		"end_target": Vector3(-94, 10, 115),
		"dio_center": Vector3(-50, 42, 150),
		"dio_r": 63.0,
		"dio_h_start": 305.0,
		"dio_h_end": 267.0,
		"closed": false,
		"street_pts": [
			Vector3(-36.63, 8.23, 145.43), Vector3(-45.78, 7.92, 141.01),
			Vector3(-55.2, 7.61, 136.45), Vector3(-64.35, 7.31, 132.02),
		],
	},
	"block_-2_2": {
		"center": Vector3(-186, 51, 254),
		"end_target": Vector3(-185, 48, 253),
		"dio_center": Vector3(-150, 77, 250),
		"dio_r": 63.0,
		"dio_h_start": 305.0,
		"dio_h_end": 267.0,
		"closed": false,
		"street_pts": [
			Vector3(-230.21, 41.47, 197.51), Vector3(-222, 41.9, 204.05),
			Vector3(-214.68, 42.27, 209.87), Vector3(-207, 42.66, 216),
		],
	},
	"block_-1_-1": {
		"center": Vector3(-96, 7, -69),
		"end_target": Vector3(-31, 6.5, -54),
		"optics": {"focus_band": 30.0, "max_blur_px": 2.1, "vertical_tilt": 0.24},
		"dio_center": Vector3(-75, 53, -52),
		"dio_r": 45.0,
		"dio_h_start": 288.0,
		"dio_h_end": 252.0,
		"closed": false,
		"street_pts": [
			Vector3(-110, 5.67, -78.57), Vector3(-100, 5.67, -75.93),
			Vector3(-90, 5.68, -73.92), Vector3(-80, 5.68, -71.81),
			Vector3(-70, 5.59, -69.50), Vector3(-60, 5.43, -67.30),
			Vector3(-50, 5.23, -65.21), Vector3(-40, 5.07, -62.64),
		],
	},
	"block_-2_1": {
		"center": Vector3(-161, 28, 169),
		"end_target": Vector3(-132, 28, 201),
		"optics": {"focus_band": 30.0, "max_blur_px": 3.2, "vertical_tilt": 0.27},
		"dio_center": Vector3(-157, 38, 170),
		"dio_r": 72.0,
		"dio_h_start": 231.0,
		"dio_h_end": 202.0,
		"closed": false,
		"street_pts": [
			Vector3(-142, 27.5, 180), Vector3(-132, 27.8, 185.5),
			Vector3(-123, 28.2, 191), Vector3(-114, 28.7, 195),
			Vector3(-105, 29.3, 199.4),
		],
	},
	"block_-1_-2": {
		"center": Vector3(-54.0, 17.0, -152.0),
		"dio_center": Vector3(-56.0, 18.0, -148.0),
		"dio_r": 146.0,
		"dio_h_start": 100.0,
		"dio_h_end": 84.0,
		"closed": true,
		"street_pts": [
			Vector3(-103.5, 7.8, -130.0), # SW corner (Morrison / Des Voeux)
			Vector3(-74.0,  7.8, -121.0), # Des Voeux Rd Central W
			Vector3(-44.0,  7.8, -112.0), # Des Voeux Rd Central E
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
		],
	},
	"block_-2_-2": {
		"center": Vector3(-152.0, 17.5, -148.0),
		"dio_center": Vector3(-152.0, 26.0, -152.0),
		"dio_r": 205.0,
		"dio_h_start": 124.0,
		"dio_h_end": 106.0,
		"closed": false,
		# Verified >= 4.1m clearance along Wing Lok St -> Morrison St (Western Market!) -> Connaught Rd West
		"street_pts": [
			Vector3(-193.2, 7.8, -94.0),  # SW Wing Lok St (tong lau + construction site)
			Vector3(-175.5, 7.8, -88.9),  # Wing Lok St W
			Vector3(-152.9, 7.8, -78.5),  # Wing Lok St Mid
			Vector3(-128.0, 7.8, -73.0),  # Wing Lok St E
			Vector3(-114.0, 7.8, -86.0),  # SE corner (Wing Lok / Morrison)
			Vector3(-109.5, 7.8, -109.0), # Morrison St S (metallic tower podium)
			Vector3(-105.0, 7.8, -126.0), # Morrison St / Des Voeux junction
			Vector3(-104.5, 7.8, -144.5), # Morrison St (MTR vent & Western Market SE)
			Vector3(-100.5, 7.8, -162.0), # Morrison St (Western Market 5 radial arches!)
			Vector3(-95.5,  7.8, -181.0), # Morrison St N (Western Market NE)
			Vector3(-91.0,  7.8, -195.0), # NE corner (Morrison / Connaught W)
			Vector3(-106.0, 7.8, -203.0), # Connaught Rd W (Western Market grand N portal!)
			Vector3(-134.0, 7.8, -210.0), # Connaught Rd W (ochre commercial tower + neon)
			Vector3(-164.0, 7.8, -217.5), # Connaught Rd W (boutique hotel + mansion)
			Vector3(-196.0, 7.8, -225.0), # NW Connaught Rd West
		],
	},
}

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

func _sample_path(pts: Array, u: float, closed: bool) -> Vector3:
	var n := pts.size()
	if closed:
		var s := fposmod(u, 1.0) * float(n)
		var i1 := int(floorf(s)) % n
		var t := s - floorf(s)
		return _catmull_rom(pts[(i1 - 1 + n) % n], pts[i1], pts[(i1 + 1) % n], pts[(i1 + 2) % n], t)
	var s := clampf(u, 0.0, 1.0) * float(n - 1)
	var i1 := mini(n - 2, int(floorf(s)))
	var t := s - float(i1)
	return _catmull_rom(pts[maxi(0, i1 - 1)], pts[i1], pts[mini(n - 1, i1 + 1)], pts[mini(n - 1, i1 + 2)], t)

func _smooth_target(cam_pos: Vector3, center: Vector3) -> Vector3:
	var toward := (center - cam_pos)
	toward.y = 0.0
	var d := toward.length()
	var dir := toward.normalized() if d > 0.1 else Vector3.FORWARD
	var look_pt := cam_pos + dir * minf(d, 38.0)
	look_pt.y = center.y
	return look_pt

func _load_fallback_preset(block_name: String) -> Dictionary:
	var p := ProjectSettings.globalize_path("res://tools/source/city/blocks/%s.json" % block_name)
	var cx := -54.0
	var cz := -150.0
	if FileAccess.file_exists(p):
		var data = JSON.parse_string(FileAccess.get_file_as_string(p))
		if data is Dictionary and data.has("center"):
			cx = float(data["center"][0])
			cz = float(data["center"][2])
	var r := 68.0
	var pts := []
	for k in 12:
		var a := float(k) / 12.0 * TAU
		pts.append(Vector3(cx + cos(a) * r, 14.0, cz + sin(a) * r))
	return {
		"center": Vector3(cx, 18.0, cz),
		"dio_center": Vector3(cx, 18.0, cz),
		"dio_r": 156.0,
		"dio_h_start": 100.0,
		"dio_h_end": 86.0,
		"closed": true,
		"street_pts": pts,
	}

func run_record():
	if DisplayServer.get_name() == "headless":
		push_error("Video recording requires GPU rendering (do not pass --headless)")
		quit(1)
		return

	var root_win := root
	# Match the recording aspect instead of inheriting the 16:10 game viewport.
	root_win.content_scale_size = Vector2i(1280, 720)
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
	render.set_tilt_shift(true)
	render.set_mode("pbr")

	var anchor := Node3D.new()
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.near = 0.25
	cam.far = 2200.0
	cam.fov = 58.0
	world.add_child(cam)
	cam.current = true
	render.attach_camera(cam)

	var requested: Array[String] = []
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("block_"):
			requested.append(arg)
	if requested.is_empty():
		requested.append("block_-1_-2")
	for block_name in requested:
		await record_one(block_name, cam, render, anchor)
	quit()

func record_one(block_name: String, cam: Camera3D, render, anchor: Node3D):
	var root_win := root
	var preset: Dictionary = BLOCK_ORBIT_PRESETS.get(block_name, _load_fallback_preset(block_name))
	var center: Vector3 = preset["center"]
	var dio_center: Vector3 = preset["dio_center"]
	var dio_r: float = float(preset["dio_r"])
	var dio_h_start: float = float(preset["dio_h_start"])
	var dio_h_end: float = float(preset["dio_h_end"])
	var closed: bool = bool(preset["closed"])
	var street_pts: Array = preset["street_pts"]
	var end_target: Vector3 = preset.get("end_target", center)
	var dio_full_360: bool = bool(preset.get("dio_full_360", false))
	var street_passes: Array = preset.get("street_passes", [
		{
			"pts": street_pts,
			"start_target": center,
			"end_target": end_target,
			"closed": closed,
		}
	])

	var frames_dir := ProjectSettings.globalize_path("res://captures/render_experiment/%s/orbit_frames" % block_name)
	DirAccess.make_dir_recursive_absolute(frames_dir)

	anchor.position = street_passes[0]["pts"][0]
	# A review stays in one neighbourhood. Skip distant cube map updates.
	for probe in render._probes:
		probe.visible = probe.position.distance_to(dio_center) < 220.0
	var frame_idx := 0
	var t_start := Time.get_ticks_msec()

	var settle_time := func(h: float):
		render.hour = h
		render._update_time()
		render._update_lamps()
		for _w in 24:
			await process_frame

	var record_street_segment := func(total_frames: int, start_idx: int) -> int:
		var idx := start_idx
		var num_passes := street_passes.size()
		for pi in num_passes:
			var sp: Dictionary = street_passes[pi]
			var pts: Array = sp["pts"]
			var sp_closed: bool = bool(sp.get("closed", false))
			var sp_start: Vector3 = sp.get("start_target", center)
			var sp_end: Vector3 = sp.get("end_target", end_target)
			var n_frames := total_frames / num_passes
			if pi == num_passes - 1:
				n_frames = total_frames - n_frames * (num_passes - 1)
			for i in n_frames:
				var u := float(i) / float(n_frames if sp_closed else max(1, n_frames - 1))
				var pos := _sample_path(pts, u, sp_closed)
				var raw_tgt := sp_start.lerp(sp_end, smoothstep(0.05, 0.90, u))
				# Subtle driver forward-lead at approach -> broadside -> trailing corner look
				var u_next := minf(1.0, u + 0.04)
				var fwd := (_sample_path(pts, u_next, sp_closed) - pos)
				fwd.y = 0.0
				if fwd.length() > 0.05 and not sp_closed:
					var lead := (1.0 - 2.0 * u) * 10.0
					raw_tgt += fwd.normalized() * lead
				var tgt := _smooth_target(pos, raw_tgt)
				cam.position = pos
				cam.look_at(tgt, Vector3.UP)
				# Keep street lamps following the camera along every street pass
				if i == 0 or (i % 15) == 0:
					anchor.position = pos
					render._update_lamps()
				await process_frame
				RenderingServer.force_draw(false)
				var img := root_win.get_texture().get_image()
				img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, idx], 0.94)
				idx += 1
		return idx

	# --- Segment 1: Daytime Street-Canyon Passes (270 frames = 9.0 s @ 30fps, crisp & unblurred) ---
	render.set_tilt_shift(false)
	cam.fov = 58.0
	await settle_time.call(14.5)
	frame_idx = await record_street_segment.call(270, frame_idx)
	print("SEG1_DONE day_street block=", block_name, " frames=", frame_idx, " elapsed_ms=", Time.get_ticks_msec() - t_start)

	# --- Segment 2: Nighttime Street-Canyon Passes (270 frames = 9.0 s @ 30fps, crisp & unblurred) ---
	await settle_time.call(21.5)
	frame_idx = await record_street_segment.call(270, frame_idx)
	print("SEG2_DONE night_street block=", block_name, " frames=", frame_idx, " elapsed_ms=", Time.get_ticks_msec() - t_start)

	# --- Segment 3: Elevated Telephoto Miniature Diorama Sweep (210 frames = 7.0 s @ 30fps) ---
	render.set_tilt_shift(true)
	render.clear_optics_override()
	cam.fov = 34.0 if dio_full_360 else 28.0
	var n_dio := 105

	# 3A: Daytime Diorama Sweep (full 360 deg if dio_full_360, else 96 deg arc)
	await settle_time.call(14.5)
	for i in n_dio:
		var frac := float(i) / float(n_dio if dio_full_360 else (n_dio - 1))
		var ang := deg_to_rad(lerpf(-42.0, 318.0, frac) if dio_full_360 else lerpf(-42.0, -138.0, frac))
		var pos := Vector3(dio_center.x + cos(ang) * dio_r, lerpf(dio_h_start, dio_h_end, frac), dio_center.z + sin(ang) * dio_r)
		cam.position = pos
		cam.look_at(dio_center, Vector3.UP)
		render.update_tilt_shift(pos.distance_to(dio_center), true)
		await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, frame_idx], 0.94)
		frame_idx += 1

	# 3B: Nighttime Diorama Sweep (full 360 deg if dio_full_360, else return arc)
	await settle_time.call(21.5)
	for i in n_dio:
		var frac := float(i) / float(n_dio if dio_full_360 else (n_dio - 1))
		var ang := deg_to_rad(lerpf(-42.0, 318.0, frac) if dio_full_360 else lerpf(-138.0, -42.0, frac))
		var pos := Vector3(dio_center.x + cos(ang) * dio_r, lerpf(dio_h_end, dio_h_start, frac), dio_center.z + sin(ang) * dio_r)
		cam.position = pos
		cam.look_at(dio_center, Vector3.UP)
		render.update_tilt_shift(pos.distance_to(dio_center), true)
		await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		img.save_jpg("%s/frame_%04d.jpg" % [frames_dir, frame_idx], 0.94)
		frame_idx += 1

	print("ORBIT_RECORD_COMPLETE block=", block_name, " frames=", frame_idx, " total_ms=", Time.get_ticks_msec() - t_start)
