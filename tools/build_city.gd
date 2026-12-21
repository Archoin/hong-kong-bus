extends SceneTree
# Authored OSM-derived district builder. Run with a renderer, not --headless.
const D = preload("res://scripts/district.gd")
var city: Node3D
var solid: StaticBody3D
var batches := {}
var materials := {}
var rng := RandomNumberGenerator.new()
var data: Dictionary
var meshes := {}
var shop_count := 0
var filter_furniture := false
var survey_polygons: Array = []
var dropped_furniture: Array = []
var heights := PackedFloat32Array()
var grid_nx := 0
var grid_nz := 0
var grid_origin := Vector2.ZERO
var region := PackedVector2Array()
var terrain_nodes: Array = []
var wall_cells := {} # grid cells replaced by retaining walls (tools/city/grade_roads.py)
var wall_faces := PackedVector3Array()
const WALL_COLOURS := {"rubble":"6b675f","concrete":"9a978f"}
# Pedder Street Underpass (tools/city/underpass.py): built as its own structure.
var up := {}
var up_c:Array[Vector2]=[]
var up_l:Array[Vector2]=[]
var up_open:Array[PackedVector2Array]=[] # open ramps out to the side walls' outer faces
var up_open_rect:Array[Rect2]=[]
var up_faces:=PackedVector3Array()
const UP_FLOOR:="475659"
const UP_PAINT:="dbd5b8"
const UP_CUT_WALL:="9a978f"
const UP_TILE:="d6d2c4"
const UP_CEILING:="8b9993"
const UP_LIGHT:="fff1c8"
const UP_MEDIAN_IN:=12.0 # median barrier starts this far inside each ramp mouth
const PALETTE = ["b3b5a7","a9bcae","d2c4a9","b8aba2","95acac","c7b9aa","aeb3a9","c4baa7"]
const SHOPS = ["永樂海味","好運茶餐廳","德記藥房","陳記燒臘","華昌辦館","生記粥品","同發五金","新記麵家","恆生找換","美香餅家","永安參茸","合興茶莊"]
const ENGLISH = ["WING LOK SEAFOOD","GOOD LUCK CAFE","TAK KEE MEDICINE","CHAN'S ROAST MEAT","WAH CHEONG STORE","SANG KEE CONGEE","TUNG FAT HARDWARE","SUN KEE NOODLES","MONEY EXCHANGE","MEI HEUNG BAKERY","WING ON HERBS","HOP HING TEA"]

func load_survey_footprints():
	# Survey inventory, not the built models: furniture keeps clear of buildings even before they are built.
	for file in DirAccess.get_files_at("res://tools/source/city/blocks"):
		if not file.ends_with(".json"):continue
		var manifest:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://tools/source/city/blocks/"+file))
		for building in manifest.buildings:
			for piece in building.collision_pieces:
				var polygon:=PackedVector2Array()
				for v in piece:polygon.append(Vector2(v[0],v[1]))
				var rect:=Rect2(polygon[0],Vector2.ZERO)
				for v in polygon:rect=rect.expand(v)
				survey_polygons.append({"polygon":polygon,"bounds":rect})

func furniture_overlap(p:Vector3,size:Vector3,rot:float)->bool:
	if not filter_furniture:return false
	if in_cut(Vector2(p.x,p.z),maxf(size.x,size.z)*.5):
		dropped_furniture.append({"position":[p.x,p.y,p.z],"size":[size.x,size.y,size.z],"reason":"Inside the Pedder Street Underpass ramps"})
		return true
	var polygon:=PackedVector2Array()
	for v in [Vector2(-1,-1),Vector2(1,-1),Vector2(1,1),Vector2(-1,1)]:
		var corner:=Basis(Vector3.UP,rot)*Vector3(v.x*size.x*.5,0,v.y*size.z*.5)+p
		polygon.append(Vector2(corner.x,corner.z))
	var rect:=Rect2(polygon[0],Vector2.ZERO)
	for v in polygon:rect=rect.expand(v)
	for survey in survey_polygons:
		if rect.intersects(survey.bounds) and not Geometry2D.intersect_polygons(polygon,survey.polygon).is_empty():
			dropped_furniture.append({"position":[p.x,p.y,p.z],"size":[size.x,size.y,size.z],"reason":"Intersects surveyed building footprint"})
			return true
	return false

func material(hex: String) -> ShaderMaterial:
	if materials.has(hex): return materials[hex]
	var m := ShaderMaterial.new()
	m.shader=load("res://assets/shaders/toon.gdshader")
	m.set_shader_parameter("paint",Color(hex))
	materials[hex]=m
	return m

func box(p: Vector3,size: Vector3,color: String,collision:=false,rot:=0.0):
	if furniture_overlap(p,size,rot):return
	if not batches.has(color): batches[color]=[]
	batches[color].append(Transform3D((Basis(Vector3.UP,rot)*Basis.from_scale(size)),p))
	if collision:
		var c:=CollisionShape3D.new()
		var shape:=BoxShape3D.new()
		shape.size=size
		c.shape=shape
		solid.add_child(c)
		c.owner=city
		c.position=p
		c.rotation.y=rot

func text3d(value:String,p:Vector3,size:int,color:Color,rot:=0.0):
	if furniture_overlap(p,Vector3(.3,.3,.3),rot):return
	var l:=Label3D.new()
	l.text=value
	l.font_size=size
	l.pixel_size=.018
	l.modulate=color
	l.outline_size=0
	l.visibility_range_end=95
	city.add_child(l)
	l.owner=city
	l.position=p
	l.rotation.y=rot

func pos(x:float,z:float,lift:=0.0)->Vector3:
	return Vector3(x,D.road_height(Vector3(x,0,z))+lift,z)

func add_tri(bucket:String,a:Vector3,b:Vector3,c:Vector3,ua:=Vector2.ZERO,ub:=Vector2.ZERO,uc:=Vector2.ZERO):
	if not meshes.has(bucket): meshes[bucket]={"v":PackedVector3Array(),"uv":PackedVector2Array()}
	meshes[bucket].v.append_array(PackedVector3Array([a,b,c]))
	meshes[bucket].uv.append_array(PackedVector2Array([ua,ub,uc]))

func quad(bucket:String,a:Vector3,b:Vector3,c:Vector3,d:Vector3,uv_size:=Vector2.ONE):
	add_tri(bucket,a,b,c,Vector2.ZERO,Vector2(uv_size.x,0),uv_size)
	add_tri(bucket,a,c,d,Vector2.ZERO,uv_size,Vector2(0,uv_size.y))

