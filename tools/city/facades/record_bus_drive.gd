extends SceneTree
# Stage 1 ground review: drive the game's minibus along an OSM route with a chase camera and save frames.
# The bus sits on the NEW ground (assets/city/ground, "Roads" meshes) wherever a ray down from the bus hits
# it within 3 m of the OSM edge height; elsewhere (flyovers, tunnels, no level-0 carriageway) it uses the
# OSM edge height and those metres are counted as "off ground". Steady 40 km/h, 30 fps, 1280x720, 14:30.
#
# Usage (no --headless):
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/record_bus_drive.gd -- \
#     --route harbour|hillside [--buildings] [--max-frames N] [--start-frame N]
#   --buildings   keep the existing building blocks (built before stage 1); without it all are hidden
# Output: captures/ground_checks/drives/<route>_<buildings|ground>/frame_%05d.jpg, drive_seconds.csv,
#   drive_frames.csv, summary.txt; stills (every 10th second) in captures/ground_checks/drives/stills/.
# Route lengths and the CSV are printed at the end. Encode with ffmpeg afterwards (see the task notes).

const RenderModesScript = preload("res://scripts/render_modes.gd")
const TerrainOverrideHelper = preload("res://tools/city/facades/terrain_override_helper.gd")
const D = preload("res://scripts/district.gd")

const FPS := 30.0
const SPEED := 40.0 / 3.6
const DS := SPEED / FPS            # metres per frame
const RAY_LAYER := 1 << 19
const ACCEPT_M := 3.0
const TILE_REACH_M := 150.0
const WHEELBASE := 3.8
const TRACK := 2.2

# Route definitions: waypoint (x, z) snapped to the graph (nearest node on a street of that name),
# street names that are preferred by the shortest path (others cost PENALTY times more).
const ROUTES := {
	"harbour": {
		"desc": "Kennedy Town (Belcher's Street) east along Des Voeux Road West / Central, Queensway, Hennessy Road (Wan Chai)",
		"points": [[-2400.0, 380.0, "Belcher's Street"], [1700.0, 700.0, "Hennessy Road"]],
		"prefer": ["Catchick Street", "Belcher's Street", "Des Voeux Road West", "Des Voeux Road Central", "Queen's Road Central", "Queensway", "Hennessy Road", "Connaught Road West", "Connaught Road Central", "Harcourt Road", "Queen's Road West"],
		"penalty": 4.0,
	},
	"hillside": {
		"desc": "Queen's Road Central (Lok Ku Road end) up Aberdeen Street, Caine Road, Castle Road, Robinson Road, Kotewall Road to Conduit Road",
		"points": [[-109.0, 100.0, "Queen's Road Central"], [-418.0, 485.0, "Conduit Road"]],
		"prefer": ["Ladder Street", "Caine Road", "Robinson Road", "Conduit Road", "Queen's Road Central", "Pok Fu Lam Road", "Hollywood Road", "Shelley Street", "Old Bailey Street", "Peel Street", "Aberdeen Street", "Wyndham Street", "Glenealy", "Kennedy Road", "Garden Road", "Upper Albert Road", "Bonham Road", "Park Road", "Seymour Road", "Hospital Road"],
		"penalty": 1.5,
	},
}

class PrefAStar extends AStar3D:
	var cost_mult := {}   # from * 1048576 + to -> multiplier
	func _compute_cost(a: int, b: int) -> float:
		var m: float = cost_mult.get(a * 1048576 + b, 1.0)
		return get_point_position(a).distance_to(get_point_position(b)) * m
	func _estimate_cost(a: int, b: int) -> float:
		return get_point_position(a).distance_to(get_point_position(b))

func _initialize():
	call_deferred("run_record")

