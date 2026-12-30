class_name RenderModes
extends Node
# Switches the whole scene between the classic (toon) look and a physically
# based look with time of day. Classic materials are stored on the nodes and
# restored exactly; no geometry is rebuilt or duplicated.

signal mode_changed(mode: String)

const TOON_SHADER := preload("res://assets/shaders/toon.gdshader")
const BUILDING_SHADER := preload("res://assets/shaders/pbr_building.gdshader")
const FACADE_V3_SHADER := preload("res://assets/shaders/facade_v3.gdshader")
const ARCH_WALL_V4_SHADER := preload("res://assets/shaders/arch_wall_v4.gdshader")
const ARCH_GLASS_V4_SHADER := preload("res://assets/shaders/arch_glass_v4.gdshader")
const SHELL_SHADER := preload("res://assets/shaders/shell_facade.gdshader")
const GLASS_SHADER := preload("res://assets/shaders/shell_glass.gdshader")
const TODO_SHADER := preload("res://assets/shaders/shell_todo.gdshader")
const SHOP_SHADER := preload("res://assets/shaders/shopfront.gdshader")
const FACADE_KIT_NAMES := [
	"granite_ashlar",
	"precast_stone",
	"anodized_metal_cassette",
	"hk_mosaic_tile",
	"painted_concrete",
	"plaster",
	"curtain_wall_spandrel",
	"red_brick",
]
const CityGround := preload("res://scripts/city_ground.gd")
const SURFACE_SHADER := preload("res://assets/shaders/pbr_surface.gdshader")
# Which material each road and pavement has, and its paving direction (tools/city/surface_map.py).
const SURFACE_CODE := preload("res://assets/city/ground/surface_code.png")
const PAVING_ANGLE := preload("res://assets/city/ground/paving_angle.png")
const GROUND_MIX := preload("res://assets/city/ground/ground_mix.png")
const WATER_SHADER := preload("res://assets/shaders/pbr_water.gdshader")
const TILT_SHIFT_SHADER := preload("res://assets/shaders/tilt_shift.gdshader")
const LATITUDE := 22.28
const DECLINATION := 12.0 # late April / mid August sun path
const LAMP_POOL := 48
const STREET_KIT := preload("res://assets/city/roads/roam_streets.glb")
# These seven batches are exclusive to build_city.gd's stop_furniture().
const CLASSIC_STOPS := ["44776b", "c5c4aa", "9c6c51", "bbbfa8", "ac483c", "65776a", "397166"]
var _streets: Node3D

# Prebaked VoxelGI + frozen street-corridor ReflectionProbe definitions per block. Empty since the old
# buildings were removed (2026-12-21): baked light must match the buildings, so stage 2 adds its own.
const BLOCK_VOXEL_GI_SPECS := []
const BLOCK_PROBE_SPECS := []

# Surface buckets written by tools/build_city.gd, keyed by their classic colour.
const SURFACES := {
	"backdrop_terrain": {"albedo": Color(0.3, 0.3, 0.28), "rough": 0.95, "pattern": 8},
	"475659": {"albedo": Color(0.29, 0.30, 0.31), "rough": 0.9, "pattern": 1},
	"4d6260": {"albedo": Color(0.29, 0.30, 0.31), "rough": 0.9, "pattern": 1},
	"bdb7a5": {"albedo": Color(0.62, 0.61, 0.59), "rough": 0.88, "pattern": 0},
	"b4ab95": {"albedo": Color(0.62, 0.61, 0.59), "rough": 0.88, "pattern": 0},
	"c1c0aa": {"albedo": Color(0.62, 0.61, 0.59), "rough": 0.85, "pattern": 0},
	"dbd5b8": {"albedo": Color(0.80, 0.80, 0.78), "rough": 0.6, "pattern": 0},
	"d5b261": {"albedo": Color(0.86, 0.66, 0.16), "rough": 0.6, "pattern": 0},
	"d8b768": {"albedo": Color(0.88, 0.70, 0.18), "rough": 0.6, "pattern": 0},
	"a1aba4": {"albedo": Color(0.62, 0.62, 0.62), "rough": 0.3, "pattern": 0, "metal": 1.0},
	"8b9993": {"albedo": Color(0.62, 0.61, 0.59), "rough": 0.9, "pattern": 0},
	"d6d2c4": {"albedo": Color(0.60, 0.58, 0.53), "rough": 0.3, "pattern": 0},  # underpass wall tiles
}

var mode := "classic"
var hour := 17.0
var auto_time := false
var hours_per_second := 1.0/60.0
var wet := 0.0
var tilt_shift_enabled := true
var player_anchor: Node3D
var optics_override: Dictionary = {}
var fog_density_scale := 1.0

var _env_node: WorldEnvironment
var _sun: DirectionalLight3D
var _classic_env: Environment
var _classic_sun := {}
var _pbr_env: Environment
var _sky: ShaderMaterial
var _camera_attributes: CameraAttributesPractical
var _classic_attributes: CameraAttributes
var _building: ShaderMaterial
var _water: ShaderMaterial
var _water_plane: MeshInstance3D
var _shore_lut: ImageTexture
var _shore_range: Vector2
var _surfaces := {}
var _converted := {}
var _roots: Array[Node] = []
var _hidden: Array[Node3D] = []
var _lamp_heads: Array[GeometryInstance3D] = []
var _tunnel_light: StandardMaterial3D
var _lamp_material: StandardMaterial3D
var _lamp_positions := PackedVector3Array()
var _lamps: Array[OmniLight3D] = []
var _lamp_timer := 0.0
var _night := 0.0
var _polished_emissives := {} # instance_id -> {"mat": BaseMaterial3D, "day": float, "night": float}
var _probes: Array[ReflectionProbe] = []
var _voxel_gis: Array[Dictionary] = [] # [{"node": VoxelGI, "day_data": VoxelGIData, "night_data": VoxelGIData}]
var _last_gi_band := -1 # 0=day, 1=twilight, 2=night
var _probe_freeze_frames := 0
var _tilt_shift_quad: MeshInstance3D
var _tilt_shift_mat: ShaderMaterial
var _tilt_shift_cam: Camera3D

func setup(roots: Array[Node], environment: WorldEnvironment, sun: DirectionalLight3D):
	_roots = roots
	_env_node = environment
	_sun = sun
	_classic_env = environment.environment
	for property in ["light_color","light_energy","rotation","shadow_enabled","directional_shadow_max_distance","directional_shadow_mode","shadow_blur","light_angular_distance","directional_shadow_blend_splits","shadow_bias","shadow_normal_bias"]:
		_classic_sun[property] = sun.get(property)
	_build_materials()
	_build_environment()
	for root in _roots:
		if is_instance_valid(root): _init_polished_day_emission(root)
	get_tree().node_added.connect(_on_node_added)

func toggle():
	set_mode("classic" if mode == "pbr" else "pbr")

func set_mode(value: String):
	if value == mode: return
	mode = value
	if mode == "pbr": _apply_pbr()
	else: _apply_classic()
	mode_changed.emit(mode)

func shift_hour(delta_hours: float):
	hour = fposmod(hour + delta_hours, 24.0)
	if mode == "pbr": _update_time()

func clock_text() -> String:
	var minutes := int(hour * 60.0) % (24*60)
	return "%02d:%02d" % [minutes/60, minutes%60]

