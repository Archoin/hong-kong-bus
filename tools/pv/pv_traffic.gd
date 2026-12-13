extends Node3D
# Supporting vehicles on surveyed carriageways. Scrub by time, independent of
# the display refresh rate. The gameplay traffic and collision layers stay untouched.
const DistrictData = preload("res://scripts/district.gd")
const FLEET = preload("res://assets/city/roads/traffic.glb")
const CORRIDORS := {
	"pier_in": [25156733, 248056219, 768260109, 246516465],
	"pier_out": [174870800],
	"central_in": [495232287, 1117142318, 494702729, 494492238, 494229090,
			1117142323, 1117142315, 247788933, 247207618, 1117142314, 248048505],
	"central_out": [1117142321, 248049344, 451898544, 1117142320, 723231747,
			1117142319, 995099206, 88695247, 995099205, 248049699, 995099204, 995099202],
}
# Hull half-extents include the door mirrors.
const SIZE := {"Taxi": Vector2(1.09,2.40), "Deck": Vector2(1.55,5.8), "Van": Vector2(1.14,2.62)}
var cast: Array[Dictionary] = []
var paths := {}
var templates: Node3D

func _ready():
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	templates = FLEET.instantiate()
	templates.visible = false
	add_child(templates)
	var ways := {}
	for edge in DistrictData.road_segments():
		var key := int(edge.osm_id)
		if not ways.has(key):
			ways[key] = []
		ways[key].append(edge)
	for corridor in CORRIDORS:
		var curve := Curve3D.new()
		for way in CORRIDORS[corridor]:
			for edge in ways[way]:
				if curve.point_count == 0:
					curve.add_point(edge.a)
				elif curve.get_point_position(curve.point_count-1).distance_to(edge.a) > .2:
					push_error("Non-contiguous traffic path %s at %s" % [corridor,way])
				curve.add_point(edge.b)
		paths[corridor] = curve

func reset(entries: Array):
	for actor in cast:
		actor.node.visible = false
		actor.node.queue_free()
	cast.clear()
	for item in entries:
		var model: Node3D = templates.find_child(item[0], true, false).duplicate()
		model.name = "%s_%s_%d" % [item[0], item[1], cast.size()]
		add_child(model)
		var curve: Curve3D = paths[item[1]]
		cast.append({"node": model, "size": SIZE[item[0]], "curve": curve,
			"start": float(item[2]), "speed": float(item[3]), "lane": float(item[4])})
	seek(0.)

func seek(t: float):
	for actor in cast:
		var curve: Curve3D = actor.curve
		var s: float = actor.start + actor.speed*t
		actor.station = s
		var length := curve.get_baked_length()
		var dir := (curve.sample_baked(minf(length,s+2.8)) - curve.sample_baked(maxf(0,s-2.8))).normalized()
		var p: Vector3 = curve.sample_baked(s) + Vector3.UP.cross(dir).normalized()*actor.lane
		p.y = DistrictData.road_height(p) + .075
		actor.node.position = p
		actor.node.look_at(p + dir, Vector3.UP)

func check(bus: Node3D, camera: Vector3, space: PhysicsDirectSpaceState3D) -> String:
	for i in cast.size():
		var actor := cast[i]
		var node: Node3D = actor.node
		var half: Vector2 = actor.size
		var local := node.to_local(camera)
		if absf(local.x)<half.x+.2 and absf(local.z)<half.y+.2 and local.y<4.7:
			return "camera in " + node.name
		if overlaps(node, half, bus, Vector2(1.25,3.05)):
			return "bus vs " + node.name
		for j in i:
			if overlaps(node, half, cast[j].node, cast[j].size):
				return "traffic vs " + node.name
		var q := PhysicsShapeQueryParameters3D.new()
		var hull := BoxShape3D.new()
		var height := 4.4 if half.y > 5 else 2.1 if half.y > 2.5 else 1.7
		hull.size = Vector3(half.x*2,height-.45,half.y*2)
		q.shape = hull
		q.collision_mask = 1
		q.transform = Transform3D(node.basis, node.position + Vector3.UP*(height+.45)*.5)
		for hit in space.intersect_shape(q, 4):
			var id := str(hit.collider.name)
			if not id.begins_with("Surface_") and not id.contains("Road"):
				return "wall vs " + node.name
		var s: float = actor.station
		if s < half.y or s > actor.curve.get_baked_length()-half.y:
			return "path outside road"
	return ""

static func overlaps(a: Node3D, ah: Vector2, b: Node3D, bh: Vector2) -> bool:
	var delta := a.global_position - b.global_position
	if absf(delta.y)>4.5 or delta.length_squared()>196: return false
	for axis: Vector3 in [a.basis.x, a.basis.z, b.basis.x, b.basis.z]:
		var extent := ah.x*absf(axis.dot(a.basis.x)) + ah.y*absf(axis.dot(a.basis.z))
		extent += bh.x*absf(axis.dot(b.basis.x)) + bh.y*absf(axis.dot(b.basis.z))
		if absf(delta.dot(axis)) > extent: return false
	return true
