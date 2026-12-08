shader_type spatial;
// Shop signs from tools/city/build_signs.py. INSTANCE_CUSTOM = (atlas u0, v0, lit, seed).
// Atlas alpha marks neon tubes / lightbox faces; both faces read the right way round.
render_mode cull_disabled;
uniform sampler2D atlas : source_color, filter_linear_mipmap_anisotropic;
uniform float night = 0.0;
uniform float time_seed = 0.0;
uniform vec2 cell_size = vec2(0.125, 0.5);
varying vec4 custom;

void vertex() {
	custom = INSTANCE_CUSTOM;
}

void fragment() {
	vec2 uv = UV;
	if (!FRONT_FACING) uv.x = 1.0 - uv.x;
	vec4 t = texture(atlas, custom.xy + uv * cell_size);
	ALBEDO = t.rgb * 0.85;
	ROUGHNESS = 0.45;
	SPECULAR = 0.4;
	// A few lit signs buzz; unlit ones stay dark at night.
	float flicker = custom.w > 0.93 ? step(0.25, fract(sin(floor(TIME * 9.0 + custom.w * 91.0)) * 4375.85)) : 1.0;
	float on = custom.z * flicker;
	float glow = smoothstep(0.25, 1.0, t.a);
	EMISSION = t.rgb * (glow * 2.6 + 0.12) * on * (0.08 + night * 1.6);
}
