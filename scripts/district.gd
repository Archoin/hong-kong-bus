extends RefCounted

# Real OSM street topology; see docs/MAP_DESIGN.md for projection and attribution.
const RACE_STOP_NAMES = ["Western Market", "Macau Ferry Terminal", "Waterfront Park", "Dried Seafood Street", "Bonham Strand", "Hollywood Road Park", "Cat Street / Lok Ku", "Man Mo Temple", "PMQ / Aberdeen St", "Central Market", "SoHo / Gage Street", "Sheung Wan Station"]
const RACE_STOP_SHORT = ["WESTERN", "FERRY", "WATERFRONT", "SEAFOOD", "BONHAM", "HOLLYWOOD", "CAT ST", "MAN MO", "PMQ", "CENTRAL", "SOHO", "MTR"]
const RACE_STOP_ZONES = ["market", "harbour", "harbour", "market", "market", "heritage", "heritage", "heritage", "creative", "business", "nightlife", "business"]
const RACE_STOP_POS = [Vector3(-173.08,3.314,-211.39),Vector3(-35.52,4.068,-221.94),Vector3(-572.87,4.094,-336.85),Vector3(-621.77,3.39,-216.23),Vector3(-244.05,6.025,-19.48),Vector3(-395.46,14.822,14.7),Vector3(-300.51,17.358,43.76),Vector3(-130.79,23.652,183.99),Vector3(131.54,35.327,302.64),Vector3(450.54,3.55,172.29),Vector3(278.66,9.411,186.78),Vector3(214.86,3.565,-20.58)]
const RACE_STOP_CURBS = [Vector3(-174.07,2.9,-207.72),Vector3(-33.66,4.171,-225.25),Vector3(-573.16,4.125,-344.99),Vector3(-622.13,3.425,-212.45),Vector3(-245.29,5.976,-15.89),Vector3(-393.12,14.856,11.71),Vector3(-298.51,17.618,40.53),Vector3(-128.94,23.549,180.68),Vector3(134.53,35.185,300.31),Vector3(447.54,3.529,174.62),Vector3(276.86,8.569,190.12),Vector3(211.8,3.55,-15.72)]
const RACE_STOP_TANGENTS = [Vector3(-0.96556,0,-0.26018),Vector3(0.87146,0,0.49047),Vector3(0.99937,0,-0.03558),Vector3(-0.99551,0,-0.09471),Vector3(-0.94483,0,-0.32756),Vector3(0.78801,0,0.61566),Vector3(0.85028,0,0.52633),Vector3(0.87253,0,0.48855),Vector3(0.61501,0,0.78852),Vector3(-0.61375,0,-0.7895),Vector3(-0.8798,0,-0.47533),Vector3(-0.84599,0,-0.53319)]
const RACE_STOP_COLORS = [Color("efb64b"),Color("5cd9dd"),Color("80c6ad"),Color("ea926d"),Color("e2b789"),Color("badd72"),Color("ed8fbd"),Color("d6da78"),Color("aa9fe3"),Color("ff9175"),Color("d98bcc"),Color("87b9e8")]
# Kennedy Town -> Wan Chai, the union of the surveyed Lands Department sheets.
const MAP_BOUNDS = Rect2(-2906,-475,5250,1800)
# Active stop set: the 12 race stops, or the larger free-roam set (use_stop_set).
static var STOP_NAMES: Array = RACE_STOP_NAMES.duplicate()
static var STOP_SHORT: Array = RACE_STOP_SHORT.duplicate()
static var STOP_ZONES: Array = RACE_STOP_ZONES.duplicate()
static var STOP_POS: Array = RACE_STOP_POS.duplicate()
static var STOP_CURBS: Array = RACE_STOP_CURBS.duplicate()
static var STOP_TANGENTS: Array = RACE_STOP_TANGENTS.duplicate()
static var STOP_COLORS: Array = RACE_STOP_COLORS.duplicate()
static var STOP_DISTRICTS: Array = []
static var roam_set := false
const SPAWN_POSITION = Vector3(-153.8577602511034,3.488,-205.85625248425907)
const SPAWN_HEADING = 1.3075915363005979

static var _data: Dictionary = {}
static var _segments: Array = []
static var _graph: AStar3D
static var _distance_cache: Dictionary = {}
static var _nudge := PackedByteArray()
static var _heights := PackedFloat32Array()
static var _grid: Dictionary = {}
const GRID_CELL := 40.0

