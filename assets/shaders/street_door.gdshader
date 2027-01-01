shader_type spatial;
// Street doors, all of one block on two sheets (tools/city/doors/doors.py, rule 25). Up to SWAP metres a door is real shapes, beyond it a flat picture; between SWAP and GONE dots of both show.
// COLOR: the paint, and in .a how much of the sky gets in. UV: the sheet of printed parts.
// UV2.x: what it is made of (0 paint, 1 steel, 2 bronze, 3 glass, 4 printed, 5 lamp, 6 the flat picture), plus a half for a warm lamp. UV2.y: light from the lamps of the hall, worked out per corner.
render_mode cull_back;
uniform sampler2D paint : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D relief : filter_linear_mipmap_anisotropic, repeat_disable, hint_default_black;
uniform float night = 0.0;
const float SWAP = 42.0;
const float GONE = 47.0;
varying flat vec3 along;
varying flat vec3 upward;
void vertex() {
	if (UV2.x < 5.9 && distance((MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz, CAMERA_POSITION_WORLD) > GONE + 4.0) VERTEX = vec3(0.0);      // a shape without size costs next to nothing
	along = (MODELVIEW_MATRIX * vec4(cross(vec3(0.0, 1.0, 0.0), NORMAL), 0.0)).xyz;
	upward = (MODELVIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
}
void fragment() {
	int kind = int(floor(UV2.x + 0.01));
	float far = smoothstep(SWAP, GONE, length(VERTEX));
	float dots = fract(52.9829189 * fract(dot(floor(FRAGCOORD.xy), vec2(0.06711056, 0.00583715))));
	if (kind == 6 ? far <= dots : far > dots) discard;
	float warm = step(0.25, fract(UV2.x + 0.01));
	vec3 c = COLOR.rgb;
	float metal = 0.0;
	float rough = 0.8;
	if (kind == 1) { metal = 0.65; rough = 0.36; }
	if (kind == 2) { metal = 0.6; rough = 0.42; }
	if (kind == 4) {
		c = texture(paint, UV).rgb;
		vec2 e = 1.5 / vec2(textureSize(relief, 0));
		vec2 up = texture(relief, UV).rg;
		vec2 s = vec2(texture(relief, UV + vec2(e.x, 0.0)).r - texture(relief, UV - vec2(e.x, 0.0)).r, texture(relief, UV - vec2(0.0, e.y)).r - texture(relief, UV + vec2(0.0, e.y)).r);
		if (dot(s, s) > 1e-5) NORMAL = normalize(NORMAL - normalize(along) * s.x * 0.9 - normalize(upward) * s.y * 0.9);
		metal = up.g * 0.55;
		rough = mix(0.45, 0.34, up.g);
	}
	float sky = COLOR.a;
	float light = UV2.y;
	if (kind == 6) {
		c = texture(paint, UV).rgb;
		vec3 q = texture(relief, UV).rgb;
		sky = q.r;
		light = q.b * 2.7;
	}
	vec3 lamp = mix(vec3(0.90, 1.0, 0.93), vec3(1.0, 0.80, 0.54), warm);
	ALBEDO = c;
	METALLIC = metal;
	ROUGHNESS = rough;
	SPECULAR = 0.4;
	AO = sky;
	AO_LIGHT_AFFECT = 0.25;
	EMISSION = kind == 5 ? lamp * mix(1.4, 2.6, night) : c * lamp * light * mix(0.16, 0.62, night);
}