func gauss_smooth(src: PackedFloat32Array, sigma_samples: float) -> PackedFloat32Array:
	var n := src.size()
	var rad := int(ceil(sigma_samples * 3.0))
	var kern := PackedFloat32Array()
	var ks := 0.0
	for k in range(-rad, rad + 1):
		var w := exp(-0.5 * pow(float(k) / sigma_samples, 2.0))
		kern.append(w)
		ks += w
	var out := PackedFloat32Array()
	out.resize(n)
	for i in n:
		var acc := 0.0
		for k in range(-rad, rad + 1):
			acc += src[clampi(i + k, 0, n - 1)] * kern[k + rad]
		out[i] = acc / ks
	return out

func build_route(route_key: String) -> Dictionary:
	var spec: Dictionary = ROUTES[route_key]
	var data := D.map_data()
	var nodes: Array = data.nodes
	var edges: Array = data.edges
	var astar := PrefAStar.new()
	for i in nodes.size():
		astar.add_point(i, D.vector(nodes[i]))
	var prefer: Array = spec.prefer
	var edge_of := {}  # from * 1048576 + to -> edge index
	for k in edges.size():
		var e: Dictionary = edges[k]
		var i := int(e.i)
		var j := int(e.j)
		astar.connect_points(i, j, true)
		var m: float = 1.0 if str(e.name) in prefer else float(spec.penalty)
		astar.cost_mult[i * 1048576 + j] = m
		astar.cost_mult[j * 1048576 + i] = m
		edge_of[i * 1048576 + j] = k
		edge_of[j * 1048576 + i] = k
	var snaps: Array = []
	for p in spec.points:
		var best := -1
		var bd := INF
		for k in edges.size():
			var e: Dictionary = edges[k]
			if str(e.name) != str(p[2]):
				continue
			for nid in [int(e.i), int(e.j)]:
				var q: Array = nodes[nid]
				var d2 := pow(float(q[0]) - float(p[0]), 2.0) + pow(float(q[2]) - float(p[1]), 2.0)
				if d2 < bd:
					bd = d2
					best = nid
		snaps.append(best)
	var ids: PackedInt64Array = PackedInt64Array()
	for s in range(snaps.size() - 1):
		var seg := astar.get_id_path(snaps[s], snaps[s + 1])
		if seg.is_empty():
			push_error("route %s: waypoints %d and %d are not connected" % [route_key, s, s + 1])
			return {}
		if not ids.is_empty():
			seg = seg.slice(1)
		ids.append_array(seg)
	# Raw polyline: node positions with the edge each segment belongs to.
	var raw: Array = []   # [Vector3, edge index of the segment leaving this node]
	for n in ids.size():
		var pos: Vector3 = D.vector(nodes[ids[n]])
		var ek := -1
		if n + 1 < ids.size():
			ek = edge_of[ids[n] * 1048576 + ids[n + 1]]
		else:
			ek = raw[-1][1] if not raw.is_empty() else 0
		raw.append([pos, ek])
	# Resample at DS metres per frame (constant speed).
	var xs := PackedFloat32Array()
	var zs := PackedFloat32Array()
	var ys := PackedFloat32Array()
	var eks := PackedInt32Array()
	var carry := 0.0
	for n in range(raw.size() - 1):
		var a: Vector3 = raw[n][0]
		var b: Vector3 = raw[n + 1][0]
		var seg_len := Vector2(b.x - a.x, b.z - a.z).length()
		if seg_len < 0.001:
			continue
		var s := carry
		while s < seg_len:
			var t := s / seg_len
			xs.append(lerpf(a.x, b.x, t))
			zs.append(lerpf(a.z, b.z, t))
			ys.append(lerpf(a.y, b.y, t))
			eks.append(raw[n][1])
			s += DS
		carry = s - seg_len
	var sig := 3.0 / DS
	var sx := gauss_smooth(xs, sig)
	var sz := gauss_smooth(zs, sig)
	var sy := gauss_smooth(ys, 1.5 / DS)
	var n_s := xs.size()
	# Heading (bus) from the lightly smoothed path; camera heading from a heavier smoothing.
	var yaw := PackedFloat32Array()
	var cam_x := gauss_smooth(xs, 14.0 / DS)
	var cam_z := gauss_smooth(zs, 14.0 / DS)
	var half := maxi(1, int(round(3.0 / DS)))
	var dxs := PackedFloat32Array()
	var dzs := PackedFloat32Array()
	for i in n_s:
		var i0 := maxi(0, i - half)
		var i1 := mini(n_s - 1, i + half)
		dxs.append(sx[i1] - sx[i0])
		dzs.append(sz[i1] - sz[i0])
	dxs = gauss_smooth(dxs, 2.0 / DS)
	dzs = gauss_smooth(dzs, 2.0 / DS)
	# Lane offset: 2.6 m to the left (Hong Kong drives on the left), kept inside the carriageway.
	var offs := PackedFloat32Array()
	for i in n_s:
		var w := float(edges[eks[i]].width)
		offs.append(clampf(minf(2.6, w * 0.5 - 1.55), 0.0, 2.6))
	offs = gauss_smooth(offs, 4.0 / DS)
	var px := PackedFloat32Array()
	var pz := PackedFloat32Array()
	for i in n_s:
		var f := Vector2(dxs[i], dzs[i]).normalized()
		var left := Vector2(-f.y, f.x) * -1.0   # facing (fx, fz): left = (fz, -fx)... see below
		# Godot: left of forward f (x,z) is (f.y, -f.x) when f = (-basis.z) and up = +Y.
		left = Vector2(f.y, -f.x)
		px.append(sx[i] + left.x * offs[i])
		pz.append(sz[i] + left.y * offs[i])
	var names := PackedStringArray()
	var widths := PackedFloat32Array()
	for i in n_s:
		names.append(str(edges[eks[i]].name))
		widths.append(float(edges[eks[i]].width))
	var underpass := PackedByteArray()
	for i in n_s:
		underpass.append(1 if edges[eks[i]].get("underpass", false) else 0)
	print("ROUTE %s: %d graph nodes, %d samples, %.0f m, %.0f s at 40 km/h" % [route_key, ids.size(), n_s, n_s * DS, n_s / FPS])
	return {"sx": sx, "sz": sz, "off": offs, "x": px, "z": pz, "y": sy, "dx": dxs, "dz": dzs, "cx": cam_x, "cz": cam_z, "name": names, "width": widths, "under": underpass, "n": n_s}

