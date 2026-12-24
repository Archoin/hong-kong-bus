extends SceneTree

# Deterministic GPU PV Director for Neon Bus: Hong Kong (香港小巴飛車).
# Executes modular Free Roam PBR + Tilt-Shift shots from storyboard.json,
# writes numbered frames at fixed timestep, exports SFX event timings,
# and supports --validate (clearance sweep + visible block ranking).
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/pv/pv_director.gd -- \
#     --storyboard=tools/pv/storyboard.json --shot=01_botw_harbour_reveal --fps=30 --width=1280 --height=720
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/pv/pv_director.gd -- --validate

const D = preload("res://scripts/district.gd")
const RenderModesScript = preload("res://scripts/render_modes.gd")
const BusDriverScript = preload("res://tools/pv/pv_bus_driver.gd")
const CameraRigScript = preload("res://tools/pv/pv_camera_rig.gd")

class GameShim:
	extends Node3D
	var state := "roam"
	var player: Minibus

var storyboard_path := "res://tools/pv/storyboard.json"
var only_shot := ""
var out_dir := "res://captures/pv"
var fps := 60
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
var traffic := preload("res://tools/pv/pv_traffic.gd").new()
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
	bus.set_physics_process(false) # The fixed-step driver owns door, wheels and suspension.
	# Include lettering in the opaque pass sampled by the tilt-shift shader.
	for label in bus.find_children("*", "Label3D", true, false):
		label.alpha_cut = Label3D.ALPHA_CUT_DISCARD
		label.alpha_scissor_threshold = .4
	bus.route_display.position.z = -2.355
	bus.route_display.pixel_size = .0052
	bus.rear_label.pixel_size = .00435
	bus.reset_at(D.SPAWN_POSITION, D.SPAWN_HEADING)
	bus.apply_livery(Color("c43d38"), 19)
	# Keep the finite streetlamp pool stationary for the entire take.
	render.player_anchor = Node3D.new()
	world.add_child(render.player_anchor)

	game_shim = GameShim.new()
	game_shim.player = bus
	world.add_child(game_shim)

	trams = AmbientTrams.new()
	trams.game = game_shim
	trams.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	world.add_child(trams)
	trams.set_physics_process(false) # Stepped manually at fixed dt for determinism
	world.add_child(traffic)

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
	cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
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
		entry.pv_start = fposmod(entry.length * frac, entry.length)
		entry.travel = entry.pv_start
		entry.speed = 7.2
		entry.dwell = 0.0
		_place_tram(entry)

func _tram_point(entry: Dictionary, station: float) -> Vector3:
	var distances: Array = entry.distances
	var i := clampi(distances.bsearch(station), 1, distances.size()-1)
	var u := clampf((station-distances[i-1]) / maxf(.001, distances[i]-distances[i-1]), 0, 1)
	return entry.points[i-1].lerp(entry.points[i], u)

func _place_tram(entry: Dictionary):
	# The raw polyline has very short segments at turnouts. Orient along
	# the chord between both axles to keep a rigid car through each bend.
	var a := _tram_point(entry, entry.travel - 1.9)
	var b := _tram_point(entry, entry.travel + 1.9)
	entry.body.position = (a+b)*.5
	if a.distance_squared_to(b) > .01:
		entry.body.look_at(b, Vector3.UP)

func _step_trams(t: float):
	if trams == null:
		return
	for entry in trams.fleet:
		entry.travel = fposmod(entry.pv_start + 7.2 * t, entry.length)
		_place_tram(entry)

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
	# Move the actual front rider out of the queue so the remaining riders
	# keep their positions, outfits and accessories during the shot.
	var p: Node3D
	if boarding and stop_idx < stops.size() and stops[stop_idx].people.get_child_count() > 0:
		p = stops[stop_idx].people.get_child(-1)
		p.reparent(world, true)
		stops[stop_idx].last_count -= 1
	else:
		p = BusStopVisual.person(rider_index % 6, kind)
		world.add_child(p)
		p.global_position = D.stop_curb_position(stop_idx)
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
		start_pos = p.global_position
		start_pos.y = D.road_height(start_pos) + 0.14
		mid_pos = curb.lerp(door, 0.55)
		end_pos = door
	else:
		start_pos = door
		mid_pos = curb + tangent * (float(rider_index % 3) * 0.4 + 1.0)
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
	# Eye adaptation is slow and follows the clock: let it finish here, or each render starts at another brightness.
	var eye: CameraAttributes = render._camera_attributes
	var speed: float = eye.auto_exposure_speed
	eye.auto_exposure_speed = 10.0
	for _w in 90:
		await process_frame
	eye.auto_exposure_speed = speed

