shader_type spatial;
// Clean ground surfaces: roads, pavements, plain concrete, paint, rail, land and hillside.
// Everything is drawn from flat colours, paving joints and a little even grain. No photo scans, no stains, cracks,
// patches or puddles (docs/ART_STYLE_GUIDE.md, section 3). Which material lies where, and the size of its units, comes
// from the Highways Department: docs/GROUND_MATERIALS.md. Mapping is in world space, so meshes need no UVs.
render_mode cull_back;

uniform vec3 albedo : source_color = vec3(0.1);
uniform float roughness = 0.85;
uniform float metallic = 0.0;
// 0 plain, 1 road (asphalt or concrete by the map), 2 pavement (paving by the map), 8 land and hillside
uniform int pattern = 0;
uniform float wet : hint_range(0.0, 1.0) = 0.0;
uniform vec3 emission_color : source_color = vec3(0.0);
uniform float emission_energy = 0.0;

// tools/city/surface_map.py; without them a road is asphalt and a pavement cast concrete.
uniform bool use_map = false;
uniform sampler2D surface_code : filter_nearest, repeat_disable;
uniform sampler2D paving_angle : filter_nearest, repeat_disable;
uniform sampler2D ground_mix : filter_linear, repeat_disable;
uniform vec2 map_origin = vec2(-2910.0, -480.0);
uniform vec2 map_size = vec2(5260.0, 1810.0);

// The survey also has the sea, a flat sheet at sea_level, a little above our water. North of the shoreline (the same
// line pbr_water.gdshader uses) it is pushed under the water; sea walls that end on it are stretched down with it.
uniform bool use_shore = false;
uniform sampler2D shore_lut : filter_linear, repeat_disable;
uniform vec2 shore_range = vec2(-4000.0, 4000.0);
uniform float sea_level = 1.3;

const vec3 CONCRETE_ROAD = vec3(0.130, 0.128, 0.121);
const vec3 WALL_CONCRETE = vec3(0.230, 0.226, 0.212);
const vec3 CAST_CONCRETE = vec3(0.350, 0.342, 0.320);
const vec3 CLAY_BRICK = vec3(0.285, 0.158, 0.124);
const vec3 CONCRETE_BLOCK = vec3(0.330, 0.322, 0.302);
const vec3 GRANITE = vec3(0.410, 0.402, 0.385);
const vec3 LEAF_LIGHT = vec3(0.082, 0.128, 0.042);
const vec3 LEAF_DARK = vec3(0.046, 0.080, 0.028);

varying vec3 wpos;
varying vec3 wnrm;

float h1(vec2 p) {
	vec3 q = fract(vec3(p.xyx) * 0.1031);
	q += dot(q, q.yzx + 33.33);
	return fract((q.x + q.y) * q.z);
}
float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h1(i), h1(i + vec2(1.0, 0.0)), f.x), mix(h1(i + vec2(0.0, 1.0)), h1(i + vec2(1.0, 1.0)), f.x), f.y);
}

// How much of this pixel is joint: u in units, w and px the joint and pixel width in units. Far away it settles
// on the average, so paving never flickers.
float joint(float u, float w, float px) {
	float drawn = clamp(px, w, 0.5);
	float d = abs(fract(u - 0.5) - 0.5);
	float line = 1.0 - smoothstep(drawn * 0.5 - px * 0.75, drawn * 0.5 + px * 0.75, d);
	return mix(line * clamp(w / drawn, 0.0, 1.0), w, clamp(px * 2.0 - 1.0, 0.0, 1.0));
}

