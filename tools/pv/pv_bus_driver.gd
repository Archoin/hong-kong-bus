class_name PvBusDriver
extends RefCounted

# Deterministic, road-graph-anchored bus choreographer for repeatable PV renders.
# Resolves semantic waypoints (stop names, street names, or snapped XZ points)
# through District.lane_route() / District.route() so routes auto-adapt when
# streets or terrain elevations are updated.

const D = preload("res://scripts/district.gd")
const SAMPLE_HZ := 120.0
const SAMPLE_DT := 1.0 / SAMPLE_HZ

var route_points: Array[Vector3] = []
var stations: Array[float] = []
var total_length := 0.0
var allow_underpass := false

# Pre-integrated 120 Hz kinematic tables
var s_table: PackedFloat32Array = PackedFloat32Array()
var v_table: PackedFloat32Array = PackedFloat32Array()
var brake_table: PackedByteArray = PackedByteArray()
var door_table: PackedByteArray = PackedByteArray()
var scheduled_events: Array[Dictionary] = []

var _smooth_heading := 0.0
var _heading_init := false
var _last_roll := 0.0
var _last_pitch := 0.0
var _last_v := 0.0

static func find_stop_index(stop_name: String) -> int:
	var target := stop_name.strip_edges().to_lower()
	for i in D.STOP_NAMES.size():
		if str(D.STOP_NAMES[i]).to_lower() == target:
			return i
	for i in D.STOP_NAMES.size():
		if target in str(D.STOP_NAMES[i]).to_lower():
			return i
	for i in D.STOP_SHORT.size():
		if str(D.STOP_SHORT[i]).to_lower() == target:
			return i
	push_warning("PvBusDriver: stop not found: " + stop_name)
	return -1

static func resolve_street_point(street_name: String, near_xz: Vector2) -> Vector3:
	var best := Vector3.ZERO
	var best_dist := INF
	var want := street_name.strip_edges().to_lower()
	# Exact match pass
	for edge in D.road_segments():
		if str(edge.name).to_lower() != want:
			continue
		var a: Vector3 = edge.a
		var b: Vector3 = edge.b
		var ab := Vector2(b.x - a.x, b.z - a.z)
		var t := clampf((near_xz - Vector2(a.x, a.z)).dot(ab) / maxf(ab.length_squared(), 0.001), 0.0, 1.0)
		var p := a.lerp(b, t)
		var d := Vector2(p.x, p.z).distance_to(near_xz)
		if d < best_dist:
			best_dist = d
			best = p
	if best_dist < INF:
		return best
	# Substring fallback
	for edge in D.road_segments():
		if want in str(edge.name).to_lower():
			var a: Vector3 = edge.a
			var b: Vector3 = edge.b
			var p := a.lerp(b, 0.5)
			var d := Vector2(p.x, p.z).distance_to(near_xz)
			if d < best_dist:
				best_dist = d
				best = p
	if best_dist < INF:
		return best
	push_warning("PvBusDriver: street not found: " + street_name + ", falling back to nearest road")
	return D.nearest_road(Vector3(near_xz.x, 0.0, near_xz.y))

static func resolve_waypoint(spec: Dictionary) -> Vector3:
	if spec.has("stop"):
		var idx := find_stop_index(str(spec["stop"]))
		if idx >= 0:
			var p: Vector3 = D.STOP_POS[idx]
			if spec.has("along_m"):
				p += D.stop_tangent(idx).normalized() * float(spec["along_m"])
				p.y = D.road_height(p)
			return p
	if spec.has("stop_index"):
		var idx := clampi(int(spec["stop_index"]), 0, D.STOP_POS.size() - 1)
		return D.STOP_POS[idx]
	if spec.has("street"):
		var near_arr: Array = spec.get("near", [0.0, 0.0])
		return resolve_street_point(str(spec["street"]), Vector2(float(near_arr[0]), float(near_arr[1])))
	if spec.has("pos"):
		var arr: Array = spec["pos"]
		var raw := Vector3(float(arr[0]), 0.0, float(arr[1]))
		if bool(spec.get("exact", false)):
			raw.y = D.road_height(raw)
			return raw
		return D.nearest_road(raw)
	return D.SPAWN_POSITION

