shader_type spatial;
// Name boards, awning edges and the flat pictures of shop windows, all of one block on one sheet (tools/city/constructor/shops.py).
// COLOR.r: how bright at night. COLOR.g: 1 for a window, which is lit from inside by day too.
// COLOR.a: 0 for a name board (tools/city/windows/titles.py). Its picture is flat colour; UV2 is its picture by night, the relief says what stands out, and all light and shade comes from that.
//   Then COLOR.r is two thirds of its own light, and COLOR.b is 0.5 for lamps over the board, 1 for lamps and gilded letters.
render_mode cull_back;
uniform sampler2D sheet : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D relief : filter_linear_mipmap_anisotropic, repeat_disable, hint_default_black;     // red, green: slope. blue: 1 on the letters
uniform float relief_part = 0.0;       // the relief is as large as the top of the sheet: this share of its height. 0: none
uniform float night = 0.0;
varying flat vec3 along;
varying flat vec3 upward;
void vertex() {
	along = (MODELVIEW_MATRIX * vec4(cross(vec3(0.0, 1.0, 0.0), NORMAL), 0.0)).xyz;
	upward = (MODELVIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
}
void fragment() {
	vec3 c = texture(sheet, UV).rgb;
	ALBEDO = c * (1.0 - COLOR.g);
	EMISSION = c * mix(0.84 * COLOR.g, COLOR.r, night);
	ROUGHNESS = 1.0;
	SPECULAR = 0.5 * (1.0 - COLOR.g);
	if (COLOR.a < 0.5) {
		vec3 b = relief_part > 0.0 ? texture(relief, vec2(UV.x, UV.y / relief_part)).rgb : vec3(0.5, 0.5, 0.0);
		vec2 s = b.rg * 2.0 - 1.0;
		vec3 n = vec3(s, sqrt(max(1.0 - dot(s, s), 0.05)));
		float lamp = step(0.25, COLOR.b), metal = step(0.75, COLOR.b);
		NORMAL = normalize(normalize(along) * n.x + normalize(upward) * n.y + NORMAL * n.z);
		METALLIC = metal * b.b * 0.45;
		ROUGHNESS = mix(0.75, 0.35, b.b);
		// lamps in a row over the board: the slope of each letter decides how much light it gets
		vec3 to_lamp = vec3(0.0, 0.8, 0.6);
		float lit = max(dot(normalize(n), to_lamp), 0.0) / to_lamp.z;
		float shine = pow(max(dot(normalize(n), normalize(to_lamp + vec3(0.0, 0.0, 1.0))), 0.0), 24.0) * b.b * (0.15 + metal * 0.5);
		vec3 dark = texture(sheet, UV2).rgb;
		ALBEDO = mix(c, dark, step(0.5, night));
		EMISSION = night * (dark * COLOR.r * 1.5 + lamp * vec3(1.0, 0.86, 0.66) * (dark * lit * 0.48 + shine * 0.35));
	}
}
