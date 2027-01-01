extends SceneTree
const D=preload("res://scripts/district.gd")
# Six buildings with many set-back fronts and columns; small in total, so looked at and accepted (2026-12-23).
# Blocks the owner let in over the budget; the last three on 2026-12-24, 4 to 11 % over.
const OVER_BUDGET:={"block_3_-1":10000,"block_11_6":2166,"block_13_7":6761,"block_9_4":9243}

# Triangles of the detailed levels of a block (tools/city/build_near.py, BUDGET). The survey-based limit below is for the far level only.
const LEVEL_BUDGET:={"Near":250000,"Mid":90000}

var checks:=0
var failures:=0
func check(ok:bool,message:String):
	checks+=1
	if not ok:failures+=1;push_error(message)
# A block with shops has the pictures of every room, and a block without them has no empty name boards.
func check_shops(block:String,levels:Dictionary):
	var signs:=0
	for part in ["Near","Mid"]:
		for i in levels[part].mesh.get_surface_count(): signs+=int(levels[part].mesh.surface_get_material(i).resource_name=="RoomSign")
	check(signs==(2 if ShopRooms.exists(block) else 0),"Name boards and shop file do not belong together: "+block)
	if not ShopRooms.exists(block): return
	for part in ["signs","small"]: check(ResourceLoader.exists(ShopRooms.ART+"%s_%s.png"%[block,part]),"Sheet of shop signs missing: "+block)
	var over:=0
	for part in ["Near","Mid","Far"]:
		for i in levels[part].mesh.get_surface_count(): over+=int(levels[part].mesh.surface_get_material(i).resource_name=="HangSign")
	var hang:=ResourceLoader.exists(ShopRooms.ART+block+"_hang.png")
	check(over==(3 if hang else 0),"Signs over the street and their sheet do not belong together: "+block)
	if hang:
		for part in ["_hang_glow","_hang_small","_hang_glow_small"]: check(ResourceLoader.exists(ShopRooms.ART+block+part+".png"),"Sheet of hanging signs missing: "+block+part)
	var doors:=0
	for part in ["Near","Mid","Far"]:
		for i in levels[part].mesh.get_surface_count(): doors+=int(levels[part].mesh.surface_get_material(i).resource_name=="StreetDoor")
	var door:=ResourceLoader.exists(ShopRooms.ART+block+"_door.png")
	check(doors==(2 if door else 0),"Doors and their sheet do not belong together: "+block)
	if door:
		for part in ["_door_relief","_door_small","_door_relief_small"]: check(ResourceLoader.exists(ShopRooms.ART+block+part+".png"),"Sheet of doors missing: "+block+part)
	var rooms:Array=JSON.parse_string(FileAccess.get_file_as_string(ShopRooms.ART+block+".json")).rooms
	check(not rooms.is_empty(),"No shops: "+block)
	for room in rooms:
		for l in ShopRooms.LAYERS: check(ResourceLoader.exists(ShopRooms.ART+room.pic+"_"+l+".png"),"Shop picture missing: "+room.pic)
		check(not room.panes.is_empty() and room.dim>0.0,"Shop room without an opening: "+room.pic)
