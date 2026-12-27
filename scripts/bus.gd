class_name Minibus
extends CharacterBody3D

signal bumped(impact: float)
var speed := 0.0
var max_speed := 23.0
var acceleration := 11.0
var enabled := false
var steering := 0.0
var distance_driven := 0.0
var visual: Node3D
var bump_cooldown := 0.0
var engine: AudioStreamPlayer
var body_color := DESIGN_RED
var wheels: Array[Node3D] = []
var controlled := true
var door_open := false
var door_slide := 0.0
var sliding_door: Node3D
var doorway: Node3D
var brake_material: StandardMaterial3D
var headlight_material: StandardMaterial3D
var headlight_spot: SpotLight3D
var sign_mat: StandardMaterial3D
var route_panel: Node3D
var hull: CollisionShape3D
var route_display: Label3D
var front_wheel_pivots: Array[Node3D] = []
var steering_angle := 0.0
var lateral_accel := 0.0
var last_stop_approach_speed := 0.0
var last_brake_peak := 0.0
var seconds_since_impact := 999.0
var ground_pitch := 0.0
var ground_roll := 0.0
var _drive_velocity := Vector3.ZERO
var _ground_normal := Vector3.UP
var _approach_peak := 0.0
var _brake_peak := 0.0
var _was_moving := false
var _last_braking := false

const WHEELBASE := 3.8
# M1 classic red-roof minibus (docs/VEHICLE_DESIGN_REVIEW.html), tools/vehicles/export_game_bus.py
const MODEL := preload("res://assets/models/minibus_m1.glb")
const DESIGN_RED := Color("bd1c24")
const DESIGN_ROUTE := "中環 · 西營盤" # also painted on the model's destination sign
const WHEEL_RADIUS := 0.365
const SERVICE_BRAKE := 24.0
const REVERSE_LIMIT := 8.0

func _ready():
	collision_layer = 2
	collision_mask = 1 | 4
	floor_snap_length = 1.1
	floor_constant_speed = true
	floor_stop_on_slope = true
	floor_max_angle = deg_to_rad(42.0)
	max_slides = 6
	var col := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(2.2,2.6,6.9)
	col.shape = shape
	col.position.y = 1.32
	add_child(col)
	hull = col
	visual = MODEL.instantiate()
	add_child(visual)
	_style(visual)
	build_wheel_rig()
	build_door_and_lights()
	if controlled and DisplayServer.get_name() != "headless":
		engine = AudioStreamPlayer.new()
		engine.stream = load("res://assets/audio/engine.wav")
		engine.volume_db = -26
		add_child(engine)
		engine.play()

func _style(n: Node):
	if n is MeshInstance3D:
		var mesh_node := n as MeshInstance3D
		for i in mesh_node.mesh.get_surface_count():
			var source := mesh_node.get_active_material(i)
			# Printed surfaces (signs, plates, lettering) keep their imported texture.
			if source is StandardMaterial3D and source.albedo_texture == null:
				var m := ShaderMaterial.new()
				m.shader = preload("res://assets/shaders/toon.gdshader")
				var color: Color = source.albedo_color
				if "M1_Red" in source.resource_name: color = body_color
				m.set_shader_parameter("paint",color)
				mesh_node.set_surface_override_material(i,m)
	for child in n.get_children(): _style(child)

