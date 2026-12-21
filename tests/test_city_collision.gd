extends SceneTree
# A bus-sized box (2.5 wide x 4.4 high x 12 long) placed along both lanes of Des Voeux Road West in block_-7_-3 must not
# touch the building collision of the assembled scene. Positions: tests/data/dvrw_bus_path.json (tools/city/make_bus_path.py).
var checks:=0
var failures:=0
func check(ok:bool,message:String):
	checks+=1
	if not ok:failures+=1;push_error(message)
func _initialize():call_deferred("run")
func run():
	var city:Node3D=load("res://scenes/city/district_blocks.tscn").instantiate()
	root.add_child(city)
	await physics_frame
	await physics_frame
	var path:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://tests/data/dvrw_bus_path.json"))
	var size:Array=path.box
	var shape:=BoxShape3D.new()
	shape.size=Vector3(size[0],size[1],size[2])
	var space:=root.world_3d.direct_space_state
	var pieces:=city.find_children("*","CollisionShape3D",true,false).size()
	check(pieces>=300,"Building collision missing: %d pieces"%pieces)
	var hits:=0
	for q in path.positions:
		var dir:=Vector3(q.dir[0],0,q.dir[1]).normalized()
		# Box x = across the road, z = along it.
		var query:=PhysicsShapeQueryParameters3D.new()
		query.shape=shape
		query.transform=Transform3D(Basis(Vector3(dir.z,0,-dir.x),Vector3.UP,dir),Vector3(q.x,float(q.ground_y)+size[1]/2.0+0.02,q.z))
		hits+=space.intersect_shape(query,1).size()
	check(hits==0,"Bus box touched building collision at %d of %d positions"%[hits,path.positions.size()])
	# Control: a box inside the lowest storey of the first building must hit.
	var first:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/blocks/block_-7_-3_collision.json")).pieces[0]
	var r:Array=first.ring[0]
	var control:=PhysicsShapeQueryParameters3D.new()
	control.shape=BoxShape3D.new()
	control.transform=Transform3D(Basis(),Vector3(r[0],(float(first.y0)+float(first.y1))/2.0,r[1]))
	check(space.intersect_shape(control,1).size()>0,"Control box inside a building did not hit")
	print("CITY_COLLISION_TESTS: %d checks, %d failures; %d positions"%[checks,failures,path.positions.size()])
	quit(1 if failures else 0)
