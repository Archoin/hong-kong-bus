shader_type spatial;
// Physically based ground surfaces: asphalt, paving, kerbs, paint, rail,
// concrete, hillside and retaining walls. Detail comes from scanned CC0
// material sets (Poly Haven, see docs/ASSET_LICENSES.md) packed in texture
// arrays; mapping is world-space so road meshes need no UVs or tangents.
render_mode cull_back;

uniform vec3 albedo : source_color = vec3(0.1);
uniform float roughness = 0.85;
uniform float metallic = 0.0;
// 0 plain, 1 asphalt, 2 paving, 3 hillside, 4 paint, 5 concrete,
// 6 rubble retaining wall, 7 concrete retaining wall,
// 8 plain land: the flat colour, muted green on slopes (placeholder, no textures)
uniform int pattern = 0;
uniform float wet : hint_range(0.0, 1.0) = 0.0;
uniform vec3 emission_color : source_color = vec3(0.0);
uniform float emission_energy = 0.0;
// Optional survey orthophoto (pattern 3 ground): decides where vegetation is
// and tints it; built-up ground in the photo (roofs, cars, shadows) is ignored.
uniform bool use_ortho = false;
uniform sampler2D ortho : source_color, filter_linear_mipmap_anisotropic;

uniform sampler2DArray mat_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray mat_normal : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2DArray mat_rough : filter_linear_mipmap_anisotropic, repeat_enable;

// Layers of the ground_*.jpg arrays (tools: see docs/ASSET_LICENSES.md).
const float ASPHALT = 0.0;
const float PAVING = 1.0;
const float RUBBLE = 2.0;
const float CONCRETE_WALL = 3.0;
const float SHOTCRETE = 4.0;
const float GRASS = 5.0;
const float MOSS_ROCK = 6.0;
const float CONCRETE = 7.0;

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

struct Mat { vec3 col; vec3 dn; float r; };

// Detail relative to the layer's mean colour, so the designer albedo keeps the hue.
vec3 mean_of(float layer) { return max(textureLod(mat_albedo, vec3(0.5, 0.5, layer), 11.0).rgb, vec3(0.02)); }

// One planar sample; dn is a world-space normal offset for the plane (t, b).
Mat sample_plane(float layer, vec2 uv, vec3 t, vec3 b) {
	Mat m;
	m.col = texture(mat_albedo, vec3(uv, layer)).rgb;
	vec2 tn = texture(mat_normal, vec3(uv, layer)).xy * 2.0 - 1.0;
	m.dn = t * tn.x - b * tn.y;
	m.r = texture(mat_rough, vec3(uv, layer)).r;
	return m;
}

Mat mixm(Mat a, Mat b, float t) {
	Mat m;
	m.col = mix(a.col, b.col, t); m.dn = mix(a.dn, b.dn, t); m.r = mix(a.r, b.r, t);
	return m;
}

// Scan detail normalised to its own mean colour (1.0 on average).
Mat norm(Mat m, float layer) { m.col /= mean_of(layer); return m; }

// Ground plane with a second, rotated, larger-scale sample to break tiling.
Mat ground(float layer, vec2 p, float size) {
	Mat a = sample_plane(layer, p / size, vec3(1, 0, 0), vec3(0, 0, 1));
	vec2 q = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * p / (size * 1.7) + 0.37;
	Mat b = sample_plane(layer, q, vec3(0.8, 0, -0.6), vec3(0.6, 0, 0.8));
	return mixm(a, b, smoothstep(0.35, 0.65, vnoise(p / (size * 6.0))));
}

