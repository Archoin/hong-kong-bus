// Written by tools/city/people/export_game.gd. Change walk.glsl, cone.glsl or that script, then run it again.
shader_type spatial;
const vec4 LOOK = vec4(1.3300, 0.9400, 1.0500, -0.6000);
const vec2 LOOK2 = vec2(0.1200, 0.0000);
instance uniform vec3 u_body;
instance uniform vec3 u_skin;
instance uniform vec3 u_hair;
instance uniform float hop;      // how many hops this person has made: a whole number is feet on the ground
instance uniform float walking;  // 0 standing, 1 on the way
// How each style moves. Shared by the game engine test and the web page.
// part: 0 body, 1 and 2 legs, 3 and 4 arms. pivot: height where the leg or arm swings.
// move: 0 hop, 1 waddle, 2 card on a stand, 3 short legs, 4 walk. go: 0 standing, 1 walking.
void turn_x(inout vec3 p, inout vec3 n, float y, float a) {
	float c = cos(a), s = sin(a);
	p.y -= y;
	p = vec3(p.x, p.y * c - p.z * s + y, p.y * s + p.z * c);
	n = vec3(n.x, n.y * c - n.z * s, n.y * s + n.z * c);
}
void turn_z(inout vec3 p, inout vec3 n, float a) {
	float c = cos(a), s = sin(a);
	p = vec3(p.x * c - p.y * s, p.x * s + p.y * c, p.z);
	n = vec3(n.x * c - n.y * s, n.x * s + n.y * c, n.z);
}
void turn_y(inout vec3 p, inout vec3 n, float a) {
	float c = cos(a), s = sin(a);
	p = vec3(p.x * c + p.z * s, p.y, -p.x * s + p.z * c);
	n = vec3(n.x * c + n.z * s, n.y, -n.x * s + n.z * c);
}
void move_person(inout vec3 p, inout vec3 n, float part, float pivot, float t, float go, float move) {
	float w = t * 6.2831853;
	if (move < 0.5) {
		float h = abs(sin(w * 0.5));
		turn_x(p, n, 0.0, (0.05 - 0.10 * h) * go);
		p.y += 0.13 * h * go;
	} else if (move < 1.5) {
		turn_z(p, n, 0.10 * sin(w) * go);
		turn_y(p, n, 0.16 * cos(w) * go);
		p.y += 0.02 * abs(sin(w)) * go;
	} else if (move < 2.5) {
		turn_z(p, n, 0.07 * sin(w) * go);
		turn_y(p, n, 0.42 * sin(w + 1.57) * go);
		p.y += 0.05 * abs(sin(w)) * go;
	} else {
		float big = move < 3.5 ? 0.75 : 0.55;
		if (part > 0.5) {
			float side = (part < 1.5 || part > 3.5) ? 1.0 : -1.0;
			turn_x(p, n, pivot, side * sin(w) * (part > 2.5 ? 0.45 : big) * go);
		}
		if (move < 3.5) turn_z(p, n, 0.06 * sin(w) * go);
		p.y += 0.035 * abs(cos(w)) * go;
	}
}
// Reshapes the plain ball and cone. Shared by the game engine test and the web page.
// body: base radius, height of the cone and ball radius of this person, before any change.
// look: ball size, total height, width (1 = unchanged), curve (above 0 a bell, below 0 a dome). look2: tuck at the foot, waist.
float cone_plain(float u, vec3 body) { return mix(body.x, 0.085, u); }
float cone_side(float u, vec3 body, vec4 look, vec2 look2) {
	float k = exp2(look.w * 1.25);
	float r = mix(body.x * look.z, 0.085 * mix(1.0, look.x, 0.6), 1.0 - pow(1.0 - u, k));
	r -= look2.x * body.x * look.z * exp(-u * u / 0.022);
	float a = (u - 0.44) / 0.15;
	return r - look2.y * 0.05 * exp(-a * a);
}
void reshape(inout vec3 p, inout vec3 n, float part, float pivot, vec3 body, vec4 look, vec2 look2) {
	// a bigger ball makes the cone shorter, so that the person stays as tall as asked
	float stretch = (look.y * (body.y + 1.72 * body.z) - 1.72 * body.z * look.x) / body.y;
	if (part > 4.5) {
		p = vec3(p.x, p.y - pivot, p.z) * look.x;
		p.y += body.y * stretch + 0.72 * body.z * look.x;
		return;
	}
	float len = body.y - 0.05, u = clamp((p.y - 0.05) / len, 0.0, 0.985), e = 0.01;
	float r = length(p.xz), side = cone_plain(u, body), push = cone_side(u, body, look, look2) - side;
	float slope = 0.0;
	if (p.y > 0.05) slope = ((cone_side(min(u + e, 0.99), body, look, look2) - cone_plain(min(u + e, 0.99), body)) - (cone_side(max(u - e, 0.0), body, look, look2) - cone_plain(max(u - e, 0.0), body))) / ((min(u + e, 0.99) - max(u - e, 0.0)) * len);
	if (r > 0.0001) {
		vec2 out_dir = p.xz / r;
		n.y = (n.y - slope * dot(n.xz, out_dir)) / stretch;
		n = normalize(n);
		p.xz += out_dir * push * min(1.0, r / (0.8 * side));
	}
	p.y *= stretch;
}

vec3 lin(vec3 c) { return mix(c / 12.92, pow((c + .055) / 1.055, vec3(2.4)), step(.04045, c)); }
varying flat vec3 paint;
void vertex() {
	float k = floor(COLOR.a * 255.0 + .5), mark = floor(k / 8.0), part = k - mark * 8.0;
	vec3 p = VERTEX, n = NORMAL;
	if (mark > 3.5) p *= u_body.z / 0.2700;
	if (mark < 2.5 || mark > 3.5) {
		reshape(p, n, part, UV.x, u_body, LOOK, LOOK2);
		move_person(p, n, part, UV.x, hop, walking, 0.0);
	}
	VERTEX = p; NORMAL = n;
	paint = mark > .5 && mark < 1.5 ? u_skin : mark > 1.5 && mark < 2.5 ? mix(u_skin, vec3(.87, .36, .30), .34) : mark > 3.5 && mark < 4.5 ? u_hair * COLOR.rgb : COLOR.rgb;
}
void fragment() { ALBEDO = lin(paint); ROUGHNESS = .42; SPECULAR = .5; }