func strip(a:Vector3,b:Vector3,width:float,color:String,lift:=.03):
	var flat:=Vector3(b.x-a.x,0,b.z-a.z)
	if flat.length()<.001:return
	var side:=Vector3.UP.cross(flat.normalized())*width*.5
	var along_count:=maxi(1,int(ceil(flat.length()/2.0)))
	for i in along_count:
		var begin:=a.lerp(b,float(i)/along_count)
		var end:=a.lerp(b,float(i+1)/along_count)
		var corners:=[begin-side,begin+side,end+side,end-side]
		var poly:=PackedVector2Array()
		for c in corners:poly.append(Vector2(c.x,c.z))
		drape(color,poly,lift)

# Overlays are cut along the terrain mesh's own 2m cells and diagonals, so every
# layer lies exactly on the terrain plane plus its lift. Independently triangulated
# layers drifted up to 0.5m apart on slopes and poked through the road.
func grid_height(i:int,j:int)->float:
	return heights[clampi(j,0,grid_nz-1)*grid_nx+clampi(i,0,grid_nx-1)]

func drape(bucket:String,poly:PackedVector2Array,lift:float):
	var x0:float=grid_origin.x
	var z0:float=grid_origin.y
	var lo:=Vector2(INF,INF)
	var hi:=Vector2(-INF,-INF)
	for q in poly:
		lo=Vector2(minf(lo.x,q.x),minf(lo.y,q.y))
		hi=Vector2(maxf(hi.x,q.x),maxf(hi.y,q.y))
	for i in range(int(floor((lo.x-x0)/2.0)),int(floor((hi.x-x0)/2.0))+1):
		for j in range(int(floor((lo.y-z0)/2.0)),int(floor((hi.y-z0)/2.0))+1):
			if wall_cells.has(Vector2i(i,j)):continue
			var gx:=x0+i*2.0
			var gz:=z0+j*2.0
			var ha:=grid_height(i,j)
			var hb:=grid_height(i+1,j)
			var hc:=grid_height(i+1,j+1)
			var hd:=grid_height(i,j+1)
			var a:=Vector2(gx,gz)
			var b:=Vector2(gx+2,gz)
			var c:=Vector2(gx+2,gz+2)
			var d:=Vector2(gx,gz+2)
			# Same diagonal as terrain(): triangles (a,b,c) and (a,c,d).
			for lower in [true,false]:
				var tri:=PackedVector2Array([a,b,c]) if lower else PackedVector2Array([a,c,d])
				for part:PackedVector2Array in cut_away(Geometry2D.intersect_polygons(poly,tri),Rect2(a,Vector2(2,2))):
					if part.size()<3:continue
					var verts:Array[Vector3]=[]
					for q in part:
						var u:=(q.x-gx)/2.0
						var v:=(q.y-gz)/2.0
						var y: float = ha+(hb-ha)*u+(hc-hb)*v if lower else ha+(hd-ha)*v+(hc-hd)*u
						verts.append(Vector3(q.x,y+lift,q.y))
					for k in range(1,verts.size()-1):
						var p0:=verts[0]
						var p1:=verts[k]
						var p2:=verts[k+1]
						if (p1-p0).cross(p2-p0).y>0:add_tri(bucket,p0,p2,p1)
						else:add_tri(bucket,p0,p1,p2)

func beam(a:Vector3,b:Vector3,width:float,color:String):
	var delta:=b-a
	var basis:=(Basis.looking_at(delta.normalized(),Vector3.UP)*Basis.from_scale(Vector3(width,width,delta.length())))
	if not batches.has(color):batches[color]=[]
	batches[color].append(Transform3D(basis,(a+b)*.5))

func shore_z(x:float)->float:
	var coast:Array=data.coast
	for i in range(coast.size()-1):
		if x>=coast[i][0] and x<=coast[i+1][0]:return lerpf(coast[i][1],coast[i+1][1],(x-coast[i][0])/(coast[i+1][0]-coast[i][0]))
	return coast[0][1] if x<coast[0][0] else coast[-1][1]

