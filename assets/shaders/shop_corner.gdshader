// A shop round a corner (tools/city/windows/corner.py), put by scripts/shop_rooms.gd over the flat pictures of its windows. The room is real: every ray goes through the glass and meets boards, walls, floor and ceiling where they stand.
// Room space: x along the front, y down from the ceiling, z into the shop, in metres. The three pictures stand parallel to the front, so another street sees them from the side.
shader_type spatial;
render_mode cull_back, unshaded, shadows_disabled;
uniform sampler2D back_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D mid_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D front_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D sheet : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D street_day : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D street_night : source_color, filter_linear_mipmap, repeat_disable;
uniform vec3 room_o;                 // where x and z are 0, at the height of the ceiling
uniform vec3 room_r;                 // along the front
uniform vec3 room_n;                 // out into the street
uniform float left = 0.0;            // x of the left edge of the pictures
uniform vec2 win = vec2(6.0, 2.6);   // width and height of the pictures
uniform vec3 depth = vec3(0.2, 1.0, 2.0);
uniform vec3 sway = vec3(0.0);
uniform vec4 ends = vec4(-1e3, 1e3, -1e3, 1e3);   // where the middle and the front board begin and end, along x
uniform vec3 side_col : source_color = vec3(0.7, 0.5, 0.3);
uniform float dim = 0.8;
uniform float night = 0.0;
uniform float ready = 1.0;           // 0: the flat picture on the sheet (UV2), 1: the room
const int MOST = 12;
uniform int walls = 0;
uniform vec4 wall[MOST];             // from x, z to x, z, the inside on the right hand
uniform vec4 hole[MOST];             // the opening: from and to along the wall, top and bottom. z < 0: none. x < 0 as well: the back wall
const float BOARD = 0.022;           // thickness of a board
const vec3 CARD = vec3(0.60, 0.45, 0.30);
varying vec3 at;