func _check_clearance(space: PhysicsDirectSpaceState3D, bus_pos: Vector3, cam_pos: Vector3, anchor: Vector3) -> Dictionary:
	# 1. Sweep camera sightline from target/bus to camera position
	var q := PhysicsShapeQueryParameters3D.new()
	var sphere := SphereShape3D.new()
	sphere.radius = 0.55
	q.shape = sphere
	q.collision_mask = 1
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
	for tram in trams.fleet:
		var local: Vector3 = tram.body.to_local(cam_pos)
		if absf(local.x) < 1.4 and absf(local.z) < 4.15 and local.y < 4.95:
			cam_inside = true

	# 3. Full gameplay hull footprint, with a small gap to the driving surface.
	var q_bus := PhysicsShapeQueryParameters3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(2.5, 2.37, 5.9)
	q_bus.shape = box
	q_bus.collision_mask = 1
	# Tilt the hull with the road, or its lower edge digs into steep streets.
	var hull_fwd := -bus.global_transform.basis.z
	var rise := D.road_height(bus_pos + hull_fwd * 2.95) - D.road_height(bus_pos - hull_fwd * 2.95)
	var hull_basis := bus.global_transform.basis * Basis(Vector3.RIGHT, atan2(rise, 5.9))
	q_bus.transform = Transform3D(hull_basis, bus_pos + hull_basis.y * 1.54)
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
		"tram_hit": _tram_overlap(bus_pos),

	}

# The trams are manually animated, so a physics query between ticks would
# see their old transforms. Test both oriented rectangles on their four axes.
func _tram_overlap(pos: Vector3) -> bool:
	for tram in trams.fleet:
		var body: Node3D = tram.body
		var delta := body.position - pos
		if absf(delta.y) > 3.5 or delta.length_squared() > 64: continue
		var a := bus.basis
		var b := body.basis
		var separated := false
		for axis: Vector3 in [a.x, a.z, b.x, b.z]:
			var radius := 1.25*absf(a.x.dot(axis)) + 3.05*absf(a.z.dot(axis)) + 1.12*absf(b.x.dot(axis)) + 3.88*absf(b.z.dot(axis))
			if absf(delta.dot(axis)) > radius:
				separated = true
				break
		if not separated: return true
	return false

