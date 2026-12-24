extends SceneTree
# The passengers: complete models, the right people at a stop, the shares of the tables, and the same look for the same rider.

var checks := 0
var failures := 0

func check(condition: bool, message: String):
	checks += 1
	if not condition:
		failures += 1
		push_error("FAIL: "+message)

func _initialize(): call_deferred("run")

func run():
	var d := Person.data()
	var bodies: Dictionary = d.get_meta("bodies")
	var riders: Dictionary = d.get_meta("riders")
	for who in bodies:
		check(bodies[who].get_surface_count()==1 and bodies[who].surface_get_array_len(0)>500,who+" has a model")
		check(d.get_meta("sizes").has(who) and d.get_meta("hair_of").has(who),who+" has a size and hair")
	for style in d.get_meta("hair"): check(d.get_meta("hair")[style].size()==2,style+" has a version with and without a hat")
	check(riders.has_all(["regular","commuter","sightseer","party"]),"every rider kind of race.gd has people")
	for kind in riders:
		for who in riders[kind]:
			check(bodies.has(who),who+" exists")
			check(not who in ["porter","loader","cleaner","rain","blazerboy","blazergirl"],who+" does not wait at a stop")
	# Same rider, same person, in the queue and at the door.
	for id in 30:
		var a := Person.make(id,"regular")
		var b := Person.make(id,"regular")
		check(a.who==b.who and a.hair==b.hair and a.tone==b.tone,"the same rider keeps their look")
		a.free()
		b.free()
	# The picks follow the tables.
	var n := 6000
	var got := {}
	var tones := {}
	for id in n:
		var p := Person.make(id,"regular")
		got[p.who]=got.get(p.who,0)+1
		tones[p.tone]=tones.get(p.tone,0)+1
		p.free()
	var total := 0.0
	for who in riders.regular: total+=riders.regular[who]
	for who in riders.regular: check(absf(got.get(who,0)/float(n)-riders.regular[who]/total)<.02,who+" turns up as often as planned")
	var want := {}
	for row in d.get_meta("skin"):
		for tone in row[1]: want[tone]=want.get(tone,0.0)+row[0]/3.0
	for tone in want: check(absf(tones.get(tone,0)/float(n)-want[tone])<.02,"skin follows the table")
	# A queue at a stop: one person per rider, everybody apart, facing the road.
	var stop := BusStopVisual.new()
	root.add_child(stop)
	stop.position=BusStopVisual.D.STOP_POS[0]
	var queue := []
	for i in 30: queue.append({"id":i+1,"kind":["regular","commuter","sightseer","party"][i%4]})
	stop.update_display(30,0,false,queue)
	check(stop.people.get_child_count()==24,"a stop shows up to 24 people")
	var nearest := INF
	for a in stop.people.get_children():
		check(a is Person,"the queue is made of the new people")
		for b in stop.people.get_children():
			if a!=b: nearest=minf(nearest,Vector2(a.position.x-b.position.x,a.position.z-b.position.z).length())
	check(nearest>.7,"heads do not touch in the queue")
	# When the first rider boards, the others keep their figure.
	var second: Node = stop.people.get_child(1)
	queue.pop_front()
	stop.update_display(29,0,false,queue)
	check(stop.people.get_child(0)==second and stop.people.get_child_count()==24,"riders keep their figure when the queue moves up")
	stop.update_display(0,0,false,[])
	check(stop.people.get_child_count()==0,"an empty stop has nobody")
	print("PEOPLE_TESTS: %d checks, %d failures"%[checks,failures])
	quit(1 if failures else 0)
