extends SceneTree
# Real pictures of the passengers at a stop in the game, day and night, and a check that nobody stands in a wall or off the ground at any stop.
# Godot --path . --script tools/city/people/look_in_game.gd -- --test-mode 6      (6 = number of the stop, from 0)
# Writes captures/people/game<stop>_<near|bus>_<hour>.jpg. A window opens for about 15 seconds.
var game: Node3D

func _initialize(): call_deferred("run")

func run():
	root.size = Vector2i(1280,720)
	game = load("res://scenes/main.tscn").instantiate()
	root.add_child(game)
	game.save_path = "user://people_look.cfg"
	await create_timer(1.0).timeout
	game.start_race(true)
	game.hud.visible = false
	for i in 3: await physics_frame
	var D = game.D
	var bad := 0
	var world: World3D = game.get_world_3d()
	for s in game.stops.size():
		var queue := []
		for i in 24: queue.append({"id":i+s*24,"kind":["regular","regular","commuter","sightseer"][i%4]})
		game.stops[s].update_display(24,0,false,queue)
		var people: Array = game.stops[s].people.get_children()
		if people.size()<24: print("STOP %d %s has room for %d people"%[s,D.STOP_NAMES[s],people.size()])
		for p in people:
			var at: Vector3 = p.global_position
			var floor_y := Person.ground(world,at)
			if is_nan(floor_y) or absf(floor_y-at.y)>.25 or not BusStopVisual._clear(world,at): 
				bad += 1
				print("OFF at stop ",s,": floor ",floor_y," feet ",at.y)
	# The kerb is stepped, so a person on its edge may differ by a few centimetres.
	print("PEOPLE_IN_GAME %d stops, %d people in a wall or off the ground"%[game.stops.size(),bad])
	var s := int(OS.get_cmdline_user_args()[-1])
	var t: Vector3 = D.stop_tangent(s).normalized()
	var o := Vector3.UP.cross(t)
	var c: Vector3 = D.stop_curb_position(s)
	game.set_process(true)
	game.player.reset_at(D.STOP_POS[s]-t*30,atan2(-t.x,-t.z))
	game.render.set_mode("pbr")
	for i in 60: game.race.spawn(s)
	game.update_stop_visuals()
	for hour in [14.0,20.5]:
		game.render.hour = hour
		for view in [["near",c-o*5.5-t+Vector3(0,1.9,0),c+o*.8+Vector3.UP],["bus",c-o*5-t*13+Vector3(0,2.6,0),c+Vector3(0,.9,0)]]:
			game.fixed_view = [view[1],view[2]]
			await create_timer(1.6).timeout
			await RenderingServer.frame_post_draw
			var path := "res://captures/people/game%d_%s_%d.jpg"%[s,view[0],int(hour)]
			root.get_texture().get_image().save_jpg(path,.9)
			print("PICTURE ",path.trim_prefix("res://"))
	quit(1 if bad else 0)
