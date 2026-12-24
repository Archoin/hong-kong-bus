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
