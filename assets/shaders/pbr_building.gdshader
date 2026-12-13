shader_type spatial;
// Physically based facade for surveyed Lands Department building shells.
// The survey meshes carry no textures, so windows, tiles, shopfronts and
// roofs are generated in world space. Per-building metadata comes from UVs
// written by tools/city/build_blocks.py:
//   UV  = (seed 0..1, world ground height)   UV2 = (surveyed height, unused)
render_mode cull_back, depth_draw_opaque;

uniform sampler2D signs : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D sign_glow : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float night : hint_range(0.0, 1.0) = 0.0;
uniform float lit_fraction : hint_range(0.0, 1.0) = 0.5;
uniform float shop_open : hint_range(0.0, 1.0) = 1.0;
uniform float wet : hint_range(0.0, 1.0) = 0.0;
uniform float emission_gain = 1.1;
uniform float detail_fade_distance = 900.0;

varying vec3 wpos;
varying vec3 wnrm;
varying flat vec4 meta;

float h1(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float h3(vec3 p) { return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }
float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h1(i), h1(i + vec2(1.0, 0.0)), f.x), mix(h1(i + vec2(0.0, 1.0)), h1(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.5;
	for (int i = 0; i < 4; i++) { v += a * vnoise(p); p *= 2.03; a *= 0.5; }
	return v;
}
// Anti-aliased box on a repeating cell coordinate.
float boxmask(vec2 c, vec2 lo, vec2 hi, vec2 w) {
	vec2 a = smoothstep(lo - w, lo + w, c) * (1.0 - smoothstep(hi - w, hi + w, c));
	return a.x * a.y;
}

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	meta = vec4(UV.x, UV.y, UV2.x, UV2.y);
}

vec3 pick(float r, vec3 a, vec3 b, vec3 c, vec3 d, vec3 e) {
	if (r < 0.2) return a;
	if (r < 0.4) return b;
	if (r < 0.6) return c;
	if (r < 0.8) return d;
	return e;
}

