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
// Optional survey orthophoto (pattern 3 ground): its vegetation is used as-is,
// while built-up ground (roofs, roads, cars in the photo) becomes paving.
uniform bool use_ortho = false;
uniform sampler2D ortho : source_color, filter_linear_mipmap_anisotropic;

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
		vec3 green = mix(vec3(0.035, 0.06, 0.025), vec3(0.08, 0.11, 0.04), n);
		// Linear albedos, matching the sRGB-converted uniforms of the other surfaces.
		vec3 chunam = vec3(0.30, 0.29, 0.25) * (0.85 + 0.25 * fbm(p * 0.5));
		vec3 paved = vec3(0.17, 0.165, 0.15) * (0.85 + 0.25 * fbm(p * 0.7));
		col = mix(paved, green, smoothstep(0.08, 0.16, slope));
		col = mix(col, chunam, smoothstep(0.42, 0.58, slope));
		col = mix(col, vec3(0.18, 0.17, 0.15), smoothstep(0.62, 0.72, fbm(p * 0.03 + 7.0)) * 0.5);
		if (use_ortho) {
			vec3 photo = texture(ortho, UV).rgb;
			vec3 soft = textureLod(ortho, UV, 5.0).rgb; // no road paint or cars at this mip
			// HK canopy is olive: green well above blue, close to red (measured on the sheets).
			float veg = smoothstep(1.08, 1.25, photo.g / max(photo.b, 0.002)) * smoothstep(0.85, 0.95, photo.g / max(photo.r, 0.002));
			veg *= smoothstep(0.02, 0.05, dot(photo, vec3(0.3, 0.55, 0.15))); // building shadows are not canopy
			float soft_veg = smoothstep(1.05, 1.2, soft.g / max(soft.b, 0.002)) * smoothstep(0.82, 0.92, soft.g / max(soft.r, 0.002));
			// Only a faint tint from the photo: its shadows and parked cars read as stains.
			float shade = clamp(dot(soft, vec3(0.3, 0.55, 0.15)) / 0.12, 0.93, 1.05) * (0.94 + 0.1 * fbm(p * 0.35));
			float steep = smoothstep(0.5, 0.7, slope);
			// Only coherent green (parks, hillside woodland) shows the photo; isolated
			// green pixels on paving are street trees, cars and shadow noise.
			veg *= smoothstep(0.35, 0.7, soft_veg);
			vec3 cut = mix(chunam, green, soft_veg); // steep: shotcrete or scrub, by the photo
			vec3 built = mix(paved * shade, cut, smoothstep(0.42, 0.58, slope));
			col = mix(built, photo, veg * (1.0 - steep));
		}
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
