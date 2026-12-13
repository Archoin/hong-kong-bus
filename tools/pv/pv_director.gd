extends SceneTree

# Deterministic GPU PV Director for Neon Bus: Hong Kong (香港小巴飞车).
# Executes modular Free Roam PBR + Tilt-Shift shots from storyboard.json,
# writes numbered frames at fixed timestep, exports SFX event timings,
# and supports --validate (clearance sweep + visible block ranking).
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/pv/pv_director.gd -- \
#     --storyboard=tools/pv/storyboard.json --shot=01_botw_reveal --fps=30 --width=1280 --height=720
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/pv/pv_director.gd -- --validate

const D = preload("res://scripts/district.gd")
const RenderModesScript = preload("res://scripts/render_modes.gd")
const BusDriverScript = preload("res://tools/pv/pv_bus_driver.gd")
const CameraRigScript = preload("res://tools/pv/pv_camera_rig.gd")

class GameShim:
	extends Node3D
	var state := "race"
	var player: Minibus

var storyboard_path := "res://tools/pv/storyboard.json"
var only_shot := ""
var out_dir := "res://captures/pv"
var fps := 30
var width := 1280
var height := 720
var validate_only := false
var save_jpg := true
var jpg_quality := 0.94
var preview_stills := false

var world: Node3D
var blocks_root: Node3D
var render: RenderModes
var bus: Minibus
var trams: AmbientTrams
var cam: Camera3D
var game_shim: GameShim
var stops: Array[BusStopVisual] = []
var active_walkers: Array[Dictionary] = []
var block_nodes: Array[Dictionary] = []

func _initialize():
	call_deferred("run_director")

func _parse_args():
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--storyboard="):
			storyboard_path = arg.trim_prefix("--storyboard=")
			if not storyboard_path.begins_with("res://") and not storyboard_path.begins_with("/"):
				storyboard_path = "res://" + storyboard_path
		elif arg.begins_with("--shot="):
			only_shot = arg.trim_prefix("--shot=")
		elif arg.begins_with("--out-dir="):
			out_dir = arg.trim_prefix("--out-dir=")
		elif arg.begins_with("--fps="):
			fps = maxi(1, int(arg.trim_prefix("--fps=")))
		elif arg.begins_with("--width="):
			width = maxi(320, int(arg.trim_prefix("--width=")))
		elif arg.begins_with("--height="):
			height = maxi(180, int(arg.trim_prefix("--height=")))
		elif arg == "--validate":
			validate_only = true
		elif arg == "--png":
			save_jpg = false
		elif arg == "--stills":
			preview_stills = true

func _load_json(path: String) -> Dictionary:
	var abs_p := ProjectSettings.globalize_path(path) if path.begins_with("res://") else path
	if not FileAccess.file_exists(abs_p):
		push_error("PvDirector: file not found: " + abs_p)
		return {}
	var parsed = JSON.parse_string(FileAccess.get_file_as_string(abs_p))
	return parsed if parsed is Dictionary else {}

