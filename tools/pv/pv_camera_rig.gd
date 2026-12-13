class_name PvCameraRig
extends RefCounted

# Anchor-relative cinematic camera & optical parameter evaluator.
# Evaluates seamless keyframed camera moves (including unbroken chase -> BotW
# crane-up reveals and simultaneous blurry -> clear tilt-shift focus pulls)
# while staying resilient when street heights or routes are rebuilt.

const D = preload("res://scripts/district.gd")
const BusDriverScript = preload("res://tools/pv/pv_bus_driver.gd")

const DEFAULT_OPTICS := {
	"focus_distance": 24.0,
	"focus_band": 18.0,
	"focus_y": 0.52,
	"vertical_tilt": 0.55,
	"max_blur_px": 8.0,
	"blur_scale": 1.0,
	"bokeh_highlight_boost": 1.0,
	"saturation_boost": 1.22,
	"contrast_gamma": 1.06,
	"vignette_strength": 0.14,
	"chroma_shift": 0.55,
	"fog_density_scale": 1.0,
}

var keyframes: Array[Dictionary] = []
var use_catmull_rom := true
var smooth_bus_heading := 0.0
var _heading_initialized := false

func setup(shot_cfg: Dictionary):
	keyframes.clear()
	_heading_initialized = false
	use_catmull_rom = bool(shot_cfg.get("camera_spline", true))

	var running_optics := DEFAULT_OPTICS.duplicate()
	var running_hour := float(shot_cfg.get("hour", 14.0))
	var running_wet := float(shot_cfg.get("wet", 0.0))
	var running_fov := float(shot_cfg.get("fov", 56.0))

	for raw_kf in shot_cfg.get("camera_keyframes", []):
		if raw_kf.has("hour"):
			running_hour = float(raw_kf["hour"])
		if raw_kf.has("wet"):
			running_wet = float(raw_kf["wet"])
		if raw_kf.has("fov"):
			running_fov = float(raw_kf["fov"])
		if raw_kf.has("optics"):
			for k in raw_kf["optics"]:
				running_optics[k] = float(raw_kf["optics"][k])
		var kf: Dictionary = raw_kf.duplicate(true)
		kf["hour"] = running_hour
		kf["wet"] = running_wet
		kf["fov"] = running_fov
		kf["optics"] = running_optics.duplicate()
		keyframes.append(kf)

	keyframes.sort_custom(func(a, b): return float(a["t"]) < float(b["t"]))

static func _apply_ease(u: float, mode: String) -> float:
	u = clampf(u, 0.0, 1.0)
	match mode:
		"linear":
			return u
		"ease_in_cubic":
			return u * u * u
		"ease_out_cubic":
			var inv := 1.0 - u
			return 1.0 - inv * inv * inv
		"ease_in_out_cubic":
			return 4.0 * u * u * u if u < 0.5 else 1.0 - pow(-2.0 * u + 2.0, 3.0) * 0.5
		"ease_in_out_quint":
			return 16.0 * pow(u, 5.0) if u < 0.5 else 1.0 - pow(-2.0 * u + 2.0, 5.0) * 0.5
		_:
			return smoothstep(0.0, 1.0, u)

