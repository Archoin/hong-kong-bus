extends SceneTree
# Controlled Godot 4.6 Forward+ Rendering Experiment on block_-1_-2:
# Compares identical cameras & Day (14:30) / Night (21:30) lighting across 5 setups:
#   1. baseline   — Current PBR (Sky IBL + SSR + SSAO + SSIL)
#   2. probes     — + Street-Corridor ReflectionProbes (box-projected 360° reflections)
#   3. voxelgi    — + Prebaked VoxelGI (256^3 two-bounce architectural & neon GI) + Probes
#   4. sdfgi      — + Real-Time SDFGI (open-world 4-cascade GI + occlusion) + Probes
#   5. tiltshift  — Direction C Tilt-Shift Miniature Photography (on VoxelGI + Probes)
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/render_experiment.gd -- block_-1_-2

const D = preload("res://scripts/district.gd")
const RenderModesScript = preload("res://scripts/render_modes.gd")
const TILT_SHIFT_SHADER = preload("res://assets/shaders/tilt_shift.gdshader")

func _initialize():
	call_deferred("run_experiment")

func _set_static_gi(root_node: Node):
	for mi in root_node.find_children("*", "GeometryInstance3D", true, false):
		mi.gi_mode = GeometryInstance3D.GI_MODE_STATIC

func _build_street_probes(parent: Node3D) -> Array[ReflectionProbe]:
	# Street-corridor & intersection ReflectionProbes around block_-1_-2 (X in [-98..-6], Z in [-186..-115])
	var specs := [
		["RP_DesVoeux_W",  Vector3(-76, 10, -124), Vector3(44, 34, 28)],
		["RP_DesVoeux_E",  Vector3(-34, 10, -114), Vector3(48, 36, 28)],
		["RP_Connaught_W", Vector3(-76, 12, -190), Vector3(46, 38, 32)],
		["RP_Connaught_E", Vector3(-34, 12, -182), Vector3(48, 42, 34)],
		["RP_Morrison",    Vector3(-99, 10, -156), Vector3(26, 34, 62)],
		["RP_Cleverly",    Vector3(-3,  10, -146), Vector3(26, 34, 60)],
		["RP_TowerMid",    Vector3(-52, 58, -196), Vector3(130, 96, 120)],
	]
	var probes: Array[ReflectionProbe] = []
	for sp in specs:
		var rp := ReflectionProbe.new()
		rp.name = sp[0]
		rp.position = sp[1]
		rp.size = sp[2]
		rp.box_projection = true
		rp.interior = false
		rp.enable_shadows = true
		rp.cull_mask = 1 # Never capture camera post-process quads on layer 2!
		rp.blend_distance = 12.0
		rp.max_distance = 220.0
		rp.ambient_mode = ReflectionProbe.AMBIENT_ENVIRONMENT
		rp.update_mode = ReflectionProbe.UPDATE_ONCE
		parent.add_child(rp)
		probes.append(rp)
	return probes

func _refresh_probes(probes: Array[ReflectionProbe], enabled: bool):
	for rp in probes:
		rp.visible = enabled
		if enabled:
			rp.update_mode = ReflectionProbe.UPDATE_ALWAYS

func _freeze_probes(probes: Array[ReflectionProbe]):
	for rp in probes:
		rp.update_mode = ReflectionProbe.UPDATE_ONCE

func _build_voxel_gi(parent: Node3D) -> VoxelGI:
	var vgi := VoxelGI.new()
	vgi.name = "BlockVoxelGI"
	vgi.position = Vector3(-52, 46, -150)
	vgi.size = Vector3(168, 124, 152)
	vgi.subdiv = VoxelGI.SUBDIV_256
	parent.add_child(vgi)
	return vgi

func _build_tilt_shift_quad(cam: Camera3D) -> Dictionary:
	var quad := MeshInstance3D.new()
	quad.name = "TiltShiftQuad"
	var qm := QuadMesh.new()
	qm.size = Vector2(2.0, 2.0)
	quad.mesh = qm
	quad.extra_cull_margin = 16384.0
	quad.layers = 2 # Post-process layer: visible to main camera (mask 3), invisible to ReflectionProbes (mask 1)!
	quad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var mat := ShaderMaterial.new()
	mat.shader = TILT_SHIFT_SHADER
	quad.material_override = mat
	quad.visible = false
	cam.add_child(quad)
	return {"node": quad, "mat": mat}

