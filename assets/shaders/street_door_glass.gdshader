shader_type spatial;
// The panes of the glass doors: clear in front, a mirror from the side.
render_mode blend_mix, depth_draw_opaque, cull_back;
void fragment() {
	if (length(VERTEX) > 45.0) discard;      // from there on the flat picture of street_door.gdshader
	ALBEDO = vec3(0.02, 0.03, 0.03);
	METALLIC = 0.0;
	ROUGHNESS = 0.05;
	SPECULAR = 0.6;
	ALPHA = mix(0.10, 0.6, pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 4.0));
}
