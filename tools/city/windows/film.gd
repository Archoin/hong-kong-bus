extends "block.gd"
# A film of the shops of stores.py / rooms.py on the Peel Street block. For review only: the shops are put into the scene here and nothing is saved into the game.
# Godot --path . --disable-vsync --script tools/city/windows/film.gd -- block_1_3_rooms <shot> <file.mp4>      records one shot
# Godot … -- block_1_3_rooms <shot> probe      only a picture every second and the checks (captures/windows/stores/film/)
# The bus and the camera follow smoothed lines, never the bumps of the ground, and every frame is drawn on demand, so the picture cannot shake or lag.
const FPS := 30
const HOLLYWOOD := [[101.3,258.7],[107.1,268.1],[112.9,277.4],[118.6,286.8],[124.4,296.2],[129.8,305.1],[135.0,314.3],[139.2,321.3],[142.2,328.0],[146.7,334.9],[150.9,342.6],[155.0,350.3],[161.0,359.6],[168.3,364.8],[172.9,371.4],[178.0,377.5],[181.5,385.0],[188.5,392.5]]
const SHOTS := {
	"ride_day": {"title": "Hollywood Road, by minibus", "hour": 14.0, "bus": true, "speed": 5.0, "path": HOLLYWOOD, "from": 46.0, "to": 116.0},
	"peel_day": {"title": "Upper Peel Street, on foot", "hour": 14.0, "speed": 2.6, "path": [[84,379],[91,375],[97.0,369.9],[105.4,361.2],[113.8,352.6],[122.1,344.0],[129.8,334.6],[138.2,326.0],[143.5,322]], "from": 6.0, "to": 76.0, "see": ["7", "41", "40", "39", "21", "48", "43"]},
	"noodle_night": {"title": "Hollywood Road, across the street", "hour": 20.5, "speed": 2.3, "path": [[139.3,322.2],[141.8,328.3],[145.9,336.0],[150.1,343.7],[154.2,351.4],[158.3,359]], "from": 4.0, "to": 40.0, "side": [-.86,.51]},
	"peel_night": {"title": "Lower Peel Street, on foot", "hour": 20.5, "speed": 2.4, "path": [[143.5,321.5],[148.2,315.3],[152.8,308.9],[162.9,299.5],[173.2,290.1],[182.8,280.1],[188,273]], "from": 1.0, "to": 50.0, "see": ["56", "58", "69", "67", "74"]},
	"ride_night": {"title": "Hollywood Road, by minibus", "hour": 20.5, "bus": true, "speed": 5.0, "path": HOLLYWOOD, "from": 46.0, "to": 116.0},
}

func smooth(v: Array, sigma: float) -> Array:
	# a bell curve over the neighbours; the ends run on in a straight line, so nothing shrinks
	var r := int(ceil(sigma * 3))
	var o := []
	var n := v.size()
	for i in n:
		var sum = v[0] * 0.0
		var w := 0.0
		for k in range(-r, r + 1):
			var j := i + k
			var q = v[j] if j >= 0 and j < n else (v[0] * 2.0 - v[mini(-j, n - 1)] if j < 0 else v[n - 1] * 2.0 - v[maxi(2 * n - 2 - j, 0)])
			var g := exp(-.5 * k * k / sigma / sigma)
			sum += q * g
			w += g
		o.append(sum / w)
	return o

func ground(p: Vector3) -> float:
	# the street itself: the lowest surface under the point that is close to the street before it
	var y := p.y + 2.2
	for i in 6:
		var h := ray(Vector3(p.x, y, p.z), Vector3(p.x, p.y - 4, p.z))
		if not h: return p.y
		if h.normal.y > .5: return h.position.y
		y = h.position.y - .02
	return p.y

func line_of(shot: Dictionary) -> Array:
	# points every 0.1 m
	var pts := []
	for i in shot.path.size() - 1:
		var a := Vector2(shot.path[i][0], shot.path[i][1])
		var b := Vector2(shot.path[i + 1][0], shot.path[i + 1][1])
		var n := int(a.distance_to(b) / .1)
		for k in n: pts.append(a.lerp(b, float(k) / n))
	return smooth(pts, 28.0 if shot.has("bus") else 14.0)