func _physics_process(delta: float):
	door_slide = move_toward(door_slide,1.0 if door_open and absf(speed)<1.2 else 0.0,delta*3)
	pose_door()
	pose_brake_lamps(_last_braking or absf(speed)<.4)
	if not controlled: return
	bump_cooldown = maxf(0,bump_cooldown-delta)
	seconds_since_impact += delta
	var throttle := Input.get_action_strength("accelerate") if enabled else 0.0
	var reverse := Input.get_action_strength("reverse") if enabled else 0.0
	var braking := Input.is_action_pressed("brake") or not enabled
	var turn := Input.get_action_strength("left") - Input.get_action_strength("right") if enabled else 0.0
	var previous_speed := speed
	var previous_position := global_position
	# The input rack responds quickly, but returns faster so keyboard taps remain precise.
	var rack_rate := 7.5 if absf(turn)<.01 else 5.8
	steering = move_toward(steering,turn,delta*rack_rate)
	if braking:
		speed = move_toward(speed,0,delta*SERVICE_BRAKE)
		if absf(speed)<.25: speed=0
	elif throttle > 0:
		var engine_pull := acceleration * throttle
		if speed < -.1: engine_pull = 20.0
		speed = move_toward(speed,max_speed*throttle,delta*engine_pull)
	elif reverse > 0:
		speed = move_toward(speed,-REVERSE_LIMIT*reverse,delta*(20.0 if speed>0 else 8.0))
	else:
		speed = move_toward(speed,0,delta*(1.0+absf(speed)*.065))
	# Bicycle-like steering: tight low-speed manoeuvres and a wider, stable fast arc.
	var speed_blend := smoothstep(5.0,26.0,absf(speed))
	var rack_limit := lerpf(.64,.25,speed_blend)
	steering_angle = steering*rack_limit
	var yaw_rate := clampf(speed/WHEELBASE*tan(steering_angle),-1.65,1.65)
	rotation.y += yaw_rate*delta
	lateral_accel = absf(speed*yaw_rate)
	var forward := -global_transform.basis.z
	var target_velocity := forward*speed
	var grip := 16.0 if braking else lerpf(13.0,8.0,speed_blend)
	_drive_velocity = _drive_velocity.lerp(target_velocity,1.0-exp(-grip*delta))
	# At parking speed there is no invisible sideways glide after a precise stop.
	if absf(speed)<.2 and braking: _drive_velocity=Vector3.ZERO
	velocity.x = _drive_velocity.x
	velocity.z = _drive_velocity.z
	velocity.y = -2.0 if is_on_floor() else velocity.y-26.0*delta
	move_and_slide()
	var max_impact := 0.0
	for i in get_slide_collision_count():
		var hit := get_slide_collision(i)
		if absf(hit.get_normal().y) < .4:
			var wall_normal := hit.get_normal()
			wall_normal.y=0
			wall_normal=wall_normal.normalized()
			var impact := maxf(0.0,-target_velocity.dot(wall_normal))
			max_impact=maxf(max_impact,impact)
			var facing_wall := maxf(0.0,-(forward*signf(speed)).dot(wall_normal))
			if facing_wall>.72:
				speed *= maxf(0.0,1.0-facing_wall)
			else:
				# Scrapes remove the into-wall component, not most of the forward speed.
				speed=move_toward(speed,0,delta*(1.5+impact*.12))
			_drive_velocity=Vector3(velocity.x,0,velocity.z)
	if max_impact>3.2 and bump_cooldown<=0:
		bumped.emit(max_impact)
		seconds_since_impact=0
		bump_cooldown=.85
	if is_on_floor():
		_ground_normal=_ground_normal.lerp(get_floor_normal(),1.0-exp(-delta*10.0)).normalized()
		velocity.y=0
	else:
		_ground_normal=_ground_normal.lerp(Vector3.UP,1.0-exp(-delta*3.0)).normalized()
	_update_ground_pose(delta)
	var travelled := Vector2(global_position.x-previous_position.x,global_position.z-previous_position.z).length()
	distance_driven += travelled
	roll_wheels(travelled*signf(speed))
	for pivot in front_wheel_pivots: pivot.rotation.y=steering_angle
	var longitudinal_accel := (speed-previous_speed)/maxf(delta,.001)
	_brake_peak=maxf(_brake_peak,-longitudinal_accel)
	_approach_peak=maxf(_approach_peak,absf(speed))
	if absf(speed)<.3 and _was_moving:
		last_stop_approach_speed=_approach_peak
		last_brake_peak=_brake_peak
		_approach_peak=0
		_brake_peak=0
	_was_moving=absf(speed)>=.3
	_last_braking=braking or (reverse>0 and previous_speed>0)
	if visual:
		var body_roll := clampf(-yaw_rate*speed*.0045,-.10,.10)
		var body_pitch := clampf(-longitudinal_accel*.0025,-.045,.065)
		visual.rotation.z=lerpf(visual.rotation.z,ground_roll+body_roll,1.0-exp(-delta*7.0))
		visual.rotation.x=lerpf(visual.rotation.x,ground_pitch+body_pitch,1.0-exp(-delta*7.0))
		visual.position.y=sin(distance_driven*1.5)*.012*clampf(absf(speed)/10,0,1)
	if engine:
		# Small pitch rises during acceleration and falls under service braking.
		var desired_pitch := .7+absf(speed)/max_speed*1.0+throttle*.12
		engine.pitch_scale=lerpf(engine.pitch_scale,desired_pitch,1.0-exp(-delta*5.0))
		engine.volume_db=-28 if not enabled else -23

