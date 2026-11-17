extends RefCounted
# Material/atmosphere changes never rebuild or duplicate geometry.
static func apply(city: Node, environment: WorldEnvironment, sun: DirectionalLight3D, look: String, night: bool):
	var materials: Array[ShaderMaterial]=[]
	for kind in 3:
		var material:=ShaderMaterial.new()
		material.shader=load("res://assets/shaders/city_atlas.gdshader")
		material.set_shader_parameter("atlas",load("res://assets/city/materials/atlas_%s.png"%look))
		material.set_shader_parameter("surface_kind",kind)
		material.set_shader_parameter("night",1.0 if night else 0.0)
		material.set_shader_parameter("painterly",look=="b")
		materials.append(material)
	for mesh in city.find_children("*","MeshInstance3D",true,false):
		var kind:=0 if mesh.name.begins_with("Facade") else (2 if mesh.name.begins_with("Signs") else 1)
		mesh.material_override=materials[kind]
		mesh.visibility_range_end=220
	var env:=Environment.new()
	env.background_mode=Environment.BG_SKY
	var sky:=Sky.new()
	var sky_material:=ProceduralSkyMaterial.new()
	sky_material.sky_top_color=Color("101a36") if night else Color("5789b2")
	sky_material.sky_horizon_color=Color("445163") if night else Color("d3d3be")
	sky_material.ground_bottom_color=Color("172431") if night else Color("85877b")
	sky.sky_material=sky_material
	env.sky=sky
	env.ambient_light_source=Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy=.45 if night else .35
	env.tonemap_mode=Environment.TONE_MAPPER_FILMIC
	env.fog_enabled=true
	env.fog_density=.00035
	env.fog_light_color=Color("27364d") if night else Color("bbc4bd")
	environment.environment=env
	sun.light_color=Color("9bb8e0") if night else Color("ffe2b5")
	sun.light_energy=.35 if night else 1.2
	sun.directional_shadow_max_distance=180
