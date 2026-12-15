extends SceneTree
# Repeatable bus-height view study, in both directions for visual QA only.
const Modes = preload("res://scripts/render_modes.gd")
var tracks = {
    "Wing Lok Street": [-109.,-37.],
    "Bonham Strand": [-120.,-40.]
}
var edges
func point(street,x):
    for edge in edges:
        if edge.name!=street: continue
        var a = Vector3(edge.a[0],edge.a[1],edge.a[2])
        var b = Vector3(edge.b[0],edge.b[1],edge.b[2])
        if (x-a.x)*(x-b.x)<=0 and abs(b.x-a.x)>.01:
            return a.lerp(b,(x-a.x)/(b.x-a.x))
    assert(false,"No route at "+str(x))
    return Vector3.ZERO
func _initialize():
    call_deferred("run")
func run():
    var args=OS.get_cmdline_user_args()
    if args.is_empty() or not args[0].is_valid_filename():
        push_error("Expected a review folder name and optional film flag")
        quit(1)
        return
    var dest="res://captures/pilot/"+args[0]+"/"
    DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(dest))
    edges=JSON.parse_string(FileAccess.get_file_as_string("res://assets/map_data/district.json")).edges
    root.content_scale_size=Vector2i(1280,720)
    root.size=root.content_scale_size
    var world=load("res://scenes/district.tscn").instantiate()
    # Limit the test to a repeatable set of nearby blocks. Keep the original
    # world, street kit and lighting, without loading remote city colliders.
    var district=Node3D.new()
    district.name="DistrictBlocks"
    world.add_child(district)
    for block in JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/city_index.json")).blocks:
        var c=Vector3(block.center[0],block.center[1],block.center[2])
        if c.distance_to(Vector3(-76,4,-52))>310: continue
        var instance=load(block.path).instantiate()
        instance.position=c
        instance.name=block.name
        district.add_child(instance)
    print("LOCAL BLOCKS ",district.get_child_count())
    root.add_child(world)
    var render=Modes.new()
    world.add_child(render)
    render.setup([world] as Array[Node],world.find_children("*","WorldEnvironment",true,false)[0],world.find_children("*","DirectionalLight3D",true,false)[0])
    render.set_mode("pbr")
    render.set_tilt_shift(false)
    var cam=Camera3D.new()
    world.add_child(cam)
    cam.current=true
    render.attach_camera(cam)
    cam.near=.14
    cam.fov=61
    render.player_anchor=cam
    var stats=[]
    for street in tracks:
        for night in [false,true]:
            render.hour=21.0 if night else 13.5
            render._update_time()
            render._update_lamps()
            for side in [1,-1]:
                var id=street.left(1)+("N" if night else "D")+("E" if side>0 else "W")
                var count=120 if 'film' in args else 5
                for f in count:
                    var u=f/float(count-1)
                    if side<0:u=1-u
                    var x=lerpf(tracks[street][0],tracks[street][1],u)
                    var eye=point(street,x)
                    var aim=point(street,x+side*6)
                    var direction=(point(street,x+5)-point(street,x-5)).normalized()
                    var normal=direction.cross(Vector3.UP)*(1 if street.begins_with("W") else -1)
                    cam.position=eye+Vector3.UP*2.15
                    cam.look_at(aim+normal*4.85+Vector3.UP*3.12)
                    if f==0:
                        for j in 15:await process_frame
                        var start=Time.get_ticks_usec()
                        for j in 24:await process_frame
                        # Keep the legacy texture column empty. Metal sometimes
                        # reports an unsigned wraparound for texture memory.
                        stats.append([id,(Time.get_ticks_usec()-start)/24000.,
                            Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),
                            Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME),
                            null,Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED)])
                    await process_frame
                    await RenderingServer.frame_post_draw
                    var err=root.get_texture().get_image().save_jpg(dest+id+("_%03d.jpg"%f),.96)
                    if err!=OK:
                        push_error(error_string(err))
                        quit(1)
                        return
                print("DONE ",id," ",stats.back())
    var file=FileAccess.open(dest+"stats.json",FileAccess.WRITE)
    file.store_string(JSON.stringify(stats))
    file.close()
    quit()
