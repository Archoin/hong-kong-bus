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
		var solid:=StaticBody3D.new()
		solid.name="BuildingCollision"
		city.add_child(solid)
		solid.owner=city
		# Convex pieces from build_shells.py, in world metres: the street storeys follow the real cross-section
		# and stay off the carriageway; the full outline starts 5.1 m above the pavement.
		var pieces: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(block.collision))
		for piece in pieces.pieces:
			var vertices:=PackedVector3Array()
			for p in piece.ring:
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
		ResourceSaver.save(collision_scene,collision_path)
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