func _setup_world():
	D.use_stop_set(true) # Free Roam: all 40 Hong Kong tour stops

	if not validate_only:
		root.size = Vector2i(width, height)

	world = load("res://scenes/district.tscn").instantiate()
	blocks_root = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks_root)

	if ResourceLoader.exists("res://assets/city/backdrop/backdrop.glb"):
		var backdrop: Node3D = load("res://assets/city/backdrop/backdrop.glb").instantiate()
		backdrop.name = "Backdrop"
		for geometry in backdrop.find_children("*", "GeometryInstance3D", true, false):
			geometry.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		blocks_root.add_child(backdrop)

	root.add_child(world)

	# Index city block centers for visibility/priority ranking
	for child in blocks_root.get_children():
		var bname := String(child.name)
		if bname.begins_with("block_") and not bname.ends_with("_collision"):
			var parts := bname.split("_")
			var cx := 0.0
			var cz := 0.0
			if parts.size() >= 3:
				cx = (float(parts[1]) + 0.5) * 100.0
				cz = (float(parts[2]) + 0.5) * 100.0
			block_nodes.append({"name": bname, "center": Vector3(cx, 15.0, cz)})

	var env_node: WorldEnvironment = world.find_children("*", "WorldEnvironment", true, false)[0]
	var sun: DirectionalLight3D = world.find_children("*", "DirectionalLight3D", true, false)[0]

	render = RenderModesScript.new()
	render.name = "RenderModes"
	world.add_child(render)
	render.setup([world] as Array[Node], env_node, sun)
	render.set_tilt_shift(true)
	render.set_mode("pbr")

	bus = Minibus.new()
	bus.name = "PVMinibus"
	bus.controlled = false
	bus.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	world.add_child(bus)
	bus.reset_at(D.SPAWN_POSITION, D.SPAWN_HEADING)
	bus.apply_livery(Color("c43d38"), 19)
	render.player_anchor = bus

	game_shim = GameShim.new()
	game_shim.player = bus
	world.add_child(game_shim)

	trams = AmbientTrams.new()
	trams.game = game_shim
	trams.set_physics_process(false) # Stepped manually at fixed dt for determinism
	world.add_child(trams)

	for i in D.STOP_POS.size():
		var stop := BusStopVisual.new()
		stop.stop_id = i
		stop.cinematic_clean = true
		world.add_child(stop)
		stop.position = D.STOP_POS[i]
		stop.position.y = D.road_height(stop.position)
		stop.sign_label.visible = false
		stop.booking_marker.visible = false
		stop.halo.visible = false
		stops.append(stop)

	cam = Camera3D.new()
	cam.near = 0.2
	cam.far = 16000.0
	cam.fov = 56.0
	world.add_child(cam)
	cam.current = true
	render.attach_camera(cam)

func _populate_stops(seed_val: int, stop_overrides: Dictionary, show_halos: bool):
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val
	var kinds := ["regular", "commuter", "sightseer", "party"]
	for i in stops.size():
		var count := rng.randi_range(2, 6)
		var name_key := str(D.STOP_NAMES[i])
		if stop_overrides.has(name_key):
			count = int(stop_overrides[name_key])
		var q := []
		for k in count:
			q.append({"id": i * 100 + k, "kind": kinds[rng.randi() % kinds.size()], "reserved_for": -1})
		stops[i].update_display(count, 0, false, q)
		stops[i].sign_label.visible = false
		stops[i].booking_marker.visible = false
		stops[i].halo.visible = show_halos

func _reset_trams(shot_cfg: Dictionary):
	if trams == null or trams.fleet.is_empty():
		return
	var tram_offsets: Array = shot_cfg.get("tram_fractions", [0.15, 0.38, 0.65, 0.88])
	for i in trams.fleet.size():
		var entry: Dictionary = trams.fleet[i]
		var frac := float(tram_offsets[i % tram_offsets.size()])
		entry.travel = fposmod(entry.length * frac, entry.length)
		entry.speed = 7.2
		entry.dwell = 0.0
		trams.place(entry)

func _step_trams(dt: float):
	if trams == null:
		return
	for entry in trams.fleet:
		entry.travel = fposmod(entry.travel + 7.2 * dt, entry.length)
		trams.place(entry)

func _clear_walkers():
	for w in active_walkers:
		if is_instance_valid(w.node):
			w.node.queue_free()
	active_walkers.clear()

