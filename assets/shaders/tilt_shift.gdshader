shader_type spatial;
render_mode unshaded, depth_draw_never, depth_test_disabled, cull_disabled, fog_disabled;

// Direction C: Depth-Aware Scheimpflug Tilt-Shift Miniature Photography Post-Process (Godot 4.6 Forward+)
// Uses explicit textureLod(..., 0.0) and branchless sampling so Metal/Vulkan never hit divergent mip derivatives.

uniform sampler2D screen_tex : hint_screen_texture, filter_linear, repeat_disable;
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest, repeat_disable;

uniform float focus_distance : hint_range(5.0, 2000.0) = 55.0;
uniform float focus_band : hint_range(2.0, 1200.0) = 24.0;
uniform float focus_y : hint_range(0.15, 0.85) = 0.52;
uniform float vertical_tilt : hint_range(0.0, 2.0) = 0.72;
uniform float max_blur_px : hint_range(0.0, 24.0) = 12.0;
uniform float blur_scale : hint_range(0.0, 1.5) = 1.0;
uniform float bokeh_highlight_boost : hint_range(0.0, 3.0) = 1.25;
uniform float saturation_boost : hint_range(0.8, 1.6) = 1.24;
uniform float contrast_gamma : hint_range(0.8, 1.35) = 1.07;
uniform float vignette_strength : hint_range(0.0, 0.6) = 0.16;
uniform float chroma_shift : hint_range(0.0, 3.0) = 0.65;

void vertex() {
	POSITION = vec4(VERTEX.xy, 1.0, 1.0);
}

float linear_depth_at(vec2 uv, mat4 inv_proj) {
	float raw_d = textureLod(depth_tex, uv, 0.0).r;
	if (raw_d <= 0.00001) {
		return 1200.0;
	}
	vec4 ndc = vec4(uv * 2.0 - 1.0, raw_d, 1.0);
	vec4 vp = inv_proj * ndc;
	return max(0.1, -vp.z / max(abs(vp.w), 0.0001));
}

float compute_coc(vec2 uv, float depth_m) {
	// Combine 3D depth error from focus_distance with Scheimpflug vertical tilt plane.
	// Buildings standing on the focal depth stay razor-sharp top-to-bottom while foreground
	// and distant background melt smoothly into miniature diorama bokeh.
	float depth_err = abs(depth_m - focus_distance) / max(focus_band, 1.0);
	float depth_coc = smoothstep(0.25, 1.75, depth_err);

	float vert_dist = abs(uv.y - focus_y);
	float vert_coc = smoothstep(0.10, 0.44, vert_dist);

	// Protect tall buildings sitting right on the focal plane from vertical-band blur
	float protect = 1.0 - smoothstep(0.0, 0.42, depth_err);
	float combined = mix(max(depth_coc * 0.85, mix(depth_coc, vert_coc, vertical_tilt * 0.65)), depth_coc * 0.15, protect);
	return clamp(combined, 0.0, 1.0);
}

void fragment() {
	vec2 uv = SCREEN_UV;
	vec2 texel = 1.0 / VIEWPORT_SIZE;

	vec3 center_col = textureLod(screen_tex, uv, 0.0).rgb;
	float center_depth = linear_depth_at(uv, INV_PROJECTION_MATRIX);
	float coc = compute_coc(uv, center_depth) * blur_scale;
	float radius = coc * max_blur_px;

	// 32-tap Golden-Angle Bokeh Disc with HDR highlight weighting (butter-smooth even on 1px night stars & neon)
	const int SAMPLES = 32;
	const float GOLDEN_ANGLE = 2.39996323;
	vec3 acc = center_col * 0.5;
	float w_sum = 0.5;

	for (int i = 0; i < SAMPLES; i++) {
		float fi = float(i) + 0.5;
		float r = sqrt(fi / float(SAMPLES)) * radius;
		float ang = fi * GOLDEN_ANGLE;
		vec2 off = vec2(cos(ang), sin(ang)) * r * texel;
		vec2 suv = clamp(uv + off, vec2(0.001), vec2(0.999));

		vec2 c_off = off * (0.055 * chroma_shift * coc);
		vec3 s;
		s.r = textureLod(screen_tex, clamp(suv + c_off, vec2(0.001), vec2(0.999)), 0.0).r;
		s.g = textureLod(screen_tex, suv, 0.0).g;
		s.b = textureLod(screen_tex, clamp(suv - c_off, vec2(0.001), vec2(0.999)), 0.0).b;

		float s_depth = linear_depth_at(suv, INV_PROJECTION_MATRIX);
		float s_coc = compute_coc(suv, s_depth);
		float depth_w = (s_depth < center_depth - 6.0) ? clamp(s_coc * 1.35, 0.15, 1.0) : 1.0;

		float lum = dot(s, vec3(0.2126, 0.7152, 0.0722));
		float bokeh_w = depth_w * (1.0 + smoothstep(0.65, 2.5, lum) * bokeh_highlight_boost * coc);

		acc += s * bokeh_w;
		w_sum += bokeh_w;
	}

	vec3 blur_col = acc / max(w_sum, 0.0001);
	vec3 col = mix(center_col, blur_col, smoothstep(0.15, 0.9, radius));

	// Clean linear-HDR miniature color grade (vibrance + gentle contrast curve without crushing shadows)
	float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
	col = max(vec3(0.0), mix(vec3(luma), col, saturation_boost));
	col = pow(col, vec3(contrast_gamma));

	// Soft optical corner vignette
	vec2 vc = uv - vec2(0.5);
	float vig = 1.0 - dot(vc, vc) * vignette_strength * 2.1;
	col *= clamp(vig, 0.68, 1.0);

	ALBEDO = col;
}
