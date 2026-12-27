extends SceneTree
# Small scene of GLB instances; build with rendering enabled.
const D = preload("res://scripts/district.gd")
func _initialize(): call_deferred("build")
func build():
	if DisplayServer.get_name()=="headless":
		push_error("Assembly requires rendering")
		quit(1)
		return
	var index: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/city_index.json"))
	DirAccess.make_dir_recursive_absolute("res://assets/city/collision")
	var city := Node3D.new()
	city.name="DistrictBlocks"
	for block in index.blocks:
		var scene: PackedScene=load(block.path)
		var instance:=scene.instantiate()
		city.add_child(instance)
		instance.name=block.name
		instance.owner=city
		instance.position=D.vector(block.center)
		var shells: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(block.manifest))
		# Tall blocks stay on the skyline across the harbour; low ones drop out sooner.
		var top:=0.0
		for building in shells.buildings:top=maxf(top,float(building.top)-float(shells.center[1]))
		for geometry in instance.find_children("*","GeometryInstance3D",true,false):
			geometry.visibility_range_end=clampf(1400+18*top,1600,7000)
			geometry.visibility_range_end_margin=120
			geometry.visibility_range_fade_mode=GeometryInstance3D.VISIBILITY_RANGE_FADE_SELF
		# Detailed meshes for the levels near the player (tools/city/build_near.py); the shell above is then the far level.
		var near_path: String = "res://assets/city/near/%s.glb" % block.name
		if ResourceLoader.exists(near_path):
			var detail: Node3D = load(near_path).instantiate()
			detail.set_script(load("res://scripts/city_lod.gd"))
			instance.add_child(detail)
			detail.name = "Detail"
			detail.owner = city
		# Shopfront and sign layers (tools/city/build_frontage.py). The index entry may be rewritten by build_shells.py
		# without these keys, so the files beside the shells count too. They hide sooner than the shells: shops beyond
		# 350 m, street goods beyond 170 m, measured from the middle of the block (up to 70 m from its corners).
		for layer in ["shops", "signs"]:
			var layer_path: String = String(block.get(layer, ""))
			if layer_path == "":
				layer_path = "res://assets/city/frontage/%s_%s.glb" % [block.name, layer]
			if not ResourceLoader.exists(layer_path):
				continue
			var layer_scene: PackedScene = load(layer_path)
			var layer_node := layer_scene.instantiate()
			instance.add_child(layer_node)
			layer_node.name = layer.capitalize()
			layer_node.owner = city
			for geometry in layer_node.find_children("*", "GeometryInstance3D", true, false):
				var is_goods := String(geometry.name) == "Goods"
				geometry.visibility_range_end = 170.0 if is_goods else 350.0
				geometry.visibility_range_end_margin = 20.0
				geometry.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_SELF
				geometry.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		# Building sites on empty lots (tools/city/build_sites.py) and stone walls along streets (tools/city/build_street_walls.py).
		for part in ["sites", "walls"]:
			var part_path: String = "res://assets/city/%s/%s.glb" % [part, block.name]
			if ResourceLoader.exists(part_path):
				var part_node: Node = load(part_path).instantiate()
				instance.add_child(part_node)
				part_node.name = part.capitalize()
				part_node.owner = city
		var solid:=StaticBody3D.new()
		solid.name="BuildingCollision"
		city.add_child(solid)
		solid.owner=city
		# Convex pieces from build_shells.py, in world metres: the street storeys follow the real cross-section
		# and stay off the carriageway; the full outline starts 5.1 m above the pavement.
		var near_pieces: String = "res://assets/city/near/%s_collision.json" % block.name      # the same pieces, with the shop fronts of the detailed mesh
		var pieces: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(near_pieces if FileAccess.file_exists(near_pieces) else String(block.collision)))
		for part in ["sites", "walls"]:
			var part_pieces := "res://assets/city/%s/%s_collision.json" % [part, block.name]
			if FileAccess.file_exists(part_pieces):
				pieces.pieces.append_array(JSON.parse_string(FileAccess.get_file_as_string(part_pieces)).pieces)
		for piece in pieces.pieces:
			var vertices:=PackedVector3Array()
			for p in clean_ring(piece.ring):
				vertices.append(Vector3(p[0],piece.y0,p[1]))
				vertices.append(Vector3(p[0],piece.y1,p[1]))
			var shape:=ConvexPolygonShape3D.new()
			shape.points=vertices
			var collider:=CollisionShape3D.new()
			collider.shape=shape
			collider.name=String(piece.building).substr(1,10)
			solid.add_child(collider,true)
			collider.owner=solid

		var collision_scene:=PackedScene.new()
		collision_scene.pack(solid)
		var collision_path:String="res://assets/city/collision/%s.scn"%block.name
		# Compressed, and only written when a shape changed: every save draws new ids, which git would store as a new file.
		if not same_shapes(collision_path,solid): ResourceSaver.save(collision_scene,collision_path,ResourceSaver.FLAG_COMPRESS)
		city.remove_child(solid)
		solid.free()
		var collision_instance:Node=load(collision_path).instantiate()
		city.add_child(collision_instance)
		collision_instance.name=block.name+"_collision"
		collision_instance.owner=city

	var packed:=PackedScene.new()
	packed.pack(city)
	ResourceSaver.save(packed,"res://scenes/city/district_blocks.tscn")
	city.free()
	print("CITY_ASSEMBLED")
	quit()

func same_shapes(path: String, solid: Node) -> bool:
	if not ResourceLoader.exists(path): return false
	var old: Node=(load(path) as PackedScene).instantiate()
	var same:=old.get_child_count()==solid.get_child_count()
	for i in solid.get_child_count():
		if not same: break
		var a:=old.get_child(i) as CollisionShape3D
		var b:=solid.get_child(i) as CollisionShape3D
		same=a!=null and a.name==b.name and (a.shape as ConvexPolygonShape3D).points==(b.shape as ConvexPolygonShape3D).points
	old.free()
	return same

# The convex outline of a piece without points that hardly bend it. The rings are rounded to a centimetre, which leaves
# doubled corners, and the physics engine refuses such a hull (the wall would then not be solid).
func clean_ring(ring: Array) -> PackedVector2Array:
	var points:=PackedVector2Array()
	for p in ring: points.append(Vector2(p[0],p[1]))
	var hull:=Geometry2D.convex_hull(points) # closed: the first point again at the end
	hull.remove_at(hull.size()-1)
	var k:=0
	while k<hull.size() and hull.size()>3:
		var a:=hull[posmod(k-1,hull.size())]
		var b:=hull[(k+1)%hull.size()]
		if Geometry2D.get_closest_point_to_segment(hull[k],a,b).distance_to(hull[k])<.015: hull.remove_at(k)
		else: k+=1
	return hull
