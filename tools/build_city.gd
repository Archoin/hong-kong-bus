extends SceneTree
# Bakes scenes/district.tscn: harbour, tram rails, flyovers, underpass, stops and region walls.
# Run with a renderer, not --headless.
# The land, roads, pavements, kerbs, road paint and retaining walls are NOT here: they are the surveyed tiles in
# assets/city/ground/, which scripts/city_ground.gd puts in the scene. This tool writes what that script needs:
# the tiles' collision, and the tiles the underpass ramps are cut out of. Run tools/city/road_heights.py first.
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
const CELL := 0.5 # spacing of tools/cache/ground_heights.bin (tools/city/road_heights.py)
const GROUND := "res://assets/city/ground"
const HIGHWAYS := "res://assets/city/highways"
const HIGHWAY_BLEND := 120.0 # m over which an old plate climbs to the end of a rebuilt road
const HIGHWAY_STUB := 12.0 # shorter leftovers of an old plate are dropped
var highway_decks:Array[PackedVector2Array]=[]
var highway_ends:Array[Vector3]=[]
# Where a rebuilt road runs below the ground beside it (tools/city/highway/cutting.py): the whole cutting has no ground collider,
# and all of it but the street that crosses over it is taken out of the ground tiles.
var hw_hole:Array[PackedVector2Array]=[]
var hw_hole_rect:Array[Rect2]=[]
var hw_open:Array[PackedVector2Array]=[]
var hw_open_rect:Array[Rect2]=[]
var hw_site:Array[String]=[] # whose cutting each hole is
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
const UP_TRIM:=2.5 # the tiles are trimmed this far beside the ramps; _up_lip() fills the strip at street level
const UP_TRIM_PORTAL:=4.0 # and this far past each portal (both as RAMP_PAD_M, PORTAL_PAD_M in road_heights.py)
var up_trim:Array[PackedVector2Array]=[]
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
		dropped_furniture.append({"position":[p.x,p.y,p.z],"size":[size.x,size.y,size.z],"reason":"Inside an underpass or a cutting"})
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

# Rails, stop bays and copings are cut along the 0.5 m height grid, so they lie on the drawn ground.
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
	for i in range(int(floor((lo.x-x0)/CELL)),int(floor((hi.x-x0)/CELL))+1):
		for j in range(int(floor((lo.y-z0)/CELL)),int(floor((hi.y-z0)/CELL))+1):
			var gx:=x0+i*CELL
			var gz:=z0+j*CELL
			var ha:=grid_height(i,j)
			var hb:=grid_height(i+1,j)
			var hc:=grid_height(i+1,j+1)
			var hd:=grid_height(i,j+1)
			var a:=Vector2(gx,gz)
			var b:=Vector2(gx+CELL,gz)
			var c:=Vector2(gx+CELL,gz+CELL)
			var d:=Vector2(gx,gz+CELL)
			for lower in [true,false]:
				var tri:=PackedVector2Array([a,b,c]) if lower else PackedVector2Array([a,c,d])
				for part:PackedVector2Array in cut_away(Geometry2D.intersect_polygons(poly,tri),Rect2(a,Vector2(CELL,CELL))):
					if part.size()<3:continue
					var verts:Array[Vector3]=[]
					for q in part:
						var u:=(q.x-gx)/CELL
						var v:=(q.y-gz)/CELL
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

func harbour():
	var water:float=D.water_level()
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
			strip(a,c,3,"c1c0aa",.03)
			beam(a+Vector3(0,.9,0),c+Vector3(0,.9,0),.13,"566d69")
			box(a+Vector3(0,.5,0),Vector3(.15,1,.15),"566d69")
			var t:Vector3=c-a
			var near:Dictionary=D._closest((a+c)*.5)
			if Vector2(near.point.x-(a.x+c.x)*.5,near.point.z-(a.z+c.z)*.5).length()<float(near.edge.width)*.5+3:continue
			box((a+c)*.5+Vector3(0,1.2,0),Vector3(.3,2.6,Vector2(t.x,t.z).length()+.3),"718b7e",true,atan2(t.x,t.z))

