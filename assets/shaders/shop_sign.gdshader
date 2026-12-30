shader_type spatial;
// Name boards, awning edges and the flat pictures of shop windows, all of one block on one sheet (tools/city/constructor/shops.py).
// COLOR.r: how bright at night. COLOR.g: 1 for a window, which is lit from inside by day too.
render_mode cull_back;
uniform sampler2D sheet : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float night = 0.0;
void fragment() {
	vec3 c = texture(sheet, UV).rgb;
	ALBEDO = c * (1.0 - COLOR.g);
	EMISSION = c * mix(0.84 * COLOR.g, COLOR.r, night);
	ROUGHNESS = 1.0;
	SPECULAR = 0.5 * (1.0 - COLOR.g);
}
