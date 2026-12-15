extends SceneTree
# Offline Prebaked VoxelGI generator for polished city blocks (Day + Night emissive neon bounce).
# Saves compact binary .res files under assets/city/gi/ for instant 0 ms load at runtime.
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . --script tools/city/facades/bake_block_gi.gd

const RenderModesScript = preload("res://scripts/render_modes.gd")

func _initialize():
	call_deferred("run_bake")

func run_bake():
	if DisplayServer.get_name() == "headless":
		push_error("VoxelGI baking requires GPU rendering (do not pass --headless)")
		quit(1)
		return

	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://assets/city/gi"))

	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)
	root.add_child(world)

	for mi in world.find_children("*", "GeometryInstance3D", true, false):
		mi.gi_mode = GeometryInstance3D.GI_MODE_STATIC

	var env_node: WorldEnvironment = world.find_children("*", "WorldEnvironment", true, false)[0]
	var sun: DirectionalLight3D = world.find_children("*", "DirectionalLight3D", true, false)[0]

	var render = RenderModesScript.new()
	render.name = "RenderModes"
	world.add_child(render)
	render.setup([world] as Array[Node], env_node, sun)
	render.set_tilt_shift(false)
	render.set_mode("pbr")

	var requested: Array[String] = []
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("block_"):
			requested.append(arg)

	for spec in RenderModesScript.BLOCK_VOXEL_GI_SPECS:
		if not requested.is_empty() and not requested.has(spec.block):
			continue
		var vgi := VoxelGI.new()
		vgi.position = spec.pos
		vgi.size = spec.size
		vgi.subdiv = spec.get("subdiv", VoxelGI.SUBDIV_256)
		world.add_child(vgi)

		for pass_info in [["day", 14.5, spec.day_res, 1.25], ["night", 21.5, spec.night_res, 1.55]]:
			var label: String = pass_info[0]
			render.hour = float(pass_info[1])
			render._update_time()
			for _f in 6:
				await process_frame
			var t0 := Time.get_ticks_msec()
			vgi.bake(world, false)
			var ms := Time.get_ticks_msec() - t0
			if vgi.data != null:
				vgi.data.use_two_bounces = true
				vgi.data.propagation = 0.72
				vgi.data.energy = float(pass_info[3])
				vgi.data.dynamic_range = 4.0
				vgi.data.bias = 1.4
				vgi.data.normal_bias = 0.8
				var err := ResourceSaver.save(vgi.data, pass_info[2], ResourceSaver.FLAG_COMPRESS)
				print("BAKED_VOXELGI ", spec.block, " ", label, " ", ms, "ms -> ", pass_info[2], " err=", err)
		vgi.queue_free()

	print("VOXELGI_BAKE_COMPLETE")
	quit()