func required_tiles(route: Dictionary) -> Dictionary:
	var tiles := {}
	var step := maxi(1, int(round(10.0 / DS)))
	for i in range(0, int(route.n), step):
		for ox in [-TILE_REACH_M, 0.0, TILE_REACH_M]:
			for oz in [-TILE_REACH_M, 0.0, TILE_REACH_M]:
				var t := Vector2i(int(floor((route.x[i] + ox) / 100.0)), int(floor((route.z[i] + oz) / 100.0)))
				tiles[t] = true
	return tiles

# Same job as TerrainOverrideHelper.apply_survey_ground_tiles but for an arbitrary tile set.
func load_ground_tiles(world: Node3D, wanted: Dictionary) -> Dictionary:
	var loaded := {}
	var segs: Array = []
	var seen := {}
	var road_meshes: Array = []
	for ij in wanted.keys():
		var tname := "block_%d_%d" % [ij.x, ij.y]
		var glb_p := "%s/%s.glb" % [TerrainOverrideHelper.GROUND_DIR, tname]
		if not ResourceLoader.exists(glb_p):
			continue
		var scene = load(glb_p)
		if not (scene is PackedScene):
			continue
		var node: Node = scene.instantiate()
		node.name = "Survey_ground_%s" % tname
		world.add_child(node)
		loaded[ij] = true
		for mi in node.find_children("*", "MeshInstance3D", true, false):
			if str(mi.name).begins_with("Roads"):
				road_meshes.append(mi)
		var meta_p := "%s/%s_meta.json" % [TerrainOverrideHelper.GROUND_DIR, tname]
		if FileAccess.file_exists(meta_p):
			var meta = JSON.parse_string(FileAccess.get_file_as_string(meta_p))
			if typeof(meta) == TYPE_DICTIONARY and typeof(meta.get("street_kit_kerbs_hidden_xz")) == TYPE_ARRAY:
				for sg in meta["street_kit_kerbs_hidden_xz"]:
					var key := "%.3f,%.3f,%.3f,%.3f" % [float(sg[0]), float(sg[1]), float(sg[2]), float(sg[3])]
					if not seen.has(key):
						seen[key] = true
						segs.append(sg)
	var inset := TerrainOverrideHelper.INSET_M
	var drop := TerrainOverrideHelper.DROP_M
	var lowered := 0
	for node in world.find_children("Surface_terrain*", "MeshInstance3D", true, false):
		var mi := node as MeshInstance3D
		if not (mi.mesh is ArrayMesh):
			continue
		var src: ArrayMesh = mi.mesh
		var xf: Transform3D = mi.global_transform
		var inv: Transform3D = xf.affine_inverse()
		var out := ArrayMesh.new()
		var changed := false
		for s in src.get_surface_count():
			var arrays: Array = src.surface_get_arrays(s)
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			for k in verts.size():
				var w: Vector3 = xf * verts[k]
				var ti := Vector2i(int(floor(w.x / 100.0)), int(floor(w.z / 100.0)))
				if not loaded.has(ti):
					continue
				var fx := w.x - 100.0 * ti.x
				var fz := w.z - 100.0 * ti.y
				if (fx <= inset and not loaded.has(ti + Vector2i(-1, 0))) \
						or (fx >= 100.0 - inset and not loaded.has(ti + Vector2i(1, 0))) \
						or (fz <= inset and not loaded.has(ti + Vector2i(0, -1))) \
						or (fz >= 100.0 - inset and not loaded.has(ti + Vector2i(0, 1))):
					continue
				w.y -= drop
				verts[k] = inv * w
				lowered += 1
				changed = true
			arrays[Mesh.ARRAY_VERTEX] = verts
			out.add_surface_from_arrays(src.surface_get_primitive_type(s), arrays)
			var mat := src.surface_get_material(s)
			if mat != null:
				out.surface_set_material(out.get_surface_count() - 1, mat)
		if changed:
			mi.mesh = out
	print("SURVEY_GROUND_TILES loaded=%d (of %d wanted) grid_vertices_lowered=%d road_meshes=%d" % [loaded.size(), wanted.size(), lowered, road_meshes.size()])
	if not segs.is_empty():
		TerrainOverrideHelper.hide_street_kit_kerbs(world, segs)
	# Exact collision on every "Roads" mesh, on a private layer, for the bus-height rays.
	for mi in road_meshes:
		var m: MeshInstance3D = mi
		var body := StaticBody3D.new()
		body.collision_layer = RAY_LAYER
		body.collision_mask = 0
		var shape := ConcavePolygonShape3D.new()
		shape.set_faces(m.mesh.get_faces())
		var cs := CollisionShape3D.new()
		cs.shape = shape
		body.add_child(cs)
		m.add_child(body)
	return loaded