func _visible_blocks(cam_pos: Vector3, cam_fwd: Vector3, reach: float) -> Array[Dictionary]:
	var hits: Array[Dictionary] = []
	for b in block_nodes:
		var delta: Vector3 = b.center - cam_pos
		var dist := delta.length()
		if dist < reach:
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
			quit(1)
			return

		var rig := CameraRigScript.new()
		rig.setup(shot_cfg)

		_clear_walkers()
		_populate_stops(
			int(shot_cfg.get("seed", 2026)),
			shot_cfg.get("stop_queues", {}),
			bool(shot_cfg.get("show_stop_halos", false))
		)
		_reset_trams(shot_cfg)
		traffic.reset(shot_cfg.get("traffic", []))

		if shot_cfg.has("route_display"):
			bus.set_route_display(str(shot_cfg["route_display"]))
		else:
			bus.set_route_display("中環 · 西營盤")

		if validate_only:
			var dt := 1.0 / fps
			var steps := int(ceilf(duration / dt))
			var cam_inside_count := 0
			var cam_blocked_count := 0
			var bus_hit_count := 0
			var tram_hit_count := 0
			var traffic_hits := 0
			var issues := []
			var space := world.get_world_3d().direct_space_state
			for s_i in steps + 1:
				var t := minf(float(s_i) * dt, duration)
				var bst := driver.apply_to_bus(bus, t, dt)
				traffic.seek(t)
				var cst := rig.evaluate(t, dt, bst)
				cam.position = cst.pos
				if cam.position.distance_to(cst.look) > 0.1:
					cam.look_at(cst.look, Vector3.UP)
				_step_trams(t)
				# The skyline insert is framed on the tower, with the bus
				# behind the piers. Driving shots must keep the bus visible.
				var target: Vector3 = bst.pos + Vector3.UP * 2.2
				if shot_cfg.has("sightline_target"):
					var marker: Array = shot_cfg.sightline_target
					target = Vector3(marker[0], marker[1], marker[2])
				var clr := _check_clearance(space, bst.pos, cst.pos, target)
				var conflict := traffic.check(bus, cst.pos, space)
				if conflict != "":
					traffic_hits += 1
					issues.append({"t": snapped(t,.01), "issue": conflict})
				if clr.cam_inside:
					cam_inside_count += 1
					issues.append({"t": snapped(t, 0.01), "issue": "cam_inside_collider", "cam": [snapped(cst.pos.x, 0.1), snapped(cst.pos.y, 0.1), snapped(cst.pos.z, 0.1)]})
				if clr.cam_blocked:
					cam_blocked_count += 1
					issues.append({"t": snapped(t,.01), "issue": "cam_occluded", "cam": str(cst.pos), "target": str(target)})
				if clr.tram_hit:
					tram_hit_count += 1
					issues.append({"t": snapped(t,.01), "issue": "tram_overlap", "bus": str(bst.pos)})
				if clr.bus_wall_hit:
					bus_hit_count += 1
					issues.append({"t": snapped(t, 0.01), "issue": "bus_wall_overlap", "bus": [snapped(bst.pos.x, 0.1), snapped(bst.pos.y, 0.1), snapped(bst.pos.z, 0.1)]})
				var cam_fwd: Vector3 = (Vector3(cst.look) - Vector3(cst.pos)).normalized()
				for hb in _visible_blocks(cst.pos, cam_fwd, 1450.0 if shot_cfg.has("sightline_target") else 320.0):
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
				"sightline_target": shot_cfg.get("sightline_target", "bus"),
				"cam_inside_samples": cam_inside_count,
				"cam_occluded_samples": cam_blocked_count,
				"bus_wall_samples": bus_hit_count,
				"tram_samples": tram_hit_count,
				"traffic_samples": traffic_hits,
				"issues": issues.slice(0, 12),
			}
			print("VALIDATE shot=", shot_id, " route_m=", snapped(driver.total_length, 0.1), " cam_inside=", cam_inside_count, " cam_occluded=", cam_blocked_count, " bus_hits=", bus_hit_count, " tram_hits=", tram_hit_count, " traffic_hits=", traffic_hits)
			continue

		# --- GPU Render Pass ---
		var shot_dir := "%s/shots/%s" % [abs_out, shot_id]
		DirAccess.make_dir_recursive_absolute(shot_dir)

		var dt := 1.0 / float(fps)
		var total_frames := int(roundf(duration * float(fps)))
		var t_start := Time.get_ticks_msec()

		# Position bus & camera at t=0 and settle lighting/exposure/probes
		render.player_anchor.global_position = driver.sample_state(duration * 0.5).pos
		# Screen-edge disocclusion can produce single-frame reflections on
		# moving wet roads. Use the corridor probes throughout a wet take.
		var wet_take := float(shot_cfg.get("wet", 0.0)) > 0.0
		for key in shot_cfg.camera_keyframes:
			if float(key.get("wet", 0.0)) > 0.0:
				wet_take = true
		render._pbr_env.ssr_enabled = not wet_take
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
			traffic.seek(t)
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
			_step_trams(t)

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
			var save_error: Error
			if preview_stills:
				save_error = img.save_png("%s/still_%04d.png" % [shot_dir, f])
			elif save_jpg:
				save_error = img.save_jpg("%s/frame_%05d.jpg" % [shot_dir, f], jpg_quality)
			else:
				save_error = img.save_png("%s/frame_%05d.png" % [shot_dir, f])

			if save_error != OK:
				push_error("Could not write frame %s/%d (%s)" % [shot_id, f, error_string(save_error)])
				quit(1)
				return

		# Save shot metadata & audio SFX timestamps
		if preview_stills:
			print("STILLS_DONE ", shot_id)
			continue
		var meta_file := FileAccess.open("%s/meta.json" % shot_dir, FileAccess.WRITE)
		if meta_file == null:
			push_error("Could not write metadata for " + shot_id)
			quit(1)
			return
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
		if rep == null:
			push_error("Could not save clearance report in " + abs_out)
			quit(1)
			return
		rep.store_string(JSON.stringify({
			"storyboard": storyboard_path,
			"shots": validation_results,
			"priority_blocks": ranked,
		}, "\t"))
		rep.close()
		print("VALIDATION_SAVED ", "%s/validation_report.json" % abs_out, " blocks=", ranked.size())


	# Release probes and cached render targets before shutting down Metal.
	world.queue_free()
	await process_frame
	await process_frame
	quit(0)