# Tram rails and wires. The road itself is in the ground tiles.
# Street lamps are left out: they need their own pass that places them on the surveyed kerbs (TODO.md).
func roads():
	# Static rails and moving trams share the same actual OSM railway spine.
	var rail_path:Array=D.tram_routes()[0]
	var pole_distance:=0.0
	for i in range(rail_path.size()-1):
		var a:Vector3=rail_path[i]
		var b:Vector3=rail_path[i+1]
		var tangent:=(b-a).normalized()
		var side:=Vector3.UP.cross(tangent).normalized()
		for offset in [-2.8,-1.35,1.35,2.8]:strip(a+side*offset,b+side*offset,.12,"a1aba4",.02)
		for offset in [-2.075,2.075]:beam(a+side*offset+Vector3(0,6.2,0),b+side*offset+Vector3(0,6.2,0),.04,"48575a")
		pole_distance+=a.distance_to(b)
		if pole_distance>35:
			pole_distance=0
			beam(a-side*10+Vector3(0,6.5,0),a+side*10+Vector3(0,6.5,0),.055,"48575a")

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
		else:instance.material_override=material(bucket)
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
	var per_post:=int(round(float(t.step)/CELL))
	grid_nx=(int(t.nx)-1)*per_post+1
	grid_nz=(int(t.nz)-1)*per_post+1
	heights=FileAccess.get_file_as_bytes("res://tools/cache/ground_heights.bin").to_float32_array()
	if heights.size()!=grid_nx*grid_nz:
		push_error("tools/cache/ground_heights.bin is missing or stale: run tools/city/road_heights.py")
		quit(1)
		return
	grid_origin=Vector2(t.origin[0],t.origin[1])
	for q in data.region:region.append(Vector2(q[0],q[1]))
	_up_load()
	_hw_load()
	if not "--scene-only" in OS.get_cmdline_user_args():ground()
	harbour()
	filter_furniture=true
	roads()
	filter_furniture=false
	underpass()
	highways()
	flyovers()
	filter_furniture=true
	street_furniture()
	filter_furniture=false
	FileAccess.open("res://docs/city_dropped_furniture.json",FileAccess.WRITE).store_string(JSON.stringify(dropped_furniture,"  "))
	batches.erase("718b7e") # Boundary volumes are collision-only, never skyline walls.
	flush()
	var tiles:=Node3D.new()
	tiles.name="CityGround"
	tiles.set_script(load("res://scripts/city_ground.gd"))
	city.add_child(tiles)
	tiles.owner=city
	lighting()
	var packed:=PackedScene.new()
	packed.pack(city)
	ResourceSaver.save(packed,"res://scenes/district.tscn")
	print("CITY_BAKED ",batches.size()," instanced batches")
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

func flyovers():
	# High Connaught viaduct. Ground roads are separate and remain fully drivable.
	# Plain plates 10 m up, until a stretch is rebuilt from parameters (highways()).
	for line in flyover_lines():
		for i in range(line.size()-1):
			var a:Vector3=line[i]
			var b:Vector3=line[i+1]
			var t:=(b-a).normalized()
			var side:=Vector3.UP.cross(t).normalized()*5
			quad("8b9993",a-side,b-side,b+side,a+side)
			quad(UP_FLOOR,a+side,b+side,b-side,a-side) # the same plate seen from above
			for s in [-1,1]:beam(a+side*s+Vector3(0,.65,0),b+side*s+Vector3(0,.65,0),.6,"9baba3")
			if i%4==0:
				var near:=D.nearest_road(a)
				if Vector2(a.x-near.x,a.z-near.z).length()>16:
					var tall:=a.y-D.road_height(a)
					box(a-Vector3(0,tall*.5,0),Vector3(1.7,tall,1.7),"99a69c",true)

