// Verified Godot 4.6 Forward+ Spatial Shader for 2-Triangle Paper-Theater Parallax Shopfronts.
// Renders 3 depth layers (back wall, mid white-bordered cardboard cutouts, front glass + decals)
// on a single flat 2-tri QuadMesh with zero carved interior geometry.
shader_type spatial;
render_mode cull_back;

uniform sampler2D back_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D mid_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D front_tex : source_color, filter_linear_mipmap_anisotropic;
uniform float depth_back : hint_range(0.05, 0.45) = 0.22;
uniform float depth_mid : hint_range(0.02, 0.25) = 0.11;
uniform float emit_strength : hint_range(0.0, 2.0) = 0.58; // Scale ~1.15 at night, ~0.18 in day

void fragment() {
	vec3 view_ts = vec3(
		dot(VIEW, TANGENT),
		dot(VIEW, BINORMAL),
		max(0.28, dot(VIEW, NORMAL))
	);
	vec2 ray = clamp(view_ts.xy / view_ts.z, vec2(-1.2), vec2(1.2));

	// Shift deeper layers opposite the camera side for authentic recessed diorama parallax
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
