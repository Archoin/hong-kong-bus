extends SceneTree
# The real bus, with its own physics, drives the lane route between all twelve race stops, and three free-roam legs
# where it used to stick, on the scene's collision.
# It must never fall through the ground, get stuck, or leave the floor. Run with --fixed-fps 60 (tests/run_checks.sh).
# Written after the bus sank through the new 0.5 m ground under Godot Physics (2026-12-23); Jolt holds it.
const D := preload("res://scripts/district.gd")
const Bus := preload("res://scripts/bus.gd")
# Free-roam legs, by the stop they start at, where the bus stuck on Hill Road, Garden Road and the Praya until 2026-12-23.
const ROAM_LEGS := ["HKU West Gate","Garden Terrace","Luen Bong Apartment"]
var checks := 0
var failures := 0

func check(ok: bool, message: String):
	checks += 1
	if not ok:
		failures += 1
		push_error("FAIL: "+message)

func _initialize(): call_deferred("run")

func run():
	for action in ["left","right","accelerate","reverse","brake"]:
		if not InputMap.has_action(action): InputMap.add_action(action)
	var city: Node3D = load("res://scenes/district.tscn").instantiate()
	root.add_child(city)
	city.add_child(load("res://scenes/city/district_blocks.tscn").instantiate())
	var bus := Bus.new()
	root.add_child(bus)
	bus.controlled = true
	bus.enabled = true
	await physics_frame
	check(PhysicsServer3D.get_class().begins_with("Jolt") or str(ProjectSettings.get_setting("physics/3d/physics_engine")) == "Jolt Physics","the project runs on Jolt Physics")
	var ticks := 0
	var in_air := 0
	var km := 0.0
	var legs := [] # [from, to, name]
	for roam in [false,true]:
		D.use_stop_set(roam)
		var count := D.STOP_POS.size()
		var found := 0
		for leg in count:
			if roam and not D.STOP_NAMES[leg] in ROAM_LEGS: continue
			found += 1
			legs.append([D.STOP_POS[leg],D.STOP_POS[(leg+1)%count],"%s -> %s"%[D.STOP_NAMES[leg],D.STOP_NAMES[(leg+1)%count]]])
		if roam: check(found >= ROAM_LEGS.size(),"every listed free-roam leg exists")
	D.use_stop_set(false)
	for leg in legs:
		var path: Array = D.lane_route(leg[0],leg[1])
		var heading: Vector3 = (path[1]-path[0]).normalized()
		bus.reset_at(path[0]+Vector3(0,.6,0),atan2(-heading.x,-heading.z))
		var k := 1
		var since := 0
		var trouble := ""
		while k < path.size() and trouble == "":
			var to: Vector3 = path[k]-bus.global_position
			to.y = 0
			if to.length() < 5.0 or (k+1 < path.size() and to.dot(path[k]-path[k-1]) < 0):
				k += 1
				since = 0
				continue
			var turn := (-bus.global_transform.basis.z).signed_angle_to(to.normalized(),Vector3.UP)
			for action in ["left","right","accelerate","brake"]: Input.action_release(action)
			Input.action_press("left" if turn > 0 else "right",minf(1.0,absf(turn)*2.5))
			var want := 5.0 if absf(turn) > .5 else 11.0
			if absf(bus.speed) < want: Input.action_press("accelerate",.8)
			elif absf(bus.speed) > want+2.0: Input.action_press("brake")
			var before := bus.global_position
			await physics_frame
			ticks += 1
			since += 1
			km += bus.global_position.distance_to(before)/1000.0
			if not bus.is_on_floor(): in_air += 1
			if bus.global_position.y < D.drive_height(bus.global_position)-3.0: trouble = "fell through the ground"
			elif since > 600: trouble = "got stuck"
		check(trouble == "","%s: the bus %s at %s, %s"%[leg[2],trouble,bus.global_position.snapped(Vector3.ONE),D.road_name_at(bus.global_position)])
	check(float(in_air)/maxf(1.0,ticks) < 0.02,"the bus stays on the floor (%.2f%% in the air)"%(100.0*in_air/maxf(1.0,ticks)))
	print("DRIVE_ROUTE: %d checks, %d failures; %.1f km, %.2f%% in the air"%[checks,failures,km,100.0*in_air/maxf(1.0,ticks)])
	quit(1 if failures else 0)