func setup(route_cfg: Dictionary, duration: float) -> bool:
	route_points.clear()
	stations.clear()
	scheduled_events.clear()
	_heading_init = false
	_last_roll = 0.0
	_last_pitch = 0.0
	_last_v = 0.0

	allow_underpass = bool(route_cfg.get("allow_underpass", false))
	var lane_offset := float(route_cfg.get("lane_offset", 2.0))
	var raw_wps: Array = route_cfg.get("waypoints", [])
	if raw_wps.size() < 2:
		push_error("PvBusDriver: route requires at least 2 waypoints")
		return false

	var resolved: Array[Vector3] = []
	for wp in raw_wps:
		resolved.append(resolve_waypoint(wp))

	var stitched: Array[Vector3] = []
	var direct_spline := bool(route_cfg.get("direct_spline", false))
	if direct_spline:
		stitched = resolved.duplicate()
	else:
		for i in resolved.size() - 1:
			var seg: Array[Vector3]
			if allow_underpass:
				seg = _underpass_safe_lane_route(resolved[i], resolved[i + 1], lane_offset)
			else:
				seg = D.lane_route(resolved[i], resolved[i + 1], lane_offset)
			for p in seg:
				if stitched.is_empty() or stitched[-1].distance_to(p) > 0.6:
					stitched.append(p)

	if stitched.size() < 2:
		push_error("PvBusDriver: stitched route has fewer than 2 points")
		return false

	# Smooth sharp road-graph corners via Chaikin subdivision while keeping endpoints fixed.
	var smooth_passes := int(route_cfg.get("smooth_passes", 2))
	var pts := stitched
	for _pass in smooth_passes:
		pts = _chaikin_smooth(pts)

	# Resample to uniform ~1.5m spacing for stable curvature and elevation queries.
	route_points = _resample_uniform(pts, 1.5)
	_reproject_heights(route_points)

	stations.append(0.0)
	for i in range(1, route_points.size()):
		stations.append(stations[-1] + route_points[i - 1].distance_to(route_points[i]))
	total_length = stations[-1]

	_build_kinematic_schedule(route_cfg, duration)
	return true

func _underpass_safe_lane_route(from: Vector3, to: Vector3, offset: float) -> Array[Vector3]:
	var path: Array[Vector3] = D.route(from, to)
	var result: Array[Vector3] = []
	for i in path.size():
		var pt := path[i]
		var surface_y := D.road_height(pt)
		var in_underpass := pt.y < surface_y - 1.5
		if i == path.size() - 1:
			result.append(to)
			continue
		var before: Vector3 = from if i == 0 else path[i - 1]
		var incoming := pt - before
		var outgoing := path[i + 1] - pt
		incoming.y = 0.0
		outgoing.y = 0.0
		if incoming.length() < 0.1:
			incoming = outgoing
		if outgoing.length() < 0.1:
			outgoing = incoming
		if incoming.length() < 0.1:
			result.append(pt)
			continue
		var left := Vector3.UP.cross(incoming.normalized())
		var next_left := Vector3.UP.cross(outgoing.normalized())
		var miter := (left + next_left)
		if miter.length() < 0.01:
			miter = left
		else:
			miter = miter.normalized()
		var local_off := offset * (0.55 if in_underpass else 1.0)
		var p := pt + miter * minf(local_off / maxf(0.6, miter.dot(left)), local_off * 1.4)
		p.y = pt.y if in_underpass else D.road_height(p)
		result.append(p)
	return result

