extends SceneTree
func _initialize():call_deferred("run")
func run():
	var city:Node3D=load("res://scenes/city/district_blocks.tscn").instantiate()
	root.add_child(city)
	await physics_frame
	await physics_frame
	var probes:Array=JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/collision_probes.json"))
	var failures:=0
	for probe in probes:
		var body:=CharacterBody3D.new()
		var collider:=CollisionShape3D.new()
		var box:=BoxShape3D.new()
		box.size=Vector3(1,1,1)
		collider.shape=box
		body.add_child(collider)
		root.add_child(body)
		body.position=Vector3(probe.from[0],probe.from[1],probe.from[2])
		var target:=Vector3(probe.to[0],probe.to[1],probe.to[2])
		await physics_frame
		var hit:=body.move_and_collide(target-body.position)
		if hit!=null:
			failures+=1
			push_error("Invisible convex-hull wall in "+probe.kind+" "+probe.id)
		body.queue_free()
	if probes.size()!=2:
		failures+=1
		push_error("Missing courtyard/concavity probes")
	print("CITY_COLLISION_TESTS: %d physical sweeps, %d failures"%[probes.size(),failures])
	quit(1 if failures else 0)
