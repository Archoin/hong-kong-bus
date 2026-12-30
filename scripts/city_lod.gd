extends Node3D
# Levels of detail of one city block (tools/city/build_near.py): Near, Mid and Far. Far has no end, so the skyline stays.
# The block's plain shell is the same shape as Far and stays hidden. Exactly one level shows at any distance: all get the same box,
# because the engine measures to the middle of it, and no margin, because a margin can leave a moment with none of them.
const NEAR_END := 180.0     # m from the middle of the block, which is up to 70 m from its corners
const MID_END := 420.0

func _ready():
	var levels: Array[MeshInstance3D] = []
	for part in ["Near", "Mid", "Far"]:
		levels.append(find_child(part, true, false) as MeshInstance3D)
	(get_parent().get_node("Shells") as MeshInstance3D).visible = false
	var box := levels[0].get_aabb()
	for mesh in levels: box = box.merge(mesh.get_aabb())
	for i in levels.size():
		levels[i].custom_aabb = box
		levels[i].visibility_range_begin = [0.0, NEAR_END, MID_END][i]
		levels[i].visibility_range_end = [NEAR_END, MID_END, 0.0][i]
	# Every shadow pass draws the mesh again, so near the player the lighter middle level casts the shadow.
	var shade := MeshInstance3D.new()
	shade.name = "Shade"
	shade.mesh = levels[1].mesh
	shade.custom_aabb = box
	shade.visibility_range_end = NEAR_END
	shade.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	levels[0].cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(shade)
	var block := String(get_parent().name)
	if ShopRooms.exists(block):
		var rooms := ShopRooms.new()
		rooms.setup(block, levels.slice(0, 2))
		add_child(rooms)
