shader_type spatial;
// Stage 2 building shells (tools/city/build_shells.py). One quad covers a whole wall of windows:
//   UV   = (bay, storey) counted from the wall's corner and the first storey
//   UV2  = (bay width, storey height) in metres
//   COLOR.rgb = wall colour, COLOR.a = building seed
// Each opening is a shallow box traced per pixel, so windows look recessed without extra triangles.
// ShellWall, ShellGround and ShellRoof use this same shader with openings_on = 0, so a wall looks the same
// inside and outside a window run: same weathering from world position, same colour, same wet and roughness.
render_mode cull_back, depth_draw_opaque;

uniform vec4 opening = vec4(0.12, 0.88, 0.28, 0.82); // left, right, sill, head, as shares of the cell
uniform float reveal_m = 0.18;
uniform float panes = 2.0;       // panes across one opening
uniform float transom = 0.0;     // share of the opening's height above the transom bar, 0 = none
uniform float band = 0.0;        // floor slab band darkness; keep 0 unless the band also runs on ShellWall
uniform float openings_on = 1.0; // 0 = plain wall, UV is ignored
uniform vec3 glass_tint : source_color = vec3(0.17, 0.23, 0.26);
uniform vec3 frame_tint : source_color = vec3(0.42, 0.43, 0.42);
uniform float panel_h = 0.0;     // coloured panel under the opening, as a share of the cell; 0 = none
uniform vec3 panel_tint : source_color = vec3(0.13, 0.27, 0.23);
uniform float curtains = 1.0;    // 0 = never a drawn curtain (halls, stairs)
uniform float lamp_gain = 1.0;   // brightness of lit rooms
uniform float night : hint_range(0.0, 1.0) = 0.0;
uniform float lit_fraction : hint_range(0.0, 1.0) = 0.55;
uniform float wet : hint_range(0.0, 1.0) = 0.0;

varying vec3 wpos;
varying vec3 wnrm;

float hash12(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash12(i), hash12(i + vec2(1, 0)), f.x), mix(hash12(i + vec2(0, 1)), hash12(i + vec2(1, 1)), f.x), f.y);
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 n = normalize(wnrm);
	bool flat_up = abs(n.y) > 0.9;   // roofs have no "along the wall"
	vec3 right = flat_up ? vec3(1.0, 0.0, 0.0) : normalize(cross(vec3(0.0, 1.0, 0.0), n));
	vec3 v = normalize(CAMERA_POSITION_WORLD - wpos);
	vec2 cell = floor(UV);
	vec2 f = UV - cell;
	vec2 lo = vec2(opening.x, opening.z);
	vec2 hi = vec2(opening.y, opening.w);
	float seed = floor(COLOR.a * 97.0);

	// Wall: soft weathering, streaks under the sills, optional slab band.
	vec2 m = flat_up ? wpos.xz : vec2(dot(wpos, right), wpos.y);
	float dirt = 0.90 + 0.12 * vnoise(m * 0.35) + 0.05 * vnoise(m * vec2(3.1, 0.6));
	vec3 wall = COLOR.rgb * dirt;
	float under = openings_on * step(f.y, lo.y) * smoothstep(lo.y - 0.22, lo.y, f.y) * step(lo.x, f.x) * step(f.x, hi.x);
	wall *= 1.0 - 0.13 * under;
	float panel = openings_on * step(lo.x, f.x) * step(f.x, hi.x) * step(f.y, lo.y - 0.02) * step(lo.y - panel_h, f.y) * step(0.001, panel_h);
	wall = mix(wall, panel_tint * dirt, panel);
	wall *= 1.0 - openings_on * band * (1.0 - smoothstep(0.06, 0.09, f.y));

	vec2 fw = max(fwidth(UV), vec2(1e-5));
	vec2 e = smoothstep(lo - fw, lo + fw, f) * (1.0 - smoothstep(hi - fw, hi + fw, f));
	float in_open = e.x * e.y * openings_on;

	// Follow the eye ray from the wall surface to the glass, reveal_m further in.
	vec3 ray = -v;
	float depth = max(dot(ray, -n), 0.06);
	vec2 step_m = vec2(dot(ray, right), ray.y) * (reveal_m / depth);
	vec2 g = f + step_m / max(UV2, vec2(0.5));
	bool side = g.x < lo.x || g.x > hi.x || g.y < lo.y || g.y > hi.y;

	// Glass pane layout inside the opening.
	vec2 q = clamp((g - lo) / (hi - lo), 0.0, 1.0);
	vec2 size_m = (hi - lo) * UV2;
	float pane = floor(q.x * panes);
	float dx = abs(fract(q.x * panes + 0.5) - 0.5) / panes * size_m.x;
	float dy = min(q.y, 1.0 - q.y) * size_m.y;
	if (transom > 0.0) dy = min(dy, abs(q.y - (1.0 - transom)) * size_m.y);
	float px = max(fwidth(UV.x) * UV2.x, 0.002);
	float frame = 1.0 - smoothstep(0.03, 0.03 + px, min(dx, dy));
	frame *= 1.0 - smoothstep(0.05, 0.4, px);

	float ndv = clamp(dot(n, v), 0.0, 1.0);
	float fres = 0.05 + 0.6 * pow(1.0 - ndv, 4.0);
	float r1 = hash12(cell + vec2(seed * 1.7, seed));
	float r2 = hash12(cell * 1.31 + vec2(pane + seed, 9.0));
	vec3 sky = mix(vec3(0.10, 0.13, 0.16), vec3(0.42, 0.52, 0.62), clamp(fres + 0.25 * r2, 0.0, 1.0));
	vec3 glass = mix(glass_tint * (0.45 + 0.35 * q.y), sky, 0.42);
	// Drawn curtains or blinds behind some panes.
	float curtain = curtains * step(0.62, r2) * step(0.25 * r1, q.y);
	glass = mix(glass, vec3(0.52, 0.50, 0.45) * (0.55 + 0.25 * r1), curtain * 0.55);
	vec3 inner = mix(glass, frame_tint, frame);

	float r3 = hash12(vec2(pane, cell.x * 3.7 + cell.y) + seed);   // each pane is its own room
	float lit = step(r3, lit_fraction) * night;
	vec3 lamp = mix(vec3(1.0, 0.70, 0.36), vec3(0.93, 0.95, 0.90), step(0.62, hash12(cell + 3.3 + seed)));
	float room = (0.35 + 0.65 * smoothstep(0.1, 0.9, q.y)) * mix(1.0, 0.55, curtain);

	vec3 col = side ? wall * (g.y > hi.y ? 0.42 : 0.62) : inner;
	float is_glass = in_open * (side ? 0.0 : 1.0) * (1.0 - frame);
	ALBEDO = mix(wall, col, in_open) * mix(1.0, 0.82, wet * (1.0 - is_glass));
	ROUGHNESS = mix(mix(0.88, 0.5, wet), 0.14, is_glass);
	METALLIC = 0.25 * fres * is_glass;
	SPECULAR = mix(0.3, 0.55, is_glass);
	EMISSION = lamp * room * lit * is_glass * (0.15 + 0.85 * r1 * r1) * 0.8 * lamp_gain;
}