func _process(delta: float):
	if mode != "pbr": return
	if auto_time: hour = fposmod(hour + delta*hours_per_second, 24.0)
	_update_time()
	if _probe_freeze_frames > 0:
		_probe_freeze_frames -= 1
		if _probe_freeze_frames == 0:
			for rp in _probes:
				if is_instance_valid(rp): rp.update_mode = ReflectionProbe.UPDATE_ONCE
	_lamp_timer -= delta
	if _lamp_timer <= 0:
		_lamp_timer = 0.5
		_update_lamps()

func attach_camera(cam: Camera3D):
	_tilt_shift_cam = cam
	if cam == null: return
	cam.cull_mask = 3
	if is_instance_valid(_tilt_shift_quad):
		_tilt_shift_quad.queue_free()
	var quad := MeshInstance3D.new()
	quad.name = "TiltShiftQuad"
	var qm := QuadMesh.new()
	qm.size = Vector2(2.0, 2.0)
	quad.mesh = qm
	quad.extra_cull_margin = 16384.0
	quad.layers = 2 # Post-process layer: visible to camera (mask 3), hidden from ReflectionProbes (mask 1)
	quad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_tilt_shift_mat = ShaderMaterial.new()
	_tilt_shift_mat.shader = TILT_SHIFT_SHADER
	quad.material_override = _tilt_shift_mat
	quad.visible = (mode == "pbr" and tilt_shift_enabled and DisplayServer.get_name() != "headless")
	cam.add_child(quad)
	_tilt_shift_quad = quad

func set_tilt_shift(enabled: bool):
	tilt_shift_enabled = enabled
	if is_instance_valid(_tilt_shift_quad):
		_tilt_shift_quad.visible = (mode == "pbr" and tilt_shift_enabled and DisplayServer.get_name() != "headless")
	if mode == "pbr":
		_update_time()

func set_optics_override(params: Dictionary):
	optics_override = params.duplicate()
	if optics_override.has("fog_density_scale"):
		fog_density_scale = float(optics_override["fog_density_scale"])

func clear_optics_override():
	optics_override.clear()
	fog_density_scale = 1.0

func night_factor() -> float:
	return _night

func update_tilt_shift(focus_dist_m: float, diorama := false):
	if _tilt_shift_mat == null or not is_instance_valid(_tilt_shift_quad) or not _tilt_shift_quad.visible:
		return
	if not optics_override.is_empty():
		var o := optics_override
		_tilt_shift_mat.set_shader_parameter("focus_distance", float(o.get("focus_distance", clampf(focus_dist_m, 8.0, 2000.0))))
		_tilt_shift_mat.set_shader_parameter("focus_band", float(o.get("focus_band", 24.0)))
		_tilt_shift_mat.set_shader_parameter("focus_y", float(o.get("focus_y", 0.52)))
		_tilt_shift_mat.set_shader_parameter("vertical_tilt", float(o.get("vertical_tilt", 0.55)))
		_tilt_shift_mat.set_shader_parameter("max_blur_px", float(o.get("max_blur_px", 8.0)))
		_tilt_shift_mat.set_shader_parameter("blur_scale", float(o.get("blur_scale", 1.0)))
		_tilt_shift_mat.set_shader_parameter("bokeh_highlight_boost", float(o.get("bokeh_highlight_boost", lerpf(0.75, 1.85, _night))))
		_tilt_shift_mat.set_shader_parameter("saturation_boost", float(o.get("saturation_boost", lerpf(1.22, 1.18, _night))))
		_tilt_shift_mat.set_shader_parameter("contrast_gamma", float(o.get("contrast_gamma", 1.06)))
		_tilt_shift_mat.set_shader_parameter("vignette_strength", float(o.get("vignette_strength", 0.14)))
		_tilt_shift_mat.set_shader_parameter("chroma_shift", float(o.get("chroma_shift", 0.55)))
		return
	var dist := clampf(focus_dist_m, 8.0, 320.0)
	var band := dist * (0.24 if diorama else 0.42)
	var blur_px := (12.0 if diorama else 6.8)
	_tilt_shift_mat.set_shader_parameter("focus_distance", dist)
	_tilt_shift_mat.set_shader_parameter("focus_band", maxf(band, 9.0))
	_tilt_shift_mat.set_shader_parameter("focus_y", 0.52 if diorama else 0.54)
	_tilt_shift_mat.set_shader_parameter("vertical_tilt", 0.72 if diorama else 0.52)
	_tilt_shift_mat.set_shader_parameter("max_blur_px", blur_px)
	_tilt_shift_mat.set_shader_parameter("blur_scale", 1.0)
	_tilt_shift_mat.set_shader_parameter("bokeh_highlight_boost", lerpf(0.75, 1.85, _night))
	_tilt_shift_mat.set_shader_parameter("saturation_boost", lerpf(1.24, 1.18, _night))
	_tilt_shift_mat.set_shader_parameter("contrast_gamma", 1.07)
	_tilt_shift_mat.set_shader_parameter("vignette_strength", 0.16 if diorama else 0.12)
	_tilt_shift_mat.set_shader_parameter("chroma_shift", 0.65)

# --- materials --------------------------------------------------------------

func _ground_maps(m: ShaderMaterial):
	m.set_shader_parameter("use_map", true)
	m.set_shader_parameter("surface_code", SURFACE_CODE)
	m.set_shader_parameter("paving_angle", PAVING_ANGLE)
	m.set_shader_parameter("ground_mix", GROUND_MIX)

func _build_materials():
	_building = ShaderMaterial.new()
	_building.shader = BUILDING_SHADER
	for key in SURFACES:
		var spec: Dictionary = SURFACES[key]
		var m := ShaderMaterial.new()
		m.shader = SURFACE_SHADER
		m.set_shader_parameter("albedo", spec.albedo)
		m.set_shader_parameter("roughness", spec.rough)
		m.set_shader_parameter("metallic", spec.get("metal", 0.0))
		m.set_shader_parameter("pattern", spec.pattern)
		_surfaces[key] = m
	_water = ShaderMaterial.new()
	_water.shader = WATER_SHADER
	for slot in ["wave_a","wave_b"]:
		var noise := FastNoiseLite.new()
		noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
		noise.frequency = 0.012 if slot == "wave_a" else 0.02
		noise.fractal_octaves = 4
		noise.seed = 11 if slot == "wave_a" else 29
		var texture := NoiseTexture2D.new()
		texture.width = 512
		texture.height = 512
		texture.seamless = true
		texture.as_normal_map = true
		texture.bump_strength = 6.0
		texture.generate_mipmaps = true
		texture.noise = noise
		_water.set_shader_parameter(slot, texture)
	_lamp_material = StandardMaterial3D.new()
	_lamp_material.albedo_color = Color(0.85, 0.83, 0.78)
	_lamp_material.emission_enabled = true
	_lamp_material.emission = Color(1.0, 0.78, 0.5)
	_lamp_material.emission_energy_multiplier = 0.0

