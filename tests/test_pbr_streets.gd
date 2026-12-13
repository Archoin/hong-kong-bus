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
	var modes := Modes.new()
	world.add_child(modes)
	modes.setup([world] as Array[Node],environment,sun)
	modes.set_mode("pbr")
	var streets: Node3D = modes._streets
	check(streets.visible, "Missing PBR streets")
	check(not label.visible and not furniture.visible, "Duplicated stop furniture")
	var bays := streets.find_children("Bay_*","MeshInstance3D",true,false)
	check(bays.size() == 40, "Expected one stop asset at each of the 40 stops")
	for i in 40:
		check(streets.find_child("Bay_%02d" % i,true,false) != null, "Missing stop %d" % i)
	var paint := streets.find_children("Paint_*","MeshInstance3D",true,false)
	check(not paint.is_empty(), "Missing draped paint")
	for stripe in paint:
		check(stripe.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF, "Road paint casts shadows")
	check(streets.find_children("*","CollisionObject3D",true,false).is_empty(), "Decoration changed driving collisions")
	modes.set_mode("classic")
	check(not streets.visible and label.visible and furniture.visible, "Failed to restore original details")
	modes.set_mode("pbr")
	check(streets == modes._streets and streets.visible, "Street kit duplicated on mode switch")
	print("PBR_STREETS: ",bays.size()," stops, ",paint.size()," paint tiles, ",failures," failures")
	world.queue_free()
	await process_frame
	quit(1 if failures else 0)