func roads(world: Node):
	# the driving surface alone, on a layer of its own, to check the wheels
	for m in world.find_children("Roads", "MeshInstance3D", true, false):
		var faces := PackedVector3Array()
		for k in m.mesh.get_surface_count():
			var mat: Material = m.mesh.surface_get_material(k)
			if mat and mat.resource_name.begins_with("cw_"):
				var q: Array = m.mesh.surface_get_arrays(k)
				for v in q[Mesh.ARRAY_INDEX]: faces.append(q[Mesh.ARRAY_VERTEX][v])
		if faces.is_empty() or m.get_parent().global_position.distance_to(Vector3(140, 33, 330)) > 1e6: continue
		var c := CollisionShape3D.new()
		c.shape = ConcavePolygonShape3D.new()
		c.shape.backface_collision = true
		c.shape.set_faces(faces)
		var b := StaticBody3D.new()
		b.collision_layer = 1 << 20
		b.collision_mask = 0
		b.add_child(c)
		m.add_child(b)

func near_wall(p: Vector3, reach: float) -> float:
	var best := reach
	for i in 12:
		var d := Vector3.RIGHT.rotated(Vector3.UP, TAU * i / 12)
		var h := ray(p, p + d * reach)
		if h: best = minf(best, p.distance_to(h.position))
	return best