# The rebuilt elevated roads (tools/city/highway/build_highway.py --game): collision from the near mesh, a wall no one
# sees across each end that stops in the air, and what flyover_lines() needs. scripts/city_ground.gd shows the road.
func highways():
	DirAccess.make_dir_recursive_absolute(HIGHWAYS+"/collision")
	for file in DirAccess.get_files_at(HIGHWAYS):
		if not file.ends_with(".json"):continue
		var site:=file.get_basename()
		var plan:Dictionary=JSON.parse_string(FileAccess.get_file_as_string(HIGHWAYS+"/"+file))
		var faces:={"road":PackedVector3Array(),"walls":PackedVector3Array()}
		var scene:Node=load("%s/%s.glb"%[HIGHWAYS,site]).instantiate()
		for node in scene.find_children("Near_*","MeshInstance3D",true,false):
			for s in node.mesh.get_surface_count():
				var kind:String={"deck_asphalt":"road","highway_concrete":"walls","retaining_concrete":"walls","fw_concrete":"road"}.get(node.mesh.surface_get_material(s).resource_name,"")
				if kind=="":continue
				var arrays:Array=node.mesh.surface_get_arrays(s)
				if arrays[Mesh.ARRAY_INDEX]==null:faces[kind].append_array(arrays[Mesh.ARRAY_VERTEX])
				else:
					for k in arrays[Mesh.ARRAY_INDEX]:faces[kind].append(arrays[Mesh.ARRAY_VERTEX][k])
		scene.free()
		faces.road.append_array(_hw_lip(site))
		for end in plan.open_ends:
			var a:=D.vector(end[0])
			var b:=D.vector(end[1])
			var up:=Vector3(0,6,0)
			faces.walls.append_array(PackedVector3Array([a,b,b+up,a,b+up,a+up]))
			highway_ends.append((a+b)*.5)
		for guard in plan.get("guards",[]):
			for i in guard.size()-1:
				var a:=D.vector(guard[i])
				var b:=D.vector(guard[i+1])
				var up:=Vector3(0,1.1,0)
				faces.walls.append_array(PackedVector3Array([a,b,b+up,a,b+up,a+up]))
		for deck in plan.decks:
			var outline:=PackedVector2Array()
			for q in deck:outline.append(Vector2(q[0],q[1]))
			highway_decks.append_array(Geometry2D.offset_polygon(outline,4.0))
		for kind in faces:
			var shape:=ConcavePolygonShape3D.new()
			shape.backface_collision=true
			shape.set_faces(faces[kind])
			ResourceSaver.save(shape,"%s/collision/%s_%s.res"%[HIGHWAYS,site,kind],ResourceSaver.FLAG_COMPRESS)
		print("HIGHWAY ",site," ",faces.road.size()/3," road and ",faces.walls.size()/3," wall triangles")

