extends SceneTree

const PARALLAX_SHADER_CODE := """
shader_type spatial;
render_mode cull_back;

uniform sampler2D back_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D mid_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D front_tex : source_color, filter_linear_mipmap_anisotropic;
uniform float depth_back = 0.24;
uniform float depth_mid = 0.11;
uniform float emit_strength = 0.55;

void fragment() {
	vec3 view_ts = vec3(
		dot(VIEW, TANGENT),
		dot(VIEW, BINORMAL),
		max(0.28, dot(VIEW, NORMAL))
	);
	vec2 ray = clamp(view_ts.xy / view_ts.z, vec2(-1.2), vec2(1.2));
	// Shift deeper layers opposite the camera side for authentic recessed box parallax
	vec2 uv_back = clamp(UV - ray * depth_back * vec2(0.55, 0.55), vec2(0.02), vec2(0.98));
	vec2 uv_mid  = clamp(UV - ray * depth_mid  * vec2(0.55, 0.55), vec2(0.01), vec2(0.99));

	vec3 col = texture(back_tex, uv_back).rgb;
	vec4 mid = texture(mid_tex, uv_mid);
	col = mix(col, mid.rgb, mid.a);
	vec4 front = texture(front_tex, UV);
	col = mix(col, front.rgb, front.a);

	ALBEDO = col;
	ROUGHNESS = mix(0.14, 0.45, front.a);
	METALLIC = 0.05;
	EMISSION = col * emit_strength * (1.0 - front.a * 0.72);
}
"""

var data: Dictionary
var tex_cache: Dictionary = {}
var parallax_shader: Shader
var cam := Camera3D.new()
var sun := DirectionalLight3D.new()
var env := Environment.new()
var lights: Array = []
var emit_mats: Dictionary = {}
var parallax_mats: Array = []

func _initialize():
	call_deferred("run")

func load_tex(name: String) -> ImageTexture:
	if tex_cache.has(name):
		return tex_cache[name]
	var p := ProjectSettings.globalize_path("res://textures/" + name + ".png")
	var im := Image.load_from_file(p)
	im.generate_mipmaps()
	var t := ImageTexture.create_from_image(im)
	tex_cache[name] = t
	return t

func add_line_to_pipes(pipes: Dictionary, row: Array):
	var color: String = row[2]
	var power: float = float(row[4])
	var key := color + "_" + str(power)
	if not pipes.has(key):
		var mat := StandardMaterial3D.new()
		mat.albedo_color = Color(color)
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		if power > 0.0:
			mat.emission_enabled = true
			mat.emission = Color(color)
			mat.emission_energy_multiplier = power
			emit_mats[mat] = power
		pipes[key] = [PackedVector3Array(), PackedVector3Array(), PackedInt32Array(), mat]
	var buf: Array = pipes[key]
	var prev = null
	var rad: float = float(row[3])
	for point in row[1]:
		var pos := Vector3(float(point[0]), float(point[1]), float(point[2]))
		if prev != null and pos.distance_to(prev) > 0.00001:
			var axis: Vector3 = (pos - prev).normalized()
			var a: Vector3 = axis.cross(Vector3.BACK if abs(axis.z) < 0.95 else Vector3.UP).normalized()
			var b: Vector3 = axis.cross(a)
			var count: int = buf[0].size()
			for j in 6:
				var th := TAU * float(j) / 6.0
				var dir: Vector3 = cos(th) * a + sin(th) * b
				var off: Vector3 = rad * dir
				buf[0].append(prev + off - axis * rad * 0.31)
				buf[0].append(pos + off + axis * rad * 0.31)
				buf[1].append(dir)
				buf[1].append(dir)
				var u := count + j * 2
				var v := count + ((j + 1) % 6) * 2
				buf[2].append_array(PackedInt32Array([u, v, u + 1, v, v + 1, u + 1]))
		prev = pos

