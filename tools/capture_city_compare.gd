extends SceneTree
func _initialize():call_deferred("capture")
func capture():
	root.add_child(preload("res://scripts/city_review.gd").new())