func run_experiment():
	if DisplayServer.get_name() == "headless":
		push_error("Rendering experiment requires GPU rendering (do not pass --headless)")
		quit(1)
		return

	var block_name := "block_-1_-2"
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("block_"):
			block_name = arg

	var root_win := root
	root_win.size = Vector2i(1280, 720)

	var out_dir := ProjectSettings.globalize_path("res://captures/render_experiment/%s" % block_name)
	DirAccess.make_dir_recursive_absolute(out_dir)

	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)
	root_win.add_child(world)
	_set_static_gi(world)

	var env_node: WorldEnvironment = world.find_children("*", "WorldEnvironment", true, false)[0]
	var sun: DirectionalLight3D = world.find_children("*", "DirectionalLight3D", true, false)[0]

	var render = RenderModesScript.new()
	render.name = "RenderModes"
	world.add_child(render)
	render.setup([world] as Array[Node], env_node, sun)
	render.set_mode("pbr")

	var anchor := Node3D.new()
	anchor.position = Vector3(-50, 4, -150)
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.near = 0.25
	cam.far = 2200.0
	cam.cull_mask = 3
	world.add_child(cam)
	cam.current = true

	var ts := _build_tilt_shift_quad(cam)
	var ts_quad: MeshInstance3D = ts["node"]
	var ts_mat: ShaderMaterial = ts["mat"]

	var probes := _build_street_probes(world)
	for rp in probes:
		rp.visible = false

	var vgi := _build_voxel_gi(world)
	vgi.visible = false

	# Identical cameras across ALL setups:
	# 4 real street-corridor bus views + 2 telephoto elevated diorama views (ideal for Tilt-Shift!)
	# Each entry: [id, label, pos, target, fov, focus_dist_m, focus_band_m, focus_y, max_blur_px]
	var shots := [
		["des_voeux", "Des Voeux Rd Central (Metallic Podium + Hoarding)",
			D.nearest_road(Vector3(-82, 0, -124)) + Vector3(0, 3.8, 0), Vector3(-38, 17, -132), 54.0, 42.0, 18.0, 0.50, 8.5],
		["morrison", "Morrison St (HK Shopfronts, Awnings & Neon)",
			D.nearest_road(Vector3(-103, 0, -128)) + Vector3(0, 3.8, 0), Vector3(-84, 13, -166), 54.0, 36.0, 16.0, 0.52, 8.5],
		["connaught", "Connaught Rd Central (Under Flyover + Waterfront)",
			D.nearest_road(Vector3(-22, 0, -196)) + Vector3(0, 4.5, 0), Vector3(-62, 18, -172), 56.0, 46.0, 20.0, 0.54, 8.5],
		["cleverly", "Cleverly St (Narrow Neon Alley + Glazed Podium)",
			D.nearest_road(Vector3(1, 0, -118)) + Vector3(0, 3.8, 0), Vector3(-18, 14, -156), 54.0, 36.0, 15.0, 0.50, 8.5],
		["diorama_nw", "Diorama NW (Telephoto Elevated Tilt-Shift — Morrison & Waterfront)",
			Vector3(-150, 82, -242), Vector3(-56, 18, -148), 28.0, 148.0, 34.0, 0.52, 12.5],
		["diorama_ne", "Diorama NE (Telephoto Elevated Tilt-Shift — Connaught & Cleverly)",
			Vector3(46, 102, -252), Vector3(-56, 18, -148), 28.0, 162.0, 36.0, 0.52, 12.5],
	]

	var times := [
		["day", 14.5],
		["night", 21.5],
	]

	var setups := ["baseline", "probes", "voxelgi", "sdfgi", "tiltshift"]
	var metrics := {
		"block": block_name,
		"setups": setups,
		"shots": [],
		"bake_ms": {},
		"results": {},
	}
	for s in shots:
		metrics["shots"].append({"id": s[0], "label": s[1], "fov": s[4]})

	var env: Environment = env_node.environment
	# Configure SDFGI defaults once (toggled via sdfgi_enabled)
	env.sdfgi_use_occlusion = true
	env.sdfgi_read_sky_light = true
	env.sdfgi_bounce_feedback = 0.65
	env.sdfgi_cascades = 4
	env.sdfgi_min_cell_size = 0.40
	env.sdfgi_cascade0_distance = 16.0
	env.sdfgi_max_distance = 256.0
	env.sdfgi_energy = 1.25
	env.sdfgi_normal_bias = 1.1
	env.sdfgi_probe_bias = 1.1

	for tspec in times:
		var tlabel: String = tspec[0]
		render.hour = float(tspec[1])
		render._update_time()
		render._update_lamps()
		var base_fog_density := env.fog_density
		var base_sat := env.adjustment_saturation
		var base_contrast := env.adjustment_contrast

		# Pre-bake VoxelGI once per time-of-day so night emissive neon signs & lit windows bake into GI!
		vgi.visible = true
		for _f in 6:
			await process_frame
		var t0 := Time.get_ticks_msec()
		vgi.bake(world, false)
		var bake_ms := Time.get_ticks_msec() - t0
		if vgi.data != null:
			vgi.data.use_two_bounces = true
			vgi.data.propagation = 0.72
			vgi.data.energy = 1.25 if tlabel == "day" else 1.55
			vgi.data.dynamic_range = 4.0
			vgi.data.bias = 1.4
			vgi.data.normal_bias = 0.8
		vgi.visible = false
		metrics["bake_ms"]["voxelgi_" + tlabel] = bake_ms
		print("VOXELGI_BAKED ", tlabel, " ", bake_ms, "ms")

		for setup_name in setups:
			# Reset all toggles cleanly
			env.sdfgi_enabled = false
			vgi.visible = false
			ts_quad.visible = false
			env.fog_density = base_fog_density
			env.adjustment_saturation = base_sat
			env.adjustment_contrast = base_contrast

			if setup_name == "baseline":
				_refresh_probes(probes, false)
			elif setup_name == "probes":
				_refresh_probes(probes, true)
			elif setup_name == "voxelgi":
				vgi.visible = true
				for rp in probes: rp.visible = true
			elif setup_name == "sdfgi":
				env.sdfgi_enabled = true
				for rp in probes: rp.visible = true
			elif setup_name == "tiltshift":
				vgi.visible = true
				for rp in probes: rp.visible = true
				ts_quad.visible = true
				# Direction C miniature optics: cut distant aerial haze so city reads as a crisp scale model
				env.fog_density = base_fog_density * 0.35

			# Let ReflectionProbes (only when refreshed), SDFGI cascades, and auto-exposure settle
			for _w in (18 if setup_name in ["probes", "sdfgi"] else 8):
				await process_frame
			if setup_name == "probes":
				_freeze_probes(probes)
				for _w2 in 4:
					await process_frame

			var frame_samples: Array[float] = []
			var draw_calls := 0

			for shot in shots:
				var sid: String = shot[0]
				cam.fov = float(shot[4])
				cam.position = shot[2]
				cam.look_at(shot[3], Vector3.UP)

				if setup_name == "tiltshift":
					ts_mat.set_shader_parameter("focus_distance", float(shot[5]))
					ts_mat.set_shader_parameter("focus_band", float(shot[6]))
					ts_mat.set_shader_parameter("focus_y", float(shot[7]))
					ts_mat.set_shader_parameter("max_blur_px", float(shot[8]))
					ts_mat.set_shader_parameter("bokeh_highlight_boost", 1.85 if tlabel == "night" else 0.75)
					ts_mat.set_shader_parameter("saturation_boost", 1.24 if tlabel == "day" else 1.18)
					ts_mat.set_shader_parameter("contrast_gamma", 1.07)
					ts_mat.set_shader_parameter("vignette_strength", 0.16)

				for _s in 8:
					await process_frame
				var t_f0 := Time.get_ticks_usec()
				for _m in 6:
					await process_frame
				var dt_ms := (Time.get_ticks_usec() - t_f0) / 6000.0
				frame_samples.append(dt_ms)
				draw_calls = int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME))

				RenderingServer.force_draw(false)
				var img := root_win.get_texture().get_image()
				var fname := "%s_%s_%s.png" % [setup_name, tlabel, sid]
				img.save_png(out_dir + "/" + fname)

			frame_samples.sort()
			var med_ms := frame_samples[frame_samples.size() / 2]
			var key := "%s_%s" % [setup_name, tlabel]
			metrics["results"][key] = {
				"median_frame_ms": snappedf(med_ms, 0.01),
				"est_fps": int(round(1000.0 / maxf(med_ms, 0.1))),
				"draw_calls": draw_calls,
			}
			print("SETUP_DONE ", key, " median_ms=", snappedf(med_ms, 0.01), " draw_calls=", draw_calls)

	var mf := FileAccess.open(out_dir + "/metrics.json", FileAccess.WRITE)
	mf.store_string(JSON.stringify(metrics, "  "))
	mf.close()
	print("RENDER_EXPERIMENT_COMPLETE ", block_name)
	quit()