func _chaikin_smooth(pts: Array[Vector3]) -> Array[Vector3]:
	if pts.size() < 3:
		return pts
	var out: Array[Vector3] = [pts[0]]
	for i in range(0, pts.size() - 1):
		var a := pts[i]
		var b := pts[i + 1]
		if i > 0:
			out.append(a.lerp(b, 0.25))
		if i < pts.size() - 2:
			out.append(a.lerp(b, 0.75))
	out.append(pts[-1])
	return out

func _resample_uniform(pts: Array[Vector3], step_m: float) -> Array[Vector3]:
	var cum: Array[float] = [0.0]
	for i in range(1, pts.size()):
		cum.append(cum[-1] + pts[i - 1].distance_to(pts[i]))
	var length := cum[-1]
	var n := maxi(2, int(ceilf(length / step_m)))
	var out: Array[Vector3] = []
	var k := 0
	for i in n + 1:
		var target := length * float(i) / float(n)
		while k < cum.size() - 2 and cum[k + 1] < target:
			k += 1
		var span := maxf(cum[k + 1] - cum[k], 0.0001)
		var f := clampf((target - cum[k]) / span, 0.0, 1.0)
		out.append(pts[k].lerp(pts[k + 1], f))
	return out

func _reproject_heights(pts: Array[Vector3]):
	for i in pts.size():
		var surface_y := D.road_height(pts[i])
		if allow_underpass and pts[i].y < surface_y - 1.5:
			continue
		pts[i].y = surface_y

func nearest_s_to(world_pos: Vector3) -> float:
	var best_s := 0.0
	var best_d := INF
	for i in route_points.size():
		var d := Vector2(route_points[i].x - world_pos.x, route_points[i].z - world_pos.z).length_squared()
		if d < best_d:
			best_d = d
			best_s = stations[i]
	return best_s

func sample_position(s: float) -> Vector3:
	if route_points.is_empty():
		return Vector3.ZERO
	s = clampf(s, 0.0, total_length)
	var lo := 0
	var hi := stations.size() - 1
	while hi - lo > 1:
		var mid := (lo + hi) >> 1
		if stations[mid] <= s:
			lo = mid
		else:
			hi = mid
	var span := maxf(stations[hi] - stations[lo], 0.0001)
	var frac := clampf((s - stations[lo]) / span, 0.0, 1.0)
	var p := route_points[lo].lerp(route_points[hi], frac)
	var surf_y := D.road_height(p)
	if not (allow_underpass and p.y < surf_y - 1.5):
		p.y = surf_y
	return p

func sample_tangent(s: float) -> Vector3:
	var s0 := clampf(s - 1.5, 0.0, total_length)
	var s1 := clampf(s + 1.5, 0.0, total_length)
	if absf(s1 - s0) < 0.05:
		return Vector3.FORWARD
	var d := sample_position(s1) - sample_position(s0)
	d.y = 0.0
	return d.normalized() if d.length_squared() > 0.0001 else Vector3.FORWARD

func sample_curvature(s: float) -> float:
	var t0 := sample_tangent(s - 4.0)
	var t1 := sample_tangent(s + 4.0)
	var angle := t0.signed_angle_to(t1, Vector3.UP)
	return angle / 8.0