func _build_environment():
	_pbr_env = Environment.new()
	_pbr_env.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	_sky = ShaderMaterial.new()
	_sky.shader = preload("res://assets/shaders/pbr_sky.gdshader")
	sky.sky_material = _sky
	sky.radiance_size = Sky.RADIANCE_SIZE_256
	sky.process_mode = Sky.PROCESS_MODE_INCREMENTAL # drifting clouds keep the radiance current
	_pbr_env.sky = sky
	_pbr_env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	_pbr_env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	_pbr_env.tonemap_mode = Environment.TONE_MAPPER_AGX
	_pbr_env.tonemap_white = 12.0
	_pbr_env.ssao_enabled = true
	_pbr_env.ssao_radius = 1.6
	_pbr_env.ssao_intensity = 2.2
	_pbr_env.ssao_power = 1.6
	_pbr_env.ssao_detail = 0.6
	_pbr_env.ssil_enabled = true
	_pbr_env.ssil_radius = 6.0
	_pbr_env.ssil_intensity = 0.9
	_pbr_env.ssr_enabled = true
	_pbr_env.ssr_max_steps = 72
	_pbr_env.ssr_fade_in = 0.12
	_pbr_env.ssr_fade_out = 2.5
	_pbr_env.ssr_depth_tolerance = 0.6
	# Bloom: the HDR buffer above ~1.0 (sun disk, glints, lamps, lit windows) bleeds light.
	_pbr_env.glow_enabled = true
	_pbr_env.glow_normalized = true
	for level in 7: _pbr_env.set_glow_level(level, [0.0, 0.3, 0.6, 1.0, 0.8, 0.5, 0.3][level])
	_pbr_env.glow_intensity = 0.8
	_pbr_env.glow_strength = 1.0
	_pbr_env.glow_bloom = 0.03
	_pbr_env.glow_hdr_threshold = 1.0
	_pbr_env.glow_hdr_scale = 2.0
	_pbr_env.glow_hdr_luminance_cap = 24.0
	_pbr_env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	# Eye adaptation: exposure follows scene brightness, so a sunlit plaza, a
	# shaded canyon street and the night city each settle to a readable level.
	_camera_attributes = CameraAttributesPractical.new()
	_camera_attributes.auto_exposure_enabled = true
	_camera_attributes.auto_exposure_scale = 0.17
	_camera_attributes.auto_exposure_speed = 0.6
	_camera_attributes.auto_exposure_min_sensitivity = 60.0
	_camera_attributes.auto_exposure_max_sensitivity = 420.0
	_pbr_env.fog_enabled = true
	_pbr_env.fog_mode = Environment.FOG_MODE_EXPONENTIAL
	_pbr_env.fog_density = 0.0005
	_pbr_env.fog_sky_affect = 0.35
	_pbr_env.fog_aerial_perspective = 0.35
	_pbr_env.fog_sun_scatter = 0.25
	_pbr_env.adjustment_enabled = true
	_pbr_env.adjustment_saturation = 1.15
	_pbr_env.adjustment_contrast = 1.08

# --- mode switching ---------------------------------------------------------

func _apply_pbr():
	if _streets == null:
		_streets = STREET_KIT.instantiate()
		add_child(_streets)
		for mesh in _streets.find_children("*", "MeshInstance3D", true, false):
			mesh.visibility_range_end = 325.0 if mesh.name.begins_with("Bay_") else 475.0
			if mesh.name.begins_with("Paint_"):
				mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			_register_polished_materials(mesh)
	_streets.visible = true
	# Only the static street labels are replaced. Dynamic HUD and stop prompts stay intact.
	for child in _env_node.get_parent().get_children():
		if child is Label3D and child.visible and is_equal_approx(child.pixel_size, .018):
			child.visible = false
			_hidden.append(child)
	for root in _roots:
		if is_instance_valid(root): _convert_tree(root)
	_env_node.environment = _pbr_env
	_classic_attributes = _env_node.camera_attributes
	_env_node.camera_attributes = _camera_attributes
	_sun.shadow_enabled = true
	_sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	_sun.directional_shadow_max_distance = 420.0
	_sun.directional_shadow_split_1 = 0.06
	_sun.directional_shadow_split_2 = 0.18
	_sun.directional_shadow_split_3 = 0.45
	# Plain filtered shadows: a sun angular size switches on PCSS, whose few
	# rotated taps read as speckle on the road and a hard line at each cascade.
	_sun.shadow_blur = 1.0
	_sun.light_angular_distance = 0.0
	_sun.directional_shadow_blend_splits = true
	_sun.shadow_bias = 0.15
	_sun.shadow_normal_bias = 2.5
	RenderingServer.directional_soft_shadow_filter_set_quality(RenderingServer.SHADOW_QUALITY_SOFT_HIGH)
	if _water_plane == null:
		_water_plane = MeshInstance3D.new()
		_water_plane.name = "HarbourWater"
		var plane := PlaneMesh.new()
		plane.size = Vector2(16000, 9000)
		plane.subdivide_width = 32
		plane.subdivide_depth = 32
		_water_plane.mesh = plane
		_water_plane.material_override = _water
		_water_plane.position = Vector3(-280, preload("res://scripts/district.gd").water_level()-0.25, -3000)
		_water_plane.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_set_shore(_water)
		add_child(_water_plane)
	_water_plane.visible = true
	_ensure_lamps()
	_ensure_gi_and_probes()
	for entry in _voxel_gis:
		if is_instance_valid(entry.node): entry.node.visible = true
	for rp in _probes:
		if is_instance_valid(rp): rp.visible = true
	if is_instance_valid(_tilt_shift_quad):
		_tilt_shift_quad.visible = tilt_shift_enabled and DisplayServer.get_name() != "headless"
	_last_gi_band = -1
	_update_time()
	_update_lamps()

# Where the harbour begins, as a z for every x: for the water, and for the ground tiles that also hold the survey's sea.
func _set_shore(m: ShaderMaterial):
	if _shore_lut == null: _make_shore()
	if _shore_lut == null: return
	m.set_shader_parameter("shore_lut", _shore_lut)
	m.set_shader_parameter("shore_range", _shore_range)
	m.set_shader_parameter("use_shore", true)

func _make_shore():
	var coast: Array = preload("res://scripts/district.gd").map_data().get("coast", [])
	if coast.size() < 2: return
	var x0: float = coast[0][0] - 400.0
	var x1: float = coast[-1][0] + 400.0
	var n := 2048
	var img := Image.create(n, 1, false, Image.FORMAT_RF)
	var k := 0
	for i in n:
		var x: float = lerpf(x0, x1, float(i) / (n - 1))
		while k < coast.size() - 2 and x > coast[k + 1][0]: k += 1
		var a: Array = coast[k]
		var b: Array = coast[k + 1]
		var z: float = a[1] if x <= a[0] else (b[1] if x >= b[0] else lerpf(a[1], b[1], (x - a[0]) / (b[0] - a[0])))
		img.set_pixel(i, 0, Color(z, 0, 0))
	_shore_lut = ImageTexture.create_from_image(img)
	_shore_range = Vector2(x0, x1)