func terrain():
	# One ground mesh per survey sheet, cut on the same 2 m grid and diagonal as
	# drape(), with UVs into that sheet's orthophoto. Sea cells are left open.
	var water:float=D.water_level()
	var apron:=Geometry2D.offset_polygon(region,150)[0]
	var ortho:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/ortho/ortho_index.json"))
	for sheet in ortho.sheets:
		var o:=Vector2(sheet.origin[0],sheet.origin[1])
		var ua:=Vector2(sheet.u_axis[0],sheet.u_axis[1])
		var va:=Vector2(sheet.v_axis[0],sheet.v_axis[1])
		var tile:=PackedVector2Array([o,o+ua,o+ua+va,o+va])
		var inverse:=Transform2D(ua,va,o).affine_inverse()
		var lo:=Vector2(INF,INF)
		var hi:=Vector2(-INF,-INF)
		for q in tile:
			lo=Vector2(minf(lo.x,q.x),minf(lo.y,q.y))
			hi=Vector2(maxf(hi.x,q.x),maxf(hi.y,q.y))
		var i0:=clampi(int(floor((lo.x-grid_origin.x)/2.0)),0,grid_nx-2)
		var i1:=clampi(int(ceil((hi.x-grid_origin.x)/2.0)),0,grid_nx-2)
		var j0:=clampi(int(floor((lo.y-grid_origin.y)/2.0)),0,grid_nz-2)
		var j1:=clampi(int(ceil((hi.y-grid_origin.y)/2.0)),0,grid_nz-2)
		var w:=i1-i0+2
		var index:=PackedInt32Array()
		index.resize(w*(j1-j0+2))
		index.fill(-1)
		var verts:=PackedVector3Array()
		var normals:=PackedVector3Array()
		var uvs:=PackedVector2Array()
		var tris:=PackedInt32Array()
		for j in range(j0,j1+1):
			for i in range(i0,i1+1):
				var centre:=grid_origin+Vector2(i*2+1,j*2+1)
				if not Geometry2D.is_point_in_polygon(centre,tile):continue
				if wall_cells.has(Vector2i(i,j)):continue
				if not Geometry2D.is_point_in_polygon(centre,apron):continue
				if maxf(maxf(grid_height(i,j),grid_height(i+1,j)),maxf(grid_height(i,j+1),grid_height(i+1,j+1)))<water+1.0:continue # survey sea surface sits a little above datum
				var cell_rect:=Rect2(grid_origin+Vector2(i*2,j*2),Vector2(2,2))
				if touches_cut(cell_rect):
					# The underpass ramps are cut out exactly, not on the 2 m grid.
					for part in _cell_parts(i,j,cell_rect):
						for k in range(1,part.size()-1):
							var tri3:=[part[0],part[k],part[k+1]]
							var e1:Vector2=tri3[1]-tri3[0]
							var e2:Vector2=tri3[2]-tri3[0]
							if e1.x*e2.y-e1.y*e2.x<0:tri3=[part[0],part[k+1],part[k]] # same turn as (a,b,c)
							for q in tri3:
								verts.append(Vector3(q.x,ground_y(q.x,q.y),q.y))
								var ci:=clampi(int(round((q.x-grid_origin.x)/2.0)),1,grid_nx-2)
								var cj:=clampi(int(round((q.y-grid_origin.y)/2.0)),1,grid_nz-2)
								normals.append(Vector3(grid_height(ci-1,cj)-grid_height(ci+1,cj),4.0,grid_height(ci,cj-1)-grid_height(ci,cj+1)).normalized())
								uvs.append(inverse*q)
								tris.append(verts.size()-1)
					continue
				var ids:=[]
				for corner in [Vector2i(0,0),Vector2i(1,0),Vector2i(1,1),Vector2i(0,1)]:
					var ci:int=i+corner.x
					var cj:int=j+corner.y
					var k:=(cj-j0)*w+(ci-i0)
					if index[k]<0:
						index[k]=verts.size()
						var p:=grid_origin+Vector2(ci*2,cj*2)
						verts.append(Vector3(p.x,grid_height(ci,cj),p.y))
						var n:=Vector3(grid_height(ci-1,cj)-grid_height(ci+1,cj),4.0,grid_height(ci,cj-1)-grid_height(ci,cj+1)).normalized()
						normals.append(n)
						uvs.append(inverse*p)
					ids.append(index[k])
				# Triangles (a,b,c) and (a,c,d): clockwise seen from above, Godot's front face.
				tris.append_array(PackedInt32Array([ids[0],ids[1],ids[2],ids[0],ids[2],ids[3]]))
		if tris.is_empty():continue
		var arrays:=[]
		arrays.resize(Mesh.ARRAY_MAX)
		arrays[Mesh.ARRAY_VERTEX]=verts
		arrays[Mesh.ARRAY_NORMAL]=normals
		arrays[Mesh.ARRAY_TEX_UV]=uvs
		arrays[Mesh.ARRAY_INDEX]=tris
		var mesh:=ArrayMesh.new()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
		var path:="res://assets/city/roads/terrain_%s.res"%sheet.sheet
		ResourceSaver.save(mesh,path,ResourceSaver.FLAG_CHANGE_PATH|ResourceSaver.FLAG_COMPRESS)
		mesh.take_over_path(path)
		var instance:=MeshInstance3D.new()
		instance.mesh=mesh
		instance.name="Surface_terrain_"+sheet.sheet
		instance.set_meta("ortho",sheet.texture)
		instance.material_override=material("aca894")
		instance.position.y=-.18 # Visual ground sits below roads; collision keeps exact survey elevation.
		terrain_nodes.append(instance)
	# Exact survey heights as one heightfield collider (uniform scale 2 = 2 m spacing).
	var field:=HeightMapShape3D.new()
	field.map_width=grid_nx
	field.map_depth=grid_nz
	var halved:=PackedFloat32Array()
	halved.resize(heights.size())
	for k in heights.size():halved[k]=heights[k]*.5
	# Open the collider over the whole underpass; its structure and the street
	# lip around it (underpass()) collide instead.
	for h in up.get("holes",[]):halved[int(h[1])*grid_nx+int(h[0])]=NAN
	field.map_data=halved
	ResourceSaver.save(field,"res://assets/city/roads/terrain_collision.res",ResourceSaver.FLAG_CHANGE_PATH|ResourceSaver.FLAG_COMPRESS)
	field.take_over_path("res://assets/city/roads/terrain_collision.res")
	var collider:=CollisionShape3D.new()
	collider.name="TerrainField"
	collider.shape=field
	collider.scale=Vector3(2,2,2)
	collider.position=Vector3(grid_origin.x+(grid_nx-1),0,grid_origin.y+(grid_nz-1))
	solid.add_child(collider)
	collider.owner=city
	# Harbour: classic flat sea and painted swell; the PBR look swaps in real water.
	var b:Array=data.bounds
	# Classic sea: one flat slab under the whole map, hidden by the ground, except
	# around the Pedder Street Underpass, whose floor lies below it.
	var sea_x:float=(b[0]+b[2])*.5
	var sea_z:float=(b[1]+b[3])*.5-2000
	var sea:=Rect2(sea_x-8000,sea_z-4500,16000,9000)
	var hole:=Rect2()
	for r in up_open_rect:hole=r if hole.size==Vector2.ZERO else hole.merge(r)
	if hole.size==Vector2.ZERO:
		box(Vector3(sea_x,water-.8,sea_z),Vector3(16000,1,9000),"438f9b")
	else:
		hole=hole.grow(6)
		for r in [Rect2(sea.position,Vector2(sea.size.x,hole.position.y-sea.position.y)),
				Rect2(Vector2(sea.position.x,hole.position.y),Vector2(hole.position.x-sea.position.x,sea.end.y-hole.position.y)),
				Rect2(Vector2(hole.end.x,hole.position.y),Vector2(sea.end.x-hole.end.x,sea.end.y-hole.position.y)),
				Rect2(Vector2(hole.position.x,hole.end.y),Vector2(hole.size.x,sea.end.y-hole.end.y))]:
			box(Vector3(r.get_center().x,water-.8,r.get_center().y),Vector3(r.size.x,1,r.size.y),"438f9b")
	var dashes:=0
	while dashes<900:
		var p:=Vector3(rng.randf_range(b[0]-400,b[2]+400),0,rng.randf_range(b[1]-1400,b[3]))
		if p.z>shore_z(p.x)+10 or (p.z>b[1] and D.road_height(p)>water+.05):continue
		box(Vector3(p.x,water-.28,p.z),Vector3(rng.randf_range(3,14),.02,.22),"83bdba")
		dashes+=1
	# Sea wall: granite coping, railing and a solid edge so the bus stays ashore.
	for line in data.coastlines:
		for i in range(line.size()-1):
			var a=pos(line[i][0],line[i][1])
			var c=pos(line[i+1][0],line[i+1][1])
			if a.distance_to(c)<.5:continue
			strip(a,c,3,"c1c0aa",.04)
			beam(a+Vector3(0,.9,0),c+Vector3(0,.9,0),.13,"566d69")
			box(a+Vector3(0,.5,0),Vector3(.15,1,.15),"566d69")
			var t:Vector3=c-a
			var near:Dictionary=D._closest((a+c)*.5)
			if Vector2(near.point.x-(a.x+c.x)*.5,near.point.z-(a.z+c.z)*.5).length()<float(near.edge.width)*.5+3:continue
			box((a+c)*.5+Vector3(0,1.2,0),Vector3(.3,2.6,Vector2(t.x,t.z).length()+.3),"718b7e",true,atan2(t.x,t.z))