// Triplanar for slopes and walls: no stretching on steep faces.
Mat tri(float layer, vec3 p, vec3 n, float size) {
	vec3 w = pow(abs(n), vec3(4.0));
	w /= (w.x + w.y + w.z);
	Mat x = sample_plane(layer, p.zy / size, vec3(0, 0, 1), vec3(0, 1, 0));
	Mat y = sample_plane(layer, p.xz / size, vec3(1, 0, 0), vec3(0, 0, 1));
	Mat z = sample_plane(layer, p.xy / size, vec3(1, 0, 0), vec3(0, 1, 0));
	Mat m;
	m.col = x.col * w.x + y.col * w.y + z.col * w.z;
	m.dn = x.dn * w.x + y.dn * w.y + z.dn * w.z;
	m.r = x.r * w.x + y.r * w.y + z.r * w.z;
	return m;
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 n = normalize(wnrm);
	vec3 col = albedo;
	float r = roughness;
	vec3 dn = vec3(0.0);
	float bump = 0.0;
	vec2 p = wpos.xz;
	float puddle = 0.0;
	if (pattern == 1) {
		Mat m = ground(ASPHALT, p, 2.6);
		float patchv = smoothstep(0.55, 0.62, fbm(p * 0.05 + 3.0)); // resurfaced patches
		col = albedo * m.col / mean_of(ASPHALT) * (0.9 + 0.2 * fbm(p * 0.35));
		col = mix(col, col * 0.72, patchv * 0.6);
		r = mix(roughness, m.r, 0.6);
		dn = m.dn; bump = 0.55;
		puddle = smoothstep(0.58, 0.70, fbm(p * 0.12 + 11.0));
	} else if (pattern == 2) {
		Mat m = ground(PAVING, p, 2.4);
		col = albedo * m.col / mean_of(PAVING) * (0.92 + 0.16 * fbm(p * 0.4));
		// Clay pavers along the historic streets, with a neutral paving
		// border. Retain the scan's mortar, roughness and normal detail.
		vec2 hill = abs(p - vec2(-154.0, 163.0)) / vec2(61.0, 52.0);
		vec2 tram = abs(p - vec2(-75.0, -120.0)) / vec2(78.0, 36.0);
		float extent = min(max(hill.x, hill.y), max(tram.x, tram.y));
		float brick = (1.0 - smoothstep(0.86, 1.0, extent)) * smoothstep(0.14, 0.32, m.r);
		col *= mix(vec3(1.0), vec3(1.48, 0.67, 0.54), brick);
		r = mix(roughness, m.r, 0.7);
		dn = m.dn; bump = 0.8;
	} else if (pattern == 3) {
		float slope = 1.0 - clamp(n.y, 0.0, 1.0);
		float n1 = fbm(p * 0.08);
		// Hong Kong hillsides: dense green by default; bare shotcrete only on the
		// steepest engineered cuts; flat built ground is concrete and paving.
		float photo_veg = 1.0;
		float photo_hard = 0.0;
		vec3 tint = mix(vec3(0.55, 0.75, 0.38), vec3(0.42, 0.62, 0.30), n1);
		if (use_ortho) {
			vec3 photo = texture(ortho, UV).rgb;
			vec3 soft = textureLod(ortho, UV, 5.0).rgb; // no road paint or cars at this mip
			// HK canopy is olive: green well above blue, close to red (measured on the sheets).
			float veg = smoothstep(1.08, 1.25, photo.g / max(photo.b, 0.002)) * smoothstep(0.85, 0.95, photo.g / max(photo.r, 0.002));
			veg *= smoothstep(0.02, 0.05, dot(photo, vec3(0.3, 0.55, 0.15)));
			float soft_veg = smoothstep(1.05, 1.2, soft.g / max(soft.b, 0.002)) * smoothstep(0.82, 0.92, soft.g / max(soft.r, 0.002));
			photo_veg = max(veg * smoothstep(0.35, 0.7, soft_veg), soft_veg);
			photo_hard = 1.0 - soft_veg;
			// Canopy colour from the photo's low frequencies, normalised so the scan supplies detail.
			vec3 c = soft / max(dot(soft, vec3(0.3, 0.55, 0.15)), 0.01);
			tint = mix(tint, clamp(c * 0.55, vec3(0.2), vec3(1.2)), soft_veg * 0.7);
		}
		// Built flat ground: concrete with paved areas.
		Mat flat_m = mixm(norm(ground(CONCRETE, p, 3.0), CONCRETE), norm(ground(PAVING, p, 2.4), PAVING), smoothstep(0.45, 0.6, fbm(p * 0.02 + 5.0)));
		vec3 flat_col = vec3(0.16, 0.155, 0.145) * flat_m.col;
		// Vegetation: dense subtropical scrub and tree crowns. The scan gives leaf
		// detail; crown-sized clumps (3-8 m) give the light tops and dark gaps.
		Mat leaf = norm(tri(GRASS, wpos, n, 2.2), GRASS);
		Mat rock = norm(tri(MOSS_ROCK, wpos, n, 3.5), MOSS_ROCK);
		Mat veg_m = mixm(leaf, rock, smoothstep(0.45, 0.7, slope + 0.25 * (n1 - 0.5)));
		vec2 cq = vec2(dot(wpos.xz, vec2(1.0, 0.0)), wpos.y * 0.6 + wpos.z) ;
		float crown = fbm(cq * 0.22) * 0.65 + fbm(cq * 0.9 + 4.0) * 0.35;
		float lit_crown = smoothstep(0.35, 0.7, crown);
		vec3 canopy = mix(vec3(0.012, 0.022, 0.008), vec3(0.055, 0.085, 0.026), lit_crown);
		vec3 hue = tint / max(dot(tint, vec3(0.3, 0.55, 0.15)), 0.05);
		hue = clamp(hue, vec3(0.6), vec3(1.5));
		vec3 veg_col = canopy * hue * pow(veg_m.col, vec3(1.4));
		// Shotcrete ("chunam") with a 1.5 m grid of weep holes.
		Mat cut = norm(tri(SHOTCRETE, wpos, n, 3.0), SHOTCRETE);
		vec3 cut_col = vec3(0.30, 0.295, 0.27) * cut.col;
		vec2 hole_uv = vec2(dot(wpos.xz, normalize(vec2(-n.z, n.x) + 1e-4)), wpos.y) / 1.5;
		float hole = 1.0 - smoothstep(0.035, 0.06, length(fract(hole_uv) - 0.5) / 1.0);
		cut_col *= 1.0 - 0.7 * hole * smoothstep(0.5, 0.7, slope);
		cut_col *= 0.85 + 0.25 * fbm(wpos.xz * 0.3 + wpos.y * 0.2); // rain streaks and staining
		// Weights.
		float green = smoothstep(0.05, 0.14, slope) * mix(0.75, 1.0, photo_veg);
		green = max(green, photo_veg * (1.0 - smoothstep(0.02, 0.08, slope)) * step(0.5, float(use_ortho)));
		float shot = smoothstep(0.55, 0.72, slope) * smoothstep(0.35, 0.8, photo_hard) * smoothstep(0.45, 0.6, fbm(wpos.xz * 0.05 + 2.0) + 0.2);
		col = mix(flat_col, veg_col, green);
		dn = mix(flat_m.dn, veg_m.dn, green);
		r = mix(mix(0.9, flat_m.r, 0.6), mix(0.95, veg_m.r, 0.5), green);
		col = mix(col, cut_col, shot);
		dn = mix(dn, cut.dn, shot);
		r = mix(r, mix(0.9, cut.r, 0.5), shot);
		bump = 0.8;
	} else if (pattern == 4) {
		col *= 0.9 + 0.15 * vnoise(p * 6.0);
		Mat m = ground(ASPHALT, p, 2.6); // paint follows the asphalt grain
		dn = m.dn; bump = 0.3;
	} else if (pattern == 5) {
		Mat m = ground(CONCRETE, p, 3.0);
		col = albedo * m.col / mean_of(CONCRETE) * (0.9 + 0.2 * fbm(p * 0.6));
		r = mix(roughness, m.r, 0.6);
		dn = m.dn; bump = 0.6;
	} else if (pattern == 6 || pattern == 7) {
		float layer = pattern == 6 ? RUBBLE : CONCRETE_WALL;
		Mat m = tri(layer, wpos, n, pattern == 6 ? 2.0 : 3.0);
		col = albedo * m.col / mean_of(layer);
		// Rain streaks running down from the coping.
		col *= 0.82 + 0.3 * fbm(vec2(dot(wpos.xz, vec2(0.7, 0.7)) * 0.8, wpos.y * 0.08));
		r = mix(roughness, m.r, 0.7);
		dn = m.dn; bump = 1.0;
	}
	if (pattern == 8) {
		col = mix(albedo, vec3(0.055, 0.075, 0.035), smoothstep(0.03, 0.12, 1.0 - clamp(n.y, 0.0, 1.0)));
	}
	float w = clamp(wet + puddle * wet, 0.0, 1.0);
	ALBEDO = col * mix(1.0, 0.6, w);
	ROUGHNESS = clamp(mix(r, 0.06, w), 0.03, 1.0);
	METALLIC = metallic;
	SPECULAR = 0.5;
	vec3 nw = normalize(n + dn * bump * (1.0 - 0.7 * w));
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);
	EMISSION = emission_color * emission_energy;
}
