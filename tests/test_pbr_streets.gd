extends SceneTree

const Modes = preload("res://scripts/render_modes.gd")
var failures := 0

func check(ok: bool, why: String):
	if not ok:
		push_error(why)
		failures += 1

func _initialize():
	call_deferred("run")

func run():
	var world := Node3D.new()
	root.add_child(world)
	var environment := WorldEnvironment.new()
	environment.environment = Environment.new()
	world.add_child(environment)
	var sun := DirectionalLight3D.new()
	world.add_child(sun)
	var label := Label3D.new()
	label.pixel_size = .018
	world.add_child(label)
	var furniture := MultiMeshInstance3D.new()
	furniture.name = "Detail_44776b"
	world.add_child(furniture)
	var wires := MultiMeshInstance3D.new()
	wires.name = "Detail_48575a"
	var original := MultiMesh.new()
	original.transform_format = MultiMesh.TRANSFORM_3D
	original.mesh = BoxMesh.new()
	original.instance_count = 2
	original.set_instance_transform(0, Transform3D(Basis.IDENTITY, Vector3(-100, 10, -140)))
	original.set_instance_transform(1, Transform3D(Basis.IDENTITY, Vector3(180, 10, -45)))
	check(Modes._is_market_wire(Vector3(-100, 10, -140)), "Missing market bend")
	check(not Modes._is_market_wire(Vector3(180, 10, -45)), "Wire outside market")
	var gpu := DisplayServer.get_name() != "headless"
	wires.multimesh = original
	world.add_child(wires)
	var modes := Modes.new()
	world.add_child(modes)
	modes.setup([world] as Array[Node],environment,sun)
	modes.set_mode("pbr")
	if gpu:
		check(wires.multimesh.instance_count == 1, "Original market wires still visible")
		check(wires.multimesh.get_instance_transform(0).origin.x == 180, "Lost wire outside market")
	else:
		check(wires.multimesh == original, "Rebuilt dummy renderer transforms")
	var streets: Node3D = modes._streets
	check(streets.visible, "Missing PBR streets")
	check(not label.visible and not furniture.visible, "Duplicated stop furniture")
	var bays := streets.find_children("Bay_*","MeshInstance3D",true,false)
	check(bays.size() == 40, "Expected one stop asset at each of the 40 stops")
	for i in 40:
		check(streets.find_child("Bay_%02d" % i,true,false) != null, "Missing stop %d" % i)
	var market := streets.find_children("Market_Streets*", "MeshInstance3D", true, false)
	check(market.size() == 1, "Expected a single Western Market street kit")
	if market.size() == 1:
		var mesh: Mesh = market[0].mesh
		var names := []
		for i in mesh.get_surface_count():
			names.append(mesh.surface_get_material(i).resource_name)
		for required in ["Transit_Enamel", "Transit_Pedestrian", "Transit_Tactile"]:
			check(required in names, "Missing market material " + required)
	for piece in ["Hollywood_Verge", "DesVoeux_Verge", "DesVoeux_Canopy", "Piers_Verge"]:
		check(streets.find_child(piece, true, false) is MeshInstance3D, "Missing " + piece)
	# Buildings belong to the building layer, not the street kit (docs/CITY_BLOCK_GUIDELINE.md).
	for piece in ["Hollywood_Shops", "ManMo_Hall"]:
		check(streets.find_child(piece, true, false) == null, "Building in the street kit: " + piece)
	var paint := streets.find_children("Paint_*","MeshInstance3D",true,false)
	check(not paint.is_empty(), "Missing draped paint")
	for stripe in paint:
		check(stripe.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF, "Road paint casts shadows")
	check(streets.find_children("*","CollisionObject3D",true,false).is_empty(), "Decoration changed driving collisions")
	modes.set_mode("classic")
	check(wires.multimesh == original and original.instance_count == 2, "Lost Classic wires")
	check(not streets.visible and label.visible and furniture.visible, "Failed to restore original details")
	modes.set_mode("pbr")
	check(wires.multimesh.instance_count == (1 if gpu else 2), "Unexpected wire count on re-entry")
	check(streets == modes._streets and streets.visible, "Street kit duplicated on mode switch")
	print("PBR_STREETS: ",bays.size()," stops, ",paint.size()," paint tiles, ",failures," failures")
	world.queue_free()
	await process_frame
	quit(1 if failures else 0)