func roads():
	var count:=0
	for e in D.road_segments():
		if e.get("underpass",false):continue
		var a:Vector3=e.a
		var b:Vector3=e.b
		var tangent:=(b-a).normalized()
		tangent.y=0
		var left:=Vector3.UP.cross(tangent).normalized()
		strip(a,b,e.width+3.8,"bdb7a5",.02)
		strip(a,b,e.width,"475659",.06)
		# Curbs are painted on the union boundary below, never across junctions.
		if not e.tram and (b-a).length()>6:
			strip(a.lerp(b,.25),a.lerp(b,.6),.12,"dbd5b8",.085)
		if count%6==0 and (b-a).length()>7:
			# A lamp on one carriageway's verge can sit in the next carriageway or a
			# junction: try both verges along the segment, else leave it out.
			var p:=Vector3.INF
			var out:=left
			for along in [.5,.3,.7]:
				for s in [1.0,-1.0]:
					var q:Vector3=a.lerp(b,along)+left*s*(e.width*.5+1)
					if p==Vector3.INF and not D.on_carriageway(q,.8) and not in_cut(Vector2(q.x,q.z),2.5):
						p=q
						out=left*s
			if p!=Vector3.INF:
				p.y=D.road_height(p)
				box(p+Vector3(0,3.8,0),Vector3(.12,7.6,.12),"66746c")
				beam(p+Vector3(0,7.6,0),p-out*2+Vector3(0,7.6,0),.15,"66746c")
				box(p-out*2+Vector3(0,7.5,0),Vector3(.6,.17,1.1),"e8ddae")

		count+=1
	for junction in data.get("junctions",[]):
		for triangle in junction.triangles:
			drape("475659",PackedVector2Array([Vector2(triangle[0][0],triangle[0][1]),Vector2(triangle[1][0],triangle[1][1]),Vector2(triangle[2][0],triangle[2][1])]),.06)
	# Static rails and moving trams share the same actual OSM railway spine.
	var rail_path:Array=D.tram_routes()[0]
	var pole_distance:=0.0
	for i in range(rail_path.size()-1):
		var a:Vector3=rail_path[i]
		var b:Vector3=rail_path[i+1]
		var tangent:=(b-a).normalized()
		var side:=Vector3.UP.cross(tangent).normalized()
		for offset in [-2.8,-1.35,1.35,2.8]:strip(a+side*offset,b+side*offset,.12,"a1aba4",.105)
		for offset in [-2.075,2.075]:beam(a+side*offset+Vector3(0,6.2,0),b+side*offset+Vector3(0,6.2,0),.04,"48575a")
		pole_distance+=a.distance_to(b)
		if pole_distance>35:
			pole_distance=0
			beam(a-side*10+Vector3(0,6.5,0),a+side*10+Vector3(0,6.5,0),.055,"48575a")
	for line in data.curb_lines:
		for i in range(line.size()-1):
			strip(pos(line[i][0],line[i][1]),pos(line[i+1][0],line[i+1][1]),.12,"d5b261",.095)
	# Pedestrian streets remain rendered, but absent from the bus routing graph.
	for way in data.pedestrian:
		for i in range(way.points.size()-1):
			var a=pos(way.points[i][0],way.points[i][1])
			var b=pos(way.points[i+1][0],way.points[i+1][1])
			strip(a,b,3.6,"b4ab95",.04)
			# Stairs are no longer painted as flat crossbars: on the draped ground they
			# read as broken road markings.


func flush():
	for color in batches:
		var mm:=MultiMesh.new()
		mm.transform_format=MultiMesh.TRANSFORM_3D
		var mesh:=BoxMesh.new()
		mesh.material=material(color)
		mm.mesh=mesh
		mm.instance_count=batches[color].size()
		for i in mm.instance_count:mm.set_instance_transform(i,batches[color][i])
		var instance:=MultiMeshInstance3D.new()
		instance.multimesh=mm
		instance.name="Detail_"+color
		city.add_child(instance)
		instance.owner=city
	for bucket in meshes:
		var st:=SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		# Walls, tiles and soffits are hard-edged: no smoothing round their corners.
		if bucket in [UP_CUT_WALL,UP_TILE,UP_CEILING]:st.set_smooth_group(-1)
		for i in meshes[bucket].v.size():
			st.set_uv(meshes[bucket].uv[i])
			st.add_vertex(meshes[bucket].v[i])
		st.generate_normals()
		st.index()
		var mesh:=st.commit()
		ResourceSaver.save(mesh,"res://assets/city/roads/%s.res"%bucket,ResourceSaver.FLAG_CHANGE_PATH|ResourceSaver.FLAG_COMPRESS)
		mesh.take_over_path("res://assets/city/roads/%s.res"%bucket)
		var instance:=MeshInstance3D.new()
		instance.mesh=mesh
		instance.name="Surface_"+bucket
		if bucket.begins_with("facade_") or bucket=="glass":
			var m:=ShaderMaterial.new()
			m.shader=load("res://assets/shaders/facade.gdshader")
			m.set_shader_parameter("paint",Color(bucket.trim_prefix("facade_")) if bucket!="glass" else Color("769a9c"))
			m.set_shader_parameter("glass",bucket=="glass")
			instance.material_override=m
		else:instance.material_override=material("aca894" if bucket=="terrain" else bucket)
		city.add_child(instance)
		instance.owner=city

func _initialize():
	if DisplayServer.get_name()=="headless":
		push_error("Bake with renderer so MultiMesh buffers are preserved")
		quit(1)
		return
	DirAccess.make_dir_recursive_absolute("res://assets/city/roads")
	rng.seed=8311
	data=D.map_data()
	city=Node3D.new()
	city.name="SheungWanCentral"
	solid=StaticBody3D.new()
	solid.name="DistrictCollision"
	city.add_child(solid)
	solid.owner=city
	load_survey_footprints()
	var t:Dictionary=data.terrain
	heights=FileAccess.get_file_as_bytes(t.file).to_float32_array()
	grid_nx=int(t.nx)
	grid_nz=int(t.nz)
	grid_origin=Vector2(t.origin[0],t.origin[1])
	for q in data.region:region.append(Vector2(q[0],q[1]))
	var wall_info:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://assets/map_data/walls.json"))
	for cell in wall_info.cells:wall_cells[Vector2i(int(cell.i),int(cell.j))]=true
	_up_load()
	terrain()
	filter_furniture=true
	roads()
	filter_furniture=false
	walls()
	underpass()
	flyovers()
	filter_furniture=true
	street_furniture()
	filter_furniture=false
	FileAccess.open("res://docs/city_dropped_furniture.json",FileAccess.WRITE).store_string(JSON.stringify(dropped_furniture,"  "))
	batches.erase("718b7e") # Boundary volumes are collision-only, never skyline walls.
	flush()
	for node in terrain_nodes:
		city.add_child(node)
		node.owner=city
	lighting()
	var packed:=PackedScene.new()
	packed.pack(city)
	ResourceSaver.save(packed,"res://scenes/district.tscn")
	print("CITY_BAKED building-free roads, ",batches.size()," instanced batches")
	city.free()
	quit()

