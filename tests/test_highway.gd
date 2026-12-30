extends SceneTree
# The real bus, with its own physics, climbs every ramp of the rebuilt elevated roads (assets/city/highways/) and drives on
# to the street at the other end, or onto a stretch that another drive covers. It must stay on the deck and meet no step or
# wall on the way. Where a rebuilt road stops in the air ("ends": "open") the bus must be held there.
# Run with --fixed-fps 60 (tests/run_checks.sh).
const Bus := preload("res://scripts/bus.gd")
const DIR := "res://assets/city/highways"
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
	var km := 0.0
	var climbs := 0
	for file in DirAccess.get_files_at(DIR):
		if not file.ends_with(".json"): continue
		var plan: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(DIR+"/"+file))
		if plan.has("closed"): print("  %s: NOT DRIVEN, closed: %s"%[file.get_basename(),plan.closed])
		for climb in plan.climbs:
			climbs += 1
			var path: Array[Vector3] = []
			for p in climb.line: path.append(Vector3(p[0],p[1],p[2]))
			for i in range(mini(16,path.size()-2),0,-1):      # the street before a ramp can lie outside the drivable area: start inside it
				var fence := root.get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(path[i-1]+Vector3(0,2,0),path[i]+Vector3(0,2,0)))
				if fence and fence.collider.name == "DistrictCollision":
					path = path.slice(mini(i+1,path.size()-2))
					break
			var name := "%s %s"%[file.get_basename(),climb.ramp]
			var heading := (path[1]-path[0]).normalized()
			bus.reset_at(path[0]+Vector3(0,.6,0),atan2(-heading.x,-heading.z))
			for i in 40: await physics_frame                  # it is put down from a little above: let it land
			var k := 1
			var since := 0
			var trouble := ""
			var slowest := INF
			var slow_at := Vector3.ZERO
			var off := 0.0                                    # the middle of a 12 m bus: where a slope of 19% begins or ends it is up to 0.6 m from the road below it
			var where := Vector3.ZERO
			while k < path.size() and trouble == "":
				var to := path[k]-bus.global_position
				to.y = 0
				if to.length() < 4.0 or to.dot(path[k]-path[k-1]) < 0:
					# how far the bus is above or below the road that was planned here
					var way := path[k]-path[k-1]
					way.y = 0
					var along := clampf((bus.global_position-path[k-1]).dot(way)/way.length_squared(),0,1)
					var now := absf(bus.global_position.y-lerpf(path[k-1].y,path[k].y,along))
					if now > off:
						off = now
						where = bus.global_position.snapped(Vector3(.1,.1,.1))
					k += 1
					since = 0
					continue
				_steer(bus,to)
				var before := bus.global_position
				await physics_frame
				since += 1
				km += bus.global_position.distance_to(before)/1000.0
				if k > 6 and absf(bus.speed) < slowest:
					slowest = absf(bus.speed)
					slow_at = bus.global_position.snapped(Vector3(.1,.1,.1))
				if bus.global_position.y < path[k].y-3.0: trouble = "fell off"
				elif since > 400: trouble = "got stuck"
			check(trouble == "","%s: the bus %s at %s"%[name,trouble,bus.global_position.snapped(Vector3(.1,.1,.1))])
			check(slowest > 6.0,"%s: nothing on the way slows the bus (down to %.1f m/s at %s)"%[name,slowest,slow_at])
			check(off < .6,"%s: the bus rides on the road (%.2f m off at %s)"%[name,off,where])
			var last := path[-1]
			if climb.ends == "open":
				var ahead := (path[-1]-path[-2]).normalized()
				for i in 240:
					_steer(bus,ahead)
					await physics_frame
				check(bus.global_position.y > last.y-1.0 and bus.global_position.distance_to(last) < 12.0,"%s: the bus is held where the rebuilt road stops (at %s)"%[name,bus.global_position.snapped(Vector3(.1,.1,.1))])
			print("  %s: %.1f m up, slowest %.1f m/s, at most %.2f m off the planned height"%[name,last.y-path[0].y,slowest,off])
	check(climbs > 0,"there is a ramp to drive")
	print("HIGHWAY_TESTS: %d checks, %d failures; %d ramps, %.1f km"%[checks,failures,climbs,km])
	quit(1 if failures else 0)

func _steer(bus: Node3D, to: Vector3):
	var turn := (-bus.global_transform.basis.z).signed_angle_to(to.normalized(),Vector3.UP)
	for action in ["left","right","accelerate","brake"]: Input.action_release(action)
	Input.action_press("left" if turn > 0 else "right",minf(1.0,absf(turn)*2.5))
	if absf(bus.speed) < 11.0: Input.action_press("accelerate",.8)
	elif absf(bus.speed) > 13.0: Input.action_press("brake")