# The OSM centreline of a divided road lies on the central reserve, so a fixed lane offset can leave the bus
# on the "Ground" mesh. Per sample, pick the lateral offset closest to the nominal left-lane offset whose
# centre and both sides (+-1.25 m) hit a "Roads" mesh within 3 m of the OSM height; smooth the result.
# Where no such offset exists the nominal offset is kept (the bus then runs on the OSM height).
func refine_offsets(route: Dictionary, space: PhysicsDirectSpaceState3D):
	var cands: Array = []
	var c := -4.0
	while c <= 16.0:
		cands.append(c)
		c += 0.35
	var nominal := 2.6
	cands.sort_custom(func(a, b): return absf(a - nominal) < absf(b - nominal))
	var n: int = route.n
	var offs := PackedFloat32Array()
	var found := 0
	for i in n:
		var f2 := Vector2(route.dx[i], route.dz[i]).normalized()
		var left := Vector2(f2.y, -f2.x)
		var best: float = route.off[i]
		var ok := false
		for cc in cands:
			var ccf: float = cc
			var okc := true
			for lat in [0.0, -1.25, 1.25]:
				var o: float = ccf + lat
				var h := ground_hit(space, route.sx[i] + left.x * o, route.sz[i] + left.y * o, route.y[i])
				if is_nan(h):
					okc = false
					break
			if okc:
				best = ccf
				ok = true
				break
		if ok:
			found += 1
		offs.append(best)
	offs = gauss_smooth(offs, 5.0 / DS)
	var px := PackedFloat32Array()
	var pz := PackedFloat32Array()
	for i in n:
		var f2 := Vector2(route.dx[i], route.dz[i]).normalized()
		px.append(route.sx[i] + f2.y * offs[i])
		pz.append(route.sz[i] - f2.x * offs[i])
	route.x = px
	route.z = pz
	route.off = offs
	print("LANE_OFFSETS carriageway found for %d of %d samples" % [found, n])

