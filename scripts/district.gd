extends RefCounted

# Real OSM street topology; see docs/MAP_DESIGN.md for projection and attribution.
const STOP_NAMES = ["Western Market", "Macau Ferry Terminal", "Waterfront Park", "Dried Seafood Street", "Bonham Strand", "Hollywood Road Park", "Cat Street / Lok Ku", "Man Mo Temple", "PMQ / Aberdeen St", "Central Market", "SoHo / Gage Street", "Sheung Wan Station"]
const STOP_SHORT = ["WESTERN", "FERRY", "WATERFRONT", "SEAFOOD", "BONHAM", "HOLLYWOOD", "CAT ST", "MAN MO", "PMQ", "CENTRAL", "SOHO", "MTR"]
const STOP_ZONES = ["market", "harbour", "harbour", "market", "market", "heritage", "heritage", "heritage", "creative", "business", "nightlife", "business"]
const STOP_POS = [Vector3(-103.77,18.768,-134.35),Vector3(51.71,11.36,-201.54),Vector3(-543.49,2.031,-334.42),Vector3(-452.39,8.719,-214.98),Vector3(-216.04,22.106,-80.89),Vector3(-377.97,27.545,28.73),Vector3(-276.25,31.245,63.64),Vector3(-131.71,42.11,182.53),Vector3(95.43,43.686,267.1),Vector3(434.16,17.906,151.41),Vector3(219.21,37.468,313.36),Vector3(126.92,22.243,-73.86)]
const STOP_CURBS = [Vector3(-105.47,18.462,-137.75),Vector3(48.09,11.24,-202.72),Vector3(-544.15,2.033,-338.16),Vector3(-452.09,8.04,-218.76),Vector3(-216.93,21.873,-84.59),Vector3(-375.58,27.29,25.78),Vector3(-277.8,31.065,60.18),Vector3(-129.66,41.747,179.33),Vector3(92.53,43.695,264.65),Vector3(431.2,18.078,153.78),Vector3(216.21,37.77,315.66),Vector3(127.9,21.708,-77.53)]
const STOP_TANGENTS = [Vector3(0.89406,0,-0.44795),Vector3(0.3111,0,-0.95038),Vector3(0.98483,0,-0.17353),Vector3(0.99677,0,0.0803),Vector3(0.97252,0,-0.23283),Vector3(0.77686,0,0.62968),Vector3(0.9132,0,-0.40751),Vector3(0.84197,0,0.53953),Vector3(0.64533,0,-0.76391),Vector3(-0.62413,0,-0.78132),Vector3(-0.60842,0,-0.79361),Vector3(0.96609,0,0.25819)]
const STOP_COLORS = [Color("efb64b"),Color("5cd9dd"),Color("80c6ad"),Color("ea926d"),Color("e2b789"),Color("badd72"),Color("ed8fbd"),Color("d6da78"),Color("aa9fe3"),Color("ff9175"),Color("d98bcc"),Color("87b9e8")]
const MAP_BOUNDS = Rect2(-700,-412,1400,824)
const SPAWN_POSITION = Vector3(-122.0359128639536,19.275428823491726,-130.01678671698176)
const SPAWN_HEADING = -1.8222992411563148

static var _data: Dictionary = {}
static var _segments: Array = []
static var _graph: AStar3D
static var _distance_cache: Dictionary = {}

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

static func _closest(point: Vector3) -> Dictionary:
	var best: Dictionary = {}
	var distance := INF
	for edge in road_segments():
		var a: Vector3 = edge.a
		var b: Vector3 = edge.b
		var flat := Vector3(b.x-a.x,0,b.z-a.z)
		var t := clampf(Vector3(point.x-a.x,0,point.z-a.z).dot(flat)/maxf(flat.length_squared(),0.001),0,1)
		var p := a.lerp(b,t)
		var score := Vector2(point.x-p.x,point.z-p.z).length_squared()
		if score < distance:
			distance = score
			best = {"edge":edge,"point":p}
	return best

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
		p.y=road_height(p)
		result.append(p)
	return result

static func road_height(point: Vector3) -> float:
	var terrain: Dictionary = map_data().terrain
	var xs: Array = terrain.x
	var zs: Array = terrain.z
	var u := clampf((point.x-float(xs[0]))/(float(xs[-1])-float(xs[0]))*(xs.size()-1),0,xs.size()-1.00001)
	var v := clampf((point.z-float(zs[0]))/(float(zs[-1])-float(zs[0]))*(zs.size()-1),0,zs.size()-1.00001)
	var i := int(u)
	var j := int(v)
	var h: Array = terrain.heights
	return lerpf(lerpf(h[j][i],h[j][i+1],u-i),lerpf(h[j+1][i],h[j+1][i+1],u-i),v-j)

static func stop_tangent(stop: int) -> Vector3:
	return STOP_TANGENTS[stop]

static func stop_curb_position(stop: int) -> Vector3:
	return STOP_CURBS[stop]

static func district_name_at(point: Vector3) -> String:
	if point.z < -225: return "VICTORIA HARBOUR"
	if point.x > 275: return "CENTRAL"
	if point.z > 125: return "SOHO / MID-LEVELS" if point.x>0 else "TAI PING SHAN"
	return "SHEUNG WAN"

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
	for p in map_data().tram_route:points.append(vector(p))
	return [points]

static func road_name_at(point: Vector3) -> String:
	return str(_closest(point).edge.name)
