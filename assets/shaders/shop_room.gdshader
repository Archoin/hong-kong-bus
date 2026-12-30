// Written by tools/city/windows/make_shader.py from stack.glsl. Do not edit here.
// One flat panel that looks like a shop with three painted boards inside. scripts/shop_rooms.gd puts it over the flat picture of a window that is close to the camera.
// UV: place in the room, from its top left corner, 0 to 1. UV2: place of the flat picture on the sheet of the block.
shader_type spatial;
render_mode cull_back, unshaded, shadows_disabled;
uniform sampler2D back_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D mid_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D front_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D sheet : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D street_day : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D street_night : source_color, filter_linear_mipmap, repeat_disable;
uniform vec2 win = vec2(4.5, 2.52);
uniform vec3 depth = vec3(0.06, 0.36, 0.72);
uniform vec3 sway = vec3(0.0);
uniform vec3 side_col : source_color = vec3(0.7, 0.5, 0.3);
uniform float dim = 0.8;       // brightness at night: less for a mostly white room, or it would glow over its own drawing
uniform float night = 0.0;
uniform float ready = 1.0;     // 0: the flat picture, 1: the room
varying flat vec2 street_pos;
// The window itself. Shared by the game shader and by the review page, so both show the same thing.
// p: where the eye hits the glass, in metres from the top left corner. dir: the way it looks, x right, y down, z into the shop.
// The glass may show only a part of the room (a narrow opening, a side pane). p and win always belong to the whole room, so its walls stay where they are.
// Needs: back_tex, mid_tex, front_tex, street_tex; win (width, height of the room), depth (front, middle, back), sway (cm), side_col, glass, night, now.
const float BOARD = 0.022;      // thickness of each cut-out, in metres
vec2 layer_uv(vec2 p, vec3 dir, float d, float move, float now) {
	return (p + dir.xy / dir.z * d + vec2(move * 0.01 * sin(now * 1.7 + d * 20.0), 0.0)) / win;
}
vec4 cutout(int which, vec2 uv, float blur) {
	if (which == 0) return textureLod(front_tex, uv, blur);
	return textureLod(mid_tex, uv, blur);
}
float level(vec2 uv) {          // picture detail for this distance. Worked out here because the layers move separately
	vec2 px = uv * vec2(textureSize(back_tex, 0));
	return max(0.0, 0.5 * log2(max(dot(dFdx(px), dFdx(px)), dot(dFdy(px), dFdy(px)))) - 0.35);
}
float alpha_at(int which, vec2 uv, float blur) {
	if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return 0.0;
	return cutout(which, uv, blur).a;
}
vec3 window_color(vec2 p, vec3 dir, float now) {
	// where the eye would hit the side walls, floor or ceiling of the box
	float tx = (dir.x > 0.0 ? win.x - p.x : p.x) / max(abs(dir.x), 0.0001);
	float ty = (dir.y > 0.0 ? win.y - p.y : p.y) / max(abs(dir.y), 0.0001);
	float reach = min(tx, ty) * dir.z;
	vec2 uv_b = layer_uv(p, dir, depth.z, sway.z, now), uv_m = layer_uv(p, dir, depth.y, sway.y, now), uv_f = layer_uv(p, dir, depth.x, sway.x, now);
	float lb = level(uv_b), lm = level(uv_m), lf = level(uv_f);
	vec3 c = textureLod(back_tex, clamp(uv_b, 0.002, 0.998), lb).rgb;
	// light comes from a tube above the glass, so shadows fall down and spread with distance
	float gap = depth.z - depth.y;
	c *= 1.0 - 0.42 * alpha_at(1, uv_b - vec2(0.0, gap * 0.22) / win, 3.0 + gap * 5.0);
	if (reach < depth.z) {
		float k = reach / depth.z;
		c = side_col * (ty < tx ? (dir.y < 0.0 ? 1.15 : 0.55) : 0.82) * (1.0 - 0.45 * k);
	}
	for (int i = 1; i >= 0; i--) {
		float d = i == 1 ? depth.y : depth.x;
		if (reach < d) continue;
		vec2 uv = i == 1 ? uv_m : uv_f;
		float l = i == 1 ? lm : lf;
		vec4 t = cutout(i, clamp(uv, 0.0, 1.0), l);
		// the cut edge of the board
		float edge = 0.0;
		vec2 step_uv = dir.xy / dir.z * BOARD / win;
		for (int n = 1; n <= 4; n++) edge = max(edge, alpha_at(i, uv + step_uv * float(n) * 0.25, l));
		vec3 e = vec3(0.60, 0.45, 0.30);
		vec3 face = t.rgb;
		if (i == 1) {
			float g = depth.y - depth.x;
			float s = 1.0 - 0.38 * alpha_at(0, uv - vec2(0.0, g * 0.22) / win, 3.0 + g * 5.0);
			face *= s; e *= s;
		}
		c = mix(c, e, edge * (1.0 - t.a));
		c = mix(c, face, t.a);
	}
	return c;
}
vec3 glass_over(vec3 c, vec2 p, vec3 dir, vec2 along) {
	vec3 glass = mix(vec3(1.0, 0.018, 0.715), vec3(1.0, 0.02, 1.3), night);
	// what the glass shows: a picture of the other side of the street, 13 m away. along: position on the street, in metres
	vec3 r = vec3(dir.xy, -dir.z);
	vec2 q = (along + p + r.xy / dir.z * 13.0 + vec2(20.0, 9.0)) / vec2(40.0, 15.0);
	vec2 m = vec2(1.0 - abs(fract(q.x * 0.5) * 2.0 - 1.0), clamp(q.y, 0.01, 0.99));
	vec3 s = mix(texture(street_day, m).rgb, texture(street_night, m).rgb, night);
	float f = 0.04 + 0.96 * pow(1.0 - clamp(dir.z, 0.0, 1.0), 5.0);      // real glass: 4 % head-on, much more from the side
	float k = clamp(f * glass.x + glass.y, 0.0, 0.92);
	return c * (1.0 - k) + s * k * glass.z;
}

void vertex() { street_pos = vec2(COLOR.r * 80.0, 0.0); }
void fragment() {
	// a shop window stands upright, so the room is squared up by the world's up and not by the texture
	vec3 up = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz), n = normalize(NORMAL), v = -VIEW;
	vec3 dir = vec3(dot(v, normalize(cross(up, n))), -dot(v, up), max(dot(v, -n), 0.06));
	vec2 p = UV * win;
	float bright = mix(0.84, dim, night);
	vec3 far = texture(sheet, UV2).rgb;
	vec3 room = glass_over(window_color(p, dir, TIME) * bright, p, dir, street_pos);
	ALBEDO = mix(far * bright, room, ready);
}