func _spawn_walker(boarding: bool, stop_idx: int, rider_index: int):
	if stop_idx < 0 or stop_idx >= D.STOP_POS.size():
		return
	var kinds := ["commuter", "sightseer", "regular", "party", "commuter", "regular"]
	var kind: String = kinds[rider_index % kinds.size()]
	var p := BusStopVisual.person(rider_index % 6, kind)
	world.add_child(p)
	var curb: Vector3 = D.stop_curb_position(stop_idx)
	curb.y = D.road_height(curb) + 0.14
	var tangent: Vector3 = D.stop_tangent(stop_idx).normalized()
	var outward := Vector3.UP.cross(tangent).normalized()
	var door := bus.global_position - bus.global_transform.basis.x * 1.48 - bus.global_transform.basis.z * 1.45
	door.y = bus.global_position.y + 0.08

	var start_pos: Vector3
	var mid_pos: Vector3
	var end_pos: Vector3
	if boarding:
		start_pos = curb + tangent * (float(rider_index % 4) * 0.65 - 1.0) + outward * 0.45
		start_pos.y = D.road_height(start_pos) + 0.14
		mid_pos = curb.lerp(door, 0.55)
		end_pos = door
	else:
		start_pos = door
		mid_pos = curb + tangent * (float(rider_index % 3) * 0.45 - 0.3)
		mid_pos.y = D.road_height(mid_pos) + 0.14
		end_pos = mid_pos + tangent * (2.6 + float(rider_index) * 0.5) + outward * 0.55
		end_pos.y = D.road_height(end_pos) + 0.14

	p.global_position = start_pos
	active_walkers.append({
		"node": p,
		"boarding": boarding,
		"p0": start_pos,
		"p1": mid_pos,
		"p2": end_pos,
		"age": 0.0,
		"duration": 0.85 if boarding else 1.85,
		"phase": float(rider_index) * 1.3,
	})

	# Visually trim queue count when boarding
	if boarding and stop_idx < stops.size():
		var cur_count := maxi(0, stops[stop_idx].last_count - 1)
		var q := []
		for k in cur_count:
			q.append({"id": stop_idx * 100 + k + rider_index + 1, "kind": kinds[(k + 1) % kinds.size()], "reserved_for": -1})
		stops[stop_idx].update_display(cur_count, 0, false, q)
		stops[stop_idx].sign_label.visible = false
		stops[stop_idx].booking_marker.visible = false

func _step_walkers(dt: float):
	var keep: Array[Dictionary] = []
	for w in active_walkers:
		if not is_instance_valid(w.node):
			continue
		w.age += dt
		var u: float = clampf(float(w.age) / float(w.duration), 0.0, 1.0)
		var pos: Vector3
		var next_pos: Vector3
		var u2: float = clampf((float(w.age) + 0.05) / float(w.duration), 0.0, 1.0)
		var p0: Vector3 = w.p0
		var p1: Vector3 = w.p1
		var p2: Vector3 = w.p2
		if bool(w.boarding):
			pos = p0.lerp(p2, smoothstep(0.0, 1.0, u))
			next_pos = p0.lerp(p2, smoothstep(0.0, 1.0, u2))
		else:
			if u < 0.42:
				var f: float = u / 0.42
				pos = p0.lerp(p1, smoothstep(0.0, 1.0, f))
			else:
				var f: float = (u - 0.42) / 0.58
				pos = p1.lerp(p2, smoothstep(0.0, 1.0, f))
			if u2 < 0.42:
				next_pos = p0.lerp(p1, smoothstep(0.0, 1.0, u2 / 0.42))
			else:
				next_pos = p1.lerp(p2, smoothstep(0.0, 1.0, (u2 - 0.42) / 0.58))

		# Procedural walk-step bob and gentle sway
		var step_cycle: float = float(w.age) * 11.0 + float(w.phase)
		var bob: float = absf(sin(step_cycle)) * 0.09
		w.node.global_position = pos + Vector3(0.0, bob, 0.0)
		var move_dir: Vector3 = next_pos - pos
		move_dir.y = 0.0
		if move_dir.length_squared() > 0.0004:
			w.node.rotation.y = atan2(-move_dir.x, -move_dir.z)
		w.node.rotation.z = sin(step_cycle) * 0.06

		if u >= 1.0:
			w.node.queue_free()
		else:
			keep.append(w)
	active_walkers = keep

