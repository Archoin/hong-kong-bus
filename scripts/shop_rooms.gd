class_name ShopRooms
extends Node3D
# The shops of one block (tools/city/constructor/shops.py). The block's own mesh holds the fronts, frames, name boards and a flat picture of every window.
# This adds the deep rooms behind the windows near the camera. Their pictures are large, so they are loaded when a shop comes close and dropped when it is far.
const ART := "res://assets/city/shops/"
const CLOSE := 45.0         # m from the camera to the shop: here one can see into the room
const GONE := 65.0
const SHEET_CLOSE := 170.0  # m to the middle of the block: the full sheet of boards; beyond, the one of a quarter of the size
const SHEET_GONE := 200.0
const AT_ONCE := 2          # shops that load at the same time
const FADE := 0.35          # s from the flat picture to the room
const MOST_WALLS := 12      # as MOST in shop_corner.gdshader
const LAYERS := ["back", "mid", "front"]
static var night := 0.0
static var at_once := false      # tools that take single pictures set this: load everything close by before the next picture
static var _all: Array[ShopRooms] = []
var rooms: Array[Dictionary] = []
var _block := ""
var _signs := ShaderMaterial.new()
var _hang: ShaderMaterial      # the signs over the street, or null (tools/city/constructor/hang.py)
var _door: ShaderMaterial      # the doors of the houses, or null (tools/city/doors/doors.py)
var _pane: ShaderMaterial
var _sheet := ""
var _relief_part := 0.0      # share of the sheet that has a relief; blocks built before the new titles have none
var _wanted := ""
var _timer := 0.0

static func exists(block: String) -> bool: return FileAccess.file_exists(ART + block + ".json")

static func set_night(value: float):
	if is_equal_approx(value, night): return
	night = value
	for block in _all: block._light()

func setup(block: String, levels: Array):
	name = "ShopRooms"
	_block = block
	_signs.shader = preload("res://assets/shaders/shop_sign.gdshader")
	if ResourceLoader.exists(ART + block + "_hang.png"):
		_hang = ShaderMaterial.new()
		_hang.shader = preload("res://assets/shaders/hang_sign.gdshader")
	if ResourceLoader.exists(ART + block + "_door.png"):
		_door = ShaderMaterial.new()
		_door.shader = preload("res://assets/shaders/street_door.gdshader")
		_pane = ShaderMaterial.new()
		_pane.shader = preload("res://assets/shaders/street_door_glass.gdshader")
	_use_sheet("small", load(ART + block + "_small.png"))
	for level: MeshInstance3D in levels:
		for i in level.mesh.get_surface_count():
			if level.mesh.surface_get_material(i).resource_name == "RoomSign": level.set_surface_override_material(i, _signs)
			elif level.mesh.surface_get_material(i).resource_name == "HangSign": level.set_surface_override_material(i, _hang)
			elif level.mesh.surface_get_material(i).resource_name == "StreetDoor": level.set_surface_override_material(i, _door)
			elif level.mesh.surface_get_material(i).resource_name == "DoorGlass": level.set_surface_override_material(i, _pane)
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(ART + block + ".json"))
	_relief_part = data.get("relief", 0.0)
	for room: Dictionary in data.rooms:
		var box := AABB(_v3(room.panes[0].at), Vector3.ZERO)
		for p in room.panes:
			var a := _v3(p.at)
			box = box.expand(a).expand(a + _v3(p.right) * p.w + Vector3.UP * p.h)
		rooms.append({"data": room, "box": box, "state": 0, "node": null})      # 0 flat, 1 loading, 2 a room

func _enter_tree(): _all.append(self)
func _exit_tree(): _all.erase(self)
func _v3(a: Array) -> Vector3: return Vector3(a[0], a[1], a[2])

func _light():
	_signs.set_shader_parameter("night", night)
	if _hang: _hang.set_shader_parameter("night", night)
	if _door: _door.set_shader_parameter("night", night)
	for r in rooms:
		if r.node: r.node.material_override.set_shader_parameter("night", night)

func _use_sheet(which: String, picture: Texture2D):
	_sheet = which
	var bumpy := which == "signs" and _relief_part > 0.0      # from afar nobody sees the relief
	_signs.set_shader_parameter("relief", load(ART + _block + "_relief.png") if bumpy else null)
	_signs.set_shader_parameter("relief_part", _relief_part if bumpy else 0.0)
	_signs.set_shader_parameter("sheet", picture)
	if _hang:
		var size := "" if which == "signs" else "_small"
		_hang.set_shader_parameter("paint", load(ART + _block + "_hang" + size + ".png"))
		_hang.set_shader_parameter("glow", load(ART + _block + "_hang_glow" + size + ".png"))
		_hang.set_shader_parameter("night", night)
	if _door:
		var size := "" if which == "signs" else "_small"
		_door.set_shader_parameter("paint", load(ART + _block + "_door" + size + ".png"))
		_door.set_shader_parameter("relief", load(ART + _block + "_door_relief" + size + ".png"))
		_door.set_shader_parameter("night", night)
	_signs.set_shader_parameter("night", night)
	for r in rooms:
		if r.node: r.node.material_override.set_shader_parameter("sheet", picture)

func _process(delta: float):
	for r in rooms:
		if r.state == 2 and r.ready < 1.0:
			r.ready = 1.0 if at_once else minf(1.0, r.ready + delta / FADE)
			r.node.material_override.set_shader_parameter("ready", smoothstep(0.0, 1.0, r.ready))
	_timer -= delta
	if _timer > 0.0 and not at_once: return
	_timer = 0.1
	var cam := get_viewport().get_camera_3d()
	if cam: _update(to_local(cam.global_position))