func lighting():
	var env:=WorldEnvironment.new()
	env.environment=Environment.new()
	env.environment.background_mode=Environment.BG_COLOR
	env.environment.background_color=Color("a6cccf")
	env.environment.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
	env.environment.ambient_light_color=Color("c1d5d3")
	env.environment.ambient_light_energy=.48
	env.environment.tonemap_mode=Environment.TONE_MAPPER_LINEAR
	env.environment.fog_enabled=true
	env.environment.fog_light_color=Color("b1cbca")
	env.environment.fog_density=.00065
	city.add_child(env)
	env.owner=city
	var sun:=DirectionalLight3D.new()
	sun.rotation_degrees=Vector3(-48,-28,0)
	sun.light_color=Color("ffe3b9")
	sun.light_energy=1.0
	sun.shadow_enabled=true
	sun.directional_shadow_max_distance=160
	city.add_child(sun)
	sun.owner=city

func local_box(center:Vector3,offset:Vector3,size:Vector3,color:String,rot:float,collision:=false):
	box(center+Basis(Vector3.UP,rot)*offset,size,color,collision,rot)

func walls():
	# Level changes in the road corridor are retaining walls, as on the real
	# streets: dark rubble granite with railings up the hill (Bonham Road), cast
	# concrete with a parapet in low Central (the Connaught Road Central cut).
	# Each cell's stretched triangles were dropped; it is rebuilt as a flat cap at
	# the upper level, a floor at the lower level and a vertical face between.
	var info:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://assets/map_data/walls.json"))
	for cell in info.cells:
		var upper:=_wall_points(cell.upper)
		var lower:=_wall_points(cell.lower)
		var cap:="475659" if cell.upper_road else ("bdb7a5" if cell.upper_walk else "terrain")
		var floor_bucket:="475659" if cell.lower_road else "bdb7a5"
		_wall_fan(cap,upper,.06 if cell.upper_road else (.02 if cell.upper_walk else -.18),true)
		_wall_fan(floor_bucket,lower,.06 if cell.lower_road else .02,false)
		var w:Array=cell.wall
		var top_a:=Vector3(w[0][0],w[0][1],w[0][2])
		var bottom_a:=Vector3(w[1][0],w[1][1]-.3,w[1][2])
		var top_b:=Vector3(w[2][0],w[2][1],w[2][2])
		var bottom_b:=Vector3(w[3][0],w[3][1]-.3,w[3][2])
		var colour:String=WALL_COLOURS[cell.style]
		# One face, toward the lower level (the side anyone sees it from).
		var centre:=Vector3.ZERO
		for q in lower:centre+=q
		centre/=lower.size()
		var face:Array=[top_a,top_b,bottom_b,bottom_a]
		if (top_b-top_a).cross(bottom_a-top_a).dot(centre-(top_a+top_b)*.5)>0:face=[top_a,bottom_a,bottom_b,top_b]
		add_tri(colour,face[0],face[1],face[2])
		add_tri(colour,face[0],face[2],face[3])
		wall_faces.append_array(PackedVector3Array([top_a,top_b,bottom_b,top_a,bottom_b,bottom_a]))
		if not cell.upper_walk:continue
		var run:=top_b-top_a
		var flat:=Vector2(run.x,run.z).length()
		if flat<.05:continue
		var mid:=(top_a+top_b)*.5
		var rot:=atan2(run.x,run.z)
		if cell.style=="concrete":
			box(mid+Vector3(0,.5,0),Vector3(.25,1.0,flat+.02),"9a978f",false,rot)
		else:
			box(top_a+Vector3(0,.55,0),Vector3(.07,1.1,.07),"566d69")
			for h in [.55,1.05]:beam(top_a+Vector3(0,h,0),top_b+Vector3(0,h,0),.05,"566d69")
		var up:=Vector3(0,1.1,0)
		wall_faces.append_array(PackedVector3Array([top_a,top_b,top_b+up,top_a,top_b+up,top_a+up]))
	if wall_faces.is_empty():return
	var shape:=ConcavePolygonShape3D.new()
	shape.backface_collision=true
	shape.set_faces(wall_faces)
	ResourceSaver.save(shape,"res://assets/city/roads/wall_collision.res",ResourceSaver.FLAG_CHANGE_PATH|ResourceSaver.FLAG_COMPRESS)
	shape.take_over_path("res://assets/city/roads/wall_collision.res")
	var collider:=CollisionShape3D.new()
	collider.name="RetainingWalls"
	collider.shape=shape
	solid.add_child(collider)
	collider.owner=city
	print("WALLS ",info.cells.size()," cells")

func _wall_points(points:Array)->Array[Vector3]:
	var out:Array[Vector3]=[]
	for v in points:out.append(Vector3(v[0],v[1],v[2]))
	return out

func _wall_fan(bucket:String,points:Array[Vector3],lift:float,solid_top:bool):
	for k in range(1,points.size()-1):
		var p0:=points[0]+Vector3(0,lift,0)
		var p1:=points[k]+Vector3(0,lift,0)
		var p2:=points[k+1]+Vector3(0,lift,0)
		if (p1-p0).cross(p2-p0).y>0:add_tri(bucket,p0,p2,p1)
		else:add_tri(bucket,p0,p1,p2)
		if solid_top:wall_faces.append_array(PackedVector3Array([points[0],points[k],points[k+1]]))

func flyovers():
	# High Connaught viaduct. Ground roads are separate and remain fully drivable.
	for way in data.flyovers:
		for i in range(way.points.size()-1):
			var a:=pos(way.points[i][0],way.points[i][1],10)
			var b:=pos(way.points[i+1][0],way.points[i+1][1],10)
			var t:=(b-a).normalized()
			var side:=Vector3.UP.cross(t).normalized()*5
			quad("8b9993",a-side,b-side,b+side,a+side)
			for s in [-1,1]:beam(a+side*s+Vector3(0,.65,0),b+side*s+Vector3(0,.65,0),.6,"9baba3")
			if i%4==0:
				var near:=D.nearest_road(a)
				if Vector2(a.x-near.x,a.z-near.z).length()>16:box(a-Vector3(0,5,0),Vector3(1.7,10,1.7),"99a69c",true)

