shader_type spatial;
// Stage 2 building shells (tools/city/build_shells.py). One quad covers a whole wall of windows:
//   UV   = (bay, storey) counted from the wall's corner and the first storey
//   UV2  = (bay width + 32 x wall material, storey height + 32 x window look) in metres; a plain wall has (32 x wall material, 0)
// Look 0 takes the window uniforms below (one material per older style); looks 1 and up share one material and read the look_ tables.
//   COLOR.rgb = wall colour, COLOR.a = building seed
// Each opening is a shallow box traced per pixel, so windows look recessed without extra triangles.
// ShellWall, ShellGround and ShellRoof use this same shader with openings_on = 0, so a wall looks the same
// inside and outside a window run: same weathering from world position, same colour, same wet and roughness.
// Both sides are drawn: the survey has parapets, screens and frames with one side only, and from behind the sky showed through them.
render_mode cull_disabled, depth_draw_opaque;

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
// Window looks (assets/city/shell_looks.json), one row each.
const int LOOKS = 48;
uniform vec4 look_open[LOOKS];   // opening: left, right, sill, head, as shares of the cell
uniform vec4 look_bars[LOOKS];   // depth of the reveal in m, panes across, share above the transom, half width of a bar in m
uniform vec4 look_room[LOOKS];   // panel under the opening, curtains, brightness of lit rooms, shine (0 = a dull dark panel, not glass)
uniform vec4 look_cooler[LOOKS]; // window air conditioners: share of the openings, middle across and up as shares of the cell
uniform vec4 look_glass[LOOKS] : source_color;
uniform vec4 look_frame[LOOKS] : source_color;
uniform vec4 look_panel[LOOKS] : source_color;
// Wall materials (assets/city/wall_materials.json), drawn from flat colours and joints in real metres. Number 0 is the unnamed wall.
const int MATERIALS = 32;
uniform vec4 mat_shape[MATERIALS];  // pattern (0 plain, 1 stacked, 2 running bond, 3 slats, 4 running bond with courses in a second colour, 5 fan of wedges, 6 arch surround, 7 round louvre, 8 line; 10 more: drawn from UV), unit width, unit height, joint width
uniform vec4 mat_tone[MATERIALS];   // shade of the joint, variation between units, roughness, metalness
uniform vec4 mat_second[MATERIALS] : source_color; // the second colour, and the height of its courses in metres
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

// Share of a pixel h wide (in units) that a repeating joint of width w (in units) covers at x. Exact, so far walls do not shimmer.
float joint(float x, float w, float h) {
	h = max(h, 1e-4);
	float a = x - 0.5 * h;
	float b = x + 0.5 * h;
	return clamp((floor(b) * w + min(fract(b), w) - floor(a) * w - min(fract(a), w)) / h, 0.0, 1.0);
}

// Share of a pixel px wide at x that lies between a and b.
float between(float x, float a, float b, float px) {
	return clamp((x - a) / px + 0.5, 0.0, 1.0) - clamp((x - b) / px + 0.5, 0.0, 1.0);
}

