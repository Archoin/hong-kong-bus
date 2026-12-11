extends SceneTree
# Capture live Godot 4.6 Forward+ PBR Day + Night street-corridor views of a polished city block
# from actual road-snapped bus-driver camera poses (never inside neighboring blocks!).
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/capture_godot_block.gd -- block_-1_-2

const D = preload("res://scripts/district.gd")
const RenderModesScript = preload("res://scripts/render_modes.gd")

func _initialize():
	call_deferred("run_capture")

func run_capture():
	if DisplayServer.get_name() == "headless":
		push_error("Godot capture requires rendering (do not pass --headless)")
		quit(1)
		return

	var block_name := "block_-1_-2"
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("block_"):
			block_name = arg

	var root_win := root
	root_win.size = Vector2i(1280, 720)

	var out_dir := ProjectSettings.globalize_path("res://captures/facade_review/%s/godot" % block_name)
	DirAccess.make_dir_recursive_absolute(out_dir)

	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)
	root_win.add_child(world)

	var env_node: WorldEnvironment = world.find_children("*", "WorldEnvironment", true, false)[0]
	var sun: DirectionalLight3D = world.find_children("*", "DirectionalLight3D", true, false)[0]

	var render = RenderModesScript.new()
	render.name = "RenderModes"
	world.add_child(render)
	render.setup([world] as Array[Node], env_node, sun)
	render.set_mode("pbr")

	var anchor := Node3D.new()
	anchor.position = Vector3(-50, 4, -150)
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.near = 0.25
	cam.far = 2200.0
	cam.fov = 56.0
	world.add_child(cam)
	cam.current = true

	# Road-snapped bus-eye shots around block_-1_-2's 4 real perimeter streets
	var shots := [
		["des_voeux_e", D.nearest_road(Vector3(-12, 0, -108)) + Vector3(0, 3.8, 0), Vector3(-52, 16, -135), 54.0],
		["des_voeux_w", D.nearest_road(Vector3(-82, 0, -124)) + Vector3(0, 3.8, 0), Vector3(-38, 17, -132), 54.0],
		["connaught_n", D.nearest_road(Vector3(-22, 0, -196)) + Vector3(0, 4.5, 0), Vector3(-62, 18, -172), 56.0],
		["morrison_w",  D.nearest_road(Vector3(-103, 0, -128)) + Vector3(0, 3.8, 0), Vector3(-84, 13, -166), 54.0],
		["cleverly_e",  D.nearest_road(Vector3(1, 0, -118)) + Vector3(0, 3.8, 0), Vector3(-18, 14, -156), 54.0],
		["aerial_ne",   Vector3(24, 95, -245), Vector3(-52, 26, -148), 46.0],
	]

	var times := [
		["day", 14.5],
		["night", 21.5],
	]

	for tspec in times:
		var tlabel: String = tspec[0]
		render.hour = float(tspec[1])
		render._update_time()
		render._update_lamps()
		for _f in 24:
			await process_frame

		for shot in shots:
			var sname: String = shot[0]
			cam.fov = float(shot[3])
			cam.position = shot[1]
			cam.look_at(shot[2], Vector3.UP)
			for _w in 12:
				await process_frame
			RenderingServer.force_draw(false)
			var img := root_win.get_texture().get_image()
			var out_p := "%s/godot_%s_%s.png" % [out_dir, tlabel, sname]
			img.save_png(out_p)
			print("GODOT_SAVED ", out_p)

	print("GODOT_CAPTURE_COMPLETE ", block_name)
	quit()