func _build_kinematic_schedule(route_cfg: Dictionary, duration: float):
	var steps := int(ceilf(duration * SAMPLE_HZ)) + 2
	s_table.resize(steps)
	v_table.resize(steps)
	brake_table.resize(steps)
	door_table.resize(steps)

	var cruise := float(route_cfg.get("cruise_speed", 11.0))
	var corner_min := float(route_cfg.get("corner_min_speed", 6.0))
	var accel := float(route_cfg.get("accel", 4.5))
	var decel := float(route_cfg.get("decel", 5.5))
	var s := float(route_cfg.get("start_s", 0.0))
	var v := float(route_cfg.get("start_speed", cruise))

	# Resolve stop stations along the route
	var stop_defs: Array[Dictionary] = []
	for st in route_cfg.get("stops", []):
		var stop_s := 0.0
		var stop_idx := -1
		if st.has("stop"):
			stop_idx = find_stop_index(str(st["stop"]))
			if stop_idx >= 0:
				stop_s = nearest_s_to(D.STOP_POS[stop_idx]) + float(st.get("s_offset", 0.0))
		elif st.has("s"):
			stop_s = float(st["s"])
		stop_defs.append({
			"s": clampf(stop_s, 1.0, maxf(1.0, total_length - 1.0)),
			"stop_idx": stop_idx,
			"dwell": float(st.get("dwell", 5.0)),
			"alight": int(st.get("alight", 3)),
			"board": int(st.get("board", 4)),
			"done": false,
		})
	stop_defs.sort_custom(func(a, b): return a.s < b.s)

	var active_stop_idx := -1
	var dwell_elapsed := 0.0
	var next_stop_i := 0
	var events_fired_for_stop := false

	for step in steps:
		var t := float(step) * SAMPLE_DT
		var braking := false
		var door_open := false

		if active_stop_idx >= 0:
			var st: Dictionary = stop_defs[active_stop_idx]
			v = 0.0
			braking = true
			dwell_elapsed += SAMPLE_DT
			door_open = dwell_elapsed >= 0.35 and dwell_elapsed <= (st.dwell - 0.55)
			if not events_fired_for_stop:
				events_fired_for_stop = true
				scheduled_events.append({"t": t + 0.35, "kind": "door_open", "stop_idx": st.stop_idx})
				var ev_t := t + 0.75
				for a_i in st.alight:
					scheduled_events.append({"t": ev_t, "kind": "alight", "stop_idx": st.stop_idx, "index": a_i})
					ev_t += 0.45
				ev_t += 0.25
				for b_i in st.board:
					scheduled_events.append({"t": ev_t, "kind": "board", "stop_idx": st.stop_idx, "index": b_i})
					ev_t += 0.45
				scheduled_events.append({"t": t + st.dwell - 0.55, "kind": "door_close", "stop_idx": st.stop_idx})
			if dwell_elapsed >= st.dwell:
				st.done = true
				active_stop_idx = -1
				dwell_elapsed = 0.0
				events_fired_for_stop = false
				next_stop_i += 1
		else:
			# Curvature speed moderation so turns look natural and unhurried
			var curv := absf(sample_curvature(s + 6.0))
			var target_v := lerpf(cruise, corner_min, clampf(curv * 14.0, 0.0, 1.0))

			# Check upcoming stop braking envelope
			if next_stop_i < stop_defs.size():
				var dist_to_stop: float = stop_defs[next_stop_i].s - s
				if dist_to_stop <= 0.18:
					s = stop_defs[next_stop_i].s
					v = 0.0
					braking = true
					active_stop_idx = next_stop_i
					dwell_elapsed = 0.0
					events_fired_for_stop = false
				else:
					var stop_v := sqrt(maxf(0.0, 2.0 * decel * dist_to_stop))
					if stop_v < target_v:
						target_v = stop_v
						braking = v > stop_v - 0.25

			if active_stop_idx < 0:
				if v < target_v:
					v = minf(target_v, v + accel * SAMPLE_DT)
				elif v > target_v:
					v = maxf(target_v, v - decel * SAMPLE_DT)
					if (v - target_v) > 0.15:
						braking = true
				s = minf(total_length, s + v * SAMPLE_DT)

		s_table[step] = s
		v_table[step] = v
		brake_table[step] = 1 if braking else 0
		door_table[step] = 1 if door_open else 0

func sample_state(t: float) -> Dictionary:
	var max_idx := s_table.size() - 1
	var f_idx := clampf(t * SAMPLE_HZ, 0.0, float(max_idx))
	var i0 := mini(max_idx, int(floorf(f_idx)))
	var i1 := mini(max_idx, i0 + 1)
	var frac := f_idx - float(i0)
	var s := lerpf(s_table[i0], s_table[i1], frac)
	var v := lerpf(v_table[i0], v_table[i1], frac)
	var pos := sample_position(s)
	var tangent := sample_tangent(s)
	return {
		"s": s,
		"v": v,
		"pos": pos,
		"tangent": tangent,
		"braking": brake_table[i0] == 1,
		"door_open": door_table[i0] == 1,
		"curvature": sample_curvature(s),
	}

