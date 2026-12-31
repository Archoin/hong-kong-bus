shader_type spatial;
// A shop title: a flat picture, and a relief made from the same letters (titles.py). Nothing is shaded in the picture; all light and shade comes from the relief.
render_mode cull_back;
uniform sampler2D picture : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D bump : filter_linear_mipmap_anisotropic, repeat_disable, hint_default_black;     // red, green: slope. blue: 1 on the letters
uniform float night = 0.0;
uniform float glow = 0.0;       // light of its own at night
uniform float lamp = 0.0;       // 1: lit from above by lamps at night
uniform float metal = 0.0;      // gilded letters
uniform float depth = 1.0;      // 0 switches the relief off
void fragment() {
	vec3 c = texture(picture, UV).rgb;
	vec3 b = texture(bump, UV).rgb;
	bool has = b.r + b.g > 0.2;      // awning edges have no relief
	vec2 s = has ? (b.rg * 2.0 - 1.0) * depth : vec2(0.0);
	vec3 n = normalize(vec3(s, sqrt(max(1.0 - dot(s, s), 0.05))));
	float letter = has ? b.b : 0.0;
	ALBEDO = c;
	NORMAL_MAP = vec3(s * 0.5 + 0.5, 1.0);
	NORMAL_MAP_DEPTH = 1.0;
	METALLIC = metal * letter * 0.45;
	ROUGHNESS = mix(0.75, 0.35, letter);
	// lamps in a row above the board: the slope of each letter decides how much light it gets
	vec3 to_lamp = normalize(vec3(0.0, 0.80, 0.60));
	float lit = max(dot(n, to_lamp), 0.0) / to_lamp.z;
	float shine = pow(max(dot(n, normalize(to_lamp + vec3(0.0, 0.0, 1.0))), 0.0), 24.0) * letter * (0.15 + metal * 0.5);
	vec3 warm = vec3(1.0, 0.86, 0.66);
	EMISSION = night * (c * glow + lamp * warm * (c * lit * mix(0.62, 0.34, UV.y) + shine * 0.35));
}
