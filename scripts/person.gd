class_name Person
extends Node3D
# One ball and cone person. The models and tables come from tools/city/people (see the skill hk-people); nothing about their look is set here.
# The front is -Z. The same id always gives the same person.

static var _data: Resource
static var _skin: ShaderMaterial
var who := ""
var hair := ""
var tone: Color
var _parts: Array[MeshInstance3D] = []

static func data() -> Resource:
	if _data == null:
		_data = load("res://assets/people/people.res")
		_skin = ShaderMaterial.new()
		_skin.shader = load("res://assets/people/person.gdshader")
	return _data

static func weighted(rng: RandomNumberGenerator, d: Dictionary) -> String:
	var total := 0.0
	for k in d: total += d[k]
	var r := rng.randf() * total
	for k in d:
		r -= d[k]
		if r < 0: return k
	return d.keys()[-1]

static func make(id: int, rider_kind := "regular") -> Person:
	var d := data()
	var rng := RandomNumberGenerator.new()
	rng.seed = hash([id, "person"])
	var p := Person.new()
	var riders: Dictionary = d.get_meta("riders")
	p.who = weighted(rng, riders.get(rider_kind, riders.regular))
	# skin does not depend on the kind of person: one row of the table by its share, then one of its three colours
	var r := rng.randf()
	var tones: Array = d.get_meta("skin")
	var row: Array = tones[-1]
	for t in tones:
		r -= t[0]
		if r < 0:
			row = t
			break
	p.tone = row[1][rng.randi() % 3]
	var groups: Array = d.get_meta("hair_of")[p.who]
	var group: String = groups[0] if groups.size() == 1 or rng.randf() * 100 < d.get_meta("men") else groups[1]
	p.hair = weighted(rng, d.get_meta("sets")[group])
	var dye := Color(d.get_meta("colours")[weighted(rng, d.get_meta("dyes")[d.get_meta("age")[group]])])
	var size: Vector3 = d.get_meta("sizes")[p.who]
	for mesh in [d.get_meta("bodies")[p.who], d.get_meta("hair")[p.hair][1 if p.who in d.get_meta("hats") else 0]]:
		var part := MeshInstance3D.new()
		part.mesh = mesh
		part.material_override = _skin
		part.rotation.y = PI # the models look along +Z
		part.visibility_range_end = 95
		p.add_child(part)
		p._parts.append(part)
		part.set_instance_shader_parameter("u_body", size)
		part.set_instance_shader_parameter("u_skin", Vector3(p.tone.r, p.tone.g, p.tone.b))
		part.set_instance_shader_parameter("u_hair", Vector3(dye.r, dye.g, dye.b))
	return p

static func ground(world: World3D, at: Vector3) -> float:
	# The height of the pavement itself. The terrain grid is often half a metre off beside a kerb, and several metres beside a retaining wall. NAN while the ground is not there yet.
	var h := preload("res://scripts/district.gd").road_height(at)
	var ray := PhysicsRayQueryParameters3D.create(Vector3(at.x,h+1.2,at.z),Vector3(at.x,h-6,at.z),1)
	var hit := world.direct_space_state.intersect_ray(ray)
	return hit.position.y if hit and hit.collider.name=="Surface_Ground" else NAN

func hop(count: float, moving := true):
	# count: how many hops so far. Whole numbers have the feet on the ground.
	for part in _parts:
		part.set_instance_shader_parameter("hop", count)
		part.set_instance_shader_parameter("walking", 1.0 if moving else 0.0)

func face(direction: Vector3):
	if direction.x * direction.x + direction.z * direction.z > .0004: rotation.y = atan2(-direction.x, -direction.z)
