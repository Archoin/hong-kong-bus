extends SceneTree
# Bakes the people into the game: assets/people/people.res (models with lighter versions for distance, and the tables to pick from) and person.gdshader.
# Run kinds.py and hair.py first. Then, from the repository root:
#   Godot --headless --path . --script tools/city/people/export_game.gd
const People = preload("people.gd")
const HEAD := .27      # hair is modelled around a ball of radius 1; baked at about life size, so that the engine picks the lighter version at the right distance

func light(d: Dictionary, size := 1.0) -> ArrayMesh:
	var a: Array = People.mesh_of(d).surface_get_arrays(0)
	if size != 1.0:
		var v: PackedVector3Array = a[Mesh.ARRAY_VERTEX]
		for i in v.size(): v[i] *= size
		a[Mesh.ARRAY_VERTEX] = v
	var m := ImporterMesh.new()
	m.add_surface(Mesh.PRIMITIVE_TRIANGLES, a)
	m.generate_lods(60, 25, [])
	print("  %d triangles, lighter versions %s" % [a[Mesh.ARRAY_INDEX].size() / 3, range(m.get_surface_lod_count(0)).map(func(i): return m.get_surface_lod_indices(0, i).size() / 3)])
	var out: ArrayMesh = m.get_mesh()
	# the shader changes the shape and lifts the hair onto the head, so tell the engine where it really is
	out.custom_aabb = (out.get_aabb() if size == 1.0 else AABB()).merge(AABB(Vector3(-.6, 0, -.6), Vector3(1.2, 2.2, 1.2))).grow(.1)
	return out

func brighter(c: Color, lift: float) -> Color:
	# the same step for everybody, in the way eyes see lightness (owner's choice: "much brighter")
	var g := c.srgb_to_linear()
	var y := .2126 * g.r + .7152 * g.g + .0722 * g.b
	var k := pow((116 * pow(y, 1.0 / 3) - 16 + lift + 16) / 116, 3) / y
	return Color(g.r * k, g.g * k, g.b * k).linear_to_srgb()

func _initialize():
	var here: String = get_script().resource_path.get_base_dir()
	var read := func(p: String): return JSON.parse_string(FileAccess.get_file_as_string(p))
	var kinds: Dictionary = read.call("res://captures/people/kinds.json")
	var hair: Dictionary = read.call("res://captures/people/hair.json")
	var sets: Dictionary = read.call(here.path_join("hair_sets.json"))
	var tones: Dictionary = read.call(here.path_join("skin_tones.json"))
	var out := Resource.new()
	var bodies := {}
	for w in kinds.kinds:
		print(w)
		bodies[w] = light(kinds.kinds[w])
	var tops := {}
	for s in hair:
		print(s)
		tops[s] = [light(hair[s].full, HEAD), light(hair[s].hat, HEAD)]
	var skin := []
	for row in tones.tables.route: skin.append([row.share, row.hex.map(func(h): return brighter(Color(h), tones.lift))])
	var sizes := {}
	for w in kinds.body: sizes[w] = Vector3(kinds.body[w][0], kinds.body[w][1], kinds.body[w][2])
	for pair in [["bodies", bodies], ["hair", tops], ["skin", skin], ["sizes", sizes], ["riders", kinds.riders], ["hats", kinds.hats], ["hair_of", kinds.hair], ["sets", sets.sets], ["men", sets.men], ["age", sets.age], ["dyes", sets.dyes], ["colours", sets.colours]]: out.set_meta(pair[0], pair[1])
	var l: Array = kinds.look
	var f := FileAccess.open("res://assets/people/person.gdshader", FileAccess.WRITE)
	f.store_string("""// Written by tools/city/people/export_game.gd. Change walk.glsl, cone.glsl or that script, then run it again.
shader_type spatial;
const vec4 LOOK = vec4(%.4f, %.4f, %.4f, %.4f);
const vec2 LOOK2 = vec2(%.4f, %.4f);
instance uniform vec3 u_body;
instance uniform vec3 u_skin;
instance uniform vec3 u_hair;
instance uniform float hop;      // how many hops this person has made: a whole number is feet on the ground
instance uniform float walking;  // 0 standing, 1 on the way
""" % [l[0], l[1], l[2], l[3], l[4], l[5]] + FileAccess.get_file_as_string(here.path_join("walk.glsl")) + FileAccess.get_file_as_string(here.path_join("cone.glsl")) + """
vec3 lin(vec3 c) { return mix(c / 12.92, pow((c + .055) / 1.055, vec3(2.4)), step(.04045, c)); }
varying flat vec3 paint;
void vertex() {
	float k = floor(COLOR.a * 255.0 + .5), mark = floor(k / 8.0), part = k - mark * 8.0;
	vec3 p = VERTEX, n = NORMAL;
	if (mark > 3.5) p *= u_body.z / %.4f;
	if (mark < 2.5 || mark > 3.5) {
		reshape(p, n, part, UV.x, u_body, LOOK, LOOK2);
		move_person(p, n, part, UV.x, hop, walking, 0.0);
	}
	VERTEX = p; NORMAL = n;
	paint = mark > .5 && mark < 1.5 ? u_skin : mark > 1.5 && mark < 2.5 ? mix(u_skin, vec3(.87, .36, .30), .34) : mark > 3.5 && mark < 4.5 ? u_hair * COLOR.rgb : COLOR.rgb;
}
void fragment() { ALBEDO = lin(paint); ROUGHNESS = .42; SPECULAR = .5; }
""" % HEAD)
	f.close()
	var e := ResourceSaver.save(out, "res://assets/people/people.res", ResourceSaver.FLAG_COMPRESS)
	print("PEOPLE_EXPORTED ", error_string(e), " %.1f MB" % (FileAccess.get_file_as_bytes("res://assets/people/people.res").size() / 1e6))
	quit(0 if e == OK else 1)
