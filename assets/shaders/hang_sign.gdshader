shader_type spatial;
// Neon signs and lightboxes over the street, all of one block on two sheets (tools/city/constructor/hang.py, rule 24).
// The paint sheet has the outline of each sign in its alpha. The glow sheet has what shines, at the same place.
// COLOR.r: how much of its light the sign gives, over 2.5 (0: switched off). COLOR.g: a number of its own. UV2: width of one step on the sheet, number of steps of running lamps.
render_mode cull_back;
uniform sampler2D paint : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D glow : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float night = 0.0;
uniform float day_light = 0.12;        // by day a lit box is a little brighter than its paint; tubes hardly show
uniform float beat = 0.28;             // s for one step
void fragment() {
	vec4 c = texture(paint, UV);
	float steps = max(1.0, round(UV2.y));
	float i = steps > 1.0 ? mod(floor(TIME / beat + COLOR.g * 7.0), steps) : 0.0;
	ALBEDO = c.rgb;
	ALPHA = clamp((c.a - 0.4) / max(fwidth(c.a), 0.0001) + 0.5, 0.0, 1.0);
	ALPHA_SCISSOR_THRESHOLD = 0.5;
	ROUGHNESS = 0.55;
	EMISSION = texture(glow, UV + vec2(i * UV2.x, 0.0)).rgb * COLOR.r * 2.5 * mix(day_light, 1.0, night);
}
