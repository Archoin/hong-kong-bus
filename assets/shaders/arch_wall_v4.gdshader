shader_type spatial;
// Clean High-Resolution Bay-Aligned Architectural Wall Shader (v4).
// Uses crisp 512x512 seamless Tier-1 PBR textures mapped directly to bay-aligned mesh UVs
// (so every stone/granite/metal seam aligns 100% with window sills, piers, and corners)
// tinted cleanly by vertex COLOR.rgb (zero blurry 10 px/m per-block atlas!).
render_mode cull_back, depth_draw_opaque;

uniform sampler2D kit_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D kit_rough : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D kit_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;

uniform float base_rough : hint_range(0.05, 0.98) = 0.55;
uniform float base_metal : hint_range(0.0, 1.0) = 0.0;
uniform float normal_depth : hint_range(0.0, 1.0) = 0.28;
uniform float wet : hint_range(0.0, 1.0) = 0.0;

void fragment() {
	float k_alb = texture(kit_albedo, UV).r;
	float k_rgh = texture(kit_rough, UV).r;
	vec3 k_nrm = texture(kit_normal, UV).rgb;

	// Clean architectural micro-variation without grime or noisy dark grid lines
	float alb_mod = mix(1.0, k_alb / 0.96, 0.36);
	vec3 alb = clamp(COLOR.rgb * alb_mod, vec3(0.0), vec3(1.0));
	float rgh = clamp(mix(base_rough, k_rgh, 0.40), 0.12, 0.95);

	// Wet facades after rain
	rgh = mix(rgh, rgh * 0.35, wet);
	alb *= mix(1.0, 0.80, wet);

	ALBEDO = alb;
	ROUGHNESS = rgh;
	METALLIC = base_metal;
	SPECULAR = mix(0.5, 0.78, base_metal);
	NORMAL_MAP = k_nrm;
	NORMAL_MAP_DEPTH = normal_depth;
}
