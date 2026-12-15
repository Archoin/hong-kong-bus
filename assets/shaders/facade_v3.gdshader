shader_type spatial;
// Unified Tier-1 Hong Kong PBR Facade & Stylized Window Shader (v3.1).
// Implements docs/ART_STYLE_GUIDE.md:
//   - Clean, smooth, dirt-free PBR architectural exteriors (low normal bump, strong roughness/metal contrast)
//   - Simple & stylized upper-floor windows: crisp reflective tinted glass by day,
//     warm cozy suite-grouped glow with minimal stylized blinds at night
//   - Comical stylized ground-floor shopfronts painted in the compact atlas (zero extra triangles)
render_mode cull_back, depth_draw_opaque;

// Per-block compact atlas maps
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D pbr_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D meta_tex : hint_default_black, filter_nearest, repeat_disable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D emit_tex : source_color, hint_default_black, filter_linear_mipmap_anisotropic, repeat_disable;

// Shared Tier-1 HK Building Kit (8 seamless 512x512 PBR presets)
uniform sampler2DArray kit_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray kit_rough : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray kit_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;

// Live game-clock & weather uniforms (driven by scripts/render_modes.gd)
uniform float night : hint_range(0.0, 1.0) = 0.0;
uniform float lit_fraction : hint_range(0.0, 1.0) = 0.55;
uniform float shop_open : hint_range(0.0, 1.0) = 1.0;
uniform float wet : hint_range(0.0, 1.0) = 0.0;
uniform float emission_gain = 0.74;
uniform float detail_normal_strength : hint_range(0.0, 2.0) = 0.24;
uniform float detail_fade_distance = 360.0;

varying vec3 wpos;
varying vec3 wnrm;

// Metric tile repeat sizes (meters) matching assets/city/materials/facade_kit/materials.json
const float TILE_SCALES[8] = float[8](2.4, 2.8, 2.4, 1.2, 3.2, 2.5, 2.4, 1.6);

