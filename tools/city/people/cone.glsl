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