func _apply_night_bus_hook():
	if bus and bus.has_method("set_night_factor"):
		bus.call("set_night_factor", render.night_factor())

func _settle_shot(hour_val: float, wet_val: float, optics: Dictionary):
	render.hour = hour_val
	render.wet = wet_val
	render.set_optics_override(optics)
	render._update_time()
	render._update_lamps()
	_apply_night_bus_hook()
	for _w in 24:
		await process_frame

func _check_clearance(space: PhysicsDirectSpaceState3D, bus_pos: Vector3, cam_pos: Vector3, look_pos: Vector3) -> Dictionary:
	# 1. Sweep camera sightline from target/bus to camera position
	var q := PhysicsShapeQueryParameters3D.new()
	var sphere := SphereShape3D.new()
	sphere.radius = 0.55
	q.shape = sphere
	q.collision_mask = 1
	var anchor := bus_pos + Vector3(0.0, 2.2, 0.0)
	q.transform = Transform3D(Basis.IDENTITY, anchor)
	q.motion = cam_pos - anchor
	var fracs := space.cast_motion(q)
	var cam_blocked := fracs[0] < 0.96

	# 2. Check direct camera overlap inside solid geometry
	var q_pt := PhysicsShapeQueryParameters3D.new()
	var pt_sphere := SphereShape3D.new()
	pt_sphere.radius = 0.65
	q_pt.shape = pt_sphere
	q_pt.collision_mask = 1
	q_pt.transform = Transform3D(Basis.IDENTITY, cam_pos)
	var cam_inside := not space.intersect_shape(q_pt, 1).is_empty()

	# 3. Check inset bus hull overlap against walls/buildings (layer 1)
	var q_bus := PhysicsShapeQueryParameters3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(2.0, 1.8, 4.8)
	q_bus.shape = box
	q_bus.collision_mask = 1
	q_bus.transform = Transform3D(bus.global_transform.basis, bus_pos + Vector3(0.0, 1.85, 0.0))
	var bus_hits := space.intersect_shape(q_bus, 2)
	var bus_wall_hit := false
	for h in bus_hits:
		var collider = h.get("collider")
		if collider and not str(collider.name).begins_with("Surface_") and not str(collider.name).contains("Road"):
			bus_wall_hit = true

	return {
		"cam_blocked": cam_blocked,
		"cam_clearance_frac": fracs[0],
		"cam_inside": cam_inside,
		"bus_wall_hit": bus_wall_hit,
	}

func _visible_blocks(cam_pos: Vector3, cam_fwd: Vector3) -> Array[Dictionary]:
	var hits: Array[Dictionary] = []
	for b in block_nodes:
		var delta: Vector3 = b.center - cam_pos
		var dist := delta.length()
		if dist < 320.0:
			var facing := delta.normalized().dot(cam_fwd)
			if dist < 90.0 or facing > 0.25:
				hits.append({"name": b.name, "dist": dist})
	return hits