func build_group(parent: Node3D, rows: Array, pos: Vector3, yaw_deg: float = 0.0, low_poly_tubes: bool = true) -> int:
	var node := Node3D.new()
	node.position = pos
	node.rotation_degrees.y = yaw_deg
	parent.add_child(node)

	var buckets: Dictionary = {}
	var mats: Dictionary = {}
	var pipes: Dictionary = {}
	var total_tris := 0

	for row in rows:
		var k: String = row[0]
		if k == "line":
			add_line_to_pipes(pipes, row)
			continue
		if k == "plate":
			# Flat polygon plate used by some signs
			continue
		var xyz := Vector3(float(row[1]), float(row[2]), float(row[3]))
		var w := float(row[4])
		var h := float(row[5])
		if k == "lamp":
			var l := OmniLight3D.new()
			l.position = xyz
			l.light_color = Color(str(row[7]))
			l.omni_range = w
			l.omni_attenuation = 1.4
			node.add_child(l)
			lights.append(l)
			continue
		if k == "parallax":
			var quad := QuadMesh.new()
			quad.size = Vector2(w, h)
			var parts := str(row[7]).split("|")
			var sm := ShaderMaterial.new()
			sm.shader = parallax_shader
			sm.set_shader_parameter("back_tex", load_tex(parts[0]))
			sm.set_shader_parameter("mid_tex", load_tex(parts[1]))
			sm.set_shader_parameter("front_tex", load_tex(parts[2]))
			sm.set_shader_parameter("depth_back", float(row[6]))
			sm.set_shader_parameter("depth_mid", float(row[6]) * 0.48)
			sm.set_shader_parameter("emit_strength", float(row[8]))
			parallax_mats.append([sm, float(row[8])])
			var mi := MeshInstance3D.new()
			mi.mesh = quad
			mi.material_override = sm
			mi.position = xyz
			mi.rotation_degrees.y = float(row[9])
			node.add_child(mi)
			total_tris += 2
			continue

		var c: String = str(row[7])
		var emit_val := float(row[8])
		var rot_deg := float(row[9])
		var mesh: Mesh
		var basis := Basis()
		if k == "face":
			var qm := QuadMesh.new()
			qm.size = Vector2(w, h)
			mesh = qm
			basis = Basis(Vector3.UP, deg_to_rad(rot_deg))
		elif k == "tube":
			var cm := CylinderMesh.new()
			cm.top_radius = w * 0.5
			cm.bottom_radius = w * 0.5
			cm.height = h
			cm.radial_segments = 8 if low_poly_tubes else 16
			cm.rings = 0 if low_poly_tubes else 4
			cm.cap_bottom = not low_poly_tubes
			mesh = cm
			basis = Basis(Vector3.BACK, deg_to_rad(rot_deg))
		else:
			var bm := BoxMesh.new()
			bm.size = Vector3(w, h, float(row[6]))
			mesh = bm
			basis = Basis(Vector3.UP, deg_to_rad(rot_deg))

		var key := k + "_" + c + "_" + str(emit_val)
		if not mats.has(key):
			var m := StandardMaterial3D.new()
			if k == "face":
				m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
				m.albedo_texture = load_tex(c)
				if c.begins_with("cut_"):
					m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
					m.alpha_scissor_threshold = 0.34
				elif c.begins_with("neon"):
					m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
					m.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
					if c.begins_with("neon2_"):
						m.cull_mode = BaseMaterial3D.CULL_DISABLED
				m.roughness = 0.38
			elif c == "glass":
				m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
				m.albedo_color = Color(0.34, 0.56, 0.68, 0.21)
				m.roughness = 0.15
			else:
				m.albedo_color = Color(c)
				m.roughness = 0.72
			if emit_val > 0.0:
				m.emission_enabled = true
				m.emission_texture = m.albedo_texture
				m.emission = Color.BLACK if k == "face" else m.albedo_color
				m.emission_energy_multiplier = emit_val
				emit_mats[m] = emit_val
			mats[key] = m
		if not buckets.has(key):
			var st := SurfaceTool.new()
			st.begin(Mesh.PRIMITIVE_TRIANGLES)
			buckets[key] = [st, mats[key]]
		buckets[key][0].append_from(mesh, 0, Transform3D(basis, xyz))

	if not buckets.is_empty() or not pipes.is_empty():
		var combined := ArrayMesh.new()
		for bucket in buckets.values():
			var s_idx := combined.get_surface_count()
			bucket[0].commit(combined)
			combined.surface_set_material(s_idx, bucket[1])
		for buf in pipes.values():
			var ar := []
			ar.resize(Mesh.ARRAY_MAX)
			ar[Mesh.ARRAY_VERTEX] = buf[0]
			ar[Mesh.ARRAY_NORMAL] = buf[1]
			ar[Mesh.ARRAY_INDEX] = buf[2]
			var s_idx := combined.get_surface_count()
			combined.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, ar)
			combined.surface_set_material(s_idx, buf[3])
		var obj := MeshInstance3D.new()
		obj.mesh = combined
		node.add_child(obj)
		total_tris += combined.get_faces().size() / 3
	return total_tris