func _initialize():call_deferred("run")
func run():
	var index:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/city_index.json"))
	var city:Node3D=load("res://scenes/city/district_blocks.tscn").instantiate()
	root.add_child(city)
	var ids:Dictionary={}
	for block in index.blocks:
		check(ResourceLoader.exists(block.path),"Missing GLB")
		var instance:Node3D=city.get_node(block.name)
		check(instance.position.distance_to(D.vector(block.center))<.05,"Block origin differs")
		check(block.bytes==FileAccess.get_file_as_bytes(block.path).size(),"Stale GLB size metadata")
		var levels:={}
		for mesh in instance.find_children("*","MeshInstance3D",true,false):
			if mesh.get_parent() is ShopRooms: continue      # deep shop windows near the camera (scripts/shop_rooms.gd)
			if mesh.name in ["Near","Mid","Far"]: levels[String(mesh.name)]=mesh
			elif mesh.name!="Shade": check(mesh.visibility_range_end==0,"Skyline distance culling")
		check(levels.size()==(3 if ResourceLoader.exists("res://assets/city/near/%s.glb"%block.name) else 0),"Levels of detail missing: "+block.name)
		if levels.size()==3:
			for part in LEVEL_BUDGET:
				var count:=0
				for i in levels[part].mesh.get_surface_count(): count+=levels[part].mesh.surface_get_array_index_len(i)/3
				check(count>0 and count<=LEVEL_BUDGET[part],"Triangle budget exceeded: %s %s %d"%[block.name,part,count])
				check(levels[part].mesh.get_surface_count()<=12,"Too many draw calls: %s %s"%[block.name,part])
			# One level at any distance: no gap, no overlap, no end to the skyline, and the same middle to measure from.
			check(levels.Near.visibility_range_begin==0 and levels.Near.visibility_range_end>0,"Near level does not start at the player")
			check(levels.Mid.visibility_range_begin==levels.Near.visibility_range_end and levels.Far.visibility_range_begin==levels.Mid.visibility_range_end,"Gap between levels of detail: "+block.name)
			check(levels.Far.visibility_range_end==0,"Skyline distance culling")
			check(levels.Near.custom_aabb==levels.Mid.custom_aabb and levels.Mid.custom_aabb==levels.Far.custom_aabb,"Levels measured from different places")
			check(not instance.get_node("Shells").visible,"Plain shell drawn over the levels of detail")
			check_shops(block.name,levels)
		var shells:Dictionary=JSON.parse_string(FileAccess.get_file_as_string(block.manifest))
		var pieces:Dictionary=JSON.parse_string(FileAccess.get_file_as_string(block.collision))
		check(int(block.buildings)==shells.buildings.size(),"Index building count differs from the shells file")
		var survey_tris:=0
		for b in shells.buildings:survey_tris+=int(b.get("survey_tris",0))
		var cap:float=1.3*survey_tris+150*shells.buildings.size() # the same budget tools/city/check_shells.py applies
		cap=maxf(cap,float(OVER_BUDGET.get(block.name,0)))
		check(float(block.triangles)<=cap,"Triangle budget exceeded: "+block.name)
		check(float(block.bytes)<=170.0*cap,"Byte budget exceeded")
		check(FileAccess.file_exists(block.sockets),"Missing frontage sockets")
		# One surface per material: wall, ground, roof and one per window style (7) for the shells; fronts, fittings, goods and signs for the shops.
		var surfaces:={"shell":0,"shop":0,"site":0}
		for mesh in instance.find_children("*","MeshInstance3D",true,false):
			if mesh.name in ["Near","Mid","Far","Shade"] or mesh.get_parent() is ShopRooms: continue      # counted above
			var mat_name:=String(mesh.mesh.surface_get_material(0).resource_name)
			surfaces["shop" if mat_name.begins_with("Shop") else "site" if mat_name.begins_with("Site") else "shell"]+=mesh.mesh.get_surface_count()
		var extra:=0      # building sites (build_sites.py) and stone street walls (build_street_walls.py) share one material
		for part in ["sites","walls"]: extra+=int(FileAccess.file_exists("res://assets/city/%s/%s.glb"%[part,block.name]))
		check(surfaces.site==extra,"Building site or street wall not in the scene")
		check(surfaces.shell<=10 and surfaces.shop<=5 and surfaces.site<=2,"Too many draw calls: %s"%surfaces)
		for b in shells.buildings:
			check(not ids.has(b.id),"Duplicate building: "+b.id)
			ids[b.id]=true
			check(float(b.top)>float(b.base)+0.3,"Building without height: "+b.id)   # against the surveyed height: tests/test_street_fit.py
			check(b.storeys>=1 and (b.storey_h>=2.6 or b.storeys==1) and b.storey_h<=5.5,"Storey height outside 2.6-5.5 m: "+b.id)
			check(b.survey_tris>0,"No survey triangles: "+b.id)
		var owners:Dictionary={}
		for piece in pieces.pieces:
			check(piece.ring.size()>=3 and piece.y1>piece.y0,"Invalid convex collision piece")
			owners[piece.building]=true
		check(owners.size()==shells.buildings.size(),"A building has no collision")
	# Physical footprint decomposition is authored in the scene, not convex hulls.
	var collision_count:=city.find_children("*","CollisionShape3D",true,false).size()
	if index.blocks.is_empty():
		# The old models were removed on 2026-12-21 (tag city-before-building-purge). Until stage 2 adds
		# new ones, nothing may be left behind. Stage 2 must restore a minimum building count here.
		check(city.get_child_count()==0,"Building left in the scene but not in the index")
		check(collision_count==0,"Invisible walls left from removed buildings")
		check(not DirAccess.dir_exists_absolute("res://assets/city/blocks"),"Building files left but not in the index")
	else:
		check(ids.size()>=20,"Fewer than 20 buildings in the city: %d"%ids.size())
		check(collision_count>ids.size(),"Missing authored footprint collision")
	print("CITY_BLOCK_TESTS: %d checks, %d failures; %d buildings; %d collision pieces"%[checks,failures,ids.size(),collision_count])
	city.queue_free()
	quit(1 if failures else 0)