# The old plates' centre lines, without what the rebuilt roads cover. Near an open end of a rebuilt road
# the plates climb or drop to meet it.
func flyover_lines()->Array:
	var out:=[]
	for way in data.flyovers:
		var line:=PackedVector3Array()
		for q in way.points:line.append(pos(q[0],q[1],10))
		var flat:=PackedVector2Array()
		var touched:=false
		for k in line.size():
			var q:=line[k]
			if k>0:
				var steps:=int(ceil(line[k-1].distance_to(q)/10))
				for j in range(1,steps):flat.append(Vector2(q.x,q.z).lerp(Vector2(line[k-1].x,line[k-1].z),1.0-float(j)/steps))
			flat.append(Vector2(q.x,q.z))
		for q in flat:touched=touched or highway_ends.any(func(e:Vector3):return Vector2(e.x,e.z).distance_to(q)<HIGHWAY_BLEND) or highway_decks.any(func(d:PackedVector2Array):return Geometry2D.is_point_in_polygon(q,d))
		if not touched:
			out.append(line)
			continue
		var parts:=[flat]
		for deck in highway_decks:
			var next:=[]
			for part in parts:next.append_array(Geometry2D.clip_polyline_with_polygon(part,deck))
			parts=next
		for part:PackedVector2Array in parts:
			var length:=0.0
			for k in range(1,part.size()):length+=part[k].distance_to(part[k-1])
			if length<HIGHWAY_STUB:
				print("FLYOVER stub dropped: ",way.name," ",part[0]," ",snappedf(length,.1)," m")
				continue
			for e in highway_ends: # start exactly at the end of the rebuilt road
				if part[0].distance_to(Vector2(e.x,e.z))<10:part.insert(0,Vector2(e.x,e.z))
				elif part[-1].distance_to(Vector2(e.x,e.z))<10:part.append(Vector2(e.x,e.z))
			var raised:=[]
			for q in part:
				var p:=pos(q.x,q.y,10)
				var near:=INF
				var y:=p.y
				for e in highway_ends:
					var d:=Vector2(e.x,e.z).distance_to(q)
					if d<near:
						near=d
						y=e.y
				raised.append(Vector3(p.x,lerpf(y,p.y,smoothstep(0,HIGHWAY_BLEND,near)),p.z))
			print("FLYOVER kept: ",way.name," ",raised[0].round()," to ",raised[-1].round())
			out.append(raised)
	return out

func stop_furniture(p:Vector3,q:Vector3,t:Vector3,number:String,short:String,street:String):
	p.y=D.road_height(p) # stored stop heights predate the road grading
	q.y=D.road_height(q)
	var side:=Vector3.UP.cross(t)
	var rot:=atan2(t.x,t.z)
	strip(p-t*7,p+t*7,2.8,"d8b768",.035)
	strip(p-t*6.7,p+t*6.7,2.5,"4d6260",.045)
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
		# Wider by UP_TRIM at the sides and past the portal, never past the ramp mouth.
		var mouth:bool=span[0]==float(up.cut[0])
		var wide_l:=PackedVector2Array()
		var wide_r:=PackedVector2Array()
		for s in _up_stations(span[0] if mouth else span[0]-UP_TRIM_PORTAL,span[1]+UP_TRIM_PORTAL if mouth else span[1]):
			wide_l.append(up_at(s,outer+UP_TRIM))
			wide_r.append(up_at(s,-outer-UP_TRIM))
		wide_r.reverse()
		wide_l.append_array(wide_r)
		up_trim.append(wide_l)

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

# Surface height exactly as drape() triangulates the 0.5 m grid (street level over the ramps).
func ground_y(x:float,z:float)->float:
	var fx:=(x-grid_origin.x)/CELL
	var fz:=(z-grid_origin.y)/CELL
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

func _hw_load():
	for file in DirAccess.get_files_at(HIGHWAYS):
		if not file.ends_with(".json"):continue
		var plan:Dictionary=JSON.parse_string(FileAccess.get_file_as_string(HIGHWAYS+"/"+file))
		for cut in plan.get("cuts",[]):
			for kind in ["hole","open"]:
				for ring in cut[kind]:
					var poly:=PackedVector2Array()
					for q in ring:poly.append(Vector2(q[0],q[1]))
					var rect:=Rect2(poly[0],Vector2.ZERO)
					for q in poly:rect=rect.expand(q)
					if kind=="hole":
						hw_hole.append(poly)
						hw_hole_rect.append(rect)
						hw_site.append(file.get_basename())
					else:
						hw_open.append(poly)
						hw_open_rect.append(rect)

