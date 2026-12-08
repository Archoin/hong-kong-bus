shader_type spatial;
// Victoria Harbour: dark, choppy, reflective. Reflections come from the sky
// and screen-space reflections of the skyline.
render_mode cull_disabled, depth_draw_opaque;

uniform vec3 deep_color : source_color = vec3(0.020, 0.075, 0.085);
uniform vec3 turbid_color : source_color = vec3(0.060, 0.120, 0.105);
uniform sampler2D wave_a : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D wave_b : hint_normal, filter_linear_mipmap, repeat_enable;
uniform float night : hint_range(0.0, 1.0) = 0.0;
// Shoreline z as a function of x (district coast), so the harbour plane never
// shows inland: roads in cuts below sea level (Connaught Road Central) stay dry.
uniform sampler2D shore_lut : filter_linear, repeat_disable;
uniform vec2 shore_range = vec2(-4000.0, 4000.0);
uniform bool use_shore = false;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 p = wpos.xz;
	if (use_shore) {
		float shore = texture(shore_lut, vec2((p.x - shore_range.x) / (shore_range.y - shore_range.x), 0.5)).r;
		if (p.y > shore + 4.0) discard;
	}
	float t = TIME;
	vec3 na = texture(wave_a, p / 23.0 + vec2(t * 0.011, t * 0.007)).xyz;
	vec3 nb = texture(wave_b, p / 9.0 + vec2(-t * 0.017, t * 0.013)).xyz;
	vec3 nc = texture(wave_a, p / 160.0 + vec2(t * 0.003, -t * 0.002)).xyz;
	vec3 nm = normalize((na * 2.0 - 1.0) + (nb * 2.0 - 1.0) * 0.6 + (nc * 2.0 - 1.0) * 0.8);
	float dist = length(VERTEX);
	// Calm the distant surface so the skyline reflection reads as streaks.
	nm = normalize(mix(nm, vec3(0.0, 0.0, 1.0), smoothstep(150.0, 1800.0, dist) * 0.6));
	NORMAL_MAP = nm * 0.5 + 0.5;
	NORMAL_MAP_DEPTH = 0.55;
	float mixv = clamp(nc.x, 0.0, 1.0);
	ALBEDO = mix(deep_color, turbid_color, mixv * 0.6);
	ROUGHNESS = 0.035;
	METALLIC = 0.0;
	SPECULAR = 0.55;
}