func _apply_classic():
	if _streets: _streets.visible = false
	for id in _converted.keys():
		var node: Object = instance_from_id(id)
		if not is_instance_valid(node):
			_converted.erase(id)
			continue
		var saved: Dictionary = _converted[id]
		if node is MeshInstance3D and saved.has("surfaces"):
			for i in saved.surfaces.size(): node.set_surface_override_material(i,saved.surfaces[i])
		if saved.has("multimesh"): node.multimesh = saved.multimesh
		if saved.has("override"): node.material_override = saved.override
	_converted.clear()
	for node in _hidden:
		if is_instance_valid(node): node.visible = true
	_hidden.clear()
	_lamp_heads.clear()
	_env_node.environment = _classic_env
	_env_node.camera_attributes = _classic_attributes
	for property in _classic_sun: _sun.set(property,_classic_sun[property])
	RenderingServer.directional_soft_shadow_filter_set_quality(ProjectSettings.get_setting("rendering/lights_and_shadows/directional_shadow/soft_shadow_filter_quality"))
	if _water_plane: _water_plane.visible = false
	for lamp in _lamps: lamp.visible = false
	for entry in _voxel_gis:
		if is_instance_valid(entry.node): entry.node.visible = false
	for rp in _probes:
		if is_instance_valid(rp): rp.visible = false
	if is_instance_valid(_tilt_shift_quad):
		_tilt_shift_quad.visible = false
	for entry in _polished_emissives.values():
		if is_instance_valid(entry.mat):
			entry.mat.emission_energy_multiplier = entry.day

func _on_node_added(node: Node):
	if mode != "pbr" or not node is GeometryInstance3D: return
	# Converting while a scene is still entering the tree is safe; deferred
	# so meshes assigned right after add_child are also covered.
	call_deferred("_convert_tree",node)

func _convert_tree(root: Node):
	if not is_instance_valid(root): return
	if root is GeometryInstance3D: _convert(root)
	for child in root.find_children("*","GeometryInstance3D",true,false): _convert(child)

# The Blender street kit supplies continuous contact wires and supports through
# the two market bends. Keep the original wire mesh intact for Classic mode.
static func _is_market_wire(p: Vector3) -> bool:
	# Same interval as contact_lines() in tools/city/market_streets.py.
	return p.x > -125 and p.x < 30 and p.z > -215 and p.z < -80

func _outside_market_wires(source: MultiMesh) -> MultiMesh:
	# The dummy rendering backend discards instance transforms.
	if DisplayServer.get_name() == "headless":
		return source
	var kept: Array[Transform3D] = []
	for i in source.instance_count:
		var beam := source.get_instance_transform(i)
		if _is_market_wire(beam.origin):
			continue
		kept.append(beam)
	var result := MultiMesh.new()
	result.transform_format = MultiMesh.TRANSFORM_3D
	result.mesh = source.mesh
	result.instance_count = kept.size()
	for i in kept.size():
		result.set_instance_transform(i, kept[i])
	return result

func _convert(node: GeometryInstance3D):
	if _converted.has(node.get_instance_id()) or node == _water_plane: return
	if node.get_parent() is ShopRooms: return      # brings its own lighting for every hour
	var name := String(node.name)
	if node is MultiMeshInstance3D and name.begins_with("Detail_"):
		var colour := name.trim_prefix("Detail_")
		if colour in CLASSIC_STOPS or colour in ["438f9b","83bdba","807a55","75966b","8da877"]: # sea and trees
			if node.visible:
				node.visible = false
				_hidden.append(node)
			return
		_converted[node.get_instance_id()] = {"override":node.material_override}
		if colour == "48575a" and node.multimesh:
			_converted[node.get_instance_id()]["multimesh"] = node.multimesh
			node.multimesh = _outside_market_wires(node.multimesh)
		if colour == "fff1c8": # underpass ceiling lights, lit day and night
			if _tunnel_light == null:
				_tunnel_light = StandardMaterial3D.new()
				_tunnel_light.albedo_color = Color(1.0, 0.97, 0.9)
				_tunnel_light.emission_enabled = true
				_tunnel_light.emission = Color(1.0, 0.92, 0.78)
				_tunnel_light.emission_energy_multiplier = 6.0
			node.material_override = _tunnel_light
			return
		if colour == "e8ddae":
			node.material_override = _lamp_material
			_lamp_heads.append(node)
			var mm: MultiMesh = node.multimesh
			for i in mm.instance_count: _lamp_positions.append(node.global_transform*mm.get_instance_transform(i).origin)
		else:
			node.material_override = _pbr_from(node.multimesh.mesh.surface_get_material(0) if node.multimesh and node.multimesh.mesh else null, 0.75)
		return
	if node is MeshInstance3D and node.has_meta("ground_surface"): # scripts/city_ground.gd
		var plain: Array = []
		for i in node.mesh.get_surface_count():
			var own: Material = node.get_surface_override_material(i)
			plain.append(own)
			node.set_surface_override_material(i,_ground_material(own.resource_name))
		_converted[node.get_instance_id()] = {"surfaces":plain}
		return
	if node is MeshInstance3D and name.begins_with("Surface_"):
		var key := name.trim_prefix("Surface_")
		if _surfaces.has(key):
			_converted[node.get_instance_id()] = {"override":node.material_override}
			node.material_override = _surfaces[key]
		return
	if node is MeshInstance3D and node.mesh and _is_survey_block(node):
		node.gi_mode = GeometryInstance3D.GI_MODE_STATIC
		if _is_polished_block_mesh(node):
			_register_polished_materials(node)
			_converted[node.get_instance_id()] = {}
			return
		_converted[node.get_instance_id()] = {"override":node.material_override}
		node.material_override = _building
		return
	if node is MeshInstance3D and node.mesh:
		var saved: Array = []
		var changed := false
		for i in node.mesh.get_surface_count():
			var current: Material = node.get_surface_override_material(i)
			saved.append(current)
			var source: Material = current if current else node.mesh.surface_get_material(i)
			var converted := _pbr_from(source, 0.35)
			if converted != source:
				node.set_surface_override_material(i,converted)
				changed = true
		if changed: _converted[node.get_instance_id()] = {"surfaces":saved}

# Ground tiles: the same plain colours as the classic look, in the shader that takes rain and night light.
# Roads and pavements take their material from the official map; nothing here uses a photo or a scan.
func _ground_material(key: String) -> Material:
	if _surfaces.has("ground:"+key): return _surfaces["ground:"+key]
	var spec: Array = CityGround.SURFACES.get(key, CityGround.SURFACES["survey_ground"])
	var m := ShaderMaterial.new()
	m.shader = SURFACE_SHADER
	m.resource_name = key
	m.set_shader_parameter("albedo", spec[0])
	m.set_shader_parameter("roughness", spec[1])
	m.set_shader_parameter("metallic", 1.0 if key == "rail_galvanised" else 0.0)
	m.set_shader_parameter("pattern", CityGround.PATTERNS.get(key,0))
	if key == "survey_ground":
		_set_shore(m)
		m.set_shader_parameter("sea_level", preload("res://scripts/district.gd").water_level())
	if CityGround.PATTERNS.has(key) and key != "deck_asphalt": _ground_maps(m)
	_surfaces["ground:"+key] = m # receives wet updates with the other surfaces
	return m

func _is_survey_block(node: Node) -> bool:
	var parent := node.get_parent()
	while parent:
		if String(parent.name).begins_with("block_"): return true
		if String(parent.name) == "DistrictBlocks": return false
		parent = parent.get_parent()
	return false