// The wall's own colour at m (metres along and up the wall). A local material (kind 10 and up) is drawn from the zone's own point
// instead; arch = the radius of its arch or louvre and the width of the surround (or how far below the middle the louvre ends).
vec3 wall_pattern(int id, vec3 base, vec2 m, vec2 arch) {
	vec4 shape = mat_shape[id];
	vec4 tone = mat_tone[id];
	int kind = int(shape.x + 0.5);
	if (kind >= 10) kind -= 10;
	vec3 col = base * (0.975 + 0.05 * vnoise(m * 0.35));
	if (kind == 0) return col;
	float px = max(length(fwidth(m)) * 0.7, 1e-4);
	float r = length(m);
	vec3 other = mat_second[id].rgb;
	if (kind == 7) {
		// A round louvre in its frame: pale slats over a dark hollow, with thin uprights.
		float hole = (1.0 - clamp((r - arch.x) / px + 0.5, 0.0, 1.0)) * clamp((m.y + arch.y) / px + 0.5, 0.0, 1.0);
		float slat = joint(m.y / shape.z, shape.w / shape.z, px / shape.z);
		vec3 deep = mix(other, other + vec3(0.34, 0.33, 0.31), slat);
		deep *= 1.0 - 0.6 * joint(m.x / shape.y, 0.03, px / shape.y);
		return mix(col, deep, hole);
	}
	if (kind == 8) return mix(col, other, between(m.y, shape.z, shape.z + shape.w, px));
	if (kind == 5) {
		// Wedges of brick and stone round an arch; below its middle two level bands of brick.
		float brick = m.y > 0.0 ? joint(atan(m.y, m.x) / 3.14159265 * 7.5, 0.5, 7.5 / 3.14159265 * px / max(r, 0.3))
				: between(-m.y, 0.50, 0.85, px) + between(-m.y, 1.35, 1.70, px);
		vec2 bond = vec2(m.x / shape.y + 0.5 * mod(floor(m.y / shape.z), 2.0), m.y / shape.z);
		vec2 bh = px / shape.yz;
		float lines = max(joint(bond.x, shape.w / shape.y, bh.x), joint(bond.y, shape.w / shape.z, bh.y));
		vec2 stone = vec2(m.x / 0.75 + 0.5 * mod(floor((m.y + 1.70) / 0.34), 2.0), (m.y + 1.70) / 0.34);
		float cuts = m.y < -1.70 ? max(joint(stone.x, 0.016, px / 0.75), joint(stone.y, 0.035, px / 0.34)) : 0.0;
		return mix(other * (0.975 + 0.05 * vnoise(m * 0.9)) * (1.0 - 0.34 * cuts), col * mix(1.0, tone.x, lines), brick);
	}
	vec2 size = shape.yz;
	vec2 u = m / size;
	vec2 h = fwidth(m) / size;
	float row = floor(u.y);
	if (kind == 4) {
		float hc = mat_second[id].a;
		float k = joint(m.y / (2.0 * hc), 0.5, fwidth(m.y) / (2.0 * hc));
		col = mix(col, mat_second[id].rgb, k);
	}
	if (kind == 3) {
		// Slats: light on the upper edge, dark in the gap below.
		float gap = joint(u.y, shape.w / size.y, h.y);
		return col * mix(1.0, tone.x, gap);
	}
	if (kind == 2 || kind == 4 || kind == 6) u.x += 0.5 * mod(row, 2.0);
	float far = 1.0 - smoothstep(0.25, 0.9, max(h.x, h.y));
	col *= 1.0 + tone.y * (hash12(floor(u) + 0.5) - 0.5) * 2.0 * far;
	float jx = joint(u.x, shape.w / size.x, h.x);
	float jy = joint(u.y, shape.w / size.y, h.y);
	col *= mix(1.0, tone.x, max(jx, jy) + min(jx, jy) * (1.0 - max(jx, jy)));
	if (kind == 6) {
		// A moulded stone surround with a keystone.
		float t = (r - arch.x) / max(arch.y, 0.01);
		float ring = between(r, arch.x, arch.x + arch.y, px);
		float groove = between(t, 0.30, 0.38, px / max(arch.y, 0.01)) + between(t, 0.64, 0.72, px / max(arch.y, 0.01));
		float key = between(m.y, arch.x - 0.03, arch.x + arch.y + 0.14, px) * (1.0 - clamp((abs(m.x) - mat_second[id].a - 0.06 * t) / px + 0.5, 0.0, 1.0));
		col = mix(mix(col, other * (1.0 - 0.28 * groove), ring), other * 1.05, key);
	}
	return col;
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vec3 away = wpos - CAMERA_POSITION_WORLD;
	if (dot(wnrm, away) > 0.0)   // a back, 1 cm further off, so that a front in the same place wins
		VERTEX += (inverse(MODEL_MATRIX) * vec4(normalize(away) * 0.01, 0.0)).xyz;
}