func run_director():
	_parse_args()
	if not validate_only and DisplayServer.get_name() == "headless":
		push_error("PvDirector: GPU rendering required unless --validate is passed")
		quit(1)
		return

	var sb := _load_json(storyboard_path)
	if sb.is_empty():
		quit(1)
		return

	_setup_world()
	await physics_frame
	await process_frame

	var abs_out := ProjectSettings.globalize_path(out_dir) if out_dir.begins_with("res://") else out_dir
	DirAccess.make_dir_recursive_absolute(abs_out)

	var shots: Array = sb.get("shots", [])
	var validation_results := {}
	var block_scores := {} # block_name -> {"frames": int, "min_dist": float, "shots": Array}

	for shot_cfg in shots:
		var shot_id := str(shot_cfg.get("id", "shot"))
		if not only_shot.is_empty() and shot_id != only_shot:
			continue

		var duration := float(shot_cfg.get("duration", 8.0))
		var driver := BusDriverScript.new()
		if not driver.setup(shot_cfg.get("route", {}), duration):
			push_error("PvDirector: failed to build route for shot " + shot_id)
			continue

		var rig := CameraRigScript.new()
		rig.setup(shot_cfg)

		_clear_walkers()
		_populate_stops(
			int(shot_cfg.get("seed", 2026)),
			shot_cfg.get("stop_queues", {}),
			bool(shot_cfg.get("show_stop_halos", false))
		)
		_reset_trams(shot_cfg)

		if shot_cfg.has("route_display"):
			bus.set_route_display(str(shot_cfg["route_display"]))
		else:
			bus.set_route_display("中環 · 西營盤")

		if validate_only:
			var dt := 0.2
			var steps := int(ceilf(duration / dt))
			var cam_inside_count := 0
			var cam_blocked_count := 0
			var bus_hit_count := 0
			var issues := []
			var space := world.get_world_3d().direct_space_state
			for s_i in steps + 1:
				var t := minf(float(s_i) * dt, duration)
				var bst := driver.apply_to_bus(bus, t, dt)
				var cst := rig.evaluate(t, dt, bst)
				cam.position = cst.pos
				if cam.position.distance_to(cst.look) > 0.1:
					cam.look_at(cst.look, Vector3.UP)
				var clr := _check_clearance(space, bst.pos, cst.pos, cst.look)
				if clr.cam_inside:
					cam_inside_count += 1
					issues.append({"t": snapped(t, 0.01), "issue": "cam_inside_collider", "cam": [snapped(cst.pos.x, 0.1), snapped(cst.pos.y, 0.1), snapped(cst.pos.z, 0.1)]})
				if clr.cam_blocked:
					cam_blocked_count += 1
				if clr.bus_wall_hit:
					bus_hit_count += 1
					issues.append({"t": snapped(t, 0.01), "issue": "bus_wall_overlap", "bus": [snapped(bst.pos.x, 0.1), snapped(bst.pos.y, 0.1), snapped(bst.pos.z, 0.1)]})
				var cam_fwd: Vector3 = (Vector3(cst.look) - Vector3(cst.pos)).normalized()
				for hb in _visible_blocks(cst.pos, cam_fwd):
					if not block_scores.has(hb.name):
						block_scores[hb.name] = {"frames": 0, "min_dist": 9999.0, "shots": []}
					block_scores[hb.name].frames += 1
					block_scores[hb.name].min_dist = minf(block_scores[hb.name].min_dist, hb.dist)
					if not (shot_id in block_scores[hb.name].shots):
						block_scores[hb.name].shots.append(shot_id)
			validation_results[shot_id] = {
				"duration": duration,
				"route_length_m": snapped(driver.total_length, 0.1),
				"samples": steps + 1,
				"cam_inside_samples": cam_inside_count,
				"cam_occluded_samples": cam_blocked_count,
				"bus_wall_samples": bus_hit_count,
				"issues": issues.slice(0, 12),
			}
			print("VALIDATE shot=", shot_id, " route_m=", snapped(driver.total_length, 0.1), " cam_inside=", cam_inside_count, " cam_occluded=", cam_blocked_count, " bus_hits=", bus_hit_count)
			continue

		# --- GPU Render Pass ---
		var shot_dir := "%s/shots/%s" % [abs_out, shot_id]
		DirAccess.make_dir_recursive_absolute(shot_dir)

		var dt := 1.0 / float(fps)
		var total_frames := int(roundf(duration * float(fps)))
		var t_start := Time.get_ticks_msec()

		# Position bus & camera at t=0 and settle lighting/exposure/probes
		var bst0 := driver.apply_to_bus(bus, 0.0, dt)
		var cst0 := rig.evaluate(0.0, dt, bst0)
		cam.position = cst0.pos
		cam.fov = cst0.fov
		if cam.position.distance_to(cst0.look) > 0.1:
			cam.look_at(cst0.look, Vector3.UP)
		await _settle_shot(cst0.hour, cst0.wet, cst0.optics)
		render.update_tilt_shift(cam.position.distance_to(cst0.look), false)

		var fired_event_idx := 0
		var events: Array[Dictionary] = driver.scheduled_events
		var exported_events := []

		var still_indices := []
		if preview_stills:
			for k in 5:
				still_indices.append(int(roundf(float(total_frames - 1) * float(k) / 4.0)))

		for f in total_frames:
			var t := float(f) * dt
			var bst := driver.apply_to_bus(bus, t, dt)
			var cst := rig.evaluate(t, dt, bst)

			while fired_event_idx < events.size() and float(events[fired_event_idx].t) <= t:
				var ev := events[fired_event_idx]
				fired_event_idx += 1
				exported_events.append(ev)
				if ev.kind == "board":
					_spawn_walker(true, int(ev.stop_idx), int(ev.index))
				elif ev.kind == "alight":
					_spawn_walker(false, int(ev.stop_idx), int(ev.index))

			_step_walkers(dt)
			_step_trams(dt)

			render.hour = cst.hour
			render.wet = cst.wet
			render.set_optics_override(cst.optics)
			render._update_time()
			render._update_lamps()
			_apply_night_bus_hook()

			cam.position = cst.pos
			cam.fov = cst.fov
			if cam.position.distance_to(cst.look) > 0.1:
				cam.look_at(cst.look, Vector3.UP)
			render.update_tilt_shift(cam.position.distance_to(cst.look), false)

			if preview_stills and not (f in still_indices):
				continue

			await process_frame
			RenderingServer.force_draw(false)
			var img := root.get_texture().get_image()
			if img.get_width() != width or img.get_height() != height:
				img.resize(width, height, Image.INTERPOLATE_LANCZOS)
			if preview_stills:
				img.save_png("%s/still_%04d.png" % [shot_dir, f])
			elif save_jpg:
				img.save_jpg("%s/frame_%05d.jpg" % [shot_dir, f], jpg_quality)
			else:
				img.save_png("%s/frame_%05d.png" % [shot_dir, f])

		# Save shot metadata & audio SFX timestamps
		var meta_file := FileAccess.open("%s/meta.json" % shot_dir, FileAccess.WRITE)
		meta_file.store_string(JSON.stringify({
			"id": shot_id,
			"fps": fps,
			"width": width,
			"height": height,
			"frames": total_frames,
			"duration": duration,
			"format": "jpg" if save_jpg else "png",
			"events": exported_events,
		}, "\t"))
		meta_file.close()

		print("SHOT_DONE id=", shot_id, " frames=", total_frames, " fps=", fps, " res=", width, "x", height, " elapsed_ms=", Time.get_ticks_msec() - t_start)

	if validate_only:
		var ranked := []
		for bname in block_scores:
			var entry: Dictionary = block_scores[bname]
			var score := float(entry.frames) / maxf(18.0, float(entry.min_dist))
			ranked.append({
				"block": bname,
				"score": snapped(score, 0.01),
				"samples": entry.frames,
				"min_dist_m": snapped(entry.min_dist, 0.1),
				"shots": entry.shots,
			})
		ranked.sort_custom(func(a, b): return a.score > b.score)

		var rep := FileAccess.open("%s/validation_report.json" % abs_out, FileAccess.WRITE)
		rep.store_string(JSON.stringify({
			"storyboard": storyboard_path,
			"shots": validation_results,
			"priority_blocks": ranked,
		}, "\t"))
		rep.close()
		print("VALIDATION_SAVED ", "%s/validation_report.json" % abs_out, " blocks=", ranked.size())

	quit(0)
