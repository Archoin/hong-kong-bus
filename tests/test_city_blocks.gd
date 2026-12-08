extends SceneTree
const D=preload("res://scripts/district.gd")
var checks:=0
var failures:=0
func check(ok:bool,message:String):
	checks+=1
	if not ok:failures+=1;push_error(message)
func _initialize():call_deferred("run")
func run():
	var index:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/city_index.json"))
	var city:Node3D=load("res://scenes/city/district_blocks.tscn").instantiate()
	root.add_child(city)
	var ids:Dictionary={}
	for block in index.blocks:
		check(ResourceLoader.exists(block.path),"Missing GLB")
		var instance:Node3D=city.get_node(block.name)
		check(instance.position.distance_to(D.vector(block.center))<.05,"Block origin differs")
		check(block.bytes==FileAccess.get_file_as_bytes(block.path).size(),"Stale GLB size metadata")
		for mesh in instance.find_children("*","MeshInstance3D",true,false):check(mesh.visibility_range_end==0,"Skyline distance culling")
		var manifest:Dictionary=JSON.parse_string(FileAccess.get_file_as_string(block.manifest))
		var reported_height_failures:Dictionary={}
		for failure in manifest.failures:reported_height_failures[failure.id]=failure.reason
		for b in manifest.buildings:
			check(absf(b.built_height-b.surveyed_height)<=.01,"Unreported surveyed height loss: "+b.id)
			check(not ids.has(b.id),"Duplicate building: "+b.id)
			ids[b.id]=true
			check(b.skirt_bottom<=b.terrain_min-.49,"Foundation above terrain: "+b.id)
			check(not b.visual_cut and b.reoriented_faces==0,"Modified survey: "+b.id)
			# Only the recorded headroom cut (carriageway x road+5.1 m) may change survey triangles.
			var cut:Dictionary=b.get("headroom_cut") if b.get("headroom_cut") is Dictionary else {"removed_triangles":0,"added_triangles":0,"headroom_m":5.1}
			check(is_equal_approx(float(cut.headroom_m),5.1),"Headroom cut not at 5.1 m: "+b.id)
			check(b.output_triangles==b.source_triangles-int(cut.removed_triangles)+int(cut.added_triangles)+b.skirt_triangles,"Lost survey triangles: "+b.id)
			for piece in b.collision_pieces:
				check(piece.size()>=3,"Invalid convex collision piece")
	# Physical footprint decomposition is authored in the scene, not convex hulls.
	var collision_count:=city.find_children("*","CollisionShape3D",true,false).size()
	check(collision_count>ids.size(),"Missing authored footprint collision")
	check(ids.size()>1800,"Incomplete city coverage")
	print("CITY_BLOCK_TESTS: %d checks, %d failures; %d buildings; %d collision pieces"%[checks,failures,ids.size(),collision_count])
	city.queue_free()
	quit(1 if failures else 0)
