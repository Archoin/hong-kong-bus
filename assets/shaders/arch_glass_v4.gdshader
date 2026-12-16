shader_type spatial;
// Dedicated Recessed Architectural Glass & Coherent Hong Kong Suite Lighting Shader (v4).
// Applied strictly to true 3D recessed glass planes behind piers & mullions:
//   - UV.x in [0..N_bays], UV.y in [0..N_floors] -> exact per-pane (0..1, 0..1) interior coords!
//   - COLOR.rgb = glass architectural tint, COLOR.a = deterministic building seed
//   - Zero texture-bleed halos, crisp Fresnel sky/city reflections by day,
//     rich warm cozy Hong Kong suite-grouped illumination + exact per-pane ceiling glow & blinds at night!
render_mode cull_back, depth_draw_opaque;

uniform float night : hint_range(0.0, 1.0) = 0.0;
uniform float lit_fraction : hint_range(0.0, 1.0) = 0.55;
uniform float wet : hint_range(0.0, 1.0) = 0.0;
uniform float emission_gain = 0.82;

varying vec3 wpos;
varying vec3 wnrm;

float hash12(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 n = normalize(wnrm);
	vec3 v_ws = normalize(CAMERA_POSITION_WORLD - wpos);
	float ndotv = clamp(dot(n, v_ws), 0.0, 1.0);
	float fresnel = 0.06 + 0.90 * pow(1.0 - ndotv, 4.0);

	// Exact per-window-pane integer indices and 0..1 local coordinates!
	vec2 cell = floor(UV);
	vec2 local = fract(UV);
	float b_seed = floor(COLOR.a * 97.0);

	// Coherent office suite grouping: 2 to 5 contiguous bays on each floor share lighting state
	float fl_hash = hash12(vec2(cell.y * 1.37 + b_seed * 0.71, b_seed + 13.1));
	float suite_span = mix(2.0, 5.0, floor(fl_hash * 3.99) / 3.0);
	float suite_idx = floor((cell.x + floor(fl_hash * 3.0)) / suite_span);

	float r_thresh = hash12(vec2(suite_idx * 3.17 + b_seed * 1.13, cell.y * 2.41 + 7.3));
	float r_style  = hash12(vec2(suite_idx * 5.73 + 11.1, cell.y * 1.93 + b_seed));
	float r_warm   = hash12(vec2(suite_idx * 2.11 + b_seed * 3.7, cell.y * 4.19 + 19.7));

	// Entire suite turns on/off coherently with game clock
	float is_lit = step(r_thresh, lit_fraction * 1.15);

	// Warm cozy Hong Kong night palette (amber/gold/warm-cream dominant, subtle ivory variety)
	vec3 warm_amber = vec3(1.00, 0.62, 0.24);
	vec3 warm_gold  = vec3(1.00, 0.76, 0.38);
	vec3 warm_cream = vec3(1.00, 0.88, 0.60);
	vec3 soft_ivory = vec3(0.92, 0.91, 0.82);
	vec3 lamp_col = r_warm < 0.38 ? warm_amber : (r_warm < 0.74 ? warm_gold : (r_warm < 0.90 ? warm_cream : soft_ivory));

	// Exact per-pane interior architecture (NEVER wraps mid-window!):
	//   - Brighter warm recessed ceiling strip near top (local.y ~ 0.78..0.94)
	//   - Soft warm interior wall wash across middle
	//   - Subtle darker lower desk/sill shadow near bottom (local.y < 0.28)
	//   - Subtle left/right wall-corner falloff so every pane has gentle depth!
	float ceil_glow = smoothstep(0.55, 0.92, local.y) * 0.35;
	float body_grad = mix(0.38, 0.95, smoothstep(0.08, 0.78, local.y));
	float side_vig  = mix(0.76, 1.00, smoothstep(0.0, 0.16, local.x) * smoothstep(0.0, 0.16, 1.0 - local.x));

	// Tasteful stylized horizontal Venetian blinds on ~38% of lit suites (strictly aligned to pane top!)
	float blind_drop = mix(0.54, 0.80, fract(r_style * 3.7));
	float has_blinds = step(0.62, r_style) * step(blind_drop, local.y);
	float blind_slats = 0.32 + 0.10 * sin(local.y * 62.0);
	float blind_mask = mix(1.0, blind_slats, has_blinds);

	// Daytime crisp reflective glass with subtle architectural interior depth + Fresnel sky sheen
	vec3 sky_refl = mix(vec3(0.07, 0.10, 0.14), vec3(0.34, 0.46, 0.60), fresnel);
	float day_depth = mix(0.72, 1.05, local.y) * side_vig;
	vec3 day_glass = mix(COLOR.rgb * 0.60 * day_depth, sky_refl, 0.42);

	// Subtle per-suite luminance variation + tiny per-bay warmth variation
	float bay_var = 0.88 + 0.18 * hash12(cell + vec2(b_seed));
	float suite_lum = (0.48 + 0.56 * r_style) * bay_var;
	float room_pattern = (body_grad + ceil_glow) * side_vig * blind_mask;
	float active_glow = is_lit * night * suite_lum * room_pattern;

	// Unlit suites at night stay sleek dark reflective glass catching city/sky bounce
	vec3 final_albedo = mix(day_glass, lamp_col * 0.68, clamp(active_glow * 0.55, 0.0, 0.65));
	vec3 final_emit = lamp_col * active_glow * (1.0 - fresnel * 0.32) * emission_gain;

	ALBEDO = final_albedo;
	ROUGHNESS = clamp(mix(0.045, 0.025, wet), 0.02, 0.06);
	METALLIC = mix(0.12, 0.42, fresnel);
	SPECULAR = 0.92;
	EMISSION = final_emit;
}