func _is_polished_block_mesh(node: MeshInstance3D) -> bool:
	if node.mesh == null or node.mesh.get_surface_count() == 0: return false
	var mat := node.mesh.surface_get_material(0)
	if mat == null: return false
	var mname := String(mat.resource_name)
	# Backdrop tiles also carry seed / height UVs. Their grey placeholder
	# material must receive the skyline shader just like the survey shells.
	return mname not in ["", "SurveyClay", "backdrop_building"]

func _init_polished_day_emission(root: Node):
	for child in root.find_children("*", "MeshInstance3D", true, false):
		if _is_survey_block(child) and _is_polished_block_mesh(child):
			_register_polished_materials(child)
	for entry in _polished_emissives.values():
		if is_instance_valid(entry.mat):
			entry.mat.emission_energy_multiplier = entry.day

var _v3_facades := {}
var _v4_walls := {}
var _v4_glass: ShaderMaterial
var _kit_albedo_arr: Texture2DArray
var _kit_rough_arr: Texture2DArray
var _kit_normal_arr: Texture2DArray

func _load_kit_array(suffix: String) -> Texture2DArray:
	var images: Array[Image] = []
	for preset in FACADE_KIT_NAMES:
		var path := "res://assets/city/materials/facade_kit/%s_%s.png" % [preset, suffix]
		var tex := load(path) as Texture2D
		if tex == null:
			push_warning("RenderModes: missing facade kit texture %s" % path)
			return null
		var img := tex.get_image()
		if img.is_compressed():
			img.decompress()
		if img.get_format() != Image.FORMAT_RGB8:
			img.convert(Image.FORMAT_RGB8)
		img.generate_mipmaps()
		images.append(img)
	var arr := Texture2DArray.new()
	arr.create_from_images(images)
	return arr

func _ensure_facade_kit():
	if _kit_albedo_arr != null:
		return
	_kit_albedo_arr = _load_kit_array("albedo")
	_kit_rough_arr = _load_kit_array("rough")
	_kit_normal_arr = _load_kit_array("normal")

func _get_v3_facade_material(block_name: String) -> ShaderMaterial:
	if _v3_facades.has(block_name):
		return _v3_facades[block_name]
	_ensure_facade_kit()
	var mat := ShaderMaterial.new()
	mat.shader = FACADE_V3_SHADER
	var base := "res://assets/city/facades/%s" % block_name
	var alb := load(base + "_albedo.png")
	var pbr := load(base + "_pbr.png")
	var meta := load(base + "_meta.png")
	var nrm := load(base + "_normal.png")
	var emit := load(base + "_emit_color.png")
	if alb: mat.set_shader_parameter("albedo_tex", alb)
	if pbr: mat.set_shader_parameter("pbr_tex", pbr)
	if meta: mat.set_shader_parameter("meta_tex", meta)
	if nrm: mat.set_shader_parameter("normal_tex", nrm)
	if emit: mat.set_shader_parameter("emit_tex", emit)
	if _kit_albedo_arr: mat.set_shader_parameter("kit_albedo", _kit_albedo_arr)
	if _kit_rough_arr: mat.set_shader_parameter("kit_rough", _kit_rough_arr)
	if _kit_normal_arr: mat.set_shader_parameter("kit_normal", _kit_normal_arr)
	mat.set_shader_parameter("night", _night)
	mat.set_shader_parameter("lit_fraction", _lit_fraction(hour))
	mat.set_shader_parameter("shop_open", 1.0 if hour >= 9.5 and hour < 23.5 else 0.15)
	mat.set_shader_parameter("wet", wet)
	_v3_facades[block_name] = mat
	return mat

const ARCH_WALL_DEFAULTS := {
	"granite_ashlar":          [0.34, 0.04, 0.24],
	"precast_stone":           [0.64, 0.00, 0.22],
	"anodized_metal_cassette": [0.28, 0.82, 0.20],
	"hk_mosaic_tile":          [0.42, 0.02, 0.26],
	"painted_concrete":        [0.84, 0.00, 0.18],
	"plaster":                 [0.82, 0.00, 0.16],
	"curtain_wall_spandrel":   [0.24, 0.55, 0.18],
	"red_brick":               [0.78, 0.00, 0.30],
}

func _get_v4_wall_material(preset: String) -> ShaderMaterial:
	if _v4_walls.has(preset):
		return _v4_walls[preset]
	var p := preset if ARCH_WALL_DEFAULTS.has(preset) else "precast_stone"
	var mat := ShaderMaterial.new()
	mat.shader = ARCH_WALL_V4_SHADER
	var base := "res://assets/city/materials/facade_kit/%s" % p
	var alb := load(base + "_albedo.png")
	var rgh := load(base + "_rough.png")
	var nrm := load(base + "_normal.png")
	if alb: mat.set_shader_parameter("kit_albedo", alb)
	if rgh: mat.set_shader_parameter("kit_rough", rgh)
	if nrm: mat.set_shader_parameter("kit_normal", nrm)
	var defs: Array = ARCH_WALL_DEFAULTS[p]
	mat.set_shader_parameter("base_rough", float(defs[0]))
	mat.set_shader_parameter("base_metal", float(defs[1]))
	mat.set_shader_parameter("normal_depth", float(defs[2]))
	mat.set_shader_parameter("wet", wet)
	_v4_walls[preset] = mat
	return mat

# Stage 2 building shells (tools/city/build_shells.py). Opening = left, right, sill, head as shares of one window cell.
const SHELL_STYLES := {
	"tenement": {"opening": Vector4(0.10, 0.90, 0.28, 0.84), "reveal_m": 0.16, "panes": 3.0, "transom": 0.0},
	"punched":  {"opening": Vector4(0.20, 0.80, 0.24, 0.82), "reveal_m": 0.22, "panes": 2.0, "transom": 0.22},
	"ribbon":   {"opening": Vector4(0.02, 0.98, 0.30, 0.78), "reveal_m": 0.10, "panes": 3.0, "transom": 0.0},
	"ribbon_green": {"opening": Vector4(0.02, 0.98, 0.30, 0.78), "reveal_m": 0.10, "panes": 3.0, "transom": 0.0,
				 "glass_tint": Color(0.10, 0.42, 0.38), "frame_tint": Color(0.30, 0.38, 0.36)},
	"tenement_green": {"opening": Vector4(0.08, 0.92, 0.42, 0.90), "reveal_m": 0.12, "panes": 3.0, "transom": 0.0,
				 "panel_h": 0.34, "panel_tint": Color(0.13, 0.27, 0.23)},
	"curtain":  {"opening": Vector4(0.03, 0.97, 0.06, 0.94), "reveal_m": 0.05, "panes": 1.0, "transom": 0.0,
				 "glass_tint": Color(0.20, 0.28, 0.33), "frame_tint": Color(0.55, 0.57, 0.58)},
	"podium":   {"opening": Vector4(0.08, 0.92, 0.14, 0.86), "reveal_m": 0.26, "panes": 3.0, "transom": 0.2, "lamp_gain": 0.45},
	# Whole panes placed by a landmark's "zones": dark steel strips, and a hall front with yellow-green posts.
	"strip":    {"opening": Vector4(0.0, 1.0, 0.0, 1.0), "reveal_m": 0.0, "panes": 1.0, "transom": 0.0, "curtains": 0.0,
				 "glass_tint": Color(0.20, 0.24, 0.24), "frame_tint": Color(0.12, 0.12, 0.12)},
	"hall":     {"opening": Vector4(0.09, 0.91, 0.0, 1.0), "reveal_m": 0.0, "panes": 1.0, "transom": 0.0, "curtains": 0.0,
				 "glass_tint": Color(0.42, 0.33, 0.20), "frame_tint": Color(0.40, 0.36, 0.24)},
}
# More window looks and the wall materials are data, shared with tools/city/build_shells.py (docs/WALL_MATERIALS.md).
const SHELL_LOOKS_FILE := "res://assets/city/shell_looks.json"
const WALL_MATERIALS_FILE := "res://assets/city/wall_materials.json"
var _wall_tables := {}      # shader tables of the window looks and the wall materials
var _shell_mats := {}
var _todo_mat: ShaderMaterial      # the "TODO: ads", "TODO: shopfronts" ... panels; start the game with "-- --no-todo-marks" to hide them
var _shop_mats := {}   # ShopFront / ShopProp / ShopSign (tools/city/build_frontage.py), keyed by material name and source texture