static func use_stop_set(roam: bool):
	if roam == roam_set and not STOP_POS.is_empty(): return
	roam_set = roam
	_distance_cache.clear()
	if not roam:
		STOP_NAMES = RACE_STOP_NAMES.duplicate(); STOP_SHORT = RACE_STOP_SHORT.duplicate(); STOP_ZONES = RACE_STOP_ZONES.duplicate()
		STOP_POS = RACE_STOP_POS.duplicate(); STOP_CURBS = RACE_STOP_CURBS.duplicate(); STOP_TANGENTS = RACE_STOP_TANGENTS.duplicate()
		STOP_COLORS = RACE_STOP_COLORS.duplicate(); STOP_DISTRICTS = []
		return
	var rows: Array = map_data().get("roam_stops",[])
	STOP_NAMES = []; STOP_SHORT = []; STOP_ZONES = []; STOP_POS = []; STOP_CURBS = []; STOP_TANGENTS = []; STOP_COLORS = []; STOP_DISTRICTS = []
	for row in rows:
		STOP_NAMES.append(row.name); STOP_SHORT.append(row.short); STOP_ZONES.append(row.zone)
		STOP_POS.append(vector(row.position)); STOP_CURBS.append(vector(row.curb)); STOP_TANGENTS.append(vector(row.tangent))
		STOP_COLORS.append(Color(row.color)); STOP_DISTRICTS.append(row.get("district",""))

static func map_data() -> Dictionary:
	if _data.is_empty():
		_data = JSON.parse_string(FileAccess.get_file_as_string("res://assets/map_data/district.json"))
	return _data

static func vector(value: Array) -> Vector3:
	return Vector3(value[0],value[1],value[2])

static func road_segments() -> Array:
	if _segments.is_empty():
		for edge in map_data().edges:
			var segment: Dictionary = edge.duplicate()
			segment.a = vector(edge.a)
			segment.b = vector(edge.b)
			_segments.append(segment)
	return _segments

static func graph() -> AStar3D:
	if _graph == null:
		_graph = AStar3D.new()
		var nodes: Array = map_data().nodes
		for i in nodes.size(): _graph.add_point(i,vector(nodes[i]))
		for e in map_data().edges: _graph.connect_points(int(e.i),int(e.j),true)
	return _graph

static func _edge_grid() -> Dictionary:
	if _grid.is_empty():
		for edge in road_segments():
			var a: Vector3 = edge.a
			var b: Vector3 = edge.b
			for gx in range(floori(minf(a.x,b.x)/GRID_CELL),floori(maxf(a.x,b.x)/GRID_CELL)+1):
				for gz in range(floori(minf(a.z,b.z)/GRID_CELL),floori(maxf(a.z,b.z)/GRID_CELL)+1):
					var key := Vector2i(gx,gz)
					if not _grid.has(key): _grid[key] = []
					_grid[key].append(edge)
	return _grid

static func _closest(point: Vector3) -> Dictionary:
	var best: Dictionary = {}
	var distance := INF
	var grid := _edge_grid()
	var cx := floori(point.x/GRID_CELL)
	var cz := floori(point.z/GRID_CELL)
	var candidates: Array = []
	# Search growing rings of cells; one ring past the first hit is exact.
	for ring in 64:
		for gx in range(cx-ring,cx+ring+1):
			for gz in range(cz-ring,cz+ring+1):
				if maxi(absi(gx-cx),absi(gz-cz))!=ring: continue
				var cell: Array = grid.get(Vector2i(gx,gz),[])
				candidates.append_array(cell)
		if not candidates.is_empty() and ring*GRID_CELL>sqrt(_best_distance(point,candidates))+GRID_CELL: break
	# The Pedder Street Underpass runs under the streets: a point down in it
	# belongs to it, a point on the street above never does.
	var street: Dictionary = {}
	var street_distance := INF
	var under: Dictionary = {}
	var under_distance := INF
	for edge in candidates:
		var a: Vector3 = edge.a
		var b: Vector3 = edge.b
		var flat := Vector3(b.x-a.x,0,b.z-a.z)
		var t := clampf(Vector3(point.x-a.x,0,point.z-a.z).dot(flat)/maxf(flat.length_squared(),0.001),0,1)
		var p := a.lerp(b,t)
		var score := Vector2(point.x-p.x,point.z-p.z).length_squared()
		if edge.get("underpass",false):
			if score < under_distance and absf(point.y-p.y) < 3.0:
				under_distance = score
				under = {"edge":edge,"point":p}
		elif score < street_distance:
			street_distance = score
			street = {"edge":edge,"point":p}
	if not under.is_empty() and under_distance < 144.0 and point.y < road_height(point)-1.5: return under
	return street if not street.is_empty() else under

