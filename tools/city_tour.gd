extends SceneTree
# Camera tour of the whole district for video review. Record with Godot's movie writer:
#   Godot --path . --write-movie /abs/tour.avi --fixed-fps 30 --resolution 1280x720 --script tools/city_tour.gd
# User args: --backface (back faces red), --speed=<m/s>, --limit=<seconds>, --start=<metres>.
# The overlay shows camera map position and street so frames can be traced back to geometry.
const D = preload("res://scripts/district.gd")

var camera: Camera3D
var label: Label
var points: Array[Vector3] = []
var stations: Array[float] = []
var s := 0.0
var t := 0.0
var speed := 20.0
var limit := INF
var look := Vector3.ZERO
var aerial_time := 26.0
var start_s := 0.0

func _initialize():
	for argument in OS.get_cmdline_user_args():
		if argument.begins_with("--speed="): speed=float(argument.trim_prefix("--speed="))
		if argument.begins_with("--limit="): limit=float(argument.trim_prefix("--limit="))
		if argument.begins_with("--start="): s=float(argument.trim_prefix("--start="))
	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)
	root.add_child(world)
	if "--backface" in OS.get_cmdline_user_args():
		var shader := Shader.new()
		shader.code = "shader_type spatial; render_mode cull_disabled; void fragment(){ ALBEDO = FRONT_FACING ? vec3(0.72) * COLOR.rgb : vec3(1.0,0.05,0.05); }"
		var material := ShaderMaterial.new()
		material.shader = shader
		for mesh in blocks.find_children("*","MeshInstance3D",true,false): mesh.material_override = material
	camera = Camera3D.new()
	camera.fov = 70
	camera.far = 2200
	root.add_child(camera)
	camera.current = true
	var layer := CanvasLayer.new()
	root.add_child(layer)
	label = Label.new()
	label.position = Vector2(14,10)
	label.add_theme_font_size_override("font_size",20)
	label.add_theme_color_override("font_color",Color("fff0bd"))
	label.add_theme_color_override("font_outline_color",Color("142d3c"))
	label.add_theme_constant_override("outline_size",6)
	layer.add_child(label)
	build_path()
	start_s = s
	look = at(s+18)

func street_point(street: String, near: Vector2) -> Vector3:
	var best := Vector3.ZERO
	var distance := INF
	for edge in D.road_segments():
		if edge.name != street: continue
		var a: Vector3 = edge.a
		var b: Vector3 = edge.b
		var mid := a.lerp(b,.5)
		var d := Vector2(mid.x,mid.z).distance_to(near)
		if d < distance:
			distance = d
			best = mid
	assert(distance < INF, "street not found: "+street)
	return best

func build_path():
	var S: Array = D.STOP_POS
	var waypoints: Array[Vector3] = [S[2],S[3],S[0],S[1],S[11],
		street_point("Pier Road",Vector2(383,-113)),S[9],
		street_point("Pedder Street",Vector2(663,380)),S[10],S[8],
		street_point("Caine Road",Vector2(-59,385)),street_point("Robinson Road",Vector2(-492,368)),
		street_point("Bonham Road",Vector2(-583,108)),S[5],S[6],S[7],S[4]]
	for i in waypoints.size()-1:
		for p in D.lane_route(waypoints[i],waypoints[i+1]):
			if points.is_empty() or points[-1].distance_to(p) > .5: points.append(p)
	stations.append(0.0)
	for i in range(1,points.size()): stations.append(stations[-1]+points[i-1].distance_to(points[i]))
	print("TOUR_LENGTH_M ",stations[-1]," SECONDS ",stations[-1]/speed+aerial_time)

func at(distance: float) -> Vector3:
	distance = clampf(distance,0,stations[-1])
	var lo := 0
	var hi := stations.size()-1
	while hi-lo > 1:
		var mid := (lo+hi)/2
		if stations[mid] <= distance: lo = mid
		else: hi = mid
	var span := maxf(stations[hi]-stations[lo],.001)
	var p := points[lo].lerp(points[hi],(distance-stations[lo])/span)
	p.y = D.road_height(p)
	return p

func _process(delta: float) -> bool:
	t += delta
	if t > limit: return true
	if s < stations[-1]:
		s += speed*delta
		var ground := at(s)
		var target := at(s+22)+Vector3(0,2.2,0)
		look = look.lerp(target,minf(1,delta*3))
		camera.position = ground+Vector3(0,4.5,0)
		if camera.position.distance_to(look) > .5: camera.look_at(look)
		label.text = "STREET  x=%d z=%d  %s  %.0f / %.0f m" % [ground.x,ground.z,D.road_name_at(ground),s,stations[-1]]
		return false
	# Aerial orbit of the full map to finish.
	var a := (t-(stations[-1]-start_s)/speed)/aerial_time
	if a > 1: return true
	var angle := -PI*.5+a*TAU*.75
	camera.position = Vector3(cos(angle)*820,420,sin(angle)*560)
	camera.look_at(Vector3(0,30,0))
	label.text = "AERIAL  x=%d z=%d" % [camera.position.x,camera.position.z]
	return false
