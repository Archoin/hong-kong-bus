shader_type spatial;
// Shopfronts, signs and street goods (tools/city/build_frontage.py). One shader, three materials:
//   kind 0  ShopFront  the front panel: open look and closed (roller shutter) look from one sheet
//   kind 1  ShopProp   plain coloured geometry (frames, awnings, goods): vertex colour
//   kind 2  ShopSign   fascia and blade sign faces: lit boxes
// ShopFront vertex data: COLOR.r / COLOR.g = opening / closing hour divided by 24 (static doors: 0 and 1, always "open"),
//   UV2 = offset in the sheet from the open look to the closed look.
// Sheet: RGB = colour, A = night glow, stored as 16 + 239 * glow (so no pixel is ever fully transparent).
// Deep sheet (emission texture): paper-theatre shops only. Open slot = back wall, A = where the glass is;
//   closed slot = cut-out layer with its own alpha. Both slide with the view direction.
render_mode cull_disabled;

uniform int kind = 0;
uniform sampler2D sheet : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D deep : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float hour = 14.5;
uniform float night : hint_range(0.0, 1.0) = 0.0;
uniform float wet : hint_range(0.0, 1.0) = 0.0;
uniform float day_emission_sign = 0.08;  // spec: signs stay at 8 % by day
uniform float day_emission_glass = 0.30; // open shop glass about 30 %: the photos show shop lights on in daytime
uniform float night_gain = 0.75;        // glow takes the art's own colour; the gain stays below white
uniform float px_per_m = 110.0;
uniform float depth_back = 0.2;         // metres behind the glass
uniform float depth_mid = 0.09;

varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

float decode_glow(float a) { return clamp((a - 16.0 / 255.0) * 255.0 / 239.0, 0.0, 1.0); }

void fragment() {
	vec3 n = normalize(wnrm);
	if (!FRONT_FACING) n = -n;
	if (kind == 1) {
		ALBEDO = COLOR.rgb * mix(1.0, 0.8, wet);
		ROUGHNESS = mix(0.85, 0.45, wet);
		SPECULAR = 0.3;
	} else if (kind == 2) {
		vec4 t = texture(sheet, UV);
		ALBEDO = t.rgb * mix(1.0, 0.85, wet);
		ROUGHNESS = mix(0.5, 0.3, wet);
		SPECULAR = 0.4;
		EMISSION = pow(t.rgb, vec3(1.25)) * decode_glow(t.a) * mix(day_emission_sign, night_gain, night);
	} else {
		vec2 ss = vec2(textureSize(sheet, 0));
		vec2 ds = vec2(textureSize(deep, 0));
		float vs = ss.y / ds.y;
		float open_h = COLOR.r * 24.0;
		float close_h = COLOR.g * 24.0;
		float o = 1.0;
		if (close_h < 23.5) {
			o = smoothstep(open_h - 0.1, open_h + 0.1, hour) * (1.0 - smoothstep(close_h - 0.1, close_h + 0.1, hour));
		}
		vec4 a_open = texture(sheet, UV);
		vec3 col_open = a_open.rgb;
		float glow_open = decode_glow(a_open.a);
		vec4 hole = texture(deep, vec2(UV.x, UV.y * vs));
		if (hole.a > 0.02 && o > 0.0) {
			vec3 right = normalize(cross(vec3(0.0, 1.0, 0.0), n));
			vec3 v = normalize(CAMERA_POSITION_WORLD - wpos);
			vec2 ray = clamp(vec2(dot(v, right), v.y) / max(dot(v, n), 0.3), vec2(-1.2), vec2(1.2));
			vec2 k = vec2(px_per_m) / ss;
			vec2 sb = vec2(-ray.x * k.x, ray.y * k.y) * depth_back;
			vec2 sm = vec2(-ray.x * k.x, ray.y * k.y) * depth_mid;
			vec3 back = texture(deep, vec2(UV.x + sb.x, (UV.y + sb.y) * vs)).rgb;
			vec4 mid = texture(deep, vec2(UV.x + sm.x + UV2.x, (UV.y + sm.y + UV2.y) * vs));
			vec3 inner = mix(back, mid.rgb, mid.a);
			col_open = mix(col_open, inner, hole.a);
		}
		vec3 col_closed = texture(sheet, UV + UV2).rgb;
		vec3 col = mix(col_closed, col_open, o);
		float glow = glow_open * o;
		ALBEDO = col * mix(1.0, 0.82, wet);
		ROUGHNESS = mix(mix(0.7, 0.35, glow_open), 0.3, wet);
		SPECULAR = 0.35;
		EMISSION = pow(col, vec3(1.25)) * glow * mix(day_emission_glass, night_gain, night);
	}
}
