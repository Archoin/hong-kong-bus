shader_type spatial;
render_mode cull_disabled, specular_schlick_ggx;   // both sides, as in shell_facade.gdshader
// A glass wall: reflective panes in a grid of metal bars, upright or sloping (tools/city/build_shells.py, "curtain").
// UV: metres along the face and in height, from a point where two bars cross. UV2.x: which wall of assets/city/curtain_walls.json. COLOR.a: seed.

uniform vec4 glass_grid[16];                  // pane width and height, bar width and height
uniform vec4 glass_mirror[16] : source_color; // rgb: reflection seen straight on
uniform vec4 glass_bar[16] : source_color;
uniform vec4 glass_more[16];                  // unevenness of the panes, panes per room across and up, lamps behind (0 or 1)
uniform float night : hint_range(0.0, 1.0) = 0.0;
uniform float lit_fraction : hint_range(0.0, 1.0) = 0.0;
uniform float wet : hint_range(0.0, 1.0) = 0.0;

float hash12(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }

// Share of a pixel h wide (in units) that a bar of width w (in units) covers at x. Exact, so far walls do not shimmer.
float joint(float x, float w, float h) {
	h = max(h, 1e-4);
	float a = x - 0.5 * h + 0.5 * w;
	float b = a + h;
	return clamp((floor(b) * w + min(fract(b), w) - floor(a) * w - min(fract(a), w)) / h, 0.0, 1.0);
}

void fragment() {
	int id = int(UV2.x + 0.5);
	vec4 grid = glass_grid[id];
	vec4 more = glass_more[id];
	float seed = floor(COLOR.a * 97.0);
	vec2 u = UV / grid.xy;
	vec2 h = fwidth(u);
	vec2 bars = vec2(joint(u.x, grid.z / grid.x, h.x), joint(u.y, grid.w / grid.y, h.y));
	float bar = bars.x + bars.y - bars.x * bars.y;
	vec2 pane = floor(u);
	// Panes are never quite in line, so each one reflects a slightly different piece of sky. Far away this averages out.
	float near = 1.0 - smoothstep(0.15, 0.6, max(h.x, h.y));
	vec2 tilt = (vec2(hash12(pane + seed), hash12(pane * 1.7 + seed + 4.0)) - 0.5) * 2.0 * more.x * near;
	vec3 n = normalize(NORMAL + tilt.x * normalize(cross(NORMAL, vec3(0.0, 1.0, 0.001))) + tilt.y * vec3(0.0, 1.0, 0.0));
	NORMAL = normalize(mix(n, NORMAL, bar));

	// The city opposite: the sky picture has no buildings, so directions near the horizon are darkened like a row of towers.
	vec3 r = (INV_VIEW_MATRIX * vec4(reflect(-VIEW, n), 0.0)).xyz;
	float way = atan(r.x, r.z) * 9.0;
	float block = floor(way);
	float roofs = 0.06 + 0.30 * hash12(vec2(block, 3.0)) * step(0.25, hash12(vec2(block, 8.0)));
	float city = 1.0 - smoothstep(roofs - 0.012, roofs + 0.012, r.y);

	// Seen from above, the glass shows streets and roofs in daylight, not a dark ground.
	vec3 mirror = glass_mirror[id].rgb * mix(1.0, mix(0.42, 0.75, smoothstep(0.0, 0.25, -r.y)), city);
	vec2 room = floor(pane / more.yz);
	float lit = step(hash12(room + seed * 1.3), 0.6 * lit_fraction) * night * (1.0 - bar);   // seen through mirror glass: fewer and dimmer
	vec3 lamp = mix(vec3(1.0, 0.78, 0.48), vec3(0.93, 0.95, 0.90), step(0.4, hash12(room + 3.3 + seed)));

	ALBEDO = mix(mirror, glass_bar[id].rgb, bar);
	METALLIC = mix(1.0, 0.35, bar);
	ROUGHNESS = mix(0.07, 0.42, bar);
	SPECULAR = 0.5;
	EMISSION = lamp * lit * more.w * (0.015 + 0.065 * hash12(room * 1.9 + seed));
}