void fragment() {
	float seed = meta.x;
	float base = meta.y;
	float bh = max(meta.z, 3.0);
	float h = wpos.y - base;
	vec3 n = normalize(wnrm);
	float r1 = fract(seed * 7.13);
	float r2 = fract(seed * 13.37);
	float r3 = fract(seed * 29.91);
	float dist = length(VERTEX);

	vec3 albedo;
	float rough = 0.85;
	float metal = 0.0;
	float ao = 1.0;
	vec3 emit = vec3(0.0);

	// Style: 0 glass curtain wall, 1 tiled residential tower, 2 tong lau
	// (pre-war / post-war low-rise), 3 punched-window office block.
	int style = 1;
	if (bh > 95.0) style = r1 < 0.62 ? 0 : (r1 < 0.85 ? 3 : 1);
	else if (bh > 48.0) style = r1 < 0.22 ? 0 : (r1 < 0.45 ? 3 : 1);
	else if (bh > 24.0) style = r1 < 0.45 ? 2 : (r1 < 0.65 ? 3 : 1);
	else style = r1 < 0.8 ? 2 : 3;

	vec3 wall;
	if (style == 0) wall = pick(r2, vec3(0.20, 0.30, 0.33), vec3(0.28, 0.33, 0.36), vec3(0.16, 0.22, 0.27), vec3(0.36, 0.40, 0.42), vec3(0.22, 0.30, 0.28));
	else if (style == 1) wall = pick(r2, vec3(0.78, 0.76, 0.70), vec3(0.74, 0.70, 0.64), vec3(0.70, 0.74, 0.76), vec3(0.79, 0.72, 0.70), vec3(0.68, 0.73, 0.68));
	else if (style == 2) wall = pick(r2, vec3(0.64, 0.73, 0.64), vec3(0.78, 0.72, 0.58), vec3(0.74, 0.62, 0.56), vec3(0.62, 0.62, 0.60), vec3(0.70, 0.70, 0.62));
	else wall = pick(r2, vec3(0.62, 0.58, 0.52), vec3(0.55, 0.55, 0.54), vec3(0.70, 0.66, 0.58), vec3(0.48, 0.50, 0.52), vec3(0.66, 0.64, 0.62));
	wall *= 0.92 + 0.16 * r3;

	if (h < -0.05) {
		// Foundation skirt below the surveyed ground line.
		albedo = vec3(0.30, 0.29, 0.27);
		rough = 0.95;
	} else if (n.y > 0.55) {
		// Roofs: concrete, or the green / red waterproof coatings common in Hong Kong.
		vec3 roof = r3 < 0.35 ? vec3(0.22, 0.36, 0.30) : (r3 < 0.48 ? vec3(0.45, 0.25, 0.20) : vec3(0.42, 0.41, 0.39));
		float patch = fbm(wpos.xz * 0.35);
		albedo = roof * (0.80 + 0.35 * patch);
		rough = 0.92;
	} else if (n.y < -0.55) {
		// Soffits and the underside of podium overhangs.
		albedo = wall * 0.55;
		rough = 0.9;
	} else {
		vec2 t2 = normalize(vec2(n.z, -n.x) + vec2(1e-5));
		float u = dot(wpos.xz, t2) + seed * 37.0;
		float floor_h = style == 0 ? 4.0 : (style == 1 ? 2.9 : (style == 2 ? 3.4 : 3.7));
		float bay = style == 0 ? 1.5 : (style == 1 ? 2.3 + r3 * 0.6 : (style == 2 ? 3.1 : 2.7));
		float shop_h = style == 0 ? 6.0 : 4.6;
		vec2 cell_id = vec2(floor(u / bay), floor((h - shop_h) / floor_h));
		vec2 cell = vec2(fract(u / bay), fract((h - shop_h) / floor_h));
		vec2 fw = max(fwidth(vec2(u / bay, h / floor_h)), vec2(1e-4));
		float detail = 1.0 - smoothstep(0.18, 0.55, max(fw.x, fw.y));
		detail *= 1.0 - smoothstep(detail_fade_distance * 0.7, detail_fade_distance, dist);
		vec2 aa = fw * 1.2;
		float win_rand = h3(vec3(cell_id, seed * 91.0));

		if (bh < 4.2) {
			// Keep low utility boxes, vents and retaining structures free of shop names.
			float slats = smoothstep(0.45,0.65,fract(h*6.0)) * (1.0-smoothstep(15.0,50.0,dist));
			albedo = wall * (0.52 + 0.14 * slats);
			rough = 0.68;
		} else if (h < shop_h && style != 0) {
			// Street level: shopfronts with sign bands and roller shutters.
			float sbay = 4.2 + r2 * 2.0;
			float sid = floor(u / sbay);
			float sx = fract(u / sbay);
			float sr = h1(vec2(sid, seed * 17.0));
			// Fascia band; the real signs (pbr_sign) carry the colour, so most bands are
			// weathered panels and only some keep a muted painted strip.
			float sign_band = step(shop_h - 1.25, h) * step(h, shop_h - 0.15);
			vec3 sign_col = pick(sr, vec3(0.55, 0.16, 0.13), vec3(0.62, 0.52, 0.24), vec3(0.18, 0.30, 0.45), vec3(0.18, 0.38, 0.28), vec3(0.62, 0.60, 0.56));
			sign_col = mix(wall * 0.7, sign_col, step(0.55, h1(vec2(sid, 5.3))) * 0.8);
			float opening = boxmask(vec2(sx, h), vec2(0.06, 0.05), vec2(0.94, shop_h - 1.35), vec2(aa.x, 0.02));
			bool shutter = sr > 0.72;
			vec3 interior = mix(vec3(0.05, 0.05, 0.05), vec3(0.18, 0.16, 0.12), h1(vec2(sid, 3.1)));
			if (shutter) {
				float rib = 0.5 + 0.5 * sin(h * 70.0);
				interior = vec3(0.40, 0.41, 0.42) * (0.85 + 0.15 * rib);
			}
			// Recessed display cases, aligned vertical frames and an overhead light rail.
			float jamb = boxmask(vec2(sx,h),vec2(.105,.20),vec2(.895,shop_h-1.51),vec2(aa.x,.035));
			float split = smoothstep(.009,.009+aa.x,abs(sx-.5));
			float display = jamb * split * (shutter ? 0.0 : 1.0);
			interior = mix(interior, vec3(.046,.085,.115) * (.6+.7*sr),display);
			albedo = mix(wall * 0.55, interior, opening);
			rough = mix(0.8, shutter ? 0.45 : 0.12, opening);
			metal = shutter ? opening * 0.6 : 0.0;
			albedo = mix(albedo, sign_col, sign_band);
			rough = mix(rough, 0.35, sign_band);
			float open_now = shutter ? 0.0 : step(sr, 0.15 + 0.85 * shop_open);
			vec3 warm = mix(vec3(1.0, 0.74, 0.45), vec3(0.8, 0.9, 1.0), step(0.6, h1(vec2(sid, 9.7))));
			// Lit interiors: brighter near the ceiling, falling off toward the floor.
			float glow = mix(0.35, 1.0, smoothstep(0.0, shop_h - 1.4, h));
			emit += warm * opening * open_now * (0.45 + 0.35 * sr) * glow * 0.75;
			emit += sign_col * sign_band * 0.35 * step(0.6, sr) * shop_open;
			emit *= night * (1.0 - opening + display);
			float lamp_row = boxmask(vec2(sx,h),vec2(.12,shop_h-1.75),vec2(.88,shop_h-1.58),vec2(aa.x,.045));
			emit += lamp_row * display * warm * (night+.14) * open_now;
			// Six original bilingual lightboxes from hk_brands.json. Explicit gradients
			// keep the mip footprint continuous at shop boundaries.
			float board = boxmask(vec2(sx,h),vec2(.055,shop_h-1.22),vec2(.945,shop_h-.18),vec2(aa.x,.035));
			board *= step(.24,sr) * (1.0-smoothstep(55.,120.,dist));
			vec2 st = vec2(u/(sbay*.94*6.),-h/1.11);
			vec2 tile = vec2((floor(6.*sr)+clamp((sx-.03)/.94,.012,.988))/6.,clamp((shop_h-.15-h)/1.11,.015,.985));
			vec3 ink = textureGrad(signs,tile,dFdx(st),dFdy(st)).rgb;
			vec3 tubes = textureGrad(sign_glow,tile,dFdx(st),dFdy(st)).rgb;
			albedo = mix(albedo,ink,board);
			emit = mix(emit, tubes*(.22+1.65*night*shop_open),board);
		} else {
			float wx0, wx1, wy0, wy1;
			if (style == 0) { wx0 = 0.04; wx1 = 0.96; wy0 = 0.03; wy1 = 0.80; }
			else if (style == 1) { wx0 = 0.18; wx1 = 0.72; wy0 = 0.30; wy1 = 0.80; }
			else if (style == 2) { wx0 = 0.14; wx1 = 0.86; wy0 = 0.22; wy1 = 0.82; }
			else { wx0 = 0.14; wx1 = 0.86; wy0 = 0.28; wy1 = 0.84; }
			float win = boxmask(cell, vec2(wx0, wy0), vec2(wx1, wy1), aa);
			// Coverage of the pattern, for distant (anti-aliased) shading.
			float coverage = (wx1 - wx0) * (wy1 - wy0);
			float curtain = h1(cell_id + vec2(seed * 5.0, 0.0));
			vec3 glass = style == 0 ? wall : mix(vec3(0.035, 0.045, 0.05), vec3(0.16, 0.15, 0.13), step(0.7, curtain) * curtain);
			float glass_rough = style == 0 ? 0.05 : 0.08;
			float glass_metal = style == 0 ? 0.55 : 0.0;
			// Tile/concrete texture with rain streaks below sills.
			float streak = fbm(vec2(u * 1.7, h * 0.06 + seed * 13.0));
			vec3 surface = wall * (0.86 + 0.22 * streak);
			if (style == 1) surface *= 0.96 + 0.06 * step(0.5, fract(u * 3.3)) * step(0.5, fract(h * 3.3));
			if (style == 2) surface *= 0.78 + 0.30 * fbm(vec2(u * 0.6, h * 0.25 + seed * 4.0));
			// Window frames and transoms. Fade narrow members before they alias.
			float bars = 1.0 - smoothstep(.009,.014+aa.x,abs(cell.x-.50));
			float transom = 1.0 - smoothstep(.012,.017+aa.y,abs(cell.y-.65));
			float frame = max(bars,transom) * (1.0-smoothstep(.01,.065,max(fw.x,fw.y))) * win;
			glass *= mix(.7,1.16,smoothstep(wy0,wy1,cell.y));
			vec3 frame_col = vec3(0.55, 0.57, 0.58);
			// Split-unit air conditioners under some residential windows.
			float ac = 0.0;
			if (style == 1 || style == 2) {
				float has_ac = step(0.45, h1(cell_id + vec2(7.0, seed)));
				ac = has_ac * boxmask(cell, vec2(0.74, 0.06), vec2(0.94, 0.28), aa);
			}
			vec3 near_col = mix(surface, glass, win);
			if (style == 0) near_col = mix(frame_col, glass, win);
			near_col = mix(near_col,frame_col*.55,frame);
			near_col = mix(near_col, vec3(0.80, 0.80, 0.78), ac);
			float near_rough = mix(0.82, glass_rough, win);
			near_rough = mix(near_rough, 0.55, ac);
			float near_metal = mix(style == 0 ? 0.7 : 0.0, glass_metal, win);
			vec3 far_col = style == 0 ? mix(frame_col, glass, 0.9) : mix(surface, vec3(0.06), coverage * 0.85);
			albedo = mix(far_col, near_col, detail);
			rough = mix(style == 0 ? 0.1 : 0.7, near_rough, detail);
			metal = mix(style == 0 ? 0.5 : 0.0, near_metal, detail);
			// Window recess shading.
			float edge = boxmask(cell, vec2(wx0 + 0.04, wy0 + 0.06), vec2(wx1 - 0.04, wy1 - 0.04), aa);
			ao = mix(1.0, mix(0.55, 1.0, edge), win * detail);
			// Night: lit windows. Residential light is mostly cool fluorescent.
			float frac = style == 0 || style == 3 ? lit_fraction * 0.8 : lit_fraction;
			float lit = step(win_rand, frac) * step(h, bh - 1.0);
			vec3 lamp = mix(vec3(0.82, 0.90, 1.0), vec3(1.0, 0.78, 0.52), step(0.62, h3(vec3(cell_id, seed * 3.0 + 1.0))));
			float dim = 0.25 + 0.75 * pow(h1(cell_id + vec2(2.0, seed)), 1.5);
			// Far away each window is sub-pixel: emit the facade's average glow
			// (lit share x window area x mean dimming) instead of per-cell speckle.
			// Keep floor-by-floor and building-by-building variety in the average.
			float floor_rand = h1(vec2(cell_id.y, seed * 13.0));
			float floor_lit = smoothstep(0.25, 1.1, floor_rand + (frac - 0.45)) * (0.55 + 0.45 * h1(vec2(cell_id.y, seed * 29.0)));
			vec3 avg_lamp = mix(vec3(0.75, 0.85, 1.0), vec3(1.0, 0.8, 0.55), step(0.55, fract(seed * 5.3)));
			float far = coverage * floor_lit * (0.45 + 0.7 * fract(seed * 17.0)) * 0.75;
			emit = mix(avg_lamp * far, lamp * lit * dim * win * (1.0-frame), detail) * night * .62;
			// Crown and top-floor LED lighting on towers, as on the harbour skyline.
			if (bh > 90.0) {
				vec3 led = pick(fract(seed * 3.7), vec3(0.9, 0.95, 1.0), vec3(0.35, 0.6, 1.0), vec3(0.75, 0.4, 1.0), vec3(0.3, 0.95, 0.85), vec3(1.0, 0.75, 0.4));
				float crown = smoothstep(bh - 7.0, bh - 5.0, h) * step(h, bh - 0.5);
				float rib = step(0.8, fract(u / 6.0)) * step(bh * 0.55, h) * step(0.6, fract(seed * 11.0));
				emit += led * (crown * 2.2 + rib * 0.6) * night;
			}
		}
	}
	// Wet streets and facades after rain.
	rough = mix(rough, rough * 0.35, wet * step(n.y, 0.55));
	albedo *= mix(1.0, 0.75, wet);

	ALBEDO = albedo;
	ROUGHNESS = rough;
	METALLIC = metal;
	SPECULAR = 0.5;
	AO = ao;
	AO_LIGHT_AFFECT = 0.25;
	EMISSION = emit * emission_gain;
}