func run():
	var a := OS.get_cmdline_user_args()
	var shot: Dictionary = SHOTS[a[1]]
	var probe := a[2] == "probe"
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(960, 540) if probe else Vector2i(1920, 1080)
	var plan := await set_up(a[0])
	await clock(shot.hour)
	render.set_process(false)          # the clock and the street lamps are moved by hand, once a frame
	# the line, then its height, then one point for every frame
	var line := line_of(shot)
	var high := []
	var last := D.road_height(Vector3(line[0].x, 40, line[0].y))
	for q in line:
		last = ground(Vector3(q.x, last, q.y))
		high.append(last)
	high = smooth(high, 16.0 if shot.has("bus") else 18.0)
	var at := func(s: float) -> Vector3:
		var k := clampf(s / .1, 0, line.size() - 1.001)
		var i := int(k)
		var q: Vector2 = line[i].lerp(line[i + 1], k - i)
		return Vector3(q.x, lerpf(high[i], high[i + 1], k - i), q.y)
	var seen := []          # the shops to look at: where along the line, and what
	for id in shot.get("see", []):
		for t in plan.stores:
			if str(t.id).get_slice(".", 1) != id: continue
			var m := Vector3.ZERO
			for s in t.sections: m += place(s) * Vector3(s.w / 2, minf(1.7, s.h * .55), 0) / t.sections.size()
			var best := 0
			for i in line.size():
				if Vector2(m.x, m.z).distance_to(line[i]) < Vector2(m.x, m.z).distance_to(line[best]): best = i
			seen.append([best * .1, m])
	var stops := []
	var s: float = shot.from
	while s < shot.to:
		stops.append(s)
		var v: float = shot.speed
		for q in seen: v *= 1.0 - .42 * exp(-.5 * pow((s + .8 - q[0]) / 2.2, 2))
		s += v / FPS
	stops = smooth(stops, 12.0)
	var eyes := []
	var aims := []
	for d in stops:
		var p: Vector3 = at.call(d)
		if shot.has("bus"):
			var f: Vector3 = (at.call(d - 2) - at.call(d - 9)).normalized()          # the camera turns after the bus, like the game's own
			eyes.append(p - f * 11.0 + Vector3.UP * 4.6)
			aims.append((p + f * 5.0 + Vector3.UP * 1.9 - eyes[-1]).normalized())
		else:
			var f: Vector3 = (at.call(d + 5) - at.call(d)).normalized()
			var eye := p + Vector3.UP * 1.65
			var aim := f
			if shot.has("side"): aim = (Vector3(shot.side[0], .02, shot.side[1]) + Vector3(f.x, f.y * .3, f.z) * .28).normalized()
			for q in seen: aim += (q[1] - eye).normalized() * 3.2 * exp(-.5 * pow((d + 1.0 - q[0]) / 2.0, 2))
			eyes.append(eye)
			aims.append(aim.normalized())
	eyes = smooth(eyes, 12.0)
	aims = smooth(aims, 16.0)
	var bus: Minibus
	if shot.has("bus"):
		bus = Minibus.new()
		bus.controlled = false
		bus.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
		bus.collision_layer = 0
		bus.collision_mask = 0
		root.get_child(root.get_child_count() - 1).add_child(bus)
		bus.set_physics_process(false)
		bus.set_night_factor(render.night_factor())
	cam.fov = 60.0 if shot.has("bus") else 66.0
	var card := Label.new()
	card.text = shot.title
	card.add_theme_font_size_override("font_size", root.size.y / 24)
	card.add_theme_constant_override("outline_size", root.size.y / 110)
	card.add_theme_color_override("font_outline_color", Color(0, 0, 0, .7))
	card.position = Vector2(root.size.y / 18.0, root.size.y * .9)
	root.add_child(card)
	# checks, before anything is recorded
	if bus:
		roads(root)
		for i in 3: await physics_frame
	var off := 0
	var tight := 9.0
	var bad := 0
	var turn := 0.0
	var jerk := 0.0
	for i in stops.size():
		var room := near_wall(eyes[i], 2.0)
		tight = minf(tight, room)
		if i and i < stops.size() - 1:
			turn = maxf(turn, rad_to_deg(aims[i].angle_to(aims[i - 1])) * FPS)
			jerk = maxf(jerk, (eyes[i + 1] - eyes[i] * 2 + eyes[i - 1]).length() * 1000)
		if shot.has("bus"):
			var p: Vector3 = at.call(stops[i])
			var f: Vector3 = (at.call(stops[i] + 1.9) - at.call(stops[i] - 1.9)).normalized()
			var r := f.cross(Vector3.UP).normalized()
			for w in [[1.9, -.95], [1.9, .95], [-1.9, -.95], [-1.9, .95]]:
				var g: Vector3 = p + f * w[0] + r * w[1]
				if not root.get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(g + Vector3.UP * 2, g - Vector3.UP * 2, 1 << 20)):
					off += 1
					if off % 10 == 1: print("WHEEL OFF THE ROAD second %.1f at %.1f %.1f, bus at %.1f %.1f, wheel %s" % [i / float(FPS), g.x, g.z, p.x, p.z, w])
					break
			for c in [[3.5, -1.1, 3.5, 1.1], [-3.5, -1.1, -3.5, 1.1], [-3.5, -1.1, 3.5, -1.1], [-3.5, 1.1, 3.5, 1.1]]:
				var h := ray(p + f * c[0] + r * c[1] + Vector3.UP * 1.3, p + f * c[2] + r * c[3] + Vector3.UP * 1.3)
				if h:
					bad += 1
					if bad < 4: print("BUS TOUCHES ", h.collider.name, " at ", h.position, " second ", i / float(FPS))
					break
	print("CHECK %s: %d frames, %.1f s, nearest wall to the camera %.2f m, fastest turn %.0f degrees a second, largest jolt %.1f mm a frame, bus touching something in %d frames, a wheel off the road in %d" % [a[1], stops.size(), stops.size() / float(FPS), tight, turn, jerk, bad, off])
	var pipe: FileAccess
	var info := {}
	if not probe:
		info = OS.execute_with_pipe("/opt/homebrew/bin/ffmpeg", ["-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p", a[2]])
		pipe = info.stdio
	else: DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR + "stores/film"))
	RenderingServer.render_loop_enabled = false
	for i in range(0, stops.size(), FPS * 3 / 2 if probe else 1):
		cam.position = eyes[i]
		cam.look_at(eyes[i] + aims[i])
		anchor.position = eyes[i]
		if bus:
			var p: Vector3 = at.call(stops[i])
			var f: Vector3 = (at.call(stops[i] + 1.9) - at.call(stops[i] - 1.9)).normalized()
			bus.global_transform = Transform3D(Basis.looking_at(f, Vector3.UP), p)
			if i: bus.roll_wheels(stops[i] - stops[i - 1])
			anchor.position = p
		if i % 15 == 0: render._update_lamps()
		card.modulate.a = clampf(minf(i / 10.0, (FPS * 3 - i) / 15.0), 0, 1)
		await physics_frame
		await process_frame
		if i == 0 or probe:          # light and exposure settle on the first picture
			render._camera_attributes.auto_exposure_speed = 40.0
			for k in 12:
				RenderingServer.force_draw(false, 1.0 / FPS)
				await process_frame
			render._camera_attributes.auto_exposure_speed = .6          # as the game has it
		RenderingServer.force_draw(false, 1.0 / FPS)
		var im := root.get_texture().get_image()
		if probe: im.save_png(ProjectSettings.globalize_path(DIR + "stores/film/%s_%03d.png" % [a[1], i / 45]))
		else:
			im.convert(Image.FORMAT_RGB8)
			pipe.store_buffer(im.get_data())
	if pipe:
		pipe.flush()
		pipe.close()
		while OS.is_process_running(info.pid): OS.delay_msec(50)
	RenderingServer.render_loop_enabled = true
	print("DONE ", a[1])
	quit()