vec2 uv_on(vec3 q, float d) { return vec2((q.x - left) / win.x + sway[d < depth.x + 0.001 ? 0 : 1] * 0.01 * sin(TIME * 1.7 + d * 20.0) / win.x, q.y / win.y); }
vec4 board_at(bool front, vec2 uv, vec2 dx, vec2 dy) {
	float x = left + uv.x * win.x;
	if (uv.y < 0.0 || uv.y > 1.0 || x < (front ? ends.z : ends.x) || x > (front ? ends.w : ends.y)) return vec4(0.0);
	return front ? textureGrad(front_tex, uv, dx, dy) : textureGrad(mid_tex, uv, dx, dy);
}
void vertex() {
	vec3 v = VERTEX - room_o;
	at = vec3(dot(v, room_r), -v.y, -dot(v, room_n));
}
void fragment() {
	vec3 v = normalize((INV_VIEW_MATRIX * vec4(-VIEW, 0.0)).xyz);
	vec3 o = at, dir = vec3(dot(v, room_r), -v.y, -dot(v, room_n));
	// how far to the wall, floor or ceiling
	float t = 1e4, along = 0.0; int hit = -1;
	for (int i = 0; i < walls; i++) {
		vec2 a = wall[i].xy, e = wall[i].zw - a; float l = length(e); e /= l;
		vec2 n = vec2(-e.y, e.x);                       // into the room
		float f = dot(dir.xz, n);
		if (f > -1e-5) continue;
		float s = dot(a - o.xz, n) / f;
		if (s > 0.0 && s < t) { t = s; hit = i; along = dot(o.xz + dir.xz * s - a, e); }
	}
	float up = ((dir.y > 0.0 ? win.y : 0.0) - o.y) / (abs(dir.y) < 1e-5 ? 1e-5 : dir.y);
	bool flat_ = up < t; float reach = min(t, up); vec3 q = o + dir * reach;
	// the back picture, and the same goods on along the side walls that have no window
	vec2 bu = vec2((q.x - left) / win.x, q.y / win.y); bool goods = hit >= 0 && !flat_ && hole[hit].z < 0.0; float shade = 1.0;
	if (goods && hole[hit].x >= 0.0) {
		float over = depth.z - q.z; bool right = q.x > left + win.x * 0.5;
		bu.x = right ? over / win.x : 1.0 - over / win.x; shade = 0.8;
	}
	float grow = 1.0 + reach / max(length((INV_VIEW_MATRIX * vec4(VERTEX, 0.0)).xyz), 0.5);
	// size of a dot of the screen there
	float dot_ = length(VERTEX) * max(length(dFdx(v)), length(dFdy(v))) * 0.8 * grow;
	vec3 c;
	if (goods) c = textureGrad(back_tex, clamp(bu, 0.002, 0.998), vec2(dot_ / win.x / max(abs(dot(dir.xz, vec2(0.0, 1.0))), 0.3), 0.0), vec2(0.0, dot_ / win.y)).rgb * shade;
	else c = side_col * (flat_ ? (dir.y < 0.0 ? 1.15 : 0.55) : 0.82) * (1.0 - 0.3 * clamp(q.z / depth.z, 0.0, 1.0));
	if (goods && hole[hit].x < 0.0) {                          // the shadow of the middle board on the back wall
		vec2 m = uv_on(vec3(q.x, q.y - (depth.z - depth.y) * 0.22, 0.0), depth.y); float b = 0.03 + (depth.z - depth.y) * 0.03;
		c *= 1.0 - 0.36 * board_at(false, m, vec2(b, 0.0), vec2(0.0, b)).a;
	}
	if (flat_ && dir.y > 0.0) for (int i = 0; i < 2; i++) { float g = q.z - depth[i]; c *= 1.0 - 0.35 * exp(-abs(g) * 6.0); }      // the boards stand on the floor
	if (hit >= 0 && !flat_ && hole[hit].z >= 0.0) {            // out through another window
		vec4 h = hole[hit]; float y = q.y;
		if (along > h.x && along < h.y && y > h.z && y < h.w) {
			vec2 e = normalize(wall[hit].zw - wall[hit].xy); float away = max(-dot(dir.xz, vec2(-e.y, e.x)), 0.06);      // the houses 13 m away on that street
			vec2 m = (vec2(along + dot(dir.xz, e) / away * 13.0, y - h.z + dir.y / away * 13.0) + vec2(20.0, 9.0)) / vec2(40.0, 15.0);
			m = vec2(abs(fract(m.x * 0.5) * 2.0 - 1.0), clamp(m.y, 0.01, 0.99));
			c = mix(textureLod(street_day, m, 1.0).rgb * 0.85, textureLod(street_night, m, 1.0).rgb, night);
			if (min(min(along - h.x, h.y - along), min(y - h.z, h.w - y)) < 0.04) c = vec3(0.03, 0.035, 0.04);
		}
	}
	// the two boards, the farther one first
	int first = dir.z > 0.0 ? 1 : 0;
	for (int k = 0; k < 2; k++) {
		int i = k == 0 ? first : 1 - first; float d = depth[i];
		float z = abs(dir.z) < 0.004 ? (dir.z < 0.0 ? -0.004 : 0.004) : dir.z;
		float a = (d - o.z) / z, b = (d + BOARD - o.z) / z, near = max(min(a, b), 0.0), far = min(max(a, b), reach);
		if (far <= near) continue;
		vec2 slant = vec2(dot_ * max(1.0, 1.0 / max(abs(dir.z), 0.05)), 0.0) / win;
		vec2 gx = slant, gy = vec2(0.0, dot_) / win;
		vec4 face = board_at(i == 0, uv_on(o + dir * near, d), gx, gy);
		float edge = 0.0;
		for (int n = 1; n <= 10; n++) edge = max(edge, board_at(i == 0, uv_on(o + dir * mix(near, far, float(n) * 0.1), d), gx, gy).a);
		vec3 look = dir.z > 0.0 ? face.rgb : face.rgb * 0.8;    // printed on both sides; the back is in the shade
		vec3 e = CARD;
		if (i == 1 && dir.z > 0.0) {
			float g = depth.y - depth.x; vec2 m = uv_on(o + dir * near - vec3(0.0, g * 0.22, 0.0), depth.x);
			look *= 1.0 - 0.3 * board_at(true, m, vec2(0.03, 0.0), vec2(0.0, 0.03)).a;
		}
		c = mix(c, e, edge * (1.0 - face.a));
		c = mix(c, look, face.a);
	}
	c *= mix(0.84, dim, night);
	// the glass itself: the other side of this window's own street
	vec3 n = normalize(NORMAL), w = -VIEW, u = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	vec3 g = vec3(dot(w, normalize(cross(u, n))), -dot(w, u), max(dot(w, -n), 0.06));
	vec2 r = (vec2(COLOR.r * 80.0, 0.0) + UV + g.xy / g.z * 13.0 + vec2(20.0, 9.0)) / vec2(40.0, 15.0);
	vec2 m = vec2(1.0 - abs(fract(r.x * 0.5) * 2.0 - 1.0), clamp(r.y, 0.01, 0.99));
	float f = clamp(0.04 + 0.96 * pow(1.0 - clamp(g.z, 0.0, 1.0), 5.0) + mix(0.018, 0.02, night), 0.0, 0.92);
	c = c * (1.0 - f) + mix(texture(street_day, m).rgb * 0.715, texture(street_night, m).rgb * 1.3, night) * f;
	ALBEDO = mix(texture(sheet, UV2).rgb * mix(0.84, dim, night), c, ready);
}
