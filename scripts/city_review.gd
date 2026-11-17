extends Node
var root: Window
const D=preload("res://scripts/district.gd")
const City=preload("res://scripts/city_district.gd")
const Look=preload("res://scripts/city_look.gd")
func _ready():
	root=get_tree().root
	call_deferred("capture")
func capture():
	if DisplayServer.get_name()=="headless":get_tree().quit(1);return
	var legacy:bool="--city-legacy" in OS.get_cmdline_user_args()
	var world:Node3D=load("res://scenes/district.tscn").instantiate() if legacy else City.instantiate()
	root.add_child(world)
	root.size=Vector2i(1440,900)
	var camera:=Camera3D.new()
	root.add_child(camera)
	camera.current=true
	camera.far=2200
	camera.fov=68
	var blocks:Node3D=Node3D.new() if legacy else world.get_meta("city_blocks")
	var env:WorldEnvironment=world.find_children("*","WorldEnvironment",true,false)[0]
	var sun:DirectionalLight3D=world.find_children("*","DirectionalLight3D",true,false)[0]
	var shots=[
		["bonham",D.STOP_POS[4]+Vector3(-14,4,6),D.STOP_POS[4]+D.STOP_TANGENTS[4]*50+Vector3(0,5,0)],
		["block",Vector3(-250,140,-20),Vector3(-190,40,-95)],
		["bonham_reverse",D.nearest_road(Vector3(-145,0,-70))+Vector3(0,4,0),D.nearest_road(Vector3(-215,0,-70))+Vector3(0,5,0)],
		["western",D.nearest_road(D.SPAWN_POSITION)+Vector3(0,4,0),D.SPAWN_POSITION+D.STOP_TANGENTS[0]*70+Vector3(0,8,0)],
		["seafood",D.STOP_POS[3]+Vector3(-14,4,6),D.STOP_POS[3]+D.STOP_TANGENTS[3]*50+Vector3(0,5,0)],
		["manmo",D.nearest_road(D.STOP_POS[7])+Vector3(0,4,0),Vector3(-109,48,171)],
		["hollywood",Vector3(-280,D.road_height(Vector3(-280,0,30))+4,30),Vector3(-220,40,60)],
		["tram",D.tram_routes()[0][130]+Vector3(0,3.5,0),D.tram_routes()[0][145]+Vector3(0,3,0)],
		["overview",Vector3(200,620,560),Vector3(0,0,-20)]]
	var output:="user://city_v0"
	for argument in OS.get_cmdline_user_args():
		if argument.begins_with("--city-output="):output=argument.trim_prefix("--city-output=")
	DirAccess.make_dir_recursive_absolute(output)
	var report:Array=[]
	for look in ["a","b"]:
		for night in [false,true]:
			if legacy and (look!="a" or night):continue
			if not legacy:Look.apply(blocks,env,sun,look,night)
			if not legacy and look=="a" and OS.has_feature("editor"):ResourceSaver.save(env.environment,"res://assets/city/environments/%s.tres"%("night" if night else "day"))
			for shot in shots:
				if (look=="b" or night) and shot[0] not in ["bonham","block","bonham_reverse"]:continue
				camera.position=shot[1]
				camera.look_at(shot[2])
				for i in 30:await get_tree().process_frame
				var times:Array[float]=[]
				for i in 60:
					var start:=Time.get_ticks_usec()
					await get_tree().process_frame
					times.append((Time.get_ticks_usec()-start)/1000.0)
				times.sort()
				var name:String="%s_%s_%s"%[shot[0],look,"night" if night else "day"]
				RenderingServer.force_draw(false)
				root.get_texture().get_image().save_png(output+"/"+name+".png")
				report.append({"shot":name,"median_frame_ms":times[30],"p95_frame_ms":times[57],"draw_calls":Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),"triangles":Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME),"focused":DisplayServer.window_is_focused()})
	FileAccess.open(output+"/performance.json",FileAccess.WRITE).store_string(JSON.stringify(report,"  "))
	print("CITY_CAPTURE_COMPLETE")
	if legacy:blocks.free()
	get_tree().quit()
