shader_type spatial;
// Unified Tier-1 Hong Kong PBR Facade & Interior-Mapping Window Shader (v3).
// Combines:
//   1. Compact per-block atlas (<=4096x4096) for zone layout, tints, frames, signage
//   2. Shared high-res tiling PBR material library (Texture2DArray, 8 HK presets)
//      sampled in world-space metric wall coordinates for crisp street-level detail
//   3. Zero-geometry fragment-shader interior mapping (recessed 3D rooms, ceiling
//      light strips, blinds/curtains, back-wall parallax) with true Fresnel glass
//   4. Coherent floor/suite-grouped night lighting driven live by render_modes.gd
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
uniform float emission_gain = 1.05;
uniform float detail_normal_strength : hint_range(0.0, 2.0) = 0.80;
uniform float detail_fade_distance = 420.0;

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

vec3 shade_interior(
	vec2 wall_m,
	vec2 ray,
	float suite_id,
	float win_kind,
	float is_lit,
	vec3 glass_tint,
	out vec3 interior_emit
) {
	// win_kind: <0.33 office, 0.33..0.66 residential, >0.66 retail/lobby
	bool is_office = win_kind < 0.33;
	bool is_retail = win_kind > 0.66;

	float room_w = is_retail ? 4.2 : (is_office ? 3.2 : 2.6);
	float room_h = is_retail ? 4.4 : (is_office ? 3.5 : 3.0);
	float room_depth = is_retail ? 0.68 : (is_office ? 0.56 : 0.48);

	vec2 cell = fract(vec2(wall_m.x / room_w, wall_m.y / room_h));
	float r_suite = hash12(vec2(floor(suite_id * 63.0), floor(win_kind * 11.0) + 3.1));
	float r_warm = hash12(vec2(floor(suite_id * 41.0) + 7.3, 19.7));

	// Virtual room box intersection (inward ray = -view_wall -> step = cell - ray * t)
	float t_ceil = (ray.y < -0.001) ? (1.0 - cell.y) / (-ray.y) : 99.0;
	float t_floor = (ray.y > 0.001) ? cell.y / ray.y : 99.0;
	float t_side = (ray.x < -0.001) ? (1.0 - cell.x) / (-ray.x)
		: ((ray.x > 0.001) ? cell.x / ray.x : 99.0);
	float t_hit = min(room_depth, min(min(t_ceil, t_floor), t_side));
	float depth_norm = clamp(t_hit / max(room_depth, 0.01), 0.0, 1.0);
	vec2 hit_xy = clamp(cell - ray * t_hit, vec2(0.0), vec2(1.0));

	// Interior light color temperature by occupancy type
	vec3 lamp_col;
	if (is_office) {
		// Modern HK office: crisp neutral-cool white with occasional warm executive suite
		lamp_col = mix(vec3(0.82, 0.90, 1.0), vec3(1.0, 0.86, 0.68), smoothstep(0.62, 0.82, r_warm));
	} else if (is_retail) {
		// Shop/lobby: warm golden showcase lighting
		lamp_col = mix(vec3(1.0, 0.82, 0.56), vec3(1.0, 0.92, 0.78), step(0.68, r_warm));
	} else {
		// Residential flat: warm tungsten or HK domestic fluorescent
		lamp_col = mix(vec3(1.0, 0.76, 0.48), vec3(0.86, 0.92, 1.0), step(0.74, r_warm));
	}

	vec3 wall_base = is_office ? vec3(0.46, 0.48, 0.50)
		: (is_retail ? vec3(0.54, 0.46, 0.36) : vec3(0.52, 0.46, 0.38));
	vec3 room_col = wall_base * (0.42 + 0.58 * (1.0 - depth_norm * 0.65));
	float light_boost = 0.0;

	if (t_hit >= room_depth - 0.001) {
		// Back wall: subtle furniture/desk/shelf silhouette in lower 38%
		float furn = step(hit_xy.y, 0.36) * (0.55 + 0.45 * step(0.45, fract(hit_xy.x * 3.0 + r_suite)));
		room_col *= mix(0.88, 0.52, furn);
		light_boost = mix(0.48, 0.78, smoothstep(0.15, 0.85, hit_xy.y));
	} else if (t_hit == t_ceil) {
		// Ceiling plane with recessed linear light strips (office/retail) or central fixture
		float z_u = depth_norm;
		float strip = 0.0;
		if (is_office || is_retail) {
			float s1 = smoothstep(0.14, 0.20, z_u) * (1.0 - smoothstep(0.32, 0.38, z_u));
			float s2 = smoothstep(0.56, 0.62, z_u) * (1.0 - smoothstep(0.74, 0.80, z_u));
			float x_gap = smoothstep(0.08, 0.14, hit_xy.x) * (1.0 - smoothstep(0.86, 0.92, hit_xy.x));
			strip = clamp((s1 + s2) * x_gap, 0.0, 1.0);
		} else {
			vec2 d = vec2(hit_xy.x - 0.5, z_u - 0.45);
			strip = 1.0 - smoothstep(0.14, 0.24, length(d));
		}
		room_col = mix(wall_base * 0.75, vec3(1.0), strip * 0.85);
		light_boost = mix(0.62, 1.55, strip);
	} else if (t_hit == t_floor) {
		room_col = wall_base * 0.28;
		light_boost = 0.24;
	} else {
		// Side partition wall
		room_col = wall_base * (0.48 + 0.25 * hit_xy.y);
		light_boost = mix(0.35, 0.68, hit_xy.y);
	}

	// Venetian blinds / partial curtains near front glass (deterministic per suite)
	float blind_drop = mix(0.62, 0.92, fract(r_suite * 3.7));
	float has_blinds = step(0.42, r_suite) * step(blind_drop, cell.y);
	float slat = 0.78 + 0.22 * sin(wall_m.y * 42.0);
	vec3 blind_col = mix(vec3(0.76, 0.75, 0.72), vec3(0.55, 0.53, 0.50), r_warm * 0.5) * slat;
	room_col = mix(room_col, blind_col, has_blinds * 0.78);
	light_boost *= mix(1.0, 0.38, has_blinds);

	// Daytime interior looks deep and shaded behind tinted glass;
	// lit suites glow cleanly at night (and subtly in shaded day lobbies/retail)
	vec3 day_interior = mix(glass_tint * 0.24, room_col * glass_tint * 0.42, 0.45);
	float suite_intensity = (is_retail ? 0.55 : 0.68) + 0.42 * r_suite;
	float day_retail_glow = is_retail ? (0.045 * shop_open) : 0.0;
	float active_glow = is_lit * (night * suite_intensity + day_retail_glow);

	interior_emit = lamp_col * room_col * light_boost * active_glow;
	return mix(day_interior, room_col * lamp_col * 0.78, clamp(active_glow * 0.40, 0.0, 0.65));
}