func apply_to_bus(bus: Minibus, t: float, dt: float) -> Dictionary:
	var st := sample_state(t)
	var pos: Vector3 = st.pos
	var tangent: Vector3 = st.tangent
	var heading := atan2(-tangent.x, -tangent.z)
	if not _heading_init:
		_smooth_heading = heading
		_heading_init = true
	else:
		var diff := wrapf(heading - _smooth_heading, -PI, PI)
		_smooth_heading = wrapf(_smooth_heading + diff * (1.0 - exp(-dt * 8.0)), -PI, PI)

	bus.global_position = pos + Vector3(0.0, 0.04, 0.0)
	bus.rotation = Vector3(0.0, _smooth_heading, 0.0)
	bus.door_open = st.door_open

	# Compute terrain slope normal around the bus wheelbase
	var fwd := -bus.global_transform.basis.z
	var right := bus.global_transform.basis.x
	var surface_y := D.road_height(pos)
	var in_underpass := allow_underpass and pos.y < surface_y - 1.5
	var slope_pitch := 0.0
	var slope_roll := 0.0
	if in_underpass:
		var p_back := sample_position(st.s - 2.0)
		var p_fwd := sample_position(st.s + 2.0)
		slope_pitch = clampf(atan2(p_fwd.y - p_back.y, 4.0), -0.45, 0.45)
	else:
		var h_f := D.road_height(pos + fwd * 2.0)
		var h_b := D.road_height(pos - fwd * 2.0)
		var h_r := D.road_height(pos + right * 1.1)
		var h_l := D.road_height(pos - right * 1.1)
		slope_pitch = clampf(atan2(h_f - h_b, 4.0), -0.45, 0.45)
		slope_roll = clampf(-atan2(h_r - h_l, 2.2), -0.30, 0.30)

	# Visual suspension lean from lateral curvature and braking/acceleration
	var sv: float = float(st.v)
	var scurv: float = float(st.curvature)
	var long_accel: float = (sv - _last_v) / maxf(dt, 0.001)
	_last_v = sv
	var body_roll: float = clampf(-scurv * sv * sv * 0.0045, -0.09, 0.09)
	var body_pitch: float = clampf(-long_accel * 0.003, -0.04, 0.05)

	bus.speed = sv
	bus._last_braking = bool(st.braking) or sv < 0.35
	bus.door_slide = move_toward(bus.door_slide, 1.0 if bool(st.door_open) else 0.0, dt * 3.0)
	if bus.sliding_door:
		bus.sliding_door.position.z = -1.55 + bus.door_slide * 1.35
	if bus.brake_material:
		bus.brake_material.albedo_color = Color("ff674b") if bus._last_braking else Color("8f2828")

	var steer: float = clampf(scurv * 3.8, -0.55, 0.55)
	for wheel in bus.wheels:
		wheel.rotate_object_local(Vector3.UP, sv * dt / 0.54)
	for pivot in bus.front_wheel_pivots:
		pivot.rotation.y = lerpf(pivot.rotation.y, steer, 1.0 - exp(-dt * 10.0))

	if bus.visual:
		_last_pitch = lerpf(_last_pitch, slope_pitch + body_pitch, 1.0 - exp(-dt * 8.0))
		_last_roll = lerpf(_last_roll, slope_roll + body_roll, 1.0 - exp(-dt * 8.0))
		bus.visual.rotation.x = _last_pitch
		bus.visual.rotation.z = _last_roll
		bus.visual.position.y = sin(float(st.s) * 1.4) * 0.012 * clampf(sv / 10.0, 0.0, 1.0)

	st["heading"] = _smooth_heading
	st["forward"] = fwd
	st["right"] = right
	return st