func _update(eye: Vector3):
	var far := eye.length()
	if far < SHEET_CLOSE and _sheet != "signs" or far > SHEET_GONE and _sheet != "small":
		var want := "signs" if far < SHEET_CLOSE else "small"
		var path := ART + _block + "_" + want + ".png"
		if _wanted != want:
			ResourceLoader.load_threaded_request(path)
			if want == "signs" and _relief_part > 0.0: ResourceLoader.load_threaded_request(ART + _block + "_relief.png")
			if want == "signs" and _hang:
				for g in ["_hang", "_hang_glow"]: ResourceLoader.load_threaded_request(ART + _block + g + ".png")
			if want == "signs" and _door:
				for g in ["_door", "_door_relief"]: ResourceLoader.load_threaded_request(ART + _block + g + ".png")
			_wanted = want
		if at_once or ResourceLoader.load_threaded_get_status(path) != ResourceLoader.THREAD_LOAD_IN_PROGRESS:
			var got: Texture2D = ResourceLoader.load_threaded_get(path)
			_wanted = ""
			if got: _use_sheet(want, got)
	var loading := 0
	var next: Array = []
	for r in rooms:
		var d: float = _distance(r.box, eye)
		if r.state == 1:
			if _loaded(r.data): _open(r)
			else: loading += 1
		elif r.state == 2 and d > GONE:
			r.node.queue_free()      # the pictures go with the material, unless another shop shows the same ones
			r.node = null
			r.state = 0
		elif r.state == 0 and d < CLOSE: next.append([d, r])
	next.sort_custom(func(a, b): return a[0] < b[0])
	for q in next:
		if loading >= AT_ONCE and not at_once: break
		for l in LAYERS: ResourceLoader.load_threaded_request(_file(q[1].data, l))
		q[1].state = 1
		loading += 1
		if at_once: _open(q[1])

func _distance(box: AABB, p: Vector3) -> float: return p.distance_to(p.clamp(box.position, box.end))
func _file(room: Dictionary, layer: String) -> String: return ART + room.pic + "_" + layer + ".png"
func _loaded(room: Dictionary) -> bool:
	for l in LAYERS:
		if ResourceLoader.load_threaded_get_status(_file(room, l)) == ResourceLoader.THREAD_LOAD_IN_PROGRESS: return false
	return true

func _open(r: Dictionary):
	var room: Dictionary = r.data
	var m := ShaderMaterial.new()
	m.shader = preload("res://assets/shaders/shop_corner.gdshader") if room.has("corner") else preload("res://assets/shaders/shop_room.gdshader")
	if room.has("corner"): _stand(m, room.corner)
	for l in LAYERS: m.set_shader_parameter(l + "_tex", ResourceLoader.load_threaded_get(_file(room, l)))
	m.set_shader_parameter("sheet", _signs.get_shader_parameter("sheet"))
	m.set_shader_parameter("street_day", preload("res://assets/city/shops/mirror_day.png"))
	m.set_shader_parameter("street_night", preload("res://assets/city/shops/mirror_night.png"))
	m.set_shader_parameter("win", Vector2(room.win[0], room.win[1]))
	m.set_shader_parameter("depth", _v3(room.depth))
	m.set_shader_parameter("sway", _v3(room.sway))
	m.set_shader_parameter("side_col", Color(room.side))
	m.set_shader_parameter("dim", room.dim)
	m.set_shader_parameter("night", night)
	m.set_shader_parameter("ready", 1.0 if at_once else 0.0)
	var o := MeshInstance3D.new()
	o.mesh = _panes(room.panes)
	o.material_override = m
	o.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(o)
	r.node = o
	r.ready = 1.0 if at_once else 0.0
	r.state = 2

# A shop round a corner: one room with its own outer walls, facing the main street (tools/city/windows/corner.py)
func _stand(m: ShaderMaterial, c: Dictionary):
	var wall: Array[Vector4] = []
	var hole: Array[Vector4] = []
	for q in c.walls:
		wall.append(Vector4(q[0], q[1], q[2], q[3]))
		hole.append(Vector4(q[4], q[5], q[6], q[7]))
	m.set_shader_parameter("walls", wall.size())
	wall.resize(MOST_WALLS)
	hole.resize(MOST_WALLS)
	m.set_shader_parameter("wall", wall)
	m.set_shader_parameter("hole", hole)
	m.set_shader_parameter("room_o", _v3(c.o))
	m.set_shader_parameter("room_r", _v3(c.right))
	m.set_shader_parameter("room_n", _v3(c.normal))
	m.set_shader_parameter("left", c.left)
	m.set_shader_parameter("ends", Vector4(c.ends[0], c.ends[1], c.ends[2], c.ends[3]))

func _panes(panes: Array) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for p in panes:
		var at := _v3(p.at)
		var right := _v3(p.right)
		st.set_normal(right.cross(Vector3.UP))
		st.set_color(Color(fposmod(global_position.z + at.z, 80.0) / 80.0, 0, 0))      # where on the street: what the glass mirrors
		for c: Vector2 in [Vector2(0, 0), Vector2(1, 1), Vector2(1, 0), Vector2(0, 0), Vector2(0, 1), Vector2(1, 1)]:
			st.set_uv(Vector2(p.part[0] + p.part[2] * c.x, p.part[1] + p.part[3] * (1.0 - c.y)))
			st.set_uv2(Vector2(p.flat[0] + p.flat[2] * c.x, p.flat[1] + p.flat[3] * (1.0 - c.y)))
			st.add_vertex(at + right * p.w * c.x + Vector3.UP * p.h * c.y)
	return st.commit()
