extends RefCounted
# Preview helper: swap the 2 m grid ground for one block's survey ground.
#
# tools/city/build_csdi_roads.py writes <block>_survey_ground.obj (the Lands Department survey
# on a 1 m grid with the CSDI pavement cut out) and records the area it covers in
# <block>_csdi_roads_meta.json ("build_rect_xz"). This adds that mesh and drops the
# Surface_terrain* grid vertices inside the area well below it, so the averaged and
# road-graded 2 m grid cannot show through or cover the survey's retaining walls. It also
# hides the street kit's kerbstones that the build listed as standing off every CSDI kerb.
# Preview scripts only; the game's terrain and collision are unchanged.

const DROP_M := 12.0
const INSET_M := 0.5
const KIT_KERB_REACH_M := 0.2  # kit kerbstones are 0.19 m wide bars on their segment

static func apply_survey_ground(world: Node3D, block_name: String) -> int:
	var meta_p := "res://assets/city/csdi_roads/%s_csdi_roads_meta.json" % block_name
	if not FileAccess.file_exists(meta_p):
		push_warning("No %s; run tools/city/build_csdi_roads.py %s" % [meta_p, block_name])
		return 0
	var meta = JSON.parse_string(FileAccess.get_file_as_string(meta_p))
	if typeof(meta) != TYPE_DICTIONARY or not meta.has("build_rect_xz") or not meta.has("ground_obj"):
		push_warning("%s has no survey ground (old build)" % meta_p)
		return 0
	var ground_mesh = load("res://assets/city/csdi_roads/%s" % str(meta["ground_obj"]))
	if ground_mesh == null:
		push_warning("Survey ground mesh not imported yet: %s" % str(meta["ground_obj"]))
		return 0
	var r: Array = meta["build_rect_xz"]
	var x0 := float(r[0]) + INSET_M
	var z0 := float(r[1]) + INSET_M
	var x1 := float(r[2]) - INSET_M
	var z1 := float(r[3]) - INSET_M

	var gi := MeshInstance3D.new()
	gi.name = "Survey_ground_%s" % block_name
	gi.mesh = ground_mesh
	world.add_child(gi)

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
				if w.x > x0 and w.x < x1 and w.z > z0 and w.z < z1:
					w.y -= DROP_M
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
	print("SURVEY_GROUND block=%s rect=(%.1f, %.1f)-(%.1f, %.1f) grid_vertices_lowered=%d" % [block_name, x0, z0, x1, z1, lowered])
	var segs = meta.get("street_kit_kerbs_hidden_xz")
	if typeof(segs) == TYPE_ARRAY and not segs.is_empty():
		hide_street_kit_kerbs(world, segs)
	return lowered


# New ground: the focus tile and every tile within `radius` tiles, from assets/city/ground/.
# Each <tile>.glb holds the "Roads" and "Ground" meshes in world coordinates, clipped to its
# 100 m tile (tile block_<i>_<j> covers x [100i,100i+100), z [100j,100j+100)). Legacy 2 m grid
# terrain vertices inside a loaded tile are dropped (inset 0.5 m only on edges with no loaded
# neighbour, so tiles meet without a legacy sliver), and the street kit's kerbs listed in
# every loaded tile's meta are hidden (deduplicated). Returns the number of tiles loaded.
const GROUND_DIR := "res://assets/city/ground"

static func tile_ij(block_name: String) -> Vector2i:
	var parts := block_name.split("_")  # block, i, j (i or j may be negative: "block_-1_1")
	if parts.size() != 3:
		return Vector2i(2147483647, 2147483647)
	return Vector2i(int(parts[1]), int(parts[2]))


static func apply_survey_ground_tiles(world: Node3D, block_name: String, radius: int = 2) -> int:
	var c := tile_ij(block_name)
	if c.x == 2147483647:
		push_warning("Not a tile name: %s" % block_name)
		return 0
	var loaded := {}  # Vector2i -> true
	var segs: Array = []
	var seen := {}
	for dj in range(-radius, radius + 1):
		for di in range(-radius, radius + 1):
			var ij := Vector2i(c.x + di, c.y + dj)
			var tname := "block_%d_%d" % [ij.x, ij.y]
			var glb_p := "%s/%s.glb" % [GROUND_DIR, tname]
			if not ResourceLoader.exists(glb_p):
				continue
			var scene = load(glb_p)
			if not (scene is PackedScene):
				push_warning("Ground tile not imported yet: %s" % glb_p)
				continue
			var node: Node = scene.instantiate()
			node.name = "Survey_ground_%s" % tname
			world.add_child(node)
			loaded[ij] = true
			var meta_p := "%s/%s_meta.json" % [GROUND_DIR, tname]
			if FileAccess.file_exists(meta_p):
				var meta = JSON.parse_string(FileAccess.get_file_as_string(meta_p))
				if typeof(meta) == TYPE_DICTIONARY and typeof(meta.get("street_kit_kerbs_hidden_xz")) == TYPE_ARRAY:
					for sg in meta["street_kit_kerbs_hidden_xz"]:
						var key := "%.3f,%.3f,%.3f,%.3f" % [float(sg[0]), float(sg[1]), float(sg[2]), float(sg[3])]
						if not seen.has(key):
							seen[key] = true
							segs.append(sg)
	if loaded.is_empty():
		push_warning("No ground tiles found around %s" % block_name)
		return 0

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
				if (fx <= INSET_M and not loaded.has(ti + Vector2i(-1, 0))) \
						or (fx >= 100.0 - INSET_M and not loaded.has(ti + Vector2i(1, 0))) \
						or (fz <= INSET_M and not loaded.has(ti + Vector2i(0, -1))) \
						or (fz >= 100.0 - INSET_M and not loaded.has(ti + Vector2i(0, 1))):
					continue
				w.y -= DROP_M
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
	print("SURVEY_GROUND_TILES focus=%s radius=%d tiles=%d grid_vertices_lowered=%d" % [block_name, radius, loaded.size(), lowered])
	if not segs.is_empty():
		hide_street_kit_kerbs(world, segs)
	apply_road_paint(world, loaded)
	return loaded.size()