static func _catmull_rom(p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3, t: float) -> Vector3:
	var t2 := t * t
	var t3 := t2 * t
	return 0.5 * (
		(2.0 * p1)
		+ (-p0 + p2) * t
		+ (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
		+ (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
	)

func _resolve_point(anchor: String, offset_arr: Array, kf: Dictionary, bus_pos: Vector3, bus_basis: Basis) -> Vector3:
	var v := Vector3(float(offset_arr[0]), float(offset_arr[1]), float(offset_arr[2]))
	match anchor:
		"bus_local":
			# Local axes: +x = right of bus, +y = world up, +z = behind bus (-forward)
			return bus_pos + bus_basis.x * v.x + Vector3.UP * v.y + bus_basis.z * v.z
		"bus_world":
			return bus_pos + v
		"stop_local":
			var stop_name := str(kf.get("stop", "Western Market"))
			var idx := BusDriverScript.find_stop_index(stop_name)
			if idx < 0:
				return bus_pos + v
			var base: Vector3 = D.STOP_POS[idx]
			base.y = D.road_height(base)
			var tangent := D.stop_tangent(idx).normalized()
			var outward := Vector3.UP.cross(tangent).normalized()
			# x = outward (toward sidewalk/curb), y = up, z = along tangent
			return base + outward * v.x + Vector3.UP * v.y + tangent * v.z
		"world_road":
			var ground := D.road_height(Vector3(v.x, 0.0, v.z))
			return Vector3(v.x, ground + v.y, v.z)
		"world":
			return v
		_:
			return bus_pos + v

func evaluate(t: float, dt: float, bus_state: Dictionary) -> Dictionary:
	var bus_pos: Vector3 = bus_state["pos"]
	var raw_heading: float = float(bus_state["heading"])
	if not _heading_initialized:
		smooth_bus_heading = raw_heading
		_heading_initialized = true
	else:
		var diff := wrapf(raw_heading - smooth_bus_heading, -PI, PI)
		smooth_bus_heading = wrapf(smooth_bus_heading + diff * (1.0 - exp(-dt * 3.8)), -PI, PI)

	var bus_basis := Basis(Vector3.UP, smooth_bus_heading)

	if keyframes.is_empty():
		return {
			"pos": bus_pos + bus_basis.z * 14.0 + Vector3(0.0, 6.0, 0.0),
			"look": bus_pos + Vector3(0.0, 1.8, 0.0),
			"fov": 56.0,
			"hour": 14.0,
			"wet": 0.0,
			"optics": DEFAULT_OPTICS.duplicate(),
		}

	if keyframes.size() == 1 or t <= float(keyframes[0]["t"]):
		var k0 := keyframes[0]
		return {
			"pos": _resolve_point(str(k0.get("pos_anchor", "bus_local")), k0["pos"], k0, bus_pos, bus_basis),
			"look": _resolve_point(str(k0.get("look_anchor", "bus_local")), k0["look"], k0, bus_pos, bus_basis),
			"fov": float(k0["fov"]),
			"hour": float(k0["hour"]),
			"wet": float(k0["wet"]),
			"optics": k0["optics"].duplicate(),
		}

	var last_idx := keyframes.size() - 1
	if t >= float(keyframes[last_idx]["t"]):
		var kl := keyframes[last_idx]
		return {
			"pos": _resolve_point(str(kl.get("pos_anchor", "bus_local")), kl["pos"], kl, bus_pos, bus_basis),
			"look": _resolve_point(str(kl.get("look_anchor", "bus_local")), kl["look"], kl, bus_pos, bus_basis),
			"fov": float(kl["fov"]),
			"hour": float(kl["hour"]),
			"wet": float(kl["wet"]),
			"optics": kl["optics"].duplicate(),
		}

	var seg := 0
	for i in last_idx:
		if t >= float(keyframes[i]["t"]) and t <= float(keyframes[i + 1]["t"]):
			seg = i
			break

	var ka := keyframes[seg]
	var kb := keyframes[seg + 1]
	var span := maxf(float(kb["t"]) - float(ka["t"]), 0.0001)
	var raw_u := clampf((t - float(ka["t"])) / span, 0.0, 1.0)
	var ease_mode := str(kb.get("ease", ka.get("ease", "smoothstep")))
	var u := _apply_ease(raw_u, ease_mode)

	var p1 := _resolve_point(str(ka.get("pos_anchor", "bus_local")), ka["pos"], ka, bus_pos, bus_basis)
	var p2 := _resolve_point(str(kb.get("pos_anchor", "bus_local")), kb["pos"], kb, bus_pos, bus_basis)
	var l1 := _resolve_point(str(ka.get("look_anchor", "bus_local")), ka["look"], ka, bus_pos, bus_basis)
	var l2 := _resolve_point(str(kb.get("look_anchor", "bus_local")), kb["look"], kb, bus_pos, bus_basis)

	var cam_pos: Vector3
	var cam_look: Vector3
	if use_catmull_rom and keyframes.size() >= 3 and not bool(kb.get("linear_pos", false)):
		var k_prev := keyframes[maxi(0, seg - 1)]
		var k_next := keyframes[mini(last_idx, seg + 2)]
		var p0 := _resolve_point(str(k_prev.get("pos_anchor", "bus_local")), k_prev["pos"], k_prev, bus_pos, bus_basis)
		var p3 := _resolve_point(str(k_next.get("pos_anchor", "bus_local")), k_next["pos"], k_next, bus_pos, bus_basis)
		var l0 := _resolve_point(str(k_prev.get("look_anchor", "bus_local")), k_prev["look"], k_prev, bus_pos, bus_basis)
		var l3 := _resolve_point(str(k_next.get("look_anchor", "bus_local")), k_next["look"], k_next, bus_pos, bus_basis)
		cam_pos = _catmull_rom(p0, p1, p2, p3, u)
		cam_look = _catmull_rom(l0, l1, l2, l3, u)
	else:
		cam_pos = p1.lerp(p2, u)
		cam_look = l1.lerp(l2, u)

	var opt_a: Dictionary = ka["optics"]
	var opt_b: Dictionary = kb["optics"]
	var blended_optics := {}
	for k in DEFAULT_OPTICS:
		blended_optics[k] = lerpf(float(opt_a.get(k, DEFAULT_OPTICS[k])), float(opt_b.get(k, DEFAULT_OPTICS[k])), u)

	return {
		"pos": cam_pos,
		"look": cam_look,
		"fov": lerpf(float(ka["fov"]), float(kb["fov"]), u),
		"hour": lerpf(float(ka["hour"]), float(kb["hour"]), u),
		"wet": lerpf(float(ka["wet"]), float(kb["wet"]), u),
		"optics": blended_optics,
	}
