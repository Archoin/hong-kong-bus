extends SceneTree
const D = preload("res://scripts/district.gd")
func _initialize():
	var rows: Array = []
	for z in range(-412, 413, 2):
		var row: Array = []
		for x in range(-700, 701, 2): row.append(D.road_height(Vector3(x,0,z)))
		rows.append(row)
	var file := FileAccess.open("res://assets/map_data/height_grid.json",FileAccess.WRITE)
	file.store_string(JSON.stringify({"origin":[-700,-412],"step":2,"heights":rows}))
	quit()
