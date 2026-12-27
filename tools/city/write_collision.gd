extends "res://tools/city/assemble_city.gd"
# Writes the collision scene of single blocks, as assemble_city.gd does for all: godot --headless --path . --script tools/city/write_collision.gd -- <block> [more]
func build():
	for block in OS.get_cmdline_user_args():
		var solid:=StaticBody3D.new()
		solid.name="BuildingCollision"
		var near_pieces:="res://assets/city/near/%s_collision.json"%block
		var pieces: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(near_pieces if FileAccess.file_exists(near_pieces) else "res://assets/city/blocks/%s_collision.json"%block))
		for part in ["sites","walls"]:
			var part_pieces:="res://assets/city/%s/%s_collision.json"%[part,block]
			if FileAccess.file_exists(part_pieces):
				pieces.pieces.append_array(JSON.parse_string(FileAccess.get_file_as_string(part_pieces)).pieces)
		for piece in pieces.pieces:
			var vertices:=PackedVector3Array()
			for p in clean_ring(piece.ring):
				vertices.append(Vector3(p[0],piece.y0,p[1]))
				vertices.append(Vector3(p[0],piece.y1,p[1]))
			var shape:=ConvexPolygonShape3D.new()
			shape.points=vertices
			var collider:=CollisionShape3D.new()
			collider.shape=shape
			collider.name=String(piece.building).substr(1,10)
			solid.add_child(collider,true)
			collider.owner=solid
		var packed:=PackedScene.new()
		packed.pack(solid)
		var path:="res://assets/city/collision/%s.scn"%block
		var state:="unchanged"
		if not same_shapes(path,solid): state="saved %s"%ResourceSaver.save(packed,path,ResourceSaver.FLAG_COMPRESS)
		print("COLLISION %s %s %d pieces"%[block,state,solid.get_child_count()])
		solid.free()
	quit()