# A polygon minus a cutting, as triangles. Where the cutting would leave a hole in it, it is halved first.
func _hw_minus(part:PackedVector2Array,poly:PackedVector2Array)->Array:
	if Geometry2D.intersect_polygons(part,poly).is_empty():return [part]
	var left:=Geometry2D.clip_polygons(part,poly)
	var out:=[]
	if left.any(func(q:PackedVector2Array):return Geometry2D.is_polygon_clockwise(q)) and left.size()>1:
		var rect:=Rect2(part[0],Vector2.ZERO)
		for q in part:rect=rect.expand(q)
		var half:=Rect2(rect.position,Vector2(rect.size.x*.5,rect.size.y) if rect.size.x>rect.size.y else Vector2(rect.size.x,rect.size.y*.5))
		var other:=Rect2(half.position+(Vector2(half.size.x,0) if rect.size.x>rect.size.y else Vector2(0,half.size.y)),half.size)
		for r:Rect2 in [half,other]:
			for piece in Geometry2D.intersect_polygons(part,PackedVector2Array([r.position,Vector2(r.end.x,r.position.y),r.end,Vector2(r.position.x,r.end.y)])):
				out.append_array(_hw_minus(piece,poly))
		return out
	for piece in left:
		var k:=Geometry2D.triangulate_polygon(piece)
		for i in range(0,k.size(),3):out.append(PackedVector2Array([piece[k[i]],piece[k[i+1]],piece[k[i+2]]]))
	return out

func _hw_cut(parts:Array,rect:Rect2)->Array:
	for k in hw_open.size():
		if not hw_open_rect[k].intersects(rect):continue
		var next:=[]
		for part in parts:next.append_array(_hw_minus(part,hw_open[k]))
		parts=next
	return parts

# An upright face beside a cutting: halved along its longest side until each bit is in or out. -> [[corners, normals], ...]
func _hw_upright(v:PackedVector3Array,n:PackedVector3Array,rect:Rect2)->Array:
	var near:=false
	for k in hw_open.size():
		if hw_open_rect[k].intersects(rect.grow(.01)):near=true
	if not near:return [[v,n]]
	var inside:=0
	for p in [v[0],v[1],v[2],(v[0]+v[1]+v[2])/3.0]:
		for poly in hw_open:
			if Geometry2D.is_point_in_polygon(Vector2(p.x,p.z),poly):
				inside+=1
				break
	if inside==4:return []
	var long:=0
	for k in 3:
		if v[k].distance_to(v[(k+1)%3])>v[long].distance_to(v[(long+1)%3]):long=k
	if v[long].distance_to(v[(long+1)%3])<.3:return [[v,n]] if inside==0 else []
	var a:=long
	var b:=(long+1)%3
	var c:=(long+2)%3
	var m:=(v[a]+v[b])*.5
	var mn:=(n[a]+n[b]).normalized()
	var out:=_hw_upright(PackedVector3Array([v[a],m,v[c]]),PackedVector3Array([n[a],mn,n[c]]),rect)
	var other:=_hw_upright(PackedVector3Array([m,v[b],v[c]]),PackedVector3Array([mn,n[b],n[c]]),rect)
	if out.size()==1 and other.size()==1 and is_equal_approx(_hw_size(out[0][0])+_hw_size(other[0][0]),_hw_size(v)):return [[v,n]] # untouched
	return out+other

func _hw_size(v:PackedVector3Array)->float:return (v[1]-v[0]).cross(v[2]-v[0]).length()

# The ground around a cutting and the street over it, for the collider: every grid cell that touches its hole, minus the open cutting.
func _hw_lip(site:String)->PackedVector3Array:
	var faces:=PackedVector3Array()
	for k in hw_hole.size():
		if hw_site[k]!=site:continue
		var r:=hw_hole_rect[k].grow(CELL)
		for i in range(int(floor((r.position.x-grid_origin.x)/CELL)),int(ceil((r.end.x-grid_origin.x)/CELL))):
			for j in range(int(floor((r.position.y-grid_origin.y)/CELL)),int(ceil((r.end.y-grid_origin.y)/CELL))):
				var rect:=Rect2(grid_origin+Vector2(i,j)*CELL,Vector2(CELL,CELL))
				var gone:=false
				for corner in [Vector2(0,0),Vector2(CELL,0),Vector2(0,CELL),Vector2(CELL,CELL)]:
					if Geometry2D.is_point_in_polygon(rect.position+corner,hw_hole[k]):gone=true
				if not gone:continue
				for part in _cell_parts(i,j,rect):
					for n in range(1,part.size()-1):
						for q in [part[0],part[n],part[n+1]]:faces.append(Vector3(q.x,ground_y(q.x,q.y),q.y))
	return faces