static func _best_distance(point: Vector3, edges: Array) -> float:
	var distance := INF
	for edge in edges:
		var a: Vector3 = edge.a
		var b: Vector3 = edge.b
		var flat := Vector3(b.x-a.x,0,b.z-a.z)
		var t := clampf(Vector3(point.x-a.x,0,point.z-a.z).dot(flat)/maxf(flat.length_squared(),0.001),0,1)
		var p := a.lerp(b,t)
		distance = minf(distance,Vector2(point.x-p.x,point.z-p.z).length_squared())
	return distance

# True when the point lies on any carriageway (within half its width plus margin).
static func on_carriageway(point: Vector3, margin: float = 0.0) -> bool:
	var grid := _edge_grid()
	var cx := floori(point.x/GRID_CELL)
	var cz := floori(point.z/GRID_CELL)
	for gx in range(cx-1,cx+2):
		for gz in range(cz-1,cz+2):
			for edge in grid.get(Vector2i(gx,gz),[]):
				var a: Vector3 = edge.a
				var b: Vector3 = edge.b
				var flat := Vector3(b.x-a.x,0,b.z-a.z)
				var t := clampf(Vector3(point.x-a.x,0,point.z-a.z).dot(flat)/maxf(flat.length_squared(),0.001),0,1)
				var p := a.lerp(b,t)
				if Vector2(point.x-p.x,point.z-p.z).length() < float(edge.width)*.5+margin: return true
	return false

static func nearest_road(point: Vector3) -> Vector3:
	return _closest(point).point

static func route(from: Vector3, to: Vector3) -> Array[Vector3]:
	var g := graph()
	var start := _closest(from)
	var finish := _closest(to)
	var n := g.get_point_count()
	g.add_point(n,start.point)
	g.add_point(n+1,finish.point)
	for k in ["i","j"]:
		g.connect_points(n,int(start.edge[k]),true)
		g.connect_points(n+1,int(finish.edge[k]),true)
	if start.edge.i == finish.edge.i and start.edge.j == finish.edge.j:
		g.connect_points(n,n+1,true)
	var path := g.get_point_path(n,n+1)
	g.remove_point(n)
	g.remove_point(n+1)
	var result: Array[Vector3] = []
	for p in path:
		if result.is_empty() or result[-1].distance_to(p)>0.3: result.append(p)
	if result.is_empty() or result[-1].distance_to(to)>0.3: result.append(to)
	return result

static func lane_route(from: Vector3, to: Vector3, offset: float = 2.6) -> Array[Vector3]:
	var path := route(from,to)
	var result: Array[Vector3] = []
	for i in path.size():
		if i == path.size()-1:
			result.append(to)
			continue
		var before: Vector3 = from if i==0 else path[i-1]
		var incoming := path[i]-before
		var outgoing := path[i+1]-path[i]
		incoming.y=0
		outgoing.y=0
		if incoming.length()<0.1: incoming=outgoing
		var left := Vector3.UP.cross(incoming.normalized())
		var next_left := Vector3.UP.cross(outgoing.normalized())
		var miter := (left+next_left).normalized()
		var lane_offset := minf(offset, float(_closest(path[i]).edge.width)*.5-1.55)
		var p := path[i]+miter*minf(lane_offset/maxf(0.6,miter.dot(left)),lane_offset*1.5)
		if not _closest(path[i]).edge.get("underpass",false): p=on_real_road(p)
		p.y=road_height(p)
		# Two points moved onto the road can end up in the wrong order: never step backwards.
		if i>0 and Vector2(p.x-result[-1].x,p.z-result[-1].z).dot(Vector2(incoming.x,incoming.z)+Vector2(outgoing.x,outgoing.z))<=0: continue
		_along_road(result,p)
		result.append(p)
	return result

# Between two lane points far apart, add those where the straight line would leave the real road.
static func _along_road(lane: Array[Vector3], to: Vector3) -> void:
	if lane.is_empty(): return
	var from: Vector3 = lane[-1]
	var parts := int(from.distance_to(to)/5.0)
	for n in range(1,parts):
		var p := from.lerp(to,float(n)/parts)
		if absf(p.y-road_height(p)) > 1.5: continue # the underpass, or a bridge
		var q := on_real_road(p)
		if Vector2(q.x-p.x,q.z-p.z).length() < .5: continue
		q.y = road_height(q)
		if (q-lane[-1]).dot(to-from) > 0 and (to-q).dot(to-from) > 0: lane.append(q)

