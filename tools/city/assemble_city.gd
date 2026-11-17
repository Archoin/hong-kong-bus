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
		for building in block.buildings:
			var points:=PackedVector2Array()
			for p in building.footprint: points.append(Vector2(p[0],p[1]))
			var indices:=Geometry2D.triangulate_polygon(points)
			for i in range(0,indices.size(),3):
				var vertices:=PackedVector3Array()
				for j in 3:
					var p:=points[indices[i+j]]
					vertices.append(Vector3(p.x,building.ground-3.5,p.y))
					vertices.append(Vector3(p.x,building.ground+building.built_height,p.y))
				var shape:=ConvexPolygonShape3D.new()
				shape.points=vertices
				var collider:=CollisionShape3D.new()
				collider.shape=shape
				solid.add_child(collider)
				collider.owner=city
	var packed:=PackedScene.new()
	packed.pack(city)
	ResourceSaver.save(packed,"res://scenes/city/district_blocks.tscn")
	city.free()
	print("CITY_ASSEMBLED")
	quit()
