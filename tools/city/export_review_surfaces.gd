extends SceneTree
# Export the same draped road, sidewalk, underpass and terrain triangles used
# by Godot. This temporary stream is only consumed by build_review.py.
func _initialize():
	var directory := ProjectSettings.globalize_path("res://captures/street_build/surfaces")
	DirAccess.make_dir_recursive_absolute(directory)
	var district: Node3D = load("res://scenes/district.tscn").instantiate()
	for node in district.get_children():
		if node is MeshInstance3D and String(node.name).begins_with("Surface_"):
			var mesh: Mesh = node.mesh
			var output := FileAccess.open(directory.path_join(str(node.name)+".bin"), FileAccess.WRITE)
			if output == null:
				push_error("Cannot write review surface " + node.name)
				quit(1)
				return
			output.store_buffer((node.transform * mesh.get_faces()).to_byte_array())
			output.close()
	district.free()
	quit()
