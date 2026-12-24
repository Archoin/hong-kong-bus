class_name BusStopVisual
extends Node3D

var stop_id := 0
var sign_label: Label3D
var people := Node3D.new()
var last_count := -1
var last_queue_key := ""
var halo: MeshInstance3D
var booking_marker: Label3D
var cinematic_clean := false
const D = preload("res://scripts/district.gd")

func _ready():
	add_child(people)
	var cylinder := CylinderMesh.new()
	cylinder.top_radius = 4.2
	cylinder.bottom_radius = 4.2
	cylinder.height = .04
	cylinder.radial_segments = 48
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(D.STOP_COLORS[stop_id],.24)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cylinder.material = mat
	halo = MeshInstance3D.new()
	halo.mesh = cylinder
	halo.position.y = .16
	add_child(halo)
	sign_label = Label3D.new()
	sign_label.position.y = 5.3
	sign_label.font_size = 40
	sign_label.pixel_size = .013
	sign_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	sign_label.modulate = D.STOP_COLORS[stop_id]
	sign_label.outline_modulate = Color("18333c")
	sign_label.outline_size = 8
	add_child(sign_label)
	booking_marker=Label3D.new()
	booking_marker.position=D.stop_curb_position(stop_id)-D.STOP_POS[stop_id]+Vector3(0,2.5,0)
	booking_marker.text=""
	booking_marker.font_size=28
	booking_marker.pixel_size=.012
	booking_marker.billboard=BaseMaterial3D.BILLBOARD_ENABLED
	booking_marker.modulate=Color("f4bd59")
	booking_marker.outline_size=7
	booking_marker.outline_modulate=Color("18333c")
	booking_marker.visibility_range_end=85
	add_child(booking_marker)

func update_display(count: int, drop: int, selected: bool, queue: Array = []):
	sign_label.text = "%d  %s\n%d waiting%s" % [stop_id+1,D.STOP_SHORT[stop_id],count,"  /  %d DROP OFF"%drop if drop>0 else ""]
	var reserved := 0
	for rider in queue:
		if rider.get("reserved_for",-1)==0: reserved+=1
	booking_marker.text="★ YOUR BOOKING ×%d"%reserved if reserved>0 else ""
	if cinematic_clean:
		sign_label.visible = false
		booking_marker.visible = false
	halo.scale = Vector3.ONE*(1.15 if selected else 1.0)
	var queue_key := str(count)
	for rider in queue.slice(0,24): queue_key += ":%s:%s"%[rider.id,rider.get("reserved_for",-1)]
	if queue_key == last_queue_key: return
	last_queue_key = queue_key
	last_count = count
	# Riders who were already here keep their figure; the others leave.
	var here := {}
	for child in people.get_children(): here[child.get_meta("rider")] = child
	var tangent: Vector3 = D.stop_tangent(stop_id)
	var outward := Vector3.UP.cross(tangent)
	var base: Vector3 = D.stop_curb_position(stop_id)-D.STOP_POS[stop_id]
	for i in mini(count,24):
		var kind: String = queue[i].get("kind","regular") if i<queue.size() else "regular"
		var id: int = queue[i].id if i<queue.size() else i
		var p: Person = here.get(id)
		if p == null:
			p = Person.make(id,kind)
			p.set_meta("rider",id)
			people.add_child(p)
		here.erase(id)
		people.move_child(p,i)
		# Room for the big heads. A little unevenness, always the same for the same rider.
		p.position = base + tangent*((i%8)*.86-3.0+(id%5-2)*.03) + outward*(floori(i/8.0)*.9+(id%3-1)*.05)
		var world := position+p.position
		p.position.y = D.road_height(world)-position.y+.18
		p.face(-outward) # towards the road
		p.rotation.y += deg_to_rad(id*37%50-25)
	for left in here.values():
		people.remove_child(left)
		left.queue_free()