func touches_cut(rect:Rect2)->bool:
	for r in up_open_rect+hw_hole_rect:
		if r.intersects(rect):return true
	return false

func in_cut(p:Vector2,margin:=0.0)->bool:
	for k in hw_hole.size():
		if not hw_hole_rect[k].grow(margin).has_point(p):continue
		if Geometry2D.is_point_in_polygon(p,hw_hole[k]):return true
		if margin>0:
			for i in hw_hole[k].size():
				if Geometry2D.get_closest_point_to_segment(p,hw_hole[k][i],hw_hole[k][(i+1)%hw_hole[k].size()]).distance_to(p)<margin:return true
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
	if not touches_cut(rect):return parts
	parts=_hw_cut(parts,rect)
	for k in up_open.size():
		if not up_open_rect[k].intersects(rect):continue
		var next:=[]
		for part in parts:
			next.append_array(Geometry2D.clip_polygons(part,up_open[k]))
		parts=next
	return parts

func _cell_parts(i:int,j:int,rect:Rect2)->Array:
	var a:=grid_origin+Vector2(i,j)*CELL
	var tris:=[PackedVector2Array([a,a+Vector2(CELL,0),a+Vector2(CELL,CELL)]),PackedVector2Array([a,a+Vector2(CELL,CELL),a+Vector2(0,CELL)])]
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
		# Floor (collides exactly; drawn 1 cm up, over the join with the street).
		for c in cols.size()-1:
			var o0:float=cols[c]
			var o1:float=cols[c+1]
			var q:=[up_p(s0,o0,up_floor(s0,o0)),up_p(s1,o0,up_floor(s1,o0)),up_p(s1,o1,up_floor(s1,o1)),up_p(s0,o1,up_floor(s0,o1))]
			up_faces.append_array(PackedVector3Array([q[0],q[1],q[2],q[0],q[2],q[3]]))
			var lift:=Vector3(0,.01,0)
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
				var top0:=ground_y(g0.x,g0.z)+ph0
				var top1:=ground_y(g1.x,g1.z)+ph1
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
			var top0:=ground_y(g0.x,g0.z)+1.1
			var top1:=ground_y(g1.x,g1.z)+1.1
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
	var y:=Vector3(0,.025,0)
	var q:=[up_p(s0,o-w*.5,up_floor(s0,o-w*.5)),up_p(s1,o-w*.5,up_floor(s1,o-w*.5)),up_p(s1,o+w*.5,up_floor(s1,o+w*.5)),up_p(s0,o+w*.5,up_floor(s0,o+w*.5))]
	up_quad(UP_PAINT,q[0]+y,q[1]+y,q[2]+y,q[3]+y,Vector3.UP,false)

# The street around the hole in the ground collider: every grid cell touching an open node, minus the ramps, at
# exactly the grid's own triangles. It is drawn too, out to where ground_cut() trims the tiles.
func _up_lip():
	for k in up_open.size():
		var r:=up_open_rect[k].grow(UP_TRIM_PORTAL+CELL)
		for i in range(int(floor((r.position.x-grid_origin.x)/CELL)),int(ceil((r.end.x-grid_origin.x)/CELL))):
			for j in range(int(floor((r.position.y-grid_origin.y)/CELL)),int(ceil((r.end.y-grid_origin.y)/CELL))):
				var rect:=Rect2(grid_origin+Vector2(i,j)*CELL,Vector2(CELL,CELL))
				var solid_cell:=false
				for corner in [Vector2(0,0),Vector2(CELL,0),Vector2(0,CELL),Vector2(CELL,CELL)]:
					if in_cut(rect.position+corner):solid_cell=true
				for whole in _cell_parts(i,j,rect):
					if solid_cell:
						for n in range(1,whole.size()-1):
							for q in [whole[0],whole[n],whole[n+1]]:up_faces.append(Vector3(q.x,ground_y(q.x,q.y),q.y))
					for part in Geometry2D.intersect_polygons(whole,up_trim[k]):
						for n in range(1,part.size()-1):
							var v:Array[Vector3]=[]
							for q in [part[0],part[n],part[n+1]]:v.append(Vector3(q.x,ground_y(q.x,q.y),q.y))
							up_tri(UP_FLOOR,v[0],v[1],v[2],Vector3.UP,false)