void fragment() {
	vec3 n = normalize(wnrm) * (FRONT_FACING ? 1.0 : -1.0);
	float windows_on = FRONT_FACING ? openings_on : 0.0;   // a back is plain wall
	bool flat_up = abs(n.y) > 0.9;   // roofs have no "along the wall"
	vec3 right = flat_up ? vec3(1.0, 0.0, 0.0) : normalize(cross(vec3(0.0, 1.0, 0.0), n));
	vec3 v = normalize(CAMERA_POSITION_WORLD - wpos);
	int id = int(floor((UV2.x + 0.5) / 32.0));
	int look = int(floor((UV2.y + 0.5) / 32.0));
	vec2 cell_m = UV2 - 32.0 * vec2(float(id), float(look));
	vec4 open = opening;
	vec4 bars = vec4(reveal_m, panes, transom, 0.03);
	vec4 rooms = vec4(panel_h, curtains, lamp_gain, 1.0);
	vec3 cooler = vec3(0.0);
	vec3 tint_glass = glass_tint;
	vec3 tint_frame = frame_tint;
	vec3 tint_panel = panel_tint;
	if (look > 0) {
		open = look_open[look];
		bars = look_bars[look];
		rooms = look_room[look];
		cooler = look_cooler[look].xyz;
		tint_glass = look_glass[look].rgb;
		tint_frame = look_frame[look].rgb;
		tint_panel = look_panel[look].rgb;
	}
	float shine = rooms.w;
	vec2 cell = floor(UV);
	vec2 f = UV - cell;
	vec2 lo = vec2(open.x, open.z);
	vec2 hi = vec2(open.y, open.w);
	float seed = floor(COLOR.a * 97.0);

	// Wall: soft weathering, streaks under the sills, optional slab band.
	vec2 m = flat_up ? wpos.xz : vec2(dot(wpos, right), wpos.y);
	if (COLOR.a > 0.98) m = UV;   // a round wall: its normal turns, so "along the wall" comes with the mesh
	float dirt = 0.90 + 0.12 * vnoise(m * 0.35) + 0.05 * vnoise(m * vec2(3.1, 0.6));
	vec3 wall = COLOR.rgb * dirt;
	if (id > 0) {
		wall = wall_pattern(id, COLOR.rgb, mat_shape[id].x > 9.5 ? UV : m, cell_m);
		dirt = 1.0;
	}
	float under = windows_on * step(f.y, lo.y) * smoothstep(lo.y - 0.22, lo.y, f.y) * step(lo.x, f.x) * step(f.x, hi.x);
	wall *= 1.0 - (id > 0 ? 0.0 : 0.13) * under;
	float panel = windows_on * step(lo.x, f.x) * step(f.x, hi.x) * step(f.y, lo.y - 0.02) * step(lo.y - rooms.x, f.y) * step(0.001, rooms.x);
	wall = mix(wall, tint_panel * dirt, panel);
	wall *= 1.0 - windows_on * band * (1.0 - smoothstep(0.06, 0.09, f.y));

	vec2 fw = max(fwidth(UV), vec2(1e-5));
	vec2 e = smoothstep(lo - fw, lo + fw, f) * (1.0 - smoothstep(hi - fw, hi + fw, f));
	float in_open = e.x * e.y * windows_on;

	// Follow the eye ray from the wall surface to the glass, reveal_m further in.
	vec3 ray = -v;
	float depth = max(dot(ray, -n), 0.06);
	vec2 step_m = vec2(dot(ray, right), ray.y) * (bars.x / depth);
	vec2 g = f + step_m / max(cell_m, vec2(0.5));
	bool side = g.x < lo.x || g.x > hi.x || g.y < lo.y || g.y > hi.y;

	// Glass pane layout inside the opening.
	vec2 q = clamp((g - lo) / (hi - lo), 0.0, 1.0);
	vec2 size_m = (hi - lo) * cell_m;
	float pane = floor(q.x * bars.y);
	float dx = abs(fract(q.x * bars.y + 0.5) - 0.5) / bars.y * size_m.x;
	float dy = min(q.y, 1.0 - q.y) * size_m.y;
	if (bars.z > 0.0) dy = min(dy, abs(q.y - (1.0 - bars.z)) * size_m.y);
	float px = max(fwidth(UV.x) * cell_m.x, 0.002);
	float frame = 1.0 - smoothstep(bars.w, bars.w + px, min(dx, dy));
	frame *= 1.0 - smoothstep(0.05, 0.4, px);

	float ndv = clamp(dot(n, v), 0.0, 1.0);
	float fres = 0.05 + 0.6 * pow(1.0 - ndv, 4.0);
	float r1 = hash12(cell + vec2(seed * 1.7, seed));
	float r2 = hash12(cell * 1.31 + vec2(pane + seed, 9.0));
	vec3 sky = mix(vec3(0.10, 0.13, 0.16), vec3(0.42, 0.52, 0.62), clamp(fres + 0.25 * r2, 0.0, 1.0));
	vec3 glass = mix(tint_glass * (0.45 + 0.35 * q.y), sky, 0.42 * shine);
	// Drawn curtains or blinds behind some panes.
	float curtain = rooms.y * step(0.62, r2) * step(0.25 * r1, q.y);
	glass = mix(glass, vec3(0.52, 0.50, 0.45) * (0.55 + 0.25 * r1), curtain * 0.55);
	vec3 inner = mix(glass, tint_frame, frame);

	float r3 = hash12(vec2(pane, cell.x * 3.7 + cell.y) + seed);   // each pane is its own room
	float lit = step(r3, lit_fraction) * night;
	vec3 lamp = mix(vec3(1.0, 0.70, 0.36), vec3(0.93, 0.95, 0.90), step(0.62, hash12(cell + 3.3 + seed)));
	float room = (0.35 + 0.65 * smoothstep(0.1, 0.9, q.y)) * mix(1.0, 0.55, curtain);

	vec3 col = side ? wall * (g.y > hi.y ? 0.42 : 0.62) : inner;
	float is_glass = in_open * (side ? 0.0 : 1.0) * (1.0 - frame);
	col = mix(wall, col, in_open);
	if (cooler.x > 0.0 && windows_on > 0.5) {
		// A window air conditioner: a pale box with a slatted grille, its shaded underside and the shadow it throws.
		float r4 = hash12(cell * 1.7 + seed + 5.0);
		vec2 d = (f - vec2(r4 > 0.5 * cooler.x ? cooler.y : 1.0 - cooler.y, cooler.z)) * cell_m;
		vec2 a = fwidth(f * cell_m) + 1e-4;
		vec2 box_in = 1.0 - smoothstep(vec2(0.31, 0.20) - a, vec2(0.31, 0.20) + a, abs(d));
		vec2 shade_in = 1.0 - smoothstep(vec2(0.31, 0.12) - a, vec2(0.33, 0.14) + a, abs(d - vec2(0.05, -0.30)));
		float has = step(r4, cooler.x);
		float grille = step(abs(d.x + 0.05), 0.22) * step(abs(d.y), 0.14);
		vec3 unit = vec3(0.62, 0.61, 0.57) * mix(1.0, mix(0.55, 1.0, step(0.5, fract(d.y * 28.0))) * (1.0 - smoothstep(0.004, 0.02, a.y)) + 0.78 * smoothstep(0.004, 0.02, a.y), grille);
		unit *= d.y < -0.17 ? 0.45 : 1.0;
		col *= 1.0 - 0.45 * shade_in.x * shade_in.y * has;
		float on = box_in.x * box_in.y * has;
		col = mix(col, unit, on);
		is_glass *= 1.0 - on;
	}
	float rough = id > 0 ? mat_tone[id].z : 0.88;
	ALBEDO = col * mix(1.0, 0.82, wet * (1.0 - is_glass));
	ROUGHNESS = mix(mix(rough, min(rough, 0.5), wet), mix(0.6, 0.14, shine), is_glass);
	METALLIC = mix(id > 0 ? mat_tone[id].w * (1.0 - in_open) : 0.0, 0.25 * fres * shine, is_glass);
	SPECULAR = mix(0.3, 0.55, is_glass);
	EMISSION = lamp * room * lit * is_glass * (0.15 + 0.85 * r1 * r1) * 0.8 * rooms.z;
}
