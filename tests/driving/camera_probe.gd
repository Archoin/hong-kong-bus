extends SceneTree
# Drives the player bus along the street network in free roam and reports how
# steady the chase camera is: frame-to-frame jitter of the bus on screen and of
# the camera's view direction. Run with a window (real frame pacing):
#   godot --path . --script tests/driving/camera_probe.gd -- --free-roam --spawn=x,z [--no-interp] [--seconds=25]

const D = preload("res://scripts/district.gd")
var game: Node
var clock := 0.0
var seconds := 25.0
var screen: Array[Vector2] = []
var looks: Array[Vector3] = []
var speeds: Array[float] = []

func _initialize():
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--seconds="): seconds = float(arg.trim_prefix("--seconds="))
	if "--no-interp" in OS.get_cmdline_user_args(): physics_interpolation = false
	game = load("res://scenes/main.tscn").instantiate()
	root.add_child(game)

func _process(delta: float) -> bool:
	clock += delta
	var bus: Minibus = game.player
	var forward := -bus.global_transform.basis.z
	# Pure pursuit on the road centreline 14 m ahead, at a steady cruise.
	var ahead: Dictionary = D._closest(bus.global_position+forward*14.0)
	var to: Vector3 = ahead.point-bus.global_position
	to.y = 0
	var side := forward.cross(to.normalized()).y
	Input.action_release("left")
	Input.action_release("right")
	if absf(side) > .02: Input.action_press("left" if side > 0 else "right", clampf(absf(side)*3.0,0,1))
	if bus.speed < 12.0: Input.action_press("accelerate")
	else: Input.action_release("accelerate")
	if clock > 4.0:
		var cam: Camera3D = game.camera
		screen.append(cam.unproject_position(bus.get_global_transform_interpolated().origin+Vector3(0,1.5,0)))
		looks.append(-cam.global_transform.basis.z)
		speeds.append(bus.speed)
	if clock < seconds: return false
	var jitter: Array[float] = []
	var turn: Array[float] = []
	for k in range(1,screen.size()-1):
		jitter.append((screen[k]-(screen[k-1]+screen[k+1])*.5).length())
		var mid := (looks[k-1]+looks[k+1]).normalized()
		turn.append(rad_to_deg(looks[k].angle_to(mid)))
	jitter.sort()
	turn.sort()
	var n := jitter.size()
	var mean_speed := 0.0
	for s in speeds: mean_speed += s/speeds.size()
	print("CAMERA_PROBE frames %d fps %.0f speed %.1f m/s | bus screen jitter px median %.2f p95 %.2f max %.2f | view jitter deg median %.3f p95 %.3f" % [
		n, Engine.get_frames_per_second(), mean_speed, jitter[n/2], jitter[int(n*.95)], jitter[n-1], turn[n/2], turn[int(n*.95)]])
	return true
