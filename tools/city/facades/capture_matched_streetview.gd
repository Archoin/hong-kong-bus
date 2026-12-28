extends SceneTree
# Exact-Camera-Matched Google Street View Capture & Side-by-Side Comparison Generator
#
# Reads captures/facade_review/<block>/streetview_shots.json (or --manifest <path>),
# converts each WGS84 (lat, lon, heading, pitch, fov) panorama config to the exact
# matching Godot Camera3D pose (ORIGIN = 22.2858, 114.1515; +Z = South; heading 0 = North),
# renders the in-game view, saves <id>_game.png, and writes streetview_comparison.html
# placing each real Google Street View screenshot side-by-side with its matched in-game render.
#
# Usage:
#   /Applications/Godot.app/Contents/MacOS/Godot --path . \
#     --script tools/city/facades/capture_matched_streetview.gd -- block_-1_1 \
#     [--manifest path/to/streetview_shots.json] [--out streetview_matched] [--no-mute]
#     [--csdi-roads assets/city/csdi_roads/<block>_csdi_roads.obj]  legacy overlay, comparison only
#     [--ground-radius N]    ignored since 2026-12-23: the scene holds every ground tile
#     [--hide-target-block]  streets-only: hide legacy road meshes AND the block's buildings
#     [--survey-streets]     hide legacy road meshes, keep buildings (compare with Street View)
#     [--extra-shells DIR]   show the trial shells in DIR (build_shells.py --out) in place of the game's
#     [--highway FILE]       show an elevated road built by tools/city/highway/build_highway.py in place of the game's flat flyover plates
#     [--hide-block <name>]  also hide another block's buildings (repeatable)
# Both street modes add the focus tile and its neighbours from assets/city/ground/*.glb.

const D = preload("res://scripts/district.gd")
const RenderModesScript = preload("res://scripts/render_modes.gd")

const ORIGIN_LAT := 22.2858
const ORIGIN_LON := 114.1515
const M_PER_DEG_LAT := 111320.0

func _initialize():
	call_deferred("run_capture")

static func latlon_to_xz(lat: float, lon: float, origin_lat: float, origin_lon: float) -> Vector2:
	var m_per_deg_lon := M_PER_DEG_LAT * cos(deg_to_rad(origin_lat))
	var x := (lon - origin_lon) * m_per_deg_lon
	var z := -(lat - origin_lat) * M_PER_DEG_LAT
	return Vector2(x, z)

static func heading_pitch_to_dir(heading_deg: float, pitch_deg: float) -> Vector3:
	var h := deg_to_rad(heading_deg)
	var p := deg_to_rad(pitch_deg)
	return Vector3(sin(h) * cos(p), sin(p), -cos(h) * cos(p)).normalized()

# Trial shells straight from their GLB files: nothing is imported and the game scene is not changed.
static func add_extra_shells(blocks: Node3D, dir: String) -> bool:
	for file in DirAccess.get_files_at(dir):
		var name := file.get_basename()
		if file.get_extension() != "glb":
			continue
		var doc := GLTFDocument.new()
		var state := GLTFState.new()
		var facts = JSON.parse_string(FileAccess.get_file_as_string("%s/%s_shells.json" % [dir, name]))
		if doc.append_from_file("%s/%s" % [dir, file], state) != OK or typeof(facts) != TYPE_DICTIONARY:
			push_error("Cannot read trial shells " + file)
			return false
		var node := doc.generate_scene(state)
		var installed := blocks.get_node_or_null(NodePath(name))      # the trial replaces the block the game has
		if installed:
			for layer in ["Shops", "Signs"] if not OS.get_cmdline_user_args().has("--no-shops") else []:      # its shops and signs stay
				var kept := installed.get_node_or_null(NodePath(layer))
				if kept:
					installed.remove_child(kept)
					kept.owner = null
					node.add_child(kept)
			blocks.remove_child(installed)
			installed.free()
		node.name = name
		node.position = D.vector(facts["center"])
		blocks.add_child(node)
		print("EXTRA_SHELLS ", name)
	return true

# An elevated road straight from its GLB, in the ground tiles' materials. The old flyovers (build_city.gd, flyovers()) are hidden city-wide,
# and so is the version of the same road that is already in the game.
static func add_highway(world: Node3D, file: String) -> bool:
	for old in ["Surface_8b9993", "Detail_9baba3", "Detail_99a69c"]:
		var node := world.get_node_or_null(NodePath(old))
		if node: node.visible = false
	var installed := world.find_child("Highway_"+file.get_file().get_basename(), true, false) as Node3D
	if installed: installed.visible = false
	var doc := GLTFDocument.new()
	var state := GLTFState.new()
	if doc.append_from_file(file, state) != OK:
		push_error("Cannot read " + file)
		return false
	var road := doc.generate_scene(state)
	var ground = load("res://scripts/city_ground.gd").new()
	for mi in road.find_children("*", "MeshInstance3D", true, false):
		if not String(mi.name).begins_with("Near"):
			mi.visible = false
			continue
		mi.set_meta("ground_surface", true)
		for i in mi.mesh.get_surface_count():
			mi.set_surface_override_material(i, ground.material(mi.mesh.surface_get_material(i).resource_name))
	ground.free()
	world.add_child(road)
	print("HIGHWAY ", file)
	return true