func ground_hit(space: PhysicsDirectSpaceState3D, x: float, z: float, osm_y: float) -> float:
	var q := PhysicsRayQueryParameters3D.create(Vector3(x, osm_y + ACCEPT_M + 0.5, z), Vector3(x, osm_y - ACCEPT_M - 0.5, z), RAY_LAYER)
	var hit := space.intersect_ray(q)
	if hit.is_empty():
		return NAN
	var hy: float = hit.position.y
	if absf(hy - osm_y) > ACCEPT_M:
		return NAN
	return hy

func run_record():
	if DisplayServer.get_name() == "headless":
		push_error("record_bus_drive.gd requires rendering (do not pass --headless)")
		quit(1)
		return
	var route_key := ""
	var buildings := false
	var max_frames := 1 << 30
	var start_frame := 0
	var ua := OS.get_cmdline_user_args()
	var ai := 0
	while ai < ua.size():
		var a: String = ua[ai]
		if a == "--route" and ai + 1 < ua.size():
			route_key = ua[ai + 1]; ai += 2
		elif a == "--max-frames" and ai + 1 < ua.size():
			max_frames = int(ua[ai + 1]); ai += 2
		elif a == "--start-frame" and ai + 1 < ua.size():
			start_frame = int(ua[ai + 1]); ai += 2
		elif a == "--buildings":
			buildings = true; ai += 1
		else:
			ai += 1
	if not ROUTES.has(route_key):
		push_error("--route must be one of %s" % str(ROUTES.keys()))
		quit(1)
		return
	var mode := "buildings" if buildings else "ground"
	var t_start := Time.get_ticks_msec()
	var route := build_route(route_key)
	if route.is_empty():
		quit(1)
		return
	var n: int = mini(int(route.n), max_frames)

	DisplayServer.window_set_size(Vector2i(1280, 720))
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(1280, 720)
	await process_frame
	var out_root := ProjectSettings.globalize_path("res://captures/ground_checks/drives")
	var frames_dir := "%s/%s_%s" % [out_root, route_key, mode]
	var stills_dir := "%s/stills" % out_root
	DirAccess.make_dir_recursive_absolute(frames_dir)
	DirAccess.make_dir_recursive_absolute(stills_dir)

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
	var loaded := load_ground_tiles(world, required_tiles(route))
	if not buildings:
		for child in blocks.get_children():
			if str(child.name).begins_with("block_"):
				child.visible = false

	var bus := Minibus.new()
	bus.name = "DriveMinibus"
	bus.controlled = false
	bus.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	bus.collision_layer = 0
	bus.collision_mask = 0
	world.add_child(bus)
	render.player_anchor = bus
	var cam := Camera3D.new()
	cam.near = 0.2
	cam.far = 3000.0
	cam.fov = 66.0
	world.add_child(cam)
	cam.current = true
	await physics_frame
	await physics_frame
	var space: PhysicsDirectSpaceState3D = world.get_world_3d().direct_space_state
	refine_offsets(route, space)

	var fcsv := FileAccess.open("%s/drive_frames.csv" % frames_dir, FileAccess.WRITE)
	fcsv.store_line("frame,x,z,road,source,osm_y,old_y,new_y,bus_y,pitch_deg,roll_deg")
	var scsv := FileAccess.open("%s/drive_seconds.csv" % frames_dir, FileAccess.WRITE)
	scsv.store_line("sec,x,z,road,source,osm_y,old_drive_y,new_ground_y,old_minus_new,bus_y")

	var cam_y := NAN
	var cam_fwd := Vector3.FORWARD
	var pitch_f := 0.0
	var roll_f := 0.0
	var ground_frames := 0
	var osm_frames := 0
	var diffs: Array = []
	for _w in 10:
		await process_frame
	print("RECORD_START route=%s mode=%s frames=%d setup=%.1fs" % [route_key, mode, n, (Time.get_ticks_msec() - t_start) / 1000.0])
	var t_loop := Time.get_ticks_msec()
	for f in range(start_frame, n + 1):
		# One frame behind: the texture now holds what was rendered for frame f-1's transforms.
		if f > start_frame:
			var fi := f - 1
			var path := "%s/frame_%05d.jpg" % [frames_dir, fi]
			root.get_texture().get_image().save_jpg(path, 0.88)
			if fi % 300 == 0:
				DirAccess.copy_absolute(path, "%s/%s_%s_%d.jpg" % [stills_dir, route_key, mode, fi / 30])
		if f >= n:
			break
		if f % 300 == 0 and f > start_frame:
			print("PROGRESS frame %d/%d  %.1f fps" % [f, n, float(f - start_frame) / ((Time.get_ticks_msec() - t_loop) / 1000.0)])
		var x: float = route.x[f]
		var z: float = route.z[f]
		var osm_y: float = route.y[f]
		var f2 := Vector2(route.dx[f], route.dz[f]).normalized()
		var fwd := Vector3(f2.x, 0, f2.y)
		var right := fwd.cross(Vector3.UP)
		# Rays: centre and four wheels.
		var hc := ground_hit(space, x, z, osm_y)
		var source := "ground" if not is_nan(hc) else "osm"
		var bus_y := osm_y if is_nan(hc) else hc
		var pitch := 0.0
		var roll := 0.0
		if not is_nan(hc):
			var wf_l := ground_hit(space, x + (fwd * WHEELBASE * 0.5 - right * TRACK * 0.5).x, z + (fwd * WHEELBASE * 0.5 - right * TRACK * 0.5).z, osm_y)
			var wf_r := ground_hit(space, x + (fwd * WHEELBASE * 0.5 + right * TRACK * 0.5).x, z + (fwd * WHEELBASE * 0.5 + right * TRACK * 0.5).z, osm_y)
			var wr_l := ground_hit(space, x + (-fwd * WHEELBASE * 0.5 - right * TRACK * 0.5).x, z + (-fwd * WHEELBASE * 0.5 - right * TRACK * 0.5).z, osm_y)
			var wr_r := ground_hit(space, x + (-fwd * WHEELBASE * 0.5 + right * TRACK * 0.5).x, z + (-fwd * WHEELBASE * 0.5 + right * TRACK * 0.5).z, osm_y)
			if not (is_nan(wf_l) or is_nan(wf_r) or is_nan(wr_l) or is_nan(wr_r)):
				var yf := (wf_l + wf_r) * 0.5
				var yr := (wr_l + wr_r) * 0.5
				pitch = atan2(yf - yr, WHEELBASE)
				roll = atan2((wf_r + wr_r) * 0.5 - (wf_l + wr_l) * 0.5, TRACK)
				bus_y = (yf + yr) * 0.5
		pitch_f = lerpf(pitch_f, pitch, 0.35)
		roll_f = lerpf(roll_f, roll, 0.35)
		var yaw_basis := Basis.looking_at(fwd, Vector3.UP)
		var basis := yaw_basis * Basis(Vector3.RIGHT, pitch_f) * Basis(Vector3.BACK, roll_f)
		bus.global_transform = Transform3D(basis, Vector3(x, bus_y, z))
		# Chase camera on the heavily smoothed path, height low-passed like the game's camera.
		var cf := Vector3(route.cx[mini(f + 1, int(route.n) - 1)] - route.cx[maxi(f - 1, 0)], 0, route.cz[mini(f + 1, int(route.n) - 1)] - route.cz[maxi(f - 1, 0)]).normalized()
		cam_fwd = cf if f == start_frame else cam_fwd.slerp(cf, 0.15).normalized()
		if is_nan(cam_y):
			cam_y = bus_y
		cam_y = lerpf(cam_y, bus_y, 1.0 - exp(-4.0 / FPS))
		var anchor := Vector3(x, cam_y, z)
		cam.global_position = anchor - cam_fwd * 12.5 + Vector3(0, 5.5, 0)
		cam.look_at(Vector3(x, cam_y, z) + cam_fwd * 6.0 + Vector3(0, 1.7, 0), Vector3.UP)
		var old_y := D.drive_height(Vector3(x, osm_y, z))
		if source == "ground":
			ground_frames += 1
			diffs.append(absf(old_y - hc))
		else:
			osm_frames += 1
		var nm: String = route.name[f]
		fcsv.store_line("%d,%.2f,%.2f,%s,%s,%.3f,%.3f,%.3f,%.3f,%.2f,%.2f" % [f, x, z, nm.replace(",", ";"), source, osm_y, old_y, hc if not is_nan(hc) else -9999.0, bus_y, rad_to_deg(pitch_f), rad_to_deg(roll_f)])
		if f % 30 == 0:
			scsv.store_line("%d,%.2f,%.2f,%s,%s,%.3f,%.3f,%s,%s,%.3f" % [f / 30, x, z, nm.replace(",", ";"), source, osm_y, old_y, ("%.3f" % hc) if not is_nan(hc) else "", ("%.3f" % (old_y - hc)) if not is_nan(hc) else "", bus_y])
		await process_frame
	fcsv.close()
	scsv.close()
	diffs.sort()
	var p95: float = diffs[int(diffs.size() * 0.95)] if not diffs.is_empty() else 0.0
	var mx: float = diffs[-1] if not diffs.is_empty() else 0.0
	var summary := "route=%s mode=%s desc=\"%s\"\nframes=%d length_m=%.0f duration_s=%.1f tiles_loaded=%d\nground_frames=%d (%.1f s, %.0f m) osm_frames=%d (%.1f s, %.0f m)\nold_vs_new |dy| on ground: max=%.2f p95=%.2f m\nloop_seconds=%.0f total_seconds=%.0f\n" % [route_key, mode, ROUTES[route_key].desc, n, n * DS, n / FPS, loaded.size(), ground_frames, ground_frames / FPS, ground_frames * DS, osm_frames, osm_frames / FPS, osm_frames * DS, mx, p95, (Time.get_ticks_msec() - t_loop) / 1000.0, (Time.get_ticks_msec() - t_start) / 1000.0]
	var sf := FileAccess.open("%s/summary.txt" % frames_dir, FileAccess.WRITE)
	sf.store_string(summary)
	sf.close()
	print("DRIVE_COMPLETE\n" + summary)
	quit(0)