void fragment() {
	vec3 n = normalize(wnrm);
	float dist = length(VERTEX);
	float detail_fade = 1.0 - smoothstep(detail_fade_distance * 0.65, detail_fade_distance, dist);

	vec3 alb_base = texture(albedo_tex, UV).rgb;
	vec3 pbr = texture(pbr_tex, UV).rgb;
	vec4 meta = texture(meta_tex, UV);
	vec3 nrm_macro = texture(normal_tex, UV).rgb * 2.0 - 1.0;
	vec3 sign_emit = texture(emit_tex, UV).rgb;

	float base_rough = pbr.r;
	float base_metal = pbr.g;
	float glass_mask = smoothstep(0.35, 0.65, pbr.b);

	// World-space metric wall coordinates for crisp shared PBR material tiling
	vec2 wall_m;
	vec3 wall_right_ws;
	if (abs(n.y) < 0.65) {
		vec2 t2 = normalize(vec2(n.z, -n.x) + vec2(1e-5));
		wall_right_ws = vec3(t2.x, 0.0, t2.y);
		wall_m = vec2(dot(wpos.xz, t2), wpos.y);
	} else {
		wall_right_ws = vec3(1.0, 0.0, 0.0);
		wall_m = wpos.xz;
	}

	// Sample shared Tier-1 PBR detail library (8 seamless presets)
	int mat_idx = int(clamp(round(meta.r * 7.0), 0.0, 7.0));
	float tile_scale = TILE_SCALES[mat_idx];
	vec3 kit_uv = vec3(wall_m / tile_scale, float(mat_idx));

	float k_alb = texture(kit_albedo, kit_uv).r;
	float k_rough = texture(kit_rough, kit_uv).r;
	vec3 k_nrm = texture(kit_normal, kit_uv).rgb * 2.0 - 1.0;

	// Opaque architectural surface shading (clean, dirt-free PBR contrast)
	float alb_mod = mix(1.0, k_alb / 0.94, detail_fade * 0.85);
	vec3 wall_albedo = clamp(alb_base * alb_mod, vec3(0.0), vec3(1.0));
	float wall_rough = clamp(mix(base_rough, (base_rough * 0.45 + k_rough * 0.55), detail_fade), 0.08, 0.98);
	float wall_metal = base_metal;

	// Blend macro atlas normal with high-res tiling detail normal (whiteout blend)
	vec3 n_det = vec3(k_nrm.xy * detail_normal_strength * detail_fade * (1.0 - glass_mask), k_nrm.z);
	vec3 n_blend = normalize(vec3(nrm_macro.xy + n_det.xy, max(0.05, nrm_macro.z * n_det.z)));

	// Glass & interior mapping shading
	vec3 v_ws = normalize(CAMERA_POSITION_WORLD - wpos);
	float ndotv = clamp(dot(n, v_ws), 0.0, 1.0);
	float fresnel = 0.05 + 0.90 * pow(1.0 - ndotv, 4.2);

	vec3 final_albedo = wall_albedo;
	float final_rough = wall_rough;
	float final_metal = wall_metal;
	vec3 final_emit = sign_emit * mix(0.22, 1.85, night) * mix(0.25, 1.0, shop_open);

	if (glass_mask > 0.01) {
		vec3 view_wall = vec3(
			dot(v_ws, wall_right_ws),
			dot(v_ws, vec3(0.0, 1.0, 0.0)),
			max(0.22, dot(v_ws, n))
		);
		vec2 ray = clamp(view_wall.xy / view_wall.z, vec2(-1.4), vec2(1.4));

		float suite_id = meta.g;
		float win_kind = meta.b;
		float lit_thresh = meta.a;
		float effective_lit = (win_kind > 0.66) ? mix(0.18, 0.95, shop_open) : lit_fraction;
		float is_lit = step(lit_thresh, effective_lit) * step(0.02, lit_thresh);

		vec3 interior_emit = vec3(0.0);
		vec3 interior_col = shade_interior(wall_m, ray, suite_id, win_kind, is_lit, alb_base, interior_emit);

		// True glass finish: low roughness (0.03-0.08) + Fresnel reflection
		float glass_rough = clamp(min(base_rough, 0.07), 0.03, 0.08);
		float glass_metal = mix(0.06, 0.32, fresnel);

		final_albedo = mix(wall_albedo, interior_col, glass_mask);
		final_rough = mix(wall_rough, glass_rough, glass_mask);
		final_metal = mix(wall_metal, glass_metal, glass_mask);
		// Grazing-angle Fresnel attenuates transmitted interior glow like real glazing
		final_emit = mix(final_emit, interior_emit * (1.0 - fresnel * 0.55) * emission_gain, glass_mask);
	}

	// Wet facades after rain (matching pbr_building.gdshader)
	final_rough = mix(final_rough, final_rough * 0.35, wet * step(n.y, 0.55));
	final_albedo *= mix(1.0, 0.78, wet * (1.0 - glass_mask));

	ALBEDO = final_albedo;
	ROUGHNESS = final_rough;
	METALLIC = final_metal;
	SPECULAR = mix(0.5, 0.85, glass_mask);
	NORMAL_MAP = n_blend * 0.5 + 0.5;
	NORMAL_MAP_DEPTH = 1.0;
	EMISSION = final_emit;
}