func stop_furniture(p:Vector3,q:Vector3,t:Vector3,number:String,short:String,street:String):
	p.y=D.road_height(p) # stored stop heights predate the road grading
	q.y=D.road_height(q)
	var side:=Vector3.UP.cross(t)
	var rot:=atan2(t.x,t.z)
	strip(p-t*7,p+t*7,2.8,"d8b768",.11)
	strip(p-t*6.7,p+t*6.7,2.5,"4d6260",.12)
	# Shelter deliberately on the sidewalk, parallel to street.
	box(q+Vector3(0,2.8,0),Vector3(2.5,.22,6),"44776b",false,rot)
	for along in [-2.6,2.6]:box(q+t*along+side*.7+Vector3(0,1.4,0),Vector3(.12,2.8,.12),"c5c4aa")
	box(q+side*.65+Vector3(0,.65,0),Vector3(.65,.18,4.3),"9c6c51",false,rot)
	var pole:=q+t*4
	box(pole+Vector3(0,1.7,0),Vector3(.12,3.4,.12),"bbbfa8")
	box(pole+Vector3(0,3,0),Vector3(.18,1.1,1.1),"ac483c",false,rot)
	text3d(number,pole-side*.14+Vector3(0,3,0),55 if number.length()<3 else 26,Color("fff0bd"),rot-PI/2)
	text3d(short,q-side*1.28+Vector3(0,2.8,0),29,Color("fff0bd"),rot-PI/2)
	# Paired street name signs are readable from the approach.
	var sign:=q-t*5.5
	box(sign+Vector3(0,1.8,0),Vector3(.1,3.6,.1),"65776a")
	box(sign+Vector3(0,3.5,0),Vector3(3.8,.7,.12),"397166",false,rot-PI/2)
	text3d(street,sign-side*.08+Vector3(0,3.5,0),20,Color("eee4c2"),rot-PI/2)

func street_furniture():
	for i in D.RACE_STOP_POS.size():
		stop_furniture(D.RACE_STOP_POS[i],D.RACE_STOP_CURBS[i],D.RACE_STOP_TANGENTS[i],str(i+1),D.RACE_STOP_SHORT[i],data.stops[i].street)
	# Free-roam stops beyond the race set: the pole flag lists real TD routes.
	for row in data.get("roam_stops",[]):
		if row.get("race_index",-1)>=0:continue
		var routes:Array=row.get("td_stop",{}).get("routes",[])
		stop_furniture(D.vector(row.position),D.vector(row.curb),D.vector(row.tangent)," ".join(routes.slice(0,3)) if routes else "BUS",row.short,row.street)
	# Small market stalls in pedestrian lanes, clear of drivable service bays.
	var placed:=0
	for way in data.pedestrian:
		if way.steps or way.points.size()<2:continue
		if not ("Market" in way.name or "Lascar" in way.name or "Peel" in way.name):continue
		for pp in way.points:
			var p:=pos(pp[0],pp[1])
			if p.distance_to(D.nearest_road(p))<10:continue
			box(p+Vector3(0,.6,0),Vector3(2.5,1.2,1.4),"947456")
			box(p+Vector3(0,2.5,0),Vector3(3,.15,2.2),"508b72" if placed%2==0 else "b35e47")
			for x in [-1.25,1.25]:box(p+Vector3(x,1.3,0),Vector3(.07,2.6,.07),"7d7862")
			for x in [-.8,0,.8]:box(p+Vector3(x,1.4,0),Vector3(.55,.45,.7),"b9ad70")
			placed+=1
	# Trees frame harbour and Hollywood Road Park; seeded placement avoids roadway.
	for i in 420:
		var x:=rng.randf_range(-2850,2300)
		var z:=shore_z(x)+rng.randf_range(8,16)
		if i>375:x=rng.randf_range(-450,-385);z=rng.randf_range(-6,50)
		if not Geometry2D.is_point_in_polygon(Vector2(x,z),region) or D.road_height(Vector3(x,0,z))<D.water_level()+.3:continue
		var p:=pos(x,z)
		if p.distance_to(D.nearest_road(p))<17:continue
		box(p+Vector3(0,2,0),Vector3(.45,4,.45),"807a55")
		box(p+Vector3(0,4.8,0),Vector3(4.5,3.6,4.5),"75966b",false,.4)
		box(p+Vector3(0,6.2,0),Vector3(3.3,2.4,3.3),"8da877",false,.7)
	# Street ends meet visible maintenance barriers; background buildings continue beyond bounds.
	var closed:Dictionary={}
	var inner:=Geometry2D.offset_polygon(region,-8)[0]
	for e in D.road_segments():
		for point in [e.a,e.b]:
			if Geometry2D.is_point_in_polygon(Vector2(point.x,point.z),inner):continue
			var key:=Vector2i(int(point.x/16),int(point.z/16))
			if closed.has(key):continue
			closed[key]=true
			var tangent:Vector3=(e.b-e.a).normalized()
			var side:=Vector3.UP.cross(tangent)
			var rotation:=atan2(tangent.x,tangent.z)
			for n in range(-2,3):
				var p:Vector3=point+side*n*2.7
				p.y=D.road_height(p)
				box(p+Vector3(0,.7,0),Vector3(2.4,1.4,.65),"cfad58",false,rotation)
				box(p+Vector3(0,.7,0),Vector3(.65,1.45,.7),"eee0b4",false,rotation)

	filter_furniture=false
	# Physical boundary barriers prevent escape; road-end construction stripes explain closure.
	for i in region.size():
		var a:=region[i]
		var c:=region[(i+1)%region.size()]
		if a.distance_to(c)<.5:continue
		var mid:=(a+c)*.5
		box(Vector3(mid.x,D.road_height(Vector3(mid.x,0,mid.y))+40,mid.y),Vector3(2,140,a.distance_to(c)+2),"718b7e",true,atan2(c.x-a.x,c.y-a.y))

# --- Pedder Street Underpass ------------------------------------------------
# Connaught Road Central dips under Pedder Street: two open ramps between cast
# concrete walls with parapets, and a covered box with a tiled interior, a
# central wall and ceiling lights. Laid out by tools/city/underpass.py from the
# OSM centrelines; the ground around it is cut out exactly and its collider has
# a hole there, covered by this structure and a lip of street surface.

func _up_load():
	if not FileAccess.file_exists("res://assets/map_data/underpass.json"):return
	up=JSON.parse_string(FileAccess.get_file_as_string("res://assets/map_data/underpass.json"))
	for q in up.centre:up_c.append(Vector2(q[0],q[1]))
	var n:=up_c.size()
	for k in n:
		var t:=(up_c[mini(k+1,n-1)]-up_c[maxi(k-1,0)]).normalized()
		up_l.append(Vector2(t.y,-t.x))
	var outer:float=float(up.half)+float(up.wall)
	for span in [[float(up.cut[0]),float(up.covered[0])],[float(up.covered[1]),float(up.cut[1])]]:
		var left:=PackedVector2Array()
		var right:=PackedVector2Array()
		for s in _up_stations(span[0],span[1]):
			left.append(up_at(s,outer))
			right.append(up_at(s,-outer))
		right.reverse()
		left.append_array(right)
		up_open.append(left)
		var rect:=Rect2(left[0],Vector2.ZERO)
		for q in left:rect=rect.expand(q)
		up_open_rect.append(rect)

func _up_stations(a:float,b:float)->Array[float]:
	var out:Array[float]=[a]
	var step:float=float(up.step)
	var s:=(floorf(a/step)+1)*step
	while s<b-.05:
		if s>a+.05:out.append(s)
		s+=step
	out.append(b)
	return out