func run_capture():
	if DisplayServer.get_name() == "headless":
		push_error("capture_matched_streetview.gd requires rendering (do not pass --headless)")
		quit(1)
		return

	var block_name := "block_-1_1"
	var manifest_path := ""
	var out_sub := "streetview_matched"
	var mute_neighbors := true
	var hide_target := false
	var survey_streets := false
	var extra_hidden: Array[String] = []
	var csdi_obj_path := ""
	var extra_shells := ""
	var highway := ""
	var args := OS.get_cmdline_user_args()
	var i := 0
	while i < args.size():
		if args[i] == "--manifest" and i + 1 < args.size():
			manifest_path = args[i + 1]
			i += 2
		elif args[i] == "--out" and i + 1 < args.size():
			out_sub = args[i + 1]
			i += 2
		elif args[i] == "--csdi-roads" and i + 1 < args.size():
			csdi_obj_path = args[i + 1]
			i += 2
		elif args[i] == "--ground-radius" and i + 1 < args.size():
			i += 2
		elif args[i] == "--hide-target-block":
			hide_target = true
			i += 1
		elif args[i] == "--extra-shells" and i + 1 < args.size():
			extra_shells = args[i + 1]
			i += 2
		elif args[i] == "--highway" and i + 1 < args.size():
			highway = args[i + 1]
			i += 2
		elif args[i] == "--hide-block" and i + 1 < args.size():
			extra_hidden.append(args[i + 1])
			i += 2
		elif args[i] == "--survey-streets":
			survey_streets = true
			i += 1
		elif args[i] == "--no-mute":
			mute_neighbors = false
			i += 1
		elif args[i].begins_with("block_"):
			block_name = args[i]
			i += 1
		else:
			i += 1

	if manifest_path.is_empty():
		manifest_path = ProjectSettings.globalize_path("res://captures/facade_review/%s/streetview_shots.json" % block_name)
	elif not manifest_path.is_absolute_path():
		manifest_path = ProjectSettings.globalize_path("res://" + manifest_path)

	if not FileAccess.file_exists(manifest_path):
		push_error("Street View manifest not found: %s" % manifest_path)
		quit(1)
		return

	var json_text := FileAccess.get_file_as_string(manifest_path)
	var parsed = JSON.parse_string(json_text)
	if typeof(parsed) != TYPE_DICTIONARY or not parsed.has("shots"):
		push_error("Invalid Street View manifest JSON: %s" % manifest_path)
		quit(1)
		return

	var manifest: Dictionary = parsed
	if manifest.has("block"):
		block_name = str(manifest["block"])
	var origin_lat := ORIGIN_LAT
	var origin_lon := ORIGIN_LON
	if manifest.has("origin_latlon") and manifest["origin_latlon"] is Array and manifest["origin_latlon"].size() == 2:
		origin_lat = float(manifest["origin_latlon"][0])
		origin_lon = float(manifest["origin_latlon"][1])

	var root_win := root
	# The project's 16:10 stretch would shrink a 16:9 picture to 1152 x 720 and cut 10 % off its width: the lens would not match Street View.
	root_win.content_scale_mode = Window.CONTENT_SCALE_MODE_DISABLED
	root_win.size = Vector2i(1280, 720)

	var out_dir := ProjectSettings.globalize_path(("res://captures/facade_review/%s/%s" % [block_name, out_sub]).simplify_path())
	DirAccess.make_dir_recursive_absolute(out_dir)

	var world: Node3D = load("res://scenes/district.tscn").instantiate()
	var blocks: Node3D = load("res://scenes/city/district_blocks.tscn").instantiate()
	world.add_child(blocks)
	if not extra_shells.is_empty() and not add_extra_shells(blocks, extra_shells):
		quit(1)
		return
	if not highway.is_empty() and not add_highway(world, highway):
		quit(1)
		return
	if not csdi_obj_path.is_empty():
		var res_p := csdi_obj_path if csdi_obj_path.begins_with("res://") else ("res://" + csdi_obj_path)
		var mesh_res = load(res_p)
		if mesh_res != null:
			var mi := MeshInstance3D.new()
			mi.name = "CSDI_Roads_Overlay"
			mi.mesh = mesh_res
			world.add_child(mi)
			print("LOADED_CSDI_ROADS ", res_p)
	root_win.add_child(world)

	var env_node: WorldEnvironment = world.find_children("*", "WorldEnvironment", true, false)[0]
	var sun: DirectionalLight3D = world.find_children("*", "DirectionalLight3D", true, false)[0]

	var render = RenderModesScript.new()
	render.name = "RenderModes"
	world.add_child(render)
	render.setup([world] as Array[Node], env_node, sun)
	render.set_mode("pbr")

	var ghost_mat := StandardMaterial3D.new()
	ghost_mat.albedo_color = Color(0.32, 0.36, 0.44, 1.0)
	ghost_mat.roughness = 0.96
	ghost_mat.metallic = 0.0
	if hide_target or survey_streets:
		var terrain_clay := StandardMaterial3D.new()
		terrain_clay.albedo_color = Color(0.26, 0.28, 0.32, 1.0)
		terrain_clay.roughness = 0.96
		terrain_clay.metallic = 0.0
		var hidden_legacy := 0
		for mi in world.find_children("*", "MeshInstance3D", true, false):
			var nm := str(mi.name)
			var nml := nm.to_lower()
			if "terrain" in nml or "ground" in nml or "hill" in nml:
				(mi as MeshInstance3D).material_override = terrain_clay
			elif nm.begins_with("Surface_") or nm.begins_with("RetainingWalls") or nm.begins_with("Detail_"):
				if mi.name != "CSDI_Roads_Overlay":
					mi.visible = false
					hidden_legacy += 1
		for mmi in world.find_children("*", "MultiMeshInstance3D", true, false):
			var mnm := str(mmi.name)
			if mnm.begins_with("Detail_") or mnm.begins_with("Surface_"):
				mmi.visible = false
				hidden_legacy += 1
		print("MUTED_TERRAIN_CLAY hidden_legacy=", hidden_legacy)
	for child in blocks.get_children():
		if str(child.name) in extra_hidden:
			child.visible = false
			print("HIDDEN_BLOCK ", child.name)
		elif child.name == block_name and hide_target:
			child.visible = false
			print("HIDDEN_TARGET_BLOCK ", block_name)
		elif mute_neighbors and child.name.begins_with("block_") and child.name != block_name:
			for mi in child.find_children("*", "MeshInstance3D", true, false):
				(mi as MeshInstance3D).material_override = ghost_mat

	var anchor := Node3D.new()
	world.add_child(anchor)
	render.player_anchor = anchor

	var cam := Camera3D.new()
	cam.near = 0.25
	cam.far = 2200.0
	world.add_child(cam)
	cam.current = true

	var last_hour := -1.0
	var rows_html := ""
	var shots: Array = manifest["shots"]
	for s in shots:
		if typeof(s) != TYPE_DICTIONARY:
			continue
		var sid: String = str(s.get("id", "shot"))
		var label: String = str(s.get("label", sid))
		var cdate: String = str(s.get("capture_date", "unknown"))
		var lat := float(s["lat"])
		var lon := float(s["lon"])
		var heading := float(s.get("heading", 0.0))
		var pitch := float(s.get("pitch", 0.0))
		var fov := float(s.get("fov", 65.0))
		var eye_h := float(s.get("eye_height_m", 2.5))
		var extra_h := float(s.get("extra_height_m", 0.0))
		var hr := float(s.get("hour", 14.5))
		var ref_img := str(s.get("ref_image", ""))
		var note := str(s.get("note", ""))

		if absf(hr - last_hour) > 0.01:
			render.hour = hr
			render._update_time()
			render._update_lamps()
			last_hour = hr
			# The reflected sky follows the clock over hundreds of frames; after a jump in time, redraw it at once.
			var sky: Sky = render._pbr_env.sky
			var usual := sky.process_mode
			sky.process_mode = Sky.PROCESS_MODE_REALTIME
			for _f in 20:
				await process_frame
			sky.process_mode = usual

		var xz := latlon_to_xz(lat, lon, origin_lat, origin_lon)
		# "ground_y" (survey level) overrides the drive grid, which smears walls and terraces.
		var ground_y := float(s["ground_y"]) if s.has("ground_y") else float(D.drive_height(Vector3(xz.x, 0.0, xz.y)))
		var cam_pos := Vector3(xz.x, ground_y + eye_h + extra_h, xz.y)
		var fwd := heading_pitch_to_dir(heading, pitch)
		anchor.position = cam_pos
		cam.fov = fov
		cam.position = cam_pos
		cam.look_at(cam_pos + fwd * 25.0, Vector3.UP)
		cam.rotate_object_local(Vector3.BACK, deg_to_rad(float(s.get("roll", 0.0))))      # a photo held at an angle; positive: turned to the left
		# physics interpolation is on in project.godot: without a reset and a few physics ticks the
		# picture is drawn from between the previous shot's camera and this one
		cam.reset_physics_interpolation()
		anchor.reset_physics_interpolation()
		for _w in 4:
			await physics_frame
		for _w in 12:
			await process_frame
		RenderingServer.force_draw(false)
		var img := root_win.get_texture().get_image()
		if img.get_width() * 9 != img.get_height() * 16:
			push_error("Picture is %d x %d, not 16:9: the lens would not match" % [img.get_width(), img.get_height()])
			quit(1)
			return
		var out_p := "%s/%s_game.png" % [out_dir, sid]
		if img.save_png(out_p) != OK:   # a missing folder used to pass unnoticed and leave old pictures behind
			push_error("Could not write " + out_p)
			quit(1)
			return
		print("MATCHED_SV_SAVED %s | xz=(%.2f, %.2f) y=%.2f heading=%.1f pitch=%.1f fov=%.1f -> %s" % [sid, xz.x, xz.y, cam_pos.y, heading, pitch, fov, out_p])

		var ref_rel := ref_img
		if ref_rel.begins_with("captures/facade_review/%s/" % block_name):
			ref_rel = "../" + ref_rel.substr(("captures/facade_review/%s/" % block_name).length())
		elif not ref_rel.begins_with("/") and not ref_rel.begins_with("http") and not ref_rel.is_empty():
			# Path is relative to repo root; out_dir is captures/facade_review/<block>/<out_sub>/ (4 levels deep)
			ref_rel = "../../../../" + ref_rel
		var ref_tag := "<div class='missing'>No Street View image recorded</div>"
		if not ref_img.is_empty():
			ref_tag = "<img src='%s' alt='Google Street View %s'>" % [ref_rel, label]

		rows_html += """
  <section class='card'>
    <div class='head'>
      <h2>%s</h2>
      <span class='meta'>%.6f, %.6f &middot; heading %.0f&deg; &middot; pitch %.0f&deg; &middot; fov %.0f&deg; &middot; Godot (%.1f, %.1f, %.1f) &middot; %s</span>
    </div>
    %s
    <div class='pair'>
      <figure class='sv'>%s<figcaption><b>Google Street View</b> (captured %s)</figcaption></figure>
      <figure class='game'><img src='%s_game.png' alt='Matched in-game %s'><figcaption><b>Matched In-Game Render</b> (same lat/lon, heading, pitch &amp; FOV)</figcaption></figure>
    </div>
  </section>
""" % [
			label, lat, lon, heading, pitch, fov, cam_pos.x, cam_pos.y, cam_pos.z, cdate,
			("<p class='note'>%s</p>" % note if not note.is_empty() else ""),
			ref_tag, cdate, sid, label
		]

	var html := """<!DOCTYPE html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<title>%s — Exact Matched Street View Comparison</title>
<style>
  body { margin:0; padding:28px 22px 60px; background:#0f1318; color:#e6ecf2; font:14px/1.5 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; }
  .wrap { max-width:1260px; margin:0 auto; }
  h1 { margin:0 0 6px; font-size:24px; }
  .sub { color:#98a6b5; margin:0 0 22px; font-size:13px; }
  .card { background:#161c24; border:1px solid #2a3340; border-radius:10px; padding:16px 18px; margin-bottom:20px; }
  .head h2 { margin:0 0 4px; font-size:18px; }
  .meta { color:#8eb4dc; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; }
  .note { color:#cbd6e2; margin:8px 0 12px; font-size:13px; }
  .pair { display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-top:10px; }
  figure { margin:0; background:#0b0e12; border:1px solid #2a3340; border-radius:6px; overflow:hidden; }
  figure.sv { border-color:rgba(90,176,255,0.55); }
  figure.game { border-color:rgba(62,207,142,0.55); }
  img { display:block; width:100%%; height:auto; background:#000; }
  figcaption { padding:7px 10px; font-size:12px; color:#b8c7d6; border-top:1px solid #2a3340; }
  .missing { padding:40px; text-align:center; color:#ff7b7b; }
  @media (max-width:860px) { .pair { grid-template-columns:1fr; } }
</style>
</head>
<body>
<div class='wrap'>
  <h1>%s — Exact Camera-Matched Street View Comparison</h1>
  <p class='sub'>Generated by <code>tools/city/facades/capture_matched_streetview.gd</code>. Each pair matches WGS84 lat/lon, compass heading, pitch, and vertical FOV so differences between real Hong Kong and the in-game block are directly comparable.</p>
%s
</div>
</body>
</html>
""" % [block_name, block_name, rows_html]

	var html_p := "%s/streetview_comparison.html" % out_dir
	var hf := FileAccess.open(html_p, FileAccess.WRITE)
	if hf:
		hf.store_string(html)
		hf.close()
	print("MATCHED_SV_HTML ", html_p)
	print("MATCHED_SV_COMPLETE ", block_name, " shots=", shots.size())
	quit()