# Yellow lines from the Transport Department's surveyed markings (tools/city/build_road_paint.py). The street kit's own
# yellow paint was offset from OpenStreetMap kerbs and breaks up on the survey ground, so it goes in every tile the new
# paint covers. paint/index.json also lists the tiles that have no yellow lines at all.
static func apply_road_paint(world: Node3D, tiles: Dictionary) -> int:
	var index_p := GROUND_DIR + "/paint/index.json"
	if not FileAccess.file_exists(index_p):
		return 0
	var built: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(index_p))
	var covered := {}
	for ij in tiles:
		var tname := "block_%d_%d" % [ij.x, ij.y]
		if not built.tiles.has(tname):
			continue
		if int(built.tiles[tname]) > 0:
			var scene = load("%s/paint/%s_paint.glb" % [GROUND_DIR, tname])
			if not (scene is PackedScene):
				push_warning("Road paint not imported yet: %s" % tname)
				continue
			var node: Node = scene.instantiate()
			node.name = "Road_paint_%s" % tname
			for mi in node.find_children("*", "MeshInstance3D", true, false):
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			world.add_child(node)
		covered[ij] = true
	var removed := 0
	for node in world.find_children("Paint_*", "MeshInstance3D", true, false):
		var mi := node as MeshInstance3D
		if not (mi.mesh is ArrayMesh):
			continue
		var src: ArrayMesh = mi.mesh
		var out := ArrayMesh.new()
		var changed := false
		for s in src.get_surface_count():
			var arrays: Array = src.surface_get_arrays(s)
			var mat := src.surface_get_material(s)
			if mat != null and "yellow" in mat.resource_name.to_lower() and arrays[Mesh.ARRAY_INDEX] != null:
				var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
				var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
				for k in range(0, idx.size(), 3):
					var w: Vector3 = mi.global_transform * ((verts[idx[k]] + verts[idx[k + 1]] + verts[idx[k + 2]]) / 3.0)
					if covered.has(Vector2i(int(floor(w.x / 100.0)), int(floor(w.z / 100.0)))):
						idx[k + 1] = idx[k]
						idx[k + 2] = idx[k]
						removed += 1
						changed = true
				arrays[Mesh.ARRAY_INDEX] = idx
			out.add_surface_from_arrays(src.surface_get_primitive_type(s), arrays)
			if mat != null:
				out.surface_set_material(s, mat)
		if changed:
			mi.mesh = out
	print("ROAD_PAINT tiles=%d old_yellow_triangles_removed=%d" % [covered.size(), removed])
	return covered.size()


# The street kit's kerbstones follow the old road outline. Where the survey footway now
# runs over one, it sticks up out of the paving: collapse its granite triangles in place.
static func hide_street_kit_kerbs(world: Node3D, segs: Array) -> int:
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	var lines: Array = []
	for sg in segs:
		var a := Vector2(float(sg[0]), float(sg[1]))
		var b := Vector2(float(sg[2]), float(sg[3]))
		lines.append([a, b])
		lo = Vector2(minf(lo.x, minf(a.x, b.x)), minf(lo.y, minf(a.y, b.y)))
		hi = Vector2(maxf(hi.x, maxf(a.x, b.x)), maxf(hi.y, maxf(a.y, b.y)))
	lo -= Vector2.ONE
	hi += Vector2.ONE
	var hidden := 0
	for node in world.find_children("*_Verge", "MeshInstance3D", true, false):
		var mi := node as MeshInstance3D
		if not (mi.mesh is ArrayMesh):
			continue
		var src: ArrayMesh = mi.mesh
		var xf: Transform3D = mi.global_transform
		var out := ArrayMesh.new()
		var changed := false
		for s in src.get_surface_count():
			var arrays: Array = src.surface_get_arrays(s)
			var mat := src.surface_get_material(s)
			if mat != null and "granite" in mat.resource_name.to_lower() and arrays[Mesh.ARRAY_INDEX] != null:
				var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
				var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
				for k in range(0, idx.size(), 3):
					var near := true
					for j in 3:
						var w: Vector3 = xf * verts[idx[k + j]]
						var p := Vector2(w.x, w.z)
						if p.x < lo.x or p.y < lo.y or p.x > hi.x or p.y > hi.y:
							near = false
							break
						var hit := false
						for ln in lines:
							if p.distance_to(Geometry2D.get_closest_point_to_segment(p, ln[0], ln[1])) <= KIT_KERB_REACH_M:
								hit = true
								break
						if not hit:
							near = false
							break
					if near:
						idx[k + 1] = idx[k]
						idx[k + 2] = idx[k]
						hidden += 1
						changed = true
				arrays[Mesh.ARRAY_INDEX] = idx
			out.add_surface_from_arrays(src.surface_get_primitive_type(s), arrays)
			if mat != null:
				out.surface_set_material(out.get_surface_count() - 1, mat)
		if changed:
			mi.mesh = out
	print("STREET_KIT_KERBS_HIDDEN segments=%d triangles=%d" % [segs.size(), hidden])
	return hidden