func up_at(s:float,o:float)->Vector2:
	var step:float=float(up.step)
	var k:=clampi(int(floor(s/step)),0,up_c.size()-2)
	var u:=s/step-k
	return up_c[k].lerp(up_c[k+1],u)+up_l[k].lerp(up_l[k+1],u).normalized()*o

func up_tangent(s:float)->Vector2:
	var step:float=float(up.step)
	var k:=clampi(int(floor(s/step)),0,up_c.size()-2)
	return (up_c[k+1]-up_c[k]).normalized()

# Surface height exactly as drape() and terrain() triangulate the 2 m grid.
func ground_y(x:float,z:float)->float:
	var fx:=(x-grid_origin.x)/2.0
	var fz:=(z-grid_origin.y)/2.0
	var i:=int(floor(fx))
	var j:=int(floor(fz))
	var u:=fx-i
	var v:=fz-j
	var ha:=grid_height(i,j)
	var hb:=grid_height(i+1,j)
	var hc:=grid_height(i+1,j+1)
	var hd:=grid_height(i,j+1)
	if u>=v:return ha+(hb-ha)*u+(hc-hb)*v
	return ha+(hd-ha)*v+(hc-hd)*u

# Floor: the designed profile, blended over 12 m into the street's own cross
# slope where each ramp leaves it, so the join has no step.
func up_floor(s:float,o:float)->float:
	var step:float=float(up.step)
	var prof:Array=up.floor_profile
	var k:=clampi(int(floor(s/step)),0,prof.size()-2)
	var base:=lerpf(float(prof[k]),float(prof[k+1]),s/step-k)
	var a:float=float(up.cut[0])
	var b:float=float(up.cut[1])
	var west:=s-a<b-s
	var blend:=1.0-smoothstep(0.0,12.0,(s-a) if west else (b-s))
	if blend<=0.0:return base
	var p:=up_at(s,o)
	var street:float=float(up.street[0 if west else 1])
	return base+(ground_y(p.x,p.y)-street)*blend

func touches_cut(rect:Rect2)->bool:
	for r in up_open_rect:
		if r.intersects(rect):return true
	return false

func in_cut(p:Vector2,margin:=0.0)->bool:
	for k in up_open.size():
		if not up_open_rect[k].grow(margin).has_point(p):continue
		if Geometry2D.is_point_in_polygon(p,up_open[k]):return true
		if margin>0:
			var poly:=up_open[k]
			for i in poly.size():
				if Geometry2D.get_closest_point_to_segment(p,poly[i],poly[(i+1)%poly.size()]).distance_to(p)<margin:return true
	return false

# Polygons minus the open ramps (tiny pieces against huge clip polygons: no holes).
func cut_away(parts:Array,rect:Rect2)->Array:
	if up_open.is_empty() or not touches_cut(rect):return parts
	for k in up_open.size():
		if not up_open_rect[k].intersects(rect):continue
		var next:=[]
		for part in parts:
			next.append_array(Geometry2D.clip_polygons(part,up_open[k]))
		parts=next
	return parts

func _cell_parts(i:int,j:int,rect:Rect2)->Array:
	var a:=grid_origin+Vector2(i*2,j*2)
	var tris:=[PackedVector2Array([a,a+Vector2(2,0),a+Vector2(2,2)]),PackedVector2Array([a,a+Vector2(2,2),a+Vector2(0,2)])]
	return cut_away(tris,rect)

# Triangle facing `toward` (Godot's front face is clockwise as seen).
func up_tri(bucket:String,p0:Vector3,p1:Vector3,p2:Vector3,toward:Vector3,collide:=true):
	if (p1-p0).cross(p2-p0).dot(toward)>0:add_tri(bucket,p0,p2,p1)
	else:add_tri(bucket,p0,p1,p2)
	if collide:up_faces.append_array(PackedVector3Array([p0,p1,p2]))

func up_quad(bucket:String,a:Vector3,b:Vector3,c:Vector3,d:Vector3,toward:Vector3,collide:=true):
	up_tri(bucket,a,b,c,toward,collide)
	up_tri(bucket,a,c,d,toward,collide)

func up_p(s:float,o:float,y:float)->Vector3:
	var q:=up_at(s,o)
	return Vector3(q.x,y,q.y)

