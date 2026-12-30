shader_type spatial;
// A flat panel that says "TODO: ads", "TODO: shopfronts" and so on, over the place of something the photos show and nobody has made yet.
// UV: metres from the panel's lower left corner. UV2: (32 * kind + width, height) in metres. COLOR: the panel. Kinds: MARKS in tools/city/build_shells.py.

uniform bool show = true;

// 5 x 7 dots each, top row first.
const int FONT[161] = {
	31,4,4,4,4,4,4,          // T
	14,17,17,17,17,17,14,    // O
	30,17,17,17,17,17,30,    // D
	0,4,4,0,4,4,0,           // :
	0,0,14,1,15,17,15,       // a
	1,1,15,17,17,17,15,      // d
	0,0,15,16,14,1,30,       // s
	16,16,30,17,17,17,17,    // h
	0,0,14,17,17,17,14,      // o
	0,0,30,17,30,16,16,      // p
	6,8,28,8,8,8,8,          // f
	0,0,22,25,16,16,16,      // r
	0,0,30,17,17,17,17,      // n
	8,8,28,8,8,9,6,          // t
	0,0,26,21,21,21,21,      // m
	0,0,14,17,31,16,14,      // e
	4,0,12,4,4,4,14,         // i
	0,0,15,17,15,1,14,       // g
	0,0,17,17,21,21,10,      // w
	16,16,30,17,17,17,30,    // b
	0,0,17,17,17,19,13,      // u
	12,4,4,4,4,4,14,         // l
	0,0,0,0,0,0,0            // space
};
const int HEAD[5] = {0,1,2,1,3};
const int LENGTH[9] = {3, 10, 9, 5, 5, 6, 7, 13, 13};
const int WORDS[117] = {
	4,5,6,22,22,22,22,22,22,22,22,22,22,          // ads
	6,7,8,9,10,11,8,12,13,6,22,22,22,             // shopfronts
	6,7,8,9,22,12,4,14,15,22,22,22,22,            // shop name
	6,16,17,12,6,22,22,22,22,22,22,22,22,         // signs
	5,8,8,11,6,22,22,22,22,22,22,22,22,           // doors
	17,4,11,4,17,15,22,22,22,22,22,22,22,         // garage
	4,18,12,16,12,17,6,22,22,22,22,22,22,         // awnings
	19,20,16,21,5,16,12,17,22,12,4,14,15,         // building name
	6,13,11,15,15,13,22,18,16,12,5,8,18           // street window
};

// The size of a dot if the words stand in one line, or in two.
float dot_size(vec2 size, float columns, float rows) {
	return min(size.x * 0.88 / columns, size.y * 0.72 / rows);
}

float words(vec2 m, vec2 size, int kind) {
	int n = LENGTH[kind];
	float one = float(6 * (n + 6) - 1);
	float two = float(6 * max(n, 5) - 1);
	// On a tall narrow panel the words stand on their side.
	float upright = max(dot_size(size, one, 7.0), dot_size(size, two, 16.0));
	float turned = max(dot_size(size.yx, one, 7.0), dot_size(size.yx, two, 16.0));
	if (turned > 1.6 * upright) {
		m = vec2(m.y, size.x - m.x);
		size = size.yx;
	}
	bool single = dot_size(size, one, 7.0) >= dot_size(size, two, 16.0);
	float columns = single ? one : two;
	float rows = single ? 7.0 : 16.0;
	vec2 g = (m - 0.5 * size) / dot_size(size, columns, rows) + 0.5 * vec2(columns, rows);
	g.y = rows - g.y;
	if (g.x < 0.0 || g.y < 0.0 || g.y >= rows) return 0.0;
	bool second = !single && g.y > 8.0;
	if (second) g.y -= 9.0;
	if (g.y < 0.0 || g.y >= 7.0) return 0.0;
	int place = int(g.x / 6.0);
	int column = int(g.x) - 6 * place;
	if (column > 4) return 0.0;
	if (single && place > 5) {
		second = true;
		place -= 6;
	}
	if (place >= (second ? n : 5)) return 0.0;
	int letter = second ? WORDS[13 * kind + place] : HEAD[place];
	return float((FONT[7 * letter + int(g.y)] >> (4 - column)) & 1);
}

void fragment() {
	if (!show) discard;
	int kind = clamp(int(floor((UV2.x + 0.001) / 32.0)), 0, 8);
	vec2 size = vec2(UV2.x - 32.0 * float(kind), UV2.y);
	vec2 edge = min(UV, size - UV);
	float frame = step(min(edge.x, edge.y), clamp(0.05 * min(size.x, size.y), 0.03, 0.12));
	ALBEDO = mix(COLOR.rgb, vec3(0.012), max(frame, words(UV, size, kind)));
	EMISSION = ALBEDO * 0.12;   // still readable at night
	ROUGHNESS = 0.8;
	SPECULAR = 0.2;
}