func _get_shop_material(mname: String, src: Material) -> ShaderMaterial:
	var base := src as BaseMaterial3D
	var sheet: Texture2D = base.albedo_texture if base else null
	var deep: Texture2D = base.emission_texture if base else null
	var key := "%s:%d:%d" % [mname, sheet.get_rid().get_id() if sheet else 0, deep.get_rid().get_id() if deep else 0]
	if _shop_mats.has(key):
		return _shop_mats[key]
	var mat := ShaderMaterial.new()
	mat.shader = SHOP_SHADER
	mat.set_shader_parameter("kind", ["ShopFront", "ShopProp", "ShopSign"].find(mname))
	if sheet: mat.set_shader_parameter("sheet", sheet)
	mat.set_shader_parameter("deep", deep if deep else sheet)
	mat.set_shader_parameter("hour", hour)
	mat.set_shader_parameter("night", _night)
	mat.set_shader_parameter("wet", wet)
	_shop_mats[key] = mat
	return mat

func _load_shell_data():
	var looks := {}
	for key in ["look_open", "look_bars", "look_room", "look_cooler", "look_glass", "look_frame", "look_panel"]:
		var rows := []
		rows.resize(48)
		rows.fill(Color(0, 0, 0) if key in ["look_glass", "look_frame", "look_panel"] else Vector4.ZERO)
		looks[key] = rows
	var defined: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(SHELL_LOOKS_FILE))["looks"]
	for name in defined:
		var l: Dictionary = defined[name]
		var i := int(l["id"])
		var cooler: Array = l.get("cooler", [0, 0, 0])
		looks["look_open"][i] = Vector4(l["opening"][0], l["opening"][1], l["opening"][2], l["opening"][3])
		looks["look_bars"][i] = Vector4(l["reveal_m"], l["panes"], l["transom"], l.get("mullion", 0.03))
		looks["look_room"][i] = Vector4(l.get("panel_h", 0.0), l.get("curtains", 1.0), l.get("lamp_gain", 1.0), l.get("shine", 1.0))
		looks["look_cooler"][i] = Vector4(cooler[0], cooler[1], cooler[2], 0.0)
		looks["look_glass"][i] = Color(String(l.get("glass_tint", "#738287")))
		looks["look_frame"][i] = Color(String(l.get("frame_tint", "#adafad")))
		looks["look_panel"][i] = Color(String(l.get("panel_tint", "#000000")))
	var shape := []
	var tone := []
	var second := []
	shape.resize(32)
	tone.resize(32)
	second.resize(32)
	shape.fill(Vector4.ZERO)
	tone.fill(Vector4(1.0, 0.0, 0.88, 0.0))
	second.fill(Color(1, 1, 1, 1))
	for m in JSON.parse_string(FileAccess.get_file_as_string(WALL_MATERIALS_FILE))["materials"]:
		var id := int(m["id"])
		shape[id] = Vector4(["plain", "stacked", "running", "slats", "courses", "fan", "surround", "round_louvre", "line"].find(m["pattern"]) + (10.0 if m.get("local", false) else 0.0), m["unit"][0], m["unit"][1], m["joint"])
		tone[id] = Vector4(m["joint_shade"], m["variation"], m["roughness"], m["metallic"])
		if m.has("second"):
			var c := Color(m["second"])
			second[id] = Color(c.r, c.g, c.b, m["course"])
	_wall_tables = {"mat_shape": shape, "mat_tone": tone, "mat_second": second}
	_wall_tables.merge(looks)

func _get_curtain_material() -> ShaderMaterial:
	if _shell_mats.has("ShellGlass"):
		return _shell_mats["ShellGlass"]
	var tables := {}
	for key in ["glass_grid", "glass_mirror", "glass_bar", "glass_more"]:
		var rows := []
		rows.resize(16)
		rows.fill(Vector4.ONE if key in ["glass_grid", "glass_more"] else Color.WHITE)
		tables[key] = rows
	for w in JSON.parse_string(FileAccess.get_file_as_string("res://assets/city/curtain_walls.json"))["walls"]:
		var id := int(w["id"])
		tables["glass_grid"][id] = Vector4(w["pane"][0], w["pane"][1], w["bar"][0], w["bar"][1])
		tables["glass_mirror"][id] = Color(String(w["mirror"]))
		tables["glass_bar"][id] = Color(String(w["bar_colour"]))
		tables["glass_more"][id] = Vector4(w["uneven"], w["room"][0], w["room"][1], 1.0 if w.get("lamps", true) else 0.0)
	var mat := ShaderMaterial.new()
	mat.shader = GLASS_SHADER
	for key in tables:
		mat.set_shader_parameter(key, tables[key])
	mat.set_shader_parameter("night", _night)
	mat.set_shader_parameter("lit_fraction", _lit_fraction(hour))
	mat.set_shader_parameter("wet", wet)
	_shell_mats["ShellGlass"] = mat
	return mat

func _get_shell_material(mname: String) -> ShaderMaterial:
	if _wall_tables.is_empty():
		_load_shell_data()
	if _shell_mats.has(mname):
		return _shell_mats[mname]
	var mat := ShaderMaterial.new()
	mat.shader = SHELL_SHADER
	var style := mname.trim_prefix("ShellWindow_")
	# ShellWall, ShellGround and ShellRoof are the same shader with the openings off, so they match the wall around the windows.
	mat.set_shader_parameter("openings_on", 1.0 if SHELL_STYLES.has(style) or style == "look" else 0.0)
	if SHELL_STYLES.has(style):
		for key in SHELL_STYLES[style]:
			mat.set_shader_parameter(key, SHELL_STYLES[style][key])
	for key in _wall_tables:
		mat.set_shader_parameter(key, _wall_tables[key])
	mat.set_shader_parameter("night", _night)
	mat.set_shader_parameter("lit_fraction", _lit_fraction(hour))
	mat.set_shader_parameter("wet", wet)
	_shell_mats[mname] = mat
	return mat

func _get_v4_glass_material() -> ShaderMaterial:
	if _v4_glass != null:
		return _v4_glass
	_v4_glass = ShaderMaterial.new()
	_v4_glass.shader = ARCH_GLASS_V4_SHADER
	_v4_glass.set_shader_parameter("emission_gain", 0.36) # as bright as the windows of the far level (shell_facade)
	_v4_glass.set_shader_parameter("night", _night)
	_v4_glass.set_shader_parameter("lit_fraction", _lit_fraction(hour))
	_v4_glass.set_shader_parameter("wet", wet)
	return _v4_glass

