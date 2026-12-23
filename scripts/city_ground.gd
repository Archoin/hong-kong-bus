extends Node3D
# The city's ground: land, roads, pavements, kerbs, stairs, retaining walls and yellow lines, as surveyed 100 m tiles
# (assets/city/ground/, built by tools/city/build_ground.py), with the collision tools/build_city.gd made from the
# same heights. scenes/district.tscn holds one of these; everything appears when it enters the tree.
# Materials are plain colours by surface name, no scanned textures and no aerial photos. scripts/render_modes.gd swaps
# in its own version of the same names (rain, night) for the realistic look.
const DIR := "res://assets/city/ground"
const TILE := 100.0
const CELL := 0.5
# name in the tile files -> colour, roughness (docs/GROUND_MATERIALS.md)
const SURFACES := {
	"cw_asphalt": [Color("4a4d50"), 0.92],
	"fw_clay_brick": [Color("9c6a5b"), 0.9],
	"fw_stone_slab": [Color("9e9c97"), 0.9],
	"fw_concrete": [Color("a19f9a"), 0.9],
	"lane_concrete": [Color("a19f9a"), 0.9],
	"plaza_concrete": [Color("a19f9a"), 0.9],
	"stairs_granite": [Color("aba9a4"), 0.85],
	"riser_shadow": [Color("8a8782"), 0.9],
	"kerb_granite": [Color("b9b6af"), 0.8],
	"retaining_concrete": [Color("9b9993"), 0.9],
	"wall_stained": [Color("8f8c85"), 0.92],
	"wall_coping": [Color("a5a29a"), 0.85],
	"rail_galvanised": [Color("8d9496"), 0.45],
	"survey_ground": [Color("8b8a80"), 0.95],
	"YellowPaint": [Color("d9a92c"), 0.75],
	"WhitePaint": [Color("dcdcd8"), 0.75],
}
# Which of them pbr_surface.gdshader draws with a pattern: 1 road, 2 pavement, 8 land and hillside.
const PATTERNS := {"cw_asphalt": 1, "fw_clay_brick": 2, "fw_stone_slab": 2, "fw_concrete": 2, "survey_ground": 8}
# Not static: a material that outlives the renderer hangs Godot on exit. Tiles load one after another for the same
# reason: creating their materials on several threads at once corrupted the renderer's list of them.
var _materials := {}

func material(key: String) -> Material:
	if not _materials.has(key):
		var spec: Array = SURFACES.get(key, SURFACES["survey_ground"])
		if not SURFACES.has(key): push_warning("Ground surface without a colour: "+key)
		var m := StandardMaterial3D.new()
		m.resource_name = key
		m.albedo_color = spec[0]
		m.roughness = spec[1]
		if key == "rail_galvanised": m.metallic = 0.6
		_materials[key] = m
	return _materials[key]

func _ready():
	var index: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(DIR+"/index.json"))
	# PV and traffic checks read this name: a surface to stand on, not something to bump into.
	var floor_body := StaticBody3D.new()
	floor_body.name = "Surface_Ground"
	add_child(floor_body)
	var rail_body := StaticBody3D.new()
	rail_body.name = "StreetRailings"
	add_child(rail_body)
	for row in index.tiles:
		var tile := String(row.name)
		var holder := Node3D.new()
		holder.name = "Ground_"+tile
		add_child(holder)
		_add_meshes(holder, "%s/%s.glb"%[DIR,tile], row)
		if row.get("paint",false): _add_meshes(holder, "%s/paint/%s_paint.glb"%[DIR,tile], row)
		var field := CollisionShape3D.new()
		field.name = tile
		field.shape = load("%s/collision/%s.res"%[DIR,tile])
		field.scale = Vector3(CELL,CELL,CELL)
		field.position = Vector3(float(row.origin[0])+TILE*.5,0,float(row.origin[1])+TILE*.5)
		floor_body.add_child(field)
		if row.get("rails",false):
			var rails := CollisionShape3D.new()
			rails.name = tile
			rails.shape = load("%s/collision/%s_rails.res"%[DIR,tile])
			rail_body.add_child(rails)

# Plain MeshInstance3D nodes sharing the imported meshes, with our materials by surface name.
func _add_meshes(holder: Node3D, path: String, row: Dictionary):
	var scene: Node = (load(path) as PackedScene).instantiate()
	for source in scene.find_children("*","MeshInstance3D",true,false):
		var node := MeshInstance3D.new()
		node.name = source.name
		node.mesh = source.mesh
		if row.get("ramp",false) and not path.ends_with("_paint.glb"):
			# An underpass ramp is cut out of this tile (tools/build_city.gd).
			var trimmed := "%s/ramps/%s_%s.res"%[DIR,row.name,source.name]
			if not ResourceLoader.exists(trimmed):
				node.free()
				continue
			node.mesh = load(trimmed)
		node.set_meta("ground_surface",true)
		for i in node.mesh.get_surface_count():
			var own: Material = node.mesh.surface_get_material(i)
			node.set_surface_override_material(i,material(own.resource_name if own else "survey_ground"))
		if String(source.name) != "Roads": node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		holder.add_child(node)
	scene.free()
