extends "block.gd"
# Shops round a corner as one real room (corner.py), put over the block for review only. Nothing is saved into the game.
# Godot --path . --disable-vsync --script tools/city/windows/corners.gd -- block_1_3 shots | orbit <shop number>
const VIEWS := {"front": 0.0, "corner": 0.5, "side": 1.0, "along": 1.45}
var fresh: Array[Node3D] = []
var trial: Dictionary

func build(shop: Dictionary) -> MeshInstance3D:
	var c: Dictionary = shop.corner
	var m := ShaderMaterial.new()
	m.shader = Shader.new()
	m.shader.code = FileAccess.get_file_as_string("res://tools/city/windows/corner.gdshader")
	for l in ["back", "mid", "front"]: m.set_shader_parameter(l + "_tex", pic("%s_%s.png" % [c.pic, l]))
	for t in ["day", "night"]: m.set_shader_parameter("street_" + t, load("res://assets/city/shops/mirror_%s.png" % t))
	var o := Vector3(c.o[0], c.o[1] + c.box[1], c.o[2])
	m.set_shader_parameter("room_o", o)
	m.set_shader_parameter("room_r", Vector3(c.right[0], c.right[1], c.right[2]))
	m.set_shader_parameter("room_n", Vector3(c.normal[0], c.normal[1], c.normal[2]))
	m.set_shader_parameter("left", c.box[0])
	m.set_shader_parameter("win", Vector2(c.box[2], c.box[3]))
	m.set_shader_parameter("depth", Vector3(c.depth[0], c.depth[1], c.depth[2]))
	m.set_shader_parameter("ends", Vector4(c.ends[0], c.ends[1], c.ends[2], c.ends[3]))
	m.set_shader_parameter("sway", Vector3(c.sway[0], c.sway[1], c.sway[2]))
	m.set_shader_parameter("side_col", Color(c.side))
	var w := []
	var h := []
	for q in c.walls:
		w.append(Vector4(q.a[0], q.a[1], q.b[0], q.b[1]))
		h.append(Vector4(q.hole[0], q.hole[1], c.box[1] - q.hole[3], c.box[1] - q.hole[2]) if q.hole else Vector4(-1 if q.back else 0, 0, -1, 0))
	m.set_shader_parameter("walls", w.size())
	while w.size() < 10:
		w.append(Vector4())
		h.append(Vector4())
	m.set_shader_parameter("wall", w)
	m.set_shader_parameter("hole", h)
	m.set_shader_parameter("dim", .8 * minf(1.0, pow(.24 / light_of(m), .6)))
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for s in shop.sections:
		var at := place(s)
		for p in s.panes:
			st.set_normal(at.basis.z)
			st.set_color(Color(fposmod(s.corner[2], 80.0) / 80.0, 0, 0))
			for k: Vector2 in [Vector2(0, 0), Vector2(1, 1), Vector2(1, 0), Vector2(0, 0), Vector2(0, 1), Vector2(1, 1)]:
				st.set_uv(Vector2(p.x + p.w * k.x, s.h - p.y - p.h * k.y))
				st.add_vertex(at * Vector3(p.x + p.w * k.x, p.y + p.h * k.y, .052))
	var node := MeshInstance3D.new()
	node.mesh = st.commit()
	node.material_override = m
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return node

func swap(on: bool):
	for n in fresh: n.visible = on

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
	trial = JSON.parse_string(FileAccess.get_file_as_string(DIR + "stores/corners_" + block_name + ".json"))
	for shop in trial.stores:
		var node := build(shop)
		root.add_child(node)
		fresh.append(node)
	print("CORNERS ", fresh.size())
	return plan

func clock(h: float):
	await super.clock(h)
	for n in fresh: n.material_override.set_shader_parameter("night", 1.0 if night else 0.0)

func run():
	var a := OS.get_cmdline_user_args()
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root.size = Vector2i(960, 540)
	await set_up(a[0])
	var out := "stores/corner/"
	if a[1] == "shots":
		for t in [14.0, 20.5]:
			await clock(t)
			for shop in trial.stores:
				for v in VIEWS:
					var s := stand(shop, VIEWS[v])
					await look(s[0], s[1], s[2])
					for on in [true, false]:
						swap(on)
						for i in 2: await process_frame
						shoot(out + "shot_%d_%s_%s_%s" % [shop.n, v, "night" if night else "day", "new" if on else "old"])
	else:
		var shop: Dictionary = trial.stores.filter(func(q): return q.n == int(a[2]))[0]
		await clock(20.5 if a.has("night") else 14.0)
		DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(DIR + out + "orbit"))
		for i in 121:
			var s := stand(shop, -.35 + 1.8 * smoothstep(0.0, 1.0, i / 120.0))
			await look(s[0], s[1], s[2])
			for on in [true, false]:
				swap(on)
				for j in 2: await process_frame
				shoot(out + "orbit/%d_%s_%03d" % [shop.n, "new" if on else "old", i])
	quit()