float hash12(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 n = normalize(wnrm);
	float dist = length(VERTEX);
	float detail_fade = 1.0 - smoothstep(detail_fade_distance * 0.60, detail_fade_distance, dist);

	vec3 alb_base = texture(albedo_tex, UV).rgb;
	vec3 pbr = texture(pbr_tex, UV).rgb;
	vec4 meta = texture(meta_tex, UV);
	vec3 nrm_macro = texture(normal_tex, UV).rgb * 2.0 - 1.0;
	vec3 sign_emit = texture(emit_tex, UV).rgb;

	float base_rough = pbr.r;
	float base_metal = pbr.g;
	// Sharp anti-aliased glass edge (thresholded inside pure glass pixels so bilinear filtering
	// never bleeds blue window fringes onto surrounding stone/metal mullions!)
	float fw_g = max(fwidth(pbr.b), 0.015);
	float glass_mask = smoothstep(0.56 - fw_g, 0.56 + fw_g, pbr.b);

	// World-space metric wall coordinates + guaranteed world-aligned tangent basis
	vec2 wall_m;
	vec3 wall_right_ws;
	vec3 wall_up_ws;
	if (abs(n.y) < 0.65) {
		vec2 t2 = normalize(vec2(n.z, -n.x) + vec2(1e-5));
		wall_right_ws = vec3(t2.x, 0.0, t2.y);
		wall_up_ws = vec3(0.0, 1.0, 0.0);
		wall_m = vec2(dot(wpos.xz, t2), wpos.y);
	} else {
		wall_right_ws = vec3(1.0, 0.0, 0.0);
		wall_up_ws = vec3(0.0, 0.0, 1.0);
		wall_m = wpos.xz;
	}

	int mat_idx = int(clamp(round(meta.r * 7.0), 0.0, 7.0));
	float tile_scale = TILE_SCALES[mat_idx];
	vec3 kit_uv = vec3(wall_m / tile_scale, float(mat_idx));

	float k_alb = texture(kit_albedo, kit_uv).r;
	float k_rough = texture(kit_rough, kit_uv).r;
	vec3 k_nrm = texture(kit_normal, kit_uv).rgb * 2.0 - 1.0;

	// Clean, subtle architectural surface (no ugly dark grid wallpaper)
	float alb_mod = mix(1.0, k_alb / 0.97, detail_fade * 0.35);
	vec3 wall_albedo = clamp(alb_base * alb_mod, vec3(0.0), vec3(1.0));
	float wall_rough = clamp(mix(base_rough, (base_rough * 0.65 + k_rough * 0.35), detail_fade), 0.10, 0.96);
	float wall_metal = base_metal;

	// World-aligned normal perturbation (immune to rotated Central street grid / UV flips!)
	float det_w = detail_normal_strength * detail_fade * (1.0 - glass_mask);
	vec3 n_ws = normalize(n + wall_right_ws * (k_nrm.x * det_w) + wall_up_ws * (k_nrm.y * det_w));

	// Fresnel reflection factor
	vec3 v_ws = normalize(CAMERA_POSITION_WORLD - wpos);
	float ndotv = clamp(dot(n, v_ws), 0.0, 1.0);
	float fresnel = 0.05 + 0.90 * pow(1.0 - ndotv, 4.2);

	vec3 final_albedo = wall_albedo;
	float final_rough = wall_rough;
	float final_metal = wall_metal;
	// Vivid bilingual shopfront fascias & comical signage glow warmly at night (and softly in shaded streets by day)
	vec3 final_emit = sign_emit * mix(0.28, 1.75, night) * mix(0.30, 1.0, shop_open);

	if (glass_mask > 0.01) {
		float suite_id = meta.g;
		float win_kind = meta.b;
		float lit_thresh = meta.a;
		bool is_retail = win_kind > 0.66;
		bool is_office = win_kind < 0.33;

		float effective_lit = is_retail ? mix(0.22, 0.95, shop_open) : lit_fraction;
		float is_lit = step(lit_thresh, effective_lit) * step(0.02, lit_thresh);

		float r_suite = hash12(vec2(floor(suite_id * 63.0), floor(win_kind * 11.0) + 3.1));
		float r_warm = hash12(vec2(floor(suite_id * 41.0) + 7.3, 19.7));

		// Warm cozy Hong Kong night palette (rich amber/gold dominant, never blown-out flat white!)
		vec3 warm_amber = vec3(1.00, 0.58, 0.20);
		vec3 warm_gold  = vec3(1.00, 0.72, 0.34);
		vec3 warm_cream = vec3(1.00, 0.84, 0.54);
		vec3 soft_ivory = vec3(0.92, 0.90, 0.78);
		vec3 lamp_col;
		if (is_retail) {
			lamp_col = mix(warm_amber, warm_gold, step(0.45, r_warm));
		} else if (is_office) {
			// 85% warm gold/amber/cream + 15% soft warm ivory for authentic cozy HK night
			lamp_col = r_warm < 0.45 ? warm_gold : (r_warm < 0.85 ? warm_cream : soft_ivory);
		} else {
			lamp_col = mix(warm_amber, warm_gold, step(0.50, r_warm));
		}

		// Clean stylized interior depth: soft cosine vertical falloff (no hard seam wrap on tall podium windows!)
		float fl_h = is_retail ? 4.4 : (is_office ? 3.5 : 3.2);
		float vy = fract(wall_m.y / fl_h);
		float soft_grad = 0.62 + 0.38 * sin(vy * 3.14159);
		float blind_drop = mix(0.62, 0.86, fract(r_suite * 3.7));
		float has_blinds = step(0.52, r_suite) * step(blind_drop, vy) * (is_retail ? 0.0 : 1.0);
		float blind_shade = mix(1.0, 0.45 + 0.08 * sin(wall_m.y * 40.0), has_blinds);

		// Day: crisp reflective architectural glass with subtle Fresnel sky sheen (never dead pitch-black!)
		vec3 sky_sheen = mix(vec3(0.08, 0.11, 0.14), vec3(0.32, 0.44, 0.58), fresnel);
		vec3 day_glass = is_retail ? alb_base * 0.86 : mix(alb_base * 0.45, sky_sheen, 0.38);
		// Subtle horizontal suite brightness variation so adjacent lit floors look alive
		float suite_lum = 0.52 + 0.48 * fract(r_suite * 1.93);
		float intensity = suite_lum * soft_grad * blind_shade;
		float active_glow = is_lit * (night * intensity + (is_retail ? 0.06 * shop_open : 0.0));

		vec3 win_albedo = mix(day_glass, is_retail ? alb_base : lamp_col * 0.72, clamp(active_glow * 0.50, 0.0, 0.65));
		vec3 win_emit = (is_retail ? max(alb_base, vec3(0.26, 0.20, 0.14)) * lamp_col : lamp_col) * active_glow * (1.0 - fresnel * 0.38) * emission_gain;

		float glass_rough = clamp(min(base_rough, 0.055), 0.03, 0.06);
		float glass_metal = mix(0.10, 0.38, fresnel);

		final_albedo = mix(wall_albedo, win_albedo, glass_mask);
		final_rough = mix(wall_rough, glass_rough, glass_mask);
		final_metal = mix(wall_metal, glass_metal, glass_mask);
		final_emit = mix(final_emit, max(final_emit, win_emit), glass_mask);
	}

	// Wet facades after rain
	final_rough = mix(final_rough, final_rough * 0.35, wet * step(n.y, 0.55));
	final_albedo *= mix(1.0, 0.80, wet * (1.0 - glass_mask));

	ALBEDO = final_albedo;
	ROUGHNESS = final_rough;
	METALLIC = final_metal;
	SPECULAR = mix(0.5, 0.85, glass_mask);
	NORMAL = normalize((VIEW_MATRIX * vec4(n_ws, 0.0)).xyz);
	NORMAL_MAP = normalize(vec3(nrm_macro.xy * 0.45, max(0.2, nrm_macro.z))) * 0.5 + 0.5;
	NORMAL_MAP_DEPTH = 0.65;
	EMISSION = final_emit;
}