// Stretcher bond: courses run across the pavement, units long side along the course (HyD drawing H 5114C).
// Returns x = joint, y = the unit's own small shade, -1 to 1.
vec2 stretcher(vec2 q, vec2 px, vec2 unit, float gap) {
	vec2 u = q / unit;
	float course = floor(u.y);
	u.x += 0.5 * mod(course, 2.0);
	vec2 w = px / unit;
	float j = max(joint(u.x, gap / unit.x, w.x), joint(u.y, gap / unit.y, w.y));
	float near = 1.0 - clamp(max(w.x, w.y) * 1.5, 0.0, 1.0);
	return vec2(j, (h1(vec2(floor(u.x), course)) * 2.0 - 1.0) * near);
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	if (use_shore && abs(wpos.y - sea_level) < 0.04) {
		float shore = textureLod(shore_lut, vec2((wpos.x - shore_range.x) / (shore_range.y - shore_range.x), 0.5), 0.0).r;
		if (wpos.z <= shore + 4.0) {
			VERTEX.y -= 1.0;
			wpos.y -= 1.0;
		}
	}
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 n = normalize(wnrm);
	vec2 p = wpos.xz;
	vec2 px = abs(dFdx(p)) + abs(dFdy(p));
	vec3 col = albedo;
	float r = roughness;
	float drying = 1.0; // how much of the rain film this surface holds
	int code = 0;
	vec2 uv = (p - map_origin) / map_size;
	if (use_map && pattern == 2) code = int(textureLod(surface_code, uv, 0.0).r * 255.0 + 0.5);
	if (pattern == 1) {
		if (use_map) {
			float c = textureLod(ground_mix, uv, 0.0).g;
			float e = max(fwidth(c), 0.02);
			col = mix(col, CONCRETE_ROAD, smoothstep(0.5 - e, 0.5 + e, c));
		}
		// Even aggregate, gone after a few metres.
		float fine = 1.0 - clamp(max(px.x, px.y) / 0.02, 0.0, 1.0);
		col *= 1.0 + 0.16 * (vnoise(p * 70.0) - 0.5) * fine;
	} else if (pattern == 2) {
		int kind = code / 16;
		if (kind <= 1) {
			col = CAST_CONCRETE;
		} else if (kind < 6) {
			float a = textureLod(paving_angle, uv, 0.0).r * PI;
			vec2 along = vec2(cos(a), sin(a));
			vec2 across = vec2(-along.y, along.x);
			vec2 q = vec2(dot(p, across), dot(p, along));
			vec2 dx = dFdx(p), dy = dFdy(p);
			vec2 w = vec2(abs(dot(dx, across)) + abs(dot(dy, across)), abs(dot(dx, along)) + abs(dot(dy, along)));
			vec2 unit = vec2(0.2, 0.1);
			float shade = 0.07;
			float gap = 0.005;
			col = CLAY_BRICK;
			if (kind == 3) { col = CONCRETE_BLOCK; shade = 0.04; }
			if (kind == 4) { col = GRANITE; unit = vec2(0.6, 0.3); shade = 0.03; }
			if (kind == 5) { col = GRANITE * 0.93; unit = vec2(0.3, 0.3); shade = 0.03; }
			vec2 s = stretcher(q, w, unit, gap);
			col *= (1.0 + shade * s.y) * (1.0 - 0.42 * s.x);
		}
	} else if (pattern == 8) {
		// Flat land and walls are plain concrete, planted slopes two calm greens.
		float slope = 1.0 - clamp(n.y, 0.0, 1.0);
		float clump = vnoise(p * 0.16 + wpos.y * 0.11) * 0.65 + vnoise(p * 0.55 + wpos.y * 0.4 + 7.0) * 0.35;
		vec3 leaf = mix(LEAF_DARK, LEAF_LIGHT, smoothstep(0.3, 0.7, clump));
		float planted = smoothstep(0.02, 0.06, slope); // the far hills
		if (use_map) planted = smoothstep(0.4, 0.6, textureLod(ground_mix, uv, 0.0).r);
		vec3 built = mix(albedo, WALL_CONCRETE, smoothstep(0.5, 0.7, slope));
		col = mix(built, leaf, planted);
		r = mix(r, 0.95, planted);
		drying = 1.0 - 0.75 * planted;
	}
	float w = wet * drying;
	ALBEDO = col * mix(1.0, 0.6, w);
	ROUGHNESS = clamp(mix(r, 0.1, w), 0.03, 1.0);
	METALLIC = metallic;
	SPECULAR = 0.5;
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	EMISSION = emission_color * emission_energy;
}