# --- Ground tiles -----------------------------------------------------------
# For every tile of assets/city/ground: a 0.5 m heightfield to drive on, the railings as solid triangles, and,
# where an underpass ramp opens, a copy of the tile with the ramp cut out. ground/index.json lists the result.

func ground():
	DirAccess.make_dir_recursive_absolute(GROUND+"/collision")
	DirAccess.make_dir_recursive_absolute(GROUND+"/ramps")
	for dir in ["collision","ramps"]:
		for file in DirAccess.get_files_at(GROUND+"/"+dir):DirAccess.remove_absolute(GROUND+"/"+dir+"/"+file)
	var paint:Dictionary=JSON.parse_string(FileAccess.get_file_as_string(GROUND+"/paint/index.json")).tiles
	var plan:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://tools/source/city/ground_tiles.json"))
	var index:=[]
	for tile in plan.tiles:
		var file:="%s/%s.glb"%[GROUND,tile.name]
		if not ResourceLoader.exists(file):
			push_error("Ground tile not built or not imported: "+file)
			continue
		var x0:=float(tile.rect[0])
		var z0:=float(tile.rect[1])
		_ground_field(tile.name,x0,z0)
		var row:={"name":tile.name,"origin":[x0,z0],"paint":int(paint.get(tile.name,0))>0}
		var scene:Node=load(file).instantiate()
		var rails:=PackedVector3Array()
		var open:=touches_cut(Rect2(x0,z0,100,100).grow(UP_TRIM_PORTAL))
		var cut_meshes:=0
		for node in scene.find_children("*","MeshInstance3D",true,false):
			var mesh:Mesh=node.mesh
			for s in mesh.get_surface_count():
				var m:=mesh.surface_get_material(s)
				if m and m.resource_name=="rail_galvanised":
					var arrays:=mesh.surface_get_arrays(s)
					for k in arrays[Mesh.ARRAY_INDEX]:rails.append(arrays[Mesh.ARRAY_VERTEX][k])
			if open:
				var trimmed:=_ground_cut(mesh)
				if trimmed:
					ResourceSaver.save(trimmed,"%s/ramps/%s_%s.res"%[GROUND,tile.name,node.name],ResourceSaver.FLAG_COMPRESS)
					cut_meshes+=1
		scene.free()
		if open and cut_meshes>0:row.ramp=true
		if not rails.is_empty():
			var shape:=ConcavePolygonShape3D.new()
			shape.backface_collision=true
			shape.set_faces(rails)
			ResourceSaver.save(shape,"%s/collision/%s_rails.res"%[GROUND,tile.name],ResourceSaver.FLAG_COMPRESS)
			row.rails=true
		index.append(row)
	FileAccess.open(GROUND+"/index.json",FileAccess.WRITE).store_string(JSON.stringify({"tiles":index},"",false)+"\n")
	print("GROUND ",index.size()," tiles")