func _update_ground_pose(delta: float):
	var local_up := global_transform.basis.inverse()*_ground_normal
	ground_pitch=clampf(atan2(local_up.z,local_up.y),-.55,.55)
	ground_roll=clampf(-atan2(local_up.x,local_up.y),-.35,.35)
	# Keep the physical hull parallel to a hill without tilting the yaw/camera root.
	var slope_basis := Basis.from_euler(Vector3(ground_pitch,0,ground_roll))
	hull.basis=hull.basis.slerp(slope_basis,1.0-exp(-delta*9.0)).orthonormalized()
	hull.position=hull.basis*Vector3(0,1.32,0)

func telemetry() -> Dictionary:
	return {"speed":absf(speed), "lateral_accel":lateral_accel,
		"last_stop_approach_speed":last_stop_approach_speed,
		"last_brake_peak":last_brake_peak, "seconds_since_impact":seconds_since_impact,
		"steering":steering, "ground_pitch":ground_pitch, "ground_roll":ground_roll}

func reset_at(p: Vector3, heading := 0.0):
	global_position = p + Vector3(0,.05,0)
	rotation = Vector3(0,heading,0)
	speed = 0
	velocity = Vector3.ZERO
	_drive_velocity=Vector3.ZERO
	steering=0
	steering_angle=0
	lateral_accel=0
	_ground_normal=Vector3.UP
	ground_pitch=0
	ground_roll=0
	_approach_peak=0
	_brake_peak=0
	_was_moving=false
	_last_braking=false
	last_stop_approach_speed=0
	last_brake_peak=0
	seconds_since_impact=999
	bump_cooldown=0
	if hull:
		hull.rotation=Vector3.ZERO
		hull.position=Vector3(0,1.32,0)
	if visual: visual.rotation=Vector3.ZERO
	reset_physics_interpolation() # a teleport is not a glide

func apply_livery(color: Color):
	body_color = color
	_recolor(visual)

func _recolor(n: Node):
	if n is MeshInstance3D:
		for i in n.mesh.get_surface_count():
			var original: Material = n.mesh.surface_get_material(i)
			if original and "M1_Red" in original.resource_name:
				var current: Material = n.get_surface_override_material(i)
				if current is ShaderMaterial: current.set_shader_parameter("paint",body_color)
				elif current is BaseMaterial3D: current.albedo_color = body_color
	for child in n.get_children(): _recolor(child)

func _surfaces_named(part: String) -> Array:
	var found := []
	for mesh_node: MeshInstance3D in visual.find_children("*","MeshInstance3D",true,false):
		for i in mesh_node.mesh.get_surface_count():
			var material: Material = mesh_node.mesh.surface_get_material(i)
			if material and material.resource_name == part: found.append([mesh_node,i])
	return found

func _lamp(part: String, color: Color, glow: Color) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.emission_enabled = true
	material.emission = glow
	material.emission_energy_multiplier = 0.0
	for surface in _surfaces_named(part): surface[0].set_surface_override_material(surface[1],material)
	return material