func spawn_signs(parent: Node3D):
	var signs: Dictionary = data["signs"]
	var fascia := ["S10", "S15", "S16", "S12"]
	for i in 4:
		build_group(parent, signs[fascia[i]], Vector3(i * 5.0 - 7.5, 3.15, 0.49))
	build_group(parent, signs["S03"], Vector3(-4.48, 4.72, 1.22), -90.0)
	build_group(parent, signs["S04"], Vector3(4.55, 4.40, 2.16), -90.0)

func run():
	data = JSON.parse_string(FileAccess.get_file_as_string("res://study_data.json"))
	parallax_shader = Shader.new()
	parallax_shader.code = PARALLAX_SHADER_CODE

	root.msaa_3d = Viewport.MSAA_4X
	root.add_child(cam)
	root.add_child(sun)
	sun.rotation_degrees = Vector3(-43, -32, 0)
	sun.shadow_enabled = true
	cam.environment = env
	env.background_mode = Environment.BG_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.glow_enabled = true
	env.glow_intensity = 0.72
	env.glow_hdr_threshold = 0.88
	env.ssao_enabled = true
	env.ssao_radius = 0.48

	var stats: Dictionary = {}
	var scene_order := ["baseline", "idea1", "idea2", "idea3", "idea4", "idea5", "idea6", "idea7", "mix"]

	for sid in scene_order:
		lights.clear()
		emit_mats.clear()
		parallax_mats.clear()

		var scene_root := Node3D.new()
		root.add_child(scene_root)
		build_group(scene_root, data["street"], Vector3.ZERO)
		spawn_signs(scene_root)

		var bays: Array = data["scenes"][sid]["bays"]
		var shop_tris := 0
		var bay_tris: Array = []
		var use_low_poly: bool = (sid != "baseline")
		for i in 4:
			var bt := build_group(scene_root, bays[i], Vector3(i * 5.0 - 7.5, 0.0, 0.0), 0.0, use_low_poly)
			bay_tris.append(bt)
			shop_tris += bt
			# Keep subtle sidewalk fill lamp at night for every bay so night ground floor feels alive!
			var bay_lamp := OmniLight3D.new()
			bay_lamp.position = Vector3(i * 5.0 - 7.5, 2.35, 1.05)
			bay_lamp.light_color = Color("ffdfa8")
			bay_lamp.omni_range = 4.5
			bay_lamp.omni_attenuation = 1.5
			scene_root.add_child(bay_lamp)
			lights.append(bay_lamp)

		# Baseline also has the cafe window neon S13
		if sid == "baseline":
			build_group(scene_root, data["signs"]["S13"], Vector3(-1.22, 1.65, 0.26))

		stats[sid] = {
			"title": data["scenes"][sid]["title"],
			"total_shop_tris": shop_tris,
			"tris_per_bay": int(round(float(shop_tris) / 4.0)),
			"bay_tris": bay_tris,
		}
		print("SCENE ", sid, " shop_tris=", shop_tris, " (", stats[sid]["tris_per_bay"], "/bay) bays=", bay_tris)

		for night in [true, false]:
			sun.light_energy = 0.12 if night else 0.96
			env.background_color = Color("0e1728") if night else Color("b6c6cf")
			sun.light_color = Color("9fbfff") if night else Color("ffeacc")
			env.ambient_light_color = Color("9cb3df") if night else Color("dfedff")
			env.ambient_light_energy = 0.34 if night else 0.60
			for l in lights:
				l.light_energy = 0.72 if night else 0.04
			for m in emit_mats:
				m.emission_energy_multiplier = float(emit_mats[m]) * (1.0 if night else 0.12)
			for pm in parallax_mats:
				pm[0].set_shader_parameter("emit_strength", float(pm[1]) * (1.15 if night else 0.18))

			# Two distinct bus-eye street angles (Left Approach + Right Approach)
			var cams := [
				[Vector3(-10.8, 2.25, 7.25), Vector3(-1.1, 2.35, 0.0), 48.0],
				[Vector3(9.8, 2.15, 7.15),   Vector3(-0.9, 2.15, 0.0), 48.0],
			]
			for ci in cams.size():
				cam.position = cams[ci][0]
				cam.fov = cams[ci][2]
				cam.look_at(cams[ci][1], Vector3.UP)
				await process_frame
				await process_frame
				await RenderingServer.frame_post_draw
				var fname := "res://frames/%s_%s%d.jpg" % [sid, "n" if night else "d", ci]
				root.get_texture().get_image().save_jpg(fname, 0.92)

		scene_root.queue_free()
		await process_frame

	var f := FileAccess.open("res://stats.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(stats, "\t"))
	f.close()
	print("ALL_STUDY_RENDERS_DONE")
	quit()
