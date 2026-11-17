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
	for block in index.blocks:
		check(ResourceLoader.exists(block.path),"Missing GLB")
		var instance:Node3D=city.get_node(block.name)
		check(instance.position.distance_to(D.vector(block.center))<.05,"Block origin differs")
		check(block.bytes<=3*1024*1024,"Block exceeds size budget")
		for b in block.buildings:
			check(absf(b.built_height-b.surveyed_height)<=1.5,"Surveyed height changed: "+b.id)
			var poly:=PackedVector2Array()
			for p in b.footprint:poly.append(Vector2(p[0],p[1]))
			for stop in D.STOP_POS+[D.SPAWN_POSITION,Vector3(-266,0,32)]:
				var p:=Vector2(stop.x,stop.z)
				var gap:=INF
				for i in poly.size():gap=minf(gap,p.distance_to(Geometry2D.get_closest_point_to_segment(p,poly[i],poly[(i+1)%poly.size()])))
				check(not Geometry2D.is_point_in_polygon(p,poly) and gap>=2.5,"Stop/spawn clearance: "+b.id)
			for edge in D.road_segments():
				var a:=Vector2(edge.a.x,edge.a.z)
				var z:=Vector2(edge.b.x,edge.b.z)
				var side:Vector2=(z-a).orthogonal().normalized()*(float(edge.width)*.5-.02)
				var corridor:=PackedVector2Array([a+side,z+side,z-side,a-side])
				var overlap_area:=0.0
				for intersection in Geometry2D.intersect_polygons(poly,corridor):
					var area:=0.0
					for j in intersection.size():area+=intersection[j].cross(intersection[(j+1)%intersection.size()])
					overlap_area+=absf(area)*.5
				check(overlap_area<.01,"Road corridor intrusion: %s area=%f"%[b.id,overlap_area])
	print("CITY_BLOCK_TESTS: %d checks, %d failures"%[checks,failures])
	quit(1 if failures else 0)
