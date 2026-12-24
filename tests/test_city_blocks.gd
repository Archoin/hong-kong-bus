extends SceneTree
const D=preload("res://scripts/district.gd")
# Six buildings with many set-back fronts and columns; small in total, so looked at and accepted (2026-12-23).
# Blocks the owner let in over the budget; the last three on 2026-12-24, 4 to 11 % over.
const OVER_BUDGET:={"block_3_-1":10000,"block_11_6":2166,"block_13_7":6761,"block_9_4":9243}

var checks:=0
var failures:=0
func check(ok:bool,message:String):
	checks+=1
	if not ok:failures+=1;push_error(message)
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
		for mesh in instance.find_children("*","MeshInstance3D",true,false):check(mesh.visibility_range_end==0,"Skyline distance culling")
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