func build_door_and_lights():
	sliding_door = visual.find_child("Door",true,false)
	doorway = visual.find_child("Doorway",true,false)
	doorway.visible = false
	brake_material = _lamp("Taillamp",Color("8f2828"),Color("ff2818"))
	headlight_material = _lamp("Headlamp",Color("fff4d6"),Color("ffe6ad"))
	for surface in _surfaces_named("M1_Dest"):
		sign_mat = surface[0].mesh.surface_get_material(surface[1]).duplicate()
		surface[0].set_surface_override_material(surface[1],sign_mat)
	# Other destinations cover the painted sign with their own panel.
	route_panel = Node3D.new()
	route_panel.visible = false
	visual.add_child(route_panel)
	route_panel.position = Vector3(0,2.77,-3.29)
	var backing := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(1.2,.25,.008)
	var paint := StandardMaterial3D.new()
	paint.albedo_color = Color("122825")
	box.material = paint
	backing.mesh = box
	route_panel.add_child(backing)
	route_display = Label3D.new()
	route_display.text = DESIGN_ROUTE
	route_display.font_size = 26
	route_display.pixel_size = .0065
	route_display.modulate = Color("fff0ba")
	route_display.outline_size = 0
	route_display.shaded = false
	route_display.position.z = -.012
	route_display.rotation.y = PI
	route_panel.add_child(route_display)
	headlight_spot = SpotLight3D.new()
	headlight_spot.position = Vector3(0,.88,-3.56)
	headlight_spot.light_color = Color("ffe8b8")
	headlight_spot.light_energy = 0.0
	headlight_spot.spot_range = 36.0
	headlight_spot.spot_angle = 38.0
	headlight_spot.spot_attenuation = 1.2
	headlight_spot.shadow_enabled = false
	headlight_spot.visible = false
	visual.add_child(headlight_spot)

func pose_door():
	if not sliding_door: return
	# Out first, then back along the body.
	sliding_door.position = Vector3(-.05*minf(1.0,door_slide*4.0),0,door_slide*.98)
	doorway.visible = door_slide > .01

func pose_brake_lamps(lit: bool):
	if not brake_material: return
	brake_material.albedo_color = Color("ff674b") if lit else Color("8f2828")

func roll_wheels(distance: float):
	for wheel in wheels: wheel.rotate_object_local(Vector3.UP,-distance/WHEEL_RADIUS)

func set_night_factor(night: float):
	var n := clampf(night, 0.0, 1.0)
	if headlight_material:
		headlight_material.emission_energy_multiplier = n * 5.5
	if sign_mat:
		sign_mat.emission_energy_multiplier = 0.6 + n * 2.2
	if route_display:
		route_display.modulate = Color("fff0ba").lerp(Color(1.4, 1.28, 0.92), n)
	if headlight_spot:
		headlight_spot.visible = n > 0.15
		headlight_spot.light_energy = n * 14.0

func build_wheel_rig():
	wheels.clear()
	for tire: Node3D in visual.find_children("Wheel_*","MeshInstance3D",true,false):
		var center := tire.position
		var pivot := Node3D.new()
		pivot.name="SteeringPivot"
		visual.add_child(pivot)
		pivot.position=center
		var spin := Node3D.new()
		spin.name="WheelSpin"
		pivot.add_child(spin)
		# Keep the established wheels API: rotate around local UP to spin the axle.
		spin.rotation.z=-PI/2
		tire.reparent(spin,true)
		wheels.append(spin)
		if center.z<0: front_wheel_pivots.append(pivot)

func set_remote_motion(direction: Vector3, travel_speed: float, delta: float):
	# AI owns its road-graph position; this shares the visible suspension and wheels.
	var previous_speed := speed
	speed=maxf(0,travel_speed)
	_last_braking=speed<.4 or speed<previous_speed-.2
	if direction.length_squared()>.001:
		var travel_direction := direction.normalized()
		var right := travel_direction.cross(Vector3.UP).normalized()
		var road_up := right.cross(travel_direction).normalized()
		_ground_normal=_ground_normal.lerp(road_up,1.0-exp(-delta*10.0)).normalized()
		var local_direction := global_transform.basis.inverse()*travel_direction
		steering_angle=clampf(atan2(-local_direction.x,-local_direction.z),-.6,.6)
	_update_ground_pose(delta)
	roll_wheels(speed*delta)
	for pivot in front_wheel_pivots: pivot.rotation.y=steering_angle
	visual.rotation.x=lerpf(visual.rotation.x,ground_pitch,1.0-exp(-delta*7.0))
	visual.rotation.z=lerpf(visual.rotation.z,ground_roll,1.0-exp(-delta*7.0))

func set_route_display(text: String):
	if not route_display: return
	route_display.text = text
	route_panel.visible = text != DESIGN_ROUTE
