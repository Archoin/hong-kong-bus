extends Node
var root: Window
const D=preload("res://scripts/district.gd")
const Look=preload("res://scripts/city_look.gd")
func _ready():
	root=get_tree().root
	call_deferred("capture")
func capture():
	if DisplayServer.get_name()=="headless":get_tree().quit(1);return
	var overlaps_only:bool="--city-overlaps" in OS.get_cmdline_user_args()
	var flags_only:bool=overlaps_only or "--city-flags" in OS.get_cmdline_user_args()
	var legacy:bool="--city-legacy" in OS.get_cmdline_user_args()
	var world:Node3D=load("res://scenes/district.tscn").instantiate()
	var backface:bool="--city-backface" in OS.get_cmdline_user_args()
	var clay:bool=backface or "--city-clay" in OS.get_cmdline_user_args()
	var blocks:Node3D=Node3D.new() if legacy else load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)
	root.add_child(world)
	root.size=Vector2i(1440,900)
	var camera:=Camera3D.new()
	root.add_child(camera)
	camera.current=true
	camera.far=2200
	camera.fov=68
	var env:WorldEnvironment=world.find_children("*","WorldEnvironment",true,false)[0]
	var sun:DirectionalLight3D=world.find_children("*","DirectionalLight3D",true,false)[0]
	var shots=[
		["bonham",D.STOP_POS[4]+Vector3(-14,4,6),D.STOP_POS[4]+D.STOP_TANGENTS[4]*50+Vector3(0,5,0)],
		["block",Vector3(-250,140,-20),Vector3(-190,40,-95)],
		["bonham_reverse",D.nearest_road(Vector3(-145,0,-70))+Vector3(0,4,0),D.nearest_road(Vector3(-215,0,-70))+Vector3(0,5,0)],
		["western",D.nearest_road(D.SPAWN_POSITION)+Vector3(0,4,0),D.SPAWN_POSITION+D.STOP_TANGENTS[0]*70+Vector3(0,8,0)],
		["seafood",D.STOP_POS[3]+Vector3(-14,4,6),D.STOP_POS[3]+D.STOP_TANGENTS[3]*50+Vector3(0,5,0)],
		["manmo",D.nearest_road(D.STOP_POS[7])+Vector3(0,4,0),Vector3(-109,48,171)],
		["hollywood",D.nearest_road(Vector3(-280,0,30))+Vector3(0,4,0),D.nearest_road(Vector3(-220,0,60))+Vector3(0,5,0)],
		["tram",D.tram_routes()[0][130]+Vector3(0,3.5,0),D.tram_routes()[0][145]+Vector3(0,3,0)],
		["overview",Vector3(200,620,560),Vector3(0,0,-20)]]
	if clay:
		var neutral:=Environment.new()
		neutral.background_mode=Environment.BG_COLOR
		neutral.background_color=Color(.35,.38,.42)
		neutral.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
		neutral.ambient_light_color=Color.WHITE
		neutral.ambient_light_energy=.65
		env.environment=neutral
		sun.light_color=Color.WHITE
		sun.light_energy=1.0
		var material:=StandardMaterial3D.new()
		material.albedo_color=Color(.72,.72,.72)
		material.vertex_color_use_as_albedo=true
		material.roughness=1.0
		material.cull_mode=BaseMaterial3D.CULL_BACK
		var review_material:Material=material
		if backface:
			var debug_shader:=Shader.new()
			debug_shader.code="shader_type spatial; render_mode cull_disabled, unshaded; void fragment(){ ALBEDO = FRONT_FACING ? vec3(0.72) * COLOR.rgb : vec3(1.0,0.05,0.05); }"
			var debug_material:=ShaderMaterial.new()
			debug_material.shader=debug_shader
			review_material=debug_material
		shots.append(["aerial_hollywood",Vector3(-330,120,110),Vector3(-250,30,40)])
		shots.append(["aerial_central",Vector3(300,160,60),Vector3(220,30,-20)])
		for mesh in blocks.find_children("*","MeshInstance3D",true,false):mesh.material_override=review_material
		shots.append(["harbour",Vector3(0,260,-650),Vector3(0,35,0)])
		shots.append(["hill",Vector3(0,330,620),Vector3(0,40,0)])
		for i in D.STOP_POS.size():shots.append(["stop_%02d"%i,D.STOP_POS[i]+Vector3(0,3.5,0),D.STOP_POS[i]+D.STOP_TANGENTS[i]*45+Vector3(0,5,0)])
		var index:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/city_index.json"))
		var closeups:=0
		for block in index.blocks:
			var manifest:Dictionary=JSON.parse_string(FileAccess.get_file_as_string(block.manifest))
			for building in manifest.buildings:
				if closeups>=6 or not building.in_bounds or absf(building.built_height-building.surveyed_height)<=1.5:continue
				var p:Array=building.collision_pieces[0][0]
				var target:=Vector3(p[0],building.ground+building.built_height*.5,p[1])
				shots.append(["flag_"+building.id,target+Vector3(35,25,35),target])
				closeups+=1
		for sheet in [["7B",-560,-142],["7D",-560,340],["8A",-222,-142],["8B",377,-142],["8C",-222,340],["8D",377,340]]:
			shots.append(["sheet_"+sheet[0],Vector3(sheet[1],900,sheet[2]),Vector3(sheet[1],0,sheet[2]+.01)])
	if flags_only:
		shots=[]
		var flags:Array=[]
		if overlaps_only:
			var overlap_report:Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://docs/city_road_overlaps.json"))
			for entry in overlap_report.top_30:
				var target:Array=entry.target.duplicate()
				var ground:=D.road_height(D.vector(target))
				var height:float=maxf(30,(float(target[1])-ground)*2)
				target[1]=ground+2
				flags.append({"id":entry.id,"target":target,"height":height})
		else:flags=JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/review_flags.json"))
		for flag in flags:
			var target:Vector3=D.vector(flag.target)
			shots.append(["flag_"+flag.id,target+Vector3(35,flag.height+60 if overlaps_only else maxf(25,flag.height*.6),35),target])
	var output:="user://city_v0"
	for argument in OS.get_cmdline_user_args():
		if argument.begins_with("--city-output="):output=argument.trim_prefix("--city-output=")
	DirAccess.make_dir_recursive_absolute(output)
	var report:Array=[]
	for look in (["backface" if backface else "clay"] if clay else ["a","b"]):
		for night in ([false] if clay else [false,true]):
			if legacy and (look!="a" or night):continue
			if not legacy and not clay:Look.apply(blocks,env,sun,look,night)
			if not legacy and not clay and look=="a" and OS.has_feature("editor"):ResourceSaver.save(env.environment,"res://assets/city/environments/%s.tres"%("night" if night else "day"))
			for shot in shots:
				if (look=="b" or night) and shot[0] not in ["bonham","block","bonham_reverse"]:continue
				camera.projection=Camera3D.PROJECTION_ORTHOGONAL if str(shot[0]).begins_with("sheet_") else Camera3D.PROJECTION_PERSPECTIVE
				camera.size=680
				camera.position=shot[1]
				camera.look_at(shot[2])
				for i in 30:await get_tree().process_frame
				var times:Array[float]=[]
				for i in (1 if flags_only else 60):
					var start:=Time.get_ticks_usec()
					await get_tree().process_frame
					times.append((Time.get_ticks_usec()-start)/1000.0)
				times.sort()
				var name:String="%s_%s_%s"%[shot[0],look,"night" if night else "day"]
				RenderingServer.force_draw(false)
				var captured:=root.get_texture().get_image()
				captured.save_png(output+"/"+name+".png")
				var backface_share:float=-1
				if backface:
					captured.convert(Image.FORMAT_RGBA8)
					var pixels:=captured.get_data()
					var red_pixels:=0
					for pixel in range(0,pixels.size(),4):
						if pixels[pixel]>240 and pixels[pixel+1]<80 and pixels[pixel+2]<80:red_pixels+=1
					backface_share=100.0*red_pixels/(captured.get_width()*captured.get_height())
				report.append({"shot":name,"backface_share_percent":backface_share,"median_frame_ms":times[times.size()/2],"p95_frame_ms":times[maxi(0,int(times.size()*.95)-1)],"draw_calls":Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),"triangles":Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME),"focused":DisplayServer.window_is_focused()})
	FileAccess.open(output+"/performance.json",FileAccess.WRITE).store_string(JSON.stringify(report,"  "))
	print("CITY_CAPTURE_COMPLETE")
	if legacy:blocks.free()
	get_tree().quit()
