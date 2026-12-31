extends "block.gd"
# Pictures of the shops round a corner (corner.py) as the game shows them, from both streets.
# Godot --path . --disable-vsync --script tools/city/windows/corners.gd -- block_1_3 shots | cost | orbit <shop number>
const VIEWS := {"front": 0.0, "corner": 0.5, "side": 1.0, "along": 1.45}
var corners := []

func stand(shop: Dictionary, k: float) -> Array:
	# a person in the street, on an arc round the corner of the shop. k 0: square in front of the main window, 1: square in front of the last window of the other street, more: past it
	var main: Dictionary = shop.sections[int(shop.corner.front)]
	var other: Dictionary = shop.sections[0]
	for s in shop.sections:
		if place(s).basis.z.dot(place(main).basis.z) < place(other).basis.z.dot(place(main).basis.z) - .001: other = s
	var a := place(main)
	var b := place(other)
	var pa := a * Vector3(main.w / 2, 0, 0)
	var pb := b * Vector3(other.w / 2, 0, 0)
	var t := clampf(k, 0, 1)
	var aim := pa.lerp(pb, t) + Vector3.UP * 1.55
	var turn_ := a.basis.z.signed_angle_to(b.basis.z, Vector3.UP)
	var n := a.basis.z.rotated(Vector3.UP, turn_ * k)
	var far := 3.6
	for y in [0.0, .5]:
		var h := ray(aim + n * .5 + Vector3.UP * y, aim + n * 4.2 + Vector3.UP * y)
		if h: far = minf(far, (h.position - aim).dot(n) - .3)
	var eye := aim + n * maxf(far, 1.3)
	var g := ray(eye + Vector3.UP * .6, eye + Vector3.DOWN * 5)
	if g: eye.y = clampf(g.position.y + 1.65, aim.y - .5, aim.y + .7)
	return [eye, aim, 66.0]

func set_up(block_name: String) -> Dictionary:
	var plan: Dictionary = await super.set_up(block_name)
	for i in plan.stores.size():
		if plan.stores[i].has("corner"): corners.append(plan.stores[i].merged({"nr": i + 1}))
	print("CORNERS ", corners.size())
	return plan

func run():
	var a := OS.get_cmdline_user_args()
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(960, 540)
	await set_up(a[0])
	var out := "stores/corner/"
	if a[1] == "shots":
		for t in [14.0, 20.5]:
			await clock(t)
			for shop in corners:
				for v in VIEWS:
					var s := stand(shop, VIEWS[v])
					await look(s[0], s[1], s[2])
					shoot(out + "shot_%d_%s_%s_new" % [shop.nr, v, "night" if night else "day"])
	elif a[1] == "cost":      # ms a frame with and without the rooms, close to each corner
		await clock(20.5)
		for shop in corners:
			var s := stand(shop, .5)
			await look(s[0], s[1], s[2])
			var c := []
			for on in [true, false, true, false]:
				for r in root.find_children("ShopRooms", "", true, false): r.visible = on
				c.append(await ms())
			print("COST ", shop.nr, " with, without: ", c)
	else:
		var shop: Dictionary = corners.filter(func(q): return q.nr == int(a[2]))[0]
		await clock(20.5 if a.has("night") else 14.0)
		DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR + out + "orbit"))
		for i in 121:
			var s := stand(shop, -.35 + 1.8 * smoothstep(0.0, 1.0, i / 120.0))
			await look(s[0], s[1], s[2])
			shoot(out + "orbit/%d_new_%03d" % [shop.nr, i])
	quit()