# Many street lines run beside the surveyed road. This moves a point to the nearest place where a bus fits on it
# (tools/city/lane_nudge.py); points already there, or with no road close by, stay.
static func on_real_road(point: Vector3) -> Vector3:
	var terrain: Dictionary = map_data().terrain
	if _nudge.is_empty(): _nudge = FileAccess.get_file_as_bytes("res://assets/map_data/lane_nudge.bin")
	var step := float(terrain.step)
	var i := roundi((point.x-float(terrain.origin[0]))/step)
	var j := roundi((point.z-float(terrain.origin[1]))/step)
	if i < 0 or j < 0 or i >= int(terrain.nx) or j >= int(terrain.nz): return point
	var at := (j*int(terrain.nx)+i)*2
	var dx := _nudge.decode_s8(at)
	var dz := _nudge.decode_s8(at+1)
	if dx == 0 and dz == 0: return point
	return Vector3(float(terrain.origin[0])+i*step+dx/16.0,point.y,float(terrain.origin[1])+j*step+dz/16.0)

# Height of whatever is driven on at this point: the street, or the underpass
# floor when the point (with a real height) is down in the underpass.
static func drive_height(point: Vector3) -> float:
	var street := road_height(point)
	if point.y > street-1.5: return street
	var near := _closest(point)
	if near.is_empty() or not near.edge.get("underpass",false): return street
	return near.point.y

static func road_height(point: Vector3) -> float:
	# Surveyed bare-earth terrain (2 m grid, metres above Principal Datum).
	var terrain: Dictionary = map_data().terrain
	if _heights.is_empty():
		_heights = FileAccess.get_file_as_bytes(terrain.file).to_float32_array()
	var nx := int(terrain.nx)
	var nz := int(terrain.nz)
	var step := float(terrain.step)
	var u := clampf((point.x-float(terrain.origin[0]))/step,0,nx-1.00001)
	var v := clampf((point.z-float(terrain.origin[1]))/step,0,nz-1.00001)
	var i := int(u)
	var j := int(v)
	var h00 := _heights[j*nx+i]
	var h10 := _heights[j*nx+i+1]
	var h01 := _heights[(j+1)*nx+i]
	var h11 := _heights[(j+1)*nx+i+1]
	return lerpf(lerpf(h00,h10,u-i),lerpf(h01,h11,u-i),v-j)

static func water_level() -> float:
	return float(map_data().terrain.get("water_level",0.0))

static func stop_tangent(stop: int) -> Vector3:
	return STOP_TANGENTS[stop]

static func stop_curb_position(stop: int) -> Vector3:
	return STOP_CURBS[stop]

static func district_name_at(point: Vector3) -> String:
	if road_height(point) < water_level()+0.4 and point.z < 400: return "VICTORIA HARBOUR"
	var x := point.x
	if x < -2150: return "KENNEDY TOWN"
	if x < -1250: return "SHEK TONG TSUI" if point.z < 300 else "HKU / POK FU LAM ROAD"
	if x < -650: return "SAI YING PUN"
	if x < 300: return "SOHO / MID-LEVELS" if point.z > 125 and x > 0 else ("TAI PING SHAN" if point.z > 125 else "SHEUNG WAN")
	if x < 1150: return "CENTRAL" if point.z < 600 else "MID-LEVELS"
	if x < 1750: return "ADMIRALTY"
	return "WAN CHAI"

static func road_distance(a: Vector3,b: Vector3) -> float:
	var distance := 0.0
	var previous := a
	for point in route(a,b):
		distance += previous.distance_to(point)
		previous=point
	return distance

static func stop_distance(a: int,b: int) -> float:
	var key := Vector2i(mini(a,b),maxi(a,b))
	if not _distance_cache.has(key): _distance_cache[key]=road_distance(STOP_POS[a],STOP_POS[b])
	return _distance_cache[key]

static func tram_routes() -> Array:
	var points:Array[Vector3]=[]
	for p in map_data().tram_route:points.append(Vector3(p[0],road_height(Vector3(p[0],0,p[2])),p[2]))
	return [points]

static func road_name_at(point: Vector3) -> String:
	return str(_closest(point).edge.name)
