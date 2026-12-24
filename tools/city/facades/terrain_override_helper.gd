extends RefCounted
# Names of the 100 m ground tiles (assets/city/ground, put in the scene by scripts/city_ground.gd).
# Until 2026-12-23 this file also laid the new tiles over the old land for previews; the old land is gone.
const GROUND_DIR := "res://assets/city/ground"

static func tile_ij(block_name: String) -> Vector2i:
	var parts := block_name.split("_")  # block, i, j (i or j may be negative: "block_-1_1")
	if parts.size() != 3:
		return Vector2i(2147483647, 2147483647)
	return Vector2i(int(parts[1]), int(parts[2]))