func _ground_field(tile:String,x0:float,z0:float):
	var n:=int(100/CELL)+1
	var i0:=int(round((x0-grid_origin.x)/CELL))
	var j0:=int(round((z0-grid_origin.y)/CELL))
	var open:=touches_cut(Rect2(x0,z0,100,100))
	var values:=PackedFloat32Array()
	values.resize(n*n)
	for j in n:
		for i in n:
			var gi:=i0+i
			var gj:=j0+j
			var y:=NAN # off the map, or over an open underpass ramp: no floor
			if gi>=0 and gj>=0 and gi<grid_nx and gj<grid_nz and not (open and in_cut(Vector2(x0+i*CELL,z0+j*CELL))):
				# Uniform scale CELL on the node, so the stored height is divided by it. 2 mm steps compress well.
				y=snappedf(heights[gj*grid_nx+gi],.001953125)/CELL
			values[j*n+i]=y
	var field:=HeightMapShape3D.new()
	field.map_width=n
	field.map_depth=n
	field.map_data=values
	ResourceSaver.save(field,"%s/collision/%s.res"%[GROUND,tile],ResourceSaver.FLAG_COMPRESS)

# The mesh without what lies in the ramps (and UP_TRIM beside them, where the survey caught the trench walls).
func _ground_cut(mesh:Mesh)->ArrayMesh:
	var out:=ArrayMesh.new()
	for s in mesh.get_surface_count():
		var arrays:=mesh.surface_get_arrays(s)
		var v:PackedVector3Array=arrays[Mesh.ARRAY_VERTEX]
		var nrm:PackedVector3Array=arrays[Mesh.ARRAY_NORMAL]
		var idx:PackedInt32Array=arrays[Mesh.ARRAY_INDEX]
		var st:=SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		st.set_material(mesh.surface_get_material(s))
		var count:=0
		for t in range(0,idx.size(),3):
			var a:=v[idx[t]]
			var b:=v[idx[t+1]]
			var c:=v[idx[t+2]]
			var tri:=PackedVector2Array([Vector2(a.x,a.z),Vector2(b.x,b.z),Vector2(c.x,c.z)])
			var rect:=Rect2(tri[0],Vector2.ZERO).expand(tri[1]).expand(tri[2])
			var parts:=[tri]
			var area:=(tri[1]-tri[0]).cross(tri[2]-tri[0])
			for k in up_trim.size():
				if not up_open_rect[k].grow(UP_TRIM_PORTAL).intersects(rect):continue
				if absf(area)<1e-4: # kerb faces and walls: in or out as a whole
					if Geometry2D.is_point_in_polygon((tri[0]+tri[1]+tri[2])/3.0,up_trim[k]):parts=[]
					continue
				var next:=[]
				for part in parts:next.append_array(Geometry2D.clip_polygons(part,up_trim[k]))
				parts=next
			if absf(area)>=1e-4:parts=_hw_cut(parts,rect)
			elif not parts.is_empty():
				var bits:=_hw_upright(PackedVector3Array([a,b,c]),PackedVector3Array([nrm[idx[t]],nrm[idx[t+1]],nrm[idx[t+2]]]),rect)
				if bits.size()!=1:
					parts=[]
					for bit in bits:
						for k in 3:
							st.set_normal(bit[1][k])
							st.add_vertex(bit[0][k])
						count+=1
			for part in parts:
				if part==tri:
					for k in 3:
						st.set_normal(nrm[idx[t+k]])
						st.add_vertex(v[idx[t+k]])
					count+=1
					continue
				for k in range(1,part.size()-1):
					var q:=[part[0],part[k],part[k+1]]
					var turn:float=(q[1]-q[0]).cross(q[2]-q[0])
					if absf(turn)<1e-6:continue
					if turn*area<0:q=[part[0],part[k+1],part[k]]
					for p in q:
						var wb:float=(p-tri[0]).cross(tri[2]-tri[0])/area
						var wc:float=(tri[1]-tri[0]).cross(p-tri[0])/area
						st.set_normal((nrm[idx[t]]*(1.0-wb-wc)+nrm[idx[t+1]]*wb+nrm[idx[t+2]]*wc).normalized())
						st.add_vertex(Vector3(p.x,a.y*(1.0-wb-wc)+b.y*wb+c.y*wc,p.y))
					count+=1
		if count>0:
			st.index()
			st.commit(out)
	return out if out.get_surface_count()>0 else null