func _register_polished_materials(node: MeshInstance3D):
	for i in node.mesh.get_surface_count():
		var mat := node.mesh.surface_get_material(i)
		if mat == null: continue
		var mname := String(mat.resource_name)
		if mname.begins_with("ArchWallV4_"):
			var preset := mname.substr("ArchWallV4_".length())
			node.set_surface_override_material(i, _get_v4_wall_material(preset))
			continue
		if mname == "ArchGlassV4":
			node.set_surface_override_material(i, _get_v4_glass_material())
			continue
		if mname in ["ShopFront", "ShopProp", "ShopSign"]:
			node.set_surface_override_material(i, _get_shop_material(mname, mat))
			continue
		if mname == "ShellGlass":
			node.set_surface_override_material(i, _get_curtain_material())
			continue
		if mname == "TodoMark":
			if _todo_mat == null:
				_todo_mat = ShaderMaterial.new()
				_todo_mat.shader = TODO_SHADER
				_todo_mat.set_shader_parameter("show", not OS.get_cmdline_user_args().has("--no-todo-marks"))
			node.set_surface_override_material(i, _todo_mat)
			continue
		if mname.begins_with("ShellWindow_") or mname in ["ShellWall", "ShellGround", "ShellRoof"]:
			node.set_surface_override_material(i, _get_shell_material(mname))
			continue
		if mname.begins_with("FacadeV3_"):
			var block_name := mname.substr("FacadeV3_".length())
			node.set_surface_override_material(i, _get_v3_facade_material(block_name))
			continue
		if not mat is BaseMaterial3D: continue
		var bm := mat as BaseMaterial3D
		if not bm.emission_enabled: continue
		var mid := bm.get_instance_id()
		if _polished_emissives.has(mid): continue
		var day_e := 0.0
		var night_e := 2.2
		if mname.begins_with("ArchSoffitGlowV4"):
			day_e = 0.0
			night_e = 2.8
		elif mname.begins_with("HK_HorizSigns_Shopfronts"):
			day_e = 0.20
			night_e = 1.65
		elif mname.begins_with("HK_HorizSigns_Ads"):
			day_e = 0.14
			night_e = 1.35
		elif mname.begins_with("HK_BladeSigns") or mname.begins_with("HK_HorizSigns"):
			day_e = 0.25
			night_e = 2.4
		elif mname.begins_with("HK_BambooScaffolding"):
			day_e = 0.0
			night_e = 0.9
		elif mname.begins_with("CraneBeacon"):
			day_e = 4.0
			night_e = 6.0
		elif mname in ["Transit_Wayfinding", "Transit_District"]:
			day_e = 0.32
			night_e = 1.65
		elif mname == "Transit_Display":
			day_e = 0.29
			night_e = 0.86
		elif mname == "Transit_Pedestrian":
			day_e = 1.4
			night_e = 1.8
		elif mname == "Market_Lantern":
			day_e = 0.42
			night_e = 3.0
		elif mname == "Transit_Lighting":
			night_e = 3.1
		elif mname.begins_with("Facade_block_-2_-2"):
			# Keep the arcade displays readable in the deep shadow of the towers.
			day_e = 0.24
			night_e = 1.95
		elif mname.begins_with("Facade_"):
			day_e = 0.0
			night_e = 2.4
		_polished_emissives[mid] = {"mat": bm, "day": day_e, "night": night_e}

var _cache := {}
func _pbr_from(source: Material, roughness: float) -> Material:
	if source == null: return source
	if _cache.has(source): return _cache[source]
	var result: Material = source
	if source is ShaderMaterial and source.shader == TOON_SHADER:
		var m := StandardMaterial3D.new()
		var paint: Color = source.get_shader_parameter("paint")
		m.albedo_color = paint
		m.roughness = roughness
		result = m
	elif source is BaseMaterial3D and source.diffuse_mode == BaseMaterial3D.DIFFUSE_TOON:
		var m: BaseMaterial3D = source.duplicate()
		m.diffuse_mode = BaseMaterial3D.DIFFUSE_BURLEY
		m.specular_mode = BaseMaterial3D.SPECULAR_SCHLICK_GGX
		result = m
	_cache[source] = result
	return result

# --- time of day ------------------------------------------------------------

func sun_vector(at_hour: float) -> Vector3:
	var lat := deg_to_rad(LATITUDE)
	var dec := deg_to_rad(DECLINATION)
	var h := deg_to_rad((at_hour-12.0)*15.0)
	var east := -cos(dec)*sin(h)
	var north := cos(lat)*sin(dec)-sin(lat)*cos(dec)*cos(h)
	var up := sin(lat)*sin(dec)+cos(lat)*cos(dec)*cos(h)
	return Vector3(east,up,-north).normalized()

func _blend(e: float, night: Color, twilight: Color, golden: Color, day: Color) -> Color:
	if e < -6.0: return night.lerp(twilight, smoothstep(-14.0,-6.0,e))
	if e < 4.0: return twilight.lerp(golden, smoothstep(-6.0,4.0,e))
	return golden.lerp(day, smoothstep(4.0,24.0,e))

