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
		var solid:=StaticBody3D.new()
		solid.name="BuildingCollision"
		city.add_child(solid)
		solid.owner=city
		var manifest: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(block.manifest))
		for building in manifest.buildings:
			for piece in building.collision_pieces:
				var vertices:=PackedVector3Array()
				for p in piece:
					vertices.append(Vector3(p[0],building.skirt_bottom,p[1]))
					vertices.append(Vector3(p[0],building.ground+building.built_height,p[1]))
				var shape:=ConvexPolygonShape3D.new()
				shape.points=vertices
				var collider:=CollisionShape3D.new()
				collider.shape=shape
				solid.add_child(collider)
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
