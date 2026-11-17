extends RefCounted
# Phase 0 adapter: retain the original scene and replace only matched building art
# and footprint prisms. No giant regenerated .tscn; delete this adapter once the
# full district can be rebaked without legacy buildings.
const D=preload("res://scripts/district.gd")
const Look=preload("res://scripts/city_look.gd")
static func inside(point: Vector3, polygons: Array, margin:=0.0) -> bool:
	var p:=Vector2(point.x,point.z)
	for polygon in polygons:
		if Geometry2D.is_point_in_polygon(p,polygon): return true
		if margin>0:
			for i in polygon.size():
				if Geometry2D.get_closest_point_to_segment(p,polygon[i],polygon[(i+1)%polygon.size()]).distance_to(p)<margin: return true
	return false

static func instantiate() -> Node3D:
	var city:Node3D=load("res://scenes/district.tscn").instantiate()
	var index:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/city_index.json"))
	var replaced:Dictionary={}
	for block in index.blocks:
		for building in block.buildings:
			if building.osm_match!=null: replaced[int(building.osm_match.id)]=true
	var polygons:Array=[]
	for building in D.map_data().buildings:
		if replaced.has(int(building.osm_id)):
			var polygon:=PackedVector2Array()
			for p in building.points:polygon.append(Vector2(p[0],p[1]))
			polygons.append(polygon)
	for node in city.get_children():
		if node is MeshInstance3D and (node.name.begins_with("Surface_facade") or node.name in ["Surface_glass","Surface_9faaa1"]):
			var original:Mesh=node.mesh
			var mesh:=ArrayMesh.new()
			for surface in original.get_surface_count():
				var arrays:=original.surface_get_arrays(surface)
				var vertices:PackedVector3Array=arrays[Mesh.ARRAY_VERTEX]
				var indices:=PackedInt32Array()
				if arrays[Mesh.ARRAY_INDEX]!=null:indices=arrays[Mesh.ARRAY_INDEX]
				if indices.is_empty():
					for i in vertices.size():indices.append(i)
				var kept:=PackedInt32Array()
				for i in range(0,indices.size(),3):
					var center:Vector3=(vertices[indices[i]]+vertices[indices[i+1]]+vertices[indices[i+2]])/3
					if not inside(center,polygons,.05):kept.append_array(indices.slice(i,i+3))
				if not kept.is_empty():
					arrays[Mesh.ARRAY_INDEX]=kept
					mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
			node.mesh=mesh
		elif node is MultiMeshInstance3D:
			var original:MultiMesh=node.multimesh
			var transforms:Array[Transform3D]=[]
			for i in original.instance_count:
				var transform:=original.get_instance_transform(i)
				if not inside(transform.origin,polygons,3.0):transforms.append(transform)
			var mm:=MultiMesh.new()
			mm.transform_format=MultiMesh.TRANSFORM_3D
			mm.mesh=original.mesh
			mm.instance_count=transforms.size()
			for i in transforms.size():mm.set_instance_transform(i,transforms[i])
			node.multimesh=mm
		elif node is Label3D and inside(node.position,polygons,3.0):
			node.free()
	# Existing convex shapes are footprint-triangle prisms. Terrain and road/boundary
	# collision (other shape types) are untouched.
	for body in city.find_children("*","StaticBody3D",true,false):
		for collider in body.get_children():
			if collider is CollisionShape3D and collider.shape is ConvexPolygonShape3D:
				var center:=Vector3.ZERO
				for p in collider.shape.points:center+=p
				center/=collider.shape.points.size()
				if inside(center,polygons,.05):collider.free()
	var blocks:Node3D=load("res://scenes/city/district_blocks.tscn").instantiate()
	city.add_child(blocks)
	var environments:=city.find_children("*","WorldEnvironment",true,false)
	var suns:=city.find_children("*","DirectionalLight3D",true,false)
	Look.apply(blocks,environments[0],suns[0],"a",false)
	city.set_meta("city_blocks",blocks)
	return city