func _update_time():
	var dir := sun_vector(hour)
	var e := rad_to_deg(asin(clampf(dir.y,-1,1)))
	_night = 1.0-smoothstep(-5.0,6.0,e)
	_sky.set_shader_parameter("zenith_color", _blend(e,Color(0.012,0.016,0.04),Color(0.08,0.12,0.26),Color(0.22,0.34,0.60),Color(0.22,0.40,0.72)))
	_sky.set_shader_parameter("horizon_color", _blend(e,Color(0.06,0.05,0.07),Color(0.70,0.40,0.30),Color(0.98,0.68,0.42),Color(0.74,0.80,0.86)))
	_sky.set_shader_parameter("ground_color", _blend(e,Color(0.02,0.02,0.03),Color(0.10,0.10,0.12),Color(0.25,0.22,0.2),Color(0.32,0.33,0.34)))
	_sky.set_shader_parameter("sun_tint", _blend(e,Color(0.5,0.6,0.9),Color(1.0,0.45,0.25),Color(1.0,0.72,0.48),Color(1.0,0.96,0.9)))
	_sky.set_shader_parameter("sun_dir", dir)
	_sky.set_shader_parameter("sun_disk_energy", lerpf(18.0,60.0,smoothstep(0.0,25.0,e)))
	_sky.set_shader_parameter("night", _night)
	_sky.set_shader_parameter("city_glow", Color(0.30,0.18,0.12))
	_sky.set_shader_parameter("sky_energy", lerpf(1.0,0.7,_night))
	var fog := _blend(e,Color(0.08,0.075,0.10),Color(0.30,0.30,0.38),Color(0.86,0.70,0.56),Color(0.80,0.79,0.76))
	_pbr_env.fog_light_color = fog
	var base_fog := lerpf(0.00026,0.0007,_night)
	_pbr_env.fog_density = base_fog * (0.35 if tilt_shift_enabled else 1.0) * fog_density_scale
	_pbr_env.ambient_light_sky_contribution = lerpf(0.6,0.45,_night)
	_pbr_env.ambient_light_color = Color(0.42,0.33,0.27).lerp(Color(0.62,0.58,0.52),1.0-_night)
	_pbr_env.ambient_light_energy = lerpf(1.0,0.85,_night) # city glow off low cloud
	_pbr_env.tonemap_exposure = 1.0
	_pbr_env.glow_intensity = lerpf(0.55,0.9,_night)
	_camera_attributes.auto_exposure_max_sensitivity = lerpf(420.0,640.0,_night) # let the eye open up at night
	if e > -4.0:
		_sun.look_at_from_position(Vector3.ZERO,-dir,Vector3.UP if absf(dir.y)<.99 else Vector3.FORWARD)
		_sun.light_color = _blend(e,Color(0.5,0.6,0.9),Color(1.0,0.5,0.32),Color(1.0,0.74,0.5),Color(1.0,0.96,0.9))
		_sun.light_energy = lerpf(0.0,2.2,smoothstep(-4.0,18.0,e))
	else:
		# Moonlight from the south-east keeps night silhouettes readable.
		_sun.look_at_from_position(Vector3.ZERO,-Vector3(0.45,0.75,0.5).normalized(),Vector3.UP)
		_sun.light_color = Color(0.55,0.65,0.95)
		_sun.light_energy = 0.07
	var lit := _lit_fraction(hour)
	var s_open := 1.0 if hour>=9.5 and hour<23.5 else 0.15
	_building.set_shader_parameter("night",_night)
	_building.set_shader_parameter("lit_fraction",lit)
	_building.set_shader_parameter("wet",wet)
	for v3m in _v3_facades.values():
		v3m.set_shader_parameter("night", _night)
		v3m.set_shader_parameter("lit_fraction", lit)
		v3m.set_shader_parameter("shop_open", s_open)
		v3m.set_shader_parameter("wet", wet)
	for v4w in _v4_walls.values():
		v4w.set_shader_parameter("wet", wet)
	if _v4_glass != null:
		_v4_glass.set_shader_parameter("night", _night)
		_v4_glass.set_shader_parameter("lit_fraction", lit)
		_v4_glass.set_shader_parameter("wet", wet)
	for sm in _shell_mats.values():
		sm.set_shader_parameter("night", _night)
		sm.set_shader_parameter("lit_fraction", lit)
		sm.set_shader_parameter("wet", wet)
	for shm in _shop_mats.values():
		shm.set_shader_parameter("hour", hour)
		shm.set_shader_parameter("night", _night)
		shm.set_shader_parameter("wet", wet)
	ShopRooms.set_night(_night)
	for m in _surfaces.values(): m.set_shader_parameter("wet",wet)
	_water.set_shader_parameter("night",_night)
	_lamp_material.emission_energy_multiplier = 4.0*_night
	for entry in _polished_emissives.values():
		if is_instance_valid(entry.mat):
			entry.mat.emission_energy_multiplier = lerpf(entry.day, entry.night, _night)
	_sync_gi_and_probes_for_time()

# --- Prebaked VoxelGI + street-corridor ReflectionProbes --------------------

func _ensure_gi_and_probes():
	if DisplayServer.get_name() == "headless": return
	if _probes.is_empty():
		for sp in BLOCK_PROBE_SPECS:
			var rp := ReflectionProbe.new()
			rp.name = sp[0]
			rp.position = sp[1]
			rp.size = sp[2]
			rp.box_projection = true
			rp.interior = false
			rp.enable_shadows = true
			rp.cull_mask = 1 # Exclude post-process TiltShiftQuad on layer 2
			rp.blend_distance = 12.0
			rp.max_distance = 220.0
			rp.ambient_mode = ReflectionProbe.AMBIENT_ENVIRONMENT
			rp.update_mode = ReflectionProbe.UPDATE_ONCE
			add_child(rp)
			_probes.append(rp)
	if _voxel_gis.is_empty():
		for spec in BLOCK_VOXEL_GI_SPECS:
			var vgi := VoxelGI.new()
			vgi.name = "VoxelGI_" + spec.block
			vgi.position = spec.pos
			vgi.size = spec.size
			vgi.subdiv = spec.get("subdiv", VoxelGI.SUBDIV_256)
			add_child(vgi)
			var day_data: VoxelGIData = load(spec.day_res) if ResourceLoader.exists(spec.day_res) else null
			var night_data: VoxelGIData = load(spec.night_res) if ResourceLoader.exists(spec.night_res) else null
			if day_data == null and not _roots.is_empty() and is_instance_valid(_roots[0]):
				vgi.bake(_roots[0], false)
				day_data = vgi.data
			for d in [day_data, night_data]:
				if d != null:
					d.use_two_bounces = true
					d.propagation = 0.72
					d.dynamic_range = 4.0
					d.bias = 1.4
					d.normal_bias = 0.8
			vgi.data = day_data
			_voxel_gis.append({"node": vgi, "day_data": day_data, "night_data": night_data})

func _sync_gi_and_probes_for_time():
	if _voxel_gis.is_empty() and _probes.is_empty(): return
	var band := 2 if _night > 0.55 else (1 if _night > 0.15 else 0)
	for entry in _voxel_gis:
		var vgi: VoxelGI = entry.node
		if not is_instance_valid(vgi): continue
		var target_data: VoxelGIData = entry.night_data if (band == 2 and entry.night_data != null) else entry.day_data
		if target_data != null and vgi.data != target_data:
			vgi.data = target_data
		if vgi.data != null:
			vgi.data.energy = lerpf(1.25, 1.55, _night)
	if band != _last_gi_band:
		_last_gi_band = band
		for rp in _probes:
			if is_instance_valid(rp) and rp.visible:
				rp.update_mode = ReflectionProbe.UPDATE_ALWAYS
		_probe_freeze_frames = 3

func _lit_fraction(h: float) -> float:
	if h < 5.0: return lerpf(0.22,0.08,h/5.0)
	if h < 7.0: return 0.14
	if h < 17.0: return 0.10
	if h < 19.5: return lerpf(0.25,0.62,(h-17.0)/2.5)
	if h < 23.0: return 0.62
	return lerpf(0.62,0.22,h-23.0)

# --- street lights ----------------------------------------------------------

func _ensure_lamps():
	if not _lamps.is_empty(): return
	for i in LAMP_POOL:
		var light := OmniLight3D.new()
		light.light_color = Color(1.0,0.80,0.58)
		light.omni_range = 38.0
		light.omni_attenuation = 1.4
		light.light_energy = 0.0
		light.shadow_enabled = false
		light.visible = false
		add_child(light)
		_lamps.append(light)

func _update_lamps():
	var on := _night > 0.25 and mode == "pbr"
	var centre := player_anchor.global_position if is_instance_valid(player_anchor) else Vector3.ZERO
	if not on or _lamp_positions.is_empty():
		for lamp in _lamps: lamp.visible = false
		return
	var order: Array = []
	for i in _lamp_positions.size():
		var d := _lamp_positions[i].distance_squared_to(centre)
		if d < 260.0*260.0: order.append(Vector2(d,i))
	order.sort()
	for k in _lamps.size():
		var lamp := _lamps[k]
		if k < order.size():
			lamp.visible = true
			lamp.global_position = _lamp_positions[int(order[k].y)]-Vector3(0,0.5,0)
			lamp.light_energy = 16.0*_night
		else: lamp.visible = false
