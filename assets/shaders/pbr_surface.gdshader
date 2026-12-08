shader_type spatial;
// Physically based ground surfaces: asphalt, paving, kerbs, paint, rail,
// concrete and hillside. Patterns are world-space so road meshes need no UVs.
render_mode cull_back;

uniform vec3 albedo : source_color = vec3(0.1);
uniform float roughness = 0.85;
uniform float metallic = 0.0;
uniform int pattern = 0; // 0 plain, 1 asphalt, 2 paving, 3 hillside, 4 paint, 5 concrete
uniform float wet : hint_range(0.0, 1.0) = 0.0;
uniform vec3 emission_color : source_color = vec3(0.0);
uniform float emission_energy = 0.0;

varying vec3 wpos;
varying vec3 wnrm;

float h1(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h1(i), h1(i + vec2(1.0, 0.0)), f.x), mix(h1(i + vec2(0.0, 1.0)), h1(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.5;
	for (int i = 0; i < 5; i++) { v += a * vnoise(p); p *= 2.07; a *= 0.5; }
	return v;
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 col = albedo;
	float r = roughness;
	vec2 p = wpos.xz;
	float puddle = 0.0;
	if (pattern == 1) {
		float n = fbm(p * 0.35);
		float grain = vnoise(p * 9.0);
		float patchv = smoothstep(0.55, 0.62, fbm(p * 0.05 + 3.0));
		col *= 0.80 + 0.35 * n + 0.10 * grain;
		col = mix(col, col * 0.7, patchv * 0.6);
		r = roughness - 0.08 * grain;
		puddle = smoothstep(0.58, 0.70, fbm(p * 0.12 + 11.0));
	} else if (pattern == 2) {
		// 300 mm square paving with grout lines.
		vec2 g = fract(p / 0.3);
		float grout = 1.0 - smoothstep(0.0, 0.06, min(min(g.x, 1.0 - g.x), min(g.y, 1.0 - g.y)));
		float tile = h1(floor(p / 0.3));
		col *= (0.88 + 0.18 * tile) * (1.0 - grout * 0.35) * (0.9 + 0.2 * fbm(p * 0.4));
		r = roughness + grout * 0.1;
	} else if (pattern == 3) {
		// Hillside: vegetation on gentle slopes, shotcrete ("chunam") on steep cuts.
		float slope = 1.0 - clamp(normalize(wnrm).y, 0.0, 1.0);
		float n = fbm(p * 0.08);
		vec3 green = mix(vec3(0.09, 0.15, 0.06), vec3(0.20, 0.26, 0.10), n);
		vec3 chunam = vec3(0.55, 0.53, 0.47) * (0.85 + 0.25 * fbm(p * 0.5));
		vec3 paved = vec3(0.40, 0.39, 0.36) * (0.85 + 0.25 * fbm(p * 0.7));
		col = mix(paved, green, smoothstep(0.08, 0.16, slope));
		col = mix(col, chunam, smoothstep(0.42, 0.58, slope));
		col = mix(col, vec3(0.42, 0.40, 0.36), smoothstep(0.62, 0.72, fbm(p * 0.03 + 7.0)) * 0.5);
		r = 0.95;
	} else if (pattern == 4) {
		col *= 0.9 + 0.15 * vnoise(p * 6.0);
		r = roughness;
	} else if (pattern == 5) {
		col *= 0.85 + 0.25 * fbm(p * 0.6);
	}
	float w = clamp(wet + puddle * wet, 0.0, 1.0);
	ALBEDO = col * mix(1.0, 0.6, w);
	ROUGHNESS = clamp(mix(r, 0.06, w), 0.03, 1.0);
	METALLIC = metallic;
	SPECULAR = 0.5;
	EMISSION = emission_color * emission_energy;
}