func underpass():
	if up.is_empty():return
	var half:float=float(up.half)
	var outer:float=half+float(up.wall)
	var lane:float=float(up.lane_offset)
	var ceiling:float=float(up.ceiling)
	var cov0:float=float(up.covered[0])
	var cov1:float=float(up.covered[1])
	var a:float=float(up.cut[0])
	var b:float=float(up.cut[1])
	var stations:=_up_stations(a,b)
	for s in [cov0,cov1,a+UP_MEDIAN_IN,b-UP_MEDIAN_IN]:
		if not stations.has(s):stations.append(s)
	stations.sort()
	# Floor columns: walls, carriageway edges, lane lines and the median.
	var cols:=[-half,-lane-3.5,-lane,-lane+3.5,-.3,.3,lane-3.5,lane,lane+3.5,half]
	var dash:=0.0
	for n in stations.size()-1:
		var s0:float=stations[n]
		var s1:float=stations[n+1]
		var sm:=(s0+s1)*.5
		var covered:=sm>cov0 and sm<cov1
		var t0:=up_tangent(s0)
		var fwd:=Vector3(t0.x,0,t0.y)
		# Floor (collides exactly; drawn 6 cm up like the draped streets).
		for c in cols.size()-1:
			var o0:float=cols[c]
			var o1:float=cols[c+1]
			var q:=[up_p(s0,o0,up_floor(s0,o0)),up_p(s1,o0,up_floor(s1,o0)),up_p(s1,o1,up_floor(s1,o1)),up_p(s0,o1,up_floor(s0,o1))]
			up_faces.append_array(PackedVector3Array([q[0],q[1],q[2],q[0],q[2],q[3]]))
			var lift:=Vector3(0,.06,0)
			up_quad(UP_FLOOR,q[0]+lift,q[1]+lift,q[2]+lift,q[3]+lift,Vector3.UP,false)
		# Paint: solid edge lines, dashed lane lines.
		for o in [-lane-3.5,-lane+3.5,lane-3.5,lane+3.5]:_up_line(s0,s1,o,.15)
		dash+=s1-s0
		if fmod(dash,9.0)<4.0:
			for o in [-lane,lane]:_up_line(s0,s1,o,.12)
		for side in [-1.0,1.0]:
			var nrm:=up_at(sm,0)-up_at(sm,side)
			var inward:=Vector3(nrm.x,0,nrm.y).normalized()
			var f0:=up_floor(s0,side*half)-.3
			var f1:=up_floor(s1,side*half)-.3
			if covered:
				up_quad(UP_TILE,up_p(s0,side*half,f0),up_p(s1,side*half,f1),up_p(s1,side*half,ceiling),up_p(s0,side*half,ceiling),inward)
				# Central wall between the two bores.
				up_quad(UP_TILE,up_p(s0,side*.25,f0),up_p(s1,side*.25,f1),up_p(s1,side*.25,ceiling),up_p(s0,side*.25,ceiling),-inward)
			else:
				# Side wall up to the street, then a parapet the wall's thickness.
				var ph0:=_up_parapet(s0)
				var ph1:=_up_parapet(s1)
				var g0:=up_p(s0,side*outer,0)
				var g1:=up_p(s1,side*outer,0)
				var top0:=ground_y(g0.x,g0.z)+.06+ph0
				var top1:=ground_y(g1.x,g1.z)+.06+ph1
				up_quad(UP_CUT_WALL,up_p(s0,side*half,f0),up_p(s1,side*half,f1),up_p(s1,side*half,top1),up_p(s0,side*half,top0),inward)
				up_quad(UP_CUT_WALL,up_p(s0,side*half,top0),up_p(s1,side*half,top1),up_p(s1,side*outer,top1),up_p(s0,side*outer,top0),Vector3.UP)
				up_quad(UP_CUT_WALL,up_p(s0,side*outer,top0-ph0-.3),up_p(s1,side*outer,top1-ph1-.3),up_p(s1,side*outer,top1),up_p(s0,side*outer,top0),-inward)
				# Median barrier, from where the merging lanes at the ramp mouths
				# have separated (the street fit joins them on the median line).
				if minf(s0-a,b-s1)<UP_MEDIAN_IN-.01:continue
				var m0:=up_floor(s0,side*.3)
				var m1:=up_floor(s1,side*.3)
				up_quad(UP_CUT_WALL,up_p(s0,side*.3,m0-.1),up_p(s1,side*.3,m1-.1),up_p(s1,side*.2,m1+.9),up_p(s0,side*.2,m0+.9),-inward)
				if side>0:up_quad(UP_CUT_WALL,up_p(s0,.2,m0+.9),up_p(s1,.2,m1+.9),up_p(s1,-.2,m1+.9),up_p(s0,-.2,m0+.9),Vector3.UP)
				for end in [[s0,-1.0],[s1,1.0]]:
					var se:float=end[0]
					if absf(se-(a+UP_MEDIAN_IN))>.01 and absf(se-(b-UP_MEDIAN_IN))>.01:continue
					var me:=up_floor(se,0)
					var tt:=up_tangent(se)
					var cap_dir:=Vector3(tt.x,0,tt.y)*(-1.0 if se<sm else 1.0)
					if side>0:up_quad(UP_CUT_WALL,up_p(se,.3,me-.1),up_p(se,-.3,me-.1),up_p(se,-.2,me+.9),up_p(se,.2,me+.9),cap_dir)
		if covered:
			# Ceiling, and a light over each lane every 6 m.
			for c in [[-half,-.25],[.25,half]]:
				up_quad(UP_CEILING,up_p(s0,c[0],ceiling),up_p(s1,c[0],ceiling),up_p(s1,c[1],ceiling),up_p(s0,c[1],ceiling),Vector3.DOWN)
			if int(round(sm/float(up.step)))%3==0:
				for o in [-lane-1.75,-lane+1.75,lane-1.75,lane+1.75]:
					var p:=up_p(sm,o,ceiling-.08)
					var rot:=atan2(fwd.x,fwd.z)
					box(p,Vector3(.35,.12,2.4),UP_LIGHT,false,rot)
	# Portals: a headwall from the ceiling to a parapet above the street.
	for portal in [[cov0,-1.0],[cov1,1.0]]:
		var s:float=portal[0]
		var t:=up_tangent(s)
		var out:=Vector3(t.x,0,t.y)*float(portal[1])  # toward the open ramp
		var back:=s-float(portal[1])*float(up.wall)
		var prev:=-outer
		for k in range(1,21):
			var o:=-outer+2.0*outer*k/20.0
			var g0:=up_p(s,prev,0)
			var g1:=up_p(s,o,0)
			var top0:=ground_y(g0.x,g0.z)+1.16
			var top1:=ground_y(g1.x,g1.z)+1.16
			up_quad(UP_CUT_WALL,up_p(s,prev,ceiling),up_p(s,o,ceiling),up_p(s,o,top1),up_p(s,prev,top0),out)
			up_quad(UP_CUT_WALL,up_p(s,prev,top0),up_p(s,o,top1),up_p(back,o,top1),up_p(back,prev,top0),Vector3.UP)
			up_quad(UP_CUT_WALL,up_p(back,prev,top0-1.4),up_p(back,o,top1-1.4),up_p(back,o,top1),up_p(back,prev,top0),-out)
			prev=o
	_up_lip()
	var shape:=ConcavePolygonShape3D.new()
	shape.backface_collision=true
	shape.set_faces(up_faces)
	ResourceSaver.save(shape,"res://assets/city/roads/underpass_collision.res",ResourceSaver.FLAG_CHANGE_PATH|ResourceSaver.FLAG_COMPRESS)
	shape.take_over_path("res://assets/city/roads/underpass_collision.res")
	var collider:=CollisionShape3D.new()
	collider.name="PedderStreetUnderpass"
	collider.shape=shape
	solid.add_child(collider)
	collider.owner=city
	print("UNDERPASS ",up_faces.size()/3," collision triangles")

func _up_parapet(s:float)->float:
	var a:float=float(up.cut[0])
	var b:float=float(up.cut[1])
	return lerpf(.35,1.1,smoothstep(0.0,8.0,minf(s-a,b-s)))

func _up_line(s0:float,s1:float,o:float,w:float):
	var y:=Vector3(0,.075,0)
	var q:=[up_p(s0,o-w*.5,up_floor(s0,o-w*.5)),up_p(s1,o-w*.5,up_floor(s1,o-w*.5)),up_p(s1,o+w*.5,up_floor(s1,o+w*.5)),up_p(s0,o+w*.5,up_floor(s0,o+w*.5))]
	up_quad(UP_PAINT,q[0]+y,q[1]+y,q[2]+y,q[3]+y,Vector3.UP,false)

# The street around the hole in the ground collider: every grid cell touching
# an open post, minus the ramps, at exactly the grid's own triangles.
func _up_lip():
	var cells:={}
	for h in up.get("holes",[]):
		for di in [-1,0]:
			for dj in [-1,0]:cells[Vector2i(int(h[0])+di,int(h[1])+dj)]=true
	for cell in cells:
		var rect:=Rect2(grid_origin+Vector2(cell.x*2,cell.y*2),Vector2(2,2))
		for part in _cell_parts(cell.x,cell.y,rect):
			for k in range(1,part.size()-1):
				for q in [part[0],part[k],part[k+1]]:up_faces.append(Vector3(q.x,ground_y(q.x,q.y),q.y))
